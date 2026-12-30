# PHASE_CORRECTION_DRIVERS: choose the current switching (chopper) settings of
# the motor drivers by measurement.
#
# The phase correction removes the position error of a motor at its electrical
# harmonics.  The chopper settings TBL, TOFF, HSTRT and HEND act on what is
# left: ripple and jumps of the coil current.  So a setting is judged by the
# vibration OUTSIDE the corrected harmonics where the correction works, and by
# all of it above that speed.
#
#   (nothing)   measure settings, choose, put the present ones back
#   USE=1       write the chosen ones to the drivers, until a restart
#   COMPARE=1   old and new settings, each with its own correction off and on
#   KEEP=1      keep them over a restart (drivers.cfg)
#   BACK=1      the old settings and the old correction again
#
# Method (search over measured register sets, chopper frequency estimate)
# after github.com/anton-vinogradov/chopper-autotune, MIT
# license, (c) its author; written new here for printers with two X carriages
# and for motor pairs.  TMC2208 / TMC2209 only.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json
import logging
import math
import os
import shutil

import numpy as np

from . import job, profiles
from .measure import FMAX_FRACTION, Runner
from .settings import finite_param
from .verify import Verification

FIELDS = ("tbl", "toff", "hstrt", "hend")
STATE, OLD_PROFILE, CFG = "drivers.json", "profile-old-drivers.json", \
    "drivers.cfg"
CFG_EMPTY = "# Written by PHASE_CORRECTION_DRIVERS. Empty: Klipper's values.\n"
# Safe area, well inside the data sheet's: TOFF 0 switches the driver off,
# TOFF 1 needs a long blank time, a long TOFF whines; more hysteresis than
# this costs heat, none makes the current irregular
TBL, TOFF, HYST = (1, 2), (2, 3, 4), (1, 9)
CLOCK_HZ, BLANK = 12.0e6, (16, 24, 32, 40)      # TMC2208 / 2209
QUIET_HZ = 30000.0
# (HSTRT, HEND): the split matters as well as the sum
LADDER = ((5, 0), (0, 5), (3, 2), (5, 3), (1, 7), (0, 3), (3, 0), (4, 6),
          (0, 10))
HOT = ("otpw", "ot", "t120", "t143", "t150", "t157", "s2ga", "s2gb", "s2vsa",
       "s2vsb")
BAND_LO = 20.0          # Hz
LINE_HZ = 4.0           # around a corrected harmonic
FINALISTS = 3
BETTER = 0.05           # less vibration than this is not worth a change
WORSE = 0.10            # no speed may get worse by more


def problem(s):
    """Why a set of register values is not allowed, or None."""
    tbl, toff, hstrt, hend = (s[f] for f in FIELDS)
    if tbl not in TBL or toff not in TOFF or not 0 <= hstrt <= 7 \
            or not 0 <= hend <= 15:
        return "outside the safe area"
    if not HYST[0] <= hstrt + 1 + hend - 3 <= HYST[1]:
        return "hysteresis outside the safe area"
    if CLOCK_HZ / (2 * (BLANK[tbl] + 24 + 32 * toff)) < QUIET_HZ:
        return "can whine"
    return None


def text_of(s):
    return "/".join(str(s[f]) for f in FIELDS)


def make(tbl, toff, hstrt, hend):
    return dict(zip(FIELDS, (tbl, toff, hstrt, hend)))


def read_state(folder):
    try:
        with open(os.path.join(folder, STATE)) as f:
            data = json.load(f)
        return data if isinstance(data, dict) and "motors" in data else None
    except FileNotFoundError:
        return None
    except ValueError:
        logging.exception("phase_correction: %s", STATE)
        return None


def write_file(path, text):
    with open(path + ".new", "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".new", path)


class Registers:
    """The chopper registers of the steppers, read and written live."""

    def __init__(self, pc, error):
        self.pc, self.error = pc, error

    def tmc(self, name):
        t = self.pc.steppers[name].tmc
        if t is None or self.pc.steppers[name].driver_name() not in (
                "tmc2209", "tmc2208"):
            raise self.error("%s: only TMC2208 and TMC2209 drivers can be "
                             "tuned" % name)
        # without an enable pin Klipper switches the motor with TOFF and
        # keeps its own copy of the old value
        settings = self.pc.printer.lookup_object("configfile").get_status(
            None)["settings"]
        if not settings.get(name, {}).get("enable_pin"):
            raise self.error("%s: only a motor with an enable_pin can be "
                             "tuned" % name)
        return t

    def get(self, name):
        fields = self.tmc(name).fields
        return {f: int(fields.get_field(f)) for f in FIELDS}

    def put(self, names, values):
        """All four fields are in one register: one write, so a driver never
        runs with a mixture.  The driver confirms it (or Klipper raises)."""
        th = self.pc.toolhead
        th.wait_moves()
        for n in names:
            t = self.tmc(n)
            for f in FIELDS:
                val = t.fields.set_field(f, values[f])
            t.mcu_tmc.set_register(t.fields.lookup_register("toff"), val,
                                   th.get_last_move_time())
        th.dwell(0.1)
        th.wait_moves()

    def hot(self):
        """{stepper: [flags]} of the drivers that report heat or a fault."""
        out = {}
        for n, st in self.pc.steppers.items():
            flags = (st.tmc.get_status(None).get("drv_status") or {}) \
                if st.tmc is not None else {}
            bad = [f for f in HOT if flags.get(f)]
            if bad:
                out[n] = bad
        return out


def check_in_use(pc, error, state):
    if not state or not state.get("in_use"):
        raise error("First use the new settings: "
                    "PHASE_CORRECTION_DRIVERS USE=1")
    reg = Registers(pc, error)
    if any(reg.get(n) != r["new"] for r in state["motors"].values()
           if r.get("new") for n in r["members"]):
        raise error("The restart put the old driver settings back. To use "
                    "the new ones: PHASE_CORRECTION_DRIVERS USE=1. To go "
                    "back: PHASE_CORRECTION_DRIVERS BACK=1")


class Drivers(Runner):
    def __init__(self, pc, gcmd):
        # above the calibration's speed limit: there is no correction there,
        # so the driver settings matter most
        self.speeds = {"test": self._speeds(gcmd, "40,90,160"),
                       "compare": self._speeds(gcmd, "21,52,90,160")}
        old = pc.cal_cfg
        pc.cal_cfg = dict(old, max_speed=max(
            [old["max_speed"]] + [v for s in self.speeds.values() for v in s]))
        try:
            Runner.__init__(self, pc, gcmd)
        finally:
            pc.cal_cfg = old
        self.reg = Registers(pc, gcmd.error)
        self.rounds = gcmd.get_int("ROUNDS", 3, minval=2, maxval=8)
        self.compare_only = bool(gcmd.get_int("COMPARE", 0))
        self.log = []
        self.floor = {}

    @staticmethod
    def _speeds(gcmd, default):
        try:
            v = sorted({float(x) for x in
                        gcmd.get("SPEEDS", default).split(",")})
        except ValueError:
            v = []
        if not v or not all(5.0 <= x <= 250.0 for x in v):
            raise gcmd.error("SPEEDS: numbers from 5 to 250 mm/s")
        return v

    # one run ---------------------------------------------------------------
    def power(self, m, xyz, fs, v=None):
        """(outside the corrected harmonics, all): acceleration power
        (mm/s^2)^2 of all three directions from BAND_LO up."""
        a = np.asarray(xyz, dtype=float)
        a = a - a.mean(axis=0)
        n = len(a)
        w = np.hanning(n)
        A = np.abs(np.fft.rfft(a * w[:, None], axis=0)) ** 2
        P = A.sum(axis=1) * 2.0 / (n * np.sum(w ** 2))
        f = np.fft.rfftfreq(n, 1.0 / fs)
        sel = (f >= BAND_LO) & (f <= fs * FMAX_FRACTION)
        total = float(P[sel].sum())
        if v is not None and v <= m.st.speed_params()[2]:
            width = max(LINE_HZ, 3.0 * fs / n)
            for h in self.pc.harmonics:
                sel &= np.abs(f - h * v / m.period) > width
        return float(P[sel].sum()), total

    def measure_floor(self, m):
        """The sensor's own noise, motors holding."""
        th = self.toolhead
        th.wait_moves()
        client = m.chip.start_internal_client()
        try:
            th.dwell(1.0)
        finally:
            client.finish_measurements()
        th.wait_moves()
        rows = self._sensor_rows(m, client.get_samples())
        fs = (len(rows) - 1) / (rows[:, 0].max() - rows[:, 0].min())
        self.floor[m.name] = self.power(m, rows[:, 1:4], fs)[1]

    def one(self, m, v, sgn, delta, **tag):
        self.check_stop()
        hot = self.reg.hot()
        if hot:
            raise self.gcmd.error(
                "A motor driver is too hot or reports a fault (%s). The test "
                "stopped. The old settings are back." % "; ".join(
                    "%s: %s" % (n, ", ".join(f)) for n, f in hot.items()))
        self.pc.set_progress(mode=self.p_mode, stepper=m.name,
                             index=self.p_done + 1, total=self.p_total,
                             speed=v, dir=sgn, stop_after_stroke=True)
        cap = self.cruise(m, v, sgn, delta)
        idx = self._cruise_indices(m, cap, v, False)
        xyz = cap.xyz[idx[0]:idx[-1] + 1]
        rest, total = self.power(m, xyz, cap.fs, v)
        floor = self.floor[m.name]
        row = dict(tag, stepper=m.name, speed=v, dir=sgn,
                   rest=round(math.sqrt(max(rest - floor, 0.05 * rest)), 2),
                   all=round(math.sqrt(max(total - floor, 0.05 * total)), 2))
        self.log.append(row)
        self.progress_step({"m": "drv", "s": m.name, "v": v, "d": sgn})
        return row

    def measured(self, m, plan, values, **tag):
        """{speed: [rows]} of one set of register values."""
        why = problem(values)
        if why and values != self.present[m.name]:
            raise self.gcmd.error("%s: %s" % (text_of(values), why))
        self.reg.put(m.members, values)
        return {v: [self.one(m, v, s, delta, set=text_of(values), **tag)
                    for s in (1, -1)] for v, delta in plan}

    @staticmethod
    def ratio(new, old, key="rest"):
        """Vibration of one set against another: the mean over the speeds of
        their ratios.  Jumps of the current count by their power; counting
        peaks against the run's own level would reward a setting that
        vibrates more."""
        def level(rows):
            return math.sqrt(sum(r[key] ** 2 for r in rows) / len(rows))
        r = {v: level(new[v]) / max(level(old[v]), 1e-6) for v in new}
        return sum(r.values()) / len(r), r

    # the choice ------------------------------------------------------------
    def choose(self, m, plan):
        """-> {"old", "new" or None, "less", "speeds"}"""
        old = self.present[m.name]
        first = self.measured(m, plan, old, step="first")
        done = {text_of(old): (1.0, old)}

        def attempt(values):
            key = text_of(values)
            if problem(values) is None and key not in done:
                done[key] = (self.ratio(self.measured(
                    m, plan, values, step="search"), first)[0], values)

        def best():
            return min((x for x in done.values()), key=lambda x: x[0])[1]
        for tbl in TBL:
            for toff in TOFF:
                attempt(dict(old, tbl=tbl, toff=toff))
        lead = best()
        for hstrt, hend in LADDER:
            attempt(dict(lead, hstrt=hstrt, hend=hend))
        lead = best()
        for tbl in TBL:
            for toff in TOFF:
                attempt(dict(lead, tbl=tbl, toff=toff))
        self.pc.job and self.pc.job.trim(self.p_done, 2 * len(plan) * (
            self.rounds * (FINALISTS + 1)))
        # the best ones and the present one in turn: what drifts during the
        # test (heat) then meets all of them alike
        ranked = sorted((x for k, x in done.items() if k != text_of(old)),
                        key=lambda x: x[0])[:FINALISTS]
        sets = [old] + [x[1] for x in ranked]
        rounds = []
        for i in range(self.rounds):
            order = sets if i % 2 == 0 else sets[::-1]
            res = {text_of(s): self.measured(m, plan, s, step="final",
                                             round=i) for s in order}
            rounds.append(res)
        verdict = []
        for s in sets[1:]:
            key, ref = text_of(s), text_of(old)
            each = [self.ratio(r[key], r[ref]) for r in rounds]
            mean = sum(x[0] for x in each) / len(each)
            speeds = {v: sum(x[1][v] for x in each) / len(each)
                      for v, _ in plan}
            good = all(x[0] < 1.0 for x in each) and mean <= 1.0 - BETTER \
                and max(speeds.values()) <= 1.0 + WORSE
            verdict.append((mean, good, s, speeds))
        verdict.sort(key=lambda x: x[0])
        win = next((x for x in verdict if x[1]), None)
        out = {"old": old, "members": list(m.members),
               "new": win[2] if win else None,
               "change": round(win[0] - 1.0, 3) if win else 0.0,
               "speeds": {"%g" % v: round(r - 1.0, 3)
                          for v, r in win[3].items()} if win else {},
               "final": [{"set": text_of(x[2]), "change": round(x[0] - 1, 3),
                          "good": x[1]} for x in verdict],
               "tried": {k: round(x[0] - 1, 3) for k, x in done.items()}}
        return out

    def run(self):
        self.check_ready()
        if self.compare_only:
            return self.run_compare()
        pc = self.pc
        state = read_state(pc.results_dir)
        self.present = {n: self.reg.get(n) for n in self.names}
        for m in self.motors.values():
            if len({text_of(self.present[n]) for n in m.members}) > 1:
                raise self.gcmd.error("%s: the drivers of this pair have "
                                      "different settings" % m.label)
        if state and state.get("in_use"):
            raise self.gcmd.error(
                "New driver settings are in use. Go back to the old ones "
                "first: PHASE_CORRECTION_DRIVERS BACK=1")
        plans = {n: self.speeds_for(self.motors[n], self.speeds["test"], None)
                 for n in self.leaders}
        # at most: 6 + 9 + 6 sets, then the final rounds
        sets = 20 + self.rounds * (FINALISTS + 1)
        self.progress_start("drivers", sum(
            2 * len(p) * sets for p in plans.values()))
        self.job_start(plans, 2 * sets, lambda n: "check")
        result = {}

        def body():
            pc.set_enabled(False)
            for n in self.leaders:
                m = self.motors[n]
                self.job_part(n)
                self.enter(m)
                self.measure_floor(m)
                try:
                    result[n] = self.choose(m, plans[n])
                finally:
                    self.reg.put(m.members, self.present[n])
                self.info("%s: %s" % (m.label, json.dumps(result[n])))
        self.guarded(body)
        pc.job.save()
        self.check_stop()
        if state and set(result) != set(state["motors"]):
            result = dict(state["motors"], **result)
        write_file(os.path.join(pc.results_dir, STATE), json.dumps(
            {"motors": result, "in_use": False}, indent=1))
        self.write_json("drivers", {"motors": result, "rows": self.log,
                                    "floor": self.floor})
        found = [n for n in self.leaders if result[n]["new"]]
        pc.job.found = [pc.part_names[n] for n in found]
        lines = []
        for n in self.leaders:
            r = result[n]
            lines.append("%s: %s" % (pc.part_names[n], (
                "%d%% less vibration with %s (now %s)" % (
                    round(-100 * r["change"]), text_of(r["new"]),
                    text_of(r["old"]))) if r["new"] else
                "the present settings %s stay" % text_of(r["old"])))
        self.gcmd.respond_info("\n".join(
            ["Driver settings (TBL/TOFF/HSTRT/HEND):"] + lines))

    def guarded(self, body):
        """Whatever happens: the present settings, tables and state back."""
        pc = self.pc
        was, forced = pc.enabled, pc.forced
        saved = pc.store.snapshot(self.names)
        ok = False

        def registers():
            for n in self.names:
                if self.reg.get(n) != self.present[n]:
                    try:
                        self.reg.put([n], self.present[n])
                    except Exception:
                        pc.fatal("the driver settings of %s could not be put "
                                 "back - restart Klipper" % n)
                        raise

        def tables():
            pc.idle()
            pc.store.restore(saved)
            pc.forced = forced
            pc.check_profile()
            pc.set_enabled(was)
        try:
            self.begin()
            body()
            ok = True
        finally:
            self.cleanup([registers, tables, self.end], ok)

    # old and new, each with and without its correction --------------------
    def run_compare(self):
        pc = self.pc
        state = read_state(pc.results_dir)
        check_in_use(pc, self.gcmd.error, state)
        pc.check_profile()
        bad = [n for n in self.names if not pc.admitted(n)
               or pc.steppers[n].reference() is None]
        if bad:
            raise self.gcmd.error(
                "%s: the noise cancelling does not fit the new settings yet. "
                "First run PHASE_CORRECTION_CALIBRATE QUICK=1" % ", ".join(
                    bad))
        path = os.path.join(pc.results_dir, OLD_PROFILE)
        try:
            data = profiles.read(path)
            before, _ = profiles.parse(data, pc.names, pc.harmonics,
                                       pc.motor_harmonics)
        except profiles.ProfileError as e:
            raise self.gcmd.error("The old noise cancelling values are not "
                                  "readable (%s)" % e)
        self.leaders = [n for n in self.leaders
                        if state["motors"].get(n, {}).get("new")]
        for n in self.names:
            why = Verification.file_angle(self, before, n)
            if why:
                raise self.gcmd.error("%s: %s" % (n, why))
        self.present = {n: self.reg.get(n) for n in self.names}
        now = {n: pc.store.tables[n] for n in self.names}
        prov = {n: pc.store.provenance[n] for n in self.names}
        plans = {n: self.speeds_for(self.motors[n], self.speeds["compare"],
                                    None) for n in self.leaders}
        points = 2 * 4 * self.rounds
        self.progress_start("drivers", sum(points * len(p)
                                           for p in plans.values()))
        self.job_start(plans, points, lambda n: "check")
        cells = {}

        def tables_of(which):
            pc.idle()
            for n in self.names:
                t = before[n]["tables"] if which == "old" else now[n]
                pc.store.replace(n, {d: {h: list(t[d][h])
                                         for h in pc.harmonics}
                                     for d in (0, 1)}, prov[n])

        def body():
            pc.forced = True       # each arm brings the fitting tables
            for n in self.leaders:
                m = self.motors[n]
                r = state["motors"][n]
                self.job_part(n)
                self.enter(m)
                self.measure_floor(m)
                for i in range(self.rounds):
                    for which in (("old", "new") if i % 2 == 0
                                  else ("new", "old")):
                        pc.set_enabled(False)
                        self.reg.put(m.members, r[which])
                        tables_of(which)
                        for on in ((False, True) if i % 2 == 0
                                   else (True, False)):
                            pc.set_enabled(on)
                            for v, delta in plans[n]:
                                for s in (1, -1):
                                    cells.setdefault((n, which, on, v), []) \
                                        .append(self.one(
                                            m, v, s, delta, set=which, on=on,
                                            round=i)["all"])
                pc.set_enabled(False)
                self.reg.put(m.members, self.present[n])
        self.guarded(body)
        pc.job.save()
        self.check_stop()

        def level(n, which, on, v):
            x = cells[(n, which, on, v)]
            return math.sqrt(sum(a * a for a in x) / len(x))
        table, lines = {}, []
        for n in self.leaders:
            table[n] = {"%g" % v: {"%s %s" % (w, "on" if on else "off"):
                                   round(level(n, w, on, v), 1)
                                   for w in ("old", "new")
                                   for on in (False, True)}
                        for v, _ in plans[n]}
            on = [level(n, "new", True, v) / level(n, "old", True, v) - 1
                  for v, _ in plans[n]]
            pc.job.results[n] = sum(on) / len(on)
            lines.append("%s, vibration in mm/s2:" % pc.part_names[n])
            for v, _ in plans[n]:
                t = table[n]["%g" % v]
                lines.append("  %3.0f mm/s: old settings %.0f, with noise "
                             "cancelling %.0f; new settings %.0f, with noise "
                             "cancelling %.0f" % (
                                 v, t["old off"], t["old on"], t["new off"],
                                 t["new on"]))
        self.write_json("drivers-compare", {"table": table, "rows": self.log,
                                            "floor": self.floor})
        self.gcmd.respond_info("\n".join(lines))


# commands without movement ---------------------------------------------------
def include_path(pc):
    return os.path.join(pc.results_dir, CFG)


def use(pc, gcmd):
    state = read_state(pc.results_dir)
    motors = {n: r for n, r in ((state or {}).get("motors") or {}).items()
              if r.get("new")}
    if not motors:
        raise gcmd.error("There are no better settings. First run "
                         "PHASE_CORRECTION_DRIVERS")
    reg = Registers(pc, gcmd.error)
    # after a restart without KEEP=1 the drivers have the old settings
    # again: then only write the new ones, the old values are safe already
    again = bool(state.get("in_use"))
    if again and all(reg.get(n) == r["new"] for r in motors.values()
                     for n in r["members"]):
        raise gcmd.error("The new settings are in use already")
    for r in motors.values():
        why = problem(r["new"])
        if why:
            raise gcmd.error("%s: %s" % (text_of(r["new"]), why))
        for n in r["members"]:
            if reg.get(n) != r["old"]:
                raise gcmd.error("%s: the settings changed since the test. "
                                 "Run PHASE_CORRECTION_DRIVERS again" % n)
    if not again:
        if not os.path.exists(pc.profile_path):
            raise gcmd.error("There are no noise cancelling values to go "
                             "back to")
        shutil.copy2(pc.profile_path,
                     os.path.join(pc.results_dir, OLD_PROFILE))
    # first the note, then the drivers: BACK=1 works from here on
    state["in_use"] = True
    write_file(os.path.join(pc.results_dir, STATE),
               json.dumps(state, indent=1))
    pc.set_enabled(False)
    try:
        for r in motors.values():
            reg.put(r["members"], r["new"])
    except Exception:
        back(pc, gcmd)
        raise
    pc.check_profile()
    gcmd.respond_info(
        "The new driver settings are in use until a restart. Noise cancelling "
        "is off. Next: %s" % (
            "PHASE_CORRECTION_CALIBRATE QUICK=1" if pc.profile_problems
            else "PHASE_CORRECTION_ENABLE"))


def keep(pc, gcmd):
    state = read_state(pc.results_dir)
    check_in_use(pc, gcmd.error, state)
    pc.check_profile()
    if pc.profile_problems:
        raise gcmd.error("The noise cancelling does not fit the new settings "
                         "yet. First run PHASE_CORRECTION_CALIBRATE QUICK=1")
    lines = [CFG_EMPTY.replace(" Empty: Klipper's values.",
                               " BACK=1 empties it.")]
    for r in state["motors"].values():
        if not r.get("new"):
            continue
        if problem(r["new"]):
            raise gcmd.error("%s: outside the safe area" % text_of(r["new"]))
        for n in r["members"]:
            lines.append("[%s %s]\n%s\n" % (
                pc.steppers[n].driver_name(), n, "\n".join(
                    "driver_%s: %d" % (f.upper(), r["new"][f])
                    for f in FIELDS)))
    write_file(include_path(pc), "\n".join(lines))
    gcmd.respond_info("The new driver settings stay after a restart. To go "
                      "back: PHASE_CORRECTION_DRIVERS BACK=1")


def back(pc, gcmd):
    state = read_state(pc.results_dir)
    if not state or not state.get("in_use"):
        raise gcmd.error("The old settings are in use already")
    pc.set_enabled(False)
    write_file(include_path(pc), CFG_EMPTY)
    old = os.path.join(pc.results_dir, OLD_PROFILE)
    reg = Registers(pc, gcmd.error)
    for r in state["motors"].values():
        if r.get("new"):
            reg.put(r["members"], r["old"])
    if os.path.exists(old):
        data = profiles.read(old)
        profiles.parse(data, pc.names, pc.harmonics, pc.motor_harmonics)
        shutil.copy2(old, pc.profile_path + ".new")
        os.replace(pc.profile_path + ".new", pc.profile_path)
        pc.idle()
        pc._load_profile()
    pc.check_profile()
    state["in_use"] = False
    write_file(os.path.join(pc.results_dir, STATE),
               json.dumps(state, indent=1))
    pc.set_enabled(pc.switch.at_start())
    gcmd.respond_info("The old driver settings and the old noise cancelling "
                      "values are back. Noise cancelling is %s." % (
                          "on" if pc.enabled else "off"))

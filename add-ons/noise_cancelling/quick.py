# QUICK=1: a short calibration that starts from known correction values
#
# Printers of one model have the same motors, drivers and frame, so the
# corrections of one of them are a good start for the next.  The full
# calibration probes every point four times or more with small probes; here
# a point takes two runs instead:
#   run 0: no correction                      -> z0 = d
#   run 1: the start value s                  -> z1 = d + G*s
#   G = (z1 - z0)/s,  c = -d/G
#   run 2: c, measured; one more step c - r/G when the rest still matters
# so the result is this printer's own, not a copy: the start value only has
# to be large enough to be seen.  It is measured at few speeds, those where
# the motor error stands well above the sensor's noise (quick_speeds,
# quick_speeds_<stepper>).
#
# A point that does not come out right is probed as in the full calibration.
# A motor where too many points do not, or whose corrections lie far from
# the start values, gets the full calibration (all calibration_speeds)
# right away: an odd result is never kept because it was quick.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import cmath
import json
import os

from . import models
from .calibrate import CAP, SNR_DIST, Calibration
from .measure import SNR_PROBE, displacement_um

START_MIN = 0.010      # rad: a smaller start value is measured with this size
LEFT_FRAC = 0.5        # a point keeps at most this share of its error ...
LEFT_MIN_UM = 0.5      # ... unless what is left is below this (um)
FAR = 0.75             # |c - start| above this share of |start| ...
FAR_MIN = 0.006        # ... and above this (rad): far off
ODD_SHARE = 0.34       # more odd points than this (by error size): full test
SAME = 0.25            # points closer together than this: one value for all
MATTERS_UM = 0.5       # smaller errors do not count as odd points


def load_start(path):
    """The start values of a profile file: {stepper: {d: {h: points}}}."""
    with open(path) as f:
        data = json.load(f)
    out = {}
    for name, st in data["steppers"].items():
        t = st["tables"]
        out[name] = {d: {int(h): [(float(v), float(m), float(p))
                                  for v, m, p in pts]
                         for h, pts in t[key].items()}
                     for d, key in ((1, "pos"), (0, "neg"))}
    return out


def odd_share(rows):
    """Share of the measured error (um) in points that did not come out
    right, or None when there is nothing that matters."""
    big = [r for r in rows if r["disp_um"] >= MATTERS_UM]
    total = sum(r["disp_um"] for r in big)
    if not total:
        return None
    return sum(r["disp_um"] for r in big
               if r.get("quick") != "ok" or not r["ok"]) / total


def one_value(points):
    """points: [(speed, c, weight)] of one harmonic and direction.  A motor's
    own error hardly depends on the speed; what differs between a few points
    is mostly noise.  -> the weighted mean as a table over their range, or
    None when they differ by more than SAME (keep the table)."""
    total = sum(w for _, _, w in points)
    if len(points) < 2 or not total > 0:
        return None
    c = sum(c * w for _, c, w in points) / total
    spread = (sum(w * abs(x - c) ** 2 for _, x, w in points) / total) ** .5
    if not abs(c) > 0 or spread > SAME * abs(c):
        return None
    m, p = round(abs(c), 5), round(cmath.phase(c), 4)
    return [(round(min(v for v, _, _ in points), 2), m, p),
            (round(max(v for v, _, _ in points), 2), m, p)]


class QuickCalibration(Calibration):
    refine_max = 1
    sec_per_speed = 24.0    # two directions, four runs each

    def __init__(self, pc, gcmd):
        Calibration.__init__(self, pc, gcmd)
        for key in ("WARM", "MERGE", "SPLIT", "JOINT"):
            if gcmd.get_int(key, 0):
                raise gcmd.error("QUICK=1 cannot be combined with %s=1" % key)
        if self.axes3d:
            raise gcmd.error("QUICK=1 needs AXES=along")
        self.full_speeds = self.given_speeds
        self.quick_given = gcmd.get("SPEEDS", None) is not None
        self.gaps_wanted, self.gaps = self.gaps, False
        self.full = set()       # leaders that got the full calibration
        self.start = {}

    def prepare(self):
        pc = self.pc
        path = pc.start_values
        values = {}
        if path:
            try:
                values = load_start(path)
            except (OSError, ValueError, KeyError, TypeError,
                    AttributeError) as e:
                self.info(self._warn(
                    "QUICK=1: the start values %s are not readable (%s)" % (
                        os.path.basename(path), type(e).__name__)))
        for n in self.leaders:
            t = values.get(n) if path else (
                pc.store.copy(n) if pc.store.has(n) else None)
            if t is None:
                self.info("%s: no start values: full calibration"
                          % self.motors[n].label)
                self.full.add(n)
            else:
                self.start[n] = t
        return Calibration.prepare(self)

    def speeds_for(self, m, given, default_fe):
        if m.name not in self.full and not self.quick_given:
            given = self.pc.quick_speeds_of(m.name) or given
        elif m.name in self.full and self.quick_given:
            given = self.cfg["speeds"]
        return Calibration.speeds_for(self, m, given, default_fe)

    def job_kind(self, name):
        return "full" if name in self.full else "quick"

    def start_at(self, m, v, sgn, h):
        t = self.start[m.name][1 if sgn > 0 else 0].get(h)
        return models.lookup(t, v) if t else 0j

    def point_retry(self, m, v, sgn, delta):
        if m.name in self.full:
            return (yield from Calibration.point_retry(self, m, v, sgn,
                                                       delta))
        active = [h for h in self.hs_of(m) if m.measurable(h, v)]
        start = {h: self.start_at(m, v, sgn, h) for h in active}
        s = {}
        for h, c in start.items():
            size = min(max(abs(c), START_MIN), CAP.get(h, .02))
            s[h] = c * size / abs(c) if abs(c) > 0 else complex(size)
        z0, n0 = yield {}, active, "start"
        z1, n1 = yield s, active, "start"
        nz = max(n0, n1)
        res, c1 = {}, {}
        for h in active:
            d = z0[h]
            c0 = s[h]
            G = (z1[h] - d) / c0
            c = -d / G if abs(G) > 0 else 0j
            why = None
            if abs(d) <= SNR_DIST * nz:
                why = "below noise"
            elif abs(G * c0) <= SNR_PROBE * nz:
                why = "weak probe response"
            elif abs(c) > CAP.get(h, .02):
                why = "correction too large"
            res[h] = {"d": d, "G": G, "fit_rms": 0.0, "noise": nz, "c": c,
                      "ok": why is None, "why": why, "refined": False,
                      "base": 0j, "resid": d}
            c1[h] = c if why is None else 0j
        fit = [h for h in active if res[h]["ok"]]
        if fit:
            sub = yield from self.check_refine(
                m, v, fit, res, c1, lambda z: z)
            res.update(sub)
        odd = []
        for h in active:
            r = res[h]
            um = displacement_um(r["d"], h, v, m.period)
            left = displacement_um(r["resid"], h, v, m.period)
            bad = um >= MATTERS_UM and (not r["ok"] or left > max(
                LEFT_MIN_UM, LEFT_FRAC * um))
            far = r["ok"] and um >= MATTERS_UM and abs(
                r["c"] - start[h]) > max(FAR * abs(start[h]), FAR_MIN)
            r["quick"] = "failed" if bad else ("far" if far else "ok")
            if bad:
                odd.append(h)
        if not odd:
            return res
        self.info("%s %g mm/s %s: %s not right with the start value, probing"
                  % (m.name, v, "+" if sgn > 0 else "-",
                     ", ".join("H%d" % h for h in odd)))
        base = {h: r["c"] for h, r in res.items()
                if r["ok"] and h not in odd}
        res2 = yield from self.point_steps(
            m, v, sgn, delta, base=base,
            d0={h: r["d"] for h, r in res.items()}, targets=odd)
        for h in odd:
            if h in res2:
                res[h] = dict(res2[h], quick="failed")
        return res

    def calibrate_motor(self, m, plan):
        if m.name in self.full:
            self.gaps = self.gaps_wanted
            try:
                return Calibration.calibrate_motor(self, m, plan)
            finally:
                self.gaps = False
        out = Calibration.calibrate_motor(self, m, plan)
        tables, rows, notes = out
        share = odd_share(rows)
        if share is not None and share <= ODD_SHARE:
            for h, d in list(tables):
                pts = [(r["speed"], complex(*r["c"]), displacement_um(
                    complex(*r["G"]), h, r["speed"], m.period))
                    for r in rows if r["ok"] and r["h"] == h
                    and (r["dir"] > 0) == bool(d)]
                t = one_value(pts)
                if t:
                    tables[(h, d)] = t
                    notes[(h, d)] = "one value from %d speeds" % len(pts)
            return tables, rows, notes
        self.info(self._warn(
            "%s: the quick test is not sure here (%s) - the full test "
            "follows for this motor" % (
                m.label, "nothing to measure above the noise"
                if share is None else "%.0f%% of the motor's error lies in "
                "points that did not fit the start values" % (100 * share))))
        self.gcmd.respond_info(
            "Motor noise cancelling: the quick test gives no sure result for "
            "this part. The full test starts now.")
        self.full.add(m.name)
        full = self.speeds_for(m, self.full_speeds, None)
        self.p_total = getattr(self, "p_total", 0) + 2 * len(full)
        if self.pc.job is not None:
            self.pc.job.full(m.name, 2 * len(full), self.p_done)
        plan[:] = full          # the report's speeds
        return self.calibrate_motor(m, plan)

    def finish(self, plans, results, kept):
        for n in self.leaders:
            if n in results:
                rows = results[n]["report"]
                a = sum(r["disp_um"] ** 2 for r in rows) ** .5
                b = sum(r["resid_um"] ** 2 for r in rows) ** .5
                self.info("%s: %s test, vibration at the tested speeds "
                          "%.0f%%" % (self.motors[n].label, "full"
                                      if n in self.full else "quick",
                                      100 * (b / a - 1) if a else 0))
        return Calibration.finish(self, plans, results, kept)

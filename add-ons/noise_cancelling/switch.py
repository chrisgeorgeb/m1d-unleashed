# The on/off switch: what the person chose is kept over a restart, and the
# status says in plain words whether the correction is on, and why not.
#
# Switching on moves nothing and needs no homing: the correction only shifts
# the times of steps that the printer makes anyway, and at standstill the
# shift is zero.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import filecmp
import json
import logging
import os
import threading

from . import job

FILE = "switch.json"
QUICK = "PHASE_CORRECTION_CALIBRATE QUICK=1"
TODO = "Calibrate it again in Tools."
TODO_FIRST = "Calibrate it in Tools."


class NotUsable(Exception):
    """A check that can't start, in plain words: an answer, no error."""


class Switch:
    def __init__(self, pc):
        self.pc = pc
        self.path = os.path.join(pc.results_dir, FILE)
        self.saved = None             # True, False, None = never chosen
        self.problem = None
        try:
            with open(self.path) as f:
                on = json.load(f)["on"]
            if isinstance(on, bool):
                self.saved = on
        except FileNotFoundError:
            pass
        except Exception as e:
            # a damaged file counts as "never chosen"
            logging.warning("phase_correction: %s: %s", FILE, e)
        # start values of another printer are no measurement of this one:
        # they start by themselves only after a choice
        self.unmeasured = False
        try:
            self.unmeasured = bool(pc.start_values) and filecmp.cmp(
                pc.profile_path, pc.start_values, shallow=False)
        except OSError:
            pass

    def at_start(self):
        """Switch on after a restart?"""
        if self.saved is None:
            return self.pc.auto_default and not self.unmeasured
        return self.saved

    def save(self, on):
        """Keep the choice.  False: it could not be written."""
        self.unmeasured = False
        self.saved, self.problem = bool(on), None
        self.pc.auto_enable = self.at_start()
        try:
            os.makedirs(self.pc.results_dir, exist_ok=True)
            with open(self.path + ".new", "w") as f:
                json.dump({"on": bool(on)}, f)
            os.replace(self.path + ".new", self.path)
        except OSError as e:
            logging.exception("phase_correction: %s", FILE)
            self.problem = "The choice could not be saved (%s). It is " \
                "lost at the next restart." % (e.strerror or e)
            return False
        # to the disk without holding Klipper up
        threading.Thread(target=self._sync, daemon=True).start()
        return True

    def _sync(self):
        for path, flags in ((self.path, os.O_RDONLY),
                            (os.path.dirname(self.path), os.O_RDONLY)):
            try:
                fd = os.open(path, flags)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            except OSError:
                logging.exception("phase_correction: %s", FILE)

    # why not -------------------------------------------------------------
    def _parts(self, names):
        if set(names) >= set(self.pc.names):
            return "All X and Y motors"
        out = []
        for n in names:
            p = self.pc.part_names.get(n, n)
            if p not in out:
                out.append(p)
        return job.join(out)

    def short(self, names):
        """"T0", "T1 to T6", "the front-back motors"."""
        if set(names) >= set(self.pc.names):
            return "all X and Y motors"
        out = []
        for n in names:
            p = self.pc.part_names.get(n, n)
            p = p.split(", ", 1)[1] if ", " in p else \
                "the " + p[:1].lower() + p[1:] if n in self.pc.part_names \
                else p
            if p not in out:
                out.append(p)
        return job.join(out)

    def _fault(self, cause, names, reason, todo, command=None, detail=""):
        f = {"cause": cause, "parts": self._parts(names), "reason": reason,
             # "fix" with the command: for screens up to version 52
             "fix": "Do the short test: %s" % command if command else todo,
             "todo": todo, "command": command or "", "detail": detail}
        f["text"] = "Motor noise cancelling is off for %s. %s %s" % (
            self.short(names), reason, todo)
        return f

    def _changed(self, n, d):
        """(cause, reason) of one difference between the measured motor
        setup and the present one: "key old->new"."""
        key = d.split(" ", 1)[0]
        if key == "step_dist":
            axis = "X step" if n == "dual_carriage" or \
                n.startswith("stepper_x") else "step"
            return "steps", "The %s calibration changed too much." % axis
        if key == "run_current":
            return "current", "The motor current changed."
        return "setting", "A motor setting changed."

    def fault(self, only=None):
        """None or what keeps it off (only: of these motors)."""
        pc = self.pc
        names = [n for n in pc.names if only is None or n in only]
        if not pc.steppers and not pc.broken:
            return None               # Klipper did not start (yet)
        if pc.broken:
            return self._fault("fault", pc.names, "It has a fault.",
                               "Restart Klipper.", detail=str(pc.broken))
        if pc.profile_error:
            return self._fault("file", pc.names, "The file with the "
                               "measured values is not readable.", TODO,
                               QUICK, str(pc.profile_error))
        if not pc.store.has():
            return self._fault("not_measured", pc.names,
                               "This printer was not measured.", TODO_FIRST,
                               QUICK)
        bad = [] if pc.forced else [
            n for n in names if pc.store.has(n) and not pc.admitted(n)]
        lost = [n for n in names if n not in bad and not
                pc.steppers[n].ref_ok] if pc.steppers else []
        if not bad and not lost:
            return None
        if not bad:
            return self._fault("position", lost, "The motor position is not "
                               "certain.", "Home the printer.")
        why, causes, detail = [], [], []
        for n in bad:
            for d in pc.profile_problems.get(n, ()):
                if "angle offset" in d:
                    c, t = "angle", "The angle between the two motors " \
                        "changed. A power cut can do this."
                elif "fingerprint" in d:
                    c, t = "not_measured", \
                        "The values were not measured on this printer."
                elif "->" in d:
                    c, t = self._changed(n, d)
                else:
                    c, t = "setting", "The values do not fit the motors."
                if t not in why:
                    why.append(t)
                if c not in causes:
                    causes.append(c)
                detail.append("%s: %s" % (n, d))
        lead = [g[0] for g in pc.groups if any(n in bad for n in g)]
        return self._fault(
            causes[0] if causes else "setting", bad, " ".join(why), TODO,
            QUICK + (" STEPPER=" + lead[0] if len(lead) == 1 else ""),
            ", ".join(detail))

    def fault_text(self, only=None):
        f = self.fault(only)
        return f["text"] if f else None

    def status(self):
        """For the screen's Settings page."""
        pc = self.pc
        fault = self.fault()
        off_all = fault is not None and not any(
            pc.admitted(n) for n in pc.names) or bool(pc.broken)
        if fault is None and self.unmeasured and not pc.enabled:
            fault = self._fault("not_measured", pc.names,
                                "This printer was not measured.", TODO_FIRST,
                                QUICK)
            state = "fault"
        elif pc.enabled:
            state = "on" if fault is None else \
                "fault" if off_all else "partly"
        elif not pc.steppers:
            state = "waiting"
        elif pc.user_choice is False or not self.at_start():
            state = "off"
        elif fault is not None and off_all:
            state = "fault"
        elif not pc._auto_done and pc.user_choice is None:
            state = "waiting"
        else:
            state = "off"
        busy = bool(pc.is_printing() or pc.progress is not None
                    or pc.calibrating is not None or pc._measuring)
        shown = fault if fault and state != "off" else {}
        out = {k: shown.get(k, "") for k in (
            "parts", "reason", "fix", "cause", "todo", "command", "detail",
            "text")}
        out.update(on=self.at_start(), state=state, locked=busy,
                   problem=self.problem)
        return out

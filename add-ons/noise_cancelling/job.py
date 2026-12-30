# The running test in plain words, for a printer's screen and the console.
#
# status "job" (None when nothing runs): what is tested, which part moves,
# how far it is and how long it still takes.  status "last_job": the result
# as one sentence, kept over a restart (last_job.json).  The names of the
# parts are options: part_name_<stepper>, part_picture_<stepper>.
#
# No numpy here, and nothing that waits: the status is polled.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json
import logging
import os
import re
import time

FILE = "last_job.json"
STROKE_S = 2.8          # one run of the carriage with its way there
STROKE_DRIVERS_S = 2.2  # faster runs, mostly
STROKE_WEIGHT = 5       # the guess above counts as this many runs
GAP_S = 20.0            # a longer time between two runs is not a run
PART_S = 8.0            # from one part to the next
TAIL_S = 4.0            # after the last run
# runs for one point (one speed in one direction)
RUNS = {"quick": 4.2, "full": 6.0, "check": 1.0}
RUNS_WEIGHT = 4
STOP = "phase_correction/stop"
STOPPED = {
    "calibration": "You stopped the test. The old values stay in use.",
    "verification": "You stopped the check. Nothing changed.",
    "drivers": "You stopped the test. The old settings stay in use."}

WORDS = re.compile(r"(?<![\w/.\[-])([Pp])hase[ _]correction(?!\.\w|[\w/\]-])")


class Words:
    """Texts in the words of a person who does not know the add-on."""

    def __init__(self, names):
        self.names = dict(names)    # stepper -> part name
        self.steppers = re.compile(
            r"(?<![\w=\[./-])(%s)(?: \+ (?:%s))*(?![\w\]=/-])" % (
                ("|".join(sorted(map(re.escape, names), key=len,
                                 reverse=True)),) * 2)) if names else None

    def topic(self, text):
        return WORDS.sub(lambda m: "Motor noise cancelling" if m.group(1)
                         == "P" else "motor noise cancelling", str(text))

    def plain(self, text):
        text = self.topic(text)
        if self.steppers is not None:
            text = self.steppers.sub(lambda m: self.names[m.group(1)], text)
        return text


class Console:
    """A command's gcmd whose answers and errors are in plain words."""

    def __init__(self, gcmd, change):
        self._gcmd, self._change = gcmd, change

    def __getattr__(self, name):
        return getattr(self._gcmd, name)

    def respond_info(self, msg, log=True):
        self._gcmd.respond_info(self._change(msg), log)

    def respond_raw(self, msg):
        self._gcmd.respond_raw(self._change(msg))


def percent_less(changes):
    """The mean of relative changes (-0.89) as "less" in percent."""
    changes = [c for c in changes if c is not None]
    if not changes:
        return None
    return int(round(-100.0 * sum(changes) / len(changes)))


def join(names):
    names = list(names)
    return names[0] if len(names) == 1 else \
        ", ".join(names[:-1]) + " and " + names[-1]


class Job:
    """One calibration, check ("verification") or driver test ("drivers")."""

    def __init__(self, mode, parts, clock):
        # parts: [(stepper, name, picture, points, kind)]
        self.mode, self.clock = mode, clock
        self.parts = [p[0] for p in parts]
        self.names = {p[0]: p[1] for p in parts}
        self.pictures = {p[0]: p[2] for p in parts}
        self.points = {p[0]: p[3] for p in parts}
        self.kind = {p[0]: p[4] for p in parts}
        self.now = None           # the part that is tested
        self.moving = False       # its runs have begun
        self.saving = False
        self.speed = None
        self.t0 = clock()
        self.runs = 0             # of all parts
        self.part_runs = 0        # of this part, in finished points
        self.open_runs = 0        # since the last finished point
        self.part_done = 0        # finished points of this part
        self.all_done = 0         # points the measurement reports as done
        self.t_run = None         # start of the last run
        self.run_s, self.run_n = 0.0, 0
        self.left = self.t_left = None
        self.share = 0.0
        self.results = {}         # stepper -> relative change
        self.kept = []            # parts that keep their old values
        self.found = None         # driver test: parts with better settings
        self._estimate()

    # called by the measurement --------------------------------------------
    def part(self, name, done):
        self.now, self.moving, self.speed = name, False, None
        self.all_done = done
        self.part_runs = self.open_runs = self.part_done = 0
        self.t_run = None
        self._estimate()

    def full(self, name, points, done):
        """The full test follows for this part."""
        self.points[name] = points
        self.kind[name] = "full"
        self.all_done = done
        self.t_run = None
        self.part_runs = self.open_runs = self.part_done = 0
        self._estimate()

    def trim(self, done, points):
        """This part needs only this many points more."""
        self.points[self.now] = self.part_done + (done - self.all_done) \
            + points
        self._estimate()

    def more(self, points):
        self.points[self.now] += points
        self._estimate()

    def run(self, speed, done):
        """A run of the carriage starts; done: points finished so far."""
        t = self.clock()
        if self.t_run is not None and t - self.t_run < GAP_S:
            self.run_s += t - self.t_run
            self.run_n += 1
        if self.t_run is not None:
            self.open_runs += 1       # the one before is finished
        if done > self.all_done:
            self.part_done += done - self.all_done
            self.all_done = done
            self.part_runs += self.open_runs
            self.open_runs = 0
        self.t_run, self.speed, self.moving = t, speed, True
        self.runs += 1
        self._estimate()

    def save(self):
        self.saving, self.moving, self.speed = True, False, None
        self.left, self.t_left = TAIL_S, self.clock()

    # time ------------------------------------------------------------------
    def _estimate(self):
        def runs(name, seen_runs=0, seen_points=0):
            kind = self.kind[name]
            if kind == "check":
                return 1.0
            return (RUNS[kind] * RUNS_WEIGHT + seen_runs) / (
                RUNS_WEIGHT + seen_points)
        i = self.parts.index(self.now) if self.now else -1
        todo = sum(self.points[n] * runs(n) for n in self.parts[i + 1:])
        if self.now:
            per = runs(self.now, self.part_runs, self.part_done)
            points = max(0, self.points[self.now] - self.part_done)
            todo += max(points * per - self.open_runs, 1.0 if points else 0.0)
        one = ((STROKE_DRIVERS_S if self.mode == "drivers" else STROKE_S)
               * STROKE_WEIGHT + self.run_s) / (
            STROKE_WEIGHT + self.run_n)
        waits = len(self.parts) - (i + 1) + (0 if self.moving else 1
                                             if self.now else 0)
        self.left = todo * one + waits * PART_S + TAIL_S
        self.t_left = self.clock()

    def seconds_left(self):
        return max(1.0, self.left - (self.clock() - self.t_left))

    def status(self, stopping):
        left = self.seconds_left()
        gone = self.clock() - self.t0
        # never back, also when the full test follows for a part
        self.share = max(self.share, min(0.999, gone / (gone + left)))
        busy = self.now is not None and not self.saving
        return {
            "title": "Motor noise cancelling",
            "line": "Saving" if self.saving else "Testing the motor drivers"
            if self.mode == "drivers" else "Checking the result"
            if self.mode == "verification" else "Measuring the motors",
            "part": self.names[self.now] if busy else "",
            "picture": self.pictures[self.now]
            if busy and self.moving else "",
            "step": self.parts.index(self.now) + 1 if self.now else 1,
            "steps": len(self.parts),
            "parts": [self.names[n] for n in self.parts],
            "share": round(self.share, 3),
            "seconds_left": int(round(left)),
            "speed": self.speed,
            "stopping": bool(stopping),
            "stop": STOP}

    # result ----------------------------------------------------------------
    def result(self, ok, stopped, words, error=None):
        check = self.mode == "verification"
        drivers = self.mode == "drivers"
        less = percent_less([c for n, c in self.results.items()
                             if n not in self.kept])
        if stopped:
            ok = False
            text = STOPPED[self.mode]
        elif not ok:
            text = "The check did not finish. Nothing changed." if check \
                else "The test did not finish. The old settings stay in " \
                "use." if drivers else "The test did not finish. The old values stay in use."
        elif drivers and self.found is not None:
            text = "Better driver settings found for: %s." % join(
                self.found) if self.found else \
                "The present driver settings are the best ones."
        elif drivers and less is not None:
            text = "The new driver settings vibrate %d%% %s." % (
                abs(less), "less" if less > 0 else "more")
        elif less is None:
            ok = False
            text = "The check found no clear result." if check else \
                "The test found no clear result. The old values stay in use."
        elif less < 1:
            text = "The motors do not vibrate less."
        else:
            text = "The motors vibrate %d%% less." % less
        if ok and self.kept:
            text += " The old values stay in use for: %s." % join(
                [self.names[n] for n in self.parts if n in self.kept])
        out = {"time": int(time.time()), "ok": bool(ok),
               "stopped": bool(stopped), "text": text,
               "check": check, "seconds": int(round(self.clock() - self.t0)),
               "parts": [{"part": self.names[n],
                          "less": percent_less([self.results[n]])}
                         for n in self.parts if n in self.results
                         and n not in self.kept] if ok else []}
        if error and not ok and not stopped:
            out["reason"] = words.plain(
                str(error).strip().splitlines()[0])[:300]
        return out


def minutes(seconds):
    m = int(seconds / 60.0 + 0.5)
    return "less than a minute" if m < 1 else "about %d minute%s" % (
        m, "" if m == 1 else "s")


def load_last(folder):
    try:
        with open(os.path.join(folder, FILE)) as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("text"), str):
            return data
    except FileNotFoundError:
        pass
    except Exception:
        logging.exception("phase_correction: %s", FILE)
    return None


def save_last(folder, data):
    path = os.path.join(folder, FILE)
    try:
        os.makedirs(folder, exist_ok=True)
        with open(path + ".new", "w") as f:
            json.dump(data, f)
        os.replace(path + ".new", path)
    except Exception:
        logging.exception("phase_correction: %s", FILE)

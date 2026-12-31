# Measures the toolhead offsets several times, for the Sovol M1D.
# Version 3. Tested in simulation only.
#
# One run is Sovol's own calibration, unchanged. With 3 or 5 runs, the first one is
# Sovol's calibration too. After it, the printer homes, and every toolhead is fetched and
# measured again, without the bed. The result of each toolhead is the middle value of its
# runs. If the runs of a toolhead differ too much, nothing is saved: the values from
# before stay in use until a person chooses.
#
# This file is an addition. It changes none of Sovol's files and none of the macros. The
# commands are in offset_runs.cfg.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os, subprocess

COUNTS = (1, 3, 5)
# T0 is the zero point: if it moves, the offsets of all other toolheads change by the same
# amount. So the part that all toolheads share is taken out first, and is T0's. How far
# apart the runs may then lie, in mm, X and Y and then Z, for 3 and for 5 runs. 95 of 100
# honest measurements stay inside, from five runs in a row on one printer
LIMITS = {3: (.07, .04), 5: (.08, .04)}
SHARED_LIMITS = {3: (.05, .05), 5: (.06, .05)}
# For toolheads that were measured again alone: nothing can be taken out there
ALONE_LIMITS = {3: (.09, .06), 5: (.10, .06)}
ENOUGH = 3                  # toolheads, to tell T0's part from their own
STICKS_OUT = 5.             # pixels, about 0.055 mm. A clean nozzle has 4 at most
BLUR = 4.                   # pixels. A sharp picture has 1 to 2
METHODS_DIFFER = .06        # mm, Sovol's own limit between its two methods
SAFE_Y = 300.
FIT_TIME = 30.

def middle(values):
    v = sorted(values)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.

class OffsetRuns:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.images = config.get('img_dir', '/home/sovol/klipper/imgs')
        self.python = config.get('python', '/home/sovol/klippy-env/bin/python')
        self.touches = config.getint('touches', 3, minval=1, maxval=9)
        self.start_above = config.getfloat('start_above', 4., minval=3.5, maxval=10.)
        self.default = config.getint('default', 1)
        if self.default not in COUNTS:
            raise config.error("offset_runs: default has to be 1, 3 or 5")
        folder = os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file']))
        self.save_file = os.path.join(folder, 'offset_runs.saved')
        self.fit_file = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                     'offset_runs_fit.py')
        self.count, self.last, self.seconds = self.default, {}, 0.
        self._read()
        self.state = 'idle'         # idle, measuring, choose
        self.run = self.runs = 0
        self.head = -1
        self.data = {}              # toolhead: list of [x, y, z]
        self.old = {}               # toolhead: the values from before
        self.notes = {}             # toolhead: 'dirty', 'blur'
        self.together = {}          # toolhead: number of the measurement it was in
        self.scale = None           # mm in a pixel
        for name, func, text in (
                ('OFFSET_RUNS', self.cmd_OFFSET_RUNS,
                 "How many times Toolhead Offsets measures: COUNT=1, 3 or 5"),
                ('TOOLHEAD_OFFSETS', self.cmd_TOOLHEAD_OFFSETS,
                 "Measure the toolhead offsets, as many times as chosen"),
                ('OFFSET_RUNS_SAVE', self.cmd_SAVE,
                 "Save the middle values although the runs differ"),
                ('OFFSET_RUNS_AGAIN', self.cmd_AGAIN,
                 "Measure only the toolheads whose runs differ again"),
                ('OFFSET_RUNS_KEEP', self.cmd_KEEP,
                 "Keep the offsets from before")):
            self.gcode.register_command(name, func, desc=text)

    # The choice and the last result, over a restart
    def _read(self):
        try:
            with open(self.save_file) as f:
                saved = json.load(f)
            if saved.get('count') in COUNTS:
                self.count = saved['count']
            if isinstance(saved.get('last'), dict):
                self.last = saved['last']
            self.seconds = float(saved.get('seconds') or 0.)
        except FileNotFoundError:
            pass
        except Exception:
            logging.exception("offset_runs: can't read %s", self.save_file)
    def _write(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump({'count': self.count, 'last': self.last,
                           'seconds': self.seconds}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(self.save_file + '.new', self.save_file)
        except Exception:
            logging.exception("offset_runs: can't write %s", self.save_file)

    # Small helpers
    def _g(self, script):
        self.gcode.run_script_from_command(script)
    def _tool(self, head):
        tool = self.printer.lookup_object('tool T%d' % head, None)
        if tool is None:
            raise self.gcode.error("Toolhead Offsets: T%d isn't set up" % head)
        return tool
    def _get(self, head):
        t = self._tool(head)
        return [float(t.gcode_x_offset or 0.), float(t.gcode_y_offset or 0.),
                float(t.gcode_z_offset or 0.)]
    def _put(self, values):
        # Into use, and ready for SAVE_CONFIG, as Sovol's APPLY_TOOL_OFFSET does it
        changer = self.printer.lookup_object('toolchanger', None)
        for head, (x, y, z) in values.items():
            tool = self._tool(head)
            tool.gcode_x_offset, tool.gcode_y_offset = x, y
            tool.gcode_z_offset = z
            if changer is not None:
                changer.refresh_tool_offset_transform(tool)
            self._g("APPLY_TOOL_OFFSET NOZZLE=%d INCLUDE_Z=1" % head)
    def _heads(self):
        saved = self.printer.lookup_object('save_variables').get_status(None)
        active = saved['variables'].get('active_nozzles', [1] * 7)
        return [i for i in range(1, 7) if active[i]]
    def _homed(self):
        now = self.reactor.monotonic()
        homed = self.printer.lookup_object('toolhead').get_status(now)['homed_axes']
        return all(a in homed for a in 'xyz')
    def _refuse_in_print(self, gcmd):
        now = self.reactor.monotonic()
        stats = self.printer.lookup_object('print_stats', None)
        if stats is not None and stats.get_status(now)['state'] in ('printing', 'paused'):
            raise gcmd.error("Toolhead Offsets can't run during a print")
    def _places(self):
        v = self.printer.lookup_object('gcode_macro _TOOL_LOCATE_XYZ').variables
        return {n: float(v[n]) for n in ('t0_x', 't0_y', 't6_x', 't6_y',
                                         'cal_x', 'cal_y', 'cal_z')}

    # Pictures
    def _look(self, names):
        # The program runs beside Klipper, on the processors that Klipper doesn't use
        paths = [os.path.join(self.images, n) for n in names]
        cmd = [self.python, self.fit_file] + paths
        if os.path.exists('/usr/bin/taskset'):
            cmd = ['/usr/bin/taskset', '-c', '2,3'] + cmd
        if os.path.exists('/usr/bin/chrt'):
            # Else it would have the very high priority that Klipper has
            cmd = ['/usr/bin/chrt', '--other', '0'] + cmd
        env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
        try:
            job = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, env=env)
        except Exception as e:
            raise self.gcode.error("Toolhead Offsets: can't look at the picture (%s)" % e)
        end = self.reactor.monotonic() + FIT_TIME
        while job.poll() is None:
            if self.reactor.monotonic() > end or self.printer.is_shutdown():
                job.kill()
                job.wait()
                raise self.gcode.error("Toolhead Offsets: looking at the picture took"
                                       " too long")
            self.reactor.pause(self.reactor.monotonic() + .05)
        try:
            found = [json.loads(l) for l in job.stdout.read().decode().splitlines()]
        finally:
            job.stdout.close()
        if len(found) != len(names):
            raise self.gcode.error("Toolhead Offsets: can't look at the picture")
        return found
    def _centre(self, head, found):
        if 'error' in found:
            raise self.gcode.error("Toolhead Offsets: %s of T%d. Clean the nozzle and the"
                                   " camera, then start again" % (found['error'], head))
        if found['sticks_out'] > STICKS_OUT:
            self.notes[head] = 'dirty'
        elif found['blur'] > BLUR:
            self.notes.setdefault(head, 'blur')
        return found['x'], found['y']
    def _photo(self, head, x, y):
        name = 'nozzle_%d_R.jpg' % head
        path = os.path.join(self.images, name)
        # An old picture must never count as a new one
        if os.path.exists(path):
            os.remove(path)
        # Always from the same side: the Y axis stops 0.02 mm away if it comes from the
        # other one
        self._g("SET_AXIS_LIMIT AXIS=Y MAX=375.0\nG90\n"
                "MOVE_TO_MACHINE_POSITION Y=%.1f F=6000\n"
                "X_Y_MOVE_CAPTRUE X=%.6f Y=%.6f SPEED=6000 INDEX=%d SUFFIX=\"_R\""
                % (SAFE_Y, x, y, head))
        if not os.path.exists(path):
            raise self.gcode.error("Toolhead Offsets: the camera gave no picture of T%d"
                                   % head)
        return self._centre(head, self._look([name])[0])

    # The first run is Sovol's. Its pictures give the scale, and its first centres
    def _first(self, heads):
        names = ['nozzle_0.jpg', 'nozzle_0_A.jpg', 'nozzle_0_B.jpg']
        for h in heads:
            names += ['nozzle_%d.jpg' % h, 'nozzle_%d_A.jpg' % h]
        found = self._look(names)
        c = [self._centre(int(n[7]), f) for n, f in zip(names, found)]
        # The A pictures are 1 mm further in X, and B is 1 mm further in Y. The middle
        # value of all, because each has the error of one short move
        px = middle([abs(c[1][0] - c[0][0])]
                    + [abs(c[4 + 2 * i][0] - c[3 + 2 * i][0]) for i in range(len(heads))])
        py = abs(c[2][1] - c[0][1])
        if not (50. < px < 150. and .95 < px / py < 1.05):
            raise self.gcode.error("Toolhead Offsets: the scale of the camera is wrong"
                                   " (%.1f and %.1f pixels in a mm)" % (px, py))
        self.scale = (1. / px, 1. / py)
        for i, h in enumerate(heads):
            theirs = self._get(h)
            x, y = self._offset(c[3 + 2 * i], c[0])
            if max(abs(x - theirs[0]), abs(y - theirs[1])) > METHODS_DIFFER:
                raise self.gcode.error("Toolhead Offsets: the picture of T%d isn't clear."
                                       " Clean its nozzle and start again" % h)
            self.data[h] = [[x, y, theirs[2]]]
    def _offset(self, centre, reference):
        p = self._places()
        return (p['t6_x'] - p['t0_x'] + (centre[0] - reference[0]) * self.scale[0],
                p['t6_y'] - p['t0_y'] + (centre[1] - reference[1]) * self.scale[1])

    # One more run: T0 and then each toolhead, only the picture and the height
    def _height(self, head):
        p = self._places()
        touch = self.printer.lookup_object('tools_calibrate')
        self._g("M400\nMOVE_TO_MACHINE_POSITION Z=%.3f F=6000\nG90\n"
                "G1 X%.3f Y%.1f F6000\nG1 Y%.3f F6000\nM400"
                % (p['cal_z'], p['cal_x'], SAFE_Y, p['cal_y']))
        # Sovol comes down from 10 mm at 0.5 mm/s. The height is known by now
        low = touch.sensor_z + self.start_above
        if low < p['cal_z']:
            self._g("MOVE_TO_MACHINE_POSITION Z=%.3f F=300\nM400" % low)
        self._g("G4 P500\n" + ("TOOL_CALIBRATE_TOOL_OFFSET" if head
                               else "TOOL_LOCATE_SENSOR"))
        z = touch.last_z_result
        self._g("MOVE_TO_MACHINE_POSITION Z=%.3f F=600\n"
                "MOVE_TO_MACHINE_POSITION Y=%.1f F=6000\nM400\nNC_RESTORE_AXIS_LIMIT"
                % (p['cal_z'], SAFE_Y))
        return z
    def _home(self):
        # As after a restart: the motor that lifts T0 finds its switch again too
        self._g("_T_INNER T=0 MAP=0\nM400\nMOVE_TO_MACHINE_POSITION Z=10 F=600\nG90\n"
                "G0 X154.5 Y148.5 F9000\nSETUP_EXTRUDER_Z\nM400\nG28\n"
                "SET_VELOCITY_LIMIT ACCEL=2000 ACCEL_TO_DECEL=500")
    def _once_more(self, heads):
        start = self.reactor.monotonic()
        self._home()
        p = self._places()
        self.head = 0
        self._g("_T_INNER T=0 MAP=0\nM400")
        reference = self._photo(0, p['t0_x'], p['t0_y'])
        self._height(0)
        found = {}
        for head in heads:
            self.head = head
            # Without the 3 mm push of cold filament that Sovol's calibration has: it
            # changes 0.02 mm at most, and could grind the filament
            self._g("_T_INNER T=%d MAP=0\nM400" % head)
            centre = self._photo(head, p['t6_x'], p['t6_y'])
            x, y = self._offset(centre, reference)
            # The height is measured at the right place, as in Sovol's calibration
            tool = self._tool(head)
            tool.gcode_x_offset, tool.gcode_y_offset = x, y
            self._g("SYNC_ACTIVE_TOOL_OFFSET_RUNTIME AXES=XY\nM400")
            found[head] = (centre, self._height(head))
        # T0 moves by up to 0.02 mm in Y during a run. So look at it again, and give
        # each toolhead the place T0 had at its time
        self.head = 0
        self._g("_T_INNER T=0 MAP=0\nM400")
        end = self._photo(0, p['t0_x'], p['t0_y'])
        for i, head in enumerate(heads):
            part = (i + 1.) / (len(heads) + 1.)
            centre, z = found[head]
            x, y = self._offset(centre, [a + (b - a) * part
                                         for a, b in zip(reference, end)])
            self.data[head].append([x, y, z])
        self.head = -1
        if len(heads) == len(self._heads()):
            self.seconds = round(self.reactor.monotonic() - start, 1)
    def _more(self, heads, total):
        touch = self.printer.lookup_object('tools_calibrate').probe_multi_axis
        samples = touch.samples
        self._g("STOP_CROWSNEST\nSET_VELOCITY_LIMIT ACCEL=2000 ACCEL_TO_DECEL=500")
        try:
            touch.samples = self.touches
            while min(len(self.data[h]) for h in heads) < total:
                self.run = min(len(self.data[h]) for h in heads) + 1
                self.gcode.respond_info("Toolhead Offsets: run %d of %d"
                                        % (self.run, total))
                self._once_more(heads)
            self._g("PRIMARY_PRINT")
        finally:
            touch.samples = samples
            self.head = -1
            if not self.printer.is_shutdown():
                for line in ("START_CROWSNEST",
                             "SET_VELOCITY_LIMIT ACCEL=10000 ACCEL_TO_DECEL=2500"):
                    try:
                        self._g(line)
                    except Exception:
                        logging.exception("offset_runs: %s", line)

    # What the runs say
    def _shared(self, group):
        # What T0 did in each run: the middle of the changes of all toolheads. None if
        # too few were measured together
        runs = [self.data[h] for h in self.data if self.together.get(h) == group]
        if len(runs) < ENOUGH:
            return None
        away = [[[v[a] - middle([w[a] for w in r]) for a in range(3)] for v in r]
                for r in runs]
        return [[middle([r[i][a] for r in away]) for a in range(3)]
                for i in range(len(runs[0]))]
    def _row(self, runs, value, spread, limits, old, note):
        xy, z = limits.get(self.runs, limits[3])
        return {'runs': [[round(v, 4) for v in r] for r in runs],
                'value': [round(v, 6) for v in value],
                'old': [round(v, 4) for v in old], 'spread': spread,
                'differs': [a for a, s, l in zip('XYZ', spread, (xy, xy, z)) if s > l],
                'note': note}
    def _spread(self, runs):
        return [round(max(v) - min(v), 4) for v in zip(*runs)]
    def _result(self, head):
        runs = self.data[head]
        shared, limits = self._shared(self.together.get(head)), LIMITS
        own = runs
        if shared is None:
            limits = ALONE_LIMITS
        else:
            own = [[v - s for v, s in zip(r, t)] for r, t in zip(runs, shared)]
        return self._row(runs, [middle(v) for v in zip(*runs)], self._spread(own),
                         limits, self.old.get(head, []), self.notes.get(head, ''))
    def _results(self):
        heads = [h for h in sorted(self.data) if len(self.data[h]) > 1]
        res = {}
        # T0's row: how far the zero point moved in each run. Its offset is always 0
        rows = [t for t in (self._shared(g) for g in
                            {self.together.get(h) for h in heads}) if t] if heads else []
        if rows:
            res['T0'] = self._row(rows[0], [0., 0., 0.], self._spread(rows[0]),
                                  SHARED_LIMITS, [0., 0., 0.], self.notes.get(0, ''))
        for h in heads:
            res['T%d' % h] = self._result(h)
        return res
    def _differ(self):
        return [int(n[1:]) for n, r in sorted(self._results().items()) if r['differs']]

    def _calibrate(self, gcmd, work):
        # Every toolhead change of a calibration is at Sovol's speed. If our part for the
        # change speed is there, it does that, and gives the chosen speed back
        speed = self.printer.lookup_object('head_change_speed', None)
        wrap = getattr(speed, '_calibration', None)
        if wrap is None:
            return work(gcmd)
        return wrap('TOOLHEAD_OFFSETS', work)(gcmd)
    def _measure(self, gcmd, work):
        self.state = 'measuring'
        done = False
        try:
            self._calibrate(gcmd, work)
            done = True
        finally:
            # Until something is saved, the values from before count. Also after an error
            self.state = 'idle'
            if self.old and not self.printer.is_shutdown():
                try:
                    self._put(self.old)
                except Exception:
                    logging.exception("offset_runs: can't put the old offsets back")
                    if done:
                        raise
            if not done:
                self.data, self.run = {}, 0
        self._decide()
    def _decide(self):
        for head, note in sorted(self.notes.items()):
            self.gcode.respond_info(
                "Toolhead Offsets: something sticks out at the edge of T%d's nozzle. It"
                " isn't counted, but clean the nozzle" % head if note == 'dirty' else
                "Toolhead Offsets: the picture of T%d isn't sharp. Clean the calibration"
                " camera" % head)
        for name, r in self._results().items():
            self.gcode.respond_info(
                "%s: X %.3f, Y %.3f, Z %.3f. Largest difference: X %.3f, Y %.3f, Z %.3f"
                % ((name,) + tuple(r['value']) + tuple(r['spread'])))
        differ = self._differ()
        if differ:
            self.state = 'choose'
            self.gcode.respond_info(
                "Toolhead Offsets: the measurements of %s differ too much. Nothing is"
                " saved yet. OFFSET_RUNS_AGAIN measures them again, OFFSET_RUNS_SAVE"
                " saves the middle values, OFFSET_RUNS_KEEP keeps the offsets from before"
                % " and ".join("T%d" % h for h in differ))
            return
        self._save()
    def _save(self):
        self._put({h: middle_of for h, middle_of in
                   ((h, [middle(v) for v in zip(*self.data[h])]) for h in self.data)})
        self.last = {'runs': self.runs, 'toolheads': self._results()}
        self.together = {}
        self._write()
        self.state, self.data, self.old = 'idle', {}, {}
        self._g("SAVE_CONFIG")

    def cmd_OFFSET_RUNS(self, gcmd):
        count = gcmd.get_int('COUNT', None)
        if count is not None:
            if count not in COUNTS:
                raise gcmd.error("COUNT has to be 1, 3 or 5")
            self.count = count
            self._write()
        gcmd.respond_info("Toolhead Offsets measures %s" % (
            "one time" if self.count == 1 else "%d times" % self.count))
    def cmd_TOOLHEAD_OFFSETS(self, gcmd):
        runs = gcmd.get_int('RUNS', self.count)
        if runs not in COUNTS:
            raise gcmd.error("RUNS has to be 1, 3 or 5")
        self._refuse_in_print(gcmd)
        self.data, self.old, self.notes, self.last = {}, {}, {}, {}
        self.state, self.run, self.runs = 'idle', 1, runs
        # The screen takes a filled one as a success, also after a restart
        self._write()
        if runs == 1:
            self._g("TOOL_LOCATE")
            return
        heads = self._heads()
        old = {h: self._get(h) for h in heads}
        self.together = {h: 1 for h in heads}
        def work(gcmd):
            self.old = old
            self.gcode.respond_info("Toolhead Offsets: run 1 of %d" % runs)
            self._g("_TOOL_LOCATE")
            self._first(heads)
            self._more(heads, runs)
        self._measure(gcmd, work)
    def _need_choice(self, gcmd):
        if self.state != 'choose':
            raise gcmd.error("Toolhead Offsets: there is nothing to choose now")
    def cmd_SAVE(self, gcmd):
        self._need_choice(gcmd)
        self._refuse_in_print(gcmd)
        self._save()
    def cmd_KEEP(self, gcmd):
        self._need_choice(gcmd)
        self.state, self.data, self.old = 'idle', {}, {}
        gcmd.respond_info("Toolhead Offsets: the offsets from before stay")
    def cmd_AGAIN(self, gcmd):
        self._need_choice(gcmd)
        self._refuse_in_print(gcmd)
        if not self._homed():
            raise gcmd.error("The motors were off since the measurement. Start Toolhead"
                             " Offsets again")
        heads = self._differ()
        if 0 in heads:
            # The zero point moved: that is in every offset
            heads = sorted(self.data)
        kept, kept_together = dict(self.data), dict(self.together)
        again = max(self.together.values()) + 1
        def work(gcmd):
            for h in heads:
                self.data[h] = []
                self.notes.pop(h, None)
                self.together[h] = again
            self.notes.pop(0, None)
            self._more(heads, self.runs)
        try:
            self._measure(gcmd, work)
        except Exception:
            # The first measurements are still good for a choice
            if not self.printer.is_shutdown():
                self.data, self.together = kept, kept_together
                self.state = 'choose'
            raise

    def _run_seconds(self):
        # Measured, or worked out from the times of Sovol's calibration
        return self.seconds if self.seconds > 60. else 105. + 45. * len(self._heads())
    def get_status(self, eventtime):
        waiting = self.state == 'choose'
        return {'count': self.count, 'counts': list(COUNTS), 'state': self.state,
                'run': self.run, 'runs': self.runs, 'toolhead': self.head,
                'differ': ['T%d' % h for h in self._differ()] if waiting else [],
                'results': self._results() if waiting else {},
                'limit': list(LIMITS.get(self.runs, LIMITS[3])),
                'run_seconds': self._run_seconds(),
                'last': self.last}

def load_config(config):
    return OffsetRuns(config)

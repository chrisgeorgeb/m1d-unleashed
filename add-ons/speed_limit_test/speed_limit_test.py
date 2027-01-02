# How hard can the X and Y motors accelerate before they lose steps? For the Sovol M1D.
# Version 3. A question about the bed that ends without "clear" is no fault
#
# SPEED_LIMIT_TEST BED=EMPTY drives fast on the empty bed, first with 10,000 mm/s^2
# and then 1,000 harder each round, up to 15,000 (or MAX=). Each round has three short
# groups of moves with each carriage: left-right, front-back and diagonal. After each
# group it homes again (X, or X and Y). The steps sent since the homing before must fit
# what the home switches say. The first group that doesn't fit ends the test, so a
# motor that slips runs on for a few seconds at most. FROM= starts with a harder round,
# but not harder than one that passed before.
# SPEED_LIMIT_STOP ends it within a second or two. It heats nothing, feeds nothing and
# changes no setting. The place in the test is saved before each group, so that the
# result is still there after an emergency stop or with the power off.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [speed_limit_test] section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os, time

MOTORS = {'stepper_x': "T0's left-right motor",
          'dual_carriage': "the T1 to T6 left-right motor",
          'stepper_y': "a front-back motor", 'stepper_y1': "a front-back motor"}
MOTOR_AXIS = {'stepper_x': 'X', 'dual_carriage': 'X', 'stepper_y': 'Y',
              'stepper_y1': 'Y'}
# The moves, and what is homed after them. Homing Y alone would leave Sovol's changer
# without an active head, so Y is always homed together with X.
GROUPS = [('left-right', 'X'), ('front-back', 'XY'), ('diagonal', 'XY')]
START, STEP, LIMIT = 10000, 1000, 15000
ROUND_TIME = 110.         # seconds, for the time left until a round is done
MARGIN = .8               # of the hardest round that passed

NO_ANSWER = "nobody answered the question about the bed"

class Stop(Exception):
    pass

class Problem(Exception):
    pass

class SpeedLimitTest:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        # Both carriages reach this area with room to spare
        self.x_range = config.getfloatlist('x_range', (60., 240.), count=2)
        self.y_range = config.getfloatlist('y_range', (60., 240.), count=2)
        self.height = config.getfloat('height', 60., minval=20., maxval=150.)
        self.speed = config.getfloat('speed', 600., above=0.)
        # A motor that slips moves by about 0.8 mm. The switches repeat far better.
        self.tolerance = config.getfloat('tolerance', 0.5, above=0.)
        folder = os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file']))
        self.save_file = os.path.join(folder, 'speed_limit_test.saved')
        self.last = self._after_stop(self._read_saved())
        self.stop_reason = None
        self._reset('idle')
        self.gcode.register_command('SPEED_LIMIT_TEST',
                                    self.cmd_SPEED_LIMIT_TEST,
                                    desc=self.cmd_SPEED_LIMIT_TEST_help)
        self.gcode.register_command('SPEED_LIMIT_STOP',
                                    self.cmd_SPEED_LIMIT_STOP,
                                    desc=self.cmd_SPEED_LIMIT_STOP_help)
    def _reset(self, state, levels=()):
        self.state, self.levels = state, list(levels)
        self.accel = None
        self.rounds = []          # accel, error, passed, head, moves (the worst)
        self.at = None            # accel, head, moves: what is tested now
        self.problem = ''
        self.driving_since = self.round_done = self.reactor.monotonic()
    def _status(self, name):
        obj = self.printer.lookup_object(name, None)
        return {} if obj is None else obj.get_status(self.reactor.monotonic())
    def is_running(self):
        return self.state in ('homing', 'running', 'checking')
    def _shared_head(self):
        # The head on the other carriage: the one it holds, or the first that fits
        changer = self._status('nozzle_changer')
        if changer.get('has_nozzle_attached'):
            return changer.get('current_nozzle_id')
        active = self._status('save_variables').get('variables', {}).get(
            'active_nozzles') or []
        fitted = [h for h in range(1, 7) if h >= len(active) or active[h]]
        return fitted[0] if fitted else None
    cmd_SPEED_LIMIT_TEST_help = ("Find the acceleration at which X or Y loses"
                                 " steps. BED=EMPTY confirms that the bed is empty")
    def cmd_SPEED_LIMIT_TEST(self, gcmd):
        if self.is_running():
            raise gcmd.error("The speed limit test is already running")
        if gcmd.get('BED', '').strip().upper() != 'EMPTY':
            raise gcmd.error("The speed limit test drives fast across the bed."
                             " Clear it, then send SPEED_LIMIT_TEST BED=EMPTY")
        first = gcmd.get_int('FROM', START, minval=START, maxval=30000)
        limit = gcmd.get_int('MAX', max(LIMIT, first), minval=first,
                             maxval=30000)
        known = (self.last or {}).get('best') or START
        if first > known:
            raise gcmd.error("SPEED_LIMIT_TEST can start at %d at most, the hardest"
                             " round that passed before" % (known,))
        state = self._status('print_stats').get('state')
        feeder = self._status('auxiliary_feed')
        torture = self._status('head_torture_test')
        if state in ('printing', 'paused'):
            raise gcmd.error("The speed limit test can't start: a print is %s"
                             % (state,))
        if (feeder.get('loading') or feeder.get('unloading')
            or torture.get('running')):
            raise gcmd.error("The speed limit test can't start: the printer is busy")
        self.stop_reason = None
        levels = list(range(first, limit + 1, STEP))
        if levels[-1] < limit:
            levels.append(limit)
        self._reset('homing', levels)
        gcmd.respond_info(
            "Speed limit test: %d rounds, up to %d mm/s2, about %d minutes. It is"
            " loud. SPEED_LIMIT_STOP ends it, and the emergency stop works as"
            " always" % (len(self.levels), self.levels[-1],
                         round(ROUND_TIME * len(self.levels) / 60. + 1.)))
        self.reactor.register_callback(self._run)
    cmd_SPEED_LIMIT_STOP_help = "End the speed limit test after this drive"
    def cmd_SPEED_LIMIT_STOP(self, gcmd):
        if not self.is_running():
            gcmd.respond_info("The speed limit test isn't running")
            return
        self.stop_reason = "you stopped it"
    # The test
    def _run(self, eventtime):
        toolhead = self.printer.lookup_object('toolhead')
        before = toolhead.max_velocity, toolhead.max_accel
        state, problem = 'failed', ''
        try:
            self._script("G28\nTURN_OFF_HEATERS\nM400")
            homed = self._status('toolhead').get('homed_axes', '').lower()
            if not all([a in homed for a in 'xyz']):
                raise Problem("homing didn't finish")
            shared = self._shared_head()
            start = self._positions()
            self.driving_since = self.reactor.monotonic()
            for accel in self.levels:
                self.accel, worst = accel, (0., None, None, None)
                for head in [0] + ([shared] if shared else []):
                    for moves, axes in GROUPS:
                        # Checked before each head change: with a slipped motor,
                        # the head would miss its dock
                        self.at = {'accel': accel, 'head': head, 'moves': moves}
                        self._write_place()
                        self.state = 'running'
                        self._drive(accel, head, moves, before)
                        self.state = 'checking'
                        error, motor = self._check(start, axes)
                        if error >= worst[0]:
                            worst = error, motor, head, moves
                        if error > self.tolerance:
                            break
                        # The next drive counts from this homing
                        now = self._positions()
                        start.update({n: p for n, p in now.items()
                                      if MOTOR_AXIS[n] in axes})
                    if worst[0] > self.tolerance:
                        break
                if not self._note(accel, *worst):
                    break
            state = 'done'
        except Stop as e:
            state, problem = 'stopped', str(e)
        except (Problem, self.printer.command_error) as e:
            problem = str(e)
            if self.printer.is_shutdown() and self.at is not None:
                # Most likely the emergency stop
                state, problem = 'stopped', self._where(self.at)
        except Exception as e:
            logging.exception("speed_limit_test")
            problem = "the test itself went wrong: %s" % (e,)
        try:
            toolhead.set_max_velocities(before[0], before[1], None, None)
            if self.rounds and not self.rounds[-1]['passed']:
                # A motor slipped, so nothing may trust the old place
                self._script("M84", check=False)
        except Exception:
            logging.exception("speed_limit_test: end")
        self._finish(state, problem)
    def _script(self, script, check=True):
        with self.gcode.get_mutex():
            if check:
                if self.printer.is_shutdown():
                    raise Problem("the printer has shut down")
                if self.stop_reason is not None:
                    raise Stop(self.stop_reason)
                if self._status('print_stats').get('state') in (
                    'printing', 'paused'):
                    raise Stop("a print was started")
            try:
                self.gcode.run_script_from_command(script)
            except self.printer.command_error as e:
                # The bed question before a homing ended without "clear": no fault
                if str(e).startswith("Bed check: stopped"):
                    raise Stop(self.stop_reason or "the bed isn't clear")
                if str(e).startswith("Bed check: nobody answered"):
                    raise Stop(self.stop_reason or NO_ANSWER)
                raise
    def _limits(self, accel, velocity):
        return "SET_VELOCITY_LIMIT VELOCITY=%d ACCEL=%d" % (velocity, accel)
    def _where(self, at):
        return "the printer stopped at %d mm/s2, in the %s moves of T%d" % (
            at['accel'], at['moves'], at['head'])
    def _path(self, moves):
        x0, x1 = self.x_range
        y0, y1 = self.y_range
        xm, ym = (x0 + x1) / 2., (y0 + y1) / 2.
        # The first point is driven to gently. Long moves reach full speed, short
        # ones turn round while the motors still work hard.
        if moves == 'left-right':
            return ([(x0, ym)] + [(x1, ym), (x0, ym)] * 3
                    + [(x0 + 25., ym), (x0, ym)] * 5)
        if moves == 'front-back':
            return ([(xm, y0)] + [(xm, y1), (xm, y0)] * 3
                    + [(xm, y0 + 25.), (xm, y0)] * 5)
        return [(x0, y0)] + [(x1, y1), (x0, y1), (x1, y0), (x0, y0)] * 2
    def _drive(self, accel, head, moves, before):
        # Head changes and the way to the start go at the usual acceleration
        path = self._path(moves)
        usual = self._limits(before[1], before[0])
        self._script("%s\nG90\nG1 Z%.1f F600\n_T_INNER T=%d MAP=0\n"
                     "G90\nG1 X%.1f Y%.1f F9000\nM400" % (
                         (usual, self.height, head) + path[0]))
        lines = ["G1 X%.1f Y%.1f F%d" % (x, y, self.speed * 60.)
                 for x, y in path[1:]]
        # In parts, so that a stop doesn't wait long
        for i in range(0, len(lines), 8):
            self._script("%s\nG90\n%s\nM400\n%s" % (
                self._limits(accel, max(before[0], self.speed)),
                '\n'.join(lines[i:i+8]), usual))
    def _positions(self):
        toolhead = self.printer.lookup_object('toolhead')
        toolhead.wait_moves()
        toolhead.flush_step_generation()
        return {s.get_name(): (s.get_mcu_position() * s.get_step_dist()
                               - s.get_commanded_position())
                for s in toolhead.get_kinematics().get_steppers()
                if s.get_name() in MOTORS}
    def _check(self, start, axes):
        # Quicker homing drives near the switch at speed, trusting the steps. Here
        # that is the question, so this homing goes all the way slowly
        quick = self.printer.lookup_object('quick_home', None)
        if quick is not None and isinstance(getattr(quick, 'known', None), dict):
            for axis in list(quick.known):
                if axis.lower() != 'z':
                    quick.known.pop(axis)
        self._script("G28 %s\nM400" % (' '.join(axes),), check=False)
        end = self._positions()
        errors = {n: abs(end[n] - start[n]) for n in start
                  if n in end and MOTOR_AXIS[n] in axes}
        if not errors:
            raise Problem("this Klipper doesn't show the motor positions")
        worst = max(errors, key=errors.get)
        return errors[worst], worst
    def _note(self, accel, error, motor, head, moves):
        passed = error <= self.tolerance
        self.round_done = self.reactor.monotonic()
        self.rounds.append({'accel': accel, 'error': round(error, 2),
                            'passed': passed, 'head': head, 'moves': moves})
        if not passed:
            self.problem = ("%s lost its place by %.1f mm at %d mm/s2, in the %s"
                            " moves of T%d" % (MOTORS[motor], error, accel, moves,
                                               head))
        self.gcode.respond_info("%d mm/s2: %s" % (
            accel, "fine (%.2f mm)" % (error,) if passed else self.problem))
        return passed
    def _best(self):
        passed = [r['accel'] for r in self.rounds if r['passed']]
        return max(passed) if passed else None
    def _advice(self):
        best = self._best()
        # In steps of 500, and never less than what is in use today
        return None if best is None else max(START, int(best * MARGIN) // 500 * 500)
    def _figures(self):
        return {'rounds': [dict(r) for r in self.rounds], 'best': self._best(),
                'advice': self._advice(), 'problem': self.problem}
    def _finish(self, state, problem):
        if state == 'done':
            state = 'limit' if self.problem else 'passed'
        else:
            self.problem = problem
        self.state, self.accel, self.at = state, None, None
        self.last = dict(self._figures(), state=state, finished=int(time.time()))
        self._write_saved()
        best = self._best()
        lines = [{'passed': "Speed limit test: every round was fine",
                  'limit': "Speed limit test: found the limit, " + self.problem,
                  'stopped': "Speed limit test stopped: " + problem,
                  'failed': "Speed limit test FAILED: " + problem}[state]]
        if best is not None:
            lines.append("Hardest round without a slip: %d mm/s2. Suggested travel"
                         " acceleration in the slicer: %d" % (best, self._advice()))
        elif state == 'limit':
            lines.append("Even today's acceleration slipped. Check the belts and"
                         " the rails")
        self.gcode.respond_info('\n'.join(lines))
    def _read_saved(self):
        try:
            with open(self.save_file) as f:
                saved = json.load(f)
            return saved if isinstance(saved, dict) else None
        except FileNotFoundError:
            return None
        except Exception:
            logging.exception("speed_limit_test: can't read the last result")
            return None
    def _after_stop(self, saved):
        # The printer went off or was stopped during a test
        if saved and saved.get('state') == 'running':
            try:
                saved['state'] = 'stopped'
                saved['problem'] = self._where(saved.pop('at'))
            except Exception:
                logging.exception("speed_limit_test: can't use the last result")
                return None
        return saved
    def _write_place(self):
        # self.last keeps the finished result until this test has one
        self._write_saved(dict(self._figures(), state='running', at=self.at,
                               finished=int(time.time())))
    def _write_saved(self, saved=None):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump(saved or self.last, f)
            os.replace(self.save_file + '.new', self.save_file)
        except Exception:
            logging.exception("speed_limit_test: can't save the result")
    def get_status(self, eventtime):
        running = self.is_running()
        res = self._figures()
        left = None
        if running:
            each, done = ROUND_TIME, len(self.rounds)
            if done:
                each = (self.round_done - self.driving_since) / done
            left = max(5, int(each * (len(self.levels) - done)))
            if done:
                left = max(5, left - int(eventtime - self.round_done))
        res.update({'state': self.state, 'running': running,
                    'stopping': running and self.stop_reason is not None,
                    'accel': self.accel, 'at': self.at, 'levels': self.levels,
                    'seconds_left': left, 'last': self.last})
        return res

def load_config(config):
    return SpeedLimitTest(config)

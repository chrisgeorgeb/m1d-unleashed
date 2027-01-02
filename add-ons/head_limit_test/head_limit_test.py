# Find the fastest safe head change of a Sovol M1D.
# Version 2
#
# HEAD_LIMIT_TEST BED=EMPTY starts at the gentle speeds and raises one setting at a
# time. It stops at the first failure:
#  1. acceleration and travel speed, in the open, away from the docks. Each step
#     drives harder than the value it is for (see DRIVE_MARGIN and SPEED_MARGIN)
#  2. the speed into the docks, one change at a time. X and Y are homed after every
#     change, so that no change starts from a place that hasn't been checked
#  3. a margin is taken off, and every pair of heads is changed once at the result
# HEAD_LIMIT_STOP ends it after the current step. HEAD_LIMIT_SAVE keeps the result as
# the level "tuned" of head_change_speed. Nothing is kept without it.
#
# After a failure the heaters and the motors are off. HEAD_LIMIT_TEST BED=EMPTY
# CONTINUE=1 goes on, and stays below the value that failed.
#
# What it can't see: how well a head is seated (no sensor), wear of the docks, and one
# front-back motor that slips while the one with the switch doesn't. So it never
# raises the speed that seats a head, and somebody has to stay beside the printer.
#
# This file is an addition. It changes none of Sovol's files. It needs
# head_change_speed.py version 3, and it is only loaded if the configuration has a
# [head_limit_test] section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os, random, time

MOTORS = {'stepper_x': "T0's left-right motor",
          'dual_carriage': "the T1 to T6 left-right motor",
          'stepper_y': "a front-back motor", 'stepper_y1': "a front-back motor"}
# The steps, from Sovol's own speeds up to the limits of the macros. The units are
# those of [gcode_macro _FASTER_SWAP]: mm/min, and mm/s^2 for swap_accel
STEPS = {'swap_accel': [5000, 7500, 10000, 11000],
         'travel_speed': [18000, 24000, 30000],
         'dock_speed': [1200, 1800, 2400, 3000]}
ORDER = ['swap_accel', 'travel_speed', 'dock_speed']
WORDS = {'swap_accel': "acceleration", 'travel_speed': "travel speed",
         'dock_speed': "docking speed", 'seat_speed': "seating speed"}
DRIVE_MARGIN = 1.25       # the open drive accelerates this much harder
SPEED_MARGIN = 1.2        # and drives this much faster
DOCK_MARGIN = .8          # of the fastest docking that passed
CONFIRM_GROUP = 7         # changes between two homings in the last part
NUDGES_MORE = 1           # extra lock nudges allowed over the first dock step
LATE = 'Timer too close'
BUMP = 'Collision avoidance ignored'
# Seconds, for the time left
DRIVE_TIME, CHANGE_TIME, CONFIRM_TIME = 75., 25., 8.
# Would get in the way of the test
REFUSED = ['HEAD_TORTURE_TEST', 'SPEED_LIMIT_TEST', 'VIBRATION_TEST',
           'HEAD_CHANGE_TEST', 'SELECTOR_TEST', 'SDCARD_PRINT_FILE']

class Stop(Exception):
    pass

class Problem(Exception):
    pass

class Slip(Problem):
    pass

def one_round(heads, start, rng):
    # Every ordered pair of heads once, as one chain that begins and ends at "start"
    ways = {h: [o for o in heads if o != h] for h in heads}
    for w in ways.values():
        rng.shuffle(w)
    stack, chain = [start], []
    while stack:
        if ways[stack[-1]]:
            stack.append(ways[stack[-1]].pop())
        else:
            chain.append(stack.pop())
    chain.reverse()
    return chain[1:]

def head_list(heads):
    names = ["T%d" % h for h in heads]
    return names[0] if len(names) == 1 else (
        ", ".join(names[:-1]) + " and " + names[-1])

def plain(name, value):
    if name == 'swap_accel':
        return "%d mm/s2" % (value,)
    return "%.4g mm/s" % (value / 60.,)

class LogWatch(logging.Handler):
    # Two things that are only written in the log: a command that came too late for a
    # board, and outside a print, that Sovol's collision sensor felt something
    def __init__(self):
        logging.Handler.__init__(self)
        self.late = self.bumps = 0
    def emit(self, record):
        try:
            msg = record.getMessage()
            if LATE in msg:
                self.late += 1
            if msg.startswith(BUMP):
                self.bumps += 1
        except Exception:
            pass

class HeadLimitTest:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.levels = self.printer.load_object(config, 'head_change_speed')
        if not hasattr(self.levels, 'start_trial'):
            raise config.error("head_limit_test needs head_change_speed.py version 3")
        # Both carriages reach this area with room to spare
        self.x_range = config.getfloatlist('x_range', (60., 240.), count=2)
        self.y_range = config.getfloatlist('y_range', (60., 240.), count=2)
        self.height = config.getfloat('height', 60., minval=20., maxval=150.)
        # A motor that slips moves by about 0.8 mm. The switches repeat far better.
        self.tolerance = config.getfloat('tolerance', 0.5, above=0., below=.75)
        folder = os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file']))
        self.save_file = os.path.join(folder, 'head_limit_test.saved')
        self.last = self._read_saved()
        self.stop_reason = None
        self.log = LogWatch()
        self.in_change = False
        self.found, self.failed = {}, {}
        self._reset('idle')
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
        for name in ('HEAD_LIMIT_TEST', 'HEAD_LIMIT_STOP', 'HEAD_LIMIT_SAVE'):
            self.gcode.register_command(name, getattr(self, 'cmd_' + name),
                                        desc=getattr(self, 'cmd_%s_help' % name))
    def _reset(self, state, heads=(), seed=0):
        self.state, self.heads, self.seed = state, list(heads), seed
        self.phase = None           # drive, dock or confirm
        self.setting = self.value = None
        self.speeds = None          # what the changes run at now
        self.steps = []             # {'setting':, 'value':, 'error':, 'passed':}
        self.done = self.count = 0  # changes in the last part
        self.times = []
        self.retries = self.nudges = 0
        self.normal_nudges = self.normal_bumps = None
        self.from_head = self.to_head = None
        self.error = None
        self.problem, self.advice, self.result = '', [], None
        self.places = None
    # What the printer says
    def _status(self, name):
        obj = self.printer.lookup_object(name, None)
        return {} if obj is None else obj.get_status(self.reactor.monotonic())
    def _fitted_heads(self):
        active = self._status('save_variables').get('variables', {}).get(
            'active_nozzles') or []
        return [h for h in range(7) if h >= len(active) or active[h]]
    def _head_in_use(self):
        extruder = self._status('toolhead').get('extruder')
        if extruder == 'extruder':
            return 0
        changer = self._status('nozzle_changer')
        if extruder == 'flexible_extruder' and changer.get('has_nozzle_attached'):
            return changer.get('current_nozzle_id')
        return None
    def _heads_out(self):
        changer = self._status('nozzle_changer')
        return [h for h in range(1, 7) if changer.get('nozzle_%d_state' % h) == 0]
    def is_running(self):
        return self.state in ('homing', 'running', 'checking')
    def _why_not(self, heads):
        state = self._status('print_stats').get('state')
        if state in ('printing', 'paused'):
            return "a print is %s" % (state,)
        feeder = self._status('auxiliary_feed')
        if feeder.get('loading') or feeder.get('unloading'):
            return "filament is being loaded or unloaded"
        for name in ('head_torture_test', 'speed_limit_test', 'vibration_test'):
            if self._status(name).get('running'):
                return "another test is running"
        if len([h for h in heads if h]) < 2:
            return "it needs at least two of T1 to T6"
        changer = self._status('nozzle_changer')
        if changer.get('system_state') == 'FAULT':
            return "the head changer reports a fault. Clear it first"
        out = self._heads_out()
        if len(out) > 1:
            return "%s are out of their docks. Put them back first" % (
                head_list(out),)
        locked = changer.get('lock_status') == 'LOCKED'
        if out and not locked:
            return ("%s is out of its dock but isn't locked on. Put it back"
                    " first" % (head_list(out),))
        if locked and not out:
            return ("the lock is closed without a head in it. Change to any of T1"
                    " to T6 first")
        return None
    # Commands
    cmd_HEAD_LIMIT_TEST_help = (
        "Raise the head change speeds until something fails, and stop there."
        " BED=EMPTY confirms that the bed is empty")
    def cmd_HEAD_LIMIT_TEST(self, gcmd):
        if self.is_running():
            raise gcmd.error("The head limit test is already running")
        if gcmd.get('BED', '').strip().upper() != 'EMPTY':
            raise gcmd.error("The head limit test drives fast over the bed and into"
                             " the docks. Clear the bed, stay beside the printer,"
                             " then send HEAD_LIMIT_TEST BED=EMPTY")
        go_on = gcmd.get_int('CONTINUE', 0, minval=0, maxval=1)
        seed = gcmd.get_int('SEED', random.randint(1, 9999), minval=0)
        heads = self._fitted_heads()
        reason = self._why_not(heads)
        if reason is not None:
            raise gcmd.error("The head limit test can't start: %s" % (reason,))
        if go_on:
            if not self._take_last():
                raise gcmd.error("There is no stopped test to continue. Leave out"
                                 " CONTINUE=1")
        else:
            self.found, self.failed = {}, {}
        self.stop_reason = None
        self._reset('homing', heads, seed)
        minutes = self._time_left() / 60.
        gcmd.respond_info(
            "Head limit test: about %d minutes, order %d. It is loud. Stay beside"
            " the printer. HEAD_LIMIT_STOP ends it after the current step, and the"
            " emergency stop works as always" % (round(minutes + 1.), seed))
        self.reactor.register_callback(self._run)
    cmd_HEAD_LIMIT_STOP_help = "End the head limit test after this step"
    def cmd_HEAD_LIMIT_STOP(self, gcmd):
        if not self.is_running():
            gcmd.respond_info("The head limit test isn't running")
            return
        self.stop_reason = "you stopped it"
    cmd_HEAD_LIMIT_SAVE_help = "Keep the result of HEAD_LIMIT_TEST as LEVEL=TUNED"
    def cmd_HEAD_LIMIT_SAVE(self, gcmd):
        if self.is_running():
            raise gcmd.error("The head limit test is still running")
        last = self.last or {}
        if last.get('state') != 'passed' or not last.get('result'):
            raise gcmd.error("There is no finished head limit test to save")
        try:
            saved = self.levels.save_tuned(last['result'])
        except ValueError as e:
            raise gcmd.error("The result can't be used: %s" % (e,))
        if not saved:
            raise gcmd.error("The tuned speeds couldn't be saved")
        self.gcode.run_script_from_command("HEAD_CHANGE_SPEED LEVEL=TUNED")
        gcmd.respond_info("To go back: HEAD_CHANGE_SPEED LEVEL=FAST, MIDDLE or STOCK")
    def _take_last(self):
        last = self.last or {}
        if last.get('state') not in ('failed', 'stopped'):
            return False
        def values(name):
            v = last.get(name)
            return {k: x for k, x in (v if isinstance(v, dict) else {}).items()
                    if k in STEPS and isinstance(x, (int, float))}
        self.found, self.failed = values('found'), values('failed')
        return bool(self.found or self.failed)
    def _handle_ready(self):
        # Sovol's code tries again by calling its commands with a number
        self._wrap('NOZZLE_GRAB', self._before_step)
        self._wrap('NOZZLE_PLACE', self._before_step)
        self._wrap('NOZZLE_LOCK_STEPS', self._before_nudge)
        for name in REFUSED:
            self._wrap(name, self._refuse)
    def _wrap(self, name, before):
        base = self.gcode.register_command(name, None)
        if base is None:
            return
        def func(gcmd):
            if self.is_running():
                before(gcmd)
            base(gcmd)
        self.gcode.register_command(name, func,
                                    desc=self.gcode.gcode_help.get(name))
    def _refuse(self, gcmd):
        raise gcmd.error("The head limit test is running. HEAD_LIMIT_STOP ends it")
    def _before_step(self, gcmd):
        if not self.in_change:
            return
        if (gcmd.get_int('RETRY_NUM', 0)
            or (gcmd.get_int('PURGE_STEP', 0) and gcmd.get_int('PHASE', 0) == 1)
            or (gcmd.get_command() == 'NOZZLE_GRAB'
                and gcmd.get_int('PHASE', 0) in (2, 3))):
            self.retries += 1
            # Whatever Sovol's code does to rescue this change, it does gently
            self.levels.slow_trial()
    def _before_nudge(self, gcmd):
        if self.in_change:
            wanted = {'lock': 'LOCKED', 'unlock': 'OPEN'}.get(
                gcmd.get('MODE', '').strip().lower())
            if self._status('nozzle_changer').get('lock_status') != wanted:
                self.nudges += 1
    # Running
    def _run(self, eventtime):
        toolhead = self.printer.lookup_object('toolhead')
        self.before = toolhead.max_velocity, toolhead.max_accel
        logging.getLogger().addHandler(self.log)
        self.log.late = self.log.bumps = 0
        state, problem, failure = 'failed', '', None
        try:
            self._test()
            state = 'passed'
        except Stop as e:
            state, problem = 'stopped', str(e)
            failure = self._check_after_stop()
            if failure is not None:
                state, problem = 'failed', str(failure)
        except (Problem, self.printer.command_error) as e:
            problem, failure = str(e), e
        except Exception as e:
            logging.exception("head_limit_test")
            problem, failure = "the test itself went wrong: %s" % (e,), e
        logging.getLogger().removeHandler(self.log)
        if state == 'failed':
            self._note_failure(failure)
            self.advice = self._what_now(failure)
        self._clean_up(state)
        self._finish(state, problem)
    def _check_after_stop(self):
        # The last drives may not have been checked yet, and the motors stay on
        homed = self._status('toolhead').get('homed_axes', '').lower()
        if (self.places is None or not all([a in homed for a in 'xyz'])
            or self._status('print_stats').get('state') in ('printing', 'paused')):
            return None
        try:
            self._check_place(check=False)
        except (Problem, self.printer.command_error) as e:
            return e
        return None
    def _script(self, script, check=True):
        with self.gcode.get_mutex():
            if check:
                # Here nothing else can come in between the check and the script
                self._check_free()
            self.gcode.run_script_from_command(script)
    def _check_free(self):
        if self.printer.is_shutdown():
            raise Problem("the printer has shut down")
        if self.stop_reason is not None:
            raise Stop(self.stop_reason)
        if self._status('print_stats').get('state') in ('printing', 'paused'):
            raise Stop("a print was started")
        if self.state != 'homing':
            homed = self._status('toolhead').get('homed_axes', '').lower()
            if not all([a in homed for a in 'xyz']):
                raise Stop("the motors were switched off")
            if self.to_head is not None and self._head_in_use() != self.to_head:
                raise Stop("another command changed the head")
    def _limits(self, velocity, accel):
        return "SET_VELOCITY_LIMIT VELOCITY=%d ACCEL=%d" % (velocity, accel)
    def _try(self, speeds):
        # Every drive between the changes also stays at these
        self.speeds = dict(speeds)
        with self.gcode.get_mutex():
            self.levels.start_trial(self.speeds)
        self.usual = self._limits(self.speeds['travel_speed'] / 60.,
                                  self.speeds['swap_accel'])
        self._script(self.usual)
    def _test(self):
        gentle = self.levels.get_gentle()
        # As seated today, but never quicker than the joined push allows
        gentle['seat_speed'] = min(200, max(60, int(
            self.levels.get_fast()['seat_speed'])))
        rng = random.Random(self.seed)
        self._script(self._limits(gentle['travel_speed'] / 60.,
                                  gentle['swap_accel']))
        self._script("G28\nTURN_OFF_HEATERS\nM400")
        homed = self._status('toolhead').get('homed_axes', '').lower()
        if not all([a in homed for a in 'xyz']):
            raise Problem("homing didn't finish")
        self.to_head = self._head_in_use()
        self.state = 'running'
        self._set_testing(1)
        self._try(gentle)
        self.places = self._positions()
        shared = [h for h in self.heads if h]
        held = (self._heads_out() or [None])[0]
        self.held = held if held in shared else shared[0]
        # 1. In the open
        self.phase = 'drive'
        speeds = dict(gentle)
        for name in ('swap_accel', 'travel_speed'):
            self.setting, self.value = name, None
            for value in self._ladder(name):
                self.value = value
                self._drive_step(dict(speeds, **{name: value}), gentle)
                self._passed(name, value)
            speeds[name] = self.found[name]
        # 2. At the docks. The first step also proves the drives there
        self.phase = 'dock'
        self.setting, self.value = 'dock_speed', None
        for value in self._ladder('dock_speed'):
            self.value = value
            self._try(dict(speeds, dock_speed=value))
            nudges, bumps = self.nudges, self.log.bumps
            chain = [h for h in shared if h != self.held]
            rng.shuffle(chain)
            chain.append(self.held)
            for head in chain:
                self._single_change(head, rng)
            nudges, bumps = self.nudges - nudges, self.log.bumps - bumps
            if self.normal_nudges is None:
                # What is normal for this printer at the gentle speed
                self.normal_nudges, self.normal_bumps = nudges, bumps
            elif nudges > self.normal_nudges + NUDGES_MORE:
                raise Problem("the lock needed %d extra nudges, and %d at the first"
                              " step" % (nudges, self.normal_nudges))
            self._passed('dock_speed', value)
        # 3. The result, with every pair of heads once
        speeds['dock_speed'] = max(
            STEPS['dock_speed'][0],
            int(self.found['dock_speed'] * DOCK_MARGIN) // 60 * 60)
        self.phase, self.setting, self.value = 'confirm', None, None
        self._try(speeds)
        chain = one_round(self.heads, self._start_head(rng), rng)
        self.count = len(chain)
        for i, head in enumerate(chain):
            if i and i % CONFIRM_GROUP == 0:
                back = self.to_head
                self._check_place()
                self._select(back, rng)
            self.times.append(self._change(head, rng))
            self.done += 1
        self._check_place()
        self.result = self.speeds
    def _ladder(self, name):
        # Below what failed before. After CONTINUE=1, on from what passed before
        steps = STEPS[name]
        # A test after CONTINUE=1 has to prove the last good value again
        steps = [v for v in steps if v < self.failed.get(name, 1e9)]
        if not steps:
            raise Problem("even the lowest %s failed. Repair the printer first"
                          % (WORDS[name],))
        found = self.found.get(name, 0)
        first = max([v for v in steps if v <= found] or steps[:1])
        return [v for v in steps if v >= first]
    def _passed(self, name, value):
        self.found[name] = value
        self.steps.append({'setting': name, 'value': value,
                           'error': self.error, 'passed': True})
        self.gcode.respond_info("%s %s: fine (%.2f mm)" % (
            WORDS[name].capitalize(), plain(name, value), self.error or 0.))
    def _where(self, rng):
        return "G90\nG1 X%.1f Y%.1f F%d\nM400" % (
            rng.uniform(*self.x_range), rng.uniform(*self.y_range),
            self.speeds['travel_speed'])
    def _drive_step(self, speeds, gentle):
        # Head changes go at the gentle speeds. Only the drives in the open are fast
        self._try(gentle)
        # Never harder or faster than a head change can be set to
        accel = min(STEPS['swap_accel'][-1], speeds['swap_accel'] * DRIVE_MARGIN)
        speed = min(STEPS['travel_speed'][-1], speeds['travel_speed'] * SPEED_MARGIN) / 60.
        hard = self._limits(speed, accel)
        x0, x1 = self.x_range
        y0, y1 = self.y_range
        xm, ym = (x0 + x1) / 2., (y0 + y1) / 2.
        path = [(x1, ym), (x0, ym)] * 6                      # long, X alone
        path += [(x0 + 25., ym), (x0, ym)] * 10              # short, X alone
        path += [(xm, y0)] + [(xm, y1), (xm, y0)] * 6        # long, Y alone
        path += [(xm, y0 + 25.), (xm, y0)] * 10              # short, Y alone
        path += [(x1, y1), (x0, y1), (x1, y0), (x0, y0)] * 3  # both together
        lines = ["G1 X%.1f Y%.1f F%d" % (x, y, speed * 60.) for x, y in path]
        for head in (0, self.held):
            if head not in self.heads:
                continue
            self._guarded("G90\nG1 Z%.1f F600\n_T_INNER T=%d MAP=0\nG90\n"
                          "G1 X%.1f Y%.1f F9000\nM400" % (
                              self.height, head, x0, ym), head)
            # In parts, so that a stop doesn't wait long
            for i in range(0, len(lines), 14):
                bumps = self.log.bumps
                self._script("%s\nG90\n%s\nM400\n%s" % (
                    hard, '\n'.join(lines[i:i+14]), self.usual))
                if self.log.bumps > bumps:
                    raise Problem("the collision sensor felt a bump")
            self._check_place()
    # Head changes
    def _guarded(self, script, head):
        # Runs a head change and looks at everything that can go wrong with it
        retries, late, bumps = self.retries, self.log.late, self.log.bumps
        with self.gcode.get_mutex():
            self._check_free()
            self.from_head, self.to_head = self.to_head, head
            begun = self.reactor.monotonic()
            self.in_change = True
            try:
                self.gcode.run_script_from_command(script)
            finally:
                self.in_change = False
            taken = self.reactor.monotonic() - begun
            if self._head_in_use() != head:
                # The dock switches report a moment late
                self.reactor.pause(self.reactor.monotonic() + .5)
            changer = self._status('nozzle_changer')
            if changer.get('system_state') == 'FAULT':
                raise Problem("the head changer reports a fault")
            in_use = self._head_in_use()
            if in_use != head:
                raise Problem("T%d was not fetched" % (head,)
                              if in_use is None else
                              "T%d is in use instead of T%d" % (in_use, head))
            if head and changer.get('lock_status') != 'LOCKED':
                raise Problem("T%d isn't locked on" % (head,))
            if self.retries > retries:
                raise Problem("T%d needed an extra try" % (head,))
            if self.log.late > late:
                raise Problem("a command came too late for the printer's boards")
            if self.log.bumps > bumps and self.normal_bumps == 0:
                raise Problem("the collision sensor felt a bump at T%d" % (head,))
        if head:
            self.held = head
        return taken
    def _change(self, head, rng):
        return self._guarded("_T_INNER T=%d MAP=0\n%s" % (
            head, self._where(rng)), head)
    def _select(self, head, rng):
        # Homing goes back to T0, but the other carriage keeps its head
        if head != self.to_head:
            self._change(head, rng)
    def _single_change(self, head, rng):
        self._select(self.held, rng)
        self._change(head, rng)
        self._check_place()
    def _start_head(self, rng):
        if 0 in self.heads:
            return 0
        self._select(self.held, rng)
        return self.held
    # Has a motor lost its place? Homing shows it: the steps sent since the last
    # homing must fit the position that the switches give now.
    def _positions(self):
        toolhead = self.printer.lookup_object('toolhead')
        toolhead.wait_moves()
        toolhead.flush_step_generation()
        return {s.get_name(): (s.get_mcu_position() * s.get_step_dist()
                               - s.get_commanded_position())
                for s in toolhead.get_kinematics().get_steppers()
                if s.get_name() in MOTORS}
    def _check_place(self, check=True):
        # Quicker homing drives near the switch at speed, trusting the steps. Here
        # that is the question, so this homing goes all the way slowly
        quick = self.printer.lookup_object('quick_home', None)
        if quick is not None and isinstance(getattr(quick, 'known', None), dict):
            for axis in list(quick.known):
                if axis.lower() != 'z':
                    quick.known.pop(axis)
        self.state = 'checking'
        self._script("G28 X Y\nM400", check=check)
        self.to_head = self._head_in_use()
        self.state = 'running'
        start, end = self.places, self._positions()
        errors = {n: abs(end[n] - start[n]) for n in start if n in end}
        if not errors:
            raise Problem("this Klipper doesn't show the motor positions")
        worst = max(errors, key=errors.get)
        self.error = round(errors[worst], 2)
        if errors[worst] > self.tolerance:
            slip = Slip("%s lost its place by %.1f mm" % (
                MOTORS[worst], errors[worst]))
            slip.motor = worst
            raise slip
        # The next step counts from this homing
        self.places = end
    # The end
    def _set_testing(self, value):
        # Our quicker head changes otherwise only join up their moves in a print
        macro = self.printer.lookup_object('gcode_macro _QUICK_CHANGE', None)
        if macro is not None and 'testing' in macro.variables:
            self._script("SET_GCODE_VARIABLE MACRO=_QUICK_CHANGE VARIABLE=testing"
                         " VALUE=%d" % (value,), check=False)
    def _note_failure(self, failure):
        # Which value was too much, for CONTINUE=1
        if self.phase is None or self.speeds is None:
            return
        name, value = self.setting, self.value
        if self.phase != 'drive':
            # Docking first. The drives have been proven harder than this
            name = None
            for n in ('dock_speed', 'swap_accel', 'travel_speed'):
                if self.speeds[n] > STEPS[n][0]:
                    name, value = n, self.speeds[n]
                    break
            if name is None:
                name, value = 'dock_speed', STEPS['dock_speed'][0]
        if value is None:
            return
        self.setting, self.value = name, value
        self.steps.append({'setting': name, 'value': value,
                           'error': self.error, 'passed': False})
        self.failed[name] = value
        if self.found.get(name, 0) >= value:
            lower = [v for v in STEPS[name] if v < value]
            self.found.pop(name)
            if lower:
                self.found[name] = lower[-1]
    def _what_now(self, failure):
        out = self._heads_out()
        locked = self._status('nozzle_changer').get('lock_status') == 'LOCKED'
        lines = []
        if self.printer.is_shutdown():
            lines.append("The printer has shut down. FIRMWARE_RESTART starts it"
                         " again")
        if len(out) > 1:
            lines.append("%s are out of their docks. Put them back by hand"
                         % (head_list(out),))
        elif out and not locked:
            lines.append("%s is out of its dock and isn't locked on, so it can fall."
                         " Hold it, and put it back in its dock by hand"
                         % (head_list(out),))
        elif out:
            lines.append("%s is on the carriage and locked" % (head_list(out),))
        elif locked:
            lines.append("Every head is in its dock, but the lock is closed")
        else:
            lines.append("Every head is in its dock")
        place = self._status('toolhead').get('position')
        if place is not None and place[1] > 301.:
            lines.append("The carriage is still at the docks. Pull it gently to the"
                         " front by hand")
        if getattr(failure, 'motor', '').startswith('stepper_y'):
            lines.append("One side of the gantry may now be ahead of the other. Move"
                         " it to the front by hand and check that both sides match")
        lines.append("Look at the docks and the heads before you home")
        if any([v <= STEPS[n][0] for n, v in self.failed.items()]):
            lines.append("That was the lowest value. Repair the printer, then start"
                         " again without CONTINUE=1")
        elif self.failed:
            lines.append("Then HEAD_LIMIT_TEST BED=EMPTY CONTINUE=1 goes on below the"
                         " value that failed")
        return lines
    def _clean_up(self, state):
        if self.printer.is_shutdown():
            return
        def each(script):
            try:
                self._script(script, check=False)
            except Exception:
                logging.exception("head_limit_test: %s", script)
        try:
            with self.gcode.get_mutex():
                self.levels.end_trial()
        except Exception:
            logging.exception("head_limit_test: can't put the speeds back")
        try:
            self._set_testing(0)
        except Exception:
            logging.exception("head_limit_test: end")
        each(self._limits(*self.before))
        if state != 'failed':
            return
        # Sovol's macros may have ended halfway. Nothing here moves anything
        each("TURN_OFF_HEATERS")
        each("_SET_NOZZLE_CHANGE_EXTRUDER_CURRENT")
        if self.printer.lookup_object('auxiliary_feed', None) is not None:
            each("AUX_FEED_SYNC_MODE MODE=SYNC")
        each("NC_RESTORE_AXIS_LIMIT")
        each("G90")
        # The place isn't certain any more, so the next move has to home first
        each("M84")
    def _verdict(self):
        if self.result is None:
            return None
        fast = self.levels.get_fast()
        slower = [n for n in ORDER if self.result[n] < fast[n]]
        return 'slower' if slower else 'same' if all(
            [self.result[n] == fast[n] for n in ORDER]) else 'faster'
    def _figures(self):
        return {'steps': [dict(s) for s in self.steps], 'found': dict(self.found),
                'failed': dict(self.failed), 'result': self.result,
                'verdict': self._verdict(), 'problem': self.problem,
                'advice': list(self.advice), 'setting': self.setting,
                'value': self.value, 'from': self.from_head, 'to': self.to_head,
                'done': self.done, 'count': self.count, 'retries': self.retries,
                'nudges': self.nudges, 'bumps': self.log.bumps,
                'late_commands': self.log.late,
                'position_error': self.error, 'seed': self.seed,
                'average': (round(sum(self.times) / len(self.times), 2)
                            if self.times else None)}
    def _finish(self, state, problem):
        self.problem = problem
        self.last = dict(self._figures(), state=state, finished=int(time.time()))
        self.state, self.phase = state, None
        self._write_saved()
        lines = []
        if state == 'passed':
            lines.append("Head limit test finished. Every pair of heads changed"
                         " without a fault, %.1f s on average"
                         % (self.last['average'],))
            lines += ["%s: %s" % (WORDS[n].capitalize(), plain(n, self.result[n]))
                      for n in ORDER]
            lines.append({
                'slower': "Your printer needs less than the fast level in at least"
                          " one of these, so use the tuned level instead",
                'same': "That is the same as the fast level",
                'faster': "That is at least the fast level in each of these"}[
                    self.last['verdict']])
            lines.append("HEAD_LIMIT_SAVE keeps this as the tuned level and uses it."
                         " Without it, nothing changes")
        elif state == 'stopped':
            lines.append("Head limit test stopped: %s. Your speeds are as before"
                         % (problem,))
        else:
            lines.append("Head limit test STOPPED BY A FAILURE%s: %s" % (
                " at %s %s" % (WORDS[self.setting], plain(self.setting, self.value))
                if self.value is not None else "", problem))
            lines.append("The heaters and motors are off, and your speeds are as"
                         " before")
            lines += self.advice
        self.gcode.respond_info('\n'.join(lines))
    def _read_saved(self):
        try:
            with open(self.save_file) as f:
                saved = json.load(f)
            return saved if isinstance(saved, dict) else None
        except FileNotFoundError:
            return None
        except Exception:
            logging.exception("head_limit_test: can't read the last result")
            return None
    def _write_saved(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump(self.last, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(self.save_file + '.new', self.save_file)
        except Exception:
            logging.exception("head_limit_test: can't save the result")
    def _time_left(self):
        heads = self.heads or self._fitted_heads()
        shared = len([h for h in heads if h])
        left = 0.
        order = {'drive': 0, 'dock': 1, 'confirm': 2}.get(self.phase, 0)
        for name in ORDER:
            top = self.failed.get(name, 1e9)
            now = self.found.get(name, 0)
            steps = len([v for v in STEPS[name] if now < v < top])
            if name == 'dock_speed':
                if order < 2:
                    left += steps * shared * CHANGE_TIME
            elif order < 1:
                left += steps * DRIVE_TIME
        pairs = len(heads) * (len(heads) - 1)
        return left + max(0, pairs - self.done) * CONFIRM_TIME
    def get_status(self, eventtime):
        running = self.is_running()
        res = self._figures()
        res.update({
            'state': self.state, 'running': running, 'phase': self.phase,
            'stopping': running and self.stop_reason is not None,
            'speeds': self.speeds if running else None,
            'step': len(self.steps), 'ladder': STEPS,
            'seconds_left': int(self._time_left()) if running else None,
            'can_continue': (not running and bool(self.last)
                             and self.last.get('state') in ('failed', 'stopped')
                             and bool(self.last.get('found')
                                      or self.last.get('failed'))),
            'can_save': (not running and bool(self.last)
                         and self.last.get('state') == 'passed'),
            'last': self.last})
        return res

def load_config(config):
    return HeadLimitTest(config)

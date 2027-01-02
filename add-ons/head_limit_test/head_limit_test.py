# Find the fastest safe head change of a Sovol M1D.
# Version 4. The first travel step counts as passed if the last acceleration step has
# done the same drive. After a slip it homes once more. If two homings in a row don't agree, the
# speed isn't the cause, and it says so. Sovol's
# homing switches the T1 to T6 left-right motor off for a moment, so its carriage can
# shift then. The advice says at which value it stopped, in words for the touchscreen too.
#
# HEAD_LIMIT_TEST BED=EMPTY starts at the gentle speeds and raises one setting at a
# time, never above the level "fast" (the last value of each row in STEPS):
#  1. acceleration and travel speed, in the open, away from the docks. A motor that
#     slips above the lowest value shows the limit, and the test goes on below it
#  2. the speed into the docks, one change at a time. X and Y are homed after
#     every second change
#     A failure here switches the motors and the heaters off, and the state is
#     "check": "ask" says what somebody has to look at. Nothing moves until
#     HEAD_LIMIT_TEST BED=EMPTY CONTINUE=1. Then it homes, and goes on below the
#     value that failed
#  3. every pair of heads is changed once at the result
# The result is the last value that passed, if a higher one failed. It is
# never above the level "fast", and never below the lowest value of the test.
# HEAD_LIMIT_STOP ends it after the current step. HEAD_LIMIT_SAVE keeps the result as
# the level "tuned" of head_change_speed. Nothing is kept without it.
#
# After a failure the heaters and the motors are off. HEAD_LIMIT_TEST BED=EMPTY
# CONTINUE=1 goes on, and stays below the value that failed. A failure at the lowest
# value is a fault, and the test can't go on.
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
import json, logging, os, random, re, time

MOTORS = {'stepper_x': "T0's left-right motor",
          'dual_carriage': "the T1 to T6 left-right motor",
          'stepper_y': "a front-back motor", 'stepper_y1': "a front-back motor"}
# The steps, equal, from Sovol's own speeds up to the level "fast". Nothing is driven
# harder than the step says. So a failure at
# the first step is a fault, and a failure above it is a limit. The units are
# those of [gcode_macro _FASTER_SWAP]: mm/min, and mm/s^2 for swap_accel
STEPS = {'swap_accel': [5000, 6000, 7000, 8000, 9000, 10000],
         'travel_speed': [18000, 24000, 30000],
         'dock_speed': [1200, 1800, 2400]}
ORDER = ['swap_accel', 'travel_speed', 'dock_speed']
WORDS = {'swap_accel': "acceleration", 'travel_speed': "travel speed",
         'dock_speed': "docking speed", 'seat_speed': "seating speed"}
DOCK_GROUP = 2            # changes between two homings at a docking step
CONFIRM_GROUP = 14        # changes between two homings in the last part
NUDGES_MORE = 1           # extra lock nudges allowed over the first dock step
# Not the advice of the noise cancelling, "... instead of a 'Timer too close' shutdown"
LATE = re.compile("Timer too close(?!' shutdown)")
BUMP = 'Collision avoidance ignored'
# Seconds, for the time left, with the homings in them (one takes about 13 s)
DRIVE_TIME, CHANGE_TIME, CONFIRM_TIME = 80., 18., 7.
# Would get in the way of the test
REFUSED = ['HEAD_TORTURE_TEST', 'SPEED_LIMIT_TEST', 'VIBRATION_TEST',
           'HEAD_CHANGE_TEST', 'SELECTOR_TEST', 'SDCARD_PRINT_FILE']

class Stop(Exception):
    pass

class Problem(Exception):
    pass

class Slip(Problem):
    pass

class Bump(Problem):
    # Sovol's collision sensor felt something
    pass

class Late(Problem):
    # The computer or a board was too slow, whatever the speed
    pass

class Unsteady(Problem):
    # Two homings in a row don't agree: nothing to do with the speed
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
            if LATE.search(msg):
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
        self.driven = {}
        self.proven = {}            # (acceleration, travel speed): error, of drives that passed
        self.speeds = None          # what the changes run at now
        self.steps = []             # {'setting':, 'value':, 'error':, 'passed':}
        self.done = self.count = 0  # changes in the last part
        self.part = 0.              # seconds of the step now that are finished
        self.total = None           # seconds of the whole test, set at its start
        self.share = 0.
        self.times = []
        self.retries = self.nudges = 0
        self.normal_nudges = self.normal_bumps = None
        self.from_head = self.to_head = None
        self.error = None
        self.checks = []            # each homing with each motor, for the file only
        self.problem, self.advice, self.result = '', [], None
        self.ask = None             # what somebody has to look at before it goes on
        self.resumed = False
        self.places = None
        self.unchecked = False      # has anything moved since the last homing?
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
            if self._at_lowest(self.failed):
                raise gcmd.error("The test failed at its lowest value, so it can't"
                                 " continue below it. Find the cause, then start the"
                                 " test again without CONTINUE=1")
        else:
            self.found, self.failed = {}, {}
        self.stop_reason = None
        self._reset('homing', heads, seed)
        if go_on and self.last.get('state') == 'check':
            self._resume()
        self.total = self._time_left() / max(.01, 1. - self.share)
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
        if (last.get('state') not in ('passed', 'limit')
            or not last.get('result')):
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
        if last.get('state') not in ('failed', 'stopped', 'check'):
            return False
        def values(name):
            v = last.get(name)
            return {k: x for k, x in (v if isinstance(v, dict) else {}).items()
                    if k in STEPS and isinstance(x, (int, float))}
        self.found, self.failed = values('found'), values('failed')
        return bool(self.found or self.failed)
    def _resume(self):
        # Somebody has looked. What passed before still counts
        last, self.resumed = self.last, True
        self.steps = [dict(x) for x in last.get('steps') or []]
        self.share = min(.99, float(last.get('share') or 0.))
        self.normal_nudges, self.normal_bumps = last.get('normal') or (None, None)
        for x in self.steps:
            if x['setting'] == 'swap_accel' and x['passed']:
                self.proven[x['value'], STEPS['travel_speed'][0]] = x['error']
    def _at_lowest(self, failed):
        return any([failed.get(n, 1e9) <= STEPS[n][0] for n in STEPS])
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
            elif name == 'SDCARD_PRINT_FILE':
                self._print_starts()
            base(gcmd)
        self.gcode.register_command(name, func,
                                    desc=self.gcode.gcode_help.get(name))
    def _print_starts(self):
        # The check isn't the next thing any more, and there is a part on the bed. The
        # last result stays "check", so CONTINUE=1 still works after the print
        if self.state == 'check':
            self.state, self.ask = 'idle', None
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
            if not (isinstance(e, Problem) or self.printer.is_shutdown()) and (
                self.stop_reason is not None or str(e).startswith('Bed check')):
                # Homing asked if the bed is clear, and the answer was to stop
                state, failure = 'stopped', None
                problem = self.stop_reason or (
                    "nobody answered the question about the bed"
                    if 'nobody' in str(e) else "the bed isn't clear")
        except Exception as e:
            logging.exception("head_limit_test")
            problem, failure = "the test itself went wrong: %s" % (e,), e
        logging.getLogger().removeHandler(self.log)
        if state == 'failed':
            self._note_failure(failure)
            self.advice = self._what_now(failure)
            if self._can_go_on(failure):
                state, self.ask = 'check', self._what_to_check(failure)
        self._clean_up(state)
        self._finish(state, problem)
    def _check_after_stop(self):
        # The last drives may not have been checked yet, and the motors stay on
        homed = self._status('toolhead').get('homed_axes', '').lower()
        if (self.places is None or not self.unchecked or not all([a in homed for a in 'xyz'])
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
            steps = self._ladder(name)
            while steps:
                value = self.value = steps[0]
                pair = (speeds['swap_accel'], value) if name == 'travel_speed' \
                    else (value, speeds['travel_speed'])
                if pair in self.proven:
                    # The acceleration steps have done this same drive already
                    self.error = self.proven[pair]
                    self._passed(name, value)
                    steps.pop(0)
                    continue
                try:
                    self._drive_step(dict(speeds, **{name: value}), gentle)
                except Slip as e:
                    # Homing has found the place again, and the heads are as before
                    if value > STEPS[name][0]:
                        self._limit_found(name, value, e)
                        break
                    if (name == 'swap_accel'
                        or speeds['swap_accel'] <= STEPS['swap_accel'][0]):
                        raise
                    # The lowest travel speed, so the acceleration was too much.
                    # Once more with less
                    self._limit_found('swap_accel', speeds['swap_accel'], e)
                    speeds['swap_accel'] = self._best('swap_accel')
                    self.driven = dict(speeds)
                    continue
                self.proven[pair] = self.error
                self._passed(name, value)
                steps.pop(0)
            speeds[name] = self._best(name)
            self.driven = dict(speeds)
        # 2. At the docks. The first step also proves the drives there
        self.phase = 'dock'
        self.setting, self.value = 'dock_speed', None
        for value in self._ladder('dock_speed'):
            self.value, self.part = value, 0.
            self._try(dict(speeds, dock_speed=value))
            nudges, bumps = self.nudges, self.log.bumps
            chain = [h for h in shared if h != self.held]
            rng.shuffle(chain)
            chain.append(self.held)
            for i, head in enumerate(chain):
                if i % DOCK_GROUP == 0:
                    self._select(self.held, rng)
                self._change(head, rng)
                self.part += CHANGE_TIME
                if i % DOCK_GROUP == DOCK_GROUP - 1 or head == chain[-1]:
                    self._check_place()
            nudges, bumps = self.nudges - nudges, self.log.bumps - bumps
            if self.normal_nudges is None:
                # What is normal for this printer at the gentle speed
                self.normal_nudges, self.normal_bumps = nudges, bumps
            elif nudges > self.normal_nudges + NUDGES_MORE:
                raise Problem("the lock needed %d extra nudges, and %d at the first"
                              " step" % (nudges, self.normal_nudges))
            self._passed('dock_speed', value)
        # 3. The result, with every pair of heads once
        speeds['dock_speed'] = self._best('dock_speed')
        self.phase, self.setting, self.value = 'confirm', None, None
        self._try(speeds)
        chain = one_round(self.heads, self._start_head(rng), rng)
        self.count = len(chain)
        for i, head in enumerate(chain):
            if i and i % CONFIRM_GROUP == 0:
                back = self.to_head
                self._check_place()
                self._select(back, rng)
            # T0 has no dock: the head on the carriage stays there while T0 is in use. So
            # the time counts only if one head goes back and another one is fetched
            held = (self._heads_out() or [None])[0]
            taken = self._change(head, rng)
            if head and held not in (None, head):
                self.times.append(taken)
            self.done += 1
        self._check_place()
        self.result = self.speeds
    def _best(self, name):
        # What to use: the last value that passed
        return min(self.found[name], int(self.levels.get_fast()[name]))
    def _can_go_on(self, failure):
        # A failure above the lowest value is the limit of this printer, no fault. The
        # test goes on below it, after somebody has looked at the docks
        return (isinstance(failure, Problem)
                and not isinstance(failure, (Late, Unsteady))
                and (self.phase in ('dock', 'confirm') or isinstance(failure, Bump))
                and not self.printer.is_shutdown()
                and self.value is not None and not self._at_lowest(self.failed))
    def _limit_found(self, name, value, problem):
        self.steps.append({'setting': name, 'value': value,
                           'error': self.error, 'passed': False})
        self._failed_at(name, value)
        self.gcode.respond_info(
            "%s %s is too much: %s. The test goes on below it" % (
                WORDS[name].capitalize(), plain(name, value), problem))
    def _ladder(self, name):
        # Below what failed before. After CONTINUE=1, on from what passed before
        steps = STEPS[name]
        # A test after CONTINUE=1 has to prove the last good value again
        steps = [v for v in steps if v < self.failed.get(name, 1e9)]
        if not steps:
            raise Problem("even the lowest %s failed. Repair the printer first"
                          % (WORDS[name],))
        found = self.found.get(name, 0)
        if self.resumed and found:
            return [v for v in steps if v > found]
        first = max([v for v in steps if v <= found] or steps[:1])
        return [v for v in steps if v >= first]
    def _passed(self, name, value):
        self.part = 0.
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
        self.part = 0.
        # Head changes go at the gentle speeds. Only the drives in the open are fast
        self._try(gentle)
        accel, speed = speeds['swap_accel'], speeds['travel_speed'] / 60.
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
        # T0 last, because homing goes back to it. Each carriage has its own left-right
        # motor, so one homing after both still shows which one slipped
        for head in (self.held, 0):
            if head not in self.heads:
                continue
            self._guarded("G90\nG1 Z%.1f F600\n_T_INNER T=%d MAP=0\nG90\n"
                          "G1 X%.1f Y%.1f F9000\nM400" % (
                              self.height, head, x0, ym), head)
            # In parts, so that a stop doesn't wait long
            for i in range(0, len(lines), 14):
                bumps = self.log.bumps
                self.unchecked = True
                self._script("%s\nG90\n%s\nM400\n%s" % (
                    hard, '\n'.join(lines[i:i+14]), self.usual))
                if self.log.bumps > bumps:
                    raise Bump("the collision sensor felt a bump")
            self.part += DRIVE_TIME / 2.
        self._check_place()
    # Head changes
    def _guarded(self, script, head):
        # Runs a head change and looks at everything that can go wrong with it
        retries, late, bumps = self.retries, self.log.late, self.log.bumps
        with self.gcode.get_mutex():
            self._check_free()
            self.from_head, self.to_head = self.to_head, head
            begun = self.reactor.monotonic()
            self.in_change = self.unchecked = True
            try:
                self.gcode.run_script_from_command(script)
            except self.printer.command_error as e:
                # Sovol's code gave up this change
                raise Problem(str(e))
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
                raise Late("a command came too late for the printer's boards")
            if self.log.bumps > bumps and self.normal_bumps == 0:
                raise Bump("the collision sensor felt a bump at T%d" % (head,))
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
    def _home(self, check=True):
        # Gives how far each motor is off since the homing before
        # Quicker homing drives near the switch at speed, trusting the steps. Here
        # that is the question, so this homing goes all the way slowly
        quick = self.printer.lookup_object('quick_home', None)
        if quick is not None and isinstance(getattr(quick, 'known', None), dict):
            for axis in list(quick.known):
                if axis.lower() != 'z':
                    quick.known.pop(axis)
        self.state, used = 'checking', self._head_in_use()
        self._script("G28 X Y\nM400", check=check)
        self.to_head = self._head_in_use()
        self.state = 'running'
        start, end = self.places, self._positions()
        moved = {n: end[n] - start[n] for n in start if n in end}
        errors = {n: abs(off) for n, off in moved.items()}
        if not errors:
            raise Problem("this Klipper doesn't show the motor positions")
        self.checks.append({
            'phase': self.phase, 'setting': self.setting, 'value': self.value,
            'head': used,
            'motors': {n: round(off, 3) for n, off in moved.items()}})
        worst = max(errors, key=errors.get)
        # The next step counts from this homing
        self.places, self.unchecked = end, False
        return worst, errors[worst]
    def _home_again(self, check=True):
        # Nothing was driven since the last homing, so a difference comes from homing
        worst, off = self._home(check)
        if off > self.tolerance:
            self.error = round(off, 2)
            unsteady = Unsteady("homing twice gave two places for %s, %.1f mm apart"
                                % (MOTORS[worst], off))
            unsteady.motor = worst
            raise unsteady
    def _check_place(self, check=True):
        worst, off = self._home(check)
        self.error = round(off, 2)
        if off > self.tolerance:
            # The place is known again now. Does homing itself repeat?
            if self._status('print_stats').get('state') not in ('printing',
                                                                'paused'):
                self._home_again(check=False)
            slip = Slip("%s lost its place by %.1f mm" % (
                MOTORS[worst], off))
            slip.motor = worst
            raise slip
    # The end
    def _set_testing(self, value):
        # Our quicker head changes otherwise only join up their moves in a print
        macro = self.printer.lookup_object('gcode_macro _QUICK_CHANGE', None)
        if macro is not None and 'testing' in macro.variables:
            self._script("SET_GCODE_VARIABLE MACRO=_QUICK_CHANGE VARIABLE=testing"
                         " VALUE=%d" % (value,), check=False)
    def _note_failure(self, failure):
        # Which value was too much, for CONTINUE=1
        if isinstance(failure, Unsteady):
            self.setting = self.value = None
            return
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
        if (self.phase == 'drive' and name == 'travel_speed'
            and value <= STEPS[name][0]
            and self.found.get('swap_accel', 0) > STEPS['swap_accel'][0]):
            # The first travel step drives at the speed of the acceleration steps
            name, value = 'swap_accel', self.driven['swap_accel']
        self.setting, self.value = name, value
        self.steps.append({'setting': name, 'value': value,
                           'error': self.error, 'passed': False})
        self._failed_at(name, value)
    def _failed_at(self, name, value):
        self.part = 0.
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
        if isinstance(failure, (Slip, Unsteady)):
            lines.append("Check that nothing catches, drags or pulls on the carriage,"
                         " and that its belt isn't loose")
        if isinstance(failure, Unsteady):
            lines.append("The printer didn't drive between the two homings, so the"
                         " speed isn't the cause. Find the cause, then start the test"
                         " again")
        elif self.value is None:
            lines.append("Find the cause, then start the test again")
        elif self._can_go_on(failure):
            lines.append("It failed at %s %s. That is the limit of this printer. After"
                         " your check, HEAD_LIMIT_TEST BED=EMPTY CONTINUE=1 homes and"
                         " goes on below it"
                         % (WORDS[self.setting], plain(self.setting, self.value)))
        elif self._at_lowest(self.failed):
            lines.append("It failed at the lowest %s of the test (%s), so it can't"
                         " continue with a lower one. Find the cause, then start the"
                         " test again" % (WORDS[self.setting],
                                          plain(self.setting, self.value)))
        elif self.failed:
            lines.append("It failed at %s %s. Continue (CONTINUE=1) goes on below"
                         " that value" % (WORDS[self.setting],
                                          plain(self.setting, self.value)))
        return lines
    def _what_to_check(self, failure):
        # The same for the touchscreen: short, the most important first, with the
        # toolhead and the kind of picture
        out = self._heads_out()
        locked = self._status('nozzle_changer').get('lock_status') == 'LOCKED'
        head = self.to_head or self.from_head or (out or [None])[0]
        look, picture = [], 'dock'
        if len(out) > 1:
            look.append("Put %s back in their docks by hand" % (head_list(out),))
            picture, head = 'out', out[0]
        elif out and not locked:
            look.append("Hold T%d, it can fall. Put it back in its dock" % (out[0],))
            picture, head = 'out', out[0]
        elif out:
            look.append("Check that T%d is straight on the carriage" % (out[0],))
            picture, head = 'carriage', out[0]
        else:
            look.append("Check that each toolhead is fully in its dock")
        place = self._status('toolhead').get('position')
        if place is not None and place[1] > 301.:
            look.append("Pull the carriage gently to the front")
            # "free": no toolhead comes with it
            picture = {'dock': 'free', 'carriage': 'pull'}.get(picture, picture)
        if isinstance(failure, Slip):
            if failure.motor.startswith('stepper_y'):
                look.append("Move the gantry to the front. The two sides must be level")
                picture = 'gantry' if picture in ('dock', 'carriage') else picture
            look.append("Check that nothing touches the belts or the tubes")
        else:
            look.append("Remove loose filament from the dock%s" % (
                " of T%d" % (head,) if head else "s",))
        return {'head': head, 'picture': picture, 'look': look,
                'next': {n: self.found[n] for n in ORDER if n in self.found}}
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
        if state not in ('failed', 'check'):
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
                'advice': list(self.advice), 'ask': self.ask,
                'normal': [self.normal_nudges, self.normal_bumps], 'setting': self.setting,
                'value': self.value, 'from': self.from_head, 'to': self.to_head,
                'done': self.done, 'count': self.count, 'retries': self.retries,
                'nudges': self.nudges, 'bumps': self.log.bumps,
                'late_commands': self.log.late,
                'position_error': self.error, 'seed': self.seed,
                'average': (round(sum(self.times) / len(self.times), 2)
                            if self.times else None)}
    def _finish(self, state, problem):
        self.problem = problem
        self.last = dict(self._figures(), state=state, finished=int(time.time()),
                         share=self._done_share())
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
                         " Without it, nothing changes. Then test it:"
                         " HEAD_TORTURE_TEST COUNT=50, and after that COUNT=500")
        elif state == 'check':
            lines.append("Head limit test found the limit at %s %s: %s" % (
                WORDS[self.setting], plain(self.setting, self.value), problem))
            lines.append("It waits for your check. The heaters and motors are off, and"
                         " your speeds are as before")
            lines += self.advice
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
            if not isinstance(saved, dict):
                return None
            saved.pop('checks', None)
            return saved
        except FileNotFoundError:
            return None
        except Exception:
            logging.exception("head_limit_test: can't read the last result")
            return None
    def _write_saved(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump(dict(self.last, checks=self.checks), f)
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
                    # The part of a step that is finished counts too
                    left += steps * shared * CHANGE_TIME
            elif order < 1:
                if name == 'travel_speed' and now < STEPS[name][0] < top:
                    # The last acceleration step that passed proves it too
                    steps -= 1
                left += steps * DRIVE_TIME
        pairs = len(heads) * (len(heads) - 1)
        left += max(0, pairs - self.done) * CONFIRM_TIME
        return max(0., left - self.part)
    def _done_share(self):
        # Finished work only, so it stands still while the printer waits. It never
        # goes back, also if a step has to run again
        if self.total:
            self.share = max(self.share, min(1., 1. - self._time_left() / self.total))
        return round(self.share, 3)
    def get_status(self, eventtime):
        running = self.is_running()
        if self._status('print_stats').get('state') in ('printing', 'paused'):
            self._print_starts()
        res = self._figures()
        res.update({
            'state': self.state, 'running': running, 'phase': self.phase,
            'stopping': running and self.stop_reason is not None,
            'speeds': self.speeds if running else None,
            'step': len(self.steps), 'ladder': STEPS,
            'seconds_left': int(self._time_left()) if running else None,
            'share': self._done_share() if running else None,
            'can_continue': (not running and bool(self.last)
                             and self.last.get('state') in ('failed', 'stopped', 'check')
                             and bool(self.last.get('found')
                                      or self.last.get('failed'))
                             and not self._at_lowest(self.last.get('failed')
                                                     or {})),
            'can_save': (not running and bool(self.last)
                         and self.last.get('state') in ('passed', 'limit')
                         and bool(self.last.get('result'))),
            'last': self.last})
        return res

def load_config(config):
    return HeadLimitTest(config)

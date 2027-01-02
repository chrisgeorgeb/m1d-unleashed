# Head change torture test for the Sovol M1D.
# Version 6. The drives between two changes use 10,000 mm/s2 at most, and
# an unanswered question about the bed stops the test, it doesn't fail it.
# Version 5. ORDER=PLAIN for the short first test.
# Version 4. Average, fastest and slowest are without T0, which is fixed.
# Version 3. The time left knows all speed levels.
#
# HEAD_TORTURE_TEST COUNT=100 changes heads 100 times in a mixed order, checks each
# change, and times it. HEAD_TORTURE_STOP ends it after the current change.
# The bed must be empty. It heats nothing and feeds no filament.
#
# The order goes through every "from and to" pair of the fitted heads once before any
# pair comes back: 42 changes with seven heads. Each round is shuffled again.
# ORDER=PLAIN goes T1, T2 and so on to T6 and T0 instead, so a few changes already use
# each head equally often: 7 changes for each round.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [head_torture_test] section (see head_torture_test.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os, random, re, time

T0_EXTRUDER, SHARED_EXTRUDER = 'extruder', 'flexible_extruder'
MAX_COUNT = 1000
MAX_ACCEL = 10000.       # mm/s2 for the drives between two changes
# Seconds for one change before any has been timed
GUESS = {'fast': 4.2, 'middle': 5.6, 'steady': 10., 'stock': 14.3}
MOTORS = {'stepper_x': "T0's left-right motor",
          'dual_carriage': "the T1 to T6 left-right motor",
          'stepper_y': "a front-back motor", 'stepper_y1': "a front-back motor"}

class Stop(Exception):
    pass

class Problem(Exception):
    pass

def one_round(heads, start, rng):
    # Every ordered pair of heads once, as one chain that begins and ends at "start"
    # (Hierholzer's algorithm, with the ways out of each head shuffled)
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

def plain_round(heads, start):
    # Each head once, from the one after "start"
    at = heads.index(start) + 1
    return list(heads[at:]) + list(heads[:at])

def head_list(heads):
    names = ["T%d" % h for h in heads]
    return names[0] if len(names) == 1 else (
        ", ".join(names[:-1]) + " and " + names[-1])

class LateCommands(logging.Handler):
    # Sovol's boards only log a command that came too late, they don't stop
    def __init__(self):
        logging.Handler.__init__(self)
        self.count = 0
    def emit(self, record):
        try:
            # Not the advice of the noise cancelling, "... instead of a
            # 'Timer too close' shutdown"
            if re.search("Timer too close(?!' shutdown)", record.getMessage()):
                self.count += 1
        except Exception:
            pass

class HeadTortureTest:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        # Where to drive to between changes, in mm. T0 and T1 to T6 all reach it.
        self.x_range = config.getfloatlist('x_range', (60., 240.), count=2)
        self.y_range = config.getfloatlist('y_range', (120., 280.), count=2)
        self.height = config.getfloat('height', 20., minval=10., maxval=100.)
        self.travel_speed = config.getfloat('travel_speed', 500., above=0.)
        # A motor that slips moves by about 0.8 mm. The switches repeat far better.
        self.tolerance = config.getfloat('tolerance', 0.5, above=0.)
        folder = os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file']))
        self.save_file = os.path.join(folder, 'head_torture_test.saved')
        self.last = self._read_saved()
        self.stop_reason = None
        self.plain = False
        self.retry_marks = set()
        self.late = LateCommands()
        self._reset('idle')
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
        self.gcode.register_command('HEAD_TORTURE_TEST',
                                    self.cmd_HEAD_TORTURE_TEST,
                                    desc=self.cmd_HEAD_TORTURE_TEST_help)
        self.gcode.register_command('HEAD_TORTURE_STOP',
                                    self.cmd_HEAD_TORTURE_STOP,
                                    desc=self.cmd_HEAD_TORTURE_STOP_help)
    def _reset(self, state, count=0, heads=(), seed=0):
        self.state, self.count, self.heads, self.seed = state, count, heads, seed
        self.done = self.retries = 0
        self.from_head = self.to_head = None
        self.times = []                 # of every change, in seconds
        self.real = []                  # (seconds, put back, fetched), see _change
        self.per_head = {h: 0 for h in heads}
        self.retries_by_head = {h: 0 for h in heads}
        self.position_error = None
        self.problem = ''
        self.level = None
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
        if extruder == T0_EXTRUDER:
            return 0
        changer = self._status('nozzle_changer')
        if extruder == SHARED_EXTRUDER and changer.get('has_nozzle_attached'):
            return changer.get('current_nozzle_id')
        return None
    def _speed_level(self):
        return self._status('head_change_speed').get('level')
    def _why_not(self, heads):
        # None if a test can start
        state = self._status('print_stats').get('state')
        if state in ('printing', 'paused'):
            return "a print is %s" % (state,)
        feeder = self._status('auxiliary_feed')
        if feeder.get('loading') or feeder.get('unloading'):
            return "filament is being loaded or unloaded"
        if len(heads) < 2:
            return "it needs at least two heads"
        changer = self._status('nozzle_changer')
        out = [h for h in range(1, 7) if changer.get('nozzle_%d_state' % h) == 0]
        if len(out) > 1:
            return "%s are out of their docks. Put them back first" % (
                head_list(out),)
        if out and not changer.get('has_nozzle_attached'):
            return ("%s is out of its dock but isn't locked on. Put it back"
                    " first" % (head_list(out),))
        return None
    # Commands
    cmd_HEAD_TORTURE_TEST_help = (
        "Change heads COUNT times in a mixed order and check each change."
        " The bed must be empty")
    def cmd_HEAD_TORTURE_TEST(self, gcmd):
        if self.is_running():
            raise gcmd.error("The head change test is already running")
        fitted = self._fitted_heads()
        heads = fitted
        wanted = gcmd.get('HEADS', None)
        if wanted is not None:
            try:
                heads = sorted({int(h.strip().upper().lstrip('T'))
                                for h in wanted.split(',')})
            except ValueError:
                raise gcmd.error("HEADS needs a list such as HEADS=0,2,5")
            missing = [h for h in heads if h not in fitted]
            if missing:
                raise gcmd.error("The head change test can't use T%d: it isn't"
                                 " fitted" % (missing[0],))
        count = gcmd.get_int('COUNT', max(1, len(heads) * (len(heads) - 1)),
                             minval=1, maxval=MAX_COUNT)
        order = gcmd.get('ORDER', 'MIXED').strip().upper()
        if order not in ('MIXED', 'PLAIN'):
            raise gcmd.error("ORDER needs MIXED or PLAIN")
        seed = gcmd.get_int('SEED', random.randint(1, 9999), minval=0)
        reason = self._why_not(heads)
        if reason is not None:
            raise gcmd.error("The head change test can't start: %s" % (reason,))
        self.stop_reason = None
        self._reset('homing', count, heads, seed)
        self.plain = order == 'PLAIN'
        self.level = self._speed_level()
        gcmd.respond_info(
            "Head change test: %d changes between %s%s, order %s. Homing first."
            " HEAD_TORTURE_STOP ends it after the current change"
            % (count, head_list(heads),
               ", speed " + self.level if self.level else "",
               "plain" if self.plain else seed))
        self.reactor.register_callback(self._run)
    cmd_HEAD_TORTURE_STOP_help = "End the head change test after this change"
    def cmd_HEAD_TORTURE_STOP(self, gcmd):
        if not self.is_running():
            gcmd.respond_info("The head change test isn't running")
            return
        self.stop_reason = "you stopped it"
    def is_running(self):
        return self.state in ('homing', 'running', 'checking')
    # The test. It runs beside the other commands, so that HEAD_TORTURE_STOP and
    # anything else sent to the printer gets its turn between two changes.
    def _run(self, eventtime):
        logging.getLogger().addHandler(self.late)
        self.late.count = 0
        state, problem = 'failed', ''
        try:
            self._home()
            start = self._positions()
            self._changes()
            self.state = 'checking'
            self._check_positions(start)
            state = 'check' if self.retries or self.late.count else 'passed'
        except Stop as e:
            state, problem = 'stopped', str(e)
        except (Problem, self.printer.command_error) as e:
            problem = str(e)
        except Exception as e:
            logging.exception("head_torture_test")
            problem = "the test itself went wrong: %s" % (e,)
        logging.getLogger().removeHandler(self.late)
        try:
            self._script(self._testing(0), check=False)
        except Exception:
            logging.exception("head_torture_test: end")
        self._finish(state, problem)
    def _script(self, script, check=True):
        if not script:
            return
        with self.gcode.get_mutex():
            if check:
                # Here nothing else can come in between the check and the script
                self._check_free()
            try:
                self.gcode.run_script_from_command(script)
            except self.printer.command_error as e:
                # The question about the bed comes before a homing. Nothing has moved
                # when it ends with "stop" or without an answer, so it is no fault
                if str(e).startswith("Bed check: stopped"):
                    raise Stop(self.stop_reason or "the bed isn't clear")
                if str(e).startswith("Bed check: nobody answered"):
                    raise Stop(self.stop_reason
                               or "nobody answered the question about the bed")
                raise
    def _check_free(self):
        if self.printer.is_shutdown():
            raise Problem("the printer has shut down")
        if self.stop_reason is not None:
            raise Stop(self.stop_reason)
        state = self._status('print_stats').get('state')
        if state in ('printing', 'paused'):
            raise Stop("a print was started")
        if self.state != 'homing':
            homed = self._status('toolhead').get('homed_axes', '').lower()
            if not all([a in homed for a in 'xyz']):
                raise Stop("the motors were switched off")
            if self._head_in_use() != self.to_head:
                raise Stop("another command changed the head")
    def _testing(self, value):
        # Our quicker head changes otherwise only join up their moves in a print
        macro = self.printer.lookup_object('gcode_macro _QUICK_CHANGE', None)
        if macro is None or 'testing' not in macro.variables:
            return ''
        return ("SET_GCODE_VARIABLE MACRO=_QUICK_CHANGE VARIABLE=testing"
                " VALUE=%d" % (value,))
    def _drive(self, rng):
        # The caller holds the mutex. The limit that was set before comes back
        run = self.gcode.run_script_from_command
        accel = self._status('toolhead').get('max_accel') or 0.
        if accel > MAX_ACCEL:
            run("SET_VELOCITY_LIMIT ACCEL=%d" % (MAX_ACCEL,))
        try:
            run("G90\nG1 X%.1f Y%.1f F%d\nM400" % (
                rng.uniform(*self.x_range), rng.uniform(*self.y_range),
                self.travel_speed * 60.))
        finally:
            if accel > MAX_ACCEL and not self.printer.is_shutdown():
                run("SET_VELOCITY_LIMIT ACCEL=%.3f" % (accel,))
    def _home(self):
        self._script("G28\nTURN_OFF_HEATERS\nM400")
        homed = self._status('toolhead').get('homed_axes', '').lower()
        if not all([a in homed for a in 'xyz']):
            raise Problem("homing didn't finish")
    def _changes(self):
        rng = random.Random(self.seed)
        first = 0 if 0 in self.heads else self.heads[0]
        self.to_head = self._head_in_use()
        self.state = 'running'
        self._script("%s\nG90\nG1 Z%.1f F600" % (self._testing(1), self.height))
        with self.gcode.get_mutex():
            self._check_free()
            self._drive(rng)
        if self.to_head != first:
            # Pick up a head of the test first. Not counted
            self._change(first, rng)
        chain = []
        while self.done < self.count:
            if not chain:
                chain = (plain_round(self.heads, self.to_head) if self.plain
                         else one_round(self.heads, self.to_head, rng))
            taken = self._change(chain.pop(0), rng)
            self.done += 1
            self.per_head[self.to_head] += 1
            self.times.append(taken)
            if self.put_back not in (None, self.to_head) and self.to_head:
                self.real.append((taken, self.put_back, self.to_head))
    def _change(self, head, rng):
        before = self.to_head
        # T0 is fixed: the head on the carriage stays there while T0 is in use. So the
        # times are only those of the changes that put one back and fetch another one
        changer = self._status('nozzle_changer')
        self.put_back = (changer.get('current_nozzle_id')
                         if changer.get('has_nozzle_attached') else None)
        self.retry_marks.clear()
        with self.gcode.get_mutex():
            self._check_free()
            self.from_head, self.to_head = before, head
            self.level = self._speed_level()
            begun = self.reactor.monotonic()
            try:
                self.gcode.run_script_from_command("_T_INNER T=%d MAP=0" % (head,))
                self._drive(rng)
            finally:
                self.retries += len(self.retry_marks)
                for mark in self.retry_marks:
                    # One head is put away, then the next one is picked up
                    h = before if mark[0] == 'NOZZLE_PLACE' else head
                    if h is not None:
                        self.retries_by_head[h] = self.retries_by_head.get(h, 0) + 1
            taken = self.reactor.monotonic() - begun
            # Outside a print Sovol's code may only show a message and carry on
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
        return taken
    # Has a motor lost its place? Homing again shows it: the steps sent since the
    # first homing must fit the position that the switches give now.
    def _positions(self):
        toolhead = self.printer.lookup_object('toolhead')
        toolhead.wait_moves()
        toolhead.flush_step_generation()
        res = {}
        for s in toolhead.get_kinematics().get_steppers():
            name = s.get_name()
            if name in MOTORS:
                res[name] = (s.get_mcu_position() * s.get_step_dist()
                             - s.get_commanded_position())
        return res
    def _check_positions(self, start):
        self._script("G28 X Y\nM400", check=False)
        end = self._positions()
        errors = {n: abs(end[n] - start[n]) for n in start if n in end}
        if not errors:
            return
        worst = max(errors, key=errors.get)
        self.position_error = round(errors[worst], 3)
        if errors[worst] > self.tolerance:
            raise Problem("every change worked, but %s lost its place by %.2f mm"
                          % (MOTORS[worst], errors[worst]))
    # Sovol's code tries again by calling its two commands with a number
    def _handle_ready(self):
        for name in ('NOZZLE_GRAB', 'NOZZLE_PLACE'):
            old = self.gcode.register_command(name, None)
            if old is None:
                continue
            self.gcode.register_command(
                name, lambda g, n=name, f=old: self._handle_step(g, n, f))
    def _handle_step(self, gcmd, name, func):
        if self.state == 'running':
            self._note_step(gcmd, name)
        func(gcmd)
    def _note_step(self, gcmd, name):
        phase = gcmd.get_int('PHASE', 0)
        retry = gcmd.get_int('RETRY_NUM', 0)
        purge = gcmd.get_int('PURGE_STEP', 0)
        if retry:
            self.retry_marks.add((name, 'retry', retry))
        if purge and phase == 1:
            self.retry_marks.add((name, 'nudge', retry, purge))
        if name == 'NOZZLE_GRAB' and phase in (2, 3):
            self.retry_marks.add((name, 'unlock', retry, phase))
    # Results
    def _figures(self):
        times = [t for t, a, b in self.real]
        slowest = max(self.real) if times else (None, None, None)
        return {
            'count': self.count, 'done': self.done, 'level': self.level,
            'average': round(sum(times) / len(times), 2) if times else None,
            'fastest': round(min(times), 2) if times else None,
            'slowest': round(slowest[0], 2) if times else None,
            'slowest_from': slowest[1], 'slowest_to': slowest[2],
            'retries': self.retries, 'late_commands': self.late.count,
            'position_error': self.position_error,
            'from': self.from_head, 'to': self.to_head,
            'per_head': {"T%d" % h: n for h, n in self.per_head.items()},
            'recent': [round(t, 2) for t in self.times[-40:]],
            'retries_by_head': {"T%d" % h: n
                                for h, n in self.retries_by_head.items()},
            'seed': self.seed, 'problem': self.problem}
    def _finish(self, state, problem):
        self.problem = problem
        self.last = dict(self._figures(), state=state, finished=int(time.time()))
        self.state = state
        self._write_saved()
        f = self.last
        lines = []
        if state in ('passed', 'check'):
            lines.append("Head change test passed: %d changes" % (self.done,)
                         if state == 'passed' else
                         "Head change test finished, but not cleanly: %d changes"
                         % (self.done,))
        elif state == 'stopped':
            lines.append("Head change test stopped after %d of %d changes: %s"
                         % (self.done, self.count, problem))
        else:
            where = ""
            if self.done < self.count and self.to_head is not None \
                    and self.from_head is not None:
                where = " at change %d of %d, T%d to T%d" % (
                    self.done + 1, self.count, self.from_head, self.to_head)
            lines.append("Head change test FAILED%s: %s" % (where, problem))
        if f['average'] is not None:
            lines.append("Average %.1f s, slowest %.1f s (T%d to T%d)" % (
                f['average'], f['slowest'], f['slowest_from'], f['slowest_to']))
        lines.append("Extra tries: %d. Late commands: %d" % (
            f['retries'], f['late_commands']))
        if self.position_error is not None:
            lines.append("Position after homing again: %.2f mm off"
                         % (self.position_error,))
        self.gcode.respond_info("\n".join(lines))
    def _read_saved(self):
        try:
            with open(self.save_file) as f:
                saved = json.load(f)
            return saved if isinstance(saved, dict) else None
        except FileNotFoundError:
            return None
        except Exception:
            logging.exception("head_torture_test: can't read the last result")
            return None
    def _write_saved(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump(self.last, f)
            os.replace(self.save_file + '.new', self.save_file)
        except Exception:
            logging.exception("head_torture_test: can't save the result")
    def get_status(self, eventtime):
        res = self._figures()
        # The time left needs the changes to T0 too
        each = (round(sum(self.times) / len(self.times), 2) if self.times
                else None)
        if each is None:
            speed = self._status('head_change_speed')
            level = speed.get('level')
            each = (speed.get('seconds', {}).get(level)
                    or GUESS.get(level, GUESS['stock']))
        res.update({
            'state': self.state, 'running': self.is_running(),
            'stopping': self.is_running() and self.stop_reason is not None,
            'seconds_per_change': each,
            'seconds_left': (int(each * (self.count - self.done))
                             if self.is_running() else None),
            'heads': self._fitted_heads(), 'max_count': MAX_COUNT,
            'last': self.last})
        return res

def load_config(config):
    return HeadTortureTest(config)

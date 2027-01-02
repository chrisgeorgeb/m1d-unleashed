# Runs several tests of the Sovol M1D one after another. Version 5
#
#   TEST_RUN                             all tests that this printer has
#   TEST_RUN TESTS=system,travel,heads     only these
#   TEST_RUN FIRST=1                     the short first test after an install
#   TEST_RUN FIRST=SKIP                  don't offer it any more
#   TEST_RUN_STOP                        ends the run, or a test that was started alone
#   TEST_RUN_CONTINUE                    a person has looked at the printer: go on
#
# The tests are the ones that are already there: this file only starts them, waits for
# each result and keeps one list. The run goes on without the screen. If a test fails,
# the next one starts. If the object of the object detection test may still be on the bed,
# nothing moves above it and nothing heats.
#
# TEST_RUN_STOP waits in the queue of commands while a test runs that keeps the queue
# (all but fans and heads). The web call test_run/stop (Moonraker: POST
# /printer/test_run/stop) doesn't wait there.
#
# Version 2: motor noise cancelling (noise) can run too, the fan test waits for cool heads,
# and the status keeps the last result of each test (last), not only of the last run.
#
# Version 3: the tests of self_test (object, system, spin, travel, height,
# heaters). They replace the test "camera" of version 2.
#
# Version 4: the first test after an install. The installer writes first_test.saved with
# the state "waiting" when it puts the package on a printer that did not have it. The
# touchscreen then offers the test one time (status: first.waiting). A start or SKIP ends
# the offer, whatever the result is. Its parts limits, home and each run only with
# FIRST=1 or when TESTS names them.
#
# Version 5: a failed movement does not end the run any more. Motors and heaters go off,
# the status says what a person must look at (check), and nothing moves or heats until
# TEST_RUN_CONTINUE (Moonraker: POST /printer/test_run/continue). Then the printer homes and
# the next test starts. Without a good homing no test moves. Without good heater limits no
# test changes toolheads or heats. Such a test is "left", and its text says why.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if the
# configuration has a [test_run] section (see test_run.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, os, re, time

# id, title, help, the command, the object it needs, moves, seconds
TESTS = [
    # First, because a person must put an object on the bed and take it off
    ('object', "Object detection", "The camera must see an object on the bed.",
     'SELF_TEST TEST=object', 'self_test', True, 60),
    ('system', "System", "Boards, sensors, storage, network, camera and light.",
     'SELF_TEST TEST=system', 'self_test', False, 40),
    ('spin', "Fans", "Each fan must turn at the right speed.",
     'SELF_TEST TEST=spin', 'self_test', False, 45),
    ('fans', "Nozzle fans", "How slow each fan can run. Needs cold heads.",
     'NOZZLE_FAN_TEST', 'nozzle_fans', False, 120),
    ('travel', "Axes", "X, Y and Z travel their full length.",
     'SELF_TEST TEST=travel', 'self_test', True, 150),
    ('height', "Bed sensor", "Measures one point ten times.",
     'SELF_TEST TEST=height', 'self_test', True, 60),
    ('selector', "Filament selector", "Finds the fastest speed without lost steps.",
     'SELECTOR_TEST', 'quick_change', False, 312),
    ('heads', "Head changes", "42 changes, each one checked.",
     'HEAD_TORTURE_TEST COUNT=42', 'head_torture_test', True, 300),
    # Last, because the nozzles are hot after it
    ('heaters', "Heaters", "Each nozzle and the bed must heat fast enough.",
     'SELF_TEST TEST=heaters', 'self_test', False, 300),
    ('shake', "Vibration", "Measures T0 and one other head. Loud.",
     'VIBRATION_TEST', 'vibration_test', True, 540),
    ('noise', "Motor noise cancelling", "Measures the motors and uses the result. Loud.",
     'PHASE_CORRECTION_CALIBRATE QUICK=1', 'phase_correction', True, 270),
]
# The first test: is everything in its place after an install? It heats nothing and uses no
# filament. 14 changes fetch each head two times, so a fault in the files or in a dock shows.
# The 42 or more of the head change test look for faults that come only now and then
FIRST_TESTS = [
    ('limits', "Heater limits", "Each control board must know its highest temperature.",
     'HEATER_LIMITS', 'heater_limits', False, 5),
    ('home', "Homing", "X, Y and Z find their ends.", 'G28', 'toolhead', True, 50),
    ('each', "Each toolhead", "Fetches each toolhead two times.",
     'HEAD_TORTURE_TEST COUNT=%d ORDER=PLAIN', 'head_torture_test', True, 290),
]
FIRST = ('limits', 'home', 'selector', 'each')
ROUNDS = 2
CHANGES, HOMING_TIME = 42, 45.
FANS_TIMEOUT = 1800.
COOL, COOL_TIMEOUT = 55., 1800.   # the fan test refuses heads above 60
ENDED = ('passed', 'check', 'failed', 'stopped', 'left')
BY_HAND = "you stopped it"
NO_ANSWER = "Nobody answered the question about the bed"
# How bed_check ends a command that wanted to home
NOT_CLEAR = ("Bed check: stopped", "Bed check: nobody answered")
# The tests whose failure can leave a toolhead or an axis in a wrong place
MOVEMENTS = ('travel', 'heads', 'each')
CHANGERS = ('heads', 'each')
# What a wrong heater limit leaves out: all that fetches a toolhead from a dock, or heats
NEED_LIMITS = CHANGERS + ('heaters', 'shake')
# A test that says this did not begin, so nothing has moved
NOT_BEGUN = re.compile(r"can't start|already running|[Aa]nother test is running|can't run during|No self-test now"
                       r"|can't use T\d| needs \[")
# What puts Sovol's macros right after a change that ended halfway. Nothing here moves
MAKE_SAFE = ("TURN_OFF_HEATERS", "_SET_NOZZLE_CHANGE_EXTRUDER_CURRENT",
             "AUX_FEED_SYNC_MODE MODE=SYNC", "NC_RESTORE_AXIS_LIMIT", "G90", "M84")
DOCKS_Y = 301.          # behind this the carriage is at the docks, in mm
FAULT = "The toolhead changer reports a fault"
LOOK_TIME = 60.         # the longest look at the bed before its question, in seconds

def first_line(text):
    lines = [l.strip() for l in str(text).split('\n') if l.strip()]
    return lines[0][:1].upper() + lines[0][1:] if lines else ""

class End(Exception):
    # Ends the whole run. how is the state of the present test
    def __init__(self, how, text, why):
        Exception.__init__(self, text)
        self.how, self.why = how, why

class TestRun:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        folder = os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file']))
        self.save_file = os.path.join(folder, 'test_run.saved')
        self.running = self.stopping = False
        self.run, self.why, self.finished = [], '', None
        self.last = {}                      # id: time, state and text of its last result
        self.at = self.since = None         # the test that runs now
        self.check = None                   # what a person must look at before it goes on
        self.seen = False                   # the person has looked
        self.homing = False                 # it homes after that
        self.clear = False                  # and says that the bed is empty
        self.heard = None                   # what the console says meanwhile
        self._read_saved()
        self.first_file = os.path.join(folder, 'first_test.saved')
        self.first = self._read_first()
        if self.first == 'waiting':
            self.printer.register_event_handler('klippy:ready', self._watch_first)
        self.gcode.register_command('TEST_RUN', self.cmd_TEST_RUN,
                                    desc=self.cmd_TEST_RUN_help)
        self.gcode.register_command('TEST_RUN_STOP', self.cmd_TEST_RUN_STOP,
                                    desc=self.cmd_TEST_RUN_STOP_help)
        self.gcode.register_command('TEST_RUN_CONTINUE', self.cmd_TEST_RUN_CONTINUE,
                                    desc=self.cmd_TEST_RUN_CONTINUE_help)
        self.gcode.register_output_handler(self._listen)
        webhooks = self.printer.lookup_object('webhooks')
        webhooks.register_endpoint('test_run/stop', self._handle_stop)
        webhooks.register_endpoint('test_run/continue', self._handle_continue)
    def _listen(self, msg):
        if self.heard is not None:
            self.heard.append(msg)
    # What the printer says
    def _object(self, name):
        return self.printer.lookup_object(name, None)
    def _status(self, name):
        obj = self._object(name)
        return {} if obj is None else obj.get_status(self.reactor.monotonic())
    def _tests(self):
        own = self._object('self_test')
        own = own.tests() if own is not None else {}
        return [t for t in TESTS if (t[0] in own if t[4] == 'self_test'
                                     else self._object(t[4]) is not None)]
    def _first_tests(self):
        # In the order of FIRST, without what this printer does not have
        known = {t[0]: t for t in self._tests()}
        known.update({t[0]: t for t in FIRST_TESTS
                      if self._object(t[4]) is not None})
        return [known[i] for i in FIRST if i in known]
    def _each_count(self):
        return ROUNDS * max(1, len(self._status('head_torture_test').get('heads')
                                   or range(7)))
    def _seconds(self, test):
        if test[0] in ('heads', 'each'):
            each = self._status('head_torture_test').get('seconds_per_change')
            if each:
                count = CHANGES if test[0] == 'heads' else self._each_count()
                return int(count * each + 2 * HOMING_TIME)
        return test[6]
    def _why_not(self):
        # None if nothing else is going on
        state = self._status('print_stats').get('state')
        if state in ('printing', 'paused'):
            return "a print is %s" % (state,)
        feeder = self._status('auxiliary_feed')
        if feeder.get('loading') or feeder.get('unloading'):
            return "filament is being loaded or unloaded"
        for name in ('head_torture_test', 'head_limit_test', 'speed_limit_test'):
            if self._status(name).get('running'):
                return "another test is running"
        if (self._status('nozzle_fans').get('testing')
            or self._status('vibration_test').get('state') == 'measuring'
            or (self._status('flow_test').get('now') or {}).get('state')
                == 'making'):
            return "another test is running"
        if self._status('phase_correction').get('job'):
            return "another test is running"
        if self._status('bed_check').get('state', 'idle') != 'idle':
            return "the bed check is at work"
        if self._status('self_test').get('active'):
            return "another test is running"
        return None
    # Commands
    cmd_TEST_RUN_help = ("Run several tests one after another. The bed must be"
                         " empty. TESTS=system,travel,heads chooses")
    def cmd_TEST_RUN(self, gcmd):
        if self.running:
            raise gcmd.error("The tests are already running")
        first = gcmd.get('FIRST', '0').strip().upper()
        if first == 'SKIP':
            self._answer_first('skipped')
            return
        tests = self._tests()
        usual = ','.join([t[0] for t in tests])
        if first not in ('0', ''):
            usual = ','.join([t[0] for t in self._first_tests()])
        more = [t for t in self._first_tests() if t in FIRST_TESTS]
        tests = [t for t in more if t[0] != 'each'] + tests \
            + [t for t in more if t[0] == 'each']
        ids = [t[0] for t in tests]
        wanted = [w.strip().lower() for w in
                  gcmd.get('TESTS', usual).split(',') if w.strip()]
        wrong = [w for w in wanted if w not in ids]
        if wrong or not wanted:
            raise gcmd.error("TEST_RUN needs TESTS= with one or more of: %s"
                             % (', '.join(ids),))
        reason = self._why_not()
        if reason is not None:
            raise gcmd.error("The tests can't start: %s" % (reason,))
        tests = [t for t in tests if t[0] in wanted]
        self.run = [{'id': t[0], 'state': 'waiting', 'text': ''} for t in tests]
        self.running, self.stopping = True, False
        self.why, self.finished = '', None
        if 'each' in wanted:
            self._answer_first('started')
        minutes = max(1, round(sum([self._seconds(t) for t in tests]) / 60.))
        gcmd.respond_info("Test run: %s, about %d minute%s. TEST_RUN_STOP ends it" % (
            ', '.join([t[1] for t in tests]), minutes, "" if minutes == 1 else "s"))
        self.reactor.register_callback(lambda e: self._run(tests))
    cmd_TEST_RUN_STOP_help = "End the run of several tests, or the test that runs now"
    def cmd_TEST_RUN_STOP(self, gcmd):
        if not self._stop():
            gcmd.respond_info("No test is running")
    cmd_TEST_RUN_CONTINUE_help = "You have looked at the printer: the tests go on"
    def cmd_TEST_RUN_CONTINUE(self, gcmd):
        if not self._continue(gcmd.get_int('CLEAR', 0, minval=0, maxval=1)):
            gcmd.respond_info("No test run waits for you")
    def _handle_continue(self, web_request):
        web_request.send({'continuing':
                          self._continue(web_request.get_int('clear', 0))})
    def _continue(self, clear):
        if self.check is None or self.stopping:
            return False
        self.seen, self.clear = True, bool(clear)
        return True
    def _handle_stop(self, web_request):
        web_request.send({'stopping': self._stop()})
    def _stop(self):
        # Also ends a test that was started alone. True if there was something to end
        found = self.running
        self.stopping = self.running
        for stop in (self._stop_heads, self._stop_fans, self._stop_shake,
                     self._stop_noise, self._stop_self):
            try:
                found = stop() or found
            except Exception:
                # That test then comes to its own end
                logging.exception("test_run: stop")
        if found:
            self._stop_question()
        return found
    def _stop_question(self):
        # A test that homes can wait for "Is the bed clear?". Cancel answers it. While the
        # printer still looks at the bed, the question is not there yet
        bed = self._object('bed_check')
        if not hasattr(bed, '_answer'):
            return
        def state():
            status = self._status('bed_check')
            return 'idle' if status.get('in_print') else status.get('state')
        def answer(eventtime):
            end = eventtime + LOOK_TIME
            while (state() == 'looking' and not self.printer.is_shutdown()
                   and self.reactor.monotonic() < end):
                self.reactor.pause(self.reactor.monotonic() + .1)
            if state() == 'asking':
                bed._answer('stop', force=True)
        self.reactor.register_callback(answer)
    def _stop_heads(self):
        found = False
        for name in ('head_torture_test', 'head_limit_test', 'speed_limit_test'):
            test = self._object(name)
            if test is not None and test.is_running():
                test.stop_reason = BY_HAND
                found = True
        return found
    def _stop_fans(self):
        test = self._object('nozzle_fans')
        if test is None or test.test is None:
            return False
        test._test_end(False, "The fan test was stopped. The earlier result stays")
        return True
    def _stop_shake(self):
        test = self._object('vibration_test')
        if (not hasattr(test, 'ask_stop')
            or self._status('vibration_test').get('state') != 'measuring'):
            return False
        test.ask_stop()
        return True
    def _stop_noise(self):
        # It ends after the present movement. The old values stay in use
        test = self._object('phase_correction')
        if test is None or not getattr(test, 'progress', None):
            return False
        test.stop_request = True
        return True
    def _stop_self(self):
        test = self._object('self_test')
        return test is not None and test.stop()
    # The run. It goes on beside the queue of commands, as the head change test does
    def _run(self, tests):
        on_bed = False      # the object of the object detection test may still be there
        no_home = no_limits = ''            # why the tests that need them are left out
        try:
            if [t for t in tests if t[0] in ('fans', 'heads', 'each')]:
                # Both need cold heads
                self._script("TURN_OFF_HEATERS")
            for test, entry in zip(tests, self.run):
                self._check_free()
                if on_bed and (test[5] or test[0] == 'heaters'):
                    self._set(entry, 'left', "An object can still be on the bed")
                    continue
                if no_home and (test[5] or test[0] == 'heaters'):
                    self._set(entry, 'left', no_home)
                    continue
                if no_limits and test[0] in NEED_LIMITS:
                    self._set(entry, 'left', no_limits)
                    continue
                self.at, self.since = test[0], self.reactor.monotonic()
                self._set(entry, 'running', '')
                begun = True
                broken = False      # the test ended in the middle of a movement
                try:
                    if test[4] == 'self_test':
                        state, text = self._test_self(test[0], test[3])
                    else:
                        state, text = getattr(self, '_test_' + test[0])(test[3])
                except self.printer.command_error as e:
                    state, text = 'failed', first_line(e)
                    begun = not NOT_BEGUN.search(text)
                    broken = test[5] and begun
                    if self.stopping:
                        state, text = 'stopped', "You stopped it"
                    elif self.printer.is_shutdown():
                        raise End('stopped', "The printer stopped during this test",
                                  "the printer stopped")
                self.at = None
                if state == 'failed' and text.startswith(NOT_CLEAR):
                    # Nothing is wrong, and the next test would ask the same again
                    text, why = (("You stopped it", BY_HAND) if self.stopping else
                                 (NO_ANSWER, NO_ANSWER[0].lower() + NO_ANSWER[1:])
                                 if text.startswith(NOT_CLEAR[1]) else
                                 ("The bed isn't clear", "the bed isn't clear"))
                    self._set(entry, 'stopped', text)
                    raise End(None, '', why)
                self._set(entry, state, text)
                if (test[4] == 'self_test' and state == 'stopped'
                    and text in ("You stopped it", "The bed isn't clear", NO_ANSWER)):
                    # A self-test says it itself. The next test would ask the same again
                    raise End(None, '', text[0].lower() + text[1:])
                if test[0] == 'object':
                    on_bed = not self._object('self_test').bed_empty
                if state != 'failed':
                    continue
                if test[0] == 'limits':
                    no_limits = "Left out, because a heater limit is wrong"
                elif test[0] == 'home':
                    self._make_safe()
                    no_home = "Left out, because homing failed"
                elif test[5] and (broken or (begun and test[0] in MOVEMENTS)
                                  or (test[0] == 'height' and self._no_height())
                                  or self._docks_wrong()):
                    self._make_safe()
                    later = [t for t in tests[tests.index(test) + 1:]
                             if (t[5] or t[0] == 'heaters') and not on_bed
                             and not (no_limits
                                      and t[0] in NEED_LIMITS)]
                    if later and not self._ask(test, text):
                        no_home = "Left out, because homing failed"
        except End as e:
            self._end(e.how, str(e), e.why)
        except Exception as e:
            logging.exception("test_run")
            self._end('failed', "The test run itself went wrong: %s"
                      % (first_line(e),), "of a fault in the test run")
        else:
            self._end(why=BY_HAND if self.stopping else '')
    # A person must look at the printer before anything moves or heats again
    def _make_safe(self):
        for command in MAKE_SAFE:
            if command.startswith("AUX") and self._object('auxiliary_feed') is None:
                continue
            try:
                with self.gcode.get_mutex():
                    self.gcode.run_script_from_command(command)
            except Exception:
                # A printer without that part doesn't have the command
                logging.info("test_run: %s didn't work", command)
    def _no_height(self):
        # The bed sensor test ended before its ten measurements. Without that, a failure
        # is only a spread that is too large
        result = self._object('self_test').results.get('height') or {}
        return 'Difference' not in [r.get('name') for r in result.get('rows') or []]
    def _heads_out(self):
        changer = self._status('nozzle_changer')
        return [h for h in range(1, 7) if changer.get('nozzle_%d_state' % h) == 0]
    def _docks_wrong(self):
        # Why a toolhead can't be used now, or None
        changer, out = self._status('nozzle_changer'), self._heads_out()
        if len(out) > 1:
            return "%s are out of their docks" % (
                ' and '.join(["T%d" % h for h in out]),)
        if out and changer.get('lock_status') != 'LOCKED':
            return "T%d is out of its dock, but is not locked on" % (out[0],)
        if changer.get('system_state') == 'FAULT':
            return FAULT
        return None
    def _what_to_check(self, test, text, docks):
        # For CheckStep.qml of the touchscreen, in the words of head_limit_test: the kind
        # of picture, its toolhead, and what to do. Three steps fit
        out = self._heads_out()
        found = re.search(r"\bT([1-6])\b", text)
        head = out[0] if out else int(found.group(1)) if found else None
        place = self._status('toolhead').get('position')
        at_docks = place is not None and place[1] > DOCKS_Y
        picture, look = 'dock', []
        if len(out) > 1:
            picture = 'out'
            look.append("Put %s back in their docks by hand" % (
                ' and '.join(["T%d" % h for h in out]),))
        elif docks not in (None, FAULT) and out:
            picture = 'out'
            look.append("Hold T%d, it can fall. Put it back in its dock" % (head,))
        elif test[0] in CHANGERS and out:
            picture = 'carriage'
            look.append("Check that T%d is straight on the carriage" % (head,))
        elif test[0] in CHANGERS:
            look.append("Check that each toolhead is fully in its dock")
        if test[0] not in CHANGERS and picture == 'dock':
            picture = 'gantry'
            look.append("Move the gantry to the front. The two sides must be level")
            look.append("Check that nothing touches the belts or the tubes")
        elif at_docks:
            look.append("Pull the carriage gently to the front")
            if picture != 'out':
                picture = 'pull' if out else 'free'     # free: each toolhead stays in its dock
        elif 'lost its place' in text:
            look.append("Check that nothing touches the belts or the tubes")
        else:
            look.append("Remove loose filament from the dock%s" % (
                " of T%d" % (head,) if head else "s",))
        return {'picture': picture, 'head': head,
                'look': look[:2] + ["Check that the bed is empty"]}
    def _ask(self, test, text):
        # Waits for Continue, then homes. False if the homing failed. Motors and heaters
        # are off meanwhile, so there is no time limit
        docks, looks = self._docks_wrong(), 0
        try:
            while True:
                self.seen = self.clear = False
                self.check = dict(self._what_to_check(test, text, docks),
                                  test=test[0], text=text, looks=looks,
                                  still=docks if looks else None)
                self.gcode.respond_info(
                    "The test run waits: %s. Look at the printer, then send"
                    " TEST_RUN_CONTINUE. TEST_RUN_STOP ends the run" % (docks or text,))
                while not self.seen:
                    self._check_free()
                    self.reactor.pause(self.reactor.monotonic() + .2)
                docks = self._docks_wrong()
                if docks == FAULT:
                    # A person has looked, and the switches say that the docks are right
                    for command in ("NOZZLE_RESET_FAULT", "NOZZLE_CLEAR_FAULT FORCE=1"):
                        if docks is not None:
                            self._script(command)
                            docks = self._docks_wrong()
                if docks is None:
                    break
                looks += 1
            clear = self.clear
        finally:
            self.check = None
        if clear and hasattr(self._object('bed_check'), 'cmd_BED_IS_CLEAR'):
            self._script("BED_IS_CLEAR")
        self.homing = True
        try:
            if self._test_home("G28")[0] == 'passed':
                return True
        except self.printer.command_error as e:
            if self.printer.is_shutdown():
                raise End(None, '', "the printer stopped")
            if self.stopping:
                self._make_safe()
                raise End(None, '', BY_HAND)
            if str(e).startswith(NOT_CLEAR):
                raise End(None, '', "the bed isn't clear" if str(e).startswith(
                    NOT_CLEAR[0]) else NO_ANSWER[0].lower() + NO_ANSWER[1:])
            logging.info("test_run: homing after a check: %s", e)
        finally:
            self.homing = False
        self._make_safe()
        return False
    def _set(self, entry, state, text):
        # New lists each time: Klipper only reports a value that is another object
        i = [n for n, e in enumerate(self.run) if e['id'] == entry['id']][0]
        self.run = self.run[:i] + [dict(entry, state=state, text=text)] \
            + self.run[i + 1:]
        if state in ENDED and state != 'left':
            self.last = dict(self.last, **{entry['id']: {
                'time': int(time.time()), 'state': state, 'text': text}})
            if entry['id'] == 'selector' and state in ('passed', 'failed'):
                self.last['selector']['rows'] = self._selector_rows()
        self._save()
    def _check_free(self):
        if self.printer.is_shutdown():
            raise End('stopped', "The printer stopped", "the printer stopped")
        if self.stopping:
            raise End('stopped', "You stopped it", BY_HAND)
        state = self._status('print_stats').get('state')
        if state in ('printing', 'paused'):
            raise End('stopped', "A print was started", "a print was started")
    def _script(self, script):
        with self.gcode.get_mutex():
            self._check_free()
            self.heard = []
            try:
                self.gcode.run_script_from_command(script)
                return '\n'.join(self.heard)
            finally:
                self.heard = None
    def _wait(self, busy, longest=None):
        begun = self.reactor.monotonic()
        while busy():
            now = self.reactor.monotonic()
            if self.printer.is_shutdown():
                raise End('stopped', "The printer stopped during this test",
                          "the printer stopped")
            if longest is not None and now > begun + longest:
                return False
            self.reactor.pause(now + .5)
        return True
    def _end(self, how=None, text='', why=''):
        run = []
        for e in self.run:
            if e['state'] == 'running':
                e = dict(e, state=how or 'stopped', text=text)
                self.last = dict(self.last, **{e['id']: {
                    'time': int(time.time()), 'state': e['state'], 'text': text}})
            elif e['state'] == 'waiting':
                e = dict(e, state='left')
            run.append(e)
        self.run, self.why = run, why
        self.at = self.since = None
        self.finished = int(time.time())
        self.running = self.stopping = False
        self._save()
        titles = {t[0]: t[1] for t in TESTS + FIRST_TESTS}
        words = {'passed': "passed", 'check': "look at this", 'failed': "FAILED",
                 'stopped': "stopped", 'left': "not done"}
        lines = ["Test run finished: %d of %d passed" % (
            len([e for e in run if e['state'] == 'passed']), len(run))]
        if why:
            lines[0] = "Test run ended early, because %s" % (why,)
        for e in run:
            lines.append("%s: %s%s" % (titles[e['id']], words[e['state']],
                                       ". " + e['text'] if e['text'] else ""))
        self.gcode.respond_info('\n'.join(lines))
    # The tests. Each returns its state and one line
    def _too_warm(self):
        return [n for n, h in self._object('heaters').heaters.items()
                if n != 'heater_bed' and (n.startswith('extruder')
                                          or 'nozzle' in n.lower())
                and h.get_status(self.reactor.monotonic())['temperature'] > COOL]
    def _test_fans(self, command):
        if not self._wait(lambda: self._too_warm() and not self.stopping,
                          COOL_TIMEOUT):
            return 'failed', "The heads did not become cool"
        self._check_free()
        self._script(command)
        if not self._wait(lambda: self._status('nozzle_fans').get('testing'),
                          FANS_TIMEOUT):
            raise End('failed', "The fan test doesn't come to an end",
                      "the fan test hangs")
        if self.stopping:
            return 'stopped', "You stopped it"
        result = self._status('nozzle_fans').get('result') or {}
        text = first_line(result.get('text') or "")
        if result.get('ok'):
            return 'passed', "Every fan turns well"
        if "failed" in text or "measured nothing" in text:
            return 'failed', text
        return 'check', text or "The fan test gave no result"
    def _test_self(self, name, command):
        # self_test keeps the lines of each result. Here only the main one
        test = self._object('self_test')
        before = test.results.get(name)
        self._script(command)
        while test.active == name:      # the object test goes on beside the command
            self.reactor.pause(self.reactor.monotonic() + .2)
        result = test.results.get(name)
        if result is None or result is before:
            return 'failed', "It gave no result"
        return result['state'], result['text']
    def _test_selector(self, command):
        heard = self._script(command)
        for line in heard.split('\n'):
            if "Selector test PASSED" in line:
                return 'passed', first_line(
                    line.split("PASSED, ")[-1]).split(". ")[0]
            if "Selector test FAILED" in line:
                return 'failed', first_line(
                    line.split("FAILED: ")[-1]).split(". ")[0]
            if "Selector test stopped" in line:
                return 'stopped', "You stopped it"
        return 'check', "The selector test gave no result"
    def _selector_rows(self):
        # Each speed of the selector test, for the result on the touchscreen
        rows = getattr(self._object('quick_change'), 'selector_rows', None) or []
        return [{'name': "%.0f mm/s" % (r['speed'],), 'state': r['state'],
                 'value': "Not tested" if r['state'] == 'left'
                 else "Correct" if r['state'] == 'passed'
                 else "Lost its position" if r['off'] is None
                 else "%.2f mm off" % (r['off'],)} for r in rows]
    def _test_limits(self, command):
        # One line for each heater: "NAME: shuts down above 310 C, board OK"
        words = {'extruder': 'toolhead 0', 'heater_bed': 'the bed'}
        wrong, unsure, good = [], [], 0
        for line in self._script(command).split('\n'):
            name, found, text = line.strip().lstrip('/ ').partition(': ')
            if not found or 'switched off' in text:
                continue
            name = words.get(name, name.replace('Nozzle_', 'toolhead '))
            if text.endswith('board OK'):
                good += 1
            elif 'NOT CONFIRMED' in text:
                unsure.append(name)
            else:
                wrong.append(name)
        # The touchscreen has room for two names. HEATER_LIMITS shows all of them
        def which(names):
            if len(names) > 2:
                return "limits of %d heaters are" % (len(names),), "limits of %d heaters" % (len(names),)
            names = ', '.join(names) or "every heater"
            return "limit of %s is" % (names,), "limit of %s" % (names,)
        if wrong:
            return 'failed', "The heat %s not correct. Do not print yet" % (
                which(wrong)[0],)
        if unsure or not good:
            return 'check', ("The heat %s can't be read."
                             " Type HEATER_LIMITS in the console" % (
                                 which(unsure)[1],))
        return 'passed', "%d heaters have their limit" % (good,)
    def _test_home(self, command):
        self._script(command)
        homed = self._status('toolhead').get('homed_axes', '').lower()
        if not all([a in homed for a in 'xyz']):
            return 'failed', "Homing didn't finish"
        return 'passed', "X, Y and Z found their ends"
    def _test_each(self, command):
        return self._test_heads(command % (self._each_count(),))
    def _test_heads(self, command):
        test = self._object('head_torture_test')
        self._script(command)
        self._wait(test.is_running)
        if self.printer.is_shutdown():
            raise End('stopped', "The printer stopped during this test",
                      "the printer stopped")
        f = test.last or {}
        if f.get('state') == 'passed':
            return 'passed', "%d changes, %.1f s each, %.2f mm off" % (
                f['done'], f['average'] or 0., f['position_error'] or 0.)
        if f.get('state') == 'check':
            return 'check', "%d changes, with %d extra tries and %d late commands" % (
                f['done'], f['retries'], f['late_commands'])
        if f.get('state') == 'stopped':
            if self.stopping:
                return 'stopped', "You stopped it after %d changes" % (f['done'],)
            raise End('stopped', first_line(f['problem']),
                      f['problem'] or "the head change test was stopped")
        return 'failed', first_line(f.get('problem') or "It gave no result")
    def _test_shake(self, command):
        self._script(command)
        status = self._status('vibration_test')
        found = [r.get('verdict') for r in status.get('results') or []]
        if status.get('state') != 'done' or not found:
            return 'failed', first_line(status.get('problem') or "It gave no result")
        if 'better' in found:
            return 'check', "There are better settings. You can use them"
        return 'passed', "Your settings are good"
    def _test_noise(self, command):
        before = (self._status('phase_correction').get('last_job') or {}).get('time')
        self._script("G28")
        self._check_free()
        self._script(command)
        result = self._status('phase_correction').get('last_job') or {}
        text = first_line(result.get('text') or "")
        if result.get('stopped') and self.stopping:
            return 'stopped', "You stopped it"
        if result.get('time') is None or result['time'] == before:
            return 'failed', "It gave no result"
        if not result.get('ok'):
            return 'failed', text or "It gave no result"
        return 'passed', text or "The motors are quieter"
    # The last run stays after a restart
    def _save(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump({'run': self.run, 'why': self.why,
                           'finished': self.finished, 'last': self.last}, f)
            os.replace(self.save_file + '.new', self.save_file)
        except Exception:
            logging.exception("test_run: can't save the result")
    # The offer of the first test. No file: the package was there before, so no offer
    def _read_first(self):
        try:
            with open(self.first_file) as f:
                return str(json.load(f)['state'])
        except FileNotFoundError:
            return ''
        except Exception:
            logging.exception("test_run: can't read the first test")
            return ''
    def _watch_first(self):
        # After the first print nobody needs the offer, and there can be a part on the bed
        def look(eventtime):
            if self.first != 'waiting':
                return self.reactor.NEVER
            if self._status('print_stats').get('state') == 'printing':
                self._answer_first('skipped')
                return self.reactor.NEVER
            return eventtime + 5.
        self.reactor.register_timer(look, self.reactor.monotonic() + 5.)
    def _answer_first(self, state):
        if not self.first and state == 'skipped':
            return
        self.first = state
        try:
            with open(self.first_file + '.new', 'w') as f:
                json.dump({'state': state}, f)
            os.replace(self.first_file + '.new', self.first_file)
        except Exception:
            logging.exception("test_run: can't save the first test")
    def _read_saved(self):
        try:
            with open(self.save_file) as f:
                saved = json.load(f)
            ids = [t[0] for t in TESTS + FIRST_TESTS]
            run = [{'id': str(e['id']), 'state': str(e['state']),
                    'text': str(e['text'])} for e in saved['run']
                   if e['id'] in ids]
            why, finished = str(saved['why']), saved['finished']
            for e in run:
                if e['state'] == 'running':
                    e.update(state='stopped',
                             text="The printer stopped during this test")
                    why = "the printer stopped"
                elif e['state'] not in ENDED:
                    e['state'] = 'left'
            if finished is None and run:
                finished = int(os.path.getmtime(self.save_file))
                why = "the printer stopped"
            self.run, self.why, self.finished = run, why, finished
            # A file of version 1 has no list of last results
            last = saved.get('last') or {}
            self.last = {i: {'time': int(last[i]['time']),
                             'state': str(last[i]['state']),
                             'text': str(last[i]['text'])}
                         for i in ids if i in last}
            rows = (last.get('selector') or {}).get('rows')
            if rows and 'selector' in self.last:
                self.last['selector']['rows'] = [
                    {k: str(r[k]) for k in ('name', 'state', 'value')}
                    for r in rows]
            for e in run:
                if (e['state'] in ENDED and e['state'] != 'left' and finished
                    and (e['id'] not in self.last or "during this test" in e['text'])):
                    self.last[e['id']] = {'time': int(finished),
                                          'state': e['state'], 'text': e['text']}
        except FileNotFoundError:
            pass
        except Exception:
            logging.exception("test_run: can't read the last result")
    def get_status(self, eventtime):
        tests, first = self._tests(), self._first_tests()
        tests += [t for t in first if t not in tests]
        left = None
        if self.running:
            left = 0.
            states = {e['id']: e['state'] for e in self.run}
            for t in tests:
                need = self._seconds(t)
                if t[0] == self.at:
                    own = (self._status('head_torture_test').get('seconds_left')
                           if t[0] in ('heads', 'each') else None)
                    if t[4] == 'self_test':
                        need = max(need, need * (1. - self._status('self_test')
                                                 .get('part', 0.))
                                   + eventtime - self.since)
                    left += max(5., need - (eventtime - self.since)
                                if own is None else own + HOMING_TIME / 2.)
                elif states.get(t[0]) == 'waiting' and not self.stopping:
                    left += need
            left = int(left)
        return {'running': self.running, 'stopping': self.stopping,
                'stops_any': True, 'check': self.check, 'homing': self.homing,
                'seconds_left': left, 'finished': self.finished, 'why': self.why,
                'tests': [{'id': t[0], 'title': t[1], 'help': t[2],
                           'seconds': self._seconds(t), 'moves': t[5]}
                          for t in tests],
                'first': {'waiting': self.first == 'waiting' and len(first) > 1,
                          'state': self.first, 'tests': [t[0] for t in first],
                          'seconds': sum([self._seconds(t) for t in first])},
                'run': self.run, 'last': self.last}

def load_config(config):
    return TestRun(config)

# No test and no print starts in the middle of a load or unload, no load, print or other
# test in the middle of a test, and no load or unload in the middle of a print. For the
# Sovol M1D. Version 5
#
# The screen sends a load or unload as five or six separate commands. Between two of them
# Klipper is free for a moment. A command that waits in line then runs there: a test
# could start in the middle of an unload.
#
# This refuses the commands below while filament_steps or Sovol's feeder has a job. It
# looks twice: when a command comes in, so that it doesn't wait and start as a surprise
# later, and again when it runs, for one that came in before the load. PAUSE, CANCEL_PRINT
# and the commands of the load itself are never refused.
#
# The tests of the head changes and of the speed limit, and a run of several tests, run
# beside the other commands, so that Stop gets its turn. A load, a homing or a head change
# that was sent then ran between two steps of the test. While one of them runs, these are
# refused too. The tests' own commands don't come in from outside, so they always pass.
# Every command to stop a test, and turning off the heat, is never refused.
#
# A load or unload that is sent while a print runs, from the screen, Mainsail or anything
# else, is refused too: it would run between two lines of the print. In a pause it works.
# What the print file and Sovol's own macros do is left alone, so an empty spool still
# pauses and unloads as before.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if the
# configuration has a [one_job] section (see one_job.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging

STARTS = {
    'SDCARD_PRINT_FILE': "The print", 'FLOW_TEST': "The flow test",
    'K_TEST': "The K test", 'TEST_RUN': "The test run",
    'VIBRATION_TEST': "The vibration test", 'TEST_RESONANCES': "The vibration test",
    'SHAPER_CALIBRATE': "The vibration test",
    'HEAD_CHANGE_TEST': "The head change test",
    'HEAD_TORTURE_TEST': "The head change test",
    'HEAD_LIMIT_TEST': "The head change limit test",
    'SPEED_LIMIT_TEST': "The speed limit test",
    'HEAD_HEIGHT_CHECK': "The head height check",
    'STEADY_ZERO_TEST': "The zero height test",
    'NOZZLE_FAN_TEST': "The nozzle fan test",
    'SELECTOR_TEST': "The feeder selector test",
    'COLD_PULL': "The cold pull",
    'PURGE_PLACE_TEST': "The purge place test",
    'BED_CHECK_TEST': "The bed check test", 'BED_CHECK_LEARN': "Storing the empty bed",
    'BED_CHECK_TRAIN': "The first training of the bed check",
    'BED_SHAPE': "The bed scan", 'BED_MESH_CALIBRATE': "The bed scan",
    'QUAD_GANTRY_LEVEL': "The levelling",
    'Z_OFFSET_CALIBRATION': "The height measurement",
    '_AXIS_CALIBRATION': "The calibration", '_EDDY_CALIBRATION': "The calibration",
    'PID_CALIBRATE': "The heater calibration",
    'PHASE_CORRECTION_CALIBRATE': "The motor noise calibration",
    'PHASE_CORRECTION_CALIBRATE_LUT': "The motor noise calibration",
    'PHASE_CORRECTION_SHAKETUNE': "The motor noise calibration",
    'PHASE_CORRECTION_VERIFY': "The motor noise test",
    'PHASE_CORRECTION_VIBRATION_TEST': "The motor noise test",
    'PHASE_CORRECTION_DIRECT_TEST': "The motor noise test"}
# Only looked at when they come in: macros also use RESUME themselves, and Push out more
# checks this by itself when it runs
ON_ARRIVAL = {'RESUME': "The print", 'PUSH_OUT_MORE': "Push out more"}
# What the screen sends for a load or unload. Only refused while a test runs
LOAD = {name: "The load or unload" for name in (
    'FILAMENT_BATCH', '_MEMORY_NOZZLE', '_AUX_PREHEAT', '_HEATING_NOZZLE',
    '_FLEXIBL_LOAD_FILAMENT', '_FLEXIBL_UNLOAD_FILAMENT', '_EXTRUDERF_LOAD',
    '_EXTRUDERF_UNLOAD', '_CLEAR_EXTRUDER_COOLING', '_CLEAR_EXTRUDER_FILAMENT_COOLING',
    '_CLEAR_EXTRUDER_FILAMENT_MORE_COOLING')}
LOAD_BEGINS = ('FILAMENT_BATCH', '_MEMORY_NOZZLE')
# Also refused while a test runs
MOVES = {'G28': "The homing", '_T_INNER': "The head change",
         'PLACE_NOZZLE': "The head change"}
MOVES.update({'T%d' % n: "The head change" for n in range(7)})
IN_A_TEST = dict(STARTS, **ON_ARRIVAL)
IN_A_TEST.update(LOAD)
IN_A_TEST.update(MOVES)
# Turns the feeder and its selector, without a head. It looks by itself for a print
IN_A_TEST['FILAMENT_BACK'] = "The filament"
# While a print runs. The head change only as a later step of a load that was refused
IN_A_PRINT = dict(LOAD, PUSH_OUT_MORE=ON_ARRIVAL['PUSH_OUT_MORE'],
                  AUX_FEED_LOAD_FILAMENT="The load", _QUIT_PROCESS="The load or unload",
                  AUX_FEED_UNLOAD_CHECK="The unload",
                  AUX_FEED_UNLOAD_FILAMENT="The unload",
                  AUX_FEED_UNLOAD_SYNC_SEQUENCE="The unload")
# Sovol's macros don't use these by themselves in a print, so they are also refused if
# they waited in line
NOT_FROM_PRINTS = LOAD_BEGINS + (
    '_AUX_PREHEAT', '_HEATING_NOZZLE', '_FLEXIBL_LOAD_FILAMENT',
    '_FLEXIBL_UNLOAD_FILAMENT', '_EXTRUDERF_LOAD')
# No test sends these itself, so they are also refused if they waited in line
NOT_FROM_TESTS = ('SDCARD_PRINT_FILE', 'FILAMENT_BACK', 'COLD_PULL',
                  'BED_CHECK_TRAIN') + LOAD_BEGINS
TESTS = (('head_torture_test', "the head change test"),
         ('head_limit_test', "the head change limit test"),
         ('speed_limit_test', "the speed limit test"), ('test_run', "the test run"))
REST_OF_LOAD = 5.        # seconds in which the later steps of a refused load are refused
START_WAIT = 1.          # seconds, so that this lies around the other add-ons

class OneJob:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.steps = self.feeder = None
        self.watched = []
        self.tests = []
        self.load_refused = None    # (time, test) of the last refused step of a load
        self.print_refused = None   # when that was because of a print
        self.print_stats = self.sdcard = None
        self.from_file = False      # a line of the print file runs
        self.last_refused = None
        self.printer.register_event_handler('klippy:ready', self._handle_ready)
    def _handle_ready(self):
        self.reactor.register_callback(self._install,
                                       self.reactor.monotonic() + START_WAIT)
    def _install(self, eventtime):
        try:
            find, handlers = self.printer.lookup_object, self.gcode.ready_gcode_handlers
            self.steps = find('filament_steps', None)
            self.feeder = find('auxiliary_feed', None)
            self.tests = [(test, title) for test, title in [
                (find(name, None), title) for name, title in TESTS] if test is not None]
            self.print_stats = find('print_stats', None)
            self.sdcard = find('virtual_sdcard', None)
            if not self._can_look():
                logging.warning("one_job: nothing here to look at, is off")
                return
            base_script = self.gcode.run_script
            def run_script(script):
                if self._is_from_file():
                    return self._run_line(base_script, script)
                self._look_at_script(script, True)
                return base_script(script)
            self.gcode.run_script = run_script
            # Once, at start-up, and in place: nothing piles up
            for name in list(STARTS) + list(NOT_FROM_PRINTS):
                if name in handlers:
                    handlers[name] = self._guard(name, handlers[name])
                    self.watched.append(name)
        except Exception:
            # Never keep the printer from working
            logging.exception("one_job: doesn't fit this Klipper, is off")
    def _can_look(self):
        self._is_busy()
        self._running_test()
        self._is_from_file()
        self._is_print_running()
        return (self.steps is not None or self.feeder is not None
                or bool(self.tests))
    def _is_busy(self):
        busy = (self.steps is not None and self.steps.get_status(
            self.reactor.monotonic())['active'])
        if not busy and self.feeder is not None:
            run = self.feeder.runtime
            busy = run.loading or run.unloading
        return busy
    def _running_test(self):
        for test, title in self.tests:
            running = test.is_running if hasattr(test, 'is_running') else test.running
            if running() if callable(running) else running:
                return title
        return None
    def _is_from_file(self):
        # The print only sends a line when nothing else runs. What comes in while such a
        # line runs finds the queue busy, so it is from somewhere else
        return (self.sdcard is not None and self.sdcard.is_cmd_from_sd()
                and not self.gcode.get_mutex().test())
    def _run_line(self, base_script, script):
        self._look_at_script(script, False)
        self.from_file = True
        try:
            return base_script(script)
        finally:
            self.from_file = False
    def _is_print_running(self):
        return (self.print_stats is not None and self.print_stats.get_status(
            self.reactor.monotonic())['state'] == 'printing')
    def _why_in_print(self, name):
        # (why, whether it was said already)
        now = self.reactor.monotonic()
        rest = (self.print_refused is not None
                and now - self.print_refused <= REST_OF_LOAD)
        if (name not in IN_A_PRINT and not (rest and name in MOVES and name != 'G28')
            or not self._is_print_running()):
            return None, False
        if name in IN_A_PRINT:
            self.print_refused = now
        self.last_refused = name
        return ("%s did not start: a print is running. Pause the print first"
                % (IN_A_PRINT.get(name, MOVES.get(name)),)), rest
    def _why_in_test(self, name):
        title, now = self._running_test(), self.reactor.monotonic()
        if title is None:
            # The test can end between two steps of a load that was refused
            if (self.load_refused is None or name not in LOAD or name in LOAD_BEGINS
                or now - self.load_refused[0] > REST_OF_LOAD):
                return None
            title = self.load_refused[1]
        if name in LOAD:
            self.load_refused = (now, title)
        self.last_refused = name
        return ("%s did not %s: %s is running. Try again when it has ended"
                % (IN_A_TEST[name], "go on" if name == 'RESUME' else "start", title))
    def _why(self, name):
        if not self._is_busy():
            return None
        title = STARTS.get(name) or ON_ARRIVAL[name]
        self.last_refused = name
        return ("%s did not %s: filament is being loaded or unloaded. Try again when"
                " that has ended" % (title, "go on" if name == 'RESUME' else "start"))
    def _look_at_script(self, script, is_outside):
        # Before it waits in line. Most scripts end at the first test
        try:
            why, was_said = None, False
            for line in script.split('\n'):
                words = line.split(None, 1)
                name = words[0].upper() if words else ''
                if name == 'PAUSE':
                    # What follows runs in the pause: Sovol's macros for an empty spool
                    is_outside = False
                if is_outside and (name in IN_A_PRINT or name in MOVES):
                    why, was_said = self._why_in_print(name)
                    if why is not None:
                        break
                if name in IN_A_TEST:
                    why = self._why_in_test(name)
                    if why is None and (name in STARTS or name in ON_ARRIVAL):
                        why = self._why(name)
                    if why is not None:
                        break
        except Exception:
            logging.exception("one_job")
            return
        if why is not None:
            if not was_said:
                self.gcode._respond_error(why)
            error = self.gcode.error(why)
            error._already_reported = True
            raise error
    def _guard(self, name, base):
        def run(gcmd):
            try:
                why = self._why_in_test(name) if name in NOT_FROM_TESTS else None
                if why is None and name in NOT_FROM_PRINTS and not self.from_file:
                    why = self._why_in_print(name)[0]
                if why is None and name in STARTS:
                    why = self._why(name)
            except Exception:
                logging.exception("one_job")
                why = None
            if why is not None:
                raise gcmd.error(why)
            return base(gcmd)
        return run
    def get_status(self, eventtime):
        return {'watched': len(self.watched), 'last_refused': self.last_refused}

def load_config(config):
    return OneJob(config)

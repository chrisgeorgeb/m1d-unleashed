# Quick head changes for the Sovol M1D: wait, check and set the lock motor's
# current without the half second that a full stop costs. Version 5
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [quick_change] section (see quick_change.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import importlib, json, logging, os, re, time

CONDITION_TIME = 0.100    # extra time a sensor gets after a stop
END_TIME = 2.0            # shorter lead stays on this long after a change
LIMIT_TIME = 30.0         # and never longer than this without a sign of life
CURRENT_EARLY_TIME = 0.100
CURRENT_TRIES = 3

# Before a head change, the slicer puts two M400 (wait until everything has
# stopped) in the file: after the last line on the prime tower, and after the
# lift. These two don't have to be full stops.
STOP_LEFT_TIME = 0.800    # go on reading the file this long before the first one
STOP_AFTER = b'; CP TOOLCHANGE UNLOAD'
STOP_BEFORE_SIZE = 6000
STOP_AHEAD_SIZE = 6000
# Only these may stand between such an M400 and the T line
STOP_ALLOWED = re.compile(rb'(;.*|G0?[01]( .*)?|G9[01]|M400|M104 .*|M10[67]( .*)?'
                          rb'|M204 .*|M73 .*|SET_VELOCITY_LIMIT .*'
                          rb'|SET_PRESSURE_ADVANCE .*)?\Z')
# Test of the filament selector: every way from one channel to another, once
SELECTOR_ROUND = [1, 6, 1, 5, 1, 4, 1, 3, 1, 2, 6, 2, 5, 2, 4, 2, 3, 6, 3, 5, 3,
                  4, 6, 4, 5, 6, 5, 4, 3, 2, 1]
SELECTOR_TOLERANCE = 0.15 # mm. A slip of the motor is 0.28 mm or more
SOVOL_SELECTOR = (30., 100.)    # Sovol's own speed and acceleration
SELECTOR_STEPS = (35., 40., 50., 60.)     # mm/s, the steps of the test after Sovol's speed
SELECTOR_SAVED = 'selector_speed.saved'   # the last result, beside printer.cfg
class SelectorStop(Exception):
    pass
# The head change itself. Files sent straight from the slicer have the second form.
STOP_TOOL = re.compile(rb'(T[0-6]|_T_INNER T=[0-6]( MAP=[01])?)\s*(;.*)?\Z')

class QuickChange:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.lead = config.getfloat('lead', 0.250, minval=0.250, maxval=1.)
        self.driver_name = config.get('driver', 'tmc2209 flexible_extruder')
        self.th_module = importlib.import_module('toolhead')
        # Kept in the module, as that outlives a RESTART in the middle of a change
        self.normal_lead = getattr(
            self.th_module, '_quick_change_normal_lead',
            getattr(self.th_module, 'BUFFER_TIME_START', None))
        self.th_module._quick_change_normal_lead = self.normal_lead
        if (self.normal_lead is None
            or not hasattr(self.th_module.ToolHead, '_flush_lookahead')):
            raise config.error("quick_change.py doesn't fit this version of"
                               " Klipper. Remove the quick_change.cfg include.")
        self.toolhead = self.mcu = self.current_helper = None
        # Shorter lead tracking
        self.active = False
        self.restore_timer = self.reactor.register_timer(self._restore_handler)
        # The slicer's stops before a change
        self.join_stops = config.getint('join_stops', 1, minval=0, maxval=1)
        self.virtual_sd = self.base_M400 = None
        self.stop_file = None
        self.next_stops = []
        self.joined = 0
        # Filament selector
        self.selector_speed = config.getfloat('selector_speed', 60., minval=30.,
                                              maxval=100.)
        self.selector_accel = config.getfloat('selector_accel', 600.,
                                              minval=100., maxval=1500.)
        # These two are the highest values. A printer that was not tested yet uses
        # Sovol's speed, as not every selector can go faster.
        self.selector_top = (self.selector_speed, self.selector_accel)
        self.selector_file = os.path.join(os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file'])), SELECTOR_SAVED)
        self.selector_result = self._read_selector()
        self.selector_now, self.selector_rows = {}, []
        self.selector_last = None       # the result of the last whole test
        # Pending changes of the lock motor's current
        self.pending = []
        self.is_working = False
        self.current_failed = False
        self.printer.register_event_handler("klippy:connect",
                                            self._handle_connect)
        self.printer.register_event_handler("klippy:disconnect",
                                            self._handle_disconnect)
        gcode = self.gcode = self.printer.lookup_object('gcode')
        gcode.register_command('SELECTOR_TEST', self.cmd_SELECTOR_TEST,
                               desc=self.cmd_SELECTOR_TEST_help)
        gcode.register_command('SELECTOR_SPEED', self.cmd_SELECTOR_SPEED,
                               desc=self.cmd_SELECTOR_SPEED_help)
        for name in ('BEGIN', 'END', 'WAIT', 'CURRENT', 'SELECT'):
            gcode.register_command('QUICK_CHANGE_' + name,
                                   getattr(self, 'cmd_' + name),
                                   desc=getattr(self, 'cmd_%s_help' % (name,)))
    def _handle_connect(self):
        self.toolhead = self.printer.lookup_object('toolhead')
        self.mcu = self.printer.lookup_object('mcu')
        driver = self.printer.lookup_object(self.driver_name)
        cmdhelper = getattr(driver.get_status, '__self__', None)
        self.current_helper = getattr(cmdhelper, 'current_helper', None)
        if self.current_helper is None:
            raise self.printer.config_error(
                "quick_change.py can't use [%s]. Remove the quick_change.cfg"
                " include." % (self.driver_name,))
        self.virtual_sd = self.printer.lookup_object('virtual_sdcard', None)
        if self.join_stops and self.virtual_sd is not None:
            self.base_M400 = self.gcode.register_command('M400', None)
            if self.base_M400 is not None:
                self.gcode.register_command('M400', self.cmd_M400)
    # The slicer's stops before a change
    def _find_stops(self):
        # Returns the places in the file of the M400 lines from here to the next T
        # line, if the line being run is the first M400 of a change on the prime
        # tower. An M400 in a macro never counts: then the line isn't an M400.
        sd = self.virtual_sd
        if not sd.is_cmd_from_sd() or sd.current_file is None:
            return []
        pos = sd.file_position
        name = sd.current_file.name
        if self.stop_file is None or self.stop_file.name != name:
            self._close_stop_file()
            self.stop_file = open(name, 'rb')
        start = max(0, pos - STOP_BEFORE_SIZE)
        self.stop_file.seek(start)
        data = self.stop_file.read(pos - start + STOP_AHEAD_SIZE)
        before, ahead = data[:pos - start], data[pos - start:]
        lines = ahead.split(b'\n')
        if lines[0].strip() != b'M400':
            return []
        # The change must have begun on the tower, with no T line since
        begin = before.rfind(STOP_AFTER)
        if begin < 0 or re.search(rb'\n(T[0-6]|_T_INNER|M400)\s', before[begin:]):
            return []
        stops = []
        for line in lines[:-1]:
            text = line.strip()
            if STOP_TOOL.match(text):
                return stops
            if not STOP_ALLOWED.match(text):
                return []
            if text == b'M400':
                stops.append((name, pos))
            pos += len(line) + 1
        return []
    def _close_stop_file(self):
        if self.stop_file is not None:
            self.stop_file.close()
            self.stop_file = None
    def cmd_M400(self, gcmd):
        try:
            sd = self.virtual_sd
            is_next = (self.next_stops and sd.is_cmd_from_sd()
                       and sd.current_file is not None and self.next_stops[0]
                       == (sd.current_file.name, sd.file_position))
            stops = [] if is_next else self._find_stops()
        except Exception:
            logging.exception("quick_change: can't read the print file")
            is_next, stops = False, []
        if is_next:
            # After the lift. The moves stay in order, so the drive to the docks
            # can't begin before the lift is done.
            self.next_stops.pop(0)
            return
        self.next_stops = stops[1:]
        if not stops:
            self.base_M400(gcmd)
            return
        # Near the end of the last line, so that the old head doesn't cool early
        self.joined += 1
        self._wait_left(STOP_LEFT_TIME)
    # Time between a stop and the next move (Sovol uses 0.5 s, Klipper 0.25 s)
    def _set_limit(self, delay):
        self.reactor.update_timer(self.restore_timer,
                                  self.reactor.monotonic() + delay)
    def _restore(self):
        self.active = False
        self.th_module.BUFFER_TIME_START = self.normal_lead
    def _handle_disconnect(self):
        self._restore()
        self._close_stop_file()
    def _restore_handler(self, eventtime):
        self._restore()
        return self.reactor.NEVER
    cmd_BEGIN_help = "Use a shorter lead after a stop, during a head change"
    def cmd_BEGIN(self, gcmd):
        self.active = True
        self.th_module.BUFFER_TIME_START = min(self.lead, self.normal_lead)
        self._set_limit(LIMIT_TIME)
    cmd_END_help = "Go back to the normal lead shortly after a head change"
    def cmd_END(self, gcmd):
        if self.active:
            self._set_limit(END_TIME)
    # Waiting
    def _time_left(self, eventtime):
        return (self.toolhead.print_time
                - self.mcu.estimated_print_time(eventtime))
    def _lock_status(self):
        nc = self.printer.lookup_object('nozzle_changer')
        return nc.get_status(self.reactor.monotonic())['lock_status']
    def _wait_left(self, left):
        # Plan everything up to a standstill, but don't end the queue. The next
        # move follows on without a gap if it comes in time.
        self.toolhead.get_last_move_time()
        eventtime = self.reactor.monotonic()
        while not self.printer.is_shutdown():
            wait = self._time_left(eventtime) - left
            if wait <= 0.:
                break
            eventtime = self.reactor.pause(eventtime + min(.1, wait + .001))
        return eventtime
    cmd_WAIT_help = "Wait for the end of the moves, or until LEFT seconds before"
    def cmd_WAIT(self, gcmd):
        left = gcmd.get_float('LEFT', 0., minval=0., maxval=2.)
        lock = gcmd.get('LOCK', None)
        if self.active:
            self._set_limit(LIMIT_TIME)
        if not left:
            self.toolhead._flush_lookahead()
        eventtime = self._wait_left(left)
        if lock is None:
            return
        # Go on as soon as the sensor is right. The caller checks it again.
        endtime = eventtime + CONDITION_TIME
        while (eventtime < endtime and self._lock_status() != lock
               and not self.printer.is_shutdown()):
            eventtime = self.reactor.pause(eventtime + .005)
    # Filament selector
    def _select(self, nozzle, speed, accel):
        # Sovol's SELECT_CHANNEL, at another speed. The settings go back at once,
        # as Sovol also uses the speed for moves that start without a ramp.
        aux = self.printer.lookup_object('auxiliary_feed')
        stepper = aux.selector_stepper
        script = "SELECT_CHANNEL NOZZLE=%d" % (nozzle,)
        if stepper is None:
            self.gcode.run_script_from_command(script)
            return
        previous = (aux.selector_velocity, stepper.accel)
        aux.selector_velocity, stepper.accel = speed, accel
        try:
            self.gcode.run_script_from_command(script)
        finally:
            aux.selector_velocity, stepper.accel = previous
    def _selector_steps(self):
        # Sovol's speed, and then up to the highest one that is set
        (low, low_accel), (top, top_accel) = SOVOL_SELECTOR, self.selector_top
        speeds = [low] + [v for v in SELECTOR_STEPS if v < top]
        if top > low:
            speeds.append(top)
        return [(v, low_accel if v <= low else low_accel
                 + (top_accel - low_accel) * (v - low) / (top - low))
                for v in speeds]
    def _read_selector(self):
        # The speed in use, and the one that the last test found
        try:
            with open(self.selector_file) as f:
                saved = json.load(f)
            return {k: float(saved[k]) for k in ('speed', 'accel', 'found',
                                                 'found_accel', 'time')}
        except FileNotFoundError:
            pass
        except Exception:
            logging.exception("quick_change: can't read the selector's speed")
        return None
    def _write_selector(self, result):
        self.selector_result = result
        try:
            # Next to the file first, so that a power cut can't empty it
            with open(self.selector_file + '.new', 'w') as f:
                json.dump(result, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(self.selector_file + '.new', self.selector_file)
        except Exception:
            logging.exception("quick_change: can't save the selector's speed")
    def _selector_limit(self):
        # The fastest speed that this printer may use. A slow selector slows only
        # itself: travel, acceleration and docking stay as the level says
        if self.selector_result is None:
            return SOVOL_SELECTOR
        return (min(self.selector_result['speed'], self.selector_top[0]),
                min(self.selector_result['accel'], self.selector_top[1]))
    def _selector_found(self, speed, accel):
        # A lower speed counts at once, as the selector missed steps above it. A
        # higher one waits for a person: SELECTOR_SPEED USE=1
        used = self._selector_limit()
        if speed < used[0]:
            used = (speed, accel)
        self._write_selector({'speed': used[0], 'accel': used[1],
                              'found': speed, 'found_accel': accel,
                              'time': time.time()})
        return used[0]
    cmd_SELECTOR_SPEED_help = ("Show the speed of the filament selector in"
                               " toolhead changes. USE=1 takes the one that"
                               " SELECTOR_TEST found")
    def cmd_SELECTOR_SPEED(self, gcmd):
        result = self.selector_result
        if gcmd.get_int('USE', 0, minval=0, maxval=1):
            if result is None:
                raise gcmd.error("Run SELECTOR_TEST first")
            self._write_selector(dict(result, speed=result['found'],
                                      accel=result['found_accel']))
        gcmd.respond_info("The filament selector uses up to %.0f mm/s in toolhead"
                          " changes%s" % (self._selector_limit()[0],
                          "" if result is not None else
                          ", because SELECTOR_TEST has not run yet"))
    cmd_SELECT_help = "Move the filament selector during a head change"
    def cmd_SELECT(self, gcmd):
        # The speed of the chosen level, but never more than this printer can do
        speed, accel = self._selector_limit()
        self._select(gcmd.get_int('NOZZLE', minval=1, maxval=6),
                     min(speed, self.selector_speed),
                     min(accel, self.selector_accel))
    def _measure_selector(self, stepper):
        # Slowly to the end switch. The motor's own step count at the switch only
        # changes if the motor has missed steps since the last time.
        motor = stepper.get_steppers()[0]
        stepper.do_move(10., 30., 100.)
        self.toolhead.wait_moves()
        start_pos, start = stepper.commanded_pos, motor.get_mcu_position()
        self.gcode.run_script_from_command(
            "MANUAL_STEPPER STEPPER=tool_changer_stepper MOVE=0 SPEED=5"
            " STOP_ON_ENDSTOP=1")
        steps = motor.get_mcu_position()
        # Homing changed the position. Go on from the old one.
        stepper.do_set_position(start_pos
                                + (steps - start) * motor.get_step_dist())
        stepper.do_move(10., 30., 100.)
        self.toolhead.wait_moves()
        return steps * motor.get_step_dist()
    # For the touchscreen: what the test does now
    def _show_selector(self, **now):
        # A new object each time: Klipper only reports a value that changed
        self.selector_now = dict(self.selector_now, **now)
    def _selector_status(self):
        now = self.selector_now
        return {'selector_speed': self._selector_limit()[0],
                'selector_found': (self.selector_result or {}).get('found'),
                'selector_last': self.selector_last,
                'selector_test': dict(now, steps=[dict(r) for r in
                                                  self.selector_rows])
                if now else None}
    def _home_selector(self, stepper):
        # Returns the place of the end switch, to compare with later
        self._show_selector(phase='homing')
        self.gcode.run_script_from_command("HOME_CHANNEL_SELECTOR")
        self.toolhead.wait_moves()
        return self._measure_selector(stepper)
    def _selector_round(self, gcmd, stepper, nozzles, first, speed, accel):
        # All ways between two channels once. Returns how far the position is off,
        # or None if the end switch isn't where it should be
        self._show_selector(phase='moving', speed=speed, accel=accel)
        for channel in SELECTOR_ROUND:
            self._select(nozzles[channel], speed, accel)
            stepper.sync_print_time()
            self.toolhead.wait_moves()
        self._show_selector(phase='checking')
        try:
            diff = self._measure_selector(stepper) - first
        except self.printer.command_error:
            if self.printer.is_shutdown():
                raise
            gcmd.respond_info("Selector test: %d moves at %.0f mm/s and %.0f"
                              " mm/s^2, the end switch wasn't where it should be"
                              % (len(SELECTOR_ROUND), speed, accel))
            return None
        gcmd.respond_info("Selector test: %d moves at %.0f mm/s and %.0f mm/s^2,"
                          " position off by %.3f mm"
                          % (len(SELECTOR_ROUND), speed, accel, diff))
        return abs(diff)
    cmd_SELECTOR_TEST_help = ("Find the fastest speed of the filament selector"
                              " without missed steps, and use it")
    def cmd_SELECTOR_TEST(self, gcmd):
        # Goes up in steps, and stops at the first one with missed steps. ROUNDS
        # more rounds check the last good one. With SPEED it checks only that
        # speed, and saves nothing.
        rounds = gcmd.get_int('ROUNDS', 2, minval=1, maxval=20)
        speed = gcmd.get_float('SPEED', None, minval=30., maxval=100.)
        accel = gcmd.get_float('ACCEL', self.selector_top[1], minval=100.,
                               maxval=1500.)
        steps = self._selector_steps() if speed is None else [(speed, accel)]
        aux = self.printer.lookup_object('auxiliary_feed')
        stats = self.printer.lookup_object('print_stats')
        state = stats.get_status(self.reactor.monotonic())['state']
        if (state in ('printing', 'paused') or aux.runtime.loading
            or aux.runtime.unloading or aux.runtime.prefeeding):
            raise gcmd.error("SELECTOR_TEST can't run during a print or a load")
        stepper = aux.selector_stepper
        run = self.gcode.run_script_from_command
        was_sync = aux.runtime.sync_mode
        nozzles = {c: n for n, c in aux.nozzle_to_channel.items()}
        self.selector_rows = rows = [{'speed': v, 'state': 'left', 'off': None}
                                     for v, a in steps]
        good, done, every = -1, 0, len(steps) + rounds
        suite = self.printer.lookup_object('test_run', None)
        self._show_selector(phase='homing', speed=None, accel=None, final=False,
                            share=0.)
        self.toolhead.wait_moves()
        run("AUX_FEED_SYNC_MODE MODE=ASYNC")
        try:
            first = self._home_selector(stepper)
            noise = abs(self._measure_selector(stepper) - first)
            gcmd.respond_info("Selector test: the end switch repeats within"
                              " %.3f mm" % (noise,))
            def is_good(i):
                # A miss moves everything after it, so home again then
                nonlocal first, done
                if getattr(suite, 'stopping', False):
                    raise SelectorStop()
                diff = self._selector_round(gcmd, stepper, nozzles, first,
                                            *steps[i])
                ok = diff is not None and diff <= SELECTOR_TOLERANCE
                if diff is not None:
                    diff = max(diff, rows[i]['off'] or 0.)
                rows[i].update(state='passed' if ok else 'limit', off=diff)
                done = min(done + 1, every - 1)
                self._show_selector(share=done / float(every))
                if not ok:
                    first = self._home_selector(stepper)
                return ok
            while good + 1 < len(steps) and is_good(good + 1):
                good += 1
            # The last good one must be good each time, else the one before it
            done = len(steps)
            self._show_selector(final=True, share=done / float(every))
            while good >= 0 and not all(is_good(good) for i in range(rounds)):
                good -= 1
        except SelectorStop:
            gcmd.respond_info("Selector test stopped. The speed did not change")
            return
        finally:
            # Home again in any case, which also returns to the attached head
            if not self.printer.is_shutdown():
                run("HOME_CHANNEL_SELECTOR")
                self.toolhead.wait_moves()
                if was_sync:
                    run("AUX_FEED_SYNC_MODE MODE=SYNC")
            self.selector_now = {}
        used = None
        if speed is None:
            used = self._selector_found(*steps[max(good, 0)])
            # state: failed = missed steps at Sovol's speed. A limit above it is no
            # failure. value: the best speed, 0 = none. top: the highest one tried
            self.selector_last = {
                'time': time.time(), 'state': 'passed' if good >= 0 else 'failed',
                'value': steps[good][0] if good >= 0 else 0., 'top': steps[-1][0],
                'steps': [dict(r) for r in rows]}
        if good < 0:
            gcmd.respond_info("Selector test FAILED: the motor missed steps at"
                              " %.0f mm/s. Check that the filament selector moves"
                              " freely" % (steps[0][0],))
        elif speed is not None:
            gcmd.respond_info("Selector test PASSED, no missed steps at %.0f mm/s"
                              % (speed,))
        else:
            found = steps[good][0]
            gcmd.respond_info("Selector test PASSED, good up to %.0f mm/s%s" % (
                found, "" if found <= used else
                ". Toolhead changes still use %.0f mm/s. SELECTOR_SPEED USE=1 takes"
                " the new speed" % (used,)))
    # Lock motor current
    cmd_CURRENT_help = "Set the lock motor's current when the last move ends"
    def cmd_CURRENT(self, gcmd):
        run_current = gcmd.get_float('CURRENT', above=0., maxval=2.)
        hold_current = gcmd.get_float('HOLDCURRENT', above=0., maxval=2.)
        sync = gcmd.get_int('SYNC', 0) or self.current_failed
        change = (run_current, hold_current)
        if self.pending:
            is_same = self.pending[-1][1] == change
        else:
            now = self.current_helper.get_current()
            is_same = (abs(now[0] - run_current) < .06
                       and abs(now[2] - hold_current) < .01
                       and not self.current_failed)
        if not is_same:
            self.toolhead.register_lookahead_callback(
                lambda print_time: self._add_change(print_time, change))
            # A change in the lookahead queue isn't in "pending" yet
            self.toolhead.get_last_move_time()
        if not sync:
            return
        eventtime = self.reactor.monotonic()
        while self.pending and not self.printer.is_shutdown():
            eventtime = self.reactor.pause(eventtime + .010)
        if self.current_failed:
            raise gcmd.error("Unable to set the lock motor's current")
    def _add_change(self, print_time, change):
        self.pending.append((print_time, change))
        if not self.is_working:
            self.is_working = True
            self.reactor.register_callback(self._work)
    def _work(self, eventtime):
        # Runs beside the G-code, so waiting here doesn't hold up any move
        try:
            while self.pending and not self.printer.is_shutdown():
                print_time, change = self.pending[0]
                est_print_time = self.mcu.estimated_print_time(eventtime)
                wait = print_time - CURRENT_EARLY_TIME - est_print_time
                if wait > 0.:
                    eventtime = self.reactor.pause(eventtime + wait)
                    continue
                self._write_current(print_time, change)
                self.pending.pop(0)
                eventtime = self.reactor.monotonic()
        except Exception:
            logging.exception("quick_change: error in current change")
            self.current_failed = True
            self.pending = []
        self.is_working = False
    def _write_current(self, print_time, change):
        for i in range(CURRENT_TRIES):
            try:
                self.current_helper.set_current(change[0], change[1],
                                                print_time)
                self.current_failed = False
                return
            except self.printer.command_error as e:
                logging.info("quick_change: current %s, try %d: %s",
                             change, i + 1, e)
        # The macros now set it with a stop, which reports an error if it fails
        self.current_failed = True
        self.gcode.respond_info("Quick change: the lock motor's current couldn't"
                                " be set. The next change does it with a stop.")
    def get_status(self, eventtime):
        return dict(self._selector_status(), active=self.active,
                    lead=self.th_module.BUFFER_TIME_START,
                    normal_lead=self.normal_lead,
                    current_failed=self.current_failed,
                    joined_stops=self.joined)

def load_config(config):
    return QuickChange(config)

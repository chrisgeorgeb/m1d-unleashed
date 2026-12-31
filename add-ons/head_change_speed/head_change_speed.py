# Choose how fast the Sovol M1D changes heads: fast, middle, steady, stock
# or tuned.
# Version 7. A calibration that fetches toolheads always uses Sovol's own
# macros and speeds, whatever has been chosen. The chosen speed comes back when the
# calibration ends, also after an error. Nothing about it is saved, so a restart in the
# middle comes back with the chosen speed too. Also new, and off until it is chosen:
# HEAD_CHANGE_SPEED SEAT=SOVOL seats a head with Sovol's slower push at fast and tuned.
# Version 6. The status also has the seconds without T0 ("seconds_real").
# Version 5. New level "steady", about 10 s: the same joined moves and checks
# as fast, but every move is slower. It never waits. The status has the time of a
# change at each level, and a formula for the time at other speeds.
# Version 4. The speeds of the level "tuned" can also be set by hand, inside
# limits: HEAD_CHANGE_SPEED LEVEL=TUNED TRAVEL=500 ACCEL=10000 DOCK=40
# Version 3: new level "tuned": the speeds that HEAD_LIMIT_TEST found for this printer.
# Version 2: the middle level is now "gentle": the same joined moves as fast, with a
# softer docking and slower drives.
#
# This file is an addition. It changes none of Sovol's files, and it is only loaded
# if the configuration has a [head_change_speed] section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import configparser, json, logging, math, os, re

LEVELS = ['fast', 'middle', 'steady', 'stock']
# "middle" stays the name in commands and in the status, and people see "gentle"
NAMES = {'fast': 'fast', 'middle': 'gentle', 'steady': 'extra gentle',
         'stock': 'stock', 'tuned': 'tuned'}
ABOUT = {
    'fast': "our quickest, checks while it moves",
    'middle': "softer docking and slower drives, no extra stops",
    'steady': "the same moves as fast, but all of them slow",
    'stock': "Sovol's own macros and speeds",
    'tuned': "the speeds that the limit test found for this printer",
}
ABOUT_HAND = "the speeds that you set"
# Sovol's macros that faster_swap.cfg and quick_change.cfg replace. For "stock",
# their text is read from Sovol's own file.
STOCK_MACROS = ['_TOOL_CHANGE', '_NOZZLE_CHANGE_ACTION', '_NOZZLE_CHANGE_FINALIZE',
                '_SET_NOZZLE_CHANGE_EXTRUDER_CURRENT', '_GRAB_NOZZLE',
                '_PLACE_NOZZLE']
# Settings of [gcode_macro _FASTER_SWAP]. "fast" uses what that file says.
# "middle" drives, docks and seats a head at Sovol's speeds, and starts and brakes at
# half the acceleration. Everything else is as in "fast".
MIDDLE_SPEEDS = {'travel_speed': 18000, 'swap_accel': 5000, 'dock_speed': 1200,
                 'seat_speed': 60}
STOCK_SPEEDS = {'wipe_speed': 1800}
STEADY_SPEEDS = {'travel_speed': 7500, 'swap_accel': 3000, 'dock_speed': 600,
                 'seat_speed': 60}
# The moves to and from the docks have fixed speeds in quick_change.cfg. "steady" uses
# copies of those macros with other speeds: for each macro, how many moves there have to
# be with each speed. With any other number, "steady" isn't offered.
STEADY_MOVES = {'18000': '3300', '6000': '1800', '3000': '1200'}
STEADY_MACROS = {
    '_PLACE_NOZZLE': {'18000': 2, '6000': 1, '3000': 0},
    '_FASTER_SWAP_LEAVE': {'18000': 2, '6000': 0, '3000': 1},
    '_GRAB_NOZZLE': {'18000': 2, '6000': 1, '3000': 0},
    '_QUICK_CHANGE_LEAVE': {'18000': 1, '6000': 0, '3000': 1},
    '_FASTER_SWAP_EXIT': {'18000': 1, '6000': 0, '3000': 1},
}
DOCK_MOVE = re.compile(r'^([ \t]*G1 Y.*[ \t]F)(18000|6000|3000)([ \t]*)$', re.M)
# Seconds for a change between hot heads in a print. Measured on one printer, except
# "steady", which is simulated. head_change_stats.py measures them on this one.
SECONDS = {'fast': 4.2, 'middle': 5.6, 'steady': 10., 'stock': 15.8}
# The same, only for the changes that put one of T1 to T6 back and fetch another one. T0
# is fixed: a change to T0 takes about 1 s. "fast" and "stock" are measured, "middle" is
# calculated from its measured average with T0, "steady" is simulated.
SECONDS_REAL = {'fast': 4.6, 'middle': 6.3, 'steady': 10.5, 'stock': 15.8}
# Seconds times the unit of the setting, so that a change at other speeds takes
#   base + travel / travel_speed + accel / swap_accel + dock / dock_speed
# From 72 simulated combinations, scaled to the two measured levels
ESTIMATE = {'travel': 12950., 'accel': 1270., 'dock': 760.}
# "tuned" may only hold these, inside the limits that the macros have themselves. Over
# 200 the push that seats the head isn't joined to the next move any more.
TUNED_LIMITS = {'travel_speed': (6000, 30000), 'swap_accel': (3000, 11000),
                'dock_speed': (600, 3000), 'seat_speed': (60, 200)}
# Speeds that can be set by hand: the parameter, its unit, and how many of the unit of
# the setting are in one. The limits are those of the macros. The seating speed
# can't be set, because no sensor checks how a head is seated.
BY_HAND = {'travel_speed': ('TRAVEL', 'mm/s', 60), 'swap_accel': ('ACCEL', 'mm/s2', 1),
           'dock_speed': ('DOCK', 'mm/s', 60)}
HAND_LIMITS = {name: list(TUNED_LIMITS[name]) for name in BY_HAND}
# "fast" and "tuned" can seat a head as slowly as Sovol does. Seconds more for a change
# that fetches one of T1 to T6, simulated, and the average with changes to T0
SOVOL_SEAT = 60
SEAT_SECONDS = {'level_seconds_real': 1.0, 'level_seconds': .9}
# Commands that measure toolheads after fetching them, Sovol's and ours. One can call
# another one. The flow and K tests aren't here: they are prints
CALIBRATIONS = [
    'TOOL_LOCATE', '_TOOL_LOCATE', '_TOOL_LOCATE_XYZ', 'TOOL_X_Y_CHECK_HANDLE',
    'TOOL_Z_OFFSET_CHECK_RETRY', 'INPUT_SHAPER', '_INPUT_SHAPER', 'AUTO_CALC_X_ROT',
    '_AUTO_CALC_X_ROT', 'VIBRATION_TEST', 'HEAD_HEIGHT_CHECK']
SOVOL_SELECTOR = (30., 100.)      # mm/s and mm/s^2
CURRENT_TIME = 5.                 # longest wait for the lock motor's current

class StockSection:
    # What gcode_macro.load_template() needs of a config section
    def __init__(self, name, script, level='stock'):
        self.name, self.script, self.level = name, script, level
    def get_name(self):
        return "%s (%s)" % (self.name, self.level)
    def get(self, option, default=None):
        return self.script

def check_tuned(speeds):
    # The same speeds as whole numbers, or an exception
    if not isinstance(speeds, dict) or set(speeds) != set(TUNED_LIMITS):
        raise ValueError("it needs " + ", ".join(sorted(TUNED_LIMITS)))
    res = {}
    for name, (low, high) in TUNED_LIMITS.items():
        value = speeds[name]
        if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not low <= value <= high):
            raise ValueError("%s has to be from %d to %d" % (name, low, high))
        res[name] = int(value)
    return res

class HeadChangeSpeed:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.quick = self.printer.load_object(config, 'quick_change')
        self.gcode_macro = self.printer.load_object(config, 'gcode_macro')
        self.default = config.getchoice('default', {l: l for l in LEVELS}, 'fast')
        folder = os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file']))
        self.stock_file = os.path.join(
            folder, config.get('stock_file', 'nozzle_changer.cfg'))
        self.save_file = os.path.join(
            folder, config.get('save_file', 'head_change_speed.saved'))
        self.tuned_file = os.path.join(folder, 'head_change_tuned.saved')
        # The speeds that were set by hand. In a file of their own, because version 3
        # must still be able to read the other one
        self.hand_file = os.path.join(folder, 'head_change_by_hand.saved')
        self.seat_file = os.path.join(folder, 'head_change_seat.saved')
        self.slow_seat = False      # Sovol's push at "fast" and "tuned" too
        self.chosen = None          # the level to go back to after a calibration
        self.tuned = None           # speeds of the level "tuned"
        self.is_by_hand = False     # set by hand, and not found by the test
        self.fast_speeds = None
        self.trial = None           # speeds that HEAD_LIMIT_TEST is trying
        self.level = 'fast'
        self.is_saved = True
        self.stock_error = None
        self.macros, self.fast_templates, self.stock_templates = {}, {}, {}
        # Here and not at klippy:ready: it takes a while, and by then the boards
        # are waiting for commands
        try:
            self.stock_templates = self._read_stock()
        except Exception as e:
            logging.exception("head_change_speed: can't read Sovol's macros")
            self.stock_error = str(e)
        self.steady_templates, self.steady_error = {}, None
        try:
            self.steady_templates = self._make_steady(config)
        except Exception as e:
            logging.exception("head_change_speed: can't make the steady level")
            self.steady_error = str(e)
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
        self.gcode.register_command('HEAD_CHANGE_SPEED',
                                    self.cmd_HEAD_CHANGE_SPEED,
                                    desc=self.cmd_HEAD_CHANGE_SPEED_help)
    def _handle_ready(self):
        # Everything as the files say is "fast"
        quick = self.quick
        self.speeds = self.printer.lookup_object('gcode_macro _FASTER_SWAP')
        self.state = self.printer.lookup_object('gcode_macro _QUICK_CHANGE')
        self.fast_speeds = dict(self.speeds.variables)
        self.fast_returning = self.state.variables['check_returning']
        self.fast_quick = (quick.lead, quick.selector_speed, quick.selector_accel)
        self.find_stops = quick._find_stops
        for name in STOCK_MACROS:
            macro = self.printer.lookup_object('gcode_macro ' + name)
            self.macros[name] = macro
            self.fast_templates[name] = macro.template
        for name in self.steady_templates:
            if name not in self.macros:
                macro = self.printer.lookup_object('gcode_macro ' + name)
                self.macros[name] = macro
                self.fast_templates[name] = macro.template
        self.tuned = self._read_tuned(self.tuned_file)
        self.is_by_hand = (self.tuned is not None and
                           self.tuned == self._read_tuned(self.hand_file))
        self.slow_seat = self._read_seat()
        self._watch_calibrations()
        level = self._read_saved()
        if level == 'tuned' and self.tuned is None:
            level = 'middle'
            self._say_later("Head change speed: the tuned speeds can't be read, so"
                            " this uses gentle. Set them again, or run HEAD_LIMIT_TEST")
            self.is_saved = False
        elif level == 'steady' and self.steady_error is not None:
            level = 'middle'
            self._say_later("Head change speed: extra gentle isn't available, so this uses"
                            " gentle (%s)" % (self.steady_error,))
            self.is_saved = False
        elif level == 'stock' and self.stock_error is not None:
            level = 'middle'
            self._say_later("Head change speed: Sovol's own macros can't be read,"
                            " so this uses gentle instead of stock (%s)"
                            % (self.stock_error,))
            self.is_saved = False
        elif level != 'fast':
            self._say_later("Head change speed is still set to %s (%s)"
                            % (NAMES[level], self._about(level)))
        self._apply(level)
    # Calibrations
    def _watch_calibrations(self):
        # Once, at start-up, and in place: nothing piles up
        handlers = self.gcode.ready_gcode_handlers
        for name in CALIBRATIONS:
            if name in handlers:
                handlers[name] = self._calibration(name, handlers[name])
    def _calibration(self, name, base):
        def run(gcmd):
            if self.chosen is not None:
                # Part of a calibration that is already running
                return base(gcmd)
            if self.trial is not None:
                raise gcmd.error("The head change limit test is running. Calibrate"
                                 " when it has ended")
            self.chosen = self.level
            try:
                self._begin_calibration(name, self.level)
                return base(gcmd)
            finally:
                self._end_calibration()
        return run
    def _begin_calibration(self, name, chosen):
        level = 'stock' if self.stock_error is None else 'middle'
        if level != chosen:
            self._wait_current()
            self._apply(level)
        logging.info("head_change_speed: %s at %s, chosen is %s", name,
                     NAMES[level], NAMES[chosen])
        if self.stock_error is not None and chosen != 'middle':
            self.gcode.respond_info(
                "Head change speed: Sovol's own macros can't be read, so this"
                " calibration uses gentle (%s)" % (self.stock_error,))
    def _end_calibration(self):
        chosen, self.chosen = self.chosen, None
        if self.printer.is_shutdown():
            # Only a restart helps now, and that reads the saved choice
            self.level = chosen
            return
        # Never hide the error that ended the calibration
        try:
            self._wait_current()
        except Exception:
            logging.exception("head_change_speed: calibration end")
        try:
            self._apply(chosen)
            logging.info("head_change_speed: %s again", NAMES[chosen])
        except Exception:
            logging.exception("head_change_speed: calibration end")
    def _about(self, level):
        by_hand = level == 'tuned' and self.is_by_hand
        return ABOUT_HAND if by_hand else ABOUT[level]
    def _say_later(self, msg):
        # The console isn't listening yet while Klipper gets ready
        self.reactor.register_callback(
            lambda eventtime: self.gcode.respond_info(msg),
            self.reactor.monotonic() + 2.)
    def _read_stock(self):
        # Read the way Klipper reads it
        with open(self.stock_file, 'r', encoding='utf-8') as f:
            data = '\n'.join([l.split('#', 1)[0].rstrip()
                              for l in f.read().splitlines()])
        parser = configparser.RawConfigParser(
            strict=False, inline_comment_prefixes=(';', '#'))
        parser.read_string(data, self.stock_file)
        templates = {}
        for name in STOCK_MACROS:
            section = 'gcode_macro ' + name
            if not parser.has_option(section, 'gcode'):
                raise Exception("%s has no macro %s" % (
                    os.path.basename(self.stock_file), name))
            templates[name] = self.gcode_macro.load_template(
                StockSection(section, parser.get(section, 'gcode')), 'gcode')
        return templates
    def _make_steady(self, config):
        templates = {}
        for name, wanted in STEADY_MACROS.items():
            section = 'gcode_macro ' + name
            script = config.getsection(section).get('gcode')
            found = [m.group(2) for m in DOCK_MOVE.finditer(script)]
            if {speed: found.count(speed) for speed in wanted} != wanted:
                raise Exception("%s has other moves than expected" % (name,))
            script = DOCK_MOVE.sub(
                lambda m: m.group(1) + STEADY_MOVES[m.group(2)] + m.group(3), script)
            templates[name] = self.gcode_macro.load_template(
                StockSection(section, script, 'steady'), 'gcode')
        return templates
    # The choice outlives a restart, in a small file of its own
    def _read_saved(self):
        try:
            with open(self.save_file, 'r') as f:
                level = f.read(100).strip().lower()
        except FileNotFoundError:
            return self.default
        except Exception:
            logging.exception("head_change_speed: can't read the saved choice")
            level = ''
        if level in LEVELS or level == 'tuned':
            return level
        self._say_later("Head change speed: the saved choice can't be read, so"
                        " this uses %s" % (self.default,))
        return self.default
    def _write_saved(self, level):
        return self._write_file(self.save_file, level + '\n')
    def _write_file(self, name, text):
        # Written next to the file first, so that a power cut can't empty it
        try:
            with open(name + '.new', 'w') as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(name + '.new', name)
        except Exception:
            logging.exception("head_change_speed: can't save %s", name)
            return False
        return True
    def _read_tuned(self, name):
        try:
            with open(name, 'r') as f:
                return check_tuned(json.load(f))
        except FileNotFoundError:
            return None
        except Exception:
            logging.exception("head_change_speed: can't read %s", name)
            return None
    def _read_seat(self):
        try:
            with open(self.seat_file, 'r') as f:
                return f.read(100).strip().lower() == 'sovol'
        except FileNotFoundError:
            return False
        except Exception:
            logging.exception("head_change_speed: can't read %s", self.seat_file)
            return False
    def _set_seat(self, gcmd, seat):
        seat = seat.strip().lower()
        if seat not in ('sovol', 'fast'):
            raise gcmd.error("SEAT has to be SOVOL or FAST")
        if self.trial is not None:
            raise gcmd.error("The head change limit test is running. Choose the seat"
                             " push when it has ended")
        if not self._write_file(self.seat_file, seat + '\n'):
            raise gcmd.error("The seat push couldn't be saved. Nothing has changed")
        self.slow_seat = seat == 'sovol'
        self._wait_current()
        self._apply(self.level)
        gcmd.respond_info(
            "Seat push at fast and tuned is now %s" % (
                "Sovol's: about %.1f s more for each head that is fetched"
                % (SEAT_SECONDS['level_seconds_real'],) if self.slow_seat
                else "the fast one"))
    # For head_limit_test.py
    def get_fast(self):
        return {name: float(self.fast_speeds[name]) for name in TUNED_LIMITS}
    def get_gentle(self):
        return dict(MIDDLE_SPEEDS)
    def start_trial(self, speeds):
        # These speeds until end_trial(), whatever the level. Nothing is saved
        self.trial = check_tuned(speeds)
        self._wait_current()
        self._apply(self.level)
    def slow_trial(self):
        # Also in the middle of a change: every macro reads its speeds when it starts
        self.trial = dict(MIDDLE_SPEEDS)
        speeds = dict(self.speeds.variables)
        speeds.update(MIDDLE_SPEEDS)
        self.speeds.variables = speeds
    def end_trial(self):
        if self.trial is not None:
            self.trial = None
            self._wait_current()
            self._apply(self.level)
    def save_tuned(self, speeds, by_hand=False):
        # False if it can't be saved. The level stays as it is
        speeds = check_tuned(speeds)
        text = json.dumps(speeds) + '\n'
        # The speeds are by hand only while both files hold the same, so a power cut
        # between the two can't give the wrong answer
        if not self._write_file(self.hand_file, text if by_hand else '{}\n'):
            return False
        if not self._write_file(self.tuned_file, text):
            return False
        self.tuned, self.is_by_hand = speeds, by_hand
        if self.level == 'tuned' and self.trial is None:
            self._wait_current()
            self._apply('tuned')
        return True
    def _get_by_hand(self, gcmd, level):
        # The speeds in the command, or None if it has none
        given = {name: gcmd.get(param, None)
                 for name, (param, unit, scale) in BY_HAND.items()}
        if all(value is None for value in given.values()):
            return None
        if level != 'tuned':
            raise gcmd.error("TRAVEL, ACCEL and DOCK need LEVEL=TUNED")
        # What isn't given stays as it is
        speeds = dict(self.tuned or self.get_fast())
        for name, value in given.items():
            if value is None:
                continue
            param, unit, scale = BY_HAND[name]
            low, high = HAND_LIMITS[name]
            try:
                number = float(value)
            except ValueError:
                number = math.nan
            if not low <= number * scale <= high:
                raise gcmd.error("%s has to be from %d to %d %s"
                                 % (param, low // scale, high // scale, unit))
            speeds[name] = int(round(number * scale))
        low, high = TUNED_LIMITS['seat_speed']
        speeds['seat_speed'] = max(low, min(high, self.get_fast()['seat_speed']))
        return speeds
    def _is_printing(self, eventtime):
        stats = self.printer.lookup_object('print_stats', None)
        return (stats is not None and
                stats.get_status(eventtime)['state'] in ('printing', 'paused'))
    def _levels(self):
        return ([l for l in LEVELS if l != 'steady' or self.steady_error is None]
                + (['tuned'] if self.tuned is not None else []))
    def _seconds(self, known, name):
        # The time of a change at each level, and what the estimate starts from
        measured = getattr(self.printer.lookup_object('head_change_stats', None),
                           name, None) or {}
        seconds = {l: measured.get(l, s) for l, s in known.items()}
        def moving(speeds):
            return (ESTIMATE['travel'] / speeds['travel_speed']
                    + ESTIMATE['accel'] / speeds['swap_accel']
                    + ESTIMATE['dock'] / speeds['dock_speed'])
        if self.slow_seat:
            # head_change_stats.py only measures "fast" with the fast push
            seconds['fast'] = round(seconds['fast'] + SEAT_SECONDS[name], 1)
        base = round(seconds['fast'] - moving(self.fast_speeds), 3)
        seconds['tuned'] = (None if self.tuned is None else
                            round(base + moving(self.tuned), 1))
        return seconds, base, sorted(measured)
    def _wait_current(self):
        # The last change may still be about to lower the lock motor's current
        eventtime = self.reactor.monotonic()
        endtime = eventtime + CURRENT_TIME
        while (self.quick.pending and eventtime < endtime
               and not self.printer.is_shutdown()):
            eventtime = self.reactor.pause(eventtime + .010)
        return eventtime
    def _apply(self, level):
        # This never lands inside a head change: a change is one G-code line, and
        # Klipper runs this command before or after that line.
        quick = self.quick
        is_stock = level == 'stock' and self.trial is None
        templates = dict(self.fast_templates)
        if is_stock:
            templates.update(self.stock_templates)
        elif level == 'steady' and self.trial is None:
            templates.update(self.steady_templates)
        for name, macro in self.macros.items():
            macro.template = templates[name]
        speeds = dict(self.speeds.variables)
        speeds.update(self.fast_speeds)
        if self.trial is not None:
            speeds.update(self.trial)
        elif level == 'middle':
            speeds.update(MIDDLE_SPEEDS)
        elif level == 'steady':
            speeds.update(STEADY_SPEEDS)
        elif level == 'tuned':
            speeds.update(self.tuned)
        elif is_stock:
            speeds.update(STOCK_SPEEDS)
        if self.slow_seat and self.trial is None and level in ('fast', 'tuned'):
            speeds['seat_speed'] = min(speeds['seat_speed'], SOVOL_SEAT)
        self.speeds.variables = speeds
        state = dict(self.state.variables)
        state['check_returning'] = 0 if is_stock else self.fast_returning
        self.state.variables = state
        if is_stock:
            quick.lead = quick.normal_lead
            quick.selector_speed, quick.selector_accel = SOVOL_SELECTOR
            # The slicer's stops before a change are full stops again
            quick._find_stops = lambda: []
            quick._restore()
        else:
            quick.lead, quick.selector_speed, quick.selector_accel = self.fast_quick
            quick._find_stops = self.find_stops
        quick.next_stops = []
        self.level = level
    cmd_HEAD_CHANGE_SPEED_help = ("Show or choose the head change speed:"
                                  " LEVEL=FAST, MIDDLE (gentle), STEADY, STOCK or"
                                  " TUNED. TUNED can have TRAVEL (mm/s), ACCEL"
                                  " (mm/s2) and DOCK (mm/s). SEAT=SOVOL or FAST")
    def cmd_HEAD_CHANGE_SPEED(self, gcmd):
        level, seat = gcmd.get('LEVEL', None), gcmd.get('SEAT', None)
        if seat is not None:
            if level is not None:
                raise gcmd.error("Choose SEAT and LEVEL one after the other")
            self._get_by_hand(gcmd, level)
            self._set_seat(gcmd, seat)
            return
        if level is None:
            self._get_by_hand(gcmd, level)
            level = self.chosen or self.level
            msg = "Head change speed: %s (%s)" % (NAMES[level], self._about(level))
            if self.chosen is not None:
                msg += "\nThe calibration that runs now uses " + NAMES[self.level]
            if self.slow_seat:
                msg += "\nSeat push at fast and tuned: Sovol's"
            if self.tuned is not None:
                msg += "\nTuned speeds: " + ", ".join(
                    "%s=%g" % (param, self.tuned[name] / scale)
                    for name, (param, unit, scale) in BY_HAND.items())
            gcmd.respond_info(msg)
            return
        level = level.strip().lower()
        if level == 'gentle':
            level = 'middle'
        if self.trial is not None:
            raise gcmd.error("The head change limit test is running. Choose a speed"
                             " when it has ended")
        by_hand = self._get_by_hand(gcmd, level)
        if by_hand is None and level == 'tuned' and self.tuned is None:
            raise gcmd.error("There are no tuned speeds yet. Set them with TRAVEL,"
                             " ACCEL and DOCK, or let HEAD_LIMIT_TEST find them")
        if level != 'tuned' and level not in LEVELS:
            raise gcmd.error("HEAD_CHANGE_SPEED needs LEVEL=FAST, LEVEL=MIDDLE,"
                             " LEVEL=STEADY or LEVEL=STOCK")
        if level == 'steady' and self.steady_error is not None:
            raise gcmd.error("Extra gentle head changes aren't available: %s"
                             % (self.steady_error,))
        if level == 'stock' and self.stock_error is not None:
            raise gcmd.error("Stock head changes aren't available: %s"
                             % (self.stock_error,))
        if by_hand is not None:
            if self._is_printing(self.reactor.monotonic()):
                raise gcmd.error("The head change speeds can't be set during a print."
                                 " Set them when it has ended")
            try:
                is_kept = self.save_tuned(by_hand, by_hand=True)
            except ValueError as e:
                raise gcmd.error("These speeds can't be used: %s" % (e,))
            if not is_kept:
                raise gcmd.error("The speeds couldn't be saved. Nothing has changed")
        if self.chosen is not None:
            # For after the calibration that runs now
            eventtime, self.chosen = self.reactor.monotonic(), level
        else:
            eventtime = self._wait_current()
            self._apply(level)
        self.is_saved = self._write_saved(level)
        msg = "Head change speed is now %s (%s)" % (NAMES[level], self._about(level))
        if self._is_printing(eventtime):
            msg += ", from the next head change on"
        if not self.is_saved:
            msg += ". It couldn't be saved, so a restart goes back to the old choice"
        gcmd.respond_info(msg)
    def get_status(self, eventtime):
        seconds, estimate, measured = {}, None, []
        real, measured_real = {}, []
        if self.fast_speeds is not None:
            seconds, base, measured = self._seconds(SECONDS, 'level_seconds')
            real, base_real, measured_real = self._seconds(SECONDS_REAL,
                                                           'level_seconds_real')
            estimate = dict(ESTIMATE, base=base, base_real=base_real)
        # "level" is the choice. "in_use" differs from it only while "calibrating"
        return {'level': self.chosen or self.level, 'levels': self._levels(),
                'in_use': self.level, 'calibrating': self.chosen is not None,
                'seat': 'sovol' if self.slow_seat else 'fast',
                'seat_seconds': SEAT_SECONDS['level_seconds_real'],
                'saved': self.is_saved, 'tuned': self.tuned,
                'tuned_from': (None if self.tuned is None else
                               'hand' if self.is_by_hand else 'test'),
                'fast': (None if self.fast_speeds is None else
                         {name: self.fast_speeds[name] for name in TUNED_LIMITS}),
                'limits': HAND_LIMITS,
                'seconds': seconds, 'estimate': estimate, 'measured': measured,
                'seconds_real': real, 'measured_real': measured_real,
                'on_trial': self.trial is not None,
                'stock_available': self.stock_error is None}

def load_config(config):
    return HeadChangeSpeed(config)

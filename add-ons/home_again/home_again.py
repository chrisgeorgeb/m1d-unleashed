# Homes once more after "Communication timeout during homing", and names the board
# Version 1
#
# While an axis homes, each board that takes part must report every 0.15 s. If a
# report is missing for 0.5 s, the boards stop the motors by themselves. That is a
# good safeguard, but one short delay then ends a whole print start.
#
# 1. Each homing keeps the times of the last reports from each board. After a
#    timeout, klippy.log shows them, and says if a board, the printer's computer or
#    the way back to the board was late. A delay that was nearly too long is
#    written too.
# 2. If this exact error comes before the first layer of a print, the same axis
#    homes once more. A second timeout in the same print, any other error, and
#    the Z axis work as before.
#
# The limit of 0.5 s stays (0.25 s for Y, where one board does it all). Klipper
# itself uses 0.025 s if two boards take part.
import collections, logging
import mcu as mcu_module
from . import homing

ERROR = "Communication timeout during homing"
KEEP = 12           # reports to keep for each board
LATE = .1           # a report that needs longer than this gets a line in the log
TICK = .05
PAUSE = .5          # wait before homing again

# Klipper can load its objects again without loading the modules again (RESTART),
# so the originals are kept in the modules, and the newest object is used.
current = [None]

def install():
    for owner, name, make in ((mcu_module.TriggerDispatch, 'start', _start),
                              (mcu_module.TriggerDispatch, 'stop', _stop),
                              (mcu_module.MCU_trsync, '_handle_trsync_state',
                               _report),
                              (homing.Homing, 'home_rails', _home_rails)):
        key = '_home_again_' + name.strip('_')
        if key not in owner.__dict__:
            setattr(owner, key, getattr(owner, name))
        setattr(owner, name, make(getattr(owner, key)))

def _safely(func, *args):
    try:
        return func(*args)
    except Exception:
        logging.exception("home_again: note failed")

def _start(base):
    def start(self, print_time):
        if current[0] is not None:
            _safely(current[0].note_start, self)
        return base(self, print_time)
    return start

def _stop(base):
    def stop(self):
        result = base(self)
        if current[0] is not None:
            _safely(current[0].note_stop, self, result)
        return result
    return stop

def _report(base):
    # Runs in the thread that reads from the board, so it only stores two numbers
    def _handle_trsync_state(self, params):
        reports = getattr(self, 'home_again_reports', None)
        if reports is not None:
            reports.append((params.get('clock'), params.get('#receive_time'),
                            params.get('can_trigger'),
                            params.get('trigger_reason')))
        return base(self, params)
    return _handle_trsync_state

def _home_rails(base):
    def home_rails(self, rails, forcepos, movepos):
        try:
            return base(self, rails, forcepos, movepos)
        except self.printer.command_error as e:
            guard = current[0]
            if guard is None or not guard.may_retry(e, forcepos):
                raise
        guard.before_retry()
        return base(self, rails, forcepos, movepos)
    return home_rails

class HomeAgain:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.enabled = config.getint('retry', 1, minval=0, maxval=1)
        self.used_in = None     # start time of the print that used its retry
        self.retries = 0
        self.last = ''          # what the last timeout showed
        self.worst = 0.         # largest delay of the main program in this homing
        self.due = None
        self.running = 0
        self.timer = self.reactor.register_timer(self._tick)
        current[0] = self
        install()
        self.printer.register_event_handler("klippy:disconnect", self._leave)
    def _leave(self):
        if current[0] is self:
            current[0] = None
    # How late the main program is while an axis homes
    def _tick(self, eventtime):
        now = self.reactor.monotonic()
        if self.due is not None:
            self.worst = max(self.worst, now - self.due)
        if not self.running:
            self.due = None
            return self.reactor.NEVER
        self.due = now + TICK
        return self.due
    def note_start(self, dispatch):
        for trsync in dispatch._trsyncs:
            trsync.home_again_reports = collections.deque(maxlen=KEEP)
        if not self.running:
            self.worst, self.due = 0., None
            self.reactor.update_timer(self.timer, self.reactor.NOW)
        self.running += 1
    def note_stop(self, dispatch, result):
        self.running = max(0, self.running - 1)
        now = self.reactor.monotonic()
        worst = self.worst
        if self.due is not None:
            worst = max(worst, now - self.due)
        boards = []
        for trsync in dispatch._trsyncs:
            reports = list(getattr(trsync, 'home_again_reports', None) or ())
            trsync.home_again_reports = None
            boards.append(self._judge(trsync.get_mcu(), reports))
        if result < mcu_module.MCU_trsync.REASON_COMMS_TIMEOUT:
            late = max([b['delay'] for b in boards] + [worst])
            if late > LATE:
                logging.info("home_again: homing was good, but slow: %s",
                             self._text(boards, worst))
            return
        self.last = self._cause(boards, worst)
        logging.warning("home_again: timeout. %s. %s", self.last,
                        self._text(boards, worst))
    def _judge(self, board, reports):
        # Time between two reports, and from the board's report to its arrival here
        sent, delays, expired = [], [], False
        for clock, received, can_trigger, reason in reports:
            if clock is None or not received:
                continue
            if not can_trigger:
                # The answer to a stop has no clock of a regular report
                expired = (expired or reason
                           == mcu_module.MCU_trsync.REASON_COMMS_TIMEOUT)
                continue
            at = board.clock_to_print_time(board.clock32_to_clock64(clock))
            sent.append(at)
            delays.append(board.estimated_print_time(received) - at)
        now = board.estimated_print_time(self.reactor.monotonic())
        return {'name': board.get_name(), 'expired': expired, 'delays': delays,
                'delay': max(delays) if delays else 0.,
                'gaps': [b - a for a, b in zip(sent, sent[1:])],
                'silent': now - sent[-1] if sent else None}
    def _cause(self, boards, worst):
        slow = [b['name'] for b in boards if b['delay'] > LATE]
        if boards and len(slow) == len(boards):
            return "The printer's computer read the reports of all boards too late"
        if slow:
            return "Reports arrived late from %s" % (', '.join(slow),)
        quiet = [b['name'] for b in boards if b['silent'] is None]
        ages = [b['silent'] for b in boards if b['silent'] is not None]
        if ages:
            quiet += [b['name'] for b in boards
                      if b['silent'] is not None and b['silent'] > min(ages) + .2]
        if quiet:
            return "No reports came from %s" % (', '.join(quiet),)
        if worst > LATE:
            return ("The boards reported in time, but the printer's computer was"
                    " busy for %.2f s" % (worst,))
        stopped = [b['name'] for b in boards if b['expired']]
        return ("All boards reported in time, so the way back to %s was late"
                % (', '.join(stopped) or 'a board',))
    def _text(self, boards, worst):
        ms = lambda v: ' '.join('%.0f' % (x * 1000.,) for x in v) or '-'
        parts = ["%s: %s%s, gaps ms %s, delays ms %s"
                 % (b['name'], 'timed out, ' if b['expired'] else '',
                    'no report' if b['silent'] is None
                    else 'last report %.0f ms ago' % (b['silent'] * 1000.,),
                    ms(b['gaps']), ms(b['delays'])) for b in boards]
        return "Main program late by up to %.0f ms. %s" % (worst * 1000.,
                                                           '. '.join(parts))
    # Homing once more
    def _print_start(self):
        # The start time of this print if its first layer has not begun, or None
        now = self.reactor.monotonic()
        stats = self.printer.lookup_object('print_stats', None)
        if stats is None or stats.get_status(now)['state'] != 'printing':
            return None
        ahead = self.printer.lookup_object('print_ahead', None)
        layer = (ahead.get_status(now).get('layer') if ahead is not None
                 else (stats.get_status(now).get('info') or {}
                       ).get('current_layer'))
        if layer:
            return None
        return getattr(stats, 'print_start_time', None)
    def may_retry(self, error, forcepos):
        if (not self.enabled or not str(error).endswith(ERROR)
            or self.printer.is_shutdown() or forcepos[2] is not None):
            return False
        started = self._print_start()
        if started is None or started == self.used_in:
            return False
        self.used_in = started
        return True
    def before_retry(self):
        self.retries += 1
        self.gcode.respond_info("Homing stopped because a board answered too late."
                                " %s. Homing once more" % (self.last or
                                                           "Cause not known",))
        self.printer.lookup_object('toolhead').dwell(PAUSE)
    def get_status(self, eventtime):
        return {'retries': self.retries, 'last': self.last}

def load_config(config):
    return HomeAgain(config)

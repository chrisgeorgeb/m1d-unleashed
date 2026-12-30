# Watch during a print whether T0 really lays plastic. Sovol M1D
# Version 2
#
# T0 has no feeder wheel. The only trace of its flow is its heater. Every turn of T0
# in a multi-colour print starts with a fast purge on the prime tower. If plastic flows,
# the heater works clearly harder 4 to 8 seconds later. If no plastic flows, it doesn't.
# One turn says little, so the turns are added up (see FeedJudge). A warning ends by
# itself when later turns are normal. This part never pauses, moves or heats anything.
#
# Version 1 compared the whole turn with the wait before it. After the purge T0 lays
# too little plastic for that, and it warned in good prints.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [t0_feed_watch] section (see t0_feed_watch.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging

SAMPLE_TIME = 1.0
HOT = 190.            # colder than this isn't printing
WAIT_TOLERANCE = 1.5  # the wait counts if the temperature is this close to target
WAIT_MOST = 18        # samples of waiting used, the last ones before the turn
WAIT_LEAST = 5
START = 2             # the first samples of a turn still show the power of the wait
RISE_FROM = 4         # samples of a turn in which the purge shows
RISE_TO = 8
RISE_LEAST = 3
PURGE_TIME = 6        # samples in which the purge must have pushed ...
PURGE_LEAST = 5.      # ... this many mm of filament. With less, there's nothing to see
FED_JUMP = 60.        # mm in one sample. More is a reset of the position
# How much one turn differs from the next, as a share of full power (from logs)
SPREAD = 0.05
RISE_LIMITS = (-0.10, 0.16)   # one odd turn must not decide

def mean(values):
    return sum(values) / len(values)

# The decision, apart from the printer so that it can be tested on logs. "score" says
# how much better "no plastic" explains the turns than "plastic" does (a sum of log
# likelihood ratios that can't go below 0). A turn without a rise adds about 0.7, a
# normal turn takes about 0.7 away.
class FeedJudge:
    def __init__(self, normal_rise, warn_score, clear_score):
        self.normal_rise = normal_rise
        self.warn_score = warn_score
        self.clear_score = clear_score
        self.reset()
    def reset(self):
        self.wait = []        # samples of the wait before a turn
        self.turn = None      # samples of the turn that is going on
        self.fed = []         # mm of filament in each of them
        self.rises = []       # of every turn that could be judged
        self.skipped = 0
        self.score = 0.
        self.warning = False
        self.warnings = 0
    def drop_turn(self):
        self.wait = []
        self.turn = None
    # selected: T0 is the active head. fed: mm of filament since the last sample.
    # Returns the result of a turn when one has just ended.
    def sample(self, now, target, temp, power, selected, fed):
        s = (now, target, temp, power)
        if self.turn is not None:
            if selected or fed > 0.:
                if len(self.turn) <= RISE_TO:
                    self.turn.append(s)
                    self.fed.append(fed)
                return None
            return self._end_turn()
        if selected and fed > 0.:
            self.turn = [s]
            self.fed = [fed]
            return None
        if self.wait and self.wait[-1][1] != target:
            self.wait = []
        if target < HOT or abs(temp - target) > WAIT_TOLERANCE:
            self.wait = []
            return None
        self.wait.append(s)
        del self.wait[:-WAIT_MOST]
        return None
    def _end_turn(self):
        wait, turn, fed = self.wait, self.turn, self.fed
        self.drop_turn()
        purged = sum(fed[:PURGE_TIME])
        # The slicer may cool T0 before its turn ends. Use the part before that
        target = wait[-1][1] if wait else 0.
        steady = 0
        while steady < len(turn) and turn[steady][1] == target:
            steady += 1
        rise = turn[RISE_FROM:min(steady, RISE_TO + 1)]
        result = {'judged': False, 'wait': len(wait), 'purged': purged,
                  'used': len(rise)}
        if (len(wait) < WAIT_LEAST or len(rise) < RISE_LEAST
            or purged < PURGE_LEAST):
            self.skipped += 1
            return result
        before = mean([s[3] for s in wait + turn[:START]])
        during = mean([s[3] for s in rise])
        self.rises.append(during - before)
        self._count(during - before)
        result.update(judged=True, before=before, during=during,
                      rise=during - before)
        return result
    def _count(self, rise):
        rise = min(max(rise, RISE_LIMITS[0]), RISE_LIMITS[1])
        self.score += ((self.normal_rise / 2. - rise) * self.normal_rise
                       / SPREAD**2)
        # Not above the limit, so that a warning ends after a few normal turns
        self.score = min(max(self.score, 0.), self.warn_score)
    # 'warn' or 'clear' once when that changes, else None
    def change(self):
        if not self.warning and self.score >= self.warn_score:
            self.warning = True
            self.warnings += 1
            return 'warn'
        if self.warning and self.score <= self.clear_score:
            self.warning = False
            return 'clear'
        return None

# The touchscreen looks for the first words, "T0 may not be laying plastic"
WARNING = ("T0 may not be laying plastic. Look at the T0 colour. Pause the print if"
           " it is missing.")

class T0FeedWatch:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.enabled = config.getint('enabled', 1, minval=0, maxval=1)
        self.judge = FeedJudge(
            config.getfloat('normal_rise', 0.055, above=0., maxval=0.5),
            config.getfloat('warn_score', 9., above=0., maxval=50.),
            config.getfloat('clear_score', 4., minval=0., maxval=50.))
        if self.judge.clear_score >= self.judge.warn_score:
            raise config.error("t0_feed_watch: clear_score must be below"
                               " warn_score")
        self.heater = self.trapq = self.mcu = None
        self.toolhead = self.print_stats = None
        self.last_state = ''
        self.position = None
        self.gcode = self.printer.lookup_object('gcode')
        self.gcode.register_command('FEED_WATCH_STATUS', self.cmd_FEED_WATCH_STATUS,
                                    desc=self.cmd_FEED_WATCH_STATUS_help)
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
    def _handle_ready(self):
        if not self.enabled:
            return
        # Anything unexpected only switches this watch off. It must not stop
        # the printer.
        try:
            extruder = self.printer.lookup_object('extruder')
            self.heater = extruder.get_heater()
            self.trapq = self.printer.lookup_object('motion_report').dtrapqs[
                'extruder']
            self.mcu = self.printer.lookup_object('mcu')
            self.toolhead = self.printer.lookup_object('toolhead')
            self.print_stats = self.printer.lookup_object('print_stats')
        except Exception:
            logging.exception("t0_feed_watch: not started")
            self.enabled = 0
            return
        self.reactor.register_timer(self._sample_event,
                                    self.reactor.monotonic() + SAMPLE_TIME)
    def _sample_event(self, eventtime):
        try:
            self._sample(eventtime)
        except Exception:
            logging.exception("t0_feed_watch: switched off")
            self.enabled = 0
            return self.reactor.NEVER
        return eventtime + SAMPLE_TIME
    # Filament that T0's motor has pushed since the last sample, without
    # counting what a retraction pulled back
    def _get_fed(self, eventtime):
        pos, velocity = self.trapq.get_trapq_position(
            self.mcu.estimated_print_time(eventtime))
        if pos is None:
            return 0.
        if self.position is None:
            self.position = pos[0]
        fed = pos[0] - self.position
        if fed > 0. or fed < -FED_JUMP:
            self.position = pos[0]
        return fed if 0. < fed < FED_JUMP else 0.
    def _sample(self, eventtime):
        state = self.print_stats.get_status(eventtime)['state']
        last_state, self.last_state = self.last_state, state
        judge = self.judge
        if state != 'printing':
            judge.drop_turn()
            self.position = None
            if (last_state in ('printing', 'paused')
                and state in ('complete', 'cancelled', 'error')):
                self._report_end()
                judge.warning = False
            return
        if last_state not in ('printing', 'paused'):
            judge.reset()
        heater = self.heater
        with heater.lock:
            target, temp, power = (heater.target_temp, heater.last_temp,
                                   heater.last_pwm_value)
        selected = (self.toolhead.get_status(eventtime)['extruder']
                    == 'extruder')
        result = judge.sample(eventtime, target, temp, power, selected,
                              self._get_fed(eventtime))
        if result is None:
            return
        if not result['judged']:
            logging.info("T0 feed watch: turn not judged, waited %d s, purged"
                         " %.1f mm, %d s usable", result['wait'],
                         result['purged'], result['used'])
            return
        logging.info("T0 feed watch: turn %d, waited %d s at %.3f, purged"
                     " %.1f mm at %.3f (%d s), rise %.3f, score %.1f",
                     len(judge.rises), result['wait'], result['before'],
                     result['purged'], result['during'], result['used'],
                     result['rise'], judge.score)
        change = judge.change()
        if change == 'warn':
            # "##" opens a window on the touchscreen
            self.gcode.respond_raw("## " + WARNING)
        elif change == 'clear':
            self.gcode.respond_info("T0 is normal again. The warning has ended.")
    def _get_summary(self):
        judge = self.judge
        if not judge.rises:
            return "no turns of T0 judged yet, %d not usable" % (judge.skipped,)
        last = judge.rises[-10:]
        msg = ("%d turns judged, %d not usable, average rise %.1f%%, last %d"
               " turns %.1f%% (normal is about 5%%, without plastic 0%%)"
               % (len(judge.rises), judge.skipped, mean(judge.rises) * 100.,
                  len(last), mean(last) * 100.))
        if judge.warning:
            return msg + ", WARNING ON"
        return msg + (", warned earlier" if judge.warnings else "")
    # For the touchscreen and Moonraker. "warning" is empty when all is well
    def get_status(self, eventtime):
        judge = self.judge
        return {'enabled': bool(self.enabled), 'turns': len(judge.rises),
                'skipped': judge.skipped, 'score': round(judge.score, 1),
                'warning': (WARNING if judge.warning and self.enabled
                            else '')}
    def _report_end(self):
        if self.judge.rises:
            self.gcode.respond_info("T0 feed watch: " + self._get_summary())
    cmd_FEED_WATCH_STATUS_help = "Show what the T0 feed watch has seen in this print"
    def cmd_FEED_WATCH_STATUS(self, gcmd):
        if not self.enabled:
            gcmd.respond_info("T0 feed watch: switched off")
            return
        gcmd.respond_info("T0 feed watch: " + self._get_summary())

def load_config(config):
    return T0FeedWatch(config)

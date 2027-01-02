# Nozzle fans that follow the need, for the Sovol M1D. Version 2
#
#   NOZZLE_FANS                shows the choice and each head's fan
#   NOZZLE_FANS MODE=need      each fan runs as fast as its head needs
#   NOZZLE_FANS MODE=sovol     one fixed speed above 45 C, as Sovol does
#   NOZZLE_FAN_TEST            measures how slow each fan can run. No heat, no moves
#
# The need comes from how much hotter the nozzle is than the air, and from how warm
# the filament may get before it softens. The configured fan_speed is what a head
# with PLA at 230 C gets. Sovol's code still switches the fans, on above 45 C, and
# still watches them. This file only changes the speed that it uses.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [nozzle_fans] section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import configparser, json, logging, os

CHECK_TIME = 1.
AIR = 35.                       # warm air around the heads
REF_TEMP, REF_SOFT = 230., 60.  # what the configured speed is taken to be right for
HOT = 150.                      # below this no filament is fed
STEP, STEP_TIME = .05, 10.      # slows down by one step at a time
FULL_SPEED_TIME = 10.           # after a start, at the configured speed
SLOW_CHECKS = 3
TEST_COOL, TEST_WARM = 40., 60. # the test waits for the first, refuses the second
TEST_WAIT = 1200.
STEADY, STEADY_TIME = .03, 24.   # the fans need up to about 10 s for full speed
# Where a filament starts to soften, C. The first match counts. Others count as PLA
SOFT = [('PLA', 60.), ('PCTG', 80.), ('PETG', 80.), ('PET', 75.), ('ABS', 100.),
        ('ASA', 100.), ('PC', 100.), ('HIPS', 95.), ('PA', 70.)]
HEADS = [('extruder', 'heater_fan extruder_fan')] + [
    ('Nozzle_%d' % (i,), 'heater_fan Nozzle_fan_%d' % (i,)) for i in range(1, 7)]
CHOICES = [['sovol', "One speed, as Sovol"], ['need', "As much as needed"]]
TEST_SPEEDS = [1., .7, .6, .5, .45, .4, .35, .3, .25]

def soft_point(filament):
    name = filament.strip().strip('"').upper()
    for start, temp in SOFT:
        if name.startswith(start):
            return temp
    return REF_SOFT

class Head:
    def __init__(self, number, heater, fan):
        self.number, self.heater, self.fan = number, heater, fan
        self.normal = fan.fan_speed
        self.filament = 'PLA'
        self.floor = None           # measured by NOZZLE_FAN_TEST
        self.rpm = {}               # speed: RPM, measured
        self.speed = self.normal
        self.running_since = None
        self.next_step = 0.
        self.slow = 0
        self.blocked = False        # too slow once: stays at the normal speed
        self.unsure = False         # failed the last test: the same, until a restart

class NozzleFans:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        folder = os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file']))
        self.save_file = os.path.join(folder, 'nozzle_fans.saved')
        self.head_file = config.get('head_file', '/usr/local/etc/user_config.ini')
        self.min_speed = config.getfloat('min_speed', .5, minval=.3, maxval=1.)
        self.lowest = config.getfloat('min_speed_tested', .35, minval=.3, maxval=1.)
        self.printing = config.getfloat('printing', .8, minval=.5, maxval=1.)
        self.full_rpm = config.getfloat('full_rpm', 15000., above=0.)
        self.min_rpm = config.getfloat('min_rpm', 3500., minval=0.)
        self.mode, self.is_saved, self.problem = 'sovol', True, None
        self.heads, self.care, self.care_fans = [], None, None
        self.head_time = None
        self.chamber = None         # the heater of the M1D Advanced
        self.test, self.test_text, self.test_part = None, "", 0.
        self.result = {'ok': None, 'text': ""}
        self.gcode.register_command('NOZZLE_FANS', self.cmd_NOZZLE_FANS,
                                    desc="Nozzle fans: MODE=need or MODE=sovol")
        self.gcode.register_command('NOZZLE_FAN_TEST', self.cmd_NOZZLE_FAN_TEST,
                                    desc="Measure how slow the nozzle fans can run")
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
    def _handle_ready(self):
        lookup = self.printer.lookup_object
        heaters = lookup('heaters').heaters
        for i, (heater_name, fan_name) in enumerate(HEADS):
            fan, heater = lookup(fan_name, None), heaters.get(heater_name)
            if heater is not None and hasattr(fan, 'fan_speed') and fan.fan_speed:
                self.heads.append(Head(i, heater, fan))
        self.chamber = heaters.get('chamber_temp')
        self.care = lookup('head_care', None)
        self.changer = lookup('nozzle_changer', None)
        self.toolhead = lookup('toolhead')
        self.print_stats = lookup('print_stats', None)
        self._read_saved()
        self.reactor.register_timer(self._check, self.reactor.monotonic() + CHECK_TIME)
    # What each head needs
    def _read_filaments(self):
        try:
            when = os.stat(self.head_file).st_mtime
            if when == self.head_time:
                return
            parser = configparser.RawConfigParser(strict=False)
            parser.read(self.head_file)
            # The screen leaves a head out of this file while it is on "PLA"
            for h in self.heads:
                h.filament = parser.get('printer_head_%d' % (h.number,),
                                        'filament_type', fallback='PLA')
            self.head_time = when
        except Exception as e:
            if self.head_time != 0.:
                logging.warning("nozzle_fans: %s: %s", self.head_file, e)
            self.head_time = 0.
            for h in self.heads:
                h.filament = 'PLA'
    def _heads_in_use(self):
        used = []
        if self.toolhead.get_extruder().get_name() == 'extruder':
            used.append(0)
        if self.changer is not None:
            used += [self.changer.current_nozzle_id, self.changer.plan_target_id]
        return used
    def _lowest(self, h):
        return min(h.normal, self.min_speed if h.floor is None else h.floor)
    def _air(self, eventtime):
        # A heated chamber makes the air around the heads warmer than usual
        if self.chamber is None:
            return AIR
        return max(AIR, *self.chamber.get_temp(eventtime))
    def _need(self, h, temp, target, in_use, air=AIR):
        # Air flow in proportion to the heat is more than the heat break needs: the
        # cooling falls slower than the fan speed
        hot = max(temp, target)
        need = h.normal * ((hot - air) / (REF_TEMP - AIR)
                           * (REF_SOFT - AIR) / max(1., soft_point(h.filament) - air))
        low = self._lowest(h)
        if in_use and hot > HOT:
            low = max(low, h.normal * self.printing)
        elif self.care is not None and hot <= HOT:
            # Quiet mode (PARKED_FANS), if that is lower still
            need = min(need, h.normal * self.care.factor)
        return min(1., max(low, need))
    def _take_over(self, on):
        # head_care sets the same speeds for PARKED_FANS. One of us at a time
        if self.care is None or not hasattr(self.care, 'fans'):
            self.care = None
        elif on and self.care.fans:
            self.care_fans, self.care.fans = self.care.fans, []
        elif not on and self.care_fans is not None:
            self.care.fans, self.care_fans = self.care_fans, None
    def _set(self, h, speed):
        # Sovol's own code applies this within a second
        h.speed = h.fan.fan_speed = speed
    def _off(self):
        self._take_over(False)
        for h in self.heads:
            self._set(h, h.normal)
            h.running_since, h.slow = None, 0
    def _check(self, eventtime):
        if self.printer.is_shutdown():
            return self.reactor.NEVER
        if self.test is not None:
            return self._test_step(eventtime)
        if self.mode == 'need':
            try:
                self._update(eventtime)
            except Exception:
                logging.exception("nozzle_fans")
                self.mode, self.problem = 'sovol', "stopped by a fault, see the log"
                self._off()
        return eventtime + CHECK_TIME
    def _update(self, eventtime):
        self._take_over(True)
        self._read_filaments()
        used = self._heads_in_use()
        for h in self.heads:
            if not h.fan.last_speed:
                h.running_since, h.slow = None, 0
                self._set(h, h.normal)
                continue
            if h.running_since is None:
                h.running_since = eventtime
            temp, target = h.heater.get_temp(eventtime)
            need = self._need(h, temp, target, h.number in used,
                              self._air(eventtime))
            if (h.blocked or h.unsure
                or eventtime < h.running_since + FULL_SPEED_TIME):
                need = max(need, h.normal)
            if need >= h.speed:
                self._set(h, need)
                h.next_step = eventtime + STEP_TIME
            elif eventtime >= h.next_step:
                # The metal behind the nozzle cools later than the nozzle
                h.next_step = eventtime + STEP_TIME
                if h.speed - need >= STEP or need <= self._lowest(h):
                    self._set(h, max(need, h.speed - STEP))
            self._watch(h, eventtime)
    def _expected(self, h, speed):
        for s in sorted(h.rpm):
            if s >= speed - .001:
                return h.rpm[s] * speed / s
        return self.full_rpm * speed
    def _watch(self, h, eventtime):
        # Sovol's check only sees a fan that stands still
        if h.blocked or h.speed >= h.normal:
            h.slow = 0
            return
        rpm = h.fan.get_status(eventtime)['rpm']
        if rpm is None or rpm >= .5 * self._expected(h, h.speed):
            h.slow = 0
            return
        h.slow += 1
        if h.slow >= SLOW_CHECKS:
            h.blocked = True
            self._set(h, h.normal)
            self.gcode.respond_info(
                "The nozzle fan of T%d turned too slowly (%d RPM). It stays at its"
                " normal speed until a restart" % (h.number, rpm))
    # The measurement
    def _busy(self, eventtime):
        state = (self.print_stats.get_status(eventtime)['state']
                 if self.print_stats is not None else '')
        if state in ('printing', 'paused'):
            return "a print is running"
        for h in self.heads:
            temp, target = h.heater.get_temp(eventtime)
            if target:
                return "T%d is heating" % (h.number,)
            if temp > TEST_WARM:
                return "T%d is at %.0f C, more than %.0f C" % (
                    h.number, temp, TEST_WARM)
        return None
    def _test_step(self, eventtime):
        try:
            why = self._busy(eventtime)
            if why is not None:
                self._test_end(False, "The fan test stopped: %s. The earlier"
                               " result stays" % (why,))
            else:
                return eventtime + next(self.test)
        except StopIteration:
            pass
        except Exception as e:
            logging.exception("nozzle_fans")
            self._test_end(False, "The fan test stopped by a fault: %s. The"
                           " earlier result stays" % (e,))
        return self.reactor.monotonic() + CHECK_TIME
    def _test_end(self, ok, text):
        self.test, self.test_text, self.test_part = None, "", 0.
        self.result = {'ok': ok, 'text': text}
        for h in self.heads:
            h.fan.fan.set_speed(h.fan.last_speed)
        logging.info("nozzle_fans: %s", text)
        self.gcode.respond_info(text)
    def _rpm(self, h):
        return h.fan.get_status(self.reactor.monotonic())['rpm'] or 0.
    def _warmest(self):
        now = self.reactor.monotonic()
        return max([(h.heater.get_temp(now)[0], h.number) for h in self.heads])
    def _settle(self, heads):
        # Reads each 2 s until every fan holds its speed. Returns the last two
        yield 4.
        last = {h.number: self._rpm(h) for h in heads}
        for i in range(int(STEADY_TIME / 2.)):
            first = last
            yield 2.
            last = {h.number: self._rpm(h) for h in heads}
            if all([n and abs(n - first[k]) <= STEADY * n
                    for k, n in last.items()]):
                break
        return first, last
    def _measure(self, heads, speed, found, repeat):
        # Returns the heads that passed
        for h in heads:
            h.fan.fan.set_speed(speed)
        first, last = yield from self._settle(heads)
        good = []
        for h in heads:
            a, b = first[h.number], last[h.number]
            least = max(self.min_rpm, .5 * speed * found[h.number].get(1., b))
            why = ("no speed signal" if not a and not b else
                   "not steady" if abs(b - a) > .1 * max(b, 1.) else
                   "less than %d" % (least,) if b < least else None)
            logging.info("nozzle_fans test: T%d at %d%%%s: %d and %d RPM, %s"
                         " (order %.2f, %.1f C)", h.number, round(speed * 100),
                         ", again" if repeat else "", a, b, why or "good",
                         h.fan.get_status(self.reactor.monotonic())['speed'],
                         h.heater.get_temp(self.reactor.monotonic())[0])
            if why is None:
                found[h.number][speed] = b
                good.append(h)
        return good
    def _run_test(self):
        # Sovol switches these fans at 45 C. Below 40 C that can't happen any more
        end = self.reactor.monotonic() + TEST_WAIT
        while 1:
            temp, number = self._warmest()
            if (temp <= TEST_COOL
                and not any([h.fan.last_speed for h in self.heads])):
                break
            if self.reactor.monotonic() > end:
                self._test_end(False, "No fan test: T%d is still at %.0f C. The"
                               " earlier result stays" % (number, temp))
                return
            self.test_text = "Waiting until T%d is below %.0f C, now %.0f C" % (
                number, TEST_COOL, temp)
            yield 2.
        found = {h.number: {} for h in self.heads}
        going = list(self.heads)
        for i, speed in enumerate(TEST_SPEEDS):
            if not going:
                break
            self.test_part = i / (len(TEST_SPEEDS) + 1.)
            self.test_text = "Fans at %d%%" % (round(speed * 100),)
            good = yield from self._measure(going, speed, found, False)
            again = [h for h in going if h not in good]
            if again:
                self.test_text = "%s at %d%% again" % (
                    ", ".join(["T%d" % (h.number,) for h in again]),
                    round(speed * 100))
                for h in again:
                    h.fan.fan.set_speed(0.)
                yield 3.
                good += yield from self._measure(again, speed, found, True)
                for h in again:
                    if h not in good:
                        # Never slower than the first speed that isn't sure
                        h.fan.fan.set_speed(0.)
            going = [h for h in going if h in good]
        if not any(found.values()):
            self._test_end(False, "The fan test measured nothing. No fan gave a"
                           " good speed signal at 100%, and a second try failed too."
                           " Nothing was changed. The RPM are in klippy.log")
            return
        # The chosen speed is two steps up, and must also start the fan
        floors = {n: max(self.lowest, round(min(r) + .1, 2))
                  for n, r in found.items() if r}
        self.test_part = len(TEST_SPEEDS) / (len(TEST_SPEEDS) + 1.)
        self.test_text = "Starting from still"
        for h in self.heads:
            h.fan.fan.set_speed(0.)
        yield 6.
        for i in range(10):
            if not any([self._rpm(h) for h in self.heads]):
                break
            yield 2.
        for h in self.heads:
            if h.number in floors:
                h.fan.fan.set_speed(min(1., floors[h.number]))
        first, last = yield from self._settle(
            [h for h in self.heads if h.number in floors])
        lines, failed = [], 0
        for h in self.heads:
            r, floor = found[h.number], floors.get(h.number)
            name, why = "T%d" % (h.number,), None
            if floor is None:
                why = "no good speed signal"
            else:
                rpm, old = last[h.number], h.rpm
                h.rpm = r
                if rpm < .8 * self._expected(h, floor):
                    why = "didn't start well at %d%%" % (round(floor * 100),)
                    h.rpm = old
                logging.info("nozzle_fans test: T%d started at %d%%: %d RPM, %s",
                             h.number, round(floor * 100), rpm, why or "good")
            h.unsure = why is not None
            if why is not None:
                failed += 1
                lines.append("%s: %s. It stays at its normal speed until a restart"
                             % (name, why))
                continue
            h.floor = floor
            lines.append("%s: %d RPM at 100%%, lowest speed %d%%" % (
                name, r.get(1., 0.), round(floor * 100)))
        self.is_saved = self._write_saved()
        head = ("The fan test is done" if not failed else
                "The fan test is done, %d of %d fans failed" % (
                    failed, len(self.heads)))
        self._test_end(not failed, head + '\n' + '\n'.join(lines))
    def cmd_NOZZLE_FAN_TEST(self, gcmd):
        if self.test is not None:
            raise gcmd.error("The fan test is already running")
        why = self._busy(self.reactor.monotonic())
        if why is not None:
            raise gcmd.error("No fan test now: %s" % (why,))
        self._off()
        self.test, self.test_text = self._run_test(), "Starting"
        self.result = {'ok': None, 'text': ""}
        temp, number = self._warmest()
        gcmd.respond_info(
            "The nozzle fan test runs for one to two minutes%s" % (
                "" if temp <= TEST_COOL else ". It starts when T%d is below %.0f C"
                % (number, TEST_COOL),))
    # The choice
    def cmd_NOZZLE_FANS(self, gcmd):
        mode = gcmd.get('MODE', None)
        if mode is not None:
            mode = mode.strip().lower()
            if mode not in ('need', 'sovol'):
                raise gcmd.error("NOZZLE_FANS needs MODE=need or MODE=sovol")
            self.mode, self.problem = mode, None
            if mode == 'sovol' and self.test is None:
                self._off()
            self.is_saved = self._write_saved()
        msg = "Nozzle fans: %s" % (dict(CHOICES)[self.mode],)
        now = self.reactor.monotonic()
        for h in self.heads:
            s = h.fan.get_status(now)
            msg += "\nT%d: %s, %d%%, %d RPM" % (
                h.number, h.filament, round(s['speed'] * 100), s['rpm'] or 0)
        if self.problem:
            msg += "\nProblem: " + self.problem
        if not self.is_saved:
            msg += "\nThis couldn't be saved, so a restart undoes it"
        gcmd.respond_info(msg)
    def _read_saved(self):
        try:
            with open(self.save_file, 'r') as f:
                saved = json.load(f)
            if saved.get('mode') in ('need', 'sovol'):
                self.mode = saved['mode']
            for h in self.heads:
                d = saved.get('fans', {}).get(str(h.number))
                # An entry without RPM is a failed test of version 1
                if d and d['rpm'] and d['floor']:
                    h.floor = min(1., max(self.lowest, d['floor']))
                    h.rpm = {float(s): float(r) for s, r in d['rpm']}
        except FileNotFoundError:
            pass
        except Exception:
            logging.exception("nozzle_fans: can't read the saved choice")
    def _write_saved(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump({'mode': self.mode, 'fans': {
                    str(h.number): {'floor': h.floor, 'rpm': sorted(h.rpm.items())}
                    for h in self.heads if h.floor and h.rpm}}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(self.save_file + '.new', self.save_file)
        except Exception:
            logging.exception("nozzle_fans: can't save the choice")
            return False
        return True
    def _live(self, h, eventtime):
        # The speed that the fan has now, and what it really turns
        s = h.fan.get_status(eventtime)
        return {'speed': round(s['speed'], 2), 'rpm': int(s['rpm'] or 0)}
    def get_status(self, eventtime):
        return {'mode': self.mode, 'saved': self.is_saved, 'problem': self.problem,
                'testing': self.test_text,
                'test_part': round(self.test_part, 2), 'result': self.result,
                'fans': {'T%d' % (h.number,): self._live(h, eventtime)
                         for h in self.heads},
                'speeds': {'T%d' % (h.number,): round(h.speed, 2)
                           for h in self.heads},
                'lowest': {'T%d' % (h.number,): self._lowest(h)
                           for h in self.heads},
                'options': [
                    {'id': 'nozzle_fans', 'title': "Nozzle fans",
                     'help': "Slower and quieter when a head needs less cooling",
                     'value': self.mode, 'choices': CHOICES,
                     'command': "NOZZLE_FANS MODE={value}"}]}

def load_config(config):
    return NozzleFans(config)

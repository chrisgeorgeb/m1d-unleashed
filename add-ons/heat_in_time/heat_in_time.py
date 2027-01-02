# Heats each toolhead just in time. Sovol M1D. Version 1
#
# The slicer heats a toolhead about 60 seconds before its turn, but heating takes only
# about 25. So the toolhead waits hot in its dock, and filament drips and ages. This
# keeps the toolhead at a lower temperature, and heats it so that it is ready just
# before it is picked up. print_ahead says when each toolhead is needed.
#
#  * the printing temperature is always the one that the file, or a person, has set
#  * a toolhead that is late is heated first, and the change waits for it
#  * the temperature of a wait depends on the material and on how long the wait is
#  * the heater goes down in the last seconds before the toolhead goes back (COOL)
#  * the time that each toolhead takes to heat is learned in each print
#  * PULL: so much filament is pulled back at each change, when the toolhead has finished
#    all its work and before it drives to its dock. What the file pulls back itself
#    counts, so this only adds the rest, and pushes only that forward again after the
#    pick-up. If the file can't be read for it, nothing is added
#  * if the time to the next turn isn't known, everything stays as the file says
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# there is a [heat_in_time] section, and it needs print_ahead version 6.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, math, os, re, threading

HEATERS = ['extruder'] + ['Nozzle_%d' % i for i in range(1, 7)]
CHECK_TIME = .5
HOT = 170.                # a target from here on is a printing temperature
TOP_WAIT = 165.           # a wait is never warmer than this
NEAR = 5.                 # M109 accepts this much below the target, too
MOST_COOL = 5.            # seconds: after more of them, the last lines print too cold
QUEUE_MOST = 4.           # seconds of moves that can wait between the file and the motors
# How T0, and T1 to T6, heat up: degrees per second when cold, degrees above the room
# at which full power holds them, and the seconds they start and end with. Measured in
# 863 heat-ups up to 220 C: 95 of 100 were at most 1 s later than this (T6: 1.9 s)
T0_HEATS, HEATS = (6., 340., .5), (6.9, 360., 1.)
ROOM = 20.
LEARN_RANGE = (.8, 1.6)
# Temperatures for a short and for a long wait. Only filament that is still stiff
# enough not to drip, and cold in a long wait. Others: 80 C below printing, and 90 C
MATERIALS = {'PLA': (140., 90.), 'PETG': (160., 100.), 'TPU': (150., 90.),
             'ABS': (165., 110.), 'ASA': (165., 110.), 'PC': (165., 120.),
             'PA': (165., 110.), 'PVA': (140., 90.)}
PULL_SPEED = 30.
BACK_AGAIN = 20.          # not colder than this below printing, or the push would grind

def heat_time(head, now, target):
    # Seconds until the toolhead is 3 C below the target
    rate, most, extra = HEATS if head else T0_HEATS
    if target - now <= 3.:
        return 0.
    most = max(most, target - ROOM + 50.)
    return extra + most / rate * math.log((most - (now - ROOM))
                                          / (most - (target - ROOM)))

def material(name):
    # PLA-CF, PLA SILK and PETG-HF behave as the first part of their name
    found = re.match(r'[A-Z]+', (name or '').upper())
    name = found.group(0) if found else ''
    if name.startswith('PA') and name not in MATERIALS:
        name = 'PA'
    return name if name in MATERIALS else None

class Head:
    def __init__(self, number, name):
        self.number, self.name, self.heater = number, name, None
        self.factor = 1.        # how long it really takes to heat, against heat_time
        self.forget()
    def forget(self):
        self.wanted = 0.        # its printing temperature in this print
        self.set_by_me = None   # the target that this file has set
        self.heating = False    # it is on its way for its next turn
        self.cooling = False    # it prints its last seconds, with the heater down
        self.pulled = 0.        # mm of filament to push forward again
        self.began = None       # (time, expected seconds, target) of a heat-up

class HeatInTime:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.early = config.getfloat('ready_early', 5., minval=2., maxval=60.)
        self.early_t0 = config.getfloat('ready_early_t0', 15., minval=2., maxval=60.)
        self.long_wait = config.getfloat('long_wait', 300., minval=60.)
        self.off_at_end = config.getboolean('off_after_last_use', True)
        # These can be changed, and are remembered
        self.enabled = config.getboolean('enabled', True)
        self.cool = config.getfloat('cool_early', 3., minval=0., maxval=MOST_COOL)
        self.pull = config.getfloat('pull_back', 0., minval=0., maxval=8.)
        self.materials = {n: list(v) for n, v in MATERIALS.items()}
        main_file = self.printer.get_start_args()['config_file']
        self.save_file = os.path.join(os.path.dirname(main_file),
                                      'heat_in_time.saved')
        self.write_lock = threading.Lock()
        self.heads = [Head(i, n) for i, n in enumerate(HEATERS)]
        self._read_saved()
        self.ahead = self.sdcard = None
        self.file, self.waits, self.next_change = None, None, None
        self.learned = False
        self.problem = ''
        self.gcode = self.printer.lookup_object('gcode')
        self.gcode.register_command('HEAT_IN_TIME', self.cmd_HEAT_IN_TIME,
                                    desc=self.cmd_HEAT_IN_TIME_help)
        self.printer.register_event_handler('klippy:ready', self._handle_ready)
    def _handle_ready(self):
        find = self.printer.lookup_object
        self.ahead = find('print_ahead', None)
        self.sdcard = find('virtual_sdcard', None)
        self.stats_of = find('print_stats', None)
        self.macro = find('gcode_macro _T_INNER', None)
        self.gcode_move = find('gcode_move')
        self.toolhead = find('toolhead')
        self.mcu = find('mcu')
        heaters = find('heaters').heaters
        for head in self.heads:
            head.heater = heaters.get(head.name)
        handlers = self.gcode.ready_gcode_handlers
        if (not hasattr(self.ahead, 'next_uses') or self.sdcard is None
            or self.stats_of is None or self.macro is None
            or not all(n in handlers for n in ('_T_INNER', 'PAUSE'))
            or None in [h.heater for h in self.heads]):
            self.problem = "it needs print_ahead version 6 and seven toolheads"
            logging.warning("heat_in_time: %s", self.problem)
            return
        # Once, and for good: nothing is put back, so nothing can pile up
        self.base = {}
        for name, func in (('_T_INNER', self._change), ('PAUSE', self._pause)):
            self.base[name], handlers[name] = handlers[name], func
        self.reactor.register_timer(self._check, self.reactor.monotonic() + 3.)
    # State
    def _state(self):
        return self.stats_of.get_status(self.reactor.monotonic())['state']
    def _active(self):
        return int(self.macro.variables.get('physical_tool', 0))
    def _forget(self):
        self.file = self.waits = self.next_change = None
        for head in self.heads:
            head.forget()
    def _set(self, head, target):
        head.heater.set_temp(min(target, head.heater.max_temp))
        head.set_by_me = head.heater.target_temp
    def _check(self, eventtime):
        if self.printer.is_shutdown():
            return self.reactor.NEVER
        try:
            self._step(eventtime)
        except Exception:
            # As if it was not there, and each toolhead at its printing temperature
            logging.exception("heat_in_time: off until the next restart")
            self.problem = "see klippy.log"
            self._give_back()
            self.waits = None
            return self.reactor.NEVER
        return self.reactor.monotonic() + CHECK_TIME
    def _give_back(self):
        try:
            if self._state() != 'printing' or self.waits is None:
                return
            for head in self.heads:
                if (head.wanted and self.waits[head.number] is not None
                    and head.heater.target_temp == head.set_by_me):
                    self._set(head, head.wanted)
                head.cooling = False
        except Exception:
            logging.exception("heat_in_time")
    def _queue(self, eventtime):
        # The file is read some seconds before the motors move
        behind = self.toolhead.print_time - self.mcu.estimated_print_time(eventtime)
        return min(QUEUE_MOST, max(0., behind))
    def _step(self, eventtime):
        state = self._state()
        if state not in ('printing', 'paused'):
            if self.file is not None:
                self._forget()
                if self.learned:
                    self._save()
            return
        path = self.sdcard.file_path()
        if path != self.file:
            self._forget()
            self.file = path
        if state != 'printing' or not self.sdcard.is_active():
            for head in self.heads:
                head.began = None
            return
        waits = (self.ahead.next_uses(
            self.sdcard.get_status(eventtime)['file_position'])
                 if self.enabled and not self._copying() else None)
        if waits is None:
            self.waits = self.next_change = None
            return
        queue = self._queue(eventtime)
        self.next_change = None if waits[-1] is None else waits[-1] + queue
        self.waits = [w if not w else w + queue for w in waits[:-1]]
        self._look(eventtime)
        active = self._active()
        for head in self.heads:
            if head.number == active:
                head.heating = False
                self._last_seconds(head)
            elif head.wanted:
                head.cooling = False
                self._control(head, eventtime, self.waits[head.number])
    def _copying(self):
        shared = self.printer.lookup_object('gcode_macro _global_var', None)
        return (shared is not None
                and int(shared.variables.get('print_mode', 0) or 0) in (1, 2))
    def _look(self, eventtime):
        for head in self.heads:
            target = head.heater.target_temp
            if target >= HOT and target != head.set_by_me:
                # It came from the file or from a person, so it is the one that counts
                head.wanted, head.set_by_me = target, None
            if head.began is not None:
                start, expected, aim = head.began
                if target != aim:
                    head.began = None
                elif head.heater.get_temp(eventtime)[0] >= aim - 3.:
                    self._learn(head, (eventtime - start) / expected)
                    head.began = None
    def _learn(self, head, real):
        low, high = LEARN_RANGE
        head.factor += .3 * (min(high, max(low, real)) - head.factor)
        self.learned = True
    def _heat(self, head, eventtime):
        now = head.heater.get_temp(eventtime)[0]
        expected = heat_time(head.number, now, head.wanted)
        self._set(head, head.wanted)
        # A short one says little
        if expected > 8.:
            head.began = (eventtime, expected, head.heater.target_temp)
    def _rest(self, head, wait):
        # The temperature for a wait
        kind = material(self.ahead.kinds()[head.number])
        if kind is not None:
            short, long = self.materials[kind]
        else:
            short, long = head.wanted - 80., 90.
        return min(TOP_WAIT, long if wait > self.long_wait else short)
    def _control(self, head, eventtime, wait):
        target = head.heater.target_temp
        if wait is None:
            # Not needed again in this print. If someone heats it now, they need it
            if self.off_at_end and target and target < HOT:
                self._set(head, 0.)
            return
        now = head.heater.get_temp(eventtime)[0]
        lead = (heat_time(head.number, now, head.wanted) * head.factor
                + (self.early if head.number else self.early_t0))
        if head.heating or wait <= lead:
            head.heating = True
            if target < head.wanted:
                self._heat(head, eventtime)
        elif target and target != head.set_by_me:
            # Chosen once for each wait: a cold one doesn't warm up halfway
            self._set(head, self._rest(head, wait))
    def _last_seconds(self, head):
        # The heater goes down a little before the toolhead goes back. What is in the
        # nozzle stays hot enough for these seconds
        change, back = self.next_change, self.waits[head.number]
        soon = change is not None and change <= self.cool
        if head.cooling:
            if not soon and change is not None and change > self.cool + 3.:
                # Something came in between, for example a slower print speed
                head.cooling = False
                if head.heater.target_temp == head.set_by_me:
                    self._set(head, head.wanted)
            return
        if (soon and self._next_is_ready()
            and head.wanted and head.heater.target_temp == head.wanted
            and (back is None or back > self.cool + self.early + 20.)):
            head.cooling = True
            self._set(head, self._rest(head, 1e9 if back is None else back))
        else:
            head.set_by_me = None
    def _next_is_ready(self):
        # Some files wait for the next toolhead before the change. The one that prints
        # must not get cold in such a wait
        others = [(w, h) for w, h in zip(self.waits, self.heads)
                  if w is not None and h.number != self._active()]
        if not others:
            return False
        head = min(others, key=lambda o: o[0])[1]
        return (head.wanted > 0. and head.heater.target_temp >= head.wanted
                and head.heater.get_temp(self.reactor.monotonic())[0]
                >= head.wanted - NEAR)
    # Commands that this looks at
    def _pause(self, gcmd):
        # A pause remembers the temperatures. The one of the last seconds is not meant
        try:
            for head in self.heads:
                if head.cooling:
                    head.cooling = False
                    if head.heater.target_temp == head.set_by_me:
                        self._set(head, head.wanted)
        except Exception:
            logging.exception("heat_in_time: pause")
        self.base['PAUSE'](gcmd)
    def _pull_back(self):
        # Of the toolhead that goes back to its dock now. It has finished its lines, and
        # what it does on the tower
        head, place = self.heads[self._active()], self.sdcard.get_status(0.)[
            'file_position']
        if not self.pull or self.waits is None or self._state() != 'printing':
            return
        if head.pulled or not self._is_hot(head):
            return
        done = self.ahead.file_pulls(place)
        length = 0. if done is None else self.pull - done[0]
        if length >= .1:
            head.pulled = length
            self._feed(-length)
    def _is_hot(self, head):
        now = head.heater.get_temp(self.reactor.monotonic())[0]
        return head.wanted and now >= head.wanted - BACK_AGAIN
    def _feed(self, length):
        flow = self.gcode_move.get_status(0.)['extrude_factor'] or 1.
        self.gcode.run_script_from_command(
            "SAVE_GCODE_STATE NAME=_heat_in_time\nM83\nG1 E%.4f F%d\n"
            "RESTORE_GCODE_STATE NAME=_heat_in_time"
            % (length / flow, PULL_SPEED * 60.))
    # The change itself: a toolhead that is late gets its temperature here
    def _change(self, gcmd):
        head = None
        try:
            head = self._needed(gcmd.get_commandline())
            if head is not None and head.heater.target_temp < head.wanted:
                self._heat(head, self.reactor.monotonic())
            if head is not None and head.number != self._active():
                self._pull_back()
        except Exception:
            logging.exception("heat_in_time: change")
            head = None
        self.base['_T_INNER'](gcmd)
        if head is None or self._active() != head.number:
            return
        if self._is_late(head):
            # A file that has no M109 after the change must not print cold either
            self.gcode.run_script_from_command(
                "TEMPERATURE_WAIT SENSOR=%s MINIMUM=%.1f"
                % (head.name if not head.number
                   else '"heater_generic %s"' % (head.name,), head.wanted - NEAR))
        if head.pulled and self._is_hot(head):
            length, head.pulled = head.pulled, 0.
            self._feed(length)
    def _needed(self, line):
        # The line itself: Klipper splits T=1 only behind this place
        found = re.search(r'\bT=([0-6])\b', line)
        if found is None or self.file is None or self._state() != 'printing':
            return None
        head = self.heads[self.ahead._physical(
            int(found.group(1)), re.search(r'\bMAP=0\b', line) is not None)]
        if head.pulled:
            # Also if the rest was switched off since
            return head
        return head if self.waits is not None and head.wanted else None
    def _is_late(self, head):
        return (self._state() == 'printing'
                and head.heater.target_temp >= head.wanted
                and head.heater.get_temp(self.reactor.monotonic())[0]
                    < head.wanted - NEAR)
    # The choices
    cmd_HEAT_IN_TIME_help = (
        "Heat the toolheads just in time: ON=1 or 0, COOL= seconds that the heater goes"
        " down before a change, PULL= mm of filament to pull back for a wait, with the slicer's own part, and"
        " MATERIAL=PLA SHORT=140 LONG=90 for the temperatures of a wait")
    def cmd_HEAT_IN_TIME(self, gcmd):
        on = gcmd.get_int('ON', None, minval=0, maxval=1)
        cool = gcmd.get_float('COOL', self.cool, minval=0., maxval=MOST_COOL)
        pull = gcmd.get_float('PULL', self.pull, minval=0., maxval=8.)
        name = gcmd.get('MATERIAL', None)
        if name is not None:
            kind = material(name)
            if kind is None:
                raise gcmd.error("MATERIAL can be " + ", ".join(sorted(MATERIALS)))
            short, long = self.materials[kind]
            short = gcmd.get_float('SHORT', short, minval=40., maxval=TOP_WAIT)
            long = gcmd.get_float('LONG', long, minval=40., maxval=TOP_WAIT)
            if long > short:
                raise gcmd.error("LONG can't be warmer than SHORT")
            self.materials[kind] = [short, long]
        self.cool, self.pull = cool, pull
        if on is not None and bool(on) != self.enabled:
            self.enabled = bool(on)
            if not on:
                self._give_back()
        if on is not None or name is not None or any(
            gcmd.get(n, None) is not None for n in ('COOL', 'PULL')):
            self._save()
        if self.problem:
            gcmd.respond_info("Heat in time doesn't work: " + self.problem)
            return
        gcmd.respond_info(
            "Heat in time: %s. Heater down %.1f s before a change, pull back %.1f mm\n"
            "Waits, short and longer than %d min: %s" % (
                "on" if self.enabled else "off", self.cool, self.pull,
                self.long_wait // 60, ", ".join(
                    "%s %d and %d C" % (n, a, b)
                    for n, (a, b) in sorted(self.materials.items()))))
    def _read_saved(self):
        try:
            with open(self.save_file, 'r') as f:
                saved = json.load(f)
            on, cool, pull = (bool(saved['on']), float(saved['cool']),
                              float(saved['pull']))
            kinds = {n: [float(v) for v in saved['materials'][n]]
                     for n in MATERIALS if n in saved['materials']}
            factors = [float(v) for v in saved['factors']]
            if (not 0. <= cool <= 8. or not 0. <= pull <= 8. or len(factors) != 7
                or not all(LEARN_RANGE[0] <= v <= LEARN_RANGE[1] for v in factors)
                or not all(len(v) == 2 and 40. <= v[1] <= v[0] <= TOP_WAIT
                           for v in kinds.values())):
                raise ValueError("wrong values")
        except FileNotFoundError:
            return
        except Exception:
            logging.exception("heat_in_time: can't read the saved values")
            return
        # An older version allowed up to 8 seconds
        self.enabled, self.cool, self.pull = on, min(MOST_COOL, cool), pull
        self.materials.update(kinds)
        for head, factor in zip(self.heads, factors):
            head.factor = factor
    def _save(self):
        # Writing waits for the disk, so it isn't done in Klipper's own thread
        self.learned = False
        text = json.dumps({'on': self.enabled, 'cool': self.cool, 'pull': self.pull,
                           'materials': self.materials,
                           'factors': [round(h.factor, 3) for h in self.heads]})
        threading.Thread(target=self._write, args=(text,), daemon=True).start()
    def _write(self, text):
        with self.write_lock:
            try:
                with open(self.save_file + '.new', 'w') as f:
                    f.write(text + '\n')
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(self.save_file + '.new', self.save_file)
            except Exception:
                logging.exception("heat_in_time: can't save")
    def get_status(self, eventtime):
        return {'on': self.enabled and not self.problem, 'problem': self.problem,
                'cool': self.cool, 'pull': self.pull, 'after': self.long_wait,
                'materials': {n: list(v) for n, v in self.materials.items()},
                'factors': [round(h.factor, 2) for h in self.heads],
                'wanted': [round(h.wanted) for h in self.heads],
                'waits': (None if self.waits is None else
                          [None if w is None else round(w) for w in self.waits])}

def load_config(config):
    return HeatInTime(config)

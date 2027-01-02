# Choices for the start of a print, for the Sovol M1D: a quick bed check, letting the
# bed settle, purging the heads before the first layer, and how much they purge.
# Version 16
#
# Every choice starts on what the printer does without this file, except for the three
# last checks in the list and Faster Start, which start on. PRINT_START_SET changes them, and a change counts from the next print.
#
# The quick bed check scans 6 lines instead of 20 and compares them with the stored
# full scan for this bed temperature, after taking out height and tilt (levelling and
# homing change those at every start). If all points are close, the full scan is
# reused and corrected with the new lines. If not, or if there is nothing fit to
# compare with, the full scan runs.
#
# No travel in a print is low over a corner of the bed. The four corner guides stand
# above the plate. Slicers go down to the first layer beside the plate and then travel,
# some of them without any lift, and the nozzle can hit a guide.
#
# The quick check can also scan only the area of the print, with its prime tower. The
# area comes from the first layer in the file. If it can't be read, the normal quick
# check runs. The rest of the bed then still has the stored full scan.
#
# Each head that purges is checked. T1 to T6 have a feeder wheel. T0 has none: there,
# filament_steps looks at the power that its heater needs while filament goes through.
# A head whose first use comes long after its purge at the start is checked once more.
# If too little filament moves in T1 to T6, the head purges again, and then hotter. Only
# if that doesn't help either, the print pauses.
#
# With the optimised routine of purge_place 7, heads that wait to purge at the start hold
# 140 C. Each gets its full heat during the purge before its own. T0's check needs a
# steady push, which that routine has not, so it doesn't run then.
#
# Faster Start uses the heat times that heat_in_time has learned. Each nozzle heats
# so that it is ready just when the start needs it: the first one in the last part of the
# homing, the next ones during the purges before their own, T0 during the last purge, and
# the first head of the print during the scan. Over the bed, T0 stays too cold to drip.
# How long the homing, a purge and a scan take is learned as well. It does nothing
# without heat_in_time, in copy prints and with the optimised routine.
#
# BED_SHAPE levels and scans the bed at chosen temperatures, one after another, and
# keeps one map for each. Prints use these maps for the quick bed check. The bed heats
# to the first temperature while the printer homes. The time to settle counts from when
# the bed got to its temperature, so a bed that was hot before waits less, or not at all.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# the configuration has a [print_start] section (see print_start.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import importlib, json, logging, math, os, re, subprocess, sys, tempfile, time

SOVOL_PURGE = 30.        # mm of filament, for each head's first clean in a print
WARM_AHEAD = 3           # heads heating or hot at once while purging at the start
SETTLED_WITHIN = 2.5     # the bed counts as at temperature within this many C
SCAN_TEMP = 170.         # T0 during the scan: warm, but not yet dripping
SCAN_HEAT_FROM = .6      # the part of the scan that is done before T0 is heated
WARM_TEMP = 160          # for the heads that purge first, during homing
# With purge_place's optimised routine a waiting head must not drip in its dock, because it
# leaves it over the wiper. So it waits at HOLD_TEMP, and gets its full heat during the purge
# before its own. It leaves its dock from this much below that on
HOLD_TEMP = 140
NEARLY = 7.              # C
T0_OVER_BED = 165.       # T0 in the last part of the homing. From 170 on, its cleaning
                         # would take this for the temperature to purge at
CHECK_TIME = 2.
MAP_REACH = 5.           # C. A stored bed map also serves this much hotter or colder
MOST_MAPS = 20           # from prints, one for each temperature
T0_PUSH = 60.            # mm at 5 mm/s. With less, T0's heater says too little
T0_SPEED = 5.            # mm/s, the F300 in _TIMEOUT_CLEAN_NOZZLE_MOVE
LONG_PRIME = 25.         # mm, for a head that waited long: 4 to 6 pulses of the wheel
# The hotter purge: this much over the print temperature, but never over the limit for the
# filament. The file names the filament. Without that, or with another one, only a bit more
HOTTER, A_BIT_HOTTER = 30., 15.          # C
HOTTEST = [('PLA', 250.), ('PETG', 270.), ('PET', 270.), ('ABS', 280.), ('ASA', 280.),
           ('TPU', 240.)]
HOTTEST_OTHER = 280.     # for a filament that is not in this list
MOST_KEPT = 30           # from BED_SHAPE and scans by hand. Prints don't delete these
SAME_TEMP = 1.           # C. A new map takes the place of one this close
MAP_KEYS = ('points', 'params', 'settings', 'bed', 'time', 'uses')

# name: (parameter, title, help, choices). The first item is Sovol's way, and where the
# choice starts, except for the one in STARTS_ON.
OPTIONS = [
    ('bed_scan', 'Bed scan', 'Quick scans fully if the heights look off',
     [('full', 'Every print'), ('quick', 'Quick check first'),
      ('area', 'Quick check, print area only')]),
    ('settle', 'Bed settling time', 'Extra wait at temperature before levelling',
     [('0', 'Off'), ('1', '1 minute'), ('2', '2 minutes'), ('5', '5 minutes'),
      ('10', '10 minutes')]),
    ('purge_time', 'When heads purge', 'At the start finds a blocked head early',
     [('first_use', "At each head's first use"),
      ('start', 'All before the first layer')]),
    ('purge_length', 'Purge amount', 'Filament each head pushes out first',
     [('30', '30 mm'), ('20', '20 mm'), ('15', '15 mm')]),
    ('t0_heat', 'Heat T0', 'Warming T0 in the last part of a full scan',
     [('after', 'After the scan'), ('during', 'During the scan')]),
    ('t0_check', 'If T0 pushes out nothing', "T0's heater shows if filament flows",
     [('message', 'Only a message'), ('pause', 'Pause the print'),
      ('off', 'No check')]),
    ('long_wait', 'Check a head that waited', 'Again at its first use',
     [('60', 'After 1 hour'), ('30', 'After 30 minutes'), ('0', 'No check')]),
    ('purge_again', 'If too little filament moves', 'T1 to T6, before the print pauses',
     [('hotter', 'Purge again, then hotter'), ('same', 'Purge again'),
      ('off', 'Pause at once')]),
    ('heat_start', 'Faster Start',
     'Nozzles heat during the steps before, so the print starts sooner',
     [('off', 'Off'), ('on', 'On')]),
]
STARTS_ON = {'heat_start': 'on'}
# The parts of a print start, in order: name, text on the screen
STEPS = [('home', 'Homing'), ('purge', 'Purging the heads'),
         ('bed', 'Heating the bed and cleaning T0'),
         ('settle', 'Letting the bed settle'), ('level', 'Levelling the bed'),
         ('height', 'Measuring the height'), ('scan', 'Full bed scan'),
         ('heat', 'Heating the first head')]

LOW_TRAVEL = 2.          # mm. A travel over the plate's edge or a corner from below
                         # this is lifted. T0's own cleaning passes a guide at 1.95
PLATE = (-3., 363., 299.)        # X from, X to and Y to. T0 parks at X -11, Y 300
# The corners with a guide, up to this far onto the plate
CORNERS = [(x, y) for x in ((-20., 12.), (348., 380.))
           for y in ((-20., 12.), (288., 320.))]
COPY_X = 180.            # mm, from Sovol's _COPY_PRINT_MOTION
TWO_HEADS_START = (20., 280.)    # T0, and with it the second head, is off the corners
SHORT_TRAVEL = 10.       # mm. The head prints there anyway
QUICK_TITLE = 'Quick bed check'

# The quick check of only the print area
AREA_MARGIN = 5.         # mm around the first layer
AREA_LEAST = 100.        # mm. A smaller area says too little about the tilt
# Reads where the first layer lies. It runs as a program of its own, because the first
# layer of a full plate is long and Klipper must not wait for it.
AREA_READER = r'''
import math, re, sys
data = open(sys.argv[1], 'rb')
data.seek(0, 2)
data.seek(max(0, data.tell() - 300000))
if re.search(rb'(?m)^; print_sequence = by object', data.read()):
    sys.exit()              # each object has a first layer of its own
data.seek(0)
word = re.compile(rb'([XYEIJR])(-?[0-9]*[.]?[0-9]+)')
where = {b'X': None, b'Y': None}
total, layers, relative, relative_e = 0., 0, False, False
low, high = [1e9, 1e9], [-1e9, -1e9]
def add(x, y):
    low[:] = min(low[0], x), min(low[1], y)
    high[:] = max(high[0], x), max(high[1], y)
for line in data:
    if line.startswith(b';LAYER_CHANGE'):
        layers += 1
        if layers == 2:
            break
        continue
    code = line.split(b';')[0].split()
    if not code:
        continue
    if code[0] in (b'G90', b'G91'):
        relative = relative_e = code[0] == b'G91'
    elif code[0] in (b'M82', b'M83'):
        relative_e = code[0] == b'M83'
    elif code[0] in (b'G0', b'G1', b'G2', b'G3', b'G92'):
        now = {k: float(v) for k, v in word.findall(line.split(b';')[0])}
        if code[0] == b'G92':
            total = now.get(b'E', total)
            continue
        old = where[b'X'], where[b'Y']
        for k in where:
            if k in now:
                where[k] = now[k] + (where[k] or 0. if relative else 0.)
        fed = now.get(b'E', 0. if relative_e else total)
        if not relative_e:
            fed, total = fed - total, fed
        new = where[b'X'], where[b'Y']
        if layers and fed > 0. and new != old and None not in old + new:
            add(*old)
            add(*new)
            if code[0] in (b'G2', b'G3'):
                i, j = now.get(b'I', 0.), now.get(b'J', 0.)
                size = math.hypot(i, j) if i or j else now.get(b'R', 0.)
                x, y = (old[0] + i, old[1] + j) if i or j else (
                    (old[0] + new[0]) / 2., (old[1] + new[1]) / 2.)
                add(x - size, y - size)
                add(x + size, y + size)
if layers == 2 and low[0] < high[0] and low[1] < high[1]:
    print(*low, *high)
'''

# BED_SHAPE. The bed's own figures, from the logs of one printer: 2.16 s for each C when
# cold, 19% power to hold 60 C. The rest are typical seconds until it has measured.
HEAT_RATE, LOSS_RATE, ROOM = .463, .0022, 25.      # C/s, C/s for each C above the room
SHAPE_TEMPS = 40, 100
SHAPE_NEAR = 1.          # C. The bed has arrived
SHAPE_HEIGHT = 30.       # mm. T0 waits here, away from the hot bed
TOUCH_TEMP = 130.
SHAPE_TIMES = {'home': 30., 'level': 50., 'height': 65., 'scan': 48.}
STOP_TEXT = "BED_SHAPE was stopped"
HEAT_LIMIT = 900.        # s, the longest that the last step stays on the screen

# Small sums for the bed check
def _cubic(rows, step, y):
    # A value for each column at height y, from evenly spaced rows
    last = len(rows) - 1
    p = min(max(y / step, 0.), float(last))
    i = min(int(p), last - 1)
    t = p - i
    b, c = rows[i], rows[i + 1]
    a = rows[i - 1] if i else [2 * u - v for u, v in zip(b, c)]
    d = rows[i + 2] if i + 2 <= last else [2 * v - u for u, v in zip(b, c)]
    return [q + .5 * t * (r - o + t * (2 * o - 5 * q + 4 * r - s
                                       + t * (3 * (q - r) + s - o)))
            for o, q, r, s in zip(a, b, c, d)]

def _plane(points):
    # Least squares z = a + b*x + c*y. The points form a grid, so x and y are
    # independent of each other once they are taken from their averages.
    n = float(len(points))
    mx, my, mz = [sum(p[i] for p in points) / n for i in range(3)]
    b = (sum((x - mx) * (z - mz) for x, y, z in points)
         / sum((x - mx) ** 2 for x, y, z in points))
    c = (sum((y - my) * (z - mz) for x, y, z in points)
         / sum((y - my) ** 2 for x, y, z in points))
    return mz - b * mx - c * my, b, c

def _spaced(low, high, count):
    return [low + (high - low) * i / (count - 1.) for i in range(count)]

def _along(row, first, step, x):
    # The value at x in a row of evenly spaced ones, not further than its ends
    p = min(max((x - first) / step, 0.), len(row) - 1.)
    i = min(int(p), len(row) - 2)
    return row[i] + (p - i) * (row[i + 1] - row[i])

def compare(saved, quick):
    """saved, quick: {'points': rows, 'min_x', 'max_x', 'min_y', 'max_y'}. The quick
    scan can cover a part of the saved one. Returns the largest difference, the tilt
    across the bed, and corrected rows."""
    sp, qp = saved['points'], quick['points']
    xs = _spaced(saved['min_x'], saved['max_x'], len(sp[0]))
    ys = _spaced(saved['min_y'], saved['max_y'], len(sp))
    across = _spaced(quick['min_x'], quick['max_x'], len(qp[0]))
    lines = _spaced(quick['min_y'], quick['max_y'], len(qp))
    diffs = []
    for y, row in zip(lines, qp):
        old = _cubic(sp, ys[1] - ys[0], y - ys[0])
        diffs.append([new - _along(old, xs[0], xs[1] - xs[0], x)
                      for x, new in zip(across, row)])
    a, b, c = _plane([(x, y, d) for y, row in zip(lines, diffs)
                      for x, d in zip(across, row)])
    worst = max(abs(d - a - b * x - c * y) for y, row in zip(lines, diffs)
                for x, d in zip(across, row))
    tilt = abs(b) * (xs[-1] - xs[0]) + abs(c) * (ys[-1] - ys[0])
    # The saved scan keeps its detail and takes on what the new lines measured
    wide = [[_along(row, across[0], across[1] - across[0], x) for x in xs]
            for row in diffs]
    rows = []
    for y, row in zip(ys, sp):
        rows.append([z + _along(column, lines[0], lines[1] - lines[0], y)
                     for z, column in zip(row, zip(*wide))])
    return worst, tilt, rows

class PrintStart:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.enabled = config.getint('enabled', 1, minval=0, maxval=1)
        self.max_difference = config.getfloat('max_difference', .04,
                                              minval=.01, maxval=.1)
        self.quick_lines = config.getint('quick_lines', 6, minval=4, maxval=12)
        self.full_after_days = config.getfloat('full_after_days', 7., above=0.)
        self.full_after_prints = config.getint('full_after_prints', 20,
                                               minval=1)
        self.prime_length = config.getfloat('prime_length', 8., minval=2.,
                                            maxval=30.)
        self.pausing = False         # a pause runs before the printer is homed
        self.unhomed_pause = False   # the last pause came before the homing
        self.two_heads = False       # just after COPY_PRINT or MIRROR_PRINT
        self.travel_height = config.getfloat('first_travel_height', 3.,
                                             minval=0., maxval=10.)
        folder = os.path.dirname(
            self.printer.get_start_args()['config_file'])
        self.choice_file = os.path.join(folder, 'print_start.saved')
        self.map_file = os.path.join(folder, 'print_start_map.json')
        self.standard = {o[0]: o[3][0][0] for o in OPTIONS}
        self.choices = dict(self.standard, **STARTS_ON)
        self.is_saved = True
        # What the print under way uses. After a restart, or in a file without
        # START_PRINT, that is Sovol's way.
        self.active = dict(self.standard)
        self.starting = False
        self.stage = self.last_scan = ''
        self.steps = []
        self.planned = False    # the steps are those of the print under way
        self.print_started = self.step_start = 0.
        self.scan_next = False
        self.primed = [False] * 7
        self.primed_at = [0.] * 7
        self.t0_watch = None        # filament_steps, while it watches T0's heater
        self.t0_judged = False      # the last purge was T0's, with that check
        self.t0_paused = False      # T0 pauses a print only once
        self.last_checks = {}       # head: what its last check in this print said
        self.warmed = []
        self.failed = []
        self.last_was_prime = False
        self.last_length = SOVOL_PURGE
        self.purging_again = False
        self.bed_since = None   # when the bed got to this target, bed_for
        self.bed_for = 0.
        self.kept_days = config.getfloat('kept_full_after_days', 60., above=0.)
        self.kept_prints = config.getint('kept_full_after_prints', 60, minval=1)
        self.maps = []          # full scans, one for each group of bed temperatures
        self.reader = None      # the program that reads the print area, its answer
        self.last_map = None    # was the last scan by hand stored, and if not, why
        self.used = (None, None)    # the mesh in use and the stored map behind it
        self.map_list = []      # the same for the touchscreen, without the heights
        self.base = {}
        self.ready = False
        self.options = []
        self.preheat = Preheat(self)
        self._list_options()
        self.gcode = self.printer.lookup_object('gcode')
        for name in ('PRINT_START_SET', '_PRINT_START_BEGIN',
                     '_PRINT_START_PURGE', '_PRINT_START_SETTLE',
                     '_PRINT_START_SCAN', '_PRINT_START_END',
                     '_PRINT_START_CLEANED', '_PRINT_START_STEP',
                     '_PRINT_START_PUSH', '_PRINT_START_PUSHED',
                     'PRINT_START_MAPS'):
            self.gcode.register_command(
                name, getattr(self, 'cmd_' + name.lstrip('_')),
                desc=getattr(self, 'cmd_' + name.lstrip('_') + '_help', None))
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
        self.shape = BedShape(self, config)
        self.printer.lookup_object('webhooks').register_endpoint(
            'print_start/bed_map', self._handle_bed_map)
    def _handle_ready(self):
        if self.enabled:
            # After all other start-up work
            self.reactor.register_callback(self._install)
    def _install(self, eventtime):
        try:
            self.bed = self.printer.lookup_object('heater_bed')
            self.bed_mesh = self.printer.lookup_object('bed_mesh')
            self.bed_mesh.bmc.probe_mgr.start_probe
            self.bed_mesh.bmc.update_config
            self.mesh_module = importlib.import_module(
                self.bed_mesh.__class__.__module__)
            self.mesh_module.ZMesh
            self.toolhead = self.printer.lookup_object('toolhead')
            self.stats_object = self.printer.lookup_object('print_stats')
            self.gcode_move = self.printer.lookup_object('gcode_move')
        except Exception:
            # Never keep the printer from starting
            logging.exception("print_start: doesn't fit this Klipper, is off")
            return
        self._wrap('BED_MESH_CALIBRATE_BASE', self.cmd_scan)
        self._wrap('_FLOW_CHECK_AFTER', self.cmd_flow_after)
        self._wrap('_FIND_FIRST_HEAD', self.cmd_find_heads)
        if not all(hasattr(self.gcode_move, n) for n in (
                'last_position', 'base_position', 'move_with_transform')):
            logging.info("print_start: can't lift the first travel here")
        elif self.travel_height:
            for name in ('G0', 'G1'):
                self._wrap(name, self._guard_move(name))
            for name in ('COPY_PRINT', 'MIRROR_PRINT'):
                self._wrap(name, self._start_two_heads(name))
        if hasattr(self.gcode_move, 'saved_states'):
            self._wrap('RESTORE_GCODE_STATE', self.cmd_restore)
            self._wrap('PAUSE', self.cmd_pause)
            self._wrap('MOVE_TO_MACHINE_POSITION', self.cmd_machine_move)
        saved = self._read(self.choice_file)
        for name, title, about, choices in OPTIONS:
            if saved and saved.get(name) in [c[0] for c in choices]:
                self.choices[name] = saved[name]
        self._list_options()
        self._load_maps()
        self.ready = True
        self.reactor.register_timer(self._watch_bed, eventtime + CHECK_TIME)
    def _wrap(self, name, func):
        base = self.gcode.register_command(name, None)
        if base is None:
            logging.warning("print_start: no %s", name)
            return
        self.base[name] = base
        self.gcode.register_command(name, func,
                                    desc=self.gcode.gcode_help.get(name))
    # Files
    def _read(self, name):
        try:
            with open(name, 'r') as f:
                data = json.load(f)
            return data if isinstance(data, dict) else None
        except FileNotFoundError:
            return None
        except Exception:
            logging.exception("print_start: can't read %s", name)
            return None
    def _write(self, name, data):
        # Written next to the file first, so that a power cut can't empty it
        try:
            with open(name + '.new', 'w') as f:
                # dumps is several times faster than dump, and prints wait for it
                f.write(json.dumps(data))
                f.flush()
                os.fsync(f.fileno())
            os.replace(name + '.new', name)
        except Exception:
            logging.exception("print_start: can't save %s", name)
            return False
        return True
    # Choices
    def _list_options(self):
        # The touchscreen builds its page from this
        self.options = [
            {'id': name, 'title': title, 'help': about,
             'value': self.choices[name], 'choices': [list(c) for c in choices],
             'command': 'PRINT_START_SET %s={value}' % (name.upper(),)}
            for name, title, about, choices in OPTIONS
            if name != 'heat_start' or self.preheat.found()]
    cmd_PRINT_START_SET_help = ("Show or choose how prints start: BED_SCAN,"
                                " SETTLE, PURGE_TIME, PURGE_LENGTH, T0_HEAT,"
                                " T0_CHECK, LONG_WAIT, PURGE_AGAIN, HEAT_START")
    def cmd_PRINT_START_SET(self, gcmd):
        if not self.ready:
            raise gcmd.error("The print start choices aren't available:"
                             " print_start is off")
        new = {}
        for name, title, about, choices in OPTIONS:
            value = gcmd.get(name.upper(), None)
            if value is None:
                continue
            value = value.strip().lower()
            if value not in [c[0] for c in choices]:
                raise gcmd.error("%s needs %s" % (
                    name.upper(), " or ".join(c[0].upper() for c in choices)))
            new[name] = value
        if new:
            self.choices.update(new)
            self._list_options()
            self.is_saved = self._write(self.choice_file, self.choices)
        lines = ["%s: %s" % (title, dict(choices)[self.choices[name]])
                 for name, title, about, choices in OPTIONS]
        if new and self._printing():
            lines.append("Changes count from the next print.")
        if not new and self.steps and not self.starting:
            lines.append("Last print start: %s." % (", ".join(
                "%s %d s" % (st['title'], st['seconds'])
                for st in self.steps if st['seconds'] is not None),))
        if not self.is_saved:
            lines.append("Could not be saved: lost at the next restart.")
        gcmd.respond_info("\n".join(lines))
    # State of the printer
    def _status(self, name):
        obj = self.printer.lookup_object(name, None)
        return {} if obj is None else obj.get_status(self.reactor.monotonic())
    def _printing(self):
        now = self.reactor.monotonic()
        return self.stats_object.get_status(now)['state'] == 'printing'
    def _run(self, script):
        self.gcode.run_script_from_command(script)
    def _bed_target(self):
        # START_PRINT raises the target for a short time to heat faster
        real = self._status('gcode_macro _BED_FULL_POWER').get('real_target', 0)
        return float(real or 0) or self._status('heater_bed')['target']
    def _note_bed(self, eventtime):
        target = self._bed_target()
        near = abs(self._status('heater_bed')['temperature'] - target)
        if abs(target - self.bed_for) > .5:
            # Another target, also one only a few degrees away, starts again
            self.bed_since, self.bed_for = None, target
        if target <= 0. or near > SETTLED_WITHIN:
            self.bed_since = None
        elif self.bed_since is None:
            self.bed_since = eventtime
    def _watch_bed(self, eventtime):
        self._note_bed(eventtime)
        # A print that has ended, also during its start, leaves nothing behind
        if ((self.starting or self.stage or self.planned)
            and self._status('print_stats')['state'] not in ('printing',
                                                             'paused')):
            self.starting = self.scan_next = self.planned = False
            self.stage = ''
        return eventtime + CHECK_TIME
    def _settled(self):
        if self.bed_since is None:
            return 0.
        return self.reactor.monotonic() - self.bed_since
    # Steps, for the touchscreen
    def _plan_steps(self):
        # Once for each print, so that the list on the screen never changes.
        # The choices count from here too.
        started = (self.reactor.monotonic()
                   - self._status('print_stats')['total_duration'])
        if self.planned and abs(started - self.print_started) < 1.:
            return
        self.planned = True
        self.print_started = started
        self.active = dict(self.choices)
        leave_out = set()
        if (self.active['purge_time'] != 'start' or self._is_copying()
            or not self._early_heads()):
            leave_out.add('purge')
        if self.active['settle'] == '0' or self._bed_target() <= 0.:
            leave_out.add('settle')
        titles = dict(STEPS)
        if (self.active['bed_scan'] in ('quick', 'area')
            and not self._why_full(self._bed_target())):
            titles['scan'] = QUICK_TITLE
        used = str(self._status('gcode_macro _FILAMENT_CHECK')
                   .get('real_heads', 'none'))
        if len(used) == 1:
            titles['heat'] = "Heating T%s" % (used,)
        elif self._is_copying():
            titles['heat'] = "Heating the heads"
        self.steps = [{'id': name, 'title': titles[name], 'seconds': None}
                      for name, title in STEPS if name not in leave_out]
        # Homing comes before START_PRINT, so count from the start of the print
        self.step_start = started
    def _early_heads(self):
        # T1 to T6 as far as this print uses them. T0 is cleaned in any case.
        used = str(self._status('gcode_macro _FILAMENT_CHECK')
                   .get('real_heads', 'none'))
        saved = self._status('save_variables').get('variables', {})
        working = saved.get('active_nozzles') or [1] * 7
        return [n for n in range(1, 7) if str(n) in used and working[n]]
    def _step(self, name, text=None):
        # Finishes the step before this one. An unknown name finishes the last.
        now = self.reactor.monotonic()
        self.preheat.step(name)
        names = [st['id'] for st in self.steps]
        i = names.index(name) if name in names else len(names)
        current = [k for k, st in enumerate(self.steps)
                   if st['seconds'] is None]
        if current and current[0] < i:
            self.steps[current[0]]['seconds'] = round(now - self.step_start)
            for st in self.steps[current[0] + 1:i]:
                st['seconds'] = 0
            self.step_start = now
        if name in names:
            self.stage = "%d of %d: %s" % (i + 1, len(names),
                                           text or self.steps[i]['title'])
    def _name_step(self, name, title):
        # The list and the stage always use the same name for the bed scan
        for st in self.steps:
            if st['id'] == name:
                st['title'] = title
        self._step(name)
    def cmd_PRINT_START_STEP(self, gcmd):
        if self.ready and self._printing():
            self._step(gcmd.get('NAME').lower())
    # The start of a print. These are called by START_PRINT
    def cmd_PRINT_START_BEGIN(self, gcmd):
        if not self.ready or not self._printing():
            self.active = dict(self.choices if self.ready else self.standard)
        self.starting = True
        self.scan_next = False
        self.preheat.homed()
        self.primed = [False] * 7
        self.failed = []
        self.t0_paused = False
        self.last_checks = {}
        self.last_scan = ''
        self.reader = None
        if self.ready and self._printing():
            self._plan_steps()
            if self.active['bed_scan'] == 'area' and not self._is_copying():
                self._read_area()
        else:
            self.stage = ''
    def cmd_PRINT_START_END(self, gcmd):
        self.stage = ''
        self.preheat.scanned()
        if self.ready and self.starting and self.planned:
            # The file heats the first head after START_PRINT
            self._step('heat')
            self._follow_heating()
        self.starting = self.scan_next = False
        if (self.ready and self.active['purge_time'] == 'start'
            and 0 not in self.failed):
            # START_PRINT has purged T0 in full
            self._set_primed(0)
        if self.failed:
            self._run("_PRINT_START_STOP_SOON")
    def _follow_heating(self):
        # The last step ends when the first layer begins. print_ahead knows that
        # from the file. Without it, the first filament used counts.
        mine, began = self.print_started, self.reactor.monotonic()
        used = self._status('print_stats')['filament_used']
        def goes_on(eventtime):
            if not self.planned or self.print_started != mine:
                return False
            stats = self._status('print_stats')
            if stats['state'] == 'paused':
                return True
            layer = self._status('print_ahead').get('layer')
            more = stats['filament_used'] - used
            if (stats['state'] == 'printing' and not layer
                and more < (1. if layer is None else 100.)
                and eventtime - began < HEAT_LIMIT):
                return True
            self._step('')
            self.stage = ''
            logging.info("print_start: seconds for each step: %s", ", ".join(
                "%s %d" % (st['id'], st['seconds'] or 0) for st in self.steps))
            return False
        def check(eventtime):
            try:
                if goes_on(eventtime):
                    return eventtime + .5
            except Exception:
                # Never stop the printer for a line on the screen
                logging.exception("print_start: last step")
                self.stage = ''
            self.reactor.unregister_timer(timer)
            return self.reactor.NEVER
        timer = self.reactor.register_timer(check, began + .5)
    def _is_copying(self):
        modes = self._status('dual_carriage')
        modes = [modes.get(k) for k in ('mode', 'carriage_0', 'carriage_1',
                                        'carriage_2')]
        check = self._status('gcode_macro _FILAMENT_CHECK')
        mode = self._status('gcode_macro _global_var').get('print_mode', 0)
        return (int(check.get('copying', 0) or 0) or 'COPY' in modes
                or 'MIRROR' in modes or int(mode or 0) in (1, 2))
    def _heater(self, head):
        return self._status('heater_generic Nozzle_%d' % head)['target']
    def cmd_find_heads(self, gcmd):
        # Called before homing. The heads are known by now, but not yet their
        # temperatures or their order, so the first few only get warm.
        self.base['_FIND_FIRST_HEAD'](gcmd)
        if self._printing():
            self._plan_steps()
            self._step('home')
        self.preheat.homing()
        if (not self._printing() or self.active['purge_time'] != 'start'
            or self._is_copying()):
            return
        warm = HOLD_TEMP if self._optimised() else WARM_TEMP
        for n in self._early_heads()[:WARM_AHEAD]:
            if self._heater(n) < warm:
                self._run("M104 S%d T%d MAP=0" % (warm, n))
                self.warmed.append(n)
    def _optimised(self):
        # purge_place from version 7 on, if its optimised routine is the one in use
        place = self.printer.lookup_object('purge_place', None)
        if place is None or not hasattr(place, 'is_optimised'):
            return None
        place.use_choice()
        return place if place.is_optimised() else None
    def _t0_temp(self):
        # What _TIMEOUT_CLEAN_NOZZLE purges T0 at
        target = self._status('extruder')['target']
        if target < 170.:
            target = float(self._status('user_config')['head_min_temp'].get(0, 200))
        return target
    def _head_order(self, first):
        # The real head for each head in the file
        order = '0123456'
        if int(first.get('map', 1)):
            saved = self._status('save_variables').get('variables', {})
            on = str(saved.get('map_nozzles_enabled', True)).lower()
            text = str(saved.get('map_nozzles', order))
            if (on not in ('false', '0', 'none', '')
                and sorted(text) == list(order)):
                order = text
        return order
    def _heads_to_purge(self):
        # [(real head, temperature)], the one the print needs first at the end.
        # Returns a text instead if that isn't known.
        check = self._status('gcode_macro _FILAMENT_CHECK')
        first = self._status('gcode_macro _FIRST_HEAD')
        if self._is_copying():
            return "this is a copy or mirror print"
        used = str(check.get('real_heads', 'none'))
        temps = first.get('temps') or []
        if used == 'none' or not used.isdigit() or len(temps) != 7:
            return "the heads and temperatures weren't found in the file"
        saved = self._status('save_variables').get('variables', {})
        order = self._head_order(first)
        temp_of = {int(real): int(temps[i]) for i, real in enumerate(order)}
        working = saved.get('active_nozzles') or [1] * 7
        heads = [(n, temp_of[n]) for n in range(1, 7)
                 if str(n) in used and working[n] and 170 <= temp_of[n] <= 300]
        # The first of T1 to T6 in the print stays on the carriage
        early = [first.get('tool', -1)] + [p[0] for p in first.get('plan') or []
                                           if p[2] == 0]
        early = [int(order[int(t)]) for t in early if 0 <= int(t) <= 6]
        early = [n for n in early if n in [h[0] for h in heads]]
        if early:
            heads.sort(key=lambda h: h[0] == early[0])
        return heads
    def cmd_PRINT_START_PURGE(self, gcmd):
        # Heads that only cmd_find_heads has heated go back to off afterwards
        # What they had before preheat gave one its full heat
        had = {n: self.preheat.raised.get(n, self._heater(n)) for n in range(1, 7)}
        warmed = [n for n in self.warmed if had[n] in (WARM_TEMP, HOLD_TEMP)]
        self.warmed = []
        heads = []
        if self.ready and self.active['purge_time'] == 'start':
            heads = self._heads_to_purge()
        if not heads or isinstance(heads, str):
            if heads:
                gcmd.respond_info("Purging each head at its first use: %s."
                                  % (heads,))
            for n in warmed:
                self._run("M104 S0 T%d MAP=0" % (n,))
            return
        # Marks T1 to T6 as not cleaned, so that Sovol's head change cleans them,
        # and T0 as cleaned, because START_PRINT cleans it next.
        stats = self._status('print_stats')
        now = (float(stats.get('start_time') or 0.)
               + float(stats.get('total_duration') or 0.))
        marks = {str(i): {'last_used_ts': now if not i else 0.,
                          'is_cleaned': not i} for i in range(7)}
        self._run("SAVE_VARIABLE VARIABLE=nozzle_cleanup_status VALUE=\"%s\""
                  % (marks,))
        before = {n: 0. if n in warmed else had[n] for n, temp in heads}
        place = self._optimised()
        in_time = self.preheat.purging(heads + [(0, self._t0_temp())])
        for i, (n, temp) in enumerate(heads):
            self.preheat.turn(i)
            for m, t in heads[i:i + (1 if in_time else WARM_AHEAD)]:
                if place and m != n:
                    t = HOLD_TEMP
                if self._heater(m) != t:
                    self._run("M104 S%d T%d MAP=0" % (t, m))
            text = "Purging T%d, %d of %d" % (n, i + 1, len(heads))
            self._step('purge', "Purging T%d (head %d of %d)"
                       % (n, i + 1, len(heads)))
            gcmd.respond_info(text)
            if place:
                # Not the cold one: it would wait for its heat in the dock and drip there
                self._wait_nearly_hot(n, temp - NEARLY)
                place.next_heat = (heads + [(0, self._t0_temp())])[i + 1]
            try:
                self._run("_T_INNER T=%d MAP=0" % (n,))
            finally:
                if place:
                    place.next_heat = None
            flow = self._status('gcode_macro _FLOW_CHECK')
            if int(flow.get('failed', 0) or 0) == n:
                # Keep going, so that every blocked head is found. The print
                # pauses before its first layer, and this head purges in full
                # again at its first use.
                self.failed.append(n)
                self._run("SET_GCODE_VARIABLE MACRO=_FLOW_CHECK VARIABLE=failed"
                          " VALUE=0\nUPDATE_DELAYED_GCODE ID=_FLOW_CHECK_STOP"
                          " DURATION=0")
            else:
                self._set_primed(n)
            # Back to what it had, but never hot enough to drip for long
            self._run("M104 S%d T%d MAP=0" % (min(before[n], 140.), n))
        self.preheat.turn(len(heads))
        self._run("_T_INNER T=0 MAP=0")
    def _wait_nearly_hot(self, head, wanted):
        # TEMPERATURE_WAIT would never end if something lowers the target meanwhile
        while not self.printer.is_shutdown():
            heater = self._status('heater_generic Nozzle_%d' % head)
            if heater['temperature'] >= wanted or heater['target'] < wanted:
                return
            self.toolhead.get_last_move_time()
            self.reactor.pause(self.reactor.monotonic() + .25)
    def cmd_PRINT_START_SETTLE(self, gcmd):
        wanted = float(self.active['settle']) * 60.
        if not self.ready or not wanted or self._bed_target() <= 0.:
            return
        began = self.reactor.monotonic()
        self._step('settle')
        said = False
        while not self.printer.is_shutdown():
            left = wanted - self._settled()
            if left <= 0.:
                break
            if not said:
                gcmd.respond_info("Letting the bed settle for %d:%02d"
                                  % divmod(math.ceil(left), 60))
                said = True
            self._step('settle', "Letting the bed settle, %d:%02d left"
                       % divmod(math.ceil(left), 60))
            # As Sovol's own waits for a temperature do
            self.toolhead.get_last_move_time()
            self.reactor.pause(self.reactor.monotonic() + 1.)
        self._leave_out_wait(began)
    def _leave_out_wait(self, began):
        # Sovol raises each head by 0.005 mm for every minute it has been hot,
        # also before the height is measured. The extra wait must not count, or
        # ten minutes would raise the first layer by 0.05 mm.
        now = self.reactor.monotonic()
        adjust = self.printer.lookup_object('thermal_adjust', None)
        for data in getattr(adjust, 'heater_data', {}).values():
            start = data.get('creep_start_monotonic')
            if start is not None:
                data['creep_start_monotonic'] = min(
                    now, start + now - max(began, start))
    # Purge length
    def _set_primed(self, head):
        self.primed[head] = True
        self.primed_at[head] = self.reactor.monotonic()
    def _waited_long(self, head):
        most = float(self.active['long_wait']) * 60.
        return (most > 0. and self.primed[head]
                and self.reactor.monotonic() - self.primed_at[head] >= most)
    def _t0_checker(self):
        # filament_steps from version 12 on, if T0 is to be checked in this print
        if (not self.ready or self.active['t0_check'] == 'off'
            or self._status('print_stats').get('state') not in ('printing',
                                                                'paused')
            or self._is_copying() or self._optimised()):
            # The optimised purge has no steady push, and T0's heater needs one
            return None
        used = str(self._status('gcode_macro _FILAMENT_CHECK')
                   .get('real_heads', 'none'))
        steps = self.printer.lookup_object('filament_steps', None)
        if (used.isdigit() and '0' not in used or not all(
                hasattr(steps, n) for n in ('watch_begin', 'watch_end',
                                            'watch_result'))):
            return None
        return steps
    def _t0_length(self):
        # M221 makes the push shorter, and the check needs all of it
        return T0_PUSH / max(self.gcode_move.extrude_factor, .5)
    def _purge_length(self, head):
        if head == 0 and self._t0_checker() is not None:
            # At Resume T0 purges again. That is checked only if it was the reason
            if (0 in self.failed or self._printing() and (
                    not self.primed[0] or self.starting or self._waited_long(0))):
                return self._t0_length()
        if self.purging_again or not self.ready or not self._printing():
            return SOVOL_PURGE
        if head == 0 and self.starting:
            # The check of T0's flow judges this one, and its tip has to be
            # clean for the height measurement
            return SOVOL_PURGE
        if self.primed[head]:
            if head and self._waited_long(head):
                return SOVOL_PURGE if self._optimised() else LONG_PRIME
            return self.prime_length
        if self._optimised():
            # The routine always pushes out as much as Sovol's purge
            return SOVOL_PURGE
        return float(self.active['purge_length'])
    def cmd_PRINT_START_CLEANED(self, gcmd):
        # Called by Sovol's cleaning macro when it has read the length
        head = gcmd.get_int('N', minval=0, maxval=6)
        self.last_length = self._purge_length(head)
        self.last_was_prime = (self.primed[head] and self._printing()
                               and self.last_length <= self.prime_length)
        self.t0_watch, self.t0_judged = None, False
        if head == 0 and self.last_length >= self._t0_length() - .01:
            self.t0_watch = self._t0_checker()
        self.primed[head] = False
    def _is_before_layer_1(self):
        return self.planned and any(st['seconds'] is None for st in self.steps)
    # The check of T0. The cleaning macro calls these before and after T0's push
    def cmd_PRINT_START_PUSH(self, gcmd):
        if self.t0_watch is not None:
            try:
                self._begin_watch()
            except Exception:
                logging.exception("print_start: T0's check")
                self.t0_watch = None
    def _begin_watch(self):
        # speed_factor also turns mm/min into mm/s
        self.t0_watch.watch_begin(T0_SPEED * 60. * self.gcode_move.speed_factor)
    def _end_watch(self):
        self.toolhead.wait_moves()
        result = dict(self.t0_watch.watch_end())
        logging.info("print_start: T0's check: %s", result)
        return result
    def cmd_PRINT_START_PUSHED(self, gcmd):
        if self.t0_watch is None:
            return
        length = self._t0_length()
        try:
            result = self._end_watch()
            if result['flows'] is False:
                # One wrong answer must not stop a print, so ask twice
                gcmd.respond_info("T0's flow check: not sure that filament comes"
                                  " out. T0 pushes out %d mm more" % (T0_PUSH,))
                self._begin_watch()
                self._run("G91\nG1 E%.3f F%d" % (length, T0_SPEED * 60.))
                result = self._end_watch()
        except self.printer.command_error:
            raise
        except Exception:
            logging.exception("print_start: T0's check")
            result = {'flows': None, 'why': "the check had a fault"}
        self._judge_t0(gcmd, result)
    def _judge_t0(self, gcmd, result):
        flows, steps = result['flows'], self.t0_watch
        self.t0_watch, self.t0_judged = None, True
        self.last_checks[0] = flows
        if flows is None:
            gcmd.respond_info("T0's flow check: no answer (%s)"
                              % (result.get('why') or "not known why",))
            return
        pausing = (not flows and not self.t0_paused
                   and self.active['t0_check'] == 'pause')
        if flows or pausing:
            # Resume and the backup spool then know it too
            steps.watch_result(flows)
        if flows:
            self.failed = [n for n in self.failed if n]
            if (self.active['purge_time'] == 'start' and not self.starting
                and not self._printing() and self._is_before_layer_1()):
                # Resume has purged it. Its first use needs only the short prime
                self._set_primed(0)
            gcmd.respond_info("T0's flow check: filament comes out")
        elif not pausing:
            gcmd.respond_info("T0's flow check: maybe no filament comes out of T0."
                              " The print goes on. Look at T0's lines")
        else:
            self.t0_paused = True
            if 0 not in self.failed:
                self.failed.insert(0, 0)
            if not self.starting:
                self.failed = [0]
                self._run("_PRINT_START_STOP_SOON")
    def cmd_flow_after(self, gcmd):
        head = gcmd.get_int('N', -1)
        if self.last_was_prime or head == 0 and self.t0_judged:
            # Too short for the feeder wheel to say anything, or T0 has its answer
            self.last_was_prime = self.t0_judged = False
            self._run("SET_GCODE_VARIABLE MACRO=_FLOW_CHECK VARIABLE=before"
                      " VALUE=-1")
            return
        if head > 0:
            self._set_least_pulses()
            if self.ready and self.active['purge_again'] != 'off' and self._moved_little(head):
                self._purge_again(gcmd, head)
        self.base['_FLOW_CHECK_AFTER'](gcmd)
    def _least_pulses(self):
        # Real purges gave 5 to 8 pulses in 30 mm, 4 to 6 in 25, 3 to 5 in 20 and
        # 2 to 4 in 15. This leaves one pulse to spare
        place, length = self._optimised(), self.last_length
        if place and length >= SOVOL_PURGE:
            length = place.net_length()
        return max(2, int(length / 5.) - 2)
    def _set_least_pulses(self):
        self._run("SET_GCODE_VARIABLE MACRO=_FLOW_CHECK VARIABLE=min_pulses"
                  " VALUE=%d" % (self._least_pulses(),))
    # A purge that moved too little filament
    def _moved_little(self, head):
        # As _FLOW_CHECK_AFTER judges it. False too if there is nothing to judge
        try:
            flow = self._status('gcode_macro _FLOW_CHECK')
            before = int(flow['before'])
            if (before < 0 or not int(flow['enabled'])
                or self._status('print_stats').get('state') not in ('printing',
                                                                    'paused')):
                return False
            channel = self._status('auxiliary_feed')['nozzle_to_channel'][head]
            pulses = int(self._status('filament_motion_sensor fil_motion_t%d'
                                      % (channel,))['pulse_count']) - before
            # purge_place counts what only went back and out again
            place = self.printer.lookup_object('purge_place', None)
            pulses -= getattr(place, 'extra_pulses', lambda: 0)()
        except (KeyError, TypeError, ValueError, IndexError):
            logging.exception("print_start: can't read the feeder wheel")
            return False
        return pulses < self._least_pulses()
    def _purge_again(self, gcmd, head):
        # Over the box, with Sovol's cleaning. The jam detection is off here
        target = self._heater(head)
        if target < 170.:
            return
        hot = self._hotter(head, target)
        self.purging_again = True
        try:
            gcmd.respond_info("T%d: too little filament moved. T%d purges again"
                              % (head, head))
            if self._try_purge(head, target) or self.active['purge_again'] != 'hotter':
                return
            if hot <= target:
                gcmd.respond_info("T%d: too little filament moved again. T%d is at the"
                                  " highest temperature for this filament already"
                                  % (head, head))
                return
            gcmd.respond_info("T%d: too little filament moved again. T%d purges at"
                              " %d C" % (head, head, hot))
            if self._try_purge(head, hot):
                # It cools over the box, and has to feed at the print's temperature too
                gcmd.respond_info("T%d: filament moves again. T%d goes back to %d C"
                                  " and purges once more" % (head, head, target))
                self._try_purge(head, target)
        finally:
            self.purging_again = False
            if hot > target and abs(self._heater(head) - hot) < .1:
                # Not after a stop, which has switched it off
                self._run("M104 S%.1f T%d MAP=0" % (target, head))
    def _try_purge(self, head, temp):
        self._run("_FLOW_CHECK_BEFORE N=%d\n_TIMEOUT_CLEAN_NOZZLE_MOVE N=%d MIN_TEMP=%.1f"
                  " TARGET_TEMP=%.1f\nM400\nNC_RESTORE_AXIS_LIMIT"
                  % (head, head, temp, temp))
        self._set_least_pulses()
        return not self._moved_little(head)
    def _hotter(self, head, target):
        filament = self._filament(head).upper()
        for name, most in HOTTEST:
            if filament.startswith(name):
                return max(target, min(target + HOTTER, most))
        return min(target + A_BIT_HOTTER, max(target, HOTTEST_OTHER))
    def _filament(self, head):
        # The slicer writes its settings at the end of the file. Only read when a head
        # doesn't feed, and then the printer stands still
        try:
            path = self._status('virtual_sdcard').get('file_path')
            with open(path, 'rb') as f:
                start = f.read(400000)
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 200000))
                end = f.read()
            find = lambda text, where: re.search(rb'(?m)^' + text, where).group(1).decode()
            # The list is in the order of the filaments, not of the toolheads. A file with
            # MAP=0 names the toolheads and holds the map. In another file the numbers are
            # the filaments, and the printer's own map counts
            if 'MAP=0' in find(rb'(_T_INNER\s+T=[0-6][^\n]*|T[0-6]\b)', start):
                places = [int(n) - 1 for n in find(rb'; filament_map = ([1-7,]+)', end).split(',')]
            else:
                saved = self._status('save_variables')['variables']
                on = str(saved.get('map_nozzles_enabled', True)).lower()
                places = list(range(7))
                if on not in ('false', '0', 'none', '') and 'map_nozzles' in saved:
                    places = [int(c) for c in str(saved.get('map_nozzles', '')).zfill(7)]
            kinds = find(rb'; filament_type = (.*)$', end).split(';')
            return kinds[places.index(head)].strip()
        except Exception:
            logging.info("print_start: can't read T%d's filament type", head)
            return ''
    # Travels over the plate's edge and over the corner guides
    def _guard_move(self, name):
        move = self.gcode_move
        def guard(gcmd):
            # Nearly every move ends at one of these comparisons
            if move.last_position[2] < LOW_TRAVEL or self.two_heads:
                params = gcmd.get_command_parameters()
                if 'X' in params or 'Y' in params:
                    self.two_heads = False
                    if self._printing() and self._lifted_travel(gcmd, params):
                        return
                elif self.two_heads and 'Z' in params:
                    self._leave_corner(params)
            return self.base[name](gcmd)
        return guard
    def _start_two_heads(self, name):
        def start(gcmd):
            self.base[name](gcmd)
            self.two_heads = self._printing()
        return start
    def _target(self, params):
        # Where a line goes to, and how much it extrudes
        move = self.gcode_move
        to = list(move.last_position)
        for i, axis in enumerate('XYZ'):
            if axis in params:
                to[i] = float(params[axis]) + (
                    move.base_position[i] if move.absolute_coord else to[i])
        e = float(params.get('E', 0.))
        if 'E' in params and move.absolute_coord and move.absolute_extrude:
            e = (e * move.extrude_factor + move.base_position[3]
                 - move.last_position[3])
        return to, e
    def _leave_corner(self, params):
        # Sovol's start of a copied or mirrored print leaves T0 at X 0, Y 300, right
        # at the corner guide, and a slicer goes straight down from there
        move = self.gcode_move
        try:
            to, e = self._target(params)
        except ValueError:
            return
        if to[2] >= LOW_TRAVEL or not self._printing():
            return
        self.two_heads = False
        if self._over_corner(to[0], to[1], to[0], to[1]):
            move.last_position[:2] = TWO_HEADS_START
            move.move_with_transform(move.last_position, 200.)
    @staticmethod
    def _beside(x, y):
        return y > PLATE[2] or not PLATE[0] <= x <= PLATE[1]
    def _over_corner(self, x, y, to_x, to_y):
        corners = CORNERS
        carriages = self.printer.lookup_object('dual_carriage', None)
        if (carriages is not None
            and carriages.get_status(0).get('carriage_1') == 'COPY'):
            # The second head is this much further to the right. With a mirrored
            # print it is over a right corner when T0 is over the left one
            corners = corners + [((a - COPY_X, b - COPY_X), y_range)
                                 for (a, b), y_range in CORNERS]
        for corner in corners:
            first, last = 0., 1.
            for a, b, (low, high) in zip((x, y), (to_x, to_y), corner):
                if a == b:
                    if not low <= a <= high:
                        break
                    continue
                enter, leave = sorted(((low - a) / (b - a),
                                       (high - a) / (b - a)))
                first, last = max(first, enter), min(last, leave)
            else:
                if first <= last:
                    return True
        return False
    def _lifted_travel(self, gcmd, params):
        # Does a travel at a safe height that would go low over the plate's edge or a
        # corner guide, and ends where the line says. False if it isn't such a travel.
        move = self.gcode_move
        try:
            to, e = self._target(params)
        except ValueError:
            return False
        x, y = move.last_position[:2]
        beside = self._beside(x, y), self._beside(to[0], to[1])
        if beside[0] == beside[1] and (
                math.hypot(to[0] - x, to[1] - y) < SHORT_TRAVEL
                or not self._over_corner(x, y, to[0], to[1])):
            return False
        # Sovol's restart after a knock goes on from the parking place, maybe with a
        # line that extrudes
        if e > 0. and not (beside[0] and not beside[1]):
            return False
        def go_to(z):
            move.last_position[2] = z
            move.move_with_transform(move.last_position, 10.)
        if beside[0]:
            logging.info("print_start: travel onto the plate at %.2f mm instead"
                         " of %.2f", max(self.travel_height, to[2]),
                         move.last_position[2])
        go_to(max(self.travel_height, to[2]))
        self.base['G1'](self.gcode.create_gcode_command(
            'G1', gcmd.get_commandline(),
            {k: v for k, v in params.items() if k != 'Z'}))
        if to[2] < self.travel_height:
            go_to(to[2])
        return True
    def cmd_restore(self, gcmd):
        # Sovol's way back from a pause goes down in a straight line from the parking
        # place. In a low layer this goes across first, then down.
        self.two_heads = False
        move, name = self.gcode_move, gcmd.get('NAME', 'default')
        if self.unhomed_pause and name == 'PAUSE_STATE':
            # That place was not real. The file moves the head itself from here
            self.unhomed_pause = False
            gcmd = self.gcode.create_gcode_command(
                'RESTORE_GCODE_STATE',
                # Klipper reads these parameters from the line again
                'RESTORE_GCODE_STATE NAME=PAUSE_STATE MOVE=0',
                {'NAME': name, 'MOVE': '0'})
        state = move.saved_states.get(name)
        if (self.travel_height and state and gcmd.get_int('MOVE', 0)
            and state['last_position'][2] < LOW_TRAVEL <= move.last_position[2]):
            move.last_position[:2] = state['last_position'][:2]
            move.move_with_transform(
                move.last_position,
                gcmd.get_float('MOVE_SPEED', state['speed'], above=0.))
        self.base['RESTORE_GCODE_STATE'](gcmd)
    # A pause before the printer is homed. Sovol's PAUSE stops there with an error at its
    # move to the parking place. Its RESUME homes, and then goes to the place that was
    # saved without homing: X0 Y0 Z0, which is on the plate's edge.
    def _is_homed(self):
        now = self.reactor.monotonic()
        return all(a in self.toolhead.get_status(now)['homed_axes'] for a in 'xyz')
    def cmd_pause(self, gcmd):
        pause = self.printer.lookup_object('pause_resume')
        if pause.is_paused or not self._printing():
            self.base['PAUSE'](gcmd)
            return
        self.pausing = not self._is_homed()
        self.unhomed_pause = False
        try:
            self.base['PAUSE'](gcmd)
        finally:
            self.unhomed_pause = self.pausing and pause.is_paused
            self.pausing = False
    def cmd_machine_move(self, gcmd):
        if self.pausing and not self._is_homed():
            return
        self.base['MOVE_TO_MACHINE_POSITION'](gcmd)
    # Bed scan
    def cmd_PRINT_START_SCAN(self, gcmd):
        self.scan_next = self.ready and self._printing()
        self.preheat.scanning()
    def _map_settings(self):
        orig = self.bed_mesh.bmc.orig_config
        return [list(orig['mesh_min']), list(orig['mesh_max']),
                orig['x_count'], orig['y_count']]
    # Stored bed maps
    def _load_maps(self):
        data = self._read(self.map_file) or {}
        try:
            # The first version kept one map, without a list
            maps = data.get('maps', [data] if 'points' in data else [])
            self.maps = [dict(m, bed=float(m['bed']), time=float(m['time']),
                              uses=int(m['uses'])) for m in maps
                         if all(k in m for k in MAP_KEYS)]
            self._list_maps()
            self.shape.read_times(data.get('times'))
            self.preheat.read_times(data.get('start_times'))
        except Exception:
            logging.exception("print_start: the bed maps are damaged")
            self.maps = []
            self.map_list = []
    def _list_maps(self):
        self.maps.sort(key=lambda m: m['bed'])
        self.map_list = [{'bed': m['bed'], 'time': m['time'],
                          'checks': m['uses'], 'plate': m.get('plate', ''),
                          'kept': bool(m.get('kept'))} for m in self.maps]
    def _save_maps(self):
        self._list_maps()
        return self._write(self.map_file, {'maps': self.maps,
                                           'times': self.shape.times,
                                           'start_times': self.preheat.times})
    def _handle_bed_map(self, web_request):
        # One map with its heights, for the touchscreen
        bed = web_request.get_float('bed')
        for m in self.maps:
            if abs(m['bed'] - bed) <= .5 and m.get('plate', '') == self._plate():
                mesh = self.bed_mesh.get_mesh()
                web_request.send({
                    'bed': m['bed'], 'time': m['time'], 'checks': m['uses'],
                    'kept': bool(m.get('kept')), 'points': m['points'],
                    'in_use': mesh is not None and self.used[0] is mesh
                    and self.used[1] is m})
                return
        raise web_request.error("There is no bed map for %.0f C" % (bed,))
    def _plate(self):
        # Room for a name for each build plate
        return ''
    def _find_map(self, target):
        near = [m for m in self.maps if m.get('plate', '') == self._plate()
                and abs(m['bed'] - target) <= MAP_REACH]
        return min(near, key=lambda m: abs(m['bed'] - target), default=None)
    cmd_PRINT_START_MAPS_help = ("Show the stored bed maps, or delete them:"
                                 " DELETE=55 or DELETE=ALL")
    def cmd_PRINT_START_MAPS(self, gcmd):
        which = gcmd.get('DELETE', None)
        if which is not None:
            if which.upper() == 'ALL':
                keep = []
            else:
                bed = gcmd.get_float('DELETE')
                plate = gcmd.get('PLATE', '')
                keep = [m for m in self.maps if abs(m['bed'] - bed) > .5
                        or m.get('plate', '') != plate]
                if len(keep) == len(self.maps):
                    raise gcmd.error("There is no bed map for %.0f C" % (bed,))
            self.maps = keep
            if not self._save_maps():
                raise gcmd.error("The change could not be saved. The maps come"
                                 " back at the next restart.")
        gcmd.respond_info("\n".join(
            ["Stored bed maps: %d" % (len(self.maps),)]
            + ["%.0f C, %s, %d quick checks%s" % (
                m['bed'], time.strftime("%d %b %H:%M", time.localtime(m['time'])),
                m['uses'], ", made by hand" if m.get('kept') else "")
               for m in self.maps]))
    def _why_full(self, target):
        old = self._find_map(target)
        if not self.maps:
            return "there is no stored bed map yet"
        if old is None:
            return "there is no bed map near %.0f C yet" % (target,)
        try:
            if old['settings'] != self._map_settings():
                return "the scan area has changed"
            days, prints = self.full_after_days, self.full_after_prints
            if old.get('kept'):
                days, prints = self.kept_days, self.kept_prints
            if old['uses'] >= prints:
                return "it is time for one, after %d quick checks" % (
                    old['uses'],)
            age = time.time() - old['time']
            if age > days * 86400. or age < -3600.:
                return "the stored bed map is too old"
            shape = [len(old['points'])] + [len(r) for r in old['points']]
            if shape != [old['settings'][3]] + (
                    [old['settings'][2]] * old['settings'][3]):
                return "the saved scan is damaged"
        except (KeyError, TypeError, IndexError):
            return "the saved scan is damaged"
        return ''
    def cmd_scan(self, gcmd):
        base = self.base['BED_MESH_CALIBRATE_BASE']
        self.used = (None, None)
        if not self.scan_next:
            base(gcmd)
            if not self.shape.active and not self._printing():
                self._store_by_hand(gcmd)
            return
        self.scan_next = False
        target = self._bed_target()
        area, self.reader = self._print_area(), None
        if self.active['bed_scan'] in ('quick', 'area'):
            reason = self._why_full(target)
            if not reason:
                self._name_step('scan', QUICK_TITLE)
                self.preheat.quick_scan('area' if area else 'quick')
                try:
                    reason = self._quick_scan(gcmd, self._find_map(target),
                                              area)
                except Exception as e:
                    if self.printer.is_shutdown():
                        raise
                    logging.exception("print_start: quick check failed")
                    self._restart_sensor(e)
                    reason = "the quick check didn't work (%s)" % (e,)
                if not reason:
                    return
            self.preheat.full_scan()
            gcmd.respond_info("Full bed scan: %s." % (reason,))
        self._name_step('scan', 'Full bed scan')
        self.last_scan = 'full'
        self._scan_and_heat(base, gcmd)
        self._keep_map(target)
    def _store_by_hand(self, gcmd):
        # A scan outside a print, from the screen, Mainsail or the console
        bed = self._status('heater_bed')
        why = ''
        if not bed['target']:
            why = "The bed heater was off"
        elif abs(bed['temperature'] - bed['target']) > SETTLED_WITHIN:
            why = "The bed was not at its temperature yet"
        elif not self._status('quad_gantry_level').get('applied'):
            why = "The bed was not levelled"
        elif not self._is_whole():
            why = "The scan was only a part of the bed"
        elif not self._keep_map(bed['target'], True):
            why = "The map could not be saved"
        self.last_map = {'bed': round(bed['target'] or bed['temperature']),
                         'stored': not why, 'why': why, 'time': time.time()}
        gcmd.respond_info("Bed map for %.0f C stored" % (bed['target'],)
                          if not why else "Bed map not stored: %s" % (why,))
    def _is_whole(self):
        params = self.bed_mesh.get_mesh().get_mesh_params()
        low, high, across, along = self._map_settings()
        # The scan's own ends differ a little from the configured ones
        return (params['x_count'] >= across and params['y_count'] >= along
                and abs(params['min_x'] - low[0]) < 5.
                and abs(params['max_x'] - high[0]) < 5.
                and abs(params['min_y'] - low[1]) < 5.
                and abs(params['max_y'] - high[1]) < 5.)
    # Warming T0 while the last part of the bed is scanned
    def _t0_is_first(self):
        first = self._status('gcode_macro _FIRST_HEAD')
        tool = int(first.get('tool', -1))
        if tool < 0 or int(first.get('temp', 0) or 0) < SCAN_TEMP:
            return False
        return self._head_order(first)[tool] == '0'
    def _scan_and_heat(self, base, gcmd):
        heater = self.toolhead.get_extruder().get_heater()
        before = heater.get_status(self.reactor.monotonic())['target']
        if (self.active['t0_heat'] != 'during' or not self._t0_is_first()
            or self.toolhead.get_extruder().get_name() != 'extruder'
            or not 0. < before < SCAN_TEMP):
            return base(gcmd)
        low, high = [p[1] for p in self._map_settings()[:2]]
        seen = {'near': False}
        def check(eventtime):
            # The scan goes from the front to the back of the bed
            position = self._status('motion_report').get('live_position')
            if position is None:
                return self.reactor.NEVER
            y = position[1]
            done = (y - low) / (high - low)
            target = heater.get_status(eventtime)['target']
            if done < .1:
                seen['near'] = True
                if target == SCAN_TEMP:
                    # Sovol's scan has started again after a sensor error
                    heater.set_temp(before)
            elif seen['near'] and done >= SCAN_HEAT_FROM and target == before:
                heater.set_temp(SCAN_TEMP)
            return eventtime + .5
        timer = self.reactor.register_timer(check, self.reactor.NOW)
        try:
            base(gcmd)
        except Exception:
            if heater.get_status(self.reactor.monotonic())['target']:
                heater.set_temp(before)
            raise
        finally:
            self.reactor.unregister_timer(timer)
    def _restart_sensor(self, error):
        # As Sovol's own scan does before it tries again
        try:
            probe = self.mesh_module.probe
            if probe.is_retryable_eddy_error(error):
                probe.reinitialize_eddy_probe(self.printer)
        except Exception:
            logging.exception("print_start: sensor not restarted")
    def _keep_map(self, target, kept=False):
        # A print's own scan stays kept if it takes the place of a kept map
        kept = kept or any(m.get('kept') and self._is_same(m, target)
                           for m in self.maps)
        mesh = self.bed_mesh.get_mesh()
        try:
            params = dict(mesh.get_mesh_params())
            new = {
                'points': [[round(z, 5) for z in row]
                           for row in mesh.get_probed_matrix()],
                'params': params, 'kept': kept,
                'settings': json.loads(json.dumps(self._map_settings())),
                'bed': target, 'settled': round(self._settled()),
                'time': time.time(), 'uses': 0, 'plate': self._plate()}
            self._forget_same(target)
            self.maps.append(new)
            by_time = sorted(self.maps, key=lambda m: m['time'])
            self.maps = ([m for m in by_time if not m.get('kept')][-MOST_MAPS:]
                         + [m for m in by_time if m.get('kept')][-MOST_KEPT:])
            self.used = (mesh, new)
            return self._save_maps()
        except Exception:
            # The scan itself is fine, so the print goes on
            logging.exception("print_start: can't keep the bed scan")
            self._forget_same(target)
            self._list_maps()
            return False
    def _is_same(self, m, target):
        return (m.get('plate', '') == self._plate()
                and abs(m['bed'] - target) <= SAME_TEMP)
    def _forget_same(self, target):
        self.maps = [m for m in self.maps if not self._is_same(m, target)]
    # The print area
    def _read_area(self):
        # The answer is only needed after the levelling, a minute or more later
        try:
            path = self.printer.lookup_object('virtual_sdcard').file_path()
            answer = tempfile.TemporaryFile()
            self.reader = subprocess.Popen(
                [sys.executable, '-I', '-c', AREA_READER, path], stdout=answer,
                stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL), answer
        except Exception:
            logging.exception("print_start: can't read the print area")
    def _print_area(self):
        if self.reader is None:
            return None
        program, answer = self.reader
        try:
            if program.poll() is None:
                program.kill()
                logging.info("print_start: the print area took too long to read")
                return None
            answer.seek(0)
            ends = [float(v) for v in answer.read().split()]
            if len(ends) != 4 or not all(math.isfinite(v) for v in ends):
                logging.info("print_start: no print area in this file")
                return None
            return ends
        except Exception:
            logging.exception("print_start: can't read the print area")
            return None
        finally:
            answer.close()
    def _area_params(self, area, old):
        # The part of the stored map to scan, and with how many points
        params, count = old['params'], old['settings'][2:4]
        ends, points = [], []
        for i, axis in enumerate('xy'):
            first, last = params['min_' + axis], params['max_' + axis]
            low = max(first, area[i] - AREA_MARGIN)
            high = min(last, area[i + 2] + AREA_MARGIN)
            if high - low < AREA_LEAST:
                low = max(first, min(last - AREA_LEAST,
                                     (low + high - AREA_LEAST) / 2.))
                high = low + AREA_LEAST
            most = self.quick_lines if i else count[0]
            share = (high - low) / (last - first)
            ends.append((low, high))
            points.append(max(4, min(most, math.ceil(share * (most - 1)) + 1)))
        return {'MESH_MIN': "%.2f,%.2f" % (ends[0][0], ends[1][0]),
                'MESH_MAX': "%.2f,%.2f" % (ends[0][1], ends[1][1]),
                'PROBE_COUNT': "%d,%d" % tuple(points)}
    def _quick_scan(self, gcmd, old, area=None):
        bmc = self.bed_mesh.bmc
        params = dict(gcmd.get_command_parameters())
        count = "%d,%d" % (old['settings'][2], self.quick_lines)
        params.update(PROBE_COUNT=count, METHOD='rapid_scan')
        if area is not None:
            params.update(self._area_params(area, old))
            logging.info("print_start: quick check from %s to %s",
                         params['MESH_MIN'], params['MESH_MAX'])
        quick = self.gcode.create_gcode_command(
            'BED_MESH_CALIBRATE', 'BED_MESH_CALIBRATE', params)
        self.bed_mesh.set_mesh(None)
        # Without a name, the result isn't kept as a profile
        bmc._profile_name = None
        try:
            bmc.update_config(quick)
            bmc.probe_mgr.start_probe(quick)
        finally:
            bmc.update_config(gcmd)
        mesh = self.bed_mesh.get_mesh()
        new = dict(mesh.get_mesh_params(), points=mesh.get_probed_matrix())
        self.bed_mesh.set_mesh(None)
        worst, tilt, rows = compare(
            dict(old['params'], points=old['points']), new)
        logging.info("print_start: quick check, largest difference %.3f mm,"
                     " tilt %.3f mm", worst, tilt)
        if not worst <= self.max_difference:
            return "the heights differ by %.2f mm from the stored map" % (worst,)
        if not tilt <= .15:
            return "the bed is tilted by %.2f mm compared to the stored map" % (
                tilt,)
        full = self.mesh_module.ZMesh(dict(old['params']), 'default')
        full.expand_mesh = bmc.expand_mesh
        full.expand_min, full.expand_max = bmc.expand_min, bmc.expand_max
        full.build_mesh(rows)
        self.bed_mesh.set_mesh(full)
        bmc._profile_name = 'default'
        self.bed_mesh.save_profile('default')
        self.used = (full, old)
        old['uses'] += 1
        self._save_maps()
        self.last_scan = 'quick'
        gcmd.respond_info("Quick bed check%s: OK, within %.3f mm of the stored"
                          " scan" % (" of the print area" if area else "", worst))
        return ''
    def get_status(self, eventtime):
        return {'bed_shape': self.shape.get_shape(eventtime),
                'bed_shape_times': self.shape.time_list,
                'on': self.ready, 'options': self.options, 'stage': self.stage,
                'maps': self.map_list, 'last_map': self.last_map,
                # Empty until the steps of this print are known
                'steps': [dict(st) for st in self.steps if self.planned],
                'failed': list(self.failed), 't0_flows': self.last_checks.get(0),
                'before_layer_1': self._is_before_layer_1(),
                'last_scan': self.last_scan,
                'purge': [self._purge_length(i) for i in range(7)]}

# Seconds, as measured on the printer, until they are learned: what is left of the homing
# when its last part begins (known height or not), one purge with its head change, the
# homing before the scan, and each kind of scan
START_TIMES = {'home_known': 15., 'home_unknown': 38., 'turn': 17., 'home_again': 9.,
               'area': 8., 'quick': 17., 'full': 38.}
TO_WIPER = 3.            # from the begin of a turn until the nozzle must be hot
READY_EARLY = 2.

class Preheat:
    # Heats each nozzle so that it is ready just when the print start needs it. Without
    # this, or if something here fails, each step still waits for its own heat.
    def __init__(self, owner):
        self.owner, self.printer = owner, owner.printer
        self.reactor = owner.reactor
        self.times = dict(START_TIMES)
        self.timer = None
        self.raised = {}        # head: the target that it had before
        self.forget()
    def forget(self):
        self.part = None        # homing, purging, height or scanning
        self.plan = []          # [head, temperature, seconds after the one before]
        self.at = self.began = None
        self.known = self.kind = self.turn_began = self.looked = None
        self.cold = 0.          # seconds that this purge waited for its heat
        self.took = []          # seconds for each purge without that
    def read_times(self, saved):
        for name in START_TIMES:
            seconds = (saved or {}).get(name)
            if isinstance(seconds, (int, float)) and 1. <= seconds <= 180.:
                self.times[name] = float(seconds)
    def learn(self, name, seconds):
        # Half way to the new one, and never far from what was measured
        usual = START_TIMES[name]
        seconds = min(3. * usual, max(usual / 3., seconds))
        self.times[name] = round((self.times[name] + seconds) / 2., 1)
    def found(self):
        # heat_in_time, which knows how long each toolhead takes
        known = self.printer.lookup_object('heat_in_time', None)
        return known if (hasattr(known, 'heads') and hasattr(sys.modules.get(
            known.__class__.__module__), 'heat_time')) else None
    def usable(self):
        o = self.owner
        return (o.ready and o.active.get('heat_start') == 'on' and o._printing()
                and self.found() is not None and not o._is_copying())
    def begin(self, part):
        self.part, self.began = part, self.reactor.monotonic()
        if self.timer is None:
            self.timer = self.reactor.register_timer(self.check, self.reactor.NOW)
    def check(self, eventtime):
        try:
            # T0 is warm during the whole start. If not, all heaters have been switched off
            if (self.part is not None and not self.printer.is_shutdown()
                and self.heater(0).target_temp > 0. and self.owner.planned and self.owner._printing()):
                getattr(self, 'follow_' + self.part)(eventtime)
                return eventtime + .5
        except Exception:
            # Each step still waits for its own heat
            logging.exception("print_start: preheat")
        self.forget()
        timer, self.timer = self.timer, None
        self.reactor.unregister_timer(timer)
        return self.reactor.NEVER
    def heater(self, head):
        return self.printer.lookup_object('heaters').lookup_heater(
            'extruder' if not head else 'Nozzle_%d' % (head,))
    def heat(self, head, temp, seconds):
        # Full heat as soon as it takes as long as the time that is left
        heater, known = self.heater(head), self.found()
        now, target = heater.get_temp(self.reactor.monotonic())
        if target >= temp:
            return
        takes = (sys.modules[known.__class__.__module__].heat_time(head, now, temp)
                 * known.heads[head].factor)
        if seconds <= takes + READY_EARLY:
            self.raised.setdefault(head, target)
            heater.set_temp(temp)
    def step(self, name):
        if self.part is None and name != 'height':
            return
        if name == 'bed':
            # From here on T0 gets its heat from START_PRINT
            self.forget()
        elif name == 'height':
            self.forget()
            self.raised = {}
            if self.usable() and not self.owner._optimised():
                self.begin('height')
    # The homing. The heads and temperatures come from the file while it runs
    def homing(self):
        self.forget()
        self.raised = {}
        if self.usable() and not self.owner._optimised():
            known = self.owner._status('quick_home').get('known') or ''
            self.known = 'home_known' if 'z' in known else 'home_unknown'
            self.begin('homing')
    def follow_homing(self, eventtime):
        if self.at is None:
            if self.owner._status('quick_home').get('homing') != 'z':
                return
            self.at = eventtime
        left = self.times[self.known] - (eventtime - self.at)
        if (self.owner.active['purge_time'] != 'start'
            or not self.owner._early_heads()):
            self.heat(0, T0_OVER_BED, left)
            return
        heads = self.owner._heads_to_purge()
        if heads and not isinstance(heads, str):
            self.heat(heads[0][0], heads[0][1], left + TO_WIPER)
    def homed(self):
        if self.part == 'homing':
            if self.at is not None:
                self.learn(self.known, self.reactor.monotonic() - self.at)
            self.forget()
    # The purges one after another, and T0 at the end
    def purging(self, plan):
        self.forget()
        if not self.usable() or self.owner._optimised():
            return False
        self.plan, self.at = plan, 0
        self.turn_began = self.looked = self.reactor.monotonic()
        self.begin('purging')
        return True
    def turn(self, number):
        if self.part != 'purging':
            return
        now = self.reactor.monotonic()
        if number:
            self.took.append(now - self.turn_began - self.cold)
        if number == len(self.plan) - 1:
            # A head that purges again takes longer, so not the longest
            self.learn('turn', min(self.took))
        self.at, self.turn_began, self.looked, self.cold = number, now, now, 0.
    def follow_purging(self, eventtime):
        gone = eventtime - self.turn_began
        now, target = self.heater(self.plan[self.at][0]).get_temp(eventtime)
        if gone > TO_WIPER and now < target - 3.:
            self.cold += eventtime - self.looked
        self.looked = eventtime
        each = min(self.took or [self.times['turn']])
        left = max(0., each - gone + self.cold)
        for i in range(self.at + 1, len(self.plan)):
            head, temp = self.plan[i]
            # T0 is at the wiper at once
            self.heat(head, temp, left + (TO_WIPER if head else 0.)
                      + each * (i - self.at - 1))
    # The scan, and the short homing before it
    def first_head(self):
        # The head that prints first, as (head, temperature). Not for a head that has
        # failed: the print pauses for it
        first = self.owner._status('gcode_macro _FIRST_HEAD')
        tool, temp = int(first.get('tool', -1)), int(first.get('temp', 0) or 0)
        if not 0 <= tool <= 6 or not 170 <= temp <= 300:
            return None
        head = int(self.owner._head_order(first)[tool])
        return None if head in self.owner.failed else (head, temp)
    def scan_kind(self):
        o = self.owner
        quick = (o.active['bed_scan'] in ('quick', 'area')
                 and not o._why_full(o._bed_target()))
        return o.active['bed_scan'] if quick else 'full'
    def follow_height(self, eventtime):
        if self.at is None:
            if not self.owner._status('quick_home').get('homing'):
                return
            self.at, self.kind = eventtime, self.scan_kind()
        first = self.first_head()
        if first is not None and first[0]:
            self.heat(first[0], first[1], self.times[self.kind] + TO_WIPER
                      + max(0., self.times['home_again'] - (eventtime - self.at)))
    def scanning(self):
        if self.part == 'height' and self.at is not None:
            self.learn('home_again', self.reactor.monotonic() - self.at)
        self.forget()
        if self.usable() and not self.owner._optimised():
            self.kind = self.scan_kind()
            self.begin('scanning')
    def quick_scan(self, kind):
        # An area that can't be read from the file gets the normal quick check
        if self.part == 'scanning':
            self.kind = kind
    def full_scan(self):
        # The quick check was not enough, so there is a full scan to go
        if self.part != 'scanning':
            return
        first = self.first_head()
        for head in (0, first[0] if first else 0):
            if head in self.raised:
                heater = self.heater(head)
                # Over the bed, T0 was raised to SCAN_TEMP and not more
                if heater.target_temp == (first[1] if head else SCAN_TEMP):
                    heater.set_temp(self.raised.pop(head))
        self.kind = 'full'
        self.began = self.reactor.monotonic()
    def follow_scanning(self, eventtime):
        first = self.first_head()
        if first is None:
            return
        left = max(0., self.times[self.kind] - (eventtime - self.began))
        if first[0]:
            self.heat(first[0], first[1], left + TO_WIPER)
        elif (self.kind != 'full' and self.owner.active['t0_heat'] == 'during'
              and 0. < self.heater(0).target_temp < SCAN_TEMP):
            # _scan_and_heat does this in a full scan, where it sees the place
            self.heat(0, SCAN_TEMP, left)
    def scanned(self):
        if self.part == 'scanning':
            self.learn(self.kind, self.reactor.monotonic() - self.began)
        self.forget()

class BedShape:
    # Levels and scans the bed at one or more temperatures. It holds the queue of
    # commands, so nothing else moves meanwhile. Stop comes through a web call.
    def __init__(self, owner, config):
        self.owner = owner
        self.printer, self.reactor = owner.printer, owner.reactor
        self.gcode = owner.gcode
        self.settle = config.getfloat('shape_settle', 120., minval=0.,
                                      maxval=1800.)
        self.times = dict(SHAPE_TIMES)
        self._list_times()
        self.active = self.stopping = False
        self.temps, self.results = [], []
        self.at, self.temp, self.stage = 0, None, ''
        self.warming = False    # the bed heats while the printer homes
        self.ended = self.problem = self.time = None
        self.plan = []          # what is still to do: [stage, seconds]
        self.began = self.stage_began = 0.
        for name in ('BED_SHAPE', 'BED_SHAPE_STOP'):
            self.gcode.register_command(name, getattr(self, 'cmd_' + name),
                                        desc=getattr(self, 'cmd_%s_help' % name))
        self.printer.lookup_object('webhooks').register_endpoint(
            'print_start/bed_shape_stop', self._handle_stop)
    def read_times(self, saved):
        for name in SHAPE_TIMES:
            seconds = (saved or {}).get(name)
            if isinstance(seconds, (int, float)) and 1. <= seconds <= 600.:
                self.times[name] = float(seconds)
        self._list_times()
    def _list_times(self):
        self.time_list = {k: round(v) for k, v in self.times.items()}
        self.time_list.update(settle=round(self.settle), heat_per_degree=round(
            self._heat_time(55., 65.) / 9., 1))
    @staticmethod
    def _heat_time(now, target):
        # Seconds for the bed to heat or cool, to 1 C from the target
        seconds, warmer = 0., now < target
        while abs(target - now) > SHAPE_NEAR and seconds < 7200.:
            rate = -LOSS_RATE * max(now - ROOM, 1.)
            if warmer:
                rate = max(HEAT_RATE + rate, .05)
            step = max(-1., min(1., target - now))
            seconds += abs(step / rate)
            now += step
        return seconds
    # What the screen shows
    def _left(self, eventtime):
        if not self.plan:
            return 0.
        now = max(3., self.plan[0][1] - (eventtime - self.stage_began))
        return now + sum(p[1] for p in self.plan[1:])
    def get_shape(self, eventtime):
        left = self._left(eventtime) if self.active else 0.
        gone = max(eventtime - self.began, 1.)
        return {'active': self.active, 'stopping': self.stopping,
                'temps': list(self.temps), 'at': self.at, 'temp': self.temp,
                'stage': self.stage, 'warming': self.warming,
                'seconds_left': int(left),
                'share': round(gone / (gone + left), 3) if self.active else 0.,
                'results': [dict(r) for r in self.results],
                'ended': self.ended, 'problem': self.problem, 'time': self.time}
    def _next(self, stage):
        # The steps before this one are done
        while self.plan and self.plan[0][0] != stage:
            self.plan.pop(0)
        self.stage, self.stage_began = stage, self.reactor.monotonic()
    def _finished(self, stage):
        # How long it took is the estimate for the next time
        took = self.reactor.monotonic() - self.stage_began
        self.times[stage] = round(took, 1)
        for part in self.plan[1:]:
            if part[0] == stage:
                part[1] = took
        self._list_times()
    # Stop
    cmd_BED_SHAPE_STOP_help = "Ends BED_SHAPE. The maps that are ready stay"
    def cmd_BED_SHAPE_STOP(self, gcmd):
        # In the queue this comes after the run. The web call does not wait
        if not self._stop():
            gcmd.respond_info("BED_SHAPE is not running")
    def _handle_stop(self, web_request):
        web_request.send({'stopping': self._stop()})
    def _stop(self):
        self.stopping = self.active
        return self.active
    def _check(self):
        if self.stopping:
            raise self.gcode.error(STOP_TEXT)
        if self.printer.is_shutdown():
            raise self.gcode.error("The printer has stopped")
    def _wait(self, seconds):
        # As Sovol's own waits for a temperature do
        self._check()
        self.owner.toolhead.get_last_move_time()
        self.reactor.pause(self.reactor.monotonic() + seconds)
        self._check()
    def _heat_bed(self, target):
        bed = self.owner._status('heater_bed')['temperature']
        limit = self.reactor.monotonic() + 600. + (
            3. * self._heat_time(bed, target))
        self.owner._run("M140 S%.0f" % (target,))
        self.owner._note_bed(self.reactor.monotonic())
        while True:
            state = self.owner._status('heater_bed')
            if abs(state['temperature'] - target) <= SHAPE_NEAR:
                return
            if abs(state['target'] - target) > .5:
                raise self.gcode.error("The bed heater was switched off")
            if self.reactor.monotonic() > limit:
                raise self.gcode.error("The bed did not get to %.0f C" % target)
            self._wait(.5)
    def _heat_t0(self):
        # Before the touch, so that Stop also works in this wait
        self.owner._run("M104 S%.0f T0 MAP=0" % (TOUCH_TEMP,))
        limit = self.reactor.monotonic() + 180.
        while self.owner._status('extruder')['temperature'] < TOUCH_TEMP - 3.:
            if self.reactor.monotonic() > limit:
                raise self.gcode.error("T0 did not get warm")
            self._wait(.5)
    # The run
    def _why_not(self):
        status = self.owner._status
        state = status('print_stats').get('state')
        if state in ('printing', 'paused'):
            return "a print is %s" % (state,)
        feeder = status('auxiliary_feed')
        if feeder.get('loading') or feeder.get('unloading'):
            return "filament is being loaded or unloaded"
        for name in ('head_torture_test', 'head_limit_test', 'speed_limit_test',
                     'test_run'):
            if status(name).get('running'):
                return "a test is running"
        if (status('nozzle_fans').get('testing')
            or status('vibration_test').get('state') == 'measuring'):
            return "a test is running"
        if status('bed_check').get('state', 'idle') != 'idle':
            return "the bed check is at work"
        return None
    cmd_BED_SHAPE_help = ("Level and scan the empty bed at one or more"
                          " temperatures: TEMPS=45,50,55 LEVEL=1 SCAN=1")
    def cmd_BED_SHAPE(self, gcmd):
        try:
            temps = sorted(set(int(t) for t in gcmd.get('TEMPS').split(',')))
        except ValueError:
            raise gcmd.error("TEMPS needs whole numbers, for example 45,50,55")
        level = gcmd.get_int('LEVEL', 1, minval=0, maxval=1)
        scan = gcmd.get_int('SCAN', 1, minval=0, maxval=1)
        if temps != [0] and not all(
                SHAPE_TEMPS[0] <= t <= SHAPE_TEMPS[1] for t in temps):
            raise gcmd.error("TEMPS goes from %d to %d C. TEMPS=0 leaves the bed"
                             " as it is" % SHAPE_TEMPS)
        if not level and not scan:
            raise gcmd.error("Choose LEVEL=1 or SCAN=1")
        if not self.owner.ready:
            raise gcmd.error("print_start is off, see klippy.log")
        reason = self._why_not()
        if reason is not None:
            raise gcmd.error("The bed can't be measured now: %s" % (reason,))
        self._make_plan(temps, level, scan)
        self.active, self.stopping = True, False
        self.temps, self.results = temps, []
        self.ended = self.problem = self.time = None
        self.began = self.reactor.monotonic()
        if len(temps) > 1:
            gcmd.respond_info("Bed shape at %s C, about %d minutes" % (
                ", ".join(str(t) for t in temps),
                math.ceil(self._left(self.began) / 60.)))
        before = self.owner._status('heater_bed')['target']
        self.corner = self.owner._status('toolhead')['square_corner_velocity']
        mesh, used = self.owner.bed_mesh.get_mesh(), self.owner.used
        toolhead = self.owner.toolhead
        move, own = toolhead.manual_move, 'manual_move' in vars(toolhead)
        def checked_move(*args, **kwargs):
            # Levelling, touching and scanning go through here for each point
            self._check()
            return move(*args, **kwargs)
        toolhead.manual_move = checked_move
        try:
            self._go(gcmd, temps, level, scan)
            self.ended = 'done'
        except Exception as e:
            if self.printer.is_shutdown():
                raise
            self.ended = 'stopped' if self.stopping else 'failed'
            if self.ended == 'failed':
                logging.exception("print_start: BED_SHAPE")
                self.problem = str(e).strip().split('\n')[0]
                self._result(None, None, self.problem)
        finally:
            del toolhead.manual_move
            if own:
                toolhead.manual_move = move
            self.active = self.stopping = self.warming = False
            self.stage, self.plan, self.time = '', [], time.time()
            if not self.printer.is_shutdown():
                self._tidy(len(temps) > 1, mesh, used, before)
        if self.ended == 'failed':
            raise gcmd.error("Bed shape: %s. Maps that were ready are kept"
                             % (self.problem.rstrip('.'),))
        gcmd.respond_info("Bed shape: %s, %d of %d temperatures" % (
            self.ended, len([r for r in self.results if r['ok']]), len(temps)))
    def _make_plan(self, temps, level, scan):
        now = self.owner._status('heater_bed')['temperature']
        self.plan = [['home', self.times['home']]]
        for i, temp in enumerate(temps):
            if temp:
                heat = self._heat_time(now, temp)
                if not i:
                    # This one starts together with homing
                    heat = max(heat - self.times['home'], 0.)
                    settle = self._settle_left(temp)
                    if settle < self.settle:
                        # Already hot: this time goes on while it homes
                        settle = max(settle - self.times['home'], 0.)
                self.plan += [['heat', heat + 5.],
                              ['settle', self.settle if i else settle]]
                now = temp
            if level:
                self.plan.append(['level', self.times['level']])
            if scan and not i:
                self.plan.append(['height', self.times['height']])
            if scan:
                self.plan.append(['scan', self.times['scan']])
    def _settle_left(self, temp):
        # The time counts from when the bed got to this temperature, also if that
        # was before this run
        self.owner._note_bed(self.reactor.monotonic())
        if abs(self.owner.bed_for - temp) > .5:
            return self.settle
        return max(self.settle - self.owner._settled(), 0.)
    def _result(self, level, height, problem=''):
        self.results.append({'bed': self.temp, 'level': level, 'range': height,
                             'ok': not problem, 'problem': problem})
    def _go(self, gcmd, temps, level, scan):
        run = self.owner._run
        self.at, self.temp = 0, temps[0]
        self._next('home')
        if temps[0]:
            # The bed needs longer than homing does, so both start now
            run("M140 S%.0f" % (temps[0],))
            self.warming = True
        run("_T_INNER T=0 MAP=0")
        if self.owner._status('toolhead')['homed_axes'] != 'xyz':
            run("G28")
        self._finished('home')
        self.warming = False
        for i, temp in enumerate(temps):
            self.at, self.temp = i, temp
            self._check()
            if temp:
                self._next('heat')
                # What is really left, now that homing is over
                self.plan[0][1] = 5. + self._heat_time(
                    self.owner._status('heater_bed')['temperature'], temp)
                run("G90\nG1 Z%.0f F900" % (SHAPE_HEIGHT,))
                self._heat_bed(temp)
                self._next('settle')
                self.plan[0][1] = self._settle_left(temp)
                while self._settle_left(temp) > 0.:
                    if abs(self.owner._bed_target() - temp) > .5:
                        raise self.gcode.error("The bed heater was switched off")
                    self._wait(.5)
            spread = height = None
            if level:
                self._next('level')
                run("QUAD_GANTRY_LEVEL")
                self._finished('level')
                spread = getattr(getattr(self.printer.lookup_object(
                    'quad_gantry_level'), 'retry_helper', None), 'previous', None)
            if scan:
                if not i:
                    # The heights are only compared after taking out height and
                    # tilt, so one touch is enough for all temperatures
                    self._next('height')
                    self._heat_t0()
                    run("Z_OFFSET_CALIBRATION METHOD=force_overlay EXTRUDER_TEMP"
                        "=%.0f BED_TEMP=%.0f" % (TOUCH_TEMP, temp or
                                                 self.owner._bed_target()))
                    run("M104 S0 T0 MAP=0\nSET_GCODE_VARIABLE MACRO=_global_var"
                        " VARIABLE=has_z_offset_calibrated VALUE=True")
                    self._finished('height')
                    self._check()
                self._next('scan')
                self._scan(len(temps) > 1)
                self._finished('scan')
                rows = self.owner.bed_mesh.get_mesh().get_probed_matrix()
                height = round(max(map(max, rows)) - min(map(min, rows)), 3)
                if not temp:
                    self.owner._store_by_hand(gcmd)
                elif not self.owner._keep_map(float(temp), True):
                    raise self.gcode.error("The map could not be saved")
            self._result(None if spread is None else round(spread, 3), height)
    def _scan(self, several):
        mesh = self.owner.bed_mesh
        if several:
            # The shape in use stays the one from before
            keep = mesh.save_profile
            mesh.save_profile = lambda name: None
        try:
            self.owner._run("BED_MESH_CALIBRATE")
        finally:
            if several:
                mesh.save_profile = keep
    def _tidy(self, several, mesh, used, before):
        # Each part on its own, so that one failure doesn't leave a heater on
        run = self.owner._run
        target = before if self.ended == 'done' else 0.
        def put_back():
            if several or self.owner.bed_mesh.get_mesh() is None:
                self.owner.bed_mesh.set_mesh(mesh)
                self.owner.used = used
        def lift():
            state = self.owner._status('toolhead')
            if 'z' in state['homed_axes'] and state['position'][2] < SHAPE_HEIGHT:
                run("G90\nG1 Z%.0f F900" % (SHAPE_HEIGHT,))
        for part in (
                lambda: run("M104 S0 T0 MAP=0\nM140 S%.0f" % (target,)),
                lambda: run("SET_GCODE_VARIABLE MACRO=_global_var VARIABLE="
                            "has_z_offset_calibrated VALUE=False"),
                put_back, lift, self.owner._save_maps,
                lambda: run("SET_VELOCITY_LIMIT SQUARE_CORNER_VELOCITY=%.3f"
                            " ACCEL=10000 ACCEL_TO_DECEL=2500" % (self.corner,))):
            try:
                part()
            except Exception:
                logging.exception("print_start: after BED_SHAPE")

def load_config(config):
    return PrintStart(config)

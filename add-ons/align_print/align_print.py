# Alignment print for the Sovol M1D: a small print, made by the printer, that shows if the
# toolheads line up.
#
# ALIGN_PRINT writes a print file and starts it like any other print, so pause, cancel, the
# bed scan and the checks work as usual. Toolhead 0 prints one half of each scale, the other
# toolhead the other half. The lines of toolhead 0 are 0.05 mm further apart, so only one
# pair of lines meets exactly, and its place shows the difference between the toolheads.
# After the print, ALIGN_PHOTO reads the lines from a photo that a phone sent to this
# printer (align_read.py does it, in a program of its own). Without a phone, ALIGN_LINES
# takes the lines that match. ALIGN_APPLY corrects the offsets: only this command changes
# something. ALIGN_UNDO puts the old offsets back.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if the
# configuration has an [align_print] section (see align_print.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, math, os, subprocess, sys, time

FILE = 'm1d-alignment-test.gcode'
PHOTO = 'm1d-alignment-photo.jpg'       # in the folder of the print files
READ_TIME = 120.                        # seconds for one photo, at most
HEIGHT_1, HEIGHT, LAYERS = .24, .2, 3
FILAMENT = math.pi * 1.75**2 / 4.
RETRACT = 1.
TRAVEL_Z = 1.6                  # over the patches, 0.64 mm high
# The scales. A line is one loop: down and up again, two lines side by side
STEP = .05                      # mm of difference for each line
LINES = 6                       # to each side of the middle
PITCH = 2.                      # of T1 to T6. T0: PITCH + STEP
WIDTH = .45
GAP = .15                       # half of the free space between both halves
LONG = 7.                       # from the joint to the back of a comb
TICKS = {0: 3., -3: 1.5, 3: 1.5, -6: 1.5, 6: 1.5}
# The plate. All of it is where T0 and T1 to T6 both reach, away from the corners of the bed
# and from the place beside the bed where T0 waits
CENTRE_X, FRONT = 185., 130.
PATCH, PATCH_GAP = (22., 14.), 2.
CELL, CELL_GAP, COLUMNS = (61., 28.), 6., 3
STROKES = {'1': ((1, 4, 1, 0),), '2': ((0, 4, 2, 4, 2, 2, 0, 2, 0, 0, 2, 0),),
           '3': ((0, 4, 2, 4, 2, 0, 0, 0), (0, 2, 1.8, 2)),
           '4': ((0, 4, 0, 2, 1.8, 2), (2, 4, 2, 0)),
           '5': ((2, 4, 0, 4, 0, 2, 2, 2, 2, 0, 0, 0),),
           '6': ((2, 4, 0, 4, 0, 0, 2, 0, 2, 2, .2, 2),)}
FINE = .03                      # less than this is not a difference that a person can read

def area(width, height):
    return (width - height) * height + math.pi * height**2 / 4.

def spacing(width, height):
    return width - height * (1. - math.pi / 4.)

class Writer:
    # Turns lines into G-code and adds up the time and the filament
    def __init__(self):
        self.out = []
        self.x = self.y = 0.
        self.z = None           # None: high above the bed, after a toolhead change
        self.flow = 1.
        self.accel = 6000.
        self.seconds = self.used = 0.
        self.part = 0           # which toolhead of the list prints
        self.later = None       # (seconds, line): a line that waits for its time
    def add(self, *lines):
        self.out.extend(lines)
    def take(self):
        text = "\n".join(self.out)
        self.out = []
        return text + "\n" if text else ""
    def limit(self, accel):
        self.accel = accel
        self.add("SET_VELOCITY_LIMIT ACCEL=%d" % accel)
    def go(self, x, y, z):
        if self.later is not None and self.seconds >= self.later[0]:
            self.add(self.later[1])
            self.later = None
        far = math.hypot(x - self.x, y - self.y)
        if self.z is not None:
            self.add("G1 E-%.1f F1800" % RETRACT, "G1 Z%.2f F1200" % TRAVEL_Z)
        else:
            self.add("G1 Z10 F1200")
        self.add("G1 X%.3f Y%.3f F18000" % (x, y), "G1 Z%.3f F900" % z)
        if self.z is not None:
            self.add("G1 E%.1f F1800" % RETRACT)
        self.seconds += far / 300. + .35
        self.x, self.y, self.z = x, y, z
    def to(self, x, y, width, height, speed):
        far = math.hypot(x - self.x, y - self.y)
        if far < .005:
            return
        e = far * area(width, height) * self.flow / FILAMENT
        self.used += e
        self.seconds += far / speed + min(speed / self.accel,
                                          math.sqrt(far / self.accel))
        self.add("G1 X%.3f Y%.3f E%.5f F%d" % (x, y, e, speed * 60))
        self.x, self.y = x, y
    def path(self, points, z, width, height, speed):
        self.go(points[0][0], points[0][1], z)
        for x, y in points[1:]:
            self.to(x, y, width, height, speed)

def comb(cx, cy, axis, side, pitch):
    # One half of a scale. axis x: its lines stand along Y and show the difference in X.
    # side -1: T0's half, below or left of the joint. Both halves are drawn in the same
    # direction, so that play in the belts is the same for both. Returns the paths
    s = spacing(WIDTH, HEIGHT_1)
    def at(u, v):
        return (cx + u, cy + side * v) if axis == 'x' else (cx + side * v, cy + u)
    tip = GAP + WIDTH / 2.
    line = [at(-LINES * pitch - pitch, LONG)]
    for i in range(-LINES, LINES + 1):
        u = i * pitch
        line += [at(u - s / 2., LONG), at(u - s / 2., tip), at(u + s / 2., tip),
                 at(u + s / 2., LONG)]
    line.append(at(LINES * pitch + pitch, LONG))
    paths = [line]
    for i, long in sorted(TICKS.items()):
        u = i * pitch
        paths.append([at(u - s / 2., LONG + s), at(u - s / 2., LONG + long),
                      at(u + s / 2., LONG + long), at(u + s / 2., LONG + s)])
    return paths

def layout(heads):
    # Left front corner of each patch, and of the cell with the scales of T1 to T6
    n = len(heads)
    wide = n * PATCH[0] + (n - 1) * PATCH_GAP
    patches = {h: (CENTRE_X - wide / 2. + i * (PATCH[0] + PATCH_GAP), FRONT)
               for i, h in enumerate(heads)}
    cells, others = {}, [h for h in heads if h]
    for i, h in enumerate(others):
        row, col = divmod(i, COLUMNS)
        many = min(COLUMNS, len(others) - row * COLUMNS)
        cells[h] = (CENTRE_X - many * CELL[0] / 2. + col * CELL[0],
                    FRONT + PATCH[1] + CELL_GAP + row * (CELL[1] + CELL_GAP))
    return patches, cells

def patch(w, corner):
    # Three layers in one go: smooth if height and flow are right
    x0, y0 = corner
    x1, y1 = x0 + PATCH[0], y0 + PATCH[1]
    z = 0.
    for layer in range(LAYERS):
        h = HEIGHT if layer else HEIGHT_1
        z = round(z + h, 3)
        s = spacing(WIDTH, h)
        speed = 60. if layer else 30.
        if layer == 1:
            w.limit(5000)
            w.add("M106 S128")
        a = WIDTH / 2.
        w.path([(x0 + a, y0 + a)], z, WIDTH, h, speed)
        for a in (WIDTH / 2., WIDTH / 2. + s):
            for x, y in ((x0 + a, y0 + a), (x1 - a, y0 + a), (x1 - a, y1 - a),
                         (x0 + a, y1 - a), (x0 + a, y0 + a)):
                w.to(x, y, WIDTH, h, speed)
        # The filling at 45 degrees, the other way in the next layer
        a = WIDTH / 2. + s * 1.9
        l, r, f, b = x0 + a, x1 - a, y0 + a, y1 - a
        turn = layer % 2
        across, up = r - l, b - f
        count = int((across + up) / (s * math.sqrt(2.)))
        for i in range(1, count + 1):
            far = i * (across + up) / (count + 1.)
            ends = [(l + max(0., far - up), f + min(up, far)),
                    (l + min(across, far), f + max(0., far - across))]
            if turn:
                ends = [(l + r - x, y) for x, y in ends]
            for x, y in ends if i % 2 else ends[::-1]:
                w.to(x, y, WIDTH, h, speed)

def scales(w, corner, mine):
    # mine: the half of T1 to T6 and the number of the toolhead. Else T0's half
    x, y = corner
    pitch, side = (PITCH, 1) if mine else (PITCH + STEP, -1)
    for cx, cy, axis in ((x + 19.5, y + 14., 'x'), (x + 46., y + 14., 'y')):
        for path in comb(cx, cy, axis, side, pitch):
            w.path(path, HEIGHT_1, WIDTH, HEIGHT_1, 25.)
    if mine:
        for stroke in STROKES[str(mine)]:
            points = [(x + .3 + 1.5 * stroke[i], y + 16. + 1.5 * stroke[i + 1])
                      for i in range(0, len(stroke), 2)]
            w.path(points, HEIGHT_1, WIDTH, HEIGHT_1, 20.)

def build(heads, temps, flows, ks, bed, total=None, ends=None):
    # The print file, in pieces, so that the printer never waits long for one. One toolhead
    # after the other does all of its work: as few changes as possible
    patches, cells = layout(heads)
    w = Writer()
    hot = [temps.get(n, temps[0]) for n in range(7)]
    each = ",".join("%d" % t for t in hot)
    w.add("; generated by M1D Unleashed align_print",
          "; total layer number: 1",
          "; filament: %s" % ",".join("%d" % (h + 1) for h in heads),
          "; nozzle_temperature = %s" % each,
          "; nozzle_temperature_initial_layer = %s" % each,
          "SET_PRINT_STATS_INFO TOTAL_LAYER=1",
          "M140 S%d" % bed, "M190 S%d" % bed, "G28", "START_PRINT", "M400",
          "G90", "G21", "M83", "G91", "G1 Z2 F1800", "M400", "G90")
    yield w.take(), w
    for i, h in enumerate(heads):
        w.part = i + 1
        if i:
            last = heads[i - 1]
            w.add("M400", "M104 S130 T%d MAP=0" % last, "G1 E-1 F1800",
                  "G1 Z10 F1200", "G91", "G1 Z2 F1800", "M400", "G90", "M106 S0")
        w.add("_T_INNER T=%d MAP=0" % h, "M109 S%d T%d MAP=0" % (hot[h], h))
        w.z = None
        w.flow = flows[h]
        w.add("M221 S100", "M106 S0",
              "SET_VELOCITY_LIMIT SQUARE_CORNER_VELOCITY=5",
              "SET_PRESSURE_ADVANCE ADVANCE=%.4f" % ks[h])
        w.limit(2000)
        if i == 0:
            w.add(";LAYER_CHANGE", ";Z:%.3f" % HEIGHT_1,
                  "SET_PRINT_STATS_INFO CURRENT_LAYER=1")
        w.add("G92 E0")
        if i + 1 < len(heads):
            # The next toolhead heats just before its turn. It doesn't wait hot
            heat = "M104 S%d T%d MAP=0" % (hot[heads[i + 1]], heads[i + 1])
            w.later = (ends[i + 1] - HEAT_TIME if ends else 0., heat)
        patch(w, patches[h])
        w.add("M106 S0")
        w.limit(2000)
        yield w.take(), w
        if total:
            w.add("M73 P%d R%d" % (min(99, 100. * w.seconds / total),
                                   math.ceil((total - w.seconds) / 60.)))
        for n in heads if h == 0 else [h]:
            if n:
                scales(w, cells[n], h)
                yield w.take(), w
        if w.later is not None:
            w.add(w.later[1])
            w.later = None
        w.seconds += CHANGE if i + 1 < len(heads) else 0.
    w.add("G1 E-1 F1800", "G1 Z10 F1200", "M106 S0", "END_PRINT",
          "; filament used [mm] = %.1f" % w.used,
          "; estimated printing time (normal mode) = %dm %ds"
          % divmod(int(w.seconds), 60))
    yield w.take(), w

HEAT_TIME = 55.                 # a cold toolhead takes up to 50 s to 220 C
CHANGE = 32.                    # seconds for a toolhead change with its purge
AXES = ('x', 'y')

class AlignPrint:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.default_temp = config.getint('temperature', 220, minval=170, maxval=300)
        self.default_bed = config.getint('bed_temperature', 60, minval=0, maxval=120)
        self.default_flow = config.getfloat('flow', .96, minval=.5, maxval=1.5)
        self.default_k = config.getfloat('k', .03, minval=0., maxval=.2)
        self.folder = os.path.expanduser(
            config.getsection('virtual_sdcard').get('path'))
        self.save_file = os.path.join(os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file'])), 'align_print.saved')
        self.now, self.last = self._read_saved()
        if self.now.get('state') in ('making', 'printing'):
            self.now['state'] = 'cancelled'     # the printer restarted
        self.timer = None
        self.seen = False
        self.before = None      # what the print changes, as it was before
        self.marks = []         # bytes of the file, seconds of the print, part
        self.photo = {}         # the last photo: state, why
        self.reader = None      # the program that reads it
        self.script = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   'align_read.py')
        self.printer.register_event_handler('klippy:ready', self._ready)
        for name in ('ALIGN_PRINT', 'ALIGN_PHOTO', 'ALIGN_LINES', 'ALIGN_PICK',
                     'ALIGN_APPLY', 'ALIGN_UNDO', 'ALIGN_CLEAR'):
            self.gcode.register_command(name, getattr(self, 'cmd_' + name),
                                        desc=getattr(self, 'cmd_%s_help' % name))
    def _ready(self):
        # Not at once: other add-ons use this moment too
        self.timer = self.reactor.register_timer(self._watch,
                                                 self.reactor.monotonic() + 5.)
    def _read_saved(self):
        try:
            with open(self.save_file) as f:
                saved = json.load(f)
            return dict(saved.get('now') or {}), dict(saved.get('last') or {})
        except (IOError, OSError):
            pass
        except (ValueError, AttributeError, TypeError):
            logging.warning("align_print: %s can't be read", self.save_file)
        return {}, {}
    def _save(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump({'now': self.now, 'last': self.last}, f)
            os.rename(self.save_file + '.new', self.save_file)
        except (IOError, OSError) as e:
            logging.warning("align_print: couldn't save: %s", e)
    def _status(self, name):
        obj = self.printer.lookup_object(name, None)
        return {} if obj is None else obj.get_status(self.reactor.monotonic())
    def _offsets(self, head):
        tool = self.printer.lookup_object('tool t%d' % head, None)
        if tool is None:
            tool = self.printer.lookup_object('tool T%d' % head)
        return tool.gcode_x_offset or 0., tool.gcode_y_offset or 0.
    def _idle(self, gcmd, what):
        state = self._status('print_stats').get('state')
        if state in ('printing', 'paused') or self.now.get('state') == 'making':
            raise gcmd.error("%s: a print is running" % (what,))
        feeder = self._status('auxiliary_feed')
        if feeder.get('loading') or feeder.get('unloading'):
            raise gcmd.error("%s: filament is being loaded or unloaded" % (what,))
    def _list(self, gcmd, name, heads, default, low, high):
        # HEADS=0,2,5 TEMPS=220,215,230: one value for each toolhead, or one for all
        text = gcmd.get(name, None)
        if text is None:
            return {h: default for h in heads}
        try:
            vals = [float(v) for v in text.split(',')]
        except ValueError:
            raise gcmd.error("%s must be numbers" % (name,))
        if len(vals) == 1:
            vals *= len(heads)
        if len(vals) != len(heads) or not all(low <= v <= high for v in vals):
            raise gcmd.error("%s needs a value from %g to %g for each toolhead"
                             % (name, low, high))
        return dict(zip(heads, vals))
    cmd_ALIGN_PRINT_help = ("Print scales that show if the toolheads line up:"
                            " HEADS=0,1,2 TEMPS= FLOWS= KS= BED=")
    def cmd_ALIGN_PRINT(self, gcmd):
        self._idle(gcmd, "The print can't start")
        kept = self._status('save_variables').get('variables', {})
        active = kept.get('active_nozzles') or []
        usable = [n for n in range(7) if n >= len(active) or active[n]]
        text = gcmd.get('HEADS', None)
        try:
            heads = usable if text is None else sorted(
                set(int(v) for v in text.split(',')))
        except ValueError:
            raise gcmd.error("HEADS must be numbers from 0 to 6")
        for h in heads:
            if not 0 <= h <= 6:
                raise gcmd.error("HEADS must be numbers from 0 to 6")
            if h not in usable:
                raise gcmd.error("T%d is switched off" % (h,))
        if not heads or heads[0] or len(heads) < 2:
            raise gcmd.error("The print needs T0 and one more toolhead")
        temps = self._list(gcmd, 'TEMPS', heads, self.default_temp, 170, 300)
        flows = self._list(gcmd, 'FLOWS', heads, self.default_flow, .5, 1.5)
        ks = self._list(gcmd, 'KS', heads, self.default_k, 0., .2)
        bed = gcmd.get_int('BED', self.default_bed, minval=0, maxval=120)
        self._stop_reader()
        self.photo = {}
        self.now = {'state': 'making', 'heads': heads, 'bed': bed,
                    'temps': {str(h): int(temps[h]) for h in heads},
                    'offsets': {str(h): self._offsets(h) for h in heads if h},
                    'picks': {}, 'time': int(time.time()), 'seconds': None}
        try:
            seconds = self._write(os.path.join(self.folder, FILE), heads, temps,
                                  flows, ks, bed)
        except (IOError, OSError) as e:
            self.now = {}
            raise gcmd.error("The print file can't be written: %s" % (e,))
        self.now = dict(self.now, seconds=int(seconds), state='printing')
        self._save()
        gcmd.respond_info("The print takes about %d minutes after the start"
                          % (max(1, round(seconds / 60.)),))
        self.seen = False
        self._remember()
        try:
            self.gcode.run_script_from_command(
                'SDCARD_PRINT_FILE FILENAME="%s"' % (FILE,))
        except Exception:
            self._ended('cancelled', False)
            raise
        self.reactor.update_timer(self.timer, self.reactor.monotonic() + 1.)
    def _write(self, path, *what):
        # Everything in Klipper waits while Python works, so take short pieces.
        # The first time only finds how long the print takes
        ends = {}
        for text, w in build(*what):
            ends[w.part] = w.seconds
            self.reactor.pause(self.reactor.monotonic() + .003)
        marks, size = [], 0
        with open(path + '.new', 'w') as f:
            for text, w in build(*what, total=w.seconds, ends=ends):
                f.write(text)
                size += len(text)
                marks.append((size, w.seconds, w.part))
                self.reactor.pause(self.reactor.monotonic() + .003)
        os.rename(path + '.new', path)
        self.marks = marks
        return w.seconds
    def _remember(self):
        if self.before is None:
            settings = self._status('configfile').get('settings', {})
            ks = [(n, self._status(n).get('pressure_advance')
                   or settings.get(n, {}).get('pressure_advance') or 0.)
                  for n in ('extruder', 'flexible_extruder')]
            toolhead = self._status('toolhead')
            self.before = (ks, toolhead.get('max_accel'),
                           toolhead.get('square_corner_velocity'),
                           self._status('gcode_move').get('extrude_factor', 1.))
    def _put_back(self):
        # However the print ends: complete, cancelled or with an error
        if self.before is None:
            return
        ks, accel, corner, factor = self.before
        self.before = None
        lines = ["SET_PRESSURE_ADVANCE EXTRUDER=%s ADVANCE=%.4f" % k for k in ks]
        lines.append("M221 S%.3f" % (factor * 100.,))
        if accel and corner:
            lines.append("SET_VELOCITY_LIMIT ACCEL=%.3f SQUARE_CORNER_VELOCITY=%.3f"
                         % (accel, corner))
        for line in lines:
            try:
                self.gcode.run_script(line)
            except Exception:
                logging.exception("align_print: %s failed", line)
    def _ended(self, state, back=True):
        self.now = dict(self.now, state=state)
        self._save()
        if back:
            self._put_back()
        else:
            self.before = None
    def _watch(self, eventtime):
        if self.now.get('state') not in ('printing', 'read', 'corrected'):
            return self.reactor.NEVER
        stats = self._status('print_stats')
        state = stats.get('state')
        if self.now['state'] != 'printing':
            # Another print starts: this one is gone from the bed
            if state == 'printing':
                self._stop_reader()
                self.photo = {}
                self.now = {}
                self._save()
                return self.reactor.NEVER
            return eventtime + 2.
        ours = os.path.basename(stats.get('filename') or '') == FILE
        if ours and state in ('printing', 'paused'):
            self.seen = True
        elif self.seen and ours and state == 'complete':
            self._ended('read')
            return eventtime + 2.
        elif self.seen or state in ('cancelled', 'error'):
            self._ended('cancelled')
            return self.reactor.NEVER
        return eventtime + 1.
    cmd_ALIGN_PICK_help = ("The line that matches: HEAD= X= Y=, from -%d to %d, halves"
                           " are between two lines, NONE can't be read"
                           % (LINES, LINES))
    def cmd_ALIGN_PICK(self, gcmd):
        if self.now.get('state') != 'read':
            raise gcmd.error("There is no finished print to read")
        head = gcmd.get_int('HEAD', minval=1, maxval=6)
        if head not in self.now['heads']:
            raise gcmd.error("T%d is not in this print" % (head,))
        picks = {k: dict(v) for k, v in self.now['picks'].items()}
        mine = picks.setdefault(str(head), {})
        for axis in AXES:
            text = gcmd.get(axis.upper(), None)
            if text is None:
                continue
            if text.upper() == 'NONE':
                mine[axis] = None
                continue
            try:
                value = float(text)
            except ValueError:
                value = 99.
            if not abs(value) <= LINES or value * 2 != round(value * 2):
                raise gcmd.error("%s must be from -%d to %d, in halves, or NONE"
                                 % (axis.upper(), LINES, LINES))
            mine[axis] = value
        self._stop_reader()
        self.now = dict(self.now, picks=picks, sure={}, how='lines')
        self.photo = {}
        self._save()
    # --- a photo ----------------------------------------------------------------
    cmd_ALIGN_PHOTO_help = "Read the lines from the photo %s" % (PHOTO,)
    def cmd_ALIGN_PHOTO(self, gcmd):
        # Returns at once. What comes out is in the status: photo and rows
        path = os.path.join(self.folder, PHOTO)
        if self.now.get('state') != 'read':
            self._forget(path)
            raise gcmd.error("There is no finished print to read")
        if self._status('print_stats').get('state') in ('printing', 'paused'):
            self._forget(path)
            raise gcmd.error("The photo can't be read: a print is running")
        if self.reader is not None:
            raise gcmd.error("The printer reads a photo now")
        if not os.path.exists(path):
            raise gcmd.error("There is no photo")
        # Out of the way, so that the next photo can't change this one
        mine = path + '.reading'
        os.rename(path, mine)
        cmd = [sys.executable, self.script, mine,
               ",".join("%d" % h for h in self.now['heads'])]
        if os.path.exists("/usr/bin/taskset"):
            cmd = ["/usr/bin/taskset", "-c", "3"] + cmd
        if os.path.exists("/usr/bin/nice"):
            cmd = ["/usr/bin/nice", "-n", "10"] + cmd
        try:
            self.reader = subprocess.Popen(
                cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, bufsize=0)
        except OSError:
            logging.exception("align_print: align_read.py did not start")
            self._forget(mine)
            self.photo = {'state': 'problem', 'why': 'fault'}
            return
        os.set_blocking(self.reader.stdout.fileno(), False)
        self.photo = {'state': 'reading', 'why': ''}
        text, end = [b""], self.reactor.monotonic() + READ_TIME
        reader = self.reader
        def look(eventtime):
            if self.reader is not reader:       # stopped: another print, or the end
                self._forget(mine)
                return self.reactor.NEVER
            try:
                text[0] += os.read(reader.stdout.fileno(), 65536)
            except BlockingIOError:
                pass
            if reader.poll() is None and eventtime < end:
                return eventtime + .2
            try:
                text[0] += os.read(reader.stdout.fileno(), 65536)
            except BlockingIOError:
                pass
            self._stop_reader()
            self._forget(mine)
            try:
                answer = json.loads(text[0].decode().strip().split("\n")[-1])
            except ValueError:
                answer = {'ok': False, 'why': 'fault' if eventtime < end else 'slow'}
            self._take_photo(answer)
            return self.reactor.NEVER
        self.reactor.register_timer(look, self.reactor.monotonic() + .2)
    def _forget(self, path):
        try:
            os.remove(path)
        except OSError:
            pass
    def _stop_reader(self):
        reader, self.reader = self.reader, None
        if reader is not None:
            if reader.poll() is None:
                reader.kill()
            reader.wait()
            reader.stdout.close()
    def _take_photo(self, answer):
        if self.now.get('state') != 'read':
            self.photo = {}
            return
        if not answer.get('ok'):
            logging.info("align_print: photo not read: %s", answer)
            self.photo = {'state': 'problem', 'why': str(answer.get('why'))}
            return
        found = answer.get('heads') or {}
        if not any(v for h in found.values() for v in h.values()):
            self.photo = {'state': 'problem', 'why': 'lines'}
            return
        # A second photo of the same print makes the first one better. What neither of
        # them shows stays "not read"
        old = self.now if self.now.get('how') == 'photo' else {}
        picks, sure = {}, {}
        for h in self.now['heads']:
            if not h:
                continue
            h = str(h)
            picks[h], sure[h] = {}, {}
            for a in AXES:
                seen = [v for v in (
                    ((old.get('picks') or {}).get(h, {}).get(a),
                     (old.get('sure') or {}).get(h, {}).get(a)),) if None not in v]
                new = (found.get(h) or {}).get(a)
                if new:
                    seen.append((float(new[0]) / STEP, float(new[1])))
                if not seen:
                    picks[h][a] = sure[h][a] = None
                    continue
                weight = [1. / e**2 for _, e in seen]
                line = sum(v * w for (v, _), w in zip(seen, weight)) / sum(weight)
                picks[h][a] = round(line * STEP, 2) / STEP
                sure[h][a] = round(max(.015, sum(weight)**-.5), 3)
        self.now = dict(self.now, picks=picks, sure=sure, how='photo')
        self.photo = {'state': 'done', 'why': ''}
        self._save()
    cmd_ALIGN_LINES_help = ("The lines that match, all toolheads at once: T1=X,Y T2=X,Y,"
                            " from -%d to %d. Not given: no difference" % (LINES, LINES))
    def cmd_ALIGN_LINES(self, gcmd):
        if self.now.get('state') != 'read':
            raise gcmd.error("There is no finished print to read")
        picks = {}
        for h in self.now['heads']:
            if not h:
                continue
            try:
                x, y = [float(v) for v in gcmd.get('T%d' % h, '0,0').split(',')]
            except ValueError:
                raise gcmd.error("T%d must be two numbers: X,Y" % (h,))
            if any(not abs(v) <= LINES or v * 2 != round(v * 2) for v in (x, y)):
                raise gcmd.error("T%d must be from -%d to %d, in halves"
                                 % (h, LINES, LINES))
            picks[str(h)] = {'x': x, 'y': y}
        self._stop_reader()
        self.now = dict(self.now, picks=picks, sure={}, how='lines')
        self.photo = {}
        self._save()
    def _results(self):
        # What the picks mean. moved: how far the toolhead prints beside T0
        out = []
        for h in self.now.get('heads') or []:
            if not h:
                continue
            pick = (self.now.get('picks') or {}).get(str(h), {})
            old = (self.now.get('offsets') or {}).get(str(h))
            row = {'head': h, 'read': all(a in pick for a in AXES), 'change': False}
            for i, a in enumerate(AXES):
                line = pick.get(a)
                moved = None if line is None else round(line * STEP, 3)
                # A photo says how sure it is: what can be zero is no difference
                sure = ((self.now.get('sure') or {}).get(str(h)) or {}).get(a)
                change = moved is not None and abs(moved) > max(FINE, sure or 0.)
                row[a] = {'line': line, 'moved': moved, 'old': round(old[i], 3),
                          'new': round(old[i] - (moved if change else 0.), 3),
                          'end': line is not None and abs(line) >= LINES - .3,
                          'change': change}
                row['change'] = row['change'] or change
            out.append(row)
        return out
    def _set(self, gcmd, wanted):
        # wanted: head -> (x, y). All of them or none
        was = {h: self._offsets(h) for h in wanted}
        run = self.gcode.run_script_from_command
        def put(values):
            for h, xy in sorted(values.items()):
                for axis, v in zip(AXES, xy):
                    name = 'gcode_%s_offset' % axis
                    run("SET_TOOL_PARAMETER T=%d PARAMETER=%s VALUE=%.9f"
                        % (h, name, v))
                    run("SAVE_TOOL_PARAMETER T=%d PARAMETER=%s" % (h, name))
        try:
            put(wanted)
            run("SAVE_CONFIG_NO_RESTART")
        except Exception:
            put(was)
            raise
    cmd_ALIGN_APPLY_help = "Correct the offsets with the lines that were picked"
    def cmd_ALIGN_APPLY(self, gcmd):
        if self.now.get('state') != 'read':
            raise gcmd.error("There is no finished print to read")
        self._idle(gcmd, "The offsets can't change now")
        rows = [r for r in self._results() if r['change']]
        if not rows:
            raise gcmd.error("There is no difference to correct")
        wanted, old = {}, {}
        for r in rows:
            h = r['head']
            now, printed = self._offsets(h), self.now['offsets'][str(h)]
            if max(abs(a - b) for a, b in zip(now, printed)) > .0005:
                raise gcmd.error("The offsets of T%d changed after this print. Print"
                                 " it again" % (h,))
            old[str(h)] = list(now)
            wanted[h] = [v - (r[a]['moved'] if r[a]['change'] else 0.)
                         for a, v in zip(AXES, now)]
        self._stop_reader()
        self._set(gcmd, wanted)
        self.last = {'time': int(time.time()), 'rows': self._results(), 'old': old,
                     'new': {str(h): v for h, v in wanted.items()}, 'undone': False}
        self.now = dict(self.now, state='corrected')
        self._save()
        gcmd.respond_info("Corrected: %s" % ", ".join(
            "T%d X %+.3f Y %+.3f" % (h, wanted[h][0] - old[str(h)][0],
                                     wanted[h][1] - old[str(h)][1])
            for h in sorted(wanted)))
    def _can_undo(self):
        new = self.last.get('new')
        return bool(new) and not self.last.get('undone') and all(
            max(abs(a - b) for a, b in zip(self._offsets(int(h)), v)) < .0005
            for h, v in new.items())
    cmd_ALIGN_UNDO_help = "Put the offsets from before the last correction back"
    def cmd_ALIGN_UNDO(self, gcmd):
        self._idle(gcmd, "The offsets can't change now")
        if not self._can_undo():
            raise gcmd.error("There is no correction to undo")
        self._set(gcmd, {int(h): v for h, v in self.last['old'].items()})
        self.last = dict(self.last, undone=True)
        self._stop_reader()
        self.photo = {}
        self.now = {}
        self._save()
        gcmd.respond_info("The offsets from before the correction are back")
    cmd_ALIGN_CLEAR_help = "End the reading of the last print. Changes no offset"
    def cmd_ALIGN_CLEAR(self, gcmd):
        if self.now.get('state') in ('making', 'printing'):
            raise gcmd.error("The print is running")
        self._stop_reader()
        self.photo = {}
        rows = self._results() if self.now.get('state') == 'read' else []
        if rows and all(r['read'] for r in rows):
            # Read, but not corrected: a result too
            self.last = {'time': int(time.time()), 'rows': rows, 'old': {},
                         'new': {}, 'undone': False}
        self.now = {}
        self._save()
    def _progress(self):
        if self.now.get('state') != 'printing' or not self.marks:
            return {}
        at = self._status('virtual_sdcard').get('file_position') or 0
        done, size0, time0, now = 0., self.marks[0][0], 0., 0
        for size, seconds, part in self.marks[1:]:
            if at < size:
                if at > size0:
                    now = part
                    done = time0 + (seconds - time0) * (at - size0) / (size - size0)
                break
            size0, time0 = size, seconds
            done, now = seconds, part
        return {'part': now,
                'parts': len(self.now['heads']),
                'left': int(self.marks[-1][1] - done)}
    def get_status(self, eventtime):
        ready = self.now.get('state') in ('read', 'corrected')
        return {'now': dict(self.now), 'photo': dict(self.photo),
                'photo_file': PHOTO, 'progress': self._progress(),
                'rows': self._results() if ready else [],
                'last': dict(self.last), 'can_undo': self._can_undo(),
                'step': STEP, 'lines': LINES,
                'defaults': {'temp': self.default_temp, 'bed': self.default_bed,
                             'flow': self.default_flow, 'k': self.default_k}}

def load_config(config):
    return AlignPrint(config)

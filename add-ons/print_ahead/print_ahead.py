# Reads ahead in the print file, for the Sovol M1D. Version 6
# Version 6: tells heat_in_time when each head is needed next (next_uses)
# Version 5: looking at the reader's output can't disturb the reader any more
#
#  * the time the print ends, from the moves in the file with this printer's own
#    limits, and the head changes as they really go on this printer. It follows a
#    change of the print speed (M220) at once
#  * which head is next, and when
#  * how much filament each head still needs, against what is left on its spool
#  * a pause before a layer: LAYER_PAUSE LAYER=20, NEXT=1 or OFF=1
#
# The file is read once per print, by a separate process with the lowest priority.
# Reading changes nothing in the print. Only a pause that was asked for does.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if
# there is a [print_ahead] section.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import bisect, json, logging, math, os, re, subprocess, sys, tempfile, threading, time

HEADS = 7
CHECK_TIME = 1.
SAVE_TIME = 300.
READ_LIMIT = 1800.        # seconds before a reader that hangs is given up
CHANGE_TIME = {'fast': 3.9, 'middle': 5.5, 'steady': 10., 'stock': 15.5}
START_TIME = 210.         # from the start of the file to the first layer, one head
# Seconds for the steps of print_start, until this printer has measured them
STEP_TIMES = {'home': 45., 'purge_first': 11., 'purge_head': 17., 'settle': 60.,
              'bed': 26., 'level': 21., 'height': 56., 'scan': 55.,
              'quick_scan': 17., 'heat': 28., 'first_use': 12., 'end': 20.}
FULL_HOMING = 30.         # more, if the printer doesn't know where the heads are
TABLE_BLOCK = 100         # places in the file that Klipper takes over at once
SLICER_AFTER = 30.        # show the slicer's time if the moves take longer to read
SPEEDS = (.25, .5, .75, 1., 1.5, 2.)     # print speeds that the reader calculates
# Max velocity, acceleration, square corner velocity, minimum cruise ratio, then
# velocity and acceleration of Z and of the extruder alone
LIMITS = (600., 10000., 6.5, .25, 10., 450., 160., 2900.)
LOW_MARGIN = 3.           # grams
BEFORE_SIZE = 12000       # bytes before a change in which the slicer ends the line
LAYER_LINE = rb'^;(?:LAYER_CHANGE|LAYER:-?\d+)\b'

######################################################################
# The reader. It runs as a process of its own, not inside Klipper
######################################################################

def numbers(text):
    try:
        return [float(v) for v in re.split(rb'[,;]', text) if v.strip()]
    except ValueError:
        return []

WORD = re.compile(rb'([XYZEFIJ])(-?\d*\.?\d+)')

def before_changes(data, changes):
    # What the slicer does with the filament just before each change: how many mm it
    # pulls back after the last line, and if it rams (extrudes on the tower for the
    # change). None: the file counts its filament in another way, so it isn't known
    if re.search(rb'^M82\b', data, re.M):
        return None
    found = []
    for place, _, _ in changes:
        pulled, rammed, printed = 0., False, False
        for line in reversed(data[max(0, place - BEFORE_SIZE):place].split(b'\n')):
            if line.startswith((b'; CP TOOLCHANGE UNLOAD', b'; CP TOOLCHANGE START')):
                rammed = printed
                break
            if line[:3] not in (b'G1 ', b'G0 ', b'G2 ', b'G3 ') or b'E' not in line:
                continue
            words = dict(WORD.findall(line.split(b';', 1)[0]))
            length = float(words.get(b'E', 0.))
            if length > 0. and (b'X' in words or b'Y' in words):
                printed = True
            elif not printed:
                pulled -= length
        found.append([round(max(0., pulled), 2), int(rammed)])
    return found

def read_file(name):
    import mmap
    with open(name, 'rb') as f:
        data = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    layers, changes, times, frames = [], [], [], False
    for m in re.finditer(LAYER_LINE + rb'|^(?:_T_INNER T=|T)([0-6])\b([^\n]*)'
                         rb'|^M73 P\d+ R(\d+)|^(TIMELAPSE_TAKE_FRAME)\b',
                         data, re.M):
        if m.group(1) is not None:
            direct = b'MAP=0' in m.group(2)
            changes.append((m.start(), int(m.group(1)), int(direct)))
        elif m.group(3) is not None:
            times.append((m.start(), int(m.group(3)) * 60.))
        elif m.group(4) is not None:
            frames = True
        else:
            layers.append(m.start())
    def setting(key):
        # The slicer writes its settings and totals at the end
        found = None
        for m in re.finditer(rb'^; ' + re.escape(key) + rb' = ([^\r\n]*)',
                             data[max(0, len(data) - 262144):], re.M):
            found = m.group(1)
        return numbers(found) if found is not None else []
    end = data.rfind(b'\n; filament used [mm]')
    # The last command, END_PRINT in Sovol's files
    tail, last = max(0, len(data) - 262144), 0
    for m in re.finditer(rb'^(?!M73)[^;\s]', data[tail:], re.M):
        last = tail + m.start()
    used = setting(b'filament used [g]')
    slot = [int(v) - 1 for v in setting(b'filament_map')]
    tools = {c[1] for c in changes}
    grams = None
    # A filament isn't always on the head with the same number. Only believe the
    # slicer's table if it agrees with the head changes in the file
    for table in (slot, list(range(len(used)))):
        if not used or len(table) != len(used):
            continue
        total = {}
        for tool, g in zip(table, used):
            if g > 0.:
                total[tool] = round(total.get(tool, 0.) + g, 2)
        if (set(total) == tools or (not tools and len(total) == 1)):
            grams = total
            break
    # The material of each tool. If all are the same, the order doesn't matter
    kinds, m = {}, None
    for m in re.finditer(rb'^; filament_type = ([^\r\n]*)',
                         data[max(0, len(data) - 262144):], re.M):
        pass
    if m is not None:
        named = [v.strip(b' "').decode('ascii', 'replace').upper()
                 for v in m.group(1).split(b';')]
        if len(set(named)) == 1:
            kinds = {t: named[0] for t in range(HEADS)}
        else:
            for table in (slot, list(range(len(named)))):
                if len(table) == len(named) and tools <= set(table):
                    kinds = dict(zip(table, named))
                    break
    density = setting(b'filament_density') or [1.25]
    diameter = setting(b'filament_diameter') or [1.75]
    return {'size': len(data), 'last_line': last,
            'end': end if end > 0 else len(data),
            'layers': layers, 'changes': changes, 'times': times,
            'frames': frames, 'grams': grams, 'kinds': kinds,
            'before': before_changes(data, changes),
            'change_time': (setting(b'machine_tool_change_time') or [0.])[0],
            'g_per_mm': density[0] * 3.14159265 * diameter[0]**2 / 4000.}

class Moves:
    # The seconds of movement in each part of the file, at each of SPEEDS. Klipper's
    # own rules for corners and acceleration, with the acceleration from the file
    def __init__(self, limits):
        (self.max_v, self.accel, self.corner, ratio, self.z_v, self.z_accel,
         self.e_v, self.e_accel) = limits
        self.keep = 1. - ratio
        self.row = [0.] * len(SPEEDS)
        self.queue = []         # the moves since the last stop
        self.last = None
        self._corner_limit()
    def _corner_limit(self):
        self.deviation = self.corner**2 * (math.sqrt(2.) - 1.) / self.accel
    def set_limits(self, accel=None, corner=None):
        self.accel = max(1., accel or self.accel)
        self.corner = corner or self.corner
        self._corner_limit()
    def add_time(self, seconds):
        self.stop()
        self.row = [t + seconds for t in self.row]
    def filament(self, length, speed):
        self.stop()
        length = abs(length)
        top = min(self.e_v, math.sqrt(length * self.e_accel))
        for k, factor in enumerate(SPEEDS):
            v = min(speed * factor, top)
            self.row[k] += length / v + v / self.e_accel
    def move(self, start, end, length, per_mm, speed, top):
        # start and end: the direction at each end, they differ in a curve
        accel, dz = self.accel, abs(start[2])
        if dz:
            top, accel = min(top, self.z_v / dz), min(accel, self.z_accel / dz)
        corner2 = 0.
        if self.last is not None:
            (px, py, pz), p_per_mm, p_length, p_accel, p_deviation = self.last
            cos = -(start[0] * px + start[1] * py + start[2] * pz)
            sin_half = math.sqrt(max(.5 * (1. - cos), 0.))
            cos_half = math.sqrt(max(.5 * (1. + cos), 0.))
            corner2 = 1e9
            if sin_half < 1. and cos_half > 0.:
                r = sin_half / (1. - sin_half)
                quarter = .5 * sin_half / cos_half
                corner2 = min(r * self.deviation * accel,
                              r * p_deviation * p_accel,
                              length * accel * quarter,
                              p_length * p_accel * quarter)
            step = per_mm - p_per_mm
            if step:
                corner2 = min(corner2, 1. / (step * step))
        self.last = (end, per_mm, length, accel, self.deviation)
        self.queue.append((length, accel, speed, top, corner2))
        if len(self.queue) >= 20000:
            self.stop()
    def stop(self):
        queue, self.last = self.queue, None
        if not queue:
            return
        self.queue = []
        sqrt, keep, count = math.sqrt, self.keep, len(queue)
        for k, factor in enumerate(SPEEDS):
            top = [min(q[2] * factor, q[3]) for q in queue]
            top2 = [v * v for v in top]
            # Forward: the speed that each move can start with
            begin, reach, before = [], 0., 0.
            for (length, accel, _, _, corner2), t2 in zip(queue, top2):
                v2 = min(t2, before, reach, corner2)
                begin.append(v2)
                reach, before = v2 + 2. * length * accel, t2
            # Backward: it must also be able to stop at the end
            total = end2 = end = 0.
            for i in range(count - 1, -1, -1):
                length, accel = queue[i][:2]
                gain = 2. * length * accel
                start2 = min(begin[i], end2 + gain)
                peak2 = max(start2, end2, .5 * (start2 + end2 + keep * gain))
                if peak2 >= top2[i]:
                    peak2, peak = top2[i], top[i]
                else:
                    peak = sqrt(peak2)
                start = sqrt(start2)
                total += ((2. * peak - start - end) / accel
                          + (length - (2. * peak2 - start2 - end2)
                             / (2. * accel)) / peak)
                end2, end = start2, start
            self.row[k] += total
    def cut(self):
        self.stop()
        row, self.row = self.row, [0.] * len(SPEEDS)
        return row

def number(pattern, line):
    m = re.search(pattern + rb'(\d*\.?\d+)', line)
    return float(m.group(1)) if m else None

def read_moves(name, end, marks, limits):
    moves = Moves(limits)
    x = y = z = e = 0.
    speed, relative, relative_e = 25., False, False
    size = max(3000, end // 3000)
    marks = sorted(marks) + [end]
    places, times, pos, cut, mark = [0], [], 0, size, 0
    f = open(name, 'rb')
    for line in f:
        if pos >= cut or pos >= marks[mark]:
            # A new part: after some time and at each head change
            if pos > places[-1]:
                places.append(pos)
                times.append(moves.cut())
            if pos >= end:
                break
            cut = pos + size
            while marks[mark] <= pos:
                mark += 1
        pos += len(line)
        word = line[:3]
        if word in (b'G1 ', b'G0 ', b'G2 ', b'G3 '):
            to, de, ci, cj = [x, y, z], None, 0., 0.
            for key, value in WORD.findall(line.split(b';', 1)[0]):
                value = float(value)
                if key == b'E':
                    de = value
                elif key == b'F':
                    speed = max(.01, value / 60.) if value > 0. else speed
                elif key == b'I':
                    ci = value
                elif key == b'J':
                    cj = value
                else:
                    i = b'XYZ'.index(key)
                    to[i] = to[i] + value if relative else value
            if de is None:
                de = 0.
            elif not (relative_e or relative):
                de, e = de - e, de
            dx, dy, dz = to[0] - x, to[1] - y, to[2] - z
            top = moves.max_v
            if word in (b'G1 ', b'G0 ') or not (ci or cj):
                length = math.sqrt(dx * dx + dy * dy + dz * dz)
                if length < 1e-6:
                    if de:
                        moves.filament(de, speed)
                    continue
                start = finish = (dx / length, dy / length, dz / length)
            else:
                # A curve around (x + ci, y + cj)
                radius, turn = math.hypot(ci, cj), 1. if word == b'G3 ' else -1.
                ex, ey = to[0] - x - ci, to[1] - y - cj
                angle = (math.atan2(ey, ex) - math.atan2(-cj, -ci)) * turn
                angle %= 2. * math.pi
                if angle < 1e-9:
                    angle = 2. * math.pi
                length = math.hypot(radius * angle, dz)
                flat, up = radius * angle / length, dz / length
                far = math.hypot(ex, ey) or 1.
                start = (cj / radius * turn * flat, -ci / radius * turn * flat, up)
                finish = (-ey / far * turn * flat, ex / far * turn * flat, up)
                top = min(top, math.sqrt(moves.accel * radius))
            x, y, z = to
            moves.move(start, finish, length, de / length, speed, top)
        elif line.startswith(b'SET_VELOCITY_LIMIT'):
            moves.set_limits(number(rb'\bACCEL=', line),
                             number(rb'SQUARE_CORNER_VELOCITY=', line))
        elif line.startswith(b'M204'):
            moves.set_limits(number(rb'S', line))
        elif line.startswith(b'M400'):
            moves.stop()
        elif word == b'G4 ':
            wait = number(rb'S', line)
            moves.add_time(wait if wait is not None
                           else (number(rb'P', line) or 0.) / 1000.)
        elif word == b'G92':
            m = re.search(rb'E(-?\d*\.?\d+)', line)
            e = float(m.group(1)) if m else e
        elif word in (b'G90', b'G91'):
            relative = word == b'G91'
        elif word in (b'M82', b'M83'):
            relative_e = word == b'M83'
    if pos > places[-1]:
        places.append(pos)
        times.append(moves.cut())
    return {'pos': places, 'times': [[round(t, 3) for t in row] for row in times]}


def time_table(moves):
    # For each place in the file: the seconds from there to the end at each speed
    total, rows = [0.] * len(SPEEDS), [[moves['pos'][-1]] + [0.] * len(SPEEDS)]
    for pos, row in zip(moves['pos'][-2::-1], moves['times'][::-1]):
        total = [t + part for t, part in zip(total, row)]
        rows.append([pos] + [round(t, 1) for t in total])
    rows.reverse()
    return [rows[i:i+TABLE_BLOCK] for i in range(0, len(rows), TABLE_BLOCK)]

def step_back():
    # Normal priority, on processors that Klipper doesn't use
    try:
        real_time = os.sched_getscheduler(0) in (os.SCHED_FIFO, os.SCHED_RR)
        if real_time:
            os.sched_setscheduler(0, os.SCHED_OTHER, os.sched_param(0))
            free = set(range(os.cpu_count() or 1)) - os.sched_getaffinity(0)
            if free:
                os.sched_setaffinity(0, free - {0} if len(free) > 2 else free)
    except Exception:
        pass

if __name__ == '__main__':
    # One line with what is quick to find, then the times of the moves in short
    # lines, so that Klipper never works long on one
    step_back()
    found = read_file(sys.argv[1])
    print(json.dumps(found), flush=True)
    for block in time_table(read_moves(sys.argv[1], found['end'],
                                       [c[0] for c in found['changes']],
                                       json.loads(sys.argv[2]))):
        print(json.dumps(block), flush=True)
    sys.exit(0)

######################################################################
# Inside Klipper
######################################################################

class PrintAhead:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        main_file = self.printer.get_start_args()['config_file']
        self.save_file = os.path.join(os.path.dirname(main_file),
                                      'print_ahead.saved')
        self.memory = {'change': dict(CHANGE_TIME), 'start': START_TIME,
                       'steps': dict(STEP_TIMES), 'spools': [None] * HEADS}
        self.write_lock = threading.Lock()
        self.known_places = None
        self.child = self.child_file = self.output = None
        self.child_end = 0.
        self.pause_at, self.pausing = 0, False
        self.frame_command = None
        self.problem = ''
        self.next_save, self.dirty = 0., False
        self._forget()
        self.gcode = self.printer.lookup_object('gcode')
        self.gcode.register_command('LAYER_PAUSE', self.cmd_LAYER_PAUSE,
                                    desc=self.cmd_LAYER_PAUSE_help)
        self.gcode.register_command('SPOOL_LEFT', self.cmd_SPOOL_LEFT,
                                    desc=self.cmd_SPOOL_LEFT_help)
        self.gcode.register_command('PRINT_AHEAD', self.cmd_PRINT_AHEAD,
                                    desc=self.cmd_PRINT_AHEAD_help)
        self.printer.register_event_handler("klippy:ready", self._handle_ready)
        self.printer.register_event_handler("klippy:disconnect",
                                            self._handle_disconnect)
    def _handle_ready(self):
        lookup = self.printer.lookup_object
        self._read_saved()
        self.print_stats = lookup('print_stats')
        self.sdcard = lookup('virtual_sdcard')
        self.state = lookup('gcode_macro _T_INNER', None)
        self.backup = lookup('gcode_macro _BACKUP_SPOOL', None)
        self.variables = lookup('save_variables', None)
        self.speed = lookup('head_change_speed', None)
        self.pauses = lookup('pause_resume', None)
        self.reactor.register_timer(self._check,
                                    self.reactor.monotonic() + CHECK_TIME)
    def _handle_disconnect(self):
        self._stop_reader()
        if self.dirty:
            self._write(json.dumps(self.memory))
    def _forget(self):
        self.file = None          # what the reader found
        self.name = None
        self.moves = None         # the times of the moves, from the reader
        self.left_at = None       # gives the seconds from a place to the end
        self.blocks, self.table = [], None
        self.reading = False
        self.speed_now = 1.       # the print speed (M220), 1 = 100%
        self.first = None         # (print time, layer, head changes) to count from
        self.passed = 0.          # seconds the moves since then should have taken
        self.last_pos = 0
        self.learned = None       # (pace, seconds per head change)
        self.change_began = None
        self.start_seen = None
        self.steps_seen = {}
        self.use_times, self.is_first_use = [], False
        self.end_began, self.end_seen = None, 0.
        self.step_now, self.step_began = '', 0.
        self.last_used = 0.
        self.used = [0.] * HEADS  # grams in this print
        self.warned = False
        self.shown = {}
    # The reader process
    def _start_reader(self, name, eventtime):
        self._stop_reader()
        self.output = tempfile.TemporaryFile()
        self.child = subprocess.Popen(
            ['nice', '-n', '19', sys.executable, '-I', os.path.abspath(__file__),
             name, json.dumps(self._limits())], stdin=subprocess.DEVNULL,
            stdout=self.output, stderr=subprocess.DEVNULL, cwd='/')
        self.child_end = eventtime + READ_LIMIT
        self.child_began, self.reading = eventtime, True
    def _limits(self):
        # The file sets its own acceleration, these are for the rest
        limits = list(LIMITS)
        try:
            th = self.printer.lookup_object('toolhead')
            st = th.get_status(self.reactor.monotonic())
            kin, extruder = th.get_kinematics(), th.get_extruder()
            for i, value in enumerate((
                st.get('max_velocity'), st.get('max_accel'),
                st.get('square_corner_velocity'), st.get('minimum_cruise_ratio'),
                getattr(kin, 'max_z_velocity', None),
                getattr(kin, 'max_z_accel', None),
                getattr(extruder, 'max_e_velocity', None),
                getattr(extruder, 'max_e_accel', None))):
                if value is not None and (value > 0. or i == 3):
                    limits[i] = min(1e6, float(value))
        except Exception:
            logging.exception("print_ahead: limits")
        return limits
    def _stop_reader(self):
        if self.child is not None:
            if self.child.poll() is None:
                self.child.kill()
                self.child.wait()
            self.child = None
        if self.output is not None:
            self.output.close()
            self.output = None
    def _poll_reader(self, eventtime):
        if self.child is None:
            return
        code = self.child.poll()
        if self.file is None or code is not None:
            # Not with seek and read: the reader writes to the same open file, and would
            # go on writing where this stopped
            place = self.output.fileno()
            lines = os.pread(place, os.fstat(place).st_size, 0).split(b'\n')
            if self.file is None and len(lines) > 1:
                self._found(json.loads(lines[0].decode()))
            if code == 0 and self.file is not None and len(lines) > 2:
                self.blocks = lines[-2:0:-1]
                self.table = []
        if code is None and eventtime <= self.child_end:
            return
        self._stop_reader()
        self.reading = False
        if self.file is None:
            self.problem = ("the file couldn't be read" if code is not None
                            else "reading the file took too long")
    def _found(self, found):
        if found['size'] <= 0:
            return
        found['change_pos'] = [c[0] for c in found['changes']]
        found['time_pos'] = [t[0] for t in found['times']]
        seen, found['first_uses'] = set(), []
        for pos, tool, direct in found['changes']:
            if tool not in seen and seen:
                found['first_uses'].append(pos)
            seen.add(tool)
        self.file = found
        if self.pause_at > len(found['layers']):
            self._disarm()
            self.gcode.respond_info("Pause at a layer: this print has only %d"
                                    " layers, so it won't pause"
                                    % (len(found['layers']),))
    def _take_block(self):
        # A small part of the time table at a time: Klipper has other work to do
        self.table += json.loads(self.blocks.pop().decode())
        if self.blocks:
            return
        if len(self.table) > 1 and self.table[0][1] > 0.:
            self.moves = self.table
            self.move_pos = [row[0] for row in self.table]
        self.table = None
    # The work, once a second
    def _check(self, eventtime):
        if self.printer.is_shutdown():
            self._stop_reader()
            return self.reactor.NEVER
        try:
            if self.blocks:
                self._take_block()
                if self.blocks:
                    return self.reactor.monotonic() + .05
            self._step(eventtime)
        except Exception:
            # Something that only looks must never stop a print
            logging.exception("print_ahead")
            self.problem = "see klippy.log"
            self.shown = {}
        return self.reactor.monotonic() + CHECK_TIME
    def _step(self, eventtime):
        stats = self.print_stats.get_status(eventtime)
        sd = self.sdcard.get_status(eventtime)
        running = stats['state'] in ('printing', 'paused')
        if not running or not sd['file_path']:
            if self.name is not None:
                self._ended(stats)
            # Look now: the print homes in its first second
            known = self._status('quick_home', eventtime).get('known')
            self.known_places = None if known is None else known == 'xyz'
            return
        if sd['file_path'] != self.name:
            self._forget()
            self.problem = ''
            self.name = sd['file_path']
            self._start_reader(self.name, eventtime)
        self._poll_reader(eventtime)
        self._count_filament(stats)
        if self.file is None:
            return
        self._follow_speed(eventtime, sd['file_position'])
        self._follow_end(eventtime, stats, sd['file_position'])
        self._follow_start(eventtime, stats, sd['file_position'])
        self._work_out(eventtime, stats, sd['file_position'])
        if not self.warned and stats['state'] == 'printing':
            self.warned = True
            self._warn()
        if (self.pause_at and not self.pausing and stats['state'] == 'printing'
            and self._pause_missed(sd['file_position'])):
            self._pause(self.gcode.run_script)
        if self.dirty and eventtime >= self.next_save:
            self.next_save = eventtime + SAVE_TIME
            self._save()
    def _ended(self, stats):
        f, first = self.file, self.first
        if (f is not None and first is not None and self.shown
            and stats['state'] == 'complete' and first[1] <= 2):
            # What was learned counts for the next print
            level, n = self._level(), len(f['changes'])
            if n >= 30 and level in CHANGE_TIME:
                old = self.memory['change'].get(level, CHANGE_TIME[level])
                self.memory['change'][level] = round(
                    .5 * old + .5 * self.shown['change_seconds'], 2)
            self._learn_start()
            if self.start_seen is not None:
                one = self.start_seen - self._more_heads()
                self.memory['start'] = round(.5 * self.memory['start']
                                             + .5 * max(60., one), 1)
        self._stop_reader()
        self._forget()
        self._disarm()
        self._save()
    # Filament
    def _head(self):
        if self.state is not None:
            tool = int(self.state.variables.get('physical_tool', 0))
            return tool if 0 <= tool < HEADS else 0
        return 0
    def _count_filament(self, stats):
        used = stats['filament_used']
        d, self.last_used = used - self.last_used, used
        if not d:
            return
        per_mm = self.file['g_per_mm'] if self.file is not None else .003
        head = self._head()
        self.used[head] += d * per_mm
        left = self.memory['spools'][head]
        if left is not None:
            self.memory['spools'][head] = round(max(0., left - d * per_mm), 3)
            self.dirty = True
    def _physical(self, tool, direct):
        # The same steps as Sovol's _T_INNER, then the backup spool that took over
        if not direct and self.variables is not None:
            v = self.variables.allVariables
            table = str(v.get('map_nozzles', '0123456'))
            if v.get('map_nozzles_enabled', True) and sorted(table) == list(
                '0123456'):
                tool = int(table[tool])
            if (self.state is not None
                and self.state.variables.get('runout_redirect')
                and v.get('continue_printing_nozzle_enabled')
                and v.get('continue_printing_nozzle_src') == tool):
                tool = int(v.get('continue_printing_nozzle_tgt', tool))
        if self.backup is not None:
            route = self.backup.variables.get('route')
            if isinstance(route, (list, tuple)) and len(route) == HEADS:
                tool = int(route[tool])
        return tool
    def _needs(self):
        # Grams each head still needs, or None if the file doesn't say
        f = self.file
        if f is None or f['grams'] is None:
            return None
        direct = f['changes'][0][2] if f['changes'] else 0
        needs = [0.] * HEADS
        for tool, grams in f['grams'].items():
            head = (self._physical(int(tool), direct) if f['changes']
                    else self._head())
            needs[head] += grams
        return [max(0., n - u) for n, u in zip(needs, self.used)]
    def _low(self, needs):
        low = []
        for head, need in enumerate(needs or []):
            left = self.memory['spools'][head]
            if left is not None and need > 0. and need + LOW_MARGIN > left:
                low.append(head)
        return low
    def _warn(self):
        needs = self._needs()
        for head in self._low(needs):
            self.gcode.respond_info(
                "T%d may run out: this print needs %d g and about %d g is left on"
                " its spool" % (head, needs[head],
                                self.memory['spools'][head]))
    # Time
    def _level(self):
        if self.speed is None:
            return 'fast'
        return self.speed.level
    def _change_time(self, eventtime):
        level = self._level()
        if level not in self.memory['change'] and self.speed is not None:
            # Speeds that were set by hand or by the limit test
            seconds = self.speed.get_status(eventtime).get('seconds', {}).get(level)
            if seconds:
                return seconds
        return self.memory['change'].get(level, CHANGE_TIME['fast'])
    def _slicer_left(self, pos):
        f = self.file
        i = max(0, bisect.bisect_right(f['time_pos'], pos) - 1)
        p, t = f['times'][i]
        q, u = f['times'][i+1] if i + 1 < len(f['times']) else (f['end'], 0.)
        if q <= p:
            return t
        return t + (u - t) * min(1., max(0., (pos - p) / float(q - p)))
    def _follow_speed(self, eventtime, pos):
        # Sovol's head change holds 100% and puts the print's own speed back after it
        state = self.state.variables if self.state is not None else {}
        if state.get('speed_hold'):
            speed = float(state.get('saved_speed_pct', 100.)) / 100.
        elif self._at_change(pos):
            return
        else:
            move = self.printer.lookup_object('gcode_move', None)
            if move is None:
                return
            speed = move.get_status(eventtime)['speed_factor']
        if speed > 0.:
            self.speed_now = min(20., max(.01, speed))
    def _at_change(self, pos):
        places = self.file['change_pos']
        i = bisect.bisect_left(places, pos)
        return i < len(places) and places[i] == pos
    def _moves_left(self, pos, speed):
        # Seconds of movement from here to the end, as Klipper would drive it
        places, table = self.move_pos, self.moves
        i = min(max(bisect.bisect_right(places, pos) - 1, 0), len(places) - 2)
        part = min(1., max(0., (pos - places[i])
                           / float(max(1, places[i+1] - places[i]))))
        at = [a + (b - a) * part for a, b in zip(table[i][1:], table[i+1][1:])]
        # Between the speeds that were calculated, the time is nearly straight
        # against 1 / speed. Above the highest, acceleration sets the time
        k = min(max(bisect.bisect_right(SPEEDS, speed) - 1, 0), len(SPEEDS) - 2)
        x0, x1 = 1. / SPEEDS[k], 1. / SPEEDS[k+1]
        share = (x0 - 1. / speed) / (x0 - x1)
        if share > 1.:
            share = 1. + .85 * (share - 1.)
        return max(0., at[k] + (at[k+1] - at[k]) * share)
    def _base_left(self, pos, speed):
        # What the moves still take. Until they are read, the slicer's time without
        # its fixed time per head change, with about half of it at the print's speed
        if self.moves is not None:
            return self._moves_left(pos, speed)
        f = self.file
        changes = len(f['change_pos']) - bisect.bisect_left(f['change_pos'], pos)
        return max(0., self._slicer_left(pos) - f['change_time'] * changes) * (
            .5 + .5 / speed)
    # The start: heating, homing, purging and measuring before the first layer
    def _status(self, name, eventtime):
        found = self.printer.lookup_object(name, None)
        return found.get_status(eventtime) if found is not None else {}
    @staticmethod
    def _sound(name, seconds):
        # One odd print must not spoil what is remembered
        usual = STEP_TIMES[name]
        return round(min(3. * usual, max(.3 * usual, seconds)), 1)
    def _start_heads(self):
        # T1 to T6 in this print. They purge before the first layer
        f = self.file
        if not f['changes']:
            return [h for h in (self._head(),) if h]
        return sorted({self._physical(*c[1:]) for c in f['changes']} - {0})
    def _more_heads(self):
        return STEP_TIMES['purge_head'] * max(0, len(self._start_heads()) - 1)
    def _bed_wait(self, eventtime):
        # Seconds until the bed is warm. Its own measured rate, if there is one
        bed = self._status('heater_bed', eventtime)
        cold = bed.get('target', 0.) - bed.get('temperature', 0.) - 2.
        if cold <= 0.:
            return 0.
        times = self._status('print_start', eventtime).get('bed_shape_times') or {}
        return cold * min(30., max(1., times.get('heat_per_degree') or 2.5))
    def _first_uses(self, pos, before=False):
        # A head pushes out some filament and wipes at its first change in a print.
        # The very first change is part of the start
        places = self.file['first_uses']
        i = bisect.bisect_left(places, pos)
        return i if before else len(places) - i
    def _follow_end(self, eventtime, stats, pos):
        # The last line of the file parks the heads. The print ends after it
        if pos >= self.file['last_line'] and stats['state'] == 'printing':
            if self.end_began is None:
                self.end_began = eventtime
            self.end_seen = eventtime
    def _end_left(self, eventtime):
        gone = 0. if self.end_began is None else eventtime - self.end_began
        return max(0., self.memory['steps']['end'] - gone)
    def _step_time(self, step, heads, settle):
        steps, name = self.memory['steps'], step['id']
        if name == 'purge':
            return (steps['purge_first'] + steps['purge_head'] * heads if heads
                    else 0.)
        if name == 'settle':
            return settle * 60.
        if name == 'scan' and 'uick' in step['title']:
            name = 'quick_scan'
        if name == 'home' and self.known_places is False:
            return steps['home'] + FULL_HOMING
        return steps.get(name, 0.)
    def _start_steps(self, eventtime):
        # The steps of print_start, also before it has made its list
        st = self._status('print_start', eventtime)
        if not st.get('on'):
            return None, 0.
        chosen = {o['id']: o['value'] for o in st.get('options') or []}
        settle = float(chosen.get('settle') or 0.)
        steps = st.get('steps')
        if not steps:
            quick = chosen.get('bed_scan') in ('quick', 'area')
            names = ['home', 'purge', 'bed', 'settle', 'level', 'height', 'scan',
                     'heat']
            if chosen.get('purge_time') != 'start':
                names.remove('purge')
            steps = [{'id': n, 'title': 'Quick' if quick else '', 'seconds': None}
                     for n in names]
        return steps, settle
    def _follow_start(self, eventtime, stats, pos):
        # Keeps the time that each step took
        if self.step_now == 'printing':
            return
        steps, settle = self._start_steps(eventtime)
        if bisect.bisect_right(self.file['layers'], pos):
            for step in steps or []:
                if step['seconds'] and (step['id'] != 'home'
                                        or self.known_places is not False):
                    self.steps_seen[step['id']] = (step['title'], step['seconds'])
            self.step_now = 'printing'
            return
        now = next((s['id'] for s in steps or [] if s['seconds'] is None), None)
        if now != self.step_now:
            # The first one began with the print, before the file was read
            self.step_began = (eventtime if self.step_now != ''
                               else eventtime - stats['total_duration'])
            self.step_now = now
    def _start_left(self, eventtime):
        steps, settle = self._start_steps(eventtime)
        # The bed heats during the first steps. Only "bed" waits for it
        wait = self._bed_wait(eventtime)
        gone = eventtime - self.step_began
        if steps is None:
            return max(wait, self.memory['start'] + self._more_heads() - gone)
        heads, left = len(self._start_heads()), 0.
        for step in steps:
            if step['seconds'] is None:
                seconds = self._step_time(step, heads, settle)
                if step['id'] == self.step_now:
                    seconds = max(0., seconds - gone)
                left += seconds
                if step['id'] == 'bed':
                    left = max(left, wait)
        return left
    def _learn_start(self):
        steps, heads = self.memory['steps'], len(self._start_heads())
        if self.end_began is not None and self.end_seen > self.end_began:
            self.steps_seen['end'] = ('', self.end_seen - self.end_began)
        if self.use_times:
            self.steps_seen['first_use'] = (
                '', sum(self.use_times) / len(self.use_times))
        for name, (title, seconds) in self.steps_seen.items():
            if name == 'scan' and 'uick' in title:
                name = 'quick_scan'
            if name == 'purge' and heads:
                # One head shows the fixed part, more heads the part for each
                if heads == 1:
                    name, seconds = 'purge_first', seconds - steps['purge_head']
                else:
                    name = 'purge_head'
                    seconds = (seconds - steps['purge_first']) / heads
            if (name in steps and name != 'settle'
                and seconds < 2. * STEP_TIMES[name]):
                # Longer than that had another cause, for example a cold bed
                steps[name] = self._sound(name, .5 * steps[name] + .5 * seconds)
    def _work_out(self, eventtime, stats, pos):
        f, speed = self.file, self.speed_now
        layer = bisect.bisect_right(f['layers'], pos)
        done = bisect.bisect_left(f['change_pos'], pos)
        shown = {'layer': layer, 'done': done, 'left': None, 'next': None,
                 'change_seconds': None}
        self.shown = shown
        ahead = next((i for i in range(done, len(f['changes']))), None)
        if layer == 1 and self.start_seen is None:
            self.start_seen = stats['total_duration']
        waiting = (self.moves is None and (self.reading or self.blocks)
                   and eventtime < self.child_began + SLICER_AFTER)
        if (self.moves is not None or f['times']) and not waiting:
            change = self._change_time(eventtime)
            pace, first_use = 1., self.memory['steps']['first_use']
            source = self.moves is not None
            if self.first is not None and self.first[3] != source:
                # The times of the moves came in the middle: count from here
                self.first = self.learned = None
            if self.first is not None:
                # Each part counts at the speed that it was printed with
                if pos > self.last_pos:
                    self.passed += max(0., self._base_left(self.last_pos, speed)
                                       - self._base_left(pos, speed))
                    self.last_pos = pos
            elif layer >= min(2, len(f['layers'])) and layer:
                # Not from layer 1: each head's first clean falls in it
                self.first = (stats['print_duration'], layer, done, source,
                              self._first_uses(pos, before=True))
                self.passed, self.last_pos = 0., pos
            if self._at_change(pos):
                # Learn nothing in the middle of a head change, only count down
                if self.change_began is None:
                    self.change_began = stats['print_duration']
                    self.is_first_use = pos in f['first_uses']
            else:
                if self.change_began is not None and self.is_first_use:
                    self.use_times.append(stats['print_duration']
                                          - self.change_began - change)
                self.change_began = None
            if self.change_began is not None:
                if self.learned is not None:
                    pace, change = self.learned
            elif self.first is not None:
                # What the print shows moves the two times, more so the longer it runs
                real = stats['print_duration'] - self.first[0]
                n, base = done - self.first[2], self.passed
                off = (real - base - change * n - first_use
                       * (self._first_uses(pos, before=True) - self.first[4]))
                doubt = .0009 * base**2 + .09 * n**2 + 900.
                pace = min(2., max(.5, 1. + .0009 * base * off / doubt))
                change = min(60., max(1., change + .09 * n * off / doubt))
                if self.learned is not None:
                    # Go there in about half a minute, so that the time doesn't jump
                    pace, change = (old + .04 * (new - old) for old, new in zip(
                        self.learned, (pace, change)))
                self.learned = (pace, change)
            left = lambda p: (pace * self._base_left(p, speed) + change
                              * (len(f['changes'])
                                 - bisect.bisect_left(f['change_pos'], p))
                              + first_use * self._first_uses(p))
            self.left_at = left
            start = self._start_left(eventtime) if not layer else 0.
            gone = (0. if self.change_began is None else
                    min(change + (first_use if self.is_first_use else 0.),
                        stats['print_duration'] - self.change_began))
            shown['left'] = (max(0., left(pos) - gone) + start
                             + self._end_left(eventtime))
            shown['change_seconds'] = round(change, 2)
            if ahead is not None:
                wait = left(pos) - left(f['changes'][ahead][0]) + start
                shown['next_in'] = max(0., wait)
        if ahead is not None:
            shown['next'] = self._physical(*f['changes'][ahead][1:])
    def next_uses(self, pos):
        # Seconds until each head is needed next, None for a head that isn't needed
        # again. Last: seconds until the next change that hasn't begun. Nothing at all
        # while the times are not known, or before layer 1
        f = self.file
        if (f is None or self.left_at is None or self.moves is None
            or not self.shown.get('layer')):
            return None
        uses, now, change = [None] * HEADS, self.left_at(pos), None
        gone = 0. if self.change_began is None else min(
            self.shown.get('change_seconds') or 0.,
            self.print_stats.get_status(self.reactor.monotonic())['print_duration']
            - self.change_began)
        for i in range(bisect.bisect_left(f['change_pos'], pos), len(f['changes'])):
            place, tool, direct = f['changes'][i]
            head = self._physical(tool, direct)
            new = 0 <= head < HEADS and uses[head] is None
            if new or change is None:
                wait = max(0., now - self.left_at(place) - gone)
                if place > pos and change is None:
                    change = wait
                if new:
                    uses[head] = 0. if place <= pos else wait
                if None not in uses and change is not None:
                    break
        return uses + [change]
    def kinds(self):
        # The material on each head, as far as the file says it
        f, kinds = self.file, [None] * HEADS
        if f is not None and f['changes']:
            direct = f['changes'][0][2]
            for tool, kind in f['kinds'].items():
                head = self._physical(int(tool), direct)
                if 0 <= head < HEADS:
                    kinds[head] = kind
        return kinds
    def file_pulls(self, pos):
        # (mm that the file itself pulls back before the change that comes, if it rams),
        # or None if that isn't known
        f = self.file
        i = bisect.bisect_left(f['change_pos'], pos) if f is not None else 0
        if f is None or f['before'] is None or i >= len(f['before']):
            return None
        return f['before'][i]
    # The pause
    def _pause_missed(self, pos):
        # Files with a TIMELAPSE_TAKE_FRAME line at each layer pause exactly there
        layers = self.file['layers']
        if self.pause_at > len(layers):
            return False
        mark = layers[self.pause_at - 1]
        late = 4000 if self.file['frames'] and self.frame_command else 0
        return pos > mark + late
    def _arm(self, layer):
        self.pause_at = layer
        if self.frame_command is None:
            # Not with register_command: it adds a layer around the command each time
            handlers = self.gcode.ready_gcode_handlers
            if 'TIMELAPSE_TAKE_FRAME' in handlers:
                self.frame_command = handlers['TIMELAPSE_TAKE_FRAME']
                handlers['TIMELAPSE_TAKE_FRAME'] = self._take_frame
    def _disarm(self):
        self.pause_at = 0
        if self.frame_command is not None:
            handlers = self.gcode.ready_gcode_handlers
            handlers['TIMELAPSE_TAKE_FRAME'] = self.frame_command
            self.frame_command = None
    def _take_frame(self, gcmd):
        self.frame_command(gcmd)
        if getattr(self.pauses, 'is_paused', False):
            # The timelapse stopped for a photo and resumes by itself. The pause
            # comes a few lines later, from _check
            return
        if (self.pause_at and self.file is not None and not self.pausing
            and self.sdcard.is_cmd_from_sd()
            and self.pause_at <= len(self.file['layers'])
            and self.sdcard.get_status(self.reactor.monotonic())['file_position']
                >= self.file['layers'][self.pause_at - 1]):
            self._pause(self.gcode.run_script_from_command)
    def _pause(self, run):
        layer, self.pausing = self.pause_at, True
        try:
            self._disarm()
            self.gcode.respond_info("Paused before layer %d, as you asked"
                                    % (layer,))
            run("PAUSE")
        finally:
            self.pausing = False
    cmd_LAYER_PAUSE_help = ("Pause before a layer: LAYER=number, NEXT=1 for the"
                            " next one, OFF=1 to forget it")
    def cmd_LAYER_PAUSE(self, gcmd):
        if gcmd.get_int('OFF', 0):
            self._disarm()
            gcmd.respond_info("Pause at a layer: off")
            return
        layer, coming = gcmd.get_int('LAYER', None, minval=2), gcmd.get_int(
            'NEXT', 0)
        if layer is None and not coming:
            gcmd.respond_info("Pause at a layer: %s" % (
                "before layer %d" % self.pause_at if self.pause_at else "off"))
            return
        if self.file is None or not self.file['layers']:
            raise gcmd.error("LAYER_PAUSE needs a print that is running and a file"
                             " with layers in it. Try again in a moment")
        pos = self.sdcard.get_status(self.reactor.monotonic())['file_position']
        now = bisect.bisect_right(self.file['layers'], pos)
        if layer is None:
            layer = max(2, now + 1)
        if layer <= now:
            raise gcmd.error("Layer %d has started already. This is layer %d"
                             % (layer, now))
        if layer > len(self.file['layers']):
            raise gcmd.error("This print has only %d layers"
                             % (len(self.file['layers']),))
        self._arm(layer)
        gcmd.respond_info("The print will pause before layer %d" % (layer,))
    # Spools
    cmd_SPOOL_LEFT_help = ("Tell the printer how much filament a spool holds:"
                           " HEAD=0 to 6 and GRAMS=, or GRAMS=OFF to stop counting")
    def cmd_SPOOL_LEFT(self, gcmd):
        head = gcmd.get_int('HEAD', None, minval=0, maxval=HEADS - 1)
        if head is not None:
            grams = gcmd.get('GRAMS').strip().upper()
            if grams == 'OFF':
                self.memory['spools'][head] = None
            else:
                self.memory['spools'][head] = gcmd.get_float(
                    'GRAMS', minval=0., maxval=20000.)
            self._save()
        gcmd.respond_info("Filament left: " + ", ".join(
            "T%d %s" % (i, "not counted" if g is None else "%d g" % g)
            for i, g in enumerate(self.memory['spools'])))
    cmd_PRINT_AHEAD_help = "Show the end time, the next head and the filament needed"
    def cmd_PRINT_AHEAD(self, gcmd):
        st = self.get_status(self.reactor.monotonic())
        if st['state'] != 'ready':
            gcmd.respond_info("Print ahead: " + {
                'idle': "nothing is printing", 'reading': "reading the file",
                'failed': self.problem}[st['state']])
            return
        msg = ["Layer %d of %d" % (st['layer'], st['layers'])]
        if st['finish']:
            msg.append("Ends at %s, in %d min" % (
                time.strftime('%H:%M', time.localtime(st['finish'])),
                st['time_left'] // 60))
        if st['next_head'] is not None:
            msg.append("Next head T%d%s, %d changes to go" % (
                st['next_head'], "" if st['next_in'] is None
                else " in about %d s" % st['next_in'], st['changes_left']))
        if st['needs']:
            msg.append("Still needed: " + ", ".join(
                "T%d %.1f g" % (i, g) for i, g in enumerate(st['needs']) if g))
        gcmd.respond_info('\n'.join(msg))
    # The file with what is remembered
    def _read_saved(self):
        try:
            with open(self.save_file, 'r') as f:
                saved = json.load(f)
            change = {l: float(saved['change'].get(l, s))
                      for l, s in CHANGE_TIME.items()}
            spools = [None if g is None else float(g) for g in saved['spools']]
            start = float(saved['start'])
            if 'steps' not in saved:
                # Versions 1 and 2 measured the head changes against the slicer's
                # times, which leave out part of the movement
                change = dict(CHANGE_TIME)
            steps = dict(STEP_TIMES)
            for name, seconds in saved.get('steps', {}).items():
                if name in steps:
                    steps[name] = self._sound(name, float(seconds))
            if len(spools) != HEADS or not all(
                1. <= c <= 60. for c in change.values()):
                raise ValueError("wrong values")
        except FileNotFoundError:
            return
        except Exception:
            logging.exception("print_ahead: can't read the saved values")
            return
        self.memory = {'change': change, 'spools': spools, 'steps': steps,
                       'start': min(1800., max(0., start))}
    def _save(self):
        # Writing waits for the disk, so it isn't done in Klipper's own thread
        self.dirty = False
        threading.Thread(target=self._write, args=(json.dumps(self.memory),),
                         daemon=True).start()
    def _write(self, text):
        with self.write_lock:
            try:
                with open(self.save_file + '.new', 'w') as f:
                    f.write(text + '\n')
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(self.save_file + '.new', self.save_file)
            except Exception:
                logging.exception("print_ahead: can't save")
    def get_status(self, eventtime):
        f, s = self.file, self.shown
        spools = [None if g is None else round(g, 1)
                  for g in self.memory['spools']]
        if f is None or not s:
            return {'state': ('failed' if self.problem and self.name else
                              'reading' if self.name else 'idle'),
                    'layer': None, 'layers': None, 'time_left': None,
                    'finish': None, 'next_head': None, 'next_in': None,
                    'changes_left': None, 'change_seconds': None,
                    'needs': None, 'low': [], 'spools': spools,
                    'pause_at': self.pause_at or None}
        needs = self._needs()
        left, wait = s['left'], s.get('next_in')
        return {'state': 'ready', 'layer': s['layer'], 'layers': len(f['layers']),
                'time_left': None if left is None else round(left),
                'finish': None if left is None else round(time.time() + left),
                'next_head': s['next'],
                'next_in': None if wait is None else round(wait),
                'changes_left': len(f['changes']) - s['done'],
                'change_seconds': s['change_seconds'],
                'needs': None if needs is None else [round(n, 1) for n in needs],
                'low': self._low(needs), 'spools': spools,
                'pause_at': self.pause_at or None}

def load_config(config):
    return PrintAhead(config)

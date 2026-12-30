# Flow and K factor calibration for the Sovol M1D, made and printed by the printer.
# Version 12: flow normal goes down in steps of 0.01, YOLO goes both ways
# in steps of 0.002. The path wipes, lifts and goes round the patches like a slicer
#
# FLOW_TEST and K_TEST write a small print file for one head and start it like any
# other print, so pause, cancel, the bed scan and the checks work as usual. After the
# print, CALIBRATION_PICK takes the value of the best patch. The values are absolute:
# a flow of 0.94 here is a "Flow ratio" of 0.94 in the slicer, and K is its "Pressure
# advance". The same line shapes and spacing as in OrcaSlicer make this true.
#
# This file is an addition. It changes none of Sovol's files. It is only loaded if the
# configuration has a [flow_test] section (see flow_test.cfg).
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, logging, math, os, time

HEIGHT_1, HEIGHT = .24, .2
CENTRE = (180., 150.)           # T0 and T1 to T6 both reach all of the test
RADIUS = 10.
PITCH = (22.5, 38.)             # from patch to patch
RETRACT, WIPE, HOP = 1., 4., .4 # mm, as in the slicer's files for the M1D
FILAMENT = math.pi * 1.75**2 / 4.
# The K test has the lines, speeds and places of the line test in OrcaSlicer: a slow, a
# fast and a slow part (mm, mm/s), lines of 0.6 mm, the numbers on a strip beside them
PARTS = ((20., 15.), (40., 159.), (20., 15.))
K_LINE, K_FAST = .6, 159.
# At a change of speed the feeder gets K x acceleration on top. With K 0.08 that is
# 25 mm/s, less than a retraction. Above it, half the acceleration gives the same speed
K_RANGES = (0., 5000), (.08, 2500)
LINES = 3.5                     # from line to line, the lowest K in front
STRIP = 24.                     # width of the strip
STEM = 1.4                      # from the bar to the top of a number
TONGUE = 3.6                    # length of the place behind a disc for starts and ends
STREET = 15.4                   # the way for the nozzle, this far behind each row
# The parts of each digit. t, m, b: top to bottom, l, c, r: left to right. The number
# hangs on the first point. * leaves the width of a line free, so that the nozzle can
# go round the whole digit in one line
DIGITS = {'0': 'tc-tl tl-ml ml-bl bl-br br-mr mr-tr tr-tc*',
          '1': 'tc-tl tc-mc mc-bc bc-bl bc-br',
          '2': 'tc-tl tc-tr tr-mr mr-ml ml-bl bl-br',
          '3': 'tc-tl tc-tr tr-mr mr-ml mr-br br-bl',
          '4': 'tr-mr mr-ml ml-tl mr-br',
          '5': 'tc-tr tc-tl tl-ml ml-mr mr-br br-bl',
          '6': 'tc-tr tc-tl tl-ml ml-mr mr-br br-bl* ml-bl',
          '7': 'tc-tl tc-tr tr-mr mr-br',
          '8': 'tc-tl tl-ml ml-mr* ml-bl bl-br br-mr mr-tr tr-tc*',
          '9': 'tc-tl tl-ml ml-mr* tc-tr tr-mr mr-br br-bl'}
# Step, how many below the start, how many above it, columns
# The K numbers: strokes on a grid of 2 x 4 mm
STROKES = {'0': ((0, 4, 2, 4, 2, 0, 0, 0, 0, 3.8),), '1': ((1, 4, 1, 0),),
           '2': ((0, 4, 2, 4, 2, 2, 0, 2, 0, 0, 2, 0),),
           '3': ((0, 4, 2, 4, 2, 0, 0, 0), (0, 2, 1.8, 2)),
           '4': ((0, 4, 0, 2, 1.8, 2), (2, 4, 2, 0)),
           '5': ((2, 4, 0, 4, 0, 2, 2, 2, 2, 0, 0, 0),),
           '6': ((2, 4, 0, 4, 0, 0, 2, 0, 2, 2, .2, 2),), '7': ((0, 4, 2, 4, 2, 0),),
           '8': ((2, 2, 0, 2, 0, 0, 2, 0, 2, 4, 0, 4, 0, 2.2),),
           '9': ((2, 2, 0, 2, 0, 4, 2, 4, 2, 0, 0, 0),), '.': ((0, 0, 0, 1),)}
STEPS = {'flow': {'normal': (.01, 5, 0, 3), 'yolo': (.002, 3, 3, 4)},
         'k': {'normal': (.005, 0, 16, 17), 'yolo': (.002, 0, 40, 41)}}
FIRST = {'flow': 'normal', 'k': 'yolo'}      # the step without STEP=
LIMITS = {'flow': (.5, 1.5), 'k': (0., .16)}

def area(width, height):
    return (width - height) * height + math.pi * height**2 / 4.

def spacing(width, height):
    return width - height * (1. - math.pi / 4.)

def values(kind, step, start):
    size, below, above, columns = STEPS[kind][step]
    low, high = LIMITS[kind]
    if kind == 'k':             # 0 to 0.08, for soft filament 0.08 to 0.16
        start = K_RANGES[start > .0699][0]
    out = [round(start + size * i, 3) for i in range(-below, above + 1)]
    if kind == 'flow':
        out.reverse()           # the highest value first
    return [v for v in out if low <= v <= high]

def label(kind, value):
    # As on the plate: 941 is a flow of 0.941. K is written in full
    return "%03d" % (round(value * 1000) % 1000) if kind == 'flow' \
        else "%g" % round(value, 3)

def shown(kind, value):
    # 0.94 for a flow in whole hundredths, else 0.943
    if kind == 'flow' and round(value * 1000) % 10 == 0:
        return "%.2f" % value
    return "%.3f" % value

def places(kind, step, vals):
    # Middle of each patch, and which row and column it is in, from the front left
    columns = STEPS[kind][step][3]
    if kind == 'k':
        # Where each line begins, the lowest K in front
        return [(CENTRE[0] - 50., CENTRE[1] + (i - (len(vals) - 1) / 2.) * LINES)
                for i in range(len(vals))]
    rows = int(math.ceil(len(vals) / float(columns)))
    out = []
    for i in range(len(vals)):
        row, col = divmod(i, columns)
        n = min(columns, len(vals) - row * columns)
        out.append((CENTRE[0] + (col - (n - 1) / 2.) * PITCH[0],
                    CENTRE[1] + ((rows - 1) / 2. - row) * PITCH[1]))
    return out

class Writer:
    # Turns lines and arcs into G-code and adds up the time and the filament
    def __init__(self):
        self.out = []
        self.x = self.y = self.z = 0.
        self.height = None      # where the nozzle is. None: high above the bed
        self.flow = 1.
        self.seconds = self.used = 0.
        self.accel = 6000.
        self.retracted = False
        self.trail = []         # the last points that were printed, for the wipe
    def add(self, *lines):
        self.out.extend(lines)
    def take(self):
        text = "\n".join(self.out)
        self.out = []
        return text + "\n" if text else ""
    def limit(self, accel):
        self.accel = accel
        self.add("SET_VELOCITY_LIMIT ACCEL=%d" % accel)
    def _to_height(self, z):
        if self.height is None or abs(self.height - z) > .0005:
            self.add("G1 Z%.3f F1200" % z)
            self.seconds += .03
            self.height = z
    def lift(self):
        # The end of a line: pull back, wipe over what was just printed, go up
        if self.retracted:
            return
        self.add("G1 E-%.1f F%d" % (RETRACT, 1800))
        self.retracted = True
        self.seconds += RETRACT / 30.
        left = WIPE
        for x, y in self.trail[-2::-1]:
            far = math.hypot(x - self.x, y - self.y)
            if far < .01:
                continue
            part = min(1., left / far)
            self.x += (x - self.x) * part
            self.y += (y - self.y) * part
            self.add("G1 X%.3f Y%.3f F9000" % (self.x, self.y))
            left -= far * part
            self.seconds += far * part / 150.
            if left < .01:
                break
        self.trail = []
        if self.height is not None:
            self._to_height(self.height + HOP)
    def go(self, x, y, via=()):
        far = math.hypot(x - self.x, y - self.y)
        if not self.retracted and far < .01:
            return
        if far > 2. or via:
            self.lift()
        if self.retracted and self.height is not None:
            self._to_height(max(self.height, self.z + HOP))
        for px, py in tuple(via) + ((x, y),):
            far = math.hypot(px - self.x, py - self.y)
            if far < .01:
                continue
            self.add("G1 X%.3f Y%.3f F24000" % (px, py))
            self.seconds += far / 400. + .05
            self.x, self.y = px, py
        self._to_height(self.z)
        if self.retracted:
            self.add("G1 E%.1f F%d" % (RETRACT, 1800))
            self.seconds += RETRACT / 30.
            self.retracted = False
        self.trail = [(self.x, self.y)]
    def _feed(self, length, width, height, speed, share=1.):
        e = length * area(width, height) * self.flow * share / FILAMENT
        self.used += e
        self.seconds += length / speed + (min(speed / self.accel,
                                              math.sqrt(length / self.accel)))
        return e
    def line(self, x, y, width, height, speed, share=1.):
        far = math.hypot(x - self.x, y - self.y)
        if far < .01:
            return
        e = self._feed(far, width, height, speed, share)
        self.add("G1 X%.3f Y%.3f E%.5f F%d" % (x, y, e, speed * 60))
        self.x, self.y = x, y
        self.trail = self.trail[-5:] + [(x, y)]
    def arc(self, x, y, cx, cy, width, height, speed, share=1., way=1):
        # Round cx, cy. way: 1 against the clock, -1 with the clock
        i, j = cx - self.x, cy - self.y
        r = math.hypot(i, j)
        end = math.atan2(y - cy, x - cx)
        turn = way * (end - math.atan2(-j, -i)) % (2. * math.pi)
        e = self._feed(turn * r, width, height, speed, share)
        self.add("G%d X%.3f Y%.3f I%.3f J%.3f E%.5f F%d"
                 % (3 if way > 0 else 2, x, y, i, j, e, speed * 60))
        back = way * min(turn, (WIPE + .5) / max(r, .1))
        self.trail = [(cx + r * math.cos(end - back * n / 8.),
                       cy + r * math.sin(end - back * n / 8.))
                      for n in range(8, -1, -1)]
        self.x, self.y = x, y
    def jump(self, x, y):
        # To the next line of the K test: pull back and lift, because the end of a line
        # can curl up, but no wipe over the line
        if not self.retracted:
            self.add("G1 E-%.1f F%d" % (RETRACT, 1800))
            self.seconds += RETRACT / 30.
        self._to_height(max(self.height or 0., self.z + HOP))
        self.add("G1 X%.3f Y%.3f F24000" % (x, y))
        self._to_height(self.z)
        self.add("G1 E%.1f F%d" % (RETRACT, 1800))
        self.seconds += math.hypot(x - self.x, y - self.y) / 400. + .05 + RETRACT / 30.
        self.retracted = False
        self.x, self.y = x, y
        self.trail = [(x, y)]
    def skip(self, x, y):
        # A short move inside a disc that is not finished: no need to pull back
        far = math.hypot(x - self.x, y - self.y)
        self.add("G1 X%.3f Y%.3f F24000" % (x, y))
        self.seconds += far / 400. + .03
        self.x, self.y = x, y

def turning(w, cx, cy, start, end, r0, r1, width, height, speed, share=1.):
    # From angle start to angle end (in turns), while the radius goes from r0 to r1.
    # Klipper makes pieces of 1 mm from an arc, too rough near the middle of a disc:
    # there it gets short lines
    way = 1 if end > start else -1
    at, size = start, abs(end - start)
    if size < 1e-6:
        return
    while at * way < end * way - 1e-9:
        here = r0 + (r1 - r0) * abs(at - start) / size
        step = 1. / 8. if here > 2. else 1. / max(12., 2. * math.pi * here / .35)
        at = end if abs(end - at) < step * 1.01 else at + way * step
        r = r0 + (r1 - r0) * abs(at - start) / size
        x = cx + r * math.cos(2. * math.pi * at)
        y = cy + r * math.sin(2. * math.pi * at)
        v = min(speed, 20.) if here < 2. else speed
        if step < 1. / 8.:
            w.line(x, y, width, height, v, share)
            continue
        # The middle of the arc: on the line between both ends, nearest to cx, cy
        nx, ny = w.y - y, x - w.x
        far = math.hypot(nx, ny)
        nx, ny = nx / far, ny / far
        mx, my = (w.x + x) / 2., (w.y + y) / 2.
        far = (cx - mx) * nx + (cy - my) * ny
        w.arc(x, y, mx + far * nx, my + far * ny, width, height, v, share, way)

def top(w, cx, cy, r, width, height, z):
    # The last two layers in one line, so that the nozzle never travels over the disc:
    # a closed ring at the edge and in to the middle, one layer up, and out again.
    # The lines of the last layer lie between those below, everywhere the same
    s = spacing(width, height)
    turning(w, cx, cy, .25, 1.25, r, r, width, height, 80.)
    # The turn after the ring gets wider, as the room between ring and spiral does
    turning(w, cx, cy, 1.25, 1.5, r, r - s * .625, width, height, 100., .125)
    for n in range(6):
        turning(w, cx, cy, 1.5 + n / 8., 1.625 + n / 8., r - s * (.625 + n / 16.),
                r - s * (.6875 + n / 16.), width, height, 100., (n + 2.5) / 8.)
    end = 1.25 + r / s
    turning(w, cx, cy, 2.25, end, r - s, 0., width, height, 100.)
    w.z = z
    w._to_height(z)
    turning(w, cx, cy, end + .5, end + 1. - r / s, 0., r - s / 2., width, height, 100.)

def tongue(w, x, y, layer, width, height, speed):
    # Every line of a disc begins here, behind it. Plastic that hangs on the nozzle
    # stays here
    s = spacing(width, height) * (1 if layer % 2 else -1)
    near, far = y + RADIUS + .15, y + RADIUS + TONGUE - .25 * (layer % 3)
    w.line(x - s, near, width, height, speed)
    w.line(x, near, width, height, speed)
    w.line(x, far, width, height, speed)
    w.line(x + s, far, width, height, speed)
    w.line(x + s, near, width, height, speed)

def outline(digit, x, y, wide, high, half):
    # Once round a digit that hangs on the point x, y, down on its left and up on its
    # right side, half a line away from the middle of its parts
    def point(name):
        return ((x0 + 'lcr'.index(name[1]) * wide / 2.),
                y - STEM - 'tmb'.index(name[0]) * high / 2.)
    parts = [p.split('-') for p in DIGITS[digit].split()]
    x0 = x - 'lcr'.index(parts[0][0][1]) * wide / 2.
    ways = {}
    def join(a, b):
        ways.setdefault(a, []).append(b)
        ways.setdefault(b, []).append(a)
    join((round(x, 3), round(y, 3)), tuple(round(v, 3) for v in point(parts[0][0])))
    for a, b in parts:
        p, q = point(a), point(b)
        if b.endswith('*'):
            far = math.hypot(q[0] - p[0], q[1] - p[1])
            q = tuple(m + (n - m) * (1. - 4. * half / far) for m, n in zip(p, q))
        join(tuple(round(v, 3) for v in p), tuple(round(v, 3) for v in q))
    start = at = (round(x, 3), round(y, 3))
    to = ways[start][0]
    out = [(x - half, y)]
    def unit(a, b):
        far = math.hypot(b[0] - a[0], b[1] - a[1])
        return (b[0] - a[0]) / far, (b[1] - a[1]) / far
    while to != start:
        u = unit(at, to)
        side = u[1], -u[0]              # to the right of the way
        # The next part: the first one from the right, and back only at an end
        def order(p):
            v = unit(to, p)
            ahead, right = v[0] * u[0] + v[1] * u[1], v[0] * side[0] + v[1] * side[1]
            return 3 if ahead < -.5 else 0 if right > .5 else 1 if ahead > .5 else 2
        after = min(ways[to], key=order)
        turn, v = order(after), unit(to, after)
        if turn == 3:
            for k in (1., -1.):
                out.append((to[0] + half * (k * side[0] + u[0]),
                            to[1] + half * (k * side[1] + u[1])))
        elif turn != 1:
            out.append((to[0] + half * (side[0] + v[1]),
                        to[1] + half * (side[1] - v[0])))
        at, to = to, after
    return out + [(x + half, y)]

def number_bar(w, left, right, y, lines, marks, wide, high, width, height, speed):
    # Lines to and fro from y down, the last one from left to right with the numbers
    # hanging on it. All in one line, flat on the plate: easy to read, and no starts
    # and ends that can pull the numbers off. marks: middle and text of each number
    s = spacing(width, height)
    if not w.retracted:
        w.line(w.x, y, width, height, speed)
    for n in range(lines - 1, -1, -1):
        side, other = (left, right) if n % 2 else (right, left)
        if n < lines - 1:
            w.line(other, y, width, height, speed)
        elif w.retracted:
            w.go(other, y)
        if n == 0:
            for middle, text in marks:
                for k, digit in enumerate(text):
                    x = middle + (k - (len(text) - 1) / 2.) * (wide + 2.)
                    x += {'4': wide / 2.}.get(digit, 0.)
                    for px, py in outline(digit, x, y, wide, high, s / 2.):
                        w.line(px, py, width, height, speed)
        w.line(side, y, width, height, speed)
        y -= s
    # Wipe on the bar, not on the last number
    w.trail = [(right - 5., w.y + s), (right, w.y + s), (right, w.y)]

def hatch(w, inside, edge, angle, gap, width, height, speed):
    # Lines to and fro, the first and the last one exactly at the edges. inside(d)
    # gives where the line at distance d begins and ends. The lines are a little
    # nearer to or further from each other than gap, and get that much more or less
    # plastic, so the filled part has exactly the right amount
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    count = max(1, int(round(2. * edge / gap)))
    share = 2. * edge / count / gap
    for i in range(count + 1):
        d = -edge + i * 2. * edge / count
        a, b = inside(d) if i % 2 else inside(d)[::-1]
        for n, u in enumerate((a, b)):
            x, y = inside.x + u * c - d * s, inside.y + u * s + d * c
            if i == n == 0 and math.hypot(x - w.x, y - w.y) > 2.:
                w.skip(x, y)
            else:
                w.line(x, y, width, height, speed, share)

class Disc:
    def __init__(self, x, y, r):
        self.x, self.y, self.r = x, y, r
    def __call__(self, d):
        u = math.sqrt(max(0., self.r**2 - d**2))
        return -u, u

def street(w, spots, x, y):
    # The way to the tongue of a disc, never over another disc or a number. Streets
    # are behind each row, beside each disc, and at the left side of all of them
    lane = PITCH[0] / 2.
    outer = min(p[0] for p in spots) - lane
    back = max(p[1] for p in spots) + STREET
    rows = sorted(set(p[1] for p in spots))
    if w.y < rows[0] - RADIUS - 11.:            # from the line in front of the test
        way, row = ((outer, w.y),), None
    else:
        row = min(rows, key=lambda q: abs(w.y - 1. - q))
        if w.y < row:                           # from the end of a number
            side = min((p[0] + lane for p in spots if p[1] == row and p[0] < w.x),
                       key=lambda q: abs(q - w.x))
            way = (side, w.y), (side, row + STREET)
        else:                                   # from a tongue
            way = ((w.x, row + STREET),)
    if row != y:
        if row is not None:
            way += ((outer, row + STREET),)
        way += ((outer, min(back, y + STREET)),)
    return way + ((x, y + STREET),)

def flow_patch(w, layer, x, y, value, text, spots):
    h = HEIGHT_1 if layer == 1 else HEIGHT
    line, speed = (.5, 30.) if layer == 1 else (.45, 40.)
    w.lift()
    w.flow = value
    side = -1 if layer % 2 else 1
    w.go(x + side * spacing(line, h), y + RADIUS + TONGUE - .25 * (layer % 3),
         street(w, spots, x, y))
    tongue(w, x, y, layer, line, h, speed)
    if layer == 5:
        w.line(x, y + RADIUS - .26, line, h, speed)
        top(w, x, y, RADIUS - .26, .48, h, w.z + h)
        w.line(x, y + RADIUS + TONGUE - .6, .45, h, 60.)
        w.trail = [(x, y + RADIUS + .4), (w.x, w.y)]    # wipe on the tongue
        w.lift()
        w.z -= h                # the next disc begins one layer lower
        return
    # The ring, then the filling from the back to the front. Layer 2 is mostly air
    width = .5 if layer == 1 else .42
    r = RADIUS - width / 2.
    line, gap, speed, angle = {
        1: (.5, None, 30., 180.), 2: (.45, .45 / .35, 150., 180.),
        3: (.48, None, 90., 210.), 4: (.48, None, 120., 150.)}[layer]
    gap = gap or spacing(line, h)
    w.line(x, y + r, width, h, min(speed, 80.))
    turning(w, x, y, .25, 1.25, r, r, width, h, min(speed, 80.))
    between = (spacing(width, h) + spacing(line, h)) / 2. - .07
    hatch(w, Disc(x, y, r - between + .12), r - between, angle, gap, line, h, speed)
    front = y - RADIUS - .2
    if layer < 3:
        number_bar(w, x - 8.5, x + 8.5, front, 4, ((x, text),), 3.6, 8.,
                   .5, h, 30. if layer == 1 else 40.)
    else:       # end on the bar of the number
        if abs(w.x - x) > 1.:
            w.skip(x, y - RADIUS + 1.)
        w.line(x, front - .4, .45, h, 60.)
        w.line(x + 7., front - .4, .45, h, 60.)

def k_lines(w, spots, vals, height):
    # A long line at K 0 along the beginning of all lines and one along their end, and
    # the lines from the front to the back. A line with the right K is even all along
    def pressure(k):
        w.add("SET_PRESSURE_ADVANCE ADVANCE=%.4f" % k)
    slow = PARTS[0][1]
    front, back = spots[0][1], spots[-1][1] + LINES
    length = sum(part for part, speed in PARTS)
    pressure(0.)
    w.jump(spots[0][0], back)
    w.line(spots[0][0], front, K_LINE, height, slow)
    for i, ((x, y), k) in enumerate(zip(spots, vals)):
        pressure(k)
        w.jump(x, y)
        for part, speed in PARTS:
            w.line(w.x + part, y, K_LINE, height, speed)
        if i == 0:
            pressure(0.)
            w.line(x + length, back, K_LINE, height, slow)
        yield

def k_strip(w, x, front, back, height):
    # A solid strip below the numbers: two lines around it and a filling at 45 degrees,
    # all in one line
    s = spacing(K_LINE, height)
    w.lift()
    for n in range(2):
        a, b, c, d = x + n * s, x + STRIP - n * s, front + n * s, back - n * s
        if n:
            w.line(a, c, K_LINE, height, K_FAST)
        else:
            w.go(a, c)
        for px, py in ((a, d), (b, d), (b, c), (a + (0. if n else s), c)):
            w.line(px, py, K_LINE, height, K_FAST)
    # The corners of the filling. A line at distance d has x + y = a + c + d
    a, b, c, d = a + s * .9, b - s * .9, c + s * .9, d - s * .9
    count = int(((b - a) + (d - c)) / (s * math.sqrt(2.)))
    for i in range(1, count + 1):
        far = i * ((b - a) + (d - c)) / (count + 1.)
        ends = [(a + max(0., far - (d - c)), c + min(d - c, far)),
                (a + min(b - a, far), c + max(0., far - (b - a)))]
        for px, py in ends if i % 2 else ends[::-1]:
            w.line(px, py, K_LINE, height, K_FAST)
        if i % 30 == 0:
            yield

def k_numbers(w, x, spots, texts, height):
    # On the strip, one for every second line
    for (_, y), text in list(zip(spots, texts))[::2]:
        at = x
        for digit in text:
            for stroke in STROKES[digit]:
                points = [(at + stroke[i], y - 2. + stroke[i + 1])
                          for i in range(0, len(stroke), 2)]
                w.jump(*points[0])
                for px, py in points[1:]:
                    w.line(px, py, .4, height, 30.)
            at += 2. if digit == '.' else 4. if digit == text[0] == '0' and at == x \
                else 3.
        yield

def build(kind, step, head, temp, bed, start, flow, k, printing_accel=6000,
          total=None):
    # The print file, in pieces, so that the printer never waits long for one
    vals = values(kind, step, start)
    spots = places(kind, step, vals)
    texts = [label(kind, v) for v in vals]
    layers = 5 if kind == 'flow' else 2    # the last one of flow is two in one line
    w = Writer()
    w.add("; generated by M1D Unleashed flow_test, %s %s" % (kind, step),
          "; total layer number: %d" % layers,
          "; nozzle_temperature = %s" % ",".join(["%d" % temp] * 7),
          "; nozzle_temperature_initial_layer = %s"
          % ",".join(["%d" % temp] * 7),
          "SET_PRINT_STATS_INFO TOTAL_LAYER=%d" % layers,
          "M140 S%d" % bed, "M190 S%d" % bed, "G28", "START_PRINT", "M400",
          "G90", "G21", "M83", "G91", "G1 Z2 F1800", "M400", "G90",
          "_T_INNER T=%d MAP=0" % head,
          "M109 S%d T%d MAP=0" % (temp, head), "M221 S100", "M106 S0",
          # A slicer file can leave another value behind
          "SET_VELOCITY_LIMIT SQUARE_CORNER_VELOCITY=5",
          "SET_PRESSURE_ADVANCE ADVANCE=%.4f" % k)
    yield w.take(), w
    def progress():
        if total:
            w.add("M73 P%d R%d" % (min(99, 100. * w.seconds / total),
                                   math.ceil((total - w.seconds) / 60.)))
    for layer in range(1, layers + 1):
        w.lift()
        w.z = round(HEIGHT_1 + (layer - 1) * (HEIGHT if kind == 'flow' else HEIGHT_1),
                    3)
        w.add(";LAYER_CHANGE", ";Z:%.3f" % w.z,
              "SET_PRINT_STATS_INFO CURRENT_LAYER=%d" % layer,
              "TIMELAPSE_TAKE_FRAME", "G92 E0")
        progress()
        if layer == 1:
            w.limit(3000)
            # A line in front of the test, so that the first patch starts full
            x0 = min(p[0] for p in spots)
            y0 = min(p[1] for p in spots) - (28. if kind == 'flow' else 10.)
            w.go(x0 + 60., y0)
            w.flow = flow if kind == 'k' else start
            w.line(x0 + 45., y0, .5, HEIGHT_1, 12., 2.)    # fills an empty nozzle
            w.line(x0, y0, .5, HEIGHT_1, 30.)
        if layer == 2 and kind == 'flow':
            w.limit(printing_accel)
            w.add("M106 S204")
        if kind == 'k':
            w.flow = flow
            strip = spots[0][0] + sum(p[0] for p in PARTS) + .6
            if layer == 1:
                w.lift()
                w.limit(K_RANGES[vals[0] > 0.][1])
                for piece in k_lines(w, spots, vals, HEIGHT_1):
                    progress()
                    yield w.take(), w
                w.lift()
                w.add("SET_PRESSURE_ADVANCE ADVANCE=%.4f" % k)
                pieces = k_strip(w, strip, spots[0][1] - LINES, spots[-1][1] + LINES,
                                 HEIGHT_1)
            else:
                pieces = k_numbers(w, strip + 3.6, spots, texts, HEIGHT_1)
            for piece in pieces:
                progress()
                yield w.take(), w
            continue
        for v, (x, y), text in zip(vals, spots, texts):
            flow_patch(w, layer, x, y, v, text, spots)
            progress()
            yield w.take(), w
    w.lift()
    w.add("G1 Z%.3f F1200" % (w.z + 5.),
          "SET_PRESSURE_ADVANCE ADVANCE=%.4f" % k, "END_PRINT",
          "; filament used [mm] = %.1f" % w.used,
          "; estimated printing time (normal mode) = %dm %ds"
          % divmod(int(w.seconds), 60))
    yield w.take(), w

class FlowTest:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.default_temp = config.getint('temperature', 220, minval=170, maxval=300)
        self.default_bed = config.getint('bed_temperature', 55, minval=0, maxval=120)
        self.default_flow = config.getfloat('flow', .96, minval=.5, maxval=1.5)
        self.default_k = config.getfloat('k', .04, minval=0., maxval=.2)
        self.default_accel = config.getint('acceleration', 6000, minval=1000,
                                           maxval=10000)
        self.folder = os.path.expanduser(
            config.getsection('virtual_sdcard').get('path'))
        self.save_file = os.path.join(os.path.dirname(os.path.abspath(
            self.printer.get_start_args()['config_file'])), 'flow_test.saved')
        saved = self._read_saved()
        self.now = saved.get('now') or {}
        self.results = saved.get('results') or {}
        if self.now.get('state') in ('making', 'printing'):
            self.now['state'] = 'cancelled'     # the printer restarted
        if self.now.get('state') == 'picked' and self.now.get('pick') is not None \
                and self.now['kind'] not in self.results.get(str(self.now['head']), {}):
            self._keep()                        # chosen with version 7 or older
        self.timer = None
        self.before = None      # what the test changes, as it was before
        self.marks = []         # bytes of the file, seconds of the print
        self.seen = False
        for name in ('FLOW_TEST', 'K_TEST', 'CALIBRATION_PICK',
                     'CALIBRATION_CLEAR'):
            self.gcode.register_command(name, getattr(self, 'cmd_' + name),
                                        desc=getattr(self, 'cmd_%s_help' % name))
    def _read_saved(self):
        try:
            with open(self.save_file) as f:
                saved = json.load(f)
            return saved if isinstance(saved, dict) else {}
        except (IOError, OSError):
            return {}
        except ValueError:
            logging.warning("flow_test: %s can't be read", self.save_file)
            return {}
    def _save(self):
        try:
            with open(self.save_file + '.new', 'w') as f:
                json.dump({'now': self.now, 'results': self.results}, f)
            os.rename(self.save_file + '.new', self.save_file)
        except (IOError, OSError) as e:
            logging.warning("flow_test: couldn't save: %s", e)
    def _keep(self):
        # Every choice counts for this head at once, also in the next test and after a
        # restart. _step says how exact it is, _end that a better one can be outside
        now, kind = self.now, self.now['kind']
        best = self.results.setdefault(str(now['head']), {})
        best.update({kind: now['pick'], kind + '_temp': now['temp'],
                     kind + '_time': int(time.time()), kind + '_step': now['step'],
                     kind + '_end': now['again'], kind + '_next': now['next']})
    def _status(self, name):
        obj = self.printer.lookup_object(name, None)
        return {} if obj is None else obj.get_status(self.reactor.monotonic())
    def _start_flow(self, head):
        # The flow test goes down, so begin a little above the last result
        best = self.results.get(str(head), {})
        if best.get('flow') is None:
            return self.default_flow
        if best.get('flow_end') and best.get('flow_next'):
            return best['flow_next']
        return round(min(LIMITS['flow'][1], best['flow'] + .03), 2)
    def _start_k(self, head):
        # The K test goes both ways, so begin at the last result
        best = self.results.get(str(head), {})
        return min(LIMITS['k'][1], best.get('k_next', best.get('k', self.default_k)))
    def _start(self, gcmd, kind):
        state = self._status('print_stats').get('state')
        if state in ('printing', 'paused') or self.now.get('state') == 'making':
            raise gcmd.error("The test can't start: a print is running")
        feeder = self._status('auxiliary_feed')
        if feeder.get('loading') or feeder.get('unloading'):
            raise gcmd.error("The test can't start: filament is being loaded or"
                             " unloaded")
        head = gcmd.get_int('HEAD', 0, minval=0, maxval=6)
        active = self._status('save_variables').get('variables', {}).get(
            'active_nozzles') or []
        if head < len(active) and not active[head]:
            raise gcmd.error("T%d is switched off" % (head,))
        step = gcmd.get('STEP', FIRST[kind]).lower()
        step = 'yolo' if step == 'fine' else step
        if step not in STEPS[kind]:
            raise gcmd.error("STEP must be NORMAL or YOLO")
        temp = gcmd.get_int('TEMP', self.default_temp, minval=170, maxval=300)
        bed = gcmd.get_int('BED', self.default_bed, minval=0, maxval=120)
        best = self.results.get(str(head), {})
        low, high = LIMITS['flow']
        flow = round(gcmd.get_float(
            'FLOW', best.get('flow', self.default_flow) if kind == 'k'
            else self._start_flow(head), minval=low, maxval=high), 3)
        low, high = LIMITS['k']
        k = round(gcmd.get_float(
            'K', self._start_k(head) if kind == 'k'
            else min(high, best.get('k', self.default_k)), minval=low, maxval=high), 3)
        start = flow if kind == 'flow' else k
        name = "m1d-%s-test.gcode" % (kind,)
        vals = values(kind, step, start)
        self.now = {'state': 'making', 'kind': kind, 'step': step, 'head': head,
                    'temp': temp, 'bed': bed, 'flow': flow, 'k': k,
                    'start': start, 'values': vals,
                    'labels': [label(kind, v) for v in vals],
                    'columns': STEPS[kind][step][3], 'file': name,
                    'shape': 'discs' if kind == 'flow' else 'lines', 'pick': None,
                    # Where a line of the K test changes its speed, 0 to 1
                    'marks': [] if kind == 'flow' else [.25, .75],
                    'seconds': None, 'again': False, 'next': None}
        try:
            seconds = self._write(os.path.join(self.folder, name), kind, step,
                                  head, temp, bed, start, flow, k)
        except (IOError, OSError) as e:
            self.now['state'] = 'cancelled'
            raise gcmd.error("The test file can't be written: %s" % (e,))
        self.now['seconds'] = int(seconds)
        self.now['state'] = 'printing'
        self._save()
        gcmd.respond_info("T%d at %d C, %s. The print takes about %d minutes"
                          " after the start" % (
            head, temp, "%s %s to %s" % ("flow" if kind == 'flow' else "K",
                                         shown(kind, vals[0]),
                                         shown(kind, vals[-1])),
            max(1, round(seconds / 60.))))
        self.seen = False
        self._remember(head)
        try:
            self.gcode.run_script_from_command(
                'SDCARD_PRINT_FILE FILENAME="%s"' % (name,))
        except Exception:
            self.now['state'] = 'cancelled'
            self.before = None
            self._save()
            raise
        if self.timer is None:
            self.timer = self.reactor.register_timer(self._watch)
        self.reactor.update_timer(self.timer, self.reactor.monotonic() + 1.)
    def _write(self, path, *what):
        # Everything in Klipper waits while Python works, so take short pieces.
        # The first time only finds how long the print takes
        for text, w in build(*what, printing_accel=self.default_accel):
            self.reactor.pause(self.reactor.monotonic() + .003)
        self.marks, size = [], 0
        with open(path + '.new', 'w') as f:
            for text, w in build(*what, printing_accel=self.default_accel,
                                 total=w.seconds):
                f.write(text)
                size += len(text)
                self.marks.append((size, w.seconds))
                self.reactor.pause(self.reactor.monotonic() + .003)
        os.rename(path + '.new', path)
        return w.seconds
    def _remember(self, head):
        if self.before is not None:
            # The last test ended less than a second ago, _watch was not there yet
            self._put_back(self.gcode.run_script_from_command)
        name = 'flexible_extruder' if head else 'extruder'
        toolhead = self._status('toolhead')
        k = self._status(name).get('pressure_advance')
        if not k:
            # A stopped calibration of the slicer leaves K 0 behind: take the value
            # of the configuration, as after a restart
            k = self._status('configfile').get('settings', {}).get(name, {}).get(
                'pressure_advance') or 0.
        self.before = (name, k, toolhead.get('max_accel'),
                       toolhead.get('square_corner_velocity'),
                       self._status('gcode_move').get('extrude_factor', 1.))
    def _put_back(self, run=None):
        # However the test ends: complete, stopped or with an error
        if self.before is None:
            return
        name, k, accel, corner, factor = self.before
        self.before = None
        lines = ["SET_PRESSURE_ADVANCE EXTRUDER=%s ADVANCE=%.4f" % (name, k),
                 "M221 S%.3f" % (factor * 100.,)]
        if accel and corner:
            lines.append("SET_VELOCITY_LIMIT ACCEL=%.3f SQUARE_CORNER_VELOCITY=%.3f"
                         % (accel, corner))
        for line in lines:
            try:
                (run or self.gcode.run_script)(line)
            except Exception:
                logging.exception("flow_test: %s failed", line)
    def _watch(self, eventtime):
        if self.now.get('state') != 'printing':
            return self.reactor.NEVER
        stats = self._status('print_stats')
        state, name = stats.get('state'), stats.get('filename') or ''
        ours = os.path.basename(name) == self.now.get('file')
        if ours and state in ('printing', 'paused'):
            self.seen = True
        elif self.seen and ours and state == 'complete':
            self.now['state'] = 'pick'
            self._save()
            self._put_back()
            return self.reactor.NEVER
        elif self.seen or state in ('cancelled', 'error'):
            self.now['state'] = 'cancelled'
            self._save()
            self._put_back()
            return self.reactor.NEVER
        return eventtime + 1.
    cmd_FLOW_TEST_help = ("Print patches with different flow: HEAD= TEMP= FLOW="
                          " STEP=NORMAL or YOLO")
    def cmd_FLOW_TEST(self, gcmd):
        self._start(gcmd, 'flow')
    cmd_K_TEST_help = ("Print lines with different K: HEAD= TEMP= FLOW= K="
                       " STEP=YOLO (fine, used without STEP) or NORMAL")
    def cmd_K_TEST(self, gcmd):
        self._start(gcmd, 'k')
    cmd_CALIBRATION_PICK_help = "The value of the best patch of the last test"
    def cmd_CALIBRATION_PICK(self, gcmd):
        now = self.now
        if now.get('state') not in ('pick', 'picked'):
            raise gcmd.error("There is no finished test to choose from")
        value = gcmd.get_float('VALUE')
        near = min(now['values'], key=lambda v: abs(v - value))
        if abs(near - value) > .0004:
            raise gcmd.error("%s is not one of the patches" % (value,))
        kind = now['kind']
        # At the end of the row, a better value can be outside it. Flow YOLO covers all
        # between two values of flow normal, so its ends are results
        low, high = min(now['values']), max(now['values'])
        ends = kind == 'k' or now['step'] == 'normal'
        again = ends and near in (low, high) and near not in LIMITS[kind]
        follow = near
        if again and kind == 'flow' and near == high:
            # Flow normal only goes down, so begin higher
            follow = round(min(LIMITS['flow'][1], near + .03), 3)
        now.update(pick=near, state='picked', again=again, next=follow)
        self._keep()
        self._save()
        where = "Flow ratio" if kind == 'flow' else "Pressure advance"
        text = shown(kind, near)
        if again:
            gcmd.respond_info("%s is the last one of the row. Do this step again"
                              " from %s" % (text, shown(kind, follow)))
        elif now['step'] == 'normal':
            gcmd.respond_info("Set to %s. Now do the YOLO step" % (text,))
        else:
            gcmd.respond_info("T%d: type %s in the slicer, in the filament"
                              " settings, %s" % (now['head'], text, where))
    cmd_CALIBRATION_CLEAR_help = "Forget the last test, keep the results"
    def cmd_CALIBRATION_CLEAR(self, gcmd):
        if self.now.get('state') in ('making', 'printing'):
            raise gcmd.error("The test is running")
        self.now = {}
        self._save()
    def _progress(self):
        # For the screen. The seconds don't count the start of the print
        if self.now.get('state') != 'printing' or not self.marks:
            return {}
        info = self._status('print_stats').get('info') or {}
        at = self._status('virtual_sdcard').get('file_position') or 0
        done, size0, time0 = 0., self.marks[0][0], 0.
        for size, seconds in self.marks[1:]:
            if at < size:
                if at > size0:
                    done = time0 + (seconds - time0) * (at - size0) / (size - size0)
                break
            size0, time0 = size, seconds
            done = seconds
        return {'layer': info.get('current_layer') or 0,
                'layers': info.get('total_layer') or 0,
                'left': int(self.marks[-1][1] - done)}
    def get_status(self, eventtime):
        return {'progress': self._progress(),
                'now': dict(self.now), 'results': dict(self.results),
                'defaults': {'temp': self.default_temp, 'bed': self.default_bed,
                             'flow': self.default_flow, 'k': self.default_k,
                             'step': dict(FIRST),
                             'start_flow': [self._start_flow(n) for n in range(7)],
                             'start_k': [self._start_k(n) for n in range(7)]}}

def load_config(config):
    return FlowTest(config)

#!/usr/bin/env python3
# Reads the scales of the Toolhead Alignment Test from one photo of the whole print.
# Runs as its own program, so that it can never hold up Klipper.
#   align_read.py PHOTO HEADS        HEADS = 0,1,2,3,4,5,6
# Prints one line of JSON: {"ok": true, "heads": {"1": {"x": [mm, +-mm], "y": ...}}}
# or {"ok": false, "why": CODE}. + = printed too far to the right or to the back.
# A scale that can't be read with certainty is null, never a guess.
import json, sys
import cv2, numpy as np

PITCH, STEP, LINES, LONG = 2., .05, 6, 7.
TICKS = {0: 3., -3: 1.5, 3: 1.5, -6: 1.5, 6: 1.5}
CENTRE_X, FRONT = 185., 130.
PATCH, PATCH_GAP = (22., 14.), 2.
CELL, CELL_GAP, COLUMNS = (61., 28.), 6., 3
LEAST_PX = 4.5                  # pixels for each mm, else the photo is too small
SHARP = 2.                      # steepness of the edges: below this the photo is blurred
WORST = .035                    # mm: a reading less sure than this is no reading

class Bad(Exception):
    pass

def layout(heads):
    n = len(heads)
    wide = n * PATCH[0] + (n - 1) * PATCH_GAP
    patches = [(CENTRE_X - wide / 2. + i * (PATCH[0] + PATCH_GAP), FRONT)
               for i in range(n)]
    cells, others = {}, [h for h in heads if h]
    for i, h in enumerate(others):
        row, col = divmod(i, COLUMNS)
        many = min(COLUMNS, len(others) - row * COLUMNS)
        x = CENTRE_X - many * CELL[0] / 2. + col * CELL[0]
        y = FRONT + PATCH[1] + CELL_GAP + row * (CELL[1] + CELL_GAP)
        cells[h, 'x'], cells[h, 'y'] = (x + 19.5, y + 14.), (x + 46., y + 14.)
    return patches, cells

# ---- 1. Find the row of patches -------------------------------------------------
def quads(im):
    s = 1100. / max(im.shape[:2])
    small = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    bright = np.percentile(small.max(2), 99.5)          # a dark photo is made brighter
    small = (small * min(6., max(1., 235. / max(1., bright)))).clip(0, 255).astype(np.uint8)
    lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB).astype(np.float32)
    lab = cv2.GaussianBlur(lab, (0, 0), 1.2)
    tiny = cv2.resize(lab, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA)
    bed = np.dstack([cv2.medianBlur(tiny[..., c].clip(0, 255).astype(np.uint8), 75)
                     for c in range(3)])
    bed = cv2.resize(bed, (lab.shape[1], lab.shape[0])).astype(np.float32)
    far = np.sqrt((((lab - bed) * [.8, 1.2, 1.2])**2).sum(2))
    found = []
    for limit in (18, 23, 28, 34, 40, 50, 60, 72, 85):
        mask = cv2.morphologyEx((far > limit).astype(np.uint8), cv2.MORPH_OPEN,
                                np.ones((5, 5), np.uint8))
        for c in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]:
            size = cv2.contourArea(c)
            if not 250 < size < 60000 or size < .9 * cv2.contourArea(cv2.convexHull(c)):
                continue
            r = cv2.minAreaRect(c)
            a, b = max(r[1]), min(r[1])
            if b < 8 or not 1.2 < a / b < 2.1 or size < .85 * a * b:
                continue
            hull = cv2.convexHull(c)
            four = cv2.approxPolyDP(hull, .06 * (a + b) / 2, True)[:, 0]
            if len(four) != 4:
                four = cv2.boxPoints(r)
            found.append((np.array(r[0]) / s, a / s, b / s, four / s))
    return found

def rows(found, n):
    # Each pair of patches could be numbers i and j of the row. Best ones first
    centre = np.array([f[0] for f in found])
    long = np.array([f[1] for f in found])
    out = {}
    for p in range(len(found)):
        for q in range(len(found)):
            d = centre[q] - centre[p]
            far = np.hypot(*d)
            if p == q or far < .8 * long[p]:
                continue
            for gap in range(1, n):
                if not .85 < far / gap / (long[p] * 24. / 22.) < 1.15:
                    continue
                for i in range(0, n - gap):
                    hit = []
                    for k in range(n):
                        e = np.hypot(*(centre - centre[p] - d * (k - i) / gap).T)
                        ok = (e < .16 * far / gap) & (abs(long / long[p] - 1) < .3)
                        if ok.any():
                            m = np.where(ok)[0][e[ok].argmin()]
                            hit.append((k, m, e[m] / (far / gap)))
                    # One patch more at an end: this is not the row of this print
                    more = [np.hypot(*(centre - centre[p] - d * (k - i) / gap).T).min()
                            < .1 * far / gap for k in (-1, n)]
                    if len(hit) >= max(2, n - 2) and not any(more):
                        name = tuple((k, tuple((centre[m] / 12).astype(int)))
                                     for k, m, _ in hit)
                        value = len(hit) - sum(h[2] for h in hit)
                        if name not in out or out[name][0] < value:
                            out[name] = (value, [(k,) + found[m]
                                                 for k, m, _ in hit])
    return sorted(out.values(), key=lambda o: -o[0])[:12]

# ---- 2. The camera: flat plate (8 numbers) and bent lens (2 numbers) ------------
class Camera:
    def __init__(self, im):
        h, w = im.shape[:2]
        self.mid, self.size = np.array([w / 2., h / 2.]), max(w, h) / 2.
        self.par = None
    def start(self, world, image):
        # Around the middle of the print, in units of 50 mm, so that the fit is stable
        H, _ = cv2.findHomography(self.norm(world), (image - self.mid) / self.size, 0)
        if H is None:
            raise Bad('print')
        self.par = np.append((H / H[2, 2]).ravel()[:8], [0., 0.])
    def norm(self, P):
        return (np.asarray(P, float) - [185., 170.]) / 50.
    def to(self, P, par=None):
        par = self.par if par is None else par
        H = np.append(par[:8], 1.).reshape(3, 3)
        q = np.c_[self.norm(P), np.ones(len(P))] @ H.T
        q = q[:, :2] / q[:, 2:]
        r = (q**2).sum(1)[:, None]
        return self.mid + self.size * q * (1 + par[8] * r + par[9] * r * r)
    def scale(self):
        a = self.to([[185., 170.], [186., 170.], [185., 171.]])
        return min(np.hypot(*(a[1] - a[0])), np.hypot(*(a[2] - a[0])))

def place(c, axis, side, u, v):
    return np.c_[c[0] + u, c[1] + side * v] if axis == 'x' else np.c_[c[0] + side * v, c[1] + u]

# ---- 3. Find each scale near its place ------------------------------------------
TPX = 8                         # pixels for each mm in the small pictures
def template(side):
    m = np.zeros((int(20 * TPX), int(32 * TPX)), np.float32)     # v 0 to 10 or -10 to 0
    pitch = PITCH if side > 0 else PITCH + STEP
    u = (np.arange(m.shape[1]) + .5) / TPX - 16.
    v = (np.arange(m.shape[0]) + .5) / TPX - 10.
    U, V = np.meshgrid(u, v * side)
    for i in range(-LINES, LINES + 1):
        m[(abs(U - i * pitch) < .45) & (V > .15) & (V < LONG + TICKS.get(i, 0) + .3)] = 1
    m[(abs(V - LONG) < .25) & (abs(U) < (LINES + 1) * pitch)] = 1
    return m

TEMPLATES = {}
def shift(grey, cam, c, axis, side):
    R = 3.                      # mm to each side
    n = int((32 + 2 * R) * TPX), int((20 + 2 * R) * TPX)
    U, V = np.meshgrid((np.arange(n[0]) + .5) / TPX - 16 - R,
                       (np.arange(n[1]) + .5) / TPX - 10 - R)
    q = cam.to(place(c, axis, 1, U.ravel(), V.ravel())).astype(np.float32).reshape(U.shape + (2,))
    got = cv2.remap(grey, q[..., 0], q[..., 1], cv2.INTER_LINEAR)
    got = got - cv2.blur(got, (10 * TPX + 1, 10 * TPX + 1))
    if side not in TEMPLATES:
        half = slice(0, 10 * TPX) if side < 0 else slice(10 * TPX, 20 * TPX)
        TEMPLATES[side] = cv2.GaussianBlur(template(side), (0, 0), .2 * TPX)[half]
    t = TEMPLATES[side]
    area = got[:10 * TPX + int(2 * R * TPX)] if side < 0 else got[10 * TPX:]
    res = cv2.matchTemplate(area.astype(np.float32), t, cv2.TM_CCOEFF_NORMED)
    _, best, _, at = cv2.minMaxLoc(res)
    return best, at[0] / TPX - R, at[1] / TPX - R

# ---- 4. The middle of each line, to a part of a pixel ----------------------------
FINE_PX = 20
def lines(grey, cam, c, axis, side, v0, v1, guess):
    pitch = PITCH if side > 0 else PITCH + STEP
    u = np.arange(-15.2, 15.2, 1. / FINE_PX)
    v = np.arange(v0, v1, .1)
    U, V = np.meshgrid(u, v)
    q = cam.to(place(c, axis, side, U.ravel(), V.ravel())).astype(np.float32).reshape(U.shape + (2,))
    f = np.median(cv2.remap(grey, q[..., 0], q[..., 1], cv2.INTER_CUBIC,
                            borderMode=cv2.BORDER_REPLICATE), 0)
    out = np.full((2 * LINES + 1, 3), np.nan)
    for n in range(2 * LINES + 1):
        c0 = o = (n - LINES) * pitch + guess
        for _ in range(3):
            m = abs(u - c0) < 1.15
            x, y = u[m], f[m]
            l, r, k = y[x < o], y[x > o], y[abs(x - o) < .25]
            if not len(l) or not len(r) or not len(k):
                break
            k = k.max()
            a, b = (l.min() + k) / 2, (r.min() + k) / 2
            i = np.where((y[:-1] < a) & (y[1:] >= a) & (x[:-1] < o))[0]
            j = np.where((y[:-1] >= b) & (y[1:] < b) & (x[1:] > o))[0]
            if not len(i) or not len(j):
                break
            i, j = i[-1], j[0]
            p = x[i] + (a - y[i]) / (y[i + 1] - y[i]) / FINE_PX
            w = x[j] + (b - y[j]) / (y[j + 1] - y[j]) / FINE_PX
            o = (p + w) / 2
            out[n] = o - (n - LINES) * pitch, w - p, k - max(l.min(), r.min())
    wrong = ~((out[:, 1] > .5) & (out[:, 1] < 1.35)) | (abs(out[:, 0] - guess) > .6)
    out[wrong] = np.nan
    return out

def middle(a):
    a = a[~np.isnan(a)]
    return float(np.median(a)) if len(a) else np.nan

def both(grey, cam, c, axis, side, v0, v1, guess):
    g = middle(lines(grey, cam, c, axis, side, v0, v1, guess)[:, 0])
    return lines(grey, cam, c, axis, side, v0, v1, guess if np.isnan(g) else g)

def solve(fun, p, rounds=12):
    # Least squares that does not believe lines far off (soft L1 at 0.03 mm)
    lam, r = 1e-3, fun(p)
    cost = lambda r: (2 * (np.sqrt(1 + (r / .03)**2) - 1)).sum()
    for _ in range(rounds):
        J = np.empty((len(r), len(p)))
        for i in range(len(p)):
            d = np.zeros(len(p)); d[i] = 1e-5
            J[:, i] = (fun(p + d) - r) / 1e-5
        w = 1 / np.sqrt(1 + (r / .03)**2)
        A, g = J.T @ (J * w[:, None]), J.T @ (r * w)
        for _ in range(6):
            new = p - np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), g)
            rn = fun(new)
            if cost(rn) < cost(r):
                done = cost(r) - cost(rn) < 1e-6 * cost(r)
                p, r, lam = new, rn, lam / 5
                break
            lam *= 8
        else:
            break
        if done:
            break
    return p, r

def fit(grey, cam, cells, guess, lens, rounds=4):
    for turn in range(rounds):
        P, Q, D = [], [], []
        for (h, axis), c in cells.items():
            for v0, v1 in ((.9, 2.4), (2.4, 4.), (4., 5.6)):
                l = both(grey, cam, c, axis, -1, v0, v1, guess.get((h, axis), 0.))[:, 0]
                k = ~np.isnan(l)
                u = (np.arange(-LINES, LINES + 1) * (PITCH + STEP))[k]
                v = np.full(len(u), (v0 + v1) / 2)
                P.append(place(c, axis, -1, u, v))
                Q.append(place(c, axis, -1, u + l[k], v))
                D.append(np.tile([1., 0.] if axis == 'x' else [0., 1.], (len(u), 1)))
        P, Q, D = map(np.vstack, (P, Q, D))
        if len(P) < 12 * len(cells):
            raise Bad('blur')
        pix = cam.to(Q)
        d = cam.to(P + D * .5) - cam.to(P - D * .5)
        mm = np.hypot(*d.T)
        d = d / mm[:, None]
        free = np.arange(10 if lens else 8)
        def fun(p):
            full = cam.par.copy()
            full[free] = p
            return ((cam.to(P, full) - pix) * d).sum(1) / mm
        p, r = solve(fun, cam.par[free])
        cam.par[free] = p
        guess = {}
    return r

def sharp(grey, cam, cells):
    # How steep the edges of T0's lines are, for each mm, against their own contrast
    out = []
    for (h, axis), c in cells.items():
        u = np.arange(-13., 13., 1. / FINE_PX)
        for v0 in (2., 4.):
            U, V = np.meshgrid(u, np.arange(v0, v0 + .6, .1))
            q = cam.to(place(c, axis, -1, U.ravel(), V.ravel())).astype(np.float32).reshape(U.shape + (2,))
            f = cv2.remap(grey, q[..., 0], q[..., 1], cv2.INTER_LINEAR).mean(0)
            far = np.percentile(f, 95) - np.percentile(f, 5)
            steep = np.percentile(abs(np.diff(f)), 95) * FINE_PX
            if far > 8:
                out.append(steep / far)
    return float(np.median(out)) if out else 0.

def crossing(grey, cam, c, axis):
    # Each line, made longer to the joint itself: there the lens has no effect
    V = np.arange(.9, 5.4, .5)
    ends, width, light = [], [], []
    for side in (1, -1):
        q = []
        for v in V:
            l = both(grey, cam, c, axis, side, v, v + .5, 0.)
            q.append(l)
        q = np.array(q)
        width.append(middle(q[..., 1]))
        light.append(middle(q[..., 2]))
        e = np.full(2 * LINES + 1, np.nan)
        for i in range(len(e)):
            k = ~np.isnan(q[:, i, 0])
            if k.sum() > 5:
                e[i] = np.polyval(np.polyfit(V[k] + .25, q[k, i, 0], 1), 0)
        ends.append(e)
    d = ends[0] - ends[1]
    i = np.arange(-LINES, LINES + 1)
    k = ~np.isnan(d)
    if k.sum() < 7:
        return None, k.sum(), light
    d, i = d[k], i[k]
    for _ in range(3):
        p = np.polyfit(i, d, 1)
        e = abs(d - np.polyval(p, i))
        m = e < max(.04, 2.5 * np.median(e))
        i, d = i[m], d[m]
    if len(d) < 7:
        return None, len(d), light
    p = np.polyfit(i, d, 1)
    off = float(np.polyval(p, 0))
    err = float(np.std(d - np.polyval(p, i)) / np.sqrt(len(d) - 2))
    # Both halves have the distance between their lines that the print file gave them. If
    # not, this is another scale, for example in a mirrored photo
    if abs(p[0]) > .025:
        return False, len(d), light
    return (off, err), len(d), light

def read(path, heads, talk=False):
    im = cv2.imread(path, cv2.IMREAD_COLOR)        # turned as the phone says
    if im is None:
        raise Bad('file')
    if max(im.shape[:2]) > 4100:
        s = 4100. / max(im.shape[:2])
        im = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    grey = im.astype(np.float32).mean(2)
    patches, cells = layout(heads)
    found = quads(im)
    best = None
    for value, hit in rows(found, len(heads)) if found else []:
        for turn in (1, -1):
            pos = hit
            d = pos[-1][1] - pos[0][1]
            d = d / np.hypot(*d)
            # Seen from above with the row to the right, "back" is to the left: up in the photo
            back = np.array([d[1], -d[0]])
            W, I = [], []
            for k, c, a, b, four in pos:
                k = k if turn > 0 else len(heads) - 1 - k
                x, y = patches[k]
                e, f = (four - c) @ d / a * turn, (four - c) @ back / b * turn
                for p, q in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    W.append((x + 22 * p, y + 14 * q))
                    I.append(four[(e * (2 * p - 1) + f * (2 * q - 1)).argmax()])
            cam = Camera(im)
            try:
                cam.start(np.array(W), np.array(I))
            except Bad:
                continue
            # First some of the scales. All of them only if these look right
            places = list(cells.values())
            axes = [a for _, a in cells]
            few = sorted({0, 1, len(places) - 2, len(places) - 1})
            g = [shift(grey, cam, places[i], axes[i], -1)[0] for i in few]
            score = np.median(g)
            if score > .35 and len(places) > 4:
                score = np.median([shift(grey, cam, c, a, -1)[0] for c, a in zip(places, axes)])
            if best is None or score > best[0]:
                best = score, cam, np.array(W), np.array(I)
        if best and best[0] > .6:
            break
    if talk:
        print('patches', len(found), 'match', best and round(float(best[0]), 2), file=sys.stderr)
    if best is None or best[0] < .35:
        raise Bad('print')
    score, cam, W, I = best
    if cam.scale() < LEAST_PX:
        raise Bad('far')
    # Nearer and nearer: first the whole scales, then their lines
    for _ in range(3):
        A, B = [W], [I]
        for (h, axis), c in cells.items():
            s, du, dv = shift(grey, cam, c, axis, -1)
            if s < .4:
                continue
            p = place(c, axis, 1, np.array([-10., 10., -10., 10.]), np.array([-1., -1., -7., -7.]))
            move = [du, dv] if axis == 'x' else [dv, du]
            A += [p] * 2
            B += [cam.to(p + move)] * 2
        cam.start(np.vstack(A), np.vstack(B))
    left = [shift(grey, cam, c, axis, -1) for (h, axis), c in cells.items()]
    if talk:
        print('left', [(round(a, 2), b, c) for a, b, c in left], file=sys.stderr)
    guess = {k: l[1] for k, l in zip(cells, left)}
    fit(grey, cam, cells, guess, False, 3)
    r = fit(grey, cam, cells, {}, True, 4)
    near = float(np.median(abs(r)))
    if talk:
        print('T0 lines', len(r), 'of', 39 * len(cells), 'median %.4f' % near, 'px/mm %.1f' % cam.scale(),
              'lens', cam.par[8:], file=sys.stderr)
    edge = sharp(grey, cam, cells)
    if near > .04 or edge < SHARP:
        raise Bad('blur')
    out, wrong = {}, 0
    for (h, axis), c in cells.items():
        got, n, light = crossing(grey, cam, c, axis)
        if talk:
            print('T%d %s' % (h, axis), got and '%+.3f +-%.3f' % got, n, [round(float(x)) for x in light], file=sys.stderr)
        wrong += got is False
        good = got and got[1] <= WORST / 2 and abs(got[0]) <= STEP * LINES
        out.setdefault(str(h), {})[axis] = [round(got[0], 3), round(2 * got[1] + .015, 3)] if good else None
    if wrong > len(cells) / 4.:
        raise Bad('print')
    return {'ok': True, 'heads': out, 'px': round(float(cam.scale()), 1), 'near': round(near, 4),
            'sharp': round(edge, 2), 'match': round(float(score), 2)}

if __name__ == '__main__':
    try:
        answer = read(sys.argv[1], [int(h) for h in sys.argv[2].split(',')], len(sys.argv) > 3)
    except Bad as e:
        answer = {'ok': False, 'why': e.args[0]}
    except Exception as e:
        answer = {'ok': False, 'why': 'fault', 'text': repr(e)}
    print(json.dumps(answer))

# Finds the centre of the nozzle in a picture of the calibration camera.
# Version 1. Part of offset_runs.py, which starts it as a program of its own,
# so that Klipper never waits for it.
#
#   python offset_runs_fit.py PICTURE...     prints one line of JSON for each picture
#
# It looks for the outer edge of the bright ring along 720 lines from the centre, and
# lays a circle through the points. Points that stand away from the circle (plastic, a
# burr) don't count.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import json, sys
import cv2
import numpy as np

LINES = 720
ROUGH = 3.                  # pixels. Real pictures have 0.7 to 1.9

def _rings(grey):
    # Bright spots with the size of a nozzle, the nearest to the middle first. Shiny
    # places on the toolhead can have that size too
    n, _, stats, _ = cv2.connectedComponentsWithStats((grey > 150).astype(np.uint8))
    h, w = grey.shape
    res = []
    for i in range(1, n):
        width, height = stats[i, 2], stats[i, 3]
        if not (50 < width < 130 and 50 < height < 130
                and .7 < width / float(height) < 1.4):
            continue
        # The box, not the mean: the mean moves with plastic in the hole
        cx, cy = stats[i, 0] + width / 2., stats[i, 1] + height / 2.
        away = np.hypot(cx - w / 2., cy - h / 2.)
        if away < 250:
            res.append((away, cx, cy, (width + height) / 4.))
    return [r[1:] for r in sorted(res)[:6]]

def _edge(grey, cx, cy, low, high):
    a = np.arange(LINES) * 2. * np.pi / LINES
    r = np.arange(low, high, .25)
    x = (cx + np.outer(np.cos(a), r)).astype(np.float32)
    y = (cy + np.outer(np.sin(a), r)).astype(np.float32)
    fall = -np.gradient(cv2.remap(grey, x, y, cv2.INTER_LINEAR), axis=1)
    at = r[fall.argmax(1)]
    return cx + at * np.cos(a), cy + at * np.sin(a), fall.max(1)

def _circle(x, y, weight):
    m = np.c_[x, y, np.ones_like(x)] * weight[:, None]
    s = np.linalg.lstsq(m, (x * x + y * y) * weight, rcond=None)[0]
    return s[0] / 2., s[1] / 2., np.sqrt(s[2] + (s[0]**2 + s[1]**2) / 4.)

def _blur_width(grey, cx, cy, radius):
    # How many pixels the edge needs to fall from 90 to 10 %. A clean lens: 1 to 2
    a = np.arange(360) * np.pi / 180.
    r = np.arange(radius - 15., radius + 15., .25)
    x = (cx + np.outer(np.cos(a), r)).astype(np.float32)
    y = (cy + np.outer(np.sin(a), r)).astype(np.float32)
    line = np.median(cv2.remap(grey, x, y, cv2.INTER_LINEAR), axis=0)
    top = line[:12].mean()
    return float(((line < .9 * top) & (line > .1 * top)).sum() * .25), float(top)

def _fit(raw, grey, cx, cy, radius):
    for step in range(12):
        reach = 16. if step < 4 else 9.
        x, y, fall = _edge(grey, cx, cy, radius - reach, radius + reach)
        seen = (fall > .3 * np.median(fall)).astype(float) + 1e-6
        cx, cy, radius = _circle(x, y, seen)
        for _ in range(15):
            away = np.hypot(x - cx, y - cy) - radius
            usual = max(.3, 1.48 * np.median(abs(away)))
            near = np.where(abs(away) < 3. * usual, 1. - (away / (3. * usual))**2, 0.)
            cx, cy, radius = _circle(x, y, seen * near + 1e-9)
        if not (np.isfinite([cx, cy, radius]).all() and 25. < radius < 70.):
            return None
    away = np.hypot(x - cx, y - cy) - radius
    # Three of four lines have to end at a clear edge near the circle
    if ((abs(away) < 3. * usual) & (fall > 5.)).mean() < .75 or usual > ROUGH:
        return None
    width, bright = _blur_width(raw, cx, cy, radius)
    return {'x': float(cx), 'y': float(cy), 'radius': float(radius),
            'rough': float(usual), 'sticks_out': float(abs(away).max()),
            'blur': width, 'bright': bright}

def find(path):
    picture = cv2.imread(path)
    if picture is None:
        raise ValueError("can't read the picture")
    plain = picture[:, :, 1]
    raw = plain.astype(np.float32)
    grey = cv2.GaussianBlur(raw, (0, 0), 1.5)
    fits = [f for f in (_fit(raw, grey, *r) for r in _rings(plain)) if f is not None]
    if not fits:
        raise ValueError("no clear nozzle in the picture")
    return min(fits, key=lambda f: f['rough'])

def main():
    for path in sys.argv[1:]:
        try:
            res = find(path)
        except Exception as e:
            res = {'error': str(e)}
        print(json.dumps(res), flush=True)

if __name__ == '__main__':
    main()

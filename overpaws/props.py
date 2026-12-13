"""Small pixel-art props drawn straight with cairo: hearts, sparkles, ball, food bowl, hot spring."""
import math


def heart(cr, x, y, s, a=1.0):
    rows = (".X.X.", "XXXXX", ".XXX.", "..X..")
    cr.set_source_rgba(1, 0.38, 0.52, a)
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch == "X":
                cr.rectangle(round(x + (i - 2.5) * s), round(y + (j - 2) * s), s, s)
    cr.fill()


def sparkle(cr, x, y, s, a=1.0):
    cr.set_source_rgba(1, 0.95, 0.55, a)
    for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
        cr.rectangle(round(x + dx * s), round(y + dy * s), s, s)
    cr.fill()


def draw_ball(cr, kind, x, y, s):
    rows = (".XXX.", "XXXXX", "XXXXX", "XXXXX", ".XXX.")
    col = (0.93, 0.42, 0.6) if kind == "🧶" else (0.85, 0.95, 0.25)
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch == "X":
                edge = i in (0, 4) or j in (0, 4) or (i, j) in ((1, 0), (3, 0), (1, 4), (3, 4))
                cr.set_source_rgb(*[c * (0.72 if edge else 1) for c in col])
                cr.rectangle(round(x + (i - 2.5) * s), round(y + (j - 2.5) * s), s, s)
                cr.fill()
    cr.set_source_rgba(1, 1, 1, 0.9)
    cr.rectangle(round(x - 1.5 * s), round(y - 1.5 * s), s, s)
    cr.fill()


def draw_bowl(cr, x, y, s, food):
    cr.set_source_rgb(0.2, 0.08, 0.08)
    cr.rectangle(round(x - 5 * s), round(y - 4 * s), 10 * s, 4 * s)
    cr.fill()
    cr.set_source_rgb(0.88, 0.28, 0.3)
    cr.rectangle(round(x - 4 * s), round(y - 3 * s), 8 * s, 2 * s)
    cr.fill()
    if food > 0:
        cr.set_source_rgb(0.6, 0.36, 0.2)
        w = max(1, round(6 * food))
        cr.rectangle(round(x - w / 2 * s), round(y - 5 * s), w * s, s)
        cr.fill()


def draw_spring(cr, x, y, s, t, front=False):
    w, h = 13, 4
    for j in range(h):
        half = round(w * math.sqrt(max(0.0, 1 - ((j + 0.5 - h / 2) / (h / 2)) ** 2)))
        if front and j < h // 2:
            continue
        cr.set_source_rgb(0.42, 0.38, 0.36)
        cr.rectangle(round(x - (half + 1) * s), round(y + (j - h) * s), (2 * half + 2) * s, s)
        cr.fill()
        cr.set_source_rgba(0.45, 0.78, 0.95, 0.95)
        cr.rectangle(round(x - (half - 1) * s), round(y + (j - h) * s), max(0, 2 * half - 2) * s, s)
        cr.fill()
    if not front:
        cr.set_source_rgba(1, 1, 1, 0.5)
        for i in range(3):
            xx = x + (i - 1) * 6 * s + round(math.sin(t * 2 + i)) * s
            cr.rectangle(round(xx), round(y - 3 * s), 2 * s, s)
        cr.fill()


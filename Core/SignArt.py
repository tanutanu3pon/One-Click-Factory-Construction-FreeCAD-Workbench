# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SignArt.py
"""看板の絵を、色の付いた多角形の重なりで描く（FreeCAD には依存しない）

長さは mm。原点は板の左下。描いた順に、上へ重なる。同じ絵を、画面・立体・印刷用のファイル（SVG）に使う。
"""
import math

import Core.GlyphFont as GlyphFont

WHITE, BLACK, RED = (1.0, 1.0, 1.0), (0.07, 0.07, 0.08), (0.85, 0.06, 0.10)
BLUE, YELLOW, GREEN = (0.0, 0.27, 0.62), (1.0, 0.80, 0.0), (0.0, 0.52, 0.30)
ORANGE, GRAY, STEEL = (0.96, 0.45, 0.05), (0.55, 0.57, 0.60), (0.72, 0.74, 0.77)
TURNED = "ー－―～（）「」『』【】〔〕［］(){}[]<>＜＞…-"        # 縦書きのときに横へ倒す字
SMALL = "っゃゅょぁぃぅぇぉッャュョァィゥェォヶ"
MARKS = "、。，．"


def circle(x, y, r, n=48):
    return [(x + r * math.cos(math.tau * i / n), y + r * math.sin(math.tau * i / n)) for i in range(n)]


def box(x, y, w, h, r=0.0):
    if r <= 0:
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    r = min(r, w / 2, h / 2)
    out = []
    for cx, cy, a in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
        out += [(cx + r * math.cos(math.radians(a + 15 * i)), cy + r * math.sin(math.radians(a + 15 * i))) for i in range(7)]
    return out


def round_corners(points, r, steps=6):
    """多角形の角を丸める（左回り）"""
    out, n = [], len(points)
    for i, p in enumerate(points):
        a, b = points[i - 1], points[(i + 1) % n]
        la, lb = math.dist(a, p), math.dist(p, b)
        ua, ub = ((a[0] - p[0]) / la, (a[1] - p[1]) / la), ((b[0] - p[0]) / lb, (b[1] - p[1]) / lb)
        half = math.acos(max(-1.0, min(1.0, ua[0] * ub[0] + ua[1] * ub[1]))) / 2
        cut = min(r / math.tan(half), la / 2, lb / 2)
        q = cut * math.tan(half)
        mid = (ua[0] + ub[0], ua[1] + ub[1])
        size = math.hypot(*mid)
        c = (p[0] + mid[0] / size * q / math.sin(half), p[1] + mid[1] / size * q / math.sin(half))
        s = math.atan2(p[1] + ua[1] * cut - c[1], p[0] + ua[0] * cut - c[0])
        e = math.atan2(p[1] + ub[1] * cut - c[1], p[0] + ub[0] * cut - c[0])
        turn = (e - s + math.pi) % (2 * math.pi) - math.pi
        out += [(c[0] + q * math.cos(s + turn * k / steps), c[1] + q * math.sin(s + turn * k / steps)) for k in range(steps + 1)]
    return out


def area(loop):
    return sum(p[0] * q[1] - p[1] * q[0] for p, q in zip(loop, loop[1:] + loop[:1])) / 2


def _holds(loop, p):
    """点が輪の中にあるか"""
    inside = False
    for a, b in zip(loop, loop[1:] + loop[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
            inside = not inside
    return inside


def nest(loops):
    """字の輪郭を [(外側, [穴, ...]), ...] に分ける"""
    loops = sorted(loops, key=lambda q: -abs(area(q)))
    out = []
    sign = area(loops[0]) if loops else 0
    for loop in loops:
        if area(loop) * sign > 0:
            out.append((loop, []))
        else:
            home = next((o for o in reversed(out) if _holds(o[0], loop[0])), None)
            if home:
                home[1].append(loop)
    return out


class Board:
    """1枚の看板。ink = [(色, [(外側の点, [穴の点, ...]), ...]), ...]"""
    def __init__(self, w, h, outline=None):
        self.w, self.h = w, h
        self.outline = outline or box(0, 0, w, h, 8)
        self.ink = []
        self.place = lambda p: p
        self.size = 1.0

    # ---- 図形
    def add(self, color, loops, holes=()):
        self.ink.append((color, [([self.place(p) for p in loops], [[self.place(p) for p in q] for q in holes])]))

    def fill(self, color):
        self.ink.append((color, [(list(self.outline), [])]))

    def rect(self, x, y, w, h, color, r=0.0):
        self.add(color, box(x, y, w, h, r))

    def frame(self, x, y, w, h, thick, color, r=0.0):
        self.add(color, box(x, y, w, h, r), [box(x + thick, y + thick, w - 2 * thick, h - 2 * thick, max(r - thick, 0))])

    def disc(self, x, y, r, color, n=48):
        self.add(color, circle(x, y, r, n))

    def ring(self, x, y, r, thick, color):
        self.add(color, circle(x, y, r), [circle(x, y, r - thick)])

    def poly(self, points, color):
        self.add(color, list(points))

    def line(self, points, thick, color, ends="round"):
        """太い線。角は丸くつなぐ"""
        shapes = []
        last = len(points) - 1
        for i, (a, b) in enumerate(zip(points, points[1:])):
            size = math.dist(a, b)
            if size < 1e-9:
                continue
            n = (-(b[1] - a[1]) / size * thick / 2, (b[0] - a[0]) / size * thick / 2)
            shapes.append([(a[0] - n[0], a[1] - n[1]), (b[0] - n[0], b[1] - n[1]), (b[0] + n[0], b[1] + n[1]), (a[0] + n[0], a[1] + n[1])])
        for i, p in enumerate(points):
            if ends == "round" or 0 < i < last:
                shapes.append(circle(p[0], p[1], thick / 2, 20))
        self.ink.append((color, [([self.place(p) for p in s], []) for s in shapes]))

    def arc(self, x, y, r, start, end, thick, color, ends="flat"):
        """円弧の太い線（角度は度）"""
        n = max(3, int(abs(end - start) / 6))
        way = [math.radians(start + (end - start) * i / n) for i in range(n + 1)]
        self.add(color, [(x + (r + thick / 2) * math.cos(a), y + (r + thick / 2) * math.sin(a)) for a in way]
                 + [(x + (r - thick / 2) * math.cos(a), y + (r - thick / 2) * math.sin(a)) for a in reversed(way)])
        if ends == "round":
            for a in (way[0], way[-1]):
                self.disc(x + r * math.cos(a), y + r * math.sin(a), thick / 2, color, 20)

    def arrow(self, points, thick, color, head=2.6, long=None):
        """矢印。最後の点が先端"""
        a, b = points[-2], points[-1]
        size = math.dist(a, b)
        u = ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
        long = long or thick * head * 0.8
        neck = (b[0] - u[0] * long, b[1] - u[1] * long)
        self.line(points[:-1] + [(neck[0] + u[0] * thick * 0.05, neck[1] + u[1] * thick * 0.05)], thick, color, "flat")
        half = thick * head / 2
        self.poly([(neck[0] + u[1] * half, neck[1] - u[0] * half), b, (neck[0] - u[1] * half, neck[1] + u[0] * half)], color)

    def cross(self, x, y, size, thick, color):
        for s in (1, -1):
            self.line([(x - size / 2, y - s * size / 2), (x + size / 2, y + s * size / 2)], thick, color, "flat")

    def stripes(self, x, y, w, h, wide, dark=BLACK, light=YELLOW):
        """黄色と黒の斜めのしま"""
        self.rect(x, y, w, h, light)
        shapes, k = [], -h
        while k < w:
            pts = _cut([(k, 0), (k + wide, 0), (k + wide + h, h), (k + h, h)], 0, w)
            if len(pts) > 2:
                shapes.append(([self.place((x + p[0], y + p[1])) for p in pts], []))
            k += 2 * wide
        self.ink.append((dark, shapes))

    # ---- 絵を小さな枠に描く
    def inside(self, x, y, size, work, *args, flip=False):
        """中心 (x, y)、大きさ size の枠（-0.5〜0.5）の中に、work(self, ...) で描く"""
        before = self.place
        s = -size if flip else size

        def _place(p):
            q = (x + p[0] * s, y + p[1] * size)
            return before(q)

        self.place = _place
        try:
            work(self, *args)
        finally:
            self.place = before

    # ---- 文字
    def text(self, words, x, y, w, h, color, align="center", vertical=False, font="MPLUS1p-Bold.ttf", limit=None, narrow=0.55):
        """枠 (x, y, w, h) に収まる大きさで書く。改行は複数の行（縦書きは右から左の列）"""
        lines = [q for q in str(words).split("\n")]
        if not any(q.strip() for q in lines):
            return
        glyphs = GlyphFont.get(font)
        (self._down if vertical else self._across)(glyphs, lines, x, y, w, h, color, align, limit, narrow)

    def _across(self, font, lines, x, y, w, h, color, align, limit, narrow):
        pitch = 1.16
        size = h / (pitch * (len(lines) - 1) + 0.96)
        if limit:
            size = min(size, limit)
        widest = max(sum(font.letter(c)[0] for c in q) for q in lines)
        squeeze = min(1.0, w / (widest * size))
        if squeeze < narrow:                                # つぶれすぎるときは、文字を小さくする
            size *= squeeze / narrow
            squeeze = narrow
        tall = size * (pitch * (len(lines) - 1) + 0.96)
        base = y + (h + tall) / 2 - size * 0.86
        shapes = []
        for q in lines:
            long = sum(font.letter(c)[0] for c in q) * size * squeeze
            at = x + {"left": 0.0, "center": (w - long) / 2, "right": w - long}[align]
            for c in q:
                step, loops = font.letter(c)
                shapes += nest([[self.place((at + p[0] * size * squeeze, base + p[1] * size)) for p in loop] for loop in loops])
                at += step * size * squeeze
            base -= size * pitch
        if shapes:
            self.ink.append((color, shapes))

    def _down(self, font, lines, x, y, w, h, color, align, limit, narrow):
        cells = [_cells(q) for q in lines]
        most = max(len(q) for q in cells)
        size = min(w / (len(cells) * 1.1 - 0.1), limit or 1e9)
        step = min(size * 1.06, h / most)
        flat = min(1.0, max(narrow, step / (size * 1.02)))  # 字数が多いときは、少し平たくする
        if step < size * narrow * 1.02:
            size = step / (narrow * 1.02)
        shapes = []
        for n, column in enumerate(cells):
            cx = x + w / 2 + ((len(cells) - 1) / 2 - n) * size * 1.1
            long = len(column) * step
            top = {"center": y + (h + long) / 2, "left": y + h, "right": y + long}[align]
            for i, cell in enumerate(column):
                cy = top - (i + 0.5) * step
                if len(cell) > 1 or cell.isascii():         # 数字や英字は、横に並べて1文字の枠に入れる
                    wide = sum(font.letter(c)[0] for c in cell)
                    s = min(size * 0.98 / max(wide, 0.5), size)
                    s = max(s, size * 0.35)
                    sx = min(1.0, size / (wide * s))
                    at = cx - wide * s * sx / 2
                    for c in cell:
                        go, loops = font.letter(c)
                        shapes += nest([[self.place((at + p[0] * s * sx, cy + (p[1] - 0.36) * s * flat)) for p in loop] for loop in loops])
                        at += go * s * sx
                    continue
                go, loops = font.letter(cell)
                dx = dy = 0.0
                if cell in MARKS:
                    dx, dy = 0.55, 0.55
                elif cell in SMALL:
                    dx, dy = 0.10, 0.10
                pts = []
                for loop in loops:
                    if cell in TURNED:                      # 右へ90度倒す
                        pts.append([self.place((cx + (p[1] - 0.36) * size, cy - (p[0] - go / 2) * size * flat)) for p in loop])
                    else:
                        pts.append([self.place((cx + (p[0] - go / 2 + dx) * size, cy + (p[1] - 0.36 + dy) * size * flat)) for p in loop])
                shapes += nest(pts)
        if shapes:
            self.ink.append((color, shapes))


def _cells(line):
    """縦書きの1文字ずつ。半角の数字と英字が続く所は、4文字までを1つの枠にまとめる"""
    out = []
    for c in line:
        if c.isascii() and not c.isspace() and c not in TURNED and out and out[-1].isascii() and not out[-1].isspace() and len(out[-1]) < 4:
            out[-1] += c
        else:
            out.append(c)
    return out


def _cut(points, low, high):
    """x が low 〜 high の部分だけを残す（凸多角形）"""
    for sign, limit in ((1, low), (-1, -high)):
        out = []
        for p, q in zip(points, points[1:] + points[:1]):
            a, b = sign * p[0] - limit, sign * q[0] - limit
            if a >= 0:
                out.append(p)
            if (a > 0 > b) or (a < 0 < b):
                t = a / (a - b)
                out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
        points = out
    return points


# ---------------------------------------------------------------- 絵（枠は -0.5 〜 0.5）
def person(b, color, head, body, arms=(), legs=(), wide=0.10, skull=0.085):
    """人。body = [首, 腰]、arms と legs = [[点, ...], ...]"""
    b.disc(head[0], head[1], skull, color, 28)
    b.line(body, wide * 1.45, color)
    for limb in list(arms) + list(legs):
        b.line(limb, wide * 0.82, color)


def walker(b, c):
    person(b, c, (0.02, 0.40), [(0.0, 0.22), (-0.01, -0.04)], [[(0.0, 0.22), (-0.14, 0.06), (-0.17, -0.10)], [(0.0, 0.22), (0.13, 0.08), (0.22, 0.02)]],
           [[(-0.01, -0.04), (0.10, -0.22), (0.14, -0.46)], [(-0.01, -0.04), (-0.07, -0.25), (-0.20, -0.44)]])


def children(b, c):
    for x, s in ((-0.17, 1.0), (0.20, 0.84)):
        b.inside(x, -0.06 if s < 1 else 0.0, s, walker, c)


def worker(b, c):
    person(b, c, (-0.02, 0.34), [(-0.06, 0.19), (-0.16, -0.06)], [[(-0.06, 0.19), (0.06, 0.06), (0.14, 0.10)], [(-0.06, 0.19), (-0.04, 0.0), (0.05, -0.02)]],
           [[(-0.16, -0.06), (-0.04, -0.22), (-0.08, -0.45)], [(-0.16, -0.06), (-0.25, -0.24), (-0.32, -0.45)]])
    b.line([(-0.04, 0.17 - 0.24), (0.30, -0.30)], 0.045, c)
    b.poly([(0.26, -0.24), (0.33, -0.34), (0.45, -0.38), (0.36, -0.22)], c)
    b.poly([(0.10, -0.46), (0.50, -0.46), (0.42, -0.36), (0.30, -0.30 - 0.12)], c)


def falling(b, c):
    person(b, c, (0.13, 0.17), [(0.06, 0.03), (-0.10, -0.10)], [[(0.06, 0.03), (0.22, -0.02), (0.30, 0.12)], [(0.06, 0.03), (-0.02, 0.18), (0.02, 0.30)]],
           [[(-0.10, -0.10), (-0.20, 0.06), (-0.34, 0.02)], [(-0.10, -0.10), (-0.28, -0.12), (-0.40, -0.24)]])
    b.poly([(-0.46, 0.46), (-0.20, 0.46), (-0.20, 0.30), (-0.46, 0.30)], c)
    b.line([(-0.30, -0.42), (0.42, -0.42)], 0.06, c, "flat")


def tripping(b, c):
    person(b, c, (0.25, 0.27), [(0.13, 0.15), (-0.06, 0.02)], [[(0.13, 0.15), (0.30, 0.04), (0.40, 0.10)], [(0.13, 0.15), (0.02, 0.26), (-0.10, 0.22)]],
           [[(-0.06, 0.02), (0.06, -0.14), (-0.02, -0.33)], [(-0.06, 0.02), (-0.22, -0.06), (-0.38, 0.0)]])
    b.poly([(-0.02, -0.44), (0.24, -0.44), (0.24, -0.30), (-0.02, -0.38)], c)
    b.line([(-0.45, -0.44), (0.45, -0.44)], 0.05, c, "flat")


def digging_slip(b, c):
    """滑って転ぶ人"""
    person(b, c, (-0.24, 0.24), [(-0.17, 0.10), (-0.05, -0.14)], [[(-0.17, 0.10), (-0.32, 0.0), (-0.40, -0.12)], [(-0.17, 0.10), (0.0, 0.14), (0.10, 0.24)]],
           [[(-0.05, -0.14), (0.16, -0.10), (0.30, 0.06)], [(-0.05, -0.14), (0.14, -0.24), (0.36, -0.20)]])
    b.line([(-0.45, -0.42), (0.45, -0.42)], 0.06, c, "flat")


def car(b, c, light=WHITE):
    """前から見た車"""
    b.poly([(-0.26, 0.05), (-0.18, 0.27), (0.18, 0.27), (0.26, 0.05)], c)
    b.poly(box(-0.36, -0.20, 0.72, 0.28, 0.07), c)
    for x in (-0.33, 0.19):
        b.poly(box(x, -0.33, 0.14, 0.18, 0.02), c)
    b.poly([(-0.19, 0.07), (-0.14, 0.21), (0.14, 0.21), (0.19, 0.07)], light)
    for x in (-0.24, 0.24):
        b.disc(x, -0.06, 0.05, light, 20)


def _wheels(b, c, places, light, r=0.085):
    for x in places:
        b.disc(x, -0.21, r + 0.03, light, 28)
        b.disc(x, -0.21, r, c, 28)


def truck(b, c, light=WHITE):
    """横から見たトラック（左向き）"""
    b.poly(box(-0.18, -0.18, 0.66, 0.42, 0.02), c)
    b.poly([(-0.48, -0.18), (-0.48, 0.02), (-0.41, 0.18), (-0.21, 0.18), (-0.21, -0.18)], c)
    b.poly([(-0.43, 0.02), (-0.38, 0.13), (-0.27, 0.13), (-0.27, 0.02)], light)
    _wheels(b, c, (-0.33, 0.20, 0.37), light)


def bus(b, c, light=WHITE):
    b.poly(box(-0.48, -0.19, 0.96, 0.45, 0.06), c)
    for i in range(5):
        b.poly(box(-0.43 + 0.175 * i, 0.03, 0.14, 0.15, 0.015), light)
    _wheels(b, c, (-0.27, 0.27), light)


def bicycle(b, c, light=WHITE):
    for x in (-0.27, 0.27):
        b.ring(x, -0.13, 0.19, 0.045, c)
    b.line([(-0.27, -0.13), (-0.12, 0.14), (0.17, 0.14), (0.0, -0.13), (-0.27, -0.13)], 0.04, c)
    b.line([(0.0, -0.13), (-0.15, 0.22)], 0.04, c)
    b.line([(0.27, -0.13), (0.15, 0.27), (0.27, 0.30)], 0.04, c)
    b.line([(-0.24, 0.23), (-0.07, 0.23)], 0.055, c)


def motorbike(b, c, light=WHITE):
    for x in (-0.30, 0.30):
        b.ring(x, -0.17, 0.16, 0.06, c)
    b.poly([(-0.26, 0.02), (0.02, 0.0), (0.12, 0.10), (0.22, 0.06), (0.10, -0.18), (-0.14, -0.18)], c)
    b.line([(0.30, -0.17), (0.17, 0.18), (0.06, 0.22)], 0.05, c)
    b.line([(-0.36, 0.06), (-0.06, 0.05)], 0.07, c)
    person(b, c, (0.0, 0.42), [(-0.04, 0.27), (-0.14, 0.08)], [[(-0.04, 0.27), (0.06, 0.14), (0.14, 0.19)]], [[(-0.14, 0.08), (0.04, 0.04), (0.0, -0.14)]], 0.085, 0.07)


def cart(b, c, light=WHITE):
    """荷車を引く人"""
    b.poly(box(-0.46, -0.10, 0.44, 0.10), c)
    b.ring(-0.24, -0.22, 0.17, 0.045, c)
    b.line([(-0.05, -0.05), (0.24, 0.0)], 0.04, c)
    b.inside(0.27, 0.0, 0.84, walker, c)


def train(b, c, light=WHITE):
    b.poly(box(-0.30, -0.24, 0.60, 0.58, 0.10), c)
    b.poly(box(-0.21, 0.02, 0.18, 0.20, 0.02), light)
    b.poly(box(0.03, 0.02, 0.18, 0.20, 0.02), light)
    for x in (-0.18, 0.18):
        b.disc(x, -0.12, 0.045, light, 20)
    b.line([(-0.18, -0.27), (-0.30, -0.44)], 0.05, c)
    b.line([(0.18, -0.27), (0.30, -0.44)], 0.05, c)
    b.line([(-0.25, -0.36), (0.25, -0.36)], 0.04, c)
    b.line([(-0.12, 0.44), (0.12, 0.44)], 0.04, c)
    b.line([(-0.10, 0.44), (0.0, 0.34), (0.10, 0.44)], 0.03, c)


def signal(b, c, light=None):
    b.poly(box(-0.40, -0.15, 0.80, 0.30, 0.10), c)
    for x, q in ((-0.25, GREEN), (0.0, YELLOW), (0.25, RED)):
        b.disc(x, 0.0, 0.095, q, 28)


def deer(b, c):
    b.poly([(-0.36, 0.06), (-0.34, -0.10), (0.10, -0.10), (0.20, 0.10), (0.28, 0.30), (0.40, 0.24), (0.42, 0.30), (0.28, 0.40), (0.20, 0.36), (0.08, 0.10), (-0.30, 0.13)], c)
    for pts in ([(-0.31, -0.06), (-0.38, -0.26), (-0.30, -0.46)], [(-0.24, -0.06), (-0.22, -0.28), (-0.12, -0.44)], [(0.04, -0.06), (0.16, -0.22), (0.10, -0.40)],
                [(0.10, -0.06), (0.26, -0.16), (0.32, -0.34)], [(0.25, 0.38), (0.18, 0.49)], [(0.29, 0.38), (0.32, 0.49)], [(0.21, 0.44), (0.12, 0.44)], [(-0.34, 0.08), (-0.42, 0.14)]):
        b.line(pts, 0.05, c)


def rocks(b, c):
    b.poly([(-0.48, -0.44), (-0.48, 0.42), (-0.30, 0.40), (-0.22, 0.18), (-0.10, 0.06), (-0.06, -0.14), (0.08, -0.26), (0.12, -0.44)], c)
    for x, y, r in ((0.02, 0.24, 0.09), (0.20, 0.02, 0.075), (0.30, -0.22, 0.10), (0.08, 0.02, 0.045)):
        b.poly([(x + r * k * math.cos(math.radians(a)), y + r * k * math.sin(math.radians(a))) for a, k in ((10, 1), (70, 0.85), (125, 1.05), (190, 0.9), (250, 1.05), (310, 0.85))], c)
    b.line([(0.05, -0.41), (0.48, -0.41)], 0.06, c, "flat")


def skid(b, c, light=YELLOW):
    b.inside(0.0, 0.16, 0.72, car, c, light)
    for x in (-0.16, 0.16):
        b.line([(x, -0.12), (x + 0.08, -0.22), (x - 0.08, -0.33), (x, -0.45)], 0.055, c)


def horn(b, c):
    b.poly([(-0.36, -0.07), (-0.36, 0.07), (-0.16, 0.07), (0.10, 0.24), (0.10, -0.24), (-0.16, -0.07)], c)
    for r in (0.12, 0.24):
        b.arc(0.14, 0.0, r, -48, 48, 0.05, c)


def bump(b, c):
    b.poly([(-0.44, -0.18)] + [(-0.44 + 0.44 * i / 12, -0.10 + 0.22 * math.sin(math.pi * i / 12)) for i in range(13)]
           + [(0.44 * i / 12, -0.10 + 0.22 * math.sin(math.pi * i / 12)) for i in range(1, 13)] + [(0.44, -0.18)], c)


def hill(b, c, up=True):
    b.poly([(-0.42, -0.26), (0.42, -0.26), (0.42, 0.22)] if up else [(-0.42, 0.22), (-0.42, -0.26), (0.42, -0.26)], c)


def bolt(b, c):
    b.poly([(0.08, 0.46), (-0.20, -0.04), (-0.02, -0.04), (-0.12, -0.46), (0.22, 0.10), (0.03, 0.10), (0.20, 0.46)], c)


def flame(b, c, light=None):
    b.poly([(0.0, 0.46), (0.07, 0.26), (0.20, 0.12), (0.28, -0.08), (0.26, -0.28), (0.13, -0.42), (-0.13, -0.42), (-0.26, -0.28), (-0.28, -0.08), (-0.20, 0.08), (-0.14, 0.0), (-0.09, 0.24)], c)
    if light:
        b.poly([(0.0, 0.06), (0.09, -0.08), (0.12, -0.24), (0.05, -0.34), (-0.05, -0.34), (-0.12, -0.24), (-0.08, -0.10)], light)


def cigarette(b, c, light=None):
    b.poly(box(-0.42, -0.14, 0.58, 0.12), c)
    b.poly(box(0.19, -0.14, 0.05, 0.12), c)
    b.poly(box(0.27, -0.14, 0.05, 0.12), c)
    b.line([(0.22, 0.02), (0.28, 0.12), (0.20, 0.20), (0.27, 0.32)], 0.045, c)


def hand(b, c, light=None):
    """止まれの手"""
    b.poly(box(-0.20, -0.38, 0.40, 0.42, 0.10), c)
    for x, y in ((-0.155, 0.27), (-0.05, 0.36), (0.055, 0.33), (0.155, 0.22)):
        b.line([(x, -0.05), (x, y)], 0.09, c)
    b.line([(-0.14, -0.28), (-0.32, -0.02), (-0.33, 0.06)], 0.09, c)


def _face(b, c):
    b.poly([(-0.20, 0.12), (0.20, 0.12), (0.20, -0.10), (0.12, -0.26), (0.10, -0.32), (0.26, -0.40), (0.34, -0.46), (-0.34, -0.46), (-0.26, -0.40), (-0.10, -0.32), (-0.12, -0.26), (-0.20, -0.10)], c)


def helmet(b, c, light=None):
    _face(b, c)
    b.poly([(-0.27, 0.12)] + [(0.24 * math.cos(math.radians(a)), 0.14 + 0.28 * math.sin(math.radians(a))) for a in range(180, -1, -15)] + [(0.27, 0.12), (0.33, 0.05), (-0.33, 0.05)], c)
    if light:
        b.line([(-0.33, 0.045), (0.33, 0.045)], 0.022, light, "flat")
        b.line([(-0.17, 0.02), (-0.09, -0.24), (0.09, -0.24), (0.17, 0.02)], 0.022, light)


def mask(b, c, light=None):
    _face(b, c)
    b.poly([(-0.21, 0.10)] + [(0.21 * math.cos(math.radians(a)), 0.10 + 0.27 * math.sin(math.radians(a))) for a in range(180, -1, -15)], c)
    if light:
        b.poly([(-0.20, 0.0), (-0.12, 0.04), (0.12, 0.04), (0.20, 0.0), (0.13, -0.20), (-0.13, -0.20)], light)
        b.disc(0.0, -0.08, 0.065, c, 28)


def goggles(b, c, light=None):
    _face(b, c)
    b.poly([(-0.21, 0.10)] + [(0.21 * math.cos(math.radians(a)), 0.10 + 0.27 * math.sin(math.radians(a))) for a in range(180, -1, -15)], c)
    if light:
        for x in (-0.185, 0.015):
            b.poly(box(x, 0.0, 0.17, 0.12, 0.04), light)
        b.line([(-0.22, 0.07), (0.22, 0.07)], 0.025, light, "flat")


def earmuffs(b, c, light=None):
    _face(b, c)
    b.poly([(-0.19, 0.10)] + [(0.19 * math.cos(math.radians(a)), 0.10 + 0.24 * math.sin(math.radians(a))) for a in range(180, -1, -15)], c)
    b.arc(0.0, 0.08, 0.31, 0, 180, 0.05, c)
    for x in (-0.36, 0.22):
        b.poly(box(x, -0.10, 0.14, 0.26, 0.05), c)


def boots(b, c, light=None):
    for x in (-0.40, 0.03):
        b.poly([(x, 0.36), (x + 0.19, 0.36), (x + 0.19, -0.10), (x + 0.36, -0.20), (x + 0.38, -0.32), (x, -0.32)], c)
        b.poly(box(x - 0.01, -0.40, 0.40, 0.06), c)


def harness(b, c, light=None):
    person(b, c, (0.0, 0.30), [(0.0, 0.14), (0.0, -0.12)], [[(0.0, 0.14), (-0.20, 0.02), (-0.24, -0.16)], [(0.0, 0.14), (0.20, 0.02), (0.24, -0.16)]],
           [[(-0.03, -0.12), (-0.10, -0.46)], [(0.03, -0.12), (0.10, -0.46)]], 0.115)
    if light:
        b.line([(-0.075, 0.18), (0.075, -0.08)], 0.028, light, "flat")
        b.line([(0.075, 0.18), (-0.075, -0.08)], 0.028, light, "flat")
        b.line([(-0.10, -0.10), (0.10, -0.10)], 0.028, light, "flat")
    b.line([(0.02, 0.10), (0.30, 0.34), (0.30, 0.46)], 0.03, c)
    b.line([(0.12, 0.46), (0.48, 0.46)], 0.05, c, "flat")


def hook(b, c, light=None):
    """つり荷と、下の人"""
    b.line([(0.0, 0.48), (0.0, 0.34)], 0.04, c)
    b.line([(-0.20, 0.18), (0.0, 0.34), (0.20, 0.18)], 0.035, c)
    b.poly(box(-0.28, 0.0, 0.56, 0.18), c)
    b.inside(0.0, -0.26, 0.46, walker, c)


def excavator(b, c, light=WHITE):
    b.poly(box(-0.42, -0.36, 0.46, 0.15, 0.07), c)
    b.poly([(-0.40, -0.18), (-0.40, 0.02), (-0.20, 0.06), (-0.20, 0.22), (0.0, 0.22), (0.04, 0.0), (0.04, -0.18)], c)
    b.poly([(-0.15, 0.05), (-0.15, 0.17), (-0.03, 0.17), (0.0, 0.05)], light)
    b.line([(0.02, -0.06), (0.16, 0.32), (0.36, 0.10)], 0.06, c)
    b.line([(0.36, 0.10), (0.34, -0.14)], 0.05, c)
    b.poly([(0.40, -0.12), (0.26, -0.12), (0.18, -0.30), (0.34, -0.34)], c)


def pit(b, c, light=None):
    """開口部に落ちそうな人"""
    b.line([(-0.48, -0.10), (-0.14, -0.10), (-0.14, -0.44)], 0.07, c, "flat")
    b.line([(0.48, -0.10), (0.20, -0.10), (0.20, -0.44)], 0.07, c, "flat")
    person(b, c, (0.10, 0.38), [(0.04, 0.24), (-0.05, 0.08)], [[(0.04, 0.24), (0.20, 0.26), (0.30, 0.34)], [(0.04, 0.24), (-0.12, 0.28), (-0.22, 0.22)]],
           [[(-0.05, 0.08), (0.06, -0.02), (0.05, -0.20)], [(-0.05, 0.08), (-0.22, 0.05), (-0.24, -0.05)]], 0.085, 0.075)


def dropping(b, c, light=None):
    """落ちてくる物と人"""
    for x, y, r in ((-0.20, 0.36, 0.08), (0.06, 0.40, 0.06), (0.24, 0.28, 0.075)):
        b.poly(box(x - r, y - r, 2 * r, 2 * r), c)
        b.line([(x, y + r + 0.02), (x, y + r + 0.10)], 0.025, c)
    helmet_size = 0.60
    b.inside(0.0, -0.18, helmet_size, helmet, c, light)


def gas(b, c, light=None):
    """酸欠・ガス: マンホールの中で倒れる人"""
    b.line([(-0.44, 0.30), (-0.44, -0.40), (0.44, -0.40), (0.44, 0.30)], 0.05, c, "flat")
    b.disc(-0.22, -0.24, 0.075, c, 24)
    b.line([(-0.10, -0.26), (0.10, -0.29)], 0.12, c)
    b.line([(0.10, -0.29), (0.34, -0.32)], 0.08, c)
    for x in (-0.20, 0.0, 0.20):
        b.line([(x, -0.06), (x + 0.05, 0.04), (x - 0.05, 0.16), (x, 0.28)], 0.04, c)


def extinguisher(b, c, light=None):
    b.poly(box(-0.14, -0.44, 0.28, 0.62, 0.08), c)
    b.poly(box(-0.05, 0.16, 0.10, 0.12), c)
    b.line([(-0.14, 0.34), (0.16, 0.40)], 0.05, c)
    b.line([(0.04, 0.28), (0.26, 0.22), (0.30, -0.10)], 0.045, c)


def broom(b, c, light=None):
    b.line([(0.28, 0.44), (-0.06, -0.10)], 0.05, c)
    b.poly([(-0.14, -0.06), (0.04, -0.16), (-0.04, -0.44), (-0.34, -0.30)], c)
    b.poly(box(0.12, -0.44, 0.30, 0.24, 0.03), c)


def stairs(b, c, light=None):
    b.poly([(-0.46, -0.42), (-0.46, -0.30), (-0.28, -0.30), (-0.28, -0.16), (-0.10, -0.16), (-0.10, -0.02), (0.08, -0.02), (0.08, 0.12), (0.26, 0.12), (0.26, 0.26), (0.46, 0.26), (0.46, -0.42)], c)
    b.arrow([(-0.44, 0.0), (-0.02, 0.36)], 0.06, c)


def toilet(b, c, light=None):
    for x, skirt in ((-0.20, False), (0.20, True)):
        b.disc(x, 0.34, 0.075, c, 28)
        if skirt:
            b.poly([(x - 0.06, 0.24), (x + 0.06, 0.24), (x + 0.17, -0.12), (x - 0.17, -0.12)], c)
        else:
            b.poly(box(x - 0.11, -0.10, 0.22, 0.34, 0.03), c)
        for d in (-0.045, 0.045):
            b.line([(x + d, -0.10), (x + d, -0.42)], 0.065, c)


def cup(b, c, light=None):
    b.poly([(-0.26, 0.10), (0.18, 0.10), (0.12, -0.26), (-0.20, -0.26)], c)
    b.ring(0.20, -0.04, 0.12, 0.045, c)
    b.poly(box(-0.34, -0.38, 0.60, 0.06), c)
    for x in (-0.14, 0.04):
        b.line([(x, 0.16), (x + 0.04, 0.24), (x - 0.03, 0.32), (x + 0.02, 0.42)], 0.035, c)


def parking(b, c, light=None):
    b.text("P", -0.4, -0.45, 0.8, 0.9, c, font="Roboto-Bold.ttf")


def alert(b, c, light=None):
    b.poly([(-0.09, 0.44), (0.09, 0.44), (0.055, -0.14), (-0.055, -0.14)], c)
    b.disc(0.0, -0.32, 0.085, c, 28)


def swimmer(b, c, light=None):
    b.disc(0.16, 0.12, 0.08, c, 28)
    b.line([(0.06, -0.02), (-0.26, -0.06)], 0.12, c)
    b.line([(0.05, 0.0), (0.0, 0.20), (0.18, 0.28)], 0.07, c)
    for y in (-0.20, -0.36):
        b.line([(-0.45 + 0.9 * i / 18, y + 0.035 * math.sin(i * math.pi / 3)) for i in range(19)], 0.045, c)


def crane(b, c, light=WHITE):
    b.poly(box(-0.46, -0.30, 0.62, 0.14, 0.03), c)
    b.poly([(-0.06, -0.16), (-0.06, 0.02), (0.12, 0.02), (0.16, -0.16)], c)
    _w = (-0.34, -0.02)
    for x in _w:
        b.disc(x, -0.33, 0.10, light, 24)
        b.disc(x, -0.33, 0.075, c, 24)
    b.line([(-0.30, -0.12), (0.30, 0.42)], 0.065, c)
    b.line([(0.30, 0.42), (0.30, 0.10)], 0.025, c)
    b.poly(box(0.21, -0.06, 0.18, 0.14), c)


def sleeping(b, c, light=None):
    """夜間（月）"""
    b.add(c, circle(0.0, 0.0, 0.38), [])
    if light:
        b.disc(0.16, 0.10, 0.31, light)


# ---------------------------------------------------------------- 立体と印刷に使う
def layers(board):
    """重なる順を、できるだけ少ない段に分ける: [(段の番号, 色, 形の一覧), ...]"""
    out, placed = [], []
    for color, shapes in board.ink:
        xs = [p[0] for outer, _ in shapes for p in outer]
        ys = [p[1] for outer, _ in shapes for p in outer]
        if not xs:
            continue
        area_box = (min(xs), min(ys), max(xs), max(ys))
        level = 0
        for n, other in placed:
            if n >= level and other[0] < area_box[2] and other[2] > area_box[0] and other[1] < area_box[3] and other[3] > area_box[1]:
                level = n + 1
        placed.append((level, area_box))
        out.append((level, color, shapes))
    return out


def svg(board, scale=1.0):
    """印刷用のファイル（mm の実寸）"""
    w, h = board.w * scale, board.h * scale
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:g}mm" height="{h:g}mm" viewBox="0 0 {w:g} {h:g}">']
    for color, shapes in board.ink:
        d = []
        for outer, holes in shapes:
            for loop in [outer] + holes:
                d.append("M" + "L".join(f"{p[0] * scale:.2f} {h - p[1] * scale:.2f}" for p in loop) + "Z")
        out.append(f'<path fill="#{"".join(f"{round(c * 255):02x}" for c in color)}" fill-rule="nonzero" d="{"".join(d)}"/>'
                   if not any(q for _, q in shapes) else
                   "".join(f'<path fill="#{"".join(f"{round(c * 255):02x}" for c in color)}" fill-rule="evenodd" d="'
                           + "".join("M" + "L".join(f"{p[0] * scale:.2f} {h - p[1] * scale:.2f}" for p in loop) + "Z" for loop in [outer] + holes) + '"/>'
                           for outer, holes in shapes))
    return "\n".join(out + ["</svg>"])

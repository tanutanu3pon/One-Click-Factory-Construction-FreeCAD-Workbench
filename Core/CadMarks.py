# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/CadMarks.py
"""雲マークと吹き出しの輪郭の計算（FreeCAD を使わない）

輪郭は、部品 ("line", 始点, 終点) と ("arc", 中心, 半径, 始まりの角度, 回る角度) を並べたもの。角度はラジアン。
"""
import math

ROUND, SQUARE, OVAL, THOUGHT, BURST, LEADER, BOXED, NUMBER = range(8)
ARROW, DOT, NONE = range(3)
SWEEP = math.radians(110)                            # 雲の弧1つの丸み


# ---------------------------------------------------------------- 部品
def length(part):
    return math.dist(part[1], part[2]) if part[0] == "line" else abs(part[2] * part[4])


def spot(part, f):
    """部品の上の点。f は 0（始まり）から 1（終わり）"""
    if part[0] == "line":
        (ax, ay), (bx, by) = part[1:3]
        return ax + (bx - ax) * f, ay + (by - ay) * f
    (cx, cy), r, start, sweep = part[1:]
    return cx + r * math.cos(start + sweep * f), cy + r * math.sin(start + sweep * f)


def cut(part, a, b):
    """部品の a から b まで（0～1）"""
    if part[0] == "line":
        return "line", spot(part, a), spot(part, b)
    return "arc", part[1], part[2], part[3] + part[4] * a, part[4] * (b - a)


def run(parts, fine=math.pi / 24):
    """下描きのための点の並び"""
    out = [spot(parts[0], 0)]
    for part in parts:
        n = 1 if part[0] == "line" else max(2, int(abs(part[4]) / fine) + 1)
        out += [spot(part, i / n) for i in range(1, n + 1)]
    return out


def bulge(a, b, sweep=SWEEP):
    """a から b へ、進む向きの右側へふくらむ弧"""
    size = math.dist(a, b)
    r = size / (2 * math.sin(sweep / 2))
    ux, uy = (b[0] - a[0]) / size, (b[1] - a[1]) / size
    d = r * math.cos(sweep / 2)
    c = ((a[0] + b[0]) / 2 - uy * d, (a[1] + b[1]) / 2 + ux * d)
    return "arc", c, r, math.atan2(a[1] - c[1], a[0] - c[0]), sweep


def turn_of(points):
    """囲む面積（左回りなら正）"""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) / 2


# ---------------------------------------------------------------- 雲
def cloud(points, closed, size, flip=False):
    """点の並びに沿った雲。size は弧1つの幅の目安。角を弧の境目にし、角と角の間は同じ幅に分ける"""
    row = [points[0]]
    for p in points[1:]:
        if math.dist(p, row[-1]) > 1e-9:
            row.append(p)
    if closed and len(row) > 2 and math.dist(row[0], row[-1]) < 1e-9:
        row.pop()
    if len(row) < 2:
        return []
    if closed and turn_of(row) < 0:
        row.reverse()                                # 左回りにそろえると、右側が外になる
    if flip:
        row.reverse()
    n = len(row)

    def _bend(i):
        a, b, c = row[i - 1], row[i], row[(i + 1) % n]
        d = math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0])
        return abs((d + math.pi) % (2 * math.pi) - math.pi)

    corners = [i for i in range(0 if closed else 1, n if closed else n - 1) if _bend(i) > math.radians(25)]
    if closed:
        start = corners[0] if corners else 0
        row = row[start:] + row[:start] + [row[start]]
        marks = [i - start for i in corners] + [n] if corners else [0, n]
    else:
        marks = [0] + corners + [n - 1]
    out = []
    for a, b in zip(marks, marks[1:]):
        piece = row[a:b + 1]
        far = [0.0]
        for p, q in zip(piece, piece[1:]):
            far.append(far[-1] + math.dist(p, q))
        count = max(3 if closed and len(marks) == 2 else 1, round(far[-1] / size))
        stops, k = [piece[0]], 0
        for j in range(1, count):
            want = far[-1] * j / count
            while far[k + 1] < want:
                k += 1
            f = (want - far[k]) / (far[k + 1] - far[k])
            stops.append((piece[k][0] + (piece[k + 1][0] - piece[k][0]) * f, piece[k][1] + (piece[k + 1][1] - piece[k][1]) * f))
        stops.append(piece[-1])
        out += [bulge(p, q) for p, q in zip(stops, stops[1:]) if math.dist(p, q) > 1e-9]
    return out


def auto_size(points, closed):
    """弧の幅の目安。まわりに 30 個ほど並ぶ大きさ"""
    row = points + points[:1] if closed else points
    return max(sum(math.dist(a, b) for a, b in zip(row, row[1:])) / 30, 1e-6)


def box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def oval(x0, y0, x1, y1, n=72):
    cx, cy, a, b = (x0 + x1) / 2, (y0 + y1) / 2, abs(x1 - x0) / 2, abs(y1 - y0) / 2
    return [(cx + a * math.cos(2 * math.pi * i / n), cy + b * math.sin(2 * math.pi * i / n)) for i in range(n)]


# ---------------------------------------------------------------- 吹き出し
def _circle(c, r):
    return [("arc", c, r, 0.0, 2 * math.pi)]


def _lines(points):
    return [("line", a, b) for a, b in zip(points, points[1:] + points[:1])]


def _rounded(x0, y0, x1, y1, r):
    q = math.pi / 2
    return [("line", (x0 + r, y0), (x1 - r, y0)), ("arc", (x1 - r, y0 + r), r, -q, q), ("line", (x1, y0 + r), (x1, y1 - r)), ("arc", (x1 - r, y1 - r), r, 0.0, q),
            ("line", (x1 - r, y1), (x0 + r, y1)), ("arc", (x0 + r, y1 - r), r, q, q), ("line", (x0, y1 - r), (x0, y0 + r)), ("arc", (x0 + r, y0 + r), r, 2 * q, q)]


def _oval_arcs(cx, cy, a, b, n=24):
    """だ円を、つながった円弧で表す"""
    def _at(i):
        return cx + a * math.cos(math.pi * i / n), cy + b * math.sin(math.pi * i / n)
    out = []
    for i in range(0, 2 * n, 2):
        p, m, q = _at(i), _at(i + 1), _at(i + 2)
        d = 2 * (p[0] * (m[1] - q[1]) + m[0] * (q[1] - p[1]) + q[0] * (p[1] - m[1]))
        s = [x * x + y * y for x, y in (p, m, q)]
        c = ((s[0] * (m[1] - q[1]) + s[1] * (q[1] - p[1]) + s[2] * (p[1] - m[1])) / d, (s[0] * (q[0] - m[0]) + s[1] * (p[0] - q[0]) + s[2] * (m[0] - p[0])) / d)
        start = math.atan2(p[1] - c[1], p[0] - c[0])
        out.append(("arc", c, math.dist(c, p), start, (math.atan2(q[1] - c[1], q[0] - c[0]) - start) % (2 * math.pi)))
    return out


def toward(parts, center, tip):
    """中心から tip の向きにある、輪郭の上の所（始まりからの道のり, 点）"""
    want, best, far = math.atan2(tip[1] - center[1], tip[0] - center[0]), None, 0.0
    for part in parts:
        n = 40
        for i in range(n + 1):
            x, y = spot(part, i / n)
            off = abs((math.atan2(y - center[1], x - center[0]) - want + math.pi) % (2 * math.pi) - math.pi)
            if best is None or off < best[0]:
                best = (off, far + length(part) * i / n, (x, y))
        far += length(part)
    return best[1:]


def tail(parts, center, tip, half):
    """輪郭に、tip へのびるしっぽを付ける"""
    full = sum(length(p) for p in parts)
    s, _p = toward(parts, center, tip)
    half = min(half, full * 0.12)
    a, b = (s + half) % full, (s - half) % full      # a から1周して b まで残す
    if b <= a:
        b += full
    out, far = [], 0.0
    for part in parts + parts:
        size = length(part)
        lo, hi = max(a, far), min(b, far + size)
        if hi - lo > 1e-9 * full:
            out.append(cut(part, (lo - far) / size, (hi - far) / size))
        far += size
    first, last = spot(out[0], 0), spot(out[-1], 1)
    return out + [("line", last, tip), ("line", tip, first)]


def inside(parts, p):
    row, hit = run(parts), False
    for (x0, y0), (x1, y1) in zip(row, row[1:]):
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < (x1 - x0) * (p[1] - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


def callout(kind, wide, high, size, at, tip, mark=ARROW, pad=0.6):
    """吹き出しの形。wide・high は文字の大きさ、size は文字の高さ、at は文字のまん中、tip は指す所

    戻り値: {"loops": [閉じた輪郭, ...], "lines": [開いた線, ...], "fills": [塗る多角形, ...], "dots": [(中心, 半径), ...]}
    """
    out = {"loops": [], "lines": [], "fills": [], "dots": []}
    x, y = at
    w, h = wide + 2 * pad * size, high + 2 * pad * size
    x0, y0, x1, y1 = x - w / 2, y - h / 2, x + w / 2, y + h / 2
    if kind in (ROUND, SQUARE, OVAL, THOUGHT, BURST):
        if kind == ROUND:
            body = _rounded(x0, y0, x1, y1, 0.32 * min(w, h))
        elif kind == SQUARE:
            body = _lines(box(x0, y0, x1, y1))
        elif kind == OVAL:
            body = _oval_arcs(x, y, 0.72 * w, 0.72 * h)
        elif kind == THOUGHT:
            a, b = 0.64 * w, 0.64 * h
            row = oval(x - a, y - b, x + a, y + b)
            body = cloud(row, True, max(1.1 * size, auto_size(row, True) * 1.9))
        else:
            n = max(9, min(20, round((w + h) / (1.3 * size)) + 5))
            want = math.atan2((tip[1] - y) / h, (tip[0] - x) / w)
            row = []
            for i in range(n):                       # とげの1本を、指す向きに合わせる
                for j, k in ((0, (1.16, 1.02, 1.10)[i % 3]), (0.5, 0.78)):
                    u = want + 2 * math.pi * (i + j) / n
                    row.append((x + w * k * math.cos(u), y + h * k * math.sin(u)))
            body = _lines(row)
            if not inside(body, tip):
                row[0] = tip
                body = _lines(row)
            out["loops"].append(body)
            return out
        if not inside(body, tip):
            if kind == THOUGHT:
                _s, p = toward(body, at, tip)
                far = math.dist(p, tip)
                for f, k in ((0.28, 0.42), (0.62, 0.28), (0.90, 0.17)):
                    c, r = (p[0] + (tip[0] - p[0]) * f, p[1] + (tip[1] - p[1]) * f), min(k * size, 0.16 * far)
                    if r > 1e-9:
                        out["loops"].append(_circle(c, r))
            else:
                body = tail(body, at, tip, 0.2 * min(w, h))
        out["loops"].insert(0, body)
        return out
    gap = 0.35 * size
    if kind == LEADER:                               # 文字の下に横線を引き、近いほうの端からのばす
        low = y - high / 2 - gap
        ends = [(x - wide / 2 - gap, low), (x + wide / 2 + gap, low)]
        near = min(ends, key=lambda p: math.dist(p, tip))
        far = ends[0] if near is ends[1] else ends[1]
        line = [far, near, tip]
    elif kind == BOXED:
        out["loops"].append(_lines(box(x0, y0, x1, y1)))
        near = min(((x0, y), (x1, y), (x, y0), (x, y1)), key=lambda p: math.dist(p, tip))
        line = [] if x0 <= tip[0] <= x1 and y0 <= tip[1] <= y1 else [near, tip]
    else:
        r = max(math.hypot(wide, high) / 2 + 0.3 * size, 0.85 * size)
        out["loops"].append(_circle(at, r))
        far = math.dist(at, tip)
        line = [] if far <= r * 1.001 else [(x + (tip[0] - x) * r / far, y + (tip[1] - y) * r / far), tip]
    if len(line) > 1:
        a, last = line[-2], math.dist(line[-2], tip)
        if mark == ARROW and last > 1e-9:
            big = min(0.9 * size, 0.7 * last)
            ux, uy = (tip[0] - a[0]) / last, (tip[1] - a[1]) / last
            back = (tip[0] - ux * big, tip[1] - uy * big)
            out["fills"].append([tip, (back[0] - uy * big / 6, back[1] + ux * big / 6), (back[0] + uy * big / 6, back[1] - ux * big / 6)])
            line[-1] = back
        elif mark == DOT:
            out["dots"].append((tip, 0.18 * size))
        out["lines"].append([("line", p, q) for p, q in zip(line, line[1:]) if math.dist(p, q) > 1e-9])
    return out

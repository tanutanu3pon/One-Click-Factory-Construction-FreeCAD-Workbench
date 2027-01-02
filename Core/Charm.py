# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Charm.py
"""小さな飾りの輪郭: 直線・円弧・なめらかな曲線でできた輪郭から、穴のあいた板を作る

輪郭（path）は、次のどれか
  [("line", 始まりの点), ("line", 点), ("arc", 途中の点, 終わりの点), ...]   閉じた線。最初の1つは始まりの点
     途中に ("curve", [点, ...]) を入れると、今の点からそれらの点を通る、なめらかな線になる
  ("round", x, y, 半径)                                                       円
  ("loop", [点, ...])                                                         点を通る、なめらかな閉じた曲線
"""
import math

import Part

from Core.MakeKit import circle, make_arc, vec


def points(path):
    """輪郭を点の並びにする（下絵と、面積の見積もりのため）"""
    if path[0] == "round":
        return circle(path[1], path[2], path[3], 48)
    if path[0] == "loop":
        return list(path[1])
    out = [tuple(path[0][-1])]
    for p in path[1:]:
        out += make_arc(out[-1], p[1], p[2]) if p[0] == "arc" else list(p[1]) if p[0] == "curve" else [tuple(p[1])]
    if math.dist(out[0], out[-1]) < 1e-7:
        out.pop()
    return out


def area(path):
    ring = points(path)
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2


def wire(path, z=0.0):
    if path[0] == "round":
        return Part.Wire([Part.makeCircle(path[3], vec(path[1], path[2], z))])
    if path[0] == "loop":
        curve = Part.BSplineCurve()
        curve.interpolate([vec(x, y, z) for x, y in path[1]], PeriodicFlag=True)
        return Part.Wire([curve.toShape()])
    edges, now = [], vec(*path[0][-1], z)
    for p in path[1:] + [("line", path[0][-1])]:
        if p[0] == "curve":
            curve = Part.BSplineCurve()
            curve.interpolate([now] + [vec(x, y, z) for x, y in p[1]])
            edges.append(curve.toShape())
            now = vec(*p[1][-1], z)
            continue
        then = vec(*p[-1], z)
        if (then - now).Length < 1e-6:
            continue
        edges.append(Part.Arc(now, vec(*p[1], z), then).toShape() if p[0] == "arc" else Part.makeLine(now, then))
        now = then
    return Part.Wire(edges)


def flat(outer, holes, high, z=0.0):
    """穴のあいた板。下の面が z、厚みが high"""
    wires = [wire(p, z) for p in [outer] + list(holes)]
    face = Part.makeFace(wires, "Part::FaceMakerBullseye") if holes else Part.Face(wires[0])
    return face.extrude(vec(0, 0, high))


def polygon(ring):
    """点の並びを、直線の輪郭にする"""
    return [("line", tuple(p)) for p in ring]


def hull(low, r_low, high, r_high):
    """縦に並んだ2つの円（中心の高さ low < high）を包む輪郭。しずくの形になる"""
    slope = (r_low - r_high) / (high - low)
    c, s = math.sqrt(max(1 - slope * slope, 0.0)), slope
    a, b = (r_low * c, low + r_low * s), (r_high * c, high + r_high * s)
    return [("line", a), ("line", b), ("arc", (0.0, high + r_high), (-b[0], b[1])), ("line", (-a[0], a[1])), ("arc", (0.0, low - r_low), a)]


def clip(ring, a, b):
    """出っ張りだけの多角形を、a から b へ向かう線の左側だけ残して切る"""
    side = [(b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) for p in ring]
    out = []
    for i, p in enumerate(ring):
        q, u, v = ring[(i + 1) % len(ring)], side[i], side[(i + 1) % len(ring)]
        if u >= 0:
            out.append(p)
        if u * v < 0:
            k = u / (u - v)
            out.append((p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k))
    return [p for i, p in enumerate(out) if math.dist(p, out[i - 1]) > 1e-4]


def inset(ring, gaps):
    """左まわりの、出っ張りだけの多角形を、辺ごとに gaps だけ内側へ寄せる。なくなれば空"""
    out = list(ring)
    for i, g in enumerate(gaps):
        a, b = ring[i], ring[(i + 1) % len(ring)]
        d = math.dist(a, b)
        nx, ny = -(b[1] - a[1]) / d * g, (b[0] - a[0]) / d * g
        out = clip(out, (a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny))
        if len(out) < 3:
            return []
    return out


def gap(one, two):
    """2つの点の並びの、いちばん近い所の距離（輪郭どうしの残りの幅を確かめる）"""
    def _near(p, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        k = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / max(dx * dx + dy * dy, 1e-12)))
        return math.hypot(p[0] - a[0] - k * dx, p[1] - a[1] - k * dy)
    return min(_near(p, a, b) for s, r in ((one, two), (two, one)) for p in s for a, b in zip(r, r[1:] + r[:1]))


def moved(path, x=0.0, y=0.0, angle=0.0):
    """輪郭を angle（ラジアン）だけ回してから、(x, y) ずらす"""
    c, s = math.cos(angle), math.sin(angle)
    go = lambda p: (p[0] * c - p[1] * s + x, p[0] * s + p[1] * c + y)
    if path[0] == "round":
        return ("round",) + go(path[1:3]) + (path[3],)
    if path[0] == "loop":
        return ("loop", [go(p) for p in path[1]])
    return [(p[0], [go(q) for q in p[1]]) if p[0] == "curve" else (p[0],) + tuple(go(q) for q in p[1:]) for p in path]


def heart(wide):
    """幅 wide のハート。上下の中央が原点"""
    e = math.sqrt(0.5)
    r = wide / (2 + 2 * e)
    cx, cy, drop = e * r, 3 * e * r, (3 * e + 1) * r / 2
    go = lambda x, y: (x, y - drop)
    return [("line", go(0, 0)), ("line", go(cx + r * e, cy - r * e)), ("arc", go(cx + r * math.cos(0.6), cy + r * math.sin(0.6)), go(0, cy + r * e)),
            ("arc", go(-cx - r * math.cos(0.6), cy + r * math.sin(0.6)), go(-cx - r * e, cy - r * e))]


def blossom(half, n=5):
    """花びらが n 枚の花。half = 中央から花びらの先まで"""
    turn, up = math.pi / n, math.pi / 2
    k = 1.14 * math.sin(turn)                        # 花びらの丸の半径 ÷ 中央からの距離。となりと少し重なる大きさ
    far = half / (1 + k)
    meet = far * math.cos(turn) + math.sqrt((k * far) ** 2 - (far * math.sin(turn)) ** 2)
    out = [("line", (meet * math.cos(up - turn), meet * math.sin(up - turn)))]
    for i in range(n):
        a = up + 2 * turn * i
        out.append(("arc", (half * math.cos(a), half * math.sin(a)), (meet * math.cos(a + turn), meet * math.sin(a + turn))))
    return out

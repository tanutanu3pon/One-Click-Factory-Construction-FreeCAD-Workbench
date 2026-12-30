# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/PlasterShapes.py
"""デッサンに使う立体の一覧。どれも大きさ s（いちばん長い所のおよその長さ）を受け取り、底が z=0 の立体を返す"""
import math

import Part

import Core.MakeKit as Kit
from Core.MakeKit import vec

SOFT = 0.6                                  # 石膏のような、わずかな角の丸み
GOLD = (1 + math.sqrt(5)) / 2


# ---------------------------------------------------------------- 面の一覧（下絵と、多面体の立体に使う）。大きさは高さ 1
def ring(n, r, z, turn=0.0):
    return [(r * math.cos(2 * math.pi * i / n + turn), r * math.sin(2 * math.pi * i / n + turn), z) for i in range(n)]


def prism(n, r, high, turn=0.0):
    a, b = ring(n, r, 0, turn), ring(n, r, high, turn)
    return [a[::-1], b] + [[a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]] for i in range(n)]


def pyramid(n, r, high, turn=0.0):
    a = ring(n, r, 0, turn)
    return [a[::-1]] + [[a[i], a[(i + 1) % n], (0, 0, high)] for i in range(n)]


def ball_profile(squash=0.0, flat=0.2, n=18):
    """球（squash が正なら卵形）。下は、転がらないように flat（直径との比）だけ平らにする"""
    start = math.asin(flat)
    spots = []
    for i in range(n + 1):
        a = start + (math.pi - start) * i / n           # 真下から測った角度
        z = -math.cos(a)
        spots.append((0.5 * math.sin(a) * (1 - squash * (z + 1) / 2), z))
    low = spots[0][1]
    return [(r, (z - low) / (1 - low)) for r, z in spots]


def hull(directions, distances=None):
    """外向きの方向と、中心からの距離（省けばどれも 1）から、多面体の面を作る"""
    unit = [tuple(c / math.sqrt(sum(p * p for p in d)) for c in d) for d in directions]
    far = distances or [1.0] * len(unit)
    corners = []
    n = len(unit)
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                a, b, c = unit[i], unit[j], unit[k]
                bc = (b[1] * c[2] - b[2] * c[1], b[2] * c[0] - b[0] * c[2], b[0] * c[1] - b[1] * c[0])
                det = sum(p * q for p, q in zip(a, bc))
                if abs(det) < 1e-6:
                    continue
                ca = (c[1] * a[2] - c[2] * a[1], c[2] * a[0] - c[0] * a[2], c[0] * a[1] - c[1] * a[0])
                ab = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
                spot = tuple((far[i] * bc[m] + far[j] * ca[m] + far[k] * ab[m]) / det for m in range(3))
                if all(sum(p * q for p, q in zip(spot, d)) <= g + 1e-6 for d, g in zip(unit, far)) and all(math.dist(spot, q) > 1e-5 for q in corners):
                    corners.append(spot)
    faces = []
    for d, g in zip(unit, far):
        own = [q for q in corners if abs(sum(p * r for p, r in zip(q, d)) - g) < 1e-5]
        if len(own) < 3:                                # ほかの面にかくれて、出てこない面
            continue
        side = (-d[1], d[0], 0.0) if abs(d[2]) < 0.9 else (1.0, 0.0, 0.0)
        k = sum(p * q for p, q in zip(side, d))
        side = tuple(p - k * q for p, q in zip(side, d))
        up = (d[1] * side[2] - d[2] * side[1], d[2] * side[0] - d[0] * side[2], d[0] * side[1] - d[1] * side[0])
        middle = tuple(sum(q[m] for q in own) / len(own) for m in range(3))
        faces.append(sorted(own, key=lambda q: math.atan2(sum((q[m] - middle[m]) * up[m] for m in range(3)) / math.sqrt(sum(c * c for c in up)),
                                                          sum((q[m] - middle[m]) * side[m] for m in range(3)) / math.sqrt(sum(c * c for c in side)))))
    return faces


def seated(faces):
    """1つの面が下になるように回し、高さ 1・床が z=0 にそろえる"""
    a, b, c = faces[0][:3]
    u, w = [b[m] - a[m] for m in range(3)], [c[m] - a[m] for m in range(3)]
    n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
    size = math.sqrt(sum(p * p for p in n))
    n = [p / size for p in n]                           # 外向き。これを真下へ向ける
    long = math.sqrt(sum(p * p for p in u))
    x = [p / long for p in u]
    z = [-p for p in n]
    y = [z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]]
    spin = [[tuple(sum(q[m] * axis[m] for m in range(3)) for axis in (x, y, z)) for q in f] for f in faces]
    low, high = min(q[2] for f in spin for q in f), max(q[2] for f in spin for q in f)
    k = 1 / (high - low)
    return [[(q[0] * k, q[1] * k, (q[2] - low) * k) for q in f] for f in spin]


def _dodeca():
    return [d for s in (1, -1) for r in (GOLD, -GOLD) for d in ((0, s, r), (s, r, 0), (r, 0, s))]


def _icosa():
    one = 1 / GOLD
    return ([(a, b, c) for a in (1, -1) for b in (1, -1) for c in (1, -1)]
            + [d for a in (1, -1) for b in (1, -1) for d in ((0, a * one, b * GOLD), (a * one, b * GOLD, 0), (a * GOLD, 0, b * one))])


def _twelve():
    return seated(hull(_dodeca()))


def _twenty():
    return seated(hull(_icosa()))


def _solid(faces, size):
    """出っ張りだけの形（へこみのない形）を、直方体から面ごとに切り落として作る"""
    spots = [q for f in faces for q in f]
    far = size * (max(max(abs(q[0]), abs(q[1])) for q in spots) + 0.2)
    high = size * max(q[2] for q in spots)
    solid = Part.makeBox(2 * far, 2 * far, high + 2 * far, vec(-far, -far, -far))
    middle = [sum(q[m] for q in spots) / len(spots) * size for m in range(3)]
    wide = 6 * far + 2 * high
    for f in faces:
        a, b, c = [vec(*[p * size for p in q]) for q in (f[0], f[1], f[len(f) // 2 + 1] if len(f) > 3 else f[2])]
        n = (b - a).cross(c - a)
        n.normalize()
        if n.dot(vec(*middle) - a) > 0:
            n = n * -1.0
        u = (b - a)
        u.normalize()
        w = n.cross(u)
        u, w = u * wide, w * wide
        square = [a - u - w, a + u - w, a + u + w, a - u + w]
        solid = solid.cut(Part.Face(Part.makePolygon(square + square[:1])).extrude(n * wide))
    return solid


def _soft(shape):
    return Kit.soften(shape, list(shape.Edges), SOFT)


def _soft_can(radius, high):
    shape = Part.makeCylinder(radius, high)
    rims = [e for e in shape.Edges if e.BoundBox.ZLength < 1e-3]        # 上下の縁だけ（横の継ぎ目は除く）
    return Kit.soften(shape, rims, SOFT)


def _ball(size, squash):
    spots = [(r * size, z * size) for r, z in ball_profile(squash, n=24)]
    if squash == 0:                                     # 球は、本物の球の面で作る
        flat = 0.2
        r = size / (1 + math.sqrt(1 - flat * flat))
        z = size - r
        shape = Part.makeSphere(r, vec(0, 0, z))
        return Kit.carve(shape, [Part.makeBox(4 * r, 4 * r, 2 * r, vec(-2 * r, -2 * r, -2 * r))])
    side = Part.BSplineCurve()
    side.interpolate([vec(r, 0, z) for r, z in spots[:-1]] + [vec(0, 0, size)])
    edges = [Part.makeLine(vec(0, 0, 0), vec(spots[0][0], 0, 0)), side.toShape(), Part.makeLine(vec(0, 0, size), vec(0, 0, 0))]
    return Part.Face(Part.Wire(edges)).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)


def _crossed(size, round_cone):
    """円すい（四角すい）に、横から四角い棒を通した形"""
    if round_cone:
        body = Part.makeCone(0.36 * size, 0, size)
    else:
        body = _solid(pyramid(4, 0.46, 1.0, math.pi / 4), size)
    wide = 0.24 * size
    bar = Part.makeBox(0.86 * size, wide, wide, vec(-0.43 * size, -wide / 2, 0.36 * size - wide / 2))
    return body.fuse(bar)


# ---------------------------------------------------------------- 形を作る手順（ろくろ・重ねて張る・底を平らにする）
def spline(points, closed=False):
    line = Part.BSplineCurve()
    if closed:
        line.interpolate(Points=points, PeriodicFlag=True)
    else:
        line.interpolate(Points=points)
    return line.toShape()


def lathe(s, *path):
    """ろくろ。path は点 (半径, 高さ) か、なめらかにつなぐ点の一覧。始めと終わりは軸の上"""
    edges, now, first = [], None, None
    for item in path:
        spots = item if isinstance(item, list) else [item]
        spots = [vec(r * s, 0, z * s) for r, z in spots]
        if now is not None and (spots[0] - now).Length > 1e-7:
            edges.append(Part.makeLine(now, spots[0]))
        if len(spots) > 1:
            edges.append(spline(spots))
        first = spots[0] if now is None else first
        now = spots[-1]
    edges.append(Part.makeLine(now, first))
    shape = Part.Face(Part.Wire(edges)).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)
    if shape.Volume < 0:
        shape.reverse()
    return shape


def skin(rows):
    """輪になった点の列を順に重ねて、なめらかに張った立体"""
    return Part.makeLoft([Part.Wire([spline([vec(*p) for p in row], True)]) for row in rows], True, False)


def footed(shape, share=0.02):
    """底を少しだけ切って平らにし、z=0 に置く"""
    spots = shape.tessellate(shape.BoundBox.DiagonalLength / 400)[0]      # 曲面の BoundBox は、少し大きめに出ることがある
    xs, ys, zs = [p.x for p in spots], [p.y for p in spots], [p.z for p in spots]
    low, x, y = min(zs), (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    cut = (max(zs) - low) * share
    if cut > 0:
        wide = 4 * shape.BoundBox.DiagonalLength
        floor = Part.makeBox(wide, wide, wide, vec(x - wide / 2, y - wide / 2, low + cut - wide))
        try:
            shape = Kit.carve(shape, [floor], 0.8)
        except Exception:                               # 切れないときは、底が丸いまま床に置く
            cut = 0.0
    shape.translate(vec(-x, -y, -low - cut))
    return shape


def stem(s, x, z, long, thick, lean=12):
    made = Part.makeCone(thick * s, thick * 1.35 * s, long * s, vec(0, 0, 0), vec(math.sin(math.radians(lean)), 0, math.cos(math.radians(lean))))
    made.translate(vec(x * s, 0, z * s))
    return made


def lobed(s, profile, count, depth, points=48):
    """かぼちゃのように、縦のふくらみが count 本ある形。profile は (半径, 高さ, ふくらみの強さ)"""
    rows = []
    for r, z, power in profile:
        row = []
        for i in range(points):
            a = 2 * math.pi * i / points
            k = r * (1 - depth * power * (1 - abs(math.cos(count * a / 2)) ** 0.8)) * s
            row.append((k * math.cos(a), k * math.sin(a), z * s))
        rows.append(row)
    return skin(rows)


# ---------------------------------------------------------------- 果物・野菜
def apple(s):
    body = lathe(s, [(0, 0.07), (0.13, 0.012), (0.34, 0.12), (0.47, 0.46), (0.39, 0.76), (0.18, 0.86), (0.05, 0.79), (0, 0.74)])
    return footed(body.fuse(stem(s, 0, 0.70, 0.28, 0.018)), 0.02)


def pear(s):
    body = lathe(s, (0, 0.0), [(0.10, 0.0), (0.27, 0.12), (0.32, 0.32), (0.24, 0.55), (0.14, 0.74), (0.11, 0.84), (0, 0.89)])
    return footed(body.fuse(stem(s, 0, 0.85, 0.15, 0.014)), 0.0)


def lemon(s):
    body = lathe(s, (0, 0.0), [(0.05, 0.0), (0.09, 0.07), (0.27, 0.23), (0.33, 0.48), (0.27, 0.74), (0.10, 0.90), (0.06, 0.97), (0, 1.0)])
    body.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)
    return footed(body, 0.04)


def banana(s):
    rows = []
    for k, r in ((-1.0, 0.030), (-0.93, 0.034), (-0.84, 0.045), (-0.66, 0.098), (-0.33, 0.125), (0.0, 0.130), (0.33, 0.122), (0.66, 0.098), (0.88, 0.055), (1.0, 0.026)):
        a = k * math.radians(68)
        row = []
        for i in range(30):                         # 角が5つある、丸みのある断面
            b = 2 * math.pi * i / 30
            q = r * (1 + 0.045 * math.cos(5 * b))
            far = 0.54 + q * math.cos(b)
            row.append((far * math.sin(a) * s, far * math.cos(a) * s, q * math.sin(b) * s))
        rows.append(row)
    return footed(skin(rows), 0.05)


def pumpkin(s):
    body = lobed(s, ((0.05, 0.05, 0), (0.16, 0.012, 0.5), (0.33, 0.05, 0.9), (0.46, 0.20, 1), (0.49, 0.35, 1), (0.43, 0.52, 1), (0.29, 0.635, 1),
                     (0.15, 0.635, 0.7), (0.05, 0.58, 0)), 10, 0.16, 80)
    return footed(body.fuse(stem(s, 0, 0.55, 0.22, 0.035, 16)), 0.03)


def pepper(s):
    body = lobed(s, ((0.03, 0.05, 0), (0.12, 0.012, 0.9), (0.23, 0.06, 1), (0.29, 0.24, 1), (0.35, 0.50, 0.9), (0.38, 0.68, 0.9), (0.30, 0.82, 1),
                     (0.16, 0.835, 0.8), (0.04, 0.76, 0)), 4, 0.22)
    return footed(body.fuse(stem(s, 0, 0.72, 0.28, 0.035, 10)), 0.03)


# ---------------------------------------------------------------- 器
def vase(s):
    return lathe(s, (0, 0), (0.17, 0), [(0.17, 0), (0.29, 0.20), (0.33, 0.42), (0.22, 0.70), (0.125, 0.86), (0.19, 1.0)], (0.16, 1.0),
                 [(0.16, 1.0), (0.093, 0.86), (0.187, 0.70), (0.297, 0.42), (0.257, 0.20), (0.15, 0.04)], (0, 0.04))


def jar(s):
    """つぼ。両側に取っ手"""
    outer = lathe(s, (0, 0), (0.15, 0), [(0.15, 0), (0.33, 0.22), (0.40, 0.48), (0.30, 0.70), (0.17, 0.80)], (0.17, 0.90), (0.24, 0.94), (0.24, 0.99), (0, 0.99))
    ears = [Part.makeTorus(0.115 * s, 0.028 * s, vec(x * 0.285 * s, 0, 0.765 * s), vec(0, 1, 0)) for x in (1, -1)]
    inner = lathe(s, (0, 0.05), (0.12, 0.05), [(0.12, 0.05), (0.292, 0.23), (0.362, 0.48), (0.266, 0.68), (0.135, 0.79)], (0.135, 1.05), (0, 1.05))
    return Kit.carve(outer.fuse(ears[0]).fuse(ears[1]), [inner])


def bottle(s):
    return lathe(s, (0, 0), (0.145, 0), (0.155, 0.012), (0.155, 0.55), [(0.155, 0.55), (0.135, 0.65), (0.075, 0.74), (0.055, 0.82)], (0.052, 0.93),
                 (0.066, 0.935), (0.066, 0.975), (0.055, 0.98), (0.055, 1.0), (0, 1.0))


def goblet(s):
    return lathe(s, (0, 0), (0.23, 0), (0.23, 0.018), [(0.23, 0.018), (0.10, 0.045), (0.035, 0.12), (0.028, 0.30), (0.05, 0.44)],
                 [(0.05, 0.44), (0.20, 0.55), (0.255, 0.72), (0.20, 1.0)], (0.17, 1.0), [(0.17, 1.0), (0.223, 0.72), (0.165, 0.57), (0, 0.495)])


def mug(s):
    outer = Part.makeCylinder(0.36 * s, 0.9 * s)
    rims = [e for e in outer.Edges if e.BoundBox.ZLength < 1e-3 and e.BoundBox.ZMin < 1e-3]
    outer = Kit.soften(outer, rims, 0.05 * s)
    handle = Part.makeTorus(0.22 * s, 0.045 * s, vec(0.38 * s, 0, 0.46 * s), vec(0, 1, 0))
    return footed(Kit.carve(outer.fuse(handle), [Part.makeCylinder(0.315 * s, s, vec(0, 0, 0.05 * s))]), 0.0)


def bowl(s):
    return lathe(s, (0, 0.02), (0.15, 0.02), (0.16, 0), (0.20, 0), (0.20, 0.05), [(0.20, 0.05), (0.36, 0.14), (0.46, 0.28), (0.50, 0.45)], (0.465, 0.45),
                 [(0.465, 0.45), (0.427, 0.295), (0.335, 0.17), (0.19, 0.095), (0, 0.08)])


# ---------------------------------------------------------------- 建物
def column(s):
    """縦みぞのある柱"""
    r = 0.135
    shaft = lathe(s, (0, 0.04), (0.20, 0.04), [(0.20, 0.04), (0.215, 0.065), (0.20, 0.09)], (0.165, 0.10), [(0.165, 0.10), (0.18, 0.12), (0.165, 0.14)],
                  (r, 0.15), (r, 0.86), (0.155, 0.865), (0.155, 0.885), [(0.155, 0.885), (0.18, 0.91), (0.21, 0.945)], (0, 0.945))
    grooves = [Part.makeCylinder(0.0175 * s, 0.66 * s, vec((r + 0.004) * s * math.cos(2 * math.pi * i / 16), (r + 0.004) * s * math.sin(2 * math.pi * i / 16), 0.175 * s))
               for i in range(16)]
    shaft = Kit.carve(shaft, grooves)
    plates = [Part.makeBox(w * s, w * s, h * s, vec(-w / 2 * s, -w / 2 * s, z * s)) for w, h, z in ((0.46, 0.05, 0), (0.46, 0.065, 0.935))]
    return shaft.fuse(plates[0]).fuse(plates[1])


def arch(s):
    k, y = s, -0.15 * s
    path = [("line", (-0.40 * k, y, 0)), ("line", (-0.20 * k, y, 0)), ("line", (-0.20 * k, y, 0.52 * k)), ("arc", (0, y, 0.72 * k), (0.20 * k, y, 0.52 * k)),
            ("line", (0.20 * k, y, 0)), ("line", (0.40 * k, y, 0)), ("line", (0.40 * k, y, 0.90 * k)), ("line", (-0.40 * k, y, 0.90 * k))]
    body = Kit.make_face(path).extrude(vec(0, 0.30 * s, 0))
    top = Part.makeBox(0.92 * s, 0.42 * s, 0.12 * s, vec(-0.46 * s, -0.21 * s, 0.88 * s))
    return body.fuse(top)


def stairs(s):
    n, run, rise = 5, 0.18, 0.14
    path = [(0, 0)] + [p for i in range(n) for p in ((i * run, (i + 1) * rise), ((i + 1) * run, (i + 1) * rise))] + [(n * run, 0)]
    points = [vec((x - n * run / 2) * s, -0.3 * s, z * s) for x, z in path]
    shape = Part.Face(Part.makePolygon(points + points[:1])).extrude(vec(0, 0.6 * s, 0))
    shape.rotate(vec(0, 0, 0), vec(0, 0, 1), 90)        # 段が手前を向くように
    return shape


def twisted(s):
    """ねじれた四角の柱"""
    rows = []
    for i in range(10):
        k = i / 9
        spots = [vec(x * s, y * s, k * s) for x, y, _ in ring(4, 0.27 - 0.05 * k, 0, math.radians(45 + 150 * k))]
        rows.append(Part.makePolygon(spots + spots[:1]))
    return Part.makeLoft([Part.Wire(w) for w in rows], True, False)


# ---------------------------------------------------------------- 布・紙
def cloth(s):
    """上でつまんで、たれ下がった布。後ろは平ら"""
    rows = []
    for i in range(7):
        k = i / 6                                   # 0 が下、1 が上
        wide, deep = 0.84 - 0.50 * k ** 0.8, 0.10 * (1 - 0.62 * k)
        front = []
        for j in range(45):
            x = j / 44
            wave = math.cos(2 * math.pi * 4.5 * x + 0.5 * math.sin(3 * x + 2.2 * k)) + 0.35 * math.cos(2 * math.pi * 2.2 * x + 1.0)
            front.append(vec((x - 0.5) * wide * s, -(0.17 - 0.05 * k + deep * wave) * s, k * s))
        a, b = vec(front[0].x, 0, k * s), vec(front[-1].x, 0, k * s)
        rows.append(Part.Wire([spline(front), Part.makeLine(front[-1], b), Part.makeLine(b, a), Part.makeLine(a, front[0])]))
    return Part.makeLoft(rows, True, False)


def book(s):
    """開いた本"""
    def at(x, z):
        return vec(x * s, -0.33 * s, z * s)
    right = [at(0, 0.055), at(0.035, 0.115), at(0.12, 0.145), at(0.29, 0.125), at(0.47, 0.07)]
    left = [vec(-p.x, p.y, p.z) for p in reversed(right)]
    edges = [Part.makeLine(at(-0.47, 0.01), at(0.47, 0.01)), Part.makeLine(at(0.47, 0.01), right[-1]), spline(right[::-1]), spline(left[::-1]), Part.makeLine(left[0], at(-0.47, 0.01))]
    pages = Part.Face(Part.Wire(edges)).extrude(vec(0, 0.66 * s, 0))
    return pages.fuse(Part.makeBox(s, 0.70 * s, 0.025 * s, vec(-0.5 * s, -0.35 * s, 0)))


def scroll(s):
    """巻いた紙。断面はうずまき"""
    thick, turns = 0.032, 2.6
    def side(shift):
        out = []
        for i in range(61):
            a = 2 * math.pi * turns * i / 60
            r = 0.09 + 0.085 * a / (2 * math.pi) + shift
            out.append(vec(r * math.cos(a) * s, r * math.sin(a) * s, 0))
        return out
    inner, outer = side(0), side(thick)
    edges = [spline(inner), Part.makeLine(inner[-1], outer[-1]), spline(outer[::-1]), Part.makeLine(outer[0], inner[0])]
    return footed(Part.Face(Part.Wire(edges)).extrude(vec(0, 0, s)), 0.0)


# ---------------------------------------------------------------- くり抜き・組み合わせ
def drilled(s):
    """三方向に丸い穴の通った立方体"""
    h = s / 2
    box = _soft(Part.makeBox(s, s, s, vec(-h, -h, 0)))
    return Kit.carve(box, [Part.makeCylinder(0.33 * s, 2 * s, vec(-s, 0, h), vec(1, 0, 0)), Part.makeCylinder(0.29 * s, 2 * s, vec(0, -s, h), vec(0, 1, 0)),
                           Part.makeCylinder(0.25 * s, 2 * s, vec(0, 0, -h), vec(0, 0, 1))])


def notched(s):
    """角を欠いた立方体"""
    h = s / 2
    return _soft(Kit.carve(Part.makeBox(s, s, s, vec(-h, -h, 0)), [Part.makeBox(s, s, s, vec(0, -s, h))]))


def stacked(s):
    """ずらして積んだ3つの箱"""
    made = None
    for wide, deep, high, z, turn, x in ((0.80, 0.56, 0.36, 0, 0, 0), (0.52, 0.44, 0.34, 0.355, 28, 0.06), (0.32, 0.30, 0.30, 0.69, -17, -0.02)):
        box = Part.makeBox(wide * s, deep * s, high * s, vec(-wide / 2 * s, -deep / 2 * s, z * s))
        box.rotate(vec(0, 0, 0), vec(0, 0, 1), turn)
        box.translate(vec(x * s, 0, 0))
        made = box if made is None else made.fuse(box)
    return made


def pipes(s):
    """太さの違う3本の円柱が交わった形"""
    h = s / 2
    return Part.makeCylinder(0.23 * s, s).fuse(Part.makeCylinder(0.19 * s, s, vec(-h, 0, h), vec(1, 0, 0))).fuse(Part.makeCylinder(0.15 * s, s, vec(0, -h, h), vec(0, 1, 0)))


def knot(s):
    """ひと結びの輪。輪のままでは形が閉じないことがあるので、3つに分けて張り、1つにまとめる"""
    def spot(a):
        return vec((math.sin(a) + 2 * math.sin(2 * a)) * 0.142 * s, (math.cos(a) - 2 * math.cos(2 * a)) * 0.142 * s, -math.sin(3 * a) * 0.115 * s)

    def row(n):
        a = 2 * math.pi * n / 48
        ahead = spot(a + 1e-3) - spot(a - 1e-3)
        ahead.normalize()
        side = vec(0, 0, 1).cross(ahead)
        side.normalize()
        up = ahead.cross(side)
        out = []
        for i in range(16):
            b = 2 * math.pi * i / 16
            p = spot(a) + side * (0.068 * s * math.cos(b)) + up * (0.068 * s * math.sin(b))
            out.append((p.x, p.y, p.z))
        return out

    parts = [skin([row(16 * k + i) for i in range(17)]) for k in range(3)]
    return footed(parts[0].multiFuse(parts[1:]), 0.05)


# ---------------------------------------------------------------- 多面体
def football():
    size = math.sqrt(3)
    six = [(d[1] / size, d[0] / size, d[2] / size) for d in _icosa()]      # 向きを五角形に合わせる
    five = [tuple(c / math.sqrt(1 + GOLD * GOLD) for c in d) for d in _dodeca()]
    return seated(hull([five[0]] + six + five[1:], [2.32744] + [2.26728] * 20 + [2.32744] * 11))


def cubocta():
    square = [d for s in (1, -1) for d in ((0, 0, s), (0, s, 0), (s, 0, 0))]
    corner = [(a, b, c) for a in (1, -1) for b in (1, -1) for c in (1, -1)]
    return seated(hull(corner[:1] + square + corner[1:], [2 / math.sqrt(3)] + [1.0] * 6 + [2 / math.sqrt(3)] * 7))


def gem():
    """宝石（広い面を下に置いた形）"""
    way, far = [(0, 0, 1)], [0.36]
    for i in range(8):
        a = math.pi * i / 4
        b = a + math.pi / 8
        for turn, up, d in ((a, 35, 0.70), (b, 50, 0.655), (a, 0, 1.0), (b, 0, 1.0), (a, -41, 0.72), (b, -44, 0.735)):
            e = math.radians(up)
            way.append((math.cos(turn) * math.cos(e), math.sin(turn) * math.cos(e), math.sin(e)))
            far.append(d)
    return seated(hull(way, far))


def cut_egg():
    """面で切った卵形。頭の形をつかむ練習に"""
    spots = ball_profile(0.28, 0.24, 40)
    way = [(0.0, 0.0, -1.0), (0.0, 0.0, 1.0)]
    for up, count, shift in ((-48, 6, 0), (-14, 8, 0.5), (20, 8, 0), (52, 6, 0.5)):
        for i in range(count):
            a, e = 2 * math.pi * (i + shift) / count, math.radians(up)
            way.append((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))
    far = [max(r * math.hypot(x, y) + (z - 0.45) * w for r, z in spots) for x, y, w in way]
    far[1] *= 0.97
    return seated(hull(way, far))


def star(s):
    """2つの三角すいが組み合った星"""
    made = None
    for sign in (1, -1):
        way = [(sign * a, sign * b, sign * c) for a, b, c in ((1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1))]
        faces = [[tuple((p + 1) / 2 if m == 2 else p / 2 for m, p in enumerate(q)) for q in f] for f in hull(way, [1 / math.sqrt(3)] * 4)]
        body = _solid(faces, 0.8 * s)
        made = body if made is None else made.fuse(body)
    return footed(made, 0.04)


# ---------------------------------------------------------------- 一覧: (分類, 日本語, 英語, 作り方, サポートが要るか)
GROUPS = (("果物・野菜", "Fruits & vegetables"), ("器", "Vessels"), ("建物", "Architecture"), ("布・紙", "Cloth & paper"),
          ("くり抜き・組み合わせ", "Cut & combined"), ("多面体", "Polyhedra"), ("基本の形", "Basic shapes"))
SOLIDS = (
    (0, "りんご", "Apple", apple, True), (0, "洋なし", "Pear", pear, False), (0, "レモン", "Lemon", lemon, True),
    (0, "バナナ", "Banana", banana, True), (0, "かぼちゃ", "Pumpkin", pumpkin, True), (0, "ピーマン", "Bell pepper", pepper, True),
    (1, "花びん", "Vase", vase, False), (1, "取っ手つきのつぼ", "Jar with handles", jar, True), (1, "びん", "Bottle", bottle, False),
    (1, "ワイングラス", "Goblet", goblet, True), (1, "マグカップ", "Mug", mug, True), (1, "鉢", "Bowl", bowl, True),
    (2, "みぞのある柱", "Fluted column", column, True), (2, "アーチ", "Arch", arch, True), (2, "階段", "Stairs", stairs, False),
    (2, "ねじれた柱", "Twisted column", twisted, False),
    (3, "たれた布", "Hanging cloth", cloth, False), (3, "開いた本", "Open book", book, False), (3, "巻いた紙", "Rolled paper", scroll, False),
    (4, "穴の通った立方体", "Drilled cube", drilled, True), (4, "角を欠いた立方体", "Notched cube", notched, False), (4, "積んだ箱", "Stacked boxes", stacked, False),
    (4, "交わる円柱", "Crossing cylinders", pipes, True), (4, "結んだ輪", "Knot", knot, True),
    (4, "円すいと角柱", "Cone with a bar", lambda s: _crossed(s, True), True), (4, "四角すいと角柱", "Pyramid with a bar", lambda s: _crossed(s, False), True),
    (5, "サッカーボール形", "Football shape", lambda s: _solid(football(), s), True), (5, "星形", "Star", star, True),
    (5, "宝石", "Gem", lambda s: _solid(gem(), 0.62 * s), False), (5, "面で切った卵", "Faceted egg", lambda s: _solid(cut_egg(), s), True),
    (5, "立方八面体", "Cuboctahedron", lambda s: _solid(cubocta(), 0.85 * s), True), (5, "正十二面体", "Dodecahedron", lambda s: _solid(_twelve(), 0.85 * s), True),
    (5, "正二十面体", "Icosahedron", lambda s: _solid(_twenty(), 0.85 * s), True),
    (6, "立方体", "Cube", lambda s: _soft(Part.makeBox(s, s, s, vec(-s / 2, -s / 2, 0))), False), (6, "球", "Sphere", lambda s: _ball(s, 0), True),
    (6, "卵形", "Egg", lambda s: _ball(s, 0.28), True), (6, "円柱", "Cylinder", lambda s: _soft_can(0.32 * s, s), False),
    (6, "円すい", "Cone", lambda s: Part.makeCone(0.36 * s, 0, s), False), (6, "四角すい", "Square pyramid", lambda s: _soft(_solid(pyramid(4, 0.5, 1.0, math.pi / 4), s)), False),
    (6, "三角柱", "Triangular prism", lambda s: _soft(_solid(prism(3, 0.42, 1, math.pi / 2), s)), False),
    (6, "六角柱", "Hexagonal prism", lambda s: _soft(_solid(prism(6, 0.36, 1), s)), False),
)

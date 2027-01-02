# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Food/MakeFruit.py
"""フルーツの模型。ぶどう・桃・バナナ・いちご・りんご・みかん・さくらんぼ・すいか・パイナップル・メロン"""
import math

import FreeCADGui
import Part

import Core.FoodKit as Food
import Core.MakeKit as Kit
from Core.FoodKit import GREEN, LEAF, STEM
from Core.MakeKit import t, vec


def scaled(points, k):
    return [(x * k, z * k) for x, z in points]


def berries():
    """ぶどうの粒の中心（大きさ 1 の房）: 段ごとに輪にならべ、下へ行くほど細くする"""
    r, out = 0.088, []
    for n, rho, z in ((7, 0.225, 0.80), (3, 0.100, 0.83), (8, 0.262, 0.655), (3, 0.102, 0.67), (7, 0.226, 0.505), (1, 0.0, 0.54), (6, 0.186, 0.355), (4, 0.126, 0.205), (1, 0.0, 0.088)):
        for i in range(n):
            a = 2 * math.pi * i / n + z * 9
            out.append((rho * math.cos(a), rho * math.sin(a), z))
    return out, r


def grape(s):
    spots, r = berries()
    balls = [Part.makeSphere(r * s, vec(x * s, y * s, z * s)) for x, y, z in spots]
    stem = Food.stem([(0, 0, 0.86 * s), (0, 0, 0.95 * s), (0.05 * s, 0, 1.0 * s)], 0.030 * s)
    stem = Kit.join(stem, [Food.stem([(-0.11 * s, 0, 1.0 * s), (0.15 * s, 0, 1.0 * s)], 0.034 * s)])
    many = Part.makeCompound(balls)
    return [("Fruit_Body", t("ぶどうの粒", "Grapes"), many, (0.42, 0.16, 0.48)), ("Fruit_Stem", t("枝", "Stem"), stem.cut(many), STEM)]


def peach(s):
    def _wave(a, u):                                 # 片側に、たての筋
        d = (a + math.pi) % (2 * math.pi) - math.pi
        return 1 - 0.13 * math.exp(-(d / 0.20) ** 2) + 0.03 * math.cos(a - math.pi)
    rows = [(0.02, 0.06), (0.035, 0.18), (0.10, 0.32), (0.24, 0.44), (0.42, 0.475), (0.60, 0.42), (0.75, 0.29), (0.85, 0.14), (0.92, 0.02)]
    body = Food.lobed([(z * s, r * s) for z, r in rows], _wave, n=48)
    body.rotate(vec(0, 0, 0.45 * s), vec(0, 1, 0), 8)
    leaves = Kit.join(Food.leaf(0.48 * s, 0.17 * s, 0.018 * s, 14, 150, (-0.12 * s, 0.05 * s, 0.02 * s)), [Food.leaf(0.42 * s, 0.15 * s, 0.018 * s, 14, 215, (-0.12 * s, -0.05 * s, 0.02 * s))])
    return [("Fruit_Body", t("桃", "Peach"), body, (0.98, 0.68, 0.66)), ("Fruit_Leaf", t("葉", "Leaves"), leaves.cut(body), GREEN)]


def banana_path(s, n=13):
    out = []
    for i in range(n):
        u = i / (n - 1)
        a = math.radians(-50 + 100 * u)
        w = 0.030 if u < 0.02 else 0.036 if u < 0.10 else 0.095 * max(1 - abs((u - 0.53) / 0.47) ** 3.2, 0.0) ** 0.55 + 0.016
        out.append((0.62 * s * math.sin(a), 0.62 * s * (1 - math.cos(a)), w * s))
    return out


def banana(s):
    rows = []
    path = banana_path(s)
    x0, z0, _r = path[0]
    bodies, tips = [], []
    for i, turn in enumerate((-17, 0, 17)):          # 3本を、根元でまとめる
        one = Food.along(path, 5, 0.25)              # 角のある、五角形の断面
        x, z, r = path[-1]
        tip = Part.makeSphere(r * 1.05, vec(x, 0, z))
        for q in (one, tip):
            q.rotate(vec(x0, 0, z0), vec(0, 0, 1), turn)
        bodies.append(one)
        tips.append(tip)
    joint = Food.stem([(x0 + 0.012 * s, 0, z0 - 0.012 * s), (x0 - 0.03 * s, 0, z0 + 0.055 * s)], 0.085 * s)
    body = Kit.join(bodies[0], bodies[1:] + [joint])
    rows.append(("Fruit_Body", t("バナナ", "Bananas"), body, (0.98, 0.84, 0.22)))
    rows.append(("Fruit_Tip", t("バナナの先", "Banana tips"), Part.makeCompound([q.cut(body) for q in tips]), (0.30, 0.22, 0.12)))
    return rows


BERRY = [(0, 0), (0.09, 0.02), (0.20, 0.14), (0.30, 0.32), (0.37, 0.52), (0.37, 0.68), (0.29, 0.79), (0.14, 0.82), (0, 0.80)]


def berry_r(z):
    for (r0, z0), (r1, z1) in zip(BERRY, BERRY[1:]):
        if z0 <= z <= z1:
            return r0 + (r1 - r0) * (z - z0) / (z1 - z0), math.atan2(r1 - r0, z1 - z0)
    return 0.0, 0.0


def strawberry(s):
    body = Food.spun(scaled(BERRY, s))
    pits, seeds = [], []
    for j, (z, n) in enumerate(((0.10, 4), (0.20, 7), (0.31, 9), (0.42, 11), (0.53, 12), (0.64, 12))):                        # 種
        r, lean = berry_r(z)
        for i in range(n):
            a = 2 * math.pi * (i + 0.5 * (j % 2)) / n
            x, y = r * 1.012 * s * math.cos(a), r * 1.012 * s * math.sin(a)
            pits.append(Part.makeSphere(0.020 * s, vec(x, y, z * s)))
            k = (r - 0.006) * s
            seeds.append(Part.makeSphere(0.0125 * s, vec(k * math.cos(a), k * math.sin(a), z * s)))
    body = Kit.carve(body, pits)
    green = Food.crown(9, 0.27 * s, 0.10 * s, 0.016 * s, 4, 0.805 * s, 0.02 * s) + Food.crown(5, 0.15 * s, 0.08 * s, 0.016 * s, 48, 0.81 * s, 0.02 * s, 20)
    stem = Food.stem([(0, 0, 0.79 * s), (0, 0, 0.90 * s), (0.05 * s, 0, 1.0 * s)], 0.035 * s)
    return [("Fruit_Body", t("いちご", "Strawberry"), body, (0.88, 0.12, 0.14)), ("Fruit_Seed", t("種", "Seeds"), Part.makeCompound([q.cut(body) for q in seeds]), (0.96, 0.84, 0.45)), ("Fruit_Cap", t("へた", "Cap"), Kit.join(stem, green).cut(body), GREEN)]


APPLE = [(0, 0.10), (0.06, 0.07), (0.14, 0.02), (0.25, 0.03), (0.38, 0.14), (0.47, 0.34), (0.49, 0.53), (0.42, 0.72), (0.28, 0.82), (0.15, 0.81), (0.06, 0.73), (0, 0.69)]


def apple(s):
    body = Food.spun(scaled(APPLE, s))
    stem = Food.stem([(0, 0, 0.685 * s), (0, 0, 0.82 * s), (0.05 * s, 0, 0.98 * s)], 0.030 * s)
    leaf = Food.leaf(0.30 * s, 0.14 * s, 0.018 * s, 18, 25, (0.01 * s, 0, 0.855 * s))
    return [("Fruit_Body", t("りんご", "Apple"), body, (0.80, 0.10, 0.12)), ("Fruit_Stem", t("枝", "Stem"), stem.cut(body), STEM), ("Fruit_Leaf", t("葉", "Leaf"), leaf.cut(stem).cut(body), GREEN)]


ORANGE = [(0, 0.03), (0.12, 0.01), (0.30, 0.06), (0.44, 0.19), (0.495, 0.36), (0.45, 0.54), (0.32, 0.66), (0.16, 0.715), (0.05, 0.70), (0, 0.69)]


def orange(s):
    body = Food.spun(scaled(ORANGE, s))
    cap = Kit.join(Part.makeCylinder(0.030 * s, 0.05 * s, vec(0, 0, 0.685 * s)), Food.crown(5, 0.085 * s, 0.06 * s, 0.014 * s, 0, 0.705 * s))
    leaf = Food.leaf(0.36 * s, 0.17 * s, 0.018 * s, 16, 200, (-0.02 * s, 0, 0.715 * s))
    return [("Fruit_Body", t("みかん", "Mandarin orange"), body, (0.98, 0.58, 0.10)), ("Fruit_Cap", t("へたと葉", "Cap and leaf"), Kit.join(cap, [leaf]).cut(body), GREEN)]


CHERRY = [(0, 0.03), (0.07, 0.01), (0.15, 0.05), (0.21, 0.17), (0.20, 0.29), (0.12, 0.37), (0.05, 0.36), (0, 0.325)]


def cherry(s):
    top = (0.02 * s, 0, 0.97 * s)
    balls, stems = [], []
    for x, y in ((-0.25, 0.02), (0.24, -0.03)):
        q = Food.spun(scaled(CHERRY, s)).translated(vec(x * s, y * s, 0))
        balls.append(q)
        stems.append(Food.stem([(x * s, y * s, 0.315 * s), (x * s * 0.92, y * s, 0.48 * s), (x * s * 0.62, y * s * 0.6, 0.74 * s), top], 0.022 * s))
    knob = Part.makeSphere(0.024 * s, vec(*top))
    many = Part.makeCompound(balls)
    stem = Kit.join(stems[0], [stems[1], knob])
    leaf = Food.leaf(0.40 * s, 0.17 * s, 0.014 * s, 8, 12, (0.02 * s, 0, 0.965 * s))
    return [("Fruit_Body", t("さくらんぼ", "Cherries"), many, (0.82, 0.08, 0.14)), ("Fruit_Stem", t("枝", "Stems"), stem.cut(many), (0.48, 0.60, 0.26)), ("Fruit_Leaf", t("葉", "Leaf"), leaf.cut(stem), GREEN)]


def lune(r, a0, a1, inner=0.0, squash=1.0):
    """玉の、角度 a0 から a1（度）までのくし形"""
    half = [vec(r * math.cos(q), 0, r * squash * math.sin(q)) for q in (-math.pi / 2, 0, math.pi / 2)]
    edges = [Part.Arc(*half).toShape()]
    if inner > 0:
        small = [vec(inner * math.cos(q), 0, inner * squash * math.sin(q)) for q in (math.pi / 2, 0, -math.pi / 2)]
        edges += [Part.makeLine(half[2], small[0]), Part.Arc(*small).toShape(), Part.makeLine(small[2], half[0])]
    else:
        edges.append(Part.makeLine(half[2], half[0]))
    made = Part.Face(Part.Wire(edges)).revolve(vec(0, 0, 0), vec(0, 0, 1), a1 - a0)
    if made.Volume < 0:
        made.reverse()
    made.rotate(vec(0, 0, 0), vec(0, 0, 1), a0)
    return made


def watermelon(s):
    r, n = s * 0.5, 10
    light, dark = [], []
    for i in range(n):
        a = 360.0 * i / n
        light.append(lune(r, a, a + 23).translated(vec(0, 0, r)))
        dark.append(lune(r, a + 23, a + 36).translated(vec(0, 0, r)))
    stem = Food.stem([(0, 0, 0.985 * s), (0, 0, 1.03 * s), (0.05 * s, 0, 1.08 * s), (0.09 * s, 0.02 * s, 1.07 * s)], 0.032 * s)
    return [("Fruit_Light", t("すいか（明るい緑）", "Watermelon (light green)"), Part.makeCompound(light), (0.40, 0.62, 0.28)), ("Fruit_Dark", t("すいか（濃いしま）", "Watermelon (dark stripes)"), Part.makeCompound(dark), (0.08, 0.26, 0.12)), ("Fruit_Stem", t("つる", "Stem"), stem.cut(Part.makeSphere(r, vec(0, 0, r))), (0.55, 0.52, 0.30))]


def slice_(s):
    """すいかのひと切れ。皮を下にして置く"""
    r, rows = s * 0.5, []
    red = lune(r * 0.88, -32, 32)
    pits, seeds = [], []
    for k, (q, n) in enumerate(((0.24, 5), (0.39, 7))):
        for side in (-1, 1):
            for i in range(n):
                b = math.radians(-58 + 116 * i / (n - 1))
                x, z = q * s * 0.88 * math.cos(b), q * s * 0.88 * math.sin(b)
                a = math.radians(32 * side)
                at = vec(x * math.cos(a), x * math.sin(a), z)
                pits.append(Part.makeSphere(0.017 * s, at))
                seeds.append(Part.makeSphere(0.0168 * s, at))
    red = Kit.carve(red, pits)
    rows = [("Fruit_Body", t("赤い実", "Red flesh"), red, (0.90, 0.20, 0.20)), ("Fruit_Seed", t("種", "Seeds"), Part.makeCompound(seeds), (0.12, 0.08, 0.06)), ("Fruit_White", t("皮の白い所", "White rind"), lune(r * 0.95, -32, 32, r * 0.88), (0.92, 0.95, 0.82)), ("Fruit_Rind", t("緑の皮", "Green rind"), lune(r, -32, 32, r * 0.95), (0.12, 0.38, 0.16))]
    for row in rows:
        row[2].rotate(vec(0, 0, 0), vec(0, 1, 0), 90)                                          # 皮のまん中（+x）を下へ
    return rows


def pine_r(u):
    return 0.185 * max(1 - abs(2 * u - 1) ** 3.0, 0.0) ** 0.5 + 0.012


def pineapple(s):
    H = 0.56
    body = Food.spun([(0, 0)] + [(pine_r(i / 12) * s, H * i / 12 * s) for i in range(1, 12)] + [(0, H * s)])
    scales, n, rows = [], 12, 11
    for j in range(rows):                            # ひし形のうろこを、半分ずつずらして並べる
        u = 0.10 + 0.80 * (j + 0.5) / rows
        r, d = pine_r(u) * s, 0.02
        lean = math.degrees(math.atan2((pine_r(u + d) - pine_r(u - d)) * s, 2 * d * H * s))
        w, h = 2 * math.pi * r / n * 0.94, H * 0.80 * s / rows * 1.84
        low = [vec(-0.006 * s, y, z) for y, z in ((0, -h / 2), (w / 2, 0), (0, h / 2), (-w / 2, 0))]
        high = [vec(0.020 * s, y * 0.34, z * 0.34) for y, z in ((0, -h / 2), (w / 2, 0), (0, h / 2), (-w / 2, 0))]
        one = Part.makeLoft([Part.makePolygon(q + q[:1]) for q in (low, high)], True, True)
        if one.Volume < 0:
            one.reverse()
        one.rotate(vec(0, 0, 0), vec(0, 1, 0), lean)
        for i in range(n):
            q = one.translated(vec(r * 0.995, 0, u * H * s))
            q.rotate(vec(0, 0, 0), vec(0, 0, 1), 360.0 * (i + 0.5 * (j % 2)) / n)
            scales.append(q)
    leaves = []
    for m, L, w, tilt, z in ((9, 0.25, 0.060, 38, 0.535), (8, 0.31, 0.055, 58, 0.545), (6, 0.36, 0.050, 74, 0.550), (3, 0.40, 0.045, 84, 0.555)):
        leaves += Food.crown(m, L * s, w * s, 0.014 * s, tilt, z * s, 0.03 * s, z * 2000)
    knob = Part.makeCone(0.07 * s, 0.03 * s, 0.10 * s, vec(0, 0, 0.53 * s))
    green = Part.makeCompound([q.cut(body) for q in [knob] + leaves])
    return [("Fruit_Body", t("パイナップルの実", "Pineapple"), body, (0.90, 0.62, 0.16)), ("Fruit_Scale", t("うろこ", "Scales"), Part.makeCompound([q.cut(body) for q in scales]), (0.80, 0.50, 0.14)), ("Fruit_Leaf", t("葉", "Leaves"), green, (0.28, 0.52, 0.26))]


def melon(s):
    r = s * 0.44
    ball = Part.makeSphere(r, vec(0, 0, r))
    lines = []
    tilts = [(0, 0)] + [(90, a) for a in range(0, 180, 20)] + [(36, a) for a in (10, 130, 250)] + [(62, a) for a in (40, 100, 160, 220, 280, 340)]                    # 網目: いろいろに傾けた輪
    for lean, turn in tilts:
        one = Part.makeTorus(r, 0.0075 * s, vec(0, 0, 0), vec(0, 0, 1))
        one.rotate(vec(0, 0, 0), vec(0, 1, 0), lean)
        one.rotate(vec(0, 0, 0), vec(0, 0, 1), turn)
        lines.append(one.translated(vec(0, 0, r)))
    for z in (0.5, -0.5, 0.82, -0.82):
        lines.append(Part.makeTorus(r * math.sqrt(1 - z * z), 0.0075 * s, vec(0, 0, r + r * z), vec(0, 0, 1)))
    stem = Kit.join(Food.stem([(0, 0, 0.868 * s), (0, 0, 0.965 * s)], 0.038 * s), [Food.stem([(-0.15 * s, 0, 0.99 * s), (0, 0, 0.965 * s), (0.15 * s, 0, 0.99 * s)], 0.034 * s)])                     # T の形のつる
    return [("Fruit_Body", t("メロン", "Melon"), ball, (0.66, 0.78, 0.50)), ("Fruit_Net", t("網目", "Net pattern"), Part.makeCompound([q.cut(ball) for q in lines]), (0.90, 0.90, 0.78)), ("Fruit_Stem", t("つる", "Stem"), stem.cut(ball), (0.46, 0.58, 0.30))]


# ---------------------------------------------------------------- 下絵
def blob(rx, rz, cz, s, n=48):
    return [(rx * s * math.cos(a), (cz + rz * math.sin(a)) * s) for a in (2 * math.pi * i / n for i in range(n))]


def leaf2(x, z, long_, wide, a, s):
    """下絵の葉"""
    c, q = math.cos(math.radians(a)), math.sin(math.radians(a))
    return [((x + u * long_ * c - w * wide * q) * s, (z + u * long_ * q + w * wide * c) * s) for u, w in ((0, 0), (0.3, 0.42), (0.6, 0.4), (1, 0), (0.6, -0.4), (0.3, -0.42))]


def p_grape(s):
    spots, r = berries()
    return [(Kit.box(-0.015 * s, 0.86 * s, 0.015 * s, s), STEM), (Kit.box(-0.11 * s, 0.985 * s, 0.15 * s, 1.015 * s), STEM)] + [(Kit.circle(x * s, z * s, r * s, 28), (0.46 + 0.06 * (i % 3), 0.18, 0.52)) for i, (x, y, z) in enumerate(sorted(spots, key=lambda q: -q[1]))]


def p_peach(s):
    ring = Food.mirror(scaled([(0, 0.03), (0.18, 0.03), (0.34, 0.11), (0.455, 0.27), (0.475, 0.45), (0.41, 0.62), (0.27, 0.77), (0.12, 0.86), (0, 0.93)], s))
    return [(leaf2(-0.1, 0.06, 0.55, 0.20, 168, s), GREEN), (leaf2(0.1, 0.06, 0.50, 0.18, 14, s), GREEN), (ring, (0.98, 0.72, 0.68)), (scaled([(0, 0.93), (0.05, 0.7), (0.06, 0.45), (0.02, 0.12), (0.03, 0.45), (0.02, 0.7)], s), (0.92, 0.52, 0.54))]


def p_banana(s):
    path = banana_path(s, 25)
    up, low = [], []
    for i, (x, z, r) in enumerate(path):
        a, b = path[max(i - 1, 0)], path[min(i + 1, 24)]
        q = math.hypot(b[0] - a[0], b[1] - a[1])
        nx, nz = -(b[1] - a[1]) / q, (b[0] - a[0]) / q
        up.append((x + nx * r, z + nz * r))
        low.append((x - nx * r, z - nz * r))
    mid = [((a[0] * 0.55 + b[0] * 0.45), (a[1] * 0.55 + b[1] * 0.45)) for a, b in zip(up, low)]
    return [(up + low[::-1], (0.98, 0.84, 0.22)), (mid + low[::-1], (0.92, 0.74, 0.14)), (Kit.circle(path[-1][0], path[-1][1], 0.022 * s, 16), (0.30, 0.22, 0.12)), (Kit.circle(path[0][0], path[0][1], 0.036 * s, 16), (0.62, 0.56, 0.20))]


def p_strawberry(s):
    dots = [(Kit.circle(x * s, z * s, 0.012 * s, 10), (0.98, 0.86, 0.45)) for z, xs in ((0.15, (0,)), (0.26, (-0.1, 0.1)), (0.38, (-0.2, 0, 0.2)), (0.50, (-0.27, -0.09, 0.09, 0.27)), (0.62, (-0.19, 0, 0.19))) for x in xs]
    tops = [(leaf2(0, 0.80, 0.28, 0.13, a, s), GREEN) for a in (-28, 5, 40, 90, 140, 175, 208)]
    return [(Food.mirror(scaled(BERRY, s)), (0.90, 0.15, 0.17))] + dots + tops


def p_apple(s):
    return [(Food.mirror(scaled(APPLE[2:-1], s)), (0.82, 0.13, 0.15)), (scaled([(-0.015, 0.74), (0.015, 0.74), (0.06, 0.97), (0.02, 0.98)], s), STEM), (leaf2(0.03, 0.86, 0.32, 0.15, 22, s), GREEN)]


def p_orange(s):
    return [(Food.mirror(scaled(ORANGE, s)), (0.98, 0.60, 0.14)), (leaf2(0, 0.71, 0.36, 0.17, 158, s), GREEN), (Kit.circle(0, 0.71 * s, 0.045 * s, 14), GREEN)]


def p_cherry(s):
    rows = [(leaf2(0.02, 0.96, 0.42, 0.18, 8, s), GREEN)]
    for x in (-0.25, 0.24):
        rows += [(scaled([(x - 0.01, 0.32), (x + 0.01, 0.32), (0.03, 0.98), (0.01, 0.98)], s), (0.48, 0.60, 0.26)), ([(p + x * s, z) for p, z in Food.mirror(scaled(CHERRY, s))], (0.84, 0.10, 0.16))]
    return rows


def p_watermelon(s):
    rows = [(blob(0.5, 0.5, 0.5, s), (0.44, 0.66, 0.32))]
    for k in (-0.86, -0.5, 0.0, 0.5, 0.86):
        edge = [(k * 0.5 * s * math.cos(a), (0.5 + 0.5 * math.sin(a)) * s, 0.055 * s * math.cos(a) * math.sqrt(1 - k * k * 0.8)) for a in (math.pi * (i / 20 - 0.5) for i in range(21))]
        rows.append(([(x + w, z) for x, z, w in edge] + [(x - w, z) for x, z, w in edge[::-1]], (0.10, 0.30, 0.14)))
    return rows + [(scaled([(-0.016, 0.99), (0.016, 0.99), (0.07, 1.07), (0.04, 1.09)], s), STEM)]


def p_slice(s):
    def _half(r):
        return [(r * s * math.cos(a), -r * s * math.sin(a)) for a in (math.pi * i / 30 for i in range(31))]
    seeds = [(Kit.circle(q * s * math.cos(b), -q * s * math.sin(b), 0.014 * s, 10), (0.12, 0.08, 0.06)) for q, n in ((0.20, 4), (0.32, 6)) for b in (math.pi * (i + 0.5) / n for i in range(n))]
    return [(_half(0.5), (0.14, 0.42, 0.18)), (_half(0.475), (0.92, 0.95, 0.82)), (_half(0.44), (0.92, 0.24, 0.24))] + seeds


def p_pineapple(s):
    rows = [(leaf2(0, 0.53, L, w, a, s), (0.28, 0.54, 0.28)) for a, L, w in ((35, 0.26, 0.07), (145, 0.26, 0.07), (55, 0.33, 0.07), (125, 0.33, 0.07), (72, 0.38, 0.06), (108, 0.38, 0.06), (90, 0.43, 0.06))]
    rows.append((Food.mirror([(pine_r(i / 20) * s, 0.56 * i / 20 * s) for i in range(21)]), (0.90, 0.64, 0.18)))
    for j in range(9):
        u = 0.1 + 0.8 * (j + 0.5) / 9
        for i in range(-3, 4):
            x = (i + 0.5 * (j % 2)) * 0.062
            if abs(x) < pine_r(u) - 0.025:
                rows.append((scaled([(x, 0.56 * u - 0.032), (x + 0.026, 0.56 * u), (x, 0.56 * u + 0.032), (x - 0.026, 0.56 * u)], s), (0.78, 0.50, 0.14)))
    return rows


def p_melon(s):
    rows = [(blob(0.44, 0.44, 0.44, s), (0.68, 0.80, 0.52))]
    for k in (-0.8, -0.45, 0.0, 0.45, 0.8):
        for w in (0.004,):
            edge = [(k * 0.44 * s * math.cos(a), (0.44 + 0.44 * math.sin(a)) * s) for a in (math.pi * (i / 20 - 0.5) for i in range(21))]
            rows.append(([(x + w * s, z) for x, z in edge] + [(x - w * s, z) for x, z in edge[::-1]], (0.92, 0.92, 0.80)))
    for z in (0.16, 0.44, 0.72):
        q = math.sqrt(0.44 ** 2 - (z - 0.44) ** 2)
        rows.append((Kit.box(-q * s, (z - 0.005) * s, q * s, (z + 0.005) * s), (0.92, 0.92, 0.80)))
    return rows + [(Kit.box(-0.018 * s, 0.87 * s, 0.018 * s, 0.97 * s), (0.46, 0.58, 0.30)), (Kit.box(-0.15 * s, 0.96 * s, 0.15 * s, 0.995 * s), (0.46, 0.58, 0.30))]


KINDS = (("ぶどう", "Grapes", 150, grape, p_grape), ("桃", "Peach", 85, peach, p_peach), ("バナナ", "Bananas", 190, banana, p_banana), ("いちご", "Strawberry", 45, strawberry, p_strawberry), ("りんご", "Apple", 90, apple, p_apple), ("みかん", "Mandarin orange", 70, orange, p_orange), ("さくらんぼ", "Cherries", 65, cherry, p_cherry),
         ("すいか", "Watermelon", 250, watermelon, p_watermelon), ("すいか（ひと切れ）", "Slice of watermelon", 220, slice_, p_slice), ("パイナップル", "Pineapple", 300, pineapple, p_pineapple), ("メロン", "Melon", 160, melon, p_melon))


def build(v, step=None):
    return Food.build(KINDS, v)


class FruitDialog(Food.FoodDialog):
    KINDS = KINDS

    def __init__(self, parent=None):
        super(FruitDialog, self).__init__(t("フルーツ作成", "Fruit"), parent)
        self.setup(t("フルーツ:", "Fruit:"))


class Tool_MakeFruit:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "fruit.png"), "MenuText": "フルーツ作成",
                "ToolTip": "フルーツの模型を作ります。ぶどう・桃・バナナ・いちご・りんご・みかん・さくらんぼ・すいか・すいかのひと切れ・パイナップル・メロンの11種類。大きさと個数を決められます"}

    def Activated(self):
        dlg = FruitDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("フルーツ作成", "Fruit"), "Fruit", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeFruit", Tool_MakeFruit())

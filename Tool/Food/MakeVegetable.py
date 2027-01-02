# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Food/MakeVegetable.py
"""野菜の模型。なす・トマト・キュウリ・にんじん・大根・ピーマン・とうもろこし・かぼちゃ・ネギ・さや付きのえんどう豆"""
import math

import FreeCADGui
import Part

import Core.FoodKit as Food
import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.FoodKit import GREEN, LEAF
from Core.MakeKit import t, vec


def scaled(points, k):
    return [(x * k, z * k) for x, z in points]


EGGPLANT = [(0, 0), (0.115, 0.03), (0.185, 0.13), (0.195, 0.27), (0.165, 0.45), (0.125, 0.64), (0.105, 0.80), (0.07, 0.88), (0, 0.90)]


def eggplant(s):
    body = Food.spun(scaled(EGGPLANT, s))
    cap = Food.spun(scaled([(0, 0.80), (0.118, 0.795), (0.112, 0.86), (0.055, 0.905), (0, 0.915)], s))
    tips = Food.crown(5, 0.15 * s, 0.10 * s, 0.022 * s, -76, 0.845 * s, 0.098 * s)
    stem = Food.stem([(0, 0, 0.90 * s), (0.005 * s, 0, 0.95 * s), (0.03 * s, 0, 1.0 * s)], 0.045 * s)
    green = Kit.join(cap, tips + [stem])
    return [("Veg_Body", t("なすの実", "Eggplant"), Kit.carve(body, [green]), (0.24, 0.10, 0.32)), ("Veg_Cap", t("へた", "Cap"), green, (0.30, 0.24, 0.34))]


TOMATO = [(0, 0.05), (0.14, 0.02), (0.36, 0.08), (0.49, 0.30), (0.48, 0.52), (0.36, 0.71), (0.18, 0.77), (0.07, 0.74), (0, 0.69)]


def tomato(s):
    body = Food.lobed([(z * s, max(r, 0.002) * s) for r, z in [(0.02, 0.04), (0.15, 0.025), (0.30, 0.055), (0.42, 0.13), (0.49, 0.28), (0.495, 0.44), (0.44, 0.60), (0.33, 0.71), (0.18, 0.765)]], lambda a, u: 1 + 0.018 * math.cos(5 * a))
    dent = Food.spun(scaled([(0, 0.69), (0.07, 0.715), (0.14, 0.78), (0.10, 0.90), (0, 0.90)], s))
    body = Kit.carve(body, [dent])
    star = Food.crown(5, 0.27 * s, 0.085 * s, 0.018 * s, 21, 0.72 * s, 0.0)
    stem = Food.stem([(0, 0, 0.69 * s), (0, 0, 0.80 * s), (0.04 * s, 0, 0.90 * s)], 0.045 * s)
    green = Kit.carve(Kit.join(stem, star), [body])
    return [("Veg_Body", t("トマトの実", "Tomato"), body, (0.88, 0.16, 0.10)), ("Veg_Cap", t("へた", "Cap"), green, GREEN)]


def cucumber(s):
    path = []
    for i in range(15):
        u = i / 14
        a = math.radians(-17 + 34 * u)
        r = 0.072 * s * max(1 - abs(2 * u - 1) ** 7, 0.0) ** 0.5 + 0.012 * s
        path.append((1.65 * s * math.sin(a), 1.65 * s * (1 - math.cos(a)), r))
    body = Food.along(path, 14)
    bumps = []
    for i in range(1, 12):                           # いぼ
        x, z, r = path[i + 1]
        b = math.atan2(path[min(i + 2, 14)][1] - path[i][1], path[min(i + 2, 14)][0] - path[i][0])
        for k in range(3):
            q = 2 * math.pi * (k + 0.5 * (i % 2)) / 3 + 0.5
            c = r * 0.965 * math.cos(q)
            bumps.append(Part.makeSphere(0.0085 * s, vec(x - c * math.sin(b), r * 0.965 * math.sin(q), z + c * math.cos(b))))
    x, z, r = path[0]
    stem = Food.stem([(x + 0.01 * s, 0, z), (x - 0.045 * s, 0, z + 0.022 * s)], 0.026 * s)
    return [("Veg_Body", t("キュウリ", "Cucumber"), Kit.join(body, bumps), (0.20, 0.45, 0.16)), ("Veg_Stem", t("つる", "Stem"), Kit.carve(stem, [body]), GREEN)]


CARROT = [(0, 0), (0.012, 0.02), (0.045, 0.18), (0.085, 0.40), (0.112, 0.56), (0.118, 0.62), (0.095, 0.665), (0.045, 0.672), (0, 0.66)]


def carrot(s):
    body = Food.spun(scaled(CARROT, s))
    rings = []
    for z, r in ((0.16, 0.040), (0.25, 0.058), (0.33, 0.072), (0.42, 0.089), (0.50, 0.104), (0.58, 0.115)):                 # 横のしわ
        rings.append(Part.makeTorus((r + 0.0035) * s, 0.006 * s, vec(0.006 * s, 0, z * s), vec(0.03, 0, 1)))
    body = Kit.carve(body, rings)
    tops = [Food.stem([(0.02 * s * math.cos(a), 0.02 * s * math.sin(a), 0.655 * s), (0.05 * s * math.cos(a), 0.05 * s * math.sin(a), 0.80 * s), (0.14 * s * math.cos(a) * k, 0.14 * s * math.sin(a) * k, (0.90 + 0.05 * k) * s)], 0.016 * s) for a, k in ((0.2, 0.4), (1.5, 1.0), (2.7, 0.7), (4.0, 1.0), (5.2, 0.8))]
    leaves = []
    for a, k in ((0.2, 0.4), (1.5, 1.0), (2.7, 0.7), (4.0, 1.0), (5.2, 0.8)):
        for z, L in ((0.82, 0.10), (0.87, 0.085)):
            q = (z - 0.80) / 0.13
            x = (0.05 + (0.14 * k - 0.05) * q) * s
            leaves += [Food.leaf(L * s, 0.045 * s, 0.010 * s, 38, math.degrees(a) + e, (x * math.cos(a), x * math.sin(a), z * s)) for e in (-65, 65)]
        leaves.append(Food.leaf(0.11 * s, 0.05 * s, 0.010 * s, 62, math.degrees(a), (0.135 * k * s * math.cos(a), 0.135 * k * s * math.sin(a), (0.89 + 0.05 * k) * s)))
    return [("Veg_Body", t("にんじん", "Carrot"), body, (0.95, 0.48, 0.10)), ("Veg_Leaf", t("葉", "Leaves"), Kit.carve(Kit.join(tops[0], tops[1:] + leaves), [body]), LEAF)]


RADISH = [(0, 0), (0.008, 0.03), (0.030, 0.12), (0.072, 0.24), (0.088, 0.40), (0.088, 0.56), (0.080, 0.66), (0.050, 0.70), (0, 0.705)]


def radish(s):
    body = Food.spun(scaled(RADISH, s))
    top = Part.makeBox(s, s, s, vec(-s / 2, -s / 2, 0.60 * s))
    green = body.common(top)
    leaves = []
    for i in range(7):
        a = 360.0 * i / 7
        c, q = math.cos(math.radians(a)), math.sin(math.radians(a))
        leaves.append(Food.stem([(0.015 * s * c, 0.015 * s * q, 0.69 * s), (0.10 * s * c, 0.10 * s * q, 0.86 * s)], 0.018 * s))
        leaves.append(Food.leaf(0.24 * s, 0.10 * s, 0.010 * s, 46, a, (0.055 * s * c, 0.055 * s * q, 0.775 * s)))
    return [("Veg_Body", t("大根（白い所）", "Daikon radish"), body.cut(top), (0.96, 0.96, 0.92)), ("Veg_Neck", t("大根（上の緑の所）", "Green shoulder"), green, (0.74, 0.84, 0.56)), ("Veg_Leaf", t("葉", "Leaves"), Kit.carve(Kit.join(leaves[0], leaves[1:]), [green]), LEAF)]


def pepper(s):
    rows = [(0.02, 0.05), (0.035, 0.16), (0.10, 0.24), (0.25, 0.285), (0.42, 0.315), (0.58, 0.34), (0.70, 0.335), (0.79, 0.28), (0.83, 0.19), (0.81 + 0.03, 0.07)]
    body = Food.lobed([(z * s, r * s) for z, r in rows], lambda a, u: 1 + (0.13 - 0.05 * u) * math.cos(4 * a), n=40)
    dent = Food.spun(scaled([(0, 0.74), (0.05, 0.76), (0.11, 0.85), (0.08, 0.95), (0, 0.95)], s))
    body = Kit.carve(body, [dent])
    stem = Kit.join(Food.stem([(0, 0, 0.735 * s), (0.005 * s, 0, 0.86 * s), (0.05 * s, 0, 0.98 * s)], 0.06 * s), [Part.makeCone(0.075 * s, 0.035 * s, 0.05 * s, vec(0, 0, 0.742 * s))])
    return [("Veg_Body", t("ピーマンの実", "Bell pepper"), body, (0.16, 0.52, 0.18)), ("Veg_Stem", t("へた", "Stem"), Kit.carve(stem, [body]), (0.42, 0.62, 0.28))]


def corn_r(u):
    """とうもろこしの、芯の半径（u = 0 が根元、1 が先）"""
    return 0.098 * (1 - 0.55 * max(u - 0.45, 0.0) / 0.55) * (1 if u > 0.06 else 0.92)


def corn(s):
    z0, L = 0.10, 0.74
    core = Food.spun([(0, z0 * s)] + [(corn_r(i / 10) * s, (z0 + L * i / 10) * s) for i in range(11)] + [(0, (z0 + L + 0.02) * s)])
    seeds, n, rows = [], 14, 21
    for j in range(rows):
        u = (j + 0.5) / rows
        r, h = corn_r(u) * s, L * s / rows * 0.90
        w = 2 * r * math.tan(math.pi / n) * 0.90
        k = 0.030 * s * (1 if u < 0.85 else 0.75)
        quad = [[vec(0.0 if q == 0 else k, y * (1 if q == 0 else 0.62), z * (1 if q == 0 else 0.66)) for y, z in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))] for q in (0, 1)]
        one = Part.makeLoft([Part.makePolygon(q + q[:1]) for q in quad], True, True)
        if one.Volume < 0:
            one.reverse()
        for i in range(n):
            a = 360.0 * (i + 0.5 * (j % 2)) / n
            q = one.copy()
            q.translate(vec(r * 1.004, 0, (z0 + L * u) * s))
            q.rotate(vec(0, 0, 0), vec(0, 0, 1), a)
            seeds.append(q)
    husk = []
    shell = Food.spun(scaled([(0, 0), (0.09, 0.015), (0.150, 0.12), (0.168, 0.30), (0.160, 0.48), (0.130, 0.62), (0, 0.66)], s)).cut(Food.spun(scaled([(0, 0.03), (0.082, 0.04), (0.138, 0.13), (0.156, 0.30), (0.148, 0.48), (0.118, 0.615), (0, 0.67)], s)))
    for a in (90, 210, 330):                         # 皮: 薄いからを、葉の形に切り取る
        pts = [(-0.13, -0.01), (0.13, -0.01), (0.125, 0.22), (0.075, 0.44), (0.0, 0.64), (-0.075, 0.44), (-0.125, 0.22)]
        cut = Kit.plate([(x * s, z * s) for x, z in pts], 0.3 * s)
        cut.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
        cut.rotate(vec(0, 0, 0), vec(0, 0, 1), a + 90)
        husk.append(shell.common(cut))
    foot = Part.makeCone(0.045 * s, 0.07 * s, 0.10 * s, vec(0, 0, 0.004 * s))
    return [("Veg_Core", t("とうもろこしの芯", "Corn cob"), Kit.carve(core, [foot]), (0.94, 0.86, 0.60)), ("Veg_Seed", t("とうもろこしの粒", "Corn kernels"), Part.makeCompound(seeds), (0.98, 0.80, 0.16)), ("Veg_Husk", t("皮", "Husk"), Part.makeCompound(husk + [foot.cut(Part.makeCompound(husk))]), (0.55, 0.74, 0.34))]


def pumpkin(s):
    rows = [(0.02, 0.10), (0.03, 0.24), (0.09, 0.38), (0.20, 0.47), (0.33, 0.49), (0.46, 0.45), (0.56, 0.35), (0.60, 0.22), (0.595 + 0.012, 0.10)]
    body = Food.lobed([(z * s, r * s) for z, r in rows], lambda a, u: 1 + 0.11 * (abs(math.cos(5 * a)) - 0.5) * (1.0 if 0.1 < u < 0.95 else 0.6), n=50)
    dent = Food.spun(scaled([(0, 0.54), (0.06, 0.555), (0.12, 0.62), (0.10, 0.75), (0, 0.75)], s))
    body = Kit.carve(body, [dent])
    stem = Kit.join(Food.stem([(0, 0, 0.53 * s), (0.01 * s, 0, 0.64 * s), (0.06 * s, 0, 0.73 * s)], 0.07 * s), [Part.makeCone(0.07 * s, 0.035 * s, 0.05 * s, vec(0, 0, 0.545 * s))])
    return [("Veg_Body", t("かぼちゃ", "Pumpkin"), body, (0.18, 0.36, 0.18)), ("Veg_Stem", t("へた", "Stem"), Kit.carve(stem, [body]), (0.72, 0.62, 0.40))]


def leek(s):
    r = 0.019 * s
    white = Lathe.turned([("line", p) for p in ((0, 0.03 * s), (r * 1.08, 0.03 * s), (r * 1.16, 0.045 * s), (r * 1.16, 0.065 * s), (r * 1.06, 0.10 * s), (r, 0.16 * s), (r, 0.45 * s), (0, 0.45 * s))])
    neck = Part.makeCylinder(r, 0.13 * s, vec(0, 0, 0.45 * s))
    tops = []
    for a, lean, L, k in ((0, 0.055, 0.44, 0.92), (125, 0.10, 0.36, 0.80), (245, 0.13, 0.31, 0.72)):                         # 先へ細くなる、つつの葉
        one = Food.along([(0, 0.56 * s, r * k), (0.25 * lean * s, (0.56 + 0.4 * L) * s, r * k * 0.95), (0.60 * lean * s, (0.56 + 0.75 * L) * s, r * k * 0.7), (lean * s, (0.56 + L) * s, r * 0.12)], 12)
        one.rotate(vec(0, 0, 0), vec(0, 0, 1), a)
        tops.append(one)
    roots, thin = [], 0.0045 * s                     # 根は、底の面から下へ出す（中へは入れない）
    for i in range(9):
        c, q = math.cos(2 * math.pi * i / 9), math.sin(2 * math.pi * i / 9)
        way = [vec(r * k * c, r * k * q, z * s) for k, z in ((0.6, 0.029), (1.1, 0.012), (1.5, 0.003))]
        roots += [Part.makeCylinder(thin / 2, (b - a).Length, a, b - a) for a, b in zip(way, way[1:])] + [Part.makeSphere(thin / 2, way[1])]
    try:
        leaves = Kit.join(neck, tops)
    except Exception:                                # まとめられないときは、重ねたまま1つの物にする
        leaves = Part.makeCompound([neck] + tops)
    return [("Veg_White", t("ネギ（白い所）", "Leek (white part)"), white, (0.97, 0.97, 0.93)), ("Veg_Leaf", t("ネギ（緑の所）", "Leek (green part)"), leaves, (0.34, 0.62, 0.30)), ("Veg_Root", t("根", "Roots"), Part.makeCompound(roots), (0.90, 0.86, 0.74))]


def pod_half(x):
    """さやの、まん中からの位置 x（-1〜1）での半分の幅"""
    return 0.098 * max(1 - abs(x) ** 2.6, 0.0) ** 0.62


def pea(s):
    """さやを開いて、中の豆が見える形。長い向きが x"""
    n, L = 16, 0.46
    def _spindle(grow):
        pts = [(0, -L - grow)] + [(pod_half(2 * i / n - 1) + grow, L * (2 * i / n - 1)) for i in range(1, n)] + [(0, L + grow)]
        return Food.spun(scaled(pts, s))
    th = 0.012
    shell = _spindle(0.0).cut(_spindle(-th))
    shell.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)     # 長い向きを x へ
    lift = 0.10 * s
    shell = Kit.carve(shell, [Part.makeBox(2 * s, s, s, vec(-s, -s / 2, 0.030 * s))])        # 上を開く
    peas = []
    for i in range(7):
        x = (i - 3) * 0.118
        r = min(pod_half(x / L) - th - 0.003, 0.058)
        peas.append(Part.makeSphere(r * s, vec(x * s, 0, (-(pod_half(x / L) - th) + r + 0.002) * s)))
    cap = [Food.leaf(0.085 * s, 0.05 * s, 0.010 * s, 20, a + 180, (-L * s * 0.985, 0, 0.0)) for a in (-50, 0, 50)]
    stem = Food.stem([(-L * s * 0.985, 0, 0), (-0.53 * s, 0, 0.02 * s), (-0.58 * s, 0, 0.05 * s)], 0.022 * s)
    tail = Food.stem([(L * s * 0.985, 0, 0), (0.50 * s, 0, 0.015 * s)], 0.008 * s)
    green = Kit.carve(Kit.join(stem, cap), [shell])
    rows = [("Veg_Pod", t("さや", "Pod"), Kit.join(shell, [tail]), (0.42, 0.68, 0.26)), ("Veg_Pea", t("えんどう豆", "Peas"), Part.makeCompound(peas), (0.56, 0.80, 0.30)), ("Veg_Cap", t("へた", "Cap"), green, LEAF)]
    for row in rows:
        row[2].translate(vec(0, 0, lift))
    return rows


# ---------------------------------------------------------------- 下絵
def star(x, z, r, n=5, k=0.35, squash=0.5):
    return [(x + r * q * math.cos(a), z + r * q * squash * math.sin(a)) for q, a in ((1.0 if i % 2 == 0 else k, math.pi / 2 + math.pi * i / n) for i in range(2 * n))]


def p_eggplant(s):
    return [(Food.mirror(scaled(EGGPLANT, s)), (0.34, 0.16, 0.44)), (Food.mirror(scaled([(0.05, 0.70), (0.115, 0.80), (0.09, 0.87), (0.025, 0.90), (0.03, 1.0), (0, 1.0)], s)), (0.42, 0.36, 0.46))]


def p_tomato(s):
    return [(Food.mirror(scaled(TOMATO, s)), (0.90, 0.20, 0.14)), (star(0, 0.74 * s, 0.24 * s), GREEN), (Kit.box(-0.022 * s, 0.74 * s, 0.022 * s, 0.88 * s), GREEN)]


def p_cucumber(s):
    a = [(0.5 * s * (2 * i / 20 - 1), 0.07 * s * (2 * i / 20 - 1) ** 2, 0.082 * s * max(1 - abs(2 * i / 20 - 1) ** 7, 0) ** 0.5) for i in range(21)]
    dots = [(Kit.circle(a[i][0], a[i][1] + (0.03 if i % 2 else -0.03) * s, 0.007 * s, 10), (0.55, 0.72, 0.40)) for i in range(3, 18)]
    return [([(x, z + r) for x, z, r in a] + [(x, z - r) for x, z, r in a[::-1]], (0.24, 0.50, 0.20))] + dots


def p_carrot(s):
    tops = [([(0.02 * s * k, 0.66 * s), (0.10 * s * k - 0.05 * s, 0.86 * s), (0.16 * s * k, s), (0.10 * s * k + 0.05 * s, 0.86 * s)], LEAF) for k in (-1, 0, 1)]
    return tops + [(Food.mirror(scaled(CARROT, s)), (0.95, 0.52, 0.14))]


def p_radish(s):
    tops = [([(0.01 * s * k, 0.69 * s), (0.09 * s * k - 0.05 * s, 0.86 * s), (0.17 * s * k, 0.99 * s), (0.09 * s * k + 0.05 * s, 0.85 * s)], LEAF) for k in (-1.2, -0.4, 0.4, 1.2)]
    return tops + [(Food.mirror(scaled(RADISH, s)), (0.96, 0.96, 0.92))]


def p_pepper(s):
    r = [(0, 0.05), (0.07, 0.02), (0.16, 0.03), (0.25, 0.12), (0.31, 0.35), (0.35, 0.60), (0.32, 0.76), (0.20, 0.84), (0.07, 0.80), (0, 0.79)]
    return [(Food.mirror(scaled(r, s)), (0.20, 0.56, 0.22)), (Food.mirror(scaled([(0.11, 0.05), (0.13, 0.4), (0.10, 0.78), (0.09, 0.4)], s)), (0.14, 0.44, 0.16)), ([(-0.03 * s, 0.79 * s), (0.03 * s, 0.79 * s), (0.07 * s, 0.97 * s), (0.02 * s, 0.98 * s)], (0.45, 0.65, 0.30))]


def p_corn(s):
    rows = [(Food.mirror([(corn_r(i / 10) * s * 1.25, (0.10 + 0.74 * i / 10) * s) for i in range(11)]), (0.98, 0.82, 0.22))]
    for j in range(16):
        u = (j + 0.5) / 16
        rows += [(Kit.box((x - 0.011) * s, (0.10 + 0.74 * u - 0.018) * s, (x + 0.011) * s, (0.10 + 0.74 * u + 0.018) * s), (0.99, 0.90, 0.45)) for x in (-0.078, -0.047, -0.016, 0.016, 0.047, 0.078) if abs(x) < corn_r(u) * 1.1]
    return rows + [([(0, 0), (k * 0.09 * s, 0.01 * s), (k * 0.165 * s, 0.15 * s), (k * 0.16 * s, 0.40 * s), (k * 0.10 * s, 0.62 * s), (k * 0.05 * s, 0.30 * s)], (0.55, 0.74, 0.34)) for k in (-1, 1)]


def p_pumpkin(s):
    rows = []
    for k in (0.49, 0.38, 0.22):
        rows.append(([(k * s * math.cos(a), (0.31 + 0.29 * math.sin(a)) * s) for a in (2 * math.pi * i / 48 for i in range(48))], (0.20, 0.38, 0.20)))
    return rows + [([(-0.04 * s, 0.58 * s), (0.04 * s, 0.58 * s), (0.09 * s, 0.72 * s), (0.03 * s, 0.73 * s)], (0.72, 0.62, 0.40))]


def p_leek(s):
    return [([(-0.02 * s, 0.55 * s), (0.02 * s, 0.55 * s), (k * 0.10 * s + 0.018 * s, 0.80 * s), (k * 0.15 * s, h * s), (k * 0.08 * s, 0.78 * s)], (0.34, 0.62, 0.30)) for k, h in ((-1, 0.92), (1, 0.90), (0.15, 1.0))] + [(Kit.box(-0.02 * s, 0.45 * s, 0.02 * s, 0.58 * s), (0.55, 0.76, 0.48)), (Kit.box(-0.02 * s, 0.03 * s, 0.02 * s, 0.45 * s), (0.97, 0.97, 0.93)), (star(0, 0.02 * s, 0.035 * s, 7, 0.5, 0.6), (0.90, 0.86, 0.74))]


def p_pea(s):
    edge = [(0.46 * s * (2 * i / 30 - 1), pod_half(2 * i / 30 - 1) * s) for i in range(31)]
    rows = [(edge + [(x, -z) for x, z in edge[::-1]], (0.42, 0.68, 0.26)), ([(x * 0.95, z * 0.78) for x, z in edge] + [(x * 0.95, -z * 0.78) for x, z in edge[::-1]], (0.66, 0.84, 0.44))]
    for i in range(7):
        x = (i - 3) * 0.118
        rows.append((Kit.circle(x * s, 0, min(pod_half(x / 0.46) - 0.015, 0.058) * s, 30), (0.50, 0.76, 0.26)))
    return rows + [([(-0.45 * s, -0.012 * s), (-0.45 * s, 0.012 * s), (-0.57 * s, 0.05 * s), (-0.58 * s, 0.03 * s)], LEAF)]


KINDS = (("なす", "Eggplant", 150, eggplant, p_eggplant), ("トマト", "Tomato", 75, tomato, p_tomato), ("キュウリ", "Cucumber", 210, cucumber, p_cucumber), ("にんじん", "Carrot", 250, carrot, p_carrot), ("大根", "Daikon radish", 500, radish, p_radish), ("ピーマン", "Bell pepper", 95, pepper, p_pepper),
         ("とうもろこし", "Corn", 230, corn, p_corn), ("かぼちゃ", "Pumpkin", 200, pumpkin, p_pumpkin), ("ネギ", "Leek", 550, leek, p_leek), ("えんどう豆（さや付き）", "Peas in a pod", 85, pea, p_pea))


def build(v, step=None):
    return Food.build(KINDS, v)


class VegetableDialog(Food.FoodDialog):
    KINDS = KINDS

    def __init__(self, parent=None):
        super(VegetableDialog, self).__init__(t("野菜作成", "Vegetables"), parent)
        self.setup(t("野菜:", "Vegetable:"))


class Tool_MakeVegetable:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "vegetable.png"), "MenuText": "野菜作成",
                "ToolTip": "野菜の模型を作ります。なす・トマト・キュウリ・にんじん・大根・ピーマン・とうもろこし・かぼちゃ・ネギ・さや付きのえんどう豆の10種類。大きさと個数を決められます"}

    def Activated(self):
        dlg = VegetableDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("野菜作成", "Vegetables"), "Vegetable", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeVegetable", Tool_MakeVegetable())

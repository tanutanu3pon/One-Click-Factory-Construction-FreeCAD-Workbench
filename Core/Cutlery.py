# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Cutlery.py
"""スプーンとフォークの形。角のない断面を、先から柄の端まで並べてつなぐ

断面は「くぼんだ線に厚さを付け、両端を丸めた形」。先が +Y、柄が -Y、ふちの高さが Z = 0。
"""
import math

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

BABY_SPOON, RENGE, ICE_SPOON, BABY_FORK, CAKE_FORK = "baby_spoon", "renge", "ice_spoon", "baby_fork", "cake_fork"
# 丸み: 上から見た輪郭の角ばり、皿の底の平らさ（横・縦）、柄の反り、柄の立ち上がり、柄のみぞの深さ、首の細さ
SHAPES = {BABY_SPOON: (2.3, 2.0, 2.0, 0.45, 0.0, 0.0, 0.62), RENGE: (2.3, 3.0, 4.0, 0.0, 0.50, 0.22, 1.0), ICE_SPOON: (3.6, 2.4, 2.6, 0.25, 0.0, 0.0, 0.85),
          BABY_FORK: (0, 2.0, 0, 0.45, 0.0, 0.0, 0.62), CAKE_FORK: (0, 2.0, 0, 0.45, 0.0, 0.0, 0.50)}
SIDE, CAP = 7, 3                                     # 断面の点の数（まん中から片側、両端の丸み）


def ease(a, b, f):
    f = min(max(f, 0.0), 1.0)
    return a + (b - a) * f * f * (3 - 2 * f)


def section(y, half, deep, thick, base, power):
    """1つの断面の点。half = 幅の半分、deep = くぼみ、base = まん中の線の高さ"""
    thick = min(thick, 1.96 * half)
    a = half - thick / 2
    if a < 0.2 * thick:                              # ほとんど丸い断面には、くぼみを付けない
        deep = 0.0

    def _line(d):
        """くぼんだ線を、同じ間かくの点にする。戻り値: [(x, z, 外向きの x, z), ...]（x は 0 から a）"""
        raw = [(a * i / 60, d * (i / 60) ** power) for i in range(61)]
        long = [0.0]
        for p, q in zip(raw, raw[1:]):
            long.append(long[-1] + math.dist(p, q))
        out = []
        for k in range(SIDE + 1):
            want, i = long[-1] * k / SIDE, 0
            while i < 59 and long[i + 1] < want:
                i += 1
            f = (want - long[i]) / max(long[i + 1] - long[i], 1e-9)
            x = raw[i][0] + (raw[i + 1][0] - raw[i][0]) * f
            slope = d * power * (x / a) ** (power - 1) / a if a > 1e-6 else 0.0
            size = math.hypot(1, slope)
            out.append((x, d * (x / a) ** power if a > 1e-6 else 0.0, -slope / size, 1 / size))
        return out

    line = _line(deep)
    # くぼみが急で、内側の面が折れ曲がるときは、浅くする
    for _ in range(40):
        if all(q[0] + q[2] * thick / 2 > p[0] + p[2] * thick / 2 + 0.15 * (q[0] - p[0]) for p, q in zip(line, line[1:])):
            break
        deep *= 0.9
        line = _line(deep)
    top = [(x + nx * thick / 2, z + nz * thick / 2) for x, z, nx, nz in line]
    low = [(x - nx * thick / 2, z - nz * thick / 2) for x, z, nx, nz in line]
    x, z, nx, nz = line[-1]
    turn = math.atan2(nz, nx)
    cap = [(x + thick / 2 * math.cos(turn - math.pi * k / (CAP + 1)), z + thick / 2 * math.sin(turn - math.pi * k / (CAP + 1))) for k in range(1, CAP + 1)]
    right = top + cap + low[::-1]                    # 上のまん中から、右を回って、下のまん中まで
    ring = right + [(-px, pz) for px, pz in right[-2:0:-1]]
    return [vec(px, y, base + pz) for px, pz in ring], deep


def stations(p):
    """断面を置く所と寸法。戻り値: [(y, 幅の半分, くぼみ, 厚さ, まん中の高さ, 底の平らさ), ...]（先から順）"""
    kind, fork = p["kind"], p["kind"] in (BABY_FORK, CAKE_FORK)
    corner, flat, along, arch, rise, groove, neck = SHAPES[kind]
    L, W, wall = p["length"], p["width"] / 2, p["wall"]
    H, hw, ht = p["h_length"], p["h_width"] / 2, p["h_thick"]
    back = 0.0 if fork else -L / 2                   # 頭と柄の境
    tip, tail = back + L, back - H
    start = back + (0.0 if fork else 0.28 * L)       # 柄の線が始まる所
    thin = neck * hw

    def _handle(y):
        f = (back - y) / H
        half = thin + (hw - thin) * ease(0, 1, f / 0.75)
        return half * (ease(1, 0, (y - back) / (0.25 * L)) if y > back else 1.0)

    def _lift(y):
        f = max((start - y) / (start - tail), 0.0)
        return H * (arch * f * f * (1 - f) + rise * f ** 1.7)

    def _at(y):
        v = min(max((y - back) / L * 2 - 1, -1.0), 1.0)
        if fork:
            s = (y - back) / L
            half = thin if s <= 0 else thin + (W - thin) * ease(0, 1, s / 0.55) - 0.10 * W * ease(0, 1, (s - 0.55) / 0.45)
            half = max(half, _handle(y))
            deep = p["dish"] * ease(0, 1, s / 0.4)
            rim = p["curve"] * max(s, 0.0) ** 2 + _lift(y)
            return half, deep, rim
        head = W * (max(1 - v ** corner, 0.0) ** (1 / corner) if v > 0 else max(1 - v * v, 0.0) ** 0.8)       # 柄の側は、なだらかにすぼめる
        half = (head ** 3 + _handle(y) ** 3) ** (1 / 3)
        deep = p["depth"] * max(1 - abs(v) ** along, 0.0) ** 1.5
        slot = groove * 2 * hw * ease(0, 1, (back + 0.3 * L - y) / (0.4 * L)) * ease(1, 0.55, (back - y) / H)
        return half, (deep ** 3 + slot ** 3) ** (1 / 3), _lift(y)

    ys = [tip - L * (1 - math.cos(math.pi * i / 26)) / 2 for i in range(1, 26)] if not fork else [tip - L * i / 18 for i in range(1, 18)]
    ys += [back - (H - hw) * i / 16 for i in range(17)]
    out = []
    for y in ys:
        half, deep, rim = _at(y)
        e = 0.5
        slope = ((_at(y + e)[2] - _at(y + e)[1]) - (_at(y - e)[2] - _at(y - e)[1])) / (2 * e)
        f = (back - y) / (0.30 * H) + 0.50
        thick = ease(wall, ht, f) * min(math.hypot(1, slope), 1.45)
        out.append([y, half, deep, thick, rim - deep, flat])
    # 先と柄の端を丸くとじる
    if fork:
        half, deep, rim = _at(tip)
        near = min(wall * 0.8, L / 20)
        ends = [(tip - near * (1 - math.sin(a)), math.cos(a)) for a in (0.0, 0.6, 1.05, 1.35)]
        front = [[y, _at(y)[0], _at(y)[1], max(wall * k, 0.25 * wall), _at(y)[2] - _at(y)[1], flat] for y, k in ends]
        out = front[::-1] + out
    else:
        near = L * (1 - math.cos(math.pi / 26)) / 2  # いちばん先の断面の、さらに先
        y = tip - near * 0.25
        half, deep, rim = _at(y)
        out.insert(0, [y, half, deep, min(wall, 1.2 * half) * 0.8, rim - deep, flat])
    last = out[-1]
    for a in (0.35, 0.7, 1.0, 1.25, 1.42):
        y = tail + hw * (1 - math.sin(a))
        half, deep, rim = _at(y)
        k = math.cos(a)
        out.append([y, last[1] * k, deep * k * k, last[3] * max(k, 0.16) ** 0.6, rim - deep * k * k, flat])
    return out


def rings(p):
    """(断面の点の一覧, 皿のいちばん深い所で、くぼみがどれだけ残ったか（1 なら指定どおり）)"""
    made, left = [], 1.0
    for y, half, deep, thick, base, flat in stations(p):
        ring, real = section(y, half, deep, thick, base, flat)
        if real < deep:                              # 浅くしたぶん、まん中を上げて、ふちの高さを保つ
            ring = [q + vec(0, 0, deep - real) for q in ring]
            if deep > 0.9 * p.get("depth", 1e9):
                left = min(left, real / deep)
        made.append(ring)
    return made, left


def volume(rows):
    """断面から見積もった体積（つなぎ方が正しいかの確かめ用）"""
    def _area(ring):
        return abs(sum(a.x * b.z - b.x * a.z for a, b in zip(ring, ring[1:] + ring[:1]))) / 2
    return sum((_area(a) + _area(b)) / 2 * abs(a[0].y - b[0].y) for a, b in zip(rows, rows[1:]))


def body(p):
    """先から柄の端までの、切れ目のない立体"""
    rows, left = rings(p)
    if left < 0.9:
        raise ValueError(t("幅のわりに皿が深すぎます。浅くするか、幅を広げるか、肉厚を薄くしてください。", "The bowl is too deep for its width. Make it shallower, wider, or thinner."))
    return Kit.skin(rows, volume(rows))


def tines(p):
    """歯の左右のふち。戻り値: [(根元の左, 根元の右, 先の左, 先の右), ...]（左から）"""
    n = p["tines"]
    wide = [1.25] * n
    if p["kind"] == CAKE_FORK:                       # ケーキを切る側の歯を太くする。右利きは左側
        wide[-1 if p["left_hand"] else 0] = 2.1
    gap, W = 0.8, p["width"] / 2
    unit = 2 * W / (sum(wide) + gap * (n - 1))
    slim = 0.80 if p["kind"] == BABY_FORK else 0.66
    out, x = [], -W
    for i, w in enumerate(wide):
        a, b = x, x + w * unit
        c, half = (a + b) / 2 * 0.90, (b - a) / 2 * 0.90
        keep = half - (1 - slim) * 1.25 * unit / 2   # 先で細くなる量は、どの歯も同じ
        left, right = c - keep, c + keep
        if i == 0:
            left, right = a * 0.90, a * 0.90 + 2 * keep
        elif i == n - 1:
            left, right = b * 0.90 - 2 * keep, b * 0.90
        out.append((a, b, left, right))
        x = b + gap * unit
    return out


def slits(p):
    """歯の間と、外側の角を落とす輪郭の一覧"""
    tip, rows = p["length"], tines(p)
    root = tip - min(p["tine_depth"], 0.62 * p["length"])
    over = tip + 10.0
    angles = [math.radians(a) for a in (0, 16, 32, 48, 64, 80)]

    def _round(left, right, side, grow=1.0):
        """歯の先の丸み。side = 1 なら右のふち、-1 なら左のふち"""
        c, half = (left + right) / 2, (right - left) / 2
        e = min(half * 1.25, 0.25 * (tip - root))
        return [(c + side * half * grow * math.cos(a), tip - e + e * math.sin(a)) for a in angles]

    out = []
    for one, two in zip(rows, rows[1:]):
        c, r = (one[1] + two[0]) / 2, (two[0] - one[1]) / 2
        arc = [(c - r * math.cos(a), root + r - r * math.sin(a)) for a in [math.pi * i / 10 for i in range(11)]]
        right, left = _round(two[2], two[3], -1), _round(one[2], one[3], 1)
        out.append(arc + right + [(right[-1][0], over), (left[-1][0], over)] + left[::-1])
    for row, side in ((rows[0], -1), (rows[-1], 1)):
        edge = _round(row[2], row[3], side, 1.07)
        far = side * (p["width"] / 2 + 10)
        out.append(edge + [(edge[-1][0], over), (far, over), (far, edge[0][1])])
    return out


def check(p):
    """作れない寸法なら、その理由"""
    if p["width"] < 4 * p["wall"] or p["length"] < 6 * p["wall"]:
        return t("先の部分が小さすぎるか、厚すぎます。大きくするか、薄くしてください。", "The head is too small or too thick. Make it larger or thinner.")
    if p["h_length"] < 2.5 * p["h_width"]:
        return t("柄が短すぎます。長くするか、幅をせまくしてください。", "The handle is too short. Make it longer or narrower.")
    if p["h_thick"] > p["h_width"]:
        return t("柄の厚みは、幅と同じか、それより小さくしてください。", "The handle must not be thicker than it is wide.")
    if p["kind"] in (BABY_FORK, CAKE_FORK):
        rows = tines(p)
        deep, gap = min(p["tine_depth"], 0.62 * p["length"]), rows[1][0] - rows[0][1]
        if 0.75 * deep < 0.7 * gap:
            return t("切り込みが浅すぎます。深くするか、歯を増やしてください。", "The slots are too shallow. Make them deeper or add more tines.")
    return ""


def fork(p, fillet):
    """歯のあるフォーク。歯の角は、できるだけ丸める"""
    whole = body(p)
    high = p["curve"] + p["wall"] + 20
    made = Kit.carve(whole, [Kit.plate(q, 2 * high, -high) for q in slits(p)])
    if fillet > 0.05:
        root = p["length"] - min(p["tine_depth"], 0.62 * p["length"]) - 0.01
        edges = [e for e in made.Edges if e.BoundBox.YMin > root - 0.5 and e.Length > 3 * fillet and e.BoundBox.ZLength + e.BoundBox.YLength > 3 * fillet]
        made = Kit.soften(made, edges, min(fillet, 0.3 * p["wall"]))
    return made


def baby_note():
    return t("使う前にかならず: 口に入る所を紙やすりでなめらかにし、割れや欠けがないか、毎回確かめてください。使うときは、大人がそばで見ていてください。",
             "Before use: sand every part that goes into the mouth, and check for cracks or chips each time. An adult should stay close while the child is eating.")


def food_note():
    return t("食品に使えるフィラメントを選んでください。印刷の段差には汚れが残りやすいので、使うたびによく洗い、熱湯や食洗機は、材料が耐えるか確かめてからにしてください。",
             "Use a food-safe filament. Dirt collects in the layer lines, so wash it well every time. Check that the material can take boiling water or a dishwasher.")


def put(doc, name, label, shape, color):
    """形を書類に入れる"""
    obj = doc.addObject("Part::Feature", name)
    obj.Label = label
    obj.Shape = Kit.check_shape(shape, label)
    if getattr(obj, "ViewObject", None) is not None:
        obj.ViewObject.ShapeColor = color
        obj.ViewObject.DisplayMode = "Shaded"
    return obj

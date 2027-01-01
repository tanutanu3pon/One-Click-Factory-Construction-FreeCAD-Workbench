# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/LureKit.py
"""ルアーの道具に共通の部品: 体の形、ワイヤーの溝、おもりの置き場所、浮き沈みの計算、画面"""
import math

import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

SPLIT, SHOW, WHOLE = range(3)                        # 割って並べる・組み立てた姿・一体
METALS = (11.3, 7.85, 17.5)                          # 鉛・鉄・タングステン（g/cm3）
PLASTICS = (1.24, 1.27, 1.04)                        # PLA・PETG・ABS
WATERS = (1.0, 1.025)
WALL = 1.2                                           # おもりや穴の外に残す厚さ
PIN = 1.75                                           # 合わせ目の位置決めに使うフィラメント
METAL = (0.72, 0.74, 0.78)


# ---------------------------------------------------------------- 体の形
def smooth(xs, ys, x):
    """点を通る、行きすぎのない曲線（単調な3次補間）"""
    n = len(xs)
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(n - 1)]
    m = [d[0]] + [0.0 if d[i - 1] * d[i] <= 0 else 2 * d[i - 1] * d[i] / (d[i - 1] + d[i]) for i in range(1, n - 1)] + [d[-1]]
    i = max(k for k in range(n - 1) if xs[k] <= x)
    h = xs[i + 1] - xs[i]
    u = (x - xs[i]) / h
    return ys[i] * (1 + 2 * u) * (1 - u) ** 2 + h * m[i] * u * (1 - u) ** 2 + ys[i + 1] * u * u * (3 - 2 * u) + h * m[i + 1] * u * u * (u - 1)


def size_at(p, x):
    """頭から x の所の (中心の高さ, 上の高さ, 下の高さ, 幅の半分)"""
    k, u = p["type"], min(max(x / p["long"], 0.0), 1.0)
    xs = [r[0] for r in k["form"]]
    least = p["groove"] + 1.0
    up, down, half = (max(smooth(xs, [r[i] for r in k["form"]], u) * s, least) for i, s in ((1, p["high"]), (2, p["high"]), (3, p["wide"] / 2)))
    return -k.get("bend", 0.0) * p["high"] * (2 * (u - 0.45)) ** 2, up, down, half


def side_at(p, x, z):
    """(x, z) の所の、体の幅の半分。体の外なら負"""
    mid, up, down, half = size_at(p, x)
    a = (z - mid) / (up if z > mid else down)
    e = p["type"].get("square", 2.0)
    return half * (1 - abs(a) ** e) ** (1 / e) if abs(a) < 1 else -1.0


def ring_at(p, x, n=24):
    """断面の輪郭。始まりを横に置き、合わせ目の線と重ならないようにする"""
    mid, up, down, half = size_at(p, x)
    e = 2 / p["type"].get("square", 2.0)
    out = []
    for i in range(n):
        a = 2 * math.pi * i / n
        c, s = math.cos(a), math.sin(a)
        out.append((half * math.copysign(abs(c) ** e, c), mid + (up if s > 0 else down) * math.copysign(abs(s) ** e, s)))
    return out


def area(ring):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2


def solid_body(p):
    spots = [p["long"] * u for u in (0, 0.02, 0.05, 0.1, 0.16, 0.24, 0.33, 0.43, 0.54, 0.65, 0.76, 0.86, 0.94, 0.98, 1)]
    return Kit.skin([[vec(x, y, z) for y, z in ring_at(p, x)] for x in spots], p["volume"])


# ---------------------------------------------------------------- 中身の置き場所
def gap(path, x, z):
    """点から折れ線までの近さ"""
    best = 1e9
    for (ax, az), (bx, bz) in zip(path, path[1:]):
        dx, dz = bx - ax, bz - az
        u = min(max(((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz), 0), 1)
        best = min(best, math.hypot(x - ax - u * dx, z - az - u * dz))
    return best


def roomy(p, x, z, r, used, side=None):
    """半径 r の球が、壁を残して入るか"""
    need = r + WALL
    if x - need < p["front"] or x + need > p["long"]:
        return False
    for i in range(12):
        a = math.pi * i / 6
        px, pz = x + need * math.cos(a), z + need * math.sin(a)
        if side_at(p, px, pz) < 0.3 or pz > p["lid"](px):
            return False
    if side_at(p, x, z) < (need if side is None else side):
        return False
    if gap(p["path"], x, z) < r + p["groove"] + 0.5:
        return False
    for h in p["hangers"]:
        top = p["wire_z"](h)
        if abs(x - h) < r + p["slot"] / 2 + 0.6 and z < top + r + 1:
            return False
    s = p["slit"]
    if s and s[0] - r - 0.8 < x < s[1] + r + 0.8 and abs(z - s[2]) < r + s[3] / 2 + 0.8:
        return False
    return all(math.hypot(x - a, z - b) >= r + c + 0.5 for a, b, c in used)


def place(p, target, r, used, side=None, low=True):
    """target のいちばん近くで、球の入る所。low なら、なるべく低い所"""
    found = None
    for i in range(61):
        x = p["long"] * i / 60
        mid, up, down, _half = size_at(p, x)
        for j in range(13):
            z = mid - down + (up + down) * j / 12
            if low and z > p["wire_z"](x):           # おもりは、ワイヤーより下に置く
                break
            cost = abs(x - target) + (1.0 * (z - mid + down) if low else 0.25 * abs(z - mid))
            if (found is None or cost < found[0]) and roomy(p, x, z, r, used, side):
                found = (cost, x, z)
    return found and (found[1], found[2], r)


def plan(v, kinds):
    p = dict(v)
    k = p["type"] = kinds[v["kind"]]
    L, H = v["long"], v["high"]
    p["groove"] = v["wire"] / 2 + 0.1
    p["slot"] = 2 * v["wire"] + 0.3
    p["front"], p["lid"], p["slit"] = 0.0, (lambda x: 1e9), None
    mid = lambda u: size_at(p, u * L)[0]
    if "tie" in k:                                   # 背中に糸を結ぶ
        x = k["tie"] * L
        top = size_at(p, x)
        p["path"] = [(x, top[0] + top[1] + 5), (x + 0.02 * L, top[0] + 0.1 * H)] + [(u * L, mid(u)) for u in ((0.45, 0.65, 0.85, 1.0) if k.get("bend") else (0.45,))] + [(L + 6, mid(1) + (6 / (0.15 * L) * (mid(1) - mid(0.85))))]
    else:                                            # 鼻の先に糸を結ぶ
        z, lift = k.get("nose", 0.0) * H, k.get("lift", 0.2) * H          # おもりを低く入れるため、途中を持ち上げる
        a, b, c, d = k.get("rise", (0.08, 0.24, 0.72, 0.92))
        p["path"] = [(-12, z), (a * L, z), (b * L, lift), (c * L, lift), (d * L, 0), (L + 12, 0)] if lift else [(-12, 0), (L + 12, 0)]

    def wire_z(x):
        for (ax, az), (bx, bz) in zip(p["path"], p["path"][1:]):
            if ax <= x <= bx and bx > ax:
                return az + (bz - az) * (x - ax) / (bx - ax)
        return mid(x / L)
    p["wire_z"] = wire_z
    p["hangers"] = [u * L for u in k["belly"][max(v["hooks"], 0)]]
    style = k.get("style")
    if style == "cup":                               # 口のくぼみ
        _m, up, down, half = size_at(p, 0)
        p["cup"] = max(min(up, down, half) - 0.9, 1.0)
        p["front"] = 0.55 * p["cup"]
    elif style == "mouth":                           # 上あごの切れこみ
        floor, back, far = p["path"][0][1] + p["groove"] + 1.2, 0.15 * L, 0.20 * L
        p["mouth"] = [(-3, floor), (back, floor), (far, H), (-3, H)]
        p["lid"] = lambda x: 1e9 if x > far + 1 else floor
    elif style == "wings":                           # 羽を差す溝
        up = size_at(p, 0.34 * L)[1]
        thick = 1.2
        p["slit"] = (0.24 * L, 0.46 * L, min(p["groove"] + 0.9 + thick / 2, up - thick), thick)
    # おもりと、合わせ目のピン
    p["balls"], p["pins"] = [], []
    if v["make"] != WHOLE:
        for _i in range(v["count"]):
            b = place(p, k["weight"] * L, v["ball"] / 2 + 0.1, p["balls"])
            if b is None:
                break
            p["balls"].append(b)
        used = list(p["balls"])
        for u in (0.2, 0.75):
            q = place(p, u * L, PIN / 2 + 0.1, used, 1.2 + 1.5, False)
            if q and abs(q[0] - u * L) < 0.25 * L:
                p["pins"].append(q)
                used.append(q)
    # 体積と重さ
    n = 60
    step, rings = L / n, [ring_at(p, L * (i + 0.5) / n) for i in range(n)]
    areas = [area(r) for r in rings]
    p["volume"] = sum(areas) * step
    around = [sum(math.dist(a, b) for a, b in zip(r, r[1:] + r[:1])) for r in rings]
    cm = 1e-3
    shell = [min(a, v["skin"] * c + (0 if v["make"] == WHOLE else 2 * v["skin"] * (max(z for _y, z in r) - min(z for _y, z in r)))) for a, c, r in zip(areas, around, rings)]
    solid = [s + v["fill"] / 100 * (a - s) for a, s in zip(areas, shell)]
    parts = [(solid[i] * step * cm * PLASTICS[v["plastic"]], L * (i + 0.5) / n) for i in range(n)]
    shot = math.pi / 6 * v["ball"] ** 3 * cm
    pocket = shot * (v["fill"] / 100) * PLASTICS[v["plastic"]]
    parts += [(shot * METALS[v["metal"]] - pocket, b[0]) for b in p["balls"]]
    if v["make"] != WHOLE:
        parts.append((L * 1.25 * math.pi / 4 * v["wire"] ** 2 * cm * 7.85, L / 2))
    spots = p["hangers"] + [L]
    parts += [(v["tackle"] / len(spots), x) for x in spots]
    p["weight"] = sum(w for w, _x in parts)
    p["lift"] = (p["volume"] * cm + v["tackle"] / 7.85) * WATERS[v["water"]]
    p["heavy"] = sum(w * x for w, x in parts) / p["weight"]
    p["middle"] = sum(a * L * (i + 0.5) / n for i, a in enumerate(areas)) / sum(areas)
    return p


# ---------------------------------------------------------------- 立体
def rod(a, b, r):
    """xz の面の上の2点をつなぐ丸棒"""
    d = vec(b[0] - a[0], 0, b[1] - a[1])
    return Part.makeCylinder(r, d.Length, vec(a[0], 0, a[1]), d)


def spin(points):
    """(x, 半径) の輪郭を、x の軸で回した形"""
    ring = [vec(x, 0, r) for x, r in points]
    return Part.Face(Part.makePolygon(ring + ring[:1])).revolve(vec(0, 0, 0), vec(1, 0, 0), 360)


def dish(rim, deep, thick, n=10):
    """浅い皿。底の外側が x = 0、ふちは x の負の側"""
    big = (rim * rim + deep * deep) / (2 * deep)
    far = math.asin(min(rim / big, 1.0))
    small = big - thick
    far2 = math.acos(max((big - deep) / small, -1.0)) if small > big - deep else far
    out = [(-big + big * math.cos(far * i / n), big * math.sin(far * i / n)) for i in range(n + 1)]
    back = [(-big + small * math.cos(far2 * i / n), small * math.sin(far2 * i / n)) for i in range(n, -1, -1)]
    return spin(out + back)


def inner_tools(p):
    """体から引く形: 溝・おもりの部屋・ピンの穴・目のくぼみ・口"""
    L, H, tools = p["long"], p["high"], []
    if p["make"] == WHOLE:                           # ヒートンの下穴
        r, path = max(0.42 * p["wire"], 0.4), p["path"]
        if "tie" in p["type"]:
            (ax, az), (bx, bz) = path[0], path[1]
            tools.append(rod((ax, az), (bx, bz), r))
        else:
            tools.append(rod((-12, path[0][1]), (p["front"] + 10, path[0][1]), r))
        end = size_at(p, L)[0]
        tools.append(rod((L + 5, end), (L - 10, size_at(p, L - 10)[0]), r))
        for x in p["hangers"]:
            mid, up, down, _h = size_at(p, x)
            tools.append(rod((x, mid - down - 2), (x, mid - down + min(8.0, 0.7 * (up + down))), r))
    else:
        g = p["groove"]
        for a, b in zip(p["path"], p["path"][1:]):
            tools.append(rod(a, b, g))
        tools += [Part.makeSphere(g * 1.01, vec(x, 0, z)) for x, z in p["path"][1:-1]]
        for x in p["hangers"]:
            mid, _up, down, _h = size_at(p, x)
            low = mid - down - 2
            tools.append(Part.makeBox(p["slot"], 2 * g, p["wire_z"](x) - low, vec(x - p["slot"] / 2, -g, low)))
        tools += [Part.makeSphere(r, vec(x, 0, z)) for x, z, r in p["balls"]]
        for x, z, r in p["pins"]:
            deep = min(3.5, side_at(p, x, z) - WALL)
            tools.append(Part.makeCylinder(r, 2 * deep, vec(x, -deep, z), vec(0, 1, 0)))
    if p["eye"] > 0:
        x, z = eye_spot(p)
        y = side_at(p, x, z)
        for s in (-1, 1):
            tools.append(Part.makeCylinder(p["eye"] / 2, p["wide"], vec(x, s * (y - 0.6), z), vec(0, s, 0)))
    style = p["type"].get("style")
    if style == "cup":
        a, h = p["cup"], p["front"]
        big = (a * a + h * h) / (2 * h)
        tools.append(Part.makeSphere(big, vec(h - big, 0, 0)))
    elif style == "mouth":
        ring = [vec(x, -p["wide"], z) for x, z in p["mouth"]]
        tools.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, 2 * p["wide"], 0)))
    if p["slit"]:
        a, b, z, thick = p["slit"]
        tools.append(Part.makeBox(b - a + 0.3, 2 * p["wide"], thick + 0.2, vec(a - 0.15, -p["wide"], z - thick / 2 - 0.1)))
    return tools


def eye_spot(p):
    x = p["type"].get("eye", 0.14) * p["long"]
    mid, up, _down, _half = size_at(p, x)
    return x, mid + p["type"].get("eye_up", 0.25) * up


def propeller(p):
    """2枚羽根。平らな面が下になる向き（軸は z）"""
    far, wide, thick = p["prop"], 0.42 * p["prop"], 1.2
    hole = p["wire"] / 2 + 0.3
    hub, tall = hole + 1.3, (wide + thick) * math.sin(math.pi / 4)
    blades = []
    for turn in (0, 180):
        points = [(0.3 * hole + 0.4, -0.3 * wide), (0.6 * far, -wide / 2), (0.92 * far, -0.36 * wide), (far, 0), (0.92 * far, 0.36 * wide), (0.6 * far, wide / 2), (0.3 * hole + 0.4, 0.3 * wide)]
        b = Kit.plate(points, thick, -thick / 2)
        b.rotate(vec(0, 0, 0), vec(1, 0, 0), 45)
        b.rotate(vec(0, 0, 0), vec(0, 0, 1), turn)
        blades.append(b.translated(vec(0, 0, tall / 2)))
    body = Kit.join(Part.makeCylinder(hub, tall, vec(0, 0, 0)), blades)
    return Kit.carve(body, [Part.makeCylinder(hole, tall + 4, vec(0, 0, -2))]), tall


def wing(p, side):
    a, b, _z, thick = p["slit"]
    L, root = p["long"], side_at(p, (a + b) / 2, p["slit"][2])
    points = [(a, 0.25), (b, 0.25), (b, root), (0.62 * L, root + 1.0), (1.05 * L, root + 0.20 * L), (1.12 * L, root + 0.32 * L), (1.05 * L, root + 0.42 * L), (0.80 * L, root + 0.44 * L), (0.5 * L, root + 0.30 * L), (a, root + 0.6)]
    points = [(x, side * y) for x, y in points]
    return Kit.plate(points if side > 0 else points[::-1], thick)


def extras(p):
    """別に印刷する部品 [(名前, 表示名, 印刷する向きの形, 組み立てた所の形, 色)]"""
    style, L, out = p["type"].get("style"), p["long"], []
    if style == "props":
        shape, tall = propeller(p)
        for name, label, x in (("FrontProp", t("前のプロペラ", "Front propeller"), -tall - 0.8), ("RearProp", t("後ろのプロペラ", "Rear propeller"), L + 0.8)):
            shown = shape.copy()
            shown.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)
            out.append((name, label, shape, shown.translated(vec(x, 0, p["wire_z"](max(min(x, L), 0)))), METAL))
    elif style == "bowl":
        rim, thick = p["bowl"], 1.6
        cup = dish(rim, 0.45 * rim, thick).translated(vec(-1.5, 0, 0))
        half = 0.72 * rim
        cup = cup.common(Part.makeBox(rim + 5, 4 * rim, 2 * half, vec(-rim - 4, -2 * rim, -half)))
        _m, up, down, side = size_at(p, 0)
        cup = Kit.join(cup, [Part.makeCylinder(0.8 * min(up, down, side), 1.5 + 0.6 * thick, vec(-1.5 - 0.6 * thick, 0, 0), vec(1, 0, 0))])
        cup = Kit.carve(cup, [Part.makeCylinder(p["groove"] + 0.1, 3 * rim, vec(-2.5 * rim, 0, 0), vec(1, 0, 0))])
        flat = cup.copy()
        flat.rotate(vec(0, 0, 0), vec(0, 1, 0), -90) # ふちを下にして印刷する
        out.append(("Cup", t("大きなカップ", "Large cup"), flat, cup, METAL))
    elif style == "wings":
        z, thick = p["slit"][2], p["slit"][3]
        for name, label, s in (("LeftWing", t("左の羽", "Left wing"), 1), ("RightWing", t("右の羽", "Right wing"), -1)):
            w = wing(p, s)
            out.append((name, label, w, w.translated(vec(0, 0, z - thick / 2)), (0.93, 0.93, 0.88)))
    elif style == "blade":
        long, wide = p["blade"], 0.55 * p["blade"]
        n = 40
        outline = [(long / 2 * math.cos(2 * math.pi * i / n), wide / 2 * (1 - 0.22 * math.cos(2 * math.pi * i / n)) * math.sin(2 * math.pi * i / n)) for i in range(n)]
        rim = 0.62 * long
        bowl = dish(rim, 0.16 * long, 1.0)
        bowl.rotate(vec(0, 0, 0), vec(0, 1, 0), -90) # 底が上になる
        made = bowl.common(Kit.plate(outline, 2 * long, -long))
        made = Kit.carve(made, [Part.makeCylinder(0.9, 2 * long, vec(-long / 2 + 2.3, 0, -long))])
        made = made.translated(vec(0, 0, -made.BoundBox.ZMin))
        shown = made.copy()
        out.append(("Blade", t("回るブレード", "Spinning blade"), made, shown.translated(vec(L + long / 2 + 7, 0, size_at(p, L)[0] - 1)), METAL))
    return out


def build(p, name, step=None):
    """[(名前, 表示名, 形, 色), ...]"""
    color, L = p["type"]["color"], p["long"]
    full = solid_body(p)
    if step:
        step(30)
    if p["type"].get("style") not in ("cup", "bowl", "props"):          # 両端の角を丸める
        size = min(size_at(p, 0)[1:] + size_at(p, L)[1:])
        ends = [e for e in full.Edges if e.BoundBox.XLength < 1e-3]
        full = Kit.soften(full, ends, 0.5 * size)
    tools = inner_tools(p)
    add = extras(p)
    if step:
        step(50)
    if p["make"] == WHOLE:
        out = [(name, t("ルアーの体", "Lure body"), Kit.carve(full, tools), color)]
        z = min(size_at(p, L * i / 20)[0] - size_at(p, L * i / 20)[2] for i in range(21))
        out[0] = out[0][:2] + (out[0][2].translated(vec(0, 0, -z)), color)
        y = -p["wide"] / 2 - 6
    else:
        big = 3 * p["high"] + 40
        half = full.common(Part.makeBox(L + 80, p["wide"] + 20, 2 * big, vec(-40, 0, -big)))
        half = Kit.carve(half, tools)
        if step:
            step(75)
        other = half.mirror(vec(0, 0, 0), vec(0, 1, 0))
        left, right = t("左半分", "Left half"), t("右半分", "Right half")
        if p["make"] == SHOW:
            out = [(name + "_Left", left, half, color), (name + "_Right", right, other, tuple(0.82 * c for c in color))]
            return out + [(n, label, shown, c) for n, label, _flat, shown, c in add]
        half.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)  # 合わせ目を下にして並べる
        other.rotate(vec(0, 0, 0), vec(1, 0, 0), -90)
        high = max(size_at(p, L * i / 20)[0] + size_at(p, L * i / 20)[1] for i in range(21))
        low = min(size_at(p, L * i / 20)[0] - size_at(p, L * i / 20)[2] for i in range(21))
        out = [(name + "_Left", left, half.translated(vec(0, high + 3, 0)), color), (name + "_Right", right, other.translated(vec(0, low * 1.0 - 3 - high - low, 0)), tuple(0.82 * c for c in color))]
        y = -3 - high + low - 5
    x = 0.0
    for n, label, flat, _shown, c in add:
        b = flat.BoundBox
        out.append((n, label, flat.translated(vec(x - b.XMin, y - b.YMax, -b.ZMin)), c))
        x += b.XLength + 5
    return out


# ---------------------------------------------------------------- 画面
class LureDialog(Kit.KitDialog):
    """種類の表（KINDS）と、はじめの値だけを道具ごとに変える"""

    PICTURE = (440, 300)
    KINDS = ()
    TITLE = ("", "")
    FILL = 15

    def __init__(self, parent=None):
        super(LureDialog, self).__init__(t(*self.TITLE), parent)
        first = self.KINDS[0]
        self.combo_kind = self.combo(t("種類:", "Type:"), [t(*k["name"]) for k in self.KINDS])
        self.combo_make = self.combo(t("作り方:", "How to make it:"), [t("左右に割って印刷（ワイヤーとおもりを入れる）", "Two halves (wire and weights inside)"), t("組み立てた姿を見る", "Show it assembled"), t("一体で印刷（ヒートンをねじ込む・おもりなし）", "One piece (screw eyes, no weights)")])
        self.spin_long = self.spin(t("長さ:", "Length:"), first["size"][0], 25, 250, 1)
        self.spin_high = self.spin(t("高さ:", "Height:"), first["size"][1], 8, 90, 0.5)
        self.spin_wide = self.spin(t("幅:", "Width:"), first["size"][2], 7, 90, 0.5)
        self.combo_hooks = self.combo(t("腹のフック:", "Belly hooks:"), [t("なし", "None"), t("1つ", "One"), t("2つ", "Two")], first["hooks"])
        self.spin_wire = self.spin(t("ワイヤー（ヒートン）の太さ:", "Wire (or screw eye) diameter:"), 1.0, 0.6, 2.5, 0.1)
        self.spin_eye = self.spin(t("目のシールの直径（0でなし）:", "Eye sticker diameter (0 = none):"), 4, 0, 20, 0.5)
        self.heading(t("おもり（丸い玉）", "Weights (balls)"))
        self.combo_metal = self.combo(t("おもりの材料:", "Weight material:"), [t("鉛", "Lead"), t("鉄", "Steel"), t("タングステン", "Tungsten")])
        self.spin_ball = self.spin(t("玉の直径:", "Ball diameter:"), first["ball"], 2, 20, 0.5)
        self.spin_count = self.whole(t("玉の数:", "Number of balls:"), first["count"], 0, 8)
        self.heading(t("浮き沈みの計算", "Buoyancy"))
        self.combo_plastic = self.combo(t("印刷の材料:", "Printing material:"), ["PLA", "PETG", "ABS / ASA"], 1)
        self.spin_skin = self.spin(t("外側の壁の厚さ（印刷の設定）:", "Wall thickness (slicer setting):"), 0.8, 0.4, 3, 0.1)
        self.spin_fill = self.whole(t("中身の詰まり具合（印刷の設定）:", "Infill (slicer setting):"), self.FILL, 0, 100, " %")
        self.spin_tackle = self.spin(t("フックとリングの重さ:", "Weight of hooks and rings:"), first["tackle"], 0, 50, 0.1, " g")
        self.combo_water = self.combo(t("水:", "Water:"), [t("淡水", "Fresh water"), t("海水", "Salt water")])
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.start()

    def pick_kind(self, *_args):
        k = self.KINDS[self.combo_kind.currentIndex()]
        self._ready = False
        for box, value in ((self.spin_long, k["size"][0]), (self.spin_high, k["size"][1]), (self.spin_wide, k["size"][2]), (self.spin_ball, k["ball"]), (self.spin_count, k["count"]), (self.spin_tackle, k["tackle"]), (self.spin_eye, k.get("seal", 4))):
            box.setValue(value)
        self.combo_hooks.setCurrentIndex(k["hooks"])
        self._ready = True
        self.refresh()

    def values(self):
        v = {"kind": self.combo_kind.currentIndex(), "make": self.combo_make.currentIndex(), "long": self.spin_long.value(), "high": self.spin_high.value(), "wide": self.spin_wide.value(), "hooks": self.combo_hooks.currentIndex(),
             "wire": self.spin_wire.value(), "eye": self.spin_eye.value(), "metal": self.combo_metal.currentIndex(), "ball": self.spin_ball.value(), "count": self.spin_count.value(),
             "plastic": self.combo_plastic.currentIndex(), "skin": self.spin_skin.value(), "fill": self.spin_fill.value(), "tackle": self.spin_tackle.value(), "water": self.combo_water.currentIndex()}
        v["eye"] = min(v["eye"], 0.55 * v["high"])
        v["prop"] = max(0.62 * v["high"], 7.0)
        v["bowl"] = max(0.75 * v["wide"], 8.0)
        v["blade"] = max(0.55 * v["long"], 14.0)
        return v

    def plan(self):
        return plan(self.values(), self.KINDS)

    def status(self):
        v = self.values()
        for box in (self.combo_metal, self.spin_ball, self.spin_count):
            box.setEnabled(v["make"] != WHOLE)
        if v["high"] > 0.6 * v["long"] or v["wide"] > 0.6 * v["long"]:
            return [], [t("長さに比べて太すぎます。高さと幅は、長さの6割までにしてください。", "It is too fat for its length. Keep the height and width within 60% of the length.")], False
        p = plan(v, self.KINDS)
        k = p["type"]
        ratio = p["weight"] / p["lift"]
        if ratio < 0.97:
            state = t(f"浮きます（体の約{100 - 100 * ratio:.0f}％が水の上）", f"Floats (about {100 - 100 * ratio:.0f}% above the water)")
        elif ratio <= 1.03:
            state = t("水と同じくらいの重さで、止めるとただよいます", "Nearly neutral: it hangs in the water when stopped")
        else:
            state = t("沈みます", "Sinks")
        lean = (p["heavy"] - p["middle"]) / p["long"]
        pose = t("尾が下がります", "tail down") if lean > 0.03 else t("頭が下がります", "nose down") if lean < -0.03 else t("ほぼ水平です", "nearly level")
        lines = ["<b>" + t(f"重さ 約{p['weight']:.1f} g・浮力 約{p['lift']:.1f} g", f"Weight about {p['weight']:.1f} g, buoyancy about {p['lift']:.1f} g") + "</b>",
                 "<b>" + state + "</b> / " + t("水の中の姿勢:", "Posture in water:") + " " + pose, t(*k["action"])]
        notes = []
        if v["make"] != WHOLE:
            if len(p["balls"]) < v["count"]:
                notes.append("<b>" + t(f"この大きさでは、玉は{len(p['balls'])}個しか入りません。玉を小さくするか、体を大きくします。", f"Only {len(p['balls'])} balls fit at this size. Use smaller balls or a larger body.") + "</b>")
            if k["float"] and ratio >= 0.97:
                notes.append(t("この種類は浮かせて使います。玉を減らすか、中身の詰まり具合を下げてください。", "This type should float. Use fewer balls or less infill."))
            if not k["float"] and ratio <= 1.03 and not k.get("either"):
                notes.append(t("この種類は沈めて使います。玉を増やすか、中身の詰まり具合を上げてください。", "This type should sink. Use more balls or more infill."))
            notes.append(t("合わせ目を下にして印刷し、ワイヤーと玉を入れて、エポキシ接着剤で貼り合わせます。1.75 mm のフィラメントを短く切ると、位置決めのピンになります。", "Print the halves flat side down, put in the wire and balls, and glue them with epoxy. Short pieces of 1.75 mm filament work as alignment pins."))
        else:
            notes.append(t("ヒートンは接着剤をつけてねじ込みます。引く力の強い魚には、ワイヤーを通す作り方が安心です。", "Screw in the eyes with glue. For strong fish, the through-wire version is safer."))
        notes.append(t("重さは目安です。仕上げの前にお風呂などで浮き沈みを確かめ、ウレタンなどを塗って水が入らないようにします。", "The weight is an estimate. Test it in water before finishing, then coat it with urethane or similar to keep water out."))
        if "care" in k:
            notes.append(t(*k["care"]))
        return lines, notes, True

    def paint(self, painter, width, height):
        """横から見た姿と、中のおもり・ワイヤー"""
        p = self.plan()
        L, style = p["long"], p["type"].get("style")
        n = 60
        xs = [L * i / n for i in range(n + 1)]
        top = [(x, size_at(p, x)[0] + size_at(p, x)[1]) for x in xs]
        low = [(x, size_at(p, x)[0] - size_at(p, x)[2]) for x in xs]
        room = [(-0.16 * L, min(z for _x, z in low) - 7), ((1.45 if style == "blade" else 1.16) * L, max(z for _x, z in top) + 7)]
        if style == "bowl":
            room.append((0, -p["bowl"]))
        place_, _k = Kit.fit(room, width, height)
        if style == "mouth":
            _a, (back, floor), (far, up), _b = p["mouth"]
            top = [(x, min(z, floor) if x < back else min(z, floor + (x - back) / (far - back) * (up - floor))) for x, z in top]
        metal, line = (200, 205, 212), (40, 50, 65)
        color = tuple(int(255 * (0.55 + 0.45 * c)) for c in p["type"]["color"])
        if style == "blade":
            b = p["blade"]
            z = size_at(p, L)[0]
            Kit.polygon(painter, place_, [(L + 7 + b / 2 + b / 2 * math.cos(math.pi * i / 15), z + 0.27 * b * math.sin(math.pi * i / 15)) for i in range(30)], metal)
        Kit.polygon(painter, place_, top + low[::-1], color)
        if style == "cup":
            a = p["cup"]
            Kit.polygon(painter, place_, [(p["front"] * math.cos(math.pi / 2 * i / 8), a * math.sin(math.pi / 2 * i / 8)) for i in range(-8, 9)], (255, 255, 255))
        elif style == "bowl":
            r = 0.72 * p["bowl"]
            Kit.polygon(painter, place_, [(-1.5 - 0.45 * p["bowl"] * (i / 8) ** 2, r * i / 8) for i in range(-8, 9)] + [(-3.1 - 0.45 * p["bowl"] * (i / 8) ** 2, r * i / 8) for i in range(8, -9, -1)], metal)
        elif style == "props":
            for x in (-4, L + 4):
                Kit.polygon(painter, place_, [(x - 2, 0), (x - 2.6, p["prop"]), (x + 2.6, p["prop"]), (x + 2, 0), (x + 2.6, -p["prop"]), (x - 2.6, -p["prop"])], metal)
        elif style == "wings":
            a, b, z, thick = p["slit"]
            Kit.polygon(painter, place_, [(a, z - thick / 2), (1.1 * L, z - thick / 2), (1.1 * L, z + thick / 2), (a, z + thick / 2)], (240, 240, 228))
        if p["make"] == WHOLE:
            for x in p["hangers"]:
                mid, _u, down, _h = size_at(p, x)
                Kit.polyline(painter, place_, [(x, mid - down - 3), (x, mid - down + 6)], line, 2)
        else:
            Kit.polyline(painter, place_, [(min(max(x, -5), L + 5), z) for x, z in p["path"]], line, 2)
            for x in p["hangers"]:
                mid, _u, down, _h = size_at(p, x)
                Kit.polyline(painter, place_, [(x, p["wire_z"](x)), (x, mid - down - 3)], line, 2)
            for x, z, r in p["balls"]:
                Kit.polygon(painter, place_, Kit.circle(x, z, r, 24), (130, 138, 150))
            for x, z, r in p["pins"]:
                Kit.polygon(painter, place_, Kit.circle(x, z, r, 12), (255, 255, 255))
        if p["eye"] > 0:
            x, z = eye_spot(p)
            Kit.polygon(painter, place_, Kit.circle(x, z, p["eye"] / 2, 24), (255, 255, 255))
            Kit.polygon(painter, place_, Kit.circle(x, z, p["eye"] / 4, 16), (30, 35, 45))

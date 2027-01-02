# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Tableware/MakeSara.py
"""茶碗・鉢・お皿を作る。丸い器は断面を回し、花形と四角は、高さごとの輪郭をつなぐ"""
import math

import FreeCADGui
import Part

import Core.Cutlery as Cutlery
import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Core.Tidy import tidy

SOUP_BULGE = 1.0908
ROUND, FLOWER, RECT = range(3)
RICE, SOUP, SMALL, DEEP, KOBACHI, FLOWER_BOWL, SOY, SOY_SPLIT, DONBURI, RAMEN, MATCHA, TONSUI, SOBA, SQUARE, LONG = range(15)
HOT = (RICE, SOUP, DONBURI, RAMEN, MATCHA, TONSUI)
# 名前, 英語, 部品の名前, 高さ, 直径(幅), 肉厚, 高台の高さの割合, 高台の半径の割合, 外側の曲線の制御点, 口の厚みの割合, 口の丸みの高さの割合, 輪郭, 色
# 制御点は (最大半径に対する割合, 高台の上から口までの割合)。None の4種類は、poles() の中で決める
TYPES = (("ご飯の茶碗", "Rice bowl", "Rice_Bowl", 60, 115, 3.0, 0.15, 0.35, None, 1.0, 0.4, ROUND, (0.95, 0.95, 0.90)),
         ("みそ汁の茶碗", "Soup bowl", "Soup_Bowl", 70, 110, 3.5, 0.15, 0.40, None, 1.0, 0.4, ROUND, (0.40, 0.20, 0.10)),
         ("小皿", "Small plate", "Small_Plate", 20, 120, 3.0, 0.15, 0.45, None, 0.5, 0.25, ROUND, (0.92, 0.95, 0.98)),
         ("深い皿", "Deep plate", "Deep_Plate", 45, 200, 4.0, 0.10, 0.50, None, 0.6, 0.3, ROUND, (0.98, 0.98, 0.98)),
         ("小鉢", "Small bowl (kobachi)", "Kobachi", 50, 112, 3.0, 0.12, 0.42, ((0.82, 0.04), (1.00, 0.42), (1.00, 1.0)), 0.9, 0.36, ROUND, (0.42, 0.55, 0.62)),
         ("花形の小鉢", "Flower bowl", "Flower_Bowl", 48, 120, 3.0, 0.12, 0.42, ((0.72, 0.08), (0.92, 0.45), (1.00, 1.0)), 0.9, 0.0, FLOWER, (0.95, 0.80, 0.82)),
         ("醤油皿", "Soy sauce dish", "Soy_Dish", 20, 90, 2.4, 0.15, 0.50, ((0.84, 0.10), (0.97, 0.45), (1.00, 1.0)), 0.8, 0.32, ROUND, (0.30, 0.42, 0.62)),
         ("醤油皿（仕切り付き）", "Divided soy sauce dish", "Soy_Dish_Divided", 22, 100, 2.4, 0.14, 0.55, ((0.86, 0.10), (0.98, 0.45), (1.00, 1.0)), 0.8, 0.32, ROUND, (0.30, 0.42, 0.62)),
         ("どんぶり", "Donburi bowl", "Donburi", 82, 155, 3.6, 0.12, 0.42, ((0.76, 0.08), (1.00, 0.48), (1.00, 1.0)), 0.9, 0.36, ROUND, (0.25, 0.30, 0.42)),
         ("ラーメン鉢", "Ramen bowl", "Ramen_Bowl", 85, 205, 4.0, 0.12, 0.38, ((0.60, 0.06), (0.86, 0.50), (1.00, 1.0)), 0.9, 0.36, ROUND, (0.78, 0.20, 0.16)),
         ("抹茶碗", "Matcha bowl", "Matcha_Bowl", 76, 122, 4.0, 0.10, 0.40, ((0.98, 0.00), (1.00, 0.35), (0.97, 1.0)), 0.8, 0.32, ROUND, (0.24, 0.24, 0.22)),
         ("とんすい（持ち手付きの小鉢）", "Tonsui (small bowl with a handle)", "Tonsui", 50, 118, 3.2, 0.12, 0.44, ((0.84, 0.06), (1.00, 0.45), (1.00, 1.0)), 0.9, 0.36, ROUND, (0.50, 0.60, 0.50)),
         ("そばちょこ", "Soba cup", "Soba_Cup", 62, 82, 3.0, 0.08, 0.70, ((0.84, 0.15), (0.91, 0.55), (1.00, 1.0)), 0.8, 0.32, ROUND, (0.94, 0.95, 0.97)),
         ("四角い皿", "Square plate", "Square_Plate", 24, 150, 3.2, 0.16, 0.70, ((0.90, 0.10), (0.97, 0.45), (1.00, 1.0)), 0.9, 0.0, RECT, (0.28, 0.32, 0.34)),
         ("長い角皿（焼き魚など）", "Long plate (for grilled fish)", "Long_Plate", 24, 220, 3.2, 0.16, 0.80, ((0.93, 0.10), (0.98, 0.45), (1.00, 1.0)), 0.9, 0.0, RECT, (0.36, 0.46, 0.50)))


def bezier(points, u):
    """制御点から、曲線の上の点と、進む向き"""
    row, last = [tuple(p) for p in points], None
    while len(row) > 1:
        last = row
        row = [(a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u) for a, b in zip(row, row[1:])]
    return row[0], (last[1][0] - last[0][0], last[1][1] - last[0][1])


def poles(kind, R, h, low, foot):
    """外側の曲線の制御点（高台の上から口まで）"""
    if kind == RICE:
        rest = [(foot + (R - foot) * 0.4, low + (h - low) * 0.3), (R * 0.98, h * 0.7), (R, h)]
    elif kind == SOUP:                               # 曲線は制御点まで届かないので、いちばん張り出す所が最大外径になる位置へ置く
        rest = [(R * 0.9, low + (h - low) * 0.4), (R * SOUP_BULGE, h * 0.8), (R * 0.96, h)]
    elif kind == SMALL:
        rest = [(foot + (R - foot) * 0.5, low + (h - low) * 0.2), (R, h)]
    elif kind == DEEP:
        rest = [(foot + (R - foot) * 0.2, low + (h - low) * 0.1), (R * 0.8, low + (h - low) * 0.4), (R, h)]
    else:
        k = 1.0
        for _ in range(8):                           # いちばん張り出す所が、最大外径になるまで広げる
            rest = [(R * a * k, low + (h - low) * b) for a, b in TYPES[kind][8]]
            far = max(bezier([(foot, low)] + rest, i / 60)[0][0] for i in range(61))
            k *= R / far
    return [(foot, low)] + rest


def max_wall(kind, h, d):
    """断面が裏返らない、最大の肉厚"""
    low, foot = h * TYPES[kind][6], d / 2 * TYPES[kind][7]
    return max(0.5, round(min(20.0, d * 0.275, max(0.8, foot - 1.0), max(0.8, (h - low) * 0.65)), 1))


def plan(v):
    """断面の寸法と、外側・内側の曲線を決める"""
    p, row = dict(v), TYPES[v["kind"]]
    kind, R, wall = v["kind"], v["d"] / 2, v["wall"]
    p["limit"], p["form"] = max_wall(kind, v["h"], min(v["d"], v["deep"]) if kind == LONG else v["d"]), row[11]
    wall = p["wall"] = min(wall, p["limit"])
    p["rim"] = h = v["h"] - wall * row[10]           # 口の丸みの頂点を「全体の高さ」に合わせる
    p["lip"], low = wall * row[9], h * row[6]
    foot = R * row[7]
    p["short"] = v["deep"] / 2 if kind == LONG else R
    if kind == LONG:                                 # 短い側でも、底が残るようにする
        foot = R - min(R - foot, 0.45 * p["short"])
    p["curve"] = poles(kind, R, h, low, foot)
    p["low"], p["foot"] = min(low, max(0.5, v["h"] * 0.4)), foot
    p["floor"] = floor = min(v["h"] - 0.5, p["low"] + wall)
    p["foot_in"] = max(0.5, min(foot - wall, R * 0.7)) if p["form"] == ROUND else foot - wall
    outer = [bezier(p["curve"], i / 80) for i in range(81)]
    p["outer"] = [q for q, _d in outer]
    # 内側は、外側の曲線を肉厚ぶんずらして作り、底は平らにする。口の厚みから壁の肉厚へは、上の 1/4 でなめらかに移す
    top = (max(0.8, p["outer"][-1][0] - p["lip"]), h)
    step, inner, prev = (h - floor) * 0.12, [top], top
    for i in range(81):
        (x, z), (dx, dz) = outer[80 - i]
        size = max(math.hypot(dx, dz), 1e-9)
        here = p["lip"] + (wall - p["lip"]) * min(1.0, i / 20)
        q = (max(0.6, x - here * dz / size), z + here * dx / size)
        if q[1] <= floor:
            f = (prev[1] - floor) / max(1e-9, prev[1] - q[1])
            prev = (prev[0] + (q[0] - prev[0]) * f, floor)
            break
        prev = q
        if floor + step * (0.5 if kind <= DEEP else 0.08) < q[1] < h - step * 0.5 and math.dist(q, inner[-1]) > step:
            inner.append(q)
    if kind > DEEP and len(inner) > 2 and math.dist(inner[-1], prev) < 0.5 * step:
        inner.pop()                                  # 底の角のすぐ近くに点があると、曲線が乱れる
    p["inner"] = inner + [(prev[0], floor)]
    # 満水の量（内側の輪郭の面積を、高さの方向に足す）
    rows = p["inner"]
    p["water"] = sum((spread(p, a[0]) + spread(p, b[0])) / 2 * (a[1] - b[1]) for a, b in zip(rows, rows[1:])) / 1000
    return p


# ---------------------------------------------------------------- 上から見た輪郭
def outline(p, r):
    """上から見た輪郭の点。r は、中心から右の端までの長さ（花形は平均の半径）"""
    if p["form"] == FLOWER:
        n = p["petals"]
        wave = 0.045 * max((r / (p["d"] / 2) - 0.45) / 0.55, 0.0) ** 1.3       # 口で波がいちばん大きく、そこが最大外径になる
        return [(r / 1.045 * (1 + wave * math.cos(n * a)) * math.cos(a), r / 1.045 * (1 + wave * math.cos(n * a)) * math.sin(a)) for a in [2 * math.pi * i / (8 * n) for i in range(8 * n)]]
    if p["form"] == RECT:                            # 角を丸めた四角。点は、まわりに同じ間かくで置く
        a, b, k = r, p["short"] - (p["d"] / 2 - r), 2 / 6.0
        raw = [(a * math.copysign(abs(math.cos(s)) ** k, math.cos(s)), b * math.copysign(abs(math.sin(s)) ** k, math.sin(s))) for s in [2 * math.pi * i / 1440 for i in range(1441)]]
        long = [0.0]
        for q, w in zip(raw, raw[1:]):
            long.append(long[-1] + math.dist(q, w))
        out, i, n = [], 0, 72
        for j in range(n):
            want = long[-1] * j / n
            while long[i + 1] < want:
                i += 1
            f = (want - long[i]) / max(long[i + 1] - long[i], 1e-9)
            out.append((raw[i][0] + (raw[i + 1][0] - raw[i][0]) * f, raw[i][1] + (raw[i + 1][1] - raw[i][1]) * f))
        return out
    return Kit.circle(0, 0, r, 72)


def spread(p, r):
    """上から見た輪郭の面積"""
    if p["form"] == ROUND:
        return math.pi * r * r
    ring = outline(p, r)
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2


# ---------------------------------------------------------------- 立体
def round_body(p):
    """断面を1回転させた器"""
    def _curve(points, through):
        c = Part.BSplineCurve()
        if through:
            c.interpolate([vec(x, 0, z) for x, z in points])
        else:
            c.buildFromPoles([vec(x, 0, z) for x, z in points])
        return c.toShape()
    low, foot, near = p["low"], p["foot"], p["foot_in"]
    if p["flat"]:
        under = [(0, 0), (foot, 0), (foot, low)]
    else:
        under = [(0, low), (near, low), (near, 0), (foot, 0), (foot, low)]
    out, top, end = p["outer"][-1], p["inner"][0], p["inner"][-1]
    edges = [Part.makeLine(vec(a[0], 0, a[1]), vec(b[0], 0, b[1])) for a, b in zip(under, under[1:])]
    edges += [_curve(p["curve"], False), Part.Arc(vec(out[0], 0, out[1]), vec((out[0] + top[0]) / 2, 0, p["h"]), vec(top[0], 0, top[1])).toShape(), _curve(p["inner"], True),
              Part.makeLine(vec(end[0], 0, end[1]), vec(0, 0, end[1])), Part.makeLine(vec(0, 0, end[1]), vec(0, 0, under[0][1]))]
    return tidy(Part.Face(Part.Wire(edges)).revolve(vec(0, 0, 0), vec(0, 0, 1), 360))


def shaped_body(p):
    """花形・四角の器。外側の形から、内側の形をくり抜く"""
    def _rings(rows):
        return [[vec(x, y, z) for x, y in outline(p, r)] for r, z in rows]

    def _stack(rows):
        want = sum((spread(p, a[0]) + spread(p, b[0])) / 2 * (b[1] - a[1]) for a, b in zip(rows, rows[1:]))
        return Kit.skin(_rings(rows), want)
    outer = [p["outer"][i] for i in (0, 8, 16, 24, 32, 40, 48, 56, 64, 72, 80)]
    outer = [outer[0]] + [q for a, q in zip(outer, outer[1:]) if q[1] - a[1] > 0.05]
    inner = p["inner"][::-1]
    (x0, z0), (x1, z1) = inner[-2:]
    inner.append((x1 + (x1 - x0) / max(z1 - z0, 0.1) * 3.0, z1 + 3.0))     # 口より上まで抜く
    body = Kit.carve(_stack(outer), [_stack(inner)])
    edges = [e for e in body.Edges if e.BoundBox.ZMin > p["rim"] - 0.05]
    body = Kit.soften(body, edges, 0.42 * p["lip"])
    r, up = p["foot"] * 0.97, p["low"] + 0.5 * p["wall"]
    foot = Kit.plate(outline(p, r), up)
    if not p["flat"]:
        foot = Kit.carve(foot, [Kit.plate(outline(p, r - 1.3 * p["wall"]), p["low"] + 1, -1)])
    return Kit.join(body, [foot])


def middle(p, z):
    """高さ z での、壁の厚みのまん中の半径"""
    def _at(rows):
        for a, b in zip(rows, rows[1:]):
            lo, hi = sorted((a, b), key=lambda q: q[1])
            if lo[1] <= z <= hi[1]:
                return lo[0] + (hi[0] - lo[0]) * (z - lo[1]) / max(hi[1] - lo[1], 1e-9)
        return rows[0][0] if abs(rows[0][1] - z) < abs(rows[-1][1] - z) else rows[-1][0]
    return (_at(p["outer"]) + _at(p["inner"])) / 2


def divider(p):
    """まん中の仕切り。両端と下は、壁と底の中で終わる"""
    thick, top = max(1.6, 0.8 * p["wall"]), p["floor"] + 0.72 * (p["rim"] - p["floor"])
    low = p["floor"] - 0.4 * p["wall"]
    zs = [p["floor"] + (top - p["floor"]) * i / 8 for i in range(9)]
    side = [(middle(p, z), z) for z in zs]
    near = min(side[0][0], p["inner"][-1][0])
    ring = [(near, low)] + side
    ring = ring + [(-x, z) for x, z in ring[::-1]]
    points = [vec(x, -thick / 2, z) for x, z in ring]
    return Part.Face(Part.makePolygon(points + points[:1])).extrude(vec(0, thick, 0))


def ear(p):
    """とんすいの持ち手。下は斜めに支える"""
    R, top = p["d"] / 2, p["rim"] - 0.6 * p["lip"]
    reach, edge = 0.17 * p["d"], max(3.0, p["wall"])
    low = max(top - edge - reach * 0.9, p["floor"] + 1)
    zs = [low + (top - low) * i / 8 for i in range(9)]
    ring = [(middle(p, z), z) for z in zs] + [(R + reach, top), (R + reach, top - edge)]
    points = [vec(x, 0, z) for x, z in ring]
    sector = Part.Face(Part.makePolygon(points + points[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 60)
    sector.rotate(vec(0, 0, 0), vec(0, 0, 1), -30)
    wide = 0.30 * p["d"]
    tongue = Kit.slab(0.3 * R, -wide / 2, 0.7 * R + reach - 0.3, wide, p["h"] + 2, 0.45 * wide).translated(vec(0, 0, -1))
    return sector.common(tongue)


def build(p, step=None):
    body = round_body(p) if p["form"] == ROUND else shaped_body(p)
    if step:
        step(70)
    if p["kind"] == SOY_SPLIT:
        body = Kit.join(body, [divider(p)])
    elif p["kind"] == TONSUI:
        body = Kit.join(body, [ear(p)])
    row = TYPES[p["kind"]]
    return [(row[2], t(row[0], row[1]), body, row[12])]


class SaraDialog(Kit.KitDialog):
    PICTURE = (420, 430)

    def __init__(self, parent=None):
        super(SaraDialog, self).__init__(t("茶碗・鉢・お皿の作成", "Bowls & Plates"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t(row[0], row[1]) for row in TYPES])
        self.spin_h = self.spin(t("全体の高さ:", "Overall height:"), 60, 5, 300, 1)
        self.spin_d = self.spin(t("直径・幅（いちばん広い所）:", "Diameter or width (widest part):"), 115, 20, 400, 1)
        self.spin_deep = self.spin(t("奥行き:", "Depth:"), 115, 20, 400, 1)
        self.spin_wall = self.spin(t("肉厚:", "Wall thickness:"), 3, 0.5, 20, 0.1)
        self.spin_petals = self.whole(t("花びらの数:", "Number of petals:"), 8, 5, 16)
        self.chk_flat = self.check(t("底を平らにふさぐ（支えを少なくして印刷できる）", "Solid flat base (needs fewer supports)"))
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.pick_kind()
        self.start()

    def pick_kind(self, *_args):
        """種類に合わせて、寸法の初めの値を入れる"""
        row = TYPES[self.combo_kind.currentIndex()]
        for box, value in ((self.spin_h, row[3]), (self.spin_d, row[4]), (self.spin_wall, row[5])):
            box.setValue(value)

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "h": self.spin_h.value(), "d": self.spin_d.value(), "deep": self.spin_deep.value(), "wall": self.spin_wall.value(), "petals": self.spin_petals.value(), "flat": self.chk_flat.isChecked()}

    def status(self):
        v = self.values()
        kind = v["kind"]
        self.spin_deep.setEnabled(kind == LONG)
        self.spin_petals.setEnabled(kind == FLOWER_BOWL)
        if kind == LONG and v["deep"] > v["d"]:
            return [], [t("奥行きは、幅と同じか、それより小さくしてください。", "The depth must not be larger than the width.")], False
        p = plan(v)
        size = f"{v['d']:g} × {v['deep']:g}" if kind == LONG else f"{v['d']:g} × {v['d']:g}" if kind == SQUARE else f"φ{v['d']:g}"
        lines = ["<b>" + t(TYPES[kind][0], TYPES[kind][1]) + f"  {size} × {v['h']:g} mm</b>", t(f"ふちまで入れて 約 {p['water']:.0f} mL", f"About {p['water']:.0f} mL when full to the brim")]
        notes = []
        if kind in (SOUP, MATCHA) and v["h"] < 0.09 * v["d"]:
            return lines, [t("直径のわりに低すぎます。高くするか、直径を小さくしてください。", "It is too low for its diameter. Make it taller or narrower.")], False
        if v["wall"] > p["limit"] + 1e-6:
            return lines, [t(f"この大きさでは、肉厚は {p['limit']:.1f} mm までです。", f"At this size, the wall can be up to {p['limit']:.1f} mm thick.")], False
        if v["wall"] < 1.2:
            notes.append(t("壁が薄く、割れたり水がしみ出したりしやすくなります。1.2 mm 以上が目安です。", "The wall is thin and may crack or leak. 1.2 mm or more is a good guide."))
        if kind in HOT:
            notes.append(t("PLA は約 60 °C でやわらかくなります。熱い物には、耐熱の材料を使ってください。", "PLA softens at about 60 °C. Use a heat-resistant material for hot food."))
        notes.append(Cutlery.food_note())
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        R, color = p["d"] / 2, tuple(int(150 + 90 * c) for c in TYPES[p["kind"]][12])
        reach = 0.17 * p["d"] if p["kind"] == TONSUI else 0.0
        half = p["short"]
        up = half + 0.12 * p["d"]                     # 上から見た絵の上に、断面を描く
        place, _k = Kit.fit([(-R, -half), (R + reach, up + p["h"])], width, height)

        def _side(points):
            return [(x, up + z) for x, z in points] + [(-x, up + z) for x, z in points[::-1]]
        under = [(p["foot"], 0)] if p["flat"] else [(p["foot_in"], p["low"]), (p["foot_in"], 0), (p["foot"], 0)]
        # 断面（切り口）
        cut = under + p["outer"] + [((p["outer"][-1][0] + p["inner"][0][0]) / 2, p["h"])] + p["inner"]
        Kit.polygon(painter, place, _side(p["inner"]), (246, 248, 250), (170, 178, 190))
        if p["kind"] == SOY_SPLIT:
            top = p["floor"] + 0.72 * (p["rim"] - p["floor"])
            wall = [q for q in p["inner"] if q[1] <= top]
            Kit.polygon(painter, place, _side([(middle(p, top), top)] + wall), (225, 230, 236), (120, 130, 145))
        if reach:
            top = p["rim"] - 0.6 * p["lip"]
            edge = max(3.0, p["wall"])
            low = max(top - edge - reach * 0.9, p["floor"] + 1)
            Kit.polygon(painter, place, [(middle(p, low), up + low), (middle(p, top), up + top), (R + reach, up + top), (R + reach, up + top - edge)], color)
        Kit.polygon(painter, place, _side(cut), color)
        # 上から見た形
        if reach:
            wide = 0.30 * p["d"]
            Kit.polygon(painter, place, [(0.6 * R, -wide / 2), (R + reach - 0.3 * wide, -wide / 2), (R + reach, -0.2 * wide), (R + reach, 0.2 * wide), (R + reach - 0.3 * wide, wide / 2), (0.6 * R, wide / 2)], color)
        Kit.polygon(painter, place, outline(p, p["outer"][-1][0]), color)
        Kit.polygon(painter, place, outline(p, p["inner"][0][0]), tuple(min(255, c + 12) for c in color))
        Kit.polygon(painter, place, outline(p, p["inner"][-1][0]), color, (150, 158, 170))
        if p["kind"] == SOY_SPLIT:
            x, y = p["inner"][0][0], max(1.6, 0.8 * p["wall"]) / 2
            Kit.polygon(painter, place, Kit.box(-x, -y, x, y), (225, 230, 236))


class Tool_MakeSara:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "sara.png"), "MenuText": "茶碗・鉢・お皿の作成",
                "ToolTip": "茶碗、小鉢、醤油皿、どんぶり、ラーメン鉢、抹茶碗、とんすい、そばちょこ、角皿など、15種類の器を作ります。入る量も分かります"}

    def Activated(self):
        dlg = SaraDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("茶碗・鉢・お皿の作成", "Bowls & Plates"), "SaraDesign", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeSara", Tool_MakeSara())

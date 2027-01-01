# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakePlanter.py
"""植木鉢を作る。丸・四角・六角・長いプランターに、水受け皿、スリット、底面給水、吊り下げ穴を付けられる

壁は、外の形から内側を一定の厚さだけ残してくり抜く。模様は外へ盛るか、内側を模様の谷に合わせるので、壁に穴はあかない
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

ROUND, RIBS, FACETS, TWIST, SQUARE, HEXAGON, LONG = range(7)
HOLES, SLITS, SELF_WATER, CLOSED = range(4)
SIZES = (3, 4, 5, 6, 7, 8, 9, 10)                    # 号。1号は約 3 cm
DEPTHS = (0.9, 0.5, 1.25)                            # 普通・浅鉢・深鉢の、直径に対する高さ
LIP = 3.0                                            # 縁の出っぱり
RAISE = 2.2                                          # 縦リブの出っぱり
GROOVE = 1.5                                         # 底の溝の深さ
SINK, AIR = 12.0, 6.0                                # 水のタンクに鉢が沈む深さ、水面と鉢の底のすき間
WET = 1.2                                            # 水を含んだ土 1 L の重さのめやす kg
TIERS = {FACETS: 4, TWIST: 12}
TURN = math.radians(60.0)                            # ねじり模様が下から上までに回る角度


# ---------------------------------------------------------------- 寸法を決める
def plan(v):
    p = dict(v)
    kind, tall, wide = v["kind"], v["tall"], v["wide"]
    p["lip"] = 0.0 if kind in TIERS else LIP
    p["band"] = min(18.0, max(8.0, tall * 0.12))
    a = wide / 2 - p["lip"]
    p["top"] = (v["long"] / 2 - p["lip"], a) if kind == LONG else (a, a)
    lean = a * (0.17 if kind in (SQUARE, LONG) else 0.24)
    p["low"] = tuple(x - lean for x in p["top"])
    p["corner"] = a * 0.22                                          # 四角い鉢の角の丸み
    p["count"] = min(v["count"], 24) if kind == FACETS else v["count"]
    if kind == RIBS:                                                # リブどうしが底でくっつかない本数
        p["count"] = min(p["count"], int(2 * math.pi * p["low"][0] / 7.0))
    p["bump"] = RAISE if kind == RIBS else 0.0
    p["base"] = v["wall"] + (GROOVE if v["drain"] in (HOLES, SLITS) else 0.0)
    p["inner"] = tuple(x - inset(p, p["base"]) for x in size(p, p["base"]))   # 底の内のり（半分）
    p["hole"] = min(v["hole"], min(p["inner"]) * 0.3)
    p["saucer"] = v["saucer"] and v["drain"] in (HOLES, SLITS)
    p["water"] = min(60.0, max(25.0, tall * 0.22))
    p["cup"] = min(22.0, max(9.0, min(p["inner"]) * 0.32))
    p["cups"] = cups(p) if v["drain"] == SELF_WATER else []
    p["holes"] = holes(p) if v["drain"] != CLOSED else []
    p["plate"] = min(30.0, max(12.0, tall * 0.13))                  # 皿の高さ
    if v["drain"] == SELF_WATER:
        p["lift"] = v["wall"] + p["water"] + AIR
    else:
        p["lift"] = 5.1 if p["saucer"] else 0.0
    p["soil"] = volume(p, p["base"], tall * 0.88)
    p["store"] = area(p, tuple(x + p["bump"] + 1.2 for x in size(p, SINK))) * p["water"] / 1e6
    return p


def size(p, z):
    """高さ z での外の大きさ（中心から面まで。丸と模様つきは半径）"""
    k = z / p["tall"]
    return tuple(a + (b - a) * k for a, b in zip(p["low"], p["top"]))


def inset(p, z):
    """外の大きさから内のりまでの差。角ばった模様は、面の中央が角より内側へ来るぶんも引く"""
    if p["kind"] not in TIERS:
        return p["wall"]
    step = TURN / TIERS[TWIST] if p["kind"] == TWIST else 0.0
    return p["wall"] + 0.2 + size(p, z)[0] * (1 - math.cos(math.pi / p["count"]) * math.cos(step / 2))


def area(p, half):
    a, b = half
    if p["kind"] in (SQUARE, LONG):
        return 4 * a * b - (4 - math.pi) * p["corner"] ** 2
    return 2 * math.sqrt(3) * a * a if p["kind"] == HEXAGON else math.pi * a * a


def volume(p, low, high, steps=20):
    """内側の体積 L"""
    total = 0.0
    for i in range(steps):
        z = low + (high - low) * (i + 0.5) / steps
        total += area(p, tuple(x - inset(p, z) for x in size(p, z))) * (high - low) / steps
    return total / 1e6


def cups(p):
    """底面給水の足を置く所"""
    n = max(1, round(p["low"][0] * 2 / 180)) if p["kind"] == LONG else 1
    return [((i - (n - 1) / 2) * 2 * p["inner"][0] / n, 0.0) for i in range(n)]


def holes(p):
    """水抜き穴の中心。底面給水では、足とぶつからない所だけにあける"""
    a, b = p["inner"]
    r = p["hole"] / 2
    if p["kind"] in (SQUARE, LONG):
        x, y = a - r - 7, b - r - 7
        nx, ny = max(1, int(2 * x / 42)) + 1, max(1, int(2 * y / 42)) + 1
        spots = [(x * (2 * i / (nx - 1) - 1), y * (2 * j / (ny - 1) - 1)) for i in range(nx) for j in range(ny)]
        if nx % 2 == 0 and ny % 2 == 0 and nx == ny:
            spots.append((0.0, 0.0))
    else:
        n = 4 if a < 40 else 6 if a < 70 else 8
        ring = (p["cup"] + 4 + a) / 2 if p["cups"] else a * 0.62
        spots = [(0.0, 0.0)] + [(ring * math.cos(2 * math.pi * i / n), ring * math.sin(2 * math.pi * i / n)) for i in range(n)]
    return [s for s in spots if all(math.dist(s, c) > p["cup"] + 4.5 + r for c in p["cups"])]


def sides(p, pitch, few=1):
    """側面の穴やスリットを置く所: (側面に沿った中心の x, y, 外を向く角度)"""
    if p["kind"] not in (SQUARE, LONG):
        n = 6 if p["kind"] == HEXAGON else 8
        turn = 30.0 if p["kind"] == HEXAGON else 0.0
        return [(0.0, 0.0, turn + 360.0 * i / n) for i in range(n)]
    out = []
    for along, angle in ((0, 90.0), (0, 270.0), (1, 0.0), (1, 180.0)):
        room = 2 * (p["low"][along] - p["corner"])
        n = max(few, round(room / pitch))
        for i in range(n):
            s = (i - (n - 1) / 2) * room / n
            out.append((s, 0.0, angle) if along == 0 else (0.0, s, angle))
    return out


# ---------------------------------------------------------------- 形を作る
def block(p, z0, half0, off0, z1, half1, off1):
    """鉢の形にそった立体。2つの高さでの大きさと、そこから外へ広げる長さで決める"""
    if p["kind"] in (SQUARE, LONG):
        wires = [Kit.rounded(0, 0, 2 * (h[0] + o), 2 * (h[1] + o), max(1.0, p["corner"] + o), z) for z, h, o in ((z0, half0, off0), (z1, half1, off1))]
        return Part.makeLoft(wires, True, True)
    a, b = half0[0] + off0, half1[0] + off1
    if p["kind"] == HEXAGON:
        wires = []
        for z, r in ((z0, a), (z1, b)):
            r /= math.cos(math.pi / 6)
            points = [vec(r * math.cos(math.pi * i / 3), r * math.sin(math.pi * i / 3), z) for i in range(6)]
            wires.append(Part.makePolygon(points + points[:1]))
        return Part.makeLoft(wires, True, True)
    if abs(a - b) < 1e-6:
        return Part.makeCylinder(a, z1 - z0, vec(0, 0, z0))
    return Part.makeCone(a, b, z1 - z0, vec(0, 0, z0))


def crystal(p):
    """三角の面を張り合わせた外の形（ダイヤ・ねじり）"""
    n, m = p["count"], TIERS[p["kind"]]
    pitch = 2 * math.pi / n
    step = pitch / 2 if p["kind"] == FACETS else TURN / m
    rings = []
    for k in range(m + 1):
        z = p["tall"] * k / m
        r = size(p, z)[0]
        turn = step * (k % 2 if p["kind"] == FACETS else k)
        rings.append([vec(r * math.cos(turn + pitch * i), r * math.sin(turn + pitch * i), z) for i in range(n)])
    faces = [Part.Face(Part.makePolygon(ring + ring[:1])) for ring in (rings[0], rings[-1])]
    for k in range(m):
        low, high = rings[k], rings[k + 1]
        for i in range(n):
            j = (i + 1) % n
            if p["kind"] == FACETS and k % 2:                       # 上の輪が半ピッチ戻る段は、斜めの線の向きを変える
                three = ((low[i], low[j], high[j]), (low[i], high[j], high[i]))
            else:
                three = ((low[i], low[j], high[i]), (low[j], high[j], high[i]))
            faces += [Part.Face(Part.makePolygon([a, b, c, a])) for a, b, c in three]
    solid = Part.makeSolid(Part.makeShell(faces))
    if solid.Volume < 0:
        solid.reverse()
    return solid


def outer(p):
    if p["kind"] in TIERS:
        return crystal(p)
    tall, band = p["tall"], p["band"]
    whole = block(p, 0.0, p["low"], 0.0, tall, p["top"], 0.0)
    parts = [block(p, tall - band, size(p, tall - band), LIP, tall, size(p, tall - band), LIP + p["top"][0] - size(p, tall - band)[0]),
             block(p, tall - band - LIP - 1.0, size(p, tall - band - LIP - 1.0), -1.0, tall - band, size(p, tall - band), LIP)]     # 縁の下は 45 度で広げる
    if p["kind"] == RIBS:
        low, high = p["low"][0], size(p, tall - band / 2)[0]
        radius = min(5.0, math.pi * low / p["count"] * 0.72)
        lean = vec(high - low, 0, tall - band / 2)
        start = radius * lean.x / lean.Length + 0.02
        for i in range(p["count"]):
            rib = Part.makeCylinder(radius, lean.Length - start - 1.0, vec(low + RAISE - radius, 0, start), lean)
            rib.rotate(vec(0, 0, 0), vec(0, 0, 1), 360.0 * i / p["count"])
            parts.append(rib)
    return Kit.join(whole, parts)


def radial(shape, x, y, angle):
    """外向き（+x）に作った形を、側面の決まった所へ回して置く"""
    shape.rotate(vec(0, 0, 0), vec(0, 0, 1), angle)
    shape.translate(vec(x, y, 0))
    return shape


def reach(p, half, angle):
    """中心から、その向きの面までの長さ"""
    return half[1] if p["kind"] in (SQUARE, LONG) and round(angle) % 180 == 90 else half[0]


def pot(p):
    tall, base = p["tall"], p["base"]
    end = tall + 2.0
    body = Kit.carve(outer(p), [block(p, base, size(p, base), -inset(p, base), end, size(p, end), -inset(p, end))])
    r = p["hole"] / 2
    tools = [Part.makeCylinder(r, base + 2, vec(x, y, -1)) for x, y in p["holes"]]
    tools += [Part.makeCylinder(p["cup"] + 0.4, base + 2, vec(x, y, -1)) for x, y in p["cups"]]
    if p["drain"] in (HOLES, SLITS):                                 # 底の溝。床に直接置いても、水が横へ逃げる
        a, b = (x + p["bump"] + 5 for x in p["low"])
        tools.append(Part.makeBox(2 * a, 6, GROOVE + 1, vec(-a, -3, -1)))
        for x in sorted({round(x, 3) for x, _y in p["holes"]}) if p["kind"] in (SQUARE, LONG) else [0.0]:
            tools.append(Part.makeBox(6, 2 * b, GROOVE + 1, vec(x - 3, -b, -1)))
    if p["drain"] == SLITS:
        for x, y, angle in sides(p, 55.0):
            far = reach(p, p["low"], angle)
            near = max(far * 0.62, far - 16)
            tools.append(radial(Part.makeBox(reach(p, p["top"], angle) + 8 - near, 4, tall * 0.3 + 1, vec(near, -2, -1)), x, y, angle))
    if p["hang"]:
        z = tall - (p["band"] / 2 if p["lip"] else 10.0)
        for x, y, angle in hooks(p):
            far = reach(p, p["top"], angle)
            tools.append(radial(Part.makeCylinder(2.5, far * 0.4 + 20, vec(far * 0.6, 0, z), vec(1, 0, 0)), x, y, angle))
    return Kit.carve(body, tools)


def hooks(p):
    """吊り下げの穴。丸と六角は3つ、四角は4つ"""
    if p["kind"] in (SQUARE, LONG):
        x = (p["low"][0] - p["corner"]) * 0.75
        return [(s * x, 0.0, angle) for s in (-1, 1) for angle in (90.0, 270.0)]
    return [(0.0, 0.0, angle) for angle in (30.0, 150.0, 270.0)]


def saucer(p):
    """水受け皿。底の桟で鉢を少し浮かせる"""
    floor, wall, gap, tall = 2.6, max(2.0, p["wall"] * 0.8), p["bump"] + 4.0, p["plate"]
    low = p["low"]
    body = block(p, 0.0, low, gap + wall, tall, low, gap + wall + 5.0)
    body = Kit.carve(body, [block(p, floor, low, gap, tall + 1.0, low, gap + 5.0 * (tall + 1.0 - floor) / (tall - floor))])
    bars = []
    if p["kind"] in (SQUARE, LONG):
        n = max(2, round(2 * low[0] / 45))
        for i in range(n):
            bars.append(Part.makeBox(3, 1.5 * low[1], 3.0, vec((i - (n - 1) / 2) * 1.6 * low[0] / max(n - 1, 1) - 1.5, -0.75 * low[1], floor - 0.5)))
    else:
        for i in range(6):
            bar = Part.makeBox(low[0] * 0.55, 3, 3.0, vec(low[0] * 0.3, -1.5, floor - 0.5))
            bar.rotate(vec(0, 0, 0), vec(0, 0, 1), 60.0 * i)
            bars.append(bar)
    return Kit.join(body, bars)


def tank(p):
    """底面給水の水のタンク。手前に、水をつぎ足す口がある。口の高さが水位の上限になり、入れすぎた水はそこからあふれる"""
    wall, half, gap = p["wall"], size(p, SINK), p["bump"] + 1.2
    top, level = p["lift"] + SINK, wall + p["water"]
    y = half[1] + gap
    body = Kit.join(block(p, 0.0, half, gap + wall, top, half, gap + wall), [Kit.slab(-18, -(y + wall + 20), 36, wall + 20 + y * 0.5, level, 4.0)])
    window = Part.makeBox(22, wall + 4 + y * 0.5, p["water"] - 5, vec(-11, -(y + wall + 4), wall))
    pocket = Kit.slab(-15.5, -(y + wall + 17.5), 31, 17.5, level, 2.0).translated(vec(0, 0, wall))
    body = Kit.carve(body, [block(p, wall, half, gap, top + 1, half, gap)])
    body = Kit.carve(body, [pocket, window])
    a, b = p["low"]
    if p["kind"] in (SQUARE, LONG):
        spots = [(i * (a - 9), j * (b - 9)) for i in (-1, 1) for j in (-1, 1)] + ([(0.0, 9 - b), (0.0, b - 9)] if a > 110 else [])
    else:
        spots = [((a - 6) * math.cos(math.radians(k)), (a - 6) * math.sin(math.radians(k))) for k in (45, 135, 225, 315)]
    return Kit.join(body, [Part.makeCylinder(5.0, p["lift"] - wall + 0.5, vec(x, y, wall - 0.5)) for x, y in spots])


def foot(p):
    """土を詰めて水に浸ける足。つばを鉢の底に引っかける。原点は鉢の底の上の面"""
    r, wall = p["cup"], 2.0
    deep = p["base"] + p["water"] + AIR - 2.0                         # タンクの底まで 2 mm 残す
    bend = -(deep - r)
    body = Kit.join(Part.makeCylinder(r, deep - r, vec(0, 0, bend)), [Part.makeCone(0.0, r, r, vec(0, 0, -deep)), Part.makeCylinder(r + 4, 2.0, vec(0, 0, 0))])
    tools = [Part.makeCylinder(r - wall, deep - r + 3, vec(0, 0, bend)), Part.makeCone(0.0, r - wall, r - wall, vec(0, 0, bend - r + wall))]
    body = Kit.carve(body, tools)
    low, high = bend - r * 0.45, -(p["base"] + 5.0)
    return Kit.carve(body, [Part.makeBox(2 * r + 4, 2.5, high - low, vec(-r - 2, -1.25, low)), Part.makeBox(2.5, 2 * r + 4, high - low, vec(-1.25, -r - 2, low))])


def build(p, step=None):
    step = step or (lambda done: None)
    out = [("Planter_Pot", t("鉢", "Pot"), pot(p).translated(vec(0, 0, p["lift"])), (0.78, 0.42, 0.28))]
    step(60)
    if p["saucer"]:
        out.append(("Planter_Saucer", t("水受け皿", "Saucer"), saucer(p), (0.86, 0.56, 0.40)))
    if p["drain"] == SELF_WATER:
        out.append(("Planter_Tank", t("水のタンク", "Water tank"), tank(p), (0.60, 0.72, 0.80)))
        step(80)
        one = foot(p)
        for i, (x, y) in enumerate(p["cups"]):
            out.append((f"Planter_Foot_{i + 1}", t("給水の足", "Wicking foot") + (f" {i + 1}" if len(p["cups"]) > 1 else ""),
                        one.translated(vec(x, y, p["lift"] + p["base"])), (0.90, 0.88, 0.80)))
    step(90)
    return out


# ---------------------------------------------------------------- 画面
class PlanterDialog(Kit.KitDialog):
    def __init__(self, parent=None):
        super(PlanterDialog, self).__init__(t("植木鉢作成", "Plant Pot"), parent)
        self.combo_kind = self.combo(t("鉢の形:", "Pot shape:"), [
            t("丸（なめらか）", "Round, smooth"), t("丸（縦リブ）", "Round, vertical ribs"), t("丸（ダイヤ多面体）", "Round, diamond facets"),
            t("丸（ねじり）", "Round, twisted"), t("四角", "Square"), t("六角", "Hexagonal"), t("長いプランター", "Long planter")])
        self.combo_size = self.combo(t("大きさ:", "Size:"), [t(f"{n}号（直径 {n * 3} cm）", f"Japanese size {n} ({n * 3} cm)") for n in SIZES]
                                     + [t("自由に決める", "Custom")], 2)
        self.spin_wide = self.spin(t("上の直径・幅:", "Top diameter or width:"), 150, 60, 300, 5)
        self.spin_long = self.spin(t("プランターの長さ:", "Planter length:"), 400, 200, 650, 10)
        self.combo_deep = self.combo(t("深さ:", "Depth:"), [t("普通", "Standard"), t("浅鉢", "Shallow pot"), t("深鉢", "Deep pot"), t("自由に決める", "Custom")])
        self.spin_tall = self.spin(t("高さ:", "Height:"), 135, 40, 380, 5)
        self.spin_wall = self.spin(t("壁の厚さ:", "Wall thickness:"), 3.0, 2.0, 8.0, 0.2)
        self.spin_count = self.whole(t("模様の数:", "Pattern count:"), 16, 8, 36)
        self.combo_drain = self.combo(t("水の抜き方:", "Drainage:"), [
            t("底の穴", "Holes in the bottom"), t("底の穴 + 横のスリット", "Bottom holes and side slits"),
            t("底面給水（水のタンク付き）", "Self-watering (with water tank)"), t("穴なし（鉢カバー）", "No holes (cachepot)")])
        self.spin_hole = self.spin(t("水抜き穴の直径:", "Drain hole diameter:"), 8, 4, 20, 1)
        self.chk_saucer = self.check(t("水受け皿も作る", "Also make a saucer"), True)
        self.chk_hang = self.check(t("吊り下げ用の穴をあける", "Add holes for hanging"))
        self.start()

    def values(self):
        kind, own = self.combo_kind.currentIndex(), self.combo_size.currentIndex() >= len(SIZES)
        wide = self.spin_wide.value() if own else SIZES[self.combo_size.currentIndex()] * 30.0
        deep = self.combo_deep.currentIndex()
        return {"kind": kind, "wide": wide, "long": max(self.spin_long.value(), wide), "tall": self.spin_tall.value() if deep >= len(DEPTHS) else round(wide * DEPTHS[deep]),
                "wall": self.spin_wall.value(), "count": self.spin_count.value(), "drain": self.combo_drain.currentIndex(), "hole": self.spin_hole.value(),
                "saucer": self.chk_saucer.isChecked(), "hang": self.chk_hang.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        self.spin_wide.setEnabled(self.combo_size.currentIndex() >= len(SIZES))
        self.spin_tall.setEnabled(self.combo_deep.currentIndex() >= len(DEPTHS))
        self.spin_long.setEnabled(p["kind"] == LONG)
        self.spin_count.setEnabled(p["kind"] in (RIBS, FACETS, TWIST))
        self.spin_hole.setEnabled(p["drain"] != CLOSED)
        self.chk_saucer.setEnabled(p["drain"] in (HOLES, SLITS))
        soil, heavy = p["soil"], p["soil"] * WET
        width = f"{p['long']:.0f} × {p['wide']:.0f}" if p["kind"] == LONG else f"{p['wide']:.0f}"
        lines = [t(f"<b>土の量: 約 {soil:.1f} L</b>（上に水がたまる余白を残したとき）", f"<b>Soil: about {soil:.1f} L</b> (leaving room for watering at the top)"),
                 t(f"鉢の大きさ: {width} × 高さ {p['tall']:.0f} mm", f"Pot size: {width.replace('×', 'x')} x {p['tall']:.0f} mm high"),
                 t(f"水やりのあとの土の重さ: 約 {heavy:.1f} kg（1 L を {WET} kg として）", f"Soil weight after watering: about {heavy:.1f} kg (at {WET} kg per liter)")]
        if p["drain"] == SELF_WATER:
            lines.append(t(f"タンクの水: 約 {p['store']:.1f} L。手前の口から足します。口からあふれる高さが満水です。",
                           f"Tank: about {p['store']:.1f} L. Fill through the front opening. It is full when water reaches the rim of the opening."))
            lines.append(t("足に土を詰めて底の穴に差し込むと、土が水を吸い上げます。", "Fill the foot with soil and drop it into the bottom hole. The soil draws the water up."))
            lines.append(t("足は、つばを下にして印刷します。", "Print the foot with its flange on the bed."))
        lines.append(t("鉢は、このままの向きで印刷できます。屋外では、熱に強い PETG や ASA が向いています。", "Print the pot as shown. For outdoor use, heat-resistant PETG or ASA is better than PLA."))
        notes, good = [], True
        if min(p["inner"]) < 14 or p["tall"] < p["base"] + p["band"] + 15:
            notes.append(t("小さすぎて、この壁の厚さでは作れません。", "Too small for this wall thickness."))
            good = False
        if p["count"] < v["count"] and p["kind"] in (RIBS, FACETS):
            notes.append(t(f"この大きさでは、模様の数を {p['count']} にします。", f"At this size the pattern count is reduced to {p['count']}."))
        if p["hole"] < v["hole"] - 0.01 and p["drain"] != CLOSED:
            notes.append(t(f"底に合わせて、水抜き穴の直径を {p['hole']:.1f} mm にします。", f"The drain holes are reduced to {p['hole']:.1f} mm to fit the bottom."))
        if max(p["wide"], p["long"] if p["kind"] == LONG else 0, p["tall"]) > 220:
            notes.append(t("1辺が 220 mm を超えます。プリンターに入る大きさか確かめてください。", "One side is over 220 mm. Check that it fits your printer."))
        if p["hang"]:
            whole = heavy + (p["store"] if p["drain"] == SELF_WATER else 0.0)
            notes.append(t(f"吊り下げるときは、土と水で約 {whole:.1f} kg になります。ひもと取付け先の強さに余裕を持たせ、人の頭の上には吊らないでください。",
                           f"When hung, soil and water weigh about {whole:.1f} kg. Use a cord and hook with plenty of margin, and do not hang it above people."))
            if p["drain"] == SELF_WATER:
                notes.append(t("水のタンクは鉢に載せるだけなので、吊り下げると外れます。", "The tank only sits under the pot, so it stays behind when the pot is hung."))
        if p["drain"] == CLOSED:
            notes.append(t("水が抜けません。植物は別の鉢に植えて、中に入れてください。", "Water cannot drain. Keep the plant in its own pot and place that inside."))
        return lines, notes, good

    def paint(self, painter, width, height):
        """まん中で切った断面"""
        p = plan(self.values())
        lift, tall, base = p["lift"], p["tall"], p["base"]
        foot_half = p["low"][0] + p["bump"] + 14 + p["wall"]
        most = max(p["top"][0] + LIP, foot_half)
        place, _k = Kit.fit([(-most, 0), (most, lift + tall)], width, height)

        def side(z, off=0.0):
            return size(p, z)[0] + off
        if p["saucer"]:
            a, w = p["low"][0] + p["bump"] + 4, max(2.0, p["wall"] * 0.8)
            Kit.polygon(painter, place, [(-a - w, 0), (a + w, 0), (a + w + 5, p["plate"]), (a + 5, p["plate"]), (a, 2.6), (-a, 2.6), (-a - 5, p["plate"]), (-a - w - 5, p["plate"])], (222, 150, 110))
        if p["drain"] == SELF_WATER:
            a, w, top = side(SINK, p["bump"] + 1.2), p["wall"], lift + SINK
            Kit.polygon(painter, place, [(-a, w), (a, w), (a, w + p["water"]), (-a, w + p["water"])], (170, 210, 240), None)
            Kit.polygon(painter, place, [(-a - w, 0), (a + w, 0), (a + w, top), (a, top), (a, w), (-a, w), (-a, top), (-a - w, top)], (150, 175, 195))
        shell = [(-side(0), 0), (side(0), 0), (side(tall), tall), (side(tall, -inset(p, tall)), tall), (side(base, -inset(p, base)), base),
                 (-side(base, -inset(p, base)), base), (-side(tall, -inset(p, tall)), tall), (-side(tall), tall)]
        z = tall * 0.88
        soil = [(-side(base, -inset(p, base)), base), (side(base, -inset(p, base)), base), (side(z, -inset(p, z)), z), (-side(z, -inset(p, z)), z)]
        if p["drain"] != CLOSED:
            Kit.polygon(painter, place, [(x, y + lift) for x, y in soil], (150, 115, 85), None)
        Kit.polygon(painter, place, [(x, y + lift) for x, y in shell], (200, 107, 72))
        if p["lip"]:
            for s in (-1, 1):
                a = side(tall)
                Kit.polygon(painter, place, [(s * x, y + lift) for x, y in ((a, tall), (a + LIP, tall), (a + LIP - 0.5, tall - p["band"]), (side(tall - p["band"] - LIP), tall - p["band"] - LIP))], (200, 107, 72))
        for x, _y in {(round(x, 1), 0) for x, _y in p["holes"]}:
            r = p["hole"] / 2
            Kit.polygon(painter, place, [(x - r, lift), (x + r, lift), (x + r, lift + base), (x - r, lift + base)], (255, 255, 255))
        for x, _y in p["cups"]:
            r, deep = p["cup"], base + p["water"] + AIR - 2
            Kit.polygon(painter, place, [(x - r, lift + base), (x - r, lift + base - deep + r), (x, lift + base - deep), (x + r, lift + base - deep + r), (x + r, lift + base)], (150, 115, 85))
        if p["drain"] == SLITS:
            for s in (-1, 1):
                Kit.polygon(painter, place, [(s * side(0, -inset(p, 0)), lift), (s * side(0), lift), (s * side(tall * 0.3), lift + tall * 0.3), (s * side(tall * 0.3, -inset(p, tall * 0.3)), lift + tall * 0.3)], (245, 245, 245))


class Tool_MakePlanter:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "planter.png"), "MenuText": "植木鉢作成",
                "ToolTip": "丸・四角・六角の植木鉢と長いプランターを作ります。3号から10号までの大きさを選べ、水受け皿、スリット、水をためておける底面給水、吊り下げ用の穴を付けられます"}

    def Activated(self):
        dlg = PlanterDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("植木鉢作成", "Plant Pot"), "Planter", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePlanter", Tool_MakePlanter())

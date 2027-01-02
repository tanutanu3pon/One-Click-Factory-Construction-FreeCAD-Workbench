# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Model/MakeHull.py
"""模型の船体。船尾が x = 0、船首が +x、左右が y、底のいちばん低い所が z = 0"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.Twist as Twist
from Core.MakeKit import t, vec

SPEED, YACHT, CARGO, CANOE = range(4)
COLORS = ((0.95, 0.95, 0.94), (0.80, 0.16, 0.14), (0.14, 0.32, 0.62), (0.72, 0.50, 0.30), (0.15, 0.16, 0.18))
WATER = 1.0                                          # 真水 g/cm³


def halfwidth(v, u):
    """船尾（u = 0）から船首（u = 1）までの、甲板の半分の幅（1 = いちばん広い所）"""
    k = v["kind"]
    if k == CANOE:
        return max(math.sin(math.pi * (0.02 + 0.96 * u)) ** 0.75, 0.02)
    if k == YACHT:
        return max((0.62 + 0.38 * math.sin(math.pi / 2 * min(u / 0.42, 1.0))) if u < 0.42 else max(math.cos(math.pi / 2 * (u - 0.42) / 0.58), 0.0) ** 0.82, 0.015)
    if k == CARGO:
        return 0.90 + 0.10 * min(u / 0.12, 1.0) if u < 0.78 else max(max(1 - ((u - 0.78) / 0.22) ** 2.2, 0.0) ** 0.8, 0.02)
    return 0.88 + 0.12 * math.sin(math.pi / 2 * min(u / 0.4, 1.0)) if u < 0.4 else max(max(1 - ((u - 0.4) / 0.6) ** 2.0, 0.0) ** 0.72, 0.015)


def keel(v, u):
    """底の高さ（深さに対する割合）"""
    k = v["kind"]
    if k == CANOE:
        return 0.55 * abs(2 * u - 1) ** 5
    if k == YACHT:
        return 0.50 * (1 - u / 0.40) ** 2 if u < 0.40 else 0.55 * ((u - 0.40) / 0.60) ** 2.6
    if k == CARGO:
        return 0.28 * (1 - u / 0.14) ** 2 if u < 0.14 else 0.0 if u < 0.88 else 0.35 * ((u - 0.88) / 0.12) ** 2
    return 0.0 if u < 0.5 else 0.62 * ((u - 0.5) / 0.5) ** 2.4


def sheer(v, u):
    """甲板の高さ（深さに対する割合）。船首が少し高い"""
    k = v["kind"]
    return {CANOE: 1 + 0.35 * abs(2 * u - 1) ** 3, YACHT: 1 + 0.22 * u * u, CARGO: 1 + 0.25 * max(0.0, (u - 0.8) / 0.2) ** 2, SPEED: 1 + 0.10 * u * u}[k]


def half_ring(v, u, n=8):
    """右半分の断面: 底のまん中から甲板のふちまで [(y, z), ...]"""
    b, lo, hi = halfwidth(v, u) * v["beam"] / 2, keel(v, u) * v["deep"], sheer(v, u) * v["deep"]
    out = []
    if v["kind"] == SPEED:                           # 底が V で、かどのある形
        rise = 0.16 + 0.30 * u                       # 船首ほど、V が深い
        chine = (b * (0.86 - 0.16 * u), lo + (hi - lo) * rise)
        for i in range(n + 1):
            s = i / n
            if s <= 0.5:
                out.append((chine[0] * s / 0.5, lo + (chine[1] - lo) * s / 0.5))
            else:
                q = (s - 0.5) / 0.5
                out.append((chine[0] + (b - chine[0]) * q, chine[1] + (hi - chine[1]) * q))
        return out
    e = {YACHT: 1.0, CANOE: 1.25, CARGO: 3.2}[v["kind"]]
    if v["kind"] == CARGO:                           # 船首と船尾は、やせた形へ変える
        e = 3.2 - 1.9 * max(0.0, (u - 0.75) / 0.25) - 1.2 * max(0.0, 1 - u / 0.2)
    for i in range(n + 1):
        a = math.pi / 2 * i / n
        out.append((b * math.sin(a) ** (1 / max(e, 1.0)), hi - (hi - lo) * math.cos(a) ** (1 / max(e, 1.0)) if i < n else hi))
    return out


def rings(v, w=0.0, up=0.0, n=14):
    """断面を並べた輪郭。w だけ内側へ縮め、甲板の線を up だけ上へのばす"""
    L = v["long"]
    us = [i / n for i in range(n + 1)]
    if w > 0:                                        # 中の空洞は、幅が残る所だけ
        ok = [i / 200 for i in range(201) if halfwidth(v, i / 200) * v["beam"] / 2 > 2.2 * w and i / 200 * L >= w and (1 - i / 200) * L >= w and (sheer(v, i / 200) - keel(v, i / 200)) * v["deep"] > 3 * w]
        if len(ok) < 20:
            return []
        us = [ok[0] + (ok[-1] - ok[0]) * i / n for i in range(n + 1)]
    out = []
    for u in us:
        half = half_ring(v, u)
        b, lo, hi = half[-1][0], half[0][1], half[-1][1]
        if w > 0:
            half = [(y * (b - w) / b, lo + w + (z - lo) * (hi + up - lo - w) / (hi - lo)) for y, z in half]
        x = u * L
        right = [vec(x, y, z) for y, z in half]
        out.append([vec(x, -q.y, q.z) for q in right[:0:-1]] + right)
    return out


def slab_area(v, u, level):
    """水面の高さ level より下の断面積"""
    half = half_ring(v, u, 24)
    total = 0.0
    for (y0, z0), (y1, z1) in zip(half, half[1:]):
        if z0 >= level:
            break
        if z1 > level:
            k = (level - z0) / (z1 - z0)
            y1, z1 = y0 + (y1 - y0) * k, level
        total += (y0 + y1) / 2 * (z1 - z0)
    return 2 * total


def volume(v, level, n=60):
    d = v["long"] / n
    return sum(slab_area(v, (i + 0.5) / n, level) for i in range(n)) * d


def draft(v, grams):
    """grams の重さで沈む深さ（mm）。沈むなら None"""
    if volume(v, v["deep"]) / 1000 * WATER < grams:
        return None
    lo, hi = 0.0, v["deep"]
    for _i in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if volume(v, mid) / 1000 * WATER < grams else (lo, mid)
    return hi


def deck_line(v, inset, n=24):
    """甲板のふちの輪郭（上から見た形）"""
    L = v["long"]
    pts = [(u * L, max(halfwidth(v, u) * v["beam"] / 2 - inset, 0.0)) for u in (i / n for i in range(n + 1)) if halfwidth(v, u) * v["beam"] / 2 > inset + 0.3]
    return [(x, -y) for x, y in pts] + [(x, y) for x, y in pts[::-1]]


def build(v, step=None):
    color, w = COLORS[v["color"]], v["wall"]
    outer = Twist.twisted(rings(v), volume(v, v["deep"] * 1.4))
    body, rows = outer, []
    if v["hollow"]:
        inner = rings(v, w, 3.0)
        if inner:
            body = Kit.carve(outer, [Twist._loft(inner, True)])
    parts = []
    L, B, D = v["long"], v["beam"], v["deep"]
    if v["fin"]:
        if v["kind"] == YACHT:                       # 深い竜骨と舵
            z = keel(v, 0.45) * D
            fin = [(0.34 * L, z + 1.5 * w + 1), (0.52 * L, z + 1.5 * w + 1), (0.47 * L, -0.85 * D), (0.37 * L, -0.85 * D)]
            parts.append(_plate(fin, max(2 * w, 0.03 * B)))
            z = keel(v, 0.08) * D
            parts.append(_plate([(0.04 * L, z + 1.5 * w), (0.12 * L, keel(v, 0.12) * D + 1.5 * w), (0.11 * L, -0.45 * D), (0.05 * L, -0.45 * D)], max(1.5 * w, 1.6)))
        else:                                        # まっすぐ進むための、低いひれ
            x0, x1 = 0.10 * L, 0.55 * L
            z0, z1 = keel(v, 0.10) * D, keel(v, 0.55) * D
            parts.append(_plate([(x0, z0 + 0.8 * w), (x1, z1 + 0.8 * w), (x1 - 0.10 * L, min(z0, z1) - 0.10 * D), (x0, min(z0, z1) - 0.10 * D)], max(1.5 * w, 1.6)))
    if v["hollow"] and v["ribs"]:                    # 中の補強の板
        for u in (0.25, 0.5, 0.72):
            pts = half_ring(v, u)
            b = pts[-1][0]
            pts = [(y * (b - w * 0.5) / b, z + w * 0.5) for y, z in pts if z < keel(v, u) * D + 0.42 * D]
            if len(pts) > 2:
                ring = [vec(u * L, -y, z) for y, z in pts[:0:-1]] + [vec(u * L, y, z) for y, z in pts]
                parts.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(w, 0, 0)))
    if v["tube"] > 0:                                # スクリューの軸を通す管
        r = v["tube"] / 2
        a, b = vec(-2, 0, max(keel(v, 0.0) * D + r + w, 0.16 * D + r)), vec(0.34 * L, 0, 0.30 * D + r + w)
        u = b - a
        long_ = u.Length
        u.normalize()
        parts.append(Part.makeCylinder(r + w, long_ - 2.5, a + u * 2.5, u))
        body = Kit.carve(Kit.join(body, parts), [Part.makeCylinder(r, long_ + 20, a - u * 10, u)])
    else:
        body = Kit.join(body, parts)
    rows.append(("Hull_Body", t("船体", "Hull"), body, color))
    if v["deck"]:
        top = Kit.plate(deck_line(v, w * 0.3), max(w, 1.2))
        if v["kind"] in (SPEED, YACHT, CARGO):       # 人や荷物の入る穴
            a, b = {SPEED: (0.16, 0.50), YACHT: (0.10, 0.34), CARGO: (0.22, 0.74)}[v["kind"]]
            half = min(halfwidth(v, a), halfwidth(v, b)) * B / 2 * 0.62
            top = Kit.carve(top, [Kit.slab(a * L, -half, (b - a) * L, 2 * half, 4 * w + 6, half * 0.35).translated(vec(0, 0, -2))])
        rows.append(("Hull_Deck", t("甲板（上に貼る）", "Deck (glued on top)"), top.translated(vec(0, B * 1.15, 0)), (0.82, 0.64, 0.42)))
    low = min(r_[2].BoundBox.ZMin for r_ in rows)
    if v["deck"]:
        rows[1][2].translate(vec(0, 0, min(low, 0.0)))
    return rows


def _plate(points, th):
    """(x, z) の輪郭の、たての板。厚みのまん中が y = 0"""
    ring = [vec(x, -th / 2, z) for x, z in points]
    made = Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, th, 0))
    if made.Volume < 0:
        made.reverse()
    return made


class HullDialog(Kit.KitDialog):
    PICTURE = (460, 340)

    def __init__(self, parent=None):
        super(HullDialog, self).__init__(t("船体作成", "Boat Hull"), parent)
        self.combo_kind = self.combo(t("船の種類:", "Boat type:"), [t("モーターボート（底が V）", "Motorboat (V-bottom)"), t("ヨット（丸い底）", "Sailing yacht (round bottom)"), t("貨物船（四角い底）", "Cargo ship (flat bottom)"), t("カヌー", "Canoe")])
        self.spin_long = self.spin(t("長さ:", "Length:"), 200, 40, 1500, 10)
        self.spin_beam = self.spin(t("幅:", "Width:"), 70, 12, 500, 5)
        self.spin_deep = self.spin(t("深さ:", "Depth:"), 35, 8, 300, 5)
        self.chk_hollow = self.check(t("中を空にする", "Hollow"), True)
        self.spin_wall = self.spin(t("板の厚さ:", "Wall thickness:"), 1.6, 0.8, 10, 0.2)
        self.chk_ribs = self.check(t("中に補強の板を入れる", "Add inner ribs"), True)
        self.chk_fin = self.check(t("底にひれ（竜骨）を付ける", "Add a keel fin"))
        self.chk_deck = self.check(t("甲板の板も作る", "Also make the deck"))
        self.spin_tube = self.spin(t("スクリューの軸の管の内径（0 = なし）:", "Propeller tube bore (0 = none):"), 0, 0, 30, 0.5)
        self.spin_load = self.spin(t("全体の重さ（浮くかの計算用）:", "Total weight (for the floating check):"), 120, 1, 50000, 10, " g", 0)
        self.combo_color = self.combo(t("色:", "Color:"), [t("白", "White"), t("赤", "Red"), t("青", "Blue"), t("木の色", "Wood"), t("黒", "Black")])
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        k = self.combo_kind.currentIndex()
        was, self._ready = self._ready, False
        for box, x in zip((self.spin_long, self.spin_beam, self.spin_deep), ((200, 70, 35), (220, 66, 40), (260, 50, 34), (240, 44, 26))[k]):
            box.setValue(x)
        self.chk_fin.setChecked(k == YACHT)
        self._ready = was
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "long": self.spin_long.value(), "beam": self.spin_beam.value(), "deep": self.spin_deep.value(), "hollow": self.chk_hollow.isChecked(), "wall": self.spin_wall.value(), "ribs": self.chk_ribs.isChecked(), "fin": self.chk_fin.isChecked(), "deck": self.chk_deck.isChecked(), "tube": self.spin_tube.value() if self.spin_tube.value() >= 1 else 0.0, "load": self.spin_load.value(), "color": self.combo_color.currentIndex()}

    def status(self):
        v = self.values()
        self.chk_ribs.setEnabled(v["hollow"])
        if v["long"] < 1.6 * v["beam"] or v["deep"] > 1.6 * v["beam"]:
            return [], [t("長さは幅の 1.6 倍以上、深さは幅の 1.6 倍以下にしてください。", "Length must be at least 1.6 times the width, and depth at most 1.6 times.")], False
        if v["hollow"] and (v["wall"] * 6 > v["beam"] or v["wall"] * 4 > v["deep"]):
            return [], [t("板が厚すぎて、中が残りません。", "The walls are too thick to leave any space.")], False
        if v["tube"] and (v["tube"] + 2 * v["wall"]) > 0.4 * min(v["deep"], v["beam"]):
            return [], [t("軸の管が太すぎます。", "The propeller tube is too large.")], False
        full = volume(v, v["deep"]) / 1000 * WATER
        sink, notes = draft(v, v["load"]), []
        lines = ["<b>" + t(f"甲板まで沈むときの重さ: 約 {full:.0f} g", f"Floats up to about {full:.0f} g") + "</b>"]
        if sink is None:
            notes.append("<b>" + t("この重さでは沈みます。船を大きくするか、軽くしてください。", "It sinks at this weight. Make the boat larger or lighter.") + "</b>")
        else:
            lines.append(t(f"{v['load']:g} g のとき、{sink:.0f} mm 沈んで浮きます。水面から甲板まで {v['deep'] - sink:.0f} mm です。", f"At {v['load']:g} g it sits {sink:.0f} mm deep, with {v['deep'] - sink:.0f} mm left above the water."))
            if sink > 0.7 * v["deep"]:
                notes.append(t("水面が甲板に近いので、波で水が入ります。", "The deck is close to the water. Waves may get in."))
        notes.append(t("3Dプリントの船は、層のすき間から水がしみます。表面に樹脂やニスを塗ってください。", "Printed hulls leak between layers. Seal them with resin or varnish."))
        if v["kind"] == YACHT:
            notes.append(t("帆を付けるなら、竜骨の下に重りを付けないと、ひっくり返ります。", "With a sail, add weight to the keel or it will capsize."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        L, B, D, tone = v["long"], v["beam"], v["deep"], tuple(int(255 * c) for c in COLORS[v["color"]])
        fin = (0.85 * D if v["kind"] == YACHT else 0.10 * D) if v["fin"] else 0
        y = -fin - 0.12 * L - B / 2                  # 上から見た図は下に
        place, _k = Kit.fit([(0, D * 1.35), (L, y - B / 2)], width, height)
        us = [i / 50 for i in range(51)]
        sink = draft(v, v["load"])
        Kit.polygon(painter, place, Kit.box(-0.1 * L, -fin - 0.03 * L, 1.1 * L, sink if sink is not None else D), (214, 234, 248), None)
        if v["fin"]:
            if v["kind"] == YACHT:
                Kit.polygon(painter, place, [(0.34 * L, 0.05 * D), (0.52 * L, 0.05 * D), (0.47 * L, -0.85 * D), (0.37 * L, -0.85 * D)], tuple(int(c * 0.75) for c in tone))
                Kit.polygon(painter, place, [(0.04 * L, 0.4 * D), (0.12 * L, 0.3 * D), (0.11 * L, -0.45 * D), (0.05 * L, -0.45 * D)], tuple(int(c * 0.75) for c in tone))
            else:
                Kit.polygon(painter, place, [(0.10 * L, 0.15 * D), (0.55 * L, 0.05 * D), (0.45 * L, -0.10 * D), (0.10 * L, -0.10 * D)], tuple(int(c * 0.75) for c in tone))
        Kit.polygon(painter, place, [(u * L, keel(v, u) * D) for u in us] + [(u * L, sheer(v, u) * D) for u in us[::-1]], tone)
        if sink is not None:
            Kit.polyline(painter, place, [(-0.05 * L, sink), (1.05 * L, sink)], (40, 120, 200), 2)
        Kit.polygon(painter, place, [(u * L, y + halfwidth(v, u) * B / 2) for u in us] + [(u * L, y - halfwidth(v, u) * B / 2) for u in us[::-1]], tone)
        if v["hollow"]:
            w = v["wall"]
            ok = [u for u in us if halfwidth(v, u) * B / 2 > 2.2 * w and w <= u * L <= L - w]
            if len(ok) > 2:
                Kit.polygon(painter, place, [(u * L, y + halfwidth(v, u) * B / 2 - w) for u in ok] + [(u * L, y - halfwidth(v, u) * B / 2 + w) for u in ok[::-1]], tuple(int(c * 0.8) for c in tone))


class Tool_MakeHull:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "hull.png"), "MenuText": "船体作成",
                "ToolTip": "模型の船の船体を作ります。モーターボート・ヨット・貨物船・カヌーの4種類。中を空にでき、竜骨、甲板、スクリューの軸の管も付けられます。重さを入れると、浮くかどうかと沈む深さが出ます"}

    def Activated(self):
        dlg = HullDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("船体作成", "Boat Hull"), "Hull", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeHull", Tool_MakeHull())

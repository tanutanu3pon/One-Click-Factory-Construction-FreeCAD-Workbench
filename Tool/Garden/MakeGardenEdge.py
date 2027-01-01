# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakeGardenEdge.py
"""花壇のふちに並べる、つなげて曲げられる柵を作る

柵の両端の輪を重ね、上から杭を差してつなぐ。ちょうつがいのように、好きな角度に曲げられる。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.78, 0.54, 0.38), (0.48, 0.36, 0.28))
PICKET, ROUND, WAVE, BRICK = range(4)
KNOB = 5.5                                           # つなぐ輪の外の半径
PIN = 2.6                                            # 杭の半径


def top(p, x):
    """横の位置 x（0～幅）での、柵の上の高さ"""
    h, n = p["high"], p["boards"]
    f = x / p["wide"] * n % 1.0
    if p["style"] == PICKET:
        return h - abs(f - 0.5) * 2 * min(h * 0.22, p["wide"] / n * 0.6)
    if p["style"] == ROUND:
        r = min(p["wide"] / n / 2, h * 0.3)
        return h - r + r * math.sqrt(max(0.0, 1 - (2 * f - 1) ** 2))
    if p["style"] == WAVE:
        return h * 0.86 + h * 0.14 * math.sin(2 * math.pi * x / p["wide"] * max(1, n // 3))
    return h


def panel(p):
    m = p["boards"] * 12
    row = [(p["wide"] * i / m, top(p, min(p["wide"] * i / m, p["wide"] - 1e-6))) for i in range(m + 1)]
    return [(0, 0), (p["wide"], 0)] + row[::-1]


def levels(p):
    """輪の高さの区切り: [(下, 上, 左端の輪か), ...]"""
    low, high = 2.0, min(top(p, 0.0), top(p, p["wide"] - 1e-6)) - 2.0
    n = 4 if high - low > 34 else 2
    one = (high - low) / n
    return [(low + one * i + 0.3, low + one * (i + 1) - 0.3, i % 2 == 0) for i in range(n)]


def plan(v):
    p = dict(v)
    p["pitch"] = v["wide"] + 2 * KNOB + 1.0          # つないだときの、1枚の長さ
    return p


def knuckle(x, y0, y1, out, hole):
    """板に寝かせた輪（軸が y の向き）。out へ KNOB + 0.5 だけ離れた所が軸"""
    c = x + out * (KNOB + 0.5)
    ring = Part.makeCylinder(KNOB, y1 - y0, vec(c, y0, KNOB), vec(0, 1, 0))
    arm = Part.makeBox(KNOB + 1.5, y1 - y0, min(KNOB, 4.0), vec(min(x - out * 1.0, c), y0, 0))
    return [ring, arm], Part.makeCylinder(hole, y1 - y0 + 2, vec(c, y0 - 1, KNOB), vec(0, 1, 0))


def fence(p):
    thick, w = p["thick"], p["wide"]
    body = Kit.plate(panel(p), thick)
    parts, tools = [], []
    for y0, y1, left in levels(p):
        add, hole = knuckle(0.0 if left else w, y0, y1, -1 if left else 1, PIN + 0.35)
        parts += add
        tools.append(hole)
        # となりの柵の輪が入る所を、板の端から少し空ける
        x = w if left else 0.0
        tools.append(Part.makeBox(1.2, y1 - y0 + 0.6, thick + 2, vec(x - (1.2 if left else 0.0), y0 - 0.3, -1)))
    body = Kit.join(body, parts)
    if p["style"] == BRICK:                          # れんがの目地
        h, n = p["high"], max(2, int(round(p["high"] / 18)))
        for j in range(n):
            if j:
                tools.append(Part.makeBox(w, 1.4, 1.2, vec(0, h * j / n - 0.7, thick - 1.0)))
            m = max(2, int(round(w / 40)))
            tools += [Part.makeBox(1.4, h / n, 1.2, vec(w * (i + (0.5 if j % 2 else 0.0)) / m - 0.7, h * j / n, thick - 1.0)) for i in range(m + 1) if 3 < w * (i + (0.5 if j % 2 else 0.0)) / m < w - 3]
    elif p["style"] in (PICKET, ROUND):              # 板と板の境目
        tools += [Part.makeBox(1.6, p["high"], 1.2, vec(w * i / p["boards"] - 0.8, p["high"] * 0.02, thick - 1.0)) for i in range(1, p["boards"])]
    return Kit.carve(body, tools)


def peg(p):
    """上に頭のある、先のとがった杭。寝かせて印刷できるように、片側を平らにする"""
    long = p["high"] + p["deep"]
    body = Kit.join(Part.makeCylinder(PIN, long - 6, vec(0, 0, 0)), [Part.makeCylinder(KNOB, 3.0), Part.makeCone(PIN, 0.5, 6.0, vec(0, 0, long - 6.01))])
    return Kit.carve(body, [Part.makeBox(4 * KNOB, 2 * KNOB, long + 2, vec(-2 * KNOB, -2 * KNOB - 0.85 * PIN, -1))])


def build(p, step=None):
    one, out = fence(p), []
    for i in range(p["count"]):
        out.append((f"GardenEdge_{i + 1}", t(f"柵 {i + 1}", f"Fence {i + 1}"), one.translated(vec(0, i * (p["high"] + 6), 0)), COLORS[0]))
    if p["pegs"]:
        pin = peg(p)
        pin.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
        pin.translate(vec(0, p["high"] + p["deep"], 0.85 * PIN))
        for i in range(p["count"] + 1):
            out.append((f"GardenEdge_Peg_{i + 1}", t(f"杭 {i + 1}", f"Peg {i + 1}"), pin.translated(vec(p["wide"] + 30 + i * 15, 0, 0)), COLORS[1]))
    return out


class GardenEdgeDialog(Kit.KitDialog):
    PICTURE = (440, 280)

    def __init__(self, parent=None):
        super(GardenEdgeDialog, self).__init__(t("花壇の柵作成", "Flower Bed Edging"), parent)
        self.combo_style = self.combo(t("柵の形:", "Style:"), [t("とがった板", "Pointed pickets"), t("丸い頭の板", "Round-top pickets"), t("なみなみ", "Wavy"), t("れんが", "Brick")])
        self.spin_wide = self.spin(t("1枚の幅:", "Panel width:"), 150, 60, 240, 5)
        self.spin_high = self.spin(t("土から上の高さ:", "Height above the soil:"), 80, 30, 200, 5)
        self.spin_boards = self.whole(t("板の数（なみなみは、波の細かさ）:", "Number of boards (waves for the wavy style):"), 6, 2, 15)
        self.spin_thick = self.spin(t("厚さ:", "Thickness:"), 4, 2.4, 10, 0.2)
        self.spin_deep = self.spin(t("杭を土に差す深さ:", "Peg depth in the soil:"), 70, 30, 150, 5)
        self.spin_count = self.whole(t("枚数:", "Number of panels:"), 2, 1, 10)
        self.chk_pegs = self.check(t("つなぐ杭も作る", "Make the pegs too"), True)
        self.start()

    def values(self):
        return {"style": self.combo_style.currentIndex(), "wide": self.spin_wide.value(), "high": self.spin_high.value(), "boards": self.spin_boards.value(), "thick": self.spin_thick.value(), "deep": self.spin_deep.value(),
                "count": self.spin_count.value(), "pegs": self.chk_pegs.isChecked()}

    def status(self):
        v = self.values()
        self.spin_boards.setEnabled(v["style"] != BRICK)
        p = plan(v)
        lines = ["<b>" + t(f"{v['count']} 枚つなぐと、長さ 約 {p['pitch'] * v['count'] / 10:.0f} cm", f"{v['count']} panel(s) make about {p['pitch'] * v['count'] / 10:.0f} cm") + "</b>", t(f"1 m には、約 {math.ceil(1000 / p['pitch'])} 枚いります。", f"About {math.ceil(1000 / p['pitch'])} panels are needed per meter."),
                 t("両端の輪を重ねて、上から杭を差します。つなぎ目で、好きな角度に曲げられます。", "Overlap the rings at the ends and push a peg down through them. The joints bend to any angle.")]
        notes = [t("杭は立てて印刷すると折れやすいので、寝かせて印刷するか、太さ 5 mm の金属の棒を使ってください。", "Pegs printed upright snap easily. Print them lying down or use 5 mm metal rods.")]
        if p["pitch"] + KNOB > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        w, h = p["wide"], p["high"]
        place, _k = Kit.fit([(-2 * KNOB - 2, -p["deep"]), (w + 2 * KNOB + 2, h + 4)], width, height)
        Kit.polygon(painter, place, Kit.box(-2 * KNOB - 2, -p["deep"], w + 2 * KNOB + 2, 0), (176, 146, 116), None)
        for x in (-KNOB - 0.5, w + KNOB + 0.5):
            Kit.polygon(painter, place, [(x - PIN, h), (x + PIN, h), (x + PIN, -p["deep"] + 6), (x, -p["deep"]), (x - PIN, -p["deep"] + 6)], (122, 92, 72))
        wood = (222, 168, 128)
        Kit.polygon(painter, place, panel(p), wood)
        for y0, y1, left in levels(p):
            x = -0.5 if left else w + 0.5
            Kit.polygon(painter, place, Kit.box(min(x, x - 2 * KNOB if left else x), y0, max(x, x if left else x + 2 * KNOB), y1), wood)
        if p["style"] in (PICKET, ROUND):
            for i in range(1, p["boards"]):
                x = w * i / p["boards"]
                Kit.polygon(painter, place, Kit.box(x - 0.5, 0, x + 0.5, top(p, x)), (150, 104, 74), None)


class Tool_MakeGardenEdge:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "garden_edge.png"), "MenuText": "花壇の柵作成",
                "ToolTip": "花壇のふちに並べる、つなげて曲げられる柵を作ります。とがった板・丸い頭・なみなみ・れんがから選べます"}

    def Activated(self):
        dlg = GardenEdgeDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("花壇の柵作成", "Flower Bed Edging"), "GardenEdge", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeGardenEdge", Tool_MakeGardenEdge())

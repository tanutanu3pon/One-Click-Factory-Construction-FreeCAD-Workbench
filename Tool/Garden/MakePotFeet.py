# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakePotFeet.py
"""植木鉢を浮かせて、水はけと風通しをよくする足を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.76, 0.48, 0.34)
BLOCK, PAW, HALF = range(3)


def plan(v):
    p = dict(v)
    p["deep"] = v["size"]
    p["wide"] = v["size"] * (0.62 if v["style"] == BLOCK else 1.0)
    return p


def outlines(p):
    """上から見た輪郭の一覧。鉢の中心は +x のほう"""
    s = p["size"]
    if p["style"] == PAW:                            # ねこの足。指は外（-x）へ向く
        pad = [(0.10 * s + 0.36 * s * math.cos(math.radians(a)), 0.42 * s * math.sin(math.radians(a))) for a in range(0, 360, 8)]
        return [pad] + [Kit.circle(-0.31 * s + 0.08 * s * abs(y) * 2.2, y * s, 0.145 * s) for y in (-0.36, -0.125, 0.125, 0.36)]
    if p["style"] == HALF:                           # 半円
        return [[(0.5 * s, -0.5 * s), (0.5 * s, 0.5 * s)] + [(-0.5 * s * math.sin(math.radians(a)) + 0.0, 0.5 * s * math.cos(math.radians(a))) for a in range(0, 181, 8)]]
    w, r = p["wide"] / 2, 3.0
    x = s / 2
    return [[(x - r, -w), (x, -w + r), (x, w - r), (x - r, w), (-x + r, w), (-x, w - r), (-x, -w + r), (-x + r, -w)]]


def build(p, step=None):
    high, lip, s = p["high"], p["lip"], p["size"]
    parts = [Kit.plate(ring, high + lip) for ring in outlines(p)]
    body = Kit.join(parts[0], parts[1:])
    edge = -s / 2 + s * 0.34                         # ここから内側に、鉢の底が乗る
    tools = [Part.makeBox(s * 2, s * 2, lip + 1, vec(edge, -s, high))] if lip > 0 else []
    for y in (-0.16 * s, 0.0, 0.16 * s) if p["style"] != BLOCK else (-0.14 * s, 0.14 * s):                              # 水の通るみぞ
        tools.append(Part.makeBox(s * 2, 2.0, 1.6, vec(edge - 0.01, y - 1.0, high - 1.5)))
    body = Kit.carve(body, tools)
    return [(f"PotFoot_{i + 1}", t(f"鉢の足 {i + 1}", f"Pot foot {i + 1}"), body.translated(vec((i % 2) * (s + 6), (i // 2) * (s + 6), 0)), COLOR) for i in range(p["count"])]


class PotFeetDialog(Kit.KitDialog):
    PICTURE = (380, 240)

    def __init__(self, parent=None):
        super(PotFeetDialog, self).__init__(t("鉢の足作成", "Pot Feet"), parent)
        self.combo_style = self.combo(t("形:", "Shape:"), [t("四角", "Square"), t("ねこの足", "Cat paw"), t("半円", "Half round")], 1)
        self.spin_size = self.spin(t("大きさ:", "Size:"), 45, 20, 120, 1)
        self.spin_high = self.spin(t("浮かせる高さ:", "Lifting height:"), 15, 5, 60, 1)
        self.spin_lip = self.spin(t("鉢がずれない、ふちの高さ:", "Edge that keeps the pot in place:"), 6, 0, 30, 1)
        self.spin_count = self.whole(t("個数:", "Number:"), 3, 1, 8)
        self.start()

    def values(self):
        return {"style": self.combo_style.currentIndex(), "size": self.spin_size.value(), "high": self.spin_high.value(), "lip": self.spin_lip.value(), "count": self.spin_count.value()}

    def status(self):
        v = self.values()
        lines = ["<b>" + t(f"1個 {v['size']:.0f} mm・鉢を {v['high']:.0f} mm 浮かせます", f"{v['size']:.0f} mm each, lifts the pot by {v['high']:.0f} mm") + "</b>", t("鉢の底のふちに、同じ間隔で置きます。3個なら、がたつきません。", "Space them evenly under the rim of the pot. Three never wobble.")]
        notes = [t("大きな鉢は、水やりの後に重くなります。中をしっかり詰めて（インフィル 40% 以上）印刷してください。", "Large pots get heavy after watering. Print with 40% infill or more.")]
        if v["count"] < 3:
            notes.append(t("1つの鉢に、3個以上使ってください。", "Use at least three per pot."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """左が上から、右が横から見た形"""
        p = plan(self.values())
        s, h = p["size"], p["high"]
        place, _k = Kit.fit([(-s / 2, -s / 2), (1.5 * s + 14, max(s / 2, h + p["lip"] - s / 2 + 10))], width, height)
        clay = (214, 150, 116)
        for ring in outlines(p):
            Kit.polygon(painter, place, ring, clay)
        x, y = s / 2 + 14, -s / 2
        e = s * 0.34
        Kit.polygon(painter, place, [(x, y), (x + s, y), (x + s, y + h), (x + e, y + h), (x + e, y + h + p["lip"]), (x, y + h + p["lip"])], clay)
        Kit.polygon(painter, place, Kit.box(x + e + 1, y + h, x + s, y + h + 9), (190, 110, 80))


class Tool_MakePotFeet:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pot_feet.png"), "MenuText": "鉢の足作成",
                "ToolTip": "植木鉢を浮かせて、水はけと風通しをよくする足を作ります。四角・ねこの足・半円から選べます"}

    def Activated(self):
        dlg = PotFeetDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("鉢の足作成", "Pot Feet"), "PotFeet", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePotFeet", Tool_MakePotFeet())

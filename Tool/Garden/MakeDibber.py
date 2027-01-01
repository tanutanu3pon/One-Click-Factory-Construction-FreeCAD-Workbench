# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakeDibber.py
"""種や苗を植える穴をあける、目盛り付きの棒を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.72, 0.52, 0.32)


def plan(v):
    p = dict(v)
    p["r"], p["tip"] = v["wide"] / 2, max(1.5, v["wide"] * 0.14)
    return p


def outline(p):
    """先が z = 0 の、半分の輪郭。目盛りのみぞ入り"""
    deep, r, tip = p["deep"], p["r"], p["tip"]
    nose = min(deep * 0.35, 2.2 * r)

    def _at(z):
        if z < nose:
            return tip + (r * 0.86 - tip) * math.sin(math.pi / 2 * z / nose)
        return r * (0.86 + 0.14 * (z - nose) / max(deep - nose, 1e-6))
    side, z = [(_at(0.0), 0.0)], 0.0
    marks = [q for q in [p["mark"] * k for k in range(1, 60)] if q < deep - 2]
    steps = sorted(set([nose * i / 10 for i in range(1, 11)] + [deep]))
    for q in marks:                                  # みぞの所は、輪郭を 0.8 mm へこませる
        steps = [s for s in steps if abs(s - q) > 1.2]
    points = [(s, 0) for s in steps] + [(q, 1) for q in marks]
    for z, groove in sorted(points):
        if groove:
            side += [(_at(z - 0.7), z - 0.7), (_at(z) - 0.8, z), (_at(z + 0.7), z + 0.7)]
        else:
            side.append((_at(z), z))
    g, h = p["grip"] / 2, p["hand"]
    side += [(r + 3.0, deep + 0.01), (r + 3.0, deep + 4), (g * 0.72, deep + 4 + max(1.0, r + 3.0 - g * 0.72))]                                      # 土に入りすぎないためのつば
    base = side[-1][1]
    side += [(g * (0.72 + 0.28 * math.sin(math.pi / 2 * i / 8)), base + h * 0.6 * i / 8) for i in range(1, 9)]
    side += [(g * math.cos(math.radians(a)), base + h * 0.6 + g * math.sin(math.radians(a))) for a in range(15, 90, 15)]
    return side, base + h * 0.6 + g


def build(p, step=None):
    side, top = outline(p)
    ring = [vec(0, 0, 0)] + [vec(r, 0, z) for r, z in side] + [vec(0, 0, top)]
    body = Part.Face(Part.makePolygon(ring + ring[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)
    if p["cord"]:
        body = Kit.carve(body, [Part.makeCylinder(2.5, 3 * p["grip"], vec(-1.5 * p["grip"], 0, top - p["grip"] * 0.45), vec(1, 0, 0))])
    return [("Dibber", t("穴あけ棒", "Dibber"), body, COLOR)]


class DibberDialog(Kit.KitDialog):
    PICTURE = (260, 380)

    def __init__(self, parent=None):
        super(DibberDialog, self).__init__(t("種まきの穴あけ棒作成", "Dibber"), parent)
        self.spin_wide = self.spin(t("穴の太さ:", "Hole diameter:"), 20, 6, 50, 1)
        self.spin_deep = self.spin(t("いちばん深い穴の深さ:", "Deepest hole:"), 80, 20, 150, 5)
        self.spin_mark = self.spin(t("目盛りの間隔:", "Mark spacing:"), 10, 5, 50, 5)
        self.spin_grip = self.spin(t("持つ所の太さ:", "Handle diameter:"), 34, 18, 60, 1)
        self.spin_hand = self.spin(t("持つ所の長さ:", "Handle length:"), 70, 30, 130, 5)
        self.chk_cord = self.check(t("ひもを通す穴をあける", "Add a hole for a cord"), True)
        self.start()

    def values(self):
        return {"wide": self.spin_wide.value(), "deep": self.spin_deep.value(), "mark": self.spin_mark.value(), "grip": self.spin_grip.value(), "hand": self.spin_hand.value(), "cord": self.chk_cord.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        _side, top = outline(p)
        lines = ["<b>" + t(f"長さ {top:.0f} mm・目盛り {v['mark']:g} mm ごと", f"{top:.0f} mm long, marked every {v['mark']:g} mm") + "</b>", t("種の深さは、種の大きさの 2～3 倍が目安です。", "As a rule, sow seeds two to three times as deep as their size.")]
        return lines, [t("先を上にして立てて印刷すると、持つ所を下に安定します。まわりに、ふち（ブリム）を付けてください。", "Print it upright with a brim around the base.")], True

    def paint(self, painter, width, height):
        p = plan(self.values())
        side, top = outline(p)
        w = max(r for r, _z in side)
        place, _k = Kit.fit([(-w, 0), (w, top)], width, height)
        Kit.polygon(painter, place, [(r, z) for r, z in side] + [(-r, z) for r, z in side[::-1]], (202, 156, 108))


class Tool_MakeDibber:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "dibber.png"), "MenuText": "種まきの穴あけ棒作成",
                "ToolTip": "種や苗を植える穴をあける、目盛り付きの棒を作ります。深さをそろえて植えられます"}

    def Activated(self):
        dlg = DibberDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("種まきの穴あけ棒作成", "Dibber"), "Dibber", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeDibber", Tool_MakeDibber())

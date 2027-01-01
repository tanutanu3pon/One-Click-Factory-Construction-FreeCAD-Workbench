# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakeLipstickStand.py
"""口紅やリップを立てておく、ひな壇の台を作る"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.94, 0.70, 0.76)
ROUND, SQUARE = range(2)


def plan(v):
    p = dict(v)
    p["hole"] = v["wide"] + v["play"]
    p["pitch"] = p["hole"] + v["rib"]
    p["size"] = (p["pitch"] * v["cols"] + v["rib"], p["pitch"] * v["rows"] + v["rib"])
    p["tops"] = [v["deep"] + 3 + v["rise"] * j for j in range(v["rows"])]                 # 手前の段から順に、段の高さ
    return p


def spots(p):
    """(x, y, 段)。y は手前の端が 0"""
    return [(p["pitch"] * (i - (p["cols"] - 1) / 2), p["rib"] + p["hole"] / 2 + p["pitch"] * j, j) for j in range(p["rows"]) for i in range(p["cols"])]


def build(p, step=None):
    w, d = p["size"]
    body = Kit.slab(-w / 2, 0, w, d, p["tops"][-1], 4)
    tools = []
    for j in range(p["rows"] - 1):                   # 手前の段を低くする
        tools.append(Part.makeBox(w + 2, p["pitch"] + 1 + (p["rib"] / 2 if j == 0 else 0), p["tops"][-1], vec(-w / 2 - 1, p["rib"] / 2 + p["pitch"] * j - (1 + p["rib"] / 2 if j == 0 else 1), p["tops"][j])))
    for x, y, j in spots(p):
        z = p["tops"][j] - p["deep"]
        r = p["hole"] / 2
        tools.append(Part.makeCylinder(r, p["deep"] + 1, vec(x, y, z)) if p["shape"] == ROUND else Part.makeBox(2 * r, 2 * r, p["deep"] + 1, vec(x - r, y - r, z)))
    return [("LipstickStand", t("口紅スタンド", "Lipstick stand"), Kit.carve(body, tools), COLOR)]


class LipstickStandDialog(Kit.KitDialog):
    PICTURE = (420, 260)

    def __init__(self, parent=None):
        super(LipstickStandDialog, self).__init__(t("口紅スタンド作成", "Lipstick Stand"), parent)
        self.spin_cols = self.whole(t("横に並ぶ数:", "Across:"), 5, 1, 10)
        self.spin_rows = self.whole(t("段の数:", "Number of steps:"), 3, 1, 6)
        self.combo_shape = self.combo(t("穴の形:", "Hole shape:"), [t("丸", "Round"), t("四角", "Square")], 1)
        self.spin_wide = self.spin(t("口紅の太さ:", "Lipstick width:"), 20, 8, 40, 0.5)
        self.spin_play = self.spin(t("穴のすき間:", "Hole clearance:"), 1, 0.3, 4, 0.1)
        self.spin_deep = self.spin(t("穴の深さ:", "Hole depth:"), 20, 8, 50, 1)
        self.spin_rise = self.spin(t("段ごとに高くする長さ:", "Rise per step:"), 12, 0, 40, 1)
        self.spin_rib = self.spin(t("穴と穴の間:", "Wall between holes:"), 2.4, 1.2, 10, 0.2)
        self.start()

    def values(self):
        return {"cols": self.spin_cols.value(), "rows": self.spin_rows.value(), "shape": self.combo_shape.currentIndex(), "wide": self.spin_wide.value(), "play": self.spin_play.value(), "deep": self.spin_deep.value(),
                "rise": self.spin_rise.value(), "rib": self.spin_rib.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"{v['cols'] * v['rows']} 本・{p['size'][0]:.0f} × {p['size'][1]:.0f} × {p['tops'][-1]:.0f} mm", f"{v['cols'] * v['rows']} holes, {p['size'][0]:.0f} x {p['size'][1]:.0f} x {p['tops'][-1]:.0f} mm") + "</b>",
                 t("うしろの段ほど高くなり、色が見分けやすくなります。", "Each row behind stands higher, so the colors are easy to see.")]
        notes = [t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer.")] if max(p["size"]) > 220 else []
        return lines, notes, True

    def paint(self, painter, width, height):
        """正面"""
        p = plan(self.values())
        w, tall = p["size"][0], p["wide"] * 2.2
        place, _k = Kit.fit([(-w / 2, 0), (w / 2, p["tops"][-1] + tall)], width, height)
        reds = ((196, 48, 72), (226, 96, 110), (160, 52, 92), (232, 130, 116), (120, 40, 60))
        for j in range(p["rows"] - 1, -1, -1):
            for i in range(p["cols"]):
                x, r, z = p["pitch"] * (i - (p["cols"] - 1) / 2), p["wide"] / 2, p["tops"][j]
                Kit.polygon(painter, place, Kit.box(x - r, z - 5, x + r, z + tall * 0.55), (60, 60, 66))
                Kit.polygon(painter, place, [(x - r * 0.7, z + tall * 0.55), (x + r * 0.7, z + tall * 0.55), (x + r * 0.7, z + tall), (x - r * 0.7, z + tall * 0.8)], reds[(i + j) % 5])
            Kit.polygon(painter, place, Kit.box(-w / 2, 0, w / 2, p["tops"][j]), (240, 178, 194))


class Tool_MakeLipstickStand:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "lipstick_stand.png"), "MenuText": "口紅スタンド作成",
                "ToolTip": "口紅やリップを立てておく、ひな壇の台を作ります。本数・段数・穴の大きさを決められ、色が見分けやすくなります"}

    def Activated(self):
        dlg = LipstickStandDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("口紅スタンド作成", "Lipstick Stand"), "LipstickStand", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeLipstickStand", Tool_MakeLipstickStand())

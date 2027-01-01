# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakeSeedPlate.py
"""土に押し当てて、同じ間隔で種をまくための板を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.90, 0.56, 0.36)
GRID, ZIGZAG = range(2)


def spots(v):
    """種の位置。板の中心が原点"""
    gap, size = v["gap"], v["size"]
    dy = gap * (math.sqrt(3) / 2 if v["style"] == ZIGZAG else 1.0)
    n = max(1, int(size / dy + 1e-6))
    out = []
    for j in range(n):
        y = dy * (j - (n - 1) / 2)
        odd = v["style"] == ZIGZAG and j % 2
        m = max(1, int(size / gap + 1e-6)) - (1 if odd else 0)
        out += [(gap * (i - (m - 1) / 2), y) for i in range(m)]
    return out


def plan(v):
    return v


def build(v, step=None):
    s, thick, r = v["size"] / 2, v["thick"], v["hole"] / 2
    body = Kit.slab(-s, -s, 2 * s, 2 * s, thick, 6)
    where = spots(v)
    wide = min(r + 2.5, v["gap"] / 2 - 0.8)
    tools = [Part.makeCylinder(r, thick + 2, vec(x, y, -1)) for x, y in where]
    if wide > r + 0.3:                               # 種を落としやすい、すり鉢の口
        tools += [Part.makeCone(r, wide, min(thick - 1.0, wide - r) + 0.01, vec(x, y, thick - min(thick - 1.0, wide - r))) for x, y in where]
    body = Kit.carve(body, tools)
    return [("SeedPlate", t("種まき板", "Sowing plate"), body, COLOR)]


class SeedPlateDialog(Kit.KitDialog):
    PICTURE = (320, 320)

    def __init__(self, parent=None):
        super(SeedPlateDialog, self).__init__(t("種まき板作成", "Seed Spacing Plate"), parent)
        self.spin_size = self.spin(t("板の大きさ（1辺）:", "Plate size (one side):"), 200, 80, 300, 10)
        self.spin_gap = self.spin(t("種と種の間隔:", "Seed spacing:"), 50, 15, 200, 5)
        self.combo_style = self.combo(t("並べ方:", "Arrangement:"), [t("ます目", "Grid"), t("互い違い", "Staggered")], 1)
        self.spin_hole = self.spin(t("穴の大きさ:", "Hole size:"), 8, 3, 25, 0.5)
        self.spin_thick = self.spin(t("板の厚さ:", "Plate thickness:"), 3, 2, 8, 0.5)
        self.start()

    def values(self):
        return {"size": self.spin_size.value(), "gap": self.spin_gap.value(), "style": self.combo_style.currentIndex(), "hole": self.spin_hole.value(), "thick": self.spin_thick.value()}

    def status(self):
        v = self.values()
        n = len(spots(v))
        lines = ["<b>" + t(f"穴 {n} 個・1 m² に約 {n / (v['size'] / 1000) ** 2:.0f} 粒", f"{n} holes, about {n / (v['size'] / 1000) ** 2:.0f} seeds per m²") + "</b>",
                 t("ならした土に置き、穴から種を落として、棒で押し込みます。板をずらして続けると、間隔がそろいます。", "Lay it on level soil, drop seeds through the holes and push them in. Move it along to keep the spacing even."),
                 t("間隔の目安: ラディッシュ 50、小松菜 50、ほうれん草 50～100、ニンジン 50～100 mm（種の袋の説明が優先です）", "Typical spacing: radish 50, komatsuna 50, spinach 50 to 100, carrot 50 to 100 mm (follow the seed packet)")]
        notes, good = [], True
        if v["hole"] > v["gap"] - 3:
            notes.append(t("穴が大きすぎて、となりの穴とつながります。", "The holes are so large that they run into each other."))
            good = False
        if v["size"] > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        return lines, notes, good

    def paint(self, painter, width, height):
        v = self.values()
        s = v["size"] / 2
        place, _k = Kit.fit([(-s, -s), (s, s)], width, height)
        Kit.polygon(painter, place, Kit.box(-s, -s, s, s), (238, 176, 142))
        for x, y in spots(v):
            Kit.polygon(painter, place, Kit.circle(x, y, v["hole"] / 2), (120, 88, 66))


class Tool_MakeSeedPlate:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "seed_plate.png"), "MenuText": "種まき板作成",
                "ToolTip": "同じ間隔で種をまくための、穴のあいた板を作ります。ます目と互い違いから選べます"}

    def Activated(self):
        dlg = SeedPlateDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("種まき板作成", "Seed Spacing Plate"), "SeedPlate", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeSeedPlate", Tool_MakeSeedPlate())

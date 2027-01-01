# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakeSeedTray.py
"""種をまいて苗を育てる、仕切りのあるトレーを作る"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.24, 0.26, 0.28), (0.60, 0.72, 0.62))
SKIN = 1.6                                           # 壁の厚さ


def plan(v):
    p = dict(v)
    p["pitch"] = v["cell"] + 2 * SKIN + 1.0
    p["size"] = (p["pitch"] * v["cols"] + 2.0, p["pitch"] * v["rows"] + 2.0)
    p["low"] = v["cell"] * 0.68                      # 底の大きさ（下ほど細くして、苗を抜きやすくする）
    return p


def spots(p):
    return [(p["pitch"] * (i - (p["cols"] - 1) / 2), p["pitch"] * (j - (p["rows"] - 1) / 2)) for j in range(p["rows"]) for i in range(p["cols"])]


def cup(x, y, top, low, z0, z1):
    return Part.makeLoft([Kit.rounded(x, y, top, top, top * 0.16, z0), Kit.rounded(x, y, low, low, low * 0.16, z1)], True, True)


def build(p, step=None):
    """口を下にして作る（この向きで印刷すると、支えがいらない）"""
    w, d = p["size"]
    deep, cell, low = p["deep"], p["cell"], p["low"]
    plate = Kit.slab(-w / 2, -d / 2, w, d, SKIN, 4)
    spots_ = spots(p)
    body = Kit.join(plate, [cup(x, y, cell + 2 * SKIN, low + 2 * SKIN, 0.0, deep + SKIN) for x, y in spots_])
    if step:
        step(45)
    slope = (cell - low) / deep
    tools = [cup(x, y, cell + 0.02 * slope, low, -0.01, deep) for x, y in spots_] + [Part.makeCylinder(p["hole"] / 2, SKIN + 4, vec(x, y, deep - 2)) for x, y in spots_]
    body = Kit.carve(body, tools)
    high = deep + SKIN
    out = []
    if p["set"]:
        body.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        body.translate(vec(0, 0, high + (3.0 if p["tray"] else 0.0)))
    out.append(("SeedTray", t("育苗トレー", "Seed tray"), body, COLORS[0]))
    if p["tray"]:
        a, b = w + 6, d + 6
        tub = Kit.tub(a, b, min(16.0, high * 0.5), 1.8, 1.6, 5)
        rail = [Part.makeBox(a - 8, 2, 1.4, vec(-a / 2 + 4, y - 1, 1.5)) for y in [b * (i / (p["rows"] + 1) - 0.5) for i in range(1, p["rows"] + 1)]]       # 底から少し浮かせて、水はけをよくする
        tub = Kit.join(tub, rail)
        if not p["set"]:
            tub.translate(vec(0, d + 12, 0))
        out.append(("SeedTray_Saucer", t("水受け", "Water tray"), tub, COLORS[1]))
    return out


class SeedTrayDialog(Kit.KitDialog):
    PICTURE = (400, 280)

    def __init__(self, parent=None):
        super(SeedTrayDialog, self).__init__(t("育苗トレー作成", "Seedling Tray"), parent)
        self.spin_cols = self.whole(t("横に並ぶ数:", "Across:"), 4, 1, 10)
        self.spin_rows = self.whole(t("縦に並ぶ数:", "Down:"), 3, 1, 10)
        self.spin_cell = self.spin(t("ひと区切りの大きさ:", "Compartment size:"), 38, 15, 90, 1)
        self.spin_deep = self.spin(t("ひと区切りの深さ:", "Compartment depth:"), 42, 15, 100, 1)
        self.spin_hole = self.spin(t("底の穴の大きさ:", "Bottom hole size:"), 10, 3, 30, 1)
        self.chk_tray = self.check(t("水受けも作る", "Make a water tray too"), True)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"cols": self.spin_cols.value(), "rows": self.spin_rows.value(), "cell": self.spin_cell.value(), "deep": self.spin_deep.value(), "hole": min(self.spin_hole.value(), self.spin_cell.value() * 0.5), "tray": self.chk_tray.isChecked(),
                "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        a, b = v["cell"], p["low"]
        one = v["deep"] * (a * a + a * b + b * b) / 3000
        lines = ["<b>" + t(f"{v['cols'] * v['rows']} 株・{p['size'][0]:.0f} × {p['size'][1]:.0f} × {v['deep'] + SKIN:.0f} mm", f"{v['cols'] * v['rows']} plants, {p['size'][0]:.0f} x {p['size'][1]:.0f} x {v['deep'] + SKIN:.0f} mm") + "</b>",
                 t(f"土は 1 株に約 {one:.0f} mL、全部で約 {one * v['cols'] * v['rows'] / 1000:.1f} L", f"About {one:.0f} mL of soil each, {one * v['cols'] * v['rows'] / 1000:.1f} L in total"), t("底の穴から指や棒で押すと、苗を根鉢ごと抜けます。", "Push from the hole at the bottom to lift out a seedling with its roots.")]
        notes = [t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer.")] if max(p["size"]) + 6 > 220 else []
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        w, d = p["size"]
        place, _k = Kit.fit([(-w / 2, -d / 2), (w / 2, d / 2)], width, height)
        Kit.polygon(painter, place, Kit.box(-w / 2, -d / 2, w / 2, d / 2), (70, 74, 80))
        for x, y in spots(p):
            a, b = p["cell"] / 2, p["low"] / 2
            Kit.polygon(painter, place, Kit.box(x - a, y - a, x + a, y + a), (120, 92, 70))
            Kit.polygon(painter, place, Kit.box(x - b, y - b, x + b, y + b), (98, 72, 54))
            Kit.polygon(painter, place, [(x, y - a * 0.3), (x + a * 0.5, y + a * 0.35), (x, y + a * 0.1), (x - a * 0.5, y + a * 0.35)], (110, 180, 96))


class Tool_MakeSeedTray:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "seed_tray.png"), "MenuText": "育苗トレー作成",
                "ToolTip": "種をまいて苗を育てるトレーを作ります。底の穴から押すと苗が抜け、水受けも付けられます。必要な土の量も出ます"}

    def Activated(self):
        dlg = SeedTrayDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("育苗トレー作成", "Seedling Tray"), "SeedTray", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeSeedTray", Tool_MakeSeedTray())

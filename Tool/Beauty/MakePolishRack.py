# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakePolishRack.py
"""マニキュアの瓶を並べる、ひな壇の棚を作る"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.96, 0.94, 0.92)


def plan(v):
    p = dict(v)
    p["step"] = v["bottle"] + 5.0                    # 1段の奥行き
    p["long"] = v["cols"] * (v["bottle"] + v["gap"]) + v["gap"] + 2 * v["wall"]
    p["deep"] = v["rows"] * p["step"] + v["wall"]
    p["tall"] = v["low"] + v["rise"] * (v["rows"] - 1)
    return p


def pieces(p):
    """横から見た形を作る四角: (y0, z0, y1, z1)。手前が y = 0"""
    w, out = p["wall"], []
    for j in range(p["rows"]):
        y, z = p["step"] * j, p["low"] + p["rise"] * j
        out += [(y, 0, y + w, z + p["lip"]), (y, z - w, y + p["step"] + w, z)]
    y = p["step"] * p["rows"]
    return out + [(y, 0, y + w, p["tall"] + p["lip"] + 4)]


def build(p, step=None):
    long = p["long"]
    parts = [Part.makeBox(long, y1 - y0, z1 - z0, vec(-long / 2, y0, z0)) for y0, z0, y1, z1 in pieces(p)]
    for s in (-1, 1):                                # 瓶が横から落ちないようにする、両端の板
        x = -long / 2 if s < 0 else long / 2 - p["wall"]
        for j in range(p["rows"]):
            parts.append(Part.makeBox(p["wall"], p["step"] + p["wall"], p["low"] + p["rise"] * j + p["lip"], vec(x, p["step"] * j, 0)))
    body = Kit.join(parts[0], parts[1:])
    if not p["set"]:                                 # 端の板を下にすると、支えなしで印刷できる
        body.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)
        body.translate(vec(0, 0, long / 2))
    return [("PolishRack", t("マニキュア棚", "Nail polish rack"), body, COLOR)]


class PolishRackDialog(Kit.KitDialog):
    PICTURE = (400, 280)

    def __init__(self, parent=None):
        super(PolishRackDialog, self).__init__(t("マニキュア棚作成", "Nail Polish Rack"), parent)
        self.spin_bottle = self.spin(t("瓶の太さ:", "Bottle width:"), 30, 12, 60, 1)
        self.spin_cols = self.whole(t("横に並ぶ数:", "Across:"), 6, 1, 12)
        self.spin_rows = self.whole(t("段の数:", "Number of steps:"), 3, 1, 6)
        self.spin_gap = self.spin(t("瓶と瓶の間:", "Gap between bottles:"), 2, 0.5, 15, 0.5)
        self.spin_low = self.spin(t("いちばん下の段の高さ:", "Height of the first step:"), 8, 4, 60, 1)
        self.spin_rise = self.spin(t("段ごとに高くする長さ:", "Rise per step:"), 28, 5, 70, 1)
        self.spin_lip = self.spin(t("手前のふちの高さ:", "Front lip height:"), 6, 2, 25, 1)
        self.spin_wall = self.spin(t("板の厚さ:", "Wall thickness:"), 2.4, 1.6, 6, 0.2)
        self.chk_set = self.check(t("立てた形で置く（外すと、印刷の向きに寝かせる）", "Show standing (off = lying down for printing)"), True)
        self.start()

    def values(self):
        return {"bottle": self.spin_bottle.value(), "cols": self.spin_cols.value(), "rows": self.spin_rows.value(), "gap": self.spin_gap.value(), "low": self.spin_low.value(), "rise": self.spin_rise.value(),
                "lip": self.spin_lip.value(), "wall": self.spin_wall.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"{v['cols'] * v['rows']} 本・幅 {p['long']:.0f} × 奥行き {p['deep']:.0f} × 高さ {p['tall'] + v['lip'] + 4:.0f} mm", f"{v['cols'] * v['rows']} bottles, {p['long']:.0f} wide x {p['deep']:.0f} deep x {p['tall'] + v['lip'] + 4:.0f} mm high") + "</b>"]
        notes = [t("直射日光と火の気を避けて置いてください。マニキュアや除光液は燃えやすく、こぼれると樹脂を溶かすことがあります。", "Keep it away from sunlight and flames. Polish and remover are flammable, and spills can dissolve plastic.")]
        if max(p["long"], p["deep"]) > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """横から見た形"""
        p = plan(self.values())
        b = p["bottle"]
        place, _k = Kit.fit([(0, 0), (p["deep"], p["tall"] + b * 2)], width, height)
        for j, c in zip(range(p["rows"]), ((220, 70, 90), (240, 150, 160), (150, 70, 130), (250, 190, 120), (90, 130, 190), (120, 180, 150))):
            y, z = p["step"] * j + p["wall"] + 1, p["low"] + p["rise"] * j
            Kit.polygon(painter, place, Kit.box(y, z, y + b, z + b), c)
            Kit.polygon(painter, place, Kit.box(y + b * 0.3, z + b, y + b * 0.7, z + b * 2), (70, 70, 76))
        for y0, z0, y1, z1 in pieces(p):
            Kit.polygon(painter, place, Kit.box(y0, z0, y1, z1), (226, 220, 214))


class Tool_MakePolishRack:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "polish_rack.png"), "MenuText": "マニキュア棚作成",
                "ToolTip": "マニキュアの瓶を並べる、ひな壇の棚を作ります。瓶の太さと本数、段の高さを決められます"}

    def Activated(self):
        dlg = PolishRackDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("マニキュア棚作成", "Nail Polish Rack"), "PolishRack", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePolishRack", Tool_MakePolishRack())

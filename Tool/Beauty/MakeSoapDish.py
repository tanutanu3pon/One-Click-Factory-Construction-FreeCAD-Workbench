# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakeSoapDish.py
"""水の切れる石けん置きを作る。上の台は外して洗える"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.72, 0.88, 0.86), (0.98, 0.97, 0.94))


def plan(v):
    p = dict(v)
    p["in"] = (v["long"] + 10.0, v["wide"] + 10.0)   # 上の台の大きさ
    p["out"] = (p["in"][0] + 2 * (2.4 + 0.5), p["in"][1] + 2 * (2.4 + 0.5))
    p["round"] = min(p["in"]) * (0.49 if v["oval"] else 0.16)
    p["high"] = 2.4 + v["deep"] + 3.0 + 5.0          # 底・水のたまる所・上の台・ふち
    return p


def build(p, step=None):
    (w, d), (a, b) = p["out"], p["in"]
    dish = Kit.tub(w, d, p["high"], 2.4, 2.4, p["round"] + 2.9)
    if p["spout"]:                                   # 水を流す口。1方向へ低くする
        cut = Part.makeBox(10, 20, p["high"], vec(w / 2 - 10, -10, 2.4 + 1.2))
        dish = Kit.carve(dish, [cut])
    rack = Kit.slab(-a / 2, -b / 2, a, b, 3.0, p["round"])
    n = max(2, int((a - 2 * p["round"] * 0.6 - 6) / 8))
    span = a - 2 * max(p["round"] * 0.6, 8)
    tools, ribs = [], []
    for i in range(n):
        x = span * ((i + 0.5) / n - 0.5)
        reach = b / 2 - 7 - (max(0.0, abs(x) - (a / 2 - p["round"])) * 0.9)
        if reach > 4:
            tools.append(Kit.slab(x - 2, -reach, 4, 2 * reach, 9, 1.9).translated(vec(0, 0, -1)))
        if i:
            x = span * (i / n - 0.5)
            reach = b / 2 - 9 - (max(0.0, abs(x) - (a / 2 - p["round"])) * 0.9)
            if reach > 4:
                ribs.append(Kit.slab(x - 0.9, -reach, 1.8, 2 * reach, 2.5, 0.8).translated(vec(0, 0, 2.5)))                 # 石けんを浮かせる細い山
    rack = Kit.join(Kit.carve(rack, tools), ribs)
    legs = [Part.makeCylinder(3, p["deep"] + 0.5, vec(s * (a / 2 - p["round"] * 0.5 - 5), q * (b / 2 - p["round"] * 0.5 - 5), 2.5 - p["deep"] - 2.5)) for s in (-1, 1) for q in (-1, 1)]
    rack = Kit.join(rack, legs)
    if p["set"]:
        rack.translate(vec(0, 0, 2.4 + p["deep"] + 0.02))
    else:
        rack.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        rack.translate(vec(0, d + 6, 5.0))
    return [("SoapDish", t("受け皿", "Dish"), dish, COLORS[0]), ("SoapDish_Rack", t("上の台", "Rack"), rack, COLORS[1])]


class SoapDishDialog(Kit.KitDialog):
    PICTURE = (400, 260)

    def __init__(self, parent=None):
        super(SoapDishDialog, self).__init__(t("石けん置き作成", "Soap Dish"), parent)
        self.chk_oval = self.check(t("両端を丸くする（外すと、角の丸い四角）", "Rounded ends (off = rounded rectangle)"))
        self.spin_long = self.spin(t("石けんの長さ:", "Soap length:"), 90, 40, 180, 1)
        self.spin_wide = self.spin(t("石けんの幅:", "Soap width:"), 60, 30, 140, 1)
        self.spin_deep = self.spin(t("水のたまる深さ:", "Water depth:"), 10, 4, 40, 1)
        self.chk_spout = self.check(t("横に水を流す口を付ける", "Add a drain spout on one side"))
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"oval": self.chk_oval.isChecked(), "long": self.spin_long.value(), "wide": self.spin_wide.value(), "deep": self.spin_deep.value(), "spout": self.chk_spout.isChecked(), "set": self.chk_set.isChecked()}

    def status(self):
        p = plan(self.values())
        lines = ["<b>" + t(f"外の大きさ {p['out'][0]:.0f} × {p['out'][1]:.0f} × {p['high']:.0f} mm", f"Outside {p['out'][0]:.0f} x {p['out'][1]:.0f} x {p['high']:.0f} mm") + "</b>", t("石けんを細い山で浮かせるので、裏側まで乾き、長持ちします。", "Thin ribs lift the soap so that it dries underneath and lasts longer.")]
        notes = [t("たまった水は、こまめに捨てて洗ってください。熱い湯のかかる所には、PETG が向いています。", "Empty and wash it often. Use PETG where hot water may reach it.")]
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        (w, d), (a, b) = p["out"], p["in"]

        def _round(x, y, r):
            return [(s * (x / 2 - r) + r * math.cos(math.radians(k)), q * (y / 2 - r) + r * math.sin(math.radians(k))) for s, q, k0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)) for k in range(k0, k0 + 91, 15)]
        place, _k = Kit.fit([(-w / 2, -d / 2), (w / 2, d / 2)], width, height)
        Kit.polygon(painter, place, _round(w, d, p["round"] + 2.9), (184, 224, 220))
        Kit.polygon(painter, place, _round(a, b, p["round"]), (250, 247, 240))
        n = max(2, int((a - 2 * p["round"] * 0.6 - 6) / 8))
        span = a - 2 * max(p["round"] * 0.6, 8)
        for i in range(n):
            x = span * ((i + 0.5) / n - 0.5)
            reach = b / 2 - 7 - max(0.0, abs(x) - (a / 2 - p["round"])) * 0.9
            if reach > 4:
                Kit.polygon(painter, place, Kit.box(x - 2, -reach, x + 2, reach), (150, 200, 196))


class Tool_MakeSoapDish:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "soap_dish.png"), "MenuText": "石けん置き作成",
                "ToolTip": "水の切れる石けん置きを作ります。上の台は外して洗え、横に水を流す口も付けられます"}

    def Activated(self):
        dlg = SoapDishDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("石けん置き作成", "Soap Dish"), "SoapDish", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeSoapDish", Tool_MakeSoapDish())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Aquarium/MakeAirPumpCase.py
"""水槽の空気入れ（エアーポンプ）を入れるケースを作る。熱を逃がす穴と、ホース・電源コードの出口が付く"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

RIM = 5.0               # ふたがかぶる、ふちの高さ
FIT = 0.3               # ふたとふちのすき間（片側）


def plan(v):
    p = dict(v)
    p["in_w"], p["in_d"], p["in_h"] = v["wide"] + 2 * v["pad"], v["deep"] + 2 * v["pad"], v["tall"] + 2 * v["pad"]
    p["out_w"], p["out_d"] = p["in_w"] + 2 * v["wall"], p["in_d"] + 2 * v["wall"]
    p["top"] = v["wall"] + p["in_h"]                    # ふたが乗る高さ（ふちは、この上に出る）
    p["eave"] = 5.0 if v["roof"] else 0.0
    p["lid"] = p["out_d"] / 2 + p["eave"] if v["roof"] else RIM + 3.0
    return p


def vents(p):
    """左右の面の、縦長の穴。(y, 下, 長さ)"""
    long = p["in_h"] * 0.5
    room = p["in_d"] - 16.0
    n = max(1, int(room // 9.0))
    return [((i - (n - 1) / 2) * 9.0, p["wall"] + p["in_h"] * 0.25, long) for i in range(n)]


def build(p, step=None):
    w, d, wall, top = p["out_w"], p["out_d"], p["wall"], p["top"]
    r = 6.0
    body = Kit.slab(-w / 2, -d / 2, w, d, top, r)
    half = wall / 2                                     # ふちは、壁の内側の半分の厚さ
    body = Kit.join(body, [Kit.slab(-w / 2 + half, -d / 2 + half, w - 2 * half, d - 2 * half, top + RIM - FIT, r - half)])
    tools = [Kit.slab(-p["in_w"] / 2, -p["in_d"] / 2, p["in_w"], p["in_d"], top + RIM, max(1.0, r - wall)).translated(vec(0, 0, wall))]
    for y, z, long in vents(p):
        tools.append(Part.makeBox(w + 4, 4.0, long, vec(-w / 2 - 2, y - 2.0, z)))
    # ホースとコードは、上から入れられるように切り欠きにする（プラグが通らなくてもよい）
    for x, y, wide in ((-p["in_w"] / 4, -d / 2 - 2, p["tube"]), (p["in_w"] / 4, d / 2 - wall - 2, p["cord"])):
        low = max(wall + 6.0, top - max(18.0, wide * 2))
        tools.append(Part.makeBox(wide, wall + 4, top + RIM + 2 - low, vec(x - wide / 2, y, low)))
        tools.append(Part.makeCylinder(wide / 2, wall + 4, vec(x, y, low), vec(0, 1, 0)))
    body = Kit.carve(body, tools)
    if step:
        step(55)
    # ふた。下の面に、ふちが入るくぼみがある
    e = p["eave"]
    if p["roof"]:
        a, h = d / 2 + e, p["lid"]
        side = [vec(-w / 2 - e, -a, 0), vec(-w / 2 - e, a, 0), vec(-w / 2 - e, 0, h)]
        lid = Part.Face(Part.makePolygon(side + side[:1])).extrude(vec(w + 2 * e, 0, 0))
        b, g = p["in_d"] / 2, p["in_d"] / 2
        room = [vec(-p["in_w"] / 2, -b, RIM - 0.01), vec(-p["in_w"] / 2, b, RIM - 0.01), vec(-p["in_w"] / 2, 0, RIM - 0.01 + g)]
        cut = [Part.Face(Part.makePolygon(room + room[:1])).extrude(vec(p["in_w"], 0, 0))]
        hole = min(6.0, d * 0.08)                       # 屋根の横の丸窓。たまった熱が、ここから抜ける
        cut.append(Part.makeCylinder(hole, w + 2 * e + 4, vec(-w / 2 - e - 2, 0, RIM + g * 0.4), vec(1, 0, 0)))
    else:
        lid = Kit.slab(-w / 2, -d / 2, w, d, p["lid"], r)
        n = max(1, int((p["in_w"] - 20) // 10))
        cut = [Part.makeBox(4.0, p["in_d"] * 0.6, p["lid"] + 4, vec((i - (n - 1) / 2) * 10 - 2, -p["in_d"] * 0.3, -2)) for i in range(n)]
    pocket = half - FIT
    cut.append(Kit.slab(-w / 2 + pocket, -d / 2 + pocket, w - 2 * pocket, d - 2 * pocket, RIM + 0.01, r - pocket))
    lid = Kit.carve(lid, cut).translated(vec(0, 0, top))
    color = (0.80, 0.36, 0.28) if p["roof"] else (0.55, 0.66, 0.74)
    return [("AirPumpCase", t("ケースの本体", "Case"), body, (0.93, 0.92, 0.86)), ("AirPumpCase_Lid", t("ふた", "Lid"), lid, color)]


class AirPumpCaseDialog(Kit.KitDialog):
    def __init__(self, parent=None):
        super(AirPumpCaseDialog, self).__init__(t("空気入れ（エアーポンプ）のケース作成", "Air Pump Case"), parent)
        self.spin_wide = self.spin(t("ポンプの幅:", "Pump width:"), 100, 30, 300, 5)
        self.spin_deep = self.spin(t("ポンプの奥行:", "Pump depth:"), 60, 30, 200, 5)
        self.spin_tall = self.spin(t("ポンプの高さ:", "Pump height:"), 55, 20, 200, 5)
        self.spin_pad = self.spin(t("まわりのすき間（スポンジの厚さ）:", "Gap around it (foam thickness):"), 10, 5, 30, 1)
        self.spin_wall = self.spin(t("壁の厚み:", "Wall thickness:"), 2.8, 2.4, 6.0, 0.4)
        self.spin_tube = self.spin(t("ホースの出口の幅:", "Tube outlet width:"), 7, 4, 30, 0.5)
        self.spin_cord = self.spin(t("電源コードの出口の幅:", "Cord outlet width:"), 7, 4, 30, 0.5)
        self.combo_roof = self.combo(t("ふたの形:", "Lid:"), [t("家の屋根", "House roof"), t("平ら", "Flat")])
        self.start()

    def values(self):
        return {"wide": self.spin_wide.value(), "deep": self.spin_deep.value(), "tall": self.spin_tall.value(), "pad": self.spin_pad.value(), "wall": self.spin_wall.value(),
                "tube": self.spin_tube.value(), "cord": self.spin_cord.value(), "roof": self.combo_roof.currentIndex() == 0}

    def status(self):
        p = plan(self.values())
        lines = [t(f"<b>大きさ: 幅 {p['out_w'] + 2 * p['eave']:.0f} × 奥行 {p['out_d'] + 2 * p['eave']:.0f} × 高さ {p['top'] + p['lid']:.0f} mm</b>",
                   f"<b>Size: {p['out_w'] + 2 * p['eave']:.0f} wide x {p['out_d'] + 2 * p['eave']:.0f} deep x {p['top'] + p['lid']:.0f} mm high</b>"),
                 t("ポンプを測って入れてください。すき間にスポンジを敷くと、ふるえる音が小さくなります。", "Enter your pump's size. Foam in the gap reduces the hum."),
                 t("印刷は、本体はこのまま、平らなふたは裏返し、屋根はこのままの向きで。", "Print the case and the roof as shown, and the flat lid upside down.")]
        notes = [t("ポンプは熱を持ちます。横と上の穴をふさがないでください。説明書に「おおわないこと」とあるポンプには使わないでください。",
                   "The pump gets warm. Do not block the openings, and do not use a case if the pump manual says not to cover it."),
                 t("水がかからず、水面より高い所に置いてください。低い所に置くときは、逆止弁を付けてください。", "Keep it dry and above the water level. If it must sit lower, fit a check valve.")]
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        w, top, e = p["out_w"] / 2, p["top"], p["eave"]
        place, _k = Kit.fit([(-w - e, 0), (w + e, top + p["lid"])], width, height)
        Kit.polygon(painter, place, [(-w, 0), (w, 0), (w, top), (-w, top)], (238, 234, 220))
        Kit.polygon(painter, place, [(-w + p["wall"], p["wall"]), (w - p["wall"], p["wall"]), (w - p["wall"], top), (-w + p["wall"], top)], (250, 250, 250))
        a, b = p["wide"] / 2, p["wall"] + p["pad"]
        Kit.polygon(painter, place, [(-a, b), (a, b), (a, b + p["tall"]), (-a, b + p["tall"])], (90, 110, 130))
        Kit.polygon(painter, place, [(-w - e, top), (w + e, top), (w + e, top + p["lid"]), (-w - e, top + p["lid"])], (204, 92, 71) if p["roof"] else (140, 168, 188))


class Tool_MakeAirPumpCase:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "air_pump_case.png"), "MenuText": "空気入れ（エアーポンプ）のケース作成", "ToolTip": "水槽の空気入れを入れるケースを作ります。熱を逃がす穴と、ホース・電源コードの出口が付きます"}

    def Activated(self):
        dlg = AirPumpCaseDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("空気入れ（エアーポンプ）のケース作成", "Air Pump Case"), "AirPumpCase", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeAirPumpCase", Tool_MakeAirPumpCase())

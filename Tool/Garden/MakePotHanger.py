# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakePotHanger.py
"""小さな植木鉢を、壁やフェンスに掛ける輪を作る"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.42, 0.44, 0.48)
SCREW, FENCE = range(2)


def plan(v):
    p = dict(v)
    p["r"] = v["pot"] / 2 + 1.0
    p["out"] = p["r"] + v["wall"]
    p["y"] = p["out"] + 4.0                          # 取り付ける面から、輪の中心まで
    p["wide"] = max(44.0, p["out"] * 1.1)
    p["tall"] = v["ring"] + (34.0 if v["kind"] == SCREW else max(34.0, v["hook"] + 10))
    return p


def build(p, step=None):
    """取り付ける面が y = 0、輪は手前（-y）。輪の下の面を下にして印刷できる"""
    w, tall, high, thick = p["wide"], p["tall"], p["ring"], 5.0
    parts = [Part.makeCylinder(p["out"], high, vec(0, -p["y"], 0)), Part.makeBox(w * 0.7, p["y"], high, vec(-w * 0.35, -p["y"], 0))]
    for s in (-1, 1):                                # 板を支える三角
        x = s * w * 0.35 - (4 if s > 0 else 0)
        ring = [vec(x, -thick + 0.5, high - 0.5), vec(x, -thick - 14, high - 0.5), vec(x, -thick + 0.5, high + 22)]
        parts.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(4, 0, 0)))
    if p["kind"] == FENCE:                           # フェンスの上の横棒へ、かぶせるかぎ
        gap = p["rail"] + 0.6
        parts += [Part.makeBox(w, gap + 2 * thick - 1, thick, vec(-w / 2, -thick, tall - 0.01)), Part.makeBox(w, thick, p["hook"] + thick, vec(-w / 2, gap, tall - p["hook"]))]
    body = Kit.join(Part.makeBox(w, thick, tall, vec(-w / 2, -thick, 0)), parts)
    tools = [Part.makeCylinder(p["r"], tall + 2, vec(0, -p["y"], -1))]
    if p["kind"] == SCREW:
        for x, z in ((-w / 2 + 8, high + 10), (w / 2 - 8, high + 10), (0.0, tall - 8)):
            tools += [Part.makeCylinder(2.2, thick + 4, vec(x, 2, z), vec(0, -1, 0)), Part.makeCone(2.2, 4.6, 2.4, vec(x, -thick + 2.39, z), vec(0, -1, 0))]
    return [("PotHanger", t("鉢を掛ける輪", "Pot hanger"), Kit.carve(body, tools), COLOR)]


class PotHangerDialog(Kit.KitDialog):
    PICTURE = (380, 300)

    def __init__(self, parent=None):
        super(PotHangerDialog, self).__init__(t("壁掛け鉢ホルダー作成", "Hanging Pot Holder"), parent)
        self.combo_kind = self.combo(t("取り付け方:", "Mounting:"), [t("壁にねじで留める", "Screwed to the wall"), t("フェンスに掛ける", "Hooked over a fence")])
        self.spin_pot = self.spin(t("鉢の、ふちのすぐ下の太さ:", "Pot diameter just below the rim:"), 85, 40, 200, 1)
        self.spin_ring = self.spin(t("輪の高さ:", "Ring height:"), 12, 8, 40, 1)
        self.spin_wall = self.spin(t("輪の厚さ:", "Ring thickness:"), 5, 3, 12, 0.5)
        self.spin_rail = self.spin(t("フェンスの横棒の厚さ:", "Fence rail thickness:"), 20, 2, 80, 1)
        self.spin_hook = self.spin(t("かぎの深さ:", "Hook depth:"), 30, 10, 80, 1)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "pot": self.spin_pot.value(), "ring": self.spin_ring.value(), "wall": self.spin_wall.value(), "rail": self.spin_rail.value(), "hook": self.spin_hook.value()}

    def status(self):
        v = self.values()
        for box in (self.spin_rail, self.spin_hook):
            box.setEnabled(v["kind"] == FENCE)
        p = plan(v)
        lines = ["<b>" + t(f"輪の中の直径 {2 * p['r']:.0f} mm・手前へ {p['y'] + p['out']:.0f} mm 出ます", f"Ring opening {2 * p['r']:.0f} mm, sticks out {p['y'] + p['out']:.0f} mm") + "</b>", t("鉢を上から入れ、ふちを輪に引っかけます。", "Drop the pot in from above so that its rim rests on the ring.")]
        if v["kind"] == SCREW:
            lines.append(t("直径 4 mm の皿ねじ 3 本で、下地のある所に留めます。", "Fix it into solid backing with three countersunk 4 mm screws."))
        notes = [t("人の通る所の上や、道路の側には掛けないでください。水やりの後の重さ（4号鉢で約 1 kg）にも耐えるか、手で引いて確かめてください。", "Do not hang it above people or over a road. Pull on it to check that it holds the pot after watering (about 1 kg for a 12 cm pot).")]
        notes.append(t("夏の日なたでは、PLA は柔らかくなります。PETG か ASA で印刷してください。", "PLA softens in the summer sun. Print in PETG or ASA."))
        if max(2 * p["out"], p["y"] + p["out"]) > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """横から見た形"""
        p = plan(self.values())
        y1, tall, high = p["y"] + p["out"], p["tall"], p["ring"]
        pot = p["pot"] / 2
        back = (p["rail"] + 6 if p["kind"] == FENCE else 6)
        place, _k = Kit.fit([(-back, -pot * 1.5), (y1, tall + 6)], width, height)
        c = p["y"]
        Kit.polygon(painter, place, [(c - pot * 0.68, -pot * 1.5), (c + pot * 0.68, -pot * 1.5), (c + pot, high + 2), (c - pot, high + 2)], (206, 128, 92))
        Kit.polygon(painter, place, Kit.box(c - pot - 3, high, c + pot + 3, high + 12), (206, 128, 92))
        grey = (140, 146, 156)
        if p["kind"] == FENCE:
            Kit.polygon(painter, place, Kit.box(-p["rail"], tall - p["hook"] - 20, 0, tall), (214, 196, 160))
            Kit.polygon(painter, place, Kit.box(-p["rail"] - 5, tall, 5, tall + 5), grey)
            Kit.polygon(painter, place, Kit.box(-p["rail"] - 5, tall - p["hook"], -p["rail"], tall + 5), grey)
        else:
            Kit.polygon(painter, place, Kit.box(-6, -pot * 1.5, 0, tall + 6), (226, 222, 214))
        Kit.polygon(painter, place, Kit.box(0, 0, 5, tall), grey)
        Kit.polygon(painter, place, Kit.box(5, 0, y1, high), grey)


class Tool_MakePotHanger:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pot_hanger.png"), "MenuText": "壁掛け鉢ホルダー作成",
                "ToolTip": "小さな植木鉢を、壁やフェンスに掛ける輪を作ります。ねじで留める形と、フェンスにかぶせる形があります"}

    def Activated(self):
        dlg = PotHangerDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("壁掛け鉢ホルダー作成", "Hanging Pot Holder"), "PotHanger", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePotHanger", Tool_MakePotHanger())

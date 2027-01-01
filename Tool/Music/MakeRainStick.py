# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Music/MakeRainStick.py
"""傾けると雨のような音がする楽器、レインスティックを作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.40, 0.66, 0.58), (0.94, 0.76, 0.42))
WALL = 2.0


def plan(v):
    p = dict(v)
    p["r"] = v["wide"] / 2
    p["rods"] = [(8.0 + v["gap"] * i, math.radians(v["turn"] * i)) for i in range(int((v["long"] - 20.0) / v["gap"]) + 1)]                                    # 中の棒の高さと向き
    return p


def tube(p):
    """底の付いた筒。中を、細い棒がらせんに横切る"""
    r, long = p["r"], p["long"]
    body = Kit.carve(Part.makeCylinder(r + WALL, long), [Part.makeCylinder(r, long, vec(0, 0, 2.0))])
    rods = []
    for z, a in p["rods"]:
        d = vec(math.cos(a), math.sin(a), 0)
        for off in (-0.36, 0.36):                    # 中心をはさむ2本
            x, y = -d.y * off * r, d.x * off * r
            half = math.sqrt(r * r - (off * r) ** 2) + WALL * 0.5
            rods.append(Part.makeCylinder(p["rod"] / 2, 2 * half, vec(x - d.x * half, y - d.y * half, z + 2.0), d))
    return Kit.join(body, rods)


def build(p, step=None):
    body = tube(p)
    if step:
        step(80)
    r, long = p["r"], p["long"]
    cap = Kit.join(Part.makeCylinder(r + WALL, 2.4), [Part.makeCylinder(r - 0.15, 8).cut(Part.makeCylinder(r - 2.0, 10, vec(0, 0, -1))).translated(vec(0, 0, 2.3))])
    if p["set"]:
        cap.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        cap.translate(vec(0, 0, long + 2.42))
    else:
        cap.translate(vec(2 * r + 14, 0, 0))
    return [("RainStick_Tube", t("筒", "Tube body"), body, COLORS[0]), ("RainStick_Cap", t("ふた（接着する）", "Cap (glue on)"), cap, COLORS[1])]


class RainStickDialog(Kit.KitDialog):
    PICTURE = (460, 180)

    def __init__(self, parent=None):
        super(RainStickDialog, self).__init__(t("レインスティック作成", "Rain Stick"), parent)
        self.spin_wide = self.spin(t("筒の内側の太さ:", "Inside diameter:"), 34, 18, 70, 1)
        self.spin_long = self.spin(t("筒の長さ:", "Length:"), 200, 80, 350, 10)
        self.spin_gap = self.spin(t("中の棒の間隔（小さいほど長く鳴る）:", "Rod spacing (smaller = longer sound):"), 8, 5, 25, 0.5)
        self.spin_turn = self.spin(t("棒を回していく角度:", "Turn between rods:"), 50, 15, 90, 5, "°", 0)
        self.spin_rod = self.spin(t("棒の太さ:", "Rod thickness:"), 2, 1.2, 4, 0.2)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"wide": self.spin_wide.value(), "long": self.spin_long.value(), "gap": self.spin_gap.value(), "turn": self.spin_turn.value(), "rod": self.spin_rod.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        room = math.pi * p["r"] ** 2 * v["long"] / 1000
        lines = ["<b>" + t(f"中の棒 {2 * len(p['rods'])} 本・入れる粒 約 {room * 0.12:.0f} mL", f"{2 * len(p['rods'])} rods, fill with about {room * 0.12:.0f} mL") + "</b>", t("米・小豆・ビーズなどを入れて、ふたを接着します。ゆっくり傾けると、雨の音がします。", "Put in rice, beans or beads and glue on the cap. Tilt it slowly to hear the rain."),
                 t("動画のこつ: 米、小豆、ビーズ、BB弾で音がまったく変わります。目をつぶって聞くASMRの動画にも向いています。", "Video idea: rice, beans, beads and plastic pellets all sound different. Great for ASMR videos, too.")]
        notes = [t("ふたは、しっかり接着してください。粒がこぼれると、小さな子が飲み込むおそれがあります。", "Glue the cap firmly. Spilled grains are a choking hazard for small children.")]
        if v["long"] > 210:
            notes.append(t("プリンターの高さに収まるか、確かめてください。", "Check that it fits the height of your printer."))
        if v["gap"] < v["rod"] + 3:
            notes.append(t("棒の間が狭くて、粒が詰まることがあります。", "The rods are so close that grains may jam."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """横にした断面"""
        p = plan(self.values())
        r, long = p["r"], p["long"]
        place, _k = Kit.fit([(0, -r - WALL), (long + 3, r + WALL)], width, height)
        Kit.polygon(painter, place, Kit.box(0, -r - WALL, long, r + WALL), (136, 190, 176))
        Kit.polygon(painter, place, Kit.box(2, -r, long, r), (250, 250, 246))
        for z, a in p["rods"]:
            for off in (-0.36, 0.36):
                y0, y1 = math.cos(a) * r * 0.93, off * r * math.sin(a)
                Kit.polygon(painter, place, Kit.ribbon([(z + 2, y1 - y0 - 0.5), (z + 2, y1 + y0 + 0.5)], p["rod"]), (136, 190, 176))
        for i in range(26):
            Kit.polygon(painter, place, Kit.circle(4 + (i * 37 % 100) * long * 0.0022, -r + 2 + (i * 53 % 17) * r / 30, 1.1, 10), (220, 170, 80))
        Kit.polygon(painter, place, Kit.box(long, -r - WALL, long + 2.4, r + WALL), (244, 206, 130))


class Tool_MakeRainStick:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "rain_stick.png"), "MenuText": "レインスティック作成",
                "ToolTip": "傾けると雨のような音がする楽器を作ります。中の棒の並びで、鳴る長さが変わります"}

    def Activated(self):
        dlg = RainStickDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("レインスティック作成", "Rain Stick"), "RainStick", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeRainStick", Tool_MakeRainStick())

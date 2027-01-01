# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Aquarium/MakeFishFeeder.py
"""1日分ずつえさを落とす、えさやりダイヤルを作る。手で回すか、小さなモーターで回す"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.30, 0.60, 0.76), (0.96, 0.66, 0.30), (0.88, 0.94, 0.97))
FLOOR, WALL = 2.4, 2.0


def plan(v):
    p = dict(v)
    p["r"] = v["wide"] / 2                           # 回る皿の外の半径
    p["hub"] = 9.0
    p["cell"] = 360.0 / v["days"]
    p["rim"] = p["r"] + 0.6 + WALL                   # 台の外の半径
    p["room"] = math.pi * ((p["r"] - 2) ** 2 - (p["hub"] + 1.5) ** 2) / v["days"] * v["deep"] / 1000
    return p


def wedge(p, half, r0, r1, high, z, at=0.0):
    """扇形の柱。at の向きが中心"""
    m = max(2, int(half / 4))
    arc = [math.radians(at - half + 2 * half * i / m) for i in range(m + 1)]
    return Kit.plate([(r1 * math.cos(a), r1 * math.sin(a)) for a in arc] + [(r0 * math.cos(a), r0 * math.sin(a)) for a in arc[::-1]], high, z)


def base(p):
    """床に、えさの落ちる穴が1つ（+x の側）。下に、水槽のふちへ掛ける溝"""
    rim, deep = p["rim"], p["deep"]
    body = Part.makeCylinder(rim, FLOOR + deep + 1.0)
    body = Kit.carve(body, [Part.makeCylinder(rim - WALL, deep + 3, vec(0, 0, FLOOR))])
    parts, tools = [], [wedge(p, p["cell"] / 2 - 3.0, p["hub"] + 3, p["r"] - 3, FLOOR + 2, -1)]
    glass = p["glass"] + 0.6
    x = -(23.0 + glass / 2 + 4.0)
    hook = Part.makeBox(glass + 8.0, 44.0, 20.5, vec(x - glass / 2 - 4.0, -22.0, -20.0))
    hook = hook.cut(Part.makeBox(glass, 46.0, 18.0, vec(x - glass / 2, -23.0, -21.0)))
    parts.append(hook)
    if p["motor"]:                                   # 28BYJ-48: 軸は胴の中心から 8 mm、取り付け穴は 35 mm 間隔
        tools.append(Part.makeCylinder(4.8, FLOOR + 2, vec(0, 0, -1)))
        for s in (-1, 1):
            parts.append(Part.makeCylinder(4.0, 5.0, vec(s * 17.5, -8.0, -4.5)))
            tools.append(Part.makeCylinder(1.6, 9.0, vec(s * 17.5, -8.0, -5.5)))
    else:
        parts.append(Part.makeCylinder(3.0, FLOOR + deep * 0.7))
    return Kit.carve(Kit.join(body, parts), tools)


def dial(p):
    """底のない、仕切りだけの皿。まん中につまみ"""
    r, hub, deep = p["r"], p["hub"], p["deep"]
    ring = Part.makeCylinder(r, deep).cut(Part.makeCylinder(r - 2.0, deep + 2, vec(0, 0, -1)))
    parts = [Part.makeCylinder(hub, deep), Part.makeCylinder(hub - 3.0, deep + 6.0), Part.makeCylinder(hub, 9.0, vec(0, 0, deep + 5.0))]
    for i in range(p["days"]):
        wall = Part.makeBox(r - hub + 0.5, 1.6, deep, vec(hub - 1.0, -0.8, 0))
        wall.rotate(vec(0, 0, 0), vec(0, 0, 1), p["cell"] * (i + 0.5))
        parts.append(wall)
    body = Kit.join(ring, parts)
    if p["motor"]:                                   # 直径 5 mm、平らな面の間が 3 mm の軸
        shaft = Part.makeCylinder(2.6, 8.0, vec(0, 0, -1)).common(Part.makeBox(3.2, 10, 20, vec(-1.6, -5, -5)))
        return Kit.carve(body, [shaft])
    return Kit.carve(body, [Part.makeCylinder(3.3, deep * 0.7 + 1.5, vec(0, 0, -1))])


def cover(p):
    """ふた。えさを入れる窓が、落ちる穴の反対側（-x）にある"""
    rim = p["rim"]
    top = Part.makeCylinder(rim + 2.3, 2.0)
    skirt = Part.makeCylinder(rim + 2.3, 7.0).cut(Part.makeCylinder(rim + 0.3, 9.0, vec(0, 0, -1)))
    return Kit.carve(Kit.join(top, [skirt]), [Part.makeCylinder(p["hub"] - 2.5, 5, vec(0, 0, -1)), wedge(p, p["cell"] / 2 - 2.0, p["hub"] + 3, p["r"] - 3, 4, -1, 180.0)])


def build(p, step=None):
    one, two, three = base(p), dial(p), cover(p)
    if p["set"]:
        two.translate(vec(0, 0, FLOOR + 0.3))
        three.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        three.translate(vec(0, 0, FLOOR + p["deep"] + 1.0 + 2.05 + p["lift"]))
    else:
        one.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        one.translate(vec(0, 0, FLOOR + p["deep"] + 1.0))
        gap = 2 * p["rim"] + 10
        two.translate(vec(gap, 0, 0))
        three.translate(vec(2 * gap, 0, 0))
    return [("FishFeeder_Base", t("台", "Base"), one, COLORS[0]), ("FishFeeder_Dial", t("回る皿", "Dial"), two, COLORS[1]), ("FishFeeder_Cover", t("ふた", "Lid"), three, COLORS[2], 40)]


class FishFeederDialog(Kit.KitDialog):
    PICTURE = (340, 320)

    def __init__(self, parent=None):
        super(FishFeederDialog, self).__init__(t("えさやりダイヤル作成", "Fish Feeder Dial"), parent)
        self.spin_days = self.whole(t("仕切りの数（1つは空けておく）:", "Compartments (keep one empty):"), 8, 4, 22)
        self.spin_wide = self.spin(t("皿の大きさ:", "Dial diameter:"), 90, 72, 180, 2)
        self.spin_deep = self.spin(t("仕切りの深さ:", "Compartment depth:"), 12, 6, 40, 1)
        self.spin_glass = self.spin(t("水槽のガラスの厚さ:", "Aquarium glass thickness:"), 5, 2, 20, 0.5)
        self.chk_motor = self.check(t("モーター（28BYJ-48）で回す", "Drive it with a 28BYJ-48 motor"))
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"days": self.spin_days.value(), "wide": self.spin_wide.value(), "deep": self.spin_deep.value(), "glass": self.spin_glass.value(), "motor": self.chk_motor.isChecked(), "set": self.chk_set.isChecked(), "lift": 0.0}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"{v['days'] - 1} 回分・1回に 約 {p['room']:.1f} mL まで", f"{v['days'] - 1} feedings, up to about {p['room']:.1f} mL each") + "</b>", t(f"水槽のふちに掛けます。{p['cell']:.0f}° 回すごとに、1回分が穴から落ちます。", f"Hang it on the rim of the aquarium. Each {p['cell']:.0f}° turn drops one portion through the hole."),
                 t("動画のこつ: 毎回同じ場所に落ちるので、魚が集まる様子をきれいに撮れます。色の違うえさを入れて、どれに集まるか比べるのもおすすめです。", "Video idea: the food always lands in the same spot, so it is easy to film the fish gathering. Try different foods and see which one they prefer.")]
        notes = [t("えさが湿ると固まって落ちなくなります。乾いた粒のえさを使い、留守にする前に数日試してください。", "Damp food clumps and will not drop. Use dry pellets, and test it for a few days before going away.")]
        if v["motor"]:
            notes.append(t("モーターと基板に水がかからないようにしてください。電源は 5 V の物だけを使い、ぬれた手で触らないでください。", "Keep the motor and electronics dry. Use a 5 V supply only, and never touch them with wet hands."))
        notes.append(t("印刷の向きでは、台のつめのまわりに支えがいりません。えさに触れる所は、よく洗ってから使ってください。", "In the print layout the base needs no supports. Wash all parts well before use."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """上から見た形"""
        p = plan(self.values())
        r, hub, rim = p["r"], p["hub"], p["rim"]
        place, _k = Kit.fit([(-rim, -rim), (rim, rim)], width, height)
        Kit.polygon(painter, place, Kit.circle(0, 0, rim, 60), (128, 184, 210))
        for i in range(p["days"]):
            a0, a1 = math.radians(p["cell"] * (i - 0.5) + 1.5), math.radians(p["cell"] * (i + 0.5) - 1.5)
            arc = [a0 + (a1 - a0) * k / 8 for k in range(9)]
            Kit.polygon(painter, place, [((r - 2) * math.cos(a), (r - 2) * math.sin(a)) for a in arc] + [((hub + 1) * math.cos(a), (hub + 1) * math.sin(a)) for a in arc[::-1]], (60, 90, 110) if i == 0 else (252, 224, 184))
            if i:
                for k in range(5):
                    a = a0 + (a1 - a0) * (0.25 + 0.12 * k)
                    Kit.polygon(painter, place, Kit.circle((r * (0.55 + 0.07 * (k % 3))) * math.cos(a), (r * (0.55 + 0.07 * (k % 3))) * math.sin(a), 1.4, 10), (200, 110, 50))
        Kit.polygon(painter, place, Kit.circle(0, 0, hub), (244, 170, 90))


class Tool_MakeFishFeeder:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "fish_feeder.png"), "MenuText": "えさやりダイヤル作成",
                "ToolTip": "1回分ずつえさを落とす、えさやりダイヤルを作ります。手で回すほか、小さなモーターを付けて自動にもできます"}

    def Activated(self):
        dlg = FishFeederDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("えさやりダイヤル作成", "Fish Feeder Dial"), "FishFeeder", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeFishFeeder", Tool_MakeFishFeeder())

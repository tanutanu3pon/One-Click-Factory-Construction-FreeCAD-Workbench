# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Music/MakeRattle.py
"""振り回すと大きな音の出る、ガラガラ（ラチェット）を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.90, 0.40, 0.30), (0.96, 0.80, 0.34), (0.34, 0.58, 0.80))
SIDE = 5.0                                           # 枠の板の厚さ
HEX = 9.0                                            # 軸の六角の二面幅


def six(d, high, z=0.0):
    r = d / math.sqrt(3)
    return Kit.plate([(r * math.cos(math.radians(60 * i)), r * math.sin(math.radians(60 * i))) for i in range(6)], high, z)


def plan(v):
    p = dict(v)
    p["r"] = v["gear"] / 2
    p["deep"] = min(4.0, p["r"] * 0.28)              # 歯の深さ
    p["gap"] = v["wide"] + 2.0                       # 枠の板の間
    p["high"] = max(v["wide"] + 8.0, HEX + 9.0, 22.0)                                     # 枠の奥行き（印刷のときの高さ）
    p["bite"] = p["r"] - p["deep"] * 0.65            # 板の先の位置
    p["clamp"] = 24.0                                # 板を差し込む深さ
    p["far"] = p["bite"] + v["tongue"]               # 差し込み口の位置
    p["end"] = p["far"] + p["clamp"] + 6.0
    return p


def gear_ring(p):
    points, n = [], p["teeth"]
    for i in range(n):
        a = 2 * math.pi * i / n
        w = 2 * math.pi / n
        for f, q in ((0.0, p["r"]), (0.16, p["r"]), (0.55, p["r"] - p["deep"]), (0.68, p["r"] - p["deep"])):
            points.append((q * math.cos(a + w * f), q * math.sin(a + w * f)))
    return points


def frame(p):
    """コの字の枠。軸は z の向き。y の面を下にして印刷する"""
    gap, far, end, h = p["gap"], p["far"], p["end"], p["high"]
    back = -(HEX / math.sqrt(3) + 9.0)
    whole = gap + 2 * SIDE
    ring = [(back, 0), (end, 0), (end, whole), (back, whole), (back, whole - SIDE), (far - 4, whole - SIDE), (far, whole - SIDE - 4), (far, SIDE + 4), (far - 4, SIDE), (back, SIDE)]
    points = [vec(x, -h / 2, z) for x, z in ring]
    body = Part.Face(Part.makePolygon(points + points[:1])).extrude(vec(0, h, 0))
    hole = HEX / math.sqrt(3) + 0.5
    return Kit.carve(body, [Part.makeCylinder(hole, whole + 2, vec(0, 0, -1)), Part.makeBox(p["clamp"] + 1, p["thick"] + 0.25, p["wide"] + 0.5, vec(far - 1, -p["thick"] / 2 - 0.125, whole / 2 - p["wide"] / 2 - 0.25))])


def build(p, step=None):
    whole = p["gap"] + 2 * SIDE
    gear = Kit.carve(Kit.plate(gear_ring(p), p["wide"]), [six(HEX + 0.3, p["wide"] + 2, -1)])
    tongue = Part.makeBox(p["clamp"] + p["tongue"] - 0.5, p["thick"], p["wide"], vec(p["bite"], -p["thick"] / 2, 0))
    grip = [(0, 0)] + [(p["grip"] / 2 * (0.84 + 0.16 * math.cos(2 * math.pi * 3 * i / 30)), p["hand"] * i / 30) for i in range(31)] + [(0, p["hand"])]
    points = [vec(r, 0, z) for r, z in grip]
    handle = Part.Face(Part.makePolygon(points + points[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)
    handle = Kit.join(handle, [six(HEX, whole + 7.0, p["hand"] - 0.5)])
    cap = Kit.carve(Part.makeCylinder(HEX * 0.95, 8.0), [six(HEX + 0.15, 8.0, 2.0)])
    body = frame(p)
    mid = SIDE + 1.0
    if p["set"]:
        gear.translate(vec(0, 0, mid))
        gear.rotate(vec(0, 0, 0), vec(0, 0, 1), 360.0 / p["teeth"] * 0.385)
        tongue.translate(vec(0, 0, mid))
        handle.translate(vec(0, 0, -p["hand"] - 0.5))
        cap.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        cap.translate(vec(0, 0, whole + 0.5 + 8.0))
    else:
        body.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
        body.translate(vec(0, 0, p["high"] / 2))
        tongue.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
        tongue.translate(vec(0, 2 * p["wide"] + 16, p["thick"] / 2))
        gear.translate(vec(0, 2 * p["r"] + 2 * p["wide"] + 24, 0))
        handle.translate(vec(3 * p["r"] + 10, 2 * p["r"] + 2 * p["wide"] + 24, 0))
        cap.translate(vec(5 * p["r"] + 24, 2 * p["r"] + 2 * p["wide"] + 24, 0))
    return [("Rattle_Frame", t("枠", "Frame"), body, COLORS[0]), ("Rattle_Gear", t("歯車", "Gear"), gear, COLORS[1]), ("Rattle_Tongue", t("音を出す板", "Clapper blade"), tongue, COLORS[1]), ("Rattle_Handle", t("持ち手", "Handle"), handle, COLORS[2]),
            ("Rattle_Cap", t("抜け止め（接着する）", "End cap (glue on)"), cap, COLORS[2])]


class RattleDialog(Kit.KitDialog):
    PICTURE = (440, 220)

    def __init__(self, parent=None):
        super(RattleDialog, self).__init__(t("ガラガラ（ラチェット）作成", "Ratchet Noisemaker"), parent)
        self.spin_gear = self.spin(t("歯車の大きさ:", "Gear diameter:"), 34, 24, 70, 1)
        self.spin_teeth = self.whole(t("歯の数（1回転で鳴る回数）:", "Teeth (clicks per turn):"), 10, 5, 20)
        self.spin_wide = self.spin(t("歯車と板の幅:", "Width of the gear and blade:"), 14, 8, 30, 1)
        self.spin_tongue = self.spin(t("板のしなる長さ:", "Free length of the blade:"), 48, 25, 90, 1)
        self.spin_thick = self.spin(t("板の厚さ（厚いほど大きな音）:", "Blade thickness (thicker = louder):"), 1.6, 1, 3, 0.1)
        self.spin_hand = self.spin(t("持ち手の長さ:", "Handle length:"), 90, 60, 140, 5)
        self.spin_grip = self.spin(t("持ち手の太さ:", "Handle thickness:"), 24, 18, 40, 1)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"gear": self.spin_gear.value(), "teeth": self.spin_teeth.value(), "wide": self.spin_wide.value(), "tongue": self.spin_tongue.value(), "thick": self.spin_thick.value(), "hand": self.spin_hand.value(), "grip": self.spin_grip.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        bend = 1.5 * v["thick"] * p["deep"] * 0.65 / v["tongue"] ** 2 * 100                 # 板の付け根の伸び（%）
        lines = ["<b>" + t(f"1秒に2回まわすと、{2 * v['teeth']} 回鳴ります。", f"At two turns per second it clicks {2 * v['teeth']} times.") + "</b>", t("持ち手を握って、枠をぐるぐる振り回します。歯車を板がはじいて、大きな音が出ます。", "Hold the handle and swing the frame around. The blade snaps over the gear teeth and makes a loud noise."),
                 t("動画のこつ: スローモーションで撮ると、板がはじける様子がよく見えます。応援グッズにもなります。", "Video idea: slow motion shows the blade snapping over the teeth. It also works as a cheering tool.")]
        notes, good = [], True
        if bend > 1.6:
            notes.append(t("板がかたくて折れやすい形です。薄くするか、長くしてください。", "The blade is too stiff and may snap. Make it thinner or longer."))
            good = bend < 4
        if p["bite"] < HEX / math.sqrt(3) + 3:
            notes.append(t("歯車が小さすぎて、軸の穴のまわりが残りません。", "The gear is too small for the shaft hole."))
            good = False
        notes.append(t("とても大きな音が出ます。耳の近くで鳴らさず、人や物に当たらない広い所で使ってください。板は PETG が長持ちします。", "It is very loud. Keep it away from ears, people and objects. PETG blades last longest."))
        return lines, notes, good

    def paint(self, painter, width, height):
        """軸の向きから見た形"""
        p = plan(self.values())
        back, h = -(HEX / math.sqrt(3) + 9.0), p["high"] / 2
        place, _k = Kit.fit([(min(back, -p["r"]), -max(h, p["r"])), (p["end"], max(h, p["r"]))], width, height)
        Kit.polygon(painter, place, Kit.box(back, -h, p["end"], h), (240, 156, 142))
        Kit.polygon(painter, place, gear_ring(p), (250, 214, 116))
        Kit.polygon(painter, place, Kit.box(p["bite"], -p["thick"] / 2, p["far"] + p["clamp"], p["thick"] / 2), (200, 150, 40))
        Kit.polygon(painter, place, Kit.box(p["far"], -h, p["end"], h), (232, 120, 104))
        Kit.polygon(painter, place, [(HEX / math.sqrt(3) * math.cos(math.radians(60 * i)), HEX / math.sqrt(3) * math.sin(math.radians(60 * i))) for i in range(6)], (100, 150, 200))


class Tool_MakeRattle:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "rattle.png"), "MenuText": "ガラガラ（ラチェット）作成",
                "ToolTip": "振り回すと大きな音の出る、ガラガラを作ります。歯車の歯の数と、板の厚さで音が変わります"}

    def Activated(self):
        dlg = RattleDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ガラガラ（ラチェット）作成", "Ratchet Noisemaker"), "Rattle", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeRattle", Tool_MakeRattle())

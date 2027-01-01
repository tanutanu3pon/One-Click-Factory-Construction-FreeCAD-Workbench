# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Aquarium/MakeSkyTank.py
"""透明な容器を逆さに立てて、魚が水面より上まで泳いでくる「空中水槽」の台を作る

水を満たした容器を逆さにして、口を水の中に入れておくと、大気の圧力で、中の水は落ちてこない。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.36, 0.52, 0.62), (0.58, 0.70, 0.76))
LEG = 6.0                                            # 脚の半径
PLUG = 14.0                                          # 脚を差し込む深さ


def plan(v):
    p = dict(v)
    p["in"] = v["mouth"] + 2 * v["play"]             # 容器の口が入る大きさ
    p["out"] = p["in"] + 2 * 5.0
    p["at"] = p["in"] / 2 + 5.0 + LEG                       # 脚の位置
    p["top"] = v["water"] - v["sink"]                # 容器の口が乗る高さ
    p["leg"] = p["top"] - 4.0 - 4.0                  # 脚の長さ（上下の輪の、床から床まで）
    return p


def spots(p):
    n = p["legs"]
    if p["round"]:
        return [(p["at"] * math.cos(2 * math.pi * (i + 0.5) / n), p["at"] * math.sin(2 * math.pi * (i + 0.5) / n)) for i in range(n)]
    q = p["in"] / 2 + 5.0 + LEG * 0.55
    return [(s * q, u * q) for s, u in ((1, 1), (-1, 1), (-1, -1), (1, -1))]


def block(p, size, high, z=0.0):
    return Part.makeCylinder(size / 2, high, vec(0, 0, z)) if p["round"] else Kit.slab(-size / 2, -size / 2, size, size, high, 6).translated(vec(0, 0, z))


def ring(p, lip):
    """輪。底が z = 0。lip なら、容器のふちを受ける段と、囲いを付ける"""
    high = PLUG + 4.0
    parts = [Part.makeCylinder(LEG + 3.2, high, vec(x, y, 0)) for x, y in spots(p)]
    body = Kit.join(block(p, p["out"], high), parts)
    tools = [Part.makeCylinder(LEG + 0.2, PLUG + 1, vec(x, y, 4.0)) for x, y in spots(p)]
    inner = p["in"] - 2 * 3.5                        # 魚の通る穴
    tools.append(block(p, inner, high + 2, -1))
    return Kit.carve(body, tools)


def collar(p):
    """上の輪は裏返して使うので、容器を受ける段を、底の側に彫る"""
    body = ring(p, True)
    wall = block(p, p["out"], p["guard"], -p["guard"] + 0.01)
    body = Kit.join(body, [wall])
    return Kit.carve(body, [block(p, p["in"], p["guard"] + 2.0, -p["guard"] - 1.0), block(p, p["in"] - 7.0, 60, -1)])


def build(p, step=None):
    low, up = ring(p, False), collar(p)
    leg = Kit.join(Part.makeCylinder(LEG, p["leg"] - 2), [Part.makeCone(LEG, LEG - 1.0, 1.0, vec(0, 0, p["leg"] - 2.01))])
    g = p["guard"]
    out = []
    if p["set"]:
        up.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        up.translate(vec(0, 0, p["top"] - 1.0))
        legs = [leg.translated(vec(x, y, 4.2)) for x, y in spots(p)]
    else:
        up.translate(vec(p["out"] + 4 * LEG + 16, 0, g))
        legs = [leg.translated(vec(i * (2 * LEG + 8), -p["out"] / 2 - 4 * LEG - 10, 0)) for i in range(len(spots(p)))]
    out += [("SkyTank_Base", t("下の輪", "Lower ring"), low, COLORS[0]), ("SkyTank_Collar", t("容器を受ける輪", "Collar for the container"), up, COLORS[0])]
    return out + [(f"SkyTank_Leg_{i + 1}", t(f"脚 {i + 1}", f"Leg {i + 1}"), q, COLORS[1]) for i, q in enumerate(legs)]


class SkyTankDialog(Kit.KitDialog):
    PICTURE = (360, 360)

    def __init__(self, parent=None):
        super(SkyTankDialog, self).__init__(t("空中水槽の台作成", "Sky Tank Stand"), parent)
        self.chk_round = self.check(t("丸い容器（外すと四角）", "Round container (off = square)"), True)
        self.spin_mouth = self.spin(t("容器の口の、外の大きさ:", "Outside size of the container's mouth:"), 90, 50, 180, 1)
        self.spin_tall = self.spin(t("容器の高さ:", "Container height:"), 150, 60, 300, 10)
        self.spin_water = self.spin(t("水槽の水の深さ:", "Water depth in the aquarium:"), 200, 90, 450, 5)
        self.spin_sink = self.spin(t("容器の口を沈める深さ:", "How deep the mouth is submerged:"), 30, 15, 100, 5)
        self.spin_legs = self.whole(t("脚の数（丸いとき）:", "Legs (round):"), 4, 3, 6)
        self.spin_guard = self.spin(t("容器を囲む壁の高さ:", "Height of the guard wall:"), 18, 8, 50, 1)
        self.spin_play = self.spin(t("容器のすき間:", "Container clearance:"), 1, 0.3, 4, 0.1)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"round": self.chk_round.isChecked(), "mouth": self.spin_mouth.value(), "tall": self.spin_tall.value(), "water": self.spin_water.value(), "sink": self.spin_sink.value(), "legs": self.spin_legs.value(), "guard": self.spin_guard.value(),
                "play": self.spin_play.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        self.spin_legs.setEnabled(v["round"])
        p = plan(v)
        above = max(0.0, v["tall"] - v["sink"])
        area = math.pi * v["mouth"] ** 2 / 4 if v["round"] else v["mouth"] ** 2
        weight = area * above / 1e6
        lines = ["<b>" + t(f"水面から 約 {above:.0f} mm 上まで泳げます・持ち上げる水の重さ 約 {weight:.1f} kg", f"Fish can swim about {above:.0f} mm above the surface; the raised water weighs about {weight:.1f} kg") + "</b>",
                 t("容器を水槽の中に沈めて水で満たし、口を下にして持ち上げ、台に乗せます。口が水から出なければ、中の水は落ちません。", "Submerge the container to fill it, turn it mouth down, lift it and set it on the stand. As long as the mouth stays under water, the water stays up."),
                 t("動画のこつ: 中の空気を抜いて水が上がっていく所から撮ると、びっくりする映像になります。うしろを暗くすると、魚が浮いて見えます。", "Video idea: start filming as the water rises into the container. With a dark background the fish seem to float in the air.")]
        notes, good = [], True
        if p["leg"] < 25:
            notes.append(t("水が浅くて、脚の長さが足りません。水を深くするか、沈める深さを小さくしてください。", "The water is too shallow for the legs. Use deeper water or submerge the mouth less."))
            good = False
        if weight > 1.5:
            notes.append(t("水が重くて危険です。1.5 kg より軽くなるように、小さい容器にしてください。", "The raised water is dangerously heavy. Use a smaller container to stay under 1.5 kg."))
            good = good and weight <= 3
        if above > 1.9 * p["out"]:
            notes.append(t("細長くて倒れやすい形です。低い容器にするか、上をひもで支えてください。", "It is tall and narrow and may tip over. Use a shorter container or support the top."))
        notes += [t("割れると危ないので、ガラスではなく、アクリルやPETの透明な容器を使ってください。倒れても水があふれない所に置き、魚を入れる前に1日そのままで試してください。", "Use clear acrylic or PET, not glass. Place it where a spill does no harm, and test it for a day before adding fish."),
                  t("水が減って口が水面から出ると、中の水が一気に落ちます。毎日、水を足してください。酸素が少なくなりやすいので、エアーを入れ、長く続けないでください。", "If the water level drops below the mouth, all the water falls at once. Top up daily. Oxygen runs low inside, so aerate the tank and do not leave it up for long.")]
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        w = p["out"] / 2 + 2 * LEG + 30
        deep, top, m = p["water"], p["top"], p["mouth"] / 2
        place, _k = Kit.fit([(-w, 0), (w, top + p["tall"])], width, height)
        Kit.polygon(painter, place, Kit.box(-w, 0, w, deep), (206, 232, 244))
        Kit.polygon(painter, place, Kit.box(-m, top, m, top + p["tall"]), (190, 224, 242))
        grey, q = (130, 156, 170), p["at"]
        for x in (-q, q):
            Kit.polygon(painter, place, Kit.box(x - LEG, 4, x + LEG, top - 4), (176, 198, 208))
        Kit.polygon(painter, place, Kit.box(-q - LEG - 3, 0, q + LEG + 3, PLUG + 4), grey)
        Kit.polygon(painter, place, Kit.box(-q - LEG - 3, top - PLUG - 4, q + LEG + 3, top), grey)
        for s in (-1, 1):
            Kit.polygon(painter, place, Kit.box(min(s * (m + 1), s * (m + 6)), top, max(s * (m + 1), s * (m + 6)), top + p["guard"]), grey)
        for x, z, k in ((-m * 0.2, top + p["tall"] * 0.68, 1.0), (m * 0.25, top + p["tall"] * 0.32, -1.0)):
            s = m * 0.34 * k
            Kit.polygon(painter, place, [(x - s, z), (x - s * 0.2, z + abs(s) * 0.5), (x + s * 0.6, z), (x + s * 1.15, z + abs(s) * 0.42), (x + s * 1.15, z - abs(s) * 0.42), (x + s * 0.6, z), (x - s * 0.2, z - abs(s) * 0.5)], (250, 140, 60))


class Tool_MakeSkyTank:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "sky_tank.png"), "MenuText": "空中水槽の台作成",
                "ToolTip": "透明な容器を逆さに立てて、魚が水面より上まで泳いでくる「空中水槽」の台を作ります。持ち上がる水の重さも出ます"}

    def Activated(self):
        dlg = SkyTankDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("空中水槽の台作成", "Sky Tank Stand"), "SkyTank", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeSkyTank", Tool_MakeSkyTank())

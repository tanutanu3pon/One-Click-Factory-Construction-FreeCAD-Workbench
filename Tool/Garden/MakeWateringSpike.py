# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakeWateringSpike.py
"""ペットボトルを逆さに差して、土へ少しずつ水をやる道具を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.34, 0.62, 0.80)


def plan(v):
    p = dict(v)
    p["r"] = 9.0                                     # 差し込む管の、上の半径
    return p


def build(p, step=None):
    """使う向きは、口が上。印刷は、口を下にすると支えがいらない"""
    long, r, w = p["long"], p["r"], 2.0
    top = (p["neck"] + p["play"]) / 2 + 2.6          # 口の部分の外の半径
    tip = Part.makeCone(1.0, r, long * 0.35)
    body = Kit.join(tip, [Part.makeCylinder(r, long * 0.65, vec(0, 0, long * 0.35)), Part.makeCone(r, top, top - r + 2, vec(0, 0, long - 0.01))])
    z = long + top - r + 2
    inner = [Part.makeCylinder(r - w, z + 2 - long * 0.35, vec(0, 0, long * 0.35)), Part.makeCone(0.2, r - w, long * 0.35 * (r - w) / r, vec(0, 0, long * 0.35 * (1 - (r - w) / r)))]
    body = Kit.carve(Kit.join(body, [Part.makeCylinder(top, 2.0, vec(0, 0, z - 0.01))]), inner)
    body = Kit.bottle_socket(body, p["neck"], p["pitch"], p["play"], z + 1.9)
    holes = []
    for i in range(p["count"]):
        a = 2 * math.pi * i * 0.382
        holes.append(Part.makeCylinder(p["hole"] / 2, r + 4, vec(0, 0, long * (0.30 + 0.38 * i / max(1, p["count"] - 1))), vec(math.cos(a), math.sin(a), 0)))
    body = Kit.carve(body, holes)
    if not p["set"]:
        body.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        body.translate(vec(0, 0, z + 1.9 + 12.0))
    out = []
    for i in range(p["pieces"]):
        out.append((f"WateringSpike_{i + 1}", t(f"水やりスパイク {i + 1}", f"Watering spike {i + 1}"), body.translated(vec(i * (2 * top + 6), 0, 0)), COLOR))
    return out


class WateringSpikeDialog(Kit.KitDialog):
    PICTURE = (300, 360)

    def __init__(self, parent=None):
        super(WateringSpikeDialog, self).__init__(t("水やりスパイク作成", "Bottle Watering Spike"), parent)
        self.spin_long = self.spin(t("土に差す長さ:", "Length in the soil:"), 100, 50, 200, 5)
        self.spin_hole = self.spin(t("水の出る穴の大きさ:", "Water hole size:"), 1.2, 0.6, 4, 0.1)
        self.spin_count = self.whole(t("水の出る穴の数:", "Number of water holes:"), 3, 1, 12)
        self.spin_neck = self.spin(t("ボトルの口のねじの外径:", "Outer diameter of the bottle thread:"), 27.4, 20, 40, 0.1)
        self.spin_pitch = self.spin(t("ねじ山の間隔:", "Thread pitch:"), 2.7, 2, 5, 0.1, decimals=2)
        self.spin_play = self.spin(t("ねじのすき間:", "Thread clearance:"), 0.5, 0, 1.5, 0.1)
        self.spin_pieces = self.whole(t("個数:", "Number:"), 1, 1, 8)
        self.chk_set = self.check(t("使う向きで置く（外すと、印刷の向き）", "Show as used (off = print orientation)"), True)
        self.start()

    def values(self):
        return {"long": self.spin_long.value(), "hole": self.spin_hole.value(), "count": self.spin_count.value(), "neck": self.spin_neck.value(), "pitch": self.spin_pitch.value(), "play": self.spin_play.value(), "pieces": self.spin_pieces.value(),
                "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        lines = ["<b>" + t(f"穴 {v['hole']:g} mm × {v['count']}・長さ {v['long']:.0f} mm", f"{v['count']} holes of {v['hole']:g} mm, {v['long']:.0f} mm long") + "</b>",
                 t("水を入れたボトルにねじ込み、逆さにして土に差します。出る速さは、穴の大きさと土で変わります。", "Screw it onto a filled bottle, turn it over and push it into the soil. The flow depends on the holes and the soil."), t("速すぎるときは、穴を小さくするか減らします。出ないときは、ボトルの底に小さな空気穴をあけます。", "If it drips too fast, use fewer or smaller holes. If nothing comes out, make a tiny air hole in the bottom of the bottle.")]
        return lines, [Kit.bottle_note(), t("留守にする前に、何日もつか試しておいてください。", "Test how many days it lasts before you go away.")], True

    def paint(self, painter, width, height):
        p = plan(self.values())
        long, r = p["long"], p["r"]
        top = (p["neck"] + p["play"]) / 2 + 2.6
        place, _k = Kit.fit([(-34, 0), (34, long + 90)], width, height)
        Kit.polygon(painter, place, Kit.box(-34, 0, 34, long), (176, 146, 116), None)
        z = long + top - r + 2
        Kit.polygon(painter, place, [(-30, long + 90), (30, long + 90), (30, z + 36), (12, z + 14), (12, z + 4), (-12, z + 4), (-12, z + 14), (-30, z + 36)], (206, 230, 244))
        Kit.polygon(painter, place, [(-1, 0), (1, 0), (r, long * 0.35), (r, long), (top, z), (top, z + 14), (-top, z + 14), (-top, z), (-r, long), (-r, long * 0.35)], (112, 176, 214))
        for i in range(p["count"]):
            zz = long * (0.30 + 0.38 * i / max(1, p["count"] - 1))
            Kit.polygon(painter, place, Kit.circle((-1) ** i * r * 0.5, zz, max(0.8, p["hole"] / 2)), (40, 70, 110))


class Tool_MakeWateringSpike:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "watering_spike.png"), "MenuText": "水やりスパイク作成",
                "ToolTip": "ペットボトルを逆さに差して、土へ少しずつ水をやる道具を作ります。穴の大きさと数で、出る速さを調整できます"}

    def Activated(self):
        dlg = WateringSpikeDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("水やりスパイク作成", "Bottle Watering Spike"), "WateringSpike", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeWateringSpike", Tool_MakeWateringSpike())

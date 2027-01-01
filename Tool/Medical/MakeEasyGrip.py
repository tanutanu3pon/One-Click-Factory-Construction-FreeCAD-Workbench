# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakeEasyGrip.py
"""スプーンやペン、歯ブラシに付ける、太くて握りやすい柄を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.35, 0.58, 0.72)
ROUND, FLAT = range(2)
# (名前, 英語, 穴の形, 幅 か 直径, 厚さ, 奥行き)
ITEMS = (("スプーン・フォーク", "Spoon or fork", FLAT, 12.0, 3.0, 75.0), ("歯ブラシ", "Toothbrush", FLAT, 13.0, 7.5, 75.0), ("ペン・鉛筆", "Pen or pencil", ROUND, 8.5, 0.0, 200.0), ("自分で決める", "Custom", FLAT, 12.0, 3.0, 75.0))


def radius(p, z):
    """高さ z での半径。まん中が太く、両端が細い。指のくぼみも付ける"""
    f = z / p["long"]
    r = p["thick"] / 2 * (0.80 + 0.20 * math.sin(math.pi * min(max(f, 0), 1)) ** 0.8)
    end = min(z, p["long"] - z)
    if end < 5:                                      # 両端の丸み
        r -= 5 - math.sqrt(max(25 - (5 - end) ** 2, 0))
    if p["fingers"] and 0.14 < f < 0.90:
        r -= 1.6 * (0.5 + 0.5 * math.cos(2 * math.pi * 4 * (f - 0.14) / 0.76 + math.pi))
    return r


def outline(p, n=80):
    return [(radius(p, p["long"] * i / n), p["long"] * i / n) for i in range(n + 1)]


def plan(v):
    p = dict(v)
    p["depth"] = min(v["deep"], v["long"] + 2)
    p["through"] = v["deep"] >= v["long"] - 3
    return p


def build(p, step=None):
    side = outline(p)
    ring = [vec(0, 0, 0)] + [vec(r, 0, z) for r, z in side] + [vec(0, 0, p["long"])]
    body = Part.Face(Part.makePolygon(ring + ring[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)
    deep = p["long"] + 2 if p["through"] else p["depth"] + 1
    low = p["long"] + 1 - deep
    play = p["play"]
    tools = [Part.makeCylinder((p["wide"] + play) / 2, deep, vec(0, 0, low))] if p["hole"] == ROUND else [Part.makeBox(p["wide"] + play, p["flat"] + play, deep, vec(-(p["wide"] + play) / 2, -(p["flat"] + play) / 2, low))]
    if p["still"]:                                   # 転がらないように、2つの面を平らに落とす
        r = p["thick"] / 2
        tools += [Part.makeBox(4 * r, 2 * r, p["long"] + 2, vec(-2 * r, (0.86 * r) if s > 0 else (-0.86 * r - 2 * r), -1)) for s in (-1, 1)]
    return [("EasyGrip", t("太い柄", "Easy grip"), Kit.carve(body, tools), COLOR)]


class EasyGripDialog(Kit.KitDialog):
    PICTURE = (440, 200)

    def __init__(self, parent=None):
        super(EasyGripDialog, self).__init__(t("握りやすい太い柄作成", "Easy-Hold Grip"), parent)
        self.combo_item = self.combo(t("付ける物:", "For:"), [t(ja, en) for ja, en, *_r in ITEMS])
        self.spin_long = self.spin(t("柄の長さ:", "Grip length:"), 105, 50, 160, 5)
        self.spin_thick = self.spin(t("いちばん太い所:", "Largest diameter:"), 34, 18, 60, 1)
        self.combo_hole = self.combo(t("穴の形:", "Hole shape:"), [t("丸", "Round"), t("平たい四角", "Flat rectangle")], 1)
        self.spin_wide = self.spin(t("穴の幅（丸なら直径）:", "Hole width (or diameter):"), 12, 3, 40, 0.5)
        self.spin_flat = self.spin(t("穴の厚さ:", "Hole thickness:"), 3, 1, 30, 0.5)
        self.spin_deep = self.spin(t("穴の深さ:", "Hole depth:"), 75, 15, 200, 5)
        self.spin_play = self.spin(t("すき間:", "Clearance:"), 0.3, 0, 1.5, 0.1)
        self.chk_fingers = self.check(t("指のくぼみを付ける", "Add finger grooves"), True)
        self.chk_still = self.check(t("転がらないように、2つの面を平らにする", "Flatten two sides so it does not roll"), True)
        self.start()

    def values(self):
        i = self.combo_item.currentIndex()
        own = i == len(ITEMS) - 1
        _ja, _en, hole, wide, flat, deep = ITEMS[i]
        return {"item": i, "long": self.spin_long.value(), "thick": self.spin_thick.value(), "hole": self.combo_hole.currentIndex() if own else hole, "wide": self.spin_wide.value() if own else wide,
                "flat": self.spin_flat.value() if own else flat, "deep": self.spin_deep.value() if own else deep, "play": self.spin_play.value(), "fingers": self.chk_fingers.isChecked(), "still": self.chk_still.isChecked()}

    def status(self):
        v = self.values()
        own = v["item"] == len(ITEMS) - 1
        for box in (self.combo_hole, self.spin_wide, self.spin_deep):
            box.setEnabled(own)
        self.spin_flat.setEnabled(own and v["hole"] == FLAT)
        p = plan(v)
        size = t(f"直径 {v['wide']:g} mm", f"{v['wide']:g} mm dia.") if v["hole"] == ROUND else f"{v['wide']:g} × {v['flat']:g} mm"
        lines = ["<b>" + t(f"太さ {v['thick']:g} × 長さ {v['long']:g} mm", f"{v['thick']:g} mm thick, {v['long']:g} mm long") + "</b>",
                 t(f"穴 {size}・貫通", f"Hole {size}, all the way through") if p["through"] else t(f"穴 {size}・深さ {p['depth']:g} mm", f"Hole {size}, {p['depth']:g} mm deep")]
        notes, good = [], True
        half = math.hypot(v["wide"] + v["play"], v["flat"] + v["play"]) / 2 if v["hole"] == FLAT else (v["wide"] + v["play"]) / 2
        if half + 1.6 > 0.80 * v["thick"] / 2 - 1.6 * v["fingers"] or (v["hole"] == FLAT and v["still"] and v["flat"] / 2 + 1.6 > 0.80 * v["thick"] / 2):
            notes.append(t("穴のわりに、柄が細すぎます。太くしてください。", "The grip is too thin for this hole. Make it thicker."))
            good = False
        notes.append(t("付ける物の柄を測って、合わなければ「自分で決める」で合わせてください。ゆるいときは、輪ゴムや布テープを巻きます。", "Measure the handle and use Custom if it does not fit. If loose, wrap it with a rubber band or cloth tape."))
        if v["item"] in (0, 1):
            notes.append(t("口に入れる所には使いません。食べ物が付いたら、外して洗って乾かしてください。", "Not for parts that go in the mouth. Take it off, wash and dry it when food gets on it."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        side = outline(p)
        place, _k = Kit.fit([(0, -p["thick"] / 2), (p["long"] + 30, p["thick"] / 2)], width, height)
        h = (p["wide"] + p["play"]) / 2
        Kit.polygon(painter, place, [(z, r) for r, z in side] + [(z, -r) for r, z in side[::-1]], (110, 160, 190))
        Kit.polygon(painter, place, Kit.box(0 if p["through"] else p["long"] - p["depth"], -h, p["long"] + 30, h), (214, 218, 224))


class Tool_MakeEasyGrip:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "easy_grip.png"), "MenuText": "握りやすい太い柄作成",
                "ToolTip": "スプーン・フォーク・歯ブラシ・ペンに付ける、太くて握りやすい柄を作ります。指のくぼみと、転がらない平らな面を付けられます"}

    def Activated(self):
        dlg = EasyGripDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("握りやすい太い柄作成", "Easy-Hold Grip"), "EasyGrip", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeEasyGrip", Tool_MakeEasyGrip())

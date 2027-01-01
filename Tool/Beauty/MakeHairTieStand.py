# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakeHairTieStand.py
"""ヘアゴムやシュシュを掛けておく、柱の付いた小物入れを作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.80, 0.72, 0.90)


def plan(v):
    p = dict(v)
    p["pitch"] = v["post"] + v["room"]
    p["long"] = p["pitch"] * v["count"] + 6
    p["deep"] = p["pitch"] + 6 + v["tray"]
    return p


def tops(p):
    """柱の位置 (x, y)。受け皿は手前"""
    return [(p["pitch"] * (i - (p["count"] - 1) / 2), p["tray"] / 2) for i in range(p["count"])]


def post(p):
    """少し細くなり、先に抜け止めのふくらみのある柱"""
    r, h = p["post"] / 2, p["high"]
    k = min(r * 1.12, r + 2.5)
    ring = [(0, 2), (r, 2), (r * 0.88, h - 2.2 * k)] + [(k * math.sin(math.radians(a)), h - k - k * math.cos(math.radians(a))) for a in range(55, 181, 9)]
    points = [vec(x, 0, z) for x, z in ring[:-1]] + [vec(0, 0, h)]
    return Part.Face(Part.makePolygon(points + points[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)


def build(p, step=None):
    w, d = p["long"], p["deep"]
    dish = Kit.tub(w, d, p["rim"] + 2.4, 2.0, 2.4, min(18.0, d * 0.3))
    return [("HairTieStand", t("ヘアゴムスタンド", "Hair tie stand"), Kit.join(dish, [post(p).translated(vec(x, y, 0)) for x, y in tops(p)]), COLOR)]


class HairTieStandDialog(Kit.KitDialog):
    PICTURE = (400, 300)

    def __init__(self, parent=None):
        super(HairTieStandDialog, self).__init__(t("ヘアゴムスタンド作成", "Hair Tie Stand"), parent)
        self.spin_count = self.whole(t("柱の数:", "Number of posts:"), 2, 1, 4)
        self.spin_post = self.spin(t("柱の太さ:", "Post diameter:"), 32, 12, 70, 1)
        self.spin_high = self.spin(t("柱の高さ:", "Post height:"), 120, 50, 220, 5)
        self.spin_room = self.spin(t("柱のまわりのゆとり:", "Room around the post:"), 40, 16, 90, 2)
        self.spin_tray = self.spin(t("手前の小物入れの奥行き:", "Depth of the front tray:"), 30, 0, 80, 5)
        self.spin_rim = self.spin(t("ふちの高さ:", "Rim height:"), 10, 3, 30, 1)
        self.start()

    def values(self):
        return {"count": self.spin_count.value(), "post": self.spin_post.value(), "high": self.spin_high.value(), "room": self.spin_room.value(), "tray": self.spin_tray.value(), "rim": self.spin_rim.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"受け皿 {p['long']:.0f} × {p['deep']:.0f} mm・高さ {v['high']:.0f} mm", f"Tray {p['long']:.0f} x {p['deep']:.0f} mm, {v['high']:.0f} mm high") + "</b>", t("手前には、ヘアピンなどの小物を入れられます。", "Hairpins and other small items go in the front tray.")]
        notes = []
        if v["high"] > 1.6 * p["deep"]:
            notes.append(t("柱が高くて倒れやすい形です。受け皿を広げるか、柱を低くしてください。", "The posts are tall and it may tip over. Widen the tray or lower the posts."))
        if p["long"] > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        w, h, r = p["long"] / 2, p["high"], p["post"] / 2
        place, _k = Kit.fit([(-w, 0), (w, h)], width, height)
        for x, _y in tops(p):
            k = min(r * 1.12, r + 2.5)
            Kit.polygon(painter, place, [(x - r, 2), (x + r, 2), (x + r * 0.88, h - 2 * k), (x - r * 0.88, h - 2 * k)], (206, 186, 232))
            Kit.polygon(painter, place, Kit.circle(x, h - k, k), (206, 186, 232))
            for z, c in ((0.3, (230, 110, 130)), (0.42, (90, 150, 210)), (0.54, (250, 190, 90))):
                Kit.polygon(painter, place, Kit.box(x - r * 1.15, h * z, x + r * 1.15, h * z + 7), c)
        Kit.polygon(painter, place, Kit.box(-w, 0, w, p["rim"] + 2.4), (190, 168, 222))


class Tool_MakeHairTieStand:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "hair_tie_stand.png"), "MenuText": "ヘアゴムスタンド作成",
                "ToolTip": "ヘアゴムやシュシュを掛けておく柱と、ヘアピンを入れる受け皿を一体で作ります"}

    def Activated(self):
        dlg = HairTieStandDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ヘアゴムスタンド作成", "Hair Tie Stand"), "HairTieStand", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeHairTieStand", Tool_MakeHairTieStand())

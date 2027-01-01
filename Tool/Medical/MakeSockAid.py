# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakeSockAid.py
"""かがまずに靴下をはくための補助具を作る

といの形の板に靴下をかぶせ、ひもを持って床に置き、足を入れてひもを引く。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.55, 0.74, 0.90)


def plan(v):
    p = dict(v)
    p["r"] = v["wide"] / 2                           # 内側の半径
    p["half"] = v["angle"] / 2
    p["edge"] = p["half"] - math.degrees(13.0 / p["r"])                                 # ひもの穴の向き（底から測る）
    return p


def arc(p, r, n=40):
    """底が -y、口が +y を向いた弧"""
    return [(r * math.cos(math.radians(270 - p["half"] + p["angle"] * i / n)), r * math.sin(math.radians(270 - p["half"] + p["angle"] * i / n))) for i in range(n + 1)]


def top(p, y):
    """横（y = 0 が弧の中心）から見た、先の高さ。底の所が舌のように伸びる"""
    w, nose = p["r"] + p["thick"], min(p["long"] * 0.45, 90.0)
    f = min(max((y + w) / w, 0.0), 1.0)
    return p["long"] - nose * (0.5 - 0.5 * math.cos(math.pi * f))


def build(p, step=None):
    shell = Kit.plate(Kit.ribbon(arc(p, p["r"] + p["thick"] / 2), p["thick"]), p["long"])
    w = p["r"] + p["thick"]
    far = 2 * w + 4
    rows = [-w + w * math.sin(math.radians(6 * i)) for i in range(16)]
    ring = [vec(-far / 2, y, z) for y, z in [(-w - 1, -1), (-w - 1, p["long"])] + [(y, top(p, y)) for y in rows] + [(w + 1, top(p, 0.0)), (w + 1, -1)]]
    body = shell.common(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(far, 0, 0)))
    tools = []
    for s in (-1, 1):
        a = math.radians(270 + s * p["edge"])
        d = vec(math.cos(a), math.sin(a), 0)
        for z in (14.0, 30.0):
            tools.append(Part.makeCylinder(p["cord"] / 2 + 0.5, p["thick"] + 12, vec(d.x * (p["r"] - 6), d.y * (p["r"] - 6), z), d))
    return [("SockAid", t("靴下の補助具", "Sock aid"), Kit.carve(body, tools), COLOR)]


class SockAidDialog(Kit.KitDialog):
    PICTURE = (420, 300)

    def __init__(self, parent=None):
        super(SockAidDialog, self).__init__(t("靴下の補助具作成", "Sock Aid"), parent)
        self.spin_wide = self.spin(t("といの内側の幅:", "Inside width:"), 85, 55, 120, 1)
        self.spin_long = self.spin(t("長さ:", "Length:"), 190, 120, 300, 5)
        self.spin_thick = self.spin(t("厚さ:", "Thickness:"), 2.4, 1.6, 5, 0.2)
        self.spin_angle = self.spin(t("丸めた角度:", "Curve angle:"), 200, 140, 270, 5, "°", 0)
        self.spin_cord = self.spin(t("ひもの太さ:", "Cord thickness:"), 5, 2, 10, 0.5)
        self.start()

    def values(self):
        return {"wide": self.spin_wide.value(), "long": self.spin_long.value(), "thick": self.spin_thick.value(), "angle": self.spin_angle.value(), "cord": self.spin_cord.value()}

    def status(self):
        v = self.values()
        lines = ["<b>" + t(f"幅 {v['wide'] + 2 * v['thick']:.0f} × 高さ（印刷の向き） {v['long']:.0f} mm", f"Width {v['wide'] + 2 * v['thick']:.0f} x print height {v['long']:.0f} mm") + "</b>",
                 t("丸い先を靴下のつま先へ入れ、かかとまでかぶせます。ひもを持って床に置き、足を入れて引きます。", "Put the rounded end into the toe of the sock up to the heel. Lower it by the cord, slide your foot in and pull."),
                 t(f"ひもは、太さ {v['cord']:g} mm で 150 cm くらいを用意し、左右の穴に通して結びます。", f"Thread about 150 cm of {v['cord']:g} mm cord through the holes on both sides and tie it.")]
        notes = [t("ふちは、紙やすりでなめらかにしてください。足に傷や腫れがあるときは使わないでください。", "Sand the edges smooth. Do not use it on wounded or swollen feet."), t("いすに深く腰かけて使ってください。", "Use it while sitting well back in a chair."), Kit.not_medical()]
        if v["long"] > 210:
            notes.insert(0, t("プリンターの高さに収まるか、確かめてください。", "Check that it fits the height of your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """左が上から見た形、右が正面"""
        p = plan(self.values())
        w = p["r"] + p["thick"]
        place, _k = Kit.fit([(-w, -w), (3 * w + 20, p["long"] - w)], width, height)
        Kit.polygon(painter, place, [(x, y + p["long"] / 2 - w) for x, y in Kit.ribbon(arc(p, p["r"] + p["thick"] / 2), p["thick"])], (140, 190, 230))
        x0 = 2 * w + 20
        Kit.polygon(painter, place, [(x0 - w, -w), (x0 + w, -w)] + [(x0 + w * math.cos(math.radians(a)), top(p, -w * math.sin(math.radians(a))) - w) for a in range(0, 181, 5)], (140, 190, 230))
        if p["edge"] < 90:
            for s in (-1, 1):
                for z in (14, 30):
                    Kit.polygon(painter, place, Kit.circle(x0 + s * w * math.sin(math.radians(p["edge"])), z - w, p["cord"] / 2 + 0.5), (255, 255, 255))


class Tool_MakeSockAid:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "sock_aid.png"), "MenuText": "靴下の補助具作成",
                "ToolTip": "かがまずに靴下をはくための補助具を作ります。靴下をかぶせて床に置き、足を入れて、ひもを引きます"}

    def Activated(self):
        dlg = SockAidDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("靴下の補助具作成", "Sock Aid"), "SockAid", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeSockAid", Tool_MakeSockAid())

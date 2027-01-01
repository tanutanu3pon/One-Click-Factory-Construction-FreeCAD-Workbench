# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakeDoorLever.py
"""丸いドアノブに付ける、レバーを作る。握らずに、ひじや手の横で押して回せる"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.78, 0.80, 0.84)
BOLT, FREE, HEAD, NUT = 5.0, 5.5, 9.6, 8.3           # M5 のボルトとナット


def plan(v):
    p = dict(v)
    p["r"] = v["knob"] / 2 + v["rubber"]             # 内側の半径（すべり止めのゴムの分を足す）
    p["out"] = p["r"] + v["wall"]
    p["ear"] = p["out"] + 1.5 + HEAD / 2             # 締めるボルトの位置
    return p


def arm(p):
    """レバーの輪郭。+x へ伸び、先が丸い"""
    a, w = p["out"] - 1.0, p["width"] / 2
    far = p["out"] + p["long"]
    tip = w * 0.8
    return [(a * 0.55, -w), (far - tip, -tip)] + [(far - tip + tip * math.cos(math.radians(q)), tip * math.sin(math.radians(q))) for q in range(-75, 76, 15)] + [(far - tip, tip), (a * 0.55, w)]


def build(p, step=None):
    high, slit = p["high"], 4.0
    edge = p["ear"] + HEAD / 2 + 1.5
    thick = 9.0                                      # 締める耳の、片側の厚さ
    body = Part.makeCylinder(p["out"], high)
    parts = [Kit.plate(arm(p), min(high, 16.0)), Part.makeBox(edge - p["r"], 2 * thick + slit, high, vec(-edge, -thick - slit / 2, 0))]
    body = Kit.join(body, parts)
    tools = [Part.makeCylinder(p["r"], high + 2, vec(0, 0, -1)), Part.makeBox(edge + 1, slit, high + 2, vec(-edge - 1, -slit / 2, -1))]
    rows = [high / 2] if high < 26 else [high * 0.27, high * 0.73]
    for z in rows:
        tools.append(Part.makeCylinder(FREE / 2, 4 * thick, vec(-p["ear"], -2 * thick, z), vec(0, 1, 0)))
        r = NUT / math.sqrt(3)
        ring = [vec(-p["ear"] + r * math.cos(math.radians(60 * i + 30)), -slit / 2 - 4.5, z + r * math.sin(math.radians(60 * i + 30))) for i in range(6)]
        tools.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, -thick, 0)))
    for i in range(8):                               # 内側のたてみぞ。ゴムがずれにくくなる
        a = math.radians(45 * i + 22.5)
        tools.append(Part.makeCylinder(1.0, high + 2, vec(p["r"] * math.cos(a), p["r"] * math.sin(a), -1)))
    return [("DoorLever", t("ドアノブのレバー", "Door knob lever"), Kit.carve(body, tools), COLOR)]


class DoorLeverDialog(Kit.KitDialog):
    PICTURE = (440, 240)

    def __init__(self, parent=None):
        super(DoorLeverDialog, self).__init__(t("ドアノブのレバー作成", "Door Knob Lever"), parent)
        self.spin_knob = self.spin(t("ドアノブの太さ（直径）:", "Knob diameter:"), 50, 30, 75, 0.5)
        self.spin_rubber = self.spin(t("すべり止めのゴムの厚さ:", "Rubber lining thickness:"), 1.0, 0, 4, 0.5)
        self.spin_high = self.spin(t("ノブをつかむ幅:", "Width on the knob:"), 22, 12, 50, 1)
        self.spin_wall = self.spin(t("輪の厚さ:", "Ring thickness:"), 6, 4, 15, 0.5)
        self.spin_long = self.spin(t("レバーの長さ（輪の外から）:", "Lever length (from the ring):"), 75, 30, 130, 5)
        self.spin_width = self.spin(t("レバーの幅:", "Lever width:"), 26, 14, 45, 1)
        self.start()

    def values(self):
        return {"knob": self.spin_knob.value(), "rubber": self.spin_rubber.value(), "high": self.spin_high.value(), "wall": self.spin_wall.value(), "long": self.spin_long.value(), "width": self.spin_width.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"輪の外径 {2 * p['out']:.0f} mm・中心からレバーの先まで {p['out'] + v['long']:.0f} mm", f"Ring {2 * p['out']:.0f} mm, lever reach {p['out'] + v['long']:.0f} mm from the center") + "</b>",
                 t(f"ノブをじかに回すときの、約 {(p['out'] + v['long'] * 0.8) / (v['knob'] / 2):.1f} 分の1 の力で回せます。", f"Needs about 1/{(p['out'] + v['long'] * 0.8) / (v['knob'] / 2):.1f} of the force on the bare knob."),
                 t(f"M5 のボルトとナットを {1 if v['high'] < 26 else 2} 組使い、ゴムのシートをはさんで締めます。", f"Uses {1 if v['high'] < 26 else 2} set(s) of M5 bolts and nuts, tightened over a rubber sheet.")]
        notes, good = [], True
        if v["width"] > 1.6 * p["out"]:
            notes.append(t("レバーの幅が広すぎます。", "The lever is too wide."))
            good = False
        notes += [t("避難に使う扉や、ほかの人も使う扉では、管理者に確かめてから付けてください。", "For escape doors or shared doors, ask the building manager first."),
                  t("回したときに、レバーが扉のふちや壁に当たらないか、確かめてください。", "Check that the lever does not hit the frame or wall when turned.")]
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        edge = p["ear"] + HEAD / 2 + 1.5
        place, _k = Kit.fit([(-edge, -p["out"]), (p["out"] + p["long"], p["out"])], width, height)
        grey = (200, 205, 214)
        Kit.polygon(painter, place, arm(p), grey)
        for s in (-1, 1):
            Kit.polygon(painter, place, Kit.box(-edge, s * 2 if s > 0 else -11, -p["r"], 11 if s > 0 else -2), grey)
        Kit.polygon(painter, place, Kit.circle(0, 0, p["out"], 60), grey)
        Kit.polygon(painter, place, Kit.circle(0, 0, p["r"], 60), (90, 95, 104))
        Kit.polygon(painter, place, Kit.circle(0, 0, p["knob"] / 2, 60), (222, 190, 110))


class Tool_MakeDoorLever:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "door_lever.png"), "MenuText": "ドアノブのレバー作成",
                "ToolTip": "丸いドアノブに付けるレバーを作ります。握らなくても、ひじや手の横で押して回せます"}

    def Activated(self):
        dlg = DoorLeverDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ドアノブのレバー作成", "Door Knob Lever"), "DoorLever", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeDoorLever", Tool_MakeDoorLever())

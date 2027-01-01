# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakeMirrorStand.py
"""鏡を斜めに立てておく、小物入れ付きの台を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.90, 0.84, 0.76)


def plan(v):
    p = dict(v)
    a = math.radians(v["tilt"])
    p["slot"] = v["thick"] + v["play"]
    p["across"] = p["slot"] / math.cos(a)            # 上の面での、みぞの幅
    p["floor"] = 3.0
    p["high"] = p["floor"] + v["sink"] * math.cos(a)
    p["lean"] = v["sink"] * math.sin(a)              # みぞの底から口までの、うしろへのずれ
    p["front"] = v["tray"] + (4.0 if v["tray"] else 0.0)
    p["at"] = p["front"] + 8.0                       # みぞの底の、手前の角
    need = p["at"] + p["lean"] + (v["tall"] * 0.5) * math.sin(a)                          # 鏡の重さの中心より、うしろまで台を伸ばす
    p["deep"] = max(p["at"] + p["lean"] + p["across"] + 10, need + 12)
    return p


def build(p, step=None):
    w, d, h = p["wide"], p["deep"], p["high"]
    body = Kit.slab(-w / 2, 0, w, d, h, 6)
    y, f = p["at"], p["floor"]
    up = 1.2                                         # 上の面より少し上まで伸ばして、残りが出ないようにする
    ring = [vec(-w / 2 - 1, y, f), vec(-w / 2 - 1, y + p["across"], f), vec(-w / 2 - 1, y + p["across"] + p["lean"] * up, f + (h - f) * up), vec(-w / 2 - 1, y + p["lean"] * up, f + (h - f) * up)]
    tools = [Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(w + 2, 0, 0))]
    if p["tray"]:
        tools.append(Kit.slab(-w / 2 + 3, 3, w - 6, p["tray"], h, 4).translated(vec(0, 0, 2.4)))
    return [("MirrorStand", t("鏡の台", "Mirror stand"), Kit.carve(body, tools), COLOR)]


class MirrorStandDialog(Kit.KitDialog):
    PICTURE = (400, 300)

    def __init__(self, parent=None):
        super(MirrorStandDialog, self).__init__(t("鏡スタンド作成", "Mirror Stand"), parent)
        self.spin_thick = self.spin(t("鏡の厚さ:", "Mirror thickness:"), 5, 1, 30, 0.5)
        self.spin_tall = self.spin(t("鏡の高さ:", "Mirror height:"), 180, 50, 400, 10)
        self.spin_wide = self.spin(t("台の幅:", "Stand width:"), 130, 40, 240, 5)
        self.spin_tilt = self.spin(t("うしろへ傾ける角度:", "Tilt angle:"), 12, 3, 35, 1, "°", 0)
        self.spin_sink = self.spin(t("みぞの深さ:", "Slot depth:"), 16, 8, 50, 1)
        self.spin_tray = self.spin(t("手前の小物入れの奥行き（0 = なし）:", "Front tray depth (0 = none):"), 40, 0, 100, 5)
        self.spin_play = self.spin(t("みぞのすき間:", "Slot clearance:"), 0.6, 0.2, 2, 0.1)
        self.start()

    def values(self):
        return {"thick": self.spin_thick.value(), "tall": self.spin_tall.value(), "wide": self.spin_wide.value(), "tilt": self.spin_tilt.value(), "sink": self.spin_sink.value(), "tray": self.spin_tray.value(), "play": self.spin_play.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"台 {v['wide']:.0f} × {p['deep']:.0f} × {p['high']:.0f} mm", f"Stand {v['wide']:.0f} x {p['deep']:.0f} x {p['high']:.0f} mm") + "</b>", t("鏡の重さの中心より、うしろまで台が伸びるので、倒れにくくなります。", "The stand reaches behind the mirror's center of gravity, so it does not tip easily.")]
        notes = []
        if v["sink"] < 0.07 * v["tall"]:
            notes.append(t("鏡のわりに、みぞが浅めです。深くすると安定します。", "The slot is shallow for this mirror. A deeper slot is steadier."))
        if max(p["deep"], v["wide"]) > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        notes.append(t("鏡に日光が当たると、光が集まって火事になることがあります。使わないときは、布を掛けてください。", "Sunlight on a mirror can start a fire. Cover it with a cloth when not in use."))
        notes.append(t("割れた鏡や、ふちのとがった鏡は使わないでください。", "Do not use cracked mirrors or ones with sharp edges."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """横から見た断面"""
        p = plan(self.values())
        a = math.radians(p["tilt"])
        h, f, y = p["high"], p["floor"], p["at"]
        tip = (y + p["tall"] * math.sin(a), f + p["tall"] * math.cos(a))
        place, _k = Kit.fit([(0, 0), (p["deep"], h), (tip[0] + 8, tip[1])], width, height)
        Kit.polygon(painter, place, Kit.box(0, 0, p["deep"], h), (232, 216, 196))
        if p["tray"]:
            Kit.polygon(painter, place, Kit.box(3, 2.4, 3 + p["tray"], h), (255, 255, 255))
        q = p["across"]
        Kit.polygon(painter, place, [(y, f), (y + q, f), (tip[0] + q, tip[1]), tip], (176, 214, 234))


class Tool_MakeMirrorStand:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "mirror_stand.png"), "MenuText": "鏡スタンド作成",
                "ToolTip": "鏡を斜めに立てておく、小物入れ付きの台を作ります。鏡の高さに合わせて、倒れにくい奥行きにします"}

    def Activated(self):
        dlg = MirrorStandDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("鏡スタンド作成", "Mirror Stand"), "MirrorStand", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeMirrorStand", Tool_MakeMirrorStand())

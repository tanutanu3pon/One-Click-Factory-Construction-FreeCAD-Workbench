# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakeKeyTurner.py
"""小さな鍵を、軽い力で回せるようにする、大きな持ち手を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.90, 0.42, 0.36)
SCREWS = ((3.0, 3.4, 5.9, 3.0), (4.0, 4.5, 7.4, 3.6))                                   # 呼び, 通し穴, ナットの二面幅, ナットの入る深さ


def plan(v):
    p = dict(v)
    _d, p["free"], p["nut"], p["sink"] = SCREWS[v["screw"]]
    p["thick"] = v["flat"] + 0.4 + 2 * max(3.2, p["sink"] + 1.4)
    p["pocket"] = v["head"] + 0.8
    p["mouth"] = max(v["wide"] * 0.7, p["pocket"] + 8)                                  # 鍵が入る側の幅
    return p


def outline(p):
    """丸い持ち手から、鍵の入る口へ細くなる形。鍵の先は +x へ出る"""
    r, m, x = p["wide"] / 2, p["mouth"] / 2, p["long"] - p["wide"] / 2
    ring = [(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in range(70, 291, 10)]
    return ring + [(x - 4, -m), (x, -m + 4), (x, m - 4), (x - 4, m)]


def build(p, step=None):
    thick, x = p["thick"], p["long"] - p["wide"] / 2
    body = Kit.plate(outline(p), thick)
    body = Kit.soften(body, [e for e in body.Edges if e.BoundBox.ZLength < 0.01], 1.5)
    at = x - p["hole"]                               # ねじの位置。鍵の穴の位置に合わせる
    r = p["nut"] / math.sqrt(3)
    nut = Kit.plate([(at + r * math.cos(math.radians(60 * i)), r * math.sin(math.radians(60 * i))) for i in range(6)], p["sink"] + 1, -1)
    tools = [Part.makeBox(p["deep"] + 1, p["pocket"], p["flat"] + 0.4, vec(x - p["deep"], -p["pocket"] / 2, (thick - p["flat"] - 0.4) / 2)), Part.makeCylinder(p["free"] / 2, thick + 2, vec(at, 0, -1)), nut]
    if p["ring"]:
        tools.append(Part.makeCylinder(p["wide"] * 0.18, thick + 2, vec(-p["wide"] * 0.12, 0, -1)))
    return [("KeyTurner", t("鍵回し", "Key turner"), Kit.carve(body, tools), COLOR)]


class KeyTurnerDialog(Kit.KitDialog):
    PICTURE = (420, 240)

    def __init__(self, parent=None):
        super(KeyTurnerDialog, self).__init__(t("鍵回し作成", "Key Turner"), parent)
        self.spin_head = self.spin(t("鍵の頭の幅:", "Width of the key head:"), 25, 10, 45, 0.5)
        self.spin_flat = self.spin(t("鍵の頭の厚さ:", "Thickness of the key head:"), 2.2, 1, 10, 0.1)
        self.spin_deep = self.spin(t("鍵の頭を差し込む深さ:", "Insertion depth of the key head:"), 24, 8, 50, 1)
        self.spin_hole = self.spin(t("入口から鍵の穴の中心まで:", "From the opening to the key's hole:"), 17, 4, 45, 0.5)
        self.combo_screw = self.combo(t("鍵の穴に通すねじ:", "Screw through the key's hole:"), ["M3", "M4"])
        self.spin_long = self.spin(t("持ち手の長さ:", "Handle length:"), 85, 50, 150, 5)
        self.spin_wide = self.spin(t("持ち手の幅:", "Handle width:"), 42, 24, 80, 1)
        self.chk_ring = self.check(t("ひもを通す穴をあける", "Add a hole for a cord"), True)
        self.start()

    def values(self):
        return {"head": self.spin_head.value(), "flat": self.spin_flat.value(), "deep": self.spin_deep.value(), "hole": self.spin_hole.value(), "screw": self.combo_screw.currentIndex(), "long": self.spin_long.value(),
                "wide": self.spin_wide.value(), "ring": self.chk_ring.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"長さ {v['long']:.0f} × 幅 {max(v['wide'], p['mouth']):.0f} × 厚さ {p['thick']:.1f} mm", f"{v['long']:.0f} x {max(v['wide'], p['mouth']):.0f} x {p['thick']:.1f} mm") + "</b>",
                 t(f"鍵の頭だけを持つより、約 {max(v['wide'], p['mouth']) / v['head']:.1f} 倍の幅で回せます。", f"About {max(v['wide'], p['mouth']) / v['head']:.1f} times wider than the key head."), t("鍵の穴にねじを通して、抜けないように留めます。", "A screw through the key's hole keeps it in place.")]
        notes, good = [], True
        if v["hole"] > v["deep"] - p["free"] / 2 or v["hole"] < p["nut"] * 0.58 + 2:
            notes.append(t("ねじの位置が、差し込む深さと合いません。", "The screw position does not match the insertion depth."))
            good = False
        if v["long"] - v["wide"] / 2 - v["deep"] < v["wide"] * 0.18 * v["ring"] + 3:
            notes.append(t("持ち手が短すぎます。長くしてください。", "The handle is too short. Make it longer."))
            good = False
        notes.append(t("固い鍵を無理に回すと、鍵が折れることがあります。先に、鍵穴の手入れをしてください。", "Forcing a stiff lock can break the key. Have the lock serviced first."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        x = p["long"] - p["wide"] / 2
        w = max(p["wide"], p["mouth"]) / 2
        place, _k = Kit.fit([(-p["wide"] / 2, -w), (x + 28, w)], width, height)
        Kit.polygon(painter, place, Kit.box(x - 2, -4, x + 28, 4), (205, 190, 130))
        Kit.polygon(painter, place, outline(p), (230, 112, 96))
        Kit.polygon(painter, place, Kit.box(x - p["deep"], -p["pocket"] / 2, x, p["pocket"] / 2), (222, 208, 150))
        Kit.polygon(painter, place, Kit.circle(x - p["hole"], 0, p["free"] / 2), (255, 255, 255))
        if p["ring"]:
            Kit.polygon(painter, place, Kit.circle(-p["wide"] * 0.12, 0, p["wide"] * 0.18), (255, 255, 255))


class Tool_MakeKeyTurner:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "key_turner.png"), "MenuText": "鍵回し作成",
                "ToolTip": "小さな鍵を軽い力で回せるようにする、大きな持ち手を作ります。鍵の頭を差し込み、鍵の穴にねじを通して留めます"}

    def Activated(self):
        dlg = KeyTurnerDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("鍵回し作成", "Key Turner"), "KeyTurner", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeKeyTurner", Tool_MakeKeyTurner())

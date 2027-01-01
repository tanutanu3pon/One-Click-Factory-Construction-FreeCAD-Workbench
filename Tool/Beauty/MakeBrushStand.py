# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakeBrushStand.py
"""メイクブラシを立てておく、仕切り穴の付いた箱を作る"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.93, 0.90, 0.88), (0.88, 0.62, 0.66))


def plan(v):
    p = dict(v)
    p["holes"] = (v["big"], (v["big"] + v["small"]) / 2, v["small"])                      # うしろの列ほど、太い柄の穴にする
    p["pitch"] = v["big"] + 4.0
    p["rows"] = v["rows"]
    p["size"] = (p["pitch"] * v["cols"] + 10, p["pitch"] * v["rows"] + 10)
    return p


def spots(p):
    """(x, y, 穴の直径)"""
    out = []
    for j in range(p["rows"]):                       # j = 0 がうしろ
        d = p["holes"][min(2, int(j * 3 / p["rows"]))]
        out += [(p["pitch"] * (i - (p["cols"] - 1) / 2), p["pitch"] * ((p["rows"] - 1) / 2 - j), d) for i in range(p["cols"])]
    return out


def build(p, step=None):
    w, d = p["size"]
    wall = 2.0
    box = Kit.tub(w, d, p["high"], wall, 2.4, 8)
    play = 0.3
    top = Kit.slab(-w / 2, -d / 2, w, d, 3.0, 8)
    a, b = w - 2 * (wall + play), d - 2 * (wall + play)
    skirt = Kit.slab(-a / 2, -b / 2, a, b, 7.0, 6).cut(Kit.slab(-a / 2 + 1.8, -b / 2 + 1.8, a - 3.6, b - 3.6, 9, 4.5).translated(vec(0, 0, -1)))
    lid = Kit.carve(Kit.join(top, [skirt]), [Part.makeCylinder(q / 2, 5, vec(x, -y, -1)) for x, y, q in spots(p)])     # 裏返しの向き（印刷の向き）なので、前後も逆にする
    if p["set"]:
        lid.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        lid.translate(vec(0, 0, p["high"] + 3.05))
    else:
        lid.translate(vec(w + 8, 0, 0))
    return [("BrushStand_Box", t("箱", "Box"), box, COLORS[0]), ("BrushStand_Lid", t("穴のあいたふた", "Lid with holes"), lid, COLORS[1])]


class BrushStandDialog(Kit.KitDialog):
    PICTURE = (420, 260)

    def __init__(self, parent=None):
        super(BrushStandDialog, self).__init__(t("メイクブラシ立て作成", "Makeup Brush Stand"), parent)
        self.spin_cols = self.whole(t("横に並ぶ数:", "Across:"), 6, 2, 12)
        self.spin_rows = self.whole(t("奥へ並ぶ数:", "Rows:"), 3, 1, 8)
        self.spin_big = self.spin(t("いちばん太い柄の穴:", "Largest hole:"), 14, 5, 35, 0.5)
        self.spin_small = self.spin(t("いちばん細い柄の穴:", "Smallest hole:"), 8, 3, 30, 0.5)
        self.spin_high = self.spin(t("箱の高さ:", "Box height:"), 90, 30, 200, 5)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"cols": self.spin_cols.value(), "rows": self.spin_rows.value(), "big": self.spin_big.value(), "small": min(self.spin_small.value(), self.spin_big.value()), "high": self.spin_high.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"{v['cols'] * v['rows']} 本・{p['size'][0]:.0f} × {p['size'][1]:.0f} × {v['high'] + 3:.0f} mm", f"{v['cols'] * v['rows']} holes, {p['size'][0]:.0f} x {p['size'][1]:.0f} x {v['high'] + 3:.0f} mm") + "</b>",
                 t("ふたを外して、中を洗えます。うしろの列ほど、穴が大きくなります。", "The lid comes off for washing. Holes get larger towards the back.")]
        notes = [t("ぬれたブラシは、毛を上にして立てると、根元に水がたまって傷みます。乾いてから立ててください。", "Dry brushes before storing them upright, or water collects at the base of the bristles.")]
        if max(p["size"]) > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        w, d = p["size"]
        place, _k = Kit.fit([(-w / 2, -d / 2), (w / 2, d / 2)], width, height)
        Kit.polygon(painter, place, Kit.box(-w / 2, -d / 2, w / 2, d / 2), (226, 160, 170))
        for x, y, q in spots(p):
            Kit.polygon(painter, place, Kit.circle(x, y, q / 2), (250, 246, 244))


class Tool_MakeBrushStand:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "brush_stand.png"), "MenuText": "メイクブラシ立て作成",
                "ToolTip": "メイクブラシを1本ずつ立てておける箱を作ります。うしろほど太い柄の穴になり、ふたを外して洗えます"}

    def Activated(self):
        dlg = BrushStandDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("メイクブラシ立て作成", "Makeup Brush Stand"), "BrushStand", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeBrushStand", Tool_MakeBrushStand())

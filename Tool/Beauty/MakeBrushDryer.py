# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakeBrushDryer.py
"""洗ったメイクブラシを、毛を下にしてつるして乾かす台を作る"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.66, 0.80, 0.90)


def plan(v):
    p = dict(v)
    p["pitch"] = max(v["hole"] + 14.0, v["room"])
    p["long"] = p["pitch"] * v["cols"] + 2 * 5
    p["deep"] = p["pitch"] * v["rows"] + 4
    return p


def spots(p):
    return [(p["pitch"] * (i - (p["cols"] - 1) / 2), p["pitch"] * (j + 0.5) + 2) for j in range(p["rows"]) for i in range(p["cols"])]


def build(p, step=None):
    """正面から見た形を奥行きの向きへ伸ばす。y = 0 の面を下にして印刷する"""
    w, h, leg, top = p["long"] / 2, p["high"], 4.0, 4.0
    ring = [(-w - 8, 0), (-w + leg + 2, 0), (-w + leg, 6), (-w + leg, h - top - 10), (-w + leg + 10, h - top), (w - leg - 10, h - top), (w - leg, h - top - 10), (w - leg, 6), (w - leg - 2, 0), (w + 8, 0), (w, 12), (w, h - 5), (w - 5, h), (-w + 5, h), (-w, h - 5), (-w, 12)]
    points = [vec(x, 0, z) for x, z in ring]
    body = Part.Face(Part.makePolygon(points + points[:1])).extrude(vec(0, p["deep"], 0))
    tools, r = [], p["hole"] / 2
    for x, y in spots(p):
        tools.append(Part.makeCylinder(r + 5, top, vec(x, y, h - top + 1.4)))                                             # 薄い膜だけを残す
        tools.append(Part.makeCylinder(max(r * 0.35, 1.5), top + 2, vec(x, y, h - top - 1)))
        for k in range(3):                           # 花びらのように開く切れ目
            slit = Part.makeBox(2 * r + 4, 0.8, top + 2, vec(-r - 2, -0.4, h - top - 1))
            slit.rotate(vec(0, 0, 0), vec(0, 0, 1), 60 * k)
            slit.translate(vec(x, y, 0))
            tools.append(slit)
    body = Kit.carve(body, tools)
    if not p["set"]:
        body.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
    return [("BrushDryer", t("ブラシ乾燥スタンド", "Brush drying stand"), body, COLOR)]


class BrushDryerDialog(Kit.KitDialog):
    PICTURE = (420, 300)

    def __init__(self, parent=None):
        super(BrushDryerDialog, self).__init__(t("ブラシ乾燥スタンド作成", "Brush Drying Stand"), parent)
        self.spin_cols = self.whole(t("横に並ぶ数:", "Across:"), 4, 1, 8)
        self.spin_rows = self.whole(t("奥へ並ぶ数:", "Rows:"), 2, 1, 4)
        self.spin_hole = self.spin(t("いちばん太い柄の太さ:", "Thickest handle:"), 14, 5, 30, 0.5)
        self.spin_room = self.spin(t("ブラシどうしの間隔:", "Spacing between brushes:"), 36, 20, 70, 1)
        self.spin_high = self.spin(t("高さ:", "Height:"), 170, 80, 240, 5)
        self.chk_set = self.check(t("立てた形で置く（外すと、印刷の向きに寝かせる）", "Show standing (off = lying down for printing)"), True)
        self.start()

    def values(self):
        return {"cols": self.spin_cols.value(), "rows": self.spin_rows.value(), "hole": self.spin_hole.value(), "room": self.spin_room.value(), "high": self.spin_high.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"{v['cols'] * v['rows']} 本・{p['long'] + 16:.0f} × {p['deep']:.0f} × {v['high']:.0f} mm", f"{v['cols'] * v['rows']} brushes, {p['long'] + 16:.0f} x {p['deep']:.0f} x {v['high']:.0f} mm") + "</b>",
                 t("柄を下から切れ目に差し込むと、膜が花びらのように開いて止まります。毛が下を向くので、根元に水がたまりません。", "Push the handle up through the slits; the thin petals open and hold it. The bristles hang down, so no water stays at their base.")]
        notes = [t("膜は薄く、曲げて使います。PLA より、PETG か TPU が向いています。", "The thin petals must bend, so PETG or TPU works better than PLA.")]
        if max(p["long"] + 16, v["high"]) > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """正面"""
        p = plan(self.values())
        w, h = p["long"] / 2, p["high"]
        up = min(60.0, h * 0.4)
        place, _k = Kit.fit([(-w - 8, 0), (w + 8, h + up)], width, height)
        for i in range(p["cols"]):
            x, r = p["pitch"] * (i - (p["cols"] - 1) / 2), p["hole"] / 2 * 0.8
            Kit.polygon(painter, place, [(x - r * 0.6, h + up), (x + r * 0.6, h + up), (x + r, h - 50), (x - r, h - 50)], (226, 160, 170))
            Kit.polygon(painter, place, [(x - r, h - 50), (x + r, h - 50), (x + p["pitch"] * 0.3, h - 72), (x, h - 78), (x - p["pitch"] * 0.3, h - 72)], (120, 88, 76))
        blue = (168, 204, 230)
        Kit.polygon(painter, place, Kit.box(-w, h - 4, w, h), blue)
        for s in (-1, 1):
            Kit.polygon(painter, place, Kit.box(min(s * w, s * (w - 4)), 0, max(s * w, s * (w - 4)), h), blue)


class Tool_MakeBrushDryer:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "brush_dryer.png"), "MenuText": "ブラシ乾燥スタンド作成",
                "ToolTip": "洗ったメイクブラシを、毛を下にしてつるして乾かす台を作ります。花びらのように開く切れ目が、いろいろな太さの柄を止めます"}

    def Activated(self):
        dlg = BrushDryerDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ブラシ乾燥スタンド作成", "Brush Drying Stand"), "BrushDryer", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeBrushDryer", Tool_MakeBrushDryer())

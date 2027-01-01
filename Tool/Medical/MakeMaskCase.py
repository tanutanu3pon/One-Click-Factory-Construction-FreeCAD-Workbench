# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakeMaskCase.py
"""マスクをしまっておく、ふた付きのケースを作る"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.96, 0.96, 0.94), (0.58, 0.80, 0.76))
# (名前, 英語, 中の長さ, 中の幅)
SIZES = (("広げたまま（大人用のマスク）", "Flat, adult mask", 180.0, 98.0), ("広げたまま（子ども用のマスク）", "Flat, child mask", 150.0, 95.0), ("2つ折り", "Folded in half", 98.0, 92.0))


def plan(v):
    p = dict(v)
    own = v["size"] >= len(SIZES)
    p["x"], p["y"] = (v["x"], v["y"]) if own else SIZES[v["size"]][2:]
    w = v["wall"]
    p["in"] = (p["x"] + 2 * w, p["y"] + 2 * w)       # 下の箱の外側
    p["over"] = (p["in"][0] + 2 * (w + v["play"]), p["in"][1] + 2 * (w + v["play"]))
    p["lap"] = max(6.0, v["deep"] * 0.55)            # ふたがかぶさる深さ
    return p


def slots(p):
    """通気の穴（細長い穴を並べる）"""
    n = max(2, int(p["x"] / 14))
    long = p["y"] * 0.5
    return [Kit.slab(p["x"] * 0.86 * ((i + 0.5) / n - 0.5) - 1.5, -long / 2, 3.0, long, 20, 1.4).translated(vec(0, 0, -5)) for i in range(n)]


def build(p, step=None):
    w, floor = p["wall"], 1.6
    base = Kit.tub(*p["in"], p["deep"] + floor, w, floor, 8)
    top = Kit.tub(*p["over"], p["lap"] + floor, w, floor, 8 + w + p["play"])
    if p["vent"]:
        base = Kit.carve(base, slots(p))
    words = p["text"].strip()
    if words:
        solids = Kit.text_solids(words, p["x"] * 0.7, p["y"] * 0.3, 1.0)
        for s in solids:
            s.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)                                    # ふたは裏返しに印刷するので、下の面に彫る
        top = Kit.carve(top, [s.translated(vec(0, 0, 0.6)) for s in solids])
    elif p["vent"]:
        top = Kit.carve(top, slots(p))
    thumb = Part.makeCylinder(10, p["over"][1] + 4, vec(0, -p["over"][1] / 2 - 2, p["lap"] + floor + 5), vec(0, 1, 0))       # 開けるときに指を掛ける切り欠き
    top = Kit.carve(top, [thumb])
    if step:
        step(70)
    if p["set"]:
        top.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        top.translate(vec(0, 0, p["deep"] + 2 * floor + 0.05))
    else:
        top.translate(vec(0, p["over"][1] + 8, 0))
    return [("MaskCase", t("下の箱", "Box"), base, COLORS[0]), ("MaskCase_Lid", t("ふた", "Lid"), top, COLORS[1])]


class MaskCaseDialog(Kit.KitDialog):
    PICTURE = (420, 260)

    def __init__(self, parent=None):
        super(MaskCaseDialog, self).__init__(t("マスクケース作成", "Mask Case"), parent)
        self.combo_size = self.combo(t("入れ方:", "Mask:"), [t(ja, en) for ja, en, _x, _y in SIZES] + [t("自分で決める", "Custom")], 2)
        self.spin_x = self.spin(t("中の長さ:", "Inside length:"), 180, 60, 250, 1)
        self.spin_y = self.spin(t("中の幅:", "Inside width:"), 98, 50, 200, 1)
        self.spin_deep = self.spin(t("中の深さ:", "Inside depth:"), 14, 6, 60, 1)
        self.spin_wall = self.spin(t("壁の厚さ:", "Wall thickness:"), 1.6, 1.2, 4, 0.2)
        self.spin_play = self.spin(t("ふたのすき間:", "Lid clearance:"), 0.25, 0.1, 0.6, 0.05, decimals=2)
        self.chk_vent = self.check(t("通気の穴をあける", "Add vent slots"), True)
        self.edit_text = self.line(t("ふたに彫る文字（名前など）:", "Text on the lid (name etc.):"), t("なくてもよい", "Optional"), "", 20)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"size": self.combo_size.currentIndex(), "x": self.spin_x.value(), "y": self.spin_y.value(), "deep": self.spin_deep.value(), "wall": self.spin_wall.value(), "play": self.spin_play.value(),
                "vent": self.chk_vent.isChecked(), "text": self.edit_text.text(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        for box in (self.spin_x, self.spin_y):
            box.setEnabled(v["size"] >= len(SIZES))
        p = plan(v)
        lines = ["<b>" + t(f"外の大きさ {p['over'][0]:.0f} × {p['over'][1]:.0f} × {v['deep'] + 3.2:.0f} mm", f"Outside {p['over'][0]:.0f} x {p['over'][1]:.0f} x {v['deep'] + 3.2:.0f} mm") + "</b>"]
        if v["text"].strip() and v["vent"]:
            lines.append(t("文字を入れるときは、通気の穴は下の箱だけにあけます。", "With text, only the box gets vent slots."))
        notes = [t("使ったマスクは雑菌が増えやすいので、ケースもこまめに洗って乾かしてください。", "Used masks carry germs. Wash and dry the case often.")]
        if max(p["over"]) > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        (w, d), (a, b) = p["over"], p["in"]
        place, _k = Kit.fit([(-w / 2, -d / 2), (w / 2, d / 2)], width, height)
        Kit.polygon(painter, place, Kit.box(-w / 2, -d / 2, w / 2, d / 2), (148, 204, 194))
        if p["text"].strip():
            from Core.QtCompat import QtCore, QtGui
            painter.setPen(QtGui.QPen(QtGui.QColor(30, 70, 70)))
            painter.drawText(QtCore.QRectF(0, 0, width, height), QtCore.Qt.AlignCenter, p["text"].strip())
        elif p["vent"]:
            n = max(2, int(p["x"] / 14))
            for i in range(n):
                x = p["x"] * 0.86 * ((i + 0.5) / n - 0.5)
                Kit.polygon(painter, place, Kit.box(x - 1.5, -p["y"] * 0.25, x + 1.5, p["y"] * 0.25), (255, 255, 255))


class Tool_MakeMaskCase:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "mask_case.png"), "MenuText": "マスクケース作成",
                "ToolTip": "マスクをしまっておく、ふた付きのケースを作ります。広げたまま・2つ折りの大きさがあり、通気の穴や名前も入れられます"}

    def Activated(self):
        dlg = MaskCaseDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("マスクケース作成", "Mask Case"), "MaskCase", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeMaskCase", Tool_MakeMaskCase())

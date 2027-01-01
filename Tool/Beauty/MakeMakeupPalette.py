# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakeMakeupPalette.py
"""アイシャドウなどの詰め替えを並べる、ふた付きのパレットを作る"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.24, 0.24, 0.27), (0.86, 0.66, 0.60))
ROUND, SQUARE = range(2)


def plan(v):
    p = dict(v)
    p["hole"] = v["pan"] + v["play"]
    p["pitch"] = p["hole"] + 2.4
    edge = 2.4 + 3.4 + v["over"]                     # ふたの壁と、かぶせるための段
    p["size"] = (p["pitch"] * v["cols"] - 2.4 + 2 * edge, p["pitch"] * v["rows"] - 2.4 + 2 * edge)
    p["floor"] = 1.2 + (2.2 if v["magnet"] else 0.0)
    p["high"] = p["floor"] + v["deep"]
    return p


def spots(p):
    return [(p["pitch"] * (i - (p["cols"] - 1) / 2), p["pitch"] * (j - (p["rows"] - 1) / 2)) for j in range(p["rows"]) for i in range(p["cols"])]


def build(p, step=None):
    w, d = p["size"]
    step_ = 1.8 + p["over"]
    low = p["high"] * 0.5
    base = Kit.join(Kit.slab(-w / 2, -d / 2, w, d, low, 5), [Kit.slab(-w / 2 + step_, -d / 2 + step_, w - 2 * step_, d - 2 * step_, p["high"], 4)])
    tools = []
    for x, y in spots(p):
        r = p["hole"] / 2
        tools.append(Part.makeCylinder(r, p["deep"] + 1, vec(x, y, p["floor"])) if p["shape"] == ROUND else Part.makeBox(2 * r, 2 * r, p["deep"] + 1, vec(x - r, y - r, p["floor"])))
        if p["magnet"]:                              # 直径 8 × 2 mm の磁石
            tools.append(Part.makeCylinder(4.1, 3, vec(x, y, p["floor"] - 2.1)))
    base = Kit.carve(base, tools)
    lid = Kit.tub(w, d, p["high"] - low + 1.5 + 1.6, 1.8, 1.6, 5)
    thumb = Part.makeCylinder(9, 12, vec(0, -d / 2 - 6, p["high"] - low + 1.5 + 1.6 + 5.5), vec(0, 1, 0))
    lid = Kit.carve(lid, [thumb])
    words = p["text"].strip()
    if words:
        solids = Kit.text_solids(words, w * 0.7, d * 0.3, 1.0)
        for s in solids:
            s.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        lid = Kit.carve(lid, [s.translated(vec(0, 0, 0.5)) for s in solids])
    if p["set"]:
        lid.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        lid.translate(vec(0, 0, p["high"] + 3.1 + 0.05))
    else:
        lid.translate(vec(0, d + 8, 0))
    return [("MakeupPalette", t("パレット", "Palette base"), base, COLORS[0]), ("MakeupPalette_Lid", t("ふた", "Lid"), lid, COLORS[1])]


class MakeupPaletteDialog(Kit.KitDialog):
    PICTURE = (400, 260)

    def __init__(self, parent=None):
        super(MakeupPaletteDialog, self).__init__(t("メイクパレット作成", "Makeup Palette"), parent)
        self.combo_shape = self.combo(t("詰め替えの形:", "Pan shape:"), [t("丸", "Round"), t("四角", "Square")])
        self.spin_pan = self.spin(t("詰め替えの大きさ:", "Pan size:"), 26, 10, 60, 0.5)
        self.spin_deep = self.spin(t("詰め替えの深さ:", "Pan depth:"), 4, 2, 15, 0.5)
        self.spin_cols = self.whole(t("横に並ぶ数:", "Across:"), 4, 1, 8)
        self.spin_rows = self.whole(t("縦に並ぶ数:", "Down:"), 2, 1, 6)
        self.spin_play = self.spin(t("穴のすき間:", "Hole clearance:"), 0.4, 0.1, 1.5, 0.1)
        self.spin_over = self.spin(t("ふたのすき間:", "Lid clearance:"), 0.25, 0.1, 0.6, 0.05, decimals=2)
        self.chk_magnet = self.check(t("磁石（直径 8 × 2 mm）の穴をあける", "Add magnet holes (8 x 2 mm)"), True)
        self.edit_text = self.line(t("ふたに彫る文字（名前など）:", "Text on the lid (name etc.):"), t("なくてもよい", "Optional"), "", 20)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"))
        self.start()

    def values(self):
        return {"shape": self.combo_shape.currentIndex(), "pan": self.spin_pan.value(), "deep": self.spin_deep.value(), "cols": self.spin_cols.value(), "rows": self.spin_rows.value(), "play": self.spin_play.value(),
                "over": self.spin_over.value(), "magnet": self.chk_magnet.isChecked(), "text": self.edit_text.text(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"{v['cols'] * v['rows']} 色・{p['size'][0]:.0f} × {p['size'][1]:.0f} × {p['high'] + 3.1:.0f} mm", f"{v['cols'] * v['rows']} pans, {p['size'][0]:.0f} x {p['size'][1]:.0f} x {p['high'] + 3.1:.0f} mm") + "</b>"]
        if v["magnet"]:
            lines.append(t("磁石を入れると、鉄の皿の詰め替えが落ちなくなります。", "Magnets keep steel pans in place."))
        notes = [t("化粧品は、皿に入ったまま入れてください。樹脂の上にじかに入れないでください。", "Keep the cosmetics in their own pans. Do not put them directly on the plastic.")]
        if v["magnet"]:
            notes.append(t("磁石は接着剤で留めてください。小さな子が飲み込むと、とても危険です。", "Glue the magnets in. They are very dangerous if swallowed by small children."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        w, d = p["size"]
        place, _k = Kit.fit([(-w / 2, -d / 2), (w / 2, d / 2)], width, height)
        Kit.polygon(painter, place, Kit.box(-w / 2, -d / 2, w / 2, d / 2), (62, 62, 70))
        tones = ((232, 190, 170), (206, 140, 120), (170, 96, 84), (236, 170, 180), (196, 110, 130), (150, 120, 160), (230, 206, 150), (120, 84, 70))
        for i, (x, y) in enumerate(spots(p)):
            r = p["pan"] / 2
            Kit.polygon(painter, place, Kit.circle(x, y, r) if p["shape"] == ROUND else Kit.box(x - r, y - r, x + r, y + r), tones[i % 8])


class Tool_MakeMakeupPalette:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "makeup_palette.png"), "MenuText": "メイクパレット作成",
                "ToolTip": "アイシャドウなどの詰め替えを並べる、ふた付きのパレットを作ります。丸と四角に対応し、磁石の穴や名前も入れられます"}

    def Activated(self):
        dlg = MakeupPaletteDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("メイクパレット作成", "Makeup Palette"), "MakeupPalette", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeMakeupPalette", Tool_MakeMakeupPalette())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakePegBoard.py
"""指先の運動に使う、ペグボード（棒を穴に差す板）を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.86, 0.72, 0.52), (0.90, 0.38, 0.34), (0.32, 0.58, 0.84), (0.40, 0.72, 0.42))
SINK = 10.0                                          # 穴の深さ


def plan(v):
    p = dict(v)
    p["pitch"] = max(v["peg"] + 12.0, v["head"] + 5.0)
    p["size"] = (p["pitch"] * v["cols"] + 6, p["pitch"] * v["rows"] + 6)
    p["kinds"] = 3 if v["mixed"] else 1
    return p


def spots(p):
    return [(p["pitch"] * (i - (p["cols"] - 1) / 2), p["pitch"] * (j - (p["rows"] - 1) / 2), i, j) for j in range(p["rows"]) for i in range(p["cols"])]


def head(kind, r):
    """頭の輪郭: 丸・四角・三角"""
    if kind == 0:
        return Kit.circle(0, 0, r, 48)
    n, turn, k = ((4, 45, 1.0) if kind == 1 else (3, 90, 1.0))
    return [(k * r * math.cos(math.radians(turn + 360 / n * i)), k * r * math.sin(math.radians(turn + 360 / n * i))) for i in range(n)]


def peg(p, kind):
    """頭を下にして立てた棒"""
    r, big, up = p["peg"] / 2, p["head"] / 2, 8.0
    top = Part.makeCylinder(big, up) if kind == 0 else Kit.plate(head(kind, big), up)
    rod = Part.makeCylinder(r, p["long"] - 1.5, vec(0, 0, up - 0.5))
    tip = Part.makeCone(r, r - 1.2, 1.5, vec(0, 0, up - 0.5 + p["long"] - 1.5))
    return Kit.join(top, [rod, tip])


def build(p, step=None):
    w, d = p["size"]
    board = Kit.slab(-w / 2, -d / 2, w, d, SINK + 3, 6)
    hole = p["peg"] / 2 + p["play"] / 2
    tools = []
    for x, y, _i, _j in spots(p):
        tools += [Part.makeCylinder(hole, SINK + 1, vec(x, y, 3)), Part.makeCone(hole, hole + 1.5, 1.51, vec(x, y, SINK + 1.5))]
    out = [("PegBoard", t("板", "Board"), Kit.carve(board, tools), COLORS[0])]
    if step:
        step(50)
    names = (t("丸い頭の棒", "Pegs, round head"), t("四角い頭の棒", "Pegs, square head"), t("三角の頭の棒", "Pegs, triangular head"))
    one = [peg(p, k) for k in range(p["kinds"])]
    high = 8.0 - 0.5 + p["long"]
    for k in range(p["kinds"]):
        group = []
        for x, y, i, j in spots(p):
            if (i + j) % p["kinds"] != k:
                continue
            shape = one[k].copy()
            if p["set"]:
                shape.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
                shape.translate(vec(x, y, high + 3.0))
            else:
                shape.translate(vec(x + w + 4, y, 0))
            group.append(shape)
        if group:
            out.append((f"PegBoard_Pegs_{k + 1}", names[k], Part.makeCompound(group), COLORS[k + 1]))
    return out


class PegBoardDialog(Kit.KitDialog):
    PICTURE = (400, 300)

    def __init__(self, parent=None):
        super(PegBoardDialog, self).__init__(t("ペグボード作成", "Peg Board"), parent)
        self.spin_cols = self.whole(t("横に並ぶ穴の数:", "Holes across:"), 5, 2, 8)
        self.spin_rows = self.whole(t("縦に並ぶ穴の数:", "Holes down:"), 4, 1, 8)
        self.spin_peg = self.spin(t("棒の太さ:", "Peg diameter:"), 10, 5, 25, 1)
        self.spin_long = self.spin(t("棒の長さ（頭を除く）:", "Peg length (without the head):"), 35, 20, 80, 5)
        self.spin_head = self.spin(t("頭の大きさ:", "Head size:"), 20, 8, 45, 1)
        self.spin_play = self.spin(t("穴のゆるさ（大きいほどやさしい）:", "Hole looseness (larger = easier):"), 1.0, 0.3, 4, 0.1)
        self.chk_mixed = self.check(t("頭の形を3種類にする（丸・四角・三角）", "Use three head shapes (round, square, triangle)"), True)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"cols": self.spin_cols.value(), "rows": self.spin_rows.value(), "peg": self.spin_peg.value(), "long": self.spin_long.value(), "head": self.spin_head.value(), "play": self.spin_play.value(),
                "mixed": self.chk_mixed.isChecked(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"板 {p['size'][0]:.0f} × {p['size'][1]:.0f} × {SINK + 3:.0f} mm・棒 {v['cols'] * v['rows']} 本", f"Board {p['size'][0]:.0f} x {p['size'][1]:.0f} x {SINK + 3:.0f} mm, {v['cols'] * v['rows']} pegs") + "</b>",
                 t("つまむ、差す、並べ替える練習や、色と形を見分ける遊びに使えます。", "For practising pinching, placing and sorting, or for color and shape games.")]
        notes, good = [], True
        if v["head"] < v["peg"] + 2:
            notes.append(t("頭は、棒より 2 mm 以上大きくしてください。", "Make the head at least 2 mm larger than the peg."))
            good = False
        if v["peg"] < 32:
            notes.append(t("小さい子や、物を口に入れてしまう人が使うときは、飲み込まないように、そばで見ていてください。", "Choking hazard: supervise small children and anyone who may put things in their mouth."))
        if max(p["size"]) > 220:
            notes.append(t("板が大きいので、プリンターに収まるか確かめてください。", "The board is large. Check that it fits your printer."))
        notes.append(Kit.not_medical())
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        w, d = p["size"]
        place, _k = Kit.fit([(-w / 2, -d / 2), (w / 2, d / 2)], width, height)
        Kit.polygon(painter, place, Kit.box(-w / 2, -d / 2, w / 2, d / 2), (226, 200, 160))
        for x, y, i, j in spots(p):
            k = (i + j) % p["kinds"]
            Kit.polygon(painter, place, [(x + a, y + b) for a, b in head(k, p["head"] / 2)], tuple(int(c * 255) for c in COLORS[k + 1]))


class Tool_MakePegBoard:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "peg_board.png"), "MenuText": "ペグボード作成",
                "ToolTip": "指先の運動に使うペグボードを作ります。穴の数とゆるさを変えて、やさしくも難しくもできます。頭の形は丸・四角・三角です"}

    def Activated(self):
        dlg = PegBoardDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ペグボード作成", "Peg Board"), "PegBoard", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePegBoard", Tool_MakePegBoard())

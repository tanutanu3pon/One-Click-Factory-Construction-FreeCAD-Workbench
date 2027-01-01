# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakeCottonCase.py
"""下から1枚ずつ取り出せる、コットンの入れ物を作る

筒・台・ふたの3つ。筒は、取り出し口を上にして（さかさまに）印刷すると、支えがいらない。
"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.92, 0.95, 0.97), (0.72, 0.84, 0.90))
WALL = 2.0


def plan(v):
    p = dict(v)
    p["x"], p["y"] = v["wide"] + 4.0, (v["wide"] if v["round"] else v["deep"]) + 4.0      # 中の大きさ
    p["out"] = (p["x"] + 2 * WALL, p["y"] + 2 * WALL)
    return p


def pipe(p, grow, high):
    """中の大きさに grow を足した、筒の中身"""
    x, y = p["x"] + 2 * grow, p["y"] + 2 * grow
    return Part.makeCylinder(x / 2, high) if p["round"] else Kit.slab(-x / 2, -y / 2, x, y, high, 4 + max(grow, -3))


def build(p, step=None):
    (w, d), high = p["out"], p["high"]
    tools = [pipe(p, 0, high + 2).translated(vec(0, 0, -1)), Part.makeBox(w + 4, d / 2 + 2 - d * 0.1, p["mouth"] + 1, vec(-w / 2 - 2, -d / 2 - 2, -1))]           # 手前の取り出し口
    slit = Part.makeBox(p["x"] * 0.28, d, high - p["mouth"] - 34, vec(-p["x"] * 0.14, -d, p["mouth"] + 14))                                  # 残りの枚数が見える窓
    tools += [slit, Part.makeCylinder(p["x"] * 0.14, d, vec(0, -d, p["mouth"] + 14), vec(0, 1, 0))]
    body = Kit.carve(pipe(p, WALL, high), tools)
    plate = Kit.slab(-w / 2 - 10, -d / 2 - 10, w + 20, d + 20, 4, 12)
    ring = pipe(p, -0.3, 10).cut(pipe(p, -2.3, 14).translated(vec(0, 0, -1)))
    ring = ring.common(Part.makeBox(w, d, 20, vec(-w / 2, d * 0.02, -2)))                  # 筒のうしろ半分の、内側に入る支え
    base = Kit.join(plate, [ring.translated(vec(0, 0, 3))])
    lid = Kit.join(pipe(p, WALL, 2.4), [pipe(p, -0.35, 8).cut(pipe(p, -2.2, 12).translated(vec(0, 0, -1)))])
    if p["set"]:
        body.translate(vec(0, 0, 4.02))
        lid.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        lid.translate(vec(0, 0, 4 + high + 2.45))
    else:
        body.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        body.translate(vec(w + 20, 0, high))
        lid.translate(vec(2 * w + 30, 0, 0))
    return [("CottonCase_Tube", t("筒", "Cotton tube"), body, COLORS[0]), ("CottonCase_Base", t("台", "Base"), base, COLORS[1]), ("CottonCase_Lid", t("ふた", "Lid"), lid, COLORS[1])]


class CottonCaseDialog(Kit.KitDialog):
    PICTURE = (300, 340)

    def __init__(self, parent=None):
        super(CottonCaseDialog, self).__init__(t("コットンケース作成", "Cotton Pad Dispenser"), parent)
        self.chk_round = self.check(t("丸いコットン（外すと四角）", "Round pads (off = rectangular)"), True)
        self.spin_wide = self.spin(t("コットンの幅（丸なら直径）:", "Pad width (or diameter):"), 58, 30, 100, 1)
        self.spin_deep = self.spin(t("コットンの奥行き（四角）:", "Pad depth (rectangular):"), 50, 30, 100, 1)
        self.spin_high = self.spin(t("筒の高さ:", "Tube height:"), 150, 70, 240, 5)
        self.spin_mouth = self.spin(t("取り出し口の高さ:", "Opening height:"), 14, 8, 30, 1)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"round": self.chk_round.isChecked(), "wide": self.spin_wide.value(), "deep": self.spin_deep.value(), "high": self.spin_high.value(), "mouth": self.spin_mouth.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        self.spin_deep.setEnabled(not v["round"])
        p = plan(v)
        lines = ["<b>" + t(f"台 {p['out'][0] + 20:.0f} × {p['out'][1] + 20:.0f} mm・高さ {v['high'] + 6.4:.0f} mm", f"Base {p['out'][0] + 20:.0f} x {p['out'][1] + 20:.0f} mm, {v['high'] + 6.4:.0f} mm high") + "</b>",
                 t("上から入れて、下の口から1枚ずつ引き出します。筒は、台のうしろの支えにかぶせて接着します。", "Fill it from the top and pull pads out one by one at the bottom. Glue the tube over the support on the base.")]
        return lines, [t("ぬれた手で触ると、中のコットンが湿ります。洗面台の水がかからない所に置いてください。", "Keep it away from splashing water so that the pads stay dry.")], True

    def paint(self, painter, width, height):
        """正面"""
        p = plan(self.values())
        w, h = p["out"][0] / 2, p["high"]
        place, _k = Kit.fit([(-w - 10, 0), (w + 10, h + 7)], width, height)
        blue, pale = (184, 214, 230), (236, 242, 247)
        Kit.polygon(painter, place, Kit.box(-w, 4, w, 4 + h), pale)
        Kit.polygon(painter, place, Kit.box(-w + 2, 4, w - 2, 4 + p["mouth"]), (255, 255, 255))
        for z in range(3):
            Kit.polygon(painter, place, Kit.box(-p["wide"] / 2, 4 + 4 * z, p["wide"] / 2, 7 + 4 * z), (250, 250, 250))
        Kit.polygon(painter, place, Kit.box(-p["x"] * 0.14, p["mouth"] + 4, p["x"] * 0.14, h - 16), (255, 255, 255))
        Kit.polygon(painter, place, Kit.box(-w - 10, 0, w + 10, 4), blue)
        Kit.polygon(painter, place, Kit.box(-w, 4 + h, w, 6.4 + h), blue)


class Tool_MakeCottonCase:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "cotton_case.png"), "MenuText": "コットンケース作成",
                "ToolTip": "コットンを下から1枚ずつ取り出せる入れ物を作ります。丸と四角に対応し、残りの枚数が見える窓が付きます"}

    def Activated(self):
        dlg = CottonCaseDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("コットンケース作成", "Cotton Pad Dispenser"), "CottonCase", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeCottonCase", Tool_MakeCottonCase())

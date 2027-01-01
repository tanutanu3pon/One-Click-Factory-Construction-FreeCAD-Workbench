# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakeHandTool.py
"""鉢植えの手入れに使う、小さなスコップとフォークを作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.34, 0.60, 0.42)
SCOOP, FORK, SOIL = range(3)


def plan(v):
    p = dict(v)
    p["r"] = v["wide"] / 2
    p["sag"] = {SCOOP: 70.0, SOIL: 95.0}.get(v["kind"], 0.0)                              # 刃の丸まり（中心から左右へ、何度まで）
    return p


def blade(p):
    """刃。といのような形で、先が丸くとがる。取っ手の付け根が z = 0、先が上"""
    half, w, long = p["sag"], p["thick"], p["long"]
    big = p["r"] / math.sin(math.radians(min(half, 90.0)))                                # 丸まりの、外側の半径
    mid = big - w / 2
    line = [(mid * math.cos(math.radians(270 - half + 2 * half * i / 36)), mid * math.sin(math.radians(270 - half + 2 * half * i / 36)) + big) for i in range(37)]
    shell = Kit.plate(Kit.ribbon(line, w), long)
    nose = long * (0.55 if p["kind"] == SCOOP else 0.22)
    top = p["r"] + 1
    ring = [(-top, -1), (top, -1)] + [(top * math.cos(math.radians(a)), long - nose + nose * math.sin(math.radians(a)) ** (1.0 if p["kind"] == SOIL else 0.9)) for a in range(0, 181, 9)]
    points = [vec(x, -big, z) for x, z in ring]
    shell = shell.common(Part.Face(Part.makePolygon(points + points[:1])).extrude(vec(0, 4 * big, 0)))
    if p["kind"] == SOIL:                             # 土入れは、奥をふさぐ
        disc = Kit.plate([(big * math.cos(math.radians(a)), big * math.sin(math.radians(a)) + big) for a in [270 - half + 2 * half * i / 36 for i in range(37)]], w)
        shell = Kit.join(shell, [disc])
    return shell, big


def grip(p, y):
    """取っ手。下へ伸びる"""
    g, h = p["grip"] / 2, p["hand"]
    side = [(0, 3.0), (g * 0.62, 3.0), (g * 0.62, 0.0)] + [(g * (0.62 + 0.38 * math.sin(math.pi * i / 16)), -h * i / 16) for i in range(1, 16)] + [(g * 0.66, -h)]
    ring = [vec(r, 0, z) for r, z in side] + [vec(0, 0, -h)]
    return Part.Face(Part.makePolygon(ring + ring[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 360).translated(vec(0, y, 0))


def fork(p):
    """平らなフォーク。寝かせて印刷する"""
    w, long, thick, n = p["r"], p["long"], p["thick"] * 1.8, p["tines"]
    tine = min(2 * w / (2 * n - 1), 9.0)
    parts = []
    for i in range(n):
        x = -w + tine / 2 + (2 * w - tine) * i / (n - 1)
        s = tine / 2
        parts.append(Kit.plate([(x - s, long * 0.20), (x + s, long * 0.20), (x + s, long - 2.4 * s), (x + 0.5, long), (x - 0.5, long), (x - s, long - 2.4 * s)], thick))
    g = p["grip"] * 0.36
    palm = [(-g, -2), (g, -2), (g, long * 0.06), (w, long * 0.18), (w, long * 0.28), (-w, long * 0.28), (-w, long * 0.18), (-g, long * 0.06)]
    hand = Kit.slab(-p["grip"] / 2, -p["hand"], p["grip"], p["hand"] + 1, max(thick, p["grip"] * 0.55), p["grip"] * 0.4)
    return Kit.join(Kit.plate(palm, thick), parts + [hand])


def build(p, step=None):
    if p["kind"] == FORK:
        body = Kit.carve(fork(p), [Part.makeCylinder(3, 60, vec(0, -p["hand"] + 9, -1))])
        return [("GardenTool", t("フォーク", "Garden fork"), body, COLOR)]
    shell, big = blade(p)
    y = min(p["grip"] * 0.31 + 0.5, big * 0.9)
    boss = Part.makeCone(p["grip"] * 0.31, 1.5, min(p["long"] * 0.3, 26.0), vec(0, y, 0))      # 取っ手と刃のつなぎ目を、太くする
    hand = grip(p, y)
    body = Kit.join(shell, [boss, hand])
    body = Kit.carve(body, [Part.makeCylinder(2.5, 3 * p["grip"], vec(-1.5 * p["grip"], y, -p["hand"] + 9), vec(1, 0, 0))])
    body.translate(vec(0, 0, p["hand"]))
    return [("GardenTool", t("スコップ", "Garden scoop") if p["kind"] == SCOOP else t("土入れ", "Soil scoop"), body, COLOR)]


class HandToolDialog(Kit.KitDialog):
    PICTURE = (260, 380)

    def __init__(self, parent=None):
        super(HandToolDialog, self).__init__(t("ミニスコップ・フォーク作成", "Mini Garden Tools"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("スコップ", "Scoop"), t("フォーク（土をほぐす）", "Fork (loosens soil)"), t("土入れ（鉢へ土を入れる）", "Soil scoop (fills pots)")])
        self.spin_wide = self.spin(t("刃の幅:", "Blade width:"), 50, 20, 110, 1)
        self.spin_long = self.spin(t("刃の長さ:", "Blade length:"), 90, 40, 180, 5)
        self.spin_thick = self.spin(t("刃の厚さ:", "Blade thickness:"), 3, 2, 6, 0.2)
        self.spin_tines = self.whole(t("フォークの歯の数:", "Fork tines:"), 3, 2, 5)
        self.spin_grip = self.spin(t("取っ手の太さ:", "Handle thickness:"), 28, 16, 45, 1)
        self.spin_hand = self.spin(t("取っ手の長さ:", "Handle length:"), 95, 50, 150, 5)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "wide": self.spin_wide.value(), "long": self.spin_long.value(), "thick": self.spin_thick.value(), "tines": self.spin_tines.value(), "grip": self.spin_grip.value(), "hand": self.spin_hand.value()}

    def status(self):
        v = self.values()
        self.spin_tines.setEnabled(v["kind"] == FORK)
        lines = ["<b>" + t(f"長さ {v['long'] + v['hand']:.0f} mm・刃の幅 {v['wide']:.0f} mm", f"{v['long'] + v['hand']:.0f} mm long, blade {v['wide']:.0f} mm wide") + "</b>", t("寝かせて印刷します。", "Print it lying flat.") if v["kind"] == FORK else t("取っ手を下に、立てて印刷します。まわりに、ふち（ブリム）を付けてください。", "Print it standing on the handle, with a brim.")]
        notes = [t("鉢の中の、やわらかい土に使う物です。固い地面を掘ると折れます。", "For loose potting soil only. It will break in hard ground.")]
        if v["long"] + v["hand"] > 210:
            notes.append(t("長いので、プリンターに収まるか確かめてください。", "It is long. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """正面"""
        p = plan(self.values())
        w, long, h, g = p["r"], p["long"], p["hand"], p["grip"] / 2
        place, _k = Kit.fit([(-w, -h), (w, long)], width, height)
        green, pale = (116, 176, 134), (190, 200, 206)
        if p["kind"] == FORK:
            n = p["tines"]
            s = min(2 * w / (2 * n - 1), 9.0) / 2
            for i in range(n):
                x = -w + s + (2 * w - 2 * s) * i / (n - 1)
                Kit.polygon(painter, place, [(x - s, long * 0.2), (x + s, long * 0.2), (x + s, long - 2.4 * s), (x, long), (x - s, long - 2.4 * s)], pale)
            Kit.polygon(painter, place, [(-g * 0.7, 0), (g * 0.7, 0), (w, long * 0.18), (w, long * 0.28), (-w, long * 0.28), (-w, long * 0.18)], pale)
        else:
            nose = long * (0.55 if p["kind"] == SCOOP else 0.22)
            Kit.polygon(painter, place, [(-w, 0), (w, 0)] + [(w * math.cos(math.radians(a)), long - nose + nose * math.sin(math.radians(a))) for a in range(0, 181, 9)], pale)
        Kit.polygon(painter, place, [(-g * 0.66, 4), (g * 0.66, 4)] + [(g * (0.62 + 0.38 * math.sin(math.pi * i / 16)), -h * i / 16) for i in range(17)] + [(-g * (0.62 + 0.38 * math.sin(math.pi * i / 16)), -h * i / 16) for i in range(16, -1, -1)], green)


class Tool_MakeHandTool:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "garden_tool.png"), "MenuText": "ミニスコップ・フォーク作成",
                "ToolTip": "鉢植えの手入れに使う小さなスコップ・フォーク・土入れを作ります。幅と長さ、取っ手の太さを決められます"}

    def Activated(self):
        dlg = HandToolDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ミニスコップ・フォーク作成", "Mini Garden Tools"), "HandTool", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeHandTool", Tool_MakeHandTool())

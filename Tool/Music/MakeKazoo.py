# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Music/MakeKazoo.py
"""声をブーンという音に変える笛、カズーを作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.94, 0.34, 0.34), (0.98, 0.80, 0.30))


def plan(v):
    p = dict(v)
    p["tall"] = v["wide"] * 0.86
    p["bore"] = p["tall"] / 2 - 2.0                  # 管の半径
    p["ring"] = v["film"] / 2 + 2.0                  # 膜を張る塔の、外の半径
    p["top"] = p["tall"] + 7.0
    return p


def build(p, step=None):
    w, long, tall, r = p["wide"], p["long"], p["tall"], p["bore"]
    body = Kit.slab(0, -w / 2, long, w, tall, w * 0.42)
    at = long * 0.56
    tower = Part.makeCylinder(p["ring"], p["top"] - 2, vec(at, 0, 2))
    body = Kit.join(body, [tower])
    tools = [Part.makeCylinder(r, long + 2, vec(-1, 0, tall / 2), vec(1, 0, 0)), Part.makeCone(r + 0.7, r, 12, vec(-0.01, 0, tall / 2), vec(1, 0, 0)), Part.makeCylinder(p["film"] / 2, p["top"], vec(at, 0, tall / 2))]
    body = Kit.carve(body, tools)
    out = [("Kazoo_Body", t("カズーの胴", "Kazoo body"), body, COLORS[0])]
    q = p["ring"] + p["play"]                        # 膜を押さえる輪
    cap = Kit.carve(Part.makeCylinder(q + 2.4, 7.0), [Part.makeCylinder(q, 6.0, vec(0, 0, 1.6)), Part.makeCylinder(p["film"] / 2 - 1.0, 4, vec(0, 0, -1))])
    if p["set"]:
        cap.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        cap.translate(vec(at, 0, p["top"] + 1.65))
    else:
        cap.translate(vec(at, w / 2 + q + 8, 0))
    return out + [("Kazoo_Ring", t("膜を押さえる輪", "Membrane ring"), cap, COLORS[1])]


class KazooDialog(Kit.KitDialog):
    PICTURE = (420, 220)

    def __init__(self, parent=None):
        super(KazooDialog, self).__init__(t("カズー作成", "Kazoo"), parent)
        self.spin_long = self.spin(t("長さ:", "Length:"), 115, 70, 180, 5)
        self.spin_wide = self.spin(t("太さ:", "Width:"), 24, 16, 40, 1)
        self.spin_film = self.spin(t("膜の大きさ（直径）:", "Membrane diameter:"), 18, 10, 30, 1)
        self.spin_play = self.spin(t("輪のすき間（膜の厚さを含む）:", "Ring clearance (including the membrane):"), 0.3, 0.1, 0.8, 0.05, decimals=2)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"long": self.spin_long.value(), "wide": self.spin_wide.value(), "film": min(self.spin_film.value(), 2 * (self.spin_wide.value() / 2 - 3.0) + 4), "play": self.spin_play.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        lines = ["<b>" + t(f"長さ {v['long']:.0f} mm・膜 直径 {v['film'] + 8:.0f} mm に切る", f"{v['long']:.0f} mm long, cut the membrane to {v['film'] + 8:.0f} mm dia.") + "</b>",
                 t("クッキングシートや薄いレジ袋を丸く切り、塔にかぶせて輪で押さえます。太いほうをくわえ、吹かずに「トゥー」と声を出します。", "Cut a round piece of baking paper or thin plastic bag, lay it on the tower and press the ring on. Hold the wide end in your mouth and hum \"too\" instead of blowing."),
                 t("動画のこつ: 膜をクッキングシート・レジ袋・ラップに変えて、音の違いを聞き比べるとおもしろいです。", "Video idea: compare the sound of baking paper, a plastic bag and cling film.")]
        return lines, [t("口に当たる所は紙やすりでなめらかにし、使ったあとは洗って乾かしてください。ほかの人と一緒に使わないでください。", "Sand the mouthpiece smooth, wash and dry it after use, and do not share it.")], True

    def paint(self, painter, width, height):
        """横から見た断面"""
        p = plan(self.values())
        long, tall, r, at = p["long"], p["tall"], p["bore"], p["long"] * 0.56
        place, _k = Kit.fit([(0, 0), (long, p["top"] + 4)], width, height)
        red, white = (240, 128, 124), (255, 255, 255)
        Kit.polygon(painter, place, Kit.box(0, 0, long, tall), red)
        Kit.polygon(painter, place, Kit.box(at - p["ring"], tall, at + p["ring"], p["top"]), red)
        Kit.polygon(painter, place, [(0, tall / 2 - r - 0.7), (12, tall / 2 - r), (long, tall / 2 - r), (long, tall / 2 + r), (12, tall / 2 + r), (0, tall / 2 + r + 0.7)], white)
        Kit.polygon(painter, place, Kit.box(at - p["film"] / 2, tall / 2, at + p["film"] / 2, p["top"]), white, None)
        Kit.polygon(painter, place, Kit.box(at - p["ring"], p["top"], at + p["ring"], p["top"] + 0.6), (90, 150, 210))
        for s in (-1, 1):
            a, b = sorted((at + s * (p["ring"] + p["play"]), at + s * (p["ring"] + p["play"] + 2.4)))
            Kit.polygon(painter, place, Kit.box(a, p["top"] - 5, b, p["top"] + 2), (250, 214, 110))
            a, b = sorted((at + s * (p["film"] / 2 - 1), at + s * (p["ring"] + p["play"] + 2.4)))
            Kit.polygon(painter, place, Kit.box(a, p["top"] + 0.6, b, p["top"] + 2.2), (250, 214, 110))


class Tool_MakeKazoo:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "kazoo.png"), "MenuText": "カズー作成",
                "ToolTip": "声をブーンという音に変える笛、カズーを作ります。クッキングシートを膜にして、すぐに鳴らせます"}

    def Activated(self):
        dlg = KazooDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("カズー作成", "Kazoo"), "Kazoo", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeKazoo", Tool_MakeKazoo())

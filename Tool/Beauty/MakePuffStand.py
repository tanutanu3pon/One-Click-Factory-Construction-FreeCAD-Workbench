# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakePuffStand.py
"""メイク用のスポンジやパフを、風通しよく乾かす台を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.98, 0.78, 0.68)
EGG, PUFF = range(2)
BASE = 3.0


def plan(v):
    p = dict(v)
    p["r"] = v["size"] / 2
    if v["kind"] == EGG:
        p["pitch"] = v["size"] * 0.9 + 12
        p["base"] = (p["pitch"] * v["count"] + 4, v["size"] * 0.9 + 12)
    else:
        p["pitch"] = v["thick"] + 8.0
        p["base"] = (p["pitch"] * (v["count"] + 1) + 4, max(v["size"] * 0.7, 30.0))
    return p


def at(p, i, n):
    return p["pitch"] * (i - (n - 1) / 2)


def cup(p):
    """卵形のスポンジを受ける、切れ目のある器"""
    top, low = p["r"] * 0.86, p["r"] * 0.34
    high = p["r"] * 0.85
    z = BASE + p["stem"]
    ring = [vec(0, 0, BASE - 0.5), vec(5, 0, BASE - 0.5), vec(4, 0, BASE + 4), vec(4, 0, z - 2), vec(low + 2.2, 0, z), vec(top + 2.2, 0, z + high), vec(top, 0, z + high), vec(low, 0, z + 2.2), vec(0, 0, z + 2.2)]
    body = Part.Face(Part.makePolygon(ring + ring[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)
    tools = []
    for k in range(3):
        slit = Part.makeBox(2 * top + 10, top * 0.28, high + 2, vec(-top - 5, -top * 0.14, z + 2.2 + high * 0.2))
        slit.rotate(vec(0, 0, 0), vec(0, 0, 1), 60 * k)
        tools.append(slit)
    return Kit.carve(body, tools + [Part.makeCylinder(2.0, 10, vec(0, 0, z - 1))])


def arch(p):
    """パフを立てる、うすい枠"""
    w, h = p["base"][1] * 0.8, p["size"] * 0.62
    r = w / 2
    line = [(-r, 0)] + [(r * math.cos(math.radians(a)), h - r * 0.5 + r * 0.5 * math.sin(math.radians(a))) for a in range(180, -1, -10)] + [(r, 0)]
    points = [vec(0, y, z + BASE - 0.5) for y, z in Kit.ribbon(line, 3.0)]
    return Part.Face(Part.makePolygon(points + points[:1])).extrude(vec(3.0, 0, 0)).translated(vec(-1.5, 0, 0))


def build(p, step=None):
    w, d = p["base"]
    body = Kit.slab(-w / 2, -d / 2, w, d, BASE, min(w, d) * 0.3)
    n = p["count"] if p["kind"] == EGG else p["count"] + 1
    one = cup(p) if p["kind"] == EGG else arch(p)
    return [("PuffStand", t("スポンジスタンド", "Sponge stand"), Kit.join(body, [one.translated(vec(at(p, i, n), 0, 0)) for i in range(n)]), COLOR)]


class PuffStandDialog(Kit.KitDialog):
    PICTURE = (400, 260)

    def __init__(self, parent=None):
        super(PuffStandDialog, self).__init__(t("スポンジ・パフスタンド作成", "Makeup Sponge Stand"), parent)
        self.combo_kind = self.combo(t("乾かす物:", "For:"), [t("卵形のスポンジ", "Egg-shaped sponge"), t("平たいパフ", "Flat puff")])
        self.spin_count = self.whole(t("個数:", "Number:"), 2, 1, 6)
        self.spin_size = self.spin(t("大きさ（直径）:", "Diameter:"), 42, 20, 100, 1)
        self.spin_thick = self.spin(t("パフの厚さ:", "Puff thickness:"), 10, 3, 30, 1)
        self.spin_stem = self.spin(t("スポンジを浮かせる高さ:", "Stem height:"), 18, 6, 60, 1)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "count": self.spin_count.value(), "size": self.spin_size.value(), "thick": self.spin_thick.value(), "stem": self.spin_stem.value()}

    def status(self):
        v = self.values()
        self.spin_thick.setEnabled(v["kind"] == PUFF)
        self.spin_stem.setEnabled(v["kind"] == EGG)
        p = plan(v)
        lines = ["<b>" + t(f"{v['count']} 個用・台 {p['base'][0]:.0f} × {p['base'][1]:.0f} mm", f"For {v['count']}, base {p['base'][0]:.0f} x {p['base'][1]:.0f} mm") + "</b>",
                 t("洗ったあと、ここに置いて中まで乾かします。", "Let them dry right through on the stand after washing.")]
        return lines, [t("乾ききらないままケースに入れると、かびることがあります。", "Sponges put away damp can grow mold.")], True

    def paint(self, painter, width, height):
        """正面"""
        p = plan(self.values())
        w = p["base"][0]
        pink, skin = (250, 200, 172), (238, 140, 150)
        if p["kind"] == EGG:
            z = BASE + p["stem"]
            place, _k = Kit.fit([(-w / 2, 0), (w / 2, z + p["size"] * 1.5)], width, height)
            for i in range(p["count"]):
                x, r = at(p, i, p["count"]), p["r"]
                Kit.polygon(painter, place, [(x + r * 0.95 * math.sin(a / 18 * math.pi) * (1 - 0.18 * math.cos(a / 18 * math.pi + math.pi)), z + 2 + r * 1.3 - r * 1.3 * math.cos(a / 18 * math.pi)) for a in range(36)], skin)
                Kit.polygon(painter, place, [(x - 4, BASE), (x + 4, BASE), (x + 4, z - 2), (x + r * 0.34 + 2, z), (x + r * 0.86 + 2, z + r * 0.85), (x - r * 0.86 - 2, z + r * 0.85), (x - r * 0.34 - 2, z), (x - 4, z - 2)], pink)
        else:
            place, _k = Kit.fit([(-w / 2, 0), (w / 2, p["size"] + 8)], width, height)
            for i in range(p["count"]):
                x = at(p, i, p["count"])
                Kit.polygon(painter, place, Kit.box(x - p["thick"] / 2, BASE, x + p["thick"] / 2, BASE + p["size"]), skin)
            for i in range(p["count"] + 1):
                x = at(p, i, p["count"] + 1)
                Kit.polygon(painter, place, Kit.box(x - 1.5, BASE, x + 1.5, BASE + p["size"] * 0.62), pink)
        Kit.polygon(painter, place, Kit.box(-w / 2, 0, w / 2, BASE), pink)


class Tool_MakePuffStand:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "puff_stand.png"), "MenuText": "スポンジ・パフスタンド作成",
                "ToolTip": "洗ったメイクスポンジやパフを、風通しよく乾かす台を作ります。卵形のスポンジ用と、平たいパフ用があります"}

    def Activated(self):
        dlg = PuffStandDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("スポンジ・パフスタンド作成", "Makeup Sponge Stand"), "PuffStand", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePuffStand", Tool_MakePuffStand())

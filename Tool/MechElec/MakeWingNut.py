# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeWingNut.py
"""蝶ナットと蝶ボルト。羽根は x の向き、座面が z = 0"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Tool.MechElec.MakeBoltNut import ridge

# ねじ: (ピッチ, 胴の下の径, 胴の上の径, 胴の高さ, 羽根の幅, 全体の高さ, 羽根の厚さ)
SIZES = {3: (0.5, 7, 6, 3.5, 17, 9, 1.8), 4: (0.7, 9, 7.5, 4.5, 21, 11, 2.0), 5: (0.8, 11, 9, 6, 26, 13, 2.5), 6: (1.0, 13, 10.5, 7, 31, 16, 3.0), 8: (1.25, 17, 14, 9, 40, 20, 3.5), 10: (1.5, 21, 17, 11, 50, 25, 4.5), 12: (1.75, 25, 20, 13, 60, 30, 5.5), 16: (2.0, 32, 26, 17, 76, 38, 7.0)}
NUT, BOLT = range(2)
ROUND, SQUARE, EARS = range(3)
COLORS = ((0.80, 0.78, 0.68), (0.86, 0.72, 0.38), (0.25, 0.27, 0.30), (0.30, 0.55, 0.85))


def wing(p):
    """右の羽根の輪郭 [(x, z), ...]。胴の中から始まる"""
    a, W, H, b = p["top"] / 2 * 0.5, p["wide"] / 2, p["high"], p["body"]
    if p["form"] == SQUARE:
        return [(a, 0.25 * b), (0.62 * W, 0.45 * b), (W, H * 0.72), (W, H * 0.9), (W - 0.1 * H, H), (0.72 * W, H), (0.45 * W, 0.92 * b), (a, 0.92 * b)]
    r = 0.34 * H if p["form"] == ROUND else 0.27 * H
    cx, cz = W - r, H - r
    ring = [(cx + r * math.cos(math.radians(q)), cz + r * math.sin(math.radians(q))) for q in range(-50, 171, 20)]
    return [(a, 0.15 * b), (0.55 * W, 0.35 * b)] + ring + [(0.42 * W, 0.94 * b), (a, 0.94 * b)]


def plan(v):
    p = dict(v)
    p["P"], p["low"], p["top"], p["body"], wide, high, p["thick"] = SIZES[v["d"]]
    p["wide"], p["high"] = wide * v["scale_"] / 100, high * (0.6 + 0.4 * v["scale_"] / 100)
    return p


def one(p):
    T = p["thick"]
    hub = Lathe.turned([("line", q) for q in ((0, 0), (p["low"] / 2, 0), (p["low"] / 2, 0.3), (p["top"] / 2, p["body"]), (0, p["body"]))])
    ring = wing(p)
    wings = []
    for s in (1, -1):
        points = [vec(s * x, -T / 2, z) for x, z in ring]
        slab = Part.Face(Part.makePolygon(points + points[:1])).extrude(vec(0, T, 0))
        if slab.Volume < 0:
            slab.reverse()
        if p["form"] == EARS:                        # 指をかける丸い穴
            r = 0.27 * p["high"]
            slab = Kit.carve(slab, [Part.makeCylinder(0.5 * r, 2 * T, vec(s * (p["wide"] / 2 - r), T, p["high"] - r), vec(0, -1, 0))])
        edges = [e for e in slab.Edges if abs(e.BoundBox.YLength) < 1e-3]
        wings.append(Kit.soften(slab, edges, 0.18 * T))
    shape = Kit.join(hub, wings)
    d, pitch = p["d"], p["P"]
    if p["kind"] == NUT:
        r = d / 2 + p["play"] / 4
        low = r - 0.5413 * pitch if p["real"] else r
        lip = r + 0.1 * pitch
        hole = Lathe.turned([("line", q) for q in ((0, -1), (lip + 1, -1), (low, lip - low + 0.001), (low, p["body"] - (lip - low) - 0.001), (lip + 1, p["body"] + 1), (0, p["body"] + 1))])
        shape = Kit.carve(shape, [hole])
        return Kit.carve(shape, [ridge(low, 0.5413 * pitch, pitch, -1.5 * pitch, p["body"] + 1.5 * pitch, False)]) if p["real"] else shape
    r = (d - p["play"] / 2) / 2
    core, long_ = r - 0.6134 * pitch if p["real"] else r, p["long"]
    tip = min(0.6134 * pitch, 0.2 * long_)
    shape = Kit.join(shape, [Lathe.turned([("line", q) for q in ((0, 0.5), (core, 0.5), (core, -long_ + tip), (core - 0.9 * tip, -long_), (0, -long_))])])
    return Kit.join(shape, [ridge(core, 0.6134 * pitch, pitch, -long_ + 0.5 * pitch, -0.55 * pitch, True)]) if p["real"] else shape


def build(v, step=None):
    p = plan(v)
    shape, gap = one(p), p["low"] * 1.4 + p["thick"]
    name = (t("蝶ナット", "Wing nut") if p["kind"] == NUT else t("蝶ボルト", "Wing bolt")) + f" M{p['d']}"
    return [("WingNut" if p["kind"] == NUT else "WingBolt", name, shape.translated(vec(0, i * gap, 0)), COLORS[p["color"]]) for i in range(p["count"])]


class WingNutDialog(Kit.KitDialog):
    PICTURE = (400, 320)

    def __init__(self, parent=None):
        super(WingNutDialog, self).__init__(t("蝶ナット作成", "Wing Nuts"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("蝶ナット", "Wing nut"), t("蝶ボルト", "Wing bolt")])
        self.combo_form = self.combo(t("羽根の形:", "Wing shape:"), [t("丸い羽根", "Round wings"), t("角ばった羽根", "Square wings"), t("穴のあいた羽根", "Wings with holes")])
        self.combo_size = self.combo(t("ねじの太さ:", "Thread size:"), [f"M{d}（P {s[0]:g}）" for d, s in SIZES.items()], 3)
        self.spin_scale = self.spin(t("羽根の大きさ（回しやすさ）:", "Wing size (grip):"), 100, 80, 200, 10, " %", 0)
        self.spin_long = self.spin(t("蝶ボルトの首の下の長さ:", "Wing bolt length:"), 20, 5, 200, 5)
        self.chk_real = self.check(t("ねじ山を作る（外すと、ただの丸い棒と穴）", "Model real threads (off = plain rod and hole)"), True)
        self.spin_play = self.spin(t("ねじのすき間（直径で）:", "Thread clearance (diameter):"), 0.3, 0, 1.2, 0.05, decimals=2)
        self.combo_color = self.combo(t("色:", "Color:"), [t("亜鉛めっき", "Zinc plated"), t("真ちゅう", "Brass"), t("黒", "Black"), t("青（樹脂）", "Blue (plastic)")])
        self.spin_count = self.whole(t("個数:", "Quantity:"), 1, 1, 30)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "form": self.combo_form.currentIndex(), "d": list(SIZES)[self.combo_size.currentIndex()], "scale_": self.spin_scale.value(), "long": self.spin_long.value(), "real": self.chk_real.isChecked(), "play": self.spin_play.value(),
                "color": self.combo_color.currentIndex(), "count": self.spin_count.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        self.spin_long.setEnabled(v["kind"] == BOLT)
        good, notes = True, []
        if v["kind"] == BOLT and v["real"] and v["long"] < 4 * p["P"]:
            notes.append(t("ねじが短すぎます。長くしてください。", "The thread is too short. Make it longer."))
            good = False
        lines = ["<b>" + t(f"M{v['d']}、羽根の幅 {p['wide']:.0f} mm、高さ {p['high']:.0f} mm、厚さ {p['thick']:g} mm", f"M{v['d']}, wings {p['wide']:.0f} mm wide, {p['high']:.0f} mm high, {p['thick']:g} mm thick") + "</b>",
                 t("工具なしで、指で締めたりゆるめたりできます。", "Tighten and loosen it by hand, without tools.")]
        if v["real"] and v["d"] < 6:
            notes.append(t("M5 以下の山は細かいので、0.4 mm のノズルではうまく出ません。金属のナットを埋めるか、M6 以上にしてください。", "Threads of M5 or smaller do not print well with a 0.4 mm nozzle. Embed a metal nut or use M6 or larger."))
        notes.append(t("寸法は、JIS B 1185 の蝶ナットに近い、めやすです。ゆるむと危ない所や、強く締める所には使わないでください。", "Sizes are close to JIS B 1185 wing nuts, as a guide. Do not use it where loosening is dangerous or high torque is needed."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        W, H = p["wide"] / 2, p["high"]
        low = -p["long"] if p["kind"] == BOLT else 0
        place, k = Kit.fit([(-W, low), (W, H)], width, height)
        tone = tuple(int(255 * c) for c in COLORS[p["color"]])
        for s in (1, -1):
            Kit.polygon(painter, place, [(s * x, z) for x, z in wing(p)], tone)
            if p["form"] == EARS:
                r = 0.27 * H
                Kit.polygon(painter, place, Kit.circle(s * (W - r), H - r, 0.5 * r), (255, 255, 255))
        if p["kind"] == BOLT:
            n, r = int(p["long"] / p["P"]), p["d"] / 2
            side = []
            for i in range(n):
                side += [(r, -(i + 0.25) * p["P"]), (r - 0.6134 * p["P"] * p["real"], -(i + 0.75) * p["P"])]
            Kit.polygon(painter, place, [(r, 0)] + side + [(r * 0.8, low), (-r * 0.8, low)] + [(-x, z) for x, z in side[::-1]] + [(-r, 0)], tone)
        Kit.polygon(painter, place, [(-p["low"] / 2, 0), (p["low"] / 2, 0), (p["top"] / 2, p["body"]), (-p["top"] / 2, p["body"])], tone)
        Kit.words(painter, place, k, 0, p["body"] / 2, p["top"] * 0.8, p["body"] * 0.5, f"M{p['d']}", (255, 255, 255) if p["color"] == 2 else (40, 50, 65))


class Tool_MakeWingNut:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "wing_nut.png"), "MenuText": "蝶ナット作成",
                "ToolTip": "指で回せる蝶ナットと蝶ボルトを作ります。M3～M16、羽根の形は3種類で、本物のねじ山付きです"}

    def Activated(self):
        dlg = WingNutDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("蝶ナット作成", "Wing Nuts"), "WingNut", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeWingNut", Tool_MakeWingNut())

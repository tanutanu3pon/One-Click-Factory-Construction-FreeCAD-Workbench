# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Cosplay/MakeRabbitEars.py
"""ウサギ耳のカチューシャ。立った耳・片方だけ折れた耳・垂れた耳"""
import math

import FreeCADGui

import Core.Headband as Band
import Core.MakeKit as Kit
from Core.MakeKit import t

UP, ONE, LOP = range(3)


def bend_length(v, turn):
    return max(0.28, turn * v["ear_w"] * 0.60 / v["ear_h"])


def spine(v, side, bent):
    """耳のまん中の線と、その所の幅: [(x, y, 幅), ...]"""
    H, W, n = v["ear_h"], v["ear_w"], 40
    turn = math.radians({0: 0.0, 1: 150.0, 2: 172.0 - v["open"]}[bent])
    start = {0: 2.0, 1: 0.45, 2: 0.06}[bent]         # 曲がり始める所（長さに対して）
    bow = bend_length(v, turn)                       # 曲がる所の長さ。内側の線が重ならないように、ゆるく曲げる
    x = y = a = 0.0
    out = []
    for i in range(n + 1):
        u = i / n
        wide = W * (0.52 + 0.48 * math.sin(math.pi * min(u / 0.9, 1.0) ** 0.9)) if u < 0.72 else W * (0.52 + 0.48 * math.sin(math.pi * min(0.72 / 0.9, 1.0) ** 0.9)) * math.sqrt(max(1 - ((u - 0.72) / 0.28) ** 2, 0.0))
        out.append((x, y, a, max(wide, 0.0)))
        if start < u <= start + bow:
            a += turn / (bow * n)
        x += side * math.sin(a) * H / n
        y += math.cos(a) * H / n
    return out


def outline(v, side, bent, k=1.0, skip=0.0):
    """耳の輪郭。k = 幅の割合、skip = 根元と先を短くする割合"""
    pts = spine(v, side, bent)
    n = len(pts) - 1
    some = [p for i, p in enumerate(pts) if skip * 1.4 <= i / n <= 1 - skip * 0.5]
    left = [(x - math.cos(a) * w * k / 2, y + side * math.sin(a) * w * k / 2) for x, y, a, w in some]
    right = [(x + math.cos(a) * w * k / 2, y - side * math.sin(a) * w * k / 2) for x, y, a, w in some]
    ring = right + left[::-1]
    return [p for p, q in zip(ring, ring[1:] + ring[:1]) if math.dist(p, q) > 0.05]


def ears(v):
    out, inner = [], []
    sink = 3.0 + (v["ear_w"] * 0.26) ** 2 / v["head"]
    for s in (1, -1):
        bent = {UP: 0, ONE: 1 if s > 0 else 0, LOP: 2}[v["kind"]]
        angle = 90 - s * v["open"]
        tilt = s * v["open"] * 0.55 if bent != 2 else 0
        out.append(Band.put(outline(v, s, bent), v, angle, tilt, sink))
        inner.append(Band.put(outline(v, s, bent, 0.55, 0.14), v, angle, tilt, sink))
    return out, inner


def build(v, step=None):
    a, b = ears(v)
    return Band.rows(v, a, b)


class RabbitEarsDialog(Band.EarDialog):
    def __init__(self, parent=None):
        super(RabbitEarsDialog, self).__init__(t("ウサギ耳のカチューシャ作成", "Rabbit Ear Headband"), parent)
        self.combo_kind = self.combo(t("耳の形:", "Ear shape:"), [t("立った耳", "Upright"), t("片方だけ折れた耳", "One ear folded"), t("垂れた耳", "Lop ears")])
        self.spin_w = self.spin(t("耳の幅:", "Ear width:"), 38, 15, 70, 1)
        self.spin_h = self.spin(t("耳の長さ:", "Ear length:"), 150, 60, 300, 5)
        self.spin_open = self.spin(t("左右の耳の開き（てっぺんからの角度）:", "Ear position (angle from the top):"), 26, 14, 60, 1, "°", 0)
        self.common(1, 4)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        self.spin_open.setValue((26, 26, 40)[self.combo_kind.currentIndex()])
        self.refresh()

    def values(self):
        return dict(self.base(), kind=self.combo_kind.currentIndex(), ear_w=self.spin_w.value(), ear_h=self.spin_h.value(), open=self.spin_open.value())

    def status(self):
        v = self.values()
        if v["ear_w"] / 2 + 2 > v["head"] * 0.55 * math.sin(math.radians(v["open"])):
            return [], [t("左右の耳がぶつかります。耳の幅をせまくするか、開きを大きくしてください。", "The ears overlap. Make them narrower or move them apart.")], False
        if v["kind"] != UP and {ONE: 0.45, LOP: 0.06}[v["kind"]] + bend_length(v, math.radians(150)) > 0.97:
            return [], [t("曲げるには短すぎます。耳を長くするか、幅をせまくしてください。", "Too short to bend. Use longer or narrower ears.")], False
        lines = ["<b>" + t(f"耳 {v['ear_w']:g} × {v['ear_h']:g} mm、頭の幅 {v['head']:g} mm 用", f"Ears {v['ear_w']:g} x {v['ear_h']:g} mm, for a {v['head']:g} mm wide head") + "</b>", t("頭の幅は、子ども 130 mm、大人 145〜155 mm がめやすです。", "Head width is about 130 mm for children and 145 to 155 mm for adults.")]
        notes = self.notes(v)
        if v["ear_h"] > 180:
            notes.insert(0, t("耳が長いと、重くて前に倒れやすくなります。薄くしてください。", "Long ears are heavy and tip forward. Make them thinner."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        self.draw(painter, width, height, v, *ears(v))


class Tool_MakeRabbitEars:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "rabbit_ears.png"), "MenuText": "ウサギ耳のカチューシャ作成",
                "ToolTip": "ウサギ耳の付いたカチューシャを作ります。立った耳・片方だけ折れた耳・垂れた耳の3種類。耳の長さと幅、頭の幅を決められます"}

    def Activated(self):
        dlg = RabbitEarsDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("ウサギ耳のカチューシャ作成", "Rabbit Ear Headband"), "RabbitEars", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeRabbitEars", Tool_MakeRabbitEars())

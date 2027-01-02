# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Cosplay/MakeCatEars.py
"""猫耳のカチューシャ。ほかに、キツネ・クマ・ネズミ風の丸い耳"""
import math

import FreeCADGui

import Core.Headband as Band
import Core.MakeKit as Kit
from Core.MakeKit import t

CAT, FOX, BEAR = range(3)


def shape(v, side):
    """耳の輪郭。根元のまん中が原点、上が +y。side = +1 が右（+x）の耳。外側へ少し開く"""
    W, H = v["ear_w"], v["ear_h"]
    if v["kind"] == BEAR:
        r = W / 2
        return [(r * 1.0 * math.cos(a), H - r + r * math.sin(a)) if H > r else (r * math.cos(a), H * 0.5 + H * 0.5 * math.sin(a)) for a in (2 * math.pi * i / 40 for i in range(40))]
    top = side * W * (0.10 if v["kind"] == CAT else 0.04)
    belly = 0.10 if v["kind"] == CAT else 0.02       # 横のふくらみ
    ring = [(-W / 2, 0), (W / 2, 0), (W * (0.40 + belly), H * 0.35), (W * 0.26 + top * 0.6, H * 0.68), (top + W * 0.05, H), (top - W * 0.05, H), (-W * 0.26 + top * 0.6, H * 0.68), (-W * (0.40 + belly), H * 0.35)]
    return Band.smooth(ring, 2)


def ears(v):
    """(外の輪郭の一覧, 内側の輪郭の一覧)"""
    out, inner = [], []
    sink = 3.0 + (v["ear_w"] / 2) ** 2 / v["head"]   # 帯の丸みの分だけ、根元を沈める
    for s in (1, -1):
        ring = shape(v, s)
        small = Band.grow(ring, 0.66 if v["kind"] != FOX else 0.6, (0, v["ear_h"] * 0.52))
        angle = 90 - s * v["open"]
        out.append(Band.put(ring, v, angle, 0, sink))
        inner.append(Band.put(small, v, angle, 0, sink - v["ear_h"] * 0.06))
    return out, inner


def build(v, step=None):
    a, b = ears(v)
    return Band.rows(v, a, b)


class CatEarsDialog(Band.EarDialog):
    def __init__(self, parent=None):
        super(CatEarsDialog, self).__init__(t("猫耳のカチューシャ作成", "Cat Ear Headband"), parent)
        self.combo_kind = self.combo(t("耳の形:", "Ear shape:"), [t("ネコ", "Cat"), t("キツネ（細長い）", "Fox (tall)"), t("クマ（丸い）", "Bear (round)")])
        self.spin_w = self.spin(t("耳の幅:", "Ear width:"), 52, 15, 110, 2)
        self.spin_h = self.spin(t("耳の高さ:", "Ear height:"), 52, 15, 140, 2)
        self.spin_open = self.spin(t("左右の耳の開き（てっぺんからの角度）:", "Ear position (angle from the top):"), 36, 15, 65, 1, "°", 0)
        self.common(0, 4)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        w, h = ((52, 52), (46, 72), (46, 40))[self.combo_kind.currentIndex()]
        self.spin_w.setValue(w)
        self.spin_h.setValue(h)
        self.refresh()

    def values(self):
        return dict(self.base(), kind=self.combo_kind.currentIndex(), ear_w=self.spin_w.value(), ear_h=self.spin_h.value(), open=self.spin_open.value())

    def status(self):
        v = self.values()
        if v["ear_w"] / 2 + 3 > v["head"] * 0.55 * math.sin(math.radians(v["open"])):
            return [], [t("左右の耳がぶつかります。耳の幅をせまくするか、開きを大きくしてください。", "The ears overlap. Make them narrower or move them apart.")], False
        lines = ["<b>" + t(f"耳 {v['ear_w']:g} × {v['ear_h']:g} mm、頭の幅 {v['head']:g} mm 用", f"Ears {v['ear_w']:g} x {v['ear_h']:g} mm, for a {v['head']:g} mm wide head") + "</b>", t("頭の幅は、子ども 130 mm、大人 145〜155 mm がめやすです。", "Head width is about 130 mm for children and 145 to 155 mm for adults.")]
        return lines, self.notes(v), True

    def paint(self, painter, width, height):
        v = self.values()
        self.draw(painter, width, height, v, *ears(v))


class Tool_MakeCatEars:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "cat_ears.png"), "MenuText": "猫耳のカチューシャ作成",
                "ToolTip": "猫耳の付いたカチューシャを作ります。キツネ・クマの耳も選べます。頭の幅に合わせられ、内側にすべり止めの歯が付きます"}

    def Activated(self):
        dlg = CatEarsDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("猫耳のカチューシャ作成", "Cat Ear Headband"), "CatEars", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeCatEars", Tool_MakeCatEars())

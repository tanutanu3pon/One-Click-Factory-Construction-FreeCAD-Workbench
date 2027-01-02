# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Goods/MakeBookHolder.py
"""ブックホルダー。本を片手で開いておく親指の道具と、開いた本を押さえる棒"""
import math

import FreeCADGui
import Part

import Core.Charm as Charm
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

THUMB, WING, BAR = range(3)
COLORS = ((0.72, 0.52, 0.34), (0.45, 0.30, 0.20), (0.35, 0.60, 0.85), (0.95, 0.60, 0.65), (0.93, 0.93, 0.91))


def outline(v):
    """親指にはめる板の輪郭"""
    d, W = v["finger"], v["wide"]
    R = d / 2 + 7
    if v["kind"] == THUMB:                           # 三角に近い、角の丸い形。下のまっすぐな辺でページを押さえる
        return [("line", (-W / 2, -R + 1)), ("line", (W / 2, -R + 1)), ("arc", (W / 2 + 2.6, -R + 4.4), (W / 2 - 0.5, -R + 8)), ("curve", [(R * 1.05, R * 0.35), (R * 0.72, R * 0.80), (0, R * 1.02), (-R * 0.72, R * 0.80), (-R * 1.05, R * 0.35), (-W / 2 + 0.5, -R + 8)]), ("arc", (-W / 2 - 2.6, -R + 4.4), (-W / 2, -R + 1))]
    return [("line", (-W / 2, -R * 0.55)), ("curve", [(-W * 0.3, -R * 0.95), (0, -R * 1.0), (W * 0.3, -R * 0.95), (W / 2, -R * 0.55)]), ("curve", [(W * 0.49, R * 0.2), (W * 0.33, R * 0.85), (R * 0.9, R * 0.62), (0, R * 1.05), (-R * 0.9, R * 0.62), (-W * 0.33, R * 0.85), (-W * 0.49, R * 0.2), (-W / 2, -R * 0.55)])]


def build(v, step=None):
    color = COLORS[v["color"]]
    if v["kind"] != BAR:
        th = v["thick"]
        body = Charm.flat(outline(v), [], th)
        body = Kit.soften(body, [e for e in body.Edges if abs(e.BoundBox.ZMax - e.BoundBox.ZMin) < 1e-6], min(1.2, th / 4))
        hole = Part.makeCone(v["finger"] / 2 + 0.6, v["finger"] / 2 - 0.4, th + 0.02, vec(0, 0, -0.01))          # 抜けにくいように、少しすぼめる
        return [("Book_Thumb", t("ブックホルダー", "Book holder"), Kit.carve(body, [hole]), color)]
    # 開いた本の上に渡す棒。両はしのかぎを、表紙のふちに引っかける
    L, b, th = v["open"], 14.0, v["thick"]
    gap = v["book"] / 2 + 3
    ring = [(-L / 2 - th, 0), (L / 2 + th, 0), (L / 2 + th, -gap - th), (L / 2 - 9, -gap - th), (L / 2 - 9, -gap), (L / 2, -gap), (L / 2, -th), (-L / 2, -th), (-L / 2, -gap), (-L / 2 + 9, -gap), (-L / 2 + 9, -gap - th), (-L / 2 - th, -gap - th)]
    return [("Book_Bar", t("ページを押さえる棒", "Page holding bar"), Kit.plate(ring, b), color)]


class BookHolderDialog(Kit.KitDialog):
    PICTURE = (400, 280)

    def __init__(self, parent=None):
        super(BookHolderDialog, self).__init__(t("ブックホルダー作成", "Book Holder"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("親指で開いておく（シンプル）", "Thumb holder (simple)"), t("親指で開いておく（羽の形）", "Thumb holder (wing shape)"), t("開いた本に渡す棒", "Bar across an open book")])
        self.spin_finger = self.spin(t("親指の太さ（直径）:", "Thumb diameter:"), 21, 14, 32, 0.5)
        self.spin_wide = self.spin(t("幅:", "Width:"), 78, 50, 120, 2)
        self.spin_thick = self.spin(t("厚さ:", "Thickness:"), 8, 3, 15, 0.5)
        self.spin_open = self.spin(t("開いた本の幅:", "Open book width:"), 220, 120, 450, 5)
        self.spin_book = self.spin(t("本の厚さ（閉じたとき）:", "Book thickness (closed):"), 18, 4, 80, 1)
        self.combo_color = self.combo(t("色:", "Color:"), [t("木の色", "Wood"), t("こげ茶", "Dark brown"), t("水色", "Light blue"), t("ピンク", "Pink"), t("白", "White")])
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        self.spin_thick.setValue(4 if self.combo_kind.currentIndex() == BAR else 8)
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "finger": self.spin_finger.value(), "wide": self.spin_wide.value(), "thick": self.spin_thick.value(), "open": self.spin_open.value(), "book": self.spin_book.value(), "color": self.combo_color.currentIndex()}

    def status(self):
        v = self.values()
        bar = v["kind"] == BAR
        for box in (self.spin_finger, self.spin_wide):
            box.setEnabled(not bar)
        for box in (self.spin_open, self.spin_book):
            box.setEnabled(bar)
        if not bar and v["wide"] < v["finger"] * 1.6 + 22:
            return [], [t("親指の穴に対して、幅がせまいです。", "Too narrow for the thumb hole.")], False
        if bar:
            return [t("本を開いて上に置き、両はしのかぎを表紙のふちに引っかけます。", "Lay it over the open book and hook both ends on the covers.")], [t("本の幅は、開いた状態で、表紙の端から端まで測ってください。", "Measure the open book from cover edge to cover edge.")], True
        return [t("親指にはめて、開いた本のまん中に置くと、片手で読めます。", "Wear it on your thumb and hold the book open with one hand.")], [t("ふちが手に当たるときは、紙やすりで丸めてください。", "Sand the edges if they feel sharp.")], True

    def paint(self, painter, width, height):
        v = self.values()
        tone = tuple(int(255 * c) for c in COLORS[v["color"]])
        if v["kind"] == BAR:
            L, th, gap = v["open"], v["thick"], v["book"] / 2 + 3
            place, _k = Kit.fit([(-L / 2 - th, -gap - th - 14), (L / 2 + th, 14)], width, height)
            for s in (-1, 1):
                Kit.polygon(painter, place, [(0, -th - 2), (s * L * 0.25, -th + 0), (s * (L / 2 - 2), -th - 1), (s * (L / 2 - 2), -gap + 1), (0, -gap - 1)], (246, 242, 230))
            Kit.polygon(painter, place, [(-L / 2 - th, 0), (L / 2 + th, 0), (L / 2 + th, -gap - th), (L / 2 - 9, -gap - th), (L / 2 - 9, -gap), (L / 2, -gap), (L / 2, -th), (-L / 2, -th), (-L / 2, -gap), (-L / 2 + 9, -gap), (-L / 2 + 9, -gap - th), (-L / 2 - th, -gap - th)], tone)
            return
        ring = Charm.points(outline(v))
        W, R = v["wide"], v["finger"] / 2 + 7
        place, _k = Kit.fit([(-W * 0.75, -R * 1.5), (W * 0.75, R * 1.5)], width, height)
        for s in (-1, 1):
            Kit.polygon(painter, place, [(0, -R * 1.5), (s * W * 0.75, -R * 1.35), (s * W * 0.75, R * 1.5), (0, R * 1.35)], (246, 242, 230))
            for i in range(5):
                Kit.polyline(painter, place, [(s * W * 0.1, R * (1.1 - i * 0.16)), (s * W * 0.68, R * (1.22 - i * 0.16))], (196, 196, 200), 1)
        Kit.polygon(painter, place, ring, tone)
        Kit.polygon(painter, place, Kit.circle(0, 0, v["finger"] / 2, 48), (246, 242, 230))


class Tool_MakeBookHolder:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "book_holder.png"), "MenuText": "ブックホルダー作成",
                "ToolTip": "本を開いたままにする道具を作ります。親指にはめて片手で読める物（2つの形）と、開いた本に渡して表紙に引っかける棒の3種類です"}

    def Activated(self):
        dlg = BookHolderDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("ブックホルダー作成", "Book Holder"), "BookHolder", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeBookHolder", Tool_MakeBookHolder())

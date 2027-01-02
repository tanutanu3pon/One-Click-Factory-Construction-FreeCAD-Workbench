# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Goods/MakeBookStand.py
"""ブックスタンド。本立て（ブックエンド）・書見台・差し込んで組む X 形の台"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

END, READ, CROSS = range(3)
COLORS = ((0.72, 0.52, 0.34), (0.20, 0.20, 0.22), (0.93, 0.93, 0.91), (0.30, 0.45, 0.60), (0.75, 0.30, 0.28))


def side(points, wide, y):
    """(x, z) の輪郭を、y から wide だけ伸ばす"""
    ring = [vec(x, y, z) for x, z in points]
    made = Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, wide, 0))
    if made.Volume < 0:
        made.reverse()
    return made


def build(v, step=None):
    k, W, H, th, color = v["kind"], v["wide"], v["high"], v["thick"], COLORS[v["color"]]
    if k == END:                                     # L 形。底の板は、本の下に敷く
        D = v["deep"]
        back = Kit.slab(-W / 2, 0, W, H, th, 12)
        back.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
        back.translate(vec(0, th, 0))                # y = 0 から th が立つ板
        foot = Kit.slab(-W / 2, 0, W, D, 2.0, 8)
        rib = [vec(-th / 2, 0.01, 1), vec(-th / 2, -0.28 * H, 1), vec(-th / 2, -0.28 * H, 3), vec(-th / 2, 0.01, 0.72 * H)]
        rib = Part.Face(Part.makePolygon(rib + rib[:1])).extrude(vec(th, 0, 0))
        tail = Kit.slab(-W / 2, -0.30 * H, W, 0.30 * H + th, 2.0, 8)
        made = Kit.join(back, [foot, tail, rib])
        if v["window"] and W > 70 and H > 90:        # 軽くする窓
            made = Kit.carve(made, [_window(s * W * 0.24, W * 0.24, H, th) for s in (-1, 1)])
        rows = [("Book_End", t("本立て", "Bookend"), made, color)]
        if v["pair"]:
            other = made.copy()
            other.rotate(vec(0, 0, 0), vec(0, 0, 1), 180)
            other.translate(vec(0, max(260.0, 2.2 * D), 0))
            rows.append(("Book_End", t("本立て（もう1つ）", "Bookend (second)"), other, color))
        return rows
    if k == READ:                                    # 書見台。本は、手前の受けにのせて、後ろの板にもたれる
        a = math.radians(v["lean"])
        c, s = math.cos(a), math.sin(a)
        ledge, lip = v["book"] + 6, 14.0
        x0 = ledge * s + th                          # 受けの先が前へ出る分

        def _at(u, w):                               # u = 板に沿って上へ、w = 板から手前へ
            return x0 + u * c - w * s, 8 + u * s + w * c
        panel = side([_at(0, 0), _at(H, 0), _at(H, -th), _at(0, -th)], W, -W / 2)
        shelf = side([_at(0, -th), _at(-th, -th), _at(-th, ledge + th), _at(0, ledge + th)], W, -W / 2)
        stops = [side([_at(-0.5, ledge), _at(lip, ledge), _at(lip, ledge + th), _at(-0.5, ledge + th)], 26, y) for y in (-W * 0.3 - 13, W * 0.3 - 13)]
        top = _at(H * 0.86, -th / 2)
        foot = _at(-th, ledge + th)
        xb = top[0] + 0.30 * H
        legs = []
        for y in (-W * 0.34, W * 0.34 - th):         # 左右の三角の足
            legs.append(side([(foot[0] + 1, 0), (xb, 0), (xb, 6), (top[0] + 1, top[1]), _at(-th / 2, -th / 2), (foot[0] + 1, max(foot[1] - 0.2, 3))], th, y))
        tie = Part.makeBox(th, W * 0.68, 12, vec(xb - 14 - th, -W * 0.34, 0))
        return [("Book_Rest", t("書見台", "Book rest"), Kit.join(panel, [shelf] + stops + legs + [tie]), color)]
    # X 形: 同じ大きさの板2枚を、切りこみで差し込む
    L = v["high"] * 1.25
    play = v["play"]
    cross = 0.38 * L                                 # 交わる所の、下からの高さ
    ang = 2 * math.asin(min(0.95, v["spread"] / 2 / L))
    need = (th / math.sin(ang) + th / math.tan(ang) + 2 * play)                                # ななめに通る板の、切りこみの高さ
    rows = []
    for m, name in enumerate((t("板 1", "Panel 1"), t("板 2", "Panel 2"))):
        one = Kit.slab(-W / 2, 0, W, L, th, 10)
        # 切りこみは、片側のふちからまん中まで。2枚を横からすべらせて組む
        x0 = -W / 2 - 1 if m == 0 else -play
        one = Kit.carve(one, [Part.makeBox(W / 2 + 1 + play, need, th + 2, vec(x0, cross - need / 2, -1))])
        rows.append(("Book_Panel", name, one, color if m == 0 else tuple(min(1.0, c * 1.15) for c in color)))
    if v["ready"]:                                   # 組んだ形。交わる線のまわりで、半分ずつ傾ける
        out = []
        for (a, b, s_, c_), q in zip(rows, (1, -1)):
            s_.translate(vec(0, -cross, -th / 2))
            s_.rotate(vec(0, 0, 0), vec(1, 0, 0), 90 + q * math.degrees(ang) / 2)
            s_.translate(vec(0, 0, cross * math.cos(ang / 2) + th / 2 * math.sin(ang / 2)))
            out.append((a, b, s_, c_))
        return out
    rows[1][2].translate(vec(W + 12, 0, 0))
    return rows


def _window(x, wide, H, th):
    """立った板にあける、角の丸い窓"""
    made = Kit.slab(x - wide / 2, H * 0.36, wide, H * 0.44, 3 * th, 8)
    made.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
    made.translate(vec(0, 2 * th, 0))
    return made


class BookStandDialog(Kit.KitDialog):
    PICTURE = (400, 320)

    def __init__(self, parent=None):
        super(BookStandDialog, self).__init__(t("ブックスタンド作成", "Book Stand"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("本立て（ブックエンド）", "Bookend"), t("書見台（開いた本をのせる）", "Book rest (holds an open book)"), t("X 形の台（2枚を差し込む）", "X-shaped stand (two interlocking panels)")])
        self.spin_wide = self.spin(t("幅:", "Width:"), 110, 60, 400, 10)
        self.spin_high = self.spin(t("高さ（板の長さ）:", "Height (panel length):"), 150, 60, 350, 10)
        self.spin_deep = self.spin(t("本の下に敷く板の長さ（本立て）:", "Length under the books (bookend):"), 110, 40, 250, 10)
        self.spin_thick = self.spin(t("板の厚さ:", "Panel thickness:"), 4, 2.5, 12, 0.5)
        self.spin_lean = self.spin(t("板の傾き（書見台）:", "Panel angle (book rest):"), 65, 35, 80, 5, "°", 0)
        self.spin_book = self.spin(t("本の厚さ（書見台）:", "Book thickness (book rest):"), 30, 8, 80, 5)
        self.spin_spread = self.spin(t("開いたときの幅（X 形）:", "Spread when open (X-shape):"), 130, 50, 300, 10)
        self.spin_play = self.spin(t("切りこみのすき間（X 形）:", "Slot clearance (X-shape):"), 0.4, 0.1, 1.5, 0.1)
        self.chk_window = self.check(t("軽くする窓をあける（本立て）", "Cut weight-saving windows (bookend)"), True)
        self.chk_pair = self.check(t("左右1組にする（本立て）", "Make a pair (bookends)"), True)
        self.chk_ready = self.check(t("組んだ形で作る（X 形。外すと、印刷用に並べる）", "Show assembled (X-shape; off: laid flat for printing)"), True)
        self.combo_color = self.combo(t("色:", "Color:"), [t("木の色", "Wood"), t("黒", "Black"), t("白", "White"), t("青", "Blue"), t("赤", "Red")])
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        wide, high, thick = ((110, 150, 4), (220, 190, 5), (200, 210, 5))[self.combo_kind.currentIndex()]
        was, self._ready = self._ready, False
        self.spin_wide.setValue(wide)
        self.spin_high.setValue(high)
        self.spin_thick.setValue(thick)
        self._ready = was
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "wide": self.spin_wide.value(), "high": self.spin_high.value(), "deep": self.spin_deep.value(), "thick": self.spin_thick.value(), "lean": self.spin_lean.value(), "book": self.spin_book.value(), "spread": self.spin_spread.value(), "play": self.spin_play.value(),
                "window": self.chk_window.isChecked(), "pair": self.chk_pair.isChecked(), "ready": self.chk_ready.isChecked(), "color": self.combo_color.currentIndex()}

    def status(self):
        v = self.values()
        k = v["kind"]
        for boxes, n in (((self.spin_deep, self.chk_window, self.chk_pair), END), ((self.spin_lean, self.spin_book), READ), ((self.spin_spread, self.spin_play, self.chk_ready), CROSS)):
            for box in boxes:
                box.setEnabled(k == n)
        notes = []
        if k == END:
            lines = [t("底の板の上に本を立てます。本の重さで、倒れにくくなります。", "Books stand on the base plate, and their weight keeps it upright.")]
            notes.append(t("すべるときは、裏にすべり止めを貼ってください。", "Add a non-slip pad underneath if it slides."))
        elif k == READ:
            lines = [t(f"本の厚さ {v['book']:g} mm までのせられます。前の2つの出っ張りで、ページを押さえます。", f"Holds books up to {v['book']:g} mm thick. The two front stops keep the pages open.")]
            if v["high"] < 140:
                notes.append(t("大きな本は、上が倒れることがあります。", "Large books may tip over the top."))
        else:
            L = v["high"] * 1.25
            if v["spread"] > 1.5 * L:
                return [], [t("開いた幅が、板の長さに対して大きすぎます。", "The spread is too large for the panel length.")], False
            ang = 2 * math.degrees(math.asin(min(0.95, v["spread"] / 2 / L)))
            lines = [t(f"板は2枚とも {v['wide']:g} × {L:.0f} mm。開く角度は約 {ang:.0f}°です。", f"Both panels are {v['wide']:g} x {L:.0f} mm. They open to about {ang:.0f} degrees.")]
            notes.append(t("切りこみがきついときは、すき間を増やしてください。", "Increase the clearance if the slots are tight."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        k, H, th, tone = v["kind"], v["high"], v["thick"], tuple(int(255 * c) for c in COLORS[v["color"]])
        if k == END:                                 # 横から
            D = v["deep"]
            place, _k = Kit.fit([(-0.32 * H, 0), (D + 20, H + 5)], width, height)
            for i, (w, h, c) in enumerate(((22, 0.86, (190, 80, 70)), (16, 0.95, (90, 140, 190)), (26, 0.78, (230, 190, 90)), (18, 0.9, (110, 160, 110)))):
                x = th + sum((22, 16, 26, 18)[:i])
                if x + w < D + 15:
                    Kit.polygon(painter, place, Kit.box(x, 2, x + w, H * h), c)
            Kit.polygon(painter, place, [(0, 2), (-0.28 * H, 2), (-0.28 * H, 3), (0, 0.72 * H)], tuple(int(c * 0.8) for c in tone))
            Kit.polygon(painter, place, Kit.box(-0.30 * H, 0, D, 2), tone)
            Kit.polygon(painter, place, Kit.box(0, 0, th, H), tone)
        elif k == READ:
            a = math.radians(v["lean"])
            c, s, ledge = math.cos(a), math.sin(a), v["book"] + 6

            def _at(u, w):
                return ledge * s + th + u * c - w * s, 8 + u * s + w * c
            top, foot = _at(H * 0.86, -th / 2), _at(-th, ledge + th)
            xb = top[0] + 0.30 * H
            place, _k = Kit.fit([(foot[0] - 10, 0), (xb + 5, max(_at(H, 0)[1], H * s) + 12)], width, height)
            Kit.polygon(painter, place, [(foot[0] + 1, 0), (xb, 0), (xb, 6), (top[0], top[1]), _at(-th / 2, -th / 2), (foot[0] + 1, max(foot[1], 3))], tuple(int(q * 0.8) for q in tone))
            Kit.polygon(painter, place, [_at(1, 1), _at(H * 0.95, 1), _at(H * 0.95, v["book"]), _at(1, v["book"])], (244, 240, 228))
            Kit.polygon(painter, place, [_at(0, 0), _at(H, 0), _at(H, -th), _at(-th, -th), _at(-th, ledge + th), _at(14, ledge + th), _at(14, ledge), _at(0, ledge)], tone)
        else:
            L = H * 1.25
            ang = math.asin(min(0.95, v["spread"] / 2 / L))
            place, _k = Kit.fit([(-L * math.sin(ang), 0), (L * math.sin(ang), L * math.cos(ang))], width, height)
            for q in (-1, 1):
                x, z, cr = q * math.sin(ang), math.cos(ang), 0.38 * L
                Kit.polyline(painter, place, [(-cr * x, 0), ((L - cr) * x, L * z)], tone, 7)
            m = (L - 0.38 * L) * math.sin(ang)
            Kit.polygon(painter, place, [(0, 0.44 * L * math.cos(ang)), (m * 0.95, L * math.cos(ang) * 0.99), (0, 0.80 * L * math.cos(ang)), (-m * 0.95, L * math.cos(ang) * 0.99)], (244, 240, 228))


class Tool_MakeBookStand:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "book_stand.png"), "MenuText": "ブックスタンド作成",
                "ToolTip": "本を立てる台を作ります。左右1組の本立て（ブックエンド）、開いた本をのせて読む書見台、2枚の板を差し込んで組む X 形の台の3種類です"}

    def Activated(self):
        dlg = BookStandDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("ブックスタンド作成", "Book Stand"), "BookStand", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeBookStand", Tool_MakeBookStand())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Sport/MakeLaceLock.py
"""靴ひもを止める道具。みぞではさむ板・コードストッパー・結ばなくてよい伸びる帯・輪を押さえるバンド。底が z = 0"""
import math

import FreeCADGui
import Part

import Core.Charm as Charm
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

PLATE, STOP, ELASTIC, STRAP = range(4)
COLORS = ((0.20, 0.21, 0.24), (0.95, 0.95, 0.93), (0.90, 0.25, 0.22), (0.20, 0.45, 0.85), (0.60, 0.85, 0.20), (0.98, 0.50, 0.15))


def rows_of(v):
    """伸びる帯の長さ: つま先の側から足首の側へ、少しずつ長く"""
    n = v["rows"]
    return [v["near"] + (v["far"] - v["near"]) * i / max(n - 1, 1) for i in range(n)]


def parts(v):
    """1つ分: [(名前, 表示名, 形)]。横の大きさも返す"""
    k, d = v["kind"], v["lace"]
    if k == PLATE:                                   # 穴からひもを通し、せまくなるみぞへ引っかける
        W, H, th = 30.0 + d, 20.0 + 1.5 * d, v["thick"]
        body = Kit.slab(-W / 2, -H / 2, W, H, th, 6)
        body = Kit.soften(body, [e for e in body.Edges if abs(e.BoundBox.ZMax - e.BoundBox.ZMin) < 1e-6], min(1.0, th / 4))
        cuts = []
        for s in (-1, 1):
            x, r, tip = s * W * 0.27, d / 2 + 0.6, d * 0.22
            y0, y1 = -H * 0.18, H / 2 - 3.0
            cuts.append(Part.makeCylinder(r, th + 2, vec(x, y0, -1)))
            cuts.append(Kit.plate([(x - r * 0.72, y0), (x + r * 0.72, y0), (x + tip, y1), (x - tip, y1)], th + 2, -1))
            for i in range(3):                       # すべり止めの刻み
                y = y0 + (y1 - y0) * (0.5 + 0.16 * i)
                q = r * 0.72 + (tip - r * 0.72) * (y - y0) / (y1 - y0)
                cuts.append(Kit.plate([(x - q - 0.45, y - 0.35), (x + q + 0.45, y - 0.35), (x + q + 0.45, y + 0.35), (x - q - 0.45, y + 0.35)], th + 2, -1))
        return [("Lace_Lock", t("ひもを止める板", "Lace lock plate"), Kit.carve(body, cuts))], W, H
    if k == STOP:                                    # 外側の筒と、ばねで押し上げる中の棒。穴がずれてひもをはさむ
        R, H = d + 5.5, 2 * d + 15.0
        deep = H - 2.5                               # 中の空洞の深さ
        r = R - 2.2
        outer = Part.makeCylinder(R, H)
        outer = Kit.soften(outer, [e for e in outer.Edges if e.BoundBox.ZLength < 1e-6], 1.0)
        z = H * 0.62
        wide = 2 * d + 0.8
        hole = Kit.slab(-wide / 2, -(d + 0.8) / 2, wide, d + 0.8, 4 * R, (d + 0.8) / 2 - 0.05)
        hole.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
        outer = Kit.carve(outer, [Part.makeCylinder(r, deep + 1, vec(0, 0, 2.5)), hole.translated(vec(0, 2 * R, z))])
        push = 6.0                                   # 押しこむ深さ。底まで押すと、穴の高さがそろう
        tall = deep + push
        pin = Part.makeCylinder(r - 0.25, tall)
        pin = Kit.soften(pin, [e for e in pin.Edges if e.BoundBox.ZMin > tall - 1e-3], 0.8)
        pin = Kit.carve(pin, [hole.translated(vec(0, 2 * R, z - 2.5)), Part.makeCylinder(min(2.8, r - 2.0), 3.0, vec(0, 0, -0.01))])          # 底のくぼみは、ばねの受け
        pin.translate(vec(2 * R + 6, 0, 0))
        return [("Lace_Body", t("外側の筒", "Outer barrel"), outer), ("Lace_Button", t("押すボタン", "Push button"), pin)], 4 * R + 10, 2 * R
    if k == STRAP:                                   # ちょうちょ結びの輪を、まとめて押さえる帯
        L, w, th = 78.0, 14.0, v["thick"] * 0.6 + 0.6
        ring = [("line", (0, -w / 2)), ("line", (L, -w / 2)), ("arc", (L + w / 2, 0), (L, w / 2)), ("line", (0, w / 2)), ("arc", (-w / 2, 0), (0, -w / 2))]
        slots = [("round", L - 2 - 7 * i, 0, 2.3) for i in range(4)]
        body = Charm.flat(ring, slots, th)
        peg = Part.makeCylinder(2.1, 2 * th + 0.6)
        knob = Part.makeCone(3.3, 2.0, 1.8, vec(0, 0, 2 * th + 0.4))
        pass_ = [Kit.slab(x - 1.2, -w / 2 + 2.2, 2.4, w - 4.4, th + 2, 1.1).translated(vec(0, 0, -1)) for x in (12.0, 20.0)]                # ひもを通して、なくさないようにする
        return [("Lace_Strap", t("ひもを押さえる帯", "Lace strap"), Kit.carve(Kit.join(body, [peg, knob]), pass_))], L + w, w
    th, out, y = v["thick"] * 0.55 + 0.9, [], 0.0    # 左右の穴に、はしの棒をくぐらせて留める
    for i, L in enumerate(rows_of(v)):
        bar = Kit.slab(-L / 2, -3.0, L, 6.0, th, 1.5)
        ends = []
        for s in (-1, 1):
            tog = Kit.slab(s * (L / 2 + 1.6) - 2.0, -6.5, 4.0, 13.0, th + 0.9, 1.9)
            ends += [tog, Part.makeBox(4, v["eyelet"] * 0.62, th, vec(s * (L / 2 - 0.5) - 2, -v["eyelet"] * 0.31, 0))]
        neck = [Kit.slab(s * (L / 2 - 4.0) - 1.6, y_, 3.2, 3.2 - v["eyelet"] * 0.28, th + 2, 0.5).translated(vec(0, 0, -1)) for s in (-1, 1) for y_ in (v["eyelet"] * 0.28, -3.2)]
        out.append(Kit.carve(Kit.join(bar, ends), neck).translated(vec(0, y, 0)))
        y += 17.0
    return [("Lace_Elastic", t(f"伸びる帯 {i + 1}段目", f"Elastic lace, row {i + 1}"), s) for i, s in enumerate(out)], max(rows_of(v)) + 8, y


def build(v, step=None):
    one, wide, _deep = parts(v)
    n = 2 if v["pair"] else 1
    return [(a, b, s.translated(vec(i * (wide + 8), 0, 0)), COLORS[v["color"]]) for i in range(n) for a, b, s in one]


class LaceLockDialog(Kit.KitDialog):
    PICTURE = (400, 300)

    def __init__(self, parent=None):
        super(LaceLockDialog, self).__init__(t("靴ひもを止める道具作成", "Shoelace Lock"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("みぞではさむ板（ばねなし）", "Groove plate (no spring)"), t("コードストッパー（押すとゆるむ）", "Cord stopper (press to loosen)"), t("結ばない伸びる帯（ひもの代わり）", "No-tie elastic laces"), t("結び目の輪を押さえる帯", "Strap that holds the bow")])
        self.spin_lace = self.spin(t("ひもの太さ:", "Lace diameter:"), 4, 2, 8, 0.5)
        self.spin_thick = self.spin(t("厚さ:", "Thickness:"), 4, 2, 8, 0.5)
        self.spin_eyelet = self.spin(t("靴の穴の直径（伸びる帯）:", "Eyelet diameter (elastic):"), 5, 3, 9, 0.5)
        self.spin_rows = self.whole(t("穴の段の数（伸びる帯）:", "Eyelet rows (elastic):"), 6, 2, 9)
        self.spin_near = self.spin(t("いちばん下の穴の間（伸びる帯）:", "Gap at the lowest row (elastic):"), 28, 15, 80, 1)
        self.spin_far = self.spin(t("いちばん上の穴の間（伸びる帯）:", "Gap at the top row (elastic):"), 48, 15, 110, 1)
        self.chk_pair = self.check(t("左右の靴の分（2組）", "Make two (one per shoe)"), True)
        self.combo_color = self.combo(t("色:", "Color:"), [t("黒", "Black"), t("白", "White"), t("赤", "Red"), t("青", "Blue"), t("黄緑", "Lime"), t("オレンジ", "Orange")])
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "lace": self.spin_lace.value(), "thick": self.spin_thick.value(), "eyelet": self.spin_eyelet.value(), "rows": self.spin_rows.value(), "near": self.spin_near.value(), "far": self.spin_far.value(), "pair": self.chk_pair.isChecked(), "color": self.combo_color.currentIndex()}

    def status(self):
        v = self.values()
        k = v["kind"]
        self.spin_lace.setEnabled(k in (PLATE, STOP))
        self.spin_thick.setEnabled(k != STOP)
        for box in (self.spin_eyelet, self.spin_rows, self.spin_near, self.spin_far):
            box.setEnabled(k == ELASTIC)
        soft = t("やわらかい材料（TPU など）で印刷してください。", "Print in a flexible material such as TPU.")
        lines, notes = {PLATE: ([t("丸い穴に下からひもを通し、締めてから、上のみぞへ引っかけます。", "Thread the laces up through the round holes, tighten, and pull them into the grooves.")], [t("1本ずつ別のみぞに入れます。余ったひもは、靴の中へ入れてください。", "Use one groove per lace and tuck in the loose ends.")]),
                        STOP: ([t("2本のひもを穴に通します。押すとゆるみ、はなすと止まります。", "Run both laces through the hole. Press to loosen, release to lock.")], [t(f"底に、外径 {min(5.0, 2 * (v['lace'] + 3.3 - 2.0)):.0f} mm くらい・長さ 10 mm の圧縮ばねを入れます。", f"Put a compression spring about {min(5.0, 2 * (v['lace'] + 3.3 - 2.0)):.0f} mm wide and 10 mm long in the bottom.")]),
                        ELASTIC: ([t("靴の左右の穴に、はしの棒をくぐらせて留めます。脱ぎはきが楽になります。", "Push the end bars through the eyelets on both sides. Shoes slip on and off easily.")], [soft, t("穴と穴の間は、靴をはいて、ちょうどよいきつさのときに測ってください。", "Measure the gaps while wearing the shoe at the right tightness.")]),
                        STRAP: ([t("帯の2つの穴にひもを通しておき、ちょうちょ結びの輪を巻いて留めます。", "Keep the strap on the laces through its two slots, then wrap it around the bow.")], [soft])}[k]
        notes.append(t("走る前に、ほどけないか確かめてください。ひもが長いまま出ていると、踏んで転ぶことがあります。", "Check that it holds before running. Long loose laces can trip you."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        k, d, tone = v["kind"], v["lace"], tuple(int(255 * c) for c in COLORS[v["color"]])
        if k == PLATE:
            W, H = 30 + d, 20 + 1.5 * d
            place, _k = Kit.fit([(-W / 2 - 2, -H / 2 - 12), (W / 2 + 2, H / 2 + 12)], width, height)
            for s in (-1, 1):
                Kit.polyline(painter, place, [(s * W * 0.27, -H / 2 - 12), (s * W * 0.27, -H * 0.18)], (200, 196, 186), 9)
            Kit.polygon(painter, place, Kit.box(-W / 2, -H / 2, W / 2, H / 2), tone)
            for s in (-1, 1):
                x, r, tip, y0, y1 = s * W * 0.27, d / 2 + 0.6, d * 0.22, -H * 0.18, H / 2 - 3
                Kit.polygon(painter, place, Kit.circle(x, y0, r, 32), (255, 255, 255), None)
                Kit.polygon(painter, place, [(x - r * 0.72, y0), (x + r * 0.72, y0), (x + tip, y1), (x - tip, y1)], (255, 255, 255), None)
                Kit.polyline(painter, place, [(x, y0), (x, y1 - 1), (x + s * 2, H / 2 + 11)], (226, 222, 212), 5)
        elif k == STOP:
            R, H = d + 5.5, 2 * d + 15
            place, _k = Kit.fit([(-R - 14, 0), (R + 14, H + 9)], width, height)
            z = H * 0.62
            Kit.polygon(painter, place, Kit.box(-R + 2.45, H - 4, R - 2.45, H + 6), tuple(min(255, int(c * 1.2) + 18) for c in tone))
            Kit.polygon(painter, place, Kit.box(-R, 0, R, H), tone)
            Kit.polygon(painter, place, Kit.box(-d - 0.4, z - d / 2 - 0.4, d + 0.4, z + d / 2 + 0.4), (255, 255, 255))
            for s in (-1, 1):
                Kit.polygon(painter, place, Kit.circle(s * d / 2, z, d / 2, 24), (226, 222, 212))
        elif k == ELASTIC:
            n, rows = v["rows"], rows_of(v)
            place, _k = Kit.fit([(-max(rows) / 2 - 16, -8), (max(rows) / 2 + 16, 17 * n)], width, height)
            Kit.polygon(painter, place, [(-rows[0] / 2 - 15, -8), (rows[0] / 2 + 15, -8), (rows[-1] / 2 + 15, 17 * n - 4), (-rows[-1] / 2 - 15, 17 * n - 4)], (236, 236, 240))
            for i, L in enumerate(rows):
                Kit.polygon(painter, place, Kit.box(-L / 2, 17 * i - 3, L / 2, 17 * i + 3), tone)
                for s in (-1, 1):
                    Kit.polygon(painter, place, Kit.box(s * (L / 2 + 1.6) - 2, 17 * i - 6.5, s * (L / 2 + 1.6) + 2, 17 * i + 6.5), tone)
        else:
            place, _k = Kit.fit([(-10, -20), (88, 20)], width, height)
            Kit.polygon(painter, place, Kit.box(0, -7, 78, 7) + [(0, 7)], tone)
            Kit.polygon(painter, place, Kit.circle(0, 0, 7, 32), tone, None)
            Kit.polygon(painter, place, Kit.circle(78, 0, 7, 32), tone, None)
            Kit.polygon(painter, place, Kit.circle(0, 0, 3.3, 24), tuple(min(255, int(c * 1.2) + 30) for c in tone))
            for i in range(4):
                Kit.polygon(painter, place, Kit.circle(76 - 7 * i, 0, 2.3, 20), (255, 255, 255))
            for x in (12, 20):
                Kit.polygon(painter, place, Kit.box(x - 1.2, -4.8, x + 1.2, 4.8), (255, 255, 255))


class Tool_MakeLaceLock:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "lace_lock.png"), "MenuText": "靴ひもを止める道具作成",
                "ToolTip": "スポーツ中に靴ひもがほどけないようにする道具を作ります。みぞではさむ板・コードストッパー・結ばない伸びる帯・結び目を押さえる帯の4種類です"}

    def Activated(self):
        dlg = LaceLockDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("靴ひもを止める道具作成", "Shoelace Lock"), "LaceLock", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeLaceLock", Tool_MakeLaceLock())

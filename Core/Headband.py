# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Headband.py
"""カチューシャの土台と、耳の付いたカチューシャの共通の部品。横に寝かせて作る（前が +z、頭のてっぺんが +y）"""
import math

import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.15, 0.15, 0.17), (0.96, 0.96, 0.94), (0.55, 0.38, 0.26), (0.62, 0.63, 0.66), (0.95, 0.62, 0.70), (0.93, 0.70, 0.38))


def color_names():
    return [t("黒", "Black"), t("白", "White"), t("茶色", "Brown"), t("灰色", "Grey"), t("ピンク", "Pink"), t("うす茶（トラ猫）", "Ginger")]


def line(v, n=48):
    """帯のまん中の線。両はしは少し内側へ入り、頭をかるくはさむ"""
    a, b = v["head"] / 2 + v["thick"] / 2, v["head"] * 0.56 + v["thick"] / 2
    return [(a * math.cos(q), b * math.sin(q)) for q in (math.radians(-38 + 256 * i / n) for i in range(n + 1))]


def spot(v, angle):
    """帯の外側の面の、角度 angle（度、90 = てっぺん）の所"""
    a, b, q = v["head"] / 2 + v["thick"], v["head"] * 0.56 + v["thick"], math.radians(angle)
    return a * math.cos(q), b * math.sin(q)


def band(v):
    """帯。内側に、すべり止めの小さな歯を付けられる"""
    body = Kit.plate(Kit.band(line(v), v["thick"]), v["wide"])
    if v["teeth"]:
        a, b = v["head"] / 2, v["head"] * 0.56
        bits = []
        for i in range(17):
            q = math.radians(10 + 160 * i / 16)
            x, y, c, s = a * math.cos(q), b * math.sin(q), math.cos(q), math.sin(q)
            ring = [(x + c * 0.8 - s * 1.3, y + s * 0.8 + c * 1.3), (x - c * 1.8, y - s * 1.8), (x + c * 0.8 + s * 1.3, y + s * 0.8 - c * 1.3)]
            bits.append(Kit.plate(ring, v["wide"] * 0.7, v["wide"] * 0.15))
        body = Kit.join(body, bits)
    return body


def put(ring, v, angle, tilt, sink):
    """耳の輪郭（根元が原点、上が +y）を、帯の上の位置へ移した点の並び"""
    x, y = spot(v, angle)
    q = math.radians(angle - 90 + tilt)
    c, s = math.cos(q), math.sin(q)
    return [(x + a * c - (b - sink) * s, y + a * s + (b - sink) * c) for a, b in ring]


def grow(ring, k, center):
    """中心に向かって k 倍に縮めた輪郭"""
    return [(center[0] + (x - center[0]) * k, center[1] + (y - center[1]) * k) for x, y in ring]


def rows(v, ears, inners):
    """[(名前, 表示名, 形, 色)]。ears・inners は、耳と内側の色の部分の輪郭（点の並び）"""
    plates = [Kit.plate(q, v["ear_t"]) for q in ears]
    body = Kit.join(band(v), plates)
    out = [("Band_Body", t("カチューシャ", "Headband"), body, COLORS[v["color"]])]
    if inners:
        out.append(("Band_Inner", t("耳の内側", "Inner ears"), Part.makeCompound([Kit.plate(q, 1.4, v["ear_t"]) for q in inners]), COLORS[v["inner"]]))
    return out


def smooth(ring, n=3):
    """角を丸めた点の並び（角を切る計算を n 回くり返す）"""
    for _i in range(n):
        out = []
        for a, b in zip(ring, ring[1:] + ring[:1]):
            out += [(a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25), (a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75)]
        ring = out
    return ring


class EarDialog(Kit.KitDialog):
    """耳の付いたカチューシャの、共通の入力欄"""
    PICTURE = (360, 360)

    def common(self, color, inner):
        self.spin_head = self.spin(t("頭の幅（耳の上のあたり）:", "Head width (above the ears):"), 145, 90, 190, 5)
        self.spin_wide = self.spin(t("帯の幅:", "Band width:"), 10, 5, 30, 1)
        self.spin_thick = self.spin(t("帯の厚さ:", "Band thickness:"), 3, 1.6, 6, 0.2)
        self.spin_ear = self.spin(t("耳の厚さ:", "Ear thickness:"), 5, 2, 20, 0.5)
        self.chk_teeth = self.check(t("内側に、すべり止めの歯を付ける", "Add grip teeth inside"), True)
        self.combo_color = self.combo(t("色:", "Color:"), color_names(), color)
        self.combo_inner = self.combo(t("耳の内側の色:", "Inner ear color:"), color_names(), inner)

    def base(self):
        return {"head": self.spin_head.value(), "wide": self.spin_wide.value(), "thick": self.spin_thick.value(), "ear_t": min(self.spin_ear.value(), self.spin_wide.value()), "teeth": self.chk_teeth.isChecked(), "color": self.combo_color.currentIndex(), "inner": self.combo_inner.currentIndex()}

    def notes(self, v):
        out = [t("耳の部分は、髪や布でおおうと本物らしくなります。", "Cover the ears with fur or fabric for a realistic look.")]
        if v["thick"] > 4:
            out.append(t("帯が厚いとかたくて、頭が痛くなることがあります。", "A thick band is stiff and may hurt."))
        out.append(t("折れると破片でけがをします。PETG など、粘りのある材料がおすすめです。", "Broken pieces can hurt. A tough material such as PETG is recommended."))
        return out

    def draw(self, painter, width, height, v, ears, inners):
        pts = Kit.band(line(v), v["thick"])
        every = pts + [q for e in ears for q in e]
        place, _k = Kit.fit([(min(q[0] for q in every), min(q[1] for q in every)), (max(q[0] for q in every), max(q[1] for q in every))], width, height)
        tone, pink = (tuple(int(255 * c) for c in COLORS[v[q]]) for q in ("color", "inner"))
        a, b = v["head"] / 2, v["head"] * 0.56
        Kit.polygon(painter, place, [(a * 0.97 * math.cos(q), b * 0.97 * math.sin(q)) for q in (math.pi * i / 30 for i in range(61))], (250, 236, 222), (226, 206, 188))
        for e in ears:
            Kit.polygon(painter, place, e, tone)
        for e in inners:
            Kit.polygon(painter, place, e, pink)
        Kit.polygon(painter, place, pts, tone)

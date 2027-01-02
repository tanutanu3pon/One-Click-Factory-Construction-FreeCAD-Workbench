# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Goods/MakeCordBand.py
"""シリコンコードバンド。コードを束ねる、やわらかい帯。輪郭を板として作る（シリコンや TPU で作る）"""
import math

import FreeCADGui
import Part

import Core.Charm as Charm
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

PEG, SLOT, CLIP, MOLD = range(4)
COLORS = ((0.25, 0.27, 0.30), (0.92, 0.92, 0.90), (0.35, 0.62, 0.85), (0.95, 0.55, 0.60), (0.45, 0.72, 0.52), (0.95, 0.75, 0.30))


def length(v):
    """帯の長さ。束を1周する分と、留める分"""
    return max(60.0, math.pi * v["bundle"] + 32)


def strap(L, w, head=0.0):
    """両はしの丸い帯の輪郭。左はしの中心が原点。head は左の丸い所の半径（0 なら帯と同じ幅）"""
    r, R = w / 2, max(head, w / 2)
    if R > r + 0.1:
        a = math.asin(r / R)
        x = R * math.cos(a)
        return [("line", (x, -r)), ("line", (L, -r)), ("arc", (L + r, 0), (L, r)), ("line", (x, r)), ("arc", (-R, 0), (x, -r))]
    return [("line", (0, -r)), ("line", (L, -r)), ("arc", (L + r, 0), (L, r)), ("line", (0, r)), ("arc", (-r, 0), (0, -r))]


def band(v):
    """帯1本"""
    w, th, L = v["wide"], v["thick"], length(v)
    if v["kind"] in (PEG, MOLD):                     # 頭の出っ張りを、穴に通して留める
        d = min(4.6, w * 0.42)
        holes = [("round", L - 4 - 7.0 * i, 0, d / 2 - 0.1) for i in range(v["holes"])]
        body = Charm.flat(strap(L, w), holes, th)
        top = 2 * th + 0.3                           # 帯2枚分より少し上に、抜け止めの頭
        knob = Part.makeCone(d / 2 + 1.0, d / 2 - 0.4, 1.8, vec(0, 0, top))
        peg = Part.makeCylinder(d / 2 - 0.3, top + 0.2)
        return Kit.join(body, [peg, knob])
    if v["kind"] == SLOT:                            # 細い先を、頭の穴に通して引く。とげで止まる
        R = w * 0.9
        body = Charm.flat(strap(L, w * 0.62, R), [], th)
        teeth = []
        for i in range(int((L - R - 18) / 5)):
            x = R + 8 + 5 * i
            for s in (-1, 1):
                teeth.append(Kit.plate([(x, s * w * 0.28), (x + 3.4, s * w * 0.28), (x + 3.4, s * w * 0.45)] if s > 0 else [(x, s * w * 0.28), (x + 3.4, s * w * 0.45), (x + 3.4, s * w * 0.28)], th))
        slot = Kit.slab(-th * 0.9, -w * 0.33, th * 1.8, w * 0.66, th + 2, th * 0.5).translated(vec(0, 0, -1))
        return Kit.carve(Kit.join(body, teeth), [slot])
    # 横からはめる C の形。机のふちでコードをまとめるのにも使える
    r = v["bundle"] / 2
    return Kit.hook_ring(r, th, 70, w, -90)


def build(v, step=None):
    one, color = band(v), COLORS[v["color"]]
    gap = v["wide"] * (2.2 if v["kind"] == SLOT else 1.35) if v["kind"] != CLIP else v["bundle"] + 2 * v["thick"] + 6
    many = [one.translated(vec(0, i * gap, 0)) for i in range(v["count"])]
    if v["kind"] != MOLD:
        return [("Cord_Band", t(f"コードバンド {i + 1}", f"Cord band {i + 1}"), s, color) for i, s in enumerate(many)]
    # シリコンを流しこむ型。帯をさかさまに沈めた、上のあいた箱
    L, w, deep = length(v), v["wide"], one.BoundBox.ZMax
    box = Part.makeBox(L + w + 14, gap * v["count"] + 10, deep + 3, vec(-w / 2 - 7, -gap / 2 - 5, 0))
    for s in many:                                   # 平らな裏を上にして、型の上の面とそろえる
        s.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        s.translate(vec(0, gap * (v["count"] - 1), deep + 3))
    many.append(Part.makeBox(1, 1, 1, vec(-w / 2 - 8, -gap / 2 - 6, deep + 2)))                # 上の面の目印（角を落とす）
    return [("Cord_Mold", t("シリコンを流す型", "Silicone mold"), Kit.carve(box, many), (0.80, 0.82, 0.85))]


class CordBandDialog(Kit.KitDialog):
    PICTURE = (420, 260)

    def __init__(self, parent=None):
        super(CordBandDialog, self).__init__(t("シリコンコードバンド作成", "Silicone Cord Band"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("穴に出っ張りを留める帯", "Strap with a peg and holes"), t("頭の穴に通して引く帯", "Pull-through strap"), t("横からはめる C 形", "C-shaped clip"), t("シリコンを流して作る型", "Mold for casting silicone")])
        self.spin_bundle = self.spin(t("束ねる太さ（直径）:", "Bundle diameter:"), 25, 6, 80, 1)
        self.spin_wide = self.spin(t("帯の幅:", "Strap width:"), 12, 7, 30, 1)
        self.spin_thick = self.spin(t("帯の厚さ:", "Strap thickness:"), 2, 1.2, 4, 0.2)
        self.spin_holes = self.whole(t("留める穴の数:", "Number of holes:"), 4, 1, 8)
        self.spin_count = self.whole(t("本数:", "Quantity:"), 3, 1, 12)
        self.combo_color = self.combo(t("色:", "Color:"), [t("黒", "Black"), t("白", "White"), t("青", "Blue"), t("ピンク", "Pink"), t("緑", "Green"), t("黄色", "Yellow")])
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "bundle": self.spin_bundle.value(), "wide": self.spin_wide.value(), "thick": self.spin_thick.value(), "holes": self.spin_holes.value(), "count": self.spin_count.value(), "color": self.combo_color.currentIndex()}

    def status(self):
        v = self.values()
        k = v["kind"]
        self.spin_holes.setEnabled(k in (PEG, MOLD))
        if k in (PEG, MOLD) and 7.0 * v["holes"] + 14 > length(v):
            return [], [t("穴の数が多すぎます。", "Too many holes.")], False
        notes = []
        if k == CLIP:
            lines = [t(f"内側の直径 {v['bundle']:g} mm。口を広げて、横からはめます。", f"Inner diameter {v['bundle']:g} mm. Open the gap and clip it on from the side.")]
        else:
            lines = ["<b>" + t(f"帯の長さ 約 {length(v) + v['wide']:.0f} mm、{v['count']} 本", f"Strap about {length(v) + v['wide']:.0f} mm long, {v['count']} pcs") + "</b>"]
        if k == MOLD:
            lines.append(t("型に2液のシリコンを流し、へらで平らにして、固まったらはがします。", "Pour two-part silicone into the mold, level it with a spatula and peel it out when cured."))
            notes.append(t("型には、先に離型剤を塗ってください。シリコンは、説明書どおりに量り、換気をしてください。", "Apply release agent first. Measure the silicone as instructed and ventilate."))
        else:
            notes.append(t("やわらかい材料（TPU など）で印刷してください。かたい樹脂では曲がらずに折れます。", "Print in a flexible material such as TPU. Rigid plastic will snap."))
        notes.append(t("電気を使っている間は、コードをきつく束ねないでください。熱がこもって危険です。", "Do not bundle power cords tightly while in use. They can overheat."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        tone, w, L = tuple(int(255 * c) for c in COLORS[v["color"]]), v["wide"], length(v)
        if v["kind"] == CLIP:
            r, th = v["bundle"] / 2, v["thick"]
            place, _k = Kit.fit([(-r - th - 2, -r - th - 2), (r + th + 2, r + th + 2)], width, height)
            for i in range(7):
                a = i * math.pi / 3
                q = 0 if i == 6 else r * 0.62
                Kit.polygon(painter, place, Kit.circle(q * math.cos(a), q * math.sin(a), r * 0.28, 24), (110, 116, 126))
            arc = [math.radians(-90 + 35 + 290 * i / 40) for i in range(41)]
            Kit.polygon(painter, place, [((r + th) * math.cos(a), (r + th) * math.sin(a)) for a in arc] + [(r * math.cos(a), r * math.sin(a)) for a in arc[::-1]], tone)
            return
        place, _k = Kit.fit([(-w, -w * 2), (L + w, w * 2)], width, height)
        if v["kind"] == SLOT:
            Kit.polygon(painter, place, Charm.points(strap(L, w * 0.62, w * 0.9)), tone)
            for i in range(int((L - w * 0.9 - 18) / 5)):
                x = w * 0.9 + 8 + 5 * i
                for s in (-1, 1):
                    Kit.polygon(painter, place, [(x, s * w * 0.28), (x + 3.4, s * w * 0.28), (x + 3.4, s * w * 0.45)], tone, None)
            Kit.polygon(painter, place, Kit.box(-v["thick"] * 0.9, -w * 0.33, v["thick"] * 0.9, w * 0.33), (255, 255, 255))
            return
        if v["kind"] == MOLD:
            Kit.polygon(painter, place, Kit.box(-w, -w, L + w, w), (205, 210, 216))
        Kit.polygon(painter, place, Charm.points(strap(L, w)), tone)
        d = min(4.6, w * 0.42)
        for i in range(v["holes"]):
            Kit.polygon(painter, place, Kit.circle(L - 4 - 7.0 * i, 0, d / 2, 20), (255, 255, 255))
        Kit.polygon(painter, place, Kit.circle(0, 0, d / 2 + 1, 24), tuple(min(255, int(c * 1.3) + 20) for c in tone))


class Tool_MakeCordBand:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "cord_band.png"), "MenuText": "シリコンコードバンド作成",
                "ToolTip": "電気のコードやケーブルを束ねる、やわらかいバンドを作ります。穴に留める帯・引いて締める帯・横からはめる C 形の3種類と、シリコンを流して作るための型です"}

    def Activated(self):
        dlg = CordBandDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("シリコンコードバンド作成", "Silicone Cord Band"), "CordBand", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeCordBand", Tool_MakeCordBand())

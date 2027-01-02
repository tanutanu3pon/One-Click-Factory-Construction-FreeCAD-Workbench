# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Goods/MakeTiePin.py
"""ネクタイピン。はさむ形（クリップ）・差し込む形（クラッチ）・すべり込ませる形（スライド）。前の面が上（+z）、長い向きが x"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

SLIDE, CLIP, TACK = range(3)
PLAIN, STONE, LINE, WAVE, NAME = range(5)
COLORS = ((0.82, 0.83, 0.86), (0.90, 0.74, 0.36), (0.90, 0.66, 0.56), (0.20, 0.20, 0.22))
GEMS = ((0.15, 0.25, 0.70), (0.80, 0.10, 0.22), (0.10, 0.60, 0.38), (0.93, 0.95, 0.98), (0.10, 0.10, 0.12))


def face(v):
    """前の飾り板。下の面が z = 0"""
    L, w, th = v["long"], v["wide"], v["thick"]
    if v["kind"] == TACK:
        r = v["head"] / 2
        return Lathe.turned([("line", (0, 0)), ("line", (r, 0)), ("line", (r, th * 0.6)), ("arc", (r * 0.72, th * 1.05), (0, th * 1.25))])
    body = Kit.slab(0, -w / 2, L, w, th, 0.9)
    return Kit.soften(body, [e for e in body.Edges if abs(e.BoundBox.ZMax - e.BoundBox.ZMin) < 1e-6 and e.BoundBox.ZMin > th - 1e-3], min(0.4, th / 3))


def build(v, step=None):
    k, L, w, th, color = v["kind"], v["long"], v["wide"], v["thick"], COLORS[v["color"]]
    body, extra = face(v), []
    cx = 0.0 if k == TACK else L * 0.5
    top = th * 1.25 if k == TACK else th
    d = v["deco"]
    if d == STONE:                                   # 宝石を1つ、くぼみに留める
        r = min(v["gem_d"] / 2, (v["head"] if k == TACK else w * 1.6) / 2 - 0.6)
        x = cx if k == TACK else L * 0.14
        cup = Part.makeCylinder(r + 0.7, 1.4, vec(x, 0, top - 0.7))
        body = Kit.carve(Kit.join(body, [cup]), [Part.makeCylinder(r + 0.05, 1.5, vec(x, 0, top - 0.3))])
        gem = Lathe.turned([("line", q) for q in ((0, 0), (r, 0), (r, 0.9), (r * 0.62, 0.9 + 0.32 * r), (0, 0.9 + 0.32 * r))]).translated(vec(x, 0, top - 0.3))
        extra.append(("Tie_Gem", t("宝石", "Gemstone"), gem, GEMS[v["gem"]]))
    elif d == LINE and k != TACK:                    # たての細いみぞ
        body = Kit.carve(body, [Part.makeBox(0.5, w + 2, 0.5, vec(L * 0.70 + 1.5 * i, -w / 2 - 1, th - 0.35)) for i in range(5)])
    elif d == WAVE and k != TACK:                    # ななめのみぞ
        cuts = []
        for i in range(int(L / 4.5) + 3):
            one = Part.makeBox(0.6, 3 * w, 0.5, vec(-0.3, -1.5 * w, th - 0.35))
            one.rotate(vec(0, 0, 0), vec(0, 0, 1), 35)
            cuts.append(one.translated(vec(-w + 4.5 * i, 0, 0)))
        body = Kit.carve(body, cuts)
    elif d == NAME and v["text"].strip():            # 名前や頭文字を彫る
        wide, high = (v["head"] * 0.66, v["head"] * 0.5) if k == TACK else (L * 0.6, w * 0.62)
        cut = Kit.text_solids(v["text"], wide, high, 3.0)
        body = Kit.carve(body, [s.translated(vec(cx, 0, top - (0.45 if k != TACK else 0.25 * th + 0.35))) for s in cut])
    rows = []
    if k == SLIDE:                                   # 1枚の板を折り返した形。ばねの力ではさむ
        gap, back = v["cloth"], 0.9
        r = gap / 2 + back
        ring = [(r * math.cos(a), -gap / 2 + r * math.sin(a)) for a in (math.radians(q) for q in range(90, 271, 15))]
        inner = [((gap / 2) * math.cos(a), -gap / 2 + (gap / 2) * math.sin(a)) for a in (math.radians(q) for q in range(270, 89, -15))]
        tail = L * 0.88
        path = [(0.6, back * 0.5)] + ring + [(tail * 0.55, -gap - back + gap * 0.42), (tail - 3, -gap - back + gap * 0.52), (tail, -gap - back + gap * 0.10), (tail, -gap + gap * 0.10 + 0.05), (tail - 3, -gap + gap * 0.52), (tail * 0.55, -gap + gap * 0.42)] + inner + [(0.6, 0.0)]
        pts = [vec(x, -w * 0.42, z) for x, z in path]
        spring = Part.Face(Part.makePolygon(pts + pts[:1])).extrude(vec(0, w * 0.84, 0))
        if spring.Volume < 0:
            spring.reverse()
        rows.append(("Tie_Pin", t("ネクタイピン", "Tie clip"), Kit.join(body, [spring]), color))
    elif k == CLIP:                                  # ワニ口: 下のあごが軸で回る。歯がネクタイをつかむ
        hinge, jaw_l, gap = L * 0.30, L * 0.80, v["cloth"] * 0.6
        ears = [Part.makeBox(5, 1.0, 5.2, vec(hinge - 2.5, s * (w / 2 - 0.5) - 0.5, -5.0)) for s in (-1, 1)]
        pin_hole = Part.makeCylinder(0.55, w + 4, vec(hinge, -w / 2 - 2, -3.2), vec(0, 1, 0))
        body = Kit.carve(Kit.join(body, ears), [pin_hole])
        jw = w - 2.4
        ring = [(2, -5.4), (hinge - 2, -4.3), (jaw_l - 4, -gap - 1.3), (jaw_l, -gap - 1.3), (jaw_l, -gap)]
        x = jaw_l
        while x > hinge + 8:                         # のこぎりの歯
            ring += [(x - 1.6, -gap - 0.7), (x - 1.6, -gap)]
            x -= 1.6
        ring += [(hinge + 4, -2.1), (hinge - 2, -2.1), (2, -4.2)]
        pts = [vec(a, -jw / 2, b) for a, b in ring]
        jaw = Part.Face(Part.makePolygon(pts + pts[:1])).extrude(vec(0, jw, 0))
        if jaw.Volume < 0:
            jaw.reverse()
        rows += [("Tie_Pin", t("前の板", "Front plate"), body, color), ("Tie_Jaw", t("はさむあご", "Clip jaw"), Kit.carve(jaw, [pin_hole]), color), ("Tie_Axle", t("軸（直径 1 mm の針金）", "Axle (1 mm wire)"), Part.makeCylinder(0.5, w, vec(hinge, -w / 2, -3.2), vec(0, 1, 0)), (0.6, 0.61, 0.64))]
    else:                                            # 針と、裏の受け
        needle = Lathe.turned([("line", q) for q in ((0, 0.3), (0.55, 0.3), (0.55, -6.0), (0.42, -6.4), (0.42, -6.9), (0.55, -7.3), (0.55, -8.2), (0.05, -10.0), (0, -10.0))])
        rows.append(("Tie_Pin", t("ネクタイピン", "Tie tack"), Kit.join(body, [needle]), color))
        cap = Lathe.turned([("line", q) for q in ((0.62, 0), (4.5, 0), (4.5, 1.0), (2.4, 2.0), (2.4, 4.5), (0.62, 4.5))])
        rows.append(("Tie_Cap", t("裏の留め具", "Back clutch"), cap.translated(vec(v["head"] + 8, 0, -8)), color))
    return rows + extra


class TiePinDialog(Kit.KitDialog):
    PICTURE = (420, 260)

    def __init__(self, parent=None):
        super(TiePinDialog, self).__init__(t("ネクタイピン作成", "Tie Pin"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("すべり込ませる形（スライド）", "Slide"), t("はさむ形（ワニ口クリップ）", "Alligator clip"), t("差し込む形（針と留め具）", "Tack (pin and clutch)")])
        self.spin_long = self.spin(t("長さ:", "Length:"), 52, 25, 80, 1)
        self.spin_wide = self.spin(t("幅:", "Width:"), 6, 3.5, 15, 0.5)
        self.spin_thick = self.spin(t("板の厚さ:", "Plate thickness:"), 1.4, 1, 4, 0.1)
        self.spin_head = self.spin(t("頭の直径（差し込む形）:", "Head diameter (tack):"), 11, 6, 25, 0.5)
        self.spin_cloth = self.spin(t("はさむ布の厚さ:", "Cloth thickness:"), 2.4, 1, 6, 0.2)
        self.combo_deco = self.combo(t("飾り:", "Decoration:"), [t("なし", "None"), t("宝石", "Gemstone"), t("たてのみぞ", "Fine lines"), t("ななめのみぞ", "Diagonal grooves"), t("名前や頭文字を彫る", "Engrave a name or initials")], STONE)
        self.combo_gem = self.combo(t("宝石の色:", "Gem color:"), [t("青", "Blue"), t("赤", "Red"), t("緑", "Green"), t("透明", "Clear"), t("黒", "Black")])
        self.spin_gem = self.spin(t("宝石の直径:", "Gem diameter:"), 3, 1.5, 12, 0.5)
        self.line_text = self.line(t("彫る文字:", "Engraved text:"), t("例: K.H", "e.g. K.H"), "", 16)
        self.combo_color = self.combo(t("色:", "Color:"), [t("銀色", "Silver"), t("金色", "Gold"), t("ピンクゴールド", "Rose gold"), t("黒", "Black")])
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "long": self.spin_long.value(), "wide": self.spin_wide.value(), "thick": self.spin_thick.value(), "head": self.spin_head.value(), "cloth": self.spin_cloth.value(), "deco": self.combo_deco.currentIndex(), "gem": self.combo_gem.currentIndex(), "gem_d": self.spin_gem.value(), "text": self.line_text.text(), "color": self.combo_color.currentIndex()}

    def status(self):
        v = self.values()
        tack = v["kind"] == TACK
        for box in (self.spin_long, self.spin_wide):
            box.setEnabled(not tack)
        self.spin_cloth.setEnabled(not tack)
        self.spin_head.setEnabled(tack)
        for box in (self.combo_gem, self.spin_gem):
            box.setEnabled(v["deco"] == STONE)
        self.line_text.setEnabled(v["deco"] == NAME)
        if v["kind"] == CLIP and v["wide"] < 5:
            return [], [t("ワニ口クリップは、幅を 5 mm 以上にしてください。", "Use a width of 5 mm or more for the alligator clip.")], False
        lines = [{SLIDE: t("ネクタイとシャツに、横からすべり込ませます。", "Slide it on from the side over the tie and shirt."), CLIP: t("後ろを押すと口が開きます。ばねは、軸に巻く線ばねか、小さな板ばねを入れてください。", "Press the back to open. Add a small torsion or leaf spring at the axle."), TACK: t("ネクタイに針を刺し、裏から留め具をはめます。", "Push the pin through the tie and fit the clutch behind.")}[v["kind"]]]
        notes = [t("長さは、ネクタイの幅の 3分の2 くらいがきれいに見えます。", "About two thirds of the tie width looks best.")] if not tack else [t("針で指やネクタイを傷つけないように気をつけてください。", "Mind the sharp pin, for your fingers and the tie.")]
        notes.append(t("ばねとして使えるのは金属です。樹脂で作るときは、飾りの見本と考えてください。", "Only metal works as a spring. Treat plastic prints as samples."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        tone = tuple(int(255 * c) for c in COLORS[v["color"]])
        L, w = v["long"], v["wide"]
        if v["kind"] == TACK:
            r = v["head"] / 2
            place, _k = Kit.fit([(-r - 2, -r - 16), (r + 2, r + 2)], width, height)
            Kit.polygon(painter, place, Kit.circle(0, 0, r, 60), tone)
            y = -r - 3
            Kit.polygon(painter, place, [(-r, y - v["thick"]), (r, y - v["thick"]), (r * 0.72, y), (-r * 0.72, y)], tone)
            Kit.polygon(painter, place, [(-0.55, y - v["thick"]), (0.55, y - v["thick"]), (0.55, y - 9), (0, y - 11), (-0.55, y - 9)], tone)
            cx, gr = 0, min(v["gem_d"] / 2, r - 0.6)
        else:
            place, _k = Kit.fit([(-4, -w / 2 - 14), (L + 2, w / 2 + 2)], width, height)
            Kit.polygon(painter, place, Kit.box(0, -w / 2, L, w / 2), tone)
            z = -w / 2 - 4                           # 横から見た図
            Kit.polygon(painter, place, Kit.box(0, z - v["thick"], L, z), tone)
            g = v["cloth"]
            if v["kind"] == SLIDE:
                b = z - v["thick"]
                Kit.polyline(painter, place, [(0, b)] + [(-(g / 2 + 0.5) * math.sin(a), b - g / 2 - (g / 2 + 0.5) * -math.cos(a)) for a in (math.pi * i / 8 for i in range(9))] + [(L * 0.48, b - g * 0.6), (L * 0.84, b - g * 0.48), (L * 0.88, b - g * 0.9)], tone, 4)
            else:
                b, q = z - v["thick"], g * 0.6
                Kit.polygon(painter, place, [(2, b - 5.4), (L * 0.3, b - 4.3), (L * 0.8, b - q - 1.3), (L * 0.8, b - q), (L * 0.35, b - q), (L * 0.3, b - 2), (2, b - 4.2)], tuple(int(c * 0.82) for c in tone))
                Kit.polygon(painter, place, Kit.circle(L * 0.3, b - 3.2, 0.7, 16), (90, 95, 102))
            cx, gr = L * 0.14, min(v["gem_d"] / 2, w * 0.8 - 0.6)
        if v["deco"] == STONE:
            Kit.polygon(painter, place, Kit.circle(cx, 0, gr + 0.7, 36), tuple(int(c * 0.9) for c in tone))
            Kit.polygon(painter, place, Kit.circle(cx, 0, gr, 36), tuple(int(255 * c) for c in GEMS[v["gem"]]))
        elif v["deco"] == LINE and v["kind"] != TACK:
            for i in range(5):
                Kit.polyline(painter, place, [(L * 0.7 + 1.5 * i, -w / 2), (L * 0.7 + 1.5 * i, w / 2)], (110, 112, 120), 1)
        elif v["deco"] == WAVE and v["kind"] != TACK:
            for i in range(int(L / 4.5)):
                Kit.polyline(painter, place, [(4.5 * i + 2 + w * 0.35, -w / 2), (4.5 * i + 2 - w * 0.0, w / 2)], (110, 112, 120), 1)
        elif v["deco"] == NAME:
            Kit.words(painter, place, _k, 0 if v["kind"] == TACK else L / 2, 0, (v["head"] if v["kind"] == TACK else L) * 0.6, w * 0.62 if v["kind"] != TACK else v["head"] * 0.4, v["text"].strip(), (60, 62, 70))


class Tool_MakeTiePin:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "tie_pin.png"), "MenuText": "ネクタイピン作成",
                "ToolTip": "ネクタイピンを作ります。すべり込ませる形・ワニ口クリップ・針で差し込む形の3種類に、宝石・みぞ・名前の彫り込みの飾りを付けられます"}

    def Activated(self):
        dlg = TiePinDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("ネクタイピン作成", "Tie Pin"), "TiePin", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeTiePin", Tool_MakeTiePin())

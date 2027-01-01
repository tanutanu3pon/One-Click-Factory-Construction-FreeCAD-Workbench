# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Aquarium/MakeBubbleWheel.py
"""エアーポンプの泡で回る、水中の水車を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.96, 0.50, 0.36), (0.98, 0.82, 0.40), (0.52, 0.60, 0.66))
DISC = 1.8                                           # 横の板の厚さ
AXLE = 2.5                                           # 軸の半径


def plan(v):
    p = dict(v)
    p["r"] = v["size"] / 2
    p["drum"] = p["r"] * 0.52                        # 羽根の付け根の、内側の筒の半径
    p["wide"] = v["wide"]
    p["full"] = v["wide"] + 2 * DISC
    p["axis"] = p["r"] + 12.0                        # 軸の高さ
    p["air"] = p["r"] * 0.78                         # 泡の出る所（軸からの横の長さ）
    return p


def cups(p):
    """羽根の中心の線。右側（+x）で下を向いた器になり、泡をためて上へ回る（左回り）"""
    r, n, out = p["r"] - 1.0, p["cups"], []
    line = [(p["drum"] - 0.5, 0.0), (r * 0.86, 0.0), (r * 0.97, -r * 0.07), (r * 0.985, -r * 0.20)]
    for i in range(n):
        a = 2 * math.pi * i / n
        out.append([(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)) for x, y in line])
    return out


def windows(p):
    """横の板をくり抜いて、軽くする穴"""
    r0, r1 = AXLE + 5.5, p["drum"] - 3.0
    if r1 - r0 < 5:
        return []
    c, q = (r0 + r1) / 2, (r1 - r0) / 2
    n = max(3, int(2 * math.pi * c / (2 * q + 3)))
    return [(c * math.cos(2 * math.pi * i / n), c * math.sin(2 * math.pi * i / n), q) for i in range(n)]


def wheel(p):
    """羽根と、片側の板。反対側の板は別に作って接着する"""
    w = p["wide"]
    drum = Part.makeCylinder(p["drum"], w, vec(0, 0, DISC - 0.01)).cut(Part.makeCylinder(p["drum"] - 1.8, w + 2, vec(0, 0, DISC - 1)))
    body = Kit.join(Part.makeCylinder(p["r"], DISC), [drum, Part.makeCylinder(AXLE + 4.0, p["full"])] + [Kit.plate(Kit.ribbon(line, 1.8), w, DISC - 0.01) for line in cups(p)])
    return Kit.carve(body, [Part.makeCylinder(AXLE + 0.4, p["full"] + 2, vec(0, 0, -1))] + [Part.makeCylinder(q, DISC + 2, vec(x, y, -1)) for x, y, q in windows(p)])


def side(p):
    return Kit.carve(Part.makeCylinder(p["r"], DISC), [Part.makeCylinder(AXLE + 4.2, DISC + 2, vec(0, 0, -1))] + [Part.makeCylinder(q, DISC + 2, vec(x, y, -1)) for x, y, q in windows(p)])


def stand(p):
    """台と2本の柱。車の軸は y の向き。+x の側に、エアーチューブの口"""
    r, full, axis = p["r"], p["full"], p["axis"]
    w, d = 2 * r * 0.95 + 20, full + 34.0
    body = Kit.slab(-w / 2, -d / 2, w, d, 10, 8)
    parts = []
    for s in (-1, 1):
        y = s * (full / 2 + 1.5) - (6 if s < 0 else 0)
        ring = [vec(-14, y, 8), vec(14, y, 8), vec(7, y, axis + 7), vec(-7, y, axis + 7)]
        parts.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, 6, 0)))
    at, tube = p["air"], p["tube"] / 2 + 0.15
    parts.append(Part.makeCylinder(tube + 3.0, 12, vec(at, 0, 0)))
    body = Kit.join(body, parts)
    slot = AXLE + 0.35
    tools = [Part.makeCylinder(slot, d, vec(0, -d / 2, axis), vec(0, 1, 0)), Part.makeBox(2 * slot, d, 12, vec(-slot, -d / 2, axis))]                      # 上から軸を落とし込むみぞ
    tools += [Part.makeCylinder(tube, 10, vec(at, 0, 5.0)), Part.makeCylinder(tube, w, vec(at, 0, 5.0), vec(1, 0, 0))]
    for s in (-1, 1):                                # 石を入れて重しにする、くぼみ
        y0 = s * (full / 2 + 9.5)
        y1 = s * (d / 2 - 2.5)
        if abs(y1 - y0) > 4:
            tools.append(Part.makeBox(w - 34, abs(y1 - y0), 10, vec(-(w - 34) / 2 - 4, min(y0, y1), 2.4)))
    return Kit.carve(body, tools)


def build(p, step=None):
    one, two, three = stand(p), wheel(p), side(p)
    long = p["full"] + 3 + 12 + 4
    four = Kit.join(Part.makeCylinder(AXLE, long), [Part.makeCylinder(AXLE + 2, 2.0)])
    if p["set"]:
        for q in (two, three):
            q.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
        two.translate(vec(0, p["full"] / 2, p["axis"]))
        three.translate(vec(0, -p["full"] / 2 + DISC, p["axis"]))
        four.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
        four.translate(vec(0, long / 2, p["axis"]))
    else:
        gap = 2 * p["r"] + 12
        two.translate(vec(gap + 6, 0, 0))
        three.translate(vec(2 * gap + 6, 0, 0))
        four.translate(vec(0, gap, 0))
    return [("BubbleWheel_Stand", t("台", "Base"), one, COLORS[2]), ("BubbleWheel_Wheel", t("水車", "Wheel"), two, COLORS[0]), ("BubbleWheel_Side", t("横の板（接着する）", "Side plate (glue on)"), three, COLORS[1]), ("BubbleWheel_Axle", t("軸", "Axle"), four, COLORS[1])]


class BubbleWheelDialog(Kit.KitDialog):
    PICTURE = (360, 340)

    def __init__(self, parent=None):
        super(BubbleWheelDialog, self).__init__(t("泡で回る水車作成", "Bubble Wheel"), parent)
        self.spin_size = self.spin(t("水車の大きさ:", "Wheel diameter:"), 90, 50, 180, 5)
        self.spin_wide = self.spin(t("羽根の幅:", "Bucket width:"), 18, 8, 50, 1)
        self.spin_cups = self.whole(t("羽根の数:", "Number of buckets:"), 8, 5, 16)
        self.spin_tube = self.spin(t("エアーチューブの外の太さ:", "Air tube outer diameter:"), 6, 4, 10, 0.5)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"size": self.spin_size.value(), "wide": self.spin_wide.value(), "cups": self.spin_cups.value(), "tube": self.spin_tube.value(), "set": self.chk_set.isChecked()}

    def status(self):
        p = plan(self.values())
        tall = p["axis"] + p["r"]
        lines = ["<b>" + t(f"高さ {tall:.0f} mm・水の深さ {tall + 15:.0f} mm 以上", f"{tall:.0f} mm high, needs at least {tall + 15:.0f} mm of water") + "</b>", t("台の横の穴にエアーチューブを差します。泡が羽根にたまって、水車が回ります。", "Push the air tube into the hole in the base. Bubbles collect in the buckets and turn the wheel."),
                 t("動画のこつ: 空気の量を変えると、速さが変わります。うしろから光を当てると、泡がきらきら光ってきれいです。", "Video idea: the speed follows the air flow. Light it from behind to make the bubbles sparkle.")]
        notes = [t("くぼみに小石を入れて、重しにしてください。接着には、アクアリウム用のシリコーンを使い、よく乾かします。", "Put pebbles in the recesses as ballast. Use aquarium silicone for gluing and let it cure fully."),
                 t("小さな魚やエビが羽根にはさまらないか、初めのうちは見ていてください。停電のときに水が逆流しないように、逆止弁を付けてください。", "Watch at first that small fish and shrimp do not get caught. Fit a check valve so that water cannot flow back in a power cut.")]
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        r, axis = p["r"], p["axis"]
        w = r * 0.95 + 10
        place, _k = Kit.fit([(-w, 0), (w, axis + r)], width, height)
        grey = (170, 184, 194)
        Kit.polygon(painter, place, Kit.box(-w, 0, w, 10), grey)
        Kit.polygon(painter, place, [(x, y + axis) for x, y in Kit.circle(0, 0, r, 72)], (252, 222, 210))
        for line in cups(p):
            Kit.polygon(painter, place, [(x, y + axis) for x, y in Kit.ribbon(line, 1.8)], (232, 110, 84))
        Kit.polygon(painter, place, [(x, y + axis) for x, y in Kit.circle(0, 0, p["drum"], 48)], (246, 170, 148))
        Kit.polygon(painter, place, [(-14, 10), (14, 10), (7, axis + 7), (-7, axis + 7)], grey)
        Kit.polygon(painter, place, Kit.circle(0, axis, AXLE), (250, 210, 110))
        for i in range(9):
            Kit.polygon(painter, place, Kit.circle(p["air"] + (i * 29 % 11 - 5), 14 + i * axis * 0.13, 1.6 + i % 3 * 0.6, 14), (206, 232, 246))


class Tool_MakeBubbleWheel:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "bubble_wheel.png"), "MenuText": "泡で回る水車作成",
                "ToolTip": "エアーポンプの泡で回る、水中の水車を作ります。羽根に泡がたまって、ゆっくり回ります"}

    def Activated(self):
        dlg = BubbleWheelDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("泡で回る水車作成", "Bubble Wheel"), "BubbleWheel", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeBubbleWheel", Tool_MakeBubbleWheel())

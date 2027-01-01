# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakeBathBombMold.py
"""バスボム（固形の入浴剤）を固める型を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.60, 0.80, 0.94), (0.96, 0.72, 0.80))
BALL, HEART, STAR, ROUND = range(4)


def shape(kind, size, n=72):
    """型で作る形の輪郭。size は横幅"""
    if kind == ROUND:
        return Kit.circle(0, 0, size / 2, n)
    if kind == HEART:
        ring = [(16 * math.sin(a) ** 3, 13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)) for a in [-2 * math.pi * (i + 0.5) / n for i in range(n)]]
        return [(x * size / 32, (y + 2.5) * size / 32) for x, y in ring]
    ring = []
    for i in range(n):                               # 角の丸い星
        a = 2 * math.pi * i / n
        r = size / 2 * (0.79 + 0.21 * math.cos(5 * a) + 0.03 * math.cos(10 * a)) / 1.03
        ring.append((r * math.cos(a + math.pi / 2), r * math.sin(a + math.pi / 2)))
    return ring


def grow(ring, far):
    """輪郭を far だけ外（マイナスなら内）へずらす。左回りの並びで使う"""
    out, n = [], len(ring)
    for i, (x, y) in enumerate(ring):
        (ax, ay), (bx, by) = ring[i - 1], ring[(i + 1) % n]
        size = math.hypot(bx - ax, by - ay)
        out.append((x + (by - ay) / size * far, y - (bx - ax) / size * far))
    return out


def plan(v):
    p = dict(v)
    p["r"] = v["size"] / 2
    return p


def half(p, pins):
    """玉の型の片側。平らな面を上にした、お椀の形"""
    r, w = p["r"], 2.6
    body = Part.makeSphere(r + w, vec(0, 0, r + w)).common(Part.makeBox(2 * (r + w) + 2, 2 * (r + w) + 2, r + w, vec(-r - w - 1, -r - w - 1, 0)))
    flange = Part.makeCylinder(r + 12, 3.0, vec(0, 0, r + w - 3.0))
    foot = Part.makeCylinder(r * 0.62, r * 0.35)     # 置いたときに、ころがらない台
    body = Kit.carve(Kit.join(body, [flange, foot]), [Part.makeSphere(r, vec(0, 0, r + w))])
    spots = [((r + 7.5) * math.cos(math.radians(120 * i + 30)), (r + 7.5) * math.sin(math.radians(120 * i + 30))) for i in range(3)]
    if pins:
        return Kit.join(body, [Part.makeCylinder(2.0, 4.5, vec(x, y, r + w - 1.0)) for x, y in spots])
    return Kit.carve(body, [Part.makeCylinder(2.3, 5, vec(x, -y, r + w - 4)) for x, y in spots])                       # 裏返して重ねるので、前後を逆にする


def build(p, step=None):
    if p["kind"] == BALL:
        one, two = half(p, True), half(p, False)
        two.translate(vec(2 * p["r"] + 30, 0, 0))
        return [("BathBomb_Mold_A", t("型（ピン側）", "Mold half (pins)"), one, COLORS[0]), ("BathBomb_Mold_B", t("型（穴側）", "Mold half (holes)"), two, COLORS[1])]
    ring, high = shape(p["kind"], p["size"]), p["high"]
    wide = p["size"] + 20
    ys = [y for _x, y in ring]
    tall = high + 12.0                               # 材料を詰めて、ふたで押すための余裕
    frame = Kit.carve(Kit.plate(grow(ring, 3.0), tall), [Kit.plate(ring, tall + 2, -1)])
    play = p["play"]
    press = Kit.join(Kit.plate(grow(ring, -play), 6.0), [Part.makeCylinder(min(14.0, p["size"] * 0.2), 22, vec(0, (max(ys) + min(ys)) / 2, 5.0))])
    other = press.copy()
    press.translate(vec(wide, 0, 0))
    other.translate(vec(2 * wide, 0, 0))
    return [("BathBomb_Frame", t("枠", "Frame"), frame, COLORS[0]), ("BathBomb_Press", t("押しぶた（上）", "Press (top)"), press, COLORS[1]), ("BathBomb_Bottom", t("押しぶた（下）", "Press (bottom)"), other, COLORS[1])]


class BathBombMoldDialog(Kit.KitDialog):
    PICTURE = (380, 260)

    def __init__(self, parent=None):
        super(BathBombMoldDialog, self).__init__(t("バスボムの型作成", "Bath Bomb Mold"), parent)
        self.combo_kind = self.combo(t("形:", "Shape:"), [t("玉（2つ割りの型）", "Ball (two halves)"), t("ハート", "Heart"), t("星", "Star"), t("円柱", "Disc")])
        self.spin_size = self.spin(t("大きさ（横幅）:", "Size (width):"), 55, 25, 110, 1)
        self.spin_high = self.spin(t("厚さ（玉のほかの形）:", "Thickness (not for the ball):"), 28, 10, 70, 1)
        self.spin_play = self.spin(t("押しぶたのすき間:", "Press clearance:"), 0.35, 0.15, 1, 0.05, decimals=2)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "size": self.spin_size.value(), "high": self.spin_high.value(), "play": self.spin_play.value()}

    def status(self):
        v = self.values()
        ball = v["kind"] == BALL
        for box in (self.spin_high, self.spin_play):
            box.setEnabled(not ball)
        if ball:
            size = math.pi * v["size"] ** 3 / 6000
            how = t("両方の型に少し山盛りに詰め、ピンを合わせて強く押します。", "Overfill both halves slightly, line up the pins and press hard.")
        else:
            ring = shape(v["kind"], v["size"])
            size = abs(sum(a * d - b * c for (a, b), (c, d) in zip(ring, ring[1:] + ring[:1]))) / 2 * v["high"] / 1000
            how = t("下の押しぶたの上に枠を置いて材料を詰め、上の押しぶたで押し固めてから、枠を抜きます。", "Set the frame on the bottom press, fill it, press from the top, then lift off the frame.")
        lines = ["<b>" + t(f"できあがり 約 {size:.0f} mL", f"Makes about {size:.0f} mL") + "</b>", how]
        notes = [t("固まるまで、ガスが出ます。密閉した入れ物の中で乾かさないでください。", "Gas is released while it sets. Do not let it dry in a sealed container."), t("食べ物の型には使わないでください。", "Do not use it as a food mold.")]
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        blue, pink = (153, 204, 240), (245, 184, 204)
        if p["kind"] == BALL:                        # 2つ割りの断面
            r = p["r"]
            place, _k = Kit.fit([(-r - 12, -r - 8), (r + 12, r + 8)], width, height)
            for s, c in ((1, pink), (-1, blue)):
                Kit.polygon(painter, place, Kit.box(-r - 12, 2 if s > 0 else -5, r + 12, 5 if s > 0 else -2), c)
                Kit.polygon(painter, place, [((r + 2.6) * math.cos(math.radians(a)), s * (2 + (r + 2.6) * math.sin(math.radians(a)))) for a in range(0, 181, 6)], c)
                Kit.polygon(painter, place, [(r * math.cos(math.radians(a)), s * (2 + r * math.sin(math.radians(a)))) for a in range(0, 181, 6)], (255, 250, 236))
            return
        ring = shape(p["kind"], p["size"])
        out = grow(ring, 3.0)
        place, _k = Kit.fit(out, width, height)
        Kit.polygon(painter, place, out, blue)
        Kit.polygon(painter, place, ring, (255, 250, 236))


class Tool_MakeBathBombMold:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "bath_bomb_mold.png"), "MenuText": "バスボムの型作成",
                "ToolTip": "バスボム（固形の入浴剤）を固める型を作ります。玉・ハート・星・円柱があり、できあがりの量も出ます"}

    def Activated(self):
        dlg = BathBombMoldDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("バスボムの型作成", "Bath Bomb Mold"), "BathBombMold", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeBathBombMold", Tool_MakeBathBombMold())

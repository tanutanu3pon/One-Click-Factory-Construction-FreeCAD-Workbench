# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakePonyCuff.py
"""結んだ髪にかぶせる、飾りの輪（ヘアカフス）を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.86, 0.70, 0.36)
PLAIN, GROOVE, DOTS, WAVE = range(4)


def plan(v):
    p = dict(v)
    p["a"], p["b"] = v["wide"] / 2, v["wide"] / 2 * v["flat"] / 100                       # 中の半径（横と奥行き）
    p["dot"] = min(0.36 * math.hypot(p["b"] * math.radians(14), v["high"] * 0.125), v["high"] * 0.1)                       # 水玉の半径。内側でも、となりの穴とつながらない大きさ
    return p


def curve(p, n=72):
    """帯の中心の線。口は +y（髪の裏側）を向く"""
    half, w = p["open"] / 2, p["wall"]
    return [((p["a"] + w / 2) * math.cos(math.radians(a)), (p["b"] + w / 2) * math.sin(math.radians(a))) for a in [90 + half + (360 - 2 * half) * i / n for i in range(n + 1)]]


def spot(p, a, far):
    return (p["a"] + far) * math.cos(math.radians(a)), (p["b"] + far) * math.sin(math.radians(a))


def build(p, step=None):
    high, w, line = p["high"], p["wall"], curve(p)
    body = Kit.join(Kit.plate(Kit.ribbon(line, w), high), [Part.makeCylinder(w * 0.8, high, vec(x, y, 0)) for x, y in (line[0], line[-1])])
    tools = []
    angles = [270 + 14 * k for k in range(-6, 7) if abs(14 * k) < 180 - p["open"] / 2 - 36]                                # 口と、ヘアゴムの穴の近くは避ける
    for i, a in enumerate(angles):
        x, y = spot(p, a, w)
        if p["style"] == GROOVE:
            tools.append(Part.makeCylinder(min(w * 0.45, 1.4), high + 2, vec(x, y, -1)))
        elif p["style"] == DOTS:
            r = p["dot"]
            d = vec(math.cos(math.radians(a)), math.sin(math.radians(a)), 0)
            for z in ((0.25, 0.5, 0.75) if i % 2 == 0 else (0.375, 0.625)):
                tools.append(Part.makeCylinder(r, 2.4 * w, vec(x - d.x * 1.7 * w, y - d.y * 1.7 * w, high * z), d))
    if p["style"] == WAVE:                           # 上のふちを、なみなみに切る
        far, deep = p["a"] + w + 2, p["b"] + w + 2
        ring = [vec(-far, -deep, high + 1)] + [vec(-far + 2 * far * i / 60, -deep, high * 0.86 + high * 0.12 * math.cos(2 * math.pi * 5 * i / 60)) for i in range(61)] + [vec(far, -deep, high + 1)]
        tools.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, 2 * deep, 0)))
    if p["tie"]:                                     # ヘアゴムを通す穴（口の両わき）
        for s in (-1, 1):
            a = 90 + s * (p["open"] / 2 + 20)
            x, y = spot(p, a, w / 2)
            d = vec(math.cos(math.radians(a)), math.sin(math.radians(a)), 0)
            tools.append(Part.makeCylinder(1.8, 2.6 * w, vec(x - d.x * 1.3 * w, y - d.y * 1.3 * w, high / 2), d))
    return [("PonyCuff", t("ヘアカフス", "Ponytail cuff"), Kit.carve(body, tools), COLOR)]


class PonyCuffDialog(Kit.KitDialog):
    PICTURE = (380, 280)

    def __init__(self, parent=None):
        super(PonyCuffDialog, self).__init__(t("ヘアカフス作成", "Ponytail Cuff"), parent)
        self.combo_style = self.combo(t("飾り:", "Style:"), [t("なし", "None"), t("たてみぞ", "Vertical grooves"), t("水玉の穴", "Polka-dot holes"), t("なみなみのふち", "Wavy edge")], 2)
        self.spin_wide = self.spin(t("中の幅（結んだ髪の太さ）:", "Inside width (ponytail size):"), 28, 14, 60, 1)
        self.spin_flat = self.spin(t("奥行きの割合:", "Depth ratio:"), 80, 50, 100, 5, " %", 0)
        self.spin_high = self.spin(t("高さ:", "Height:"), 28, 10, 80, 1)
        self.spin_wall = self.spin(t("厚さ:", "Thickness:"), 2.2, 1.4, 5, 0.2)
        self.spin_open = self.spin(t("うしろの口の開き:", "Back opening:"), 70, 30, 150, 5, "°", 0)
        self.chk_tie = self.check(t("ヘアゴムを通す穴をあける", "Add holes for a hair tie"), True)
        self.start()

    def values(self):
        return {"style": self.combo_style.currentIndex(), "wide": self.spin_wide.value(), "flat": self.spin_flat.value(), "high": self.spin_high.value(), "wall": self.spin_wall.value(), "open": self.spin_open.value(), "tie": self.chk_tie.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"外の大きさ {v['wide'] + 2 * v['wall']:.0f} × {2 * (p['b'] + v['wall']):.0f} × {v['high']:.0f} mm", f"Outside {v['wide'] + 2 * v['wall']:.0f} x {2 * (p['b'] + v['wall']):.0f} x {v['high']:.0f} mm") + "</b>",
                 t("ゴムで結んだ髪の、結び目の上から、うしろの口を広げてかぶせます。", "Tie your hair with an elastic first, then open the back and slip the cuff over it.")]
        if v["style"] == DOTS and p["dot"] < 0.9:
            lines.append(t("小さいので、水玉の穴は印刷でふさがることがあります。", "At this size the polka dots may close up when printed."))
        if v["tie"]:
            lines.append(t("穴に細いヘアゴムを通すと、外れにくくなります。", "Thread a thin hair tie through the holes to keep it from slipping."))
        return lines, [t("PLA は、広げすぎると割れます。PETG が向いています。", "PLA can snap when opened too far. PETG is better."), Kit.skin_note()], True

    def paint(self, painter, width, height):
        """左が上から、右が正面"""
        p = plan(self.values())
        a, h, w = p["a"] + p["wall"], p["high"], p["wall"]
        place, _k = Kit.fit([(-a, -max(a, h / 2)), (3 * a + 12, max(a, h / 2))], width, height)
        gold = (224, 186, 108)
        Kit.polygon(painter, place, Kit.ribbon(curve(p), w), gold)
        x0 = 2 * a + 12
        top = [(x0 - a + 2 * a * i / 60, h / 2 - (h * 0.14 - h * 0.12 * math.cos(2 * math.pi * 5 * i / 60) if p["style"] == WAVE else 0)) for i in range(61)]
        Kit.polygon(painter, place, [(x0 + a, -h / 2), (x0 - a, -h / 2)] + top, gold)
        for i, q in enumerate(range(-6, 7)):
            x = x0 + a * math.sin(math.radians(14 * q))
            if p["style"] == GROOVE:
                Kit.polygon(painter, place, Kit.box(x - 0.5, -h / 2, x + 0.5, h / 2), (180, 144, 74))
            elif p["style"] == DOTS:
                r = p["dot"]
                for z in ((0.25, 0.5, 0.75) if i % 2 == 0 else (0.375, 0.625)):
                    Kit.polygon(painter, place, [(x + u * math.cos(math.radians(14 * q)), y) for u, y in Kit.circle(0, h * (z - 0.5), r, 20)], (255, 255, 255))


class Tool_MakePonyCuff:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pony_cuff.png"), "MenuText": "ヘアカフス作成",
                "ToolTip": "結んだ髪にかぶせる飾りの輪を作ります。たてみぞ・水玉・なみなみの飾りから選べ、ヘアゴムを通す穴も付きます"}

    def Activated(self):
        dlg = PonyCuffDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ヘアカフス作成", "Ponytail Cuff"), "PonyCuff", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePonyCuff", Tool_MakePonyCuff())

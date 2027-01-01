# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakeButtonAid.py
"""片手でもボタンをかけられる、ボタンかけの補助具を作る

柄を印刷し、先に針金の輪を差し込んで接着する。針金を曲げるための型も一緒に作る。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.86, 0.50, 0.62), (0.80, 0.84, 0.88))
LEG = 22.0                                           # 針金を柄へ差し込む長さ
FOOT = 8.0                                           # 2本の針金の間（柄の所）


def plan(v):
    p = dict(v)
    p["loop"] = v["button"] * 2.4 + 18               # 輪の長さ
    p["wide"] = v["button"] + 6.0                    # 輪のいちばん広い所（針金の中心）
    p["tip"] = 2.4 + v["wire"] / 2                   # 先の丸みの半径（針金の中心）
    return p


def wire_line(p, shrink=0.0, n=14):
    """針金の中心の線。x = 0 が柄の先。shrink だけ内側へ寄せる"""
    long, top, tip, foot = p["loop"] - p["tip"], p["wide"] / 2, p["tip"], FOOT / 2

    def _half(f):
        if f < 0.45:
            return foot + (top - foot) * (0.5 - 0.5 * math.cos(math.pi * f / 0.45))
        return tip + (top - tip) * (0.5 + 0.5 * math.cos(math.pi * (f - 0.45) / 0.55))
    up = [(long * i / n, _half(i / n) - shrink) for i in range(n + 1)]
    nose = [(long + (tip - shrink) * math.sin(math.radians(a)), (tip - shrink) * math.cos(math.radians(a))) for a in range(30, 151, 30)]
    return up + nose + [(x, -y) for x, y in up[::-1]]


def handle(p):
    long, wide, thick = p["long"], p["fat"], p["fat"] * 0.72
    body = Kit.slab(-long, -wide / 2, long, wide, thick, wide * 0.42)
    body = Kit.soften(body, [e for e in body.Edges if e.BoundBox.ZLength < 0.01], min(4.0, thick * 0.25))
    return Kit.carve(body, [Part.makeCylinder(p["wire"] / 2 + 0.15, LEG + 1, vec(-LEG, s * FOOT / 2, thick / 2), vec(1, 0, 0)) for s in (-1, 1)])


def jig(p):
    """針金を、山のまわりに沿わせて曲げる型"""
    core = wire_line(p, p["wire"] / 2)
    first = [(-LEG, core[0][1]), (-LEG, -core[0][1])]
    base = Kit.slab(-LEG - 4, -p["wide"] / 2 - 8, p["loop"] + LEG + 12, p["wide"] + 16, 2.4, 4)
    return Kit.join(base, [Kit.plate(first[:1] + core + first[1:], 5.0, 1.4)])


def build(p, step=None):
    out = [("ButtonAid_Handle", t("柄", "Handle"), handle(p), COLORS[0])]
    if p["jig"]:
        shape = jig(p)
        shape.translate(vec(LEG + 14, 0, 0))
        out.append(("ButtonAid_Jig", t("針金を曲げる型", "Wire bending jig"), shape, COLORS[1]))
    return out


class ButtonAidDialog(Kit.KitDialog):
    PICTURE = (460, 180)

    def __init__(self, parent=None):
        super(ButtonAidDialog, self).__init__(t("ボタンかけの補助具作成", "Button Hook Aid"), parent)
        self.spin_button = self.spin(t("いちばん大きいボタンの直径:", "Largest button diameter:"), 13, 8, 30, 0.5)
        self.spin_wire = self.spin(t("針金の太さ:", "Wire diameter:"), 1.6, 1, 2.6, 0.1)
        self.spin_long = self.spin(t("柄の長さ:", "Handle length:"), 100, 60, 150, 5)
        self.spin_fat = self.spin(t("柄の太さ:", "Handle thickness:"), 28, 18, 45, 1)
        self.chk_jig = self.check(t("針金を曲げる型も作る", "Make a wire bending jig too"), True)
        self.start()

    def values(self):
        return {"button": self.spin_button.value(), "wire": self.spin_wire.value(), "long": self.spin_long.value(), "fat": self.spin_fat.value(), "jig": self.chk_jig.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        line = wire_line(p)
        need = sum(math.dist(a, b) for a, b in zip(line, line[1:])) + 2 * LEG
        lines = ["<b>" + t(f"針金は、太さ {v['wire']:g} mm のステンレス線を {need:.0f} mm", f"Wire: {need:.0f} mm of {v['wire']:g} mm stainless steel") + "</b>",
                 t("型に沿わせて曲げ、柄の2つの穴に差し込んで、エポキシ接着剤で留めます。", "Bend it around the jig, push both ends into the handle and fix them with epoxy."),
                 t("輪をボタン穴に通し、ボタンをくぐらせて先の細い所に掛け、引き抜きます。", "Pass the loop through the buttonhole, catch the button in the narrow tip and pull it back.")]
        notes = [t("針金の端は、必ず柄の中に収めてください。子どもに使わせるときは、そばで見ていてください。", "Keep the wire ends inside the handle. Supervise children."), Kit.not_medical()]
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        h = max(p["fat"], p["wide"] + 2) / 2
        place, _k = Kit.fit([(-p["long"], -h), (p["loop"] + 2, h)], width, height)
        Kit.polygon(painter, place, Kit.ribbon([(-LEG, FOOT / 2)] + wire_line(p) + [(-LEG, -FOOT / 2)], p["wire"]), (150, 156, 166))
        Kit.polygon(painter, place, Kit.box(-p["long"], -p["fat"] / 2, 0, p["fat"] / 2), (219, 128, 158))


class Tool_MakeButtonAid:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "button_aid.png"), "MenuText": "ボタンかけの補助具作成",
                "ToolTip": "片手でもボタンをかけられる補助具を作ります。柄に針金の輪を差し込んで使い、針金を曲げる型も一緒に作れます"}

    def Activated(self):
        dlg = ButtonAidDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ボタンかけの補助具作成", "Button Hook Aid"), "ButtonAid", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeButtonAid", Tool_MakeButtonAid())

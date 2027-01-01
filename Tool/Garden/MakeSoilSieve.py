# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakeSoilSieve.py
"""古い土の根や石を取り除く、土ふるいを作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.52, 0.56, 0.60)


def plan(v):
    p = dict(v)
    p["bar"] = max(1.6, v["hole"] * 0.28)            # 網の棒の幅
    p["pitch"] = v["hole"] + p["bar"]
    p["r"] = v["size"] / 2
    return p


def rows(p):
    """網の棒の中心"""
    n = int(p["size"] / p["pitch"]) + 1
    return [p["pitch"] * (i - (n - 1) / 2) for i in range(n)]


def body_shape(p, grow, high, z=0.0):
    r = p["r"] + grow
    return Part.makeCylinder(r, high, vec(0, 0, z)) if p["round"] else Kit.slab(-r, -r, 2 * r, 2 * r, high, 10 + grow).translated(vec(0, 0, z))


def build(p, step=None):
    r, bar, wall = p["r"], p["bar"], p["wall"]
    net = []
    for q in rows(p):                                # たてと横の棒を、上下2段に重ねる
        half = math.sqrt(max(r * r - q * q, 0.0)) if p["round"] else r
        if half > 3:
            net += [Part.makeBox(2 * half + wall, bar, 1.7, vec(-half - wall / 2, q - bar / 2, 0)), Part.makeBox(bar, 2 * half + wall, 1.7, vec(q - bar / 2, -half - wall / 2, 1.5))]
    rim = body_shape(p, wall, p["high"]).cut(body_shape(p, 0.0, p["high"] + 2, -1))
    if step:
        step(40)
    parts = [q.common(body_shape(p, wall * 0.7, 4)) if p["round"] else q for q in net]
    lip = body_shape(p, wall + 5, 3.0, p["high"] - 3.0).cut(body_shape(p, 0.0, 6.0, p["high"] - 4.0))                      # 持つときに指の掛かる、上のふち
    body = Kit.join(rim, parts + [lip])
    return [("SoilSieve", t("土ふるい", "Soil sieve"), body, COLOR)]


class SoilSieveDialog(Kit.KitDialog):
    PICTURE = (320, 320)

    def __init__(self, parent=None):
        super(SoilSieveDialog, self).__init__(t("土ふるい作成", "Soil Sieve"), parent)
        self.chk_round = self.check(t("丸い形（外すと四角）", "Round (off = square)"), True)
        self.spin_size = self.spin(t("内側の大きさ:", "Inside size:"), 160, 60, 280, 5)
        self.spin_hole = self.spin(t("網の目の大きさ:", "Mesh opening:"), 6, 3, 20, 0.5)
        self.spin_high = self.spin(t("ふちの高さ:", "Rim height:"), 45, 15, 100, 5)
        self.spin_wall = self.spin(t("ふちの厚さ:", "Rim thickness:"), 2.4, 1.6, 6, 0.2)
        self.start()

    def values(self):
        return {"round": self.chk_round.isChecked(), "size": self.spin_size.value(), "hole": self.spin_hole.value(), "high": self.spin_high.value(), "wall": self.spin_wall.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        n = len(rows(p))
        out = v["size"] + 2 * v["wall"] + 10
        lines = ["<b>" + t(f"外の大きさ {out:.0f} mm・網の棒 {2 * n} 本", f"Outside {out:.0f} mm, {2 * n} mesh bars") + "</b>", t("目安: 3～4 mm は種まき用の細かい土、5～6 mm は古い土の再利用、9～10 mm は石や根を取り除くとき。", "Guide: 3 to 4 mm for fine seed soil, 5 to 6 mm for reusing old soil, 9 to 10 mm for removing stones and roots.")]
        notes = []
        if n > 45:
            notes.append(t("網が細かいので、作るのに時間がかかります。", "The mesh is fine and takes a while to build."))
        if out > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        notes.append(t("乾いた土をふるいます。粉じんを吸わないように、マスクをしてください。", "Sieve dry soil and wear a mask so that you do not breathe the dust."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        r, w = p["r"], p["wall"] + 5
        place, _k = Kit.fit([(-r - w, -r - w), (r + w, r + w)], width, height)
        grey = (150, 158, 168)
        ring = (lambda q: Kit.circle(0, 0, q, 72)) if p["round"] else (lambda q: Kit.box(-q, -q, q, q))
        Kit.polygon(painter, place, ring(r + w), grey)
        Kit.polygon(painter, place, ring(r), (250, 250, 250))
        for q in rows(p):
            half = math.sqrt(max(r * r - q * q, 0.0)) if p["round"] else r
            if half > 1:
                Kit.polygon(painter, place, Kit.box(-half, q - p["bar"] / 2, half, q + p["bar"] / 2), grey, None)
                Kit.polygon(painter, place, Kit.box(q - p["bar"] / 2, -half, q + p["bar"] / 2, half), grey, None)


class Tool_MakeSoilSieve:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "soil_sieve.png"), "MenuText": "土ふるい作成",
                "ToolTip": "古い土の根や石を取り除く土ふるいを作ります。網の目の大きさと形を選べます"}

    def Activated(self):
        dlg = SoilSieveDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("土ふるい作成", "Soil Sieve"), "SoilSieve", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeSoilSieve", Tool_MakeSoilSieve())

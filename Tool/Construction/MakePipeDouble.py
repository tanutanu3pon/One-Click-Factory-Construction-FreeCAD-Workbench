# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakePipeDouble.py
"""ダブルフランジ管・片フランジ管。壁を貫く所の、水を止めるつばも付けられる"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PipeKit as Pipe
import Core.PipeTable as Table
from Core.MakeKit import t, vec
from Core.PipeKit import FLANGE, PLAIN


def ends(v):
    return [Pipe.End(v["kind"], v["dn"], v["od"], v["t"], f, v["name"]) for f in (FLANGE, FLANGE if v["both"] else PLAIN)]


def build(v, step=None):
    L, (one, two) = v["long"], ends(v)
    half = L / 2
    parts = Pipe.placed([one.body(half)], vec(0, 0, 0), vec(-1, 0, 0)) + Pipe.placed([two.body(half)], vec(L, 0, 0), vec(1, 0, 0))
    if v["collar"]:
        parts.append(Part.makeCylinder(v["collar_d"] / 2, v["collar_t"], vec(v["collar_x"] - v["collar_t"] / 2, 0, 0), vec(1, 0, 0)))
    tools = [Part.makeCylinder(v["od"] / 2 - v["t"], L + 20, vec(-10, 0, 0), vec(1, 0, 0))]
    tools += Pipe.placed(one.tools(), vec(0, 0, 0), vec(-1, 0, 0)) + Pipe.placed(two.tools(), vec(L, 0, 0), vec(1, 0, 0))
    name = t("ダブルフランジ管", "Double flanged pipe") if v["both"] else t("片フランジ管", "Single flanged pipe")
    return [("Pipe_Flanged", f"{name} {Pipe.unit(v['dn'], v['kind'])} {v['name']} L={L:g}", Kit.carve(Kit.join(parts[0], parts[1:]), tools), Pipe.color_of(v["kind"]))]


class DoubleDialog(Pipe.PipeDialog):
    PICTURE = (460, 280)

    def __init__(self, parent=None):
        super(DoubleDialog, self).__init__(t("ダブルフランジ管を作る", "Double Flanged Pipe"), parent)

    def fields(self):
        self.combo_form = self.combo(t("フランジ:", "Flanges:"), [t("両方の端（ダブルフランジ）", "Both ends"), t("片方の端だけ", "One end only")])
        self.spin_long = self.spin(t("長さ（面から面）:", "Length (face to face):"), 1000, 60, 12000, 50)
        self.chk_collar = self.check(t("止水つばを付ける（壁や床を貫く所）", "Add a water-stop collar (for walls and slabs)"))
        self.spin_collar_x = self.spin(t("つばの位置（左の面から）:", "Collar position (from the left face):"), 500, 10, 12000, 10)
        self.spin_collar_d = self.spin(t("つばの外径:", "Collar outer diameter:"), 250, 20, 3500, 10)
        self.spin_collar_t = self.spin(t("つばの厚さ:", "Collar thickness:"), 9, 3, 100, 1)

    def fill(self):
        self.spin_collar_d.setValue(round((self.spin_od.value() + max(100, self.dn() * 0.3)) / 10) * 10)

    def values(self):
        v = self.base()
        face = Table.flange(v["name"], v["dn"])
        least = 2 * (face[2] + 20) if face else 80
        L = max(self.spin_long.value(), least)
        v.update({"both": self.combo_form.currentIndex() == 0, "long": L, "collar": self.chk_collar.isChecked() and L > least + self.spin_collar_t.value() + 4, "collar_d": max(self.spin_collar_d.value(), v["od"] + 10), "collar_t": self.spin_collar_t.value()})
        edge = least / 2 + v["collar_t"] / 2 + 1
        v["collar_x"] = min(max(self.spin_collar_x.value(), edge), L - edge)
        return v

    def status(self):
        v = self.values()
        for box in (self.spin_collar_x, self.spin_collar_d, self.spin_collar_t):
            box.setEnabled(self.chk_collar.isChecked())
        try:
            one, two = ends(v)
        except ValueError:
            return [], [Pipe.no_flange()], False
        D, c, k, n, b, h = one.face
        volume = Pipe.ring_area(v["od"], v["t"]) * v["long"] + one.extra() + two.extra() + (math.pi / 4 * (v["collar_d"] ** 2 - v["od"] ** 2) * v["collar_t"] if v["collar"] else 0)
        self.weight = Pipe.mass(v["kind"], volume)
        lines = ["<b>" + self.heading_line(v) + f"　{v['name']}</b>",
                 t(f"長さ {v['long']:g} mm・外径 {v['od']:g}・厚さ {v['t']:g} mm", f"Length {v['long']:g} mm, outside {v['od']:g}, wall {v['t']:g} mm"),
                 t(f"フランジ 外径 {D}・厚さ {k}・穴の中心円 {c}・穴 {n}-φ{h}（M{b}）", f"Flange: outside {D}, thickness {k}, bolt circle {c}, holes {n}-dia. {h} (M{b})"), t(f"重さ 約 {self.weight:,.4g} kg", f"About {self.weight:,.4g} kg")]
        return lines, [Pipe.table_note()], True

    def paint(self, painter, width, height):
        v = self.values()
        try:
            one, two = ends(v)
        except ValueError:
            return
        R = max(one.face[0], v["collar_d"] if v["collar"] else 0) / 2
        L = min(v["long"], R * 5)                    # 長い管は、縮めて描く
        place, k = Kit.fit([(-R * 2.3, -R), (L, R)], width, height, 16)
        tone, white = Pipe.tone(v["kind"]), (255, 255, 255)
        D, c, _k, n, _b, h = one.face
        Kit.polygon(painter, place, Kit.circle(-R * 1.25, 0, D / 2, 64), tone)
        Kit.polygon(painter, place, Kit.circle(-R * 1.25, 0, v["od"] / 2 - v["t"], 48), white)
        for a in (math.pi * (2 * i + 1) / n for i in range(n)):
            Kit.polygon(painter, place, Kit.circle(-R * 1.25 + c / 2 * math.cos(a), c / 2 * math.sin(a), h / 2, 16), white)
        Kit.polygon(painter, place, Pipe.leg(one, L / 2 + 1, (L / 2, 0), math.pi), tone)
        Kit.polygon(painter, place, Pipe.leg(two, L / 2 + 1, (L / 2, 0), 0.0), tone)
        Kit.polygon(painter, place, Kit.box(L / 2 - L * 0.05, -v["od"] / 2 + 0.3, L / 2 + L * 0.05, v["od"] / 2 - 0.3), tone, None)
        if v["collar"]:
            x = v["collar_x"] / v["long"] * L
            Kit.polygon(painter, place, Kit.box(x - v["collar_t"] / 2, -v["collar_d"] / 2, x + v["collar_t"] / 2, v["collar_d"] / 2), (244, 186, 100))
        Kit.words(painter, place, k, L / (4 if v["collar"] and v["collar_x"] > v["long"] * 0.35 else 2), 0, L * 0.45, 17 / k, f"L = {v['long']:g}")


class Tool_MakePipeDouble:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pipe_double.png"), "MenuText": "ダブルフランジ管を作る",
                "ToolTip": "両端にフランジの付いた管を、管の種類・呼び径・フランジの規格・長さを選んで作ります。片方だけのフランジ管と、壁を貫く所の止水つばも付けられます"}

    def Activated(self):
        Pipe.make(t("ダブルフランジ管を作る", "Double Flanged Pipe"), "PipeDouble", build, DoubleDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakePipeDouble", Tool_MakePipeDouble())

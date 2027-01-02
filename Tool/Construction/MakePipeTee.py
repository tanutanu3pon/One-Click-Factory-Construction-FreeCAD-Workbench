# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakePipeTee.py
"""T字管・十字管・Y字管。枝の太さを変えられる"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PipeKit as Pipe
import Core.PipeTable as Table
from Core.MakeKit import t, vec
from Core.PipeKit import FLANGE, PLAIN, SOCKET

TEE, CROSS, WYE = range(3)


def ends(v):
    """(主管の端, 枝の端)"""
    od, thick = (v["od"], v["t"]) if v["small"] == v["dn"] else Table.pipe(v["kind"], v["small"], True)
    return Pipe.End(v["kind"], v["dn"], v["od"], v["t"], v["run"], v["name"]), Pipe.End(v["kind"], v["small"], od, thick, v["arm"], v["name"])


def ways(v):
    s = math.sqrt(0.5)
    return {TEE: [vec(0, 0, 1)], CROSS: [vec(0, 0, 1), vec(0, 0, -1)], WYE: [vec(s, 0, s)]}[v["form"]]


def least(v, one, two):
    """端の形がぶつからない、主管の半分と枝の長さ"""
    wide = two.face[0] / 2 if two.form == FLANGE else max(two.od, two.bell) / 2
    tall = one.face[0] / 2 if one.form == FLANGE else max(one.od, one.bell) / 2
    if v["form"] == WYE:
        m = (tall + wide * 0.71 + 8) / 0.7071 + two.least()
        return two.od * 1.25 + one.least(), max(m, one.od * 1.3 + two.least())
    return max(wide if one.form == FLANGE and two.form == FLANGE else two.od / 2, two.od / 2) + one.least() + 2, one.od / 2 + two.least() + 2


def build(v, step=None):
    one, two = ends(v)
    c, m = v["c"], v["m"]
    thin = 0.02 if abs(one.od - two.od) < 0.02 else 0.0                              # まったく同じ太さの円柱は、交わりの計算が不安定になる
    parts = Pipe.placed([one.body(c)], vec(-c, 0, 0), vec(-1, 0, 0)) + Pipe.placed([one.body(c)], vec(c, 0, 0), vec(1, 0, 0))
    tools = [Part.makeCylinder(one.od / 2 - one.t, 2 * c + 20, vec(-c - 10, 0, 0), vec(1, 0, 0))]
    tools += Pipe.placed(one.tools(), vec(-c, 0, 0), vec(-1, 0, 0)) + Pipe.placed(one.tools(), vec(c, 0, 0), vec(1, 0, 0))
    two.od -= thin
    for way in ways(v):
        parts += Pipe.placed([two.body(m)], way * m, way)
        tools.append(Part.makeCylinder(two.od / 2 - two.t, m + 10, vec(0, 0, 0), way))
        tools += Pipe.placed(two.tools(), way * m, way)
    size = Pipe.unit(v["dn"], v["kind"]) + (f"×{v['small']}" if v["small"] != v["dn"] else "")
    shape = Kit.carve(Kit.join(parts[0], parts[1:]), tools)
    return [("Pipe_Tee", f"{form_names()[v['form']]} {size}", shape, Pipe.color_of(v["kind"]))]


def form_names():
    return [t("T字管", "Tee"), t("十字管", "Cross"), t("Y字管（45°）", "Wye (45 degrees)")]


class TeeDialog(Pipe.PipeDialog):
    PICTURE = (420, 320)

    def __init__(self, parent=None):
        super(TeeDialog, self).__init__(t("T字管を作る", "Pipe Tee"), parent)

    def before(self):
        self.combo_small = self.combo(t("枝の呼び径:", "Branch size:"), ["100A"])
        self.combo_form = self.combo(t("形:", "Shape:"), form_names())

    def fields(self):
        self.combo_run = self.combo(t("主管の端:", "Run ends:"), Pipe.end_names())
        self.combo_arm = self.combo(t("枝の端:", "Branch end:"), Pipe.end_names())
        self.spin_c = self.spin(t("中心から主管の端まで:", "Center to run end:"), 105, 5, 4000, 5, decimals=1)
        self.spin_m = self.spin(t("中心から枝の端まで:", "Center to branch end:"), 105, 5, 4000, 5, decimals=1)
        for box in (self.combo_small, self.combo_form, self.combo_run, self.combo_arm):
            box.currentIndexChanged.connect(lambda *_a: self.hold(self.lengths))

    def pick_kind(self, *_args):
        super(TeeDialog, self).pick_kind()
        group = Table.group(self.kind())
        form = FLANGE if group == Table.IRONS else SOCKET if group == Table.PLASTIC else PLAIN
        self.combo_run.setCurrentIndex(form)
        self.combo_arm.setCurrentIndex(form)

    def small(self):
        rows = [d for d in self.sizes() if d <= self.dn()]
        return rows[min(max(self.combo_small.currentIndex(), 0), len(rows) - 1)]

    def fill(self):
        rows = [d for d in self.sizes() if d <= self.dn()]
        self.relist(self.combo_small, rows, [Pipe.unit(d, self.kind()) for d in rows], self.dn())
        self.lengths()

    def lengths(self):
        """表の長さを入れる。端の形がぶつかるときは、足りる長さまでのばす"""
        v = self.raw()
        c, m, _sure = Table.tee(v["kind"], v["dn"], v["small"])
        try:
            a, b = least(v, *ends(v))
        except ValueError:
            a = b = 0.0
        if v["form"] == WYE:
            c, m = max(c, v["od"] * 1.4), 0.0
        self.spin_c.setValue(round(max(c, a), 1))
        self.spin_m.setValue(round(max(m, b), 1))

    def raw(self):
        v = self.base()
        v.update({"small": self.small(), "form": self.combo_form.currentIndex(), "run": self.combo_run.currentIndex(), "arm": self.combo_arm.currentIndex()})
        return v

    def values(self):
        v = self.raw()
        try:
            a, b = least(v, *ends(v))
        except ValueError:
            a = b = 0.0
        v.update({"c": max(self.spin_c.value(), a), "m": max(self.spin_m.value(), b)})
        return v

    def status(self):
        v = self.values()
        try:
            one, two = ends(v)
        except ValueError:
            return [], [Pipe.no_flange()], False
        c, m, sure = Table.tee(v["kind"], v["dn"], v["small"])
        n = len(ways(v))
        volume = Pipe.ring_area(one.od, one.t) * 2 * v["c"] + 2 * one.extra() + n * (Pipe.ring_area(two.od, two.t) * (v["m"] - one.od / 2 * (1.2 if v["form"] == WYE else 0.95)) + two.extra() - math.pi / 4 * (two.od - 2 * two.t) ** 2 * one.t)
        self.weight = Pipe.mass(v["kind"], volume)
        lines = ["<b>" + self.heading_line(v) + (f" × {v['small']}" if v["small"] != v["dn"] else "") + "</b>", t(f"主管の長さ {2 * v['c']:g} mm、枝は中心から {v['m']:g} mm", f"Run {2 * v['c']:g} mm long, branch {v['m']:g} mm from the center"),
                 t(f"枝の外径 {two.od:g}・厚さ {two.t:g} mm", f"Branch outside {two.od:g}, wall {two.t:g} mm"), t(f"重さ 約 {self.weight:,.3g} kg", f"About {self.weight:,.3g} kg")]
        same = sure and v["form"] != WYE and abs(v["c"] - c) < 0.1 and abs(v["m"] - m) < 0.1
        return lines, [Pipe.table_note()] if same else [Pipe.guide_note()], True

    def paint(self, painter, width, height):
        v = self.values()
        try:
            one, two = ends(v)
        except ValueError:
            return
        c, m = v["c"], v["m"]
        R = max(one.od, one.bell, one.face[0] if one.face else 0) / 2
        low = -m if v["form"] == CROSS else -R
        place, k = Kit.fit([(-c, min(low, -R)), (c, max(m * (0.7071 if v["form"] == WYE else 1) + (two.od * 0.9 if v["form"] == WYE else 0), R))], width, height, 18)
        tone = Pipe.tone(v["kind"])
        for way in ways(v):
            a = math.atan2(way.z, way.x)
            Kit.polygon(painter, place, Pipe.leg(two, m, (0, 0), a), tone)
        for a in (0.0, math.pi):
            Kit.polygon(painter, place, Pipe.leg(one, c, (0, 0), a), tone)
        Kit.polygon(painter, place, Kit.box(-two.od * 0.45, -one.od / 2 + 0.5, two.od * 0.45, one.od / 2 - 0.5), tone, None)
        line = (200, 60, 50)
        Kit.polyline(painter, place, [(-c, 0), (c, 0)], line)
        for way in ways(v):
            Kit.polyline(painter, place, [(0, 0), (way.x * m, way.z * m)], line)


class Tool_MakePipeTee:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pipe_tee.png"), "MenuText": "T字管を作る",
                "ToolTip": "T字管・十字管・45°のY字管を作ります。枝を細くした径違いもでき、端は、切ったまま・フランジ・受口から選べます"}

    def Activated(self):
        Pipe.make(t("T字管を作る", "Pipe Tee"), "PipeTee", build, TeeDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakePipeTee", Tool_MakePipeTee())

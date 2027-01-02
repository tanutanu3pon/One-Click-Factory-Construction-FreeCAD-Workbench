# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakePipeBend.py
"""ベンド管（曲管・エルボ）。角度と曲がりの半径を選べる"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PipeKit as Pipe
import Core.PipeTable as Table
from Core.MakeKit import t, vec
from Core.PipeKit import FLANGE, PLAIN, SOCKET

ANGLES = (90.0, 45.0, 22.5, 11.25, 5.625, 60.0, 30.0, 180.0, 0.0)                    # 0 は、自由に入れる
TABLE, SHORT, LONG, THREE, FIVE, FREE = range(6)


def ends(v):
    """(始まりの端, 終わりの端)"""
    return [Pipe.End(v["kind"], v["dn"], v["od"], v["t"], f, v["name"]) for f in (v["one"], v["two"])]


def path(v):
    """(終わりの端の点, 終わりの向き)。始まりの端が原点で、x の向きに進み、上（z）へ曲がる"""
    a, R, s1, s2 = math.radians(v["angle"]), v["R"], v["s1"], v["s2"]
    way = vec(math.cos(a), 0, math.sin(a))
    return vec(s1 + R * math.sin(a), 0, R * (1 - math.cos(a))) + way * s2, way


def turn(v, r):
    """曲がった所の、中まで詰まった形"""
    face = Part.Face(Part.Wire([Part.makeCircle(r, vec(v["s1"], 0, 0), vec(1, 0, 0))]))
    made = face.revolve(vec(v["s1"], 0, v["R"]), vec(0, -1, 0), v["angle"])
    if made.Volume < 0:
        made.reverse()
    return made


def build(v, step=None):
    one, two = ends(v)
    far, way = path(v)
    back = vec(-1, 0, 0)
    r = v["od"] / 2 - v["t"]
    parts = [turn(v, v["od"] / 2)]
    if v["s1"] > 0.01:
        parts += Pipe.placed([one.body(v["s1"])], vec(0, 0, 0), back)
    if v["s2"] > 0.01:
        parts += Pipe.placed([two.body(v["s2"])], far, way)
    tools = [turn(v, r), Part.makeCylinder(r, v["s1"] + 10, vec(-10, 0, 0), vec(1, 0, 0)), Part.makeCylinder(r, v["s2"] + 10, far - way * v["s2"], way)]
    tools += Pipe.placed(one.tools(), vec(0, 0, 0), back) + Pipe.placed(two.tools(), far, way)
    shape = Kit.carve(Kit.join(parts[0], parts[1:]), tools)
    return [("Pipe_Bend", t(f"ベンド管 {v['angle']:g}° {Pipe.unit(v['dn'], v['kind'])}", f"Bend {v['angle']:g} deg {Pipe.unit(v['dn'], v['kind'])}"), shape, Pipe.color_of(v["kind"]))]


class BendDialog(Pipe.PipeDialog):
    PICTURE = (420, 330)

    def __init__(self, parent=None):
        super(BendDialog, self).__init__(t("ベンド管を作る", "Pipe Bend"), parent)

    def before(self):
        self.combo_angle = self.combo(t("曲がる角度:", "Bend angle:"), ["90°", "45°", "22 1/2°", "11 1/4°", "5 5/8°", "60°", "30°", t("180°（U字）", "180° (U-bend)"), t("自由に入れる", "Enter any angle")])

    def fields(self):
        self.spin_angle = self.spin(t("角度:", "Angle:"), 90, 1, 180, 1, "°", 3)
        self.combo_radius = self.combo(t("曲がりの半径:", "Bend radius:"), [t("規格どおり", "As in the standard"), t("ショート（呼び径の1倍）", "Short (1.0 D)"), t("ロング（呼び径の1.5倍）", "Long (1.5 D)"), t("3D（外径の3倍）", "3D (3 x outside)"), t("5D（外径の5倍）", "5D (5 x outside)"), t("自由に入れる", "Enter any radius")])
        self.spin_radius = self.spin(t("中心線の半径 R:", "Center line radius R:"), 152.4, 3, 20000, 5, decimals=1)
        self.combo_one = self.combo(t("始まりの端:", "First end:"), Pipe.end_names())
        self.combo_two = self.combo(t("終わりの端:", "Second end:"), Pipe.end_names())
        self.spin_leg = self.spin(t("端のまっすぐな長さ（両側）:", "Straight length at each end:"), 0, 0, 5000, 5, decimals=1)
        for box in (self.combo_angle, self.combo_radius, self.combo_one, self.combo_two):
            box.currentIndexChanged.connect(lambda *_a: self.hold(self.lengths))

    def pick_kind(self, *_args):
        super(BendDialog, self).pick_kind()
        group = Table.group(self.kind())
        form = FLANGE if group == Table.IRONS else SOCKET if group == Table.PLASTIC else PLAIN
        self.combo_one.setCurrentIndex(form)
        self.combo_two.setCurrentIndex(form)

    def fill(self):
        self.lengths()

    def angle(self):
        a = ANGLES[max(self.combo_angle.currentIndex(), 0)]
        return a or self.spin_angle.value()

    def lengths(self):
        v = self.base()
        angle, way = self.angle(), self.combo_radius.currentIndex()
        R, end, _sure = Table.bend(v["kind"], v["dn"], angle, v["name"])
        leg = end - (R * math.tan(math.radians(angle) / 2) if angle < 180 else 0.0)
        d = (Table.INCH[v["dn"]] * 25.4 if Table.group(v["kind"]) == Table.STEEL else v["dn"])
        R = {SHORT: d, LONG: 1.5 * d, THREE: 3 * v["od"], FIVE: 5 * v["od"], FREE: self.spin_radius.value()}.get(way, R)
        self.spin_radius.setValue(round(R, 1))
        self.spin_leg.setValue(round(max(leg, 0.0), 1))

    def values(self):
        v = self.base()
        v.update({"angle": self.angle(), "R": max(self.spin_radius.value(), v["od"] / 2 + 1.5), "one": self.combo_one.currentIndex(), "two": self.combo_two.currentIndex()})
        try:
            need = [e.least() if e.form != PLAIN else 0.0 for e in ends(v)]
        except ValueError:
            need = [0.0, 0.0]
        v["s1"], v["s2"] = (max(self.spin_leg.value(), n) for n in need)
        return v

    def status(self):
        v = self.values()
        self.spin_angle.setEnabled(self.combo_angle.currentIndex() == len(ANGLES) - 1)
        self.spin_radius.setEnabled(self.combo_radius.currentIndex() == FREE)
        try:
            one, two = ends(v)
        except ValueError:
            return [], [Pipe.no_flange()], False
        arc = v["R"] * math.radians(v["angle"])
        volume = Pipe.ring_area(v["od"], v["t"]) * (arc + v["s1"] + v["s2"]) + one.extra() + two.extra()
        half = v["R"] * math.tan(math.radians(v["angle"]) / 2) if v["angle"] < 179 else None
        self.weight = Pipe.mass(v["kind"], volume)
        lines = ["<b>" + self.heading_line(v) + f"　{v['angle']:g}°</b>", t(f"曲がりの半径 {v['R']:g} mm、中心線の長さ {arc + v['s1'] + v['s2']:,.1f} mm", f"Radius {v['R']:g} mm, center line {arc + v['s1'] + v['s2']:,.1f} mm long")]
        if half is not None:
            lines.append(t(f"交点から端まで {half + v['s1']:,.1f} mm" + (f" と {half + v['s2']:,.1f} mm" if abs(v["s1"] - v["s2"]) > 0.05 else ""), f"Intersection to end {half + v['s1']:,.1f} mm" + (f" and {half + v['s2']:,.1f} mm" if abs(v["s1"] - v["s2"]) > 0.05 else "")))
        lines.append(t(f"重さ 約 {self.weight:,.3g} kg", f"About {self.weight:,.3g} kg"))
        R, _end, sure = Table.bend(v["kind"], v["dn"], v["angle"], v["name"])
        usual = PLAIN if Table.group(v["kind"]) == Table.STEEL else FLANGE
        same = sure and abs(v["R"] - R) < 0.1 and v["one"] == v["two"] == usual
        return lines, [Pipe.table_note()] if same else [Pipe.guide_note()], True

    def paint(self, painter, width, height):
        v = self.values()
        try:
            one, two = ends(v)
        except ValueError:
            return
        far, way = path(v)
        a, R, r = math.radians(v["angle"]), v["R"], v["od"] / 2
        mid = (v["s1"], R)
        angles = [a * i / 32 - math.pi / 2 for i in range(33)]
        shape = [(mid[0] + (R + r) * math.cos(q), mid[1] + (R + r) * math.sin(q)) for q in angles] + [(mid[0] + (R - r) * math.cos(q), mid[1] + (R - r) * math.sin(q)) for q in reversed(angles)]
        first = Pipe.leg(one, v["s1"], (v["s1"], 0), math.pi) if v["s1"] > 0.01 else []
        start = (far.x - way.x * v["s2"], far.z - way.z * v["s2"])
        last = Pipe.leg(two, v["s2"], start, a) if v["s2"] > 0.01 else []
        place, k = Kit.fit(shape + first + last, width, height, 20)
        tone = Pipe.tone(v["kind"])
        for points in (shape, first, last):
            if points:
                Kit.polygon(painter, place, points, tone)
        line = [(0, 0)] + [(mid[0] + R * math.cos(q), mid[1] + R * math.sin(q)) for q in angles] + [(far.x, far.z)]
        Kit.polyline(painter, place, line, (200, 60, 50))


class Tool_MakePipeBend:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pipe_bend.png"), "MenuText": "ベンド管を作る",
                "ToolTip": "ベンド管（曲管・エルボ）を作ります。90°・45°・22 1/2°・11 1/4°・5 5/8°・180°と自由な角度で、曲がりの半径と、端の形（切ったまま・フランジ・受口）を選べます"}

    def Activated(self):
        Pipe.make(t("ベンド管を作る", "Pipe Bend"), "PipeBend", build, BendDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakePipeBend", Tool_MakePipeBend())

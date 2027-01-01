# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Utility/MakeProtractor.py
"""分度器を作る。半円・全円、左回り・右回り（測量の方位角）の数字を選べる"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Core.Graduation import RAISE, depth, finish, line_plate, turned_text, turned_words

HALF, FULL = range(2)
LEFT, RIGHT, BOTH = range(3)
STEPS = (1, 2, 5)


def plan(v):
    """r の輪の寸法と、目盛り・数字の位置"""
    p = dict(v)
    R, step, full = v["radius"], STEPS[v["step"]], v["kind"] == FULL
    long = min(8.0, 0.13 * R)
    rows = 2 if v["turn"] == BOTH else 1
    near = R - long - 1.4 - (rows - 0.5) * 0.06 * R  # いちばん内側の数字の半径（3けたの数字が並んでも、間があくようにする）
    high = min(3.4, 0.055 * R, 0.76 * math.radians(10) * near / 1.98)
    p["long"], p["high"] = long, high
    p["ticks"], p["texts"] = [], []
    for k in range(0, 360 if full else 181, step):
        part = 1.0 if k % 10 == 0 else 0.75 if k % 5 == 0 else 0.5
        a = math.radians(k)
        p["ticks"].append(((R - 0.4 - long * part) * math.cos(a), (R - 0.4 - long * part) * math.sin(a), (R - 0.4) * math.cos(a), (R - 0.4) * math.sin(a)))
    for row in range(rows):
        r = R - 0.4 - long - 1.0 - high / 2 - row * (high + 1.2)
        right = v["turn"] == RIGHT or row == 1
        for k in range(0, 360 if full else 181, 10):
            a = math.radians(k)
            n = k if not right else ((90 - k) % 360 if full else 180 - k)      # 全円の右回りは、上が 0（北）
            text = str(n)
            wide = max(0.66 * high * len(text), high)
            x, y = r * math.cos(a), r * math.sin(a)
            if not full and k in (0, 180):           # 0 と 180 は、下の線にかからないように上げる
                y += high / 2 + 0.5
            p["texts"].append((text, x, y, wide, high, k - 90.0))
    p["inner"] = R - 0.4 - long - 1.0 - rows * (high + 1.2) - 2.0                # 窓の半径
    p["low"] = max(6.0, 0.11 * R)
    p["tight"] = math.radians(step) * (R - long) < 0.75
    return p


def half_disk(r, n=60, low=0.0):
    ring = [(r * math.cos(math.pi * i / n), r * math.sin(math.pi * i / n)) for i in range(n + 1)]
    return ring + ([(-r, -low), (r, -low)] if low else [])


def solid_half(r, high, z, low=0.0):
    """半円の板。円の部分は、なめらかな円弧にする"""
    path = [("line", (r, -low)), ("line", (r, 0))] if low else [("line", (r, 0))]
    path += [("arc", (0, r), (-r, 0))] + ([("line", (-r, -low))] if low else [])
    return Kit.make_face(path).extrude(vec(0, 0, high)).translated(vec(0, 0, z))


def build(p, step=None):
    T, R, r = p["thick"], p["radius"], p["inner"]
    z, rise = depth(p["style"], T)
    marks = []
    if p["kind"] == HALF:
        body = Kit.carve(solid_half(R, T, 0, p["low"]), [solid_half(r, T + 2, -1)])
        marks += [line_plate(-R + 1, -0.25, -r - 0.5, -0.25, 0.5, rise, z), line_plate(r + 0.5, -0.25, R - 1, -0.25, 0.5, rise, z), line_plate(0, -p["low"] * 0.7, 0, 0, 0.5, rise, z)]
    else:
        bar = 3.5
        body = Kit.carve(Part.makeCylinder(R, T), [Part.makeCylinder(r, T + 2, vec(0, 0, -1))])
        body = Kit.join(body, [Part.makeBox(2 * r + 2, 2 * bar, T, vec(-r - 1, -bar, 0))])
        body = Kit.carve(body, [Part.makeCylinder(0.6, T + 2, vec(0, 0, -1))])
        marks += [line_plate(s * 1.5, 0, s * (r - 1), 0, 0.5, rise, z) for s in (-1, 1)] + [line_plate(0, s * 1.5, 0, s * bar, 0.5, rise, z) for s in (-1, 1)]
    if step:
        step(20)
    marks += [line_plate(*q, p["line"], rise, z) for q in p["ticks"]]
    for n, q in enumerate(p["texts"]):
        marks += turned_text(*q, rise, z)
        if step:
            step(20 + 45 * (n + 1) // len(p["texts"]))
    return finish(body, marks, p["style"], "Protractor")


class ProtractorDialog(Kit.KitDialog):
    PICTURE = (460, 340)

    def __init__(self, parent=None):
        super(ProtractorDialog, self).__init__(t("分度器作成", "Protractor"), parent)
        self.combo_kind = self.combo(t("形:", "Shape:"), [t("半円（180度）", "Half circle (180 degrees)"), t("全円（360度）", "Full circle (360 degrees)")])
        self.spin_radius = self.spin(t("半径:", "Radius:"), 55, 25, 150, 5)
        self.combo_step = self.combo(t("目盛り:", "Graduation:"), [t("1度ごと", "Every 1 degree"), t("2度ごと", "Every 2 degrees"), t("5度ごと", "Every 5 degrees")])
        self.combo_turn = self.combo(t("数字の向き:", "Direction of the numbers:"), [t("左回り（ふつう）", "Counterclockwise (usual)"), t("右回り（測量の方位角）", "Clockwise (survey bearings)"), t("両方（2段）", "Both (two rows)")], BOTH)
        self.spin_thick = self.spin(t("厚み:", "Thickness:"), 2, 1, 10, 0.2)
        self.spin_line = self.spin(t("線の太さ:", "Line width:"), 0.4, 0.2, 0.7, 0.05, decimals=2)
        self.combo_style = self.combo(t("目盛りの作り方:", "Graduation style:"), [t("彫る", "Engraved"), t("盛り上げる", "Raised")], RAISE)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "radius": self.spin_radius.value(), "step": self.combo_step.currentIndex(), "turn": self.combo_turn.currentIndex(), "thick": self.spin_thick.value(), "line": self.spin_line.value(), "style": self.combo_style.currentIndex()}

    def status(self):
        v = self.values()
        p = plan(v)
        if p["tight"] or math.radians(STEPS[v["step"]]) * (v["radius"] - p["long"]) < v["line"] + 0.35:
            return [], [t("目盛りの間がせますぎます。半径を大きくするか、2度・5度ごとにしてください。", "The graduations are too close. Use a larger radius, or every 2 or 5 degrees.")], False
        high = 2 * v["radius"] if v["kind"] == FULL else v["radius"] + p["low"]
        lines = ["<b>" + t(f"大きさ {2 * v['radius']:g} × {high:.1f} mm", f"Size {2 * v['radius']:g} x {high:.1f} mm") + "</b>",
                 t(f"いちばん外側での、目盛り1つの間かく: {math.radians(STEPS[v['step']]) * v['radius']:.2f} mm", f"Distance between graduations at the edge: {math.radians(STEPS[v['step']]) * v['radius']:.2f} mm")]
        lines.append(t("窓の下のふちと、まん中の線が交わる所を、角の頂点に合わせます。", "Put the vertex of the angle where the lower edge of the window meets the center line.") if v["kind"] == HALF else
                     t("まん中の小さな穴を、角の頂点に合わせます。右回りの数字は、上（北）が 0 です。", "Put the small center hole on the vertex. The clockwise numbers start from the top (north)."))
        notes = []
        if p["high"] < 2.2:
            notes.append(t("数字が小さいので、0.2 mm の細いノズルが向いています。", "The numbers are small. A fine 0.2 mm nozzle works best."))
        notes.append(t("使う前に、正確な分度器や三角定規と比べてください。", "Compare it with an accurate protractor or set square before use."))
        if 2 * v["radius"] > 220:
            notes.append(t("220 mm を超えています。印刷機に入るか確かめてください。", "It is larger than 220 mm. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        R, r = p["radius"], p["inner"]
        half = p["kind"] == HALF
        outer = half_disk(R, low=p["low"]) if half else Kit.circle(0, 0, R, 90)
        place, k = Kit.fit(outer, width, height, 10)
        Kit.polygon(painter, place, outer, (255, 226, 130))
        if half:
            Kit.polygon(painter, place, half_disk(r), (255, 255, 255))
            Kit.polyline(painter, place, [(0, 0), (0, -p["low"] * 0.7)], (20, 25, 35), 2)
        else:
            Kit.polygon(painter, place, Kit.circle(0, 0, r, 60), (255, 255, 255))
            Kit.polygon(painter, place, Kit.box(-r, -3.5, r, 3.5), (255, 226, 130), None)
            Kit.polyline(painter, place, [(-r, 0), (r, 0)], (20, 25, 35))
            Kit.polygon(painter, place, Kit.circle(0, 0, 0.8), (255, 255, 255))
        for x0, y0, x1, y1 in p["ticks"]:
            Kit.polyline(painter, place, [(x0, y0), (x1, y1)], (40, 50, 65))
        for text, x, y, wide, high, angle in p["texts"]:
            turned_words(painter, place, k, text, x, y, wide, high, angle)


class Tool_MakeProtractor:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "protractor.png"), "MenuText": "分度器作成",
                "ToolTip": "半円か全円の分度器を、好きな大きさで作ります。数字は左回り、測量の方位角に合う右回り、その両方から選べます"}

    def Activated(self):
        dlg = ProtractorDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("分度器作成", "Protractor"), "Protractor", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeProtractor", Tool_MakeProtractor())

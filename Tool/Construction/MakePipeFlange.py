# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakePipeFlange.py
"""管のフランジ。差込み・ハブ付き・突合せ・閉止・遊合・ねじ込みと、締めるボルトの組"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
import Core.PipeKit as Pipe
import Core.PipeTable as Table
from Core.MakeKit import t, vec

SLIP, HUB, NECK, BLIND, LOOSE, SCREW = range(6)
ONE, PAIR = range(2)


def type_names():
    return [t("差込み溶接・板（SOP）", "Slip-on, plate (SOP)"), t("差込み溶接・ハブ付き（SOH）", "Slip-on, hubbed (SOH)"), t("突合せ溶接（WN）", "Welding neck (WN)"), t("閉止（ふた、BL）", "Blind (BL)"), t("遊合（ルーズ、LJ）", "Lapped (loose, LJ)"), t("ねじ込み（TR）", "Threaded (TR)")]


def plan(v):
    face = Table.flange(v["name"], v["dn"])
    if face is None:
        raise ValueError(v["name"])
    D, c, k, _n, _b, h = face
    od, wall, kind = v["od"], v["t"], v["form"]
    slip = Table.SLIP.get(v["dn"]) if Table.group(v["kind"]) == Table.STEEL else None
    bore = slip if slip and slip > od else od * 1.006 + 0.3
    g = c - h - 5.0                                  # 平面座の径
    f = (1.0 if v["dn"] <= 40 else 2.0) if v["raised"] and g > bore + 4 else 0.0
    base = [(D / 2, 0), (D / 2, k - f)] + ([(g / 2, k - f), (g / 2, k)] if f else [])            # 座の面が上（z = k）
    hub = min(bore / 2 + max(wall * 1.6, 5), (c - h) / 2 - 2)
    parts = []
    if kind == BLIND:
        parts = [("ring", [(0, 0)] + base + [(0, k)])]
    elif kind == NECK:
        ri, high = od / 2 - wall, 14 + 0.16 * od
        low = min(od / 2 + max(wall * 1.5, 5), (c - h) / 2 - 2)
        parts = [("ring", [(ri, -high), (od / 2, -high), (od / 2, -high + 5), (low, 0)] + base + [(ri, k)])]
    elif kind in (HUB, SCREW):
        inner = bore / 2 if kind == HUB else od / 2 - min(wall * 0.3, 1.2)
        parts = [("ring", [(inner, -0.75 * k), (hub - 1, -0.75 * k), (hub, 0)] + base + [(inner, k)])]
    elif kind == LOOSE:
        lap, long_ = max(wall * 1.2, 3.0), 30 + 0.25 * od
        free = od / 2 + 1.5 + wall * 0.4
        parts = [("ring", [(free, 0), (D / 2, 0), (D / 2, k), (free, k)]),
                 ("stub", [(od / 2 - wall, k - long_), (od / 2, k - long_), (od / 2, k), (g / 2, k), (g / 2, k + lap), (od / 2 - wall, k + lap)])]
    else:
        parts = [("ring", [(bore / 2, 0)] + base + [(bore / 2, k)])]
    top = k + (max(wall * 1.2, 3.0) if kind == LOOSE else 0.0)
    return {"face": face, "parts": parts, "top": top, "bore": bore, "g": g, "f": f}


def spun(points):
    """(半径, 高さ) の輪郭を回した体積（パップスの定理）"""
    area = mid = 0.0
    for (a, b), (c, d) in zip(points, points[1:] + points[:1]):
        s = a * d - c * b
        area += s / 2
        mid += (a + c) * s / 6
    return abs(2 * math.pi * mid) if area else 0.0


def solids(p):
    _D, c, _k, n, _b, h = p["face"]
    out = []
    for name, points in p["parts"]:
        s = Lathe.turned([("line", q) for q in points])
        if name == "ring":
            low, high = min(q[1] for q in points), max(q[1] for q in points)
            s = Kit.carve(s, [Part.makeCylinder(h / 2, high - low + 20, vec(c / 2 * math.cos(a), c / 2 * math.sin(a), low - 10)) for a in (math.pi * (2 * i + 1) / n for i in range(n))])
        out.append((name, s))
    return out


def build(v, step=None):
    p = plan(v)
    color = Pipe.color_of(v["kind"])
    names = {"ring": f"{type_names()[v['form']]} {Pipe.unit(v['dn'], v['kind'])} {v['name']}", "stub": t("つば付きの短管（スタブエンド）", "Stub end")}
    rows = [("Pipe_Flange_" + key, names[key], s, color) for key, s in solids(p)]
    if v["make"] == ONE:
        return rows
    if step:
        step(50)
    gasket, thick = 3.0, p["face"][2]
    other = []
    for key, text, s, c in rows:                     # 座の面を向かい合わせて、もう1枚
        twin = s.copy()
        twin.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        twin.translate(vec(0, 0, 2 * p["top"] + gasket))
        other.append((key + "2", text, twin, c))
    rows += [("Pipe_Flange_" + key.split("_")[-1], text, s, c) for key, text, s, c in other]
    inner = v["od"] / 2 if v["form"] != BLIND else v["od"] / 2 - v["t"]
    rows.append(("Pipe_Flange_gasket", t("ガスケット（3 mm）", "Gasket (3 mm)"), Pipe.ring(p["g"] / 2, inner, gasket, p["top"]), Pipe.GASKET))
    lap = p["top"] - thick
    pair = Pipe.bolts(p["face"], thick, 2 * lap + gasket) if lap else Pipe.bolts(p["face"], thick, gasket)
    pair.translate(vec(0, 0, thick))
    size = p["face"][4]
    rows.append(("Pipe_Flange_bolts", t(f"六角ボルト・ナット M{size} {p['face'][3]} 組", f"{p['face'][3]} hex bolts and nuts M{size}"), pair, Pipe.BOLT))
    return rows


class FlangeDialog(Pipe.PipeDialog):
    PICTURE = (420, 320)

    def __init__(self, parent=None):
        super(FlangeDialog, self).__init__(t("フランジを作る", "Pipe Flange"), parent)

    def before(self):
        self.combo_form = self.combo(t("フランジの種類:", "Flange type:"), type_names())

    def fields(self):
        self.combo_face = self.combo(t("当たる面:", "Facing:"), [t("平面座（まん中が少し高い、RF）", "Raised face (RF)"), t("全面座（平ら、FF）", "Flat face (FF)")])
        self.combo_make = self.combo(t("作る物:", "Make:"), [t("1枚", "One flange"), t("向かい合う2枚と、ガスケット・ボルト", "Pair with gasket and bolts")])

    def values(self):
        v = self.base()
        v.update({"form": self.combo_form.currentIndex(), "raised": self.combo_face.currentIndex() == 0 and self.combo_form.currentIndex() != LOOSE, "make": self.combo_make.currentIndex()})
        return v

    def status(self):
        v = self.values()
        self.combo_face.setEnabled(v["form"] != LOOSE)
        try:
            p = plan(v)
        except ValueError:
            return [], [Pipe.no_flange()], False
        self.weight = Pipe.mass(v["kind"], spun(p["parts"][0][1]) - p["face"][3] * math.pi / 4 * p["face"][5] ** 2 * (p["face"][2] - p["f"]))
        D, c, k, n, b, h = p["face"]
        many = 2 if v["make"] == PAIR else 1
        lines = ["<b>" + self.heading_line(v) + f"　{v['name']}</b>", t(f"外径 {D}・厚さ {k}・ボルト穴の中心円 {c} mm", f"Outside {D}, thickness {k}, bolt circle {c} mm"), t(f"ボルト穴 {n}-φ{h}（M{b}）", f"Bolt holes: {n}-dia. {h} (M{b})"),
                 t(f"1枚 約 {self.weight:,.3g} kg", f"About {self.weight:,.3g} kg each")]
        if many == 2:
            lines.append(t(f"ボルト M{b} × {Table.bolt_length(b, k)} mm を {n} 本（ガスケット 3 mm、座金なしのめやす）", f"{n} bolts M{b} x {Table.bolt_length(b, k)} mm (guide, 3 mm gasket, no washers)"))
        notes = [Pipe.table_note()]
        if v["form"] in (HUB, NECK, LOOSE, SCREW):
            notes.append(t("外径・厚さ・ボルト穴は規格の値ですが、ハブ（首）やつばの形は、めやすです。", "Outside, thickness and bolt holes follow the standard. Hub and stub shapes are estimates."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        try:
            p = plan(v)
        except ValueError:
            return
        D, c, _k, n, _b, h = p["face"]
        R = D / 2
        low = min(q[1] for _n, points in p["parts"] for q in points)
        x0 = R + 24 + R * 0.25
        place, _k2 = Kit.fit([(-R, -R), (x0 + p["top"] - low, R)], width, height, 16)
        tone, white = Pipe.tone(v["kind"]), (255, 255, 255)
        Kit.polygon(painter, place, Kit.circle(0, 0, R, 72), tone)
        if p["f"]:
            Kit.polygon(painter, place, Kit.circle(0, 0, p["g"] / 2, 64), tuple(min(255, a + 22) for a in tone))
        if v["form"] != BLIND:
            Kit.polygon(painter, place, Kit.circle(0, 0, min(q[0] for _n, points in p["parts"] for q in points), 64), white)
        for a in (math.pi * (2 * i + 1) / n for i in range(n)):
            Kit.polygon(painter, place, Kit.circle(c / 2 * math.cos(a), c / 2 * math.sin(a), h / 2, 16), white)
        for s in (-1, 1):                            # 切った形。座の面が右
            for i, (_name, points) in enumerate(p["parts"]):
                Kit.polygon(painter, place, [(x0 - low + z, s * r) for r, z in points], tone if i == 0 else (244, 186, 100))


class Tool_MakePipeFlange:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pipe_flange.png"), "MenuText": "フランジを作る",
                "ToolTip": "JIS 5K・10K・16K・20K と水道の 7.5K のフランジを作ります。差込み・ハブ付き・突合せ・閉止・遊合・ねじ込みの6種類で、ガスケットとボルトの組も作れます"}

    def Activated(self):
        Pipe.make(t("フランジを作る", "Pipe Flange"), "PipeFlange", build, FlangeDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakePipeFlange", Tool_MakePipeFlange())

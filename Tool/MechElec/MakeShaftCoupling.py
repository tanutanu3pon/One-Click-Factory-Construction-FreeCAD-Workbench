# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeShaftCoupling.py
"""2本の軸をつなぐ軸継手（カップリング）を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

SLEEVE, CLAMP, OLDHAM, JAW = range(4)
COLORS = ((0.30, 0.50, 0.75), (0.62, 0.66, 0.72), (0.92, 0.45, 0.25))
BOLTS = ((3.0, 3.4, 6.2, 5.7), (4.0, 4.5, 7.8, 7.2), (5.0, 5.5, 9.5, 8.2))       # 呼び, 通し穴, 頭の座ぐり, ナットの二面幅


def plan(v):
    p = dict(v)
    p["big"] = max(v["d1"], v["d2"]) * (2 / math.sqrt(3) if v["kind"] == 2 else 1.0)
    d, free, head, nut = BOLTS[v["bolt"]]
    p["tap"], p["free"], p["head"], p["nut"] = d - 0.1, free, head, nut
    p["r"] = v["out"] / 2
    p["half"] = v["long"] / 2
    p["tongue"] = max(2.5, v["out"] * 0.2)           # オルダムの突起の幅
    p["rise"] = max(2.5, v["out"] * 0.13)            # 突起の高さ
    p["jaw"] = max(5.0, v["out"] * 0.3)              # かみ合うつめの高さ
    return p


def bores(p, low, high, d):
    return Kit.bore_tool(d, p["kind"], high - low, low)


def side_hole(r, z, d, angle, deep):
    a = math.radians(angle)
    return Part.makeCylinder(d / 2, deep, vec(0, 0, z), vec(math.cos(a), math.sin(a), 0))


def sleeve(p):
    """筒に軸を差し、横からの止めねじで留める"""
    body = Part.makeCylinder(p["r"], p["long"])
    tools = [bores(p, -1, p["half"], p["d1"]), bores(p, p["half"], p["long"] + 1, p["d2"])]
    for z in (p["half"] * 0.5, p["half"] * 1.5):
        tools += [side_hole(p["r"], z, p["tap"], a, p["r"] + 2) for a in (0, 90)]
    return [("Coupling", t("軸継手", "Coupling"), Kit.carve(body, tools), COLORS[0])]


def clamp(p):
    """切れ目を入れた筒を、ボルトで締める"""
    body = Part.makeCylinder(p["r"], p["long"])
    slit = max(1.2, p["r"] * 0.08)
    tools = [bores(p, -1, p["half"], p["d1"]), bores(p, p["half"], p["long"] + 1, p["d2"]), Part.makeBox(p["r"] + 2, slit, p["long"] + 2, vec(0, -slit / 2, -1)),
             Part.makeBox(p["r"] * 1.5, 2 * p["r"] + 2, slit, vec(-p["r"] * 0.5, -p["r"] - 1, p["half"] - slit / 2))]
    x = (p["big"] / 2 + p["r"]) / 2
    wing = math.sqrt(max(p["r"] ** 2 - x * x, 1.0))
    for z in (p["half"] * 0.5, p["half"] * 1.5):
        tools.append(Part.makeCylinder(p["free"] / 2, 2 * p["r"] + 2, vec(x, -p["r"] - 1, z), vec(0, 1, 0)))
        seat = max(3.0, wing * 0.45)
        tools.append(Part.makeCylinder(p["head"] / 2, p["r"], vec(x, seat, z), vec(0, 1, 0)))
        r = p["nut"] / math.sqrt(3)
        ring = [vec(x + r * math.cos(math.radians(60 * i + 30)), -seat, z + r * math.sin(math.radians(60 * i + 30))) for i in range(6)]
        tools.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, -p["r"], 0)))
    return [("Coupling", t("軸継手", "Coupling"), Kit.carve(body, tools, 0.1), COLORS[0])]


def oldham(p):
    """十字に溝のある円板をはさみ、軸のずれを逃がす。3つとも寝かせて印刷する"""
    gap, r, w, h = p["play"], p["r"], p["tongue"], p["rise"]
    hub = p["half"]
    out = []
    for i, d in enumerate((p["d1"], p["d2"])):
        bar = Part.makeBox(2 * r, w, h, vec(-r, -w / 2, hub)).common(Part.makeCylinder(r, hub + h))
        body = Kit.join(Part.makeCylinder(r, hub), [bar])
        tools = [bores(p, -1, hub + h + 1, d)] + [side_hole(r, hub * 0.5, p["tap"], a, r + 2) for a in (45, 135)]
        shape = Kit.carve(body, tools)
        shape.translate(vec(i * (2 * r + 6), 0, 0))
        out.append((f"Coupling_Hub{i + 1}", t(f"ハブ {i + 1}", f"Hub {i + 1}"), shape, COLORS[i]))
    thick = 2 * h + max(2.0, h * 0.6) + 2 * gap
    disc = Part.makeCylinder(r, thick)
    cut = h + gap
    tools = [Part.makeBox(2 * r + 2, w + 2 * gap, cut + 1, vec(-r - 1, -w / 2 - gap, -1)), Part.makeBox(w + 2 * gap, 2 * r + 2, cut + 1, vec(-w / 2 - gap, -r - 1, thick - cut))]
    disc = Kit.carve(disc, tools)
    disc.translate(vec(2 * (2 * r + 6), 0, 0))
    return out + [("Coupling_Disc", t("中の円板", "Middle disc"), disc, COLORS[2])]


def jaw(p):
    """3つずつのつめがかみ合い、間にやわらかい星形のクッションをはさむ"""
    gap, r, h = p["play"], p["r"], p["jaw"]
    hub, inner = p["half"], max(p["big"] / 2 + 1.0, p["r"] * 0.42)
    pad = math.degrees(max(2.5, r * 0.22) / (r * 0.75))                              # クッションの1本の厚さ（角度）
    wide = 60.0 - pad - math.degrees(gap / (r * 0.75))

    def _sector(a, b, low, high, r0, r1):
        n = 8
        arc = [math.radians(a + (b - a) * i / n) for i in range(n + 1)]
        return Kit.plate([(r1 * math.cos(q), r1 * math.sin(q)) for q in arc] + [(r0 * math.cos(q), r0 * math.sin(q)) for q in arc[::-1]], high - low, low)
    out = []
    for i, d in enumerate((p["d1"], p["d2"])):
        teeth = [_sector(120 * k - wide / 2, 120 * k + wide / 2, hub - 0.5, hub + h, inner, r - 0.01) for k in range(3)]
        body = Kit.join(Part.makeCylinder(r, hub), teeth)
        tools = [bores(p, -1, hub + 1, d)] + [side_hole(r, hub * 0.5, p["tap"], a, r + 2) for a in (60, 180)]
        shape = Kit.carve(body, tools)
        shape.translate(vec(i * (2 * r + 6), 0, 0))
        out.append((f"Coupling_Hub{i + 1}", t(f"ハブ {i + 1}", f"Hub {i + 1}"), shape, COLORS[i]))
    core = inner - gap
    arms = [_sector(60 * k + 30 - pad / 2, 60 * k + 30 + pad / 2, 0, h - 2 * gap, core - 1.0, r - 0.6) for k in range(6)]
    star = Kit.join(Part.makeCylinder(core, h - 2 * gap), arms)
    hole = min(p["big"] / 2, core - 1.2)
    if hole > 1:
        star = star.cut(Part.makeCylinder(hole, h + 2, vec(0, 0, -1)))
    star.translate(vec(2 * (2 * r + 6), 0, 0))
    return out + [("Coupling_Spider", t("クッション（TPU などで印刷）", "Cushion (print in TPU)"), star, COLORS[2])]


def build(p, step=None):
    return (sleeve, clamp, oldham, jaw)[p["type"]](p)


class ShaftCouplingDialog(Kit.KitDialog):
    PICTURE = (440, 300)

    def __init__(self, parent=None):
        super(ShaftCouplingDialog, self).__init__(t("軸継手（カップリング）作成", "Shaft Coupling"), parent)
        self.combo_type = self.combo(t("継手の種類:", "Coupling type:"), [t("筒形（止めねじで留める）", "Sleeve (set screws)"), t("割り締め形（ボルトで締める）", "Clamp (split, bolted)"),
                                                                     t("オルダム形（軸のずれを逃がす）", "Oldham (allows offset)"), t("かみ合い形（クッション入り）", "Jaw (with cushion)")], JAW)
        self.combo_kind = self.combo(t("軸の穴の形:", "Bore shape:"), Kit.bore_names())
        self.spin_d1 = self.spin(t("1本目の軸の穴:", "Bore 1:"), 5, 2, 40, 0.5, decimals=2)
        self.spin_d2 = self.spin(t("2本目の軸の穴:", "Bore 2:"), 8, 2, 40, 0.5, decimals=2)
        self.spin_out = self.spin(t("外径:", "Outer diameter:"), 25, 12, 90, 1)
        self.spin_long = self.spin(t("軸が入る長さの合計:", "Total bore length:"), 30, 16, 120, 1)
        self.combo_bolt = self.combo(t("ねじ:", "Screw:"), ["M3", "M4", "M5"])
        self.spin_play = self.spin(t("部品どうしのすき間:", "Clearance between parts:"), 0.25, 0.1, 0.8, 0.05, decimals=2)
        self.start()

    def values(self):
        return {"type": self.combo_type.currentIndex(), "kind": self.combo_kind.currentIndex(), "d1": self.spin_d1.value(), "d2": self.spin_d2.value(), "out": self.spin_out.value(), "long": self.spin_long.value(),
                "bolt": self.combo_bolt.currentIndex(), "play": self.spin_play.value()}

    def status(self):
        v = self.values()
        self.spin_play.setEnabled(v["type"] in (OLDHAM, JAW))
        p = plan(v)
        about = (t("まっすぐに並んだ軸に使います。止めねじは、軸の平らな面に当てると滑りません。", "For shafts in line. Put the set screws on a flat of the shaft."), t("軸に傷が付かず、滑りにくい形です。ボルトとナットを2組使います。", "Grips without marking the shaft. Uses two bolts and nuts."),
                 t("2本の軸が平行にずれていても回せます。", "Works even when the two shafts are offset in parallel."), t("軸の少しのずれと、回り始めの衝撃を吸収します。", "Absorbs small misalignment and shocks."))[v["type"]]
        notes, good = [], True
        wall = {SLEEVE: 4.0, CLAMP: p["head"] + 2.0, OLDHAM: 4.0, JAW: 4.5}[v["type"]]
        if p["big"] / 2 + wall > p["r"]:
            notes.append(t(f"外径が足りません。{2 * (p['big'] / 2 + wall):.0f} mm 以上にしてください。", f"The outer diameter is too small. Use {2 * (p['big'] / 2 + wall):.0f} mm or more."))
            good = False
        if v["type"] == CLAMP and p["half"] < p["head"] + 3:
            notes.append(t(f"長さが足りません。{2 * (p['head'] + 3):.0f} mm 以上にしてください。", f"It is too short. Use {2 * (p['head'] + 3):.0f} mm or more."))
            good = False
        if v["type"] in (OLDHAM, JAW):
            notes.append(t("大きな力のかかる所には、金属の継手を使ってください。", "Use a metal coupling for heavy loads."))
        return [about], notes, good

    def paint(self, painter, width, height):
        """横から見た断面"""
        p = plan(self.values())
        r, h = p["r"], p["half"]
        gap = {SLEEVE: 0.0, CLAMP: 0.0, OLDHAM: p["rise"] * 3, JAW: p["jaw"]}[p["type"]]
        place, _k = Kit.fit([(-h - gap / 2 - 12, -r), (h + gap / 2 + 12, r)], width, height)
        for s, d, c in ((-1, p["d1"], COLORS[0]), (1, p["d2"], COLORS[1 if gap else 0])):
            a, b = sorted((s * gap / 2, s * (gap / 2 + h)))
            Kit.polygon(painter, place, [(a, -r), (b, -r), (b, r), (a, r)], tuple(int(q * 255) for q in c))
            a, b = sorted((s * gap / 2, s * (gap / 2 + h + 12)))
            Kit.polygon(painter, place, [(a, -d / 2), (b, -d / 2), (b, d / 2), (a, d / 2)], (205, 208, 214))
        if gap:
            Kit.polygon(painter, place, [(-gap / 2, -r), (gap / 2, -r), (gap / 2, r), (-gap / 2, r)], tuple(int(q * 255) for q in COLORS[2]))


class Tool_MakeShaftCoupling:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "shaft_coupling.png"), "MenuText": "軸継手（カップリング）作成",
                "ToolTip": "2本の軸をつなぐ継手を作ります。筒形・割り締め形・オルダム形・かみ合い形の4種類から選べ、太さの違う軸もつなげます"}

    def Activated(self):
        dlg = ShaftCouplingDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("軸継手（カップリング）作成", "Shaft Coupling"), "Coupling", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeShaftCoupling", Tool_MakeShaftCoupling())

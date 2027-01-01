# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeTimingPulley.py
"""歯付きベルト（タイミングベルト）のプーリーを作る

ピッチ円の直径 = 歯数 × ピッチ ÷ π、外径 = ピッチ円の直径 − 2 × PLD（ベルトの芯線と歯底の間の長さ）。
溝は、ベルトの歯の形にすき間を足した物。丸い歯（GT2・HTD）は円弧とまっすぐな壁、台形の歯（T・XL）は台形で作る。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

# (名前, ピッチ, PLD, 歯の高さ, 丸い歯の半径 か 0, 台形の歯の付け根の幅, 台形の歯の両側の角度の合計)
BELTS = (("GT2（2GT） 2 mm", 2.0, 0.254, 0.75, 0.555, 0.0, 0.0), ("GT2（3GT） 3 mm", 3.0, 0.381, 1.14, 0.85, 0.0, 0.0), ("HTD 5M", 5.0, 0.5715, 2.06, 1.49, 0.0, 0.0),
         ("T2.5", 2.5, 0.3, 0.7, 0.0, 1.5, 40.0), ("T5", 5.0, 0.5, 1.2, 0.0, 2.65, 40.0), ("XL（5.08 mm）", 5.08, 0.254, 1.27, 0.0, 2.57, 50.0))
COLOR = (0.30, 0.34, 0.40)
RIM = 1.2                                            # つばの厚さ
SCREWS = (0.0, 2.9, 3.9, 4.9)                        # 止めねじの下穴（なし・M3・M4・M5。樹脂に直接ねじ込む）


def plan(v):
    p = dict(v)
    _name, pitch, pld, high, _r, _w, _a = BELTS[v["belt"]]
    p["pitch_d"] = v["z"] * pitch / math.pi
    p["out"] = p["pitch_d"] / 2 - pld
    p["deep"] = high + v["play"]
    p["root"] = p["out"] - p["deep"]
    p["face"] = v["wide"] + 1.0                      # ベルトが入る幅
    p["flange"] = p["out"] + max(1.5, high * 1.2)
    p["hub_r"] = max(v["bore"] / 2 + 4.5, min(p["root"], v["bore"] / 2 + 8))
    p["screw"] = SCREWS[v["screw"]] if v["hub"] > 0 else 0.0
    return p


def groove(p):
    """溝1つの片側の点: [(外径からの深さ, 中心からの横の長さ), ...]。外から底へ"""
    _n, _pitch, _pld, high, r, base, angle = BELTS[p["belt"]]
    g = p["play"]
    if r:
        r += g / 2
        c = p["deep"] - r                            # 円の中心の深さ
        side = [(-0.05, r + 0.06), (max(c, 0.0), r)]
        return side + [(c + r * math.sin(math.radians(a)), r * math.cos(math.radians(a))) for a in range(15, 91, 15)]
    k = math.tan(math.radians(angle / 2))
    top = base / 2 + g / 2
    return [(-0.05, top), (p["deep"], top - high * k)]


def outline(p):
    points, side = [], groove(p)
    z, out = p["z"], p["out"]
    for i in range(z):
        c = 2 * math.pi * i / z
        for s, row in ((-1, side), (1, side[::-1])):
            for deep, x in row:
                q = out - max(deep, 0.0)
                a = c + s * math.asin(min(x / q, 1.0))
                if s < 0 or x > 1e-6:
                    points.append((q * math.cos(a), q * math.sin(a)))
        for f in (0.35, 0.65):                       # 歯先の丸み
            w = math.asin(min(side[0][1] / out, 1.0))
            a = c + w + (2 * math.pi / z - 2 * w) * f
            points.append((out * math.cos(a), out * math.sin(a)))
    return points


def build(p, step=None):
    low = RIM if p["rim"] else 0.0
    body = Kit.plate(outline(p), p["face"], low)
    parts = []
    top = low + p["face"]
    if p["rim"]:
        slope = p["flange"] - p["out"]
        parts.append(Part.makeCylinder(p["flange"], RIM))
        if not p["split"]:                                     # 上のつばは、支えなしで印刷できるように 45 度で張り出す
            parts.append(Part.makeCone(p["flange"] - slope, p["flange"], slope, vec(0, 0, top)))
            parts.append(Part.makeCylinder(p["flange"], RIM * 0.5, vec(0, 0, top + slope)))
            top += slope + RIM * 0.5
    if p["hub"] > 0:
        parts.append(Part.makeCylinder(p["hub_r"], p["hub"], vec(0, 0, top)))
    body = Kit.join(body, parts)
    whole = top + p["hub"]
    tools = [Kit.bore_tool(p["bore"], p["kind"], whole + 2, -1)]
    if p["screw"]:
        z = whole - p["hub"] / 2
        tools += [Part.makeCylinder(p["screw"] / 2, p["hub_r"] + 2, vec(0, 0, z), d) for d in (vec(1, 0, 0), vec(0, 1, 0))]
    out = [("TimingPulley", t(f"プーリー（{p['z']} 枚歯）", f"Pulley ({p['z']} teeth)"), Kit.carve(body, tools), COLOR)]
    if step:
        step(70)
    if p["rim"] and p["split"]:
        hole = (p["hub_r"] if p["hub"] > 0 else p["bore"] / 2) + 0.15
        ring = Part.makeCylinder(p["flange"], RIM).cut(Part.makeCylinder(hole, RIM + 2, vec(0, 0, -1)))
        ring.translate(vec(2 * p["flange"] + 6, 0, 0))
        out.append(("TimingPulley_Flange", t("上のつば（あとで接着）", "Upper flange (glue on)"), ring, (0.85, 0.60, 0.25)))
    return out


class TimingPulleyDialog(Kit.KitDialog):
    def __init__(self, parent=None):
        super(TimingPulleyDialog, self).__init__(t("タイミングプーリー作成", "Timing Belt Pulley"), parent)
        self.combo_belt = self.combo(t("ベルトの種類:", "Belt type:"), [b[0] for b in BELTS])
        self.spin_z = self.whole(t("歯数:", "Teeth:"), 20, 10, 200)
        self.spin_wide = self.spin(t("ベルトの幅:", "Belt width:"), 6, 3, 50, 1)
        self.combo_kind = self.combo(t("軸の穴の形:", "Bore shape:"), Kit.bore_names())
        self.spin_bore = self.spin(t("軸の穴:", "Bore:"), 5, 1, 50, 0.5, decimals=2)
        self.spin_hub = self.spin(t("ボス（軸のまわりの出っぱり）の高さ:", "Hub height:"), 7, 0, 30, 1)
        self.combo_screw = self.combo(t("止めねじ（ボスの横から2本）:", "Set screws (two in the hub):"), [t("なし", "None"), "M3", "M4", "M5"], 1)
        self.chk_rim = self.check(t("ベルトが外れないように、つばを付ける", "Add flanges to keep the belt on"), True)
        self.chk_split = self.check(t("上のつばを別の部品にする（あとで接着）", "Make the upper flange a separate part (glue on)"))
        self.spin_play = self.spin(t("溝のすき間:", "Groove clearance:"), 0.1, 0, 0.5, 0.05, decimals=2)
        self.start()

    def values(self):
        return {"belt": self.combo_belt.currentIndex(), "z": self.spin_z.value(), "wide": self.spin_wide.value(), "kind": self.combo_kind.currentIndex(), "bore": self.spin_bore.value(), "hub": self.spin_hub.value(),
                "screw": self.combo_screw.currentIndex(), "rim": self.chk_rim.isChecked(), "split": self.chk_split.isChecked(), "play": self.spin_play.value()}

    def status(self):
        v = self.values()
        self.chk_split.setEnabled(v["rim"])
        self.combo_screw.setEnabled(v["hub"] > 0)
        p = plan(v)
        pitch = BELTS[v["belt"]][1]
        lines = ["<b>" + t(f"外径 {2 * p['out']:.2f} mm・ピッチ円 {p['pitch_d']:.2f} mm", f"Outer dia. {2 * p['out']:.2f} mm, pitch dia. {p['pitch_d']:.2f} mm") + "</b>",
                 t(f"1回転でベルトが進む長さ {v['z'] * pitch:g} mm", f"Belt travel per turn {v['z'] * pitch:g} mm")]
        notes, good = [], True
        need = v["bore"] * (1 / math.sqrt(3) if v["kind"] == 2 else 0.5) + 0.8
        if need > p["root"]:
            notes.append(t(f"軸の穴が大きすぎます。歯底の直径は {2 * p['root']:.1f} mm です。歯数を増やしてください。", f"The bore is too large. The root diameter is {2 * p['root']:.1f} mm. Use more teeth."))
            good = False
        side = groove(p)[0][1]
        if 2 * math.asin(min(side / p["out"], 1.0)) > 2 * math.pi / v["z"] * 0.93:
            notes.append(t("溝のすき間が大きすぎて、歯が残りません。", "The groove clearance leaves no teeth."))
            good = False
        if p["screw"] and v["hub"] < p["screw"] + 2:
            notes.append(t("ボスが低くて、止めねじが入りません。", "The hub is too low for the set screws."))
            good = False
        if v["belt"] == 0:
            notes.append(t("GT2 の歯は細かいので、0.4 mm のノズルなら、ゆっくり、細かい層で印刷してください。", "GT2 teeth are fine. Print slowly with thin layers on a 0.4 mm nozzle."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        ring = outline(p)
        size = p["flange"] if p["rim"] else p["out"]

        def _round(r):
            return [(r * math.cos(i / 36 * math.pi), r * math.sin(i / 36 * math.pi)) for i in range(72)]
        place, _k = Kit.fit(_round(size), width, height)
        if p["rim"]:
            Kit.polygon(painter, place, _round(size), (225, 228, 232))
        Kit.polygon(painter, place, ring, (110, 122, 140))
        Kit.polygon(painter, place, _round(p["bore"] / 2), (255, 255, 255))


class Tool_MakeTimingPulley:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "timing_pulley.png"), "MenuText": "タイミングプーリー作成",
                "ToolTip": "歯付きベルトのプーリーを作ります。GT2・HTD 5M・T2.5・T5・XL のベルトに対応し、歯数を入れると外径が決まります。つば、ボス、止めねじの穴も付けられます"}

    def Activated(self):
        dlg = TimingPulleyDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("タイミングプーリー作成", "Timing Belt Pulley"), "TimingPulley", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeTimingPulley", Tool_MakeTimingPulley())

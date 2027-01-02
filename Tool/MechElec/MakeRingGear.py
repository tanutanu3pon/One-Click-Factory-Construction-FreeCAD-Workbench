# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeRingGear.py
"""内歯車（内側に歯のある輪）と、かみ合う小さな歯車。圧力角 20 度

小さい歯車の歯は、平歯車の道具と同じ計算。内歯の溝は、同じインボリュート曲線で、先と底を入れかえた形
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Tool.MechElec.MakeSpurGears import ANGLE, DEEP, half_teeth, outline

COLORS = ((0.30, 0.62, 0.52), (0.95, 0.62, 0.20))
TIP = 0.75                                           # 内歯の歯先の高さ（モジュールに対する割合）。低めにして、相手の歯元と当たらないようにする


def groove(m, z, backlash, steps=10):
    """内歯の溝の、半分の角度: [(半径, 角度), ...]。歯先（内側）から底（外側）へ"""
    r = m * z / 2
    base = r * math.cos(ANGLE)
    inv = math.tan(ANGLE) - ANGLE
    half = math.pi / (2 * z) + backlash / (2 * r)
    out = []
    for i in range(steps + 1):
        q = r - TIP * m + (TIP + DEEP) * m * i / steps
        a = math.acos(min(base / q, 1.0))
        out.append((q, max(half + inv - (math.tan(a) - a), 0.1 * m / q)))
    return out


def inner_line(m, z, backlash):
    """内歯の輪郭。+x の向きに溝がある"""
    side, points = groove(m, z, backlash), []
    for i in range(z):
        c = 2 * math.pi * i / z
        points += [(q * math.cos(c - a), q * math.sin(c - a)) for q, a in side] + [(q * math.cos(c + a), q * math.sin(c + a)) for q, a in side[::-1]]
    return points


def least(z1):
    """内歯車の歯数の下限。差が小さいと、歯先どうしがぶつかる"""
    return z1 + (12 if z1 < 20 else 10)


def build(v, step=None):
    m, wide, z2 = v["m"], v["wide"], v["z2"]
    R = m * z2 / 2 + DEEP * m + v["rim"]
    inner = inner_line(m, z2, v["backlash"])
    outer = Kit.circle(0, 0, R, max(96, 2 * z2)) if not v["lugs"] else None
    ring = Part.makeCylinder(R, wide)
    if v["lugs"]:                                    # ねじ止めの耳
        d = v["screw"]
        far = R + 0.6 * d
        ears = [Part.makeCylinder(1.35 * d, wide, vec(far * math.cos(a), far * math.sin(a), 0)) for a in (2 * math.pi * i / v["lugs"] for i in range(v["lugs"]))]
        ring = Kit.join(ring, ears)
        ring = Kit.carve(ring, [Part.makeCylinder(d / 2 + 0.2, wide + 2, vec(far * math.cos(a), far * math.sin(a), -1)) for a in (2 * math.pi * i / v["lugs"] for i in range(v["lugs"]))] + [Kit.plate(inner, wide + 2, -1)])
    else:                                            # 切り抜きの計算をしないで、穴のあいた板として作る
        ring = Kit.pierced(outer, [inner], wide)
    out = [("RingGear", t(f"内歯車（{z2} 枚歯）", f"Ring gear ({z2} teeth)"), ring, COLORS[0])]
    if step:
        step(60)
    if v["pair"]:
        z1 = v["z1"]
        gear = Kit.plate(outline(m, z1, v["backlash"]), wide)
        gear = Kit.carve(gear, [Kit.bore_tool(v["bore"], v["kind"], wide + 2, -1)])
        gear.translate(vec(m * (z2 - z1) / 2, 0, 0)) # どちらも +x の向きに、歯と溝がある
        out.append(("RingGear_Pinion", t(f"歯車（{z1} 枚歯）", f"Gear ({z1} teeth)"), gear, COLORS[1]))
    return out


class RingGearDialog(Kit.KitDialog):
    PICTURE = (400, 400)

    def __init__(self, parent=None):
        super(RingGearDialog, self).__init__(t("内歯車作成", "Internal Gear"), parent)
        self.spin_m = self.spin(t("モジュール（歯の大きさ）:", "Module (tooth size):"), 1.5, 0.5, 8, 0.25, "", 2)
        self.spin_z2 = self.whole(t("内歯車の歯数:", "Internal gear teeth:"), 48, 20, 200)
        self.spin_wide = self.spin(t("歯の幅（厚さ）:", "Face width:"), 10, 2, 100, 1)
        self.spin_rim = self.spin(t("輪の厚み（歯の底から外側まで）:", "Rim (tooth root to outside):"), 5, 1, 100, 0.5)
        self.whole_lugs = self.whole(t("ねじ止めの耳の数（0 = なし）:", "Screw lugs (0 = none):"), 0, 0, 12)
        self.spin_screw = self.spin(t("耳のねじの太さ:", "Lug screw size:"), 4, 2, 20, 1)
        self.chk_pair = self.check(t("かみ合う小さな歯車も作る", "Also make the matching gear"), True)
        self.spin_z1 = self.whole(t("小さな歯車の歯数:", "Small gear teeth:"), 18, 10, 180)
        self.combo_kind = self.combo(t("軸の穴の形:", "Bore shape:"), Kit.bore_names())
        self.spin_bore = self.spin(t("軸の穴:", "Shaft hole:"), 5, 1, 60, 0.5, decimals=2)
        self.spin_backlash = self.spin(t("歯のすき間（バックラッシ）:", "Backlash:"), 0.2, 0, 1, 0.05, decimals=2)
        self.start()

    def values(self):
        return {"m": self.spin_m.value(), "z2": self.spin_z2.value(), "wide": self.spin_wide.value(), "rim": self.spin_rim.value(), "lugs": self.whole_lugs.value(), "screw": self.spin_screw.value(), "pair": self.chk_pair.isChecked(), "z1": self.spin_z1.value(), "kind": self.combo_kind.currentIndex(),
                "bore": self.spin_bore.value(), "backlash": min(self.spin_backlash.value(), 0.3 * self.spin_m.value())}

    def status(self):
        v = self.values()
        for box in (self.spin_z1, self.combo_kind, self.spin_bore):
            box.setEnabled(v["pair"])
        self.spin_screw.setEnabled(v["lugs"] > 0)
        m, z2, z1 = v["m"], v["z2"], v["z1"]
        R = m * z2 / 2 + DEEP * m + v["rim"]
        good, notes = True, []
        lines = ["<b>" + t(f"外径 {2 * R:.1f} mm、歯先の内径 {m * (z2 - 2 * TIP):.1f} mm、ピッチ円 {m * z2:g} mm", f"{2 * R:.1f} mm outside, {m * (z2 - 2 * TIP):.1f} mm inside the teeth, pitch circle {m * z2:g} mm") + "</b>"]
        if v["pair"]:
            lines.append(t(f"軸と軸の距離 {m * (z2 - z1) / 2:g} mm、回転の比 1 : {z2 / z1:.3g}（同じ向きに回ります）", f"Center distance {m * (z2 - z1) / 2:g} mm, ratio 1 : {z2 / z1:.3g} (both turn the same way)"))
            if z2 < least(z1):
                notes.append(t(f"歯数の差が小さく、歯がぶつかります。内歯車を {least(z1)} 枚以上にしてください。", f"The tooth counts are too close and would clash. Use {least(z1)} or more internal teeth."))
                good = False
            if v["bore"] / 2 > m * z1 / 2 - DEEP * m - 1:
                notes.append(t("軸の穴が大きすぎます。", "The bore is too large."))
                good = False
        if v["rim"] < 1.5 * m:
            notes.append(t("輪が薄いと、たわんで歯が外れます。モジュールの1.5倍以上がおすすめです。", "A thin rim flexes. At least 1.5 times the module is recommended."))
        notes.append(t("同じモジュールの平歯車（圧力角 20 度）とかみ合います。まわりにくいときは、すき間を増やしてください。", "Meshes with spur gears of the same module (20 degree pressure angle). Increase the backlash if it is stiff."))
        return lines, notes, good

    def paint(self, painter, width, height):
        v = self.values()
        m, z2, z1 = v["m"], v["z2"], v["z1"]
        R = m * z2 / 2 + DEEP * m + v["rim"]
        ear = 1.95 * v["screw"] if v["lugs"] else 0
        place, _k = Kit.fit([(-R - ear, -R - ear), (R + ear, R + ear)], width, height)
        one, two = (tuple(int(255 * c) for c in q) for q in COLORS)
        for i in range(v["lugs"]):
            a, far = 2 * math.pi * i / v["lugs"], R + 0.6 * v["screw"]
            Kit.polygon(painter, place, Kit.circle(far * math.cos(a), far * math.sin(a), 1.35 * v["screw"]), one)
            Kit.polygon(painter, place, Kit.circle(far * math.cos(a), far * math.sin(a), 0.5 * v["screw"], 20), (255, 255, 255))
        Kit.polygon(painter, place, Kit.circle(0, 0, R, 96), one)
        Kit.polygon(painter, place, inner_line(m, z2, v["backlash"]), (255, 255, 255))
        if v["pair"] and z1 < z2:
            x = m * (z2 - z1) / 2
            Kit.polygon(painter, place, [(x + a, b) for a, b in outline(m, z1, v["backlash"])], two)
            Kit.polygon(painter, place, Kit.circle(x, 0, v["bore"] / 2), (255, 255, 255))


class Tool_MakeRingGear:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "ring_gear.png"), "MenuText": "内歯車作成",
                "ToolTip": "輪の内側に歯のある内歯車（リングギア）と、かみ合う小さな歯車を作ります。モジュールと歯数を選べ、ねじ止めの耳も付けられます。平歯車の道具の歯車ともかみ合います"}

    def Activated(self):
        dlg = RingGearDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("内歯車作成", "Internal Gear"), "RingGear", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeRingGear", Tool_MakeRingGear())

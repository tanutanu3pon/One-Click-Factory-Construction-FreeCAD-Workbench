# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeCrownGear.py
"""クラウンギア（冠歯車）。平らな面に歯が立ち、ふつうの平歯車と直角にかみ合う

半径 R の所を切り開くと、平歯車がころがるラック（まっすぐな歯）になる。平歯車の、そこでの「ころがり半径」は q = R × 歯数の比で、
外側ほど大きくなるので、歯の傾き（圧力角）も外側ほど大きい: cos(角度) = 基礎円の半径 / q。歯の厚さは、平歯車の溝の幅と同じ
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Tool.MechElec.MakeSpurGears import ANGLE, DEEP, outline

COLORS = ((0.86, 0.70, 0.30), (0.30, 0.55, 0.82))
CUTS = 6                                             # 歯を、内側から外側へ何か所で計算するか


def plan(v):
    p = dict(v)
    m, z1, z2 = v["m"], v["z1"], v["z2"]
    p["r1"], p["ratio"] = m * z1 / 2, z1 / z2
    p["inner"] = m * z2 / 2                          # ころがり半径がピッチ円と同じになる所から外へ。これより内側は、平歯車の根元を削る
    p["tip"], p["root"] = p["r1"] - m, p["r1"] + DEEP * m                            # 平歯車の軸から、歯先・歯底までの距離
    p["limit"] = limit(p)
    p["outer"] = p["inner"] + min(v["wide"], p["limit"])
    return p


def half_width(p, R, far):
    """半径 R の所で、平歯車の軸から far だけ離れた高さの、歯の厚さの半分"""
    q = R * p["ratio"]
    base = p["r1"] * math.cos(ANGLE)
    a = math.acos(min(base / q, 1.0))
    inv = lambda x: math.tan(x) - x
    tooth = math.pi / (2 * p["z1"]) + inv(ANGLE) - inv(a) - p["backlash"] / (2 * p["r1"])                     # 平歯車の歯の、半分の角度
    space = q * (math.pi / p["z1"] - tooth) - p["backlash"] / 2
    return space + (far - q) * math.tan(a)


def limit(p):
    """歯の幅の上限。外側ほど歯先がとがるので、歯先の厚さが 0.25 モジュール残る所まで"""
    wide = 0.0
    while wide < 20 * p["m"] and 2 * half_width(p, p["inner"] + wide + 0.1 * p["m"], p["tip"]) > 0.25 * p["m"]:
        wide += 0.1 * p["m"]
    return wide


def tooth(p):
    """歯1枚。+x の向きにのびる。平歯車の軸の高さが z = 0、歯は下から立つ"""
    wires = []
    sink = 0.3 * p["m"]                              # 円板に食いこませる分
    for i in range(CUTS + 1):
        R = p["inner"] + (p["outer"] - p["inner"]) * i / CUTS
        a, b = half_width(p, R, p["tip"]), half_width(p, R, p["root"] + sink)
        top, low = -p["tip"], -p["root"] - sink
        ring = [vec(R, s * w, z) for s, w, z in ((-1, b, low), (1, b, low), (1, a, top), (-1, a, top))]
        wires.append(Part.makePolygon(ring + ring[:1]))
    made = Part.makeLoft(wires, True, True)
    if made.Volume < 0:
        made.reverse()
    return made


def build(v, step=None):
    p = plan(v)
    m, z1, z2, disc = v["m"], v["z1"], v["z2"], v["disc"]
    one, top = tooth(p), -p["root"]
    teeth = []
    for i in range(z2):
        s = one.copy()
        s.rotate(vec(0, 0, 0), vec(0, 0, 1), 360.0 * i / z2)
        teeth.append(s)
    body = Part.makeCylinder(p["outer"], disc, vec(0, 0, top - disc))
    hub = v["bore"] / 2 + max(3.0, 1.5 * m)
    if v["hub"] > 0:
        body = Kit.join(body, [Part.makeCylinder(min(hub, p["inner"] - 0.5 * m), v["hub"] + 1, vec(0, 0, top - disc - v["hub"]))])
    body = Kit.carve(body, [Kit.bore_tool(v["bore"], v["kind"], disc + v["hub"] + 2, top - disc - v["hub"] - 1)])
    gear = Kit.join(body, teeth)
    up = disc + v["hub"] - top
    gear.translate(vec(0, 0, up))
    out = [("CrownGear", t(f"クラウンギア（{z2} 枚歯）", f"Crown gear ({z2} teeth)"), gear, COLORS[0])]
    if step:
        step(70)
    if v["pair"]:                                    # 平歯車。軸は x の向き。歯が下を向くので、クラウンギアは溝を +x に向ける
        wide = p["outer"] - p["inner"]
        pinion = Kit.carve(Kit.plate(outline(m, z1, v["backlash"]), wide), [Kit.bore_tool(v["bore1"], v["kind"], wide + 2, -1)])
        pinion.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)                                # 軸 z → x、歯の向き x → -z
        pinion.translate(vec(p["inner"], 0, up))
        gear.rotate(vec(0, 0, 0), vec(0, 0, 1), 180.0 / z2)
        out.append(("CrownGear_Pinion", t(f"歯車（{z1} 枚歯）", f"Gear ({z1} teeth)"), pinion, COLORS[1]))
    return out


class CrownGearDialog(Kit.KitDialog):
    PICTURE = (420, 380)

    def __init__(self, parent=None):
        super(CrownGearDialog, self).__init__(t("クラウンギア作成", "Crown Gear"), parent)
        self.spin_m = self.spin(t("モジュール（歯の大きさ）:", "Module (tooth size):"), 1.5, 0.5, 8, 0.25, "", 2)
        self.spin_z2 = self.whole(t("クラウンギアの歯数:", "Crown gear teeth:"), 40, 20, 160)
        self.spin_z1 = self.whole(t("かみ合う平歯車の歯数:", "Mating spur gear teeth:"), 16, 10, 80)
        self.spin_wide = self.spin(t("歯の幅（内側から外側まで）:", "Tooth width (inside to outside):"), 3.5, 1, 60, 0.5)
        self.spin_disc = self.spin(t("円板の厚さ:", "Disc thickness:"), 4, 1, 50, 0.5)
        self.spin_hub = self.spin(t("ボス（軸のまわりの出っぱり）の高さ:", "Hub height:"), 4, 0, 50, 1)
        self.combo_kind = self.combo(t("軸の穴の形:", "Bore shape:"), Kit.bore_names())
        self.spin_bore = self.spin(t("クラウンギアの軸の穴:", "Crown gear bore:"), 6, 1, 60, 0.5, decimals=2)
        self.chk_pair = self.check(t("かみ合う平歯車も作る", "Also make the mating spur gear"), True)
        self.spin_bore1 = self.spin(t("平歯車の軸の穴:", "Spur gear bore:"), 5, 1, 60, 0.5, decimals=2)
        self.spin_backlash = self.spin(t("歯のすき間（バックラッシ）:", "Backlash:"), 0.2, 0, 1, 0.05, decimals=2)
        self.start()

    def values(self):
        return {"m": self.spin_m.value(), "z1": self.spin_z1.value(), "z2": self.spin_z2.value(), "wide": self.spin_wide.value(), "disc": self.spin_disc.value(), "hub": self.spin_hub.value(), "kind": self.combo_kind.currentIndex(), "bore": self.spin_bore.value(), "pair": self.chk_pair.isChecked(),
                "bore1": self.spin_bore1.value(), "backlash": min(self.spin_backlash.value(), 0.3 * self.spin_m.value())}

    def status(self):
        v = self.values()
        p = plan(v)
        self.spin_bore1.setEnabled(v["pair"])
        good, notes = True, []
        lines = ["<b>" + t(f"外径 {2 * p['outer']:.1f} mm、歯の内側の径 {2 * p['inner']:g} mm、歯の幅 {p['outer'] - p['inner']:.1f} mm", f"{2 * p['outer']:.1f} mm outside, {2 * p['inner']:g} mm inside the teeth, teeth {p['outer'] - p['inner']:.1f} mm wide") + "</b>",
                 t(f"回転の比 1 : {v['z2'] / v['z1']:.3g}、軸の向きは直角。平歯車の軸は、円板の上の面から {p['root']:.2f} mm 上です。", f"Ratio 1 : {v['z2'] / v['z1']:.3g} at a right angle. The spur gear's axis is {p['root']:.2f} mm above the disc.")]
        if v["z2"] < 1.5 * v["z1"]:
            notes.append(t("クラウンギアの歯数を、平歯車の1.5倍以上にしてください。", "Use at least 1.5 times as many teeth on the crown gear."))
            good = False
        if v["bore"] / 2 + 1.5 * v["m"] > p["inner"] or v["pair"] and v["bore1"] / 2 > p["r1"] - DEEP * v["m"] - 1:
            notes.append(t("軸の穴が大きすぎます。", "The bore is too large."))
            good = False
        if p["limit"] < 1.5 * v["m"]:
            notes.append(t("この歯数では、歯の幅が足りません。歯数を増やしてください。", "The teeth would be too narrow. Use more teeth."))
            good = False
        elif v["wide"] > p["limit"] + 1e-6:
            notes.append(t(f"外側の歯先がとがるので、歯の幅を {p['limit']:.1f} mm までにしました。", f"The outer tips become pointed, so the width is limited to {p['limit']:.1f} mm."))
        notes.append(t("かみ合うのは、ここに入れた歯数とモジュールの平歯車だけです。平歯車を前後に動かして、かみ合いを調整できます。", "It meshes only with a spur gear of this module and tooth count. The spur gear can slide along its axis for adjustment."))
        return lines, notes, good

    def paint(self, painter, width, height):
        v = self.values()
        p = plan(v)
        one, two = (tuple(int(255 * c) for c in q) for q in COLORS)
        R, a, z2 = p["outer"], p["inner"], v["z2"]
        place, _k = Kit.fit([(-R, -R), (R, R)], width, height)
        Kit.polygon(painter, place, Kit.circle(0, 0, R, 96), tuple(int(c * 0.8) for c in one))
        shift = math.pi / z2 if v["pair"] else 0
        for i in range(z2):
            c = 2 * math.pi * i / z2 + shift
            ring = [(r, s * half_width(p, r, far) / r) for r, s, far in ((a, -1, p["root"]), (R, -1, p["root"]), (R, 1, p["root"]), (a, 1, p["root"]))]
            Kit.polygon(painter, place, [(r * math.cos(c + f), r * math.sin(c + f)) for r, f in ring], one)
            ring = [(r, s * max(half_width(p, r, far), 0) / r) for r, s, far in ((a, -1, p["tip"]), (R, -1, p["tip"]), (R, 1, p["tip"]), (a, 1, p["tip"]))]
            Kit.polygon(painter, place, [(r * math.cos(c + f), r * math.sin(c + f)) for r, f in ring], tuple(min(255, int(c_ * 1.15)) for c_ in one))
        Kit.polygon(painter, place, Kit.circle(0, 0, v["bore"] / 2), (255, 255, 255))
        if v["pair"]:                                # 平歯車を、上から見た所
            Kit.polygon(painter, place, Kit.box(a, -p["r1"] - v["m"], R, p["r1"] + v["m"]), two)
            for i in range(v["z1"] // 2 + 1):
                y = (p["r1"] + v["m"]) * math.cos(2 * math.pi * i / v["z1"])
                Kit.polyline(painter, place, [(a, y), (R, y)], (24, 50, 84))


class Tool_MakeCrownGear:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "crown_gear.png"), "MenuText": "クラウンギア作成",
                "ToolTip": "平らな面に歯の立ったクラウンギア（冠歯車）と、直角にかみ合う平歯車を作ります。平歯車がころがる動きから、歯の傾きと厚さを場所ごとに計算します"}

    def Activated(self):
        dlg = CrownGearDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("クラウンギア作成", "Crown Gear"), "CrownGear", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeCrownGear", Tool_MakeCrownGear())

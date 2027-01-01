# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeSpurGears.py
"""かみ合う平歯車を2枚（または1枚）作る

歯の形は、ラック（まっすぐな歯）で歯車を削り出すときの計算で求める。歯数が少なくて歯の根元が細くなる分（切下げ）も入るので、
少ない歯数でも相手の歯とぶつからない。圧力角は 20 度。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

ANGLE = math.radians(20)
DEEP = 1.25                                          # ピッチ円から歯底まで（モジュールに対する割合）
COLORS = ((0.25, 0.55, 0.82), (0.95, 0.62, 0.20))


def half_teeth(m, z, backlash, steps=12):
    """歯の半分の角度: [(半径, 角度), ...]。歯底から歯先へ"""
    r = m * z / 2
    low, high, base = r - DEEP * m, r + m, r * math.cos(ANGLE)
    pitch = math.pi / z                              # 歯1枚と溝1つの、半分の角度
    inv = math.tan(ANGLE) - ANGLE
    half = pitch / 2 - backlash / (2 * r)
    # ラックの歯先の角が、歯車の上に描く線。溝の中心から測った角度で、根元をどこまで削るかが決まる
    tip = math.pi * m / 4 - DEEP * m * math.tan(ANGLE) + backlash / 2
    trace = []
    for i in range(400):
        phi = (i / 399.0) * 2.2 * math.sqrt(DEEP * 2 * m / r) + 1e-9
        for s in (1, -1):
            x, y = tip - s * r * phi, r - DEEP * m
            trace.append((math.hypot(x, y), math.atan2(x, y) + s * phi))
    out = []
    for i in range(steps + 1):
        q = low + (high - low) * i / steps
        flank = half + inv - (math.tan(math.acos(base / q)) - math.acos(base / q)) if q > base else half + inv
        cut = max((a for p, a in trace if abs(p - q) < (high - low) / steps and p <= q), default=0.0)
        out.append((q, min(flank, pitch - cut)))
    k = next((i for i, (_q, a) in enumerate(out) if i and a * out[i][0] < 0.08 * m), None)      # とがった歯先は、そこで止める
    return out[:k] if k else out


def outline(m, z, backlash):
    side = half_teeth(m, z, backlash)
    points = []
    for i in range(z):
        c = 2 * math.pi * i / z
        points += [(q * math.cos(c - a), q * math.sin(c - a)) for q, a in side] + [(q * math.cos(c + a), q * math.sin(c + a)) for q, a in side[::-1]]
    return points


def plan(v):
    p = dict(v)
    m = v["m"]
    p["gears"] = [{"z": z, "bore": bore, "root": m * z / 2 - DEEP * m, "tip": half_teeth(m, z, v["backlash"])[-1][0]} for z, bore in ((v["z1"], v["bore1"]), (v["z2"], v["bore2"]))[:2 if v["pair"] else 1]]
    p["far"] = m * (v["z1"] + v["z2"]) / 2
    return p


def gear(p, g):
    wide = p["wide"]
    body = Kit.plate(outline(p["m"], g["z"], p["backlash"]), wide)
    hub = min(g["bore"] / 2 + max(3.0, p["m"] * 1.5), g["root"] - 0.5)
    if p["hub"] > 0:
        body = Kit.join(body, [Part.makeCylinder(hub, wide + p["hub"])])
    tools = [Kit.bore_tool(g["bore"], p["kind"], wide + p["hub"] + 2, -1)]
    ring = g["root"] - 1.5 * p["m"] - 1 - hub - 2    # 軽くする穴が入る幅
    if p["light"] and ring > 5:
        r, at = ring / 2, hub + 2 + ring / 2
        n = max(3, min(8, int(2 * math.pi * at / (2 * r + 4))))
        tools += [Part.makeCylinder(r, wide + 2, vec(at * math.cos(2 * math.pi * i / n), at * math.sin(2 * math.pi * i / n), -1)) for i in range(n)]
    return Kit.carve(body, tools)


def mate(p):
    """2枚目の向き。1枚目の歯が +x を向くので、2枚目は溝を -x へ向ける"""
    z = p["z2"]
    return 180.0 + (180.0 / z)


def build(p, step=None):
    out = []
    for i, g in enumerate(p["gears"]):
        shape = gear(p, g)
        if i:
            shape.rotate(vec(0, 0, 0), vec(0, 0, 1), mate(p))
            shape.translate(vec(p["far"] + p["apart"], 0, 0))
        out.append((f"SpurGear_{i + 1}", t(f"歯車（{g['z']} 枚歯）", f"Gear ({g['z']} teeth)"), shape, COLORS[i]))
        if step:
            step(40 + 40 * i)
    return out


class SpurGearsDialog(Kit.KitDialog):
    PICTURE = (440, 320)

    def __init__(self, parent=None):
        super(SpurGearsDialog, self).__init__(t("平歯車の組作成", "Spur Gear Pair"), parent)
        self.chk_pair = self.check(t("かみ合う2枚を作る（外すと1枚だけ）", "Make a matching pair (off = one gear)"), True)
        self.spin_m = self.spin(t("モジュール（歯の大きさ）:", "Module (tooth size):"), 1.5, 0.5, 8, 0.25, "", 2)
        self.spin_z1 = self.whole(t("1枚目の歯数:", "Teeth, gear 1:"), 16, 8, 150)
        self.spin_z2 = self.whole(t("2枚目の歯数:", "Teeth, gear 2:"), 32, 8, 150)
        self.spin_wide = self.spin(t("歯の幅（厚さ）:", "Face width:"), 8, 2, 60, 1)
        self.spin_hub = self.spin(t("ボス（軸のまわりの出っぱり）の高さ:", "Hub height:"), 0, 0, 30, 1)
        self.combo_kind = self.combo(t("軸の穴の形:", "Bore shape:"), Kit.bore_names())
        self.spin_bore1 = self.spin(t("1枚目の軸の穴:", "Bore, gear 1:"), 5, 1, 60, 0.5, decimals=2)
        self.spin_bore2 = self.spin(t("2枚目の軸の穴:", "Bore, gear 2:"), 8, 1, 60, 0.5, decimals=2)
        self.spin_backlash = self.spin(t("歯のすき間（バックラッシ）:", "Backlash:"), 0.2, 0, 1, 0.05, decimals=2)
        self.spin_apart = self.spin(t("並べるときに離す長さ（0 = かみ合わせて置く）:", "Extra spacing (0 = in mesh):"), 0, 0, 50, 1)
        self.chk_light = self.check(t("軽くする穴をあける", "Add lightening holes"), True)
        self.start()

    def values(self):
        return {"pair": self.chk_pair.isChecked(), "m": self.spin_m.value(), "z1": self.spin_z1.value(), "z2": self.spin_z2.value(), "wide": self.spin_wide.value(), "hub": self.spin_hub.value(),
                "kind": self.combo_kind.currentIndex(), "bore1": self.spin_bore1.value(), "bore2": self.spin_bore2.value(), "backlash": self.spin_backlash.value(), "apart": self.spin_apart.value(),
                "light": self.chk_light.isChecked()}

    def status(self):
        v = self.values()
        for box in (self.spin_z2, self.spin_bore2, self.spin_apart):
            box.setEnabled(v["pair"])
        p = plan(v)
        m, notes, good = v["m"], [], True
        lines = [t(f"{i + 1}枚目: 歯先の直径 {2 * g['tip']:.2f} mm・ピッチ円 {m * g['z']:g} mm", f"Gear {i + 1}: outer dia. {2 * g['tip']:.2f} mm, pitch dia. {m * g['z']:g} mm") for i, g in enumerate(p["gears"])]
        if v["pair"]:
            lines += ["<b>" + t(f"軸と軸の間 {p['far']:g} mm", f"Center distance {p['far']:g} mm") + "</b>", t(f"回る速さの比 {v['z1']} : {v['z2']}（{v['z2'] / v['z1']:.3g}）", f"Ratio {v['z1']} : {v['z2']} ({v['z2'] / v['z1']:.3g})")]
        for i, g in enumerate(p["gears"]):
            need = g["bore"] * (1 / math.sqrt(3) if v["kind"] == 2 else 0.5) + max(1.2, 0.5 * m)
            if need > g["root"]:
                notes.append(t(f"{i + 1}枚目の軸の穴が大きすぎます。歯底の直径は {2 * g['root']:.1f} mm です。", f"The bore of gear {i + 1} is too large. The root diameter is {2 * g['root']:.1f} mm."))
                good = False
        if v["backlash"] > 0.5 * m:
            notes.append(t("すき間が、歯の大きさのわりに大きすぎます。", "The backlash is too large for this tooth size."))
            good = False
        if m < 1:
            notes.append(t("モジュール 1 未満の歯は、0.4 mm のノズルではつぶれやすくなります。", "Teeth below module 1 print poorly with a 0.4 mm nozzle."))
        if v["pair"] and min(v["z1"], v["z2"]) < 12:
            notes.append(t("歯数が 12 より少ないと、根元が細くなり、回り方も少しがたつきます。", "With fewer than 12 teeth the roots get thin and the motion is less smooth."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        rings = [(g, outline(p["m"], g["z"], p["backlash"])) for g in p["gears"]]
        if len(rings) > 1:
            a = math.radians(mate(p))
            c, s = math.cos(a), math.sin(a)
            rings[1] = (rings[1][0], [(x * c - y * s + p["far"], x * s + y * c) for x, y in rings[1][1]])
        place, _k = Kit.fit([q for _g, r in rings for q in r], width, height)
        for i, (g, ring) in enumerate(rings):
            Kit.polygon(painter, place, ring, tuple(int(c * 255) for c in COLORS[i]))
            x = p["far"] * i
            Kit.polygon(painter, place, [(x + g["bore"] / 2 * math.cos(k / 16 * math.pi), g["bore"] / 2 * math.sin(k / 16 * math.pi)) for k in range(32)], (255, 255, 255))


class Tool_MakeSpurGears:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "spur_gears.png"), "MenuText": "平歯車の組作成",
                "ToolTip": "かみ合う平歯車を2枚まとめて作ります。モジュールと歯数を入れると、軸と軸の間の長さと速さの比が出ます。軸の穴は丸・Dカット・六角から選べます"}

    def Activated(self):
        dlg = SpurGearsDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("平歯車の組作成", "Spur Gear Pair"), "SpurGears", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeSpurGears", Tool_MakeSpurGears())

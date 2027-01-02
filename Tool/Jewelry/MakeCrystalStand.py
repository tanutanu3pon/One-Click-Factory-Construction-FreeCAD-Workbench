# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Jewelry/MakeCrystalStand.py
"""水晶玉のスタンド。玉の中心が x = y = 0、机の面が z = 0"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
import Core.RoadKit as Road
from Core.MakeKit import t, vec

ROUND, FEET, SQUARE, CLAW, LOTUS = range(5)
COLORS = ((0.36, 0.22, 0.14), (0.16, 0.15, 0.16), (0.88, 0.72, 0.36), (0.82, 0.83, 0.86), (0.95, 0.94, 0.92))


def plan(v):
    """玉の中心の高さ zc と、受ける円の半径 rc・高さ h"""
    p = dict(v)
    R = p["R"] = v["d"] / 2
    sink = 0.30 if v["d"] >= 30 else 0.4             # 玉が沈む深さ（半径に対する割合）
    rc = p["rc"] = R * math.sqrt(1 - (1 - sink) ** 2)
    lift = {FEET: 0.22 * R + 2, CLAW: 0.25 * R + 3}.get(v["kind"], 0.0)
    p["low"] = 3.0 + (11.0 if v["led"] else 0.0)     # 玉の下に残す厚さ
    p["h"] = lift + p["low"] + sink * R
    p["zc"] = p["h"] + R * (1 - sink)
    p["lift"] = lift
    p["ro"] = {SQUARE: 0.95 * R, LOTUS: 0.80 * R, CLAW: 0.62 * R}.get(v["kind"], 0.90 * R)
    p["ro"] = max(p["ro"], rc + 3)
    return p


def seat(p, low):
    """玉を受ける、丸い台。low から h まで"""
    h, ro, rc, zc = p["h"], p["ro"], p["rc"], p["zc"]
    a = math.degrees(math.atan2(h - zc, rc))
    path = [("line", (0, low)), ("line", (ro, low)), ("line", (ro, low + 0.35 * (h - low)))]
    path += [("curve", [(ro - 0.10 * (ro - rc), low + 0.6 * (h - low)), (ro - 0.55 * (ro - rc), low + 0.85 * (h - low)), (rc + 1.0, h)]), ("line", (rc, h)), Lathe.bend((0, zc), p["R"] + 0.1, a, -90)]
    path[-2] = ("line", ((p["R"] + 0.1) * math.cos(math.radians(a)), zc + (p["R"] + 0.1) * math.sin(math.radians(a))))
    return Lathe.turned(path)


def build(v, step=None):
    p = plan(v)
    R, k, zc, lift = p["R"], v["kind"], p["zc"], p["lift"]
    color, rows = COLORS[v["color"]], []
    ball = Part.makeSphere(R + 0.1, vec(0, 0, zc))
    if k == SQUARE:
        s = 2 * p["ro"]
        body = Kit.slab(-s / 2, -s / 2, s, s, p["h"], 0.08 * s)
        body = Kit.soften(body, [e for e in body.Edges if e.BoundBox.ZMin > p["h"] - 1e-3], 0.12 * p["h"])
        body = Kit.carve(body, [ball])
    elif k == CLAW:                                  # 台から3本の爪が伸びて、玉を下から支える
        d = max(3.0, 0.12 * R)
        base = Lathe.turned([("line", q) for q in ((0, 0), (p["ro"] + 0.25 * R, 0), (p["ro"] + 0.25 * R, 2.5), (p["ro"] * 0.5, lift), (0, lift))])
        arms = []
        far = R + 0.1 + d / 2
        zb = lift * 0.55
        for n in range(3):
            path = [(p["ro"] * 0.5, zb)] + [(far * math.sin(q), zc - far * math.cos(q)) for q in (math.radians(a) for a in (38, 48, 58, 68, 78))]
            arm = Road.rod([(x, 0, z) for x, z in path], d)
            tip = Part.makeSphere(d * 0.75, vec(path[-1][0] + d * 0.3, 0, path[-1][1]))
            arm = Kit.join(arm, [tip])
            arm.rotate(vec(0, 0, 0), vec(0, 0, 1), 120 * n + 90)
            arms.append(arm)
        body = Kit.carve(Kit.join(base, arms), [ball])
    else:
        body = seat(p, lift)
        if k == FEET:                                # 丸い足を3つ
            r = lift * 0.62 + 1.5
            body = Kit.join(body, [Part.makeSphere(r, vec((p["ro"] - r * 0.8) * math.cos(a), (p["ro"] - r * 0.8) * math.sin(a), r)) for a in (math.pi / 2 + 2 * math.pi / 3 * i for i in range(3))])
            body = Kit.carve(body, [Part.makeBox(4 * R, 4 * R, 2 * R, vec(-2 * R, -2 * R, -2 * R))])
        if k == LOTUS:                               # 花びら
            long_, wide = 0.95 * R, 0.62 * R
            leaf = [(0, -0.28 * wide), (0.35 * long_, -0.5 * wide), (0.7 * long_, -0.38 * wide), (long_, 0), (0.7 * long_, 0.38 * wide), (0.35 * long_, 0.5 * wide), (0, 0.28 * wide)]
            petals = []
            for ring, (tilt, turn, start) in enumerate(((-28, 0, 0.55), (-50, 22.5, 0.62))):
                for n in range(8):
                    one = Kit.plate(leaf, max(2.0, 0.05 * R))
                    one.rotate(vec(0, 0, 0), vec(0, 1, 0), tilt)
                    one.translate(vec(p["ro"] * start + 0.1 * R, 0, 0.3))
                    one.rotate(vec(0, 0, 0), vec(0, 0, 1), 45 * n + turn)
                    petals.append(one)
            body = Kit.carve(Kit.join(body, petals), [ball])
    if v["led"]:                                     # 下から光を当てる穴と、ライトの入るくぼみ
        r = min(v["led_d"] / 2, p["ro"] - 3)
        body = Kit.carve(body, [Part.makeCylinder(min(0.35 * R, r), zc, vec(0, 0, -1)), Part.makeCylinder(r, 11 + lift, vec(0, 0, -1)), Part.makeBox(4 * R, 4, 5, vec(0, -2, -1))])
    rows.append(("Crystal_Stand", t("水晶玉の台", "Ball stand"), body, color))
    if v["show"]:
        rows.append(("Crystal_Ball", t("水晶玉（見本）", "Crystal ball (for display)"), Part.makeSphere(R, vec(0, 0, zc)), (0.80, 0.90, 0.98), 65))
    return rows


class CrystalStandDialog(Kit.KitDialog):
    PICTURE = (360, 340)

    def __init__(self, parent=None):
        super(CrystalStandDialog, self).__init__(t("水晶玉のスタンド作成", "Crystal Ball Stand"), parent)
        self.combo_kind = self.combo(t("台の形:", "Stand type:"), [t("丸い台", "Round"), t("丸い台（3つの足）", "Round with three feet"), t("四角い台", "Square"), t("3本の爪", "Three claws"), t("ハスの花", "Lotus flower")])
        self.spin_d = self.spin(t("玉の直径:", "Ball diameter:"), 60, 15, 200, 5)
        self.combo_color = self.combo(t("色:", "Color:"), [t("こげ茶（木の色）", "Dark wood"), t("黒", "Black"), t("金色", "Gold"), t("銀色", "Silver"), t("白", "White")])
        self.chk_led = self.check(t("下から光を当てる穴をあける（LED）", "Add a hole for an LED below"))
        self.spin_led = self.spin(t("ライトの直径:", "Light diameter:"), 30, 8, 100, 1)
        self.chk_show = self.check(t("玉も作る（見本）", "Also make the ball (for display)"), True)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "d": self.spin_d.value(), "color": self.combo_color.currentIndex(), "led": self.chk_led.isChecked() and self.combo_kind.currentIndex() != CLAW, "led_d": self.spin_led.value(), "show": self.chk_show.isChecked()}

    def status(self):
        v = self.values()
        self.chk_led.setEnabled(v["kind"] != CLAW)
        self.spin_led.setEnabled(v["led"])
        p = plan(v)
        mass = math.pi / 6 * v["d"] ** 3 * 2.65e-3
        lines = ["<b>" + t(f"台の幅 {2 * p['ro']:.0f} mm、玉の上まで {p['zc'] + p['R']:.0f} mm", f"Stand {2 * p['ro']:.0f} mm wide, {p['zc'] + p['R']:.0f} mm to the top of the ball") + "</b>", t(f"水晶の玉なら、約 {mass:.0f} g です。", f"A quartz ball this size weighs about {mass:.0f} g.")]
        notes = ["<b>" + t("火事に注意: 透明な玉は、日光をレンズのように集めて、物を燃やすことがあります。日の当たる所に置かず、使わないときは布をかけてください。", "Fire risk: a clear ball can focus sunlight like a lens and set things on fire. Keep it out of the sun and cover it when not in use.") + "</b>"]
        if v["led"] and v["led_d"] / 2 > p["ro"] - 3:
            notes.append(t("ライトが台より大きいので、くぼみを小さくして作ります。", "The light is larger than the stand, so the recess is made smaller."))
        if mass > 1500 and v["kind"] in (CLAW, FEET):
            notes.append(t("重い玉なので、丸い台か四角い台のほうが安心です。", "The ball is heavy. A round or square stand is safer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        p = plan(v)
        R, zc, ro, h, k = p["R"], p["zc"], p["ro"], p["h"], v["kind"]
        tone = tuple(int(255 * c) for c in COLORS[v["color"]])
        wide = max(R, ro + (0.9 * R if k == LOTUS else 0.3 * R))
        place, _k = Kit.fit([(-wide, 0), (wide, zc + R)], width, height)
        if k == LOTUS:
            for a, s in ((28, 1.05), (50, 1.0)):
                for q in (-1, 1):
                    x, c, n = ro * 0.65, math.cos(math.radians(a)), math.sin(math.radians(a))
                    Kit.polygon(painter, place, [(q * x, 0), (q * (x + 0.95 * R * s * c), 0.95 * R * s * n), (q * (x + 0.5 * R * s * c - 3), 0.5 * R * s * n + 0.12 * R)], tuple(min(255, int(c_ * 1.15)) for c_ in tone))
        Kit.polygon(painter, place, Kit.circle(0, zc, R, 72), (212, 232, 248), (120, 160, 200))
        Kit.polygon(painter, place, Kit.circle(-0.32 * R, zc + 0.36 * R, 0.16 * R, 24), (248, 252, 255), None)
        if k == CLAW:
            d = max(3.0, 0.12 * R)
            Kit.polygon(painter, place, [(-ro - 0.25 * R, 0), (ro + 0.25 * R, 0), (ro + 0.25 * R, 2.5), (ro * 0.5, p["lift"]), (-ro * 0.5, p["lift"]), (-ro - 0.25 * R, 2.5)], tone)
            for q in (-1, 1):
                Kit.polyline(painter, place, [(q * ro * 0.5, p["lift"] * 0.55)] + [(q * (R + d / 2) * math.sin(a), zc - (R + d / 2) * math.cos(a)) for a in (math.radians(b) for b in range(38, 80, 5))], tone, 6)
        else:
            low = p["lift"]
            x = p["rc"] + 1 if k != SQUARE else ro
            Kit.polygon(painter, place, [(-ro, low), (ro, low), (ro, low + 0.4 * (h - low)), (x, h), (-x, h), (-ro, low + 0.4 * (h - low))], tone)
            if k == FEET:
                r = low * 0.62 + 1.5
                for q in (-1, 1):
                    Kit.polygon(painter, place, Kit.circle(q * (ro - r), r, r, 24), tone)


class Tool_MakeCrystalStand:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "crystal_stand.png"), "MenuText": "水晶玉のスタンド作成",
                "ToolTip": "水晶玉をのせる台を作ります。丸い台・足つき・四角い台・3本の爪・ハスの花の5種類。玉の直径に合わせてくぼみを作り、下から光を当てる穴もあけられます"}

    def Activated(self):
        dlg = CrystalStandDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("水晶玉のスタンド作成", "Crystal Ball Stand"), "CrystalStand", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeCrystalStand", Tool_MakeCrystalStand())

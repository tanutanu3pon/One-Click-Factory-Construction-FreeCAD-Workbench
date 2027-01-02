# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Stationery/MakeTapeStand.py
"""セロハンテープの台。大巻き（芯 76 mm）と小巻き（芯 25 mm）。机の面が z = 0、テープの出る向きが +x、幅が y"""
import math

import FreeCADGui
import Part

import Core.Charm as Charm
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

BIG, SMALL, OWN = range(3)
#   芯の内径, 巻きの外径, 軸の太さ, 底の高さ, 前の長さ
ROLLS = ((76.0, 100.0, 9.0, 20.0, 32.0), (25.0, 50.0, 6.0, 12.0, 22.0))
COLORS = ((0.25, 0.45, 0.75), (0.90, 0.90, 0.88), (0.20, 0.20, 0.22), (0.92, 0.45, 0.45), (0.45, 0.70, 0.50))


def plan(v):
    p = dict(v)
    k = v["kind"]
    if k == OWN:
        big = v["core"] > 50
        p.update(pin=9.0 if big else 6.0, base=20.0 if big else 12.0, front=32.0 if big else 22.0)
    else:
        p["core"], p["roll"], p["pin"], p["base"], p["front"] = ROLLS[k]
    R = p["roll"] / 2
    p["in"] = v["tape"] + 2.0                        # 壁と壁の間
    p["W"] = p["in"] + 2 * v["wall"]
    p["zc"] = p["base"] + R + 4                      # 軸の高さ
    p["x0"], p["x1"] = -R - 6, R + p["front"]
    p["cut"] = max(p["base"] + 0.55 * R, p["base"] + 12)                                       # 刃の高さ
    return p


def teeth(wide, pitch=1.6, out=2.6):
    """刃の上から見た形（y は幅、x は前へ）"""
    n = max(4, int(round(wide / pitch)))
    ring = [(0.0, -wide / 2)]
    for i in range(n):
        ring += [(out, -wide / 2 + wide * (i + 0.5) / n), (0.0, -wide / 2 + wide * (i + 1) / n)]
    return ring + [(-6.0, wide / 2), (-6.0, -wide / 2)]


def build(v, step=None):
    p = plan(v)
    W, w, zc, base, pin = p["W"], v["wall"], p["zc"], p["base"], p["pin"] + 0.6
    body = Part.makeBox(p["x1"] - p["x0"], W, base, vec(p["x0"], -W / 2, 0))
    top = zc + pin / 2 + 5
    half = 0.42 * p["roll"]
    sides = []
    for s in (-1, 1):                                # 軸をのせる三角の壁。上の切りこみに軸を落とし込む
        ring = [vec(x, 0, z) for x, z in ((-half, 1), (half, 1), (pin / 2 + 6, top), (-pin / 2 - 6, top))]
        one = Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, w, 0))
        one.translate(vec(0, W / 2 - w if s > 0 else -W / 2, 0))
        sides.append(one)
    cx = p["x1"] - 9                                 # テープを受ける前の柱と刃
    arm = Part.makeBox(9, W, p["cut"], vec(cx, -W / 2, 0))
    lip = Kit.plate([(x + p["x1"], y) for x, y in teeth(v["tape"] + 1)], 1.6, p["cut"] - 1.6)
    body = Kit.join(body, sides + [arm, lip])
    cuts = [Part.makeCylinder(pin / 2, W + 2, vec(0, -W / 2 - 1, zc), vec(0, 1, 0)), Part.makeBox(pin, W + 2, top, vec(-pin / 2, -W / 2 - 1, zc))]
    rows = []
    if v["weight"]:                                  # 底のくぼみに、砂や硬貨を入れて重くする
        m = 3.0
        L, B = p["x1"] - p["x0"] - 2 * m, W - 2 * m
        cuts += [Part.makeBox(L - 4, B - 4, base - 3 + 1, vec(p["x0"] + m + 2, -B / 2 + 2, -1)), Part.makeBox(L, B, 3, vec(p["x0"] + m, -B / 2, -1))]
        lid = Part.makeBox(L - 0.5, B - 0.5, 1.9, vec(p["x0"] + m + 0.25, -B / 2 + 0.25, 0))
        rows.append(("Tape_Lid", t("底のふた", "Bottom lid"), lid, (0.55, 0.55, 0.57)))
    body = Kit.carve(body, cuts)
    hub_r = (p["core"] - 0.8) / 2
    wide = v["tape"]
    hole = [] if hub_r < 16 else [("round", hub_r * 0.62 * math.cos(a), hub_r * 0.62 * math.sin(a), hub_r * 0.22) for a in (math.pi / 3 * i for i in range(6))]
    wheel = Charm.flat(("round", 0, 0, hub_r), hole, wide, -wide / 2)
    wheel = Kit.join(wheel, [Part.makeCylinder(p["pin"] / 2, W, vec(0, 0, -W / 2))])
    wheel.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
    wheel.translate(vec(0, 0, zc))
    rows = [("Tape_Stand", t("テープ台", "Tape stand"), body, COLORS[v["color"]]), ("Tape_Hub", t("テープをはめる輪", "Tape hub"), wheel, (0.93, 0.93, 0.92))] + rows
    if v["show"]:
        roll = Part.makeCylinder(p["roll"] / 2, wide - 0.5, vec(0, -wide / 2 + 0.25, zc), vec(0, 1, 0)).cut(Part.makeCylinder(p["core"] / 2, wide + 2, vec(0, -wide / 2 - 1, zc), vec(0, 1, 0)))
        rows.append(("Tape_Roll", t("テープ（見本）", "Tape (for display)"), roll, (0.95, 0.90, 0.70), 40))
    return rows


class TapeStandDialog(Kit.KitDialog):
    PICTURE = (400, 320)

    def __init__(self, parent=None):
        super(TapeStandDialog, self).__init__(t("セロハンテープ台作成", "Tape Dispenser"), parent)
        self.combo_kind = self.combo(t("テープの大きさ:", "Tape size:"), [t("大巻き（芯 76 mm）", "Large roll (76 mm core)"), t("小巻き（芯 25 mm）", "Small roll (25 mm core)"), t("自分で測る", "Enter the sizes")])
        self.spin_tape = self.spin(t("テープの幅:", "Tape width:"), 15, 8, 60, 1)
        self.spin_core = self.spin(t("芯の内径:", "Core inner diameter:"), 76, 15, 110, 1)
        self.spin_roll = self.spin(t("巻きの外径:", "Roll outer diameter:"), 100, 25, 180, 1)
        self.spin_wall = self.spin(t("横の壁の厚さ:", "Side wall thickness:"), 4, 2, 10, 0.5)
        self.chk_weight = self.check(t("底に重りを入れる部屋とふたを作る", "Add a weight chamber and lid"), True)
        self.combo_color = self.combo(t("色:", "Color:"), [t("青", "Blue"), t("白", "White"), t("黒", "Black"), t("ピンク", "Pink"), t("緑", "Green")])
        self.chk_show = self.check(t("テープも作る（見本）", "Also make the tape (for display)"), True)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "tape": self.spin_tape.value(), "core": self.spin_core.value(), "roll": self.spin_roll.value(), "wall": self.spin_wall.value(), "weight": self.chk_weight.isChecked(), "color": self.combo_color.currentIndex(), "show": self.chk_show.isChecked()}

    def status(self):
        v = self.values()
        for box in (self.spin_core, self.spin_roll):
            box.setEnabled(v["kind"] == OWN)
        if v["kind"] == OWN and v["roll"] < v["core"] + 4:
            return [], [t("巻きの外径を、芯の内径より大きくしてください。", "The roll must be larger than its core.")], False
        p = plan(v)
        lines = ["<b>" + t(f"長さ {p['x1'] - p['x0'] + 2.6:.0f} × 幅 {p['W']:.0f} × 高さ {p['zc'] + p['roll'] / 2:.0f} mm（テープ込み）", f"{p['x1'] - p['x0'] + 2.6:.0f} x {p['W']:.0f} x {p['zc'] + p['roll'] / 2:.0f} mm with tape") + "</b>",
                 t(f"輪の外径は {p['core'] - 0.8:.1f} mm。芯にはめて、上から台に落とし込みます。", f"The hub is {p['core'] - 0.8:.1f} mm wide. Push it into the core and drop it into the stand.")]
        notes = [t("樹脂の刃は切れ味が弱く、すり減ります。よく切りたいときは、市販の刃を貼り付けてください。", "Plastic teeth are weak and wear out. Glue on a metal blade for a clean cut."), t("刃で指を切らないように気をつけてください。", "Mind your fingers on the teeth.")]
        if v["weight"]:
            space = (p["x1"] - p["x0"] - 10) * (p["W"] - 10) * (p["base"] - 5) / 1000
            lines.append(t(f"重りの部屋は約 {space:.0f} cm³。砂なら約 {space * 1.6:.0f} g 入ります。", f"The chamber holds about {space:.0f} cm³, or {space * 1.6:.0f} g of sand."))
            if space * 1.6 < 120:
                notes.append(t("軽いので、裏にすべり止めを貼ってください。", "It is light. Add a non-slip pad underneath."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        p = plan(v)
        R, zc, tone = p["roll"] / 2, p["zc"], tuple(int(255 * c) for c in COLORS[v["color"]])
        place, _k = Kit.fit([(p["x0"] - 5, 0), (p["x1"] + 8, zc + R + 4)], width, height)
        Kit.polygon(painter, place, Kit.circle(0, zc, R, 60), (243, 232, 184))
        Kit.polygon(painter, place, Kit.circle(0, zc, p["core"] / 2, 60), (238, 238, 236))
        Kit.polygon(painter, place, Kit.box(p["x0"], 0, p["x1"], p["base"]), tone)
        Kit.polygon(painter, place, Kit.box(p["x1"] - 9, 0, p["x1"], p["cut"]), tone)
        half, pin = 0.42 * p["roll"], p["pin"] / 2
        Kit.polygon(painter, place, [(-half, p["base"]), (half, p["base"]), (pin + 6, zc + pin + 5), (pin, zc + pin + 5), (pin, zc), (-pin, zc), (-pin, zc + pin + 5), (-pin - 6, zc + pin + 5)], tone)
        Kit.polygon(painter, place, Kit.circle(0, zc, pin, 20), (210, 210, 208))
        Kit.polygon(painter, place, [(p["x1"], p["cut"]), (p["x1"] + 2.6, p["cut"] - 0.8), (p["x1"], p["cut"] - 1.6)], (90, 95, 102))
        a = math.atan2(p["cut"] - zc, p["x1"]) + math.acos(min(1, R / math.hypot(p["x1"], p["cut"] - zc)))
        Kit.polyline(painter, place, [(R * math.cos(a), zc + R * math.sin(a)), (p["x1"] + 2, p["cut"] + 0.4)], (214, 190, 110), 2)


class Tool_MakeTapeStand:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "tape_stand.png"), "MenuText": "セロハンテープ台作成",
                "ToolTip": "セロハンテープの台を作ります。大巻き（芯 76 mm）と小巻き（芯 25 mm）の2種類のほか、測った寸法でも作れます。芯にはめる輪、切る刃、底の重りの部屋が付きます"}

    def Activated(self):
        dlg = TapeStandDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("セロハンテープ台作成", "Tape Dispenser"), "TapeStand", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeTapeStand", Tool_MakeTapeStand())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeGeneva.py
"""ゼネバ機構を作る。回し続けると、相手の車が 1 こまずつ回っては止まる

溝の数 n と、軸と軸の間 c から、ピンの回る半径 = c・sin(180°/n)、車の半径 = c・cos(180°/n) になる。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.30, 0.55, 0.80), (0.90, 0.55, 0.20), (0.50, 0.55, 0.62))
FLOOR = 4.0                                          # 土台の厚さ
PLATE = 4.0                                          # 回す側の、下の円板の厚さ
LIFT = 0.6                                           # 部品の間の、上下のすき間


def plan(v):
    p = dict(v)
    half, c, play = math.pi / v["n"], v["far"], v["play"]
    p["half"] = half
    p["crank"] = c * math.sin(half)
    p["wheel"] = c * math.cos(half)
    pin = p["pin_r"] = v["pin"] / 2
    p["slot"] = c - p["crank"] - pin - 2 * play      # 溝の底の、車の中心からの長さ
    p["lock"] = p["crank"] - pin - max(1.6, 0.06 * c)                                # 車を止めておく円板の半径
    p["disc"] = p["crank"] + pin + 2.0               # 下の円板の半径
    p["pass"] = p["wheel"] + 2 * play + 0.012 * c    # 車の歯先が通れるように、円板を丸く空ける半径
    p["thin"] = p["crank"] - pin - play - (p["lock"] + play)                         # 溝と、くぼみの間に残る、歯先の幅
    return p


def spot(r, a):
    return vec(r * math.cos(a), r * math.sin(a), 0)


def driven(p):
    """止まりながら回る車。中心が原点で、くぼみのひとつが -x を向く"""
    wide, play, n = p["wide"], p["play"], p["n"]
    body = Part.makeCylinder(p["wheel"], wide)
    tools = []
    for i in range(n):
        a = math.pi + 2 * p["half"] * i
        at = spot(p["far"], a)
        tools.append(Part.makeCylinder(p["lock"] + play, wide + 2, vec(at.x, at.y, -1)))
        b = math.degrees(a + p["half"])
        w = p["pin_r"] + play
        slot = Part.makeBox(p["wheel"] - p["slot"] + 2, 2 * w, wide + 2, vec(p["slot"] + w - 0.0, -w, -1)).fuse(Part.makeCylinder(w, wide + 2, vec(p["slot"] + w, 0, -1)))
        slot.rotate(vec(0, 0, 0), vec(0, 0, 1), b)
        tools.append(slot)
    tools.append(Kit.bore_tool(p["bore"] + (2 * play if p["base"] else 0), 0 if p["base"] else p["kind"], wide + 2, -1))
    return Kit.carve(body, tools)


def driver(p, a):
    """ピンの付いた、回す側。a はピンの向き。中心が原点"""
    wide, play = p["wide"], p["play"]
    low = PLATE + LIFT
    moon = Part.makeCylinder(p["lock"], wide + LIFT + 0.5, vec(0, 0, PLATE - 0.5))
    at = spot(p["far"], a)
    moon = moon.cut(Part.makeCylinder(p["pass"], wide + 4, vec(at.x, at.y, PLATE - 1)))      # 車の歯先が通る所を空ける
    at = spot(p["crank"], a)
    parts = [moon, Part.makeCylinder(p["pin_r"], low + wide, vec(at.x, at.y, 0))]
    top = low + wide
    if p["base"]:                                    # 手で回すためのつまみ
        r = min(4.0, (p["lock"] - p["bore"] / 2) / 2 - 1.5)
        at = spot(-(p["lock"] - r - 0.5), a)
        if r >= 2:
            parts.append(Part.makeCylinder(r, 14, vec(at.x, at.y, top - 0.5)))
    body = Kit.join(Part.makeCylinder(p["disc"], PLATE), parts)
    return Kit.carve(body, [Kit.bore_tool(p["bore"] + (2 * play if p["base"] else 0), 0 if p["base"] else p["kind"], top + 2, -1)])


def stand(p):
    c, r, hole = p["far"], p["bore"] / 2, 1.25
    edge = max(r + 6, 10.0)
    body = Kit.slab(-edge, -edge, c + 2 * edge, 2 * edge, FLOOR, edge * 0.6)
    top = FLOOR + 2 * LIFT + PLATE + p["wide"]
    parts = [Part.makeCylinder(r + 2, FLOOR + LIFT), Part.makeCylinder(r, top + 0.6), Part.makeCylinder(r + 2, FLOOR + 2 * LIFT + PLATE, vec(c, 0, 0)), Part.makeCylinder(r, top + 0.6, vec(c, 0, 0))]
    body = Kit.join(body, parts)
    if r < hole + 1.2:
        return body
    return Kit.carve(body, [Part.makeCylinder(hole, 12, vec(x, 0, top + 0.6 - 10)) for x in (0, c)])      # 抜け止めの M3 ねじの下穴


def build(p, step=None):
    a = math.pi                                      # 止まっているときの向き（ピンは車の反対側）
    first, second = driver(p, a), driven(p)
    if step:
        step(60)
    out = [("Geneva_Driver", t("回す側（ピン付き）", "Driver (with pin)"), first, COLORS[0]), ("Geneva_Wheel", t(f"止まりながら回る車（{p['n']} 等分）", f"Geneva wheel ({p['n']} stops)"), second, COLORS[1])]
    if p["base"]:
        out.append(("Geneva_Base", t("土台", "Base plate"), stand(p), COLORS[2]))
    up = FLOOR + LIFT if p["base"] else 0.0
    if p["set"]:
        first.translate(vec(0, 0, up))
        second.translate(vec(p["far"], 0, up + PLATE + LIFT))
    else:
        second.translate(vec(p["disc"] + p["wheel"] + 5, 0, 0))
        if p["base"]:
            out[2][2].translate(vec(0, max(p["disc"], p["wheel"]) + max(p["bore"] / 2 + 6, 10.0) + 5, 0))
    return out


def outlines(p):
    """絵のための輪郭: (車, 回す側の円板, 止める円板, ピン)"""
    play, n, c = p["play"], p["n"], p["far"]
    w, lock = p["pin_r"] + play, p["lock"] + play
    points = []
    for i in range(n):
        a = math.pi + 2 * p["half"] * i
        side = math.acos(max(-1.0, min(1.0, (c * c + p["wheel"] ** 2 - lock ** 2) / (2 * c * p["wheel"]))))
        reach = math.asin(max(-1.0, min(1.0, p["wheel"] * math.sin(side) / lock)))
        for k in range(25):                          # くぼみ
            b = a + math.pi + reach - 2 * reach * k / 24
            points.append((c * math.cos(a) + lock * math.cos(b), c * math.sin(a) + lock * math.sin(b)))
        b = a + p["half"]
        u, s = (math.cos(b), math.sin(b)), (-math.sin(b), math.cos(b))
        rim = math.sqrt(max(p["wheel"] ** 2 - w * w, 0))
        row = [(rim, -w)] + [(p["slot"] + w - w * math.sin(q * math.pi / 6), -w * math.cos(q * math.pi / 6)) for q in range(7)] + [(rim, w)]
        points += [(x * u[0] + y * s[0], x * u[1] + y * s[1]) for x, y in row]
    full = [(math.cos(i * math.pi / 36), math.sin(i * math.pi / 36)) for i in range(72)]
    moon = [(p["lock"] * x, p["lock"] * y) for x, y in full]
    return [(x + c, y) for x, y in points], [(p["disc"] * x, p["disc"] * y) for x, y in full], moon, [(-p["crank"] + p["pin_r"] * x, p["pin_r"] * y) for x, y in full]


class GenevaDialog(Kit.KitDialog):
    PICTURE = (460, 320)

    def __init__(self, parent=None):
        super(GenevaDialog, self).__init__(t("ゼネバ機構作成", "Geneva Drive"), parent)
        self.spin_n = self.whole(t("何等分で止めるか（溝の数）:", "Stops per turn (slots):"), 6, 4, 12)
        self.spin_far = self.spin(t("軸と軸の間:", "Center distance:"), 50, 25, 200, 1)
        self.spin_pin = self.spin(t("ピンの太さ:", "Pin diameter:"), 6, 3, 20, 0.5)
        self.spin_wide = self.spin(t("車の厚さ:", "Wheel thickness:"), 6, 3, 30, 1)
        self.chk_base = self.check(t("土台とつまみも作る（手で回せる）", "Make a base and knob (hand-cranked)"), True)
        self.combo_kind = self.combo(t("軸の穴の形:", "Bore shape:"), Kit.bore_names())
        self.spin_bore = self.spin(t("軸の太さ:", "Shaft diameter:"), 6, 3, 30, 0.5, decimals=2)
        self.spin_play = self.spin(t("すき間:", "Clearance:"), 0.25, 0.1, 0.6, 0.05, decimals=2)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"n": self.spin_n.value(), "far": self.spin_far.value(), "pin": self.spin_pin.value(), "wide": self.spin_wide.value(), "base": self.chk_base.isChecked(), "kind": self.combo_kind.currentIndex(),
                "bore": self.spin_bore.value(), "play": self.spin_play.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        self.combo_kind.setEnabled(not v["base"])
        p = plan(v)
        move = 180 - 360 / v["n"]
        lines = ["<b>" + t(f"1回転ごとに {360 / v['n']:g}° 進みます。", f"Each turn advances it by {360 / v['n']:g}°.") + "</b>",
                 t(f"1回転のうち、{move:.0f}° の間だけ動き、残りの {360 - move:.0f}° は止まっています。", f"Of each turn it moves during {move:.0f}° and rests for {360 - move:.0f}°."),
                 t(f"車の直径 {2 * p['wheel']:.1f} mm・回す側の直径 {2 * p['disc']:.1f} mm", f"Wheel dia. {2 * p['wheel']:.1f} mm, driver dia. {2 * p['disc']:.1f} mm")]
        notes, good = [], True
        shaft = v["bore"] * (1 / math.sqrt(3) if v["kind"] == 2 and not v["base"] else 0.5) + v["play"]
        if p["lock"] < shaft + 2 or p["slot"] < shaft + 1.5:
            notes.append(t("軸かピンが太すぎます。細くするか、軸と軸の間を広げてください。", "The shaft or pin is too thick. Make it thinner or increase the center distance."))
            good = False
        elif p["disc"] + 0.5 > v["far"] - shaft - 2:
            notes.append(t("回す側の円板が、相手の軸に当たります。軸と軸の間を広げてください。", "The driver disc hits the other shaft. Increase the center distance."))
            good = False
        notes.append(t("動き始めと終わりは、ゆっくりです。速く回すと、ピンに強い力がかかります。", "It starts and stops gently, but high speed puts heavy loads on the pin."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        wheel, disc, moon, pin = outlines(p)
        place, _k = Kit.fit([(-p["disc"], -p["wheel"]), (p["far"] + p["wheel"], p["wheel"]), (0, p["disc"]), (0, -p["disc"])], width, height)
        blue, orange = tuple(int(c * 255) for c in COLORS[0]), tuple(int(c * 255) for c in COLORS[1])
        Kit.polygon(painter, place, disc, (190, 210, 232))
        Kit.polygon(painter, place, wheel, orange)
        Kit.polygon(painter, place, moon, blue)
        Kit.polygon(painter, place, pin, blue)
        r = p["bore"] / 2
        for x in (0.0, p["far"]):
            Kit.polygon(painter, place, [(x + r * math.cos(i * math.pi / 16), r * math.sin(i * math.pi / 16)) for i in range(32)], (255, 255, 255))


class Tool_MakeGeneva:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "geneva.png"), "MenuText": "ゼネバ機構作成",
                "ToolTip": "回し続けると、相手の車が決まった角度ずつ回っては止まる機構を作ります。4～12 等分から選べ、手で回せる土台とつまみも付けられます"}

    def Activated(self):
        dlg = GenevaDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ゼネバ機構作成", "Geneva Drive"), "Geneva", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeGeneva", Tool_MakeGeneva())

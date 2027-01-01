# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakeBottleShower.py
"""ペットボトルに付けて、じょうろにするシャワーの口を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.96, 0.74, 0.30)


def plan(v):
    p = dict(v)
    p["r"] = v["head"] / 2
    p["cap"] = (v["neck"] + v["play"]) / 2 + 2.6
    p["slope"] = max(6.0, abs(p["r"] - p["cap"]) + 1.0)                                  # 45 度より急にして、支えなしで印刷する
    return p


def spots(p):
    """穴の位置。中心から輪のように並べる"""
    far, out = p["r"] - 4.0, [(0.0, 0.0)]
    rings = max(1, int(round(math.sqrt(p["count"] / 3.2))))
    for k in range(1, rings + 1):
        n = max(3, int(round((p["count"] - 1) * k / (rings * (rings + 1) / 2))))
        q = far * k / rings
        n = min(n, int(2 * math.pi * q / (p["hole"] + 1.2)))
        out += [(q * math.cos(2 * math.pi * (i + 0.5 * (k % 2)) / n), q * math.sin(2 * math.pi * (i + 0.5 * (k % 2)) / n)) for i in range(n)]
    return out


def build(p, step=None):
    """穴のある面を下にして作る。この向きで印刷すると、支えがいらない"""
    r, cap, w, rise = p["r"], p["cap"], 2.0, 6.0
    z = rise + p["slope"]
    body = Kit.join(Part.makeCylinder(r, rise), [Part.makeCone(r, cap + (0.01 if abs(r - cap) < 0.01 else 0), p["slope"], vec(0, 0, rise - 0.01)), Part.makeCylinder(cap, 2.5, vec(0, 0, z - 0.02))])
    hole = 10.0
    inner = [Part.makeCylinder(r - w, rise - 1.4, vec(0, 0, 1.4)), Part.makeCone(r - w, hole, p["slope"] - 0.5, vec(0, 0, rise - 0.01)), Part.makeCylinder(hole, 6, vec(0, 0, z - 0.6))]
    body = Kit.carve(body, inner)
    body = Kit.bottle_socket(body, p["neck"], p["pitch"], p["play"], z + 2.4)
    if step:
        step(60)
    body = Kit.carve(body, [Part.makeCylinder(p["hole"] / 2, 4, vec(x, y, -1)) for x, y in spots(p)])
    return [("BottleShower", t("シャワーの口", "Shower head"), body, COLOR)]


class BottleShowerDialog(Kit.KitDialog):
    PICTURE = (400, 300)

    def __init__(self, parent=None):
        super(BottleShowerDialog, self).__init__(t("ペットボトルじょうろ作成", "Bottle Watering Head"), parent)
        self.spin_head = self.spin(t("シャワーの面の大きさ:", "Shower head diameter:"), 46, 26, 90, 1)
        self.spin_hole = self.spin(t("水の出る穴の大きさ:", "Water hole size:"), 1.2, 0.6, 3, 0.1)
        self.spin_count = self.whole(t("水の出る穴の数:", "Number of water holes:"), 30, 5, 120)
        self.spin_neck = self.spin(t("ボトルの口のねじの外径:", "Outer diameter of the bottle thread:"), 27.4, 20, 40, 0.1)
        self.spin_pitch = self.spin(t("ねじ山の間隔:", "Thread pitch:"), 2.7, 2, 5, 0.1, decimals=2)
        self.spin_play = self.spin(t("ねじのすき間:", "Thread clearance:"), 0.5, 0, 1.5, 0.1)
        self.start()

    def values(self):
        return {"head": self.spin_head.value(), "hole": self.spin_hole.value(), "count": self.spin_count.value(), "neck": self.spin_neck.value(), "pitch": self.spin_pitch.value(), "play": self.spin_play.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"直径 {max(v['head'], 2 * p['cap']):.0f} × 高さ {6 + p['slope'] + 14.4:.0f} mm・穴 {len(spots(p))} 個", f"{max(v['head'], 2 * p['cap']):.0f} mm dia. x {6 + p['slope'] + 14.4:.0f} mm, {len(spots(p))} holes") + "</b>",
                 t("ボトルにねじ込んで傾けると、やわらかいシャワーになります。ボトルを軽く押すと、勢いを変えられます。", "Screw it onto a bottle and tilt for a soft shower. Squeeze the bottle gently for more flow.")]
        notes = [Kit.bottle_note()]
        if v["hole"] < 1:
            notes.append(t("1 mm より小さい穴は、印刷でふさがりやすいので、細い針で通してください。", "Holes under 1 mm tend to close up when printed. Open them with a thin needle."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """左が穴の面、右が横から見た形"""
        p = plan(self.values())
        r, cap = p["r"], p["cap"]
        tall = 6 + p["slope"] + 14.4
        big = max(r, cap)
        place, _k = Kit.fit([(-r, -max(r, tall / 2)), (r + 10 + 2 * big, max(r, tall / 2))], width, height)
        gold = (246, 206, 120)
        Kit.polygon(painter, place, Kit.circle(0, 0, r, 60), gold)
        for x, y in spots(p):
            Kit.polygon(painter, place, Kit.circle(x, y, max(0.5, p["hole"] / 2), 12), (70, 90, 120))
        x0, y0 = r + 10 + big, -tall / 2
        Kit.polygon(painter, place, [(x0 - r, y0), (x0 + r, y0), (x0 + r, y0 + 6), (x0 + cap, y0 + 6 + p["slope"]), (x0 + cap, y0 + tall), (x0 - cap, y0 + tall), (x0 - cap, y0 + 6 + p["slope"]), (x0 - r, y0 + 6)], gold)


class Tool_MakeBottleShower:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "bottle_shower.png"), "MenuText": "ペットボトルじょうろ作成",
                "ToolTip": "ペットボトルにねじ込んで、じょうろにするシャワーの口を作ります。穴の数と大きさを決められます"}

    def Activated(self):
        dlg = BottleShowerDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ペットボトルじょうろ作成", "Bottle Watering Head"), "BottleShower", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeBottleShower", Tool_MakeBottleShower())

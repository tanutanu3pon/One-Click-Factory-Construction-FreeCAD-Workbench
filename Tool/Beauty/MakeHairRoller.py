# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakeHairRoller.py
"""髪に巻くカーラーと、上から留めるカバーを作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.96, 0.58, 0.66), (0.98, 0.84, 0.70))


def plan(v):
    p = dict(v)
    p["r"] = v["wide"] / 2
    p["cover"] = p["r"] + v["hair"] + v["wall"]      # カバーの外の半径
    p["hole"] = max(1.5, min(v["hole"], 2 * math.pi * (p["r"] - v["wall"]) / 4 - 2.5))                                        # 細いカーラーでは、穴と穴の間が残る大きさまで
    return p


def roller(p):
    r, wall, long = p["r"], p["wall"], p["long"]
    body = Part.makeCylinder(r, long)
    rings = [Part.makeCylinder(r + 0.9, 1.8, vec(0, 0, z)) for z in (0.0, long - 1.8)]     # 髪がずれない、両端のふち
    body = Kit.join(body, rings)
    tools = [Part.makeCylinder(r - wall, long + 2, vec(0, 0, -1))]
    hole = p["hole"] / 2
    n = max(4, int(2 * math.pi * r / (p["hole"] + 3.0)))
    rows = max(1, int((long - 8) / (p["hole"] + 3.0)))
    for j in range(rows):
        z = long / 2 + (j - (rows - 1) / 2) * (long - 8) / rows
        for i in range((n + 1) // 2 if n % 2 == 0 else n):                                                           # 偶数なら、1本で向かい合う2つをあける
            a = 2 * math.pi * (i + 0.5 * (j % 2)) / n
            d = vec(math.cos(a), math.sin(a), 0)
            both = n % 2 == 0
            tools.append(Part.makeCylinder(hole, 2 * r + 4 if both else r + 2, vec(-(r + 2) * d.x, -(r + 2) * d.y, z) if both else vec(0, 0, z), d))
    return Kit.carve(body, tools)


def cover(p):
    """口の開いた筒。口の先は丸くする"""
    mid, half = p["cover"] - p["wall"] / 2, p["open"] / 2
    line = [(mid * math.cos(math.radians(a)), mid * math.sin(math.radians(a))) for a in [half + (360 - 2 * half) * i / 60 for i in range(61)]]
    long = p["long"] - 8
    body = Kit.plate(Kit.ribbon(line, p["wall"]), long)
    return Kit.join(body, [Part.makeCylinder(p["wall"] * 0.9, long, vec(x, y, 0)) for x, y in (line[0], line[-1])])


def build(p, step=None):
    one, out = roller(p), []
    for i in range(p["count"]):
        out.append((f"HairRoller_{i + 1}", t(f"カーラー {i + 1}", f"Roller {i + 1}"), one.translated(vec(0, i * (2 * p["cover"] + 6), 0)), COLORS[0]))
    if p["clip"]:
        two = cover(p)
        for i in range(p["count"]):
            out.append((f"HairRoller_Cover_{i + 1}", t(f"カバー {i + 1}", f"Cover {i + 1}"), two.translated(vec(2 * p["cover"] + 6, i * (2 * p["cover"] + 6), 0)), COLORS[1]))
    return out


class HairRollerDialog(Kit.KitDialog):
    PICTURE = (420, 240)

    def __init__(self, parent=None):
        super(HairRollerDialog, self).__init__(t("ヘアカーラー作成", "Hair Rollers"), parent)
        self.spin_wide = self.spin(t("カーラーの太さ:", "Roller diameter:"), 32, 14, 70, 1)
        self.spin_long = self.spin(t("長さ:", "Length:"), 65, 30, 120, 5)
        self.spin_hole = self.spin(t("穴の大きさ:", "Hole size:"), 5, 2, 10, 0.5)
        self.spin_wall = self.spin(t("厚さ:", "Thickness:"), 1.8, 1.2, 4, 0.2)
        self.spin_count = self.whole(t("個数:", "Number:"), 1, 1, 8)
        self.chk_clip = self.check(t("髪を押さえるカバーも作る", "Make the snap-on covers too"), True)
        self.spin_hair = self.spin(t("髪のはさまる厚さ:", "Space for the hair:"), 1.5, 0.5, 6, 0.5)
        self.spin_open = self.spin(t("カバーの口の開き:", "Cover opening:"), 120, 60, 170, 5, "°", 0)
        self.start()

    def values(self):
        return {"wide": self.spin_wide.value(), "long": self.spin_long.value(), "hole": self.spin_hole.value(), "wall": self.spin_wall.value(), "count": self.spin_count.value(), "clip": self.chk_clip.isChecked(),
                "hair": self.spin_hair.value(), "open": self.spin_open.value()}

    def status(self):
        v = self.values()
        for box in (self.spin_hair, self.spin_open):
            box.setEnabled(v["clip"])
        p = plan(v)
        lines = ["<b>" + t(f"直径 {v['wide']:.0f} × 長さ {v['long']:.0f} mm を {v['count']} 個", f"{v['count']} roller(s), {v['wide']:.0f} mm dia. x {v['long']:.0f} mm") + "</b>", t("細いほど強く、太いほどゆるく巻けます。", "Thin rollers give tight curls, thick ones loose waves.")]
        if p["hole"] < v["hole"] - 0.01:
            lines.append(t(f"細いので、穴の大きさは {p['hole']:.1f} mm にします。", f"The holes are reduced to {p['hole']:.1f} mm because the roller is thin."))
        notes = [t("ドライヤーの熱い風を近くから当てないでください。PLA は約 60 ℃で柔らかくなります。自然に乾かすか、冷風で使ってください。", "Do not point a hot hair dryer at it. PLA softens at about 60 °C. Let hair dry naturally or use cool air."),
                 t("髪が引っかからないように、穴のまわりのバリを、ていねいに取ってください。", "Remove all burrs around the holes so that hair does not catch.")]
        return lines, notes, True

    def paint(self, painter, width, height):
        """左がカーラーの横、右が端から見たカバー"""
        p = plan(self.values())
        r, long, c = p["r"], p["long"], p["cover"]
        place, _k = Kit.fit([(0, -c), (long + 14 + 2 * c, c)], width, height)
        pink = (246, 158, 176)
        Kit.polygon(painter, place, Kit.box(0, -r, long, r), pink)
        for x in (0, long - 1.8):
            Kit.polygon(painter, place, Kit.box(x, -r - 0.9, x + 1.8, r + 0.9), pink)
        rows, h = max(1, int((long - 8) / (p["hole"] + 3))), p["hole"] / 2
        for j in range(rows):
            x = long / 2 + (j - (rows - 1) / 2) * (long - 8) / rows
            for a in range(-60, 61, 24):
                y = r * math.sin(math.radians(a + 12 * (j % 2)))
                if abs(y) < r - h:
                    Kit.polygon(painter, place, Kit.circle(x, y, h * 0.9, 16), (255, 255, 255))
        x = long + 14 + c
        Kit.polygon(painter, place, Kit.circle(x, 0, r, 48), pink)
        Kit.polygon(painter, place, Kit.circle(x, 0, r - p["wall"], 48), (255, 255, 255))
        if p["clip"]:
            mid, half = c - p["wall"] / 2, p["open"] / 2
            Kit.polygon(painter, place, [(x + a, b) for a, b in Kit.ribbon([(mid * math.cos(math.radians(a)), mid * math.sin(math.radians(a))) for a in [half + (360 - 2 * half) * i / 60 for i in range(61)]], p["wall"])], (250, 214, 180))


class Tool_MakeHairRoller:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "hair_roller.png"), "MenuText": "ヘアカーラー作成",
                "ToolTip": "髪に巻くカーラーと、上から留めるカバーを作ります。太さ・長さ・穴の大きさを決められます"}

    def Activated(self):
        dlg = HairRollerDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ヘアカーラー作成", "Hair Rollers"), "HairRoller", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeHairRoller", Tool_MakeHairRoller())

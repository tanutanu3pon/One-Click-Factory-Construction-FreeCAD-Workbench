# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakeCaneHolder.py
"""杖が倒れないように、机や壁に留めておく道具を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.62, 0.48, 0.36)
TABLE, WALLS = range(2)


def plan(v):
    p = dict(v)
    p["r"] = v["cane"] / 2 + 0.3
    p["out"] = p["r"] + v["wall"]
    p["many"] = v["count"] if v["kind"] == WALLS else 1
    p["pitch"] = 2 * p["out"] + 22
    return p


def clip(p, y=0.0):
    """杖をはさむ C の形の輪郭。口は -x を向く"""
    r, w = p["r"], p["wall"]
    half = p["open"] / 2
    ring = [(r + w / 2) * 1.0]
    line = [(ring[0] * math.cos(math.radians(a)), ring[0] * math.sin(math.radians(a))) for a in [-(180 - half) + (360 - 2 * half) * i / 48 for i in range(49)]]
    return [(px, py + y) for px, py in Kit.ribbon(line, w)], [(line[0][0], line[0][1] + y), (line[-1][0], line[-1][1] + y)]


def back(p):
    """腕（机）か、取り付ける板（壁）の輪郭"""
    x = p["out"] - p["wall"] * 0.5
    if p["kind"] == TABLE:
        w = min(p["arm"], 2 * p["out"])
        return Kit.box(x - p["wall"] * 0.3, -w / 2, x + p["reach"], w / 2)
    far = p["pitch"] * (p["many"] - 1) / 2 + p["out"] + 11
    return Kit.box(x, -far, x + 6.0, far)


def build(p, step=None):
    high, parts = p["high"], []
    for i in range(p["many"]):
        y = p["pitch"] * (i - (p["many"] - 1) / 2)
        ring, tips = clip(p, y)
        parts.append(Kit.plate(ring, high))
        parts += [Part.makeCylinder(p["wall"] * 0.75, high, vec(a, b, 0)) for a, b in tips]                            # 口の先の丸み
    ring = back(p)
    (x0, y0), (x1, y1) = ring[0], ring[2]
    if p["kind"] == TABLE:
        plate = Kit.slab(x0, y0, x1 - x0, y1 - y0, high, 5)
        body = Kit.join(plate, parts)
        pads = [Part.makeCylinder(5.2, 1.5, vec(x1 - 9, y, -0.01)) for y in ((y0 + 8, y1 - 8) if y1 - y0 >= 27 else (0.0,))]                # すべり止めの丸いゴムを貼るくぼみ
        bore = Part.makeCylinder(p["r"], high + 2, vec(0, 0, -1))
        return [("CaneHolder", t("杖ホルダー", "Cane holder"), Kit.carve(body, pads + [bore]), COLOR)]
    body = Kit.join(Part.makeBox(x1 - x0, y1 - y0, high, vec(x0, y0, 0)), parts)
    tools = [Part.makeCylinder(p["r"], high + 2, vec(0, p["pitch"] * (i - (p["many"] - 1) / 2), -1)) for i in range(p["many"])]
    for i in range(p["many"] + 1):
        y = (y0 + 6.5) if i == 0 else (y1 - 6.5) if i == p["many"] else p["pitch"] * (i - p["many"] / 2)
        tools.append(Part.makeCylinder(2.2, 20, vec(x0 - 5, y, high / 2), vec(1, 0, 0)))
        tools.append(Part.makeCone(4.6, 2.2, 2.4, vec(x0 - 0.01, y, high / 2), vec(1, 0, 0)))
    return [("CaneHolder", t("杖ホルダー", "Cane holder"), Kit.carve(body, tools), COLOR)]


class CaneHolderDialog(Kit.KitDialog):
    PICTURE = (400, 260)

    def __init__(self, parent=None):
        super(CaneHolderDialog, self).__init__(t("杖ホルダー作成", "Cane Holder"), parent)
        self.combo_kind = self.combo(t("形:", "Shape:"), [t("杖に付けて、机に掛ける", "Clips to the cane, rests on a table"), t("壁にねじで留める", "Screwed to the wall")])
        self.spin_cane = self.spin(t("杖の太さ（直径）:", "Cane diameter:"), 20, 12, 40, 0.5)
        self.spin_count = self.whole(t("壁に掛ける本数:", "Number of canes (wall):"), 1, 1, 4)
        self.spin_wall = self.spin(t("はさむ所の厚さ:", "Clip thickness:"), 3.5, 2, 8, 0.5)
        self.spin_open = self.spin(t("口の開き:", "Opening angle:"), 100, 60, 150, 5, "°", 0)
        self.spin_reach = self.spin(t("机に乗る腕の長さ:", "Arm length on the table:"), 50, 25, 100, 5)
        self.spin_arm = self.spin(t("腕の幅:", "Arm width:"), 30, 14, 50, 1)
        self.spin_high = self.spin(t("厚さ（杖の向き）:", "Height along the cane:"), 16, 10, 40, 1)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "cane": self.spin_cane.value(), "count": self.spin_count.value(), "wall": self.spin_wall.value(), "open": self.spin_open.value(), "reach": self.spin_reach.value(),
                "arm": self.spin_arm.value(), "high": self.spin_high.value()}

    def status(self):
        v = self.values()
        table = v["kind"] == TABLE
        self.spin_count.setEnabled(not table)
        for box in (self.spin_reach, self.spin_arm):
            box.setEnabled(table)
        p = plan(v)
        mouth = 2 * (p["r"] + v["wall"] / 2) * math.sin(math.radians(v["open"] / 2)) - 1.5 * v["wall"]
        lines = ["<b>" + t(f"杖の太さ {v['cane']:g} mm・口の幅 {mouth:.1f} mm", f"Cane {v['cane']:g} mm, mouth {mouth:.1f} mm") + "</b>",
                 t("杖に付けたまま、腕を机の上に乗せます。腕の裏のくぼみに、直径 10 mm のすべり止めを貼ります。", "Leave it on the cane and rest the arm on the table. Stick 10 mm rubber dots in the recesses underneath.") if table
                 else t(f"直径 4 mm の皿ねじ {p['many'] + 1} 本で、下地のある所に留めます。", f"Fix it into solid backing with {p['many'] + 1} countersunk 4 mm screws.")]
        notes, good = [], True
        if mouth < 0.55 * v["cane"]:
            notes.append(t("口が狭すぎて、杖が入りません。開きを大きくするか、薄くしてください。", "The mouth is too narrow for the cane. Open it wider or make it thinner."))
            good = False
        elif mouth > 0.94 * v["cane"]:
            notes.append(t("口が広いので、杖が外れやすくなります。", "The mouth is wide, so the cane may come off easily."))
        notes.append(t("体を支える物ではありません。立ち上がるときに、つかまらないでください。", "It does not support body weight. Do not hold on to it when standing up."))
        notes.append(t("曲がっても割れにくい PETG が向いています。", "PETG is recommended because it bends without cracking."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        ring = back(p)
        place, _k = Kit.fit(ring + [(-p["out"], -p["out"]), (-p["out"], p["out"])], width, height)
        brown = (186, 150, 118)
        Kit.polygon(painter, place, ring, brown)
        for i in range(p["many"]):
            y = p["pitch"] * (i - (p["many"] - 1) / 2)
            Kit.polygon(painter, place, Kit.circle(0, y, p["r"]), (232, 234, 238))
            Kit.polygon(painter, place, clip(p, y)[0], brown)


class Tool_MakeCaneHolder:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "cane_holder.png"), "MenuText": "杖ホルダー作成",
                "ToolTip": "杖が倒れないように留めておく道具を作ります。杖に付けて机に掛ける形と、壁にねじで留める形（4本まで）から選べます"}

    def Activated(self):
        dlg = CaneHolderDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("杖ホルダー作成", "Cane Holder"), "CaneHolder", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeCaneHolder", Tool_MakeCaneHolder())

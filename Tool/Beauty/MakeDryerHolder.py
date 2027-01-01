# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Beauty/MakeDryerHolder.py
"""ドライヤーを壁に掛けておく、輪の形のホルダーを作る"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.62, 0.66, 0.72)


def plan(v):
    p = dict(v)
    p["r"] = v["barrel"] / 2 + 1.5
    p["out"] = p["r"] + v["wall"]
    p["y"] = p["out"] + v["gap"]                     # 壁から輪の中心まで
    p["plate"] = (max(60.0, p["out"] * 1.3), p["ring"] + 45.0)
    return p


def build(p, step=None):
    """壁の面が y = 0、輪は手前（-y）。輪の下の面を下にして印刷できる"""
    (w, tall), high, thick = p["plate"], p["ring"], 5.0
    plate = Kit.slab(-w / 2, 0, w, tall, thick, 8)
    plate.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)     # 立てる。厚さは -y の向き
    arm = Part.makeBox(w * 0.6, p["y"], high, vec(-w * 0.3, -p["y"], 0))
    parts = [Part.makeCylinder(p["out"], high, vec(0, -p["y"], 0)), arm]
    for s in (-1, 1):                                # 壁の板を支える三角
        x = s * w * 0.3 - (4 if s > 0 else 0)
        ring = [vec(x, -thick + 0.5, high - 0.5), vec(x, -p["gap"] - thick - 4, high - 0.5), vec(x, -thick + 0.5, high + 26)]
        parts.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(4, 0, 0)))
    body = Kit.join(plate, parts)
    mouth = p["cord"]
    tools = [Part.makeCylinder(p["r"], tall + 2, vec(0, -p["y"], -1)), Part.makeBox(mouth, p["out"] + 2, high + 2, vec(-mouth / 2, -p["y"] - p["out"] - 2, -1))]           # 手前の切れ目から、柄やコードを通す
    for x in (-w / 2 + 9, w / 2 - 9):
        for z in (high + 12, tall - 9):
            tools.append(Part.makeCylinder(2.2, thick + 4, vec(x, 2, z), vec(0, -1, 0)))
            tools.append(Part.makeCone(2.2, 4.6, 2.4, vec(x, -thick + 2.39, z), vec(0, -1, 0)))
    return [("DryerHolder", t("ドライヤーホルダー", "Hair dryer holder"), Kit.carve(body, tools), COLOR)]


class DryerHolderDialog(Kit.KitDialog):
    PICTURE = (380, 320)

    def __init__(self, parent=None):
        super(DryerHolderDialog, self).__init__(t("ドライヤーホルダー作成", "Hair Dryer Holder"), parent)
        self.spin_barrel = self.spin(t("吹き出し口の太さ:", "Barrel diameter:"), 70, 35, 110, 1)
        self.spin_ring = self.spin(t("輪の高さ:", "Ring height:"), 25, 12, 60, 1)
        self.spin_wall = self.spin(t("輪の厚さ:", "Ring thickness:"), 5, 3, 12, 0.5)
        self.spin_gap = self.spin(t("壁と輪の間:", "Gap to the wall:"), 15, 5, 80, 1)
        self.spin_cord = self.spin(t("手前の切れ目の幅:", "Front slot width:"), 30, 5, 80, 1)
        self.start()

    def values(self):
        return {"barrel": self.spin_barrel.value(), "ring": self.spin_ring.value(), "wall": self.spin_wall.value(), "gap": self.spin_gap.value(), "cord": self.spin_cord.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"幅 {max(2 * p['out'], p['plate'][0]):.0f} × 奥行き {p['y'] + p['out']:.0f} × 高さ {p['plate'][1]:.0f} mm", f"{max(2 * p['out'], p['plate'][0]):.0f} wide x {p['y'] + p['out']:.0f} deep x {p['plate'][1]:.0f} mm high") + "</b>",
                 t("直径 4 mm の皿ねじ 4 本で、下地のある所に留めます。吹き出し口を下にして差し込みます。", "Fix it into solid backing with four countersunk 4 mm screws. The barrel goes in pointing down.")]
        notes, good = [], True
        if v["cord"] > 1.5 * p["r"]:
            notes.append(t("切れ目が広すぎて、ドライヤーが手前に外れます。", "The slot is so wide that the dryer will fall out."))
            good = False
        notes += [t("使った直後の吹き出し口は熱く、樹脂が溶けることがあります。必ず、冷風で冷ましてから入れてください。PLA は使わず、PETG か ABS で印刷してください。", "The barrel is hot right after use and can melt plastic. Always cool it with cold air first. Print in PETG or ABS, not PLA."),
                  t("コンセントを抜いてから片付けてください。ヘアアイロンには使わないでください。", "Unplug the dryer before storing it. Do not use this for curling or flat irons.")]
        return lines, notes, good

    def paint(self, painter, width, height):
        """上から見た形"""
        p = plan(self.values())
        w = p["plate"][0] / 2
        far = max(w, p["out"])
        place, _k = Kit.fit([(-far, -p["y"] - p["out"]), (far, 4)], width, height)
        grey = (168, 176, 190)
        Kit.polygon(painter, place, Kit.box(-w, -5, w, 0), grey)
        Kit.polygon(painter, place, Kit.box(-w * 0.6, -p["y"], w * 0.6, -4), grey)
        Kit.polygon(painter, place, Kit.circle(0, -p["y"], p["out"], 60), grey)
        Kit.polygon(painter, place, Kit.circle(0, -p["y"], p["r"], 60), (250, 250, 250))
        Kit.polygon(painter, place, Kit.box(-p["cord"] / 2, -p["y"] - p["out"] - 1, p["cord"] / 2, -p["y"] - p["r"] * 0.8), (250, 250, 250), None)


class Tool_MakeDryerHolder:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "dryer_holder.png"), "MenuText": "ドライヤーホルダー作成",
                "ToolTip": "ドライヤーを壁に掛けておくホルダーを作ります。吹き出し口の太さに合わせ、ねじ4本で留めます"}

    def Activated(self):
        dlg = DryerHolderDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ドライヤーホルダー作成", "Hair Dryer Holder"), "DryerHolder", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeDryerHolder", Tool_MakeDryerHolder())

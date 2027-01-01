# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Tableware/MakeMayoStand.py
"""残りが少なくなったマヨネーズを、さかさまに立てておく台を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

GAP = 2.0               # 容器のまわりのすき間（片側）
FLOOR = 3.0
# (名前, 幅, 奥行, 高さ, ふたの直径, ふたの高さ)。ふたの寸法は、作る前に測ってもらう
BOTTLES = (
    (("マヨネーズ 400〜450 g くらい", "Mayonnaise, about 400-450 g"), 70, 50, 200, 40, 20),
    (("マヨネーズ 300〜350 g くらい", "Mayonnaise, about 300-350 g"), 70, 50, 190, 40, 20),
)


def plan(v):
    """寸法を決める"""
    p = dict(v)
    p["in_w"], p["in_d"], p["hole"] = v["wide"] + 2 * GAP, v["deep"] + 2 * GAP, v["cap"] + 2 * GAP
    p["z1"] = FLOOR + v["cap_tall"]                                                     # ふたの受けの上
    p["z2"] = p["z1"] + max(6.0, (max(p["in_w"], p["in_d"]) - p["hole"]) / 2 * 1.1)       # 斜めの所の上
    p["tall"] = max(v["tall"] * v["hold"], p["z2"] + 20)
    p["step"] = p["in_w"] + v["wall"]
    p["out_w"], p["out_d"] = p["step"] * v["count"] + v["wall"], p["in_d"] + 2 * v["wall"]
    p["foot_w"], p["foot_d"] = p["out_w"] + 2 * v["foot"], p["out_d"] + 2 * v["foot"]
    # いっぱいに入っている（いちばん重心が高い）ときに、倒れ始める角度
    p["lean"] = math.degrees(math.atan2(min(p["foot_w"], p["foot_d"]) / 2, FLOOR + v["tall"] * 0.5))
    p["centers"] = [(i - (v["count"] - 1) / 2) * p["step"] for i in range(v["count"])]
    return p


def build(p, step=None):
    w, d = p["out_w"], p["out_d"]
    body = Kit.slab(-w / 2, -d / 2, w, d, p["tall"], min(14.0, d * 0.35))
    if p["foot"] > 0:
        body = Kit.join(body, [Kit.slab(-p["foot_w"] / 2, -p["foot_d"] / 2, p["foot_w"], p["foot_d"], FLOOR, min(20.0, p["foot_d"] * 0.35))])
    if step:
        step(40)
    tools = []
    r = min(p["in_w"], p["in_d"]) * 0.42
    for x in p["centers"]:
        cap = Kit.rounded(x, 0, p["hole"], p["hole"], p["hole"] / 2, p["z1"])
        top = Kit.rounded(x, 0, p["in_w"], p["in_d"], r, p["z2"])
        tools.append(Part.makeCylinder(p["hole"] / 2, p["cap_tall"] + 0.01, vec(x, 0, FLOOR)))
        tools.append(Part.makeLoft([cap, top], True, True))
        tools.append(Kit.slab(x - p["in_w"] / 2, -p["in_d"] / 2, p["in_w"], p["in_d"], p["tall"], r).translated(vec(0, 0, p["z2"] - 0.01)))
        if p["window"]:
            wide = p["in_w"] * 0.45                      # 前とうしろの切り欠き。残りが見えて、つまみやすい
            low = p["z2"] + 8 + wide / 2
            if low < p["tall"] - 4:
                tools.append(Part.makeCylinder(wide / 2, d + 4, vec(x, -d / 2 - 2, low), vec(0, 1, 0)))
                tools.append(Part.makeBox(wide, d + 4, p["tall"], vec(x - wide / 2, -d / 2 - 2, low)))
    return Kit.carve(body, tools)


class MayoStandDialog(Kit.KitDialog):
    def __init__(self, parent=None):
        super(MayoStandDialog, self).__init__(t("マヨネーズたて作成", "Upside-Down Bottle Stand"), parent)
        self.combo_kind = self.combo(t("容器:", "Bottle:"), [t(*b[0]) for b in BOTTLES] + [t("自分で測った寸法", "My own measurements")])
        self.combo_kind.currentIndexChanged.connect(self._preset)
        self.spin_wide = self.spin(t("容器の幅:", "Bottle width:"), 70, 25, 140, 1)
        self.spin_deep = self.spin(t("容器の奥行:", "Bottle depth:"), 50, 20, 120, 1)
        self.spin_tall = self.spin(t("容器の高さ:", "Bottle height:"), 200, 80, 320, 5)
        self.spin_cap = self.spin(t("ふたの直径:", "Cap diameter:"), 40, 12, 100, 1)
        self.spin_cap_tall = self.spin(t("ふたの高さ:", "Cap height:"), 20, 5, 60, 1)
        self.spin_count = self.whole(t("立てる本数:", "Number of bottles:"), 1, 1, 4)
        self.spin_hold = self.spin(t("支える高さ（容器の高さの何%か）:", "Support height (% of bottle):"), 42, 25, 70, 1, " %", 0)
        self.spin_wall = self.spin(t("壁の厚み:", "Wall thickness:"), 2.4, 1.6, 6.0, 0.4)
        self.spin_foot = self.spin(t("足を外へ広げる長さ:", "Foot beyond the wall:"), 8, 0, 40, 1)
        self.chk_window = self.check(t("前とうしろに切り欠きを付ける（残りが見える）", "Cut openings in front and back"), True)
        self.start()

    def _preset(self, i):
        if i < len(BOTTLES):
            for box, value in zip((self.spin_wide, self.spin_deep, self.spin_tall, self.spin_cap, self.spin_cap_tall), BOTTLES[i][1:]):
                box.setValue(value)

    def values(self):
        return {"wide": self.spin_wide.value(), "deep": self.spin_deep.value(), "tall": self.spin_tall.value(), "cap": self.spin_cap.value(), "cap_tall": self.spin_cap_tall.value(),
                "count": self.spin_count.value(), "hold": self.spin_hold.value() / 100, "wall": self.spin_wall.value(), "foot": self.spin_foot.value(), "window": self.chk_window.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = [t(f"<b>大きさ: 幅 {p['foot_w']:.0f} × 奥行 {p['foot_d']:.0f} × 高さ {p['tall']:.0f} mm</b>", f"<b>Size: {p['foot_w']:.0f} wide x {p['foot_d']:.0f} deep x {p['tall']:.0f} mm high</b>"),
                 t(f"容器がいっぱいのとき、{p['lean']:.0f}°まで傾けても倒れません（めやす）。", f"With a full bottle it stays up to a tilt of about {p['lean']:.0f} degrees."),
                 t("容器はメーカーごとに形が違います。作る前に、容器とふたを測ってください。", "Bottles differ by maker. Measure the bottle and its cap first."),
                 t("印刷は、このままの向きでサポートなし。ふたはしっかり閉めて立ててください。", "Print as shown, no supports. Close the cap firmly before standing the bottle.")]
        notes, good = [], True
        if v["cap"] > min(v["wide"], v["deep"]) + 0.01:
            notes.append(t("ふたが容器より太くなっています。寸法を確かめてください。", "The cap is wider than the bottle. Check the sizes."))
            good = False
        if p["lean"] < 12:
            notes.append(t("倒れやすい形です。足を広げてください。", "It tips over easily. Widen the foot."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        w, tall = p["out_w"] / 2, p["tall"]
        place, _k = Kit.fit([(-p["foot_w"] / 2, 0), (p["foot_w"] / 2, FLOOR + p_tall(self))], width, height)
        Kit.polygon(painter, place, [(-p["foot_w"] / 2, 0), (p["foot_w"] / 2, 0), (p["foot_w"] / 2, FLOOR), (-p["foot_w"] / 2, FLOOR)], (190, 205, 220))
        Kit.polygon(painter, place, [(-w, 0), (w, 0), (w, tall), (-w, tall)], (190, 205, 220))
        c, a, z = p["cap"] / 2, p["wide"] / 2, FLOOR
        for x in p["centers"]:
            h = p["in_w"] / 2
            Kit.polygon(painter, place, [(x - p["hole"] / 2, z), (x + p["hole"] / 2, z), (x + p["hole"] / 2, p["z1"]), (x + h, p["z2"]), (x + h, tall), (x - h, tall), (x - h, p["z2"]), (x - p["hole"] / 2, p["z1"])], (245, 247, 250))
            Kit.polygon(painter, place, [(x - c, z), (x + c, z), (x + c, p["z1"]), (x - c, p["z1"])], (214, 66, 54))
            Kit.polygon(painter, place, [(x - c, p["z1"]), (x + c, p["z1"]), (x + a, p["z2"]), (x + a, z + p_tall(self)), (x - a, z + p_tall(self)), (x - a, p["z2"])], (250, 238, 190))


def p_tall(dialog):
    return dialog.spin_tall.value()


class Tool_MakeMayoStand:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "mayo_stand.png"), "MenuText": "マヨネーズたて作成", "ToolTip": "残りが少なくなったマヨネーズやケチャップを、さかさまに立てておく台を作ります"}

    def Activated(self):
        dlg = MayoStandDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("マヨネーズたて作成", "Upside-Down Bottle Stand"), "MayoStand",
                       lambda step: [("MayoStand", t("マヨネーズたて", "Bottle stand"), build(p, step), (0.95, 0.84, 0.45))])


FreeCADGui.addCommand("Ring_MakeMayoStand", Tool_MakeMayoStand())

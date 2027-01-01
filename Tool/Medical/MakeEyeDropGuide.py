# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakeEyeDropGuide.py
"""目薬を、ねらった所に落としやすくする補助具を作る

目のまわりの骨に当てる筒の上に、目薬の容器を逆さに差し込む。容器の先は、目から決まった長さだけ離れる。
"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.62, 0.84, 0.78)
WALL = 2.2


def plan(v):
    p = dict(v)
    p["a"], p["b"] = v["wide"] / 2, v["wide"] / 2 * 0.82                                # 目に当てる側の、長いほうと短いほうの半径
    p["ring"] = v["bottle"] / 2 + 0.3
    p["step"] = v["tip"] + v["far"] - 2.5            # 容器の肩が乗る段の下。段の厚さは 2.5 mm
    p["hole"] = min(v["neck"] / 2 + 0.5, p["ring"] - 1.0)
    p["high"] = p["step"] + 2.5 + v["hold"]
    return p


def oval(a, b, z):
    return Part.Wire([Part.Ellipse(vec(0, 0, z), a, b).toShape()])


def build(p, step=None):
    top = p["ring"] + WALL
    mid = p["step"] - 1.0
    big = max(top, 1.0)
    outer = Part.makeLoft([oval(p["a"] + WALL, p["b"] + WALL, 0), oval(big + 0.01, big, mid)], True, True)
    inner = Part.makeLoft([oval(p["a"], p["b"], -0.01), oval(max(p["hole"], big - WALL) + 0.01, max(p["hole"], big - WALL), mid - 2.0)], True, True)
    lip = oval(p["a"] + WALL + 2.5, p["b"] + WALL + 2.5, 0)                             # 肌に当たる、広いふち
    rim = Part.Face(lip).extrude(vec(0, 0, 3.0))
    body = Kit.join(rim, [outer, Part.makeCylinder(big, p["high"] - mid + 0.5, vec(0, 0, mid - 0.5))])
    body = Kit.soften(body, [e for e in body.Edges if e.BoundBox.ZMax < 3.01], 1.2)
    tools = [inner, Part.Face(oval(p["a"], p["b"], -1)).extrude(vec(0, 0, 1.1)), Part.makeCylinder(p["hole"], p["high"], vec(0, 0, mid - 3.0)), Part.makeCylinder(p["ring"], p["high"], vec(0, 0, p["step"] + 2.5))]
    if step:
        step(50)
    if p["window"]:                                  # 光と空気の入る窓。上を見やすく、くもりにくい
        high = mid - 11.0
        if high > 5:
            r = min(high / 2, p["b"] * 0.45)
            for d, w in ((vec(1, 0, 0), vec(-p["a"] - 20, 0, 5 + high / 2)), (vec(0, 1, 0), vec(0, -p["a"] - 20, 5 + high / 2))):
                tools.append(Part.makeCylinder(r, 2 * p["a"] + 40, w, d))
    return [("EyeDropGuide", t("目薬の補助具", "Eye drop guide"), Kit.carve(body, tools), COLOR)]


class EyeDropGuideDialog(Kit.KitDialog):
    PICTURE = (360, 330)

    def __init__(self, parent=None):
        super(EyeDropGuideDialog, self).__init__(t("目薬の補助具作成", "Eye Drop Guide"), parent)
        self.spin_bottle = self.spin(t("容器の太さ（直径）:", "Bottle diameter:"), 23, 10, 40, 0.5)
        self.spin_neck = self.spin(t("容器の首の太さ（直径）:", "Neck diameter:"), 14, 5, 30, 0.5)
        self.spin_tip = self.spin(t("肩から先までの長さ:", "Length from shoulder to tip:"), 15, 5, 40, 1)
        self.spin_far = self.spin(t("当てる面から、容器の先までの長さ:", "Distance from the rim to the tip:"), 15, 10, 35, 1)
        self.spin_wide = self.spin(t("目に当てる所の幅（内側）:", "Width around the eye (inside):"), 42, 32, 56, 1)
        self.spin_hold = self.spin(t("容器を支える筒の高さ:", "Height of the bottle holder:"), 8, 4, 25, 1)
        self.chk_window = self.check(t("横に窓をあける", "Add side windows"), True)
        self.start()

    def values(self):
        return {"bottle": self.spin_bottle.value(), "neck": self.spin_neck.value(), "tip": self.spin_tip.value(), "far": self.spin_far.value(), "wide": self.spin_wide.value(), "hold": self.spin_hold.value(), "window": self.chk_window.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"高さ {p['high']:.0f} mm・当てる所の外側 {2 * p['a'] + 9.4:.0f} × {2 * p['b'] + 9.4:.0f} mm", f"Height {p['high']:.0f} mm, rim {2 * p['a'] + 9.4:.0f} x {2 * p['b'] + 9.4:.0f} mm") + "</b>",
                 t("上を向いて目のまわりに当て、逆さに差し込んだ容器を、指でそっと押します。", "Look up, rest it around the eye, and gently squeeze the upside-down bottle.")]
        notes, good = [], True
        if v["neck"] > v["bottle"] - 2:
            notes.append(t("容器の首と太さが近すぎて、肩が引っかかりません。", "The neck is too close to the bottle diameter, so the shoulder has nothing to rest on."))
            good = False
        notes += [t("必ず、容器の先が目やまつげに触れない長さにして、水で試してから使ってください。", "Make sure the tip cannot touch the eye or lashes, and test with water first."),
                  t("当たる所は、紙やすりでなめらかにします。毎回洗って乾かし、ほかの人と一緒に使わないでください。", "Sand the rim smooth. Wash and dry it every time, and do not share it."), Kit.not_medical()]
        return lines, notes, good

    def paint(self, painter, width, height):
        """横から見た断面"""
        p = plan(self.values())
        a, top, step_ = p["a"], p["ring"] + WALL, p["step"]
        place, _k = Kit.fit([(-a - 5, -2), (a + 5, p["high"] + 30)], width, height)
        green = (158, 214, 199)
        for s in (-1, 1):
            Kit.polygon(painter, place, [(s * (a + 4.7), 0), (s * a, 0), (s * max(p["hole"], top - WALL), step_ - 3), (s * p["hole"], step_ - 3), (s * p["hole"], step_ + 2.5), (s * p["ring"], step_ + 2.5), (s * p["ring"], p["high"]),
                                         (s * top, p["high"]), (s * top, step_ - 1), (s * (a + WALL), 3), (s * (a + 4.7), 3)], green)
        z = step_ + 2.5
        b, n = p["bottle"] / 2, p["neck"] / 2
        Kit.polygon(painter, place, [(-b, z + 28), (b, z + 28), (b, z), (n, z), (n, z - p["tip"] * 0.5), (1.5, z - p["tip"]), (-1.5, z - p["tip"]), (-n, z - p["tip"] * 0.5), (-n, z), (-b, z)], (214, 228, 244))


class Tool_MakeEyeDropGuide:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "eye_drop_guide.png"), "MenuText": "目薬の補助具作成",
                "ToolTip": "目薬をねらった所に落としやすくする補助具を作ります。容器の太さと首の長さに合わせ、容器の先を目から離したまま支えます"}

    def Activated(self):
        dlg = EyeDropGuideDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("目薬の補助具作成", "Eye Drop Guide"), "EyeDropGuide", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeEyeDropGuide", Tool_MakeEyeDropGuide())

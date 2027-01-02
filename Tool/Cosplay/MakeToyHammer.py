# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Cosplay/MakeToyHammer.py
"""ピコピコハンマー。たたくと縮む、じゃばらの頭。頭の長い向きが x、柄が下（-z）"""
import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.90, 0.20, 0.18), (0.98, 0.80, 0.12), (0.15, 0.45, 0.85), (0.20, 0.70, 0.35), (0.96, 0.55, 0.70), (0.95, 0.95, 0.93))


def plan(v):
    p = dict(v)
    p["R"] = v["d"] / 2
    p["mid"] = v["long"] * 0.34                      # まん中の筒の長さ
    p["side"] = (v["long"] - p["mid"]) / 2           # 片側のじゃばらの長さ
    p["cap"] = max(3.0, v["long"] * 0.05)
    return p


def bellows(p):
    """じゃばら1つ。まん中の筒に差しこむ側が z = 0、たたく面が上"""
    R, w, n, L = p["R"], p["wall"], p["folds"], p["side"]
    low = R * 0.80
    step = (L - p["cap"]) / n
    edge = [(low, 0.0)]
    for i in range(n):
        edge += [(R, (i + 0.5) * step), (low, (i + 1) * step)]
    edge[-1] = (R * 0.96, n * step)
    outer = [(0, 0)] + edge + [(R * 0.96, L - 2.0), (R * 0.90, L), (0, L)]
    inner = [(0, -1)] + [(r - w * 1.25, z) for r, z in edge[:-1]] + [(R * 0.96 - w * 1.4, n * step), (R * 0.90 - w, L - w * 1.4), (0, L - w * 1.4)]
    inner[1] = (low - w * 1.25, -1)
    inner.insert(2, (low - w * 1.25, 0.0))
    body = Lathe.turned([("line", q) for q in outer])
    plug = Part.makeCylinder(low - 0.3, 8, vec(0, 0, -8)).cut(Part.makeCylinder(low - w * 1.25, 10, vec(0, 0, -9)))
    body = Kit.carve(body, [Lathe.turned([("line", q) for q in inner])])
    body = Kit.join(body, [plug])
    return Kit.carve(body, [Part.makeCylinder(p["whistle"] / 2, 4 * w, vec(0, 0, L - 3 * w))])


def build(v, step=None):
    p = plan(v)
    R, w, mid = p["R"], p["wall"], p["mid"]
    low = R * 0.80
    drum = Part.makeCylinder(R * 0.92, mid, vec(-mid / 2, 0, 0), vec(1, 0, 0))
    socket = Part.makeCylinder(p["grip"] / 2 + 3.2, 20, vec(0, 0, -R * 0.92 - 14))
    drum = Kit.join(drum, [socket])
    drum = Kit.carve(drum, [Part.makeCylinder(low, mid + 2, vec(-mid / 2 - 1, 0, 0), vec(1, 0, 0)), Part.makeCylinder(p["grip"] / 2 + 0.25, R + 20, vec(0, 0, -R * 0.92 - 16))])
    one = bellows(p)
    a, b = one.copy(), one.copy()
    a.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)
    a.translate(vec(mid / 2, 0, 0))
    b.rotate(vec(0, 0, 0), vec(0, 1, 0), -90)
    b.translate(vec(-mid / 2, 0, 0))
    top, g, L = -low - 1.0, p["grip"] / 2, p["handle"]
    handle = Lathe.turned([("line", q) for q in ((0, top - L), (g * 1.25, top - L), (g * 1.35, top - L + 5), (g * 1.2, top - L + 12), (g, top - L + 18), (g, top - 1.0), (g - 1.0, top), (0, top))])
    grooves = [Lathe.turned([("line", q) for q in ((g - 0.8, z), (g + 2, z - 1.4), (g + 2, z + 1.4))]) for z in (top - L + 26 + 9 * i for i in range(min(7, max(0, int((L * 0.5 - 26) / 9)))))]
    handle = Kit.carve(handle, grooves + ([Part.makeCylinder(g - w * 1.2, L - 8, vec(0, 0, top - L + 9))] if g - w * 1.2 > 3 else []))
    return [("Hammer_Drum", t("まん中の筒", "Center drum"), drum, COLORS[v["c_mid"]]), ("Hammer_Bellows", t("じゃばら（右）", "Bellows (right)"), a, COLORS[v["c_head"]]), ("Hammer_Bellows", t("じゃばら（左）", "Bellows (left)"), b, COLORS[v["c_head"]]), ("Hammer_Handle", t("柄", "Handle"), handle, COLORS[v["c_mid"]])]


class ToyHammerDialog(Kit.KitDialog):
    PICTURE = (360, 400)

    def __init__(self, parent=None):
        super(ToyHammerDialog, self).__init__(t("ピコピコハンマー作成", "Squeaky Toy Hammer"), parent)
        self.spin_long = self.spin(t("頭の長さ:", "Head length:"), 170, 60, 350, 10)
        self.spin_d = self.spin(t("頭の直径:", "Head diameter:"), 80, 30, 180, 5)
        self.spin_folds = self.whole(t("じゃばらの山の数（片側）:", "Bellows folds (each side):"), 4, 2, 8)
        self.spin_wall = self.spin(t("じゃばらの厚さ:", "Bellows wall:"), 1.6, 0.8, 4, 0.2)
        self.spin_handle = self.spin(t("柄の長さ:", "Handle length:"), 260, 60, 600, 10)
        self.spin_grip = self.spin(t("柄の太さ:", "Handle diameter:"), 24, 8, 45, 1)
        self.spin_whistle = self.spin(t("笛を入れる穴の直径:", "Whistle hole diameter:"), 14, 2, 40, 1)
        names = [t("赤", "Red"), t("黄色", "Yellow"), t("青", "Blue"), t("緑", "Green"), t("ピンク", "Pink"), t("白", "White")]
        self.combo_head = self.combo(t("じゃばらの色:", "Bellows color:"), names, 0)
        self.combo_mid = self.combo(t("筒と柄の色:", "Drum and handle color:"), names, 1)
        self.start()

    def values(self):
        return {"long": self.spin_long.value(), "d": self.spin_d.value(), "folds": self.spin_folds.value(), "wall": self.spin_wall.value(), "handle": self.spin_handle.value(), "grip": self.spin_grip.value(), "whistle": self.spin_whistle.value(), "c_head": self.combo_head.currentIndex(), "c_mid": self.combo_mid.currentIndex()}

    def status(self):
        v = self.values()
        p = plan(v)
        step = (p["side"] - p["cap"]) / v["folds"]
        if v["grip"] + 8 > p["mid"] or v["grip"] > 0.6 * v["d"]:
            return [], [t("柄が太すぎます。頭を大きくするか、柄を細くしてください。", "The handle is too thick for the head.")], False
        if v["whistle"] > v["d"] * 0.6:
            return [], [t("笛の穴が大きすぎます。", "The whistle hole is too large.")], False
        if step < 3.2 * v["wall"] or p["cap"] < 2.2 * v["wall"] or v["d"] * 0.1 < v["wall"]:
            return [], [t("じゃばらが細かすぎます。山を減らすか、薄くしてください。", "The folds are too fine. Use fewer folds or a thinner wall.")], False
        lines = ["<b>" + t(f"頭 {v['long']:g} × {v['d']:g} mm、全体の高さ 約 {v['d'] / 2 + p['R'] * 0.8 + v['handle']:.0f} mm", f"Head {v['long']:g} x {v['d']:g} mm, about {v['d'] / 2 + p['R'] * 0.8 + v['handle']:.0f} mm tall") + "</b>",
                 t("たたく面の穴に、市販の鳴き笛（ピコピコ笛）をはめると、音が鳴ります。", "Fit a squeaker into the hole in the striking face for the sound.")]
        notes = [t("じゃばらは、やわらかい材料（TPU など）で印刷してください。かたい樹脂では縮まず、たたくと危険です。", "Print the bellows in a flexible material such as TPU. Rigid plastic does not compress and can hurt."), t("人の顔や目をたたかないでください。強くたたかないでください。", "Do not hit faces or eyes, and do not hit hard.")]
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        p = plan(v)
        R, mid, side, low = p["R"], p["mid"], p["side"], p["R"] * 0.8
        head, body = (tuple(int(255 * c) for c in COLORS[v[q]]) for q in ("c_head", "c_mid"))
        L, g = v["handle"], v["grip"] / 2
        place, _k = Kit.fit([(-v["long"] / 2, -low - 1 - L), (v["long"] / 2, R)], width, height)
        Kit.polygon(painter, place, [(-g * 1.3, -low - 1 - L), (g * 1.3, -low - 1 - L), (g, -low - L + 17), (g, -low), (-g, -low), (-g, -low - L + 17)], body)
        Kit.polygon(painter, place, Kit.box(-g - 3.2, -R * 0.92 - 14, g + 3.2, -low), body)
        Kit.polygon(painter, place, Kit.box(-mid / 2, -R * 0.92, mid / 2, R * 0.92), body)
        step = (side - p["cap"]) / v["folds"]
        for s in (-1, 1):
            edge = [(0, low)]
            for i in range(v["folds"]):
                edge += [((i + 0.5) * step, R), ((i + 1) * step, low if i < v["folds"] - 1 else R * 0.96)]
            edge += [(side, R * 0.9)]
            Kit.polygon(painter, place, [(s * (mid / 2 + x), r) for x, r in edge] + [(s * (mid / 2 + x), -r) for x, r in edge[::-1]], head)
            for i in range(1, v["folds"]):
                Kit.polyline(painter, place, [(s * (mid / 2 + i * step), low), (s * (mid / 2 + i * step), -low)], tuple(int(c * 0.7) for c in head), 1)


class Tool_MakeToyHammer:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "toy_hammer.png"), "MenuText": "ピコピコハンマー作成",
                "ToolTip": "たたくと縮む、じゃばら付きのおもちゃのハンマーを作ります。頭の大きさ、山の数、柄の長さと色を決められ、鳴き笛を入れる穴があきます"}

    def Activated(self):
        dlg = ToyHammerDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("ピコピコハンマー作成", "Squeaky Toy Hammer"), "ToyHammer", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeToyHammer", Tool_MakeToyHammer())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Tableware/MakeSpongeHolder.py
"""スポンジ入れ。置く・シンクのふちに掛ける・蛇口に掛ける。水の切れる穴があく。箱の底が z = 0"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

STAND, EDGE, TAP = range(3)
COLORS = ((0.94, 0.94, 0.92), (0.35, 0.36, 0.38), (0.55, 0.75, 0.88), (0.70, 0.85, 0.70), (0.95, 0.75, 0.70))


def plan(v):
    p = dict(v)
    w = p["wall"] = 2.4
    p["W"] = v["long"] + 2 * v["play"] + 2 * w + (v["brush"] + w if v["split"] else 0.0)
    p["D"] = v["thick"] + 2 * v["play"] + 2 * w
    p["H"] = v["high"] * 0.72
    return p


def build(v, step=None):
    p = plan(v)
    W, D, H, w = p["W"], p["D"], p["H"], p["wall"]
    body = Kit.tub(W, D, H, w, w, 8)
    parts, cuts = [], []
    if v["split"]:                                   # ブラシや洗剤の仕切り
        parts.append(Part.makeBox(w, D - 2, H * 0.8, vec(W / 2 - w - v["brush"] - w, -D / 2 + 1, 0.5)))
    lift = 8.0 if v["kind"] == STAND else 0.0
    if lift:                                         # 下に風を通す足
        parts += [Part.makeCylinder(5, lift + 1, vec(x, y, -lift)) for x in (-W / 2 + 12, W / 2 - 12) for y in (-D / 2 + 8, D / 2 - 8)]
    if v["kind"] == EDGE:                            # シンクのふちに掛けるかぎ
        th, out, deep = 3.0, v["edge"] + 0.8, 28.0
        for x in (-W * 0.3, W * 0.3):
            ring = [(D / 2 - 1, H - 22), (D / 2 - 1, H + th), (D / 2 + out + th, H + th), (D / 2 + out + th, H - deep), (D / 2 + out, H - deep), (D / 2 + out, H), (D / 2, H), (D / 2, H - 22)]
            ring = [vec(x - 9, y, z) for y, z in ring]
            hook = Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(18, 0, 0))
            if hook.Volume < 0:
                hook.reverse()
            parts.append(hook)
    if v["kind"] == TAP:                             # 蛇口の首をはさむ C の輪
        ring = Kit.hook_ring(v["tap"] / 2 + 0.2, 3.2, 120, 18, -90)                          # 口は奥（+y）へ向ける
        ring.translate(vec(0, D / 2 + v["tap"] / 2 + 2.8, H - 18))
        parts += [ring, Part.makeBox(14, 4, 18, vec(-7, D / 2 - 1, H - 18))]
    body = Kit.join(body, parts)
    n = max(2, int((W - 16) / 12))                   # 底の長い穴
    for i in range(n):
        x = -W / 2 + 10 + (W - 20) * i / (n - 1)
        if v["split"] and abs(x - (W / 2 - w - v["brush"] - w / 2)) < 5:
            continue
        cuts.append(Kit.slab(x - 2.5, -D / 2 + 7, 5, D - 14, w + 2, 2.4).translated(vec(0, 0, -1)))
    m = max(2, int((W - 24) / 16))                   # 前の壁のたての穴
    for i in range(m):
        x = -W / 2 + 16 + (W - 32) * i / (m - 1)
        cut = Kit.slab(x - 3.5, 8, 7, H - 18, w + 2, 3.4)
        cut.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
        cuts.append(cut.translated(vec(0, -D / 2 + w + 1, 0)))
    if v["kind"] == STAND:                           # 切り欠き。スポンジをつまみやすく
        cuts.append(Part.makeCylinder(H * 0.3, w + 2, vec(0, -D / 2 - 1, H + H * 0.1), vec(0, 1, 0)))
    body = Kit.carve(body, cuts)
    color = COLORS[v["color"]]
    rows = [("Sponge_Holder", t("スポンジ入れ", "Sponge holder"), body, color)]
    if v["tray"] and v["kind"] == STAND:             # 水受けの皿
        tray = Kit.tub(W + 14, D + 14, 9, 2.2, 2.0, 10).translated(vec(0, 0, -lift - 2.0))
        rows.append(("Sponge_Tray", t("水受けの皿", "Drip tray"), tray, tuple(c * 0.88 for c in color)))
    if v["show"]:
        x0 = -W / 2 + w + v["play"]
        rows.append(("Sponge_Sponge", t("スポンジ（見本）", "Sponge (for display)"), Kit.slab(x0, -v["thick"] / 2, v["long"], v["thick"], v["high"], 6).translated(vec(0, 0, w)), (0.98, 0.86, 0.35)))
    return rows


class SpongeHolderDialog(Kit.KitDialog):
    PICTURE = (400, 300)

    def __init__(self, parent=None):
        super(SpongeHolderDialog, self).__init__(t("スポンジ入れ作成", "Sponge Holder"), parent)
        self.combo_kind = self.combo(t("置き方:", "Placement:"), [t("台に置く（足つき）", "Standing (with feet)"), t("シンクのふちに掛ける", "Hang on the sink edge"), t("蛇口に掛ける", "Clip onto the faucet")])
        self.spin_long = self.spin(t("スポンジの長さ:", "Sponge length:"), 110, 50, 200, 5)
        self.spin_thick = self.spin(t("スポンジの厚さ:", "Sponge thickness:"), 35, 10, 80, 5)
        self.spin_high = self.spin(t("スポンジの高さ（立てたとき）:", "Sponge height (standing):"), 70, 30, 120, 5)
        self.spin_play = self.spin(t("まわりのすき間:", "Clearance around it:"), 3, 1, 10, 0.5)
        self.chk_split = self.check(t("ブラシや洗剤の仕切りを付ける", "Add a section for a brush or soap"))
        self.spin_brush = self.spin(t("仕切りの幅:", "Section width:"), 40, 20, 90, 5)
        self.spin_edge = self.spin(t("シンクのふちの厚さ:", "Sink edge thickness:"), 12, 1, 50, 1)
        self.spin_tap = self.spin(t("蛇口の太さ:", "Faucet diameter:"), 25, 12, 60, 1)
        self.chk_tray = self.check(t("水受けの皿も作る（台に置くとき）", "Also make a drip tray (standing)"), True)
        self.combo_color = self.combo(t("色:", "Color:"), [t("白", "White"), t("濃い灰色", "Dark grey"), t("水色", "Light blue"), t("うす緑", "Light green"), t("うすい赤", "Light red")])
        self.chk_show = self.check(t("スポンジも作る（見本）", "Also make the sponge (for display)"))
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "long": self.spin_long.value(), "thick": self.spin_thick.value(), "high": self.spin_high.value(), "play": self.spin_play.value(), "split": self.chk_split.isChecked(), "brush": self.spin_brush.value(), "edge": self.spin_edge.value(), "tap": self.spin_tap.value(),
                "tray": self.chk_tray.isChecked(), "color": self.combo_color.currentIndex(), "show": self.chk_show.isChecked()}

    def status(self):
        v = self.values()
        self.spin_brush.setEnabled(v["split"])
        self.spin_edge.setEnabled(v["kind"] == EDGE)
        self.spin_tap.setEnabled(v["kind"] == TAP)
        self.chk_tray.setEnabled(v["kind"] == STAND)
        p = plan(v)
        lines = ["<b>" + t(f"幅 {p['W']:.0f} × 奥行き {p['D']:.0f} × 高さ {p['H']:.0f} mm", f"{p['W']:.0f} x {p['D']:.0f} x {p['H']:.0f} mm") + "</b>", t("底と前に、水の切れる穴があきます。", "Water drains through slots in the base and front.")]
        notes = [t("ぬめりが付いたら、中性洗剤で洗ってください。熱湯で変形する樹脂（PLA など）があります。", "Wash it with mild detergent when slimy. Some plastics such as PLA warp in hot water.")]
        if v["kind"] == TAP:
            notes.append(t("重い物は入れないでください。蛇口に力がかかります。", "Do not put heavy items in it. They strain the faucet."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        p = plan(v)
        W, H, w, tone = p["W"], p["H"], p["wall"], tuple(int(255 * c) for c in COLORS[v["color"]])
        up = {EDGE: 30, TAP: 50}.get(v["kind"], 0)
        place, _k = Kit.fit([(-W / 2 - 10, -12), (W / 2 + 10, max(v["high"] + 6, H + up))], width, height)
        if v["kind"] == EDGE:
            Kit.polygon(painter, place, Kit.box(-W / 2 - 40, H - 40, W / 2 + 40, H), (205, 210, 216), None)
        if v["kind"] == TAP:
            Kit.polygon(painter, place, Kit.box(-v["tap"] / 2, -12, v["tap"] / 2, H + 60), (205, 210, 216))
        x0 = -W / 2 + w + v["play"]
        Kit.polygon(painter, place, Kit.box(x0, w, x0 + v["long"], w + v["high"]), (250, 220, 90))
        Kit.polygon(painter, place, Kit.box(-W / 2, 0, W / 2, H), tone)
        m = max(2, int((W - 24) / 16))
        for i in range(m):
            x = -W / 2 + 16 + (W - 32) * i / (m - 1)
            Kit.polygon(painter, place, Kit.box(x - 3.5, 8, x + 3.5, H - 10), (250, 220, 90) if x0 < x < x0 + v["long"] else (250, 250, 250))
        if v["kind"] == EDGE:
            for x in (-W * 0.3, W * 0.3):
                Kit.polygon(painter, place, Kit.box(x - 9, H - 22, x + 9, H + 3), tone)
        elif v["kind"] == STAND:
            for x in (-W / 2 + 12, W / 2 - 12):
                Kit.polygon(painter, place, Kit.box(x - 5, -8, x + 5, 0), tone)
            if v["tray"]:
                Kit.polygon(painter, place, Kit.box(-W / 2 - 7, -10, W / 2 + 7, -1), tuple(int(c * 0.88) for c in tone))
        else:
            Kit.polygon(painter, place, Kit.box(-v["tap"] / 2 - 3, H - 18, v["tap"] / 2 + 3, H), tone)


class Tool_MakeSpongeHolder:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "sponge_holder.png"), "MenuText": "スポンジ入れ作成",
                "ToolTip": "台所のスポンジ入れを作ります。台に置く・シンクのふちに掛ける・蛇口に掛けるの3種類。水の切れる穴があき、ブラシの仕切りと水受けの皿も付けられます"}

    def Activated(self):
        dlg = SpongeHolderDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("スポンジ入れ作成", "Sponge Holder"), "SpongeHolder", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeSpongeHolder", Tool_MakeSpongeHolder())

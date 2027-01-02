# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Goods/MakeBrushCase.py
"""トイレブラシのケース。丸・四角・すみに置く形。底の水受け皿は外して洗える。床が z = 0"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

ROUND, SQUARE, CORNER = range(3)
COLORS = ((0.95, 0.95, 0.93), (0.30, 0.31, 0.33), (0.60, 0.75, 0.82), (0.86, 0.78, 0.68), (0.62, 0.76, 0.62))


def shell(kind, r, high, z=0.0):
    """ケースの形の柱。r = 内接する円の半径"""
    if kind == ROUND:
        return Part.makeCylinder(r, high, vec(0, 0, z))
    if kind == SQUARE:
        return Kit.slab(-r, -r, 2 * r, 2 * r, high, 0.28 * r).translated(vec(0, 0, z))
    # すみに置く形: 奥の2面はまっすぐで、手前が丸い
    c = 6 * (1 - math.sqrt(0.5))
    path = [("line", (r, 0)), ("line", (r, r - 6)), ("arc", (r - c, r - c), (r - 6, r)), ("line", (0, r)), ("arc", (-r * math.sqrt(0.5), -r * math.sqrt(0.5)), (r, 0))]
    face = Kit.make_face(path)
    return face.extrude(vec(0, 0, high)).translated(vec(0, 0, z))


def build(v, step=None):
    k, H, w, color = v["kind"], v["high"], 2.6, COLORS[v["color"]]
    r = v["d"] / 2 + 5                               # 内側の半径
    body = shell(k, r + w, H)
    body = Kit.carve(body, [shell(k, r, H, w)])
    cuts = []
    if v["vent"]:                                    # 下のほうに風の通る穴
        n = 8
        for i in range(n):
            a = 2 * math.pi * (i + 0.5) / n
            if k == CORNER and -0.35 < a < math.pi / 2 + 0.35:
                continue
            hole = Kit.slab(-4, 0, 8, 26, r * 0.9 + w, 3.9)
            hole.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
            hole.translate(vec(0, -r * 0.55, 26))
            hole.rotate(vec(0, 0, 0), vec(0, 0, 1), math.degrees(a) + 90)
            cuts.append(hole)
    if v["front"]:                                   # 前を低くして、取り出しやすく
        cut = Part.makeCylinder(r * 0.72, 3 * r, vec(0, 0, H + r * 0.05), vec(0, -1, 0))
        if k == CORNER:
            cut.rotate(vec(0, 0, 0), vec(0, 0, 1), -45)
        cuts.append(cut)
    if cuts:
        body = Kit.carve(body, cuts)
    rows = [("Brush_Case", t("トイレブラシのケース", "Toilet brush case"), body, color)]
    if v["tray"]:                                    # 外して洗える皿。まん中の高い所にブラシをのせて、水を下へ落とす
        q = r - 1.2
        dish = Kit.carve(shell(k, q, 20), [shell(k, q - 2, 20, 2)])
        rest = Part.makeCylinder(min(0.45 * q, 14), 12, vec(0, 0, 1))
        ribs = [Part.makeBox(1.68 * q, 2.4, 11, vec(-0.84 * q, -1.2, 1)), Part.makeBox(2.4, 1.68 * q, 11, vec(-1.2, -0.84 * q, 1))]
        rows.append(("Brush_Tray", t("水受けの皿（外して洗える）", "Drip tray (removable)"), Kit.join(dish, [rest] + ribs).translated(vec(0, 0, w)), tuple(c * 0.85 for c in color)))
    if v["lid"]:                                     # 柄の通る穴のあいたふた。2つに割れない1枚で、ブラシを抜く前に外す
        top = shell(k, r + w, 2.6)
        skirt = Kit.carve(shell(k, r - 0.5, 9), [shell(k, r - 2.7, 11, -1)])
        slot = [Part.makeCylinder(v["pole"] / 2 + 1.5, 40, vec(0, 0, -20)), Part.makeBox(v["pole"] + 3, 3 * r, 40, vec(-v["pole"] / 2 - 1.5, -3 * r, -20))]
        if k == CORNER:
            slot[1].rotate(vec(0, 0, 0), vec(0, 0, 1), -45)
        cover = Kit.carve(Kit.join(top, [skirt.translated(vec(0, 0, -8.5))]), slot)
        cover.translate(vec(2 * (r + w) + 14, 0, 8.5))
        rows.append(("Brush_Lid", t("ふた（柄の通るみぞ付き）", "Lid (with a slot for the handle)"), cover, color))
    return rows


class BrushCaseDialog(Kit.KitDialog):
    PICTURE = (340, 360)

    def __init__(self, parent=None):
        super(BrushCaseDialog, self).__init__(t("トイレブラシケース作成", "Toilet Brush Case"), parent)
        self.combo_kind = self.combo(t("形:", "Shape:"), [t("丸", "Round"), t("四角", "Square"), t("すみに置く形", "Corner")])
        self.spin_d = self.spin(t("ブラシの頭の太さ:", "Brush head diameter:"), 85, 40, 160, 5)
        self.spin_high = self.spin(t("ケースの高さ:", "Case height:"), 150, 70, 350, 10)
        self.chk_vent = self.check(t("風の通る穴をあける", "Add ventilation holes"), True)
        self.chk_front = self.check(t("前を低くする", "Lower the front"), True)
        self.chk_tray = self.check(t("外して洗える水受けの皿を付ける", "Add a removable drip tray"), True)
        self.chk_lid = self.check(t("ふたを付ける（中を隠す）", "Add a lid (hides the brush)"))
        self.spin_pole = self.spin(t("ブラシの柄の太さ:", "Brush handle diameter:"), 20, 8, 40, 1)
        self.combo_color = self.combo(t("色:", "Color:"), [t("白", "White"), t("濃い灰色", "Dark grey"), t("水色", "Light blue"), t("ベージュ", "Beige"), t("うす緑", "Light green")])
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "d": self.spin_d.value(), "high": self.spin_high.value(), "vent": self.chk_vent.isChecked(), "front": self.chk_front.isChecked() and not self.chk_lid.isChecked(), "tray": self.chk_tray.isChecked(), "lid": self.chk_lid.isChecked(), "pole": self.spin_pole.value(), "color": self.combo_color.currentIndex()}

    def status(self):
        v = self.values()
        self.chk_front.setEnabled(not v["lid"])
        self.spin_pole.setEnabled(v["lid"])
        if v["lid"] and v["pole"] + 3 > v["d"] - 12:
            return [], [t("柄が太すぎて、ふたが作れません。", "The handle is too thick for a lid.")], False
        W = v["d"] + 10 + 5.2
        lines = ["<b>" + t(f"幅 {W:.0f} mm、高さ {v['high']:.0f} mm", f"{W:.0f} mm wide, {v['high']:.0f} mm high") + "</b>"]
        if v["lid"]:
            lines.append(t("ふたは、みぞに柄を通して、上からかぶせます。", "Slide the handle into the slot and set the lid on top."))
        notes = [t("使ったあとは、ブラシの水を切ってから入れてください。皿はときどき、トイレ用の洗剤で洗います。", "Shake the brush dry first. Wash the tray now and then with toilet cleaner.")]
        if v["high"] > 1.9 * W:
            notes.append(t("背が高いので、倒れやすくなります。底に重りを入れるか、低くしてください。", "It is tall and may tip over. Add weight at the bottom or make it lower."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        r, H, tone = v["d"] / 2 + 7.6, v["high"], tuple(int(255 * c) for c in COLORS[v["color"]])
        place, _k = Kit.fit([(-1.5 * r, 0), (1.5 * r, H * 1.75)], width, height)
        Kit.polygon(painter, place, Kit.box(-8, 30, 8, H * 1.72), (244, 246, 248))
        Kit.polygon(painter, place, Kit.circle(0, 24 + v["d"] * 0.4, v["d"] * 0.42, 40), (232, 238, 244))
        ring = [(-r, 0), (r, 0), (r, H)]
        if v["front"]:
            ring += [(0.72 * r * math.cos(a), H - 0.72 * r * math.sin(a)) for a in (math.pi * i / 16 for i in range(17))]
        Kit.polygon(painter, place, ring + [(-r, H)], tone)
        if v["vent"]:
            for x in (-0.6 * r, 0, 0.6 * r):
                Kit.polygon(painter, place, Kit.box(x - 4, 26, x + 4, 52), (120, 126, 134))
        if v["tray"]:
            Kit.polyline(painter, place, [(-r + 4, 22), (r - 4, 22)], (120, 126, 134), 1)
        if v["lid"]:
            Kit.polygon(painter, place, Kit.box(-r, H, r, H + 3), tuple(int(c * 0.9) for c in tone))


class Tool_MakeBrushCase:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "brush_case.png"), "MenuText": "トイレブラシケース作成",
                "ToolTip": "トイレブラシを立てて入れるケースを作ります。丸・四角・すみに置く形の3種類。風の通る穴、外して洗える水受けの皿、柄の通るふたを付けられます"}

    def Activated(self):
        dlg = BrushCaseDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("トイレブラシケース作成", "Toilet Brush Case"), "BrushCase", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeBrushCase", Tool_MakeBrushCase())

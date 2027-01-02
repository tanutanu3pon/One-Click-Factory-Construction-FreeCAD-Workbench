# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Tableware/MakeRetortSqueezer.py
"""レトルト絞りカッター。袋の口を切って、すき間に通して中身を絞り出す。袋は z の向きに通り、幅が x"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

SLIT, ROLL = range(2)
COLORS = ((0.90, 0.30, 0.25), (0.95, 0.70, 0.20), (0.30, 0.55, 0.80), (0.94, 0.94, 0.92), (0.30, 0.31, 0.33))


def build(v, step=None):
    W, gap, color = v["wide"] + 6, v["gap"], COLORS[v["color"]]
    if v["kind"] == SLIT:                            # 片側があいた、コの字の棒。横から袋を差しこんで引く
        deep, end, high = 26.0, 16.0, 16.0           # 奥行き y、つなぎ目の長さ、高さ
        x0, x1 = -W / 2 - end, W / 2 + 4
        L = x1 - x0 + (34 if v["cutter"] else 0)
        xs = x0 - (34 if v["cutter"] else 0)
        body = Kit.slab(xs, -deep / 2, L, deep, high, 8)
        body = Kit.soften(body, [e for e in body.Edges if abs(e.BoundBox.ZMax - e.BoundBox.ZMin) < 1e-6], 2.0)
        mouth = [vec(-W / 2, y, z) for y, z in ((-gap / 2 - 5, -0.5), (gap / 2 + 5, -0.5), (gap / 2, 6), (gap / 2, high + 1), (-gap / 2, high + 1), (-gap / 2, 6))]
        cuts = [Part.Face(Part.makePolygon(mouth + mouth[:1])).extrude(vec(W + 20, 0, 0))]     # 下が広い口
        if v["cutter"]:                              # 刃のすき間: 袋のふちを通すみぞと、ななめに差しこむ刃のみぞ
            cx = xs + 15
            cuts += [Part.makeBox(1.6, 15, high + 2, vec(cx - 0.8, -deep / 2 - 1, -1))]
            slot = Part.makeBox(v["blade_w"] + 0.4, v["blade_t"] + 0.25, high - 3, vec(-(v["blade_w"] + 0.4) / 2, -(v["blade_t"] + 0.25) / 2, 3))
            slot.rotate(vec(0, 0, 0), vec(0, 0, 1), 40)
            cuts.append(slot.translated(vec(cx, -deep / 2 + 11, 0)))
        body = Kit.carve(body, cuts)
        return [("Squeezer_Body", t("絞りカッター", "Pouch squeezer"), body, color)]
    # 巻き取る棒: 割れ目に袋の下をはさみ、つまみを回して巻く
    r = v["rod"] / 2
    rod = Part.makeCylinder(r, W + 14, vec(-W / 2 - 4, 0, r), vec(1, 0, 0))
    rod = Kit.carve(rod, [Part.makeBox(W + 12, gap, 4 * r, vec(-W / 2 - 5, -gap / 2, -r))])
    knob = Kit.slab(0, -17, 30, 34, 7, 8)            # つまみ
    knob.translate(vec(W / 2 + 8, 0, r - 3.5))
    return [("Squeezer_Body", t("巻き取り棒", "Winding key"), Kit.join(rod, [knob]), color)]


class RetortSqueezerDialog(Kit.KitDialog):
    PICTURE = (400, 280)

    def __init__(self, parent=None):
        super(RetortSqueezerDialog, self).__init__(t("レトルト絞りカッター作成", "Pouch Squeezer and Cutter"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("すき間に通して絞る", "Pull through a slit"), t("棒に巻いて絞る", "Wind around a key")])
        self.spin_wide = self.spin(t("袋の幅:", "Pouch width:"), 135, 40, 250, 5)
        self.spin_gap = self.spin(t("すき間（袋2枚分の厚さより少し広く）:", "Slit (a little more than two layers):"), 1.2, 0.4, 4, 0.1, decimals=2)
        self.chk_cutter = self.check(t("袋の口を切るカッターを付ける", "Add a cutter for opening pouches"), True)
        self.spin_blade = self.spin(t("刃の幅（折る刃カッターの替刃など）:", "Blade width (snap-off blade etc.):"), 9, 6, 20, 0.5)
        self.spin_bt = self.spin(t("刃の厚さ:", "Blade thickness:"), 0.4, 0.2, 1.0, 0.05, decimals=2)
        self.spin_rod = self.spin(t("棒の太さ:", "Key diameter:"), 11, 7, 20, 0.5)
        self.combo_color = self.combo(t("色:", "Color:"), [t("赤", "Red"), t("黄色", "Yellow"), t("青", "Blue"), t("白", "White"), t("黒", "Black")])
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "wide": self.spin_wide.value(), "gap": self.spin_gap.value(), "cutter": self.chk_cutter.isChecked(), "blade_w": self.spin_blade.value(), "blade_t": self.spin_bt.value(), "rod": self.spin_rod.value(), "color": self.combo_color.currentIndex()}

    def status(self):
        v = self.values()
        slit = v["kind"] == SLIT
        self.chk_cutter.setEnabled(slit)
        for box in (self.spin_blade, self.spin_bt):
            box.setEnabled(slit and v["cutter"])
        self.spin_rod.setEnabled(not slit)
        if not slit and v["gap"] > v["rod"] - 4:
            return [], [t("棒に対して、すき間が広すぎます。", "The slit is too wide for the key.")], False
        notes = ["<b>" + t("やけどに注意: 温めた袋は熱いので、ミトンやふきんで持ってください。", "Burn risk: heated pouches are hot. Hold them with mitts or a cloth.") + "</b>"]
        if slit:
            lines = [t("口を切った袋を、横から差しこみます。上の口を皿へ向けて、袋の下から口へ向かって動かします。", "Slide the opened pouch in from the side, aim it at the plate and move the tool from the bottom up to the opening.")]
            if v["cutter"]:
                lines.append(t("カッターは、みぞに袋のはしを通して横へ引きます。刃は別に買って、接着剤で留めます。", "To cut, run the pouch edge through the groove. Buy a blade separately and glue it in."))
                notes.append(t("刃のみぞに指を入れないでください。子どもの手の届かない所に置いてください。", "Keep fingers out of the blade groove and keep it away from children."))
        else:
            lines = [t("袋の下のはしを割れ目にはさみ、つまみを回して、口のほうへ巻いていきます。", "Slip the pouch bottom into the slit and turn the knob to wind toward the opening.")]
        notes.append(t("食べ物にふれる所は、食品に使える材料で作り、よく洗ってください。", "Use food-safe material where it touches food and wash it well."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        W, tone = v["wide"] + 6, tuple(int(255 * c) for c in COLORS[v["color"]])
        place, _k = Kit.fit([(-W / 2 - 52, -75), (W / 2 + 42, 62)], width, height)
        w = v["wide"] / 2
        Kit.polygon(painter, place, [(-w, -70), (w, -70), (w, 52), (w * 0.3, 58), (-w, 52)], (226, 200, 150))
        Kit.polygon(painter, place, [(-w + 6, 12), (w - 6, 12), (w - 6, 44), (-w + 6, 44)], (196, 120, 50), None)
        if v["kind"] == SLIT:
            x0 = -W / 2 - 16 - (34 if v["cutter"] else 0)
            Kit.polygon(painter, place, Kit.box(x0, -8, W / 2 + 4, 8), tone)
            if v["cutter"]:
                cx = x0 + 15
                Kit.polygon(painter, place, Kit.box(cx - 0.8, -8, cx + 0.8, 8), (255, 255, 255), None)
                Kit.polygon(painter, place, [(cx - 5, -3), (cx - 3, -5), (cx + 5, 3), (cx + 3, 5)], (190, 196, 204))
            for x in (-w * 0.6, 0, w * 0.6):
                Kit.polygon(painter, place, [(x - 4, 16), (x + 4, 16), (x, 24)], (255, 255, 255), None)
        else:
            r = v["rod"] / 2
            Kit.polygon(painter, place, Kit.box(-W / 2 - 4, -r, W / 2 + 10, r), tone)
            Kit.polygon(painter, place, Kit.box(W / 2 + 8, -17, W / 2 + 38, 17), tone)
            Kit.polyline(painter, place, [(-W / 2 - 4, 0), (W / 2 + 7, 0)], (255, 255, 255), 2)


class Tool_MakeRetortSqueezer:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "retort_squeezer.png"), "MenuText": "レトルト絞りカッター作成",
                "ToolTip": "カレーなどのレトルト袋の中身を、きれいに絞り出す道具を作ります。すき間に袋を通して引く物（口を切るカッター付き）と、棒に巻いて絞る物の2種類です"}

    def Activated(self):
        dlg = RetortSqueezerDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("レトルト絞りカッター作成", "Pouch Squeezer and Cutter"), "RetortSqueezer", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeRetortSqueezer", Tool_MakeRetortSqueezer())

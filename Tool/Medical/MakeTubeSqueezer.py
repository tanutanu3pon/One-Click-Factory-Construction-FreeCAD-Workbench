# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakeTubeSqueezer.py
"""軟膏や歯みがきのチューブを、最後まで絞り出す道具を作る"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.96, 0.66, 0.34)
SLIDE, KEY = range(2)


def plan(v):
    p = dict(v)
    p["slot"] = v["tube"] + 3.0                      # すき間の長さ
    return p


def slide(p):
    """細いすき間にチューブの端を通し、口のほうへ滑らせる"""
    w, high, gap = p["slot"], p["high"], p["gap"]
    long, deep = w + 12, 18.0
    body = Kit.slab(-long / 2, -deep / 2, long, deep, high, 6)
    wings = [Kit.slab(s * (long / 2 + 5) - 11, -13, 22, 26, high, 8) for s in (-1, 1)]                                  # 指を掛ける所
    body = Kit.join(body, wings)
    wide = gap + 5.0                                 # 入口は広く、だんだん狭くする
    funnel = Part.makeLoft([Kit.rounded(0, 0, w + 2, wide, 1.5, -0.01), Kit.rounded(0, 0, w, gap + 0.02, 0.3, high * 0.55)], True, True)
    return Kit.carve(body, [funnel, Part.makeBox(w, gap, high + 2, vec(-w / 2, -gap / 2, -1))])


def key(p):
    """棒のすき間にチューブの端をはさみ、回して巻き取る。寝かせて印刷する（棒の向きが x）"""
    w, gap, r = p["slot"], p["gap"], 5.5
    flat = 2 * r * 0.8                               # 上下を平らにして、寝かせて印刷できるようにする
    rod = Part.makeCylinder(r, w + 10, vec(0, 0, flat / 2), vec(1, 0, 0)).common(Part.makeBox(w + 12, 4 * r, flat, vec(-1, -2 * r, 0)))
    grip = Kit.slab(-24, -19, 26, 38, flat, 10)
    body = Kit.join(rod, [grip])
    return Kit.carve(body, [Part.makeBox(w, gap, flat + 2, vec(8, -gap / 2, -1)), Part.makeCylinder(5, flat + 2, vec(-13, 0, -1))])


def build(p, step=None):
    shape = slide(p) if p["kind"] == SLIDE else key(p)
    return [("TubeSqueezer", t("チューブ絞り", "Tube squeezer"), shape, COLOR)]


class TubeSqueezerDialog(Kit.KitDialog):
    PICTURE = (420, 220)

    def __init__(self, parent=None):
        super(TubeSqueezerDialog, self).__init__(t("チューブ絞り作成", "Tube Squeezer"), parent)
        self.combo_kind = self.combo(t("形:", "Shape:"), [t("滑らせて絞る形", "Slide"), t("回して巻き取る形", "Winding key")])
        self.spin_tube = self.spin(t("チューブの端の幅:", "Width of the tube end:"), 35, 12, 80, 1)
        self.spin_gap = self.spin(t("すき間（チューブの端の厚さより少し広く）:", "Slit (slightly wider than the tube end):"), 1.6, 0.8, 4, 0.1)
        self.spin_high = self.spin(t("滑らせる形の厚さ:", "Thickness of the slide:"), 14, 8, 30, 1)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "tube": self.spin_tube.value(), "gap": self.spin_gap.value(), "high": self.spin_high.value()}

    def status(self):
        v = self.values()
        self.spin_high.setEnabled(v["kind"] == SLIDE)
        p = plan(v)
        about = (t("広いほうの口からチューブの端を通し、口のほうへ滑らせます。", "Push the tube end in from the wide side and slide towards the cap."), t("すき間にチューブの端をはさみ、つまみを回して巻き取ります。", "Put the tube end in the slit and turn the handle to wind it up."))[v["kind"]]
        notes = []
        if v["gap"] < 1.2:
            notes.append(t("すき間が狭いと、印刷したときにふさがることがあります。", "A narrow slit may close up when printed."))
        return ["<b>" + t(f"幅 {v['tube']:.0f} mm までのチューブに使えます。", f"For tubes up to {v['tube']:.0f} mm wide.") + "</b>", about], notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        w, gap, orange, white = p["slot"], p["gap"], (245, 168, 87), (255, 255, 255)
        if p["kind"] == SLIDE:
            long = w + 12
            place, _k = Kit.fit([(-long / 2 - 16, -13), (long / 2 + 16, 13)], width, height)
            for s in (-1, 1):
                Kit.polygon(painter, place, Kit.box(s * (long / 2 + 5) - 11, -13, s * (long / 2 + 5) + 11, 13), orange)
            Kit.polygon(painter, place, Kit.box(-long / 2, -9, long / 2, 9), orange)
            Kit.polygon(painter, place, Kit.box(-w / 2, -gap / 2, w / 2, gap / 2), white)
            return
        place, _k = Kit.fit([(-24, -19), (w + 10, 19)], width, height)
        Kit.polygon(painter, place, Kit.box(0, -5.5, w + 10, 5.5), orange)
        Kit.polygon(painter, place, Kit.box(-24, -19, 2, 19), orange)
        Kit.polygon(painter, place, Kit.circle(-13, 0, 5), white)
        Kit.polygon(painter, place, Kit.box(8, -gap / 2, 8 + w, gap / 2), white)


class Tool_MakeTubeSqueezer:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "tube_squeezer.png"), "MenuText": "チューブ絞り作成",
                "ToolTip": "軟膏や歯みがきのチューブを最後まで絞り出す道具を作ります。滑らせて絞る形と、回して巻き取る形から選べます"}

    def Activated(self):
        dlg = TubeSqueezerDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("チューブ絞り作成", "Tube Squeezer"), "TubeSqueezer", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeTubeSqueezer", Tool_MakeTubeSqueezer())

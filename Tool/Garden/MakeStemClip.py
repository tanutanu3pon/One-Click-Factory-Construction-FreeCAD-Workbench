# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakeStemClip.py
"""茎を支柱に留めるクリップを作る。支柱には強くはまり、茎はゆるく囲む"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.44, 0.68, 0.38)


def plan(v):
    p = dict(v)
    p["r1"], p["r2"] = v["pole"] / 2 + 0.1, v["stem"] / 2 + 1.0
    p["far"] = p["r1"] + p["r2"] + v["wall"] + 1.0   # 2つの輪の中心の間
    p["long"] = p["far"] + p["r1"] + p["r2"] + 2 * v["wall"]
    return p


def one(p):
    """支柱側の口は -x、茎側の口は +x を向く"""
    pole = Kit.hook_ring(p["r1"], p["wall"], 110.0, p["high"])
    stem = Kit.hook_ring(p["r2"], max(1.2, p["wall"] * 0.7), p["open"], p["high"], 180.0).translated(vec(p["far"], 0, 0))
    a, b = p["r1"] + p["wall"] * 0.5, p["far"] - p["r2"] - p["wall"] * 0.35
    web = Part.makeBox(b - a, min(p["r1"], p["r2"]) * 1.0, p["high"], vec(a, -min(p["r1"], p["r2"]) * 0.5, 0))
    return Kit.carve(Kit.join(pole, [stem, web]), [Part.makeCylinder(p["r1"], p["high"] + 2, vec(0, 0, -1)), Part.makeCylinder(p["r2"], p["high"] + 2, vec(p["far"], 0, -1))])


def build(p, step=None):
    shape, out = one(p), []
    row = max(1, int(round(math.sqrt(p["count"]))))
    wide = 2 * max(p["r1"], p["r2"]) + 2 * p["wall"] + 4
    for i in range(p["count"]):
        out.append((f"StemClip_{i + 1}", t(f"クリップ {i + 1}", f"Clip {i + 1}"), shape.translated(vec((i // row) * (p["long"] + 5), (i % row) * wide, 0)), COLOR))
    return out


class StemClipDialog(Kit.KitDialog):
    PICTURE = (400, 240)

    def __init__(self, parent=None):
        super(StemClipDialog, self).__init__(t("茎クリップ作成", "Plant Clips"), parent)
        self.spin_pole = self.spin(t("支柱の太さ:", "Pole diameter:"), 11, 4, 30, 0.5)
        self.spin_stem = self.spin(t("茎の太さ:", "Stem diameter:"), 12, 4, 50, 1)
        self.spin_wall = self.spin(t("厚さ:", "Thickness:"), 2.2, 1.4, 5, 0.2)
        self.spin_high = self.spin(t("幅（支柱の向き）:", "Width along the pole:"), 8, 4, 25, 1)
        self.spin_open = self.spin(t("茎を入れる口の開き:", "Opening for the stem:"), 90, 40, 160, 5, "°", 0)
        self.spin_count = self.whole(t("個数:", "Number:"), 6, 1, 30)
        self.start()

    def values(self):
        return {"pole": self.spin_pole.value(), "stem": self.spin_stem.value(), "wall": self.spin_wall.value(), "high": self.spin_high.value(), "open": self.spin_open.value(), "count": self.spin_count.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"1個 {p['long']:.0f} × {2 * max(p['r1'], p['r2']) + 2 * v['wall']:.0f} × {v['high']:.0f} mm を {v['count']} 個", f"{v['count']} clip(s), {p['long']:.0f} x {2 * max(p['r1'], p['r2']) + 2 * v['wall']:.0f} x {v['high']:.0f} mm each") + "</b>",
                 t("園芸用の支柱は、8・11・16・20 mm がよく使われます。", "Common garden stakes are 8, 11, 16 and 20 mm thick."), t("茎は育つと太くなるので、少し大きめの輪にします。", "Stems get thicker as they grow, so leave some room.")]
        return lines, [t("PLA は割れやすいので、PETG か TPU が向いています。", "PETG or TPU is better than PLA, which cracks easily.")], True

    def paint(self, painter, width, height):
        p = plan(self.values())
        far, r1, r2 = p["far"], p["r1"], p["r2"]
        m = max(r1, r2) + p["wall"]
        place, _k = Kit.fit([(-r1 - p["wall"], -m), (far + r2 + p["wall"], m)], width, height)
        green = (128, 190, 112)
        Kit.polygon(painter, place, Kit.box(r1, -min(r1, r2) * 0.5, far - r2, min(r1, r2) * 0.5), green)
        for x, r, w, half, turn in ((0.0, r1, p["wall"], 55.0, 0.0), (far, r2, max(1.2, p["wall"] * 0.7), p["open"] / 2, 180.0)):
            line = [(x + (r + w / 2) * math.cos(math.radians(a)), (r + w / 2) * math.sin(math.radians(a))) for a in [turn - 180 + half + (360 - 2 * half) * i / 48 for i in range(49)]]
            Kit.polygon(painter, place, Kit.ribbon(line, w), green)
        Kit.polygon(painter, place, Kit.circle(0, 0, p["pole"] / 2), (190, 176, 150))
        Kit.polygon(painter, place, Kit.circle(far, 0, p["stem"] / 2), (92, 150, 80))


class Tool_MakeStemClip:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "stem_clip.png"), "MenuText": "茎クリップ作成",
                "ToolTip": "茎を支柱に留めるクリップを、まとめて作ります。支柱には強くはまり、茎はゆるく囲みます"}

    def Activated(self):
        dlg = StemClipDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("茎クリップ作成", "Plant Clips"), "StemClip", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeStemClip", Tool_MakeStemClip())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakeTrellis.py
"""つる植物やミニトマトを支える、土に差す支柱（トレリス）を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.36, 0.52, 0.36)
LADDER, FAN, HOOP = range(3)


def plan(v):
    p = dict(v)
    p["low"] = v["wide"] * (0.28 if v["style"] == FAN else 1.0)                           # 扇形の、根元の幅
    return p


def bars(p):
    """帯の中心の線の一覧。z = 0 の土の面が y = 0"""
    h, w, b, n = p["tall"], p["wide"] / 2, p["bar"], p["steps"]
    out = []
    if p["style"] == FAN:
        m = p["ribs"]
        for i in range(m):
            f = i / (m - 1) * 2 - 1
            out.append([(f * p["low"] / 2, -1.0), (f * p["low"] / 2, h * 0.08), (f * (w - b / 2), h - b / 2)])
        for j in range(n):
            y = h * (0.25 + 0.75 * j / (n - 1)) - b / 2 if n > 1 else h * 0.6
            x = (p["low"] / 2 + (w - b / 2 - p["low"] / 2) * (y - h * 0.08) / (h * 0.92 - b / 2)) + b / 2
            out.append([(-x, y), (x, y)])
        return out
    x = w - b / 2
    if p["style"] == HOOP:
        r = x
        top = h - b / 2 - r
        out.append([(-x, -1.0), (-x, top)] + [(r * math.cos(math.radians(a)), top + r * math.sin(math.radians(a))) for a in range(172, 7, -8)] + [(x, top), (x, -1.0)])
        h = top + b / 2
    else:
        out += [[(-x, -1.0), (-x, h)], [(x, -1.0), (x, h)]]
        for i in range(1, p["ribs"] - 1):            # たての中桟
            q = -x + 2 * x * i / (p["ribs"] - 1)
            out.append([(q, h * 0.12), (q, h - b / 2)])
    for j in range(n):
        y = h * 0.12 + (h * 0.88 - b / 2) * j / max(1, n - 1)
        out.append([(-x - b / 2, y), (x + b / 2, y)])
    return out


def legs(p):
    """土に差す足の輪郭"""
    b, x = p["bar"] * 0.6, (p["low"] if p["style"] == FAN else p["wide"] - p["bar"]) / 2
    deep = p["deep"]
    return [[(s * x - b, 1), (s * x - b, -deep + 2.5 * b), (s * x, -deep), (s * x + b, -deep + 2.5 * b), (s * x + b, 1)] for s in (-1, 1)]


def build(p, step=None):
    thick = p["thick"]
    parts = [Kit.plate(Kit.ribbon(line, p["bar"]), thick) for line in bars(p)] + [Kit.plate(ring, thick) for ring in legs(p)]
    return [("Trellis", t("トレリス", "Trellis"), Kit.join(parts[0], parts[1:]), COLOR)]


class TrellisDialog(Kit.KitDialog):
    PICTURE = (340, 380)

    def __init__(self, parent=None):
        super(TrellisDialog, self).__init__(t("トレリス作成", "Trellis"), parent)
        self.combo_style = self.combo(t("形:", "Shape:"), [t("はしご", "Ladder"), t("扇", "Fan"), t("アーチ", "Arch")], 1)
        self.spin_wide = self.spin(t("いちばん広い所の幅:", "Largest width:"), 120, 30, 240, 5)
        self.spin_tall = self.spin(t("土から上の高さ:", "Height above the soil:"), 150, 50, 350, 5)
        self.spin_deep = self.spin(t("土に差す深さ:", "Depth in the soil:"), 45, 20, 120, 5)
        self.spin_ribs = self.whole(t("たての棒の数:", "Upright bars:"), 5, 2, 9)
        self.spin_steps = self.whole(t("横の棒の数:", "Cross bars:"), 4, 1, 12)
        self.spin_bar = self.spin(t("棒の幅:", "Bar width:"), 5, 2.5, 15, 0.5)
        self.spin_thick = self.spin(t("厚さ:", "Thickness:"), 4, 2, 10, 0.5)
        self.start()

    def values(self):
        return {"style": self.combo_style.currentIndex(), "wide": self.spin_wide.value(), "tall": self.spin_tall.value(), "deep": self.spin_deep.value(), "ribs": self.spin_ribs.value(), "steps": self.spin_steps.value(),
                "bar": self.spin_bar.value(), "thick": self.spin_thick.value()}

    def status(self):
        v = self.values()
        self.spin_ribs.setEnabled(v["style"] != HOOP)
        lines = ["<b>" + t(f"大きさ {v['wide']:.0f} × {v['tall'] + v['deep']:.0f} × {v['thick']:g} mm", f"Size {v['wide']:.0f} x {v['tall'] + v['deep']:.0f} x {v['thick']:g} mm") + "</b>"]
        notes, good = [], True
        p = plan(v)
        if v["style"] == HOOP and v["tall"] < v["wide"] / 2 + 10:
            notes.append(t("アーチには、高さが足りません。幅の半分より 10 mm 以上高くしてください。", "An arch needs more height: at least half the width plus 10 mm."))
            good = False
        if v["style"] != HOOP and v["ribs"] > 2 and p["low"] / (v["ribs"] - 1) < v["bar"] + (0.5 if v["style"] == FAN else 4):
            notes.append(t("たての棒が多すぎて、根元でくっつきます。", "There are too many upright bars; they merge at the base."))
            good = v["style"] == FAN
        if v["tall"] + v["deep"] > 220:
            notes.append(t("長いので、プリンターの台に斜めに置くなど、収まるか確かめてください。", "It is long. Check that it fits your print bed, diagonally if needed."))
        notes.append(t("平らに置いて印刷します。大きく育つ植物や風の強い所には、市販の支柱も一緒に使ってください。", "Print it flat. For large plants or windy places, use garden stakes as well."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        w = p["wide"] / 2
        place, _k = Kit.fit([(-w, -p["deep"]), (w, p["tall"])], width, height)
        green = (120, 164, 116)
        Kit.polygon(painter, place, Kit.box(-w, -p["deep"], w, 0), (176, 146, 116), None)
        for ring in legs(p) + [Kit.ribbon(line, p["bar"]) for line in bars(p)]:
            Kit.polygon(painter, place, ring, green)


class Tool_MakeTrellis:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "trellis.png"), "MenuText": "トレリス作成",
                "ToolTip": "つる植物を支える、土に差す支柱を作ります。はしご・扇・アーチの形から選べます"}

    def Activated(self):
        dlg = TrellisDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("トレリス作成", "Trellis"), "Trellis", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeTrellis", Tool_MakeTrellis())

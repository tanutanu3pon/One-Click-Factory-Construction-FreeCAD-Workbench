# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Garden/MakePlantLabel.py
"""植物の名前を書いた、土に差すラベルを作る。名前を区切って書くと、まとめて作れる"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.96, 0.95, 0.90), (0.20, 0.42, 0.26))
ROUNDED, LEAF, OVAL = range(3)


def names(v):
    """区切りは、読点・カンマ・改行・空白の2つ以上"""
    rows = [v["text"]]
    for mark in ("、", "，", ",", "\n", "/"):
        rows = [b for a in rows for b in a.split(mark)]
    return [a.strip() for a in rows if a.strip()][:24] or [""]


def head(v):
    """名札の輪郭。中心が原点"""
    w, h = v["wide"] / 2, v["tall"] / 2
    if v["style"] == OVAL:
        return [(w * math.cos(math.radians(a)), h * math.sin(math.radians(a))) for a in range(0, 360, 6)]
    if v["style"] == LEAF:                           # 両端のとがった葉
        side = [(w * math.cos(math.radians(a)), h * math.sin(math.radians(a)) ** 1.25) for a in range(0, 181, 6)]
        return side + [(-x, -y) for x, y in side[1:-1]]
    r = min(4.0, h * 0.6)
    return [(s * (w - r) + r * math.cos(math.radians(k)), q * (h - r) + r * math.sin(math.radians(k))) for s, q, k0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)) for k in range(k0, k0 + 91, 18)]


def stake(v):
    """土に差す足の輪郭。先がとがる"""
    s, top, low = v["leg"] / 2, -v["tall"] / 2 + min(3.0, v["tall"] * 0.2), -v["tall"] / 2 - v["long"]
    return [(-s, top), (-s * 0.8, low + 2.5 * s), (0, low), (s * 0.8, low + 2.5 * s), (s, top)]


def build(v, step=None):
    thick, out = v["thick"], []
    rows = names(v)
    for i, name in enumerate(rows):
        body = Kit.join(Kit.plate(head(v), thick), [Kit.plate(stake(v), thick)])
        solids = Kit.text_solids(name, v["wide"] * (0.68 if v["style"] != ROUNDED else 0.86), v["tall"] * (0.50 if v["style"] != ROUNDED else 0.66), 0.8) if name else []
        x = i * (v["wide"] + 4)
        if solids and v["carved"]:
            body = Kit.carve(body, [s.translated(vec(0, 0, thick - 0.6)) for s in solids])
        out.append((f"PlantLabel_{i + 1}", t(f"ラベル {name}", f"Label {name}"), body.translated(vec(x, 0, 0)), COLORS[0]))
        if solids and not v["carved"]:
            out.append((f"PlantLabel_Text_{i + 1}", t(f"文字 {name}", f"Text {name}"), Part.makeCompound([s.translated(vec(x, 0, thick)) for s in solids]), COLORS[1]))
        if step:
            step(10 + 85 * (i + 1) // len(rows))
    return out


def plan(v):
    return v


class PlantLabelDialog(Kit.KitDialog):
    PICTURE = (360, 320)

    def __init__(self, parent=None):
        super(PlantLabelDialog, self).__init__(t("植物ラベル作成", "Plant Labels"), parent)
        self.edit_text = self.line(t("名前（「、」で区切ると、まとめて作れます）:", "Names (separate with commas):"), t("例: トマト、バジル、ミント", "e.g. Tomato, Basil, Mint"), t("トマト、バジル、ミント", "Tomato, Basil, Mint"), 200)
        self.combo_style = self.combo(t("名札の形:", "Label shape:"), [t("角の丸い四角", "Rounded rectangle"), t("葉っぱ", "Leaf"), t("だ円", "Ellipse")])
        self.spin_wide = self.spin(t("名札の幅:", "Label width:"), 60, 20, 150, 5)
        self.spin_tall = self.spin(t("名札の高さ:", "Label height:"), 22, 10, 80, 1)
        self.spin_long = self.spin(t("土に差す足の長さ:", "Stake length:"), 75, 20, 200, 5)
        self.spin_leg = self.spin(t("足の幅:", "Stake width:"), 10, 5, 30, 1)
        self.spin_thick = self.spin(t("厚さ:", "Thickness:"), 2.4, 1.2, 6, 0.2)
        self.chk_carved = self.check(t("文字を彫る（オフなら浮き出し）", "Engrave the text (off = raised)"))
        self.start()

    def values(self):
        return {"text": self.edit_text.text(), "style": self.combo_style.currentIndex(), "wide": self.spin_wide.value(), "tall": self.spin_tall.value(), "long": self.spin_long.value(), "leg": self.spin_leg.value(),
                "thick": self.spin_thick.value(), "carved": self.chk_carved.isChecked()}

    def status(self):
        v = self.values()
        n = len(names(v))
        lines = ["<b>" + t(f"{n} 枚・1枚 {v['wide']:.0f} × {v['tall'] + v['long']:.0f} mm", f"{n} label(s), {v['wide']:.0f} x {v['tall'] + v['long']:.0f} mm each") + "</b>", t("浮き出しの文字は、そこから色を変えて印刷すると、読みやすくなります。", "Change the filament color at the raised text to make it easy to read.")]
        return lines, [t("日なたで長く使うなら、PLA より PETG か ASA が長持ちします。", "For long use in the sun, PETG or ASA lasts longer than PLA.")], True

    def paint(self, painter, width, height):
        v = self.values()
        place, _k = Kit.fit([(-v["wide"] / 2, v["tall"] / 2), (v["wide"] / 2, -v["tall"] / 2 - v["long"])], width, height)
        cream = (244, 241, 228)
        Kit.polygon(painter, place, stake(v), cream)
        Kit.polygon(painter, place, head(v), cream)
        from Core.QtCompat import QtCore, QtGui
        painter.setPen(QtGui.QPen(QtGui.QColor(40, 90, 54)))
        a, b = place((-v["wide"] / 2, v["tall"] / 2)), place((v["wide"] / 2, -v["tall"] / 2))
        painter.drawText(QtCore.QRectF(a.x(), a.y(), b.x() - a.x(), b.y() - a.y()), QtCore.Qt.AlignCenter, names(v)[0])


class Tool_MakePlantLabel:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "plant_label.png"), "MenuText": "植物ラベル作成",
                "ToolTip": "植物の名前を書いた、土に差すラベルを作ります。名前を「、」で区切って並べると、まとめて作れます"}

    def Activated(self):
        dlg = PlantLabelDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("植物ラベル作成", "Plant Labels"), "PlantLabel", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePlantLabel", Tool_MakePlantLabel())

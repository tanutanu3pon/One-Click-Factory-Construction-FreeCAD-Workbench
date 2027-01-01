# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Art/MakeDualText.py
"""右から見た文字と、左から見た文字が違う、ふしぎな立体を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.94, 0.44, 0.36), (0.28, 0.32, 0.40))


def pairs(v):
    """文字の組。長さが違うときは、短いほうを ■ で埋める"""
    a, b = [v[k].replace(" ", "").replace("　", "").strip()[:16] for k in ("one", "two")]
    n = max(len(a), len(b))
    return list(zip(a.ljust(n, "■"), b.ljust(n, "■")))


def plan(v):
    p = dict(v)
    p["pairs"] = pairs(v)
    p["wide"] = v["high"] * v["slim"] / 100          # 文字の幅
    p["pitch"] = p["wide"] * math.sqrt(2) + v["gap"]
    return p


def letter(ch, wide, high, turn):
    """立てた文字を、奥へ長く伸ばした柱。turn だけ回した向きから見ると、ch に見える"""
    deep = wide * 3.0
    if ch == "■":
        body = Part.makeBox(wide, deep, high, vec(-wide / 2, -deep / 2, 0))
    else:
        solids = Kit.text_solids(ch, wide * 4, high, deep)
        body = solids[0] if len(solids) == 1 else solids[0].multiFuse(solids[1:])
        box = body.BoundBox                          # どの文字も、同じ幅と高さにそろえる
        body = body.translated(vec(-(box.XMin + box.XMax) / 2, -box.YMin, -deep / 2))
        body = body.transformGeometry(Kit.stretch(wide / max(box.XLength, high * 0.16), high / max(box.YLength, 0.1), 1.0))
        body.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
    body.rotate(vec(0, 0, 0), vec(0, 0, 1), turn)
    return body


def block(a, b, p):
    """2つの柱の重なり。宙に浮いた所は、細い柱で下へつなぐ"""
    shape = letter(a, p["wide"], p["high"], 45.0).common(letter(b, p["wide"], p["high"], -45.0))
    if shape.isNull() or not shape.Solids:
        raise ValueError(t(f"「{a}」と「{b}」は重なる所がなく、立体にできません。", f"\"{a}\" and \"{b}\" do not overlap, so no solid can be made."))
    posts = []
    for one in shape.Solids:
        box = one.BoundBox
        if box.ZMin > 0.6:
            c = one.CenterOfMass
            posts.append(Part.makeCylinder(0.8, c.z + 0.5, vec(c.x, c.y, -0.5)))
    return shape, posts


def build(p, step=None):
    n, thick = len(p["pairs"]), 4.0
    w = p["pitch"] * n + 6.0
    base = Kit.slab(-w / 2, -p["pitch"] / 2 - 2, w, p["pitch"] + 4, thick, 4)
    out, posts = [], []
    for i, (a, b) in enumerate(p["pairs"]):
        x = p["pitch"] * (i - (n - 1) / 2)
        shape, more = block(a, b, p)
        out.append((f"DualText_{i + 1}", t(f"文字 {a}／{b}", f"Letters {a}/{b}"), shape.translated(vec(x, 0, thick - 0.3)), COLORS[0]))
        posts += [q.translated(vec(x, 0, thick - 0.3)) for q in more]
        if step:
            step(10 + 85 * (i + 1) // n)
    return [("DualText_Base", t("台", "Base"), Kit.join(base, posts), COLORS[1])] + out


class DualTextDialog(Kit.KitDialog):
    PICTURE = (460, 220)

    def __init__(self, parent=None):
        super(DualTextDialog, self).__init__(t("見る向きで変わる文字作成", "Two-Way Illusion Text"), parent)
        self.edit_one = self.line(t("右から見た文字:", "Text seen from the right:"), "", "LOVE", 16)
        self.edit_two = self.line(t("左から見た文字:", "Text seen from the left:"), "", "HOPE", 16)
        self.spin_high = self.spin(t("文字の高さ:", "Letter height:"), 35, 15, 100, 1)
        self.spin_slim = self.spin(t("文字の幅（高さに対して）:", "Letter width (relative to height):"), 75, 40, 120, 5, " %", 0)
        self.spin_gap = self.spin(t("文字と文字の間:", "Gap between letters:"), 1.5, 0, 20, 0.5)
        self.start()

    def values(self):
        return {"one": self.edit_one.text(), "two": self.edit_two.text(), "high": self.spin_high.value(), "slim": self.spin_slim.value(), "gap": self.spin_gap.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        n = len(p["pairs"])
        if not n:
            return [], [t("文字を入れてください。", "Enter some text.")], False
        lines = ["<b>" + t(f"{n} 文字・長さ {p['pitch'] * n + 6:.0f} mm", f"{n} letters, {p['pitch'] * n + 6:.0f} mm long") + "</b>", t("斜め右と斜め左の 45° から見ると、それぞれの文字に見えます。まっすぐ前から見ると、読めない形です。", "Each text appears when seen at 45° from its side. From the front it is unreadable."),
                 t("動画のこつ: 回る台に載せて、ゆっくり回しながら撮ります。望遠で遠くから撮ると、文字がはっきり切り替わります。", "Video idea: film it on a slow turntable. From a distance with zoom the letters switch clearly.")]
        notes = [t("太くて単純な字（カタカナ・アルファベットの大文字）が向いています。線の離れた字は、細い柱で台につなぎます。", "Bold, simple capitals work best. Loose strokes are tied to the base with thin posts.")]
        a, b = [v[k].replace(" ", "").replace("　", "") for k in ("one", "two")]
        if len(a) != len(b):
            notes.append(t("文字の数が違うので、足りない所は四角の柱になります。", "The texts differ in length, so solid blocks fill the gaps."))
        if p["pitch"] * n + 6 > 220:
            notes.append(t("長いので、プリンターに収まるか確かめてください。", "It is long. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        n = max(1, len(p["pairs"]))
        place, _k = Kit.fit([(0, 0), (n, 2.3)], width, height)
        from Core.QtCompat import QtCore, QtGui
        for row, (k, color) in enumerate(((1, (240, 150, 136)), (0, (150, 190, 226)))):
            for i in range(len(p["pairs"])):
                Kit.polygon(painter, place, Kit.box(i + 0.06, row * 1.2, i + 0.94, row * 1.2 + 1.0), color)
                a, b = place((i, row * 1.2 + 1.0)), place((i + 1, row * 1.2))
                painter.setPen(QtGui.QPen(QtGui.QColor(40, 44, 60)))
                painter.drawText(QtCore.QRectF(a.x(), a.y(), b.x() - a.x(), b.y() - a.y()), QtCore.Qt.AlignCenter, p["pairs"][i][k])


class Tool_MakeDualText:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "dual_text.png"), "MenuText": "見る向きで変わる文字作成",
                "ToolTip": "右から見た文字と、左から見た文字が違う、ふしぎな立体を作ります。名前やメッセージを2つ入れられます"}

    def Activated(self):
        dlg = DualTextDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("見る向きで変わる文字作成", "Two-Way Illusion Text"), "DualText", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeDualText", Tool_MakeDualText())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/TextStamp/MakeClockDial.py
"""時計の文字盤。中心が原点、表が上（+z）、12時が +y"""
import math

import FreeCADGui
import Part

import Core.Charm as Charm
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

ARABIC, ROMAN, KANJI, BARS, DOTS = range(5)
ROUND, SQUARE, EIGHT = range(3)
ROMANS = ("XII", "I", "II", "III", "IIII", "V", "VI", "VII", "VIII", "IX", "X", "XI")
KANJIS = ("十二", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一")
COLORS = ((0.97, 0.97, 0.95), (0.15, 0.16, 0.18), (0.72, 0.52, 0.34), (0.20, 0.32, 0.50), (0.80, 0.28, 0.26), (0.88, 0.72, 0.36))


def border(v, r):
    """外形の輪郭。r = 中心から辺までの長さ"""
    if v["shape"] == ROUND:
        return ("round", 0, 0, r)
    if v["shape"] == EIGHT:
        q = r / math.cos(math.pi / 8)
        return Charm.polygon([(q * math.cos(math.pi * (i + 0.5) / 4), q * math.sin(math.pi * (i + 0.5) / 4)) for i in range(8)])
    c = 0.12 * r
    k = c * (1 - math.sqrt(0.5))
    return [("line", (r - c, -r)), ("arc", (r - k, -r + k), (r, -r + c)), ("line", (r, r - c)), ("arc", (r - k, r - k), (r - c, r)), ("line", (-r + c, r)), ("arc", (-r + k, r - k), (-r, r - c)), ("line", (-r, -r + c)), ("arc", (-r + k, -r + k), (-r + c, -r)), ("line", (r - c, -r))]


def spots(v):
    """文字の位置: [(何時, x, y, 中心からの向き)]"""
    R = v["d"] / 2
    inside = R - v["rim"] - (0.075 * R if v["minute"] else 0.02 * R)
    r = inside - 0.13 * R
    return [(h, r * math.sin(math.pi * h / 6), r * math.cos(math.pi * h / 6), 30 * h) for h in range(12) if not v["four"] or h % 3 == 0]


def marks(v, high):
    """数字と目盛りの立体（下の面が z = 0）"""
    R, out = v["d"] / 2, []
    big = 0.20 * R * v["size"] / 100
    for h, x, y, a in spots(v):
        if v["num"] in (ARABIC, ROMAN, KANJI):
            text = (str(h or 12), ROMANS[h], KANJIS[h])[v["num"]]
            for s in Kit.text_solids(text, big * 1.55, big, high, big / (0.92 if v["num"] == KANJI else 0.74)):           # どの数字も、同じ大きさの文字にする
                if v["turn"]:
                    s.rotate(vec(0, 0, 0), vec(0, 0, 1), -a)
                out.append(s.translated(vec(x, y, 0)))
        elif v["num"] == BARS:
            w, L = (0.060 if h % 3 == 0 else 0.032) * R, 0.20 * R * v["size"] / 100
            s = Part.makeBox(w, L, high, vec(-w / 2, -L / 2, 0))
            s.rotate(vec(0, 0, 0), vec(0, 0, 1), -a)
            out.append(s.translated(vec(x, y, 0)))
        else:
            out.append(Part.makeCylinder((0.058 if h % 3 == 0 else 0.036) * R * v["size"] / 100, high, vec(x, y, 0)))
    if v["minute"]:
        r1 = R - v["rim"] - 0.015 * R
        for i in range(60):
            L, w = (0.055 * R, 0.014 * R) if i % 5 == 0 else (0.032 * R, 0.007 * R)
            s = Part.makeBox(w, L, high, vec(-w / 2, r1 - L, 0))
            s.rotate(vec(0, 0, 0), vec(0, 0, 1), -6 * i)
            out.append(s)
    if v["text"].strip():
        out += [s.translated(vec(0, 0.30 * R, 0)) for s in Kit.text_solids(v["text"], 0.62 * R, 0.085 * R, high)]
    return out


def hands(v):
    """針3本。軸の穴は、時計の機械に合わせる"""
    R, th, out = v["d"] / 2, 1.2, []
    for name, label, L, w, hole in (("Clock_Hour", t("短い針", "Hour hand"), 0.48 * R, 0.062 * R, 5.1), ("Clock_Minute", t("長い針", "Minute hand"), 0.72 * R, 0.046 * R, 3.4)):
        w = max(w, 3.0)
        ring = [(-w * 0.28, -0.14 * R), (w * 0.28, -0.14 * R), (w * 0.5, L * 0.55), (0, L), (-w * 0.5, L * 0.55)]
        body = Kit.join(Kit.plate(ring, th), [Part.makeCylinder(hole / 2 + 2.2, th)])
        out.append((name, label, Kit.carve(body, [Part.makeCylinder(hole / 2, th + 2, vec(0, 0, -1))])))
    w = max(0.012 * R, 1.0)
    body = Kit.join(Part.makeBox(w, 0.98 * R, 1.0, vec(-w / 2, -0.2 * R, 0)), [Part.makeCylinder(2.4, 2.6)])
    out.append(("Clock_Second", t("秒針", "Second hand"), Kit.carve(body, [Part.makeCylinder(0.52, 1.7, vec(0, 0, -0.1))])))
    return out


def build(v, step=None):
    R, th = v["d"] / 2, v["thick"]
    base = Charm.flat(border(v, R), [], th)
    if v["rim"] > 0.5:                               # 高くしたふち
        base = Kit.join(base, [Charm.flat(border(v, R), [border(v, R - v["rim"])], v["rim_h"] + 0.5, th - 0.5)])
    cuts = [Part.makeCylinder(v["hole"] / 2, th + 20, vec(0, 0, -1))]
    if v["hang"]:                                    # 裏の、壁に掛けるための穴
        cuts += [Part.makeCylinder(4.0, th * 0.65 + 1, vec(0, 0.62 * R, -1)), Part.makeBox(4.0, 9, th * 0.65 + 1, vec(-2.0, 0.62 * R, -1))]
    high = v["deep"]
    letters = marks(v, high + (1.0 if v["cut"] else 0.0))
    for s in letters:
        s.translate(vec(0, 0, th - high if v["cut"] else th))
    color, ink = COLORS[v["color"]], COLORS[v["ink"]]
    rows = []
    if v["cut"]:
        base = Kit.carve(base, cuts + letters)
    else:
        base = Kit.carve(base, cuts)
        rows.append(("Clock_Marks", t("数字と目盛り", "Numerals and marks"), Part.makeCompound(letters), ink))
    rows.insert(0, ("Clock_Dial", t("文字盤", "Clock dial"), base, color))
    if v["hands"]:
        x = R + 14
        for name, label, s in hands(v):
            w = s.BoundBox.XLength
            rows.append((name, label, s.translated(vec(x + w / 2, -0.25 * R, 0)), ink if name != "Clock_Second" else (0.85, 0.15, 0.15)))
            x += w + 6
    return rows


class ClockDialDialog(Kit.KitDialog):
    PICTURE = (360, 360)

    def __init__(self, parent=None):
        super(ClockDialDialog, self).__init__(t("時計の文字盤作成", "Clock Dial"), parent)
        self.page(t("文字盤", "Dial"))
        self.combo_shape = self.combo(t("形:", "Shape:"), [t("丸", "Round"), t("四角", "Square"), t("八角", "Octagon")])
        self.spin_d = self.spin(t("大きさ（幅）:", "Size (width):"), 200, 40, 600, 10)
        self.spin_thick = self.spin(t("板の厚さ:", "Plate thickness:"), 3, 1.5, 15, 0.5)
        self.spin_hole = self.spin(t("中央の穴の直径:", "Center hole diameter:"), 8, 2, 30, 0.5)
        self.spin_rim = self.spin(t("ふちの幅（0 = なし）:", "Rim width (0 = none):"), 6, 0, 40, 1)
        self.spin_rim_h = self.spin(t("ふちの高さ:", "Rim height:"), 4, 1, 30, 1)
        self.chk_hang = self.check(t("裏に、壁に掛ける穴をあける", "Add a hanging hole at the back"))
        self.combo_color = self.combo(t("板の色:", "Dial color:"), self.names())
        self.page(t("数字", "Numerals"))
        self.combo_num = self.combo(t("数字の種類:", "Numerals:"), [t("数字（1, 2, 3）", "Arabic (1, 2, 3)"), t("ローマ数字（I, II, III）", "Roman (I, II, III)"), t("漢字（一、二、三）", "Kanji"), t("棒", "Bars"), t("丸い点", "Dots")])
        self.chk_four = self.check(t("12・3・6・9 だけにする", "Only 12, 3, 6 and 9"))
        self.chk_turn = self.check(t("数字を中心へ向ける", "Turn the numerals toward the center"))
        self.spin_size = self.spin(t("数字の大きさ:", "Numeral size:"), 100, 40, 150, 10, " %", 0)
        self.chk_minute = self.check(t("分の目盛りを付ける", "Add minute marks"), True)
        self.combo_cut = self.combo(t("数字の付け方:", "Numeral style:"), [t("盛り上げる", "Raised"), t("彫る", "Engraved")])
        self.spin_deep = self.spin(t("数字の高さ・深さ:", "Numeral height or depth:"), 1.2, 0.4, 5, 0.2)
        self.line_text = self.line(t("入れる文字（空ならなし）:", "Text (blank for none):"), t("例: Hori Lab", "e.g. Hori Lab"), "", 20)
        self.combo_ink = self.combo(t("数字の色:", "Numeral color:"), self.names(), 1)
        self.chk_hands = self.check(t("針も作る（短い針・長い針・秒針）", "Also make the hands"))
        self.start()

    @staticmethod
    def names():
        return [t("白", "White"), t("黒", "Black"), t("木の色", "Wood"), t("紺色", "Navy"), t("赤", "Red"), t("金色", "Gold")]

    def values(self):
        return {"shape": self.combo_shape.currentIndex(), "d": self.spin_d.value(), "thick": self.spin_thick.value(), "hole": self.spin_hole.value(), "rim": self.spin_rim.value(), "rim_h": self.spin_rim_h.value(), "hang": self.chk_hang.isChecked(), "color": self.combo_color.currentIndex(), "num": self.combo_num.currentIndex(), "four": self.chk_four.isChecked(),
                "turn": self.chk_turn.isChecked(), "size": self.spin_size.value(), "minute": self.chk_minute.isChecked(), "cut": self.combo_cut.currentIndex() == 1, "deep": self.spin_deep.value(), "text": self.line_text.text(), "ink": self.combo_ink.currentIndex(), "hands": self.chk_hands.isChecked()}

    def status(self):
        v = self.values()
        self.chk_turn.setEnabled(v["num"] in (ARABIC, ROMAN, KANJI))
        self.spin_rim_h.setEnabled(v["rim"] > 0.5)
        if v["rim"] > 0.25 * v["d"]:
            return [], [t("ふちの幅が広すぎます。", "The rim is too wide.")], False
        if v["cut"] and v["deep"] > v["thick"] - 0.6:
            return [], [t("彫る深さが、板の厚さに近すぎます。", "The engraving is too deep for the plate.")], False
        if v["hole"] > 0.25 * v["d"]:
            return [], [t("中央の穴が大きすぎます。", "The center hole is too large.")], False
        big = 0.20 * v["d"] / 2 * v["size"] / 100
        lines = ["<b>" + t(f"幅 {v['d']:g} mm、数字の高さ 約 {big:.1f} mm", f"{v['d']:g} mm wide, numerals about {big:.1f} mm high") + "</b>", t("市販の時計の機械（ムーブメント）を、裏から中央の穴に通して、ナットで留めます。", "Push a clock movement through the center hole from behind and fix it with its nut.")]
        notes = [t("機械によって、穴の直径と、留められる板の厚さが違います。先に測ってください。", "Hole size and maximum plate thickness depend on the movement. Measure it first.")]
        if v["d"] < 90 and v["num"] in (ARABIC, ROMAN, KANJI):
            notes.append(t("小さな数字は、3Dプリントでつぶれることがあります。", "Small numerals may not print clearly."))
        if v["hands"]:
            notes.append(t("針の穴は、短い針 5.1 mm・長い針 3.4 mm・秒針 1 mm です。機械の軸に合わせて、やすりで直してください。", "Hand holes are 5.1, 3.4 and 1 mm. File them to fit the shafts."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        R = v["d"] / 2
        place, k = Kit.fit([(-R, -R), (R, R)], width, height, 10)
        tone, ink = (tuple(int(255 * c) for c in COLORS[v[q]]) for q in ("color", "ink"))
        if v["cut"]:
            ink = tuple(int(c * 0.62) if sum(tone) > 260 else min(255, c + 70) for c in tone)
        Kit.polygon(painter, place, Charm.points(border(v, R)), tuple(int(c * 0.9) for c in tone))
        if v["rim"] > 0.5:
            Kit.polygon(painter, place, Charm.points(border(v, R - v["rim"])), tone)
        big = 0.20 * R * v["size"] / 100
        for h, x, y, a in spots(v):
            if v["num"] in (ARABIC, ROMAN, KANJI):
                text = (str(h or 12), ROMANS[h], KANJIS[h])[v["num"]]
                Kit.words(painter, place, k, x, y, big * 1.55, big * 1.15, text, ink)
            elif v["num"] == BARS:
                w, L, q = (0.060 if h % 3 == 0 else 0.032) * R / 2, big / 2, math.radians(a)
                Kit.polygon(painter, place, [(x + i * math.cos(q) + j * math.sin(q), y - i * math.sin(q) + j * math.cos(q)) for i, j in ((-w, -L), (w, -L), (w, L), (-w, L))], ink, None)
            else:
                Kit.polygon(painter, place, Kit.circle(x, y, (0.058 if h % 3 == 0 else 0.036) * R * v["size"] / 100, 24), ink, None)
        if v["minute"]:
            r1 = R - v["rim"] - 0.015 * R
            for i in range(60):
                a, L = math.pi * i / 30, 0.055 * R if i % 5 == 0 else 0.032 * R
                Kit.polyline(painter, place, [(r1 * math.sin(a), r1 * math.cos(a)), ((r1 - L) * math.sin(a), (r1 - L) * math.cos(a))], ink, 2 if i % 5 == 0 else 1)
        if v["text"].strip():
            Kit.words(painter, place, k, 0, 0.30 * R, 0.62 * R, 0.1 * R, v["text"].strip(), ink)
        for L, w, a in ((0.48 * R, 5, 305), (0.72 * R, 3, 60)):
            q = math.radians(a)
            Kit.polyline(painter, place, [(0, 0), (L * math.sin(q), L * math.cos(q))], ink if v["hands"] else (190, 194, 202), w)
        Kit.polygon(painter, place, Kit.circle(0, 0, v["hole"] / 2, 30), (255, 255, 255))


class Tool_MakeClockDial:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "clock_dial.png"), "MenuText": "時計の文字盤作成",
                "ToolTip": "掛け時計や置き時計の文字盤を作ります。数字・ローマ数字・漢字・棒・点から選べ、盛り上げるか彫るかを決められます。分の目盛り、ふち、好きな文字、針も付けられます"}

    def Activated(self):
        dlg = ClockDialDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("時計の文字盤作成", "Clock Dial"), "ClockDial", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeClockDial", Tool_MakeClockDial())

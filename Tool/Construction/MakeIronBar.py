# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeIronBar.py
"""鉄棒。高さのちがう棒をならべる。棒の向きが x"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PlayKit as Play
import Core.RoadKit as Road
from Core.MakeKit import t, vec

LOW, MIDDLE, FOUR, HIGH, PARALLEL = range(5)
SETS = ((900, 1000, 1100), (1100, 1300, 1450), (900, 1100, 1300, 1450), (1900, 2100), (700,))
POST = 60.5


def heights(text):
    """「900, 1000, 1100」から高さの並び。読めないときは空"""
    out = []
    for one in text.replace("、", ",").replace("，", ",").replace(" ", ",").split(","):
        if one.strip():
            try:
                out.append(float(one))
            except ValueError:
                return []
    return out if out and all(300 <= q <= 2600 for q in out) and len(out) <= 12 else []


def posts_of(v):
    """(x, 柱の高さ) の列"""
    h, w = v["bars"], v["wide"]
    n = len(h)
    return [((i - n / 2) * w, max(h[max(i - 1, 0):i + 1] if i < n else h[-1:]) + 60) for i in range(n + 1)]


def build(v, step=None):
    color, d, rows = Play.PAINTS[v["paint"]], v["d"], []
    spots = posts_of(v)
    sides = (-v["gap"] / 2, v["gap"] / 2) if v["kind"] == PARALLEL else (0.0,)
    parts, caps, bars, posts = [], [], [], []
    for y in sides:
        for x, h in spots:
            parts.append(Play.pipe((x, y, Play.DEEP), (x, y, h), POST))
            caps.append(Part.makeSphere(POST / 2, vec(x, y, h)))
            posts.append((x, y, POST))
        for (a, _ha), (b, _hb), h in zip(spots, spots[1:], v["bars"]):
            bars.append(Play.pipe((a, y, h), (b, y, h), d))
    rows += [("Play_Frame", t("柱", "Posts"), Play.many(parts + caps), color), ("Bar_Rod", t("にぎり棒", "Bars"), Play.many(bars), Road.STEEL)]
    if v["board"] and v["kind"] != PARALLEL:         # さか上がりの練習用の、反った板。いちばん低い棒の前に置く
        i = min(range(len(v["bars"])), key=lambda q: v["bars"][q])
        x, h = (spots[i][0] + spots[i + 1][0]) / 2, v["bars"][i]
        R, top = 1.05 * h, 0.95 * h
        turn = math.acos(1 - top / R)
        ring = Play.ribbon([(R * math.sin(turn * q / 14), 20 + R * (1 - math.cos(turn * q / 14))) for q in range(15)], -20, 0)
        w = min(600.0, v["wide"] - 300)
        made = Play.wall(ring, -w / 2, w / 2)
        rib = [(0, 0), (R * math.sin(turn) + 20, 0), (R * math.sin(turn) + 20, 0.9 * top)] + [(R * math.sin(turn * q / 14) + 2, max(0.0, R * (1 - math.cos(turn * q / 14)) - 2)) for q in range(12, 0, -1)]
        legs = [Play.wall(rib, s * (w / 2 - 20) - 15, s * (w / 2 - 20) + 15) for s in (-1, 1)]
        for q in [made] + legs:
            q.rotate(vec(0, 0, 0), vec(0, 0, 1), 90)
            q.translate(vec(x, 150, 0))
        rows += [("Bar_Board", t("さか上がりの板", "Practice board"), made, Play.PAINTS[2] if v["paint"] != 2 else Play.PAINTS[1]), ("Bar_Leg", t("板の脚", "Board legs"), Play.many(legs), Play.WOOD)]
    return Play.ground(rows, v, posts, *BarDialog.room(None, v))


class BarDialog(Play.PlayDialog):
    def __init__(self, parent=None):
        super(BarDialog, self).__init__(t("鉄棒を作る", "Horizontal Bars"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("低い鉄棒（3連）", "Low bars (3 in a row)"), t("中くらいの鉄棒（3連）", "Middle bars (3 in a row)"), t("低～中（4連）", "Low to middle (4 in a row)"), t("高い鉄棒（懸垂用）", "High bars (pull-ups)"), t("平行棒", "Parallel bars")])
        self.line_high = self.line(t("棒の高さ（mm、コンマで区切る）:", "Bar heights (mm, separated by commas):"), "900, 1000, 1100", "900, 1000, 1100", 60)
        self.spin_wide = self.spin(t("棒1本の長さ（柱の間）:", "Bar length (between posts):"), 1800, 800, 3000, 100, decimals=0)
        self.spin_d = self.spin(t("にぎり棒の太さ:", "Bar diameter:"), 28, 20, 42, 1, decimals=0)
        self.spin_gap = self.spin(t("2本の間（平行棒）:", "Distance between the bars (parallel):"), 500, 350, 700, 10, decimals=0)
        self.chk_board = self.check(t("さか上がりの練習用の板も作る", "Also make a practice board for pullovers"))
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.tail(2)

    def pick(self, *_args):
        k = self.combo_kind.currentIndex()
        self.line_high.setText(", ".join(str(q) for q in SETS[k]))
        self.spin_wide.setValue(2400 if k == PARALLEL else 1800)
        self.refresh()

    def values(self):
        return dict(self.common(), kind=self.combo_kind.currentIndex(), bars=heights(self.line_high.text()), wide=self.spin_wide.value(), d=self.spin_d.value(), gap=self.spin_gap.value(), board=self.chk_board.isChecked())

    def refused(self, v):
        self.spin_gap.setEnabled(v["kind"] == PARALLEL)
        self.chk_board.setEnabled(v["kind"] != PARALLEL)
        if not v["bars"]:
            return t("棒の高さは、300～2600 の数字を、コンマで区切って入れてください（12本まで）。", "Enter bar heights from 300 to 2600 separated by commas (up to 12).")
        if v["board"] and v["kind"] != PARALLEL and min(v["bars"]) > 1500:
            return t("板は、高さ 1.5 m までの棒に付けられます。", "The board works with bars up to 1.5 m high.")
        return ""

    def room(self, v):
        x = len(v["bars"]) * v["wide"] / 2 + 30
        y = v["gap"] / 2 + 30 if v["kind"] == PARALLEL else 30.0
        far = 150 + 1.05 * min(v["bars"]) if v["board"] and v["kind"] != PARALLEL else y
        return (-x, x, -y, max(y, far)), max(v["bars"])

    def notes(self, v):
        h = v["bars"]
        lines = ["<b>" + t(f"{len(h)} 本、全体の長さ {len(h) * v['wide'] / 1000:.1f} m", f"{len(h)} bars, {len(h) * v['wide'] / 1000:.1f} m long in total") + "</b>"]
        if v["kind"] != PARALLEL and max(h) < 1700:
            lines.append(t("高さの目安: 低学年は 90～110 cm、高学年は 120～145 cm。胸くらいの高さが練習しやすいです。", "Typical heights: 90 to 110 cm for ages 6 to 9, 120 to 145 cm for ages 10 to 12. Chest height is easiest to practice on."))
        notes = []
        if v["d"] > 32:
            notes.append(t("子どもの手には太すぎます。28 mm くらいがにぎりやすいです。", "Too thick for children's hands. About 28 mm is easy to grip."))
        if v["wide"] > 2400:
            notes.append(t("長い棒はたわみます。太くするか、柱の間をせまくしてください。", "Long bars bend. Use a thicker bar or bring the posts closer."))
        return lines, notes

    def sketch(self, v):
        color, spots = Play.PAINTS[v["paint"]], posts_of(v)
        rows = []
        for x, h in spots:
            if v["foot"]:
                rows.append((Kit.box(x - 200, -550, x + 200, -50), Road.DARK))
            rows.append(Play.stroke((x, 0), (x, h), POST * 1.1, color))
        rows += [Play.stroke((a + 30, h), (b - 30, h), 34, (0.6, 0.62, 0.66)) for (a, _x), (b, _y), h in zip(spots, spots[1:], v["bars"])]
        if v["board"] and v["kind"] != PARALLEL:
            i = min(range(len(v["bars"])), key=lambda q: v["bars"][q])
            x, w = (spots[i][0] + spots[i + 1][0]) / 2, min(600.0, v["wide"] - 300) / 2
            rows.insert(0, (Kit.box(x - w, 0, x + w, 0.95 * v["bars"][i]), Play.PAINTS[2] if v["paint"] != 2 else Play.PAINTS[1]))
        return rows


class Tool_MakeIronBar:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "iron_bar.png"), "MenuText": "鉄棒を作る",
                "ToolTip": "公園の鉄棒を作ります。低い3連・中くらいの3連・4連・懸垂用・平行棒の5種類。棒の高さは自由に並べられ、さか上がりの練習用の板も付けられます"}

    def Activated(self):
        Road.make(t("鉄棒を作る", "Horizontal Bars"), "IronBar", build, BarDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeIronBar", Tool_MakeIronBar())

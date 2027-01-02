# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeTactile.py
"""点字ブロック（視覚障害者誘導用ブロック、JIS T 9251）。点状（止まれ・注意）と線状（進む向き）。表の平らな面が z = 0"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.RoadKit as Road
from Core.MakeKit import t, vec

SAMPLE, LINE, BEND, TEE, CROSS, FRONT = range(6)
PAINTS = ((0.98, 0.80, 0.08), (0.80, 0.80, 0.77), (0.55, 0.36, 0.25))
DOTS, BARS, TURNED = "D", "V", "H"                   # 点状、線状（y の向き）、線状（x の向き）


def layout(v):
    """{(列, 行): 種類}。列は x、行は y"""
    n, w, k = v["long"], v["rows"], v["kind"]
    out = {}

    def _put(x0, y0, wide, deep, kind):
        for i in range(wide):
            for j in range(deep):
                out[(x0 + i, y0 + j)] = kind
    if k == SAMPLE:
        return {(0, 0): DOTS, (1, 0): BARS}
    if k == FRONT:                                   # 横断歩道や階段の手前
        _put(0, 0, n, 2, DOTS)
        mid = (n - w) // 2
        _put(mid, 2, w, v["lead"], BARS)
        return out
    c = max(w, 2)                                    # 曲がる所・分かれる所の点状は、2列以上
    o = (c - w) // 2
    if k == LINE:
        _put(0, 0, w, n, BARS)
        if v["ends"]:
            _put(0, -2, w, 2, DOTS)
            _put(0, n, w, 2, DOTS)
        return out
    _put(0, 0, c, c, DOTS)
    _put(o, -n, w, n, BARS)
    _put(c, o, n, w, TURNED)
    if k in (TEE, CROSS):
        _put(-n, o, n, w, TURNED)
    if k == CROSS:
        _put(o, c, w, n, BARS)
    return out


def dots(size):
    """点の中心の位置と間隔"""
    n = 5 if size < 350 else 7
    pitch = size / n
    return [(-size / 2 + pitch * (i + 0.5), -size / 2 + pitch * (j + 0.5)) for i in range(n) for j in range(n)], pitch


def bars(size):
    """線の中心の x と、長さ（下の面）"""
    n = 4 if size < 350 else 5
    return [-size / 2 + size / n * (i + 0.5) for i in range(n)], size - 20


def tile(v, kind):
    """ブロック1枚。中心が原点"""
    s, tk = v["size"], v["thick"]
    w = s - v["gap"]
    base = Part.makeBox(w, w, tk, vec(-w / 2, -w / 2, -tk))
    sink = min(0.5, tk / 2)                          # 突起は、板の中へ少し入れてつなぐ
    if kind == DOTS:
        ups = [Part.makeCone(11 + sink, 6, 5 + sink, vec(x, y, -sink)) for x, y in dots(s)[0]]
    else:
        xs, long_ = bars(s)
        one = Part.makeLoft([Kit.rounded(0, 0, 27 + 2 * sink, long_ + 2 * sink, 13 + sink, -sink), Kit.rounded(0, 0, 17, long_ - 10, 8, 5)], True, True)
        if one.Volume < 0:
            one.reverse()
        ups = [one.translated(vec(x, 0, 0)) for x in xs]
    made = Kit.join(base, ups)
    if kind == TURNED:
        made.rotate(vec(0, 0, 0), vec(0, 0, 1), 90)
    return made


def build(v, step=None):
    cells, s = layout(v), v["size"]
    gap = s * 0.3 if v["kind"] == SAMPLE else 0.0
    rows = []
    for name, label, kinds in (("Tactile_Dots", t("点状ブロック（止まれ・注意）", "Warning tiles (dots)"), (DOTS,)), ("Tactile_Bars", t("線状ブロック（進む向き）", "Guide tiles (bars)"), (BARS, TURNED))):
        made = []
        for kind in kinds:
            spots = [q for q, c in cells.items() if c == kind]
            if spots:
                one = tile(v, kind)
                made += [one.translated(vec(i * (s + gap), j * s, 0)) for i, j in spots]
        if made:
            rows.append((name, label, Part.makeCompound(made), PAINTS[v["paint"]]))
    if v["floor"] and v["kind"] != SAMPLE:           # まわりの舗装
        xs, ys = [q[0] for q in cells], [q[1] for q in cells]
        x0, x1, y0, y1 = (min(xs) - 1.5) * s, (max(xs) + 1.5) * s, (min(ys) - 1.5) * s, (max(ys) + 1.5) * s
        deep = max(v["thick"], 60.0)
        ground = Part.makeBox(x1 - x0, y1 - y0, deep, vec(x0, y0, -deep))
        rows_ = {}                                   # 同じ行に並ぶ物を1つの箱にまとめて、引く計算を減らす
        for i, j in cells:
            rows_.setdefault(j, set()).add(i)
        cuts = []
        for j, xs_ in rows_.items():
            run = sorted(xs_)
            start = run[0]
            for a, b in zip(run, run[1:] + [None]):
                if b != a + 1:
                    cuts.append((start, a, j))
                    start = b
        merged = []                                  # 上下に続く、同じ幅の箱もまとめる
        for a, b, j in sorted(cuts, key=lambda q: (q[0], q[1], q[2])):
            if merged and merged[-1][:2] == [a, b] and merged[-1][3] == j - 1:
                merged[-1][3] = j
            else:
                merged.append([a, b, j, j])
        ground = Kit.carve(ground, [Part.makeBox((b - a + 1) * s, (j1 - j0 + 1) * s, v["thick"] + 10, vec((a - 0.5) * s, (j0 - 0.5) * s, -v["thick"])) for a, b, j0, j1 in merged])
        rows.append(("Tactile_Floor", t("まわりの舗装", "Surrounding pavement"), ground, (0.55, 0.56, 0.58)))
    return rows


class TactileDialog(Kit.KitDialog):
    PICTURE = (420, 360)

    def __init__(self, parent=None):
        super(TactileDialog, self).__init__(t("点字ブロックを作る", "Tactile Paving"), parent)
        self.combo_kind = self.combo(t("並べ方:", "Layout:"), [t("1枚ずつ（点状と線状）", "One of each (dots and bars)"), t("まっすぐ", "Straight"), t("曲がり角", "Corner"), t("T字の分かれ道", "T-junction"), t("十字の交差", "Crossing paths"), t("横断歩道・階段の手前", "In front of a crossing or stairs")], FRONT)
        self.combo_size = self.combo(t("1枚の大きさ:", "Tile size:"), ["300 × 300 mm", "400 × 400 mm"])
        self.combo_thick = self.combo(t("種類（厚さ）:", "Material (thickness):"), [t("コンクリート平板（60 mm）", "Concrete paver (60 mm)"), t("コンクリート平板（80 mm）", "Concrete paver (80 mm)"), t("タイル（15 mm）", "Ceramic tile (15 mm)"), t("貼り付けシート（2 mm）", "Stick-on sheet (2 mm)")])
        self.combo_paint = self.combo(t("色:", "Color:"), [t("黄色", "Yellow"), t("灰色", "Grey"), t("茶色", "Brown")])
        self.spin_rows = self.whole(t("線状ブロックの列:", "Rows of guide tiles:"), 2, 1, 4)
        self.spin_long = self.whole(t("1方向の枚数・横に並べる枚数:", "Tiles in each direction or across:"), 10, 2, 100)
        self.spin_lead = self.whole(t("手前へ続く線状ブロックの枚数:", "Guide tiles leading in:"), 5, 0, 50)
        self.chk_ends = self.check(t("両端に点状ブロックを置く（まっすぐ）", "Warning tiles at both ends (straight)"), True)
        self.spin_gap = self.spin(t("目地のすき間:", "Joint gap:"), 3, 0, 10, 1)
        self.chk_floor = self.check(t("まわりの舗装も作る", "Also make the surrounding pavement"))
        Road.unit_combo(self)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "size": (300.0, 400.0)[self.combo_size.currentIndex()], "thick": (60.0, 80.0, 15.0, 2.0)[self.combo_thick.currentIndex()], "paint": self.combo_paint.currentIndex(), "rows": self.spin_rows.value(), "long": self.spin_long.value(), "lead": self.spin_lead.value(),
                "ends": self.chk_ends.isChecked(), "gap": self.spin_gap.value(), "floor": self.chk_floor.isChecked(), "scale": Road.unit_of(self)}

    def status(self):
        v = self.values()
        k = v["kind"]
        self.spin_rows.setEnabled(k != SAMPLE)
        self.spin_long.setEnabled(k != SAMPLE)
        self.spin_lead.setEnabled(k == FRONT)
        self.chk_ends.setEnabled(k == LINE)
        self.chk_floor.setEnabled(k != SAMPLE)
        if k == FRONT and v["rows"] > v["long"]:
            return [], [t("線状ブロックの列が、横の枚数をこえています。", "There are more guide rows than tiles across.")], False
        cells = layout(v)
        if len(cells) > 400:
            return [], [t("枚数が多すぎます。400 枚までにしてください。", "Too many tiles. Use 400 or fewer.")], False
        n = sum(1 for c in cells.values() if c == DOTS)
        s = v["size"]
        lines = ["<b>" + t(f"点状 {n} 枚、線状 {len(cells) - n} 枚（面積 {len(cells) * s * s / 1e6:.2f} m²）", f"{n} warning tiles, {len(cells) - n} guide tiles ({len(cells) * s * s / 1e6:.2f} m²)") + "</b>"]
        if k != SAMPLE:
            xs, ys = [q[0] for q in cells], [q[1] for q in cells]
            lines.append(t(f"全体の大きさ: {(max(xs) - min(xs) + 1) * s / 1000:.2f} × {(max(ys) - min(ys) + 1) * s / 1000:.2f} m", f"Overall size: {(max(xs) - min(xs) + 1) * s / 1000:.2f} x {(max(ys) - min(ys) + 1) * s / 1000:.2f} m"))
        pitch = dots(s)[1]
        lines.append(t(f"突起の高さ 5 mm、点の間隔 {pitch:.0f} mm、線の間隔 {s / len(bars(s)[0]):.0f} mm", f"Raised 5 mm, dots {pitch:.0f} mm apart, bars {s / len(bars(s)[0]):.0f} mm apart"))
        notes = []
        if v["paint"]:
            notes.append(t("色は、見えにくい人のために、黄色か、まわりの舗装とはっきり違う明るさの色にします。", "For people with low vision, use yellow or a color that contrasts clearly with the pavement."))
        notes.append(t("点字ブロックは、目の見えない人の命を守る道しるべです。実際の並べ方は、国のガイドラインと道路管理者の指示に従ってください。", "These tiles keep blind people safe. Follow national guidelines and the road authority for real layouts."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        cells, s = layout(v), v["size"]
        gap = s * 0.3 if v["kind"] == SAMPLE else 0.0
        xs, ys = [q[0] * (s + gap) for q in cells], [q[1] * s for q in cells]
        m = 0.6 * s
        ext = [(min(xs) - s / 2 - m, min(ys) - s / 2 - m), (max(xs) + s / 2 + m, max(ys) + s / 2 + m)]
        place, k = Kit.fit(ext, width, height, 6)
        Kit.polygon(painter, place, Kit.box(ext[0][0], ext[0][1], ext[1][0], ext[1][1]), (150, 153, 158), None)
        tone = tuple(int(255 * c) for c in PAINTS[v["paint"]])
        up = tuple(int(c * 0.78) for c in tone)
        for (i, j), kind in cells.items():
            x, y = i * (s + gap), j * s
            Kit.polygon(painter, place, Kit.box(x - s / 2, y - s / 2, x + s / 2, y + s / 2), tone, (120, 110, 70))
            if kind == DOTS:
                for a, b in dots(s)[0]:
                    Kit.polygon(painter, place, Kit.circle(x + a, y + b, 11, 8), up, None)
            else:
                for a in bars(s)[0]:
                    h = bars(s)[1] / 2
                    Kit.polygon(painter, place, Kit.box(x + a - 12, y - h, x + a + 12, y + h) if kind == BARS else Kit.box(x - h, y + a - 12, x + h, y + a + 12), up, None)


class Tool_MakeTactile:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "tactile_paving.png"), "MenuText": "点字ブロックを作る",
                "ToolTip": "点字ブロック（視覚障害者誘導用ブロック）を、JIS の突起の寸法で作ります。点状と線状を、まっすぐ・曲がり角・T字・十字・横断歩道の手前の形に並べ、枚数が出ます"}

    def Activated(self):
        Road.make(t("点字ブロックを作る", "Tactile Paving"), "Tactile", build, TactileDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeTactile", Tool_MakeTactile())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/RoadKit.py
"""道路まわりの道具に共通の部品: 断面を伸ばす・曲げる、境界ブロックの寸法、パイプ、反射テープ

断面は (x, z) で書き、道路に沿う向きを y とする。x は車道の側が +
"""
import math

import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Core.PipeKit import finish

GREY, LIGHT, DARK, STONE, MORTAR, ASPHALT = (0.76, 0.76, 0.73), (0.85, 0.85, 0.82), (0.58, 0.58, 0.56), (0.62, 0.55, 0.46), (0.68, 0.69, 0.70), (0.27, 0.28, 0.30)
STEEL, WHITE, YELLOW, BLACK, ORANGE, RED = (0.74, 0.76, 0.79), (0.96, 0.96, 0.96), (0.97, 0.78, 0.10), (0.13, 0.13, 0.14), (0.95, 0.42, 0.10), (0.85, 0.13, 0.15)
WEIGHT = 2.3                                         # 無筋コンクリートの重さ（t/m³）
#   境界ブロック: (日本語, 英語, 上の幅, 下の幅, 高さ, 角の丸み, 両面か)。JIS A 5371 の寸法
KERBS = (("片面 A（150/170×200）", "One-sided A (150/170 x 200)", 150, 170, 200, 20, False), ("片面 B（180/205×250）", "One-sided B (180/205 x 250)", 180, 205, 250, 30, False), ("片面 C（180/210×300）", "One-sided C (180/210 x 300)", 180, 210, 300, 30, False),
         ("両面 A（150/190×200）", "Two-sided A (150/190 x 200)", 150, 190, 200, 20, True), ("両面 B（180/230×250）", "Two-sided B (180/230 x 250)", 180, 230, 250, 30, True), ("両面 C（180/240×300）", "Two-sided C (180/240 x 300)", 180, 240, 300, 30, True),
         ("地先 A（120×120）", "Edging A (120 x 120)", 120, 120, 120, 0, False), ("地先 B（150×120）", "Edging B (150 x 120)", 150, 150, 120, 0, False), ("地先 C（150×150）", "Edging C (150 x 150)", 150, 150, 150, 0, False))


def unit_combo(dlg):
    dlg.combo_scale = dlg.combo(t("図面の単位:", "Drawing unit:"), [t("1 = 1 mm", "1 = 1 mm"), t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])


def unit_of(dlg):
    return 0.001 if dlg.combo_scale.currentIndex() == 1 else 1.0


def make(title, name, build, dlg, numbers=None):
    """画面を出して作る。numbers(v) の値を、1つ目の物に書き込む"""
    if not dlg.run():
        return
    v = dlg.values()
    made = Kit.create(title, name, lambda step: finish(build(v, step), v["scale"]), checked=True)
    if made and numbers and hasattr(made[0], "addProperty"):
        for key, value in numbers(v).items():
            made[0].addProperty("App::PropertyFloat", key, "Road", "")
            setattr(made[0], key, round(value, 5))


# ---------------------------------------------------------------- 断面を伸ばす
def sheet(path, y=0.0):
    """(x, z) の輪郭から、立った面を作る。path は点の並び、または make_face と同じ書き方"""
    if not isinstance(path[0][0], str):
        ring = [vec(x, y, z) for x, z in path]
        return Part.Face(Part.makePolygon(ring + ring[:1]))
    edges, now = [], path[0][-1]
    for p in path[1:] + [("line", path[0][-1])]:
        a, b = vec(now[0], y, now[1]), vec(p[-1][0], y, p[-1][1])
        if (b - a).Length < 1e-7:
            continue
        edges.append(Part.Arc(a, vec(p[1][0], y, p[1][1]), b).toShape() if p[0] == "arc" else Part.makeLine(a, b))
        now = p[-1]
    return Part.Face(Part.Wire(edges))


def sweep(path, long_, start=0.0, R=0.0, cx=0.0):
    """断面を、道路に沿って伸ばす。R があれば、x = cx の線が半径 R になる曲線（中心は歩道の側）"""
    if R <= 0:
        made = sheet(path, start).extrude(vec(0, long_, 0))
    else:
        made = sheet(path).revolve(vec(cx - R, 0, 0), vec(0, 0, 1), math.degrees(long_ / R))
        if start:
            made.rotate(vec(cx - R, 0, 0), vec(0, 0, 1), math.degrees(start / R))
    if made.Volume < 0:
        made.reverse()
    return made


def area(ring):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2


def rod(points, d, bend=0.0):
    """折れ線に沿った丸い棒。かどは半径 bend の曲げ"""
    now, parts = vec(*points[0]), []
    spots = [vec(*p) for p in points]

    def _bar(a, b):
        way = b - a
        if way.Length > 1e-6:
            parts.append(Part.makeCylinder(d / 2, way.Length, a, way))
    for i in range(1, len(spots) - 1):
        u, w = spots[i] - spots[i - 1], spots[i + 1] - spots[i]
        u.normalize()
        w.normalize()
        turn = math.acos(max(-1.0, min(1.0, u.dot(w))))
        if bend <= d / 2 or turn < 1e-3:
            _bar(now, spots[i])
            parts.append(Part.makeSphere(d / 2, spots[i]))
            now = spots[i]
            continue
        back = bend * math.tan(turn / 2)
        a = spots[i] - u * back
        _bar(now, a)
        axis = u.cross(w)
        axis.normalize()
        side = axis.cross(u)
        center = a + side * bend
        disc = Part.Face(Part.Wire([Part.makeCircle(d / 2, a, u)]))
        arc = disc.revolve(center, axis, math.degrees(turn))
        if arc.Volume < 0:
            arc.reverse()
        parts.append(arc)
        now = spots[i] + w * back
    _bar(now, spots[-1])
    return Kit.join(parts[0], parts[1:])


def sleeve(r, thick, z0, z1, r2=None):
    """棒に巻いた輪。内側の半径は下が r、上が r2（なければ同じ）"""
    import Core.Lathe as Lathe
    r2 = r if r2 is None else r2
    return Lathe.turned([("line", p) for p in ((r, z0), (r + thick, z0), (r2 + thick, z1), (r2, z1))])


def stand_text(text, wide, high, deep, x, y, z, back=False):
    """立てた板の、手前（-y）の面に付ける文字。文字の中心が (x, z)、面が y。back は奥（+y）の面"""
    out = []
    for one in Kit.text_solids(text, wide, high, deep):
        one.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
        if back:
            one.rotate(vec(0, 0, 0), vec(0, 0, 1), 180)
        one.translate(vec(x, y, z))
        out.append(one)
    return out


def table_note():
    return t("おもな寸法は、JIS や自治体の標準図をもとにしています。工事の前に、道路管理者の標準図で確かめてください。強さは計算していません。", "Main sizes follow JIS and local standard drawings. Check the road authority's drawings before building. Strength is not calculated.")


# ---------------------------------------------------------------- 境界ブロック
def slant(row, high):
    """高さ high の所の、車道側の面の x（底の左の角が x = 0）。両面なら、左の面は 下の幅 - この値"""
    _j, _e, a, b, h, _r, both = row
    return b - (b - a) * (0.5 if both else 1.0) * high / h


def kerb_points(row, high, n=5):
    """高さ high で切った境界ブロックの断面（点の並び）"""
    _j, _e, a, b, h, r, both = row
    r = min(r, 0.35 * high)
    right = [(b, 0.0)] + round_corner((b, 0.0), (slant(row, high), high), r, n) if r else [(b, 0.0), (slant(row, high), high)]
    left = [(b - x, z) for x, z in right][::-1] if both else [(0.0, high), (0.0, 0.0)]
    return right + left


def round_corner(low, top, r, n):
    """ななめの面と、水平な上の面の間の角を丸める。下から上へ"""
    size = math.hypot(top[0] - low[0], top[1] - low[1])
    dx, dz = (low[0] - top[0]) / size, (low[1] - top[1]) / size
    turn = math.acos(max(-1.0, min(1.0, dx)))        # 水平の向きから、下へ曲がる角度
    back = r * math.tan(turn / 2)
    cx, cz = top[0] - back, top[1] - r
    return [(cx + r * math.sin(turn * (1 - i / n)), cz + r * math.cos(turn * (1 - i / n))) for i in range(n + 1)]


def kerb(row, long_, h0, h1=None):
    """境界ブロック1個。y = -long/2 から long/2 まで、高さは h0 から h1 へ変わる。底が z = 0"""
    a = kerb_points(row, h0)
    if h1 is None or abs(h1 - h0) < 1e-6:
        r = min(row[5], 0.35 * h0)
        if r:
            def _arc(pts):
                return [("line", pts[0]), ("arc", pts[len(pts) // 2], pts[-1])]
            fine = kerb_points(row, h0, 6)
            path = [("line", (row[3], 0.0))] + _arc(fine[1:8])
            path += _arc(fine[8:15]) + [("line", (0.0, 0.0))] if row[6] else [("line", (0.0, h0)), ("line", (0.0, 0.0))]
            return sweep(path, long_, -long_ / 2)
        return sweep(a, long_, -long_ / 2)
    rows = [[vec(x, y, z) for x, z in ring] for ring, y in ((a, -long_ / 2), (kerb_points(row, h1), long_ / 2))]
    made = Part.makeLoft([Part.makePolygon(q + q[:1]) for q in rows], True, True)
    if made.Volume < 0:
        made.reverse()
    return made


def seat(shape, s, R=0.0, cx=0.0):
    """原点に作った物を、道路に沿って s の所へ移す"""
    made = shape.copy()
    if R <= 0:
        made.translate(vec(0, s, 0))
    else:
        made.rotate(vec(cx - R, 0, 0), vec(0, 0, 1), math.degrees(s / R))
    return made


def grating(wide, long_, high):
    """グレーチング。中心が原点、上の面が z = 0。主な板は x の向き（車の進む向きと直角）"""
    n = max(2, int(round(long_ / 30)))
    bars = [Part.makeBox(wide, 5, high - 4, vec(-wide / 2, -long_ / 2 + 2.5 + (long_ - 5) * i / n - 2.5, -high + 2)) for i in range(n + 1)]
    m = max(1, int(round(wide / 100)))
    ties = [Part.makeBox(6, long_, min(8, high / 3), vec(-wide / 2 + (wide - 6) * i / m, -long_ / 2, -min(8, high / 3))) for i in range(m + 1)]
    return Part.makeCompound(bars + ties)

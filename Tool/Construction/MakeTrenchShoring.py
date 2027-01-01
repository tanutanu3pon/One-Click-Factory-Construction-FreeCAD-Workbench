# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeTrenchShoring.py
"""掘削する線に沿って簡易土留めを組み、根入れ・矢板・腹起し・切梁を計算して、数量と計算書をExcelに出す"""
import datetime
import math
import os

import FreeCAD
import FreeCADGui
import Part

import Core.Progress as Progress
import Core.RoadGeometry as RoadGeometry
import Core.SheetFile as SheetFile
import Core.TrenchShoring as Shoring
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step
from Tool.Construction.MakePathRoad import edge_points, selected_edges

PICTURE = (430, 420)
STEEL, WALER, STRUT, WOOD, EARTH = (0.42, 0.47, 0.55), (0.82, 0.84, 0.86), (0.95, 0.75, 0.10), (0.72, 0.53, 0.32), (0.62, 0.50, 0.36)
MAX_LENGTH = 1000.0
STRUT_SIZE = 0.09


def why(e):
    return {
        "embed": _t("土が弱くて、根入れだけでは持ちません。鋼矢板を長く打つ工法や地盤改良を、専門の技術者と検討してください。",
                    "The soil is too weak for embedment alone. Consult an engineer about deeper sheet piles or ground improvement."),
        "levels": _t("切梁の段の間が狭すぎるか、底に近すぎます。段数か高さを直してください。", "The strut levels are too close together or too close to the bottom."),
        "line": _t("使える線がありません。", "No usable line was found."),
        "long": _t(f"線が長すぎます（合計 {MAX_LENGTH:,.0f} m まで）。分けて作ってください。", f"The lines are too long (limit {MAX_LENGTH:,.0f} m in total)."),
        "sharp": _t("折れ点の角度がきつくて、溝の内側がつぶれます。線を分けるか、幅を狭くしてください。", "A corner is too sharp for this width. Split the line or reduce the width."),
    }.get(e.reason, str(e))


# ---------------------------------------------------------------- 線
def _thin(points, sag):
    """ほぼまっすぐな所の点を間引く"""
    if len(points) < 3:
        return points
    a, b = points[0], points[-1]
    size = math.dist(a[:2], b[:2])
    away = [abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / size if size > 1e-9 else math.dist(a[:2], p[:2]) for p in points]
    k = max(range(len(points)), key=lambda i: away[i])
    if away[k] <= sag:
        return [a, b]
    return _thin(points[:k + 1], sag)[:-1] + _thin(points[k:], sag)


class Trench:
    """1本の溝。points = 中心線（m）。左右の壁の線と、区間ごとの向きを持つ"""
    def __init__(self, points, closed, width):
        self.points, self.closed = points, closed
        n = len(points)
        ways = []
        for a, b in zip(points, points[1:]):
            size = math.dist(a[:2], b[:2])
            ways.append(((b[0] - a[0]) / size, (b[1] - a[1]) / size))
        self.ways = ways
        self.lengths = [math.dist(a[:2], b[:2]) for a, b in zip(points, points[1:])]
        self.length = sum(self.lengths)
        self.sides = []
        for s in (1, -1):
            line = []
            for i, p in enumerate(points):
                before = ways[i - 1] if i > 0 else ways[-1] if closed else ways[0]
                after = ways[i] if i < n - 1 else ways[0] if closed else ways[-1]
                k = 1 + before[0] * after[0] + before[1] * after[1]
                if k < 0.15:
                    raise Shoring.ShoringError("sharp")
                line.append((p[0] - s * (before[1] + after[1]) / k * width / 2, p[1] + s * (before[0] + after[0]) / k * width / 2, p[2]))
            for i, w in enumerate(ways):
                if (line[i + 1][0] - line[i][0]) * w[0] + (line[i + 1][1] - line[i][1]) * w[1] < 0.05:
                    raise Shoring.ShoringError("sharp")
            self.sides.append((s, line))

    def wall_length(self):
        return sum(math.dist(a[:2], b[:2]) for _s, line in self.sides for a, b in zip(line, line[1:]))


def trenches(edges, v):
    runs = [[(p[0] / v["scale"], p[1] / v["scale"], p[2] / v["scale"]) for p in edge_points(e, 0.02 * v["scale"])] for e in edges]
    out = []
    for points, _ways, closed in RoadGeometry.join_edges(runs, 0.01):
        points = _thin(points, 0.10) if not closed else _thin(points[:len(points) // 2 + 1], 0.10)[:-1] + _thin(points[len(points) // 2:], 0.10)
        points = [p for i, p in enumerate(points) if i == 0 or math.dist(p[:2], points[i - 1][:2]) > 0.05]
        if len(points) > 1:
            out.append(Trench(points, closed, v["width"]))
    if not out:
        raise Shoring.ShoringError("line")
    if sum(t.length for t in out) > MAX_LENGTH:
        raise Shoring.ShoringError("long")
    return out


# ---------------------------------------------------------------- 形（mm で作り、図面の単位に合わせる）
def _place(x, y, z, way):
    """長さ方向 X、溝の外側 Y、上 Z の部品を、壁の線の上に置く"""
    return FreeCAD.Placement(FreeCAD.Vector(x, y, z), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), math.degrees(math.atan2(way[1], way[0]))))


def _put(shape, place):
    one = Part.makeCompound([shape])
    one.Placement = place
    return one


def sheet_shape(sheet, length, tall, k):
    """長さ length の壁の矢板。原点は内側の面の始まり・矢板の下。溝の外側が +Y"""
    _ja, _en, kind, _z, wide, _w, deep, thick, _a = sheet
    if kind == "wood":
        parts, x = [], 0.0
        while x < length - 1e-6:
            w = min(wide, length - x)
            parts.append(Part.makeBox(max(w - 0.003, 0.002) * k, thick * k, tall * k, FreeCAD.Vector(x * k, 0, 0)))
            x += wide
        return Part.makeCompound(parts)
    inner, outer = [], []                                   # 台形の波を、板の厚さの帯にする
    n = max(1, math.ceil(length / wide - 1e-6))
    pitch = length / n
    for i in range(n):
        x = i * pitch
        lows = (0.0, deep - thick)
        a, b = lows if i % 2 == 0 else lows[::-1]
        for t, y in ((0.0, (a + b) / 2), (0.15, a), (0.85, a), (1.0, (a + b) / 2)) if i == 0 else ((0.15, a), (0.85, a), (1.0, (a + b) / 2)):
            inner.append((x + t * pitch, y))
            outer.append((x + t * pitch, y + thick))
    points = [FreeCAD.Vector(p[0] * k, p[1] * k, 0) for p in inner + outer[::-1]]
    return Part.Face(Part.makePolygon(points + points[:1])).extrude(FreeCAD.Vector(0, 0, tall * k))


def build(lines, d, v):
    """部品ごとの形: [(名前, 形, 色), ...] と、数の集計"""
    k = v["scale"]
    parts, count = {}, {"sheets": 0, "walers": 0.0, "struts": 0, "panels": 0, "posts": 0, "ends": 0}

    def _add(name, shape, color):
        parts.setdefault(name, (color, []))[1].append(shape)

    for line in lines:
        if v["kind"] == 0:
            _sheet_wall(line, d, v, k, _add, count)
        else:
            _box_wall(line, d, v, k, _add, count)
        if v["earth"]:
            for i, w in enumerate(line.ways):                   # 掘った底
                quad = [line.sides[0][1][i], line.sides[0][1][i + 1], line.sides[1][1][i + 1], line.sides[1][1][i]]
                pts = [FreeCAD.Vector(p[0] * k, p[1] * k, (p[2] - d.depth) * k) for p in quad]
                try:
                    _add(_t("掘削の底", "Trench bottom"), Part.Face(Part.makePolygon(pts + pts[:1])), EARTH)
                except Exception:                               # 坂で、4点が同じ平面にないとき
                    for t in (pts[:3], [pts[0], pts[2], pts[3]]):
                        _add(_t("掘削の底", "Trench bottom"), Part.Face(Part.makePolygon(t + t[:1])), EARTH)
    return [(name, Part.makeCompound(shapes), color) for name, (color, shapes) in parts.items()], count


def _sheet_wall(line, d, v, k, _add, count):
    sheet = Shoring.SHEETS[d.sheet]
    color = WOOD if sheet[2] == "wood" else STEEL
    waler = Shoring.WALERS[d.waler] if d.waler is not None else None
    tall, low = d.long, d.depth + d.embed_used
    name = _t("矢板", "Sheets")
    for s, wall in line.sides:
        for i, way in enumerate(line.ways):
            a, b = wall[i], wall[i + 1]
            size, z = math.dist(a[:2], b[:2]), (a[2] + b[2]) / 2
            shape = sheet_shape(sheet, size, tall, k)
            # 左の壁は進む向き、右の壁は逆向きに置くと、どちらも溝の外側が部品の +Y になる
            start, turn = (a, way) if s > 0 else (b, (-way[0], -way[1]))
            _add(name, _put(shape, _place(start[0] * k, start[1] * k, (z - low) * k, turn)), color)
            count["sheets"] += math.ceil(size / sheet[4] - 1e-6)
            if waler:
                deep, high = waler[3], waler[4]
                for level in d.levels:
                    beam = Part.makeBox(size * k, deep * k, high * k, FreeCAD.Vector(0, -deep * k, -high / 2 * k))
                    _add(_t("腹起し", "Walers"), _put(beam, _place(start[0] * k, start[1] * k, (z - level) * k, turn)), WALER if d.waler < 4 else WOOD)
                    count["walers"] += size
    if waler:
        inner = v["width"] - 2 * waler[3]
        for i, way in enumerate(line.ways):
            a, b = line.points[i], line.points[i + 1]
            size = line.lengths[i]
            for x in Shoring.layout(size, v["pitch"]):
                t = x / size
                cx, cy, cz = (a[j] + (b[j] - a[j]) * t for j in range(3))
                cz = (a[2] + b[2]) / 2
                for level in d.levels:
                    _add(_t("切梁", "Struts"), _strut(cx, cy, cz - level, way, inner, k), STRUT)
                    count["struts"] += 1
    if v["ends"] and not line.closed:                           # 妻の矢板
        for p, way in ((line.points[0], (-line.ways[0][0], -line.ways[0][1])), (line.points[-1], line.ways[-1])):
            shape = sheet_shape(sheet, v["width"], tall, k)
            left = (-way[1], way[0])                            # way = 外側。部品の X は、外側を左に見る向き
            turn = (-left[0], -left[1])
            start = (p[0] - turn[0] * v["width"] / 2, p[1] - turn[1] * v["width"] / 2)
            # turn の左が外側になるように
            if turn[0] * way[1] - turn[1] * way[0] < 0:
                turn = left
                start = (p[0] - turn[0] * v["width"] / 2, p[1] - turn[1] * v["width"] / 2)
            _add(_t("妻の矢板", "End sheets"), _put(shape, _place(start[0] * k, start[1] * k, (p[2] - low) * k, turn)), color)
            count["ends"] += math.ceil(v["width"] / sheet[4] - 1e-6)


def _strut(x, y, z, way, inner, k):
    """両端に受け板の付いた切梁（X, Y は溝の中心）"""
    side = FreeCAD.Vector(-way[1], way[0], 0)
    start = FreeCAD.Vector(x * k, y * k, z * k) - side * (inner / 2 * k)
    r = STRUT_SIZE / 2 * k
    shapes = [Part.makeCylinder(r * 0.8, inner * k, start, side)]
    for t in (0.0, inner - 0.02):
        shapes.append(Part.makeCylinder(r * 1.5, 0.02 * k, start + side * (t * k), side))
    shapes.append(Part.makeCylinder(r * 1.15, inner * 0.3 * k, start + side * (inner * 0.35 * k), side))
    return Part.makeCompound(shapes)


def _box_wall(line, d, v, k, _add, count):
    """たて込み簡易土留め: 柱（または縦ばり）とパネルと切梁"""
    post, thick, tall = 0.16, 0.08, d.depth + d.embed + v["above"]
    rows = max(1, math.ceil(tall / v["panel_high"] - 1e-6))
    slide = v["kind"] == 1
    for i, way in enumerate(line.ways):
        a, b, size = line.points[i], line.points[i + 1], line.lengths[i]
        n = max(1, math.ceil(size / v["panel"] - 1e-6))
        pitch, z = size / n, (a[2] + b[2]) / 2
        base = z - d.depth - d.embed
        spots = [j * pitch for j in range(n + 1)] if slide else [(j + t) * pitch for j in range(n) for t in (0.2, 0.8)]
        for s in (1, -1):
            turn = way if s > 0 else (-way[0], -way[1])
            for j in range(n):
                x = (j if s > 0 else j + 1) * pitch
                start = (a[0] + way[0] * x - s * way[1] * v["width"] / 2, a[1] + way[1] * x + s * way[0] * v["width"] / 2)
                gap = post / 2 if slide else 0.01
                for r in range(rows):
                    high = tall / rows
                    panel = Part.makeBox((pitch - 2 * gap) * k, thick * k, (high - 0.01) * k, FreeCAD.Vector(gap * k, 0, r * high * k))
                    _add(_t("パネル", "Panels"), _put(panel, _place(start[0] * k, start[1] * k, base * k, turn)), (0.20, 0.42, 0.62) if r % 2 else (0.26, 0.50, 0.70))
                    count["panels"] += 1
            for x in spots:
                x, y = a[0] + way[0] * x - s * way[1] * v["width"] / 2, a[1] + way[1] * x + s * way[0] * v["width"] / 2
                deep = (thick + 0.10) if slide else 0.10
                beam = Part.makeBox(post * k, deep * k, tall * k, FreeCAD.Vector(-post / 2 * k, -0.10 * k, 0))
                _add(_t("スライドレール（柱）", "Slide rails") if slide else _t("縦ばり", "Vertical beams"), _put(beam, _place(x * k, y * k, base * k, turn)), (0.85, 0.45, 0.10))
                count["posts"] += 1
        for x in spots:
            for level in d.levels:
                _add(_t("切梁", "Struts"), _strut(a[0] + way[0] * x, a[1] + way[1] * x, z - level, way, v["width"] - 0.20, k), STRUT)
                count["struts"] += 1


# ---------------------------------------------------------------- 数量と計算書
def quantities(lines, d, v, count):
    length = sum(t.length for t in lines)
    rows = [(_t("掘削の長さ", "Trench length"), round(length, 2), "m"), (_t("掘削の深さ", "Depth"), v["depth"], "m"), (_t("掘削の幅（矢板の内側）", "Inside width"), v["width"], "m"),
            (_t("掘削する土の量（地山）", "Excavation (in ground)"), round(length * v["width"] * v["depth"], 1), "m³")]
    if v["kind"] == 0:
        sheet, waler = Shoring.SHEETS[d.sheet], Shoring.WALERS[d.waler] if d.waler is not None else None
        pieces = count["sheets"] + count["ends"]
        rows += [(_t("矢板の種類", "Sheets"), _t(sheet[0], sheet[1]), ""), (_t("矢板1枚の長さ", "Sheet length"), d.long, "m"), (_t("矢板の枚数（妻も含む）", "Number of sheets (ends included)"), pieces, _t("枚", "")),
                 (_t("矢板の面積", "Sheet area"), round(pieces * sheet[4] * d.long, 1), "m²"), (_t("矢板の質量", "Sheet mass"), round(pieces * sheet[5] * d.long / 1000, 2), "t")]
        if waler:
            rows += [(_t("腹起しの種類", "Walers"), _t(waler[0], waler[1]), ""), (_t("腹起しの長さの合計", "Total waler length"), round(count["walers"], 1), "m"), (_t("切梁の本数", "Struts"), count["struts"], _t("本", "")),
                     (_t("切梁の長さ（腹起しの内側）", "Strut length"), round(v["width"] - 2 * waler[3], 3), "m")]
    else:
        rows += [(_t("方式", "Type"), v["kind_name"], ""), (_t("パネルの枚数", "Panels"), count["panels"], _t("枚", "")), (_t("柱・縦ばりの本数", "Rails / beams"), count["posts"], _t("本", "")),
                 (_t("切梁の本数", "Struts"), count["struts"], _t("本", ""))]
    return rows


CHECKS = {"sheet": ("矢板の曲げ応力", "Sheet bending stress"), "waler": ("腹起しの曲げ応力", "Waler bending stress"), "strut": ("切梁の軸力", "Strut force"), "panel": ("パネルにかかる一番大きい土圧", "Largest pressure on the panels")}


def verdicts(d):
    """[(項目, 値, 限度, 単位, よいか), ...]"""
    out = [(_t(*CHECKS[key]), value, limit, unit, value <= limit) for key, value, limit, unit in d.checks]
    if d.boil is not None:
        out.append((_t("ボイリング（わき上がり）の安全率", "Boiling safety factor"), d.boil, 1.5, "", d.boil >= 1.5))
    if d.heave is not None:
        out.append((_t("ヒービング（底のふくれ上がり）の安定数", "Heave stability number"), d.heave, 5.14, "", d.heave < 5.14))
    return out


def cautions(d, v):
    """赤字の注意と、ふつうの注意"""
    bad, good = [], []
    if v["depth"] > 3.0 and v["kind"] == 0:
        bad.append(_t("深さが 3 m を超えています。この計算（小規模な土留めの慣用計算）の範囲を超えるので、めやすとして使ってください。", "Deeper than 3 m: beyond the range of this simplified method. Treat the results as a guide only."))
    if v["depth"] >= 4.0 and v["kind"] == 0:
        bad.append(_t("深さ 4 m 以上は、親杭横矢板や鋼矢板などのしっかりした土留めを、専門の技術者が設計してください。", "4 m or deeper: use soldier piles or heavy sheet piles designed by an engineer."))
    if v["kind"] and (v["depth"] > 6.0 or v["width"] > 4.7):
        bad.append(_t("たて込み簡易土留めの範囲（深さ 6 m 以下、幅 4.7 m 以下がめやす）を超えています。", "Outside the usual range of drag boxes (depth 6 m, width 4.7 m)."))
    if v["kind"] and v["depth"] + v["load"] / v["weight"] > 3.0 and v["panel_limit"] <= 0:
        good.append(_t("パネルの許容土圧を入れると、もつかどうかを調べます（製品のカタログにあります）。", "Enter the allowable panel pressure from the product catalog to check it."))
    if v["depth"] >= 1.5 and v["count"] == 0:
        good.append(_t("切梁のない自立の土留めは、上がたわみます。深さ 1.5 m からは、切梁を入れるのが安心です。", "Cantilever sheeting deflects at the top. Struts are advisable from 1.5 m."))
    if d is not None and d.levels and d.levels[0] > 1.0 + 1e-9:
        good.append(_t("1段目の腹起しは、地面から 1 m 以内に入れるのがふつうです。", "The first waler is usually within 1 m of the ground."))
    if d is not None and d.heave is not None and 3.14 <= d.heave < 5.14:
        good.append(_t("安定数が 3.14 を超えています。底の土が動き始めるおそれがあるので、ふくれ上がりに注意してください。", "Stability number above 3.14: watch the bottom for movement."))
    return bad, good


def basis(v):
    out = [
        _t("土圧はランキン・レゾールの式。粘性土は 0.3 × 土の重さを下限にします。水の中の土は、単位体積重量から 9 kN/m³ を引きます。", "Earth pressure: Rankine-Resal, with a lower limit of 0.3 x overburden for cohesive soil. Submerged weight = weight - 9 kN/m³."),
        _t("溝の中の水はくみ出し、うしろの水はそのまま残っているとして、水圧を入れています。", "Water pressure assumes the trench is pumped dry while the water behind the wall remains."),
    ]
    if v["kind"] == 0:
        out += [_t("根入れは、つり合いの深さの 1.2 倍と、掘削深さの半分の、大きいほう。矢板の長さは 0.5 m 単位に切り上げます。", "Embedment: the larger of 1.2 x balance depth and half the trench depth. Sheet length is rounded up to 0.5 m."),
                _t("矢板は、切梁の間と、一番下の切梁から仮想支点（受働土圧の合力の位置）までを単純ばりとします。", "Sheets are simple beams between struts, and from the lowest strut to the resultant of the passive pressure."),
                _t("腹起しは、切梁の間隔を支間とする単純ばりです。曲げモーメント = 反力 × 間隔² ÷ 8、切梁の軸力 = 反力 × 間隔。", "Walers are simple beams over the strut spacing: M = R x L² / 8, strut force = R x L."),
                _t("切梁を入れる前に、その位置より 0.5 m 深く掘った途中の段階も計算しています。", "Each stage is checked with 0.5 m of digging below the next strut level."),
                _t("許容曲げ応力: 鋼 210、アルミ 150、木材 10.5 N/mm²（仮設）。たわみ・座屈・つなぎ目は計算していません。", "Allowable bending stress: steel 210, aluminum 150, timber 10.5 N/mm² (temporary works). Deflection, buckling and joints are not checked.")]
    else:
        out.append(_t("部材の強さは製品で違うので、カタログの許容土圧と切梁の耐力を入れて比べてください。切梁の力は、切梁の間の土圧を半分ずつ受け持つとしています。", "Member strength depends on the product. Enter the catalog values. Strut forces share the pressure between levels equally."))
    out.append(_t("近くの建物・埋設物・地盤の変化・大雨は入っていません。施工の前に、必ず土止め支保工の作業主任者と技術者が確かめてください。",
                  "Nearby structures, buried pipes, varying ground and heavy rain are not considered. A qualified engineer must verify the design before work."))
    return out


def save_excel(path, lines, d, v, count):
    today = _t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}")

    def _rows(rows):
        return [[(a, "label"), (b, "metre" if isinstance(b, float) else "center" if isinstance(b, int) else "cell"), (c, "center")] for a, b, c in rows]

    head = [(_t("項目", "Item"), "head"), (_t("値", "Value"), "head"), (_t("単位", "Unit"), "head")]
    first = [[(_t("簡易土留めの数量表", "Trench Shoring Quantities"), "title")], [(today, "note")], [], head] + _rows(quantities(lines, d, v, count))
    first += [[], [(_t("条件", "Conditions"), "bold")], head] + _rows(conditions(d, v))
    sheets = [SheetFile.Sheet(_t("数量", "Quantities"), [40, 36, 10], first, 0, False)]

    soil = d.soil
    rows = [[(_t("簡易土留めの計算書", "Trench Shoring Calculation"), "title")], [(today, "note")], [],
            [(_t("1. 土圧", "1. Earth pressure"), "bold")],
            [(f"Ka = tan²(45° − φ/2) = {soil.ka:.3f}　　Kp = tan²(45° + φ/2) = {soil.kp:.3f}", "note")],
            [("pa = Ka (q + γ z) − 2 c √Ka", "note")],
            [(h, "head") for h in (_t("深さ m", "Depth, m"), _t("主働土圧 kN/m²", "Active, kN/m²"), _t("水圧 kN/m²", "Water, kN/m²"), _t("合計 kN/m²", "Total, kN/m²"))]]
    marks = sorted({0.0, d.depth, *d.levels, *([soil.water] if soil.water is not None and soil.water < d.depth else [])})
    for z in marks:
        a, w = soil.active(z), soil.push(z, d.depth)
        rows.append([(z, "metre"), (round(a, 2), "metre"), (round(w, 2), "metre"), (round(a + w, 2), "metre")])
    n = 2
    if d.stages:
        rows += [[], [(_t("2. 掘削の段階ごとの計算（壁 1 m あたり）", "2. Stages (per meter of wall)"), "bold")],
                 [(h, "head") for h in (_t("段階", "Stage"), _t("底の深さ m", "Bottom, m"), _t("切梁の段数", "Struts"), _t("つり合いの根入れ m", "Balance depth, m"), _t("× 1.2 m", "x 1.2, m"),
                                        _t("仮想支点の深さ m", "Virtual support, m"), _t("最大モーメント kN·m", "Max. moment, kN·m"), _t("切梁の反力 kN/m（上から）", "Strut reactions, kN/m (from the top)"))]]
        for i, s in enumerate(d.stages, 1):
            name = _t("埋め戻し", "Backfill") if s.get("back") else _t("完了", "Final") if s["bottom"] == d.depth else _t("掘削", "Dig")
            rows.append([(f"{i} {name}", "cell"), (round(s["bottom"], 2), "metre"), (len(s["struts"]), "center"), (round(s["need"], 2), "metre"), (round(s["need"] * 1.2, 2), "metre"),
                         ("" if s["point"] is None else round(s["point"], 2), "metre"), (round(s["moment"], 2), "metre"), (" / ".join(f"{r:.1f}" for _z, r in s["loads"]), "center")])
        sheet = Shoring.SHEETS[d.sheet]
        rows += [[], [(_t(f"3. 矢板: {sheet[0]}　Z = {sheet[3]:g} cm³/m", f"3. Sheets: {sheet[1]}, Z = {sheet[3]:g} cm³/m"), "bold")],
                 [(_t(f"根入れ = max(つり合い × 1.2, 深さ ÷ 2) = {d.embed:.2f} m → 矢板の長さ {v['above']:.2f} + {d.depth:.2f} + {d.embed:.2f} → {d.long:.1f} m（使う根入れ {d.embed_used:.2f} m）",
                      f"Embedment = max(1.2 x balance, depth / 2) = {d.embed:.2f} m; sheet length {v['above']:.2f} + {d.depth:.2f} + {d.embed:.2f} -> {d.long:.1f} m (embedment used {d.embed_used:.2f} m)"), "note")],
                 [(f"σ = M / Z = {d.moment:.2f} × 10³ / {sheet[3]:g} = {d.moment * 1000 / sheet[3]:.1f} N/mm²", "note")]]
        n = 4
        if d.waler is not None:
            waler = Shoring.WALERS[d.waler]
            rows += [[], [(_t(f"4. 腹起し: {waler[0]}　Z = {waler[2]:g} cm³　切梁の間隔 L = {v['pitch']:g} m", f"4. Walers: {waler[1]}, Z = {waler[2]:g} cm³, strut spacing L = {v['pitch']:g} m"), "bold")],
                     [(f"M = R L² / 8 = {d.reaction:.2f} × {v['pitch']:g}² / 8 = {d.waler_moment:.2f} kN·m　　σ = {d.waler_moment * 1000 / waler[2]:.1f} N/mm²", "note")],
                     [(_t(f"切梁の軸力 N = R L = {d.reaction:.2f} × {v['pitch']:g} = {d.strut_force:.1f} kN", f"Strut force N = R L = {d.reaction:.2f} x {v['pitch']:g} = {d.strut_force:.1f} kN"), "note")]]
            n = 5
    else:
        rows += [[], [(_t("2. 切梁の力", "2. Strut forces"), "bold")]]
        rows += [[(_t(f"深さ {z:.2f} m の切梁: {r:.1f} kN/m × {v['panel']:g} m = {r * v['panel']:.1f} kN", f"Strut at {z:.2f} m: {r:.1f} kN/m x {v['panel']:g} m = {r * v['panel']:.1f} kN"), "note")] for z, r in d.loads.items()]
        n = 3
    rows += [[], [(_t(f"{n}. 判定", f"{n}. Results"), "bold")], [(h, "head") for h in (_t("項目", "Item"), _t("値", "Value"), _t("限度", "Limit"), _t("単位", "Unit"), _t("判定", "Result"))]]
    rows += [[(a, "cell"), (round(b, 2), "metre"), (c, "metre"), (u, "center"), ("OK" if ok else "NG", "strong")] for a, b, c, u, ok in verdicts(d)]
    bad, good = cautions(d, v)
    rows += [[], [(_t("計算の考え方と注意", "Method and cautions"), "bold")]] + [[(f"・{t}", "note")] for t in bad + good + basis(v)]
    sheets.append(SheetFile.Sheet(_t("計算書", "Calculation"), [30, 16, 16, 18, 14, 18, 20, 32], rows))
    SheetFile.save(path, sheets)


def conditions(d, v):
    out = [(_t("方式", "Type"), v["kind_name"], ""), (_t("土の種類", "Soil"), v["soil_name"], ""), (_t("単位体積重量 γ", "Unit weight"), float(v["weight"]), "kN/m³"), (_t("内部摩擦角 φ", "Friction angle"), float(v["angle"]), "°"),
           (_t("粘着力 c", "Cohesion"), float(v["stick"]), "kN/m²"), (_t("地面の上の荷重 q", "Surcharge"), float(v["load"]), "kN/m²"),
           (_t("地下水の深さ", "Water table"), _t("なし", "None") if v["water"] is None else float(v["water"]), "" if v["water"] is None else "m"),
           (_t("切梁の深さ", "Strut levels"), " / ".join(f"{z:.2f}" for z in d.levels) or _t("なし（自立）", "None"), "m" if d.levels else "")]
    if v["kind"] == 0 and d.levels:
        out.append((_t("切梁の間隔（これ以下）", "Strut spacing (maximum)"), float(v["pitch"]), "m"))
    out.append((_t("切梁の許す力", "Allowable strut force"), float(v["strut"]), "kN"))
    return out


# ---------------------------------------------------------------- 画面
class ShoringDialog(TranslatedDialog):
    def __init__(self, edges, parent=None):
        super(ShoringDialog, self).__init__(parent)
        self.edges, self.lines, self.d, self.busy = edges, [], None, True
        self.setWindowTitle(_t("簡易土留めを組む", "Trench Shoring"))
        self.resize(1020, 800)
        whole = QtWidgets.QVBoxLayout(self)
        columns = QtWidgets.QHBoxLayout()
        whole.addLayout(columns, 1)
        self.tabs = QtWidgets.QTabWidget()
        columns.addWidget(self.tabs, 1)
        side = QtWidgets.QVBoxLayout()
        columns.addLayout(side)
        self.picture = QtWidgets.QLabel()
        side.addWidget(self.picture)
        self.lbl_result = QtWidgets.QLabel()
        side.addWidget(self.lbl_result)
        side.addStretch(1)
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(300)
        self.timer.timeout.connect(self.refresh)
        form = None

        def _page(text):
            nonlocal form
            page = QtWidgets.QWidget()
            form = QtWidgets.QFormLayout(page)
            self.tabs.addTab(page, text)

        def _title(text):
            form.addRow(QtWidgets.QLabel(f"<b>{text}</b>"))

        def _spin(label, value, low, high, step, suffix, decimals=2):
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(decimals)
            spin.setRange(low, high)
            spin.setSingleStep(step)
            spin.setValue(value)
            spin.setSuffix(suffix)
            spin.valueChanged.connect(self._later)
            form.addRow(label, spin)
            return spin

        def _combo(label, texts, work=None):
            box = QtWidgets.QComboBox()
            box.addItems(texts)
            box.currentIndexChanged.connect(work or self._later)
            form.addRow(label, box)
            return box

        def _check(text, on):
            box = QtWidgets.QCheckBox(text)
            box.setChecked(on)
            box.toggled.connect(self._later)
            form.addRow("", box)
            return box

        auto = _t("自動（もつ物の中で一番小さい物）", "Automatic (smallest that works)")
        _page(_t("溝と土留め", "Trench"))
        self.kinds = [_t(*k) for k in Shoring.KINDS]
        self.combo_kind = _combo(_t("土留めの方式:", "Type:"), self.kinds, self.on_kind)
        self.spin_depth = _spin(_t("掘る深さ:", "Depth:"), 2.0, 0.5, 6.0, 0.1, " m")
        self.spin_width = _spin(_t("溝の幅（土留めの内側）:", "Inside width:"), 1.2, 0.6, 6.0, 0.1, " m")
        self.spin_above = _spin(_t("地面から上に出す長さ:", "Height above ground:"), 0.1, 0.0, 1.0, 0.05, " m")
        _title(_t("切梁", "Struts"))
        self.combo_count = _combo(_t("段数:", "Levels:"), [_t("自動（深さから決める）", "Automatic (from depth)"), _t("なし（自立）", "None (cantilever)"), _t("1段", "1"), _t("2段", "2"), _t("3段", "3")])
        self.spin_first = _spin(_t("地面から1段目まで:", "Ground to the first level:"), 0.5, 0.1, 2.0, 0.1, " m")
        self.spin_last = _spin(_t("掘った底から一番下の段まで:", "Bottom to the lowest level:"), 0.8, 0.2, 2.5, 0.1, " m")
        self.spin_pitch = _spin(_t("切梁の間隔（これ以下）:", "Strut spacing (maximum):"), 2.0, 0.5, 5.0, 0.1, " m")
        self.spin_strut = _spin(_t("切梁1本の許す力（製品のカタログの値）:", "Allowable strut force (catalog value):"), 50, 1, 1000, 5, " kN", 1)
        _title(_t("材料", "Members"))
        self.combo_sheet = _combo(_t("矢板:", "Sheets:"), [auto + _t("・軽量鋼矢板", ", light steel"), auto + _t("・木矢板", ", timber")] + [_t(s[0], s[1]) for s in Shoring.SHEETS])
        self.combo_waler = _combo(_t("腹起し:", "Walers:"), [auto] + [_t(w[0], w[1]) for w in Shoring.WALERS])
        self.spin_panel = _spin(_t("パネル1枚の長さ:", "Panel length:"), 3.0, 1.0, 6.0, 0.5, " m")
        self.spin_high = _spin(_t("パネル1枚の高さ:", "Panel height:"), 1.5, 0.5, 3.0, 0.1, " m")
        self.spin_in = _spin(_t("底より下へ入れる長さ:", "Panel embedment:"), 0.2, 0.0, 1.0, 0.05, " m")
        self.spin_limit = _spin(_t("パネルの許容土圧（0 = 調べない）:", "Allowable panel pressure (0 = skip):"), 0, 0, 200, 5, " kN/m²", 1)

        _page(_t("土と荷重", "Soil and load"))
        self.combo_soil = _combo(_t("土の種類（標準の値を入れる）:", "Soil (fills typical values):"), [_t(s[0], s[1]) for s in Shoring.SOILS] + [_t("数値で入れる", "Enter values")], self.on_soil)
        self.spin_weight = _spin(_t("単位体積重量 γ:", "Unit weight:"), 18, 10, 25, 0.5, " kN/m³", 1)
        self.spin_angle = _spin(_t("内部摩擦角 φ:", "Friction angle:"), 30, 0, 45, 1, "°", 1)
        self.spin_stick = _spin(_t("粘着力 c:", "Cohesion:"), 0, 0, 200, 5, " kN/m²", 1)
        self.spin_load = _spin(_t("地面の上の荷重 q（重機・車・土の山）:", "Surcharge (machines, vehicles, spoil):"), 10, 0, 100, 1, " kN/m²", 1)
        self.chk_water = _check(_t("地下水がある", "Groundwater present"), False)
        self.spin_water = _spin(_t("地面から地下水まで:", "Ground to water table:"), 1.5, 0.0, 10.0, 0.1, " m")
        form.addRow(QtWidgets.QLabel(_t(
            "標準の値は、おおよそのめやすです。土質調査の結果があれば、その値を入れてください。<br>"
            "粘性土で φ と c の両方を入れると、持ちが良く出すぎることがあります。迷ったら片方を 0 にします。",
            "Typical values are rough guides. Use your soil investigation results if available.<br>Entering both friction and cohesion can overestimate the strength; use 0 for one if unsure.")))
        self.chk_remove = _check(_t("埋め戻しながら切梁を下から外すときも計算する", "Also check strut removal during backfilling"), True)

        _page(_t("描く物", "Drawing"))
        self.chk_ends = _check(_t("溝の両端にも矢板を入れる（妻の土留め）", "Close both ends with sheets"), True)
        self.chk_earth = _check(_t("掘削の底を描く", "Draw the trench bottom"), True)
        self.combo_scale = _combo(_t("図面の単位:", "Drawing unit:"), [_t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"), _t("1 = 1 m（m単位の図面をそのまま読み込んだ線）", "1 = 1 m (drawing made in meters)")])
        form.addRow(QtWidgets.QLabel(_t("選んだ線が、溝の中心で、地面の高さになります。<br>線に高さがあると、区間ごとの平均の高さに置きます。<br>矢板とパネルの断面は、形を簡単にして描きます。",
                                       "The selected line is the trench center at ground level.<br>Sloping lines use the average height of each section.<br>Sheet and panel sections are simplified.")))

        self.lbl_check = QtWidgets.QLabel()
        self.lbl_check.setWordWrap(True)
        whole.addWidget(self.lbl_check)
        note = QtWidgets.QLabel(_t(
            "施工計画のための簡易計算です。実際に掘る前に、必ず土止め支保工の作業主任者と技術者が、現場の土と水を見て確かめてください。",
            "Simplified calculation for planning. A qualified engineer must check the actual soil and water before digging."))
        note.setWordWrap(True)
        note.setStyleSheet("color: #666;")
        whole.addWidget(note)
        buttons = QtWidgets.QHBoxLayout()
        self.btn_ok = QtWidgets.QPushButton(_t("土留めを組む", "Build the shoring"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        self.btn_excel = QtWidgets.QPushButton(_t("数量と計算書をExcelに出す", "Export quantities and calculation"))
        self.btn_excel.setStyleSheet("padding: 8px;")
        self.btn_excel.clicked.connect(self.export)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        for button, wide in ((self.btn_ok, 2), (self.btn_excel, 2), (btn_cancel, 1)):
            buttons.addWidget(button, wide)
        whole.addLayout(buttons)
        self.combo_soil.setCurrentIndex(1)
        self.busy = False
        self.refresh()

    def _later(self, *_args):
        if not self.busy:
            self.timer.start()

    def on_kind(self, *_args):
        self.spin_strut.setValue(50 if self.combo_kind.currentIndex() == 0 else 200)
        self._later()

    def on_soil(self, *_args):
        i = self.combo_soil.currentIndex()
        if i < len(Shoring.SOILS):
            for spin, value in zip((self.spin_weight, self.spin_angle, self.spin_stick), Shoring.SOILS[i][2:]):
                spin.setValue(value)
        self._later()

    def get_values(self):
        depth, sheet, kind = self.spin_depth.value(), self.combo_sheet.currentIndex(), self.combo_kind.currentIndex()
        count = self.combo_count.currentIndex()
        if count == 0:
            count = Shoring.advise(depth) if kind == 0 else max(1, min(3, math.ceil(depth / 1.7)))
        else:
            count -= 1
        if kind and count == 0:
            count = 1                                   # たて込み簡易土留めは、切梁がないと立たない
        return {
            "kind": kind, "kind_name": self.kinds[kind], "depth": depth, "width": self.spin_width.value(), "above": self.spin_above.value(), "count": count,
            "first": self.spin_first.value(), "last": self.spin_last.value(), "pitch": self.spin_pitch.value(), "strut": self.spin_strut.value(),
            "family": "wood" if sheet == 1 else "steel", "sheet": sheet - 2 if sheet > 1 else None, "waler": self.combo_waler.currentIndex() - 1 if self.combo_waler.currentIndex() > 0 else None,
            "panel": self.spin_panel.value(), "panel_high": self.spin_high.value(), "panel_in": self.spin_in.value(), "panel_limit": self.spin_limit.value(),
            "soil_name": self.combo_soil.currentText(), "weight": self.spin_weight.value(), "angle": self.spin_angle.value(), "stick": self.spin_stick.value(), "load": self.spin_load.value(),
            "water": self.spin_water.value() if self.chk_water.isChecked() else None, "remove": self.chk_remove.isChecked(),
            "ends": self.chk_ends.isChecked(), "earth": self.chk_earth.isChecked(), "scale": 1000.0 if self.combo_scale.currentIndex() == 0 else 1.0,
        }

    def refresh(self):
        v = self.get_values()
        sheets = v["kind"] == 0
        for w in (self.combo_sheet, self.combo_waler, self.spin_pitch, self.chk_remove, self.chk_ends):
            w.setEnabled(sheets)
        for w in (self.spin_panel, self.spin_high, self.spin_in, self.spin_limit):
            w.setEnabled(not sheets)
        self.spin_water.setEnabled(self.chk_water.isChecked())
        self.spin_last.setEnabled(v["count"] > 1)
        self.d, stop, text = None, "", ""
        try:
            self.lines = trenches(self.edges, v)
            self.d = Shoring.Design(v)
        except Shoring.ShoringError as e:
            stop = why(e)
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeTrenchShoring: {e}\n")
            stop = str(e)
        lines = []
        if stop:
            lines.append(f"<span style='color:#c62828;'>{stop}</span>")
        else:
            d = self.d
            rows = [(_t("溝の長さ", "Trench length"), f"{sum(t.length for t in self.lines):,.2f} m")]
            if sheets:
                rows += [(_t("矢板", "Sheets"), _t(*Shoring.SHEETS[d.sheet][:2])), (_t("矢板の長さ（根入れ）", "Sheet length (embedment)"), f"{d.long:.1f} m（{d.embed_used:.2f} m）")]
                if d.waler is not None:
                    rows.append((_t("腹起し", "Walers"), _t(*Shoring.WALERS[d.waler][:2])))
            rows.append((_t("切梁の深さ", "Strut levels"), " / ".join(f"{z:.2f}" for z in d.levels) + " m" if d.levels else _t("なし（自立）", "None")))
            text = "<table>" + "".join(f"<tr><td>{a}　</td><td><b>{b}</b></td></tr>" for a, b in rows)
            for name, value, limit, unit, ok in verdicts(d):
                mark = "OK" if ok else "NG"
                text += f"<tr><td>{name}　</td><td><span style='color:{'#2e7d32' if ok else '#c62828'};'><b>{mark}</b>　{value:.1f} / {limit:g} {unit}</span></td></tr>"
            text += "</table>"
            if not d.passed():
                lines.append("<span style='color:#c62828;'>" + _t("NG の項目があります。切梁の段数を増やす・間隔を狭くする・大きい部材に替えるなどで直してください。形は作れます。",
                                                                  "Some items are NG. Add strut levels, reduce the spacing or use stronger members. The model can still be built.") + "</span>")
            bad, good = cautions(d, v)
            lines += [f"<span style='color:#c62828;'>{t}</span>" for t in bad] + good
        self.lbl_result.setText(text)
        self.lbl_check.setText("<br>".join(lines))
        self.btn_ok.setEnabled(self.d is not None)
        self.btn_excel.setEnabled(self.d is not None)
        self.paint(v)

    def paint(self, v):
        w, h = PICTURE
        image = QtGui.QPixmap(w, h)
        image.fill(QtGui.QColor(255, 255, 255))
        painter = QtGui.QPainter(image)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            if self.d is not None:
                self._paint(painter, w, h, v)
        except Exception as e:                          # 絵が描けなくても、計算は使えるようにする
            FreeCAD.Console.PrintLog(f"MakeTrenchShoring: {e}\n")
        finally:
            painter.end()
        self.picture.setPixmap(image)

    def _paint(self, painter, w, h, v):
        """断面の図。左右の壁と切梁、うしろの土圧"""
        d, soil = self.d, self.d.soil
        toe = d.depth + d.embed_used
        k = min((h - 60) / (toe + v["above"]), (w - 210) / v["width"])
        left, top = w / 2 - v["width"] * k / 2, 30 + v["above"] * k
        right = left + v["width"] * k

        def _y(z):
            return top + z * k

        def _fill(color, *box):
            painter.fillRect(QtCore.QRectF(*box), QtGui.QColor(*color))

        def _text(x, y, wide, text, flag=QtCore.Qt.AlignLeft):
            painter.drawText(QtCore.QRectF(x, y, wide, 16), flag, text)

        _fill((238, 226, 205), 0, _y(0), left, h)
        _fill((238, 226, 205), right, _y(0), w, h)
        _fill((226, 210, 184), left, _y(d.depth), right - left, h)
        if soil.water is not None and soil.water < toe:
            for a, b in ((0, left), (right, w)):
                _fill((190, 215, 235), a, _y(soil.water), b - a, 2)
        peak = max(soil.active(z) + soil.push(z, d.depth) for z in [d.depth * i / 20 for i in range(21)]) or 1.0
        reach = 70.0
        for s, x in ((1, right), (-1, left)):           # 土圧の図
            points = [QtCore.QPointF(x + s * 8, _y(0))]
            points += [QtCore.QPointF(x + s * (8 + reach * (soil.active(z) + soil.push(z, d.depth)) / peak), _y(z)) for z in [d.depth * i / 30 for i in range(31)]]
            points.append(QtCore.QPointF(x + s * 8, _y(d.depth)))
            painter.setPen(QtGui.QPen(QtGui.QColor(200, 60, 50)))
            painter.setBrush(QtGui.QColor(230, 120, 100, 90))
            painter.drawPolygon(QtGui.QPolygonF(points))
        for x in (left - 5, right):
            _fill((70, 82, 100), x, _y(-v["above"]), 5, (toe + v["above"]) * k)
        for z in d.levels:
            _fill((150, 158, 170), left, _y(z) - 6, 8, 12)
            _fill((150, 158, 170), right - 8, _y(z) - 6, 8, 12)
            _fill((235, 180, 20), left + 8, _y(z) - 3, right - left - 16, 6)
        painter.setPen(QtGui.QPen(QtGui.QColor(40, 45, 55)))
        _text(right + 12, _y(d.depth) - 8, 130, f"{soil.active(d.depth) + soil.push(d.depth, d.depth):.1f} kN/m²")
        _text(left - 122, _y(d.depth) - 8, 60, f"{d.depth:.2f} m")
        _text(left - 122, _y(toe) - 14, 116, _t(f"根入れ {d.embed_used:.2f} m", f"Embed {d.embed_used:.2f} m"))
        _text(left, 4, right - left, f"{v['width']:.2f} m", QtCore.Qt.AlignHCenter)
        for z in d.levels:
            _text(8, _y(z) - 8, 60, f"{z:.2f} m")

    def export(self, *_args):
        self.timer.stop()
        self.refresh()
        if not self.btn_excel.isEnabled():
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("数量と計算書をExcelに出す", "Export to Excel"), _t("簡易土留め.xlsx", "trench_shoring.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        path = path if path.lower().endswith(".xlsx") else path + ".xlsx"
        v = self.get_values()
        try:
            save_excel(path, self.lines, self.d, v, build(self.lines, self.d, v)[1])
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeTrenchShoring: {e}\n")
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(f"保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてください。\n{e}", f"Could not save. If the file is open in Excel, close it first.\n{e}"))
            return
        self.lbl_check.setText(_t(f"保存しました: {path}", f"Saved: {path}"))

    def accept(self):
        self.timer.stop()
        self.refresh()                                  # 入力した直後に押されても、最新の値で組む
        if self.btn_ok.isEnabled():
            super(ShoringDialog, self).accept()


# ---------------------------------------------------------------- コマンド
class Tool_MakeTrenchShoring:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "trench_shoring.png").replace("\\", "/"),
            "MenuText": "簡易土留めを組む",
            "ToolTip": "溝の中心の線に沿って、矢板・腹起し・切梁や、たて込み簡易土留めを組みます。根入れと部材の強さを計算し、計算書と数量をExcelに出します",
        }

    def create(self, lines, d, v):
        doc = FreeCAD.ActiveDocument
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("簡易土留めを組む", "Trench Shoring"), initial_text=_t("矢板と切梁を並べています...", "Placing the sheets and struts..."))
                with undo_step(doc, "MakeTrenchShoring"):
                    parts, count = build(lines, d, v)
                    rows = quantities(lines, d, v, count)
                    bar.update(60)
                    box = doc.addObject("App::Part", "TrenchShoring")
                    box.Label = _t(f"簡易土留め（深さ{v['depth']:g}m・長さ{sum(t.length for t in lines):.1f}m）", f"Trench shoring ({v['depth']:g} m deep, {sum(t.length for t in lines):.1f} m long)")
                    box.addProperty("App::PropertyStringList", "Quantities", "Quantities")
                    checks = [(a, f"{b:.1f} / {c:g} {u} {'OK' if ok else 'NG'}", "") for a, b, c, u, ok in verdicts(d)]
                    box.Quantities = [f"{a}: {b} {c}".strip() for a, b, c in rows + conditions(d, v) + checks]
                    for name, shape, color in parts:
                        obj = doc.addObject("Part::Feature", "ShoringPart")
                        obj.Shape, obj.Label = shape, name
                        view = getattr(obj, "ViewObject", None)
                        if view is not None:
                            view.ShapeColor = color
                            view.LineColor = tuple(c * 0.6 for c in color)
                            view.LineWidth = 1
                        box.addObject(obj)
                    bar.update(90, _t("画面を更新しています...", "Updating the view..."))
                    doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeTrenchShoring: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"土留めを組めませんでした。\n{e}", f"The shoring could not be built.\n{e}"))
            return None
        return rows

    def Activated(self):
        edges = selected_edges() if FreeCAD.ActiveDocument else []
        if not edges:
            QtWidgets.QMessageBox.information(None, _t("線を選んでください", "Select a line"), _t(
                "溝の中心の線を選んでから、もう一度押してください。\n\n使える線:\n・ドラフトの線、連続線、円弧、スプライン\n・スケッチの線\n・読み込んだDXFなどの線（レイヤーやグループごと選べます）",
                "Select the center line of the trench, then run this tool again.\n\nYou can use Draft lines, wires, arcs and splines, sketch lines, and lines imported from DXF."))
            return
        dlg = ShoringDialog(edges, parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        rows = self.create(dlg.lines, dlg.d, dlg.get_values())
        if not rows:
            return
        gui_doc = FreeCADGui.ActiveDocument
        if gui_doc is not None and hasattr(gui_doc.ActiveView, "fitAll"):
            gui_doc.ActiveView.fitAll()
        text = "\n".join(f"{a}: {b if isinstance(b, str) else format(b, ',')} {c}" for a, b, c in rows)
        failed = [a for a, _b, _c, _u, ok in verdicts(dlg.d) if not ok]
        if failed:
            text += "\n\n" + _t("NG の項目: ", "NG items: ") + "、".join(failed)
        QtWidgets.QMessageBox.information(None, _t("土留めを組みました", "Shoring built"), text + "\n\n" + _t(
            "数量と判定は、モデル一覧の「簡易土留め」のプロパティにも残ります。\n掘る前に、必ず作業主任者と技術者が現場を見て確かめてください。",
            "Quantities and results are also stored in the model properties.\nA qualified engineer must check the site before digging."))


FreeCADGui.addCommand("Construction_MakeTrenchShoring", Tool_MakeTrenchShoring())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/TrackKit.py
"""鉄道の軌道を作る画面と立体。在来線・私鉄・新幹線・路面電車のボタンから使う"""
import datetime
import math

import FreeCAD
import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.RoadGeometry as RoadGeometry
import Core.RuleTable as RuleTable
import Core.SheetFile as SheetFile
import Core.Track as Track
from Core.Language import tr as _t
from Core.QtCompat import QtWidgets
from Tool.Construction.MakePathRoad import edge_points, saved_profiles, selected_edges

TITLES = {Track.JR: ("在来線の軌道", "Conventional Railway Track"), Track.PRIVATE: ("私鉄の軌道", "Private Railway Track"), Track.BULLET: ("新幹線の軌道", "Shinkansen Track"), Track.TRAM: ("路面電車の軌道", "Tram Track")}
SAG = 6.0                                        # 曲線を短い直線で表すときのずれ（mm）
MOST = 1200                                      # 断面の数の上限
TIES = 5000                                      # 枕木の数の上限
PLAIN = 500                                      # 締結装置がこれより多いと、1か所を1つの立体にして軽くする
HEAVY = 800                                      # これより多いと、重くなると知らせる
LOOKS = {"rail": ("レール", "Rails", (0.45, 0.33, 0.27)), "ballast": ("道床（砂利）", "Ballast", (0.55, 0.52, 0.48)), "mortar": ("てん充層（CAモルタル）", "CA mortar layer", (0.35, 0.36, 0.38)),
         "base": ("路盤コンクリート", "Concrete base", (0.70, 0.70, 0.68)), "pave": ("舗装", "Pavement", (0.42, 0.43, 0.45)), "bed": ("枕木のまわりのコンクリート", "Concrete bed", (0.66, 0.66, 0.64)),
         "soil": ("路盤の土", "Roadbed soil", (0.62, 0.52, 0.38)), "sleeper": ("枕木", "Sleepers", (0.76, 0.76, 0.74)), "wood": ("枕木", "Sleepers", (0.42, 0.29, 0.19)),
         "slab": ("軌道スラブ", "Track slabs", (0.80, 0.80, 0.78)), "knob": ("突起コンクリート", "Concrete stoppers", (0.62, 0.62, 0.60)), "clip": ("締結装置", "Fasteners", (0.25, 0.26, 0.28))}
SOURCES = {
    "mlit": ("国土交通省 鉄道に関する技術上の基準を定める省令等の解釈基準（2024年3月）", "MLIT, interpretation of the technical standards for railways (March 2024)", "https://www.mlit.go.jp/tetudo/content/20240315interpretation.pdf"),
    "steel": ("日本製鉄 レールの断面寸法", "Nippon Steel, rail sections", "https://www.nipponsteel.com/product/construction/handbook/pdf/4-1.pdf"),
    "jpci": ("プレストレストコンクリート工学会「PCまくらぎ」", "Japan Prestressed Concrete Institute, concrete sleepers", "https://jpci.or.jp/eeee/v57/570584.pdf"),
    "jci": ("日本コンクリート工学会 JIS規格PCまくらぎの報告（2014年）", "Japan Concrete Institute, report on JIS concrete sleepers (2014)", "https://www.data.jci-net.or.jp/data_pdf/36/036-02-2058.pdf"),
    "slab": ("日本コンクリート工学会 鉄道用軌道スラブの論文（2018年）", "Japan Concrete Institute, paper on railway track slabs (2018)", "https://www.data.jci-net.or.jp/data_pdf/40/040-01-2006.pdf"),
    "own": ("このツールの目安（基準の資料はありません）", "A typical value set by this tool (no published source)", ""),
}


def why(e):
    return {"bend": _t("曲がりがきつすぎて、軌道の内側がつぶれます。曲線の半径を大きくしてください。", "A curve is too tight for this track. Use a larger curve radius."),
            "line": _t("使える線がありません。", "No usable line was found."),
            "narrow": _t("枕木が短くて、レールが載りません。枕木の種類を変えてください。", "The sleepers are too short for this gauge. Choose another sleeper."),
            "ties": _t(f"枕木が {TIES:,} 本を超えます。線を分けてください。", f"More than {TIES:,} sleepers. Split the line."),
            "close": _t("2つの軌道が近すぎます。線路の間隔を広げてください。", "The two tracks are too close. Increase the track spacing."),
            "many": _t("線が細かすぎるか、長すぎます。線を分けてください。", "The line is too long or too detailed. Split it.")}.get(e.reason, str(e))


# ---------------------------------------------------------------- 線
def paths_of(edges, v, shape):
    """選んだ線 → [Path, ...], 入れた曲線の一覧。線がないときは、原点から X の向きにまっすぐ"""
    k = v["scale"]
    if edges:
        chains = RoadGeometry.join_edges([[tuple(c / k for c in p) for p in edge_points(e, SAG * k)] for e in edges], 10.0)
    else:
        chains = [([(0.0, 0.0, 0.0), (v["length"], 0.0, 0.0)], [(1.0, 0.0), (1.0, 0.0)], False)]
    out, curves = [], []
    for points, marks, closed in chains:
        if v["reverse"]:
            points, marks = RoadGeometry.reverse_path(points, marks)
        spiral = ("length", v["run"] * Track.cant_for(v, v["radius"] / 1000)) if v["ease"] else None
        points, marks, made = RoadGeometry.round_corners(points, marks, closed, v["radius"], SAG, spiral)
        curves += made
        grade, cuts = None if v["height"] == 0 else v["grade"] / 1000, []
        if v["height"] >= 2:
            road = v["plan"]
            grade = lambda s, road=road: road.height(s / 1000 + road.s[0]) * 1000
            cuts = [(s - road.s[0]) * 1000 for s in road.cuts(5.0)]
        out.append(Track.Path(points, marks, closed, shape, grade, cuts, MOST))
    if not out:
        raise Track.TrackError("line")
    if shape.kind != Track.SLAB and sum(len(p.sleepers()) for p in out) * len(shape.sides) > TIES:
        raise Track.TrackError("ties")
    return out, curves


# ---------------------------------------------------------------- 立体
def sweep(path, loops, k, label):
    """線に沿って伸びる部品。loops は、path.places の所ごとの断面の輪郭"""
    wires = []
    for place, loop in zip(path.places, loops):
        points = [FreeCAD.Vector(*(c * k for c in path.world(place, u, z))) for u, z in loop]
        wires.append(Part.Wire([Part.makeLine(a, b) for a, b in zip(points, points[1:] + points[:1])]))
    solid = Part.makeLoft(wires, True, True)
    if solid.Volume < 0:
        solid.reverse()
    return Kit.check_shape(solid, label)


def _plate(points, high):
    """XZ の多角形を、Y の両側へ同じだけ押し出す"""
    face = Part.Face(Part.makePolygon([FreeCAD.Vector(x, -high / 2, z) for x, z in points + points[:1]]))
    return face.extrude(FreeCAD.Vector(0, high, 0))


def sleeper_shape(shape):
    """枕木1本。上の面が Z = 0、長い向きが Y（線の左）、X が線の向き"""
    w, t, h, long = shape.wide, shape.top, shape.tall, shape.long
    body = _plate([(-w / 2, -h), (w / 2, -h), (t / 2, 0.0), (-t / 2, 0.0)], long)
    if not Track.SLEEPERS[shape.v["sleeper"]][6]:
        return body
    a = shape.centers / 2 - 170                         # コンクリートの枕木は、まん中の上が低い
    deep = Track.SHOW * 0.6
    dent = Part.Face(Part.makePolygon([FreeCAD.Vector(-w, y, z) for y, z in ((-a, 1.0), (-a + 90, -deep), (a - 90, -deep), (a, 1.0), (-a, 1.0))]))
    return body.cut(dent.extrude(FreeCAD.Vector(2 * w, 0, 0)))


def clip_shape(shape, plain=False):
    """1本の枕木（スラブでは1か所）の、左右の締結装置。上の面が Z = 0。plain は、板と金具を1つの立体にした軽い形"""
    parts = []
    thick, wide = (Track.PLATE, 200.0) if shape.kind == Track.SLAB else (Track.PAD, min(150.0, shape.top - 20))
    foot = shape.foot
    for s in (-1, 1):
        y = s * shape.centers / 2
        if plain:
            a, b, c, high = foot / 2 + 2, foot / 2 + 42, foot / 2 + 55, thick + 32
            loop = [(-c, 0), (c, 0), (c, thick), (b, thick), (b, high), (a, high), (a, thick), (-a, thick), (-a, high), (-b, high), (-b, thick), (-c, thick)]
            face = Part.Face(Part.makePolygon([FreeCAD.Vector(-wide / 2, y + u, z) for u, z in loop + loop[:1]]))
            parts.append(face.extrude(FreeCAD.Vector(wide, 0, 0)))
            continue
        parts.append(Part.makeBox(wide, foot + 110, thick, FreeCAD.Vector(-wide / 2, y - foot / 2 - 55, 0)))
        for e in (-1, 1):                               # 底の端を押さえる金具
            edge = y + e * foot / 2
            low = edge + 2 if e > 0 else edge - 42
            parts.append(Part.makeBox(70, 40, 32, FreeCAD.Vector(-35, low, thick)))
            parts.append(Part.makeCylinder(11, 22, FreeCAD.Vector(0, low + 20, thick + 32)))
    return Part.makeCompound(parts)


def slab_shape(shape, long):
    """軌道スラブ1枚。両端のまん中に、突起が入る半円の切り欠き"""
    _l, wide, thick = Track.SLAB_SIZE
    body = Part.makeBox(long, wide, thick, FreeCAD.Vector(-long / 2, -wide / 2, -thick))
    r, gap = Track.KNOB / 2 + 40, (Track.PITCH - Track.SLAB_SIZE[0]) / 2
    for s in (-1, 1):
        body = body.cut(Part.makeCylinder(r, thick + 2, FreeCAD.Vector(s * (long / 2 + gap), 0, -thick - 1)))
    return body


def spread(shape, spots, k):
    """同じ形を、あちこちに置く。spots = [(原点, 進む向き, 左向き, 上向き), ...]"""
    Kit.check_shape(shape, "")
    if k != 1.0:
        shape = shape.copy()
        shape.scale(k)
    out = []
    for p, x, y, z in spots:
        one = Part.makeCompound([shape])
        one.Placement = FreeCAD.Placement(FreeCAD.Matrix(x[0], y[0], z[0], p[0] * k, x[1], y[1], z[1], p[1] * k, x[2], y[2], z[2], p[2] * k, 0, 0, 0, 1))
        out.append(one)
    return out


def build(paths, step=None):
    shape = paths[0].shape
    v, k, out = shape.v, shape.v["scale"], []
    wood = not Track.SLEEPERS[v["sleeper"]][6]
    many = sum(len(p.slabs()) * 8 if shape.kind == Track.SLAB else len(p.sleepers()) for p in paths) * len(shape.sides) * 2
    for n, path in enumerate(paths):
        tail = f" {n + 1}" if len(paths) > 1 else ""

        def _add(key, made, look=None):
            label, color = _t(*LOOKS[look or key][:2]), LOOKS[look or key][2]
            out.append(("Track_" + key.capitalize(), label + tail, made[0] if len(made) == 1 else Part.makeCompound(made), color))
            if step:
                step(5 + 90 * (n + min(len(out) / (8 * (n + 1)), 1.0)) / len(paths))
        rows = [shape.parts(place[3]) for place in path.places]
        cuts = rows[0]

        def _sweep(key):
            return [sweep(path, [row[key][i] for row in rows], k, _t(*LOOKS[key][:2])) for i in range(len(cuts[key]))]
        for key in ("soil", "base", "mortar", "ballast", "bed", "pave"):
            if key in cuts and (key not in ("pave", "bed") or v["pave"]):
                _add(key, _sweep(key))
        if shape.kind == Track.SLAB:
            slabs = path.slabs()
            pitch = slabs[0][1]
            body = slab_shape(shape, pitch - (Track.PITCH - Track.SLAB_SIZE[0]))
            _add("slab", spread(body, [path.stand(s, d, shape.seat) for d in shape.sides for s, _l in slabs], k))
            if len(slabs) > 1:
                high = Track.SLAB_SIZE[2] + Track.MORTAR
                _add("knob", spread(Part.makeCylinder(Track.KNOB / 2, high, FreeCAD.Vector(0, 0, -high)), [path.stand(s + pitch / 2, d, shape.seat) for d in shape.sides for s, _l in slabs[:-1]], k))
            holds = [s + (i - 3.5) * pitch / 8 for s, _l in slabs for i in range(8)]
        else:
            holds = path.sleepers()
            _add("sleeper", spread(sleeper_shape(shape), [path.stand(s, d, shape.seat) for d in shape.sides for s in holds], k), "wood" if wood else None)
        if v["clips"]:
            _add("clip", spread(clip_shape(shape, many > PLAIN), [path.stand(s, d, shape.seat) for d in shape.sides for s in holds], k))
        _add("rail", _sweep("rail"))
    return out


# ---------------------------------------------------------------- 数量と基準
def amounts(q, v):
    """[(項目, 値, 単位), ...]"""
    out = [(_t("線の長さ（水平）", "Line length (horizontal)"), q["length"], "m"), (_t("軌道の長さ（レール2本で1つ）", "Track length (two rails = one track)"), q["track"], "m"), (_t("レールの長さの合計", "Total rail length"), q["rail"], "m"),
           (_t("レールの重さ", "Rail weight"), q["steel"], "t")]
    if q["sleepers"]:
        out.append((_t("枕木", "Sleepers"), q["sleepers"], _t("本", "pcs")))
    if q["slabs"]:
        out.append((_t("軌道スラブ", "Track slabs"), q["slabs"], _t("枚", "pcs")))
    out.append((_t("締結装置（レールを留める所）", "Fasteners (rail seats)"), q["fasteners"], _t("か所", "places")))
    for key in ("ballast", "mortar", "base", "pave", "bed", "soil"):
        if q.get(key, 0) > 0 and (v["pave"] or key not in ("pave", "bed")):
            out.append((_t(*LOOKS[key][:2]), q[key], "m³"))
    return out


def standards(paths, family):
    """使った基準の表（RuleTable の形）"""
    shape = paths[0].shape
    v, out = shape.v, []
    rail, tie = Track.RAILS[v["rail"]], Track.SLEEPERS[v["sleeper"]]
    tram = family == Track.TRAM

    def _add(name, now, rule, source, same=None):
        out.append((name, now, rule, source, same))

    def _mm(x):
        return f"{x:,.0f} mm"
    _add(_t("軌間（レールの内側の幅）", "Gauge (between the rails)"), _mm(v["gauge"]), _mm(1435) if family == Track.BULLET else "762 / 1,067 / 1,372 / 1,435 mm", "mlit", v["gauge"] == 1435 if family == Track.BULLET else True)
    tight = min(p.tightest for p in paths)
    least = 100 if v["gauge"] == 762 else Track.LEAST.get(family)
    now = _t("直線だけ", "Straight only") if math.isinf(tight) else f"{tight:,.0f} m"
    if tram:
        _add(_t("いちばんきつい曲線の半径", "Tightest curve radius"), now, _t("路面電車は別の規則です。走る車両に合わせてください", "Trams follow other rules. Match the vehicles"), "own")
    else:
        _add(_t("いちばんきつい曲線の半径", "Tightest curve radius"), now, _t(f"{least} m 以上", f"{least} m or more"), "mlit", tight >= least * 0.995)
    if v["cant_way"] and v["kind"] != Track.PAVED:
        _add(_t("カント（外側のレールを上げる高さ）", "Cant (raise of the outer rail)"), _t(f"最大 {max(p.cant for p in paths):,.0f} mm", f"up to {max(p.cant for p in paths):,.0f} mm"), "C = G V² / (127 R)" + ("" if math.isinf(tight) else f" = {v['gauge'] * v['speed'] ** 2 / (127 * tight):,.0f} mm"), "mlit")
        top = v["gauge"] ** 2 / (6 * 1700)
        _add(_t("カントの上限", "Cant limit"), _mm(v["most"]), _t(f"G² / (6H)。車両の重心の高さ H が 1.7 m なら {top:,.0f} mm", f"G² / (6H): {top:,.0f} mm for a center of gravity at 1.7 m"), "mlit", v["most"] <= top + 0.5)
        _add(_t("カントを変える長さ", "Cant transition length"), _t(f"カントの {v['run']:g} 倍", f"{v['run']:g} x cant"), _t("カントの 450 倍（200 km/h 以上の新幹線）", "450 x cant (Shinkansen, 200 km/h or more)") if family == Track.BULLET else _t("カントの 400 倍（車軸の間が 2.5 m を超える車両）", "400 x cant (wheelbase over 2.5 m)"), "mlit", v["run"] >= (450 if family == Track.BULLET else 400))
    steep = max(p.steep for p in paths)
    if tram:
        _add(_t("勾配", "Grade"), f"{steep:.1f} ‰", _t("走る車両に合わせてください", "Match the vehicles"), "own")
    else:
        _add(_t("勾配", "Grade"), f"{steep:.1f} ‰", _t(f"{Track.STEEPEST[family]} ‰ 以下（貨物の機関車は 25 ‰）", f"{Track.STEEPEST[family]}‰ or less (25‰ with freight locomotives)") if family != Track.BULLET else _t("25 ‰ 以下（むずかしい所は 35 ‰）", "25‰ or less (35‰ where difficult)"), "mlit", steep <= Track.STEEPEST[family] + 0.05)
    if v["lines"] == 2:
        add = 800 if family == Track.BULLET else 600
        _add(_t("線路の間隔（複線）", "Track spacing (double track)"), _mm(v["apart"]), _t(f"車両の限界の幅 ＋ {add} mm 以上", f"Vehicle gauge width + {add} mm or more"), "mlit")
    _add(_t("レール", "Rail"), f"{_t(*rail[:2])}: {rail[2]:g} × {rail[3]:g} mm", _t(f"高さ {rail[2]:g}・底の幅 {rail[3]:g}・頭の幅 {rail[4]:g} mm", f"height {rail[2]:g}, base {rail[3]:g}, head {rail[4]:g} mm"), "own" if v["rail"] == "30A" else "steel", True)
    if shape.kind == Track.SLAB:
        _add(_t("軌道スラブ", "Track slab"), "4,950 × 2,340 × 160 mm", "4,950 × 2,340 × 160 mm", "slab", True)
        _add(_t("てん充層の厚さ", "Mortar layer thickness"), _mm(Track.MORTAR), "50 mm", "slab", True)
        _add(_t("締結装置の間隔", "Fastener spacing"), _mm(paths[0].slabs()[0][1] / 8), "625 mm", "slab")
        _add(_t("路盤コンクリート・突起", "Concrete base and stoppers"), f"{Track.BASE_WIDE:,.0f} × {v['base']:,.0f} mm, φ{Track.KNOB:g}", _t("形を見せるための大きさ", "For appearance only"), "own")
    else:
        known = {"pc3": ("2,000 × 240 × 174 mm", "jpci"), "pc6": ("2,000 × 240 × 200 mm", "jpci"), "pc3t": ("2,400 × 300 × 219 mm", "jpci")}.get(v["sleeper"])
        size = f"{tie[2]:,.0f} × {tie[3]:g} × {tie[5]:g} mm"
        _add(_t("枕木の大きさ", "Sleeper size"), size, known[0] if known else _t("会社や路線で違います", "Varies by company and line"), known[1] if known else "own", True if known else None)
        _add(_t("枕木の数（25 m あたり）", "Sleepers per 25 m"), f"{v['count']}", _t("39 本（在来線の標準。37～43 本で検討）", "39 (conventional lines; 37 to 43 studied)"), "jci", 37 <= v["count"] <= 43) if family != Track.BULLET else _add(_t("枕木の数（25 m あたり）", "Sleepers per 25 m"), f"{v['count']}", "43", "own", v["count"] == 43)
        if shape.kind == Track.BALLAST:
            _add(_t("枕木の下の道床の厚さ", "Ballast under the sleepers"), _mm(v["deep"]), _t("250 mm（在来線の標準。150～300 mm で検討）", "250 mm (conventional lines; 150 to 300 mm studied)"), "jci", 150 <= v["deep"] <= 300) if family != Track.BULLET else _add(_t("枕木の下の道床の厚さ", "Ballast under the sleepers"), _mm(v["deep"]), "300 mm", "own", v["deep"] == 300)
            _add(_t("道床の肩の幅・のり面", "Ballast shoulder and slope"), f"{v['shoulder']:,.0f} mm, 1:{v['fill']:g}", _t("路線に合わせて決めてください", "Set to suit the line"), "own")
    return out


def notes_of(v, family):
    out = [_t("計画の形と数量の目安です。本物の軌道は、鉄道会社の基準と専門の技術者の設計で決めます。", "For planning only. Real track follows the railway company's standards and a design by qualified engineers."),
           _t("分岐器、継目板、ガードレール、伸縮継目は入っていません。曲線で軌間を広げるスラックと、レールを内側へ傾ける角度も付けていません。", "Turnouts, joint bars, guard rails and expansion joints are not included, nor are gauge widening in curves and the inward tilt of the rails.")]
    if v["kind"] == Track.BALLAST:
        out.append(_t("道床の量は、枕木が入る分を引いた、締めたあとの体積です。立体では、枕木と道床が重なっています。", "Ballast is the compacted volume without the sleepers. In the model, the sleepers and ballast overlap."))
    return out


def save_excel(path, paths, q, family, label):
    shape = paths[0].shape
    v = shape.v
    today = _t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}")
    rows = [[(_t(*TITLES[family]), "title")], [(f"{label}　{today}", "note")], [], [(h, "head") for h in (_t("項目", "Item"), _t("値", "Value"), _t("単位", "Unit"))]]
    rows += [[(a, "label"), (b if isinstance(b, int) else round(float(b), 2), "center" if isinstance(b, int) else "metre"), (c, "center")] for a, b, c in amounts(q, v)]
    rows += [[]] + [[(f"・{text}", "note")] for text in notes_of(v, family)]
    sheets = [SheetFile.Sheet(_t("数量", "Quantities"), [46, 18, 12], rows, 0, False)]
    rows = [[(_t("測点ごとの高さとカント", "Levels and cant by station"), "title")], [(_t("X・Y は図面の座標です。レールの高さは、内側（低い方）のレールの上の面です。", "X and Y are drawing coordinates. Rail level is the top of the inner (lower) rail."), "note")], [],
            [(h, "head") for h in (_t("線", "Line"), _t("距離 m", "Distance, m"), "X m", "Y m", _t("レールの高さ m", "Rail level, m"), _t("路盤の高さ m", "Roadbed level, m"), _t("曲線の半径 m", "Curve radius, m"), _t("カント mm", "Cant, mm"))]]
    for n, one in enumerate(paths, 1):
        places = [20000.0 * i for i in range(int(one.length / 20000) + 1)]
        if one.length - places[-1] > 1:
            places.append(one.length)
        for s in places:
            p = one.at(s)
            level, bend = one.level(p), abs(p[4])
            turn = _t("左", "L") if p[4] > 0 else _t("右", "R")
            rows.append([(n, "center")] + [(round(c / 1000, 3), "metre") for c in (s, p[0][0], p[0][1], level, level - shape.depth)] + [(f"{turn} {1 / bend / 1000:,.0f}" if bend else "∞", "center"), (round(abs(p[3]), 1), "metre")])
    sheets.append(SheetFile.Sheet(_t("測点ごと", "By station"), [8, 14, 14, 14, 16, 16, 18, 12], rows, 4, False))
    sheets.append(RuleTable.sheet(standards(paths, family), SOURCES))
    SheetFile.save(path, sheets)


# ---------------------------------------------------------------- 画面
class TrackDialog(Kit.KitDialog):
    PICTURE = (460, 300)

    def __init__(self, family, edges=(), parent=None):
        super(TrackDialog, self).__init__(_t(*TITLES[family]), parent)
        self.family, self.edges, self.state = family, list(edges or ()), None
        self.profiles = saved_profiles() if edges else []
        kinds = Track.KINDS[family]
        self.page(_t("軌道", "Track"))
        self.combo_kind = self.combo(_t("種類:", "Type:"), [_t(*k[:2]) for k in kinds])
        self.combo_gauge = self.combo(_t("軌間（レールの内側の幅）:", "Gauge (between the rails):"), [f"{g:,} mm" for g in Track.GAUGES])
        self.combo_rail = self.combo(_t("レール:", "Rail:"), [_t(*r[:2]) for r in Track.RAILS.values()])
        self.combo_sleeper = self.combo(_t("枕木:", "Sleepers:"), [_t(*s[:2]) for s in Track.SLEEPERS.values()])
        self.spin_count = self.whole(_t("枕木の数（25 m あたり）:", "Sleepers per 25 m:"), 39, 20, 60)
        self.chk_clips = self.check(_t("レールを留める締結装置も作る", "Add the rail fasteners"), True)
        self.combo_lines = self.combo(_t("線路の数:", "Number of tracks:"), [_t("単線", "Single track"), _t("複線（選んだ線が2つのまん中）", "Double track (the line is midway)")])
        self.spin_apart = self.spin(_t("線路の間隔（中心から中心）:", "Track spacing (center to center):"), 3800, 2000, 10000, 100, decimals=0)
        self.page(_t("道床と路盤", "Ballast and bed"))
        self.spin_deep = self.spin(_t("枕木の下の厚さ:", "Thickness under the sleepers:"), 250, 50, 1000, 50, decimals=0)
        self.spin_shoulder = self.spin(_t("枕木の端から道床の肩まで:", "Sleeper end to ballast shoulder:"), 400, 0, 1500, 50, decimals=0)
        self.spin_fill = self.spin(_t("道床ののり面 1:n:", "Ballast slope 1:n:"), 1.5, 0.5, 3, 0.1, "", 1)
        self.spin_base = self.spin(_t("路盤コンクリートの厚さ（スラブ軌道）:", "Concrete base thickness (slab track):"), 300, 100, 1000, 50, decimals=0)
        self.chk_pave = self.check(_t("舗装とまわりのコンクリートも作る（道路の中の軌道）", "Add the pavement and concrete (track in the road)"), True)
        self.spin_soil = self.spin(_t("路盤の土の厚さ（0でなし）:", "Roadbed soil thickness (0 = none):"), 0, 0, 3000, 100, decimals=0)
        self.page(_t("カーブと高さ", "Curves and level"))
        self.spin_length = self.spin(_t("長さ（線を選ばないとき）:", "Length (without a line):"), 20, 2, 2000, 5, " m")
        self.spin_radius = self.spin(_t("折れた所に入れる曲線の半径:", "Curve radius at corners:"), 400, 10, 20000, 50, " m")
        self.chk_ease = self.check(_t("折れた所の曲線に、緩和曲線も入れる", "Add transition curves at those corners"), True)
        self.combo_cant = self.combo(_t("カント（曲線の外側のレールを上げる）:", "Cant (raise the outer rail in curves):"), [_t("付けない", "None"), _t("速さと半径から決める", "From the speed and radius"), _t("高さを自分で決める", "Set the height")], 1)
        self.spin_speed = self.spin(_t("走る速さ（平均）:", "Running speed (average):"), 90, 10, 350, 5, " km/h")
        self.spin_most = self.spin(_t("カントの上限:", "Cant limit:"), 105, 0, 200, 5, decimals=0)
        self.spin_cant = self.spin(_t("カントの高さ:", "Cant height:"), 50, 0, 200, 5, decimals=0)
        self.combo_level = self.combo(_t("線の高さは:", "The line is at:"), [_t("路盤の上の面（地面）", "Top of the roadbed (ground)"), _t("レールの上の面", "Top of the rails")])
        self.combo_height = self.combo(_t("線路の上り下り:", "Grade:"), [_t("線の高さのまま", "Height of the line"), _t("始まりから一定の勾配", "Constant grade from the start")] + [_t(f"縦断計画: {n}", f"Profile: {n}") for n, _p in self.profiles])
        self.spin_grade = self.spin(_t("勾配（上りが＋。千分率）:", "Grade (uphill +, per mille):"), 0, -100, 100, 1, " ‰")
        self.chk_reverse = self.check(_t("線の向きを逆にする", "Reverse the line"))
        self.combo_scale = self.combo(_t("図面の単位:", "Drawing unit:"), [_t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"), _t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        self.button(_t("数量をエクセルに保存...", "Save quantities to Excel..."), self.export)
        self.lbl_rules = RuleTable.page(self)
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.pick_kind()
        self.start()

    def pick_kind(self, *_args):
        """種類を選んだときに、ふつうの値を入れる"""
        _ja, _en, kind, gauge, rail, tie, count, deep, radius, speed, most, apart = Track.KINDS[self.family][self.combo_kind.currentIndex()]
        was, self._ready = self._ready, False
        self.combo_gauge.setCurrentIndex(Track.GAUGES.index(gauge))
        self.combo_rail.setCurrentIndex(list(Track.RAILS).index(rail))
        self.combo_sleeper.setCurrentIndex(list(Track.SLEEPERS).index(tie))
        self.combo_level.setCurrentIndex(1 if kind == Track.PAVED else 0)
        for box, value in ((self.spin_count, count), (self.spin_deep, deep), (self.spin_radius, radius), (self.spin_speed, speed), (self.spin_most, most), (self.spin_apart, apart), (self.spin_shoulder, 500 if self.family == Track.BULLET else 300 if gauge == 762 else 400),
                           (self.spin_fill, 1.8 if self.family == Track.BULLET else 1.5)):
            box.setValue(value)
        self._ready = was
        self.refresh()

    def values(self):
        at = self.combo_height.currentIndex()
        return {"kind": Track.KINDS[self.family][self.combo_kind.currentIndex()][2], "gauge": Track.GAUGES[self.combo_gauge.currentIndex()], "rail": list(Track.RAILS)[self.combo_rail.currentIndex()], "sleeper": list(Track.SLEEPERS)[self.combo_sleeper.currentIndex()],
                "count": self.spin_count.value(), "clips": self.chk_clips.isChecked(), "lines": self.combo_lines.currentIndex() + 1, "apart": self.spin_apart.value(), "deep": self.spin_deep.value(), "shoulder": self.spin_shoulder.value(), "fill": self.spin_fill.value(),
                "base": self.spin_base.value(), "pave": self.chk_pave.isChecked(), "soil": self.spin_soil.value(), "length": self.spin_length.value() * 1000, "radius": self.spin_radius.value() * 1000, "ease": self.chk_ease.isChecked(), "cant_way": self.combo_cant.currentIndex(),
                "speed": self.spin_speed.value(), "most": self.spin_most.value(), "cant": self.spin_cant.value(), "run": 450 if self.family == Track.BULLET else 400, "level": self.combo_level.currentIndex(), "height": at, "plan": self.profiles[at - 2][1] if at >= 2 else None,
                "grade": self.spin_grade.value(), "reverse": self.chk_reverse.isChecked(), "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0}

    def status(self):
        v = self.values()
        kind, line = v["kind"], bool(self.edges)
        for on, boxes in ((kind != Track.SLAB, (self.combo_sleeper, self.spin_count, self.spin_deep)), (kind == Track.BALLAST, (self.spin_shoulder, self.spin_fill)), (kind == Track.SLAB, (self.spin_base,)), (kind == Track.PAVED, (self.chk_pave,)),
                          (v["lines"] == 2, (self.spin_apart,)), (not line, (self.spin_length,)), (line, (self.spin_radius, self.chk_ease, self.chk_reverse, self.combo_scale)), (kind != Track.PAVED, (self.combo_cant,)),
                          (kind != Track.PAVED and v["cant_way"] == 1, (self.spin_speed, self.spin_most)), (kind != Track.PAVED and v["cant_way"] == 2, (self.spin_cant,)), (v["height"] == 1, (self.spin_grade,))):
            for box in boxes:
                box.setEnabled(on)
        self.state = None
        self.lbl_rules.setText("")
        try:
            shape = Track.Shape(v)
            if v["lines"] == 2 and v["apart"] < 2 * (Track.BASE_WIDE / 2 if kind == Track.SLAB else shape.centers / 2 + 100 if kind == Track.PAVED else shape.long / 2 + 50):
                raise Track.TrackError("close")
            paths, curves = paths_of(self.edges, v, shape)
        except Track.TrackError as e:
            return [], ["<b>" + why(e) + "</b>"], False
        q = Track.quantities(paths)
        rules = standards(paths, self.family)
        self.state = paths, q
        self.lbl_rules.setText(RuleTable.html(rules, SOURCES))
        out = ["<b>" + _t(f"軌道の長さ {q['track']:,.1f} m", f"Track length {q['track']:,.1f} m") + "</b>", _t(f"レール {q['rail']:,.1f} m（{q['steel']:,.2f} t）", f"Rails {q['rail']:,.1f} m ({q['steel']:,.2f} t)")]
        out.append(_t(f"軌道スラブ {q['slabs']:,} 枚", f"{q['slabs']:,} track slabs") if kind == Track.SLAB else _t(f"枕木 {q['sleepers']:,} 本", f"{q['sleepers']:,} sleepers"))
        if "ballast" in q:
            out.append(_t(f"道床の砂利 {q['ballast']:,.1f} m³", f"Ballast {q['ballast']:,.1f} m³"))
        tight, cant = min(p.tightest for p in paths), max(p.cant for p in paths)
        if not math.isinf(tight):
            out.append(_t(f"いちばんきつい曲線 半径 {tight:,.0f} m・カント {cant:,.0f} mm", f"Tightest curve: radius {tight:,.0f} m, cant {cant:,.0f} mm"))
        out.append(_t(f"路盤からレールの上まで {shape.depth:,.0f} mm", f"Roadbed to rail top {shape.depth:,.0f} mm"))
        notes = []
        if not line:
            notes.append(_t("線を選んでから押すと、直線やカーブに沿って作ります。今は、まっすぐな見本です。", "Select a line first to follow straights and curves. This is a straight sample."))
        if any(c["limited"] for c in curves):
            notes.append(_t("折れた所の前後の線が短いので、曲線の半径を小さくしました。", "The lines beside a corner are short, so a smaller curve radius was used."))
        wrong = [r[0] for r in rules if r[4] is False]
        if wrong:
            notes.append(_t(f"基準と違う所: {'、'.join(wrong)}。「使った基準」のページを見てください。", f"Differs from the standard: {', '.join(wrong)}. See the Standards page."))
        else:
            notes.append(_t("数字の出どころは「使った基準」のページで見られます。", "See the Standards page for the source of each value."))
        if v["clips"] and q["fasteners"] > 2 * HEAVY:
            notes.append(_t("数が多いので、作るのに時間がかかります。締結装置を外すと軽くなります。", "This is a large model and takes time. Turning off the fasteners makes it lighter."))
        elif v["clips"] and q["fasteners"] > PLAIN:
            notes.append(_t("軌道が長いので、締結装置は軽い形で作ります。", "This is a long track, so the fasteners are made in a lighter form."))
        notes.append(notes_of(v, self.family)[0])
        return out, notes, True

    def export(self):
        if not self.state:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("数量をエクセルに保存", "Save quantities to Excel"), _t("軌道の数量.xlsx", "track_quantities.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        path += "" if path.lower().endswith(".xlsx") else ".xlsx"
        try:
            save_excel(path, *self.state, self.family, str(self.combo_kind.currentText()))
        except OSError as e:
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(f"保存できませんでした。エクセルで開いているときは、閉じてからもう一度押してください。\n{e}", f"Could not save. If the file is open in Excel, close it and try again.\n{e}"))

    def paint(self, painter, width, height):
        """断面の図。カントがあるときは、いちばん傾いた所"""
        if not self.state:
            return
        shape = self.state[0][0].shape
        v = shape.v
        cant = max((p[3] for path in self.state[0] for p in path.places), key=abs)
        cuts = shape.parts(cant)
        ties = []
        for side in shape.sides:
            if shape.kind == Track.SLAB:
                w, h = Track.SLAB_SIZE[1] / 2, Track.SLAB_SIZE[2]
            else:
                w, h = shape.long / 2, shape.tall
            ties.append([shape.turn(side, cant, a, q) for a, q in ((-w, shape.seat - h), (w, shape.seat - h), (w, shape.seat), (-w, shape.seat))])
        every = [p for loops in cuts.values() for loop in loops for p in loop]
        place, k = Kit.fit([(-u, z) for u, z in every] + [(0.0, shape.rail_high + 350)], width, height, 24)       # 進む向きに見た図

        def _draw(loops, key):
            for loop in loops:
                Kit.polygon(painter, place, [(-u, z) for u, z in loop], tuple(int(255 * c) for c in LOOKS[key][2]))
        for key in ("soil", "base", "mortar", "ballast", "bed", "pave"):
            if key in cuts and (key not in ("pave", "bed") or v["pave"]):
                _draw(cuts[key], key)
        _draw(ties, "slab" if shape.kind == Track.SLAB else "sleeper" if Track.SLEEPERS[v["sleeper"]][6] else "wood")
        _draw(cuts["rail"], "rail")
        side = shape.sides[0]
        a, b = (shape.turn(side, cant, s * v["gauge"] / 2, 60.0) for s in (-1, 1))
        Kit.polyline(painter, place, [(-a[0], a[1]), (-b[0], b[1])], (30, 110, 200), 2)
        Kit.words(painter, place, k, -(a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + shape.centers * 0.11, shape.centers, shape.centers * 0.13, f"{v['gauge']:,} mm", (30, 110, 200))


def run(family):
    """ボタンを押したとき: 選んだ線に沿って軌道を作る"""
    edges = selected_edges() if FreeCAD.ActiveDocument else []
    dlg = TrackDialog(family, edges, FreeCADGui.getMainWindow())
    if not dlg.run() or not dlg.state:
        return
    paths, q = dlg.state
    made = Kit.create(_t(*TITLES[family]), "Track", lambda step: build(paths, step), True)
    if not made:
        return
    lines = [f"{a}: " + (f"{b:,}" if isinstance(b, int) else f"{b:,.1f}") + f" {c}" for a, b, c in amounts(q, paths[0].shape.v)]
    QtWidgets.QMessageBox.information(None, _t("軌道ができました", "Track created"), "\n".join(lines))

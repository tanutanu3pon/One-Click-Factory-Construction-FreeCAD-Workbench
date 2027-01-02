# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeTunnel.py
"""線に沿ってトンネルを作り、掘る土の量と材料の数量を出す"""
import datetime
import math

import FreeCAD
import FreeCADGui
import numpy as np
import Part

import Core.MakeKit as Kit
import Core.OpenCut as OpenCut
import Core.RoadGeometry as RoadGeometry
import Core.RuleTable as RuleTable
import Core.SheetFile as SheetFile
import Core.Tunnel as Tunnel
from Core.Language import tr as _t
from Core.QtCompat import QtWidgets
from Tool.Construction.CalcBatterBoard import terrains, triangles_of
from Tool.Construction.MakePathRoad import edge_points, make_solid, saved_profiles, selected_edges

TITLE = ("トンネル作成", "Tunnel")
SAG = 10.0                                      # 曲線を短い直線で表すときのずれ（mm）
MOST = 1500                                     # 断面の数の上限
DEEP = 200.0                                    # 開削で掘れる深さの上限（m）。単位の間違いを見つける
SHOW = 10000.0                                  # ロックボルトを描く長さ（mm）
# 通す物: (日本語, 英語, 幅, 高さ, 左の通路, 右の通路, 舗装, 路盤)
USES = (("道路 2車線", "Road, 2 lanes", 7000, 4500, 750, 750, 250, 150), ("道路 2車線と歩道", "Road, 2 lanes and a sidewalk", 7000, 4500, 2500, 750, 250, 150),
        ("道路 1車線", "Road, 1 lane", 4000, 4500, 0, 0, 200, 150), ("歩行者・自転車", "Pedestrians and bicycles", 3000, 2500, 0, 0, 100, 150), ("自分で決める", "Custom", 0, 0, 0, 0, 0, 0))
LOOKS = {"lining": ("覆工コンクリート", "Lining concrete", (0.78, 0.78, 0.76)), "spray": ("吹付けコンクリート", "Shotcrete", (0.58, 0.59, 0.58)), "under": ("インバート", "Invert", (0.70, 0.70, 0.68)),
         "fill": ("路盤の下のうめもどし", "Fill under the road base", (0.60, 0.54, 0.44)), "segment": ("セグメント", "Segments", (0.72, 0.74, 0.77)), "grout": ("裏込め注入", "Grout", (0.50, 0.48, 0.45)),
         "slab": ("下の板", "Bottom slab", (0.72, 0.72, 0.70)), "lean": ("均しコンクリート", "Lean concrete", (0.56, 0.57, 0.56)), "pave": ("舗装", "Pavement", (0.24, 0.24, 0.26)),
         "base": ("路盤", "Road base", (0.48, 0.42, 0.34)), "path": ("両わきの通路", "Side walkways", (0.66, 0.67, 0.66)), "portal": ("坑門", "Portal", (0.82, 0.81, 0.77))}


def look(key, kind):
    if key == "lining" and kind == Tunnel.ROUND:
        return _t("二次覆工", "Secondary lining"), LOOKS[key][2]
    if key == "lining" and kind == Tunnel.BOX:
        return _t("上の板と壁", "Top slab and walls"), LOOKS[key][2]
    return _t(*LOOKS[key][:2]), LOOKS[key][2]


def why(e):
    return {"small": _t("通す物が、この大きさの中に入りません。幅か高さを大きくしてください。", "The clearance does not fit inside. Increase the width or height."),
            "floor": _t("円の下に、舗装と路盤が入りません。幅を大きくするか、高さを小さくしてください。", "The pavement does not fit above the bottom of the circle. Increase the width or lower the height."),
            "bend": _t("カーブがきつすぎて、トンネルの内側がつぶれます。曲線の半径を大きくしてください。", "A curve is too tight for this tunnel. Use a larger curve radius."),
            "line": _t("使える線がありません。", "No usable line was found."),
            "many": _t("線が細かすぎるか、長すぎます。線を分けてください。", "The line is too long or too detailed. Split it.")}.get(e.reason, str(e))


# ---------------------------------------------------------------- 線
def routes(edges, v, plan):
    """線ごとの断面の並び: [nodes, ...]（mm）。線がないときは、原点から X の向きにまっすぐ"""
    k = v["scale"]
    if edges:
        lines = [[tuple(c / k for c in p) for p in edge_points(e, SAG * k)] for e in edges]
        chains = RoadGeometry.join_edges(lines, 10.0)
    else:
        chains = [([(0.0, 0.0, 0.0), (v["length"], 0.0, 0.0)], [(1.0, 0.0), (1.0, 0.0)], False)]
    wide = max(abs(u) for u, _z in Tunnel.flat(plan.dig))
    out = []
    for points, marks, closed in chains:
        if closed:                                  # 輪の線は、始まりの点で切る
            points, marks = points + points[:1], marks + marks[:1]
        if v["reverse"]:
            points, marks = RoadGeometry.reverse_path(points, marks)
        points, marks, _curves = RoadGeometry.round_corners(points, marks, False, v["radius"], SAG)
        grade = None if v["height"] == 0 else v["grade"] / 100
        cuts = []
        if v["height"] >= 2:
            road = v["plan"]
            grade = lambda s, road=road: road.height(s / 1000 + road.s[0]) * 1000
            cuts = [(s - road.s[0]) * 1000 for s in road.cuts(5.0)]
        route = RoadGeometry.Route(points, marks, False, RoadGeometry.Section(-wide, wide), grade, None, cuts)
        if route.tight() or any(m is None for m in marks[1:-1]):
            raise Tunnel.TunnelError("bend")
        if len(route.nodes) > MOST:
            raise Tunnel.TunnelError("many")
        out.append(route.nodes)
    if not out:
        raise Tunnel.TunnelError("line")
    return out


# ---------------------------------------------------------------- 立体
def wire(path, node, k):
    """断面の輪郭を、線の上のその場所に立てる"""
    (x, y, z), n = node[0], node[1]

    def _at(p):
        return FreeCAD.Vector((x + n[0] * p[0]) * k, (y + n[1] * p[0]) * k, (z + p[1]) * k)
    edges, now = [], path[0][-1]
    for p in path[1:] + [("line", path[0][-1])]:
        if math.dist(now, p[-1]) < 1e-6:
            continue
        edges.append(Part.Arc(_at(now), _at(p[1]), _at(p[-1])).toShape() if p[0] == "arc" else Part.makeLine(_at(now), _at(p[-1])))
        now = p[-1]
    return Part.Wire(edges)


def sweep(path, nodes, k, label):
    solid = Part.makeLoft([wire(path, n, k) for n in nodes], True, True)
    if solid.Volume < 0:
        solid.reverse()
    return Kit.check_shape(solid, label)


def gate(plan, node, ahead, k):
    """坑門の壁。トンネルの端の外側に付ける。ahead は、始まりが -1、終わりが 1"""
    right, low, left, top = plan.front()
    n = node[1]
    push = FreeCAD.Vector(n[1], -n[0], 0) * (ahead * plan.v["thick"] * k)
    face = Part.Face([wire(Tunnel.rect(right, low, left, top), node, k)] + [wire(h, node, k) for h in plan.opening()])
    wall = face.extrude(push)
    if wall.Volume < 0:
        wall.reverse()
    return wall


def bolts(plan, nodes, k):
    """始まりから少しだけ、ロックボルトを描く"""
    (x, y, z), n = nodes[0][0], nodes[0][1]
    (x2, y2, z2), far = nodes[1][0], nodes[1][2] - nodes[0][2]
    step, out, s = plan.pattern[2] * 1000, [], plan.pattern[2] * 500
    while s < min(SHOW, far):
        t = s / far
        at = (x + (x2 - x) * t, y + (y2 - y) * t, z + (z2 - z) * t)
        for a, b in plan.bolts():
            p, q = (FreeCAD.Vector((at[0] + n[0] * u) * k, (at[1] + n[1] * u) * k, (at[2] + h) * k) for u, h in (a, b))
            out.append(Part.makeCylinder(25.0 * k, (q - p).Length, p, q - p))
        s += step
    return Part.makeCompound(out) if out else None


def build(plan, lines, step=None):
    v, k, out = plan.v, plan.v["scale"], []
    keys = list(dict.fromkeys(key for key, _p in plan.pieces))
    done, total = 0, len(lines) * (len(plan.pieces) + 1)
    for i, nodes in enumerate(lines):
        tail = f" {i + 1}" if len(lines) > 1 else ""
        for key in keys:
            label, color = look(key, v["kind"])
            made = []
            for other, path in plan.pieces:
                if other == key and Tunnel.measure(path)[0] > 1.0:
                    made.append(sweep(path, nodes, k, label))
                    done += 1
                    if step:
                        step(5 + 85 * done / total)
            if made:
                out.append(("Tunnel_" + key.capitalize(), label + tail, made[0] if len(made) == 1 else Part.makeCompound(made), color))
        walls = [gate(plan, nodes[j], a, k) for j, a in v["portal"]]
        if walls:
            label, color = look("portal", v["kind"])
            out.append(("Tunnel_Portal", label + tail, walls[0] if len(walls) == 1 else Part.makeCompound(walls), color))
        if v["bolts"] and plan.pattern:
            pins = bolts(plan, nodes, k)
            if pins is not None:
                out.append(("Tunnel_Bolts", _t("ロックボルト（始まりの所だけ）", "Rock bolts (at the start only)") + tail, pins, (0.75, 0.35, 0.20)))
        if v["body"] and not (plan.cuts and plan.cuts[i].dig <= 0):
            label = _t("掘る範囲", "Excavated body")
            if plan.cuts:
                verts, faces = plan.cuts[i].body()
                body = Kit.check_shape(make_solid([tuple(c * 1000 * k for c in p) for p in verts], faces), label)
            else:
                body = sweep(plan.dig, nodes, k, label)
            out.append(("Tunnel_Excavation", label + tail, body, (0.85, 0.60, 0.35), 75))
    return out


# ---------------------------------------------------------------- 数量
def total(plan, lines):
    every = [Tunnel.quantities(plan, n, plan.cuts[i] if plan.cuts else None) for i, n in enumerate(lines)]
    out = {key: q0 if key in ("dig_area", "inner_area", "thick") else sum(q[key] for q in every) for key, q0 in every[0].items()}
    if plan.cuts:
        out["dig_area"], out["dig_most"] = out["dig"] / out["length"], max(q["dig_most"] for q in every)
    return out


def soil_rows(q, v):
    """土の量の表: [(項目, 値, 単位, 太字か), ...]"""
    g = Tunnel.GROUNDS[v["ground"]]
    if "dig_most" in q:
        out = [(_t("掘る断面（平均）", "Excavation section (average)"), q["dig_area"], "m²", False), (_t("掘る断面（いちばん大きい所）", "Excavation section (largest)"), q["dig_most"], "m²", False)]
    else:
        out = [(_t("掘る断面（設計）", "Excavation section (design)"), q["dig_area"], "m²", False)]
    out += [(_t("掘る量（設計の断面）", "Excavation (design section)"), q["dig"], "m³", False)]
    if q["over"] > 0:
        out.append((_t("余掘り（設計より余分に掘れる分）", "Overbreak (beyond the design section)"), q["over"], "m³", False))
    out += [(_t("掘る土の量（地山）", "Total excavation (in place)"), q["bank"], "m³", True), (_t(f"運ぶ土の量（ほぐれて {g[2]:.2f} 倍）", f"Soil to haul (loose, x{g[2]:.2f})"), q["loose"], "m³", True),
            (_t(f"盛土に使えば（締め固めて {g[3]:.2f} 倍）", f"If used as fill (compacted, x{g[3]:.2f})"), q["fill_up"], "m³", False), (_t("重さ", "Weight"), q["mass"], "t", False),
            (_t(f"{v['truck']:g} t 積みダンプ", f"{v['truck']:g} t dump trucks"), q["trucks"], _t("台", "loads"), True)]
    if "backfill" in q:
        out.append((_t("うめもどし（締めたあとの体積）", "Backfill (compacted volume)"), q["backfill"], "m³", False))
    return out


def work_rows(q, v):
    """材料の表"""
    out = [(_t("延長（水平）", "Length (horizontal)"), q["length"], "m"), (_t("内空の断面（路盤の下まで）", "Inner section (down to the base)"), q["inner_area"], "m²")]
    for key in ("lining", "segment", "grout", "spray", "under", "slab", "lean", "fill", "path", "portal", "pave", "base"):
        if q.get(key, 0) > 0:
            out.append((look(key, v["kind"])[0], q[key], "m³"))
    if "thick" in q:
        out.append((_t("セグメントの厚さ", "Segment thickness"), int(q["thick"]), "mm"))
    for key, text, unit in (("bolts", _t("ロックボルトの本数", "Rock bolts"), _t("本", "pcs")), ("bolt_length", _t("ロックボルトの長さの合計", "Total bolt length"), "m"), ("ribs", _t("鋼アーチ支保工", "Steel arches"), _t("基", "pcs")),
                            ("rib_mass", _t("鋼アーチ支保工の重さ", "Mass of steel arches"), "t"), ("sheet", _t("防水シート", "Waterproof sheet"), "m²"), ("rings", _t("セグメントのリング", "Segment rings"), _t("リング", "rings"))):
        if key in q:
            out.append((text, q[key], unit))
    return out


def basis(v, cuts=None):
    g = Tunnel.GROUNDS[v["ground"]]
    out = [_t("計画の段階の目安です。支保や厚さは、地質の調査と専門の技術者の設計で決めてください。", "For planning only. Supports and thicknesses must be designed by qualified engineers from ground surveys."),
           _t(f"土の種類「{g[0]}」: ほぐれると {g[2]:.2f} 倍、締め固めると {g[3]:.2f} 倍（林野庁の施工パッケージの土量変化率）", f"Ground \"{g[1]}\": x{g[2]:.2f} loose, x{g[3]:.2f} compacted (Japanese Forestry Agency estimating standard)"),
           _t(f"地山 1 m³ の重さは {v['heavy']:g} t で計算しました。", f"In-place ground is taken as {v['heavy']:g} t per m³."),
           _t("坑門の前の切土、非常駐車帯、水抜きの管、照明などは入っていません。", "Cuts in front of the portals, lay-bys, drains and lighting are not included.")]
    if v["kind"] in (Tunnel.HORSE, Tunnel.GATE):
        out.append(_t("支保パターンは、内空の幅が 8.5～12.5 m の2車線道路のための標準です。ほかの大きさでは参考です。", "The support patterns are a Japanese standard for 2-lane roads with an inner width of 8.5 to 12.5 m. Use them only as a reference for other sizes."))
        out.append(_t("覆工と吹付けの余分（余巻き・余吹き）は入っていません。余掘りの分だけ、コンクリートも多く要ります。", "Extra lining and shotcrete that fill the overbreak are not included."))
    if v["kind"] == Tunnel.BOX:
        if cuts:
            out.append(_t("掘る量は、選んだ地形の面から溝の底まで、線に直角な断面を並べて計算しました。土留めの壁や支えは入っていません。", "Excavation is measured from the selected terrain down to the trench bottom, using sections square to the line. Shoring is not included."))
            out.append(_t("うめもどしは、もとの地面の高さまでです。箱が地面から出る所に、土は盛っていません。", "Backfill goes up to the original ground. No soil is added where the box rises above the ground."))
            out += soil_notes(cuts)
        else:
            out.append(_t("地面は、トンネルの上に同じ厚さの土があるとして計算しました。土留めの壁や支えは入っていません。", "The ground is assumed to have a constant cover above the tunnel. Shoring is not included."))
    return out


def soil_notes(cuts):
    """地形に合わせて掘るときの注意"""
    out = []
    lost, short, bare, endless = (sum(getattr(c, key) for c in cuts) for key in ("lost", "short", "bare", "endless"))
    if lost > 0.5:
        out.append(_t(f"地形のない所が {lost:,.0f} m あります。そこは「箱の上の土の厚さ」で計算しました。", f"There is no terrain along {lost:,.0f} m. The soil thickness above the box was used there."))
    if short > 0.5:
        out.append(_t(f"掘る幅が、地形の外に出る所が {short:,.0f} m あります。地形の端の高さのまま、水平に延ばして計算しました。", f"The cut is wider than the terrain along {short:,.0f} m. The ground was extended level from its edge."))
    if endless > 0.5:
        out.append(_t(f"掘る面が、地面に届かない所が {endless:,.0f} m あります。掘る面の傾きを急にしてください。", f"The cut slope does not reach the ground along {endless:,.0f} m. Use a steeper slope."))
    if bare > 0.5:
        out.append(_t(f"箱が地面から出る所が {bare:,.0f} m あります。", f"The box rises above the ground along {bare:,.0f} m."))
    return out


# 出どころ: (日本語, 英語, アドレス)
SOURCES = {
    "nagano": ("長野県土木事業設計基準 第5編 第3章 表5-3-1・表5-3-10", "Nagano Prefecture public works design standard, Part 5 Ch. 3, Tables 5-3-1 and 5-3-10", "https://www.pref.nagano.lg.jp/gijukan/infra/kensetsu/gijutsu/documents/5-3tonneru.pdf"),
    "forest": ("林野庁 施工パッケージ型積算 土量変化率 表2.1", "Japanese Forestry Agency estimating standard, Table 2.1", "https://www.rinya.maff.go.jp/j/sekou/gijutu/attach/pdf/sekopasankou-2.pdf"),
    "aichi": ("愛知県 道路構造の手引き 第10編 トンネル（令和7年4月）", "Aichi Prefecture road structure guide, Part 10 Tunnels (April 2025)", "https://www.pref.aichi.jp/uploaded/attachment/562148.pdf"),
    "hokkaido": ("北海道開発局 道路設計要領 第4集 トンネル 第2章（令和7年4月）", "Hokkaido Regional Development Bureau road design manual, Vol. 4 Tunnels, Ch. 2 (April 2025)", "https://www.hkd.mlit.go.jp/ky/kn/dou_ken/ud49g700000021j2-att/splaat0000003wse.pdf"),
    "jsce": ("土木学会 トンネル工学委員会 シールド編の質問と回答", "JSCE Tunnel Engineering Committee, Q&A on shield tunnels", "https://committees.jsce.or.jp/tunnel/system/files/upshield3.pdf"),
    "own": ("このツールの目安（基準の資料はありません）", "A typical value set by this tool (no published source)", ""),
}


def standards(plan, lines=()):
    """使った基準の表: [(項目, 今の値, 基準の値, 出どころの鍵, 基準どおりか（比べないものは None）), ...]"""
    v, kind, out = plan.v, plan.v["kind"], []

    def _add(name, now, rule, source, same=None):
        out.append((name, now, rule, source, same))

    def _mm(x):
        return f"{x:,.0f} mm"
    _add(_t("通れる高さ", "Clear height"), _mm(v["high"]), _t("車道 4,500 mm（重要物流道路は 4,800 mm）、歩道 2,500 mm", "Roadway 4,500 mm (4,800 mm on key freight roads), sidewalk 2,500 mm"), "aichi", v["high"] >= (4500 if v["car"] >= 4000 else 2500))
    if max(v["left"], v["right"]) > 0:
        _add(_t("両わきの通路", "Side walkways"), _t(f"左 {v['left']:,.0f}・右 {v['right']:,.0f} mm", f"left {v['left']:,.0f}, right {v['right']:,.0f} mm"), _t("監査歩廊は幅 750 mm、高さ 2,000 mm", "Maintenance walkway: 750 mm wide, 2,000 mm high"), "aichi", all(x == 0 or x >= 750 for x in (v["left"], v["right"])))
    _add(_t("高さの余裕（舗装の重ね用）", "Extra height for overlays"), _mm(Tunnel.OVERLAY), _t("200 mm 以上が望ましい", "200 mm or more preferred"), "hokkaido", True)
    _add(_t("横の余裕", "Side margin"), _mm(Tunnel.ROOM), _t("路肩の所で 50 mm がふつう", "50 mm at the shoulder is usual"), "hokkaido", True)
    slopes = [abs(b[0][2] - a[0][2]) / max(b[2] - a[2], 1e-9) * 100 for n in lines for a, b in zip(n, n[1:])]
    if slopes:
        low, high = min(slopes), max(slopes)
        _add(_t("縦断勾配", "Grade"), f"{low:.2f} %" if high - low < 0.005 else f"{low:.2f} ～ {high:.2f} %", _t("最小 0.3％。換気が要るときは 3％ 以下をめやす", "Minimum 0.3%; about 3% or less when ventilation is needed"), "hokkaido", low >= 0.295 and high <= 3.05)
    if plan.pattern:
        p = plan.pattern
        where = {Tunnel.TOP: _t("上の120度", "upper 120 degrees"), Tunnel.UPPER: _t("上半分", "upper half"), Tunnel.ALL: _t("全体", "all around")}[p[3]]
        fits = 8500 <= plan.shape.wide <= 12500
        _add(_t("支保パターンが使える大きさ", "Size covered by the patterns"), _t(f"内空の幅 {plan.shape.wide / 1000:.2f} m", f"Inner width {plan.shape.wide / 1000:.2f} m"), _t("内空の幅 8.5～12.5 m 程度", "Inner width of about 8.5 to 12.5 m"), "nagano", fits)
        bolt = _t(f"長さ {p[0]:g} m、周方向 {p[1]:g} m・延長方向 {p[2]:g} m おき、{where}", f"{p[0]:g} m long, every {p[1]:g} m around and {p[2]:g} m along, {where}")
        _add(_t("ロックボルト", "Rock bolts"), bolt, bolt, "nagano", True)
        half = v["pattern"] in Tunnel.HALF
        rib = _t(f"{p[4]} を {p[5]:g} m おき", f"{p[4]} every {p[5]:g} m") + (_t("（上半分だけ）", " (upper half only)") if half else "") if p[4] else _t("なし", "None")
        _add(_t("鋼アーチ支保工", "Steel arches"), rib, rib, "nagano", True)
        _add(_t("吹付けコンクリート", "Shotcrete"), _mm(p[6]), _mm(p[6]), "nagano", True)
        _add(_t("覆工コンクリート", "Lining concrete"), _mm(v["lining"]), _mm(p[7]), "nagano", v["lining"] == p[7])
        _add(_t("インバート", "Invert"), _mm(v["under"]), _mm(p[8]) if p[8] else _t("なし（CⅠ・CⅡ は 400 mm を付けることもある）", "None (400 mm optional for CI and CII)"), "nagano", v["under"] == p[8] or (v["pattern"] in ("CI", "CII") and v["under"] == 400))
        rule = p[10] if v["machine"] else p[9]
        if v["machine"] and v["pattern"] == "B":
            _add(_t("余掘り（機械）", "Overbreak (machine)"), _mm(v["over"]), _t(f"表に B の値がないので、C と同じ {rule} mm を仮に使用", f"No value for class B in the table; {rule} mm of class C is used"), "own", v["over"] == rule)
        else:
            _add(_t("余掘り（機械）", "Overbreak (machine)") if v["machine"] else _t("余掘り（発破）", "Overbreak (blasting)"), _mm(v["over"]), _mm(rule), "nagano", v["over"] == rule)
        if p[4]:
            _add(_t("鋼アーチの重さ", "Steel arch weight"), f"{Tunnel.STEEL[p[4]]:g} kg/m", _t("H形鋼の一般的な重さ", "Common weight of the H section"), "own")
    if kind == Tunnel.ROUND:
        rule = math.ceil(0.04 * (2 * plan.shape.r + 2 * v["second"]) / 0.92)
        _add(_t("セグメントの厚さ", "Segment thickness"), _mm(plan.ring), _t(f"コンクリート製は外径の 4％ がめやす（ここでは約 {rule:,} mm）", f"About 4% of the outer diameter for concrete segments (about {rule:,} mm here)"), "jsce", plan.ring >= rule - 1)
        _add(_t("セグメントの外のすき間", "Gap outside the segments"), _mm(v["void"]), _mm(100), "own", v["void"] == 100)
    if kind == Tunnel.BOX:
        _add(_t("箱の板と壁の厚さ", "Box slab and wall thickness"), _mm(v["lining"]), _mm(600), "own", v["lining"] == 600)
        _add(_t("掘る面の傾き", "Cut slope"), f"1:{v['slope']:g}", "1:0.5", "own", v["slope"] == 0.5)
    g = Tunnel.GROUNDS[v["ground"]]
    _add(_t(f"土のふくらみ方（{g[0]}）", f"Volume change ({g[1]})"), f"L = {g[2]:.2f}, C = {g[3]:.2f}", f"L = {g[2]:.2f}, C = {g[3]:.2f}", "forest", True)
    _add(_t("地山 1 m³ の重さ", "In-place weight per m³"), f"{v['heavy']:g} t", f"{g[4]:g} t", "own", abs(v["heavy"] - g[4]) < 1e-6)
    _add(_t("舗装と路盤の厚さ", "Pavement and base thickness"), f"{v['pave']:,.0f} + {v['base']:,.0f} mm", _t("道路に合わせて決めてください", "Set to suit the road"), "own")
    _add(_t("坑門の大きさ", "Portal size"), _t("「線と坑門」のページの値", "Values on the Line and portals page"), _t("形を見せるための大きさ", "For appearance only"), "own")
    return out


def save_excel(path, plan, q, lines, label):
    v = plan.v
    head = [(h, "head") for h in (_t("項目", "Item"), _t("値", "Value"), _t("単位", "Unit"))]

    def _line(a, b, c, strong=False):
        return [(a, "label"), (b if isinstance(b, int) else round(float(b), 2), "strong" if strong else "center" if isinstance(b, int) else "metre"), (c, "center")]
    today = _t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}")
    s = plan.shape
    rows = [[(_t("トンネルの土量と数量", "Tunnel Earthwork and Quantities"), "title")], [(f"{label}　{today}", "note")], [], [(_t("掘る土の量", "Excavation"), "bold")], head]
    rows += [_line(*r) for r in soil_rows(q, v)]
    rows += [[], [(_t("材料の数量", "Materials"), "bold")], head] + [_line(*r) for r in work_rows(q, v)]
    rows += [[], [(_t("断面の寸法", "Section sizes"), "bold")], head, _line(_t("内空の幅", "Inner width"), int(round(s.wide)), "mm"), _line(_t("路面から頂上まで", "Road surface to crown"), int(round(s.tall)), "mm")]
    rows += [[]] + [[(f"・{text}", "note")] for text in basis(v, plan.cuts)]
    sheets = [SheetFile.Sheet(_t("土量と数量", "Quantities"), [46, 18, 12], rows, 0, False)]
    rows = [[(_t("測点ごとの掘る土の量", "Excavation by station"), "title")], [(_t("始まりからの累計です。", "Running totals from the start."), "note")], [],
            [(h, "head") for h in (_t("線", "Line"), _t("距離 m", "Distance, m"), _t("路面の高さ m", "Road level, m"), _t("地山 m³", "In place, m³"), _t("運ぶ土 m³", "Loose, m³"), _t("ダンプ 台", "Truck loads"))]]
    if plan.cuts:
        rows[-1] += [(h, "head") for h in (_t("地面の高さ m", "Ground level, m"), _t("掘る深さ m", "Depth, m"), _t("掘る断面 m²", "Section, m²"))]
    for i, nodes in enumerate(lines):
        cut = plan.cuts[i] if plan.cuts else None
        mine = Tunnel.quantities(plan, nodes, cut)
        far, places = nodes[-1][2], [20000.0 * j for j in range(int(nodes[-1][2] / 20000) + 1)]
        if far - places[-1] > 1:
            places.append(far)
        for d in places:
            j = next((n for n in range(1, len(nodes)) if nodes[n][2] >= d - 1e-6), len(nodes) - 1)
            a, b = nodes[j - 1], nodes[j]
            z = a[0][2] + (b[0][2] - a[0][2]) * (d - a[2]) / max(b[2] - a[2], 1e-9)
            u = d / far if cut is None else cut.read(cut.total, d) / max(cut.dig, 1e-9)
            rows.append([(i + 1, "center"), (round(d / 1000, 2), "metre"), (round(z / 1000, 3), "metre"), (round(mine["bank"] * u, 1), "metre"), (round(mine["loose"] * u, 1), "metre"), (int(math.ceil(mine["mass"] * u / v["truck"] - 1e-9)), "center")])
            if cut is not None:
                rows[-1] += [(round(cut.read(x, d), 3), "metre") for x in (cut.center + cut.level, np.maximum(cut.center - cut.floor, 0), cut.area)]
    sheets.append(SheetFile.Sheet(_t("測点ごと", "By station"), [8, 14, 16, 16, 16, 14] + ([16, 14, 14] if plan.cuts else []), rows, 4, False))
    sheets.append(RuleTable.sheet(standards(plan, lines), SOURCES))
    SheetFile.save(path, sheets)


class TunnelDialog(Kit.KitDialog):
    PICTURE = (430, 360)

    def __init__(self, edges=(), parent=None, chosen=()):
        super(TunnelDialog, self).__init__(_t(*TITLE), parent)
        self.terrain_list, self.surface = [o for o in terrains() if not o.Name.startswith("Tunnel")] if edges else [], None
        self.edges, self.profiles, self.state = list(edges or ()), saved_profiles() if edges else [], None
        self.page(_t("形", "Shape"))
        self.combo_kind = self.combo(_t("トンネルの種類:", "Type:"), [_t("山岳トンネル（馬蹄形・NATM）", "Mountain tunnel (horseshoe, NATM)"), _t("壁がまっすぐなアーチ形（小さな道や通路）", "Arch with straight walls (small roads, passages)"),
                                                            _t("シールドトンネル（円形）", "Shield tunnel (circular)"), _t("開削トンネル（箱形・地面から掘る）", "Cut-and-cover (box, dug from the surface)")])
        self.combo_use = self.combo(_t("通す物:", "For:"), [_t(*u[:2]) for u in USES])
        self.spin_car = self.spin(_t("車道の幅（路肩も入れて）:", "Roadway width (with shoulders):"), 7000, 1000, 20000, 100, decimals=0)
        self.spin_high = self.spin(_t("通れる高さ:", "Clear height:"), 4500, 1500, 9000, 100, decimals=0)
        self.spin_left = self.spin(_t("左の通路の幅:", "Left walkway width:"), 750, 0, 6000, 50, decimals=0)
        self.spin_right = self.spin(_t("右の通路の幅:", "Right walkway width:"), 750, 0, 6000, 50, decimals=0)
        self.chk_auto = self.check(_t("大きさを自動で決める", "Size the tunnel automatically"), True)
        self.spin_wide = self.spin(_t("内空の幅:", "Inner width:"), 10000, 1200, 30000, 100, decimals=0)
        self.spin_tall = self.spin(_t("路面から頂上までの高さ:", "Road surface to crown:"), 7000, 1500, 20000, 100, decimals=0)
        self.chk_twin = self.check(_t("2つに分ける（上り・下り。箱形だけ）", "Two cells (one per direction, box only)"))
        self.page(_t("つくり", "Structure"))
        self.combo_pattern = self.combo(_t("地山のよさ（支保パターン）:", "Ground class (support pattern):"), [_t("B（よい岩）", "B (good rock)"), _t("CⅠ", "CI"), _t("CⅡ（ふつう）", "CII (average)"), _t("DⅠ（弱い）", "DI (weak)"), _t("DⅡ（とても弱い）", "DII (very weak)")], 2)
        self.spin_lining = self.spin(_t("コンクリートの厚さ（覆工・板・壁）:", "Concrete thickness (lining, slabs, walls):"), 300, 100, 2000, 50, decimals=0)
        self.spin_under = self.spin(_t("インバート（底のアーチ）の厚さ。0でなし:", "Invert thickness (0 = none):"), 0, 0, 1000, 50, decimals=0)
        self.spin_segment = self.spin(_t("セグメントの厚さ（0で自動。外径の4％）:", "Segment thickness (0 = automatic, 4% of the diameter):"), 0, 0, 1000, 25, decimals=0)
        self.spin_second = self.spin(_t("二次覆工の厚さ（0でなし）:", "Secondary lining (0 = none):"), 0, 0, 600, 50, decimals=0)
        self.spin_void = self.spin(_t("セグメントの外のすき間（裏込め注入）:", "Gap outside the segments (grout):"), 100, 0, 400, 10, decimals=0)
        self.spin_ring = self.spin(_t("セグメント1リングの幅:", "Ring width:"), 1500, 300, 2500, 100, decimals=0)
        self.spin_haunch = self.spin(_t("箱形の角の補強（ハンチ）:", "Box haunch:"), 300, 0, 1000, 50, decimals=0)
        self.spin_middle = self.spin(_t("まん中の壁の厚さ:", "Middle wall thickness:"), 500, 200, 1500, 50, decimals=0)
        self.spin_cover = self.spin(_t("箱の上の土の厚さ:", "Soil above the box:"), 2000, 0, 30000, 500, decimals=0)
        self.combo_soil = self.combo(_t("掘る前の地面（箱形だけ）:", "Ground before digging (box only):"), [_t("箱の上の土を、同じ厚さにする", "Constant soil thickness above the box")]
                                     + [_t(f"地形「{o.Label}」に合わせる", f"Follow terrain \"{o.Label}\"") for o in self.terrain_list], next((i + 1 for i, o in enumerate(self.terrain_list) if o.Name in chosen), 0))
        self.spin_work = self.spin(_t("箱の横の作業の幅（片側）:", "Working space beside the box (each side):"), 1000, 0, 5000, 100, decimals=0)
        self.spin_slope = self.spin(_t("掘る面の傾き 1:n（0で垂直）:", "Cut slope 1:n (0 = vertical):"), 0.5, 0, 3, 0.1, "", 2)
        self.page(_t("線と坑門", "Line and portals"))
        self.spin_length = self.spin(_t("長さ（線を選ばないとき）:", "Length (without a line):"), 100, 5, 10000, 10, " m")
        self.spin_radius = self.spin(_t("折れた所に入れる曲線の半径:", "Curve radius at corners:"), 100, 5, 5000, 10, " m")
        self.chk_reverse = self.check(_t("線の向きを逆にする", "Reverse the line"))
        self.combo_height = self.combo(_t("路面の高さ:", "Road level:"), [_t("線の高さのまま", "Height of the line"), _t("始まりから一定の勾配", "Constant grade from the start")] + [_t(f"縦断計画: {n}", f"Profile: {n}") for n, _p in self.profiles], 0 if self.edges else 1)
        self.spin_grade = self.spin(_t("勾配（上りが＋）:", "Grade (uphill +):"), 0.5, -15, 15, 0.1, " %", 2)
        self.spin_pave = self.spin(_t("舗装の厚さ:", "Pavement thickness:"), 250, 0, 600, 50, decimals=0)
        self.spin_base = self.spin(_t("路盤の厚さ:", "Road base thickness:"), 150, 0, 1000, 50, decimals=0)
        self.combo_portal = self.combo(_t("坑門（入口の壁）:", "Portal walls:"), [_t("両方の端", "Both ends"), _t("始まりだけ", "Start only"), _t("終わりだけ", "End only"), _t("なし", "None")])
        self.spin_wing = self.spin(_t("坑門の、横の出:", "Portal: beyond the sides:"), 2000, 0, 15000, 500, decimals=0)
        self.spin_above = self.spin(_t("坑門の、上の出:", "Portal: above the crown:"), 1500, 0, 8000, 500, decimals=0)
        self.spin_thick = self.spin(_t("坑門の厚さ:", "Portal thickness:"), 800, 200, 3000, 100, decimals=0)
        self.spin_foot = self.spin(_t("坑門の、路盤より下:", "Portal: below the base:"), 1000, 0, 5000, 100, decimals=0)
        self.chk_bolts = self.check(_t("ロックボルトも描く（始まりから10 m）", "Draw rock bolts (first 10 m)"))
        self.chk_body = self.check(_t("掘る範囲も立体にする（地形をくり抜くとき）", "Also make the excavated body (to cut a terrain solid)"))
        self.combo_scale = self.combo(_t("図面の単位:", "Drawing unit:"), [_t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"), _t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        self.page(_t("土の量", "Earthwork"))
        self.combo_ground = self.combo(_t("土の種類:", "Ground:"), [_t(*g[:2]) for g in Tunnel.GROUNDS], 3)
        self.spin_heavy = self.spin(_t("地山 1 m³ の重さ:", "In-place weight per m³:"), Tunnel.GROUNDS[3][4], 1.0, 3.5, 0.1, " t", 2)
        self.combo_way = self.combo(_t("掘り方:", "Excavation by:"), [_t("発破", "Blasting"), _t("機械", "Machine")])
        self.spin_over = self.spin(_t("余掘り（まわりに余分に掘れる厚さ）:", "Overbreak (extra depth around):"), Tunnel.PATTERNS["CII"][9], 0, 600, 10, decimals=0)
        self.spin_truck = self.spin(_t("ダンプ1台に積む重さ:", "Load per truck:"), 10, 1, 60, 1, " t")
        self.button(_t("エクセルに保存...", "Save to Excel..."), self.export)
        self.lbl_rules = RuleTable.page(self)
        self.combo_use.currentIndexChanged.connect(self.pick_use)
        for box in (self.combo_pattern, self.combo_way):
            box.currentIndexChanged.connect(self.pick_pattern)
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.combo_ground.currentIndexChanged.connect(self.pick_ground)
        self.start()

    # -------- 選んだときに、標準の値を入れる
    def _fill(self, pairs):
        self._ready = False
        for box, value in pairs:
            box.setValue(value)
        self._ready = True
        self.refresh()

    def pick_use(self, *_args):
        use = USES[self.combo_use.currentIndex()]
        if use[2]:
            self._fill(zip((self.spin_car, self.spin_high, self.spin_left, self.spin_right, self.spin_pave, self.spin_base), use[2:]))

    def pattern(self):
        return list(Tunnel.PATTERNS)[self.combo_pattern.currentIndex()]

    def pick_pattern(self, *_args):
        p, kind = Tunnel.PATTERNS[self.pattern()], self.combo_kind.currentIndex()
        over = p[9 + self.combo_way.currentIndex()] if kind in (Tunnel.HORSE, Tunnel.GATE) else 0
        self._fill([(self.spin_lining, 600 if kind == Tunnel.BOX else p[7]), (self.spin_under, p[8]), (self.spin_over, over)])

    def pick_kind(self, *_args):
        self.combo_ground.setCurrentIndex(3 if self.combo_kind.currentIndex() in (Tunnel.HORSE, Tunnel.GATE) else 0)
        self.pick_ground()
        self.pick_pattern()

    def pick_ground(self, *_args):
        self._fill([(self.spin_heavy, Tunnel.GROUNDS[self.combo_ground.currentIndex()][4])])

    def values(self):
        at = self.combo_height.currentIndex()
        v = {"kind": self.combo_kind.currentIndex(), "car": self.spin_car.value(), "high": self.spin_high.value(), "left": self.spin_left.value(), "right": self.spin_right.value(), "auto": self.chk_auto.isChecked(), "wide": self.spin_wide.value(),
             "tall": self.spin_tall.value(), "twin": self.chk_twin.isChecked(), "pattern": self.pattern(), "lining": self.spin_lining.value(), "under": self.spin_under.value(), "segment": self.spin_segment.value(), "second": self.spin_second.value(),
             "void": self.spin_void.value(), "ring": self.spin_ring.value(), "haunch": self.spin_haunch.value(), "middle": self.spin_middle.value(), "cover": self.spin_cover.value(), "work": self.spin_work.value(), "slope": self.spin_slope.value(),
             "length": self.spin_length.value() * 1000, "radius": self.spin_radius.value() * 1000, "reverse": self.chk_reverse.isChecked(), "height": at, "plan": self.profiles[at - 2][1] if at >= 2 else None, "grade": self.spin_grade.value(),
             "pave": self.spin_pave.value(), "base": self.spin_base.value(), "wing": self.spin_wing.value(), "above": self.spin_above.value(), "thick": self.spin_thick.value(), "foot": self.spin_foot.value(), "bolts": self.chk_bolts.isChecked(),
             "body": self.chk_body.isChecked(), "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0, "ground": self.combo_ground.currentIndex(), "heavy": self.spin_heavy.value(), "over": self.spin_over.value(), "machine": self.combo_way.currentIndex() == 1, "truck": self.spin_truck.value(),
             "portal": {0: ((0, -1), (-1, 1)), 1: ((0, -1),), 2: ((-1, 1),)}.get(self.combo_portal.currentIndex(), ())}
        return v

    def dig_lines(self, plan, lines, at, v):
        """選んだ地形に合わせて掘る: 線ごとの OpenCut.Cut"""
        key = (at, v["scale"])
        if self.surface is None or self.surface[0] != key:
            self.surface = key, OpenCut.Surface(triangles_of(self.terrain_list[at - 1], 1000.0 * v["scale"]))
        t = v["lining"]
        box = [x / 1000 for x in (*plan.sides, plan.shape.tall + t)]
        return [OpenCut.Cut(nodes, self.surface[1], plan.trench[0] / 1000, plan.trench[1] / 1000, plan.floor_z / 1000, v["slope"], box, v["cover"] / 1000, Tunnel.LEAN / 1000) for nodes in lines]

    def status(self):
        v = self.values()
        kind = v["kind"]
        rock = kind in (Tunnel.HORSE, Tunnel.GATE)
        for on, boxes in ((rock, (self.combo_pattern, self.spin_under, self.combo_way, self.spin_over, self.chk_bolts)), (kind == Tunnel.ROUND, (self.spin_segment, self.spin_second, self.spin_void, self.spin_ring)),
                          (kind == Tunnel.BOX, (self.spin_haunch, self.spin_cover, self.spin_work, self.spin_slope, self.chk_twin)), (kind == Tunnel.BOX and bool(self.terrain_list), (self.combo_soil,)), (kind == Tunnel.BOX and v["twin"], (self.spin_middle,)), (kind != Tunnel.ROUND, (self.spin_lining,)),
                          (not v["auto"], (self.spin_wide, self.spin_tall)), (not self.edges, (self.spin_length,)), (bool(self.edges), (self.combo_scale, self.spin_radius, self.chk_reverse)), (v["height"] == 1, (self.spin_grade,)),
                          (bool(v["portal"]), (self.spin_wing, self.spin_above, self.spin_thick, self.spin_foot))):
            for box in boxes:
                box.setEnabled(on)
        self.state = None
        self.lbl_rules.setText("")
        try:
            plan = Tunnel.Plan(v)
            if v["auto"]:                               # 灰色の欄にも、決めた大きさを出す
                for box, size in ((self.spin_wide, plan.shape.wide), (self.spin_tall, plan.shape.tall)):
                    box.blockSignals(True)
                    box.setValue(size)
                    box.blockSignals(False)
            lines = routes(self.edges, v, plan)
        except Tunnel.TunnelError as e:
            return [], ["<b>" + why(e) + "</b>"], False
        at = self.combo_soil.currentIndex()
        if kind == Tunnel.BOX and at > 0:
            plan.cuts = self.dig_lines(plan, lines, at, v)
            if all(c.none.all() for c in plan.cuts):
                return [], ["<b>" + _t("線の所に、選んだ地形がありません。地形の位置と「図面の単位」を確かめてください。", "The selected terrain is not under the line. Check its position and the drawing unit.") + "</b>"], False
            if sum(c.dig for c in plan.cuts) <= 0:
                return [], ["<b>" + _t("線が地形より高いので、掘る所がありません。線の高さを確かめてください。", "The line is above the terrain, so there is nothing to dig. Check the height of the line.") + "</b>"], False
            deep = max(c.deep.max() for c in plan.cuts)
            if deep > DEEP:
                return [], ["<b>" + _t(f"掘る深さが {deep:,.0f} m になります。線と地形の高さ、「図面の単位」を確かめてください。", f"The cut would be {deep:,.0f} m deep. Check the heights of the line and terrain, and the drawing unit.") + "</b>"], False
        q = total(plan, lines)
        self.state = plan, lines, q
        self.lbl_rules.setText(RuleTable.html(standards(plan, lines), SOURCES))
        s = plan.shape
        out = [_t(f"内空 幅 {s.wide / 1000:.2f} m・高さ {s.tall / 1000:.2f} m（路面から）・長さ {q['length']:,.1f} m", f"Inner width {s.wide / 1000:.2f} m, height {s.tall / 1000:.2f} m above the road, length {q['length']:,.1f} m"),
               "<b>" + _t(f"掘る土の量（地山）: {q['bank']:,.0f} m³", f"Excavation (in place): {q['bank']:,.0f} m³") + "</b>",
               "<b>" + _t(f"運ぶ土の量（ほぐれた土）: {q['loose']:,.0f} m³", f"Soil to haul (loose): {q['loose']:,.0f} m³") + "</b>",
               _t(f"{v['truck']:g} t 積みダンプで 約{q['trucks']:,} 台（{q['mass']:,.0f} t）", f"About {q['trucks']:,} loads of {v['truck']:g} t trucks ({q['mass']:,.0f} t)")]
        notes = []
        if plan.cuts:
            out.insert(1, _t(f"地面から掘る底まで 最大 {max(c.deep.max() for c in plan.cuts):.1f} m・箱の上の土 {min(c.cover.min() for c in plan.cuts):.1f} ～ {max(c.thick.max() for c in plan.cuts):.1f} m",
                             f"Up to {max(c.deep.max() for c in plan.cuts):.1f} m deep, {min(c.cover.min() for c in plan.cuts):.1f} to {max(c.thick.max() for c in plan.cuts):.1f} m of soil above the box"))
            notes += soil_notes(plan.cuts)
        if not self.edges:
            notes.append(_t("線を選んでから押すと、直線やカーブに沿って作ります。今は、まっすぐな見本です。", "Select a line first to follow straights and curves. This is a straight sample."))
        if rock and not 8500 <= s.wide <= 12500:
            notes.append(_t("支保パターンは、内空の幅が 8.5～12.5 m のトンネルの標準です。この大きさでは参考です。", "The support patterns are for inner widths of 8.5 to 12.5 m. Use them only as a reference here."))
        slopes = [abs(b[0][2] - a[0][2]) / max(b[2] - a[2], 1e-9) * 100 for n in lines for a, b in zip(n, n[1:])]
        if slopes and max(slopes) > 3.05 and v["car"] >= 4000:
            notes.append(_t(f"勾配が {max(slopes):.1f}％ あります。換気が要る長いトンネルでは、3％以下がめやすです。", f"The grade reaches {max(slopes):.1f}%. About 3% or less is preferred for long ventilated tunnels."))
        elif slopes and min(slopes) < 0.28:
            notes.append(_t("水を流すため、0.3％以上の勾配を付けるのがふつうです。", "A grade of at least 0.3% is usual for drainage."))
        notes.append(_t("数字の出どころは「使った基準」のページで見られます。", "See the Standards page for the source of each value."))
        notes.append(_t("計画の目安です。工事には、地質の調査と専門の技術者の設計が要ります。", "For planning only. Construction needs ground surveys and a design by qualified engineers."))
        return out, notes, True

    def export(self):
        if not self.state:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("エクセルに保存", "Save to Excel"), _t("トンネルの土量.xlsx", "tunnel_earthwork.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        path += "" if path.lower().endswith(".xlsx") else ".xlsx"
        try:
            save_excel(path, *(self.state[i] for i in (0, 2, 1)), str(self.combo_kind.currentText()))
        except OSError as e:
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(f"保存できませんでした。エクセルで開いているときは、閉じてからもう一度押してください。\n{e}", f"Could not save. If the file is open in Excel, close it and try again.\n{e}"))

    def paint(self, painter, width, height):
        """断面の図"""
        plan = self.state[0] if self.state else None
        if plan is None:
            return
        v, s = plan.v, plan.shape
        dig = Tunnel.flat(plan.dig)
        if plan.cuts:                                   # いちばん深い所の断面
            cut = max(plan.cuts, key=lambda c: c.deep.max())
            up, down = cut.outline(int(cut.deep.argmax()), 30)
            dig = [(u * 1000, z * 1000) for u, z in down + up[::-1]]
        every = dig + [p for _k, path in plan.pieces for p in Tunnel.flat(path)]
        place, k = Kit.fit([(-u, z) for u, z in every], width, height, 26)      # 進む向きに見た図なので、左が左に来る
        soil = [(u, z) for u, z in every]
        a, b = min(u for u, _z in soil) - 2000, max(u for u, _z in soil) + 2000
        top = max(z for _u, z in soil) + (0 if v["kind"] == Tunnel.BOX else 2000)
        land = Tunnel.flat(Tunnel.rect(a, min(z for _u, z in soil) - 2000, b, top))
        if plan.cuts:
            land = land[:2] + [(b, up[-1][1] * 1000)] + [(u * 1000, z * 1000) for u, z in up[::-1]] + [(a, up[0][1] * 1000)]
        Kit.polygon(painter, place, [(-u, z) for u, z in land], (222, 208, 184), None)
        Kit.polygon(painter, place, [(-u, z) for u, z in dig], (244, 236, 220), (200, 90, 30))
        for c in plan.centers():
            inner = Tunnel.rect(c + s.mid - s.wide / 2, s.zb, c + s.mid + s.wide / 2, s.tall) if v["kind"] == Tunnel.BOX else s.arch(0, s.zb)
            Kit.polygon(painter, place, [(-u, z) for u, z in Tunnel.flat(inner)], (255, 255, 255), None)
        for key, path in plan.pieces:
            if Tunnel.measure(path)[0] > 1.0:
                Kit.polygon(painter, place, [(-u, z) for u, z in Tunnel.flat(path)], tuple(int(255 * c) for c in LOOKS[key][2]))
        for p, q in plan.bolts():
            Kit.polyline(painter, place, [(-p[0], p[1]), (-q[0], q[1])], (190, 90, 50))
        for c in plan.centers():                     # 通す物の大きさ
            w = v["car"] / 2
            Kit.polyline(painter, place, [(-c - w, 0), (-c - w, v["high"]), (-c + w, v["high"]), (-c + w, 0)], (30, 110, 200), 2)
            Kit.words(painter, place, k, -c, v["high"] * 0.55, v["car"] * 0.9, v["high"] * 0.14, f"{v['car'] / 1000:g} × {v['high'] / 1000:g} m", (30, 110, 200))


class Tool_MakeTunnel:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "tunnel.png"), "MenuText": "トンネル作成",
                "ToolTip": "選んだ直線やカーブに沿って、山岳・アーチ形・シールド・開削の4種類のトンネルを作ります。掘る土の量、ダンプの台数、材料の数量も出します"}

    def Activated(self):
        edges = selected_edges() if FreeCAD.ActiveDocument else []
        dlg = TunnelDialog(edges, FreeCADGui.getMainWindow(), [s.Object.Name for s in FreeCADGui.Selection.getSelectionEx() if getattr(s.Object, "Mesh", None) is not None] if edges else ())
        if not dlg.run() or not dlg.state:
            return
        plan, lines, q = dlg.state
        made = Kit.create(_t(*TITLE), "Tunnel", lambda step: build(plan, lines, step))
        if not made:
            return

        def _text(a, b, c):
            return f"{a}: " + (f"{b:,}" if isinstance(b, int) else f"{b:,.1f}") + f" {c}"
        QtWidgets.QMessageBox.information(None, _t("トンネルができました", "Tunnel created"), "\n".join(
            [_t("■ 掘る土の量", "Excavation")] + [_text(*r[:3]) for r in soil_rows(q, plan.v)] + ["", _t("■ 材料の数量", "Materials")] + [_text(*r) for r in work_rows(q, plan.v)] + ["", _t("同じ表を残すには、もう一度押して「土の量」のページからエクセルに保存します。", "To keep this table, run the tool again and save it to Excel from the Earthwork page.")]))


FreeCADGui.addCommand("Construction_MakeTunnel", Tool_MakeTunnel())

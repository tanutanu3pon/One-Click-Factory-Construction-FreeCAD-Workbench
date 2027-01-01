# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeSweptPath.py
"""トラック・トレーラー・バス・タクシーなどの軌跡図（車輪と車体の通り道）を描く"""
import datetime
import math
import os

import FreeCAD
import FreeCADGui
import numpy as np
import Part

import Core.MakeKit as Kit
import Core.RoadGeometry as RoadGeometry
import Core.SheetFile as SheetFile
import Core.SweptPath as Swept
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step
from Tool.Construction.MakePathRoad import _global_shape, _lines_of

PICTURE = (560, 470)
ROWS = 8                # ハンドル操作の表の行の数
RED = (0.86, 0.10, 0.12)
COLORS = ((0.10, 0.45, 0.85), (0.95, 0.50, 0.10), (0.15, 0.60, 0.30), (0.60, 0.30, 0.75), (0.10, 0.60, 0.65), (0.80, 0.25, 0.45))
FRONT, REAR = (0.10, 0.40, 0.90), (0.90, 0.35, 0.05)


# ---------------------------------------------------------------- 選んだ線を読む
def _points(edge, scale):
    """線を点の並び（m）にする。直線は両端だけ、曲線は細かく分ける"""
    ends = [v.Point for v in edge.Vertexes]
    if len(ends) == 2 and abs((ends[1] - ends[0]).Length - edge.Length) <= edge.Length * 1e-7:
        pts = ends
    else:
        pts = edge.discretize(Number=max(13, min(3000, int(edge.Length / scale / 0.2) + 2)))
    return [(p.x / scale, p.y / scale, p.z / scale) for p in pts]


def selected_groups():
    """選んだ物ごとの線: [[線, ...], ...]。選んだ順。グループやレイヤーは、中の線をまとめて1つにする"""
    out, seen = [], set()

    def _edges(obj, depth=0):
        if obj is None or obj.Name in seen or depth > 8 or hasattr(obj, "SweptResult"):
            return []
        seen.add(obj.Name)
        children = getattr(obj, "Group", None)
        if children:
            return [e for child in children for e in _edges(child, depth + 1)]
        if getattr(obj, "Shape", None) is None:
            return []
        shape = _global_shape(obj)
        if shape.Solids:                            # 建物などの立体は、一番下の面の輪郭を障害物にする
            low = shape.BoundBox.ZMin
            return [e for e in shape.Edges if all(abs(v.Point.z - low) < 1.0 for v in e.Vertexes)]
        return _lines_of(shape)

    for sel in FreeCADGui.Selection.getSelectionEx():
        obj = sel.Object
        picked = [n for n in (sel.SubElementNames or ()) if n.split(".")[-1].startswith("Edge")]
        if picked and getattr(obj, "Shape", None) is not None and not _global_shape(obj).Solids:
            shape = _global_shape(obj)
            edges = [shape.getElement(n.split(".")[-1]) for n in picked]
        else:
            edges = _edges(obj)
        if edges:
            out.append(edges)
    return out


# ---------------------------------------------------------------- 計算
class Result:
    """1台の軌跡。motion = 動き、polys = 通った範囲、found = 測った値"""


def corner_radius(car, guide):
    """小回りの限界で、線の上を通る点が描く円の半径"""
    reach = {"front": car.arm, "rear": 0.0, "nose": car.units[0]["ahead"]}[guide]
    return math.hypot(car.inner, reach)


def make_path(car, v, edges, longer=1.0):
    """走る線（点の並び m）を作る。戻り値: (点, 折れ点に入れた半径, 緩和曲線の長さ, 注意の一覧)"""
    notes = []
    guide = "rear" if v["back"] else v["guide"]
    radius = corner_radius(car, guide) * 1.05 if v["radius_auto"] else v["radius"]
    if v["spiral_kind"] == "auto":                  # 切り終わるまでに進む長さ
        need = math.asin(min(1.0, car.arm / radius)) if guide != "rear" else math.atan(car.arm / radius)
        spiral = v["speed"] * need / v["rate"] * longer
    else:
        spiral = v["spiral"] if v["spiral_kind"] == "length" else 0.0
    start, heading, mode = v["start"], v["heading"], v["mode"]
    if mode == "line":
        chains = RoadGeometry.join_edges([_points(e, v["scale"]) for e in edges], 0.01)
        if not chains:
            raise Swept.PathError(_t("走る線がありません。", "There is no line to follow."))
        points, marks, closed = max(chains, key=lambda c: RoadGeometry.path_length(c[0], c[2]))
        if len(chains) > 1:
            notes.append(_t(f"線が {len(chains)} 本に分かれています。一番長い線を走ります。", f"The selection has {len(chains)} separate lines. The longest one is used."))
        if closed:
            points, marks = points + points[:1], marks + [None]
        if v["reverse"]:
            points, marks = RoadGeometry.reverse_path(points, marks)
        points, _, curves = RoadGeometry.round_corners([p[:2] + (0.0,) for p in points], marks, False, radius, 0.0002, ("length", spiral))
        if any(c["limited"] for c in curves):
            small = min(c["radius"] for c in curves)
            notes.append(_t(f"線が短いので、折れ点の半径を {small:.1f} m まで小さくした所があります。",
                            f"Some corners use a radius as small as {small:.1f} m because the line is short."))
        path = [p[:2] for p in points]
    elif mode == "turn":
        side = 1.0 if v["side"] == "left" else -1.0
        path = Swept.curvature_line([(v["approach"], 0, 0)] + Swept.turn_pieces(side * v["angle"], radius, spiral) + [(v["leave"], 0, 0)], start, heading)
    elif mode == "lane":
        side = 1.0 if v["side"] == "left" else -1.0
        a, n = v["approach"], v["leave"]
        move = [(x + a, y) for x, y in Swept.lane_change(side * v["shift"], v["shift_length"])]
        path = Swept.place([(0.0, 0.0)] + move + [(a + v["shift_length"] + n, side * v["shift"])], start, heading)
    else:
        path = []
    path = Swept.resample(path) if path else []
    if path and Swept.path_length(path) > Swept.MAX_LENGTH:
        raise Swept.PathError(_t(f"線が長すぎます（{Swept.path_length(path):,.0f} m）。{Swept.MAX_LENGTH:,.0f} m までにするか、「図面の単位」を確かめてください。",
                                 f"The line is too long ({Swept.path_length(path):,.0f} m). The limit is {Swept.MAX_LENGTH:,.0f} m. Check \"Drawing unit\"."))
    if path and Swept.path_length(path) < 1.0:
        raise Swept.PathError(_t("線が 1 m より短くなっています。「図面の単位」を確かめてください。", "The line is shorter than 1 m. Check \"Drawing unit\"."))
    return path, radius, spiral, notes


def compute(v, path_edges, obstacles):
    """設定から軌跡を計算する"""
    r = Result()
    r.v = v
    r.car = car = Swept.Vehicle(v["spec"], v["both"])
    r.path, r.corner, r.spiral, r.notes = make_path(car, v, path_edges)
    r.lines = [_points(e, v["scale"]) for e in obstacles]
    if v["mode"] == "table":
        rows = [row for row in v["rows"] if row[0] > 0 or row[4]]
        if not any(row[0] > 0 for row in rows):
            raise Swept.PathError(_t("ハンドル操作の表に、走る長さを入れてください。", "Enter a distance in the steering table."))
        if sum(row[0] for row in rows) > 500:
            raise Swept.PathError(_t("ハンドル操作の表の長さは、合わせて 500 m までにしてください。", "The steering table can cover up to 500 m in total."))
        r.motion = Swept.operate(car, rows, v["start"], v["heading"], v["rate"], v["angles"])
    elif v["back"]:
        r.motion = Swept.back_up(car, r.path, v["speed"])
    elif v["method"] == "driver":
        r.motion = Swept.drive(car, r.path, v["speed"], v["rate"], v["preview"], v["entry"], v["offset"], v["angles"])
    else:
        r.motion = Swept.follow(car, r.path, v["speed"], v["guide"], v["entry"], v["angles"])
        longer = 1.0
        for _ in range(5):                          # ハンドルを切るのが間に合うまで、緩和曲線を少しずつ長くする
            need = Swept.steering_rate(r.motion) / v["rate"]
            if need <= 1.05 or v["spiral_kind"] != "auto" or v["mode"] == "lane":
                break
            longer *= min(need, 1.6) * 1.05
            path, corner, spiral, notes = make_path(car, v, path_edges, longer)
            if len(notes) > len(r.notes):           # 線が短くて、これ以上は長くできない
                break
            r.path, r.corner, r.spiral, r.notes = path, corner, spiral, notes
            r.motion = Swept.follow(car, r.path, v["speed"], v["guide"], v["entry"], v["angles"])
    r.polys = Swept.sweep(r.motion)
    r.found = Swept.measure(r.motion, r.polys, r.path or [tuple(p) for p in r.motion.spot(0, car.arm, 0.0)[::5]])
    r.wide = Swept.sweep(r.motion, v["margin"]) if v["margin"] > 0 else r.polys
    r.near = Swept.clearance(r.polys, r.lines) if r.lines else None
    r.touch = Swept.clearance(r.wide, r.lines)[3] if r.lines and v["margin"] > 0 else []
    if v["mode"] != "table" and v["method"] == "driver" and not v["back"]:
        r.miss = float(Swept._gap_to_line(r.motion.spot(0, car.arm, 0.0)[::3], np.array(r.path)).max())
    else:
        r.miss = 0.0
    return r


def judge(r):
    """(よくないことの一覧, 知らせることの一覧)"""
    v, f, bad, good = r.v, r.found, [], list(r.notes)
    if f["over"].any():
        bad.append(_t(f"ハンドルが足りない所があります（必要 {math.degrees(f['steer']):.0f}°、限界 {math.degrees(r.car.lock):.0f}°）。曲がる半径を大きくしてください。",
                      f"Not enough steering lock (needs {math.degrees(f['steer']):.0f}°, limit {math.degrees(r.car.lock):.0f}°). Use a larger radius."))
    if r.near and r.near[3]:
        bad.append(_t("車体が障害物に当たります（赤い車体の所）。", "The body hits an obstacle (shown in red)."))
    elif r.touch:
        bad.append(_t(f"障害物までの余裕が足りません（一番近い所で {r.near[0]:.2f} m、必要 {v['margin']:.2f} m）。",
                      f"Not enough clearance to an obstacle ({r.near[0]:.2f} m at the closest point, {v['margin']:.2f} m required)."))
    if f["fold"] > Swept.FOLD:
        bad.append(_t(f"連結部が {math.degrees(f['fold']):.0f}° まで折れます。車体どうしが当たるおそれがあります。",
                      f"The coupling folds to {math.degrees(f['fold']):.0f}°. The bodies may touch each other."))
    if f["side_g"] > v["limit_g"]:
        safe = v["speed"] * math.sqrt(v["limit_g"] / f["side_g"]) * 3.6
        bad.append(_t(f"曲がるには速すぎます（横の力 {f['side_g']:.2f} G）。"
                      + (f"{safe:.0f} km/h 以下にしてください。" if v["mode"] != "table" else "速さを下げてください。"),
                      f"Too fast for the curve ({f['side_g']:.2f} G sideways)."
                      + (f" Slow down to {safe:.0f} km/h or less." if v["mode"] != "table" else " Slow down.")))
    exact = v["mode"] != "table" and (v["method"] == "exact" or v["back"])
    if exact and f["rate"] > v["rate"] * 1.15 and not f["over"].any():
        safe = v["speed"] * v["rate"] / f["rate"] * 3.6
        good.append(_t(f"この速さでは、ハンドルを切るのが間に合わない所があります。目安は {safe:.0f} km/h 以下です（線の曲がり始めが急なため）。",
                       f"The steering cannot keep up at this speed in places. About {safe:.0f} km/h or less is advised."))
    if r.motion.broken:
        bad.append(_t("連結部が折れすぎたので、そこで止めました。", "The coupling folded too far, so the vehicle stopped there."))
    if r.miss > 0.3:
        good.append(_t(f"前輪が、線から最大 {r.miss:.2f} m はなれます。", f"The front axle strays up to {r.miss:.2f} m from the line."))
    if v["both"] and v["spec"]["trail"]:
        good.append(_t("4輪とも切る設定は、引く車の動きです。引かれる車の車輪は切れません。", "All-wheel steering applies to the towing vehicle only."))
    return bad, good


def rows_of(r):
    """結果の一覧: [(項目, 値, 単位), ...]"""
    f, v, car = r.found, r.v, r.car
    out = [
        (_t("車両", "Vehicle"), v["name"], ""),
        (_t("全長 × 幅", "Length × width"), f"{car.length:.2f} × {v['spec']['width']:.2f}", "m"),
        (_t("走った長さ", "Distance driven"), round(f["length"], 2), "m"),
        (_t("かかる時間", "Time"), round(f["time"], 1), _t("秒", "s")),
        (_t("一番広い占有幅", "Largest swept width"), round(f["width"], 2), "m"),
        (_t("内輪差（前輪と一番後ろの車輪のずれ）", "Off-tracking (front to last wheels)"), round(f["offtrack"], 2), "m"),
        (_t("後ろの角の振り出し", "Tail swing"), round(max(f["swing"], 0.0), 2), "m"),
        (_t("前輪の切れ角（最大 / 限界）", "Steering angle (largest / limit)"), f"{math.degrees(f['steer']):.1f} / {math.degrees(car.lock):.1f}", "°"),
        (_t("横の力", "Sideways force"), round(f["side_g"], 2), "G"),
        (_t("通った面積", "Swept area"), None, "m²"),
    ]
    if len(car.units) > 1:
        out.insert(-2, (_t("連結部の折れ角（最大）", "Coupling angle (largest)"), round(math.degrees(f["fold"]), 1), "°"))
    if r.near:
        out.append((_t("障害物まで一番近い所", "Closest obstacle"), 0.0 if r.near[3] else round(r.near[0], 2), "m"))
    return out


def with_area(r, rows):
    """通った面積は外形線を作らないと出ないので、必要なときだけ計算して入れる"""
    if not hasattr(r, "loops"):
        r.loops = Swept.outline([p[0] for p in r.polys])
        r.area = sum(Swept.area_of(loop) for loop in r.loops)
    return [(a, round(r.area, 1) if b is None else b, c) for a, b, c in rows]


def conditions(r):
    """条件の一覧（エクセルと図に残す）"""
    v, s = r.v, r.v["spec"]
    out = [(_t("ホイールベース", "Wheelbase"), s["base"], "m"), (_t("前の張り出し", "Front overhang"), s["front"], "m"),
           (_t("後ろの張り出し", "Rear overhang"), s["rear"], "m"), (_t("最小回転半径", "Minimum turning radius"), s["radius"], "m")]
    for n, (hitch, size, ahead, behind, width) in enumerate(s["trail"], 2):
        out += [(_t(f"{n}両目 連結点の位置", f"Unit {n}: coupling position"), hitch, "m"), (_t(f"{n}両目 連結点から車軸", f"Unit {n}: coupling to axle"), size, "m")]
    if any(s["load"][:2]):
        out.append((_t("積荷の張り出し（前 / 後ろ / 幅）", "Load overhang (front / rear / width)"), " / ".join(f"{x:g}" for x in s["load"]), "m"))
    out.append((_t("走り方", "Driving"), v["mode_name"], ""))
    if v["mode"] != "table":
        out += [(_t("速さ", "Speed"), round(v["speed"] * 3.6, 1), "km/h"), (_t("曲がる半径", "Corner radius"), round(r.corner, 2), "m"),
                (_t("緩和曲線の長さ", "Transition length"), round(r.spiral, 2), "m"),
                (_t("進入角度", "Entry angle"), round(math.degrees(v["entry"]), 1), "°")]
    else:
        for n, (size, share, speed, way, still) in enumerate(v["rows"], 1):
            if size > 0 or still:
                side = _t("左", "left") if share > 0 else _t("右", "right")
                turn = _t("まっすぐ", "straight") if share == 0 else f"{side} {abs(share) * 100:.0f}%"
                go = _t("前進", "forward") if way > 0 else _t("バック", "reverse")
                stop = _t("、止まって切る", ", steer while stopped") if still else ""
                out.append((_t(f"操作 {n}", f"Step {n}"), f"{go} {size:g} m, {turn}, {speed * 3.6:g} km/h{stop}", ""))
    out += [(_t("端から端まで切る時間", "Lock to lock"), round(2 * r.car.lock / v["rate"], 1), _t("秒", "s")), (_t("余裕幅", "Clearance"), v["margin"], "m")]
    return out


def save_excel(path, r):
    head = [(_t("項目", "Item"), "head"), (_t("値", "Value"), "head"), (_t("単位", "Unit"), "head")]
    lines = [[(_t("車両の軌跡図", "Swept path"), "title")],
             [(_t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}"), "note")], [],
             [(_t("結果", "Results"), "bold")], head]

    def _rows(rows):
        return [[(a, "label"), (b, "deg" if isinstance(b, (int, float)) else "cell"), (c, "center")] for a, b, c in rows]

    lines += _rows(with_area(r, rows_of(r)))
    lines += [[], [(_t("条件", "Conditions"), "bold")], head] + _rows(conditions(r))
    bad, good = judge(r)
    if bad or good:
        lines += [[], [(_t("注意", "Notes"), "bold")]] + [[(text, "note")] for text in bad + good]
    lines += [[]] + [[(text, "note")] for text in cautions()]
    sheets = [SheetFile.Sheet(_t("結果と条件", "Results"), [44, 40, 10], lines, landscape=False)]
    m = r.motion
    units = len(r.car.units)
    front = m.spot(0, r.car.arm, 0.0)
    names = [_t("走った長さ m", "Distance m"), _t("時間 秒", "Time s"), _t("前進/バック", "Direction"), _t("切れ角 °（左が＋）", "Steering ° (left +)"),
             _t("前輪の中心 X m", "Front axle X m"), _t("前輪の中心 Y m", "Front axle Y m")]
    names += [_t(f"{n + 1}両目の向き °", f"Unit {n + 1} heading °") for n in range(units)]
    table = [[(_t("走行の記録（1 m ごと）", "Driving record (every 1 m)"), "title")], [], [(n, "head") for n in names]]
    last = -1.0
    for i in range(len(m.x)):
        if m.run[i] - last < 1.0 - 1e-6 and i != len(m.x) - 1:
            continue
        last = m.run[i]
        table.append([(round(float(m.run[i]), 2), "deg"), (round(float(m.time[i]), 1), "deg"),
                      (_t("前進", "forward") if m.way[i] > 0 else _t("バック", "reverse"), "center"), (round(math.degrees(m.steer[i]), 1), "deg"),
                      (round(float(front[i, 0]), 3), "metre"), (round(float(front[i, 1]), 3), "metre")]
                     + [(round(math.degrees(m.heads[i, n]), 1), "deg") for n in range(units)])
    sheets.append(SheetFile.Sheet(_t("走行の記録", "Record"), [14, 10, 12, 18, 16, 16] + [16] * units, table, repeat=3))
    SheetFile.save(path, sheets)


def cautions():
    return [_t("ゆっくり走り、タイヤが横に滑らないものとして計算しています。", "Low-speed model: the tires are assumed not to slip sideways."),
            _t("車両の寸法は代表的な値です。使う車の諸元表で確かめてください。", "Vehicle sizes are typical values. Check them against the actual vehicle."),
            _t("ドアミラーは車体の幅に入っていません。「余裕幅」で見込んでください。", "Door mirrors are not included in the width. Allow for them in the clearance.")]


# ---------------------------------------------------------------- 図の部品
def vehicle_solids(car, spec, motion, i, k):
    """i 番の位置に置く、車の簡単な立体"""
    out = []
    high = spec["height"]
    for n, unit in enumerate(car.units):
        x, y = (float(a[i]) for a in motion.axis(n))
        heading = motion.heads[i, n]
        turn = FreeCAD.Placement(FreeCAD.Vector(x * k, y * k, 0), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), math.degrees(heading)))
        parts = []

        def _box(x0, x1, half, z0, z1):
            if x1 - x0 > 0.02 and z1 - z0 > 0.02:
                parts.append(Part.makeBox((x1 - x0) * k, 2 * half * k, (z1 - z0) * k, FreeCAD.Vector(x0 * k, -half * k, z0 * k)))

        back, ahead, half = -unit["behind"], unit["ahead"], unit["width"] / 2
        wheel = 0.32 if spec["shape"] == "car" else 0.5
        if unit["body"]:
            if n == 0 and spec["shape"] == "car":
                low = 0.2 + (high - 0.2) * 0.5
                _box(back, ahead, half, 0.2, low)
                _box(back + 0.25, ahead - (ahead - back) * 0.27, half * 0.88, low, high)
            elif n == 0 and spec["shape"] == "bus":
                _box(back, ahead, half, 0.35, high)
            elif n == 0:                            # 運転台と荷台
                cab = min(2.2, (ahead - back) * 0.35)
                deck = 1.0 if high > 2.3 else 0.7
                _box(ahead - cab, ahead, half, 0.45, min(high, 3.0))
                _box(back, ahead - cab, half if not spec["trail"] or len(car.units) > 2 else half * 0.4, 0.6, deck)
                if spec["shape"] == "truck" and (not spec["trail"] or len(car.units) > 2):
                    _box(back, ahead - cab - 0.12, half, deck, high)
            else:
                _box(back, ahead, half, 1.1 if spec["shape"] != "bus" else 0.35, high)
        for axle in unit["axles"]:
            for side in (1, -1):
                parts.append(Part.makeCylinder(wheel * k, 0.25 * k, FreeCAD.Vector(axle * k, (side * (half - 0.05) - (0.25 if side > 0 else 0)) * k, wheel * k),
                                               FreeCAD.Vector(0, 1, 0)))
        shape = Part.makeCompound(parts)
        shape.Placement = turn
        out.append(shape)
    front, rear, width = spec["load"]
    if (front or rear) and width:
        n, back, ahead, half = car.boxes()[-1]
        x, y = (float(a[i]) for a in motion.axis(n))
        beam = Part.makeBox((ahead - back) * k, 2 * half * k, min(0.7, high * 0.25) * k, FreeCAD.Vector(back * k, -half * k, (high - min(0.7, high * 0.25)) * k))
        beam.Placement = FreeCAD.Placement(FreeCAD.Vector(x * k, y * k, 0), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), math.degrees(motion.heads[i, n])))
        out.append(beam)
    return Part.makeCompound(out)


def body_marks(car, motion, i):
    """i 番の位置の車体の輪郭と、前の窓の線・車輪: [点の並び, ...]"""
    out = []
    for n, back, ahead, half in car.boxes():
        x, y = (float(a[i]) for a in motion.axis(n))
        c, s = math.cos(motion.heads[i, n]), math.sin(motion.heads[i, n])

        def _p(a, b):
            return x + c * a - s * b, y + s * a + c * b

        out.append([_p(back, -half), _p(ahead, -half), _p(ahead, half), _p(back, half), _p(back, -half)])
        if n == 0 and half == car.units[0]["width"] / 2:
            depth = min(0.9, (ahead - back) * 0.18)
            out.append([_p(ahead - depth, -half), _p(ahead - depth * 0.6, 0), _p(ahead - depth, half)])
    for n, unit in enumerate(car.units):
        x, y = (float(a[i]) for a in motion.axis(n))
        half = (car.track if n == 0 else max(unit["width"] - 0.35, unit["width"] * 0.8)) / 2
        for axle in unit["axles"]:
            tilt = motion.heads[i, n]
            c, s = math.cos(tilt), math.sin(tilt)
            steer = motion.steer[i] if n == 0 and axle == car.arm else -motion.steer[i] if n == 0 and car.both else 0.0
            steer = max(-1.2, min(1.2, steer))
            cw, sw = math.cos(tilt + steer) * 0.45, math.sin(tilt + steer) * 0.45
            for side in (half, -half):
                px, py = x + c * axle - s * side, y + s * axle + c * side
                out.append([(px - cw, py - sw), (px + cw, py + sw)])
    return out


# ---------------------------------------------------------------- 画面
class SweptDialog(TranslatedDialog):
    def __init__(self, groups, parent=None):
        super(SweptDialog, self).__init__(parent)
        self.groups, self.r, self.saved, self.ground = groups, None, "", (None, None)
        self.busy = True
        self.setWindowTitle(_t("車両の軌跡図", "Vehicle Swept Path"))
        self.resize(1130, 780)
        layout = QtWidgets.QVBoxLayout(self)
        both = QtWidgets.QHBoxLayout()
        layout.addLayout(both, 1)
        self.tabs = QtWidgets.QTabWidget()
        both.addWidget(self.tabs, 1)
        right = QtWidgets.QVBoxLayout()
        both.addLayout(right)
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(300)
        self.timer.timeout.connect(self.refresh)
        self.film = QtCore.QTimer(self)
        self.film.setInterval(50)
        self.film.timeout.connect(self._next)
        self._vehicle_page()
        self._route_page()
        self._control_page()
        self._table_page()
        self._draw_page()

        self.picture = QtWidgets.QLabel()
        self.picture.setFixedSize(*PICTURE)
        right.addWidget(self.picture)
        row = QtWidgets.QHBoxLayout()
        self.btn_play = QtWidgets.QPushButton(_t("▶ 走らせる", "▶ Drive"))
        self.btn_play.clicked.connect(self._play)
        row.addWidget(self.btn_play)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.valueChanged.connect(lambda *_: self.paint())
        row.addWidget(self.slider, 1)
        right.addLayout(row)
        self.lbl_state = QtWidgets.QLabel()
        right.addWidget(self.lbl_state)
        self.lbl_result = QtWidgets.QLabel()
        self.lbl_result.setWordWrap(True)
        self.lbl_result.setMaximumWidth(PICTURE[0])
        right.addWidget(self.lbl_result)
        right.addStretch(1)
        self.lbl_check = QtWidgets.QLabel()
        self.lbl_check.setWordWrap(True)
        layout.addWidget(self.lbl_check)

        buttons = QtWidgets.QHBoxLayout()
        self.btn_ok = QtWidgets.QPushButton(_t("軌跡図を描く", "Draw swept path"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        self.btn_excel = QtWidgets.QPushButton(_t("結果をExcelに出す", "Export to Excel"))
        self.btn_excel.setStyleSheet("padding: 8px;")
        self.btn_excel.clicked.connect(self.export)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        for button, wide in ((self.btn_ok, 2), (self.btn_excel, 2), (btn_cancel, 1)):
            buttons.addWidget(button, wide)
        layout.addLayout(buttons)
        self.busy = False
        self.combo_vehicle.setCurrentIndex(2)
        self.on_vehicle()
        self.refresh()

    # ---- 部品
    def _page(self, text):
        page = QtWidgets.QWidget()
        self.form = QtWidgets.QFormLayout(page)
        self.tabs.addTab(page, text)
        return page

    def _title(self, text):
        self.form.addRow(QtWidgets.QLabel(f"<b>{text}</b>"))

    def _note(self, text):
        label = QtWidgets.QLabel(text)
        label.setStyleSheet("color: #666;")
        self.form.addRow(label)

    def _number(self, value, low, high, step, suffix, decimals):
        spin = QtWidgets.QDoubleSpinBox()
        spin.setDecimals(decimals)
        spin.setRange(low, high)
        spin.setSingleStep(step)
        spin.setValue(value)
        spin.setSuffix(suffix)
        spin.valueChanged.connect(self._later)
        return spin

    def _spin(self, label, value, low, high, step, suffix=" m", decimals=2):
        spin = self._number(value, low, high, step, suffix, decimals)
        self.form.addRow(label, spin)
        return spin

    def _combo(self, label, texts):
        box = QtWidgets.QComboBox()
        box.addItems(texts)
        box.currentIndexChanged.connect(self._later)
        self.form.addRow(label, box)
        return box

    def _check(self, text, on=True):
        box = QtWidgets.QCheckBox(text)
        box.setChecked(on)
        box.toggled.connect(self._later)
        self.form.addRow("", box)
        return box

    def _later(self, *_args):
        if not self.busy:
            self.timer.start()

    # ---- ページ
    def _vehicle_page(self):
        self._page(_t("車両", "Vehicle"))
        self.combo_vehicle = QtWidgets.QComboBox()
        self.combo_vehicle.addItems([_t(s["ja"], s["en"]) for s in Swept.VEHICLES])
        self.combo_vehicle.currentIndexChanged.connect(self.on_vehicle)
        self.form.addRow(_t("車両の種類:", "Vehicle:"), self.combo_vehicle)
        self._title(_t("寸法（使う車の諸元表に合わせて直せます）", "Sizes (edit them to match your vehicle)"))
        self.spin_front = self._spin(_t("前の張り出し（前輪から前の端）:", "Front overhang:"), 1.5, 0.1, 8, 0.1)
        self.spin_base = self._spin(_t("ホイールベース（前輪から後輪）:", "Wheelbase:"), 6.5, 1, 15, 0.1)
        self.spin_rear = self._spin(_t("後ろの張り出し（後輪から後ろの端）:", "Rear overhang:"), 4.0, 0.1, 8, 0.1)
        self.spin_width = self._spin(_t("車体の幅:", "Body width:"), 2.5, 1, 5, 0.05)
        self.spin_height = self._spin(_t("車の高さ:", "Height:"), 3.8, 1, 6, 0.1)
        self.spin_radius = self._spin(_t("最小回転半径:", "Minimum turning radius:"), 12.0, 2, 40, 0.1)
        self.chk_both = self._check(_t("4輪とも切る（ラフタークレーンの小回りなど）", "All-wheel steering (cranes)"), False)
        self.trail = []
        for n in (2, 3):
            self._title(_t(f"{n}両目（トレーラー・連節バスなど）", f"Unit {n} (trailer, articulated bus)"))
            self.trail.append((
                self._spin(_t("連結点の位置（前の車の後輪から。前が＋）:", "Coupling (from the axle ahead, + forward):"), 0, -6, 4, 0.1),
                self._spin(_t("連結点から車軸まで:", "Coupling to axle:"), 9, 0.5, 20, 0.1),
                self._spin(_t("車体の、連結点より前に出る長さ:", "Body ahead of the coupling:"), 1, -3, 5, 0.1),
                self._spin(_t("車体の、車軸より後ろに出る長さ:", "Body behind the axle:"), 2.2, 0, 8, 0.1),
                self._spin(_t("車体の幅:", "Body width:"), 2.5, 1, 5, 0.05)))
        self._title(_t("車体から出る積荷・ブーム", "Load or boom beyond the body"))
        self.spin_load = (self._spin(_t("前へ出る長さ:", "Ahead of the body:"), 0, 0, 20, 0.5), self._spin(_t("後ろへ出る長さ:", "Behind the body:"), 0, 0, 20, 0.5),
                          self._spin(_t("積荷の幅:", "Load width:"), 0, 0, 10, 0.1))

    def _route_page(self):
        self._page(_t("走り方", "Route"))
        self.combo_mode = self._combo(_t("走り方の決め方:", "Route:"), [
            _t("選んだ線に沿って走る", "Follow the selected line"), _t("交差点・角を曲がる（数値で作る）", "Turn at an intersection (by numbers)"),
            _t("Uターン・円を回る", "U-turn or circle"), _t("車線を移る・障害物をよける", "Lane change"),
            _t("ハンドル操作の表のとおりに走る（切り返し・バック）", "Steering table (three-point turns, reversing)")])
        if not self.groups:
            self.combo_mode.setCurrentIndex(1)
        self.chk_reverse = self._check(_t("線を反対の向きに走る", "Drive the line in the opposite direction"), False)
        self.chk_back = self._check(_t("バックで走る（一番後ろの車軸が線の上を通る）", "Drive in reverse (the last axle follows the line)"), False)
        self._title(_t("曲がり方（数値で作るとき）", "Turn (by numbers)"))
        self.spin_angle = self._spin(_t("曲がる角度（交差点の角度）:", "Turning angle:"), 90, 5, 360, 5, "°", 1)
        self.combo_side = self._combo(_t("向き:", "Direction:"), [_t("左", "Left"), _t("右", "Right")])
        self.spin_approach = self._spin(_t("手前のまっすぐ:", "Straight before:"), 15, 0, 200, 1, decimals=1)
        self.spin_leave = self._spin(_t("先のまっすぐ:", "Straight after:"), 20, 0, 200, 1, decimals=1)
        self.spin_shift = self._spin(_t("横へ移る幅（車線の幅）:", "Lane shift:"), 3.0, 0.1, 20, 0.25)
        self.spin_shift_length = self._spin(_t("移るのに使う長さ:", "Length of the shift:"), 20, 2, 200, 1, decimals=1)
        self._title(_t("走り始め（数値・表で作るとき）", "Start (by numbers or table)"))
        self.spin_x = self._spin(_t("前輪の中心 X:", "Front axle X:"), 0, -1e6, 1e6, 1, decimals=3)
        self.spin_y = self._spin(_t("前輪の中心 Y:", "Front axle Y:"), 0, -1e6, 1e6, 1, decimals=3)
        self.spin_heading = self._spin(_t("走る向き（右が0°、左回り）:", "Heading (0° = right, counterclockwise):"), 0, -360, 360, 15, "°", 1)
        self._title(_t("図面", "Drawing"))
        self.combo_scale = self._combo(_t("図面の単位:", "Drawing unit:"), [
            _t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"), _t("1 = 1 m（m単位の図面をそのまま読み込んだ線）", "1 = 1 m (drawing made in meters)")])
        self.lbl_group = QtWidgets.QLabel()
        self.form.addRow(self.lbl_group)

    def _control_page(self):
        self._page(_t("ハンドルと速さ", "Steering and speed"))
        self.spin_speed = self._spin(_t("走る速さ:", "Speed:"), 8, 1, 80, 1, " km/h", 1)
        self.spin_lock = self._spin(_t("ハンドルを端から端まで切る時間:", "Lock-to-lock time:"), 6, 1, 30, 0.5, _t(" 秒", " s"), 1)
        self.spin_g = self._spin(_t("許す横の力（乗り心地・荷くずれ）:", "Allowed sideways force:"), 0.2, 0.05, 0.6, 0.05, " G")
        self._title(_t("曲がる所", "Corners"))
        self.chk_radius = self._check(_t("曲がる半径を自動で決める（一番小さく回れる半径の 1.05 倍）", "Automatic radius (1.05 × the tightest turn)"))
        self.spin_corner = self._spin(_t("曲がる半径:", "Corner radius:"), 15, 1, 500, 1, decimals=2)
        self.combo_spiral = self._combo(_t("切り始めと戻し（緩和曲線）:", "Steering in and out (transition):"), [
            _t("速さと切る時間から決める", "From speed and steering time"), _t("長さで決める", "By length"), _t("なし（止まって切る）", "None (steer while stopped)")])
        self.spin_spiral = self._spin(_t("緩和曲線の長さ:", "Transition length:"), 5, 0.5, 200, 1, decimals=1)
        self._title(_t("線の追い方", "Following the line"))
        self.combo_method = self._combo(_t("追い方:", "Method:"), [
            _t("線の上を正確に通る（設計の軌跡図）", "Exactly on the line (design)"), _t("運転手のように、前を見ながら追う", "Like a driver looking ahead")])
        self.combo_guide = self._combo(_t("線の上を通る所:", "Point on the line:"), [
            _t("前輪の車軸の中心", "Center of the front axle"), _t("後輪の車軸の中心", "Center of the rear axle"), _t("車の前の端の中心", "Center of the front bumper")])
        self.spin_preview = self._spin(_t("運転手が見る先の長さ:", "Look-ahead distance:"), 3, 0.5, 30, 0.5, decimals=1)
        self._title(_t("走り始めの姿勢", "At the start"))
        self.spin_entry = self._spin(_t("進入角度（線に対する車の向き。左が＋）:", "Entry angle (to the line, left +):"), 0, -80, 80, 5, "°", 1)
        self.spin_offset = self._spin(_t("線からの横のずれ（左が＋）:", "Offset from the line (left +):"), 0, -10, 10, 0.1)
        self.spin_fold = self._spin(_t("連結部の折れ角（左へ折れるのが＋）:", "Coupling angle (left +):"), 0, -80, 80, 5, "°", 1)
        self._title(_t("余裕", "Clearance"))
        self.spin_margin = self._spin(_t("車体のまわりの余裕幅:", "Clearance around the body:"), 0.5, 0, 5, 0.1)

    def _table_page(self):
        page = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(page)
        text = QtWidgets.QLabel(_t(
            "上から順に走ります。長さ 0 の行は使いません。<br>ハンドルは、いっぱいに切ったときを 100% とします。<br>"
            "「走り方」で「ハンドル操作の表のとおりに走る」を選んだときに使います。",
            "Steps are driven from top to bottom. Rows with 0 length are skipped.<br>100% is full lock.<br>"
            "Used when the route is set to \"Steering table\"."))
        box.addWidget(text)
        self.combo_sample = QtWidgets.QComboBox()
        self.samples = (
            (_t("見本を入れる...", "Load a sample..."), ()),
            (_t("切り返してUターン（3回で向きを変える）", "Three-point turn"), ((3, 0, 5, 1, 0), (12, 100, 5, 1, 1), (9, -100, 5, -1, 1), (14, 100, 5, 1, 1), (10, 0, 5, 1, 0))),
            (_t("バックで車庫に入れる（左うしろ）", "Reverse into a bay (left)"), ((10, 0, 8, 1, 0), (6, -60, 5, 1, 0), (3, 0, 5, 1, 0), (15, 80, 4, -1, 1), (10, 0, 4, -1, 1))),
            (_t("トレーラーをバックで左に折る", "Reverse a trailer to the left"), ((15, 0, 8, 1, 0), (5, -45, 3, -1, 1), (8, 25, 3, -1, 0), (8, 40, 3, -1, 0))),
            (_t("左へ1回転", "Full circle to the left"), ((5, 0, 5, 1, 0), (80, 100, 5, 1, 1))))
        self.combo_sample.addItems([s[0] for s in self.samples])
        self.combo_sample.currentIndexChanged.connect(self.on_sample)
        box.addWidget(self.combo_sample)
        grid = QtWidgets.QGridLayout()
        box.addLayout(grid)
        for c, name in enumerate(("", _t("進む向き", "Direction"), _t("長さ", "Distance"), _t("ハンドル", "Steering"), "", _t("速さ", "Speed"), _t("切り方", "How"))):
            grid.addWidget(QtWidgets.QLabel(name), 0, c)
        self.steps = []
        for i in range(ROWS):
            cells = []
            for texts in ((_t("前進", "Forward"), _t("バック", "Reverse")), None, (_t("左へ", "Left"), _t("右へ", "Right")), None, None,
                          (_t("走りながら切る", "While moving"), _t("止まって切る", "While stopped"))):
                if texts:
                    cell = QtWidgets.QComboBox()
                    cell.addItems(texts)
                    cell.currentIndexChanged.connect(self._later)
                else:
                    cell = self._number(*((0, 0, 200, 1, " m", 1), (0, 0, 100, 10, " %", 0), (5, 1, 60, 1, " km/h", 1))[len([c for c in cells if isinstance(c, QtWidgets.QDoubleSpinBox)])])
                cells.append(cell)
            grid.addWidget(QtWidgets.QLabel(str(i + 1)), i + 1, 0)
            for c, cell in enumerate(cells, 1):
                grid.addWidget(cell, i + 1, c)
            self.steps.append(cells)
        box.addStretch(1)
        self.tabs.addTab(page, _t("操作の表", "Steering table"))

    def _draw_page(self):
        self._page(_t("描く物", "Drawing"))
        self.chk_face = self._check(_t("車体が通った範囲を塗る", "Fill the swept area"))
        self.chk_outline = self._check(_t("通った範囲の外側の線", "Outline of the swept area"))
        self.chk_margin = self._check(_t("余裕幅を入れた線", "Outline including the clearance"))
        self.chk_front = self._check(_t("前輪の通り道", "Front wheel tracks"))
        self.chk_rear = self._check(_t("後輪の通り道", "Rear wheel tracks"))
        self.chk_guide = self._check(_t("走る線", "Route line"))
        self.chk_body = self._check(_t("車体の輪郭を、決めた間隔で描く", "Vehicle outlines at intervals"))
        self.spin_pitch = self._spin(_t("車体を描く間隔:", "Interval:"), 5, 0.5, 100, 1, decimals=1)
        self.chk_solid = self._check(_t("車の立体を、始まりと終わりに置く", "3D vehicles at the start and the end"))
        self.spin_z = self._spin(_t("描く高さ:", "Drawing height:"), 0, -1000, 9000, 0.1, decimals=3)
        self.combo_color = self._combo(_t("色:", "Color:"), [
            _t("自動（描くたびに変える）", "Automatic (changes each time)"), _t("青", "Blue"), _t("だいだい", "Orange"), _t("緑", "Green"), _t("紫", "Purple"), _t("青緑", "Teal"), _t("赤紫", "Magenta")])
        self._note("<br>".join(cautions()))

    # ---- 値
    def on_vehicle(self, *_args):
        """選んだ車の寸法を入れる"""
        s = Swept.VEHICLES[self.combo_vehicle.currentIndex()]
        self.busy = True
        for spin, name in ((self.spin_front, "front"), (self.spin_base, "base"), (self.spin_rear, "rear"), (self.spin_width, "width"),
                           (self.spin_height, "height"), (self.spin_radius, "radius")):
            spin.setValue(s[name])
        self.units = len(s["trail"])
        for n, spins in enumerate(self.trail):
            for spin, value in zip(spins, s["trail"][n] if n < self.units else (0, 9, 1, 2, 2.5)):
                spin.setValue(value)
                spin.setEnabled(n < self.units)
        for spin, value in zip(self.spin_load, s["load"]):
            spin.setValue(value)
        self.busy = False
        self._later()

    def on_sample(self, *_args):
        rows = self.samples[self.combo_sample.currentIndex()][1]
        if not rows:
            return
        self.busy = True
        for i, cells in enumerate(self.steps):
            size, share, speed, way, still = rows[i] if i < len(rows) else (0, 0, 5, 1, 0)
            cells[0].setCurrentIndex(0 if way > 0 else 1)
            cells[1].setValue(size)
            cells[2].setCurrentIndex(0 if share >= 0 else 1)
            cells[3].setValue(abs(share))
            cells[4].setValue(speed)
            cells[5].setCurrentIndex(still)
        self.combo_mode.setCurrentIndex(4)
        self.busy = False
        self._later()

    def get_values(self):
        s = Swept.VEHICLES[self.combo_vehicle.currentIndex()]
        spec = dict(s, front=self.spin_front.value(), base=self.spin_base.value(), rear=self.spin_rear.value(), width=self.spin_width.value(),
                    height=self.spin_height.value(), radius=self.spin_radius.value(), load=[x.value() for x in self.spin_load],
                    trail=[[x.value() for x in spins] for spins in self.trail[:self.units]])
        for old, new in zip(s["trail"], spec["trail"]):
            if old[2] == 0 and old[3] == 0:                 # 車体のない台車は、幅だけ使う
                new[2] = new[3] = 0.0
        car = Swept.Vehicle(spec, self.chk_both.isChecked())
        index = self.combo_mode.currentIndex()
        mode = ("line", "turn", "turn", "lane", "table")[index]
        share = [(-1 if c[2].currentIndex() else 1) * c[3].value() / 100 for c in self.steps]
        return {
            "name": _t(s["ja"], s["en"]), "spec": spec, "both": self.chk_both.isChecked(), "mode": mode, "mode_name": self.combo_mode.currentText(),
            "reverse": self.chk_reverse.isChecked(), "back": self.chk_back.isChecked() and mode != "table",
            "angle": math.radians(self.spin_angle.value()), "side": ("left", "right")[self.combo_side.currentIndex()],
            "approach": self.spin_approach.value(), "leave": self.spin_leave.value(), "shift": self.spin_shift.value(),
            "shift_length": self.spin_shift_length.value(), "start": (self.spin_x.value(), self.spin_y.value()),
            "heading": math.radians(self.spin_heading.value()), "scale": 1000.0 if self.combo_scale.currentIndex() == 0 else 1.0,
            "speed": self.spin_speed.value() / 3.6, "rate": 2 * car.lock / self.spin_lock.value(), "limit_g": self.spin_g.value(),
            "radius_auto": self.chk_radius.isChecked(), "radius": self.spin_corner.value(),
            "spiral_kind": ("auto", "length", "none")[self.combo_spiral.currentIndex()], "spiral": self.spin_spiral.value(),
            "method": ("exact", "driver")[self.combo_method.currentIndex()], "guide": ("front", "rear", "nose")[self.combo_guide.currentIndex()],
            "preview": self.spin_preview.value(), "entry": math.radians(self.spin_entry.value()), "offset": self.spin_offset.value(),
            "angles": [math.radians(self.spin_fold.value())], "margin": self.spin_margin.value(),
            "rows": [(c[1].value(), s_, c[4].value() / 3.6, 1 if c[0].currentIndex() == 0 else -1, c[5].currentIndex() == 1) for c, s_ in zip(self.steps, share)],
            "face": self.chk_face.isChecked(), "outline": self.chk_outline.isChecked(), "margin_line": self.chk_margin.isChecked(),
            "front": self.chk_front.isChecked(), "rear": self.chk_rear.isChecked(), "guide_line": self.chk_guide.isChecked(),
            "body": self.chk_body.isChecked(), "pitch": self.spin_pitch.value(), "solid": self.chk_solid.isChecked(), "z": self.spin_z.value(),
            "color": self.combo_color.currentIndex(),
        }

    def lines(self):
        """(走る線, 障害物の線)。線に沿って走るときは、最初に選んだ物が走る線"""
        if self.combo_mode.currentIndex() == 0:
            return (self.groups[0] if self.groups else []), [e for g in self.groups[1:] for e in g]
        return [], [e for g in self.groups for e in g]

    def refresh(self):
        """条件を変えるたびに計算し直す"""
        index = self.combo_mode.currentIndex()
        numbers, table, back = index in (1, 2), index == 4, self.chk_back.isChecked() and index != 4
        for box, on in (
            (self.chk_reverse, index == 0), (self.chk_back, not table), (self.spin_angle, numbers), (self.combo_side, index in (1, 2, 3)),
            (self.spin_approach, index in (1, 2, 3)), (self.spin_leave, index in (1, 2, 3)), (self.spin_shift, index == 3), (self.spin_shift_length, index == 3),
            (self.spin_x, index != 0), (self.spin_y, index != 0), (self.spin_heading, index != 0), (self.spin_speed, not table),
            (self.chk_radius, index < 3), (self.spin_corner, index < 3 and not self.chk_radius.isChecked()), (self.combo_spiral, index < 3),
            (self.spin_spiral, index < 3 and self.combo_spiral.currentIndex() == 1), (self.combo_method, not table and not back),
            (self.combo_guide, not table and not back and self.combo_method.currentIndex() == 0),
            (self.spin_preview, not table and not back and self.combo_method.currentIndex() == 1),
            (self.spin_offset, not table and not back and self.combo_method.currentIndex() == 1),
            (self.spin_entry, not table and not back), (self.spin_fold, self.units > 0 and not back),
            (self.spin_pitch, self.chk_body.isChecked()),
        ):
            box.setEnabled(on)
        path, walls = self.lines()
        self.lbl_group.setText(_t(f"走る線: {len(path)} 本、障害物の線: {len(walls)} 本<br>"
                                  "先に「走る線」を選び、続けて Ctrl を押しながら縁石や建物の線を選ぶと、<br>あとから選んだ物が障害物になります。",
                                  f"Route: {len(path)} line(s), obstacles: {len(walls)} line(s)<br>"
                                  "Select the route first, then Ctrl+click curbs and buildings.<br>Everything after the first object is an obstacle."))
        bad, good = [], []
        try:
            v = self.get_values()
            key = (repr(v), [id(e) for e in path], [id(e) for e in walls])
            if self.r is None or self.solved != key:        # 条件が同じなら、前の計算をそのまま使う
                self.solved = None
                self.r = compute(v, path, walls)
                self.solved = key
            bad, good = judge(self.r)
        except Swept.PathError as e:
            self.r, bad = None, [str(e)]
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSweptPath: {e}\n")
            self.r, bad = None, [str(e)]
        text = ""
        if self.r is not None:
            rows = [row for row in rows_of(self.r)[1:] if row[1] is not None]
            text = "<table>" + "".join(f"<tr><td>{a}　</td><td><b>{b}</b> {c}</td></tr>" for a, b, c in rows) + "</table>"
        self.lbl_result.setText(text)
        self.lbl_check.setText("<br>".join([f"<span style='color:#c62828;'>{e}</span>" for e in bad[:4]] + good[:4]))
        self.btn_ok.setEnabled(self.r is not None)
        self.btn_excel.setEnabled(self.r is not None)
        self.paint()

    # ---- 絵
    def _play(self):
        if self.film.isActive():
            self.film.stop()
            self.btn_play.setText(_t("▶ 走らせる", "▶ Drive"))
        elif self.r is not None:
            if self.slider.value() >= 1000:
                self.slider.setValue(0)
            self.film.start()
            self.btn_play.setText(_t("■ 止める", "■ Stop"))

    def _next(self):
        step = 1000 * 0.05 * 2 / max(self.r.found["time"], 4.0) if self.r is not None else 1000      # 本当の2倍の速さで動かす
        self.slider.setValue(int(min(1000, self.slider.value() + max(1, round(step)))))
        if self.slider.value() >= 1000 and self.film.isActive():
            self._play()

    def paint(self):
        if self.ground[0] is not self.r or self.r is None:     # 車のほかは、計算し直したときだけ描く（車をなめらかに動かすため）
            base = QtGui.QPixmap(*PICTURE)
            base.fill(QtGui.QColor(255, 255, 255))
            self._brush(base, self._paint_ground)
            self.ground = (self.r, base)
        image = QtGui.QPixmap(self.ground[1])
        self._brush(image, self._paint_car)
        self.picture.setPixmap(image)

    def _brush(self, image, work):
        painter = QtGui.QPainter(image)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            if self.r is not None:
                work(painter, *PICTURE)
        except Exception as e:                      # 絵が描けなくても、計算は使えるようにする
            FreeCAD.Console.PrintLog(f"MakeSweptPath: {e}\n")
        finally:
            painter.end()

    def _view(self, painter, width, height):
        """(図面の座標から画面への関数, 倍率, 線を描く関数)"""
        r = self.r
        spots = [p for poly in r.wide for p in poly[0]]
        place, k = Kit.fit([(min(p[0] for p in spots), min(p[1] for p in spots)), (max(p[0] for p in spots), max(p[1] for p in spots))], width, height)

        def _line(points, color, wide=1.0):         # 1つの線を描く
            pen = QtGui.QPen(QtGui.QColor(*color))
            pen.setWidthF(wide)
            painter.setPen(pen)
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.drawPolyline(QtGui.QPolygonF([place(p) for p in points]))

        return place, k, _line

    def _paint_ground(self, painter, width, height):
        r = self.r
        place, k, _line = self._view(painter, width, height)
        for poly in r.wide if r.v["margin"] > 0 else ():
            Kit.polygon(painter, place, poly[0], (232, 240, 250), None)
        for poly in r.polys:
            Kit.polygon(painter, place, poly[0], (196, 216, 240), None)
        for n in (r.near[3] if r.near else ()):
            Kit.polygon(painter, place, r.polys[n][0], (245, 170, 170), None)
        for line in r.lines:
            _line(line, (90, 60, 40), 2.0)
        if r.path:
            _line(r.path[::5] + r.path[-1:], (120, 120, 120))
        for front, _, _, points in Swept.wheel_tracks(r.motion):
            _line([tuple(p) for p in points[::3]], (26, 102, 230) if front else (230, 90, 13), 1.4)
        over = np.flatnonzero(r.found["over"])
        if len(over):
            track = r.motion.spot(0, r.car.arm, 0.0)
            for i in over[::2]:
                _line([tuple(track[max(i - 1, 0)]), tuple(track[min(i + 1, len(track) - 1)])], (220, 20, 30), 4.0)
        if r.near and not r.near[3] and r.near[1] is not None:
            _line([r.near[1], r.near[2]], (200, 30, 30), 2.0)
        # 10 m の物差し（小さい図では 1 m か 5 m）
        size = next((s for s in (10, 5, 2, 1) if s * k < width * 0.4), 1)
        painter.setPen(QtGui.QPen(QtGui.QColor(60, 60, 60)))
        painter.drawLine(QtCore.QPointF(14, height - 12), QtCore.QPointF(14 + size * k, height - 12))
        painter.drawText(QtCore.QRectF(14, height - 32, 80, 18), QtCore.Qt.AlignLeft, f"{size} m")

    def _paint_car(self, painter, width, height):
        r = self.r
        _, _, _line = self._view(painter, width, height)
        moment = r.motion.time[-1] * self.slider.value() / 1000.0
        i = min(int(np.searchsorted(r.motion.time, moment)), len(r.motion.x) - 1)
        for points in body_marks(r.car, r.motion, i):
            _line(points, (20, 30, 45), 2.0)
        go = _t("前進", "Forward") if r.motion.way[i] > 0 else _t("バック", "Reverse")
        steer = math.degrees(r.motion.steer[i])
        side = _t("左", "left") if steer > 0.5 else _t("右", "right") if steer < -0.5 else ""
        text = _t(f"{r.motion.run[i]:.1f} m・{r.motion.time[i]:.1f} 秒・{go}・前輪の切れ角 {side}{abs(steer):.0f}°",
                  f"{r.motion.run[i]:.1f} m, {r.motion.time[i]:.1f} s, {go}, steering {abs(steer):.0f}° {side}")
        if len(r.car.units) > 1:
            fold = max(abs(math.degrees(a)) for a in r.motion.fold()[i])
            text += _t(f"・連結部 {fold:.0f}°", f", coupling {fold:.0f}°")
        self.lbl_state.setText(text)

    # ---- 出す
    def export(self):
        self.timer.stop()
        self.refresh()
        if self.r is None:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("結果をExcelに出す", "Export to Excel"), _t("車両の軌跡.xlsx", "swept_path.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            save_excel(path, self.r)
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSweptPath: {e}\n")
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(
                f"保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてください。\n{e}",
                f"Could not save. If the file is open in Excel, close it first.\n{e}"))
            return
        self.saved = path
        self.lbl_check.setText(_t(f"保存しました: {path}", f"Saved: {path}"))

    def accept(self):
        self.timer.stop()
        self.film.stop()
        self.refresh()                  # 入力した直後に押されても、最新の値で計算する
        if self.r is not None:
            super(SweptDialog, self).accept()

    def reject(self):
        self.timer.stop()
        self.film.stop()
        super(SweptDialog, self).reject()


# ---------------------------------------------------------------- コマンド
class Tool_MakeSweptPath:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "swept_path.png").replace("\\", "/"),
            "MenuText": "車両の軌跡図",
            "ToolTip": "トラック・トレーラー・バス・タクシーなどが曲がるときの、車輪と車体の通り道を描きます。交差点の設計や、搬入の計画に使えます",
        }

    def create(self, r):
        doc, v, car, motion = FreeCAD.ActiveDocument, r.v, r.car, r.motion
        k = v["scale"]
        count = sum(1 for o in doc.Objects if hasattr(o, "SweptResult"))
        color = COLORS[(v["color"] - 1) if v["color"] else count % len(COLORS)]
        z = v["z"] * k

        def _wire(points, lift=0.0):
            pts = [FreeCAD.Vector(p[0] * k, p[1] * k, z + lift * k) for p in points]
            return Part.makePolygon([p for n, p in enumerate(pts) if n == 0 or (p - pts[n - 1]).Length > 1e-6 * k])

        def _ring(loop, lift=0.0):
            return _wire(list(loop) + [loop[0]], lift)

        def _track(points):
            return _wire(Swept._simplify([tuple(p) for p in points], 0.002), 0.01)

        try:
            rows = with_area(r, rows_of(r))
            with undo_step(doc, "MakeSweptPath"):
                box = doc.addObject("App::Part", "SweptPath")
                box.Label = _t(f"軌跡図_{count + 1}（{v['name']}）", f"SweptPath_{count + 1} ({v['name']})")
                box.addProperty("App::PropertyStringList", "SweptResult", "Swept path")
                box.SweptResult = [f"{a}: {b} {c}".strip() for a, b, c in rows + conditions(r)]

                def _add(name, label, shape, paint, line=2.0, clear=0, style=None):
                    obj = doc.addObject("Part::Feature", f"Swept_{name}")
                    obj.Shape = shape
                    obj.Label = label
                    view = getattr(obj, "ViewObject", None)
                    if view is not None:
                        view.LineColor = paint
                        view.PointColor = paint
                        view.PointSize = 1
                        view.LineWidth = line
                        if shape.Faces:
                            view.ShapeColor = paint
                            view.Transparency = clear
                            view.DisplayMode = style or "Shaded"
                    box.addObject(obj)

                if v["face"] and r.loops:
                    try:
                        face = Part.makeFace([_ring(loop, -0.01) for loop in r.loops], "Part::FaceMakerBullseye")
                        _add("Area", _t("車体が通った範囲", "Swept area"), face, color, 1.0, 75)
                    except Exception as e:          # 塗れない形でも、線は描く
                        FreeCAD.Console.PrintWarning(f"MakeSweptPath: {e}\n")
                if v["outline"] and r.loops:
                    _add("Outline", _t("車体が通った外側の線", "Swept outline"), Part.makeCompound([_ring(loop) for loop in r.loops]), color, 3.0)
                if v["margin_line"] and v["margin"] > 0:
                    loops = Swept.outline([p[0] for p in r.wide])
                    _add("Clearance", _t(f"余裕幅 {v['margin']:g} m の線", f"Clearance line, {v['margin']:g} m"), Part.makeCompound([_ring(loop) for loop in loops]), (0.55, 0.55, 0.60), 1.0)
                tracks = Swept.wheel_tracks(motion)
                for name, wanted, front, label, paint in (("Front", v["front"], True, _t("前輪の通り道", "Front wheel tracks"), FRONT),
                                                          ("Rear", v["rear"], False, _t("後輪の通り道", "Rear wheel tracks"), REAR)):
                    if wanted:
                        _add(name + "Wheels", label, Part.makeCompound([_track(p) for f, _, _, p in tracks if f == front]), paint, 2.0)
                if v["guide_line"] and r.path:
                    _add("Route", _t("走る線", "Route"), _wire(Swept._simplify(r.path, 0.001)), (0.35, 0.35, 0.35), 1.0)
                if v["body"]:
                    marks = [_wire(p, 0.02) for i in Swept.frames(motion, v["pitch"]) for p in body_marks(car, motion, i)]
                    _add("Bodies", _t("車体の輪郭", "Vehicle outlines"), Part.makeCompound(marks), (0.15, 0.20, 0.28), 1.0)
                if v["solid"]:
                    for name, i, label in (("Start", 0, _t("車（始まり）", "Vehicle at the start")), ("End", len(motion.x) - 1, _t("車（終わり）", "Vehicle at the end"))):
                        shape = vehicle_solids(car, v["spec"], motion, i, k)
                        shape.translate(FreeCAD.Vector(0, 0, z))
                        _add("Vehicle" + name, label, shape, color, 1.0, 0, "Flat Lines")
                over = np.flatnonzero(r.found["over"])
                if len(over):
                    track = motion.spot(0, car.arm, 0.0)
                    parts, first = [], over[0]
                    for a, b in zip(over, list(over[1:]) + [None]):
                        if b is None or b > a + 1:
                            piece = [tuple(p) for p in track[max(first - 1, 0):a + 2]]
                            if len(piece) > 1:
                                parts.append(_wire(piece, 0.03))
                            first = b
                    if parts:
                        _add("OverSteer", _t("ハンドルが足りない所", "Not enough steering lock"), Part.makeCompound(parts), RED, 5.0)
                if r.near and r.near[3]:
                    loops = Swept.outline([r.polys[n][0] for n in r.near[3]])
                    if loops:
                        _add("Hits", _t("障害物に当たる所", "Collisions"), Part.makeCompound([_ring(loop, 0.03) for loop in loops]), RED, 4.0)
                elif r.near and r.near[1] is not None and r.near[0] > 1e-4:
                    _add("Nearest", _t(f"障害物に一番近い所（{r.near[0]:.2f} m）", f"Closest to an obstacle ({r.near[0]:.2f} m)"), _wire([r.near[1], r.near[2]], 0.03), RED, 4.0)
                doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSweptPath: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"軌跡図を描けませんでした。\n{e}", f"The swept path could not be drawn.\n{e}"))
            return None
        return rows

    def Activated(self):
        groups = selected_groups() if FreeCAD.ActiveDocument else []
        dlg = SweptDialog(groups, parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        if FreeCAD.ActiveDocument is None:
            FreeCAD.newDocument("SweptPath")
        rows = self.create(dlg.r)
        if not rows:
            return
        gui_doc = FreeCADGui.ActiveDocument
        if gui_doc is not None and hasattr(gui_doc.ActiveView, "viewTop"):
            gui_doc.ActiveView.viewTop()
            gui_doc.ActiveView.fitAll()
        bad, _ = judge(dlg.r)
        text = "\n".join(f"{a}: {b} {c}".strip() for a, b, c in rows)
        if bad:
            text += "\n\n" + _t("注意:", "Notes:") + "\n" + "\n".join("・" + b for b in bad)
        QtWidgets.QMessageBox.information(None, _t("軌跡図ができました", "Swept path drawn"), text)


FreeCADGui.addCommand("Construction_MakeSweptPath", Tool_MakeSweptPath())

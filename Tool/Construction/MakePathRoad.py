# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakePathRoad.py
"""ドラフトで描いた線や、読み込んだ図面の線に沿って道路を作る"""
import math
import os

import FreeCAD
import FreeCADGui
import Part

import Core.Progress as Progress
import Core.RoadGeometry as RoadGeometry
import Core.RoadProfile as RoadProfile
from Core.Controller import TranslatedDialog
from Core.Language import get_language, tr as _t
from Core.QtCompat import QtCore, QtWidgets
from Core.Undo import undo_step

SAG = 10.0              # 曲線を短い直線で表すときのずれ [mm]
PAINT = 5.0             # 白線の厚み（見やすいように厚めにする）
LINE_WIDTH = 150.0
DASH, GAP = 5000.0, 5000.0
MAX_DASHES = 400
LIFT = 15.0             # 横断面の線と測点を、路面から浮かせる高さ
MAX_STATIONS = 1000     # 横断面の線の数の上限（1本の道路につき）
MARK = (0.86, 0.10, 0.12)
# 設計速度 [km/h]: (曲線半径の標準の下限 [m], 緩和区間の長さ [m])  道路構造令 第15条・第18条
SPEEDS = {80: (280, 70), 60: (150, 50), 50: (100, 40), 40: (60, 35), 30: (30, 25), 20: (15, 20)}
# 普通自動車の前端から後ろの車軸まで [m]（前の張り出し 1.5 + 車軸の間 6.5）
VEHICLE = 8.0


# ---------------------------------------------------------------- 選んだ線を読む
def _global_shape(obj):
    """入れ物（Part）ごと動かしてあっても、見えている位置の形を返す"""
    shape = obj.Shape.copy()
    if hasattr(obj, "getGlobalPlacement") and hasattr(obj, "Placement"):
        shape.Placement = obj.getGlobalPlacement()
    return shape


def _lines_of(shape):
    """形から線だけを取り出す。立体は対象外"""
    if shape.isNull() or shape.Solids:
        return []
    if shape.Faces:
        return [e for f in shape.Faces for e in f.OuterWire.Edges]
    return list(shape.Edges)


def selected_edges():
    """選ばれている線の一覧。グループやレイヤーを選んだときは、中の線をすべて使う"""
    edges, seen = [], set()

    def _add(obj, depth=0):
        if obj is None or obj.Name in seen or depth > 8:
            return
        seen.add(obj.Name)
        children = getattr(obj, "Group", None)
        if children:
            for child in children:
                _add(child, depth + 1)
        elif getattr(obj, "Shape", None) is not None:
            edges.extend(_lines_of(_global_shape(obj)))

    for sel in FreeCADGui.Selection.getSelectionEx():
        obj = sel.Object
        picked = [n for n in (sel.SubElementNames or ()) if n.split(".")[-1].startswith("Edge")]
        if picked and getattr(obj, "Shape", None) is not None:
            shape = _global_shape(obj)
            if not shape.Solids:
                edges.extend(shape.getElement(n.split(".")[-1]) for n in picked)
        else:
            _add(obj)
    return edges


def edge_points(edge, sag):
    """線を点の並びにする。直線は両端だけ、曲線は sag 以内のずれで細かく分ける"""
    ends = [v.Point for v in edge.Vertexes]
    if len(ends) == 2 and abs((ends[1] - ends[0]).Length - edge.Length) <= edge.Length * 1e-7:
        pts = ends
    else:
        try:
            pts = edge.discretize(Deflection=sag)
        except Exception:
            pts = edge.discretize(Number=max(16, min(400, int(edge.Length / (sag * 20)) + 2)))
    return [(p.x, p.y, p.z) for p in pts]


# ---------------------------------------------------------------- 縦断計画（「道路の高さを計算」で保存した物）
def saved_profiles():
    """[(名前, Profile), ...]"""
    out = []
    for obj in FreeCAD.ActiveDocument.Objects if FreeCAD.ActiveDocument else []:
        lines = getattr(obj, "RoadProfile", None)
        if isinstance(lines, (list, tuple)) and len(lines) > 1:
            try:
                out.append((obj.Label, RoadProfile.from_lines(lines)))
            except Exception as e:
                FreeCAD.Console.PrintWarning(f"MakePathRoad: {obj.Label}: {e}\n")
    return out


# ---------------------------------------------------------------- 道路の計画
def widening(v):
    """曲線半径（図面の単位）から、拡幅量（図面の単位）を求める関数"""
    k = v["scale"]
    if v["widen_kind"] == "value":
        return lambda radius: v["widen"] * v["lanes"] * k
    if v["widen_kind"] == "auto":
        def _auto(radius):
            # 車の後ろの車輪が内側を通る分（内輪差）を、1車線ごとに見込む
            metres = radius / k / 1000.0
            each = VEHICLE ** 2 / (2 * max(metres, VEHICLE))
            return each * v["lanes"] * 1000.0 * k if each >= 0.1 else 0.0
        return _auto
    return None


def make_section(v):
    k, i = v["scale"], v["fall"] / 100.0
    half = v["width"] * k / 2
    low, high = {"center": (-half, half), "left": (-2 * half, 0.0), "right": (0.0, 2 * half)}[v["align"]]
    right, left = {"both": (i, -i), "left": (-i, -i), "right": (i, i), "none": (0.0, 0.0)}[v["fall_kind"]]
    return RoadGeometry.Section(low, high, right, left, v["tilt"] / 100.0, v["tilt_radius"] * k, v["run"] * k,
                                widening(v), v["widen_both"], 5000.0 * k)


def plan_roads(edges, v):
    """線と設定から、道路ごとの断面の並びを作る"""
    k = v["scale"]
    chains = RoadGeometry.join_edges([edge_points(e, SAG * k) for e in edges], v["tolerance"] * k)
    spiral = None if v["spiral_kind"] == "none" else (v["spiral_kind"], v["spiral"] * k)
    section = make_section(v)
    roads = []
    for points, marks, closed in chains:
        if v["reverse"]:
            points, marks = RoadGeometry.reverse_path(points, marks)
        points, marks, curves = RoadGeometry.round_corners(points, marks, closed, v["radius"] * k, SAG * k, spiral)
        grade = None
        if v["height"] == "grade":
            grade = 0.0 if closed else v["grade"] / 100.0
        more = []
        if v["height"] == "plan":
            metre = 1000.0 * k                  # 図面での 1 m
            grade = lambda s, plan=v["plan"]: plan.height(s / metre + v["first"]) * metre
            more = [(s - v["first"]) * metre for s in v["plan"].cuts()]

        def _route(cuts=(), p=points, m=marks, c=closed, g=grade, extra=tuple(more)):
            return RoadGeometry.Route(p, m, c, section, g, v["base"] * k, tuple(cuts) + extra)

        route = _route()
        roads.append({"route": route, "again": _route, "closed": closed, "length": route.length / k,
                      "tight": [s / k for s in route.tight()], "limited": sum(c["limited"] for c in curves),
                      "radii": [b["radius"] / k / 1000.0 for b in route.bends],
                      "bends": [_describe(n, b, _match(b, curves, route), k) for n, b in enumerate(route.bends)]})
    return roads


def _match(bend, curves, route):
    """折れ点に入れた曲線なら、その設計値を返す（はじめから曲線で描いた線なら None）"""
    if math.isinf(bend["start"]):
        return None
    start = bend["start"] % route.length if route.closed else bend["start"]
    small = route.length * 1e-5
    for p, _, s, _ in route.nodes:
        if abs(s - start) <= small:
            for curve in curves:
                if math.hypot(curve["start"][0] - p[0], curve["start"][1] - p[1]) <= small:
                    return curve
    return None


def _describe(number, bend, curve, k):
    """曲線1つの説明（画面とプロパティに出す）"""
    metres = 1.0 / k / 1000.0
    radius = (curve or bend)["radius"] * metres
    side = _t("左", "left") if bend["side"] > 0 else _t("右", "right")
    text = _t(f"曲線{number + 1}（{side}）: R={radius:,.2f} m", f"Curve {number + 1} ({side}): R={radius:,.2f} m")
    if curve:
        length = curve["spiral"] * metres
        if length > 0:
            text += _t(f"、L={length:,.2f} m、A={math.sqrt(radius * length):,.2f}",
                       f", L={length:,.2f} m, A={math.sqrt(radius * length):,.2f}")
        text += f", IA={math.degrees(curve['turn']):.2f}°, TL={curve['tangent'] * metres:,.2f} m" \
                f", CL={curve['total'] * metres:,.2f} m"
    if bend["tilt"]:
        text += _t(f"、片勾配 {bend['tilt'] * 100:g}%", f", superelevation {bend['tilt'] * 100:g}%")
    if bend["widen"]:
        text += _t(f"、拡幅 {bend['widen'] * metres:,.2f} m", f", widening {bend['widen'] * metres:,.2f} m")
    return text


def make_solid(verts, faces):
    """多角形の面を縫い合わせて立体にする"""
    points = [FreeCAD.Vector(*p) for p in verts]
    shell = Part.makeShell([Part.Face(Part.makePolygon([points[i] for i in f] + [points[f[0]]])) for f in faces])
    shell.sewShape()
    if shell.ShapeType != "Shell":
        shell = Part.makeShell(shell.Faces)
    solid = Part.makeSolid(shell)
    if solid.Volume < 0:
        solid.reverse()
    return solid


def build_road(road, v, step=None):
    """1本の道路の部品。戻り値: ([(名前, 表示名, 形, 色), ...], 数量)"""
    k, route, closed = v["scale"], road["route"], road["closed"]
    crown = not route.section.flat()
    parts, amounts = [], {}
    area = RoadGeometry.plan_area(route.nodes)
    depth = 0.0
    for key, name, label, color in (
        ("pave", "Pavement", _t("舗装", "Pavement"), (0.2, 0.2, 0.2)),
        ("upper", "UpperBase", _t("上層路盤", "Upper base"), (0.55, 0.55, 0.55)),
        ("lower", "LowerBase", _t("下層路盤", "Lower base"), (0.45, 0.35, 0.25)),
    ):
        thick = v[key] * k
        if thick <= 0:
            continue
        verts, faces = RoadGeometry.band(route.nodes, closed, RoadGeometry.full_columns(crown), -depth, -depth - thick)
        expected = abs(RoadGeometry.volume(verts, faces))
        solid = make_solid(verts, faces)
        if solid.isNull() or abs(abs(solid.Volume) - expected) > expected * 0.005:
            raise ValueError(_t(f"{label}の立体を作れませんでした。線の形を確かめてください。",
                                f"Could not build the {label.lower()} solid. Please check the line."))
        parts.append((name, label, solid, color))
        amounts[key] = expected / k ** 3 / 1e9
        depth += thick
        if step:
            step()

    half = LINE_WIDTH * k / 2

    def _stripe(nodes, place, loop, split=False):
        """place(断面) の位置に白線を引く。split なら路面の折れ目に合わせる"""
        def _columns(sec):
            u = place(sec)
            return (u - half, u, u + half) if split else (u - half, u + half)

        return make_solid(*RoadGeometry.band(nodes, loop, _columns, PAINT * k, 0.0))

    def _center(sec):
        return sec[2]

    white = []
    if v["edge_line"]:
        inset = v["shoulder"] * k + half
        if v["width"] * k > 2 * inset + 2 * half:
            white.append(_stripe(route.nodes, lambda sec: sec[0] + inset, closed))
            white.append(_stripe(route.nodes, lambda sec: sec[1] - inset, closed))
    pitch = (DASH + GAP) * k
    if v["center_line"] == "dash" and pitch < route.length < pitch * MAX_DASHES:
        starts = [i * pitch for i in range(int(math.ceil(route.length / pitch)))]
        spans = [(s, min(s + DASH * k, route.length)) for s in starts]
        fine = road["again"]([c for span in spans for c in span])
        for start, end in spans:
            nodes = fine.part(start, end)
            if len(nodes) < 2 or end - start < LINE_WIDTH * k:
                continue
            if any(RoadGeometry.reversed_between(p, q, p[3][2], q[3][2]) for p, q in zip(nodes, nodes[1:])):
                continue                # 折れ点のすぐ内側で裏返る破線は描かない
            white.append(_stripe(nodes, _center, False, crown))
    elif v["center_line"] != "none":
        white.append(_stripe(route.nodes, _center, closed, crown))
    if white:
        parts.append(("RoadMarking", _t("白線", "Road marking"),
                      white[0] if len(white) == 1 else Part.makeCompound(white), (1.0, 1.0, 1.0)))
    amounts["area"] = area / k ** 2 / 1e6
    amounts["length"] = road["length"] / 1000.0
    return parts, amounts


# ---------------------------------------------------------------- 横断面の線と測点
class Letters:
    """測点の文字を、水平な面で作る。同じ文字は使い回す"""

    def __init__(self, height):
        base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.folder = os.path.join(base, "fonts", "Roboto") + os.sep
        self.size, self.made = height, {}
        sample = self._wires("0")[0]
        self.size = height * height / Part.makeCompound(sample).BoundBox.YLength     # 数字の高さを height にする
        self.middle = height / 2

    def _wires(self, text):
        return Part.makeWireString(text, self.folder, "Roboto-Bold.ttf", self.size, 0.0)

    def write(self, text, place, heading):
        """place = 文字列の右端の中央。heading = 文字の並ぶ向き（ラジアン）"""
        faces = []
        for letter, wires in zip(text, self._wires(text)):
            if not wires:
                continue
            left = Part.makeCompound(wires).BoundBox.XMin
            if letter not in self.made:
                face = Part.Face(wires[0]) if len(wires) == 1 else Part.makeFace(wires, "Part::FaceMakerBullseye")
                self.made[letter] = (face, left)
            face, start = self.made[letter]
            face = face.copy()
            face.translate(FreeCAD.Vector(left - start, 0, 0))
            faces.append(face)
        shape = Part.makeCompound(faces)
        shape.translate(FreeCAD.Vector(-shape.BoundBox.XMax, -self.middle, 0))
        turn = FreeCAD.Placement(FreeCAD.Vector(*place), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), math.degrees(heading)))
        shape.Placement = turn.multiply(shape.Placement)
        return shape


def station_list(road, v):
    """[(始点からの距離, 測点の名前), ...]。距離は図面の単位"""
    metre = 1000.0 * v["scale"]
    places = RoadGeometry.station_places(road["route"].length, road["closed"], v["pitch"] * metre,
                                         v["first"] * metre, v["ends"])
    return [(s, RoadGeometry.station_name(s / metre + v["first"], v["style"], v["unit"])) for s in places]


def build_marks(road, v):
    """横断面の線と、その左横の測点。戻り値: ([(名前, 表示名, 形, 色), ...], [測点の一覧の文字, ...])"""
    if not (v["cross"] or v["label"]):
        return [], []
    k = v["scale"]
    stations = station_list(road, v)
    nodes = road["again"]([s for s, _ in stations]).nodes
    lines, names, table = [], [], []
    letters = Letters(v["text"] * k) if v["label"] else None
    for s, name in stations:
        node = min(nodes, key=lambda n: abs(n[2] - s))
        points = [(x, y, z + LIFT * k) for x, y, z in RoadGeometry.cross_line(node, v["over"] * k if v["cross"] else 0.0)]
        if v["cross"]:
            lines.append(Part.makePolygon([FreeCAD.Vector(*p) for p in points]))
        if letters:
            size = math.hypot(*node[1])
            out = (node[1][0] / size, node[1][1] / size)                 # 左向き
            gap = v["text"] * k * 0.4
            x, y, z = points[0]
            names.append(letters.write(name, (x + out[0] * gap, y + out[1] * gap, z), math.atan2(-out[1], -out[0])))
        metre = 1000.0 * k
        x, y, z = node[0]
        table.append(f"{name}: X={x / metre:.3f}, Y={y / metre:.3f}, Z={z / metre:.3f} m")
    parts = []
    if lines:
        parts.append(("CrossLines", _t("横断面の線", "Cross-section lines"), Part.makeCompound(lines), MARK))
    if names:
        parts.append(("Stations", _t("測点", "Station numbers"), Part.makeCompound(names), MARK))
    return parts, table


# ---------------------------------------------------------------- 画面
class PathRoadDialog(TranslatedDialog):
    def __init__(self, edges, parent=None):
        super(PathRoadDialog, self).__init__(parent)
        self.edges = edges
        self.roads = []
        self.profiles = saved_profiles()
        self.setWindowTitle(_t("線に沿って道路を作成", "Road Along a Line"))
        self.resize(540, 640)
        layout = QtWidgets.QVBoxLayout(self)
        self.lbl_line = QtWidgets.QLabel()
        self.lbl_line.setWordWrap(True)
        layout.addWidget(self.lbl_line)
        tabs = QtWidgets.QTabWidget()
        layout.addWidget(tabs)
        form = None

        def _page(text):
            nonlocal form
            page = QtWidgets.QWidget()
            form = QtWidgets.QFormLayout(page)
            tabs.addTab(page, text)

        def _title(text):
            form.addRow(QtWidgets.QLabel(f"<b>{text}</b>"))

        def _spin(label, value, low, high, step, suffix, decimals=0):
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(decimals)
            spin.setRange(low, high)
            spin.setSingleStep(step)
            spin.setValue(value)
            spin.setSuffix(suffix)
            spin.valueChanged.connect(self._later)
            form.addRow(label, spin)
            return spin

        def _combo(label, items):
            box = QtWidgets.QComboBox()
            box.addItems(items)
            box.currentIndexChanged.connect(self._later)
            form.addRow(label, box)
            return box

        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.refresh)

        _page(_t("線と高さ", "Line and height"))
        _title(_t("線の読み方", "Line"))
        self.combo_scale = _combo(_t("図面の単位:", "Drawing unit:"), [
            _t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"),
            _t("1 = 1 m（m単位の図面をそのまま読み込んだ線）", "1 = 1 m (drawing made in meters)"),
        ])
        self.combo_align = _combo(_t("線の位置:", "The line is:"), [
            _t("道路の中心", "Center of the road"),
            _t("道路の左端（進む方向に向かって）", "Left edge (facing forward)"),
            _t("道路の右端（進む方向に向かって）", "Right edge (facing forward)"),
        ])
        self.chk_reverse = QtWidgets.QCheckBox(_t("進む方向を逆にする", "Reverse the direction"))
        self.chk_reverse.toggled.connect(self._later)
        form.addRow("", self.chk_reverse)
        self.spin_tolerance = _spin(_t("つなぐすき間（これ以下ならつなぐ）:", "Join gaps up to:"),
                                    10, 1, 1000, 10, " mm")

        _title(_t("高さ", "Height"))
        self.combo_height = _combo(_t("高さの決め方:", "Height:"), [
            _t("線の高さに合わせる", "Follow the line"), _t("始点から一定の勾配", "Constant grade from the start"),
        ] + [_t(f"縦断計画を使う: {name}", f"Use the profile: {name}") for name, _p in self.profiles])
        if self.profiles:                       # 計画を作ってあるなら、一番新しい物を使う
            self.combo_height.setCurrentIndex(1 + len(self.profiles))
        self.spin_grade = _spin(_t("縦断勾配（上りが＋）:", "Grade (+ is up):"), 0.0, -30, 30, 0.5, " %", 2)
        self.spin_base = _spin(_t("高さの調整:", "Height offset:"), 0, -1e6, 1e6, 100, " mm")

        _page(_t("断面と白線", "Section and marking"))
        _title(_t("道路の断面", "Cross section"))
        self.spin_width = _spin(_t("道路幅:", "Road width:"), 6000, 500, 100000, 500, " mm")
        self.spin_pave = _spin(_t("舗装の厚み:", "Pavement:"), 100, 0, 2000, 10, " mm")
        self.spin_upper = _spin(_t("上層路盤の厚み:", "Upper base:"), 150, 0, 5000, 10, " mm")
        self.spin_lower = _spin(_t("下層路盤の厚み:", "Lower base:"), 300, 0, 5000, 10, " mm")
        self.combo_fall = _combo(_t("横断勾配:", "Cross fall:"), [
            _t("中央が高い（両側へ）", "Crown (both sides)"), _t("左へ下がる", "Down to the left"),
            _t("右へ下がる", "Down to the right"), _t("なし", "None"),
        ])
        self.spin_fall = _spin(_t("横断勾配の大きさ:", "Cross fall rate:"), 2.0, 0, 10, 0.5, " %", 1)

        _title(_t("白線", "Road marking"))
        self.combo_center = _combo(_t("中央線:", "Center line:"), [
            _t("破線（5 m ごと）", "Dashed (every 5 m)"), _t("実線", "Solid"), _t("なし", "None"),
        ])
        self.chk_edge = QtWidgets.QCheckBox(_t("両側の外側線も引く", "Draw both edge lines"))
        self.chk_edge.setChecked(True)
        self.chk_edge.toggled.connect(self._later)
        form.addRow("", self.chk_edge)
        self.spin_shoulder = _spin(_t("外側線から端まで（路肩）:", "Shoulder:"), 500, 0, 5000, 50, " mm")

        _page(_t("曲線部", "Curves"))
        self.speeds = [0] + sorted(SPEEDS, reverse=True)
        self.combo_speed = _combo(_t("設計速度（標準値を入れる）:", "Design speed (fills standard values):"),
                                  [_t("使わない", "Not used")] + [f"{s} km/h" for s in self.speeds[1:]])
        self.combo_speed.currentIndexChanged.connect(self.on_speed)
        self.spin_radius = _spin(_t("折れ点の曲線半径（0で折れたまま）:", "Corner radius (0 = sharp):"),
                                 15.0, 0, 5000, 5, " m", 1)
        self.combo_spiral = _combo(_t("緩和曲線（クロソイド）:", "Transition (clothoid):"), [
            _t("なし（円弧だけ）", "None (arc only)"), _t("長さ L で決める", "By length L"),
            _t("パラメータ A で決める", "By parameter A"),
        ])
        self.spin_spiral = _spin(_t("L または A:", "L or A:"), 35.0, 1, 2000, 5, " m", 1)
        self.spin_tilt = _spin(_t("曲線部の片勾配（0で付けない）:", "Superelevation (0 = none):"),
                               0.0, 0, 12, 1, " %", 1)
        self.spin_tilt_radius = _spin(_t("片勾配を付ける半径（これ以下）:", "Apply up to this radius:"),
                                      1000, 1, 10000, 100, " m")
        self.combo_widen = _combo(_t("拡幅:", "Widening:"), [
            _t("なし", "None"), _t("車の内輪差から計算", "From vehicle off-tracking"), _t("数値で決める", "Enter a value"),
        ])
        self.spin_widen = _spin(_t("1車線あたりの拡幅量:", "Widening per lane:"), 500, 0, 3000, 50, " mm")
        self.spin_lanes = _spin(_t("車線の数:", "Number of lanes:"), 2, 1, 8, 1, "")
        self.combo_widen_side = _combo(_t("広げる側:", "Widen on:"), [
            _t("曲線の内側", "Inside of the curve"), _t("両側に半分ずつ", "Half on each side")])
        self.spin_run = _spin(_t("最低のすりつけ長:", "Minimum development length:"), 25.0, 1, 500, 5, " m", 1)
        note = QtWidgets.QLabel(_t(
            "片勾配と拡幅は、緩和曲線の中で少しずつ変えます。緩和曲線が「最低のすりつけ長」より短いときや、"
            "ないときは、その前後の直線も使います。<br>"
            "緩和曲線は折れ点に入れる曲線だけに付きます（はじめから曲線で描いた線には付きません）。",
            "Superelevation and widening are developed along the clothoid. If the clothoid is missing or shorter "
            "than the minimum length, the straight before and after the curve is used as well.<br>"
            "Clothoids are added only to rounded corners, not to lines drawn as curves."))
        note.setWordWrap(True)
        form.addRow(note)

        _page(_t("横断線と測点", "Stations"))
        _title(_t("横断面の線", "Cross-section lines"))
        self.chk_cross = QtWidgets.QCheckBox(_t("路面に横断面の線を入れる", "Draw cross-section lines on the road"))
        self.chk_cross.setChecked(True)
        self.chk_cross.toggled.connect(self._later)
        form.addRow("", self.chk_cross)
        self.spin_pitch = _spin(_t("入れる間隔:", "Interval:"), 20.0, 0.5, 1000, 5, " m", 2)
        self.chk_ends = QtWidgets.QCheckBox(_t("始点と終点にも入れる", "Also at the start and the end"))
        self.chk_ends.setChecked(True)
        self.chk_ends.toggled.connect(self._later)
        form.addRow("", self.chk_ends)
        self.spin_over = _spin(_t("路面の外へ伸ばす長さ:", "Extend beyond the road:"), 500, 0, 20000, 100, " mm")
        _title(_t("測点（ステーションナンバー）", "Station numbers"))
        self.chk_label = QtWidgets.QCheckBox(_t("線の左横に測点を入れる（進む方向に向かって左）",
                                                "Write the station to the left of each line (facing forward)"))
        self.chk_label.setChecked(True)
        self.chk_label.toggled.connect(self._later)
        form.addRow("", self.chk_label)
        self.combo_style = _combo(_t("書き方:", "Format:"), ["No.1+5.5", "0+025.5"])
        self.combo_style.setCurrentIndex(1 if get_language() == "English" else 0)
        self.spin_unit = _spin(_t("No. が1つ進む長さ:", "Length of one No.:"), 20.0, 1, 1000, 10, " m", 1)
        self.spin_first = _spin(_t("始点の測点（始点からの追加距離）:", "Station of the start point:"),
                                0.0, 0, 1000000, 20, " m", 2)
        self.spin_text = _spin(_t("文字の高さ:", "Text height:"), 1000, 50, 20000, 100, " mm")
        self.lbl_station = QtWidgets.QLabel()
        self.lbl_station.setWordWrap(True)
        form.addRow(self.lbl_station)

        self.lbl_curves = QtWidgets.QLabel()
        self.lbl_curves.setWordWrap(True)
        layout.addWidget(self.lbl_curves)
        self.lbl_check = QtWidgets.QLabel()
        self.lbl_check.setWordWrap(True)
        layout.addWidget(self.lbl_check)
        layout.addStretch(1)
        buttons = QtWidgets.QHBoxLayout()
        self.btn_ok = QtWidgets.QPushButton(_t("道路を作る", "Create road"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        buttons.addWidget(self.btn_ok, 2)
        buttons.addWidget(btn_cancel, 1)
        layout.addLayout(buttons)
        self.refresh()

    def _later(self, *_args):
        self.timer.start()

    def on_speed(self, *_args):
        """設計速度に合わせて、道路構造令の標準の値を入れる"""
        speed = self.speeds[self.combo_speed.currentIndex()]
        if speed:
            radius, length = SPEEDS[speed]
            self.spin_radius.setValue(max(self.spin_radius.value(), radius))
            self.combo_spiral.setCurrentIndex(1)
            self.spin_spiral.setValue(length)
            self.spin_run.setValue(length)

    def get_values(self):
        return {
            "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0,
            "align": ("center", "left", "right")[self.combo_align.currentIndex()],
            "reverse": self.chk_reverse.isChecked(),
            "radius": self.spin_radius.value() * 1000.0,
            "tolerance": self.spin_tolerance.value(),
            "width": self.spin_width.value(),
            "pave": self.spin_pave.value(), "upper": self.spin_upper.value(), "lower": self.spin_lower.value(),
            "fall_kind": ("both", "left", "right", "none")[self.combo_fall.currentIndex()],
            "fall": self.spin_fall.value(),
            "height": ("line", "grade", "plan")[min(self.combo_height.currentIndex(), 2)],
            "plan": self.profiles[self.combo_height.currentIndex() - 2][1] if self.combo_height.currentIndex() > 1 else None,
            "grade": self.spin_grade.value(), "base": self.spin_base.value(),
            "speed": self.speeds[self.combo_speed.currentIndex()],
            "spiral_kind": ("none", "length", "a")[self.combo_spiral.currentIndex()],
            "spiral": self.spin_spiral.value() * 1000.0,
            "tilt": self.spin_tilt.value(), "tilt_radius": self.spin_tilt_radius.value() * 1000.0,
            "run": self.spin_run.value() * 1000.0,
            "widen_kind": ("none", "auto", "value")[self.combo_widen.currentIndex()],
            "widen": self.spin_widen.value(), "lanes": int(self.spin_lanes.value()),
            "widen_both": self.combo_widen_side.currentIndex() == 1,
            "center_line": ("dash", "solid", "none")[self.combo_center.currentIndex()],
            "edge_line": self.chk_edge.isChecked(), "shoulder": self.spin_shoulder.value(),
            "cross": self.chk_cross.isChecked(), "pitch": self.spin_pitch.value(), "ends": self.chk_ends.isChecked(),
            "over": self.spin_over.value(), "label": self.chk_label.isChecked(),
            "style": ("no", "km")[self.combo_style.currentIndex()], "unit": self.spin_unit.value(),
            "first": self.spin_first.value(), "text": self.spin_text.value(),
        }

    def refresh(self):
        """設定を変えるたびに、線のつながりと曲がりのきつさを調べ直す"""
        v = self.get_values()
        self.spin_grade.setEnabled(v["height"] == "grade")
        self.spin_fall.setEnabled(v["fall_kind"] != "none")
        self.spin_shoulder.setEnabled(v["edge_line"])
        self.combo_spiral.setEnabled(v["radius"] > 0)
        self.spin_spiral.setEnabled(v["radius"] > 0 and v["spiral_kind"] != "none")
        self.spin_tilt_radius.setEnabled(v["tilt"] > 0)
        self.spin_widen.setEnabled(v["widen_kind"] == "value")
        self.spin_lanes.setEnabled(v["widen_kind"] != "none")
        self.combo_widen_side.setEnabled(v["widen_kind"] != "none")
        self.spin_run.setEnabled(v["tilt"] > 0 or v["widen_kind"] != "none")
        marked = v["cross"] or v["label"]
        self.spin_pitch.setEnabled(marked)
        self.chk_ends.setEnabled(marked)
        self.spin_over.setEnabled(v["cross"])
        self.combo_style.setEnabled(v["label"])
        self.spin_unit.setEnabled(v["label"] and v["style"] == "no")
        self.spin_first.setEnabled(marked or v["height"] == "plan")
        self.spin_text.setEnabled(v["label"])
        try:
            self.roads = plan_roads(self.edges, v)
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakePathRoad: {e}\n")
            self.roads = []
        total = sum(r["length"] for r in self.roads) / 1000.0
        loops = sum(r["closed"] for r in self.roads)
        text = _t(f"選んだ線: {len(self.edges)} 本 → <b>道路 {len(self.roads)} 本・合計 {total:,.2f} m</b>",
                  f"Selected: {len(self.edges)} lines → <b>{len(self.roads)} road(s), {total:,.2f} m in total</b>")
        if loops:
            text += _t(f"（うち一周する道路 {loops} 本）", f" ({loops} closed loop(s))")
        self.lbl_line.setText(text)

        lines = [t for r in self.roads for t in r["bends"]]
        more = len(lines) - 5
        self.lbl_curves.setText("<br>".join(lines[:5] + ([_t(f"ほか {more} か所", f"and {more} more")] if more > 0 else [])))

        errors, notes = [], []
        shown = []
        for i, road in enumerate(self.roads if marked else []):
            if road["length"] / 1000.0 / v["pitch"] > MAX_STATIONS:
                errors.append(_t(f"道路{i + 1}: 横断面の線が {MAX_STATIONS:,} 本を超えます。間隔を広げてください。",
                                 f"Road {i + 1}: more than {MAX_STATIONS:,} cross-section lines. Use a larger interval."))
                continue
            names = [n for _, n in station_list(road, v)]
            if names:
                shown.append(_t(f"道路{i + 1}: {len(names)} か所（{names[0]} ～ {names[-1]}）",
                                f"Road {i + 1}: {len(names)} place(s), {names[0]} to {names[-1]}"))
        more = len(shown) - 4
        self.lbl_station.setText("<br>".join(shown[:4] + ([_t(f"ほか {more} 本", f"and {more} more")] if more > 0 else [])))
        if not self.roads:
            errors.append(_t("道路にできる線がありません。", "No usable line was found."))
        elif not (v["pave"] or v["upper"] or v["lower"]):
            errors.append(_t("厚みを1つ以上入れてください。", "Enter at least one layer thickness."))
        if self.roads and total * 1000 < v["width"]:
            notes.append(_t("線の長さが道路幅より短くなっています。「図面の単位」が合っているか確かめてください。",
                            "The line is shorter than the road width. Check \"Drawing unit\"."))
        for i, road in enumerate(self.roads):
            if road["tight"]:
                where = "、".join(f"{s / 1000:,.1f} m" for s in road["tight"][:3])
                errors.append(_t(
                    f"道路{i + 1}: 始点から {where} 付近の曲がりがきつく、道路の内側が裏返ります。"
                    "折れ点の曲線半径を大きくするか、道路幅を狭くするか、線をゆるやかにしてください。",
                    f"Road {i + 1}: the bend near {where} from the start is too tight for this width. "
                    "Use a larger corner radius, a narrower road, or a gentler line."))
            if road["limited"]:
                notes.append(_t(f"道路{i + 1}: 線が短く、{road['limited']} か所で曲線を小さくします（クロソイドも同じ割合）。",
                                f"Road {i + 1}: the curve is made smaller at {road['limited']} place(s), including the clothoid."))
            small = min(road["radii"] or [math.inf])
            if v["speed"] and small < SPEEDS[v["speed"]][0] * 0.99:
                notes.append(_t(
                    f"道路{i + 1}: 半径 {small:,.0f} m は、{v['speed']} km/h の標準の下限 {SPEEDS[v['speed']][0]} m より小さいです。",
                    f"Road {i + 1}: radius {small:,.0f} m is below the {SPEEDS[v['speed']][0]} m standard for {v['speed']} km/h."))
            if v["height"] == "plan":
                plan, start, end = v["plan"], v["first"], v["first"] + road["length"] / 1000.0
                if start < plan.s[0] - 0.01 or end > plan.s[-1] + 0.01:
                    a, b = (RoadGeometry.station_name(s, v["style"], v["unit"]) for s in (plan.s[0], plan.s[-1]))
                    notes.append(_t(f"道路{i + 1}: 縦断計画は {a} ～ {b} です。その外は、端の勾配のまま延ばします。",
                                    f"Road {i + 1}: the profile covers {a} to {b}. Beyond that, the end grade continues."))
                if road["closed"] and abs(plan.height(start) - plan.height(end)) > 0.001:
                    errors.append(_t(f"道路{i + 1}: 一周する道路なのに、始点と終点の高さが {abs(plan.height(start) - plan.height(end)):,.3f} m 違います。",
                                     f"Road {i + 1}: a closed loop needs the same height at both ends ({abs(plan.height(start) - plan.height(end)):,.3f} m apart)."))
            if road["closed"] and v["height"] == "grade" and v["grade"]:
                notes.append(_t(f"道路{i + 1}: 一周する道路なので、縦断勾配は 0 にします。",
                                f"Road {i + 1}: the grade is set to 0 because the road is a closed loop."))
        if v["tilt"] > 10:
            notes.append(_t("片勾配が 10% を超えています。道路構造令の最大値は 6〜10% です（道路の種類と地域による）。",
                            "Superelevation is above 10%. The Japanese standard allows 6 to 10% at most."))
        if 0 < v["tilt"] < v["fall"] and v["fall_kind"] != "none":
            notes.append(_t("片勾配が横断勾配より小さくなっています。", "Superelevation is smaller than the normal cross fall."))
        self.lbl_check.setText("<br>".join([f"<span style='color:#c62828;'>{e}</span>" for e in errors[:4]] + notes[:4]))
        self.btn_ok.setEnabled(not errors)

    def accept(self):
        self.timer.stop()
        self.refresh()                  # 入力した直後に押されても、最新の値で調べる
        if self.btn_ok.isEnabled():
            super(PathRoadDialog, self).accept()


# ---------------------------------------------------------------- コマンド
class Tool_MakePathRoad:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "path_road.png").replace("\\", "/"),
            "MenuText": "線に沿って道路を作成",
            "ToolTip": "ドラフトで描いた線や、読み込んだDXFなどの線を選んで、その線に沿った道路を作ります",
        }

    def create(self, roads, v):
        doc = FreeCAD.ActiveDocument
        results = []
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("線に沿って道路を作成", "Road Along a Line"),
                          initial_text=_t("線に沿って断面を並べています...", "Placing the cross sections..."))
                with undo_step(doc, "CreatePathRoad"):
                    for i, road in enumerate(roads):
                        bar.update(5 + 85 * i // len(roads),
                                   _t(f"道路 {i + 1} / {len(roads)} を作っています...",
                                      f"Building road {i + 1} / {len(roads)}..."))
                        parts, amounts = build_road(road, v)
                        marks, table = build_marks(road, v)
                        self._place(doc, i, parts + marks, amounts, road, table)
                        results.append(amounts)
                    bar.update(95, _t("画面を更新しています...", "Updating the view..."))
                    doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakePathRoad: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"道路を作れませんでした。\n{e}", f"The road could not be created.\n{e}"))
            return None
        return results

    @staticmethod
    def _place(doc, index, parts, amounts, road, table=()):
        box = doc.addObject("App::Part", "PathRoad")
        box.Label = _t(f"道路_{index + 1}（{amounts['length']:,.1f} m）", f"Road_{index + 1} ({amounts['length']:,.1f} m)")
        for key, name in (("length", "RoadLength_m"), ("area", "SurfaceArea_m2"), ("pave", "Pavement_m3"),
                          ("upper", "UpperBase_m3"), ("lower", "LowerBase_m3")):
            if key in amounts:
                box.addProperty("App::PropertyFloat", name, "Quantities")
                setattr(box, name, round(amounts[key], 3))
        if road["bends"]:
            box.addProperty("App::PropertyStringList", "Curves", "Alignment")
            box.Curves = road["bends"]
        if table:
            box.addProperty("App::PropertyStringList", "Stations", "Alignment")
            box.Stations = list(table)
        for name, label, shape, color in parts:
            obj = doc.addObject("Part::Feature", f"PathRoad_{name}")
            obj.Shape = shape
            obj.Label = label
            view = getattr(obj, "ViewObject", None)
            if view is not None:
                view.ShapeColor = color
                if name == "CrossLines":        # 線だけの形なので、線の色と太さで見せる
                    view.LineColor = color
                    view.LineWidth = 3
                else:
                    view.DisplayMode = "Shaded"
            box.addObject(obj)

    def Activated(self):
        edges = selected_edges() if FreeCAD.ActiveDocument else []
        if not edges:
            QtWidgets.QMessageBox.information(None, _t("線を選んでください", "Select a line"), _t(
                "道路にしたい線を選んでから、もう一度押してください。\n\n"
                "使える線:\n"
                "・ドラフトの線、連続線、円弧、スプライン\n"
                "・スケッチの線\n"
                "・読み込んだDXFなどの線（レイヤーやグループごと選べます）\n\n"
                "ばらばらの線も、端どうしがつながっていれば1本の道路になります。",
                "Select the line for the road, then run this tool again.\n\n"
                "You can use:\n"
                "- Draft lines, wires, arcs and splines\n"
                "- Sketch lines\n"
                "- Lines imported from DXF and other files (a whole layer or group is fine)\n\n"
                "Separate lines become one road when their ends meet."))
            return
        dlg = PathRoadDialog(edges, parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        results = self.create(dlg.roads, dlg.get_values())
        if not results:
            return
        gui_doc = FreeCADGui.ActiveDocument
        if gui_doc is not None and hasattr(gui_doc.ActiveView, "fitAll"):
            gui_doc.ActiveView.fitAll()

        def _sum(key):
            return sum(r.get(key, 0.0) for r in results)

        QtWidgets.QMessageBox.information(None, _t("道路ができました", "Road created"), _t(
            f"道路 {len(results)} 本\n\n"
            f"延長: {_sum('length'):,.2f} m\n舗装の面積: {_sum('area'):,.1f} m²\n"
            f"舗装: {_sum('pave'):,.2f} m³\n上層路盤: {_sum('upper'):,.2f} m³\n下層路盤: {_sum('lower'):,.2f} m³\n\n"
            "数量と測点の座標は、モデル一覧の「道路」のプロパティにも残ります。\n"
            "「横断面の線」と「測点」は、モデル一覧の目のマークで、いつでも表示・非表示を切り替えられます。\n"
            "※長さと面積は真上から見た値です。拡幅した分も入っています。交差点の重なりは差し引いていません。",
            f"{len(results)} road(s)\n\n"
            f"Length: {_sum('length'):,.2f} m\nSurface area: {_sum('area'):,.1f} m²\n"
            f"Pavement: {_sum('pave'):,.2f} m³\nUpper base: {_sum('upper'):,.2f} m³\n"
            f"Lower base: {_sum('lower'):,.2f} m³\n\n"
            "The quantities and station coordinates are also stored in the properties of each road.\n"
            "Use the eye icon in the model tree to show or hide the cross-section lines and station numbers.\n"
            "Length and area are measured in plan view and include the widening. Overlaps at junctions are not deducted."))


FreeCADGui.addCommand("Construction_MakePathRoad", Tool_MakePathRoad())

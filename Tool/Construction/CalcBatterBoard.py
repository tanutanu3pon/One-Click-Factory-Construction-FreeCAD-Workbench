# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/CalcBatterBoard.py
"""道路の中心線・計画高・現況高から、丁張りの位置と高さを計算し、杭と貫板を3Dで立てて、現場用の表をExcelに出す"""
import datetime
import math
import os

import FreeCAD
import FreeCADGui
import numpy as np
import Part

import Core.BatterBoard as Batter
import Core.Progress as Progress
import Core.RoadGeometry as RoadGeometry
import Core.RoadProfile as RoadProfile
import Core.SheetFile as SheetFile
import Core.SimaFile as SimaFile
import Core.Survey as Survey
import Core.SurveyGuide as SurveyGuide
import Tool.Construction.MakeExcelSurface as Excel
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.PackageInstaller import ensure_packages
from Core.PointSnap import world_shape
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.TextShape import Writer
from Core.Undo import undo_step
from Tool.Construction.MakePathRoad import edge_points, saved_profiles, selected_edges

PICTURE = (640, 300)
NAME, PLAN, MIDDLE, LEFT, RIGHT, SAY_L, SAY_R = range(7)
MAX_ROWS = 1000
STAKE, BOARD, SLANT = (0.76, 0.58, 0.38), (0.93, 0.80, 0.58), (0.85, 0.35, 0.20)
TOP_LINE, FOOT_LINE = (0.85, 0.15, 0.12), (0.10, 0.40, 0.80)


def kind_name(kind):
    return {"cut": _t("切土", "Cut"), "fill": _t("盛土", "Fill"), "flat": _t("すりつけ", "Level")}[kind]


def edge_name(kind):
    return {"cut": _t("法肩", "slope top"), "fill": _t("法尻", "slope toe"), "flat": _t("路肩", "shoulder")}[kind]


def guide():
    """読み込む表の書き方"""
    return (
        _t("測点ごとの高さの書き方", "How to Write the Heights"),
        [(_t("測点", "Station"), "word", _t("必ず入れます", "Required")), (_t("計画高 m", "Planned height (m)"), "metre", _t("空でもよい", "Optional")),
         (_t("現況 中心 m", "Ground, center (m)"), "metre", _t("空でもよい", "Optional")), (_t("現況 左 m", "Ground, left (m)"), "metre", _t("空なら中心と同じ", "Empty = center")),
         (_t("現況 右 m", "Ground, right (m)"), "metre", _t("空なら中心と同じ", "Empty = center"))],
        [("No.0", "10.000", "11.200", "12.000", "10.500"), ("No.1", "10.400", "10.900", "11.500", "10.100"), ("No.2", "10.800", "9.800", "10.200", "9.300")],
        [_t("A列の1行目から、この順に並べます。1行目に見出しがあっても読めます。", "Start at cell A1 and keep this column order. A header row is fine."),
         _t("測点は No.3+5.5 のほか、始まりからの距離 65.5（m）でも書けます。表にない測点は、前後の高さからまっすぐ補います。", "Stations can be No.3+5.5 or a distance such as 65.5 (m). Missing stations are interpolated."),
         _t("左と右は、進む方向に向かっての左右です。測った横の距離は、画面の「左右の現況を測った、中心からの距離」に入れます。", "Left and right are seen in the direction of travel. Enter the offset of these readings in the dialog.")],
        _t("丁張りの高さ.xlsx", "batter_board_heights.xlsx"))


# ---------------------------------------------------------------- 図面から
def centers_of(edges, scale, reverse):
    """選んだ線から中心線を作る: [Center, ...]（m）"""
    lines = [[tuple(c / scale for c in p) for p in edge_points(e, 0.005 * scale)] for e in edges]
    out = []
    for points, marks, closed in RoadGeometry.join_edges(lines, 0.01):
        if reverse:
            points, marks = RoadGeometry.reverse_path(points, marks)
        out.append(Batter.Center(list(points), list(marks), closed))
    return sorted(out, key=lambda c: -c.length)


def terrains():
    """地形に使えそうな物: [物, ...]。メッシュが先"""
    meshes, shapes = [], []
    for obj in FreeCAD.ActiveDocument.Objects if FreeCAD.ActiveDocument else []:
        mesh = getattr(obj, "Mesh", None)
        if mesh is not None and hasattr(mesh, "Topology") and mesh.CountFacets > 0:
            meshes.append(obj)
            continue
        shape = getattr(obj, "Shape", None)
        if shape is not None and not shape.isNull() and not getattr(obj, "Group", None) and shape.Faces and shape.BoundBox.XLength * shape.BoundBox.YLength > 0 \
                and not obj.Name.startswith(("Batter", "Sign", "Site", "Shoring", "Scaffold", "Sandbag", "Survey", "MeasureArea", "Tunnel")):
            shapes.append(obj)
    return meshes + sorted(shapes, key=lambda o: -o.Shape.BoundBox.XLength * o.Shape.BoundBox.YLength)[:30]


def triangles_of(obj, scale):
    """地形の三角形（m）"""
    mesh = getattr(obj, "Mesh", None)
    if mesh is not None and hasattr(mesh, "Topology"):
        points, faces = mesh.Topology
    else:
        points, faces = world_shape(obj).tessellate(0.02 * scale)
    points = np.array([(p.x, p.y, p.z) for p in points], dtype=float) / scale
    return points[np.array(faces, dtype=int)]


# ---------------------------------------------------------------- 計算の結果
class Result:
    """全部の測点の結果。rows = [{"s", "name", "plan", "middle", "sides", "area", "ground"}, ...]"""
    def __init__(self, center, rows, v):
        self.center, self.rows, self.v = center, rows, v
        self.cut, self.fill = Batter.volumes([(r["s"], r["area"]) for r in rows])
        self.lost = [r["name"] for r in rows if any(s.get("lost") for s in r["sides"])]
        self.stakes = []                                # [(測点の行, 片側の結果, [(名前, x, y, 地盤高, 杭の頭), ...], 印の座標), ...]
        for r in rows:
            for s in r["sides"]:
                if s.get("lost"):
                    continue
                side = _t("左", "L") if s["side"] > 0 else _t("右", "R")
                spots = []
                for n, (away, z) in enumerate(s["stakes"], 1):
                    x, y = Batter.place(center, r["s"], away, s["side"])
                    spots.append((f"{r['name']}{side}{n}", x, y, z, s["board"] + 0.10))
                self.stakes.append((r, s, spots, Batter.place(center, r["s"], s["mark"], s["side"])))


def note_of(s):
    """丁張りの板に書く言葉"""
    up = lambda z: f"{abs(z):.3f} m {_t('上がり', 'up') if z > 1e-9 else _t('下がり', 'down') if z < -1e-9 else ''}".strip()
    if s["kind"] == "flat":
        return _t(f"貫板は路肩の計画から {up(s['rise'])}", f"Board {up(s['rise'])} from the planned shoulder")
    return _t(f"{kind_name(s['kind'])} 1:{s['ratio']:g}　{edge_name(s['kind'])}まで {up(-s['to_edge'])}、路肩の計画まで {up(-s['rise'])}　SL={s['slant']:.2f} m",
              f"{kind_name(s['kind'])} 1:{s['ratio']:g}, {edge_name(s['kind'])} {up(-s['to_edge'])}, planned shoulder {up(-s['rise'])}, SL={s['slant']:.2f} m")


def sheets_of(result, facts):
    today = _t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}")
    head = [_t("測点", "Station"), _t("左右", "Side"), _t("種類", "Kind"), _t("杭", "Stake"), _t("中心から m", "Offset, m"), _t("X（北） m", "N, m"), _t("Y（東） m", "E, m"),
            _t("地盤高 m", "Ground, m"), _t("水平貫の上端の高さ m", "Board top height, m"), _t("地盤から貫まで m", "Ground to board, m"), _t("印の位置（中心から） m", "Mark offset, m"),
            _t("内側の杭から印まで m", "Inner stake to mark, m"), _t("板に書く言葉", "Text for the board"), _t("済", "Done")]
    rows = [[(_t("丁張り一覧表", "Batter Board Schedule"), "title")], [(f"{today}　{_t('現場名:', 'Site:')}", "note")],
            [(_t("内側の杭から印まで: プラスは中心の側へ、マイナスは外の側へ測ります。左右は、進む方向に向かっての向きです。", "Inner stake to mark: plus is toward the center line, minus is outward. Sides are seen in the direction of travel."), "note")],
            [(h, "head") for h in head]]
    for r, s, spots, _mark in result.stakes:
        for n, (name, x, y, z, _top) in enumerate(spots):
            first = n == 0
            rows.append([(r["name"], "cell"), (_t("左", "Left") if s["side"] > 0 else _t("右", "Right"), "center"), (kind_name(s["kind"]), "center"), (_t("内", "inner") if first else _t("外", "outer"), "center"),
                         (round(s["stakes"][n][0], 3), "metre"), (round(y, 3), "metre"), (round(x, 3), "metre"), (round(z, 3), "metre"), (round(s["board"], 3), "strong"), (round(s["board"] - z, 3), "metre"),
                         (round(s["mark"], 3) if first else "", "metre"), (round(s["stakes"][0][0] - s["mark"], 3) if first else "", "strong"), (note_of(s) if first else "", "cell"), ("□", "center")])
    out = [SheetFile.Sheet(_t("丁張り一覧", "Batter boards"), [13, 7, 9, 7, 12, 15, 15, 12, 15, 15, 18, 18, 64, 6], rows, 4)]
    head = [_t("測点", "Station"), _t("距離 m", "Distance, m"), _t("計画高 m", "Planned, m"), _t("現況高 m", "Ground, m"), _t("差（現況 − 計画） m", "Difference, m"),
            _t("左の種類", "Left"), _t("左の端（中心から） m", "Left edge offset, m"), _t("左の端の高さ m", "Left edge height, m"), _t("左の法長 m", "Left slope length, m"),
            _t("右の種類", "Right"), _t("右の端（中心から） m", "Right edge offset, m"), _t("右の端の高さ m", "Right edge height, m"), _t("右の法長 m", "Right slope length, m"), _t("切土 m²", "Cut, m²"), _t("盛土 m²", "Fill, m²")]
    rows = [[(_t("横断の一覧と土量のめやす", "Cross Sections and Approximate Volumes"), "title")], [(today, "note")], [], [(h, "head") for h in head]]
    for r in result.rows:
        line = [(r["name"], "cell"), (round(r["s"], 3), "metre"), (round(r["plan"], 3), "metre"), (round(r["middle"], 3), "metre"), (round(r["middle"] - r["plan"], 3), "metre")]
        for s in r["sides"]:
            if s.get("lost"):
                line += [(_t("計算できません", "Not found"), "cell"), ("", "cell"), ("", "cell"), ("", "cell")]
            else:
                line += [(f"{kind_name(s['kind'])}（{edge_name(s['kind'])}）", "center"), (round(s["edge"], 3), "metre"), (round(s["edge_z"], 3), "metre"), (round(s["slant"], 3), "metre")]
        line += [(round(a, 2), "metre") for a in r["area"]] if r["area"] else [("", "cell"), ("", "cell")]
        rows.append(line)
    rows += [[], [(_t("土量のめやす（平均断面法）", "Volumes (average end area)"), "label"), None, None, None, None, (_t("切土 m³", "Cut, m³"), "label"), (round(result.cut, 1), "strong"), (_t("盛土 m³", "Fill, m³"), "label"), (round(result.fill, 1), "strong")]]
    out.append(SheetFile.Sheet(_t("横断の一覧", "Cross sections"), [13, 12, 12, 12, 18, 17, 18, 15, 13, 17, 18, 15, 13, 11, 11], rows, 4))
    rows = [[(_t("計算の条件", "Conditions"), "title")], []] + [[(a, "label"), (b, "cell")] for a, b in facts] + [[]]
    rows += [[(f"・{t}", "note")] for t in (
        _t("貫板の高さは、板の上端の高さです。印の位置は、その高さで法面の延長線と交わる所です。斜めの貫板も、上端を法面に合わせます。高さの差 × 法勾配で求めています。", "Heights refer to the top edge of the board. The mark is where the extended slope meets it: height difference x slope ratio. The top edge of the slope board also follows the slope."),
        _t("法肩・法尻は、法面の線と現況の線が交わる所です。現況は、測った点の間をまっすぐ結び、端から外は水平に延ばしています。", "Slope tops and toes are where the slope meets the ground. Ground is straight between readings and level beyond them."),
        _t("杭を打ったら、杭の頭の高さをレベルで測り、貫板までの下がりを決めてください。現況の高さが違っていたら、法肩・法尻も動きます。", "After driving the stakes, level the stake heads and set the boards. If the ground differs, the slope edge moves."),
        _t("折れ点の丁張りは、前後の向きの真ん中の向きに出しています。土量は、測点の間の平均断面法のめやすです。", "At corners the board follows the mean direction. Volumes are approximate."))]
    out.append(SheetFile.Sheet(_t("計算の条件", "Conditions"), [40, 60], rows, 0, False))
    return out


# ---------------------------------------------------------------- 画面
class BatterDialog(TranslatedDialog):
    def __init__(self, edges, parent=None):
        super(BatterDialog, self).__init__(parent)
        self.setWindowTitle(_t("丁張りを計算（中心線・計画高・現況高から）", "Batter Boards (Center Line, Planned and Existing Heights)"))
        self.resize(1080, 860)
        self.edges, self.result, self.busy = edges, None, True
        self.typed, self.ground, self.points = {}, None, None      # typed = {(列, 距離): 高さ}
        self.terrain_list, self.profiles = terrains(), saved_profiles()
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(300)
        self.timer.timeout.connect(self.refresh)
        whole = QtWidgets.QVBoxLayout(self)
        self.tabs = QtWidgets.QTabWidget()
        whole.addWidget(self.tabs, 1)
        form = None

        def _page(text):
            nonlocal form
            page = QtWidgets.QWidget()
            form = QtWidgets.QFormLayout(page)
            self.tabs.addTab(page, text)
            return page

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

        def _combo(label, texts):
            box = QtWidgets.QComboBox()
            box.addItems(texts)
            box.currentIndexChanged.connect(self._later)
            form.addRow(label, box)
            return box

        def _check(text, on):
            box = QtWidgets.QCheckBox(text)
            box.setChecked(on)
            box.toggled.connect(self._later)
            form.addRow("", box)
            return box

        # ---- 1. 高さ
        page = QtWidgets.QWidget()
        side = QtWidgets.QVBoxLayout(page)
        self.tabs.addTab(page, _t("① 計画高と現況高", "1. Heights"))
        form = QtWidgets.QFormLayout()
        side.addLayout(form)
        self.combo_plan = _combo(_t("計画高:", "Planned height:"), [_t("下の表に入れる", "Type in the table"), _t("選んだ線の高さを使う", "Height of the selected line")]
                                 + [_t(f"縦断計画「{name}」", f"Profile \"{name}\"") for name, _p in self.profiles])
        self.combo_ground = _combo(_t("現況高:", "Existing ground:"), [_t("下の表に入れる", "Type in the table"), _t("SIMA・CSVの点から読む", "Points from SIMA / CSV")]
                                   + [_t(f"図面の地形「{o.Label}」", f"Terrain \"{o.Label}\"") for o in self.terrain_list])
        self.spin_reach = _spin(_t("左右の現況を測った、中心からの距離:", "Offset of the left / right readings:"), 10.0, 0.5, 100.0, 1.0, " m")
        row = QtWidgets.QHBoxLayout()
        side.addLayout(row)
        for text, slot in ((_t("表をExcel・CSVから読み込む", "Import the table (Excel / CSV)"), self.load), (_t("SIMA・CSVの現況の点を読み込む", "Load ground points (SIMA / CSV)"), self.load_points)):
            button = QtWidgets.QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(slot)
            row.addWidget(button)
        self.table = QtWidgets.QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([_t("測点", "Station"), _t("計画高 m", "Planned (m)"), _t("現況 中心 m", "Ground center (m)"), _t("現況 左 m", "Ground left (m)"), _t("現況 右 m", "Ground right (m)"),
                                              _t("左の丁張り", "Left"), _t("右の丁張り", "Right")])
        self.table.itemChanged.connect(self.edited)
        self.table.itemSelectionChanged.connect(self.paint)
        side.addWidget(self.table, 1)

        # ---- 2. 測点と道路
        _page(_t("② 測点と道路の形", "2. Stations and road"))
        _title(_t("測点", "Stations"))
        self.spin_step = _spin(_t("丁張りの間隔:", "Interval:"), 20.0, 1.0, 100.0, 5.0, " m")
        self.edit_more = QtWidgets.QLineEdit()
        self.edit_more.setPlaceholderText(_t("例: No.3+5.5, 72.3", "e.g. No.3+5.5, 72.3"))
        self.edit_more.textChanged.connect(self._later)
        form.addRow(_t("足したい測点（、か , で区切る）:", "Extra stations (comma separated):"), self.edit_more)
        self.spin_first = _spin(_t("始まりの測点（始まりが No.0 でないとき）:", "Station at the start:"), 0.0, -100000.0, 100000.0, 20.0, " m")
        self.combo_style = _combo(_t("測点の書き方:", "Station style:"), ["No.3+5.5", "0+065.5"])
        self.combo_unit = _combo(_t("1つの番号の長さ:", "Length per number:"), ["20 m", "100 m", "50 m", "10 m"])
        self.chk_reverse = _check(_t("線の向きを逆にする", "Reverse the line"), False)
        self.combo_scale = _combo(_t("図面の単位:", "Drawing unit:"), ["1 = 1 mm", "1 = 1 m"])
        _title(_t("道路の形", "Road section"))
        self.spin_left = _spin(_t("中心から左の路肩まで:", "Center to left shoulder:"), 4.0, 0.0, 60.0, 0.25, " m", 3)
        self.spin_right = _spin(_t("中心から右の路肩まで:", "Center to right shoulder:"), 4.0, 0.0, 60.0, 0.25, " m", 3)
        self.combo_fall = _combo(_t("横断勾配:", "Cross slope:"), [_t("両側へ下がる", "Both sides"), _t("左へ下がる", "To the left"), _t("右へ下がる", "To the right"), _t("水平", "Level")])
        self.spin_fall = _spin(_t("横断勾配の大きさ:", "Cross slope value:"), 2.0, 0.0, 12.0, 0.5, " %", 1)
        self.spin_drop = _spin(_t("計画高から丁張りの基準の面まで下げる:", "Lower the reference below the planned height:"), 0.0, 0.0, 5.0, 0.05, " m", 3)
        form.addRow(QtWidgets.QLabel(_t("路床で丁張りをかけるときは、舗装と路盤の厚さを入れてください。", "For subgrade boards, enter the pavement and base thickness.")))

        _page(_t("③ 法面と丁張り", "3. Slopes and boards"))
        _title(_t("法面", "Slopes"))
        self.spin_cut = _spin(_t("切土の法勾配 1:n の n:", "Cut slope 1:n:"), 1.0, 0.1, 5.0, 0.1, "")
        self.spin_fill = _spin(_t("盛土の法勾配 1:n の n:", "Fill slope 1:n:"), 1.5, 0.1, 5.0, 0.1, "")
        self.spin_ditch = _spin(_t("切土のとき、路肩から法面までの幅（側溝など）:", "Cut: shoulder to slope (ditch):"), 0.5, 0.0, 10.0, 0.1, " m")
        self.chk_bench = _check(_t("小段を付ける", "Add benches"), False)
        self.spin_bench_h = _spin(_t("小段の高さの間隔:", "Bench height interval:"), 5.0, 1.0, 20.0, 0.5, " m")
        self.spin_bench_w = _spin(_t("小段の幅:", "Bench width:"), 1.5, 0.3, 10.0, 0.5, " m")
        _title(_t("丁張り", "Boards"))
        self.spin_margin = _spin(_t("法面の端から内側の杭まで:", "Slope edge to the inner stake:"), 0.5, 0.0, 10.0, 0.1, " m")
        self.spin_space = _spin(_t("杭と杭の間:", "Between the stakes:"), 0.9, 0.3, 3.0, 0.1, " m")
        self.spin_board = _spin(_t("地面から水平貫まで（これ以上）:", "Ground to board (at least):"), 0.5, 0.1, 2.0, 0.1, " m")
        self.combo_round = _combo(_t("貫板と計画（路肩）の差をそろえる単位:", "Round the board height to:"), ["10 cm", "50 cm", "5 cm", "1 cm"])
        self.spin_flat = _spin(_t("切盛がこれより小さければ、高さだけの丁張り:", "Treat as level if the difference is under:"), 0.10, 0.01, 1.0, 0.05, " m")
        _title(_t("描く物", "Drawing"))
        self.chk_lines = _check(_t("法肩・法尻の線と、横断の線を描く", "Draw slope edge lines and cross sections"), True)
        self.chk_words = _check(_t("測点の名前と高さを書く", "Write stations and heights"), True)

        self.picture = QtWidgets.QLabel()
        self.picture.setAlignment(QtCore.Qt.AlignCenter)
        whole.addWidget(self.picture)
        self.lbl_state = QtWidgets.QLabel()
        self.lbl_state.setWordWrap(True)
        whole.addWidget(self.lbl_state)
        row = QtWidgets.QHBoxLayout()
        whole.addLayout(row)
        self.buttons = []
        for text, slot, wide, bold in ((_t("丁張りを3Dで立てる", "Create in 3D"), self.accept, 3, True), (_t("現場用の表をExcelに出す", "Export to Excel"), self.export, 3, True),
                                       (_t("杭の位置をSIMAに出す", "Export stakes to SIMA"), self.export_sima, 2, False), (_t("閉じる", "Close"), self.reject, 1, False)):
            button = QtWidgets.QPushButton(text)
            button.setAutoDefault(False)
            button.setStyleSheet("font-weight: bold; padding: 8px;" if bold else "padding: 8px;")
            button.clicked.connect(slot)
            row.addWidget(button, wide)
            self.buttons.append(button)
        self.combo_plan.setCurrentIndex(2 if self.profiles else 0)
        if self.terrain_list and getattr(self.terrain_list[0], "Mesh", None) is not None:
            self.combo_ground.setCurrentIndex(2)
        self.busy = False
        self.refresh()

    def _later(self, *_args):
        if not self.busy:
            self.timer.start()

    # ---- 設定
    def numbering(self):
        return ("no", "km")[self.combo_style.currentIndex()], (20.0, 100.0, 50.0, 10.0)[max(0, self.combo_unit.currentIndex())]

    def get_values(self):
        bench = self.chk_bench.isChecked()
        return {
            "left": self.spin_left.value(), "right": self.spin_right.value(), "fall": self.spin_fall.value(), "fall_kind": ("both", "left", "right", "none")[self.combo_fall.currentIndex()],
            "drop": self.spin_drop.value(), "cut_slope": self.spin_cut.value(), "fill_slope": self.spin_fill.value(), "ditch": self.spin_ditch.value(),
            "bench_height": self.spin_bench_h.value() if bench else 0.0, "bench_width": self.spin_bench_w.value() if bench else 0.0, "flat": self.spin_flat.value(),
            "margin": self.spin_margin.value(), "space": self.spin_space.value(), "board": self.spin_board.value(), "unit": (0.1, 0.5, 0.05, 0.01)[max(0, self.combo_round.currentIndex())],
            "scale": 1000.0 if self.combo_scale.currentIndex() == 0 else 1.0, "reach": self.spin_reach.value(),
        }

    def facts(self, v):
        return [(_t("計画高", "Planned height"), self.combo_plan.currentText()), (_t("現況高", "Existing ground"), self.combo_ground.currentText()),
                (_t("左右の路肩まで", "Shoulders (left, right)"), f"{v['left']:g} m / {v['right']:g} m"), (_t("横断勾配", "Cross slope"), f"{self.combo_fall.currentText()} {v['fall']:g} %"),
                (_t("計画高から下げる長さ", "Lowered by"), f"{v['drop']:g} m"), (_t("法勾配（切土 / 盛土）", "Slopes (cut / fill)"), f"1:{v['cut_slope']:g} / 1:{v['fill_slope']:g}"),
                (_t("切土の側溝などの幅", "Ditch width in cut"), f"{v['ditch']:g} m"),
                (_t("小段", "Benches"), _t(f"高さ {v['bench_height']:g} m ごとに幅 {v['bench_width']:g} m", f"every {v['bench_height']:g} m, {v['bench_width']:g} m wide") if v["bench_width"] else _t("なし", "None")),
                (_t("法面の端から杭まで", "Edge to stake"), f"{v['margin']:g} m"), (_t("杭の間", "Stake spacing"), f"{v['space']:g} m")]

    # ---- 高さの表
    @staticmethod
    def put(table, row, col, text, fixed=False):
        item = QtWidgets.QTableWidgetItem(text)
        if fixed:
            item.setFlags(QtCore.Qt.ItemIsSelectable | QtCore.Qt.ItemIsEnabled)
        if PLAN <= col <= RIGHT:
            item.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        table.setItem(row, col, item)

    def edited(self, item=None, *_args):
        if self.busy:
            return
        for r, s in enumerate(self.stations):
            if r >= self.table.rowCount():
                break
            for col in (PLAN, MIDDLE, LEFT, RIGHT):
                cell = self.table.item(r, col)
                text = str(cell.text()).strip() if cell is not None else ""
                if (col == PLAN and self.combo_plan.currentIndex() > 0) or (col > PLAN and self.combo_ground.currentIndex() > 0):
                    continue
                if text != self.written.get((r, col), ""):          # 人が直した所だけ覚える
                    value = Survey.number(text)
                    if value is None:
                        self.typed.pop((col, round(s, 3)), None)
                    else:
                        self.typed[(col, round(s, 3))] = value
        self._later()

    def typed_height(self, col, s):
        """表に入れた高さ。入れていない測点は、前後からまっすぐ補う"""
        spots = sorted((k[1], z) for k, z in self.typed.items() if k[0] == col)
        if not spots:
            return None
        return float(np.interp(s, [p[0] for p in spots], [p[1] for p in spots]))

    def load(self, *_args):
        if not SurveyGuide.ask(self, guide()):
            return
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, _t("測点ごとの高さを選ぶ", "Choose the heights"), "", _t("高さの表", "Heights") + " (*.xlsx *.xlsm *.csv *.txt)")
        if not path:
            return
        try:
            if path.lower().endswith((".xlsx", ".xlsm")):
                rows = Excel.read_rows(path, 5)
            else:
                with open(path, "rb") as f:
                    rows = Survey.rows_of(f.read())
        except Exception as e:
            FreeCAD.Console.PrintError(f"CalcBatterBoard: {e}\n")
            self.warn(_t(f"ファイルを読めませんでした。\n{e}", f"The file could not be read.\n{e}"))
            return
        found = {}
        for cells in rows:
            cells = ([str(c).strip() for c in cells] + [""] * 5)[:5]
            s = RoadProfile.read_station(cells[0], *self.numbering()) if cells[0] else None
            if s is None:
                continue
            for col in (PLAN, MIDDLE, LEFT, RIGHT):
                z = Survey.number(cells[col])
                if z is not None:
                    found[(col, round(s - self.spin_first.value(), 3))] = z
        if not found:
            self.warn(_t("測点と高さが見つかりませんでした。\nA列に測点、B列からE列に高さを入れてください。", "No stations were found.\nPut the station in column A and the heights in columns B to E."))
            return
        self.typed = found
        self.busy = True
        if any(k[0] == PLAN for k in found):
            self.combo_plan.setCurrentIndex(0)
        if any(k[0] > PLAN for k in found):
            self.combo_ground.setCurrentIndex(0)
        self.busy = False
        self.refresh()

    def load_points(self, *_args):
        """SIMA・CSV・Excel の点から、現況の三角網を作る"""
        if not ensure_packages([("scipy", "scipy", "SciPy")]):
            return
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, _t("現況の点（標高の入った物）を選ぶ", "Choose ground points with elevation"), "", "SIMA / CSV / Excel (*.sim *.csv *.txt *.xlsx *.xlsm)")
        if not path:
            return
        try:
            if path.lower().endswith(".sim"):
                points = [p[1:] for p in SimaFile.read_file(path).points if p[3] is not None]
            elif path.lower().endswith((".xlsx", ".xlsm")):
                points = [p for _n, p in Survey.points_of(Excel.read_rows(path, 5))]
            else:
                with open(path, "rb") as f:
                    points = [p for _n, p in Survey.read_text(f.read())]
            if len(points) < 3:
                self.warn(_t("標高の入った点が3つ以上要ります。", "At least three points with elevation are required."))
                return
            from scipy.spatial import Delaunay
            spots = np.array([(p[1], p[0], p[2]) for p in points], dtype=float)         # 測量の X = 北、Y = 東
            faces = Delaunay(spots[:, :2] - spots[:, :2].mean(axis=0)).simplices
        except Survey.SurveyError:
            self.warn(_t("A列に点名の列を足してください。", "Add a name column in front of the coordinates."))
            return
        except Exception as e:
            FreeCAD.Console.PrintError(f"CalcBatterBoard: {e}\n")
            self.warn(_t(f"点を読めませんでした。\n{e}", f"The points could not be read.\n{e}"))
            return
        self.points = spots[faces]
        self.ground = None
        self.busy = True
        self.combo_ground.setCurrentIndex(1)
        self.busy = False
        self.refresh()

    # ---- 計算
    def warn(self, text):
        QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), text)

    def ground_now(self, v):
        """選んだ現況（Ground か None）。同じ物なら作り直さない"""
        i = self.combo_ground.currentIndex()
        if i <= 0:
            return None
        if self.ground is None or self.ground[0] != (i, v["scale"]):
            tris = self.points if i == 1 else triangles_of(self.terrain_list[i - 2], v["scale"])
            if tris is None:
                raise Batter.BoardError(_t("「SIMA・CSVの現況の点を読み込む」を押して、点を読み込んでください。", "Press \"Load ground points\" first."))
            self.ground = ((i, v["scale"]), Batter.Ground(tris))
        return self.ground[1]

    def places(self, center):
        """丁張りをかける位置（始まりからの距離）"""
        first = self.spin_first.value()
        out = RoadGeometry.station_places(center.length, center.closed, self.spin_step.value(), first)
        for text in str(self.edit_more.text()).replace("、", ",").replace("，", ",").split(","):
            s = RoadProfile.read_station(text, *self.numbering()) if text.strip() else None
            if s is not None and 0 <= s - first <= center.length:
                out.append(s - first)
        return sorted({round(s, 3): s for s in out}.values())

    def refresh(self):
        v = self.get_values()
        self.spin_reach.setEnabled(self.combo_ground.currentIndex() <= 0)
        self.spin_bench_h.setEnabled(self.chk_bench.isChecked())
        self.spin_bench_w.setEnabled(self.chk_bench.isChecked())
        self.result, notes, stop, missing = None, [], "", 0
        self.stations = []
        rows = []
        try:
            centers = centers_of(self.edges, v["scale"], self.chk_reverse.isChecked())
            if not centers:
                raise Batter.BoardError(_t("使える線がありません。", "No usable line was found."))
            if len(centers) > 1:
                notes.append(_t(f"つながっていない線が {len(centers)} 本あります。一番長い線（{centers[0].length:.1f} m）で計算しています。", f"{len(centers)} separate lines were selected. The longest one is used."))
            center = centers[0]
            self.stations = self.places(center)
            if len(self.stations) > MAX_ROWS:
                raise Batter.BoardError(_t("測点が多すぎます。間隔を広げてください。", "Too many stations. Widen the interval."))
            ground, first = self.ground_now(v), self.spin_first.value()
            i = self.combo_plan.currentIndex()
            profile = self.profiles[i - 2][1] if i >= 2 else None
            for s in self.stations:
                x, y, z, ux, uy = center.at(s)
                plan = profile.height(s + first) if profile else z if i == 1 else self.typed_height(PLAN, s)
                if ground is None:
                    middle = self.typed_height(MIDDLE, s)
                    sides = [self.typed_height(c, s) for c in (LEFT, RIGHT)]
                    line = None if middle is None else Batter.Line([(0.0, middle)] + [(d, z_) for d, z_ in zip((v["reach"], -v["reach"]), sides) if z_ is not None])
                    shown = [middle] + [self.typed.get((c, round(s, 3))) for c in (LEFT, RIGHT)]
                else:
                    spots = ground.section(x, y, (-uy, ux), Batter.FAR)
                    line = Batter.Line(spots) if spots and spots[0][0] <= 0 <= spots[-1][0] else None
                    middle = line.at(0.0) if line else None
                    shown = [middle, line.at(v["left"]) if line else None, line.at(-v["right"]) if line else None]
                row = {"s": s, "name": RoadGeometry.station_name(s + first, *self.numbering()), "plan": plan, "middle": middle, "ground": line, "shown": shown, "sides": [], "area": None}
                if plan is None or line is None:
                    missing += 1
                else:
                    row["plan"] = plan
                    base = plan - v["drop"]
                    row["sides"] = [Batter.side_of(base, line, side, v) for side in (1, -1)]
                    row["area"] = Batter.areas(base, line, row["sides"], v)
                rows.append(row)
            good = [r for r in rows if r["sides"]]
            if good:
                self.result = Result(center, good, v)
        except Batter.BoardError as e:
            stop = str(e)
        except Exception as e:
            FreeCAD.Console.PrintError(f"CalcBatterBoard: {e}\n")
            stop = str(e)
        self.rows = rows
        self.show_table(rows)
        if self.result:
            done = self.result
            count = sum(s["kind"] == "cut" for _r, s, _p, _m in done.stakes), sum(s["kind"] == "fill" for _r, s, _p, _m in done.stakes), sum(s["kind"] == "flat" for _r, s, _p, _m in done.stakes)
            notes.insert(0, _t(f"<b>丁張り {len(done.stakes)} か所</b>（切土 {count[0]}・盛土 {count[1]}・高さだけ {count[2]}）　土量のめやす: 切土 {done.cut:,.0f} m³、盛土 {done.fill:,.0f} m³",
                               f"<b>{len(done.stakes)} boards</b> (cut {count[0]}, fill {count[1]}, level {count[2]}). Approximate volumes: cut {done.cut:,.0f} m³, fill {done.fill:,.0f} m³"))
            if done.lost:
                notes.append(f"<span style='color:#c62828;'>{_t('法面が現況と交わりません', 'The slope does not meet the ground')}: {'、'.join(done.lost[:5])}</span>")
        if missing and not stop:
            notes.append("<span style='color:#b34700;'>" + _t(f"計画高か現況高のない測点が {missing} か所あります。表に入れるか、上で読む物を選んでください。" + ("" if self.combo_ground.currentIndex() <= 0 else "地形の範囲の外かもしれません。"),
                                                             f"{missing} station(s) have no planned or existing height. Enter them or choose a source.") + "</span>")
        if stop:
            notes.append(f"<span style='color:#c62828;'>{stop}</span>")
        self.lbl_state.setText("<br>".join(notes))
        for button in self.buttons[:3]:
            button.setEnabled(self.result is not None)
        self.paint()

    def show_table(self, rows):
        self.busy = True
        self.written = {}
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            self.put(self.table, r, NAME, row["name"], True)
            for col, z in zip((PLAN, MIDDLE, LEFT, RIGHT), [row["plan"]] + row["shown"]):
                text = "" if z is None else f"{z:.3f}"
                self.written[(r, col)] = text
                self.put(self.table, r, col, text, self.combo_plan.currentIndex() > 0 if col == PLAN else self.combo_ground.currentIndex() > 0)
            for col, side in ((SAY_L, 1), (SAY_R, -1)):
                s = next((q for q in row["sides"] if q["side"] == side), None)
                text = "" if s is None else _t("端が見つかりません", "No edge found") if s.get("lost") else \
                    f"{kind_name(s['kind'])}　{edge_name(s['kind'])} {s['edge']:.2f} m　{_t('貫', 'board')} {s['board']:.3f}"
                self.put(self.table, r, col, text, True)
        self.table.resizeColumnsToContents()
        self.busy = False

    # ---- 絵
    def paint(self, *_args):
        if self.busy:
            return
        w, h = PICTURE
        image = QtGui.QPixmap(w, h)
        image.fill(QtGui.QColor(255, 255, 255))
        painter = QtGui.QPainter(image)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            chosen = [i.row() for i in self.table.selectedIndexes()]
            rows = [r for r in getattr(self, "rows", []) if r["sides"]]
            row = self.rows[chosen[0]] if chosen and chosen[0] < len(self.rows) and self.rows[chosen[0]]["sides"] else rows[0] if rows else None
            if row:
                self._paint(painter, w, h, row)
        except Exception as e:                          # 絵が描けなくても、計算は使えるようにする
            FreeCAD.Console.PrintLog(f"CalcBatterBoard: {e}\n")
        finally:
            painter.end()
        self.picture.setPixmap(image)

    def _paint(self, painter, w, h, row):
        """横断の図。左が、進む方向の左"""
        base = row["plan"] - self.get_values()["drop"]
        sides = [s for s in row["sides"] if not s.get("lost")]
        far = max([s["ends"][1] for s in sides] + [6.0]) + 1.0
        zs = [base] + [row["ground"].at(x) for x in np.linspace(-far, far, 60)] + [s["board"] for s in sides] + [s["edge_z"] for s in sides]
        low, high = min(zs) - 0.5, max(zs) + 0.5
        k = min((w - 20) / (2 * far), (h - 60) / (high - low))
        mid = (low + high) / 2

        def _p(x, z):                                   # x は左がプラス
            return QtCore.QPointF(w / 2 - x * k, h / 2 + 8 - (z - mid) * k)

        def _line(points, color, wide=2.0):
            pen = QtGui.QPen(QtGui.QColor(*color))
            pen.setWidthF(wide)
            painter.setPen(pen)
            painter.drawPolyline(QtGui.QPolygonF([_p(*q) for q in points]))

        def _text(x, z, text, dx=0, dy=0, flag=QtCore.Qt.AlignHCenter):
            q = _p(x, z)
            painter.drawText(QtCore.QRectF(q.x() - 110 + dx, q.y() - 18 + dy, 220, 16), flag, text)

        _line([(x, row["ground"].at(x)) for x in np.linspace(-far, far, 200)], (120, 90, 50), 2.2)
        _line([(0.0, low), (0.0, high)], (190, 195, 205), 1.0)
        for s in sides:
            d = s["side"]
            _line([(0.0, base), (d * s["shoulder"], s["shoulder_z"])] + [(d * x, z) for x, z in s["line"]], (30, 90, 200), 2.6)
            for x, z in s["stakes"]:
                _line([(d * x, z - 0.3), (d * x, s["board"] + 0.1)], (150, 105, 55), 3.4)
            _line([(d * x, s["board"]) for x in s["ends"]], (205, 150, 60), 3.4)
            if s["kind"] != "flat":
                out = 0.35 if s["kind"] == "cut" else 0.25
                _line([(d * s["mark"], s["board"]), (d * s["edge"], s["edge_z"])], (215, 60, 40), 2.2)
                _line([(d * (s["mark"] + (out if s["kind"] == "cut" else -out) * s["ratio"]), s["board"] + out), (d * s["mark"], s["board"])], (215, 60, 40), 2.2)
            painter.setPen(QtGui.QPen(QtGui.QColor(40, 45, 55)))
            _text(d * s["edge"], max(s["board"], s["edge_z"]), f"{kind_name(s['kind'])} {edge_name(s['kind'])} {s['edge']:.2f} m", -d * 0, -14)
            _text(d * s["edge"], max(s["board"], s["edge_z"]), f"{_t('貫', 'board')} {s['board']:.3f}", 0, 0)
        painter.setPen(QtGui.QPen(QtGui.QColor(30, 90, 200)))
        painter.drawText(QtCore.QRectF(8, 4, w - 16, 18), QtCore.Qt.AlignLeft, _t(
            f"{row['name']}　計画高 {row['plan']:.3f}　現況 {row['middle']:.3f}　（青: 計画　茶: 現況　赤: 斜めの貫板。表の行を選ぶと、その測点を出します）",
            f"{row['name']}  planned {row['plan']:.3f}, ground {row['middle']:.3f}  (blue: plan, brown: ground, red: slope board. Select a row to see it)"))

    # ---- 出力
    def _save(self, title, name, kind, tail, work):
        self.timer.stop()
        self.refresh()
        if self.result is None:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, title, name, kind)
        if not path:
            return
        path = path if path.lower().endswith(tail) else path + tail
        try:
            work(path)
        except Exception as e:
            FreeCAD.Console.PrintError(f"CalcBatterBoard: {e}\n")
            self.warn(_t(f"保存できませんでした。同じ名前のファイルを開いていたら、閉じてください。\n{e}", f"Could not save. Close the file if it is open.\n{e}"))
            return
        self.lbl_state.setText(_t(f"保存しました: {path}", f"Saved: {path}"))

    def export(self, *_args):
        self._save(_t("現場用の表をExcelに出す", "Export to Excel"), _t("丁張り一覧表.xlsx", "batter_boards.xlsx"), "Excel (*.xlsx)", ".xlsx",
                   lambda p: SheetFile.save(p, sheets_of(self.result, self.facts(self.get_values()))))

    def export_sima(self, *_args):
        def _write(path):
            points = [(name, y, x, z) for _r, _s, spots, _m in self.result.stakes for name, x, y, z, _top in spots]
            with open(path, "wb") as f:
                f.write(SimaFile.write(_t("丁張り", "Batter boards"), points, []))

        self._save(_t("杭の位置をSIMAに出す", "Export stakes to SIMA"), _t("丁張りの杭.sim", "batter_stakes.sim"), "SIMA (*.sim)", ".sim", _write)

    def accept(self):
        self.timer.stop()
        self.refresh()
        if self.result is not None:
            super(BatterDialog, self).accept()


# ---------------------------------------------------------------- 立体
def build(result, lines, words):
    """[(名前, 形, 色, 面だけか), ...]"""
    k, center = result.v["scale"], result.center

    def _v(s, away, side, z):
        x, y = Batter.place(center, s, away, side)
        return FreeCAD.Vector(x * k, y * k, z * k)

    def _bar(a, b, wide, tall, drop=0.0):
        """a から b への板。wide = 進む方向の厚さ、tall = 高さ"""
        way = b - a
        bar = Part.makeBox(way.Length, wide * k, tall * k, FreeCAD.Vector(0, -wide * k / 2, -drop * k))
        flat = math.hypot(way.x, way.y)
        turn = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), math.degrees(math.atan2(way.y, way.x))).multiply(
            FreeCAD.Rotation(FreeCAD.Vector(0, 1, 0), -math.degrees(math.atan2(way.z, flat))))
        bar.Placement = FreeCAD.Placement(a, turn)
        return bar

    stakes, boards, slants, texts, edges = [], [], [], [], {"cut": [], "fill": []}
    writer = Writer(0.25 * k)
    for r, s, _spots, _mark in result.stakes:
        side = s["side"]
        for away, z in s["stakes"]:
            foot = _v(r["s"], away, side, z - 0.45)
            stakes.append(Part.makeBox(0.045 * k, 0.045 * k, (s["board"] + 0.10 - z + 0.45) * k, foot - FreeCAD.Vector(0.0225 * k, 0.0225 * k, 0)))
        boards.append(_bar(_v(r["s"], s["ends"][0], side, s["board"]), _v(r["s"], s["ends"][1], side, s["board"]), 0.015, 0.09, 0.09))
        if s["kind"] != "flat":
            n = 1.0 if s["kind"] == "cut" else -1.0
            up = 0.35                                   # 貫板から上へ出す高さ
            low = min(max(s["board"] - s["edge_z"], 0.10), 1.2)
            top = _v(r["s"], s["mark"] + n * up * s["ratio"], side, s["board"] + up)
            bottom = _v(r["s"], s["mark"] - n * low * s["ratio"], side, s["board"] - low)
            slants.append(_bar(bottom, top, 0.015, 0.09, 0.09))
        if words:
            spot = _v(r["s"], s["ends"][1] + 0.3, side, s["stakes"][1][1] + 0.02)
            text = f"{r['name']} {kind_name(s['kind'])} H={s['board']:.3f}"
            texts += writer.write(text, spot.x - (writer.width(text) if spot.x < _v(r["s"], 0, side, 0).x else 0), spot.y, spot.z)
    out = [(_t("杭", "Stakes"), stakes, STAKE, False), (_t("水平の貫板", "Level boards"), boards, BOARD, False), (_t("斜めの貫板", "Slope boards"), slants, SLANT, False)]
    if lines:
        sections = []
        for r in result.rows:
            for s in r["sides"]:
                if s.get("lost"):
                    continue
                spots = [(0.0, r["plan"] - result.v["drop"]), (s["shoulder"], s["shoulder_z"])] + list(s["line"])
                points = [_v(r["s"], x, s["side"], z) for x, z in spots]
                points = [p for i, p in enumerate(points) if i == 0 or (p - points[i - 1]).Length > 1e-3 * k]
                if len(points) > 1:
                    sections.append(Part.makePolygon(points))
        for side in (1, -1):
            run, kind = [], None
            for r in result.rows + [None]:
                s = next((q for q in r["sides"] if q["side"] == side and not q.get("lost")), None) if r else None
                now = s["kind"] if s and s["kind"] != "flat" else None
                if now != kind:
                    if kind and len(run) > 1:
                        edges[kind].append(Part.makePolygon(run))
                    run, kind = [], now
                if now:
                    run.append(_v(r["s"], s["edge"], side, s["edge_z"]))
        out += [(_t("横断の計画の線", "Planned cross sections"), sections, (0.15, 0.35, 0.80), True), (_t("法肩の線（切土）", "Slope top lines (cut)"), edges["cut"], TOP_LINE, True),
                (_t("法尻の線（盛土）", "Slope toe lines (fill)"), edges["fill"], FOOT_LINE, True)]
    out.append((_t("測点と高さ", "Stations and heights"), texts, (0.12, 0.12, 0.16), False))
    return [(name, Part.makeCompound(shapes), color, line) for name, shapes, color, line in out if shapes]


# ---------------------------------------------------------------- コマンド
class Tool_CalcBatterBoard:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "batter_board.png").replace("\\", "/"),
            "MenuText": "丁張りを計算",
            "ToolTip": "道路の中心線・計画高・現況高から、切土と盛土の法肩・法尻、丁張りの杭の位置と貫板の高さを計算します。3D・Excelの表・SIMAに出せます",
        }

    def create(self, result, lines=True, words=True):
        doc = FreeCAD.ActiveDocument
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("丁張りを計算", "Batter Boards"), initial_text=_t("杭と貫板を立てています...", "Placing stakes and boards..."))
                with undo_step(doc, "CalcBatterBoard"):
                    box = doc.addObject("App::Part", "BatterBoard")
                    box.Label = _t(f"丁張り（{len(result.stakes)}か所）", f"Batter boards ({len(result.stakes)})")
                    box.addProperty("App::PropertyStringList", "Boards", "Boards")
                    box.Boards = [f"{r['name']} {_t('左', 'L') if s['side'] > 0 else _t('右', 'R')}: H={s['board']:.3f} {note_of(s)}" for r, s, _p, _m in result.stakes]
                    for name, shape, color, line in build(result, lines, words):
                        obj = doc.addObject("Part::Feature", "BatterPart")
                        obj.Shape, obj.Label = shape, name
                        view = getattr(obj, "ViewObject", None)
                        if view is not None:
                            view.LineColor = color if line else tuple(c * 0.6 for c in color)
                            view.LineWidth = 3 if line else 1
                            if not line:
                                view.ShapeColor = color
                                if not shape.Solids:
                                    view.DisplayMode = "Shaded"
                        box.addObject(obj)
                    bar.update(90)
                    doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"CalcBatterBoard: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"丁張りを立てられませんでした。\n{e}", f"The boards could not be created.\n{e}"))
            return None
        return box

    def Activated(self):
        edges = selected_edges() if FreeCAD.ActiveDocument else []
        if not edges:
            QtWidgets.QMessageBox.information(None, _t("線を選んでください", "Select a line"), _t(
                "道路の中心線を選んでから、もう一度押してください。\n\n"
                "使える線:\n・ドラフトの線、連続線、円弧、スプライン\n・スケッチの線\n・読み込んだDXF・SIMAなどの線\n\n"
                "計画高は「道路の高さを計算」で保存した縦断計画、現況高は図面の地形やSIMAの点からも読めます。",
                "Select the road center line, then run this tool again.\n\nYou can use Draft lines, wires, arcs and splines, sketch lines, and lines imported from DXF or SIMA.\n\n"
                "Planned heights can come from a saved profile, and existing heights from a terrain or SIMA points."))
            return
        dlg = BatterDialog(edges, parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        if self.create(dlg.result, dlg.chk_lines.isChecked(), dlg.chk_words.isChecked()) is None:
            return
        gui_doc = FreeCADGui.ActiveDocument
        if gui_doc is not None and hasattr(gui_doc.ActiveView, "fitAll"):
            gui_doc.ActiveView.fitAll()


FreeCADGui.addCommand("Construction_CalcBatterBoard", Tool_CalcBatterBoard())

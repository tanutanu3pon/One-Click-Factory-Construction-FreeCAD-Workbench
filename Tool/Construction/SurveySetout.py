# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/SurveySetout.py
"""機械点とバック点から、対象点の距離と夾角を求める（光波測距儀・トータルステーション用）"""
import math
import os

import FreeCAD
import FreeCADGui
import numpy as np
import Part

import Core.ElevationTiles as ElevationTiles
import Core.MapPlace as MapPlace
import Core.SheetFile as SheetFile
import Core.Survey as Survey
import Core.SurveyGuide as SurveyGuide
import Tool.Construction.MakeExcelSurface as Excel
from Core.Controller import TranslatedDialog
from Core.Language import get_language, tr as _t
from Core.PointSnap import PointSnap, center_of, world_shape
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.SurveyReturn import ReturnDialog
from Core.Undo import undo_step
from Tool.Construction.MakePathRoad import Letters

STATION, BACK, TARGET = 0, 1, 2                 # 表の1行目が機械点、2行目がバック点、3行目からが対象点
OFF, VALUE, PLACE, MAP, DRAWING = range(5)      # 距離の補正の決め方
MAX_TARGETS = 2000
GEOID_PAGE = "https://vldb.gsi.go.jp/sokuchi/surveycalc/geoid/calcgh/calcframe.html"
DRAWINGS = (("Ring_ImportDXF", "DXF・DWG", "DXF / DWG"), ("Ring_ImportJWW", "Jw_cad（.jww）", "Jw_cad (.jww)"),
            ("Ring_ImportSXF", "SXF（.sfc・.p21）", "SXF (.sfc / .p21)"), ("Ring_ImportSIMA", "SIMA（.sim）の点・画地・路線", "SIMA (.sim): points, lots, routes"))

_open = []                                      # 開いている画面


# ---------------------------------------------------------------- 選んだ物から点を取り出す
def own(obj):
    """このツールが描いた線や点名"""
    return obj.Name.startswith("Survey_") or obj.Name.startswith("SurveySetout")


def clicked_point(obj, sub, picked):
    """クリックした所の点。頂点はその位置、円は中心、線や面はクリックした所に一番近い頂点"""
    click = FreeCAD.Vector(*picked) if picked is not None else None
    name = str(sub or "").split(".")[-1]
    shape = world_shape(obj)
    if shape is None:
        return click
    part = shape
    if name:
        try:
            part = shape.getElement(name)
        except Exception:
            part = shape
    if part.ShapeType == "Vertex":
        return part.Point
    if part.ShapeType == "Edge" and center_of(part) is not None:
        return center_of(part)
    corners = [v.Point for v in part.Vertexes]
    if not corners:
        return click
    return min(corners, key=lambda p: (p - click).Length) if click is not None else corners[0]


def points_in(objects):
    """選ばれている物の中の点。[(名前か None, 点), ...]。点だけの物は、その名前を点名にする"""
    out, seen = [], set()

    def _add(obj, depth=0):
        if obj is None or obj.Name in seen or depth > 8 or own(obj):
            return
        seen.add(obj.Name)
        children = getattr(obj, "Group", None)
        if children:
            for child in children:
                _add(child, depth + 1)
            return
        shape = world_shape(obj)
        if shape is None:
            return
        corners = [v.Point for v in shape.Vertexes]
        if len(corners) == 1 and shape.Edges:
            middle = center_of(shape.Edges[0])
            corners = [middle] if middle is not None else corners
        label = obj.Label if len(corners) == 1 else None
        out.extend((label, p) for p in corners)

    for obj in objects:
        _add(obj)
    return out


class Watcher:
    """図面の上のクリックを受け取る"""
    def __init__(self, dialog):
        self.dialog = dialog

    def addSelection(self, doc, name, sub, pnt=None):
        try:
            obj = FreeCAD.getDocument(doc).getObject(name)
            if obj is not None and not own(obj):
                self.dialog.clicked(obj, sub, pnt)
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"SurveySetout: {e}\n")


# ---------------------------------------------------------------- 画面
class SurveyDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(SurveyDialog, self).__init__(parent)
        self.setWindowTitle(_t("光波測距儀の距離と夾角の計算", "Total Station Setout: Distances and Angles"))
        self.resize(960, 800)
        self.answer, self.watcher, self.busy, self.site = None, None, False, None
        self.dlg_return = None
        self.snap = PointSnap(self.snapped, self.tip_text, own)
        layout = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel(_t(
            "下のボタンを押してから、図面をクリックします。点・線の端・線の交点・円の中心に近づくと、オレンジの印が吸い付きます。表に直接、座標を打つこともできます。",
            "Press a button below, then click in the drawing. An orange mark snaps to nearby points, line ends, intersections and circle centers. "
            "You can also type coordinates into the table."))
        intro.setWordWrap(True)
        layout.addWidget(intro)

        def _button(row, text, slot, check=False):
            button = QtWidgets.QPushButton(text)
            if check:
                button.setCheckable(True)
            button.setAutoDefault(False)        # 欄で Enter を押しても、ボタンが動かないようにする
            button.clicked.connect(slot)
            row.addWidget(button)
            return button

        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        self.btn_drawing = QtWidgets.QPushButton(_t("図面を読み込む", "Import a drawing"))
        menu = QtWidgets.QMenu(self.btn_drawing)
        for command, ja, en in DRAWINGS:
            menu.addAction(_t(ja, en)).triggered.connect(lambda *_a, c=command: self.import_drawing(c))
        self.btn_drawing.setMenu(menu)
        self.btn_drawing.setAutoDefault(False)
        row.addWidget(self.btn_drawing)
        _button(row, _t("座標の一覧を読み込む（CSV・Excel・SIMA）", "Import coordinates (CSV, Excel, SIMA)"), self.import_points)
        row.addWidget(QtWidgets.QLabel(_t("図面の単位:", "Drawing unit:")))
        self.combo_unit = QtWidgets.QComboBox()
        self.combo_unit.addItems([_t("1 = 1 mm", "1 = 1 mm"), _t("1 = 1 m", "1 = 1 m")])
        row.addWidget(self.combo_unit)

        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        self.picks = [_button(row, _t("① 機械点をクリック", "1. Click the station"), lambda *_a: self.pick(STATION), True),
                      _button(row, _t("② バック点をクリック", "2. Click the backsight"), lambda *_a: self.pick(BACK), True),
                      _button(row, _t("③ 対象点をクリック（続けて選べます）", "3. Click targets (one after another)"),
                              lambda *_a: self.pick(TARGET), True)]
        _button(row, _t("選んである物をまとめて対象点に", "Add everything selected"), self.add_selected)

        self.table = QtWidgets.QTableWidget(2, 9)
        self.table.setHorizontalHeaderLabels([
            _t("役割", "Role"), _t("点名", "Name"), _t("X（北）m", "N (m)"), _t("Y（東）m", "E (m)"), _t("Z（高さ）m", "Z (m)"),
            _t("図面の距離 m", "Drawing dist. (m)"), _t("現地の距離 m", "Field dist. (m)"), _t("夾角（右回り）", "Angle (clockwise)"),
            _t("方向角", "Azimuth")])
        layout.addWidget(self.table, 1)
        self.set_row(STATION, _t("機械点", "ST"), None)
        self.set_row(BACK, _t("バック点", "BS"), None)

        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        _button(row, _t("選んだ行を機械点に", "Row to station"), lambda *_a: self.promote(STATION))
        _button(row, _t("選んだ行をバック点に", "Row to backsight"), lambda *_a: self.promote(BACK))
        _button(row, _t("選んだ行を消す", "Delete rows"), self.delete_rows)
        _button(row, _t("対象点をすべて消す", "Clear targets"), self.clear_targets)

        box = QtWidgets.QGroupBox(_t("距離の補正（球面補正・縮尺補正）", "Distance correction (map scale and elevation)"))
        layout.addWidget(box)
        form = QtWidgets.QFormLayout(box)
        self.combo_way = QtWidgets.QComboBox()
        self.combo_way.addItems([
            _t("補正しない（現場の寸法のままの図面）", "None (drawing uses true ground dimensions)"),
            _t("縮尺係数を数値で入れる", "Enter the scale factor"),
            _t("都道府県から選ぶ（日本）", "Choose a prefecture (Japan)"),
            _t("場所から計算する（全世界。GoogleマップのURLか緯度・経度）", "From the location (worldwide: Google Maps URL or lat, lon)"),
            _t("図面の座標から計算する（公共座標の図面）", "From the drawing coordinates (national grid drawing)")])
        form.addRow(_t("決め方:", "Method:"), self.combo_way)
        self.combo_place = QtWidgets.QComboBox()
        self.combo_place.addItems([_t(ja, en) for ja, en, *_ in Survey.PLACES])
        self.combo_place.setCurrentIndex(14)
        form.addRow(_t("都道府県:", "Prefecture:"), self.combo_place)
        row = QtWidgets.QHBoxLayout()
        self.edit_place = QtWidgets.QLineEdit()
        self.edit_place.setPlaceholderText(_t("GoogleマップのURL、または 35.6812, 139.7671", "Google Maps URL, or 35.6812, 139.7671"))
        row.addWidget(self.edit_place)
        _button(row, _t("Googleマップを開く", "Open Google Maps"), self.open_map)
        form.addRow(_t("場所:", "Location:"), row)
        self.combo_grid = QtWidgets.QComboBox()
        self.combo_grid.addItems([_t("自動（日本は平面直角座標系、ほかはUTM）", "Automatic (Japan: plane rectangular; elsewhere: UTM)"),
                                  "UTM", _t("ガウス・クリューゲル 3度帯", "Gauss-Krueger, 3-degree zones"),
                                  _t("ガウス・クリューゲル 6度帯", "Gauss-Krueger, 6-degree zones")]
                                 + [_t(g.ja, g.en) for g in (Survey.japan(z) for z in Survey.ZONES)]
                                 + [_t(n[0], n[1]) for n in Survey.NATIONS])
        form.addRow(_t("座標系:", "Coordinate system:"), self.combo_grid)
        self.spin_scale = self._spin(0.9, 1.1, 1.0, 8, "", 0.00001)
        form.addRow(_t("縮尺係数:", "Scale factor:"), self.spin_scale)
        row = QtWidgets.QHBoxLayout()
        self.spin_height = self._spin(-500, 9000, 0.0, 1, " m", 10)
        self.spin_geoid = self._spin(-120, 100, 0.0 if get_language() == "English" else 37.0, 1, " m", 1)
        row.addWidget(self.spin_height)
        row.addWidget(QtWidgets.QLabel(_t("ジオイド高:", "Geoid height:")))
        row.addWidget(self.spin_geoid)
        self.btn_height = _button(row, _t("標高を調べる（日本）", "Look up elevation (Japan)"), self.find_height)
        self.btn_geoid = _button(row, _t("ジオイド高を調べる（日本）", "Look up geoid height (Japan)"), self.open_geoid)
        form.addRow(_t("現場の標高:", "Site elevation:"), row)
        self.lbl_geoid = QtWidgets.QLabel(_t(
            "<b>ジオイド高とは</b>: 地図の計算に使う地球の丸い面から、標高 0 m（海面）までの高さです。標高とは別の物です。<br>"
            "場所によって違い、日本の多くの所で 30〜45 m くらいです。<b>分からなければ 37 のままで大丈夫です。</b><br>"
            "10 m 違っても、100 m で 0.2 mm も変わりません。",
            "<b>Geoid height</b>: the height of mean sea level above the ellipsoid used for map calculations. It is not the elevation.<br>"
            "It differs from place to place (about -105 to +85 m worldwide). <b>If you do not know it, leave 0.</b><br>"
            "An error of 10 m changes 100 m by less than 0.2 mm."))
        form.addRow(self.lbl_geoid)             # 自動の折り返しにすると高さが足りなくなるので、決まった所で改行する
        self.lbl_factor = QtWidgets.QLabel()
        self.lbl_factor.setWordWrap(True)
        form.addRow(self.lbl_factor)

        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        self.chk_height = QtWidgets.QCheckBox(_t("斜距離と天頂角も計算する（図面に高さがあるとき）", "Also slope distance and zenith angle (needs Z)"))
        row.addWidget(self.chk_height)
        self.spin_ih, self.spin_th = self._spin(0, 10, 1.5, 3, " m", 0.01), self._spin(0, 20, 1.5, 3, " m", 0.01)
        row.addWidget(QtWidgets.QLabel(_t("器械高:", "Instrument h.:")))
        row.addWidget(self.spin_ih)
        row.addWidget(QtWidgets.QLabel(_t("目標高:", "Target h.:")))
        row.addWidget(self.spin_th)
        self.chk_draw = QtWidgets.QCheckBox(_t("図面に観測の線と点名を描く", "Draw the sight lines and names in the drawing"))
        self.chk_draw.setChecked(True)
        layout.addWidget(self.chk_draw)

        self.lbl_state = QtWidgets.QLabel()
        self.lbl_state.setWordWrap(True)
        layout.addWidget(self.lbl_state)
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        self.btn_run = _button(row, _t("計算開始", "Calculate"), self.calculate)
        self.btn_run.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_save = _button(row, _t("Excelに書き出す", "Export to Excel"), self.export)
        self.btn_save.setStyleSheet("padding: 8px;")
        self.btn_return = _button(row, _t("測った値から点を出す", "Points from measured values"), self.open_return)
        self.btn_return.setStyleSheet("padding: 8px;")
        close = _button(row, _t("閉じる", "Close"), self.close)
        close.setStyleSheet("padding: 8px;")

        for combo in (self.combo_way, self.combo_place, self.combo_grid):
            combo.currentIndexChanged.connect(self.refresh)
        self.edit_place.textChanged.connect(self.refresh)
        for spin in (self.spin_scale, self.spin_height, self.spin_geoid, self.spin_ih, self.spin_th):
            spin.valueChanged.connect(self.refresh)
        self.chk_height.toggled.connect(self.refresh)
        self.table.itemChanged.connect(self.edited)
        self.finished.connect(self.leave)
        self.refresh()

    @staticmethod
    def _spin(low, high, value, decimals, suffix, step):
        spin = QtWidgets.QDoubleSpinBox()
        spin.setDecimals(decimals)
        spin.setRange(low, high)
        spin.setSingleStep(step)
        spin.setValue(value)
        spin.setSuffix(suffix)
        return spin

    # ---- 表
    def cell(self, row, col):
        item = self.table.item(row, col)
        return str(item.text()).strip() if item is not None else ""

    def put(self, row, col, text, fixed=False):
        item = QtWidgets.QTableWidgetItem(text)
        if fixed:
            item.setFlags(QtCore.Qt.ItemIsSelectable | QtCore.Qt.ItemIsEnabled)
        if col > 1:
            item.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.table.setItem(row, col, item)

    def set_row(self, row, name, point):
        busy, self.busy = self.busy, True
        self.put(row, 0, (_t("機械点", "Station"), _t("バック点", "Backsight"), _t("対象点", "Target"))[min(row, 2)], True)
        self.put(row, 1, name)
        for i in range(3):
            self.put(row, 2 + i, f"{point[i]:.4f}" if point is not None else "")
        for col in range(5, 9):
            self.put(row, col, "", True)
        self.busy = busy

    def point(self, row):
        """表の行の座標（北, 東, 高さ）。読めないときは None"""
        north, east = Survey.number(self.cell(row, 2)), Survey.number(self.cell(row, 3))
        if north is None or east is None:
            return None
        return north, east, Survey.number(self.cell(row, 4)) or 0.0

    def targets(self):
        return [(r, self.cell(r, 1), self.point(r)) for r in range(TARGET, self.table.rowCount())]

    def edited(self, *_args):
        if not self.busy:
            self.forget()

    def forget(self):
        """座標や補正が変わったら、前の計算結果を消す"""
        self.answer = None
        busy, self.busy = self.busy, True
        for row in range(self.table.rowCount()):
            for col in range(5, 9):
                if self.cell(row, col):
                    self.put(row, col, "", True)
        self.busy = busy
        self.btn_save.setEnabled(False)

    def survey_point(self, p):
        """FreeCADの点（右が東、上が北）を、測量の座標（北, 東, 高さ）m にする"""
        k = 1.0 if self.combo_unit.currentIndex() == 1 else 0.001
        return p.y * k, p.x * k, p.z * k

    def add_target(self, name, point):
        """すでにある点なら追加しない"""
        for row in range(self.table.rowCount()):
            old = self.point(row)
            if old and math.dist(old, point) < 0.0005:
                return False
        if self.table.rowCount() - TARGET >= MAX_TARGETS:
            return False
        used = {self.cell(r, 1) for r in range(self.table.rowCount())}
        if not name or name in used:
            number = 1
            stem = f"{name}-" if name else "T"
            while f"{stem}{number}" in used:
                number += 1
            name = f"{stem}{number}"
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.set_row(row, name, point)
        return True

    # ---- 点を選ぶ
    def pick(self, role):
        on = self.picks[role].isChecked()
        for i, button in enumerate(self.picks):
            button.setChecked(on and i == role)
        self.watch(on)
        if on:
            FreeCADGui.Selection.clearSelection()
            self.say((_t("機械点をクリックしてください。", "Click the station point."),
                      _t("バック点をクリックしてください。", "Click the backsight point."),
                      _t("対象点を順にクリックしてください。終わったら、もう一度ボタンを押します。",
                         "Click the targets one after another. Press the button again when done."))[role])

    def watch(self, on):
        if on and self.watcher is None:
            self.watcher = Watcher(self)
            FreeCADGui.Selection.addObserver(self.watcher)      # 印から外れた所をクリックしたとき用
            self.snap.start()
        elif not on and self.watcher is not None:
            FreeCADGui.Selection.removeObserver(self.watcher)
            self.watcher = None
            self.snap.stop()

    def rest(self):
        if not any(b.isChecked() for b in self.picks):
            self.watch(False)

    def role(self):
        """今、選んでいる役割。選んでいなければ None"""
        return next((i for i, b in enumerate(self.picks) if b.isChecked()), None)

    def tip_text(self, p, name):
        north, east, _z = self.survey_point(p)
        role = {STATION: _t("機械点", "Station"), BACK: _t("バック点", "Backsight")}.get(self.role(), _t("対象点", "Target"))
        return f"{role}{f': {name}' if name else ''}　X {north:.3f}　Y {east:.3f}"

    def clicked(self, obj, sub, picked):
        p = clicked_point(obj, sub, picked) if self.role() is not None else None
        if p is None:
            return
        shape = getattr(obj, "Shape", None)
        single = shape is not None and not shape.isNull() and len(shape.Vertexes) == 1
        self.snapped(p, obj.Label if single else "")

    def snapped(self, p, name):
        role, point = self.role(), self.survey_point(p)
        if role is None:
            return
        if role == TARGET:
            if self.add_target(name, point):
                self.forget()
                self.table.scrollToBottom()
                self.say(_t(f"対象点は {self.table.rowCount() - TARGET} 点です。", f"{self.table.rowCount() - TARGET} target(s)."))
            else:
                self.say(_t("その点は、もう表に入っています。", "That point is already in the table."))
            return
        self.set_row(role, name or self.cell(role, 1), point)
        self.forget()
        self.picks[role].setChecked(False)
        if role == STATION and self.point(BACK) is None:        # 続けてバック点へ
            self.picks[BACK].setChecked(True)
            self.say(_t("続けて、バック点をクリックしてください。", "Now click the backsight point."))
        else:
            QtCore.QTimer.singleShot(0, self.rest)              # 受け取っている途中では外さない
            self.say("")

    def add_selected(self, *_args):
        chosen = FreeCADGui.Selection.getSelectionEx() if FreeCAD.ActiveDocument else []
        found, whole = [], []
        for s in chosen:
            names = [n for n in (s.SubElementNames or ()) if n]
            clicks = list(getattr(s, "PickedPoints", ()) or ())
            if names:
                for i, n in enumerate(names):
                    p = clicked_point(s.Object, n, tuple(clicks[i]) if i < len(clicks) else None)
                    if p is not None:
                        found.append((None, p))
            else:
                whole.append(s.Object)
        found += points_in(whole)
        if not found:
            self.warn(_t("先に、図面の点・線・円やレイヤーを選んでから押してください。",
                         "Select points, lines, circles or layers in the drawing first."))
            return
        self.take([(name, self.survey_point(p)) for name, p in found])

    def take(self, points):
        self.setCursor(QtCore.Qt.WaitCursor)
        try:
            count = sum(self.add_target(name, p) for name, p in points)
        finally:
            self.unsetCursor()
        self.forget()
        self.table.resizeColumnsToContents()
        text = _t(f"{count} 点を追加しました。", f"{count} point(s) added.")
        if self.table.rowCount() - TARGET >= MAX_TARGETS:
            text += _t(f"対象点は {MAX_TARGETS:,} 点までです。", f" The limit is {MAX_TARGETS:,} targets.")
        elif count < len(points):
            text += _t(f"同じ位置の {len(points) - count} 点は省きました。", f" {len(points) - count} duplicate(s) skipped.")
        self.say(text)

    def rows_chosen(self):
        return sorted({i.row() for i in self.table.selectedIndexes()})

    def promote(self, role):
        rows = [r for r in self.rows_chosen() if r != role]
        if len(rows) != 1 or self.point(rows[0]) is None:
            self.warn(_t("座標の入った行を1つだけ選んでください。", "Select one row that has coordinates."))
            return
        name, point = self.cell(rows[0], 1), self.point(rows[0])
        old_name, old = self.cell(role, 1), self.point(role)
        self.set_row(role, name, point)
        if old is not None:                     # もとの点は、選んだ行に残す
            self.set_row(rows[0], old_name, old)
        elif rows[0] >= TARGET:
            self.table.removeRow(rows[0])
        else:
            self.set_row(rows[0], old_name, None)
        self.forget()

    def delete_rows(self, *_args):
        for row in reversed(self.rows_chosen()):
            if row >= TARGET:
                self.table.removeRow(row)
            else:
                self.set_row(row, self.cell(row, 1), None)
        self.forget()

    def clear_targets(self, *_args):
        self.table.setRowCount(TARGET)
        self.forget()

    # ---- 読み込み
    def import_drawing(self, command):
        if command not in FreeCADGui.listCommands():
            self.warn(_t("Click Factoryの読み込みボタンが見つかりません。先にClick Factoryを一度開いてください。",
                         "The import command was not found. Open the Click Factory workbench once first."))
            return
        FreeCADGui.runCommand(command)

    def import_points(self, *_args):
        if not SurveyGuide.ask(self, SurveyGuide.points_guide()):
            return
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, _t("座標の一覧（点名, X, Y, Z）を選ぶ", "Choose a coordinate list (name, N, E, Z)"), "",
            _t("座標の一覧", "Coordinates") + " (*.csv *.txt *.xlsx *.xlsm *.sim)")
        if not path:
            return
        roles = {}
        try:
            if path.lower().endswith((".xlsx", ".xlsm")):
                points = Survey.points_of(Excel.read_rows(path, 5), roles)
            else:
                with open(path, "rb") as f:
                    points = Survey.read_text(f.read(), roles)
        except Survey.SurveyError:
            self.warn(_t("A列に点名がないようです。X・Y・Z だけの表では、X を点名と取り違えてしまいます。\nA列に点名の列を足してください。",
                         "Column A does not seem to hold point names.\nAdd a name column in front of the coordinates."))
            return
        except Exception as e:
            FreeCAD.Console.PrintError(f"SurveySetout: {e}\n")
            self.warn(_t(f"ファイルを読めませんでした。\n{e}", f"The file could not be read.\n{e}"))
            return
        if not points:
            self.warn(_t("座標が見つかりませんでした。\nA列から、点名・X（北）・Y（東）・Z の順に並べてください。",
                         "No coordinates were found.\nUse the order: name, N, E, Z, starting in column A."))
            return
        for key, role in (("station", STATION), ("back", BACK)):
            if key in roles:
                self.set_row(role, *points[roles[key]])
        rest = [p for i, p in enumerate(points) if i not in roles.values()]
        self.take(rest)
        if roles:
            names = [f"{label}: {self.cell(role, 1)}" for key, role, label in (
                ("station", STATION, _t("機械点", "Station")), ("back", BACK, _t("バック点", "Backsight"))) if key in roles]
            self.say("　".join(names) + "<br>" + str(self.lbl_state.text()))

    # ---- 補正
    def open_map(self, *_args):
        lat, lon = self.site or (35.6812, 139.7671)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl(MapPlace.google_url(lat, lon)))

    def grid_for(self, lat, lon):
        """選んだ座標系。自動とUTMなどは、場所から決める"""
        i = self.combo_grid.currentIndex()
        if i >= 4 + len(Survey.ZONES):
            return Survey.nation(i - 4 - len(Survey.ZONES))
        if i >= 4:
            return Survey.japan(list(Survey.ZONES)[i - 4])
        if i == 2 or i == 3:
            return Survey.gauss(lon, 3 if i == 2 else 6)
        if i == 0 and MapPlace.in_japan(lat, lon) and self.near_japan(lat, lon):
            return Survey.japan(Survey.nearest_zone(lat, lon))
        return Survey.utm(lat, lon)

    @staticmethod
    def near_japan(lat, lon):
        """代表点のどれかから約 400 km 以内なら日本とみなす（韓国・台湾などは除く）"""
        if 33.0 < lat < 43.0 and lon < 129.6 and not (lat < 34.8 and lon > 128.0) or lat > 36.9 and lon < 135.0:
            return False
        far = min(math.hypot(p[3] - lat, (p[4] - lon) * math.cos(math.radians(lat))) for p in Survey.PLACES)
        return far < 3.6 and not (lat < 25.5 and lon < 122.8)

    def correction(self):
        """(補正の係数, 説明の一覧, 困りごと)"""
        way = self.combo_way.currentIndex()
        self.site = None
        if way == OFF:
            return Survey.Correction(), [(_t("補正", "Correction"), _t("なし", "None"))], ""
        level = Survey.height_factor(self.spin_height.value(), self.spin_geoid.value())
        facts, grid = [], None
        if way == VALUE:
            fix = Survey.Correction(self.spin_scale.value(), level)
            facts.append((_t("縮尺係数", "Scale factor"), f"{fix.scale:.8f}"))
        else:
            lat, lon = 36.0, None
            if way == PLACE:
                ja, en, zone, lat, lon = Survey.PLACES[self.combo_place.currentIndex()]
                grid = Survey.japan(zone)
                facts.append((_t("場所", "Location"), _t(f"{ja} の代表点", f"{en}, representative point")))
            else:
                try:
                    found = MapPlace.read(str(self.edit_place.text()))
                    lat, lon = found.pin or found.center
                except MapPlace.PlaceError as e:
                    lon = None
                    if way == MAP:
                        return None, [], (_t("短いリンクは読めません。ブラウザーで開いて、アドレス欄のURLを貼ってください。",
                                             "Short links cannot be read. Open it in a browser and paste the full address.")
                                          if e.reason == "short_link" else
                                          _t("場所を入れてください。", "Enter the location."))
                if way == DRAWING and lon is None:
                    i = self.combo_grid.currentIndex()
                    if i < 4:
                        return None, [], _t("座標系を選ぶか、場所を入れてください。", "Choose a coordinate system, or enter the location.")
                    grid = self.grid_for(0, 0)
                    if grid.lat0:               # 日本の系は、原点と北の座標から緯度のおよその値が分かる
                        first = self.point(STATION)
                        lat = grid.lat0 + (first[0] / 111000.0 if first and abs(first[0]) < 1e6 else 0.0)
                else:
                    grid = self.grid_for(lat, lon)
                    facts.append((_t("場所", "Location"), f"{lat:.5f}, {lon:.5f}"))
            facts.append((_t("座標系", "Coordinate system"), _t(grid.ja, grid.en)))
            if way == DRAWING:
                fix = Survey.Correction(1.0, level, grid, lat)
                facts.append((_t("縮尺係数", "Scale factor"), _t("図面の座標から、線ごとに計算", "Computed for each line from the coordinates")))
                points = [p for p in (self.point(STATION), self.point(BACK)) if p]
                if any(abs(p[1] - grid.east) > 400000 for p in points):
                    return None, facts, _t("図面の Y（東）の座標が、この座標系の範囲から外れています。座標系と図面の単位を確かめてください。",
                                           "The easting is outside this coordinate system. Check the system and the drawing unit.")
            else:
                self.site = (lat, lon)
                y = Survey.offset(grid, lat, lon)
                fix = Survey.Correction(Survey.line_scale(y, y, grid.k0, Survey.radius(lat)), level, None, lat)
                facts.append((_t("縮尺係数", "Scale factor"), f"{fix.scale:.8f}"))
                if abs(y) > 400000:
                    return None, facts, _t("場所が、この座標系の範囲から外れています。", "The location is outside this coordinate system.")
        facts += [(_t("現場の標高", "Site elevation"), f"{self.spin_height.value():.1f} m"),
                  (_t("ジオイド高", "Geoid height"), f"{self.spin_geoid.value():.1f} m"),
                  (_t("投影補正 R/(R+H+N)", "Elevation factor R/(R+H+N)"), f"{level:.8f}")]
        return fix, facts, ""

    def refresh(self, *_args):
        way = self.combo_way.currentIndex()
        self.combo_place.setEnabled(way == PLACE)
        self.edit_place.setEnabled(way in (MAP, DRAWING))
        self.combo_grid.setEnabled(way in (MAP, DRAWING))
        self.spin_scale.setEnabled(way == VALUE)
        self.spin_height.setEnabled(way != OFF)
        self.spin_geoid.setEnabled(way != OFF)
        self.spin_ih.setEnabled(self.chk_height.isChecked())
        self.spin_th.setEnabled(self.chk_height.isChecked())
        fix, facts, trouble = self.correction()
        inside = way in (PLACE, MAP) and self.site is not None and MapPlace.in_japan(*self.site)
        self.btn_height.setEnabled(inside)
        self.btn_geoid.setEnabled(inside)
        lines = ["　".join(f"{k}: {v}" for k, v in facts if way != OFF)] if facts else []
        if trouble:
            lines.append(f"<span style='color:#b34700;'>{trouble}</span>")
        elif way == OFF:
            lines = [_t("図面の距離を、そのまま現地の距離にします。", "Drawing distances are used as field distances.")]
        elif fix.grid is None:
            total = fix.scale * fix.level
            lines.append(_t(f"<b>図面の 100.000 m → 現地で {100.0 / total:.4f} m</b>（合計の係数 {total:.8f}）",
                            f"<b>100.000 m in the drawing = {100.0 / total:.4f} m in the field</b> (combined factor {total:.8f})"))
            if way == PLACE:
                lines.append(_t("県内でも場所で少し変わります。正確に出したいときは「場所から計算する」を選んでください。",
                                "The value varies within a prefecture. For a precise value, use the location."))
        self.lbl_factor.setText("<br>".join(x for x in lines if x))
        self.trouble = trouble
        self.forget()

    def open_geoid(self, *_args):
        """国土地理院の計算ページを開く（ジオイドのデータは、申請なしでは組み込めない）"""
        lat, lon = self.site
        QtGui.QDesktopServices.openUrl(QtCore.QUrl(GEOID_PAGE))
        place = f"{lat:.5f}, {lon:.5f}（{Survey.dms(lat)}, {Survey.dms(lon)}）"
        self.say(_t(f"国土地理院のページに、緯度・経度 {place} を入れて計算し、出た値をジオイド高の欄に打ってください。",
                    f"Enter latitude and longitude {place} on the page, then type the result in the geoid height box."))

    def find_height(self, *_args):
        self.setCursor(QtCore.Qt.WaitCursor)
        try:
            found, _used = ElevationTiles.heights(np.array([self.site[0]]), np.array([self.site[1]]), 5.0)
        except ElevationTiles.TileError as e:
            FreeCAD.Console.PrintError(f"SurveySetout: {e}\n")
            self.warn(_t("標高を受け取れませんでした。インターネットにつながっているか確かめてください。",
                         "The elevation could not be downloaded. Check the internet connection."))
            return
        finally:
            self.unsetCursor()
        if not np.isfinite(found[0]):
            self.warn(_t("この場所の標高のデータはありませんでした。", "No elevation data for this location."))
            return
        self.spin_height.setValue(float(found[0]))
        text = _t(f"標高 {float(found[0]):.1f} m（出典: 国土地理院 標高タイル）",
                  f"Elevation {float(found[0]):.1f} m (source: Geospatial Information Authority of Japan)")
        if self.combo_way.currentIndex() == PLACE:
            text += _t("<br><span style='color:#b34700;'>これは県の代表点の標高です。現場の標高が分かるときは、打ち直してください。</span>",
                       "<br><span style='color:#b34700;'>This is the elevation of the representative point. Type the site elevation if you know it.</span>")
        self.say(text)

    # ---- 計算
    def say(self, text):
        self.lbl_state.setText(text)

    def warn(self, text):
        QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), text)

    def calculate(self, *_args):
        self.pick_off()
        fix, facts, trouble = self.correction()
        if trouble:
            self.warn(trouble)
            return False
        station, back = self.point(STATION), self.point(BACK)
        if station is None or back is None:
            self.warn(_t("機械点とバック点を入れてください。", "Enter the station and the backsight."))
            return False
        rows = self.targets()
        broken = [str(r + 1) for r, _n, p in rows if p is None]
        if broken:
            self.warn(_t(f"{'、'.join(broken[:5])} 行目の座標を読めません。", f"The coordinates in row {', '.join(broken[:5])} cannot be read."))
            return False
        heights = (self.spin_ih.value(), self.spin_th.value()) if self.chk_height.isChecked() else None
        try:
            first, others = Survey.observe(station, back, [(n, p) for _r, n, p in rows], fix, heights)
        except Survey.SurveyError as e:
            self.warn({"same_back": _t("機械点とバック点が同じ位置です。", "The station and the backsight are the same point."),
                       "empty": _t("対象点を入れてください。", "Add at least one target."),
                       "same_station": _t(f"対象点「{e.name}」が、機械点と同じ位置です。", f"Target \"{e.name}\" is at the station.")}[e.reason])
            return False
        first["name"] = self.cell(BACK, 1)
        self.answer = {"station": (self.cell(STATION, 1), station), "back": first, "targets": others, "facts": facts, "heights": heights}
        self.busy = True
        for row, item in [(BACK, first)] + list(zip((r for r, _n, _p in rows), others)):
            for col, text in ((5, f"{item['plan']:.3f}"), (6, f"{item['field']:.3f}"),
                              (7, Survey.dms(item["angle"])), (8, Survey.dms(item["azimuth"]))):
                self.put(row, col, text, True)
        self.busy = False
        self.table.resizeColumnsToContents()
        self.btn_save.setEnabled(True)
        if self.chk_draw.isChecked():
            self.draw()
        self.say(_t(f"<b>{len(others)} 点を計算しました。</b>現地でバック点の距離 {first['field']:.3f} m を確かめてから始めてください。",
                    f"<b>{len(others)} target(s) calculated.</b> In the field, first check the backsight distance: {first['field']:.3f} m."))
        return True

    def pick_off(self):
        for button in self.picks:
            button.setChecked(False)
        self.watch(False)

    def draw(self):
        """観測の線と点名を、1つのまとまりとして図面に描く。前に描いた物は入れ替える"""
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Survey")
        k = 1.0 if self.combo_unit.currentIndex() == 1 else 1000.0

        def _v(p, up=0.0):
            return FreeCAD.Vector(p[1] * k, p[0] * k, p[2] * k + up)

        (name, station), back, targets = self.answer["station"], self.answer["back"], self.answer["targets"]
        far = max([back["plan"]] + [t["plan"] for t in targets]) * k
        try:
            with undo_step(doc, "SurveySetout"):
                old = doc.getObject("SurveySetout")
                if old is not None:
                    for child in list(old.Group):
                        doc.removeObject(child.Name)
                    doc.removeObject(old.Name)
                group = doc.addObject("App::DocumentObjectGroup", "SurveySetout")
                group.Label = _t("測量計算", "Survey setout")
                size = far * 0.025
                letters = Letters(size)
                marks = [(name, station, "ST"), (back["name"], back["point"], "BS")]
                marks += [(t["name"], t["point"], f"No.{i}") for i, t in enumerate(targets, 1)]
                names = []
                for text, p, spare in marks:                    # 使うフォントには英数字しかないので、日本語の点名は記号で書く
                    plain = "".join(text.split())
                    names.append(letters.write(plain if plain and all(32 < ord(c) < 127 for c in plain) else spare, _v(p) + FreeCAD.Vector(-size * 0.5, size, 0), 0.0))
                shapes = [("BackLine", _t("バック点への線", "Backsight line"), Part.makeLine(_v(station), _v(back["point"])), (0.10, 0.35, 0.85)),
                          ("TargetLines", _t("対象点への線", "Target lines"),
                           Part.makeCompound([Part.makeLine(_v(station), _v(t["point"])) for t in targets]), (0.10, 0.60, 0.25))]
                if names:
                    shapes.append(("PointNames", _t("点名", "Point names"), Part.makeCompound(names), (0.86, 0.10, 0.12)))
                for key, label, shape, color in shapes:
                    obj = doc.addObject("Part::Feature", f"Survey_{key}")
                    obj.Label, obj.Shape = label, shape
                    view = getattr(obj, "ViewObject", None)
                    if view is not None:
                        view.ShapeColor, view.LineColor = color, color
                        view.LineWidth = 2
                        view.Selectable = False         # 次に点を選ぶとき、じゃまにならないように
                        if key == "PointNames":
                            view.DisplayMode = "Shaded"  # 縁の線と点を出さないほうが、小さくても読める
                    group.addObject(obj)
                doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"SurveySetout: {e}\n")

    # ---- 逆の計算
    def facts_text(self):
        """距離の補正の設定を1行で。計算書の2行目の見出しと同じ書き方"""
        _fix, facts, trouble = self.correction()
        return trouble or " / ".join(f"{k}: {v}" for k, v in facts)

    def adopt(self, ends, targets):
        """計算書から読んだ機械点・バック点・対象点に入れ替える"""
        self.table.setRowCount(TARGET)
        for role, (name, p) in zip((STATION, BACK), ends):
            self.set_row(role, name, p)
        for name, p in targets[:MAX_TARGETS]:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.set_row(row, name, p)
        self.forget()

    def open_return(self, *_args):
        self.pick_off()
        if self.dlg_return is None:             # 閉じても、打った値を残しておく
            self.dlg_return = ReturnDialog(self, Letters, Excel.read_rows)
        else:
            self.dlg_return.renew()
        self.dlg_return.exec()

    # ---- Excel
    def export(self, *_args):
        if self.answer is None and not self.calculate():
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, _t("Excelに書き出す", "Export to Excel"), _t("測量計算書.xlsx", "survey_setout.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            SheetFile.save(path, sheets_of(self.answer))
        except OSError as e:
            FreeCAD.Console.PrintError(f"SurveySetout: {e}\n")
            self.warn(_t("保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてからもう一度押してください。",
                         "The file could not be saved. If it is open in Excel, close it and try again."))
            return
        QtWidgets.QMessageBox.information(self, str(self.windowTitle()), _t(
            f"書き出しました。\n{path}\n\nA4横で印刷でき、現地で測った値を書く欄があります。\n書き込んだ表は「測った値から点を出す」で読み込めます。",
            f"Saved.\n{path}\n\nIt prints on A4 landscape and has columns for the measured values.\nImport the filled sheet with \"Points from measured values\"."))

    def leave(self, *_args):
        """「閉じる」でも × でも Esc でも、図面のクリックを受け取るのをやめる"""
        self.pick_off()
        if self in _open:
            _open.remove(self)


def sheets_of(result):
    """計算結果から、現場に持っていく表を作る"""
    (name, station), back, targets, heights = result["station"], result["back"], result["targets"], result["heights"]
    titles = [_t("No.", "No."), _t("点名", "Point"), _t("X（北） m", "N (m)"), _t("Y（東） m", "E (m)"), _t("Z m", "Z (m)"),
              _t("図面の距離 m", "Drawing (m)"), _t("現地の距離 m", "Field dist. (m)"), _t("夾角（右回り）", "Angle (cw)"),
              _t("方向角", "Azimuth")]
    widths = [6, 16, 15, 15, 11, 14, 15, 17, 15]
    if heights:
        titles += [_t("斜距離 m", "Slope (m)"), _t("天頂角", "Zenith")]
        widths += [13, 15]
    first = len(titles)
    titles += [_t("測った距離 m", "Measured (m)"), _t("差 mm", "Diff. (mm)"), _t("測った夾角", "Measured angle"), _t("済", "Done")]
    widths += [15, 10, 16, 7]
    wide = len(titles)

    def _place(label, text, p):
        return [(label, "label"), (text, "cell"), (p[0], "metre"), (p[1], "metre"), (p[2], "metre")]

    rows = [[(_t("測量計算書（距離と夾角）", "Survey Setout Sheet: Distances and Angles"), "title")],
            [(_t("現場名:", "Site:"), "bold"), None, None, None, (_t("日付:", "Date:"), "bold"), None, (_t("観測者:", "Observer:"), "bold"),
             None, (_t("器械:", "Instrument:"), "bold")],
            [("", "head")] + [(t, "head") for t in titles[1:5]]
            + [(_t("図面の距離 m", "Drawing (m)"), "head"), (_t("現地の距離 m", "Field dist. (m)"), "head"), (_t("夾角（右回り）", "Angle (cw)"), "head"),
               (_t("方向角", "Azimuth"), "head")],
            _place(_t("機械", "ST"), name, station) + [("", "cell")] * 4,
            _place(_t("後視", "BS"), back["name"], back["point"])
            + [(round(back["plan"], 3), "metre"), (round(back["field"], 3), "strong"), ("0°00′00″", "angle"), (Survey.dms(back["azimuth"]), "deg")]]
    facts = " / ".join(f"{k}: {v}" for k, v in result["facts"])
    if heights:
        facts += _t(f" / 器械高: {heights[0]:.3f} m / 目標高: {heights[1]:.3f} m", f" / Instrument height: {heights[0]:.3f} m / Target height: {heights[1]:.3f} m")
    rows += [[(facts, "note")],
             [(_t("使い方: 機械点に器械を据え、バック点を 0°00′00″ に合わせます。バック点の距離を確かめてから、右回りに夾角と「現地の距離」を出します。測った夾角は 45.30'15\" のように書きます。",
                  "How to use: set up on ST, sight BS and set 0°00′00″. Check the BS distance, then turn each angle clockwise and set out the field distance. Write measured angles like 45.30'15\"."), "note")],
             [(t, "head") for t in titles]]
    top = len(rows)
    field, measured = SheetFile.column(6), SheetFile.column(first)
    for i, t in enumerate(targets, 1):
        r = top + i
        line = [(i, "center"), (t["name"], "cell")] + [(round(v, 4), "metre") for v in t["point"]]
        line += [(round(t["plan"], 3), "metre"), (round(t["field"], 3), "strong"), (Survey.dms(t["angle"]), "angle"), (Survey.dms(t["azimuth"]), "deg")]
        if heights:
            line += [(round(t["slope"], 3), "metre"), (Survey.dms(t["zenith"]), "deg")]
        line += [("", "write"), (SheetFile.Formula(f'IF({measured}{r}="","",ROUND(({measured}{r}-{field}{r})*1000,0))'), "milli"), ("", "mark"), ("□", "center")]
        rows.append(line)
    last = SheetFile.column(wide - 1)
    main = SheetFile.Sheet(_t("測量計算書", "Setout"), widths, rows, top, True, [f"A1:{last}1", f"A6:{last}6", f"A7:{last}7"])

    about = [[(_t("計算の条件", "How the values were calculated"), "title")], []]
    about += [[(k, "label"), (v, "cell")] for k, v in result["facts"]]
    about += [[], [(_t("線ごとの係数", "Factor of each line"), "bold")],
              [(_t("点名", "Point"), "head"), (_t("縮尺係数 × 投影補正", "Scale x elevation factor"), "head")],
              [(back["name"], "cell"), (back["factor"], "factor")]]
    about += [[(t["name"], "cell"), (t["factor"], "factor")] for t in targets]
    about += [[]] + [[(x, "note")] for x in (
        _t("現地の距離 = 図面の距離 ÷（縮尺係数 × 投影補正）", "Field distance = drawing distance / (scale factor x elevation factor)"),
        _t("投影補正 = R ÷（R + 標高 + ジオイド高）、R = 6,370,000 m", "Elevation factor = R / (R + elevation + geoid height), R = 6,370,000 m"),
        _t("日本の式は「公共測量 作業規程の準則 付録6 計算式集」による", "Formulas follow the Japanese public survey standard"),
        _t("光波測距儀に、気温・気圧・プリズム定数の補正を別に入れてください。器械の側で縮尺補正をするときは、二重に補正しないでください。",
           "Set temperature, pressure and the prism constant on the instrument. Do not apply the scale factor twice if the instrument also applies it."))]
    return [main, SheetFile.Sheet(_t("計算の条件", "Conditions"), [34, 46], about, 0, False)]


# ---------------------------------------------------------------- コマンド
class Tool_SurveySetout:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "survey_setout.png").replace("\\", "/"),
            "MenuText": "光波測距儀の距離と夾角の計算",
            "ToolTip": "図面の機械点とバック点から、対象点までの距離と夾角を計算し、現場で使う表をExcelに書き出します",
        }

    def Activated(self):
        if _open:                               # 開いていれば、前に出すだけ
            _open[0].show()
            _open[0].raise_()
            _open[0].activateWindow()
            return
        dlg = SurveyDialog(parent=FreeCADGui.getMainWindow())
        _open.append(dlg)
        dlg.show()                              # 図面をクリックできるように、画面を止めずに開く


FreeCADGui.addCommand("Construction_SurveySetout", Tool_SurveySetout())

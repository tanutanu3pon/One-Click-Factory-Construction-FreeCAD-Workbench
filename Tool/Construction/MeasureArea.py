# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MeasureArea.py
"""現場の面積を求める。座標法・三斜法・三辺法（巻尺）の求積表をExcelに出す"""
import datetime
import math
import os

import FreeCAD
import FreeCADGui
import Part

import Core.AreaSheet as AreaSheet
import Core.RoadGeometry as RoadGeometry
import Core.SheetFile as SheetFile
import Core.SimaFile as SimaFile
import Core.Survey as Survey
import Core.SurveyGuide as SurveyGuide
import Tool.Construction.MakeExcelSurface as Excel
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.PointSnap import PointSnap, world_shape
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.TextShape import Writer, face_of
from Core.Undo import undo_step
from Tool.Construction.MakePathRoad import selected_edges
from Tool.Convert.ImportSIMA import SimaDialog, ask_file, draw as draw_sima

PICTURE = (430, 330)
NAME, NORTH, EAST, HIGH, SIDE, ANGLE = range(6)
MAX_POINTS = 2000
COLORS = ((0.20, 0.55, 0.90), (0.25, 0.70, 0.40), (0.95, 0.62, 0.15), (0.62, 0.42, 0.85), (0.15, 0.68, 0.70), (0.90, 0.42, 0.55))
MINUS = (0.62, 0.62, 0.65)

_open = []                                      # 開いている画面


def own(obj):
    """このツールが描いた物"""
    return obj.Name.startswith("MeasureArea")


def why(e):
    """面積を出せない理由を、画面に出す言葉にする"""
    f = e.facts
    if e.reason == "few":
        return _t("点を3つ以上入れてください。", "Enter at least three points.")
    if e.reason == "same":
        return _t(f"「{f[1]}」と「{f[2]}」が同じ位置です。どちらかを消してください。", f"\"{f[1]}\" and \"{f[2]}\" are at the same position. Delete one.")
    if e.reason == "cross":
        return _t(f"線が交わっています（{f[1]}→{f[2]} と {f[3]}→{f[4]}）。点の順番を直してください。",
                  f"The outline crosses itself ({f[1]}-{f[2]} and {f[3]}-{f[4]}). Fix the point order.")
    if e.reason == "sides":
        return _t(f"「{f[0]}」の3つの長さでは、三角形になりません（1つの辺は、ほかの2つの合計より短くなります）。",
                  f"The three lengths of \"{f[0]}\" do not form a triangle.")
    return _t("点が一直線に並んでいて、面積がありません。", "The points lie on a line.")


# ---------------------------------------------------------------- 図面の線や面から、区画を取り出す
def loops_of(edges, scale):
    """つながった線を、閉じた区画にする: ([(点の並び（北, 東, 高さ）, {辺の番号: 弓形の面積}), ...], 閉じていない線の数)"""
    pieces, arcs = [], {}

    def _p(q):
        return q.x / scale, q.y / scale, q.z / scale

    def _key(a, b):
        return frozenset((round(a[0], 5), round(a[1], 5)) if i == 0 else (round(b[0], 5), round(b[1], 5)) for i in (0, 1))

    for edge in edges:
        curve = getattr(edge, "Curve", None)
        ends = [v.Point for v in edge.Vertexes]
        if len(ends) == 2 and abs((ends[1] - ends[0]).Length - edge.Length) <= edge.Length * 1e-7:
            pieces.append([_p(q) for q in ends])
        elif curve is not None and hasattr(curve, "Radius") and hasattr(curve, "Center") and not hasattr(curve, "MajorRadius"):
            angle = edge.Length / curve.Radius
            count = max(2, math.ceil(angle / (math.pi / 2) - 1e-6))
            spots = [_p(q) for q in edge.discretize(Number=count + 1)]
            for a, b in zip(spots, spots[1:]):
                pieces.append([a, b])
                r = curve.Radius / scale
                arcs[_key(a, b)] = (AreaSheet.bow_area(r, 2 * math.asin(min(1.0, math.dist(a, b) / 2 / r))), _p(curve.Center))
        else:                                           # スプラインやだ円は、細かい折れ線にする
            spots = [_p(q) for q in edge.discretize(Number=max(13, min(121, int(edge.Length / scale / 0.5) + 2)))]
            pieces += [[a, b] for a, b in zip(spots, spots[1:])]
    out, opened = [], 0
    for points, _ways, closed in RoadGeometry.join_edges(pieces, 0.002):
        if not closed and math.dist(points[0], points[-1]) > 0.002:
            opened += 1
            continue
        if math.dist(points[0], points[-1]) <= 0.002:
            points = points[:-1]
        if len(points) < 3:
            continue
        plan = [(p[1], p[0], p[2]) for p in points]
        left, bows = AreaSheet.signed(plan) > 0, {}
        for i, (a, b) in enumerate(zip(points, points[1:] + points[:1])):
            hit = arcs.get(_key(a, b))
            if hit:
                size, middle = hit
                inside = ((b[0] - a[0]) * (middle[1] - a[1]) - (b[1] - a[1]) * (middle[0] - a[0]) > 0) == left
                bows[i] = size if inside else -size     # 中心が内側にある円弧は、外へふくらむ
        out.append((plan, bows))
    return out, opened


def chosen_loops(scale):
    """選んである面・線から区画を取り出す: ([(点の並び, 弓形, 引くか), ...], 閉じていない線の数)"""
    out, faces, opened = [], [], 0
    for s in FreeCADGui.Selection.getSelectionEx() if FreeCAD.ActiveDocument else []:
        names = [n for n in (s.SubElementNames or ()) if n.split(".")[-1].startswith("Face")]
        shape = world_shape(s.Object)
        if shape is None:
            continue
        if names:
            faces += [shape.getElement(n.split(".")[-1]) for n in names]
        elif shape.Faces and not shape.Solids and not s.SubElementNames:
            faces += shape.Faces
    for face in faces:
        for wire in face.Wires:
            found, bad = loops_of(wire.Edges, scale)
            opened += bad
            out += [(points, bows, not wire.isSame(face.OuterWire)) for points, bows in found]
    if not faces:
        found, opened = loops_of(selected_edges() if FreeCAD.ActiveDocument else [], scale)
        out = [(points, bows, False) for points, bows in found]
    return out, opened


# ---------------------------------------------------------------- 求積表
def size_text(value):
    return _t(f"{value:,.2f} m²（{value * AreaSheet.TSUBO:,.2f} {_t('坪', 'tsubo')}）", f"{value:,.2f} m² ({value / 10000:,.4f} ha)")


def sheets_of(site, lots, taped, v):
    """求積表のシート。lots = [Lot, ...]、taped = AreaSheet.taped の結果か None"""
    digits, way = v["digits"], v["way"]
    tail = _t(f"面積は小数点以下{digits}桁で{'切り捨て' if way == 'cut' else '四捨五入'}", f"Areas {'truncated' if way == 'cut' else 'rounded'} to {digits} decimals")
    today = _t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}")
    out = []
    if lots:
        rows = [[(_t("面積の一覧", "Area Summary"), "title")], [(_t(f"現場名: {site}", f"Site: {site}"), "note")], [(f"{today}　{tail}", "note")], [],
                [(h, "head") for h in (_t("区画", "Lot"), _t("座標法 m²", "Coordinates, m²"), _t("三斜法 m²", "Triangles, m²"), _t("坪", "Tsubo"), _t("a（アール）", "Ares"),
                                       _t("周囲 m", "Perimeter, m"), _t("傾きを入れた面積 m²", "Sloped area, m²"), _t("合計で", "In total"))]]
        for lot in lots:
            slope = lot.slope()
            rows.append([(lot.title, "cell"), (lot.area, "strong"), (AreaSheet.cut(lot.split()[1], digits, way), "metre"), (round(lot.area * AreaSheet.TSUBO, 2), "metre"),
                         (round(lot.area / 100, 4), "metre"), (round(lot.border(), 3), "metre"), ("" if slope is None else round(slope, 3), "metre"),
                         (_t("引く", "minus") if lot.minus else _t("足す", "plus"), "center")])
        whole = AreaSheet.total(lots, digits, way)
        rows.append([(_t("合計", "Total"), "label"), (whole, "strong"), ("", "cell"), (round(whole * AreaSheet.TSUBO, 2), "metre"), (round(whole / 100, 4), "metre"), ("", "cell"), ("", "cell"), ("", "cell")])
        rows += [[], [(_t("座標法が正確な値です。三斜法は、底辺と高さを cm に丸めてから計算するので、少し違います。", "The coordinate method is exact. The triangle method uses lengths rounded to 1 cm, so it differs slightly."), "note")],
                 [(_t("登記に使う地積測量図は、土地家屋調査士に相談してください。", "Consult a licensed surveyor for documents used in land registration."), "note")]]
        out.append(SheetFile.Sheet(_t("面積の一覧", "Summary"), [18, 16, 16, 12, 14, 14, 20, 10], rows, 5))

        rows = [[(_t("座標求積表", "Areas by Coordinates"), "title")], [(f"{today}　{tail}", "note")]]
        for lot in lots:
            rows += [[], [(_t(f"区画: {lot.title}", f"Lot: {lot.title}"), "bold")],
                     [(h, "head") for h in (_t("点名", "Point"), _t("Xn（北）", "Xn (N)"), _t("Yn（東）", "Yn (E)"),
                                            "Yn+1 − Yn−1", "Xn ×（Yn+1 − Yn−1）", _t("距離 m", "Distance, m"), _t("方向角", "Azimuth"), _t("内角", "Angle"))]]
            for name, x, y, d, product, long, head, inner in lot.rows():
                rows.append([(name, "cell"), (x, "metre"), (y, "metre"), (round(d, 3), "metre"), (round(product, 6), "metre"),
                             (round(long / lot.factor, 3), "metre"), (Survey.dms(head), "angle"), (Survey.dms(inner), "angle")])
            double = sum(r[4] for r in lot.rows())
            rows += [[None, None, None, (_t("倍面積", "Double area"), "label"), (round(abs(double), 6), "metre")],
                     [None, None, None, (_t("÷ 2", "÷ 2"), "label"), (round(abs(double) / 2, 6), "metre")]]
            for i, bow in sorted(lot.bows.items()):
                rows.append([None, None, None, (_t(f"弓形 {lot.names[i]}→{lot.names[(i + 1) % len(lot.names)]}", f"Arc {lot.names[i]}-{lot.names[(i + 1) % len(lot.names)]}"), "label"), (round(bow, 6), "metre")])
            if abs(lot.factor - 1) > 1e-12:
                rows.append([None, None, None, (_t("÷ 縮尺係数の2乗", "÷ scale factor²"), "label"), (round(lot.exact, 6), "metre")])
            rows.append([None, None, None, (_t("面積 m²", "Area, m²"), "label"), (lot.area, "strong")])
        out.append(SheetFile.Sheet(_t("座標求積表", "Coordinates"), [16, 17, 17, 22, 24, 13, 16, 16], rows, 0))

        rows = [[(_t("三斜求積表", "Areas by Triangles"), "title")], [(_t("底辺と高さは、小数点以下2桁に四捨五入しています。番号は、図面の三角形の番号です。", "Base and height are rounded to 2 decimals. Numbers match the drawing."), "note")]]
        for lot in lots:
            parts, area = lot.split()
            rows += [[], [(_t(f"区画: {lot.title}", f"Lot: {lot.title}"), "bold")],
                     [(h, "head") for h in (_t("番号", "No."), _t("三角形の点", "Points"), _t("底辺 m", "Base, m"), _t("高さ m", "Height, m"), _t("倍面積 m²", "Double area, m²"))]]
            rows += [[(n, "center"), ("・".join(lot.names[i] for i in t), "cell"), (a, "metre"), (b, "metre"), (c, "metre")] for n, (t, a, b, c) in enumerate(parts, 1)]
            rows.append([None, None, None, (_t("倍面積の合計", "Sum"), "label"), (round(sum(p[3] for p in parts), 4), "metre")])
            if lot.bows:
                rows.append([None, None, None, (_t("弓形の合計", "Arcs"), "label"), (round(lot.bow, 6), "metre")])
            rows.append([None, None, None, (_t("面積 m²", "Area, m²"), "label"), (AreaSheet.cut(area, digits, way), "strong")])
        out.append(SheetFile.Sheet(_t("三斜求積表", "Triangles"), [9, 34, 16, 18, 20], rows, 0, False))
    if taped:
        items, whole = taped
        rows = [[(_t("三辺求積表（巻尺で測った三角形）", "Areas by Three Sides (Tape)"), "title")], [(_t(f"現場名: {site}", f"Site: {site}"), "note")], [(f"{today}　{tail}", "note")],
                [("S = √( s (s − a)(s − b)(s − c) )　　s =（a + b + c）÷ 2", "note")],
                [(h, "head") for h in (_t("三角形", "Triangle"), "a m", "b m", "c m", "s", _t("面積 m²", "Area, m²"), _t("合計で", "In total"))]]
        rows += [[(name, "cell"), (a, "metre"), (b, "metre"), (c, "metre"), (round(s, 4), "metre"), (round(size, 6), "metre"),
                  (_t("引く", "minus") if minus else _t("足す", "plus"), "center")] for name, a, b, c, s, size, minus in items]
        rows.append([(_t("合計", "Total"), "label"), None, None, None, None, (AreaSheet.cut(whole, digits, way), "strong")])
        out.append(SheetFile.Sheet(_t("三辺求積表", "Three sides"), [18, 12, 12, 12, 13, 18, 10], rows, 5, False))
    return out


# ---------------------------------------------------------------- 画面
class AreaDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(AreaDialog, self).__init__(parent)
        self.setWindowTitle(_t("現場の面積を計算（座標法・三斜法・三辺法）", "Site Area (Coordinates, Triangles, Three Sides)"))
        self.resize(1000, 780)
        self.busy, self.lots, self.now = True, [self.blank(1)], 0
        self.ready_lots, self.ready_tape, self.site = [], None, ""
        self.snap = PointSnap(self.snapped, self.tip_text, own)
        layout = QtWidgets.QVBoxLayout(self)
        self.tabs = QtWidgets.QTabWidget()
        layout.addWidget(self.tabs, 1)

        def _button(row, text, slot, check=False, bold=False):
            button = QtWidgets.QPushButton(text)
            button.setCheckable(check)
            button.setAutoDefault(False)
            if bold:
                button.setStyleSheet("font-weight: bold;")
            button.clicked.connect(slot)
            row.addWidget(button)
            return button

        # ---- 1. 座標
        page = QtWidgets.QWidget()
        side = QtWidgets.QVBoxLayout(page)
        self.tabs.addTab(page, _t("① 図面や座標から", "1. From a drawing or coordinates"))
        side.addWidget(QtWidgets.QLabel(_t("点の入れ方を、4つから選んでください。点は、区画のまわりを順に並べます。", "Choose one of four ways to enter the points, in order around the lot.")))
        row = QtWidgets.QHBoxLayout()
        side.addLayout(row)
        self.btn_pick = _button(row, _t("図面の点を順にクリック", "Click points in the drawing"), self.pick, True, True)
        _button(row, _t("選んである線・面から", "From the selected lines or faces"), self.add_selected, bold=True)
        _button(row, _t("SIMAを読み込む", "Import SIMA"), self.import_sima, bold=True)
        _button(row, _t("CSV・Excelを読み込む", "Import CSV / Excel"), self.import_points, bold=True)
        row.addWidget(QtWidgets.QLabel(_t("図面の単位:", "Drawing unit:")))
        self.combo_unit = QtWidgets.QComboBox()
        self.combo_unit.addItems(["1 = 1 mm", "1 = 1 m"])
        row.addWidget(self.combo_unit)
        row = QtWidgets.QHBoxLayout()
        side.addLayout(row)
        row.addWidget(QtWidgets.QLabel(_t("区画:", "Lot:")))
        self.combo_lot = QtWidgets.QComboBox()
        self.combo_lot.currentIndexChanged.connect(self.turn)
        row.addWidget(self.combo_lot, 2)
        row.addWidget(QtWidgets.QLabel(_t("名前:", "Name:")))
        self.edit_title = QtWidgets.QLineEdit()
        self.edit_title.textChanged.connect(self.renamed)
        row.addWidget(self.edit_title, 1)
        self.chk_minus = QtWidgets.QCheckBox(_t("合計から引く（建物・池など）", "Subtract from the total"))
        self.chk_minus.toggled.connect(self.edited)
        row.addWidget(self.chk_minus)
        _button(row, _t("区画を足す", "Add a lot"), self.add_lot)
        _button(row, _t("この区画を消す", "Delete this lot"), self.delete_lot)
        middle = QtWidgets.QHBoxLayout()
        side.addLayout(middle, 1)
        self.table = QtWidgets.QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([_t("点名", "Name"), _t("X（北）m", "N (m)"), _t("Y（東）m", "E (m)"), _t("高さ m", "Z (m)"),
                                              _t("次の点まで m", "To next (m)"), _t("内角", "Angle")])
        self.table.itemChanged.connect(self.edited)
        middle.addWidget(self.table, 1)
        self.picture = QtWidgets.QLabel()
        middle.addWidget(self.picture)
        row = QtWidgets.QHBoxLayout()
        side.addLayout(row)
        _button(row, _t("行を足す", "Add a row"), self.add_row)
        _button(row, _t("上へ", "Up"), lambda *_a: self.shift(-1))
        _button(row, _t("下へ", "Down"), lambda *_a: self.shift(1))
        _button(row, _t("選んだ行を消す", "Delete rows"), self.delete_rows)
        _button(row, _t("点を全部消す", "Clear points"), self.clear_rows)
        row.addStretch(1)

        # ---- 2. 巻尺
        page = QtWidgets.QWidget()
        side = QtWidgets.QVBoxLayout(page)
        self.tabs.addTab(page, _t("② 巻尺で測った三角形から（三辺法）", "2. From tape measurements (three sides)"))
        side.addWidget(QtWidgets.QLabel(_t(
            "座標がなくても、巻尺だけで面積が出せます。<br>"
            "1. 敷地を、対角線で三角形に分けます（四角なら2つ、五角形なら3つ）。<br>"
            "2. 三角形ごとに、3つの辺の長さ（水平の長さ）を測って、下の表に打ちます。",
            "You can get the area with a tape only.<br>1. Split the site into triangles with diagonals.<br>2. Measure the three sides (horizontal lengths) of each triangle.")))
        self.tape = QtWidgets.QTableWidget(8, 6)
        self.tape.setHorizontalHeaderLabels([_t("名前", "Name"), _t("辺 a m", "Side a (m)"), _t("辺 b m", "Side b (m)"), _t("辺 c m", "Side c (m)"),
                                             _t("引くなら×", "x = subtract"), _t("面積 m²", "Area (m²)")])
        self.tape.itemChanged.connect(self.edited)
        side.addWidget(self.tape, 1)
        row = QtWidgets.QHBoxLayout()
        side.addLayout(row)
        _button(row, _t("行を足す", "Add rows"), self.more_tape)
        _button(row, _t("全部消す", "Clear"), self.clear_tape)
        row.addStretch(1)

        # ---- 下の段
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        row.addWidget(QtWidgets.QLabel(_t("面積の端数:", "Rounding:")))
        self.combo_way = QtWidgets.QComboBox()
        self.combo_way.addItems([_t("小数点以下2桁で切り捨て", "Truncate to 2 decimals"), _t("小数点以下2桁で四捨五入", "Round to 2 decimals"),
                                 _t("小数点以下3桁で切り捨て", "Truncate to 3 decimals"), _t("小数点以下3桁で四捨五入", "Round to 3 decimals")])
        self.combo_way.currentIndexChanged.connect(self.edited)
        row.addWidget(self.combo_way)
        row.addWidget(QtWidgets.QLabel(_t("縮尺係数（公共座標のとき。ふつうは1）:", "Scale factor (national grid; normally 1):")))
        self.spin_factor = QtWidgets.QDoubleSpinBox()
        self.spin_factor.setDecimals(6)
        self.spin_factor.setRange(0.99, 1.01)
        self.spin_factor.setSingleStep(0.00001)
        self.spin_factor.setValue(1.0)
        self.spin_factor.valueChanged.connect(self.edited)
        row.addWidget(self.spin_factor)
        row.addWidget(QtWidgets.QLabel(_t("現場名:", "Site:")))
        self.edit_site = QtWidgets.QLineEdit()
        row.addWidget(self.edit_site, 1)
        self.lbl_result = QtWidgets.QLabel()
        layout.addWidget(self.lbl_result)
        self.lbl_state = QtWidgets.QLabel()
        self.lbl_state.setWordWrap(True)
        layout.addWidget(self.lbl_state)
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        self.btn_draw = _button(row, _t("図面に面積と三角形を描く", "Draw in the drawing"), self.draw, bold=True)
        self.btn_excel = _button(row, _t("求積表をExcelに出す", "Export to Excel"), self.export, bold=True)
        self.btn_sima = _button(row, _t("SIMAに書き出す", "Export SIMA"), self.export_sima)
        _button(row, _t("閉じる", "Close"), self.close)
        for i in range(row.count()):
            item = row.itemAt(i)
            if item is not None and item.widget() is not None:
                item.widget().setMinimumHeight(34)
        self.finished.connect(self.leave)
        self.busy = False
        self.show_lots()

    # ---- 区画
    @staticmethod
    def blank(number, title=None):
        return {"title": title or _t(f"区画{number}", f"Lot {number}"), "minus": False, "rows": [], "bows": {}}

    def lot(self):
        return self.lots[self.now]

    def show_lots(self, now=None):
        """区画の一覧と、選んでいる区画の表を出し直す"""
        self.busy = True
        self.now = min(self.now if now is None else now, len(self.lots) - 1)
        self.combo_lot.clear()
        self.combo_lot.addItems([lot["title"] for lot in self.lots])
        self.combo_lot.setCurrentIndex(self.now)
        self.busy = False
        self.show_rows()

    def show_rows(self):
        self.busy = True
        lot = self.lot()
        self.edit_title.setText(lot["title"])
        self.chk_minus.setChecked(lot["minus"])
        self.table.setRowCount(len(lot["rows"]))
        for r, (name, spot) in enumerate(lot["rows"]):
            for c, text in enumerate([name] + ["" if p is None else f"{p:.3f}" for p in spot]):
                self.put(self.table, r, c, text)
        self.busy = False
        self.refresh()

    @staticmethod
    def put(table, row, col, text, fixed=False):
        item = QtWidgets.QTableWidgetItem(text)
        if fixed:
            item.setFlags(QtCore.Qt.ItemIsSelectable | QtCore.Qt.ItemIsEnabled)
        if col:
            item.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        table.setItem(row, col, item)

    @staticmethod
    def cell(table, row, col):
        item = table.item(row, col)
        return str(item.text()).strip() if item is not None else ""

    def turn(self, *_args):
        if not self.busy:
            self.now = max(0, self.combo_lot.currentIndex())
            self.show_rows()

    def renamed(self, *_args):
        if not self.busy:
            self.lot()["title"] = str(self.edit_title.text()).strip() or _t(f"区画{self.now + 1}", f"Lot {self.now + 1}")
            self.combo_lot.setItemText(self.now, self.lot()["title"])
            self.refresh()

    def add_lot(self, *_args):
        self.lots.append(self.blank(len(self.lots) + 1))
        self.show_lots(len(self.lots) - 1)

    def delete_lot(self, *_args):
        self.lots.pop(self.now)
        self.lots = self.lots or [self.blank(1)]
        self.show_lots(max(0, self.now - 1))

    def adopt(self, items):
        """区画をまとめて足す。items = [(名前 か None, [(点名, (X, Y, Z)), ...], 弓形, 引くか), ...]"""
        self.lots = [lot for lot in self.lots if lot["rows"]]       # 空の区画は、入れ替える
        first = len(self.lots)
        for title, rows, bows, minus in items:
            lot = self.blank(len(self.lots) + 1, title)
            lot.update(rows=list(rows), bows=dict(bows), minus=minus)
            self.lots.append(lot)
        self.show_lots(first)

    # ---- 表
    def edited(self, *_args):
        if self.busy:
            return
        lot, rows = self.lot(), []
        for r in range(self.table.rowCount()):
            spot = [Survey.number(self.cell(self.table, r, c)) for c in (NORTH, EAST, HIGH)]
            rows.append((self.cell(self.table, r, NAME) or f"P{r + 1}", tuple(spot)))
        if [r[1] for r in rows] != [tuple(None if p is None else round(p, 3) for p in r[1]) for r in lot["rows"]]:
            lot["bows"] = {}                        # 座標が変わったら、円弧の分は使えない
            lot["rows"] = rows
        else:
            lot["rows"] = [(new[0], old[1]) for new, old in zip(rows, lot["rows"])]
        lot["minus"] = self.chk_minus.isChecked()
        self.refresh()

    def chosen_rows(self):
        return sorted({i.row() for i in self.table.selectedIndexes()})

    def change(self, rows):
        self.lot().update(rows=rows, bows={})
        self.show_rows()

    def add_row(self, *_args):
        rows = self.lot()["rows"]
        self.change(rows + [(f"P{len(rows) + 1}", (None, None, None))])

    def delete_rows(self, *_args):
        gone = self.chosen_rows()
        if gone:
            self.change([r for i, r in enumerate(self.lot()["rows"]) if i not in gone])

    def clear_rows(self, *_args):
        self.change([])

    def shift(self, step):
        chosen, rows = self.chosen_rows(), list(self.lot()["rows"])
        if len(chosen) != 1 or not 0 <= chosen[0] + step < len(rows):
            return
        i = chosen[0]
        rows[i], rows[i + step] = rows[i + step], rows[i]
        self.change(rows)
        self.table.selectRow(i + step)

    def more_tape(self, *_args):
        self.tape.setRowCount(self.tape.rowCount() + 5)

    def clear_tape(self, *_args):
        self.busy = True
        for r in range(self.tape.rowCount()):
            for c in range(6):
                self.put(self.tape, r, c, "")
        self.busy = False
        self.refresh()

    # ---- 図面から
    def unit(self):
        return 1.0 if self.combo_unit.currentIndex() == 1 else 1000.0

    def survey_point(self, p):
        k = self.unit()
        return p.y / k, p.x / k, p.z / k

    def tip_text(self, p, name):
        north, east, _z = self.survey_point(p)
        return f"{name + '　' if name else ''}X {north:.3f}　Y {east:.3f}"

    def pick(self, *_args):
        if self.btn_pick.isChecked():
            if self.lot()["bows"]:
                self.add_lot()
            self.snap.start()
            self.say(_t("区画のまわりの点を、順にクリックしてください。最初の点をもう一度クリックすると、その区画は終わりで、次の区画に進みます。",
                        "Click the points around the lot in order. Click the first point again to finish the lot and start the next one."))
        else:
            self.snap.stop()
            self.say("")

    def snapped(self, p, name):
        if not self.btn_pick.isChecked():
            return
        spot, rows = tuple(round(c, 6) for c in self.survey_point(p)), self.lot()["rows"]
        full = [r for r in rows if None not in r[1][:2]]
        if full and math.dist(full[0][1][:2], spot[:2]) < 0.001:
            if len(full) >= 3:
                self.add_lot()
                self.say(_t("区画を閉じました。続けて、次の区画の点をクリックできます。終わるときは、ボタンをもう一度押します。",
                            "Lot closed. Click the next lot, or press the button again to finish."))
            return
        if any(math.dist(r[1][:2], spot[:2]) < 0.001 for r in full) or len(rows) >= MAX_POINTS:
            self.say(_t("その点は、もう入っています。", "That point is already in the lot."))
            return
        used = {r[0] for r in rows}
        self.change(rows + [(name if name and name not in used else f"P{len(rows) + 1}", spot)])

    def add_selected(self, *_args):
        try:
            found, opened = chosen_loops(self.unit())
        except Exception as e:
            FreeCAD.Console.PrintError(f"MeasureArea: {e}\n")
            found, opened = [], 0
        found = [f for f in found if len(f[0]) <= MAX_POINTS]
        if not found:
            self.warn(_t("閉じた線か面を選んでから押してください。\nばらばらの線でも、端どうしがつながって一周していれば使えます。",
                         "Select closed lines or faces first.\nSeparate lines also work if they form a closed loop.")
                      + (_t(f"\n\n一周していない線が {opened} 本ありました。端が離れていないか確かめてください。", f"\n\n{opened} line(s) were not closed.") if opened else ""))
            return
        self.adopt([(None, [(f"P{i}", p) for i, p in enumerate(points, 1)], bows, minus) for points, bows, minus in found])
        text = _t(f"{len(found)} 区画を取り込みました。", f"{len(found)} lot(s) added.")
        if opened:
            text += _t(f"一周していない線 {opened} 本は使っていません。", f" {opened} open line(s) skipped.")
        if any(f[1] for f in found):
            text += _t("円弧の部分は、弓形の面積として正確に計算します。", " Arcs are calculated exactly.")
        self.say(text)

    # ---- 読み込み
    def import_sima(self, *_args):
        got = ask_file(self)
        if not got:
            return
        data, title = got
        if not str(self.edit_site.text()).strip():
            self.edit_site.setText(data.name)
        if data.lots:
            self.adopt([(name, [(data.points[i][0], data.points[i][1:]) for i in members], {}, False) for name, members in data.lots])
            self.say(_t(f"SIMAから {len(data.lots)} 区画を読み込みました。", f"{len(data.lots)} lot(s) imported from SIMA."))
            return
        answer = QtWidgets.QMessageBox.question(self, str(self.windowTitle()), _t(
            f"このSIMAには、点が {len(data.points):,} 個ありますが、画地（区画の線）は入っていません。\n\n"
            "「はい」: 点を図面に描きます。描いた点を順にクリックして、区画を作れます。\n"
            "「いいえ」: ファイルの並び順のまま、点を結んで1つの区画にします。",
            f"This SIMA file has {len(data.points):,} points but no lots.\n\n"
            "Yes: draw the points, then click them in order to make a lot.\nNo: connect the points in file order as one lot."),
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)
        if answer == QtWidgets.QMessageBox.Yes:
            self.draw_points(data, title)
        elif len(data.points) > MAX_POINTS:
            self.warn(_t(f"点が多すぎます（{MAX_POINTS:,} 点まで）。", f"Too many points (limit {MAX_POINTS:,})."))
        else:
            self.adopt([(title, [(p[0], p[1:]) for p in data.points], {}, False)])

    def draw_points(self, data, title):
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("SIMA")
        v = SimaDialog(data, title, self).get_values()
        v["scale"] = self.unit()
        try:
            with undo_step(doc, "Import SIMA"):
                draw_sima(doc, data, title, v)
                doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"MeasureArea: {e}\n")
            self.warn(_t(f"点を描けませんでした。\n{e}", f"The points could not be drawn.\n{e}"))
            return
        view = FreeCADGui.activeView() if hasattr(FreeCADGui, "activeView") else None
        if view is not None and hasattr(view, "viewTop"):
            view.viewTop()
            FreeCADGui.SendMsgToActiveView("ViewFit")
        self.btn_pick.setChecked(True)
        self.pick()

    def import_points(self, *_args):
        if not SurveyGuide.ask(self, SurveyGuide.points_guide()):
            return
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, _t("座標の一覧（点名, X, Y, Z）を選ぶ", "Choose a coordinate list (name, N, E, Z)"), "",
                                                        _t("座標の一覧", "Coordinates") + " (*.csv *.txt *.xlsx *.xlsm)")
        if not path:
            return
        try:
            if path.lower().endswith((".xlsx", ".xlsm")):
                points = Survey.points_of(Excel.read_rows(path, 5))
            else:
                with open(path, "rb") as f:
                    points = Survey.read_text(f.read())
        except Survey.SurveyError:
            self.warn(_t("A列に点名がないようです。A列に点名の列を足してください。", "Column A does not seem to hold point names."))
            return
        except Exception as e:
            FreeCAD.Console.PrintError(f"MeasureArea: {e}\n")
            self.warn(_t(f"ファイルを読めませんでした。\n{e}", f"The file could not be read.\n{e}"))
            return
        if not points or len(points) > MAX_POINTS:
            self.warn(_t(f"使える座標は 1〜{MAX_POINTS:,} 点です。{len(points):,} 点ありました。", f"{len(points):,} points found (1 to {MAX_POINTS:,} can be used)."))
            return
        self.adopt([(os.path.splitext(os.path.basename(path))[0], points, {}, False)])

    # ---- 計算
    def say(self, text):
        self.lbl_state.setText(text)

    def warn(self, text):
        QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), text)

    def rules(self):
        i = self.combo_way.currentIndex()
        return {"digits": 2 if i < 2 else 3, "way": "cut" if i % 2 == 0 else "round"}

    def made(self, lot):
        rows = [r for r in lot["rows"] if None not in r[1][:2]]
        if len(rows) < len(lot["rows"]):
            bows = {}
        else:
            bows = lot["bows"]
        return AreaSheet.Lot(lot["title"], [r[0] for r in rows], [(r[1][0], r[1][1], r[1][2] or 0.0) for r in rows], self.spin_factor.value(), lot["minus"], bows, **self.rules())

    def taped(self):
        """巻尺の表を計算する: (結果 か None, 困りごと)"""
        rows = []
        for r in range(self.tape.rowCount()):
            sides = [Survey.number(self.cell(self.tape, r, c)) for c in (1, 2, 3)]
            if None in sides:
                continue
            rows.append((r, (self.cell(self.tape, r, 0) or f"{r + 1}", *sides, bool(self.cell(self.tape, r, 4)))))
        self.busy = True
        for r in range(self.tape.rowCount()):
            self.put(self.tape, r, 5, "", True)
        try:
            if not rows:
                return None, ""
            result = AreaSheet.taped([row for _r, row in rows])
            for (r, _row), done in zip(rows, result[0]):
                self.put(self.tape, r, 5, f"{done[5]:,.3f}", True)
            return result, ""
        except AreaSheet.AreaError as e:
            return None, why(e)
        finally:
            self.busy = False

    def refresh(self, *_args):
        """計算し直して、結果と絵を出す"""
        self.ready_lots, trouble, shown = [], [], None
        for i, lot in enumerate(self.lots):
            try:
                done = self.made(lot)
                self.ready_lots.append(done)
                shown = done if i == self.now else shown
            except AreaSheet.AreaError as e:
                if lot["rows"]:
                    trouble.append(f"{lot['title']}: {why(e)}")
        self.busy = True
        for r in range(self.table.rowCount()):
            for c in (SIDE, ANGLE):
                self.put(self.table, r, c, "", True)
        if shown and len(shown.names) == self.table.rowCount():
            for r, row in enumerate(shown.rows()):
                self.put(self.table, r, SIDE, f"{row[5] / shown.factor:.3f}", True)
                self.put(self.table, r, ANGLE, Survey.dms(row[7]), True)
        self.busy = False
        self.ready_tape, bad = self.taped()
        if bad:
            trouble.append(bad)
        lines, v = [], self.rules()
        if shown:
            slope = shown.slope()
            lines.append(_t(f"<b>{shown.title}: {size_text(shown.area)}</b>　周囲 {shown.border():,.3f} m　三斜法では {AreaSheet.cut(shown.split()[1], **v):,.2f} m²",
                            f"<b>{shown.title}: {size_text(shown.area)}</b>, perimeter {shown.border():,.3f} m, by triangles {AreaSheet.cut(shown.split()[1], **v):,.2f} m²"))
            if slope is not None:
                lines.append(_t(f"傾きを入れた面積（点を三角形で結んだ面）: {slope:,.2f} m²　※法面の面積のめやす", f"Sloped area (surface over the triangles): {slope:,.2f} m²"))
        if len(self.ready_lots) > 1:
            lines.append(_t(f"<span style='font-size:15px;'><b>{len(self.ready_lots)} 区画の合計: {size_text(AreaSheet.total(self.ready_lots, **v))}</b></span>",
                            f"<span style='font-size:15px;'><b>Total of {len(self.ready_lots)} lots: {size_text(AreaSheet.total(self.ready_lots, **v))}</b></span>"))
        if self.ready_tape:
            lines.append(_t(f"<b>巻尺の三角形の合計: {size_text(AreaSheet.cut(self.ready_tape[1], **v))}</b>", f"<b>Tape triangles: {size_text(AreaSheet.cut(self.ready_tape[1], **v))}</b>"))
        lines += [f"<span style='color:#c62828;'>{t}</span>" for t in trouble[:4]]
        self.lbl_result.setText("<br>".join(lines) or _t("点を3つ以上入れると、ここに面積が出ます。", "The area appears here once three points are entered."))
        self.btn_draw.setEnabled(bool(self.ready_lots) and not trouble)
        self.btn_sima.setEnabled(bool(self.ready_lots) and not trouble)
        self.btn_excel.setEnabled(bool(self.ready_lots or self.ready_tape) and not trouble)
        self.paint()

    def paint(self):
        w, h = PICTURE
        image = QtGui.QPixmap(w, h)
        image.fill(QtGui.QColor(255, 255, 255))
        painter = QtGui.QPainter(image)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            self._paint(painter, w, h)
        except Exception as e:                      # 絵が描けなくても、計算は使えるようにする
            FreeCAD.Console.PrintLog(f"MeasureArea: {e}\n")
        finally:
            painter.end()
        self.picture.setPixmap(image)

    def _paint(self, painter, w, h):
        shapes = []
        for i, lot in enumerate(self.lots):
            spots = [r for r in lot["rows"] if None not in r[1][:2]]
            if spots:
                shapes.append((i, lot, spots))
        if not shapes:
            return
        xs = [r[1][1] for _i, _l, s in shapes for r in s]
        ys = [r[1][0] for _i, _l, s in shapes for r in s]
        size = max((max(xs) - min(xs)) / (w - 70), (max(ys) - min(ys)) / (h - 60), 1e-6)
        mx, my = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2

        def _p(spot):
            return QtCore.QPointF(w / 2 + (spot[1] - mx) / size, h / 2 - (spot[0] - my) / size)

        for i, lot, spots in shapes:
            color = [int(c * 255) for c in (MINUS if lot["minus"] else COLORS[i % len(COLORS)])]
            pen = QtGui.QPen(QtGui.QColor(*color))
            pen.setWidthF(3.0 if i == self.now else 1.4)
            painter.setPen(pen)
            painter.setBrush(QtGui.QColor(*color, 60 if i == self.now else 25))
            line = QtGui.QPolygonF([_p(r[1]) for r in spots])
            painter.drawPolygon(line) if len(spots) > 2 else painter.drawPolyline(line)
            if i == self.now and len(spots) <= 60:
                painter.setPen(QtGui.QPen(QtGui.QColor(40, 45, 55)))
                for name, spot in spots:
                    q = _p(spot)
                    painter.drawText(QtCore.QRectF(q.x() + 4, q.y() - 16, 90, 16), QtCore.Qt.AlignLeft, name)

    # ---- 出力
    def draw(self, *_args):
        """区画の面・三角形・点名・面積を、図面に描く"""
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Area")
        k = self.unit()

        def _add(group, name, label, shape, color, flat=False, clear=0):
            obj = doc.addObject("Part::Feature", name)
            obj.Shape, obj.Label = shape, label
            view = getattr(obj, "ViewObject", None)
            if view is not None:
                view.LineColor = view.ShapeColor = color
                view.LineWidth, view.Transparency = 2, clear
                view.Selectable = False                 # 続けて点をクリックするとき、じゃまにならないように
                if flat:
                    view.DisplayMode = "Shaded"
            group.addObject(obj)

        try:
            with undo_step(doc, "MeasureArea"):
                old = doc.getObject("MeasureArea")
                if old is not None:
                    for child in list(old.Group):
                        doc.removeObject(child.Name)
                    doc.removeObject(old.Name)
                group = doc.addObject("App::DocumentObjectGroup", "MeasureArea")
                group.Label = _t(f"面積 {AreaSheet.total(self.ready_lots, **self.rules()):,.2f} m²", f"Area {AreaSheet.total(self.ready_lots, **self.rules()):,.2f} m²")
                for n, lot in enumerate(self.ready_lots):
                    color = MINUS if lot.minus else COLORS[n % len(COLORS)]
                    z = max(p[2] for p in lot.points) * k
                    flat = [(p[1] * k, p[0] * k) for p in lot.points]
                    size = math.sqrt(lot.exact) * k * 0.035
                    parts = lot.split()[0]
                    try:
                        surface = face_of(flat, (), z)
                    except Exception:
                        surface = Part.makeCompound([face_of([flat[i] for i in t], (), z) for t, *_ in parts])
                    _add(group, "MeasureAreaFace", f"{lot.title} {lot.area:,.2f} m²", surface, color, clear=70)
                    lines, words, pen = [], [], Writer(size)
                    lift = z + max(size * 0.02, 0.1 * k / 1000)
                    for m, (t, *_rest) in enumerate(parts, 1):
                        lines.append(Part.makePolygon([FreeCAD.Vector(*flat[i], lift) for i in t + t[:1]]))
                        _long, _high, p, q, top = AreaSheet.base_and_height(*(lot.points[i] for i in t))
                        u = ((top[0] - p[0]) * (q[0] - p[0]) + (top[1] - p[1]) * (q[1] - p[1])) / ((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2)
                        foot = (p[0] + (q[0] - p[0]) * u, p[1] + (q[1] - p[1]) * u)
                        lines.append(Part.makeLine(FreeCAD.Vector(top[1] * k, top[0] * k, lift), FreeCAD.Vector(foot[1] * k, foot[0] * k, lift)))
                        cx, cy = (sum(flat[i][a] for i in t) / 3 for a in (0, 1))
                        words += pen.write(str(m), cx - pen.width(str(m)) / 2, cy - size * 0.36, lift)
                    if len(lot.names) <= 200:
                        for name, spot in zip(lot.names, flat):
                            words += pen.write(name, spot[0] + size * 0.3, spot[1] + size * 0.3, lift)
                    big = Writer(size * 1.5)
                    text = f"{lot.title}  {lot.area:,.2f}m2"
                    middle = (min(p[0] for p in flat) + max(p[0] for p in flat)) / 2
                    words += big.write(text, middle - big.width(text) / 2, min(p[1] for p in flat) - size * 3, lift)
                    _add(group, "MeasureAreaLines", _t(f"{lot.title} の三角形", f"{lot.title} triangles"), Part.makeCompound(lines), (0.35, 0.38, 0.45))
                    _add(group, "MeasureAreaText", _t(f"{lot.title} の文字", f"{lot.title} text"), Part.makeCompound(words), (0.12, 0.12, 0.16), True)
                doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"MeasureArea: {e}\n")
            self.warn(_t(f"描けませんでした。\n{e}", f"Could not draw.\n{e}"))
            return
        self.say(_t("図面に描きました。もう一度押すと、前に描いた物と入れ替わります。", "Drawn. Press again to replace it."))

    def save_path(self, title, name, kind, tail):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, title, name, kind)
        return path if not path or path.lower().endswith(tail) else path + tail

    def write(self, path, work):
        try:
            work(path)
        except Exception as e:
            FreeCAD.Console.PrintError(f"MeasureArea: {e}\n")
            self.warn(_t(f"保存できませんでした。同じ名前のファイルを開いていたら、閉じてください。\n{e}", f"Could not save. Close the file if it is open.\n{e}"))
            return
        self.say(_t(f"保存しました: {path}", f"Saved: {path}"))

    def export(self, *_args):
        self.refresh()
        if not self.btn_excel.isEnabled():
            return
        path = self.save_path(_t("求積表をExcelに出す", "Export to Excel"), _t("求積表.xlsx", "area_sheet.xlsx"), "Excel (*.xlsx)", ".xlsx")
        if path:
            self.write(path, lambda p: SheetFile.save(p, sheets_of(str(self.edit_site.text()).strip(), self.ready_lots, self.ready_tape, self.rules())))

    def export_sima(self, *_args):
        self.refresh()
        if not self.btn_sima.isEnabled():
            return
        path = self.save_path(_t("SIMAに書き出す", "Export SIMA"), _t("求積.sim", "area.sim"), "SIMA (*.sim)", ".sim")
        if not path:
            return
        points, seen, lots, used = [], {}, [], set()
        for lot in self.ready_lots:
            members = []
            for name, p in zip(lot.names, lot.points):
                key = (round(p[0], 3), round(p[1], 3))
                if key not in seen:                     # 隣の区画と共通の点は、1つにする
                    plain, n = name, 1
                    while name in used:
                        n += 1
                        name = f"{plain}-{n}"
                    used.add(name)
                    seen[key] = len(points)
                    points.append((name, p[0], p[1], p[2] if any(q[2] for q in lot.points) else None))
                members.append(seen[key])
            lots.append((lot.title, members))

        def _save(p):
            with open(p, "wb") as f:
                f.write(SimaFile.write(str(self.edit_site.text()).strip() or "Ring", points, lots))

        self.write(path, _save)

    def leave(self, *_args):
        self.snap.stop()
        if self in _open:
            _open.remove(self)


# ---------------------------------------------------------------- コマンド
class Tool_MeasureArea:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "measure_area.png").replace("\\", "/"),
            "MenuText": "現場の面積を計算",
            "ToolTip": "図面の点・SIMA・CSV・巻尺の長さから、土地や現場の面積を求めます。座標法・三斜法・三辺法の求積表をExcelに出します",
        }

    def Activated(self):
        if _open:
            _open[0].show()
            _open[0].raise_()
            _open[0].activateWindow()
            return
        dlg = AreaDialog(parent=FreeCADGui.getMainWindow())
        _open.append(dlg)
        dlg.show()                                      # 図面をクリックできるように、画面を止めずに開く


FreeCADGui.addCommand("Construction_MeasureArea", Tool_MeasureArea())

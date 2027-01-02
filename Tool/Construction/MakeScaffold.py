# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeScaffold.py
"""ドラフトで描いた線に沿って、枠組足場（ビティ枠）を建て、必要な数量を出す"""
import datetime
import math
import os

import FreeCAD
import FreeCADGui
import Part

import Core.Progress as Progress
import Core.RoadGeometry as RoadGeometry
import Core.Scaffold as Scaffold
import Core.ScaffoldErase as ScaffoldErase
import Core.SheetFile as SheetFile
import Core.TextShape as TextShape
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtWidgets
from Core.Undo import undo_step
from Tool.Construction.MakePathRoad import _global_shape, _lines_of

FINE = 200.0            # 曲線を細かく分ける長さ [mm]
UP = "#c62828"


# ---------------------------------------------------------------- 選んだ線を読む
def selected_lines():
    """選ばれている線の一覧。グループやレイヤーを選んだときは、中の線をすべて使う"""
    edges, seen = [], set()

    def _add(obj, depth=0):
        if obj is None or obj.Name in seen or depth > 8 or hasattr(obj, "ScaffoldList"):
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


def line_points(edge, scale):
    """線を点の並び（mm）にする。直線は両端だけ、曲線は細かく分ける"""
    ends = [v.Point for v in edge.Vertexes]
    if len(ends) == 2 and abs((ends[1] - ends[0]).Length - edge.Length) <= edge.Length * 1e-7:
        pts = ends
    else:
        pts = edge.discretize(Number=max(13, min(2000, int(edge.Length / scale / FINE) + 2)))
    return [(p.x / scale, p.y / scale, p.z / scale) for p in pts]


def plan(edges, v):
    """線と設定から、足場の一覧を作る。戻り値: ([Scaffold, ...], [作れない理由, ...])"""
    k = v["scale"]
    chains = RoadGeometry.join_edges([line_points(e, k) for e in edges], v["tolerance"])
    out, errors = [], []
    for i, (points, _, closed) in enumerate(chains):
        try:
            out.append(Scaffold.Scaffold(points, closed, v))
        except Scaffold.ScaffoldError as e:
            errors.append(_t(f"線{i + 1}: {e}", f"Line {i + 1}: {e}") if len(chains) > 1 else str(e))
    return out, errors


# ---------------------------------------------------------------- 形を作る
def _solid(prim, k):
    kind = prim[0]
    if kind == "pipe":
        a, b = FreeCAD.Vector(*prim[1]) * k, FreeCAD.Vector(*prim[2]) * k
        return Part.makeCylinder(prim[3] * k / 2, (b - a).Length, a, b - a)
    if kind == "box":
        return Part.makeBox(*(s * k for s in prim[2]), FreeCAD.Vector(*prim[1]) * k)
    if kind == "quad":                                              # 傾いた板: 平らな輪郭と、上への厚み
        points = [FreeCAD.Vector(*p) * k for p in prim[1]]
        return Part.Face(Part.makePolygon(points + points[:1])).extrude(FreeCAD.Vector(0, 0, prim[2] * k))
    points = [FreeCAD.Vector(x * k, y * k, prim[2] * k) for x, y in prim[1]]
    return Part.Face(Part.makePolygon(points + points[:1])).extrude(FreeCAD.Vector(0, 0, prim[3] * k))


def make_parts(item, k, step=None, clamps=True):
    """1本の足場の形を、部材の種類ごとにまとめる。同じ部材は同じ形を使い回して軽くする。
    戻り値: [(名前, 表示名, 形, 色, 部材ごとの数量), ...]。形の中の並びと、数量の並びは同じ"""
    made, groups, tags = {}, {}, {}
    for n, (part, key, prims, (x, y, z, heading)) in enumerate(item.units):
        shape = made.get(key) if key else None
        if shape is None:
            shape = Part.makeCompound([_solid(p, k) for p in prims if clamps or p[-1] != "clamp"])
            if key:
                made[key] = shape
        if key:
            shape = Part.makeCompound([shape])
            shape.Placement = FreeCAD.Placement(FreeCAD.Vector(x * k, y * k, z * k),
                                                FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), math.degrees(heading)))
        groups.setdefault(part, []).append(shape)
        tags.setdefault(part, []).append(item.tags[n])
        if step and n % 200 == 0:
            step(n / len(item.units))
    return [(name, _t(ja, en), Part.makeCompound(groups[name]), color, tags[name])
            for name, ja, en, color in Scaffold.PARTS if name in groups]


def make_dimensions(items, k):
    """幅・延長・高さの寸法線を作る。戻り値: (線の形, 文字の形。文字がなければ None)"""
    V, shapes, written = FreeCAD.Vector, [], []
    tall = min(450.0, max(180.0, max(max(s.length, s.top) for s in items) / 60))        # 文字の高さ
    writer = TextShape.Writer(tall * k)
    for item in items:
        for a, b, way, reach, text, right, up in item.dimensions():
            a, b, way, right, up = (V(*p) for p in (a, b, way, right, up))
            p, q = a + way * reach, b + way * reach
            along = (q - p).normalize()
            lines = [(p, q)] + [(c + way * 60, c + way * (reach + 120)) for c in (a, b)]
            size = min(tall * 0.8, (q - p).Length / 4)
            for tip, back in ((p, along), (q, along * -1)):             # 矢印
                lines += [(tip, tip + back * size + way * side * size * 0.3) for side in (1, -1)]
            shapes += [Part.makeLine(c * k, d * k) for c, d in lines]
            letters = writer.write(text)
            if not letters:
                continue
            word = Part.makeCompound(letters)
            middle = (p + q) * 0.5 + way * (tall * 0.6)
            start = middle - right * (writer.width(text) / k / 2)
            if abs(right.dot(way)) > 0.5:                               # 短い寸法は、寸法線の横に、水平に書く
                start = (p + q) * 0.5 + way * (tall * 0.4) - up * (tall * 0.4)
                if right.dot(way) < 0:
                    start = start - right * (writer.width(text) / k)
            elif up.dot(way) < 0:                                         # 文字の上が足場を向くときは、寸法線の外へずらす
                start = start - up * tall
            face = right.cross(up)
            word.Placement = FreeCAD.Placement(FreeCAD.Matrix(right.x, up.x, face.x, start.x * k, right.y, up.y, face.y, start.y * k,
                                                              right.z, up.z, face.z, start.z * k, 0, 0, 0, 1))
            written.append(word)
    return Part.makeCompound(shapes), Part.makeCompound(written) if written else None


# ---------------------------------------------------------------- 数量
def summary(items):
    """数量表の上に出す、足場の大きさ: [(項目, 値, 単位), ...]"""
    first = items[0]
    code, width, height, _ = first.frame
    rows = [
        (_t("足場のメーカー", "Maker"), Scaffold.maker_name(first.v), ""),
        (_t("建枠", "Frame"), f"{code}（{width:g}×{height:g}）", ""),
        (_t("段数", "Lifts"), first.lifts, _t("段", "")),
        (_t("線の長さ", "Line length"), round(sum(s.line for s in items) / 1000, 2), "m"),
        (_t("枠組の長さ", "Framed length"), round(sum(s.length for s in items) / 1000, 2), "m"),
        (_t("最上段の床の高さ", "Top deck height"), round(max(s.top for s in items) / 1000, 2), "m"),
        (_t("足場の面積（線の長さ × 床の高さ）", "Scaffold area (line × deck height)"),
         round(sum(s.line * s.top for s in items) / 1e6, 1), "m²"),
    ]
    return rows


def clamp_text(rows):
    """クランプの合計: [(名前, 数), ...]"""
    names = (_t("直交クランプ", "Right-angle clamp"), _t("自在クランプ", "Swivel clamp"))
    return [(name, sum(r[3] for r in rows if r[1] == name)) for name in names]


def tube_table(rows):
    """単管を長さごとに数える。戻り値: ([使う所, ...], [(長さ m, [使う所ごとの本数, ...], 合計の本数), ...])"""
    stake = _t("単管ぐい", "Tube stake")
    names = (_t("単管パイプ φ48.6", "Steel tube, 48.6 mm"), _t("妻側の幅止め（単管 φ48.6）", "End width tie (48.6 mm tube)"), stake)
    uses, found = [], {}
    for group, name, spec, number, *_rest in rows:
        if name not in names:
            continue
        use = stake if name == stake else group.lstrip("0123456789 ")
        if use not in uses:
            uses.append(use)
        size = found.setdefault(float(spec.replace("L=", "").replace("m", "")), {})
        size[use] = size.get(use, 0) + number
    return uses, [(size, [found[size].get(u, 0) for u in uses], sum(found[size].values())) for size in sorted(found, reverse=True)]


def tube_text(rows):
    return _t("、", ", ").join(f"{size:g} m × <b>{number:,}</b>" for size, _by, number in tube_table(rows)[1])


def total_weight(rows):
    return sum(r[3] * r[5] for r in rows if r[5] is not None)


def maker_of(row, info):
    """数量表の1行のメーカー。メーカーの表から数えた物だけに書く（前の版で建てた足場には、名前がない）"""
    return str(info[0][1]) if len(info) > 6 and row[1] in [_t(*names) for names in Scaffold.MADE] else ""


def layout_table(items):
    out = []
    for n, item in enumerate(items, 1):
        for i, size, spans, framed, rest in item.layout_rows():
            out.append((n, i, round(size), spans, round(framed), round(rest)))
    return out


def save_excel(path, info, rows, table):
    """数量表と割付表をエクセルに書く"""
    head = [_t("区分", "Group"), _t("品名", "Item"), _t("メーカー", "Maker"), _t("規格", "Size"), _t("数量", "Quantity"), _t("単位", "Unit"),
            _t("1つの質量 kg", "Each, kg"), _t("質量 kg", "Weight, kg"), _t("備考", "Note")]
    lines = [[(_t("足場の数量表", "Scaffold quantities"), "title")],
             [(_t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}"), "note")]]
    for name, value, unit in info:
        lines.append([(name, "label"), (value, "cell"), (unit, "cell")])
    lines += [[], [(h, "head") for h in head]]
    top, last = len(lines), None
    for group, name, spec, number, unit, weight, about in rows:
        note = _t("質量は概算", "approx. weight") if about else "" if weight is not None else _t("質量は計に入れていない", "weight not included")
        lines.append([(group if group != last else "", "cell"), (name, "cell"), (maker_of((group, name), info), "cell"), (spec, "cell"), (number, "deg"), (unit, "center"),
                      (weight if weight is None else round(weight, 2), "deg"),
                      (None if weight is None else round(weight * number, 1), "deg"), (note, "cell")])
        last = group
    lines.append([(_t("質量の合計", "Total weight"), "label")] + [("", "label")] * 6 + [(round(total_weight(rows), 1), "angle"), ("kg", "cell")])
    for name, number in clamp_text(rows):
        lines.append([(_t(f"{name}の合計", f"{name}, total"), "label")] + [("", "label")] * 3 + [(number, "deg"), (_t("個", "pcs"), "cell")])
    lines += [[], *[[(text, "note")] for text in notes()]]
    sheets = [SheetFile.Sheet(_t("数量", "Quantities"), [30, 32, 24, 28, 10, 8, 14, 14, 24], lines, repeat=top)]
    uses, tubes = tube_table(rows)
    if tubes:
        last = len(uses)
        lines = [[(_t("単管の長さ別の数量", "Tubes by length"), "title")], [],
                 [(h, "head") for h in (_t("長さ m", "Length, m"), *uses, _t("合計 本", "Total, pcs"), _t("延長 m", "Total, m"), _t("質量 kg", "Weight, kg"))]]
        for size, by, number in tubes:
            lines.append([(size, "deg"), *[(n or None, "deg") for n in by], (number, "deg"), (round(size * number, 1), "deg"), (round(size * number * Scaffold.PIPE_KG, 1), "deg")])
        whole = sum(size * number for size, _by, number in tubes)
        lines.append([(_t("合計", "Total"), "label"), *[(sum(by[i] for _s, by, _n in tubes), "deg") for i in range(last)], (sum(n for _s, _by, n in tubes), "deg"),
                      (round(whole, 1), "deg"), (round(whole * Scaffold.PIPE_KG, 1), "deg")])
        lines += [[], [(_t("必要な長さより長い、一番短い定尺で数えています。6 m を超える所は、単管ジョイントでつなぎます。", "Counted as the shortest stock length that covers each need. Longer runs are joined with couplers."), "note")]]
        sheets.append(SheetFile.Sheet(_t("単管の長さ別", "Tubes"), [12] + [22] * last + [12, 12, 12], lines, repeat=3))
    lines = [[(_t("足場の割付", "Scaffold layout"), "title")], [],
             [(h, "head") for h in (_t("足場", "Scaffold"), _t("辺", "Side"), _t("線の長さ mm", "Line, mm"), _t("スパンの内訳", "Bays"),
                                    _t("枠組の長さ mm", "Framed, mm"), _t("単管と板でつなぐ長さ mm", "Tubes and planks, mm"))]]
    for a, b, size, spans, framed, rest in table:
        lines.append([(a, "center"), (b, "center"), (size, "deg"), (spans, "cell"), (framed, "deg"), (rest, "deg")])
    sheets.append(SheetFile.Sheet(_t("割付", "Layout"), [10, 8, 16, 48, 18, 26], lines, repeat=3))
    SheetFile.save(path, sheets)


def notes():
    return [
        _t("この表は計画のための数量です。予備の数は入っていません。", "These are planning quantities without spares."),
        _t("品番と質量は、調べた時点の資料の値です。注文の前に、メーカー・リース会社の最新の資料で確かめてください。",
           "Part numbers and weights may be outdated. Check them with your supplier before ordering."),
        _t("メーカーの欄が空の物（単管・ジャッキ・手すり・壁つなぎなど）は、共通の品番と質量で数えています。",
           "Items without a maker (tubes, jacks, rails, ties and others) use common part numbers and weights."),
        _t("単管と足場板は、必要な長さより長い定尺で数えています。", "Tubes and planks are counted in stock lengths."),
        _t("連結ピンは、ピン付きの建枠を使うときは不要です。", "Joint pins are not needed for frames with built-in pins."),
    ]


class QuantityDialog(TranslatedDialog):
    """数量の一覧。エクセルにも出せる"""
    def __init__(self, info, rows, table, parent=None, box=None):
        super(QuantityDialog, self).__init__(parent)
        self.box, self.erasing = box, False                 # box = 建ててある足場（あれば、部材を消すボタンを出す）
        self.info, self.rows, self.table = info, rows, table
        self.setWindowTitle(_t("足場の数量", "Scaffold quantities"))
        self.resize(820, 720)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(info_text(info, rows)))
        self.grid, self.grid_tubes = QtWidgets.QTableWidget(), QtWidgets.QTableWidget()
        fill_table(self.grid, rows, info)
        fill_tubes(self.grid_tubes, rows)
        tabs = QtWidgets.QTabWidget()
        tabs.addTab(self.grid, _t("数量", "Quantities"))
        tabs.addTab(self.grid_tubes, _t("単管の長さ別", "Tubes"))
        layout.addWidget(tabs, 1)
        text = QtWidgets.QLabel("<br>".join(notes()))
        text.setStyleSheet("color: #666;")
        layout.addWidget(text)
        self.lbl_saved = QtWidgets.QLabel()
        layout.addWidget(self.lbl_saved)
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        save = QtWidgets.QPushButton(_t("数量をExcelに出す", "Export to Excel"))
        save.setStyleSheet("font-weight: bold; padding: 8px;")
        save.clicked.connect(self.export)
        row.addWidget(save, 2)
        if box is not None:
            wipe = QtWidgets.QPushButton(_t("部材を消す（2回クリックで1つずつ）", "Erase parts (double-click)"))
            wipe.setStyleSheet("padding: 8px;")
            wipe.clicked.connect(self.erase)
            row.addWidget(wipe, 2)
        shut = QtWidgets.QPushButton(_t("閉じる", "Close"))
        shut.setStyleSheet("padding: 8px;")
        shut.clicked.connect(self.reject)
        row.addWidget(shut, 1)

    def erase(self):
        self.erasing = True
        self.accept()

    def export(self):
        path = export_excel(self, self.info, self.rows, self.table)
        if path:
            self.lbl_saved.setText(_t(f"保存しました: {path}", f"Saved: {path}"))


def info_text(info, rows):
    n = 3 if len(info) > 6 else 2                           # 前の版で建てた足場には、メーカーの行がない
    text = ("<br>" if n == 3 else "　").join(f"{name}: <b>{value}</b> {unit}".rstrip() for name, value, unit in info[:n]) + "<br>"
    text += "<br>".join(f"{name}: <b>{value:,}</b> {unit}" for name, value, unit in info[n:])
    if tube_text(rows):
        text += "<br>" + _t("単管の長さ別の本数", "Tubes by length") + ": " + tube_text(rows)
    text += "<br>" + _t("クランプの合計", "Clamps in total") + ": " + "　".join(f"{name} <b>{number:,}</b>" for name, number in clamp_text(rows))
    return text + "<br>" + _t(f"質量の合計: 約 <b>{total_weight(rows) / 1000:,.1f}</b> t",
                              f"Total weight: about <b>{total_weight(rows) / 1000:,.1f}</b> t")


def fill_table(grid, rows, info):
    head = [_t("区分", "Group"), _t("品名", "Item"), _t("メーカー", "Maker"), _t("規格", "Size"), _t("数量", "Quantity"), _t("単位", "Unit"), _t("質量 kg", "Weight, kg")]
    grid.setColumnCount(len(head))
    grid.setHorizontalHeaderLabels(head)
    grid.setRowCount(len(rows))
    last = None
    for r, (group, name, spec, number, unit, weight, about) in enumerate(rows):
        mass = "―" if weight is None else f"{weight * number:,.1f}"
        for c, text in enumerate((group if group != last else "", name, maker_of((group, name), info), spec, f"{number:,}", unit, mass)):
            cell = QtWidgets.QTableWidgetItem(text)
            cell.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable)
            if c in (4, 6):
                cell.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            grid.setItem(r, c, cell)
        last = group
    for c, wide in enumerate((130, 180, 130, 180, 60, 45, 80)):
        grid.setColumnWidth(c, wide)


def fill_tubes(grid, rows):
    """単管の長さ別の本数の表"""
    uses, tubes = tube_table(rows)
    head = [_t("長さ m", "Length, m"), *uses, _t("合計 本", "Total, pcs"), _t("延長 m", "Total, m")]
    grid.setColumnCount(len(head))
    grid.setHorizontalHeaderLabels(head)
    grid.setRowCount(len(tubes))
    for r, (size, by, number) in enumerate(tubes):
        for c, text in enumerate((f"{size:g}", *[f"{n:,}" if n else "" for n in by], f"{number:,}", f"{size * number:,.1f}")):
            cell = QtWidgets.QTableWidgetItem(text)
            cell.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable)
            cell.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            grid.setItem(r, c, cell)
    grid.resizeColumnsToContents()


def export_excel(parent, info, rows, table):
    path, _ = QtWidgets.QFileDialog.getSaveFileName(
        parent, _t("数量をExcelに出す", "Export to Excel"), _t("足場の数量.xlsx", "scaffold_quantities.xlsx"), "Excel (*.xlsx)")
    if not path:
        return None
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    try:
        save_excel(path, info, rows, table)
    except Exception as e:
        FreeCAD.Console.PrintError(f"MakeScaffold: {e}\n")
        QtWidgets.QMessageBox.critical(parent, _t("エラー", "Error"), _t(
            f"保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてください。\n{e}",
            f"Could not save. If the file is open in Excel, close it first.\n{e}"))
        return None
    return path


# ---------------------------------------------------------------- 画面
class ScaffoldDialog(TranslatedDialog):
    def __init__(self, edges, parent=None):
        super(ScaffoldDialog, self).__init__(parent)
        self.edges, self.items, self.rows = edges, [], []
        self.setWindowTitle(_t("線に沿って足場を建てる", "Scaffold Along a Line"))
        self.resize(640, 760)
        layout = QtWidgets.QVBoxLayout(self)
        self.lbl_line = QtWidgets.QLabel()
        self.lbl_line.setWordWrap(True)
        layout.addWidget(self.lbl_line)
        self.tabs = QtWidgets.QTabWidget()
        layout.addWidget(self.tabs, 1)
        form = None

        def _page(text):
            nonlocal form
            page = QtWidgets.QWidget()
            form = QtWidgets.QFormLayout(page)
            self.tabs.addTab(page, text)

        def _title(text):
            form.addRow(QtWidgets.QLabel(f"<b>{text}</b>"))

        def _spin(label, value, low, high, step, suffix):
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(0)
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

        def _check(text, on=True):
            box = QtWidgets.QCheckBox(text)
            box.setChecked(on)
            box.toggled.connect(self._later)
            form.addRow("", box)
            return box

        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(300)
        self.timer.timeout.connect(self.refresh)

        _page(_t("枠と段数", "Frames and lifts"))
        _title(_t("枠組", "Frames"))
        self.combo_maker = _combo(_t("足場のメーカー:", "Maker:"), [_t(m.ja, m.en) or _t("その他（下の欄に名前を入れる）", "Other (type the name below)") for m in Scaffold.MAKERS])
        self.edit_maker = QtWidgets.QLineEdit()
        self.edit_maker.setPlaceholderText(_t("例: 使うメーカーやリース会社の名前", "e.g. your maker or rental company"))
        self.edit_maker.textChanged.connect(self._later)
        form.addRow(_t("メーカーの名前（その他のとき）:", "Maker name (for Other):"), self.edit_maker)
        self.combo_maker.currentIndexChanged.connect(self._maker)
        self.combo_frame = _combo(_t("建枠の種類:", "Frame:"), self._frames())
        self.spin_lifts = _spin(_t("段数:", "Lifts:"), 3, 1, 25, 1, _t(" 段", ""))
        self.combo_span = _combo(_t("スパン（枠の間隔）:", "Bay length:"), [f"{s:g} mm" for s in Scaffold.SPANS])
        self.chk_mixed = _check(_t("端数は短いスパン（1524・1219・914・610）で埋める", "Fill remainders with shorter bays (1524, 1219, 914, 610)"))
        self.combo_over = _combo(_t("線の端のあまり:", "At the line ends:"), [
            _t("線の手前で止める", "Stop before the end"), _t("線より長く出す", "Run past the end")])
        _title(_t("付ける物", "Options"))
        self.spin_stairs = _spin(_t("階段の数（0で付けない）:", "Number of stairs (0 = none):"), 1, 0, 50, 1, _t(" か所", ""))
        self.spin_stairs.setToolTip(_t("足場の全体に、同じくらいの間隔で割り付けます。線が何本かあるときは、1本ごとの数です。\n段ごとに、となりのスパンへ移って折り返します。頭をぶつけないように、外側と建物側も1段ごとに入れ替えます。", "Spread evenly along the scaffold. With several lines, this is the number for each line.\nThe flights alternate between two neighbouring bays, and between the outer side and the wall side for headroom."))
        self.chk_ties_first = _check(_t("壁つなぎを付ける（間隔は「壁つなぎ・控え」のページ）", "Add wall ties (spacing is on the Ties and struts page)"))
        self.chk_asagao_first = _check(_t("アサガオ（防護棚）を付ける（高さは「アサガオ」のページ）", "Add catch fans (height is on the Catch fans page)"), False)
        self.chk_locks = _check(_t("上下の建枠をつなぐ連結金具（ブーメラン・アームロック）を付ける", "Add arm locks between upper and lower frames"))
        self.chk_dims = _check(_t("寸法線を付ける（幅・延長・高さ）", "Add dimensions (width, length, height)"))
        self.chk_clamps = _check(_t("クランプも形にする（外すと軽くなる。数量には、いつも入る）", "Draw the clamps (turn off for a lighter model; they are always counted)"))
        _title(_t("線と建物", "Line and building"))
        self.combo_wall = _combo(_t("建物のある側:", "The building is:"), [
            _t("自動（一周する線は内側、それ以外は進む方向の左）", "Automatic (inside a loop, otherwise left)"),
            _t("進む方向の左", "Left of the line"), _t("進む方向の右", "Right of the line")])
        self.combo_scale = _combo(_t("図面の単位:", "Drawing unit:"), [
            _t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"),
            _t("1 = 1 m（m単位の図面をそのまま読み込んだ線）", "1 = 1 m (drawing made in meters)")])

        _page(_t("手すり・足元", "Guardrails and base"))
        _title(_t("途中の段の手すり（床からの高さ）", "Guardrails below the top level (above the deck)"))
        self.spin_top = _spin(_t("上さん:", "Top rail:"), 1000, 850, 1100, 50, " mm")
        self.spin_mid = _spin(_t("中さん:", "Middle rail:"), 500, 350, 800, 50, " mm")
        self.spin_low = _spin(_t("下さん:", "Bottom rail:"), 250, 150, 400, 50, " mm")
        self.combo_sides = _combo(_t("付ける側:", "Install on:"), [
            _t("両側（建物の側にも付ける）", "Both sides"), _t("建物の反対側だけ", "Only the side away from the building")])
        _title(_t("最上段の手すり（建枠がないので、手すり柱を立てて付ける）", "Top level guardrails (no frames here, so posts are added)"))
        self.spin_cap_top = _spin(_t("上さん:", "Top rail:"), 1000, 850, 1100, 50, " mm")
        self.spin_cap_mid = _spin(_t("中さん:", "Middle rail:"), 500, 350, 800, 50, " mm")
        self.spin_cap_low = _spin(_t("下さん:", "Bottom rail:"), 250, 150, 400, 50, " mm")
        self.combo_cap = _combo(_t("付ける側:", "Install on:"), [
            _t("両側（建物の側にも付ける）", "Both sides"), _t("建物の反対側だけ", "Only the side away from the building")])
        _title(_t("妻側と幅木", "Ends and toe boards"))
        form.addRow(QtWidgets.QLabel(_t("妻側（足場の端）には、全段に上さん・中さん・下さんを、足元に幅止めを、いつも付けます。", "The ends of the scaffold always get top, middle and bottom rails on every lift and a width tie at the base.")))
        self.chk_toe = _check(_t("幅木（高さ150、物が落ちるのを止める板）も付ける", "Add toe boards (150 mm high)"))
        _title(_t("足元", "Base"))
        self.spin_level = _spin(_t("建枠の下端の高さ（GL ＋）:", "Bottom of the frames (GL +):"), 178, 60, 460, 1, " mm")
        self.spin_sole = _spin(_t("敷板の厚み:", "Sole board thickness:"), Scaffold.SOLE, 10, 60, 1, " mm")
        self.spin_level.setToolTip(_t("GL は、線の高さです。地面に高低差があるときは、一番高い所の地面から測ります。", "GL is the height of the line. On sloping ground, it is measured from the highest point."))
        self.lbl_jack = QtWidgets.QLabel()
        form.addRow("", self.lbl_jack)
        self.chk_width = _check(_t("幅止め（枠ごとに、足元を横につなぐ単管）", "Width ties (a tube across the feet of each frame)"))
        self.chk_base = _check(_t("根がらみ（足元を長い向きにつなぐ単管）", "Base ties along the scaffold"))
        note = QtWidgets.QLabel(_t(
            "ジャッキベースと敷板は、いつも付きます。<br>地面に高低差があるときは、線の高さに合わせてジャッキの出を変えます。",
            "Jack bases and sole boards are always included.<br>Jack extensions follow the height of the line."))
        form.addRow(note)

        _page(_t("壁つなぎ・控え", "Ties and struts"))
        self.chk_ties = _check(_t("壁つなぎを付ける", "Add wall ties"))
        self.chk_ties.toggled.connect(self.chk_ties_first.setChecked)       # 2つのページのチェックは、いつも同じにする
        self.chk_ties_first.toggled.connect(self.chk_ties.setChecked)
        self.spin_tie_lifts = _spin(_t("縦の間隔:", "Vertical spacing:"), 2, 1, 10, 1, _t(" 段ごと", " lift(s)"))
        self.spin_tie_spans = _spin(_t("横の間隔:", "Horizontal spacing:"), 2, 1, 10, 1, _t(" スパンごと", " bay(s)"))
        self.spin_gap = _spin(_t("枠の柱の中心から建物まで:", "Post center to the wall:"), 400, 330, 1300, 10, " mm")
        self.chk_struts = _check(_t("控え（足場の外へ、斜めに支える単管）を付ける", "Add raking struts on the outside"))
        self.spin_strut_spans = _spin(_t("控えの間隔:", "Strut spacing:"), 3, 1, 20, 1, _t(" スパンごと", " bay(s)"))
        self.spin_strut_lift = _spin(_t("取り付ける段:", "Attach at lift:"), 2, 1, 25, 1, _t(" 段目", ""))
        self.spin_angle = _spin(_t("地面との角度:", "Angle to the ground:"), 60, 40, 75, 5, "°")
        self.lbl_strut = QtWidgets.QLabel()
        form.addRow(self.lbl_strut)
        note = QtWidgets.QLabel(_t(
            "わく組足場の壁つなぎは、縦 9 m・横 8 m 以下の間隔と決められています（安衛則570条）。<br>"
            "シートを張るときは風の力が大きくなるので、強度を計算して間隔を決めてください。",
            "Japanese rules limit tie spacing to 9 m vertically and 8 m horizontally.<br>"
            "With sheeting, wind load is higher: decide the spacing by calculation."))
        form.addRow(note)

        _page(_t("ブラケット", "Brackets"))
        self.chk_brackets = _check(_t("ブラケットと足場板を付ける", "Add brackets with planks"), False)
        self.combo_bracket = _combo(_t("ブラケットの種類:", "Bracket type:"), [_t(f"{ja}　幅 {a}〜{b} mm　{kg:g} kg", f"{en}, {a}-{b} mm, {kg:g} kg") for ja, en, a, b, _h, kg in Scaffold.BRACKETS])
        self.combo_bracket.setCurrentIndex(1)
        self.spin_bracket = _spin(_t("張り出す幅:", "Width:"), 600, 554, 788, 10, " mm")
        self.combo_bracket.currentIndexChanged.connect(self._bracket)
        self.combo_bracket_side = _combo(_t("付ける側:", "Install on:"), [_t("建物の側", "Building side"), _t("建物の反対側", "Side away from the building"), _t("両側", "Both sides")])
        self.combo_bracket_side.setCurrentIndex(1)
        self.spin_bracket_level = _spin(_t("足場板の上の高さ（GL ＋）:", "Top of the planks (GL +):"), 1500, 500, 50000, 50, " mm")
        self.spin_bracket_count = _spin(_t("ブラケットの段数:", "Number of levels:"), 1, 1, 25, 1, _t(" 段", ""))
        self.spin_bracket_pitch = _spin(_t("段の間隔:", "Level spacing:"), 1725, 500, 4000, 25, " mm")
        self.combo_board = _combo(_t("足場板:", "Planks:"), [_t("合板足場板 28×240", "Plywood, 28 x 240"), _t("鋼製足場板 幅250", "Steel, 250 wide")])
        self.chk_bracket_rail = _check(_t("外側に手すり・中さんを付ける（単管）", "Add rails on the outer side (steel tubes)"), False)
        self.chk_bracket_wall = _check(_t("建物の側にも手すり・中さんを付ける（単管）", "Add rails on the building side too (steel tubes)"), False)
        form.addRow(QtWidgets.QLabel(_t(
            "ブラケットは、付属の金具で建枠の柱に付けます。<br>足場板は、ブラケット1本ごとに番線で結びます。<br>足場板のつなぎは、ブラケットの上で 20 cm 以上重ねます。",
            "The brackets are fixed to the frame posts with their own clamps.<br>The planks are tied to every bracket with wire.<br>Planks overlap by at least 200 mm on a bracket.")))

        _page(_t("アサガオ", "Catch fans"))
        self.chk_asagao = _check(_t("アサガオ（防護棚）を付ける", "Add catch fans"), False)
        self.chk_asagao.toggled.connect(self.chk_asagao_first.setChecked)   # 2つのページのチェックは、いつも同じにする
        self.chk_asagao_first.toggled.connect(self.chk_asagao.setChecked)
        self.combo_asagao = _combo(_t("アサガオの種類:", "Type:"), [_t(a[0], a[1]) for a in Scaffold.ASAGAO])
        self.spin_asagao = _spin(_t("根元の高さ（GL ＋）:", "Height of the inner edge (GL +):"), 4500, 1500, 90000, 100, " mm")
        self.spin_asagao_angle = _spin(_t("水平からの角度:", "Angle from horizontal:"), 25, 15, 45, 1, "°")
        self.spin_asagao_count = _spin(_t("アサガオの段数:", "Number of levels:"), 1, 1, 5, 1, _t(" 段", ""))
        self.spin_asagao_pitch = _spin(_t("段の間隔:", "Level spacing:"), 8000, 3000, 12000, 100, " mm")
        self.lbl_asagao = QtWidgets.QLabel()
        form.addRow("", self.lbl_asagao)
        form.addRow(QtWidgets.QLabel(_t(
            "建物の反対側に付けます。外側の角は、コーナー用の1セットでふさぎます。<br>工事をする所の高さが 10 m 以上なら 1 段以上、20 m 以上なら 2 段以上が決まりです。",
            "Installed on the side away from the building. Outer corners are closed with a corner set.<br>Japanese guideline: at least one level for work 10 m or higher, two for 20 m or higher.")))

        page = QtWidgets.QWidget()
        inside = QtWidgets.QVBoxLayout(page)
        self.lbl_info = QtWidgets.QLabel()
        inside.addWidget(self.lbl_info)
        self.grid = QtWidgets.QTableWidget()
        inside.addWidget(self.grid, 1)
        self.tabs.addTab(page, _t("数量", "Quantities"))

        self.lbl_check = QtWidgets.QLabel()
        self.lbl_check.setWordWrap(True)
        layout.addWidget(self.lbl_check)
        buttons = QtWidgets.QHBoxLayout()
        self.btn_ok = QtWidgets.QPushButton(_t("足場を建てる", "Create scaffold"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        self.btn_list = QtWidgets.QPushButton(_t("数量を出す", "Quantities"))
        self.btn_list.setStyleSheet("padding: 8px;")
        self.btn_list.clicked.connect(self.show_list)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        for button, wide in ((self.btn_ok, 2), (self.btn_list, 2), (btn_cancel, 1)):
            buttons.addWidget(button, wide)
        layout.addLayout(buttons)
        self.refresh()

    def _later(self, *_args):
        self.timer.start()

    def _frames(self):
        """選んだメーカーの建枠の一覧"""
        names = {1219: _t("標準枠", "standard"), 914: _t("標準枠", "standard"), 610: _t("簡易枠", "narrow")}
        return [_t(f"幅{w:g} × 高さ{h:g}　{names.get(int(w), '')} {code}", f"{w:g} wide × {h:g} high, {names.get(int(w), '')} {code}")
                for code, w, h, _ in Scaffold.MAKERS[max(0, self.combo_maker.currentIndex())].frames]

    def _bracket(self, *_args):
        """ブラケットを変えたら、幅をその伸縮の範囲に収める"""
        _ja, _en, low, high, _h, _kg = Scaffold.BRACKETS[max(0, self.combo_bracket.currentIndex())]
        self.spin_bracket.setRange(low, high)

    def _maker(self, *_args):
        """メーカーを変えたら、建枠の一覧を入れ替える"""
        self.combo_frame.blockSignals(True)
        self.combo_frame.clear()
        self.combo_frame.addItems(self._frames())
        self.combo_frame.blockSignals(False)
        self._later()

    def get_values(self):
        return {
            "maker": max(0, self.combo_maker.currentIndex()), "maker_name": self.edit_maker.text(), "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0, "tolerance": 10.0,
            "frame": self.combo_frame.currentIndex(), "span": Scaffold.SPANS[self.combo_span.currentIndex()],
            "mixed": self.chk_mixed.isChecked(), "over": self.combo_over.currentIndex() == 1,
            "lifts": int(self.spin_lifts.value()), "sole": self.spin_sole.value(), "jack": self.spin_level.value() - self.spin_sole.value(),
            "wall": ("auto", "left", "right")[self.combo_wall.currentIndex()], "stairs": int(self.spin_stairs.value()),
            "both": self.combo_sides.currentIndex() == 0, "toe": self.chk_toe.isChecked(),
            "rail_top": self.spin_top.value(), "rail_mid": self.spin_mid.value(), "rail_low": self.spin_low.value(),
            "cap_both": self.combo_cap.currentIndex() == 0, "cap_top": self.spin_cap_top.value(),
            "cap_mid": self.spin_cap_mid.value(), "cap_low": self.spin_cap_low.value(),
            "base_ties": self.chk_base.isChecked(), "width_ties": self.chk_width.isChecked(),
            "locks": self.chk_locks.isChecked(), "dims": self.chk_dims.isChecked(), "clamps": self.chk_clamps.isChecked(), "ties": self.chk_ties.isChecked(), "tie_lifts": int(self.spin_tie_lifts.value()),
            "tie_spans": int(self.spin_tie_spans.value()), "tie_gap": self.spin_gap.value(),
            "asagao": self.chk_asagao.isChecked(), "asagao_type": max(0, self.combo_asagao.currentIndex()), "asagao_level": self.spin_asagao.value(),
            "asagao_angle": self.spin_asagao_angle.value(), "asagao_count": int(self.spin_asagao_count.value()), "asagao_pitch": self.spin_asagao_pitch.value(),
            "brackets": self.chk_brackets.isChecked(), "bracket_type": max(0, self.combo_bracket.currentIndex()), "bracket_wide": self.spin_bracket.value(),
            "bracket_side": ("wall", "out", "both")[self.combo_bracket_side.currentIndex()], "bracket_level": self.spin_bracket_level.value(),
            "bracket_count": int(self.spin_bracket_count.value()), "bracket_pitch": self.spin_bracket_pitch.value(), "bracket_wood": self.combo_board.currentIndex() == 0,
            "bracket_rail": self.chk_bracket_rail.isChecked(), "bracket_wall_rail": self.chk_bracket_wall.isChecked(),
            "struts": self.chk_struts.isChecked(), "strut_spans": int(self.spin_strut_spans.value()),
            "strut_lift": int(self.spin_strut_lift.value()), "strut_angle": self.spin_angle.value(),
        }

    def refresh(self):
        """設定を変えるたびに、割付と数量を計算し直す"""
        v = self.get_values()
        self.edit_maker.setEnabled(not Scaffold.MAKERS[v["maker"]].ja)
        for box in (self.spin_tie_lifts, self.spin_tie_spans):
            box.setEnabled(v["ties"])
        self.spin_gap.setEnabled(v["ties"] or (v["brackets"] and v["bracket_side"] != "out"))
        for box in (self.combo_asagao, self.spin_asagao, self.spin_asagao_angle, self.spin_asagao_count):
            box.setEnabled(v["asagao"])
        self.spin_asagao_pitch.setEnabled(v["asagao"] and v["asagao_count"] > 1)
        reach = Scaffold.FAN * math.cos(math.radians(v["asagao_angle"]))
        self.lbl_asagao.setText(_t(f"水平の張り出し {reach:,.0f} mm（足場の柱から）", f"Reach {reach:,.0f} mm from the scaffold posts"))
        for box in (self.combo_bracket, self.spin_bracket, self.combo_bracket_side, self.spin_bracket_level, self.spin_bracket_count, self.combo_board):
            box.setEnabled(v["brackets"])
        self.spin_bracket_pitch.setEnabled(v["brackets"] and v["bracket_count"] > 1)
        self.chk_bracket_rail.setEnabled(v["brackets"] and v["bracket_side"] != "wall")
        self.chk_bracket_wall.setEnabled(v["brackets"] and v["bracket_side"] != "out")
        for box in (self.spin_strut_spans, self.spin_strut_lift, self.spin_angle):
            box.setEnabled(v["struts"])
        jack = v["jack"]
        self.lbl_jack.setText(_t(f"敷板 {v['sole']:g} mm ＋ ジャッキの出 {jack:g} mm", f"Sole board {v['sole']:g} mm + jack extension {jack:g} mm")
                              + (_t("（ロングジャッキベース）", " (long jack base)") if jack > Scaffold.JACK else ""))
        good = []
        try:
            self.items, bad = plan(self.edges, v)
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeScaffold: {e}\n")
            self.items, bad = [], [str(e)]
        for item in self.items:
            errors, texts = item.check()
            bad += errors
            good += texts
        if not self.items and not bad:
            bad.append(_t("足場にできる線がありません。", "No usable line was found."))
        self.rows = []
        self.lbl_line.setText(_t("足場の中心線にする線: ", "Scaffold center line: ") + _t(f"{len(self.edges)} 本", f"{len(self.edges)} line(s)"))
        self.lbl_strut.setText("")
        self.lbl_info.setText("")
        if self.items and not bad:
            for item in self.items:
                item.build()
            self.rows = Scaffold.merge(self.items)
            line, length = (sum(getattr(s, n) for s in self.items) / 1000 for n in ("line", "length"))
            corners = sum(s.corners for s in self.items)
            text = _t(f"線の長さ {line:,.2f} m → <b>枠組 {length:,.2f} m</b>（{sum(s.bays for s in self.items)} スパン × {v['lifts']} 段）、"
                      f"最上段の床の高さ <b>{max(s.top for s in self.items) / 1000:,.2f} m</b>",
                      f"Line {line:,.2f} m → <b>frames {length:,.2f} m</b> ({sum(s.bays for s in self.items)} bays × {v['lifts']} lifts), "
                      f"top deck at <b>{max(s.top for s in self.items) / 1000:,.2f} m</b>")
            if corners:
                text += _t(f"<br>折れ点 {corners} か所: 枠を角まで通し、枠と枠の間だけを、まっすぐな単管と足場板でつなぎます。",
                           f"<br>{corners} corner(s): frames run through, and straight tubes and planks span only from frame to frame.")
            self.lbl_line.setText(text)
            if v["struts"]:
                _, foot, size = self.items[0].strut_shape()
                self.lbl_strut.setText(_t(f"足元は足場から {foot / 1000:.2f} m 外に出ます。単管の長さは約 {size / 1000:.2f} m です。",
                                          f"The feet stand {foot / 1000:.2f} m outside the scaffold. Tube length: about {size / 1000:.2f} m."))
            self.lbl_info.setText(info_text(summary(self.items), self.rows))
        fill_table(self.grid, self.rows, summary(self.items) if self.rows else [])
        good = list(dict.fromkeys(good))
        self.lbl_check.setText("<br>".join([f"<span style='color:{UP};'>{e}</span>" for e in bad[:4]] + good[:7]))
        self.btn_ok.setEnabled(not bad)
        self.btn_list.setEnabled(not bad)

    def show_list(self):
        self.timer.stop()
        self.refresh()
        if self.rows:
            run_dialog(QuantityDialog(summary(self.items), self.rows, layout_table(self.items), self))

    def accept(self):
        self.timer.stop()
        self.refresh()                  # 入力した直後に押されても、最新の値で調べる
        if self.btn_ok.isEnabled():
            super(ScaffoldDialog, self).accept()


def run_dialog(dialog):
    return (getattr(dialog, "exec", None) or dialog.exec_)()


# ---------------------------------------------------------------- 足場に数量を覚えさせる
def _pack(kind, row):
    return "\t".join([kind] + ["" if c is None else str(int(c)) if isinstance(c, bool) else str(c) for c in row])


def _number(text):
    value = float(text)
    return int(value) if value == int(value) else value


def store(box, info, rows, table):
    box.addProperty("App::PropertyStringList", "ScaffoldList", "Quantities")
    box.ScaffoldList = [_pack("info", r) for r in info] + [_pack("row", r) for r in rows] + [_pack("side", r) for r in table]


def recall(lines):
    """覚えておいた数量を読む: (大きさ, 数量, 割付)"""
    info, rows, table = [], [], []
    for line in lines:
        kind, *c = line.split("\t")
        if kind == "info":
            try:
                c[1] = _number(c[1])
            except ValueError:
                pass
            info.append(tuple(c))
        elif kind == "row":
            rows.append((c[0], c[1], c[2], int(c[3]), c[4], float(c[5]) if c[5] else None, c[6] == "1"))
        elif kind == "side":
            table.append((int(c[0]), int(c[1]), int(c[2]), c[3], int(c[4]), int(c[5])))
    return info, [r for r in rows if r[3] > 0], table       # 部材を全部消した行は出さない


def chosen_scaffold():
    """選んである足場（中の部材を選んでいてもよい）。なければ None"""
    for sel in FreeCADGui.Selection.getSelectionEx():
        for obj in [sel.Object] + list(getattr(sel.Object, "InList", None) or []):
            if getattr(obj, "ScaffoldList", None):
                return obj
    return None


# ---------------------------------------------------------------- コマンド
class Tool_MakeScaffold:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "scaffold.png").replace("\\", "/"),
            "MenuText": "線に沿って足場を建てる",
            "ToolTip": "ドラフトで描いた線を中心線にして、枠組足場（ビティ枠）を建て、必要な数量を出します。幅・延長・高さの寸法線も付きます。建てた足場を選んで押すと、数量をもう一度出したり、2回クリックで部材を1つずつ消したりできます",
        }

    def create(self, items, v):
        doc = FreeCAD.ActiveDocument
        info, rows, table = summary(items), Scaffold.merge(items), layout_table(items)
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("線に沿って足場を建てる", "Scaffold Along a Line"),
                          initial_text=_t("部材を並べています...", "Placing the parts..."))
                with undo_step(doc, "CreateScaffold"):
                    box = doc.addObject("App::Part", "Scaffold")
                    size = sum(s.length for s in items) / 1000
                    box.Label = _t(f"足場（{size:,.1f} m・{v['lifts']}段）", f"Scaffold ({size:,.1f} m, {v['lifts']} lifts)")
                    store(box, info, rows, table)
                    number = {row[:3]: n for n, row in enumerate(rows)}
                    for i, item in enumerate(items):
                        def _step(rate, i=i):
                            bar.update(5 + int(85 * (i + rate) / len(items)), _t("部材を並べています...", "Placing the parts..."))

                        for name, label, shape, color, tags in make_parts(item, v["scale"], _step, v["clamps"]):
                            obj = doc.addObject("Part::Feature", f"Scaffold_{name}")
                            view = getattr(obj, "ViewObject", None)
                            if view is not None and hasattr(view, "AngularDeflection"):
                                view.AngularDeflection = 60         # 細いパイプが何千本もあるので、丸みを粗く描いて軽くする（形そのものは丸いまま）
                            obj.Shape = shape
                            obj.Label = f"{label}_{i + 1}" if len(items) > 1 else label
                            obj.addProperty("App::PropertyStringList", "ScaffoldPieces", "Quantities")
                            obj.ScaffoldPieces = [ScaffoldErase.pack_piece([(number[key], n) for key, n in tag]) for tag in tags]
                            obj.setEditorMode("ScaffoldPieces", 2)          # 中だけで使うので、画面には出さない
                            if view is not None:
                                view.ShapeColor = color
                                view.DisplayMode = "Shaded"
                            box.addObject(obj)
                    if v["dims"]:
                        names = (("Scaffold_Dimensions", _t("寸法線", "Dimensions")), ("Scaffold_DimensionText", _t("寸法の文字", "Dimension text")))
                        for (name, label), shape in zip(names, make_dimensions(items, v["scale"])):
                            if shape is None:
                                continue
                            obj = doc.addObject("Part::Feature", name)
                            obj.Shape = shape
                            obj.Label = label
                            obj.addProperty("App::PropertyBool", "ScaffoldNote", "Quantities")
                            obj.setEditorMode("ScaffoldNote", 2)
                            view = getattr(obj, "ViewObject", None)
                            if view is not None:
                                view.ShapeColor = view.LineColor = (0.05, 0.10, 0.35)
                                view.LineWidth = 2
                                if name == "Scaffold_DimensionText":
                                    view.DisplayMode = "Shaded"         # 文字の輪郭の線を出すと、遠くから見たときに黒くつぶれる
                            box.addObject(obj)
                    bar.update(95, _t("画面を更新しています...", "Updating the view..."))
                    doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeScaffold: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"足場を作れませんでした。\n{e}", f"The scaffold could not be created.\n{e}"))
            return None
        return box

    @staticmethod
    def show(box, parent, plain=False):
        """数量の一覧を出し、「部材を消す」が押されたら、消すための小さな窓を出す"""
        dlg = QuantityDialog(*recall(box.ScaffoldList), parent=parent, box=None if plain else box)
        run_dialog(dlg)
        if dlg.erasing:
            ScaffoldErase.Eraser(box, lambda b, window: Tool_MakeScaffold.show(b, window, True), FreeCADGui.getMainWindow()).start()

    def Activated(self):
        window = FreeCADGui.getMainWindow()
        old = chosen_scaffold() if FreeCAD.ActiveDocument else None
        if old is not None:                                 # 建てた足場を選んで押したときは、数量を出す
            self.show(old, window)
            return
        edges = selected_lines() if FreeCAD.ActiveDocument else []
        if not edges:
            QtWidgets.QMessageBox.information(None, _t("線を選んでください", "Select a line"), _t(
                "足場の中心にしたい線を選んでから、もう一度押してください。\n\n"
                "使える線:\n"
                "・ドラフトの線、連続線、四角、円、円弧、スプライン\n"
                "・スケッチの線\n"
                "・読み込んだDXFなどの線（レイヤーやグループごと選べます）\n\n"
                "ばらばらの線も、端どうしがつながっていれば1つの足場になります。\n"
                "建てた足場を選んでこのボタンを押すと、数量をもう一度出したり、部材を1つずつ消したりできます。",
                "Select the center line of the scaffold, then run this tool again.\n\n"
                "You can use:\n"
                "- Draft lines, wires, rectangles, circles, arcs and splines\n"
                "- Sketch lines\n"
                "- Lines imported from DXF and other files (a whole layer or group is fine)\n\n"
                "Separate lines become one scaffold when their ends meet.\n"
                "Select a finished scaffold and run this tool to see its quantities again or to erase single parts."))
            return
        dlg = ScaffoldDialog(edges, parent=window)
        if run_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        made = self.create(dlg.items, dlg.get_values())
        if not made:
            return
        gui_doc = FreeCADGui.ActiveDocument
        if gui_doc is not None and hasattr(gui_doc.ActiveView, "fitAll"):
            gui_doc.ActiveView.fitAll()
        self.show(made, window)


FreeCADGui.addCommand("Construction_MakeScaffold", Tool_MakeScaffold())

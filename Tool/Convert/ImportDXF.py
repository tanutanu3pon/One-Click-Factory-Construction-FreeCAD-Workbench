# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ImportDXF.py
"""AutoCAD などの図面（.dwg / .dxf）を、画層で分けずに軽く読み込む"""
import math
import os
from collections import Counter

import FreeCAD
import FreeCADGui
import Part

import Core.DwgConverter as DwgConverter
import Core.DxfFile as DxfFile
import Core.LineWork as LineWork
import Core.Progress as Progress
from Core.Controller import TranslatedDialog
from Core.JwwFile import arc_points
from Core.Language import get_language
from Core.QtCompat import QtWidgets
from Core.Undo import undo_step
from Tool.Convert.ImportJWW import make_edge

MANY_TEXTS = 3000
MANY_OBJECTS = 2000
FAR = 1.0e6             # これより遠い（mm）と、画面の線がふるえて見える
NAMES = {"HATCH": ("ハッチング", "Hatches"), "IMAGE": ("画像", "Images"), "3DSOLID": ("立体", "3D solids"),
         "3D": ("3Dの網目", "3D meshes"), "XLINE": ("構築線", "Construction lines"), "RAY": ("放射線", "Rays"),
         "WIPEOUT": ("ワイプアウト", "Wipeouts"), "REGION": ("リージョン", "Regions"), "OLE2FRAME": ("貼り付けた物", "OLE objects")}


def _t(ja, en):
    return en if get_language() == "English" else ja


# ---------------------------------------------------------------- 大きさと原点
def bounds(figures):
    box = [math.inf, math.inf, -math.inf, -math.inf]
    for kind, v, _ in figures:
        for k, u, _ in (v if kind == "path" else ((kind, v, False),)):
            if k == "line":
                xs, ys = (u[0], u[2]), (u[1], u[3])
            elif k == "arc":
                points = arc_points(u, 0.3)
                xs, ys = [p[0] for p in points], [p[1] for p in points]
            elif k == "spline":
                xs, ys = [p[0] for p in u[1]], [p[1] for p in u[1]]
            else:
                xs, ys = (u[0],), (u[1],)
            box = [min(box[0], *xs), min(box[1], *ys), max(box[2], *xs), max(box[3], *ys)]
    return tuple(box) if box[0] <= box[2] else (0.0, 0.0, 0.0, 0.0)


def placed(kind, v, k, x, y):
    """k 倍してから (x, y) だけ動かす"""
    if kind == "line":
        return v[0] * k + x, v[1] * k + y, v[2] * k + x, v[3] * k + y
    if kind == "arc":
        return (v[0] * k + x, v[1] * k + y, v[2] * k, v[3] * k) + tuple(v[4:])
    if kind == "path":
        return [(a, placed(a, u, k, x, y), back) for a, u, back in v]
    if kind == "spline":
        return v[0], [(p[0] * k + x, p[1] * k + y) for p in v[1]], v[2], v[3]
    if kind == "text":
        return (v[0] * k + x, v[1] * k + y, v[2], v[3] * k) + tuple(v[4:])
    return v[0] * k + x, v[1] * k + y


# ---------------------------------------------------------------- 形にする
def _vector(p):
    return FreeCAD.Vector(p[0], p[1], 0)


def spline_edge(v):
    degree, poles, weights, knots = v
    values, counts = [], []
    for k in knots:
        if values and abs(k - values[-1]) <= 1e-9 * max(1.0, abs(knots[-1] - knots[0])):
            counts[-1] += 1
        else:
            values.append(k)
            counts.append(1)
    counts[0], counts[-1] = min(counts[0], degree + 1), min(counts[-1], degree + 1)
    curve = Part.BSplineCurve()
    points = [_vector(p) for p in poles]
    if weights:
        curve.buildFromPolesMultsKnots(points, counts, values, False, degree, list(weights))
    else:
        curve.buildFromPolesMultsKnots(points, counts, values, False, degree)
    return curve.toShape()


def one_edge(kind, v):
    return spline_edge(v) if kind == "spline" else make_edge(kind, v)


def make_wire(chain, closed):
    """つながった線を、1本の線（ワイヤ）にする。少しのすき間は、線の端を動かして埋める"""
    parts = LineWork.unfold(chain)
    if len(parts) == 1:
        return Part.Wire([one_edge(*parts[0][:2])])
    if all(kind == "line" for kind, _, _ in parts):
        points = [parts[0][1][2:] if parts[0][2] else parts[0][1][:2]]
        points += [v[:2] if back else v[2:] for _, v, back in parts]
        if closed:
            points[-1] = points[0]
        points = [p for i, p in enumerate(points) if i == 0 or math.dist(p, points[i - 1]) > 1e-7]
        return Part.makePolygon([_vector(p) for p in points]) if len(points) > 1 else None
    edges, first, now = [], None, None
    for i, (kind, v, back) in enumerate(parts):
        a, b = LineWork.ends(kind, v) or (v[1][0], v[1][-1])
        if back:
            a, b = b, a
        start = a if now is None else now
        stop = first if closed and i == len(parts) - 1 else b
        first = first or a
        off = math.dist(start, a) > 1e-7 or math.dist(stop, b) > 1e-7
        now = stop
        if kind == "line":
            if math.dist(start, stop) > 1e-7:
                edges.append(Part.makeLine(_vector(start), _vector(stop)))
            continue
        if off and kind == "arc" and v[2] - v[3] < v[2] * 1e-9:
            middle = LineWork.arc_at(v, v[5] + v[6] / 2)
            edges.append(Part.Arc(_vector(start), _vector(middle), _vector(stop)).toShape())
            continue
        edge = one_edge(kind, v)
        if edge is None:
            now = start
            continue
        if math.dist(start, a) > 1e-7:
            edges.append(Part.makeLine(_vector(start), _vector(a)))
        edges.append(edge)
        if math.dist(stop, b) > 1e-7:
            edges.append(Part.makeLine(_vector(b), _vector(stop)))
    return Part.Wire(edges) if edges else None


def make_shapes(figures, connect, gap, step=None):
    """線の図形を形の一覧にする。戻り値: (形の一覧, 作れなかった数)"""
    shapes, failed = [], 0
    if connect:
        chains = LineWork.join(figures, gap)
        for n, (chain, closed) in enumerate(chains):
            try:
                shape = make_wire(chain, closed)
                if shape is not None:
                    shapes.append(shape)
            except Exception:                       # つなげないときは、ばらばらのまま入れる
                for kind, v, _ in LineWork.unfold(chain):
                    failed += _add(shapes, kind, v)
            if step and n % 2000 == 0:
                step(n / len(chains))
        return shapes, failed
    for n, (kind, v, _) in enumerate(figures):
        for k, u, _ in (v if kind == "path" else ((kind, v, False),)):
            failed += _add(shapes, k, u)
        if step and n % 2000 == 0:
            step(n / len(figures))
    return shapes, failed


def _add(shapes, kind, v):
    try:
        edge = one_edge(kind, v)
    except Exception as e:
        FreeCAD.Console.PrintLog(f"ImportDXF: {kind}: {e}\n")
        edge = None
    if edge is None:
        return 1
    shapes.append(edge)
    return 0


def _show_lines(obj, color=None):
    view = getattr(obj, "ViewObject", None)
    if view is None:
        return
    for key, value in (("LineWidth", 1.0), ("DisplayMode", "Wireframe"), ("LineColor", color)):
        if value is not None:
            try:
                setattr(view, key, value)
            except Exception:
                pass


def load(doc, figures, title, scale, move, connect=True, gap=0.01, separate=False, step=None):
    """図面を書類に入れる。move は原点にする位置（図面の座標）。戻り値: (入れ物, 作れなかった数, 線の本数)"""
    step = step or (lambda done: None)
    figures = [(kind, placed(kind, v, scale, -move[0] * scale, -move[1] * scale), dim) for kind, v, dim in figures]
    group = doc.addObject("App::DocumentObjectGroup", "Drawing")
    group.Label = title
    if move[0] or move[1]:                          # あとで元の座標に戻せるように、控えておく
        group.addProperty("App::PropertyVector", "DrawingOrigin", "ClickFactory", "Original position (mm)")
        group.DrawingOrigin = FreeCAD.Vector(move[0] * scale, move[1] * scale, 0)
    failed = total = 0
    for part, dim, name, label, color in ((0.0, False, "Lines", _t("線", "Lines"), None),
                                          (0.6, True, "Dimensions", _t("寸法線", "Dimensions"), (0.0, 0.45, 0.2))):
        lines = [f for f in figures if f[2] == dim and f[0] not in ("text", "point")]
        lines, _ = LineWork.drop_copies(lines)
        if not lines:
            continue
        shapes, bad = make_shapes(lines, connect, gap, lambda done: step(part + 0.2 * done))
        failed += bad
        total += len(shapes)
        if separate and not dim:
            inner = doc.addObject("App::DocumentObjectGroup", name)
            inner.Label = label
            group.addObject(inner)
            for n, shape in enumerate(shapes):
                obj = doc.addObject("Part::Feature", "Line")
                obj.Shape = shape
                inner.addObject(obj)
                _show_lines(obj)
                if n % 100 == 0:
                    step(0.2 + 0.4 * n / len(shapes))
        elif shapes:
            obj = doc.addObject("Part::Feature", name)
            obj.Label = label
            obj.Shape = Part.makeCompound(shapes)
            group.addObject(obj)
            _show_lines(obj, color)
    points = [Part.Vertex(v[0], v[1], 0) for kind, v, _ in figures if kind == "point"]
    if points:
        obj = doc.addObject("Part::Feature", "Points")
        obj.Label = _t("点", "Points")
        obj.Shape = Part.makeCompound(points)
        group.addObject(obj)
    step(0.8)
    for dim, name, label in ((False, "Texts", _t("文字", "Texts")), (True, "DimensionTexts", _t("寸法の数字", "Dimension texts"))):
        words = [v for kind, v, d in figures if kind == "text" and d == dim]
        if words:
            inner = doc.addObject("App::DocumentObjectGroup", name)
            inner.Label = label
            group.addObject(inner)
            for n, v in enumerate(words):
                inner.addObject(add_text(doc, *v))
                if n % 100 == 0:
                    step(0.8 + 0.2 * n / len(words))
    return group, failed, total


def add_text(doc, x, y, turn, high, side, text):
    """FreeCAD に元からある注釈を使う（Draft の文字より、ずっと軽い）"""
    obj = doc.addObject("App::Annotation", "Text")
    obj.LabelText = text.split("\n")
    obj.Position = FreeCAD.Vector(x, y, 0)
    obj.Label = text.replace("\n", " ")[:40]
    view = getattr(obj, "ViewObject", None)
    if view is not None:
        for key, value in (("DisplayMode", "World"), ("FontName", "MS Gothic"), ("FontSize", high * 1.2),
                           ("LineSpacing", 1.4), ("Rotation", turn), ("Justification", ("Left", "Center", "Right")[side]),
                           ("TextColor", (0.0, 0.2, 0.6))):
            try:
                setattr(view, key, value)
            except Exception:                       # 版によって、ない項目がある
                pass
    return obj


# ---------------------------------------------------------------- 画面
class ImportDXFDialog(TranslatedDialog):
    def __init__(self, title, drawing, parent=None):
        super(ImportDXFDialog, self).__init__(parent)
        self.drawing, self.cache = drawing, {}
        self.setWindowTitle(_t("DWG・DXFを読み込む", "Import DWG / DXF"))
        self.resize(520, 460)
        figures, skipped = self.figures(False)
        count = Counter()
        for kind, v, dim in figures:
            count["dim" if dim else kind if kind in ("text", "point") else "line"] += 1
        self.count = count
        self.own_unit = drawing.unit()

        layout = QtWidgets.QVBoxLayout(self)
        lines = [f"<b>{title}</b>".replace("&", "&amp;"),
                 _t(f"線 {count['line']:,}　文字 {count['text']:,}　寸法線の部品 {count['dim']:,}　点 {count['point']:,}",
                    f"Lines {count['line']:,}   Texts {count['text']:,}   Dimension parts {count['dim']:,}   Points {count['point']:,}")]
        left = [f"{_t(*NAMES[k])} {n:,}" for k, n in skipped.most_common() if k in NAMES]
        other = sum(n for k, n in skipped.items() if k not in NAMES)
        if other:
            left.append(_t(f"その他 {other:,}", f"Others {other:,}"))
        if left:
            lines.append("<span style='color:#b34700;'>" + _t("読み込まない物: ", "Not imported: ") + _t("、", ", ").join(left) + "</span>")
        info = QtWidgets.QLabel("<br>".join(lines))
        info.setWordWrap(True)
        layout.addWidget(info)

        self.chk_text = QtWidgets.QCheckBox(_t("文字を読み込む", "Import texts"))
        self.chk_text.setChecked(0 < count["text"] <= MANY_TEXTS)
        self.chk_text.setEnabled(count["text"] > 0)
        self.chk_dim = QtWidgets.QCheckBox(_t("寸法線を読み込む（寸法の数字と、引き出し線も）", "Import dimensions (with their texts and leaders)"))
        self.chk_dim.setChecked(count["dim"] > 0)
        self.chk_dim.setEnabled(count["dim"] > 0)
        self.chk_hidden = QtWidgets.QCheckBox(_t("非表示・フリーズの画層も読み込む", "Import hidden and frozen layers"))
        self.chk_hidden.toggled.connect(self.refresh)

        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.combo_line = QtWidgets.QComboBox()
        self.combo_line.addItems([_t("端の合う線を、全てつなげる", "Join all lines that meet"),
                                  _t("つなげずに、1本ずつバラバラにする", "Break everything into single lines")])
        self.combo_line.currentIndexChanged.connect(self.refresh)
        form.addRow(_t("線:", "Lines:"), self.combo_line)
        self.spin_gap = QtWidgets.QDoubleSpinBox()
        self.spin_gap.setDecimals(4)
        self.spin_gap.setRange(0.0001, 1000.0)
        self.spin_gap.setValue(0.01)
        self.spin_gap.setSuffix(" mm")
        form.addRow(_t("つなげるすき間:", "Join gaps up to:"), self.spin_gap)
        self.combo_unit = QtWidgets.QComboBox()
        names = {1.0: "mm", 10.0: "cm", 1000.0: "m", 25.4: "inch", 304.8: "feet"}
        self.units = [self.own_unit or 1.0] + [1.0, 10.0, 1000.0, 25.4, 304.8]
        own = names.get(self.own_unit, f"{self.own_unit:g} mm" if self.own_unit else "")
        self.combo_unit.addItems([_t(f"図面の設定どおり（{own}）", f"As set in the drawing ({own})") if own
                                  else _t("図面に書いていない（mm とみなす）", "Not set in the drawing (treat as mm)")]
                                 + ["mm", "cm", "m", "inch", "feet"])
        self.combo_unit.currentIndexChanged.connect(self.refresh)
        form.addRow(_t("図面の単位:", "Drawing unit:"), self.combo_unit)
        self.combo_origin = QtWidgets.QComboBox()
        self.combo_origin.addItems([_t("図面の座標のまま", "Keep the coordinates"),
                                    _t("図形の左下を原点にする", "Lower left at the origin"),
                                    _t("図形の中央を原点にする", "Center at the origin")])
        box = bounds(figures)
        if max(abs(c) for c in box) * self.units[0] > FAR:
            self.combo_origin.setCurrentIndex(1)
        self.combo_origin.currentIndexChanged.connect(self.refresh)
        form.addRow(_t("原点:", "Origin:"), self.combo_origin)
        self.chk_separate = QtWidgets.QCheckBox(_t("線を1本ずつ別の物にする（1本ずつ動かしたり消したりできます）",
                                                   "Make each line its own object (move or delete them one by one)"))
        self.chk_separate.toggled.connect(self.refresh)
        for widget in (self.chk_text, self.chk_dim, self.chk_separate, self.chk_hidden):
            layout.addWidget(widget)
        self.lbl_note = QtWidgets.QLabel()
        self.lbl_note.setWordWrap(True)
        layout.addWidget(self.lbl_note)
        layout.addStretch(1)
        buttons = QtWidgets.QHBoxLayout()
        btn_ok = QtWidgets.QPushButton(_t("読み込む", "Import"))
        btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        buttons.addWidget(btn_ok, 2)
        buttons.addWidget(btn_cancel, 1)
        layout.addLayout(buttons)
        self.refresh()

    def figures(self, hidden):
        if hidden not in self.cache:
            self.cache[hidden] = DxfFile.flatten(self.drawing, hidden)
        return self.cache[hidden]

    def connect_lines(self):
        return self.combo_line.currentIndex() == 0

    def scale(self):
        return self.units[self.combo_unit.currentIndex()]

    def chosen(self):
        """選んだとおりに、要らない物を除いた図形"""
        words, dims = self.chk_text.isChecked(), self.chk_dim.isChecked()
        return [f for f in self.figures(self.chk_hidden.isChecked())[0] if (dims if f[2] else words or f[0] != "text")]

    def move(self):
        way = self.combo_origin.currentIndex()
        if way == 0:
            return 0.0, 0.0
        x0, y0, x1, y1 = bounds(self.chosen())
        return (x0, y0) if way == 1 else ((x0 + x1) / 2, (y0 + y1) / 2)

    def refresh(self, *_args):
        self.spin_gap.setEnabled(self.connect_lines())
        x0, y0, x1, y1 = box = bounds(self.figures(self.chk_hidden.isChecked())[0])
        k = self.scale()
        wide, high = (x1 - x0) * k, (y1 - y0) * k
        size = (f"{wide / 1000:,.2f} × {high / 1000:,.2f} m" if max(wide, high) >= 10000 else f"{wide:,.1f} × {high:,.1f} mm")
        notes = [_t(f"<b>読み込んだ大きさ: {size}</b>", f"<b>Size: {size}</b>"),
                 _t("画層では分けずに、まとめて軽く入ります。", "Layers are ignored to keep the drawing light.")]
        if self.combo_origin.currentIndex() == 0 and max(abs(c) for c in box) * k > FAR:
            notes.append("<span style='color:#b34700;'>" + _t(
                "原点から遠いので、画面の線がふるえて見えることがあります。", "It is far from the origin, so lines may look shaky.") + "</span>")
        if self.chk_separate.isChecked() and self.count["line"] > MANY_OBJECTS:
            notes.append("<span style='color:#b34700;'>" + _t(
                "線が多いので、別々の物にすると、とても重くなります。", "There are many lines; separate objects will be very slow.") + "</span>")
        if self.count["text"] > MANY_TEXTS:
            notes.append(_t("文字が多いので、読み込むと時間がかかります。", "There are many texts; importing them takes time."))
        self.lbl_note.setText("<br>".join(notes))


# ---------------------------------------------------------------- コマンド
class Tool_ImportDXF:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "import_dxf.png").replace("\\", "/"),
            "MenuText": "DWG・DXFを読み込む",
            "ToolTip": "AutoCADなどの図面を、画層で分けずに軽く読み込みます。文字・寸法線・線のつなぎ方を選べます",
        }

    def Activated(self):
        main = FreeCADGui.getMainWindow()
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            None, _t("図面を選ぶ", "Choose a drawing"), "", "DWG / DXF (*.dwg *.dxf)")
        if not path:
            return
        title = os.path.splitext(os.path.basename(path))[0]
        name = _t("DWG・DXFを読み込む", "Import DWG / DXF")
        dwg = path.lower().endswith(".dwg")
        if dwg and not DwgConverter.prepare(main):
            return
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=name, initial_text=_t("DWGを変換しています...", "Converting the DWG...") if dwg
                          else _t("図面を読んでいます...", "Reading the drawing..."))
                if dwg:
                    data = DwgConverter.to_dxf(path)
                else:
                    with open(path, "rb") as f:
                        data = f.read()
                bar.update(60, _t("図面を読んでいます...", "Reading the drawing..."))
                drawing = DxfFile.read(data)
                del data
                dlg = ImportDXFDialog(title, drawing, parent=main)
                bar.update(100, _t("完了しました", "Done"))
            if not sum(dlg.count.values()):
                QtWidgets.QMessageBox.information(None, _t("読み込めません", "Cannot import"), _t(
                    "この図面には、読み込める線や文字がありません。", "This drawing has no lines or texts to import."))
                return
            run = getattr(dlg, "exec", None) or dlg.exec_
            if run() != QtWidgets.QDialog.Accepted:
                return
            doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Drawing")
            with Progress.ProgressManager() as bar:
                bar.start(title=name, initial_text=_t("図形を作っています...", "Creating the figures..."))
                with undo_step(doc, "Import DXF"):
                    _group, failed, total = load(
                        doc, dlg.chosen(), title, dlg.scale(), dlg.move(), dlg.connect_lines(), dlg.spin_gap.value(),
                        dlg.chk_separate.isChecked(), lambda done: bar.update(int(done * 95)))
                    doc.recompute()
                bar.update(100, _t("完了しました", "Done"))
        except (DxfFile.DxfError, DwgConverter.DwgError) as e:
            FreeCAD.Console.PrintError(f"ImportDXF: {e}\n")
            QtWidgets.QMessageBox.information(None, _t("読み込めません", "Cannot import"), _t(
                f"この図面は読めませんでした。\nAutoCADなどで、別の版のDXFとして保存し直すと、読めることがあります。\n\n{e}",
                f"This drawing could not be read.\nSaving it as another DXF version may help.\n\n{e}"))
            return
        except Exception as e:
            FreeCAD.Console.PrintError(f"ImportDXF: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"読み込めませんでした。\n{e}", f"Could not import.\n{e}"))
            return
        FreeCAD.Console.PrintMessage(_t(f"{title}: 線 {total:,} 本を読み込みました。\n", f"{title}: {total:,} line(s) imported.\n"))
        if failed:
            FreeCAD.Console.PrintWarning(_t(f"形にできない線 {failed} 本は、読み込みませんでした。\n",
                                            f"{failed} line(s) could not be created.\n"))
        view = FreeCADGui.activeView() if hasattr(FreeCADGui, "activeView") else None
        if view is not None and hasattr(view, "viewTop"):
            view.viewTop()
            FreeCADGui.SendMsgToActiveView("ViewFit")


FreeCADGui.addCommand("Ring_ImportDXF", Tool_ImportDXF())

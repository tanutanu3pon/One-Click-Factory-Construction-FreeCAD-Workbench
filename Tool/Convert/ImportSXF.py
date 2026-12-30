# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ImportSXF.py
"""電子納品の図面 SXF（.sfc / .p21 / .sfz / .p2z）を読み込む"""
import os
from collections import Counter

import FreeCAD
import FreeCADGui
import Part

import Core.JwwFile as JwwFile
import Core.Progress as Progress
import Core.SxfFile as SxfFile
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtWidgets
from Core.Undo import undo_step
from Tool.Convert.ExportJWW import ratio
from Tool.Convert.ImportDXF import FAR, add_text
from Tool.Convert.ImportJWW import make_edge, make_face

MANY_TEXTS = 3000


def _t(ja, en):
    return en if get_language() == "English" else ja


def draw_style(line):
    return ("Solid" if line == "continuous" else "Dotted" if line == "dotted"
            else "Dashdot" if "dot" in line or "chain" in line else "Dashed")


def screen_color(color):
    """白い線は、明るい画面で見えないので黒にする（印刷でも黒になる色）"""
    return (0, 0, 0) if min(color) > 235 else color


def placed(drawing, way):
    """way: ("all", 縮尺) 全部を同じ縮尺で戻す / ("each", 0) 図ごとの縮尺で戻す / ("part", 番号) 部分図の座標のまま
    戻り値: [(種類, 中身, 見た目), ...]"""
    kind, value = way
    if kind == "part":
        m = SxfFile.inverse(drawing.parts[value].matrix)
        return [(f.kind, SxfFile.moved(f.kind, f.v, m), f.style) for f in drawing.figures if f.part == value]
    if kind == "all":
        m = (value, 0.0, 0.0, value, 0.0, 0.0)
        return [(f.kind, SxfFile.moved(f.kind, f.v, m), f.style) for f in drawing.figures]
    each = [(p.scale, 0.0, 0.0, p.scale, 0.0, 0.0) for p in drawing.parts]
    return [(f.kind, SxfFile.moved(f.kind, f.v, each[f.part]), f.style) for f in drawing.figures]


def bounds(figures):
    xs, ys = [], []
    for kind, v, _ in figures:
        points = ([v[:2], v[2:]] if kind == "line" else JwwFile.arc_points(v, 0.5) if kind == "arc" else v if kind == "curve"
                  else v[0] if kind == "fill" else [v[:2]])
        xs += [p[0] for p in points]
        ys += [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0.0, 0.0, 0.0, 0.0)


def make_shape(kind, v):
    if kind == "fill":
        return make_face(v)
    if kind == "point":
        return Part.Vertex(v[0], v[1], 0)
    if kind == "curve":
        points = [p for i, p in enumerate(v) if i == 0 or abs(p[0] - v[i - 1][0]) + abs(p[1] - v[i - 1][1]) > 1e-7]
        return Part.makePolygon([FreeCAD.Vector(x, y, 0) for x, y in points]) if len(points) > 1 else None
    return make_edge(kind, v)


def load(doc, drawing, title, figures, move, texts=True, fills=True, hidden=False, step=None):
    """図面を書類に入れる。戻り値: (入れ物, 作れなかった図形の数)"""
    shapes, words, failed = {}, {}, 0
    dx, dy = -move[0], -move[1]
    shift = (1.0, 0.0, 0.0, 1.0, dx, dy)
    for number, (kind, v, style) in enumerate(figures):
        if style.layer in drawing.hidden_layers and not hidden:
            continue
        v = SxfFile.moved(kind, v, shift)
        if kind == "text":
            if texts:
                words.setdefault(style.layer, []).append(v)
            continue
        if kind == "fill" and not fills:
            continue
        try:
            shape = make_shape(kind, v)
        except Exception as e:
            FreeCAD.Console.PrintLog(f"ImportSXF: {kind}: {e}\n")
            shape = None
        if shape is None:
            failed += 1
            continue
        group = kind if kind in ("fill", "point") else "line"
        look = draw_style(style.line) if group == "line" else "Solid"
        shapes.setdefault(style.layer, {}).setdefault((group, screen_color(style.color), look), []).append(shape)
        if step and number % 2000 == 0:
            step(0.6 * number / len(figures))

    part = doc.addObject("App::Part", "SXF")
    part.Label = title
    if move[0] or move[1]:                          # あとで元の座標に戻せるように、控えておく
        part.addProperty("App::PropertyVector", "DrawingOrigin", "ClickFactory", "Original position (mm)")
        part.DrawingOrigin = FreeCAD.Vector(move[0], move[1], 0)
    names = {"line": _t("線", "Lines"), "point": _t("点", "Points"), "fill": _t("塗りつぶし", "Fills")}
    layers = sorted(set(shapes) | set(words))
    for number, name in enumerate(layers):
        layer = doc.addObject("App::DocumentObjectGroup", "Layer")
        layer.Label = name or _t("レイヤなし", "No layer")
        part.addObject(layer)
        for (group, color, look), items in shapes.get(name, {}).items():
            obj = doc.addObject("Part::Feature", "SXF_" + group)
            obj.Label = names[group]
            obj.Shape = Part.makeCompound(items)
            layer.addObject(obj)
            view = getattr(obj, "ViewObject", None)
            if view is None:
                continue
            tone = tuple(c / 255.0 for c in color)
            view.LineColor = view.PointColor = tone
            view.LineWidth, view.PointSize = 1.0, 4.0
            if group == "fill":
                view.ShapeColor = tone
            elif group == "line":
                view.DrawStyle = look
        if words.get(name):
            inner = doc.addObject("App::DocumentObjectGroup", "Texts")
            inner.Label = _t("文字", "Texts")
            layer.addObject(inner)
            for x, y, turn, high, side, text, _font, _wide in words[name]:
                inner.addObject(add_text(doc, x, y, turn, high, side, text))
        if step:
            step(0.6 + 0.4 * (number + 1) / len(layers))
    return part, failed


# ---------------------------------------------------------------- 画面
class ImportSXFDialog(TranslatedDialog):
    def __init__(self, title, drawing, parent=None):
        super(ImportSXFDialog, self).__init__(parent)
        self.drawing = drawing
        self.setWindowTitle(_t("SXF（電子納品）の図面を読み込む", "Import an SXF Drawing"))
        self.resize(540, 400)
        count = Counter("line" if f.kind == "curve" else f.kind for f in drawing.figures)
        self.count = count
        each = Counter(f.part for f in drawing.figures)
        weight = Counter()
        for number, n in each.items():
            weight[drawing.parts[number].scale] += n
        # 一番多く使われている部分図の縮尺を、図面の縮尺とみなす
        views = Counter({s: n for s, n in weight.items() if s != 1.0}) or weight or Counter({1.0: 1})
        self.main = views.most_common(1)[0][0]

        layout = QtWidgets.QVBoxLayout(self)
        layers = len({f.style.layer for f in drawing.figures})
        wide, high = drawing.size
        lines = [f"<b>{title}</b>".replace("&", "&amp;"),
                 _t(f"用紙: {wide:g} × {high:g} mm　縮尺: ", f"Paper: {wide:g} x {high:g} mm   Scale: ")
                 + _t("、", ", ").join(ratio(s) for s in sorted(views)),
                 _t(f"線 {count['line']:,}　円・円弧 {count['arc']:,}　文字 {count['text']:,}　塗りつぶし {count['fill']:,}　レイヤ {layers}",
                    f"Lines {count['line']:,}   Arcs {count['arc']:,}   Texts {count['text']:,}   "
                    f"Fills {count['fill']:,}   Layers {layers}")]
        notes = []
        if drawing.skipped["hatch"]:
            notes.append(_t(f"決まった柄のハッチング {drawing.skipped['hatch']} 個は、柄を描きません。",
                            f"{drawing.skipped['hatch']} hatch(es) with an external pattern are not drawn."))
        if drawing.skipped["symbol"]:
            notes.append(_t(f"記号 {drawing.skipped['symbol']} 個は、位置の点だけを入れます。",
                            f"{drawing.skipped['symbol']} symbol(s) are imported as points."))
        if drawing.warning:
            notes.append(_t("読めない所があり、そこを飛ばして読み込みます。", "Some parts of the file could not be read."))
        info = QtWidgets.QLabel("<br>".join(lines + [f"<span style='color:#b34700;'>{n}</span>" for n in notes]))
        info.setWordWrap(True)
        layout.addWidget(info)

        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.ways = [(("all", self.main), _t(f"実寸（全体を {ratio(self.main)} として戻す。配置は崩れません）",
                                             f"Real size (everything as {ratio(self.main)}, keeps the layout)"))]
        if len(views) > 1:
            self.ways.append((("each", 0), _t("実寸（図ごとに、それぞれの縮尺を戻す）", "Real size (each view by its own scale)")))
        if self.main != 1.0:
            self.ways.append((("all", 1.0), _t("用紙の大きさのまま", "Paper size")))
        for number, p in enumerate(drawing.parts):
            if number and each[number]:
                self.ways.append((("part", number), _t(f"「{p.name}」だけを、図の中の座標のまま",
                                                       f"Only \"{p.name}\", in its own coordinates")))
        self.combo_way = QtWidgets.QComboBox()
        self.combo_way.addItems([w[1] for w in self.ways])
        form.addRow(_t("大きさ:", "Size:"), self.combo_way)
        self.combo_origin = QtWidgets.QComboBox()
        self.combo_origin.addItems([_t("自動（遠すぎるときだけ、図形の左下）", "Automatic (moved only if very far)"),
                                    _t("図面のまま", "As in the drawing"), _t("図形の左下", "Lower left of the figures"),
                                    _t("図形の中央", "Center of the figures")])
        form.addRow(_t("原点:", "Origin:"), self.combo_origin)

        self.chk_text = QtWidgets.QCheckBox(_t("文字も読み込む", "Import texts"))
        self.chk_text.setChecked(count["text"] <= MANY_TEXTS)
        self.chk_fill = QtWidgets.QCheckBox(_t("塗りつぶしも読み込む", "Import fills"))
        self.chk_fill.setChecked(True)
        self.chk_hidden = QtWidgets.QCheckBox(_t("非表示のレイヤも読み込む", "Import hidden layers"))
        for box in (self.chk_text, self.chk_fill, self.chk_hidden):
            layout.addWidget(box)
        note = QtWidgets.QLabel(_t(
            "レイヤごとに分けて入ります。寸法線は、線と文字として入ります。白い線は、見えるように黒くします。",
            "Figures are grouped by layer. Dimensions become lines and texts. White lines are shown in black."))
        note.setWordWrap(True)
        layout.addWidget(note)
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

    def figures(self):
        return placed(self.drawing, self.ways[self.combo_way.currentIndex()][0])

    def move(self, figures):
        way = self.combo_origin.currentIndex()
        x0, y0, x1, y1 = bounds(figures)
        if way == 1 or (way == 0 and max(abs(c) for c in (x0, y0, x1, y1)) < FAR):
            return 0.0, 0.0
        return ((x0 + x1) / 2, (y0 + y1) / 2) if way == 3 else (x0, y0)


# ---------------------------------------------------------------- コマンド
class Tool_ImportSXF:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "import_sxf.png").replace("\\", "/"),
            "MenuText": "SXF（電子納品）の図面を読み込む",
            "ToolTip": "公共工事の電子納品で使う図面（.sfc・.p21）を、レイヤごとに分けて実寸で読み込みます",
        }

    def Activated(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            None, _t("SXFの図面を選ぶ", "Choose an SXF drawing"), "", "SXF (*.sfc *.p21 *.sfz *.p2z)")
        if not path:
            return
        title = os.path.splitext(os.path.basename(path))[0]
        try:
            with open(path, "rb") as f:
                drawing = SxfFile.read(f.read())
            if not drawing.figures:
                QtWidgets.QMessageBox.information(None, _t("読み込めません", "Cannot import"), _t(
                    "この図面には、読み込める図形が入っていません。", "This drawing has no figures that can be imported."))
                return
            dlg = ImportSXFDialog(title, drawing, parent=FreeCADGui.getMainWindow())
            run = getattr(dlg, "exec", None) or dlg.exec_
            if run() != QtWidgets.QDialog.Accepted:
                return
            doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("SXF")
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("SXF（電子納品）の図面を読み込む", "Import an SXF Drawing"),
                          initial_text=_t("図形を作っています...", "Creating the figures..."))
                with undo_step(doc, "Import SXF"):
                    figures = dlg.figures()
                    _part, failed = load(doc, drawing, title, figures, dlg.move(figures), dlg.chk_text.isChecked(),
                                         dlg.chk_fill.isChecked(), dlg.chk_hidden.isChecked(),
                                         lambda done: bar.update(int(done * 90)))
                    doc.recompute()
                bar.update(100, _t("完了しました", "Done"))
        except SxfFile.SxfError as e:
            FreeCAD.Console.PrintError(f"ImportSXF: {e}\n")
            QtWidgets.QMessageBox.information(None, _t("読み込めません", "Cannot import"), _t(
                "SXFの図面（.sfc・.p21）ではないか、壊れています。", "This is not a valid SXF drawing (.sfc or .p21)."))
            return
        except Exception as e:
            FreeCAD.Console.PrintError(f"ImportSXF: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"読み込めませんでした。\n{e}", f"Could not import.\n{e}"))
            return
        if failed:
            FreeCAD.Console.PrintWarning(_t(f"長さがないなどの図形 {failed} 個は、読み込みませんでした。\n",
                                            f"{failed} empty figure(s) were skipped.\n"))
        view = FreeCADGui.activeView() if hasattr(FreeCADGui, "activeView") else None
        if view is not None and hasattr(view, "viewTop"):
            view.viewTop()
            FreeCADGui.SendMsgToActiveView("ViewFit")


FreeCADGui.addCommand("Ring_ImportSXF", Tool_ImportSXF())

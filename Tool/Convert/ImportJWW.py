# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ImportJWW.py
"""Jw_cad の図面（.jww）を、DXF にせずそのまま読み込む"""
import math
import os
from collections import Counter

import FreeCAD
import FreeCADGui
import Part

import Core.JwwFile as JwwFile
import Core.Progress as Progress
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtWidgets
from Core.Undo import undo_step

MANY_TEXTS = 1000
STYLES = {1: "Solid", 2: "Dotted", 3: "Dashed", 4: "Dashed", 5: "Dashdot", 6: "Dashdot", 7: "Dashdot", 8: "Dashdot",
          9: "Dotted", 16: "Dashdot", 17: "Dashdot", 18: "Dashed", 19: "Dashed"}
GUIDE_LINE = 9          # 補助線（印刷されない線）


def _t(ja, en):
    return en if get_language() == "English" else ja


def _name(number):
    return "0123456789ABCDEF"[number]


def layer_title(drawing, group, layer):
    names = [n for n in (drawing.group_names[group], drawing.layer_names[group][layer]) if n]
    return " ".join([f"{_name(group)}-{_name(layer)}"] + names)


# ---------------------------------------------------------------- 形にする
def make_edge(kind, v):
    if kind == "line":
        a, b = FreeCAD.Vector(v[0], v[1], 0), FreeCAD.Vector(v[2], v[3], 0)
        return None if (a - b).Length < 1e-7 else Part.LineSegment(a, b).toShape()
    x, y, big, small, turn, start, sweep = v
    if big < 1e-7 or abs(sweep) < 1e-9:
        return None
    full = sweep >= 2 * math.pi - 1e-9
    center = FreeCAD.Vector(x, y, 0)
    if small < big * 1e-6:                          # つぶれて線になった楕円
        p = JwwFile.arc_points(v)
        ends = min(p), max(p)
        return Part.LineSegment(FreeCAD.Vector(*ends[0], 0), FreeCAD.Vector(*ends[1], 0)).toShape()
    if big - small < big * 1e-9:
        curve = Part.Circle(center, FreeCAD.Vector(0, 0, 1), big)
        start += turn
        return curve.toShape() if full else Part.ArcOfCircle(curve, start, start + sweep).toShape()
    c, s = math.cos(turn), math.sin(turn)
    curve = Part.Ellipse(center + FreeCAD.Vector(big * c, big * s, 0),
                         center + FreeCAD.Vector(-small * s, small * c, 0), center)
    return curve.toShape() if full else Part.ArcOfEllipse(curve, start, start + sweep).toShape()


def make_face(loops):
    wires = [Part.makePolygon([FreeCAD.Vector(x, y, 0) for x, y in loop + loop[:1]]) for loop in loops]
    face = Part.Face(wires[0])
    for hole in wires[1:]:
        face = face.cut(Part.Face(hole))
    return face


def clean_text(text):
    """Jw_cad の特殊な書き方のうち、よく使う物だけ普通の文字に直す"""
    for code, plain in (("^u2", "²"), ("^u3", "³")):
        text = text.replace(code, plain)
    return text


def load(doc, drawing, title, scale, move, texts=True, fills=True, hidden=False, step=None):
    """図面を書類に入れる。move は原点の位置（実寸）。戻り値: (入れ物, 作れなかった図形の数)"""
    shapes, words, failed = {}, {}, 0
    for kind, style, v in JwwFile.flatten(drawing, scale):
        if drawing.hidden(style) and not hidden:
            continue
        place = (style.group, style.layer)
        if kind == "text":
            if texts:
                words.setdefault(place, []).append((style, v))
            continue
        color = drawing.color(style.pen)
        try:
            if kind == "fill":
                if not fills:
                    continue
                loops, own = v
                shape, key = make_face(loops), ("fill", own or color, 1)
            elif kind == "point":
                shape, key = Part.Vertex(v[0], v[1], 0), ("point", color, 1)
            else:
                shape, key = make_edge(kind, v), ("line", color, style.line)
        except Exception as e:
            FreeCAD.Console.PrintLog(f"ImportJWW: {kind}: {e}\n")
            shape = None
            key = None
        if shape is None:
            failed += 1
            continue
        shapes.setdefault(place, {}).setdefault(key, []).append(shape)

    part = doc.addObject("App::Part", "JWW")
    part.Label = title
    names = {"line": _t("線", "Lines"), "point": _t("点", "Points"), "fill": _t("塗りつぶし", "Fills")}
    places = sorted(set(shapes) | set(words))
    shift = FreeCAD.Vector(-move[0], -move[1], 0)
    for number, place in enumerate(places):
        layer = doc.addObject("App::DocumentObjectGroup", "Layer")
        layer.Label = layer_title(drawing, *place)
        part.addObject(layer)
        for (kind, color, line), items in shapes.get(place, {}).items():
            obj = doc.addObject("Part::Feature", "JWW_" + kind)
            obj.Label = names[kind] if line != GUIDE_LINE else _t("補助線", "Guide lines")
            obj.Shape = Part.makeCompound(items)
            obj.Placement = FreeCAD.Placement(shift, FreeCAD.Rotation())
            layer.addObject(obj)
            view = getattr(obj, "ViewObject", None)
            if view is None:
                continue
            tone = tuple(c / 255.0 for c in color)
            view.LineColor = view.PointColor = tone
            view.LineWidth, view.PointSize = 1.0, 4.0
            if kind == "fill":
                view.ShapeColor = tone
            elif kind == "line":
                view.DrawStyle = STYLES.get(line, "Solid")
                if line == GUIDE_LINE:              # 印刷されない線なので、最初は隠しておく
                    view.Visibility = False
        if words.get(place):
            _add_texts(doc, layer, words[place], shift, drawing)
        if step:
            step((number + 1) / len(places))
    return part, failed


def _add_texts(doc, layer, words, shift, drawing):
    import Draft
    group = doc.addObject("App::DocumentObjectGroup", "Texts")
    group.Label = _t("文字", "Texts")
    layer.addObject(group)
    for style, (x, y, turn, high, _wide, font, text) in words:
        place = FreeCAD.Placement(FreeCAD.Vector(x, y, 0) + shift, FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), turn))
        text = clean_text(text)
        obj = Draft.make_text([text], placement=place, screen=False, height=high)
        obj.Label = text[:40]
        group.addObject(obj)
        view = getattr(obj, "ViewObject", None)
        if view is None:
            continue
        for key, value in (("ScaleMultiplier", 1.0), ("FontSize", high),
                           ("FontName", "MS Gothic" if "ゴシック" in font else "MS Mincho" if "明朝" in font else font),
                           ("TextColor", tuple(c / 255.0 for c in drawing.color(style.pen)))):
            try:
                setattr(view, key, value)
            except Exception:                       # 版によって、ない項目がある
                pass


# ---------------------------------------------------------------- 画面
class ImportJWWDialog(TranslatedDialog):
    def __init__(self, title, drawing, parent=None):
        super(ImportJWWDialog, self).__init__(parent)
        self.drawing = drawing
        self.setWindowTitle(_t("Jw_cadの図面を読み込む", "Import a Jw_cad Drawing"))
        self.resize(500, 380)
        items = list(JwwFile.flatten(drawing, 1.0))
        count = Counter(kind for kind, _, _ in items)
        self.count = count
        used = {style.group for _, style, _ in items}
        self.scales = sorted({drawing.scales[g] for g in used} or {drawing.scales[drawing.write_group]})
        self.box = self._bounds(items)

        layout = QtWidgets.QVBoxLayout(self)
        paper = JwwFile.PAPERS.get(drawing.paper, ("?", 0, 0))[0]
        lines = [f"<b>{title}</b>".replace("&", "&amp;"),
                 _t(f"用紙: {paper}　縮尺: ", f"Paper: {paper}   Scale: ") + _t("、", ", ").join(self._ratio(s) for s in self.scales),
                 _t(f"線 {count['line']:,}　円・円弧 {count['arc']:,}　文字 {count['text']:,}　点 {count['point']:,}　塗りつぶし {count['fill']:,}",
                    f"Lines {count['line']:,}   Arcs {count['arc']:,}   Texts {count['text']:,}   "
                    f"Points {count['point']:,}   Fills {count['fill']:,}")]
        if drawing.warning:
            lines.append("<span style='color:#b34700;'>" + _t("途中に読めない所があり、そこまでを読み込みます。",
                                                              "Part of the file could not be read.") + "</span>")
        info = QtWidgets.QLabel("<br>".join(lines))
        info.setWordWrap(True)
        layout.addWidget(info)

        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.combo_scale = QtWidgets.QComboBox()
        self.ways = [(None, _t("実寸（図面の縮尺を戻す）", "Real size (undo the drawing scale)"))]
        if len(self.scales) > 1:
            self.ways[0] = (None, _t("実寸（図形ごとに、それぞれの縮尺を戻す）", "Real size (each group by its own scale)"))
            self.ways += [(s, _t(f"全部を {self._ratio(s)} として戻す（配置は崩れません）",
                                 f"Treat everything as {self._ratio(s)} (keeps the layout)")) for s in self.scales]
        self.ways.append((1.0, _t("用紙の大きさのまま", "Paper size")))
        self.combo_scale.addItems([w[1] for w in self.ways])
        form.addRow(_t("大きさ:", "Size:"), self.combo_scale)
        self.combo_origin = QtWidgets.QComboBox()
        self.combo_origin.addItems([_t("用紙の左下（DXFで渡したときと同じ）", "Lower left of the paper (same as DXF)"),
                                    _t("図形の左下", "Lower left of the figures"),
                                    _t("図形の中央", "Center of the figures")])
        form.addRow(_t("原点:", "Origin:"), self.combo_origin)

        self.chk_text = QtWidgets.QCheckBox(_t("文字も読み込む", "Import texts"))
        self.chk_text.setChecked(count["text"] <= MANY_TEXTS)
        self.chk_fill = QtWidgets.QCheckBox(_t("塗りつぶしも読み込む", "Import fills"))
        self.chk_fill.setChecked(True)
        self.chk_hidden = QtWidgets.QCheckBox(_t("非表示のレイヤも読み込む", "Import hidden layers"))
        for box in (self.chk_text, self.chk_fill, self.chk_hidden):
            layout.addWidget(box)
        note = _t("レイヤごとに分けて入ります。線は「線に沿って道路を作成」にも使えます。",
                  "Figures are grouped by layer. The lines can be used for \"Road Along a Line\".")
        if count["text"] > MANY_TEXTS:
            note += "<br>" + _t("文字が多いので、読み込むと時間がかかります。", "There are many texts; importing them takes time.")
        label = QtWidgets.QLabel(note)
        label.setWordWrap(True)
        layout.addWidget(label)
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

    @staticmethod
    def _ratio(scale):
        return f"1/{scale:g}" if scale >= 1 else f"{1 / scale:g}/1"

    @staticmethod
    def _bounds(items):
        xs, ys = [], []
        for kind, _, v in items:
            points = ([(v[0], v[1]), (v[2], v[3])] if kind == "line" else JwwFile.arc_points(v, 0.5) if kind == "arc"
                      else v[0][0] if kind == "fill" else [(v[0], v[1])])
            xs += [p[0] for p in points]
            ys += [p[1] for p in points]
        return (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 0, 0)

    def scale(self):
        return self.ways[self.combo_scale.currentIndex()][0]

    def move(self):
        way = self.combo_origin.currentIndex()
        if way == 0:
            return 0.0, 0.0
        x0, y0, x1, y1 = self._bounds(JwwFile.flatten(self.drawing, self.scale()))
        return (x0, y0) if way == 1 else ((x0 + x1) / 2, (y0 + y1) / 2)


# ---------------------------------------------------------------- コマンド
class Tool_ImportJWW:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "import_jww.png").replace("\\", "/"),
            "MenuText": "Jw_cadの図面を読み込む",
            "ToolTip": "Jw_cadの図面（.jww）を、DXFに変えずにそのまま実寸で読み込みます",
        }

    def Activated(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            None, _t("Jw_cadの図面を選ぶ", "Choose a Jw_cad drawing"), "", "Jw_cad (*.jww)")
        if not path:
            return
        title = os.path.splitext(os.path.basename(path))[0]
        try:
            with open(path, "rb") as f:
                drawing = JwwFile.read(f.read())
            dlg = ImportJWWDialog(title, drawing, parent=FreeCADGui.getMainWindow())
            if not dlg.count:
                QtWidgets.QMessageBox.information(None, _t("読み込めません", "Cannot import"), _t(
                    "この図面には、図形が入っていません。", "This drawing has no figures."))
                return
            run = getattr(dlg, "exec", None) or dlg.exec_
            if run() != QtWidgets.QDialog.Accepted:
                return
            doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("JWW")
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("Jw_cadの図面を読み込む", "Import a Jw_cad Drawing"),
                          initial_text=_t("図形を作っています...", "Creating the figures..."))
                with undo_step(doc, "Import JWW"):
                    _part, failed = load(doc, drawing, title, dlg.scale(), dlg.move(), dlg.chk_text.isChecked(),
                                         dlg.chk_fill.isChecked(), dlg.chk_hidden.isChecked(),
                                         lambda done: bar.update(int(done * 90)))
                    doc.recompute()
                bar.update(100, _t("完了しました", "Done"))
        except JwwFile.JwwError as e:
            FreeCAD.Console.PrintError(f"ImportJWW: {e}\n")
            QtWidgets.QMessageBox.information(None, _t("読み込めません", "Cannot import"), _t(
                "Jw_cadの図面（.jww）ではないか、壊れています。\n.jwc や .jws は、Jw_cadで開いて .jww で保存し直してください。",
                "This is not a valid .jww file.\nOpen .jwc or .jws files in Jw_cad and save them as .jww."))
            return
        except Exception as e:
            FreeCAD.Console.PrintError(f"ImportJWW: {e}\n")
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


FreeCADGui.addCommand("Ring_ImportJWW", Tool_ImportJWW())

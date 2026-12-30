# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/MakeKit.py
"""ものづくりの道具に共通の部品: 画面の土台・文字の立体・作成と取り消し"""
import math
import os

import FreeCAD
import FreeCADGui
import Part

import Core.Progress as Progress
from Core.Controller import TranslatedDialog, resolve_icon_path
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts
from Core.QtCompat import QtCore, QtGui, QtWidgets

NOTE = "#b34700"


def t(ja, en):
    return en if get_language() == "English" else ja


def memory():
    return FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/ClickFactory")


def icon(caller, name):
    return resolve_icon_path(caller, name)


# ---------------------------------------------------------------- 画面の土台
class KitDialog(TranslatedDialog):
    """左に入力、右に下絵と案内。値が変わるたびに status() と paint() を呼ぶ"""

    PICTURE = (400, 330)

    def __init__(self, title, parent=None):
        super(KitDialog, self).__init__(parent)
        self.setWindowTitle(title)
        self._ready, self._good = False, False
        columns = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QVBoxLayout()
        columns.addLayout(left, 3)
        self.form = QtWidgets.QFormLayout()
        left.addLayout(self.form)
        left.addStretch(1)
        right = QtWidgets.QVBoxLayout()
        columns.addLayout(right, 2)
        self.picture = QtWidgets.QLabel()
        self.picture.setFixedSize(*self.PICTURE)
        self.picture.setStyleSheet("background-color: white; border: 1px solid #aaaaaa;")
        right.addWidget(self.picture)
        self.lbl_status = QtWidgets.QLabel()
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setMaximumWidth(self.PICTURE[0])
        right.addWidget(self.lbl_status)
        right.addStretch(1)
        self.btn_make = QtWidgets.QPushButton(t("立体にする", "Create 3D model"))
        self.btn_make.setStyleSheet("background-color: #007ACC; color: white; font-weight: bold; padding: 10px;")
        self.btn_make.clicked.connect(self.accept)
        right.addWidget(self.btn_make)
        btn_close = QtWidgets.QPushButton(t("閉じる", "Close"))
        btn_close.clicked.connect(self.reject)
        right.addWidget(btn_close)

    # -------- 入力欄
    def spin(self, label, value, low, high, step=1.0, unit=" mm", decimals=1):
        box = QtWidgets.QDoubleSpinBox()
        box.setDecimals(decimals)
        box.setRange(low, high)
        box.setSingleStep(step)
        box.setValue(value)
        box.setSuffix(unit)
        box.valueChanged.connect(self.refresh)
        self.form.addRow(label, box)
        return box

    def whole(self, label, value, low, high, unit=""):
        box = QtWidgets.QSpinBox()
        box.setRange(low, high)
        box.setValue(value)
        box.setSuffix(unit)
        box.valueChanged.connect(self.refresh)
        self.form.addRow(label, box)
        return box

    def combo(self, label, items, current=0):
        box = QtWidgets.QComboBox()
        box.addItems(list(items))
        box.setCurrentIndex(current)
        box.currentIndexChanged.connect(self.refresh)
        self.form.addRow(label, box)
        return box

    def check(self, label, on=False):
        box = QtWidgets.QCheckBox(label)
        box.setChecked(on)
        box.toggled.connect(self.refresh)
        self.form.addRow(box)
        return box

    def line(self, label, hint="", value="", limit=40):
        box = QtWidgets.QLineEdit()
        box.setMaxLength(limit)
        box.setText(value)
        box.setPlaceholderText(hint)
        box.textChanged.connect(self.refresh)
        self.form.addRow(label, box)
        return box

    def heading(self, text):
        self.form.addRow(QtWidgets.QLabel(f"<b>{text}</b>"))

    def button(self, text, work):
        box = QtWidgets.QPushButton(text)
        box.clicked.connect(lambda *_: work())
        self.form.addRow(box)
        return box

    # -------- 道具ごとに書く所
    def status(self):
        """(案内の行の一覧, 注意の行の一覧, 作れるか)"""
        return [], [], True

    def paint(self, painter, width, height):
        """下絵を描く"""

    def start(self):
        self._ready = True
        self.refresh()

    def refresh(self, *_args):
        if not self._ready:
            return
        lines, notes, good = self.status()
        self.lbl_status.setText("<br>".join(list(lines) + [f"<span style='color:{NOTE};'>{n}</span>" for n in notes]))
        self._good = bool(good)
        self.btn_make.setEnabled(self._good)
        image = QtGui.QPixmap(*self.PICTURE)
        image.fill(QtGui.QColor(255, 255, 255))
        painter = QtGui.QPainter(image)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            self.paint(painter, *self.PICTURE)
        except Exception as e:                      # 下絵が描けなくても、作成はできるようにする
            FreeCAD.Console.PrintLog(f"MakeKit: {e}\n")
        finally:
            painter.end()
        self.picture.setPixmap(image)

    def accept(self):
        if self._good:                              # 作れない寸法のときは、Enter を押しても進まない
            super(KitDialog, self).accept()

    def run(self):
        call = getattr(self, "exec", None) or self.exec_
        return call() == QtWidgets.QDialog.Accepted


def fit(points, width, height, margin=18):
    """点が枠に収まるように、図面の座標から画面の座標への関数を作る。戻り値: (関数, 倍率)"""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    k = min((width - 2 * margin) / max(max(xs) - min(xs), 1e-6), (height - 2 * margin) / max(max(ys) - min(ys), 1e-6))
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return (lambda p: QtCore.QPointF(width / 2 + (p[0] - cx) * k, height / 2 - (p[1] - cy) * k)), k


def polygon(painter, place, points, fill=None, line=(40, 50, 65)):
    painter.setPen(QtGui.QPen(QtGui.QColor(*line)) if line else QtCore.Qt.NoPen)
    painter.setBrush(QtGui.QBrush(QtGui.QColor(*fill)) if fill else QtCore.Qt.NoBrush)
    painter.drawPolygon(QtGui.QPolygonF([place(p) for p in points]))


# ---------------------------------------------------------------- 形の部品
def vec(x, y, z=0.0):
    return FreeCAD.Vector(x, y, z)


def make_face(path):
    """輪郭から面を作る。path は [("line", 終わりの点), ("arc", 途中の点, 終わりの点), ...]、最初の1つは始まりの点"""
    edges, now = [], vec(*path[0][-1])
    for p in path[1:] + path[:1]:
        then = vec(*p[-1])
        if (then - now).Length < 1e-7:
            continue
        if p[0] == "arc":
            edges.append(Part.Arc(now, vec(*p[1]), then).toShape())
        else:
            edges.append(Part.makeLine(now, then))
        now = then
    return Part.Face(Part.Wire(edges))


def slab(x, y, wide, deep, thick, radius):
    """角の丸い板。左下が (x, y)、下の面が z=0"""
    r = min(radius, wide / 2 - 0.1, deep / 2 - 0.1)
    c = r * (1 - math.sqrt(0.5))
    x1, y1 = x + wide, y + deep
    path = [("line", (x + r, y)), ("line", (x1 - r, y)), ("arc", (x1 - c, y + c), (x1, y + r)), ("line", (x1, y1 - r)),
            ("arc", (x1 - c, y1 - c), (x1 - r, y1)), ("line", (x + r, y1)), ("arc", (x + c, y1 - c), (x, y1 - r)),
            ("line", (x, y + r)), ("arc", (x + c, y + c), (x + r, y))]
    return make_face(path).extrude(vec(0, 0, thick))


def stretch(x, y, z):
    """縦・横・高さを、別々の倍率で伸ばす変形（transformGeometry に渡す）"""
    m = FreeCAD.Matrix()
    m.scale(x, y, z)
    return m


def font_path():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "fonts", "M_PLUS_1p", "MPLUS1p-Bold.ttf")


def text_solids(text, wide, high, depth, size=None):
    """幅 wide・高さ high に収まる文字の立体の一覧。文字の中央が原点、厚みは z=0 から depth まで"""
    from Tool.TextStamp.Make3DText import Tool_Make3DText
    text = text.strip()
    if not text:
        return []
    faces, box = Tool_Make3DText()._build_multiline_text_faces(text, font_path(), 10.0, 1.2, 0)
    if not faces or box is None or box.XLength <= 0 or box.YLength <= 0:
        raise ValueError(t(f"「{text}」を立体の文字にできませんでした。", f"\"{text}\" could not be converted."))
    k = min(wide / box.XLength, high / box.YLength)
    if size:
        k = min(k, size / 10.0)
    grow = FreeCAD.Matrix()
    grow.scale(k, k, 1.0)
    return [face.transformGeometry(grow).extrude(vec(0, 0, depth)) for face in faces]


def check_shape(shape, label):
    """壊れた形を書類に入れないための検査"""
    if shape is None or shape.isNull() or not shape.Solids or shape.Volume <= 1e-6:
        raise ValueError(t(f"{label}の形を作れませんでした。寸法を少し変えてみてください。",
                           f"{label} could not be created. Try slightly different dimensions."))
    if not shape.isValid():
        FreeCAD.Console.PrintWarning(t(f"{label}: 形に小さな乱れがあります。\n", f"{label}: the shape has minor defects.\n"))
    return shape


def join(base, parts):
    """形を1つにまとめる。境目の線も消す"""
    parts = [p for p in parts if p is not None]
    if not parts:
        return base
    whole = base.multiFuse(parts)
    try:
        clean = whole.removeSplitter()
        if not clean.isNull() and clean.isValid() and abs(clean.Volume - whole.Volume) < 1e-3 * whole.Volume:
            return clean
    except Exception:
        pass
    return whole


def carve(base, tools, keep=0.0):
    """形から tools を引く。本体が消えるなど、体積がおかしければ1つずつ引き直す。keep は、必ず残るはずの体積の割合

    大きさ（BoundBox）では確かめない。曲面では、同じ形でも測り方で大きめに出ることがあり、正しい形を失敗と間違える
    """
    tools = [p for p in tools if p is not None]
    if not tools:
        return base
    whole = abs(base.Volume)
    least = max(whole - sum(abs(p.Volume) for p in tools), keep * whole, 0.0) - 1e-3 * whole

    def sound(shape):
        return shape is not None and not shape.isNull() and bool(shape.Solids) and max(least, 0.0) < shape.Volume <= whole * 1.001

    try:
        made = base.cut(tools)
        if sound(made):
            return made
    except Exception:
        pass
    made = base
    for tool in tools:
        made = made.cut(tool)
    if not sound(made):
        raise ValueError(t("穴あけの計算がうまくいきませんでした。寸法を少し変えてみてください。",
                           "Cutting the holes failed. Try slightly different dimensions."))
    return made


def soften(shape, edges, radius, chamfer=False):
    """角を丸める（chamfer なら斜めに落とす）。無理なときは、半径を小さくして試し、それでもだめなら元のまま"""
    if not edges or radius <= 0:
        return shape
    for k in (1.0, 0.7, 0.4):
        try:
            made = shape.makeChamfer(radius * k, edges) if chamfer else shape.makeFillet(radius * k, edges)
            if not made.isNull() and made.isValid() and made.Solids and 0 < made.Volume <= shape.Volume * 1.001:
                return made
        except Exception:
            continue
    return shape


# ---------------------------------------------------------------- 作成
def create(title, name, build):
    """build(進み具合を伝える関数) が返す [(名前, 表示名, 形, 色), ...] を書類に入れる。取り消しは1回で済む"""
    doc = FreeCAD.ActiveDocument or FreeCAD.newDocument(name)
    doc.openTransaction("Create" + name)
    begin_parts(doc)
    made = []
    try:
        with Progress.ProgressManager() as bar:
            bar.start(title=title, initial_text=t("形を計算しています...", "Calculating the shape..."))
            for part, label, shape, color in build(lambda done, text="": bar.update(int(done), text) if text else bar.update(int(done))):
                check_shape(shape, label)
                obj = doc.addObject("Part::Feature", part)
                obj.Label = label
                obj.Shape = shape
                view = getattr(obj, "ViewObject", None)
                if view is not None:
                    view.ShapeColor = color
                    view.DisplayMode = "Shaded"
                made.append(obj)
            bundle_parts(doc, title)
            doc.commitTransaction()
            doc.recompute()
            bar.update(100, t("完了しました", "Done"))
    except Exception as e:
        doc.abortTransaction()
        FreeCAD.Console.PrintError(f"{name}: {e}\n")
        QtWidgets.QMessageBox.critical(None, t("エラー", "Error"), t(f"作成できませんでした。\n{e}", f"Could not create it.\n{e}"))
        return None
    gui = FreeCADGui.ActiveDocument
    if gui is not None and hasattr(gui.ActiveView, "fitAll"):
        gui.ActiveView.viewIsometric()
        gui.ActiveView.fitAll()
    return made

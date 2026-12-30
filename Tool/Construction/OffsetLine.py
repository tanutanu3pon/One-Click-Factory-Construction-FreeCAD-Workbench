# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/OffsetLine.py
"""線の平行線（オフセット）を作る。90度の角・ヘアピン・両側に対応する"""
import math
import os

import FreeCAD
import FreeCADGui

import Core.OffsetPath as OffsetPath
from Core.Controller import TranslatedDialog
from Core.JwwFile import arc_points
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step
from Tool.Construction.JoinLine import Joiner, Source
from Tool.Convert.ImportDXF import make_wire

GAP = 0.01
MANY = 3000             # これより線の部品が多いと、計算に時間がかかる
RED, BLUE = (215, 30, 40), (30, 110, 215)


def _t(ja, en):
    return en if get_language() == "English" else ja


def _memory():
    return FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/ClickFactory")


class OffsetDialog(TranslatedDialog):
    def __init__(self, paths, parent=None):
        super(OffsetDialog, self).__init__(parent)
        self.paths, self.found, self.side = paths, [], 1.0
        self.opened = any(not p.closed for p in paths)
        self.setWindowTitle(_t("線をオフセットする", "Offset Lines"))
        self.resize(820, 480)
        memory = _memory()
        columns = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QVBoxLayout()
        columns.addLayout(left, 1)
        form = QtWidgets.QFormLayout()
        left.addLayout(form)
        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setDecimals(3)
        self.spin_size.setRange(0.001, 1000000.0)
        self.spin_size.setSuffix(" mm")
        self.spin_size.setValue(memory.GetFloat("OffsetSize", 25.0))
        form.addRow(_t("元の線からの寸法:", "Distance from the line:"), self.spin_size)
        self.chk_both = QtWidgets.QCheckBox(_t("両側にオフセットする", "Offset both sides"))
        self.chk_both.setStyleSheet("font-weight: bold;")
        self.chk_both.setChecked(memory.GetBool("OffsetBoth", False))
        left.addWidget(self.chk_both)
        self.btn_side = QtWidgets.QPushButton(_t("反対側にする", "Switch side"))
        self.btn_side.clicked.connect(self._flip)
        left.addWidget(self.btn_side)
        more = QtWidgets.QFormLayout()
        left.addLayout(more)
        self.combo_corner = QtWidgets.QComboBox()
        self.combo_corner.addItems([_t("角のまま（90度なら90度）", "Sharp"), _t("丸くする", "Round")])
        self.combo_corner.setCurrentIndex(min(max(memory.GetInt("OffsetCorner", 0), 0), 1))
        more.addRow(_t("外側の角:", "Outer corners:"), self.combo_corner)
        self.caps = ("open", "flat", "round")
        self.combo_cap = QtWidgets.QComboBox()
        self.combo_cap.addItems([_t("開いたまま（2本の線）", "Open (two lines)"), _t("まっすぐ閉じる（1周の輪）", "Flat (closed loop)"),
                                 _t("丸く閉じる（1周の輪）", "Round (closed loop)")])
        self.combo_cap.setCurrentIndex(min(max(memory.GetInt("OffsetCap", 0), 0), 2))
        more.addRow(_t("両端:", "Ends:"), self.combo_cap)
        self.spin_count = QtWidgets.QSpinBox()
        self.spin_count.setRange(1, 100)
        self.spin_count.setValue(1)
        more.addRow(_t("繰り返す本数:", "Repeat:"), self.spin_count)
        self.lbl_info = QtWidgets.QLabel()
        self.lbl_info.setWordWrap(True)
        left.addWidget(self.lbl_info)
        left.addStretch(1)
        self.btn_ok = QtWidgets.QPushButton(_t("この線を作る", "Create"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        left.addWidget(self.btn_ok)
        left.addWidget(btn_cancel)
        self.view = QtWidgets.QLabel()
        self.view.setMinimumSize(460, 420)
        columns.addWidget(self.view, 1)
        self.timer = QtCore.QTimer(self)            # 数を打っている間は、計算を待つ
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        for signal in (self.spin_size.valueChanged, self.spin_count.valueChanged):
            signal.connect(lambda *_: self.timer.start(150))
        for signal in (self.combo_corner.currentIndexChanged, self.combo_cap.currentIndexChanged, self.chk_both.toggled):
            signal.connect(self.refresh)
        self.refresh()

    def _flip(self, *_args):
        self.side = -self.side
        self.refresh()

    def remember(self):
        memory = _memory()
        memory.SetFloat("OffsetSize", self.spin_size.value())
        memory.SetBool("OffsetBoth", self.chk_both.isChecked())
        memory.SetInt("OffsetCorner", self.combo_corner.currentIndex())
        memory.SetInt("OffsetCap", self.combo_cap.currentIndex())

    def calculate(self):
        """戻り値: [(線, 輪になっているか), ...] と、作れなかった寸法の一覧"""
        size, both = self.spin_size.value(), self.chk_both.isChecked()
        corner = "round" if self.combo_corner.currentIndex() == 1 else "sharp"
        found, missing = [], []
        for n in range(1, self.spin_count.value() + 1):
            made = []
            for path in self.paths:
                made += OffsetPath.offset(path, self.side * size * n, both, corner, self.caps[self.combo_cap.currentIndex()])
            found += made
            if not made:
                missing.append(size * n)
        return found, missing

    def refresh(self, *_args):
        both = self.chk_both.isChecked()
        self.btn_side.setEnabled(not both)
        self.combo_cap.setEnabled(both and self.opened)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        notes = []
        try:
            self.found, missing = self.calculate()
        except Exception as e:
            FreeCAD.Console.PrintError(f"OffsetLine: {e}\n")
            self.found, missing = [], []
            notes.append(str(e))
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        size, count = self.spin_size.value(), self.spin_count.value()
        lines = []
        if both:
            lines.append(_t(f"<b>全体の幅: {size * 2 * count:,.6g} mm</b>（片側 {size * count:,.6g} mm ずつ）",
                            f"<b>Total width: {size * 2 * count:,.6g} mm</b> ({size * count:,.6g} mm each side)"))
        loops = sum(1 for _, closed in self.found if closed)
        lines.append(_t(f"できる線: {len(self.found):,} 本（輪になった線 {loops:,}、開いた線 {len(self.found) - loops:,}）",
                        f"Lines: {len(self.found):,} (closed {loops:,}, open {len(self.found) - loops:,})"))
        # 元の線が開いているとき、片側1本ずつになるのがふつう。それより多ければ、どこかで途切れている
        plain = not (both and self.combo_cap.currentIndex()) and all(not p.closed for p in self.paths)
        if missing:
            notes.append(_t(f"{missing[0]:,.6g} mm では、線どうしがぶつかって全部なくなります。寸法を小さくするか、反対側にしてください。",
                            f"At {missing[0]:,.6g} mm nothing is left because the lines collide. Use a smaller distance or the other side."))
        elif plain and len(self.found) != len(self.paths) * (2 if both else 1) * count or (
                plain and any(closed for _, closed in self.found)):
            notes.append(_t("せまい所では線どうしがぶつかるので、その部分は取り除いてあります。",
                            "Where the path is too narrow, the colliding parts were removed."))
        elif both and self.combo_cap.currentIndex() and loops < len(self.found):
            notes.append(_t("端の近くで線どうしがぶつかるので、閉じられない線があります。「丸く閉じる」なら閉じられます。",
                            "Some lines could not be closed because they collide near the ends. Try the round ends."))
        self.lbl_info.setText("<br>".join(lines + [f"<span style='color:#b34700;'>{x}</span>" for x in notes]))
        self.btn_ok.setEnabled(bool(self.found))
        self._draw()

    def _draw(self):
        def _run(kind, v):
            return arc_points(v, math.pi / 60) if kind == "arc" else [v[:2], v[2:]]

        old = [_run(kind, v) for path in self.paths for kind, v, _ in path.segments]
        new = [(closed, _run(kind, v)) for chain, closed in self.found for kind, v, _ in chain]
        points = [p for run in old for p in run] + [p for _, run in new for p in run]
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        w, h = 460, 420
        z = min((w - 30) / max(max(xs) - min(xs), 1e-9), (h - 30) / max(max(ys) - min(ys), 1e-9))
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2

        def _poly(run):
            return QtGui.QPolygonF([QtCore.QPointF(w / 2 + (p[0] - cx) * z, h / 2 - (p[1] - cy) * z) for p in run])

        image = QtGui.QPixmap(w, h)
        image.fill(QtGui.QColor(255, 255, 255))
        painter = QtGui.QPainter(image)
        try:
            painter.setPen(QtGui.QPen(QtGui.QColor(150, 155, 165)))
            for run in old:
                painter.drawPolyline(_poly(run))
            for closed, run in new:
                pen = QtGui.QPen(QtGui.QColor(*(BLUE if closed else RED)))
                pen.setWidth(2)
                painter.setPen(pen)
                painter.drawPolyline(_poly(run))
        finally:
            painter.end()
        self.view.setPixmap(image)


class Tool_OffsetLine:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "draft_offset.png").replace("\\", "/"),
            "MenuText": "線をオフセットする",
            "ToolTip": "線から指定の寸法だけ離れた平行線を、片側か両側に作ります。90度の角やヘアピンでも、線がぶつかりません",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        source = Source(doc) if doc and FreeCADGui.Selection.getSelection() else None
        if source is None or not source.edges:
            QtWidgets.QMessageBox.information(None, _t("線を選んでください", "Select lines"), _t(
                "オフセットしたい線を選んでから、もう一度押してください。\nCtrlキーを押しながらクリックすると、続けて選べます。",
                "Select the lines to offset, then run this tool again.\nHold Ctrl to select several lines."))
            return
        joiner = Joiner(source.edges)
        if not joiner.flat:
            QtWidgets.QMessageBox.information(None, _t("線の高さがそろっていません", "Lines at different heights"), _t(
                "オフセットできるのは、同じ高さで水平に描いた線です。", "Only horizontal lines at the same height can be offset."))
            return
        paths = [p for p in (OffsetPath.Path(chain, closed, GAP) for chain, closed in joiner.join(GAP)) if p.segments]
        if not paths or sum(len(p.segments) for p in paths) > MANY:
            QtWidgets.QMessageBox.information(None, _t("オフセットできません", "Cannot offset"), _t(
                "線が多すぎます。オフセットしたい線だけを選んでください。", "Too many lines. Select only the lines to offset."))
            return
        dlg = OffsetDialog(paths, parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        dlg.refresh()                               # 数を打ってすぐ押したときのため、もう一度計算する
        if not dlg.found:
            return
        dlg.remember()
        try:
            with undo_step(doc, "Offset lines"):
                made = add_lines(doc, source, dlg.found, joiner.height, dlg.spin_size.value())
                doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"OffsetLine: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"線を作れませんでした。\n{e}", f"Could not create the lines.\n{e}"))
            return
        FreeCADGui.Selection.clearSelection()
        for obj in made:
            FreeCADGui.Selection.addSelection(obj)


def add_lines(doc, source, found, height, size):
    first = doc.getObject(next(iter(source.uses)))
    home = next((p for p in getattr(first, "InList", []) if getattr(p, "TypeId", "") == "App::DocumentObjectGroup"), None)
    made = []
    for chain, closed in found:
        wire = make_wire(chain, closed)
        if wire is None:
            continue
        if height:
            wire.translate(FreeCAD.Vector(0, 0, height))
        obj = doc.addObject("Part::Feature", "OffsetLine")
        obj.Label = _t(f"オフセット線 {size:g}", f"Offset {size:g}")
        obj.Shape = wire
        if home is not None:
            home.addObject(obj)
        view = getattr(obj, "ViewObject", None)
        if view is not None:
            view.LineWidth, view.LineColor = 2.0, tuple(c / 255.0 for c in (BLUE if closed else RED))
        made.append(obj)
    return made


FreeCADGui.addCommand("Construction_OffsetLine", Tool_OffsetLine())

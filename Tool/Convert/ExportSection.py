# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ExportSection.py
"""指定した高さでモデルを水平に切り、切り口の線を DWG / DXF にする"""
import math
import os

import FreeCAD
import FreeCADGui
import numpy as np

import Core.DwgConverter as DwgConverter
import Core.DxfFile as DxfFile
import Core.LineWork as LineWork
import Core.Progress as Progress
import Core.Silhouette as Silhouette
from Core.Controller import TranslatedDialog
from Core.JwwFile import arc_points
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Tool.Convert.ExportJWW import collect_shapes, edge_figures
from Tool.Convert.ExportVR import _mesh_of, _place_of, file_name


def _t(ja, en):
    return en if get_language() == "English" else ja


# ---------------------------------------------------------------- 切る
def mesh_section(points, triangles, height):
    """三角形の集まりを、高さ height で切った線分 [(x0, y0, x1, y1), ...]"""
    corners = points[triangles]
    away = corners[:, :, 2] - height
    above = away > 0
    cut = above.any(axis=1) & ~above.all(axis=1)
    corners, away, above = corners[cut], away[cut], above[cut]
    if not len(corners):
        return []
    lone = np.where(above.sum(axis=1) == 1, above.argmax(axis=1), (~above).argmax(axis=1))      # 1つだけ反対側にある角
    n = np.arange(len(corners))
    ends = []
    for k in (1, 2):
        other = (lone + k) % 3
        a, b = corners[n, lone], corners[n, other]
        da, db = away[n, lone], away[n, other]
        # 隣の三角形と、同じ順番で計算すると、端がぴったり合う
        swap = (a[:, 0] > b[:, 0]) | ((a[:, 0] == b[:, 0]) & ((a[:, 1] > b[:, 1]) | ((a[:, 1] == b[:, 1]) & (a[:, 2] > b[:, 2]))))
        a, b = np.where(swap[:, None], b, a), np.where(swap[:, None], a, b)
        da, db = np.where(swap, db, da), np.where(swap, da, db)
        ends.append((a + (b - a) * (da / (da - db))[:, None])[:, :2])
    lines = np.concatenate(ends, axis=1)
    return [tuple(v) for v in lines[np.hypot(lines[:, 0] - lines[:, 2], lines[:, 1] - lines[:, 3]) > 1e-9].tolist()]


class Source:
    def __init__(self, objects):
        self.solids, self.wires, self.meshes = [], [], []
        low, high, size = math.inf, -math.inf, 1e-3
        for obj in objects:
            if getattr(obj, "Mesh", None) is not None:
                mesh, place = _mesh_of(obj)
                nodes, facets = mesh.Topology
                points = np.array([tuple(place.multVec(p)) for p in nodes], dtype=float).reshape(-1, 3)
                if not len(points):
                    continue
                self.meshes.append((points, np.array(facets, dtype=np.int64).reshape(-1, 3)))
                a, b = float(points[:, 2].min()), float(points[:, 2].max())
                size = max(size, float(np.linalg.norm(np.ptp(points, axis=0))))
            else:
                shape = obj.Shape.copy()
                shape.Placement = _place_of(obj)
                box = shape.BoundBox
                a, b = box.ZMin, box.ZMax
                size = max(size, box.DiagonalLength)
                if shape.Faces:
                    levels = [f.BoundBox.ZMin for f in shape.Faces if f.BoundBox.ZLength < 1e-6]
                    self.solids.append((shape, levels, a, b))
                else:
                    self.wires.append(shape)
            low, high = min(low, a), max(high, b)
        self.size = size
        self.low, self.high = (low, high) if low <= high else (0.0, 0.0)

    def empty(self):
        return not (self.solids or self.wires or self.meshes)

    def cut(self, height):
        """切り口の図形 [(種類, 中身), ...]"""
        gap, out = self.size / 20000.0, []
        tiny = max(1e-5, self.size * 1e-7)
        for shape, levels, low, high in self.solids:
            if height < low - 1e-6 or height > high + 1e-6:
                continue
            level = height
            if any(abs(z - height) < tiny for z in levels):     # 面とぴったり同じ高さでは、すぐ内側を切る
                level = height + tiny if height - low < 2 * tiny else height - tiny
            try:
                edges = [e for w in shape.slice(FreeCAD.Vector(0, 0, 1), level) for e in w.Edges]
            except Exception as e:
                FreeCAD.Console.PrintLog(f"ExportSection: {e}\n")
                nodes, facets = shape.tessellate(gap)
                points = np.array([tuple(p) for p in nodes], dtype=float).reshape(-1, 3)
                out += self._triangles(points, np.array(facets, dtype=np.int64).reshape(-1, 3), level)
                continue
            for edge in edges:
                out += edge_figures(edge, gap)
        for points, triangles in self.meshes:
            level = height
            if (np.abs(points[:, 2] - height) < tiny).any():
                level = height + tiny if height - points[:, 2].min() < 2 * tiny else height - tiny
            out += self._triangles(points, triangles, level)
        for shape in self.wires:                    # 線だけの物は、その高さに寝ている線を使う
            for edge in shape.Edges:
                box = edge.BoundBox
                if abs(box.ZMin - height) < 1e-3 and abs(box.ZMax - height) < 1e-3:
                    out += edge_figures(edge, gap)
        return LineWork.drop_copies(out)[0]

    def _triangles(self, points, triangles, level):
        lines = [("line", v) for v in mesh_section(points, triangles, level)]
        out = []
        for chain, closed in LineWork.join(lines, max(self.size * 1e-9, 1e-7)):
            parts = [(v[2:] + v[:2]) if back else v for _, v, back in chain]
            line = [parts[0][:2]] + [v[2:] for v in parts]
            if closed:
                line[-1] = line[0]
            line = [tuple(p) for p in Silhouette.simplify(np.array(line, dtype=float), self.size * 1e-6).tolist()]
            if len(line) > 1:
                out.append(("curve", line) if len(line) > 2 else ("line", line[0] + line[1]))
        return out


# ---------------------------------------------------------------- 書く
def _flat_arc(v):
    return v[2] - v[3] > v[2] * 1e-9                # 楕円


def write_figures(writer, figures, k, connect, gap):
    """図形を k 倍して書く。connect なら、つながる線を1本のポリラインにする"""
    ready = []
    for kind, v in figures:                         # 楕円は、短い線をつないで描く
        ready.append(("curve", arc_points(v, math.pi / 90)) if kind == "arc" and _flat_arc(v) else (kind, v))
    chains = LineWork.join(ready, gap) if connect else [([(kind, v, False)], LineWork.ends(kind, v) is None) for kind, v in ready]
    for chain, closed in chains:
        if len(chain) == 1 and chain[0][0] != "curve":
            kind, v, _ = chain[0]
            if kind == "line":
                writer.line(*(c * k for c in v))
            else:
                writer.arc(v[0] * k, v[1] * k, v[2] * k, v[4] + v[5], v[6])
            continue
        points, last = [], None
        for kind, v, back in chain:
            if kind == "line":
                run = [(v[0], v[1], 0.0), (v[2], v[3], 0.0)]
            elif kind == "arc":                     # ふくらみは半円まで。それより長い円弧は、2つに分ける
                n = 2 if v[6] > math.pi else 1
                run = [LineWork.arc_at(v, v[5] + v[6] * i / n) + (math.tan(v[6] / n / 4) if i < n else 0.0,) for i in range(n + 1)]
            else:
                run = [tuple(p) + (0.0,) for p in v]
            if back:
                run = [(p[0], p[1], -run[i - 1][2] if i else 0.0) for i, p in enumerate(run)][::-1]
            points += run[:-1]
            last = run[-1]
        if not closed:
            points.append(last)
        if not connect and all(p[2] == 0.0 for p in points):    # バラバラのとき
            spots = points + points[:1] if closed else points
            for a, b in zip(spots, spots[1:]):
                writer.line(a[0] * k, a[1] * k, b[0] * k, b[1] * k)
            continue
        writer.polyline([(x * k, y * k, b) for x, y, b in points], closed)


def save(path, figures, way, k, connect, gap):
    """way: "new" / "old"（R12）/ "dwg"。戻り値: 図形の数"""
    writer = DxfFile.Writer(way == "old", 6 if k == 0.001 else 4)
    write_figures(writer, figures, k, connect, gap)
    data = writer.write()
    if way == "dwg":
        DwgConverter.from_dxf(data, path)
    else:
        with open(path, "wb") as f:
            f.write(data)
    return writer.count


# ---------------------------------------------------------------- 画面
class ExportSectionDialog(TranslatedDialog):
    STEPS = 1000

    def __init__(self, source, parent=None):
        super(ExportSectionDialog, self).__init__(parent)
        self.source, self.figures = source, []
        self.setWindowTitle(_t("指定した高さの線を書き出す", "Export the Lines at a Height"))
        self.resize(820, 480)
        columns = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QVBoxLayout()
        columns.addLayout(left, 1)
        form = QtWidgets.QFormLayout()
        left.addLayout(form)
        self.spin = QtWidgets.QDoubleSpinBox()
        self.spin.setDecimals(3)
        self.spin.setRange(min(source.low, 0.0) - 1.0, max(source.high, 0.0) + 1.0)
        self.spin.setSuffix(" mm")
        self.spin.setValue((source.low + source.high) / 2)
        form.addRow(_t("高さ（Z）:", "Height (Z):"), self.spin)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.setRange(0, self.STEPS)
        self.slider.setValue(self.STEPS // 2)
        form.addRow(_t(f"{source.low:g} ～ {source.high:g}", f"{source.low:g} to {source.high:g}"), self.slider)
        self.ways = ("new", "dwg", "old")
        self.combo_way = QtWidgets.QComboBox()
        self.combo_way.addItems([_t("DXF（AutoCADなど、多くのCAD）", "DXF (AutoCAD and most CAD)"),
                                 "DWG", _t("DXF（古いCAD・Jw_cad向け、R12）", "DXF (older CAD, R12)")])
        form.addRow(_t("形式:", "Format:"), self.combo_way)
        self.combo_unit = QtWidgets.QComboBox()
        self.combo_unit.addItems([_t("mm（寸法のまま）", "mm (as is)"), _t("m（1000分の1にする）", "m (divide by 1000)")])
        form.addRow(_t("図面の単位:", "Drawing unit:"), self.combo_unit)
        self.chk_join = QtWidgets.QCheckBox(_t("線をつなげて、1本のポリラインにする", "Join the lines into polylines"))
        self.chk_join.setChecked(True)
        left.addWidget(self.chk_join)
        self.lbl_info = QtWidgets.QLabel()
        self.lbl_info.setWordWrap(True)
        left.addWidget(self.lbl_info)
        left.addStretch(1)
        self.btn_ok = QtWidgets.QPushButton(_t("保存先を選んで書き出す", "Choose a file and export"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        left.addWidget(self.btn_ok)
        left.addWidget(btn_cancel)
        self.view = QtWidgets.QLabel()
        self.view.setMinimumSize(460, 400)
        columns.addWidget(self.view, 1)
        self.timer = QtCore.QTimer(self)            # つまみを動かしている間は、計算を待つ
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        self.spin.valueChanged.connect(self._typed)
        self.slider.valueChanged.connect(self._slid)
        self.refresh()

    def _typed(self, value):
        wide = self.source.high - self.source.low
        self.slider.blockSignals(True)
        self.slider.setValue(int(round((value - self.source.low) / wide * self.STEPS)) if wide > 0 else 0)
        self.slider.blockSignals(False)
        self.timer.start(150)

    def _slid(self, value):
        self.spin.setValue(self.source.low + (self.source.high - self.source.low) * value / self.STEPS)

    def way(self):
        return self.ways[self.combo_way.currentIndex()]

    def unit(self):
        return 0.001 if self.combo_unit.currentIndex() == 1 else 1.0

    def refresh(self, *_args):
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        note = ""
        try:
            self.figures = self.source.cut(self.spin.value())
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportSection: {e}\n")
            self.figures, note = [], str(e)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.btn_ok.setEnabled(bool(self.figures))
        runs = [arc_points(v) if kind == "arc" else [v[:2], v[2:]] if kind == "line" else v for kind, v in self.figures]
        if runs:
            xs, ys = [p[0] for r in runs for p in r], [p[1] for r in runs for p in r]
            box = min(xs), min(ys), max(xs), max(ys)
            self.lbl_info.setText(_t(f"線の数: {len(runs):,}<br>大きさ: {box[2] - box[0]:,.1f} × {box[3] - box[1]:,.1f} mm",
                                     f"Lines: {len(runs):,}<br>Size: {box[2] - box[0]:,.1f} x {box[3] - box[1]:,.1f} mm"))
        else:
            box = (0, 0, 1, 1)
            self.lbl_info.setText("<span style='color:#b34700;'>" + (note or _t(
                "この高さには、モデルがありません。", "There is nothing at this height.")) + "</span>")
        w, h = 460, 400
        z = min((w - 30) / max(box[2] - box[0], 1e-9), (h - 30) / max(box[3] - box[1], 1e-9))
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        image = QtGui.QPixmap(w, h)
        image.fill(QtGui.QColor(255, 255, 255))
        painter = QtGui.QPainter(image)
        try:
            painter.setPen(QtGui.QPen(QtGui.QColor(20, 30, 45)))
            for run in runs:
                painter.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(w / 2 + (p[0] - cx) * z, h / 2 - (p[1] - cy) * z)
                                                      for p in run]))
        finally:
            painter.end()
        self.view.setPixmap(image)


# ---------------------------------------------------------------- コマンド
class Tool_ExportSection:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "export_section.png").replace("\\", "/"),
            "MenuText": "指定した高さの線をDWG・DXFに書き出す",
            "ToolTip": "モデルを指定した高さで水平に切り、切り口の線をDWGかDXFの図面にします",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        chosen = FreeCADGui.Selection.getSelection() if doc else []
        if doc and not chosen:                      # 何も選んでいなければ、見えている物すべて
            chosen = [o for o in doc.Objects if getattr(getattr(o, "ViewObject", None), "Visibility", False)
                      and not any(getattr(p, "TypeId", "").startswith("PartDesign::Body") for p in getattr(o, "InList", []))]
        source = Source(collect_shapes(chosen))
        if source.empty():
            QtWidgets.QMessageBox.information(None, _t("モデルがありません", "No model"), _t(
                "書き出したい物を選ぶか、画面に表示してから、もう一度押してください。",
                "Select or show what you want to export, then run this tool again."))
            return
        main = FreeCADGui.getMainWindow()
        dlg = ExportSectionDialog(source, parent=main)
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        dlg.refresh()                               # 数を打ってすぐ押したときのため、もう一度切る
        if not dlg.figures:
            return
        way = dlg.way()
        if way == "dwg" and not DwgConverter.prepare(main, True):
            return
        end = ".dwg" if way == "dwg" else ".dxf"
        title = (chosen[0].Label if len(chosen) == 1 else doc.Label) + f"_Z{dlg.spin.value():g}"
        start = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~")
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            None, _t("保存するファイル", "Save as"), os.path.join(start, file_name(title) + end), f"{end[1:].upper()} (*{end})")
        if not path:
            return
        if not path.lower().endswith(end):
            path += end
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("指定した高さの線を書き出す", "Export the Lines at a Height"),
                          initial_text=_t("書き出しています...", "Exporting..."))
                count = save(path, dlg.figures, way, dlg.unit(), dlg.chk_join.isChecked(), max(source.size * 1e-7, 1e-6))
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportSection: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"書き出せませんでした。\n{e}", f"Could not export.\n{e}"))
            return
        QtWidgets.QMessageBox.information(None, _t("書き出しました", "Exported"), _t(
            f"{path}\n\n高さ {dlg.spin.value():g} mm　図形 {count:,} 個", f"{path}\n\nHeight {dlg.spin.value():g} mm   {count:,} figure(s)"))


FreeCADGui.addCommand("Ring_ExportSection", Tool_ExportSection())

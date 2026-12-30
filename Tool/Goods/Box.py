# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Box.py
import os
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class BoxDimensionDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BoxDimensionDialog, self).__init__(parent)
        self.setWindowTitle("箱の設計 - ステップ 1/3")
        self.resize(330, 230)
        layout = QtWidgets.QFormLayout(self)

        self.input_w = self._create_spin(100.0)
        self.input_l = self._create_spin(150.0)
        self.input_h = self._create_spin(50.0)
        self.input_t = self._create_spin(3.0, 1.0, 20.0)
        self.input_tol = self._create_spin(0.25, 0.0, 5.0)

        layout.addRow("隙間の横幅 (X):", self.input_w)
        layout.addRow("隙間の奥行 (Y):", self.input_l)
        layout.addRow("隙間の高さ (Z):", self.input_h)
        layout.addRow("壁の厚み:", self.input_t)
        layout.addRow("クリアランス:", self.input_tol)

        self.input_w.valueChanged.connect(self._sync_limits)
        self.input_l.valueChanged.connect(self._sync_limits)
        self.input_h.valueChanged.connect(self._sync_limits)
        self.input_tol.valueChanged.connect(self._sync_limits)
        self._sync_limits()

        self.btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        self.btn_box.accepted.connect(self.validate_and_accept)
        self.btn_box.rejected.connect(self.reject)
        layout.addRow(self.btn_box)

    def _create_spin(self, val, min_v=5.0, max_v=1000.0):
        sb = QtWidgets.QDoubleSpinBox()
        sb.setRange(min_v, max_v)
        sb.setValue(val)
        sb.setSuffix(" mm")
        return sb

    def _sync_limits(self, *args):
        min_side = min(self.input_w.value(), self.input_l.value())
        max_tol = max(0.0, (min_side - 4.0) / 2.0)
        self.input_tol.setMaximum(max_tol)
        if self.input_tol.value() > max_tol:
            self.input_tol.setValue(max_tol)

        outer_w = self.input_w.value() - self.input_tol.value() * 2.0
        outer_l = self.input_l.value() - self.input_tol.value() * 2.0
        outer_h = self.input_h.value() - self.input_tol.value()
        max_wall = max(1.0, min(20.0, (min(outer_w, outer_l) - 2.0) / 2.0, outer_h - 1.0))
        self.input_t.setMaximum(max_wall)
        if self.input_t.value() > max_wall:
            self.input_t.setValue(max_wall)

    def validate_and_accept(self):
        lang = get_language()
        gap_w, gap_l, gap_h, wall_t, tol = self.get_values()

        outer_w = gap_w - (tol * 2.0)
        outer_l = gap_l - (tol * 2.0)
        outer_h = gap_h - tol

        if outer_w <= 2.0 or outer_l <= 2.0 or outer_h <= 1.0:
            title = "Input Error" if lang == "English" else "入力エラー"
            msg = (
                "Clearance is too large for the specified gap dimensions."
                if lang == "English"
                else "クリアランスが大きすぎるため、箱の外寸を確保できません。"
            )
            QtWidgets.QMessageBox.warning(self, title, msg)
            return

        inner_w = outer_w - (wall_t * 2.0)
        inner_l = outer_l - (wall_t * 2.0)
        inner_h = outer_h - wall_t

        if inner_w <= 0.5 or inner_l <= 0.5 or inner_h <= 0.5:
            title = "Input Error" if lang == "English" else "入力エラー"
            msg = (
                "Wall thickness is too large for the box dimensions (no interior space remains)."
                if lang == "English"
                else "壁の厚みが大きすぎるため、箱の内側（くり抜き空間）を確保できません。"
            )
            QtWidgets.QMessageBox.warning(self, title, msg)
            return

        self.accept()

    def get_values(self):
        return (
            self.input_w.value(),
            self.input_l.value(),
            self.input_h.value(),
            self.input_t.value(),
            self.input_tol.value(),
        )


class BoxEdgeDialog(TranslatedDialog):
    def __init__(self, max_edge_size=10.0, parent=None):
        super(BoxEdgeDialog, self).__init__(parent)
        self.setWindowTitle("角の処理 - ステップ 2/3")
        layout = QtWidgets.QVBoxLayout(self)

        self.radio_none = QtWidgets.QRadioButton("加工なし")
        self.radio_fillet = QtWidgets.QRadioButton("フィレット (丸める)")
        self.radio_chamfer = QtWidgets.QRadioButton("面取り (斜め)")
        self.radio_none.setChecked(True)

        layout.addWidget(self.radio_none)
        layout.addWidget(self.radio_fillet)
        layout.addWidget(self.radio_chamfer)

        self.input_size = QtWidgets.QDoubleSpinBox()
        safe_max = max(0.2, min(10.0, float(max_edge_size)))
        self.input_size.setRange(0.1, safe_max)
        self.input_size.setValue(min(2.0, safe_max))
        self.input_size.setSuffix(" mm")
        self.input_size.setEnabled(False)
        layout.addWidget(QtWidgets.QLabel("加工サイズ:"))
        layout.addWidget(self.input_size)

        self.radio_none.toggled.connect(lambda: self.input_size.setEnabled(False))
        self.radio_fillet.toggled.connect(lambda: self.input_size.setEnabled(True))
        self.radio_chamfer.toggled.connect(lambda: self.input_size.setEnabled(True))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def get_values(self):
        t = (
            "Fillet" if self.radio_fillet.isChecked()
            else "Chamfer" if self.radio_chamfer.isChecked()
            else "None"
        )
        return t, self.input_size.value()


class BoxLidDialog(TranslatedDialog):
    def __init__(self, max_inner_h=10.0, parent=None):
        super(BoxLidDialog, self).__init__(parent)
        self.setWindowTitle("ふたの作成 - ステップ 3/3")
        layout = QtWidgets.QVBoxLayout(self)

        self.check_lid = QtWidgets.QCheckBox("落ちないふたを作成する")
        self.check_lid.setChecked(False)
        layout.addWidget(self.check_lid)

        self.group_lid = QtWidgets.QGroupBox("ふたの詳細設定")
        self.group_lid.setEnabled(False)
        group_layout = QtWidgets.QFormLayout(self.group_lid)

        self.input_lid_t = QtWidgets.QDoubleSpinBox()
        safe_max = max(1.0, min(10.0, float(max_inner_h)))
        self.input_lid_t.setRange(1.0, safe_max)
        self.input_lid_t.setValue(min(2.0, safe_max))
        self.input_lid_t.setSuffix(" mm")
        group_layout.addRow("ふたの板厚:", self.input_lid_t)
        layout.addWidget(self.group_lid)

        self.check_lid.toggled.connect(self.group_lid.setEnabled)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def get_values(self):
        return self.check_lid.isChecked(), self.input_lid_t.value()


class Tool_MakeBox:
    def GetResources(self):
        icon_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "icons", "box.png"
        ).replace('\\', '/')
        return {
            'Pixmap': icon_path,
            'MenuText': "隙間にはまる箱作成",
            'ToolTip': "落ちないストッパー付きの箱とふたを生成します"
        }

    def Activated(self):
        lang = get_language()
        parent = FreeCADGui.getMainWindow()

        d1 = BoxDimensionDialog(parent)
        if _exec_dialog(d1) != QtWidgets.QDialog.Accepted:
            return
        gap_w, gap_l, gap_h, wall_t, tolerance = d1.get_values()

        outer_w = gap_w - (tolerance * 2.0)
        outer_l = gap_l - (tolerance * 2.0)
        outer_h = gap_h - tolerance
        inner_h = outer_h - wall_t

        max_edge = max(0.1, min(wall_t * 0.45, outer_h * 0.45, outer_w * 0.25, outer_l * 0.25))
        d2 = BoxEdgeDialog(max_edge_size=max_edge, parent=parent)
        if _exec_dialog(d2) != QtWidgets.QDialog.Accepted:
            return
        edge_type, edge_size = d2.get_values()

        d3 = BoxLidDialog(max_inner_h=inner_h, parent=parent)
        if _exec_dialog(d3) != QtWidgets.QDialog.Accepted:
            return
        lid_needed, lid_t = d3.get_values()

        self.create_perfect_fit_box(
            gap_w, gap_l, gap_h, wall_t, tolerance,
            edge_type, edge_size, lid_needed, lid_t, lang
        )

    def create_perfect_fit_box(
        self, gap_w, gap_l, gap_h, wall_t, tolerance,
        edge_type, edge_size, lid_needed, lid_t, lang="日本語"
    ):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("BoxDesign")
        doc.openTransaction("CreatePerfectFitBox")
        begin_parts(doc)

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("箱モデル生成", lang),
                    initial_text=translate_text("基本形状の作成中...", lang)
                )

                # 直接呼び出し時の安全ガード（負寸法・自己交差による OCCError を防止）
                max_tol = max(0.0, (min(gap_w, gap_l) - 2.0) / 2.0)
                tol = max(0.0, min(float(tolerance), max_tol))

                outer_w = max(2.0, gap_w - (tol * 2.0))
                outer_l = max(2.0, gap_l - (tol * 2.0))
                outer_h = max(1.0, gap_h - tol)
                # ふたの板厚も含めて隙間に収まるよう、そのぶん箱を低くする
                safe_lid_t = 0.0
                if lid_needed:
                    safe_lid_t = max(0.5, min(float(lid_t), outer_h * 0.4))
                    outer_h -= safe_lid_t

                max_wall_xy = max(0.2, (min(outer_w, outer_l) - 0.6) / 2.0)
                max_wall_z = max(0.2, outer_h - 0.5)
                wt = max(0.2, min(float(wall_t), max_wall_xy, max_wall_z))

                inner_w = max(0.2, outer_w - (wt * 2.0))
                inner_l = max(0.2, outer_l - (wt * 2.0))
                inner_h = max(0.2, outer_h - wt)

                outer_box = Part.makeBox(outer_w, outer_l, outer_h)
                bar.update(40, translate_text("中をくり抜き中...", lang))
                inner_box = Part.makeBox(inner_w, inner_l, inner_h)
                inner_box.translate(FreeCAD.Vector(wt, wt, wt))
                box_shape = outer_box.cut(inner_box)

                if edge_type != "None":
                    edge_msg = (
                        f"Processing the edges ({edge_type})..."
                        if lang == "English"
                        else f"{edge_type} 加工中..."
                    )
                    bar.update(60, edge_msg)
                    safe_edge = min(
                        float(edge_size),
                        wt * 0.45,
                        outer_h * 0.45,
                        inner_w * 0.25,
                        inner_l * 0.25
                    )
                    if safe_edge >= 0.05:
                        edges = [
                            e for e in box_shape.Edges
                            if abs(e.BoundBox.ZMin) < 0.001 and abs(e.BoundBox.ZMax) < 0.001
                        ]
                        if edges:
                            try:
                                box_shape = (
                                    box_shape.makeFillet(safe_edge, edges)
                                    if edge_type == "Fillet"
                                    else box_shape.makeChamfer(safe_edge, edges)
                                )
                            except Exception:
                                pass

                obj_box = doc.addObject("Part::Feature", "PerfectBox")
                obj_box.Shape = box_shape.removeSplitter()
                obj_box.ViewObject.ShapeColor = (0.8, 0.8, 0.8)

                if lid_needed:
                    bar.update(85, translate_text("ストッパー付きのふたを計算・生成中...", lang))
                    lid_top = Part.makeBox(outer_w, outer_l, safe_lid_t)

                    lid_clearance = min(0.15, max(0.0, min(inner_w, inner_l) * 0.05))
                    plug_w = max(0.2, inner_w - (lid_clearance * 2.0))
                    plug_l = max(0.2, inner_l - (lid_clearance * 2.0))
                    plug_h = max(0.2, min(wt, inner_h * 0.85))

                    lid_plug = Part.makeBox(plug_w, plug_l, plug_h)
                    lid_plug.translate(
                        FreeCAD.Vector(wt + lid_clearance, wt + lid_clearance, -plug_h)
                    )
                    full_lid_shape = lid_top.fuse(lid_plug)
                    full_lid_shape.translate(FreeCAD.Vector(0, 0, outer_h + 15.0))

                    obj_lid = doc.addObject("Part::Feature", "PerfectBox_Lid")
                    obj_lid.Shape = full_lid_shape.removeSplitter()
                    obj_lid.ViewObject.ShapeColor = (0.2, 0.6, 0.8)

                bundle_parts(doc, "隙間にはまる箱")
                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Box creation error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"An error occurred during creation:\n{str(e)}"
                if lang == "English"
                else f"生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Ring_Box', Tool_MakeBox())
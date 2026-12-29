# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Measure/ImportScanSolid.py
import os
import FreeCAD
import FreeCADGui
import Mesh
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language


def _exec_dialog(dlg):
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _is_valid_solid(shape):
    if shape is None or shape.isNull():
        return False
    solids = getattr(shape, "Solids", None) or []
    return len(solids) > 0 and sum(max(0.0, abs(s.Volume)) for s in solids) > 1e-4


def _ensure_positive_solid(shape):
    if shape is None or shape.isNull():
        return shape
    try:
        if shape.Volume < 0.0:
            shape = shape.copy()
            shape.reverse()
    except Exception:
        pass
    return shape


class ScanImportDialog(TranslatedDialog):
    """3Dスキャン取り込み＆立体化ダイアログ"""
    def __init__(self, parent=None):
        super(ScanImportDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Import 3D Scan to Solid" if is_en else "3Dスキャンの取り込み・立体化")
        self.resize(520, 440)

        layout = QtWidgets.QFormLayout(self)

        # ファイル選択
        file_row = QtWidgets.QHBoxLayout()
        self.edit_path = QtWidgets.QLineEdit()
        self.edit_path.setPlaceholderText(
            "Select OBJ / PLY / STL file..." if is_en else "OBJ / PLY / STL ファイルを選択..."
        )
        btn_browse = QtWidgets.QPushButton("Browse..." if is_en else "参照...")
        btn_browse.clicked.connect(self._on_browse)
        file_row.addWidget(self.edit_path)
        file_row.addWidget(btn_browse)

        # 入力単位（m→mm補正など）
        self.combo_unit = QtWidgets.QComboBox()
        self.combo_unit.addItems([
            "自動判定 (極小なら m→mm 補正)",
            "mm (そのまま)",
            "cm (×10)",
            "m (×1000)"
        ])

        # 全体サイズ指定（最大寸法 mm）
        self.chk_scale_max = QtWidgets.QCheckBox(
            "Scale max dimension to target size (mm)"
            if is_en
            else "全体サイズを指定寸法（最大辺 mm）に合わせる"
        )
        self.chk_scale_max.setChecked(True)

        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(10.0, 2000.0)
        self.spin_size.setSingleStep(10.0)
        self.spin_size.setDecimals(1)
        self.spin_size.setValue(120.0)
        self.spin_size.setSuffix(" mm")
        self.chk_scale_max.toggled.connect(self.spin_size.setEnabled)

        # クリーンアップ＆底面カット
        self.chk_keep_largest = QtWidgets.QCheckBox(
            "Keep largest component only (remove floating noise)"
            if is_en
            else "浮遊ノイズを除去（最大パーツのみ残す）"
        )
        self.chk_keep_largest.setChecked(True)

        self.chk_flat_bottom = QtWidgets.QCheckBox(
            "Slice bottom flat at Z=0 (remove table / seat)"
            if is_en
            else "底面を水平カットして Z=0 に接地（机・台座の切り離し）"
        )
        self.chk_flat_bottom.setChecked(True)

        self.spin_bottom_pct = QtWidgets.QDoubleSpinBox()
        self.spin_bottom_pct.setRange(0.0, 40.0)
        self.spin_bottom_pct.setSingleStep(1.0)
        self.spin_bottom_pct.setDecimals(1)
        self.spin_bottom_pct.setValue(5.0)
        self.spin_bottom_pct.setSuffix(" %")
        self.chk_flat_bottom.toggled.connect(self.spin_bottom_pct.setEnabled)

        # 出力モード・軽量化
        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems([
            "Part ソリッド化（推奨・CAD加工/3Dプリント向け）",
            "メッシュ補正のみ（高精細維持・軽量化なし）"
        ])

        self.spin_max_tris = QtWidgets.QSpinBox()
        self.spin_max_tris.setRange(500, 100000)
        self.spin_max_tris.setSingleStep(1000)
        self.spin_max_tris.setValue(6000)
        self.spin_max_tris.setSuffix(" tris")

        self.combo_mode.currentIndexChanged.connect(
            lambda idx: self.spin_max_tris.setEnabled(idx == 0)
        )

        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems([
            "ライトグレー (計測・下地)",
            "スレートブルー",
            "サンドベージュ",
            "セージグリーン"
        ])

        layout.addRow("<b>Scan File:</b>" if is_en else "<b>スキャンファイル:</b>", file_row)
        layout.addRow("<b>Input Unit:</b>" if is_en else "<b>入力単位:</b>", self.combo_unit)
        layout.addRow("", self.chk_scale_max)
        layout.addRow("<b>Target Max Size:</b>" if is_en else "<b>目標最大寸法:</b>", self.spin_size)
        layout.addRow("", self.chk_keep_largest)
        layout.addRow("", self.chk_flat_bottom)
        layout.addRow("<b>Bottom Cut Ratio:</b>" if is_en else "<b>底面カット割合:</b>", self.spin_bottom_pct)
        layout.addRow("<b>Output Mode:</b>" if is_en else "<b>出力モード:</b>", self.combo_mode)
        layout.addRow("<b>Target Triangles:</b>" if is_en else "<b>ソリッド化上限面数:</b>", self.spin_max_tris)
        layout.addRow("<b>Color:</b>" if is_en else "<b>カラー:</b>", self.combo_color)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self._on_accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _on_browse(self):
        flt = "3D Scan Mesh (*.obj *.ply *.stl *.OBJ *.PLY *.STL);;All Files (*.*)"
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "3Dスキャンファイルを選択", "", flt)
        if path:
            self.edit_path.setText(path)

    def _on_accept(self):
        p = self.edit_path.text().strip()
        if not p or not os.path.isfile(p):
            QtWidgets.QMessageBox.warning(self, "確認", "有効な OBJ / PLY / STL ファイルを選択してください。")
            return
        self.accept()

    def get_values(self):
        return {
            "filepath": self.edit_path.text().strip(),
            "unit_idx": int(self.combo_unit.currentIndex()),
            "scale_max": bool(self.chk_scale_max.isChecked()),
            "target_size": float(self.spin_size.value()),
            "keep_largest": bool(self.chk_keep_largest.isChecked()),
            "flat_bottom": bool(self.chk_flat_bottom.isChecked()),
            "bottom_pct": float(self.spin_bottom_pct.value()),
            "mode_idx": int(self.combo_mode.currentIndex()),
            "max_tris": int(self.spin_max_tris.value()),
            "color_idx": int(self.combo_color.currentIndex()),
        }


class Tool_ImportScanSolid:
    def GetResources(self):
        icon_path = resolve_icon_path(
            __file__, "scan_solid.png", "scan_solid.jpg", fallback="measure.png"
        )
        return {
            "Pixmap": icon_path,
            "MenuText": "3Dスキャン取り込み・立体化",
            "ToolTip": "OBJ/PLY/STLスキャンを補正・底面カット・寸法合わせし、軽量ソリッドへ変換します",
        }

    def _keep_largest_component(self, mesh):
        try:
            comps = mesh.getComponents()
            if comps and len(comps) > 1:
                best = max(comps, key=lambda m: m.CountFacets)
                if best.CountFacets > 0:
                    return best
        except Exception:
            pass
        return mesh

    def _slice_mesh_bottom(self, mesh, cut_pct):
        bb = mesh.BoundBox
        h = bb.ZLength
        if h <= 1e-6:
            return mesh
        z_cut = bb.ZMin + h * (max(0.0, min(40.0, cut_pct)) / 100.0)
        trimmed = mesh.copy()
        trimmed.trim(
            FreeCAD.Vector(0.0, 0.0, z_cut),
            FreeCAD.Vector(0.0, 0.0, -1.0),
        )
        if trimmed.CountFacets > 10:
            return trimmed
        return mesh

    def _decimate_if_needed(self, mesh, max_tris):
        facets = mesh.CountFacets
        if facets <= max_tris:
            return mesh
        ratio = max(0.02, min(0.95, float(max_tris) / float(facets)))
        m = mesh.copy()
        # FreeCADのMeshリダクションAPI（環境差を吸収）
        for fn_name in ("decimate", "reduceMesh"):
            fn = getattr(m, fn_name, None)
            if callable(fn):
                try:
                    fn(ratio)
                    if m.CountFacets > 10:
                        return m
                except Exception:
                    pass
        return m

    def _mesh_to_solid(self, mesh):
        # 穴埋め＆法線統一
        m = mesh.copy()
        try:
            m.harmonizeNormals()
        except Exception:
            pass
        try:
            m.fillupHoles(100.0)
        except Exception:
            pass

        shape = Part.Shape()
        shape.makeShapeFromMesh(m.Topology, 0.15)
        try:
            shell = Part.Shell(shape.Faces)
            shell.sewShape()
            solid = Part.makeSolid(shell)
            solid = _ensure_positive_solid(solid)
            if _is_valid_solid(solid):
                return solid
        except Exception:
            pass
        return shape

    def create_from_scan(self, vals, lang="日本語"):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("ScanSolidDesign")
        doc.openTransaction("ImportScanSolid")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("3Dスキャンの取り込み・立体化", lang),
                    initial_text=translate_text("スキャンメッシュを読み込み中...", lang),
                )

                filepath = vals["filepath"]
                mesh = Mesh.Mesh(filepath)
                if mesh.CountFacets == 0:
                    raise RuntimeError("メッシュにポリゴンが含まれていません。")

                if vals["keep_largest"]:
                    bar.update(22, translate_text("浮遊ノイズを除去中...", lang))
                    mesh = self._keep_largest_component(mesh)

                # 単位補正
                unit_idx = vals["unit_idx"]
                scale_factor = 1.0
                if unit_idx == 1:
                    scale_factor = 1.0
                elif unit_idx == 2:
                    scale_factor = 10.0
                elif unit_idx == 3:
                    scale_factor = 1000.0
                else:
                    bb_raw = mesh.BoundBox
                    max_raw = max(bb_raw.XLength, bb_raw.YLength, bb_raw.ZLength)
                    if 0.0 < max_raw < 2.0:
                        scale_factor = 1000.0

                if abs(scale_factor - 1.0) > 1e-6:
                    mat = FreeCAD.Matrix()
                    mat.scale(scale_factor, scale_factor, scale_factor)
                    mesh.transform(mat)

                # 底面カット
                if vals["flat_bottom"] and vals["bottom_pct"] > 0.0:
                    bar.update(42, translate_text("底面を水平カット中...", lang))
                    mesh = self._slice_mesh_bottom(mesh, vals["bottom_pct"])

                # 全体サイズ指定（最大寸法 mm）
                if vals["scale_max"]:
                    bb = mesh.BoundBox
                    cur_max = max(bb.XLength, bb.YLength, bb.ZLength)
                    if cur_max > 1e-6:
                        sc = vals["target_size"] / cur_max
                        mat = FreeCAD.Matrix()
                        mat.scale(sc, sc, sc)
                        mesh.transform(mat)

                # 原点中央＆Z=0接地
                bb_m = mesh.BoundBox
                mesh.translate(
                    FreeCAD.Vector(
                        -0.5 * (bb_m.XMin + bb_m.XMax),
                        -0.5 * (bb_m.YMin + bb_m.YMax),
                        -bb_m.ZMin,
                    )
                )

                colors = [
                    (0.76, 0.78, 0.80),
                    (0.32, 0.56, 0.82),
                    (0.84, 0.76, 0.62),
                    (0.45, 0.62, 0.50),
                ]
                col = colors[vals["color_idx"] % len(colors)]
                base_name = os.path.splitext(os.path.basename(filepath))[0]

                if vals["mode_idx"] == 0:
                    bar.update(65, translate_text("軽量化＆Partソリッド変換中...", lang))
                    mesh_dec = self._decimate_if_needed(mesh, vals["max_tris"])
                    solid = self._mesh_to_solid(mesh_dec)
                    obj = doc.addObject("Part::Feature", f"ScanSolid_{base_name}")
                    obj.Shape = solid
                else:
                    bar.update(75, translate_text("補正メッシュを配置中...", lang))
                    obj = doc.addObject("Mesh::Feature", f"ScanMesh_{base_name}")
                    obj.Mesh = mesh

                vo = getattr(obj, "ViewObject", None)
                if vo is not None:
                    vo.ShapeColor = col
                    vo.DisplayMode = "Shaded"

                bb_final = obj.Shape.BoundBox if hasattr(obj, "Shape") else obj.Mesh.BoundBox
                FreeCAD.Console.PrintMessage(
                    f"[ImportScanSolid] {base_name}: "
                    f"X={bb_final.XLength:.1f}mm, Y={bb_final.YLength:.1f}mm, Z={bb_final.ZLength:.1f}mm\n"
                )

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"ImportScanSolid error: {e}\n")
            QtWidgets.QMessageBox.critical(None, "エラー", f"スキャンの取り込みに失敗しました:\n{e}")
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass

    def Activated(self):
        lang = get_language()
        dlg = ScanImportDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()
        self.create_from_scan(vals, lang=lang)


FreeCADGui.addCommand("Ring_ImportScanSolid", Tool_ImportScanSolid())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeMeasureSpoon.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


_PRESETS = [
    ("小さじ 1/2 (2.5 ml)", 2.5),
    ("小さじ 1 (5 ml)", 5.0),
    ("大さじ 1 (15 ml)", 15.0),
    ("30 ml (大さじ2 / 1oz)", 30.0),
    ("50 ml (1/4 カップ)", 50.0),
    ("100 ml (1/2 カップ)", 100.0),
    ("200 ml (1 カップ)", 200.0),
    ("カスタム容量 (下の数値を使用)", None),
]


class MeasureSpoonDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(MeasureSpoonDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Measuring Spoon & Cup Generator" if is_en else "計量スプーン・カップ作成")
        self.resize(410, 340)

        layout = QtWidgets.QFormLayout(self)

        self.combo_preset = QtWidgets.QComboBox()
        for label, _ in _PRESETS:
            self.combo_preset.addItem(label)
        self.combo_preset.setCurrentIndex(2)  # デフォルト: 大さじ1 (15ml)

        self.spin_vol = QtWidgets.QDoubleSpinBox()
        self.spin_vol.setRange(1.0, 500.0)
        self.spin_vol.setSingleStep(2.5)
        self.spin_vol.setDecimals(1)
        self.spin_vol.setValue(15.0)
        self.spin_vol.setSuffix(" ml")

        self.combo_shape = QtWidgets.QComboBox()
        self.combo_shape.addItems([
            "半球ボウル (計量スプーン型)",
            "円筒カップ (計量カップ型)"
        ])

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(1.2, 5.0)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setValue(2.0)
        self.spin_wall.setSuffix(" mm")

        self.spin_hl = QtWidgets.QDoubleSpinBox()
        self.spin_hl.setRange(35.0, 200.0)
        self.spin_hl.setSingleStep(5.0)
        self.spin_hl.setValue(95.0)
        self.spin_hl.setSuffix(" mm")

        self.spin_hw = QtWidgets.QDoubleSpinBox()
        self.spin_hw.setRange(6.0, 30.0)
        self.spin_hw.setSingleStep(1.0)
        self.spin_hw.setValue(12.0)
        self.spin_hw.setSuffix(" mm")

        self.chk_hole = QtWidgets.QCheckBox(
            "Add hanging hole at handle end" if is_en else "持ち手先端に吊り下げ穴を開ける"
        )
        self.chk_hole.setChecked(True)

        self.lbl_calc = QtWidgets.QLabel("")
        self.lbl_calc.setStyleSheet("color: #0b6623; font-weight: bold;")

        layout.addRow("<b>容量プリセット:</b>", self.combo_preset)
        layout.addRow("<b>目標容量 (体積):</b>", self.spin_vol)
        layout.addRow("<b>器の形状:</b>", self.combo_shape)
        layout.addRow("<b>肉厚:</b>", self.spin_wall)
        layout.addRow("<b>持ち手の長さ:</b>", self.spin_hl)
        layout.addRow("<b>持ち手の幅:</b>", self.spin_hw)
        layout.addRow("", self.chk_hole)
        layout.addRow("", self.lbl_calc)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.combo_preset.currentIndexChanged.connect(self._on_preset_changed)
        self.spin_vol.valueChanged.connect(self._update_calc_label)
        self.combo_shape.currentIndexChanged.connect(self._update_calc_label)
        self._update_calc_label()

    def _on_preset_changed(self, *args):
        idx = self.combo_preset.currentIndex()
        val = _PRESETS[idx][1]
        if val is not None:
            self.spin_vol.blockSignals(True)
            self.spin_vol.setValue(val)
            self.spin_vol.blockSignals(False)
            # 50ml以上なら自動的にカップ型を提案
            if val >= 50.0 and self.combo_shape.currentIndex() == 0:
                self.combo_shape.setCurrentIndex(1)
            elif val < 50.0 and self.combo_shape.currentIndex() == 1:
                self.combo_shape.setCurrentIndex(0)
        self._update_calc_label()

    def _update_calc_label(self, *args):
        lang = get_language()
        vol_mm3 = self.spin_vol.value() * 1000.0
        if self.combo_shape.currentIndex() == 0:
            r_in = ((3.0 * vol_mm3) / (2.0 * math.pi)) ** (1.0 / 3.0)
            depth_in = r_in
        else:
            # 円筒カップ: 高さ = 1.6 * 半径 (深さ/内径 = 0.8)
            r_in = (vol_mm3 / (1.6 * math.pi)) ** (1.0 / 3.0)
            depth_in = 1.6 * r_in

        if lang == "English":
            self.lbl_calc.setText(
                f"Auto-computed inner size: Dia {r_in * 2.0:.1f} mm x Depth {depth_in:.1f} mm"
            )
        else:
            self.lbl_calc.setText(
                f"自動逆算内寸: 内径 {r_in * 2.0:.1f} mm / 内深さ {depth_in:.1f} mm"
            )

    def get_values(self):
        return {
            "vol_ml": float(self.spin_vol.value()),
            "shape_type": self.combo_shape.currentIndex(),
            "wall": float(self.spin_wall.value()),
            "h_len": float(self.spin_hl.value()),
            "h_wid": float(self.spin_hw.value()),
            "with_hole": self.chk_hole.isChecked(),
        }


class Tool_MakeMeasureSpoon:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "measurespoon.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "spoon.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "計量スプーン・カップ作成",
            "ToolTip": "指定した目標容量 (ml) から内寸を厳密に逆算して計量スプーン・カップを生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _create_flat_handle(self, r_out, h_len, h_wid, h_thick, z_top, with_hole):
        """先端が丸く、強度リブと吊り下げ穴を備えたフラットな持ち手を生成"""
        w_n = min(h_wid, r_out * 1.35)
        w_t = max(w_n, h_wid * 1.15)
        r_tip = w_t * 0.5
        x_start = r_out - min(3.0, r_out * 0.35)
        x_end_center = r_out + max(15.0, h_len - r_tip)

        # XY平面で台形＋先端半円の閉ワイヤーを作成
        p0 = FreeCAD.Vector(x_start, -w_n * 0.5, z_top - h_thick)
        p1 = FreeCAD.Vector(x_end_center, -r_tip, z_top - h_thick)
        pm = FreeCAD.Vector(x_end_center + r_tip, 0.0, z_top - h_thick)
        p2 = FreeCAD.Vector(x_end_center, r_tip, z_top - h_thick)
        p3 = FreeCAD.Vector(x_start, w_n * 0.5, z_top - h_thick)

        wire = Part.Wire([
            Part.makeLine(p0, p1),
            Part.Arc(p1, pm, p2).toShape(),
            Part.makeLine(p2, p3),
            Part.makeLine(p3, p0),
        ])
        handle = Part.Face(wire).extrude(FreeCAD.Vector(0, 0, h_thick))

        # 下面中央に細い補強リブを追加（たわみ防止）
        rib_l = max(10.0, (x_end_center - r_out) * 0.72)
        rib_w = max(2.0, w_n * 0.28)
        rib_h = max(1.2, h_thick * 0.55)
        rib = Part.makeBox(
            rib_l, rib_w, rib_h + 0.5,
            FreeCAD.Vector(r_out - 1.0, -rib_w * 0.5, z_top - h_thick - rib_h)
        )
        try:
            handle = handle.fuse(rib)
        except Exception:
            pass

        if with_hole:
            hole_r = max(2.0, min(4.2, r_tip * 0.42))
            hole_x = x_end_center
            hole = Part.makeCylinder(
                hole_r, h_thick + 6.0,
                FreeCAD.Vector(hole_x, 0.0, z_top - h_thick - 3.0)
            )
            try:
                handle = handle.cut(hole)
            except Exception:
                pass

        return handle

    def Activated(self):
        lang = get_language()
        dlg = MeasureSpoonDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        vol_ml = vals["vol_ml"]
        vol_mm3 = vol_ml * 1000.0
        shape_type = vals["shape_type"]
        wall = vals["wall"]
        h_len = vals["h_len"]
        h_wid = vals["h_wid"]
        h_thick = max(2.2, min(4.0, wall * 1.25))

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("TablewareDesign")
        doc.openTransaction("CreateMeasureSpoon")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("計量スプーン・カップ作成", lang),
                    initial_text=translate_text("目標容量から内寸を逆算・生成中...", lang)
                )

                if shape_type == 0:
                    # 半球ボウル: V = (2/3)*pi*R^3 -> 内側体積を厳密に保持しつつ外底に自立フラット座面を付与
                    r_in = ((3.0 * vol_mm3) / (2.0 * math.pi)) ** (1.0 / 3.0)
                    r_out = r_in + wall
                    z_top = 0.0

                    outer_sp = Part.makeSphere(r_out)
                    inner_sp = Part.makeSphere(r_in)

                    # 上半分 (Z > 0) をカットして正確な半球にする
                    box_s = r_out * 2.5 + 10.0
                    top_cut = Part.makeBox(box_s, box_s, box_s, FreeCAD.Vector(-box_s * 0.5, -box_s * 0.5, 0.0))
                    # 外底の自立座面 (内面 r_in には絶対触れない外殻下端のみ 0.35*wall 分フラット化)
                    z_flat = -r_out + min(wall * 0.40, r_out * 0.08)
                    bot_cut = Part.makeBox(box_s, box_s, box_s, FreeCAD.Vector(-box_s * 0.5, -box_s * 0.5, z_flat - box_s))

                    outer_bowl = outer_sp.cut(top_cut).cut(bot_cut)
                    # 内面トリム用の正確な空洞 (Z <= +0.5 まで延長して確実に抜く)
                    inner_top_cyl = Part.makeCylinder(r_in, 2.0, FreeCAD.Vector(0, 0, -0.1))
                    inner_cav = inner_sp.cut(top_cut).fuse(inner_top_cyl)
                    bowl = outer_bowl.cut(inner_cav)
                    prefix = "MeasureSpoon"

                else:
                    # 円筒カップ: h_in = 1.6 * r_in, V = 1.6 * pi * r_in^3
                    r_in = (vol_mm3 / (1.6 * math.pi)) ** (1.0 / 3.0)
                    h_in = 1.6 * r_in
                    r_out = r_in + wall
                    z_top = h_in + wall

                    outer_cyl = Part.makeCylinder(r_out, z_top)
                    inner_cav = Part.makeCylinder(r_in, h_in + 3.0, FreeCAD.Vector(0, 0, wall))
                    bowl = outer_cyl.cut(inner_cav)
                    prefix = "MeasureCup"

                bar.update(55, translate_text("持ち手を生成・結合中...", lang))
                handle = self._create_flat_handle(r_out, h_len, h_wid, h_thick, z_top, vals["with_hole"])

                bar.update(78, translate_text("内面容量を厳密に保って一体化中...", lang))
                fused = bowl.fuse(handle)
                # 器の内部空間へ食い込んだ持ち手部分を完全除去し、計量体積を厳密維持
                final_shape = fused.cut(inner_cav)
                final_shape = self._safe_remove_splitter(final_shape)

                # 底面を Z=0 に揃えて配置
                bb = final_shape.BoundBox
                final_shape.translate(FreeCAD.Vector(0.0, 0.0, -bb.ZMin))

                bar.update(92, translate_text("FreeCADへ登録中...", lang))
                vol_tag = str(int(vol_ml)) if abs(vol_ml - int(vol_ml)) < 1e-6 else str(vol_ml).replace(".", "_")
                obj = doc.addObject("Part::Feature", f"{prefix}_{vol_tag}ml")
                obj.Shape = final_shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.78, 0.82, 0.86)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeMeasureSpoon error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create measuring spoon/cup:\n{str(e)}"
                if lang == "English"
                else f"計量スプーン・カップの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeMeasureSpoon", Tool_MakeMeasureSpoon())
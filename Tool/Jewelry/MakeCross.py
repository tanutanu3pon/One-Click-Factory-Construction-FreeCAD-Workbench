# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeCross.py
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


class CrossDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CrossDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("3D Cross Pendant Generator" if is_en else "立体クロス（十字架）作成")
        self.resize(400, 340)

        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "稜線ベベル (宝石カット風・立体稜線)",
            "プレーン (スマート角丸)",
            "先端広がりフレア (クロスパテ風)",
            "中心くぼみ (インレイ二重段差)"
        ])

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(10.0, 200.0)
        self.spin_h.setValue(36.0)
        self.spin_h.setSuffix(" mm")

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(8.0, 160.0)
        self.spin_w.setValue(24.0)
        self.spin_w.setSuffix(" mm")

        self.spin_arm = QtWidgets.QDoubleSpinBox()
        self.spin_arm.setRange(2.0, 40.0)
        self.spin_arm.setValue(6.0)
        self.spin_arm.setSuffix(" mm")

        self.spin_t = QtWidgets.QDoubleSpinBox()
        self.spin_t.setRange(1.0, 25.0)
        self.spin_t.setValue(4.2)
        self.spin_t.setSuffix(" mm")

        self.spin_ratio = QtWidgets.QDoubleSpinBox()
        self.spin_ratio.setRange(0.25, 0.50)
        self.spin_ratio.setSingleStep(0.02)
        self.spin_ratio.setValue(0.34)

        self.chk_loop = QtWidgets.QCheckBox(
            "Add top pendant hanging ring" if is_en else "上端にペンダント通しカンを付ける"
        )
        self.chk_loop.setChecked(True)

        layout.addRow("<b>デザインスタイル:</b>", self.combo_style)
        layout.addRow("<b>全高 (縦):</b>", self.spin_h)
        layout.addRow("<b>全幅 (横):</b>", self.spin_w)
        layout.addRow("<b>腕の太さ:</b>", self.spin_arm)
        layout.addRow("<b>厚み:</b>", self.spin_t)
        layout.addRow("<b>横棒の位置 (0.34=標準, 0.5=均等):</b>", self.spin_ratio)
        layout.addRow("", self.chk_loop)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "style": self.combo_style.currentIndex(),
            "h": float(self.spin_h.value()),
            "w": float(self.spin_w.value()),
            "arm_w": float(self.spin_arm.value()),
            "thick": float(self.spin_t.value()),
            "ratio": float(self.spin_ratio.value()),
            "with_loop": self.chk_loop.isChecked(),
        }


class Tool_MakeCross:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "cross.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "hoshi.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "立体クロス（十字架）作成",
            "ToolTip": "稜線ベベル・プレーン・フレア・中心くぼみの4スタイルで立体クロスを生成します"
        }

    def _make_cross_wire(self, h, w, b_center, b_tip, y_c, z_val, shrink=0.0):
        """自己交差のない12頂点対称クロス輪郭ワイヤーをZ=z_val上に生成"""
        hy_top = max(y_c + b_center + 0.4, (h * 0.5) - shrink)
        hy_bot = min(y_c - b_center - 0.4, -(h * 0.5) + shrink)
        hx = max(b_center + 0.4, (w * 0.5) - shrink)

        bc = max(0.25, b_center - shrink)
        bt = max(0.25, b_tip - shrink)

        pts = [
            FreeCAD.Vector(bt, hy_top, z_val),
            FreeCAD.Vector(-bt, hy_top, z_val),
            FreeCAD.Vector(-bc, y_c + bc, z_val),
            FreeCAD.Vector(-hx, y_c + bt, z_val),
            FreeCAD.Vector(-hx, y_c - bt, z_val),
            FreeCAD.Vector(-bc, y_c - bc, z_val),
            FreeCAD.Vector(-bt, hy_bot, z_val),
            FreeCAD.Vector(bt, hy_bot, z_val),
            FreeCAD.Vector(bc, y_c - bc, z_val),
            FreeCAD.Vector(hx, y_c - bt, z_val),
            FreeCAD.Vector(hx, y_c + bt, z_val),
            FreeCAD.Vector(bc, y_c + bc, z_val),
            FreeCAD.Vector(bt, hy_top, z_val),
        ]
        return Part.makePolygon(pts)

    def create_cross_shape(self, vals):
        h = max(10.0, vals["h"])
        w = max(8.0, vals["w"])
        t = max(1.0, vals["thick"])
        ratio = max(0.25, min(0.50, vals["ratio"]))
        style = vals["style"]

        y_c = h * (0.5 - ratio)
        # 交差部が上端・下端・左右端をはみ出さないよう腕の半幅をクランプ
        max_b_top = max(0.8, (h * 0.5 - y_c) * 0.55)
        max_b_bot = max(0.8, (y_c + h * 0.5) * 0.55)
        max_b_side = max(0.8, (w * 0.5) * 0.55)
        b_center = max(0.8, min(vals["arm_w"] * 0.5, max_b_top, max_b_bot, max_b_side))

        if style == 2:  # フレア (先端広がり)
            b_tip = min(b_center * 1.48, max_b_top * 0.92, max_b_side * 0.92)
        else:
            b_tip = b_center

        # 0: 稜線ベベル (4層ルールドロフトで中央に鋭い立体稜線を形成)
        if style == 0:
            shrink = min(b_center * 0.68, t * 0.36)
            w0 = self._make_cross_wire(h, w, b_center, b_tip, y_c, 0.0, shrink=shrink)
            w1 = self._make_cross_wire(h, w, b_center, b_tip, y_c, t * 0.32, shrink=0.0)
            w2 = self._make_cross_wire(h, w, b_center, b_tip, y_c, t * 0.68, shrink=0.0)
            w3 = self._make_cross_wire(h, w, b_center, b_tip, y_c, t, shrink=shrink)
            body = Part.makeLoft([w0, w1, w2, w3], True, True)

        # 1: プレーン / 2: フレア (わずかな上下ベベル付きでエッジが美しく光を拾う)
        elif style in (1, 2):
            bev = min(0.6, b_center * 0.25, t * 0.18)
            w0 = self._make_cross_wire(h, w, b_center, b_tip, y_c, 0.0, shrink=bev)
            w1 = self._make_cross_wire(h, w, b_center, b_tip, y_c, bev, shrink=0.0)
            w2 = self._make_cross_wire(h, w, b_center, b_tip, y_c, t - bev, shrink=0.0)
            w3 = self._make_cross_wire(h, w, b_center, b_tip, y_c, t, shrink=bev)
            body = Part.makeLoft([w0, w1, w2, w3], True, True)

        # 3: 中心くぼみ (外枠を残して中央に一段彫り込み)
        else:
            bev = min(0.5, b_center * 0.20, t * 0.15)
            w0 = self._make_cross_wire(h, w, b_center, b_tip, y_c, 0.0, shrink=bev)
            w1 = self._make_cross_wire(h, w, b_center, b_tip, y_c, bev, shrink=0.0)
            w2 = self._make_cross_wire(h, w, b_center, b_tip, y_c, t, shrink=0.0)
            body = Part.makeLoft([w0, w1, w2], True, True)

            recess_margin = max(0.5, b_center * 0.42)
            recess_depth = max(0.3, min(t * 0.38, t - 0.6))
            inner_wire = self._make_cross_wire(
                h, w, b_center, b_tip, y_c, t - recess_depth, shrink=recess_margin
            )
            inner_face = Part.Face(inner_wire)
            cutter = inner_face.extrude(FreeCAD.Vector(0.0, 0.0, recess_depth + 1.0))
            try:
                cut_res = body.cut(cutter)
                if cut_res and not cut_res.isNull() and cut_res.Solids:
                    body = cut_res
            except Exception:
                pass

        # 上端の通しカン (オプション)
        if vals["with_loop"]:
            r_wire = max(0.45, min(t * 0.28, b_tip * 0.45))
            r_loop = max(1.2, min(b_tip * 0.85, h * 0.085))
            loop = Part.makeTorus(
                r_loop, r_wire,
                FreeCAD.Vector(0.0, h * 0.5 + r_loop * 0.65, t * 0.5),
                FreeCAD.Vector(1.0, 0.0, 0.0)
            )
            try:
                fused = body.fuse(loop)
                if fused and not fused.isNull() and fused.Solids:
                    body = fused
            except Exception:
                body = Part.makeCompound([body, loop])

        return body

    def Activated(self):
        lang = get_language()
        dlg = CrossDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("JewelryDesign")
        doc.openTransaction("Create3DCross")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("立体クロス（十字架）作成", lang),
                    initial_text=translate_text("立体クロスの形状を生成中...", lang)
                )

                bar.update(45, translate_text("立体面・エッジを構築中...", lang))
                shape = self.create_cross_shape(vals)

                bar.update(85, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", "Cross_Pendant")
                obj.Shape = shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.86, 0.88, 0.92)
                    obj.ViewObject.DisplayMode = "Flat Lines"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeCross error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create 3D cross:\n{str(e)}"
                if lang == "English"
                else f"立体クロスの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCross", Tool_MakeCross())
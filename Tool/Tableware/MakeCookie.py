# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeCookie.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.CutterOutline import outlines
from Core.Language import get_language, tr as _t
from Core.PackageInstaller import ensure_packages


class CookieDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CookieDialog, self).__init__(parent)
        self.setWindowTitle("クッキー型枠・製造工場")
        self.resize(380, 240)

        layout = QtWidgets.QFormLayout(self)

        self.btn_select = QtWidgets.QPushButton("画像を選択 (JPG / PNG)")
        self.btn_select.setStyleSheet("padding: 6px; font-weight: bold;")
        self.btn_select.clicked.connect(self.select_image)
        self.lbl_path = QtWidgets.QLabel("背景が白または透明の写真を選択してください。")
        self.lbl_path.setStyleSheet("color: gray; font-size: 11px;")

        layout.addRow(self.btn_select)
        layout.addRow(self.lbl_path)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        self.spin_thickness = QtWidgets.QSpinBox()
        self.spin_thickness.setRange(1, 15)
        self.spin_thickness.setValue(2)
        self.spin_thickness.setSuffix(" mm")
        layout.addRow("<b>型の厚み (線の幅):</b>", self.spin_thickness)

        self.spin_height = QtWidgets.QSpinBox()
        self.spin_height.setRange(1, 50)
        self.spin_height.setValue(15)
        self.spin_height.setSuffix(" mm")
        layout.addRow("<b>型の高さ (押し出し量):</b>", self.spin_height)

        self.spin_scale = QtWidgets.QSpinBox()
        self.spin_scale.setRange(10, 300)
        self.spin_scale.setValue(70)
        self.spin_scale.setSuffix(" mm")
        layout.addRow("型の最大横幅:", self.spin_scale)

        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.image_path = ""

    def select_image(self):
        title_text = _t("画像を選択", "Select Image")
        file_filter = _t("画像ファイル", "Image files") + " (*.jpg *.jpeg *.png *.bmp)"
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, title_text, "", file_filter)
        if path:
            self.image_path = path
            self.lbl_path.setText(os.path.basename(path))

    def get_values(self):
        return {
            "path": self.image_path,
            "thickness": self.spin_thickness.value(),
            "height": self.spin_height.value(),
            "target_width": self.spin_scale.value()
        }


class Tool_MakeCookie:
    def GetResources(self):
        icon_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "icons", "cookie.png"
        ).replace('\\', '/')
        return {
            'Pixmap': icon_path,
            'MenuText': "クッキー型の作成",
            'ToolTip': "画像から外枠を自動トレースして立体のクッキー型枠を作成します"
        }

    def _decode_to_binary_mask(self, img_path, cv2_mod, np_mod, lang):
        """グレースケール(2D)・グレー+透過(2ch)・BGR(3ch)・BGRA(4ch)・16bit画像を安全に二値化"""
        with open(img_path, "rb") as f:
            raw_bytes = f.read()
        if not raw_bytes:
            raise ValueError(
                _t("画像ファイルが空です。", "The image file is empty.")
            )

        img_array = np_mod.asarray(bytearray(raw_bytes), dtype=np_mod.uint8)
        img = cv2_mod.imdecode(img_array, cv2_mod.IMREAD_UNCHANGED)
        if img is None:
            raise ValueError(
                _t("画像の読み込みに失敗しました。", "Failed to decode the image.")
            )

        if img.dtype == np_mod.uint16:
            img = (img >> 8).astype(np_mod.uint8)
        elif img.dtype != np_mod.uint8:
            img = cv2_mod.normalize(img, None, 0, 255, cv2_mod.NORM_MINMAX).astype(np_mod.uint8)

        if img.ndim == 2:
            thresh = (img < 190).astype(np_mod.uint8) * 255
        elif img.ndim == 3:
            ch = img.shape[2]
            if ch == 1:
                thresh = (img[:, :, 0] < 190).astype(np_mod.uint8) * 255
            elif ch == 2:
                gray, alpha = img[:, :, 0], img[:, :, 1]
                if np_mod.min(alpha) < 255:
                    thresh = (alpha > 10).astype(np_mod.uint8) * 255
                else:
                    thresh = (gray < 190).astype(np_mod.uint8) * 255
            elif ch == 4:
                alpha = img[:, :, 3]
                if np_mod.min(alpha) < 255:
                    thresh = (alpha > 10).astype(np_mod.uint8) * 255
                else:
                    img_gray = cv2_mod.cvtColor(img[:, :, :3], cv2_mod.COLOR_BGR2GRAY)
                    thresh = (img_gray < 190).astype(np_mod.uint8) * 255
            else:
                img_gray = cv2_mod.cvtColor(img[:, :, :3], cv2_mod.COLOR_BGR2GRAY)
                thresh = (img_gray < 190).astype(np_mod.uint8) * 255
        else:
            raise ValueError(
                _t("未対応の画像チャンネル形式です。", "Unsupported image format.")
            )

        return thresh

    def _face(self, outline):
        """輪郭の点（mm）から面を作る"""
        points = [FreeCAD.Vector(float(x), float(y), 0.0) for x, y in outline]
        return Part.Face(Part.makePolygon(points + points[:1]))

    def Activated(self):
        lang = get_language()

        # 未導入ならワンクリック自動インストール案内を表示し、導入完了後にそのまま続行する
        if not ensure_packages([
            ("numpy", "numpy", "NumPy"),
            ("cv2", "opencv-python-headless", "OpenCV"),
        ]):
            return

        import cv2
        import numpy as np

        dialog = CookieDialog(FreeCADGui.getMainWindow())
        if dialog.exec_() != QtWidgets.QDialog.Accepted:
            return

        vals = dialog.get_values()
        if not vals["path"]:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("エラー", lang),
                translate_text("画像が選択されていません。", lang)
            )
            return

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("CookieCutter")
        doc.openTransaction("CreateCookieCutter")

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("クッキー型枠・立体成形", lang),
                    initial_text=translate_text("画像をSVG風に高精度トレース中...", lang)
                )

                thresh_inner = self._decode_to_binary_mask(vals["path"], cv2, np, lang)

                kernel_close = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
                thresh_inner = cv2.morphologyEx(thresh_inner, cv2.MORPH_CLOSE, kernel_close)

                bar.update(30, _t("輪郭をなめらかにして、壁の厚みをそろえています...", "Smoothing the outline and evening out the wall..."))
                found = outlines(thresh_inner, float(vals["target_width"]), float(vals["thickness"]), cv2, np)
                if found is None:
                    raise ValueError(
                        _t("輪郭を検出できませんでした。白背景または透過画像をお試しください。", "Could not detect valid contours.")
                    )
                ring_in, ring_out, wall = found

                bar.update(70, translate_text("立体化のための面を構築中...", lang))
                face_inner, face_outer = self._face(ring_in), self._face(ring_out)

                msg_extrude = (
                    _t(f"{vals['height']}mm 押し出して成形中...", f"Extruding {vals['height']}mm...")
                )
                bar.update(80, msg_extrude)
                solid_inner = face_inner.extrude(FreeCAD.Vector(0, 0, vals["height"] + 1.0))
                solid_inner.translate(FreeCAD.Vector(0, 0, -0.5))
                solid_outer = face_outer.extrude(FreeCAD.Vector(0, 0, vals["height"]))

                bar.update(90, translate_text("中身をくり抜いて空洞にしています...", lang))
                solid_cookie = solid_outer.cut(solid_inner)

                # 前に作った型は残し、新しい型はその右に並べる
                rights = [
                    o.Shape.BoundBox.XMax for o in doc.Objects
                    if o.Name.startswith("Cookie_Cutter_Solid") and not o.Shape.isNull()
                ]
                obj = doc.addObject("Part::Feature", "Cookie_Cutter_Solid")
                obj.Shape = solid_cookie
                if rights:
                    shift = max(rights) + 10.0 - solid_cookie.BoundBox.XMin
                    obj.Placement.Base = FreeCAD.Vector(shift, 0, 0)
                obj.ViewObject.ShapeColor = (1.0, 0.6, 0.2)
                obj.ViewObject.DisplayMode = "Shaded"

                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.SendMsgToActiveView("ViewFit")

            title_succ = _t("成功", "Success")
            msg_succ = _t(f"クッキー型ができました。\n壁の厚みは、いちばん薄い所で {wall:.1f} mm です。", f"The cookie cutter is ready.\nThe wall is {wall:.1f} mm at its thinnest point.")

            QtWidgets.QMessageBox.information(None, title_succ, msg_succ)

        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Cookie cutter error: {str(e)}\n")
            err_title = _t("エラー", "Error")
            err_msg = (
                _t(f"立体化中にエラーが発生しました:\n{str(e)}", f"An error occurred during 3D modeling:\n{str(e)}")
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Ring_MakeCookie', Tool_MakeCookie())

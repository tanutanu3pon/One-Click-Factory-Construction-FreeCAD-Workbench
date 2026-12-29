# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeImage3D.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language
from Core.PackageInstaller import ensure_packages


class Image3DDialog(TranslatedDialog):
    def __init__(self, cv2_mod, np_mod, parent=None):
        super(Image3DDialog, self).__init__(parent)
        self._cv2 = cv2_mod
        self._np = np_mod
        lang = get_language()

        self.setWindowTitle("カラー画像3Dセグメント成形")
        self.resize(400, 290)

        self.image_path = ""
        self.h_px = 0
        self.w_px = 0
        self.img_raw = None

        # ダイアログキャンセル時の原状回復用スナップショット
        self._initial_doc = FreeCAD.activeDocument()
        self._created_doc_name = None
        self._created_guide = False
        self._prev_guide_state = None
        if self._initial_doc is not None:
            existing_guide = self._initial_doc.getObject("Tracing_Image_Guide")
            if existing_guide is not None:
                self._prev_guide_state = (
                    existing_guide.ImageFile,
                    float(existing_guide.XSize),
                    float(existing_guide.YSize),
                    existing_guide.Placement.copy()
                )

        layout = QtWidgets.QFormLayout(self)

        # 1. 画像選択
        self.btn_select = QtWidgets.QPushButton("1. 画像を選択 (JPG / PNG / JPEG)")
        self.btn_select.setStyleSheet("padding: 6px; font-weight: bold;")
        self.btn_select.clicked.connect(self.select_image)
        self.lbl_path = QtWidgets.QLabel("画像ファイルを選択してください。")
        self.lbl_path.setStyleSheet("color: gray; font-size: 11px;")

        layout.addRow(self.btn_select)
        layout.addRow(self.lbl_path)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        # 2. 横幅指定
        self.spin_width = QtWidgets.QDoubleSpinBox()
        self.spin_width.setRange(1.0, 1000.0)
        self.spin_width.setValue(100.0)
        self.spin_width.setSuffix(" mm")
        self.spin_width.valueChanged.connect(self.update_image_plane)
        layout.addRow("<b>2. 横幅 (左下原点):</b>", self.spin_width)

        # 3. 厚み指定
        self.spin_height = QtWidgets.QDoubleSpinBox()
        self.spin_height.setRange(0.5, 100.0)
        self.spin_height.setValue(3.0)
        self.spin_height.setSuffix(" mm")
        layout.addRow("<b>3. 基本厚み:</b>", self.spin_height)

        # 4. 色数指定
        self.spin_colors = QtWidgets.QSpinBox()
        self.spin_colors.setRange(2, 10)
        self.spin_colors.setValue(5)
        self.spin_colors.setSuffix(" colors" if lang == "English" else " 色")
        layout.addRow("<b>4. 分割色数:</b>", self.spin_colors)

        layout.addRow(QtWidgets.QLabel("<hr>"))

        # 5. セグメント化実行・キャンセルボタン
        btn_layout = QtWidgets.QHBoxLayout()
        self.btn_segment = QtWidgets.QPushButton("5. 3Dセグメント化 実行")
        self.btn_segment.setStyleSheet(
            "padding: 8px; font-weight: bold; background-color: #007ACC; color: white;"
        )
        self.btn_segment.clicked.connect(self.accept)

        self.btn_cancel = QtWidgets.QPushButton("Cancel" if lang == "English" else "キャンセル")
        self.btn_cancel.setStyleSheet("padding: 8px;")
        self.btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(self.btn_segment, 2)
        btn_layout.addWidget(self.btn_cancel, 1)
        layout.addRow(btn_layout)

    def select_image(self):
        lang = get_language()
        title_text = "Select Image" if lang == "English" else "画像を選択"
        file_filter = "Image Files (*.jpg *.jpeg *.png *.bmp)"

        download_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        if not os.path.exists(download_dir):
            download_dir = ""

        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, title_text, download_dir, file_filter)
        if not path:
            return

        try:
            with open(path, "rb") as f:
                raw_bytes = f.read()
            if not raw_bytes:
                raise ValueError("Empty file")
            img_array = self._np.asarray(bytearray(raw_bytes), dtype=self._np.uint8)
            decoded = self._cv2.imdecode(img_array, self._cv2.IMREAD_UNCHANGED)
        except Exception:
            decoded = None

        if decoded is None or decoded.shape[0] == 0 or decoded.shape[1] == 0:
            err_msg = (
                "Failed to load the selected image file."
                if lang == "English"
                else "選択された画像ファイルの読み込みに失敗しました。"
            )
            QtWidgets.QMessageBox.warning(self, translate_text("エラー", lang), err_msg)
            return

        self.image_path = path
        self.img_raw = decoded
        self.h_px, self.w_px = decoded.shape[0], decoded.shape[1]
        self.lbl_path.setText(os.path.basename(path))
        self.update_image_plane()

    def update_image_plane(self, *args):
        """左下原点(0,0)にピッタリ合わせてImagePlaneプレビューを配置"""
        if not self.image_path or self.w_px == 0:
            return

        doc = FreeCAD.activeDocument()
        if doc is None:
            doc = FreeCAD.newDocument("Image3D_Model")
            self._created_doc_name = doc.Name

        width_mm = self.spin_width.value()
        scale = width_mm / float(self.w_px)
        height_mm = float(self.h_px) * scale
        texture_path = self.image_path.replace('\\', '/')

        img_plane = doc.getObject("Tracing_Image_Guide")
        if not img_plane:
            img_plane = doc.addObject("Image::ImagePlane", "Tracing_Image_Guide")
            self._created_guide = True

        img_plane.ImageFile = texture_path
        img_plane.XSize = width_mm
        img_plane.YSize = height_mm
        img_plane.Placement.Base = FreeCAD.Vector(width_mm / 2.0, height_mm / 2.0, 0)

        doc.recompute()
        if FreeCADGui.activeView():
            FreeCADGui.SendMsgToActiveView("ViewFit")

    def _rollback_preview(self):
        """キャンセル時にプレビュー用のドキュメントまたはガイド平面を元に戻す"""
        if self._created_doc_name:
            try:
                if self._created_doc_name in FreeCAD.listDocuments():
                    FreeCAD.closeDocument(self._created_doc_name)
            except Exception:
                pass
            self._created_doc_name = None
            return

        if self._initial_doc is not None:
            try:
                if self._initial_doc.Name not in FreeCAD.listDocuments():
                    return
                guide = self._initial_doc.getObject("Tracing_Image_Guide")
                if self._created_guide and guide is not None:
                    self._initial_doc.removeObject(guide.Name)
                    self._initial_doc.recompute()
                elif self._prev_guide_state is not None and guide is not None:
                    prev_file, prev_x, prev_y, prev_pl = self._prev_guide_state
                    guide.ImageFile = prev_file
                    guide.XSize = prev_x
                    guide.YSize = prev_y
                    guide.Placement = prev_pl
                    self._initial_doc.recompute()
            except Exception:
                pass

    def reject(self):
        self._rollback_preview()
        super(Image3DDialog, self).reject()

    def get_values(self):
        return {
            "path": self.image_path,
            "width": self.spin_width.value(),
            "height": self.spin_height.value(),
            "k_colors": self.spin_colors.value(),
            "img_raw": self.img_raw,
            "h_px": self.h_px,
            "w_px": self.w_px
        }


class Tool_MakeImage3D:
    def GetResources(self):
        current_dir = os.path.dirname(os.path.abspath(__file__))
        wb_dir = os.path.dirname(current_dir)
        icons_dir = os.path.join(wb_dir, "icons").replace('\\', '/')

        if os.path.exists(icons_dir):
            FreeCADGui.addIconPath(icons_dir)

        icon_path = os.path.join(icons_dir, "png3d.png").replace('\\', '/')
        if not os.path.exists(icon_path):
            icon_path = os.path.join(icons_dir, "main.png").replace('\\', '/')

        return {
            'Pixmap'  : icon_path,
            'MenuText': "画像カラー3Dセグメント成形",
            'ToolTip' : "左下原点で下絵と位置を完璧に一致させ、色ごとに独立した3Dパーツ群を生成します"
        }

    def _normalize_image_bgr_and_mask(self, img_raw, cv2_mod, np_mod, lang):
        """任意の画像形式(グレー2D/1ch/2ch/BGR/BGRA/16bit)を3ch BGRと有効マスクに正規化"""
        img = img_raw
        if img.dtype == np_mod.uint16:
            img = (img >> 8).astype(np_mod.uint8)
        elif img.dtype != np_mod.uint8:
            img = cv2_mod.normalize(img, None, 0, 255, cv2_mod.NORM_MINMAX).astype(np_mod.uint8)

        if img.ndim == 2:
            gray = img
            img_bgr = cv2_mod.cvtColor(gray, cv2_mod.COLOR_GRAY2BGR)
            valid_mask = gray < 235
        elif img.ndim == 3:
            ch = img.shape[2]
            if ch == 1:
                gray = img[:, :, 0]
                img_bgr = cv2_mod.cvtColor(gray, cv2_mod.COLOR_GRAY2BGR)
                valid_mask = gray < 235
            elif ch == 2:
                gray, alpha = img[:, :, 0], img[:, :, 1]
                img_bgr = cv2_mod.cvtColor(gray, cv2_mod.COLOR_GRAY2BGR)
                if np_mod.min(alpha) < 255:
                    valid_mask = alpha > 50
                else:
                    valid_mask = gray < 235
            elif ch == 4:
                img_bgr = img[:, :, :3]
                alpha = img[:, :, 3]
                if np_mod.min(alpha) < 255:
                    valid_mask = alpha > 50
                else:
                    gray = cv2_mod.cvtColor(img_bgr, cv2_mod.COLOR_BGR2GRAY)
                    valid_mask = gray < 235
            else:
                img_bgr = img[:, :, :3]
                gray = cv2_mod.cvtColor(img_bgr, cv2_mod.COLOR_BGR2GRAY)
                valid_mask = gray < 235
        else:
            raise ValueError(
                "Unsupported image format." if lang == "English" else "未対応の画像チャンネル形式です。"
            )

        return img_bgr, valid_mask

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

        dialog = Image3DDialog(cv2, np, FreeCADGui.getMainWindow())
        if dialog.exec_() != QtWidgets.QDialog.Accepted:
            return

        vals = dialog.get_values()
        if not vals["path"] or vals["w_px"] == 0 or vals["img_raw"] is None:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("エラー", lang),
                translate_text("画像が選択されていません。", lang)
            )
            return

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Image3D_Model")
        doc.openTransaction("CreateImage3DSegments")

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("3Dセグメント生成中", lang),
                    initial_text=translate_text("キャラクター輪郭とカラーセグメントを抽出中...", lang)
                )

                img_raw = vals["img_raw"]
                h_px, w_px = vals["h_px"], vals["w_px"]

                img_bgr, valid_mask = self._normalize_image_bgr_and_mask(img_raw, cv2, np, lang)

                width_mm = vals["width"]
                scale = width_mm / float(w_px)

                img_blur = cv2.bilateralFilter(img_bgr, 7, 50, 50)

                bar.update(25, translate_text("主要カラーを抽出中...", lang))
                valid_pixels = img_blur[valid_mask].reshape((-1, 3)).astype(np.float32)

                if len(valid_pixels) == 0:
                    raise ValueError(
                        "No valid foreground region detected in the image."
                        if lang == "English"
                        else "有効なキャラクター領域が検出できませんでした。"
                    )

                k = min(vals["k_colors"], len(valid_pixels))
                if k == 1:
                    labels_flat = np.zeros((len(valid_pixels), 1), dtype=np.int32)
                    centers = np.mean(valid_pixels, axis=0, keepdims=True)
                else:
                    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 15, 0.5)
                    _, labels_flat, centers = cv2.kmeans(
                        valid_pixels, k, None, criteria, 10, cv2.KMEANS_PP_CENTERS
                    )

                labels = np.full((h_px, w_px), -1, dtype=int)
                labels[valid_mask] = labels_flat.flatten()
                centers = np.uint8(centers)

                counts = [int(np.sum(labels == i)) for i in range(k)]
                sorted_color_indices = np.argsort(counts)[::-1]

                group = doc.addObject("App::DocumentObjectGroup", "Image3D_ColorSegments")
                kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
                base_h = vals["height"]
                created_segments = 0

                for rank, color_idx in enumerate(sorted_color_indices):
                    pct = 30 + int(60 * (rank / float(max(k, 1))))
                    msg_seg = (
                        f"Extruding color segment [{rank+1}/{k}]..."
                        if lang == "English"
                        else f"色パーツ [{rank+1}/{k}] を立体化中..."
                    )
                    bar.update(pct, msg_seg)

                    mask = (labels == color_idx).astype(np.uint8) * 255
                    if np.sum(mask) == 0:
                        continue

                    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
                    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

                    contours, _ = cv2.findContours(
                        mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
                    )

                    segment_faces = []
                    for cnt in contours:
                        if cv2.contourArea(cnt) < 15:
                            continue

                        eps = 0.0012 * cv2.arcLength(cnt, True)
                        approx = cv2.approxPolyDP(cnt, eps, True)
                        if len(approx) < 3:
                            continue

                        pts = []
                        for p in approx:
                            v = FreeCAD.Vector(
                                float(p[0][0]) * scale,
                                float(h_px - p[0][1]) * scale,
                                0.0
                            )
                            if not pts or (v - pts[-1]).Length > 1e-4:
                                pts.append(v)

                        if len(pts) < 3:
                            continue
                        if (pts[0] - pts[-1]).Length > 1e-4:
                            pts.append(pts[0])
                        elif len(pts) < 4:
                            continue

                        try:
                            wire = Part.makePolygon(pts)
                            face = Part.Face(wire)
                            segment_faces.append(face)
                        except Exception:
                            pass

                    if not segment_faces:
                        continue

                    compound_face = Part.makeCompound(segment_faces)

                    z_offset = rank * 0.12
                    part_h = base_h + (rank * 0.05)

                    solid_seg = compound_face.extrude(FreeCAD.Vector(0, 0, part_h))
                    solid_seg.translate(FreeCAD.Vector(0, 0, z_offset))

                    color = centers[color_idx]
                    rgb_color = (
                        float(color[2]) / 255.0,
                        float(color[1]) / 255.0,
                        float(color[0]) / 255.0
                    )

                    obj_name = f"Segment_Color_{rank+1}"
                    seg_obj = doc.addObject("Part::Feature", obj_name)
                    seg_obj.Shape = solid_seg
                    seg_obj.ViewObject.ShapeColor = rgb_color
                    seg_obj.ViewObject.DisplayMode = "Shaded"
                    group.addObject(seg_obj)
                    created_segments += 1

                if created_segments == 0:
                    raise ValueError(
                        "No 3D segments could be generated from the contours."
                        if lang == "English"
                        else "輪郭から有効な3Dセグメントを生成できませんでした。"
                    )

                img_plane = doc.getObject("Tracing_Image_Guide")
                if img_plane:
                    height_mm = float(h_px) * scale
                    img_plane.Placement.Base = FreeCAD.Vector(
                        width_mm / 2.0, height_mm / 2.0, base_h + (k * 0.12) + 0.1
                    )

                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.SendMsgToActiveView("ViewFit")

            if lang == "English":
                QtWidgets.QMessageBox.information(
                    None,
                    "Success",
                    "Color-separated 3D segments have been generated successfully!"
                )
            else:
                QtWidgets.QMessageBox.information(
                    None,
                    "成功",
                    "キャラクターの輪郭に応じた色別3Dセグメント群が生成されました！"
                )

        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Image3D generation error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"An error occurred during processing:\n{str(e)}"
                if lang == "English"
                else f"処理中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Ring_MakeImage3D', Tool_MakeImage3D())
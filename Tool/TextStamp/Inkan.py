# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Inkan.py
import os
import math
import FreeCAD
import FreeCADGui
import Part
import Draft

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedInputDialog, translate_text
from Core.FontPicker import TextFontDialog
from Core.Language import get_language


class Tool_Inkan:
    def GetResources(self):
        ring_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(ring_dir, "icons", "p.png").replace('\\', '/')

        return {
            'Pixmap'  : icon_path,
            'MenuText': "印鑑・本格スタンプの作成",
            'ToolTip' : "文字や画像を自動スケールして彫り込み/凸成形します（進捗窓付き）"
        }

    def _ensure_image_libraries(self, lang):
        """OpenCV / NumPy の有無を確認し、可能なら自動インストール案内を表示する"""
        try:
            from Core.PackageInstaller import ensure_packages
            return ensure_packages([
                ("numpy", "numpy", "NumPy"),
                ("cv2", "opencv-python-headless", "OpenCV"),
            ])
        except ImportError:
            pass

        try:
            import cv2  # noqa: F401
            import numpy as np  # noqa: F401
            return True
        except ImportError:
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("ライブラリ不足", lang),
                translate_text(
                    "画像トレースには OpenCV が必要です。\n"
                    "FreeCADのPython環境に 'opencv-python' と 'numpy' をインストールしてください。",
                    lang
                )
            )
            return False

    def Activated(self):
        lang = get_language()

        types = [
            "丸印 (シンプルな円柱)",
            "角印 (シンプルな四角柱)",
            "丸スタンプ (持ち手付き)",
            "角スタンプ (持ち手付き)",
            "小判印 (伝統的な楕円型)",
            "八角印 (開運の八角柱)",
            "六角印 (亀甲の六角柱)"
        ]

        selected_type, ok1 = TranslatedInputDialog.getItem(
            None, "印鑑・スタンプ設計", "形状のタイプ:", types, 0, False
        )
        if not ok1:
            return

        trans_types = [translate_text(t, lang) for t in types]
        if selected_type in types:
            type_idx = types.index(selected_type)
        elif selected_type in trans_types:
            type_idx = trans_types.index(selected_type)
        else:
            type_idx = 0

        is_maru = type_idx in (0, 2)
        is_simple = type_idx in (0, 1, 4, 5, 6)

        if is_maru:
            size, ok2 = TranslatedInputDialog.getDouble(
                None, "寸法指定", "直径 (mm):", 15.0, 5.0, 150.0, 1
            )
            if not ok2:
                return
        elif type_idx == 4:  # 小判印
            size, ok2 = TranslatedInputDialog.getDouble(
                None, "寸法指定", "長径 / 縦幅 (mm):", 12.0, 5.0, 150.0, 1
            )
            if not ok2:
                return
        else:
            size, ok2 = TranslatedInputDialog.getDouble(
                None, "寸法指定", "一辺の幅 (mm):", 21.0, 5.0, 150.0, 1
            )
            if not ok2:
                return

        if is_simple:
            length, ok3 = TranslatedInputDialog.getDouble(
                None, "寸法指定", "印鑑の長さ/高さ (mm):", 60.0, 10.0, 150.0, 1
            )
            if not ok3:
                return

            edge_items = ["丸めない (シャープ)", "丸める (なめらか)"]
            edge_sel, ok4 = TranslatedInputDialog.getItem(
                None, "形状仕上げ", "天面（手で持つ側）の角処理:", edge_items, 0, False
            )
            if not ok4:
                return

            trans_edge_items = [translate_text(it, lang) for it in edge_items]
            if edge_sel in edge_items:
                fillet_top = (edge_items.index(edge_sel) == 1)
            elif edge_sel in trans_edge_items:
                fillet_top = (trans_edge_items.index(edge_sel) == 1)
            else:
                fillet_top = False
        else:
            length = 55.0
            fillet_top = False

        # 入力方法の選択（文字 or 画像）
        input_methods = ["文字を入力する", "画像ファイル (JPG/PNG) をトレース"]
        input_sel, ok_in = TranslatedInputDialog.getItem(
            None, "デザイン指定", "印面のデザインソース:", input_methods, 0, False
        )
        if not ok_in:
            return

        trans_input_methods = [translate_text(it, lang) for it in input_methods]
        if input_sel in input_methods:
            is_image_mode = (input_methods.index(input_sel) == 1)
        elif input_sel in trans_input_methods:
            is_image_mode = (trans_input_methods.index(input_sel) == 1)
        else:
            is_image_mode = False

        input_mode = "image" if is_image_mode else "text"
        input_data = ""
        font_path = ""

        if input_mode == "text":
            text_str, font_path, ok5 = TextFontDialog.get_text_and_font(
                FreeCADGui.getMainWindow(),
                translate_text("文字彫刻設定", lang),
                translate_text("彫り込む文字を入力（例: 印, 田中）:", lang)
            )
            if not ok5 or not text_str or not text_str.strip():
                return
            input_data = text_str.strip()
        else:
            if not self._ensure_image_libraries(lang):
                return

            img_path, _ = QtWidgets.QFileDialog.getOpenFileName(
                None, translate_text("画像を選択", lang), "", "Images (*.png *.jpg *.jpeg *.bmp)"
            )
            if not img_path:
                return
            input_data = img_path

        # 文字/画像の加工スタイル選択（凹 / 凸）
        carve_type_items = ["凹 (底に彫り込む)", "凸 (底から浮かせる)"]
        carve_type_sel, ok_type = TranslatedInputDialog.getItem(
            None, "文字/画像加工設定", "加工スタイル:", carve_type_items, 0, False
        )
        if not ok_type:
            return

        trans_carve_items = [translate_text(it, lang) for it in carve_type_items]
        if carve_type_sel in carve_type_items:
            is_emboss = (carve_type_items.index(carve_type_sel) == 1)
        elif carve_type_sel in trans_carve_items:
            is_emboss = (trans_carve_items.index(carve_type_sel) == 1)
        else:
            is_emboss = False

        depth_label = "凸の高さ (mm):" if is_emboss else "彫り込みの深さ (mm):"
        text_depth, ok6 = TranslatedInputDialog.getDouble(
            None, "深さ設定", depth_label, 1.0, 0.1, 5.0, 2
        )
        if not ok6:
            return

        self.create_and_carve_inkan(
            type_idx, size, length, fillet_top,
            input_mode, input_data, text_depth, is_emboss, lang, font_path
        )

    def _get_system_font(self, text_str=""):
        """入力文字（日本語有無）を考慮して利用可能なフォントパスを検索する"""
        needs_cjk = any(ord(ch) > 127 for ch in text_str)

        # このファイルは Ring/Tool/<分類>/ にあるため、3階層上が Ring フォルダ
        wb_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        fonts_dir = os.path.join(wb_dir, "fonts")

        bundled_fonts = []
        if os.path.exists(fonts_dir):
            for root, _, files in os.walk(fonts_dir):
                for f in sorted(files):
                    if f.lower().endswith(('.ttf', '.otf', '.ttc')):
                        bundled_fonts.append(os.path.join(root, f))

        cjk_keywords = (
            "jp", "japanese", "gothic", "mincho", "meiryo", "msgothic", "msmincho",
            "yu", "hiragino", "noto", "mplus", "kosugi", "sawarabi", "shippori",
            "zen", "biz", "kaisei", "klee", "mochiy", "yusei", "kiwi", "aoyagi", "kouzan"
        )

        cjk_candidates = [
            r"C:\Windows\Fonts\meiryo.ttc",
            r"C:\Windows\Fonts\msgothic.ttc",
            r"C:\Windows\Fonts\msmincho.ttc",
            r"C:\Windows\Fonts\YuGothM.ttc",
            r"C:\Windows\Fonts\BIZ-UDGothicR.ttc",
            "/System/Library/Fonts/Hiragino Sans GB.ttc",
            "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        ]
        latin_candidates = [
            r"C:\Windows\Fonts\arial.ttf",
            "/Library/Fonts/Arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]

        # 同梱フォントは標準の太さを優先する
        preferred = ("notosansjp-regular.ttf",) if needs_cjk else ("roboto-regular.ttf", "notosansjp-regular.ttf")

        def _priority(path):
            name = os.path.basename(path).lower()
            return preferred.index(name) if name in preferred else len(preferred)

        candidates = sorted(bundled_fonts, key=_priority)
        if needs_cjk:
            candidates = [
                p for p in candidates
                if any(kw in os.path.basename(p).lower() for kw in cjk_keywords)
            ]
        candidates += [p for p in cjk_candidates + latin_candidates if os.path.exists(p)]

        # 入力文字がすべて入っているフォントを選ぶ（珍しい漢字はパソコンのフォントで補う）
        for path in candidates:
            if self._font_supports_text(path, text_str):
                return path
        return candidates[0] if candidates else ""

    @staticmethod
    def _font_supports_text(font_path, text_str):
        """フォントに入力文字がすべて含まれるか。判定できない場合は True"""
        try:
            raw_font = QtGui.QRawFont(font_path, 16.0)
            if not raw_font.isValid():
                return True
            return all(raw_font.supportsCharacter(ord(ch)) for ch in text_str if not ch.isspace())
        except Exception:
            return True

    def _make_shapestring_compat(self, text_str, font_path, font_size):
        """FreeCAD 0.19?1.x / 26.x以降に対応するShapeString互換呼び出し"""
        fn = getattr(Draft, "make_shape_string", None) or getattr(Draft, "makeShapeString", None)
        if fn is None:
            return None

        for args in (
            (text_str, font_path, font_size),
            (text_str, font_path, font_size, 0),
        ):
            try:
                return fn(*args)
            except TypeError:
                continue

        for kwargs in (
            {"string": text_str, "font_file": font_path, "size": font_size},
            {"string": text_str, "fontfile": font_path, "size": font_size},
            {"String": text_str, "FontFile": font_path, "Size": font_size},
            {"Text": text_str, "FontFile": font_path, "Size": font_size},
        ):
            try:
                return fn(**kwargs)
            except TypeError:
                continue

        return None

    def _build_text_2d_shape(self, doc, text_str, font_path, font_size):
        """テキストの2Dシェイプを生成し、一時オブジェクトを確実に削除して返す"""
        ss_obj = None
        shape_2d = None
        try:
            ss_obj = self._make_shapestring_compat(text_str, font_path, font_size)
            if ss_obj is not None:
                if ss_obj.Shape.isNull():
                    if hasattr(ss_obj, "recompute"):
                        ss_obj.recompute()
                    if ss_obj.Shape.isNull():
                        doc.recompute()
                if not ss_obj.Shape.isNull():
                    shape_2d = ss_obj.Shape.copy()
        finally:
            if ss_obj is not None:
                try:
                    doc.removeObject(ss_obj.Name)
                except Exception:
                    pass

        if shape_2d is not None and not shape_2d.isNull() and len(shape_2d.Vertexes) > 0:
            return shape_2d

        # フォールバック: Part.makeWireString から直接面を生成
        try:
            wire_groups = Part.makeWireString(text_str, font_path, font_size, 0)
            faces = []
            for wires in wire_groups:
                if not wires:
                    continue
                try:
                    faces.append(Part.makeFace(wires, "Part::FaceMakerBullseye"))
                except Exception:
                    for w in wires:
                        try:
                            faces.append(Part.Face(w))
                        except Exception:
                            pass
            if faces:
                return Part.makeCompound(faces)
        except Exception:
            pass

        return None

    def _create_solid_from_image(self, img_path):
        """OpenCVを用いて最外郭(アウトライン)を抽出し、塗りつぶしFace複合体を生成する"""
        import cv2
        import numpy as np

        try:
            with open(img_path, "rb") as f:
                raw_bytes = f.read()
            if not raw_bytes:
                raise ValueError("空のファイルです。")
            img_array = np.asarray(bytearray(raw_bytes), dtype=np.uint8)
            img = cv2.imdecode(img_array, cv2.IMREAD_UNCHANGED)
        except Exception as e:
            raise ValueError(f"{translate_text('画像の読み込みに失敗しました', get_language())}: {e}") from e

        if img is None:
            raise ValueError("画像のデコードに失敗しました。ファイル形式を確認してください。")

        # 16bit / float 画像を 8bit uint8 へ正規化
        if img.dtype == np.uint16:
            img = (img >> 8).astype(np.uint8)
        elif img.dtype != np.uint8:
            img = cv2.normalize(img, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)

        # グレースケール(2D/1ch)・2ch・BGR(3ch)・BGRA(4ch)の安全な二値化
        if img.ndim == 2:
            thresh = (img < 190).astype(np.uint8) * 255
        elif img.ndim == 3:
            ch = img.shape[2]
            if ch == 1:
                thresh = (img[:, :, 0] < 190).astype(np.uint8) * 255
            elif ch == 2:
                gray, alpha = img[:, :, 0], img[:, :, 1]
                if np.min(alpha) < 255:
                    thresh = (alpha > 10).astype(np.uint8) * 255
                else:
                    thresh = (gray < 190).astype(np.uint8) * 255
            elif ch == 4 and np.min(img[:, :, 3]) < 255:
                thresh = (img[:, :, 3] > 10).astype(np.uint8) * 255
            else:
                gray = cv2.cvtColor(img[:, :, :3], cv2.COLOR_BGR2GRAY)
                thresh = (gray < 190).astype(np.uint8) * 255
        else:
            raise ValueError("未対応の画像チャンネル形式です。")

        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        thresh = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)

        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        faces = []
        if contours:
            for contour in contours:
                if cv2.contourArea(contour) < 20:
                    continue

                epsilon = 0.003 * cv2.arcLength(contour, True)
                approx = cv2.approxPolyDP(contour, epsilon, True)
                if len(approx) < 3:
                    continue

                pts = []
                for p in approx:
                    v = FreeCAD.Vector(float(p[0][0]), -float(p[0][1]), 0.0)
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
                    if not face.isNull():
                        faces.append(face)
                except Exception:
                    pass

        if not faces:
            raise ValueError(
                "画像から有効なシルエットを検出できませんでした。白地に黒描画の画像、または透過PNGをお試しください。"
            )

        return Part.makeCompound(faces)

    def _normalize_base_solid(self, shape):
        """
        Part.Solid(Compound) による 'Shape is not a shell' 例外を防止し、
        Compound / Shell / Solid のいずれからでも安全に有効なソリッド形状を取り出す
        """
        if shape is None or shape.isNull():
            raise ValueError("土台形状が空です。")

        if shape.ShapeType == "Solid":
            return shape

        solids = list(getattr(shape, "Solids", []))
        if len(solids) == 1:
            return solids[0]
        elif len(solids) > 1:
            try:
                fused = solids[0].multiFuse(solids[1:])
                if fused and not fused.isNull():
                    if len(fused.Solids) == 1:
                        return fused.Solids[0]
                    elif len(fused.Solids) > 1:
                        return fused
            except Exception:
                pass

            acc = solids[0]
            for s in solids[1:]:
                try:
                    acc = acc.fuse(s)
                except Exception:
                    pass
            return acc.Solids[0] if len(acc.Solids) == 1 else acc

        shells = list(getattr(shape, "Shells", []))
        if shells:
            made_solids = []
            for sh in shells:
                try:
                    made_solids.append(Part.makeSolid(sh))
                except Exception:
                    pass
            if len(made_solids) == 1:
                return made_solids[0]
            elif len(made_solids) > 1:
                acc = made_solids[0]
                for s in made_solids[1:]:
                    try:
                        acc = acc.fuse(s)
                    except Exception:
                        pass
                return acc

        if getattr(shape, "Faces", None):
            return Part.makeSolid(Part.makeShell(shape.Faces))

        return shape

    def _extrude_and_unify_design(self, shape_2d, extrude_height):
        """2Dデザイン形状を押し出し、文字の画同士の重なり（自己交差）を解消する"""
        ext_vec = FreeCAD.Vector(0, 0, extrude_height)
        raw_ext = None

        try:
            if hasattr(shape_2d, "Faces") and shape_2d.Faces:
                raw_ext = shape_2d.extrude(ext_vec)
            elif hasattr(shape_2d, "Wires") and shape_2d.Wires:
                face = Part.makeFace(shape_2d.Wires, "Part::FaceMakerBullseye")
                raw_ext = face.extrude(ext_vec)
        except Exception:
            raw_ext = None

        if raw_ext is None or raw_ext.isNull():
            raw_ext = shape_2d.extrude(ext_vec)

        solids = list(getattr(raw_ext, "Solids", []))
        if not solids and getattr(raw_ext, "Shells", None):
            for sh in raw_ext.Shells:
                try:
                    solids.append(Part.makeSolid(sh))
                except Exception:
                    pass

        if len(solids) <= 1:
            return solids[0] if len(solids) == 1 else raw_ext

        try:
            unified = solids[0].multiFuse(solids[1:])
            if unified and not unified.isNull() and len(unified.Solids) > 0:
                return unified
        except Exception:
            pass

        return Part.makeCompound(solids)

    def create_and_carve_inkan(
        self, type_idx, size, length, fillet_top,
        input_mode, input_data, text_depth, is_emboss, lang, font_path=""
    ):
        if input_mode == "text":
            font_path = font_path or self._get_system_font(input_data)
            if not font_path:
                QtWidgets.QMessageBox.critical(
                    None,
                    translate_text("エラー", lang),
                    translate_text("利用可能なフォントファイルが見つかりません。", lang)
                )
                return
            label_suffix = input_data
        else:
            font_path = ""
            label_suffix = "Image"

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("InkanDesign")
        doc.openTransaction("CreateInkan")

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("印鑑・スタンプ生成", lang),
                    initial_text=translate_text("処理を準備中...", lang)
                )

                bar.update(15, translate_text("1/3: 土台ソリッドを構築中...", lang))

                r_base = size / 2.0
                is_stamp = type_idx in (2, 3)
                h_base = 8.0 if is_stamp else length

                if type_idx == 0:  # 丸印
                    base_shape = Part.makeCylinder(r_base, length)
                    label = f"Inkan_Maru_{label_suffix}"
                elif type_idx == 1:  # 角印
                    half_s = size / 2.0
                    p_start = FreeCAD.Vector(-half_s, -half_s, 0)
                    base_shape = Part.makeBox(size, size, length, p_start)
                    label = f"Inkan_Kaku_{label_suffix}"
                elif type_idx == 4:  # 小判印（長径をY軸＝縦向きに配置）
                    rx = size * 0.35
                    ry = size * 0.50
                    ellipse_geom = Part.Ellipse(FreeCAD.Vector(0, 0, 0), ry, rx)
                    ellipse_edge = ellipse_geom.toShape()
                    ellipse_edge.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 90)
                    wire = Part.Wire([ellipse_edge])
                    face = Part.Face(wire)
                    base_shape = face.extrude(FreeCAD.Vector(0, 0, length))
                    label = f"Inkan_Koban_{label_suffix}"
                elif type_idx == 5:  # 八角印
                    r_oct = size / 2.0
                    pts_oct = []
                    for k in range(8):
                        ang = math.pi / 8.0 + k * math.pi / 4.0
                        pts_oct.append(
                            FreeCAD.Vector(r_oct * math.cos(ang), r_oct * math.sin(ang), 0)
                        )
                    pts_oct.append(pts_oct[0])
                    wire_oct = Part.makePolygon(pts_oct)
                    face_oct = Part.Face(wire_oct)
                    base_shape = face_oct.extrude(FreeCAD.Vector(0, 0, length))
                    label = f"Inkan_Hakkaku_{label_suffix}"
                elif type_idx == 6:  # 六角印
                    r_hex = size / 2.0
                    pts_hex = []
                    for k in range(6):
                        ang = math.pi / 6.0 + k * math.pi / 3.0
                        pts_hex.append(
                            FreeCAD.Vector(r_hex * math.cos(ang), r_hex * math.sin(ang), 0)
                        )
                    pts_hex.append(pts_hex[0])
                    wire_hex = Part.makePolygon(pts_hex)
                    face_hex = Part.Face(wire_hex)
                    base_shape = face_hex.extrude(FreeCAD.Vector(0, 0, length))
                    label = f"Inkan_Rokkaku_{label_suffix}"
                else:  # スタンプ各種（持ち手付き）
                    pts = [
                        FreeCAD.Vector(0, 0, 0),
                        FreeCAD.Vector(r_base, 0, 0),
                        FreeCAD.Vector(r_base, 0, h_base),
                        FreeCAD.Vector(r_base * 0.8, 0, h_base + 3.0),
                        FreeCAD.Vector(r_base * 0.4, 0, length * 0.35),
                        FreeCAD.Vector(r_base * 0.75, 0, length * 0.75),
                        FreeCAD.Vector(r_base * 0.6, 0, length * 0.95),
                        FreeCAD.Vector(0, 0, length)
                    ]

                    edges = [
                        Part.makeLine(pts[0], pts[1]),
                        Part.makeLine(pts[1], pts[2])
                    ]

                    curve = Part.BSplineCurve()
                    curve.buildFromPoles(pts[2:8])
                    edges.append(curve.toShape())
                    edges.append(Part.makeLine(pts[7], pts[0]))

                    profile_face = Part.Face(Part.Wire(edges))
                    handle_shape = profile_face.revolve(
                        FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360
                    )

                    if type_idx == 3:  # 角スタンプ
                        half_s = size / 2.0
                        box_base = Part.makeBox(
                            size, size, h_base, FreeCAD.Vector(-half_s, -half_s, 0)
                        )
                        cutter_cyl = Part.makeCylinder(r_base + 2.0, h_base)
                        upper_handle = handle_shape.cut(cutter_cyl)
                        base_shape = box_base.fuse(upper_handle)
                        label = f"Stamp_Kaku_{label_suffix}"
                    else:  # 丸スタンプ
                        base_shape = handle_shape
                        label = f"Stamp_Maru_{label_suffix}"

                    # アタリ（上下目印）：文字の上側(+Y)の段差肩部へ確実に食い込ませて結合
                    try:
                        marker_r = max(0.9, size * 0.055)
                        marker = Part.makeSphere(marker_r)
                        marker.translate(FreeCAD.Vector(0, r_base * 0.86, h_base + 1.5))
                        base_shape = base_shape.fuse(marker)
                    except Exception:
                        pass

                if fillet_top and type_idx in (0, 1, 4, 5, 6):
                    edges_to_fillet = []
                    for e in base_shape.Edges:
                        bb = e.BoundBox
                        if abs(bb.ZMin - length) < 0.01 and abs(bb.ZMax - length) < 0.01:
                            edges_to_fillet.append(e)
                    if edges_to_fillet:
                        fillet_r = min(1.0, size * 0.15, length * 0.15)
                        try:
                            base_shape = base_shape.makeFillet(fillet_r, edges_to_fillet)
                        except Exception:
                            pass

                base_shape = base_shape.removeSplitter()

                bar.update(45, translate_text("2/3: デザインのサイズを自動計測して3D最適化中...", lang))

                if input_mode == "text":
                    temp_size = 10.0
                    probe_shape = self._build_text_2d_shape(doc, input_data, font_path, temp_size)
                    if probe_shape is None or probe_shape.isNull():
                        raise RuntimeError("テキストから有効な文字輪郭を生成できませんでした。")
                    temp_bbox = probe_shape.BoundBox
                else:
                    comp_shape = self._create_solid_from_image(input_data)
                    temp_bbox = comp_shape.BoundBox

                temp_width = max(temp_bbox.XMax - temp_bbox.XMin, 0.1)
                temp_height = max(temp_bbox.YMax - temp_bbox.YMin, 0.1)

                # 自動スケール計算
                if type_idx in (0, 2):  # 丸印・丸スタンプ
                    diag = math.sqrt(temp_width**2 + temp_height**2)
                    scale = (size * 0.70) / diag
                elif type_idx == 4:  # 小判印（X短径 0.35*size, Y長径 0.50*size）
                    a_safe = (size * 0.35) * 0.75
                    b_safe = (size * 0.50) * 0.75
                    scale = 1.0 / math.sqrt(
                        ((temp_width / 2.0) / a_safe)**2 + ((temp_height / 2.0) / b_safe)**2
                    )
                elif type_idx in (5, 6):  # 八角印・六角印
                    diag = math.sqrt(temp_width**2 + temp_height**2)
                    scale = (size * 0.65) / diag
                else:  # 角印・角スタンプ
                    scale = min((size * 0.70) / temp_width, (size * 0.70) / temp_height)

                bar.update(60, translate_text("デザインを立体ソリッド化中...", lang))

                # 凹モード時に土台を突き抜けないよう安全上限を適用
                eff_depth = text_depth if is_emboss else min(text_depth, max(0.2, h_base - 1.0))
                overlap = 0.1
                extrude_h = eff_depth + overlap

                if input_mode == "text":
                    optimized_font_size = temp_size * scale
                    scaled_2d = self._build_text_2d_shape(
                        doc, input_data, font_path, optimized_font_size
                    )
                    if scaled_2d is None or scaled_2d.isNull():
                        raise RuntimeError("スケール調整後の文字形状生成に失敗しました。")
                    design_solid = self._extrude_and_unify_design(scaled_2d, extrude_h)
                else:
                    mat = FreeCAD.Matrix()
                    mat.scale(scale, scale, 1.0)
                    scaled_comp = comp_shape.transformGeometry(mat)
                    design_solid = self._extrude_and_unify_design(scaled_comp, extrude_h)

                design_bbox = design_solid.BoundBox
                design_center_x = (design_bbox.XMax + design_bbox.XMin) / 2.0
                design_center_y = (design_bbox.YMax + design_bbox.YMin) / 2.0

                # 現在の design_solid は Z = [0, eff_depth + overlap]
                # ・凸 (is_emboss=True) : Z = [-eff_depth, +overlap] へ移動（底面から下へ eff_depth 突出）
                # ・凹 (is_emboss=False): Z = [-overlap, +eff_depth] へ移動（底面から中へ eff_depth 彫り込み）
                z_shift = (-eff_depth - design_bbox.ZMin) if is_emboss else (-overlap - design_bbox.ZMin)
                design_solid.translate(
                    FreeCAD.Vector(-design_center_x, -design_center_y, z_shift)
                )

                if is_emboss:
                    bar.update(80, translate_text("3/3: 土台にデザインをブーリアン結合(凸)中...", lang))
                else:
                    bar.update(80, translate_text("3/3: 土台からデザインをブーリアン減算(凹)中...", lang))

                # Part.Solid(Compound) を呼ばず、安全に正規化してからブーリアン演算を実行
                base_solid = self._normalize_base_solid(base_shape)

                final_inkan_shape = None
                try:
                    if is_emboss:
                        final_inkan_shape = base_solid.fuse(design_solid)
                    else:
                        final_inkan_shape = base_solid.cut(design_solid)
                except Exception:
                    final_inkan_shape = None

                # 一括演算に失敗した場合は個別ソリッドごとに順次フォールバック
                if final_inkan_shape is None or final_inkan_shape.isNull() or len(final_inkan_shape.Solids) == 0:
                    sub_solids = list(getattr(design_solid, "Solids", []))
                    if not sub_solids:
                        raise RuntimeError("デザイン形状に有効なソリッドが含まれていません。")
                    acc = base_solid
                    for sub_s in sub_solids:
                        acc = acc.fuse(sub_s) if is_emboss else acc.cut(sub_s)
                    final_inkan_shape = acc

                final_inkan_shape = final_inkan_shape.removeSplitter()

                bar.update(95, translate_text("印鑑オブジェクトの描画色を仕上げ中...", lang))
                obj = doc.addObject("Part::Feature", label)
                obj.Shape = final_inkan_shape

                obj.ViewObject.ShapeColor = (0.92, 0.88, 0.80)
                obj.ViewObject.LineColor = (0.20, 0.20, 0.20)
                obj.ViewObject.LineWidth = 1.5
                obj.ViewObject.DisplayMode = "Flat Lines"

                bar.update(100, translate_text("画面を更新しています...", lang))

            doc.commitTransaction()
            doc.recompute()
            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Inkan creation error: {str(e)}\n")
            err_title = "Processing Error" if lang == "English" else "加工エラー"
            err_msg = (
                f"Failed to generate stamp model.\nDetails: {translate_text(str(e), lang)}"
                if lang == "English"
                else f"印鑑・スタンプの生成に失敗しました。\n詳細: {str(e)}"
            )
            QtWidgets.QMessageBox.warning(None, err_title, err_msg)


FreeCADGui.addCommand('Ring_Inkan', Tool_Inkan())
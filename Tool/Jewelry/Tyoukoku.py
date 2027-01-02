# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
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
from Core.Language import get_language, tr as _t
from Core.SignArt import nest
from Core.TextShape import face_of, whole_faces
from Core.Tidy import sound


class Tool_Tyoukoku:
    def GetResources(self):
        ring_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(ring_dir, "icons", "tyoukoku.png").replace('\\', '/')

        return {
            'Pixmap'  : icon_path,
            'MenuText': "内面刻印（左から右）",
            'ToolTip' : "ひらがな・カタカナ・漢字・英数字をリングの内壁に彫刻します（進捗窓付き）"
        }

    def _is_valid_solid(self, obj):
        return (
            hasattr(obj, "Shape")
            and obj.Shape is not None
            and not obj.Shape.isNull()
            and hasattr(obj.Shape, "Solids")
            and len(obj.Shape.Solids) > 0
        )

    def _resolve_target_ring(self, doc, lang):
        """選択中のリングを最優先で取得し、未選択時は自動検出またはリスト選択を行う"""
        sel = FreeCADGui.Selection.getSelection()
        if sel:
            for obj in sel:
                if self._is_valid_solid(obj):
                    return obj

            msg = (
                _t("選択されたオブジェクトは刻印可能な立体モデルではありません。", "The selected object is not a valid solid model for engraving.")
            )
            QtWidgets.QMessageBox.warning(None, translate_text("エラー", lang), msg)
            return None

        ignore_prefixes = ("GL_Ground_Plane", "Axis_", "CardboardBox_for_", "Slice_Path_Preview")
        solid_objs = [
            o for o in doc.Objects
            if self._is_valid_solid(o) and not o.Name.startswith(ignore_prefixes)
        ]

        ring_candidates = [
            o for o in solid_objs
            if ("Size" in o.Label or "Ring" in o.Name or "Ring" in o.Label)
        ]
        candidates = ring_candidates if ring_candidates else solid_objs

        if not candidates:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("エラー", lang),
                translate_text("刻印対象となるリングモデルが見つかりません。", lang)
            )
            return None

        if len(candidates) == 1:
            return candidates[0]

        items = [f"{idx + 1}: {o.Label} ({o.Name})" for idx, o in enumerate(candidates)]
        dlg_title = _t("刻印対象の選択", "Select Target Ring")
        dlg_label = _t("刻印するリングを選択してください:", "Select a ring to engrave:")

        choice, ok = QtWidgets.QInputDialog.getItem(
            None, dlg_title, dlg_label, items, len(items) - 1, False
        )
        if not ok or not choice:
            return None

        sel_idx = items.index(choice)
        return candidates[sel_idx]

    def _slice_min_radius(self, local_shape, cx, cy, z_pos):
        """指定高さ z_pos で水平スライスし、回転中心からの最小内壁半径を返す"""
        try:
            slice_wires = local_shape.slice(FreeCAD.Vector(0, 0, 1), z_pos)
            dists = []
            for wire in slice_wires:
                for edge in wire.Edges:
                    try:
                        pts = edge.discretize(Number=64)
                    except Exception:
                        pts = [v.Point for v in edge.Vertexes]
                    for pt in pts:
                        dists.append(math.hypot(pt.x - cx, pt.y - cy))

            valid_dists = [d for d in dists if d > 0.5]
            if valid_dists:
                return min(valid_dists)
        except Exception:
            pass
        return None

    def _detect_ring_geometry(self, local_shape, font_size=1.2):
        """
        ローカル座標系のリング形状から、回転軸中心 (cx, cy, cz) と
        文字高さ帯における内壁の最小半径・最大半径を計測する
        """
        horiz_circles = []
        for edge in local_shape.Edges:
            try:
                curve = edge.Curve
                if isinstance(curve, Part.Circle) and abs(curve.Axis.z) > 0.99:
                    horiz_circles.append((curve.Radius, curve.Center))
            except Exception:
                continue

        bbox = local_shape.BoundBox
        if horiz_circles:
            min_r = min(r for r, _ in horiz_circles)
            inner_circles = [c for r, c in horiz_circles if r <= min_r + 0.6]
            cx = sum(c.x for c in inner_circles) / len(inner_circles)
            cy = sum(c.y for c in inner_circles) / len(inner_circles)
            cz = sum(c.z for c in inner_circles) / len(inner_circles)
        else:
            cx, cy, cz = bbox.Center.x, bbox.Center.y, bbox.Center.z

        # 中央および文字の上下端付近をスライスして内甲丸の湾曲も考慮
        dz = min(font_size * 0.38, max(bbox.ZLength * 0.30, 0.05))
        sample_radii = []
        for z_test in (cz, cz - dz, cz + dz):
            r_val = self._slice_min_radius(local_shape, cx, cy, z_test)
            if r_val is not None:
                sample_radii.append(r_val)

        if sample_radii:
            r_inner_min = min(sample_radii)
            r_inner_surface = max(sample_radii)
        else:
            try:
                v_dists = [
                    math.hypot(v.Point.x - cx, v.Point.y - cy)
                    for v in local_shape.Vertexes
                ]
                valid_v_dists = [d for d in v_dists if d > 0.5]
                r_inner_min = min(valid_v_dists) if valid_v_dists else 8.0
            except Exception:
                r_inner_min = 8.0
            r_inner_surface = r_inner_min

        return r_inner_min, r_inner_surface, FreeCAD.Vector(cx, cy, cz)

    def _get_system_font(self, text_str=""):
        """入力文字（日本語有無）を考慮したクロスプラットフォーム動的フォント検索"""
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
            "zen", "biz", "kaisei", "klee", "mochiy", "yusei", "kiwi"
        )

        cjk_os_candidates = [
            r"C:\Windows\Fonts\meiryo.ttc",
            r"C:\Windows\Fonts\msgothic.ttc",
            r"C:\Windows\Fonts\YuGothM.ttc",
            r"C:\Windows\Fonts\YuGothR.ttc",
            r"C:\Windows\Fonts\BIZ-UDGothicR.ttc",
            "/System/Library/Fonts/Hiragino Sans GB.ttc",
            "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        ]

        latin_os_candidates = [
            r"C:\Windows\Fonts\arialbd.ttf",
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
        candidates += [p for p in cjk_os_candidates + latin_os_candidates if os.path.exists(p)]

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

    def _make_shapestring_compat(self, char, font_path, font_size):
        """FreeCAD 0.19?1.x / 26.x以降すべての引数仕様に対応するShapeString呼び出し"""
        fn = getattr(Draft, "make_shape_string", None) or getattr(Draft, "makeShapeString", None)
        if fn is None:
            return None

        # 1. 位置引数での呼び出し（引数名 String / string の変更に影響されない）
        for args in (
            (char, font_path, font_size),
            (char, font_path, font_size, 0),
        ):
            try:
                return fn(*args)
            except TypeError:
                continue

        # 2. 各バージョンのキーワード引数フォールバック
        for kwargs in (
            {"string": char, "font_file": font_path, "size": font_size},
            {"string": char, "fontfile": font_path, "size": font_size},
            {"String": char, "FontFile": font_path, "Size": font_size},
        ):
            try:
                return fn(**kwargs)
            except TypeError:
                continue

        return None

    def _build_char_shape_2d(self, doc, char, font_path, font_size):
        """1文字分の2Dシェイプを生成する（Draft ShapeString ＋ Part.makeWireString フォールバック）"""
        ss_temp = None
        c_shape = None
        try:
            ss_temp = self._make_shapestring_compat(char, font_path, font_size)
            if ss_temp is not None:
                if ss_temp.Shape.isNull():
                    if hasattr(ss_temp, "recompute"):
                        ss_temp.recompute()
                    if ss_temp.Shape.isNull():
                        doc.recompute()
                if not ss_temp.Shape.isNull():
                    c_shape = ss_temp.Shape.copy()
        finally:
            if ss_temp is not None:
                try:
                    doc.removeObject(ss_temp.Name)
                except Exception:
                    pass

        if c_shape is not None and not c_shape.isNull() and len(c_shape.Vertexes) > 0:
            faces = whole_faces(char, font_path, c_shape)
            return Part.makeCompound(faces) if faces else c_shape

        # 最終フォールバック: Part.makeWireString から直接面を構築
        try:
            wire_groups = Part.makeWireString(char, font_path, font_size, 0)
            faces = []
            for wires in wire_groups:
                if not wires:
                    continue
                try:
                    f = Part.makeFace(wires, "Part::FaceMakerBullseye")
                    faces.append(f)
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

    @staticmethod
    def _straight_solids(shape_2d, extrude_len):
        """文字の輪郭を短い直線に直してから押し出す。[立体, ...]"""
        def _points(wire):
            points = [(p.x, p.y) for p in wire.discretize(Deflection=0.004)]
            if len(points) > 2 and math.dist(points[0], points[-1]) < 1e-6:
                points.pop()
            return points
        if shape_2d.Faces:
            groups = [(_points(f.OuterWire), [_points(w) for w in f.Wires if not w.isSame(f.OuterWire)]) for f in shape_2d.Faces]
        else:
            groups = nest([_points(w) for w in shape_2d.Wires])
        return [face_of(outer, [h for h in holes if len(h) > 2]).extrude(FreeCAD.Vector(0, 0, extrude_len)) for outer, holes in groups if len(outer) > 2]

    def _extrude_glyph_solid(self, shape_2d, extrude_len):
        """2D文字シェイプをソリッド押し出しし、複数画の自己交差を融合して解消する"""
        ext_vec = FreeCAD.Vector(0, 0, extrude_len)
        char_shape = None

        try:
            if hasattr(shape_2d, "Faces") and shape_2d.Faces:
                char_shape = shape_2d.extrude(ext_vec)
            elif hasattr(shape_2d, "Wires") and shape_2d.Wires:
                face = Part. makeFace(shape_2d.Wires, "Part::FaceMakerBullseye")
                char_shape = face.extrude(ext_vec)
        except Exception:
            pass

        if char_shape is None or char_shape.isNull():
            char_shape = shape_2d.extrude(ext_vec)

        if hasattr(char_shape, "Solids") and len(char_shape.Solids) > 1:
            solids = char_shape.Solids
            try:
                fused = solids[0].multiFuse(solids[1:])
                if fused and not fused.isNull() and len(fused.Solids) > 0:
                    return fused
            except Exception:
                acc = solids[0]
                for s in solids[1:]:
                    try:
                        acc = acc.fuse(s)
                    except Exception:
                        pass
                return acc

        return char_shape

    def Activated(self):
        lang = get_language()
        doc = FreeCAD.activeDocument()
        if not doc:
            QtWidgets.QMessageBox.information(
                None,
                translate_text("通知", lang),
                translate_text("アクティブなドキュメントがありません。", lang)
            )
            return

        ring_obj = self._resolve_target_ring(doc, lang)
        if not ring_obj:
            return

        default_txt = _t("拓也 to 結衣", "Takuya to Yui")
        text, font_path, ok1 = TextFontDialog.get_text_and_font(
            FreeCADGui.getMainWindow(),
            translate_text("刻印設定", lang),
            translate_text("彫る文字 (日本語対応):", lang),
            default_txt
        )
        if not ok1 or not text or not text.strip():
            return

        font_size, ok2 = TranslatedInputDialog.getDouble(
            None, "寸法指定", "文字の大きさ (mm):", 1.2, 0.1, 10.0, 2
        )
        if not ok2:
            return

        depth, ok3 = TranslatedInputDialog.getDouble(
            None, "寸法指定", "彫刻の深さ (mm):", 0.3, 0.01, 2.0, 2
        )
        if not ok3:
            return

        # Placementを解除したローカル形状で正確な中心と文字高さ帯の内壁半径を取得
        local_probe = ring_obj.Shape.copy()
        local_probe.Placement = FreeCAD.Placement()
        r_inner_min, r_inner_surface, ring_center = self._detect_ring_geometry(local_probe, font_size)

        self.execute_engrave(
            doc, ring_obj, text, font_size, depth,
            r_inner_min, r_inner_surface, ring_center, lang, font_path
        )

    def execute_engrave(
        self, doc, ring_obj, text_str, font_size, depth,
        r_inner_min, r_inner_surface, ring_center, lang, font_path=""
    ):
        font_path = font_path or self._get_system_font(text_str)
        if not font_path:
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                translate_text("利用可能なフォントが見つかりません。", lang)
            )
            return

        doc.openTransaction("EngraveTextOnRing")

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("内面刻印処理", lang),
                    initial_text=translate_text("OSの日本語フォントを探しています...", lang)
                )

                glyph_items = []
                y_mins = []
                y_maxs = []
                letter_spacing = font_size * 0.12

                # 1. 各文字の2D形状生成と幅・共通ベースライン計測
                for char in text_str:
                    if char == "\u3000":  # 全角スペース
                        glyph_items.append({
                            'char': char, 'shape_2d': None,
                            'width': font_size * 0.85, 'center_x': 0.0
                        })
                    elif char in (" ", "\t"):  # 半角スペース・タブ
                        glyph_items.append({
                            'char': char, 'shape_2d': None,
                            'width': font_size * 0.50, 'center_x': 0.0
                        })
                    else:
                        c_shape = self._build_char_shape_2d(doc, char, font_path, font_size)
                        if c_shape is not None and not c_shape.isNull() and len(c_shape.Vertexes) > 0:
                            bbox = c_shape.BoundBox
                            w = bbox.XMax - bbox.XMin
                            if w < font_size * 0.15:
                                w = font_size * 0.40
                            cx_char = (bbox.XMax + bbox.XMin) / 2.0
                            y_mins.append(bbox.YMin)
                            y_maxs.append(bbox.YMax)
                            glyph_items.append({
                                'char': char, 'shape_2d': c_shape,
                                'width': w, 'center_x': cx_char
                            })
                        else:
                            glyph_items.append({
                                'char': char, 'shape_2d': None,
                                'width': font_size * 0.50, 'center_x': 0.0
                            })

                if not y_mins:
                    raise ValueError(
                        _t("入力された文字から有効な刻印形状を生成できませんでした。", "Could not generate valid 3D character shapes from the input text.")
                    )

                global_center_y = (max(y_maxs) + min(y_mins)) / 2.0

                # 円周上の可変ピッチ角度計算
                char_angles = []
                total_angle = 0.0
                pitch_radius = max(r_inner_min, 1.0)
                for item in glyph_items:
                    ang = math.degrees((item['width'] + letter_spacing) / pitch_radius)
                    char_angles.append(ang)
                    total_angle += ang

                current_angle = (total_angle / 2.0) - (char_angles[0] / 2.0)

                # カッターの外側到達半径 (r_cut_outer) と空洞側開始半径 (r_cut_inner)
                inner_clearance = min(0.25, max(0.08, r_inner_min * 0.05))
                r_cut_outer = r_inner_surface + depth
                r_cut_inner = r_inner_min - inner_clearance
                extrude_len = r_cut_outer - r_cut_inner

                cutter_list = []
                spots = []                       # 文字ごとの (平らな形, 置く角度)。うまく彫れない文字を作り直すときに使う
                total_chars = len(glyph_items)

                # 2. 各文字のソリッド化と内壁への配置
                for i, item in enumerate(glyph_items):
                    if total_chars > 0:
                        loop_percent = int(15 + (65 * (i / total_chars)))
                        msg_progress = (
                            _t(f"立体文字を生成・内壁に配置中 ({i+1}/{total_chars}文字)...", f"Engraving character ({i+1}/{total_chars})...")
                        )
                        bar.update(loop_percent, msg_progress)

                    c_shape = item['shape_2d']
                    if c_shape is not None:
                        shape_2d = c_shape.copy()
                        shape_2d.translate(FreeCAD.Vector(-item['center_x'], -global_center_y, 0.0))

                        spots.append((shape_2d, current_angle))
                        char_solid = self._extrude_glyph_solid(shape_2d, extrude_len)
                        if char_solid is not None and not char_solid.isNull():
                            # 回転により文字の上(+Y)を+Zへ、右(+X)を-Yへ、押し出し(+Z)を-X方向([-extrude_len, 0])へ向ける
                            char_solid.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(1, 0, 0), 90)
                            char_solid.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), -90)

                            # +X方向へ r_cut_outer 移動し、[r_cut_inner, r_cut_outer] の範囲で地金側へ食い込ませる
                            char_solid.translate(FreeCAD.Vector(r_cut_outer, 0.0, 0.0))

                            # 円周角度へ回転し、リング中心座標へ配置
                            char_solid.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), current_angle)
                            if ring_center.Length > 1e-6:
                                char_solid.translate(ring_center)

                            cutter_list.append(char_solid)

                    if i < total_chars - 1:
                        current_angle -= (char_angles[i] / 2.0 + char_angles[i + 1] / 2.0)

                bar.update(82, translate_text("全文字を結合（コンパウンド作成）中...", lang))

                if cutter_list:
                    if len(cutter_list) == 1:
                        engraver = cutter_list[0]
                    else:
                        try:
                            engraver = cutter_list[0].multiFuse(cutter_list[1:])
                            if engraver.isNull() or len(engraver.Solids) == 0:
                                engraver = Part.makeCompound(cutter_list)
                        except Exception:
                            engraver = Part.makeCompound(cutter_list)

                    bar.update(90, translate_text("リング内壁から文字データを減算（ブーリアンCut）中...", lang))

                    orig_placement = ring_obj.Placement.copy()
                    local_ring_shape = ring_obj.Shape.copy()
                    local_ring_shape.Placement = FreeCAD.Placement()

                    # 文字のまん中と、リングの継ぎ目の線が重なると形が崩れる。回しても同じ形のリングなら、継ぎ目を反対側へ回してから彫る
                    turned = local_ring_shape.copy()
                    turned.rotate(ring_center, FreeCAD.Vector(0, 0, 1), 180)
                    if abs(turned.common(local_ring_shape).Volume - local_ring_shape.Volume) < 1e-4 * local_ring_shape.Volume:
                        local_ring_shape = turned

                    def _letter_by_letter():
                        """文字を短い直線の輪郭で作り直し、1つずつ彫る。崩れる文字は、ほんの少しずらしてみる"""
                        made = local_ring_shape
                        for flat, angle in spots:
                            for solid in self._straight_solids(flat, extrude_len):
                                for more in (0.0, 0.05, -0.05, 0.11, -0.11):
                                    one = solid.copy()
                                    one.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(1, 0, 0), 90)
                                    one.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), -90)
                                    one.translate(FreeCAD.Vector(r_cut_outer, 0.0, 0.0))
                                    one.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), angle + more)
                                    one.translate(ring_center)
                                    cand = made.cut(one)
                                    if sound(cand) and made.Volume - 1.05 * abs(one.Volume) < cand.Volume <= made.Volume:
                                        made = cand
                                        break
                                else:
                                    return None
                        return made

                    def _one_by_one():
                        made = local_ring_shape
                        for c_solid in cutter_list:
                            made = made.cut(c_solid)
                        return made

                    def _right(shape):
                        """崩れがなく、彫った量も正しいか"""
                        return sound(shape) and local_ring_shape.Volume - 1.05 * sum(abs(c.Volume) for c in cutter_list) < shape.Volume < local_ring_shape.Volume

                    result_shape = spare = None
                    for way in (lambda: local_ring_shape.cut(engraver), lambda: local_ring_shape.cut(cutter_list), _one_by_one, _letter_by_letter, lambda: local_ring_shape.cut(cutter_list, 1e-4)):
                        try:
                            made = way()
                        except Exception:
                            continue
                        if _right(made):
                            result_shape = made
                            break
                        if spare is None and made is not None and not made.isNull() and made.Solids:
                            spare = made
                    result_shape = result_shape or spare

                    if result_shape is None or result_shape.isNull() or len(result_shape.Solids) == 0:
                        raise RuntimeError(
                            _t("ブーリアン減算に失敗しました。文字サイズや彫刻の深さを確認してください。", "Boolean cut failed. Please check font size and engraving depth.")
                        )

                    result_shape.Placement = orig_placement
                    ring_obj.Shape = result_shape
                    ring_obj.Placement = orig_placement

                bar.update(100, translate_text("画面を更新しています...", lang))

            doc.commitTransaction()
            doc.recompute()
            if FreeCADGui.activeView():
                FreeCADGui.Selection.clearSelection()

        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Engraving error: {str(e)}\n")
            err_title = _t("エラー", "Error")
            err_msg = (
                _t(f"刻印処理中にエラーが発生しました:\n{str(e)}", f"An error occurred during engraving:\n{str(e)}")
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Ring_Tyoukoku', Tool_Tyoukoku())
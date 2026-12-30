# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language


def _fit_width(poles, half_width, movable):
    """制御点で作る曲線は、制御点まで届かず細くなる。いちばん太い所が half_width になるまで、
    movable 番目の制御点の x を広げる"""
    poles = [FreeCAD.Vector(p) for p in poles]
    for _ in range(12):
        curve = Part.BSplineCurve()
        curve.buildFromPoles(poles)
        u0, u1 = curve.FirstParameter, curve.LastParameter
        widest = max(curve.value(u0 + (u1 - u0) * i / 160.0).x for i in range(161))
        if widest <= 1e-6 or abs(widest - half_width) < half_width * 0.001:
            break
        for i in movable:
            poles[i].x *= half_width / widest
    return poles


def _uki_poles(type_idx, L, W, hole_r, is_hollow, wall_t):
    """ウキの種類と穴径・肉厚に応じた外形Bスプライン制御点リストを生成する"""
    r_max = W / 2.0

    # [1] どんぐりウキ
    if type_idx == 0:
        return [
            FreeCAD.Vector(0, 0, 0),
            FreeCAD.Vector(r_max * 0.40, 0, L * 0.15),
            FreeCAD.Vector(r_max, 0, L * 0.65),
            FreeCAD.Vector(r_max * 0.85, 0, L * 0.88),
            FreeCAD.Vector(r_max * 0.30, 0, L * 0.98),
            FreeCAD.Vector(0, 0, L)
        ]

    # [2] 棒ウキ（センター穴開け時に上下ステムが切断されないよう最小径を自動補強）
    elif type_idx == 1:
        r_stem = max(1.2, r_max * 0.22)
        if hole_r > 0.05:
            min_stem_wall = max(0.8, min(wall_t, 1.4) if is_hollow else 1.0)
            req_stem = (hole_r + min_stem_wall) * 1.05
            r_stem = max(r_stem, min(req_stem, r_max * 0.88))

        return [
            FreeCAD.Vector(0, 0, 0),
            FreeCAD.Vector(r_stem, 0, L * 0.02),
            FreeCAD.Vector(r_stem, 0, L * 0.25),
            FreeCAD.Vector(r_max, 0, L * 0.45),
            FreeCAD.Vector(r_max * 0.80, 0, L * 0.60),
            FreeCAD.Vector(r_stem, 0, L * 0.70),
            FreeCAD.Vector(r_stem, 0, L * 0.98),
            FreeCAD.Vector(0, 0, L)
        ]

    # [3] 玉ウキ
    elif type_idx == 2:
        return [
            FreeCAD.Vector(0, 0, 0),
            FreeCAD.Vector(r_max * 0.50, 0, L * 0.10),
            FreeCAD.Vector(r_max, 0, L * 0.50),
            FreeCAD.Vector(r_max * 0.50, 0, L * 0.90),
            FreeCAD.Vector(0, 0, L)
        ]

    # [4] 立ちウキ（根元補強 ＋ ドームトップ）
    else:
        r_top = max(1.5, r_max * 0.28)
        r_bottom_thick = max(r_max * 0.45, 3.5)
        return [
            FreeCAD.Vector(0, 0, 0),
            FreeCAD.Vector(r_bottom_thick, 0, L * 0.08),
            FreeCAD.Vector(r_max * 0.95, 0, L * 0.28),
            FreeCAD.Vector(r_max, 0, L * 0.42),
            FreeCAD.Vector(r_max * 0.70, 0, L * 0.58),
            FreeCAD.Vector(r_top, 0, L * 0.68),
            FreeCAD.Vector(r_top, 0, L * 0.96),
            FreeCAD.Vector(0, 0, L)
        ]


def build_uki_profile_poles(type_idx, L, W, hole_r, is_hollow, wall_t):
    """外形の制御点。できあがりの最大径が W になるよう、胴の部分を調整する"""
    movable = ((1, 2, 3, 4), (3, 4), (1, 2, 3), (2, 3, 4))[type_idx if type_idx in (0, 1, 2) else 3]
    return _fit_width(_uki_poles(type_idx, L, W, hole_r, is_hollow, wall_t), W / 2.0, movable)


class UkiDialog(TranslatedDialog):
    """釣り用ウキ（浮き）の設計ダイアログ"""
    def __init__(self, parent=None):
        super(UkiDialog, self).__init__(parent)
        self.setWindowTitle("釣りウキ製造工場")
        self.resize(390, 360)

        layout = QtWidgets.QFormLayout(self)

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "1. どんぐりウキ (Bullet / フカセ・遠投用)",
            "2. 棒ウキ (Slim Stick / 川・ヘラブナ高感度用)",
            "3. 玉ウキ (Ball / 堤防・小物用)",
            "4. 立ちウキ・足カン付き (Standing / 太根元・高耐久)"
        ])

        self.spin_length = QtWidgets.QDoubleSpinBox()
        self.spin_length.setRange(10.0, 300.0)
        self.spin_length.setValue(55.0)
        self.spin_length.setSuffix(" mm")

        self.spin_width = QtWidgets.QDoubleSpinBox()
        self.spin_width.setRange(5.0, 100.0)
        self.spin_width.setValue(22.0)
        self.spin_width.setSuffix(" mm")

        self.spin_hole_r = QtWidgets.QDoubleSpinBox()
        self.spin_hole_r.setRange(0.0, 5.0)
        self.spin_hole_r.setValue(1.0)
        self.spin_hole_r.setSingleStep(0.1)
        self.spin_hole_r.setSuffix(" mm")

        self.check_hollow = QtWidgets.QCheckBox("内部を中空（エア空間）にする")
        self.check_hollow.setChecked(True)

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(0.8, 10.0)
        self.spin_wall.setValue(1.8)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setSuffix(" mm")

        self.check_hollow.toggled.connect(self.spin_wall.setEnabled)

        layout.addRow("<b>ウキのタイプ:</b>", self.combo_type)
        layout.addRow("<b>ウキ全体の長さ (Z方向):</b>", self.spin_length)
        layout.addRow("<b>最大幅/直径 (外径):</b>", self.spin_width)
        layout.addRow("<b>糸通し穴/足カン穴の半径:</b>", self.spin_hole_r)
        layout.addRow(QtWidgets.QLabel("<hr>"))
        layout.addRow(self.check_hollow)
        layout.addRow("<b>壁の厚み (肉厚):</b>", self.spin_wall)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.validate_and_accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def validate_and_accept(self):
        lang = get_language()
        vals = self.get_values()

        type_idx = vals["type_idx"]
        L = vals["length"]
        W = vals["width"]
        hole_r = vals["hole_r"]
        is_hollow = vals["is_hollow"]
        wall_t = vals["wall_t"]

        # Bスプライン曲線上の実測最大半径を取得
        poles = build_uki_profile_poles(type_idx, L, W, hole_r, is_hollow, wall_t)
        c_temp = Part.BSplineCurve()
        c_temp.buildFromPoles(poles)
        actual_r_max = c_temp.toShape().BoundBox.XMax

        is_center_hole_type = (type_idx in (0, 1, 2)) and (hole_r > 0.05)

        # 1. 穴径自体が外形を突き破るケースの防止
        if is_center_hole_type and actual_r_max <= hole_r + 0.6:
            title = "Input Error" if lang == "English" else "寸法エラー"
            msg = (
                f"The line hole radius ({hole_r:.1f} mm) is too large for the float body radius ({actual_r_max:.1f} mm).\n"
                f"Please reduce the hole radius or increase the maximum width."
                if lang == "English"
                else f"糸通し穴の半径 ({hole_r:.1f} mm) がウキ本体の実半径 ({actual_r_max:.1f} mm) に対して大きすぎます。\n"
                     f"穴の半径を小さくするか、最大幅を大きくしてください。"
            )
            QtWidgets.QMessageBox.warning(self, title, msg)
            return

        if type_idx == 3 and hole_r > 0.05 and hole_r >= (W / 2.0) * 0.85:
            title = "Input Error" if lang == "English" else "寸法エラー"
            msg = (
                "The bottom lug hole radius is too large relative to the float width."
                if lang == "English"
                else "足カン穴の半径がウキの最大幅に対して大きすぎます。穴の半径を小さくしてください。"
            )
            QtWidgets.QMessageBox.warning(self, title, msg)
            return

        # 2. 中空モード時に水密壁（内管肉厚 + 外壁肉厚）とエア空間が両立できるかの検証
        if is_hollow:
            core_r = (hole_r + wall_t) if is_center_hole_type else 0.0
            min_required_r = core_r + wall_t + 0.35

            if actual_r_max < min_required_r or L < (wall_t * 2.0 + 1.5):
                max_allow_wall = max(0.0, (actual_r_max - hole_r - 0.35) / 2.0) if is_center_hole_type else max(0.0, actual_r_max - 0.35)
                title = "Hollow Space Error" if lang == "English" else "中空スペース不足"
                if lang == "English":
                    msg = (
                        f"Cannot secure a watertight air chamber with the current dimensions.\n"
                        f"(Actual body radius: {actual_r_max:.2f} mm < Required: {min_required_r:.2f} mm)\n\n"
                        f"To prevent water leakage into the air chamber:\n"
                        f"・Increase Maximum Width, or\n"
                        f"・Reduce Hole Radius / Wall Thickness (Max wall: approx. {max_allow_wall:.1f} mm)."
                    )
                else:
                    msg = (
                        f"現在の寸法では、水密を保つ内管壁と外壁を確保すると内部にエア空間を作れません。\n"
                        f"（ウキ実半径: {actual_r_max:.2f} mm ＜ 必要最小半径: {min_required_r:.2f} mm）\n\n"
                        f"エア空間の貫通・浸水を防ぐため、以下のいずれかを調整してください：\n"
                        f"・最大幅（外径）を大きくする\n"
                        f"・糸通し穴の半径、または壁の厚みを小さくする（壁厚目安: {max_allow_wall:.1f} mm 以下）"
                    )
                QtWidgets.QMessageBox.warning(self, title, msg)
                return

        self.accept()

    def get_values(self):
        return {
            "type_idx": self.combo_type.currentIndex(),
            "length": self.spin_length.value(),
            "width": self.spin_width.value(),
            "hole_r": self.spin_hole_r.value(),
            "is_hollow": self.check_hollow.isChecked(),
            "wall_t": self.spin_wall.value()
        }


class Tool_MakeUki:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "uki.png").replace('\\', '/')
        return {
            'Pixmap': icon_path if os.path.exists(icon_path) else "",
            'MenuText': "ウキ（浮き）の作成",
            'ToolTip': "立ちウキ・どんぐりウキ・棒ウキ・玉ウキの4種類を自動生成します（完全水密中空対応）"
        }

    def _build_analytic_cavity_faces_xz(self, curve_edge_xz, L, wall_t, core_r):
        """
        フォールバック用：外周曲線からのユークリッド最短距離 >= wall_t かつ X >= core_r を
        満たす内部キャビティ断面群（XZ平面）を解析的収縮計算で確実に構築する
        """
        samples = [(p.x, p.z) for p in curve_edge_xz.discretize(Number=360)]
        t_eff = wall_t + 0.02
        t_sq = t_eff * t_eff

        z_start = wall_t + 0.05
        z_end = L - wall_t - 0.05
        if z_end <= z_start:
            return []

        n_steps = 160
        dz = (z_end - z_start) / float(n_steps)
        min_x_thresh = core_r + 0.08

        chunks = []
        current_chunk = []

        for i in range(n_steps + 1):
            z_val = z_start + dz * i
            x_lim = float("inf")
            for rx, rz in samples:
                diff_z = abs(rz - z_val)
                if diff_z <= t_eff:
                    rem = math.sqrt(max(0.0, t_sq - diff_z * diff_z))
                    cand_x = rx - rem
                    if cand_x < x_lim:
                        x_lim = cand_x

            if x_lim > min_x_thresh and x_lim < 1e6:
                current_chunk.append((z_val, x_lim))
            else:
                if len(current_chunk) >= 3:
                    chunks.append(current_chunk)
                current_chunk = []

        if len(current_chunk) >= 3:
            chunks.append(current_chunk)

        faces_xz = []
        for chunk in chunks:
            z0 = chunk[0][0]
            zm = chunk[-1][0]
            if (zm - z0) < 0.3:
                continue

            p_bot_in = FreeCAD.Vector(core_r, 0.0, z0)
            p_top_in = FreeCAD.Vector(core_r, 0.0, zm)
            outer_pts = [FreeCAD.Vector(x_v, 0.0, z_v) for z_v, x_v in chunk]

            poly_pts = [p_bot_in] + outer_pts + [p_top_in, p_bot_in]
            try:
                wire = Part.makePolygon(poly_pts)
                face = Part.Face(wire)
                if not face.isNull() and face.Area > 0.05:
                    faces_xz.append(face)
            except Exception:
                continue

        return faces_xz

    def _create_watertight_cavity_solids(self, pts_xz, curve_edge_xz, L, r_max, wall_t, core_r):
        """
        外壁からの肉厚 wall_t と、中心穴からの内管肉厚 (core_r = hole_r + wall_t) の
        両方を厳密に保証する水密エア空間ソリッド群を生成する
        """
        cavity_faces_xz = []

        # 1. XY作業平面上で左右対称のフル断面を作成し、2D内側オフセット＋半平面クリップを実行
        try:
            pts_xy_r = [FreeCAD.Vector(p.x, p.z, 0.0) for p in pts_xz]
            pts_xy_l = [FreeCAD.Vector(-p.x, p.z, 0.0) for p in reversed(pts_xz)]

            c_r = Part.BSplineCurve()
            c_r.buildFromPoles(pts_xy_r)
            c_l = Part.BSplineCurve()
            c_l.buildFromPoles(pts_xy_l)

            face_full_xy = Part.Face(Part.Wire([c_r.toShape(), c_l.toShape()]))

            offset_2d = None
            for off_args in (
                (-wall_t, 0, False, False, True),
                (-wall_t, 2, False, False, True),
                (-wall_t,),
            ):
                try:
                    cand = face_full_xy.makeOffset2D(*off_args)
                    if cand and not cand.isNull() and cand.Faces:
                        offset_2d = cand
                        break
                except Exception:
                    continue

            if offset_2d is not None:
                # X >= core_r の半平面でクリップし、センター内管の肉厚を確実に保護する
                clip_w = max(r_max * 4.0, 50.0)
                clip_h = max(L * 3.0, 50.0)
                clip_plane_xy = Part.makePlane(
                    clip_w, clip_h,
                    FreeCAD.Vector(core_r, -L, 0.0),
                    FreeCAD.Vector(0, 0, 1)
                )
                clipped_xy = offset_2d.common(clip_plane_xy)

                if clipped_xy and not clipped_xy.isNull() and clipped_xy.Faces:
                    rot_to_xz = FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), 90.0)
                    mat_to_xz = FreeCAD.Placement(FreeCAD.Vector(0, 0, 0), rot_to_xz).toMatrix()

                    for f_xy in clipped_xy.Faces:
                        if f_xy.Area > 0.05:
                            f_xz = f_xy.transformGeometry(mat_to_xz)
                            cavity_faces_xz.append(f_xz)
        except Exception:
            cavity_faces_xz = []

        # 2. 万が一オフセットが失敗した場合は解析的収縮プロファイルへフォールバック
        if not cavity_faces_xz:
            cavity_faces_xz = self._build_analytic_cavity_faces_xz(
                curve_edge_xz, L, wall_t, core_r
            )

        # 3. 各キャビティ断面を360度回転させて中空ソリッド化
        cavity_solids = []
        for f_xz in cavity_faces_xz:
            try:
                rev_solid = f_xz.revolve(
                    FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0
                )
                if rev_solid and not rev_solid.isNull() and rev_solid.Volume > 0.05:
                    cavity_solids.append(rev_solid)
            except Exception:
                continue

        return cavity_solids

    def Activated(self):
        lang = get_language()

        d = UkiDialog(FreeCADGui.getMainWindow())
        if d.exec_() != QtWidgets.QDialog.Accepted:
            return
        vals = d.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("UkiDesign")

        type_idx = vals["type_idx"]
        L = vals["length"]
        W = vals["width"]
        hole_r = vals["hole_r"]
        is_hollow = vals["is_hollow"]
        wall_t = vals["wall_t"]

        doc.openTransaction("CreateUki")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("釣りウキ製造工場", lang),
                    initial_text=translate_text("1. 断面プロファイルを計算中...", lang)
                )

                r_max = W / 2.0

                # ---------------------------------------------------------
                # 1. ウキタイプ別の外形回転ソリッド生成
                # ---------------------------------------------------------
                bar.update(25, translate_text("タイプ別の流線型浮力ボディを構築中...", lang))

                pts = build_uki_profile_poles(type_idx, L, W, hole_r, is_hollow, wall_t)
                curve_body = Part.BSplineCurve()
                curve_body.buildFromPoles(pts)
                curve_edge = curve_body.toShape()

                axis_line = Part.makeLine(FreeCAD.Vector(0, 0, L), FreeCAD.Vector(0, 0, 0))
                wire_outer = Part.Wire([curve_edge, axis_line])
                face_outer = Part.Face(wire_outer)

                uki_body = face_outer.revolve(
                    FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0
                )

                # ---------------------------------------------------------
                # 2. 足カン結合（立ちウキ）またはセンター貫通糸通し穴の加工
                # ---------------------------------------------------------
                is_center_hole = (type_idx in (0, 1, 2)) and (hole_r > 0.05)

                if type_idx == 3:
                    bar.update(50, translate_text("3. 補強された根元へ足カン（スイベル部）を結合中...", lang))

                    rim_margin = max(1.5, min(wall_t, 2.5))
                    min_tab_for_hole = (hole_r + rim_margin) * 2.0 if hole_r > 0.05 else 0.0
                    tab_w = max(5.0, W * 0.40, min_tab_for_hole)
                    tab_h = max(6.0, L * 0.12, min_tab_for_hole * 1.1)
                    tab_thick = max(3.0, wall_t * 1.5)
                    embed_z = min(2.0, L * 0.15)

                    tab_box = Part.makeBox(tab_w, tab_thick, tab_h + embed_z)
                    tab_box.translate(FreeCAD.Vector(-tab_w / 2.0, -tab_thick / 2.0, -tab_h))

                    if hole_r > 0.05:
                        tab_hole = Part.makeCylinder(
                            hole_r, tab_thick * 4.0,
                            FreeCAD.Vector(0, -tab_thick * 2.0, -tab_h * 0.52),
                            FreeCAD.Vector(0, 1, 0)
                        )
                        tab_box = tab_box.cut(tab_hole)

                    uki_body = uki_body.fuse(tab_box)

                elif is_center_hole:
                    bar.update(50, translate_text("3. センター糸通し穴を貫通加工中...", lang))
                    hole_cyl = Part.makeCylinder(
                        hole_r, L * 2.0, FreeCAD.Vector(0, 0, -L * 0.5)
                    )
                    uki_body = uki_body.cut(hole_cyl)

                # ---------------------------------------------------------
                # 3. 内管肉厚 (hole_r + wall_t) を保護した完全水密中空化
                # ---------------------------------------------------------
                if is_hollow:
                    bar.update(75, translate_text("2. 安全な平面オフセット減算により中空化中...", lang))

                    # センター穴がある場合は内管壁厚 wall_t を残し、立ちウキ等は中心まで中空化
                    core_r = (hole_r + wall_t) if is_center_hole else 0.0
                    cavity_solids = self._create_watertight_cavity_solids(
                        pts, curve_edge, L, r_max, wall_t, core_r
                    )

                    for cav in cavity_solids:
                        uki_body = uki_body.cut(cav)

                # ---------------------------------------------------------
                # 4. 最適化と仕上げ
                # ---------------------------------------------------------
                bar.update(92, translate_text("4. 表面を綺麗に最適化中...", lang))
                final_shape = uki_body.removeSplitter()

                type_names = ["Bullet", "Stick", "Ball", "Standing"]
                obj = doc.addObject("Part::Feature", f"Uki_{type_names[type_idx]}")
                obj.Shape = final_shape

                if type_idx == 3:
                    obj.ViewObject.ShapeColor = (0.35, 0.38, 0.40)
                else:
                    obj.ViewObject.ShapeColor = (1.0, 0.25, 0.05)

                obj.ViewObject.DisplayMode = "Shaded"
                if hasattr(obj.ViewObject, "Shininess"):
                    obj.ViewObject.Shininess = 0.90

                bar.update(100, translate_text("完了しました！", lang))

            doc.commitTransaction()
            doc.recompute()
            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Uki creation error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"An error occurred during creation:\n{str(e)}"
                if lang == "English"
                else f"生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Ring_MakeUki', Tool_MakeUki())
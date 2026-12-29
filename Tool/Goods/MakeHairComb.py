# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeHairComb.py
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


class HairCombDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(HairCombDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle(
            "Hair Comb & Kanzashi Generator" if is_en else "ヘアコーム・かんざし作成"
        )
        self.resize(420, 350)

        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "湾曲ヘアコーム (フレンチコーム型)",
            "U字波型かんざし (二本足ウェーブ)",
            "玉かんざし (一本挿し・花座付き)"
        ])

        self.lbl_width = QtWidgets.QLabel("<b>全幅 (コーム幅):</b>")
        self.spin_width = QtWidgets.QDoubleSpinBox()
        self.spin_width.setRange(12.0, 160.0)
        self.spin_width.setSingleStep(2.0)
        self.spin_width.setValue(84.0)
        self.spin_width.setSuffix(" mm")

        self.lbl_length = QtWidgets.QLabel("<b>全長 (背＋歯の長さ):</b>")
        self.spin_length = QtWidgets.QDoubleSpinBox()
        self.spin_length.setRange(35.0, 220.0)
        self.spin_length.setSingleStep(5.0)
        self.spin_length.setValue(72.0)
        self.spin_length.setSuffix(" mm")

        self.lbl_thick = QtWidgets.QLabel("<b>厚み / 軸の太さ:</b>")
        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(2.0, 10.0)
        self.spin_thick.setSingleStep(0.2)
        self.spin_thick.setValue(3.6)
        self.spin_thick.setSuffix(" mm")

        self.lbl_teeth = QtWidgets.QLabel("<b>歯の本数 (コーム時):</b>")
        self.spin_teeth = QtWidgets.QSpinBox()
        self.spin_teeth.setRange(5, 25)
        self.spin_teeth.setValue(13)
        self.spin_teeth.setSuffix(" 本" if not is_en else " teeth")

        self.lbl_curve = QtWidgets.QLabel("<b>頭に沿う湾曲深さ (0でフラット):</b>")
        self.spin_curve = QtWidgets.QDoubleSpinBox()
        self.spin_curve.setRange(0.0, 28.0)
        self.spin_curve.setSingleStep(1.0)
        self.spin_curve.setValue(11.0)
        self.spin_curve.setSuffix(" mm")

        self.chk_ornament = QtWidgets.QCheckBox(
            "Add decorative pearls / wave / floral cap"
            if is_en
            else "装飾仕上げを追加 (パール / 波型ウェーブ / 花座)"
        )
        self.chk_ornament.setChecked(True)

        layout.addRow("<b>スタイル:</b>", self.combo_style)
        layout.addRow(self.lbl_width, self.spin_width)
        layout.addRow(self.lbl_length, self.spin_length)
        layout.addRow(self.lbl_thick, self.spin_thick)
        layout.addRow(self.lbl_teeth, self.spin_teeth)
        layout.addRow(self.lbl_curve, self.spin_curve)
        layout.addRow("", self.chk_ornament)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.combo_style.currentIndexChanged.connect(self._on_style_changed)
        self._on_style_changed()

    def _on_style_changed(self, *args):
        idx = self.combo_style.currentIndex()
        is_en = (get_language() == "English")
        if idx == 0:  # 湾曲ヘアコーム
            self.lbl_width.setText(translate_text("<b>全幅 (コーム幅):</b>", get_language()))
            self.lbl_length.setText(translate_text("<b>全長 (背＋歯の長さ):</b>", get_language()))
            self.lbl_thick.setText(translate_text("<b>コームの厚み:</b>", get_language()))
            self.lbl_curve.setText(translate_text("<b>頭に沿う湾曲深さ (0でフラット):</b>", get_language()))
            self.chk_ornament.setText(
                "Add top arch pearl ornaments" if is_en else "背の上端にパール装飾を並べる"
            )
            self.spin_width.setRange(35.0, 160.0)
            self.spin_width.setValue(84.0)
            self.spin_length.setRange(35.0, 140.0)
            self.spin_length.setValue(72.0)
            self.spin_thick.setRange(2.0, 8.0)
            self.spin_thick.setValue(3.6)
            self.spin_curve.setRange(0.0, 28.0)
            self.spin_curve.setValue(11.0)
            self.spin_teeth.setEnabled(True)
        elif idx == 1:  # U字波型かんざし
            self.lbl_width.setText(translate_text("<b>U字の全幅 (2本足の間隔):</b>", get_language()))
            self.lbl_length.setText(translate_text("<b>かんざし全長:</b>", get_language()))
            self.lbl_thick.setText(translate_text("<b>足の太さ (最大径):</b>", get_language()))
            self.lbl_curve.setText(translate_text("<b>頭に沿う縦反り (0で直線):</b>", get_language()))
            self.chk_ornament.setText(
                "Add wavy anti-slip prongs" if is_en else "抜けにくい波型ウェーブ形状にする"
            )
            self.spin_width.setRange(14.0, 50.0)
            self.spin_width.setValue(24.0)
            self.spin_length.setRange(65.0, 190.0)
            self.spin_length.setValue(120.0)
            self.spin_thick.setRange(2.4, 7.0)
            self.spin_thick.setValue(4.2)
            self.spin_curve.setRange(0.0, 18.0)
            self.spin_curve.setValue(7.0)
            self.spin_teeth.setEnabled(False)
        else:  # 玉かんざし
            self.lbl_width.setText(translate_text("<b>飾り玉の直径:</b>", get_language()))
            self.lbl_length.setText(translate_text("<b>かんざし全長:</b>", get_language()))
            self.lbl_thick.setText(translate_text("<b>軸の最大太さ:</b>", get_language()))
            self.lbl_curve.setText(translate_text("<b>軸の優美な反り (0で真直ぐ):</b>", get_language()))
            self.chk_ornament.setText(
                "Add floral metal caps (Kikuza)" if is_en else "玉の上下に花座（菊座風装飾）を付ける"
            )
            self.spin_width.setRange(10.0, 36.0)
            self.spin_width.setValue(18.0)
            self.spin_length.setRange(90.0, 220.0)
            self.spin_length.setValue(155.0)
            self.spin_thick.setRange(2.6, 8.0)
            self.spin_thick.setValue(4.8)
            self.spin_curve.setRange(0.0, 14.0)
            self.spin_curve.setValue(4.0)
            self.spin_teeth.setEnabled(False)

    def get_values(self):
        return {
            "style": self.combo_style.currentIndex(),
            "width": float(self.spin_width.value()),
            "length": float(self.spin_length.value()),
            "thick": float(self.spin_thick.value()),
            "teeth": int(self.spin_teeth.value()),
            "curve": float(self.spin_curve.value()),
            "ornament": self.chk_ornament.isChecked(),
        }


class Tool_MakeHairComb:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "haircomb.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "button.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "ヘアコーム・かんざし作成",
            "ToolTip": "頭に沿う湾曲ヘアコーム・U字波型かんざし・花座付き玉かんざしを生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _fuse_list_safe(self, base_shape, add_parts):
        if not add_parts:
            return base_shape
        for tol in (0.0, 1e-3, 1e-2):
            try:
                fused = (
                    base_shape.multiFuse(add_parts, tol)
                    if tol > 0.0
                    else base_shape.multiFuse(add_parts)
                )
                if fused and not fused.isNull() and fused.Solids:
                    return self._safe_remove_splitter(fused)
            except Exception:
                continue
        # 逐次融合フォールバック
        cur = base_shape
        failed = []
        for p in add_parts:
            try:
                nxt = cur.fuse(p)
                if nxt and not nxt.isNull() and nxt.Solids:
                    cur = nxt
                else:
                    failed.append(p)
            except Exception:
                failed.append(p)
        if failed:
            return Part.makeCompound([cur] + failed)
        return self._safe_remove_splitter(cur)

    def _make_superellipse_wire(self, center, axis_u, axis_v, ru, rv, exp=0.65, n_pts=16):
        """指定フレーム (axis_u, axis_v) 上に滑らかな角丸/楕円断面ワイヤーを生成"""
        pts = []
        for i in range(n_pts):
            ang = (2.0 * math.pi * i) / float(n_pts)
            ca = math.cos(ang)
            sa = math.sin(ang)
            u = math.copysign(ru * (abs(ca) ** exp), ca)
            v = math.copysign(rv * (abs(sa) ** exp), sa)
            pts.append(center + (axis_u * u) + (axis_v * v))
        bs = Part.BSplineCurve()
        bs.interpolate(pts, PeriodicFlag=True)
        return Part.Wire([bs.toShape()])

    # ------------------------------------------------------------------
    # スタイル0: 湾曲ヘアコーム (フレンチコーム型)
    # ------------------------------------------------------------------
    def _create_curved_hair_comb(self, vals, progress_cb=None, lang="日本語"):
        width = max(35.0, vals["width"])
        length = max(35.0, vals["length"])
        thick = max(2.0, vals["thick"])
        teeth_n = max(5, min(25, vals["teeth"]))
        curve_d = max(0.0, min(vals["curve"], width * 0.36))
        with_ornament = vals["ornament"]

        # 弦長 width、矢高 curve_d の円弧座標マッピング (s in [-1, 1])
        half_w = width * 0.5
        if curve_d >= 0.4:
            R = (half_w * half_w + curve_d * curve_d) / (2.0 * curve_d)
            half_ang = math.asin(min(0.95, half_w / R))
        else:
            R = None
            half_ang = 0.0

        def arc_frame(s):
            """s in [-1, 1] -> (pos_xz, tangent_vec, normal_vec)"""
            if R is None:
                pos = FreeCAD.Vector(s * half_w, 0.0, 0.0)
                tan = FreeCAD.Vector(1.0, 0.0, 0.0)
                nrm = FreeCAD.Vector(0.0, 0.0, 1.0)
                return pos, tan, nrm
            th = s * half_ang
            px = R * math.sin(th)
            pz = R * math.cos(th) - (R - curve_d)
            pos = FreeCAD.Vector(px, 0.0, pz)
            tan = FreeCAD.Vector(math.cos(th), 0.0, -math.sin(th))
            nrm = FreeCAD.Vector(math.sin(th), 0.0, math.cos(th))
            return pos, tan, nrm

        # 1. 背（アーチスパイン）を円弧に沿ってロフト生成
        # 中央が高く両端に向かって優美に絞られるフレンチコームの背
        spine_h_edge = max(6.5, length * 0.14)
        spine_h_center = max(spine_h_edge + 4.0, length * 0.27)
        y_axis = FreeCAD.Vector(0.0, 1.0, 0.0)

        n_spine = 24
        spine_wires = []
        for i in range(n_spine + 1):
            s = -1.0 + (2.0 * i) / float(n_spine)
            pos, tan, nrm = arc_frame(s)
            # 端を少し丸く収束させるシルエット係数
            arch = math.cos(s * math.pi * 0.5) ** 1.15
            local_h = spine_h_edge + (spine_h_center - spine_h_edge) * arch
            local_t = thick * (0.78 + 0.22 * arch)
            # 歯の根元基準線 y = 0 から +Y 方向へ背を立ち上げる
            c_pt = pos + FreeCAD.Vector(0.0, local_h * 0.5, 0.0)
            w_sec = self._make_superellipse_wire(
                c_pt, y_axis, nrm, local_h * 0.5, local_t * 0.5, exp=0.68, n_pts=18
            )
            spine_wires.append(w_sec)

        spine_solid = Part.makeLoft(spine_wires, True, False)

        # 背の左右端を滑らかな小ドームで閉じる
        end_caps = []
        for s_end in (-1.0, 1.0):
            pos, tan, nrm = arc_frame(s_end)
            c_pt = pos + FreeCAD.Vector(0.0, spine_h_edge * 0.5, 0.0)
            cap = Part.makeSphere(min(spine_h_edge * 0.45, thick * 0.44), c_pt)
            end_caps.append(cap)

        if progress_cb:
            progress_cb(40, translate_text("湾曲コームの歯を1本ずつ生成中...", lang))

        # 2. 歯（ティース）の生成
        arc_len = (2.0 * R * half_ang) if R is not None else width
        usable_span = 0.88  # 両端に余白を残す
        pitch = (arc_len * usable_span) / float(max(1, teeth_n - 1))

        # 隣り合う歯が絶対にくっつかない安全な歯幅を算出
        tooth_root_w = max(1.0, min(pitch * 0.46, thick * 1.05, 3.6))
        tooth_tip_w = max(0.65, tooth_root_w * 0.42)
        tooth_root_t = max(1.4, thick * 0.86)
        tooth_tip_t = max(0.85, tooth_root_t * 0.48)

        base_tooth_len = max(18.0, length - spine_h_center)
        add_parts = list(end_caps)

        for k in range(teeth_n):
            s = -usable_span + (2.0 * usable_span * k) / float(max(1, teeth_n - 1))
            pos, tan, nrm = arc_frame(s)

            # 中央の歯をやや長く、端に向かって自然に少し短くして頭にフィットさせる
            t_len = base_tooth_len * (0.86 + 0.14 * math.cos(s * math.pi * 0.5))
            # 背の内部へ十分食い込ませて隙間ゼロで結合
            y_embed = spine_h_edge * 0.42

            # 根元 -> 付け根 -> 中間 -> 先端手前 -> 先端の5断面ロフト
            sec_specs = [
                (y_embed, tooth_root_w * 1.08, tooth_root_t * 0.96),
                (0.0, tooth_root_w, tooth_root_t),
                (-t_len * 0.45, tooth_root_w * 0.80, tooth_root_t * 0.82),
                (-t_len * 0.86, tooth_tip_w * 1.18, tooth_tip_t * 1.12),
                (-t_len, tooth_tip_w, tooth_tip_t),
            ]
            t_wires = []
            for y_pos, tw, tt in sec_specs:
                c_t = pos + FreeCAD.Vector(0.0, y_pos, 0.0)
                t_wires.append(
                    self._make_superellipse_wire(
                        c_t, tan, nrm, tw * 0.5, tt * 0.5, exp=0.88, n_pts=14
                    )
                )
            tooth = Part.makeLoft(t_wires, True, False)

            # 頭皮に優しい丸い先端キャップ
            r_tip = min(tooth_tip_w, tooth_tip_t) * 0.49
            tip_cap = Part.makeSphere(r_tip, pos + FreeCAD.Vector(0.0, -t_len, 0.0))
            try:
                t_fused = tooth.fuse(tip_cap)
                if t_fused and not t_fused.isNull() and t_fused.Solids:
                    tooth = t_fused
            except Exception:
                add_parts.append(tip_cap)
            add_parts.append(tooth)

        # 3. オプション: 背の上端アーチに沿うパール装飾
        if with_ornament:
            if progress_cb:
                progress_cb(70, translate_text("背のパール装飾を配置中...", lang))
            n_pearls = 7
            for p_idx in range(n_pearls):
                s = -0.78 + (1.56 * p_idx) / float(n_pearls - 1)
                pos, tan, nrm = arc_frame(s)
                arch = math.cos(s * math.pi * 0.5) ** 1.15
                local_h = spine_h_edge + (spine_h_center - spine_h_edge) * arch
                # 中央パールを少し大きめにしてグラデーション演出
                r_pearl = thick * (0.58 + 0.34 * arch)
                p_center = pos + FreeCAD.Vector(0.0, local_h + r_pearl * 0.45, 0.0)
                add_parts.append(Part.makeSphere(r_pearl, p_center))

        if progress_cb:
            progress_cb(82, translate_text("全パーツを一体化中...", lang))
        return self._fuse_list_safe(spine_solid, add_parts)

    # ------------------------------------------------------------------
    # スタイル1: U字波型かんざし (二本足ウェーブ)
    # ------------------------------------------------------------------
    def _create_u_wavy_kanzashi(self, vals, progress_cb=None, lang="日本語"):
        width = max(14.0, vals["width"])
        length = max(65.0, vals["length"])
        thick = max(2.4, vals["thick"])
        curve_d = max(0.0, min(vals["curve"], length * 0.20))
        with_wave = vals["ornament"]

        r_arch = max(5.5, (width - thick) * 0.5)
        leg_len = max(30.0, length - r_arch)
        # 左右の足が絶対に交差しない安全なウェーブ振幅
        wave_amp = min(3.2, r_arch * 0.24) if with_wave else 0.0
        wave_cycles = 2.0

        def z_camber(y_val):
            """頭の形に沿う縦方向の優美な反り (y in [-leg_len, +r_arch])"""
            if curve_d < 0.2:
                return 0.0
            frac = (y_val + leg_len) / max(1.0, leg_len + r_arch)
            return curve_d * math.sin(math.pi * max(0.0, min(1.0, frac)))

        # 連続したU字3D中心線: 左足先端 -> 左足 -> 上部U字アーチ -> 右足 -> 右足先端
        spine_pts = []
        radius_u_list = []  # 横幅半径（XY平面内法線方向）
        radius_v_list = []  # 厚み半径（Z方向）

        n_leg = 22
        n_arc = 18

        # 左足（先端 u=0 -> 付け根 u=1）
        for i in range(n_leg):
            frac = i / float(n_leg)
            y = -leg_len * (1.0 - frac)
            # 先端と付け根で波を0に収束させる窓関数
            env = math.sin(math.pi * frac)
            wave = wave_amp * env * math.sin(2.0 * math.pi * wave_cycles * frac)
            # 先端に向かってわずかに内側へすぼめる上品なフォルム
            taper_x = 0.84 + 0.16 * (frac ** 0.7)
            x = -(r_arch * taper_x) + wave
            z = z_camber(y)
            spine_pts.append(FreeCAD.Vector(x, y, z))

            # 太さ: 先端 0.38 -> 付け根 1.00
            sc = 0.38 + 0.62 * (frac ** 0.55)
            radius_u_list.append(thick * 0.5 * sc)
            radius_v_list.append(thick * 0.46 * sc)

        # 上部U字アーチ (角度 pi -> 0)
        for i in range(n_arc + 1):
            frac = i / float(n_arc)
            ang = math.pi * (1.0 - frac)
            x = r_arch * math.cos(ang)
            y = r_arch * math.sin(ang)
            z = z_camber(y)
            spine_pts.append(FreeCAD.Vector(x, y, z))

            # 頂点付近はわずかに幅広＆扁平にして指で持ちやすく高級感を出す
            crown = math.sin(math.pi * frac)
            radius_u_list.append(thick * (0.50 + 0.22 * crown))
            radius_v_list.append(thick * (0.46 - 0.04 * crown))

        # 右足（付け根 -> 先端、左足と完全左右対称）
        for i in range(1, n_leg + 1):
            frac_from_tip = 1.0 - (i / float(n_leg))
            y = -leg_len * (1.0 - frac_from_tip)
            env = math.sin(math.pi * frac_from_tip)
            wave = wave_amp * env * math.sin(2.0 * math.pi * wave_cycles * frac_from_tip)
            taper_x = 0.84 + 0.16 * (frac_from_tip ** 0.7)
            x = (r_arch * taper_x) - wave
            z = z_camber(y)
            spine_pts.append(FreeCAD.Vector(x, y, z))

            sc = 0.38 + 0.62 * (frac_from_tip ** 0.55)
            radius_u_list.append(thick * 0.5 * sc)
            radius_v_list.append(thick * 0.46 * sc)

        if progress_cb:
            progress_cb(45, translate_text("U字波型かんざしの曲面をロフト生成中...", lang))

        # Z-up 安定平行フレームで断面生成（変曲点・Uターンでのねじれを完全防止）
        z_ref = FreeCAD.Vector(0.0, 0.0, 1.0)
        wires = []
        n_total = len(spine_pts)

        for i in range(n_total):
            pt = spine_pts[i]
            if i == 0:
                tan = spine_pts[1] - spine_pts[0]
            elif i == n_total - 1:
                tan = spine_pts[-1] - spine_pts[-2]
            else:
                tan = spine_pts[i + 1] - spine_pts[i - 1]
            tan.normalize()

            # 常にXY平面に近い側方ベクトル b と、ほぼ+Z向きの法線 v を構成
            axis_u = tan.cross(z_ref)
            if axis_u.Length < 1e-6:
                axis_u = FreeCAD.Vector(1.0, 0.0, 0.0)
            else:
                axis_u.normalize()
            axis_v = axis_u.cross(tan)
            axis_v.normalize()

            wires.append(
                self._make_superellipse_wire(
                    pt, axis_u, axis_v, radius_u_list[i], radius_v_list[i], exp=0.92, n_pts=16
                )
            )

        body = Part.makeLoft(wires, True, False)

        # 両足先端を頭皮に優しい半球キャップで丸める
        r_tip_cap = min(radius_u_list[0], radius_v_list[0]) * 0.98
        cap_l = Part.makeSphere(r_tip_cap, spine_pts[0])
        cap_r = Part.makeSphere(r_tip_cap, spine_pts[-1])

        if progress_cb:
            progress_cb(82, translate_text("先端キャップを一体化中...", lang))
        return self._fuse_list_safe(body, [cap_l, cap_r])

    # ------------------------------------------------------------------
    # スタイル2: 玉かんざし (一本挿し・花座付き)
    # ------------------------------------------------------------------
    def _create_beaded_kanzashi(self, vals, progress_cb=None, lang="日本語"):
        ball_d = max(10.0, vals["width"])
        length = max(90.0, vals["length"])
        shaft_d = max(2.6, min(vals["thick"], ball_d * 0.48))
        curve_d = max(0.0, min(vals["curve"], length * 0.12))
        with_floral = vals["ornament"]

        r_ball = ball_d * 0.5
        r_shaft_max = shaft_d * 0.5
        r_shaft_tip = max(0.75, r_shaft_max * 0.34)

        # 玉の中心を Y = 0 付近に配置し、-Y 方向へ軸を伸ばす
        y_ball = 0.0
        top_finial_r = max(1.6, r_shaft_max * 0.78)
        y_top = r_ball + top_finial_r * 1.4
        shaft_len = max(60.0, length - (r_ball * 2.0 + top_finial_r * 1.4))
        y_tip = -r_ball - shaft_len

        def z_axis_camber(y_val):
            if curve_d < 0.2 or y_val >= -r_ball:
                return 0.0
            frac = (-r_ball - y_val) / max(1.0, shaft_len)
            return curve_d * math.sin(math.pi * max(0.0, min(1.0, frac)))

        # 1. 優美に先細りする軸本体をロフト生成（玉の中央まで貫通させて強固に一体化）
        n_sec = 22
        x_axis = FreeCAD.Vector(1.0, 0.0, 0.0)
        shaft_pts = []
        shaft_rads = []

        for i in range(n_sec + 1):
            frac = i / float(n_sec)  # 0.0 = 先端 -> 1.0 = 玉の上端
            y = y_tip + (y_top - y_tip) * frac
            z = z_axis_camber(y)
            shaft_pts.append(FreeCAD.Vector(0.0, y, z))

            if y < -r_ball:
                f_leg = (y - y_tip) / max(1.0, (-r_ball) - y_tip)
                # 先端から中腹へ滑らかに太くなり、玉の首元でわずかに引き締める
                rad = r_shaft_tip + (r_shaft_max - r_shaft_tip) * (f_leg ** 0.55)
            else:
                rad = r_shaft_max * 0.72
            shaft_rads.append(rad)

        shaft_wires = []
        for i, pt in enumerate(shaft_pts):
            if i == 0:
                tan = shaft_pts[1] - shaft_pts[0]
            elif i == len(shaft_pts) - 1:
                tan = shaft_pts[-1] - shaft_pts[-2]
            else:
                tan = shaft_pts[i + 1] - shaft_pts[i - 1]
            tan.normalize()
            axis_v = x_axis.cross(tan)
            axis_v.normalize()
            shaft_wires.append(
                self._make_superellipse_wire(
                    pt, x_axis, axis_v, shaft_rads[i], shaft_rads[i], exp=1.0, n_pts=18
                )
            )

        shaft_solid = Part.makeLoft(shaft_wires, True, False)

        if progress_cb:
            progress_cb(48, translate_text("メイン飾り玉と花座装飾を生成中...", lang))

        # 2. メイン飾り玉・先端丸キャップ・上端留め玉
        add_parts = [
            Part.makeSphere(r_shaft_tip * 0.98, shaft_pts[0]),
            Part.makeSphere(r_ball, FreeCAD.Vector(0.0, y_ball, 0.0)),
            Part.makeSphere(top_finial_r, FreeCAD.Vector(0.0, y_top, 0.0)),
        ]

        # 玉の上下付け根の繊細な首輪リング（カラー）
        collar_r = max(r_shaft_max * 1.25, r_ball * 0.34)
        collar_t = max(0.8, r_shaft_max * 0.36)
        for sign in (-1.0, 1.0):
            cy = sign * (r_ball * 0.96)
            add_parts.append(
                Part.makeTorus(
                    collar_r, collar_t,
                    FreeCAD.Vector(0.0, cy, 0.0),
                    FreeCAD.Vector(0.0, 1.0, 0.0)
                )
            )

        # 3. オプション: 菊座風の花座装飾（玉の上下を包む花弁リング）
        if with_floral:
            n_petals = 10
            petal_r = max(1.1, r_ball * 0.17)
            ring_rad = r_ball * 0.56
            y_off = math.sqrt(max(1.0, r_ball * r_ball - ring_rad * ring_rad))

            for sign in (-1.0, 1.0):
                for p in range(n_petals):
                    ang = (2.0 * math.pi * p) / float(n_petals)
                    px = ring_rad * math.cos(ang)
                    pz = ring_rad * math.sin(ang)
                    py = sign * (y_off + petal_r * 0.15)
                    add_parts.append(Part.makeSphere(petal_r, FreeCAD.Vector(px, py, pz)))

        if progress_cb:
            progress_cb(82, translate_text("全パーツを一体化中...", lang))
        return self._fuse_list_safe(shaft_solid, add_parts)

    def Activated(self):
        lang = get_language()
        dlg = HairCombDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("FashionDesign")
        doc.openTransaction("CreateHairCombOrKanzashi")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ヘアコーム・かんざし作成", lang),
                    initial_text=translate_text("3D曲面を計算中...", lang)
                )

                style = vals["style"]
                if style == 0:
                    shape = self._create_curved_hair_comb(vals, progress_cb=bar.update, lang=lang)
                    obj_name = "Curved_HairComb"
                    color = (0.42, 0.24, 0.14)  # べっ甲風ブラウン
                elif style == 1:
                    shape = self._create_u_wavy_kanzashi(vals, progress_cb=bar.update, lang=lang)
                    obj_name = "Wavy_U_Kanzashi"
                    color = (0.86, 0.72, 0.36)  # アンティークゴールド
                else:
                    shape = self._create_beaded_kanzashi(vals, progress_cb=bar.update, lang=lang)
                    obj_name = "Beaded_Kanzashi"
                    color = (0.76, 0.18, 0.22)  # 漆・珊瑚レッド

                # 底面を Z=0 に揃えて配置
                bb = shape.BoundBox
                shape.translate(FreeCAD.Vector(0.0, 0.0, -bb.ZMin))

                bar.update(94, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", obj_name)
                obj.Shape = shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = color
                    obj.ViewObject.DisplayMode = "Shaded"
                    try:
                        obj.ViewObject.Deviation = 0.15
                    except Exception:
                        pass

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeHairComb error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create hair comb / kanzashi:\n{str(e)}"
                if lang == "English"
                else f"ヘアコーム・かんざしの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeHairComb", Tool_MakeHairComb())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/Dangomushi.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class DangomushiDialog(TranslatedDialog):
    """ダンゴムシのパラメータ指定ダイアログ"""
    def __init__(self, parent=None):
        super(DangomushiDialog, self).__init__(parent)
        self.setWindowTitle("ダンゴムシの設計")
        self.resize(400, 370)

        layout = QtWidgets.QFormLayout(self)

        self.spin_length = self._create_double_spin(30.0, 10.0, 150.0, 1.0, " mm")
        self.spin_width = self._create_double_spin(14.5, 5.0, 80.0, 0.5, " mm")
        self.spin_height = self._create_double_spin(9.0, 3.0, 50.0, 0.5, " mm")

        self.label_structure = QtWidgets.QLabel(
            "頭部1節 ＋ 胸部7節 ＋ 腹部5節 ＋ 尾節・尾肢 (計14節)"
        )

        curl_widget = QtWidgets.QWidget()
        curl_layout = QtWidgets.QHBoxLayout(curl_widget)
        curl_layout.setContentsMargins(0, 0, 0, 0)
        self.slider_curl = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider_curl.setRange(0, 100)
        self.slider_curl.setValue(8)
        self.lbl_curl_val = QtWidgets.QLabel("8 %")
        self.lbl_curl_val.setMinimumWidth(52)
        self.slider_curl.valueChanged.connect(
            lambda v: self.lbl_curl_val.setText(f"{v} %")
        )
        curl_layout.addWidget(self.slider_curl)
        curl_layout.addWidget(self.lbl_curl_val)

        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems([
            "黒色 (Natural Black)",
            "灰色 (Slate Gray)",
            "白色 (Albino White)",
            "茶褐色 (Terra Brown)",
        ])
        self.combo_color.setCurrentIndex(1)

        self.check_antennae = QtWidgets.QCheckBox("触角と目をつける")
        self.check_antennae.setChecked(True)

        self.check_legs = QtWidgets.QCheckBox("手足（14本）を付ける")
        self.check_legs.setChecked(True)

        self.check_print_thick = QtWidgets.QCheckBox("3Dプリント用に触角・脚を少し太めにする")
        self.check_print_thick.setChecked(False)

        layout.addRow("全体の長さ:", self.spin_length)
        layout.addRow("体の幅:", self.spin_width)
        layout.addRow("体の高さ:", self.spin_height)
        layout.addRow("体の構造:", self.label_structure)
        layout.addRow("丸まり具合 (0=歩行 / 100=球体):", curl_widget)
        layout.addRow("殻の色:", self.combo_color)
        layout.addRow("", self.check_antennae)
        layout.addRow("", self.check_legs)
        layout.addRow("", self.check_print_thick)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _create_double_spin(self, val, min_v, max_v, step, suffix):
        sb = QtWidgets.QDoubleSpinBox()
        sb.setRange(min_v, max_v)
        sb.setSingleStep(step)
        sb.setValue(val)
        sb.setSuffix(suffix)
        return sb

    def get_values(self):
        return (
            float(self.spin_length.value()),
            float(self.spin_width.value()),
            float(self.spin_height.value()),
            int(self.slider_curl.value()),
            int(self.combo_color.currentIndex()),
            bool(self.check_antennae.isChecked()),
            bool(self.check_legs.isChecked()),
            bool(self.check_print_thick.isChecked()),
        )


class Tool_MakeDangomushi:
    def _resolve_icon_path(self, *filenames):
        """フォルダ階層に依存せず Core/ 併設の icons/ を優先してアイコンを解決する"""
        cur = os.path.dirname(os.path.abspath(__file__))
        fallback_dirs = []
        for _ in range(5):
            icons_dir = os.path.join(cur, "icons")
            if os.path.isdir(icons_dir):
                if os.path.isdir(os.path.join(cur, "Core")):
                    for name in filenames:
                        cand = os.path.join(icons_dir, name)
                        if os.path.isfile(cand):
                            return cand.replace("\\", "/")
                else:
                    fallback_dirs.append(icons_dir)
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
        for icons_dir in fallback_dirs:
            for name in filenames:
                cand = os.path.join(icons_dir, name)
                if os.path.isfile(cand):
                    return cand.replace("\\", "/")
        return ""

    def GetResources(self):
        icon_path = self._resolve_icon_path("dangomushi.png", "dangomushi.jpg")
        return {
            "Pixmap": icon_path,
            "MenuText": "ダンゴムシ作成",
            "ToolTip": "側板・集合眼・カギ状触角・尾節/尾肢と球体丸まり収納を備えたリアルなダンゴムシを生成します",
        }

    def Activated(self):
        d = DangomushiDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(d) != QtWidgets.QDialog.Accepted:
            return
        vals = d.get_values()
        self.create_dangomushi(*vals)

    # ------------------------------------------------------------------
    # 関節パーツ（触角・歩脚）生成ヘルパー
    # ------------------------------------------------------------------
    def _make_limb_list(self, pts, radii):
        """テーパー節と関節球のリストを生成（3Dプリント対応・破綻防止）"""
        parts = []
        for j in range(len(pts) - 1):
            p_start = pts[j]
            p_end = pts[j + 1]
            v = p_end - p_start
            seg_len = v.Length
            if seg_len < 1e-4:
                continue

            r1 = max(0.03, radii[j])
            r2 = max(0.02, radii[j + 1])
            cone = Part.makeCone(r1, r2, seg_len)

            z_dir = FreeCAD.Vector(0.0, 0.0, 1.0)
            axis = z_dir.cross(v)
            angle = math.degrees(z_dir.getAngle(v))
            if axis.Length < 1e-5:
                rot = (
                    FreeCAD.Rotation()
                    if z_dir.dot(v) > 0.0
                    else FreeCAD.Rotation(FreeCAD.Vector(1.0, 0.0, 0.0), 180.0)
                )
            else:
                rot = FreeCAD.Rotation(axis, angle)

            cone.Placement = FreeCAD.Placement(p_start, rot)
            parts.append(cone)
            parts.append(Part.makeSphere(r1 * 1.03, p_start))

        parts.append(Part.makeSphere(max(0.02, radii[-1]), pts[-1]))
        return parts

    # ------------------------------------------------------------------
    # 甲殻アーチ断面（側板スカート・裏側ポケット・腹面体幹つき）
    # ------------------------------------------------------------------
    def _create_tergite_wire(self, w, h, y, z_skirt=0.0, flare=1.02):
        """
        背面にシーム線が出ない1本連続Bスプラインの外殻アーチと、
        側板裏の収納ポケット＋中央腹面体幹を備えたXZ平面の閉ワイヤーを返す。
        """
        hw = max(w * 0.5, 0.25) * flare
        h = max(h, 0.22)
        z_sk = min(max(z_skirt, 0.0), h * 0.34)
        span_h = max(0.14, h - z_sk)

        # 外側アーチ（左の側板先端 -> 背中ドーム頂点 -> 右の側板先端）
        z_apex_pole = z_sk + span_h * 1.045
        z_sh_pole = z_sk + span_h * 0.76
        z_waist_pole = z_sk + span_h * 0.25

        poles_out = [
            FreeCAD.Vector(-hw, y, z_sk),
            FreeCAD.Vector(-hw * 0.91, y, z_waist_pole),
            FreeCAD.Vector(-hw * 0.85, y, z_sh_pole),
            FreeCAD.Vector(-hw * 0.44, y, z_apex_pole),
            FreeCAD.Vector(hw * 0.44, y, z_apex_pole),
            FreeCAD.Vector(hw * 0.85, y, z_sh_pole),
            FreeCAD.Vector(hw * 0.91, y, z_waist_pole),
            FreeCAD.Vector(hw, y, z_sk),
        ]
        c_out = Part.BSplineCurve()
        c_out.buildFromPoles(poles_out)

        # 内側アーチ（右側板内縁 -> 裏ポケット -> 腹面体幹 -> 左側板内縁）
        edge_w = min(hw * 0.13, max(0.14, hw * 0.085))
        z_in_tip = z_sk + span_h * 0.035
        z_pocket = z_sk + span_h * 0.44
        z_belly_side = z_sk + span_h * 0.23
        z_belly_mid = z_sk + span_h * 0.19

        poles_in = [
            FreeCAD.Vector(hw - edge_w, y, z_in_tip),
            FreeCAD.Vector(hw * 0.70, y, z_pocket),
            FreeCAD.Vector(hw * 0.40, y, z_belly_side),
            FreeCAD.Vector(hw * 0.14, y, z_belly_mid),
            FreeCAD.Vector(-hw * 0.14, y, z_belly_mid),
            FreeCAD.Vector(-hw * 0.40, y, z_belly_side),
            FreeCAD.Vector(-hw * 0.70, y, z_pocket),
            FreeCAD.Vector(-(hw - edge_w), y, z_in_tip),
        ]
        c_in = Part.BSplineCurve()
        c_in.buildFromPoles(poles_in)

        rim_r = Part.makeLine(poles_out[-1], poles_in[0])
        rim_l = Part.makeLine(poles_in[-1], poles_out[0])
        return Part.Wire([c_out.toShape(), rim_r, c_in.toShape(), rim_l])

    def _create_dome_block_wire(self, w_top, w_bot, z_bot, z_top, y, x_offset=0.0):
        """頭部・尾節・尾肢用の滑らかな丸み断面ワイヤー（XZ平面）"""
        ht = max(w_top * 0.5, 0.12)
        hb = max(w_bot * 0.5, 0.12)
        dh = max(z_top - z_bot, 0.12)

        poles_top = [
            FreeCAD.Vector(x_offset - hb, y, z_bot),
            FreeCAD.Vector(x_offset - ht * 1.02, y, z_bot + dh * 0.65),
            FreeCAD.Vector(x_offset - ht * 0.45, y, z_bot + dh * 1.04),
            FreeCAD.Vector(x_offset + ht * 0.45, y, z_bot + dh * 1.04),
            FreeCAD.Vector(x_offset + ht * 1.02, y, z_bot + dh * 0.65),
            FreeCAD.Vector(x_offset + hb, y, z_bot),
        ]
        c_top = Part.BSplineCurve()
        c_top.buildFromPoles(poles_top)

        poles_bot = [
            FreeCAD.Vector(x_offset + hb, y, z_bot),
            FreeCAD.Vector(x_offset + hb * 0.4, y, z_bot + dh * 0.08),
            FreeCAD.Vector(x_offset - hb * 0.4, y, z_bot + dh * 0.08),
            FreeCAD.Vector(x_offset - hb, y, z_bot),
        ]
        c_bot = Part.BSplineCurve()
        c_bot.buildFromPoles(poles_bot)
        return Part.Wire([c_top.toShape(), c_bot.toShape()])

    def _loft_planar_wires(self, wires, ruled=False):
        faces = [Part.Face(w) for w in wires]
        try:
            return Part.makeLoft(faces, True, ruled)
        except Exception:
            return Part.makeLoft(wires, True, True)

    # ------------------------------------------------------------------
    # 解剖学的な体幅・殻高エンベロープ（オカダンゴムシのカプセル型体型）
    # ------------------------------------------------------------------
    def _body_envelope(self, s, width, shell_h):
        """s in [0, 1] に対する体幅とアーチ高さを返す"""
        s = min(max(s, 0.0), 1.0)
        if s < 0.085:
            # 頭部領域
            u = s / 0.085
            wf = 0.46 + 0.16 * math.sin(0.5 * math.pi * u)
            hf = 0.50 + 0.22 * math.sin(0.5 * math.pi * u)
        elif s < 0.22:
            # 第1胸節（前胸背板：頭部の後ろで一気に本来の体幅へ広がる）
            u = (s - 0.085) / 0.135
            wf = 0.80 + 0.19 * (1.0 - (1.0 - u) ** 2.4)
            hf = 0.82 + 0.17 * (1.0 - (1.0 - u) ** 2.2)
        elif s < 0.73:
            # 第2?第7胸節（オカダンゴムシ特有の平行に近い堂々とした胴体）
            u = (s - 0.22) / 0.51
            mid_bulge = math.sin(math.pi * u)
            wf = 0.99 + 0.015 * mid_bulge - 0.04 * (u ** 2.2)
            hf = 0.99 + 0.020 * mid_bulge - 0.05 * (u ** 2.0)
        else:
            # 腹部第1?5節 -> 尾節・尾肢（滑らかな半円ドーム状に窄まるお尻）
            u = min(1.0, (s - 0.73) / 0.27)
            dome = math.sqrt(max(0.02, 1.0 - (u ** 1.85) * 0.94))
            wf = 0.95 * dome
            hf = 0.94 * (0.28 + 0.72 * dome)
        return width * wf, shell_h * hf

    # ------------------------------------------------------------------
    # 特殊部位（頭部・集合眼・前胸前側角・尾節＆尾肢）
    # ------------------------------------------------------------------
    def _build_head_and_eyes(self, w_head, h_head, L_head, has_antennae):
        """丸みのある額・頭楯・口器を備えた頭部ソリッドと、個眼クラスタの集合眼を生成"""
        w0 = self._create_dome_block_wire(
            w_head * 0.62, w_head * 0.48, h_head * 0.16, h_head * 0.52, -L_head * 0.08
        )
        w1 = self._create_dome_block_wire(
            w_head * 0.88, w_head * 0.76, h_head * 0.10, h_head * 0.84, L_head * 0.22
        )
        w2 = self._create_dome_block_wire(
            w_head * 1.00, w_head * 0.90, h_head * 0.10, h_head * 0.97, L_head * 0.64
        )
        w3 = self._create_dome_block_wire(
            w_head * 0.95, w_head * 0.86, h_head * 0.14, h_head * 0.92, L_head * 1.28
        )
        head_solid = self._loft_planar_wires([w0, w1, w2, w3], ruled=False)

        # 口器（顎脚・上唇の小さな膨らみ）
        mouth_parts = []
        mw0 = self._create_dome_block_wire(
            w_head * 0.36, w_head * 0.28, h_head * 0.03, h_head * 0.22, L_head * 0.06
        )
        mw1 = self._create_dome_block_wire(
            w_head * 0.44, w_head * 0.34, h_head * 0.02, h_head * 0.24, L_head * 0.45
        )
        mw2 = self._create_dome_block_wire(
            w_head * 0.38, w_head * 0.30, h_head * 0.06, h_head * 0.22, L_head * 0.82
        )
        mouth_parts.append(self._loft_planar_wires([mw0, mw1, mw2], ruled=False))

        # 集合眼（個眼オマチディアが粒状に集まった複眼）
        eye_parts = []
        if has_antennae:
            base_r = max(0.18, w_head * 0.075)
            om_r = base_r * 0.44
            ey = L_head * 0.56
            ez = h_head * 0.48
            for sign in (-1.0, 1.0):
                ex = sign * (w_head * 0.46)
                center = FreeCAD.Vector(ex, ey, ez)
                eye_parts.append(Part.makeSphere(base_r, center))

                out_n = FreeCAD.Vector(sign * 0.86, -0.22, 0.46)
                out_n.normalize()
                u_t = FreeCAD.Vector(0.22, 0.96, 0.16)
                u_t.normalize()
                v_t = out_n.cross(u_t)
                v_t.normalize()

                eye_parts.append(Part.makeSphere(om_r, center + out_n * (base_r * 0.74)))
                for idx in range(6):
                    ang = math.radians(idx * 60.0)
                    offset = (
                        out_n * (base_r * 0.64)
                        + (u_t * math.cos(ang) + v_t * math.sin(ang)) * (base_r * 0.48)
                    )
                    eye_parts.append(Part.makeSphere(om_r * 0.92, center + offset))

        return head_solid, mouth_parts, eye_parts

    def _build_pronotum_lobes(self, w_front, h_front, L_seg):
        """第1胸節の左右前端から頭部の両脇を包み込む前側角（襟）を生成"""
        lobes = []
        extend_fwd = L_seg * 0.36
        for sign in (-1.0, 1.0):
            x_tip = sign * (w_front * 0.43)
            x_mid = sign * (w_front * 0.46)
            x_base = sign * (w_front * 0.45)

            lw0 = self._create_dome_block_wire(
                w_front * 0.08, w_front * 0.06,
                h_front * 0.16, h_front * 0.36, -extend_fwd, x_offset=x_tip
            )
            lw1 = self._create_dome_block_wire(
                w_front * 0.15, w_front * 0.12,
                h_front * 0.11, h_front * 0.56, -extend_fwd * 0.30, x_offset=x_mid
            )
            lw2 = self._create_dome_block_wire(
                w_front * 0.20, w_front * 0.16,
                h_front * 0.09, h_front * 0.68, L_seg * 0.28, x_offset=x_base
            )
            lobes.append(self._loft_planar_wires([lw0, lw1, lw2], ruled=False))
        return lobes

    def _build_tail_complex(self, w_front, h_front, L_tail):
        """
        オカダンゴムシ特有の丸い後端：
        中央の逆台形ドーム状の尾節 (Telson) ＋ 左右の隙間を埋める平板尾肢 (Uropods)
        """
        parts = []

        # 1. 中央の尾節（Telson：逆台形の盾形ドーム）
        tw0 = self._create_dome_block_wire(
            w_front * 0.56, w_front * 0.50, h_front * 0.16, h_front * 0.98, 0.0
        )
        tw1 = self._create_dome_block_wire(
            w_front * 0.44, w_front * 0.40, h_front * 0.08, h_front * 0.72, L_tail * 0.56
        )
        tw2 = self._create_dome_block_wire(
            w_front * 0.32, w_front * 0.28, h_front * 0.02, h_front * 0.34, L_tail
        )
        parts.append(self._loft_planar_wires([tw0, tw1, tw2], ruled=False))

        # 2. 左右1対の尾肢外肢（Uropods：尾節の両脇にピタッと並び半円輪郭を作るプレート）
        for sign in (-1.0, 1.0):
            uw0 = self._create_dome_block_wire(
                w_front * 0.22, w_front * 0.19,
                h_front * 0.10, h_front * 0.76, 0.0,
                x_offset=sign * (w_front * 0.37),
            )
            uw1 = self._create_dome_block_wire(
                w_front * 0.20, w_front * 0.18,
                h_front * 0.04, h_front * 0.54, L_tail * 0.48,
                x_offset=sign * (w_front * 0.30),
            )
            uw2 = self._create_dome_block_wire(
                w_front * 0.13, w_front * 0.11,
                h_front * 0.02, h_front * 0.28, L_tail * 0.88,
                x_offset=sign * (w_front * 0.21),
            )
            parts.append(self._loft_planar_wires([uw0, uw1, uw2], ruled=False))

        return parts

    # ------------------------------------------------------------------
    # メイン生成処理
    # ------------------------------------------------------------------
    def create_dangomushi(
        self, total_length, width, height, curl_percent,
        color_idx, has_antennae, has_legs, print_thick=False
    ):
        lang = get_language()

        # (甲殻カラー, 脚・触角・腹面カラー, 複眼カラー)
        palettes = [
            ((0.15, 0.16, 0.19), (0.34, 0.34, 0.36), (0.04, 0.04, 0.05)),  # Natural Black
            ((0.40, 0.42, 0.45), (0.66, 0.65, 0.62), (0.05, 0.05, 0.06)),  # Slate Gray
            ((0.88, 0.87, 0.83), (0.93, 0.91, 0.86), (0.18, 0.08, 0.09)),  # Albino White
            ((0.43, 0.29, 0.20), (0.68, 0.57, 0.47), (0.05, 0.04, 0.04)),  # Terra Brown
        ]
        shell_color, limb_color, eye_color = palettes[min(max(color_idx, 0), len(palettes) - 1)]

        curl = min(max(curl_percent / 100.0, 0.0), 1.0)
        fold_t = curl ** 0.82
        thick_mul = 1.45 if print_thick else 1.0
        size_scale = total_length / 30.0

        # 解剖学に基づく14節の背面比率（頭1 + 第1胸節[大] + 第2-7胸節 + 腹節1-5 + 尾節1）
        seg_ratios = [
            0.085,                                      # k=0: 頭部
            0.135,                                      # k=1: 第1胸節（前胸背板）
            0.088, 0.090, 0.090, 0.090, 0.088, 0.082,   # k=2..7: 第2?7胸節
            0.036, 0.036,                               # k=8..9: 第1?2腹節
            0.039, 0.038, 0.037,                        # k=10..12: 第3?5腹節
            0.066,                                      # k=13: 尾節＋尾肢
        ]
        s_starts = [0.0]
        for r in seg_ratios:
            s_starts.append(s_starts[-1] + r)

        # 0%で自然な歩行アーチ(13°)、100%で頭と尾節が向き合う完全球体(314°)
        total_bend_angle = math.radians(13.0 + 301.0 * (curl ** 1.03))
        dorsal_arc_len = total_length * (1.0 + 0.08 * curl)
        r_outer_natural = dorsal_arc_len / total_bend_angle

        # 歩行時の全高が指定 height になり、100%丸まり時も中心で突き抜けない殻高を計算
        shell_h_base = height * 0.68
        leg_drop_base = height * 0.24
        shell_h = min(shell_h_base, r_outer_natural * 0.86) if curl > 0.35 else shell_h_base
        r_belly = max(shell_h * 0.14, r_outer_natural - shell_h)

        # 前後対称アーチ（中央の第4胸節が水平頂点になるよう -Θ/2 ? +Θ/2 に配置）
        half_bend = 0.5 * total_bend_angle
        cos_edge = math.cos(half_bend)

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("DangomushiDesign")
        doc.openTransaction("CreateDangomushi")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ダンゴムシ生成", lang),
                    initial_text=translate_text("解剖学的ボディラインを計算中...", lang),
                )

                shell_shapes = []
                eye_shapes = []
                limb_shapes = []

                for k in range(14):
                    bar.update(8 + int(82 * (k / 14.0)))

                    s0 = s_starts[k]
                    s1 = s_starts[k + 1]
                    ds = s1 - s0

                    alpha0 = -half_bend + s0 * total_bend_angle
                    alpha1 = -half_bend + s1 * total_bend_angle
                    alpha_mid = 0.5 * (alpha0 + alpha1)
                    d_alpha = alpha1 - alpha0

                    chord_k = 2.0 * r_belly * math.sin(0.5 * d_alpha)
                    arc_outer_k = (r_belly + shell_h) * d_alpha
                    # 丸まったときに背面の隙間が開かないよう重なり代を連動
                    L_k = max(chord_k, ds * total_length * (1.0 - 0.18 * curl))
                    if k == 0:
                        overlap = L_k * 0.32
                    elif k < 12:
                        overlap = max(L_k * 0.42, (arc_outer_k - chord_k) * 0.95)
                    elif k == 12:
                        overlap = max(L_k * 0.28, (arc_outer_k - chord_k) * 0.60)
                    else:
                        overlap = 0.0

                    L_seg = L_k + overlap
                    s_end_eff = min(1.0, s0 + ds * (L_seg / max(1e-4, L_k)))
                    s_mid_eff = 0.5 * (s0 + s_end_eff)

                    w_f, h_f = self._body_envelope(s0, width, shell_h)
                    w_m, h_m = self._body_envelope(s_mid_eff, width, shell_h)
                    w_b, h_b = self._body_envelope(s_end_eff, width, shell_h)

                    local_shells = []
                    local_eyes = []
                    local_limbs = []

                    # --------------------------------------------------
                    # A. 頭部（k == 0）：頭部ドーム・口器・集合眼・カギ状触角
                    # --------------------------------------------------
                    if k == 0:
                        head_solid, mouth_parts, eye_parts = self._build_head_and_eyes(
                            w_m, h_m, L_k, has_antennae
                        )
                        local_shells.append(head_solid)
                        local_limbs.extend(mouth_parts)
                        local_eyes.extend(eye_parts)

                        if has_antennae:
                            ant_r_base = max(0.14, 0.28 * size_scale * thick_mul)
                            ant_radii = [
                                ant_r_base * 1.10,
                                ant_r_base * 0.95,
                                ant_r_base * 0.85,
                                ant_r_base * 0.72,
                                ant_r_base * 0.52,
                                ant_r_base * 0.24,
                            ]
                            for sign in (-1.0, 1.0):
                                # 歩行時のカギ状（肘折れ5節）ポーズ
                                walk_pts = [
                                    FreeCAD.Vector(sign * w_m * 0.18, L_k * 0.42, h_m * 0.34),
                                    FreeCAD.Vector(sign * w_m * 0.28, L_k * 0.06, h_m * 0.26),
                                    FreeCAD.Vector(sign * w_m * 0.52, -total_length * 0.045, h_m * 0.20),
                                    FreeCAD.Vector(sign * w_m * 0.43, -total_length * 0.140, h_m * 0.04),
                                    FreeCAD.Vector(sign * w_m * 0.50, -total_length * 0.190, -h_m * 0.15),
                                    FreeCAD.Vector(sign * w_m * 0.46, -total_length * 0.230, -h_m * 0.32),
                                ]
                                # 球体丸まり時の腹面収納ポーズ
                                fold_pts = [
                                    FreeCAD.Vector(sign * w_m * 0.18, L_k * 0.42, h_m * 0.34),
                                    FreeCAD.Vector(sign * w_m * 0.25, L_k * 0.16, h_m * 0.24),
                                    FreeCAD.Vector(sign * w_m * 0.36, L_k * 0.48, h_m * 0.16),
                                    FreeCAD.Vector(sign * w_m * 0.30, L_k * 1.15, h_m * 0.12),
                                    FreeCAD.Vector(sign * w_m * 0.23, L_k * 1.55, h_m * 0.14),
                                    FreeCAD.Vector(sign * w_m * 0.17, L_k * 1.85, h_m * 0.16),
                                ]
                                cur_pts = [
                                    walk_pts[idx] * (1.0 - fold_t) + fold_pts[idx] * fold_t
                                    for idx in range(len(walk_pts))
                                ]
                                local_limbs.extend(self._make_limb_list(cur_pts, ant_radii))

                    # --------------------------------------------------
                    # B. 尾部（k == 13）：盾形ドームの尾節 ＋ 左右1対の尾肢
                    # --------------------------------------------------
                    elif k == 13:
                        tail_len = max(L_k * 1.05, total_length * 0.066)
                        local_shells.extend(self._build_tail_complex(w_f, h_f, tail_len))

                    # --------------------------------------------------
                    # C. 胸部第1?7節 & 腹部第1?5節（瓦状アーチ背板＋側板）
                    # --------------------------------------------------
                    else:
                        # 第1・第2腹節 (k=8, 9) は側板の張り出しが小さく控えめ
                        if k in (8, 9):
                            flare_f, flare_m, flare_b = 0.94, 0.96, 0.97
                            sk_f = h_f * 0.18
                        else:
                            flare_f, flare_m, flare_b = 0.99, 1.02, 1.04
                            sk_f = h_f * 0.15

                        # 前縁を少し絞って裾を上げ、後縁を持ち上げて裾を下げることで瓦の段差を再現
                        wf_wire = self._create_tergite_wire(
                            w_f * 0.935, h_f * 0.925, 0.0, z_skirt=sk_f, flare=flare_f
                        )
                        wm_wire = self._create_tergite_wire(
                            w_m * 1.000, h_m * 1.005, L_seg * 0.54, z_skirt=h_m * 0.04, flare=flare_m
                        )
                        wb_wire = self._create_tergite_wire(
                            w_b * 1.022, h_b * 1.016, L_seg, z_skirt=0.0, flare=flare_b
                        )
                        seg_solid = self._loft_planar_wires([wf_wire, wm_wire, wb_wire], ruled=False)

                        # 第1胸節 (k == 1) には頭部の両脇を囲む前側角（襟）を一体化
                        if k == 1:
                            lobes = self._build_pronotum_lobes(w_f, h_f, L_seg)
                            try:
                                fused_p1 = seg_solid.multiFuse(lobes)
                                cleaned_p1 = fused_p1.removeSplitter()
                                if cleaned_p1 and not cleaned_p1.isNull() and cleaned_p1.Solids:
                                    seg_solid = cleaned_p1
                                else:
                                    local_shells.extend(lobes)
                            except Exception:
                                local_shells.extend(lobes)

                        local_shells.append(seg_solid)

                    # --------------------------------------------------
                    # D. 7対14本の歩脚（胸部 k = 1..7 に配置・丸まり収納連動）
                    # --------------------------------------------------
                    if 1 <= k <= 7 and has_legs:
                        t_leg = (k - 1) / 6.0
                        yaw_rad = math.radians(36.0 - 76.0 * t_leg)
                        leg_scale = 0.88 + 0.14 * math.sin(math.pi * t_leg)

                        # 歩行アーチによる節ごとの浮き高さを補正し、14本の爪先を地面に揃える
                        arch_lift = max(0.0, r_belly * (math.cos(alpha_mid) - cos_edge))
                        drop_k = leg_drop_base + arch_lift * (1.0 - curl)

                        reach_xy = (w_m * 0.24) * leg_scale
                        dy_full = reach_xy * math.sin(yaw_rad)
                        out_x = math.cos(yaw_rad) * 0.35 + 0.65
                        base_y = L_k * 0.48

                        r_leg0 = max(0.16, 0.34 * size_scale * leg_scale * thick_mul)
                        leg_radii = [
                            r_leg0 * 1.05,
                            r_leg0 * 0.92,
                            r_leg0 * 0.82,
                            r_leg0 * 0.70,
                            r_leg0 * 0.48,
                            r_leg0 * 0.20,
                        ]

                        for sign in (-1.0, 1.0):
                            # 歩行スタンス（側板の下から膝が覗き、先端の爪が地面を掴む5節構造）
                            walk_leg = [
                                FreeCAD.Vector(sign * w_m * 0.13, base_y, h_m * 0.28),
                                FreeCAD.Vector(sign * w_m * 0.23, base_y + dy_full * 0.15, h_m * 0.19),
                                FreeCAD.Vector(sign * w_m * 0.42, base_y + dy_full * 0.42, h_m * 0.09),
                                FreeCAD.Vector(
                                    sign * w_m * (0.50 + 0.08 * out_x * leg_scale),
                                    base_y + dy_full * 0.74,
                                    h_m * 0.12,
                                ),
                                FreeCAD.Vector(
                                    sign * w_m * (0.57 + 0.12 * out_x * leg_scale),
                                    base_y + dy_full * 0.95,
                                    -drop_k * 0.68,
                                ),
                                FreeCAD.Vector(
                                    sign * w_m * (0.54 + 0.11 * out_x * leg_scale),
                                    base_y + dy_full * 1.00,
                                    -drop_k,
                                ),
                            ]
                            # 球体丸まり時のV字折りたたみ収納ポーズ（側板裏ポケット内へ格納）
                            fold_leg = [
                                FreeCAD.Vector(sign * w_m * 0.13, base_y, h_m * 0.28),
                                FreeCAD.Vector(sign * w_m * 0.20, base_y + dy_full * 0.08, h_m * 0.21),
                                FreeCAD.Vector(sign * w_m * 0.31, base_y + dy_full * 0.18, h_m * 0.26),
                                FreeCAD.Vector(sign * w_m * 0.38, base_y + dy_full * 0.26, h_m * 0.31),
                                FreeCAD.Vector(sign * w_m * 0.21, base_y + dy_full * 0.22, h_m * 0.18),
                                FreeCAD.Vector(sign * w_m * 0.06, base_y + dy_full * 0.18, h_m * 0.16),
                            ]
                            cur_leg = [
                                walk_leg[idx] * (1.0 - fold_t) + fold_leg[idx] * fold_t
                                for idx in range(len(walk_leg))
                            ]
                            local_limbs.extend(self._make_limb_list(cur_leg, leg_radii))

                    # --------------------------------------------------
                    # E. 円弧スパインへの順運動学配置（前後対称アーチ?真球）
                    # --------------------------------------------------
                    pos_y = r_belly * math.sin(alpha0)
                    pos_z = r_belly * (math.cos(alpha0) - cos_edge)
                    seg_plc = FreeCAD.Placement(
                        FreeCAD.Vector(0.0, pos_y, pos_z),
                        FreeCAD.Rotation(FreeCAD.Vector(1.0, 0.0, 0.0), -math.degrees(alpha_mid)),
                    )

                    for shp in local_shells:
                        sc = shp.copy()
                        sc.Placement = seg_plc.multiply(sc.Placement)
                        shell_shapes.append(sc)
                    for shp in local_eyes:
                        sc = shp.copy()
                        sc.Placement = seg_plc.multiply(sc.Placement)
                        eye_shapes.append(sc)
                    for shp in local_limbs:
                        sc = shp.copy()
                        sc.Placement = seg_plc.multiply(sc.Placement)
                        limb_shapes.append(sc)

                bar.update(94, translate_text("FreeCADへモデルを出力中...", lang))

                all_shapes = shell_shapes + eye_shapes + limb_shapes
                dangomushi_shape = Part.makeCompound(all_shapes)

                # Y中央揃え ＆ 最下点を Z = 0（地面）に自動接地
                bb = dangomushi_shape.BoundBox
                shift_vec = FreeCAD.Vector(
                    0.0,
                    -0.5 * (bb.YMin + bb.YMax),
                    -bb.ZMin,
                )
                dangomushi_shape.translate(shift_vec)

                obj = doc.addObject("Part::Feature", "Dangomushi_Printable")
                obj.Shape = dangomushi_shape

                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = shell_color
                    obj.ViewObject.DisplayMode = "Shaded"
                    try:
                        obj.ViewObject.Deviation = 0.08
                    except Exception:
                        pass
                    try:
                        if hasattr(obj.ViewObject, "ShapeMaterial"):
                            obj.ViewObject.ShapeMaterial.Shininess = 0.72
                            obj.ViewObject.ShapeMaterial.SpecularColor = (0.55, 0.55, 0.58)
                        elif hasattr(obj.ViewObject, "Shininess"):
                            obj.ViewObject.Shininess = 0.72
                    except Exception:
                        pass

                    # 1オブジェクトのまま「甲殻・複眼・脚/触角」を面単位でリアルに色分け
                    try:
                        n_shell_f = sum(len(s.Faces) for s in shell_shapes)
                        n_eye_f = sum(len(s.Faces) for s in eye_shapes)
                        n_limb_f = sum(len(s.Faces) for s in limb_shapes)
                        if (n_shell_f + n_eye_f + n_limb_f) == len(dangomushi_shape.Faces):
                            obj.ViewObject.DiffuseColor = (
                                [shell_color] * n_shell_f
                                + [eye_color] * n_eye_f
                                + [limb_color] * n_limb_f
                            )
                    except Exception:
                        pass

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"Dangomushi creation error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"An error occurred during creation:\n{str(e)}"
                if lang == "English"
                else f"生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_Dangomushi", Tool_MakeDangomushi())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeScarfHanger.py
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


class ScarfHangerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(ScarfHangerDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle(
            "Scarf & Tie Hanger Generator" if is_en else "スカーフ・ネクタイハンガー作成"
        )
        self.resize(410, 340)

        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "マルチリング型 (スカーフ・ストール用 2段輪)",
            "段違いオープンバー型 (ネクタイ・ベルト用)"
        ])

        self.lbl_count = QtWidgets.QLabel("<b>横並びの輪の数 (2段構成):</b>")
        self.spin_count = QtWidgets.QSpinBox()
        self.spin_count.setRange(2, 5)
        self.spin_count.setValue(3)
        self.spin_count.setSuffix(" 列" if not is_en else " cols")

        self.lbl_size = QtWidgets.QLabel("<b>1つのリング内径:</b>")
        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(38.0, 90.0)
        self.spin_size.setSingleStep(5.0)
        self.spin_size.setValue(58.0)
        self.spin_size.setSuffix(" mm")

        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(4.0, 10.0)
        self.spin_thick.setSingleStep(0.5)
        self.spin_thick.setValue(6.0)
        self.spin_thick.setSuffix(" mm")

        self.spin_hook = QtWidgets.QDoubleSpinBox()
        self.spin_hook.setRange(24.0, 52.0)
        self.spin_hook.setSingleStep(2.0)
        self.spin_hook.setValue(36.0)
        self.spin_hook.setSuffix(" mm")

        self.chk_grip = QtWidgets.QCheckBox(
            "Add anti-slip bead ribs on rings/bars"
            if is_en
            else "ズレ落ち防止の滑り止めビード節を付ける"
        )
        self.chk_grip.setChecked(True)

        layout.addRow("<b>スタイル:</b>", self.combo_style)
        layout.addRow(self.lbl_count, self.spin_count)
        layout.addRow(self.lbl_size, self.spin_size)
        layout.addRow("<b>フレームの太さ:</b>", self.spin_thick)
        layout.addRow("<b>クローゼット掛けフック内径:</b>", self.spin_hook)
        layout.addRow("", self.chk_grip)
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
        if idx == 0:
            self.lbl_count.setText(translate_text("<b>横並びの輪の数 (2段で計2倍):</b>", get_language()))
            self.lbl_size.setText(translate_text("<b>1つのリング内径:</b>", get_language()))
            self.spin_count.setRange(2, 5)
            self.spin_count.setValue(3)
            self.spin_count.setSuffix(" 列" if not is_en else " cols")
            self.spin_size.setRange(38.0, 90.0)
            self.spin_size.setValue(58.0)
        else:
            self.lbl_count.setText(translate_text("<b>掛けバーの段数:</b>", get_language()))
            self.lbl_size.setText(translate_text("<b>バーの有効長さ (幅):</b>", get_language()))
            self.spin_count.setRange(3, 8)
            self.spin_count.setValue(5)
            self.spin_count.setSuffix(" 段" if not is_en else " bars")
            self.spin_size.setRange(90.0, 260.0)
            self.spin_size.setValue(165.0)

    def get_values(self):
        return {
            "style": self.combo_style.currentIndex(),
            "count": int(self.spin_count.value()),
            "size": float(self.spin_size.value()),
            "thick": float(self.spin_thick.value()),
            "hook_d": float(self.spin_hook.value()),
            "with_grip": self.chk_grip.isChecked(),
        }


class Tool_MakeScarfHanger:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "scarfhanger.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "shook.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "スカーフ・ネクタイハンガー作成",
            "ToolTip": "マルチリング型・段違いオープンバー型のスカーフ＆ネクタイハンガーを生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _fuse_all_verified(self, raw_parts):
        """
        体積・外寸の健全性検証付きブーリアン融合。
        一括 multiFuse で一部ソリッドの消滅や裏返りが起きた場合も自動検知し、
        1パーツずつ検証しながら安全に段階融合する。
        """
        parts = [p for p in raw_parts if p is not None and not p.isNull() and p.Solids]
        if not parts:
            raise RuntimeError("No valid hanger parts were generated.")
        if len(parts) == 1:
            return parts[0]

        sum_vol = sum(max(0.0, p.Volume) for p in parts)
        exp_xmin = min(p.BoundBox.XMin for p in parts)
        exp_xmax = max(p.BoundBox.XMax for p in parts)
        exp_ymin = min(p.BoundBox.YMin for p in parts)
        exp_ymax = max(p.BoundBox.YMax for p in parts)
        exp_w = max(1.0, exp_xmax - exp_xmin)
        exp_h = max(1.0, exp_ymax - exp_ymin)

        def is_healthy(cand):
            if cand is None or cand.isNull() or not cand.Solids:
                return False
            try:
                if not cand.isValid():
                    return False
            except Exception:
                pass
            vol = cand.Volume
            if vol < sum_vol * 0.45 or vol > sum_vol * 1.05:
                return False
            bb = cand.BoundBox
            if (bb.XMax - bb.XMin) < exp_w * 0.94 or (bb.YMax - bb.YMin) < exp_h * 0.94:
                return False
            return True

        base = parts[0]
        rest = parts[1:]
        for tol in (1e-3, 1e-2, 0.0):
            try:
                fused = base.multiFuse(rest, tol) if tol > 0.0 else base.multiFuse(rest)
                if is_healthy(fused):
                    cleaned = self._safe_remove_splitter(fused)
                    return cleaned if is_healthy(cleaned) else fused
            except Exception:
                continue

        # フォールバック: 1パーツずつ体積減少（裏返り）が起きないことを確認しながら融合
        cur = base
        unfused = []
        for p in rest:
            prev_vol = cur.Volume
            merged = None
            for tol in (1e-3, 1e-2):
                try:
                    cand = cur.fuse(p, tol)
                    if (
                        cand is not None
                        and not cand.isNull()
                        and cand.Solids
                        and cand.Volume >= prev_vol * 0.98
                    ):
                        merged = cand
                        break
                except Exception:
                    continue
            if merged is not None:
                cur = merged
            else:
                unfused.append(p)

        cur = self._safe_remove_splitter(cur)
        if unfused:
            return Part.makeCompound([cur] + unfused)
        return cur

    def _make_rounded_collar(self, center, axis_dir, half_span, half_z, length):
        """
        リングやバーの接合部を包み込む角丸オーバル結束クリップ（解析曲面：平面＋円柱のみ）を生成。
        axis_dir == 'Y': Y軸方向に押し出し（XZ断面が半幅 half_span, 半厚 half_z）
        axis_dir == 'X': X軸方向に押し出し（YZ断面が半幅 half_span, 半厚 half_z）
        """
        hu = max(1.0, half_span)
        hv = max(1.0, half_z)
        r = max(0.4, min(hu, hv) * 0.46)
        s = r * math.sqrt(0.5)

        if axis_dir == "Y":
            u0, v0 = center.x, center.z
            y0 = center.y - length * 0.5
            to_3d = lambda u, v: FreeCAD.Vector(u, y0, v)
            ext_vec = FreeCAD.Vector(0.0, length, 0.0)
        else:
            u0, v0 = center.y, center.z
            x0 = center.x - length * 0.5
            to_3d = lambda u, v: FreeCAD.Vector(x0, u, v)
            ext_vec = FreeCAD.Vector(length, 0.0, 0.0)

        p0 = to_3d(u0 - hu + r, v0 - hv)
        p1 = to_3d(u0 + hu - r, v0 - hv)
        m_br = to_3d(u0 + hu - r + s, v0 - hv + r - s)
        p2 = to_3d(u0 + hu, v0 - hv + r)
        p3 = to_3d(u0 + hu, v0 + hv - r)
        m_tr = to_3d(u0 + hu - r + s, v0 + hv - r + s)
        p4 = to_3d(u0 + hu - r, v0 + hv)
        p5 = to_3d(u0 - hu + r, v0 + hv)
        m_tl = to_3d(u0 - hu + r - s, v0 + hv - r + s)
        p6 = to_3d(u0 - hu, v0 + hv - r)
        p7 = to_3d(u0 - hu, v0 - hv + r)
        m_bl = to_3d(u0 - hu + r - s, v0 - hv + r - s)

        wire = Part.Wire([
            Part.makeLine(p0, p1),
            Part.Arc(p1, m_br, p2).toShape(),
            Part.makeLine(p2, p3),
            Part.Arc(p3, m_tr, p4).toShape(),
            Part.makeLine(p4, p5),
            Part.Arc(p5, m_tl, p6).toShape(),
            Part.makeLine(p6, p7),
            Part.Arc(p7, m_bl, p0).toShape(),
        ])
        return Part.Face(wire).extrude(ext_vec)

    def _create_top_hook(self, y_neck, hook_d, thick):
        """
        首元カラーから滑らかに立ち上がるクローゼット掛けフック。
        直線ステム＋首曲げ円弧＋メイン円弧を厳密G1接線連続の1本ワイヤーで一発スイープする。
        """
        r_wire = thick * 0.5
        # 首元カラーより明確に細い線径にして同径接触を防ぐ
        r_hw = max(1.8, r_wire * 0.90)
        R = (hook_d * 0.5) + r_hw
        r1 = max(6.0, R * 0.42)

        y_s0 = y_neck + max(8.0, thick * 1.4)
        dy = math.sqrt(R * R + 2.0 * r1 * R)
        cy = y_s0 + dy

        p_start = FreeCAD.Vector(0.0, y_neck, 0.0)
        p0 = FreeCAD.Vector(0.0, y_s0, 0.0)
        p1 = FreeCAD.Vector((r1 * R) / (r1 + R), y_s0 + (r1 * dy) / (r1 + R), 0.0)

        # 首曲げ円弧の中点 (中心 C1 = (r1, y_s0))
        ang1 = math.atan2(p1.y - y_s0, p1.x - r1)
        ang_m1 = 0.5 * (math.pi + ang1)
        pm1 = FreeCAD.Vector(r1 + r1 * math.cos(ang_m1), y_s0 + r1 * math.sin(ang_m1), 0.0)

        # メインフック円弧の中点と終点 (中心 C2 = (0, cy))
        ang_start = math.atan2(p1.y - cy, p1.x)
        ang_end = math.radians(162.0)
        ang_m2 = 0.5 * (ang_start + ang_end)
        pm2 = FreeCAD.Vector(R * math.cos(ang_m2), cy + R * math.sin(ang_m2), 0.0)
        p_end = FreeCAD.Vector(R * math.cos(ang_end), cy + R * math.sin(ang_end), 0.0)

        e1 = Part.makeLine(p_start, p0)
        e2 = Part.Arc(p0, pm1, p1).toShape()
        e3 = Part.Arc(p1, pm2, p_end).toShape()
        spine = Part.Wire([e1, e2, e3])

        prof = Part.Wire([Part.makeCircle(r_hw, p_start, FreeCAD.Vector(0.0, 1.0, 0.0))])
        hook_pipe = spine.makePipeShell([prof], True, True)

        # フック先端の保護ボール（パイプ径より1.26倍大きくして端面を完全内包）
        tip_ball = Part.makeSphere(r_hw * 1.26, p_end)

        # 首元を束ねる縦長ボスカラー
        neck_collar = self._make_rounded_collar(
            FreeCAD.Vector(0.0, y_neck + r_wire * 0.35, 0.0),
            "Y",
            r_wire * 1.38,
            r_wire * 1.28,
            r_wire * 3.0,
        )
        return [neck_collar, hook_pipe, tip_ball]

    # ------------------------------------------------------------------
    # スタイル0: マルチリング型 (スカーフ・ストール用 2段輪)
    # ------------------------------------------------------------------
    def _create_multi_ring_hanger(self, vals, progress_cb=None, lang="日本語"):
        cols = vals["count"]
        ring_in_d = vals["size"]
        thick = vals["thick"]
        r_wire = thick * 0.5
        r_major = (ring_in_d * 0.5) + r_wire

        # リング外周同士が浅い接線交差を起こさないよう微少間隔を空け、太い結束クリップで剛結合する
        pitch_x = 2.0 * r_major + 2.30 * r_wire
        pitch_y = 2.0 * r_major + 2.30 * r_wire
        half_core_gap = (pitch_x * 0.5) - r_major  # 1.15 * r_wire

        parts = []
        y_rows = (0.0, -pitch_y)
        x_start = -0.5 * (cols - 1) * pitch_x

        # 滑り止めビード角度（クリップ位置 0/90/180/-90度 を避けた下部斜め位置）
        if r_major * math.radians(24.0) > r_wire * 2.7:
            grip_angles = (-136.0, -112.0, -68.0, -44.0)
        else:
            grip_angles = (-130.0, -50.0)

        # 1. 2段分のリング本体・オーバル結束クリップ・同心滑り止めビード
        for row_idx, cy in enumerate(y_rows):
            for c in range(cols):
                cx = x_start + c * pitch_x
                parts.append(Part.makeTorus(r_major, r_wire, FreeCAD.Vector(cx, cy, 0.0)))

                # 横隣リングとのオーバル結束クリップ
                if c < cols - 1:
                    xm = cx + pitch_x * 0.5
                    parts.append(
                        self._make_rounded_collar(
                            FreeCAD.Vector(xm, cy, 0.0),
                            "Y",
                            half_core_gap + r_wire * 1.18,
                            r_wire * 1.18,
                            r_wire * 2.2,
                        )
                    )

                # 上下段リングとのオーバル結束クリップ
                if row_idx == 0:
                    ym = cy - pitch_y * 0.5
                    parts.append(
                        self._make_rounded_collar(
                            FreeCAD.Vector(cx, ym, 0.0),
                            "X",
                            half_core_gap + r_wire * 1.18,
                            r_wire * 1.18,
                            r_wire * 2.2,
                        )
                    )

                # 滑り止めビード（リング芯線と同心に配置して直交交差にする）
                if vals["with_grip"]:
                    for g_deg in grip_angles:
                        ang = math.radians(g_deg)
                        bx = cx + r_major * math.cos(ang)
                        by = cy + r_major * math.sin(ang)
                        parts.append(Part.makeSphere(r_wire * 1.22, FreeCAD.Vector(bx, by, 0.0)))

        if progress_cb:
            progress_cb(52, translate_text("肩アーチフレームとフックを生成中...", lang))

        # 2. 上段リング頂点の留め具カラーと、一体連続スイープの肩アーチフレーム
        y_ring_top = r_major
        for c in range(cols):
            cx = x_start + c * pitch_x
            parts.append(
                self._make_rounded_collar(
                    FreeCAD.Vector(cx, y_ring_top, 0.0),
                    "Y",
                    r_wire * 1.28,
                    r_wire * 1.20,
                    r_wire * 2.3,
                )
            )

        x_right = -x_start
        x_left = x_start
        alpha = math.radians(22.0)
        r_b = min(r_major * 0.50, x_right * 0.28)
        r_c = min(r_major * 0.60, x_right * 0.32)

        y_l0 = y_ring_top - r_wire * 0.25
        y_l1 = y_ring_top + r_wire * 0.95

        # 左肩円弧 (C_L = (x_left + r_b, y_l1))
        c_lx = x_left + r_b
        th_l = math.pi * 0.5 + alpha
        th_lm = 0.5 * (math.pi + th_l)
        p_l0 = FreeCAD.Vector(x_left, y_l0, 0.0)
        p_l1 = FreeCAD.Vector(x_left, y_l1, 0.0)
        p_lm = FreeCAD.Vector(c_lx + r_b * math.cos(th_lm), y_l1 + r_b * math.sin(th_lm), 0.0)
        p_l2 = FreeCAD.Vector(c_lx + r_b * math.cos(th_l), y_l1 + r_b * math.sin(th_l), 0.0)

        # 中央頂点円弧 (C_M = (0, y_cm))
        pm1_x = -r_c * math.sin(alpha)
        pm1_y = p_l2.y + (pm1_x - p_l2.x) * math.tan(alpha)
        y_cm = pm1_y - r_c * math.cos(alpha)
        y_neck = y_cm + r_c

        p_m1 = FreeCAD.Vector(pm1_x, pm1_y, 0.0)
        p_apex = FreeCAD.Vector(0.0, y_neck, 0.0)
        p_m2 = FreeCAD.Vector(-pm1_x, pm1_y, 0.0)

        # 右肩円弧 (C_R = (x_right - r_b, y_l1))
        c_rx = x_right - r_b
        th_r = math.pi * 0.5 - alpha
        th_rm = 0.5 * th_r
        p_r2 = FreeCAD.Vector(-p_l2.x, p_l2.y, 0.0)
        p_rm = FreeCAD.Vector(c_rx + r_b * math.cos(th_rm), y_l1 + r_b * math.sin(th_rm), 0.0)
        p_r1 = FreeCAD.Vector(x_right, y_l1, 0.0)
        p_r0 = FreeCAD.Vector(x_right, y_l0, 0.0)

        arch_wire = Part.Wire([
            Part.makeLine(p_l0, p_l1),
            Part.Arc(p_l1, p_lm, p_l2).toShape(),
            Part.makeLine(p_l2, p_m1),
            Part.Arc(p_m1, p_apex, p_m2).toShape(),
            Part.makeLine(p_m2, p_r2),
            Part.Arc(p_r2, p_rm, p_r1).toShape(),
            Part.makeLine(p_r1, p_r0),
        ])
        r_sh = r_wire * 1.06
        sh_prof = Part.Wire([Part.makeCircle(r_sh, p_l0, FreeCAD.Vector(0.0, 1.0, 0.0))])
        shoulder_arch = arch_wire.makePipeShell([sh_prof], True, True)
        parts.append(shoulder_arch)

        # 中間列 (cols >= 3) の上段リング頂点と肩アーチを繋ぐ垂直ストラット
        r_strut = r_wire * 0.90
        for c in range(1, cols - 1):
            cx = x_start + c * pitch_x
            if abs(cx) <= r_c * math.sin(alpha):
                y_target = y_cm + math.sqrt(max(0.0, r_c * r_c - cx * cx))
            else:
                y_target = p_l2.y + (abs(cx) - abs(p_l2.x)) * math.tan(alpha)

            strut_h = y_target - y_ring_top
            if strut_h > 0.5:
                parts.append(
                    Part.makeCylinder(
                        r_strut, strut_h,
                        FreeCAD.Vector(cx, y_ring_top, 0.0),
                        FreeCAD.Vector(0.0, 1.0, 0.0)
                    )
                )
                # 肩アーチ側との交点にも小カラーを添えて端面を完全に包む
                if abs(cx) > 1e-3:
                    parts.append(
                        self._make_rounded_collar(
                            FreeCAD.Vector(cx, y_target, 0.0),
                            "Y",
                            r_wire * 1.22,
                            r_wire * 1.18,
                            r_wire * 2.0,
                        )
                    )

        # 3. クローゼット掛けフックと首元カラー
        parts.extend(self._create_top_hook(y_neck, vals["hook_d"], thick))

        if progress_cb:
            progress_cb(82, translate_text("全パーツを検証しながら一体化中...", lang))
        return self._fuse_all_verified(parts)

    # ------------------------------------------------------------------
    # スタイル1: 段違いオープンバー型 (ネクタイ・ベルト用)
    # ------------------------------------------------------------------
    def _create_tiered_bar_hanger(self, vals, progress_cb=None, lang="日本語"):
        bars_n = vals["count"]
        bar_len = vals["size"]
        thick = vals["thick"]
        r_wire = thick * 0.5
        bar_pitch = max(24.0, thick * 4.5)

        x_spine = bar_len * 0.5
        x_tip = -bar_len * 0.5
        y_top_bar = 0.0
        y_bot_bar = -(bars_n - 1) * bar_pitch

        parts = []

        # 1. メイン背骨フレーム（首元 -> 右肩カーブ -> 右側垂直背骨 を1本でスイープ）
        r_spine = r_wire * 1.10
        beta = math.radians(22.0)
        r_b = min(20.0, x_spine * 0.30)
        c_sh_x = x_spine - r_b
        y_v_top = y_top_bar

        th_tan = math.pi * 0.5 - beta
        th_sh_mid = 0.5 * th_tan
        p_tan = FreeCAD.Vector(
            c_sh_x + r_b * math.cos(th_tan), y_v_top + r_b * math.sin(th_tan), 0.0
        )
        p_sh_mid = FreeCAD.Vector(
            c_sh_x + r_b * math.cos(th_sh_mid), y_v_top + r_b * math.sin(th_sh_mid), 0.0
        )
        p_v_top = FreeCAD.Vector(x_spine, y_v_top, 0.0)
        p_v_bot = FreeCAD.Vector(x_spine, y_bot_bar, 0.0)

        y_neck = p_tan.y + p_tan.x * math.tan(beta)
        p_neck = FreeCAD.Vector(0.0, y_neck, 0.0)

        spine_wire = Part.Wire([
            Part.makeLine(p_neck, p_tan),
            Part.Arc(p_tan, p_sh_mid, p_v_top).toShape(),
            Part.makeLine(p_v_top, p_v_bot),
        ])
        tan_neck = p_tan - p_neck
        tan_neck.normalize()
        spine_prof = Part.Wire([Part.makeCircle(r_spine, p_neck, tan_neck)])
        parts.append(spine_wire.makePipeShell([spine_prof], True, True))
        parts.append(Part.makeSphere(r_spine * 1.22, p_v_bot))

        # 左肩の補助バランスブレース（両端をカラー内部に完全内包させた単一円柱）
        x_brace = -x_spine * 0.46
        p_brace = FreeCAD.Vector(x_brace, y_top_bar, 0.0)
        brace_vec = p_brace - p_neck
        r_brace = r_wire * 0.88
        brace_cyl = Part.makeCylinder(r_brace, brace_vec.Length)
        brace_cyl.Placement = FreeCAD.Placement(
            p_neck, FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), brace_vec)
        )
        parts.append(brace_cyl)
        parts.append(
            self._make_rounded_collar(
                p_brace, "X", r_wire * 1.26, r_wire * 1.20, r_wire * 2.4
            )
        )

        if progress_cb:
            progress_cb(48, translate_text("段違いオープンバーと滑り止め節を生成中...", lang))

        # 2. 各段の水平オープンバー（水平直線＋90度曲げ＋抜け止めリップを1本でスイープ）
        r_lip_bend = max(5.5, thick * 1.15)
        lip_straight = max(4.0, thick * 0.85)

        for i in range(bars_n):
            yb = -i * bar_pitch
            p_root = FreeCAD.Vector(x_spine, yb, 0.0)
            p_b0 = FreeCAD.Vector(x_tip + r_lip_bend, yb, 0.0)
            c_lx = x_tip + r_lip_bend
            c_ly = yb + r_lip_bend
            s45 = r_lip_bend * math.sqrt(0.5)
            p_bm = FreeCAD.Vector(c_lx - s45, c_ly - s45, 0.0)
            p_b1 = FreeCAD.Vector(x_tip, c_ly, 0.0)
            p_lip = FreeCAD.Vector(x_tip, c_ly + lip_straight, 0.0)

            bar_wire = Part.Wire([
                Part.makeLine(p_root, p_b0),
                Part.Arc(p_b0, p_bm, p_b1).toShape(),
                Part.makeLine(p_b1, p_lip),
            ])
            bar_prof = Part.Wire([Part.makeCircle(r_wire, p_root, FreeCAD.Vector(-1.0, 0.0, 0.0))])
            parts.append(bar_wire.makePipeShell([bar_prof], True, True))

            # 先端保護丸玉と右端背骨ジョイントカラー
            parts.append(Part.makeSphere(r_wire * 1.22, p_lip))
            parts.append(
                self._make_rounded_collar(
                    p_root, "Y", r_wire * 1.32, r_wire * 1.24, r_wire * 2.4
                )
            )

            # バー芯線と同心の滑り止めビード球
            if vals["with_grip"]:
                usable_x0 = x_tip + r_lip_bend + r_wire * 2.5
                usable_x1 = x_spine - r_wire * 3.0
                span = usable_x1 - usable_x0
                if span > 20.0:
                    n_beads = max(3, int(span / 24.0))
                    for b in range(n_beads):
                        bx = usable_x0 + span * ((b + 0.5) / float(n_beads))
                        # 最上段の左ブレースカラー位置との重複を回避
                        if i == 0 and abs(bx - x_brace) < r_wire * 2.6:
                            continue
                        parts.append(Part.makeSphere(r_wire * 1.22, FreeCAD.Vector(bx, yb, 0.0)))

        # 3. クローゼット掛けフックと首元カラー
        parts.extend(self._create_top_hook(y_neck, vals["hook_d"], thick))

        if progress_cb:
            progress_cb(82, translate_text("全パーツを検証しながら一体化中...", lang))
        return self._fuse_all_verified(parts)

    def Activated(self):
        lang = get_language()
        dlg = ScarfHangerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("FashionDesign")
        doc.openTransaction("CreateScarfHanger")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("スカーフ・ネクタイハンガー作成", lang),
                    initial_text=translate_text("ハンガー本体を生成中...", lang)
                )

                if vals["style"] == 0:
                    shape = self._create_multi_ring_hanger(vals, progress_cb=bar.update, lang=lang)
                    obj_name = "Scarf_MultiRing_Hanger"
                    color = (0.22, 0.36, 0.54)
                else:
                    shape = self._create_tiered_bar_hanger(vals, progress_cb=bar.update, lang=lang)
                    obj_name = "Tie_TieredBar_Hanger"
                    color = (0.28, 0.34, 0.42)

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
            FreeCAD.Console.PrintError(f"MakeScarfHanger error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create scarf/tie hanger:\n{str(e)}"
                if lang == "English"
                else f"ハンガーの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeScarfHanger", Tool_MakeScarfHanger())
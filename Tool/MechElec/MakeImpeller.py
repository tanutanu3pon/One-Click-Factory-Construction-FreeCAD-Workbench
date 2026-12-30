# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeImpeller.py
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


def _jis_keyway_dims(d):
    """JIS B 1301 平行キー溝の標準寸法 (幅 b_k, 穴側深さ t2) を返す"""
    if d <= 6.0:
        return 2.0, 1.0
    if d <= 8.0:
        return 2.0, 1.0
    if d <= 10.0:
        return 3.0, 1.4
    if d <= 12.0:
        return 4.0, 1.8
    if d <= 17.0:
        return 5.0, 2.3
    if d <= 22.0:
        return 6.0, 2.8
    if d <= 30.0:
        return 8.0, 3.3
    if d <= 38.0:
        return 10.0, 3.3
    return 12.0, 3.3


class ImpellerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(ImpellerDialog, self).__init__(parent)
        is_en = (get_language() == "English")

        self.setWindowTitle(
            "3D Turbo & Centrifugal Impeller Generator"
            if is_en
            else "3Dターボ・遠心インペラ（羽根車）作成"
        )
        self.resize(460, 470)

        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "セミオープン型 (ターボコンプレッサー / ブロワ仕様)",
            "クローズド型 (前面マウスリング付き密閉ポンプ羽根車)",
            "スカラップ軽量型 (背面ディスク肉抜き・低慣性ターボ仕様)",
        ])

        self.spin_outer_d = QtWidgets.QDoubleSpinBox()
        self.spin_outer_d.setRange(30.0, 300.0)
        self.spin_outer_d.setSingleStep(5.0)
        self.spin_outer_d.setValue(90.0)
        self.spin_outer_d.setSuffix(" mm")

        self.spin_eye_d = QtWidgets.QDoubleSpinBox()
        self.spin_eye_d.setRange(14.0, 240.0)
        self.spin_eye_d.setSingleStep(2.0)
        self.spin_eye_d.setValue(48.0)
        self.spin_eye_d.setSuffix(" mm")

        self.spin_total_h = QtWidgets.QDoubleSpinBox()
        self.spin_total_h.setRange(12.0, 150.0)
        self.spin_total_h.setSingleStep(2.0)
        self.spin_total_h.setValue(32.0)
        self.spin_total_h.setSuffix(" mm")

        self.spin_exit_b = QtWidgets.QDoubleSpinBox()
        self.spin_exit_b.setRange(3.0, 80.0)
        self.spin_exit_b.setSingleStep(1.0)
        self.spin_exit_b.setValue(9.0)
        self.spin_exit_b.setSuffix(" mm")

        self.spin_blades = QtWidgets.QSpinBox()
        self.spin_blades.setRange(3, 14)
        self.spin_blades.setValue(6)
        self.spin_blades.setSuffix(" 枚" if not is_en else " blades")

        self.chk_splitter = QtWidgets.QCheckBox(
            "Add intermediate splitter blades (Compressor spec)"
            if is_en
            else "スプリッターブレード（中間短翼）を追加して整流効率を高める"
        )
        self.chk_splitter.setChecked(True)

        self.spin_beta1 = QtWidgets.QDoubleSpinBox()
        self.spin_beta1.setRange(16.0, 68.0)
        self.spin_beta1.setSingleStep(2.0)
        self.spin_beta1.setValue(32.0)
        self.spin_beta1.setSuffix(" deg")

        self.spin_beta2 = QtWidgets.QDoubleSpinBox()
        self.spin_beta2.setRange(22.0, 90.0)
        self.spin_beta2.setSingleStep(2.0)
        self.spin_beta2.setValue(48.0)
        self.spin_beta2.setSuffix(" deg")

        self.spin_blade_t = QtWidgets.QDoubleSpinBox()
        self.spin_blade_t.setRange(1.0, 8.0)
        self.spin_blade_t.setSingleStep(0.2)
        self.spin_blade_t.setValue(2.0)
        self.spin_blade_t.setSuffix(" mm")

        self.spin_bore = QtWidgets.QDoubleSpinBox()
        self.spin_bore.setRange(3.0, 80.0)
        self.spin_bore.setSingleStep(1.0)
        self.spin_bore.setValue(12.0)
        self.spin_bore.setSuffix(" mm")

        self.combo_bore_type = QtWidgets.QComboBox()
        self.combo_bore_type.addItems([
            "JIS B 1301 平行キー溝付き貫通穴",
            "Dカット貫通穴 (フラット軸用)",
            "Dカット止まり穴 (先端流線スピナーノーズ一体型)",
            "標準丸貫通穴",
        ])

        self.lbl_spec = QtWidgets.QLabel("")
        self.lbl_spec.setStyleSheet(
            "color: #0b5394; background-color: #f0f4f8; padding: 6px; "
            "border-radius: 4px; font-size: 11px;"
        )
        self.lbl_spec.setWordWrap(True)

        layout.addRow("<b>インペラ構造形式:</b>", self.combo_style)
        layout.addRow("<b>インペラ外径 (D2):</b>", self.spin_outer_d)
        layout.addRow("<b>吸込アイ径 (D1):</b>", self.spin_eye_d)
        layout.addRow("<b>軸方向全高 (H):</b>", self.spin_total_h)
        layout.addRow("<b>出口流路幅 (b2):</b>", self.spin_exit_b)
        layout.addRow("<b>主翼の枚数 (Z):</b>", self.spin_blades)
        layout.addRow("", self.chk_splitter)
        layout.addRow("<b>入口羽根角 β1 (シュラウド周方向基準):</b>", self.spin_beta1)
        layout.addRow("<b>出口羽根角 β2 (90°=ラジアル / 90°未満=後向き):</b>", self.spin_beta2)
        layout.addRow("<b>ブレード法線翼厚 (t):</b>", self.spin_blade_t)
        layout.addRow("<b>軸穴径 (d):</b>", self.spin_bore)
        layout.addRow("<b>軸穴・ボス先端仕様:</b>", self.combo_bore_type)
        layout.addRow("<b>リアルタイム設計指標:</b>", self.lbl_spec)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        for w in (
            self.combo_style, self.spin_outer_d, self.spin_eye_d,
            self.spin_total_h, self.spin_exit_b, self.spin_blades,
            self.chk_splitter, self.spin_beta1, self.spin_beta2,
            self.spin_bore, self.combo_bore_type,
        ):
            if hasattr(w, "valueChanged"):
                w.valueChanged.connect(self._update_engineering_preview)
            elif hasattr(w, "currentIndexChanged"):
                w.currentIndexChanged.connect(self._update_engineering_preview)
            elif hasattr(w, "toggled"):
                w.toggled.connect(self._update_engineering_preview)

        self._update_engineering_preview()

    def _update_engineering_preview(self, *args):
        D2 = float(self.spin_outer_d.value())
        D1 = float(self.spin_eye_d.value())
        d_bore = float(self.spin_bore.value())
        b_type = self.combo_bore_type.currentIndex()
        bk, t2 = _jis_keyway_dims(d_bore)
        extra_k = t2 if b_type == 0 else 0.0

        r2 = D2 * 0.5
        r1h = max(d_bore * 0.5 + extra_k + 2.6, r2 * 0.24)
        r1s = max(r1h + 3.5, min(D1 * 0.5, r2 - 3.5))

        b1s = float(self.spin_beta1.value())
        b1h_rad = math.atan((r1s / max(1.0, r1h)) * math.tan(math.radians(b1s)))
        b1h = min(78.0, math.degrees(b1h_rad))
        twist = b1h - b1s

        zm = int(self.spin_blades.value())
        ztot = zm * 2 if self.chk_splitter.isChecked() else zm
        ratio = (2.0 * r1s) / max(1.0, D2)

        if get_language() == "English":
            key_txt = f"JIS keyway {bk:.0f}×{t2:.1f}mm" if b_type == 0 else (
                "D-shaped shaft" if b_type in (1, 2) else "round hole"
            )
            self.lbl_spec.setText(
                f"Diameter ratio D1/D2: {ratio:.2f}  |  Total blades: {ztot} "
                f"({'main + splitter' if self.chk_splitter.isChecked() else 'main only'})\n"
                f"Free-vortex inlet angle: shroud {b1s:.1f}° → hub {b1h:.1f}° (twist +{twist:.1f}°)\n"
                f"Hub boss diameter: φ{2.0 * r1h:.1f} mm  |  Shaft: {key_txt}"
            )
            return

        key_txt = f"JISキー溝 {bk:.0f}×{t2:.1f}mm" if b_type == 0 else (
            "Dカット軸" if b_type in (1, 2) else "丸穴"
        )
        self.lbl_spec.setText(
            f"内外径比 D1/D2: {ratio:.2f}  |  総翼数: {ztot} 枚 "
            f"({'主翼+スプリッター' if self.chk_splitter.isChecked() else '主翼のみ'})\n"
            f"自由渦3Dねじれ入口角: シュラウド {b1s:.1f}° → ハブ根元 {b1h:.1f}° (ねじれ差 +{twist:.1f}°)\n"
            f"ハブボス径: φ{2.0 * r1h:.1f} mm  |  軸締結: {key_txt}"
        )

    def get_values(self):
        return {
            "style": self.combo_style.currentIndex(),
            "outer_d": float(self.spin_outer_d.value()),
            "eye_d": float(self.spin_eye_d.value()),
            "total_h": float(self.spin_total_h.value()),
            "exit_b": float(self.spin_exit_b.value()),
            "n_blades": int(self.spin_blades.value()),
            "with_splitter": self.chk_splitter.isChecked(),
            "beta1_deg": float(self.spin_beta1.value()),
            "beta2_deg": float(self.spin_beta2.value()),
            "blade_t": float(self.spin_blade_t.value()),
            "bore_d": float(self.spin_bore.value()),
            "bore_type": self.combo_bore_type.currentIndex(),
        }


class Tool_MakeImpeller:
    def _resolve_icon_path(self, *filenames):
        """フォルダ階層に依存せず Core/ 併設の icons/ を優先して画像を自動解決する"""
        cur = os.path.dirname(os.path.abspath(__file__))
        fallback_icons_dirs = []
        for _ in range(5):
            icons_dir = os.path.join(cur, "icons")
            if os.path.isdir(icons_dir):
                if os.path.isdir(os.path.join(cur, "Core")):
                    for name in filenames:
                        cand = os.path.join(icons_dir, name)
                        if os.path.isfile(cand):
                            return cand.replace("\\", "/")
                else:
                    fallback_icons_dirs.append(icons_dir)
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
        for icons_dir in fallback_icons_dirs:
            for name in filenames:
                cand = os.path.join(icons_dir, name)
                if os.path.isfile(cand):
                    return cand.replace("\\", "/")
        return ""

    def GetResources(self):
        icon_path = self._resolve_icon_path("impeller.png", "impeller.jpg", "gear.png")
        return {
            "Pixmap": icon_path,
            "MenuText": "インペラ（羽根車）作成",
            "ToolTip": "速度三角形に基づく3Dねじれブレード・スプリッター翼・JISキー溝を備えたターボ遠心インペラを生成します",
        }

    # ------------------------------------------------------------------
    # ソリッド正規化・健全性チェック・診断
    # ------------------------------------------------------------------
    def _describe_shape(self, shape):
        if shape is None:
            return "None"
        try:
            if shape.isNull():
                return "Null"
            n_sol = len(shape.Solids)
            vol = shape.Volume if n_sol else 0.0
            bb = shape.BoundBox
            out_pt = FreeCAD.Vector(bb.XMax + 25.0, bb.YMax + 25.0, bb.ZMax + 25.0)
            ori = shape.Solids[0].Orientation if n_sol else shape.Orientation
            ins = shape.Solids[0].isInside(out_pt, 1e-4, False) if n_sol else None
            closed = shape.Shells[0].isClosed() if shape.Shells else None
            return f"Solids={n_sol}, Vol={vol:.1f}, Ori={ori}, Closed={closed}, OutIn={ins}"
        except Exception as e:
            return f"DescErr({e})"

    def _normalize_single_solid(self, sol):
        """単一ソリッドを外向き法線・正体積に正規化する（Forward を優先）"""
        if sol is None or sol.isNull():
            return sol
        try:
            bb = sol.BoundBox
            if not bb.isValid():
                return sol
            out_pt = FreeCAD.Vector(bb.XMax + 25.0, bb.YMax + 25.0, bb.ZMax + 25.0)
        except Exception:
            return sol

        def _is_outward(s, require_forward=False):
            try:
                if s is None or s.isNull() or s.Volume <= 1e-6:
                    return False
                if require_forward and s.Orientation != "Forward":
                    return False
                return not s.isInside(out_pt, 1e-4, False)
            except Exception:
                return False

        if _is_outward(sol, require_forward=True):
            return sol

        candidates = []
        if len(sol.Shells) == 1:
            base_sh = sol.Shells[0].copy()
            # 1) そのまま再ソリッド化
            candidates.append(base_sh)
            # 2) シェル単位で反転
            sh_rev = base_sh.copy()
            sh_rev.reverse()
            candidates.append(sh_rev)
            # 3) 全フェイスを個別に反転して新しい Forward シェルを再構築
            try:
                rev_faces = []
                for f in base_sh.Faces:
                    fc = f.copy()
                    fc.reverse()
                    rev_faces.append(fc)
                sh_faces = Part.Shell(rev_faces)
                try:
                    sh_faces.sewShape()
                except Exception:
                    pass
                candidates.append(sh_faces)
            except Exception:
                pass

        best_any = None
        for sh_c in candidates:
            try:
                cand = Part.makeSolid(sh_c)
                if _is_outward(cand, require_forward=True):
                    return cand
                if best_any is None and _is_outward(cand, require_forward=False):
                    best_any = cand
            except Exception:
                continue

        if _is_outward(sol, require_forward=False):
            return sol
        if best_any is not None:
            return best_any

        # 最後の手段: fix または reverse
        try:
            alt = sol.copy()
            alt.fix(1e-5, 1e-5, 1e-5)
            if _is_outward(alt, require_forward=False):
                return alt
        except Exception:
            pass
        try:
            rev = sol.copy()
            rev.reverse()
            if _is_outward(rev, require_forward=False):
                return rev
        except Exception:
            pass
        return sol

    def _ensure_positive_solid(self, shape):
        if shape is None or shape.isNull() or not shape.Solids:
            return shape
        fixed = [self._normalize_single_solid(sol) for sol in shape.Solids]
        return fixed[0] if len(fixed) == 1 else Part.makeCompound(fixed)

    def _is_valid_finite_solid(self, shape, min_vol=1e-6, max_vol=None, min_z=None, max_z=None):
        """ソリッドが有限・正体積・外向きであり、体積・Z範囲の想定内に収まっているか検証する"""
        if shape is None or shape.isNull() or not shape.Solids:
            return False
        try:
            bb = shape.BoundBox
            if not bb.isValid():
                return False
            vol = shape.Volume
            if vol < min_vol:
                return False
            if max_vol is not None and vol > max_vol:
                return False
            if min_z is not None and bb.ZMin < min_z:
                return False
            if max_z is not None and bb.ZMax > max_z:
                return False
            out_pt = FreeCAD.Vector(bb.XMax + 25.0, bb.YMax + 25.0, bb.ZMax + 25.0)
            for sol in shape.Solids:
                if sol.Volume <= 0.0 or sol.isInside(out_pt, 1e-4, False):
                    return False
            return True
        except Exception:
            return False

    def _safe_remove_splitter(self, shape):
        if shape is None or shape.isNull() or not shape.Solids:
            return shape
        base_vol = shape.Volume
        bb = shape.BoundBox
        try:
            cleaned = self._ensure_positive_solid(shape.removeSplitter())
            if self._is_valid_finite_solid(
                cleaned,
                min_vol=base_vol * 0.98,
                max_vol=base_vol * 1.02,
                min_z=bb.ZMin - 0.5,
                max_z=bb.ZMax + 0.5,
            ):
                return cleaned
        except Exception:
            pass
        return shape

    def _fuse_verified(self, base_shape, add_parts):
        """全パーツを正規化したうえで、体積・Z範囲・外点判定を確認しながら一体化する"""
        base_pos = self._ensure_positive_solid(base_shape)
        valid_parts = []
        for p in add_parts:
            if p is not None and not p.isNull() and p.Solids:
                p_pos = self._ensure_positive_solid(p)
                if self._is_valid_finite_solid(p_pos):
                    valid_parts.append(p_pos)

        if not valid_parts:
            FreeCAD.Console.PrintWarning("[MakeImpeller] No valid blade solid was created.\n")
            return base_pos

        base_vol = base_pos.Volume
        total_upper = (base_vol + sum(p.Volume for p in valid_parts)) * 1.05
        all_z_min = min(base_pos.BoundBox.ZMin, min(p.BoundBox.ZMin for p in valid_parts)) - 0.5
        all_z_max = max(base_pos.BoundBox.ZMax, max(p.BoundBox.ZMax for p in valid_parts)) + 0.5

        for tol in (0.0, 1e-3, 1e-2):
            try:
                cand = (
                    base_pos.multiFuse(valid_parts, tol)
                    if tol > 0.0
                    else base_pos.multiFuse(valid_parts)
                )
                cand = self._ensure_positive_solid(cand)
                if self._is_valid_finite_solid(
                    cand,
                    min_vol=base_vol * 1.005,
                    max_vol=total_upper,
                    min_z=all_z_min,
                    max_z=all_z_max,
                ):
                    return cand
            except Exception:
                continue

        # 逐次結合フォールバック
        cur = base_pos
        unfused = []
        for p in valid_parts:
            v_prev = cur.Volume
            z_min_c = min(cur.BoundBox.ZMin, p.BoundBox.ZMin) - 0.5
            z_max_c = max(cur.BoundBox.ZMax, p.BoundBox.ZMax) + 0.5
            upper_c = (v_prev + p.Volume) * 1.05
            merged = None
            for tol in (1e-3, 1e-2):
                try:
                    cand = cur.fuse(p, tol)
                    cand = self._ensure_positive_solid(cand)
                    if self._is_valid_finite_solid(
                        cand,
                        min_vol=v_prev * 0.995,
                        max_vol=upper_c,
                        min_z=z_min_c,
                        max_z=z_max_c,
                    ):
                        merged = cand
                        break
                except Exception:
                    continue
            if merged is not None:
                cur = merged
            else:
                unfused.append(p)

        if unfused:
            FreeCAD.Console.PrintWarning(
                f"[MakeImpeller] {len(unfused)} part(s) could not be fused and stay in a compound.\n"
            )
            return Part.makeCompound([cur] + unfused)
        return cur

    # ------------------------------------------------------------------
    # 子午面 (Meridional r-z Plane) 幾何モデル
    # ------------------------------------------------------------------
    def _meridional_point_and_normal(self, u, v, geom):
        """
        u in [0, 1.08]: 流線方向 (0=吸込アイ入口 -> 1=外周吐出口 R2, >1=外周旋盤トリム延長代)
        v: スパン方向 (0=ハブ流面 -> 1=シュラウド流面; v<0 はハブ肉厚内埋め込み, v>1 は前面シュラウド内埋め込み)
        戻り値: (r, z, dr_du, dz_du)
        """
        R2 = geom["R2"]
        r1h = geom["r1h"]
        r1s = geom["r1s"]
        z1 = geom["z1"]
        z2h = geom["z2h"]
        z2s = geom["z2s"]

        if u <= 1.0:
            phi = 0.5 * math.pi * max(0.0, u)
            cp = math.cos(phi)
            sp = math.sin(phi)

            rh = R2 - (R2 - r1h) * cp
            zh = z1 - (z1 - z2h) * sp
            drh = 0.5 * math.pi * (R2 - r1h) * sp
            dzh = -0.5 * math.pi * (z1 - z2h) * cp

            rs = R2 - (R2 - r1s) * cp
            zs = z1 - (z1 - z2s) * sp
            drs = 0.5 * math.pi * (R2 - r1s) * sp
            dzs = -0.5 * math.pi * (z1 - z2s) * cp
        else:
            ext_r = geom["trim_ext"] * ((u - 1.0) / 0.08)
            rh, zh = R2 + ext_r, z2h
            drh, dzh = geom["trim_ext"] / 0.08, 0.0
            rs, zs = R2 + ext_r, z2s
            drs, dzs = geom["trim_ext"] / 0.08, 0.0

        if v < 0.0:
            nh_len = max(1e-6, math.hypot(drh, dzh))
            nr_in = dzh / nh_len
            nz_in = -drh / nh_len
            depth = (-v) * geom["hub_embed"]
            r = max(geom["r_core_min"], rh + nr_in * depth)
            z = max(0.35, zh + nz_in * depth)
            return r, z, drh, dzh

        if v > 1.0:
            ns_len = max(1e-6, math.hypot(drs, dzs))
            nr_out = -dzs / ns_len
            nz_out = drs / ns_len
            depth = (v - 1.0) * geom["shroud_embed"]
            r = rs + nr_out * depth
            z = zs + nz_out * depth
            return r, z, drs, dzs

        r = rh + (rs - rh) * v
        z = zh + (zs - zh) * v
        dr = drh + (drs - drh) * v
        dz = dzh + (dzs - dzh) * v
        return r, z, dr, dz

    def _compute_camber_distributions(self, v_list, u_grid, geom, beta1s_deg, beta2_deg):
        """
        各スパン層 v ごとに子午面流線長 m(u) に沿って r * dθ/dm = -cot(β) を数値積分し、
        速度三角形を満たす 3D キャンバー角度テーブル θ(v_idx, u_idx) を構築する。
        """
        r1s = geom["r1s"]
        tan_b1s = math.tan(math.radians(beta1s_deg))
        cot_b2 = 1.0 / math.tan(math.radians(beta2_deg))

        v_clamped_list = [max(0.0, min(1.0, v)) for v in v_list]
        raw_thetas = []
        arc_data = []

        for vc in v_clamped_list:
            pts_rz = [self._meridional_point_and_normal(u, vc, geom)[:2] for u in u_grid]
            m_cum = [0.0]
            m_unit = 0.0
            for j in range(1, len(u_grid)):
                ds = math.hypot(pts_rz[j][0] - pts_rz[j - 1][0], pts_rz[j][1] - pts_rz[j - 1][1])
                m_cum.append(m_cum[-1] + ds)
                if u_grid[j] <= 1.0 + 1e-6:
                    m_unit = m_cum[-1]
            m_unit = max(1.0, m_unit)

            r_inlet = max(1.5, pts_rz[0][0])
            tan_b1_v = (r1s / r_inlet) * tan_b1s
            b1_rad = min(math.radians(78.0), max(math.radians(14.0), math.atan(tan_b1_v)))
            cot_b1 = 1.0 / math.tan(b1_rad)

            th_arr = [0.0]
            for j in range(1, len(u_grid)):
                dm = m_cum[j] - m_cum[j - 1]
                s0 = min(1.0, m_cum[j - 1] / m_unit)
                s1 = min(1.0, m_cum[j] / m_unit)
                cb0 = cot_b1 + (cot_b2 - cot_b1) * s0
                cb1 = cot_b1 + (cot_b2 - cot_b1) * s1
                f0 = cb0 / max(1.5, pts_rz[j - 1][0])
                f1 = cb1 / max(1.5, pts_rz[j][0])
                th_arr.append(th_arr[-1] - 0.5 * (f0 + f1) * dm)

            raw_thetas.append(th_arr)
            arc_data.append((pts_rz, m_cum, m_unit, cot_b1))

        idx_u1 = max(i for i, u in enumerate(u_grid) if u <= 1.0 + 1e-6)
        mid_idx = len(v_list) // 2
        th_exit_mid = raw_thetas[mid_idx][idx_u1]
        max_rake = math.radians(16.0)

        final_thetas = []
        for idx_v, th_arr in enumerate(raw_thetas):
            th_exit = th_arr[idx_u1]
            diff = th_exit - th_exit_mid
            if abs(diff) <= max_rake:
                final_thetas.append(th_arr)
                continue

            target_exit = th_exit_mid + math.copysign(max_rake, diff)
            delta = target_exit - th_exit
            _, m_cum, m_unit, _ = arc_data[idx_v]
            adj_arr = []
            for j, th_val in enumerate(th_arr):
                s = min(1.0, m_cum[j] / m_unit)
                blend = (3.0 * s * s - 2.0 * s * s * s)
                adj_arr.append(th_val + delta * blend)
            final_thetas.append(adj_arr)

        return final_thetas

    # ------------------------------------------------------------------
    # 境界エッジ・ルールドサーフェス補助関数
    # ------------------------------------------------------------------
    def _edge_end_points(self, edge):
        try:
            return edge.firstVertex(True).Point, edge.lastVertex(True).Point
        except Exception:
            return edge.Vertexes[0].Point, edge.Vertexes[-1].Point

    def _orient_edge(self, edge, target_start, target_end):
        vs, ve = self._edge_end_points(edge)
        d_fwd = vs.distanceToPoint(target_start) + ve.distanceToPoint(target_end)
        d_rev = vs.distanceToPoint(target_end) + ve.distanceToPoint(target_start)
        if d_rev < d_fwd:
            e_rev = edge.copy()
            e_rev.reverse()
            return e_rev
        return edge

    def _make_ruled_face(self, e1, p1_s, p1_e, e2, p2_s, p2_e):
        ea = self._orient_edge(e1, p1_s, p1_e)
        eb = self._orient_edge(e2, p2_s, p2_e)
        f = Part.makeRuledSurface(ea, eb)

        # ボウタイ（対角ねじれ交差）が発生していないか辺長で確認
        if len(f.Edges) == 4:
            expected_len = p1_s.distanceToPoint(p2_s) + p1_e.distanceToPoint(p2_e)
            crossed_len = p1_s.distanceToPoint(p2_e) + p1_e.distanceToPoint(p2_s)
            if expected_len < crossed_len * 0.9:
                side_len = sum(e.Length for e in f.Edges) - ea.Length - eb.Length
                if side_len > (expected_len + crossed_len) * 0.5:
                    eb_flip = eb.copy()
                    eb_flip.reverse()
                    f_alt = Part.makeRuledSurface(ea, eb_flip)
                    if len(f_alt.Edges) == 4:
                        side_alt = sum(e.Length for e in f_alt.Edges) - ea.Length - eb_flip.Length
                        if side_alt < side_len:
                            f = f_alt
        return f

    def _extract_patch_edges(self, face, c00, c01, c10, c11):
        edges = list(face.Edges)
        if len(edges) != 4:
            raise ValueError(f"Expected 4 patch boundary edges, got {len(edges)}")
        pairs = {
            "hub": (c00, c01),
            "shr": (c10, c11),
            "le": (c00, c10),
            "te": (c01, c11),
        }
        matched = {}
        for e in edges:
            pa, pb = self._edge_end_points(e)
            best_key = None
            best_d = 1e18
            for key, (u, v) in pairs.items():
                d = min(
                    pa.distanceToPoint(u) + pb.distanceToPoint(v),
                    pa.distanceToPoint(v) + pb.distanceToPoint(u),
                )
                if d < best_d:
                    best_d = d
                    best_key = key
            if best_key is None or best_key in matched or best_d > 0.5:
                raise ValueError(f"Failed to classify patch edge (key={best_key}, dist={best_d:.4f})")
            matched[best_key] = e
        return matched

    def _build_blade_nurbs_solid(self, grid_pos, grid_neg, apex_pts, bevel_le=True):
        """BSplineSurface 表裏 + ルールド側面による閉シェル・ソリッド構築（Loft 非依存）"""
        surf_pos = Part.BSplineSurface()
        surf_pos.interpolate(grid_pos)
        f_pos = surf_pos.toShape()

        surf_neg = Part.BSplineSurface()
        surf_neg.interpolate(grid_neg)
        f_neg = surf_neg.toShape()

        ep = self._extract_patch_edges(
            f_pos, grid_pos[0][0], grid_pos[0][-1], grid_pos[-1][0], grid_pos[-1][-1]
        )
        en = self._extract_patch_edges(
            f_neg, grid_neg[0][0], grid_neg[0][-1], grid_neg[-1][0], grid_neg[-1][-1]
        )

        f_te = self._make_ruled_face(
            ep["te"], grid_pos[0][-1], grid_pos[-1][-1],
            en["te"], grid_neg[0][-1], grid_neg[-1][-1],
        )
        f_hub = self._make_ruled_face(
            ep["hub"], grid_pos[0][0], grid_pos[0][-1],
            en["hub"], grid_neg[0][0], grid_neg[0][-1],
        )
        f_shr = self._make_ruled_face(
            ep["shr"], grid_pos[-1][0], grid_pos[-1][-1],
            en["shr"], grid_neg[-1][0], grid_neg[-1][-1],
        )

        if bevel_le:
            pos_le_o = self._orient_edge(ep["le"], grid_pos[0][0], grid_pos[-1][0])
            neg_le_o = self._orient_edge(en["le"], grid_neg[0][0], grid_neg[-1][0])
            p0, p1 = self._edge_end_points(pos_le_o)
            n0, n1 = self._edge_end_points(neg_le_o)

            bs_apex = Part.BSplineCurve()
            bs_apex.interpolate(apex_pts)
            e_apex_o = self._orient_edge(bs_apex.toShape(), apex_pts[0], apex_pts[-1])
            a0, a1 = self._edge_end_points(e_apex_o)

            f_le1 = self._make_ruled_face(pos_le_o, p0, p1, e_apex_o, a0, a1)
            f_le2 = self._make_ruled_face(e_apex_o, a0, a1, neg_le_o, n0, n1)
            tri_hub = Part.Face(Part.makePolygon([p0, a0, n0, p0]))
            tri_shr = Part.Face(Part.makePolygon([p1, a1, n1, p1]))
            faces = [f_pos, f_neg, f_te, f_hub, f_shr, f_le1, f_le2, tri_hub, tri_shr]
        else:
            f_le = self._make_ruled_face(
                ep["le"], grid_pos[0][0], grid_pos[-1][0],
                en["le"], grid_neg[0][0], grid_neg[-1][0],
            )
            faces = [f_pos, f_neg, f_te, f_hub, f_shr, f_le]

        sh = Part.Shell(faces)
        try:
            sh.sewShape()
        except Exception:
            pass
        if not sh.isClosed():
            try:
                sh2 = Part.makeShell(faces)
                sh2.sewShape()
                if sh2.isClosed():
                    sh = sh2
            except Exception:
                pass
        sol = Part.makeSolid(sh)
        return self._ensure_positive_solid(sol)

    # ------------------------------------------------------------------
    # 3D ねじれブレードの生成（3段階フォールバック付き）
    # ------------------------------------------------------------------
    def _build_single_blade_solid(
        self, geom, blade_t, beta1s_deg, beta2_deg,
        u_start=0.0, phase_offset_rad=0.0, include_shroud_embed=False
    ):
        v_layers = [-1.0, 0.0, 0.20, 0.42, 0.64, 0.84, 1.0]
        if include_shroud_embed:
            v_layers.append(2.0)

        n_u_full = 22
        u_full = [i / float(n_u_full) for i in range(n_u_full + 1)] + [1.08]
        camber_full = self._compute_camber_distributions(
            v_layers, u_full, geom, beta1s_deg, beta2_deg
        )

        if u_start > 1e-4:
            u_sub_indices = [i for i, u in enumerate(u_full) if u >= u_start - 1e-6]
            u_grid = [u_full[i] for i in u_sub_indices]
            camber_table = [[row[i] for i in u_sub_indices] for row in camber_full]
        else:
            u_grid = u_full
            camber_table = camber_full

        n_u = len(u_grid)
        n_v = len(v_layers)
        base_phase = phase_offset_rad

        p_grid = []
        for iv, v in enumerate(v_layers):
            row = []
            for iu, u in enumerate(u_grid):
                r, z, _, _ = self._meridional_point_and_normal(u, v, geom)
                th = base_phase + camber_table[iv][iu]
                row.append(FreeCAD.Vector(r * math.cos(th), r * math.sin(th), z))
            p_grid.append(row)

        grid_pos = []
        grid_neg = []
        apex_pts = []
        for iv, v in enumerate(v_layers):
            v_clamped = max(0.0, min(1.0, v))
            half_t = max(0.42, 0.5 * blade_t * (1.10 - 0.18 * v_clamped))

            pts_pos = []
            pts_neg = []
            t_le_hat = FreeCAD.Vector(0.0, 0.0, -1.0)

            for iu in range(n_u):
                pt = p_grid[iv][iu]

                if iu == 0:
                    t_vec = p_grid[iv][1] - pt
                elif iu == n_u - 1:
                    t_vec = pt - p_grid[iv][iu - 1]
                else:
                    t_vec = p_grid[iv][iu + 1] - p_grid[iv][iu - 1]

                if iv == 0:
                    s_vec = p_grid[1][iu] - pt
                elif iv == n_v - 1:
                    s_vec = pt - p_grid[iv - 1][iu]
                else:
                    s_vec = p_grid[iv + 1][iu] - p_grid[iv - 1][iu]

                b_vec = s_vec.cross(t_vec)
                if b_vec.Length < 1e-8:
                    th = base_phase + camber_table[iv][iu]
                    b_vec = FreeCAD.Vector(-math.sin(th), math.cos(th), 0.0)
                else:
                    b_vec.normalize()

                if iu == 0:
                    t_le_hat = FreeCAD.Vector(t_vec)
                    if t_le_hat.Length > 1e-8:
                        t_le_hat.normalize()
                    else:
                        t_le_hat = FreeCAD.Vector(0.0, 0.0, -1.0)

                pts_pos.append(pt + b_vec * half_t)
                pts_neg.append(pt - b_vec * half_t)

            grid_pos.append(pts_pos)
            grid_neg.append(pts_neg)
            apex_pts.append(p_grid[iv][0] - t_le_hat * half_t)

        diag_logs = []

        # Tier 1 & 2: BSplineSurface + ルールド接続面（前縁エッジ付き -> フラット前縁）
        for label, use_bevel in (("NURBS_Bevel", True), ("NURBS_Flat", False)):
            try:
                blade = self._build_blade_nurbs_solid(grid_pos, grid_neg, apex_pts, bevel_le=use_bevel)
                if self._is_valid_finite_solid(blade):
                    return blade
                diag_logs.append(f"{label}: {self._describe_shape(blade)}")
            except Exception as e:
                diag_logs.append(f"{label}: Err({e})")

        # Tier 3a: 多角形ワイヤーによるルールド Loft
        try:
            poly_wires = []
            for iv in range(n_v):
                ring = (
                    list(reversed(grid_pos[iv]))
                    + [apex_pts[iv]]
                    + grid_neg[iv]
                    + [grid_pos[iv][-1]]
                )
                poly_wires.append(Part.makePolygon(ring))
            blade = self._ensure_positive_solid(Part.makeLoft(poly_wires, True, True))
            if self._is_valid_finite_solid(blade):
                return blade
            diag_logs.append(f"PolyLoft: {self._describe_shape(blade)}")
        except Exception as e:
            diag_logs.append(f"PolyLoft: Err({e})")

        # Tier 3b: BSpline + Arc + Line ワイヤーによる Loft
        wires = []
        for iv in range(n_v):
            pts_pos = grid_pos[iv]
            pts_neg = grid_neg[iv]
            bs_pos_rev = Part.BSplineCurve()
            bs_pos_rev.interpolate(list(reversed(pts_pos)))
            bs_neg_fwd = Part.BSplineCurve()
            bs_neg_fwd.interpolate(pts_neg)
            try:
                le_edge = Part.Arc(pts_pos[0], apex_pts[iv], pts_neg[0]).toShape()
            except Exception:
                le_edge = Part.makeLine(pts_pos[0], pts_neg[0])
            te_line = Part.makeLine(pts_neg[-1], pts_pos[-1])
            wires.append(Part.Wire([bs_pos_rev.toShape(), le_edge, bs_neg_fwd.toShape(), te_line]))

        for ruled in (False, True):
            label = f"CurveLoft(ruled={ruled})"
            try:
                blade = self._ensure_positive_solid(Part.makeLoft(wires, True, ruled))
                if self._is_valid_finite_solid(blade):
                    return blade
                diag_logs.append(f"{label}: {self._describe_shape(blade)}")
            except Exception as e:
                diag_logs.append(f"{label}: Err({e})")

        raise RuntimeError("Failed to loft impeller blade. [" + " | ".join(diag_logs) + "]")

    # ------------------------------------------------------------------
    # ハブ・背面ディスク / 前面シュラウド / 軸穴カッター / スカラップ
    # ------------------------------------------------------------------
    def _create_hub_and_backplate(self, geom, r2_raw, bore_type, boss_h, r_boss_top, nose_h):
        """ハブ曲面・背面ディスク・ボス先端カラー（または流線スピナーノーズ）を回転体生成"""
        r1h = geom["r1h"]
        z1 = geom["z1"]
        z2h = geom["z2h"]

        p_axis_bot = FreeCAD.Vector(0.0, 0.0, 0.0)
        p_rim_bot = FreeCAD.Vector(r2_raw, 0.0, 0.0)
        p_rim_top = FreeCAD.Vector(r2_raw, 0.0, z2h)

        n_hub = 18
        pts_hub = []
        for i in range(n_hub + 1):
            u = i / float(n_hub)
            r, z, _, _ = self._meridional_point_and_normal(u, 0.0, geom)
            pts_hub.append(FreeCAD.Vector(r, 0.0, z))

        bs_hub = Part.BSplineCurve()
        bs_hub.interpolate(pts_hub)

        edges = []
        if bore_type == 2:
            nose_pts = []
            for k in range(10, -1, -1):
                if k == 10:
                    nose_pts.append(FreeCAD.Vector(0.0, 0.0, z1 + nose_h))
                elif k == 0:
                    nose_pts.append(FreeCAD.Vector(r1h, 0.0, z1))
                else:
                    ang = (0.5 * math.pi * k) / 10.0
                    rn = r1h * math.cos(ang)
                    zn = z1 + nose_h * math.sin(ang)
                    nose_pts.append(FreeCAD.Vector(rn, 0.0, zn))
            bs_nose = Part.BSplineCurve()
            bs_nose.interpolate(nose_pts)
            edges.append(Part.makeLine(p_axis_bot, nose_pts[0]))
            edges.append(bs_nose.toShape())
        else:
            p_axis_top = FreeCAD.Vector(0.0, 0.0, z1 + boss_h)
            p_boss_top = FreeCAD.Vector(r_boss_top, 0.0, z1 + boss_h)
            edges.append(Part.makeLine(p_axis_bot, p_axis_top))
            edges.append(Part.makeLine(p_axis_top, p_boss_top))
            edges.append(Part.makeLine(p_boss_top, pts_hub[0]))

        edges.extend([
            bs_hub.toShape(),
            Part.makeLine(pts_hub[-1], p_rim_top),
            Part.makeLine(p_rim_top, p_rim_bot),
            Part.makeLine(p_rim_bot, p_axis_bot),
        ])

        face = Part.Face(Part.Wire(edges))
        solid = face.revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)
        return self._ensure_positive_solid(solid)

    def _create_shroud_ring(self, geom, r2_raw, shroud_t):
        """クローズド型用の前面シュラウド（マウスリング）を回転体生成"""
        R2 = geom["R2"]
        r1s = geom["r1s"]
        z1 = geom["z1"]
        z2s = geom["z2s"]
        r1s_out = r1s + shroud_t
        z2s_out = z2s + shroud_t

        n_seg = 18
        in_pts = []
        out_pts = []

        for i in range(n_seg + 1):
            u = i / float(n_seg)
            phi = 0.5 * math.pi * u
            cp = math.cos(phi)
            sp = math.sin(phi)

            rs_in = R2 - (R2 - r1s) * cp
            zs_in = z1 - (z1 - z2s) * sp
            in_pts.append(FreeCAD.Vector(rs_in, 0.0, zs_in))

            rs_out = R2 - (R2 - r1s_out) * cp
            zs_out = z1 - (z1 - z2s_out) * sp
            out_pts.append(FreeCAD.Vector(rs_out, 0.0, zs_out))

        bs_out = Part.BSplineCurve()
        bs_out.interpolate(out_pts)

        bs_in = Part.BSplineCurve()
        bs_in.interpolate(list(reversed(in_pts)))

        p_in_rim = FreeCAD.Vector(r2_raw, 0.0, z2s)
        p_out_rim = FreeCAD.Vector(r2_raw, 0.0, z2s_out)

        edges = [
            Part.makeLine(in_pts[0], out_pts[0]),
            bs_out.toShape(),
            Part.makeLine(out_pts[-1], p_out_rim),
            Part.makeLine(p_out_rim, p_in_rim),
            Part.makeLine(p_in_rim, in_pts[-1]),
            bs_in.toShape(),
        ]
        face = Part.Face(Part.Wire(edges))
        solid = face.revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)
        return self._ensure_positive_solid(solid)

    def _create_bore_cutter(self, bore_d, bore_type, z_top):
        """JIS平行キー溝 / Dカット（貫通・止まり） / 標準丸穴カッター"""
        r = bore_d * 0.5
        z_bot = -2.0
        h = z_top - z_bot
        cyl = Part.makeCylinder(r, h, FreeCAD.Vector(0.0, 0.0, z_bot))

        if bore_type == 0:
            bk, t2 = _jis_keyway_dims(bore_d)
            kw = Part.makeBox(
                bk, r + t2, h,
                FreeCAD.Vector(-bk * 0.5, 0.0, z_bot)
            )
            try:
                fused = self._ensure_positive_solid(cyl.fuse(kw))
                if self._is_valid_finite_solid(fused):
                    return fused
            except Exception:
                pass
            return Part.makeCompound([cyl, kw])

        if bore_type in (1, 2):
            flat_y = r * 0.72
            cut_b = Part.makeBox(
                bore_d + 2.0, bore_d, h + 2.0,
                FreeCAD.Vector(-r - 1.0, flat_y, z_bot - 1.0)
            )
            try:
                d_cut = self._ensure_positive_solid(cyl.cut(cut_b))
                if self._is_valid_finite_solid(d_cut):
                    return d_cut
            except Exception:
                pass

        return cyl

    def _create_scallop_cutters(self, geom, n_total, blade_t, beta1s_deg, beta2_deg):
        """スカラップ軽量型用の背面ディスク肉抜きカッター群を生成"""
        R2 = geom["R2"]
        r1h = geom["r1h"]
        z2h = geom["z2h"]

        v_layers = [-1.0, 0.0, 0.20, 0.42, 0.64, 0.84, 1.0]
        u_probe = [i / 22.0 for i in range(23)] + [1.08]
        camber_all = self._compute_camber_distributions(
            v_layers, u_probe, geom, beta1s_deg, beta2_deg
        )
        idx_u1 = max(i for i, u in enumerate(u_probe) if u <= 1.0 + 1e-6)
        th_exit = camber_all[1][idx_u1]

        pitch_arc = (2.0 * math.pi * R2) / float(n_total)
        bt_tan = blade_t / max(0.35, math.sin(math.radians(beta2_deg)))
        gap = pitch_arc - bt_tan - 1.8
        if gap < 3.2:
            return []

        r_sc = min(gap * 0.46, R2 * 0.14)
        depth = min(r_sc * 0.72, (R2 - r1h) * 0.25)
        r_c = R2 + r_sc - depth
        step = (2.0 * math.pi) / float(n_total)

        cutters = []
        for i in range(n_total):
            ang = th_exit + (i + 0.5) * step
            cx = r_c * math.cos(ang)
            cy = r_c * math.sin(ang)
            cutters.append(
                Part.makeCylinder(r_sc, z2h + 2.05, FreeCAD.Vector(cx, cy, -2.0))
            )
        return cutters

    def Activated(self):
        lang = get_language()
        is_en = (lang == "English")
        dlg = ImpellerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        style = vals["style"]
        D2 = vals["outer_d"]
        D1 = vals["eye_d"]
        total_h = vals["total_h"]
        exit_b = vals["exit_b"]
        n_blades = vals["n_blades"]
        with_splitter = vals["with_splitter"]
        beta1_deg = vals["beta1_deg"]
        beta2_deg = vals["beta2_deg"]
        blade_t = vals["blade_t"]
        bore_d = vals["bore_d"]
        bore_type = vals["bore_type"]

        bk, t2 = _jis_keyway_dims(bore_d)
        extra_k = t2 if bore_type == 0 else 0.0
        R2 = D2 * 0.5

        if (bore_d * 0.5 + extra_k + 4.5) >= (R2 - 4.0):
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("寸法エラー", lang),
                translate_text(
                    "軸穴径（キー溝含む）がインペラ外径に対して大きすぎます。",
                    lang
                ),
            )
            return

        r1h = max(bore_d * 0.5 + extra_k + 2.6, R2 * 0.24)
        min_top_r = bore_d * 0.5 + extra_k + 1.5
        if bore_type != 2 and r1h < min_top_r + 0.5:
            r1h = min_top_r + 0.5
        r1s = max(r1h + 3.5, min(D1 * 0.5, R2 - 3.5))

        back_t = max(2.6, min(total_h * 0.15, R2 * 0.10))
        z2h = back_t
        # 先のボス（またはノーズ）まで含めて、指定の全高にする
        if bore_type == 2:
            tip_h = max(6.0, min(r1h * 1.15, total_h * 0.45))
        else:
            tip_h = max(3.5, min(9.5, total_h * 0.24))
        exit_b_eff = min(exit_b, max(3.0, total_h - tip_h - back_t - 4.0))
        z2s = z2h + exit_b_eff
        z1 = max(z2s + 3.0, total_h - tip_h)
        tip_h = max(1.0, total_h - z1)

        shroud_t = max(1.0, min(3.2, total_h * 0.10, (R2 - r1s) * 0.45, (z1 - z2s) * 0.45))
        r_core_min = max(1.5, bore_d * 0.5 + 0.5)
        hub_embed = min(back_t * 0.65, max(1.0, back_t - 0.8), max(1.0, r1h - r_core_min - 0.5))
        shroud_embed = min(shroud_t * 0.55, max(0.6, shroud_t - 0.5))
        trim_ext = max(2.5, blade_t * 1.4)
        r2_raw = R2 + max(0.6, blade_t * 0.35)

        geom = {
            "R2": R2,
            "r1h": r1h,
            "r1s": r1s,
            "z1": z1,
            "z2h": z2h,
            "z2s": z2s,
            "trim_ext": trim_ext,
            "hub_embed": hub_embed,
            "r_core_min": r_core_min,
            "shroud_embed": shroud_embed,
        }

        boss_h = nose_h = tip_h
        r_boss_top = max(min_top_r, min(r1h * 0.80, r1h - 0.8)) if r1h > min_top_r + 0.8 else r1h

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("MechanicalDesign")
        doc.openTransaction("CreateTurboImpeller")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("インペラ（羽根車）作成", lang),
                    initial_text=translate_text("ハブ・背面ディスクを回転体生成中...", lang),
                )

                base_solid = self._create_hub_and_backplate(
                    geom, r2_raw, bore_type, boss_h, r_boss_top, nose_h
                )
                if not self._is_valid_finite_solid(base_solid):
                    raise RuntimeError(
                        f"Hub/backplate generation failed ({self._describe_shape(base_solid)})"
                    )

                add_parts = []
                if style == 1:
                    bar.update(18, translate_text("前面シュラウド（マウスリング）を生成中...", lang))
                    shroud = self._create_shroud_ring(geom, r2_raw, shroud_t)
                    if not self._is_valid_finite_solid(shroud):
                        raise RuntimeError(
                            f"Shroud generation failed ({self._describe_shape(shroud)})"
                        )
                    add_parts.append(shroud)

                bar.update(32, translate_text("3Dねじれ主翼を生成中...", lang))
                include_shroud = (style == 1)
                step_rad = (2.0 * math.pi) / float(n_blades)

                for i in range(n_blades):
                    phase = i * step_rad
                    add_parts.append(
                        self._build_single_blade_solid(
                            geom, blade_t, beta1_deg, beta2_deg,
                            u_start=0.0, phase_offset_rad=phase,
                            include_shroud_embed=include_shroud,
                        )
                    )

                if with_splitter:
                    bar.update(55, translate_text("スプリッターブレード（中間短翼）を生成中...", lang))
                    for i in range(n_blades):
                        phase = (i + 0.5) * step_rad
                        add_parts.append(
                            self._build_single_blade_solid(
                                geom, blade_t * 0.92, beta1_deg, beta2_deg,
                                u_start=0.32, phase_offset_rad=phase,
                                include_shroud_embed=include_shroud,
                            )
                        )

                bar.update(72, translate_text("ハブと全ブレードを一体化中...", lang))
                impeller_shape = self._fuse_verified(base_solid, add_parts)

                # 外周をインペラ外径 R2 で精密トリム
                bar.update(82, translate_text("外周をインペラ外径へ旋盤トリム中...", lang))
                imp_bb = impeller_shape.BoundBox
                pre_vol = impeller_shape.Volume if impeller_shape.Solids else 0.0
                trim_z0 = imp_bb.ZMin - 2.0
                trim_h = (imp_bb.ZMax - imp_bb.ZMin) + 4.0
                trim_cyl = Part.makeCylinder(R2, trim_h, FreeCAD.Vector(0.0, 0.0, trim_z0))
                try:
                    trimmed = self._ensure_positive_solid(impeller_shape.common(trim_cyl))
                    if self._is_valid_finite_solid(
                        trimmed,
                        min_vol=pre_vol * 0.45,
                        max_vol=pre_vol * 1.02,
                        min_z=imp_bb.ZMin - 0.5,
                        max_z=imp_bb.ZMax + 0.5,
                    ):
                        impeller_shape = trimmed
                    else:
                        FreeCAD.Console.PrintWarning(
                            f"[MakeImpeller] Outer trim skipped ({self._describe_shape(trimmed)})\n"
                        )
                except Exception as te:
                    FreeCAD.Console.PrintWarning(f"[MakeImpeller] Outer trim failed: {te}\n")

                # スカラップ軽量型: 翼間背面の外周を肉抜き
                if style == 2:
                    bar.update(88, translate_text("背面ディスクのスカラップ肉抜きを加工中...", lang))
                    n_total = n_blades * (2 if with_splitter else 1)
                    scallops = self._create_scallop_cutters(
                        geom, n_total, blade_t, beta1_deg, beta2_deg
                    )
                    if scallops:
                        try:
                            sc_bb = impeller_shape.BoundBox
                            sc_vol = impeller_shape.Volume if impeller_shape.Solids else 0.0
                            cut_sc = self._ensure_positive_solid(
                                impeller_shape.cut(Part.makeCompound(scallops))
                            )
                            if self._is_valid_finite_solid(
                                cut_sc,
                                min_vol=sc_vol * 0.65,
                                max_vol=sc_vol * 0.9999,
                                min_z=sc_bb.ZMin - 0.5,
                                max_z=sc_bb.ZMax + 0.5,
                            ):
                                impeller_shape = cut_sc
                            else:
                                FreeCAD.Console.PrintWarning(
                                    f"[MakeImpeller] Scallop cut skipped ({self._describe_shape(cut_sc)})\n"
                                )
                        except Exception as se:
                            FreeCAD.Console.PrintWarning(f"[MakeImpeller] Scallop cut failed: {se}\n")

                # 軸穴（キー溝 / Dカット / 止まり穴 / 丸穴）の加工
                bar.update(92, translate_text("軸穴・キー溝を加工中...", lang))
                if bore_type == 2:
                    z_bore_top = z1 + max(0.0, nose_h - max(2.8, r1h * 0.30))
                else:
                    z_bore_top = z1 + boss_h + 3.0

                bore_cutter = self._create_bore_cutter(bore_d, bore_type, z_bore_top)
                try:
                    br_bb = impeller_shape.BoundBox
                    br_vol = impeller_shape.Volume if impeller_shape.Solids else 0.0
                    bored = self._ensure_positive_solid(impeller_shape.cut(bore_cutter))
                    if self._is_valid_finite_solid(
                        bored,
                        min_vol=br_vol * 0.40,
                        max_vol=br_vol * 0.9999,
                        min_z=br_bb.ZMin - 0.5,
                        max_z=br_bb.ZMax + 0.5,
                    ):
                        impeller_shape = bored
                    else:
                        FreeCAD.Console.PrintWarning(
                            f"[MakeImpeller] Shaft hole skipped ({self._describe_shape(bored)})\n"
                        )
                except Exception as be:
                    FreeCAD.Console.PrintWarning(f"[MakeImpeller] Shaft hole failed: {be}\n")

                impeller_shape = self._safe_remove_splitter(impeller_shape)

                bar.update(96, translate_text("FreeCADへ登録中...", lang))
                style_names = ["SemiOpen", "Closed", "Scalloped"]
                obj = doc.addObject("Part::Feature", f"TurboImpeller_{style_names[style]}_D{int(D2)}")
                obj.Shape = impeller_shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.76, 0.80, 0.86)
                    obj.ViewObject.DisplayMode = "Shaded"
                    try:
                        obj.ViewObject.Shininess = 0.75
                        obj.ViewObject.Deviation = 0.10
                    except Exception:
                        pass

                out_bb = impeller_shape.BoundBox
                FreeCAD.Console.PrintMessage(
                    f"[MakeImpeller] {self._describe_shape(impeller_shape)}, "
                    f"D={out_bb.XLength:.1f}x{out_bb.YLength:.1f} mm, "
                    f"Z={out_bb.ZMin:.1f}..{out_bb.ZMax:.1f} mm\n"
                )

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeImpeller error: {str(e)}\n")
            QtWidgets.QMessageBox.critical(
                None,
                "Error" if is_en else "エラー",
                f"Failed to create impeller:\n{str(e)}"
                if is_en
                else f"インペラの生成中にエラーが発生しました:\n{str(e)}",
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeImpeller", Tool_MakeImpeller())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeMinnow.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _translated_shape(shape, vec):
    """全バージョンの FreeCAD で安全に動作するコピー平行移動ヘルパー"""
    sc = shape.copy()
    sc.translate(vec)
    return sc


def _find_icon(*names):
    """Core/ 併設の icons/ を優先してアイコンパスを解決する"""
    cur = os.path.dirname(os.path.abspath(__file__))
    fallback_dirs = []
    for _ in range(5):
        icons_dir = os.path.join(cur, "icons")
        if os.path.isdir(icons_dir):
            if os.path.isdir(os.path.join(cur, "Core")):
                for n in names:
                    p = os.path.join(icons_dir, n)
                    if os.path.isfile(p):
                        return p.replace("\\", "/")
            else:
                fallback_dirs.append(icons_dir)
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    for icons_dir in fallback_dirs:
        for n in names:
            p = os.path.join(icons_dir, n)
            if os.path.isfile(p):
                return p.replace("\\", "/")
    return ""


class MinnowDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(MinnowDialog, self).__init__(parent)
        self.setWindowTitle("ミノー・クランクベイトの設計")
        self.resize(450, 420)
        layout = QtWidgets.QFormLayout(self)

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "ミノー (スリム・定番ベイトフィッシュ型)",
            "クランクベイト (ファット・高浮力ハンプバック)",
            "フラットサイドシャッド (ハイバック・コフィンリップ)",
        ])

        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems([
            "左右2分割 ? 分解プレビュー (内部溝・オモリ室 ＋ 別体リップ)",
            "左右2分割 ? 3Dプリント平置き (全パーツZ=0接地 ＋ 別体リップ)",
            "一体型モデル (リップ・3箇所アイリング結合の完成形状)",
        ])

        self.spin_len = QtWidgets.QDoubleSpinBox()
        self.spin_len.setRange(35.0, 180.0)
        self.spin_len.setSingleStep(5.0)
        self.spin_len.setValue(75.0)
        self.spin_len.setSuffix(" mm")

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(6.0, 45.0)
        self.spin_w.setSingleStep(0.5)
        self.spin_w.setValue(12.5)
        self.spin_w.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(8.0, 55.0)
        self.spin_h.setSingleStep(0.5)
        self.spin_h.setValue(15.5)
        self.spin_h.setSuffix(" mm")

        self.spin_lip_len = QtWidgets.QDoubleSpinBox()
        self.spin_lip_len.setRange(0.0, 45.0)
        self.spin_lip_len.setSingleStep(1.0)
        self.spin_lip_len.setValue(14.0)
        self.spin_lip_len.setSuffix(" mm")

        self.spin_lip_ang = QtWidgets.QDoubleSpinBox()
        self.spin_lip_ang.setRange(15.0, 75.0)
        self.spin_lip_ang.setSingleStep(2.0)
        self.spin_lip_ang.setValue(38.0)
        self.spin_lip_ang.setSuffix(" deg")

        self.spin_weight_d = QtWidgets.QDoubleSpinBox()
        self.spin_weight_d.setRange(0.0, 16.0)
        self.spin_weight_d.setSingleStep(0.5)
        self.spin_weight_d.setValue(6.5)
        self.spin_weight_d.setSuffix(" mm")

        self.spin_wire_d = QtWidgets.QDoubleSpinBox()
        self.spin_wire_d.setRange(0.8, 2.4)
        self.spin_wire_d.setSingleStep(0.1)
        self.spin_wire_d.setValue(1.2)
        self.spin_wire_d.setSuffix(" mm")

        layout.addRow("ルアー形状:", self.combo_type)
        layout.addRow("出力モード:", self.combo_mode)
        layout.addRow("ボディ全長 (L):", self.spin_len)
        layout.addRow("最大体幅 (W):", self.spin_w)
        layout.addRow("最大体高 (H):", self.spin_h)
        layout.addRow("リップ長さ (0=リップレス):", self.spin_lip_len)
        layout.addRow("リップ潜行角:", self.spin_lip_ang)
        layout.addRow("内部オモリ球径:", self.spin_weight_d)
        layout.addRow("貫通ワイヤー溝径:", self.spin_wire_d)

        self.combo_type.currentIndexChanged.connect(self._apply_type_preset)
        self.combo_mode.currentIndexChanged.connect(self._sync_mode_ui)
        self._sync_mode_ui()

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _sync_mode_ui(self, *args):
        is_split = (self.combo_mode.currentIndex() in (0, 1))
        self.spin_weight_d.setEnabled(is_split)

    def _apply_type_preset(self, idx):
        L = self.spin_len.value()
        if idx == 0:
            self.spin_w.setValue(round(L * 0.165, 1))
            self.spin_h.setValue(round(L * 0.205, 1))
            self.spin_lip_len.setValue(round(L * 0.185, 1))
            self.spin_lip_ang.setValue(38.0)
        elif idx == 1:
            self.spin_w.setValue(round(L * 0.28, 1))
            self.spin_h.setValue(round(L * 0.34, 1))
            self.spin_lip_len.setValue(round(L * 0.26, 1))
            self.spin_lip_ang.setValue(26.0)
        else:
            self.spin_w.setValue(round(L * 0.155, 1))
            self.spin_h.setValue(round(L * 0.285, 1))
            self.spin_lip_len.setValue(round(L * 0.22, 1))
            self.spin_lip_ang.setValue(33.0)

    def get_values(self):
        return {
            "style": int(self.combo_type.currentIndex()),
            "mode": int(self.combo_mode.currentIndex()),
            "L": float(self.spin_len.value()),
            "W": float(self.spin_w.value()),
            "H": float(self.spin_h.value()),
            "lip_len": float(self.spin_lip_len.value()),
            "lip_ang": float(self.spin_lip_ang.value()),
            "weight_d": float(self.spin_weight_d.value()),
            "wire_d": float(self.spin_wire_d.value()),
        }


class Tool_MakeMinnow:
    def GetResources(self):
        return {
            "Pixmap": _find_icon("minnow.png", "minnow.jpg", "lure_spoon.png", "fish.png"),
            "MenuText": "ミノー・クランク作成",
            "ToolTip": "リップ差し込み溝・迂回ワイヤー溝・オモリ室・立体目玉を備えたハードルアーを生成します",
        }

    # ------------------------------------------------------------------
    # ソリッド健全性検証・安全なブーリアン演算ヘルパー
    # ------------------------------------------------------------------
    def _ensure_valid_solid(self, shape):
        if shape is None or shape.isNull() or not shape.Solids:
            return shape
        fixed = []
        for sol in shape.Solids:
            bb = sol.BoundBox
            out_pt = FreeCAD.Vector(bb.XMax + 20.0, bb.YMax + 20.0, bb.ZMax + 20.0)
            if (
                sol.Volume > 1e-5
                and sol.Orientation == "Forward"
                and not sol.isInside(out_pt, 1e-4, False)
            ):
                fixed.append(sol)
                continue
            rebuilt = None
            if len(sol.Shells) == 1:
                sh0 = sol.Shells[0].copy()
                sh1 = sh0.copy()
                sh1.reverse()
                for sh_c in (sh0, sh1):
                    try:
                        cand = Part.makeSolid(sh_c)
                        if cand.Volume > 1e-5 and not cand.isInside(out_pt, 1e-4, False):
                            rebuilt = cand
                            break
                    except Exception:
                        continue
            fixed.append(rebuilt if rebuilt is not None else sol)
        return fixed[0] if len(fixed) == 1 else Part.makeCompound(fixed)

    def _safe_cut(self, base, cutter):
        """特異点による突起残留（棒飛び出し）を防ぐ検証付き減算"""
        if cutter is None or cutter.isNull():
            return base
        bb0 = base.BoundBox
        vol0 = base.Volume
        offsets = (
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(1.3e-3, 0.0, -1.1e-3),
            FreeCAD.Vector(-1.7e-3, 0.0, 1.4e-3),
        )
        for off in offsets:
            try:
                c_use = cutter if off.Length < 1e-6 else _translated_shape(cutter, off)
                res = self._ensure_valid_solid(base.cut(c_use))
                if res is None or res.isNull() or not res.Solids:
                    continue
                bb1 = res.BoundBox
                out_pt = FreeCAD.Vector(bb1.XMax + 20.0, bb1.YMax + 20.0, bb1.ZMax + 20.0)
                if (
                    0.10 * vol0 < res.Volume <= vol0 * 1.0001
                    and bb1.XMin >= bb0.XMin - 0.3
                    and bb1.XMax <= bb0.XMax + 0.3
                    and bb1.YMin >= bb0.YMin - 0.3
                    and bb1.YMax <= bb0.YMax + 0.3
                    and bb1.ZMin >= bb0.ZMin - 0.3
                    and bb1.ZMax <= bb0.ZMax + 0.3
                    and not res.Solids[0].isInside(out_pt, 1e-4, False)
                ):
                    return res
            except Exception:
                continue
        return base

    def _safe_fuse(self, base, add_part):
        if add_part is None or add_part.isNull():
            return base
        vol0 = base.Volume
        for off in (FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1e-3, 0.0, 1e-3)):
            try:
                p_use = add_part if off.Length < 1e-6 else _translated_shape(add_part, off)
                res = self._ensure_valid_solid(base.fuse(p_use))
                if res and not res.isNull() and res.Solids and res.Volume >= vol0 * 0.999:
                    return res
            except Exception:
                continue
        return base

    # ------------------------------------------------------------------
    # 非対称魚体プロファイル（背線・腹線・体幅の一元計算）
    # ------------------------------------------------------------------
    def _profile_at(self, t, L, W, H, style, wire_d=1.2):
        t = min(max(float(t), 0.0), 1.0)
        x = t * L

        if style == 1:  # クランクベイト（ファット＆ハンプバック）
            peak_t = 0.30
            k_flat = 1.08
            z_nose = 0.02 * H
            arch = 0.07 * H * math.sin(math.pi * (t ** 0.78))
            p_tail_w, p_tail_h = 1.45, 1.40
        elif style == 2:  # フラットサイドシャッド（ハイバック＆フラット側面）
            peak_t = 0.33
            k_flat = 2.15
            z_nose = 0.01 * H
            arch = 0.06 * H * math.sin(math.pi * (t ** 0.80))
            p_tail_w, p_tail_h = 1.30, 1.22
        else:  # ミノー（定番スリムベイトフィッシュ）
            peak_t = 0.35
            k_flat = 1.28
            z_nose = 0.03 * H
            arch = 0.045 * H * math.sin(math.pi * (t ** 0.85))
            p_tail_w, p_tail_h = 1.28, 1.18

        min_hw_nose = max(wire_d * 0.5 + 0.85, W * 0.11)
        min_hh_nose = max(wire_d * 0.5 + 0.95, H * 0.11)
        min_hw_tail = max(wire_d * 0.5 + 0.80, W * 0.095)
        min_hh_tail = max(wire_d * 0.5 + 1.15, H * 0.135)

        if t <= peak_t:
            u = t / peak_t
            s_w = math.sin(0.5 * math.pi * (u ** 0.72))
            s_h = math.sin(0.5 * math.pi * (u ** 0.68))
            hw = min_hw_nose + (W * 0.5 - min_hw_nose) * s_w
            hh_up = min_hh_nose * 0.95 + (H * 0.53 - min_hh_nose * 0.95) * s_h
            hh_dn = min_hh_nose * 1.05 + (H * 0.47 - min_hh_nose * 1.05) * (
                math.sin(0.5 * math.pi * (u ** 0.74))
            )
        else:
            u = (t - peak_t) / (1.0 - peak_t)
            c_w = math.cos(0.5 * math.pi * u) ** p_tail_w
            c_h = math.cos(0.5 * math.pi * u) ** p_tail_h
            peduncle_dip = 1.0 - 0.06 * math.exp(-((t - 0.88) / 0.07) ** 2)
            hw = (min_hw_tail + (W * 0.5 - min_hw_tail) * c_w) * peduncle_dip
            hh_up = (min_hh_tail + (H * 0.53 - min_hh_tail) * c_h) * peduncle_dip
            hh_dn = (min_hh_tail + (H * 0.47 - min_hh_tail) * (c_h ** 1.06)) * peduncle_dip

        cz = z_nose * ((1.0 - t) ** 1.9) + arch
        return {
            "x": x,
            "cz": cz,
            "hw": hw,
            "ht": hh_up,
            "hb": hh_dn,
            "z_top": cz + hh_up,
            "z_bot": cz - hh_dn,
            "k_flat": k_flat,
        }

    def _surface_y_at(self, t, z, L, W, H, style, wire_d=1.2):
        """指定した (t, z) におけるボディ側面の表面 Y 座標を返す"""
        pf = self._profile_at(t, L, W, H, style, wire_d)
        cz, hw, ht, hb, kf = pf["cz"], pf["hw"], pf["ht"], pf["hb"], pf["k_flat"]
        if z >= cz:
            cos_th = min(1.0, (z - cz) / max(1e-5, ht))
        else:
            cos_th = max(-1.0, (z - cz) / max(1e-5, hb))
        sin_th = math.sqrt(max(0.0, 1.0 - cos_th * cos_th))
        return hw * math.tanh(kf * sin_th) / math.tanh(kf)

    def _make_section_wire(self, t, L, W, H, style, wire_d=1.2):
        """背・腹に折れ線が出ない周期Bスプライン閉断面ワイヤーを生成"""
        pf = self._profile_at(t, L, W, H, style, wire_d)
        x, cz, hw, ht, hb, kf = pf["x"], pf["cz"], pf["hw"], pf["ht"], pf["hb"], pf["k_flat"]
        denom = math.tanh(kf)

        n_pts = 20
        pts = []
        for i in range(n_pts):
            th = (2.0 * math.pi * i) / float(n_pts)
            c = math.cos(th)
            s = math.sin(th)
            y = hw * math.tanh(kf * s) / denom
            z = cz + (ht * c if c >= 0.0 else hb * c)
            pts.append(FreeCAD.Vector(x, y, z))

        bs = Part.BSplineCurve()
        try:
            bs.interpolate(pts, PeriodicFlag=True)
        except Exception:
            bs.interpolate(pts + [pts[0]])
        return Part.Wire([bs.toShape()])

    def _build_body(self, L, W, H, style, wire_d):
        stations = [0.0, 0.025, 0.07, 0.14, 0.23, 0.34, 0.48, 0.63, 0.77, 0.89, 0.96, 1.0]
        wires = [self._make_section_wire(t, L, W, H, style, wire_d) for t in stations]
        try:
            body = Part.makeLoft(wires, True, False, False, 3)
        except TypeError:
            body = Part.makeLoft(wires, True, False)

        # 鼻先を滑らかなドームで丸める
        pf0 = self._profile_at(0.0, L, W, H, style, wire_d)
        nose_dome_r = min(pf0["hw"], pf0["ht"], pf0["hb"]) * 0.92
        if nose_dome_r > 0.4:
            nose_cap = Part.makeSphere(
                nose_dome_r,
                FreeCAD.Vector(nose_dome_r * 0.35, 0.0, pf0["cz"]),
            )
            body = self._safe_fuse(body, nose_cap)

        return self._ensure_valid_solid(body)

    # ------------------------------------------------------------------
    # 頭部ディテール（アイソケット ＋ 立体3D眼球ドーム ＋ エラ蓋ライン）
    # ------------------------------------------------------------------
    def _add_face_details(self, body, L, W, H, style, wire_d):
        t_eye = 0.145 if style != 1 else 0.155
        pf_e = self._profile_at(t_eye, L, W, H, style, wire_d)
        x_eye = pf_e["x"]
        z_eye = pf_e["cz"] + pf_e["ht"] * 0.18
        y_surf = self._surface_y_at(t_eye, z_eye, L, W, H, style, wire_d)

        eye_r = max(1.4, min(H * 0.13, L * 0.040))
        sock_depth = min(0.60, max(0.30, y_surf * 0.16))
        y_sock_floor = max(wire_d * 0.5 + 0.9, y_surf - sock_depth)

        # 1. 左右の平底アイソケット彫り込み
        for sy in (-1.0, 1.0):
            y_start = sy * y_sock_floor
            dir_y = FreeCAD.Vector(0.0, sy, 0.0)
            sock_cyl = Part.makeCylinder(eye_r, W, FreeCAD.Vector(x_eye, y_start, z_eye), dir_y)
            body = self._safe_cut(body, sock_cyl)

        # 2. 内部ワイヤー溝へ侵入しない外側限定3D眼球ドームを結合
        ball_r = eye_r * 0.76
        for sy in (-1.0, 1.0):
            y_center = sy * (y_sock_floor - ball_r * 0.35)
            sp = Part.makeSphere(ball_r, FreeCAD.Vector(x_eye, y_center, z_eye))
            clip_y0 = (y_sock_floor - 0.15) if sy > 0 else -(y_sock_floor - 0.15 + ball_r * 2.5)
            clip_box = Part.makeBox(
                ball_r * 3.0,
                ball_r * 2.5,
                ball_r * 3.0,
                FreeCAD.Vector(x_eye - ball_r * 1.5, clip_y0, z_eye - ball_r * 1.5),
            )
            try:
                dome = sp.common(clip_box)
                body = self._safe_fuse(body, dome)
            except Exception:
                pass

        # 3. エラ蓋（オペルクルム）の浅い円弧モールド溝
        t_gill = t_eye + 0.075
        pf_g = self._profile_at(t_gill, L, W, H, style, wire_d)
        y_gill = self._surface_y_at(t_gill, pf_g["cz"], L, W, H, style, wire_d)
        if y_gill > 2.4:
            gill_R = max(4.0, H * 0.44)
            gill_tube_r = 0.48
            x_g_center = pf_g["x"] - gill_R * 0.88
            z_g_center = pf_g["cz"] + H * 0.04
            for sy in (-1.0, 1.0):
                tor = Part.makeTorus(
                    gill_R,
                    gill_tube_r,
                    FreeCAD.Vector(x_g_center, sy * (y_gill + gill_tube_r - 0.36), z_g_center),
                    FreeCAD.Vector(0.0, 1.0, 0.0),
                )
                g_clip = Part.makeBox(
                    gill_R * 1.2,
                    W,
                    pf_g["ht"] * 1.25,
                    FreeCAD.Vector(
                        x_g_center + gill_R * 0.35,
                        -W * 0.5,
                        pf_g["cz"] - pf_g["hb"] * 0.62,
                    ),
                )
                try:
                    gill_cutter = tor.common(g_clip)
                    body = self._safe_cut(body, gill_cutter)
                except Exception:
                    pass

        return body

    # ------------------------------------------------------------------
    # 顎幅に適合するダイビングリップ ＆ 差し込みスロット生成
    # ------------------------------------------------------------------
    def _build_lip_and_slot(self, L, W, H, style, lip_len, lip_ang, wire_d):
        if lip_len <= 0.5:
            return None, None, None

        t_chin = 0.048 if style == 1 else (0.058 if style == 2 else 0.072)
        pf_c = self._profile_at(t_chin, L, W, H, style, wire_d)
        z_hinge = pf_c["z_bot"] + (pf_c["ht"] + pf_c["hb"]) * 0.14
        hw_chin = self._surface_y_at(t_chin, z_hinge, L, W, H, style, wire_d)

        lip_t = max(1.3, min(2.4, L * 0.022))

        # 顎の横からはみ出さないよう付け根幅とタング幅を顎局所幅以内に制限
        tang_hw = max(1.0, min(hw_chin * 0.52, W * 0.22))
        tang_len = min(L * 0.046, H * 0.20, 3.8)
        neck_hw = max(tang_hw + 0.25, min(hw_chin * 0.76, W * 0.34))

        if style == 1:
            blade_hw = max(neck_hw + 0.8, min(W * 0.52, lip_len * 0.46))
        elif style == 2:
            blade_hw = max(neck_hw + 0.6, min(W * 0.46, lip_len * 0.42))
        else:
            blade_hw = max(neck_hw + 0.5, min(W * 0.40, lip_len * 0.36))

        p_nl = FreeCAD.Vector(0.0, -neck_hw, 0.0)
        p_nr = FreeCAD.Vector(0.0, neck_hw, 0.0)

        if style == 2:
            blade_pts = [
                p_nl,
                FreeCAD.Vector(lip_len * 0.58, -blade_hw, 0.0),
                FreeCAD.Vector(lip_len * 0.90, -blade_hw * 0.68, 0.0),
                FreeCAD.Vector(lip_len, -blade_hw * 0.32, 0.0),
                FreeCAD.Vector(lip_len, blade_hw * 0.32, 0.0),
                FreeCAD.Vector(lip_len * 0.90, blade_hw * 0.68, 0.0),
                FreeCAD.Vector(lip_len * 0.58, blade_hw, 0.0),
                p_nr,
            ]
            front_edges = list(Part.makePolygon(blade_pts).Edges)
        else:
            poles = [
                p_nl,
                FreeCAD.Vector(lip_len * 0.28, -blade_hw * 0.96, 0.0),
                FreeCAD.Vector(lip_len * 0.68, -blade_hw * 1.05, 0.0),
                FreeCAD.Vector(lip_len * 0.98, -blade_hw * 0.52, 0.0),
                FreeCAD.Vector(lip_len * 1.03, 0.0, 0.0),
                FreeCAD.Vector(lip_len * 0.98, blade_hw * 0.52, 0.0),
                FreeCAD.Vector(lip_len * 0.68, blade_hw * 1.05, 0.0),
                FreeCAD.Vector(lip_len * 0.28, blade_hw * 0.96, 0.0),
                p_nr,
            ]
            bs_b = Part.BSplineCurve()
            bs_b.buildFromPoles(poles)
            front_edges = [bs_b.toShape()]

        p_tl0 = FreeCAD.Vector(0.0, -tang_hw, 0.0)
        p_tl1 = FreeCAD.Vector(-tang_len, -tang_hw, 0.0)
        p_tr1 = FreeCAD.Vector(-tang_len, tang_hw, 0.0)
        p_tr0 = FreeCAD.Vector(0.0, tang_hw, 0.0)

        back_wire = Part.makePolygon([p_nr, p_tr0, p_tr1, p_tl1, p_tl0, p_nl])
        full_wire = Part.Wire(front_edges + list(back_wire.Edges))
        lip_flat = Part.Face(full_wire).extrude(FreeCAD.Vector(0.0, 0.0, lip_t))
        lip_local = _translated_shape(lip_flat, FreeCAD.Vector(0.0, 0.0, -lip_t * 0.5))

        clr = 0.15
        slot_local = Part.makeBox(
            tang_len + 1.8,
            (tang_hw + clr) * 2.0,
            lip_t + clr * 2.0,
            FreeCAD.Vector(-tang_len - clr, -(tang_hw + clr), -(lip_t * 0.5 + clr)),
        )

        rot = FreeCAD.Rotation(FreeCAD.Vector(0.0, 1.0, 0.0), 180.0 - lip_ang)
        hinge_pt = FreeCAD.Vector(pf_c["x"], 0.0, z_hinge)
        plc = FreeCAD.Placement(hinge_pt, rot)

        lip_placed = lip_local.copy()
        lip_placed.Placement = plc

        slot_placed = slot_local.copy()
        slot_placed.Placement = plc

        return lip_placed, lip_flat, slot_placed

    # ------------------------------------------------------------------
    # メイン実行処理
    # ------------------------------------------------------------------
    def Activated(self):
        lang = get_language()
        dlg = MinnowDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        style = vals["style"]
        mode = vals["mode"]
        L = vals["L"]
        W = vals["W"]
        H = vals["H"]
        wire_d = vals["wire_d"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("LureDesign")
        doc.openTransaction("CreateMinnow")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ミノー・クランク作成", lang),
                    initial_text=translate_text("非対称魚体ボディをロフト成形中...", lang),
                )

                body = self._build_body(L, W, H, style, wire_d)

                bar.update(28, translate_text("立体3Dアイソケットとエラ蓋ラインを造形中...", lang))
                body = self._add_face_details(body, L, W, H, style, wire_d)

                lip_placed, lip_flat, lip_slot_cutter = self._build_lip_and_slot(
                    L, W, H, style, vals["lip_len"], vals["lip_ang"], wire_d
                )

                pf_nose = self._profile_at(0.0, L, W, H, style, wire_d)
                pf_belly = self._profile_at(0.45, L, W, H, style, wire_d)
                pf_tail = self._profile_at(1.0, L, W, H, style, wire_d)
                nose_dome_r = min(pf_nose["hw"], pf_nose["ht"], pf_nose["hb"]) * 0.92

                p_nose_eye = FreeCAD.Vector(-nose_dome_r * 0.45, 0.0, pf_nose["cz"])
                p_belly_eye = FreeCAD.Vector(pf_belly["x"], 0.0, pf_belly["z_bot"])
                p_tail_eye = FreeCAD.Vector(L, 0.0, pf_tail["cz"])

                # ==========================================================
                # モード 2: 一体型フルボディ（完成ルアー形状）
                # ==========================================================
                if mode == 2:
                    bar.update(65, translate_text("ダイビングリップと3箇所のアイリングを結合中...", lang))
                    if lip_placed is not None:
                        body = self._safe_fuse(body, lip_placed)

                    ring_R = max(1.5, min(2.6, L * 0.024))
                    ring_r = max(0.50, min(0.85, wire_d * 0.45))
                    for pt_eye in (p_nose_eye, p_belly_eye, p_tail_eye):
                        tor = Part.makeTorus(ring_R, ring_r, pt_eye, FreeCAD.Vector(0.0, 1.0, 0.0))
                        body = self._safe_fuse(body, tor)

                    o = doc.addObject("Part::Feature", f"Minnow_Complete_L{int(L)}")
                    o.Shape = body
                    if hasattr(o, "ViewObject") and o.ViewObject:
                        o.ViewObject.ShapeColor = (0.20, 0.58, 0.80)
                        o.ViewObject.DisplayMode = "Shaded"

                # ==========================================================
                # モード 0 / 1: 左右2分割 ＋ 別体クリアリップ
                # ==========================================================
                else:
                    bar.update(52, translate_text("リップ溝・オモリ室・迂回ワイヤー溝を順次加工中...", lang))

                    if lip_slot_cutter is not None:
                        body = self._safe_cut(body, lip_slot_cutter)

                    t_w = 0.35
                    pf_w = self._profile_at(t_w, L, W, H, style, wire_d)
                    z_w = pf_w["cz"] - pf_w["hb"] * 0.24
                    y_surf_w = self._surface_y_at(t_w, z_w, L, W, H, style, wire_d)
                    w_rad = 0.0
                    if vals["weight_d"] >= 1.5 and y_surf_w > 2.6:
                        w_rad = min(
                            vals["weight_d"] * 0.5,
                            y_surf_w - 1.7,
                            (pf_w["ht"] + pf_w["hb"]) * 0.30,
                        )
                        if w_rad >= 1.0:
                            w_sphere = Part.makeSphere(w_rad, FreeCAD.Vector(pf_w["x"], 0.0, z_w))
                            body = self._safe_cut(body, w_sphere)

                    wr = (wire_d * 0.5) + 0.15
                    z_arch = max(pf_w["cz"] + wr + 0.5, z_w + w_rad + wr + 0.9)
                    z_arch = min(z_arch, pf_w["z_top"] - wr - 1.6)
                    p_mid1 = FreeCAD.Vector(pf_w["x"], 0.0, z_arch)
                    p_mid2 = FreeCAD.Vector(pf_belly["x"], 0.0, z_arch * 0.85)

                    def _cut_segment(bd, pa, pb, rad, ext_a=0.0, ext_b=0.0):
                        v = pb - pa
                        ln = v.Length
                        if ln < 1e-4:
                            return bd
                        v.normalize()
                        start = pa - v * ext_a
                        total_l = ln + ext_a + ext_b
                        bd = self._safe_cut(bd, Part.makeCylinder(rad, total_l, start, v))
                        bd = self._safe_cut(bd, Part.makeSphere(rad * 1.02, pa))
                        bd = self._safe_cut(bd, Part.makeSphere(rad * 1.02, pb))
                        return bd

                    body = _cut_segment(body, p_nose_eye, p_mid1, wr, ext_a=4.0, ext_b=0.0)
                    body = _cut_segment(body, p_mid1, p_mid2, wr, ext_a=0.0, ext_b=0.0)
                    body = _cut_segment(body, p_mid2, p_tail_eye, wr, ext_a=0.0, ext_b=3.0)
                    body = _cut_segment(body, p_mid2, p_belly_eye, wr, ext_a=0.0, ext_b=3.0)

                    # 1.75mmフィラメント位置決めダボ穴（局所肉厚から深さを自動制限）
                    dowel_r = 0.98
                    for t_pin, z_rel in ((0.24, 0.24), (0.63, 0.10)):
                        pf_p = self._profile_at(t_pin, L, W, H, style, wire_d)
                        zp = pf_p["cz"] + pf_p["ht"] * z_rel
                        if abs(zp - z_arch) < (wr + dowel_r + 0.8):
                            zp = pf_p["cz"] - pf_p["hb"] * 0.28
                        y_sp = self._surface_y_at(t_pin, zp, L, W, H, style, wire_d)
                        half_depth = min(2.2, y_sp - 1.6)
                        if half_depth >= 0.9:
                            pin_hole = Part.makeCylinder(
                                dowel_r,
                                half_depth * 2.0,
                                FreeCAD.Vector(pf_p["x"], -half_depth, zp),
                                FreeCAD.Vector(0.0, 1.0, 0.0),
                            )
                            body = self._safe_cut(body, pin_hole)

                    bar.update(80, translate_text("左右ハーフボディに分割・配置中...", lang))
                    bb = body.BoundBox
                    pad = 12.0
                    bx = bb.XLength + pad * 2.0
                    bz = bb.ZLength + pad * 2.0
                    by = max(W * 2.0, bb.YLength + pad)

                    box_r = Part.makeBox(bx, by, bz, FreeCAD.Vector(bb.XMin - pad, 0.0, bb.ZMin - pad))
                    box_l = Part.makeBox(bx, by, bz, FreeCAD.Vector(bb.XMin - pad, -by, bb.ZMin - pad))

                    half_r = self._ensure_valid_solid(body.common(box_r))
                    half_l = self._ensure_valid_solid(body.common(box_l))
                    lip_out = None

                    if mode == 0:
                        gap = max(4.0, W * 0.42)
                        half_r.translate(FreeCAD.Vector(0.0, gap, 0.0))
                        half_l.translate(FreeCAD.Vector(0.0, -gap, 0.0))
                        if lip_placed is not None:
                            ang_rad = math.radians(vals["lip_ang"])
                            slide = FreeCAD.Vector(
                                -math.cos(ang_rad) * 4.5,
                                0.0,
                                -math.sin(ang_rad) * 4.5,
                            )
                            lip_out = _translated_shape(lip_placed, slide)
                    else:
                        half_r.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), 90.0)
                        half_l.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), -90.0)

                        r_bb = half_r.BoundBox
                        l_bb = half_l.BoundBox
                        half_r.translate(FreeCAD.Vector(0.0, -r_bb.YMin + 5.0, -r_bb.ZMin))
                        half_l.translate(FreeCAD.Vector(0.0, -l_bb.YMax - 5.0, -l_bb.ZMin))

                        if lip_flat is not None:
                            lip_bb = lip_flat.BoundBox
                            lip_out = _translated_shape(
                                lip_flat,
                                FreeCAD.Vector(
                                    -lip_bb.XMax - 8.0,
                                    -0.5 * (lip_bb.YMin + lip_bb.YMax),
                                    -lip_bb.ZMin,
                                ),
                            )

                    o_r = doc.addObject("Part::Feature", "Minnow_RightHalf")
                    o_r.Shape = half_r
                    o_l = doc.addObject("Part::Feature", "Minnow_LeftHalf")
                    o_l.Shape = half_l

                    for o, col in ((o_r, (0.18, 0.54, 0.78)), (o_l, (0.24, 0.62, 0.85))):
                        if hasattr(o, "ViewObject") and o.ViewObject:
                            o.ViewObject.ShapeColor = col
                            o.ViewObject.DisplayMode = "Shaded"

                    if lip_out is not None:
                        o_lip = doc.addObject("Part::Feature", "Minnow_ClearLip")
                        o_lip.Shape = lip_out
                        if hasattr(o_lip, "ViewObject") and o_lip.ViewObject:
                            o_lip.ViewObject.ShapeColor = (0.76, 0.91, 0.98)
                            o.ViewObject.DisplayMode = "Shaded"
                            try:
                                o_lip.ViewObject.Transparency = 45
                            except Exception:
                                pass

                doc.recompute()
                bundle_parts(doc, "ミノー・クランク")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeMinnow error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ルアー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeMinnow", Tool_MakeMinnow())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/MakeDolphin.py
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _pchip_slopes(xs, ys):
    """
    Fritsch-Carlson 単調3次エルミート補間（PCHIP）の節点勾配を計算。
    オーバーシュートや意図しないくびれ・波打ちを防ぎ、滑らかな解剖学プロファイルを作る。
    """
    n = len(xs)
    hs = [xs[i + 1] - xs[i] for i in range(n - 1)]
    deltas = [(ys[i + 1] - ys[i]) / max(1e-9, hs[i]) for i in range(n - 1)]

    ds = [0.0] * n
    for i in range(1, n - 1):
        d0 = deltas[i - 1]
        d1 = deltas[i]
        if d0 * d1 <= 0.0:
            ds[i] = 0.0
        else:
            w1 = 2.0 * hs[i] + hs[i - 1]
            w2 = hs[i] + 2.0 * hs[i - 1]
            ds[i] = (w1 + w2) / (w1 / d0 + w2 / d1)

    # 両端の単調性維持勾配
    d_start = ((2.0 * hs[0] + hs[1]) * deltas[0] - hs[0] * deltas[1]) / max(1e-9, hs[0] + hs[1])
    if d_start * deltas[0] <= 0.0:
        d_start = 0.0
    elif (deltas[0] * deltas[1] < 0.0) and (abs(d_start) > abs(3.0 * deltas[0])):
        d_start = 3.0 * deltas[0]
    ds[0] = d_start

    d_end = (
        (2.0 * hs[-1] + hs[-2]) * deltas[-1] - hs[-1] * deltas[-2]
    ) / max(1e-9, hs[-1] + hs[-2])
    if d_end * deltas[-1] <= 0.0:
        d_end = 0.0
    elif (deltas[-1] * deltas[-2] < 0.0) and (abs(d_end) > abs(3.0 * deltas[-1])):
        d_end = 3.0 * deltas[-1]
    ds[-1] = d_end

    return ds


def _pchip_eval(xs, ys, ds, x):
    """事前計算したPCHIPテーブルから任意の x における値を高速評価"""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]

    lo = 0
    hi = len(xs) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if xs[mid] <= x:
            lo = mid
        else:
            hi = mid

    h = max(1e-9, xs[lo + 1] - xs[lo])
    s = (x - xs[lo]) / h
    s2 = s * s
    s3 = s2 * s

    h00 = 2.0 * s3 - 3.0 * s2 + 1.0
    h10 = s3 - 2.0 * s2 + s
    h01 = -2.0 * s3 + 3.0 * s2
    h11 = s3 - s2
    return h00 * ys[lo] + h10 * h * ds[lo] + h01 * ys[lo + 1] + h11 * h * ds[lo + 1]


def _is_valid_solid(shape):
    if shape is None or shape.isNull():
        return False
    try:
        if not shape.isValid():
            return False
    except Exception:
        return False
    solids = getattr(shape, "Solids", None) or []
    return len(solids) > 0 and sum(max(0.0, s.Volume) for s in solids) > 1e-3


def _is_single_valid_solid(shape):
    return _is_valid_solid(shape) and len(shape.Solids) == 1


def _ensure_positive_solid(shape):
    if shape is None or shape.isNull():
        return shape
    try:
        if shape.Volume < 0.0:
            shape = shape.copy()
            shape.reverse()
    except Exception:
        pass
    return shape


def _bb_encloses(cand_bb, target_bb, tol=0.45):
    return (
        cand_bb.XMin <= target_bb.XMin + tol
        and cand_bb.XMax >= target_bb.XMax - tol
        and cand_bb.YMin <= target_bb.YMin + tol
        and cand_bb.YMax >= target_bb.YMax - tol
        and cand_bb.ZMin <= target_bb.ZMin + tol
        and cand_bb.ZMax >= target_bb.ZMax - tol
    )


def _bb_within(cand_bb, limit_bb, tol=0.65):
    return (
        cand_bb.XMin >= limit_bb.XMin - tol
        and cand_bb.XMax <= limit_bb.XMax + tol
        and cand_bb.YMin >= limit_bb.YMin - tol
        and cand_bb.YMax <= limit_bb.YMax + tol
        and cand_bb.ZMin >= limit_bb.ZMin - tol
        and cand_bb.ZMax <= limit_bb.ZMax + tol
    )


def _fuse_solids_verified(parts):
    """バウンディングボックス上下限・単一ソリッド・体積検証付きの高速統合"""
    valid = [_ensure_positive_solid(p) for p in parts if _is_valid_solid(p)]
    if not valid:
        raise RuntimeError(translate_text("有効なソリッドパーツを生成できませんでした。", get_language()))
    if len(valid) == 1:
        return valid[0]

    union_bb = FreeCAD.BoundBox()
    for p in valid:
        union_bb.add(p.BoundBox)
    max_single_vol = max(p.Volume for p in valid)

    base = valid[0]
    rest = valid[1:]

    for tol in (0.0, 1e-3, 1e-2):
        try:
            cand = base.multiFuse(rest, tol) if tol > 0.0 else base.multiFuse(rest)
            cand = _ensure_positive_solid(cand)
            if (
                _is_single_valid_solid(cand)
                and cand.Volume >= max_single_vol * 0.98
                and _bb_encloses(cand.BoundBox, union_bb)
                and _bb_within(cand.BoundBox, union_bb)
            ):
                return cand
        except Exception:
            continue

    acc = base
    leftovers = []
    for p in rest:
        step_bb = FreeCAD.BoundBox(acc.BoundBox)
        step_bb.add(p.BoundBox)
        min_step_vol = max(acc.Volume, p.Volume) * 0.99

        merged = False
        for z_nudge in (0.0, 1.5e-3, -1.5e-3):
            p_try = p.copy()
            if abs(z_nudge) > 0.0:
                p_try.translate(FreeCAD.Vector(0.0, 0.0, z_nudge))
            for tol in (None, 1e-3, 1e-2):
                try:
                    cand = acc.fuse(p_try, tol) if tol is not None else acc.fuse(p_try)
                    cand = _ensure_positive_solid(cand)
                    if (
                        _is_single_valid_solid(cand)
                        and cand.Volume >= min_step_vol
                        and _bb_encloses(cand.BoundBox, step_bb)
                        and _bb_within(cand.BoundBox, step_bb)
                    ):
                        acc = cand
                        merged = True
                        break
                except Exception:
                    continue
            if merged:
                break

        if not merged:
            leftovers.append(p)

    if leftovers:
        return Part.makeCompound([acc] + leftovers)
    return acc


class DolphinDialog(TranslatedDialog):
    """イルカ（ドルフィン）設計ダイアログ"""
    def __init__(self, parent=None):
        super(DolphinDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("3D Dolphin Generator" if is_en else "イルカ（ドルフィン）の作成")
        self.resize(450, 410)

        layout = QtWidgets.QFormLayout(self)

        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(30.0, 260.0)
        self.spin_size.setSingleStep(10.0)
        self.spin_size.setDecimals(1)
        self.spin_size.setValue(115.0)
        self.spin_size.setSuffix(" mm")

        self.combo_pose = QtWidgets.QComboBox()
        self.combo_pose.addItems([
            "スイミング・自立マスコット (単体・安定デスク飾り)",
            "ジャンプポーズ・波しぶき台座付き (水面から跳ねる彫刻)",
            "テールアップ・リングスタンド (波紋トレイ＋尾ビレ指輪掛け)"
        ])

        self.combo_species = QtWidgets.QComboBox()
        self.combo_species.addItems([
            "バンドウイルカ (王道のくちばし・スマートな流線型)",
            "シャチ / オルカ風 (丸みのある吻端・力強い大型背ビレ)",
            "ベルーガ / シロイルカ風 (愛らしい丸おでこ・穏やかな背稜)"
        ])

        self.spin_arch = QtWidgets.QDoubleSpinBox()
        self.spin_arch.setRange(40.0, 140.0)
        self.spin_arch.setSingleStep(10.0)
        self.spin_arch.setDecimals(0)
        self.spin_arch.setValue(100.0)
        self.spin_arch.setSuffix(" %")

        self.chk_eyes = QtWidgets.QCheckBox(
            "Add cute 3D relief eyes"
            if is_en
            else "頭部側面に控えめで自然な目（アイレリーフ）を付ける"
        )
        self.chk_eyes.setChecked(True)

        self.chk_flat_base = QtWidgets.QCheckBox(
            "Flatten bottom slightly for stable placement (Swimming mode)"
            if is_en
            else "お腹の底面をわずかに平らにして自立・3Dプリントしやすくする"
        )
        self.chk_flat_base.setChecked(True)

        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems([
            "種類におまかせ (おすすめカラー)",
            "ドルフィンブルー (爽やかな青)",
            "オーシャンシアン (南国マリンブルー)",
            "オルカチャコール (シャチ風ブラック)",
            "ベルーガパール (純白パール)",
            "コーラルピンク (桜イルカ)"
        ])

        self.combo_pose.currentIndexChanged.connect(self._on_pose_changed)
        self._on_pose_changed(0)

        layout.addRow(
            "<b>Overall Size (Max Dim):</b>" if is_en else "<b>全体の大きさ (最大寸法):</b>",
            self.spin_size
        )
        layout.addRow(
            "<b>Pose / Style:</b>" if is_en else "<b>ポーズ / スタイル:</b>",
            self.combo_pose
        )
        layout.addRow(
            "<b>Dolphin Form:</b>" if is_en else "<b>フォルムの種類:</b>",
            self.combo_species
        )
        layout.addRow(
            "<b>Body Arch / Dynamic Curve:</b>" if is_en else "<b>体の反り・躍動感:</b>",
            self.spin_arch
        )
        layout.addRow("", self.chk_eyes)
        layout.addRow("", self.chk_flat_base)
        layout.addRow(
            "<b>Color:</b>" if is_en else "<b>カラー:</b>",
            self.combo_color
        )
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _on_pose_changed(self, idx):
        self.chk_flat_base.setEnabled(idx == 0)

    def get_values(self):
        return {
            "size": float(self.spin_size.value()),
            "pose": int(self.combo_pose.currentIndex()),
            "species": int(self.combo_species.currentIndex()),
            "arch_pct": float(self.spin_arch.value()),
            "with_eyes": bool(self.chk_eyes.isChecked()),
            "flat_base": bool(self.chk_flat_base.isChecked()),
            "color_idx": int(self.combo_color.currentIndex()),
        }


class Tool_MakeDolphin:
    def GetResources(self):
        icon_path = resolve_icon_path(
            __file__, "dolphin.png", "dolphin.jpg", fallback="starfish.png"
        )
        return {
            "Pixmap": icon_path,
            "MenuText": "イルカ（ドルフィン）の作成",
            "ToolTip": "流体力学的な翼断面ヒレと本物の海獣シルエットを持つイルカ・シャチ・ベルーガを高速生成します",
        }

    # ------------------------------------------------------------------
    # スパイン（姿勢曲線）と海獣解剖学プロファイル（PCHIP単調補間）
    # ------------------------------------------------------------------
    def _build_spine_table(self, pose, arch_k):
        """t=0 (吻端) から t=1 (尾ビレ中央ノッチ) までの滑らかなスパイン座標テーブルを構築"""
        n_dense = 200
        arc_len = 96.0 if pose == 2 else 102.0
        ds = arc_len / float(n_dense)

        def _beta_rad(t):
            if pose == 0:
                # スイミング: 吻端から尾まで優美につながる三日月アーチ
                deg = arch_k * (18.5 * math.cos(math.pi * t) - 2.0 * math.sin(math.pi * t))
                return math.radians(deg)
            elif pose == 1:
                # ジャンプ: 水面から斜め上空へ躍り出るダイナミックなアーチ
                scale = 0.72 + 0.28 * arch_k
                deg = (17.0 - 80.0 * (t ** 1.12)) * scale
                return math.radians(deg)
            else:
                # テールアップ・リングスタンド: 胸を預けて尾を高く反り上げるポーズ
                scale = 0.85 + 0.15 * arch_k
                deg = -24.0 * scale + min(90.0, (24.0 + 82.0) * scale) * (t ** 1.12)
                return math.radians(deg)

        table = []
        x_cur = 0.0
        z_cur = 0.0
        for i in range(n_dense + 1):
            t = i / float(n_dense)
            b = _beta_rad(t)
            table.append((t, x_cur, z_cur, b))
            if i < n_dense:
                b_mid = _beta_rad((i + 0.5) / float(n_dense))
                x_cur += -math.cos(b_mid) * ds
                z_cur += math.sin(b_mid) * ds
        return table

    def _eval_spine(self, table, t):
        """位置 t における (基準点C, 後方単位接線T, 背中上向き法線U, 角度beta) を返す"""
        tc = max(0.0, min(1.0, float(t)))
        n = len(table) - 1
        pos = tc * n
        idx = min(n - 1, int(pos))
        frac = pos - idx

        _, x0, z0, b0 = table[idx]
        _, x1, z1, b1 = table[idx + 1]
        x = x0 + (x1 - x0) * frac
        z = z0 + (z1 - z0) * frac
        b = b0 + (b1 - b0) * frac

        center = FreeCAD.Vector(x, 0.0, z)
        t_vec = FreeCAD.Vector(-math.cos(b), 0.0, math.sin(b))
        u_vec = FreeCAD.Vector(math.sin(b), 0.0, math.cos(b))
        return center, t_vec, u_vec, b

    def _build_profile_cache(self, species):
        """
        各種類の解剖学ステーション (t, 横半幅 ry, 背側高さ z_up, 腹側深さ z_dn) を定義。
        s = sqrt(t) 空間で PCHIP 補間することで、吻端 (t=0) が自然に丸い放物面ドームになり、
        かつくちばしのくびれや顎の段差・胴体の波打ちが一切発生しない。
        """
        if species == 0:
            # 0: バンドウイルカ (段差のない滑らかな下顎ライン + くちばしから丸いメロンおでこへのS字立ち上がり)
            stations = [
                (0.000,  0.26,  0.24,  0.24),
                (0.015,  1.50,  1.15,  1.18),
                (0.045,  2.38,  1.78,  2.00),
                (0.082,  3.38,  2.52,  3.02),  # くちばし付け根（横幅・下顎は滑らかに増加継続）
                (0.125,  5.05,  5.80,  4.38),  # 丸いおでこ（メロン）が約36度の自然な傾斜で立ち上がる
                (0.175,  6.90,  8.72,  6.10),  # 目・口角後方
                (0.250,  8.70, 10.90,  8.20),  # 胸ビレ付け根
                (0.345,  9.55, 11.85,  9.40),  # 最大胴回り（スリムで流麗な体型）
                (0.460,  8.85, 11.25,  8.80),  # 背ビレ位置
                (0.580,  7.10,  9.55,  7.50),
                (0.700,  4.90,  7.35,  5.85),
                (0.810,  2.90,  5.35,  4.35),  # 左右に薄く上下に張った尾柄キール
                (0.900,  2.02,  3.45,  2.90),  # 尾ビレ前縁付け根
                (0.960,  1.42,  1.85,  1.65),
                (0.990,  0.90,  0.95,  0.90),
                (1.000,  0.42,  0.40,  0.40),  # 尾ビレV字ノッチ頂点
            ]
        elif species == 1:
            # 1: シャチ / オルカ風 (くちばし段差のない砲弾型丸ノーズ + 力強い流線型ボディ)
            stations = [
                (0.000,  0.30,  0.28,  0.28),
                (0.015,  2.05,  1.82,  1.62),
                (0.045,  3.90,  3.82,  3.12),
                (0.090,  6.10,  6.62,  5.08),
                (0.160,  8.40,  9.52,  7.32),
                (0.250, 10.10, 11.62,  9.30),
                (0.350, 10.80, 12.50, 10.30),
                (0.460,  9.95, 11.90,  9.60),
                (0.580,  8.00, 10.15,  8.10),
                (0.700,  5.50,  7.85,  6.30),
                (0.810,  3.25,  5.75,  4.65),
                (0.900,  2.20,  3.72,  3.12),
                (0.960,  1.52,  1.98,  1.75),
                (0.990,  0.95,  0.98,  0.92),
                (1.000,  0.46,  0.44,  0.44),
            ]
        else:
            # 2: ベルーガ / シロイルカ風 (愛らしい短い口元 + ぷっくり丸いメロンおでこ)
            stations = [
                (0.000,  0.28,  0.26,  0.26),
                (0.015,  1.80,  1.42,  1.38),
                (0.042,  3.10,  2.45,  2.42),
                (0.078,  5.20,  6.50,  3.85),
                (0.130,  7.30,  9.60,  5.62),
                (0.195,  8.50, 10.35,  7.32),
                (0.270,  9.60, 11.35,  8.90),
                (0.365, 10.20, 12.05,  9.80),
                (0.480,  9.40, 11.35,  9.10),
                (0.600,  7.40,  9.55,  7.60),
                (0.720,  5.00,  7.25,  5.80),
                (0.820,  2.95,  5.15,  4.20),
                (0.900,  2.02,  3.35,  2.85),
                (0.960,  1.42,  1.85,  1.65),
                (0.990,  0.90,  0.95,  0.90),
                (1.000,  0.42,  0.40,  0.40),
            ]

        ss = [math.sqrt(row[0]) for row in stations]
        rys = [row[1] for row in stations]
        zups = [row[2] for row in stations]
        zdns = [row[3] for row in stations]

        return {
            "ss": ss,
            "rys": rys,
            "zups": zups,
            "zdns": zdns,
            "d_ry": _pchip_slopes(ss, rys),
            "d_zup": _pchip_slopes(ss, zups),
            "d_zdn": _pchip_slopes(ss, zdns),
        }

    def _eval_body_radii(self, t, cache):
        s = math.sqrt(max(0.0, min(1.0, float(t))))
        ry = _pchip_eval(cache["ss"], cache["rys"], cache["d_ry"], s)
        z_up = _pchip_eval(cache["ss"], cache["zups"], cache["d_zup"], s)
        z_dn = _pchip_eval(cache["ss"], cache["zdns"], cache["d_zdn"], s)
        return max(0.24, ry), max(0.22, z_up), max(0.22, z_dn)

    def _build_body_loft(self, spine_table, cache):
        """
        チェビシェフ余弦間隔 t_k = sin^2(pi*k / 2N) で配置した滑らかな楕円断面から、
        波打ちゼロ・3面構成の超軽量NURBSロフト胴体を生成。
        """
        n_sec = 26
        n_ring = 16
        seam_rad = 2.15  # 約 123 deg (全ヒレ・目・底面と干渉しない左背側)

        spline_wires = []
        poly_wires = []

        for k_sec in range(n_sec + 1):
            t = math.sin(0.5 * math.pi * (k_sec / float(n_sec))) ** 2
            c_pt, _, u_vec, _ = self._eval_spine(spine_table, t)
            ry, z_up, z_dn = self._eval_body_radii(t, cache)

            # 上下非対称シルエットを中心シフト z_mid と楕円半径 b_avg で正確に表現
            z_mid = 0.5 * (z_up - z_dn)
            b_avg = 0.5 * (z_up + z_dn)

            ring_pts = []
            for k in range(n_ring):
                th = seam_rad + (2.0 * math.pi * k) / float(n_ring)
                y_loc = ry * math.cos(th)
                z_loc = z_mid + b_avg * math.sin(th)
                ring_pts.append(
                    FreeCAD.Vector(
                        c_pt.x + z_loc * u_vec.x,
                        y_loc,
                        c_pt.z + z_loc * u_vec.z,
                    )
                )

            poly_wires.append(Part.makePolygon(ring_pts + [ring_pts[0]]))
            try:
                bs = Part.BSplineCurve()
                bs.interpolate(ring_pts, PeriodicFlag=True)
                spline_wires.append(Part.Wire([bs.toShape()]))
            except Exception:
                pass

        if len(spline_wires) == n_sec + 1:
            try:
                solid = _ensure_positive_solid(
                    Part.makeLoft(spline_wires, True, False, False, 3)
                )
                if _is_single_valid_solid(solid):
                    return solid
            except Exception:
                pass

        return _ensure_positive_solid(Part.makeLoft(poly_wires, True, True))

    # ------------------------------------------------------------------
    # 流体力学的な 3D 翼断面（ハイドロフォイル）ロフトによる高速ヒレ生成
    # ------------------------------------------------------------------
    def _make_airfoil_wire_3d(
        self, le_pt, e_chord, e_thick, chord, h_half, camber=0.0, reverse_ring=False, n_pts=16
    ):
        """
        前縁 (le_pt) が滑らかに丸く、最大厚みが26%コード付近にあり、
        後縁へ薄く絞られて丸く閉じる C^inf 三角関数ハイドロフォイル断面ワイヤーを生成。
        """
        pts = []
        sgn_dir = -1.0 if reverse_ring else 1.0
        norm_k = 1.0 / 0.746  # 最大厚みがちょうど ±h_half になる正規化係数

        for k in range(n_pts):
            th = 0.35 + sgn_dir * (2.0 * math.pi * k) / float(n_pts)
            xi = 0.5 * (1.0 - math.cos(th))  # 0.0 (前縁) .. 1.0 (後縁)
            u_c = chord * xi
            thick = h_half * norm_k * math.sin(th) * (1.0 - 0.52 * xi - 0.18 * xi * xi)
            camb = camber * 4.0 * xi * (1.0 - xi)
            v_t = thick + camb

            pts.append(
                FreeCAD.Vector(
                    le_pt.x + u_c * e_chord.x + v_t * e_thick.x,
                    le_pt.y + u_c * e_chord.y + v_t * e_thick.y,
                    le_pt.z + u_c * e_chord.z + v_t * e_thick.z,
                )
            )
        return pts

    def _loft_airfoil_sections(self, section_pts_list):
        """各スパン位置の翼断面点列リストから滑らかな単一NURBSヒレソリッドを高速ロフト"""
        spline_ws = []
        poly_ws = []
        for pts in section_pts_list:
            poly_ws.append(Part.makePolygon(pts + [pts[0]]))
            try:
                bs = Part.BSplineCurve()
                bs.interpolate(pts, PeriodicFlag=True)
                spline_ws.append(Part.Wire([bs.toShape()]))
            except Exception:
                pass

        if len(spline_ws) == len(section_pts_list):
            try:
                solid = _ensure_positive_solid(
                    Part.makeLoft(spline_ws, True, False, False, 3)
                )
                if _is_single_valid_solid(solid):
                    return solid
            except Exception:
                pass

        return _ensure_positive_solid(Part.makeLoft(poly_ws, True, True))

    def _build_dorsal_fin(self, spine_table, cache, species):
        """前縁が丸く後縁が三日月状に反った翼断面ロフト背ビレ（根元は胴体内部へ完全埋設）"""
        td = 0.455
        c_pt, t_vec, u_vec, _ = self._eval_spine(spine_table, td)
        _, z_up, _ = self._eval_body_radii(td, cache)
        e_lat = FreeCAD.Vector(0.0, 1.0, 0.0)

        base_pt = FreeCAD.Vector(
            c_pt.x + z_up * u_vec.x,
            0.0,
            c_pt.z + z_up * u_vec.z,
        )

        # (背中表面からの高さ h, 前縁後方位置 u_le, コード長 chord, 最大半厚み h_half)
        if species == 2:
            # ベルーガ風: なだらかで流線型の背稜 (Dorsal ridge)
            specs = [
                (-4.2, -13.0, 26.0, 1.55),
                (-1.0, -12.0, 24.0, 1.35),
                ( 0.8, -10.2, 20.4, 1.02),
                ( 1.8,  -7.5, 15.2, 0.68),
                ( 2.3,  -4.2,  9.0, 0.36),
            ]
        elif species == 1:
            # シャチ風: 高く力強い大型背ビレ
            specs = [
                (-3.6, -11.2, 22.0, 2.25),
                ( 0.0,  -9.0, 18.2, 1.85),
                ( 5.5,  -4.8, 13.8, 1.38),
                (11.5,  -0.2, 10.2, 0.96),
                (16.2,   3.8,  6.8, 0.62),
                (18.6,   6.5,  4.0, 0.38),
                (19.6,   8.2,  1.9, 0.24),
            ]
        else:
            # バンドウイルカ: 後縁が優美にくびれた王道ファルケート背ビレ
            specs = [
                (-3.4, -10.5, 20.5, 1.90),
                ( 0.0,  -8.4, 16.8, 1.58),
                ( 3.8,  -4.2, 12.6, 1.18),
                ( 7.6,   0.8,  9.2, 0.84),
                (10.5,   5.2,  6.2, 0.56),
                (12.0,   7.8,  3.8, 0.38),
                (12.7,   9.6,  1.8, 0.24),
            ]

        sec_list = []
        for (h, u_le, chord, h_half) in specs:
            le_pt = FreeCAD.Vector(
                base_pt.x + h * u_vec.x + u_le * t_vec.x,
                0.0,
                base_pt.z + h * u_vec.z + u_le * t_vec.z,
            )
            sec_list.append(
                self._make_airfoil_wire_3d(le_pt, t_vec, e_lat, chord, h_half, camber=0.0)
            )

        return self._loft_airfoil_sections(sec_list)

    def _build_pectoral_flippers(self, spine_table, cache, species, pose):
        """後方へ優雅に反った翼断面ロフトの左右胸ビレ1対を生成"""
        tp = 0.255
        c_pt, t_vec, u_vec, _ = self._eval_spine(spine_table, tp)
        ry, z_up, z_dn = self._eval_body_radii(tp, cache)
        z_mid = 0.5 * (z_up - z_dn)
        b_avg = 0.5 * (z_up + z_dn)

        gamma = math.radians(22.0 if pose == 2 else 33.0)
        delta = math.radians(16.0)
        y_axis = FreeCAD.Vector(0.0, 1.0, 0.0)

        # 左胸ビレ (+Y側) のスパン軸・コード軸・厚み軸
        e_span_l = (
            y_axis * (math.cos(gamma) * math.cos(delta))
            - u_vec * math.sin(gamma)
            + t_vec * (math.cos(gamma) * math.sin(delta))
        )
        e_span_l.normalize()

        dot_ts = t_vec.dot(e_span_l)
        e_chord_l = FreeCAD.Vector(
            t_vec.x - dot_ts * e_span_l.x,
            t_vec.y - dot_ts * e_span_l.y,
            t_vec.z - dot_ts * e_span_l.z,
        )
        e_chord_l.normalize()
        e_thick_l = e_span_l.cross(e_chord_l)
        e_thick_l.normalize()

        orig_y = 0.50 * ry
        orig_z_loc = z_mid - 0.36 * b_avg
        orig_l = FreeCAD.Vector(
            c_pt.x + orig_z_loc * u_vec.x,
            orig_y,
            c_pt.z + orig_z_loc * u_vec.z,
        )

        # (スパン位置 w, 前縁後方スイープ u_le, コード長 chord, 半厚み h_half, 反り lift_v)
        if species == 1:
            # シャチ風: 丸みのある大きなパドル型胸ビレ
            specs = [
                (-2.4, -5.6, 12.2, 1.60,  0.00),
                ( 1.2, -5.4, 12.8, 1.42,  0.05),
                ( 5.8, -4.2, 12.6, 1.15,  0.18),
                (10.6, -1.8, 11.2, 0.85,  0.35),
                (14.8,  1.2,  8.6, 0.56,  0.52),
                (17.6,  4.0,  5.2, 0.36,  0.65),
                (19.0,  6.0,  2.2, 0.22,  0.72),
            ]
        elif species == 2:
            # ベルーガ風: やや丸く優しい胸ビレ
            specs = [
                (-2.4, -5.0, 10.8, 1.48,  0.00),
                ( 1.0, -4.6, 11.0, 1.30,  0.05),
                ( 5.0, -3.2, 10.4, 1.02,  0.16),
                ( 9.2, -0.8,  8.8, 0.74,  0.30),
                (12.8,  1.8,  6.4, 0.48,  0.44),
                (15.0,  3.8,  3.8, 0.32,  0.54),
                (16.0,  5.2,  1.8, 0.20,  0.58),
            ]
        else:
            # バンドウイルカ: 優美に後方へカーブする鎌状胸ビレ
            specs = [
                (-2.4, -5.4, 11.4, 1.50,  0.00),
                ( 1.2, -4.6, 11.0, 1.32,  0.06),
                ( 5.6, -2.4,  9.8, 1.04,  0.20),
                (10.2,  0.8,  8.0, 0.75,  0.38),
                (14.2,  4.4,  5.8, 0.50,  0.56),
                (17.0,  7.4,  3.5, 0.32,  0.70),
                (18.4,  9.4,  1.6, 0.20,  0.78),
            ]

        sec_l = []
        sec_r = []
        for (w, u_le, chord, h_half, lift_v) in specs:
            le_l = FreeCAD.Vector(
                orig_l.x + w * e_span_l.x + u_le * e_chord_l.x + lift_v * e_thick_l.x,
                orig_l.y + w * e_span_l.y + u_le * e_chord_l.y + lift_v * e_thick_l.y,
                orig_l.z + w * e_span_l.z + u_le * e_chord_l.z + lift_v * e_thick_l.z,
            )
            pts_l = self._make_airfoil_wire_3d(
                le_l, e_chord_l, e_thick_l, chord, h_half, camber=0.10 * h_half
            )
            # 右胸ビレは Y -> -Y 鏡像点列を逆順にして右手系法線を維持
            pts_r = [pts_l[0]] + list(reversed(pts_l[1:]))
            pts_r = [FreeCAD.Vector(p.x, -p.y, p.z) for p in pts_r]

            sec_l.append(pts_l)
            sec_r.append(pts_r)

        return [
            self._loft_airfoil_sections(sec_l),
            self._loft_airfoil_sections(sec_r),
        ]

    def _build_tail_flukes(self, spine_table, species, pose):
        """
        尾柄内部 (y = ±0.30mm) から左右へ優雅に広がる1対のハイドロフォイル尾ビレを生成。
        左右の尾ビレ同士は接触せず尾柄内部で結合され、後縁中央に自然なV字ノッチが形成される。
        """
        c_a, _, _, _ = self._eval_spine(spine_table, 0.89)
        c_b, _, _, _ = self._eval_spine(spine_table, 0.99)

        # 尾柄の割線ベクトルに揃えることで、どの反り角度でも根元全体が尾柄中心に完全一致する
        e_rear = FreeCAD.Vector(c_b.x - c_a.x, 0.0, c_b.z - c_a.z)
        e_rear.normalize()
        e_up = FreeCAD.Vector(-e_rear.z, 0.0, e_rear.x)
        e_up.normalize()

        orig = FreeCAD.Vector(0.5 * (c_a.x + c_b.x), 0.0, 0.5 * (c_a.z + c_b.z))

        w_scale = 0.92 if pose == 2 else (1.06 if species == 1 else (0.97 if species == 2 else 1.00))

        # (横位置 y, 前縁後方位置 u_le, コード長 chord, 半厚み h_half, 上反り z_lift)
        specs = [
            ( 0.30,           -5.0, 10.2, 1.15, 0.00),  # 尾柄内部に100%埋設されるルート断面
            ( 2.40 * w_scale, -4.1, 10.0, 1.00, 0.06),  # 尾柄側面から滑らかに出現
            ( 6.20 * w_scale, -1.4,  9.4, 0.82, 0.22),  # 中央V字ノッチから後縁が広がる
            (10.80 * w_scale,  2.8,  7.9, 0.64, 0.48),
            (14.80 * w_scale,  6.9,  5.7, 0.45, 0.76),
            (17.50 * w_scale, 10.2,  3.4, 0.30, 0.98),
            (18.90 * w_scale, 12.4,  1.6, 0.20, 1.10),  # 丸く薄い翼端
        ]

        sec_l = []
        sec_r = []
        for (y_pos, u_le, chord, h_half, z_lift) in specs:
            le_l = FreeCAD.Vector(
                orig.x + u_le * e_rear.x + z_lift * e_up.x,
                y_pos,
                orig.z + u_le * e_rear.z + z_lift * e_up.z,
            )
            pts_l = self._make_airfoil_wire_3d(
                le_l, e_rear, e_up, chord, h_half, camber=0.08 * h_half
            )
            pts_r = [pts_l[0]] + list(reversed(pts_l[1:]))
            pts_r = [FreeCAD.Vector(p.x, -p.y, p.z) for p in pts_r]

            sec_l.append(pts_l)
            sec_r.append(pts_r)

        return [
            self._loft_airfoil_sections(sec_l),
            self._loft_airfoil_sections(sec_r),
        ]

    def _build_eyes(self, spine_table, cache, species):
        """頭部の側面（口角の後方・メロンおでこの下）に浅く自然に馴染むアイレリーフを配置"""
        te = 0.172 if species == 0 else (0.135 if species == 1 else 0.122)
        c_pt, _, u_vec, _ = self._eval_spine(spine_table, te)
        ry, z_up, z_dn = self._eval_body_radii(te, cache)

        z_mid = 0.5 * (z_up - z_dn)
        b_avg = 0.5 * (z_up + z_dn)

        # おでこの上ではなく、口元ラインに近い側面やや下寄りに配置
        th_eye = math.radians(-8.0 if species != 1 else -3.0)
        y_surf = ry * math.cos(th_eye)
        z_loc = z_mid + b_avg * math.sin(th_eye)

        r_eye = 1.55
        protrude = 0.48  # 側面から約0.48mmだけ優しく浮き出る控えめなドーム

        eyes = []
        for sgn in (1.0, -1.0):
            sp = Part.makeSphere(r_eye)
            sp.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), -sgn * 90.0)
            y_c = sgn * max(0.6, y_surf - (r_eye - protrude))
            sp.translate(
                FreeCAD.Vector(c_pt.x + z_loc * u_vec.x, y_c, c_pt.z + z_loc * u_vec.z)
            )
            eyes.append(_ensure_positive_solid(sp))
        return eyes

    # ------------------------------------------------------------------
    # ポーズ別台座（波しぶき台座 / 波紋リングトレイ）
    # ------------------------------------------------------------------
    def _build_ripple_disc_revolve(self, cx, r_outer, h_edge, dish_mode=False):
        n_prof = 28
        pts = [
            FreeCAD.Vector(cx, 0.0, 0.0),
            FreeCAD.Vector(cx + r_outer * 0.92, 0.0, 0.0),
            FreeCAD.Vector(cx + r_outer, 0.0, h_edge * 0.42),
            FreeCAD.Vector(cx + r_outer * 0.96, 0.0, h_edge),
        ]

        for i in range(n_prof + 1):
            u = 1.0 - (i / float(n_prof))
            r = r_outer * 0.90 * u
            if dish_mode:
                mount = 4.3 * math.exp(-((u / 0.36) ** 2))
                rim_blend = (h_edge - 3.2) * (max(0.0, (u - 0.68) / 0.22) ** 1.8)
                ripple = 0.25 * math.cos(3.0 * math.pi * u) * (1.0 - u)
                z = 3.2 + mount + rim_blend + ripple
            else:
                dome = 1.8 * (1.0 - u * u)
                ripple = 0.65 * math.cos(4.0 * math.pi * u) * (0.35 + 0.65 * (1.0 - u))
                z = h_edge * 0.76 + dome + ripple
            pts.append(FreeCAD.Vector(cx + r, 0.0, max(2.2, z)))

        pts.append(pts[0])
        face = Part.Face(Part.makePolygon(pts))
        disc = _ensure_positive_solid(
            face.revolve(FreeCAD.Vector(cx, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)
        )
        disc.rotate(FreeCAD.Vector(cx, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 47.0)
        return disc

    def _build_jump_wave_base(self, dolphin_shape, spine_table, cache, dz_shift):
        """ジャンプポーズ用: 水面の波紋ベース＋後ろ腹から尾柄を下から支える流線型の波しぶき"""
        bb = dolphin_shape.BoundBox
        x_mid = 0.5 * (bb.XMin + bb.XMax)
        x_base = max(bb.XMin + 22.0, x_mid - 7.0)
        r_base = max(26.5, (x_base - bb.XMin) + 5.0)

        disc = self._build_ripple_disc_revolve(x_base, r_base, h_edge=7.2, dish_mode=False)

        c88, _, _, _ = self._eval_spine(spine_table, 0.88)
        c82, _, u82, _ = self._eval_spine(spine_table, 0.82)
        c75, _, u75, _ = self._eval_spine(spine_table, 0.75)
        c68, _, _, _ = self._eval_spine(spine_table, 0.68)

        _, _, zdn82 = self._eval_body_radii(0.82, cache)
        _, _, zdn75 = self._eval_body_radii(0.75, cache)

        z2 = max(10.2, c82.z + dz_shift - 0.35 * zdn82 * u82.z)
        z3 = max(z2 + 3.4, c75.z + dz_shift - 0.20 * zdn75 * u75.z)
        z4 = max(z3 + 3.4, c68.z + dz_shift)

        crest_levels = [
            (min(x_base - 2.0, c88.x + 5.0), 2.0, 13.5, 9.5),
            (c88.x + 1.5,                    8.2,  9.8, 6.6),
            (c82.x - 0.35 * zdn82 * u82.x,   z2,   6.8, 3.8),
            (c75.x - 0.20 * zdn75 * u75.x,   z3,   5.0, 3.0),
            (c68.x,                          z4,   2.5, 1.8),
        ]

        n_ring = 14
        spline_ws = []
        poly_ws = []
        for (cx, cz, rx, ry) in crest_levels:
            pts = []
            for k in range(n_ring):
                ang = 0.65 + (2.0 * math.pi * k) / float(n_ring)
                pts.append(FreeCAD.Vector(cx + rx * math.cos(ang), ry * math.sin(ang), cz))
            poly_ws.append(Part.makePolygon(pts + [pts[0]]))
            try:
                bs = Part.BSplineCurve()
                bs.interpolate(pts, PeriodicFlag=True)
                spline_ws.append(Part.Wire([bs.toShape()]))
            except Exception:
                pass

        crest = None
        if len(spline_ws) == len(crest_levels):
            try:
                cand = _ensure_positive_solid(Part.makeLoft(spline_ws, True, False, False, 3))
                if _is_single_valid_solid(cand):
                    crest = cand
            except Exception:
                crest = None
        if crest is None:
            crest = _ensure_positive_solid(Part.makeLoft(poly_ws, True, True))

        return [disc, crest]

    def create_dolphin(self, vals, lang="日本語"):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("DolphinDesign")
        doc.openTransaction("CreateDolphin")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("イルカ（ドルフィン）の作成", lang),
                    initial_text=translate_text("海獣プロファイルと姿勢曲線を計算中...", lang),
                )

                target_size = max(25.0, float(vals["size"]))
                pose = vals["pose"]
                species = vals["species"]
                arch_k = vals["arch_pct"] / 100.0
                with_eyes = vals["with_eyes"]
                flat_base = vals["flat_base"]

                spine_table = self._build_spine_table(pose, arch_k)
                profile_cache = self._build_profile_cache(species)

                bar.update(22, translate_text("滑らかな流線型ロフト胴体を生成中...", lang))
                body_solid = self._build_body_loft(spine_table, profile_cache)

                bar.update(45, translate_text("3D翼断面ロフトで背ビレ・胸ビレ・尾ビレを成形中...", lang))
                dorsal_fin = self._build_dorsal_fin(spine_table, profile_cache, species)
                pec_fins = self._build_pectoral_flippers(spine_table, profile_cache, species, pose)
                tail_flukes = self._build_tail_flukes(spine_table, species, pose)

                dolphin_parts = [body_solid, dorsal_fin] + pec_fins + tail_flukes
                if with_eyes:
                    dolphin_parts.extend(self._build_eyes(spine_table, profile_cache, species))

                bar.update(66, translate_text("胴体と全ヒレを単一ソリッドへ統合中...", lang))
                dolphin_shape = _fuse_solids_verified(dolphin_parts)

                if pose == 1:
                    bar.update(78, translate_text("波しぶき台座を生成・結合中...", lang))
                    dz = 3.6 - dolphin_shape.BoundBox.ZMin
                    dolphin_shape.translate(FreeCAD.Vector(0.0, 0.0, dz))
                    wave_parts = self._build_jump_wave_base(
                        dolphin_shape, spine_table, profile_cache, dz
                    )
                    dolphin_shape = _fuse_solids_verified([dolphin_shape] + wave_parts)

                elif pose == 2:
                    bar.update(78, translate_text("波紋リングトレイ台座を生成・結合中...", lang))
                    dz = 3.2 - dolphin_shape.BoundBox.ZMin
                    dolphin_shape.translate(FreeCAD.Vector(0.0, 0.0, dz))
                    c_belly, _, _, _ = self._eval_spine(spine_table, 0.34)
                    bb_d = dolphin_shape.BoundBox
                    cx_tray = 0.55 * c_belly.x + 0.45 * (0.5 * (bb_d.XMin + bb_d.XMax))
                    tray_disc = self._build_ripple_disc_revolve(
                        cx_tray, r_outer=29.0, h_edge=7.2, dish_mode=True
                    )
                    dolphin_shape = _fuse_solids_verified([tray_disc, dolphin_shape])

                elif flat_base:
                    bar.update(80, translate_text("お腹の底面を安定設置用にフラット調整中...", lang))
                    bb0 = dolphin_shape.BoundBox
                    cut_d = 1.4
                    w_cut = max(bb0.XLength, bb0.YLength) + 40.0
                    h_cut = cut_d + 15.0
                    c_box = Part.makeBox(
                        w_cut,
                        w_cut,
                        h_cut,
                        FreeCAD.Vector(bb0.XMin - 20.0, bb0.YMin - 20.0, bb0.ZMin + cut_d - h_cut),
                    )
                    cand = _ensure_positive_solid(dolphin_shape.cut(c_box))
                    if _is_valid_solid(cand) and _bb_within(cand.BoundBox, bb0):
                        dolphin_shape = cand

                bar.update(92, translate_text("指定サイズへスケーリング・配置中...", lang))
                bb = dolphin_shape.BoundBox
                cur_max = max(bb.XLength, bb.YLength, bb.ZLength)
                if cur_max > 1e-6:
                    sc = target_size / cur_max
                    if abs(sc - 1.0) > 1e-4:
                        try:
                            scaled = dolphin_shape.copy()
                            scaled.scale(sc)
                            dolphin_shape = scaled
                        except Exception:
                            mat = FreeCAD.Matrix()
                            mat.scale(sc, sc, sc)
                            dolphin_shape = dolphin_shape.transformGeometry(mat)

                bb2 = dolphin_shape.BoundBox
                dolphin_shape.translate(
                    FreeCAD.Vector(
                        -0.5 * (bb2.XMin + bb2.XMax),
                        -0.5 * (bb2.YMin + bb2.YMax),
                        -bb2.ZMin,
                    )
                )

                species_tags = ["Bottlenose", "Orca", "Beluga"]
                pose_tags = ["Swim", "Jump", "RingStand"]
                default_cols = [
                    (0.28, 0.62, 0.88),  # バンドウイルカ: ドルフィンブルー
                    (0.18, 0.20, 0.24),  # シャチ風: オルカチャコール
                    (0.94, 0.96, 0.98),  # ベルーガ風: パールホワイト
                ]
                manual_cols = {
                    1: (0.28, 0.62, 0.88),  # ドルフィンブルー
                    2: (0.20, 0.76, 0.86),  # オーシャンシアン
                    3: (0.18, 0.20, 0.24),  # オルカチャコール
                    4: (0.94, 0.96, 0.98),  # ベルーガパール
                    5: (0.94, 0.64, 0.72),  # コーラルピンク
                }
                col = manual_cols.get(vals["color_idx"], default_cols[species % 3])
                obj_name = (
                    f"Dolphin_{species_tags[species % 3]}_"
                    f"{pose_tags[pose % 3]}_{int(round(target_size))}mm"
                )

                obj = doc.addObject("Part::Feature", obj_name)
                obj.Shape = dolphin_shape

                vo = getattr(obj, "ViewObject", None)
                if vo is not None:
                    vo.ShapeColor = col
                    vo.DisplayMode = "Shaded"
                    try:
                        vo.Deviation = 0.06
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
            FreeCAD.Console.PrintError(f"MakeDolphin error: {e}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create dolphin:\n{e}"
                if lang == "English"
                else f"イルカの生成中にエラーが発生しました:\n{e}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass

    def Activated(self):
        lang = get_language()
        dlg = DolphinDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()
        self.create_dolphin(vals, lang=lang)


FreeCADGui.addCommand("Ring_MakeDolphin", Tool_MakeDolphin())
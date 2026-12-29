# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/MakeBamboo.py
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


def _is_valid_solid(shape):
    if shape is None or shape.isNull():
        return False
    solids = getattr(shape, "Solids", None) or []
    return len(solids) > 0 and sum(max(0.0, abs(s.Volume)) for s in solids) > 1e-4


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


def _safe_remove_splitter(shape):
    try:
        cleaned = shape.removeSplitter()
        if _is_valid_solid(cleaned):
            return cleaned
    except Exception:
        pass
    return shape


def _bb_encloses(cand_bb, target_bb, tol=0.35):
    """統合後のバウンディングボックスが対象パーツを欠落なく包含しているか検証"""
    return (
        cand_bb.XMin <= target_bb.XMin + tol
        and cand_bb.XMax >= target_bb.XMax - tol
        and cand_bb.YMin <= target_bb.YMin + tol
        and cand_bb.YMax >= target_bb.YMax - tol
        and cand_bb.ZMin <= target_bb.ZMin + tol
        and cand_bb.ZMax >= target_bb.ZMax - tol
    )


def _fuse_solids_verified(parts):
    """
    バウンディングボックス包含検証＋体積非減少チェック付きの安全なソリッド統合。
    OpenCASCADE の multiFuse で一部パーツが欠落した場合も確実に検知して順次結合へ切り替える。
    """
    valid = [_ensure_positive_solid(p) for p in parts if _is_valid_solid(p)]
    if not valid:
        raise RuntimeError(translate_text("有効なソリッドパーツを生成できませんでした。", get_language()))
    if len(valid) == 1:
        return valid[0]

    union_bb = FreeCAD.BoundBox()
    for p in valid:
        union_bb.add(p.BoundBox)
    max_single_vol = max(p.Volume for p in valid)

    # 1. 一括 multiFuse を試行し、単一ソリッドかつ全領域を包含しているか厳密検証
    base = valid[0]
    rest = valid[1:]
    for tol in (0.0, 1e-3, 1e-2):
        try:
            cand = base.multiFuse(rest, tol) if tol > 0.0 else base.multiFuse(rest)
            cand = _ensure_positive_solid(cand)
            if (
                _is_valid_solid(cand)
                and len(cand.Solids) == 1
                and cand.Volume >= max_single_vol * 0.98
                and _bb_encloses(cand.BoundBox, union_bb)
            ):
                return _safe_remove_splitter(cand)
        except Exception:
            continue

    # 2. フォールバック: 1パーツずつ包含＆体積検証しながら確実に順次結合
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
                        _is_valid_solid(cand)
                        and len(cand.Solids) == 1
                        and cand.Volume >= min_step_vol
                        and _bb_encloses(cand.BoundBox, step_bb)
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
    return _safe_remove_splitter(acc)


class BambooDialog(TranslatedDialog):
    """竹・バンブー＆門松 設計ダイアログ"""
    def __init__(self, parent=None):
        super(BambooDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("3D Bamboo & Kadomatsu Generator" if is_en else "竹（バンブー）の作成")
        self.resize(450, 410)

        layout = QtWidgets.QFormLayout(self)

        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(30.0, 260.0)
        self.spin_size.setSingleStep(10.0)
        self.spin_size.setDecimals(1)
        self.spin_size.setValue(110.0)
        self.spin_size.setSuffix(" mm")

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "一輪挿し・ペン立て (単管・中空容器)",
            "三本組みペン立て (大小3本の中空竹束)",
            "半割り竹トレイ (横置き・筆置き / カトラリー置き)",
            "門松風・お正月飾り (三本斜め竹＋竹垣鉢)",
            "中実バンブー (単管・中まで詰まったソリッド)"
        ])

        self.spin_fatness = QtWidgets.QDoubleSpinBox()
        self.spin_fatness.setRange(18.0, 60.0)
        self.spin_fatness.setSingleStep(2.0)
        self.spin_fatness.setDecimals(0)
        self.spin_fatness.setValue(32.0)
        self.spin_fatness.setSuffix(" %")

        self.spin_nodes = QtWidgets.QSpinBox()
        self.spin_nodes.setRange(1, 7)
        self.spin_nodes.setValue(3)
        self.spin_nodes.setSuffix(" 節" if not is_en else " nodes")

        self.spin_cut_deg = QtWidgets.QDoubleSpinBox()
        self.spin_cut_deg.setRange(0.0, 55.0)
        self.spin_cut_deg.setSingleStep(5.0)
        self.spin_cut_deg.setDecimals(0)
        self.spin_cut_deg.setValue(28.0)
        self.spin_cut_deg.setSuffix(" °")

        self.chk_base = QtWidgets.QCheckBox(
            "Add decorative ring base at the bottom"
            if is_en
            else "根元に安定用の和風台座リングを付ける (単管/ペン立て用)"
        )
        self.chk_base.setChecked(True)

        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems([
            "若竹グリーン (爽やかな青竹色)",
            "孟宗ディープグリーン (深緑)",
            "晒し竹ベージュ (和モダン白竹風)",
            "煤竹ブラウン (アンティーク茶竹)",
            "黄金竹イエロー"
        ])

        self.combo_style.currentIndexChanged.connect(self._on_style_changed)
        self._on_style_changed(0)

        layout.addRow(
            "<b>Overall Height / Length:</b>" if is_en else "<b>全体の大きさ (全高 / 長さ):</b>",
            self.spin_size
        )
        layout.addRow(
            "<b>Bamboo Style:</b>" if is_en else "<b>竹のスタイル:</b>",
            self.combo_style
        )
        layout.addRow(
            "<b>Diameter Ratio:</b>" if is_en else "<b>太さバランス (外径比):</b>",
            self.spin_fatness
        )
        layout.addRow(
            "<b>Number of Nodes:</b>" if is_en else "<b>節（ふし）の数:</b>",
            self.spin_nodes
        )
        layout.addRow(
            "<b>Top Diagonal Cut:</b>" if is_en else "<b>上端の斜め切り角度:</b>",
            self.spin_cut_deg
        )
        layout.addRow("", self.chk_base)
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

    def _on_style_changed(self, idx):
        # 2: 半割り竹トレイ, 3: 門松風（専用竹垣鉢付き）
        self.spin_cut_deg.setEnabled(idx != 2)
        self.chk_base.setEnabled(idx in (0, 1, 4))
        if idx == 3 and self.spin_cut_deg.value() < 32.0:
            # 門松風では見栄えの良い「そぎ切り」角度を初期推奨値にセット
            self.spin_cut_deg.setValue(38.0)

    def get_values(self):
        return {
            "size": float(self.spin_size.value()),
            "style": int(self.combo_style.currentIndex()),
            "fatness": float(self.spin_fatness.value()),
            "n_nodes": int(self.spin_nodes.value()),
            "cut_deg": float(self.spin_cut_deg.value()),
            "with_base": bool(self.chk_base.isChecked()),
            "color_idx": int(self.combo_color.currentIndex()),
        }


class Tool_MakeBamboo:
    def GetResources(self):
        icon_path = resolve_icon_path(
            __file__, "bamboo.png", "bamboo.jpg", fallback="cactus.png"
        )
        return {
            "Pixmap": icon_path,
            "MenuText": "竹（バンブー）の作成",
            "ToolTip": "竹筒ペン立て・三本組み・半割り竹トレイ・門松風オブジェを生成します",
        }

    def _compute_node_positions(self, z_low, z_high, n_nodes):
        """指定された高さ区間 [z_low, z_high] にバランス良く節のZ座標を配置"""
        if n_nodes <= 0 or z_high <= z_low + 2.0:
            return []
        if n_nodes == 1:
            return [0.5 * (z_low + z_high)]

        nodes = []
        for k in range(n_nodes):
            f = (k / float(n_nodes - 1)) ** 1.06
            nodes.append(z_low + (z_high - z_low) * f)
        return nodes

    def _eval_bamboo_outer_r(self, z, h_ref, r_base, node_zs, taper=True):
        """竹特有の二段節（主隆起＋副隆起）と節間の緩やかな締まりを持つ外半径を計算"""
        t = max(0.0, min(1.2, z / max(1.0, h_ref)))
        r = r_base * (1.03 - 0.06 * t) if taper else r_base

        if len(node_zs) >= 2:
            for idx in range(len(node_zs) - 1):
                za, zb = node_zs[idx], node_zs[idx + 1]
                if za <= z <= zb and (zb - za) > 1e-3:
                    u = (z - za) / (zb - za)
                    r -= r_base * 0.020 * math.sin(math.pi * u)
                    break

        sig1 = max(0.95, r_base * 0.075)
        sig2 = max(0.80, r_base * 0.058)
        amp1 = max(0.60, r_base * 0.080)
        amp2 = max(0.28, r_base * 0.036)

        bump = 0.0
        for zn in node_zs:
            d = z - zn
            if abs(d) < sig1 * 4.8:
                bump += amp1 * math.exp(-((d / sig1) ** 2))
                d2 = d - sig1 * 1.35
                bump += amp2 * math.exp(-((d2 / sig2) ** 2))

        return max(1.5, r + bump)

    def _build_solid_culm(self, z_min, z_max, h_ref, r_base, node_zs, taper=True, seam_deg=0.0):
        """
        1本の滑らかなB-スプライン側面を持つ中実の竹筒ソリッドを回転生成。
        seam_deg でシーム位置を分散させることでブーリアン演算の安定性を高める。
        """
        span = z_max - z_min
        n_steps = max(48, min(96, int(span / 1.3) + len(node_zs) * 10))
        outer_pts = []
        for i in range(n_steps + 1):
            z = z_min + span * (i / float(n_steps))
            r = self._eval_bamboo_outer_r(z, h_ref, r_base, node_zs, taper=taper)
            outer_pts.append(FreeCAD.Vector(r, 0.0, z))

        solid = None
        try:
            bs = Part.BSplineCurve()
            bs.interpolate(outer_pts)
            e_bot = Part.makeLine(FreeCAD.Vector(0.0, 0.0, z_min), outer_pts[0])
            e_out = bs.toShape()
            e_top = Part.makeLine(outer_pts[-1], FreeCAD.Vector(0.0, 0.0, z_max))
            e_axs = Part.makeLine(FreeCAD.Vector(0.0, 0.0, z_max), FreeCAD.Vector(0.0, 0.0, z_min))
            face = Part.Face(Part.Wire([e_bot, e_out, e_top, e_axs]))
            cand = _ensure_positive_solid(
                face.revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)
            )
            if _is_valid_solid(cand):
                solid = cand
        except Exception:
            solid = None

        if solid is None:
            poly = [FreeCAD.Vector(0.0, 0.0, z_min)] + outer_pts + [
                FreeCAD.Vector(0.0, 0.0, z_max),
                FreeCAD.Vector(0.0, 0.0, z_min),
            ]
            face = Part.Face(Part.makePolygon(poly))
            solid = _ensure_positive_solid(
                face.revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)
            )

        if abs(seam_deg) > 1e-3:
            solid.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), seam_deg)
        return solid

    def _cut_top_diagonal_local(self, culm_shape, h_top, r_top_here, cut_deg, min_front_z):
        """
        原点 (0,0) 上の竹筒の上端を +X（正面）側が低くなるように斜めカットし、
        (カット後ソリッド, 実効角度deg, 正面下唇のZ高さ) を返す。
        """
        if cut_deg <= 0.2:
            w = r_top_here * 8.0 + 40.0
            box = Part.makeBox(w, w, h_top + 40.0, FreeCAD.Vector(-0.5 * w, -0.5 * w, h_top))
            return _ensure_positive_solid(culm_shape.cut(box)), 0.0, h_top

        max_drop = max(3.0, h_top - min_front_z)
        tan_req = math.tan(math.radians(cut_deg))
        tan_max = max_drop / max(2.0, 2.12 * r_top_here)
        eff_tan = min(tan_req, tan_max)
        eff_deg = math.degrees(math.atan(eff_tan))

        w = r_top_here * 10.0 + 60.0
        h_box = h_top * 2.5 + 80.0
        cutter = Part.makeBox(w, w, h_box, FreeCAD.Vector(-0.5 * w, -0.5 * w, 0.0))
        cutter.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0), eff_deg)
        cutter.translate(FreeCAD.Vector(-r_top_here, 0.0, h_top))

        z_front_lip = h_top - 2.0 * r_top_here * eff_tan
        return _ensure_positive_solid(culm_shape.cut(cutter)), eff_deg, z_front_lip

    def _build_ring_base(self, r_inner_fit, base_h, seam_deg=31.0):
        """単管・三本組みペン立て用の段付き和風リング台座"""
        r_top = r_inner_fit * 1.10
        r_band = r_inner_fit * 1.15
        r_bot = r_inner_fit * 1.20

        pts = [
            FreeCAD.Vector(0.0,          0.0, 0.0),
            FreeCAD.Vector(r_bot,        0.0, 0.0),
            FreeCAD.Vector(r_bot,        0.0, base_h * 0.25),
            FreeCAD.Vector(r_top,        0.0, base_h * 0.72),
            FreeCAD.Vector(r_band,       0.0, base_h * 0.80),
            FreeCAD.Vector(r_band,       0.0, base_h * 0.94),
            FreeCAD.Vector(r_top * 0.96, 0.0, base_h),
            FreeCAD.Vector(0.0,          0.0, base_h),
            FreeCAD.Vector(0.0,          0.0, 0.0),
        ]
        face = Part.Face(Part.makePolygon(pts))
        base = _ensure_positive_solid(
            face.revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)
        )
        base.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), seam_deg)
        return base

    def _slice_below_z0(self, shape):
        bb = shape.BoundBox
        if bb.ZMin >= -1e-5:
            return shape
        w = max(bb.XLength, bb.YLength) + 60.0
        h_cut = abs(bb.ZMin) + 20.0
        box = Part.makeBox(
            w, w, h_cut,
            FreeCAD.Vector(bb.XMin - 30.0, bb.YMin - 30.0, -h_cut),
        )
        res = _ensure_positive_solid(shape.cut(box))
        return _safe_remove_splitter(res) if _is_valid_solid(res) else shape

    # ------------------------------------------------------------------
    # スタイル 0 & 4: 単管（中空ペン立て / 中実バンブー）
    # ------------------------------------------------------------------
    def _build_single_upright(self, h_ref, r_base, n_nodes, cut_deg, hollow, with_base):
        nodes = self._compute_node_positions(h_ref * 0.18, h_ref * 0.82, n_nodes)
        z_start = 1.5 if with_base else 0.0
        culm = self._build_solid_culm(
            z_start, h_ref + 5.0, h_ref, r_base, nodes, taper=True, seam_deg=137.0
        )

        r_top_here = self._eval_bamboo_outer_r(h_ref, h_ref, r_base, nodes, taper=True)
        culm, _, _ = self._cut_top_diagonal_local(
            culm, h_ref, r_top_here, cut_deg, min_front_z=h_ref * 0.28
        )

        if with_base:
            base_ring = self._build_ring_base(r_base * 1.03, base_h=max(8.0, h_ref * 0.13))
            culm = _fuse_solids_verified([base_ring, culm])

        if hollow:
            wall_t = max(2.2, r_base * 0.22)
            bot_t = max(3.5, h_ref * 0.06)
            r_in = max(2.0, r_base * 0.96 - wall_t)
            hole = Part.makeCylinder(
                r_in,
                h_ref + 30.0,
                FreeCAD.Vector(0.0, 0.0, bot_t),
                FreeCAD.Vector(0.0, 0.0, 1.0),
            )
            hole.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 73.0)
            culm = _ensure_positive_solid(culm.cut(hole))

        return _safe_remove_splitter(culm)

    # ------------------------------------------------------------------
    # スタイル 1: 三本組みペン立て（大小3本すべて中空の竹クラスター）
    # ------------------------------------------------------------------
    def _build_triple_holder(self, h_ref, r_single, n_nodes, cut_deg, with_base):
        r_b = max(6.5, r_single * 0.70)
        wall_t = max(2.0, r_b * 0.24)
        r_in = max(2.2, r_b - wall_t)
        bot_t = max(3.8, h_ref * 0.06)

        # 3本の外周節リング同士が干渉せず独立した丸竹シルエットを保ち、中央コアで強固に結ぶ配置
        side_s = 2.18 * r_b
        rt3 = math.sqrt(3.0)
        r_tri = side_s / rt3

        specs = [
            (-r_tri,       0.0,          1.00, 0,  131.0),  # 親竹（奥）
            ( 0.5 * r_tri,  0.5 * side_s, 0.80, 0,  251.0),  # 中竹（左前）
            ( 0.5 * r_tri, -0.5 * side_s, 0.65, -1,  19.0),  # 小竹（右前）
        ]

        parts = []
        base_h = max(9.5, h_ref * 0.14) if with_base else 0.0

        if with_base:
            base_ring = self._build_ring_base(r_tri + r_b * 1.02, base_h=base_h, seam_deg=47.0)
            # 台座側にあらかじめ竹肉厚の中間半径で逃げ穴を開けておくことで共円筒面ゼロで中空貫通させる
            r_clear = r_in + 0.45 * wall_t
            for idx, (cx, cy, _, _, _) in enumerate(specs):
                p_hole = Part.makeCylinder(
                    r_clear,
                    base_h + 10.0,
                    FreeCAD.Vector(cx, cy, bot_t),
                    FreeCAD.Vector(0.0, 0.0, 1.0),
                )
                base_ring = _ensure_positive_solid(base_ring.cut(p_hole))
            parts.append(base_ring)

        # 3本の中央の影で3本の肉厚内部だけを確実に連結するコア柱（内穴には一切出ない安全半径）
        r_core = 0.39 * r_b
        z_core_bot = 1.5 if with_base else 0.0
        core_spine = Part.makeCylinder(
            r_core,
            h_ref * 0.48 - z_core_bot,
            FreeCAD.Vector(0.0, 0.0, z_core_bot),
            FreeCAD.Vector(0.0, 0.0, 1.0),
        )
        core_spine.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 83.0)
        parts.append(core_spine)

        for idx, (cx, cy, h_ratio, n_off, seam_deg) in enumerate(specs):
            hi = h_ref * h_ratio
            ni = max(1, n_nodes + n_off)
            z_low_n = max(base_h + 5.0, hi * 0.20)
            z_high_n = hi * 0.78
            nodes_i = self._compute_node_positions(z_low_n, z_high_n, ni)

            z_bot_i = (1.2 + 0.4 * idx) if with_base else 0.0
            c_solid = self._build_solid_culm(
                z_bot_i, hi + 5.0, hi, r_b, nodes_i, taper=False, seam_deg=seam_deg
            )
            r_top_i = self._eval_bamboo_outer_r(hi, hi, r_b, nodes_i, taper=False)
            c_solid, _, _ = self._cut_top_diagonal_local(
                c_solid, hi, r_top_i, cut_deg, min_front_z=max(base_h + 8.0, hi * 0.30)
            )

            # 単体の状態でクリーンに中空化してから所定位置へ配置
            bore = Part.makeCylinder(
                r_in,
                hi + 25.0,
                FreeCAD.Vector(0.0, 0.0, bot_t),
                FreeCAD.Vector(0.0, 0.0, 1.0),
            )
            bore.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), seam_deg + 61.0)
            c_solid = _ensure_positive_solid(c_solid.cut(bore))
            c_solid.translate(FreeCAD.Vector(cx, cy, 0.0))
            parts.append(c_solid)

        return _fuse_solids_verified(parts)

    # ------------------------------------------------------------------
    # スタイル 2: 半割り竹トレイ（横置き筆置き・カトラリーレスト）
    # ------------------------------------------------------------------
    def _build_half_bamboo_tray(self, length_ref, r_base, n_nodes):
        r_tray = max(10.0, r_base * 0.92)
        wall_t = max(2.4, r_tray * 0.22)

        n_total_nodes = max(2, n_nodes + 1)
        z_a = length_ref * 0.065
        z_b = length_ref * 0.935
        node_zs = [
            z_a + (z_b - z_a) * (k / float(n_total_nodes - 1))
            for k in range(n_total_nodes)
        ]

        outer = self._build_solid_culm(
            0.0, length_ref, length_ref, r_tray, node_zs, taper=False, seam_deg=45.0
        )

        z_in_start = z_a + wall_t * 0.55
        z_in_end = z_b - wall_t * 0.55
        r_in_base = max(3.0, r_tray - wall_t)
        inner_nodes = node_zs[1:-1]

        n_in = max(48, len(node_zs) * 20)
        in_pts = [FreeCAD.Vector(0.0, 0.0, z_in_start)]
        sig_in = max(1.2, r_tray * 0.09)
        rib_h = min(wall_t * 0.55, max(1.0, r_tray * 0.10))

        for i in range(n_in + 1):
            f = i / float(n_in)
            z = z_in_start + (z_in_end - z_in_start) * f
            edge_dist = min(z - z_in_start, z_in_end - z)
            corner_scale = min(1.0, (max(0.0, edge_dist) / max(1.5, wall_t * 1.3)) ** 0.55)

            rib_dip = 0.0
            for zn in inner_nodes:
                d = z - zn
                if abs(d) < sig_in * 4.0:
                    rib_dip += rib_h * math.exp(-((d / sig_in) ** 2))

            r_here = max(0.5, (r_in_base - rib_dip) * corner_scale)
            in_pts.append(FreeCAD.Vector(r_here, 0.0, z))

        in_pts.append(FreeCAD.Vector(0.0, 0.0, z_in_end))
        in_pts.append(in_pts[0])

        in_face = Part.Face(Part.makePolygon(in_pts))
        cavity = _ensure_positive_solid(
            in_face.revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)
        )
        cavity.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 135.0)

        tube = _ensure_positive_solid(outer.cut(cavity))
        tube.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0), 90.0)

        bb = tube.BoundBox
        w_x = bb.XLength + 40.0
        w_y = bb.YLength + 40.0
        top_cut = Part.makeBox(
            w_x, w_y, bb.ZMax + 30.0,
            FreeCAD.Vector(bb.XMin - 20.0, bb.YMin - 20.0, 0.0),
        )
        tray = _ensure_positive_solid(tube.cut(top_cut))

        bb2 = tray.BoundBox
        flat_d = min(2.0, wall_t * 0.36)
        bot_cut = Part.makeBox(
            w_x, w_y, flat_d + 15.0,
            FreeCAD.Vector(bb2.XMin - 20.0, bb2.YMin - 20.0, bb2.ZMin + flat_d - (flat_d + 15.0)),
        )
        tray = _ensure_positive_solid(tray.cut(bot_cut))
        return _safe_remove_splitter(tray)

    # ------------------------------------------------------------------
    # スタイル 3 (４つめの選択肢): 門松風・お正月飾り（竹垣鉢＋締め縄＋松盛り＋笑い口三本竹）
    # ------------------------------------------------------------------
    def _build_kadomatsu_pot_and_ropes(self, pot_h, r_pot_bot, r_pot_top):
        """外周に20本の割竹（矢来・竹垣）モールドを備えた鉢と、上下2段の三重締め縄リングを生成"""
        n_slats = 20
        n_pts = n_slats * 6
        slat_amp = max(0.85, r_pot_top * 0.046)

        levels = [
            (0.0,          r_pot_bot,                                    slat_amp),
            (pot_h * 0.48, r_pot_bot + (r_pot_top - r_pot_bot) * 0.48,   slat_amp),
            (pot_h * 0.91, r_pot_bot + (r_pot_top - r_pot_bot) * 0.91,   slat_amp),
            (pot_h,        r_pot_top - slat_amp * 0.55,                  slat_amp * 0.32),
        ]

        wires = []
        for (z_lv, r_lv, amp_lv) in levels:
            ring = []
            for k in range(n_pts):
                ang = (2.0 * math.pi * k) / float(n_pts)
                wave = (0.5 + 0.5 * math.cos(n_slats * ang)) ** 0.72
                rad = r_lv + amp_lv * wave
                ring.append(FreeCAD.Vector(rad * math.cos(ang), rad * math.sin(ang), z_lv))
            ring.append(ring[0])
            wires.append(Part.makePolygon(ring))

        pot_solid = _ensure_positive_solid(Part.makeLoft(wires, True, True))

        # 上下2段の三重締め縄リング（回転体）
        ropes = []
        band_h = max(3.8, pot_h * 0.14)
        for idx, frac_z in enumerate((0.28, 0.68)):
            zc = pot_h * frac_z
            r_tub = r_pot_bot + (r_pot_top - r_pot_bot) * frac_z
            r_in_r = r_tub * 0.82
            r_base_r = r_tub + slat_amp * 0.65
            r_peak_r = r_tub + slat_amp + max(0.75, r_pot_top * 0.036)

            z0 = zc - 0.5 * band_h
            pts = [FreeCAD.Vector(r_in_r, 0.0, z0)]
            n_prof = 19
            for j in range(n_prof + 1):
                u = j / float(n_prof)
                zz = z0 + band_h * u
                # 3本の縄が並んだぷっくりした三重締め縄断面
                strand = abs(math.sin(3.0 * math.pi * u)) ** 0.75
                rr = r_base_r + (r_peak_r - r_base_r) * strand
                pts.append(FreeCAD.Vector(rr, 0.0, zz))
            pts.append(FreeCAD.Vector(r_in_r, 0.0, z0 + band_h))
            pts.append(pts[0])

            face = Part.Face(Part.makePolygon(pts))
            rope = _ensure_positive_solid(
                face.revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)
            )
            rope.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 41.0 + 122.0 * idx)
            ropes.append(rope)

        return [pot_solid] + ropes

    def _build_pine_cushion(self, pot_h, r_pot_top, r_core):
        """竹垣鉢の上縁内側から三本竹の根元をふっくら包み込む9房の松飾りクッション"""
        n_lobes = 9
        n_pts = 72
        levels = [
            (pot_h - 4.0, r_pot_top * 0.80, 0.04),
            (pot_h + 1.2, r_pot_top * 0.84, 0.08),
            (pot_h + 5.0, r_pot_top * 0.64, 0.07),
            (pot_h + 8.2, max(2.2, r_core * 0.72), 0.02),
        ]

        wires = []
        for (z_lv, r_lv, lobe_amp) in levels:
            ring = []
            for k in range(n_pts):
                ang = (2.0 * math.pi * k) / float(n_pts)
                rad = r_lv * (1.0 + lobe_amp * math.cos(n_lobes * ang + 0.35))
                ring.append(FreeCAD.Vector(rad * math.cos(ang), rad * math.sin(ang), z_lv))
            ring.append(ring[0])
            wires.append(Part.makePolygon(ring))

        return _ensure_positive_solid(Part.makeLoft(wires, True, False))

    def _carve_waraiguchi_mouth(self, culm_shape, h_top, r_top_here, r_b, eff_deg, min_floor_z, seam_deg):
        """
        斜め切りした門松の竹筒上部に、節の隔壁が緩やかに覗く「笑い口」風の中空開口を彫り込む。
        切り口より下は完全中実ソリッドとして保つため、強度と3Dプリント適性に優れる。
        """
        wall_t = max(1.8, r_b * 0.22)
        r_in = max(2.0, r_b * 0.96 - wall_t)
        eff_tan = math.tan(math.radians(eff_deg))

        z_in_front = h_top - (r_top_here + r_in) * eff_tan
        z_in_back = h_top - max(0.0, r_top_here - r_in) * eff_tan

        # 切り口下部に三日月状の節隔壁（笑い口）が覗くドーム高さ
        z_dome_top = min(h_top - r_b * 0.26, z_in_front + 0.18 * (z_in_back - z_in_front))
        z_wall_bot = max(min_floor_z, min(z_dome_top - r_b * 0.18, z_in_front - r_b * 0.24))
        if z_dome_top <= z_wall_bot + 0.6:
            z_dome_top = z_wall_bot + 0.6

        z_cap = h_top + 22.0
        pts = [
            FreeCAD.Vector(0.0,         0.0, z_dome_top),
            FreeCAD.Vector(r_in * 0.56, 0.0, z_dome_top - 0.32 * (z_dome_top - z_wall_bot)),
            FreeCAD.Vector(r_in,        0.0, z_wall_bot),
            FreeCAD.Vector(r_in,        0.0, z_cap),
            FreeCAD.Vector(0.0,         0.0, z_cap),
            FreeCAD.Vector(0.0,         0.0, z_dome_top),
        ]
        face = Part.Face(Part.makePolygon(pts))
        cutter = _ensure_positive_solid(
            face.revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)
        )
        cutter.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), seam_deg)
        return _ensure_positive_solid(culm_shape.cut(cutter))

    def _build_kadomatsu(self, h_ref, fatness_pct, n_nodes, cut_deg):
        """スタイル3 (4つ目の選択肢): 門松風・お正月飾りソリッドを生成"""
        pot_h = h_ref * 0.315  # 約 34.6mm (全高110mm基準で黄金比の約1:2バランス)
        # 太さスライダー (18..60%) に応じて門松として美しい竹径レンジ (6.8..13.8mm) へマッピング
        r_b = max(6.8, min(13.8, 6.8 + ((fatness_pct - 18.0) / 42.0) * 7.0))

        side_s = 2.18 * r_b
        rt3 = math.sqrt(3.0)
        r_tri = side_s / rt3
        r_bundle = r_tri + r_b

        r_pot_top = r_bundle * 1.28
        r_pot_bot = r_pot_top * 0.87
        r_core = 0.42 * r_b

        parts = []
        # 1. 竹垣モールド鉢＋上下2段の三重締め縄
        parts.extend(self._build_kadomatsu_pot_and_ropes(pot_h, r_pot_bot, r_pot_top))

        # 2. 鉢上の松飾りクッション
        parts.append(self._build_pine_cushion(pot_h, r_pot_top, r_core))

        # 3. 親竹（奥・高）・中竹（左前・中）・小竹（右前・低）の三本斜め竹
        stalk_specs = [
            (-r_tri,       0.0,          1.00, 0,  139.0),  # 親竹
            ( 0.5 * r_tri,  0.5 * side_s, 0.83, -1, 257.0),  # 中竹
            ( 0.5 * r_tri, -0.5 * side_s, 0.71, -1,  23.0),  # 小竹
        ]

        min_front_lip_global = h_ref
        pine_top_z = pot_h + 8.2

        for idx, (cx, cy, h_ratio, n_off, seam_deg) in enumerate(stalk_specs):
            hi = h_ref * h_ratio
            min_lip_i = pine_top_z + 4.8

            # 切り口の下唇位置を事前見積もりして、鉢から切り口までの見える区間に節を美しく配置
            est_drop = min(hi - min_lip_i, 2.0 * r_b * math.tan(math.radians(cut_deg)))
            est_lip_z = hi - est_drop
            ni = max(1, min(4, n_nodes + n_off))
            nodes_i = self._compute_node_positions(pine_top_z + 3.5, max(pine_top_z + 6.0, est_lip_z - 1.5), ni)

            # 鉢の内部 (z = 10?13mm) から立ち上げることで底面 Z=0 との共面干渉を完全排除
            z_start_i = 10.0 + 1.5 * idx
            c_solid = self._build_solid_culm(
                z_start_i, hi + 5.0, hi, r_b, nodes_i, taper=False, seam_deg=seam_deg
            )
            r_top_i = self._eval_bamboo_outer_r(hi, hi, r_b, nodes_i, taper=False)
            c_solid, eff_deg, z_lip_actual = self._cut_top_diagonal_local(
                c_solid, hi, r_top_i, cut_deg, min_front_z=min_lip_i
            )
            min_front_lip_global = min(min_front_lip_global, z_lip_actual)

            c_solid = self._carve_waraiguchi_mouth(
                c_solid,
                hi,
                r_top_i,
                r_b,
                eff_deg,
                min_floor_z=pine_top_z + 1.5,
                seam_deg=seam_deg + 67.0,
            )
            c_solid.translate(FreeCAD.Vector(cx, cy, 0.0))
            parts.append(c_solid)

        # 4. 三本竹の中央の隙間奥で3本を一体結合する連結コア柱
        z_core_top = max(pine_top_z + 2.5, min_front_lip_global - 1.5)
        core_spine = Part.makeCylinder(
            r_core,
            z_core_top - 9.0,
            FreeCAD.Vector(0.0, 0.0, 9.0),
            FreeCAD.Vector(0.0, 0.0, 1.0),
        )
        core_spine.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 97.0)
        parts.append(core_spine)

        return _fuse_solids_verified(parts)

    def create_bamboo(self, vals, lang="日本語"):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("BambooDesign")
        doc.openTransaction("CreateBamboo")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("竹（バンブー）の作成", lang),
                    initial_text=translate_text("節プロファイルと寸法バランスを計算中...", lang),
                )

                target_size = max(25.0, float(vals["size"]))
                style = vals["style"]
                fatness_pct = vals["fatness"]
                fat_ratio = fatness_pct / 100.0
                n_nodes = vals["n_nodes"]
                cut_deg = vals["cut_deg"]
                with_base = vals["with_base"]

                ref_len = 110.0
                r_base = max(7.0, 0.5 * ref_len * fat_ratio)

                if style == 0:
                    bar.update(30, translate_text("竹筒ペン立てを生成中...", lang))
                    bamboo_shape = self._build_single_upright(
                        ref_len, r_base, n_nodes, cut_deg, hollow=True, with_base=with_base
                    )
                    tag = "Vase"
                elif style == 1:
                    bar.update(30, translate_text("三本組みペン立てを生成中...", lang))
                    bamboo_shape = self._build_triple_holder(
                        ref_len, r_base, n_nodes, cut_deg, with_base=with_base
                    )
                    tag = "TripleHolder"
                elif style == 2:
                    bar.update(30, translate_text("半割り竹トレイを生成中...", lang))
                    bamboo_shape = self._build_half_bamboo_tray(ref_len, r_base, n_nodes)
                    tag = "Tray"
                elif style == 3:
                    bar.update(30, translate_text("門松風（竹垣鉢＋三本斜め竹）を生成中...", lang))
                    bamboo_shape = self._build_kadomatsu(
                        ref_len, fatness_pct, n_nodes, cut_deg
                    )
                    tag = "Kadomatsu"
                else:
                    bar.update(30, translate_text("中実バンブーを生成中...", lang))
                    bamboo_shape = self._build_single_upright(
                        ref_len, r_base, n_nodes, cut_deg, hollow=False, with_base=with_base
                    )
                    tag = "Solid"

                bar.update(86, translate_text("指定サイズへスケーリング・配置中...", lang))
                bamboo_shape = self._slice_below_z0(bamboo_shape)

                bb = bamboo_shape.BoundBox
                cur_primary = bb.XLength if style == 2 else bb.ZLength
                if cur_primary > 1e-6:
                    sc = target_size / cur_primary
                    if abs(sc - 1.0) > 1e-4:
                        try:
                            scaled = bamboo_shape.copy()
                            scaled.scale(sc)
                            bamboo_shape = scaled
                        except Exception:
                            mat = FreeCAD.Matrix()
                            mat.scale(sc, sc, sc)
                            bamboo_shape = bamboo_shape.transformGeometry(mat)

                bb2 = bamboo_shape.BoundBox
                bamboo_shape.translate(
                    FreeCAD.Vector(
                        -0.5 * (bb2.XMin + bb2.XMax),
                        -0.5 * (bb2.YMin + bb2.YMax),
                        -bb2.ZMin,
                    )
                )

                colors = [
                    (0.38, 0.64, 0.28),  # 若竹グリーン
                    (0.20, 0.44, 0.22),  # 孟宗ディープグリーン
                    (0.84, 0.78, 0.60),  # 晒し竹ベージュ
                    (0.46, 0.30, 0.18),  # 煤竹ブラウン
                    (0.82, 0.68, 0.22),  # 黄金竹イエロー
                ]
                col = colors[vals["color_idx"] % len(colors)]

                obj = doc.addObject("Part::Feature", f"Bamboo_{tag}_{int(round(target_size))}mm")
                obj.Shape = bamboo_shape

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
            FreeCAD.Console.PrintError(f"MakeBamboo error: {e}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create bamboo:\n{e}"
                if lang == "English"
                else f"竹の生成中にエラーが発生しました:\n{e}"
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
        dlg = BambooDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()
        self.create_bamboo(vals, lang=lang)


FreeCADGui.addCommand("Ring_MakeBamboo", Tool_MakeBamboo())
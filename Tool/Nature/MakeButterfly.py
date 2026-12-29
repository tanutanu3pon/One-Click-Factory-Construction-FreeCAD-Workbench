# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/MakeButterfly.py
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


def _dedup_2d_pts(pts, tol=0.06):
    """連続する重複点・極小エッジを除去"""
    cleaned = []
    for (x, y) in pts:
        fx, fy = float(x), float(y)
        if not cleaned or math.hypot(fx - cleaned[-1][0], fy - cleaned[-1][1]) > tol:
            cleaned.append((fx, fy))
    if len(cleaned) > 2 and math.hypot(
        cleaned[0][0] - cleaned[-1][0], cleaned[0][1] - cleaned[-1][1]
    ) <= tol:
        cleaned.pop()
    return cleaned


def _signed_area_2d(pts):
    """2D多角形の符号付き面積（正なら反時計回り CCW）"""
    n = len(pts)
    if n < 3:
        return 0.0
    acc = 0.0
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        acc += x0 * y1 - x1 * y0
    return 0.5 * acc


def _ensure_ccw_2d(pts):
    """+Z 押し出しで常に正体積ソリッドになるよう反時計回り（CCW）に統一"""
    pts = _dedup_2d_pts(pts)
    if _signed_area_2d(pts) < 0.0:
        return list(reversed(pts))
    return pts


def _round_sharp_corners_2d(pts, radius=1.6, min_turn_deg=22.0, n_bez=5):
    """
    2D多角形の鋭角コーナーのみをクランプ付き2次ベジェ曲線で滑らかに丸める。
    常に元のコーナー三角形の凸包内部を通るため、自己交差や外側への膨張が起きない。
    """
    pts = _dedup_2d_pts(pts)
    m = len(pts)
    if m < 3:
        return pts

    out = []
    for i in range(m):
        p_prev = pts[(i - 1) % m]
        p_curr = pts[i]
        p_next = pts[(i + 1) % m]

        v1x = p_prev[0] - p_curr[0]
        v1y = p_prev[1] - p_curr[1]
        v2x = p_next[0] - p_curr[0]
        v2y = p_next[1] - p_curr[1]

        l1 = math.hypot(v1x, v1y)
        l2 = math.hypot(v2x, v2y)
        if l1 < 1e-4 or l2 < 1e-4:
            out.append(p_curr)
            continue

        # 進行方向の折れ曲がり角度を算出
        dot_fwd = (-v1x * v2x - v1y * v2y) / (l1 * l2)
        dot_fwd = max(-1.0, min(1.0, dot_fwd))
        turn_deg = math.degrees(math.acos(dot_fwd))

        if turn_deg < min_turn_deg:
            out.append(p_curr)
            continue

        d = min(radius, 0.40 * l1, 0.40 * l2)
        if d < 0.12:
            out.append(p_curr)
            continue

        ax = p_curr[0] + (v1x / l1) * d
        ay = p_curr[1] + (v1y / l1) * d
        bx = p_curr[0] + (v2x / l2) * d
        by = p_curr[1] + (v2y / l2) * d

        for k in range(n_bez + 1):
            t = k / float(n_bez)
            omt = 1.0 - t
            qx = (omt * omt) * ax + 2.0 * omt * t * p_curr[0] + (t * t) * bx
            qy = (omt * omt) * ay + 2.0 * omt * t * p_curr[1] + (t * t) * by
            out.append((qx, qy))

    return _dedup_2d_pts(out, tol=0.05)


def _is_valid_solid(shape):
    """B-Repトポロジの妥当性（isValid）を含めてソリッドを厳密検証"""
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
    if not _is_valid_solid(shape):
        return False
    return len(shape.Solids) == 1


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


def _bb_within(cand_bb, limit_bb, tol=0.60):
    """外周ワイヤー破損による無限平面（巨大矩形）の露出を検知する上限チェック"""
    return (
        cand_bb.XMin >= limit_bb.XMin - tol
        and cand_bb.XMax <= limit_bb.XMax + tol
        and cand_bb.YMin >= limit_bb.YMin - tol
        and cand_bb.YMax <= limit_bb.YMax + tol
        and cand_bb.ZMin >= limit_bb.ZMin - tol
        and cand_bb.ZMax <= limit_bb.ZMax + tol
    )


def _fuse_solids_verified(parts):
    """
    isValid() とバウンディングボックス上下限の検証付きソリッド統合。
    穴あき平面のワイヤー欠落を防ぐため removeSplitter() は適用しない。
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

    base = valid[0]
    rest = valid[1:]

    # 1. 一括 multiFuse を試行してトポロジと領域を厳密チェック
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

    # 2. フォールバック: 1パーツずつ検証しながら順次結合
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


class ButterflyDialog(TranslatedDialog):
    """蝶（バタフライ）設計ダイアログ"""
    def __init__(self, parent=None):
        super(ButterflyDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("3D Butterfly Generator" if is_en else "蝶（バタフライ）の作成")
        self.resize(445, 405)

        layout = QtWidgets.QFormLayout(self)

        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(30.0, 250.0)
        self.spin_size.setSingleStep(10.0)
        self.spin_size.setDecimals(1)
        self.spin_size.setValue(95.0)
        self.spin_size.setSuffix(" mm")

        self.combo_species = QtWidgets.QComboBox()
        self.combo_species.addItems([
            "アゲハチョウ (優雅な尾状突起と波打つ後翅)",
            "モルフォ / オオカバマダラ (大きく広がる王道シルエット)",
            "モンシロ / ルリシジミ (丸みのある愛らしい翅)",
            "オオミズアオ / ルナモス (長く流れる幻想的な尾)"
        ])

        self.combo_pattern = QtWidgets.QComboBox()
        self.combo_pattern.addItems([
            "立体翅脈レリーフ (ぷっくり浮き出る翅脈模様)",
            "ステンドグラス透かし彫り (翅室を貫通したレース風)",
            "シンプルプレーン (滑らかなソリッド翅)"
        ])

        self.spin_angle = QtWidgets.QDoubleSpinBox()
        self.spin_angle.setRange(0.0, 45.0)
        self.spin_angle.setSingleStep(5.0)
        self.spin_angle.setDecimals(0)
        self.spin_angle.setValue(20.0)
        self.spin_angle.setSuffix(" °")

        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(1.8, 8.0)
        self.spin_thick.setSingleStep(0.4)
        self.spin_thick.setDecimals(1)
        self.spin_thick.setValue(2.8)
        self.spin_thick.setSuffix(" mm")

        self.chk_antennae = QtWidgets.QCheckBox(
            "Include sturdy clubbed antennae"
            if is_en
            else "頭部にぷっくりした触角（アンテナ）を付ける"
        )
        self.chk_antennae.setChecked(True)

        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems([
            "種類におまかせ (おすすめカラー)",
            "モルフォブルー (鮮やかな青)",
            "アゲハイエロー (琥珀イエロー)",
            "モナークオレンジ (鮮やかな橙)",
            "ルナミントグリーン (翡翠色)",
            "パールホワイト"
        ])

        layout.addRow(
            "<b>Wingspan (Width):</b>" if is_en else "<b>蝶の大きさ (最大横幅):</b>",
            self.spin_size
        )
        layout.addRow(
            "<b>Butterfly Species:</b>" if is_en else "<b>蝶の種類:</b>",
            self.combo_species
        )
        layout.addRow(
            "<b>Wing Decoration:</b>" if is_en else "<b>翅（はね）の装飾:</b>",
            self.combo_pattern
        )
        layout.addRow(
            "<b>Wing V-Lift Angle:</b>" if is_en else "<b>翅のV字立ち上がり角度:</b>",
            self.spin_angle
        )
        layout.addRow(
            "<b>Wing Thickness:</b>" if is_en else "<b>翅の厚み:</b>",
            self.spin_thick
        )
        layout.addRow("", self.chk_antennae)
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

    def get_values(self):
        return {
            "size": float(self.spin_size.value()),
            "species": int(self.combo_species.currentIndex()),
            "pattern": int(self.combo_pattern.currentIndex()),
            "lift_deg": float(self.spin_angle.value()),
            "thickness": float(self.spin_thick.value()),
            "with_antennae": bool(self.chk_antennae.isChecked()),
            "color_idx": int(self.combo_color.currentIndex()),
        }


class Tool_MakeButterfly:
    def GetResources(self):
        icon_path = resolve_icon_path(
            __file__, "butterfly.png", "butterfly.jpg", fallback="starfish.png"
        )
        return {
            "Pixmap": icon_path,
            "MenuText": "蝶（バタフライ）の作成",
            "ToolTip": "立体翅脈やステンドグラス透かし模様を備えたV字開きの蝶を高速生成します",
        }

    def _species_keyframes(self, species):
        """
        右翅の放射中心 Ow=(1.8, 0.0) からの極座標キーフレーム [(deg, radius), ...] を返す。
        deg=-6.0 が前翅と後翅のくびれ（Notch）で全種類共通。
        """
        tables = {
            # 0: アゲハチョウ (Swallowtail)
            0: (
                "Swallowtail",
                (0.92, 0.74, 0.20),
                [
                    (-80.0, 10.2),
                    (-70.0, 30.5),
                    (-62.0, 34.5),
                    (-55.0, 54.5),  # アゲハの尾状突起
                    (-47.5, 36.5),
                    (-34.0, 41.2),
                    (-18.0, 37.8),
                    ( -6.0, 28.5),  # くびれ
                    (  8.0, 41.5),
                    ( 24.0, 51.5),
                    ( 38.0, 58.2),  # 前翅頂
                    ( 54.0, 45.2),
                    ( 66.0, 27.5),
                    ( 75.0, 10.8),
                ],
            ),
            # 1: モルフォ / オオカバマダラ (Monarch / Morpho)
            1: (
                "Morpho",
                (0.16, 0.52, 0.92),
                [
                    (-80.0, 10.5),
                    (-66.0, 34.8),
                    (-48.0, 42.8),
                    (-26.0, 40.6),
                    ( -6.0, 29.5),  # くびれ
                    (  8.0, 43.2),
                    ( 24.0, 52.8),
                    ( 37.0, 57.8),  # 前翅頂
                    ( 53.0, 46.2),
                    ( 66.0, 28.2),
                    ( 75.0, 11.0),
                ],
            ),
            # 2: モンシロ / ルリシジミ (RoundWing)
            2: (
                "RoundWing",
                (0.94, 0.94, 0.92),
                [
                    (-78.0, 10.2),
                    (-62.0, 33.2),
                    (-42.0, 39.8),
                    (-22.0, 38.2),
                    ( -6.0, 31.2),  # 浅いくびれ
                    ( 10.0, 42.5),
                    ( 27.0, 48.8),
                    ( 45.0, 45.2),
                    ( 60.0, 32.0),
                    ( 74.0, 11.0),
                ],
            ),
            # 3: オオミズアオ / ルナモス (LunaMoth)
            3: (
                "LunaMoth",
                (0.54, 0.86, 0.68),
                [
                    (-82.0, 11.0),
                    (-75.5, 29.5),
                    (-68.0, 61.0),  # 長く流れるルナモスの尾
                    (-59.0, 35.2),
                    (-40.0, 39.6),
                    (-20.0, 37.5),
                    ( -6.0, 29.8),  # くびれ
                    ( 10.0, 41.8),
                    ( 26.0, 51.8),
                    ( 39.0, 56.8),  # 前翅頂
                    ( 55.0, 45.5),
                    ( 67.0, 28.0),
                    ( 75.0, 11.0),
                ],
            ),
        }
        return tables.get(species, tables[0])

    def _eval_wing_radius(self, deg, keyframes, species):
        """コサイン単調補間によりオーバーシュートなしで滑らかな極座標半径 R(deg) を返す"""
        if deg <= keyframes[0][0]:
            return keyframes[0][1]
        if deg >= keyframes[-1][0]:
            return keyframes[-1][1]

        r_val = keyframes[-1][1]
        for i in range(len(keyframes) - 1):
            a0, r0 = keyframes[i]
            a1, r1 = keyframes[i + 1]
            if a0 <= deg <= a1:
                f = (deg - a0) / max(1e-6, a1 - a0)
                s = 0.5 - 0.5 * math.cos(math.pi * f)
                r_val = r0 + (r1 - r0) * s
                break

        # アゲハチョウの後翅外縁に上品なスカラップ波を添える
        if species == 0 and -47.0 <= deg <= -10.0:
            u = (deg - (-47.0)) / 37.0
            r_val += 1.25 * math.sin(math.pi * u) * abs(math.sin(3.0 * math.pi * u))

        return r_val

    def _make_poly_wire_2d(self, pts_xy, z0, ccw=True):
        pts = _ensure_ccw_2d(pts_xy)
        if not ccw:
            pts = list(reversed(pts))
        vecs = [FreeCAD.Vector(x, y, z0) for (x, y) in pts]
        vecs.append(vecs[0])
        return Part.makePolygon(vecs)

    def _extrude_2d_ccw(self, pts_xy, z0, height):
        """反時計回り（CCW）に整えた純平面ポリゴンを +Z へ押し出し（常に正体積・自己交差ゼロ）"""
        wire = self._make_poly_wire_2d(pts_xy, z0, ccw=True)
        face = Part.Face(wire)
        return _ensure_positive_solid(face.extrude(FreeCAD.Vector(0.0, 0.0, height)))

    def _build_right_wing_outline_2d(self, keyframes, species, x_root=0.65):
        """右翅（前翅＋後翅一体）の反時計回り（CCW）単一2D閉ポリゴン点列を生成"""
        ox, oy = 1.8, 0.0
        a_min = keyframes[0][0]
        a_max = keyframes[-1][0]
        n_arc = 160

        # 下側付け根 -> 後翅外縁(a_min) -> 前翅前縁(a_max) -> 上側付け根 の順で厳密に CCW
        pts = [(x_root, -8.0)]
        for i in range(n_arc + 1):
            deg = a_min + (a_max - a_min) * (i / float(n_arc))
            rad = self._eval_wing_radius(deg, keyframes, species)
            phi = math.radians(deg)
            pts.append((ox + rad * math.cos(phi), oy + rad * math.sin(phi)))
        pts.append((x_root, 7.8))
        return _ensure_ccw_2d(pts)

    def _build_wing_cells_2d(self, keyframes, species):
        """
        均一な翅脈幅を残して彫り込む（または貫通させる）翅室セル群の2D閉ループリストを生成。
        周期B-スプラインを使わず、2Dベジェ角丸めによって自己交差ゼロの滑らかなセルを作る。
        """
        ox, oy = 1.8, 0.0
        rim_margin = 2.75
        half_vein = 0.95  # 隣り合うセル間に約 1.9mm の均一な翅脈を残す

        def _safe_outer_r(deg):
            r_min = min(
                self._eval_wing_radius(deg + d, keyframes, species)
                for d in (-4.2, -2.8, -1.4, 0.0, 1.4, 2.8, 4.2)
            )
            return r_min - rim_margin

        # 隣接セルと放射角度を揃え、中室と外室の間にも 1.9mm の横脈ギャップを確保
        cell_specs = [
            # 1. 前翅中室・後翅中室（内側のベースセル）
            ( 14.0,  45.0,  8.0, 21.5),
            (-51.0, -20.0,  8.0, 19.2),
            # 2. 前翅外側の放射セル群
            ( 45.0,  60.5, 12.5, None),
            ( 30.0,  45.0, 23.4, None),
            ( 14.0,  30.0, 23.4, None),
            (  0.0,  14.0, 12.2, None),
            # 3. 後翅外側の放射セル群
            (-20.0,  -8.0, 15.2, None),
            (-35.5, -20.0, 21.1, None),
            (-51.0, -35.5, 21.1, None),
            (-65.0, -51.0, 13.5, None),
        ]

        cells = []
        for (a0, a1, r_in, r_cap) in cell_specs:
            a_mid = 0.5 * (a0 + a1)
            ro_mid = _safe_outer_r(a_mid) if r_cap is None else min(r_cap, _safe_outer_r(a_mid))
            if ro_mid <= r_in + 3.4:
                continue

            def _ang_pad(r_val):
                return math.degrees(math.asin(min(0.45, half_vein / max(4.0, r_val))))

            pad_in = _ang_pad(r_in)
            if (a1 - a0) <= 2.0 * pad_in + 2.2:
                continue

            deg_in_low = a0 + pad_in
            deg_in_high = a1 - pad_in

            ro_low_est = _safe_outer_r(a0 + 2.0) if r_cap is None else min(r_cap, _safe_outer_r(a0 + 2.0))
            ro_high_est = _safe_outer_r(a1 - 2.0) if r_cap is None else min(r_cap, _safe_outer_r(a1 - 2.0))
            ro_low_est = max(r_in + 2.8, ro_low_est)
            ro_high_est = max(r_in + 2.8, ro_high_est)

            deg_out_low = a0 + _ang_pad(ro_low_est)
            deg_out_high = a1 - _ang_pad(ro_high_est)
            if deg_out_high <= deg_out_low + 1.5:
                continue

            raw_pts = []

            # 1. 外側アーク: deg_out_low -> deg_out_high (CCW上向き)
            outer_arc_len = ro_mid * math.radians(deg_out_high - deg_out_low)
            n_out = max(3, int(outer_arc_len / 3.2))
            for k in range(n_out + 1):
                f = k / float(n_out)
                deg = deg_out_low + (deg_out_high - deg_out_low) * f
                ro_here = _safe_outer_r(deg) if r_cap is None else min(r_cap, _safe_outer_r(deg))
                ro_here = max(r_in + 2.8, ro_here)
                phi = math.radians(deg)
                raw_pts.append((ox + ro_here * math.cos(phi), oy + ro_here * math.sin(phi)))

            # 2. 内側アーク: deg_in_high -> deg_in_low (セル内部に対してCCW下向き)
            inner_arc_len = r_in * math.radians(deg_in_high - deg_in_low)
            n_in = max(2, int(inner_arc_len / 3.0))
            for k in range(n_in + 1):
                f = k / float(n_in)
                deg = deg_in_high - (deg_in_high - deg_in_low) * f
                phi = math.radians(deg)
                raw_pts.append((ox + r_in * math.cos(phi), oy + r_in * math.sin(phi)))

            # 4箇所の角のみを安全にベジェ丸めして滑らかな有機的翅室セルに仕上げる
            rounded = _round_sharp_corners_2d(raw_pts, radius=1.65, min_turn_deg=22.0, n_bez=5)
            cells.append(_ensure_ccw_2d(rounded))

        return cells

    def _make_wing_solid(self, out_pts, cell_list, pattern, z_wing_bot, thick_ref):
        """
        片側の翅ソリッドを生成し、B-Rep妥当性・面面積・バウンディングボックスを検証して返す。
        """
        h_wing = thick_ref - z_wing_bot
        wing_full = self._extrude_2d_ccw(out_pts, z_wing_bot, h_wing)
        if pattern == 2 or not cell_list:
            return wing_full

        full_bb = wing_full.BoundBox
        area_out = abs(_signed_area_2d(out_pts))

        # パターン1（ステンドグラス透かし彫り）は2D穴あき面の直接押し出しを最優先（3Dブーリアン不要・超高速）
        if pattern == 1:
            try:
                outer_w = self._make_poly_wire_2d(out_pts, z_wing_bot, ccw=True)
                hole_ws = [self._make_poly_wire_2d(cp, z_wing_bot, ccw=False) for cp in cell_list]
                perf_face = Part.Face([outer_w] + hole_ws)
                if not perf_face.isValid():
                    perf_face.fix(1e-4, 0, 1)
                if (
                    perf_face.isValid()
                    and len(perf_face.Wires) == 1 + len(hole_ws)
                    and 0.12 * area_out < perf_face.Area < 0.96 * area_out
                ):
                    cand = _ensure_positive_solid(
                        perf_face.extrude(FreeCAD.Vector(0.0, 0.0, h_wing))
                    )
                    if (
                        _is_single_valid_solid(cand)
                        and _bb_encloses(cand.BoundBox, full_bb)
                        and _bb_within(cand.BoundBox, full_bb)
                    ):
                        return cand
            except Exception:
                pass

        # パターン0（立体翅脈レリーフ）およびパターン1のフォールバック: 純平面ポリゴンプリズムによる減算
        if pattern == 1:
            z_c0 = z_wing_bot - 2.0
            h_c = h_wing + 4.0
        else:
            relief_d = max(0.65, thick_ref * 0.44)
            z_c0 = thick_ref - relief_d
            h_c = relief_d + 2.0

        cutters = [self._extrude_2d_ccw(cp, z_c0, h_c) for cp in cell_list]

        # 1. Compound 一括カットを試行し、全フェース面積上限と isValid を検証
        try:
            cand = _ensure_positive_solid(wing_full.cut(Part.makeCompound(cutters)))
            if (
                _is_single_valid_solid(cand)
                and _bb_encloses(cand.BoundBox, full_bb)
                and _bb_within(cand.BoundBox, full_bb)
                and max(f.Area for f in cand.Faces) <= area_out * 1.05
                and cand.Volume < wing_full.Volume * 0.98
            ):
                return cand
        except Exception:
            pass

        # 2. フォールバック: 1セルずつ検証しながら順次カット
        acc = wing_full
        for c in cutters:
            try:
                cand = _ensure_positive_solid(acc.cut(c))
                if (
                    _is_single_valid_solid(cand)
                    and _bb_encloses(cand.BoundBox, full_bb)
                    and _bb_within(cand.BoundBox, full_bb)
                    and max(f.Area for f in cand.Faces) <= area_out * 1.05
                ):
                    acc = cand
            except Exception:
                continue
        return acc

    def _build_body_solid(self, z_center, body_scale=1.0):
        """
        Y軸に沿った滑らかな回転体で頭部・胸部・腹部を一体生成。
        回転シームを背中真上（+Z 側、X=0）に配置することで、左右の翅・触角・底面カットとのシーム干渉を防ぐ。
        """
        keyframes_yr = [
            (-23.5, 0.00),
            (-22.6, 1.35),
            (-18.0, 2.58),
            (-11.0, 3.05),
            ( -4.5, 3.05),
            (  1.2, 4.00),
            (  5.2, 4.45),
            (  8.8, 3.75),
            ( 11.2, 2.48),
            ( 13.8, 3.28),
            ( 16.0, 2.30),
            ( 17.0, 0.00),
        ]

        y_min = keyframes_yr[0][0]
        y_max = keyframes_yr[-1][0]
        n_samples = 60

        def _eval_r(y_val):
            if y_val <= y_min or y_val >= y_max:
                return 0.0
            # 両端 1.2mm は半球状に滑らかに丸める
            if y_val < y_min + 1.1:
                u = max(0.0, (y_val - y_min) / 1.1)
                return keyframes_yr[1][1] * math.sqrt(u * (2.0 - u))
            if y_val > y_max - 1.1:
                u = max(0.0, (y_max - y_val) / 1.1)
                return keyframes_yr[-2][1] * math.sqrt(u * (2.0 - u))

            for idx in range(len(keyframes_yr) - 1):
                y0, r0 = keyframes_yr[idx]
                y1, r1 = keyframes_yr[idx + 1]
                if y0 <= y_val <= y1:
                    f = (y_val - y0) / max(1e-6, y1 - y0)
                    s = 0.5 - 0.5 * math.cos(math.pi * f)
                    return r0 + (r1 - r0) * s
            return 0.0

        # X=0, Z >= z_center 平面上にプロファイルを構築（シームが真上 +Z になる）
        pts = [FreeCAD.Vector(0.0, y_min, z_center)]
        for i in range(1, n_samples):
            yv = y_min + (y_max - y_min) * (i / float(n_samples))
            rv = _eval_r(yv) * body_scale
            pts.append(FreeCAD.Vector(0.0, yv, z_center + rv))
        pts.append(FreeCAD.Vector(0.0, y_max, z_center))
        pts.append(pts[0])

        face = Part.Face(Part.makePolygon(pts))
        body = face.revolve(
            FreeCAD.Vector(0.0, 0.0, z_center),
            FreeCAD.Vector(0.0, 1.0, 0.0),
            360.0,
        )
        return _ensure_positive_solid(body)

    def _build_right_antenna_2d(self, x_start=1.45):
        """頭部内から前外方へ緩やかにカーブし、先端がぷっくり丸い丈夫な右触角の2D閉点列"""
        n_seg = 14
        left_side = []
        right_side = []

        p0 = (x_start, 13.8)
        p1 = (max(3.8, x_start + 2.2), 25.5)
        p2 = (12.8, 33.2)

        centers = []
        for i in range(n_seg + 1):
            t = i / float(n_seg)
            omt = 1.0 - t
            cx = (omt * omt) * p0[0] + 2.0 * omt * t * p1[0] + (t * t) * p2[0]
            cy = (omt * omt) * p0[1] + 2.0 * omt * t * p1[1] + (t * t) * p2[1]
            centers.append((cx, cy))

        r_club = 2.05
        for i in range(n_seg + 1):
            t = i / float(n_seg)
            cx, cy = centers[i]
            if i == 0:
                tx, ty = centers[1][0] - cx, centers[1][1] - cy
            elif i == n_seg:
                tx, ty = cx - centers[n_seg - 1][0], cy - centers[n_seg - 1][1]
            else:
                tx, ty = centers[i + 1][0] - centers[i - 1][0], centers[i + 1][1] - centers[i - 1][1]
            tl = max(1e-6, math.hypot(tx, ty))
            nx, ny = -ty / tl, tx / tl

            hw = 1.00 + (r_club - 1.00) * (max(0.0, (t - 0.68) / 0.32) ** 1.4)
            left_side.append((cx + nx * hw, cy + ny * hw))
            right_side.append((cx - nx * hw, cy - ny * hw))

        tx_end = centers[-1][0] - centers[-2][0]
        ty_end = centers[-1][1] - centers[-2][1]
        ang_end = math.atan2(ty_end, tx_end)
        tip_cap = []
        for k in range(1, 7):
            a = (ang_end - 0.5 * math.pi) + math.pi * (k / 7.0)
            tip_cap.append((p2[0] + r_club * math.cos(a), p2[1] + r_club * math.sin(a)))

        return _ensure_ccw_2d(right_side + tip_cap + list(reversed(left_side)))

    def _build_wing_pair_and_antennae(
        self, outline_r, cells_r, pattern, thick_ref, lift_deg, z_wing_bot, z_hinge, x_ant_start, with_antennae
    ):
        """左右の翅ソリッドと触角ソリッドを互いに非干渉の状態で生成し、V字開き角を適用"""
        outline_l = _ensure_ccw_2d([(-x, y) for (x, y) in reversed(outline_r)])
        cells_l = [_ensure_ccw_2d([(-x, y) for (x, y) in reversed(c)]) for c in cells_r]

        right_wing = self._make_wing_solid(outline_r, cells_r, pattern, z_wing_bot, thick_ref)
        left_wing = self._make_wing_solid(outline_l, cells_l, pattern, z_wing_bot, thick_ref)

        pivot = FreeCAD.Vector(0.0, 0.0, z_hinge)
        axis_y = FreeCAD.Vector(0.0, 1.0, 0.0)
        if lift_deg > 0.05:
            right_wing.rotate(pivot, axis_y, -lift_deg)
            left_wing.rotate(pivot, axis_y,  lift_deg)

        parts = [right_wing, left_wing]

        if with_antennae:
            ant_r_pts = self._build_right_antenna_2d(x_start=x_ant_start)
            ant_l_pts = _ensure_ccw_2d([(-x, y) for (x, y) in reversed(ant_r_pts)])
            z_ant0 = z_wing_bot if lift_deg <= 0.2 else (z_hinge - 0.36 * thick_ref)
            h_ant = (thick_ref * 0.88 - z_wing_bot) if lift_deg <= 0.2 else (0.72 * thick_ref)
            ant_r = self._extrude_2d_ccw(ant_r_pts, z_ant0, h_ant)
            ant_l = self._extrude_2d_ccw(ant_l_pts, z_ant0, h_ant)
            if lift_deg > 0.05:
                ant_r.rotate(pivot, axis_y, -lift_deg)
                ant_l.rotate(pivot, axis_y,  lift_deg)
            parts.extend([ant_r, ant_l])

        return parts

    def create_butterfly(self, vals, lang="日本語"):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("ButterflyDesign")
        doc.openTransaction("CreateButterfly")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("蝶（バタフライ）の作成", lang),
                    initial_text=translate_text("翅のシルエットと翅脈セルを計算中...", lang),
                )

                target_size = max(25.0, float(vals["size"]))
                species = vals["species"]
                pattern = vals["pattern"]
                lift_deg = vals["lift_deg"]
                target_thick = max(1.5, float(vals["thickness"]))
                with_ant = vals["with_antennae"]

                tag, default_col, keyframes = self._species_keyframes(species)

                # 先に外周の最大X座標から基準スケールと内部厚み thick_ref を算出
                probe_r = self._build_right_wing_outline_2d(keyframes, species, x_root=0.65)
                max_x_2d = max(p[0] for p in probe_r)
                est_span = 2.0 * max_x_2d * math.cos(math.radians(lift_deg))
                est_scale = target_size / max(20.0, est_span)
                thick_ref = max(1.8, min(10.0, target_thick / max(0.25, est_scale)))

                is_flat = (lift_deg <= 0.2)
                z_wing_bot = -0.45 if is_flat else 0.0
                z_hinge = 0.5 * thick_ref

                # V字回転後も左右の翅同士・触角同士が X=0 を跨いで干渉せず、かつ胴体内に十分埋まる付け根X座標
                rad_lift = math.radians(lift_deg)
                tan_lift = math.tan(rad_lift)
                cos_lift = max(0.5, math.cos(rad_lift))
                x_root = max(0.55, (0.22 / cos_lift) + 0.5 * thick_ref * tan_lift)
                x_ant_start = max(1.45, 1.05 + (0.22 / cos_lift) + 0.36 * thick_ref * tan_lift)

                outline_r = self._build_right_wing_outline_2d(keyframes, species, x_root=x_root)
                cells_r = self._build_wing_cells_2d(keyframes, species) if pattern != 2 else []

                bar.update(30, translate_text("左右の翅と装飾パターンを成形中...", lang))
                wing_parts = self._build_wing_pair_and_antennae(
                    outline_r,
                    cells_r,
                    pattern,
                    thick_ref,
                    lift_deg,
                    z_wing_bot,
                    z_hinge,
                    x_ant_start,
                    with_ant,
                )

                bar.update(65, translate_text("頭部・胸部・腹部ボディを生成・統合中...", lang))
                body_sc = max(1.0, 0.58 + 0.24 * thick_ref)
                body_solid = self._build_body_solid(z_center=z_hinge, body_scale=body_sc)

                butterfly_shape = _fuse_solids_verified([body_solid] + wing_parts)

                bar.update(82, translate_text("底面を自立・プリント向けにフラット調整中...", lang))
                bb0 = butterfly_shape.BoundBox
                w_cut = max(bb0.XLength, bb0.YLength) + 60.0
                if is_flat:
                    if bb0.ZMin < -1e-4:
                        h_c = abs(bb0.ZMin) + 20.0
                        c_box = Part.makeBox(
                            w_cut,
                            w_cut,
                            h_c,
                            FreeCAD.Vector(bb0.XMin - 30.0, bb0.YMin - 30.0, -h_c),
                        )
                        cand = _ensure_positive_solid(butterfly_shape.cut(c_box))
                        if _is_valid_solid(cand) and _bb_within(cand.BoundBox, bb0):
                            butterfly_shape = cand
                else:
                    flat_d = min(1.2, bb0.ZLength * 0.08)
                    h_c = flat_d + 20.0
                    c_box = Part.makeBox(
                        w_cut,
                        w_cut,
                        h_c,
                        FreeCAD.Vector(bb0.XMin - 30.0, bb0.YMin - 30.0, bb0.ZMin + flat_d - h_c),
                    )
                    cand = _ensure_positive_solid(butterfly_shape.cut(c_box))
                    if _is_valid_solid(cand) and _bb_within(cand.BoundBox, bb0):
                        butterfly_shape = cand

                bar.update(92, translate_text("指定サイズへスケーリング・配置中...", lang))
                bb = butterfly_shape.BoundBox
                if bb.XLength > 1e-6:
                    sc = target_size / bb.XLength
                    if abs(sc - 1.0) > 1e-4:
                        try:
                            scaled = butterfly_shape.copy()
                            scaled.scale(sc)
                            butterfly_shape = scaled
                        except Exception:
                            mat = FreeCAD.Matrix()
                            mat.scale(sc, sc, sc)
                            butterfly_shape = butterfly_shape.transformGeometry(mat)

                bb2 = butterfly_shape.BoundBox
                butterfly_shape.translate(
                    FreeCAD.Vector(
                        -0.5 * (bb2.XMin + bb2.XMax),
                        -0.5 * (bb2.YMin + bb2.YMax),
                        -bb2.ZMin,
                    )
                )

                manual_colors = {
                    1: (0.16, 0.52, 0.92),  # モルフォブルー
                    2: (0.92, 0.74, 0.20),  # アゲハイエロー
                    3: (0.92, 0.44, 0.14),  # モナークオレンジ
                    4: (0.54, 0.86, 0.68),  # ルナミントグリーン
                    5: (0.95, 0.95, 0.93),  # パールホワイト
                }
                col = manual_colors.get(vals["color_idx"], default_col)

                obj = doc.addObject("Part::Feature", f"Butterfly_{tag}_{int(round(target_size))}mm")
                obj.Shape = butterfly_shape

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
            FreeCAD.Console.PrintError(f"MakeButterfly error: {e}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create butterfly:\n{e}"
                if lang == "English"
                else f"蝶の生成中にエラーが発生しました:\n{e}"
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
        dlg = ButterflyDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()
        self.create_butterfly(vals, lang=lang)


FreeCADGui.addCommand("Ring_MakeButterfly", Tool_MakeButterfly())
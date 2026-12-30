# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/MakeLeafTray.py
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


def _dedup_2d_pts(pts, tol=0.08):
    """連続する重複点・極小エッジを除去してポリゴン破綻を防ぐ"""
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


class LeafTrayDialog(TranslatedDialog):
    """葉っぱトレイ設計ダイアログ"""
    def __init__(self, parent=None):
        super(LeafTrayDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("3D Leaf Tray Generator" if is_en else "葉っぱトレイの作成")
        self.resize(440, 400)

        layout = QtWidgets.QFormLayout(self)

        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(40.0, 260.0)
        self.spin_size.setSingleStep(10.0)
        self.spin_size.setDecimals(1)
        self.spin_size.setValue(120.0)
        self.spin_size.setSuffix(" mm")

        self.combo_species = QtWidgets.QComboBox()
        self.combo_species.addItems([
            "モンステラ (南国リーフ・切れ込みデザイン)",
            "モミジ / カエデ (5裂の掌状・和モダン)",
            "イチョウ (優雅な扇形・中央くびれ)",
            "ハートリーフ (シンプル広口・実用トレイ)"
        ])

        self.spin_depth = QtWidgets.QDoubleSpinBox()
        self.spin_depth.setRange(6.0, 35.0)
        self.spin_depth.setSingleStep(2.0)
        self.spin_depth.setDecimals(1)
        self.spin_depth.setValue(16.0)
        self.spin_depth.setSuffix(" mm")

        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(2.5, 10.0)
        self.spin_thick.setSingleStep(0.5)
        self.spin_thick.setDecimals(1)
        self.spin_thick.setValue(4.0)
        self.spin_thick.setSuffix(" mm")

        self.chk_veins = QtWidgets.QCheckBox(
            "Add raised leaf veins inside the tray"
            if is_en
            else "トレイ内側に立体的な葉脈（レリーフ）を付ける"
        )
        self.chk_veins.setChecked(True)

        self.chk_flat_base = QtWidgets.QCheckBox(
            "Flatten bottom for stable placement / 3D printing"
            if is_en
            else "底面をわずかに平らにしてガタつき防止・安定設置する"
        )
        self.chk_flat_base.setChecked(True)

        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems([
            "種類におまかせ (おすすめカラー)",
            "トロピカルグリーン (深緑)",
            "オータムレッド (紅葉色)",
            "イチョウイエロー (黄金色)",
            "パステルセージ (北欧グリーン)",
            "セラミックホワイト (陶器風)"
        ])

        layout.addRow(
            "<b>Tray Length / Size:</b>" if is_en else "<b>トレイの大きさ (最大寸法):</b>",
            self.spin_size
        )
        layout.addRow(
            "<b>Leaf Species:</b>" if is_en else "<b>葉っぱの種類:</b>",
            self.combo_species
        )
        layout.addRow(
            "<b>Bowl Depth:</b>" if is_en else "<b>トレイの深さ (反り高さ):</b>",
            self.spin_depth
        )
        layout.addRow(
            "<b>Wall Thickness:</b>" if is_en else "<b>トレイの厚み:</b>",
            self.spin_thick
        )
        layout.addRow("", self.chk_veins)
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
        self.spin_size.valueChanged.connect(self._limit_by_size)
        self._limit_by_size()

    def _limit_by_size(self, *args):
        """葉の大きさに対して作れる深さと厚みまでにする（これを超えると、指定より浅く・薄くなる）"""
        size = self.spin_size.value()
        self.spin_depth.setMaximum(max(6.0, min(35.0, size * 0.22)))
        self.spin_thick.setMaximum(max(2.5, min(10.0, size * 0.13)))

    def get_values(self):
        return {
            "size": float(self.spin_size.value()),
            "species": int(self.combo_species.currentIndex()),
            "depth": float(self.spin_depth.value()),
            "thickness": float(self.spin_thick.value()),
            "with_veins": bool(self.chk_veins.isChecked()),
            "flat_base": bool(self.chk_flat_base.isChecked()),
            "color_idx": int(self.combo_color.currentIndex()),
        }


class Tool_MakeLeafTray:
    def GetResources(self):
        icon_path = resolve_icon_path(
            __file__, "leaf_tray.png", "leaf_tray.jpg", fallback="cactus.png"
        )
        return {
            "Pixmap": icon_path,
            "MenuText": "葉っぱトレイの作成",
            "ToolTip": "モンステラ・モミジ・イチョウ・ハートリーフの軽量・高速お椀型トレイを生成します",
        }

    def _species_meta(self, species):
        metas = {
            0: {"tag": "Monstera",  "yc": 4.0, "r_ref": 53.0, "color": (0.18, 0.48, 0.24)},
            1: {"tag": "Maple",     "yc": 8.0, "r_ref": 52.0, "color": (0.78, 0.22, 0.16)},
            2: {"tag": "Ginkgo",    "yc": 6.0, "r_ref": 54.0, "color": (0.90, 0.72, 0.18)},
            3: {"tag": "HeartLeaf", "yc": 4.0, "r_ref": 53.0, "color": (0.34, 0.62, 0.36)},
        }
        return metas.get(species, metas[0])

    # ------------------------------------------------------------------
    # 高速2D押し出し＆カプセル生成ヘルパー
    # ------------------------------------------------------------------
    def _extrude_poly_2d(self, pts_xy, z0, height, smooth=False):
        """単一の2D閉点列からZ方向プリズムソリッドを高速生成"""
        pts = _dedup_2d_pts(pts_xy)
        vecs = [FreeCAD.Vector(x, y, z0) for (x, y) in pts]
        face = None

        if smooth and len(vecs) >= 10:
            try:
                bs = Part.BSplineCurve()
                bs.interpolate(vecs, PeriodicFlag=True)
                cand = Part.Face(Part.Wire([bs.toShape()]))
                if cand.isValid() and abs(cand.Area) > 10.0:
                    face = cand
            except Exception:
                face = None

        if face is None:
            poly = vecs + [vecs[0]]
            face = Part.Face(Part.makePolygon(poly))

        return _ensure_positive_solid(face.extrude(FreeCAD.Vector(0.0, 0.0, height)))

    def _make_capsule_pts_2d(self, p0, p1, radius, n_arc=8):
        """2Dカプセル（丸端スリット用）の閉点列を生成"""
        x0, y0 = float(p0[0]), float(p0[1])
        x1, y1 = float(p1[0]), float(p1[1])
        dx = x1 - x0
        dy = y1 - y0
        r = max(0.4, float(radius))
        ang0 = math.atan2(dy, dx)
        pts = []
        for i in range(n_arc + 1):
            a = ang0 - 0.5 * math.pi + math.pi * (i / float(n_arc))
            pts.append((x1 + r * math.cos(a), y1 + r * math.sin(a)))
        for i in range(n_arc + 1):
            a = ang0 + 0.5 * math.pi + math.pi * (i / float(n_arc))
            pts.append((x0 + r * math.cos(a), y0 + r * math.sin(a)))
        return pts

    # ------------------------------------------------------------------
    # 単一2Dポリゴンによる葉脈ツリー生成（3D結合ゼロで超高速）
    # ------------------------------------------------------------------
    def _build_pinnate_vein_pts(self, y_bot, y_top, w_bot, w_top, side_specs):
        """
        中央主脈＋左右対称の側脈ツリー（モンステラ・ハートリーフ用）を
        自己交差のない単一の2D閉ポリゴン点列として一筆書き生成する。
        side_specs: [(y0, ang_from_plusY_deg, b_len, wb0, wb1), ...] (y0昇順)
        """
        span_y = max(1.0, float(y_top - y_bot))

        def _mid_w(y):
            f = max(0.0, min(1.0, (y - y_bot) / span_y))
            return w_bot + (w_top - w_bot) * f

        right_chain = []
        for (y0, ang_deg, b_len, wb0, wb1) in side_specs:
            rad = math.radians(ang_deg)
            ux = math.sin(rad)
            uy = math.cos(rad)
            wm = _mid_w(y0)

            y_low = y0 + (wm * uy - wb0) / ux
            y_high = y0 + (wm * uy + wb0) / ux

            c_low = (wm, y_low)
            tip_low = (b_len * ux + wb1 * uy, y0 + b_len * uy - wb1 * ux)
            tip_apex = ((b_len + wb1 * 1.4) * ux, y0 + (b_len + wb1 * 1.4) * uy)
            tip_high = (b_len * ux - wb1 * uy, y0 + b_len * uy + wb1 * ux)
            c_high = (wm, y_high)

            right_chain.extend([c_low, tip_low, tip_apex, tip_high, c_high])

        pts = [
            (0.0, y_bot - w_bot),
            (w_bot, y_bot),
        ]
        pts.extend(right_chain)
        pts.extend([
            (w_top, y_top),
            (0.0, y_top + w_top * 1.4),
            (-w_top, y_top),
        ])
        for (rx, ry) in reversed(right_chain):
            pts.append((-rx, ry))
        pts.append((-w_bot, y_bot))
        return pts

    def _build_star_vein_pts(self, hub_xy, ray_specs):
        """
        1点から放射状に広がる掌状・扇状の葉脈ツリー（モミジ・イチョウ用）を
        単一の2D閉ポリゴン点列として一筆書き生成する。
        ray_specs: [(ang_cw_from_plusY_deg, length, w_base, w_tip, twig_or_None), ...]
                   ※角度は +180.0 (茎) から反時計回り（降順）に並べる
        """
        hx, hy = float(hub_xy[0]), float(hub_xy[1])
        n_rays = len(ray_specs)

        # 隣接レイ間の谷（角の二等分線）座標を事前計算
        valleys = []
        for k in range(n_rays):
            ang_a = ray_specs[k][0]
            w_a = ray_specs[k][2]
            nxt = (k + 1) % n_rays
            ang_b = ray_specs[nxt][0] - (360.0 if nxt == 0 else 0.0)
            w_b = ray_specs[nxt][2]

            gap_deg = max(12.0, ang_a - ang_b)
            bis_rad = math.radians(0.5 * (ang_a + ang_b))
            half_gap_rad = math.radians(0.5 * gap_deg)
            dist = max(w_a, w_b) / max(0.20, math.sin(half_gap_rad))
            valleys.append((hx + dist * math.sin(bis_rad), hy + dist * math.cos(bis_rad)))

        pts = []
        for k in range(n_rays):
            ang_deg, length, w_base, w_tip, twig = ray_specs[k]
            rad = math.radians(ang_deg)
            ux, uy = math.sin(rad), math.cos(rad)
            ncw_x, ncw_y = math.cos(rad), -math.sin(rad)

            def _to_world(s_val, d_cw):
                return (
                    hx + s_val * ux + d_cw * ncw_x,
                    hy + s_val * uy + d_cw * ncw_y,
                )

            # 前のレイとの谷頂点
            v_prev = valleys[(k - 1) % n_rays]
            pts.append(v_prev)

            # 小側脈（twig）のローカル点列を作成
            twig_local = []
            if twig is not None:
                r_tw, tw_ang_deg, tw_len, tw0, tw1 = twig
                a_tw = math.radians(tw_ang_deg)
                sa = math.sin(a_tw)
                ca = math.cos(a_tw)
                wr = w_base + (w_tip - w_base) * (r_tw / length)
                s_low = r_tw + (wr * ca - tw0) / sa
                s_high = r_tw + (wr * ca + tw0) / sa
                w_low = w_base + (w_tip - w_base) * (s_low / length)
                w_high = w_base + (w_tip - w_base) * (s_high / length)
                twig_local = [
                    (s_low, w_low),
                    (r_tw + tw_len * ca + tw1 * sa, tw_len * sa - tw1 * ca),
                    (r_tw + (tw_len + tw1 * 1.35) * ca, (tw_len + tw1 * 1.35) * sa),
                    (r_tw + tw_len * ca - tw1 * sa, tw_len * sa + tw1 * ca),
                    (s_high, w_high),
                ]

            # 1. CW側を外向きに先端へ進む
            for (sl, dl) in twig_local:
                pts.append(_to_world(sl, dl))
            pts.append(_to_world(length, w_tip))

            # 2. レイ先端の尖り頂点
            pts.append(_to_world(length + w_tip * 1.4, 0.0))

            # 3. CCW側を内向きに根元へ戻る
            pts.append(_to_world(length, -w_tip))
            for (sl, dl) in reversed(twig_local):
                pts.append(_to_world(sl, -dl))

        return pts

    # ------------------------------------------------------------------
    # 各葉っぱの2D輪郭＆葉脈データ生成（すべて単一閉ループ）
    # ------------------------------------------------------------------
    def _cordate_with_stem_pts(self, sx, sy, plump_k=5.5, stem_y_end=-48.0):
        """
        ハート型の葉身と茎（葉柄）を3D結合なしで1本の閉ループとして生成。
        plump_k を大きくすると上半分もふっくら丸いモンステラ葉になる。
        """
        pts = []
        t_start = 0.19
        t_end = 2.0 * math.pi - 0.19
        n_leaf = 84

        for i in range(n_leaf + 1):
            t = t_start + (t_end - t_start) * (i / float(n_leaf))
            st = math.sin(t)
            ct = math.cos(t)
            xh = (16.0 - plump_k) * (st ** 3) + plump_k * st
            yh = -(13.0 * ct - 5.0 * math.cos(2.0 * t) - 2.0 * math.cos(3.0 * t) - math.cos(4.0 * t))
            pts.append((xh * sx, yh * sy))

        # 左の付け根から茎の下端半円を回って右の付け根へ閉じる
        r_stem = 2.75
        n_cap = 8
        for k in range(n_cap + 1):
            # -X側 (pi) から下端 (1.5*pi) を通って +X側 (2*pi) へ
            ang = math.pi + math.pi * (k / float(n_cap))
            pts.append((r_stem * math.cos(ang), stem_y_end + r_stem * math.sin(ang)))

        return pts

    def _prepare_monstera_2d(self):
        """種類0: モンステラ（ふっくらハート輪郭＋スリット6本＋葉片中央を通る葉脈）"""
        outline_pts = self._cordate_with_stem_pts(sx=2.86, sy=3.36, plump_k=5.4, stem_y_end=-47.0)

        # 左右3対の切れ込みスリット (内端, 外端, 半径)
        slit_defs = [
            ((16.5, -17.5), (54.0, -11.5), 2.55),
            ((15.2,   1.0), (52.0,  13.0), 2.75),
            ((13.2,  19.0), (44.0,  32.5), 2.45),
        ]
        slit_polys = []
        for (p_in, p_out, rad) in slit_defs:
            for sgn in (-1.0, 1.0):
                q0 = (sgn * p_in[0], p_in[1])
                q1 = (sgn * p_out[0], p_out[1])
                slit_polys.append(self._make_capsule_pts_2d(q0, q1, rad, n_arc=8))

        # 各スリットの間の葉片中央を通り、輪郭より十分内側で止まる葉脈ツリー
        side_veins = [
            (-21.5, 98.0, 24.5, 0.95, 0.45),
            ( -9.5, 73.0, 30.0, 0.95, 0.45),
            (  7.5, 63.0, 25.5, 0.90, 0.42),
            ( 24.5, 52.0, 15.5, 0.80, 0.38),
        ]
        vein_pts = self._build_pinnate_vein_pts(
            y_bot=-43.5, y_top=46.5, w_bot=1.55, w_top=0.65, side_specs=side_veins
        )
        return outline_pts, slit_polys, vein_pts, False

    def _prepare_maple_2d(self):
        """種類1: モミジ / カエデ（極座標ベースで破綻のない単一閉ポリゴン＋掌状葉脈）"""
        hx, hy = 0.0, -12.0

        # 右半分の極座標キーフレーム: (角度deg, 半径mm, 鋸歯振幅mm)
        # 角度0=上葉先, 25=谷1, 53=横上葉先, 81=谷2, 107=横下葉先, 165=茎付け根
        segments = [
            (  0.0,  25.0, 65.0, 22.5, True,  1.45),
            ( 25.0,  53.0, 22.5, 57.5, False, 1.35),
            ( 53.0,  81.0, 57.5, 19.5, True,  1.25),
            ( 81.0, 107.0, 19.5, 40.5, False, 1.00),
            (107.0, 165.0, 40.5, 12.2, True,  0.75),
        ]

        right_pts = []
        for idx, (a0, a1, r0, r1, peak_at_start, tooth_amp) in enumerate(segments):
            n_step = 15 if abs(a1 - a0) > 35.0 else 12
            start_i = 0 if idx == 0 else 1
            for i in range(start_i, n_step + 1):
                f = i / float(n_step)
                ang_deg = a0 + (a1 - a0) * f
                # u = 0 が葉先、u = 1 が谷になる正規化座標
                u = f if peak_at_start else (1.0 - f)
                r_peak = r0 if peak_at_start else r1
                r_val = r1 if peak_at_start else r0

                # 中腹がふっくら膨らんで先端がシャープに尖るモミジ曲線
                arch = (1.0 - (u ** 1.32)) ** 1.22
                tooth = tooth_amp * math.sin(math.pi * u) * (math.sin(2.0 * math.pi * u) ** 2)
                rad = r_val + (r_peak - r_val) * arch + tooth

                phi = math.radians(ang_deg)
                right_pts.append((hx + rad * math.sin(phi), hy + rad * math.cos(phi)))

        # 茎の下端半円キャップ (+X -> 下端 -> -X)
        stem_y_end = -44.5
        r_stem = 2.65
        stem_cap = []
        for k in range(9):
            ang = -math.pi * (k / 8.0)
            stem_cap.append((r_stem * math.cos(ang), stem_y_end + r_stem * math.sin(ang)))

        # 左半分は右半分（先頭の0度頂点を除く）の鏡像を逆順に繋ぐ
        left_pts = [(-x, y) for (x, y) in reversed(right_pts[1:])]
        outline_pts = right_pts + stem_cap + left_pts

        # 掌状5本葉脈＋茎脈（上位3裂片に繊細な側脈付き）
        ray_specs = [
            ( 180.0, 29.5, 1.35, 1.15, None),
            ( 107.0, 31.0, 1.05, 0.45, None),
            (  53.0, 45.0, 1.22, 0.48, (21.5, 38.0, 10.5, 0.65, 0.32)),
            (   0.0, 51.5, 1.32, 0.50, (24.5, 38.0, 12.0, 0.68, 0.34)),
            ( -53.0, 45.0, 1.22, 0.48, (21.5, 38.0, 10.5, 0.65, 0.32)),
            (-107.0, 31.0, 1.05, 0.45, None),
        ]
        vein_pts = self._build_star_vein_pts((hx, hy), ray_specs)
        return outline_pts, [], vein_pts, False

    def _prepare_ginkgo_2d(self):
        """種類2: イチョウ（中央くびれ扇形＋茎の一体閉ポリゴン＋放射葉脈）"""
        ox, oy = 0.0, -25.0
        half_ang = math.radians(62.0)
        r_base = 65.0

        def _ginkgo_r(ang):
            notch = 0.18 * math.exp(-((ang / 0.14) ** 2))
            taper = 0.07 * ((ang / half_ang) ** 2)
            ripple = 0.012 * math.cos(10.0 * ang)
            return r_base * (1.0 - notch - taper + ripple)

        pts = []
        # 右側辺（茎付け根 -> 右上角へ緩やかな曲線）
        r_edge = _ginkgo_r(half_ang)
        x_end_r = ox + r_edge * math.sin(half_ang)
        y_end_r = oy + r_edge * math.cos(half_ang)
        n_side = 14
        for i in range(n_side):
            t = i / float(n_side)
            cx = ox + (x_end_r - ox) * 0.44
            cy = oy + (y_end_r - oy) * 0.62
            px = ((1.0 - t) ** 2) * 3.0 + 2.0 * (1.0 - t) * t * cx + (t ** 2) * x_end_r
            py = ((1.0 - t) ** 2) * oy + 2.0 * (1.0 - t) * t * cy + (t ** 2) * y_end_r
            pts.append((px, py))

        # 扇の上縁（右 +half_ang -> 中央くびれ 0 -> 左 -half_ang）
        n_arc = 64
        for i in range(n_arc + 1):
            ang = half_ang - (2.0 * half_ang) * (i / float(n_arc))
            rad = _ginkgo_r(ang)
            pts.append((ox + rad * math.sin(ang), oy + rad * math.cos(ang)))

        # 左側辺（左上角 -> 茎付け根）
        x_end_l = -x_end_r
        y_end_l = y_end_r
        for i in range(1, n_side + 1):
            t = i / float(n_side)
            cx = ox + (x_end_l - ox) * 0.44
            cy = oy + (y_end_l - oy) * 0.62
            px = ((1.0 - t) ** 2) * x_end_l + 2.0 * (1.0 - t) * t * cx + (t ** 2) * (-3.0)
            py = ((1.0 - t) ** 2) * y_end_l + 2.0 * (1.0 - t) * t * cy + (t ** 2) * oy
            pts.append((px, py))

        # 茎の下端半円キャップ (-X -> 下端 -> +X)
        stem_y_end = -43.0
        r_stem = 2.65
        for k in range(9):
            ang = math.pi + math.pi * (k / 8.0)
            pts.append((r_stem * math.cos(ang), stem_y_end + r_stem * math.sin(ang)))

        # 中央くびれを避けて左右3本ずつ広がる放射葉脈
        ray_specs = [
            (180.0, 16.0, 1.30, 1.10, None),
            ( 46.0, 46.0, 0.95, 0.42, None),
            ( 28.0, 48.0, 0.98, 0.44, None),
            ( 12.0, 43.0, 0.95, 0.42, None),
            (-12.0, 43.0, 0.95, 0.42, None),
            (-28.0, 48.0, 0.98, 0.44, None),
            (-46.0, 46.0, 0.95, 0.42, None),
        ]
        vein_pts = self._build_star_vein_pts((ox, oy + 1.5), ray_specs)
        return pts, [], vein_pts, False

    def _prepare_heart_2d(self):
        """種類3: ハートリーフ（切れ込みなしの広口お椀・実用小物トレイ）"""
        outline_pts = self._cordate_with_stem_pts(sx=2.84, sy=3.36, plump_k=3.8, stem_y_end=-46.5)

        side_veins = [
            (-20.0, 88.0, 26.5, 0.95, 0.44),
            ( -8.0, 70.0, 31.0, 0.95, 0.44),
            (  6.0, 60.0, 26.5, 0.90, 0.42),
            ( 21.0, 50.0, 17.5, 0.82, 0.38),
        ]
        vein_pts = self._build_pinnate_vein_pts(
            y_bot=-43.0, y_top=47.5, w_bot=1.55, w_top=0.65, side_specs=side_veins
        )
        return outline_pts, [], vein_pts, False

    # ------------------------------------------------------------------
    # 解析球面（Sphere）による超高速お椀ブランク＆葉脈シェル生成
    # ------------------------------------------------------------------
    def _build_analytic_dish_and_vein_shell(
        self, yc, r_ref, r_cover, depth_ref, thick_ref, flat_base, with_veins
    ):
        """
        NURBS補間を使わず同心球（Part.makeSphere）と直方体の解析演算だけで
        お椀ブランクと葉脈トリミング用シェルを数ミリ秒で生成する。
        """
        # 基準半径 r_ref で深さ depth_ref になり、かつ葉全体 r_cover を余裕で覆う球半径 R_in
        r_in_calc = (r_ref * r_ref + depth_ref * depth_ref) / (2.0 * max(2.0, depth_ref))
        r_in = max(r_cover + 16.0, r_in_calc)
        r_out = r_in + thick_ref

        # 外球の南極（最下点）がちょうど (0, yc, 0) に接する中心座標
        center = FreeCAD.Vector(0.0, yc, r_out)

        # 底面フラット時は外球の下端を thick_ref の28%だけスライスして平坦面を作る
        z_flat = min(1.4, thick_ref * 0.28) if flat_base else -4.0

        # 葉が乗る領域の最大Z高さを算出し、赤道より十分低いスラブで切り出す
        r_lim = min(r_in - 4.0, r_cover + 6.0)
        z_rim_max = (r_out - math.sqrt(max(1.0, r_in * r_in - r_lim * r_lim))) + 10.0
        slab_h = max(20.0, min(r_out * 0.88, z_rim_max) - z_flat)
        slab_w = (r_cover + 30.0) * 2.0

        slab = Part.makeBox(
            slab_w,
            slab_w,
            slab_h,
            FreeCAD.Vector(-0.5 * slab_w, yc - 0.5 * slab_w, z_flat),
        )

        outer_sp = Part.makeSphere(r_out, center)
        inner_sp = Part.makeSphere(r_in, center)

        dish_blank = _ensure_positive_solid(outer_sp.common(slab).cut(inner_sp))
        if not _is_valid_solid(dish_blank):
            raise RuntimeError(translate_text("お椀ベース球面の生成に失敗しました。", get_language()))

        vein_shell = None
        if with_veins:
            # 葉脈の高さ（内側床から 1.1?1.8mm 浮き出し）と安全な壁内埋め込み深さ（35%）
            h_vein = max(1.05, min(2.0, thick_ref * 0.36))
            r_vein_bot = r_in + thick_ref * 0.35
            r_vein_top = max(10.0, r_in - h_vein)

            sp_v_bot = Part.makeSphere(r_vein_bot, center)
            sp_v_top = Part.makeSphere(r_vein_top, center)
            vein_shell = _ensure_positive_solid(sp_v_bot.common(slab).cut(sp_v_top))

        return dish_blank, vein_shell

    def create_leaf_tray(self, vals, lang="日本語"):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("LeafTrayDesign")
        doc.openTransaction("CreateLeafTray")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("葉っぱトレイの作成", lang),
                    initial_text=translate_text("2Dシルエットと葉脈パターンを計算中...", lang),
                )

                species = vals["species"]
                target_size = max(30.0, float(vals["size"]))
                target_depth = max(4.0, float(vals["depth"]))
                target_thick = max(2.0, float(vals["thickness"]))
                with_veins = vals["with_veins"]
                flat_base = vals["flat_base"]

                meta = self._species_meta(species)

                if species == 0:
                    outline_pts, slit_polys, vein_pts, smooth_edge = self._prepare_monstera_2d()
                elif species == 1:
                    outline_pts, slit_polys, vein_pts, smooth_edge = self._prepare_maple_2d()
                elif species == 2:
                    outline_pts, slit_polys, vein_pts, smooth_edge = self._prepare_ginkgo_2d()
                else:
                    outline_pts, slit_polys, vein_pts, smooth_edge = self._prepare_heart_2d()

                # 2D点列から基準サイズと最大カバー半径を正確に算出
                xs = [p[0] for p in outline_pts]
                ys = [p[1] for p in outline_pts]
                raw_size = max(max(xs) - min(xs), max(ys) - min(ys))
                exact_scale = target_size / max(1.0, raw_size)
                r_cover = max(math.hypot(x, y - meta["yc"]) for (x, y) in outline_pts)

                # スケーリング後に指定した深さ・厚みに合うよう基準寸法を逆算
                depth_ref = max(3.5, min(25.0, target_depth / max(0.25, exact_scale)))
                thick_ref = max(1.5, min(14.0, target_thick / max(0.25, exact_scale)))

                bar.update(25, translate_text("解析球面お椀ブランクを生成中...", lang))
                dish_blank, vein_shell = self._build_analytic_dish_and_vein_shell(
                    meta["yc"],
                    meta["r_ref"],
                    r_cover,
                    depth_ref,
                    thick_ref,
                    flat_base,
                    with_veins,
                )

                bb_d = dish_blank.BoundBox
                z0_cut = bb_d.ZMin - 12.0
                ch_cut = bb_d.ZLength + 24.0

                bar.update(45, translate_text("葉っぱシルエットでお椀を切り抜き中...", lang))
                cutter = self._extrude_poly_2d(outline_pts, z0_cut, ch_cut, smooth=smooth_edge)

                if slit_polys:
                    # 互いに離れているスリット群は非共面高さで一括Compoundカット（高速・安定）
                    slit_solids = [
                        self._extrude_poly_2d(sp, z0_cut - 5.0, ch_cut + 10.0, smooth=False)
                        for sp in slit_polys
                    ]
                    cutter = _ensure_positive_solid(cutter.cut(Part.makeCompound(slit_solids)))

                tray_shape = _ensure_positive_solid(dish_blank.common(cutter))
                if not _is_valid_solid(tray_shape):
                    raise RuntimeError(translate_text("葉っぱトレイの切り抜き生成に失敗しました。", get_language()))

                if with_veins and vein_pts and vein_shell is not None:
                    bar.update(70, translate_text("一体型ツリー葉脈を成形・結合中...", lang))
                    vein_prism = self._extrude_poly_2d(vein_pts, z0_cut, ch_cut, smooth=False)
                    vein_solid = _ensure_positive_solid(vein_shell.common(vein_prism))
                    if slit_polys and _is_valid_solid(vein_solid):
                        vein_solid = _ensure_positive_solid(vein_solid.common(cutter))

                    if _is_valid_solid(vein_solid):
                        fused = _ensure_positive_solid(tray_shape.fuse(vein_solid))
                        if _is_valid_solid(fused):
                            tray_shape = _safe_remove_splitter(fused)

                bar.update(90, translate_text("指定サイズへスケーリング・配置中...", lang))
                bb = tray_shape.BoundBox
                cur_max = max(bb.XLength, bb.YLength)
                if cur_max > 1e-6:
                    sc = target_size / cur_max
                    if abs(sc - 1.0) > 1e-4:
                        try:
                            scaled = tray_shape.copy()
                            scaled.scale(sc)
                            tray_shape = scaled
                        except Exception:
                            mat = FreeCAD.Matrix()
                            mat.scale(sc, sc, sc)
                            tray_shape = tray_shape.transformGeometry(mat)

                bb2 = tray_shape.BoundBox
                tray_shape.translate(
                    FreeCAD.Vector(
                        -0.5 * (bb2.XMin + bb2.XMax),
                        -0.5 * (bb2.YMin + bb2.YMax),
                        -bb2.ZMin,
                    )
                )

                manual_colors = {
                    1: (0.18, 0.48, 0.24),  # トロピカルグリーン
                    2: (0.78, 0.22, 0.16),  # オータムレッド
                    3: (0.90, 0.72, 0.18),  # イチョウイエロー
                    4: (0.54, 0.72, 0.58),  # パステルセージ
                    5: (0.94, 0.94, 0.92),  # セラミックホワイト
                }
                col = manual_colors.get(vals["color_idx"], meta["color"])

                obj = doc.addObject("Part::Feature", f"LeafTray_{meta['tag']}_{int(round(target_size))}mm")
                obj.Shape = tray_shape

                vo = getattr(obj, "ViewObject", None)
                if vo is not None:
                    vo.ShapeColor = col
                    vo.DisplayMode = "Shaded"
                    try:
                        vo.Deviation = 0.10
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
            FreeCAD.Console.PrintError(f"MakeLeafTray error: {e}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create leaf tray:\n{e}"
                if lang == "English"
                else f"葉っぱトレイの生成中にエラーが発生しました:\n{e}"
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
        dlg = LeafTrayDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()
        self.create_leaf_tray(vals, lang=lang)


FreeCADGui.addCommand("Ring_MakeLeafTray", Tool_MakeLeafTray())
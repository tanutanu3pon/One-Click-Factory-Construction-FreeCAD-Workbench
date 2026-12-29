# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/MakeSnowflake.py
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


def _fuse_solids_batched(parts, batch_size=18, progress_cb=None, p_start=35, p_end=86, lang="日本語"):
    """多数の結晶パーツをバッチ単位で高速・確実に単一ソリッドへ統合する"""
    valid = [_ensure_positive_solid(p) for p in parts if _is_valid_solid(p)]
    if not valid:
        raise RuntimeError(translate_text("有効なソリッドパーツを生成できませんでした。", get_language()))
    if len(valid) == 1:
        return valid[0]

    base = valid[0]
    rest = valid[1:]
    min_vol = max(p.Volume for p in valid) * 0.90

    # 1. 一括 multiFuse を優先試行（最速）
    for tol in (1e-3, 1e-2):
        try:
            cand = base.multiFuse(rest, tol)
            cand = _ensure_positive_solid(cand)
            if _is_valid_solid(cand) and cand.Volume >= min_vol:
                return _safe_remove_splitter(cand)
        except Exception:
            continue

    # 2. フォールバック: バッチ結合
    acc = base
    leftovers = []
    total = len(rest)

    for start in range(0, total, batch_size):
        batch = rest[start:start + batch_size]
        if progress_cb:
            pct = p_start + int((p_end - p_start) * (start / float(max(1, total))))
            progress_cb(pct, translate_text("結晶ブランチを単一ソリッドへ統合中...", lang))

        batch_ok = False
        for tol in (1e-3, 1e-2):
            try:
                cand = acc.multiFuse(batch, tol)
                cand = _ensure_positive_solid(cand)
                if _is_valid_solid(cand) and cand.Volume >= acc.Volume * 0.92:
                    acc = cand
                    batch_ok = True
                    break
            except Exception:
                continue

        if not batch_ok:
            for item in batch:
                merged = False
                for tol in (None, 1e-3, 1e-2):
                    try:
                        cand = acc.fuse(item, tol) if tol is not None else acc.fuse(item)
                        cand = _ensure_positive_solid(cand)
                        if _is_valid_solid(cand) and cand.Volume >= acc.Volume * 0.92:
                            acc = cand
                            merged = True
                            break
                    except Exception:
                        continue
                if not merged:
                    leftovers.append(item)

    if leftovers:
        return Part.makeCompound([acc] + leftovers)
    return _safe_remove_splitter(acc)


class SnowflakeDialog(TranslatedDialog):
    """雪の結晶設計ダイアログ"""
    def __init__(self, parent=None):
        super(SnowflakeDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("3D Snowflake Generator" if is_en else "雪の結晶の作成")
        self.resize(430, 380)

        layout = QtWidgets.QFormLayout(self)

        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(20.0, 250.0)
        self.spin_size.setSingleStep(5.0)
        self.spin_size.setDecimals(1)
        self.spin_size.setValue(75.0)
        self.spin_size.setSuffix(" mm")

        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(1.5, 20.0)
        self.spin_thick.setSingleStep(0.5)
        self.spin_thick.setDecimals(1)
        self.spin_thick.setValue(4.0)
        self.spin_thick.setSuffix(" mm")

        self.combo_pattern = QtWidgets.QComboBox()
        self.combo_pattern.addItems([
            "定番・樹枝状結晶 (王道バランス・六角フレーム付き)",
            "繊細・シダ状結晶 (細枝が華やかに広がる結晶)",
            "幾何学・プレート型 (六角透かし模様＋ダイヤ装飾)",
            "氷柱・スター型 (鋭角スパイク・力強いシルエット)"
        ])

        self.combo_profile = QtWidgets.QComboBox()
        self.combo_profile.addItems([
            "クリスタル面取り (上面が立体的に尖る氷のカット)",
            "完全フラット (コースター・スタンプ・精密造形向け)"
        ])

        self.chk_loop = QtWidgets.QCheckBox(
            "Add hanging loop at top tip (for ornament / keychain)"
            if is_en
            else "上端に吊り下げ用ループ（オーナメント穴）を付ける"
        )
        self.chk_loop.setChecked(True)

        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems([
            "アイスブルー (定番クリスタル)",
            "スノーホワイト (純白)",
            "フロストシアン (鮮やかな氷色)",
            "シャンパンゴールド (オーナメント風)",
            "シルバーグレー"
        ])

        layout.addRow(
            "<b>Crystal Diameter:</b>" if is_en else "<b>結晶の大きさ (外接直径):</b>",
            self.spin_size
        )
        layout.addRow(
            "<b>Thickness:</b>" if is_en else "<b>厚み:</b>",
            self.spin_thick
        )
        layout.addRow(
            "<b>Crystal Pattern:</b>" if is_en else "<b>結晶のパターン:</b>",
            self.combo_pattern
        )
        layout.addRow(
            "<b>Edge Finish:</b>" if is_en else "<b>表面仕上げ:</b>",
            self.combo_profile
        )
        layout.addRow("", self.chk_loop)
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
            "thickness": float(self.spin_thick.value()),
            "pattern": int(self.combo_pattern.currentIndex()),
            "bevel": (self.combo_profile.currentIndex() == 0),
            "with_loop": bool(self.chk_loop.isChecked()),
            "color_idx": int(self.combo_color.currentIndex()),
        }


class Tool_MakeSnowflake:
    def GetResources(self):
        icon_path = resolve_icon_path(
            __file__, "snowflake.png", "snowflake.jpg", fallback="starfish.png"
        )
        return {
            "Pixmap": icon_path,
            "MenuText": "雪の結晶の作成",
            "ToolTip": "6回対称の数式パターンから3Dプリント対応の雪の結晶ソリッドを生成します",
        }

    def _extrude_or_bevel_poly(self, pts_bot, pts_top, h_total, bevel):
        """
        2D点列（底面・上面）からフラット押し出しまたは3段面取りプリズムを生成。
        pts_bot / pts_top は同じ頂点数で、すべて Z=0 平面上の (x, y) タプル列。
        """
        h = max(0.5, float(h_total))
        v_bot = [FreeCAD.Vector(x, y, 0.0) for (x, y) in pts_bot]
        v_bot.append(v_bot[0])

        if not bevel or pts_top is None or len(pts_top) != len(pts_bot):
            face = Part.Face(Part.makePolygon(v_bot))
            return _ensure_positive_solid(face.extrude(FreeCAD.Vector(0.0, 0.0, h)))

        z_mid = h * 0.54
        v_mid = [FreeCAD.Vector(x, y, z_mid) for (x, y) in pts_bot]
        v_mid.append(v_mid[0])
        v_top = [FreeCAD.Vector(x, y, h) for (x, y) in pts_top]
        v_top.append(v_top[0])

        try:
            w0 = Part.makePolygon(v_bot)
            w1 = Part.makePolygon(v_mid)
            w2 = Part.makePolygon(v_top)
            solid = _ensure_positive_solid(Part.makeLoft([w0, w1, w2], True, True))
            if _is_valid_solid(solid):
                return solid
        except Exception:
            pass

        face = Part.Face(Part.makePolygon(v_bot))
        return _ensure_positive_solid(face.extrude(FreeCAD.Vector(0.0, 0.0, h)))

    def _make_crystal_bar(self, p0, p1, half_w, h_total, bevel, tip_ratio=0.75):
        """
        始点 p0=(x0,y0) から終点 p1=(x1,y1) へ伸びる両端尖り型の結晶バーを生成。
        面取りモード時は中央に尾根が立つ宝石カット風プリズムになる。
        """
        x0, y0 = float(p0[0]), float(p0[1])
        x1, y1 = float(p1[0]), float(p1[1])
        dx = x1 - x0
        dy = y1 - y0
        length = math.hypot(dx, dy)
        if length < 1e-4:
            return None

        ux = dx / length
        uy = dy / length
        nx = -uy
        ny = ux

        hw = max(0.35, float(half_w))
        tip = hw * tip_ratio

        pts_bot = [
            (x0 - ux * tip, y0 - uy * tip),
            (x0 + nx * hw,  y0 + ny * hw),
            (x1 + nx * hw,  y1 + ny * hw),
            (x1 + ux * tip, y1 + uy * tip),
            (x1 - nx * hw,  y1 - ny * hw),
            (x0 - nx * hw,  y0 - ny * hw),
        ]

        if not bevel:
            return self._extrude_or_bevel_poly(pts_bot, None, h_total, False)

        top_hw = max(0.18, hw * 0.24)
        top_tip = top_hw * tip_ratio
        inset = min(length * 0.16, (hw - top_hw) * 0.65)
        tx0 = x0 + ux * inset
        ty0 = y0 + uy * inset
        tx1 = x1 - ux * inset
        ty1 = y1 - uy * inset

        pts_top = [
            (tx0 - ux * top_tip, ty0 - uy * top_tip),
            (tx0 + nx * top_hw,  ty0 + ny * top_hw),
            (tx1 + nx * top_hw,  ty1 + ny * top_hw),
            (tx1 + ux * top_tip, ty1 + uy * top_tip),
            (tx1 - nx * top_hw,  ty1 - ny * top_hw),
            (tx0 - nx * top_hw,  ty0 - ny * top_hw),
        ]
        return self._extrude_or_bevel_poly(pts_bot, pts_top, h_total, True)

    def _make_diamond_prism(self, cx, cy, ang_deg, half_len, half_w, h_total, bevel):
        """任意角度を向く菱形（ダイヤ）結晶パーツを生成"""
        rad = math.radians(ang_deg)
        ux = math.cos(rad)
        uy = math.sin(rad)
        nx = -uy
        ny = ux

        hl = max(0.6, float(half_len))
        hw = max(0.45, float(half_w))

        pts_bot = [
            (cx + ux * hl, cy + uy * hl),
            (cx + nx * hw, cy + ny * hw),
            (cx - ux * hl, cy - uy * hl),
            (cx - nx * hw, cy - ny * hw),
        ]

        if not bevel:
            return self._extrude_or_bevel_poly(pts_bot, None, h_total, False)

        # 上面を相似縮小して4面の美しいピラミッドカットにする
        sc_top = 0.28
        pts_top = [
            (cx + ux * (hl * sc_top), cy + uy * (hl * sc_top)),
            (cx + nx * (hw * sc_top), cy + ny * (hw * sc_top)),
            (cx - ux * (hl * sc_top), cy - uy * (hl * sc_top)),
            (cx - nx * (hw * sc_top), cy - ny * (hw * sc_top)),
        ]
        return self._extrude_or_bevel_poly(pts_bot, pts_top, h_total, True)

    def _make_hex_plate(self, cx, cy, radius, rot_deg, h_total, bevel):
        """正六角形プレート（面取り対応）を生成"""
        r_b = max(0.6, float(radius))
        r_t = max(0.25, r_b - min(r_b * 0.42, max(0.6, h_total * 0.45)))

        pts_bot = []
        pts_top = []
        for k in range(6):
            ang = math.radians(rot_deg + 60.0 * k)
            ca = math.cos(ang)
            sa = math.sin(ang)
            pts_bot.append((cx + r_b * ca, cy + r_b * sa))
            pts_top.append((cx + r_t * ca, cy + r_t * sa))

        return self._extrude_or_bevel_poly(pts_bot, pts_top if bevel else None, h_total, bevel)

    def _make_taper_spike(self, r_start, r_end, hw_start, hw_peak, r_peak_frac, h_total, bevel):
        """+X方向に伸びる鋭角の氷柱スパイク（根元->最大幅->鋭い先端）を生成"""
        l_span = r_end - r_start
        x_peak = r_start + l_span * r_peak_frac

        pts_bot = [
            (r_start, -hw_start),
            (x_peak,  -hw_peak),
            (r_end,    0.0),
            (x_peak,   hw_peak),
            (r_start,  hw_start),
        ]

        if not bevel:
            return self._extrude_or_bevel_poly(pts_bot, None, h_total, False)

        sc_w = 0.24
        x_end_t = r_end - min(l_span * 0.14, hw_peak * 0.85)
        pts_top = [
            (r_start, -hw_start * sc_w),
            (x_peak,  -hw_peak * sc_w),
            (x_end_t,  0.0),
            (x_peak,   hw_peak * sc_w),
            (r_start,  hw_start * sc_w),
        ]
        return self._extrude_or_bevel_poly(pts_bot, pts_top, h_total, True)

    def _build_sector_classic(self, h_ref, bevel):
        """パターン0: 定番・樹枝状結晶（1/6セクター分、+X方向基準）"""
        parts = []

        # 主枝（中心から先端まで）
        parts.append(self._make_crystal_bar((0.0, 0.0), (38.2, 0.0), 1.65, h_ref, bevel))

        # 中央の六角フレーム辺（60度隣の主枝と結ぶ）
        r_ring = 10.2
        p_a = (r_ring, 0.0)
        p_b = (r_ring * 0.5, r_ring * math.sqrt(3.0) * 0.5)
        parts.append(self._make_crystal_bar(p_a, p_b, 1.25, h_ref * 0.94, bevel))

        # 3段の±60度V字小枝
        branches = [
            (15.2, 12.2, 1.28, 0.95),
            (23.8, 10.6, 1.20, 0.95),
            (31.2,  6.4, 1.05, 0.92),
        ]
        c60 = 0.5
        s60 = math.sqrt(3.0) * 0.5
        for (rx, blen, bhw, h_mul) in branches:
            for sy in (-1.0, 1.0):
                p0 = (rx, 0.0)
                p1 = (rx + blen * c60, sy * blen * s60)
                parts.append(self._make_crystal_bar(p0, p1, bhw, h_ref * h_mul, bevel))

        # 第1段小枝の途中から小さな孫枝を1対（主枝側へ平行に伸ばす）
        for sy in (-1.0, 1.0):
            gx = 15.2 + 5.8 * c60
            gy = sy * 5.8 * s60
            parts.append(
                self._make_crystal_bar((gx, gy), (gx + 5.2, gy), 0.95, h_ref * 0.90, bevel)
            )

        # 主枝先端のダイヤ装飾
        parts.append(self._make_diamond_prism(37.6, 0.0, 0.0, 3.2, 2.2, h_ref * 0.97, bevel))

        return [p for p in parts if p is not None]

    def _build_sector_fern(self, h_ref, bevel):
        """パターン1: 繊細・シダ状結晶（1/6セクター分、+X方向基準）"""
        parts = []
        c60 = 0.5
        s60 = math.sqrt(3.0) * 0.5

        # スリムな主枝
        parts.append(self._make_crystal_bar((0.0, 0.0), (39.0, 0.0), 1.42, h_ref, bevel))

        # 二重六角フレーム（繊細なレース構造）
        for (r_ring, hw_r, h_m) in ((7.2, 1.05, 0.94), (12.4, 1.00, 0.92)):
            pa = (r_ring, 0.0)
            pb = (r_ring * c60, r_ring * s60)
            parts.append(self._make_crystal_bar(pa, pb, hw_r, h_ref * h_m, bevel))

        # 5段の繊細シダ小枝（中腹が一番長い自然な包絡線）
        fern_specs = [
            (13.5,  8.5, 1.05, 0.94),
            (18.5, 13.0, 1.10, 0.95),
            (23.8, 11.4, 1.05, 0.94),
            (28.8,  8.6, 0.98, 0.92),
            (33.4,  5.2, 0.90, 0.90),
        ]
        for (rx, blen, bhw, h_mul) in fern_specs:
            for sy in (-1.0, 1.0):
                p0 = (rx, 0.0)
                p1 = (rx + blen * c60, sy * blen * s60)
                parts.append(self._make_crystal_bar(p0, p1, bhw, h_ref * h_mul, bevel))

        # 長い2段（r=18.5, 23.8）の小枝から孫枝を伸ばす
        for (rx, off_d, sub_l) in ((18.5, 5.4, 4.8), (18.5, 8.8, 3.8), (23.8, 5.2, 4.2)):
            for sy in (-1.0, 1.0):
                sx = rx + off_d * c60
                sy_pos = sy * off_d * s60
                parts.append(
                    self._make_crystal_bar((sx, sy_pos), (sx + sub_l, sy_pos), 0.85, h_ref * 0.88, bevel)
                )

        return [p for p in parts if p is not None]

    def _build_sector_plate(self, h_ref, bevel):
        """パターン2: 幾何学・プレート型（1/6セクター分、+X方向基準）"""
        parts = []
        c60 = 0.5
        s60 = math.sqrt(3.0) * 0.5

        # 太めの主枝
        parts.append(self._make_crystal_bar((0.0, 0.0), (36.8, 0.0), 1.80, h_ref, bevel))

        # 中腹の六角プレートと先端のワイドダイヤ
        parts.append(self._make_hex_plate(24.5, 0.0, 4.8, 0.0, h_ref * 0.96, bevel))
        parts.append(self._make_diamond_prism(35.8, 0.0, 0.0, 4.5, 3.2, h_ref * 0.98, bevel))

        # 中腹プレートから伸びる幾何学V字アーム
        for sy in (-1.0, 1.0):
            p0 = (24.5, 0.0)
            p1 = (24.5 + 8.6 * c60, sy * 8.6 * s60)
            parts.append(self._make_crystal_bar(p0, p1, 1.25, h_ref * 0.93, bevel))
            parts.append(
                self._make_diamond_prism(p1[0], p1[1], sy * 60.0, 2.6, 1.9, h_ref * 0.91, bevel)
            )

        # 30度方向のサブ結晶ダイヤ（主枝同士の間を彩る）
        ang30 = math.radians(30.0)
        cx30 = 20.5 * math.cos(ang30)
        cy30 = 20.5 * math.sin(ang30)
        parts.append(self._make_crystal_bar((10.0 * math.cos(ang30), 10.0 * math.sin(ang30)), (cx30, cy30), 1.35, h_ref * 0.92, bevel))
        parts.append(self._make_diamond_prism(cx30, cy30, 30.0, 4.6, 2.7, h_ref * 0.95, bevel))

        return [p for p in parts if p is not None]

    def _build_sector_star(self, h_ref, bevel):
        """パターン3: 氷柱・スター型（1/6セクター分、+X方向基準）"""
        parts = []

        # メイン氷柱スパイク（根元がしっかり広く先端が鋭い）
        parts.append(self._make_taper_spike(0.0, 39.5, 2.8, 4.2, 0.24, h_ref, bevel))

        # 30度方向のサブ氷柱スパイク
        sub = self._make_taper_spike(0.0, 24.5, 2.4, 3.3, 0.28, h_ref * 0.94, bevel)
        sub.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 30.0)
        parts.append(sub)

        # 主スパイク中腹?先端寄りの鋭角トゲ（±52度）
        c52 = math.cos(math.radians(52.0))
        s52 = math.sin(math.radians(52.0))
        for (rx, blen, bhw, h_m) in ((20.5, 11.2, 1.45, 0.95), (29.0, 7.0, 1.15, 0.92)):
            for sy in (-1.0, 1.0):
                p0 = (rx, 0.0)
                p1 = (rx + blen * c52, sy * blen * s52)
                parts.append(self._make_crystal_bar(p0, p1, bhw, h_ref * h_m, bevel, tip_ratio=1.15))

        return [p for p in parts if p is not None]

    def _build_center_hub(self, pattern, h_ref, bevel):
        """パターンに応じた中央コア（プレート型は透かし穴付き六角盤）を生成"""
        if pattern == 2:
            # 幾何学プレート型: 外径 16.8mm の六角盤に6個の菱形透かし窓を貫通カット
            plate = self._make_hex_plate(0.0, 0.0, 16.8, 0.0, h_ref * 0.94, bevel)
            cutters = []
            for k in range(6):
                ang_deg = 60.0 * k + 30.0
                ang_rad = math.radians(ang_deg)
                wx = 9.6 * math.cos(ang_rad)
                wy = 9.6 * math.sin(ang_rad)
                c = self._make_diamond_prism(wx, wy, ang_deg, 3.9, 2.3, h_ref + 4.0, False)
                c.translate(FreeCAD.Vector(0.0, 0.0, -2.0))
                cutters.append(c)
            for c in cutters:
                try:
                    cand = _ensure_positive_solid(plate.cut(c))
                    if _is_valid_solid(cand):
                        plate = cand
                except Exception:
                    pass
            # 中央に小さなアクセント六角核を乗せる
            core_dot = self._make_hex_plate(0.0, 0.0, 4.4, 30.0, h_ref * 1.02, bevel)
            return [plate, core_dot]

        elif pattern == 3:
            # 氷柱スター型: 中心にしっかりした六角星コア
            return [self._make_hex_plate(0.0, 0.0, 11.0, 0.0, h_ref * 1.02, bevel)]

        else:
            # 樹枝状・シダ状: 中央の控えめな六角ハブ
            r_hub = 5.2 if pattern == 0 else 4.2
            return [self._make_hex_plate(0.0, 0.0, r_hub, 0.0, h_ref * 1.02, bevel)]

    def _build_hanging_loop(self, y_tip, h_ref, bevel):
        """最上部 (+Y) の主枝先端に一体造形するオーナメント用吊り下げリング"""
        r_out = 4.6
        r_in = 2.4
        loop_h = h_ref * (0.86 if bevel else 1.0)
        # 主枝先端へ十分食い込ませて確実に1つのソリッドにする
        cy = y_tip + r_out * 0.56
        center = FreeCAD.Vector(0.0, cy, 0.0)
        axis = FreeCAD.Vector(0.0, 0.0, 1.0)

        if bevel:
            h_mid = loop_h * 0.55
            c_bot = Part.makeCylinder(r_out, h_mid, center, axis)
            c_top = Part.makeCone(
                r_out,
                max(r_in + 0.8, r_out - 0.8),
                loop_h - h_mid,
                FreeCAD.Vector(0.0, cy, h_mid),
                axis,
            )
            outer = _ensure_positive_solid(c_bot.fuse(c_top))
        else:
            outer = Part.makeCylinder(r_out, loop_h, center, axis)

        hole = Part.makeCylinder(
            r_in,
            loop_h + 4.0,
            FreeCAD.Vector(0.0, cy, -2.0),
            axis,
        )
        return _ensure_positive_solid(outer.cut(hole))

    def create_snowflake(self, vals, lang="日本語"):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("SnowflakeDesign")
        doc.openTransaction("CreateSnowflake")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("雪の結晶の作成", lang),
                    initial_text=translate_text("6回対称の結晶プロファイルを計算中...", lang),
                )

                target_size = max(15.0, float(vals["size"]))
                target_thick = max(1.0, float(vals["thickness"]))
                pattern = vals["pattern"]
                bevel = vals["bevel"]
                with_loop = vals["with_loop"]

                # 内部は常に安定した基準外径（約 80mm 相当）で造形し、最後に指定直径へ厳密スケーリング
                # 指定厚みもスケーリング後に厳密一致するよう逆算（極端な扁平・過厚は安全クランプ）
                est_scale = target_size / 80.0
                h_ref = max(1.6, min(28.0, target_thick / max(0.15, est_scale)))

                bar.update(15, translate_text("1/6セクターの結晶ブランチを生成中...", lang))
                if pattern == 0:
                    sector_parts = self._build_sector_classic(h_ref, bevel)
                    tag = "Classic"
                elif pattern == 1:
                    sector_parts = self._build_sector_fern(h_ref, bevel)
                    tag = "Fern"
                elif pattern == 2:
                    sector_parts = self._build_sector_plate(h_ref, bevel)
                    tag = "Plate"
                else:
                    sector_parts = self._build_sector_star(h_ref, bevel)
                    tag = "Star"

                # まず1セクター分を統合してから6回回転配置（総ブール回数を大幅削減＆高速化）
                bar.update(28, translate_text("結晶ブランチを6回対称で配置中...", lang))
                sector_solid = _fuse_solids_batched(sector_parts, batch_size=12, progress_cb=None, lang=lang)

                all_parts = self._build_center_hub(pattern, h_ref, bevel)
                # +90度回転オフセットで主枝の1本が真上 (+Y) を向くように配置
                for k in range(6):
                    rot_deg = 90.0 + 60.0 * k
                    s_copy = sector_solid.copy()
                    s_copy.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), rot_deg)
                    all_parts.append(s_copy)

                bar.update(42, translate_text("6方向の結晶を単一ソリッドへ統合中...", lang))
                crystal_shape = _fuse_solids_batched(
                    all_parts,
                    batch_size=4,
                    progress_cb=bar.update,
                    p_start=42,
                    p_end=78,
                    lang=lang,
                )

                # スケーリング基準は「結晶本体（ループ除く）の最大外径」で正確に計測
                bb_core = crystal_shape.BoundBox
                core_dia = max(bb_core.XLength, bb_core.YLength)
                y_top_tip = bb_core.YMax

                # オーナメント用吊り下げループを上端 (+Y) に一体化
                if with_loop:
                    bar.update(82, translate_text("吊り下げ用オーナメントループを結合中...", lang))
                    loop_solid = self._build_hanging_loop(y_top_tip, h_ref, bevel)
                    crystal_shape = _fuse_solids_batched(
                        [crystal_shape, loop_solid],
                        batch_size=2,
                        progress_cb=None,
                        lang=lang,
                    )

                bar.update(92, translate_text("指定サイズ・厚みへスケーリング配置中...", lang))
                if core_dia > 1e-6:
                    sc_xy = target_size / core_dia
                    bb_now = crystal_shape.BoundBox
                    sc_z = (target_thick / bb_now.ZLength) if bb_now.ZLength > 1e-6 else sc_xy
                    mat = FreeCAD.Matrix()
                    mat.scale(sc_xy, sc_xy, sc_z)
                    crystal_shape = crystal_shape.transformGeometry(mat)

                # XY中心を原点、底面を Z = 0 に接地
                bb_final = crystal_shape.BoundBox
                crystal_shape.translate(
                    FreeCAD.Vector(
                        -0.5 * (bb_final.XMin + bb_final.XMax),
                        -0.5 * (bb_final.YMin + bb_final.YMax),
                        -bb_final.ZMin,
                    )
                )

                colors = [
                    (0.68, 0.87, 0.98),  # アイスブルー
                    (0.95, 0.97, 0.99),  # スノーホワイト
                    (0.45, 0.82, 0.95),  # フロストシアン
                    (0.88, 0.75, 0.40),  # シャンパンゴールド
                    (0.78, 0.82, 0.86),  # シルバーグレー
                ]
                col = colors[vals["color_idx"] % len(colors)]

                obj = doc.addObject("Part::Feature", f"Snowflake_{tag}_{int(round(target_size))}mm")
                obj.Shape = crystal_shape

                vo = getattr(obj, "ViewObject", None)
                if vo is not None:
                    vo.ShapeColor = col
                    vo.DisplayMode = "Shaded"
                    try:
                        vo.Deviation = 0.05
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
            FreeCAD.Console.PrintError(f"MakeSnowflake error: {e}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create snowflake:\n{e}"
                if lang == "English"
                else f"雪の結晶の生成中にエラーが発生しました:\n{e}"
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
        dlg = SnowflakeDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()
        self.create_snowflake(vals, lang=lang)


FreeCADGui.addCommand("Ring_MakeSnowflake", Tool_MakeSnowflake())
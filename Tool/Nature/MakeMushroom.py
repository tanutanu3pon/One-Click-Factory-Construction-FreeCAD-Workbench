# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/MakeMushroom.py
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language


GOLDEN_ANGLE_RAD = math.radians(137.50776405003785)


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
    """回転体などの向きが反転していた場合に正体積へ補正する"""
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


def _fuse_parts_batched(base, parts, batch_size=14, progress_cb=None, p_start=50, p_end=85, label="", lang="日本語"):
    """複数ソリッドをバッチ単位で安全・高速に単一ソリッドへ統合する"""
    valid = [_ensure_positive_solid(p) for p in parts if _is_valid_solid(p)]
    acc = _ensure_positive_solid(base)
    if not valid:
        return acc

    # 1. まず一括 multiFuse を試行（最速）
    for tol in (1e-3, 1e-2):
        try:
            cand = acc.multiFuse(valid, tol)
            if _is_valid_solid(cand) and cand.Volume >= acc.Volume * 0.94:
                return _safe_remove_splitter(cand)
        except Exception:
            continue

    # 2. フォールバック: バッチ単位で順次結合
    leftovers = []
    total = len(valid)
    for start in range(0, total, batch_size):
        batch = valid[start:start + batch_size]
        if progress_cb and label:
            pct = p_start + int((p_end - p_start) * (start / float(max(1, total))))
            progress_cb(pct, translate_text(label, lang))

        batch_ok = False
        for tol in (1e-3, 1e-2):
            try:
                cand = acc.multiFuse(batch, tol)
                if _is_valid_solid(cand) and cand.Volume >= acc.Volume * 0.94:
                    acc = cand
                    batch_ok = True
                    break
            except Exception:
                continue

        if not batch_ok:
            for item in batch:
                ok = False
                for tol in (None, 1e-3, 1e-2):
                    try:
                        cand = acc.fuse(item, tol) if tol is not None else acc.fuse(item)
                        if _is_valid_solid(cand) and cand.Volume >= acc.Volume * 0.94:
                            acc = cand
                            ok = True
                            break
                    except Exception:
                        continue
                if not ok:
                    leftovers.append(item)

    if leftovers:
        return Part.makeCompound([acc] + leftovers)
    return _safe_remove_splitter(acc)


class MushroomDialog(TranslatedDialog):
    """キノコ設計ダイアログ"""
    def __init__(self, parent=None):
        super(MushroomDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("3D Mushroom Generator" if is_en else "キノコの作成")
        self.resize(430, 360)

        layout = QtWidgets.QFormLayout(self)

        self.spin_height = QtWidgets.QDoubleSpinBox()
        self.spin_height.setRange(15.0, 250.0)
        self.spin_height.setSingleStep(5.0)
        self.spin_height.setDecimals(1)
        self.spin_height.setValue(65.0)
        self.spin_height.setSuffix(" mm")

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "ベニテングタケ (丸ドーム傘・ツバ＆水玉付き)",
            "シイタケ (肉厚の広傘・がっしり柄)",
            "マッシュルーム (コロンと丸い愛嬌フォルム)",
            "エリンギ (極太の立派な柄・小ぶりな傘)",
            "森のトンガリキノコ (ベル型傘・細長カーブ柄)"
        ])

        self.spin_bend = QtWidgets.QDoubleSpinBox()
        self.spin_bend.setRange(0.0, 20.0)
        self.spin_bend.setSingleStep(2.0)
        self.spin_bend.setDecimals(1)
        self.spin_bend.setValue(6.0)
        self.spin_bend.setSuffix(" %")

        self.chk_gills = QtWidgets.QCheckBox(
            "Add radial gills under the cap"
            if is_en
            else "傘の裏に放射状のヒダ（ギル）を付ける"
        )
        self.chk_gills.setChecked(True)

        self.chk_spots = QtWidgets.QCheckBox(
            "Add raised spots (warts) on the cap"
            if is_en
            else "傘の表面に水玉模様（イボ）を付ける"
        )
        self.chk_spots.setChecked(True)

        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems([
            "種類におまかせ (おすすめカラー)",
            "ベニテングレッド (赤)",
            "シイタケブラウン (こげ茶)",
            "マッシュルームクリーム (アイボリー)",
            "キャメルベージュ (森のキノコ風)",
            "ファンタジーパープル (幻想系)"
        ])

        # 種類を切り替えた際に水玉チェックの初期推奨値を自動切替
        self.combo_type.currentIndexChanged.connect(self._on_type_changed)

        layout.addRow(
            "<b>Overall Height:</b>" if is_en else "<b>全体の大きさ (全高):</b>",
            self.spin_height
        )
        layout.addRow(
            "<b>Mushroom Species:</b>" if is_en else "<b>キノコの種類:</b>",
            self.combo_type
        )
        layout.addRow(
            "<b>Stem Curve:</b>" if is_en else "<b>柄の曲がり具合:</b>",
            self.spin_bend
        )
        layout.addRow("", self.chk_gills)
        layout.addRow("", self.chk_spots)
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

    def _on_type_changed(self, idx):
        # ベニテングタケのみ水玉を自動ON、その他は自動OFF（手動変更可）
        self.chk_spots.setChecked(idx == 0)

    def get_values(self):
        return {
            "height": float(self.spin_height.value()),
            "species": int(self.combo_type.currentIndex()),
            "bend_pct": float(self.spin_bend.value()),
            "with_gills": bool(self.chk_gills.isChecked()),
            "with_spots": bool(self.chk_spots.isChecked()),
            "color_idx": int(self.combo_color.currentIndex()),
        }


class Tool_MakeMushroom:
    def GetResources(self):
        icon_path = resolve_icon_path(
            __file__, "mushroom.png", "mushroom.jpg", fallback="donguri.png"
        )
        return {
            "Pixmap": icon_path,
            "MenuText": "キノコの作成",
            "ToolTip": "種類・全体の大きさ・ヒダや水玉の有無を指定して3Dプリント対応キノコを生成します",
        }

    def _species_config(self, idx):
        """
        各キノコ種類の形状パラメータを返す（基準スケールは全高約 60mm 前後）
        """
        configs = {
            # 0: ベニテングタケ
            0: {
                "name": "Amanita",
                "cap_r": 25.0,
                "cap_h": 18.0,
                "under_arch": 5.2,
                "rim_tuck": 0.94,
                "pointed": False,
                "stem_h": 46.0,
                "r_base": 8.6,
                "r_bulb": 9.4,
                "r_mid": 6.0,
                "r_top": 5.4,
                "has_ring": True,
                "ring_t": 0.72,
                "n_gills": 28,
                "gill_depth": 2.0,
                "default_color": (0.82, 0.18, 0.16),
            },
            # 1: シイタケ
            1: {
                "name": "Shiitake",
                "cap_r": 30.0,
                "cap_h": 14.2,
                "under_arch": 4.6,
                "rim_tuck": 0.90,
                "pointed": False,
                "stem_h": 34.0,
                "r_base": 8.2,
                "r_bulb": 8.4,
                "r_mid": 7.4,
                "r_top": 7.0,
                "has_ring": False,
                "ring_t": 0.70,
                "n_gills": 32,
                "gill_depth": 1.8,
                "default_color": (0.45, 0.28, 0.16),
            },
            # 2: マッシュルーム
            2: {
                "name": "ButtonMushroom",
                "cap_r": 22.5,
                "cap_h": 21.0,
                "under_arch": 3.0,
                "rim_tuck": 0.85,
                "pointed": False,
                "stem_h": 28.0,
                "r_base": 10.6,
                "r_bulb": 10.8,
                "r_mid": 9.6,
                "r_top": 9.2,
                "has_ring": False,
                "ring_t": 0.65,
                "n_gills": 24,
                "gill_depth": 1.4,
                "default_color": (0.91, 0.88, 0.81),
            },
            # 3: エリンギ
            3: {
                "name": "KingOyster",
                "cap_r": 16.5,
                "cap_h": 8.2,
                "under_arch": 2.2,
                "rim_tuck": 0.93,
                "pointed": False,
                "stem_h": 52.0,
                "r_base": 12.2,
                "r_bulb": 12.8,
                "r_mid": 11.0,
                "r_top": 8.8,
                "has_ring": False,
                "ring_t": 0.75,
                "n_gills": 26,
                "gill_depth": 1.1,
                "default_color": (0.86, 0.79, 0.68),
            },
            # 4: 森のトンガリキノコ
            4: {
                "name": "ForestBell",
                "cap_r": 20.5,
                "cap_h": 21.5,
                "under_arch": 6.4,
                "rim_tuck": 0.95,
                "pointed": True,
                "stem_h": 52.0,
                "r_base": 6.6,
                "r_bulb": 7.2,
                "r_mid": 4.2,
                "r_top": 3.8,
                "has_ring": True,
                "ring_t": 0.76,
                "n_gills": 24,
                "gill_depth": 1.8,
                "default_color": (0.78, 0.56, 0.34),
            },
        }
        return configs.get(idx, configs[0])

    def _cap_top_poles(self, cfg):
        """
        傘上面（頂点 r=0 ? 外周縁 r=cap_r）のB-スプライン制御点列を返す。
        すべて x >= 0 のため凸包性により回転時の自己交差が絶対に起きない。
        """
        R = cfg["cap_r"]
        H = cfg["cap_h"]
        if cfg["pointed"]:
            # 先が少しとんがった優雅なベル型
            return [
                FreeCAD.Vector(0.0,      0.0, H),
                FreeCAD.Vector(R * 0.14, 0.0, H * 0.98),
                FreeCAD.Vector(R * 0.32, 0.0, H * 0.78),
                FreeCAD.Vector(R * 0.62, 0.0, H * 0.52),
                FreeCAD.Vector(R * 0.88, 0.0, H * 0.28),
                FreeCAD.Vector(R * 1.00, 0.0, H * 0.08),
            ]
        else:
            # 頂点が滑らかに丸い自然なドーム・お椀型
            return [
                FreeCAD.Vector(0.0,      0.0, H),
                FreeCAD.Vector(R * 0.28, 0.0, H),
                FreeCAD.Vector(R * 0.64, 0.0, H * 0.92),
                FreeCAD.Vector(R * 0.92, 0.0, H * 0.62),
                FreeCAD.Vector(R * 1.01, 0.0, H * 0.25),
                FreeCAD.Vector(R * 1.00, 0.0, H * 0.07),
            ]

    def _cap_under_poles(self, cfg):
        """傘の外周縁から裏側ドームを通って中心軸へ戻る制御点列"""
        R = cfg["cap_r"]
        H = cfg["cap_h"]
        U = cfg["under_arch"]
        tuck = cfg["rim_tuck"]
        return [
            FreeCAD.Vector(R * 1.00, 0.0, H * 0.07),
            FreeCAD.Vector(R * 0.99, 0.0, 0.0),
            FreeCAD.Vector(R * tuck, 0.0, 0.0),
            FreeCAD.Vector(R * 0.78, 0.0, U * 0.65),
            FreeCAD.Vector(R * 0.45, 0.0, U * 1.05),
            FreeCAD.Vector(R * 0.18, 0.0, U * 0.95),
            FreeCAD.Vector(0.0,      0.0, U * 0.90),
        ]

    def _make_bspline_curve(self, poles):
        bs = Part.BSplineCurve()
        bs.buildFromPoles(poles)
        return bs

    def _build_cap_and_curves(self, cfg):
        """
        ローカル座標（縁底面 z=0）で滑らかな傘ソリッドを回転生成し、
        上面・裏面カーブと一緒に返す。
        """
        top_poles = self._cap_top_poles(cfg)
        under_poles = self._cap_under_poles(cfg)

        top_bs = self._make_bspline_curve(top_poles)
        under_bs = self._make_bspline_curve(under_poles)

        z_top = top_poles[0].z
        z_under = under_poles[-1].z

        cap_solid = None
        try:
            e_top = top_bs.toShape()
            e_under = under_bs.toShape()
            e_axis = Part.makeLine(
                FreeCAD.Vector(0.0, 0.0, z_under),
                FreeCAD.Vector(0.0, 0.0, z_top),
            )
            wire = Part.Wire([e_top, e_under, e_axis])
            face = Part.Face(wire)
            cand = face.revolve(
                FreeCAD.Vector(0.0, 0.0, 0.0),
                FreeCAD.Vector(0.0, 0.0, 1.0),
                360.0,
            )
            cand = _ensure_positive_solid(cand)
            if _is_valid_solid(cand):
                cap_solid = cand
        except Exception:
            cap_solid = None

        # フォールバック: 多点ポリゴンによる確実な回転体
        if cap_solid is None:
            pts = []
            fp1, lp1 = top_bs.FirstParameter, top_bs.LastParameter
            for i in range(28):
                u = fp1 + (lp1 - fp1) * (i / 27.0)
                p = top_bs.value(u)
                pts.append(FreeCAD.Vector(max(0.0, p.x), 0.0, p.z))
            fp2, lp2 = under_bs.FirstParameter, under_bs.LastParameter
            for i in range(1, 20):
                u = fp2 + (lp2 - fp2) * (i / 19.0)
                p = under_bs.value(u)
                pts.append(FreeCAD.Vector(max(0.0, p.x), 0.0, p.z))
            pts[-1] = FreeCAD.Vector(0.0, 0.0, z_under)
            pts.append(pts[0])
            face = Part.Face(Part.makePolygon(pts))
            cap_solid = _ensure_positive_solid(
                face.revolve(
                    FreeCAD.Vector(0.0, 0.0, 0.0),
                    FreeCAD.Vector(0.0, 0.0, 1.0),
                    360.0,
                )
            )

        return cap_solid, top_bs, under_bs

    def _eval_curve_z_at_r(self, curve, target_r):
        """単調増加または単調減少するXZ曲線上で x == target_r のZ座標を補間取得"""
        fp, lp = curve.FirstParameter, curve.LastParameter
        n_samp = 48
        best_z = curve.value(fp).z
        best_err = 1e9
        prev_p = None
        for i in range(n_samp + 1):
            u = fp + (lp - fp) * (i / float(n_samp))
            p = curve.value(u)
            err = abs(p.x - target_r)
            if err < best_err:
                best_err = err
                best_z = p.z
            if prev_p is not None:
                if (prev_p.x - target_r) * (p.x - target_r) <= 0.0 and abs(p.x - prev_p.x) > 1e-6:
                    alpha = (target_r - prev_p.x) / (p.x - prev_p.x)
                    return prev_p.z + alpha * (p.z - prev_p.z)
            prev_p = p
        return best_z

    def _build_gills(self, cfg, top_bs, under_bs):
        """傘の裏面に放射状に並ぶヒダ（ギル）ソリッド群を生成"""
        R = cfg["cap_r"]
        r_in = max(1.8, cfg["r_top"] * 0.65)
        r_out = R * (cfg["rim_tuck"] * 0.94)
        if r_out <= r_in + 2.0:
            return []

        n_gills = cfg["n_gills"]
        gill_depth = cfg["gill_depth"]
        # 3Dプリントでも潰れにくい適度なヒダ厚み
        gill_thick = max(0.75, min(1.25, (2.0 * math.pi * r_in / float(n_gills)) * 0.42))

        n_seg = 10
        top_pts = []
        bot_pts = []

        for i in range(n_seg + 1):
            t = i / float(n_seg)
            r = r_in + (r_out - r_in) * t
            z_top_surf = self._eval_curve_z_at_r(top_bs, r)
            z_und_surf = self._eval_curve_z_at_r(under_bs, r)

            # ヒダの上端は傘肉厚の中に確実に埋め込み、上面は絶対突き抜けない
            z_embed = min(z_top_surf - 0.85, z_und_surf + 2.4)
            if z_embed <= z_und_surf + 0.25:
                z_embed = 0.5 * (z_top_surf + z_und_surf)

            # ヒダの下端は中央寄りで深く、両端（柄付け根と傘外周）へ滑らかにフェード
            env = math.sin(math.pi * t) ** 0.55
            z_bottom = max(0.35, z_und_surf - gill_depth * env)
            if z_bottom >= z_embed - 0.35:
                z_bottom = z_embed - 0.35

            top_pts.append(FreeCAD.Vector(r, -0.5 * gill_thick, z_embed))
            bot_pts.append(FreeCAD.Vector(r, -0.5 * gill_thick, z_bottom))

        poly_pts = top_pts + list(reversed(bot_pts)) + [top_pts[0]]
        try:
            face = Part.Face(Part.makePolygon(poly_pts))
            base_gill = _ensure_positive_solid(face.extrude(FreeCAD.Vector(0.0, gill_thick, 0.0)))
        except Exception:
            return []

        if not _is_valid_solid(base_gill):
            return []

        gills = []
        for k in range(n_gills):
            ang_deg = (360.0 / float(n_gills)) * k
            g_copy = base_gill.copy()
            g_copy.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), ang_deg)
            gills.append(g_copy)
        return gills

    def _build_cap_spots(self, cfg, top_bs):
        """傘の上面カーブと外向き法線に沿って立体的な水玉（イボ）を配置する"""
        R = cfg["cap_r"]
        fp, lp = top_bs.FirstParameter, top_bs.LastParameter
        span = lp - fp
        eps = span * 0.004

        spots = []

        def _add_spot(frac, azim_rad, spot_r):
            u = fp + span * max(0.02, min(0.86, frac))
            p = top_bs.value(u)
            p_prev = top_bs.value(max(fp, u - eps))
            p_next = top_bs.value(min(lp, u + eps))
            dr = p_next.x - p_prev.x
            dz = p_next.z - p_prev.z
            # 外向き法線（XZ平面）
            nx = -dz
            nz = dr
            n_len = math.sqrt(nx * nx + nz * nz)
            if n_len < 1e-6:
                nx, nz = 0.0, 1.0
            else:
                nx /= n_len
                nz /= n_len

            # 水玉半径の 62% を傘内部へ埋め込み、お饅頭状に可愛く飛び出させる
            r_c = p.x - nx * (spot_r * 0.62)
            z_c = p.z - nz * (spot_r * 0.62)
            cx = r_c * math.cos(azim_rad)
            cy = r_c * math.sin(azim_rad)
            spots.append(Part.makeSphere(spot_r, FreeCAD.Vector(cx, cy, z_c)))

        # 頂点近くに1個（とんがり型以外）
        if not cfg["pointed"]:
            p0 = top_bs.value(fp)
            r0 = max(1.4, R * 0.095)
            spots.append(Part.makeSphere(r0, FreeCAD.Vector(0.0, 0.0, p0.z - r0 * 0.62)))

        # 3段の自然なリング＋黄金角的な位相ずらしで合計 21 個配置
        rings = [
            (0.24, 5,  R * 0.090, 0.25),
            (0.50, 7,  R * 0.080, 1.10),
            (0.74, 9,  R * 0.068, 0.60),
        ]
        idx_all = 0
        for (base_frac, count, base_r, phase) in rings:
            for k in range(count):
                # 機械的すぎない自然な揺らぎを加える
                jitter_f = 0.035 * math.sin(idx_all * 2.17 + 0.5)
                jitter_a = 0.12 * math.cos(idx_all * 1.73)
                jitter_r = 1.0 + 0.14 * math.sin(idx_all * 3.11)
                azim = phase + (2.0 * math.pi * k) / float(count) + jitter_a
                _add_spot(base_frac + jitter_f, azim, max(1.0, base_r * jitter_r))
                idx_all += 1

        return spots

    def _stem_center_x(self, t, bend_amp):
        """高さ比率 t (0=底 .. 1=上端) に対する柄の中心X座標（底面は厳密に0）"""
        return bend_amp * (math.sin(math.pi * 0.85 * t) * (t ** 0.75))

    def _stem_radius_at(self, t, cfg):
        """高さ比率 t に対する柄の半径（根元がわずかにぷっくり、上へ向かって締まる）"""
        r_base = cfg["r_base"]
        r_bulb = cfg["r_bulb"]
        r_mid = cfg["r_mid"]
        r_top = cfg["r_top"]

        if t <= 0.14:
            u = t / 0.14
            return r_base + (r_bulb - r_base) * math.sin(0.5 * math.pi * u)
        elif t <= 0.58:
            u = (t - 0.14) / 0.44
            s = u * u * (3.0 - 2.0 * u)
            return r_bulb + (r_mid - r_bulb) * s
        else:
            u = (t - 0.58) / 0.42
            s = u * u * (3.0 - 2.0 * u)
            return r_mid + (r_top - r_mid) * s

    def _build_stem_solid(self, cfg, bend_amp, z_stem_top):
        """底面 Z=0 フラットから傘の内部まで伸びる滑らかな柄ソリッドをロフト生成"""
        n_sec = 18
        wires = []
        for i in range(n_sec + 1):
            t = i / float(n_sec)
            z = z_stem_top * t
            x = self._stem_center_x(t, bend_amp)
            r = max(1.0, self._stem_radius_at(t, cfg))
            c = Part.makeCircle(r, FreeCAD.Vector(x, 0.0, z), FreeCAD.Vector(0.0, 0.0, 1.0))
            wires.append(Part.Wire([c]))

        for ruled in (False, True):
            try:
                loft = _ensure_positive_solid(Part.makeLoft(wires, True, ruled))
                if _is_valid_solid(loft):
                    return loft
            except Exception:
                continue

        raise RuntimeError(translate_text("キノコの柄のロフト生成に失敗しました。", get_language()))

    def _build_stem_ring(self, cfg, bend_amp, z_stem_top):
        """ベニテングタケやトンガリキノコ用のスカート状ツバ（環）を生成"""
        t_ring = cfg["ring_t"]
        z_r = z_stem_top * t_ring
        x_r = self._stem_center_x(t_ring, bend_amp)
        r_stem = self._stem_radius_at(t_ring, cfg)

        r_in = max(0.8, r_stem * 0.65)
        r_out = r_stem * 1.62
        skirt_drop = max(2.2, r_stem * 0.52)
        thick = max(1.3, r_stem * 0.24)

        pts = [
            FreeCAD.Vector(r_in,         0.0, thick * 0.6),
            FreeCAD.Vector(r_stem * 1.1, 0.0, thick * 0.45),
            FreeCAD.Vector(r_out,        0.0, -skirt_drop * 0.72),
            FreeCAD.Vector(r_out * 0.96, 0.0, -skirt_drop),
            FreeCAD.Vector(r_stem * 1.05, 0.0, -skirt_drop * 0.45),
            FreeCAD.Vector(r_in,         0.0, -thick * 0.7),
            FreeCAD.Vector(r_in,         0.0, thick * 0.6),
        ]
        face = Part.Face(Part.makePolygon(pts))
        ring = _ensure_positive_solid(
            face.revolve(
                FreeCAD.Vector(0.0, 0.0, 0.0),
                FreeCAD.Vector(0.0, 0.0, 1.0),
                360.0,
            )
        )
        ring.translate(FreeCAD.Vector(x_r, 0.0, z_r))
        return ring

    def create_mushroom(self, vals, lang="日本語"):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("MushroomDesign")
        doc.openTransaction("CreateMushroom")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("キノコの作成", lang),
                    initial_text=translate_text("傘と柄のプロファイルを計算中...", lang),
                )

                cfg = self._species_config(vals["species"])
                bend_amp = cfg["stem_h"] * 0.22 * (vals["bend_pct"] / 100.0)

                # 傘の縁底面のZ位置と、柄の先端差し込みZ位置（傘肉厚内部までしっかり入れる）
                z_cap_base = cfg["stem_h"] - cfg["under_arch"] * 0.35
                z_stem_top = z_cap_base + max(cfg["under_arch"] + 2.5, cfg["cap_h"] * 0.55)

                bar.update(18, translate_text("滑らかな傘ソリッドを生成中...", lang))
                cap_solid, top_bs, under_bs = self._build_cap_and_curves(cfg)

                cap_extras = []
                if vals["with_gills"]:
                    bar.update(32, translate_text("傘裏の放射状ヒダを成形中...", lang))
                    cap_extras.extend(self._build_gills(cfg, top_bs, under_bs))

                if vals["with_spots"]:
                    bar.update(44, translate_text("傘表面の水玉模様を配置中...", lang))
                    cap_extras.extend(self._build_cap_spots(cfg, top_bs))

                if cap_extras:
                    bar.update(52, translate_text("傘とディテールを統合中...", lang))
                    cap_solid = _fuse_parts_batched(
                        cap_solid,
                        cap_extras,
                        batch_size=14,
                        progress_cb=bar.update,
                        p_start=52,
                        p_end=76,
                        label="傘のヒダ・水玉を順次統合中...",
                        lang=lang,
                    )

                # 柄の曲がりに合わせて傘の位置と自然な傾きを設定
                t_attach = min(0.95, z_cap_base / max(1e-6, z_stem_top))
                x_attach = self._stem_center_x(t_attach, bend_amp)
                dt = 0.04
                dx = self._stem_center_x(min(1.0, t_attach + dt), bend_amp) - self._stem_center_x(max(0.0, t_attach - dt), bend_amp)
                dz = z_stem_top * (min(1.0, t_attach + dt) - max(0.0, t_attach - dt))
                tilt_deg = max(-11.0, min(11.0, math.degrees(math.atan2(dx, max(1e-6, dz))) * 0.55))

                cap_place = FreeCAD.Placement(
                    FreeCAD.Vector(x_attach, 0.0, z_cap_base),
                    FreeCAD.Rotation(FreeCAD.Vector(0.0, 1.0, 0.0), tilt_deg),
                )
                cap_solid.Placement = cap_place

                bar.update(80, translate_text("柄とツバを生成・統合中...", lang))
                stem_solid = self._build_stem_solid(cfg, bend_amp, z_stem_top)
                body_parts = [stem_solid]
                if cfg["has_ring"]:
                    ring_solid = self._build_stem_ring(cfg, bend_amp, z_stem_top)
                    if _is_valid_solid(ring_solid):
                        body_parts.append(ring_solid)

                mushroom_shape = _fuse_parts_batched(
                    cap_solid,
                    body_parts,
                    batch_size=4,
                    progress_cb=None,
                    lang=lang,
                )

                bar.update(92, translate_text("指定サイズへスケーリング・配置中...", lang))
                target_h = max(10.0, float(vals["height"]))
                bb = mushroom_shape.BoundBox
                if bb.ZLength > 1e-6:
                    sc = target_h / bb.ZLength
                    if abs(sc - 1.0) > 1e-4:
                        mat = FreeCAD.Matrix()
                        mat.scale(sc, sc, sc)
                        mushroom_shape = mushroom_shape.transformGeometry(mat)

                bb2 = mushroom_shape.BoundBox
                mushroom_shape.translate(
                    FreeCAD.Vector(
                        -0.5 * (bb2.XMin + bb2.XMax),
                        -0.5 * (bb2.YMin + bb2.YMax),
                        -bb2.ZMin,
                    )
                )

                manual_colors = {
                    1: (0.82, 0.18, 0.16),  # ベニテングレッド
                    2: (0.45, 0.28, 0.16),  # シイタケブラウン
                    3: (0.91, 0.88, 0.81),  # マッシュルームクリーム
                    4: (0.78, 0.56, 0.34),  # キャメルベージュ
                    5: (0.56, 0.32, 0.74),  # ファンタジーパープル
                }
                col = manual_colors.get(vals["color_idx"], cfg["default_color"])

                obj = doc.addObject("Part::Feature", f"Mushroom_{cfg['name']}_{int(round(target_h))}mm")
                obj.Shape = mushroom_shape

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
            FreeCAD.Console.PrintError(f"MakeMushroom error: {e}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create mushroom:\n{e}"
                if lang == "English"
                else f"キノコの生成中にエラーが発生しました:\n{e}"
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
        dlg = MushroomDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()
        self.create_mushroom(vals, lang=lang)


FreeCADGui.addCommand("Ring_MakeMushroom", Tool_MakeMushroom())
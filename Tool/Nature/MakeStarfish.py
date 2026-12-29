# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/MakeStarfish.py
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
    return len(solids) > 0 and sum(max(0.0, s.Volume) for s in solids) > 1e-4


def _safe_remove_splitter(shape):
    try:
        cleaned = shape.removeSplitter()
        if _is_valid_solid(cleaned):
            return cleaned
    except Exception:
        pass
    return shape


def _fuse_bumps_batched(body, bumps, progress_cb=None, lang="日本語"):
    """多数の粒状イボをバッチ単位で安全かつ高速に本体へ結合する"""
    valid = [b for b in bumps if _is_valid_solid(b)]
    if not valid:
        return body

    # 1. 一括 multiFuse を試行（最速）
    for tol in (1e-3, 1e-2):
        try:
            cand = body.multiFuse(valid, tol)
            if _is_valid_solid(cand) and cand.Volume >= body.Volume * 0.95:
                return _safe_remove_splitter(cand)
        except Exception:
            continue

    # 2. フォールバック: 15個ずつのバッチ結合
    acc = body
    leftovers = []
    batch_size = 15
    total = len(valid)

    for start in range(0, total, batch_size):
        batch = valid[start:start + batch_size]
        if progress_cb:
            pct = 62 + int(26 * (start / float(max(1, total))))
            progress_cb(pct, translate_text("背面の粒状突起を結合中...", lang))

        merged_batch = False
        for tol in (1e-3, 1e-2):
            try:
                cand = acc.multiFuse(batch, tol)
                if _is_valid_solid(cand) and cand.Volume >= acc.Volume * 0.95:
                    acc = cand
                    merged_batch = True
                    break
            except Exception:
                continue

        if not merged_batch:
            for b in batch:
                ok = False
                for tol in (None, 1e-3, 1e-2):
                    try:
                        cand = acc.fuse(b, tol) if tol is not None else acc.fuse(b)
                        if _is_valid_solid(cand) and cand.Volume >= acc.Volume * 0.95:
                            acc = cand
                            ok = True
                            break
                    except Exception:
                        continue
                if not ok:
                    leftovers.append(b)

    if leftovers:
        return Part.makeCompound([acc] + leftovers)
    return _safe_remove_splitter(acc)


class StarfishDialog(TranslatedDialog):
    """ヒトデ設計ダイアログ"""
    def __init__(self, parent=None):
        super(StarfishDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("3D Starfish Generator" if is_en else "ヒトデ作成")
        self.resize(420, 350)

        layout = QtWidgets.QFormLayout(self)

        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(20.0, 300.0)
        self.spin_size.setSingleStep(5.0)
        self.spin_size.setDecimals(1)
        self.spin_size.setValue(80.0)
        self.spin_size.setSuffix(" mm")

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "標準ヒトデ (滑らかな一体ボディ・自然な丸み)",
            "モミジガイ風 (シャープで平たい星型)",
            "コブヒトデ風 (肉厚・立体的なコブ付き)"
        ])

        self.spin_arms = QtWidgets.QSpinBox()
        self.spin_arms.setRange(5, 12)
        self.spin_arms.setValue(5)
        self.spin_arms.setSuffix(" 本" if not is_en else " arms")

        self.spin_sway = QtWidgets.QDoubleSpinBox()
        self.spin_sway.setRange(0.0, 20.0)
        self.spin_sway.setSingleStep(2.0)
        self.spin_sway.setValue(4.0)
        self.spin_sway.setSuffix(" %")

        self.chk_bumps = QtWidgets.QCheckBox(
            "Add organic tubercles (bumps) along arms"
            if is_en
            else "背骨と側面に大小の粒状突起（イボ）を付ける"
        )
        self.chk_bumps.setChecked(True)

        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems([
            "コーラルオレンジ (定番)",
            "オーシャンブルー (アオヒトデ風)",
            "サンドベージュ (乾燥ヒトデ風)",
            "ルビーレッド"
        ])

        layout.addRow(
            "<b>Overall Diameter:</b>" if is_en else "<b>全体の大きさ (外接直径):</b>",
            self.spin_size
        )
        layout.addRow(
            "<b>Species / Shape:</b>" if is_en else "<b>ヒトデの種類:</b>",
            self.combo_type
        )
        layout.addRow(
            "<b>Number of Arms:</b>" if is_en else "<b>腕の本数:</b>",
            self.spin_arms
        )
        layout.addRow(
            "<b>Arm Wave (Organic Curve):</b>" if is_en else "<b>腕のうねり具合:</b>",
            self.spin_sway
        )
        layout.addRow("", self.chk_bumps)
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
            "style": int(self.combo_type.currentIndex()),
            "n_arms": int(self.spin_arms.value()),
            "sway_pct": float(self.spin_sway.value()),
            "with_bumps": bool(self.chk_bumps.isChecked()),
            "color_idx": int(self.combo_color.currentIndex()),
        }


class Tool_MakeStarfish:
    def GetResources(self):
        icon_path = resolve_icon_path(
            __file__, "starfish.png", "starfish.jpg", fallback="dangomushi.png"
        )
        return {
            "Pixmap": icon_path,
            "MenuText": "ヒトデの作成",
            "ToolTip": "腕と中央が一体化した自然なシルエットのヒトデ（完全中実ソリッド）を生成します",
        }

    def _prepare_arms_meta(self, n_arms, arm_len, sway_ratio):
        """各腕の方向ベクトルとわずかな有機的うねり係数を事前計算"""
        arms = []
        base_sway = arm_len * 0.11 * sway_ratio
        # 機械的になりすぎないよう腕ごとに自然な揺らぎ方向を設定（sway=0時は完全対称）
        for k in range(n_arms):
            ang = (2.0 * math.pi * k) / float(n_arms) + (math.pi * 0.5)
            ux = math.cos(ang)
            uy = math.sin(ang)
            vx = -uy
            vy = ux
            wave_sign = math.sin(k * 2.3 + 0.6) if n_arms >= 5 else 1.0
            arms.append((ux, uy, vx, vy, base_sway * wave_sign))
        return arms

    def _star_sdf(self, x, y, arms_meta, arm_len, r_root, r_tip, alpha):
        """
        全腕のテーパーカプセル距離を LogSumExp で滑らかに合成した符号付き距離関数。
        d < 0 がヒトデ内部、d = 0 が外周輪郭。
        中央に丸い別パーツを作らず、谷間の水かきカーブと背骨の稜線を一体で表現する。
        """
        d_list = []
        for (ux, uy, vx, vy, sway_amp) in arms_meta:
            xl = x * ux + y * uy
            yl = x * vx + y * vy

            t = xl / arm_len
            if t < 0.0:
                t = 0.0
            elif t > 1.0:
                t = 1.0

            # 腕の緩やかな横うねり
            y_curve = sway_amp * math.sin(math.pi * t) * t
            dx = xl - (t * arm_len)
            dy = yl - y_curve
            dist = math.sqrt(dx * dx + dy * dy)

            # 根元から先端にかけて直線?わずかに引き締まるテーパー半径
            rad = r_root * ((1.0 - t) ** 1.06) + r_tip * t
            d_list.append(dist - rad)

        # オーバーフロー防止の LogSumExp 計算
        d_min = min(d_list)
        acc = 0.0
        for d in d_list:
            diff = alpha * (d - d_min)
            if diff < 50.0:
                acc += math.exp(-diff)
        return d_min - (math.log(max(1e-12, acc)) / alpha)

    def _find_contour_radius(self, theta, target_d, r_max_search, arms_meta, arm_len, r_root, r_tip, alpha):
        """原点から角度 theta 方向へレイキャストし、SDF == target_d となる半径を二分探索"""
        ca = math.cos(theta)
        sa = math.sin(theta)
        lo = 0.0
        hi = r_max_search

        for _ in range(18):
            mid = 0.5 * (lo + hi)
            val = self._star_sdf(mid * ca, mid * sa, arms_meta, arm_len, r_root, r_tip, alpha)
            if val < target_d:
                lo = mid
            else:
                hi = mid
        return max(0.08, 0.5 * (lo + hi))

    def _surface_z_at(self, x, y, v_max, max_h, dome_exp, arms_meta, arm_len, r_root, r_tip, alpha):
        """任意座標 (x, y) におけるヒトデ背面の正確な高さ Z を算出"""
        d = self._star_sdf(x, y, arms_meta, arm_len, r_root, r_tip, alpha)
        v = max(0.0, -d)
        if v <= 0.0 or v_max <= 1e-6:
            return 0.0
        ratio = min(1.0, v / v_max)
        return max_h * (ratio ** dome_exp)

    def _build_body_loft(self, n_arms, arms_meta, arm_len, r_root, r_tip, alpha, max_h, dome_exp):
        """底面 Z=0 から頂点まで連続する水平等高線ワイヤー群を一括ロフトして一体ボディを生成"""
        d_center = self._star_sdf(0.0, 0.0, arms_meta, arm_len, r_root, r_tip, alpha)
        v_max = max(1.0, -d_center)
        r_max_search = arm_len + r_root + 12.0

        # 1周あたりのサンプル数（5本腕で70点、12本腕で120点）
        pts_per_arm = 14 if n_arms <= 7 else 10
        n_theta = n_arms * pts_per_arm
        thetas = [(2.0 * math.pi * j) / float(n_theta) for j in range(n_theta)]

        # 高さ方向に15層（底面フチは密に、頂上まで滑らかに丸く立ち上げる）
        n_layers = 15
        bspline_wires = []
        poly_wires = []

        for i in range(n_layers + 1):
            # 最上層は 0.990 で小さな滑らかリングとして閉じる
            s = (i / float(n_layers)) * 0.975
            z_norm = math.sin(0.5 * math.pi * s)
            z_val = max_h * z_norm

            # z_norm = (v / v_max)^dome_exp を逆算して対応する SDF 閾値 v を決定
            v_target = v_max * (z_norm ** (1.0 / dome_exp))
            v_target = min(v_target, v_max * 0.985)
            d_target = -v_target

            pts = []
            for th in thetas:
                rad = self._find_contour_radius(
                    th, d_target, r_max_search, arms_meta, arm_len, r_root, r_tip, alpha
                )
                pts.append(FreeCAD.Vector(rad * math.cos(th), rad * math.sin(th), z_val))

            # 滑らかな周期 BSpline ワイヤーとフォールバック用ポリゴンワイヤーを作成
            poly_pts = pts + [pts[0]]
            poly_wires.append(Part.makePolygon(poly_pts))
            try:
                bs = Part.BSplineCurve()
                bs.interpolate(pts, PeriodicFlag=True)
                bspline_wires.append(Part.Wire([bs.toShape()]))
            except Exception:
                bspline_wires.append(Part.makePolygon(poly_pts))

        # 1. 最優先: 滑らかな BSpline ロフト（ruled=False）
        for wires, ruled in (
            (bspline_wires, False),
            (bspline_wires, True),
            (poly_wires, True),
        ):
            try:
                loft = Part.makeLoft(wires, True, ruled)
                if _is_valid_solid(loft):
                    return _safe_remove_splitter(loft), v_max
            except Exception:
                continue

        raise RuntimeError(translate_text("ヒトデ本体のロフトソリッド生成に失敗しました。", get_language()))

    def _build_surface_bumps(
        self, n_arms, arms_meta, arm_len, r_root, r_tip, alpha,
        max_h, dome_exp, v_max, bump_mul, width_scale
    ):
        """
        背骨に沿った大イボ＋両脇の中小イボ＋中央リングイボを、
        正確な表面高さに合わせて配置する。
        """
        bumps = []

        def _add_bump(bx, by, rad_b, embed_ratio=0.52):
            if rad_b < 0.30:
                return
            d_here = self._star_sdf(bx, by, arms_meta, arm_len, r_root, r_tip, alpha)
            # 輪郭から十分内側にある位置のみ配置（はみ出し・底面突き抜け防止）
            if -d_here < rad_b * 0.65:
                return
            z_surf = self._surface_z_at(
                bx, by, v_max, max_h, dome_exp, arms_meta, arm_len, r_root, r_tip, alpha
            )
            cz = z_surf - rad_b * embed_ratio
            if cz <= rad_b * 0.15:
                return
            bumps.append(Part.makeSphere(rad_b, FreeCAD.Vector(bx, by, cz)))

        # 1. 中央付近の小リング（背骨同士が集まる中心部になじむ自然な粒群）
        r_center_ring = max(3.2, r_root * 0.68)
        r_mid_b = max(0.75, 1.55 * bump_mul * width_scale)
        _add_bump(0.0, 0.0, r_mid_b * 0.95, embed_ratio=0.56)
        for k in range(n_arms):
            ang = (2.0 * math.pi * k) / float(n_arms) + (math.pi * 0.5) + (math.pi / float(n_arms))
            _add_bump(
                r_center_ring * math.cos(ang),
                r_center_ring * math.sin(ang),
                r_mid_b * 0.78,
                embed_ratio=0.55,
            )

        # 2. 各腕の背骨ライン（大イボ）と左右の側面ライン（中小イボ）
        main_ts = (0.16, 0.30, 0.44, 0.58, 0.72, 0.85)
        side_ts = (0.23, 0.38, 0.53, 0.68, 0.81)

        for (ux, uy, vx, vy, sway_amp) in arms_meta:
            # 背骨ライン（中央から先端に向かってサイズ漸減）
            for t in main_ts:
                xl = t * arm_len
                yl = sway_amp * math.sin(math.pi * t) * t
                px = xl * ux + yl * vx
                py = xl * uy + yl * vy

                r_main = max(0.55, (2.25 - 1.35 * t) * bump_mul * width_scale)
                _add_bump(px, py, r_main, embed_ratio=0.54)

            # 両脇の小イボ列（背骨の合間に千鳥配置）
            for t in side_ts:
                xl = t * arm_len
                y_center = sway_amp * math.sin(math.pi * t) * t
                arm_rad_here = r_root * ((1.0 - t) ** 1.06) + r_tip * t
                side_off = arm_rad_here * 0.52
                r_side = max(0.42, (1.28 - 0.70 * t) * bump_mul * width_scale)

                for sy in (-1.0, 1.0):
                    yl = y_center + sy * side_off
                    px = xl * ux + yl * vx
                    py = xl * uy + yl * vy
                    _add_bump(px, py, r_side, embed_ratio=0.56)

        return bumps

    def create_starfish(self, vals, lang="日本語"):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("StarfishDesign")
        doc.openTransaction("CreateStarfish")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ヒトデの作成", lang),
                    initial_text=translate_text("一体型星型プロファイルを計算中...", lang),
                )

                n_arms = vals["n_arms"]
                style = vals["style"]
                sway_ratio = vals["sway_pct"] / 100.0

                # 腕本数が増えたときに谷間が潰れないよう幅とブレンド半径を自動補正
                width_scale = (5.0 / float(max(5, n_arms))) ** 0.65

                # スタイル設定: (腕長, 根元半径, 先端半径, ブレンド係数alpha, 最大高H, 断面丸み指数, コブ倍率)
                style_cfg = {
                    0: (37.5, 7.2 * width_scale, 2.0 * width_scale, 0.25 / width_scale, 9.6,  0.55, 1.00),  # 標準ヒトデ
                    1: (39.0, 7.5 * width_scale, 1.3 * width_scale, 0.28 / width_scale, 6.4,  0.50, 0.72),  # モミジガイ風
                    2: (35.5, 8.0 * width_scale, 2.5 * width_scale, 0.22 / width_scale, 12.6, 0.58, 1.38),  # コブヒトデ風
                }
                arm_len, r_root, r_tip, alpha, max_h, dome_exp, bump_mul = style_cfg.get(
                    style, style_cfg[0]
                )

                arms_meta = self._prepare_arms_meta(n_arms, arm_len, sway_ratio)

                bar.update(25, translate_text("滑らかな一体ボディをロフト成形中...", lang))
                body_shape, v_max = self._build_body_loft(
                    n_arms, arms_meta, arm_len, r_root, r_tip, alpha, max_h, dome_exp
                )

                if vals["with_bumps"]:
                    bar.update(55, translate_text("背面の粒状突起（イボ）を配置中...", lang))
                    bumps = self._build_surface_bumps(
                        n_arms, arms_meta, arm_len, r_root, r_tip, alpha,
                        max_h, dome_exp, v_max, bump_mul, width_scale
                    )
                    bar.update(62, translate_text("背面の粒状突起を結合中...", lang))
                    body_shape = _fuse_bumps_batched(body_shape, bumps, progress_cb=bar.update, lang=lang)

                bar.update(92, translate_text("指定サイズへスケーリング・配置中...", lang))
                target_size = max(10.0, float(vals["size"]))
                bb = body_shape.BoundBox
                cur_dia = max(bb.XLength, bb.YLength)
                if cur_dia > 1e-6:
                    sc = target_size / cur_dia
                    if abs(sc - 1.0) > 1e-4:
                        mat = FreeCAD.Matrix()
                        mat.scale(sc, sc, sc)
                        body_shape = body_shape.transformGeometry(mat)

                bb2 = body_shape.BoundBox
                body_shape.translate(
                    FreeCAD.Vector(
                        -0.5 * (bb2.XMin + bb2.XMax),
                        -0.5 * (bb2.YMin + bb2.YMax),
                        -bb2.ZMin,
                    )
                )

                colors = [
                    (0.88, 0.44, 0.26),  # コーラルオレンジ
                    (0.18, 0.48, 0.84),  # オーシャンブルー
                    (0.86, 0.78, 0.62),  # サンドベージュ
                    (0.76, 0.20, 0.26),  # ルビーレッド
                ]
                col = colors[vals["color_idx"] % len(colors)]

                obj = doc.addObject("Part::Feature", f"Starfish_{n_arms}arms_{int(round(target_size))}mm")
                obj.Shape = body_shape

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
            FreeCAD.Console.PrintError(f"MakeStarfish error: {e}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create starfish:\n{e}"
                if lang == "English"
                else f"ヒトデの生成中にエラーが発生しました:\n{e}"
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
        dlg = StarfishDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()
        self.create_starfish(vals, lang=lang)


FreeCADGui.addCommand("Ring_MakeStarfish", Tool_MakeStarfish())
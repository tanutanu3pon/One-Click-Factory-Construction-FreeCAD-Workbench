# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/MakePinecone.py
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language


GOLDEN_ANGLE_DEG = 137.50776405003785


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


def _fuse_solids_batched(core, scale_list, progress_cb=None, lang="日本語"):
    """
    大量の鱗片ソリッドをバッチ単位で高速・確実にコアへ統合する。
    """
    valid_scales = [s for s in scale_list if _is_valid_solid(s)]
    if not valid_scales:
        return core

    # 1. まず一括 multiFuse を試行（最速）
    for tol in (1e-3, 1e-2):
        try:
            cand = core.multiFuse(valid_scales, tol)
            if _is_valid_solid(cand) and cand.Volume >= core.Volume * 0.95:
                return _safe_remove_splitter(cand)
        except Exception:
            continue

    # 2. フォールバック: 12枚ずつのバッチ multiFuse
    acc = core
    leftovers = []
    batch_size = 12
    total = len(valid_scales)

    for start in range(0, total, batch_size):
        batch = valid_scales[start:start + batch_size]
        if progress_cb:
            pct = 55 + int(32 * (start / float(max(1, total))))
            progress_cb(pct, translate_text("鱗片を中央コアへ順次統合中...", lang))

        batch_ok = False
        for tol in (1e-3, 1e-2):
            try:
                cand = acc.multiFuse(batch, tol)
                if _is_valid_solid(cand) and cand.Volume >= acc.Volume * 0.95:
                    acc = cand
                    batch_ok = True
                    break
            except Exception:
                continue

        if not batch_ok:
            for sc in batch:
                merged = False
                for tol in (None, 1e-3, 1e-2):
                    try:
                        cand = acc.fuse(sc, tol) if tol is not None else acc.fuse(sc)
                        if _is_valid_solid(cand) and cand.Volume >= acc.Volume * 0.95:
                            acc = cand
                            merged = True
                            break
                    except Exception:
                        continue
                if not merged:
                    leftovers.append(sc)

    if leftovers:
        return Part.makeCompound([acc] + leftovers)
    return _safe_remove_splitter(acc)


class PineconeDialog(TranslatedDialog):
    """松ぼっくり（フィボナッチ螺旋）設計ダイアログ"""
    def __init__(self, parent=None):
        super(PineconeDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("3D Pinecone Generator" if is_en else "松ぼっくり作成")
        self.resize(420, 340)

        layout = QtWidgets.QFormLayout(self)

        self.spin_height = QtWidgets.QDoubleSpinBox()
        self.spin_height.setRange(20.0, 250.0)
        self.spin_height.setSingleStep(5.0)
        self.spin_height.setDecimals(1)
        self.spin_height.setValue(65.0)
        self.spin_height.setSuffix(" mm")

        self.combo_open = QtWidgets.QComboBox()
        self.combo_open.addItems([
            "半開き (標準・バランス型)",
            "全開 (乾燥・華やかな広がり)",
            "閉じ気味 (若い松ぼっくり・卵型)"
        ])

        self.spin_count = QtWidgets.QSpinBox()
        self.spin_count.setRange(35, 90)
        self.spin_count.setSingleStep(5)
        self.spin_count.setValue(55)
        self.spin_count.setSuffix(" 枚" if not is_en else " scales")

        self.chk_flat_base = QtWidgets.QCheckBox(
            "Flatten bottom for stable standing / 3D printing"
            if is_en
            else "底面を平らにして自立・3Dプリントしやすくする"
        )
        self.chk_flat_base.setChecked(True)

        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems([
            "ウォームブラウン (定番マツボックリ)",
            "ダークウッド (濃いこげ茶)",
            "シャンパンゴールド (オーナメント風)",
            "スノーホワイト"
        ])

        layout.addRow(
            "<b>Overall Height:</b>" if is_en else "<b>全体の大きさ (全高):</b>",
            self.spin_height
        )
        layout.addRow(
            "<b>Opening Style:</b>" if is_en else "<b>傘の開き具合:</b>",
            self.combo_open
        )
        layout.addRow(
            "<b>Number of Scales:</b>" if is_en else "<b>鱗片の枚数 (密度):</b>",
            self.spin_count
        )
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

    def get_values(self):
        return {
            "height": float(self.spin_height.value()),
            "open_style": int(self.combo_open.currentIndex()),
            "n_scales": int(self.spin_count.value()),
            "flat_base": bool(self.chk_flat_base.isChecked()),
            "color_idx": int(self.combo_color.currentIndex()),
        }


class Tool_MakePinecone:
    def GetResources(self):
        icon_path = resolve_icon_path(
            __file__, "pinecone.png", "pinecone.jpg", fallback="donguri.png"
        )
        return {
            "Pixmap": icon_path,
            "MenuText": "松ぼっくりの作成",
            "ToolTip": "黄金角（フィボナッチ螺旋）で鱗片を配置した松ぼっくりの完全ソリッドを生成します",
        }

    def _core_radius_at(self, t, max_r):
        """高さ正規化座標 t (0.0=底 .. 1.0=頂点) に対する中央コアの半径"""
        t_c = max(0.0, min(1.0, float(t)))
        # 下膨れの卵?松ぼっくり断面カーブ
        val = (t_c ** 0.55) * ((1.0 - t_c) ** 0.72)
        # 最大値は約 0.43 付近で発生するため正規化
        return max_r * (val / 0.425)

    def _build_core_solid(self, core_h, max_r):
        """すべての鱗片をしっかり支える卵型の中央コアを360度回転体で生成"""
        n_pts = 20
        pts = [FreeCAD.Vector(0.0, 0.0, 0.0)]
        for i in range(1, n_pts):
            t = i / float(n_pts)
            r = max(0.4, self._core_radius_at(t, max_r))
            z = core_h * t
            pts.append(FreeCAD.Vector(r, 0.0, z))
        pts.append(FreeCAD.Vector(0.0, 0.0, core_h))
        pts.append(FreeCAD.Vector(0.0, 0.0, 0.0))

        face = Part.Face(Part.makePolygon(pts))
        return face.revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)

    def _make_oct_wire(self, x, z_c, half_w, half_t):
        """鱗片の断面となる8角（角丸ひし形風）閉ポリゴンワイヤー"""
        hw = max(0.15, float(half_w))
        ht = max(0.12, float(half_t))
        pts = [
            FreeCAD.Vector(x, -hw, z_c),
            FreeCAD.Vector(x, -hw * 0.65, z_c + ht * 0.75),
            FreeCAD.Vector(x, 0.0, z_c + ht),
            FreeCAD.Vector(x, hw * 0.65, z_c + ht * 0.75),
            FreeCAD.Vector(x, hw, z_c),
            FreeCAD.Vector(x, hw * 0.65, z_c - ht * 0.75),
            FreeCAD.Vector(x, 0.0, z_c - ht),
            FreeCAD.Vector(x, -hw * 0.65, z_c - ht * 0.75),
        ]
        pts.append(pts[0])
        return Part.makePolygon(pts)

    def _build_single_scale(self, length, width, thick, curl_z):
        """
        +X方向に伸びる1枚の鱗片ソリッド（盾状の先端とわずかな上向き反り付き）。
        全断面を同じ8頂点ポリゴンで ruled=True ロフトするため高速・破綻ゼロ。
        """
        hw = width * 0.5
        ht = thick * 0.5
        # 根元を x = -0.35*length まで延長し、中央コア内部へ確実に食い込ませる
        stations = [
            (-length * 0.35, 0.0,          hw * 0.42, ht * 0.75),
            (length * 0.15,  curl_z * 0.05, hw * 0.68, ht * 0.88),
            (length * 0.62,  curl_z * 0.38, hw * 1.00, ht * 1.05),
            (length * 0.88,  curl_z * 0.78, hw * 0.86, ht * 1.15),
            (length * 1.00,  curl_z * 1.00, hw * 0.24, ht * 0.45),
        ]
        wires = [self._make_oct_wire(x, zc, w, t) for (x, zc, w, t) in stations]
        return Part.makeLoft(wires, True, True)

    def create_pinecone(self, vals, lang="日本語"):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("PineconeDesign")
        doc.openTransaction("CreatePinecone")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("松ぼっくり作成", lang),
                    initial_text=translate_text("中央コアとフィボナッチ螺旋を計算中...", lang),
                )

                n_scales = vals["n_scales"]
                open_style = vals["open_style"]

                # 内部基準高さ 60mm で安定造形し、最後に指定サイズへ厳密スケーリング
                core_h = 56.0
                # 開き具合パラメータ: (コア最大半径, 鱗片基準長, 鱗片基準幅, 根元仰角deg, 頂点仰角deg, 先端反り係数)
                style_cfg = {
                    0: (11.5, 16.5, 12.2, 16.0, 74.0, 0.18),  # 半開き (標準)
                    1: (11.0, 19.5, 13.0,  2.0, 62.0, 0.24),  # 全開
                    2: (12.0, 14.5, 12.4, 42.0, 82.0, 0.12),  # 閉じ気味
                }
                core_max_r, base_len, base_w, elev_bot, elev_top, curl_k = style_cfg.get(
                    open_style, style_cfg[0]
                )

                # 枚数が多いほど各鱗片をわずかにスリム化して密度感を整える
                density_mul = (55.0 / float(max(30, n_scales))) ** 0.35
                base_w *= density_mul
                base_thick = max(2.2, 4.2 * density_mul)

                core_solid = self._build_core_solid(core_h, core_max_r)
                scale_solids = []

                for i in range(n_scales):
                    if i % 5 == 0:
                        pct = 10 + int(40 * (i / float(max(1, n_scales))))
                        bar.update(pct, translate_text("黄金角で鱗片を配置生成中...", lang))

                    # 正規化高さ t（上下端の極端な重なりを避け 0.06 .. 0.96 に分布）
                    u = i / float(max(1, n_scales - 1))
                    t = 0.06 + 0.90 * (u ** 0.95)
                    z_pos = core_h * t
                    r_core_here = self._core_radius_at(t, core_max_r)

                    # 中腹（t≒0.38）で最大、底・頂点へ向かって小さくなる自然なサイズ分布
                    size_env = 0.42 + 0.68 * math.sin(math.pi * (t ** 0.82))
                    s_len = max(4.5, base_len * size_env)
                    s_w = max(3.6, base_w * (0.55 + 0.50 * size_env))
                    s_t = max(1.8, base_thick * (0.65 + 0.40 * size_env))
                    curl_z = s_len * curl_k

                    scale_shp = self._build_single_scale(s_len, s_w, s_t, curl_z)

                    # 黄金角 137.507764° ずつ回転
                    azim_deg = (i * GOLDEN_ANGLE_DEG) % 360.0
                    azim_rad = math.radians(azim_deg)
                    # 底から頂点に向かって徐々に上向きに立ち上がる仰角
                    elev_deg = elev_bot + (elev_top - elev_bot) * (t ** 1.15)

                    # 剛体回転（ローカル +X を仰角 elev だけ持ち上げ、Z軸周りに方位角 azim 回転）
                    rot_pitch = FreeCAD.Rotation(FreeCAD.Vector(0.0, 1.0, 0.0), -elev_deg)
                    rot_yaw = FreeCAD.Rotation(FreeCAD.Vector(0.0, 0.0, 1.0), azim_deg)
                    rot_total = rot_yaw.multiply(rot_pitch)

                    # 鱗片の付け根をコア表面のやや内側（0.72倍半径）へ配置
                    r_anchor = r_core_here * 0.72
                    pos = FreeCAD.Vector(
                        r_anchor * math.cos(azim_rad),
                        r_anchor * math.sin(azim_rad),
                        z_pos,
                    )
                    scale_shp.Placement = FreeCAD.Placement(pos, rot_total)
                    scale_solids.append(scale_shp)

                bar.update(55, translate_text("中央コアと全鱗片を単一ソリッドへ統合中...", lang))
                cone_shape = _fuse_solids_batched(core_solid, scale_solids, progress_cb=bar.update, lang=lang)

                # 自立・3Dプリント用の底面フラットカット
                if vals["flat_base"]:
                    bar.update(88, translate_text("底面をフラットに整えています...", lang))
                    bb_raw = cone_shape.BoundBox
                    cut_z = bb_raw.ZMin + bb_raw.ZLength * 0.055
                    cut_w = max(bb_raw.XLength, bb_raw.YLength) + 20.0
                    cut_h = max(5.0, (cut_z - bb_raw.ZMin) + 10.0)
                    bot_box = Part.makeBox(
                        cut_w, cut_w, cut_h,
                        FreeCAD.Vector(bb_raw.XMin - 10.0, bb_raw.YMin - 10.0, cut_z - cut_h),
                    )
                    try:
                        cut_res = cone_shape.cut(bot_box)
                        if _is_valid_solid(cut_res):
                            cone_shape = _safe_remove_splitter(cut_res)
                    except Exception:
                        pass

                bar.update(94, translate_text("指定サイズへスケーリング・配置中...", lang))
                target_h = max(10.0, float(vals["height"]))
                bb = cone_shape.BoundBox
                if bb.ZLength > 1e-6:
                    sc = target_h / bb.ZLength
                    if abs(sc - 1.0) > 1e-4:
                        mat = FreeCAD.Matrix()
                        mat.scale(sc, sc, sc)
                        cone_shape = cone_shape.transformGeometry(mat)

                bb2 = cone_shape.BoundBox
                cone_shape.translate(
                    FreeCAD.Vector(
                        -0.5 * (bb2.XMin + bb2.XMax),
                        -0.5 * (bb2.YMin + bb2.YMax),
                        -bb2.ZMin,
                    )
                )

                colors = [
                    (0.54, 0.34, 0.18),  # ウォームブラウン
                    (0.32, 0.20, 0.12),  # ダークウッド
                    (0.84, 0.68, 0.30),  # シャンパンゴールド
                    (0.94, 0.95, 0.97),  # スノーホワイト
                ]
                col = colors[vals["color_idx"] % len(colors)]

                obj = doc.addObject("Part::Feature", f"Pinecone_{int(round(target_h))}mm")
                obj.Shape = cone_shape

                vo = getattr(obj, "ViewObject", None)
                if vo is not None:
                    vo.ShapeColor = col
                    vo.DisplayMode = "Shaded"
                    try:
                        vo.Deviation = 0.08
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
            FreeCAD.Console.PrintError(f"MakePinecone error: {e}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create pinecone:\n{e}"
                if lang == "English"
                else f"松ぼっくりの生成中にエラーが発生しました:\n{e}"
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
        dlg = PineconeDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()
        self.create_pinecone(vals, lang=lang)


FreeCADGui.addCommand("Ring_MakePinecone", Tool_MakePinecone())
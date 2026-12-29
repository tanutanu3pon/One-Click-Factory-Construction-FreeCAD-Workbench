# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeTentStake.py
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language


def _exec_dialog(dlg):
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _safe_cut_seq(base, cutters):
    res = base
    for c in cutters:
        if c is None or c.isNull():
            continue
        try:
            cand = res.cut(c)
            if cand is not None and not cand.isNull() and cand.Volume > 1e-4:
                res = cand
        except Exception:
            pass
    return res


def _safe_fuse_seq(base, parts):
    res = base
    for p in parts:
        if p is None or p.isNull():
            continue
        try:
            cand = res.fuse(p)
            if cand is not None and not cand.isNull():
                res = cand
        except Exception:
            pass
    return res


def _ground_z(shape):
    bb = shape.BoundBox
    sc = shape.copy()
    sc.translate(FreeCAD.Vector(0.0, 0.0, -bb.ZMin))
    return sc


def _make_spin(val, mn, mx, step=1.0, suffix=" mm"):
    sb = QtWidgets.QDoubleSpinBox()
    sb.setRange(mn, mx)
    sb.setSingleStep(step)
    sb.setValue(val)
    if suffix:
        sb.setSuffix(suffix)
    return sb


def _finalize_doc(doc, items, view_mode="Shaded"):
    for shp, name, color in items:
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shp
        if hasattr(obj, "ViewObject") and obj.ViewObject:
            obj.ViewObject.ShapeColor = color
            obj.ViewObject.DisplayMode = view_mode
    doc.recompute()
    if FreeCADGui.activeView():
        FreeCADGui.activeView().viewAxometric()
        FreeCADGui.activeView().fitAll()


class TentStakeDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(TentStakeDialog, self).__init__(parent)
        self.setWindowTitle("砂浜・雪上用 高強度樹脂テントペグの設計")
        self.resize(440, 320)
        layout = QtWidgets.QFormLayout(self)
        self.combo_prof = QtWidgets.QComboBox()
        self.combo_prof.addItems([
            "強化V字断面ペグ (中央補強リブ付・サポート不要)",
            "強化T/Y字3翼断面ペグ (高剛性・硬土/雪向け)",
        ])
        self.spin_len = _make_spin(200.0, 120.0, 280.0, 5.0)
        self.spin_w = _make_spin(26.0, 16.0, 42.0, 2.0)
        self.spin_t = _make_spin(5.5, 3.5, 9.0, 0.5)
        self.chk_holes = QtWidgets.QCheckBox("砂地グリップ穴をあける (強度最優先はOFF推奨)")
        self.chk_holes.setChecked(False)
        layout.addRow("ペグ断面形状:", self.combo_prof)
        layout.addRow("ペグ全長 (L):", self.spin_len)
        layout.addRow("ブレード幅 (W):", self.spin_w)
        layout.addRow("肉厚 (樹脂向け厚肉):", self.spin_t)
        layout.addRow("", self.chk_holes)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "prof": int(self.combo_prof.currentIndex()),
            "l": float(self.spin_len.value()),
            "w": float(self.spin_w.value()),
            "t": float(self.spin_t.value()),
            "holes": bool(self.chk_holes.isChecked()),
        }


class Tool_MakeTentStake:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "tent_stake.png", "tent_stake.jpg", fallback="jig.png"),
            "MenuText": "砂浜・雪上用V字ペグ作成",
            "ToolTip": "樹脂造形向けに肉厚・先端中実スパイク・補強リブを備えた高強度V字／Y字テントペグを生成します",
        }

    def _build_shaft_profile(self, prof, L, W, T):
        """水平平置き（サポート不要・積層強度最適）の強化断面ソリッドを生成"""
        hw = W * 0.5
        if prof == 0:
            # 強化V字断面：底面フラット（密着性向上）＋厚肉V翼＋中央縦リブ
            wing_h = W * 0.40
            flat_hw = min(hw * 0.36, max(2.8, T * 0.55))
            rib_hw = max(1.8, T * 0.36)
            rib_h = min(wing_h + T * 0.65, T * 1.4 + wing_h * 0.52)
            v_in_z = T * 1.15
            pts = [
                FreeCAD.Vector(-1.0, -flat_hw, 0.0),
                FreeCAD.Vector(-1.0, flat_hw, 0.0),
                FreeCAD.Vector(-1.0, hw, wing_h),
                FreeCAD.Vector(-1.0, hw, wing_h + T),
                FreeCAD.Vector(-1.0, rib_hw, v_in_z),
                FreeCAD.Vector(-1.0, rib_hw, rib_h),
                FreeCAD.Vector(-1.0, -rib_hw, rib_h),
                FreeCAD.Vector(-1.0, -rib_hw, v_in_z),
                FreeCAD.Vector(-1.0, -hw, wing_h + T),
                FreeCAD.Vector(-1.0, -hw, wing_h),
                FreeCAD.Vector(-1.0, -flat_hw, 0.0),
            ]
            h_max = wing_h + T
        else:
            # 強化T/Y字3翼断面：広幅ベース翼＋厚肉中央背骨＋根元45°補強フィレット
            spine_hw = min(hw * 0.32, max(2.4, T * 0.56))
            h_max = max(W * 0.62, T * 2.5)
            fil = min(hw - spine_hw - 1.5, T * 0.85)
            pts = [
                FreeCAD.Vector(-1.0, -hw, 0.0),
                FreeCAD.Vector(-1.0, hw, 0.0),
                FreeCAD.Vector(-1.0, hw, T),
                FreeCAD.Vector(-1.0, spine_hw + fil, T),
                FreeCAD.Vector(-1.0, spine_hw, T + fil),
                FreeCAD.Vector(-1.0, spine_hw, h_max),
                FreeCAD.Vector(-1.0, -spine_hw, h_max),
                FreeCAD.Vector(-1.0, -spine_hw, T + fil),
                FreeCAD.Vector(-1.0, -(spine_hw + fil), T),
                FreeCAD.Vector(-1.0, -hw, T),
                FreeCAD.Vector(-1.0, -hw, 0.0),
            ]

        shaft = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(L + 2.0, 0.0, 0.0))
        return shaft, h_max

    def _build(self, v, bar, lang):
        prof, L, W, T = v["prof"], v["l"], v["w"], v["t"]
        hw = W * 0.5

        head_l = 18.0
        recess = min(3.2, W * 0.12)
        neck_hw = hw - recess
        tip_l = min(44.0, max(26.0, L * 0.24))
        body_l = L - tip_l
        tip_hw = max(2.4, T * 0.45)

        bar.update(25, translate_text("強化リブ断面シャンクを成形中...", lang))
        shaft, h_max = self._build_shaft_profile(prof, L, W, T)

        # 1. ハンマー打撃ヘッド（中実ブロック）
        head_blk = Part.makeBox(head_l + 1.0, W + 4.0, h_max, FreeCAD.Vector(-1.0, -(hw + 2.0), 0.0))
        # 2. 先端中実スパイクコア（先端手前10mmから中実充填し、薄翼折れを防止）
        tip_solid_x0 = max(head_l + 24.0, body_l - 10.0)
        tip_core = Part.makeBox(
            (L + 1.0) - tip_solid_x0, W + 2.0, h_max,
            FreeCAD.Vector(tip_solid_x0, -(hw + 1.0), 0.0),
        )
        raw_stake = _safe_fuse_seq(shaft, [head_blk, tip_core])

        bar.update(55, translate_text("中実テーパー先端とロープ掛け形状を成形中...", lang))
        # 3. 平面シルエット（XY面）との交差で左右完全対称なテーパー先端＆緩やかなロープ掛けを一体生成
        x_hook_s = head_l
        x_hook_b = head_l + 5.0
        x_hook_e = head_l + 18.0
        plan_pts = [
            FreeCAD.Vector(0.0, -(hw + 1.6), -1.0),
            FreeCAD.Vector(x_hook_s, -(hw + 1.6), -1.0),
            FreeCAD.Vector(x_hook_b, -neck_hw, -1.0),
            FreeCAD.Vector(x_hook_e, -hw, -1.0),
            FreeCAD.Vector(body_l, -hw, -1.0),
            FreeCAD.Vector(L, -tip_hw, -1.0),
            FreeCAD.Vector(L, tip_hw, -1.0),
            FreeCAD.Vector(body_l, hw, -1.0),
            FreeCAD.Vector(x_hook_e, hw, -1.0),
            FreeCAD.Vector(x_hook_b, neck_hw, -1.0),
            FreeCAD.Vector(x_hook_s, hw + 1.6, -1.0),
            FreeCAD.Vector(0.0, hw + 1.6, -1.0),
            FreeCAD.Vector(0.0, -(hw + 1.6), -1.0),
        ]
        plan_mask = Part.Face(Part.makePolygon(plan_pts)).extrude(FreeCAD.Vector(0.0, 0.0, h_max + 4.0))

        # 4. 側面シルエット（XZ面）との交差で先端の高さを頑丈な楔（くさび）状にテーパー成形
        tip_h = max(3.6, min(h_max * 0.45, T * 0.72))
        side_pts = [
            FreeCAD.Vector(-2.0, -(hw + 5.0), -1.0),
            FreeCAD.Vector(L + 2.0, -(hw + 5.0), -1.0),
            FreeCAD.Vector(L + 2.0, -(hw + 5.0), tip_h),
            FreeCAD.Vector(L, -(hw + 5.0), tip_h),
            FreeCAD.Vector(body_l, -(hw + 5.0), h_max + 0.5),
            FreeCAD.Vector(-2.0, -(hw + 5.0), h_max + 0.5),
            FreeCAD.Vector(-2.0, -(hw + 5.0), -1.0),
        ]
        side_mask = Part.Face(Part.makePolygon(side_pts)).extrude(FreeCAD.Vector(0.0, W + 10.0, 0.0))

        stake = raw_stake.common(plan_mask).common(side_mask)

        bar.update(80, translate_text("引き抜き用ロープ穴を加工中...", lang))
        # 5. ヘッド中実部内の引き抜き穴（周囲に十分な肉厚を確保）
        pull_r = min(3.4, W * 0.13)
        cutters = [
            Part.makeCylinder(
                pull_r, h_max + 4.0,
                FreeCAD.Vector(head_l * 0.56, 0.0, -2.0),
            )
        ]
        if v["holes"]:
            grip_r = min(2.6, W * 0.10)
            for frac in (0.42, 0.56, 0.70):
                xh = L * frac
                if xh < tip_solid_x0 - 8.0:
                    cutters.append(Part.makeCylinder(grip_r, h_max + 4.0, FreeCAD.Vector(xh, 0.0, -2.0)))

        stake = _safe_cut_seq(stake, cutters)
        suffix = "V_Heavy" if prof == 0 else "Y_Heavy"
        return [(_ground_z(stake), f"TentStake_{suffix}_{int(L)}mm", (0.94, 0.52, 0.14))]

    def Activated(self):
        lang = get_language()
        dlg = TentStakeDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeTentStake")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("砂浜・雪上用V字ペグ作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeTentStake error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('テントペグ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeTentStake", Tool_MakeTentStake())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Utility/Weight.py
import os
import FreeCAD
import FreeCADGui

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language, tr as _t


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


# unit_price は 1g あたりの参考単価（円）。相場で変動するため、ダイアログで変更できます。
MATERIALS = {
    "純金 (K24)": {"density": 19.32, "unit_price": 13500, "color": (1.0, 0.84, 0.0)},
    "18金 (K18)": {"density": 15.58, "unit_price": 10500, "color": (1.0, 0.80, 0.2)},
    "プラチナ (Pt950)": {"density": 20.37, "unit_price": 6000, "color": (0.9, 0.92, 0.95)},
    "シルバー (SV925)": {"density": 10.36, "unit_price": 200, "color": (0.85, 0.85, 0.9)},
    "PLA (3Dプリント樹脂)": {"density": 1.24, "unit_price": 3, "color": (0.4, 0.8, 0.4)},
    "ABS (3Dプリント樹脂)": {"density": 1.05, "unit_price": 3, "color": (0.8, 0.8, 0.8)},
    "TPU (軟質フィラメント)": {"density": 1.21, "unit_price": 5, "color": (0.2, 0.6, 1.0)},
    "ステンレス (SUS304)": {"density": 7.93, "unit_price": 10, "color": (0.7, 0.75, 0.8)},
    "真鍮 (Brass)": {"density": 8.50, "unit_price": 15, "color": (0.9, 0.75, 0.3)},
}


class WeightDialog(TranslatedDialog):
    def __init__(self, summary_label, raw_vol_cm3, is_compound, parent=None):
        super(WeightDialog, self).__init__(parent)
        self.mat_keys = list(MATERIALS.keys())

        self.setWindowTitle(_t("重量・コスト計算", "Weight & Cost Calculator"))
        self.resize(420, 300)

        layout = QtWidgets.QFormLayout(self)

        self.combo_mat = QtWidgets.QComboBox()
        self.combo_mat.addItems(self.mat_keys)
        self.combo_mat.setCurrentIndex(4)  # デフォルト: PLA

        # 単価（材質を選ぶと参考単価が入り、手入力で変更できる）
        self.spin_price = QtWidgets.QDoubleSpinBox()
        self.spin_price.setRange(0.0, 1000000.0)
        self.spin_price.setDecimals(1)
        self.spin_price.setSingleStep(1.0)
        self.spin_price.setSuffix(_t(" 円/g", " JPY/g"))
        self.spin_price.setToolTip(
            _t("参考単価です。最新の相場・購入価格を入力してください。", "Reference price. Enter the current market price.")
        )
        self._on_material_changed(self.combo_mat.currentIndex())
        self.combo_mat.currentIndexChanged.connect(self._on_material_changed)

        self.spin_infill = QtWidgets.QSpinBox()
        self.spin_infill.setRange(5, 100)
        self.spin_infill.setValue(100)
        self.spin_infill.setSuffix("%")

        self.chk_dedup = QtWidgets.QCheckBox(
            _t("Compound の重なり体積を補正する（二重計上防止）", "Deduplicate overlapping Compound volumes")
        )
        self.chk_dedup.setChecked(True)
        self.chk_dedup.setEnabled(bool(is_compound))

        self.chk_apply_color = QtWidgets.QCheckBox(
            _t("選択モデルに材質色を適用する", "Apply material color to selected objects")
        )
        self.chk_apply_color.setChecked(True)

        info_text = (
            f"{summary_label}  (Raw Vol: {raw_vol_cm3:,.3f} cm3"
            + (", Compound)" if is_compound else ")")
        )
        lbl_target = QtWidgets.QLabel(info_text)
        lbl_target.setWordWrap(True)

        layout.addRow(_t("対象モデル:", "Target:"), lbl_target)
        layout.addRow(_t("材質:", "Material:"), self.combo_mat)
        layout.addRow(_t("単価:", "Unit Price:"), self.spin_price)
        layout.addRow(_t("充填率 (Infill):", "Infill:"), self.spin_infill)
        layout.addRow("", self.chk_dedup)
        layout.addRow("", self.chk_apply_color)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _on_material_changed(self, idx):
        """選択した材質の参考単価を入力欄へ反映する"""
        if 0 <= idx < len(self.mat_keys):
            self.spin_price.setValue(float(MATERIALS[self.mat_keys[idx]]["unit_price"]))

    def get_values(self):
        idx = self.combo_mat.currentIndex()
        mat_key = self.mat_keys[idx] if 0 <= idx < len(self.mat_keys) else "PLA (3Dプリント樹脂)"
        return (
            mat_key,
            self.combo_mat.currentText(),
            self.spin_price.value(),
            self.spin_infill.value() / 100.0,
            self.chk_dedup.isChecked(),
            self.chk_apply_color.isChecked(),
        )


class Tool_Weight:
    def GetResources(self):
        icon_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "icons", "weight.png"
        ).replace('\\', '/')
        return {
            'Pixmap': icon_path,
            'MenuText': "重量・コスト計算",
            'ToolTip': "選択した3Dモデルの材質別重量と概算コストを計算します（Compound重複補正対応）"
        }

    def _is_partdesign_body(self, obj):
        return getattr(obj, "TypeId", "") == "PartDesign::Body"

    def _is_visible(self, obj):
        vo = getattr(obj, "ViewObject", None)
        return bool(getattr(vo, "Visibility", True))

    def _collect_target_objects(self, sel):
        """
        選択リストから Shape を持つオブジェクト（グループ内含む）を重複なく収集する。
        ・PartDesign::Body は中の Pad / Pocket を展開せず、完成形状だけを 1 個として数える
        ・グループ内の非表示オブジェクト（ブーリアンの元形状など）は数えない
        """
        objs = []
        seen = set()

        def _key(obj):
            doc = getattr(obj, "Document", None)
            return (getattr(doc, "Name", ""), getattr(obj, "Name", id(obj)))

        def _walk(obj):
            if obj is None:
                return
            key = _key(obj)
            if key in seen:
                return
            seen.add(key)

            children = getattr(obj, "Group", None)
            if children and not self._is_partdesign_body(obj):
                for child in children:
                    if self._is_visible(child):
                        _walk(child)
                return

            sh = getattr(obj, "Shape", None)
            if sh is not None and not sh.isNull():
                objs.append(obj)

        # Body と、その中の Pad などが同時に選択された場合は Body だけを数える
        for item in sel:
            if self._is_partdesign_body(item):
                for child in getattr(item, "Group", None) or []:
                    seen.add(_key(child))

        for item in sel:
            _walk(item)
        return objs

    def _raw_volume_mm3(self, shape):
        """重複補正なしの単純合算体積 (mm^3) を返す"""
        if shape.ShapeType == "Compound":
            solids = list(getattr(shape, "Solids", []))
            if solids:
                return sum(max(0.0, float(s.Volume)) for s in solids)
        return max(0.0, float(shape.Volume))

    def _estimate_compound_volume_by_sampling(self, solids, max_samples=24000, progress_cb=None):
        """
        multiFuse が失敗した Compound に対して、占有グリッドサンプリングで
        重なり部分を差し引いた実体積 (mm^3) を推定する。
        """
        valid_solids = [s for s in solids if s is not None and not s.isNull() and s.Volume > 0.0]
        if not valid_solids:
            return 0.0
        if len(valid_solids) == 1:
            return float(valid_solids[0].Volume)

        raw_sum = sum(float(s.Volume) for s in valid_solids)

        xmin = min(s.BoundBox.XMin for s in valid_solids)
        ymin = min(s.BoundBox.YMin for s in valid_solids)
        zmin = min(s.BoundBox.ZMin for s in valid_solids)
        xmax = max(s.BoundBox.XMax for s in valid_solids)
        ymax = max(s.BoundBox.YMax for s in valid_solids)
        zmax = max(s.BoundBox.ZMax for s in valid_solids)

        dx = xmax - xmin
        dy = ymax - ymin
        dz = zmax - zmin
        if dx <= 1e-6 or dy <= 1e-6 or dz <= 1e-6:
            return raw_sum

        bbox_vol = dx * dy * dz
        n_per_axis = max(10, min(32, int(round(max_samples ** (1.0 / 3.0)))))
        xs = [xmin + (i + 0.5) * dx / n_per_axis for i in range(n_per_axis)]
        ys = [ymin + (j + 0.5) * dy / n_per_axis for j in range(n_per_axis)]
        zs = [zmin + (k + 0.5) * dz / n_per_axis for k in range(n_per_axis)]

        solid_boxes = [(s, s.BoundBox) for s in valid_solids]
        inside_union = 0
        total_pts = 0
        tol = 1e-4

        for i, x in enumerate(xs):
            if progress_cb and i % 4 == 0:
                pct = 45 + int(40 * (i / float(max(1, n_per_axis))))
                progress_cb(pct, _t("重なりの体積を見積もっています...", "Estimating overlapping volume..."))
                QtWidgets.QApplication.processEvents()
            for y in ys:
                for z in zs:
                    total_pts += 1
                    pt = FreeCAD.Vector(x, y, z)
                    for s, bb in solid_boxes:
                        if (
                            bb.XMin <= x <= bb.XMax
                            and bb.YMin <= y <= bb.YMax
                            and bb.ZMin <= z <= bb.ZMax
                        ):
                            if s.isInside(pt, tol, False):
                                inside_union += 1
                                break

        if total_pts <= 0:
            return raw_sum

        union_vol = bbox_vol * (inside_union / float(total_pts))
        return min(raw_sum, max(0.0, union_vol))

    def _compute_deduplicated_volume_mm3(self, shape, progress_cb=None):
        """
        Compound 内の重なり合ったソリッドを統合した実体積 (mm^3) と
        補正方法（'exact_fuse' / 'sampled_union' / 'single'）を返す。
        """
        if shape.ShapeType != "Compound":
            return max(0.0, float(shape.Volume)), "single"

        solids = [s for s in getattr(shape, "Solids", []) if s is not None and not s.isNull()]
        if len(solids) <= 1:
            vol = float(solids[0].Volume) if solids else max(0.0, float(shape.Volume))
            return max(0.0, vol), "single"

        for tol in (0.0, 1e-3, 1e-2):
            try:
                fused = (
                    solids[0].multiFuse(solids[1:], tol)
                    if tol > 0.0
                    else solids[0].multiFuse(solids[1:])
                )
                if fused is not None and not fused.isNull():
                    fused_vol = sum(max(0.0, float(s.Volume)) for s in getattr(fused, "Solids", []))
                    raw_vol = sum(max(0.0, float(s.Volume)) for s in solids)
                    if fused_vol > 0.0 and fused_vol <= raw_vol * 1.02:
                        return fused_vol, "exact_fuse"
            except Exception:
                continue

        est_vol = self._estimate_compound_volume_by_sampling(solids, progress_cb=progress_cb)
        return est_vol, "sampled_union"

    def Activated(self):
        lang = get_language()
        sel = FreeCADGui.Selection.getSelection()

        if not sel:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("選択エラー", lang),
                translate_text("重量を計算するモデルを選択してください。", lang)
            )
            return

        target_objs = self._collect_target_objects(sel)
        if not target_objs:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("エラー", lang),
                translate_text("選択されたオブジェクトに有効な形状（Shape）がありません。", lang)
            )
            return

        shapes = [obj.Shape for obj in target_objs]
        raw_vol_mm3 = sum(self._raw_volume_mm3(sh) for sh in shapes)
        raw_vol_cm3 = raw_vol_mm3 / 1000.0
        is_compound = any(
            sh.ShapeType == "Compound" and len(getattr(sh, "Solids", [])) > 1
            for sh in shapes
        )

        summary_label = (
            target_objs[0].Label
            if len(target_objs) == 1
            else f"{target_objs[0].Label} (+{len(target_objs) - 1} more)"
        )

        dlg = WeightDialog(
            summary_label, raw_vol_cm3, is_compound,
            parent=FreeCADGui.getMainWindow()
        )
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return

        mat_key, mat_display, unit_price, infill_ratio, dedup_compound, apply_color = dlg.get_values()
        mat = MATERIALS.get(mat_key) or MATERIALS["PLA (3Dプリント樹脂)"]

        method_used = "single"
        with Progress.ProgressManager() as bar:
            bar.start(
                title=translate_text("重量・コスト計算", lang),
                initial_text=translate_text("体積を計算中...", lang)
            )

            if is_compound and dedup_compound:
                bar.update(45, translate_text("重なり体積を補正中...", lang))
                vol_mm3 = 0.0
                methods = set()
                for sh in shapes:
                    v, m = self._compute_deduplicated_volume_mm3(sh, progress_cb=bar.update)
                    vol_mm3 += v
                    methods.add(m)
                if "sampled_union" in methods:
                    method_used = "sampled_union"
                elif "exact_fuse" in methods:
                    method_used = "exact_fuse"
            else:
                vol_mm3 = raw_vol_mm3

            bar.update(100, translate_text("完了", lang))

        vol_cm3 = vol_mm3 / 1000.0
        effective_vol_cm3 = vol_cm3 * infill_ratio
        weight_g = effective_vol_cm3 * mat["density"]
        cost_yen = weight_g * unit_price

        if apply_color:
            doc = FreeCAD.activeDocument()
            opened_tx = False
            if doc is not None:
                try:
                    doc.openTransaction("ApplyMaterialColor")
                    opened_tx = True
                except Exception:
                    opened_tx = False
            try:
                for obj in target_objs:
                    vo = getattr(obj, "ViewObject", None)
                    if vo is not None and hasattr(vo, "ShapeColor"):
                        vo.ShapeColor = mat["color"]
                if opened_tx and doc is not None:
                    doc.commitTransaction()
            except Exception:
                if opened_tx and doc is not None:
                    try:
                        doc.abortTransaction()
                    except Exception:
                        pass

        try:
            if FreeCADGui.activeView():
                FreeCADGui.activeView().fitAll()
        except Exception:
            pass

        overlap_saved_cm3 = max(0.0, raw_vol_cm3 - vol_cm3)

        if lang == "English":
            title = "Weight & Cost Report"
            lines = [
                f"Object: {summary_label}",
                f"Material: {mat_display}",
                f"Unit Price: {unit_price:,.1f} JPY/g",
                f"Infill: {round(infill_ratio * 100)}%",
                f"Effective Volume: {effective_vol_cm3:,.3f} cm3",
                f"Estimated Weight: {weight_g:,.2f} g",
                f"Estimated Cost: {cost_yen:,.0f} JPY",
            ]
            if is_compound and dedup_compound:
                mode_label = (
                    "Exact Boolean Union" if method_used == "exact_fuse"
                    else "Grid Sampling Estimate"
                )
                lines.append(f"Overlap Dedup: -{overlap_saved_cm3:,.3f} cm3 ({mode_label})")
            elif is_compound:
                lines.append("Note: Raw Compound sum (overlaps not deducted).")
        else:
            title = "重量・コスト計算結果"
            lines = [
                f"対象: {summary_label}",
                f"材質: {mat_display}",
                f"単価: {unit_price:,.1f} 円/g",
                f"充填率: {round(infill_ratio * 100)}%",
                f"実効体積: {effective_vol_cm3:,.3f} cm3",
                f"推定重量: {weight_g:,.2f} g",
                f"概算コスト: {cost_yen:,.0f} 円",
            ]
            if is_compound and dedup_compound:
                mode_label = (
                    "ブール和集合（厳密補正）" if method_used == "exact_fuse"
                    else "占有グリッド推定補正"
                )
                lines.append(f"重複除外量: -{overlap_saved_cm3:,.3f} cm3 ({mode_label})")
            elif is_compound:
                lines.append("※重複除外OFFのため、重なり部分の体積が含まれています。")

        QtWidgets.QMessageBox.information(None, title, "\n".join(lines))


FreeCADGui.addCommand('Ring_Weight', Tool_Weight())
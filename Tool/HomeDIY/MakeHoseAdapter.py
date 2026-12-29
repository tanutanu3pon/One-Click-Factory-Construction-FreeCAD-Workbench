# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeHoseAdapter.py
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


class HoseAdapterDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(HoseAdapterDialog, self).__init__(parent)
        self.setWindowTitle("ホース・掃除機 異径変換アダプタの設計")
        self.resize(430, 340)
        layout = QtWidgets.QFormLayout(self)
        self.spin_d1 = _make_spin(32.0, 8.0, 120.0, 0.5)
        self.combo_m1 = QtWidgets.QComboBox()
        self.combo_m1.addItems(["内径指定 (相手パイプを外へ挿す)", "外径指定 (相手ホースの中へ挿す)"])
        self.spin_d2 = _make_spin(45.0, 8.0, 120.0, 0.5)
        self.combo_m2 = QtWidgets.QComboBox()
        self.combo_m2.addItems(["内径指定 (相手パイプを外へ挿す)", "外径指定 (相手ホースの中へ挿す)"])
        self.combo_m2.setCurrentIndex(1)
        self.spin_l1 = _make_spin(28.0, 12.0, 70.0, 2.0)
        self.spin_l2 = _make_spin(28.0, 12.0, 70.0, 2.0)
        self.spin_trans = _make_spin(22.0, 8.0, 60.0, 2.0)
        self.spin_wall = _make_spin(2.4, 1.4, 5.0, 0.2)
        self.chk_barb = QtWidgets.QCheckBox("抜け止めバーブ（段差リブ）を付ける")
        self.chk_barb.setChecked(True)
        layout.addRow("下部ポート1 寸法:", self.spin_d1)
        layout.addRow("下部ポート1 基準:", self.combo_m1)
        layout.addRow("上部ポート2 寸法:", self.spin_d2)
        layout.addRow("上部ポート2 基準:", self.combo_m2)
        layout.addRow("ポート1 差込長:", self.spin_l1)
        layout.addRow("ポート2 差込長:", self.spin_l2)
        layout.addRow("中間テーパー長:", self.spin_trans)
        layout.addRow("肉厚:", self.spin_wall)
        layout.addRow("", self.chk_barb)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "d1": float(self.spin_d1.value()),
            "m1": int(self.combo_m1.currentIndex()),
            "d2": float(self.spin_d2.value()),
            "m2": int(self.combo_m2.currentIndex()),
            "l1": float(self.spin_l1.value()),
            "l2": float(self.spin_l2.value()),
            "lt": float(self.spin_trans.value()),
            "wall": float(self.spin_wall.value()),
            "barb": bool(self.chk_barb.isChecked()),
        }


class Tool_MakeHoseAdapter:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "hose_adapter.png", "hose_adapter.jpg", fallback="jig.png"),
            "MenuText": "ホース・掃除機変換アダプタ作成",
            "ToolTip": "掃除機ノズルや集塵ホース・散水ホースを接続する異径テーパージョイントを生成します",
        }

    def _build_outer_profile_pts(self, r1_out, r2_out, l1, lt, l2, m1, m2, use_barb):
        """外径壁の断面点列を生成する（バーブは中実コーンではなく回転断面へ直接組み込む）"""
        barb_h = 0.9
        pts = [FreeCAD.Vector(r1_out, 0.0, 0.0)]

        # 下部ポート1（外径指定時：z=0側が挿入先なので、下向きが緩斜面・上向きが返し段）
        if use_barb and m1 == 1:
            b_len = min(3.4, l1 * 0.28)
            ramp = b_len * 0.74
            shld = b_len - ramp
            for f in (0.30, 0.70):
                z_mid = l1 * f
                z_s = z_mid - b_len * 0.5
                z_pk = z_s + ramp
                z_e = z_pk + shld
                pts.extend([
                    FreeCAD.Vector(r1_out, 0.0, z_s),
                    FreeCAD.Vector(r1_out + barb_h, 0.0, z_pk),
                    FreeCAD.Vector(r1_out, 0.0, z_e),
                ])

        pts.append(FreeCAD.Vector(r1_out, 0.0, l1))
        pts.append(FreeCAD.Vector(r2_out, 0.0, l1 + lt))

        # 上部ポート2（外径指定時：上端が挿入先なので、下向きが返し段・上向きが緩斜面）
        if use_barb and m2 == 1:
            b_len = min(3.4, l2 * 0.28)
            shld = b_len * 0.26
            ramp = b_len - shld
            z_base = l1 + lt
            for f in (0.30, 0.70):
                z_mid = z_base + l2 * f
                z_s = z_mid - b_len * 0.5
                z_pk = z_s + shld
                z_e = z_pk + ramp
                pts.extend([
                    FreeCAD.Vector(r2_out, 0.0, z_s),
                    FreeCAD.Vector(r2_out + barb_h, 0.0, z_pk),
                    FreeCAD.Vector(r2_out, 0.0, z_e),
                ])

        pts.append(FreeCAD.Vector(r2_out, 0.0, l1 + lt + l2))
        return pts

    def _build(self, v, bar, lang):
        w = v["wall"]
        if v["m1"] == 0:
            r1_in = v["d1"] * 0.5
            r1_out = r1_in + w
        else:
            r1_out = v["d1"] * 0.5
            r1_in = max(1.5, min(r1_out - 1.0, r1_out - w))

        if v["m2"] == 0:
            r2_in = v["d2"] * 0.5
            r2_out = r2_in + w
        else:
            r2_out = v["d2"] * 0.5
            r2_in = max(1.5, min(r2_out - 1.0, r2_out - w))

        l1, lt, l2 = v["l1"], v["lt"], v["l2"]

        bar.update(40, translate_text("貫通断面プロファイルを生成中...", lang))
        outer_pts = self._build_outer_profile_pts(
            r1_out, r2_out, l1, lt, l2, v["m1"], v["m2"], v["barb"]
        )
        inner_pts = [
            FreeCAD.Vector(r2_in, 0.0, l1 + lt + l2),
            FreeCAD.Vector(r2_in, 0.0, l1 + lt),
            FreeCAD.Vector(r1_in, 0.0, l1),
            FreeCAD.Vector(r1_in, 0.0, 0.0),
        ]
        pts = [FreeCAD.Vector(r1_in, 0.0, 0.0)] + outer_pts + inner_pts

        bar.update(75, translate_text("360度回転体ソリッドを生成中...", lang))
        face = Part.Face(Part.makePolygon(pts))
        adapter = face.revolve(
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(0.0, 0.0, 1.0),
            360.0,
        )
        if adapter is None or adapter.isNull():
            raise RuntimeError(translate_text("回転体の生成に失敗しました", get_language()))

        return [(_ground_z(adapter), f"HoseAdapter_{int(v['d1'])}to{int(v['d2'])}", (0.24, 0.30, 0.38))]

    def Activated(self):
        lang = get_language()
        dlg = HoseAdapterDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeHoseAdapter")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ホース・掃除機変換アダプタ作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeHoseAdapter error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ホース変換アダプタ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeHoseAdapter", Tool_MakeHoseAdapter())
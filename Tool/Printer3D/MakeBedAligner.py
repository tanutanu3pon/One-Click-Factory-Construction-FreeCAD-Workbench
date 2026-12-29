# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeBedAligner.py
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts


def _exec_dialog(dlg):
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class BedAlignerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BedAlignerDialog, self).__init__(parent)
        self.setWindowTitle("ビルドプレート位置決めストッパーの設計")
        self.resize(420, 320)
        layout = QtWidgets.QFormLayout(self)

        self.spin_bed_t = QtWidgets.QDoubleSpinBox()
        self.spin_bed_t.setRange(2.0, 12.0)
        self.spin_bed_t.setSingleStep(0.5)
        self.spin_bed_t.setValue(4.2)
        self.spin_bed_t.setSuffix(" mm")

        self.spin_pei_t = QtWidgets.QDoubleSpinBox()
        self.spin_pei_t.setRange(0.5, 4.0)
        self.spin_pei_t.setSingleStep(0.2)
        self.spin_pei_t.setValue(1.6)
        self.spin_pei_t.setSuffix(" mm")

        self.spin_arm = QtWidgets.QDoubleSpinBox()
        self.spin_arm.setRange(18.0, 60.0)
        self.spin_arm.setValue(32.0)
        self.spin_arm.setSuffix(" mm")

        self.spin_bolt = QtWidgets.QDoubleSpinBox()
        self.spin_bolt.setRange(2.5, 5.0)
        self.spin_bolt.setSingleStep(0.5)
        self.spin_bolt.setValue(3.0)
        self.spin_bolt.setSuffix(" mm")

        self.chk_pair = QtWidgets.QCheckBox("左右ペア (2個組) で出力する")
        self.chk_pair.setChecked(True)

        layout.addRow("ヒートベッド板厚 (マグネット含む):", self.spin_bed_t)
        layout.addRow("PEIシート上のガイド立ち上げ高:", self.spin_pei_t)
        layout.addRow("コーナーアーム長さ:", self.spin_arm)
        layout.addRow("固定用イモネジ/ビス径:", self.spin_bolt)
        layout.addRow("", self.chk_pair)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "bed_t": float(self.spin_bed_t.value()),
            "pei_t": float(self.spin_pei_t.value()),
            "arm": float(self.spin_arm.value()),
            "bolt_d": float(self.spin_bolt.value()),
            "pair": bool(self.chk_pair.isChecked()),
        }


class Tool_MakeBedAligner:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "bed_aligner.png", "bed_aligner.jpg", fallback="jig.png"),
            "MenuText": "ビルドプレート位置決め治具作成",
            "ToolTip": "PEIマグネットシートを毎回ズレなく載せられるヒートベッド角用ストッパーを生成します",
        }

    def _make_single_corner(self, arm, bed_t, pei_t, bolt_d):
        wall = 4.2
        bot_t = 3.8
        lip = 8.5
        total_h = bot_t + bed_t + pei_t

        # L字ベース外枠
        b1 = Part.makeBox(arm, lip + wall, total_h, FreeCAD.Vector(0.0, 0.0, 0.0))
        b2 = Part.makeBox(lip + wall, arm, total_h, FreeCAD.Vector(0.0, 0.0, 0.0))
        guide = b1.fuse(b2)

        # ヒートベッド差し込み段差（Z = bot_t .. bot_t + bed_t + pei_t + 2）
        cut_bed = Part.makeBox(arm + 4.0, arm + 4.0, bed_t + pei_t + 4.0, FreeCAD.Vector(wall, wall, bot_t))
        # ベッド角Rの逃げ丸穴
        corner_rel = Part.makeCylinder(2.2, total_h + 4.0, FreeCAD.Vector(wall + 0.5, wall + 0.5, -1.0))
        guide = guide.cut(cut_bed).cut(corner_rel)

        # 下側からヒートベッドを固定するビス穴2箇所
        br = (bolt_d + 0.25) * 0.5
        for bx, by in ((arm * 0.68, wall + lip * 0.55), (wall + lip * 0.55, arm * 0.68)):
            guide = guide.cut(Part.makeCylinder(br, bot_t + 4.0, FreeCAD.Vector(bx, by, -1.0)))

        return guide

    def Activated(self):
        lang = get_language()
        dlg = BedAlignerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateBedAligner")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ビルドプレート位置決め治具作成", lang),
                    initial_text=translate_text("コーナーガイドストッパーを成形中...", lang),
                )

                left_g = self._make_single_corner(v["arm"], v["bed_t"], v["pei_t"], v["bolt_d"])
                o_l = doc.addObject("Part::Feature", "BedAligner_Left")
                o_l.Shape = left_g
                if hasattr(o_l, "ViewObject") and o_l.ViewObject:
                    o_l.ViewObject.ShapeColor = (0.88, 0.30, 0.20)
                    o_l.ViewObject.DisplayMode = "Shaded"

                if v["pair"]:
                    right_g = left_g.mirror(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0))
                    right_g.translate(FreeCAD.Vector(-14.0, 0.0, 0.0))
                    o_r = doc.addObject("Part::Feature", "BedAligner_Right")
                    o_r.Shape = right_g
                    if hasattr(o_r, "ViewObject") and o_r.ViewObject:
                        o_r.ViewObject.ShapeColor = (0.88, 0.30, 0.20)
                        o_r.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "ビルドプレート位置決め治具")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeBedAligner error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('位置決め治具生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeBedAligner", Tool_MakeBedAligner())
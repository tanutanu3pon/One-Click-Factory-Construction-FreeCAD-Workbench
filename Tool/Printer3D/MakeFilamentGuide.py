# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeFilamentGuide.py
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


class FilamentGuideDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(FilamentGuideDialog, self).__init__(parent)
        self.setWindowTitle("フィラメントガイド＆PTFEクリップの設計")
        self.resize(430, 320)
        layout = QtWidgets.QFormLayout(self)

        self.combo_mount = QtWidgets.QComboBox()
        self.combo_mount.addItems([
            "2020アルミフレーム スナップクリップ式",
            "3030アルミフレーム スナップクリップ式",
            "汎用ビス止めフランジ式 (M4穴×2)",
        ])

        self.spin_arm = QtWidgets.QDoubleSpinBox()
        self.spin_arm.setRange(20.0, 120.0)
        self.spin_arm.setValue(52.0)
        self.spin_arm.setSuffix(" mm")

        self.spin_ring_id = QtWidgets.QDoubleSpinBox()
        self.spin_ring_id.setRange(4.0, 22.0)
        self.spin_ring_id.setValue(9.0)
        self.spin_ring_id.setSuffix(" mm")

        self.spin_slot = QtWidgets.QDoubleSpinBox()
        self.spin_slot.setRange(0.0, 3.5)
        self.spin_slot.setSingleStep(0.1)
        self.spin_slot.setValue(2.3)
        self.spin_slot.setSuffix(" mm")

        self.chk_ptfe = QtWidgets.QCheckBox("アーム中間にφ4mm PTFEチューブ保持クリップを付ける")
        self.chk_ptfe.setChecked(True)

        layout.addRow("取付ベース方式:", self.combo_mount)
        layout.addRow("アーム突き出し長:", self.spin_arm)
        layout.addRow("ガイドリング内径:", self.spin_ring_id)
        layout.addRow("途中挿入スリット幅 (0=閉環):", self.spin_slot)
        layout.addRow("", self.chk_ptfe)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "mount": self.combo_mount.currentIndex(),
            "arm": float(self.spin_arm.value()),
            "ring_id": float(self.spin_ring_id.value()),
            "slot": float(self.spin_slot.value()),
            "ptfe": bool(self.chk_ptfe.isChecked()),
        }


class Tool_MakeFilamentGuide:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "filament_guide.png", "filament_guide.jpg", fallback="jig.png"),
            "MenuText": "フィラメントガイド作成",
            "ToolTip": "フィラメントの擦れや絡まりを防ぐR面付きガイドリングとPTFEクリップを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = FilamentGuideDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        H = 12.0
        arm_l = v["arm"]
        r_in = v["ring_id"] * 0.5
        tube_r = 3.2
        r_maj = r_in + tube_r

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateFilamentGuide")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("フィラメントガイド作成", lang),
                    initial_text=translate_text("取付マウントと低摩擦ガイドリングを成形中...", lang),
                )

                if v["mount"] in (0, 1):
                    fw = 20.3 if v["mount"] == 0 else 30.3
                    wall = 4.2
                    clip = Part.makeBox(fw + wall * 2.0, fw + wall * 2.0, H, FreeCAD.Vector(-fw - wall, -fw * 0.5 - wall, 0.0))
                    cut_in = Part.makeBox(fw, fw, H + 2.0, FreeCAD.Vector(-fw, -fw * 0.5, -1.0))
                    cut_open = Part.makeBox(fw * 0.72, wall + 4.0, H + 2.0, FreeCAD.Vector(-fw * 0.86, fw * 0.5 - 1.0, -1.0))
                    # Vスロット噛み込み凸リブ
                    tab = Part.makeBox(wall, 5.4, H, FreeCAD.Vector(-fw - 1.4, -2.7, 0.0))
                    base = clip.cut(cut_in).cut(cut_open).fuse(tab)
                    x_arm0 = wall * 0.5
                else:
                    base = Part.makeBox(8.0, 38.0, H, FreeCAD.Vector(-8.0, -19.0, 0.0))
                    for sy in (-12.0, 12.0):
                        base = base.cut(Part.makeCylinder(2.2, 14.0, FreeCAD.Vector(-10.0, sy, H * 0.5), FreeCAD.Vector(1.0, 0.0, 0.0)))
                    x_arm0 = 0.0

                # テーパー補強アーム
                arm_pts = [
                    FreeCAD.Vector(x_arm0 - 1.0, -7.0, 0.0),
                    FreeCAD.Vector(arm_l, -3.5, 0.0),
                    FreeCAD.Vector(arm_l, 3.5, 0.0),
                    FreeCAD.Vector(x_arm0 - 1.0, 7.0, 0.0),
                    FreeCAD.Vector(x_arm0 - 1.0, -7.0, 0.0),
                ]
                arm = Part.Face(Part.makePolygon(arm_pts)).extrude(FreeCAD.Vector(0.0, 0.0, H))

                # トーラス断面による滑らかR面ガイドリング（上下とも引っ掛からない）
                cx_ring = arm_l + r_maj - 1.5
                ring = Part.makeTorus(r_maj, tube_r, FreeCAD.Vector(cx_ring, 0.0, H * 0.5))
                ring_flat = ring.common(Part.makeBox(r_maj * 3.0, r_maj * 3.0, H, FreeCAD.Vector(cx_ring - r_maj * 1.5, -r_maj * 1.5, 0.0)))
                guide = base.fuse(arm).fuse(ring_flat)

                if v["slot"] > 0.4:
                    sw = v["slot"]
                    slit = Part.makeBox(r_maj * 2.0, sw, H + 4.0, FreeCAD.Vector(cx_ring, -sw * 0.5, -2.0))
                    slit.rotate(FreeCAD.Vector(cx_ring, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 32.0)
                    guide = guide.cut(slit)

                if v["ptfe"] and arm_l >= 30.0:
                    px = arm_l * 0.5
                    py = -9.5
                    pc = Part.makeCylinder(4.6, H, FreeCAD.Vector(px, py, 0.0)).fuse(
                        Part.makeBox(7.0, 7.0, H, FreeCAD.Vector(px - 3.5, py, 0.0))
                    )
                    pc = pc.cut(Part.makeCylinder(2.15, H + 2.0, FreeCAD.Vector(px, py, -1.0)))
                    pc = pc.cut(Part.makeBox(3.1, 6.0, H + 2.0, FreeCAD.Vector(px - 1.55, py - 6.0, -1.0)))
                    guide = guide.fuse(pc)

                obj = doc.addObject("Part::Feature", "FilamentGuide")
                obj.Shape = guide
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.18, 0.54, 0.80)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeFilamentGuide error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ガイド生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeFilamentGuide", Tool_MakeFilamentGuide())
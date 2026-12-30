# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeCamLightMount.py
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


class CamLightMountDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CamLightMountDialog, self).__init__(parent)
        self.setWindowTitle("監視カメラ・LEDライトマウントの設計")
        self.resize(430, 320)
        layout = QtWidgets.QFormLayout(self)

        self.combo_head = QtWidgets.QComboBox()
        self.combo_head.addItems([
            "監視カメラ・Webカメラ用 1/4インチ長穴プラットフォーム",
            "LEDライトバー用 スナップクランプ (幅指定)",
        ])

        self.combo_frame = QtWidgets.QComboBox()
        self.combo_frame.addItems(["2020 アルミフレーム用", "3030 アルミフレーム用"])

        self.spin_arm = QtWidgets.QDoubleSpinBox()
        self.spin_arm.setRange(25.0, 140.0)
        self.spin_arm.setValue(65.0)
        self.spin_arm.setSuffix(" mm")

        self.spin_ang = QtWidgets.QDoubleSpinBox()
        self.spin_ang.setRange(-45.0, 45.0)
        self.spin_ang.setSingleStep(5.0)
        self.spin_ang.setValue(20.0)
        self.spin_ang.setSuffix(" deg")

        self.spin_bar_w = QtWidgets.QDoubleSpinBox()
        self.spin_bar_w.setRange(8.0, 35.0)
        self.spin_bar_w.setValue(16.0)
        self.spin_bar_w.setSuffix(" mm")

        layout.addRow("先端ヘッド仕様:", self.combo_head)
        layout.addRow("アルミフレーム規格:", self.combo_frame)
        layout.addRow("アーム長さ:", self.spin_arm)
        layout.addRow("アーム振り角:", self.spin_ang)
        layout.addRow("LEDバー幅 (LED仕様時):", self.spin_bar_w)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "head": self.combo_head.currentIndex(),
            "fw": 20.3 if self.combo_frame.currentIndex() == 0 else 30.3,
            "arm": float(self.spin_arm.value()),
            "ang": float(self.spin_ang.value()),
            "bar_w": float(self.spin_bar_w.value()),
        }


class Tool_MakeCamLightMount:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "cam_light_mount.png", "cam_light_mount.jpg", fallback="jig.png"),
            "MenuText": "カメラ・LEDライトマウント作成",
            "ToolTip": "2020/3030アルミフレームに取り付ける監視カメラ台・LEDバー照明アームを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = CamLightMountDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        fw = v["fw"]
        arm_l = v["arm"]
        W = 20.0
        wall = 4.5

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateCamLightMount")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("カメラ・LEDライトマウント作成", lang),
                    initial_text=translate_text("フレームクランプと角度アームを成形中...", lang),
                )

                # 1. フレームクリップベース（M5止めねじ穴付き）
                clamp = Part.makeBox(fw + wall * 2.0, fw + wall * 2.0, W, FreeCAD.Vector(-fw - wall, -fw * 0.5 - wall, 0.0))
                clamp = clamp.cut(Part.makeBox(fw, fw, W + 2.0, FreeCAD.Vector(-fw, -fw * 0.5, -1.0)))
                clamp = clamp.cut(Part.makeBox(fw * 0.7, wall + 4.0, W + 2.0, FreeCAD.Vector(-fw * 0.85, fw * 0.5 - 1.0, -1.0)))
                clamp = clamp.cut(Part.makeCylinder(2.6, wall + 6.0, FreeCAD.Vector(-fw - wall - 2.0, 0.0, W * 0.5), FreeCAD.Vector(1.0, 0.0, 0.0)))

                # 2. トラス穴付き角度アーム
                arm = Part.makeBox(arm_l + 6.0, 7.0, W, FreeCAD.Vector(-3.0, -3.5, 0.0))
                if arm_l > 42.0:
                    for frac in (0.35, 0.65):
                        arm = arm.cut(Part.makeCylinder(4.8, 12.0, FreeCAD.Vector(arm_l * frac, -6.0, W * 0.5), FreeCAD.Vector(0.0, 1.0, 0.0)))

                if v["head"] == 0:
                    # 1/4インチ(φ6.6mm) カメラ固定長穴付きプラットフォーム
                    plat = Part.makeBox(30.0, 26.0, 6.0, FreeCAD.Vector(arm_l - 4.0, -13.0, 0.0))
                    c1 = Part.makeCylinder(3.35, 10.0, FreeCAD.Vector(arm_l + 7.0, 0.0, -2.0))
                    c2 = Part.makeCylinder(3.35, 10.0, FreeCAD.Vector(arm_l + 17.0, 0.0, -2.0))
                    sl = Part.makeBox(10.0, 6.7, 10.0, FreeCAD.Vector(arm_l + 7.0, -3.35, -2.0))
                    head = plat.cut(c1).cut(c2).cut(sl)
                else:
                    # LEDバー用C字スナップクランプ
                    bw = v["bar_w"] + 0.3
                    bh = 10.0
                    head = Part.makeBox(bh + 4.0, bw + 7.0, W, FreeCAD.Vector(arm_l - 2.0, -(bw * 0.5 + 3.5), 0.0))
                    head = head.cut(Part.makeBox(bh, bw, W + 2.0, FreeCAD.Vector(arm_l + 2.0, -bw * 0.5, -1.0)))
                    head = head.cut(Part.makeBox(6.0, bw * 0.80, W + 2.0, FreeCAD.Vector(arm_l + bh, -bw * 0.40, -1.0)))

                arm_all = arm.fuse(head)
                arm_all.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), v["ang"])
                mount = clamp.fuse(arm_all)

                obj = doc.addObject("Part::Feature", "Printer_CamLightMount")
                obj.Shape = mount
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.22, 0.26, 0.32)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeCamLightMount error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('マウント生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCamLightMount", Tool_MakeCamLightMount())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeCornerClamp.py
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


class CornerClampDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CornerClampDialog, self).__init__(parent)
        self.setWindowTitle("コーナークランプ・角度保持治具の設計")
        self.resize(430, 340)
        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "木工コーナースクエア (クランプ掛け窓付きL字スコヤ)",
            "板材差し込み自立コーナークランプ (箱組み・アクリル接着用)",
        ])

        self.combo_ang = QtWidgets.QComboBox()
        self.combo_ang.addItems([
            "90° (直角・箱組み)",
            "60° (正三角形)",
            "120° (正六角形枠)",
            "45° (斜め留め)",
        ])

        self.spin_arm = QtWidgets.QDoubleSpinBox()
        self.spin_arm.setRange(40.0, 200.0)
        self.spin_arm.setValue(85.0)
        self.spin_arm.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(15.0, 80.0)
        self.spin_h.setValue(32.0)
        self.spin_h.setSuffix(" mm")

        self.spin_board = QtWidgets.QDoubleSpinBox()
        self.spin_board.setRange(2.0, 38.0)
        self.spin_board.setSingleStep(0.5)
        self.spin_board.setValue(12.0)
        self.spin_board.setSuffix(" mm")

        layout.addRow("治具タイプ:", self.combo_style)
        layout.addRow("保持角度:", self.combo_ang)
        layout.addRow("アーム長さ (L):", self.spin_arm)
        layout.addRow("治具の高さ (H):", self.spin_h)
        layout.addRow("板厚 (差し込み式) / アーム厚:", self.spin_board)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        ang_map = {0: 90.0, 1: 60.0, 2: 120.0, 3: 45.0}
        return {
            "style": self.combo_style.currentIndex(),
            "ang": ang_map[self.combo_ang.currentIndex()],
            "L": float(self.spin_arm.value()),
            "H": float(self.spin_h.value()),
            "board_t": float(self.spin_board.value()),
        }


class Tool_MakeCornerClamp:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "corner_clamp.png", "corner_clamp.jpg", fallback="jig.png"),
            "MenuText": "コーナークランプ（直角治具）作成",
            "ToolTip": "90°・60°・120°・45°で板材を正確に保持する木工スコヤ＆箱組みホルダを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = CornerClampDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        style = v["style"]
        ang = v["ang"]
        L = v["L"]
        H = v["H"]
        bt = v["board_t"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateCornerClamp")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("コーナークランプ（直角治具）作成", lang),
                    initial_text=translate_text("基準角度アームと補強リブを成形中...", lang),
                )

                if style == 0:
                    arm_t = max(12.0, min(26.0, bt * 1.25))
                    web_t = max(6.0, H * 0.25)

                    # アーム1 (+X) と アーム2 (角度 ang) の外基準面が (0,0) で交わる構造
                    a1 = Part.makeBox(L, arm_t, H, FreeCAD.Vector(0.0, 0.0, 0.0))
                    a2 = Part.makeBox(L, arm_t, H, FreeCAD.Vector(0.0, -arm_t, 0.0))
                    a2.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), ang)

                    rad = math.radians(ang)
                    p_tip1 = FreeCAD.Vector(L * 0.85, arm_t * 0.6, 0.0)
                    p_tip2 = FreeCAD.Vector(
                        L * 0.85 * math.cos(rad) + arm_t * 0.6 * math.sin(rad),
                        L * 0.85 * math.sin(rad) - arm_t * 0.6 * math.cos(rad),
                        0.0,
                    )
                    gus_pts = [FreeCAD.Vector(0.0, 0.0, 0.0), p_tip1, p_tip2, FreeCAD.Vector(0.0, 0.0, 0.0)]
                    gus = Part.Face(Part.makePolygon(gus_pts)).extrude(FreeCAD.Vector(0.0, 0.0, web_t))
                    gus.translate(FreeCAD.Vector(0.0, 0.0, (H - web_t) * 0.5))

                    jig = a1.fuse(a2).fuse(gus)
                    # 外側基準面をクリーンに保ち、角のボンド逃げ丸穴を追加
                    relief = Part.makeCylinder(4.0, H + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0))
                    # クランプ掛け丸穴
                    mid_v = (p_tip1 + p_tip2) * 0.36
                    clamp_hole = Part.makeCylinder(min(12.0, L * 0.14), H + 2.0, FreeCAD.Vector(mid_v.x, mid_v.y, -1.0))
                    jig = jig.cut(relief).cut(clamp_hole)
                else:
                    # 板材差し込み自立コーナークランプ
                    slot_w = bt + 0.25
                    wall = 5.5
                    base_t = 5.0
                    outer_w = slot_w + wall * 2.0

                    ch1 = Part.makeBox(L, outer_w, H, FreeCAD.Vector(-outer_w * 0.5, -outer_w * 0.5, 0.0))
                    ch2 = Part.makeBox(L, outer_w, H, FreeCAD.Vector(-outer_w * 0.5, -outer_w * 0.5, 0.0))
                    ch2.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), ang)

                    sl1 = Part.makeBox(L + 4.0, slot_w, H, FreeCAD.Vector(0.0, -slot_w * 0.5, base_t))
                    sl2 = Part.makeBox(L + 4.0, slot_w, H, FreeCAD.Vector(0.0, -slot_w * 0.5, base_t))
                    sl2.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), ang)

                    glue_win = Part.makeCylinder(slot_w * 0.75 + 2.5, H + 4.0, FreeCAD.Vector(0.0, 0.0, -1.0))
                    jig = ch1.fuse(ch2).cut(sl1).cut(sl2).cut(glue_win)

                obj = doc.addObject("Part::Feature", f"CornerClamp_{int(ang)}deg")
                obj.Shape = jig
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.90, 0.34, 0.16)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeCornerClamp error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('コーナークランプ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCornerClamp", Tool_MakeCornerClamp())
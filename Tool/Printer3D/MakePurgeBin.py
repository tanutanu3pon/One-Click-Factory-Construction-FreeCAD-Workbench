# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakePurgeBin.py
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


class PurgeBinDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(PurgeBinDialog, self).__init__(parent)
        self.setWindowTitle("パージ屑シュート＆ゴミ受けビン設計")
        self.resize(420, 310)
        layout = QtWidgets.QFormLayout(self)

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(45.0, 180.0)
        self.spin_w.setValue(85.0)
        self.spin_w.setSuffix(" mm")

        self.spin_d = QtWidgets.QDoubleSpinBox()
        self.spin_d.setRange(40.0, 150.0)
        self.spin_d.setValue(65.0)
        self.spin_d.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(35.0, 160.0)
        self.spin_h.setValue(75.0)
        self.spin_h.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(1.8, 4.0)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setValue(2.4)
        self.spin_wall.setSuffix(" mm")

        self.chk_mag = QtWidgets.QCheckBox("背面にマグネット取付ポケット (φ8×3mm × 2箇所)")
        self.chk_mag.setChecked(True)

        layout.addRow("ビン横幅 (W):", self.spin_w)
        layout.addRow("ビン奥行き (D):", self.spin_d)
        layout.addRow("ビン高さ (H):", self.spin_h)
        layout.addRow("壁厚:", self.spin_wall)
        layout.addRow("", self.chk_mag)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "W": float(self.spin_w.value()),
            "D": float(self.spin_d.value()),
            "H": float(self.spin_h.value()),
            "wall": float(self.spin_wall.value()),
            "mag": bool(self.chk_mag.isChecked()),
        }


class Tool_MakePurgeBin:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "purge_bin.png", "purge_bin.jpg", fallback="jig.png"),
            "MenuText": "造形物パージ・ゴミ受け作成",
            "ToolTip": "フィラメント交換時のパージ屑をスムーズに受け止める斜面シュート＆マグネット式ゴミ箱を生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = PurgeBinDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        W, D, H, wall = v["W"], v["D"], v["H"], v["wall"]
        back_extra = 2.0 if v["mag"] else 0.0
        back_t = wall + back_extra

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreatePurgeBin")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("造形物パージ・ゴミ受け作成", lang),
                    initial_text=translate_text("ゴミ受け箱と投入シュートを成形中...", lang),
                )

                # 本体ボックス（前面を低めに斜めカットして視認性と取り出しやすさを向上）
                outer = Part.makeBox(W, D, H)
                inner = Part.makeBox(W - wall * 2.0, D - wall - back_t, H + 4.0, FreeCAD.Vector(wall, back_t, wall))
                bin_body = outer.cut(inner)

                # 手前側上部を斜めに切り落としてパージ屑の飛び出し防止背面を残す
                slope_pts = [
                    FreeCAD.Vector(-2.0, D * 0.42, H + 1.0),
                    FreeCAD.Vector(-2.0, D + 2.0, H * 0.62),
                    FreeCAD.Vector(-2.0, D + 2.0, H + 4.0),
                    FreeCAD.Vector(-2.0, D * 0.42, H + 4.0),
                    FreeCAD.Vector(-2.0, D * 0.42, H + 1.0),
                ]
                slope_cut = Part.Face(Part.makePolygon(slope_pts)).extrude(FreeCAD.Vector(W + 4.0, 0.0, 0.0))
                bin_body = bin_body.cut(slope_cut)

                # 内部背面の滑り台スロープ（パージ屑が奥で詰まらず手前へ転がる）
                chute_pts = [
                    FreeCAD.Vector(wall, back_t, wall),
                    FreeCAD.Vector(wall, back_t + D * 0.28, wall),
                    FreeCAD.Vector(wall, back_t, H * 0.48),
                    FreeCAD.Vector(wall, back_t, wall),
                ]
                chute = Part.Face(Part.makePolygon(chute_pts)).extrude(FreeCAD.Vector(W - wall * 2.0, 0.0, 0.0))
                bin_body = bin_body.fuse(chute)

                # 背面マグネットポケット (φ8.2×3.2mm) ＋ 掛け穴
                if v["mag"]:
                    for mx in (W * 0.24, W * 0.76):
                        bin_body = bin_body.cut(
                            Part.makeCylinder(4.1, 3.4, FreeCAD.Vector(mx, -0.2, H * 0.72), FreeCAD.Vector(0.0, 1.0, 0.0))
                        )

                obj = doc.addObject("Part::Feature", f"PurgeBin_{int(W)}x{int(D)}")
                obj.Shape = bin_body
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.24, 0.36, 0.48)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakePurgeBin error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('パージゴミ受け生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakePurgeBin", Tool_MakePurgeBin())
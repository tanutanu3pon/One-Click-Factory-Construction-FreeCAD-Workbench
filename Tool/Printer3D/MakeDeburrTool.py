# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeDeburrTool.py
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


class DeburrToolDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(DeburrToolDialog, self).__init__(parent)
        self.setWindowTitle("サポート除去・バリ取りツールの設計")
        self.resize(430, 300)
        layout = QtWidgets.QFormLayout(self)

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "市販バリ取り替刃 (φ3.2mm NB1100系) エルゴハンドル",
            "両頭サポート剥がし＆ブリム除去ピック (樹脂一体型)",
        ])

        self.spin_len = QtWidgets.QDoubleSpinBox()
        self.spin_len.setRange(85.0, 160.0)
        self.spin_len.setValue(118.0)
        self.spin_len.setSuffix(" mm")

        self.spin_dia = QtWidgets.QDoubleSpinBox()
        self.spin_dia.setRange(12.0, 26.0)
        self.spin_dia.setValue(18.0)
        self.spin_dia.setSuffix(" mm")

        self.spin_blade_d = QtWidgets.QDoubleSpinBox()
        self.spin_blade_d.setRange(2.5, 4.5)
        self.spin_blade_d.setSingleStep(0.1)
        self.spin_blade_d.setValue(3.35)
        self.spin_blade_d.setSuffix(" mm")

        layout.addRow("ツールタイプ:", self.combo_type)
        layout.addRow("ハンドル全長:", self.spin_len)
        layout.addRow("グリップ外径 / 幅:", self.spin_dia)
        layout.addRow("替刃差し込み穴径:", self.spin_blade_d)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "t_type": self.combo_type.currentIndex(),
            "L": float(self.spin_len.value()),
            "D": float(self.spin_dia.value()),
            "blade_d": float(self.spin_blade_d.value()),
        }


class Tool_MakeDeburrTool:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "deburr_tool.png", "deburr_tool.jpg", fallback="jig.png"),
            "MenuText": "サポート除去・バリ取り治具作成",
            "ToolTip": "NB1100系バリ取り替刃用六角グリップまたはサポート・ブリム剥がしピックを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = DeburrToolDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        L = v["L"]
        R = v["D"] * 0.5

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateDeburrTool")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("サポート除去・バリ取り治具作成", lang),
                    initial_text=translate_text("グリップと先端保持部を成形中...", lang),
                )

                if v["t_type"] == 0:
                    # 転がり防止六角断面＋人間工学くびれハンドル (Z=0直立プリント)
                    def _hex_w(rad, z):
                        pts = [
                            FreeCAD.Vector(rad * math.cos(math.radians(60.0 * i)), rad * math.sin(math.radians(60.0 * i)), z)
                            for i in range(6)
                        ]
                        pts.append(pts[0])
                        return Part.makePolygon(pts)

                    wires = [
                        _hex_w(R * 0.85, 0.0),
                        _hex_w(R, L * 0.25),
                        _hex_w(R * 0.96, L * 0.65),
                        _hex_w(R * 0.72, L * 0.84),
                        _hex_w(max(5.5, R * 0.58), L),
                    ]
                    handle = Part.makeLoft(wires, True, True)
                    # 替刃差し込み穴 (φ3.35mm 深さ16mm) ＋ 側面M3止めネジ穴
                    handle = handle.cut(Part.makeCylinder(v["blade_d"] * 0.5, 18.0, FreeCAD.Vector(0.0, 0.0, L - 16.0)))
                    handle = handle.cut(Part.makeCylinder(1.45, R * 2.0, FreeCAD.Vector(0.0, 0.0, L - 7.5), FreeCAD.Vector(1.0, 0.0, 0.0)))
                    # 後端の予備替刃収納ポケット
                    handle = handle.cut(Part.makeCylinder(R * 0.46, 38.0, FreeCAD.Vector(0.0, 0.0, -1.0)))
                    nm = "DeburrTool_BladeHandle"
                else:
                    # 両頭サポート剥がしチゼル＆フックピック（Z=0平置き）
                    T = max(6.0, R * 0.8)
                    hw = R * 0.72
                    pts = [
                        FreeCAD.Vector(0.0, -hw * 0.85, 0.0),
                        FreeCAD.Vector(L * 0.22, -hw, 0.0),
                        FreeCAD.Vector(L * 0.72, -hw, 0.0),
                        FreeCAD.Vector(L, -2.0, 0.0),
                        FreeCAD.Vector(L, 2.0, 0.0),
                        FreeCAD.Vector(L * 0.72, hw, 0.0),
                        FreeCAD.Vector(L * 0.22, hw, 0.0),
                        FreeCAD.Vector(0.0, hw * 0.85, 0.0),
                        FreeCAD.Vector(0.0, -hw * 0.85, 0.0),
                    ]
                    handle = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, T))
                    # 左端：サポート下に滑り込ませる鋭角チゼル刃
                    ch_pts = [
                        FreeCAD.Vector(-1.0, -hw * 2.0, 0.4),
                        FreeCAD.Vector(L * 0.20, -hw * 2.0, T + 1.0),
                        FreeCAD.Vector(-1.0, -hw * 2.0, T + 1.0),
                        FreeCAD.Vector(-1.0, -hw * 2.0, 0.4),
                    ]
                    handle = handle.cut(Part.Face(Part.makePolygon(ch_pts)).extrude(FreeCAD.Vector(0.0, hw * 4.0, 0.0)))
                    # 右端：狭い隙間のツリーサポートを引っ掻く斜めベベル
                    pk_pts = [
                        FreeCAD.Vector(L + 1.0, -hw * 2.0, 0.5),
                        FreeCAD.Vector(L * 0.78, -hw * 2.0, T + 1.0),
                        FreeCAD.Vector(L + 1.0, -hw * 2.0, T + 1.0),
                        FreeCAD.Vector(L + 1.0, -hw * 2.0, 0.5),
                    ]
                    handle = handle.cut(Part.Face(Part.makePolygon(pk_pts)).extrude(FreeCAD.Vector(0.0, hw * 4.0, 0.0)))
                    nm = "SupportRemover_Pick"

                obj = doc.addObject("Part::Feature", nm)
                obj.Shape = handle
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.86, 0.28, 0.22)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeDeburrTool error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('バリ取り治具生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeDeburrTool", Tool_MakeDeburrTool())
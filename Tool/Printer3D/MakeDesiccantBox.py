# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeDesiccantBox.py
import math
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


class DesiccantBoxDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(DesiccantBoxDialog, self).__init__(parent)
        self.setWindowTitle("シリカゲル乾燥剤ケースの設計")
        self.resize(420, 320)
        layout = QtWidgets.QFormLayout(self)

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "スプール中心穴フィット円筒ポッド (蓋付き)",
            "ドライボックス用 角型メッシュトレイ (蓋付き)",
        ])

        self.spin_d = QtWidgets.QDoubleSpinBox()
        self.spin_d.setRange(30.0, 90.0)
        self.spin_d.setValue(50.0)
        self.spin_d.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(25.0, 95.0)
        self.spin_h.setValue(60.0)
        self.spin_h.setSuffix(" mm")

        self.spin_slit = QtWidgets.QDoubleSpinBox()
        self.spin_slit.setRange(1.0, 3.0)
        self.spin_slit.setSingleStep(0.1)
        self.spin_slit.setValue(1.5)
        self.spin_slit.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(1.6, 3.6)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setValue(2.0)
        self.spin_wall.setSuffix(" mm")

        layout.addRow("ケース形状:", self.combo_type)
        layout.addRow("外径 (円筒) / 短辺幅 (角型):", self.spin_d)
        layout.addRow("高さ (円筒) / 長辺長 (角型):", self.spin_h)
        layout.addRow("通気スリット幅 (ビーズ抜け防止):", self.spin_slit)
        layout.addRow("ケース肉厚:", self.spin_wall)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "b_type": self.combo_type.currentIndex(),
            "D": float(self.spin_d.value()),
            "H": float(self.spin_h.value()),
            "slit": float(self.spin_slit.value()),
            "wall": float(self.spin_wall.value()),
        }


class Tool_MakeDesiccantBox:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "desiccant_box.png", "desiccant_box.jpg", fallback="jig.png"),
            "MenuText": "乾燥剤ケース（スプール芯用）作成",
            "ToolTip": "シリカゲルビーズを封入してスプール芯やドライボックスへ入れられる通気メッシュ容器を生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = DesiccantBoxDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        D = v["D"]
        H = v["H"]
        slit = v["slit"]
        wall = v["wall"]
        clr = 0.22

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateDesiccantBox")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("乾燥剤ケース（スプール芯用）作成", lang),
                    initial_text=translate_text("メッシュ本体と着脱フタを成形中...", lang),
                )

                if v["b_type"] == 0:
                    R = D * 0.5
                    r_in = R - wall
                    flange = Part.makeCylinder(R + 3.0, wall)
                    body = flange.fuse(Part.makeCylinder(R, H)).cut(
                        Part.makeCylinder(r_in, H + 2.0, FreeCAD.Vector(0.0, 0.0, wall))
                    )

                    cutters = []
                    # 側面の縦通気スリット
                    n_slits = max(12, int((2.0 * math.pi * R) / (slit + 2.8)))
                    for i in range(n_slits):
                        ang_deg = (360.0 / n_slits) * i
                        sb = Part.makeBox(R + 4.0, slit, H - 14.0, FreeCAD.Vector(r_in - 2.0, -slit * 0.5, 6.0))
                        sb.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), ang_deg)
                        cutters.append(sb)
                    # 底面の平行通気スリット
                    y_cur = -r_in + 4.0
                    while y_cur < r_in - 3.5:
                        cutters.append(Part.makeBox(r_in * 1.7, slit, wall + 2.0, FreeCAD.Vector(-r_in * 0.85, y_cur - slit * 0.5, -1.0)))
                        y_cur += slit + 2.2
                    # フタ固定のツイストL溝2箇所
                    for sx in (-1.0, 1.0):
                        cutters.append(Part.makeBox(wall + 4.0, 2.8, 6.0, FreeCAD.Vector(sx * (R - wall * 0.5) - (wall * 0.5 + 2.0), -1.4, H - 5.5)))
                    body = body.cut(Part.makeCompound(cutters))

                    # 差し込み式メッシュ蓋（Z=0接地で横配置）
                    r_sk = r_in - clr
                    lid_top = Part.makeCylinder(R + 2.5, wall)
                    lid_sk = Part.makeCylinder(r_sk, 6.5, FreeCAD.Vector(0.0, 0.0, wall)).cut(
                        Part.makeCylinder(max(4.0, r_sk - wall), 8.0, FreeCAD.Vector(0.0, 0.0, wall - 0.5))
                    )
                    lid = lid_top.fuse(lid_sk)
                    for sx in (-1.0, 1.0):
                        pin = Part.makeCylinder(1.2, 2.2, FreeCAD.Vector(sx * (r_sk - 0.5), 0.0, wall + 4.0), FreeCAD.Vector(sx, 0.0, 0.0))
                        lid = lid.fuse(pin)
                    lid_cuts = []
                    y_cur = -r_sk + 4.0
                    while y_cur < r_sk - 3.5:
                        lid_cuts.append(Part.makeBox(r_sk * 1.6, slit, wall + 2.0, FreeCAD.Vector(-r_sk * 0.8, y_cur - slit * 0.5, -1.0)))
                        y_cur += slit + 2.2
                    lid = lid.cut(Part.makeCompound(lid_cuts))
                    lid.translate(FreeCAD.Vector(D + 16.0, 0.0, 0.0))
                else:
                    # 角型メッシュトレイ（幅D × 長さH × 深さ22mm）
                    bh = 22.0
                    body = Part.makeBox(H, D, bh).cut(
                        Part.makeBox(H - wall * 2.0, D - wall * 2.0, bh, FreeCAD.Vector(wall, wall, wall))
                    )
                    cutters = []
                    xc = wall + 4.0
                    while xc < H - wall - 3.5:
                        cutters.append(Part.makeBox(slit, D - wall * 2.0 - 6.0, wall + 2.0, FreeCAD.Vector(xc, wall + 3.0, -1.0)))
                        cutters.append(Part.makeBox(slit, D + 4.0, bh - 10.0, FreeCAD.Vector(xc, -2.0, 5.0)))
                        xc += slit + 2.5
                    body = body.cut(Part.makeCompound(cutters))

                    # スナップ嵌合メッシュ蓋
                    lid = Part.makeBox(H, D, wall).fuse(
                        Part.makeBox(H - wall * 2.0 - clr * 2.0, D - wall * 2.0 - clr * 2.0, 3.5, FreeCAD.Vector(wall + clr, wall + clr, wall)).cut(
                            Part.makeBox(H - wall * 4.0 - clr * 2.0, D - wall * 4.0 - clr * 2.0, 5.0, FreeCAD.Vector(wall * 2.0 + clr, wall * 2.0 + clr, wall - 0.5))
                        )
                    )
                    l_cuts = []
                    xc = wall * 2.0 + 4.0
                    while xc < H - wall * 2.0 - 3.5:
                        l_cuts.append(Part.makeBox(slit, D - wall * 4.0 - 4.0, wall + 2.0, FreeCAD.Vector(xc, wall * 2.0 + 2.0, -1.0)))
                        xc += slit + 2.5
                    lid = lid.cut(Part.makeCompound(l_cuts))
                    lid.translate(FreeCAD.Vector(0.0, D + 14.0, 0.0))

                for shp, nm, col in ((body, "DesiccantBox_Body", (0.20, 0.58, 0.52)), (lid, "DesiccantBox_Lid", (0.86, 0.88, 0.90))):
                    o = doc.addObject("Part::Feature", nm)
                    o.Shape = shp
                    if hasattr(o, "ViewObject") and o.ViewObject:
                        o.ViewObject.ShapeColor = col
                        o.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "乾燥剤ケース（スプール芯用）")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeDesiccantBox error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('乾燥剤ケース生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeDesiccantBox", Tool_MakeDesiccantBox())
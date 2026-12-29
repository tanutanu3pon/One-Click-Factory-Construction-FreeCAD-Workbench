# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeMiterBox.py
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


class MiterBoxDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(MiterBoxDialog, self).__init__(parent)
        self.setWindowTitle("マイターボックス（ノコギリ角度切り治具）の設計")
        self.resize(430, 340)
        layout = QtWidgets.QFormLayout(self)

        self.spin_in_w = QtWidgets.QDoubleSpinBox()
        self.spin_in_w.setRange(15.0, 140.0)
        self.spin_in_w.setValue(45.0)
        self.spin_in_w.setSuffix(" mm")

        self.spin_in_h = QtWidgets.QDoubleSpinBox()
        self.spin_in_h.setRange(12.0, 100.0)
        self.spin_in_h.setValue(35.0)
        self.spin_in_h.setSuffix(" mm")

        self.spin_len = QtWidgets.QDoubleSpinBox()
        self.spin_len.setRange(80.0, 300.0)
        self.spin_len.setValue(145.0)
        self.spin_len.setSuffix(" mm")

        self.spin_kerf = QtWidgets.QDoubleSpinBox()
        self.spin_kerf.setRange(0.5, 3.0)
        self.spin_kerf.setSingleStep(0.1)
        self.spin_kerf.setValue(1.1)
        self.spin_kerf.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(4.0, 16.0)
        self.spin_wall.setValue(7.0)
        self.spin_wall.setSuffix(" mm")

        self.chk_ears = QtWidgets.QCheckBox("作業台へのクランプ・ビス固定フランジを付ける")
        self.chk_ears.setChecked(True)

        layout.addRow("材料の最大幅 (内寸W):", self.spin_in_w)
        layout.addRow("材料の最大高さ (内寸H):", self.spin_in_h)
        layout.addRow("ボックス全長 (L):", self.spin_len)
        layout.addRow("ノコ刃ガイド溝幅:", self.spin_kerf)
        layout.addRow("側壁・底板の肉厚:", self.spin_wall)
        layout.addRow("", self.chk_ears)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "in_w": float(self.spin_in_w.value()),
            "in_h": float(self.spin_in_h.value()),
            "L": float(self.spin_len.value()),
            "kerf": float(self.spin_kerf.value()),
            "wall": float(self.spin_wall.value()),
            "ears": bool(self.chk_ears.isChecked()),
        }


class Tool_MakeMiterBox:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "miter_box.png", "miter_box.jpg", fallback="jig.png"),
            "MenuText": "マイターボックス（角度切り治具）作成",
            "ToolTip": "角材やパイプを90°・左右45°・22.5°で正確に切断するためのノコギリガイド箱を生成します",
        }

    def _kerf_cutter(self, cx, ang_deg, kerf_w, span_y, z0, h):
        b = Part.makeBox(kerf_w, span_y, h, FreeCAD.Vector(-kerf_w * 0.5, -span_y * 0.5, z0))
        b.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), ang_deg)
        b.translate(FreeCAD.Vector(cx, 0.0, 0.0))
        return b

    def Activated(self):
        lang = get_language()
        dlg = MiterBoxDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        in_w = v["in_w"]
        in_h = v["in_h"]
        wall = v["wall"]
        kerf = v["kerf"]
        out_w = in_w + wall * 2.0
        out_h = in_h + wall
        L = max(v["L"], out_w * 1.9 + 30.0)

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateMiterBox")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("マイターボックス（角度切り治具）作成", lang),
                    initial_text=translate_text("U字チャンネル本体と丸棒V溝を成形中...", lang),
                )

                outer = Part.makeBox(L, out_w, out_h, FreeCAD.Vector(-L * 0.5, -out_w * 0.5, 0.0))
                channel = Part.makeBox(L + 4.0, in_w, in_h + 2.0, FreeCAD.Vector(-L * 0.5 - 2.0, -in_w * 0.5, wall))
                mbox = outer.cut(channel)

                if v["ears"]:
                    ew = 14.0
                    flange = Part.makeBox(L * 0.72, out_w + ew * 2.0, wall, FreeCAD.Vector(-L * 0.36, -out_w * 0.5 - ew, 0.0))
                    mbox = mbox.fuse(flange)
                    for sx in (-L * 0.25, L * 0.25):
                        for sy in (-1.0, 1.0):
                            hy = sy * (out_w * 0.5 + ew * 0.5)
                            mbox = mbox.cut(Part.makeCylinder(2.5, wall + 2.0, FreeCAD.Vector(sx, hy, -1.0)))

                # 底面中央の丸パイプ転がり防止浅V溝
                vw = min(6.0, wall * 0.45)
                v_pts = [
                    FreeCAD.Vector(-L * 0.5 - 2.0, -vw, wall + 0.2),
                    FreeCAD.Vector(-L * 0.5 - 2.0, 0.0, wall - vw * 0.55),
                    FreeCAD.Vector(-L * 0.5 - 2.0, vw, wall + 0.2),
                    FreeCAD.Vector(-L * 0.5 - 2.0, -vw, wall + 0.2),
                ]
                mbox = mbox.cut(Part.Face(Part.makePolygon(v_pts)).extrude(FreeCAD.Vector(L + 4.0, 0.0, 0.0)))

                bar.update(65, translate_text("90°・左右45°・22.5°のノコ刃ガイドスリットを加工中...", lang))
                span_y = out_w * 2.2
                z_cut = wall - 0.6
                h_cut = in_h + 4.0

                # 左端: 90°直切り / 中央: ±45°クロスマイター / 右端: 22.5°（八角枠・微調整用）
                mbox = mbox.cut(self._kerf_cutter(-L * 0.34, 0.0, kerf, span_y, z_cut, h_cut))
                mbox = mbox.cut(self._kerf_cutter(0.0, 45.0, kerf, span_y, z_cut, h_cut))
                mbox = mbox.cut(self._kerf_cutter(0.0, -45.0, kerf, span_y, z_cut, h_cut))
                mbox = mbox.cut(self._kerf_cutter(L * 0.34, 22.5, kerf, span_y, z_cut, h_cut))

                obj = doc.addObject("Part::Feature", "MiterBox_SawGuide")
                obj.Shape = mbox
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.92, 0.74, 0.16)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeMiterBox error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('マイターボックス生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeMiterBox", Tool_MakeMiterBox())
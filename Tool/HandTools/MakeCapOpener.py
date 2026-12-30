# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeCapOpener.py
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


class CapOpenerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CapOpenerDialog, self).__init__(parent)
        self.setWindowTitle("ボトル・フィルターオープナーレンチの設計")
        self.resize(430, 340)
        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "ハンドル付きキャップオープナー (ペットボトル・広口瓶)",
            "カップ型フィルターレンチ (9.5mmラチェット差込角付き)",
        ])

        self.spin_id = QtWidgets.QDoubleSpinBox()
        self.spin_id.setRange(15.0, 120.0)
        self.spin_id.setSingleStep(0.5)
        self.spin_id.setValue(30.5)
        self.spin_id.setSuffix(" mm")

        self.spin_teeth = QtWidgets.QSpinBox()
        self.spin_teeth.setRange(6, 48)
        self.spin_teeth.setValue(18)
        self.spin_teeth.setSuffix(" 歯")

        self.spin_tooth_h = QtWidgets.QDoubleSpinBox()
        self.spin_tooth_h.setRange(0.4, 3.0)
        self.spin_tooth_h.setSingleStep(0.1)
        self.spin_tooth_h.setValue(0.9)
        self.spin_tooth_h.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(8.0, 45.0)
        self.spin_h.setValue(14.0)
        self.spin_h.setSuffix(" mm")

        self.spin_handle = QtWidgets.QDoubleSpinBox()
        self.spin_handle.setRange(40.0, 180.0)
        self.spin_handle.setValue(85.0)
        self.spin_handle.setSuffix(" mm")

        layout.addRow("レンチ形式:", self.combo_style)
        layout.addRow("対象キャップ外径 (内寸D):", self.spin_id)
        layout.addRow("滑り止め内歯の数:", self.spin_teeth)
        layout.addRow("内歯の突出量:", self.spin_tooth_h)
        layout.addRow("リング厚み / カップ深さ:", self.spin_h)
        layout.addRow("ハンドル長さ:", self.spin_handle)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "style": self.combo_style.currentIndex(),
            "cap_d": float(self.spin_id.value()),
            "n_teeth": int(self.spin_teeth.value()),
            "th": float(self.spin_tooth_h.value()),
            "H": float(self.spin_h.value()),
            "handle_l": float(self.spin_handle.value()),
        }


class Tool_MakeCapOpener:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "cap_opener.png", "cap_opener.jpg", fallback="jig.png"),
            "MenuText": "ボトル・フィルターレンチ作成",
            "ToolTip": "固いボトル蓋・配管継手・オイルフィルター用の滑り止め内歯付きレンチを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = CapOpenerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        style = v["style"]
        # 歯の先が、キャップの外周へ 0.25mm だけ食い込む大きさにする
        r_in = v["cap_d"] * 0.5 + v["th"] - 0.25
        wall = max(5.0, r_in * 0.24)
        r_out = r_in + wall
        H = v["H"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateCapOpener")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ボトル・フィルターレンチ作成", lang),
                    initial_text=translate_text("リング外殻と滑り止め内歯を成形中...", lang),
                )

                if style == 0:
                    ring = Part.makeCylinder(r_out, H).cut(
                        Part.makeCylinder(r_in, H + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0))
                    )
                    hl = v["handle_l"]
                    hw0 = min(r_out * 0.56, 13.0)
                    hw1 = max(7.5, hw0 * 0.80)
                    x_end = r_out + hl
                    pts = [
                        FreeCAD.Vector(r_in + wall * 0.4, -hw0, 0.0),
                        FreeCAD.Vector(x_end, -hw1, 0.0),
                        FreeCAD.Vector(x_end, hw1, 0.0),
                        FreeCAD.Vector(r_in + wall * 0.4, hw0, 0.0),
                        FreeCAD.Vector(r_in + wall * 0.4, -hw0, 0.0),
                    ]
                    arm = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, H))
                    tip = Part.makeCylinder(hw1, H, FreeCAD.Vector(x_end, 0.0, 0.0))
                    hole = Part.makeCylinder(hw1 * 0.42, H + 2.0, FreeCAD.Vector(x_end, 0.0, -1.0))
                    opener = ring.fuse(arm).fuse(tip).cut(hole).cut(
                        Part.makeCylinder(r_in, H + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0))
                    )
                    z_tooth0, tooth_len = 0.0, H
                else:
                    # カップ型フィルターレンチ（底板Z=0 + 9.5mmラチェット穴 + 上開きカップ）
                    top_t = 6.5
                    total_h = H + top_t
                    outer = Part.makeCylinder(r_out, total_h)
                    cavity = Part.makeCylinder(r_in, H + 2.0, FreeCAD.Vector(0.0, 0.0, top_t))
                    sq = 9.7
                    sq_cut = Part.makeBox(sq, sq, top_t + 2.0, FreeCAD.Vector(-sq * 0.5, -sq * 0.5, -1.0))
                    opener = outer.cut(cavity).cut(sq_cut)
                    z_tooth0, tooth_len = top_t, H

                bar.update(65, translate_text("内周グリップ歯を結合中...", lang))
                n_t = v["n_teeth"]
                th = v["th"]
                teeth = []
                for i in range(n_t):
                    ang = math.radians((360.0 / n_t) * i)
                    tc = Part.makeCylinder(
                        th, tooth_len,
                        FreeCAD.Vector(r_in * math.cos(ang), r_in * math.sin(ang), z_tooth0),
                    )
                    teeth.append(tc)
                opener = opener.fuse(Part.makeCompound(teeth))

                obj = doc.addObject("Part::Feature", f"CapOpener_D{int(v['cap_d'])}")
                obj.Shape = opener
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.18, 0.56, 0.78)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeCapOpener error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('オープナー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCapOpener", Tool_MakeCapOpener())
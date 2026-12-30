# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeSandingBlock.py
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts


def _t(ja, en):
    return en if get_language() == "English" else ja


def _exec_dialog(dlg):
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class SandingBlockDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(SandingBlockDialog, self).__init__(parent)
        self.setWindowTitle("紙やすり（サンディング）ブロックの設計")
        self.resize(430, 320)
        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "クサビ固定式マルチ面ブロック (平面・R曲面・斜めエッジ対応)",
            "細部研磨用スティックサンダー (模型・狭所用アーチ型)",
        ])

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(10.0, 95.0)
        self.spin_w.setValue(30.0)
        self.spin_w.setSuffix(" mm")

        self.spin_len = QtWidgets.QDoubleSpinBox()
        self.spin_len.setRange(55.0, 200.0)
        self.spin_len.setValue(95.0)
        self.spin_len.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(18.0, 65.0)
        self.spin_h.setValue(32.0)
        self.spin_h.setSuffix(" mm")

        self.spin_clr = QtWidgets.QDoubleSpinBox()
        self.spin_clr.setRange(0.15, 0.80)
        self.spin_clr.setSingleStep(0.05)
        self.spin_clr.setValue(0.45)
        self.spin_clr.setSuffix(" mm")

        layout.addRow("ブロック形状:", self.combo_style)
        layout.addRow("紙やすり幅 (Z方向幅):", self.spin_w)
        layout.addRow("ブロック全長 (L):", self.spin_len)
        layout.addRow("ブロック高さ (H):", self.spin_h)
        layout.addRow("紙やすり挟み込み隙間:", self.spin_clr)

        self.combo_style.currentIndexChanged.connect(self._on_style)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _on_style(self, idx):
        if idx == 0:
            self.spin_w.setValue(30.0)
            self.spin_len.setValue(95.0)
        else:
            self.spin_w.setValue(15.0)
            self.spin_len.setValue(130.0)

    def get_values(self):
        return {
            "style": self.combo_style.currentIndex(),
            "W": float(self.spin_w.value()),
            "L": float(self.spin_len.value()),
            "H": float(self.spin_h.value()),
            "paper_gap": float(self.spin_clr.value()),
        }


class Tool_MakeSandingBlock:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "sanding_block.png", "sanding_block.jpg", fallback="jig.png"),
            "MenuText": "紙やすり（サンディング）ブロック作成",
            "ToolTip": "ネジ不要のクサビ押し込みで紙やすりをピンと張れる研磨ブロックを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = SandingBlockDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        W = v["W"]
        L = v["L"]
        H = v["H"]
        pg = v["paper_gap"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateSandingBlock")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("紙やすり（サンディング）ブロック作成", lang),
                    initial_text=translate_text("研磨面プロファイルとクサビ溝を成形中...", lang),
                )

                if v["style"] == 0:
                    r_nose = min(H * 0.42, L * 0.25)
                    e_arc = Part.Arc(
                        FreeCAD.Vector(r_nose, 0.0, 0.0),
                        FreeCAD.Vector(0.0, r_nose, 0.0),
                        FreeCAD.Vector(r_nose, r_nose * 2.0, 0.0),
                    ).toShape()
                    p_top_l = FreeCAD.Vector(r_nose, r_nose * 2.0, 0.0)
                    p_top_m = FreeCAD.Vector(r_nose + 8.0, H, 0.0)
                    p_top_r = FreeCAD.Vector(L - 10.0, H, 0.0)
                    p_tip_r = FreeCAD.Vector(L, 0.0, 0.0)
                    p_bot_l = FreeCAD.Vector(r_nose, 0.0, 0.0)
                    poly = Part.makePolygon([p_top_l, p_top_m, p_top_r, p_tip_r, p_bot_l])
                    wire = Part.Wire([e_arc] + list(poly.Edges))
                    block = Part.Face(wire).extrude(FreeCAD.Vector(0.0, 0.0, W))
                    cx_slot = 0.5 * ((r_nose + 8.0) + (L - 10.0))
                else:
                    pts = [
                        FreeCAD.Vector(0.0, 0.0, 0.0),
                        FreeCAD.Vector(L * 0.58, 0.0, 0.0),
                        FreeCAD.Vector(L * 0.68, H * 0.35, 0.0),
                        FreeCAD.Vector(L, H * 0.55, 0.0),
                        FreeCAD.Vector(L, H * 0.92, 0.0),
                        FreeCAD.Vector(L * 0.55, H, 0.0),
                        FreeCAD.Vector(L * 0.12, H * 0.72, 0.0),
                        FreeCAD.Vector(0.0, 2.5, 0.0),
                        FreeCAD.Vector(0.0, 0.0, 0.0),
                    ]
                    block = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, W))
                    cx_slot = L * 0.38

                slot_top_w = 13.0
                slot_bot_w = 8.5
                slot_d = H * 0.58
                s_pts = [
                    FreeCAD.Vector(cx_slot - slot_top_w * 0.5, H + 1.0, -1.0),
                    FreeCAD.Vector(cx_slot - slot_bot_w * 0.5, H - slot_d, -1.0),
                    FreeCAD.Vector(cx_slot + slot_bot_w * 0.5, H - slot_d, -1.0),
                    FreeCAD.Vector(cx_slot + slot_top_w * 0.5, H + 1.0, -1.0),
                    FreeCAD.Vector(cx_slot - slot_top_w * 0.5, H + 1.0, -1.0),
                ]
                slot_cut = Part.Face(Part.makePolygon(s_pts)).extrude(FreeCAD.Vector(0.0, 0.0, W + 2.0))
                block = block.cut(slot_cut)

                w_top = slot_top_w - pg * 2.0
                w_bot = slot_bot_w - pg * 2.0
                wh = slot_d - 1.5
                w_pts = [
                    FreeCAD.Vector(-w_bot * 0.5, 0.0, 0.0),
                    FreeCAD.Vector(w_bot * 0.5, 0.0, 0.0),
                    FreeCAD.Vector(w_top * 0.5, wh, 0.0),
                    FreeCAD.Vector(w_top * 0.5 + 2.5, wh, 0.0),
                    FreeCAD.Vector(w_top * 0.5 + 2.5, wh + 4.5, 0.0),
                    FreeCAD.Vector(-w_top * 0.5 - 2.5, wh + 4.5, 0.0),
                    FreeCAD.Vector(-w_top * 0.5 - 2.5, wh, 0.0),
                    FreeCAD.Vector(-w_top * 0.5, wh, 0.0),
                    FreeCAD.Vector(-w_bot * 0.5, 0.0, 0.0),
                ]
                wedge = Part.Face(Part.makePolygon(w_pts)).extrude(
                    FreeCAD.Vector(0.0, 0.0, max(4.0, W - 0.4))
                )
                wedge.translate(FreeCAD.Vector(L + 20.0, 0.0, 0.0))

                for shp, nm, col in (
                    (block, "SandingBlock_Body", (0.88, 0.34, 0.18)),
                    (wedge, "SandingBlock_LockWedge", (0.24, 0.27, 0.32)),
                ):
                    o = doc.addObject("Part::Feature", nm)
                    o.Shape = shp
                    if hasattr(o, "ViewObject") and o.ViewObject:
                        o.ViewObject.ShapeColor = col
                        o.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "紙やすり（サンディング）ブロック")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSandingBlock error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None, _t("エラー", "Error"),
                _t(f"サンディングブロック生成中にエラーが発生しました:\n{e}", f"An error occurred while creating the sanding block:\n{e}")
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeSandingBlock", Tool_MakeSandingBlock())
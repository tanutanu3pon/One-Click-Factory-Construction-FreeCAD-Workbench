# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeHookRemover.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language


def _exec_dialog(dlg):
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _find_icon(*names):
    cur = os.path.dirname(os.path.abspath(__file__))
    for _ in range(5):
        icons_dir = os.path.join(cur, "icons")
        if os.path.isdir(icons_dir):
            for n in names:
                p = os.path.join(icons_dir, n)
                if os.path.isfile(p):
                    return p.replace("\\", "/")
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return ""


class HookRemoverDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(HookRemoverDialog, self).__init__(parent)
        self.setWindowTitle("針外し（フックリムーバー）の設計")
        self.resize(420, 320)
        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "スリット誘導プッシュ式 (飲まれた針・エサ釣り用)",
            "T字グリップ・クイックフック外し (サビキ・ルアー用)",
        ])

        self.spin_shaft_l = QtWidgets.QDoubleSpinBox()
        self.spin_shaft_l.setRange(60.0, 220.0)
        self.spin_shaft_l.setValue(125.0)
        self.spin_shaft_l.setSuffix(" mm")

        self.spin_shaft_d = QtWidgets.QDoubleSpinBox()
        self.spin_shaft_d.setRange(5.5, 15.0)
        self.spin_shaft_d.setValue(8.5)
        self.spin_shaft_d.setSuffix(" mm")

        self.spin_slit = QtWidgets.QDoubleSpinBox()
        self.spin_slit.setRange(0.8, 3.2)
        self.spin_slit.setSingleStep(0.1)
        self.spin_slit.setValue(1.4)
        self.spin_slit.setSuffix(" mm")

        self.spin_grip_l = QtWidgets.QDoubleSpinBox()
        self.spin_grip_l.setRange(60.0, 130.0)
        self.spin_grip_l.setValue(85.0)
        self.spin_grip_l.setSuffix(" mm")

        self.chk_lanyard = QtWidgets.QCheckBox("尻手ロープ・カラビナ用の貫通穴をあける")
        self.chk_lanyard.setChecked(True)

        layout.addRow("グリップ＆先端形状:", self.combo_style)
        layout.addRow("シャフト長:", self.spin_shaft_l)
        layout.addRow("シャフト径:", self.spin_shaft_d)
        layout.addRow("ハリス導入スリット幅:", self.spin_slit)
        layout.addRow("グリップ長さ / 横幅:", self.spin_grip_l)
        layout.addRow("", self.chk_lanyard)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "style": self.combo_style.currentIndex(),
            "shaft_l": float(self.spin_shaft_l.value()),
            "shaft_d": float(self.spin_shaft_d.value()),
            "slit_w": float(self.spin_slit.value()),
            "grip_l": float(self.spin_grip_l.value()),
            "lanyard": bool(self.chk_lanyard.isChecked()),
        }


class Tool_MakeHookRemover:
    def GetResources(self):
        return {
            "Pixmap": _find_icon("hook_remover.png", "hook_remover.jpg", "fish.png"),
            "MenuText": "針外し（リムーバー）作成",
            "ToolTip": "ハリス沿いに針のフトコロへ誘導して安全に針を外すスリット式リムーバーを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = HookRemoverDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        style = vals["style"]
        sl = vals["shaft_l"]
        sd = vals["shaft_d"]
        sr = sd * 0.5
        slit_w = vals["slit_w"]
        gl = vals["grip_l"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HookRemoverDesign")
        doc.openTransaction("CreateHookRemover")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("針外し（リムーバー）作成", lang),
                    initial_text=translate_text("グリップと強化シャフトを成形中...", lang),
                )

                # 1. グリップ成形（X <= 0 側）
                if style == 0:
                    gr_max = max(sr + 4.5, 11.0)
                    pts = [
                        FreeCAD.Vector(-gl, 0.0, 0.0),
                        FreeCAD.Vector(-gl, gr_max * 0.72, 0.0),
                        FreeCAD.Vector(-gl * 0.70, gr_max, 0.0),
                        FreeCAD.Vector(-gl * 0.25, gr_max * 0.90, 0.0),
                        FreeCAD.Vector(0.0, sr * 1.25, 0.0),
                        FreeCAD.Vector(0.0, 0.0, 0.0),
                    ]
                    bs = Part.BSplineCurve()
                    bs.interpolate(pts[1:5])
                    wire = Part.Wire([
                        Part.makeLine(pts[0], pts[1]),
                        bs.toShape(),
                        Part.makeLine(pts[4], pts[5]),
                        Part.makeLine(pts[5], pts[0]),
                    ])
                    grip = Part.Face(wire).revolve(
                        FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), 360.0
                    )
                    # 滑り止めリング溝
                    grooves = []
                    for i in range(4):
                        gx = -gl * (0.24 + i * 0.16)
                        grooves.append(
                            Part.makeTorus(
                                gr_max * 0.98, 1.3,
                                FreeCAD.Vector(gx, 0.0, 0.0),
                                FreeCAD.Vector(1.0, 0.0, 0.0),
                            )
                        )
                    grip = grip.cut(Part.makeCompound(grooves))
                    if vals["lanyard"]:
                        grip = grip.cut(
                            Part.makeCylinder(
                                3.0, gr_max * 3.0,
                                FreeCAD.Vector(-gl + 10.0, 0.0, -gr_max * 1.5),
                            )
                        )
                else:
                    # T字エルゴグリップ
                    bar_r = max(8.5, sr * 1.35)
                    t_cyl = Part.makeCylinder(
                        bar_r, gl,
                        FreeCAD.Vector(-bar_r, -gl * 0.5, 0.0),
                        FreeCAD.Vector(0.0, 1.0, 0.0),
                    )
                    b1 = Part.makeSphere(bar_r, FreeCAD.Vector(-bar_r, -gl * 0.5, 0.0))
                    b2 = Part.makeSphere(bar_r, FreeCAD.Vector(-bar_r, gl * 0.5, 0.0))
                    collar = Part.makeCone(bar_r * 0.95, sr * 1.15, bar_r + 6.0, FreeCAD.Vector(-bar_r, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0))
                    grip = t_cyl.fuse(b1).fuse(b2).fuse(collar)
                    if vals["lanyard"]:
                        grip = grip.cut(
                            Part.makeCylinder(3.0, bar_r * 3.0, FreeCAD.Vector(-bar_r, gl * 0.5 - 8.0, -bar_r * 1.5))
                        )

                bar.update(50, translate_text("先端ハリス誘導ヘッドとスリット溝を加工中...", lang))
                # 2. シャフト ＋ 丸み先端ヘッド（魚の喉を傷つけない球頭ポケット）
                r_head = max(sr * 0.92, 3.8)
                if abs(sr * 1.15 - r_head) > 0.05:
                    shaft = Part.makeCone(sr * 1.15, r_head, sl, FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0))
                else:
                    shaft = Part.makeCylinder(r_head, sl, FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0))
                tip_ball = Part.makeSphere(r_head * 1.12, FreeCAD.Vector(sl, 0.0, 0.0))
                tool_body = grip.fuse(shaft).fuse(tip_ball)

                # 先端の針フトコロ保持ポケット ＋ 斜めハリス導入スリット
                pocket_r = max(1.6, r_head * 0.54)
                pocket_depth = max(12.0, r_head * 3.2)
                pocket_cyl = Part.makeCylinder(
                    pocket_r, pocket_depth + 4.0,
                    FreeCAD.Vector(sl - pocket_depth, 0.0, 0.0),
                    FreeCAD.Vector(1.0, 0.0, 0.0),
                )
                entry_slit = Part.makeBox(
                    pocket_depth + 6.0, slit_w, r_head * 2.5,
                    FreeCAD.Vector(sl - pocket_depth, -slit_w * 0.5, 0.0),
                )
                # 針先を逃がす先端Vノッチ
                v_notch = Part.makeCylinder(
                    pocket_r * 0.95, r_head * 3.0,
                    FreeCAD.Vector(sl + r_head * 0.35, -r_head * 1.5, 0.0),
                    FreeCAD.Vector(0.0, 1.0, 0.0),
                )
                tool_body = tool_body.cut(Part.makeCompound([pocket_cyl, entry_slit, v_notch]))

                # 3Dプリント時にサポートなしで安定するよう底面をわずかにフラットカット＆Z=0接地
                bb = tool_body.BoundBox
                flat_trim = max(0.8, (bb.ZMax - bb.ZMin) * 0.06)
                trim_box = Part.makeBox(
                    bb.XLength + 20.0, bb.YLength + 20.0, 20.0,
                    FreeCAD.Vector(bb.XMin - 10.0, bb.YMin - 10.0, bb.ZMin + flat_trim - 20.0),
                )
                tool_body = tool_body.cut(trim_box)
                tool_body.translate(FreeCAD.Vector(0.0, 0.0, -tool_body.BoundBox.ZMin))

                obj = doc.addObject("Part::Feature", "Fishing_HookRemover")
                obj.Shape = tool_body
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.95, 0.42, 0.14)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeHookRemover error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('針外し生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeHookRemover", Tool_MakeHookRemover())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeSpringClamp.py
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


class SpringClampDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(SpringClampDialog, self).__init__(parent)
        self.setWindowTitle("スプリングクランプ・逆作用ピンセットの設計")
        self.resize(430, 320)
        layout = QtWidgets.QFormLayout(self)

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "一体バネ式スプリングクランプ (洗濯ばさみ型強力クリップ)",
            "逆作用ホールドピンセット (手を離すと閉じて部品を保持)",
        ])

        self.spin_len = QtWidgets.QDoubleSpinBox()
        self.spin_len.setRange(65.0, 200.0)
        self.spin_len.setValue(105.0)
        self.spin_len.setSuffix(" mm")

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(8.0, 32.0)
        self.spin_w.setValue(15.0)
        self.spin_w.setSuffix(" mm")

        self.spin_sp_t = QtWidgets.QDoubleSpinBox()
        self.spin_sp_t.setRange(1.6, 5.0)
        self.spin_sp_t.setSingleStep(0.2)
        self.spin_sp_t.setValue(2.6)
        self.spin_sp_t.setSuffix(" mm")

        self.spin_gap = QtWidgets.QDoubleSpinBox()
        self.spin_gap.setRange(0.5, 25.0)
        self.spin_gap.setSingleStep(0.5)
        self.spin_gap.setValue(1.5)
        self.spin_gap.setSuffix(" mm")

        layout.addRow("ツール形式:", self.combo_type)
        layout.addRow("全長 (L):", self.spin_len)
        layout.addRow("幅・高さ (Z):", self.spin_w)
        layout.addRow("板バネ部の肉厚:", self.spin_sp_t)
        layout.addRow("初期の先端すき間:", self.spin_gap)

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
            "W": float(self.spin_w.value()),
            "sp_t": float(self.spin_sp_t.value()),
            "gap": float(self.spin_gap.value()),
        }


class Tool_MakeSpringClamp:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "spring_clamp.png", "spring_clamp.jpg", fallback="jig.png"),
            "MenuText": "スプリングクランプ・ピンセット作成",
            "ToolTip": "サポート材なしの一体プリントで使える強力スプリングクリップと逆作用ピンセットを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = SpringClampDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        L = v["L"]
        W = v["W"]
        sp_t = v["sp_t"]
        hg = max(0.3, v["gap"] * 0.5)

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateSpringClamp")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("スプリングクランプ・ピンセット作成", lang),
                    initial_text=translate_text("コンプライアントバネ機構とアームを成形中...", lang),
                )

                if v["t_type"] == 0:
                    # C型バネリング＋前後レバーの一体スプリングクランプ
                    r_in = max(8.0, L * 0.11)
                    r_out = r_in + sp_t * 1.25
                    ring = Part.makeCylinder(r_out, W).cut(
                        Part.makeCylinder(r_in, W + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0))
                    )
                    front_open = Part.makeBox(r_out * 2.0, r_in * 1.25, W + 2.0, FreeCAD.Vector(0.0, -r_in * 0.625, -1.0))
                    spring = ring.cut(front_open)

                    x_front = L * 0.52
                    x_rear = -L * 0.48
                    arm_t = max(4.2, sp_t * 1.6)
                    arms = []
                    for sy in (1.0, -1.0):
                        pts = [
                            FreeCAD.Vector(x_rear, sy * (r_out + L * 0.15), 0.0),
                            FreeCAD.Vector(-r_in * 0.4, sy * (r_out - 0.5), 0.0),
                            FreeCAD.Vector(r_in * 0.7, sy * (r_in * 0.62), 0.0),
                            FreeCAD.Vector(x_front * 0.65, sy * (r_in * 0.85), 0.0),
                            FreeCAD.Vector(x_front, sy * hg, 0.0),
                            FreeCAD.Vector(x_front, sy * (hg + arm_t * 1.2), 0.0),
                            FreeCAD.Vector(x_front * 0.62, sy * (r_in * 0.85 + arm_t), 0.0),
                            FreeCAD.Vector(0.0, sy * (r_out + arm_t * 0.6), 0.0),
                            FreeCAD.Vector(x_rear, sy * (r_out + L * 0.15 + arm_t), 0.0),
                            FreeCAD.Vector(x_rear, sy * (r_out + L * 0.15), 0.0),
                        ]
                        arms.append(Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, W)))

                    tool_shape = spring.fuse(arms[0]).fuse(arms[1])
                    nm = "SpringClamp_OnePiece"
                else:
                    # ダイヤ型コンプライアント逆作用ピンセット（中央ダイヤを摘まむと先端が開く！）
                    x_rear = -L * 0.42
                    x_mid = 0.0
                    x_hinge = L * 0.16
                    x_tip = L * 0.58
                    y_ear = max(14.0, L * 0.17)

                    r_b = max(6.0, L * 0.07)
                    back_loop = Part.makeCylinder(r_b + sp_t, W, FreeCAD.Vector(x_rear, 0.0, 0.0)).cut(
                        Part.makeCylinder(r_b, W + 2.0, FreeCAD.Vector(x_rear, 0.0, -1.0))
                    ).cut(Part.makeBox(r_b * 2.0, (r_b + sp_t) * 2.4, W + 2.0, FreeCAD.Vector(x_rear, -(r_b + sp_t) * 1.2, -1.0)))

                    halves = []
                    for sy in (1.0, -1.0):
                        pts = [
                            FreeCAD.Vector(x_rear, sy * r_b, 0.0),
                            FreeCAD.Vector(x_mid, sy * y_ear, 0.0),
                            FreeCAD.Vector(x_hinge, sy * 2.6, 0.0),
                            FreeCAD.Vector(x_tip, sy * hg, 0.0),
                            FreeCAD.Vector(x_tip, sy * (hg + 2.4), 0.0),
                            FreeCAD.Vector(x_hinge, sy * (2.6 + sp_t * 1.15), 0.0),
                            FreeCAD.Vector(x_mid, sy * (y_ear + sp_t * 1.3), 0.0),
                            FreeCAD.Vector(x_rear, sy * (r_b + sp_t), 0.0),
                            FreeCAD.Vector(x_rear, sy * r_b, 0.0),
                        ]
                        halves.append(Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, W)))

                    # 支点ブリッジ（ここを支点にてこ作用で先端が開く）
                    fulcrum = Part.makeBox(sp_t * 1.3, (2.6 + sp_t * 0.5) * 2.0, W, FreeCAD.Vector(x_hinge - sp_t * 0.65, -(2.6 + sp_t * 0.5), 0.0))
                    tool_shape = back_loop.fuse(halves[0]).fuse(halves[1]).fuse(fulcrum)
                    nm = "ReverseTweezers_Compliant"

                obj = doc.addObject("Part::Feature", nm)
                obj.Shape = tool_shape
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.92, 0.48, 0.14)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSpringClamp error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('スプリングクランプ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeSpringClamp", Tool_MakeSpringClamp())
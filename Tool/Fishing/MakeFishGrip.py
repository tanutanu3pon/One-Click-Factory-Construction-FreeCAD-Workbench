# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeFishGrip.py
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


class FishGripDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(FishGripDialog, self).__init__(parent)
        self.setWindowTitle("フィッシュグリップ（魚つかみトング）の設計")
        self.resize(420, 320)
        layout = QtWidgets.QFormLayout(self)

        self.spin_len = QtWidgets.QDoubleSpinBox()
        self.spin_len.setRange(110.0, 260.0)
        self.spin_len.setValue(175.0)
        self.spin_len.setSuffix(" mm")

        self.spin_width = QtWidgets.QDoubleSpinBox()
        self.spin_width.setRange(12.0, 36.0)
        self.spin_width.setValue(20.0)
        self.spin_width.setSuffix(" mm")

        self.spin_open = QtWidgets.QDoubleSpinBox()
        self.spin_open.setRange(16.0, 75.0)
        self.spin_open.setValue(38.0)
        self.spin_open.setSuffix(" mm")

        self.spin_spring_t = QtWidgets.QDoubleSpinBox()
        self.spin_spring_t.setRange(2.0, 5.5)
        self.spin_spring_t.setSingleStep(0.2)
        self.spin_spring_t.setValue(3.0)
        self.spin_spring_t.setSuffix(" mm")

        self.spin_tooth_h = QtWidgets.QDoubleSpinBox()
        self.spin_tooth_h.setRange(1.5, 6.0)
        self.spin_tooth_h.setSingleStep(0.3)
        self.spin_tooth_h.setValue(3.2)
        self.spin_tooth_h.setSuffix(" mm")

        self.chk_light = QtWidgets.QCheckBox("アーム側面に軽量化・水抜きトラス穴をあける")
        self.chk_light.setChecked(True)

        layout.addRow("全長 (L):", self.spin_len)
        layout.addRow("グリップ幅 (Z厚):", self.spin_width)
        layout.addRow("先端の開口幅:", self.spin_open)
        layout.addRow("後端バネ部の肉厚:", self.spin_spring_t)
        layout.addRow("滑り止めシャーク牙の高さ:", self.spin_tooth_h)
        layout.addRow("", self.chk_light)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "L": float(self.spin_len.value()),
            "W": float(self.spin_width.value()),
            "gap": float(self.spin_open.value()),
            "sp_t": float(self.spin_spring_t.value()),
            "tooth_h": float(self.spin_tooth_h.value()),
            "truss": bool(self.chk_light.isChecked()),
        }


class Tool_MakeFishGrip:
    def GetResources(self):
        return {
            "Pixmap": _find_icon("fish_grip.png", "fish_grip.jpg", "fish.png"),
            "MenuText": "フィッシュグリップ作成",
            "ToolTip": "サポート材なしで一体プリントできる互い違い牙付きのワニ口フィッシュグリップを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = FishGripDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        L = vals["L"]
        W = vals["W"]
        half_gap = vals["gap"] * 0.5
        sp_t = vals["sp_t"]
        arm_t = max(sp_t + 3.2, 6.8)
        th = vals["tooth_h"]

        r_in = max(7.0, min(14.0, half_gap * 0.62))
        r_out = r_in + sp_t
        x_hinge = r_out + 10.0

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("FishGripDesign")
        doc.openTransaction("CreateFishGrip")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("フィッシュグリップ作成", lang),
                    initial_text=translate_text("後端リーフスプリングと上下アームを生成中...", lang),
                )

                # 1. 後端U字バネリング ＋ カラビナループ
                c_out = Part.makeCylinder(r_out, W, FreeCAD.Vector(x_hinge, 0.0, 0.0))
                c_in = Part.makeCylinder(r_in, W + 4.0, FreeCAD.Vector(x_hinge, 0.0, -2.0))
                right_cut = Part.makeBox(r_out * 2.0, r_out * 3.0, W + 4.0, FreeCAD.Vector(x_hinge, -r_out * 1.5, -2.0))
                spring_u = c_out.cut(c_in).cut(right_cut)

                lanyard_tab = Part.makeCylinder(7.0, W, FreeCAD.Vector(7.0, 0.0, 0.0))
                lanyard_bridge = Part.makeBox(x_hinge - r_out + 6.0, 10.0, W, FreeCAD.Vector(7.0, -5.0, 0.0))
                lanyard_hole = Part.makeCylinder(3.8, W + 4.0, FreeCAD.Vector(7.0, 0.0, -2.0))
                rear_part = spring_u.fuse(lanyard_tab).fuse(lanyard_bridge).cut(c_in).cut(lanyard_hole)

                bar.update(45, translate_text("互い違いシャークティース（滑り止め牙）を造形中...", lang))
                # 2. 上下アームと噛み合い牙を2Dプロファイル押し出しで構築
                arm_len = L - x_hinge
                dy = half_gap - r_in
                ang = math.atan2(dy, arm_len)
                ca, sa = math.cos(ang), math.sin(ang)

                arms = []
                truss_holes = []
                n_teeth = max(5, min(14, int((arm_len * 0.56) / 7.5)))
                t_start = arm_len * 0.36
                t_pitch = (arm_len * 0.56) / float(n_teeth)

                for sign in (1.0, -1.0):
                    # 内側面ライン（歯付き）と外側面ラインで閉ポリゴンを作成
                    p_in_0 = FreeCAD.Vector(x_hinge, sign * r_in, 0.0)
                    u_dir = FreeCAD.Vector(ca, sign * sa, 0.0)
                    n_out = FreeCAD.Vector(-sa, sign * ca, 0.0)
                    n_in = FreeCAD.Vector(sa, -sign * ca, 0.0)

                    poly_pts = [p_in_0, p_in_0 + u_dir * (t_start - 2.0)]
                    # 上アームと下アームで半ピッチずらして噛み合わせる
                    offset_s = 0.0 if sign > 0 else (t_pitch * 0.45)
                    for k in range(n_teeth):
                        s0 = t_start + offset_s + k * t_pitch
                        if s0 + t_pitch * 0.85 > arm_len - 2.0:
                            break
                        pa = p_in_0 + u_dir * s0
                        # 魚が手前に逃げないよう奥向きに傾いたカエシ牙
                        pb = p_in_0 + u_dir * (s0 + t_pitch * 0.28) + n_in * th
                        pc = p_in_0 + u_dir * (s0 + t_pitch * 0.82)
                        poly_pts.extend([pa, pb, pc])

                    p_tip_in = p_in_0 + u_dir * arm_len + n_in * (th * 1.15)
                    p_tip_out = p_in_0 + u_dir * (arm_len + 1.5) + n_out * (arm_t * 0.72)
                    p_mid_out = p_in_0 + u_dir * (arm_len * 0.45) + n_out * arm_t
                    p_base_out = FreeCAD.Vector(x_hinge, sign * r_out, 0.0)

                    poly_pts.extend([p_tip_in, p_tip_out, p_mid_out, p_base_out, p_in_0])
                    arm_face = Part.Face(Part.makePolygon(poly_pts))
                    arm_sol = arm_face.extrude(FreeCAD.Vector(0.0, 0.0, W))

                    # 外側の指掛け滑り止めリブ
                    for r_i in range(4):
                        sr_pos = arm_len * (0.20 + r_i * 0.11)
                        rc = p_in_0 + u_dir * sr_pos + n_out * (arm_t * 0.96)
                        rib = Part.makeCylinder(1.6, W, rc)
                        arm_sol = arm_sol.fuse(rib)

                    if vals["truss"] and W >= 14.0:
                        for h_i in range(3):
                            sh_pos = arm_len * (0.25 + h_i * 0.18)
                            hc = p_in_0 + u_dir * sh_pos + n_out * (arm_t * 0.48) + FreeCAD.Vector(0.0, 0.0, W * 0.5)
                            truss_holes.append(
                                Part.makeCylinder(
                                    min(W * 0.24, arm_t * 0.26), arm_t * 2.2,
                                    hc - n_out * arm_t,
                                    n_out,
                                )
                            )
                    arms.append(arm_sol)

                bar.update(80, translate_text("全体を一体化して仕上げ中...", lang))
                grip_shape = rear_part.fuse(arms[0]).fuse(arms[1])
                if truss_holes:
                    grip_shape = grip_shape.cut(Part.makeCompound(truss_holes))

                obj = doc.addObject("Part::Feature", f"FishGrip_L{int(L)}")
                obj.Shape = grip_shape
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.18, 0.22, 0.26)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeFishGrip error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('フィッシュグリップ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeFishGrip", Tool_MakeFishGrip())
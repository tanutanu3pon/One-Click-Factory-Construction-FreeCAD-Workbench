# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeLureCase.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts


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


class LureCaseDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(LureCaseDialog, self).__init__(parent)
        self.setWindowTitle("丸洗い対応ルアー・エギケースの設計")
        self.resize(430, 340)
        layout = QtWidgets.QFormLayout(self)

        self.combo_layout = QtWidgets.QComboBox()
        self.combo_layout.addItems([
            "V字フック溝クレードル式 (エギ・ミノー絡み防止)",
            "フラット個別仕切りトレイ式 (スプーン・ジグ・小物)",
        ])

        self.spin_slots = QtWidgets.QSpinBox()
        self.spin_slots.setRange(3, 12)
        self.spin_slots.setValue(5)
        self.spin_slots.setSuffix(" 列")

        self.spin_lure_l = QtWidgets.QDoubleSpinBox()
        self.spin_lure_l.setRange(65.0, 220.0)
        self.spin_lure_l.setValue(125.0)
        self.spin_lure_l.setSuffix(" mm")

        self.spin_pitch = QtWidgets.QDoubleSpinBox()
        self.spin_pitch.setRange(16.0, 48.0)
        self.spin_pitch.setValue(24.0)
        self.spin_pitch.setSuffix(" mm")

        self.spin_depth = QtWidgets.QDoubleSpinBox()
        self.spin_depth.setRange(18.0, 60.0)
        self.spin_depth.setValue(28.0)
        self.spin_depth.setSuffix(" mm")

        self.chk_drain = QtWidgets.QCheckBox("使用後にそのまま水洗いできる水抜きスリットを入れる")
        self.chk_drain.setChecked(True)

        layout.addRow("内部仕切り方式:", self.combo_layout)
        layout.addRow("収納列数:", self.spin_slots)
        layout.addRow("ルアー収容長 (内寸X):", self.spin_lure_l)
        layout.addRow("1列の幅ピッチ:", self.spin_pitch)
        layout.addRow("ケース内寸深さ (Z):", self.spin_depth)
        layout.addRow("", self.chk_drain)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "mode": self.combo_layout.currentIndex(),
            "n_slots": int(self.spin_slots.value()),
            "in_x": float(self.spin_lure_l.value()),
            "pitch_y": float(self.spin_pitch.value()),
            "in_z": float(self.spin_depth.value()),
            "drain": bool(self.chk_drain.isChecked()),
        }


class Tool_MakeLureCase:
    def GetResources(self):
        return {
            "Pixmap": _find_icon("lure_case.png", "lure_case.jpg", "fish.png"),
            "MenuText": "ルアー・エギケース作成",
            "ToolTip": "フック絡みを防ぐV溝クレードルと丸洗い水抜きスリット付きのルアーケースを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = LureCaseDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        mode = vals["mode"]
        n_slots = vals["n_slots"]
        in_x = vals["in_x"]
        pitch_y = vals["pitch_y"]
        in_y = n_slots * pitch_y
        in_z = vals["in_z"]
        wall = 2.4
        div_t = 1.8

        out_x = in_x + wall * 2.0
        out_y = in_y + wall * 2.0
        out_z = in_z + wall

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("LureCaseDesign")
        doc.openTransaction("CreateLureCase")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ルアー・エギケース作成", lang),
                    initial_text=translate_text("ケース本体と仕切りクレードルを成形中...", lang),
                )

                # 1. 下ケース外箱
                outer_box = Part.makeBox(out_x, out_y, out_z)
                inner_cut = Part.makeBox(in_x, in_y, in_z + 2.0, FreeCAD.Vector(wall, wall, wall))
                case_body = outer_box.cut(inner_cut)

                # 仕切りとV字フック溝クレードル
                add_parts = []
                if mode == 0:
                    v_h = min(in_z * 0.45, pitch_y * 0.55)
                    hook_channel_w = max(3.6, pitch_y * 0.20)
                    wedge_w = (pitch_y - hook_channel_w) * 0.5
                    for i in range(n_slots):
                        y0 = wall + i * pitch_y
                        # 左斜面ウェッジ
                        p_l = [
                            FreeCAD.Vector(0.0, y0, wall),
                            FreeCAD.Vector(0.0, y0 + wedge_w, wall),
                            FreeCAD.Vector(0.0, y0, wall + v_h),
                            FreeCAD.Vector(0.0, y0, wall),
                        ]
                        wl = Part.Face(Part.makePolygon(p_l)).extrude(FreeCAD.Vector(in_x, 0.0, 0.0))
                        wl.translate(FreeCAD.Vector(wall, 0.0, 0.0))
                        # 右斜面ウェッジ
                        p_r = [
                            FreeCAD.Vector(0.0, y0 + pitch_y - wedge_w, wall),
                            FreeCAD.Vector(0.0, y0 + pitch_y, wall),
                            FreeCAD.Vector(0.0, y0 + pitch_y, wall + v_h),
                            FreeCAD.Vector(0.0, y0 + pitch_y - wedge_w, wall),
                        ]
                        wr = Part.Face(Part.makePolygon(p_r)).extrude(FreeCAD.Vector(in_x, 0.0, 0.0))
                        wr.translate(FreeCAD.Vector(wall, 0.0, 0.0))
                        add_parts.extend([wl, wr])

                for i in range(1, n_slots):
                    yd = wall + i * pitch_y - div_t * 0.5
                    add_parts.append(Part.makeBox(in_x, div_t, in_z - 3.5, FreeCAD.Vector(wall, yd, wall)))

                for p in add_parts:
                    case_body = case_body.fuse(p)

                # 底面の水洗い排水スリット
                if vals["drain"]:
                    bar.update(55, translate_text("丸洗い用の排水・通気スリットを加工中...", lang))
                    drains = []
                    slit_lx = max(12.0, (in_x - 24.0) / 3.2)
                    for i in range(n_slots):
                        yc = wall + (i + 0.5) * pitch_y
                        for k in range(3):
                            xs = wall + 8.0 + k * ((in_x - 16.0 - slit_lx) / 2.0)
                            drains.append(Part.makeBox(slit_lx, 2.4, wall + 4.0, FreeCAD.Vector(xs, yc - 1.2, -1.5)))
                    case_body = case_body.cut(Part.makeCompound(drains))

                bar.update(78, translate_text("スナップ嵌合式の通気フタを生成中...", lang))
                # 2. スナップ嵌合式の蓋（内インサートリブ＋指掛けツマミ＋通気窓）
                clr = 0.25
                lid_h = 8.0
                lid_top = Part.makeBox(out_x, out_y, wall)
                lid_skirt = Part.makeBox(out_x, out_y, lid_h - wall, FreeCAD.Vector(0.0, 0.0, wall))
                lid_in_cut = Part.makeBox(
                    out_x + 2.0 * clr, out_y + 2.0 * clr, lid_h,
                    FreeCAD.Vector(-clr, -clr, wall),
                )
                # 外かぶせではなく内インロー嵌合フタにして外形をフラットに揃える
                plug_x = in_x - clr * 2.0
                plug_y = in_y - clr * 2.0
                plug_outer = Part.makeBox(plug_x, plug_y, 3.2, FreeCAD.Vector(wall + clr, wall + clr, wall))
                plug_inner = Part.makeBox(plug_x - wall * 2.0, plug_y - wall * 2.0, 5.0, FreeCAD.Vector(wall * 2.0 + clr, wall * 2.0 + clr, wall - 0.5))
                lid = lid_top.fuse(plug_outer.cut(plug_inner))

                if vals["drain"]:
                    lid_vents = []
                    v_lx = max(14.0, (in_x - 32.0) / 4.0)
                    for i in range(n_slots):
                        yc = wall + (i + 0.5) * pitch_y
                        for k in range(3):
                            xs = wall + 12.0 + k * ((in_x - 24.0 - v_lx) / 2.0)
                            lid_vents.append(Part.makeBox(v_lx, max(2.8, pitch_y * 0.28), wall + 2.0, FreeCAD.Vector(xs, yc - max(1.4, pitch_y * 0.14), -0.5)))
                    lid = lid.cut(Part.makeCompound(lid_vents))

                # 横に並べてプリント姿勢で配置
                lid.translate(FreeCAD.Vector(0.0, out_y + 14.0, 0.0))

                o_case = doc.addObject("Part::Feature", f"LureCase_Tray_{n_slots}Slot")
                o_case.Shape = case_body
                o_lid = doc.addObject("Part::Feature", "LureCase_SnapLid")
                o_lid.Shape = lid

                for o, col in ((o_case, (0.22, 0.34, 0.46)), (o_lid, (0.72, 0.80, 0.88))):
                    if hasattr(o, "ViewObject") and o.ViewObject:
                        o.ViewObject.ShapeColor = col
                        o.ViewObject.DisplayMode = "Shaded"

                if hasattr(o_lid, "ViewObject") and o_lid.ViewObject:
                    try:
                        o_lid.ViewObject.Transparency = 35
                    except Exception:
                        pass

                doc.recompute()
                bundle_parts(doc, "ルアー・エギケース")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeLureCase error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ルアーケース生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeLureCase", Tool_MakeLureCase())
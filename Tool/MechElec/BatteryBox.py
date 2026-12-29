# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
import os
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language

BATTERY_SPECS = {
    "単1形 (D)": {"d": 34.2, "l": 61.5, "margin_l": 6.0, "margin_d": 0.6},
    "単3形 (AA)": {"d": 14.5, "l": 50.5, "margin_l": 4.5, "margin_d": 0.4},
    "単4形 (AAA)": {"d": 10.5, "l": 44.5, "margin_l": 4.5, "margin_d": 0.4},
}


class BatteryBoxDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BatteryBoxDialog, self).__init__(parent)
        lang = get_language()

        self.setWindowTitle("電池ボックスの設計")
        self.resize(360, 320)
        layout = QtWidgets.QFormLayout(self)

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems(list(BATTERY_SPECS.keys()))

        self.spin_count = QtWidgets.QSpinBox()
        self.spin_count.setRange(1, 10)
        self.spin_count.setValue(2)
        self.spin_count.setSuffix(" pcs" if lang == "English" else " 本")

        self.group_dir = QtWidgets.QButtonGroup(self)
        self.radio_horizontal = QtWidgets.QRadioButton("水平方向 (横に並べる)")
        self.radio_straight = QtWidgets.QRadioButton("直線方向 (縦につなげる)")
        self.radio_horizontal.setChecked(True)
        self.group_dir.addButton(self.radio_horizontal, 0)
        self.group_dir.addButton(self.radio_straight, 1)

        v_layout = QtWidgets.QVBoxLayout()
        v_layout.addWidget(self.radio_horizontal)
        v_layout.addWidget(self.radio_straight)

        # 直線方向（2本以上）選択時のセル間接続構造オプション
        self.combo_straight_mode = QtWidgets.QComboBox()
        if lang == "English":
            self.combo_straight_mode.addItems([
                "With Dividers (U-Slit for Wiring & Contacts)",
                "Direct Contact (No Dividers / End-to-End)"
            ])
            straight_mode_label = "Series Connection:"
        else:
            self.combo_straight_mode.addItems([
                "仕切りあり (U字導通・配線スリット付き)",
                "直接接触 (仕切りなし・電池同士を直結)"
            ])
            straight_mode_label = "直列の接続方式:"

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(1.5, 5.0)
        self.spin_wall.setValue(2.5)
        self.spin_wall.setSuffix(" mm")

        self.check_heat_hole = QtWidgets.QCheckBox("底面に軽量化・排熱用の穴をあける")
        self.check_heat_hole.setChecked(True)

        layout.addRow("電池の種類:", self.combo_type)
        layout.addRow("配置本数:", self.spin_count)
        layout.addRow("繋げる方向:", v_layout)
        layout.addRow(straight_mode_label, self.combo_straight_mode)
        layout.addRow("外壁の厚み:", self.spin_wall)
        layout.addRow("", self.check_heat_hole)

        self.radio_horizontal.toggled.connect(self._update_straight_mode_state)
        self.radio_straight.toggled.connect(self._update_straight_mode_state)
        self.spin_count.valueChanged.connect(self._update_straight_mode_state)
        self._update_straight_mode_state()

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _update_straight_mode_state(self, *args):
        is_multi_straight = self.radio_straight.isChecked() and (self.spin_count.value() >= 2)
        self.combo_straight_mode.setEnabled(is_multi_straight)

    def get_values(self):
        direction = "Horizontal" if self.radio_horizontal.isChecked() else "Straight"
        straight_mode = "Divided" if self.combo_straight_mode.currentIndex() == 0 else "Direct"
        return (
            self.combo_type.currentIndex(),
            self.spin_count.value(),
            direction,
            self.spin_wall.value(),
            self.check_heat_hole.isChecked(),
            straight_mode
        )


class Tool_MakeBatteryBox:
    def GetResources(self):
        icon_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "icons", "battery.png"
        ).replace('\\', '/')
        return {
            'Pixmap': icon_path,
            'MenuText': "電池ボックス作成",
            'ToolTip': "条件を指定して最適な電池ボックスを生成します"
        }

    def Activated(self):
        d = BatteryBoxDialog(FreeCADGui.getMainWindow())
        if d.exec_() != QtWidgets.QDialog.Accepted:
            return

        b_type_idx, b_count, b_dir, wall_t, need_hole, straight_mode = d.get_values()
        self.create_battery_box(b_type_idx, b_count, b_dir, wall_t, need_hole, straight_mode)

    def _make_u_channel_solid(self, cx, y_start, length_y, half_w, center_z, top_z):
        """
        XZ平面上の半円底U字断面（中心 cx, center_z、半径 half_w、上端 top_z）を
        Y方向へ length_y 押し出した単一ソリッドを生成する
        """
        p_tl = FreeCAD.Vector(cx - half_w, y_start, top_z)
        p_ml = FreeCAD.Vector(cx - half_w, y_start, center_z)
        p_bot = FreeCAD.Vector(cx, y_start, center_z - half_w)
        p_mr = FreeCAD.Vector(cx + half_w, y_start, center_z)
        p_tr = FreeCAD.Vector(cx + half_w, y_start, top_z)

        e_left = Part.makeLine(p_tl, p_ml)
        e_arc = Part.Arc(p_ml, p_bot, p_mr).toShape()
        e_right = Part.makeLine(p_mr, p_tr)
        e_top = Part.makeLine(p_tr, p_tl)

        wire = Part.Wire([e_left, e_arc, e_right, e_top])
        face = Part.Face(wire)
        return face.extrude(FreeCAD.Vector(0, length_y, 0))

    def _subtract_group(self, base_shape, cutters):
        """空間的に分離したカッター群を一括減算し、失敗時は順次減算にフォールバックする"""
        if not cutters:
            return base_shape
        if len(cutters) == 1:
            return base_shape.cut(cutters[0])
        try:
            res = base_shape.cut(Part.makeCompound(cutters))
            if not res.isNull() and len(res.Solids) > 0:
                return res
        except Exception:
            pass

        acc = base_shape
        for c in cutters:
            acc = acc.cut(c)
        return acc

    def create_battery_box(
        self, b_type_idx, b_count, b_dir, wall_t, need_hole, straight_mode="Divided"
    ):
        lang = get_language()
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("BatteryBoxDesign")

        keys = list(BATTERY_SPECS.keys())
        spec = BATTERY_SPECS[keys[b_type_idx]]
        batt_d = spec["d"]
        batt_l = spec["l"]
        slot_w = batt_d + spec["margin_d"]
        slot_l = batt_l + spec["margin_l"]
        radius = slot_w / 2.0

        divider_t = 1.8 if b_type_idx == 0 else 1.5
        is_direct_series = (b_dir == "Straight" and b_count >= 2 and straight_mode == "Direct")

        if b_dir == "Horizontal":
            total_w = (slot_w * b_count) + (divider_t * (b_count - 1)) + (wall_t * 2.0)
            total_l = slot_l + (wall_t * 2.0)
        elif is_direct_series:
            # 電池同士を直接接触させる直列全長（電池実長×本数 ＋ 両端金具用マージン1組分 ＋ 個体差余裕）
            inner_series_l = (batt_l * b_count) + spec["margin_l"] + (0.4 * (b_count - 1))
            total_w = slot_w + (wall_t * 2.0)
            total_l = inner_series_l + (wall_t * 2.0)
        else:
            total_w = slot_w + (wall_t * 2.0)
            total_l = (slot_l * b_count) + (divider_t * (b_count - 1)) + (wall_t * 2.0)

        total_h = radius + (batt_d * 0.35) + wall_t
        axis_z = wall_t + radius
        cut_top_z = total_h + 2.0

        doc.openTransaction("CreateBatteryBox")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("電池BOX生成", lang),
                    initial_text=translate_text("仕切り壁の計算中...", lang)
                )

                bar.update(20, translate_text("外殻（ベース）を作成中...", lang))
                box_shape = Part.makeBox(total_w, total_l, total_h)

                bar.update(50, translate_text("電池スロットおよび穴の形状を計算・減算中...", lang))

                slot_cutters = []
                div_cutters = []
                heat_holes = []
                wire_holes = []

                hole_w = slot_w * 0.5
                hole_h = wall_t + 4.0
                wire_hole_radius = 1.25 if b_type_idx == 0 else 1.0
                wire_hole_len = wall_t + 4.0

                # --- A. 水平方向（横並び） ---
                if b_dir == "Horizontal":
                    hole_l = max(8.0, slot_l - 10.0)
                    for i in range(b_count):
                        cx = wall_t + i * (slot_w + divider_t) + radius
                        sy = wall_t

                        slot_cutters.append(
                            self._make_u_channel_solid(cx, sy, slot_l, radius, axis_z, cut_top_z)
                        )

                        # 電池をつまみ出しやすくするため横仕切り壁の上部1/3をカット
                        if i > 0:
                            div_x = wall_t + i * (slot_w + divider_t) - divider_t
                            remaining_h = total_h * (2.0 / 3.0)
                            cut_h = total_h - remaining_h + 2.0
                            div_cutters.append(
                                Part.makeBox(
                                    divider_t, slot_l, cut_h,
                                    FreeCAD.Vector(div_x, wall_t, remaining_h)
                                )
                            )

                        if need_hole:
                            hy = sy + (slot_l - hole_l) / 2.0
                            heat_holes.append(
                                Part.makeBox(
                                    hole_w, hole_l, hole_h,
                                    FreeCAD.Vector(cx - (hole_w / 2.0), hy, -2.0)
                                )
                            )

                        # 各スロット前後の外壁端子穴
                        wire_holes.append(
                            Part.makeCylinder(
                                wire_hole_radius, wire_hole_len,
                                FreeCAD.Vector(cx, -2.0, axis_z),
                                FreeCAD.Vector(0, 1, 0)
                            )
                        )
                        wire_holes.append(
                            Part.makeCylinder(
                                wire_hole_radius, wire_hole_len,
                                FreeCAD.Vector(cx, total_l - wall_t - 2.0, axis_z),
                                FreeCAD.Vector(0, 1, 0)
                            )
                        )

                # --- B. 直線方向（直接接触・仕切りなし直結） ---
                elif is_direct_series:
                    cx = wall_t + radius
                    inner_l = total_l - (wall_t * 2.0)

                    # 遮蔽物のない1本の連続スロット（電池同士の＋極と－極が直接接触）
                    slot_cutters.append(
                        self._make_u_channel_solid(cx, wall_t, inner_l, radius, axis_z, cut_top_z)
                    )

                    if need_hole:
                        # 底面剛性を保つため、電池継ぎ目位置に10mmの梁を残してセルごとに排熱穴を配置
                        cell_pitch = inner_l / float(b_count)
                        seg_hole_l = max(8.0, cell_pitch - 10.0)
                        for i in range(b_count):
                            hy = wall_t + i * cell_pitch + (cell_pitch - seg_hole_l) / 2.0
                            heat_holes.append(
                                Part.makeBox(
                                    hole_w, seg_hole_l, hole_h,
                                    FreeCAD.Vector(cx - (hole_w / 2.0), hy, -2.0)
                                )
                            )

                    # 両端外壁（手前・奥）のセンター端子穴
                    wire_holes.append(
                        Part.makeCylinder(
                            wire_hole_radius, wire_hole_len,
                            FreeCAD.Vector(cx, -2.0, axis_z),
                            FreeCAD.Vector(0, 1, 0)
                        )
                    )
                    wire_holes.append(
                        Part.makeCylinder(
                            wire_hole_radius, wire_hole_len,
                            FreeCAD.Vector(cx, total_l - wall_t - 2.0, axis_z),
                            FreeCAD.Vector(0, 1, 0)
                        )
                    )

                # --- C. 直線方向（仕切りあり：U字導通・配線スリット付き / または1本） ---
                else:
                    cx = wall_t + radius
                    hole_l = max(8.0, slot_l - 10.0)
                    # プラス極突起・中間金具・リード線が余裕で通り、かつ電池の肩を保持できるU字開口半径
                    pass_r = batt_d * (0.20 if b_type_idx == 0 else 0.23)

                    for i in range(b_count):
                        sy = wall_t + i * (slot_l + divider_t)

                        slot_cutters.append(
                            self._make_u_channel_solid(cx, sy, slot_l, radius, axis_z, cut_top_z)
                        )

                        # 電池間の内部仕切り壁にU字導通・配線スリットを貫通加工（密閉防止）
                        if i > 0:
                            div_y = sy - divider_t
                            div_cutters.append(
                                self._make_u_channel_solid(
                                    cx, div_y - 0.5, divider_t + 1.0,
                                    pass_r, axis_z, cut_top_z
                                )
                            )

                        if need_hole:
                            hy = sy + (slot_l - hole_l) / 2.0
                            heat_holes.append(
                                Part.makeBox(
                                    hole_w, hole_l, hole_h,
                                    FreeCAD.Vector(cx - (hole_w / 2.0), hy, -2.0)
                                )
                            )

                    # 両端外壁（手前・奥）のセンター端子穴（1本指定時も両方確実に貫通）
                    wire_holes.append(
                        Part.makeCylinder(
                            wire_hole_radius, wire_hole_len,
                            FreeCAD.Vector(cx, -2.0, axis_z),
                            FreeCAD.Vector(0, 1, 0)
                        )
                    )
                    wire_holes.append(
                        Part.makeCylinder(
                            wire_hole_radius, wire_hole_len,
                            FreeCAD.Vector(cx, total_l - wall_t - 2.0, axis_z),
                            FreeCAD.Vector(0, 1, 0)
                        )
                    )

                box_shape = self._subtract_group(box_shape, slot_cutters)
                box_shape = self._subtract_group(box_shape, div_cutters)
                box_shape = self._subtract_group(box_shape, heat_holes)

                bar.update(80, translate_text("端子穴をセンターに配置中...", lang))
                box_shape = self._subtract_group(box_shape, wire_holes)

                bar.update(90, translate_text("FreeCADへモデルを出力中...", lang))
                obj_box = doc.addObject("Part::Feature", "BatteryHolder")
                obj_box.Shape = box_shape.removeSplitter()
                obj_box.ViewObject.ShapeColor = (0.75, 0.75, 0.75)

                bar.update(100, translate_text("完了", lang))

            doc.commitTransaction()
            doc.recompute()
            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"BatteryBox creation error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"An error occurred during creation:\n{str(e)}"
                if lang == "English"
                else f"生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Ring_BatteryBox', Tool_MakeBatteryBox())
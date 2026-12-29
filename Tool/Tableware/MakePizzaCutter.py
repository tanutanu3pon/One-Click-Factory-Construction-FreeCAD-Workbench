# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Tableware/MakePizzaCutter.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts

_pizza_anim_window = None


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class PizzaAnimControlDialog(TranslatedDialog):
    """ピザカッター回転動作確認用のコンパクト制御小窓"""
    def __init__(self, doc_name, obj_name, parent=None):
        super(PizzaAnimControlDialog, self).__init__(parent)
        self.doc_name = doc_name
        self.obj_name = obj_name
        self.angle = 0.0

        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Rotation Preview" if is_en else "回転動作確認")
        if hasattr(QtCore.Qt, "WindowType"):
            flags = QtCore.Qt.WindowType.Window | QtCore.Qt.WindowType.WindowStaysOnTopHint
        else:
            flags = QtCore.Qt.Window | QtCore.Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)

        if hasattr(QtCore.Qt, "WidgetAttribute"):
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose, True)
        else:
            self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)

        self.resize(270, 115)

        layout = QtWidgets.QVBoxLayout(self)
        lbl = QtWidgets.QLabel(
            "Previewing blade wheel rotation..." if is_en else "回転刃の動作プレビュー中"
        )
        align_center = (
            QtCore.Qt.AlignmentFlag.AlignCenter
            if hasattr(QtCore.Qt, "AlignmentFlag")
            else QtCore.Qt.AlignCenter
        )
        lbl.setAlignment(align_center)
        layout.addWidget(lbl)

        btn_layout = QtWidgets.QHBoxLayout()
        self.btn_toggle = QtWidgets.QPushButton("Pause" if is_en else "一時停止")
        self.btn_toggle.setCheckable(True)
        self.btn_toggle.setChecked(True)
        self.btn_toggle.toggled.connect(self.on_toggle)

        btn_stop = QtWidgets.QPushButton("Stop & Close" if is_en else "停止して閉じる")
        btn_stop.clicked.connect(self.close)

        btn_layout.addWidget(self.btn_toggle)
        btn_layout.addWidget(btn_stop)
        layout.addLayout(btn_layout)

        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self.update_spin)
        self.move_to_corner()
        self.timer.start()

    def move_to_corner(self):
        if self.parent():
            rect = self.parent().geometry()
            self.move(rect.x() + rect.width() - self.width() - 40, rect.y() + 120)

    def on_toggle(self, checked):
        lang = get_language()
        if checked:
            self.btn_toggle.setText("Pause" if lang == "English" else "一時停止")
            if not self.timer.isActive():
                self.timer.start()
        else:
            self.btn_toggle.setText("Play" if lang == "English" else "再生")
            if self.timer.isActive():
                self.timer.stop()

    def update_spin(self):
        if not self.doc_name or self.doc_name not in FreeCAD.listDocuments():
            self.stop_and_cleanup()
            self.close()
            return

        doc = FreeCAD.getDocument(self.doc_name)
        obj = doc.getObject(self.obj_name) if doc else None
        if obj is None:
            self.stop_and_cleanup()
            self.close()
            return

        self.angle = (self.angle + 8.0) % 360.0
        obj.Placement.Rotation = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), self.angle)
        FreeCADGui.updateGui()

    def stop_and_cleanup(self):
        global _pizza_anim_window
        if getattr(self, "timer", None) is not None:
            if self.timer.isActive():
                self.timer.stop()
        if _pizza_anim_window is self:
            _pizza_anim_window = None

    def closeEvent(self, event):
        self.stop_and_cleanup()
        super(PizzaAnimControlDialog, self).closeEvent(event)


class PizzaCutterDialog(TranslatedDialog):
    """3Dプリント組立対応ピザカッターの設計ダイアログ"""
    def __init__(self, parent=None):
        super(PizzaCutterDialog, self).__init__(parent)
        self.setWindowTitle("3Dプリント組立対応ピザカッター工場")
        self.resize(390, 310)

        layout = QtWidgets.QFormLayout(self)

        self.spin_wheel_d = QtWidgets.QDoubleSpinBox()
        self.spin_wheel_d.setRange(30.0, 150.0)
        self.spin_wheel_d.setValue(65.0)
        self.spin_wheel_d.setSuffix(" mm")

        self.spin_handle_l = QtWidgets.QDoubleSpinBox()
        self.spin_handle_l.setRange(50.0, 300.0)
        self.spin_handle_l.setValue(105.0)
        self.spin_handle_l.setSuffix(" mm")

        self.spin_blade_t = QtWidgets.QDoubleSpinBox()
        self.spin_blade_t.setRange(0.8, 4.0)
        self.spin_blade_t.setValue(1.5)
        self.spin_blade_t.setSingleStep(0.1)
        self.spin_blade_t.setSuffix(" mm")

        self.spin_clearance = QtWidgets.QDoubleSpinBox()
        self.spin_clearance.setRange(0.1, 1.0)
        self.spin_clearance.setValue(0.30)
        self.spin_clearance.setSingleStep(0.05)
        self.spin_clearance.setSuffix(" mm")

        self.check_animate = QtWidgets.QCheckBox("生成後にCAD上で回転動作を確認する")
        self.check_animate.setChecked(True)

        layout.addRow("<b>回転刃の直径 (カッター径):</b>", self.spin_wheel_d)
        layout.addRow("<b>持ち手（柄）の長さ:</b>", self.spin_handle_l)
        layout.addRow("<b>刃の厚み:</b>", self.spin_blade_t)
        layout.addRow("<b>ピンと穴の組み立てクリアランス:</b>", self.spin_clearance)
        layout.addRow("<b>ワッシャー厚み (固定):</b>", QtWidgets.QLabel("3.0 mm (固定)"))
        layout.addRow("", self.check_animate)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "wheel_d": self.spin_wheel_d.value(),
            "handle_l": self.spin_handle_l.value(),
            "blade_t": self.spin_blade_t.value(),
            "clearance": self.spin_clearance.value(),
            "animate": self.check_animate.isChecked()
        }


class Tool_MakePizzaCutter:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "pizza_cutter.png").replace('\\', '/')
        return {
            'Pixmap': icon_path if os.path.exists(icon_path) else "",
            'MenuText': "ピザカッターの作成",
            'ToolTip': "治具と刃の間に厚み3mmのワッシャーを挟み込んだ3Dプリント組立対応ピザカッターを生成します"
        }

    def _stop_existing_animation(self):
        global _pizza_anim_window
        win = _pizza_anim_window
        _pizza_anim_window = None
        if win is not None:
            try:
                win.stop_and_cleanup()
                win.close()
            except RuntimeError:
                # 既にQt側で破棄済みの場合は無視
                pass
            except Exception:
                pass

    def Activated(self):
        global _pizza_anim_window
        lang = get_language()

        # 既存の回転タイマーがあれば確実に停止・破棄してからダイアログを開く
        self._stop_existing_animation()

        d = PizzaCutterDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(d) != QtWidgets.QDialog.Accepted:
            return
        vals = d.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("PizzaCutterDesign")

        wheel_r = vals["wheel_d"] / 2.0
        handle_l = vals["handle_l"]
        blade_t = vals["blade_t"]
        clearance = vals["clearance"]
        do_animate = vals["animate"]

        WASHER_THICKNESS = 3.0  # 厚み3.0mm（固定）

        doc.openTransaction("CreatePizzaCutter")
        begin_parts(doc)
        obj_blade = None

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("3Dプリントピザカッター工場", lang),
                    initial_text=translate_text("1. 貫通穴付き回転刃を成形中...", lang)
                )

                pin_r = max(3.0, wheel_r * 0.08)                   # 軸ピンの半径
                hole_r = pin_r + clearance                         # 刃・ワッシャー・アーム共通の貫通穴半径
                washer_r = min(pin_r + 4.5, wheel_r * 0.55)        # ワッシャー外半径

                # ---------------------------------------------------------
                # 1. 回転刃（両刃テーパー断面を回転成形 ＋ 肉抜き窓）
                # ---------------------------------------------------------
                bar.update(20, translate_text("1. 回転刃と軸穴（ピン穴）を精密カット中...", lang))

                half_t = blade_t / 2.0
                bevel_w = min(max(blade_t * 2.5, 4.5), (wheel_r - washer_r) * 0.60)
                bevel_start_r = max(washer_r + 0.5, wheel_r - bevel_w)

                # XZ平面上の両刃断面（内径 hole_r -> 平坦部 bevel_start_r -> 鋭利な刃先 wheel_r）
                p0 = FreeCAD.Vector(hole_r, 0, -half_t)
                p1 = FreeCAD.Vector(bevel_start_r, 0, -half_t)
                p2 = FreeCAD.Vector(wheel_r, 0, 0.0)
                p3 = FreeCAD.Vector(bevel_start_r, 0, half_t)
                p4 = FreeCAD.Vector(hole_r, 0, half_t)

                blade_wire = Part.makePolygon([p0, p1, p2, p3, p4, p0])
                blade_face = Part.Face(blade_wire)
                blade_shape = blade_face.revolve(
                    FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0
                )

                # 軸穴を傷つけず回転が視覚的にわかる3箇所の等配肉抜き丸窓
                inner_span = bevel_start_r - washer_r
                if inner_span >= 4.0:
                    win_pos_r = (washer_r + bevel_start_r) * 0.5
                    win_r = min(4.0, inner_span * 0.25)
                else:
                    win_pos_r = (hole_r + bevel_start_r) * 0.5
                    win_r = min(3.0, (bevel_start_r - hole_r) * 0.22)

                if win_r >= 0.8:
                    win_cutters = []
                    for k in range(3):
                        ang = math.radians(k * 120.0)
                        wx = win_pos_r * math.cos(ang)
                        wy = win_pos_r * math.sin(ang)
                        win_cyl = Part.makeCylinder(
                            win_r, blade_t * 3.0,
                            FreeCAD.Vector(wx, wy, -blade_t * 1.5),
                            FreeCAD.Vector(0, 0, 1)
                        )
                        win_cutters.append(win_cyl)
                    blade_shape = blade_shape.cut(Part.makeCompound(win_cutters))

                # ---------------------------------------------------------
                # 2. 独立したワッシャーパーツ（固定厚み 3.0mm）
                # ---------------------------------------------------------
                bar.update(40, translate_text("2. 治具と刃の間に配置する厚み3mmワッシャーを成形中...", lang))

                washer_z_start = half_t + clearance
                washer_solid = Part.makeCylinder(
                    washer_r, WASHER_THICKNESS,
                    FreeCAD.Vector(0, 0, washer_z_start), FreeCAD.Vector(0, 0, 1)
                )
                washer_hole = Part.makeCylinder(
                    hole_r, WASHER_THICKNESS * 3.0,
                    FreeCAD.Vector(0, 0, washer_z_start - WASHER_THICKNESS), FreeCAD.Vector(0, 0, 1)
                )
                washer_shape = washer_solid.cut(washer_hole)

                # ---------------------------------------------------------
                # 3. 本体フレーム（ワッシャー厚3mm分オフセットさせたアーム）
                # ---------------------------------------------------------
                bar.update(60, translate_text("3. ワッシャー分浮かせて固定した本体治具アームを成形中...", lang))

                stem_w = max(16.0, washer_r * 2.0)
                stem_t = 3.5
                handle_start_y = wheel_r + 10.0
                arm_z_pos = washer_z_start + WASHER_THICKNESS + clearance

                stem_box = Part.makeBox(stem_w, handle_start_y, stem_t)
                stem_box.translate(FreeCAD.Vector(-stem_w / 2.0, 0, arm_z_pos))

                arm_cyl = Part.makeCylinder(
                    stem_w / 2.0, stem_t,
                    FreeCAD.Vector(0, 0, arm_z_pos), FreeCAD.Vector(0, 0, 1)
                )
                stem_arm = stem_box.fuse(arm_cyl)

                arm_hole = Part.makeCylinder(
                    hole_r, stem_t * 4.0,
                    FreeCAD.Vector(0, 0, arm_z_pos - stem_t), FreeCAD.Vector(0, 0, 1)
                )
                stem_arm = stem_arm.cut(arm_hole)

                # フィンガーガード
                guard_w = 32.0
                guard_l = 16.0
                guard_center_z = -35.0 + stem_t / 2.0 + arm_z_pos

                guard_arc = Part.makeCylinder(
                    35.0, guard_w,
                    FreeCAD.Vector(-guard_w / 2.0, handle_start_y, guard_center_z),
                    FreeCAD.Vector(1, 0, 0)
                )
                guard_inner = Part.makeCylinder(
                    32.0, guard_w,
                    FreeCAD.Vector(-guard_w / 2.0, handle_start_y, guard_center_z),
                    FreeCAD.Vector(1, 0, 0)
                )
                guard_plate = guard_arc.cut(guard_inner)

                guard_box = Part.makeBox(guard_w * 2.0, guard_l, 50.0)
                guard_box.translate(FreeCAD.Vector(-guard_w, handle_start_y - guard_l / 2.0, -20.0))
                guard_final = guard_plate.common(guard_box)

                # 口金リング
                ferrule_r1 = 8.5
                ferrule_r2 = 10.0
                ferrule_h = 12.0
                ferrule = Part.makeCone(
                    ferrule_r1, ferrule_r2, ferrule_h,
                    FreeCAD.Vector(0, handle_start_y, arm_z_pos + stem_t / 2.0),
                    FreeCAD.Vector(0, 1, 0)
                )

                # ハンドル
                grip_start_y = handle_start_y + ferrule_h
                r_start = ferrule_r2
                r_mid = 12.5
                r_end = 9.5

                pts_handle = [
                    FreeCAD.Vector(r_start, grip_start_y, 0),
                    FreeCAD.Vector(r_mid, grip_start_y + handle_l * 0.45, 0),
                    FreeCAD.Vector(r_end * 1.1, grip_start_y + handle_l * 0.90, 0),
                    FreeCAD.Vector(0, grip_start_y + handle_l, 0)
                ]
                c_handle = Part.BSplineCurve()
                c_handle.buildFromPoles(pts_handle)

                edge_start = Part.makeLine(
                    FreeCAD.Vector(0, grip_start_y, 0),
                    FreeCAD.Vector(r_start, grip_start_y, 0)
                )
                axis_line = Part.makeLine(
                    FreeCAD.Vector(0, grip_start_y + handle_l, 0),
                    FreeCAD.Vector(0, grip_start_y, 0)
                )

                wire_handle = Part.Wire([edge_start, c_handle.toShape(), axis_line])
                face_handle = Part.Face(wire_handle)

                handle_solid = face_handle.revolve(
                    FreeCAD.Vector(0, grip_start_y, 0), FreeCAD.Vector(0, 1, 0), 360.0
                )
                handle_solid.translate(FreeCAD.Vector(0, 0, arm_z_pos + stem_t / 2.0))

                frame_body_solid = stem_arm.fuse(guard_final).fuse(ferrule).fuse(handle_solid)

                # ---------------------------------------------------------
                # 4. 組立可能な片側ヘッド付き貫通軸ピン ＆ 独立抜け止めキャップ
                # ---------------------------------------------------------
                bar.update(80, translate_text("4. 貫通軸ピンを成形中...", lang))

                cap_r = pin_r + 2.5
                head_t = 2.0
                retainer_t = 2.4

                # ピン背面ヘッド（片側のみ：刃・ワッシャー・アームの穴を背面から貫通できる）
                pin_z_min = -half_t - clearance
                pin_z_shoulder = arm_z_pos + stem_t + clearance  # スラスト隙間を保証する段付き位置
                pin_shaft_len = pin_z_shoulder - pin_z_min

                head_back = Part.makeCylinder(
                    cap_r, head_t,
                    FreeCAD.Vector(0, 0, pin_z_min - head_t), FreeCAD.Vector(0, 0, 1)
                )
                pin_shaft = Part.makeCylinder(
                    pin_r, pin_shaft_len,
                    FreeCAD.Vector(0, 0, pin_z_min), FreeCAD.Vector(0, 0, 1)
                )

                # 先端の段付き圧入ボス（半径 boss_r < pin_r < hole_r のため全穴を通過可能）
                boss_r = max(1.8, pin_r * 0.65)
                chamfer_tip_h = 0.5
                boss_cyl = Part.makeCylinder(
                    boss_r, retainer_t - chamfer_tip_h,
                    FreeCAD.Vector(0, 0, pin_z_shoulder), FreeCAD.Vector(0, 0, 1)
                )
                boss_tip = Part.makeCone(
                    boss_r, max(1.0, boss_r - 0.35), chamfer_tip_h,
                    FreeCAD.Vector(0, 0, pin_z_shoulder + retainer_t - chamfer_tip_h),
                    FreeCAD.Vector(0, 0, 1)
                )
                pin_solid = head_back.fuse(pin_shaft).fuse(boss_cyl).fuse(boss_tip)

                # アーム外側からボスに差し込んで固定する独立抜け止めキャップ
                press_fit_tol = min(0.12, max(0.05, clearance * 0.35))
                cap_hole_r = boss_r + press_fit_tol
                cap_outer = Part.makeCylinder(
                    cap_r, retainer_t,
                    FreeCAD.Vector(0, 0, pin_z_shoulder), FreeCAD.Vector(0, 0, 1)
                )
                cap_inner = Part.makeCylinder(
                    cap_hole_r, retainer_t * 3.0,
                    FreeCAD.Vector(0, 0, pin_z_shoulder - retainer_t), FreeCAD.Vector(0, 0, 1)
                )
                retainer_cap_shape = cap_outer.cut(cap_inner)

                # ---------------------------------------------------------
                # 5. 独立5パーツの出力
                # ---------------------------------------------------------
                bar.update(92, translate_text("FreeCADへ独立パーツを出力中...", lang))

                # 1. 本体フレーム
                obj_frame = doc.addObject("Part::Feature", "PizzaCutter_BodyFrame")
                obj_frame.Shape = frame_body_solid.removeSplitter()
                obj_frame.ViewObject.ShapeColor = (0.80, 0.65, 0.45)
                obj_frame.ViewObject.DisplayMode = "Shaded"

                # 2. 回転刃
                obj_blade = doc.addObject("Part::Feature", "PizzaCutter_BladeWheel")
                obj_blade.Shape = blade_shape.removeSplitter()
                obj_blade.ViewObject.ShapeColor = (0.90, 0.90, 0.95)
                obj_blade.ViewObject.DisplayMode = "Shaded"
                if hasattr(obj_blade.ViewObject, "Shininess"):
                    obj_blade.ViewObject.Shininess = 0.95

                # 3. 独立ワッシャー (厚み3mm)
                obj_washer = doc.addObject("Part::Feature", "PizzaCutter_Washer_3mm")
                obj_washer.Shape = washer_shape.removeSplitter()
                obj_washer.ViewObject.ShapeColor = (0.95, 0.25, 0.15)
                obj_washer.ViewObject.DisplayMode = "Shaded"

                # 4. 片側ヘッド付き貫通軸ピン
                obj_pin = doc.addObject("Part::Feature", "PizzaCutter_RetainingPin")
                obj_pin.Shape = pin_solid.removeSplitter()
                obj_pin.ViewObject.ShapeColor = (0.30, 0.35, 0.40)
                obj_pin.ViewObject.DisplayMode = "Shaded"

                # 5. 抜け止め固定キャップ
                obj_cap = doc.addObject("Part::Feature", "PizzaCutter_RetainingCap")
                obj_cap.Shape = retainer_cap_shape.removeSplitter()
                obj_cap.ViewObject.ShapeColor = (0.22, 0.26, 0.32)
                obj_cap.ViewObject.DisplayMode = "Shaded"

                bar.update(100, translate_text("完了しました！", lang))

            bundle_parts(doc, "ピザカッター")
            doc.commitTransaction()
            doc.recompute()
            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

            if do_animate and obj_blade is not None:
                self._stop_existing_animation()
                _pizza_anim_window = PizzaAnimControlDialog(
                    doc.Name, obj_blade.Name, parent=FreeCADGui.getMainWindow()
                )
                _pizza_anim_window.show()

        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Pizza Cutter creation error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"An error occurred during creation:\n{str(e)}"
                if lang == "English"
                else f"生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Ring_MakePizzaCutter', Tool_MakePizzaCutter())
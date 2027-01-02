# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/ModelPresenter.py
import os
import math
import FreeCAD
import FreeCADGui

from Core.QtCompat import QtWidgets, QtCore, QtGui
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language, tr as _t

# モードレスダイアログのGC破棄防止用モジュール参照
_presenter_dialog_window = None


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class ModelPresenterDialog(TranslatedDialog):
    """3Dモデル演出・プレゼンター（モードレス・ライト/カメラ復元対応）"""
    def __init__(self, doc_name, parent=None):
        super(ModelPresenterDialog, self).__init__(parent)
        self.doc_name = doc_name
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self._on_spin_tick)

        self._light_snapshots = []
        self._cam_snapshot = None
        self._orig_obj_colors = {}
        self._lights_modified = False
        self._cam_modified = False

        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle(_t("3Dモデル演出プレゼンター", "3D Model Presenter"))
        if hasattr(QtCore.Qt, "WindowType"):
            flags = QtCore.Qt.WindowType.Window | QtCore.Qt.WindowType.WindowStaysOnTopHint
        else:
            flags = QtCore.Qt.Window | QtCore.Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)

        if hasattr(QtCore.Qt, "WidgetAttribute"):
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose, True)
        else:
            self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)

        self.resize(360, 320)
        self._capture_scene_snapshot()
        self._build_ui(is_en)
        self._move_to_corner()

    def _move_to_corner(self):
        if self.parent():
            rect = self.parent().geometry()
            x = rect.x() + rect.width() - self.width() - 36
            y = rect.y() + 110
            self.move(max(20, x), max(40, y))

    def _build_ui(self, is_en):
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()

        self.combo_palette = QtWidgets.QComboBox()
        self.palettes = {
            _t("ニュートラル", "Studio Neutral"): (0.85, 0.86, 0.88),
            _t("ゴールド", "Warm Gold"): (0.96, 0.82, 0.42),
            _t("シルバー", "Cool Silver"): (0.78, 0.83, 0.90),
            _t("ローズ銅", "Rose Copper"): (0.90, 0.58, 0.52),
            _t("エメラルド", "Emerald Jade"): (0.35, 0.76, 0.62),
        }
        self.combo_palette.addItems(list(self.palettes.keys()))
        form.addRow("Palette:" if is_en else "カラーパレット:", self.combo_palette)

        self.slider_light = QtWidgets.QSlider(
            QtCore.Qt.Orientation.Horizontal if hasattr(QtCore.Qt, "Orientation") else QtCore.Qt.Horizontal
        )
        self.slider_light.setRange(20, 200)
        self.slider_light.setValue(110)
        form.addRow("Light Intensity:" if is_en else "ライト強さ (%):", self.slider_light)

        self.spin_speed = QtWidgets.QDoubleSpinBox()
        self.spin_speed.setRange(0.2, 10.0)
        self.spin_speed.setValue(2.0)
        self.spin_speed.setSuffix(" deg/tick")
        form.addRow("Orbit Speed:" if is_en else "旋回速度:", self.spin_speed)

        layout.addLayout(form)

        row_apply = QtWidgets.QHBoxLayout()
        self.btn_apply = QtWidgets.QPushButton("Apply Style & Light" if is_en else "演出・ライト適用")
        self.btn_apply.clicked.connect(self.apply_presentation)
        row_apply.addWidget(self.btn_apply)

        self.btn_turntable = QtWidgets.QPushButton("Start Turntable" if is_en else "旋回開始")
        self.btn_turntable.setCheckable(True)
        self.btn_turntable.toggled.connect(self.on_turntable_toggled)
        row_apply.addWidget(self.btn_turntable)
        layout.addLayout(row_apply)

        row_bottom = QtWidgets.QHBoxLayout()
        self.btn_restore = QtWidgets.QPushButton("Restore Scene" if is_en else "元の状態に復元")
        self.btn_restore.clicked.connect(self.restore_scene_state)
        row_bottom.addWidget(self.btn_restore)

        self.btn_close = QtWidgets.QPushButton("Close" if is_en else "停止して閉じる")
        self.btn_close.clicked.connect(self.close)
        row_bottom.addWidget(self.btn_close)
        layout.addLayout(row_bottom)

        self.lbl_status = QtWidgets.QLabel(
            "Ready. Closing restores original lights." if is_en else "準備完了（終了時にライト設定を自動復元します）。"
        )
        self.lbl_status.setWordWrap(True)
        layout.addWidget(self.lbl_status)

    def _get_scene_graph(self):
        view = FreeCADGui.activeDocument().activeView() if FreeCADGui.activeDocument() else None
        if view is None or not hasattr(view, "getSceneGraph"):
            return None
        try:
            return view.getSceneGraph()
        except Exception:
            return None

    def _collect_coin_lights(self, root):
        lights = []
        if root is None:
            return lights
        try:
            from pivy import coin
            search = coin.SoSearchAction()
            search.setInterest(coin.SoSearchAction.ALL)
            search.setSearchingAll(True)
            for l_type in (coin.SoDirectionalLight, coin.SoPointLight, coin.SoSpotLight):
                search.setType(l_type.getClassTypeId())
                search.apply(root)
                path_list = search.getPaths()
                for i in range(path_list.getLength()):
                    node = path_list[i].getTail()
                    if node is not None and node not in lights:
                        lights.append(node)
                search.reset()
        except Exception:
            pass
        return lights

    def _capture_scene_snapshot(self):
        """Coin3Dライト・カメラ・選択オブジェクト色の初期スナップショットを保存"""
        root = self._get_scene_graph()
        self._light_snapshots = []
        for node in self._collect_coin_lights(root):
            snap = {"node": node}
            try:
                if hasattr(node, "intensity"):
                    snap["intensity"] = float(node.intensity.getValue())
            except Exception:
                pass
            try:
                if hasattr(node, "on"):
                    snap["on"] = bool(node.on.getValue())
            except Exception:
                pass
            try:
                if hasattr(node, "color"):
                    c = node.color.getValue()
                    snap["color"] = (float(c[0]), float(c[1]), float(c[2]))
            except Exception:
                pass
            try:
                if hasattr(node, "direction"):
                    d = node.direction.getValue()
                    snap["direction"] = (float(d[0]), float(d[1]), float(d[2]))
            except Exception:
                pass
            self._light_snapshots.append(snap)

        view = FreeCADGui.activeDocument().activeView() if FreeCADGui.activeDocument() else None
        if view is not None and hasattr(view, "getCameraNode"):
            try:
                cam = view.getCameraNode()
                if cam is not None:
                    cam_snap = {"node": cam}
                    if hasattr(cam, "position"):
                        p = cam.position.getValue()
                        cam_snap["position"] = (float(p[0]), float(p[1]), float(p[2]))
                    if hasattr(cam, "orientation"):
                        q = cam.orientation.getValue()
                        cam_snap["orientation"] = (float(q[0]), float(q[1]), float(q[2]), float(q[3]))
                    if hasattr(cam, "focalDistance"):
                        cam_snap["focalDistance"] = float(cam.focalDistance.getValue())
                    self._cam_snapshot = cam_snap
            except Exception:
                self._cam_snapshot = None

    def apply_presentation(self):
        color = (list(self.palettes.values()) or [(0.85, 0.86, 0.88)])[max(0, self.combo_palette.currentIndex())]
        intensity = self.slider_light.value() / 100.0

        # 対象オブジェクトの着色（初回のみ元色を記録）
        doc = FreeCAD.getDocument(self.doc_name) if self.doc_name in FreeCAD.listDocuments() else FreeCAD.activeDocument()
        sel = FreeCADGui.Selection.getSelection() if doc else []
        targets = sel if sel else ([o for o in doc.Objects if hasattr(o, "ViewObject") and hasattr(o.ViewObject, "ShapeColor")] if doc else [])

        for obj in targets:
            vo = getattr(obj, "ViewObject", None)
            if vo is not None and hasattr(vo, "ShapeColor"):
                if obj.Name not in self._orig_obj_colors:
                    self._orig_obj_colors[obj.Name] = (tuple(vo.ShapeColor), list(getattr(vo, "DiffuseColor", None) or []))
                vo.ShapeColor = color

        # Coin3D ライト設定の変更
        for snap in self._light_snapshots:
            node = snap["node"]
            try:
                if "intensity" in snap and hasattr(node, "intensity"):
                    node.intensity.setValue(snap["intensity"] * intensity)
                    self._lights_modified = True
            except Exception:
                pass

        FreeCADGui.updateGui()
        self.lbl_status.setText(_t("カラーとライト設定を適用しました。", "Style & light applied."))

    def on_turntable_toggled(self, checked):
        if checked:
            self.btn_turntable.setText(_t("旋回停止", "Stop Turntable"))
            if not self.timer.isActive():
                self.timer.start()
        else:
            self.btn_turntable.setText(_t("旋回開始", "Start Turntable"))
            if self.timer.isActive():
                self.timer.stop()

    def _on_spin_tick(self):
        if self.doc_name and self.doc_name not in FreeCAD.listDocuments():
            self.close()
            return

        view = FreeCADGui.activeDocument().activeView() if FreeCADGui.activeDocument() else None
        if view is None or not hasattr(view, "getCameraNode"):
            self.close()
            return

        try:
            from pivy import coin
            cam = view.getCameraNode()
            if cam is None or not hasattr(cam, "position") or not hasattr(cam, "orientation"):
                return
            step_rad = math.radians(self.spin_speed.value())
            rot = coin.SbRotation(coin.SbVec3f(0.0, 0.0, 1.0), step_rad)
            pos = cam.position.getValue()
            ori = cam.orientation.getValue()
            # 原点ではなく、カメラが見ている所（モデル）を中心に回る
            focus = pos + ori.multVec(coin.SbVec3f(0.0, 0.0, -1.0)) * cam.focalDistance.getValue()
            new_pos = focus + rot.multVec(pos - focus)
            new_ori = ori * rot
            cam.position.setValue(new_pos)
            cam.orientation.setValue(new_ori)
            self._cam_modified = True
            FreeCADGui.updateGui()
        except Exception:
            pass

    def restore_scene_state(self):
        """変更したライト・カメラ・オブジェクト色を初期状態へ復元"""
        if self.timer.isActive():
            self.timer.stop()
        if self.btn_turntable.isChecked():
            self.btn_turntable.blockSignals(True)
            self.btn_turntable.setChecked(False)
            self.btn_turntable.setText(_t("旋回開始", "Start Turntable"))
            self.btn_turntable.blockSignals(False)

        for snap in self._light_snapshots:
            node = snap["node"]
            try:
                if "intensity" in snap and hasattr(node, "intensity"):
                    node.intensity.setValue(snap["intensity"])
                if "on" in snap and hasattr(node, "on"):
                    node.on.setValue(snap["on"])
                if "color" in snap and hasattr(node, "color"):
                    r, g, b = snap["color"]
                    node.color.setValue(r, g, b)
                if "direction" in snap and hasattr(node, "direction"):
                    dx, dy, dz = snap["direction"]
                    node.direction.setValue(dx, dy, dz)
            except Exception:
                pass
        self._lights_modified = False

        if self._cam_modified and self._cam_snapshot is not None:
            cam = self._cam_snapshot["node"]
            try:
                if "position" in self._cam_snapshot and hasattr(cam, "position"):
                    px, py, pz = self._cam_snapshot["position"]
                    cam.position.setValue(px, py, pz)
                if "orientation" in self._cam_snapshot and hasattr(cam, "orientation"):
                    qx, qy, qz, qw = self._cam_snapshot["orientation"]
                    cam.orientation.setValue(qx, qy, qz, qw)
                if "focalDistance" in self._cam_snapshot and hasattr(cam, "focalDistance"):
                    cam.focalDistance.setValue(self._cam_snapshot["focalDistance"])
            except Exception:
                pass
            self._cam_modified = False

        if self.doc_name and self.doc_name in FreeCAD.listDocuments():
            doc = FreeCAD.getDocument(self.doc_name)
            for obj_name, (orig_col, face_cols) in self._orig_obj_colors.items():
                obj = doc.getObject(obj_name)
                if obj is not None and hasattr(obj, "ViewObject") and hasattr(obj.ViewObject, "ShapeColor"):
                    try:
                        obj.ViewObject.ShapeColor = orig_col
                        if len(face_cols) > 1:           # 面ごとに色を分けた物は、その色も戻す
                            obj.ViewObject.DiffuseColor = face_cols
                    except Exception:
                        pass

        try:
            FreeCADGui.updateGui()
        except Exception:
            pass

    def stop_and_cleanup(self):
        global _presenter_dialog_window
        if getattr(self, "timer", None) is not None and self.timer.isActive():
            self.timer.stop()
        self.restore_scene_state()
        if _presenter_dialog_window is self:
            _presenter_dialog_window = None

    def reject(self):                               # Esc キーでは closeEvent が呼ばれない
        self.stop_and_cleanup()
        super(ModelPresenterDialog, self).reject()

    def closeEvent(self, event):
        self.stop_and_cleanup()
        super(ModelPresenterDialog, self).closeEvent(event)


class Tool_ModelPresenter:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "presenter.png").replace('\\', '/')
        return {
            'Pixmap': icon_path if os.path.exists(icon_path) else "",
            'MenuText': "3Dモデル演出プレゼンター",
            'ToolTip': "ライト・色調・旋回カメラで3Dモデルをプレゼン表示します（終了時に自動復元）"
        }

    def _close_existing_dialog(self):
        global _presenter_dialog_window
        win = _presenter_dialog_window
        _presenter_dialog_window = None
        if win is not None:
            try:
                win.stop_and_cleanup()
                win.close()
            except RuntimeError:
                pass
            except Exception:
                pass

    def Activated(self):
        global _presenter_dialog_window
        lang = get_language()
        doc = FreeCAD.activeDocument()
        if not doc:
            msg = (
                _t("アクティブなドキュメントがありません。", "No active document found.")
            )
            QtWidgets.QMessageBox.warning(
                None, translate_text("エラー", lang), msg
            )
            return

        # 既存インスタンスのタイマー・ライト状態を確実に停止/復元してから起動
        self._close_existing_dialog()

        dlg = ModelPresenterDialog(doc.Name, parent=FreeCADGui.getMainWindow())
        _presenter_dialog_window = dlg
        dlg.show()


FreeCADGui.addCommand('Ring_ModelPresenter', Tool_ModelPresenter())
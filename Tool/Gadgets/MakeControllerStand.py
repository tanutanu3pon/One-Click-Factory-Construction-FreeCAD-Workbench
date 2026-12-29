# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeControllerStand.py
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


def _safe_cut_seq(base, cutters):
    res = base
    for c in cutters:
        if c is None or c.isNull():
            continue
        try:
            cand = res.cut(c)
            if cand is not None and not cand.isNull() and cand.Volume > 1e-4:
                res = cand
        except Exception:
            pass
    return res


def _safe_fuse_seq(base, parts):
    res = base
    for p in parts:
        if p is None or p.isNull():
            continue
        try:
            cand = res.fuse(p)
            if cand is not None and not cand.isNull():
                res = cand
        except Exception:
            pass
    return res


def _ground_z(shape):
    bb = shape.BoundBox
    sc = shape.copy()
    sc.translate(FreeCAD.Vector(0.0, 0.0, -bb.ZMin))
    return sc


def _make_spin(val, mn, mx, step=1.0, suffix=" mm"):
    sb = QtWidgets.QDoubleSpinBox()
    sb.setRange(mn, mx)
    sb.setSingleStep(step)
    sb.setValue(val)
    if suffix:
        sb.setSuffix(suffix)
    return sb


def _make_int(val, mn, mx, suffix=""):
    sb = QtWidgets.QSpinBox()
    sb.setRange(mn, mx)
    sb.setValue(val)
    if suffix:
        sb.setSuffix(suffix)
    return sb


def _finalize_doc(doc, items, view_mode="Shaded"):
    for shp, name, color in items:
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shp
        if hasattr(obj, "ViewObject") and obj.ViewObject:
            obj.ViewObject.ShapeColor = color
            obj.ViewObject.DisplayMode = view_mode
    doc.recompute()
    if FreeCADGui.activeView():
        FreeCADGui.activeView().viewAxometric()
        FreeCADGui.activeView().fitAll()

class ControllerStandDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(ControllerStandDialog, self).__init__(parent)
        self.setWindowTitle("ゲームコントローラー用スタンドの設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_w = _make_spin(76.0, 52.0, 120.0, 2.0)
        self.spin_depth = _make_spin(92.0, 65.0, 140.0, 2.0)
        self.spin_h = _make_spin(66.0, 40.0, 110.0, 2.0)
        self.spin_slot = _make_spin(44.0, 28.0, 68.0, 2.0)
        self.chk_cable = QtWidgets.QCheckBox("背面に充電ケーブル通しスリットを入れる")
        self.chk_cable.setChecked(True)
        layout.addRow("スタンド横幅 (W):", self.spin_w)
        layout.addRow("奥行きベース長 (D):", self.spin_depth)
        layout.addRow("背面サポート高さ (H):", self.spin_h)
        layout.addRow("中央ボディ受け幅:", self.spin_slot)
        layout.addRow("", self.chk_cable)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "w": float(self.spin_w.value()),
            "d": float(self.spin_depth.value()),
            "h": float(self.spin_h.value()),
            "slot": float(self.spin_slot.value()),
            "cable": bool(self.chk_cable.isChecked()),
        }


class Tool_MakeControllerStand:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "controller_stand.png", "controller_stand.jpg", fallback="jig.png"),
            "MenuText": "コントローラー台作成",
            "ToolTip": "ゲームパッドを充電しながらスマートに飾れる傾斜クレードルスタンドを生成します",
        }

    def _build(self, v, bar, lang):
        W, D, H = v["w"], v["d"], v["h"]
        # 傾斜ボディ（前が低く、後ろが高くなるソリッド押し出し）
        pts = [
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(0.0, D, 0.0),
            FreeCAD.Vector(0.0, D, H),
            FreeCAD.Vector(0.0, D * 0.72, H),
            FreeCAD.Vector(0.0, D * 0.36, 18.0),
            FreeCAD.Vector(0.0, 14.0, 18.0),
            FreeCAD.Vector(0.0, 14.0, 29.0),
            FreeCAD.Vector(0.0, 0.0, 29.0),
            FreeCAD.Vector(0.0, 0.0, 0.0),
        ]
        stand = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(W, 0.0, 0.0))
        stand.translate(FreeCAD.Vector(-W * 0.5, -D * 0.5, 0.0))

        # グリップ逃げカット（中央クレードル＋左右の脚抜き）
        cutters = []
        sw = min(W - 22.0, v["slot"])
        if sw > 20.0:
            # 下側の軽量化アーチ
            cutters.append(Part.makeBox(sw * 0.85, D + 6.0, 10.0, FreeCAD.Vector(-sw * 0.425, -D * 0.5 - 3.0, -0.5)))
        if v["cable"]:
            cutters.append(Part.makeBox(10.0, D * 0.45, H + 4.0, FreeCAD.Vector(-5.0, D * 0.10, 10.0)))
        # 背面トリガー逃げの斜め溝
        cutters.append(Part.makeCylinder(8.5, W + 4.0, FreeCAD.Vector(-W * 0.5 - 2.0, D * 0.18, 30.0), FreeCAD.Vector(1.0, 0.0, 0.0)))
        stand = _safe_cut_seq(stand, cutters)
        return [(_ground_z(stand), "Controller_Stand", (0.20, 0.24, 0.32))]

    def Activated(self):
        lang = get_language()
        dlg = ControllerStandDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeControllerStand")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("コントローラー台作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeControllerStand error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('コントローラー台生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeControllerStand", Tool_MakeControllerStand())

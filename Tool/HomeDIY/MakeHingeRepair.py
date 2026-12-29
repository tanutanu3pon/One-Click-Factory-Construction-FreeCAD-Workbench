# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeHingeRepair.py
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

class HingeRepairDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(HingeRepairDialog, self).__init__(parent)
        self.setWindowTitle("蝶番補修プレートの設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_w = _make_spin(90.0, 50.0, 140.0, 2.0)
        self.spin_h = _make_spin(90.0, 50.0, 140.0, 2.0)
        self.spin_t = _make_spin(2.2, 1.2, 5.0, 0.2)
        self.spin_cup = _make_spin(35.0, 0.0, 45.0, 1.0)
        self.spin_sd = _make_spin(3.8, 2.5, 6.0, 0.2)
        layout.addRow("プレート幅 (W):", self.spin_w)
        layout.addRow("プレート高さ (H):", self.spin_h)
        layout.addRow("板厚 (T):", self.spin_t)
        layout.addRow("スライド蝶番カップ穴径 (0=穴なし):", self.spin_cup)
        layout.addRow("新規木ねじ皿穴径:", self.spin_sd)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "w": float(self.spin_w.value()),
            "h": float(self.spin_h.value()),
            "t": float(self.spin_t.value()),
            "cup": float(self.spin_cup.value()),
            "sd": float(self.spin_sd.value()),
        }


class Tool_MakeHingeRepair:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "hinge_repair.png", "hinge_repair.jpg", fallback="jig.png"),
            "MenuText": "蝶番補修プレート作成",
            "ToolTip": "バカになった家具・スライド蝶番のビス穴を周囲の新しい位置へ逃がして留め直す補修板を生成します",
        }

    def _build(self, v, bar, lang):
        w, h, t, cup, sd = v["w"], v["h"], v["t"], v["cup"], v["sd"]
        plate = Part.makeBox(w, h, t, FreeCAD.Vector(-w * 0.5, -h * 0.5, 0.0))
        cutters = []
        if cup > 5.0:
            cup_y = -h * 0.5 + cup * 0.5 + 5.0
            cutters.append(Part.makeCylinder(cup * 0.5 + 0.3, t + 2.0, FreeCAD.Vector(0.0, cup_y, -1.0)))
            # 標準45mm間隔・オフセット9.5mmのビス逃げ長穴
            for sx in (-22.5, 22.5):
                if abs(sx) < w * 0.45:
                    cutters.append(Part.makeCylinder(2.6, t + 2.0, FreeCAD.Vector(sx, cup_y + 9.5, -1.0)))

        # 外周の健全な木部へ留め直す新規ビス皿穴 6〜8箇所
        sr = sd * 0.5
        cs_r = min(sr * 1.8, sr + 1.8)
        m = 7.5
        coords = [
            (-w * 0.5 + m, -h * 0.5 + m), (w * 0.5 - m, -h * 0.5 + m),
            (-w * 0.5 + m, h * 0.5 - m), (w * 0.5 - m, h * 0.5 - m),
            (-w * 0.5 + m, 0.0), (w * 0.5 - m, 0.0),
            (0.0, h * 0.5 - m),
        ]
        for px, py in coords:
            cutters.append(Part.makeCylinder(sr, t + 2.0, FreeCAD.Vector(px, py, -1.0)))
            cutters.append(Part.makeCone(sr, cs_r, min(t * 0.65, 1.4), FreeCAD.Vector(px, py, t - min(t * 0.65, 1.4))))
        plate = _safe_cut_seq(plate, cutters)
        return [(_ground_z(plate), "HingeRepair_Plate", (0.76, 0.78, 0.82))]

    def Activated(self):
        lang = get_language()
        dlg = HingeRepairDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeHingeRepair")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("蝶番補修プレート作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeHingeRepair error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('蝶番補修プレート生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeHingeRepair", Tool_MakeHingeRepair())

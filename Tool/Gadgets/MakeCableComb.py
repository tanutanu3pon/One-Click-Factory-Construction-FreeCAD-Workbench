# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeCableComb.py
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

class CableCombDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CableCombDialog, self).__init__(parent)
        self.setWindowTitle("ケーブルコーム（デスク配線整理）の設計")
        self.resize(430, 320)
        layout = QtWidgets.QFormLayout(self)
        self.combo_mount = QtWidgets.QComboBox()
        self.combo_mount.addItems(["両面テープ貼付フラット型", "デスク天板クランプ挟み込み型"])
        self.spin_cd = _make_spin(5.2, 2.5, 14.0, 0.2)
        self.spin_cnt = _make_int(5, 2, 12, " 本")
        self.spin_depth = _make_spin(16.0, 8.0, 35.0, 1.0)
        self.spin_desk = _make_spin(25.0, 10.0, 60.0, 1.0)
        layout.addRow("固定方式:", self.combo_mount)
        layout.addRow("ケーブル外径 (保持溝径):", self.spin_cd)
        layout.addRow("収納本数:", self.spin_cnt)
        layout.addRow("奥行き長さ:", self.spin_depth)
        layout.addRow("デスク天板厚 (クランプ時):", self.spin_desk)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "mount": int(self.combo_mount.currentIndex()),
            "cd": float(self.spin_cd.value()),
            "cnt": int(self.spin_cnt.value()),
            "depth": float(self.spin_depth.value()),
            "desk": float(self.spin_desk.value()),
        }


class Tool_MakeCableComb:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "cable_comb.png", "cable_comb.jpg", fallback="jig.png"),
            "MenuText": "ケーブルコーム作成",
            "ToolTip": "落下防止の返し爪付きケーブル整理コーム（貼付式／天板挟み込み式）を生成します",
        }

    def _build(self, v, bar, lang):
        cd, cnt, depth = v["cd"], v["cnt"], v["depth"]
        r_c = cd * 0.5 + 0.1
        wall = max(3.0, cd * 0.55)
        pitch = cd + wall
        total_w = cnt * pitch + wall
        base_t = 3.5
        body_h = base_t + cd + 2.8

        block = Part.makeBox(total_w, depth, body_h, FreeCAD.Vector(-total_w * 0.5, -depth * 0.5, 0.0))
        cutters = []
        for i in range(cnt):
            cx = -total_w * 0.5 + wall + cd * 0.5 + i * pitch
            zc = base_t + r_c
            cutters.append(Part.makeCylinder(r_c, depth + 4.0, FreeCAD.Vector(cx, -depth * 0.5 - 2.0, zc), FreeCAD.Vector(0.0, 1.0, 0.0)))
            # 上口を少し狭めた脱落防止スリット（ケーブル外径の0.76倍）
            sl_w = cd * 0.76
            cutters.append(Part.makeBox(sl_w, depth + 4.0, body_h, FreeCAD.Vector(cx - sl_w * 0.5, -depth * 0.5 - 2.0, zc)))
        comb = _safe_cut_seq(block, cutters)

        if v["mount"] == 1:
            dt = v["desk"] + 0.3
            arm_t = 4.5
            jaw_l = 22.0
            clip = Part.makeBox(total_w, arm_t, dt + arm_t * 2.0, FreeCAD.Vector(-total_w * 0.5, -depth * 0.5 - arm_t, -(dt + arm_t)))
            bot_jaw = Part.makeBox(total_w, jaw_l, arm_t, FreeCAD.Vector(-total_w * 0.5, -depth * 0.5 - arm_t, -(dt + arm_t)))
            top_lip = Part.makeBox(total_w, jaw_l, base_t, FreeCAD.Vector(-total_w * 0.5, -depth * 0.5 - arm_t, 0.0))
            comb = _safe_fuse_seq(comb, [clip, bot_jaw, top_lip])
            comb.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0), 90.0)

        return [(_ground_z(comb), f"CableComb_{cnt}ch", (0.20, 0.24, 0.28))]

    def Activated(self):
        lang = get_language()
        dlg = CableCombDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeCableComb")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ケーブルコーム作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeCableComb error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ケーブルコーム生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCableComb", Tool_MakeCableComb())

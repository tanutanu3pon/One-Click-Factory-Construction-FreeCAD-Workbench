# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeUnderDeskDrawer.py
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts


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

class UnderDeskDrawerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(UnderDeskDrawerDialog, self).__init__(parent)
        self.setWindowTitle("デスク下スライド引き出し＆レールの設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_w = _make_spin(140.0, 70.0, 220.0, 5.0)
        self.spin_d = _make_spin(150.0, 80.0, 220.0, 5.0)
        self.spin_h = _make_spin(38.0, 20.0, 80.0, 2.0)
        self.spin_clr = _make_spin(0.35, 0.20, 0.80, 0.05)
        layout.addRow("引き出し外幅 (W):", self.spin_w)
        layout.addRow("引き出し奥行き (D):", self.spin_d)
        layout.addRow("引き出し深さ (H):", self.spin_h)
        layout.addRow("レール滑動クリアランス:", self.spin_clr)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "w": float(self.spin_w.value()),
            "d": float(self.spin_d.value()),
            "h": float(self.spin_h.value()),
            "clr": float(self.spin_clr.value()),
        }


class Tool_MakeUnderDeskDrawer:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "under_desk_drawer.png", "under_desk_drawer.jpg", fallback="jig.png"),
            "MenuText": "デスク下スライド引き出し作成",
            "ToolTip": "天板裏へ吊り下げるL字ガイドレール2本と、薄型スライドトレイのセットを生成します",
        }

    def _build(self, v, bar, lang):
        W, D, H, clr = v["w"], v["d"], v["h"], v["clr"]
        wall = 2.6
        flange_w = 5.0
        # 1. 引き出しトレイ本体＋上縁スライド耳＋手前取っ手リップ
        outer = Part.makeBox(W, D, H, FreeCAD.Vector(-W * 0.5, 0.0, 0.0))
        inner = Part.makeBox(W - wall * 2.0, D - wall * 2.0, H + 2.0, FreeCAD.Vector(-W * 0.5 + wall, wall, wall))
        fl_l = Part.makeBox(flange_w, D, 3.0, FreeCAD.Vector(-W * 0.5 - flange_w, 0.0, H - 3.0))
        fl_r = Part.makeBox(flange_w, D, 3.0, FreeCAD.Vector(W * 0.5, 0.0, H - 3.0))
        pull = Part.makeBox(W * 0.42, 11.0, 3.2, FreeCAD.Vector(-W * 0.21, -11.0, H - 3.2))
        tray = _safe_cut_seq(_safe_fuse_seq(outer, [fl_l, fl_r, pull]), [inner])

        # 2. 左右の天板裏スライドレール (2本セット)
        rw_t = 3.2
        ear = 14.0
        ch_h = 3.0 + clr * 2.0
        ch_w = flange_w + clr
        pts_r = [
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(ch_w + rw_t + ear, 0.0, 0.0),
            FreeCAD.Vector(ch_w + rw_t + ear, 0.0, rw_t),
            FreeCAD.Vector(ch_w + rw_t, 0.0, rw_t),
            FreeCAD.Vector(ch_w + rw_t, 0.0, rw_t + ch_h + rw_t),
            FreeCAD.Vector(0.0, 0.0, rw_t + ch_h + rw_t),
            FreeCAD.Vector(0.0, 0.0, rw_t + ch_h),
            FreeCAD.Vector(ch_w, 0.0, rw_t + ch_h),
            FreeCAD.Vector(ch_w, 0.0, rw_t),
            FreeCAD.Vector(0.0, 0.0, rw_t),
            FreeCAD.Vector(0.0, 0.0, 0.0),
        ]
        rail_base = Part.Face(Part.makePolygon(pts_r)).extrude(FreeCAD.Vector(0.0, D, 0.0))
        holes = [
            Part.makeCylinder(2.2, rw_t + 3.0, FreeCAD.Vector(ch_w + rw_t + ear * 0.52, D * 0.20, -1.0)),
            Part.makeCylinder(2.2, rw_t + 3.0, FreeCAD.Vector(ch_w + rw_t + ear * 0.52, D * 0.80, -1.0)),
        ]
        rail_l = _safe_cut_seq(rail_base, holes)
        rail_r = rail_l.mirror(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0))
        rail_l.translate(FreeCAD.Vector(W * 0.5 + 14.0, 0.0, 0.0))
        rail_r.translate(FreeCAD.Vector(-(W * 0.5 + 14.0), 0.0, 0.0))

        return [
            (_ground_z(tray), "UnderDesk_Tray", (0.86, 0.88, 0.90)),
            (_ground_z(rail_l), "UnderDesk_RailRight", (0.28, 0.34, 0.42)),
            (_ground_z(rail_r), "UnderDesk_RailLeft", (0.28, 0.34, 0.42)),
        ]

    def Activated(self):
        lang = get_language()
        dlg = UnderDeskDrawerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeUnderDeskDrawer")
        begin_parts(doc)
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("デスク下スライド引き出し作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                bundle_parts(doc, "デスク下スライド引き出し")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeUnderDeskDrawer error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('デスク下引き出し生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeUnderDeskDrawer", Tool_MakeUnderDeskDrawer())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeBottleClip.py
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

class BottleClipDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BottleClipDialog, self).__init__(parent)
        self.setWindowTitle("ペットボトル携行ネッククリップの設計")
        self.resize(420, 290)
        layout = QtWidgets.QFormLayout(self)
        self.spin_neck = _make_spin(27.2, 20.0, 38.0, 0.2)
        self.spin_belt = _make_spin(30.0, 16.0, 55.0, 2.0)
        self.spin_t = _make_spin(6.0, 4.0, 10.0, 0.5)
        layout.addRow("ペットボトル首径 (JIS標準≒27.2):", self.spin_neck)
        layout.addRow("カラビナ/ベルト穴幅:", self.spin_belt)
        layout.addRow("クリップ厚み:", self.spin_t)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "neck": float(self.spin_neck.value()),
            "belt": float(self.spin_belt.value()),
            "t": float(self.spin_t.value()),
        }


class Tool_MakeBottleClip:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "bottle_clip.png", "bottle_clip.jpg", fallback="jig.png"),
            "MenuText": "ボトルホルダー作成",
            "ToolTip": "ペットボトルの首をカチッと保持してザックやベルトに吊るせるネッククリップを生成します",
        }

    def _build(self, v, bar, lang):
        rn = v["neck"] * 0.5
        wall = 4.6
        r_out = rn + wall
        t = v["t"]
        bw = v["belt"]

        ring = Part.makeCylinder(r_out, t).cut(Part.makeCylinder(rn, t + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0)))
        open_w = v["neck"] * 0.78
        ring = _safe_cut_seq(ring, [Part.makeBox(r_out + 4.0, open_w, t + 2.0, FreeCAD.Vector(0.0, -open_w * 0.5, -1.0))])
        # 導入フレア耳
        for sy in (-1.0, 1.0):
            ear = Part.makeCylinder(3.2, t, FreeCAD.Vector(rn * 0.85, sy * (rn * 0.80 + 1.5), 0.0))
            ring = _safe_fuse_seq(ring, [ear])

        # 後方のベルト／カラビナ掛けループ
        lp_w = bw + 10.0
        lp_h = 18.0
        loop = Part.makeBox(lp_h, lp_w, t, FreeCAD.Vector(-r_out - lp_h + 4.0, -lp_w * 0.5, 0.0))
        slot = Part.makeBox(6.5, bw, t + 2.0, FreeCAD.Vector(-r_out - lp_h + 9.0, -bw * 0.5, -1.0))
        clip = _safe_cut_seq(_safe_fuse_seq(ring, [loop]), [slot, Part.makeCylinder(rn, t + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0))])
        return [(_ground_z(clip), "Bottle_NeckClip", (0.18, 0.58, 0.72))]

    def Activated(self):
        lang = get_language()
        dlg = BottleClipDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeBottleClip")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ボトルホルダー作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeBottleClip error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ボトルホルダー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeBottleClip", Tool_MakeBottleClip())

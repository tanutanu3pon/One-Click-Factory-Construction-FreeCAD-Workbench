# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeMolleClip.py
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

class MolleClipDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(MolleClipDialog, self).__init__(parent)
        self.setWindowTitle("MOLLEウェビングクリップ＆Dリングの設計")
        self.resize(420, 290)
        layout = QtWidgets.QFormLayout(self)
        self.spin_web = _make_spin(26.0, 16.0, 52.0, 1.0)
        self.spin_gap = _make_spin(4.5, 2.5, 10.0, 0.5)
        self.spin_t = _make_spin(4.2, 2.5, 7.0, 0.2)
        self.chk_dring = QtWidgets.QCheckBox("下端にギア掛けDリングループを付ける")
        self.chk_dring.setChecked(True)
        layout.addRow("対応ウェビングベルト幅:", self.spin_web)
        layout.addRow("ベルト挟み込み隙間:", self.spin_gap)
        layout.addRow("クリップ肉厚:", self.spin_t)
        layout.addRow("", self.chk_dring)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "web": float(self.spin_web.value()),
            "gap": float(self.spin_gap.value()),
            "t": float(self.spin_t.value()),
            "dring": bool(self.chk_dring.isChecked()),
        }


class Tool_MakeMolleClip:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "molle_clip.png", "molle_clip.jpg", fallback="jig.png"),
            "MenuText": "モールクリップ作成",
            "ToolTip": "ザックの25mmウェビングテープに留められるMOLLEクリップ＆Dリングを生成します",
        }

    def _build(self, v, bar, lang):
        web, gap, t = v["web"], v["gap"], v["t"]
        # 側面をZ=0..web にして平置き（サポート不要・強度最適）
        h_in = web + 2.0
        pts = [
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(t, 0.0, 0.0),
            FreeCAD.Vector(t, h_in, 0.0),
            FreeCAD.Vector(t + gap, h_in, 0.0),
            FreeCAD.Vector(t + gap, 4.0, 0.0),
            FreeCAD.Vector(t + gap - 1.4, 2.0, 0.0),
            FreeCAD.Vector(t + gap, 0.0, 0.0),
            FreeCAD.Vector(t * 2.0 + gap, 0.0, 0.0),
            FreeCAD.Vector(t * 2.0 + gap, h_in + t, 0.0),
            FreeCAD.Vector(0.0, h_in + t, 0.0),
            FreeCAD.Vector(0.0, 0.0, 0.0),
        ]
        clip = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, 14.0))
        if v["dring"]:
            ring = Part.makeCylinder(9.5, 14.0, FreeCAD.Vector((t * 2.0 + gap) * 0.5, -7.5, 0.0))
            ring = _safe_cut_seq(ring, [Part.makeCylinder(5.2, 16.0, FreeCAD.Vector((t * 2.0 + gap) * 0.5, -7.5, -1.0))])
            clip = _safe_fuse_seq(clip, [ring])
        return [(_ground_z(clip), "MolleClip_25mm", (0.32, 0.36, 0.24))]

    def Activated(self):
        lang = get_language()
        dlg = MolleClipDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeMolleClip")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("モールクリップ作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeMolleClip error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('モールクリップ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeMolleClip", Tool_MakeMolleClip())

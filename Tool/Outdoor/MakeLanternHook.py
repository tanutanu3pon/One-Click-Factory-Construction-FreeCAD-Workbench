# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeLanternHook.py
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

class LanternHookDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(LanternHookDialog, self).__init__(parent)
        self.setWindowTitle("タープポール用ランタンフックの設計")
        self.resize(420, 300)
        layout = QtWidgets.QFormLayout(self)
        self.spin_pole = _make_spin(28.0, 14.0, 45.0, 1.0)
        self.spin_arm = _make_spin(95.0, 45.0, 180.0, 5.0)
        self.spin_w = _make_spin(14.0, 8.0, 28.0, 1.0)
        self.spin_t = _make_spin(5.5, 3.5, 10.0, 0.5)
        layout.addRow("タープポール外径 (D):", self.spin_pole)
        layout.addRow("フック突き出し長:", self.spin_arm)
        layout.addRow("バンド幅 (Z高):", self.spin_w)
        layout.addRow("厚み:", self.spin_t)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "pd": float(self.spin_pole.value()),
            "arm": float(self.spin_arm.value()),
            "w": float(self.spin_w.value()),
            "t": float(self.spin_t.value()),
        }


class Tool_MakeLanternHook:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "lantern_hook.png", "lantern_hook.jpg", fallback="jig.png"),
            "MenuText": "ランタンフック作成",
            "ToolTip": "タープポールやテント支柱に掛けてランタン・袋を吊るせるC字クランプフックを生成します",
        }

    def _build(self, v, bar, lang):
        r_in = v["pd"] * 0.5 + 0.15
        w, t, arm = v["w"], v["t"], v["arm"]
        r_out = r_in + t

        # C字ポールスナップリング
        ring = Part.makeCylinder(r_out, w).cut(Part.makeCylinder(r_in, w + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0)))
        open_w = r_in * 1.48
        ring = _safe_cut_seq(ring, [Part.makeBox(r_out + 4.0, open_w, w + 2.0, FreeCAD.Vector(-r_out - 4.0, -open_w * 0.5, -1.0))])

        # ランタン吊り掛けS字アーム（先端返しフック付き）
        arm_pts = [
            FreeCAD.Vector(r_in + t * 0.3, -t * 0.65, 0.0),
            FreeCAD.Vector(r_out + arm, -t * 0.5, 0.0),
            FreeCAD.Vector(r_out + arm + 14.0, 12.0, 0.0),
            FreeCAD.Vector(r_out + arm + 10.0, 16.0, 0.0),
            FreeCAD.Vector(r_out + arm - 2.0, t * 0.5, 0.0),
            FreeCAD.Vector(r_in + t * 0.3, t * 0.65, 0.0),
            FreeCAD.Vector(r_in + t * 0.3, -t * 0.65, 0.0),
        ]
        hook_arm = Part.Face(Part.makePolygon(arm_pts)).extrude(FreeCAD.Vector(0.0, 0.0, w))
        # 先端抜け止め球面丸め
        tip_cap = Part.makeCylinder(4.0, w, FreeCAD.Vector(r_out + arm + 12.0, 14.0, 0.0))
        # 小物を掛けられるサブ溝
        hook = _safe_fuse_seq(ring, [hook_arm, tip_cap])
        hook = _safe_cut_seq(hook, [Part.makeCylinder(5.0, w + 2.0, FreeCAD.Vector(r_out + arm - 1.0, 9.0, -1.0))])

        return [(_ground_z(hook), f"LanternHook_D{int(v['pd'])}", (0.20, 0.24, 0.28))]

    def Activated(self):
        lang = get_language()
        dlg = LanternHookDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeLanternHook")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ランタンフック作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeLanternHook error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ランタンフック生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeLanternHook", Tool_MakeLanternHook())

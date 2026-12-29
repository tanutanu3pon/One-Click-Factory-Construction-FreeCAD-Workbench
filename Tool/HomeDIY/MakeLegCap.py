# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeLegCap.py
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

class LegCapDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(LegCapDialog, self).__init__(parent)
        self.setWindowTitle("家具脚キャップ・パイプ内挿プラグの設計")
        self.resize(430, 340)
        layout = QtWidgets.QFormLayout(self)
        self.combo_shape = QtWidgets.QComboBox()
        self.combo_shape.addItems([
            "丸脚 外被せキャップ",
            "角脚 外被せキャップ",
            "丸パイプ 内挿プラグ (フィン付き)",
            "角パイプ 内挿プラグ (フィン付き)",
        ])
        self.spin_a = _make_spin(25.0, 8.0, 90.0, 0.5)
        self.spin_b = _make_spin(25.0, 8.0, 90.0, 0.5)
        self.spin_h = _make_spin(22.0, 10.0, 60.0, 1.0)
        self.spin_wall = _make_spin(2.6, 1.6, 6.0, 0.2)
        self.spin_felt = _make_spin(1.5, 0.0, 4.0, 0.5)
        layout.addRow("キャップ形式:", self.combo_shape)
        layout.addRow("脚外径 / 内径 X:", self.spin_a)
        layout.addRow("角脚幅 / 内寸 Y:", self.spin_b)
        layout.addRow("被せ深さ / 差込長:", self.spin_h)
        layout.addRow("肉厚 / ベース厚:", self.spin_wall)
        layout.addRow("底面フェルト貼付凹み (0=なし):", self.spin_felt)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "shape": int(self.combo_shape.currentIndex()),
            "a": float(self.spin_a.value()),
            "b": float(self.spin_b.value()),
            "h": float(self.spin_h.value()),
            "wall": float(self.spin_wall.value()),
            "felt": float(self.spin_felt.value()),
        }


class Tool_MakeLegCap:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "leg_cap.png", "leg_cap.jpg", fallback="jig.png"),
            "MenuText": "家具脚キャップ作成",
            "ToolTip": "丸脚・角脚の外被せキャップやパイプ内挿プラグをフェルト貼付溝付きで生成します",
        }

    def _build(self, v, bar, lang):
        sh, a, b, h, w, felt = v["shape"], v["a"], v["b"], v["h"], v["wall"], v["felt"]
        base_t = max(3.6, w + felt + 1.0)
        if sh == 0:
            r_in = a * 0.5 + 0.15
            r_out = r_in + w
            cap = Part.makeCylinder(r_out, h + base_t)
            cutters = [Part.makeCylinder(r_in, h + 2.0, FreeCAD.Vector(0.0, 0.0, base_t))]
            if felt > 0.2:
                cutters.append(Part.makeCylinder(max(2.0, r_out - 2.2), felt + 0.2, FreeCAD.Vector(0.0, 0.0, -0.2)))
            cap = _safe_cut_seq(cap, cutters)
        elif sh == 1:
            ax, by = a + 0.3, b + 0.3
            cap = Part.makeBox(ax + w * 2.0, by + w * 2.0, h + base_t, FreeCAD.Vector(-(ax * 0.5 + w), -(by * 0.5 + w), 0.0))
            cutters = [Part.makeBox(ax, by, h + 2.0, FreeCAD.Vector(-ax * 0.5, -by * 0.5, base_t))]
            if felt > 0.2:
                fw, fd = max(4.0, ax + w * 2.0 - 4.0), max(4.0, by + w * 2.0 - 4.0)
                cutters.append(Part.makeBox(fw, fd, felt + 0.2, FreeCAD.Vector(-fw * 0.5, -fd * 0.5, -0.2)))
            cap = _safe_cut_seq(cap, cutters)
        elif sh == 2:
            r_in = a * 0.5 - 0.15
            r_flange = r_in + w + 1.2
            cap = Part.makeCylinder(r_flange, base_t)
            plug = Part.makeCylinder(max(2.0, r_in - 1.2), h, FreeCAD.Vector(0.0, 0.0, base_t))
            ribs = []
            for z_rel in (base_t + h * 0.30, base_t + h * 0.60, base_t + h * 0.85):
                ribs.append(Part.makeCone(r_in + 0.25, max(2.0, r_in - 1.0), 3.0, FreeCAD.Vector(0.0, 0.0, z_rel)))
            cap = _safe_fuse_seq(cap, [plug] + ribs)
            if felt > 0.2:
                cap = _safe_cut_seq(cap, [Part.makeCylinder(max(2.0, r_flange - 2.2), felt + 0.2, FreeCAD.Vector(0.0, 0.0, -0.2))])
        else:
            ax, by = a - 0.3, b - 0.3
            cap = Part.makeBox(ax + w * 2.0 + 2.0, by + w * 2.0 + 2.0, base_t, FreeCAD.Vector(-(ax * 0.5 + w + 1.0), -(by * 0.5 + w + 1.0), 0.0))
            core = Part.makeBox(max(3.0, ax - 2.0), max(3.0, by - 2.0), h, FreeCAD.Vector(-max(3.0, ax - 2.0) * 0.5, -max(3.0, by - 2.0) * 0.5, base_t))
            ribs = []
            for z_rel in (base_t + h * 0.32, base_t + h * 0.68):
                ribs.append(Part.makeBox(ax + 0.3, by + 0.3, 1.8, FreeCAD.Vector(-(ax + 0.3) * 0.5, -(by + 0.3) * 0.5, z_rel)))
            cap = _safe_fuse_seq(cap, [core] + ribs)
            if felt > 0.2:
                fw, fd = max(4.0, ax + w * 2.0 - 2.0), max(4.0, by + w * 2.0 - 2.0)
                cap = _safe_cut_seq(cap, [Part.makeBox(fw, fd, felt + 0.2, FreeCAD.Vector(-fw * 0.5, -fd * 0.5, -0.2))])
        return [(_ground_z(cap), "Furniture_LegCap", (0.22, 0.24, 0.28))]

    def Activated(self):
        lang = get_language()
        dlg = LegCapDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeLegCap")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("家具脚キャップ作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeLegCap error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('家具脚キャップ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeLegCap", Tool_MakeLegCap())

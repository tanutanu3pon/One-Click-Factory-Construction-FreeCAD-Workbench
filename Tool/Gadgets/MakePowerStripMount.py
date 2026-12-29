# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakePowerStripMount.py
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

class PowerStripMountDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(PowerStripMountDialog, self).__init__(parent)
        self.setWindowTitle("電源タップ・ACアダプタ裏固定ホルダーの設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_w = _make_spin(44.0, 22.0, 95.0, 1.0)
        self.spin_h = _make_spin(28.0, 14.0, 65.0, 1.0)
        self.spin_len = _make_spin(36.0, 18.0, 90.0, 2.0)
        self.spin_t = _make_spin(4.0, 2.5, 8.0, 0.5)
        self.chk_pair = QtWidgets.QCheckBox("両端固定用2個セットで出力する")
        self.chk_pair.setChecked(True)
        layout.addRow("タップ / アダプタ幅:", self.spin_w)
        layout.addRow("タップ / アダプタ厚み:", self.spin_h)
        layout.addRow("ホルダー奥行き幅:", self.spin_len)
        layout.addRow("肉厚:", self.spin_t)
        layout.addRow("", self.chk_pair)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "w": float(self.spin_w.value()),
            "h": float(self.spin_h.value()),
            "len": float(self.spin_len.value()),
            "t": float(self.spin_t.value()),
            "pair": bool(self.chk_pair.isChecked()),
        }


class Tool_MakePowerStripMount:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "power_strip_mount.png", "power_strip_mount.jpg", fallback="jig.png"),
            "MenuText": "電源タップホルダー作成",
            "ToolTip": "電源タップや大型ACアダプタをデスク天板裏にスライド固定するC字ブラケットを生成します",
        }

    def _build(self, v, bar, lang):
        w, h, ln, t = v["w"] + 0.4, v["h"] + 0.4, v["len"], v["t"]
        ear = 16.0
        lip = min(w * 0.22, 10.0)
        # XY平面にC字断面を描いてZ=0..lnへ押し出し（強度・サポート不要）
        pts = [
            FreeCAD.Vector(-(w * 0.5 + t + ear), 0.0, 0.0),
            FreeCAD.Vector(w * 0.5 + t + ear, 0.0, 0.0),
            FreeCAD.Vector(w * 0.5 + t + ear, t, 0.0),
            FreeCAD.Vector(w * 0.5 + t, t, 0.0),
            FreeCAD.Vector(w * 0.5 + t, t + h + t, 0.0),
            FreeCAD.Vector(w * 0.5 - lip, t + h + t, 0.0),
            FreeCAD.Vector(w * 0.5 - lip, t + h, 0.0),
            FreeCAD.Vector(w * 0.5, t + h, 0.0),
            FreeCAD.Vector(w * 0.5, t, 0.0),
            FreeCAD.Vector(-w * 0.5, t, 0.0),
            FreeCAD.Vector(-w * 0.5, t + h, 0.0),
            FreeCAD.Vector(-w * 0.5 + lip, t + h, 0.0),
            FreeCAD.Vector(-w * 0.5 + lip, t + h + t, 0.0),
            FreeCAD.Vector(-(w * 0.5 + t), t + h + t, 0.0),
            FreeCAD.Vector(-(w * 0.5 + t), t, 0.0),
            FreeCAD.Vector(-(w * 0.5 + t + ear), t, 0.0),
            FreeCAD.Vector(-(w * 0.5 + t + ear), 0.0, 0.0),
        ]
        br = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, ln))
        holes = []
        for sx in (-(w * 0.5 + t + ear * 0.52), w * 0.5 + t + ear * 0.52):
            for zf in (0.28, 0.72):
                holes.append(Part.makeCylinder(2.2, t + 4.0, FreeCAD.Vector(sx, -1.0, ln * zf), FreeCAD.Vector(0.0, 1.0, 0.0)))
        br = _safe_cut_seq(br, holes)
        items = [(_ground_z(br), "PowerStripMount_A", (0.24, 0.28, 0.34))]
        if v["pair"]:
            b2 = br.copy()
            b2.translate(FreeCAD.Vector(0.0, h + t * 2.0 + 12.0, 0.0))
            items.append((_ground_z(b2), "PowerStripMount_B", (0.24, 0.28, 0.34)))
        return items

    def Activated(self):
        lang = get_language()
        dlg = PowerStripMountDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakePowerStripMount")
        begin_parts(doc)
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("電源タップホルダー作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                bundle_parts(doc, "電源タップホルダー")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakePowerStripMount error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('電源タップホルダー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakePowerStripMount", Tool_MakePowerStripMount())

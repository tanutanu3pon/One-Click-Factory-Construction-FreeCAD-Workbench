# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeLaptopRiser.py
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

class LaptopRiserDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(LaptopRiserDialog, self).__init__(parent)
        self.setWindowTitle("ノートPCチルト脚（左右ペア）の設計")
        self.resize(420, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_len = _make_spin(170.0, 100.0, 260.0, 5.0)
        self.spin_h = _make_spin(52.0, 22.0, 110.0, 2.0)
        self.spin_w = _make_spin(22.0, 12.0, 42.0, 2.0)
        self.spin_lip = _make_spin(14.0, 6.0, 28.0, 1.0)
        self.chk_pair = QtWidgets.QCheckBox("左右ペア (2個セット) で出力する")
        self.chk_pair.setChecked(True)
        layout.addRow("奥行き全長 (L):", self.spin_len)
        layout.addRow("後端持ち上げ高さ (H):", self.spin_h)
        layout.addRow("フレーム厚み (幅):", self.spin_w)
        layout.addRow("前端PCずり落ち止め爪高:", self.spin_lip)
        layout.addRow("", self.chk_pair)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "l": float(self.spin_len.value()),
            "h": float(self.spin_h.value()),
            "w": float(self.spin_w.value()),
            "lip": float(self.spin_lip.value()),
            "pair": bool(self.chk_pair.isChecked()),
        }


class Tool_MakeLaptopRiser:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "laptop_riser.png", "laptop_riser.jpg", fallback="jig.png"),
            "MenuText": "ノートPCチルト脚作成",
            "ToolTip": "背面排熱を妨げない軽量トラス構造のノートPC傾斜スタンド（左右ペア）を生成します",
        }

    def _build(self, v, bar, lang):
        L, H, W, lip = v["l"], v["h"], v["w"], v["lip"]
        front_h = 10.0
        pts = [
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(L, 0.0, 0.0),
            FreeCAD.Vector(L, H, 0.0),
            FreeCAD.Vector(0.0, front_h, 0.0),
            FreeCAD.Vector(0.0, front_h + lip, 0.0),
            FreeCAD.Vector(-8.0, front_h + lip, 0.0),
            FreeCAD.Vector(-8.0, 0.0, 0.0),
            FreeCAD.Vector(0.0, 0.0, 0.0),
        ]
        riser = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, W))

        # 排熱と軽量化のための内部トラス抜き窓
        cut_pts = [
            FreeCAD.Vector(L * 0.24, 9.0, -1.0),
            FreeCAD.Vector(L - 11.0, 9.0, -1.0),
            FreeCAD.Vector(L - 11.0, H - 10.0, -1.0),
            FreeCAD.Vector(L * 0.24, max(11.0, front_h + (H - front_h) * 0.24 - 9.0), -1.0),
            FreeCAD.Vector(L * 0.24, 9.0, -1.0),
        ]
        if H >= 34.0:
            riser = _safe_cut_seq(riser, [Part.Face(Part.makePolygon(cut_pts)).extrude(FreeCAD.Vector(0.0, 0.0, W + 2.0))])

        items = [(_ground_z(riser), "LaptopRiser_Left", (0.24, 0.28, 0.34))]
        if v["pair"]:
            r2 = riser.copy()
            r2.translate(FreeCAD.Vector(0.0, H + 16.0, 0.0))
            items.append((_ground_z(r2), "LaptopRiser_Right", (0.24, 0.28, 0.34)))
        return items

    def Activated(self):
        lang = get_language()
        dlg = LaptopRiserDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeLaptopRiser")
        begin_parts(doc)
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ノートPCチルト脚作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                bundle_parts(doc, "ノートPCチルト脚")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeLaptopRiser error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ノートPCチルト脚生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeLaptopRiser", Tool_MakeLaptopRiser())

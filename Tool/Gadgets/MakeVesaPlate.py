# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeVesaPlate.py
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

class VesaPlateDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(VesaPlateDialog, self).__init__(parent)
        self.setWindowTitle("VESA規格変換・Mini-PCマウントプレートの設計")
        self.resize(440, 310)
        layout = QtWidgets.QFormLayout(self)
        self.combo_from = QtWidgets.QComboBox()
        self.combo_from.addItems(["75 × 75 mm", "100 × 100 mm"])
        self.combo_to = QtWidgets.QComboBox()
        self.combo_to.addItems(["100 × 100 mm", "200 × 100 mm", "200 × 200 mm", "75 × 75 mm"])
        self.spin_t = _make_spin(5.5, 3.0, 12.0, 0.5)
        self.spin_m = _make_spin(4.5, 3.2, 6.8, 0.2)
        self.chk_win = QtWidgets.QCheckBox("軽量化＆放熱センター窓をあける")
        self.chk_win.setChecked(True)
        layout.addRow("モニターアーム側規格:", self.combo_from)
        layout.addRow("ディスプレイ / 機器側規格:", self.combo_to)
        layout.addRow("プレート板厚:", self.spin_t)
        layout.addRow("ボルト穴径 (M4=4.5 / M6=6.5):", self.spin_m)
        layout.addRow("", self.chk_win)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        fm = [(75.0, 75.0), (100.0, 100.0)][self.combo_from.currentIndex()]
        tm = [(100.0, 100.0), (200.0, 100.0), (200.0, 200.0), (75.0, 75.0)][self.combo_to.currentIndex()]
        return {"p1": fm, "p2": tm, "t": float(self.spin_t.value()), "hd": float(self.spin_m.value()), "win": bool(self.chk_win.isChecked())}


class Tool_MakeVesaPlate:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "vesa_plate.png", "vesa_plate.jpg", fallback="jig.png"),
            "MenuText": "VESA変換プレート作成",
            "ToolTip": "75/100/200mmのVESA規格変換アダプタプレートを皿穴・放熱窓付きで生成します",
        }

    def _build(self, v, bar, lang):
        x1, y1 = v["p1"]
        x2, y2 = v["p2"]
        t, hd = v["t"], v["hd"]
        lx = max(x1, x2) + 26.0
        ly = max(y1, y2) + 26.0
        plate = Part.makeBox(lx, ly, t, FreeCAD.Vector(-lx * 0.5, -ly * 0.5, 0.0))

        cutters = []
        hr = hd * 0.5
        cs_r = hr * 1.8
        for px, py in (
            (-x1 * 0.5, -y1 * 0.5), (x1 * 0.5, -y1 * 0.5),
            (-x1 * 0.5, y1 * 0.5), (x1 * 0.5, y1 * 0.5),
        ):
            cutters.append(Part.makeCylinder(hr, t + 2.0, FreeCAD.Vector(px, py, -1.0)))
            cutters.append(Part.makeCone(hr, cs_r, min(t * 0.55, 2.5), FreeCAD.Vector(px, py, t - min(t * 0.55, 2.5))))
        if (x2, y2) != (x1, y1):
            for px, py in (
                (-x2 * 0.5, -y2 * 0.5), (x2 * 0.5, -y2 * 0.5),
                (-x2 * 0.5, y2 * 0.5), (x2 * 0.5, y2 * 0.5),
            ):
                cutters.append(Part.makeCylinder(hr, t + 2.0, FreeCAD.Vector(px, py, -1.0)))
                cutters.append(Part.makeCone(cs_r, hr, min(t * 0.55, 2.5), FreeCAD.Vector(px, py, 0.0)))

        if v["win"]:
            win_s = min(x1, y1) - 24.0
            if win_s >= 22.0:
                cutters.append(Part.makeBox(win_s, win_s, t + 2.0, FreeCAD.Vector(-win_s * 0.5, -win_s * 0.5, -1.0)))
        plate = _safe_cut_seq(plate, cutters)
        return [(_ground_z(plate), "VESA_AdapterPlate", (0.20, 0.22, 0.26))]

    def Activated(self):
        lang = get_language()
        dlg = VesaPlateDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeVesaPlate")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("VESA変換プレート作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeVesaPlate error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('VESA変換プレート生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeVesaPlate", Tool_MakeVesaPlate())

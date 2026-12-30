# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeCableReel.py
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

class CableReelDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CableReelDialog, self).__init__(parent)
        self.setWindowTitle("携帯USB・イヤホンコードリールの設計")
        self.resize(420, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_od = _make_spin(62.0, 40.0, 110.0, 2.0)
        self.spin_core = _make_spin(22.0, 14.0, 45.0, 2.0)
        self.spin_h = _make_spin(14.0, 8.0, 30.0, 1.0)
        self.spin_cable = _make_spin(3.6, 1.8, 7.0, 0.2)
        self.chk_case = QtWidgets.QCheckBox("外装回転フタ（カバー）もセット生成する")
        self.chk_case.setChecked(True)
        layout.addRow("リール外径 (D):", self.spin_od)
        layout.addRow("巻き芯外径:", self.spin_core)
        layout.addRow("巻き溝内高さ:", self.spin_h)
        layout.addRow("ケーブル通しスリット幅:", self.spin_cable)
        layout.addRow("", self.chk_case)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "od": float(self.spin_od.value()),
            "core": float(self.spin_core.value()),
            "h": float(self.spin_h.value()),
            "cd": float(self.spin_cable.value()),
            "case": bool(self.chk_case.isChecked()),
        }


class Tool_MakeCableReel:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "cable_reel.png", "cable_reel.jpg", fallback="jig.png"),
            "MenuText": "USB・イヤホンリール作成",
            "ToolTip": "絡まりやすい充電ケーブルやイヤホンをすっきり巻けるケース蓋付きコードリールを生成します",
        }

    def _build(self, v, bar, lang):
        R = v["od"] * 0.5
        rc = min(R - 8.0, v["core"] * 0.5)
        h = v["h"]
        cd = v["cd"]
        ft = 2.4

        # 内部スプール（中央に2つ折りケーブルを掛けるS字スリット）
        bot = Part.makeCylinder(R, ft)
        hub = Part.makeCylinder(rc, h + ft * 2.0)
        top = Part.makeCylinder(R, ft, FreeCAD.Vector(0.0, 0.0, h + ft))
        spool = _safe_fuse_seq(bot, [hub, top])
        spool = _safe_cut_seq(spool, [
            Part.makeBox(R * 2.4, cd, h + ft * 2.0, FreeCAD.Vector(-R * 1.2, -cd * 0.5, ft)),
            Part.makeCylinder(rc * 0.55, h + ft * 2.0 + 4.0, FreeCAD.Vector(0.0, 0.0, -1.0)),
        ])
        items = [(_ground_z(spool), "CableReel_Spool", (0.20, 0.58, 0.78))]

        if v["case"]:
            r_c_in = R + 0.6
            r_c_out = r_c_in + 2.2
            ch = h + ft * 2.0 + 3.0
            case = Part.makeCylinder(r_c_out, ch)
            case = _safe_cut_seq(case, [
                Part.makeCylinder(r_c_in, ch + 2.0, FreeCAD.Vector(0.0, 0.0, 2.2)),
                Part.makeBox(cd + 1.2, 8.0, ch + 2.0, FreeCAD.Vector(-(cd + 1.2) * 0.5, r_c_in - 3.0, 2.4)),
                Part.makeBox(cd + 1.2, 8.0, ch + 2.0, FreeCAD.Vector(-(cd + 1.2) * 0.5, -r_c_in - 5.0, 2.4)),
            ])
            case.translate(FreeCAD.Vector(v["od"] + 12.0, 0.0, 0.0))
            items.append((_ground_z(case), "CableReel_OuterCover", (0.86, 0.88, 0.90)))
        return items

    def Activated(self):
        lang = get_language()
        dlg = CableReelDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeCableReel")
        begin_parts(doc)
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("USB・イヤホンリール作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                bundle_parts(doc, "USB・イヤホンリール")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeCableReel error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('コードリール生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCableReel", Tool_MakeCableReel())

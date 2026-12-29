# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeMediaCase.py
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

class MediaCaseDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(MediaCaseDialog, self).__init__(parent)
        self.setWindowTitle("SD・microSD・USBメモリ収納ケースの設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_sd = _make_int(4, 0, 12, " 枚")
        self.spin_msd = _make_int(6, 0, 16, " 枚")
        self.spin_usb = _make_int(2, 0, 6, " 本")
        self.chk_lid = QtWidgets.QCheckBox("スライド嵌合式のフタも一緒に生成する")
        self.chk_lid.setChecked(True)
        layout.addRow("SDカード収納スロット数:", self.spin_sd)
        layout.addRow("microSDカード収納スロット数:", self.spin_msd)
        layout.addRow("USB-A端子収納スロット数:", self.spin_usb)
        layout.addRow("", self.chk_lid)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "sd": int(self.spin_sd.value()),
            "msd": int(self.spin_msd.value()),
            "usb": int(self.spin_usb.value()),
            "lid": bool(self.chk_lid.isChecked()),
        }


class Tool_MakeMediaCase:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "media_case.png", "media_case.jpg", fallback="jig.png"),
            "MenuText": "SD・USB収納ケース作成",
            "ToolTip": "SD・microSD・USBメモリの収納数を自由に混載できるスライド蓋ケースを生成します",
        }

    def _build(self, v, bar, lang):
        n_sd, n_msd, n_usb = v["sd"], v["msd"], v["usb"]
        if n_sd + n_msd + n_usb == 0:
            n_sd = 4
        wall = 3.0
        h_body = 14.0
        cols_w = []
        if n_sd > 0:
            cols_w.append(("sd", 26.0, n_sd * 5.8 + 4.0))
        if n_msd > 0:
            cols_w.append(("msd", 13.5, n_msd * 4.4 + 4.0))
        if n_usb > 0:
            cols_w.append(("usb", 14.5, n_usb * 9.0 + 4.0))

        lx = wall * 2.0 + sum(c[1] for c in cols_w) + max(0, len(cols_w) - 1) * 3.0
        ly = max(44.0, wall * 2.0 + max(c[2] for c in cols_w))
        base = Part.makeBox(lx, ly, h_body)

        cutters = []
        cur_x = wall
        for kind, cw, _ in cols_w:
            if kind == "sd":
                for i in range(n_sd):
                    cutters.append(Part.makeBox(24.6, 2.7, 11.5, FreeCAD.Vector(cur_x + 0.7, wall + 2.0 + i * 5.8, h_body - 10.5)))
            elif kind == "msd":
                for i in range(n_msd):
                    cutters.append(Part.makeBox(11.6, 1.5, 9.5, FreeCAD.Vector(cur_x + 0.9, wall + 2.0 + i * 4.4, h_body - 8.5)))
            else:
                for i in range(n_usb):
                    cutters.append(Part.makeBox(12.6, 5.0, 12.0, FreeCAD.Vector(cur_x + 0.9, wall + 2.0 + i * 9.0, h_body - 11.0)))
            cur_x += cw + 3.0

        # 外レールフランジ
        rail_l = Part.makeBox(2.2, ly, 3.6, FreeCAD.Vector(-2.2, 0.0, h_body - 3.6))
        rail_r = Part.makeBox(2.2, ly, 3.6, FreeCAD.Vector(lx, 0.0, h_body - 3.6))
        case_body = _safe_cut_seq(_safe_fuse_seq(base, [rail_l, rail_r]), cutters)
        items = [(_ground_z(case_body), "MediaCase_Body", (0.24, 0.30, 0.38))]

        if v["lid"]:
            clr = 0.25
            lid_w = lx + 4.4 + 4.4 + clr * 2.0
            lid_t = 2.4
            top = Part.makeBox(lid_w, ly, lid_t, FreeCAD.Vector(0.0, ly + 12.0, 0.0))
            side_l = Part.makeBox(2.2, ly, 4.2 + lid_t, FreeCAD.Vector(0.0, ly + 12.0, 0.0))
            side_r = Part.makeBox(2.2, ly, 4.2 + lid_t, FreeCAD.Vector(lid_w - 2.2, ly + 12.0, 0.0))
            lip_l = Part.makeBox(4.2, ly, 1.8, FreeCAD.Vector(0.0, ly + 12.0, 4.2 + lid_t))
            lip_r = Part.makeBox(4.2, ly, 1.8, FreeCAD.Vector(lid_w - 4.2, ly + 12.0, 4.2 + lid_t))
            # 摘み用ディンプル
            lid = _safe_fuse_seq(top, [side_l, side_r, lip_l, lip_r])
            lid = _safe_cut_seq(lid, [Part.makeCylinder(5.0, 1.2, FreeCAD.Vector(lid_w * 0.5, ly + 12.0 + 10.0, -0.2))])
            items.append((_ground_z(lid), "MediaCase_SlideLid", (0.76, 0.80, 0.85)))
        return items

    def Activated(self):
        lang = get_language()
        dlg = MediaCaseDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeMediaCase")
        begin_parts(doc)
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("SD・USB収納ケース作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                bundle_parts(doc, "SD・USB収納ケース")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeMediaCase error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('メディアケース生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeMediaCase", Tool_MakeMediaCase())

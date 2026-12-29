# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeDoorStopper.py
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

class DoorStopperDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(DoorStopperDialog, self).__init__(parent)
        self.setWindowTitle("ドアストッパー（くさび型）の設計")
        self.resize(420, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_l = _make_spin(115.0, 60.0, 200.0, 5.0)
        self.spin_w = _make_spin(36.0, 18.0, 80.0, 2.0)
        self.spin_h = _make_spin(28.0, 10.0, 65.0, 2.0)
        self.spin_tip = _make_spin(2.4, 1.0, 8.0, 0.2)
        self.chk_ribs = QtWidgets.QCheckBox("斜面・底面に滑り止め段差リブを付ける")
        self.chk_ribs.setChecked(True)
        self.chk_hole = QtWidgets.QCheckBox("後端に取っ手兼吊り下げリング穴を付ける")
        self.chk_hole.setChecked(True)
        layout.addRow("全長 (L):", self.spin_l)
        layout.addRow("横幅 (W):", self.spin_w)
        layout.addRow("後端最大高さ (H):", self.spin_h)
        layout.addRow("先端厚み:", self.spin_tip)
        layout.addRow("", self.chk_ribs)
        layout.addRow("", self.chk_hole)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "l": float(self.spin_l.value()),
            "w": float(self.spin_w.value()),
            "h": float(self.spin_h.value()),
            "tip": float(self.spin_tip.value()),
            "ribs": bool(self.chk_ribs.isChecked()),
            "hole": bool(self.chk_hole.isChecked()),
        }


class Tool_MakeDoorStopper:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "door_stopper.png", "door_stopper.jpg", fallback="jig.png"),
            "MenuText": "ドアストッパー作成",
            "ToolTip": "床とドアの隙間に合わせた滑り止めリブ・吊り穴付きくさび型ドアストッパーを生成します",
        }

    def _build(self, v, bar, lang):
        L, W, H, tip = v["l"], v["w"], v["h"], min(v["tip"], v["h"] - 2.0)
        # 横倒し(側面接地)または通常設置：通常Z=0底面で生成（側面フラットなのでどちらも印刷可）
        pts = [
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(L, 0.0, 0.0),
            FreeCAD.Vector(L, 0.0, H),
            FreeCAD.Vector(0.0, 0.0, tip),
            FreeCAD.Vector(0.0, 0.0, 0.0),
        ]
        wedge = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, W, 0.0))

        # 軽量化・しなりクッション用の横貫通楕円風丸穴
        cutters = []
        if L >= 75.0 and H >= 16.0:
            for frac, rh_s in ((0.60, 0.24), (0.82, 0.26)):
                xc = L * frac
                zh = (tip + (H - tip) * frac) * 0.48
                rr = max(2.8, min(H * rh_s, (tip + (H - tip) * frac) * 0.28))
                cutters.append(Part.makeCylinder(rr, W + 4.0, FreeCAD.Vector(xc, -2.0, zh), FreeCAD.Vector(0.0, 1.0, 0.0)))

        if v["ribs"]:
            n_r = max(5, int(L / 10.0))
            for i in range(1, n_r):
                t_pos = i / float(n_r)
                xr = L * t_pos
                zr = tip + (H - tip) * t_pos
                grv = Part.makeBox(2.2, W + 4.0, 2.2, FreeCAD.Vector(-1.1, -2.0, -1.1))
                grv.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0), 45.0)
                grv.translate(FreeCAD.Vector(xr, 0.0, zr))
                cutters.append(grv)
                if i % 2 == 0:
                    cutters.append(Part.makeBox(2.0, W + 4.0, 0.9, FreeCAD.Vector(xr - 1.0, -2.0, -0.2)))

        wedge = _safe_cut_seq(wedge, cutters)

        if v["hole"]:
            tab = Part.makeCylinder(W * 0.26, 7.0, FreeCAD.Vector(L + W * 0.14, W * 0.5, 0.0))
            tab = _safe_cut_seq(tab, [Part.makeCylinder(W * 0.13, 10.0, FreeCAD.Vector(L + W * 0.14, W * 0.5, -1.0))])
            wedge = _safe_fuse_seq(wedge, [tab])

        return [(_ground_z(wedge), "DoorStopper_Wedge", (0.28, 0.34, 0.42))]

    def Activated(self):
        lang = get_language()
        dlg = DoorStopperDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeDoorStopper")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ドアストッパー作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeDoorStopper error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ドアストッパー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeDoorStopper", Tool_MakeDoorStopper())

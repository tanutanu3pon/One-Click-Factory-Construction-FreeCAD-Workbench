# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeTabletMount.py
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

class TabletMountDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(TabletMountDialog, self).__init__(parent)
        self.setWindowTitle("タブレット・電子書籍スタンドの設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_slot = _make_spin(12.5, 6.0, 26.0, 0.5)
        self.spin_w = _make_spin(90.0, 45.0, 180.0, 5.0)
        self.spin_d = _make_spin(105.0, 60.0, 160.0, 5.0)
        self.spin_ang = _make_spin(68.0, 45.0, 82.0, 2.0, " deg")
        self.chk_cable = QtWidgets.QCheckBox("底面に充電ケーブル通し溝を設ける")
        self.chk_cable.setChecked(True)
        layout.addRow("端末厚み (ケース込み):", self.spin_slot)
        layout.addRow("スタンド横幅:", self.spin_w)
        layout.addRow("ベース奥行き:", self.spin_d)
        layout.addRow("画面設置角度:", self.spin_ang)
        layout.addRow("", self.chk_cable)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "slot": float(self.spin_slot.value()),
            "w": float(self.spin_w.value()),
            "d": float(self.spin_d.value()),
            "ang": float(self.spin_ang.value()),
            "cable": bool(self.chk_cable.isChecked()),
        }


class Tool_MakeTabletMount:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "tablet_mount.png", "tablet_mount.jpg", fallback="jig.png"),
            "MenuText": "タブレットスタンド作成",
            "ToolTip": "ケース込みの端末厚と画面角度に合わせて充電ケーブルが逃せる据え置きスタンドを生成します",
        }

    def _build(self, v, bar, lang):
        sl, W, D, ang = v["slot"], v["w"], v["d"], v["ang"]
        back_h = D * 0.72
        # 傾斜スロット溝を正確に切るためまず三角ボディからカット
        body_pts = [
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(D, 0.0, 0.0),
            FreeCAD.Vector(D * 0.90, 0.0, back_h * 0.95),
            FreeCAD.Vector(D * 0.50, 0.0, back_h * 0.95),
            FreeCAD.Vector(0.0, 0.0, 26.0),
            FreeCAD.Vector(0.0, 0.0, 0.0),
        ]
        stand = Part.Face(Part.makePolygon(body_pts)).extrude(FreeCAD.Vector(0.0, W, 0.0))
        cut_slot = Part.makeBox(sl, W + 4.0, back_h * 1.4, FreeCAD.Vector(0.0, -2.0, 0.0))
        cut_slot.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0), 90.0 - ang)
        cut_slot.translate(FreeCAD.Vector(D * 0.16, 0.0, 14.0))
        cutters = [cut_slot]
        if v["cable"]:
            cutters.append(Part.makeBox(D * 0.70, 16.0, 18.0, FreeCAD.Vector(D * 0.10, W * 0.5 - 8.0, -1.0)))
        stand = _safe_cut_seq(stand, cutters)
        return [(_ground_z(stand), "TabletStand", (0.28, 0.34, 0.42))]

    def Activated(self):
        lang = get_language()
        dlg = TabletMountDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeTabletMount")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("タブレットスタンド作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeTabletMount error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('タブレットスタンド生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeTabletMount", Tool_MakeTabletMount())

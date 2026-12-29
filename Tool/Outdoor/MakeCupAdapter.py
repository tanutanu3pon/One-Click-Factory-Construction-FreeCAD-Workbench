# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeCupAdapter.py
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

class CupAdapterDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CupAdapterDialog, self).__init__(parent)
        self.setWindowTitle("車載ドリンクホルダー 調整リング・拡張カップの設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_car = _make_spin(74.0, 55.0, 100.0, 1.0)
        self.spin_bot = _make_spin(90.0, 45.0, 125.0, 1.0)
        self.spin_h = _make_spin(72.0, 25.0, 110.0, 2.0)
        self.spin_wall = _make_spin(3.2, 2.0, 6.0, 0.2)
        layout.addRow("車両側ホルダー内径 (下部外径):", self.spin_car)
        layout.addRow("置きたいボトル外径 (上部内径):", self.spin_bot)
        layout.addRow("アダプタ全高:", self.spin_h)
        layout.addRow("肉厚:", self.spin_wall)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "car": float(self.spin_car.value()),
            "bot": float(self.spin_bot.value()),
            "h": float(self.spin_h.value()),
            "wall": float(self.spin_wall.value()),
        }


class Tool_MakeCupAdapter:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "cup_adapter.png", "cup_adapter.jpg", fallback="jig.png"),
            "MenuText": "ドリンクホルダー調整リング作成",
            "ToolTip": "細い缶のガタつき防止や太径サーモス・ナルゲン対応の車載ホルダー変換カップを生成します",
        }

    def _build(self, v, bar, lang):
        r_base = v["car"] * 0.5 - 0.4
        r_top_in = v["bot"] * 0.5 + 0.6
        w = v["wall"]
        H = v["h"]

        if r_top_in + w <= r_base:
            # 縮小スペーサーリング（細い缶用）
            outer = Part.makeCylinder(r_base, H)
            inner = Part.makeCylinder(r_top_in, H + 2.0, FreeCAD.Vector(0.0, 0.0, w))
            slit = Part.makeBox(r_base * 0.6, 3.0, H + 2.0, FreeCAD.Vector(r_top_in - 2.0, -1.5, w))
            cup = _safe_cut_seq(outer, [inner, slit])
        else:
            # 拡張段付きカップ（太径ボトル用）
            r_top_out = r_top_in + w
            h_low = H * 0.42
            h_mid = H * 0.18
            pts = [
                FreeCAD.Vector(0.0, 0.0, 0.0),
                FreeCAD.Vector(r_base - 1.5, 0.0, 0.0),
                FreeCAD.Vector(r_base, 0.0, h_low),
                FreeCAD.Vector(r_top_out, 0.0, h_low + h_mid),
                FreeCAD.Vector(r_top_out, 0.0, H),
                FreeCAD.Vector(r_top_in, 0.0, H),
                FreeCAD.Vector(r_top_in, 0.0, h_low + h_mid),
                FreeCAD.Vector(max(6.0, r_base - w), 0.0, h_low),
                FreeCAD.Vector(max(6.0, r_base - w - 1.5), 0.0, w),
                FreeCAD.Vector(0.0, 0.0, w),
                FreeCAD.Vector(0.0, 0.0, 0.0),
            ]
            cup = Part.Face(Part.makePolygon(pts)).revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)
            # 底面結露抜き穴
            cup = _safe_cut_seq(cup, [Part.makeCylinder(5.0, w + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0))])

        return [(_ground_z(cup), "CupHolder_Adapter", (0.20, 0.22, 0.26))]

    def Activated(self):
        lang = get_language()
        dlg = CupAdapterDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeCupAdapter")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ドリンクホルダー調整リング作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeCupAdapter error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ドリンクホルダーアダプタ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCupAdapter", Tool_MakeCupAdapter())

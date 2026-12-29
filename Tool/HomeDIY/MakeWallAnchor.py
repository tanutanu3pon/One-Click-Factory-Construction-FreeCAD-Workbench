# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeWallAnchor.py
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

class WallAnchorDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(WallAnchorDialog, self).__init__(parent)
        self.setWindowTitle("中空壁・石膏ボード拡張アンカーの設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_hole = _make_spin(6.0, 4.0, 12.0, 0.5)
        self.spin_len = _make_spin(30.0, 18.0, 60.0, 2.0)
        self.spin_screw = _make_spin(3.2, 1.8, 6.0, 0.2)
        self.spin_flange = _make_spin(10.0, 6.0, 18.0, 0.5)
        self.spin_cnt = _make_int(4, 1, 12, " 個")
        layout.addRow("壁の下穴径 (D):", self.spin_hole)
        layout.addRow("アンカー全長 (L):", self.spin_len)
        layout.addRow("ビス下穴内径:", self.spin_screw)
        layout.addRow("ツバ外径:", self.spin_flange)
        layout.addRow("まとめ出力個数:", self.spin_cnt)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "hd": float(self.spin_hole.value()),
            "l": float(self.spin_len.value()),
            "sd": float(self.spin_screw.value()),
            "fd": float(self.spin_flange.value()),
            "cnt": int(self.spin_cnt.value()),
        }


class Tool_MakeWallAnchor:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "wall_anchor.png", "wall_anchor.jpg", fallback="jig.png"),
            "MenuText": "中空壁・石膏ボードアンカー作成",
            "ToolTip": "軽荷重用の拡張スリット＆返しリブ付きウォールプラグを複数まとめて生成します",
        }

    def _build(self, v, bar, lang):
        r = v["hd"] * 0.5
        L = v["l"]
        sr = min(r - 1.1, v["sd"] * 0.5)
        fr = max(r + 1.5, v["fd"] * 0.5)

        flange = Part.makeCylinder(fr, 2.0)
        shaft = Part.makeCylinder(r, L * 0.80, FreeCAD.Vector(0.0, 0.0, 2.0))
        tip = Part.makeCone(r, max(1.0, r * 0.55), L * 0.20, FreeCAD.Vector(0.0, 0.0, 2.0 + L * 0.80))
        # 回り止め・抜け止め返しフィン
        ribs = []
        for i in range(3):
            zr = 6.0 + i * (L * 0.22)
            ribs.append(Part.makeCone(r + 0.75, r, 2.8, FreeCAD.Vector(0.0, 0.0, zr)))
        plug = _safe_fuse_seq(flange, [shaft, tip] + ribs)

        # ビス下穴と拡張割りスリット
        cutters = [
            Part.makeCylinder(sr, L + 1.0, FreeCAD.Vector(0.0, 0.0, -1.0)),
            Part.makeBox(r * 2.8, 1.1, L * 0.56, FreeCAD.Vector(-r * 1.4, -0.55, L * 0.36)),
        ]
        one = _ground_z(_safe_cut_seq(plug, cutters))
        parts = []
        cols = min(4, v["cnt"])
        for i in range(v["cnt"]):
            cp = one.copy()
            cp.translate(FreeCAD.Vector((i % cols) * (fr * 2.0 + 7.0), (i // cols) * (fr * 2.0 + 7.0), 0.0))
            parts.append(cp)
        return [(Part.makeCompound(parts), f"WallAnchors_{v['cnt']}pc", (0.86, 0.88, 0.90))]

    def Activated(self):
        lang = get_language()
        dlg = WallAnchorDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeWallAnchor")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("中空壁・石膏ボードアンカー作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeWallAnchor error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('アンカー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeWallAnchor", Tool_MakeWallAnchor())

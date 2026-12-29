# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeGuylineTensioner.py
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

class GuylineTensionerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(GuylineTensionerDialog, self).__init__(parent)
        self.setWindowTitle("自在金具（ガイラインテンショナー）の設計")
        self.resize(420, 300)
        layout = QtWidgets.QFormLayout(self)
        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems(["3つ穴 定番プレート型", "2つ穴 コンパクト型", "三角プレート型"])
        self.spin_rope = _make_spin(4.0, 2.0, 7.0, 0.5)
        self.spin_t = _make_spin(4.5, 2.5, 8.0, 0.5)
        self.spin_cnt = _make_int(4, 1, 12, " 個")
        layout.addRow("金具タイプ:", self.combo_style)
        layout.addRow("対応ロープ径 (φ):", self.spin_rope)
        layout.addRow("プレート厚み:", self.spin_t)
        layout.addRow("まとめ出力個数:", self.spin_cnt)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "style": int(self.combo_style.currentIndex()),
            "rd": float(self.spin_rope.value()),
            "t": float(self.spin_t.value()),
            "cnt": int(self.spin_cnt.value()),
        }


class Tool_MakeGuylineTensioner:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "guyline_tensioner.png", "guyline_tensioner.jpg", fallback="jig.png"),
            "MenuText": "自在金具作成",
            "ToolTip": "テント・タープ用ガイラインの長さを調整できる2つ穴・3つ穴・三角自在金具を生成します",
        }

    def _build(self, v, bar, lang):
        st, rd, t, cnt = v["style"], v["rd"], v["t"], v["cnt"]
        hr = (rd + 1.0) * 0.5
        if st in (0, 1):
            n_holes = 3 if st == 0 else 2
            w = max(14.0, rd * 3.4)
            pitch = hr * 2.0 + max(5.5, rd * 1.4)
            ln = pitch * (n_holes - 1) + w
            body = Part.makeBox(ln - w, w, t, FreeCAD.Vector(-(ln - w) * 0.5, -w * 0.5, 0.0))
            c1 = Part.makeCylinder(w * 0.5, t, FreeCAD.Vector(-(ln - w) * 0.5, 0.0, 0.0))
            c2 = Part.makeCylinder(w * 0.5, t, FreeCAD.Vector((ln - w) * 0.5, 0.0, 0.0))
            one = _safe_fuse_seq(body, [c1, c2])
            holes = []
            for i in range(n_holes):
                hx = -0.5 * pitch * (n_holes - 1) + i * pitch
                holes.append(Part.makeCylinder(hr, t + 2.0, FreeCAD.Vector(hx, 0.0, -1.0)))
            one = _safe_cut_seq(one, holes)
        else:
            side = max(32.0, rd * 7.8)
            r_c = max(6.5, hr + 3.8)
            rad = side / math.sqrt(3.0)
            pts = [FreeCAD.Vector(rad * math.cos(math.radians(90.0 + 120.0 * i)), rad * math.sin(math.radians(90.0 + 120.0 * i)), 0.0) for i in range(3)]
            tri = Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(FreeCAD.Vector(0.0, 0.0, t))
            caps = [Part.makeCylinder(r_c, t, p) for p in pts]
            holes = [Part.makeCylinder(hr, t + 2.0, FreeCAD.Vector(p.x, p.y, -1.0)) for p in pts]
            one = _safe_cut_seq(_safe_fuse_seq(tri, caps), holes)

        bb = one.BoundBox
        cols = min(4, cnt)
        parts = []
        for i in range(cnt):
            cp = one.copy()
            cp.translate(FreeCAD.Vector((i % cols) * (bb.XLength + 7.0), (i // cols) * (bb.YLength + 7.0), 0.0))
            parts.append(cp)
        return [(Part.makeCompound(parts), f"GuylineTensioners_{cnt}pc", (0.88, 0.34, 0.16))]

    def Activated(self):
        lang = get_language()
        dlg = GuylineTensionerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeGuylineTensioner")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("自在金具作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeGuylineTensioner error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('自在金具生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeGuylineTensioner", Tool_MakeGuylineTensioner())

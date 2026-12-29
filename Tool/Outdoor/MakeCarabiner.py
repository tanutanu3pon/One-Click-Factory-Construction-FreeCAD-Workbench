# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeCarabiner.py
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

class CarabinerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CarabinerDialog, self).__init__(parent)
        self.setWindowTitle("樹脂製簡易カラビナ（一体板バネ）の設計")
        self.resize(430, 300)
        layout = QtWidgets.QFormLayout(self)
        self.spin_len = _make_spin(76.0, 48.0, 120.0, 2.0)
        self.spin_w = _make_spin(42.0, 28.0, 68.0, 2.0)
        self.spin_t = _make_spin(7.5, 4.5, 14.0, 0.5)
        self.spin_wall = _make_spin(6.8, 4.0, 11.0, 0.2)
        self.spin_gap = _make_spin(1.6, 0.8, 3.0, 0.2)
        layout.addRow("カラビナ全長 (L):", self.spin_len)
        layout.addRow("カラビナ全幅 (W):", self.spin_w)
        layout.addRow("厚み (Z高さ):", self.spin_t)
        layout.addRow("フレーム幅:", self.spin_wall)
        layout.addRow("ゲート先端すき間:", self.spin_gap)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "l": float(self.spin_len.value()),
            "w": float(self.spin_w.value()),
            "t": float(self.spin_t.value()),
            "fw": float(self.spin_wall.value()),
            "gap": float(self.spin_gap.value()),
        }


class Tool_MakeCarabiner:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "carabiner.png", "carabiner.jpg", fallback="jig.png"),
            "MenuText": "樹脂製カラビナ作成",
            "ToolTip": "※非登攀・軽小物用。サポート不要で一体プリントできる板バネゲート式カラビナを生成します",
        }

    def _build(self, v, bar, lang):
        L, W, T, fw, gap = v["l"], v["w"], v["t"], v["fw"], v["gap"]
        r_out = W * 0.5
        r_in = max(5.0, r_out - fw)
        span = max(12.0, L - W)

        # D型外殻
        c_top = Part.makeCylinder(r_out, T, FreeCAD.Vector(span * 0.5, 0.0, 0.0))
        c_bot = Part.makeCylinder(r_out, T, FreeCAD.Vector(-span * 0.5, 0.0, 0.0))
        mid = Part.makeBox(span, W, T, FreeCAD.Vector(-span * 0.5, -r_out, 0.0))
        outer = _safe_fuse_seq(mid, [c_top, c_bot])

        # D型中抜き
        ci_top = Part.makeCylinder(r_in, T + 2.0, FreeCAD.Vector(span * 0.5, 0.0, -1.0))
        ci_bot = Part.makeCylinder(r_in, T + 2.0, FreeCAD.Vector(-span * 0.5, 0.0, -1.0))
        mi = Part.makeBox(span, r_in * 2.0, T + 2.0, FreeCAD.Vector(-span * 0.5, -r_in, -1.0))
        inner = _safe_fuse_seq(mi, [ci_top, ci_bot])
        body = _safe_cut_seq(outer, [inner])

        # 右側(+Y側)のゲート開口切り欠き
        gate_len = max(16.0, span * 0.68)
        body = _safe_cut_seq(body, [Part.makeBox(gate_len, fw + 4.0, T + 2.0, FreeCAD.Vector(-gate_len * 0.45, r_in - 1.0, -1.0))])

        # 内側へしなるコンプライアント一体板バネゲート
        sp_t = max(2.4, fw * 0.42)
        x_root = -gate_len * 0.45 - 1.5
        x_tip = gate_len * 0.55 - gap
        p0 = FreeCAD.Vector(x_root, r_in + fw * 0.35, 0.0)
        p1 = FreeCAD.Vector(x_tip, r_in - 1.5, 0.0)
        p2 = FreeCAD.Vector(x_tip, r_in - 1.5 + sp_t, 0.0)
        p3 = FreeCAD.Vector(x_root, r_in + fw * 0.35 + sp_t, 0.0)
        gate = Part.Face(Part.makePolygon([p0, p1, p2, p3, p0])).extrude(FreeCAD.Vector(0.0, 0.0, T))
        carabiner = _safe_fuse_seq(body, [gate])

        return [(_ground_z(carabiner), "Carabiner_Utility", (0.90, 0.36, 0.16))]

    def Activated(self):
        lang = get_language()
        dlg = CarabinerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeCarabiner")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("樹脂製カラビナ作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeCarabiner error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('カラビナ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCarabiner", Tool_MakeCarabiner())

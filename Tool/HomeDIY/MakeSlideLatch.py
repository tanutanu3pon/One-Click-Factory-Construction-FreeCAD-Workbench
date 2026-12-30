# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeSlideLatch.py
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

class SlideLatchDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(SlideLatchDialog, self).__init__(parent)
        self.setWindowTitle("スライドかんぬき（簡易ラッチ）の設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_len = _make_spin(75.0, 45.0, 140.0, 5.0)
        self.spin_w = _make_spin(36.0, 24.0, 64.0, 2.0)
        self.spin_rod = _make_spin(10.0, 6.0, 18.0, 1.0)
        self.spin_clr = _make_spin(0.30, 0.15, 0.60, 0.05)
        layout.addRow("台座全長 (L):", self.spin_len)
        layout.addRow("台座幅 (W):", self.spin_w)
        layout.addRow("かんぬき棒径:", self.spin_rod)
        layout.addRow("スライドクリアランス:", self.spin_clr)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "l": float(self.spin_len.value()),
            "w": float(self.spin_w.value()),
            "rod": float(self.spin_rod.value()),
            "clr": float(self.spin_clr.value()),
        }


class Tool_MakeSlideLatch:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "slide_latch.png", "slide_latch.jpg", fallback="jig.png"),
            "MenuText": "スライドかんぬき作成",
            "ToolTip": "小扉や収納ボックスに使えるガイド台座・スライドロッド・受け金具の簡易ラッチ一式を生成します",
        }

    def _build(self, v, bar, lang):
        L, W, rod_d, clr = v["l"], v["w"], v["rod"], v["clr"]
        base_t = 4.0
        r_rod = rod_d * 0.5
        wall = 3.6
        r_arch = r_rod + clr + wall
        zc = base_t + r_rod + clr

        # 1. ガイド台座
        plate = Part.makeBox(L, W, base_t, FreeCAD.Vector(0.0, -W * 0.5, 0.0))
        guides = []
        for x0 in (4.0, L - 22.0):
            arch = Part.makeCylinder(r_arch, 18.0, FreeCAD.Vector(x0, 0.0, zc), FreeCAD.Vector(1.0, 0.0, 0.0))
            stem = Part.makeBox(18.0, r_arch * 2.0, zc, FreeCAD.Vector(x0, -r_arch, 0.0))
            guides.extend([arch, stem])
        base = _safe_fuse_seq(plate, guides)
        cutters = [Part.makeCylinder(r_rod + clr, L + 6.0, FreeCAD.Vector(-3.0, 0.0, zc), FreeCAD.Vector(1.0, 0.0, 0.0))]
        # 後ろ側のガイドの上に、ツマミの軸が通る溝をあける（棒より狭いので、棒は外れない）
        slot = r_rod * 1.3 + clr * 2.0 + 0.4
        cutters.append(Part.makeBox(24.0, slot, r_arch + 2.0, FreeCAD.Vector(-1.0, -slot * 0.5, zc)))
        for bx in (13.0, L - 13.0):
            for sy in (-1.0, 1.0):
                cutters.append(Part.makeCylinder(2.1, base_t + 3.0, FreeCAD.Vector(bx, sy * (W * 0.5 - 5.5), -1.0)))
        base = _safe_cut_seq(base, cutters)

        # 2. 受け金具キーパー
        k_len = 22.0
        keeper_p = Part.makeBox(k_len, W, base_t, FreeCAD.Vector(L + 10.0, -W * 0.5, 0.0))
        k_arch = Part.makeCylinder(r_arch, k_len, FreeCAD.Vector(L + 10.0, 0.0, zc), FreeCAD.Vector(1.0, 0.0, 0.0))
        k_stem = Part.makeBox(k_len, r_arch * 2.0, zc, FreeCAD.Vector(L + 10.0, -r_arch, 0.0))
        keeper = _safe_fuse_seq(keeper_p, [k_arch, k_stem])
        k_cuts = [Part.makeCylinder(r_rod + clr + 0.15, k_len + 4.0, FreeCAD.Vector(L + 8.0, 0.0, zc), FreeCAD.Vector(1.0, 0.0, 0.0))]
        for sy in (-1.0, 1.0):
            k_cuts.append(Part.makeCylinder(2.1, base_t + 3.0, FreeCAD.Vector(L + 10.0 + k_len * 0.5, sy * (W * 0.5 - 5.5), -1.0)))
        keeper = _safe_cut_seq(keeper, k_cuts)

        # 3. スライドロッド＋操作ツマミ（フラット面を下にして横配置）
        rod_len = L + 22.0
        rod = Part.makeCylinder(r_rod, rod_len, FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0))
        knob_h = 16.0
        knob_post = Part.makeCylinder(r_rod * 0.65, knob_h, FreeCAD.Vector(L * 0.42, 0.0, 0.0))
        knob_cap = Part.makeCylinder(r_rod * 1.15, 5.0, FreeCAD.Vector(L * 0.42, 0.0, knob_h - 1.0))
        bolt = _safe_fuse_seq(rod, [knob_post, knob_cap])
        # プリントしやすいようフラットカット
        bolt = _safe_cut_seq(bolt, [Part.makeBox(rod_len + 8.0, rod_d * 3.0, r_rod, FreeCAD.Vector(-4.0, -rod_d * 1.5, -r_rod * 1.6))])
        bolt.translate(FreeCAD.Vector(0.0, W + 12.0, 0.0))

        return [
            (_ground_z(base), "SlideLatch_Base", (0.28, 0.32, 0.38)),
            (_ground_z(keeper), "SlideLatch_Keeper", (0.28, 0.32, 0.38)),
            (_ground_z(bolt), "SlideLatch_Bolt", (0.86, 0.38, 0.16)),
        ]

    def Activated(self):
        lang = get_language()
        dlg = SlideLatchDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeSlideLatch")
        begin_parts(doc)
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("スライドかんぬき作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                bundle_parts(doc, "スライドかんぬき")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeSlideLatch error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('スライドかんぬき生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeSlideLatch", Tool_MakeSlideLatch())

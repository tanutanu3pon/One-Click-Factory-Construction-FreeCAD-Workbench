# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeLBracket.py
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

class LBracketDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(LBracketDialog, self).__init__(parent)
        self.setWindowTitle("L字補強ブラケットの設計")
        self.resize(430, 340)
        layout = QtWidgets.QFormLayout(self)
        self.spin_a = _make_spin(50.0, 20.0, 200.0, 5.0)
        self.spin_b = _make_spin(50.0, 20.0, 200.0, 5.0)
        self.spin_w = _make_spin(24.0, 10.0, 100.0, 2.0)
        self.spin_t = _make_spin(5.0, 2.5, 16.0, 0.5)
        self.spin_hole = _make_spin(4.5, 2.5, 10.5, 0.5)
        self.spin_nhole = _make_int(2, 1, 4, " 個")
        self.combo_gus = QtWidgets.QComboBox()
        self.combo_gus.addItems(["両側補強ガセット付き (高剛性)", "中央補強リブ付き", "リブなしシンプルL字"])
        self.chk_cs = QtWidgets.QCheckBox("皿ビス用の皿ざぐり (90°) を入れる")
        self.chk_cs.setChecked(True)
        layout.addRow("水平アーム長 (A):", self.spin_a)
        layout.addRow("垂直アーム長 (B):", self.spin_b)
        layout.addRow("ブラケット幅 (W):", self.spin_w)
        layout.addRow("板厚 (T):", self.spin_t)
        layout.addRow("ビス穴径:", self.spin_hole)
        layout.addRow("各辺の穴数:", self.spin_nhole)
        layout.addRow("補強リブ形状:", self.combo_gus)
        layout.addRow("", self.chk_cs)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "a": float(self.spin_a.value()),
            "b": float(self.spin_b.value()),
            "w": float(self.spin_w.value()),
            "t": float(self.spin_t.value()),
            "hd": float(self.spin_hole.value()),
            "nh": int(self.spin_nhole.value()),
            "gus": int(self.combo_gus.currentIndex()),
            "cs": bool(self.chk_cs.isChecked()),
        }


class Tool_MakeLBracket:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "l_bracket.png", "l_bracket.jpg", fallback="jig.png"),
            "MenuText": "L字補強ブラケット作成",
            "ToolTip": "補強ガセット・皿ビスざぐり付きの棚受け／家具補強L字金具を生成します",
        }

    def _build(self, v, bar, lang):
        a, b, w, t, hd, nh, gus, cs = v["a"], v["b"], v["w"], v["t"], v["hd"], v["nh"], v["gus"], v["cs"]
        pts = [
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(a, 0.0, 0.0),
            FreeCAD.Vector(a, t, 0.0),
            FreeCAD.Vector(t, t, 0.0),
            FreeCAD.Vector(t, b, 0.0),
            FreeCAD.Vector(0.0, b, 0.0),
            FreeCAD.Vector(0.0, 0.0, 0.0),
        ]
        # 側面をZ=0にして平置き（3Dプリント時の強度最大化）
        bracket = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, w))

        gus_parts = []
        gt = max(2.5, min(5.0, w * 0.18))
        g_pts = [
            FreeCAD.Vector(t, t, 0.0),
            FreeCAD.Vector(a * 0.78, t, 0.0),
            FreeCAD.Vector(t, b * 0.78, 0.0),
            FreeCAD.Vector(t, t, 0.0),
        ]
        if gus == 0 and w >= 14.0:
            for z0 in (0.0, w - gt):
                g = Part.Face(Part.makePolygon(g_pts)).extrude(FreeCAD.Vector(0.0, 0.0, gt))
                g.translate(FreeCAD.Vector(0.0, 0.0, z0))
                gus_parts.append(g)
        elif gus == 1:
            g = Part.Face(Part.makePolygon(g_pts)).extrude(FreeCAD.Vector(0.0, 0.0, gt))
            g.translate(FreeCAD.Vector(0.0, 0.0, (w - gt) * 0.5))
            gus_parts.append(g)
        bracket = _safe_fuse_seq(bracket, gus_parts)

        bar.update(60, translate_text("ビス穴と皿ざぐりを加工中...", lang))
        cutters = []
        hr = hd * 0.5
        cs_r = hr * 1.75
        cs_d = min(t * 0.72, cs_r - hr)

        def _hole_positions(arm_len, count):
            start = t + max(hd + 4.0, (arm_len - t) * 0.30)
            end = arm_len - max(hd * 0.9 + 2.5, 6.0)
            if count == 1 or end <= start:
                return [0.5 * (t + arm_len)]
            return [start + (end - start) * i / float(count - 1) for i in range(count)]

        zs_a = [w * 0.5] if gus != 1 else [w * 0.25, w * 0.75]
        for xa in _hole_positions(a, nh):
            for zc in zs_a:
                cutters.append(Part.makeCylinder(hr, t + 4.0, FreeCAD.Vector(xa, -2.0, zc), FreeCAD.Vector(0.0, 1.0, 0.0)))
                if cs and cs_d > 0.2:
                    cutters.append(Part.makeCone(hr, cs_r, cs_d + 0.1, FreeCAD.Vector(xa, t - cs_d, zc), FreeCAD.Vector(0.0, 1.0, 0.0)))
        for yb in _hole_positions(b, nh):
            for zc in zs_a:
                cutters.append(Part.makeCylinder(hr, t + 4.0, FreeCAD.Vector(-2.0, yb, zc), FreeCAD.Vector(1.0, 0.0, 0.0)))
                if cs and cs_d > 0.2:
                    cutters.append(Part.makeCone(hr, cs_r, cs_d + 0.1, FreeCAD.Vector(t - cs_d, yb, zc), FreeCAD.Vector(1.0, 0.0, 0.0)))

        bracket = _safe_cut_seq(bracket, cutters)
        return [(_ground_z(bracket), f"LBracket_{int(a)}x{int(b)}", (0.72, 0.76, 0.80))]

    def Activated(self):
        lang = get_language()
        dlg = LBracketDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeLBracket")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("L字補強ブラケット作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeLBracket error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('L字ブラケット生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeLBracket", Tool_MakeLBracket())

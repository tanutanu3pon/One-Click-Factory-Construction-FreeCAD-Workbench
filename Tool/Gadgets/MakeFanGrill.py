# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeFanGrill.py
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

class FanGrillDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(FanGrillDialog, self).__init__(parent)
        self.setWindowTitle("PCケースファンガード（指詰め・配線保護網）の設計")
        self.resize(430, 300)
        layout = QtWidgets.QFormLayout(self)
        self.combo_sz = QtWidgets.QComboBox()
        self.combo_sz.addItems(["80 mm 角 (穴ピッチ 71.5mm)", "92 mm 角 (穴ピッチ 82.5mm)", "120 mm 角 (穴ピッチ 105mm)", "140 mm 角 (穴ピッチ 125mm)"])
        self.combo_sz.setCurrentIndex(2)
        self.combo_pat = QtWidgets.QComboBox()
        self.combo_pat.addItems(["同心リング＋放射スポーク網 (静音・低抵抗)", "十字スリットグリッド網"])
        self.spin_t = _make_spin(3.2, 2.0, 6.0, 0.2)
        layout.addRow("ファン規格:", self.combo_sz)
        layout.addRow("ガード網パターン:", self.combo_pat)
        layout.addRow("ガード厚み:", self.spin_t)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        sizes = [(80.0, 71.5), (92.0, 82.5), (120.0, 105.0), (140.0, 125.0)]
        fs, hp = sizes[self.combo_sz.currentIndex()]
        return {"fs": fs, "hp": hp, "pat": int(self.combo_pat.currentIndex()), "t": float(self.spin_t.value())}


class Tool_MakeFanGrill:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "fan_grill.png", "fan_grill.jpg", fallback="jig.png"),
            "MenuText": "PCファンガード作成",
            "ToolTip": "80〜140mm角PCケースファンに対応した静音同心リング／グリッド保護網を生成します",
        }

    def _build(self, v, bar, lang):
        fs, hp, pat, t = v["fs"], v["hp"], v["pat"], v["t"]
        r_open = fs * 0.46
        frame = Part.makeBox(fs, fs, t, FreeCAD.Vector(-fs * 0.5, -fs * 0.5, 0.0))
        cutters = [Part.makeCylinder(r_open, t + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0))]
        for sx in (-hp * 0.5, hp * 0.5):
            for sy in (-hp * 0.5, hp * 0.5):
                cutters.append(Part.makeCylinder(2.3, t + 2.0, FreeCAD.Vector(sx, sy, -1.0)))
        grill = _safe_cut_seq(frame, cutters)

        adds = []
        if pat == 0:
            # 同心リング＋放射スポーク
            hub = Part.makeCylinder(r_open * 0.24, t)
            adds.append(hub)
            for frac in (0.44, 0.64, 0.84):
                ro = r_open * frac
                ri = max(1.0, ro - 2.4)
                adds.append(Part.makeCylinder(ro, t).cut(Part.makeCylinder(ri, t + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0))))
            for i in range(4):
                sp = Part.makeBox(r_open * 2.0, 2.8, t, FreeCAD.Vector(-r_open, -1.4, 0.0))
                sp.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 45.0 * i)
                adds.append(sp)
        else:
            step = max(9.0, fs / 11.0)
            pos = -r_open + step
            while pos < r_open - 3.0:
                adds.append(Part.makeBox(r_open * 2.0, 2.4, t, FreeCAD.Vector(-r_open, pos - 1.2, 0.0)))
                adds.append(Part.makeBox(2.4, r_open * 2.0, t, FreeCAD.Vector(pos - 1.2, -r_open, 0.0)))
                pos += step

        net = None
        for a in adds:
            net = a if net is None else _safe_fuse_seq(net, [a])
        if net is not None:
            net = net.common(Part.makeCylinder(r_open + 1.5, t + 1.0, FreeCAD.Vector(0.0, 0.0, -0.5)))
            grill = _safe_fuse_seq(grill, [net])
        return [(_ground_z(grill), f"FanGrill_{int(fs)}mm", (0.20, 0.22, 0.26))]

    def Activated(self):
        lang = get_language()
        dlg = FanGrillDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeFanGrill")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("PCファンガード作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeFanGrill error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('PCファンガード生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeFanGrill", Tool_MakeFanGrill())

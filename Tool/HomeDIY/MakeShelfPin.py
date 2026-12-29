# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeShelfPin.py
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

class ShelfPinDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(ShelfPinDialog, self).__init__(parent)
        self.setWindowTitle("棚ダボ・棚受けピンの設計")
        self.resize(420, 320)
        layout = QtWidgets.QFormLayout(self)
        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems(["L字棚受けダボ (ズレ止めリブ付き)", "丸棒ストレートダボ (差込両端面取り)", "ビス穴付きL字棚受け"])
        self.spin_peg_d = _make_spin(4.85, 2.8, 10.0, 0.1)
        self.spin_peg_l = _make_spin(8.5, 4.0, 20.0, 0.5)
        self.spin_tab_l = _make_spin(14.0, 8.0, 30.0, 1.0)
        self.spin_tab_w = _make_spin(12.0, 6.0, 24.0, 1.0)
        self.spin_cnt = _make_int(4, 1, 12, " 個")
        layout.addRow("ダボ形状:", self.combo_style)
        layout.addRow("差込ピン径 (φ5穴は4.85推奨):", self.spin_peg_d)
        layout.addRow("差込ピン長:", self.spin_peg_l)
        layout.addRow("棚板受け部長さ:", self.spin_tab_l)
        layout.addRow("棚板受け部幅:", self.spin_tab_w)
        layout.addRow("まとめ出力個数:", self.spin_cnt)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "style": int(self.combo_style.currentIndex()),
            "pd": float(self.spin_peg_d.value()),
            "pl": float(self.spin_peg_l.value()),
            "tl": float(self.spin_tab_l.value()),
            "tw": float(self.spin_tab_w.value()),
            "cnt": int(self.spin_cnt.value()),
        }


class Tool_MakeShelfPin:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "shelf_pin.png", "shelf_pin.jpg", fallback="jig.png"),
            "MenuText": "棚ダボ・棚受けピン作成",
            "ToolTip": "カラーボックス・本棚用の差込棚ダボを複数まとめて生成します",
        }

    def _make_one(self, v):
        st, pr, pl, tl, tw = v["style"], v["pd"] * 0.5, v["pl"], v["tl"], v["tw"]
        if st == 1:
            # 両端面取りストレート丸ダボ
            ch = min(1.0, pr * 0.35)
            mid_l = max(2.0, pl * 2.0 - ch * 2.0)
            c1 = Part.makeCone(max(0.4, pr - ch), pr, ch, FreeCAD.Vector(0.0, 0.0, 0.0))
            cm = Part.makeCylinder(pr, mid_l, FreeCAD.Vector(0.0, 0.0, ch))
            c2 = Part.makeCone(pr, max(0.4, pr - ch), ch, FreeCAD.Vector(0.0, 0.0, ch + mid_l))
            # 強度確保のため横倒しで底面フラット
            pin = c1.fuse(cm).fuse(c2)
            pin.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0), 90.0)
            return _ground_z(pin)

        # L字棚受けダボ（横倒し平置き Z=0..tw でプリント強度を最大化）
        t_back = max(3.5, pr * 1.45)
        t_shelf = max(3.6, pr * 1.50)
        sh_pts = [
            FreeCAD.Vector(0.0, -t_shelf * 0.5, 0.0),
            FreeCAD.Vector(tl, -t_shelf * 0.5, 0.0),
            FreeCAD.Vector(tl, t_shelf * 0.5, 0.0),
            FreeCAD.Vector(0.0, t_shelf * 0.5, 0.0),
            FreeCAD.Vector(0.0, -t_shelf * 0.5, 0.0),
        ]
        shelf = Part.Face(Part.makePolygon(sh_pts)).extrude(FreeCAD.Vector(0.0, 0.0, tw))
        back = Part.makeBox(t_back, max(tw, pr * 2.6 + 3.0), tw, FreeCAD.Vector(-t_back, -t_shelf * 0.5, 0.0))
        peg_ch = min(0.8, pr * 0.25)
        peg = Part.makeCylinder(pr, max(1.0, pl - peg_ch), FreeCAD.Vector(-t_back, 0.0, tw * 0.5), FreeCAD.Vector(-1.0, 0.0, 0.0))
        tip = Part.makeCone(pr, max(0.4, pr - peg_ch), peg_ch, FreeCAD.Vector(-t_back - pl + peg_ch, 0.0, tw * 0.5), FreeCAD.Vector(-1.0, 0.0, 0.0))
        # 下側三角補強リブ
        rib_pts = [
            FreeCAD.Vector(0.0, -t_shelf * 0.5, 0.0),
            FreeCAD.Vector(tl * 0.68, -t_shelf * 0.5, 0.0),
            FreeCAD.Vector(0.0, -t_shelf * 0.5 - max(4.0, t_shelf * 1.1), 0.0),
            FreeCAD.Vector(0.0, -t_shelf * 0.5, 0.0),
        ]
        rib = Part.Face(Part.makePolygon(rib_pts)).extrude(FreeCAD.Vector(0.0, 0.0, tw * 0.45))
        rib.translate(FreeCAD.Vector(0.0, 0.0, tw * 0.275))
        pin = _safe_fuse_seq(shelf, [back, peg, tip, rib])

        if st == 0:
            # 棚板ズレ止め小段差リブ
            lip = Part.makeBox(2.4, 1.8, tw, FreeCAD.Vector(tl - 2.4, t_shelf * 0.5, 0.0))
            pin = _safe_fuse_seq(pin, [lip])
        elif st == 2:
            hole = Part.makeCylinder(1.65, t_shelf + 4.0, FreeCAD.Vector(tl * 0.58, -t_shelf * 0.5 - 2.0, tw * 0.5), FreeCAD.Vector(0.0, 1.0, 0.0))
            pin = _safe_cut_seq(pin, [hole])
        return _ground_z(pin)

    def _build(self, v, bar, lang):
        one = self._make_one(v)
        bb = one.BoundBox
        pitch_x = bb.XLength + 8.0
        pitch_y = bb.YLength + 8.0
        cols = min(4, v["cnt"])
        parts = []
        for i in range(v["cnt"]):
            c = i % cols
            r = i // cols
            cp = one.copy()
            cp.translate(FreeCAD.Vector(c * pitch_x, r * pitch_y, 0.0))
            parts.append(cp)
        return [(Part.makeCompound(parts), f"ShelfPins_{v['cnt']}pc", (0.86, 0.84, 0.78))]

    def Activated(self):
        lang = get_language()
        dlg = ShelfPinDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeShelfPin")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("棚ダボ・棚受けピン作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeShelfPin error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('棚ダボ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeShelfPin", Tool_MakeShelfPin())

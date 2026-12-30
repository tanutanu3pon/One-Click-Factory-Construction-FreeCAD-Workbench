# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeKeycap.py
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

class KeycapDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(KeycapDialog, self).__init__(parent)
        self.setWindowTitle("MX互換カスタムキーキャップの設計")
        self.resize(420, 310)
        layout = QtWidgets.QFormLayout(self)
        self.combo_u = QtWidgets.QComboBox()
        self.combo_u.addItems(["1.00 U (標準キー)", "1.25 U (Ctrl/Alt)", "1.50 U (Tab/Backslash)", "2.00 U (Backspace)", "2.25 U (Enter/Shift)", "2.75 U (右Shift)"])
        self.spin_h = _make_spin(9.5, 6.0, 16.0, 0.5)
        self.spin_tilt = _make_spin(7.0, 0.0, 14.0, 1.0)
        self.spin_clr = _make_spin(0.10, 0.0, 0.30, 0.02)
        self.chk_dish = QtWidgets.QCheckBox("キートップ上面に指馴染みディッシュ凹みを付ける")
        self.chk_dish.setChecked(True)
        layout.addRow("キー幅サイズ:", self.combo_u)
        layout.addRow("キーキャップ高さ (H):", self.spin_h)
        layout.addRow("キートップ傾斜角:", self.spin_tilt)
        layout.addRow("MX十字ステム公差:", self.spin_clr)
        layout.addRow("", self.chk_dish)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        u_vals = [1.0, 1.25, 1.5, 2.0, 2.25, 2.75]
        return {
            "u": u_vals[self.combo_u.currentIndex()],
            "h": float(self.spin_h.value()),
            "tilt": float(self.spin_tilt.value()),
            "clr": float(self.spin_clr.value()),
            "dish": bool(self.chk_dish.isChecked()),
        }


class Tool_MakeKeycap:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "keycap.png", "keycap.jpg", fallback="jig.png"),
            "MenuText": "カスタムキーキャップ作成",
            "ToolTip": "Cherry MX互換十字ステムを備えたカスタム幅（1U〜2.75U）のキーキャップを生成します",
        }

    def _rect_wire(self, w, d, z):
        hw, hd = w * 0.5, d * 0.5
        return Part.makePolygon([
            FreeCAD.Vector(-hw, -hd, z),
            FreeCAD.Vector(hw, -hd, z),
            FreeCAD.Vector(hw, hd, z),
            FreeCAD.Vector(-hw, hd, z),
            FreeCAD.Vector(-hw, -hd, z),
        ])

    def _build(self, v, bar, lang):
        u, h, tilt, clr = v["u"], v["h"], v["tilt"], v["clr"]
        pitch = 19.05
        bot_w = u * pitch - 1.05
        bot_d = 18.0
        top_w = bot_w - 4.2
        top_d = bot_d - 4.6
        wall = 1.5

        # 傾きとくぼみで削る深さだけ、裏の空洞も低くする
        slope = math.tan(math.radians(tilt)) if tilt > 0.2 else 0.0
        drop = max(slope * (top_d * 0.75 - wall), 0.85 if v["dish"] else 0.0)
        ceiling = max(2.0, h - wall - drop)

        w_out = [self._rect_wire(bot_w, bot_d, 0.0), self._rect_wire(top_w, top_d, h)]
        w_in = [self._rect_wire(bot_w - wall * 2.0, bot_d - wall * 2.0, -0.5), self._rect_wire(top_w - wall * 2.0, top_d - wall * 2.0, ceiling)]
        cap = _safe_cut_seq(Part.makeLoft(w_out, True, True), [Part.makeLoft(w_in, True, True)])

        # MX十字ステム（外径φ5.5mm、十字スリット 4.1×1.17mm + 公差）
        stem_h = ceiling
        stem = Part.makeCylinder(2.75, stem_h, FreeCAD.Vector(0.0, 0.0, 0.4))
        c_len = 4.15 + clr
        c_th = 1.18 + clr
        cut1 = Part.makeBox(c_len, c_th, stem_h, FreeCAD.Vector(-c_len * 0.5, -c_th * 0.5, -0.5))
        cut2 = Part.makeBox(c_th, c_len, stem_h, FreeCAD.Vector(-c_th * 0.5, -c_len * 0.5, -0.5))
        # 上部面取り傾斜カット
        cap = _safe_fuse_seq(cap, [stem])
        cutters = [cut1, cut2]
        if tilt > 0.2:
            t_cut = Part.makeBox(bot_w * 2.0, bot_d * 2.0, h, FreeCAD.Vector(-bot_w, -bot_d, 0.0))
            t_cut.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), -tilt)
            t_cut.translate(FreeCAD.Vector(0.0, 0.0, h - math.tan(math.radians(tilt)) * top_d * 0.25))
            cutters.append(t_cut)
        if v["dish"]:
            dr = max(16.0, top_w * 1.45)
            cutters.append(Part.makeCylinder(dr, top_w + 4.0, FreeCAD.Vector(-top_w * 0.5 - 2.0, 0.0, h + dr - 0.85), FreeCAD.Vector(1.0, 0.0, 0.0)))
        cap = _safe_cut_seq(cap, cutters)
        return [(_ground_z(cap), f"Keycap_MX_{int(u*100)}u", (0.92, 0.36, 0.24))]

    def Activated(self):
        lang = get_language()
        dlg = KeycapDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeKeycap")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("カスタムキーキャップ作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeKeycap error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('キーキャップ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeKeycap", Tool_MakeKeycap())

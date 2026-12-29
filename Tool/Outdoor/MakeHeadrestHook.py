# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeHeadrestHook.py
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

class HeadrestHookDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(HeadrestHookDialog, self).__init__(parent)
        self.setWindowTitle("車載ヘッドレストフックの設計")
        self.resize(420, 300)
        layout = QtWidgets.QFormLayout(self)
        self.spin_post = _make_spin(12.5, 8.0, 18.0, 0.5)
        self.spin_drop = _make_spin(76.0, 48.0, 120.0, 4.0)
        self.spin_w = _make_spin(18.0, 12.0, 32.0, 1.0)
        self.spin_t = _make_spin(7.5, 5.0, 12.0, 0.5)
        self.chk_dual = QtWidgets.QCheckBox("荷物を2つ掛けられるダブルフックにする")
        self.chk_dual.setChecked(True)
        layout.addRow("ヘッドレスト支柱径 (D):", self.spin_post)
        layout.addRow("フック全体の長さ:", self.spin_drop)
        layout.addRow("フック厚み (Z幅):", self.spin_w)
        layout.addRow("アーム肉厚:", self.spin_t)
        layout.addRow("", self.chk_dual)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "pd": float(self.spin_post.value()),
            "drop": float(self.spin_drop.value()),
            "w": float(self.spin_w.value()),
            "t": float(self.spin_t.value()),
            "dual": bool(self.chk_dual.isChecked()),
        }


class Tool_MakeHeadrestHook:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "headrest_hook.png", "headrest_hook.jpg", fallback="jig.png"),
            "MenuText": "車載ヘッドレストフック作成",
            "ToolTip": "シート支柱にカチッと留められる脱落防止C字ロック付き車載バッグフックを生成します",
        }

    def _build(self, v, bar, lang):
        r_in = v["pd"] * 0.5 + 0.15
        drop, w, t = v["drop"], v["w"], v["t"]
        r_out = r_in + t

        # 脱落防止C字クリップ
        clip = Part.makeCylinder(r_out, w).cut(Part.makeCylinder(r_in, w + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0)))
        open_w = r_in * 1.44
        clip = _safe_cut_seq(clip, [Part.makeBox(r_out + 4.0, open_w, w + 2.0, FreeCAD.Vector(-r_out - 4.0, -open_w * 0.5, -1.0))])

        # 下方アーム＋荷掛けJ字フック
        arm = Part.makeBox(drop, t * 1.35, w, FreeCAD.Vector(r_in + t * 0.2, -t * 0.675, 0.0))
        j1 = Part.makeCylinder(15.0, w, FreeCAD.Vector(r_in + drop, 15.0 - t * 0.675, 0.0))
        j1_cut = Part.makeCylinder(max(4.0, 15.0 - t * 1.1), w + 2.0, FreeCAD.Vector(r_in + drop, 15.0 - t * 0.675, -1.0))
        j1_open = Part.makeBox(24.0, 26.0, w + 2.0, FreeCAD.Vector(r_in + drop - 20.0, 10.0, -1.0))
        j1_hook = _safe_cut_seq(j1, [j1_cut, j1_open])
        hook = _safe_fuse_seq(clip, [arm, j1_hook])

        if v["dual"]:
            j2 = Part.makeCylinder(13.0, w, FreeCAD.Vector(r_in + drop * 0.68, -(13.0 - t * 0.675), 0.0))
            j2_cut = Part.makeCylinder(max(4.0, 13.0 - t * 1.05), w + 2.0, FreeCAD.Vector(r_in + drop * 0.68, -(13.0 - t * 0.675), -1.0))
            j2_open = Part.makeBox(22.0, 24.0, w + 2.0, FreeCAD.Vector(r_in + drop * 0.68 - 18.0, -34.0, -1.0))
            hook = _safe_fuse_seq(hook, [_safe_cut_seq(j2, [j2_cut, j2_open])])

        return [(_ground_z(hook), "Car_HeadrestHook", (0.20, 0.22, 0.26))]

    def Activated(self):
        lang = get_language()
        dlg = HeadrestHookDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeHeadrestHook")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("車載ヘッドレストフック作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeHeadrestHook error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ヘッドレストフック生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeHeadrestHook", Tool_MakeHeadrestHook())

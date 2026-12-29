# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeRopeWindBoard.py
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

class RopeWindBoardDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(RopeWindBoardDialog, self).__init__(parent)
        self.setWindowTitle("パラコード・ガイライン巻きボードの設計")
        self.resize(420, 290)
        layout = QtWidgets.QFormLayout(self)
        self.spin_l = _make_spin(145.0, 80.0, 220.0, 5.0)
        self.spin_w = _make_spin(62.0, 34.0, 110.0, 2.0)
        self.spin_t = _make_spin(4.2, 2.5, 8.0, 0.2)
        self.spin_rope = _make_spin(4.0, 2.0, 8.0, 0.5)
        layout.addRow("ボード全長 (L):", self.spin_l)
        layout.addRow("ボード幅 (W):", self.spin_w)
        layout.addRow("ボード厚み (T):", self.spin_t)
        layout.addRow("ロープ端止め溝幅 (φ):", self.spin_rope)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "l": float(self.spin_l.value()),
            "w": float(self.spin_w.value()),
            "t": float(self.spin_t.value()),
            "rd": float(self.spin_rope.value()),
        }


class Tool_MakeRopeWindBoard:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "rope_wind_board.png", "rope_wind_board.jpg", fallback="jig.png"),
            "MenuText": "パラコード巻きボード作成",
            "ToolTip": "パラコードやテント用ガイラインを絡めず整理できる端止めスリット・吊り穴付きボードを生成します",
        }

    def _build(self, v, bar, lang):
        L, W, T, rd = v["l"], v["w"], v["t"], v["rd"]
        board = Part.makeBox(L, W, T, FreeCAD.Vector(-L * 0.5, -W * 0.5, 0.0))
        u_r = max(7.0, W * 0.28)
        u_d = min(L * 0.16, u_r * 1.4)
        cutters = []
        # 両端U字巻き凹み
        for sx in (-1.0, 1.0):
            cx = sx * (L * 0.5 - u_d)
            cutters.append(Part.makeCylinder(u_r, T + 2.0, FreeCAD.Vector(cx, 0.0, -1.0)))
            x0 = cx if sx > 0 else (-L * 0.5 - 2.0)
            cutters.append(Part.makeBox(u_d + 2.0, u_r * 2.0, T + 2.0, FreeCAD.Vector(x0, -u_r, -1.0)))
        # 上下側面のわずかなウエスト凹み
        for sy in (-1.0, 1.0):
            cutters.append(Part.makeBox(L * 0.58, 7.0, T + 2.0, FreeCAD.Vector(-L * 0.29, (W * 0.5 - 5.0) if sy > 0 else (-W * 0.5 - 2.0), -1.0)))
        # ロープ端挟み込みVスリット（四隅）
        sw = max(1.6, rd * 0.65)
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                cutters.append(Part.makeBox(sw, 11.0, T + 2.0, FreeCAD.Vector(sx * (L * 0.36) - sw * 0.5, (W * 0.5 - 9.0) if sy > 0 else (-W * 0.5 - 2.0), -1.0)))
        # 吊り下げ丸穴＆内部軽量化窓
        cutters.append(Part.makeBox(L * 0.34, W * 0.30, T + 2.0, FreeCAD.Vector(-L * 0.17, -W * 0.15, -1.0)))
        board = _safe_cut_seq(board, cutters)
        return [(_ground_z(board), "RopeWind_Board", (0.28, 0.38, 0.24))]

    def Activated(self):
        lang = get_language()
        dlg = RopeWindBoardDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeRopeWindBoard")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("パラコード巻きボード作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeRopeWindBoard error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('コード巻きボード生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeRopeWindBoard", Tool_MakeRopeWindBoard())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeCornerGuard.py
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

class CornerGuardDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CornerGuardDialog, self).__init__(parent)
        self.setWindowTitle("角ガード・エッジカバーの設計")
        self.resize(420, 310)
        layout = QtWidgets.QFormLayout(self)
        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems(["3方向コーナーキャップ (テーブル角保護)", "L字エッジガード (壁の出隅保護)"])
        self.spin_arm = _make_spin(36.0, 15.0, 180.0, 2.0)
        self.spin_t = _make_spin(4.0, 2.0, 12.0, 0.5)
        self.spin_board = _make_spin(20.0, 8.0, 60.0, 1.0)
        self.spin_tape = _make_spin(0.8, 0.0, 2.0, 0.1)
        layout.addRow("ガード形状:", self.combo_mode)
        layout.addRow("アーム長 / ガイド長さ:", self.spin_arm)
        layout.addRow("カバー肉厚:", self.spin_t)
        layout.addRow("対象天板厚み / 片幅:", self.spin_board)
        layout.addRow("両面テープ貼付逃げ溝深さ:", self.spin_tape)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "mode": int(self.combo_mode.currentIndex()),
            "arm": float(self.spin_arm.value()),
            "t": float(self.spin_t.value()),
            "board": float(self.spin_board.value()),
            "tape": float(self.spin_tape.value()),
        }


class Tool_MakeCornerGuard:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "corner_guard.png", "corner_guard.jpg", fallback="jig.png"),
            "MenuText": "角ガード・エッジカバー作成",
            "ToolTip": "テーブル角や壁の出隅を守る両面テープ溝付き保護カバーを生成します",
        }

    def _build(self, v, bar, lang):
        mode, arm, t, board, tape = v["mode"], v["arm"], v["t"], v["board"], v["tape"]
        if mode == 0:
            # 3方向テーブル角キャップ
            outer_h = board + t * 2.0
            outer = Part.makeBox(arm, arm, outer_h, FreeCAD.Vector(-t, -t, -t))
            inner = Part.makeBox(arm + 4.0, arm + 4.0, board + 0.2, FreeCAD.Vector(0.0, 0.0, 0.0))
            guard = _safe_cut_seq(outer, [inner])
            if tape > 0.1:
                t1 = Part.makeBox(arm * 0.72, 12.0, tape + 0.2, FreeCAD.Vector(6.0, 4.0, board - 0.1))
                t2 = Part.makeBox(12.0, arm * 0.72, tape + 0.2, FreeCAD.Vector(4.0, 6.0, -tape - 0.1))
                guard = _safe_cut_seq(guard, [t1, t2])
            # 斜め面取りコーナーカットで当たりを柔らかく
            ch = Part.makeBox(arm * 0.6, arm * 0.6, outer_h + 4.0, FreeCAD.Vector(-arm * 0.3, -arm * 0.3, -t - 2.0))
            ch.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 45.0)
            # 角から対角方向へ肉厚の6割だけ削る（残りは内側の角まで0.8倍の厚み）
            shift = t + (arm * 0.30 - t * 0.6) / math.sqrt(2.0)
            ch.translate(FreeCAD.Vector(-shift, -shift, 0.0))
            guard = _safe_cut_seq(guard, [ch])
            return [(_ground_z(guard), "CornerGuard_Table", (0.94, 0.88, 0.74))]
        else:
            # 壁出隅用L字エッジガード (Z=0..arm で縦または横印刷)
            w = board
            pts = [
                FreeCAD.Vector(-t, -t, 0.0),
                FreeCAD.Vector(w, -t, 0.0),
                FreeCAD.Vector(w, 0.0, 0.0),
                FreeCAD.Vector(0.0, 0.0, 0.0),
                FreeCAD.Vector(0.0, w, 0.0),
                FreeCAD.Vector(-t, w, 0.0),
                FreeCAD.Vector(-t, -t, 0.0),
            ]
            guard = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, arm))
            if tape > 0.1:
                g1 = Part.makeBox(w * 0.65, tape + 0.2, arm + 2.0, FreeCAD.Vector(w * 0.2, -tape - 0.1, -1.0))
                g2 = Part.makeBox(tape + 0.2, w * 0.65, arm + 2.0, FreeCAD.Vector(-tape - 0.1, w * 0.2, -1.0))
                guard = _safe_cut_seq(guard, [g1, g2])
            return [(_ground_z(guard), "EdgeGuard_Wall", (0.94, 0.92, 0.86))]

    def Activated(self):
        lang = get_language()
        dlg = CornerGuardDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeCornerGuard")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("角ガード・エッジカバー作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeCornerGuard error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('角ガード生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCornerGuard", Tool_MakeCornerGuard())

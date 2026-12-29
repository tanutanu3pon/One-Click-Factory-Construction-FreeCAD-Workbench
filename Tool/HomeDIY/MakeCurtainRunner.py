# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeCurtainRunner.py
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

class CurtainRunnerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CurtainRunnerDialog, self).__init__(parent)
        self.setWindowTitle("カーテンレール補修部品の設計")
        self.resize(420, 310)
        layout = QtWidgets.QFormLayout(self)
        self.combo_part = QtWidgets.QComboBox()
        self.combo_part.addItems([
            "ランナー駒 (滑車＋リング穴付き)",
            "レールエンドキャップ (外被せ型)",
            "レール連結ジョイント (内挿スプライス)",
        ])
        self.spin_rw = _make_spin(14.5, 8.0, 32.0, 0.5)
        self.spin_rh = _make_spin(18.0, 8.0, 36.0, 0.5)
        self.spin_slot = _make_spin(5.2, 2.5, 12.0, 0.2)
        self.spin_cnt = _make_int(4, 1, 10, " 個")
        layout.addRow("部品タイプ:", self.combo_part)
        layout.addRow("レール幅 (内寸/外寸基準):", self.spin_rw)
        layout.addRow("レール高さ:", self.spin_rh)
        layout.addRow("レール下スリット幅:", self.spin_slot)
        layout.addRow("出力個数:", self.spin_cnt)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "part": int(self.combo_part.currentIndex()),
            "rw": float(self.spin_rw.value()),
            "rh": float(self.spin_rh.value()),
            "slot": float(self.spin_slot.value()),
            "cnt": int(self.spin_cnt.value()),
        }


class Tool_MakeCurtainRunner:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "curtain_runner.png", "curtain_runner.jpg", fallback="jig.png"),
            "MenuText": "カーテンレール部品作成",
            "ToolTip": "破損しやすいカーテンレールのランナー駒・エンドキャップ・連結ジョイントを生成します",
        }

    def _build(self, v, bar, lang):
        pt, rw, rh, slot, cnt = v["part"], v["rw"], v["rh"], v["slot"], v["cnt"]
        if pt == 0:
            # ランナー駒（横倒し印刷でリング強度確保）
            t = max(3.6, slot - 0.8)
            wheel_w = max(8.0, rw - 1.6)
            wheel_r = min(wheel_w * 0.48, rh * 0.28)
            body = Part.makeBox(wheel_r * 2.0, rh * 0.72, t, FreeCAD.Vector(-wheel_r, -rh * 0.36, 0.0))
            head = Part.makeCylinder(wheel_r, wheel_w, FreeCAD.Vector(0.0, rh * 0.36, t * 0.5), FreeCAD.Vector(0.0, 0.0, 1.0))
            head.translate(FreeCAD.Vector(0.0, 0.0, -wheel_w * 0.5))
            ring = Part.makeCylinder(5.8, t, FreeCAD.Vector(0.0, -rh * 0.36 - 4.5, 0.0))
            ring = _safe_cut_seq(ring, [Part.makeCylinder(2.8, t + 2.0, FreeCAD.Vector(0.0, -rh * 0.36 - 4.5, -1.0))])
            one = _ground_z(_safe_fuse_seq(body, [head, ring]))
            nm = f"CurtainRunners_{cnt}pc"
        elif pt == 1:
            wall = 2.4
            depth = 16.0
            one = Part.makeBox(rw + wall * 2.0, rh + wall * 2.0, depth + wall, FreeCAD.Vector(-(rw * 0.5 + wall), -(rh * 0.5 + wall), 0.0))
            one = _safe_cut_seq(one, [Part.makeBox(rw + 0.25, rh + 0.25, depth + 2.0, FreeCAD.Vector(-(rw + 0.25) * 0.5, -(rh + 0.25) * 0.5, wall))])
            nm = f"CurtainEndCaps_{cnt}pc"
        else:
            # C型レール内挿スプライス
            jl = 46.0
            wall = 2.0
            w_in = rw - 0.3
            h_in = rh - 0.3
            one = Part.makeBox(w_in, h_in, jl, FreeCAD.Vector(-w_in * 0.5, -h_in * 0.5, 0.0))
            one = _safe_cut_seq(one, [
                Part.makeBox(w_in - wall * 2.0, h_in - wall * 2.0, jl + 2.0, FreeCAD.Vector(-(w_in - wall * 2.0) * 0.5, -(h_in - wall * 2.0) * 0.5, -1.0)),
                Part.makeBox(slot + 1.2, wall + 4.0, jl + 2.0, FreeCAD.Vector(-(slot + 1.2) * 0.5, -h_in * 0.5 - 2.0, -1.0)),
            ])
            nm = f"CurtainRailJoiners_{cnt}pc"

        bb = one.BoundBox
        parts = []
        cols = min(5, cnt)
        for i in range(cnt):
            cp = one.copy()
            cp.translate(FreeCAD.Vector((i % cols) * (bb.XLength + 8.0), (i // cols) * (bb.YLength + 8.0), 0.0))
            parts.append(cp)
        return [(Part.makeCompound(parts), nm, (0.92, 0.92, 0.90))]

    def Activated(self):
        lang = get_language()
        dlg = CurtainRunnerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeCurtainRunner")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("カーテンレール部品作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeCurtainRunner error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('カーテンレール部品生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCurtainRunner", Tool_MakeCurtainRunner())

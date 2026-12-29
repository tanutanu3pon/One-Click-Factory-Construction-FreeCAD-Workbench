# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeTileSpacer.py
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

class TileSpacerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(TileSpacerDialog, self).__init__(parent)
        self.setWindowTitle("タイルスペーサー・水平調整くさびの設計")
        self.resize(420, 300)
        layout = QtWidgets.QFormLayout(self)
        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems(["十字型タイルスペーサー (+)", "T字型タイルスペーサー (T)", "段差付き水平調整シムくさび"])
        self.spin_gap = _make_spin(3.0, 1.0, 10.0, 0.5)
        self.spin_arm = _make_spin(20.0, 10.0, 60.0, 2.0)
        self.spin_h = _make_spin(8.0, 3.0, 25.0, 1.0)
        self.spin_cnt = _make_int(6, 1, 16, " 個")
        layout.addRow("スペーサー種類:", self.combo_type)
        layout.addRow("目地幅 / くさび最大高:", self.spin_gap)
        layout.addRow("アーム全長 / くさび長:", self.spin_arm)
        layout.addRow("高さ / くさび幅:", self.spin_h)
        layout.addRow("まとめ出力個数:", self.spin_cnt)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "t_type": int(self.combo_type.currentIndex()),
            "gap": float(self.spin_gap.value()),
            "arm": float(self.spin_arm.value()),
            "h": float(self.spin_h.value()),
            "cnt": int(self.spin_cnt.value()),
        }


class Tool_MakeTileSpacer:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "tile_spacer.png", "tile_spacer.jpg", fallback="jig.png"),
            "MenuText": "タイルスペーサー・くさび作成",
            "ToolTip": "目地幅指定の十字・T字タイルスペーサーと家具水平調整用段差くさびを生成します",
        }

    def _build(self, v, bar, lang):
        tt, gap, arm, h, cnt = v["t_type"], v["gap"], v["arm"], v["h"], v["cnt"]
        if tt == 0:
            b1 = Part.makeBox(arm, gap, h, FreeCAD.Vector(-arm * 0.5, -gap * 0.5, 0.0))
            b2 = Part.makeBox(gap, arm, h, FreeCAD.Vector(-gap * 0.5, -arm * 0.5, 0.0))
            one = _safe_fuse_seq(b1, [b2])
            nm = f"TileSpacers_Cross_{cnt}pc"
        elif tt == 1:
            b1 = Part.makeBox(arm, gap, h, FreeCAD.Vector(-arm * 0.5, -gap * 0.5, 0.0))
            b2 = Part.makeBox(gap, arm * 0.5, h, FreeCAD.Vector(-gap * 0.5, 0.0, 0.0))
            one = _safe_fuse_seq(b1, [b2])
            nm = f"TileSpacers_T_{cnt}pc"
        else:
            max_h = max(3.0, gap)
            length = max(30.0, arm)
            width = max(12.0, h)
            pts = [
                FreeCAD.Vector(0.0, 0.0, 0.0),
                FreeCAD.Vector(length, 0.0, 0.0),
                FreeCAD.Vector(length, 0.0, max_h),
                FreeCAD.Vector(0.0, 0.0, 0.8),
                FreeCAD.Vector(0.0, 0.0, 0.0),
            ]
            one = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, width, 0.0))
            # 噛み合い段差切り込み
            cuts = []
            for i in range(1, 6):
                x0 = length * i / 6.0
                zh = 0.8 + (max_h - 0.8) * (i / 6.0)
                cuts.append(Part.makeBox(1.5, width + 2.0, 0.7, FreeCAD.Vector(x0 - 0.75, -1.0, zh - 0.4)))
            one = _safe_cut_seq(one, cuts)
            nm = f"LevelingWedges_{cnt}pc"

        bb = one.BoundBox
        cols = min(4, cnt)
        parts = []
        for i in range(cnt):
            cp = one.copy()
            cp.translate(FreeCAD.Vector((i % cols) * (bb.XLength + 6.0), (i // cols) * (bb.YLength + 6.0), 0.0))
            parts.append(cp)
        return [(Part.makeCompound(parts), nm, (0.94, 0.78, 0.22))]

    def Activated(self):
        lang = get_language()
        dlg = TileSpacerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeTileSpacer")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("タイルスペーサー・くさび作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeTileSpacer error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('タイルスペーサー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeTileSpacer", Tool_MakeTileSpacer())

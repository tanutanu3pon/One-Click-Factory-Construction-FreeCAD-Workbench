# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeGapCover.py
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

class GapCoverDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(GapCoverDialog, self).__init__(parent)
        self.setWindowTitle("隙間カバー・配線ブッシュ（グロメット）の設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_hole = _make_spin(50.0, 16.0, 120.0, 2.0)
        self.spin_board = _make_spin(20.0, 6.0, 50.0, 1.0)
        self.spin_flange = _make_spin(8.0, 3.0, 18.0, 0.5)
        self.spin_cable = _make_spin(18.0, 0.0, 90.0, 1.0)
        self.chk_split = QtWidgets.QCheckBox("配線を通したまま後入れできる2分割スリットにする")
        self.chk_split.setChecked(True)
        layout.addRow("天板・壁の穴径 (D):", self.spin_hole)
        layout.addRow("天板・壁の厚み:", self.spin_board)
        layout.addRow("化粧フランジ張り出し幅:", self.spin_flange)
        layout.addRow("ケーブル通し開口径 (0=全閉):", self.spin_cable)
        layout.addRow("", self.chk_split)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "hd": float(self.spin_hole.value()),
            "bt": float(self.spin_board.value()),
            "fw": float(self.spin_flange.value()),
            "cd": float(self.spin_cable.value()),
            "split": bool(self.chk_split.isChecked()),
        }


class Tool_MakeGapCover:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "gap_cover.png", "gap_cover.jpg", fallback="jig.png"),
            "MenuText": "隙間カバー・配線ブッシュ作成",
            "ToolTip": "デスク天板や壁の配線穴を綺麗に塞ぐ化粧グロメットを生成します",
        }

    def _build(self, v, bar, lang):
        r_hole = v["hd"] * 0.5 - 0.15
        r_flange = r_hole + v["fw"]
        wall = 2.6
        flange_t = 2.8
        depth = max(8.0, v["bt"] * 0.85)
        r_in = max(3.0, r_hole - wall)
        r_cable = min(r_in - 1.0, v["cd"] * 0.5) if v["cd"] > 0.5 else 0.0

        flange = Part.makeCylinder(r_flange, flange_t)
        sleeve = Part.makeCylinder(r_hole, depth, FreeCAD.Vector(0.0, 0.0, flange_t))
        # 抜け止め微細リブ
        rib = Part.makeCone(r_hole + 0.5, r_hole, 2.2, FreeCAD.Vector(0.0, 0.0, flange_t + depth * 0.45))
        grommet = _safe_fuse_seq(flange, [sleeve, rib])

        bore_main = Part.makeCylinder(r_in, depth + 2.0, FreeCAD.Vector(0.0, 0.0, flange_t))
        cutters = [bore_main]
        if r_cable > 0.5:
            cutters.append(Part.makeCylinder(r_cable, flange_t + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0)))
        grommet = _safe_cut_seq(grommet, cutters)

        if v["split"] and r_cable > 0.5:
            # ケーブル後入れ用2分割カット
            box_a = Part.makeBox(r_flange * 3.0, r_flange * 2.0, flange_t + depth + 4.0, FreeCAD.Vector(-r_flange * 1.5, 0.15, -1.0))
            box_b = Part.makeBox(r_flange * 3.0, r_flange * 2.0, flange_t + depth + 4.0, FreeCAD.Vector(-r_flange * 1.5, -r_flange * 2.0 - 0.15, -1.0))
            ha = grommet.common(box_a)
            hb = grommet.common(box_b)
            ha.translate(FreeCAD.Vector(0.0, 4.0, 0.0))
            hb.translate(FreeCAD.Vector(0.0, -4.0, 0.0))
            return [(_ground_z(ha), "GapGrommet_HalfA", (0.24, 0.26, 0.30)), (_ground_z(hb), "GapGrommet_HalfB", (0.32, 0.35, 0.40))]
        return [(_ground_z(grommet), f"GapGrommet_D{int(v['hd'])}", (0.24, 0.26, 0.30))]

    def Activated(self):
        lang = get_language()
        dlg = GapCoverDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeGapCover")
        begin_parts(doc)
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("隙間カバー・配線ブッシュ作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                bundle_parts(doc, "隙間カバー・配線ブッシュ")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeGapCover error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('配線ブッシュ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeGapCover", Tool_MakeGapCover())

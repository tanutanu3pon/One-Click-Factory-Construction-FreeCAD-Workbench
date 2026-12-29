# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeDrainStrainer.py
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

class DrainStrainerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(DrainStrainerDialog, self).__init__(parent)
        self.setWindowTitle("排水口ゴミ受けストレーナーの設計")
        self.resize(430, 320)
        layout = QtWidgets.QFormLayout(self)
        self.spin_flange = _make_spin(76.0, 36.0, 150.0, 2.0)
        self.spin_cup = _make_spin(56.0, 24.0, 120.0, 2.0)
        self.spin_depth = _make_spin(30.0, 12.0, 75.0, 2.0)
        self.spin_hole = _make_spin(4.0, 2.0, 8.0, 0.5)
        self.spin_wall = _make_spin(2.0, 1.4, 3.6, 0.2)
        self.chk_handle = QtWidgets.QCheckBox("中央に取り出し用つまみポストを付ける")
        self.chk_handle.setChecked(True)
        layout.addRow("上縁フランジ外径:", self.spin_flange)
        layout.addRow("カップ差し込み外径:", self.spin_cup)
        layout.addRow("カップ深さ:", self.spin_depth)
        layout.addRow("水抜きメッシュ穴径:", self.spin_hole)
        layout.addRow("肉厚:", self.spin_wall)
        layout.addRow("", self.chk_handle)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "fd": float(self.spin_flange.value()),
            "cd": float(self.spin_cup.value()),
            "depth": float(self.spin_depth.value()),
            "hd": float(self.spin_hole.value()),
            "wall": float(self.spin_wall.value()),
            "handle": bool(self.chk_handle.isChecked()),
        }


class Tool_MakeDrainStrainer:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "drain_strainer.png", "drain_strainer.jpg", fallback="jig.png"),
            "MenuText": "排水口ゴミ受け作成",
            "ToolTip": "洗面台・浴室の寸法にぴったり合わせられる水はけメッシュ付き排水口ゴミ受けを生成します",
        }

    def _build(self, v, bar, lang):
        rf = v["fd"] * 0.5
        rc = min(rf - 3.0, v["cd"] * 0.5)
        rc_bot = max(rc * 0.78, 8.0)
        d = v["depth"]
        w = v["wall"]
        hr = v["hd"] * 0.5

        # 底面を下にして Z=0 接地
        outer = Part.makeCone(rc_bot, rc, d)
        flange = Part.makeCylinder(rf, w, FreeCAD.Vector(0.0, 0.0, d - w))
        inner = Part.makeCone(max(4.0, rc_bot - w), max(5.0, rc - w), d + 1.0, FreeCAD.Vector(0.0, 0.0, w))
        cup = _safe_cut_seq(_safe_fuse_seq(outer, [flange]), [inner])

        cutters = []
        # 底面同心円穴
        ring_r = hr * 2.4 + 2.0
        while ring_r < rc_bot - w - hr - 1.5:
            n = max(6, int((2.0 * math.pi * ring_r) / (v["hd"] + 2.6)))
            for i in range(n):
                ang = 2.0 * math.pi * i / float(n)
                cutters.append(Part.makeCylinder(hr, w + 4.0, FreeCAD.Vector(ring_r * math.cos(ang), ring_r * math.sin(ang), -1.0)))
            ring_r += v["hd"] + 2.6

        # 側面水抜けスロット
        n_side = max(8, int((2.0 * math.pi * rc) / (v["hd"] + 4.2)))
        for i in range(n_side):
            ang_deg = 360.0 * i / float(n_side)
            sb = Part.makeBox(rc + 4.0, v["hd"] * 0.85, max(4.0, d - w * 4.0 - 4.0), FreeCAD.Vector(rc_bot * 0.5, -v["hd"] * 0.425, w + 3.0))
            sb.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), ang_deg)
            cutters.append(sb)
        cup = _safe_cut_seq(cup, cutters)

        if v["handle"]:
            post = Part.makeCylinder(3.2, d - 2.0, FreeCAD.Vector(0.0, 0.0, 0.0))
            cap = Part.makeCylinder(5.8, 3.0, FreeCAD.Vector(0.0, 0.0, d - 2.5))
            cup = _safe_fuse_seq(cup, [post, cap])
        else:
            cup = _safe_cut_seq(cup, [Part.makeCylinder(hr, w + 4.0, FreeCAD.Vector(0.0, 0.0, -1.0))])

        return [(_ground_z(cup), f"DrainStrainer_D{int(v['fd'])}", (0.76, 0.80, 0.84))]

    def Activated(self):
        lang = get_language()
        dlg = DrainStrainerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeDrainStrainer")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("排水口ゴミ受け作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeDrainStrainer error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('排水口ゴミ受け生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeDrainStrainer", Tool_MakeDrainStrainer())

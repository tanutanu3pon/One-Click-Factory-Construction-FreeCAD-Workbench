# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakeCabinetHandle.py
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

class CabinetHandleDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CabinetHandleDialog, self).__init__(parent)
        self.setWindowTitle("キャビネット取っ手・ツマミの設計")
        self.resize(430, 320)
        layout = QtWidgets.QFormLayout(self)
        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems(["アーチ型バーハンドル (2点ビス固定)", "丸ツマミノブ (1点M4ビス固定)", "引き戸用掘り込みフラット引き手"])
        self.spin_pitch = _make_spin(96.0, 32.0, 224.0, 8.0)
        self.spin_proj = _make_spin(28.0, 14.0, 50.0, 2.0)
        self.spin_w = _make_spin(16.0, 8.0, 40.0, 1.0)
        self.spin_d = _make_spin(32.0, 18.0, 60.0, 2.0)
        self.spin_screw = _make_spin(3.5, 2.5, 5.5, 0.5)
        layout.addRow("取っ手タイプ:", self.combo_style)
        layout.addRow("ビス穴ピッチ (バー/引き手):", self.spin_pitch)
        layout.addRow("突出高さ / 掘り込み深さ:", self.spin_proj)
        layout.addRow("グリップ幅 / 枠幅:", self.spin_w)
        layout.addRow("丸ツマミ外径:", self.spin_d)
        layout.addRow("下穴径 (M4下穴は3.5mm推奨):", self.spin_screw)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "style": int(self.combo_style.currentIndex()),
            "pitch": float(self.spin_pitch.value()),
            "proj": float(self.spin_proj.value()),
            "w": float(self.spin_w.value()),
            "d": float(self.spin_d.value()),
            "sd": float(self.spin_screw.value()),
        }


class Tool_MakeCabinetHandle:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "cabinet_handle.png", "cabinet_handle.jpg", fallback="jig.png"),
            "MenuText": "キャビネット取っ手作成",
            "ToolTip": "既存ビスピッチに合わせた引き出し用バーハンドル・丸ツマミ・掘り込み引き手を生成します",
        }

    def _build(self, v, bar, lang):
        st, pitch, proj, w, d, sd = v["style"], v["pitch"], v["proj"], v["w"], v["d"], v["sd"]
        if st == 0:
            # 横倒しZ=0..w でプリントして引っ張り強度を確保
            gt = max(8.0, min(14.0, proj * 0.42))
            leg_w = max(12.0, gt * 1.2)
            half_p = pitch * 0.5
            pts = [
                FreeCAD.Vector(-half_p - leg_w * 0.5, 0.0, 0.0),
                FreeCAD.Vector(-half_p + leg_w * 0.5, 0.0, 0.0),
                FreeCAD.Vector(-half_p + leg_w * 0.5, proj - gt, 0.0),
                FreeCAD.Vector(half_p - leg_w * 0.5, proj - gt, 0.0),
                FreeCAD.Vector(half_p - leg_w * 0.5, 0.0, 0.0),
                FreeCAD.Vector(half_p + leg_w * 0.5, 0.0, 0.0),
                FreeCAD.Vector(half_p + leg_w * 0.5, proj - gt * 0.4, 0.0),
                FreeCAD.Vector(half_p + leg_w * 0.15, proj, 0.0),
                FreeCAD.Vector(-half_p - leg_w * 0.15, proj, 0.0),
                FreeCAD.Vector(-half_p - leg_w * 0.5, proj - gt * 0.4, 0.0),
                FreeCAD.Vector(-half_p - leg_w * 0.5, 0.0, 0.0),
            ]
            handle = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, w))
            holes = [
                Part.makeCylinder(sd * 0.5, proj * 0.65, FreeCAD.Vector(-half_p, -1.0, w * 0.5), FreeCAD.Vector(0.0, 1.0, 0.0)),
                Part.makeCylinder(sd * 0.5, proj * 0.65, FreeCAD.Vector(half_p, -1.0, w * 0.5), FreeCAD.Vector(0.0, 1.0, 0.0)),
            ]
            return [(_ground_z(_safe_cut_seq(handle, holes)), f"CabinetHandle_{int(pitch)}", (0.20, 0.22, 0.26))]
        elif st == 1:
            r = d * 0.5
            r_stem = max(sd + 2.6, r * 0.42)
            pts = [
                FreeCAD.Vector(0.0, 0.0, 0.0),
                FreeCAD.Vector(r_stem, 0.0, 0.0),
                FreeCAD.Vector(r_stem * 0.90, 0.0, proj * 0.48),
                FreeCAD.Vector(r, 0.0, proj * 0.72),
                FreeCAD.Vector(r * 0.92, 0.0, proj),
                FreeCAD.Vector(0.0, 0.0, proj),
            ]
            knob = Part.Face(Part.makePolygon(pts + [pts[0]])).revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)
            knob = _safe_cut_seq(knob, [Part.makeCylinder(sd * 0.5, proj * 0.65, FreeCAD.Vector(0.0, 0.0, -1.0))])
            return [(_ground_z(knob), f"CabinetKnob_D{int(d)}", (0.20, 0.22, 0.26))]
        else:
            # 掘り込みフラット引き手
            flange_l = pitch + 24.0
            flange_w = max(w + 16.0, 32.0)
            depth = min(18.0, proj)
            flange = Part.makeBox(flange_l, flange_w, 2.8, FreeCAD.Vector(-flange_l * 0.5, -flange_w * 0.5, 0.0))
            cup = Part.makeBox(pitch - 12.0, w, depth, FreeCAD.Vector(-(pitch - 12.0) * 0.5, -w * 0.5, 0.0))
            in_cut = Part.makeBox(pitch - 16.8, w - 4.8, depth, FreeCAD.Vector(-(pitch - 16.8) * 0.5, -(w - 4.8) * 0.5, -1.0))
            pull = _safe_cut_seq(_safe_fuse_seq(flange, [cup]), [in_cut])
            holes = [
                Part.makeCylinder(sd * 0.5, 5.0, FreeCAD.Vector(-pitch * 0.5, 0.0, -1.0)),
                Part.makeCylinder(sd * 0.5, 5.0, FreeCAD.Vector(pitch * 0.5, 0.0, -1.0)),
            ]
            return [(_ground_z(_safe_cut_seq(pull, holes)), "Recessed_Pull", (0.22, 0.25, 0.30))]

    def Activated(self):
        lang = get_language()
        dlg = CabinetHandleDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakeCabinetHandle")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("キャビネット取っ手作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeCabinetHandle error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('キャビネット取っ手生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCabinetHandle", Tool_MakeCabinetHandle())

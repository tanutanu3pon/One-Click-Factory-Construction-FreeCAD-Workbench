# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeWristRest.py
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

class WristRestDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(WristRestDialog, self).__init__(parent)
        self.setWindowTitle("キーボード用リストレスト（分割アリ溝連結）の設計")
        self.resize(440, 320)
        layout = QtWidgets.QFormLayout(self)
        self.combo_size = QtWidgets.QComboBox()
        self.combo_size.addItems(["60% コンパクト (295 mm)", "65% (315 mm)", "TKL 80% (360 mm)", "フルサイズ (440 mm)", "カスタム幅"])
        self.spin_w = _make_spin(295.0, 120.0, 480.0, 5.0)
        self.spin_d = _make_spin(80.0, 50.0, 120.0, 2.0)
        self.spin_h_back = _make_spin(19.0, 10.0, 35.0, 1.0)
        self.spin_h_front = _make_spin(12.0, 5.0, 25.0, 1.0)
        self.chk_split = QtWidgets.QCheckBox("小型プリンタ用に左右2分割 (アリ溝ジョイント付き) にする")
        self.chk_split.setChecked(True)
        layout.addRow("キーボード幅プリセット:", self.combo_size)
        layout.addRow("リストレスト全幅 (W):", self.spin_w)
        layout.addRow("奥行き (D):", self.spin_d)
        layout.addRow("奥側高さ (キーボード側):", self.spin_h_back)
        layout.addRow("手前側高さ:", self.spin_h_front)
        layout.addRow("", self.chk_split)
        self.combo_size.currentIndexChanged.connect(self._on_preset)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def _on_preset(self, idx):
        ws = [295.0, 315.0, 360.0, 440.0, None]
        if ws[idx] is not None:
            self.spin_w.setValue(ws[idx])

    def get_values(self):
        return {
            "w": float(self.spin_w.value()),
            "d": float(self.spin_d.value()),
            "hb": float(self.spin_h_back.value()),
            "hf": float(self.spin_h_front.value()),
            "split": bool(self.chk_split.isChecked()),
        }


class Tool_MakeWristRest:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "wrist_rest.png", "wrist_rest.jpg", fallback="jig.png"),
            "MenuText": "キーボードリストレスト作成",
            "ToolTip": "60%〜フル幅対応・手首に優しい傾斜＆2分割アリ溝ジョイント付きのリストレストを生成します",
        }

    def _dovetail(self, x0, yc, h, expand=0.0):
        nw, hw, dp = 6.0 + expand, 9.5 + expand, 9.0 + expand
        pts = [
            FreeCAD.Vector(x0 - (0.2 if expand > 0 else 0.0), yc - nw, 0.0),
            FreeCAD.Vector(x0 + dp, yc - hw, 0.0),
            FreeCAD.Vector(x0 + dp, yc + hw, 0.0),
            FreeCAD.Vector(x0 - (0.2 if expand > 0 else 0.0), yc + nw, 0.0),
            FreeCAD.Vector(x0 - (0.2 if expand > 0 else 0.0), yc - nw, 0.0),
        ]
        return Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, h))

    def _build(self, v, bar, lang):
        W, D, hb, hf = v["w"], v["d"], v["hb"], min(v["hf"], v["hb"])
        pts = [
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(0.0, D, 0.0),
            FreeCAD.Vector(0.0, D, hb),
            FreeCAD.Vector(0.0, 0.0, hf),
            FreeCAD.Vector(0.0, 0.0, 0.0),
        ]
        rest = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(W, 0.0, 0.0))
        rest.translate(FreeCAD.Vector(-W * 0.5, -D * 0.5, 0.0))

        # 滑り止めゴム足凹み（4隅 φ10.5×1.0mm）
        feet = []
        for fx in (-W * 0.5 + 16.0, W * 0.5 - 16.0):
            for fy in (-D * 0.5 + 14.0, D * 0.5 - 14.0):
                feet.append(Part.makeCylinder(5.25, 1.2, FreeCAD.Vector(fx, fy, -0.2)))
        rest = _safe_cut_seq(rest, feet)

        if v["split"]:
            box_l = Part.makeBox(W * 0.6, D + 10.0, hb + 10.0, FreeCAD.Vector(-W * 0.6, -D * 0.5 - 5.0, -5.0))
            box_r = Part.makeBox(W * 0.6, D + 10.0, hb + 10.0, FreeCAD.Vector(0.0, -D * 0.5 - 5.0, -5.0))
            left = rest.common(box_l)
            right = rest.common(box_r)
            for yc in (-D * 0.24, D * 0.24):
                left = _safe_fuse_seq(left, [self._dovetail(0.0, yc, hf + (hb - hf) * ((yc - 9.5 + D * 0.5) / D) - 0.5, 0.0)])
                right = _safe_cut_seq(right, [self._dovetail(0.0, yc, hb + 4.0, 0.25)])
            left.translate(FreeCAD.Vector(-6.0, 0.0, 0.0))
            right.translate(FreeCAD.Vector(6.0, 0.0, 0.0))
            return [(_ground_z(left), "WristRest_Left", (0.28, 0.34, 0.42)), (_ground_z(right), "WristRest_Right", (0.34, 0.40, 0.48))]
        return [(_ground_z(rest), "WristRest_Full", (0.28, 0.34, 0.42))]

    def Activated(self):
        lang = get_language()
        dlg = WristRestDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeWristRest")
        begin_parts(doc)
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("キーボードリストレスト作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                bundle_parts(doc, "キーボードリストレスト")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeWristRest error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('リストレスト生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeWristRest", Tool_MakeWristRest())

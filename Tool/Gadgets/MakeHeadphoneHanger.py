# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeHeadphoneHanger.py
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

class HeadphoneHangerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(HeadphoneHangerDialog, self).__init__(parent)
        self.setWindowTitle("ヘッドホンハンガーの設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)
        self.combo_mount = QtWidgets.QComboBox()
        self.combo_mount.addItems(["デスク天板クランプ式 (押しねじ不要)", "壁面・側面貼付ビス穴式"])
        self.spin_desk = _make_spin(26.0, 10.0, 65.0, 1.0)
        self.spin_band = _make_spin(42.0, 22.0, 75.0, 2.0)
        self.spin_w = _make_spin(28.0, 16.0, 50.0, 2.0)
        self.spin_t = _make_spin(6.0, 3.5, 12.0, 0.5)
        layout.addRow("取付形式:", self.combo_mount)
        layout.addRow("デスク天板厚み:", self.spin_desk)
        layout.addRow("ヘッドバンド受け幅:", self.spin_band)
        layout.addRow("ハンガー幅 (Z方向):", self.spin_w)
        layout.addRow("フレーム肉厚:", self.spin_t)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "mount": int(self.combo_mount.currentIndex()),
            "desk": float(self.spin_desk.value()),
            "band": float(self.spin_band.value()),
            "w": float(self.spin_w.value()),
            "t": float(self.spin_t.value()),
        }


class Tool_MakeHeadphoneHanger:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "headphone_hanger.png", "headphone_hanger.jpg", fallback="jig.png"),
            "MenuText": "ヘッドホンハンガー作成",
            "ToolTip": "ヘッドバンドを傷めないR曲面クレードル付きヘッドホンハンガーを生成します",
        }

    def _build(self, v, bar, lang):
        m, desk, band, w, t = v["mount"], v["desk"], v["band"], v["w"], v["t"]
        # 側面をZ=0にして押し出し（サポート不要・耐荷重方向が最適）
        lip_h = 12.0
        drop = 28.0
        hook_pts = [
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(t, 0.0, 0.0),
            FreeCAD.Vector(t, -drop, 0.0),
            FreeCAD.Vector(t + band, -drop, 0.0),
            FreeCAD.Vector(t + band, -drop + lip_h, 0.0),
            FreeCAD.Vector(t + band + t, -drop + lip_h, 0.0),
            FreeCAD.Vector(t + band + t, -drop - t, 0.0),
            FreeCAD.Vector(0.0, -drop - t, 0.0),
            FreeCAD.Vector(0.0, 0.0, 0.0),
        ]
        hanger = Part.Face(Part.makePolygon(hook_pts)).extrude(FreeCAD.Vector(0.0, 0.0, w))

        # バンドを痛めないRクレードル丸みパッド
        r_pad = min(band * 0.48, 22.0)
        pad = Part.makeCylinder(r_pad, w, FreeCAD.Vector(t + band * 0.5, -drop, 0.0))
        clip_p = Part.makeBox(band, 9.0, w, FreeCAD.Vector(t, -drop, 0.0))
        hanger = _safe_fuse_seq(hanger, [pad.common(clip_p)])

        if m == 0:
            gap = desk + 0.2
            jaw_l = 36.0
            c_pts = [
                FreeCAD.Vector(0.0, 0.0, 0.0),
                FreeCAD.Vector(-jaw_l, 0.0, 0.0),
                FreeCAD.Vector(-jaw_l, t, 0.0),
                FreeCAD.Vector(-jaw_l + 6.0, t, 0.0),
                FreeCAD.Vector(0.0, t, 0.0),
                FreeCAD.Vector(0.0, gap + t, 0.0),
                FreeCAD.Vector(-jaw_l, gap + t, 0.0),
                FreeCAD.Vector(-jaw_l, gap + t * 2.0, 0.0),
                FreeCAD.Vector(t, gap + t * 2.0, 0.0),
                FreeCAD.Vector(t, 0.0, 0.0),
                FreeCAD.Vector(0.0, 0.0, 0.0),
            ]
            clamp = Part.Face(Part.makePolygon(c_pts)).extrude(FreeCAD.Vector(0.0, 0.0, w))
            hanger = _safe_fuse_seq(hanger, [clamp])
        else:
            back = Part.makeBox(t, 34.0, w, FreeCAD.Vector(0.0, 0.0, 0.0))
            hanger = _safe_fuse_seq(hanger, [back])
            hanger = _safe_cut_seq(hanger, [
                Part.makeCylinder(2.2, t + 4.0, FreeCAD.Vector(-2.0, 12.0, w * 0.5), FreeCAD.Vector(1.0, 0.0, 0.0)),
                Part.makeCylinder(2.2, t + 4.0, FreeCAD.Vector(-2.0, 26.0, w * 0.5), FreeCAD.Vector(1.0, 0.0, 0.0)),
            ])
        return [(_ground_z(hanger), "HeadphoneHanger", (0.20, 0.24, 0.30))]

    def Activated(self):
        lang = get_language()
        dlg = HeadphoneHangerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeHeadphoneHanger")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ヘッドホンハンガー作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeHeadphoneHanger error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ヘッドホンハンガー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeHeadphoneHanger", Tool_MakeHeadphoneHanger())

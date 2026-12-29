# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeBikeMount.py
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

class BikeMountDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BikeMountDialog, self).__init__(parent)
        self.setWindowTitle("自転車ハンドル用2分割ライトマウントの設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)
        self.combo_bar = QtWidgets.QComboBox()
        self.combo_bar.addItems(["22.2 mm (ママチャリ・クロス一般)", "25.4 mm (クラシック・折畳み)", "31.8 mm (ロード・MTBオーバーサイズ)"])
        self.combo_bar.setCurrentIndex(2)
        self.spin_light = _make_spin(26.0, 14.0, 40.0, 0.5)
        self.spin_w = _make_spin(20.0, 12.0, 36.0, 2.0)
        self.spin_bolt = _make_spin(4.2, 3.2, 5.5, 0.2)
        layout.addRow("ハンドルバー外径:", self.combo_bar)
        layout.addRow("装着ライト外径:", self.spin_light)
        layout.addRow("クランプ幅:", self.spin_w)
        layout.addRow("締付ボルト穴径 (M4=4.2):", self.spin_bolt)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        bars = [22.2, 25.4, 31.8]
        return {
            "bar_d": bars[self.combo_bar.currentIndex()],
            "light_d": float(self.spin_light.value()),
            "w": float(self.spin_w.value()),
            "bd": float(self.spin_bolt.value()),
        }


class Tool_MakeBikeMount:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "bike_mount.png", "bike_mount.jpg", fallback="jig.png"),
            "MenuText": "自転車ハンドルマウント作成",
            "ToolTip": "22.2/25.4/31.8mmハンドル対応のボルト締め2分割ライトホルダーを生成します",
        }

    def _build(self, v, bar, lang):
        rb_in = v["bar_d"] * 0.5
        rl_in = v["light_d"] * 0.5
        w, bd = v["w"], v["bd"]
        t = 4.6
        rb_out = rb_in + t
        rl_out = rl_in + t

        # 2分割の下側クランプ＆上側クランプ（ライト保持C字クレードル付き）
        ring = Part.makeCylinder(rb_out, w)
        ear_l = Part.makeBox(14.0, rb_out * 2.0 + 20.0, w, FreeCAD.Vector(-7.0, -(rb_out + 10.0), 0.0))
        ear_l = ear_l.common(Part.makeBox(14.0, rb_out * 2.0 + 22.0, w, FreeCAD.Vector(-7.0, -(rb_out + 11.0), 0.0)))
        bar_all = _safe_fuse_seq(ring, [ear_l])

        # ライト保持C字クランプ（+X方向）
        cx_l = rb_out + rl_out + 2.0
        bridge = Part.makeBox(cx_l - rb_in, t * 2.4, w, FreeCAD.Vector(rb_in, -t * 1.2, 0.0))
        l_ring = Part.makeCylinder(rl_out, w, FreeCAD.Vector(cx_l, 0.0, 0.0))
        l_bore = Part.makeCylinder(rl_in, w + 2.0, FreeCAD.Vector(cx_l, 0.0, -1.0))
        l_open = Part.makeBox(rl_out + 4.0, rl_in * 1.48, w + 2.0, FreeCAD.Vector(cx_l, -rl_in * 0.74, -1.0))
        mount = _safe_fuse_seq(bar_all, [bridge, l_ring])
        mount = _safe_cut_seq(mount, [
            Part.makeCylinder(rb_in, w + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0)),
            l_bore, l_open,
            Part.makeCylinder(bd * 0.5, 22.0, FreeCAD.Vector(-11.0, rb_out + 5.0, w * 0.5), FreeCAD.Vector(1.0, 0.0, 0.0)),
            Part.makeCylinder(bd * 0.5, 22.0, FreeCAD.Vector(-11.0, -(rb_out + 5.0), w * 0.5), FreeCAD.Vector(1.0, 0.0, 0.0)),
        ])

        box_a = Part.makeBox(200.0, 200.0, w + 4.0, FreeCAD.Vector(0.6, -100.0, -2.0))
        box_b = Part.makeBox(200.0, 200.0, w + 4.0, FreeCAD.Vector(-200.6, -100.0, -2.0))
        part_a = mount.common(box_a)
        part_b = mount.common(box_b)
        part_a.translate(FreeCAD.Vector(6.0, 0.0, 0.0))
        part_b.translate(FreeCAD.Vector(-6.0, 0.0, 0.0))
        return [
            (_ground_z(part_a), "BikeMount_LightSide", (0.20, 0.22, 0.26)),
            (_ground_z(part_b), "BikeMount_ClampCap", (0.28, 0.32, 0.38)),
        ]

    def Activated(self):
        lang = get_language()
        dlg = BikeMountDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeBikeMount")
        begin_parts(doc)
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("自転車ハンドルマウント作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                bundle_parts(doc, "自転車ハンドルマウント")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeBikeMount error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('自転車マウント生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeBikeMount", Tool_MakeBikeMount())

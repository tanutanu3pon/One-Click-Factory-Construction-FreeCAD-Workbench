# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeWebcamCover.py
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

class WebcamCoverDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(WebcamCoverDialog, self).__init__(parent)
        self.setWindowTitle("Webカメラ プライバシーカバーの設計")
        self.resize(420, 300)
        layout = QtWidgets.QFormLayout(self)
        self.spin_bezel = _make_spin(6.5, 3.0, 22.0, 0.5)
        self.spin_lens = _make_spin(6.0, 3.0, 14.0, 0.5)
        self.spin_w = _make_spin(32.0, 18.0, 60.0, 2.0)
        self.spin_h = _make_spin(14.0, 9.0, 28.0, 1.0)
        layout.addRow("モニターベゼル挟み厚:", self.spin_bezel)
        layout.addRow("カメラレンズ開口径:", self.spin_lens)
        layout.addRow("カバー全体幅:", self.spin_w)
        layout.addRow("カバー高さ:", self.spin_h)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "bz": float(self.spin_bezel.value()),
            "lens": float(self.spin_lens.value()),
            "w": float(self.spin_w.value()),
            "h": float(self.spin_h.value()),
        }


class Tool_MakeWebcamCover:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "webcam_cover.png", "webcam_cover.jpg", fallback="jig.png"),
            "MenuText": "Webカメラカバー作成",
            "ToolTip": "レンズ面を傷つけない非接触スライド式Webカメラプライバシーカバーを生成します",
        }

    def _build(self, v, bar, lang):
        bz, lens, W, H = v["bz"], v["lens"], v["w"], v["h"]
        t = 1.6
        clr = 0.25
        # 1. フレーム本体（モニターに引っ掛けるU字クリップ＋前面レンズ窓）
        front = Part.makeBox(W, t, H, FreeCAD.Vector(0.0, 0.0, 0.0))
        top_bridge = Part.makeBox(W, bz + t * 2.0, t, FreeCAD.Vector(0.0, 0.0, H))
        back = Part.makeBox(W, t, H * 0.65, FreeCAD.Vector(0.0, bz + t, H - H * 0.65 + t))
        # スライドシャッターをガイドする上下レール
        r_bot = Part.makeBox(W, 2.0, 2.2, FreeCAD.Vector(0.0, -2.0, 0.0))
        r_top = Part.makeBox(W, 2.0, 2.2, FreeCAD.Vector(0.0, -2.0, H - 2.2))
        # シャッターが前へ外れないように、レールの先に返しを付ける
        sh = H - 4.4 - clr * 2.0
        lip = min(1.2, sh * 0.12) + clr
        l_bot = Part.makeBox(W, 1.2, 2.2 + lip, FreeCAD.Vector(0.0, -3.2, 0.0))
        l_top = Part.makeBox(W, 1.2, 2.2 + lip, FreeCAD.Vector(0.0, -3.2, H - 2.2 - lip))
        frame = _safe_fuse_seq(front, [top_bridge, back, r_bot, r_top, l_bot, l_top])
        frame = _safe_cut_seq(frame, [Part.makeCylinder(lens * 0.5, t + 4.0, FreeCAD.Vector(W * 0.35, -2.0, H * 0.5), FreeCAD.Vector(0.0, 1.0, 0.0))])
        # プリントしやすいよう前面を下にしてZ=0配置
        frame.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), 90.0)

        # 2. スライド遮蔽ドアプレート（つまみ付き）
        sw = W * 0.54
        slider = Part.makeBox(sw, sh, 1.4, FreeCAD.Vector(0.0, H + 12.0, 0.0))
        knob = Part.makeBox(3.6, sh * 0.72, 2.6, FreeCAD.Vector(sw - 6.0, H + 12.0 + sh * 0.14, 1.4))
        slider = _safe_fuse_seq(slider, [knob])

        return [
            (_ground_z(frame), "WebcamCover_Frame", (0.20, 0.22, 0.26)),
            (_ground_z(slider), "WebcamCover_Slider", (0.90, 0.34, 0.20)),
        ]

    def Activated(self):
        lang = get_language()
        dlg = WebcamCoverDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeWebcamCover")
        begin_parts(doc)
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("Webカメラカバー作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                bundle_parts(doc, "Webカメラカバー")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeWebcamCover error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('Webカメラカバー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeWebcamCover", Tool_MakeWebcamCover())

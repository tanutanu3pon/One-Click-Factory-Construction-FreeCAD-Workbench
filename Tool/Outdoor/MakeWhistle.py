# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeWhistle.py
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

class WhistleDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(WhistleDialog, self).__init__(parent)
        self.setWindowTitle("防災ピーレスホイッスル（一体プリント笛）の設計")
        self.resize(420, 290)
        layout = QtWidgets.QFormLayout(self)
        self.spin_len = _make_spin(56.0, 38.0, 90.0, 2.0)
        self.spin_w = _make_spin(22.0, 14.0, 34.0, 1.0)
        self.spin_h = _make_spin(9.0, 6.0, 16.0, 0.5)
        self.chk_dual = QtWidgets.QCheckBox("高音・中音の2気室デュアルトーン仕様にする")
        self.chk_dual.setChecked(True)
        layout.addRow("ホイッスル全長:", self.spin_len)
        layout.addRow("横幅:", self.spin_w)
        layout.addRow("厚み (高さ):", self.spin_h)
        layout.addRow("", self.chk_dual)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "l": float(self.spin_len.value()),
            "w": float(self.spin_w.value()),
            "h": float(self.spin_h.value()),
            "dual": bool(self.chk_dual.isChecked()),
        }


class Tool_MakeWhistle:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "whistle.png", "whistle.jpg", fallback="jig.png"),
            "MenuText": "防災ホイッスル作成",
            "ToolTip": "サポート不要で一体プリントできる玉なし（ピーレス）高音量防災ホイッスルを生成します",
        }

    def _build(self, v, bar, lang):
        L, W, H, dual = v["l"], v["w"], v["h"], v["dual"]
        wall = 1.6
        body = Part.makeBox(L, W, H, FreeCAD.Vector(0.0, -W * 0.5, 0.0))
        # 先端ストラップ丸耳
        ear = Part.makeCylinder(W * 0.34, H, FreeCAD.Vector(L, 0.0, 0.0))
        body = _safe_fuse_seq(body, [ear])

        cutters = [Part.makeCylinder(2.6, H + 4.0, FreeCAD.Vector(L + W * 0.08, 0.0, -2.0))]
        # 吹き口から細い息の通り道を通し、窓の向こうの薄い刃に当てて鳴らす
        x_win = L * 0.36
        win = 4.0
        jet = 1.3                                       # 息の通り道の高さ
        z_jet = H - wall - jet
        z_edge = H - wall - jet * 0.5 - 0.2             # 刃先は、息の流れの真ん中
        lip = 0.4                                       # 印刷で消えない刃先の厚み
        ramp = (H - z_edge - lip) / math.tan(math.radians(25.0))
        x_edge = x_win + win

        def _voice(y0, cw, end):
            """1つの音の部屋。end は部屋の奥の x"""
            blade = Part.Face(Part.makePolygon([
                FreeCAD.Vector(x_edge, y0, z_edge + lip), FreeCAD.Vector(x_edge + ramp, y0, H),
                FreeCAD.Vector(x_edge + ramp, y0, H + 1.0), FreeCAD.Vector(x_edge, y0, H + 1.0),
                FreeCAD.Vector(x_edge, y0, z_edge + lip),
            ])).extrude(FreeCAD.Vector(0.0, cw, 0.0))
            return [
                Part.makeBox(x_win + 1.5, cw, jet, FreeCAD.Vector(-1.0, y0, z_jet)),
                Part.makeBox(end - x_win, cw, z_edge - wall, FreeCAD.Vector(x_win, y0, wall)),
                Part.makeBox(win, cw, H, FreeCAD.Vector(x_win, y0, z_edge - 0.5)),
                blade,
            ]

        if dual:
            cw = (W - wall * 3.0) * 0.5
            # 左室(長め:低い音) / 右室(短め:高い音)
            cutters.extend(_voice(wall * 0.5, cw, L * 0.90))
            cutters.extend(_voice(-wall * 0.5 - cw, cw, L * 0.80))
        else:
            cw = W - wall * 2.0
            cutters.extend(_voice(-cw * 0.5, cw, L * 0.88))

        whistle = _safe_cut_seq(body, cutters)
        return [(_ground_z(whistle), "Emergency_Whistle", (0.96, 0.42, 0.10))]

    def Activated(self):
        lang = get_language()
        dlg = WhistleDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeWhistle")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("防災ホイッスル作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeWhistle error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('防災ホイッスル生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeWhistle", Tool_MakeWhistle())

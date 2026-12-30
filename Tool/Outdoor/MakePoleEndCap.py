# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakePoleEndCap.py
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

class PoleEndCapDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(PoleEndCapDialog, self).__init__(parent)
        self.setWindowTitle("テント・タープ ポールエンドキャップの設計")
        self.resize(420, 300)
        layout = QtWidgets.QFormLayout(self)
        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems(["先端ピン用 被せキャップ (ハトメ保護・雨漏り防止)", "接地側ゴム足保護キャップ (フラット大径)"])
        self.spin_d = _make_spin(6.5, 4.0, 38.0, 0.5)
        self.spin_h = _make_spin(22.0, 12.0, 45.0, 1.0)
        self.spin_od = _make_spin(22.0, 12.0, 52.0, 1.0)
        self.spin_cnt = _make_int(2, 1, 8, " 個")
        layout.addRow("キャップ用途:", self.combo_mode)
        layout.addRow("差込対象径 (ピン径/ポール径):", self.spin_d)
        layout.addRow("差込深さ:", self.spin_h)
        layout.addRow("キャップ外径:", self.spin_od)
        layout.addRow("まとめ出力個数:", self.spin_cnt)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "mode": int(self.combo_mode.currentIndex()),
            "d": float(self.spin_d.value()),
            "h": float(self.spin_h.value()),
            "od": float(self.spin_od.value()),
            "cnt": int(self.spin_cnt.value()),
        }


class Tool_MakePoleEndCap:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "pole_end_cap.png", "pole_end_cap.jpg", fallback="jig.png"),
            "MenuText": "ポールエンドキャップ作成",
            "ToolTip": "タープ先端のピン保護・雷対策や接地側の保護に使えるエンドキャップを生成します",
        }

    def _build(self, v, bar, lang):
        r_in = v["d"] * 0.5 + 0.15
        r_out = max(r_in + 3.2, v["od"] * 0.5)
        h = v["h"]
        if v["mode"] == 0:
            # ドーム頭をZ=0に逆さ印刷してサポート不要にする
            dome = Part.makeSphere(r_out, FreeCAD.Vector(0.0, 0.0, r_out * 0.75))
            body = Part.makeCylinder(r_out, h, FreeCAD.Vector(0.0, 0.0, r_out * 0.5))
            one = _safe_fuse_seq(body, [dome])
            one = _safe_cut_seq(one, [
                Part.makeBox(r_out * 4.0, r_out * 4.0, r_out * 2.0, FreeCAD.Vector(-r_out * 2.0, -r_out * 2.0, -r_out * 2.0 + 0.8)),
                Part.makeCylinder(r_in, h + 1.0, FreeCAD.Vector(0.0, 0.0, r_out * 0.5)),
                # 太くて浅いとき、丸みが差し込み口をふさがないように切り落とす
                Part.makeBox(r_out * 4.0, r_out * 4.0, r_out * 2.0, FreeCAD.Vector(-r_out * 2.0, -r_out * 2.0, r_out * 0.5 + h)),
            ])
        else:
            base = Part.makeCylinder(r_out + 4.0, 5.0)
            sleeve = Part.makeCone(r_out + 4.0, r_in + 3.0, h + 2.0, FreeCAD.Vector(0.0, 0.0, 4.0))
            one = _safe_cut_seq(_safe_fuse_seq(base, [sleeve]), [Part.makeCylinder(r_in, h + 4.0, FreeCAD.Vector(0.0, 0.0, 5.0))])

        one = _ground_z(one)
        bb = one.BoundBox
        parts = []
        cols = min(4, v["cnt"])
        for i in range(v["cnt"]):
            cp = one.copy()
            cp.translate(FreeCAD.Vector((i % cols) * (bb.XLength + 8.0), (i // cols) * (bb.YLength + 8.0), 0.0))
            parts.append(cp)
        return [(Part.makeCompound(parts), f"PoleEndCaps_{v['cnt']}pc", (0.86, 0.30, 0.16))]

    def Activated(self):
        lang = get_language()
        dlg = PoleEndCapDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakePoleEndCap")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ポールエンドキャップ作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakePoleEndCap error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ポールエンドキャップ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakePoleEndCap", Tool_MakePoleEndCap())

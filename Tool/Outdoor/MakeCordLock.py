# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeCordLock.py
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

class CordLockDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CordLockDialog, self).__init__(parent)
        self.setWindowTitle("一体バネ式コードストッパーの設計")
        self.resize(420, 290)
        layout = QtWidgets.QFormLayout(self)
        self.spin_cord = _make_spin(4.0, 2.0, 7.0, 0.5)
        self.spin_h = _make_spin(22.0, 15.0, 34.0, 1.0)
        self.spin_w = _make_spin(14.0, 9.0, 24.0, 1.0)
        self.spin_cnt = _make_int(4, 1, 10, " 個")
        layout.addRow("対応コード径 (φ):", self.spin_cord)
        layout.addRow("本体長さ:", self.spin_h)
        layout.addRow("厚み (Z高さ):", self.spin_w)
        layout.addRow("まとめ出力個数:", self.spin_cnt)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "cd": float(self.spin_cord.value()),
            "h": float(self.spin_h.value()),
            "w": float(self.spin_w.value()),
            "cnt": int(self.spin_cnt.value()),
        }


class Tool_MakeCordLock:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "cord_lock.png", "cord_lock.jpg", fallback="jig.png"),
            "MenuText": "コードストッパー作成",
            "ToolTip": "金属バネ不要・コンプライアント一体プリントで使える収納袋・ザック用コードロックを生成します",
        }

    def _build(self, v, bar, lang):
        cd, L, T, cnt = v["cd"], v["h"], v["w"], v["cnt"]
        hr = (cd + 0.8) * 0.5
        W = max(18.0, cd * 3.8)
        # 外殻楕円ブロック＋内部U字板バネ切込み（一体プリントインプレース）
        body = Part.makeBox(L, W, T, FreeCAD.Vector(-L * 0.5, -W * 0.5, 0.0))
        sp_in = Part.makeBox(L * 0.62, W - 5.2, T + 2.0, FreeCAD.Vector(-L * 0.5 + 3.0, -(W - 5.2) * 0.5, -1.0))
        # U字スリットで上側プッシュバーを浮かせてバネ化する
        outer = _safe_cut_seq(body, [sp_in])
        # 中央を押し下げてコード穴を揃えるスリット付きプランジャー一体構成
        bar_l = Part.makeBox(L * 0.56, 3.0, T, FreeCAD.Vector(-L * 0.5 + 4.5, -1.5, 0.0))
        top_btn = Part.makeBox(10.0, 5.0, T, FreeCAD.Vector(-5.0, W * 0.5 - 5.0, 0.0))
        lock = _safe_fuse_seq(outer, [bar_l])
        lock = _safe_cut_seq(lock, [
            # 側面を貫通する紐通し穴
            Part.makeCylinder(hr, W + 4.0, FreeCAD.Vector(0.0, -W * 0.5 - 2.0, T * 0.5), FreeCAD.Vector(0.0, 1.0, 0.0)),
            # 上壁左右の板バネ解放スリット
            Part.makeBox(1.8, 4.5, T + 2.0, FreeCAD.Vector(-L * 0.25, W * 0.5 - 4.0, -1.0)),
            Part.makeBox(1.8, 4.5, T + 2.0, FreeCAD.Vector(L * 0.25 - 1.8, W * 0.5 - 4.0, -1.0)),
        ])
        lock = _safe_fuse_seq(lock, [top_btn])
        one = _ground_z(lock)
        bb = one.BoundBox
        parts = []
        cols = min(4, cnt)
        for i in range(cnt):
            cp = one.copy()
            cp.translate(FreeCAD.Vector((i % cols) * (bb.XLength + 7.0), (i // cols) * (bb.YLength + 7.0), 0.0))
            parts.append(cp)
        return [(Part.makeCompound(parts), f"CordLocks_{cnt}pc", (0.20, 0.22, 0.26))]

    def Activated(self):
        lang = get_language()
        dlg = CordLockDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeCordLock")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("コードストッパー作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeCordLock error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('コードストッパー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCordLock", Tool_MakeCordLock())

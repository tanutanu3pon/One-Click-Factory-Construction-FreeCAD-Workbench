# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeBungeeHook.py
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


class BungeeHookDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BungeeHookDialog, self).__init__(parent)
        self.setWindowTitle("荷紐・ショックコードフックの設計")
        self.resize(420, 290)
        layout = QtWidgets.QFormLayout(self)
        self.spin_cord = _make_spin(6.0, 3.0, 12.0, 0.5)
        self.spin_gap = _make_spin(14.0, 8.0, 28.0, 1.0)
        self.spin_t = _make_spin(7.5, 4.5, 14.0, 0.5)
        self.spin_cnt = _make_int(2, 1, 8, " 個")
        layout.addRow("ショックコード外径 (φ):", self.spin_cord)
        layout.addRow("フック内径（引っ掛け幅）:", self.spin_gap)
        layout.addRow("厚み (Z高さ):", self.spin_t)
        layout.addRow("まとめ出力個数:", self.spin_cnt)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "cd": float(self.spin_cord.value()),
            "gap": float(self.spin_gap.value()),
            "t": float(self.spin_t.value()),
            "cnt": int(self.spin_cnt.value()),
        }


class Tool_MakeBungeeHook:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "bungee_hook.png", "bungee_hook.jpg", fallback="jig.png"),
            "MenuText": "荷紐・ショックコードフック作成",
            "ToolTip": "自転車荷台や車内ラック用のショックコード（バンジーロープ）端フックを生成します",
        }

    def _build_jhook_solid(self, cx_h, cy_h, r_in, w, T, tip_deg=52.0):
        """先端丸め一体型のJフック断面ワイヤーを厳密生成して押し出す"""
        r_out = r_in + w
        r_mid = r_in + w * 0.5
        r_tip = w * 0.5

        a_start = math.pi
        a_end = 2.0 * math.pi + math.radians(tip_deg)
        a_mid = 0.5 * (a_start + a_end)
        a_tip_rad = math.radians(tip_deg)
        a_tip_mid = a_tip_rad + math.pi * 0.5

        # 外周円弧（左端180° → 下側 → 先端）
        p_out_s = FreeCAD.Vector(cx_h - r_out, cy_h, 0.0)
        p_out_m = FreeCAD.Vector(cx_h + r_out * math.cos(a_mid), cy_h + r_out * math.sin(a_mid), 0.0)
        p_out_e = FreeCAD.Vector(cx_h + r_out * math.cos(a_tip_rad), cy_h + r_out * math.sin(a_tip_rad), 0.0)

        # 先端の接線丸め半円（フック肉厚に完全一致）
        tx = cx_h + r_mid * math.cos(a_tip_rad)
        ty = cy_h + r_mid * math.sin(a_tip_rad)
        p_tip_m = FreeCAD.Vector(tx + r_tip * math.cos(a_tip_mid), ty + r_tip * math.sin(a_tip_mid), 0.0)
        p_in_e = FreeCAD.Vector(cx_h + r_in * math.cos(a_tip_rad), cy_h + r_in * math.sin(a_tip_rad), 0.0)

        # 内周円弧（先端 → 下側 → 左端180°）
        p_in_m = FreeCAD.Vector(cx_h + r_in * math.cos(a_mid), cy_h + r_in * math.sin(a_mid), 0.0)
        p_in_s = FreeCAD.Vector(cx_h - r_in, cy_h, 0.0)

        edges = [
            Part.Arc(p_out_s, p_out_m, p_out_e).toShape(),
            Part.Arc(p_out_e, p_tip_m, p_in_e).toShape(),
            Part.Arc(p_in_e, p_in_m, p_in_s).toShape(),
            Part.makeLine(p_in_s, p_out_s),
        ]
        wire = Part.Wire(edges)
        return Part.Face(wire).extrude(FreeCAD.Vector(0.0, 0.0, T))

    def _build(self, v, bar, lang):
        cd, gap, T, cnt = v["cd"], v["gap"], v["t"], v["cnt"]
        hr = (cd + 0.8) * 0.5
        collar_r = hr + 4.2
        r_in = gap * 0.5
        w = max(5.2, cd * 0.90)
        stem_len = max(18.0, collar_r + 7.5)
        cx_h = stem_len + r_in
        stem_half_h = w * 0.65
        cy_h = min(r_in * 0.45, stem_half_h)

        bar.update(35, translate_text("フック本体とコード穴カラーを成形中...", lang))
        # 1. コード結び目収容カラー
        collar = Part.makeCylinder(collar_r, T, FreeCAD.Vector(0.0, 0.0, 0.0))
        # 2. 首軸（フック内周へ飛び出さず壁肉厚内で確実に結合）
        stem_x_end = cx_h - r_in - w * 0.25
        stem = Part.makeBox(
            stem_x_end,
            cy_h + stem_half_h,
            T,
            FreeCAD.Vector(0.0, -stem_half_h, 0.0),
        )
        # 3. 先端丸め一体型Jフック（余分な円柱なしの1ソリッド）
        j_hook = self._build_jhook_solid(cx_h, cy_h, r_in, w, T, tip_deg=52.0)

        one = _safe_fuse_seq(collar, [stem, j_hook])

        bar.update(70, translate_text("コード通し穴と結び目座ぐりを加工中...", lang))
        cb_r = min(collar_r - 1.5, hr * 1.45)
        cb_d = min(T * 0.35, 2.2)
        one = _safe_cut_seq(one, [
            Part.makeCylinder(hr, T + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0)),
            Part.makeCylinder(cb_r, cb_d + 0.5, FreeCAD.Vector(0.0, 0.0, T - cb_d)),
        ])
        one = _ground_z(one)

        bb = one.BoundBox
        parts = []
        cols = min(4, cnt)
        for i in range(cnt):
            cp = one.copy()
            cp.translate(FreeCAD.Vector((i % cols) * (bb.XLength + 8.0), (i // cols) * (bb.YLength + 8.0), 0.0))
            parts.append(cp)
        return [(Part.makeCompound(parts), f"BungeeHooks_{cnt}pc", (0.20, 0.24, 0.28))]

    def Activated(self):
        lang = get_language()
        dlg = BungeeHookDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeBungeeHook")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("荷紐・ショックコードフック作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeBungeeHook error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ショックコードフック生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeBungeeHook", Tool_MakeBungeeHook())
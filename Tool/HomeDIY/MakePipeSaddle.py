# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HomeDIY/MakePipeSaddle.py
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


class PipeSaddleDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(PipeSaddleDialog, self).__init__(parent)
        self.setWindowTitle("パイプ・ホースサドル金具の設計")
        self.resize(420, 310)
        layout = QtWidgets.QFormLayout(self)
        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems(["両羽サドル (ビス2本留め)", "片羽P型サドル (ビス1本留め・狭所用)"])
        self.spin_pd = _make_spin(22.0, 5.0, 100.0, 0.5)
        self.spin_w = _make_spin(16.0, 8.0, 45.0, 1.0)
        self.spin_t = _make_spin(3.2, 1.8, 8.0, 0.2)
        self.spin_hole = _make_spin(4.2, 2.5, 9.0, 0.5)
        self.spin_off = _make_spin(0.0, 0.0, 20.0, 1.0)
        layout.addRow("サドル形式:", self.combo_mode)
        layout.addRow("パイプ外径 (D):", self.spin_pd)
        layout.addRow("バンド幅 (W):", self.spin_w)
        layout.addRow("バンド肉厚 (T):", self.spin_t)
        layout.addRow("ビス穴径:", self.spin_hole)
        layout.addRow("壁面からの浮かせオフセット:", self.spin_off)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "mode": int(self.combo_mode.currentIndex()),
            "pd": float(self.spin_pd.value()),
            "w": float(self.spin_w.value()),
            "t": float(self.spin_t.value()),
            "hd": float(self.spin_hole.value()),
            "off": float(self.spin_off.value()),
        }


class Tool_MakePipeSaddle:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "pipe_saddle.png", "pipe_saddle.jpg", fallback="jig.png"),
            "MenuText": "パイプ・ホースサドル作成",
            "ToolTip": "配管やホースを壁に固定する片羽／両羽サドルクリップを生成します",
        }

    def _add_line(self, edges, p_start, p_end):
        dx = p_end.x - p_start.x
        dy = p_end.y - p_start.y
        dz = p_end.z - p_start.z
        if math.sqrt(dx * dx + dy * dy + dz * dz) > 1e-5:
            edges.append(Part.makeLine(p_start, p_end))

    def _build_profile_face(self, mode, r_in, r_out, cy, ear_t, ear_l):
        """壁面 y=0 基準・中心 (0, cy) で厳密に左右対称なΩ型／P型の閉断面を生成"""
        edges = []

        # 外側アーチ（中心 (0, cy), 半径 r_out）と羽根上面の接続点を厳密計算
        if ear_t <= cy:
            p_er_j = FreeCAD.Vector(r_out, ear_t, 0.0)
            p_arc_out_s = FreeCAD.Vector(r_out, cy, 0.0)
            p_arc_out_e = FreeCAD.Vector(-r_out, cy, 0.0)
            p_el_j = FreeCAD.Vector(-r_out, ear_t, 0.0)
        else:
            sin_val = min(0.95, (ear_t - cy) / r_out)
            theta_start = math.asin(sin_val)
            xr_j = r_out * math.cos(theta_start)
            p_er_j = FreeCAD.Vector(xr_j, ear_t, 0.0)
            p_arc_out_s = p_er_j
            if mode == 0:
                p_arc_out_e = FreeCAD.Vector(-xr_j, ear_t, 0.0)
                p_el_j = p_arc_out_e
            else:
                p_arc_out_e = FreeCAD.Vector(-r_out, cy, 0.0)
                p_el_j = p_arc_out_e

        # 1. 右脚底面 → 右羽根外端 → 右羽根上面 → 外側アーチ開始点
        p_ir_bot = FreeCAD.Vector(r_in, 0.0, 0.0)
        p_er_bot = FreeCAD.Vector(r_out + ear_l, 0.0, 0.0)
        p_er_top = FreeCAD.Vector(r_out + ear_l, ear_t, 0.0)

        self._add_line(edges, p_ir_bot, p_er_bot)
        self._add_line(edges, p_er_bot, p_er_top)
        self._add_line(edges, p_er_top, p_er_j)
        self._add_line(edges, p_er_j, p_arc_out_s)

        # 2. 外側アーチ（中心 (0, cy), 半径 r_out の厳密円弧）
        p_arc_out_m = FreeCAD.Vector(0.0, cy + r_out, 0.0)
        edges.append(Part.Arc(p_arc_out_s, p_arc_out_m, p_arc_out_e).toShape())

        # 3. 左側外周（両羽サドル／片羽P型サドル）
        p_il_bot = FreeCAD.Vector(-r_in, 0.0, 0.0)
        if mode == 0:
            p_el_top = FreeCAD.Vector(-r_out - ear_l, ear_t, 0.0)
            p_el_bot = FreeCAD.Vector(-r_out - ear_l, 0.0, 0.0)
            self._add_line(edges, p_arc_out_e, p_el_j)
            self._add_line(edges, p_el_j, p_el_top)
            self._add_line(edges, p_el_top, p_el_bot)
            self._add_line(edges, p_el_bot, p_il_bot)
        else:
            p_sl_bot = FreeCAD.Vector(-r_out, 0.0, 0.0)
            self._add_line(edges, p_arc_out_e, p_sl_bot)
            self._add_line(edges, p_sl_bot, p_il_bot)

        # 4. 内側U字パイプ保持部（中心 (0, cy), 半径 r_in の厳密円弧）
        p_il_top = FreeCAD.Vector(-r_in, cy, 0.0)
        p_in_mid = FreeCAD.Vector(0.0, cy + r_in, 0.0)
        p_ir_top = FreeCAD.Vector(r_in, cy, 0.0)

        self._add_line(edges, p_il_bot, p_il_top)
        edges.append(Part.Arc(p_il_top, p_in_mid, p_ir_top).toShape())
        self._add_line(edges, p_ir_top, p_ir_bot)

        wire = Part.Wire(edges)
        return Part.Face(wire)

    def _build(self, v, bar, lang):
        mode = v["mode"]
        r_in = v["pd"] * 0.5 + 0.1
        t = v["t"]
        hd = v["hd"]
        w = max(v["w"], hd + 2.0)
        off = max(0.0, v["off"])

        r_out = r_in + t
        cy = r_in + off
        ear_l = max(13.0, hd * 2.8)
        ear_t = min(t * (1.4 if mode == 0 else 1.5), cy + r_out * 0.72)

        bar.update(35, translate_text("サドル断面プロファイルを成形中...", lang))
        profile_face = self._build_profile_face(mode, r_in, r_out, cy, ear_t, ear_l)
        saddle = profile_face.extrude(FreeCAD.Vector(0.0, 0.0, w))

        bar.update(70, translate_text("取付ビス穴を加工中...", lang))
        hx_abs = r_out + ear_l * 0.5
        holes = [
            Part.makeCylinder(
                hd * 0.5,
                ear_t + 2.0,
                FreeCAD.Vector(hx_abs, -1.0, w * 0.5),
                FreeCAD.Vector(0.0, 1.0, 0.0),
            )
        ]
        if mode == 0:
            holes.append(
                Part.makeCylinder(
                    hd * 0.5,
                    ear_t + 2.0,
                    FreeCAD.Vector(-hx_abs, -1.0, w * 0.5),
                    FreeCAD.Vector(0.0, 1.0, 0.0),
                )
            )

        saddle = _safe_cut_seq(saddle, holes)
        suffix = "Double" if mode == 0 else "Single"
        return [(_ground_z(saddle), f"PipeSaddle_{suffix}_D{int(v['pd'])}", (0.72, 0.74, 0.78))]

    def Activated(self):
        lang = get_language()
        dlg = PipeSaddleDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HomeDIYDesign")
        doc.openTransaction("Ring_MakePipeSaddle")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("パイプ・ホースサドル作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakePipeSaddle error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('パイプサドル生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakePipeSaddle", Tool_MakePipeSaddle())
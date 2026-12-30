# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeTray.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class TrayDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(TrayDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Serving Tray Generator" if is_en else "お盆・サービングトレイ作成")
        self.resize(400, 350)

        layout = QtWidgets.QFormLayout(self)

        self.combo_shape = QtWidgets.QComboBox()
        self.combo_shape.addItems([
            "角丸長方形 (カフェ・標準トレイ)",
            "楕円 (オーバルトレイ)",
            "八角形 (和風お盆)"
        ])

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(80.0, 500.0)
        self.spin_w.setSingleStep(10.0)
        self.spin_w.setValue(260.0)
        self.spin_w.setSuffix(" mm")

        self.spin_d = QtWidgets.QDoubleSpinBox()
        self.spin_d.setRange(60.0, 400.0)
        self.spin_d.setSingleStep(10.0)
        self.spin_d.setValue(180.0)
        self.spin_d.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(10.0, 65.0)
        self.spin_h.setSingleStep(2.0)
        self.spin_h.setValue(24.0)
        self.spin_h.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(2.0, 10.0)
        self.spin_wall.setSingleStep(0.5)
        self.spin_wall.setValue(3.5)
        self.spin_wall.setSuffix(" mm")

        self.spin_draft = QtWidgets.QDoubleSpinBox()
        self.spin_draft.setRange(0.0, 28.0)
        self.spin_draft.setSingleStep(2.0)
        self.spin_draft.setValue(12.0)
        self.spin_draft.setSuffix(" deg")

        self.combo_div = QtWidgets.QComboBox()
        self.combo_div.addItems([
            "仕切りなし (フラットお盆)",
            "2分割 (左右ハーフ)",
            "3分割 (カフェ・ランチプレート風)",
            "4分割 (クロス仕切り)"
        ])

        self.chk_handles = QtWidgets.QCheckBox(
            "Add side handle cutouts" if is_en else "左右のフチに持ち手くり抜き穴を開ける"
        )
        self.chk_handles.setChecked(True)

        layout.addRow("<b>トレイの形状:</b>", self.combo_shape)
        layout.addRow("<b>横幅 (X):</b>", self.spin_w)
        layout.addRow("<b>奥行 (Y):</b>", self.spin_d)
        layout.addRow("<b>フチの高さ (Z):</b>", self.spin_h)
        layout.addRow("<b>底・壁の厚み:</b>", self.spin_wall)
        layout.addRow("<b>フチの広がり角度:</b>", self.spin_draft)
        layout.addRow("<b>仕切りレイアウト:</b>", self.combo_div)
        layout.addRow("", self.chk_handles)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "shape_type": self.combo_shape.currentIndex(),
            "w": float(self.spin_w.value()),
            "d": float(self.spin_d.value()),
            "h": float(self.spin_h.value()),
            "wall": float(self.spin_wall.value()),
            "draft_deg": float(self.spin_draft.value()),
            "div_mode": self.combo_div.currentIndex(),
            "with_handles": self.chk_handles.isChecked(),
        }


class Tool_MakeTray:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "tray.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "sara.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "お盆・サービングトレイ作成",
            "ToolTip": "角丸・楕円・八角形のテーパー付きお盆・ランチトレイ（持ち手穴・仕切り対応）を生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _make_profile_wire(self, shape_type, w, d, z_val):
        """指定形状の閉2Dワイヤーを Z=z_val 上に生成"""
        hx = max(5.0, w * 0.5)
        hy = max(5.0, d * 0.5)

        # 0: 角丸長方形
        if shape_type == 0:
            r = min(hx * 0.28, hy * 0.28, 22.0)
            s = r * math.sqrt(0.5)
            p0 = FreeCAD.Vector(-hx + r, -hy, z_val)
            p1 = FreeCAD.Vector(hx - r, -hy, z_val)
            p2 = FreeCAD.Vector(hx, -hy + r, z_val)
            p3 = FreeCAD.Vector(hx, hy - r, z_val)
            p4 = FreeCAD.Vector(hx - r, hy, z_val)
            p5 = FreeCAD.Vector(-hx + r, hy, z_val)
            p6 = FreeCAD.Vector(-hx, hy - r, z_val)
            p7 = FreeCAD.Vector(-hx, -hy + r, z_val)

            m_br = FreeCAD.Vector((hx - r) + s, (-hy + r) - s, z_val)
            m_tr = FreeCAD.Vector((hx - r) + s, (hy - r) + s, z_val)
            m_tl = FreeCAD.Vector((-hx + r) - s, (hy - r) + s, z_val)
            m_bl = FreeCAD.Vector((-hx + r) - s, (-hy + r) - s, z_val)

            return Part.Wire([
                Part.makeLine(p0, p1),
                Part.Arc(p1, m_br, p2).toShape(),
                Part.makeLine(p2, p3),
                Part.Arc(p3, m_tr, p4).toShape(),
                Part.makeLine(p4, p5),
                Part.Arc(p5, m_tl, p6).toShape(),
                Part.makeLine(p6, p7),
                Part.Arc(p7, m_bl, p0).toShape(),
            ])

        # 1: 楕円（MajorRadius >= MinorRadius を厳守）
        if shape_type == 1:
            center = FreeCAD.Vector(0.0, 0.0, z_val)
            if hx >= hy:
                ell = Part.Ellipse(center, hx, hy)
            else:
                ell = Part.Ellipse(
                    FreeCAD.Vector(0.0, hy, z_val),
                    FreeCAD.Vector(hx, 0.0, z_val),
                    center
                )
            return Part.Wire([ell.toShape()])

        # 2: 八角形（和風お盆: 隅切りカット）
        cx = hx * 0.34
        cy = hy * 0.34
        pts = [
            FreeCAD.Vector(-hx + cx, -hy, z_val),
            FreeCAD.Vector(hx - cx, -hy, z_val),
            FreeCAD.Vector(hx, -hy + cy, z_val),
            FreeCAD.Vector(hx, hy - cy, z_val),
            FreeCAD.Vector(hx - cx, hy, z_val),
            FreeCAD.Vector(-hx + cx, hy, z_val),
            FreeCAD.Vector(-hx, hy - cy, z_val),
            FreeCAD.Vector(-hx, -hy + cy, z_val),
            FreeCAD.Vector(-hx + cx, -hy, z_val),
        ]
        return Part.makePolygon(pts)

    def _create_handle_cutters(self, w_top, d_bot, h, wall):
        """左右側壁を貫通する長丸持ち手穴カッターを生成"""
        slot_h = max(6.0, min(14.0, (h - wall) * 0.45))
        if h - wall < 10.0:
            return None
        slot_len = max(slot_h * 1.8, min(72.0, d_bot * 0.42))
        z_center = wall + (h - wall) * 0.56
        # 上端に最低限のブリッジ肉厚を残す
        max_z_c = h - max(3.0, wall * 0.9) - slot_h * 0.5
        if z_center > max_z_c:
            z_center = max(wall + slot_h * 0.5 + 1.5, max_z_c)
        if z_center + slot_h * 0.5 >= h - 2.0:
            return None

        r = slot_h * 0.5
        straight = max(1.0, slot_len - slot_h)
        span_x = w_top + 40.0
        x0 = -span_x * 0.5

        c1 = Part.makeCylinder(r, span_x, FreeCAD.Vector(x0, -straight * 0.5, z_center), FreeCAD.Vector(1, 0, 0))
        c2 = Part.makeCylinder(r, span_x, FreeCAD.Vector(x0, straight * 0.5, z_center), FreeCAD.Vector(1, 0, 0))
        box = Part.makeBox(
            span_x, straight, slot_h,
            FreeCAD.Vector(x0, -straight * 0.5, z_center - r)
        )
        return c1.fuse(c2).fuse(box)

    def _create_dividers(self, div_mode, inner_cavity, w_top, d_top, h, wall):
        """トレイ内壁に隙間なくフィットする仕切り板を生成"""
        if div_mode == 0:
            return None

        div_t = max(2.0, wall * 0.85)
        div_h = max(4.0, (h - wall) * 0.72)
        z0 = wall - 0.5
        raw_bars = []

        if div_mode == 1:  # 2分割（中央縦仕切り）
            raw_bars.append(
                Part.makeBox(div_t, d_top + 20.0, div_h + 0.5, FreeCAD.Vector(-div_t * 0.5, -(d_top + 20.0) * 0.5, z0))
            )
        elif div_mode == 2:  # 3分割（左側メイン＋右側上下2段のカフェランチ風）
            x_split = w_top * 0.08
            raw_bars.append(
                Part.makeBox(div_t, d_top + 20.0, div_h + 0.5, FreeCAD.Vector(x_split - div_t * 0.5, -(d_top + 20.0) * 0.5, z0))
            )
            raw_bars.append(
                Part.makeBox(w_top * 0.6, div_t, div_h + 0.5, FreeCAD.Vector(x_split, -div_t * 0.5, z0))
            )
        else:  # 4分割（十字クロス）
            raw_bars.append(
                Part.makeBox(div_t, d_top + 20.0, div_h + 0.5, FreeCAD.Vector(-div_t * 0.5, -(d_top + 20.0) * 0.5, z0))
            )
            raw_bars.append(
                Part.makeBox(w_top + 20.0, div_t, div_h + 0.5, FreeCAD.Vector(-(w_top + 20.0) * 0.5, -div_t * 0.5, z0))
            )

        bars = raw_bars[0]
        for b in raw_bars[1:]:
            bars = bars.fuse(b)

        # 内部空洞ソリッドと共通部分を取ることでテーパー内壁にピタリと一致させる
        return bars.common(inner_cavity)

    def Activated(self):
        lang = get_language()
        dlg = TrayDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        shape_type = vals["shape_type"]
        w_top = vals["w"]
        d_top = vals["d"]
        h = vals["h"]
        wall = vals["wall"]
        draft_rad = math.radians(vals["draft_deg"])
        spread = h * math.tan(draft_rad)

        # 下底面サイズ（広がり角度分だけ小さく、安全下限を保証）
        w_bot = max(w_top * 0.55, w_top - spread * 2.0)
        d_bot = max(d_top * 0.55, d_top - spread * 2.0)

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("TablewareDesign")
        doc.openTransaction("CreateServingTray")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("お盆・サービングトレイ作成", lang),
                    initial_text=translate_text("外殻トレイをロフト生成中...", lang)
                )

                w_out_bot = self._make_profile_wire(shape_type, w_bot, d_bot, 0.0)
                w_out_top = self._make_profile_wire(shape_type, w_top, d_top, h)
                outer_solid = Part.makeLoft([w_out_bot, w_out_top], True, True)

                bar.update(35, translate_text("トレイ内面をくり抜き中...", lang))
                # 壁厚分の法線オフセットを考慮して内側ロフトを構築
                in_off = wall / max(0.5, math.cos(draft_rad))
                z_in_bot = wall
                z_in_top = h + 2.0
                slope_w = (w_top - w_bot) / max(1.0, h)
                slope_d = (d_top - d_bot) / max(1.0, h)

                w_in_bot = max(12.0, (w_bot + slope_w * z_in_bot) - in_off * 2.0)
                d_in_bot = max(12.0, (d_bot + slope_d * z_in_bot) - in_off * 2.0)
                w_in_top = max(14.0, (w_bot + slope_w * z_in_top) - in_off * 2.0)
                d_in_top = max(14.0, (d_bot + slope_d * z_in_top) - in_off * 2.0)

                wire_in_bot = self._make_profile_wire(shape_type, w_in_bot, d_in_bot, z_in_bot)
                wire_in_top = self._make_profile_wire(shape_type, w_in_top, d_in_top, z_in_top)
                inner_cavity = Part.makeLoft([wire_in_bot, wire_in_top], True, True)

                tray_shape = outer_solid.cut(inner_cavity)

                # 左右の持ち手くり抜き穴（仕切り板まで切らないよう、仕切りより先に開ける）
                if vals["with_handles"]:
                    bar.update(78, translate_text("持ち手くり抜き穴を加工中...", lang))
                    h_cut = self._create_handle_cutters(w_top, d_bot, h, wall)
                    if h_cut is not None:
                        try:
                            cut_res = tray_shape.cut(h_cut)
                            if cut_res and not cut_res.isNull() and cut_res.Solids:
                                tray_shape = cut_res
                        except Exception:
                            pass

                # 仕切り板の追加
                if vals["div_mode"] > 0:
                    bar.update(60, translate_text("ランチトレイ仕切りを生成・結合中...", lang))
                    # 壁にわずかに食い込ませて確実にブーリアン一体化
                    w_div_bot = self._make_profile_wire(shape_type, w_in_bot + 1.0, d_in_bot + 1.0, z_in_bot - 0.5)
                    w_div_top = self._make_profile_wire(shape_type, w_in_top + 1.0, d_in_top + 1.0, z_in_top)
                    div_env = Part.makeLoft([w_div_bot, w_div_top], True, True)
                    div_solid = self._create_dividers(vals["div_mode"], div_env, w_top, d_top, h, wall)
                    if div_solid and not div_solid.isNull() and div_solid.Solids:
                        try:
                            fused = tray_shape.fuse(div_solid)
                            if fused and not fused.isNull() and fused.Solids:
                                tray_shape = fused
                        except Exception:
                            pass

                tray_shape = self._safe_remove_splitter(tray_shape)

                bar.update(92, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", "Serving_Tray")
                obj.Shape = tray_shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.62, 0.44, 0.28)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeTray error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create serving tray:\n{str(e)}"
                if lang == "English"
                else f"お盆・トレイの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeTray", Tool_MakeTray())
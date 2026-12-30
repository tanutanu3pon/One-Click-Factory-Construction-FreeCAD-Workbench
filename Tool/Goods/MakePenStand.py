# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakePenStand.py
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


class PenStandDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(PenStandDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle(
            "Tiered Pen Stand & Organizer" if is_en else "多段ペン立て・デスクオーガナイザー作成"
        )
        self.resize(410, 330)

        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "六角ハニカム多段型 (モダン蜂の巣)",
            "角丸スクエア段差型 (シンプルデスク整理)"
        ])

        self.spin_pockets = QtWidgets.QSpinBox()
        self.spin_pockets.setRange(3, 5)
        self.spin_pockets.setValue(4)
        self.spin_pockets.setSuffix(" 個" if not is_en else " pockets")

        self.spin_max_h = QtWidgets.QDoubleSpinBox()
        self.spin_max_h.setRange(60.0, 160.0)
        self.spin_max_h.setSingleStep(5.0)
        self.spin_max_h.setValue(105.0)
        self.spin_max_h.setSuffix(" mm")

        self.spin_cell = QtWidgets.QDoubleSpinBox()
        self.spin_cell.setRange(26.0, 68.0)
        self.spin_cell.setSingleStep(2.0)
        self.spin_cell.setValue(42.0)
        self.spin_cell.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(1.8, 5.0)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setValue(2.6)
        self.spin_wall.setSuffix(" mm")

        self.chk_tray = QtWidgets.QCheckBox(
            "Add front shallow tray for clips & erasers"
            if is_en
            else "前面にクリップ・消しゴム用の浅型小物トレイを一体化"
        )
        self.chk_tray.setChecked(True)

        layout.addRow("<b>デザインスタイル:</b>", self.combo_style)
        layout.addRow("<b>ポケット数 (高さ違い):</b>", self.spin_pockets)
        layout.addRow("<b>最背面の高さ:</b>", self.spin_max_h)
        layout.addRow("<b>1ポケットの内径/内幅:</b>", self.spin_cell)
        layout.addRow("<b>壁・底の厚み:</b>", self.spin_wall)
        layout.addRow("", self.chk_tray)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "style": self.combo_style.currentIndex(),
            "pockets": int(self.spin_pockets.value()),
            "max_h": float(self.spin_max_h.value()),
            "cell_d": float(self.spin_cell.value()),
            "wall": float(self.spin_wall.value()),
            "with_tray": self.chk_tray.isChecked(),
        }


class Tool_MakePenStand:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "penstand.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "box.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "多段ペン立て・デスクオーガナイザー",
            "ToolTip": "六角ハニカム多段型・角丸段差型のペン立て＆小物トレイを生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _make_hex_prism(self, cx, cy, flat_to_flat, height, z0=0.0):
        """対辺距離 flat_to_flat の正六角柱（フラットトップ向き）を生成"""
        r_circ = flat_to_flat / math.sqrt(3.0)
        pts = []
        for i in range(6):
            ang = math.radians(60.0 * i)
            pts.append(FreeCAD.Vector(cx + r_circ * math.cos(ang), cy + r_circ * math.sin(ang), z0))
        pts.append(pts[0])
        face = Part.Face(Part.makePolygon(pts))
        return face.extrude(FreeCAD.Vector(0.0, 0.0, height))

    def _make_rounded_rect_prism(self, cx, cy, w, d, r_corner, height, z0=0.0):
        """角丸長方形の角柱を生成"""
        hx = w * 0.5
        hy = d * 0.5
        r = max(1.0, min(r_corner, hx * 0.45, hy * 0.45))
        s = r * math.sqrt(0.5)

        p0 = FreeCAD.Vector(cx - hx + r, cy - hy, z0)
        p1 = FreeCAD.Vector(cx + hx - r, cy - hy, z0)
        p2 = FreeCAD.Vector(cx + hx, cy - hy + r, z0)
        p3 = FreeCAD.Vector(cx + hx, cy + hy - r, z0)
        p4 = FreeCAD.Vector(cx + hx - r, cy + hy, z0)
        p5 = FreeCAD.Vector(cx - hx + r, cy + hy, z0)
        p6 = FreeCAD.Vector(cx - hx, cy + hy - r, z0)
        p7 = FreeCAD.Vector(cx - hx, cy - hy + r, z0)

        m_br = FreeCAD.Vector(cx + (hx - r) + s, cy + (-hy + r) - s, z0)
        m_tr = FreeCAD.Vector(cx + (hx - r) + s, cy + (hy - r) + s, z0)
        m_tl = FreeCAD.Vector(cx + (-hx + r) - s, cy + (hy - r) + s, z0)
        m_bl = FreeCAD.Vector(cx + (-hx + r) - s, cy + (-hy + r) - s, z0)

        wire = Part.Wire([
            Part.makeLine(p0, p1),
            Part.Arc(p1, m_br, p2).toShape(),
            Part.makeLine(p2, p3),
            Part.Arc(p3, m_tr, p4).toShape(),
            Part.makeLine(p4, p5),
            Part.Arc(p5, m_tl, p6).toShape(),
            Part.makeLine(p6, p7),
            Part.Arc(p7, m_bl, p0).toShape(),
        ])
        return Part.Face(wire).extrude(FreeCAD.Vector(0.0, 0.0, height))

    def _create_hex_organizer(self, vals, progress_cb=None, lang="日本語"):
        pockets = vals["pockets"]
        max_h = vals["max_h"]
        f2f_in = vals["cell_d"]
        wall = vals["wall"]
        f2f_out = f2f_in + wall * 2.0

        # 共有壁厚がちょうど wall になるハニカム中心ピッチ
        pitch = f2f_in + wall
        dx = pitch * math.sqrt(3.0) * 0.5
        dy = pitch * 0.5

        # (x_offset, y_offset, height_ratio) の美しい段差配置
        layouts = {
            3: [
                (0.0, pitch * 0.5, 1.00),
                (dx, 0.0, 0.72),
                (0.0, -pitch * 0.5, 0.48),
            ],
            4: [
                (0.0, pitch * 0.5, 1.00),
                (dx, 0.0, 0.78),
                (-dx, 0.0, 0.62),
                (0.0, -pitch * 0.5, 0.42),
            ],
            5: [
                (0.0, pitch * 0.5, 1.00),
                (-dx, 0.0, 0.82),
                (dx, 0.0, 0.68),
                (0.0, -pitch * 0.5, 0.50),
                (dx, -pitch, 0.36),
            ],
        }
        cells = layouts.get(pockets, layouts[4])

        outer_solids = []
        inner_cutters = []
        for cx, cy, h_ratio in cells:
            h_cur = max(22.0, max_h * h_ratio)
            outer_solids.append(self._make_hex_prism(cx, cy, f2f_out, h_cur, 0.0))
            inner_cutters.append(self._make_hex_prism(cx, cy, f2f_in, max_h + 20.0, wall))

        # オプション: 前面（-Y側）に浅型トレイを追加
        if vals["with_tray"]:
            min_y = min(c[1] for c in cells) - f2f_out * 0.55
            span_x = (max(c[0] for c in cells) - min(c[0] for c in cells)) + f2f_out * 0.85
            tray_w = max(f2f_out * 1.15, span_x)
            tray_d = max(28.0, f2f_in * 0.85)
            tray_h = max(18.0, max_h * 0.22)
            cy_tray = min_y - tray_d * 0.32
            cx_tray = 0.5 * (max(c[0] for c in cells) + min(c[0] for c in cells))
            tray_cut = self._make_rounded_rect_prism(
                cx_tray, cy_tray, tray_w - wall * 2.0, tray_d - wall * 2.0, 6.0, tray_h + 15.0, wall
            )
            # トレイのくり抜きで、手前のポケットの壁まで削らない
            tray_cut = tray_cut.cut(Part.makeCompound([s.copy() for s in outer_solids]))
            outer_solids.append(
                self._make_rounded_rect_prism(cx_tray, cy_tray, tray_w, tray_d, 8.0, tray_h, 0.0)
            )
            inner_cutters.append(tray_cut)

        if progress_cb:
            progress_cb(55, translate_text("ハニカム外殻を一体化して内腔をくり抜き中...", lang))

        fused_outer = outer_solids[0].multiFuse(outer_solids[1:], 1e-3)
        final_shape = fused_outer.cut(Part.makeCompound(inner_cutters))
        return self._safe_remove_splitter(final_shape)

    def _create_square_organizer(self, vals, progress_cb=None, lang="日本語"):
        pockets = vals["pockets"]
        max_h = vals["max_h"]
        cell_in = vals["cell_d"]
        wall = vals["wall"]
        cell_out = cell_in + wall * 2.0
        pitch = cell_in + wall

        # 後列に背の高いポケット、前列に中・低ポケットを階段配置
        layouts = {
            3: [
                (-pitch * 0.5, pitch * 0.5, 1.00),
                (pitch * 0.5, pitch * 0.5, 0.76),
                (0.0, -pitch * 0.5, 0.50),
            ],
            4: [
                (-pitch * 0.5, pitch * 0.5, 1.00),
                (pitch * 0.5, pitch * 0.5, 0.80),
                (-pitch * 0.5, -pitch * 0.5, 0.58),
                (pitch * 0.5, -pitch * 0.5, 0.40),
            ],
            5: [
                (-pitch, pitch * 0.5, 1.00),
                (0.0, pitch * 0.5, 0.84),
                (pitch, pitch * 0.5, 0.68),
                (-pitch * 0.5, -pitch * 0.5, 0.50),
                (pitch * 0.5, -pitch * 0.5, 0.36),
            ],
        }
        cells = layouts.get(pockets, layouts[4])
        r_out = min(7.0, cell_out * 0.16)
        r_in = max(2.0, r_out - wall * 0.7)

        outer_solids = []
        inner_cutters = []
        for cx, cy, h_ratio in cells:
            h_cur = max(22.0, max_h * h_ratio)
            outer_solids.append(self._make_rounded_rect_prism(cx, cy, cell_out, cell_out, r_out, h_cur, 0.0))
            inner_cutters.append(self._make_rounded_rect_prism(cx, cy, cell_in, cell_in, r_in, max_h + 20.0, wall))

        if vals["with_tray"]:
            min_y = min(c[1] for c in cells) - cell_out * 0.5
            xs = [c[0] for c in cells]
            tray_w = (max(xs) - min(xs)) + cell_out
            tray_d = max(28.0, cell_in * 0.85)
            tray_h = max(18.0, max_h * 0.22)
            cy_tray = min_y - tray_d * 0.5 + wall
            cx_tray = 0.5 * (max(xs) + min(xs))
            outer_solids.append(
                self._make_rounded_rect_prism(cx_tray, cy_tray, tray_w, tray_d, r_out, tray_h, 0.0)
            )
            inner_cutters.append(
                self._make_rounded_rect_prism(
                    cx_tray, cy_tray, tray_w - wall * 2.0, tray_d - wall * 2.0, r_in, tray_h + 15.0, wall
                )
            )

        if progress_cb:
            progress_cb(55, translate_text("段差ポケットを一体化して内腔をくり抜き中...", lang))

        fused_outer = outer_solids[0].multiFuse(outer_solids[1:], 1e-3)
        final_shape = fused_outer.cut(Part.makeCompound(inner_cutters))
        return self._safe_remove_splitter(final_shape)

    def Activated(self):
        lang = get_language()
        dlg = PenStandDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("FashionDesign")
        doc.openTransaction("CreatePenStand")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("多段ペン立て・デスクオーガナイザー", lang),
                    initial_text=translate_text("多段ポケットを構築中...", lang)
                )

                if vals["style"] == 0:
                    shape = self._create_hex_organizer(vals, progress_cb=bar.update, lang=lang)
                    obj_name = "Honeycomb_PenStand"
                    color = (0.56, 0.72, 0.58)
                else:
                    shape = self._create_square_organizer(vals, progress_cb=bar.update, lang=lang)
                    obj_name = "Tiered_DeskOrganizer"
                    color = (0.84, 0.82, 0.76)

                bb = shape.BoundBox
                shape.translate(FreeCAD.Vector(-0.5 * (bb.XMin + bb.XMax), -0.5 * (bb.YMin + bb.YMax), -bb.ZMin))

                bar.update(94, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", obj_name)
                obj.Shape = shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = color
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakePenStand error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create pen stand:\n{str(e)}"
                if lang == "English"
                else f"多段ペン立ての生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakePenStand", Tool_MakePenStand())
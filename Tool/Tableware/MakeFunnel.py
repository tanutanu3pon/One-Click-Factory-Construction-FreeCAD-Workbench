# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeFunnel.py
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


class FunnelDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(FunnelDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Funnel Generator" if is_en else "漏斗（じょうご）作成")
        self.resize(400, 340)

        layout = QtWidgets.QFormLayout(self)

        self.spin_top_d = QtWidgets.QDoubleSpinBox()
        self.spin_top_d.setRange(30.0, 220.0)
        self.spin_top_d.setSingleStep(5.0)
        self.spin_top_d.setValue(85.0)
        self.spin_top_d.setSuffix(" mm")

        self.spin_nozzle_d = QtWidgets.QDoubleSpinBox()
        self.spin_nozzle_d.setRange(7.0, 60.0)
        self.spin_nozzle_d.setSingleStep(1.0)
        self.spin_nozzle_d.setValue(12.0)
        self.spin_nozzle_d.setSuffix(" mm")

        self.spin_cone_h = QtWidgets.QDoubleSpinBox()
        self.spin_cone_h.setRange(20.0, 150.0)
        self.spin_cone_h.setSingleStep(5.0)
        self.spin_cone_h.setValue(55.0)
        self.spin_cone_h.setSuffix(" mm")

        self.spin_nozzle_l = QtWidgets.QDoubleSpinBox()
        self.spin_nozzle_l.setRange(15.0, 120.0)
        self.spin_nozzle_l.setSingleStep(5.0)
        self.spin_nozzle_l.setValue(40.0)
        self.spin_nozzle_l.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(1.2, 5.0)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setValue(2.0)
        self.spin_wall.setSuffix(" mm")

        self.chk_air_rib = QtWidgets.QCheckBox(
            "Add 3 outer air-vent ribs (prevents airlock)"
            if is_en
            else "ノズル外側に空気抜きリブ (3本) を付ける"
        )
        self.chk_air_rib.setChecked(True)

        self.chk_tab = QtWidgets.QCheckBox(
            "Add side hanging tab with hole"
            if is_en
            else "フチに吊り下げ用サイドタブ（フック穴付き）を付ける"
        )
        self.chk_tab.setChecked(True)

        layout.addRow("<b>上部口径 (外径):</b>", self.spin_top_d)
        layout.addRow("<b>ノズル先端外径:</b>", self.spin_nozzle_d)
        layout.addRow("<b>コーン部の高さ:</b>", self.spin_cone_h)
        layout.addRow("<b>ノズルの長さ:</b>", self.spin_nozzle_l)
        layout.addRow("<b>肉厚:</b>", self.spin_wall)
        layout.addRow("", self.chk_air_rib)
        layout.addRow("", self.chk_tab)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.spin_wall.valueChanged.connect(self._sync_limits)
        self.spin_top_d.valueChanged.connect(self._sync_limits)
        self._sync_limits()

    def _sync_limits(self, *args):
        min_nd = round(self.spin_wall.value() * 2.0 + 3.0, 1)
        max_nd = max(min_nd + 2.0, round(self.spin_top_d.value() * 0.65, 1))
        self.spin_nozzle_d.setRange(min_nd, max_nd)

    def get_values(self):
        return {
            "top_d": float(self.spin_top_d.value()),
            "nozzle_d": float(self.spin_nozzle_d.value()),
            "cone_h": float(self.spin_cone_h.value()),
            "nozzle_l": float(self.spin_nozzle_l.value()),
            "wall": float(self.spin_wall.value()),
            "with_air_rib": self.chk_air_rib.isChecked(),
            "with_tab": self.chk_tab.isChecked(),
        }


class Tool_MakeFunnel:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "funnel.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "mug.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "漏斗（じょうご）作成",
            "ToolTip": "空気抜きリブと吊り下げタブを備えた実用的な漏斗（じょうご）を生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _create_funnel_body(self, r_top, r_noz_tip, h_cone, l_noz, wall):
        """補強リム付きの中空漏斗本体を1回の360度回転体で高精度生成"""
        r_noz_top = r_noz_tip + min(2.2, l_noz * 0.04)
        rim_h = max(3.5, wall * 1.8)
        rim_extra = max(0.8, wall * 0.45)

        z_neck = l_noz
        z_cone_top = l_noz + h_cone
        z_total = z_cone_top + rim_h

        # 斜面の肉厚が薄くなりすぎないよう水平方向オフセットを傾斜角で補正
        slope_angle = math.atan2(max(1.0, r_top - r_noz_top), max(1.0, h_cone))
        w_horiz = wall / max(0.1, math.cos(slope_angle))
        z_in_neck = z_neck + wall * math.tan(slope_angle * 0.5)

        r_in_tip = max(1.5, r_noz_tip - wall)
        r_in_neck = max(1.8, r_noz_top - wall)
        r_in_top = max(r_in_neck + 2.0, r_top - w_horiz)

        pts = [
            FreeCAD.Vector(r_in_tip, 0.0, 0.0),
            FreeCAD.Vector(r_noz_tip, 0.0, 0.0),
            FreeCAD.Vector(r_noz_top, 0.0, z_neck),
            FreeCAD.Vector(r_top, 0.0, z_cone_top),
            FreeCAD.Vector(r_top + rim_extra, 0.0, z_cone_top + rim_h * 0.35),
            FreeCAD.Vector(r_top + rim_extra, 0.0, z_total),
            FreeCAD.Vector(r_in_top, 0.0, z_total),
            FreeCAD.Vector(r_in_top, 0.0, z_cone_top),
            FreeCAD.Vector(r_in_neck, 0.0, z_in_neck),
            FreeCAD.Vector(r_in_tip, 0.0, 0.0),
        ]
        face = Part.Face(Part.makePolygon(pts))
        solid = face.revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0)
        return solid, r_noz_top, z_total, rim_h

    def _create_air_vent_ribs(self, r_noz_tip, r_noz_top, r_top, l_noz, h_cone, wall):
        """ボトル挿入時の空気抜けを確保する3本の外側縦リブを生成"""
        rib_r = max(0.9, min(1.6, wall * 0.70))
        z0 = max(2.0, l_noz * 0.12)
        z1 = l_noz
        z2 = l_noz + h_cone * 0.32

        r0 = r_noz_tip + (r_noz_top - r_noz_tip) * (z0 / float(max(1.0, l_noz)))
        r1 = r_noz_top
        r2 = r_noz_top + (r_top - r_noz_top) * 0.32

        # 外壁へわずかに食い込ませた中心線に沿って半円以上の断面をスイープ
        pts = [
            FreeCAD.Vector(r0 + rib_r * 0.25, 0.0, z0),
            FreeCAD.Vector(r1 + rib_r * 0.30, 0.0, z1),
            FreeCAD.Vector(r2 + rib_r * 0.15, 0.0, z2),
        ]
        e1 = Part.makeLine(pts[0], pts[1])
        e2 = Part.makeLine(pts[1], pts[2])
        spine = Part.Wire([e1, e2])

        tan0 = pts[1] - pts[0]
        tan0.normalize()
        prof = Part.Wire([Part.makeCircle(rib_r, pts[0], tan0)])
        base_rib = spine.makePipeShell([prof], True, True)

        # 上下端を小さな半球で滑らかに閉じる
        cap_b = Part.makeSphere(rib_r, pts[0])
        cap_t = Part.makeSphere(rib_r, pts[2])
        try:
            base_rib = base_rib.multiFuse([cap_b, cap_t], 1e-3)
        except Exception:
            pass

        ribs = []
        for i in range(3):
            ang = 120.0 * i + 60.0  # +X側のタブと干渉しにくい角度配置
            rc = base_rib.copy()
            rc.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), ang)
            ribs.append(rc)
        return ribs

    def _create_hanging_tab(self, r_top, z_total, rim_h, wall):
        """上部フチの +X 側に吊り下げ用フック穴付きサイドタブを生成"""
        tab_w = max(14.0, min(26.0, r_top * 0.42))
        tab_l = max(14.0, min(24.0, r_top * 0.42))
        tab_t = max(2.6, min(rim_h, wall * 1.45))
        r_tip = tab_w * 0.5

        x0 = r_top - wall * 0.6
        xc = r_top + tab_l - r_tip
        z0 = z_total - tab_t

        p0 = FreeCAD.Vector(x0, -r_tip, z0)
        p1 = FreeCAD.Vector(xc, -r_tip, z0)
        pm = FreeCAD.Vector(xc + r_tip, 0.0, z0)
        p2 = FreeCAD.Vector(xc, r_tip, z0)
        p3 = FreeCAD.Vector(x0, r_tip, z0)

        wire = Part.Wire([
            Part.makeLine(p0, p1),
            Part.Arc(p1, pm, p2).toShape(),
            Part.makeLine(p2, p3),
            Part.makeLine(p3, p0),
        ])
        tab = Part.Face(wire).extrude(FreeCAD.Vector(0, 0, tab_t))

        hole_r = max(2.5, min(5.0, r_tip * 0.46))
        hole = Part.makeCylinder(hole_r, tab_t + 4.0, FreeCAD.Vector(xc, 0.0, z0 - 2.0))
        try:
            tab = tab.cut(hole)
        except Exception:
            pass
        return tab

    def Activated(self):
        lang = get_language()
        dlg = FunnelDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        r_top = vals["top_d"] * 0.5
        wall = vals["wall"]
        r_noz_tip = max(wall + 1.5, vals["nozzle_d"] * 0.5)
        h_cone = vals["cone_h"]
        l_noz = vals["nozzle_l"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("TablewareDesign")
        doc.openTransaction("CreateFunnel")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("漏斗（じょうご）作成", lang),
                    initial_text=translate_text("漏斗本体を回転体生成中...", lang)
                )

                funnel_body, r_noz_top, z_total, rim_h = self._create_funnel_body(
                    r_top, r_noz_tip, h_cone, l_noz, wall
                )

                add_parts = []
                if vals["with_air_rib"]:
                    bar.update(45, translate_text("空気抜きリブを生成中...", lang))
                    add_parts.extend(
                        self._create_air_vent_ribs(r_noz_tip, r_noz_top, r_top, l_noz, h_cone, wall)
                    )

                if vals["with_tab"]:
                    bar.update(68, translate_text("吊り下げサイドタブを生成中...", lang))
                    tab = self._create_hanging_tab(r_top, z_total, rim_h, wall)
                    if tab and not tab.isNull() and tab.Solids:
                        add_parts.append(tab)

                bar.update(82, translate_text("全パーツを一体化中...", lang))
                final_shape = funnel_body
                if add_parts:
                    for tol in (0.0, 1e-3, 1e-2):
                        try:
                            fused = (
                                funnel_body.multiFuse(add_parts, tol)
                                if tol > 0.0
                                else funnel_body.multiFuse(add_parts)
                            )
                            if fused and not fused.isNull() and fused.Solids:
                                final_shape = fused
                                break
                        except Exception:
                            continue
                    else:
                        final_shape = Part.makeCompound([funnel_body] + add_parts)

                final_shape = self._safe_remove_splitter(final_shape)

                bar.update(94, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", "Kitchen_Funnel")
                obj.Shape = final_shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.35, 0.72, 0.85)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeFunnel error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create funnel:\n{str(e)}"
                if lang == "English"
                else f"漏斗の生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeFunnel", Tool_MakeFunnel())
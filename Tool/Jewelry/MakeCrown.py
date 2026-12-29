# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeCrown.py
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


class CrownDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CrownDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("3D Crown Generator" if is_en else "立体クラウン（王冠）作成")
        self.resize(400, 340)

        layout = QtWidgets.QFormLayout(self)

        self.spin_diam = QtWidgets.QDoubleSpinBox()
        self.spin_diam.setRange(10.0, 180.0)
        self.spin_diam.setValue(24.0)
        self.spin_diam.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(6.0, 120.0)
        self.spin_h.setValue(16.0)
        self.spin_h.setSuffix(" mm")

        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(0.8, 10.0)
        self.spin_thick.setSingleStep(0.2)
        self.spin_thick.setValue(1.8)
        self.spin_thick.setSuffix(" mm")

        self.spin_peaks = QtWidgets.QSpinBox()
        self.spin_peaks.setRange(5, 10)
        self.spin_peaks.setValue(6)
        self.spin_peaks.setSuffix(" 本" if not is_en else " peaks")

        self.spin_flare = QtWidgets.QDoubleSpinBox()
        self.spin_flare.setRange(0.0, 25.0)
        self.spin_flare.setSingleStep(1.0)
        self.spin_flare.setValue(12.0)
        self.spin_flare.setSuffix(" deg")

        self.spin_pearl = QtWidgets.QDoubleSpinBox()
        self.spin_pearl.setRange(0.0, 12.0)
        self.spin_pearl.setSingleStep(0.2)
        self.spin_pearl.setValue(3.0)
        self.spin_pearl.setSuffix(" mm")

        self.chk_ornament = QtWidgets.QCheckBox(
            "Add base rim moldings and ornamental windows"
            if is_en
            else "下部装飾リム帯と丸い透かし窓を付ける"
        )
        self.chk_ornament.setChecked(True)

        layout.addRow("<b>下部外径 (王冠径):</b>", self.spin_diam)
        layout.addRow("<b>高さ:</b>", self.spin_h)
        layout.addRow("<b>壁の厚み:</b>", self.spin_thick)
        layout.addRow("<b>山 (尖塔) の数:</b>", self.spin_peaks)
        layout.addRow("<b>上部広がり角度:</b>", self.spin_flare)
        layout.addRow("<b>先端パール玉の径 (0で玉なし):</b>", self.spin_pearl)
        layout.addRow("", self.chk_ornament)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "diam": float(self.spin_diam.value()),
            "height": float(self.spin_h.value()),
            "thick": float(self.spin_thick.value()),
            "peaks": int(self.spin_peaks.value()),
            "flare_deg": float(self.spin_flare.value()),
            "pearl_d": float(self.spin_pearl.value()),
            "ornament": self.chk_ornament.isChecked(),
        }


class Tool_MakeCrown:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "crown.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "ring.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "立体クラウン（王冠）作成",
            "ToolTip": "山の数・広がり角度・先端パール玉・透かし窓を指定して立体王冠を生成します"
        }

    def _make_frustum(self, r_bottom, r_top, height, base=None):
        """円錐台を生成する。上下の半径が同じ場合は円錐では作れないため円柱にする"""
        base = base or FreeCAD.Vector(0.0, 0.0, 0.0)
        axis = FreeCAD.Vector(0.0, 0.0, 1.0)
        if abs(r_top - r_bottom) < 1e-4:
            return Part.makeCylinder(r_bottom, height, base, axis)
        return Part.makeCone(r_bottom, r_top, height, base, axis)

    def _make_radial_elliptic_cutter(self, angle_deg, rx_tangential, rz_vertical, z_center, r_max):
        """指定方位角の半径方向に貫通する楕円柱カッターを生成"""
        rad = math.radians(angle_deg)
        # YZ平面上（法線が+X）に楕円を描いて+X方向に押し出し、Z軸周りに回転
        major_r = max(rx_tangential, rz_vertical)
        minor_r = min(rx_tangential, rz_vertical)
        if rx_tangential >= rz_vertical:
            # Yが長軸、Zが短軸
            s1 = FreeCAD.Vector(0.0, rx_tangential, z_center)
            s2 = FreeCAD.Vector(0.0, 0.0, z_center + rz_vertical)
        else:
            # Zが長軸、Yが短軸
            s1 = FreeCAD.Vector(0.0, 0.0, z_center + rz_vertical)
            s2 = FreeCAD.Vector(0.0, rx_tangential, z_center)
        center = FreeCAD.Vector(0.0, 0.0, z_center)

        if abs(major_r - minor_r) < 1e-6:
            # 縦横が同じ場合、計算誤差で長軸と短軸が逆転すると楕円を作れないため円にする
            ell = Part.Circle(center, FreeCAD.Vector(1.0, 0.0, 0.0), major_r)
        else:
            ell = Part.Ellipse(s1, s2, center)
        wire = Part.Wire([ell.toShape()])
        face = Part.Face(wire)
        cutter = face.extrude(FreeCAD.Vector(r_max * 2.2, 0.0, 0.0))
        cutter.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), angle_deg)
        return cutter

    def create_crown_shape(self, vals, progress_cb=None, lang="日本語"):
        diam = max(10.0, vals["diam"])
        h = max(6.0, vals["height"])
        r0 = diam * 0.5
        t = max(0.8, min(vals["thick"], r0 * 0.45))
        peaks = max(5, min(10, vals["peaks"]))
        flare_rad = math.radians(max(0.0, min(25.0, vals["flare_deg"])))
        pearl_d = max(0.0, vals["pearl_d"])
        ornament = vals["ornament"]

        r1 = r0 + h * math.tan(flare_rad)
        h_band = h * 0.30

        # 1. 基本の円錐台シェル
        outer_cone = self._make_frustum(r0, r1, h)
        inner_cone = self._make_frustum(
            max(0.5, r0 - t),
            max(0.5, r1 - t),
            h + 2.0,
            FreeCAD.Vector(0.0, 0.0, -1.0)
        )
        shell = outer_cone.cut(inner_cone)

        if progress_cb:
            progress_cb(35, translate_text("王冠の尖塔アーチを削り出し中...", lang))

        # 2. 山と山の間のU字谷を放射状にカット
        step_deg = 360.0 / float(peaks)
        r_mid_top = (r0 + r1) * 0.5
        chord_half = r_mid_top * math.sin(math.pi / float(peaks))
        valley_rx = max(0.8, chord_half * 0.72)
        valley_rz = max(1.0, (h - h_band) * 1.05)
        z_valley_center = h_band + valley_rz

        cutters = []
        for i in range(peaks):
            ang_valley = (i + 0.5) * step_deg
            cutters.append(
                self._make_radial_elliptic_cutter(
                    ang_valley, valley_rx, valley_rz, z_valley_center, r1 + t
                )
            )

        # オプション: 下部帯の丸い透かし窓（各山の真下に配置）
        if ornament:
            win_r = max(0.5, min(h_band * 0.24, chord_half * 0.28))
            if win_r >= 0.5:
                for i in range(peaks):
                    ang_peak = i * step_deg
                    cutters.append(
                        self._make_radial_elliptic_cutter(
                            ang_peak, win_r, win_r, h_band * 0.50, r1 + t
                        )
                    )

        cutter_comp = Part.makeCompound(cutters)
        try:
            crown_body = shell.cut(cutter_comp)
            if not crown_body or crown_body.isNull() or not crown_body.Solids:
                crown_body = shell
        except Exception:
            # 個別カットフォールバック
            crown_body = shell
            for c in cutters:
                try:
                    nxt = crown_body.cut(c)
                    if nxt and not nxt.isNull() and nxt.Solids:
                        crown_body = nxt
                except Exception:
                    continue

        if progress_cb:
            progress_cb(70, translate_text("装飾リムと先端パール玉を結合中...", lang))

        # 3. 装飾リム帯＋各山頂のパール玉を追加
        add_parts = []
        if ornament:
            r_mold = max(0.35, min(t * 0.42, h_band * 0.16))
            r_band_top = r0 + h_band * math.tan(flare_rad)
            # 底面リムと帯上端リム
            add_parts.append(
                Part.makeTorus(r0 - t * 0.25, r_mold, FreeCAD.Vector(0.0, 0.0, r_mold))
            )
            add_parts.append(
                Part.makeTorus(r_band_top - t * 0.25, r_mold, FreeCAD.Vector(0.0, 0.0, h_band))
            )

        if pearl_d >= 0.6:
            r_pearl = min(pearl_d * 0.5, chord_half * 0.55)
            r_peak_center = r1 - t * 0.50
            z_pearl = h + r_pearl * 0.45
            for i in range(peaks):
                ang = math.radians(i * step_deg)
                px = r_peak_center * math.cos(ang)
                py = r_peak_center * math.sin(ang)
                add_parts.append(Part.makeSphere(r_pearl, FreeCAD.Vector(px, py, z_pearl)))

        if add_parts:
            for tol in (0.0, 1e-3, 1e-2):
                try:
                    fused = (
                        crown_body.multiFuse(add_parts, tol)
                        if tol > 0.0
                        else crown_body.multiFuse(add_parts)
                    )
                    if fused and not fused.isNull() and fused.Solids:
                        return fused
                except Exception:
                    continue
            return Part.makeCompound([crown_body] + add_parts)

        return crown_body

    def Activated(self):
        lang = get_language()
        dlg = CrownDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("JewelryDesign")
        doc.openTransaction("Create3DCrown")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("立体クラウン（王冠）作成", lang),
                    initial_text=translate_text("王冠のベース円錐台を生成中...", lang)
                )

                shape = self.create_crown_shape(vals, progress_cb=bar.update, lang=lang)

                bar.update(90, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", "Crown_Model")
                obj.Shape = shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.96, 0.80, 0.22)
                    obj.ViewObject.DisplayMode = "Flat Lines"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeCrown error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create 3D crown:\n{str(e)}"
                if lang == "English"
                else f"立体クラウンの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCrown", Tool_MakeCrown())
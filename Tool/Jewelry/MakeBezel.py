# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeBezel.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class BezelDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BezelDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Gem Setting (Prong & Bezel)" if is_en else "石座（爪留め・覆輪）作成")
        self.resize(400, 310)

        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "4本爪 (スタンダード立て爪)",
            "6本爪 (ティファニー風クラウン爪)",
            "8本爪 (アンティーク多爪)",
            "覆輪留め (ベゼルセッティング)"
        ])
        self.combo_style.setCurrentIndex(1)

        self.spin_stone_d = QtWidgets.QDoubleSpinBox()
        self.spin_stone_d.setRange(2.0, 30.0)
        self.spin_stone_d.setSingleStep(0.5)
        self.spin_stone_d.setValue(6.5)
        self.spin_stone_d.setSuffix(" mm")

        self.spin_seat_h = QtWidgets.QDoubleSpinBox()
        self.spin_seat_h.setRange(1.5, 25.0)
        self.spin_seat_h.setSingleStep(0.5)
        self.spin_seat_h.setValue(4.5)
        self.spin_seat_h.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(0.5, 4.0)
        self.spin_wall.setSingleStep(0.1)
        self.spin_wall.setValue(1.0)
        self.spin_wall.setSuffix(" mm")

        self.chk_guide_gem = QtWidgets.QCheckBox(
            "Also create translucent reference gemstone"
            if is_en
            else "位置合わせ用の仮宝石ガイド（半透明）も生成する"
        )
        self.chk_guide_gem.setChecked(True)

        layout.addRow("<b>石座スタイル:</b>", self.combo_style)
        layout.addRow("<b>宝石の直径:</b>", self.spin_stone_d)
        layout.addRow("<b>石座の高さ (ガードル位置):</b>", self.spin_seat_h)
        layout.addRow("<b>爪の太さ / 覆輪の壁厚:</b>", self.spin_wall)
        layout.addRow("", self.chk_guide_gem)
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
            "stone_d": float(self.spin_stone_d.value()),
            "seat_h": float(self.spin_seat_h.value()),
            "wall": float(self.spin_wall.value()),
            "show_gem": self.chk_guide_gem.isChecked(),
        }


class Tool_MakeBezel:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "bezel.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "daiya.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "石座（爪留め・覆輪）作成",
            "ToolTip": "宝石サイズに合わせた4本爪・6本爪・8本爪・覆輪留めの石座を生成します"
        }

    def _make_prong_solid(self, angle_deg, r_base, r_girdle, r_tip, z_base, z_girdle, z_tip, prong_d):
        """1本の立て爪を滑らかな多断面ロフト＋先端丸キャップで生成"""
        rad = math.radians(angle_deg)
        ux, uy = math.cos(rad), math.sin(rad)

        # 爪中心の4制御点 (底 -> 中腹 -> ガードル -> 内側へ抱え込む先端)
        pts = [
            (r_base, z_base, prong_d * 0.52),
            (r_base + (r_girdle - r_base) * 0.55, z_base + (z_girdle - z_base) * 0.52, prong_d * 0.50),
            (r_girdle, z_girdle, prong_d * 0.48),
            (r_tip, z_tip, prong_d * 0.42),
        ]

        wires = []
        for idx, (rr, zz, rad_sec) in enumerate(pts):
            center = FreeCAD.Vector(rr * ux, rr * uy, zz)
            if idx == 0:
                dr = pts[1][0] - pts[0][0]
                dz = pts[1][1] - pts[0][1]
            elif idx == len(pts) - 1:
                dr = pts[-1][0] - pts[-2][0]
                dz = pts[-1][1] - pts[-2][1]
            else:
                dr = pts[idx + 1][0] - pts[idx - 1][0]
                dz = pts[idx + 1][1] - pts[idx - 1][1]

            tangent = FreeCAD.Vector(dr * ux, dr * uy, dz)
            if tangent.Length < 1e-6:
                tangent = FreeCAD.Vector(0, 0, 1)
            else:
                tangent.normalize()

            c = Part.makeCircle(max(0.2, rad_sec), center, tangent)
            wires.append(Part.Wire([c]))

        prong = Part.makeLoft(wires, True, False)
        tip_center = FreeCAD.Vector(r_tip * ux, r_tip * uy, z_tip)
        tip_sphere = Part.makeSphere(max(0.2, prong_d * 0.42), tip_center)
        try:
            fused = prong.fuse(tip_sphere)
            if fused and not fused.isNull() and fused.Solids:
                return fused
        except Exception:
            pass
        return prong

    def _create_prong_setting(self, num_prongs, stone_d, seat_h, wall):
        r_stone = max(1.0, stone_d * 0.5)
        prong_d = max(0.45, min(wall, r_stone * 0.60))
        h_seat = max(r_stone * 0.65, seat_h)

        # 1. 下部ベースリング (底面 Z=0 に安定接地)
        r_base_in = max(0.4, r_stone * 0.48)
        base_wall = max(0.55, prong_d * 0.90)
        r_base_out = r_base_in + base_wall
        h_base = max(0.8, min(h_seat * 0.35, prong_d * 1.15))

        base_ring = Part.makeCylinder(r_base_out, h_base).cut(
            Part.makeCylinder(r_base_in, h_base + 1.0, FreeCAD.Vector(0, 0, -0.5))
        )

        # 2. 中間ギャラリーリング (石を支えつつ爪を補強)
        z_gal = h_seat * 0.62
        r_gal_major = max(r_base_in + 0.3, r_stone * 0.86 + prong_d * 0.18)
        r_gal_minor = max(0.25, prong_d * 0.36)
        gal_ring = Part.makeTorus(r_gal_major, r_gal_minor, FreeCAD.Vector(0, 0, z_gal))

        # 3. 放射状の立て爪
        r_p_base = (r_base_in + r_base_out) * 0.5
        r_p_girdle = r_stone + prong_d * 0.30
        r_p_tip = r_stone + prong_d * 0.08
        z_p_tip = h_seat + prong_d * 0.90

        start_ang = 45.0 if num_prongs == 4 else 0.0
        prongs = []
        for i in range(num_prongs):
            ang = start_ang + (360.0 / float(num_prongs)) * i
            prongs.append(
                self._make_prong_solid(
                    ang, r_p_base, r_p_girdle, r_p_tip,
                    h_base * 0.35, h_seat, z_p_tip, prong_d
                )
            )

        parts = [gal_ring] + prongs
        for tol in (0.0, 1e-3, 1e-2):
            try:
                fused = base_ring.multiFuse(parts, tol) if tol > 0.0 else base_ring.multiFuse(parts)
                if fused and not fused.isNull() and fused.Solids:
                    return fused
            except Exception:
                continue

        return Part.makeCompound([base_ring] + parts)

    def _create_bezel_cup(self, stone_d, seat_h, wall):
        """宝石の受け段差(シート)と裏抜き光取り穴を備えた覆輪留め(ベゼル)"""
        r_stone = max(1.0, stone_d * 0.5)
        w = max(0.5, min(wall, r_stone * 0.80))
        h_seat = max(r_stone * 0.60, seat_h)

        r_in_bot = max(0.4, r_stone * 0.72)
        r_seat = r_stone + 0.05
        # 石を上から入れるので、縁はまっすぐ立てる（内へ張り出すと石が入らない。留める時に倒す）
        r_lip = r_seat

        r_out_bot = max(r_in_bot + w * 0.95, r_seat + w * 0.55)
        r_out_top = r_seat + w

        z_top = h_seat + max(0.5, w * 0.70)
        # 受けの斜面を石の下側の傾きに合わせ、石のいちばん太い所が h_seat の高さに来るようにする
        slope = min(h_seat * 0.88, r_stone * 0.85) / r_stone
        z_sheet = h_seat - 0.05
        z_inner_step = max(0.35, z_sheet - (r_seat - r_in_bot) * slope)

        pts = [
            FreeCAD.Vector(r_in_bot, 0.0, 0.0),
            FreeCAD.Vector(r_out_bot, 0.0, 0.0),
            FreeCAD.Vector(r_out_top, 0.0, z_top),
            FreeCAD.Vector(r_lip, 0.0, z_top),
            FreeCAD.Vector(r_seat, 0.0, h_seat + max(0.1, w * 0.15)),
            FreeCAD.Vector(r_seat, 0.0, z_sheet),
            FreeCAD.Vector(r_in_bot, 0.0, z_inner_step),
            FreeCAD.Vector(r_in_bot, 0.0, 0.0),
        ]
        wire = Part.makePolygon(pts)
        face = Part.Face(wire)
        return face.revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0)

    def _create_reference_gem(self, stone_d, seat_h):
        """位置確認用の簡易ブリリアントカット宝石モデル"""
        r = max(1.0, stone_d * 0.5)
        pav_h = min(seat_h * 0.88, r * 0.85)
        crown_h = r * 0.32
        table_r = r * 0.58

        pav = Part.makeCone(0.05, r, pav_h, FreeCAD.Vector(0, 0, seat_h - pav_h))
        crown = Part.makeCone(r, table_r, crown_h, FreeCAD.Vector(0, 0, seat_h))
        try:
            return pav.fuse(crown)
        except Exception:
            return Part.makeCompound([pav, crown])

    def Activated(self):
        lang = get_language()
        dlg = BezelDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("JewelryDesign")
        doc.openTransaction("CreateGemSetting")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("石座（爪留め・覆輪）作成", lang),
                    initial_text=translate_text("石座の形状を構築中...", lang)
                )

                style = vals["style"]
                stone_d = vals["stone_d"]
                seat_h = vals["seat_h"]
                wall = vals["wall"]

                bar.update(45, translate_text("爪・台座を一体化中...", lang))
                if style == 0:
                    shape = self._create_prong_setting(4, stone_d, seat_h, wall)
                    name = "Setting_4Prong"
                elif style == 1:
                    shape = self._create_prong_setting(6, stone_d, seat_h, wall)
                    name = "Setting_6Prong"
                elif style == 2:
                    shape = self._create_prong_setting(8, stone_d, seat_h, wall)
                    name = "Setting_8Prong"
                else:
                    shape = self._create_bezel_cup(stone_d, seat_h, wall)
                    name = "Setting_Bezel"

                bar.update(80, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", name)
                obj.Shape = shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.90, 0.90, 0.94)
                    obj.ViewObject.DisplayMode = "Flat Lines"

                if vals["show_gem"]:
                    gem_shape = self._create_reference_gem(stone_d, seat_h)
                    gem_obj = doc.addObject("Part::Feature", "Reference_Gemstone")
                    gem_obj.Shape = gem_shape
                    if hasattr(gem_obj, "ViewObject") and gem_obj.ViewObject is not None:
                        gem_obj.ViewObject.ShapeColor = (0.55, 0.85, 1.0)
                        gem_obj.ViewObject.Transparency = 55

                doc.recompute()
                bundle_parts(doc, "石座（爪留め・覆輪）")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeBezel error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create gem setting:\n{str(e)}"
                if lang == "English"
                else f"石座の生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeBezel", Tool_MakeBezel())
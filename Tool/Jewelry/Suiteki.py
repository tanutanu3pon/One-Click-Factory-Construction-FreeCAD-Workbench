# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Suiteki.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedInputDialog, translate_text
from Core.Language import get_language


class Tool_Suiteki:
    def GetResources(self):
        current_dir = os.path.dirname(__file__)
        ring_dir = os.path.dirname(current_dir)
        icon_path = os.path.join(ring_dir, "icons", "suiteki.png").replace('\\', '/')
        return {
            'Pixmap'  : icon_path,
            'MenuText': "水滴ペンダント作成",
            'ToolTip' : "水滴形状のペンダントトップを生成します"
        }

    def _body_radius_at_z(self, z, R, H):
        """高さ z (>= 0) における水滴本体の外周半径を返す"""
        if z < 0.0:
            return math.sqrt(max(0.0, R * R - z * z))
        r_loft = R * (1.0 - (z / float(H)) ** 2) if z < H else 0.0
        r_sph = math.sqrt(max(0.0, R * R - z * z)) if z < R else 0.0
        return max(0.0, r_loft, r_sph)

    def _hole_clearance_margin(self, z_c, r_h, R, H):
        """
        高さ z_c に半径 r_h の横貫通穴を配置した際の最小肉厚余裕量を返す。
        0.0 以上であれば、穴上部のブリッジおよび穴側面の壁が破断せず成立する。
        """
        if r_h <= 0.0:
            return 1.0
        if (z_c + r_h) >= H:
            return -1.0

        w_side = max(0.35, min(R * 0.15, 0.75), r_h * 0.35)
        w_top = max(w_side + 0.20, r_h * 0.90)

        # 1. 穴の天頂部 (z = z_c + r_h) で先端が千切れないための上部ブリッジ半径チェック
        top_margin = self._body_radius_at_z(z_c + r_h, R, H) - w_top
        if top_margin < 0.0:
            return top_margin

        # 2. 穴の上半円周全域における左右側壁の最小肉厚チェック
        min_margin = top_margin
        n_samples = 24
        for k in range(n_samples + 1):
            theta = (math.pi * 0.5) * (k / float(n_samples))
            z_pt = z_c + r_h * math.sin(theta)
            y_hole = r_h * math.cos(theta)
            side_margin = self._body_radius_at_z(z_pt, R, H) - y_hole - w_side
            if side_margin < min_margin:
                min_margin = side_margin

        return min_margin

    def _min_bail_height(self, R, H):
        """ペンダント上部のバチカン穴として許容する最低中心高さ z_min"""
        return max(R * 0.35, H * 0.20)

    def _calc_max_hole_radius(self, R, H):
        """上部バチカン領域 (z >= z_min) に先端切断なしで配置できる最大穴半径を算出"""
        z_min = self._min_bail_height(R, H)
        low = 0.0
        high = R * 0.45

        for _ in range(28):
            mid = (low + high) * 0.5
            if self._hole_clearance_margin(z_min, mid, R, H) >= 0.0:
                low = mid
            else:
                high = mid

        return max(0.20, math.floor(low * 100.0) / 100.0)

    def _calc_safe_hole_params(self, R, H, hole_r):
        """
        指定された穴半径を安全上限内に補正したうえで、
        肉厚条件を満たす最も高い（先端寄りの）バチカン穴中心高さ hole_z を算出する
        """
        max_r = self._calc_max_hole_radius(R, H)
        eff_r = min(float(hole_r), max_r)
        z_min = self._min_bail_height(R, H)
        z_max = max(z_min, H - eff_r - 0.1)

        if self._hole_clearance_margin(z_min, eff_r, R, H) < 0.0:
            z_low = 0.0
        else:
            z_low = z_min

        z_high = z_max
        for _ in range(30):
            z_mid = (z_low + z_high) * 0.5
            if self._hole_clearance_margin(z_mid, eff_r, R, H) >= 0.0:
                z_low = z_mid
            else:
                z_high = z_mid

        return eff_r, z_low

    def Activated(self):
        lang = get_language()

        r, ok1 = TranslatedInputDialog.getDouble(
            None, "水滴設計", "基本半径 (mm):", 5.0, 1.0, 50.0, 1
        )
        if not ok1:
            return

        # 下部球体が上部ロフトからはみ出さない下限 (1.45 * r > sqrt(2) * r) を設定
        min_h = round(r * 1.45, 1)
        max_h = max(100.0, round(r * 4.0, 1))
        if abs(r - 5.0) < 1e-4:
            default_h = 12.0
        else:
            default_h = min(max_h, max(min_h, round(r * 2.4, 1)))

        h, ok2 = TranslatedInputDialog.getDouble(
            None, "水滴設計", "上部の長さ (mm):", default_h, min_h, max_h, 1
        )
        if not ok2:
            return

        max_hole_r = self._calc_max_hole_radius(r, h)
        default_hole_r = 1.0 if max_hole_r >= 1.2 else round(max_hole_r * 0.65, 2)

        hole_r, ok3 = TranslatedInputDialog.getDouble(
            None, "水滴設計", "上部の穴の半径 (mm)\n※0で穴なし:",
            default_hole_r, 0.0, max_hole_r, 2
        )
        if not ok3:
            return

        self.create_suiteki(r, h, hole_r, lang)

    def create_suiteki(self, R, H, hole_r, lang):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("SuitekiDesign")
        doc.openTransaction("CreateSuiteki")

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("水滴モデル生成", lang),
                    initial_text=translate_text("下部（球体）を生成中...", lang)
                )

                bottom_sphere = Part.makeSphere(R)

                bar.update(10, translate_text("シュッと伸びる上部の断面曲線を計算中...", lang))

                wires = []
                steps = 40
                for i in range(steps + 1):
                    z = H * (i / float(steps))
                    current_r = R * (1.0 - math.pow(z / float(H), 2))
                    current_r = max(0.01, current_r)

                    circle_edge = Part.makeCircle(
                        current_r, FreeCAD.Vector(0, 0, z), FreeCAD.Vector(0, 0, 1)
                    )
                    wires.append(Part.Wire([circle_edge]))

                    if i % 5 == 0:
                        loop_percent = int(10 + (40 * (i / float(steps))))
                        bar.update(loop_percent, translate_text("水滴の外郭スキンを計算中...", lang))

                bar.update(55, translate_text("断面を繋いでロフト化中...", lang))
                top_loft = Part.makeLoft(wires, True)

                bar.update(70, translate_text("上部と下部を結合中...", lang))
                suiteki_base = bottom_sphere.fuse(top_loft)

                if hole_r >= 0.05:
                    bar.update(85, translate_text("紐通し用バチカン穴をくり抜き中...", lang))
                    eff_hole_r, hole_z = self._calc_safe_hole_params(R, H, hole_r)
                    hole_cyl = Part.makeCylinder(
                        eff_hole_r, R * 4.0,
                        FreeCAD.Vector(-R * 2.0, 0, hole_z),
                        FreeCAD.Vector(1, 0, 0)
                    )
                    suiteki_final = suiteki_base.cut(hole_cyl)
                else:
                    bar.update(85, translate_text("形状をクリーニング中...", lang))
                    suiteki_final = suiteki_base

                bar.update(95, translate_text("シーム（結合線）を消去して最適化中...", lang))
                suiteki_final = suiteki_final.removeSplitter()

                obj = doc.addObject("Part::Feature", "Suiteki")
                obj.Shape = suiteki_final
                obj.ViewObject.ShapeColor = (0.5, 0.8, 1.0)
                obj.ViewObject.Transparency = 30
                obj.ViewObject.DisplayMode = "Flat Lines"

                bar.update(100, translate_text("画面を更新しています...", lang))

            doc.commitTransaction()
            doc.recompute()
            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Suiteki creation error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"An error occurred during creation:\n{str(e)}"
                if lang == "English"
                else f"生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Ring_Suiteki', Tool_Suiteki())
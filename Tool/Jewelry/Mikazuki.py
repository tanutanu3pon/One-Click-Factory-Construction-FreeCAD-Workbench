# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Mikazuki.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedInputDialog, translate_text
from Core.Language import get_language


class Tool_Mikazuki:
    def GetResources(self):
        current_dir = os.path.dirname(__file__)
        ring_dir = os.path.dirname(current_dir)
        icon_path = os.path.join(ring_dir, "icons", "mikazuki.png").replace('\\', '/')

        return {
            'Pixmap'  : icon_path,
            'MenuText': "三日月チャーム作成",
            'ToolTip' : "2つの円柱の差分から、紐通し穴付きの美しい三日月形状を生成します（進捗窓付き）"
        }

    def _calc_max_inscribed_radius(self, r_out, r_in, offset):
        """三日月断面の最大内接円半径（最も太い腹部の半肉厚）を返す"""
        d = max(0.0, float(offset))
        return min(float(r_out), max(0.0, (r_out - r_in + d) / 2.0))

    def _calc_min_wall_margin(self, rho_max, t, style_idx):
        """縁破れを防ぐために穴の両側に残す最小肉厚を算出する"""
        min_wall = max(0.35, min(0.75, rho_max * 0.22))
        if style_idx == 1:
            est_fillet = min(0.8, t * 0.35, rho_max * 0.45)
            min_wall = max(min_wall, min(0.85, est_fillet * 0.55 + 0.25))
        return min_wall

    def _calc_max_hole_radius(self, r_out, r_in, offset, t, style_idx):
        """縁を破らずに配置できる紐通し穴の最大半径を返す"""
        rho_max = self._calc_max_inscribed_radius(r_out, r_in, offset)
        min_wall = self._calc_min_wall_margin(rho_max, t, style_idx)
        return round(rho_max - min_wall, 2)

    def _calc_optimal_hole_position(self, r_out, r_in, offset, r_hole):
        """
        外円と内円の双方から等距離にある中軸楕円（メディアルアクシス）上で、
        穴と内外縁の間に均等な肉厚を確保できる最適座標 (hole_x, hole_y) を算出する
        """
        d = max(1e-6, float(offset))
        rho_max = self._calc_max_inscribed_radius(r_out, r_in, d)

        # 内円と外円が交差・内包する通常の三日月領域
        if d < (r_out + r_in) and (d + r_out) > r_in:
            a = (r_out + r_in) / 2.0
            c = d / 2.0
            b = math.sqrt(max(0.0, a * a - c * c))

            # 三日月先端（角）の楕円パラメータ角 phi_tip
            u_tip = min(1.0, max(-1.0, (r_out - r_in) / d))
            phi_tip = math.acos(u_tip)

            # 確保したい半肉厚 rho_req（余裕があれば標準の125度付近、細ければ腹部側へスライド）
            avail_wall = max(0.25, rho_max - r_hole)
            target_wall = min(avail_wall, max(0.40, r_hole * 0.65))
            rho_req = min(rho_max, r_hole + target_wall)

            u_req = min(1.0, max(-1.0, (r_out - r_in - 2.0 * rho_req) / d))
            phi_req = math.acos(u_req)

            phi = min(
                math.pi,
                max(math.radians(125.0), phi_tip + math.radians(22.0), phi_req)
            )

            hole_x = c + a * math.cos(phi)
            hole_y = b * math.sin(phi)
            return hole_x, hole_y

        # スクリプト直接呼び出し等で内円が外円に届いていない場合のフォールバック
        safe_r = max(0.0, r_out - r_hole - 0.8)
        ang = math.radians(125.0)
        return safe_r * math.cos(ang), safe_r * math.sin(ang)

    def Activated(self):
        lang = get_language()

        r_out, ok1 = TranslatedInputDialog.getDouble(
            None, "三日月設計", "外側の半径 (mm):", 10.0, 2.0, 100.0, 1
        )
        if not ok1:
            return

        default_r_in = 8.5 if abs(r_out - 10.0) < 1e-4 else min(r_out, max(1.0, round(r_out * 0.85, 1)))
        r_in, ok2 = TranslatedInputDialog.getDouble(
            None, "三日月設計", "内側の半径 (mm):", default_r_in, 1.0, r_out, 1
        )
        if not ok2:
            return

        # 内円が外円内に完全内包されてドーナツ状になるのを防ぐ最小オフセット
        min_offset = round(max(0.2, (r_out - r_in) + 0.2), 2)
        if abs(r_out - 10.0) < 1e-4 and abs(r_in - 8.5) < 1e-4:
            default_offset = 4.0
        else:
            default_offset = min(r_out, max(min_offset, round(r_out * 0.4, 1)))

        offset, ok3 = TranslatedInputDialog.getDouble(
            None, "三日月設計", "中心のズレ (mm):", default_offset, min_offset, r_out, 2
        )
        if not ok3:
            return

        t, ok4 = TranslatedInputDialog.getDouble(
            None, "三日月設計", "厚み (mm):", 2.0, 0.5, 30.0, 1
        )
        if not ok4:
            return

        styles = ["標準 (シャープ)", "かわいい (角丸ぷっくり)"]
        style_choice, ok_style = TranslatedInputDialog.getItem(
            None, "デザイン選択", "三日月のスタイル:", styles, 0, False
        )
        if not ok_style:
            return

        trans_styles = [translate_text(s, lang) for s in styles]
        if style_choice in styles:
            style_idx = styles.index(style_choice)
        elif style_choice in trans_styles:
            style_idx = trans_styles.index(style_choice)
        else:
            style_idx = 0

        items = ["穴を設ける", "穴を設けない"]
        hole_choice, ok5 = TranslatedInputDialog.getItem(
            None, "三日月設計", "紐通し穴の設定:", items, 0, False
        )
        if not ok5:
            return

        trans_items = [translate_text(it, lang) for it in items]
        if hole_choice in items:
            has_hole = (items.index(hole_choice) == 0)
        elif hole_choice in trans_items:
            has_hole = (trans_items.index(hole_choice) == 0)
        else:
            has_hole = True

        r_hole = 0.8
        if has_hole:
            max_hole_r = self._calc_max_hole_radius(r_out, r_in, offset, t, style_idx)
            if max_hole_r < 0.20:
                max_width = self._calc_max_inscribed_radius(r_out, r_in, offset) * 2.0
                if lang == "English":
                    w_title = "Thin Crescent Warning"
                    w_msg = (
                        f"The maximum body width ({max_width:.2f} mm) is too thin to drill a hole "
                        f"without breaking the rim.\n\n"
                        f"Would you like to create the crescent without a hole?"
                    )
                else:
                    w_title = "肉厚不足の警告"
                    w_msg = (
                        f"三日月の最大幅 ({max_width:.2f} mm) が細すぎるため、"
                        f"縁を破らずに紐通し穴をあけるスペースがありません。\n\n"
                        f"「穴なし」で三日月を生成しますか？"
                    )
                ans = QtWidgets.QMessageBox.question(
                    None, w_title, w_msg,
                    QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                    QtWidgets.QMessageBox.Yes
                )
                if ans != QtWidgets.QMessageBox.Yes:
                    return
                has_hole = False
            else:
                default_hole_r = max(0.20, min(0.80, round(max_hole_r * 0.75, 2)))
                r_hole, ok6 = TranslatedInputDialog.getDouble(
                    None, "三日月設計", "穴の半径 (mm):", default_hole_r, 0.20, max_hole_r, 2
                )
                if not ok6:
                    return

        self.create_mikazuki(r_out, r_in, offset, t, style_idx, has_hole, r_hole, lang)

    def create_mikazuki(self, r_out, r_in, offset, t, style_idx, has_hole, r_hole, lang):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("MikazukiDesign")
        doc.openTransaction("CreateMikazuki")

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("三日月モデル生成", lang),
                    initial_text=translate_text("ベースとなる外円柱を生成中...", lang)
                )

                base_cyl = Part.makeCylinder(r_out, t)

                bar.update(25, translate_text("内側のくり抜き用カッターを配置中...", lang))
                cutter_cyl = Part.makeCylinder(r_in, t)
                cutter_cyl.translate(FreeCAD.Vector(offset, 0, 0))

                bar.update(45, translate_text("ベース形状からカッターを減算（ブーリアンCut）中...", lang))
                mikazuki_shape = base_cyl.cut(cutter_cyl)

                rho_max = self._calc_max_inscribed_radius(r_out, r_in, offset)

                if style_idx == 1:
                    bar.update(60, translate_text("角を丸めてかわいらしいシルエットへ加工中...", lang))
                    base_fillet_r = min(0.8, t * 0.35, max(0.1, rho_max * 0.45))

                    # 垂直な先端エッジを除外し、上面(Z=t)・底面(Z=0)の水平エッジのみを抽出
                    edges_to_fillet = []
                    for e in mikazuki_shape.Edges:
                        bb = e.BoundBox
                        if abs(bb.ZMax - bb.ZMin) < 0.01:
                            if abs(bb.ZMin) < 0.01 or abs(bb.ZMax - t) < 0.01:
                                edges_to_fillet.append(e)

                    if edges_to_fillet:
                        for factor in (1.0, 0.65, 0.35):
                            try_r = base_fillet_r * factor
                            if try_r < 0.05:
                                break
                            try:
                                cand = mikazuki_shape.makeFillet(try_r, edges_to_fillet)
                                if cand and not cand.isNull() and len(cand.Solids) > 0:
                                    mikazuki_shape = cand
                                    break
                            except Exception:
                                continue

                if has_hole and r_hole > 0.0:
                    bar.update(75, translate_text("ペンダント紐通し穴の最適位置を自動計算中...", lang))

                    # 直接呼び出し時の安全クランプ（最低0.25mmの縁肉厚を保護）
                    eff_hole_r = min(r_hole, max(0.1, rho_max - 0.25))
                    if eff_hole_r >= 0.1 and rho_max > (eff_hole_r + 0.2):
                        hole_x, hole_y = self._calc_optimal_hole_position(
                            r_out, r_in, offset, eff_hole_r
                        )

                        bar.update(85, translate_text("紐通し穴用の円柱を減算（くり抜き）中...", lang))
                        hole_cyl = Part.makeCylinder(eff_hole_r, t + 2.0)
                        hole_cyl.translate(FreeCAD.Vector(hole_x, hole_y, -1.0))
                        mikazuki_shape = mikazuki_shape.cut(hole_cyl)
                else:
                    bar.update(85, translate_text("形状データをクリーニング中...", lang))

                bar.update(95, translate_text("不要な結合シーム線をクリアに最適化中...", lang))
                mikazuki_shape = mikazuki_shape.removeSplitter()

                label = "Mikazuki_Cute" if style_idx == 1 else "Mikazuki"
                obj = doc.addObject("Part::Feature", label)
                obj.Shape = mikazuki_shape

                if style_idx == 1:
                    obj.ViewObject.ShapeColor = (1.0, 0.9, 0.5)
                else:
                    obj.ViewObject.ShapeColor = (1.0, 1.0, 0.4)
                obj.ViewObject.DisplayMode = "Flat Lines"

                bar.update(100, translate_text("画面を更新しています...", lang))

            doc.commitTransaction()
            doc.recompute()
            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Mikazuki creation error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"An error occurred during creation:\n{str(e)}"
                if lang == "English"
                else f"生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Ring_Mikazuki', Tool_Mikazuki())
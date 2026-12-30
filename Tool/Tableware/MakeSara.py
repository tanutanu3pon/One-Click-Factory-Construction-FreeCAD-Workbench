# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeSara.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedInputDialog, translate_text
from Core.Language import get_language


SOUP_BULGE = 1.0908


class Tool_MakeSara:
    def GetResources(self):
        current_dir = os.path.dirname(__file__)
        ring_dir = os.path.dirname(current_dir)
        icon_path = os.path.join(ring_dir, "icons", "sara.png").replace('\\', '/')
        return {
            'Pixmap'  : icon_path,
            'MenuText': "お皿の作成",
            'ToolTip' : "ご飯の茶碗、みそ汁の茶碗、小皿、深い皿を生成します（進捗窓付き）"
        }

    def _calc_max_wall(self, type_idx, h, d):
        """器種ごとの断面反転・自己交差を防ぐ最大肉厚を返す"""
        r_max = max(1.0, float(d) / 2.0)
        h_val = max(1.0, float(h))

        base_ratio = [0.15, 0.15, 0.15, 0.10][type_idx]
        base_r_ratio = [0.35, 0.40, 0.45, 0.50][type_idx]

        base_h = h_val * base_ratio
        base_r_out = r_max * base_r_ratio

        max_w = min(
            20.0,
            r_max * 0.55,
            max(0.8, base_r_out - 1.0),
            max(0.8, (h_val - base_h) * 0.65)
        )
        return max(0.5, round(max_w, 1))

    def Activated(self):
        lang = get_language()

        types = [
            "ご飯の茶碗 (Rice Bowl)",
            "みそ汁の茶碗 (Soup Bowl)",
            "小皿 (Small Plate)",
            "深い皿 (Deep Plate)"
        ]

        selected_type, ok0 = TranslatedInputDialog.getItem(
            None, "お皿設計", "器のタイプ:", types, 0, False
        )
        if not ok0:
            return

        trans_types = [translate_text(t, lang) for t in types]
        if selected_type in types:
            type_idx = types.index(selected_type)
        elif selected_type in trans_types:
            type_idx = trans_types.index(selected_type)
        else:
            type_idx = 0

        default_h = [60.0, 70.0, 20.0, 45.0][type_idx]
        default_d = [115.0, 110.0, 120.0, 200.0][type_idx]
        default_w = [3.0, 3.5, 3.0, 4.0][type_idx]

        h, ok1 = TranslatedInputDialog.getDouble(
            None, "寸法指定", "全体の高さ (mm):", default_h, 5.0, 300.0, 1
        )
        if not ok1:
            return

        d, ok2 = TranslatedInputDialog.getDouble(
            None, "寸法指定", "最大外径 (mm):", default_d, 20.0, 400.0, 1
        )
        if not ok2:
            return

        max_w = self._calc_max_wall(type_idx, h, d)
        init_w = min(default_w, max_w)
        w, ok3 = TranslatedInputDialog.getDouble(
            None, "寸法指定", "壁の肉厚 (mm):", init_w, 0.5, max_w, 1
        )
        if not ok3:
            return

        self.create_sara(type_idx, h, d, w, lang)

    def make_sara_profile(self, r_max, h, w, base_h, base_r_out, poles_out, lip_w):
        """指定された制御点からお皿の断面（ワイヤー）を構築する"""
        safe_base_h = min(base_h, max(0.5, h * 0.4))
        safe_w = min(w, max(0.4, (h - safe_base_h) * 0.7), max(0.4, r_max * 0.6))
        base_r_in = max(0.5, min(base_r_out - safe_w, r_max * 0.7))

        p0 = FreeCAD.Vector(0, 0, safe_base_h)
        p1 = FreeCAD.Vector(base_r_in, 0, safe_base_h)
        p2 = FreeCAD.Vector(base_r_in, 0, 0)
        p3 = FreeCAD.Vector(base_r_out, 0, 0)
        p4 = FreeCAD.Vector(base_r_out, 0, safe_base_h)

        c_out = Part.BSplineCurve()
        c_out.buildFromPoles([p4] + poles_out)

        p_lip_out = poles_out[-1]
        p_lip_in = FreeCAD.Vector(max(0.8, p_lip_out.x - lip_w), 0, p_lip_out.z)
        p_lip_mid = FreeCAD.Vector(
            (p_lip_out.x + p_lip_in.x) / 2.0,
            0,
            h
        )
        arc_lip = Part.Arc(p_lip_out, p_lip_mid, p_lip_in).toShape()

        inner_floor_z = min(h - 0.5, safe_base_h + safe_w)
        p_last = FreeCAD.Vector(0, 0, inner_floor_z)
        # 内側は外側の曲線を肉厚ぶんずらして作り、底は平らにする
        u0, u1 = c_out.FirstParameter, c_out.LastParameter
        step = (p_lip_in.z - inner_floor_z) * 0.12
        pts_in = [p_lip_in]
        prev = p_lip_in
        for i in range(81):
            u = u1 + (u0 - u1) * i / 80.0
            p = c_out.value(u)
            t = c_out.tangent(u)[0]
            t_len = max(1e-9, math.hypot(t.x, t.z))
            # 口の厚みから壁の肉厚へ、上の 1/4 でなめらかに移す
            wall_i = lip_w + (safe_w - lip_w) * min(1.0, i / 20.0)
            q = FreeCAD.Vector(max(0.6, p.x - wall_i * t.z / t_len), 0, p.z + wall_i * t.x / t_len)
            if q.z <= inner_floor_z:
                f = (prev.z - inner_floor_z) / max(1e-9, prev.z - q.z)
                prev = FreeCAD.Vector(prev.x + (q.x - prev.x) * f, 0, inner_floor_z)
                break
            prev = q
            if q.z < p_lip_in.z - step * 0.5 and q.z > inner_floor_z + step * 0.5 and (q - pts_in[-1]).Length > step:
                pts_in.append(q)
        p_floor = FreeCAD.Vector(prev.x, 0, inner_floor_z)
        pts_in.append(p_floor)
        c_in = Part.BSplineCurve()
        c_in.interpolate(pts_in)

        l_axis = Part.makeLine(p_last, p0)
        l_base_in_top = Part.makeLine(p0, p1)
        l_base_in_side = Part.makeLine(p1, p2)
        l_base_bot = Part.makeLine(p2, p3)
        l_base_out = Part.makeLine(p3, p4)

        return Part.Wire([
            l_base_in_top, l_base_in_side, l_base_bot, l_base_out,
            c_out.toShape(), arc_lip, c_in.toShape(), Part.makeLine(p_floor, p_last), l_axis
        ])

    def create_sara(self, type_idx, h, d, w, lang):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("SaraDesign")
        doc.openTransaction("CreateSaraModel")

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("お皿生成", lang),
                    initial_text=translate_text("基本形状を計算中...", lang)
                )

                h_val = max(5.0, float(h))
                d_val = max(20.0, float(d))
                r_max = d_val / 2.0
                max_w = self._calc_max_wall(type_idx, h_val, d_val)
                w_val = max(0.5, min(float(w), max_w))
                # 口の丸みの高さを差し引き、丸みの頂点を「全体の高さ」に合わせる
                h_all = h_val
                h_val -= w_val * [0.4, 0.4, 0.25, 0.3][type_idx]
                lip_w = w_val * [1.0, 1.0, 0.5, 0.6][type_idx]  # 口の厚み

                # 1. ご飯の茶碗 (Rice Bowl)
                if type_idx == 0:
                    base_h = h_val * 0.15
                    base_r_out = r_max * 0.35
                    poles_out = [
                        FreeCAD.Vector(base_r_out + (r_max - base_r_out) * 0.4, 0, base_h + (h_val - base_h) * 0.3),
                        FreeCAD.Vector(r_max * 0.98, 0, h_val * 0.7),
                        FreeCAD.Vector(r_max, 0, h_val)
                    ]
                    label_name = "Rice_Bowl"
                    color = (0.95, 0.95, 0.90)

                # 2. みそ汁の茶碗 (Soup Bowl)
                elif type_idx == 1:
                    base_h = h_val * 0.15
                    base_r_out = r_max * 0.4
                    poles_out = [
                        FreeCAD.Vector(r_max * 0.9, 0, base_h + (h_val - base_h) * 0.4),
                        # 曲線は制御点まで届かないので、いちばん張り出す所が最大外径になる位置へ置く
                        FreeCAD.Vector(r_max * SOUP_BULGE, 0, h_val * 0.8),
                        FreeCAD.Vector(r_max * 0.96, 0, h_val)
                    ]
                    label_name = "Soup_Bowl"
                    color = (0.40, 0.20, 0.10)

                # 3. 小皿 (Small Plate)
                elif type_idx == 2:
                    base_h = h_val * 0.15
                    base_r_out = r_max * 0.45
                    poles_out = [
                        FreeCAD.Vector(base_r_out + (r_max - base_r_out) * 0.5, 0, base_h + (h_val - base_h) * 0.2),
                        FreeCAD.Vector(r_max, 0, h_val)
                    ]
                    label_name = "Small_Plate"
                    color = (0.92, 0.95, 0.98)

                # 4. 深い皿 (Deep Plate)
                else:
                    base_h = h_val * 0.1
                    base_r_out = r_max * 0.5
                    poles_out = [
                        FreeCAD.Vector(base_r_out + (r_max - base_r_out) * 0.2, 0, base_h + (h_val - base_h) * 0.1),
                        FreeCAD.Vector(r_max * 0.8, 0, base_h + (h_val - base_h) * 0.4),
                        FreeCAD.Vector(r_max, 0, h_val)
                    ]
                    label_name = "Deep_Plate"
                    color = (0.98, 0.98, 0.98)

                bar.update(40, translate_text("断面プロファイルを構築中...", lang))
                wire = self.make_sara_profile(r_max, h_all, w_val, base_h, base_r_out, poles_out, lip_w)
                face = Part.Face(wire)

                bar.update(60, translate_text("360度回転成形（Revolve）中...", lang))
                sara_shape = face.revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360)

                bar.update(85, translate_text("不要なシーム線を消去して最適化中...", lang))
                sara_shape = sara_shape.removeSplitter()

                obj = doc.addObject("Part::Feature", label_name)
                obj.Shape = sara_shape
                obj.ViewObject.ShapeColor = color
                obj.ViewObject.DisplayMode = "Flat Lines"
                if hasattr(obj.ViewObject, "Shininess"):
                    obj.ViewObject.Shininess = 0.8

                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("画面を更新しています...", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Sara creation error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"An error occurred during processing:\n{str(e)}"
                if lang == "English"
                else f"処理中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Ring_MakeSara', Tool_MakeSara())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/CalcWall.py
import html
import os

import FreeCAD
import FreeCADGui

from Core.QtCompat import QtWidgets
from Core.Controller import translate_text
from Core.Language import get_language

# (キー, 日本語名, 英語名)
FACE_KINDS = [
    ("front", "表面 (勾配・見えがかり側)", "Front Face (Sloped / Visible)"),
    ("back", "裏面 (垂直・土砂埋戻し側)", "Back Face (Vertical / Backfill)"),
    ("start", "手前面 (始点側 Y=0)", "Start End Face (Y=0)"),
    ("end", "奥側面 (終点側 Y=L)", "Far End Face (Y=L)"),
    ("top", "天端面 (上面)", "Top Face"),
    ("bottom", "底面 (GL接触部)", "Bottom Face (Ground Contact)"),
]


class Tool_CalcWall:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "calc.png").replace('\\', '/')
        return {
            'Pixmap': icon_path if os.path.exists(icon_path) else "",
            'MenuText': "擁壁の数量計算",
            'ToolTip': "選択した擁壁の体積(m3)と各面ごとの表面積(m2)を小数点以下1桁で計算します"
        }

    def _outward_normal(self, shape, face, probe):
        """
        面の外向き単位法線を返す。求められない場合は None。
        面を三角形に分けた合計の向きを使い、立体の内側を向いていれば反転する。
        """
        pts, tris = face.tessellate(0.1)
        total = FreeCAD.Vector(0, 0, 0)
        best_area, best_tri = 0.0, None
        for i, j, k in tris:
            v = (pts[j] - pts[i]).cross(pts[k] - pts[i])
            total = total + v
            if v.Length > best_area:
                best_area, best_tri = v.Length, (pts[i], pts[j], pts[k])
        if best_tri is None or total.Length < 1e-9:
            return None

        n = total * (1.0 / total.Length)
        # 最も大きな三角形の中心から面の両側へ離れ、片側だけが立体の中になる位置で向きを確かめる
        # （ねじれた面では三角形が実際の面から少し浮くため、距離を広げながら調べる）
        local = (best_tri[1] - best_tri[0]).cross(best_tri[2] - best_tri[0])
        local = local * (1.0 / local.Length)
        center = (best_tri[0] + best_tri[1] + best_tri[2]) * (1.0 / 3.0)
        dist = probe
        for _ in range(8):
            plus_inside = shape.isInside(center + local * dist, 1e-6, False)
            minus_inside = shape.isInside(center - local * dist, 1e-6, False)
            if plus_inside != minus_inside:
                return n * -1.0 if plus_inside else n
            dist *= 2.5
        return None

    def classify_faces(self, shape):
        """擁壁（Y方向に延び、裏面が-X側）の各面を分類し、面積 (mm2) を種類別に集計する"""
        areas = {key: 0.0 for key, _, _ in FACE_KINDS}
        bb = shape.BoundBox
        tol = max(0.01, bb.YLength * 1e-6)
        probe = max(0.01, min(bb.XLength, bb.YLength, bb.ZLength) * 1e-3)

        for face in shape.Faces:
            fb = face.BoundBox
            # 妻面: 始点または終点の鉛直面にぴったり載っている面
            if fb.YLength <= tol and abs(fb.YMin - bb.YMin) <= tol:
                areas["start"] += face.Area
                continue
            if fb.YLength <= tol and abs(fb.YMax - bb.YMax) <= tol:
                areas["end"] += face.Area
                continue

            n = self._outward_normal(shape, face, probe)
            if n is None:
                raise ValueError("面の向きを判定できませんでした。 / Could not determine a face direction.")

            # 天端と底面は、縦断方向(Y)に傾いても横断方向(X)にはほぼ水平
            if abs(n.x) <= 0.1 * abs(n.z):
                areas["top" if n.z > 0 else "bottom"] += face.Area
            elif n.x > 0:
                areas["front"] += face.Area
            else:
                areas["back"] += face.Area
        return areas

    def Activated(self):
        lang = get_language()
        is_en = (lang == "English")

        sel = FreeCADGui.Selection.getSelection()
        if not sel:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("選択エラー", lang),
                translate_text("数量計算を行いたい擁壁オブジェクトを画面またはツリーから選択してください。", lang)
            )
            return

        walls = []
        ignored = []
        for obj in sel:
            shape = getattr(obj, "Shape", None)
            if shape is not None and not shape.isNull() and len(shape.Solids) > 0:
                walls.append(obj)
            else:
                ignored.append(obj.Label)
        if not walls:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("エラー", lang),
                "Please select a solid retaining wall." if is_en
                else "体積を持つ擁壁（ソリッド）を選択してください。"
            )
            return

        totals = {key: 0.0 for key, _, _ in FACE_KINDS}
        volume_mm3 = 0.0
        try:
            for obj in walls:
                # 移動や回転の影響を受けないよう、作成時の向きに戻して判定する
                shape = obj.Shape.copy()
                shape.Placement = FreeCAD.Placement()
                volume_mm3 += abs(shape.Volume)
                for key, area in self.classify_faces(shape).items():
                    totals[key] += area
        except Exception as e:
            FreeCAD.Console.PrintError(f"CalcWall error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                "Error" if is_en else "エラー",
                f"Calculation failed:\n{e}" if is_en else f"計算できませんでした:\n{e}"
            )
            return

        volume_m3 = volume_mm3 / 1e9
        m2 = {key: area / 1e6 for key, area in totals.items()}
        form_sides = m2["front"] + m2["back"]
        form_ends = m2["start"] + m2["end"]
        label = html.escape(walls[0].Label)
        if len(walls) > 1:
            label += f" (+{len(walls) - 1})"

        indent = "&nbsp;&nbsp;"
        face_rows = "".join(
            f"{indent}・{en if is_en else ja} : <b>{m2[key]:.1f} m2</b><br>"
            for key, ja, en in FACE_KINDS
        )
        big = "<font color='{}' size='5'><b>{}</b></font>"

        if is_en:
            title_text = "Quantity Calculation Results"
            msg = f"<h3>[Quantity Report: {label}]</h3><hr>"
            msg += f"<b>■ Concrete Volume:</b><br>{indent}{big.format('#0055ff', f'{volume_m3:.1f} m3')}<br><br>"
            msg += "<b>■ Formwork Area:</b><br>"
            msg += f"{indent}・Front + Back : {big.format('#00aa00', f'{form_sides:.1f} m2')}<br>"
            msg += f"{indent}・End faces : <b>{form_ends:.1f} m2</b><br><br>"
            msg += f"<b>■ Area of Each Face:</b><br>{face_rows}<hr>"
            msg += f"{indent}<b>Total Surface Area :</b> <b>{sum(m2.values()):.1f} m2</b><br>"
            if len(walls) > 1:
                msg += "<br>* End faces between adjoining walls are counted for both walls."
            if ignored:
                msg += f"<br>* Not included (not solid): {html.escape(', '.join(ignored))}"
        else:
            title_text = "数量計算結果"
            msg = f"<h3>【数量計算レポート : {label}】</h3><hr>"
            msg += f"<b>■ 体積 (コンクリート体積):</b><br>{indent}{big.format('#0055ff', f'{volume_m3:.1f} m3')}<br><br>"
            msg += "<b>■ 型枠面積:</b><br>"
            msg += f"{indent}・表面＋裏面 : {big.format('#00aa00', f'{form_sides:.1f} m2')}<br>"
            msg += f"{indent}・妻面 (手前面＋奥側面) : <b>{form_ends:.1f} m2</b><br><br>"
            msg += f"<b>■ 各面の表面積:</b><br>{face_rows}<hr>"
            msg += f"{indent}<b>合計表面積 :</b> <b>{sum(m2.values()):.1f} m2</b><br>"
            if len(walls) > 1:
                msg += "<br>※隣り合う擁壁の接する妻面も、それぞれの面積に含めています。"
            if ignored:
                msg += f"<br>※立体ではないため除いたもの: {html.escape('、'.join(ignored))}"

        QtWidgets.QMessageBox.information(None, title_text, msg)


FreeCADGui.addCommand('Construction_CalcWall', Tool_CalcWall())

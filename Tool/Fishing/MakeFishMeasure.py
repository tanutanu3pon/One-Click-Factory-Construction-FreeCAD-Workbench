# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeFishMeasure.py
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
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _find_icon(*names):
    cur = os.path.dirname(os.path.abspath(__file__))
    for _ in range(5):
        icons_dir = os.path.join(cur, "icons")
        if os.path.isdir(icons_dir):
            for n in names:
                p = os.path.join(icons_dir, n)
                if os.path.isfile(p):
                    return p.replace("\\", "/")
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return ""


class FishMeasureDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(FishMeasureDialog, self).__init__(parent)
        self.setWindowTitle("連結式フィッシュメジャー（魚体測定板）の設計")
        self.resize(430, 330)
        layout = QtWidgets.QFormLayout(self)

        self.spin_total_cm = QtWidgets.QSpinBox()
        self.spin_total_cm.setRange(15, 80)
        self.spin_total_cm.setSingleStep(5)
        self.spin_total_cm.setValue(30)
        self.spin_total_cm.setSuffix(" cm")

        self.spin_seg_cm = QtWidgets.QSpinBox()
        self.spin_seg_cm.setRange(10, 25)
        self.spin_seg_cm.setSingleStep(5)
        self.spin_seg_cm.setValue(15)
        self.spin_seg_cm.setSuffix(" cm")

        self.spin_width = QtWidgets.QDoubleSpinBox()
        self.spin_width.setRange(50.0, 150.0)
        self.spin_width.setValue(80.0)
        self.spin_width.setSuffix(" mm")

        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(2.4, 6.5)
        self.spin_thick.setSingleStep(0.2)
        self.spin_thick.setValue(3.2)
        self.spin_thick.setSuffix(" mm")

        self.spin_wall_h = QtWidgets.QDoubleSpinBox()
        self.spin_wall_h.setRange(15.0, 55.0)
        self.spin_wall_h.setValue(28.0)
        self.spin_wall_h.setSuffix(" mm")

        self.spin_clr = QtWidgets.QDoubleSpinBox()
        self.spin_clr.setRange(0.15, 0.60)
        self.spin_clr.setSingleStep(0.05)
        self.spin_clr.setValue(0.25)
        self.spin_clr.setSuffix(" mm")

        layout.addRow("最大測定長:", self.spin_total_cm)
        layout.addRow("1ピースの分割長 (小型ベッド対応):", self.spin_seg_cm)
        layout.addRow("メジャー板幅 (Y):", self.spin_width)
        layout.addRow("プレート板厚:", self.spin_thick)
        layout.addRow("0cm鼻当て（口当て壁）高さ:", self.spin_wall_h)
        layout.addRow("連結パズル溝クリアランス:", self.spin_clr)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "total_cm": int(self.spin_total_cm.value()),
            "seg_cm": int(self.spin_seg_cm.value()),
            "W": float(self.spin_width.value()),
            "T": float(self.spin_thick.value()),
            "wall_h": float(self.spin_wall_h.value()),
            "clr": float(self.spin_clr.value()),
        }


class Tool_MakeFishMeasure:
    def GetResources(self):
        return {
            "Pixmap": _find_icon("fish_measure.png", "fish_measure.jpg", "fish.png"),
            "MenuText": "フィッシュメジャー（測定板）作成",
            "ToolTip": "0cm口当てストッパー壁・立体目盛り・アリ溝ジョイントを備えた連結式測定板を生成します",
        }

    def _make_dovetail(self, x_joint, y_center, z0, h, neck_w, head_w, depth, expand=0.0):
        nw = neck_w * 0.5 + expand
        hw = head_w * 0.5 + expand
        x0 = x_joint - (0.2 if expand > 0 else 0.0)
        x1 = x_joint + depth + expand
        pts = [
            FreeCAD.Vector(x0, y_center - nw, z0),
            FreeCAD.Vector(x1, y_center - hw, z0),
            FreeCAD.Vector(x1, y_center + hw, z0),
            FreeCAD.Vector(x0, y_center + nw, z0),
            FreeCAD.Vector(x0, y_center - nw, z0),
        ]
        return Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, h))

    def Activated(self):
        lang = get_language()
        dlg = FishMeasureDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        total_cm = vals["total_cm"]
        seg_cm = min(vals["seg_cm"], total_cm)
        W = vals["W"]
        T = vals["T"]
        wall_h = vals["wall_h"]
        clr = vals["clr"]

        # セグメント分割リスト（cm単位）
        seg_ranges = []
        cur_cm = 0
        while cur_cm < total_cm:
            nxt = min(total_cm, cur_cm + seg_cm)
            # 最終端数が4cm未満なら前のピースに統合
            if total_cm - nxt < 4:
                nxt = total_cm
            seg_ranges.append((cur_cm, nxt))
            cur_cm = nxt

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("FishMeasureDesign")
        doc.openTransaction("CreateFishMeasure")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("フィッシュメジャー（測定板）作成", lang),
                    initial_text=translate_text("測定プレートと立体目盛りを生成中...", lang),
                )

                n_pieces = len(seg_ranges)
                groove_d = min(1.0, T * 0.32)
                colors = [
                    (0.94, 0.94, 0.90),
                    (0.22, 0.26, 0.32),
                ]

                for idx, (cm_a, cm_b) in enumerate(seg_ranges):
                    bar.update(15 + int(78 * (idx / float(n_pieces))))
                    xa = cm_a * 10.0
                    xb = cm_b * 10.0
                    seg_len = xb - xa

                    plate = Part.makeBox(seg_len, W, T, FreeCAD.Vector(xa, -W * 0.5, 0.0))

                    # 第1ピース左端 (X = 0) に魚の鼻当てストッパー壁＋三角補強リブを結合
                    if idx == 0:
                        stop_t = max(3.6, T * 1.15)
                        stop_wall = Part.makeBox(stop_t, W, wall_h, FreeCAD.Vector(-stop_t, -W * 0.5, 0.0))
                        plate = plate.fuse(stop_wall)
                        for sy in (-W * 0.5, W * 0.5 - 3.2):
                            pts_r = [
                                FreeCAD.Vector(0.0, 0.0, T),
                                FreeCAD.Vector(12.0, 0.0, T),
                                FreeCAD.Vector(0.0, 0.0, wall_h * 0.78),
                                FreeCAD.Vector(0.0, 0.0, T),
                            ]
                            rib = Part.Face(Part.makePolygon(pts_r)).extrude(FreeCAD.Vector(0.0, 3.2, 0.0))
                            rib.translate(FreeCAD.Vector(0.0, sy, 0.0))
                            plate = plate.fuse(rib)

                    # パズル式アリ溝ジョイント（右端に凸タブ2個、左端にクリアランス付き凹穴2個）
                    dt_y = W * 0.26
                    if idx < n_pieces - 1:
                        for sy in (-1.0, 1.0):
                            tab = self._make_dovetail(xb, sy * dt_y, 0.0, T, 8.0, 12.5, 7.5, expand=0.0)
                            plate = plate.fuse(tab)
                    if idx > 0:
                        for sy in (-1.0, 1.0):
                            slot = self._make_dovetail(xa, sy * dt_y, -1.0, T + 2.0, 8.0, 12.5, 7.5, expand=clr)
                            plate = plate.cut(slot)

                    # 1cm / 5cm / 10cm 立体目盛り溝 ＋ 10cm単位の判読ドットマーカー
                    marks = []
                    # 中央の水切り＆魚体センターガイド細溝
                    marks.append(Part.makeBox(seg_len - 6.0, 2.0, groove_d * 0.7, FreeCAD.Vector(xa + 3.0, -1.0, T - groove_d * 0.7 + 0.1)))

                    for cm in range(cm_a + 1, cm_b + 1):
                        xm = cm * 10.0
                        # ジョイント境界上の線は欠け防止のため0.8mm内側またはスキップ
                        if cm == cm_b and idx < n_pieces - 1:
                            continue
                        if cm % 10 == 0:
                            mw, ml = 1.6, W * 0.84
                        elif cm % 5 == 0:
                            mw, ml = 1.2, W * 0.48
                        else:
                            mw, ml = 0.8, W * 0.24

                        # 上下両辺から視認しやすい目盛り
                        if cm % 10 == 0:
                            marks.append(Part.makeBox(mw, ml, groove_d + 0.2, FreeCAD.Vector(xm - mw * 0.5, -ml * 0.5, T - groove_d)))
                            # 10cm=1個、20cm=2個…の丸ドット刻印で数値が一目で分かる
                            n_dots = min(8, cm // 10)
                            dot_start_y = -((n_dots - 1) * 4.2) * 0.5
                            for d_i in range(n_dots):
                                marks.append(
                                    Part.makeCylinder(
                                        1.35, groove_d + 0.2,
                                        FreeCAD.Vector(xm - 3.6, dot_start_y + d_i * 4.2, T - groove_d),
                                    )
                                )
                        else:
                            marks.append(Part.makeBox(mw, ml, groove_d + 0.2, FreeCAD.Vector(xm - mw * 0.5, W * 0.5 - ml, T - groove_d)))
                            marks.append(Part.makeBox(mw, ml, groove_d + 0.2, FreeCAD.Vector(xm - mw * 0.5, -W * 0.5, T - groove_d)))

                    if idx == n_pieces - 1:
                        # 終端のカラビナ吊り下げ穴
                        marks.append(Part.makeCylinder(3.5, T + 4.0, FreeCAD.Vector(xb - 7.5, 0.0, -2.0)))

                    plate = plate.cut(Part.makeCompound(marks))

                    obj = doc.addObject("Part::Feature", f"FishMeasure_{cm_a}to{cm_b}cm")
                    obj.Shape = plate
                    if hasattr(obj, "ViewObject") and obj.ViewObject:
                        obj.ViewObject.ShapeColor = colors[idx % len(colors)]
                        obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "フィッシュメジャー（測定板）")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeFishMeasure error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('フィッシュメジャー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeFishMeasure", Tool_MakeFishMeasure())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeWormMold.py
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


class WormMoldDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(WormMoldDialog, self).__init__(parent)
        self.setWindowTitle("ソフトワーム用2分割モールド（流し込み型）の設計")
        self.resize(430, 340)
        layout = QtWidgets.QFormLayout(self)

        self.combo_worm = QtWidgets.QComboBox()
        self.combo_worm.addItems([
            "シャッドテールワーム (小魚スイム系)",
            "ピンテール・アジングワーム (極細リブ系)",
            "ファットグラブ・イモ系ボディ",
        ])

        self.spin_len = QtWidgets.QDoubleSpinBox()
        self.spin_len.setRange(35.0, 140.0)
        self.spin_len.setValue(65.0)
        self.spin_len.setSuffix(" mm")

        self.spin_dia = QtWidgets.QDoubleSpinBox()
        self.spin_dia.setRange(4.0, 22.0)
        self.spin_dia.setValue(8.5)
        self.spin_dia.setSuffix(" mm")

        self.spin_ribs = QtWidgets.QSpinBox()
        self.spin_ribs.setRange(0, 20)
        self.spin_ribs.setValue(8)
        self.spin_ribs.setSuffix(" 段")

        self.spin_margin = QtWidgets.QDoubleSpinBox()
        self.spin_margin.setRange(6.0, 22.0)
        self.spin_margin.setValue(10.0)
        self.spin_margin.setSuffix(" mm")

        self.chk_sample = QtWidgets.QCheckBox("ワーム本体の見本モデルも一緒に出力する")
        self.chk_sample.setChecked(True)

        layout.addRow("ワーム形状:", self.combo_worm)
        layout.addRow("ワーム全長:", self.spin_len)
        layout.addRow("ボディ最大径:", self.spin_dia)
        layout.addRow("環状リブ（ヒダ）数:", self.spin_ribs)
        layout.addRow("モールド外枠の余白厚:", self.spin_margin)
        layout.addRow("", self.chk_sample)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "w_type": self.combo_worm.currentIndex(),
            "L": float(self.spin_len.value()),
            "D": float(self.spin_dia.value()),
            "n_ribs": int(self.spin_ribs.value()),
            "margin": float(self.spin_margin.value()),
            "with_sample": bool(self.chk_sample.isChecked()),
        }


class Tool_MakeWormMold:
    def GetResources(self):
        return {
            "Pixmap": _find_icon("worm_mold.png", "worm_mold.jpg", "fish.png"),
            "MenuText": "ワーム用モールド（型）作成",
            "ToolTip": "注入口・エア抜き溝・位置決めダボピン付きのワーム成形用2分割モールドを生成します",
        }

    def _build_master_worm(self, L, D, n_ribs, w_type):
        rmax = D * 0.5
        body_end = L * (0.86 if w_type == 0 else 1.0)
        r_tip = max(0.8, rmax * (0.28 if w_type == 0 else (0.16 if w_type == 1 else 0.42)))

        # X軸回転体で滑らかなワーム胴体を生成
        pts = [
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(0.0, rmax * 0.55, 0.0),
            FreeCAD.Vector(body_end * 0.14, rmax * 0.92, 0.0),
            FreeCAD.Vector(body_end * 0.32, rmax, 0.0),
            FreeCAD.Vector(body_end * 0.66, rmax * (0.78 if w_type != 1 else 0.58), 0.0),
            FreeCAD.Vector(body_end, r_tip, 0.0),
            FreeCAD.Vector(body_end, 0.0, 0.0),
        ]
        bs = Part.BSplineCurve()
        bs.interpolate(pts[1:6])
        wire = Part.Wire([
            Part.makeLine(pts[0], pts[1]),
            bs.toShape(),
            Part.makeLine(pts[5], pts[6]),
            Part.makeLine(pts[6], pts[0]),
        ])
        worm = Part.Face(wire).revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), 360.0)

        # 環状リブ（トーラス群を一体化）
        if n_ribs > 0:
            x_s = body_end * 0.24
            x_e = body_end * 0.80
            rib_r_tube = max(0.35, min(1.1, (x_e - x_s) / float(n_ribs * 3.0)))
            for i in range(n_ribs):
                u = i / float(max(1, n_ribs - 1)) if n_ribs > 1 else 0.5
                xr = x_s + (x_e - x_s) * u
                local_r = rmax * (0.96 - 0.52 * u)
                if local_r > rib_r_tube + 0.3:
                    ring = Part.makeTorus(
                        local_r, rib_r_tube,
                        FreeCAD.Vector(xr, 0.0, 0.0),
                        FreeCAD.Vector(1.0, 0.0, 0.0),
                    )
                    worm = worm.fuse(ring)

        # シャッドテールパッド（水平に寝かせてパーティング面 Z=0 で型抜き可能にする）
        if w_type == 0:
            pad_len = L - body_end
            pad_r = rmax * 0.85
            pad_t = max(1.4, rmax * 0.36)
            neck = Part.makeCylinder(
                r_tip * 0.95, pad_len + 2.0,
                FreeCAD.Vector(body_end - 1.5, 0.0, 0.0),
                FreeCAD.Vector(1.0, 0.0, 0.0),
            )
            pad = Part.makeCylinder(
                pad_r, pad_t,
                FreeCAD.Vector(L - pad_t * 0.6, 0.0, 0.0),
                FreeCAD.Vector(0.82, 0.0, 0.57),
            )
            pad.translate(FreeCAD.Vector(-pad_t * 0.4, 0.0, -pad_t * 0.28))
            worm = worm.fuse(neck).fuse(pad)
        else:
            tip_ball = Part.makeSphere(r_tip, FreeCAD.Vector(body_end, 0.0, 0.0))
            worm = worm.fuse(tip_ball)

        return worm

    def Activated(self):
        lang = get_language()
        dlg = WormMoldDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        L = vals["L"]
        D = vals["D"]
        margin = vals["margin"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("WormMoldDesign")
        doc.openTransaction("CreateWormMold")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ワーム用モールド（型）作成", lang),
                    initial_text=translate_text("マスターワーム形状を生成中...", lang),
                )

                worm = self._build_master_worm(L, D, vals["n_ribs"], vals["w_type"])

                sprue_len = max(10.0, margin)
                vent_len = max(8.0, margin)
                x_min = -sprue_len
                x_max = L + vent_len
                mold_lx = x_max - x_min
                # 位置決めピンが注ぎ口に重ならない幅を確保する
                mold_ly = max(D + margin * 2.4, 2.0 * (max(4.5, D * 0.55) + 8.4))
                half_hz = max(D * 0.6 + margin * 0.75, 8.0)

                # 注入口スプル円錐 ＋ 後端エア抜き溝
                sprue = Part.makeCone(
                    max(4.5, D * 0.55), max(1.8, D * 0.26), sprue_len + 1.5,
                    FreeCAD.Vector(x_min, 0.0, 0.0),
                    FreeCAD.Vector(1.0, 0.0, 0.0),
                )
                vent = Part.makeCylinder(
                    0.75, vent_len + 3.0,
                    FreeCAD.Vector(L - 2.0, 0.0, 0.0),
                    FreeCAD.Vector(1.0, 0.0, 0.0),
                )
                cavity = worm.fuse(sprue).fuse(vent)

                bar.update(55, translate_text("上下モールドのキャビティとダボピンを加工中...", lang))
                bot_block = Part.makeBox(
                    mold_lx, mold_ly, half_hz,
                    FreeCAD.Vector(x_min, -mold_ly * 0.5, -half_hz),
                )
                top_block = Part.makeBox(
                    mold_lx, mold_ly, half_hz,
                    FreeCAD.Vector(x_min, -mold_ly * 0.5, 0.0),
                )

                bot_mold = bot_block.cut(cavity)
                top_mold = top_block.cut(cavity)

                # 四隅の位置決めダボピン（下型に凸、上型にクリアランス0.2mm付き凹穴）
                pin_r = 2.4
                pin_h = 3.8
                px1 = x_min + max(6.0, margin * 0.65)
                px2 = x_max - max(6.0, margin * 0.65)
                py = mold_ly * 0.5 - max(5.0, margin * 0.52)

                for px in (px1, px2):
                    for sy in (-1.0, 1.0):
                        peg = Part.makeCylinder(pin_r, pin_h, FreeCAD.Vector(px, sy * py, -0.5))
                        hole = Part.makeCylinder(pin_r + 0.20, pin_h + 1.2, FreeCAD.Vector(px, sy * py, -0.2))
                        bot_mold = bot_mold.fuse(peg)
                        top_mold = top_mold.cut(hole)

                # 型開け用のこじ開けノッチ（後端面中央）
                pry = Part.makeBox(4.0, 14.0, 2.4, FreeCAD.Vector(x_max - 3.5, -7.0, -1.2))
                bot_mold = bot_mold.cut(pry)
                top_mold = top_mold.cut(pry)

                bar.update(88, translate_text("展開配置してFreeCADへ出力中...", lang))
                # 見やすく並べて配置（上型もキャビティ面が上を向くよう180度反転して横へ配置）
                top_open = top_mold.copy()
                top_open.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), 180.0)
                top_open.translate(FreeCAD.Vector(0.0, mold_ly + 12.0, 0.0))

                o_bot = doc.addObject("Part::Feature", "WormMold_Lower")
                o_bot.Shape = bot_mold
                o_top = doc.addObject("Part::Feature", "WormMold_Upper")
                o_top.Shape = top_open

                for o, col in ((o_bot, (0.35, 0.48, 0.62)), (o_top, (0.45, 0.58, 0.72))):
                    if hasattr(o, "ViewObject") and o.ViewObject:
                        o.ViewObject.ShapeColor = col
                        o.ViewObject.DisplayMode = "Shaded"

                if vals["with_sample"]:
                    sample = worm.copy()
                    sample.translate(FreeCAD.Vector(0.0, -(mold_ly * 0.85 + 10.0), D * 0.5))
                    o_w = doc.addObject("Part::Feature", "Worm_MasterSample")
                    o_w.Shape = sample
                    if hasattr(o_w, "ViewObject") and o_w.ViewObject:
                        o_w.ViewObject.ShapeColor = (0.95, 0.42, 0.25)
                        o_w.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "ワーム用モールド（型）")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeWormMold error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('モールド生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeWormMold", Tool_MakeWormMold())
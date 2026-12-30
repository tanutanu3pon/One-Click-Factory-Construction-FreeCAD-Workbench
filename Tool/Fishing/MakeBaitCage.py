# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeBaitCage.py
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


class BaitCageDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BaitCageDialog, self).__init__(parent)
        self.setWindowTitle("コマセカゴ（サビキ・カゴ釣り用）の設計")
        self.resize(420, 340)
        layout = QtWidgets.QFormLayout(self)

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "アミエビ用メッシュ丸穴カゴ (サビキ定番)",
            "オキアミ用縦長スリットカゴ (大粒放出)",
            "遠投ロケットカゴ (流線ノーズ・安定翼付き)",
        ])

        self.spin_d = QtWidgets.QDoubleSpinBox()
        self.spin_d.setRange(24.0, 75.0)
        self.spin_d.setValue(38.0)
        self.spin_d.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(45.0, 160.0)
        self.spin_h.setValue(82.0)
        self.spin_h.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(1.6, 4.0)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setValue(2.2)
        self.spin_wall.setSuffix(" mm")

        self.spin_hole = QtWidgets.QDoubleSpinBox()
        self.spin_hole.setRange(2.5, 12.0)
        self.spin_hole.setSingleStep(0.5)
        self.spin_hole.setValue(4.5)
        self.spin_hole.setSuffix(" mm")

        self.spin_shaft_d = QtWidgets.QDoubleSpinBox()
        self.spin_shaft_d.setRange(1.8, 6.0)
        self.spin_shaft_d.setSingleStep(0.2)
        self.spin_shaft_d.setValue(2.8)
        self.spin_shaft_d.setSuffix(" mm")

        layout.addRow("カゴの種類:", self.combo_type)
        layout.addRow("カゴ外径 (D):", self.spin_d)
        layout.addRow("カゴ本体高さ (H):", self.spin_h)
        layout.addRow("壁の厚み:", self.spin_wall)
        layout.addRow("放出穴径 / スリット幅:", self.spin_hole)
        layout.addRow("中心道糸・心棒通し穴径:", self.spin_shaft_d)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "c_type": self.combo_type.currentIndex(),
            "D": float(self.spin_d.value()),
            "H": float(self.spin_h.value()),
            "wall": float(self.spin_wall.value()),
            "hole_d": float(self.spin_hole.value()),
            "shaft_d": float(self.spin_shaft_d.value()),
        }


class Tool_MakeBaitCage:
    def GetResources(self):
        return {
            "Pixmap": _find_icon("bait_cage.png", "bait_cage.jpg", "uki.png", "fish.png"),
            "MenuText": "コマセカゴの作成",
            "ToolTip": "アミエビ・オキアミ対応の放出メッシュと着脱キャップを備えたコマセカゴを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = BaitCageDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        c_type = vals["c_type"]
        D = vals["D"]
        R = D * 0.5
        H = vals["H"]
        wall = vals["wall"]
        hole_d = vals["hole_d"]
        shaft_r = vals["shaft_d"] * 0.5
        pipe_r_out = shaft_r + max(1.5, wall * 0.8)

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("BaitCageDesign")
        doc.openTransaction("CreateBaitCage")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("コマセカゴの作成", lang),
                    initial_text=translate_text("バスケット外殻と中心ガイドパイプを成形中...", lang),
                )

                # 1. カゴ本体シェル
                outer = Part.makeCylinder(R, H)
                inner_r = max(pipe_r_out + 2.0, R - wall)
                inner = Part.makeCylinder(inner_r, H + 1.0, FreeCAD.Vector(0.0, 0.0, wall))
                cage = outer.cut(inner)

                # 中心ガイドパイプ
                center_pipe = Part.makeCylinder(pipe_r_out, H)
                cage = cage.fuse(center_pipe)

                # ロケットカゴ仕様時は下部に安定十字フィンを追加
                if c_type == 2:
                    fin_h = min(22.0, H * 0.28)
                    fin_w = R * 2.35
                    f1 = Part.makeBox(fin_w, wall, fin_h, FreeCAD.Vector(-fin_w * 0.5, -wall * 0.5, 0.0))
                    f2 = Part.makeBox(wall, fin_w, fin_h, FreeCAD.Vector(-wall * 0.5, -fin_w * 0.5, 0.0))
                    # 翼だけを内側でくり抜く（カゴごと切ると中心の管まで消える）
                    cage = cage.fuse(f1.fuse(f2).cut(inner))

                bar.update(45, translate_text("コマセ放出メッシュ穴を加工中...", lang))
                cutters = [
                    Part.makeCylinder(shaft_r, H + 10.0, FreeCAD.Vector(0.0, 0.0, -5.0))
                ]

                circum = 2.0 * math.pi * R
                z_band_bot = wall + (H * 0.25 if c_type == 2 else 6.0)
                z_band_top = H - 9.0

                if c_type == 1:
                    # オキアミ用の縦長スリット窓
                    slit_w = min(hole_d, circum / 8.0)
                    n_cols = max(5, min(12, int(circum / (slit_w + 4.5))))
                    slit_h = max(8.0, (z_band_top - z_band_bot - 4.0) * 0.46)
                    for row_idx, z0 in enumerate((z_band_bot, z_band_bot + slit_h + 4.0)):
                        if z0 + slit_h > z_band_top + 1.0:
                            continue
                        for k in range(n_cols):
                            ang_deg = (360.0 / n_cols) * (k + 0.5 * (row_idx % 2))
                            b = Part.makeBox(
                                R + 6.0, slit_w, slit_h,
                                FreeCAD.Vector(pipe_r_out + 1.0, -slit_w * 0.5, z0),
                            )
                            b.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), ang_deg)
                            cutters.append(b)
                else:
                    # アミエビ・ロケットカゴ用の千鳥丸穴メッシュ
                    hr = min(hole_d * 0.5, (z_band_top - z_band_bot) * 0.22)
                    pitch_c = max(hole_d + 3.2, 6.5)
                    n_cols = max(6, min(16, int(circum / pitch_c)))
                    pitch_z = max(hole_d + 3.0, 6.5)
                    n_rows = max(2, min(10, int((z_band_top - z_band_bot) / pitch_z)))
                    for r_i in range(n_rows):
                        zc = z_band_bot + hr + r_i * ((z_band_top - z_band_bot - 2.0 * hr) / float(max(1, n_rows - 1))) if n_rows > 1 else 0.5 * (z_band_bot + z_band_top)
                        for k in range(n_cols):
                            ang = (2.0 * math.pi / n_cols) * (k + 0.5 * (r_i % 2))
                            dx, dy = math.cos(ang), math.sin(ang)
                            cutters.append(
                                Part.makeCylinder(
                                    hr, R + 6.0,
                                    FreeCAD.Vector(dx * (pipe_r_out + 1.0), dy * (pipe_r_out + 1.0), zc),
                                    FreeCAD.Vector(dx, dy, 0.0),
                                )
                            )

                # 底面の水抜き穴（4箇所）
                bot_r = min(hole_d * 0.45, (inner_r - pipe_r_out) * 0.30)
                if bot_r >= 1.2:
                    mid_rad = 0.5 * (inner_r + pipe_r_out)
                    for k in range(4):
                        ang = math.radians(k * 90.0)
                        cutters.append(
                            Part.makeCylinder(
                                bot_r, wall + 4.0,
                                FreeCAD.Vector(mid_rad * math.cos(ang), mid_rad * math.sin(ang), -2.0),
                            )
                        )

                # バヨネット（ツイストロック）用のL字スリット（上縁2箇所）
                pin_lock_r = 1.6
                for sx in (-1.0, 1.0):
                    v_slot = Part.makeBox(8.0, 3.6, 8.0, FreeCAD.Vector(sx * (R - 3.5) - 4.0, -1.8, H - 7.0))
                    # 横溝は筒の丸みに沿わせる。まっすぐ掘ると壁に届かず、ふたが回らない
                    h_slot = Part.makeCylinder(
                        R + 1.0, 3.6, FreeCAD.Vector(0.0, 0.0, H - 7.0), FreeCAD.Vector(0.0, 0.0, 1.0),
                        math.degrees(9.0 / R)
                    ).cut(Part.makeCylinder(inner_r - 0.5, 5.6, FreeCAD.Vector(0.0, 0.0, H - 8.0)))
                    if sx < 0:
                        h_slot.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 180.0)
                    cutters.append(v_slot)
                    cutters.append(h_slot)

                cage = cage.cut(Part.makeCompound(cutters))

                bar.update(78, translate_text("ツイストロック式上部キャップを生成中...", lang))
                # 2. 上部着脱キャップ（差し込みスカート ＋ ロックピン ＋ 流線ドーム）
                fit_clr = 0.25
                skirt_r = inner_r - fit_clr
                skirt = Part.makeCylinder(skirt_r, 8.0, FreeCAD.Vector(0.0, 0.0, -8.0))
                skirt_in = Part.makeCylinder(max(pipe_r_out + fit_clr, skirt_r - wall), 10.0, FreeCAD.Vector(0.0, 0.0, -9.0))
                cap = skirt.cut(skirt_in)

                dome_h = R * (0.95 if c_type == 2 else 0.45)
                cap_flange = Part.makeCylinder(R, wall)
                cap_cone = Part.makeCone(R, pipe_r_out + 1.5, dome_h, FreeCAD.Vector(0.0, 0.0, wall))
                cap = cap.fuse(cap_flange).fuse(cap_cone)

                # ロック突起ピン（左右）
                for sx in (-1.0, 1.0):
                    lp = Part.makeCylinder(
                        pin_lock_r, 3.0,
                        FreeCAD.Vector(sx * (skirt_r - 1.0), 0.0, -5.2),
                        FreeCAD.Vector(sx, 0.0, 0.0),
                    )
                    cap = cap.fuse(lp)

                cap_hole = Part.makeCylinder(pipe_r_out + fit_clr, dome_h + 20.0, FreeCAD.Vector(0.0, 0.0, -10.0))
                cap_top_hole = Part.makeCylinder(shaft_r + 0.15, dome_h + 20.0, FreeCAD.Vector(0.0, 0.0, -10.0))
                # 下側はパイプ逃げ、頂部は心棒穴のみ残す段付き加工
                cap = cap.cut(Part.makeCylinder(pipe_r_out + fit_clr, 11.0, FreeCAD.Vector(0.0, 0.0, -9.0)))
                cap = cap.cut(cap_top_hole)

                # プリントしやすいようキャップを横に並べて配置
                cap.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), 180.0)
                cap.translate(FreeCAD.Vector(D + 14.0, 0.0, dome_h + wall))

                o_cage = doc.addObject("Part::Feature", "BaitCage_Basket")
                o_cage.Shape = cage
                o_cap = doc.addObject("Part::Feature", "BaitCage_LockCap")
                o_cap.Shape = cap

                for o, col in ((o_cage, (0.95, 0.80, 0.18)), (o_cap, (0.90, 0.35, 0.20))):
                    if hasattr(o, "ViewObject") and o.ViewObject:
                        o.ViewObject.ShapeColor = col
                        o.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "コマセカゴ")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeBaitCage error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('コマセカゴ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeBaitCage", Tool_MakeBaitCage())
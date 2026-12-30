# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeLineSpool.py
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


class LineSpoolDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(LineSpoolDialog, self).__init__(parent)
        self.setWindowTitle("仕掛け巻き・ラインスプールの設計")
        self.resize(420, 310)
        layout = QtWidgets.QFormLayout(self)

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "延べ竿用 H型仕掛け巻き (針掛けピン・糸止め溝付き)",
            "丸型リーダースプール (軽量スポーク・8方向糸止め付き)",
            "連結スタッカブル丸スプール (重ね置き対応)",
        ])

        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(45.0, 200.0)
        self.spin_size.setValue(105.0)
        self.spin_size.setSuffix(" mm")

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(24.0, 90.0)
        self.spin_w.setValue(42.0)
        self.spin_w.setSuffix(" mm")

        self.spin_t = QtWidgets.QDoubleSpinBox()
        self.spin_t.setRange(6.0, 35.0)
        self.spin_t.setValue(12.0)
        self.spin_t.setSuffix(" mm")

        self.spin_notches = QtWidgets.QSpinBox()
        self.spin_notches.setRange(2, 12)
        self.spin_notches.setValue(6)
        self.spin_notches.setSuffix(" 箇所")

        layout.addRow("スプール形式:", self.combo_type)
        layout.addRow("全長 (H型) / 外径 (丸型):", self.spin_size)
        layout.addRow("横幅 (H型) / 内ハブ径 (丸型):", self.spin_w)
        layout.addRow("厚み (高さ):", self.spin_t)
        layout.addRow("糸止めスリット・針掛け数:", self.spin_notches)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "s_type": self.combo_type.currentIndex(),
            "size": float(self.spin_size.value()),
            "W": float(self.spin_w.value()),
            "T": float(self.spin_t.value()),
            "notches": int(self.spin_notches.value()),
        }


class Tool_MakeLineSpool:
    def GetResources(self):
        return {
            "Pixmap": _find_icon("line_spool.png", "line_spool.jpg", "uki.png", "fish.png"),
            "MenuText": "仕掛け巻き・スプール作成",
            "ToolTip": "延べ竿用のH型仕掛け巻きや重ね置き対応の丸型リーダースプールを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = LineSpoolDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        s_type = vals["s_type"]
        size = vals["size"]
        W = vals["W"]
        T = vals["T"]
        n_notches = vals["notches"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("LineSpoolDesign")
        doc.openTransaction("CreateLineSpool")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("仕掛け巻き・スプール作成", lang),
                    initial_text=translate_text("スプール本体と巻き溝を成形中...", lang),
                )

                if s_type == 0:
                    # H型仕掛け巻き
                    base = Part.makeBox(size, W, T, FreeCAD.Vector(-size * 0.5, -W * 0.5, 0.0))
                    u_r = max(4.0, min(W * 0.28, size * 0.18))
                    u_depth = min(size * 0.22, u_r * 1.6)

                    # 両端のU字切り欠き ＋ 外周の道糸巻き溝
                    cutters = []
                    for sx in (-1.0, 1.0):
                        cx = sx * (size * 0.5 - u_depth)
                        cutters.append(Part.makeCylinder(u_r, T + 4.0, FreeCAD.Vector(cx, 0.0, -2.0)))
                        bx0 = cx if sx > 0 else (-size * 0.5 - 2.0)
                        cutters.append(Part.makeBox(u_depth + 2.0, u_r * 2.0, T + 4.0, FreeCAD.Vector(bx0, -u_r, -2.0)))

                    # 側面の糸落ち防止V溝（中央高さ）
                    flange_t = max(1.8, T * 0.22)
                    groove_h = max(2.0, T - flange_t * 2.0)
                    groove_d = min(4.5, W * 0.14)
                    for sy in (-1.0, 1.0):
                        gy = (W * 0.5 - groove_d) if sy > 0 else (-W * 0.5 - 2.0)
                        cutters.append(Part.makeBox(size + 4.0, groove_d + 2.0, groove_h, FreeCAD.Vector(-size * 0.5 - 2.0, gy, flange_t)))

                    # 中央の肉抜き窓 ＋ 針掛けブリッジ棒
                    win_lx = size - (u_depth + u_r) * 2.0 - 16.0
                    has_window = win_lx >= 10.0  # 短い巻き具では、両端の切り欠きとつながるので窓を付けない
                    win_lx = max(10.0, win_lx)
                    win_ly = max(8.0, W - groove_d * 2.0 - 14.0)
                    if has_window:
                        cutters.append(Part.makeBox(win_lx, win_ly, T + 4.0, FreeCAD.Vector(-win_lx * 0.5, -win_ly * 0.5, -2.0)))

                    # 糸止め極細スリット
                    for k in range(min(4, n_notches)):
                        nx = -win_lx * 0.35 + k * (win_lx * 0.70 / max(1, min(4, n_notches) - 1)) if n_notches > 1 else 0.0
                        cutters.append(Part.makeBox(0.7, groove_d + 3.5, flange_t + 1.0, FreeCAD.Vector(nx, W * 0.5 - groove_d - 2.5, T - flange_t - 0.5)))

                    spool = base.cut(Part.makeCompound(cutters))

                    # 窓内部に針先を掛ける丸ピンを追加
                    n_pins = max(2, min(5, n_notches // 2 + 1))
                    for i in range(n_pins if has_window else 0):
                        px = -win_lx * 0.34 + i * (win_lx * 0.68 / float(max(1, n_pins - 1)))
                        pin = Part.makeCylinder(1.3, win_ly + 4.0, FreeCAD.Vector(px, -win_ly * 0.5 - 2.0, T * 0.5), FreeCAD.Vector(0.0, 1.0, 0.0))
                        spool = spool.fuse(pin)

                    obj_name = "ShikakeMaki_HType"
                else:
                    # 丸型リーダースプール
                    R_out = size * 0.5
                    R_core = min(R_out - 6.0, max(12.0, W * 0.5))
                    R_bore = max(5.0, R_core * 0.48)
                    flange_t = max(1.8, min(3.2, T * 0.20))

                    bot_flange = Part.makeCylinder(R_out, flange_t)
                    top_flange = Part.makeCylinder(R_out, flange_t, FreeCAD.Vector(0.0, 0.0, T - flange_t))
                    hub = Part.makeCylinder(R_core, T)
                    spool = bot_flange.fuse(top_flange).fuse(hub)

                    # スタッカブル連結リング段差
                    if s_type == 2:
                        lip = Part.makeCylinder(R_bore + 2.4, 2.0, FreeCAD.Vector(0.0, 0.0, T))
                        spool = spool.fuse(lip)
                        recess = Part.makeCylinder(R_bore + 2.65, 2.2, FreeCAD.Vector(0.0, 0.0, -0.1))
                        spool = spool.cut(recess)

                    cutters = [Part.makeCylinder(R_bore, T + 10.0, FreeCAD.Vector(0.0, 0.0, -3.0))]

                    # 軽量化スポーク丸穴（6箇所）
                    spoke_r = min((R_core - R_bore) * 0.28, 7.0)
                    if spoke_r >= 2.2:
                        rad_sp = 0.55 * (R_core + R_bore)
                        for i in range(6):
                            ang = math.radians(i * 60.0)
                            cutters.append(Part.makeCylinder(spoke_r, T + 6.0, FreeCAD.Vector(rad_sp * math.cos(ang), rad_sp * math.sin(ang), -2.0)))

                    # 上フランジ外周の糸止めスリット群
                    for i in range(n_notches):
                        ang_deg = (360.0 / float(n_notches)) * i
                        slit = Part.makeBox(6.5, 0.65, flange_t + 2.0, FreeCAD.Vector(R_out - 5.5, -0.325, T - flange_t - 0.5))
                        slit.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), ang_deg)
                        cutters.append(slit)

                    spool = spool.cut(Part.makeCompound(cutters))
                    obj_name = "LineSpool_Stackable" if s_type == 2 else "LineSpool_Round"

                obj = doc.addObject("Part::Feature", obj_name)
                obj.Shape = spool
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.28, 0.68, 0.52)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeLineSpool error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('仕掛け巻き生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeLineSpool", Tool_MakeLineSpool())
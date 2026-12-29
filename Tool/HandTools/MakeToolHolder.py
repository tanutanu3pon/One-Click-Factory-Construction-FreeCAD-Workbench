# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeToolHolder.py
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language


def _exec_dialog(dlg):
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class ToolHolderDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(ToolHolderDialog, self).__init__(parent)
        self.setWindowTitle("ビット・六角レンチ・工具スタンドの設計")
        self.resize(430, 340)
        layout = QtWidgets.QFormLayout(self)

        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems([
            "ひな壇式 六角ビットスタンド (6.35mm標準ビット収納)",
            "L型六角棒レンチ9本組スタンド (1.5?10mm規格セット)",
            "壁掛けドライバー＆プライヤーホルダー (ビス穴固定式)",
        ])

        self.spin_cols = QtWidgets.QSpinBox()
        self.spin_cols.setRange(3, 16)
        self.spin_cols.setValue(8)
        self.spin_cols.setSuffix(" 列")

        self.spin_rows = QtWidgets.QSpinBox()
        self.spin_rows.setRange(1, 6)
        self.spin_rows.setValue(3)
        self.spin_rows.setSuffix(" 段")

        self.spin_clr = QtWidgets.QDoubleSpinBox()
        self.spin_clr.setRange(0.10, 0.60)
        self.spin_clr.setSingleStep(0.05)
        self.spin_clr.setValue(0.28)
        self.spin_clr.setSuffix(" mm")

        layout.addRow("スタンド形式:", self.combo_mode)
        layout.addRow("横の収納列数:", self.spin_cols)
        layout.addRow("奥行き段数 (ひな壇):", self.spin_rows)
        layout.addRow("差し込み穴クリアランス:", self.spin_clr)

        self.combo_mode.currentIndexChanged.connect(self._sync_ui)
        self._sync_ui(0)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _sync_ui(self, idx):
        self.spin_cols.setEnabled(idx != 1)
        self.spin_rows.setEnabled(idx == 0)

    def get_values(self):
        return {
            "mode": self.combo_mode.currentIndex(),
            "cols": int(self.spin_cols.value()),
            "rows": int(self.spin_rows.value()),
            "clr": float(self.spin_clr.value()),
        }


class Tool_MakeToolHolder:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "tool_holder.png", "tool_holder.jpg", fallback="jig.png"),
            "MenuText": "ビット・六角レンチスタンド作成",
            "ToolTip": "6.35mmビットの階段トレイ・L型六角棒レンチ9本スタンド・壁掛けドライバーラックを生成します",
        }

    def _hex_prism(self, cx, cy, z0, h, af):
        r = af / math.sqrt(3.0)
        pts = [
            FreeCAD.Vector(cx + r * math.cos(math.radians(60.0 * i)), cy + r * math.sin(math.radians(60.0 * i)), z0)
            for i in range(6)
        ]
        pts.append(pts[0])
        return Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, h))

    def Activated(self):
        lang = get_language()
        dlg = ToolHolderDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        mode = v["mode"]
        clr = v["clr"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateToolHolder")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ビット・六角レンチスタンド作成", lang),
                    initial_text=translate_text("スタンドベースと収納ポケットを加工中...", lang),
                )

                if mode == 0:
                    cols, rows = v["cols"], v["rows"]
                    pitch = 11.5
                    lx = cols * pitch + 8.0
                    row_d = 12.5
                    base_h = 16.0
                    step_h = 4.5
                    holder = None
                    af = 6.35 + clr

                    for r_i in range(rows):
                        hz = base_h + r_i * step_h
                        y0 = r_i * row_d
                        tier = Part.makeBox(lx, row_d + 0.5, hz, FreeCAD.Vector(0.0, y0, 0.0))
                        holder = tier if holder is None else holder.fuse(tier)

                    for r_i in range(rows):
                        hz = base_h + r_i * step_h
                        cy = (r_i + 0.5) * row_d
                        for c_i in range(cols):
                            cx = 4.0 + (c_i + 0.5) * pitch
                            holder = holder.cut(self._hex_prism(cx, cy, hz - 12.0, 14.0, af))
                            # 底のゴミ抜け・押し出し小穴
                            holder = holder.cut(Part.makeCylinder(1.6, hz + 2.0, FreeCAD.Vector(cx, cy, -1.0)))
                    nm = f"HexBitStand_{cols}x{rows}"

                elif mode == 1:
                    # ミリ規格L型六角レンチ9本組 (1.5 / 2 / 2.5 / 3 / 4 / 5 / 6 / 8 / 10 mm)
                    sizes = [1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0]
                    xs = []
                    cur_x = 9.0
                    for s in sizes:
                        xs.append(cur_x)
                        cur_x += s + 7.5
                    lx = xs[-1] + 13.0
                    ly = 32.0
                    hz = 30.0

                    # 大サイズ側が高くなるスマートな傾斜トップ
                    pts = [
                        FreeCAD.Vector(0.0, 0.0, 16.0),
                        FreeCAD.Vector(lx, 0.0, hz),
                        FreeCAD.Vector(lx, 0.0, 0.0),
                        FreeCAD.Vector(0.0, 0.0, 0.0),
                        FreeCAD.Vector(0.0, 0.0, 16.0),
                    ]
                    holder = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, ly, 0.0))

                    for cx, s in zip(xs, sizes):
                        z_top_loc = 16.0 + (hz - 16.0) * (cx / lx)
                        depth = min(z_top_loc - 3.5, max(11.0, s * 2.2))
                        holder = holder.cut(self._hex_prism(cx, ly * 0.5, z_top_loc - depth, depth + 6.0, s + clr))
                    nm = "AllenKeyStand_9pc"

                else:
                    # 壁掛けドライバー＆ツールラック
                    cols = v["cols"]
                    pitch = 26.0
                    lx = cols * pitch + 20.0
                    depth_y = 34.0
                    shelf_t = 7.0
                    back_h = 34.0

                    shelf = Part.makeBox(lx, depth_y, shelf_t)
                    back = Part.makeBox(lx, 6.0, back_h, FreeCAD.Vector(0.0, depth_y - 6.0, 0.0))
                    holder = shelf.fuse(back)

                    for i in range(cols):
                        cx = 10.0 + (i + 0.5) * pitch
                        cy = (depth_y - 6.0) * 0.5
                        r_hole = 5.5 if (i % 3 != 2) else 7.5
                        slit_w = r_hole * 1.15
                        holder = holder.cut(Part.makeCylinder(r_hole, shelf_t + 2.0, FreeCAD.Vector(cx, cy, -1.0)))
                        holder = holder.cut(Part.makeBox(slit_w, cy + 2.0, shelf_t + 2.0, FreeCAD.Vector(cx - slit_w * 0.5, -2.0, -1.0)))

                    for sx in (14.0, lx - 14.0):
                        holder = holder.cut(
                            Part.makeCylinder(2.3, 16.0, FreeCAD.Vector(sx, depth_y - 10.0, back_h - 11.0), FreeCAD.Vector(0.0, 1.0, 0.0))
                        )
                    nm = f"WallToolRack_{cols}Slot"

                obj = doc.addObject("Part::Feature", nm)
                obj.Shape = holder
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.24, 0.30, 0.38)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeToolHolder error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ツールスタンド生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeToolHolder", Tool_MakeToolHolder())
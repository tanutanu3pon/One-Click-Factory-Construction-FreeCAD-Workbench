# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeSpoolHolder.py
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts


def _exec_dialog(dlg):
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class SpoolHolderDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(SpoolHolderDialog, self).__init__(parent)
        self.setWindowTitle("低抵抗スプールホルダーの設計")
        self.resize(420, 320)
        layout = QtWidgets.QFormLayout(self)

        self.spin_spool_w = QtWidgets.QDoubleSpinBox()
        self.spin_spool_w.setRange(40.0, 120.0)
        self.spin_spool_w.setValue(72.0)
        self.spin_spool_w.setSuffix(" mm")

        self.spin_brg_od = QtWidgets.QDoubleSpinBox()
        self.spin_brg_od.setRange(12.0, 32.0)
        self.spin_brg_od.setValue(22.0)
        self.spin_brg_od.setSuffix(" mm")

        self.spin_brg_id = QtWidgets.QDoubleSpinBox()
        self.spin_brg_id.setRange(4.0, 14.0)
        self.spin_brg_id.setValue(8.0)
        self.spin_brg_id.setSuffix(" mm")

        self.spin_brg_w = QtWidgets.QDoubleSpinBox()
        self.spin_brg_w.setRange(4.0, 12.0)
        self.spin_brg_w.setValue(7.0)
        self.spin_brg_w.setSuffix(" mm")

        self.spin_span = QtWidgets.QDoubleSpinBox()
        self.spin_span.setRange(70.0, 150.0)
        self.spin_span.setValue(100.0)
        self.spin_span.setSuffix(" mm")

        layout.addRow("対応スプール最大幅:", self.spin_spool_w)
        layout.addRow("ベアリング外径 (608=22):", self.spin_brg_od)
        layout.addRow("ベアリング内径 (608=8):", self.spin_brg_id)
        layout.addRow("ベアリング厚み (608=7):", self.spin_brg_w)
        layout.addRow("前後ローラー軸間距離:", self.spin_span)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "sw": float(self.spin_spool_w.value()),
            "od": float(self.spin_brg_od.value()),
            "id": float(self.spin_brg_id.value()),
            "bw": float(self.spin_brg_w.value()),
            "span": float(self.spin_span.value()),
        }


class Tool_MakeSpoolHolder:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "spool_holder.png", "spool_holder.jpg", fallback="jig.png"),
            "MenuText": "スプールホルダー作成",
            "ToolTip": "608ベアリング4個でスプールを滑らかに回転させる卓上ローラー台座と軸ピンを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = SpoolHolderDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        sw = v["sw"]
        od = v["od"]
        bid = v["id"]
        bw = v["bw"]
        span = v["span"]

        wall = 6.0
        base_t = 6.0
        in_w = sw + 10.0
        out_w = in_w + wall * 2.0
        total_l = span + od + 18.0
        axle_z = base_t + od * 0.5 + 3.0
        post_h = axle_z + bid * 0.5 + 7.5
        pocket_w = bw + 1.4

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateSpoolHolder")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("スプールホルダー作成", lang),
                    initial_text=translate_text("ベースフレームとベアリングポケットを成形中...", lang),
                )

                base = Part.makeBox(total_l, out_w, base_t, FreeCAD.Vector(-total_l * 0.5, -out_w * 0.5, 0.0))
                # 中央の軽量化窓（左右レール＋前後ブリッジを残す）
                win_l = span - od - 8.0
                win_w = in_w - 16.0
                if win_l > 16.0 and win_w > 16.0:
                    base = base.cut(Part.makeBox(win_l, win_w, base_t + 2.0, FreeCAD.Vector(-win_l * 0.5, -win_w * 0.5, -1.0)))

                # 左右の脱輪防止ガイド壁＋ベアリング支持クレードル
                side_thick = wall + pocket_w + 5.0
                for sy in (-1.0, 1.0):
                    y0 = (-out_w * 0.5) if sy < 0 else (out_w * 0.5 - side_thick)
                    rail = Part.makeBox(total_l, side_thick, post_h, FreeCAD.Vector(-total_l * 0.5, y0, 0.0))
                    # 中央の低い逃げカット
                    mid_l = span - od - 4.0
                    if mid_l > 10.0:
                        rail = rail.cut(Part.makeBox(mid_l, side_thick + 2.0, post_h, FreeCAD.Vector(-mid_l * 0.5, y0 - 1.0, base_t + 5.0)))
                    base = base.fuse(rail)

                # 4箇所のベアリング収納スリット＆軸圧入穴
                for sx in (-span * 0.5, span * 0.5):
                    for sy in (-1.0, 1.0):
                        y_in_p = (-out_w * 0.5 + wall) if sy < 0 else (out_w * 0.5 - wall - pocket_w)
                        pock = Part.makeBox(od + 2.4, pocket_w, post_h, FreeCAD.Vector(sx - (od * 0.5 + 1.2), y_in_p, base_t + 1.5))
                        hole = Part.makeCylinder(
                            (bid + 0.20) * 0.5, side_thick + 4.0,
                            FreeCAD.Vector(sx, (-out_w * 0.5 - 2.0) if sy < 0 else (out_w * 0.5 - side_thick - 2.0), axle_z),
                            FreeCAD.Vector(0.0, 1.0, 0.0),
                        )
                        base = base.cut(pock).cut(hole)

                bar.update(75, translate_text("ベアリング軸ピン4本を生成中...", lang))
                pin_len = side_thick + 1.0
                pin_r = (bid - 0.15) * 0.5
                pins = []
                for i in range(4):
                    px = -total_l * 0.5 + 14.0 + i * (bid + 10.0)
                    py = out_w * 0.5 + 18.0
                    flange = Part.makeCylinder(pin_r + 2.2, 2.2, FreeCAD.Vector(px, py, 0.0))
                    shaft = Part.makeCylinder(pin_r, pin_len, FreeCAD.Vector(px, py, 0.0))
                    pins.append(flange.fuse(shaft))

                o_base = doc.addObject("Part::Feature", "SpoolHolder_Base")
                o_base.Shape = base
                o_pins = doc.addObject("Part::Feature", "SpoolHolder_AxlePins")
                o_pins.Shape = Part.makeCompound(pins)

                for o, col in ((o_base, (0.22, 0.30, 0.40)), (o_pins, (0.90, 0.42, 0.16))):
                    if hasattr(o, "ViewObject") and o.ViewObject:
                        o.ViewObject.ShapeColor = col
                        o.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "スプールホルダー")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSpoolHolder error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('スプールホルダー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeSpoolHolder", Tool_MakeSpoolHolder())
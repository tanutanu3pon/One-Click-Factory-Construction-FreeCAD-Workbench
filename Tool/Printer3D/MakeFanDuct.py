# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeFanDuct.py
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


class FanDuctDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(FanDuctDialog, self).__init__(parent)
        self.setWindowTitle("パーツ冷却ファンダクトの設計")
        self.resize(430, 340)
        layout = QtWidgets.QFormLayout(self)

        self.combo_fan = QtWidgets.QComboBox()
        self.combo_fan.addItems([
            "5015 ブロワーファン用 (吹き出し口 20×15 mm)",
            "4010 ブロワーファン用 (吹き出し口 17×10 mm)",
            "4010 軸流ファン用 (32mmピッチ4穴フランジ)",
        ])

        self.spin_reach = QtWidgets.QDoubleSpinBox()
        self.spin_reach.setRange(18.0, 75.0)
        self.spin_reach.setValue(36.0)
        self.spin_reach.setSuffix(" mm")

        self.spin_drop = QtWidgets.QDoubleSpinBox()
        self.spin_drop.setRange(8.0, 50.0)
        self.spin_drop.setValue(22.0)
        self.spin_drop.setSuffix(" mm")

        self.spin_out_w = QtWidgets.QDoubleSpinBox()
        self.spin_out_w.setRange(6.0, 26.0)
        self.spin_out_w.setValue(14.0)
        self.spin_out_w.setSuffix(" mm")

        self.spin_out_h = QtWidgets.QDoubleSpinBox()
        self.spin_out_h.setRange(2.5, 10.0)
        self.spin_out_h.setSingleStep(0.5)
        self.spin_out_h.setValue(4.5)
        self.spin_out_h.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(1.2, 3.0)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setValue(1.8)
        self.spin_wall.setSuffix(" mm")

        layout.addRow("接続ファン規格:", self.combo_fan)
        layout.addRow("ノズルまでの水平距離 (X):", self.spin_reach)
        layout.addRow("ノズル先端までの降下量 (Z):", self.spin_drop)
        layout.addRow("吹き出しノズル幅:", self.spin_out_w)
        layout.addRow("吹き出しノズル開口高:", self.spin_out_h)
        layout.addRow("ダクト肉厚:", self.spin_wall)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "fan": self.combo_fan.currentIndex(),
            "reach": float(self.spin_reach.value()),
            "drop": float(self.spin_drop.value()),
            "out_w": float(self.spin_out_w.value()),
            "out_h": float(self.spin_out_h.value()),
            "wall": float(self.spin_wall.value()),
        }


class Tool_MakeFanDuct:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "fan_duct.png", "fan_duct.jpg", fallback="jig.png"),
            "MenuText": "ホットエンド冷却ダクト作成",
            "ToolTip": "5015/4010ファンから造形ノズル先端へ風を集束させる冷却ダクトシュラウドを生成します",
        }

    def _rect_wire(self, cx, cy, z, w, h, rot_y_deg=0.0, corner=0.0):
        hw, hh = w * 0.5, h * 0.5
        pts = [
            FreeCAD.Vector(-hh, -hw, 0.0),
            FreeCAD.Vector(hh, -hw, 0.0),
            FreeCAD.Vector(hh, hw, 0.0),
            FreeCAD.Vector(-hh, hw, 0.0),
            FreeCAD.Vector(-hh, -hw, 0.0),
        ]
        if corner > 0.0:        # 角を落とした八角形
            c = min(hw, hh) * corner
            pts = [FreeCAD.Vector(x, y, 0.0) for x, y in (
                (-hh + c, -hw), (hh - c, -hw), (hh, -hw + c), (hh, hw - c),
                (hh - c, hw), (-hh + c, hw), (-hh, hw - c), (-hh, -hw + c), (-hh + c, -hw))]
        wire = Part.makePolygon(pts)
        wire.Placement = FreeCAD.Placement(
            FreeCAD.Vector(cx, cy, z),
            FreeCAD.Rotation(FreeCAD.Vector(0.0, 1.0, 0.0), rot_y_deg),
        )
        return wire

    def Activated(self):
        lang = get_language()
        dlg = FanDuctDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        fan = v["fan"]
        reach = v["reach"]
        drop = v["drop"]
        ow = v["out_w"]
        oh = v["out_h"]
        wall = v["wall"]

        if fan == 0:
            in_w, in_h = 20.4, 15.4
        elif fan == 1:
            in_w, in_h = 17.4, 10.4
        else:
            in_w, in_h = 36.0, 36.0

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateFanDuct")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ホットエンド冷却ダクト作成", lang),
                    initial_text=translate_text("収束ノズル流路をロフト成形中...", lang),
                )

                # Z=0 がファン接続口、Z=drop へ向かって +X 方向へ曲がりながら絞る（プリント時はZ=0がベッド接地）
                # 軸流ファンは、四隅の取付穴をふさがないように、入口を正八角形にする
                c0, c1, c2 = (0.5858, 0.3, 0.1) if fan == 2 else (0.0, 0.0, 0.0)
                w_out_list = [
                    self._rect_wire(0.0, 0.0, 0.0, in_w + wall * 2.0, in_h + wall * 2.0, 0.0, c0),
                    self._rect_wire(reach * 0.35, 0.0, drop * 0.48, (in_w + ow) * 0.5 + wall * 2.0, (in_h + oh) * 0.5 + wall * 2.0, 28.0, c1),
                    self._rect_wire(reach, 0.0, drop, ow + wall * 2.0, oh + wall * 2.0, 62.0, c2),
                ]
                w_in_list = [
                    self._rect_wire(0.0, 0.0, -1.5, in_w, in_h, 0.0, c0),
                    self._rect_wire(reach * 0.35, 0.0, drop * 0.48, (in_w + ow) * 0.5, (in_h + oh) * 0.5, 28.0, c1),
                    self._rect_wire(reach + 1.8, 0.0, drop + 1.0, ow, oh, 62.0, c2),
                ]

                outer_loft = Part.makeLoft(w_out_list, True, True)
                inner_loft = Part.makeLoft(w_in_list, True, True)
                duct = outer_loft.cut(inner_loft)

                if fan == 2:
                    # 4010軸流ファン用 40×40フランジ (32mmピッチ M3穴)
                    flange = Part.makeBox(40.0, 40.0, 3.6, FreeCAD.Vector(-20.0, -20.0, 0.0))
                    flange = flange.cut(Part.makeCylinder(18.5, 6.0, FreeCAD.Vector(0.0, 0.0, -1.0)))
                    for sx in (-16.0, 16.0):
                        for sy in (-16.0, 16.0):
                            flange = flange.cut(Part.makeCylinder(1.7, 6.0, FreeCAD.Vector(sx, sy, -1.0)))
                    duct = duct.fuse(flange).cut(inner_loft)
                else:
                    # ブロワー吹き出し口を差し込むカラー枠
                    collar = Part.makeBox(
                        in_h + wall * 2.0, in_w + wall * 2.0, 7.0,
                        FreeCAD.Vector(-(in_h * 0.5 + wall), -(in_w * 0.5 + wall), 0.0),
                    ).cut(Part.makeBox(in_h, in_w, 9.0, FreeCAD.Vector(-in_h * 0.5, -in_w * 0.5, -1.0)))
                    duct = duct.fuse(collar)

                obj = doc.addObject("Part::Feature", "Hotend_FanDuct")
                obj.Shape = duct
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.16, 0.56, 0.84)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeFanDuct error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('冷却ダクト生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeFanDuct", Tool_MakeFanDuct())
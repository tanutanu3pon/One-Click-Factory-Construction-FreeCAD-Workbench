# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeFilamentSplice.py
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


class FilamentSpliceDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(FilamentSpliceDialog, self).__init__(parent)
        self.setWindowTitle("フィラメント溶着スプライサー治具の設計")
        self.resize(420, 300)
        layout = QtWidgets.QFormLayout(self)

        self.combo_dia = QtWidgets.QComboBox()
        self.combo_dia.addItems(["1.75 mm フィラメント標準", "2.85 mm フィラメント"])

        self.spin_len = QtWidgets.QDoubleSpinBox()
        self.spin_len.setRange(55.0, 120.0)
        self.spin_len.setValue(78.0)
        self.spin_len.setSuffix(" mm")

        self.spin_gap = QtWidgets.QDoubleSpinBox()
        self.spin_gap.setRange(8.0, 26.0)
        self.spin_gap.setValue(14.0)
        self.spin_gap.setSuffix(" mm")

        self.spin_bolt = QtWidgets.QDoubleSpinBox()
        self.spin_bolt.setRange(2.5, 5.0)
        self.spin_bolt.setSingleStep(0.5)
        self.spin_bolt.setValue(3.0)
        self.spin_bolt.setSuffix(" mm")

        layout.addRow("フィラメント径:", self.combo_dia)
        layout.addRow("治具全長:", self.spin_len)
        layout.addRow("中央の加熱・溶着作業窓幅:", self.spin_gap)
        layout.addRow("締付ボルト径 (M3標準):", self.spin_bolt)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "fil_d": 1.75 if self.combo_dia.currentIndex() == 0 else 2.85,
            "L": float(self.spin_len.value()),
            "gap": float(self.spin_gap.value()),
            "bolt_d": float(self.spin_bolt.value()),
        }


class Tool_MakeFilamentSplice:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "filament_splice.png", "filament_splice.jpg", fallback="jig.png"),
            "MenuText": "フィラメントスプライサー治具作成",
            "ToolTip": "残糸同士を真っ直ぐ突き合わせて溶着・45°斜めカットできるクランプ治具を生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = FilamentSpliceDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        L = v["L"]
        W = 30.0
        H_base = 12.0
        H_cap = 8.0
        gap = v["gap"]
        fr = (v["fil_d"] + 0.15) * 0.5
        br = (v["bolt_d"] + 0.35) * 0.5

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateFilamentSplice")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("フィラメントスプライサー治具作成", lang),
                    initial_text=translate_text("位置決めV溝ベースと押さえクランプを成形中...", lang),
                )

                # 1. 下部ベースブロック（中央に溶着作業用の凹窓 ＋ 端部に45°カッターガイド）
                base = Part.makeBox(L, W, H_base, FreeCAD.Vector(-L * 0.5, -W * 0.5, 0.0))
                heat_win = Part.makeBox(gap, W + 4.0, H_base - 4.0, FreeCAD.Vector(-gap * 0.5, -W * 0.5 - 2.0, 4.0))
                fil_groove = Part.makeCylinder(fr, L + 4.0, FreeCAD.Vector(-L * 0.5 - 2.0, 0.0, H_base), FreeCAD.Vector(1.0, 0.0, 0.0))
                # 端部に45°先端カット用スリット (刃厚0.8mm)
                cut_45 = Part.makeBox(0.8, W * 0.65, H_base, FreeCAD.Vector(-0.4, -W * 0.325, 4.0))
                cut_45.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 45.0)
                cut_45.translate(FreeCAD.Vector(L * 0.5 - 8.5, 0.0, 0.0))

                base = base.cut(heat_win).cut(fil_groove).cut(cut_45)

                # ボルト穴4箇所（左右ブロックの各前後）
                bx_pos = (gap * 0.5 + (L * 0.5 - gap * 0.5) * 0.45)
                by_pos = W * 0.32
                for sx in (-bx_pos, bx_pos):
                    for sy in (-by_pos, by_pos):
                        base = base.cut(Part.makeCylinder(br, H_base + 4.0, FreeCAD.Vector(sx, sy, -2.0)))

                # 2. 左右の独立押さえクランプキャップ（平置き配置）
                cap_l = (L - gap) * 0.5 - 1.5
                caps = []
                for idx, sx_sign in enumerate((-1.0, 1.0)):
                    cap = Part.makeBox(cap_l, W, H_cap, FreeCAD.Vector(-cap_l * 0.5, -W * 0.5, 0.0))
                    # 上面(組付時は下面)にフィラメント押さえ溝
                    cap = cap.cut(Part.makeCylinder(fr * 0.85, cap_l + 4.0, FreeCAD.Vector(-cap_l * 0.5 - 2.0, 0.0, H_cap), FreeCAD.Vector(1.0, 0.0, 0.0)))
                    for sy in (-by_pos, by_pos):
                        cap = cap.cut(Part.makeCylinder(br, H_cap + 4.0, FreeCAD.Vector(0.0, sy, -2.0)))
                    cap.translate(FreeCAD.Vector(sx_sign * (cap_l * 0.5 + 4.0), W + 14.0, 0.0))
                    caps.append(cap)

                o_b = doc.addObject("Part::Feature", "FilamentSplicer_Base")
                o_b.Shape = base
                o_c = doc.addObject("Part::Feature", "FilamentSplicer_Clamps")
                o_c.Shape = Part.makeCompound(caps)

                for o, col in ((o_b, (0.24, 0.32, 0.42)), (o_c, (0.90, 0.45, 0.16))):
                    if hasattr(o, "ViewObject") and o.ViewObject:
                        o.ViewObject.ShapeColor = col
                        o.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "フィラメントスプライサー治具")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeFilamentSplice error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('スプライサー治具生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeFilamentSplice", Tool_MakeFilamentSplice())
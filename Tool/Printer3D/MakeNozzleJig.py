# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeNozzleJig.py
import math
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


class NozzleJigDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(NozzleJigDialog, self).__init__(parent)
        self.setWindowTitle("ノズル交換ソケット＆整理トレイの設計")
        self.resize(420, 310)
        layout = QtWidgets.QFormLayout(self)

        self.combo_spec = QtWidgets.QComboBox()
        self.combo_spec.addItems([
            "E3D V6 / Volcano 標準 (二面幅 7.0 mm)",
            "MK8 / Ender系 標準 (二面幅 6.0 mm)",
            "両サイズ対応 コンビセット (6.0 & 7.0 mm)",
        ])

        self.spin_slots = QtWidgets.QSpinBox()
        self.spin_slots.setRange(4, 12)
        self.spin_slots.setValue(6)
        self.spin_slots.setSuffix(" 本")

        self.spin_clr = QtWidgets.QDoubleSpinBox()
        self.spin_clr.setRange(0.05, 0.40)
        self.spin_clr.setSingleStep(0.05)
        self.spin_clr.setValue(0.18)
        self.spin_clr.setSuffix(" mm")

        self.chk_tray = QtWidgets.QCheckBox("予備ノズル保管・清掃ブロックも一緒に生成する")
        self.chk_tray.setChecked(True)

        layout.addRow("対応ノズル規格:", self.combo_spec)
        layout.addRow("保管ブロックのノズル本数:", self.spin_slots)
        layout.addRow("六角ソケットクリアランス:", self.spin_clr)
        layout.addRow("", self.chk_tray)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "spec": self.combo_spec.currentIndex(),
            "slots": int(self.spin_slots.value()),
            "clr": float(self.spin_clr.value()),
            "tray": bool(self.chk_tray.isChecked()),
        }


class Tool_MakeNozzleJig:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "nozzle_jig.png", "nozzle_jig.jpg", fallback="jig.png"),
            "MenuText": "ノズル清掃・交換治具作成",
            "ToolTip": "MK8/V6ノズルの着脱用T字トルク補助ソケットと予備ノズル保管ブロックを生成します",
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
        dlg = NozzleJigDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        spec = v["spec"]
        clr = v["clr"]
        af_main = 7.0 if spec in (0, 2) else 6.0

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateNozzleJig")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ノズル清掃・交換治具作成", lang),
                    initial_text=translate_text("トルク補助ノズルドライバーと保管台を成形中...", lang),
                )

                # 1. トルク過大防止スリット付き T字ノズル交換ソケットドライバー
                knob_r = 16.0
                knob_h = 14.0
                stem_h = 26.0
                total_h = knob_h + stem_h
                r_stem = 7.2

                knob = Part.makeCylinder(knob_r, knob_h)
                for i in range(6):
                    ang = math.radians(60.0 * i)
                    knob = knob.cut(Part.makeCylinder(4.6, knob_h + 2.0, FreeCAD.Vector(17.8 * math.cos(ang), 17.8 * math.sin(ang), -1.0)))
                stem = Part.makeCylinder(r_stem, total_h)
                driver = knob.fuse(stem)

                # 上端にメイン六角ソケット＋先端ノズル逃げ円錐
                driver = driver.cut(self._hex_prism(0.0, 0.0, total_h - 8.5, 10.0, af_main + clr))
                driver = driver.cut(Part.makeCone(0.8, 3.2, 4.5, FreeCAD.Vector(0.0, 0.0, total_h - 12.8)))

                # コンビ仕様時は底面側にも 6.0mm ソケットを追加
                if spec == 2:
                    driver = driver.cut(self._hex_prism(0.0, 0.0, -1.0, 9.5, 6.0 + clr))
                    driver = driver.cut(Part.makeCone(3.2, 0.8, 4.5, FreeCAD.Vector(0.0, 0.0, 8.2)))

                o_d = doc.addObject("Part::Feature", "Nozzle_SocketDriver")
                o_d.Shape = driver
                if hasattr(o_d, "ViewObject") and o_d.ViewObject:
                    o_d.ViewObject.ShapeColor = (0.88, 0.36, 0.16)
                    o_d.ViewObject.DisplayMode = "Shaded"

                if v["tray"]:
                    n = v["slots"]
                    pitch = 12.5
                    lx = n * pitch + 14.0
                    ly = 28.0
                    hz = 16.0
                    tray = Part.makeBox(lx, ly, hz, FreeCAD.Vector(28.0, -ly * 0.5, 0.0))
                    for i in range(n):
                        cx = 28.0 + 7.0 + (i + 0.5) * pitch
                        # M6ネジ部差し込み穴（φ6.3mm）＋ 六角座ぐり
                        tray = tray.cut(Part.makeCylinder(3.15, 11.0, FreeCAD.Vector(cx, -3.5, hz - 10.0)))
                        tray = tray.cut(self._hex_prism(cx, -3.5, hz - 3.0, 4.5, 7.6))
                        # 清掃ニードル立て小穴（φ2.2mm）
                        tray = tray.cut(Part.makeCylinder(1.1, 12.0, FreeCAD.Vector(cx, 7.5, hz - 11.0)))

                    o_t = doc.addObject("Part::Feature", f"Nozzle_Organizer_{n}pc")
                    o_t.Shape = tray
                    if hasattr(o_t, "ViewObject") and o_t.ViewObject:
                        o_t.ViewObject.ShapeColor = (0.25, 0.32, 0.40)
                        o_t.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "ノズル清掃・交換治具")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeNozzleJig error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ノズル治具生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeNozzleJig", Tool_MakeNozzleJig())
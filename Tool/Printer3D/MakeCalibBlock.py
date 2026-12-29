# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeCalibBlock.py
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


class CalibBlockDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CalibBlockDialog, self).__init__(parent)
        self.setWindowTitle("3Dプリンタ 総合キャリブレーションテスト片の設計")
        self.resize(440, 320)
        layout = QtWidgets.QFormLayout(self)

        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems([
            "オールインワン総合テスト片 (オーバーハング・ブリッジ・穴公差・糸引き)",
            "嵌合クリアランス検証ゲージ (0.10 ? 0.50 mm 可動ピン板)",
            "精密XYZ寸法キャリブレーションキューブ (壁厚＆穴径確認)",
        ])

        self.spin_base_t = QtWidgets.QDoubleSpinBox()
        self.spin_base_t.setRange(2.0, 6.0)
        self.spin_base_t.setSingleStep(0.5)
        self.spin_base_t.setValue(3.0)
        self.spin_base_t.setSuffix(" mm")

        self.spin_cube = QtWidgets.QDoubleSpinBox()
        self.spin_cube.setRange(15.0, 50.0)
        self.spin_cube.setValue(20.0)
        self.spin_cube.setSuffix(" mm")

        layout.addRow("テスト片の種類:", self.combo_mode)
        layout.addRow("ベースプレート厚:", self.spin_base_t)
        layout.addRow("XYZキューブ一辺長 (キューブ時):", self.spin_cube)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "mode": self.combo_mode.currentIndex(),
            "base_t": float(self.spin_base_t.value()),
            "cube_s": float(self.spin_cube.value()),
        }


class Tool_MakeCalibBlock:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "calib_block.png", "calib_block.jpg", fallback="jig.png"),
            "MenuText": "テスト片・キャリブレーション生成",
            "ToolTip": "オーバーハング角・ブリッジ・穴公差・糸引き・嵌合クリアランスを検証できるテスト片を生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = CalibBlockDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        mode = v["mode"]
        bt = v["base_t"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateCalibBlock")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("テスト片・キャリブレーション生成", lang),
                    initial_text=translate_text("キャリブレーション試験形状を構築中...", lang),
                )

                if mode == 0:
                    # 1. オールインワン総合テスト片 (76 × 48 mm)
                    lx, ly = 76.0, 48.0
                    test = Part.makeBox(lx, ly, bt)

                    # (A) オーバーハング角テスト (35°, 45°, 55°, 65° from vertical)
                    for idx, deg in enumerate((35.0, 45.0, 55.0, 65.0)):
                        y0 = 4.0 + idx * 10.5
                        h_ov = 13.0
                        dx = h_ov * math.tan(math.radians(deg))
                        pts = [
                            FreeCAD.Vector(4.0, 0.0, bt),
                            FreeCAD.Vector(10.0, 0.0, bt),
                            FreeCAD.Vector(10.0 + dx, 0.0, bt + h_ov),
                            FreeCAD.Vector(4.0 + dx, 0.0, bt + h_ov),
                            FreeCAD.Vector(4.0, 0.0, bt),
                        ]
                        ov = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 7.5, 0.0))
                        ov.translate(FreeCAD.Vector(0.0, y0, 0.0))
                        test = test.fuse(ov)

                    # (B) ブリッジテスト (スパン 10mm / 20mm)
                    for bx0, span in ((38.0, 10.0), (53.0, 20.0)):
                        p1 = Part.makeBox(3.0, 7.0, 12.0, FreeCAD.Vector(bx0, 4.0, bt))
                        p2 = Part.makeBox(3.0, 7.0, 12.0, FreeCAD.Vector(bx0 + span + 3.0, 4.0, bt))
                        beam = Part.makeBox(span + 6.0, 7.0, 1.8, FreeCAD.Vector(bx0, 4.0, bt + 10.2))
                        test = test.fuse(p1).fuse(p2).fuse(beam)

                    # (C) 糸引き（リトラクション）テスト用テーパー円錐タワー×4
                    for cx, cy in ((42.0, 20.0), (54.0, 20.0), (66.0, 20.0), (66.0, 32.0)):
                        test = test.fuse(Part.makeCone(2.6, 0.7, 16.0, FreeCAD.Vector(cx, cy, bt)))

                    # (D) 精密穴径公差テスト (φ2 / φ3 / φ4 / φ5 / φ6 / φ8 mm)
                    hx = 40.0
                    for d_hole in (2.0, 3.0, 4.0, 5.0, 6.0):
                        test = test.cut(Part.makeCylinder(d_hole * 0.5, bt + 4.0, FreeCAD.Vector(hx, 39.0, -1.0)))
                        hx += d_hole + 3.2

                    nm = "Calib_AllInOne"

                elif mode == 1:
                    # 2. プリントインプレース嵌合クリアランス検証ゲージ (0.10 / 0.15 / 0.20 / 0.30 / 0.40 mm)
                    gaps = [0.10, 0.15, 0.20, 0.30, 0.40]
                    pitch = 16.0
                    lx = len(gaps) * pitch + 10.0
                    ly = 22.0
                    hz = 7.0
                    plate = Part.makeBox(lx, ly, hz)
                    pins = []
                    r_pin = 4.6
                    for i, g in enumerate(gaps):
                        cx = 5.0 + (i + 0.5) * pitch
                        cy = ly * 0.5
                        plate = plate.cut(Part.makeCylinder(r_pin + g, hz + 2.0, FreeCAD.Vector(cx, cy, -1.0)))
                        # マイナスドライバーで回せるスリット付きテストピン
                        pin = Part.makeCylinder(r_pin, hz, FreeCAD.Vector(cx, cy, 0.0))
                        pin = pin.cut(Part.makeBox(r_pin * 1.6, 1.4, 2.2, FreeCAD.Vector(cx - r_pin * 0.8, cy - 0.7, hz - 2.0)))
                        pins.append(pin)
                    test = Part.makeCompound([plate] + pins)
                    nm = "Calib_ToleranceGauge"

                else:
                    # 3. 精密XYZ寸法確認キューブ (外寸S, 貫通穴S/2, 基準ノッチ)
                    S = v["cube_s"]
                    test = Part.makeBox(S, S, S)
                    test = test.cut(Part.makeCylinder(S * 0.25, S + 4.0, FreeCAD.Vector(S * 0.5, S * 0.5, -2.0)))
                    test = test.cut(Part.makeBox(S * 0.4, 1.4, 1.4, FreeCAD.Vector(S * 0.3, -0.2, S * 0.5)))
                    test = test.cut(Part.makeBox(1.4, S * 0.4, 1.4, FreeCAD.Vector(S - 1.2, S * 0.3, S * 0.5)))
                    nm = f"Calib_XYZCube_{int(S)}mm"

                obj = doc.addObject("Part::Feature", nm)
                obj.Shape = test
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.20, 0.60, 0.82)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeCalibBlock error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('テスト片生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCalibBlock", Tool_MakeCalibBlock())
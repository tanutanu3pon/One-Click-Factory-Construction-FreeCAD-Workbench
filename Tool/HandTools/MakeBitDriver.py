# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeBitDriver.py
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


class BitDriverDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BitDriverDialog, self).__init__(parent)
        self.setWindowTitle("六角ビットドライバーの設計")
        self.resize(430, 360)
        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "スタンダード縦溝エルゴグリップ",
            "スタビー型コンパクトグリップ (狭所用)",
            "T型ハイトルクハンドル",
        ])

        self.combo_bit = QtWidgets.QComboBox()
        self.combo_bit.addItems([
            "6.35 mm (1/4インチ標準六角ビット)",
            "4.0 mm (精密マイクロビット)",
        ])

        self.spin_grip_l = QtWidgets.QDoubleSpinBox()
        self.spin_grip_l.setRange(35.0, 150.0)
        self.spin_grip_l.setValue(92.0)
        self.spin_grip_l.setSuffix(" mm")

        self.spin_grip_d = QtWidgets.QDoubleSpinBox()
        self.spin_grip_d.setRange(16.0, 50.0)
        self.spin_grip_d.setValue(30.0)
        self.spin_grip_d.setSuffix(" mm")

        self.spin_neck_l = QtWidgets.QDoubleSpinBox()
        self.spin_neck_l.setRange(12.0, 80.0)
        self.spin_neck_l.setValue(22.0)
        self.spin_neck_l.setSuffix(" mm")

        self.spin_mag_d = QtWidgets.QDoubleSpinBox()
        self.spin_mag_d.setRange(0.0, 10.5)
        self.spin_mag_d.setSingleStep(0.5)
        self.spin_mag_d.setValue(6.2)
        self.spin_mag_d.setSuffix(" mm")

        self.spin_clr = QtWidgets.QDoubleSpinBox()
        self.spin_clr.setRange(0.05, 0.45)
        self.spin_clr.setSingleStep(0.05)
        self.spin_clr.setValue(0.15)
        self.spin_clr.setSuffix(" mm")

        layout.addRow("グリップ形状:", self.combo_style)
        layout.addRow("対応ビット規格:", self.combo_bit)
        layout.addRow("グリップ長 / Tバー幅:", self.spin_grip_l)
        layout.addRow("グリップ外径:", self.spin_grip_d)
        layout.addRow("ビットホルダー首長:", self.spin_neck_l)
        layout.addRow("底面ネオジム磁石穴径 (0=なし):", self.spin_mag_d)
        layout.addRow("ビット嵌合クリアランス:", self.spin_clr)

        self.combo_style.currentIndexChanged.connect(self._on_style)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _on_style(self, idx):
        if idx == 0:
            self.spin_grip_l.setValue(92.0)
            self.spin_grip_d.setValue(30.0)
        elif idx == 1:
            self.spin_grip_l.setValue(46.0)
            self.spin_grip_d.setValue(34.0)
        else:
            self.spin_grip_l.setValue(88.0)
            self.spin_grip_d.setValue(22.0)

    def get_values(self):
        return {
            "style": self.combo_style.currentIndex(),
            "bit_af": 6.35 if self.combo_bit.currentIndex() == 0 else 4.0,
            "grip_l": float(self.spin_grip_l.value()),
            "grip_d": float(self.spin_grip_d.value()),
            "neck_l": float(self.spin_neck_l.value()),
            "mag_d": float(self.spin_mag_d.value()),
            "clr": float(self.spin_clr.value()),
        }


class Tool_MakeBitDriver:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "bit_driver.png", "bit_driver.jpg", fallback="jig.png"),
            "MenuText": "六角ビットドライバー作成",
            "ToolTip": "市販の6.35mm/4mm六角ビットと磁石を装着できるドライバーハンドルを生成します",
        }

    def _hex_prism(self, z0, h, af):
        r = af / math.sqrt(3.0)
        pts = [
            FreeCAD.Vector(r * math.cos(math.radians(60.0 * i)), r * math.sin(math.radians(60.0 * i)), z0)
            for i in range(6)
        ]
        pts.append(pts[0])
        return Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, h))

    def Activated(self):
        lang = get_language()
        dlg = BitDriverDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        style = v["style"]
        af = v["bit_af"] + v["clr"]
        gl = v["grip_l"]
        rg = v["grip_d"] * 0.5
        nl = v["neck_l"]
        r_boss = max(af / math.sqrt(3.0) + 3.2, 7.0 if v["bit_af"] > 5.0 else 5.2)

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateBitDriver")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("六角ビットドライバー作成", lang),
                    initial_text=translate_text("グリップ本体を成形中...", lang),
                )

                if style in (0, 1):
                    total_h = gl + nl
                    pts = [
                        FreeCAD.Vector(0.0, 0.0, 0.0),
                        FreeCAD.Vector(rg * 0.62, 0.0, 0.0),
                        FreeCAD.Vector(rg * 0.92, 0.0, gl * 0.14),
                        FreeCAD.Vector(rg, 0.0, gl * 0.44),
                        FreeCAD.Vector(rg * 0.72, 0.0, gl * 0.84),
                        FreeCAD.Vector(max(r_boss + 2.2, rg * 0.82), 0.0, gl),
                        FreeCAD.Vector(r_boss, 0.0, total_h),
                        FreeCAD.Vector(0.0, 0.0, total_h),
                    ]
                    bs = Part.BSplineCurve()
                    bs.interpolate(pts[1:5])
                    wire = Part.Wire([
                        Part.makeLine(pts[0], pts[1]),
                        bs.toShape(),
                        Part.makeLine(pts[4], pts[5]),
                        Part.makeLine(pts[5], pts[6]),
                        Part.makeLine(pts[6], pts[7]),
                        Part.makeLine(pts[7], pts[0]),
                    ])
                    driver = Part.Face(wire).revolve(
                        FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0
                    )

                    # 6本の縦溝フルートカット
                    flute_r = rg * 0.28
                    flute_dist = rg + flute_r * 0.48
                    for i in range(6):
                        ang = math.radians(60.0 * i)
                        fc = Part.makeCylinder(
                            flute_r, gl * 0.66,
                            FreeCAD.Vector(flute_dist * math.cos(ang), flute_dist * math.sin(ang), gl * 0.12),
                        )
                        bs1 = Part.makeSphere(flute_r, FreeCAD.Vector(flute_dist * math.cos(ang), flute_dist * math.sin(ang), gl * 0.12))
                        bs2 = Part.makeSphere(flute_r, FreeCAD.Vector(flute_dist * math.cos(ang), flute_dist * math.sin(ang), gl * 0.78))
                        driver = driver.cut(fc.fuse(bs1).fuse(bs2))
                else:
                    # T型ハンドル（ベッド接地面をフラットカット）
                    r_bar = rg
                    total_h = r_bar * 1.85 + nl
                    bar_cyl = Part.makeCylinder(
                        r_bar, gl,
                        FreeCAD.Vector(-gl * 0.5, 0.0, r_bar * 0.85),
                        FreeCAD.Vector(1.0, 0.0, 0.0),
                    )
                    e1 = Part.makeSphere(r_bar, FreeCAD.Vector(-gl * 0.5, 0.0, r_bar * 0.85))
                    e2 = Part.makeSphere(r_bar, FreeCAD.Vector(gl * 0.5, 0.0, r_bar * 0.85))
                    stem = Part.makeCone(max(r_bar * 0.95, r_boss + 1.5), r_boss, total_h - r_bar * 0.85, FreeCAD.Vector(0.0, 0.0, r_bar * 0.85))
                    driver = bar_cyl.fuse(e1).fuse(e2).fuse(stem)
                    flat_cut = Part.makeBox(gl * 2.0, r_bar * 4.0, r_bar, FreeCAD.Vector(-gl, -r_bar * 2.0, -r_bar))
                    driver = driver.cut(flat_cut)

                bar.update(70, translate_text("六角ビット穴とマグネット室を加工中...", lang))
                sock_depth = 12.0 if v["bit_af"] > 5.0 else 9.0
                driver = driver.cut(self._hex_prism(total_h - sock_depth, sock_depth + 2.0, af))

                if v["mag_d"] >= 2.0:
                    mag_r = min((v["mag_d"] + 0.15) * 0.5, r_boss - 1.6)
                    if mag_r > 1.0:
                        mag_hole = Part.makeCylinder(
                            mag_r, 3.6, FreeCAD.Vector(0.0, 0.0, total_h - sock_depth - 3.2)
                        )
                        driver = driver.cut(mag_hole)

                obj = doc.addObject("Part::Feature", "HexBit_Driver")
                obj.Shape = driver
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.86, 0.24, 0.20)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeBitDriver error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ドライバー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeBitDriver", Tool_MakeBitDriver())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeVBlock.py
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


def _make_knuckle_screw(length, r_min, r_maj, pitch=3.5, z0=0.0):
    n_z = max(10, int((length / pitch) * 6) + 2)
    n_th = 22
    dr = r_maj - r_min
    wires = []
    for iz in range(n_z + 1):
        z_rel = (length * iz) / float(n_z)
        taper = min(1.0, z_rel / (pitch * 0.6), (length - z_rel) / (pitch * 0.6))
        amp = dr * max(0.0, taper)
        phase_z = (2.0 * math.pi * z_rel) / pitch
        pts = []
        for k in range(n_th):
            th = (2.0 * math.pi * k) / float(n_th)
            f = max(0.0, min(1.0, 0.5 + 0.72 * math.cos(th - phase_z)))
            r = r_min + amp * f
            pts.append(FreeCAD.Vector(r * math.cos(th), r * math.sin(th), z0 + z_rel))
        pts.append(pts[0])
        wires.append(Part.makePolygon(pts))
    return Part.makeLoft(wires, True, True)


class VBlockDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(VBlockDialog, self).__init__(parent)
        self.setWindowTitle("精密90° Vブロック＆固定クランプの設計")
        self.resize(430, 320)
        layout = QtWidgets.QFormLayout(self)

        self.spin_l = QtWidgets.QDoubleSpinBox()
        self.spin_l.setRange(35.0, 180.0)
        self.spin_l.setValue(65.0)
        self.spin_l.setSuffix(" mm")

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(32.0, 120.0)
        self.spin_w.setValue(50.0)
        self.spin_w.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(25.0, 100.0)
        self.spin_h.setValue(40.0)
        self.spin_h.setSuffix(" mm")

        self.chk_clamp = QtWidgets.QCheckBox("丸棒固定用のU字クランプヨーク＆押しネジも生成する")
        self.chk_clamp.setChecked(True)

        layout.addRow("ブロック全長 (L):", self.spin_l)
        layout.addRow("ブロック幅 (W):", self.spin_w)
        layout.addRow("ブロック高さ (H):", self.spin_h)
        layout.addRow("", self.chk_clamp)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "L": float(self.spin_l.value()),
            "W": float(self.spin_w.value()),
            "H": float(self.spin_h.value()),
            "with_clamp": bool(self.chk_clamp.isChecked()),
        }


class Tool_MakeVBlock:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "v_block.png", "v_block.jpg", fallback="jig.png"),
            "MenuText": "パイプ・丸棒Vブロック作成",
            "ToolTip": "丸棒やパイプの穴あけ・切断時に転がりを防ぐ90° V溝ブロックと押さえクランプを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = VBlockDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        L, W, H = v["L"], v["W"], v["H"]
        v_half = W * 0.36
        slot_d = 5.0
        slot_h = 8.0
        slot_z = H * 0.36

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateVBlock")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("パイプ・丸棒Vブロック作成", lang),
                    initial_text=translate_text("90° V溝ブロックと側面クランプ溝を成形中...", lang),
                )

                block = Part.makeBox(L, W, H, FreeCAD.Vector(0.0, -W * 0.5, 0.0))

                # 上面90° V溝 ＋ 底の逃げスリット
                v_pts = [
                    FreeCAD.Vector(-1.0, -v_half - 1.0, H + 1.0),
                    FreeCAD.Vector(-1.0, 0.0, H - v_half),
                    FreeCAD.Vector(-1.0, v_half + 1.0, H + 1.0),
                    FreeCAD.Vector(-1.0, -v_half - 1.0, H + 1.0),
                ]
                v_cut = Part.Face(Part.makePolygon(v_pts)).extrude(FreeCAD.Vector(L + 2.0, 0.0, 0.0))
                relief = Part.makeBox(L + 2.0, 3.0, 3.0, FreeCAD.Vector(-1.0, -1.5, H - v_half - 1.5))
                drill_escape = Part.makeCylinder(4.5, H + 4.0, FreeCAD.Vector(L * 0.5, 0.0, -2.0))
                block = block.cut(v_cut).cut(relief).cut(drill_escape)

                # 左右側面のクランプ爪掛け溝
                for sy in (-1.0, 1.0):
                    y0 = (-W * 0.5 - 1.0) if sy < 0 else (W * 0.5 - slot_d)
                    sc = Part.makeBox(L + 2.0, slot_d + 1.0, slot_h, FreeCAD.Vector(-1.0, y0, slot_z))
                    block = block.cut(sc)

                o_b = doc.addObject("Part::Feature", "VBlock_90deg")
                o_b.Shape = block
                if hasattr(o_b, "ViewObject") and o_b.ViewObject:
                    o_b.ViewObject.ShapeColor = (0.28, 0.34, 0.42)
                    o_b.ViewObject.DisplayMode = "Shaded"

                if v["with_clamp"]:
                    bar.update(65, translate_text("U字クランプヨークと押しネジを生成中...", lang))
                    yoke_t = min(18.0, L * 0.35)
                    wall = 7.5
                    in_half = W * 0.5 + 0.4
                    out_half = in_half + wall
                    top_in_y = H - slot_z + W * 0.52
                    top_out_y = top_in_y + 14.0
                    claw_h = slot_h - 0.6

                    # XY平面に寝かせて Z=0..yoke_t で一体押し出し（サポート不要・高強度）
                    y_pts = [
                        FreeCAD.Vector(-out_half, 0.0, 0.0),
                        FreeCAD.Vector(-in_half + slot_d - 0.4, 0.0, 0.0),
                        FreeCAD.Vector(-in_half + slot_d - 0.4, claw_h, 0.0),
                        FreeCAD.Vector(-in_half, claw_h, 0.0),
                        FreeCAD.Vector(-in_half, top_in_y, 0.0),
                        FreeCAD.Vector(in_half, top_in_y, 0.0),
                        FreeCAD.Vector(in_half, claw_h, 0.0),
                        FreeCAD.Vector(in_half - slot_d + 0.4, claw_h, 0.0),
                        FreeCAD.Vector(in_half - slot_d + 0.4, 0.0, 0.0),
                        FreeCAD.Vector(out_half, 0.0, 0.0),
                        FreeCAD.Vector(out_half, top_out_y, 0.0),
                        FreeCAD.Vector(-out_half, top_out_y, 0.0),
                        FreeCAD.Vector(-out_half, 0.0, 0.0),
                    ]
                    yoke = Part.Face(Part.makePolygon(y_pts)).extrude(FreeCAD.Vector(0.0, 0.0, yoke_t))

                    r_maj, r_min = 6.0, 4.9
                    fem = _make_knuckle_screw(20.0, r_min + 0.28, r_maj + 0.28, pitch=3.5)
                    fem.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), -90.0)
                    fem.translate(FreeCAD.Vector(0.0, top_in_y - 3.0, yoke_t * 0.5))
                    yoke = yoke.cut(fem)
                    yoke.translate(FreeCAD.Vector(L + out_half + 16.0, -top_out_y * 0.5, 0.0))

                    knob = Part.makeCylinder(14.0, 11.0)
                    for i in range(6):
                        ang = math.radians(60.0 * i)
                        knob = knob.cut(Part.makeCylinder(4.0, 13.0, FreeCAD.Vector(15.5 * math.cos(ang), 15.5 * math.sin(ang), -1.0)))
                    screw = knob.fuse(_make_knuckle_screw(W * 0.6 + 18.0, r_min, r_maj, pitch=3.5, z0=10.0))
                    screw.translate(FreeCAD.Vector(L + out_half * 2.3 + 30.0, 0.0, 0.0))

                    for shp, nm, col in (
                        (yoke, "VBlock_ClampYoke", (0.22, 0.48, 0.70)),
                        (screw, "VBlock_ClampScrew", (0.20, 0.22, 0.26)),
                    ):
                        o = doc.addObject("Part::Feature", nm)
                        o.Shape = shp
                        if hasattr(o, "ViewObject") and o.ViewObject:
                            o.ViewObject.ShapeColor = col
                            o.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "パイプ・丸棒Vブロック")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeVBlock error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('Vブロック生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeVBlock", Tool_MakeVBlock())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeLevelingPad.py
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


class LevelingPadDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(LevelingPadDialog, self).__init__(parent)
        self.setWindowTitle("除振・レベリング調整ベースの設計")
        self.resize(430, 320)
        layout = QtWidgets.QFormLayout(self)

        self.spin_od = QtWidgets.QDoubleSpinBox()
        self.spin_od.setRange(30.0, 90.0)
        self.spin_od.setValue(48.0)
        self.spin_od.setSuffix(" mm")

        self.spin_pocket_d = QtWidgets.QDoubleSpinBox()
        self.spin_pocket_d.setRange(16.0, 75.0)
        self.spin_pocket_d.setValue(32.0)
        self.spin_pocket_d.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(6.0, 40.0)
        self.spin_h.setValue(14.0)
        self.spin_h.setSuffix(" mm")

        self.spin_tilt = QtWidgets.QDoubleSpinBox()
        self.spin_tilt.setRange(0.0, 8.0)
        self.spin_tilt.setSingleStep(0.5)
        self.spin_tilt.setValue(0.0)
        self.spin_tilt.setSuffix(" deg")

        self.chk_shims = QtWidgets.QCheckBox("高さ微調整シム (1mm / 2mm / 3mm) もセット出力する")
        self.chk_shims.setChecked(True)

        layout.addRow("ベース外径 (D):", self.spin_od)
        layout.addRow("プリンタ脚・防振ゴム収容ポケット径:", self.spin_pocket_d)
        layout.addRow("ベース全高 (H):", self.spin_h)
        layout.addRow("床の傾き補正角 (0=水平):", self.spin_tilt)
        layout.addRow("", self.chk_shims)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        for spin in (self.spin_od, self.spin_pocket_d, self.spin_tilt):
            spin.valueChanged.connect(self._sync_height)
        self._sync_height()

    def _sync_height(self, *_args):
        # いちばん薄い所でも、上下のポケットの間に 2mm 残る高さを下限にする
        r = self.spin_od.value() * 0.5
        reach = r + min(r - 3.0, self.spin_pocket_d.value() * 0.5)
        self.spin_h.setMinimum(7.2 + reach * math.tan(math.radians(self.spin_tilt.value())))

    def get_values(self):
        return {
            "od": float(self.spin_od.value()),
            "pd": float(self.spin_pocket_d.value()),
            "H": float(self.spin_h.value()),
            "tilt": float(self.spin_tilt.value()),
            "shims": bool(self.chk_shims.isChecked()),
        }


class Tool_MakeLevelingPad:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "leveling_pad.png", "leveling_pad.jpg", fallback="jig.png"),
            "MenuText": "除振・レベリングベース作成",
            "ToolTip": "防振ゴム座金ポケット・傾き補正・高さ調整シムを備えたレベリングベースを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = LevelingPadDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        R = v["od"] * 0.5
        rp = min(R - 3.0, v["pd"] * 0.5)
        H = v["H"]
        tilt = v["tilt"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateLevelingPad")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("除振・レベリングベース作成", lang),
                    initial_text=translate_text("レベリングベースと調整シムを成形中...", lang),
                )

                # 下広がり安定テーパーベース＋上面防振ゴム収容ポケット＋下面防振シートポケット
                pad = Part.makeCone(R + 3.0, R, H)
                # 天面とポケットの底を、同じ角度で傾ける
                z_top = H - math.tan(math.radians(tilt)) * R
                top_pock = Part.makeCylinder(rp, 4.5 + R, FreeCAD.Vector(0.0, 0.0, -3.5))
                top_pock.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0), tilt)
                top_pock.translate(FreeCAD.Vector(0.0, 0.0, z_top))
                bot_pock = Part.makeCylinder(R * 0.78, 2.2, FreeCAD.Vector(0.0, 0.0, -0.5))
                thru_hole = Part.makeCylinder(2.6, H + 4.0, FreeCAD.Vector(0.0, 0.0, -2.0))
                pad = pad.cut(top_pock).cut(bot_pock).cut(thru_hole)

                if tilt > 0.1:
                    # 傾き補正用の斜め天面カット
                    cut_b = Part.makeBox(R * 4.0, R * 4.0, R * 2.0, FreeCAD.Vector(-R * 2.0, -R * 2.0, 0.0))
                    cut_b.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0), tilt)
                    cut_b.translate(FreeCAD.Vector(0.0, 0.0, z_top))
                    pad = pad.cut(cut_b)

                o_p = doc.addObject("Part::Feature", "LevelingPad_Base")
                o_p.Shape = pad
                if hasattr(o_p, "ViewObject") and o_p.ViewObject:
                    o_p.ViewObject.ShapeColor = (0.28, 0.34, 0.42)
                    o_p.ViewObject.DisplayMode = "Shaded"

                if v["shims"]:
                    shims = []
                    rs = rp - 0.25
                    for idx, st in enumerate((1.0, 2.0, 3.0)):
                        sx = (R + 3.0) + rs + 10.0 + idx * (rs * 2.0 + 6.0)
                        sh = Part.makeCylinder(rs, st, FreeCAD.Vector(sx, 0.0, 0.0)).cut(
                            Part.makeCylinder(3.0, st + 2.0, FreeCAD.Vector(sx, 0.0, -1.0))
                        )
                        shims.append(sh)
                    o_s = doc.addObject("Part::Feature", "LevelingPad_Shims_1_2_3mm")
                    o_s.Shape = Part.makeCompound(shims)
                    if hasattr(o_s, "ViewObject") and o_s.ViewObject:
                        o_s.ViewObject.ShapeColor = (0.86, 0.62, 0.18)
                        o_s.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "除振・レベリングベース")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeLevelingPad error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('レベリングベース生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeLevelingPad", Tool_MakeLevelingPad())
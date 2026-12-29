# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeSpoolTag.py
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


class SpoolTagDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(SpoolTagDialog, self).__init__(parent)
        self.setWindowTitle("スプールラベル＆フィラメント端クリップの設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)

        self.spin_rim_t = QtWidgets.QDoubleSpinBox()
        self.spin_rim_t.setRange(1.5, 8.0)
        self.spin_rim_t.setSingleStep(0.5)
        self.spin_rim_t.setValue(3.5)
        self.spin_rim_t.setSuffix(" mm")

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(25.0, 75.0)
        self.spin_w.setValue(46.0)
        self.spin_w.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(16.0, 45.0)
        self.spin_h.setValue(24.0)
        self.spin_h.setSuffix(" mm")

        self.chk_fil_clip = QtWidgets.QCheckBox("フィラメント端の絡まり防止クリップ穴 (1.75mm) を付ける")
        self.chk_fil_clip.setChecked(True)

        self.chk_swatch = QtWidgets.QCheckBox("透過度確認ステップ (0.4/0.8/1.2/1.6mm) を組み込む")
        self.chk_swatch.setChecked(True)

        layout.addRow("スプール外縁の厚み:", self.spin_rim_t)
        layout.addRow("ラベルプレート幅 (W):", self.spin_w)
        layout.addRow("ラベルプレート高さ (H):", self.spin_h)
        layout.addRow("", self.chk_fil_clip)
        layout.addRow("", self.chk_swatch)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "rim_t": float(self.spin_rim_t.value()),
            "W": float(self.spin_w.value()),
            "H": float(self.spin_h.value()),
            "fil_clip": bool(self.chk_fil_clip.isChecked()),
            "swatch": bool(self.chk_swatch.isChecked()),
        }


class Tool_MakeSpoolTag:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "spool_tag.png", "spool_tag.jpg", fallback="jig.png"),
            "MenuText": "スプールラベル・残量タグ作成",
            "ToolTip": "スプール縁へパチンと挟めるフィラメント端留め・透過見本付き管理タグを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = SpoolTagDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        W = v["W"]
        H = v["H"]
        rim_t = v["rim_t"]
        plate_t = 2.4

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateSpoolTag")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("スプールラベル・残量タグ作成", lang),
                    initial_text=translate_text("タグプレートとスプールクリップを成形中...", lang),
                )

                # ラベル本体プレート（Z=0..plate_t）＋ 枠縁
                tag = Part.makeBox(W, H, plate_t)
                # テプラ・マスキングテープ貼付用の枠段差
                recess = Part.makeBox(W - 6.0, H * 0.44, 0.5, FreeCAD.Vector(3.0, H * 0.48, plate_t - 0.5))
                tag = tag.cut(recess)

                # 色見本＆透過度チェックステップ (0.4 / 0.8 / 1.2 / 1.6 mm)
                if v["swatch"]:
                    step_w = (W - 10.0) / 4.0
                    for idx, target_t in enumerate((0.4, 0.8, 1.2, 1.6)):
                        cut_d = plate_t - target_t
                        if cut_d > 0.1:
                            tag = tag.cut(
                                Part.makeBox(step_w - 0.8, H * 0.30, cut_d + 0.5, FreeCAD.Vector(5.0 + idx * step_w, 3.0, target_t))
                            )

                # スプール外縁に挟み込むU字クリップ部（上辺 Y=H 側）
                cw = min(22.0, W * 0.52)
                cx0 = (W - cw) * 0.5
                clip_h = rim_t + plate_t + 2.2
                clip_back = Part.makeBox(cw, 2.6, clip_h, FreeCAD.Vector(cx0, H, 0.0))
                clip_arm = Part.makeBox(cw, 14.0, 2.2, FreeCAD.Vector(cx0, H - 11.4, plate_t + rim_t))
                tag = tag.fuse(clip_back).fuse(clip_arm)

                # 1.75mm フィラメント端留めクリップ (S字保持穴×2)
                if v["fil_clip"]:
                    boss = Part.makeBox(10.0, 12.0, 5.5, FreeCAD.Vector(W, 4.0, 0.0))
                    tag = tag.fuse(boss)
                    for fy in (7.5, 12.5):
                        tag = tag.cut(Part.makeCylinder(0.95, 16.0, FreeCAD.Vector(W - 2.0, fy, 3.2), FreeCAD.Vector(1.0, 0.0, 0.0)))
                    tag = tag.cut(Part.makeBox(12.0, 1.45, 4.0, FreeCAD.Vector(W - 1.0, 6.78, 3.2)))

                obj = doc.addObject("Part::Feature", "Spool_TagClip")
                obj.Shape = tag
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.18, 0.62, 0.48)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSpoolTag error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('スプールタグ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeSpoolTag", Tool_MakeSpoolTag())
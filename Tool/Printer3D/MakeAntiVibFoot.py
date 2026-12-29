# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Printer3D/MakeAntiVibFoot.py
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


class AntiVibFootDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(AntiVibFootDialog, self).__init__(parent)
        self.setWindowTitle("3Dプリンタ用 振動吸収ダンパーフットの設計")
        self.resize(430, 320)
        layout = QtWidgets.QFormLayout(self)

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "C字バネ防振ダンパー脚 (PLA/PETG一体プリント)",
            "スカッシュボール(φ40mm) 装着カップ脚 (静音定番)",
        ])

        self.combo_frame = QtWidgets.QComboBox()
        self.combo_frame.addItems([
            "2020 / 2040 アルミフレーム (溝幅6mm・M5穴)",
            "3030 アルミフレーム (溝幅8mm・M6穴)",
            "フラット筐体底面 (M4穴×2)",
        ])

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(22.0, 60.0)
        self.spin_h.setValue(36.0)
        self.spin_h.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(2.4, 7.0)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setValue(3.8)
        self.spin_wall.setSuffix(" mm")

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(18.0, 48.0)
        self.spin_w.setValue(28.0)
        self.spin_w.setSuffix(" mm")

        layout.addRow("防振ダンパー形式:", self.combo_type)
        layout.addRow("プリンタ取付規格:", self.combo_frame)
        layout.addRow("ダンパーリング外径 / 高さ:", self.spin_h)
        layout.addRow("バネ肉厚 (剛性調整):", self.spin_wall)
        layout.addRow("脚の奥行き幅:", self.spin_w)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "f_type": self.combo_type.currentIndex(),
            "frame": self.combo_frame.currentIndex(),
            "H": float(self.spin_h.value()),
            "wall": float(self.spin_wall.value()),
            "W": float(self.spin_w.value()),
        }


class Tool_MakeAntiVibFoot:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "anti_vib_foot.png", "anti_vib_foot.jpg", fallback="jig.png"),
            "MenuText": "振動吸収フット作成",
            "ToolTip": "高速印刷時の共振と机への騒音伝達を抑えるC字ダンパー脚・スカッシュボール脚を生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = AntiVibFootDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        H = v["H"]
        wall = v["wall"]
        W = v["W"]
        frame = v["frame"]
        bolt_r = 2.75 if frame == 0 else (3.3 if frame == 1 else 2.25)

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Printer3DDesign")
        doc.openTransaction("CreateAntiVibFoot")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("振動吸収フット作成", lang),
                    initial_text=translate_text("ダンパーボディとフレーム取付座を成形中...", lang),
                )

                if v["f_type"] == 0:
                    # XY平面にC字リングを描き Z=0..W に押し出し（積層方向がバネに最適）
                    r_out = H * 0.5
                    r_in = max(5.0, r_out - wall)
                    ring = Part.makeCylinder(r_out, W).cut(
                        Part.makeCylinder(r_in, W + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0))
                    )
                    # 底面接地パッド ＋ 上面フレーム取付フランジ
                    bot_pad = Part.makeBox(r_out * 1.15, wall * 1.1, W, FreeCAD.Vector(-r_out * 0.575, -r_out, 0.0))
                    top_fw = 20.0 if frame == 0 else (30.0 if frame == 1 else 26.0)
                    top_pad = Part.makeBox(top_fw, 6.0, W, FreeCAD.Vector(-top_fw * 0.5, r_out - 2.0, 0.0))
                    foot = ring.fuse(bot_pad).fuse(top_pad)

                    # 右側面をわずかにスリット開放して柔らかい弾性ダンパー化
                    slit = Part.makeBox(r_out, 3.0, W + 2.0, FreeCAD.Vector(0.0, -1.5, -1.0))
                    foot = foot.cut(slit)

                    # Vスロット回り止めガイドキー（2020/3030）
                    if frame in (0, 1):
                        kw = 5.6 if frame == 0 else 7.6
                        key = Part.makeBox(kw, 2.2, W, FreeCAD.Vector(-kw * 0.5, r_out + 4.0, 0.0))
                        foot = foot.fuse(key)

                    # 取付ボルト穴（リング内側からレンチが入るよう下面にもアクセス穴）
                    foot = foot.cut(
                        Part.makeCylinder(bolt_r, 14.0, FreeCAD.Vector(0.0, r_out - 4.0, W * 0.5), FreeCAD.Vector(0.0, 1.0, 0.0))
                    )
                    foot = foot.cut(
                        Part.makeCylinder(bolt_r * 1.9, 10.0, FreeCAD.Vector(0.0, -r_out - 2.0, W * 0.5), FreeCAD.Vector(0.0, 1.0, 0.0))
                    )
                    nm = "AntiVibFoot_Damper"
                else:
                    # スカッシュボール (φ40mm) 装着カップ脚（底面Z=0を天面にして逆さプリント）
                    r_ball = 20.2
                    r_cup = r_ball + 3.2
                    base_t = 6.0
                    cup_h = base_t + r_ball * 1.05
                    cup = Part.makeCylinder(r_cup, cup_h).cut(
                        Part.makeSphere(r_ball, FreeCAD.Vector(0.0, 0.0, base_t + r_ball))
                    )
                    # 外周にフレーム取付耳
                    if frame in (0, 1):
                        kw = 5.6 if frame == 0 else 7.6
                        cup = cup.fuse(Part.makeBox(r_cup * 2.0, kw, 2.0, FreeCAD.Vector(-r_cup, -kw * 0.5, -2.0)))
                    cup = cup.cut(Part.makeCylinder(bolt_r, base_t + 8.0, FreeCAD.Vector(0.0, 0.0, -4.0)))
                    cup.translate(FreeCAD.Vector(0.0, 0.0, -cup.BoundBox.ZMin))
                    foot = cup
                    nm = "AntiVibFoot_SquashBall"

                obj = doc.addObject("Part::Feature", nm)
                obj.Shape = foot
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.20, 0.24, 0.28)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeAntiVibFoot error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('振動吸収フット生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeAntiVibFoot", Tool_MakeAntiVibFoot())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeScraper.py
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


class ScraperDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(ScraperDialog, self).__init__(parent)
        self.setWindowTitle("スクレーパー・内張り剥がしヘラの設計")
        self.resize(430, 330)
        layout = QtWidgets.QFormLayout(self)

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "3Dプリンタ造形物・ラベル剥がしスクレーパー",
            "自動車・家電の内張り＆クリップ外しリムーバー (V溝フォーク)",
            "パテ・コーキングならしスパチュラヘラ",
        ])

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(14.0, 100.0)
        self.spin_w.setValue(42.0)
        self.spin_w.setSuffix(" mm")

        self.spin_len = QtWidgets.QDoubleSpinBox()
        self.spin_len.setRange(70.0, 220.0)
        self.spin_len.setValue(125.0)
        self.spin_len.setSuffix(" mm")

        self.spin_t = QtWidgets.QDoubleSpinBox()
        self.spin_t.setRange(3.0, 12.0)
        self.spin_t.setSingleStep(0.5)
        self.spin_t.setValue(5.5)
        self.spin_t.setSuffix(" mm")

        self.spin_ang = QtWidgets.QDoubleSpinBox()
        self.spin_ang.setRange(12.0, 45.0)
        self.spin_ang.setValue(20.0)
        self.spin_ang.setSuffix(" deg")

        layout.addRow("ヘラの種類:", self.combo_type)
        layout.addRow("先端刃幅 (W):", self.spin_w)
        layout.addRow("全長 (L):", self.spin_len)
        layout.addRow("グリップ厚み (T):", self.spin_t)
        layout.addRow("先端刃の傾斜角:", self.spin_ang)

        self.combo_type.currentIndexChanged.connect(self._on_type)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _on_type(self, idx):
        if idx == 0:
            self.spin_w.setValue(42.0)
            self.spin_t.setValue(5.5)
        elif idx == 1:
            self.spin_w.setValue(22.0)
            self.spin_t.setValue(6.5)
        else:
            self.spin_w.setValue(60.0)
            self.spin_t.setValue(4.5)

    def get_values(self):
        return {
            "s_type": self.combo_type.currentIndex(),
            "W": float(self.spin_w.value()),
            "L": float(self.spin_len.value()),
            "T": float(self.spin_t.value()),
            "ang": float(self.spin_ang.value()),
        }


class Tool_MakeScraper:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "scraper.png", "scraper.jpg", fallback="jig.png"),
            "MenuText": "スクレーパー・内張り剥がし作成",
            "ToolTip": "対象物を傷つけにくい樹脂製ベッドスクレーパー・内張りクリップ外し・パテベラを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = ScraperDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        st = v["s_type"]
        W = v["W"]
        L = v["L"]
        T = v["T"]
        bevel_len = min(L * 0.35, (T - 0.35) / math.tan(math.radians(v["ang"])))

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateScraper")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("スクレーパー・内張り剥がし作成", lang),
                    initial_text=translate_text("ブレード刃先とエルゴグリップを成形中...", lang),
                )

                grip_hw = max(11.0, min(18.0, W * 0.42)) if st != 1 else max(9.5, W * 0.46)
                hw_tip = W * 0.5
                x_neck = L * 0.38

                # 平面輪郭押し出し (Z = 0..T)
                plan_pts = [
                    FreeCAD.Vector(0.0, -hw_tip, 0.0),
                    FreeCAD.Vector(x_neck, -grip_hw, 0.0),
                    FreeCAD.Vector(L - grip_hw, -grip_hw, 0.0),
                    FreeCAD.Vector(L - grip_hw, grip_hw, 0.0),
                    FreeCAD.Vector(x_neck, grip_hw, 0.0),
                    FreeCAD.Vector(0.0, hw_tip, 0.0),
                    FreeCAD.Vector(0.0, -hw_tip, 0.0),
                ]
                base = Part.Face(Part.makePolygon(plan_pts)).extrude(FreeCAD.Vector(0.0, 0.0, T))
                end_cap = Part.makeCylinder(grip_hw, T, FreeCAD.Vector(L - grip_hw, 0.0, 0.0))
                scraper = base.fuse(end_cap)

                # 先端片刃チゼルベベルカット (Z=0 のベッド面から鋭く立ち上がる刃先 0.35mm)
                bev_pts = [
                    FreeCAD.Vector(-2.0, -W, 0.35),
                    FreeCAD.Vector(bevel_len, -W, T + 1.0),
                    FreeCAD.Vector(-2.0, -W, T + 1.0),
                    FreeCAD.Vector(-2.0, -W, 0.35),
                ]
                bev_cut = Part.Face(Part.makePolygon(bev_pts)).extrude(FreeCAD.Vector(0.0, W * 2.0, 0.0))
                scraper = scraper.cut(bev_cut)

                if st == 2:
                    # パテベラ用しなり薄刃ゾーン
                    flex_cut = Part.makeBox(L * 0.28, W * 2.0, T, FreeCAD.Vector(bevel_len * 0.4, -W, 1.4))
                    scraper = scraper.cut(flex_cut)

                if st == 1:
                    # 内張りクリップ外し用の先端Vフォーク切り欠き
                    fork_d = min(22.0, L * 0.22)
                    v_pts = [
                        FreeCAD.Vector(-1.0, -W * 0.24, -1.0),
                        FreeCAD.Vector(fork_d, -2.8, -1.0),
                        FreeCAD.Vector(fork_d, 2.8, -1.0),
                        FreeCAD.Vector(-1.0, W * 0.24, -1.0),
                        FreeCAD.Vector(-1.0, -W * 0.24, -1.0),
                    ]
                    fork = Part.Face(Part.makePolygon(v_pts)).extrude(FreeCAD.Vector(0.0, 0.0, T + 2.0))
                    root_hole = Part.makeCylinder(3.2, T + 2.0, FreeCAD.Vector(fork_d, 0.0, -1.0))
                    scraper = scraper.cut(fork).cut(root_hole)

                # 親指当てディンプルくぼみ ＆ 吊り下げ穴
                thumb_r = grip_hw * 1.4
                thumb_sp = Part.makeSphere(thumb_r, FreeCAD.Vector(L * 0.56, 0.0, T + thumb_r - 1.3))
                hang_hole = Part.makeCylinder(3.5, T + 2.0, FreeCAD.Vector(L - grip_hw, 0.0, -1.0))
                scraper = scraper.cut(thumb_sp).cut(hang_hole)

                obj = doc.addObject("Part::Feature", "Hand_Scraper")
                obj.Shape = scraper
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.20, 0.62, 0.84)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeScraper error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('スクレーパー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeScraper", Tool_MakeScraper())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeDrillGuide.py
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


class DrillGuideDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(DrillGuideDialog, self).__init__(parent)
        self.setWindowTitle("垂直ドリルガイド治具の設計")
        self.resize(430, 340)
        layout = QtWidgets.QFormLayout(self)

        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems([
            "マルチサイズ6穴ドリルガイド (3 / 4 / 5 / 6 / 8 / 10 mm ＋ 丸棒V溝)",
            "単一径ダボ・端面フェンス付きドリルジグ",
        ])

        self.spin_d = QtWidgets.QDoubleSpinBox()
        self.spin_d.setRange(1.5, 20.0)
        self.spin_d.setSingleStep(0.5)
        self.spin_d.setValue(6.0)
        self.spin_d.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(15.0, 60.0)
        self.spin_h.setValue(26.0)
        self.spin_h.setSuffix(" mm")

        self.spin_edge = QtWidgets.QDoubleSpinBox()
        self.spin_edge.setRange(5.0, 60.0)
        self.spin_edge.setValue(9.0)
        self.spin_edge.setSuffix(" mm")

        self.spin_clr = QtWidgets.QDoubleSpinBox()
        self.spin_clr.setRange(0.05, 0.40)
        self.spin_clr.setSingleStep(0.05)
        self.spin_clr.setValue(0.15)
        self.spin_clr.setSuffix(" mm")

        layout.addRow("ガイド形式:", self.combo_mode)
        layout.addRow("ドリル径 (単一径モード時):", self.spin_d)
        layout.addRow("ガイドブロック厚 (垂直保持長):", self.spin_h)
        layout.addRow("板端フェンスから穴中心の距離:", self.spin_edge)
        layout.addRow("ドリル穴クリアランス:", self.spin_clr)

        self.combo_mode.currentIndexChanged.connect(self._sync_ui)
        self._sync_ui(0)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _sync_ui(self, idx):
        self.spin_d.setEnabled(idx == 1)
        self.spin_edge.setEnabled(idx == 1)

    def get_values(self):
        return {
            "mode": self.combo_mode.currentIndex(),
            "drill_d": float(self.spin_d.value()),
            "H": float(self.spin_h.value()),
            "edge_dist": float(self.spin_edge.value()),
            "clr": float(self.spin_clr.value()),
        }


class Tool_MakeDrillGuide:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "drill_guide.png", "drill_guide.jpg", fallback="jig.png"),
            "MenuText": "ドリルガイド（垂直穴治具）作成",
            "ToolTip": "平面や丸棒に真っ直ぐ垂直な穴をあけるための照準スリット・V溝付きドリルガイドを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = DrillGuideDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        H = v["H"]
        clr = v["clr"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateDrillGuide")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ドリルガイド（垂直穴治具）作成", lang),
                    initial_text=translate_text("ガイドブロックと照準ラインを成形中...", lang),
                )

                if v["mode"] == 0:
                    sizes = [3.0, 4.0, 5.0, 6.0, 8.0, 10.0]
                    W = 34.0
                    xs = []
                    cur_x = 12.0
                    for d in sizes:
                        xs.append(cur_x)
                        cur_x += d + 10.0
                    L = xs[-1] + 15.0

                    guide = Part.makeBox(L, W, H, FreeCAD.Vector(0.0, -W * 0.5, 0.0))

                    # 底面丸棒センター当て90° V溝
                    vw = 7.5
                    v_pts = [
                        FreeCAD.Vector(-1.0, -vw, -0.5),
                        FreeCAD.Vector(-1.0, 0.0, vw - 0.5),
                        FreeCAD.Vector(-1.0, vw, -0.5),
                        FreeCAD.Vector(-1.0, -vw, -0.5),
                    ]
                    v_grv = Part.Face(Part.makePolygon(v_pts)).extrude(FreeCAD.Vector(L + 2.0, 0.0, 0.0))
                    guide = guide.cut(v_grv)

                    for x_c, d in zip(xs, sizes):
                        r_eff = (d + clr) * 0.5
                        guide = guide.cut(Part.makeCylinder(r_eff, H + 4.0, FreeCAD.Vector(x_c, 0.0, -2.0)))
                        guide = guide.cut(Part.makeCone(r_eff, r_eff + 1.4, 1.6, FreeCAD.Vector(x_c, 0.0, H - 1.5)))
                        # ケガキ線合わせ用の側面Vノッチ目印
                        for sy in (-W * 0.5, W * 0.5 - 1.2):
                            guide = guide.cut(Part.makeBox(1.2, 1.4, H + 2.0, FreeCAD.Vector(x_c - 0.6, sy, -1.0)))

                    nm = "DrillGuide_Multi6"
                else:
                    d_eff = v["drill_d"] + clr
                    ed = v["edge_dist"]
                    fence_h = 12.0
                    fence_t = 8.0
                    L = max(56.0, d_eff * 3.5)
                    W = fence_t + ed + max(16.0, d_eff + 10.0)

                    # 上下反転不要でZ=0接地できるようフェンス付きLブロックを成形
                    top_block = Part.makeBox(L, W, H, FreeCAD.Vector(-L * 0.5, -fence_t, fence_h))
                    fence_leg = Part.makeBox(L, fence_t, fence_h + 1.0, FreeCAD.Vector(-L * 0.5, -fence_t, 0.0))
                    guide = top_block.fuse(fence_leg)

                    for sx in (-L * 0.24, L * 0.24):
                        guide = guide.cut(Part.makeCylinder(d_eff * 0.5, H + fence_h + 4.0, FreeCAD.Vector(sx, ed, -1.0)))
                        # 切粉排出溝
                        guide = guide.cut(Part.makeBox(4.0, ed + 4.0, 3.0, FreeCAD.Vector(sx - 2.0, -0.5, fence_h - 0.5)))

                    # サポート不要でプリントできる姿勢（上面をZ=0に反転）へ整列
                    guide.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), 180.0)
                    guide.translate(FreeCAD.Vector(0.0, 0.0, -guide.BoundBox.ZMin))
                    nm = f"DrillJig_D{int(v['drill_d'])}"

                obj = doc.addObject("Part::Feature", nm)
                obj.Shape = guide
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.18, 0.58, 0.44)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeDrillGuide error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ドリルガイド生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeDrillGuide", Tool_MakeDrillGuide())
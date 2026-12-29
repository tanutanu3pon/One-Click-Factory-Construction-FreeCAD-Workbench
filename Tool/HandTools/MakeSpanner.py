# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeSpanner.py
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


_METRIC_PRESETS = [
    ("カスタム指定", None, None),
    ("M3 / M4 コンビ (5.5 × 7.0 mm)", 5.5, 7.0),
    ("M5 / M6 コンビ (8.0 × 10.0 mm)", 8.0, 10.0),
    ("M6 標準10mm (10.0 × 10.0 mm)", 10.0, 10.0),
    ("M6 / M8 (10.0 × 13.0 mm)", 10.0, 13.0),
    ("M8 / M10 (13.0 × 17.0 mm)", 13.0, 17.0),
    ("M10 / M12 (17.0 × 19.0 mm)", 17.0, 19.0),
]


class SpannerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(SpannerDialog, self).__init__(parent)
        self.setWindowTitle("スパナ・メガネレンチの設計")
        self.resize(430, 380)
        layout = QtWidgets.QFormLayout(self)

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "コンビネーションレンチ (片口スパナ ＋ メガネ)",
            "両口スパナ (左右オープンジョー)",
            "両口メガネレンチ (左右ボックスエンド)",
        ])

        self.combo_preset = QtWidgets.QComboBox()
        for label, _, _ in _METRIC_PRESETS:
            self.combo_preset.addItem(label)
        self.combo_preset.setCurrentIndex(3)

        self.spin_s1 = QtWidgets.QDoubleSpinBox()
        self.spin_s1.setRange(3.2, 36.0)
        self.spin_s1.setSingleStep(0.5)
        self.spin_s1.setValue(10.0)
        self.spin_s1.setSuffix(" mm")

        self.spin_s2 = QtWidgets.QDoubleSpinBox()
        self.spin_s2.setRange(3.2, 36.0)
        self.spin_s2.setSingleStep(0.5)
        self.spin_s2.setValue(10.0)
        self.spin_s2.setSuffix(" mm")

        self.spin_len = QtWidgets.QDoubleSpinBox()
        self.spin_len.setRange(55.0, 300.0)
        self.spin_len.setSingleStep(5.0)
        self.spin_len.setValue(135.0)
        self.spin_len.setSuffix(" mm")

        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(3.0, 16.0)
        self.spin_thick.setSingleStep(0.5)
        self.spin_thick.setValue(6.0)
        self.spin_thick.setSuffix(" mm")

        self.combo_pts = QtWidgets.QComboBox()
        self.combo_pts.addItems(["12角 (狭い場所でも30°毎に掛かる)", "6角 (高トルク・角なめ防止)"])

        self.spin_clr = QtWidgets.QDoubleSpinBox()
        self.spin_clr.setRange(0.0, 0.6)
        self.spin_clr.setSingleStep(0.05)
        self.spin_clr.setValue(0.15)
        self.spin_clr.setSuffix(" mm")

        layout.addRow("レンチ形式:", self.combo_type)
        layout.addRow("サイズプリセット:", self.combo_preset)
        layout.addRow("左ヘッド二面幅 (S1):", self.spin_s1)
        layout.addRow("右ヘッド二面幅 (S2):", self.spin_s2)
        layout.addRow("ヘッド中心間距離 (L):", self.spin_len)
        layout.addRow("本体厚み (T):", self.spin_thick)
        layout.addRow("メガネ部の角数:", self.combo_pts)
        layout.addRow("嵌合クリアランス:", self.spin_clr)

        self.combo_preset.currentIndexChanged.connect(self._on_preset)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _on_preset(self, idx):
        _, s1, s2 = _METRIC_PRESETS[idx]
        if s1 is not None:
            self.spin_s1.setValue(s1)
            self.spin_s2.setValue(s2)
            self.spin_len.setValue(round(max(70.0, (s1 + s2) * 6.5), 0))

    def get_values(self):
        return {
            "w_type": self.combo_type.currentIndex(),
            "s1": float(self.spin_s1.value()),
            "s2": float(self.spin_s2.value()),
            "span": float(self.spin_len.value()),
            "T": float(self.spin_thick.value()),
            "is_12pt": (self.combo_pts.currentIndex() == 0),
            "clr": float(self.spin_clr.value()),
        }


class Tool_MakeSpanner:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "spanner.png", "spanner.jpg", fallback="jig.png"),
            "MenuText": "スパナ・メガネレンチ作成",
            "ToolTip": "片口・両口・メガネ（6角/12角）を選べる樹脂・アルミナットにも優しいレンチを生成します",
        }

    def _hex_prism(self, cx, cy, z0, h, af, rot_deg=0.0):
        r = af / math.sqrt(3.0)
        pts = [
            FreeCAD.Vector(
                cx + r * math.cos(math.radians(rot_deg + 60.0 * i)),
                cy + r * math.sin(math.radians(rot_deg + 60.0 * i)),
                z0,
            )
            for i in range(6)
        ]
        pts.append(pts[0])
        return Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, h))

    def _open_jaw_cutter(self, cx, af, r_head, T, open_right=False, tilt_deg=15.0):
        hex_seat = self._hex_prism(0.0, 0.0, -1.0, T + 2.0, af, 0.0)
        reach = r_head * 1.9
        x0 = 0.0 if open_right else -reach
        slot = Part.makeBox(reach, af, T + 2.0, FreeCAD.Vector(x0, -af * 0.5, -1.0))
        jaw = hex_seat.fuse(slot)
        jaw.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), tilt_deg)
        jaw.translate(FreeCAD.Vector(cx, 0.0, 0.0))
        return jaw

    def Activated(self):
        lang = get_language()
        dlg = SpannerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        s1 = v["s1"] + v["clr"]
        s2 = v["s2"] + v["clr"]
        T = v["T"]
        w_type = v["w_type"]

        left_open = (w_type in (0, 1))
        right_open = (w_type == 1)

        r1 = (s1 * 1.12) if left_open else (s1 / math.sqrt(3.0) + max(3.2, s1 * 0.34))
        r2 = (s2 * 1.12) if right_open else (s2 / math.sqrt(3.0) + max(3.2, s2 * 0.34))
        span = max(v["span"], (r1 + r2) * 1.45)
        cx1, cx2 = -span * 0.5, span * 0.5

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateSpanner")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("スパナ・メガネレンチ作成", lang),
                    initial_text=translate_text("ヘッドとI断面シャンクを成形中...", lang),
                )

                h1 = Part.makeCylinder(r1, T, FreeCAD.Vector(cx1, 0.0, 0.0))
                h2 = Part.makeCylinder(r2, T, FreeCAD.Vector(cx2, 0.0, 0.0))

                hw1 = max(3.5, r1 * 0.44)
                hw2 = max(3.5, r2 * 0.44)
                shank_pts = [
                    FreeCAD.Vector(cx1, -hw1, 0.0),
                    FreeCAD.Vector(cx2, -hw2, 0.0),
                    FreeCAD.Vector(cx2, hw2, 0.0),
                    FreeCAD.Vector(cx1, hw1, 0.0),
                    FreeCAD.Vector(cx1, -hw1, 0.0),
                ]
                shank = Part.Face(Part.makePolygon(shank_pts)).extrude(FreeCAD.Vector(0.0, 0.0, T))
                wrench = shank.fuse(h1).fuse(h2)

                # シャンク表裏の軽量化・剛性リブ溝
                rec_x1 = cx1 + r1 + 4.0
                rec_x2 = cx2 - r2 - 4.0
                if rec_x2 - rec_x1 > 14.0 and T >= 4.5:
                    rec_hw = min(hw1, hw2) * 0.52
                    rec_d = min(1.2, T * 0.20)
                    r_len = rec_x2 - rec_x1
                    top_rec = Part.makeBox(r_len, rec_hw * 2.0, rec_d + 0.5, FreeCAD.Vector(rec_x1, -rec_hw, T - rec_d))
                    bot_rec = Part.makeBox(r_len, rec_hw * 2.0, rec_d + 0.5, FreeCAD.Vector(rec_x1, -rec_hw, -0.5))
                    wrench = wrench.cut(top_rec).cut(bot_rec)

                bar.update(60, translate_text("二面幅ジョーとメガネ穴を精密加工中...", lang))
                if left_open:
                    wrench = wrench.cut(self._open_jaw_cutter(cx1, s1, r1, T, open_right=False, tilt_deg=15.0))
                else:
                    wrench = wrench.cut(self._hex_prism(cx1, 0.0, -1.0, T + 2.0, s1, 0.0))
                    if v["is_12pt"]:
                        wrench = wrench.cut(self._hex_prism(cx1, 0.0, -1.0, T + 2.0, s1, 30.0))

                if right_open:
                    wrench = wrench.cut(self._open_jaw_cutter(cx2, s2, r2, T, open_right=True, tilt_deg=15.0))
                else:
                    wrench = wrench.cut(self._hex_prism(cx2, 0.0, -1.0, T + 2.0, s2, 0.0))
                    if v["is_12pt"]:
                        wrench = wrench.cut(self._hex_prism(cx2, 0.0, -1.0, T + 2.0, s2, 30.0))

                obj = doc.addObject("Part::Feature", f"Spanner_{int(v['s1'])}x{int(v['s2'])}mm")
                obj.Shape = wrench
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.72, 0.75, 0.79)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSpanner error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('レンチ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeSpanner", Tool_MakeSpanner())
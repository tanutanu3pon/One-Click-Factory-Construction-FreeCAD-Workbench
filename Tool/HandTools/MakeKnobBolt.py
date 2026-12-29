# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeKnobBolt.py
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


# (label, d_bolt, hex_af, nut_h, default_D)
_BOLT_SPECS = [
    ("M3 (二面幅 5.5mm)", 3.0, 5.5, 2.6, 22.0),
    ("M4 (二面幅 7.0mm)", 4.0, 7.0, 3.4, 26.0),
    ("M5 (二面幅 8.0mm)", 5.0, 8.0, 4.2, 32.0),
    ("M6 (二面幅 10.0mm)", 6.0, 10.0, 5.2, 38.0),
    ("M8 (二面幅 13.0mm)", 8.0, 13.0, 6.8, 46.0),
    ("M10 (二面幅 17.0mm)", 10.0, 17.0, 8.4, 54.0),
    ("M12 (二面幅 19.0mm)", 12.0, 19.0, 10.2, 62.0),
]


class KnobBoltDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(KnobBoltDialog, self).__init__(parent)
        self.setWindowTitle("ボルト・ナット圧入ノブの設計")
        self.resize(430, 350)
        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "スターノブ (工作機械風ローブグリップ)",
            "ローレット丸ノブ (滑り止め外周溝)",
            "蝶ネジ・ウイングノブ (指掛け翼型)",
        ])

        self.combo_bolt = QtWidgets.QComboBox()
        for item in _BOLT_SPECS:
            self.combo_bolt.addItem(item[0])
        self.combo_bolt.setCurrentIndex(3)

        self.spin_d = QtWidgets.QDoubleSpinBox()
        self.spin_d.setRange(16.0, 110.0)
        self.spin_d.setValue(38.0)
        self.spin_d.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(10.0, 55.0)
        self.spin_h.setValue(18.0)
        self.spin_h.setSuffix(" mm")

        self.spin_lobes = QtWidgets.QSpinBox()
        self.spin_lobes.setRange(3, 12)
        self.spin_lobes.setValue(5)
        self.spin_lobes.setSuffix(" 山")

        self.spin_clr = QtWidgets.QDoubleSpinBox()
        self.spin_clr.setRange(0.0, 0.40)
        self.spin_clr.setSingleStep(0.04)
        self.spin_clr.setValue(0.12)
        self.spin_clr.setSuffix(" mm")

        layout.addRow("ノブ形状:", self.combo_style)
        layout.addRow("圧入するネジ・ナット規格:", self.combo_bolt)
        layout.addRow("ノブ外径 / 全幅 (D):", self.spin_d)
        layout.addRow("ノブ全高 (H):", self.spin_h)
        layout.addRow("スターノブの山数:", self.spin_lobes)
        layout.addRow("六角圧入クリアランス:", self.spin_clr)

        self.combo_bolt.currentIndexChanged.connect(self._on_bolt)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _on_bolt(self, idx):
        _, _, _, nut_h, def_d = _BOLT_SPECS[idx]
        self.spin_d.setValue(def_d)
        self.spin_h.setValue(max(12.0, round(nut_h * 3.2, 1)))

    def get_values(self):
        _, d_bolt, af, nut_h, _ = _BOLT_SPECS[self.combo_bolt.currentIndex()]
        return {
            "style": self.combo_style.currentIndex(),
            "d_bolt": d_bolt,
            "af": af,
            "nut_h": nut_h,
            "D": float(self.spin_d.value()),
            "H": float(self.spin_h.value()),
            "lobes": int(self.spin_lobes.value()),
            "clr": float(self.spin_clr.value()),
        }


class Tool_MakeKnobBolt:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "knob_bolt.png", "knob_bolt.jpg", fallback="jig.png"),
            "MenuText": "ボルト用ノブ・蝶ネジ作成",
            "ToolTip": "市販の六角ボルト・ナットを圧入して手回しノブ化するスターノブ・蝶ネジを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = KnobBoltDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        style = v["style"]
        af_eff = v["af"] + v["clr"]
        r_hex = af_eff / math.sqrt(3.0)
        r_hub = max(r_hex + 3.2, v["d_bolt"] * 1.15)
        R = max(v["D"] * 0.5, r_hub + 4.0)
        H = max(v["H"], v["nut_h"] + 6.0)
        hub_h = H * 0.36

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateKnobBolt")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ボルト用ノブ・蝶ネジ作成", lang),
                    initial_text=translate_text("ノブ外周プロファイルを成形中...", lang),
                )

                hub = Part.makeCylinder(r_hub, H)

                if style == 0:
                    head = Part.makeCylinder(R, H - hub_h, FreeCAD.Vector(0.0, 0.0, hub_h))
                    n = v["lobes"]
                    r_cut = (2.0 * math.pi * R) / (n * 2.5)
                    dist = R + r_cut * 0.52
                    for i in range(n):
                        ang = math.radians((360.0 / n) * i)
                        sc = Part.makeCylinder(
                            r_cut, H,
                            FreeCAD.Vector(dist * math.cos(ang), dist * math.sin(ang), hub_h - 1.0),
                        )
                        head = head.cut(sc)
                    knob = hub.fuse(head)
                elif style == 1:
                    head = Part.makeCylinder(R, H - hub_h, FreeCAD.Vector(0.0, 0.0, hub_h))
                    n_k = 24
                    rk = (2.0 * math.pi * R) / (n_k * 3.0)
                    for i in range(n_k):
                        ang = math.radians((360.0 / n_k) * i)
                        kc = Part.makeCylinder(
                            rk, H,
                            FreeCAD.Vector(R * math.cos(ang), R * math.sin(ang), hub_h - 1.0),
                        )
                        head = head.cut(kc)
                    knob = hub.fuse(head)
                else:
                    # 蝶ネジ（ウイングノブ）
                    wing_t = max(4.0, r_hub * 0.68)
                    pts = [
                        FreeCAD.Vector(-r_hub * 0.6, 0.0, hub_h * 0.5),
                        FreeCAD.Vector(-R, 0.0, H * 0.62),
                        FreeCAD.Vector(-R * 0.86, 0.0, H),
                        FreeCAD.Vector(-r_hub * 0.4, 0.0, H * 0.82),
                        FreeCAD.Vector(r_hub * 0.4, 0.0, H * 0.82),
                        FreeCAD.Vector(R * 0.86, 0.0, H),
                        FreeCAD.Vector(R, 0.0, H * 0.62),
                        FreeCAD.Vector(r_hub * 0.6, 0.0, hub_h * 0.5),
                    ]
                    pts.append(pts[0])
                    wing = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, wing_t, 0.0))
                    wing.translate(FreeCAD.Vector(0.0, -wing_t * 0.5, 0.0))
                    knob = hub.fuse(wing)

                bar.update(70, translate_text("六角ナット・ボルト圧入ポケットを加工中...", lang))
                shaft_hole = Part.makeCylinder((v["d_bolt"] + 0.35) * 0.5, H + 4.0, FreeCAD.Vector(0.0, 0.0, -2.0))
                hex_pts = [
                    FreeCAD.Vector(r_hex * math.cos(math.radians(60.0 * i)), r_hex * math.sin(math.radians(60.0 * i)), H - v["nut_h"] - 1.2)
                    for i in range(6)
                ]
                hex_pts.append(hex_pts[0])
                hex_pocket = Part.Face(Part.makePolygon(hex_pts)).extrude(FreeCAD.Vector(0.0, 0.0, v["nut_h"] + 3.0))
                knob = knob.cut(shaft_hole).cut(hex_pocket)

                obj = doc.addObject("Part::Feature", f"KnobBolt_M{int(v['d_bolt'])}")
                obj.Shape = knob
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.20, 0.22, 0.26)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeKnobBolt error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ノブ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeKnobBolt", Tool_MakeKnobBolt())
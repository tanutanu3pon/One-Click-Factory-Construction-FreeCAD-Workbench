# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeSocketWrench.py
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


class SocketWrenchDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(SocketWrenchDialog, self).__init__(parent)
        self.setWindowTitle("ソケット・ボックスレンチの設計")
        self.resize(430, 360)
        layout = QtWidgets.QFormLayout(self)

        self.combo_drive = QtWidgets.QComboBox()
        self.combo_drive.addItems([
            "9.5 mm (3/8インチ角ドライブ用)",
            "6.35 mm (1/4インチ角ドライブ用)",
            "12.7 mm (1/2インチ角ドライブ用)",
            "手回しローレットリング付きソケット",
        ])

        self.spin_af = QtWidgets.QDoubleSpinBox()
        self.spin_af.setRange(3.2, 32.0)
        self.spin_af.setSingleStep(0.5)
        self.spin_af.setValue(10.0)
        self.spin_af.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(20.0, 90.0)
        self.spin_h.setValue(34.0)
        self.spin_h.setSuffix(" mm")

        self.spin_depth = QtWidgets.QDoubleSpinBox()
        self.spin_depth.setRange(5.0, 65.0)
        self.spin_depth.setValue(12.0)
        self.spin_depth.setSuffix(" mm")

        self.combo_pts = QtWidgets.QComboBox()
        self.combo_pts.addItems(["6角 (高耐久・樹脂ソケット推奨)", "12角 (早回し対応)"])

        self.spin_clr = QtWidgets.QDoubleSpinBox()
        self.spin_clr.setRange(0.05, 0.50)
        self.spin_clr.setSingleStep(0.05)
        self.spin_clr.setValue(0.15)
        self.spin_clr.setSuffix(" mm")

        layout.addRow("差込角 / 外周仕様:", self.combo_drive)
        layout.addRow("ナット二面幅 (S):", self.spin_af)
        layout.addRow("ソケット全長 (H):", self.spin_h)
        layout.addRow("ナット穴深さ:", self.spin_depth)
        layout.addRow("ソケット角数:", self.combo_pts)
        layout.addRow("嵌合クリアランス:", self.spin_clr)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        drv_idx = self.combo_drive.currentIndex()
        sq_map = {0: 9.5, 1: 6.35, 2: 12.7, 3: 9.5}
        return {
            "drv_idx": drv_idx,
            "sq": sq_map[drv_idx],
            "af": float(self.spin_af.value()),
            "H": float(self.spin_h.value()),
            "depth": float(self.spin_depth.value()),
            "is_12pt": (self.combo_pts.currentIndex() == 1),
            "clr": float(self.spin_clr.value()),
        }


class Tool_MakeSocketWrench:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "socket_wrench.png", "socket_wrench.jpg", fallback="jig.png"),
            "MenuText": "ソケット・ボックスレンチ作成",
            "ToolTip": "差込角（1/4・3/8・1/2）や手回しローレットに対応したソケットを生成します",
        }

    def _hex_prism(self, z0, h, af, rot_deg=0.0):
        r = af / math.sqrt(3.0)
        pts = [
            FreeCAD.Vector(
                r * math.cos(math.radians(rot_deg + 60.0 * i)),
                r * math.sin(math.radians(rot_deg + 60.0 * i)),
                z0,
            )
            for i in range(6)
        ]
        pts.append(pts[0])
        return Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, h))

    def Activated(self):
        lang = get_language()
        dlg = SocketWrenchDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        clr = v["clr"]
        af = v["af"] + clr
        sq = v["sq"] + clr
        sq_depth = sq * 1.15
        nut_depth = v["depth"]
        H = max(v["H"], sq_depth + nut_depth + 4.0)

        r_nut = af / math.sqrt(3.0) + max(2.8, af * 0.24)
        r_drv = sq * math.sqrt(0.5) + max(3.2, sq * 0.30)
        if v["drv_idx"] == 3:
            r_drv = max(r_drv + 3.5, r_nut + 2.5)

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateSocketWrench")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ソケット・ボックスレンチ作成", lang),
                    initial_text=translate_text("段付きソケット外殻を成形中...", lang),
                )

                z_step1 = sq_depth + 1.5
                z_step2 = min(H - nut_depth * 0.7, z_step1 + 5.0)
                pts = [
                    FreeCAD.Vector(0.0, 0.0, 0.0),
                    FreeCAD.Vector(r_drv, 0.0, 0.0),
                    FreeCAD.Vector(r_drv, 0.0, z_step1),
                    FreeCAD.Vector(r_nut, 0.0, max(z_step1 + 0.5, z_step2)),
                    FreeCAD.Vector(r_nut, 0.0, H),
                    FreeCAD.Vector(0.0, 0.0, H),
                ]
                poly = Part.makePolygon(pts + [pts[0]])
                sock = Part.Face(poly).revolve(
                    FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0
                )

                if v["drv_idx"] == 3:
                    n_knurl = 18
                    kr = (2.0 * math.pi * r_drv) / (n_knurl * 3.2)
                    for i in range(n_knurl):
                        ang = math.radians((360.0 / n_knurl) * i)
                        kc = Part.makeCylinder(
                            kr, z_step1 - 1.5,
                            FreeCAD.Vector(r_drv * math.cos(ang), r_drv * math.sin(ang), 0.8),
                        )
                        sock = sock.cut(kc)

                bar.update(65, translate_text("角ドライブ穴とナットソケット穴を加工中...", lang))
                sq_box = Part.makeBox(sq, sq, sq_depth + 1.0, FreeCAD.Vector(-sq * 0.5, -sq * 0.5, -1.0))
                sock = sock.cut(sq_box)

                z_nut0 = H - nut_depth
                sock = sock.cut(self._hex_prism(z_nut0, nut_depth + 1.5, af, 0.0))
                if v["is_12pt"]:
                    sock = sock.cut(self._hex_prism(z_nut0, nut_depth + 1.5, af, 30.0))

                # ボルト突き出し逃げ丸穴
                thru_r = min(af * 0.36, sq * 0.38)
                if thru_r >= 1.5:
                    sock = sock.cut(Part.makeCylinder(thru_r, H + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0)))

                obj = doc.addObject("Part::Feature", f"Socket_{int(v['af'])}mm")
                obj.Shape = sock
                if hasattr(obj, "ViewObject") and obj.ViewObject:
                    obj.ViewObject.ShapeColor = (0.68, 0.72, 0.76)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSocketWrench error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ソケット生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeSocketWrench", Tool_MakeSocketWrench())
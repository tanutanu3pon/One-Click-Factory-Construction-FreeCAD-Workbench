# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeEgi.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts


def _exec_dialog(dlg):
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _find_icon(*names):
    cur = os.path.dirname(os.path.abspath(__file__))
    for _ in range(5):
        icons_dir = os.path.join(cur, "icons")
        if os.path.isdir(icons_dir):
            for n in names:
                p = os.path.join(icons_dir, n)
                if os.path.isfile(p):
                    return p.replace("\\", "/")
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return ""


# (label, L, W, H, arch, hook_hole_d)
_EGI_PRESETS = [
    ("2.5号 (80mm / 秋イカ・ライトエギング)", 80.0, 13.0, 16.5, 4.8, 2.2),
    ("3.0号 (95mm / オールラウンド)", 95.0, 15.0, 19.0, 5.8, 2.5),
    ("3.5号 (108mm / 標準・春イカ対応)", 108.0, 17.0, 21.5, 6.8, 2.8),
    ("4.0号 (122mm / 大型・ディープ用)", 122.0, 19.2, 24.0, 7.8, 3.0),
    ("カスタム寸法", None, None, None, None, None),
]


class EgiDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(EgiDialog, self).__init__(parent)
        self.setWindowTitle("エギ（餌木）の設計")
        self.resize(420, 350)
        layout = QtWidgets.QFormLayout(self)

        self.combo_preset = QtWidgets.QComboBox()
        for item in _EGI_PRESETS:
            self.combo_preset.addItem(item[0])
        self.combo_preset.setCurrentIndex(2)

        self.spin_len = QtWidgets.QDoubleSpinBox()
        self.spin_len.setRange(55.0, 160.0)
        self.spin_len.setValue(108.0)
        self.spin_len.setSuffix(" mm")

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(9.0, 32.0)
        self.spin_w.setValue(17.0)
        self.spin_w.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(11.0, 38.0)
        self.spin_h.setValue(21.5)
        self.spin_h.setSuffix(" mm")

        self.spin_arch = QtWidgets.QDoubleSpinBox()
        self.spin_arch.setRange(2.0, 18.0)
        self.spin_arch.setSingleStep(0.5)
        self.spin_arch.setValue(6.8)
        self.spin_arch.setSuffix(" mm")

        self.spin_kanna_d = QtWidgets.QDoubleSpinBox()
        self.spin_kanna_d.setRange(1.5, 5.5)
        self.spin_kanna_d.setSingleStep(0.1)
        self.spin_kanna_d.setValue(2.8)
        self.spin_kanna_d.setSuffix(" mm")

        self.combo_sinker = QtWidgets.QComboBox()
        self.combo_sinker.addItems([
            "ブレード型キールシンカー別パーツ付き (鉛調整穴あり)",
            "市販・自作シンカー差し込みスリットのみ",
        ])

        layout.addRow("号数プリセット:", self.combo_preset)
        layout.addRow("ボディ長 (L):", self.spin_len)
        layout.addRow("最大幅 (W):", self.spin_w)
        layout.addRow("最大体高 (H):", self.spin_h)
        layout.addRow("エビ反りカーブ量:", self.spin_arch)
        layout.addRow("後端カンナ差し込み穴径:", self.spin_kanna_d)
        layout.addRow("下部シンカー仕様:", self.combo_sinker)

        self.combo_preset.currentIndexChanged.connect(self._on_preset)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _on_preset(self, idx):
        _, L, W, H, arch, kd = _EGI_PRESETS[idx]
        if L is not None:
            self.spin_len.setValue(L)
            self.spin_w.setValue(W)
            self.spin_h.setValue(H)
            self.spin_arch.setValue(arch)
            self.spin_kanna_d.setValue(kd)

    def get_values(self):
        return {
            "L": float(self.spin_len.value()),
            "W": float(self.spin_w.value()),
            "H": float(self.spin_h.value()),
            "arch": float(self.spin_arch.value()),
            "kanna_d": float(self.spin_kanna_d.value()),
            "sinker_mode": self.combo_sinker.currentIndex(),
        }


class Tool_MakeEgi:
    def GetResources(self):
        return {
            "Pixmap": _find_icon("egi.png", "egi.jpg", "fish.png"),
            "MenuText": "エギ（餌木）の作成",
            "ToolTip": "エビ反りシルエット・キールシンカー・カンナ差し込み穴を備えたエギを生成します",
        }

    def _spine_z(self, t, arch):
        # 胸部でゆるやかに盛り上がり、後半で一度くびれて尾端がエビ反りで跳ね上がる曲線
        return arch * (0.55 * math.sin(math.pi * (t ** 0.85)) + 0.72 * (max(0.0, (t - 0.52) / 0.48) ** 2.1))

    def _build_egi_body(self, L, W, H, arch, kanna_d):
        stations = [0.0, 0.05, 0.14, 0.27, 0.40, 0.54, 0.68, 0.82, 0.93, 1.0]
        tail_r = max(kanna_d * 0.5 + 1.3, W * 0.16)
        wires = []

        for t in stations:
            x = t * L
            cz = self._spine_z(t, arch)

            if t <= 0.34:
                u = t / 0.34
                ew = 0.10 + 0.90 * (math.sin(0.5 * math.pi * u) ** 0.88)
                eh = 0.10 + 0.90 * (math.sin(0.5 * math.pi * u) ** 0.82)
            else:
                u = (t - 0.34) / 0.66
                min_ratio_w = (tail_r * 2.0) / W
                min_ratio_h = (tail_r * 2.0) / H
                ew = min_ratio_w + (1.0 - min_ratio_w) * (math.cos(0.5 * math.pi * u) ** 1.35)
                eh = min_ratio_h + (1.0 - min_ratio_h) * (math.cos(0.5 * math.pi * u) ** 1.45)

            hw = max(0.3, (W * 0.5) * ew)
            ht = max(0.3, (H * 0.56) * eh)
            hb = max(0.3, (H * 0.44) * eh)

            # エギ特有の背が丸く腹エッジがシャープなティアドロップ風断面
            pts_r = [
                FreeCAD.Vector(x, 0.0, cz + ht),
                FreeCAD.Vector(x, hw * 0.80, cz + ht * 0.60),
                FreeCAD.Vector(x, hw, cz - hb * 0.05),
                FreeCAD.Vector(x, hw * 0.58, cz - hb * 0.72),
                FreeCAD.Vector(x, 0.0, cz - hb),
            ]
            pts_l = [
                FreeCAD.Vector(x, 0.0, cz - hb),
                FreeCAD.Vector(x, -hw * 0.58, cz - hb * 0.72),
                FreeCAD.Vector(x, -hw, cz - hb * 0.05),
                FreeCAD.Vector(x, -hw * 0.80, cz + ht * 0.60),
                FreeCAD.Vector(x, 0.0, cz + ht),
            ]
            bs_r = Part.BSplineCurve()
            bs_r.interpolate(pts_r)
            bs_l = Part.BSplineCurve()
            bs_l.interpolate(pts_l)
            wires.append(Part.Wire([bs_r.toShape(), bs_l.toShape()]))

        return Part.makeLoft(wires, True, False)

    def _build_keel_sinker(self, L, W, H, arch):
        keel_t = max(2.4, W * 0.20)
        cz_chest = self._spine_z(0.26, arch)
        z_belly = cz_chest - H * 0.42

        pts = [
            FreeCAD.Vector(L * 0.14, 0.0, z_belly + H * 0.22),
            FreeCAD.Vector(L * 0.11, 0.0, z_belly - H * 0.12),
            FreeCAD.Vector(L * 0.20, 0.0, z_belly - H * 0.52),
            FreeCAD.Vector(L * 0.34, 0.0, z_belly - H * 0.44),
            FreeCAD.Vector(L * 0.38, 0.0, z_belly + H * 0.18),
        ]
        pts.append(pts[0])
        face = Part.Face(Part.makePolygon(pts))
        keel = face.extrude(FreeCAD.Vector(0.0, keel_t, 0.0))
        keel.translate(FreeCAD.Vector(0.0, -keel_t * 0.5, 0.0))

        # チューニング・鉛打ち込み用の貫通丸穴2箇所
        h_r = max(1.3, H * 0.075)
        c1 = Part.makeCylinder(h_r, keel_t * 2.0, FreeCAD.Vector(L * 0.22, -keel_t, z_belly - H * 0.30), FreeCAD.Vector(0.0, 1.0, 0.0))
        c2 = Part.makeCylinder(h_r * 0.85, keel_t * 2.0, FreeCAD.Vector(L * 0.30, -keel_t, z_belly - H * 0.26), FreeCAD.Vector(0.0, 1.0, 0.0))
        return keel.cut(Part.makeCompound([c1, c2]))

    def Activated(self):
        lang = get_language()
        dlg = EgiDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        L = vals["L"]
        W = vals["W"]
        H = vals["H"]
        arch = vals["arch"]
        kd = vals["kanna_d"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("EgiDesign")
        doc.openTransaction("CreateEgi")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("エギ（餌木）の作成", lang),
                    initial_text=translate_text("エビ反りボディを成形中...", lang),
                )

                body = self._build_egi_body(L, W, H, arch, kd)

                # 先端ラインアイ
                z_nose = self._spine_z(0.0, arch)
                eye_ring = Part.makeTorus(
                    max(1.8, L * 0.020), max(0.65, L * 0.008),
                    FreeCAD.Vector(0.0, 0.0, z_nose),
                    FreeCAD.Vector(0.0, 1.0, 0.0),
                )
                body = body.fuse(eye_ring)

                bar.update(50, translate_text("目玉ソケット・羽根穴・カンナ穴を加工中...", lang))
                z_eye = self._spine_z(0.14, arch) + H * 0.08
                er = max(1.8, H * 0.12)
                cutters = [
                    Part.makeSphere(er, FreeCAD.Vector(L * 0.14, -W * 0.34, z_eye)),
                    Part.makeSphere(er, FreeCAD.Vector(L * 0.14, W * 0.34, z_eye)),
                    # 羽根（フェザー）差し込み小穴
                    Part.makeCylinder(1.0, W * 0.75, FreeCAD.Vector(L * 0.24, -W * 0.375, self._spine_z(0.24, arch) - H * 0.05), FreeCAD.Vector(0.0, 1.0, 0.0)),
                ]

                # 後端カンナ（傘針シャフト）差し込み穴（尾部の反り勾配に沿わせる）
                z_t1 = self._spine_z(1.0, arch)
                z_t0 = self._spine_z(0.88, arch)
                dir_tail = FreeCAD.Vector(-0.12 * L, 0.0, z_t0 - z_t1)
                dir_tail.normalize()
                hole_depth = L * 0.18
                cutters.append(
                    Part.makeCylinder(
                        kd * 0.5,
                        hole_depth + 2.0,
                        FreeCAD.Vector(L, 0.0, z_t1) - dir_tail * 2.0,
                        dir_tail,
                    )
                )

                # 下部シンカー組み付けスリット
                keel = self._build_keel_sinker(L, W, H, arch)
                slit_t = max(2.4, W * 0.20) + 0.25
                cz_chest = self._spine_z(0.26, arch)
                slit_box = Part.makeBox(
                    L * 0.26, slit_t, H * 0.35,
                    FreeCAD.Vector(L * 0.13, -slit_t * 0.5, cz_chest - H * 0.55),
                )
                cutters.append(slit_box)
                body = body.cut(Part.makeCompound(cutters))

                bar.update(85, translate_text("FreeCADへ出力中...", lang))
                obj_b = doc.addObject("Part::Feature", f"Egi_Body_L{int(L)}")
                obj_b.Shape = body
                if hasattr(obj_b, "ViewObject") and obj_b.ViewObject:
                    obj_b.ViewObject.ShapeColor = (0.92, 0.38, 0.52)
                    obj_b.ViewObject.DisplayMode = "Shaded"

                if vals["sinker_mode"] == 0:
                    keel_trimmed = keel.cut(body) if False else keel
                    obj_s = doc.addObject("Part::Feature", f"Egi_KeelSinker_L{int(L)}")
                    obj_s.Shape = keel_trimmed
                    if hasattr(obj_s, "ViewObject") and obj_s.ViewObject:
                        obj_s.ViewObject.ShapeColor = (0.48, 0.52, 0.56)
                        obj_s.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "エギ（餌木）")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeEgi error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('エギ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeEgi", Tool_MakeEgi())
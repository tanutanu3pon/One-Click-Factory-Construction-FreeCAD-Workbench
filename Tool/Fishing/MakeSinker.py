# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeSinker.py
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


_MATERIALS = [
    ("鉛 (11.34 g/cm3 / 鋳込み原型用)", 11.34),
    ("スチール粒・砂鉄充填 (5.20 g/cm3)", 5.20),
    ("高比重メタルフィラメント (4.00 g/cm3)", 4.00),
    ("砂・小石充填カプセル (2.40 g/cm3)", 2.40),
]


SHELL_DENSITY = 1.24      # カプセルの殻に使う樹脂 (PLA) の比重


class SinkerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(SinkerDialog, self).__init__(parent)
        self.setWindowTitle("オモリ（シンカー）・天秤の設計")
        self.resize(430, 350)
        layout = QtWidgets.QFormLayout(self)

        self.combo_shape = QtWidgets.QComboBox()
        self.combo_shape.addItems([
            "六角オモリ (小田原型・海底転がり防止)",
            "ナス型オモリ (定番ティアドロップ)",
            "ウイング付きジェット風オモリ (浮き上がり翼)",
            "L字遊動天秤アーム ＋ 六角シンカーセット",
        ])

        self.spin_gou = QtWidgets.QDoubleSpinBox()
        self.spin_gou.setRange(1.0, 80.0)
        self.spin_gou.setSingleStep(1.0)
        self.spin_gou.setValue(10.0)
        self.spin_gou.setSuffix(" 号")

        self.combo_mat = QtWidgets.QComboBox()
        for label, _ in _MATERIALS:
            self.combo_mat.addItem(label)

        self.spin_eye_d = QtWidgets.QDoubleSpinBox()
        self.spin_eye_d.setRange(1.6, 6.0)
        self.spin_eye_d.setValue(2.6)
        self.spin_eye_d.setSuffix(" mm")

        self.chk_capsule = QtWidgets.QCheckBox("内部を中空充填カプセル（底フタ式）にする")
        self.chk_capsule.setChecked(False)

        self.lbl_info = QtWidgets.QLabel("")
        self.lbl_info.setStyleSheet("color: #0b5394; font-weight: bold;")

        layout.addRow("オモリ・天秤形状:", self.combo_shape)
        layout.addRow("目標号数 (1号 = 3.75g):", self.spin_gou)
        layout.addRow("想定素材の比重:", self.combo_mat)
        layout.addRow("上部アイ穴径:", self.spin_eye_d)
        layout.addRow("", self.chk_capsule)
        layout.addRow("重量・体積換算:", self.lbl_info)

        self.spin_gou.valueChanged.connect(self._update_info)
        self.combo_mat.currentIndexChanged.connect(self._update_info)
        self._update_info()

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _update_info(self, *args):
        gou = self.spin_gou.value()
        grams = gou * 3.75
        rho = _MATERIALS[self.combo_mat.currentIndex()][1]
        vol_cm3 = grams / rho
        if get_language() == "English":
            text = f"Target weight: {grams:.1f} g  |  Required volume: {vol_cm3:.2f} cm3 ({vol_cm3 * 1000.0:.0f} mm3)"
        else:
            text = f"目標重量: {grams:.1f} g  |  必要体積: {vol_cm3:.2f} cm3 ({vol_cm3 * 1000.0:.0f} mm3)"
        self.lbl_info.setText(text)

    def get_values(self):
        return {
            "s_type": self.combo_shape.currentIndex(),
            "gou": float(self.spin_gou.value()),
            "rho": float(_MATERIALS[self.combo_mat.currentIndex()][1]),
            "eye_d": float(self.spin_eye_d.value()),
            "capsule": bool(self.chk_capsule.isChecked()),
        }


class Tool_MakeSinker:
    def GetResources(self):
        return {
            "Pixmap": _find_icon("sinker.png", "sinker.jpg", "uki.png", "fish.png"),
            "MenuText": "オモリ・天秤の作成",
            "ToolTip": "号数と素材比重から自動寸法逆算する六角/ナス/ジェットオモリと遊動天秤を生成します",
        }

    def _hex_wire(self, r, z):
        pts = [
            FreeCAD.Vector(r * math.cos(math.radians(60.0 * i)), r * math.sin(math.radians(60.0 * i)), z)
            for i in range(6)
        ]
        pts.append(pts[0])
        return Part.makePolygon(pts)

    def _build_hex_sinker(self, target_vol_mm3):
        # 基準スケール s=1 で上下テーパー六角オモリを作って体積比で厳密スケール
        def _make_at(scale):
            h = 38.0 * scale
            rm = 9.5 * scale
            w0 = self._hex_wire(rm * 0.58, 0.0)
            w1 = self._hex_wire(rm, h * 0.30)
            w2 = self._hex_wire(rm * 0.78, h * 0.72)
            w3 = self._hex_wire(rm * 0.30, h)
            return Part.makeLoft([w0, w1, w2, w3], True, True), h, rm

        unit_s, _, _ = _make_at(1.0)
        scale = (target_vol_mm3 / max(1.0, unit_s.Volume)) ** (1.0 / 3.0)
        return _make_at(scale)

    def _build_nasu_sinker(self, target_vol_mm3):
        def _make_at(scale):
            h = 34.0 * scale
            rm = 10.0 * scale
            pts = [
                FreeCAD.Vector(0.0, 0.0, 0.0),
                FreeCAD.Vector(rm * 0.65, 0.0, h * 0.04),
                FreeCAD.Vector(rm, 0.0, h * 0.32),
                FreeCAD.Vector(rm * 0.62, 0.0, h * 0.72),
                FreeCAD.Vector(rm * 0.24, 0.0, h),
                FreeCAD.Vector(0.0, 0.0, h),
            ]
            bs = Part.BSplineCurve()
            bs.interpolate(pts[1:5])
            wire = Part.Wire([
                Part.makeLine(pts[0], pts[1]),
                bs.toShape(),
                Part.makeLine(pts[4], pts[5]),
                Part.makeLine(pts[5], pts[0]),
            ])
            sol = Part.Face(wire).revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)
            return sol, h, rm

        unit_s, _, _ = _make_at(1.0)
        scale = (target_vol_mm3 / max(1.0, unit_s.Volume)) ** (1.0 / 3.0)
        return _make_at(scale)

    def _build_sinker(self, vals, vol_mm3):
        """体積 vol_mm3 の本体に、翼・アイ・空洞を付ける。戻り値: (形, 底フタ, 高さ, 半径, 重さ g)"""
        s_type, rho = vals["s_type"], vals["rho"]
        if s_type == 1:
            sinker, h, rm = self._build_nasu_sinker(vol_mm3)
        else:
            sinker, h, rm = self._build_hex_sinker(vol_mm3)

        # ウイング付きジェット風オモリ
        if s_type == 2:
            wing_t = max(1.8, rm * 0.16)
            wing_span = rm * 2.15
            for idx in range(3):
                pts_w = [
                    FreeCAD.Vector(rm * 0.4, 0.0, h * 0.12),
                    FreeCAD.Vector(wing_span, 0.0, h * 0.16),
                    FreeCAD.Vector(rm * 0.35, 0.0, h * 0.80),
                ]
                pts_w.append(pts_w[0])
                wf = Part.Face(Part.makePolygon(pts_w)).extrude(FreeCAD.Vector(0.0, wing_t, 0.0))
                wf.translate(FreeCAD.Vector(0.0, -wing_t * 0.5, 0.0))
                wf.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), idx * 120.0)
                sinker = sinker.fuse(wf)

        # 上部アイリング結合
        eye_in_r = vals["eye_d"] * 0.5
        ring_t = max(1.8, eye_in_r * 0.95)
        eye_tab = Part.makeCylinder(
            eye_in_r + ring_t, ring_t * 1.3,
            FreeCAD.Vector(0.0, -ring_t * 0.65, h + eye_in_r * 0.7),
            FreeCAD.Vector(0.0, 1.0, 0.0),
        )
        eye_neck = Part.makeCylinder(eye_in_r + ring_t * 0.8, eye_in_r + 3.0, FreeCAD.Vector(0.0, 0.0, h - 2.0))
        eye_hole = Part.makeCylinder(
            eye_in_r, ring_t * 3.0,
            FreeCAD.Vector(0.0, -ring_t * 1.5, h + eye_in_r * 0.7),
            FreeCAD.Vector(0.0, 1.0, 0.0),
        )
        sinker = sinker.fuse(eye_neck).fuse(eye_tab).cut(eye_hole)

        # 中空充填カプセル加工（底栓パーツ付き）
        plug_shape = None
        weight = sinker.Volume / 1000.0 * rho
        if vals["capsule"]:
            if rm < 6.5:
                raise ValueError(
                    "This weight is too small for a hollow capsule. Use a larger number or turn the capsule off."
                    if get_language() == "English" else
                    "この号数は小さすぎて、中空にできません。号数を大きくするか、カプセルをやめてください。")
            cav_r = max(2.6, rm * 0.40)
            cav_h = max(8.0, h * 0.66)
            sinker = sinker.cut(Part.makeCylinder(cav_r, cav_h, FreeCAD.Vector(0.0, 0.0, -1.0)))
            plug_base = Part.makeCylinder(cav_r + 1.8, 2.2)
            plug_insert = Part.makeCylinder(cav_r - 0.18, 5.0, FreeCAD.Vector(0.0, 0.0, 2.2))
            plug_shape = plug_base.fuse(plug_insert)
            # 詰める素材（底フタの差し込み分を除く）と、樹脂の殻の重さ
            fill = math.pi * cav_r ** 2 * max(0.0, cav_h - 1.0 - 5.0)
            weight = (fill * rho + (sinker.Volume + plug_shape.Volume) * SHELL_DENSITY) / 1000.0
            plug_shape.translate(FreeCAD.Vector(rm * 2.5 + 8.0, 0.0, 0.0))
        return sinker, plug_shape, h, rm, weight

    def Activated(self):
        lang = get_language()
        dlg = SinkerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        s_type = vals["s_type"]
        grams = vals["gou"] * 3.75
        vol_mm3 = (grams / vals["rho"]) * 1000.0
        if vals["capsule"]:
            vol_mm3 *= 2.5          # はじめの見当。このあと重さを測って合わせる

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("SinkerDesign")
        doc.openTransaction("CreateSinker")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("オモリ・天秤の作成", lang),
                    initial_text=translate_text("目標号数に合わせて体積逆算モデリング中...", lang),
                )

                # アイ・翼・空洞の分も入れた重さが、目標の号数になるまで本体の大きさを直す
                for _ in range(12):
                    sinker, plug_shape, h, rm, weight = self._build_sinker(vals, vol_mm3)
                    if abs(weight / grams - 1.0) < 0.005:
                        break
                    vol_mm3 *= min(3.0, max(0.2, grams / weight))
                else:
                    raise ValueError(
                        f"The target weight of {grams:.1f} g could not be reached. Use a smaller eye or a larger number."
                        if lang == "English" else
                        f"目標の {grams:.1f} g に合わせられませんでした。アイ穴を小さくするか、号数を大きくしてください。")

                o_s = doc.addObject("Part::Feature", f"Sinker_{int(vals['gou'])}Gou")
                o_s.Shape = sinker
                if hasattr(o_s, "ViewObject") and o_s.ViewObject:
                    o_s.ViewObject.ShapeColor = (0.46, 0.50, 0.55)
                    o_s.ViewObject.DisplayMode = "Shaded"

                if plug_shape is not None:
                    o_p = doc.addObject("Part::Feature", "Sinker_BottomCap")
                    o_p.Shape = plug_shape
                    if hasattr(o_p, "ViewObject") and o_p.ViewObject:
                        o_p.ViewObject.ShapeColor = (0.85, 0.35, 0.22)
                        o_p.ViewObject.DisplayMode = "Shaded"

                # L字遊動天秤アームセット
                if s_type == 3:
                    bar.update(80, translate_text("L字遊動天秤アームを生成中...", lang))
                    arm_r = 1.6
                    arm_l1 = max(55.0, h * 1.4)
                    arm_l2 = max(85.0, h * 2.1)
                    a1 = Part.makeCylinder(arm_r, arm_l1, FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0))
                    elbow = Part.makeSphere(arm_r * 1.6, FreeCAD.Vector(0.0, 0.0, 0.0))
                    a2 = Part.makeCylinder(arm_r, arm_l2, FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.15))
                    e_top = Part.makeTorus(3.6, 1.3, FreeCAD.Vector(0.0, 0.0, arm_l1 + 2.8), FreeCAD.Vector(0.0, 1.0, 0.0))
                    tip_pos = FreeCAD.Vector(1.0, 0.0, 0.15)
                    tip_pos.normalize()
                    tip_pt = tip_pos * (arm_l2 + 2.8)
                    e_tip = Part.makeTorus(3.4, 1.2, tip_pt, FreeCAD.Vector(0.0, 1.0, 0.0))
                    # シンカー掛けスナップスライダー穴
                    slider = Part.makeCylinder(4.2, 10.0, FreeCAD.Vector(-5.0, 0.0, 12.0), FreeCAD.Vector(1.0, 0.0, 0.0))
                    slider_hole = Part.makeCylinder(2.0, 14.0, FreeCAD.Vector(-7.0, 0.0, 12.0), FreeCAD.Vector(1.0, 0.0, 0.0))
                    tenbin = a1.fuse(elbow).fuse(a2).fuse(e_top).fuse(e_tip).fuse(slider.cut(slider_hole))
                    tenbin.translate(FreeCAD.Vector(rm * 2.4 + 18.0, 0.0, arm_r))

                    o_t = doc.addObject("Part::Feature", "Tenbin_Arm")
                    o_t.Shape = tenbin
                    if hasattr(o_t, "ViewObject") and o_t.ViewObject:
                        o_t.ViewObject.ShapeColor = (0.82, 0.85, 0.88)
                        o_t.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "オモリ・天秤")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSinker error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('オモリ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeSinker", Tool_MakeSinker())
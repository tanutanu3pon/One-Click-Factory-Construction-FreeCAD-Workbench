# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeBallBearing.py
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


# (label, d_bore, D_outer, B_width, r_chamfer, n_balls, ball_d)
_BEARING_PRESETS = [
    ("608 (内径8 / 外径22 / 幅7 mm)", 8.0, 22.0, 7.0, 0.3, 7, 3.969),
    ("6000 (内径10 / 外径26 / 幅8 mm)", 10.0, 26.0, 8.0, 0.3, 7, 4.762),
    ("6001 (内径12 / 外径28 / 幅8 mm)", 12.0, 28.0, 8.0, 0.3, 8, 4.762),
    ("6200 (内径10 / 外径30 / 幅9 mm)", 10.0, 30.0, 9.0, 0.6, 7, 5.556),
    ("6202 (内径15 / 外径35 / 幅11 mm)", 15.0, 35.0, 11.0, 0.6, 8, 5.953),
    ("6204 (内径20 / 外径47 / 幅14 mm)", 20.0, 47.0, 14.0, 1.0, 8, 7.938),
    ("カスタム寸法", None, None, None, None, None, None),
]


def _shield_thickness(B):
    return max(0.30, min(0.65, B * 0.06))


def _shield_offset(B, ch):
    """端面からシールド板までの距離（内側の面取り ch/2 より奥）"""
    return max(ch * 0.5 + 0.12, B * 0.08)


class BallBearingDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BallBearingDialog, self).__init__(parent)
        is_en = (get_language() == "English")
        self.setWindowTitle("Deep Groove Ball Bearing Generator" if is_en else "ボールベアリング（深溝玉軸受）作成")
        self.resize(430, 360)

        layout = QtWidgets.QFormLayout(self)

        self.combo_preset = QtWidgets.QComboBox()
        for item in _BEARING_PRESETS:
            self.combo_preset.addItem(item[0])

        self.spin_d = QtWidgets.QDoubleSpinBox()
        self.spin_d.setRange(3.0, 200.0)
        self.spin_d.setValue(8.0)
        self.spin_d.setSuffix(" mm")

        self.spin_D = QtWidgets.QDoubleSpinBox()
        self.spin_D.setRange(10.0, 400.0)
        self.spin_D.setValue(22.0)
        self.spin_D.setSuffix(" mm")

        self.spin_B = QtWidgets.QDoubleSpinBox()
        self.spin_B.setRange(3.0, 120.0)
        self.spin_B.setValue(7.0)
        self.spin_B.setSuffix(" mm")

        self.spin_r = QtWidgets.QDoubleSpinBox()
        self.spin_r.setRange(0.15, 5.0)
        self.spin_r.setSingleStep(0.1)
        self.spin_r.setValue(0.3)
        self.spin_r.setSuffix(" mm")

        self.spin_balls = QtWidgets.QSpinBox()
        self.spin_balls.setRange(5, 24)
        self.spin_balls.setValue(7)

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "開放形・クラウン保持器付き (標準)",
            "両側シールド形 (ZZタイプ)",
            "開放形・保持器なし (軌道断面確認用)"
        ])

        self.chk_split = QtWidgets.QCheckBox(
            "Output rings, balls, and cage/shields as separate objects"
            if is_en
            else "内輪・外輪・鋼球・保持器/シールドを別オブジェクトで色分け出力"
        )
        self.chk_split.setChecked(True)

        layout.addRow("<b>JIS規格プリセット:</b>", self.combo_preset)
        layout.addRow("<b>内径 (d):</b>", self.spin_d)
        layout.addRow("<b>外径 (D):</b>", self.spin_D)
        layout.addRow("<b>幅 (B):</b>", self.spin_B)
        layout.addRow("<b>面取り寸法 (r):</b>", self.spin_r)
        layout.addRow("<b>鋼球の数 (Z):</b>", self.spin_balls)
        layout.addRow("<b>軸受仕様:</b>", self.combo_type)
        layout.addRow("", self.chk_split)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.combo_preset.currentIndexChanged.connect(self._apply_preset)
        self._preset_ball_d = 3.969

    def _apply_preset(self, idx):
        _, d, D, B, r, nb, bd = _BEARING_PRESETS[idx]
        if d is not None:
            self.spin_d.setValue(d)
            self.spin_D.setValue(D)
            self.spin_B.setValue(B)
            self.spin_r.setValue(r)
            self.spin_balls.setValue(nb)
            self._preset_ball_d = bd
        else:
            self._preset_ball_d = None

    def get_values(self):
        idx = self.combo_preset.currentIndex()
        _, pd, pD, pB, _, _, p_bd = _BEARING_PRESETS[idx]
        d = float(self.spin_d.value())
        D = float(self.spin_D.value())
        B = float(self.spin_B.value())
        use_bd = None
        if pd is not None and abs(d - pd) < 1e-3 and abs(D - pD) < 1e-3 and abs(B - pB) < 1e-3:
            use_bd = p_bd
        return {
            "d": d,
            "D": D,
            "B": B,
            "r": float(self.spin_r.value()),
            "n_balls": int(self.spin_balls.value()),
            "spec_type": self.combo_type.currentIndex(),
            "split_objs": self.chk_split.isChecked(),
            "preset_ball_d": use_bd,
        }


class Tool_MakeBallBearing:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "bearing.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "gear.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "ボールベアリング作成",
            "ToolTip": "JIS規格プリセット対応・軌道溝曲率と保持器/シールドを備えた深溝玉軸受を生成します"
        }

    def _create_inner_ring(self, r_in, r_pitch, r_ball, r_groove, B, ch):
        """面取りと深溝軌道R(0.52*Dw)を持つ内輪を単一回転体で生成"""
        zm = B * 0.5
        r_bottom = r_pitch - r_ball
        r_center_g = r_bottom + r_groove

        # 軌道溝が軸受幅をはみ出さない安全な肩外径を算出
        max_dz = max(0.35, zm - ch - 0.35)
        target_depth = r_ball * 0.38
        dz_raw = math.sqrt(max(0.05, 2.0 * r_groove * target_depth - target_depth * target_depth))
        dz = min(dz_raw, max_dz)
        depth = r_groove - math.sqrt(max(0.0, r_groove * r_groove - dz * dz))
        r_shoulder = max(r_in + ch + 0.4, r_bottom + max(0.08, depth))

        p0 = FreeCAD.Vector(r_in + ch, 0.0, 0.0)
        p1 = FreeCAD.Vector(r_shoulder - ch * 0.5, 0.0, 0.0)
        p2 = FreeCAD.Vector(r_shoulder, 0.0, ch * 0.5)
        p3 = FreeCAD.Vector(r_shoulder, 0.0, zm - dz)
        pm = FreeCAD.Vector(r_bottom, 0.0, zm)
        p4 = FreeCAD.Vector(r_shoulder, 0.0, zm + dz)
        p5 = FreeCAD.Vector(r_shoulder, 0.0, B - ch * 0.5)
        p6 = FreeCAD.Vector(r_shoulder - ch * 0.5, 0.0, B)
        p7 = FreeCAD.Vector(r_in + ch, 0.0, B)
        p8 = FreeCAD.Vector(r_in, 0.0, B - ch)
        p9 = FreeCAD.Vector(r_in, 0.0, ch)

        edges = [
            Part.makeLine(p0, p1),
            Part.makeLine(p1, p2),
            Part.makeLine(p2, p3),
            Part.Arc(p3, pm, p4).toShape(),
            Part.makeLine(p4, p5),
            Part.makeLine(p5, p6),
            Part.makeLine(p6, p7),
            Part.makeLine(p7, p8),
            Part.makeLine(p8, p9),
            Part.makeLine(p9, p0),
        ]
        face = Part.Face(Part.Wire(edges))
        return face.revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0), r_shoulder

    def _create_outer_ring(self, r_out, r_pitch, r_ball, r_groove, B, ch):
        """面取りと深溝軌道Rを持つ外輪を単一回転体で生成"""
        zm = B * 0.5
        r_top = r_pitch + r_ball

        max_dz = max(0.35, zm - ch - 0.35)
        target_depth = r_ball * 0.38
        dz_raw = math.sqrt(max(0.05, 2.0 * r_groove * target_depth - target_depth * target_depth))
        dz = min(dz_raw, max_dz)
        depth = r_groove - math.sqrt(max(0.0, r_groove * r_groove - dz * dz))
        r_shoulder = min(r_out - ch - 0.4, r_top - max(0.08, depth))

        p0 = FreeCAD.Vector(r_shoulder + ch * 0.5, 0.0, 0.0)
        p1 = FreeCAD.Vector(r_out - ch, 0.0, 0.0)
        p2 = FreeCAD.Vector(r_out, 0.0, ch)
        p3 = FreeCAD.Vector(r_out, 0.0, B - ch)
        p4 = FreeCAD.Vector(r_out - ch, 0.0, B)
        p5 = FreeCAD.Vector(r_shoulder + ch * 0.5, 0.0, B)
        p6 = FreeCAD.Vector(r_shoulder, 0.0, B - ch * 0.5)
        p7 = FreeCAD.Vector(r_shoulder, 0.0, zm + dz)
        pm = FreeCAD.Vector(r_top, 0.0, zm)
        p8 = FreeCAD.Vector(r_shoulder, 0.0, zm - dz)
        p9 = FreeCAD.Vector(r_shoulder, 0.0, ch * 0.5)

        edges = [
            Part.makeLine(p0, p1),
            Part.makeLine(p1, p2),
            Part.makeLine(p2, p3),
            Part.makeLine(p3, p4),
            Part.makeLine(p4, p5),
            Part.makeLine(p5, p6),
            Part.makeLine(p6, p7),
            Part.Arc(p7, pm, p8).toShape(),
            Part.makeLine(p8, p9),
            Part.makeLine(p9, p0),
        ]
        face = Part.Face(Part.Wire(edges))
        return face.revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0), r_shoulder

    def _create_crown_cage(self, r_pitch, r_ball, n_balls, B):
        """鋼球を抱えるスナップ式クラウン保持器を生成"""
        zm = B * 0.5
        cage_t = max(0.45, min(1.1, r_ball * 0.34))
        z_bot = max(0.45, zm - r_ball * 1.18)
        z_top = min(B - 0.45, zm + r_ball * 0.48)
        if z_top <= z_bot + 0.6:
            return None

        outer_c = Part.makeCylinder(r_pitch + cage_t * 0.5, z_top - z_bot, FreeCAD.Vector(0, 0, z_bot))
        inner_c = Part.makeCylinder(r_pitch - cage_t * 0.5, z_top - z_bot + 1.0, FreeCAD.Vector(0, 0, z_bot - 0.5))
        ring = outer_c.cut(inner_c)

        pockets = []
        r_pocket = r_ball + 0.14
        for i in range(n_balls):
            ang = (2.0 * math.pi * i) / float(n_balls)
            bx = r_pitch * math.cos(ang)
            by = r_pitch * math.sin(ang)
            sp = Part.makeSphere(r_pocket, FreeCAD.Vector(bx, by, zm))
            # 上方スナップ開口円柱
            up_cyl = Part.makeCylinder(
                r_ball * 0.88, B, FreeCAD.Vector(bx, by, zm), FreeCAD.Vector(0, 0, 1)
            )
            pockets.append(sp.fuse(up_cyl))

        try:
            cage = ring.cut(Part.makeCompound(pockets))
            if cage and not cage.isNull() and cage.Solids:
                return cage
        except Exception:
            pass
        return ring

    def _create_zz_shields(self, r_sh_in, r_sh_out, B, ch):
        """両側鋼板シールド (ZZ) を回転体で生成"""
        t_sh = _shield_thickness(B)
        r_id = r_sh_in + 0.22  # 非接触ラビリンス隙間
        r_od = r_sh_out + 0.05
        if r_od <= r_id + 0.8:
            return None

        z_off = _shield_offset(B, ch)
        step = min(0.35, t_sh * 0.7)
        r_mid1 = r_id + (r_od - r_id) * 0.30
        r_mid2 = r_id + (r_od - r_id) * 0.72

        shields = []
        for is_top in (False, True):
            z0 = (B - z_off - t_sh) if is_top else z_off
            sgn = -1.0 if is_top else 1.0
            pts = [
                FreeCAD.Vector(r_id, 0.0, z0),
                FreeCAD.Vector(r_mid1, 0.0, z0),
                FreeCAD.Vector(r_mid1 + 0.3, 0.0, z0 + sgn * step),
                FreeCAD.Vector(r_mid2 - 0.3, 0.0, z0 + sgn * step),
                FreeCAD.Vector(r_mid2, 0.0, z0),
                FreeCAD.Vector(r_od, 0.0, z0),
                FreeCAD.Vector(r_od, 0.0, z0 + t_sh),
                FreeCAD.Vector(r_id, 0.0, z0 + t_sh),
                FreeCAD.Vector(r_id, 0.0, z0),
            ]
            sh = Part.Face(Part.makePolygon(pts)).revolve(
                FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0
            )
            shields.append(sh)
        return Part.makeCompound(shields)

    def Activated(self):
        lang = get_language()
        dlg = BallBearingDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        d = vals["d"]
        D = vals["D"]
        B = vals["B"]
        if D <= d + 4.0:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("寸法エラー", lang),
                translate_text("外径 (D) は内径 (d) より 4mm 以上大きく設定してください。", lang)
            )
            return

        r_in = d * 0.5
        r_out = D * 0.5
        r_pitch = 0.5 * (r_in + r_out)
        radial_span = r_out - r_in
        ch = min(vals["r"], radial_span * 0.14, B * 0.16)

        if vals["preset_ball_d"] is not None:
            ball_d = vals["preset_ball_d"]
        else:
            ball_d = min(radial_span * 0.60, B * 0.64)
            if vals["spec_type"] == 1:      # 鋼球がシールド板に当たらない大きさまで
                t_sh = _shield_thickness(B)
                ball_d = min(ball_d, B - 2.0 * (_shield_offset(B, ch) + t_sh + min(0.35, t_sh * 0.7) + 0.1))
        r_ball = max(0.6, ball_d * 0.5)
        r_groove = r_ball * 1.04  # 曲率半径 0.52 * Dw

        # 鋼球同士が接触しない上限数で安全クランプ
        ratio = min(0.92, r_ball / max(1.0, r_pitch))
        max_balls = max(3, int(math.pi / math.asin(ratio)) - 1)
        n_balls = min(vals["n_balls"], max_balls)

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("MechanicalDesign")
        doc.openTransaction("CreateBallBearing")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ボールベアリング作成", lang),
                    initial_text=translate_text("内輪・外輪の深溝軌道面を生成中...", lang)
                )

                inner_ring, r_sh_in = self._create_inner_ring(r_in, r_pitch, r_ball, r_groove, B, ch)
                outer_ring, r_sh_out = self._create_outer_ring(r_out, r_pitch, r_ball, r_groove, B, ch)

                bar.update(48, translate_text("鋼球をピッチ円上に精密配置中...", lang))
                zm = B * 0.5
                balls = []
                for i in range(n_balls):
                    ang = (2.0 * math.pi * i) / float(n_balls)
                    bx = r_pitch * math.cos(ang)
                    by = r_pitch * math.sin(ang)
                    balls.append(Part.makeSphere(r_ball, FreeCAD.Vector(bx, by, zm)))
                balls_comp = Part.makeCompound(balls)

                extra_part = None
                extra_name = ""
                extra_color = (0.78, 0.66, 0.32)
                if vals["spec_type"] == 0:
                    bar.update(72, translate_text("クラウン保持器を生成中...", lang))
                    extra_part = self._create_crown_cage(r_pitch, r_ball, n_balls, B)
                    extra_name = "Bearing_Cage"
                    extra_color = (0.80, 0.68, 0.34)
                elif vals["spec_type"] == 1:
                    bar.update(72, translate_text("両側シールド板 (ZZ) を生成中...", lang))
                    extra_part = self._create_zz_shields(r_sh_in, r_sh_out, B, ch)
                    extra_name = "Bearing_Shields_ZZ"
                    extra_color = (0.62, 0.65, 0.68)

                bar.update(90, translate_text("FreeCADへ登録中...", lang))
                if vals["split_objs"]:
                    items = [
                        ("Bearing_InnerRing", inner_ring, (0.76, 0.78, 0.82)),
                        ("Bearing_OuterRing", outer_ring, (0.74, 0.76, 0.80)),
                        ("Bearing_Balls", balls_comp, (0.88, 0.90, 0.94)),
                    ]
                    if extra_part is not None:
                        items.append((extra_name, extra_part, extra_color))

                    for name, shp, col in items:
                        o = doc.addObject("Part::Feature", name)
                        o.Shape = shp
                        if hasattr(o, "ViewObject") and o.ViewObject is not None:
                            o.ViewObject.ShapeColor = col
                            o.ViewObject.DisplayMode = "Shaded"
                            try:
                                o.ViewObject.Deviation = 0.10
                            except Exception:
                                pass
                else:
                    all_shapes = [inner_ring, outer_ring, balls_comp]
                    if extra_part is not None:
                        all_shapes.append(extra_part)
                    o = doc.addObject("Part::Feature", "BallBearing_Assembly")
                    o.Shape = Part.makeCompound(all_shapes)
                    if hasattr(o, "ViewObject") and o.ViewObject is not None:
                        o.ViewObject.ShapeColor = (0.76, 0.78, 0.82)
                        o.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "ボールベアリング")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeBallBearing error: {str(e)}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ベアリング生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeBallBearing", Tool_MakeBallBearing())
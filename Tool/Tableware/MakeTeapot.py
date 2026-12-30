# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeTeapot.py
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
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class TeapotDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(TeapotDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Teapot & Kyusu Generator" if is_en else "ティーポット・急須作成")
        self.resize(400, 320)

        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "西洋ティーポット (後ろループ持ち手)",
            "日本急須 (横手ハンドル)"
        ])

        self.spin_body_d = QtWidgets.QDoubleSpinBox()
        self.spin_body_d.setRange(55.0, 240.0)
        self.spin_body_d.setSingleStep(5.0)
        self.spin_body_d.setValue(108.0)
        self.spin_body_d.setSuffix(" mm")

        self.spin_body_h = QtWidgets.QDoubleSpinBox()
        self.spin_body_h.setRange(45.0, 200.0)
        self.spin_body_h.setSingleStep(5.0)
        self.spin_body_h.setValue(88.0)
        self.spin_body_h.setSuffix(" mm")

        self.spin_mouth_d = QtWidgets.QDoubleSpinBox()
        self.spin_mouth_d.setRange(28.0, 160.0)
        self.spin_mouth_d.setSingleStep(2.0)
        self.spin_mouth_d.setValue(58.0)
        self.spin_mouth_d.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(2.0, 8.0)
        self.spin_wall.setSingleStep(0.5)
        self.spin_wall.setValue(3.5)
        self.spin_wall.setSuffix(" mm")

        self.chk_separate_lid = QtWidgets.QCheckBox(
            "Create lid as a separate removable object"
            if is_en
            else "蓋を別オブジェクト（着脱可能）として出力する"
        )
        self.chk_separate_lid.setChecked(True)

        layout.addRow("<b>スタイル:</b>", self.combo_style)
        layout.addRow("<b>胴の最大外径:</b>", self.spin_body_d)
        layout.addRow("<b>本体の高さ:</b>", self.spin_body_h)
        layout.addRow("<b>口径 (蓋の開口径):</b>", self.spin_mouth_d)
        layout.addRow("<b>肉厚:</b>", self.spin_wall)
        layout.addRow("", self.chk_separate_lid)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.spin_body_d.valueChanged.connect(self._sync_limits)
        self._sync_limits()

    def _sync_limits(self, *args):
        max_mouth = max(28.0, round(self.spin_body_d.value() * 0.72, 1))
        self.spin_mouth_d.setMaximum(max_mouth)
        if self.spin_mouth_d.value() > max_mouth:
            self.spin_mouth_d.setValue(max_mouth)

    def get_values(self):
        return {
            "style": self.combo_style.currentIndex(),
            "body_d": float(self.spin_body_d.value()),
            "body_h": float(self.spin_body_h.value()),
            "mouth_d": float(self.spin_mouth_d.value()),
            "wall": float(self.spin_wall.value()),
            "separate_lid": self.chk_separate_lid.isChecked(),
        }


class Tool_MakeTeapot:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "teapot.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "mug.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "ティーポット・急須作成",
            "ToolTip": "西洋ティーポット・日本急須をS字注ぎ口・持ち手・着脱蓋付きで一括生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _body_profile_points(self, r_body, h_body, r_mouth, wall):
        """胴体の外側・内側断面サンプル点列 (r, z) を返す"""
        r_foot = r_body * 0.56
        h_foot = max(3.0, min(6.0, h_body * 0.06))
        r_neck = max(r_mouth + wall * 0.8, r_body * 0.56)

        outer_pts = [
            FreeCAD.Vector(r_foot, 0.0, 0.0),
            FreeCAD.Vector(r_foot, 0.0, h_foot),
            FreeCAD.Vector(r_body * 0.82, 0.0, h_body * 0.16),
            FreeCAD.Vector(r_body, 0.0, h_body * 0.44),
            FreeCAD.Vector(r_body * 0.91, 0.0, h_body * 0.72),
            FreeCAD.Vector(r_neck, 0.0, h_body * 0.90),
            FreeCAD.Vector(r_mouth + wall * 1.15, 0.0, h_body),
        ]

        # 内側点列（口から底へ）。外壁の曲線を肉厚ぶん内側へずらし、肩で外壁を突き破らないようにする
        z_in_bot = max(h_foot + wall * 0.9, wall * 1.35)
        bs = Part.BSplineCurve()
        bs.interpolate(outer_pts[1:])
        u0, u1 = bs.FirstParameter, bs.LastParameter
        n_div = 80
        offset_pts = []
        for i in range(n_div + 1):
            u = u1 + (u0 - u1) * i / float(n_div)
            p = bs.value(u)
            t = bs.tangent(u)[0]
            t_len = max(1e-9, math.hypot(t.x, t.z))
            offset_pts.append((p.x - wall * t.z / t_len, p.z + wall * t.x / t_len))
        # 口の真下は蓋が入るまっすぐな筒。ずらした曲線が口より広がる所から曲線に移る
        z_straight = h_body - max(4.5, wall * 1.5)
        curve = []
        prev = None
        for r, z in offset_pts:
            if not curve:
                if r <= r_mouth or z > z_straight:
                    prev = (r, z)
                    continue
                if prev is not None and prev[0] < r_mouth:
                    f = (r_mouth - prev[0]) / (r - prev[0])
                    curve.append((r_mouth, min(z_straight, prev[1] + (z - prev[1]) * f)))
                else:
                    curve.append((r_mouth, z_straight))
                prev = (r, z)
                continue
            if z <= z_in_bot:
                f = (prev[1] - z_in_bot) / max(1e-9, prev[1] - z)
                curve.append((max(6.0, prev[0] + (r - prev[0]) * f), z_in_bot))
                break
            prev = (r, z)
            if math.hypot(r - curve[-1][0], z - curve[-1][1]) > h_body * 0.07 and z > z_in_bot + h_body * 0.04:
                curve.append(prev)
        if not curve:
            curve.append((r_mouth, z_straight))
        if curve[-1][1] > z_in_bot + 1e-6:
            curve.append((max(6.0, prev[0]), z_in_bot))
        inner_pts = [FreeCAD.Vector(r_mouth, 0.0, h_body)]
        inner_pts += [FreeCAD.Vector(r, 0.0, z) for r, z in curve]
        return outer_pts, inner_pts, z_in_bot

    def _create_body_and_cavity(self, r_body, h_body, r_mouth, wall):
        """中空のポット本体ソリッドと、注ぎ口貫通トリム用の内部空洞ソリッドを生成"""
        outer_pts, inner_pts, z_in_bot = self._body_profile_points(r_body, h_body, r_mouth, wall)

        # 外壁カーブ（高台上端?口外縁）
        bs_out = Part.BSplineCurve()
        bs_out.interpolate(outer_pts[1:])

        # 内壁カーブ（蓋受け段差下端?内底縁）
        bs_in = Part.BSplineCurve()
        bs_in.interpolate(inner_pts[1:])

        p_bot_c = FreeCAD.Vector(0.0, 0.0, 0.0)
        p_in_bot_c = FreeCAD.Vector(0.0, 0.0, z_in_bot)

        edges_body = [
            Part.makeLine(p_bot_c, outer_pts[0]),
            Part.makeLine(outer_pts[0], outer_pts[1]),
            bs_out.toShape(),
            Part.makeLine(outer_pts[-1], inner_pts[0]),
            Part.makeLine(inner_pts[0], inner_pts[1]),
            bs_in.toShape(),
            Part.makeLine(inner_pts[-1], p_in_bot_c),
            Part.makeLine(p_in_bot_c, p_bot_c),
        ]
        body_face = Part.Face(Part.Wire(edges_body))
        body_solid = body_face.revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0)

        # 内部空洞ソリッド（注ぎ口が胴体内側へ突き抜けた部分を綺麗に除去するため）
        p_top_c = FreeCAD.Vector(0.0, 0.0, h_body + 2.0)
        p_top_rim = FreeCAD.Vector(r_mouth - 0.1, 0.0, h_body + 2.0)
        edges_cav = [
            Part.makeLine(p_in_bot_c, inner_pts[-1]),
            bs_in.toShape(),
            Part.makeLine(inner_pts[1], inner_pts[0]),
            Part.makeLine(inner_pts[0], p_top_rim),
            Part.makeLine(p_top_rim, p_top_c),
            Part.makeLine(p_top_c, p_in_bot_c),
        ]
        cav_face = Part.Face(Part.Wire(edges_cav))
        cavity_solid = cav_face.revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0)

        return body_solid, cavity_solid

    def _make_loft_tube(self, spine_pts, radii):
        """点列と各点半径から滑らかな円形断面ロフトチューブを生成"""
        wires = []
        n = len(spine_pts)
        for i, pt in enumerate(spine_pts):
            if i == 0:
                tan = spine_pts[1] - spine_pts[0]
            elif i == n - 1:
                tan = spine_pts[-1] - spine_pts[-2]
            else:
                tan = spine_pts[i + 1] - spine_pts[i - 1]
            if tan.Length < 1e-6:
                tan = FreeCAD.Vector(1, 0, 0)
            else:
                tan.normalize()
            c = Part.makeCircle(max(0.8, radii[i]), pt, tan)
            wires.append(Part.Wire([c]))
        return Part.makeLoft(wires, True, False)

    def _create_spout_pair(self, r_body, h_body, wall):
        """S字注ぎ口の外管ソリッドと貫通穴用の内管カッターを生成"""
        r_base_out = max(wall * 2.2, min(r_body * 0.25, h_body * 0.20))
        r_tip_out = max(wall * 1.55, r_base_out * 0.56)
        spout_w = max(wall * 0.72, 1.8)

        # S字中心線 (+X方向へせり出しつつ上方へ伸びる)
        ctrl = [
            FreeCAD.Vector(r_body * 0.72, 0.0, h_body * 0.30),
            FreeCAD.Vector(r_body * 1.06, 0.0, h_body * 0.36),
            FreeCAD.Vector(r_body * 1.24, 0.0, h_body * 0.66),
            FreeCAD.Vector(r_body * 1.38, 0.0, h_body * 0.94),
            FreeCAD.Vector(r_body * 1.50, 0.0, h_body * 1.02),
        ]
        bs = Part.BSplineCurve()
        bs.interpolate(ctrl)

        n_sec = 10
        p0, p1 = bs.FirstParameter, bs.LastParameter
        pts_out = []
        rad_out = []
        pts_in = []
        rad_in = []

        for i in range(n_sec + 1):
            frac = i / float(n_sec)
            u = p0 + (p1 - p0) * frac
            pt = bs.value(u)
            ro = r_base_out * ((1.0 - frac) ** 0.85) + r_tip_out * (1.0 - ((1.0 - frac) ** 0.85))
            ri = max(1.2, ro - spout_w)
            pts_out.append(pt)
            rad_out.append(ro)
            pts_in.append(pt)
            rad_in.append(ri)

        # 内管カッターは両端をわずかに延長して確実に貫通させる
        t_start = pts_in[1] - pts_in[0]
        t_start.normalize()
        t_end = pts_in[-1] - pts_in[-2]
        t_end.normalize()
        pts_in_ext = [pts_in[0] - t_start * (wall * 2.5)] + pts_in + [pts_in[-1] + t_end * 4.0]
        rad_in_ext = [rad_in[0]] + rad_in + [rad_in[-1]]

        outer_tube = self._make_loft_tube(pts_out, rad_out)
        inner_cutter = self._make_loft_tube(pts_in_ext, rad_in_ext)

        # 先端を水平面よりわずかに上で綺麗にトリム
        tip_z = h_body * 1.03
        trim_box = Part.makeBox(r_body * 3.0, r_body * 3.0, h_body)
        trim_box.translate(FreeCAD.Vector(0.0, -r_body * 1.5, tip_z))
        try:
            trimmed = outer_tube.cut(trim_box)
            if trimmed and not trimmed.isNull() and trimmed.Solids:
                outer_tube = trimmed
        except Exception:
            pass

        return outer_tube, inner_cutter

    def _create_western_handle(self, r_body, h_body, wall):
        """西洋ティーポット用の後ろループハンドル (-X側)"""
        r_sec_y = max(3.5, min(7.0, r_body * 0.095))
        r_sec_n = max(2.8, r_sec_y * 0.72)

        pts = [
            FreeCAD.Vector(-r_body * 0.80, 0.0, h_body * 0.78),
            FreeCAD.Vector(-r_body * 1.18, 0.0, h_body * 0.84),
            FreeCAD.Vector(-r_body * 1.44, 0.0, h_body * 0.68),
            FreeCAD.Vector(-r_body * 1.40, 0.0, h_body * 0.40),
            FreeCAD.Vector(-r_body * 1.16, 0.0, h_body * 0.24),
            FreeCAD.Vector(-r_body * 0.80, 0.0, h_body * 0.24),
        ]
        bs = Part.BSplineCurve()
        bs.interpolate(pts)

        n_sec = 16
        p0, p1 = bs.FirstParameter, bs.LastParameter
        wires = []
        y_axis = FreeCAD.Vector(0.0, 1.0, 0.0)

        for i in range(n_sec + 1):
            frac = i / float(n_sec)
            u = p0 + (p1 - p0) * frac
            pt = bs.value(u)
            tan = bs.tangent(u)[0]
            tan.normalize()
            normal = y_axis.cross(tan)
            if normal.Length < 1e-6:
                normal = FreeCAD.Vector(1, 0, 0)
            else:
                normal.normalize()

            # 握り中央部をわずかに太く、両端をスマートに
            scale = 0.88 + 0.20 * math.sin(math.pi * frac)
            ry = r_sec_y * scale
            rn = r_sec_n * scale
            sec_pts = []
            for j in range(16):
                ang = (2.0 * math.pi * j) / 16.0
                p = pt + (y_axis * (ry * math.cos(ang))) + (normal * (rn * math.sin(ang)))
                sec_pts.append(p)
            c_bs = Part.BSplineCurve()
            c_bs.interpolate(sec_pts, PeriodicFlag=True)
            wires.append(Part.Wire([c_bs.toShape()]))

        return Part.makeLoft(wires, True, False)

    def _create_kyusu_handle(self, r_body, h_body, wall):
        """日本急須用の横手ハンドル (-Y方向へ斜め上向きに伸びる中実/軽量グリップ)"""
        h_len = max(45.0, r_body * 1.15)
        r_root = max(5.0, min(9.5, h_body * 0.10))
        r_tip = max(r_root * 1.45, min(14.0, h_body * 0.16))

        p_start = FreeCAD.Vector(0.0, -r_body * 0.82, h_body * 0.50)
        p_end = FreeCAD.Vector(0.0, -(r_body * 0.82 + h_len), h_body * 0.66)
        axis_vec = p_end - p_start
        length = axis_vec.Length
        dir_vec = FreeCAD.Vector(axis_vec)
        dir_vec.normalize()

        # 胴体との付け根から先端へ向かってわずかに太くなる急須特有のグリップ形状
        cone = Part.makeCone(r_root, r_tip, length)
        rot = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), dir_vec)
        cone.Placement = FreeCAD.Placement(p_start, rot)

        # 先端を滑らかな半球ドームで丸める
        cap = Part.makeSphere(r_tip, p_end)
        # 付け根の首元に補強リングを追加
        collar_pos = p_start + dir_vec * (r_body * 0.18)
        collar = Part.makeTorus(r_root * 1.05, max(1.2, wall * 0.45), collar_pos, dir_vec)

        for tol in (0.0, 1e-3, 1e-2):
            try:
                fused = cone.multiFuse([cap, collar], tol) if tol > 0.0 else cone.multiFuse([cap, collar])
                if fused and not fused.isNull() and fused.Solids:
                    return fused
            except Exception:
                continue
        return Part.makeCompound([cone, cap, collar])

    def _create_lid(self, r_mouth, h_body, wall):
        """落とし込み段差と丸つまみ付きの着脱蓋を生成"""
        clear = 0.55
        r_skirt_out = max(6.0, r_mouth - clear)
        r_skirt_in = max(3.0, r_skirt_out - max(1.8, wall * 0.65))
        skirt_h = max(4.0, min(8.0, wall * 1.8))

        r_flange = r_mouth + wall * 0.95
        dome_h = max(7.0, r_mouth * 0.28)
        knob_r = max(4.5, min(9.5, r_mouth * 0.20))
        knob_neck_r = max(2.2, knob_r * 0.48)
        z_base = h_body + 0.15

        # 蓋本体 (落とし込みスカート + 緩やかなドーム天井)
        pts_lid = [
            FreeCAD.Vector(0.0, 0.0, z_base + dome_h * 0.45),
            FreeCAD.Vector(r_skirt_in, 0.0, z_base + dome_h * 0.35),
            FreeCAD.Vector(r_skirt_in, 0.0, z_base - skirt_h),
            FreeCAD.Vector(r_skirt_out, 0.0, z_base - skirt_h),
            FreeCAD.Vector(r_skirt_out, 0.0, z_base),
            FreeCAD.Vector(r_flange, 0.0, z_base),
            FreeCAD.Vector(r_flange, 0.0, z_base + max(1.8, wall * 0.65)),
            FreeCAD.Vector(r_flange * 0.68, 0.0, z_base + dome_h * 0.78),
            FreeCAD.Vector(knob_neck_r, 0.0, z_base + dome_h),
            FreeCAD.Vector(0.0, 0.0, z_base + dome_h),
            FreeCAD.Vector(0.0, 0.0, z_base + dome_h * 0.45),
        ]
        lid_face = Part.Face(Part.makePolygon(pts_lid))
        lid_body = lid_face.revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0)

        # つまみの首と丸玉
        neck_h = max(3.5, knob_r * 0.85)
        neck = Part.makeCylinder(
            knob_neck_r, neck_h + 1.5, FreeCAD.Vector(0.0, 0.0, z_base + dome_h - 1.0)
        )
        knob_z = z_base + dome_h + neck_h + knob_r * 0.65
        knob = Part.makeSphere(knob_r, FreeCAD.Vector(0.0, 0.0, knob_z))

        for tol in (0.0, 1e-3, 1e-2):
            try:
                fused = lid_body.multiFuse([neck, knob], tol) if tol > 0.0 else lid_body.multiFuse([neck, knob])
                if fused and not fused.isNull() and fused.Solids:
                    return self._safe_remove_splitter(fused)
            except Exception:
                continue
        return Part.makeCompound([lid_body, neck, knob])

    def Activated(self):
        lang = get_language()
        dlg = TeapotDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        r_body = vals["body_d"] * 0.5
        h_body = vals["body_h"]
        r_mouth = min(vals["mouth_d"] * 0.5, r_body * 0.74)
        wall = vals["wall"]
        style = vals["style"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("TablewareDesign")
        doc.openTransaction("CreateTeapot")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ティーポット・急須作成", lang),
                    initial_text=translate_text("本体胴体を回転体生成中...", lang)
                )

                body_solid, cavity_solid = self._create_body_and_cavity(r_body, h_body, r_mouth, wall)

                bar.update(35, translate_text("S字注ぎ口と持ち手を生成中...", lang))
                spout_outer, spout_inner = self._create_spout_pair(r_body, h_body, wall)
                if style == 0:
                    handle_solid = self._create_western_handle(r_body, h_body, wall)
                    base_name = "Teapot"
                    color = (0.92, 0.91, 0.88)
                else:
                    handle_solid = self._create_kyusu_handle(r_body, h_body, wall)
                    base_name = "Kyusu"
                    color = (0.38, 0.25, 0.20)

                bar.update(62, translate_text("本体・注ぎ口・持ち手を一体化し注ぎ穴を貫通中...", lang))
                pot_shape = body_solid
                try:
                    fused = body_solid.multiFuse([spout_outer, handle_solid], 1e-3)
                    if fused and not fused.isNull() and fused.Solids:
                        pot_shape = fused
                except Exception:
                    try:
                        pot_shape = body_solid.fuse(spout_outer).fuse(handle_solid)
                    except Exception:
                        pot_shape = Part.makeCompound([body_solid, spout_outer, handle_solid])

                # 注ぎ口の内管と本体内部空洞を切り抜いて貫通させる
                try:
                    cut1 = pot_shape.cut(spout_inner)
                    if cut1 and not cut1.isNull() and cut1.Solids:
                        pot_shape = cut1
                except Exception:
                    pass
                try:
                    cut2 = pot_shape.cut(cavity_solid)
                    if cut2 and not cut2.isNull() and cut2.Solids:
                        pot_shape = cut2
                except Exception:
                    pass

                pot_shape = self._safe_remove_splitter(pot_shape)

                bar.update(82, translate_text("着脱蓋を生成中...", lang))
                lid_shape = self._create_lid(r_mouth, h_body, wall)

                bar.update(92, translate_text("FreeCADへ登録中...", lang))
                if vals["separate_lid"]:
                    obj_body = doc.addObject("Part::Feature", f"{base_name}_Body")
                    obj_body.Shape = pot_shape
                    obj_lid = doc.addObject("Part::Feature", f"{base_name}_Lid")
                    obj_lid.Shape = lid_shape
                    for o in (obj_body, obj_lid):
                        if hasattr(o, "ViewObject") and o.ViewObject is not None:
                            o.ViewObject.ShapeColor = color
                            o.ViewObject.DisplayMode = "Shaded"
                else:
                    obj_all = doc.addObject("Part::Feature", f"{base_name}_Complete")
                    obj_all.Shape = Part.makeCompound([pot_shape, lid_shape])
                    if hasattr(obj_all, "ViewObject") and obj_all.ViewObject is not None:
                        obj_all.ViewObject.ShapeColor = color
                        obj_all.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "ティーポット・急須")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeTeapot error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create teapot:\n{str(e)}"
                if lang == "English"
                else f"ティーポット・急須の生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeTeapot", Tool_MakeTeapot())
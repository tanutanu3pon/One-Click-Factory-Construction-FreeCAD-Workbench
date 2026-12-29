# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeScrewCase.py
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


class ScrewCaseDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(ScrewCaseDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle(
            "Screw-Top Storage Case Generator" if is_en else "ネジ蓋付き小物ケース作成"
        )
        self.resize(410, 360)

        layout = QtWidgets.QFormLayout(self)

        self.spin_in_d = QtWidgets.QDoubleSpinBox()
        self.spin_in_d.setRange(20.0, 120.0)
        self.spin_in_d.setSingleStep(2.0)
        self.spin_in_d.setValue(46.0)
        self.spin_in_d.setSuffix(" mm")

        self.spin_in_h = QtWidgets.QDoubleSpinBox()
        self.spin_in_h.setRange(16.0, 130.0)
        self.spin_in_h.setSingleStep(2.0)
        self.spin_in_h.setValue(36.0)
        self.spin_in_h.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(2.0, 5.0)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setValue(2.6)
        self.spin_wall.setSuffix(" mm")

        self.spin_pitch = QtWidgets.QDoubleSpinBox()
        self.spin_pitch.setRange(2.4, 5.0)
        self.spin_pitch.setSingleStep(0.2)
        self.spin_pitch.setValue(3.4)
        self.spin_pitch.setSuffix(" mm")

        self.spin_clear = QtWidgets.QDoubleSpinBox()
        self.spin_clear.setRange(0.20, 0.65)
        self.spin_clear.setSingleStep(0.05)
        self.spin_clear.setDecimals(2)
        self.spin_clear.setValue(0.35)
        self.spin_clear.setSuffix(" mm")

        self.combo_div = QtWidgets.QComboBox()
        self.combo_div.addItems([
            "内部仕切りなし",
            "2分割 (センター仕切り)",
            "4分割 (クロス仕切り・薬/ピアス用)"
        ])

        self.combo_place = QtWidgets.QComboBox()
        self.combo_place.addItems([
            "3D印刷向け (蓋を裏返して横に並べる)",
            "外観確認向け (蓋を上に少し浮かせて配置)"
        ])

        self.chk_knurl = QtWidgets.QCheckBox(
            "Add vertical knurled grip grooves" if is_en else "外周に回しやすい縦ローレット（滑り止め溝）を付ける"
        )
        self.chk_knurl.setChecked(True)

        layout.addRow("<b>ケース内径:</b>", self.spin_in_d)
        layout.addRow("<b>収納部の内高さ:</b>", self.spin_in_h)
        layout.addRow("<b>壁・底の肉厚:</b>", self.spin_wall)
        layout.addRow("<b>台形ネジ山のピッチ:</b>", self.spin_pitch)
        layout.addRow("<b>ネジ嵌合クリアランス (3D印刷用):</b>", self.spin_clear)
        layout.addRow("<b>内部仕切り:</b>", self.combo_div)
        layout.addRow("<b>蓋の配置レイアウト:</b>", self.combo_place)
        layout.addRow("", self.chk_knurl)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "in_d": float(self.spin_in_d.value()),
            "in_h": float(self.spin_in_h.value()),
            "wall": float(self.spin_wall.value()),
            "pitch": float(self.spin_pitch.value()),
            "clearance": float(self.spin_clear.value()),
            "div_mode": self.combo_div.currentIndex(),
            "place_mode": self.combo_place.currentIndex(),
            "with_knurl": self.chk_knurl.isChecked(),
        }


class Tool_MakeScrewCase:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "screwcase.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "box.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "ネジ蓋付き小物ケース作成",
            "ToolTip": "3Dプリントでそのまま開閉できる台形ネジ山・ローレット溝・内部仕切り付き小物ケースを生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _ensure_positive_solid(self, shape):
        if shape is not None and not shape.isNull() and shape.Volume < 0.0:
            shape.reverse()
        return shape

    def _thread_profile_dims(self, pitch, depth):
        """3Dプリントに適した約43度フランクの台形ネジ断面寸法 (h_base, h_tip) を返す"""
        h_mid = pitch * 0.215
        half_flank = depth * 0.44
        h_base = min(pitch * 0.42, h_mid + half_flank)
        h_tip = max(0.22, h_mid - half_flank)
        return h_base, h_tip

    def _make_higbee_thread_solid(
        self, r_wall, depth, pitch, z_first, z_last,
        inward=False, overlap=0.50, start_angle_deg=23.0, ruled=False
    ):
        """
        始端・終端が円筒壁の肉厚内部から滑らかに出入りする（Higbee リードイン方式）
        右ネジ台形スレッドソリッドをロフト生成する。
        水平クリップが不要で、端面がすべて壁内部に収まるためブーリアン破綻を防げる。
        """
        h_base, h_tip = self._thread_profile_dims(pitch, depth)
        total_dz = max(pitch * 0.55, z_last - z_first)
        total_turns = total_dz / float(pitch)
        total_rad = 2.0 * math.pi * total_turns

        steps_per_turn = 28 if ruled else 16
        n_steps = max(14, int(math.ceil(total_turns * steps_per_turn)))
        taper_rad = min(math.radians(75.0), total_rad * 0.24)
        bury = min(0.16, overlap * 0.35)

        wires = []
        for k in range(n_steps + 1):
            frac = k / float(n_steps)
            d_ang = total_rad * frac
            ang = math.radians(start_angle_deg) + d_ang
            zk = z_first + total_dz * frac

            if d_ang < taper_rad:
                s = d_ang / max(1e-6, taper_rad)
                tau = 0.5 - 0.5 * math.cos(math.pi * s)
            elif (total_rad - d_ang) < taper_rad:
                s = max(0.0, (total_rad - d_ang) / max(1e-6, taper_rad))
                tau = 0.5 - 0.5 * math.cos(math.pi * s)
            else:
                tau = 1.0

            ca = math.cos(ang)
            sa = math.sin(ang)

            if not inward:
                r_back = max(2.0, r_wall - overlap)
                r_start = r_wall - bury
                r_crest = r_start + ((r_wall + depth) - r_start) * tau
                pts = [
                    FreeCAD.Vector(r_back * ca, r_back * sa, zk - h_base),
                    FreeCAD.Vector(r_back * ca, r_back * sa, zk + h_base),
                    FreeCAD.Vector(r_crest * ca, r_crest * sa, zk + h_tip),
                    FreeCAD.Vector(r_crest * ca, r_crest * sa, zk - h_tip),
                    FreeCAD.Vector(r_back * ca, r_back * sa, zk - h_base),
                ]
            else:
                r_back = r_wall + overlap
                r_start = r_wall + bury
                r_crest = max(2.0, r_start - (r_start - (r_wall - depth)) * tau)
                pts = [
                    FreeCAD.Vector(r_crest * ca, r_crest * sa, zk - h_tip),
                    FreeCAD.Vector(r_crest * ca, r_crest * sa, zk + h_tip),
                    FreeCAD.Vector(r_back * ca, r_back * sa, zk + h_base),
                    FreeCAD.Vector(r_back * ca, r_back * sa, zk - h_base),
                    FreeCAD.Vector(r_crest * ca, r_crest * sa, zk - h_tip),
                ]

            wires.append(Part.makePolygon(pts))

        solid = Part.makeLoft(wires, True, ruled)
        return self._ensure_positive_solid(solid)

    def _has_internal_thread(self, lid_shape, r_lid_inner_root, thread_d, wall, lid_h):
        """
        蓋の内壁谷径 (r_lid_inner_root) より内側の空間に、雌ネジ山ソリッドが
        実際に突出して存在しているかをテスト円柱との交差体積で検証する。
        """
        if lid_shape is None or lid_shape.isNull() or not lid_shape.Solids:
            return False
        r_probe = r_lid_inner_root - thread_d * 0.35
        h_probe = max(2.0, (lid_h - wall) - 1.2)
        probe_cyl = Part.makeCylinder(r_probe, h_probe, FreeCAD.Vector(0.0, 0.0, wall + 0.6))
        try:
            inter = lid_shape.common(probe_cyl)
            return (inter is not None) and (not inter.isNull()) and (inter.Volume > 15.0)
        except Exception:
            return False

    def _has_external_thread(self, body_shape, r_neck_out, thread_d, z_shoulder, z_body_total):
        """本体首部の外周 (r_neck_out) より外側に雄ネジ山が実際に突出しているかを検証する"""
        if body_shape is None or body_shape.isNull() or not body_shape.Solids:
            return False
        h_probe = max(2.0, (z_body_total - z_shoulder) - 1.0)
        z0 = z_shoulder + 0.5
        outer_c = Part.makeCylinder(r_neck_out + thread_d + 1.0, h_probe, FreeCAD.Vector(0.0, 0.0, z0))
        inner_c = Part.makeCylinder(r_neck_out + thread_d * 0.35, h_probe + 0.4, FreeCAD.Vector(0.0, 0.0, z0 - 0.2))
        probe_ring = outer_c.cut(inner_c)
        try:
            inter = body_shape.common(probe_ring)
            return (inter is not None) and (not inter.isNull()) and (inter.Volume > 15.0)
        except Exception:
            return False

    def _make_monolithic_threaded_cavity(self, r_root, depth, pitch, z_bot, z_top, z_t_start, z_t_end):
        """
        フォールバック用: 螺旋のブーリアン結合を使わず、水平断面カム曲線の積層ロフトだけで
        雌ネジ溝つきの蓋内部空洞ソリッドを一発生成する。
        """
        h_base, h_tip = self._thread_profile_dims(pitch, depth)
        u_b = h_base / float(pitch)
        u_t = h_tip / float(pitch)

        def axial_tooth(u_mod):
            # u_mod in [0, 1): 中心 0.5 に台形山を配置
            dist = abs(u_mod - 0.5)
            if dist <= u_t:
                return 1.0
            if dist >= u_b:
                return 0.0
            return (u_b - dist) / max(1e-6, u_b - u_t)

        # Z方向のスライス配列（ネジ区間は1ピッチ14分割で高精細サンプリング）
        dz_step = pitch / 14.0
        z_vals = [z_bot]
        if z_t_start > z_bot + 0.15:
            z_vals.append(z_t_start - 0.05)
        n_tz = max(16, int(math.ceil((z_t_end - z_t_start) / dz_step)))
        for i in range(n_tz + 1):
            z_vals.append(z_t_start + (z_t_end - z_t_start) * (i / float(n_tz)))
        if z_top > z_t_end + 0.15:
            z_vals.append(z_t_end + 0.05)
        z_vals.append(z_top)

        taper_z = min(pitch * 0.45, (z_t_end - z_t_start) * 0.25)
        n_ang = 56  # 半円ごとに28分割し、0度と180度の2頂点固定でシームずれを防止
        half_n = n_ang // 2
        wires = []

        for zv in z_vals:
            if zv <= z_t_start or zv >= z_t_end:
                env = 0.0
            elif (zv - z_t_start) < taper_z:
                s = (zv - z_t_start) / max(1e-6, taper_z)
                env = 0.5 - 0.5 * math.cos(math.pi * s)
            elif (z_t_end - zv) < taper_z:
                s = (z_t_end - zv) / max(1e-6, taper_z)
                env = 0.5 - 0.5 * math.cos(math.pi * s)
            else:
                env = 1.0

            ring_pts = []
            for j in range(n_ang + 1):
                ang = (2.0 * math.pi * j) / float(n_ang)
                if env <= 0.0:
                    rad = r_root
                else:
                    # 右ネジ位相: ang が増えるとネジ山の Z 位置も上がる
                    u_phase = ((zv - z_t_start) / float(pitch) - ang / (2.0 * math.pi)) % 1.0
                    rad = r_root - depth * env * axial_tooth(u_phase)
                ring_pts.append(FreeCAD.Vector(rad * math.cos(ang), rad * math.sin(ang), zv))

            # 閉曲線のシーム回転を防ぐため、上半円・下半円の2本のBSplineエッジで構成
            bs1 = Part.BSplineCurve()
            bs1.interpolate(ring_pts[: half_n + 1])
            bs2 = Part.BSplineCurve()
            bs2.interpolate(ring_pts[half_n:])
            wires.append(Part.Wire([bs1.toShape(), bs2.toShape()]))

        cav = Part.makeLoft(wires, True, True)
        return self._ensure_positive_solid(cav)

    def _make_chamfered_blank(self, r_outer, total_h, ch):
        """底面外周に面取りのついた中実円柱ブランクを回転体で生成"""
        pts = [
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(r_outer - ch, 0.0, 0.0),
            FreeCAD.Vector(r_outer, 0.0, ch),
            FreeCAD.Vector(r_outer, 0.0, total_h),
            FreeCAD.Vector(0.0, 0.0, total_h),
            FreeCAD.Vector(0.0, 0.0, 0.0),
        ]
        blank = Part.Face(Part.makePolygon(pts)).revolve(
            FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0
        )
        return self._ensure_positive_solid(blank)

    def _apply_knurling(self, cyl_shape, r_outer, z_bot, z_top):
        """外周に掴みやすい縦ローレット溝を一括カット"""
        h_zone = z_top - z_bot
        if h_zone < 4.0:
            return cyl_shape
        circum = 2.0 * math.pi * r_outer
        n_grooves = max(20, min(64, int(circum / 3.8)))
        g_r = 0.85
        cutters = []
        for i in range(n_grooves):
            ang = (2.0 * math.pi * i) / float(n_grooves)
            gx = (r_outer + g_r * 0.35) * math.cos(ang)
            gy = (r_outer + g_r * 0.35) * math.sin(ang)
            cutters.append(Part.makeCylinder(g_r, h_zone, FreeCAD.Vector(gx, gy, z_bot)))
        try:
            res = cyl_shape.cut(Part.makeCompound(cutters))
            if res and not res.isNull() and res.Solids:
                return res
        except Exception:
            pass
        return cyl_shape

    def Activated(self):
        lang = get_language()
        dlg = ScrewCaseDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        r_in = vals["in_d"] * 0.5
        in_h = vals["in_h"]
        wall = vals["wall"]
        pitch = vals["pitch"]
        clear = vals["clearance"]

        # クリアランスを差し引いても十分な引っ掛かり深さが残る台形ネジ山高さ
        thread_d = min(pitch * 0.38, max(pitch * 0.33, clear + 0.55))
        h_base, _ = self._thread_profile_dims(pitch, thread_d)

        r_neck_out = r_in + max(1.9, wall * 0.75)
        r_thread_major = r_neck_out + thread_d
        r_lid_inner_root = r_thread_major + clear
        r_outer = r_lid_inner_root + max(2.4, wall * 0.95)

        z_body_total = wall + in_h
        target_neck_h = max(10.5, pitch * 3.2)
        z_shoulder = max(wall + 5.0, z_body_total - target_neck_h)
        eff_neck_h = z_body_total - z_shoulder
        lid_h = wall + eff_neck_h + 0.9
        ch = min(1.2, wall * 0.45)

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("FashionDesign")
        doc.openTransaction("CreateScrewCase")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ネジ蓋付き小物ケース作成", lang),
                    initial_text=translate_text("ケース本体と外周ローレットを生成中...", lang)
                )

                # ==========================================================
                # 1. ケース本体 (ローレット加工を先に済ませてから雄ネジを結合)
                # ==========================================================
                body_outer = self._make_chamfered_blank(r_outer, z_shoulder, ch)
                neck_cyl = Part.makeCylinder(
                    r_neck_out, eff_neck_h + 1.0, FreeCAD.Vector(0.0, 0.0, z_shoulder - 1.0)
                )
                neck_cyl.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 90.0)
                body_blank = body_outer.fuse(neck_cyl)

                if vals["with_knurl"]:
                    body_blank = self._apply_knurling(body_blank, r_outer, ch + 1.5, z_shoulder - 1.5)

                inner_cav = Part.makeCylinder(
                    r_in, in_h + 3.0, FreeCAD.Vector(0.0, 0.0, wall)
                )
                inner_cav.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 180.0)
                body = body_blank.cut(inner_cav)

                bar.update(32, translate_text("本体首部に台形雄ネジを生成・検証中...", lang))
                z_m_first = z_shoulder + h_base + 0.35
                z_m_last = z_body_total - h_base - 0.45
                m_overlap = min(0.55, (r_neck_out - r_in) * 0.45)

                body_threaded = None
                for use_ruled in (False, True):
                    try:
                        male_thread = self._make_higbee_thread_solid(
                            r_neck_out, thread_d, pitch, z_m_first, z_m_last,
                            inward=False, overlap=m_overlap, start_angle_deg=23.0, ruled=use_ruled
                        )
                        for tol in (0.0, 1e-3, 1e-2):
                            cand = body.fuse(male_thread, tol) if tol > 0.0 else body.fuse(male_thread)
                            if self._has_external_thread(cand, r_neck_out, thread_d, z_shoulder, z_body_total):
                                body_threaded = cand
                                break
                        if body_threaded is not None:
                            break
                    except Exception:
                        continue

                if body_threaded is not None:
                    body = body_threaded

                # 内部仕切り
                div_mode = vals["div_mode"]
                if div_mode > 0:
                    div_t = max(1.6, wall * 0.65)
                    div_h = max(6.0, in_h - 2.0)
                    b1 = Part.makeBox(
                        r_in * 2.0 + 1.0, div_t, div_h,
                        FreeCAD.Vector(-r_in - 0.5, -div_t * 0.5, wall - 0.3)
                    )
                    divs = b1
                    if div_mode == 2:
                        b2 = Part.makeBox(
                            div_t, r_in * 2.0 + 1.0, div_h,
                            FreeCAD.Vector(-div_t * 0.5, -r_in - 0.5, wall - 0.3)
                        )
                        divs = b1.fuse(b2)
                    in_env = Part.makeCylinder(r_in + 0.4, div_h + 1.0, FreeCAD.Vector(0, 0, wall - 0.5))
                    divs = divs.common(in_env)
                    try:
                        f_div = body.fuse(divs, 1e-3)
                        if f_div and not f_div.isNull() and f_div.Solids:
                            body = f_div
                    except Exception:
                        pass

                body = self._safe_remove_splitter(body)

                # ==========================================================
                # 2. ネジ蓋 (外周ローレット後に雌ネジを結合し、実在を自動検証)
                # ==========================================================
                bar.update(60, translate_text("キャップ蓋と雌ネジ山を生成・検証中...", lang))
                lid_outer = self._make_chamfered_blank(r_outer, lid_h, ch)
                if vals["with_knurl"]:
                    lid_outer = self._apply_knurling(lid_outer, r_outer, ch + 1.5, lid_h - 1.5)

                lid_bore = Part.makeCylinder(
                    r_lid_inner_root, (lid_h - wall) + 2.0, FreeCAD.Vector(0.0, 0.0, wall)
                )
                lid_bore.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 90.0)
                lid_shell = lid_outer.cut(lid_bore)

                z_f_first = wall + h_base + 0.35
                z_f_last = lid_h - h_base - 0.55
                f_overlap = min(0.65, (r_outer - r_lid_inner_root) * 0.38)

                lid_threaded = None
                # 第1・第2方式: Higbee リードイン雌ネジソリッド融合 (滑らかロフト -> ルールドロフト)
                for use_ruled in (False, True):
                    try:
                        female_thread = self._make_higbee_thread_solid(
                            r_lid_inner_root, thread_d, pitch, z_f_first, z_f_last,
                            inward=True, overlap=f_overlap, start_angle_deg=37.0, ruled=use_ruled
                        )
                        for tol in (0.0, 1e-3, 1e-2):
                            cand = (
                                lid_shell.fuse(female_thread, tol)
                                if tol > 0.0
                                else lid_shell.fuse(female_thread)
                            )
                            if self._has_internal_thread(cand, r_lid_inner_root, thread_d, wall, lid_h):
                                lid_threaded = cand
                                break
                        if lid_threaded is not None:
                            break
                    except Exception:
                        continue

                # 第3方式 (フォールバック): ネジ溝一体ロフトキャビティによる直接くり抜き
                if lid_threaded is None:
                    bar.update(78, translate_text("一体型スクリューキャビティで蓋雌ネジを精密加工中...", lang))
                    threaded_cav = self._make_monolithic_threaded_cavity(
                        r_lid_inner_root, thread_d, pitch,
                        z_bot=wall, z_top=lid_h + 1.5,
                        z_t_start=wall + 0.35, z_t_end=lid_h - 0.55
                    )
                    cand = lid_outer.cut(threaded_cav)
                    if self._has_internal_thread(cand, r_lid_inner_root, thread_d, wall, lid_h):
                        lid_threaded = cand

                if lid_threaded is None:
                    raise RuntimeError(translate_text("蓋の雌ネジ生成の検証に失敗しました。パラメータを少し変えて再試行してください。", lang))

                cleaned_lid = self._safe_remove_splitter(lid_threaded)
                if self._has_internal_thread(cleaned_lid, r_lid_inner_root, thread_d, wall, lid_h):
                    lid = cleaned_lid
                else:
                    lid = lid_threaded

                # 3. 蓋の配置調整
                if vals["place_mode"] == 0:
                    # 3D印刷向け: 蓋を天面下(Z=0)のまま横に並べて配置
                    lid.translate(FreeCAD.Vector(r_outer * 2.0 + 14.0, 0.0, 0.0))
                else:
                    # 外観確認向け: 蓋をひっくり返して本体の上に少し浮かせて配置
                    lid.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(1, 0, 0), 180.0)
                    lid.translate(FreeCAD.Vector(0.0, 0.0, z_body_total + lid_h + 10.0))

                bar.update(92, translate_text("FreeCADへ登録中...", lang))
                obj_body = doc.addObject("Part::Feature", "ScrewCase_Body")
                obj_body.Shape = body
                obj_lid = doc.addObject("Part::Feature", "ScrewCase_Lid")
                obj_lid.Shape = lid

                for o, col in (
                    (obj_body, (0.20, 0.56, 0.68)),
                    (obj_lid, (0.28, 0.66, 0.78)),
                ):
                    if hasattr(o, "ViewObject") and o.ViewObject is not None:
                        o.ViewObject.ShapeColor = col
                        o.ViewObject.DisplayMode = "Shaded"
                        try:
                            o.ViewObject.Deviation = 0.12
                        except Exception:
                            pass

                doc.recompute()
                bundle_parts(doc, "ネジ蓋付き小物ケース")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeScrewCase error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create screw case:\n{str(e)}"
                if lang == "English"
                else f"ネジ蓋付きケースの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeScrewCase", Tool_MakeScrewCase())
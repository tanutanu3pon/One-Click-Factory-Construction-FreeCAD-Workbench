# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeRackPinion.py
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


class RackPinionDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(RackPinionDialog, self).__init__(parent)
        is_en = (get_language() == "English")
        self.setWindowTitle(
            "Involute Rack & Pinion Generator" if is_en else "ラック＆ピニオン（インボリュート歯車）作成"
        )
        self.resize(430, 380)

        layout = QtWidgets.QFormLayout(self)

        self.spin_mod = QtWidgets.QDoubleSpinBox()
        self.spin_mod.setRange(0.5, 12.0)
        self.spin_mod.setSingleStep(0.25)
        self.spin_mod.setValue(2.0)
        self.spin_mod.setSuffix(" mm")

        self.spin_z_pin = QtWidgets.QSpinBox()
        self.spin_z_pin.setRange(10, 80)
        self.spin_z_pin.setValue(18)
        self.spin_z_pin.setSuffix(" 枚" if not is_en else " teeth")

        self.combo_pa = QtWidgets.QComboBox()
        self.combo_pa.addItems(["20.0 deg (JIS/ISO標準)", "14.5 deg", "25.0 deg (高負荷用)"])

        self.spin_face_w = QtWidgets.QDoubleSpinBox()
        self.spin_face_w.setRange(3.0, 80.0)
        self.spin_face_w.setSingleStep(1.0)
        self.spin_face_w.setValue(12.0)
        self.spin_face_w.setSuffix(" mm")

        self.spin_z_rack = QtWidgets.QSpinBox()
        self.spin_z_rack.setRange(4, 40)
        self.spin_z_rack.setValue(12)
        self.spin_z_rack.setSuffix(" 山" if not is_en else " teeth")

        self.spin_rack_h = QtWidgets.QDoubleSpinBox()
        self.spin_rack_h.setRange(4.0, 60.0)
        self.spin_rack_h.setValue(10.0)
        self.spin_rack_h.setSuffix(" mm")

        self.spin_bore = QtWidgets.QDoubleSpinBox()
        self.spin_bore.setRange(2.0, 80.0)
        self.spin_bore.setValue(8.0)
        self.spin_bore.setSuffix(" mm")

        self.combo_bore_type = QtWidgets.QComboBox()
        self.combo_bore_type.addItems([
            "JIS平行キー溝付き丸穴",
            "Dカット軸穴 (フラット面付き)",
            "標準丸穴"
        ])

        self.spin_backlash = QtWidgets.QDoubleSpinBox()
        self.spin_backlash.setRange(0.00, 0.50)
        self.spin_backlash.setSingleStep(0.02)
        self.spin_backlash.setDecimals(2)
        self.spin_backlash.setValue(0.08)
        self.spin_backlash.setSuffix(" mm")

        layout.addRow("<b>モジュール (m):</b>", self.spin_mod)
        layout.addRow("<b>ピニオン歯数 (Z):</b>", self.spin_z_pin)
        layout.addRow("<b>基準圧力角 (α):</b>", self.combo_pa)
        layout.addRow("<b>歯幅 (b):</b>", self.spin_face_w)
        layout.addRow("<b>ラックの歯数:</b>", self.spin_z_rack)
        layout.addRow("<b>ラック背厚 (歯底から背面まで):</b>", self.spin_rack_h)
        layout.addRow("<b>ピニオン軸穴径:</b>", self.spin_bore)
        layout.addRow("<b>軸穴の形状:</b>", self.combo_bore_type)
        layout.addRow("<b>円周バックラッシュ (jt):</b>", self.spin_backlash)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        pa_map = {0: 20.0, 1: 14.5, 2: 25.0}
        return {
            "m": float(self.spin_mod.value()),
            "z_pin": int(self.spin_z_pin.value()),
            "pa_deg": pa_map[self.combo_pa.currentIndex()],
            "face_w": float(self.spin_face_w.value()),
            "z_rack": int(self.spin_z_rack.value()),
            "rack_back": float(self.spin_rack_h.value()),
            "bore_d": float(self.spin_bore.value()),
            "bore_type": self.combo_bore_type.currentIndex(),
            "backlash": float(self.spin_backlash.value()),
        }


class Tool_MakeRackPinion:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "rackpinion.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "gear.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "ラック＆ピニオン作成",
            "ToolTip": "インボリュート関数に基づく精密ピニオンと基準ラックを噛み合い位置で同時生成します"
        }

    def _normalize_positive_solid(self, shape):
        """反転ソリッド（Volume < 0）を正規化し、可能ならスプリッタを除去する"""
        if shape is None or shape.isNull():
            return shape
        try:
            solids = list(getattr(shape, "Solids", []))
            if solids:
                fixed = []
                for s in solids:
                    sc = s.copy()
                    if sc.Volume < 0.0:
                        sc.reverse()
                    fixed.append(sc)
                shape = fixed[0] if len(fixed) == 1 else Part.makeCompound(fixed)
            elif shape.Volume < 0.0:
                shape.reverse()
        except Exception:
            pass
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                shape = cleaned
        except Exception:
            pass
        return shape

    def _jis_keyway_dims(self, d):
        """JIS B 1301 平行キー溝の標準 (幅 b_k, 軸穴側深さ t2) を返す"""
        if d <= 6.0:
            return 2.0, 1.0
        if d <= 8.0:
            return 2.0, 1.0
        if d <= 10.0:
            return 3.0, 1.4
        if d <= 12.0:
            return 4.0, 1.8
        if d <= 17.0:
            return 5.0, 2.3
        if d <= 22.0:
            return 6.0, 2.8
        if d <= 30.0:
            return 8.0, 3.3
        for limit, width, depth in (
            (38.0, 10.0, 3.3), (44.0, 12.0, 3.3), (50.0, 14.0, 3.8), (58.0, 16.0, 4.3),
            (65.0, 18.0, 4.4), (75.0, 20.0, 4.9), (85.0, 22.0, 5.4),
        ):
            if d <= limit:
                return width, depth
        return 22.0, 5.4

    def _make_bore_cutter(self, bore_d, bore_type, height):
        r = bore_d * 0.5
        z0 = -2.0
        h = height + 4.0
        cyl = Part.makeCylinder(r, h, FreeCAD.Vector(0.0, 0.0, z0))

        if bore_type == 0:  # JIS平行キー溝付き丸穴
            bk, t2 = self._jis_keyway_dims(bore_d)
            kw = Part.makeBox(
                bk, r + t2, h,
                FreeCAD.Vector(-bk * 0.5, 0.0, z0)
            )
            try:
                fused = cyl.fuse(kw)
                if fused and not fused.isNull() and fused.Solids:
                    return fused
            except Exception:
                pass
            return Part.makeCompound([cyl, kw])

        if bore_type == 1:  # Dカット軸穴
            flat_y = r - max(0.5, bore_d / 12.0)      # モーター軸は、6mm以下なら0.5mm削ってあるのがふつう
            cut_b = Part.makeBox(
                bore_d + 2.0, bore_d, height + 6.0,
                FreeCAD.Vector(-r - 1.0, flat_y, -3.0)
            )
            try:
                cut_res = cyl.cut(cut_b)
                if cut_res and not cut_res.isNull() and cut_res.Solids:
                    return cut_res
            except Exception:
                pass
            return cyl

        return cyl

    def _build_involute_pinion(self, m, Z, pa_deg, face_w, backlash):
        """真のインボリュート曲線を全周閉ワイヤーで構築し一発押し出しする"""
        alpha = math.radians(pa_deg)
        rp = 0.5 * m * Z
        rb = rp * math.cos(alpha)
        ra = rp + m
        rf = max(1.0, rp - 1.25 * m)

        inv_alpha = math.tan(alpha) - alpha
        psi_b = (math.pi / (2.0 * Z)) - (backlash / (4.0 * rp)) + inv_alpha

        r_start = max(rb, rf)
        n_inv = 9
        for _ in range(10):
            phi_a = math.acos(min(1.0, rb / ra))
            gam_a = psi_b - (math.tan(phi_a) - phi_a)
            if gam_a >= 0.04 / float(Z):
                break
            ra -= 0.03 * m

        inv_samples = []
        for i in range(n_inv + 1):
            rr = r_start + (ra - r_start) * (i / float(n_inv))
            phi = math.acos(min(1.0, rb / rr))
            gam = psi_b - (math.tan(phi) - phi)
            inv_samples.append((rr, gam))

        gam_base = inv_samples[0][1]
        gam_tip = inv_samples[-1][1]
        pitch_ang = (2.0 * math.pi) / float(Z)
        phase0 = -math.pi * 0.5

        def pt_polar(rad, ang):
            return FreeCAD.Vector(rad * math.cos(ang), rad * math.sin(ang), 0.0)

        edges = []
        first_root_pt = None
        prev_end_pt = None

        for k in range(Z):
            th_c = phase0 + k * pitch_ang

            p_root_l = pt_polar(rf, th_c - gam_base)
            if k == 0:
                first_root_pt = p_root_l
            else:
                th_prev_r = (phase0 + (k - 1) * pitch_ang) + gam_base
                th_cur_l = th_c - gam_base
                th_mid_f = 0.5 * (th_prev_r + th_cur_l)
                if abs(th_cur_l - th_prev_r) > 1e-4:
                    edges.append(Part.Arc(prev_end_pt, pt_polar(rf, th_mid_f), p_root_l).toShape())
                else:
                    edges.append(Part.makeLine(prev_end_pt, p_root_l))

            pts_l = [pt_polar(rr, th_c - gm) for (rr, gm) in inv_samples]
            if rb > rf + 1e-4:
                edges.append(Part.makeLine(p_root_l, pts_l[0]))
            else:
                pts_l[0] = p_root_l

            bs_l = Part.BSplineCurve()
            bs_l.interpolate(pts_l)
            edges.append(bs_l.toShape())

            p_tip_l = pts_l[-1]
            pts_r = [pt_polar(rr, th_c + gm) for (rr, gm) in reversed(inv_samples)]
            p_tip_r = pts_r[0]
            if gam_tip > 1e-4:
                edges.append(Part.Arc(p_tip_l, pt_polar(ra, th_c), p_tip_r).toShape())
            else:
                edges.append(Part.makeLine(p_tip_l, p_tip_r))

            p_root_r = pt_polar(rf, th_c + gam_base)
            if rb <= rf + 1e-4:
                pts_r[-1] = p_root_r

            bs_r = Part.BSplineCurve()
            bs_r.interpolate(pts_r)
            edges.append(bs_r.toShape())

            if rb > rf + 1e-4:
                edges.append(Part.makeLine(pts_r[-1], p_root_r))

            prev_end_pt = p_root_r

        th_last_r = (phase0 + (Z - 1) * pitch_ang) + gam_base
        th_first_l = phase0 + 2.0 * math.pi - gam_base
        th_mid_last = 0.5 * (th_last_r + th_first_l)
        edges.append(Part.Arc(prev_end_pt, pt_polar(rf, th_mid_last), first_root_pt).toShape())

        gear_face = Part.Face(Part.Wire(edges))
        solid = gear_face.extrude(FreeCAD.Vector(0.0, 0.0, face_w))
        return self._normalize_positive_solid(solid), rp, rf

    def _build_matching_rack(self, m, z_rack, pa_deg, face_w, rack_back, rp, backlash):
        """
        ピニオン基準円 Y = -rp にピッチ線が一致し、X = 0 に歯溝中心が来て
        ピニオンの -Y 歯山と正確に噛み合う基準ラックを生成する。
        """
        alpha = math.radians(pa_deg)
        tan_a = math.tan(alpha)
        pitch = math.pi * m
        ha = m
        hf = 1.25 * m

        y_pitch = -rp
        y_top = y_pitch + ha
        y_root = y_pitch - hf
        y_bottom = y_root - rack_back

        half_tooth_p = (pitch * 0.25) - (backlash * 0.25)
        dx_add = ha * tan_a
        dx_ded = hf * tan_a

        half_tip = max(0.15 * m, half_tooth_p - dx_add)
        half_base = half_tooth_p + dx_ded

        x_first_c = -(z_rack * 0.5 - 0.5) * pitch
        end_margin = pitch * 0.65
        x_left_end = x_first_c - pitch * 0.5 - end_margin
        x_right_end = -x_left_end

        pts = [
            FreeCAD.Vector(x_left_end, y_bottom, 0.0),
            FreeCAD.Vector(x_left_end, y_root, 0.0),
        ]
        for i in range(z_rack):
            xc = x_first_c + i * pitch
            pts.append(FreeCAD.Vector(xc - half_base, y_root, 0.0))
            pts.append(FreeCAD.Vector(xc - half_tip, y_top, 0.0))
            pts.append(FreeCAD.Vector(xc + half_tip, y_top, 0.0))
            pts.append(FreeCAD.Vector(xc + half_base, y_root, 0.0))

        pts.append(FreeCAD.Vector(x_right_end, y_root, 0.0))
        pts.append(FreeCAD.Vector(x_right_end, y_bottom, 0.0))
        pts.append(pts[0])

        rack = Part.Face(Part.makePolygon(pts)).extrude(FreeCAD.Vector(0.0, 0.0, face_w))
        rack = self._normalize_positive_solid(rack)

        # 両端余白部にZ軸貫通の取付穴（M3/M4相当）を加工
        if rack_back >= 6.0 and end_margin >= 4.0:
            hole_r = min(2.2, rack_back * 0.24)
            y_hole = 0.5 * (y_root + y_bottom)
            cutters = []
            for sx in (-1.0, 1.0):
                xh = sx * (x_right_end - end_margin * 0.48)
                cutters.append(
                    Part.makeCylinder(
                        hole_r, face_w + 4.0,
                        FreeCAD.Vector(xh, y_hole, -2.0),
                        FreeCAD.Vector(0.0, 0.0, 1.0)
                    )
                )
            try:
                rack = rack.cut(Part.makeCompound(cutters))
            except Exception:
                pass

        return self._normalize_positive_solid(rack)

    def Activated(self):
        lang = get_language()
        is_en = (lang == "English")
        dlg = RackPinionDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        m = vals["m"]
        Z = vals["z_pin"]
        rf_est = 0.5 * m * Z - 1.25 * m
        _, t2 = self._jis_keyway_dims(vals["bore_d"]) if vals["bore_type"] == 0 else (0.0, 0.0)
        max_bore_reach = (vals["bore_d"] * 0.5) + t2
        if max_bore_reach >= rf_est * 0.85:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("寸法エラー", lang),
                translate_text(
                    "軸穴径がピニオンの歯底径に対して大きすぎます。軸穴径を小さくするか歯数を増やしてください。",
                    lang
                )
            )
            return

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("MechanicalDesign")
        doc.openTransaction("CreateRackAndPinion")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ラック＆ピニオン作成", lang),
                    initial_text=translate_text("インボリュート曲線からピニオン歯形を生成中...", lang)
                )

                pinion, rp, rf = self._build_involute_pinion(
                    m, Z, vals["pa_deg"], vals["face_w"], vals["backlash"]
                )

                bar.update(45, translate_text("軸穴・キー溝を精密加工中...", lang))
                bore_cutter = self._make_bore_cutter(
                    vals["bore_d"], vals["bore_type"], vals["face_w"]
                )
                cut_pinion = pinion.cut(bore_cutter)
                if cut_pinion and not cut_pinion.isNull() and cut_pinion.Solids:
                    pinion = self._normalize_positive_solid(cut_pinion)

                bar.update(70, translate_text("噛み合い基準ラックを生成中...", lang))
                rack = self._build_matching_rack(
                    m, vals["z_rack"], vals["pa_deg"], vals["face_w"],
                    vals["rack_back"], rp, vals["backlash"]
                )

                bar.update(92, translate_text("FreeCADへ登録中...", lang))
                obj_p = doc.addObject("Part::Feature", f"Involute_Pinion_m{m}_Z{Z}")
                obj_p.Shape = pinion
                obj_r = doc.addObject("Part::Feature", f"Standard_Rack_m{m}")
                obj_r.Shape = rack

                for o, col in (
                    (obj_p, (0.78, 0.68, 0.34)),
                    (obj_r, (0.64, 0.68, 0.72)),
                ):
                    if hasattr(o, "ViewObject") and o.ViewObject is not None:
                        o.ViewObject.ShapeColor = col
                        o.ViewObject.DisplayMode = "Shaded"
                        try:
                            o.ViewObject.Deviation = 0.08
                        except Exception:
                            pass

                doc.recompute()
                bundle_parts(doc, "ラック＆ピニオン")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeRackPinion error: {str(e)}\n")
            QtWidgets.QMessageBox.critical(
                None,
                "Error" if is_en else "エラー",
                f"Failed to generate rack and pinion:\n{str(e)}"
                if is_en
                else f"ラック＆ピニオン生成中にエラーが発生しました:\n{str(e)}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeRackPinion", Tool_MakeRackPinion())
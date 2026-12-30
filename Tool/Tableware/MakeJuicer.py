# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeJuicer.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class JuicerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(JuicerDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Citrus Juicer Generator" if is_en else "シトラスジューサー（レモン絞り器）作成")
        self.resize(410, 340)

        layout = QtWidgets.QFormLayout(self)

        self.spin_bowl_d = QtWidgets.QDoubleSpinBox()
        self.spin_bowl_d.setRange(80.0, 220.0)
        self.spin_bowl_d.setSingleStep(5.0)
        self.spin_bowl_d.setValue(130.0)
        self.spin_bowl_d.setSuffix(" mm")

        self.spin_bowl_h = QtWidgets.QDoubleSpinBox()
        self.spin_bowl_h.setRange(22.0, 90.0)
        self.spin_bowl_h.setSingleStep(2.0)
        self.spin_bowl_h.setValue(38.0)
        self.spin_bowl_h.setSuffix(" mm")

        self.spin_cone_d = QtWidgets.QDoubleSpinBox()
        self.spin_cone_d.setRange(30.0, 120.0)
        self.spin_cone_d.setSingleStep(2.0)
        self.spin_cone_d.setValue(60.0)
        self.spin_cone_d.setSuffix(" mm")

        self.spin_cone_h = QtWidgets.QDoubleSpinBox()
        self.spin_cone_h.setRange(35.0, 130.0)
        self.spin_cone_h.setSingleStep(2.0)
        self.spin_cone_h.setValue(62.0)
        self.spin_cone_h.setSuffix(" mm")

        self.spin_ribs = QtWidgets.QSpinBox()
        self.spin_ribs.setRange(6, 16)
        self.spin_ribs.setValue(10)
        self.spin_ribs.setSuffix(" 本" if not is_en else " ribs")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(1.8, 6.0)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setValue(2.6)
        self.spin_wall.setSuffix(" mm")

        self.chk_strainer = QtWidgets.QCheckBox(
            "Add seed-strainer shelf with radial slots"
            if is_en
            else "種止めスリット棚（果汁落とし穴付き）を設ける"
        )
        self.chk_strainer.setChecked(True)

        layout.addRow("<b>受け皿の外径:</b>", self.spin_bowl_d)
        layout.addRow("<b>受け皿の高さ:</b>", self.spin_bowl_h)
        layout.addRow("<b>絞りコーンの最大径:</b>", self.spin_cone_d)
        layout.addRow("<b>絞りコーンの全高 (底面から):</b>", self.spin_cone_h)
        layout.addRow("<b>絞りリブ (羽根) の本数:</b>", self.spin_ribs)
        layout.addRow("<b>肉厚:</b>", self.spin_wall)
        layout.addRow("", self.chk_strainer)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.spin_bowl_d.valueChanged.connect(self._sync_limits)
        self.spin_bowl_h.valueChanged.connect(self._sync_limits)
        self._sync_limits()

    def _sync_limits(self, *args):
        max_cd = max(30.0, round(self.spin_bowl_d.value() * 0.62, 1))
        self.spin_cone_d.setMaximum(max_cd)
        if self.spin_cone_d.value() > max_cd:
            self.spin_cone_d.setValue(max_cd)

        min_ch = round(self.spin_bowl_h.value() + 12.0, 1)
        self.spin_cone_h.setMinimum(min_ch)
        if self.spin_cone_h.value() < min_ch:
            self.spin_cone_h.setValue(min_ch)

    def get_values(self):
        return {
            "bowl_d": float(self.spin_bowl_d.value()),
            "bowl_h": float(self.spin_bowl_h.value()),
            "cone_d": float(self.spin_cone_d.value()),
            "cone_h": float(self.spin_cone_h.value()),
            "ribs": int(self.spin_ribs.value()),
            "wall": float(self.spin_wall.value()),
            "with_strainer": self.chk_strainer.isChecked(),
        }


class Tool_MakeJuicer:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "juicer.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "sara.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "シトラスジューサー作成",
            "ToolTip": "放射状絞り羽根・種止めスリット棚・注ぎ口を備えたレモン絞り器を生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _cone_radius_at(self, t_norm, r_cone):
        """高さ正規化座標 t_norm (0.0=裾 -> 1.0=頂点) に対する絞りコーン半径"""
        t_c = max(0.0, min(1.0, t_norm))
        # 滑らかな弾丸?レモン型カーブ
        return r_cone * math.sqrt(max(0.0, 1.0 - (t_c ** 1.65)))

    def _create_bowl_and_cone(self, r_bowl, h_bowl, r_cone, h_cone, wall):
        """受け皿＋中央の絞りコーン一体回転体を生成"""
        r_bot = r_bowl * 0.78
        r_in_top = max(r_cone + 10.0, r_bowl - wall)
        r_in_bot = max(r_cone + 4.0, r_bot - wall)
        z_cone_base = wall + (h_bowl - wall) * 0.12

        # 絞りコーンの輪郭を密にサンプリング（頂点 -> 裾）
        cone_pts = []
        n_c = 16
        for i in range(n_c + 1):
            t_norm = 1.0 - (i / float(n_c))
            rr = self._cone_radius_at(t_norm, r_cone)
            zz = z_cone_base + (h_cone - z_cone_base) * t_norm
            cone_pts.append(FreeCAD.Vector(rr, 0.0, zz))

        # 受け皿の底面 -> 外壁 -> フチ -> 内壁 -> 内底 -> コーン裾 -> コーン頂点 -> 軸
        p_origin = FreeCAD.Vector(0.0, 0.0, 0.0)
        p_bot_edge = FreeCAD.Vector(r_bot, 0.0, 0.0)
        p_rim_out = FreeCAD.Vector(r_bowl, 0.0, h_bowl)
        p_rim_in = FreeCAD.Vector(r_in_top, 0.0, h_bowl)
        p_in_bot = FreeCAD.Vector(r_in_bot, 0.0, wall)
        p_cone_foot = FreeCAD.Vector(r_cone + wall * 0.5, 0.0, wall)

        bs_cone = Part.BSplineCurve()
        bs_cone.interpolate(cone_pts)

        edges = [
            Part.makeLine(p_origin, p_bot_edge),
            Part.makeLine(p_bot_edge, p_rim_out),
            Part.makeLine(p_rim_out, p_rim_in),
            Part.makeLine(p_rim_in, p_in_bot),
            Part.makeLine(p_in_bot, p_cone_foot),
            Part.makeLine(p_cone_foot, cone_pts[-1]),
            bs_cone.toShape(),
            Part.makeLine(cone_pts[0], p_origin),
        ]
        face = Part.Face(Part.Wire(edges))
        solid = face.revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0)
        return solid, z_cone_base

    def _create_single_rib(self, r_cone, z_cone_base, h_cone, ribs_count):
        """コーン側面に沿って張り出す1本の絞り羽根（先端が丸いテーパーブレード）を生成"""
        max_rib_out = max(3.0, min(6.5, r_cone * 0.19))
        # 本数が多いほど羽根の根元幅をスリムにして重なりを防ぐ
        circum_pitch = (2.0 * math.pi * r_cone) / float(max(6, ribs_count))
        half_base_w = max(1.2, min(3.2, circum_pitch * 0.24))
        half_tip_w = max(0.45, half_base_w * 0.34)

        n_layers = 10
        wires = []
        for i in range(n_layers + 1):
            frac = i / float(n_layers)
            # 裾の少し上(0.03)から頂点の少し下(0.95)まで滑らかに立ち上がる
            t_norm = 0.03 + 0.92 * frac
            rc = self._cone_radius_at(t_norm, r_cone)
            zc = z_cone_base + (h_cone - z_cone_base) * t_norm

            # 張り出し量: 中腹で最大、裾と頂点で滑らかにゼロ近くへ収束
            env = math.sin(math.pi * frac) ** 0.72
            rib_out = max(0.4, max_rib_out * env)
            r_in = max(0.3, rc - min(2.0, r_cone * 0.08))
            r_out = rc + rib_out

            bw = half_base_w * (0.45 + 0.55 * env)
            tw = half_tip_w * (0.50 + 0.50 * env)

            # 台形＋丸先風の6点断面（水平Z=zc面内）
            pts = [
                FreeCAD.Vector(r_in, -bw, zc),
                FreeCAD.Vector(r_out - tw, -tw, zc),
                FreeCAD.Vector(r_out, 0.0, zc),
                FreeCAD.Vector(r_out - tw, tw, zc),
                FreeCAD.Vector(r_in, bw, zc),
                FreeCAD.Vector(r_in, -bw, zc),
            ]
            wires.append(Part.makePolygon(pts))

        return Part.makeLoft(wires, True, False)

    def _create_strainer_shelf(self, r_bowl, h_bowl, r_cone, wall):
        """種止めスリット穴を備えたドーナツ状のストレーナー棚板を生成"""
        z_shelf = h_bowl * 0.62
        t_shelf = max(2.0, wall * 0.90)
        # 受け皿のテーパー内壁位置に確実に食い込ませる
        r_bot = r_bowl * 0.78
        r_wall_at_z = r_bot + (r_bowl - r_bot) * (z_shelf / float(h_bowl))
        r_outer = r_wall_at_z - wall * 0.35
        r_inner = max(4.0, r_cone * 0.86)

        if r_outer <= r_inner + 6.0:
            return None

        ring = Part.makeCylinder(
            r_outer, t_shelf, FreeCAD.Vector(0, 0, z_shelf)
        ).cut(
            Part.makeCylinder(r_inner, t_shelf + 2.0, FreeCAD.Vector(0, 0, z_shelf - 1.0))
        )

        # 放射状の細長い種止めスリット（幅約3.0mmで種が落ちない寸法）
        r_slot_start = r_cone + 3.2
        r_slot_end = r_outer - wall - 3.5
        if r_slot_end <= r_slot_start + 3.0:
            return None  # 穴を開ける幅が無い。穴無しの棚は果汁をふさぐので付けない

        slot_w = min(3.2, max(2.2, (r_slot_end - r_slot_start) * 0.16))
        slot_len = r_slot_end - r_slot_start
        r_mid = (r_slot_start + r_slot_end) * 0.5

        n_slots = max(12, min(28, int((2.0 * math.pi * r_mid) / (slot_w * 2.4))))
        # 長丸（スタジアム型）の縦カッターを作成
        c1 = Part.makeCylinder(slot_w * 0.5, t_shelf + 4.0, FreeCAD.Vector(r_slot_start + slot_w * 0.5, 0, z_shelf - 2.0))
        c2 = Part.makeCylinder(slot_w * 0.5, t_shelf + 4.0, FreeCAD.Vector(r_slot_end - slot_w * 0.5, 0, z_shelf - 2.0))
        rect = Part.makeBox(
            max(0.5, slot_len - slot_w), slot_w, t_shelf + 4.0,
            FreeCAD.Vector(r_slot_start + slot_w * 0.5, -slot_w * 0.5, z_shelf - 2.0)
        )
        base_slot = c1.fuse(c2).fuse(rect)

        slots = []
        for i in range(n_slots):
            ang = (360.0 / float(n_slots)) * i
            # 注ぎ口(+X方向)付近の1?2本はわずかに短くしても良いが全周均等でOK
            sc = base_slot.copy()
            sc.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), ang)
            slots.append(sc)

        try:
            cut_ring = ring.cut(Part.makeCompound(slots))
            if cut_ring and not cut_ring.isNull() and cut_ring.Solids:
                return cut_ring
        except Exception:
            pass
        return ring

    def _add_pouring_lip(self, bowl_shape, r_bowl, h_bowl, wall):
        """+X側のフチに注ぎやすいV字リップ（注ぎ口）を追加"""
        lip_len = max(8.0, r_bowl * 0.16)
        lip_w = max(10.0, r_bowl * 0.22)
        lip_h = max(8.0, h_bowl * 0.34)

        # 外側のV字くちばしと内側くり抜きを簡易ロフトで作成
        w_root = Part.makePolygon([
            FreeCAD.Vector(r_bowl - wall * 1.6, -lip_w * 0.5, h_bowl),
            FreeCAD.Vector(r_bowl - wall * 1.6, lip_w * 0.5, h_bowl),
            FreeCAD.Vector(r_bowl - wall * 1.6, 0.0, h_bowl - lip_h),
            FreeCAD.Vector(r_bowl - wall * 1.6, -lip_w * 0.5, h_bowl),
        ])
        w_tip = Part.makePolygon([
            FreeCAD.Vector(r_bowl + lip_len, -lip_w * 0.24, h_bowl + 1.5),
            FreeCAD.Vector(r_bowl + lip_len, lip_w * 0.24, h_bowl + 1.5),
            FreeCAD.Vector(r_bowl + lip_len, 0.0, h_bowl - lip_h * 0.42),
            FreeCAD.Vector(r_bowl + lip_len, -lip_w * 0.24, h_bowl + 1.5),
        ])
        lip_outer = Part.makeLoft([w_root, w_tip], True, True)

        in_off = max(1.6, wall * 0.82)
        w_in_root = Part.makePolygon([
            FreeCAD.Vector(r_bowl - wall * 3.5, -(lip_w * 0.5 - in_off), h_bowl + 2.5),
            FreeCAD.Vector(r_bowl - wall * 3.5, (lip_w * 0.5 - in_off), h_bowl + 2.5),
            FreeCAD.Vector(r_bowl - wall * 3.5, 0.0, h_bowl - lip_h + in_off * 1.4),
            FreeCAD.Vector(r_bowl - wall * 3.5, -(lip_w * 0.5 - in_off), h_bowl + 2.5),
        ])
        w_in_tip = Part.makePolygon([
            FreeCAD.Vector(r_bowl + lip_len + 3.0, -max(1.2, lip_w * 0.20 - in_off * 0.5), h_bowl + 3.5),
            FreeCAD.Vector(r_bowl + lip_len + 3.0, max(1.2, lip_w * 0.20 - in_off * 0.5), h_bowl + 3.5),
            FreeCAD.Vector(r_bowl + lip_len + 3.0, 0.0, h_bowl - lip_h * 0.42 + in_off * 1.1),
            FreeCAD.Vector(r_bowl + lip_len + 3.0, -max(1.2, lip_w * 0.20 - in_off * 0.5), h_bowl + 3.5),
        ])
        lip_cutter = Part.makeLoft([w_in_root, w_in_tip], True, True)

        try:
            fused = bowl_shape.fuse(lip_outer)
            cut_res = fused.cut(lip_cutter)
            if cut_res and not cut_res.isNull() and cut_res.Solids:
                return cut_res
        except Exception:
            pass
        return bowl_shape

    def Activated(self):
        lang = get_language()
        dlg = JuicerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        r_bowl = vals["bowl_d"] * 0.5
        h_bowl = vals["bowl_h"]
        r_cone = min(vals["cone_d"] * 0.5, r_bowl * 0.65)
        h_cone = max(h_bowl + 10.0, vals["cone_h"])
        ribs = vals["ribs"]
        wall = vals["wall"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("TablewareDesign")
        doc.openTransaction("CreateCitrusJuicer")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("シトラスジューサー作成", lang),
                    initial_text=translate_text("受け皿と中央絞りコーンを生成中...", lang)
                )

                base_solid, z_cone_base = self._create_bowl_and_cone(r_bowl, h_bowl, r_cone, h_cone, wall)

                bar.update(35, translate_text("放射状の絞り羽根を生成中...", lang))
                base_rib = self._create_single_rib(r_cone, z_cone_base, h_cone, ribs)
                rib_solids = []
                for i in range(ribs):
                    ang = (360.0 / float(ribs)) * i
                    rc = base_rib.copy()
                    rc.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), ang)
                    rib_solids.append(rc)

                add_parts = list(rib_solids)
                if vals["with_strainer"]:
                    bar.update(58, translate_text("種止めスリット棚を生成中...", lang))
                    shelf = self._create_strainer_shelf(r_bowl, h_bowl, r_cone, wall)
                    if shelf is not None:
                        add_parts.append(shelf)

                bar.update(75, translate_text("全パーツを一体化し注ぎ口を成形中...", lang))
                final_shape = base_solid
                for tol in (0.0, 1e-3, 1e-2):
                    try:
                        fused = (
                            base_solid.multiFuse(add_parts, tol)
                            if tol > 0.0
                            else base_solid.multiFuse(add_parts)
                        )
                        if fused and not fused.isNull() and fused.Solids:
                            final_shape = fused
                            break
                    except Exception:
                        continue
                else:
                    final_shape = Part.makeCompound([base_solid] + add_parts)

                final_shape = self._add_pouring_lip(final_shape, r_bowl, h_bowl, wall)
                final_shape = self._safe_remove_splitter(final_shape)

                bar.update(92, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", "Citrus_Juicer")
                obj.Shape = final_shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.96, 0.88, 0.35)
                    obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeJuicer error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create citrus juicer:\n{str(e)}"
                if lang == "English"
                else f"シトラスジューサーの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeJuicer", Tool_MakeJuicer())
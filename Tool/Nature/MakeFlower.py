# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeFlower.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class FlowerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(FlowerDialog, self).__init__(parent)
        self.setWindowTitle("3D花びら・花製造工場")
        self.resize(380, 280)

        layout = QtWidgets.QFormLayout(self)

        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems([
            "花全体 (Full Flower)",
            "花びら1枚のみ (Single Petal)"
        ])

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "サクラ (Cherry Blossom)",
            "バラ (Rose)",
            "チューリップ (Tulip)",
            "ユリ (Lily)",
            "ヒマワリ (Sunflower)"
        ])

        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(5.0, 500.0)
        self.spin_size.setValue(30.0)
        self.spin_size.setSuffix(" mm")

        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(0.2, 10.0)
        self.spin_thick.setValue(1.0)
        self.spin_thick.setSingleStep(0.1)
        self.spin_thick.setSuffix(" mm")

        layout.addRow("<b>出力モード:</b>", self.combo_mode)
        layout.addRow("<b>花の種類:</b>", self.combo_type)
        layout.addRow("<b>花びらの長さ (花全体の幅は約2倍):</b>", self.spin_size)
        layout.addRow("<b>花びらの肉厚:</b>", self.spin_thick)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "is_full": self.combo_mode.currentIndex() == 0,
            "flower_idx": self.combo_type.currentIndex(),
            "size": self.spin_size.value(),
            "thick": self.spin_thick.value()
        }


class Tool_MakeFlower:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "flower.png").replace('\\', '/')
        return {
            'Pixmap': icon_path,
            'MenuText': "花びら・花の作成",
            'ToolTip': "サクラ・バラ・チューリップ等の花びら単体または中心で一体結合した花全体を生成します"
        }

    def make_section_wire(self, w, c, z, thick, y):
        """B-スプライン補間により花びらの断面プロファイルを作成"""
        w = max(w, 0.5)
        thick = max(thick, 0.2)

        p0 = FreeCAD.Vector(-w / 2.0, y, z)
        p1 = FreeCAD.Vector(0.0, y, z + c)
        p2 = FreeCAD.Vector(w / 2.0, y, z)

        p2_b = FreeCAD.Vector(w / 2.0, y, z - thick)
        p1_b = FreeCAD.Vector(0.0, y, z + c - thick)
        p0_b = FreeCAD.Vector(-w / 2.0, y, z - thick)

        bs_top = Part.BSplineCurve()
        bs_top.interpolate([p0, p1, p2])
        edge_top = bs_top.toShape()

        edge_r = Part.makeLine(p2, p2_b)

        bs_bot = Part.BSplineCurve()
        bs_bot.interpolate([p2_b, p1_b, p0_b])
        edge_bot = bs_bot.toShape()

        edge_l = Part.makeLine(p0_b, p0)

        return Part.Wire([edge_top, edge_r, edge_bot, edge_l])

    def create_single_petal(self, flower_idx, L, thick):
        """原点 (t=0.0) から先端 (t=1.0) まで連続した花びら1枚のソリッドを生成"""
        profiles = []

        # 1. サクラ
        if flower_idx == 0:
            params = [
                (0.00, L * 0.12, L * 0.02, 0.00),
                (0.40, L * 0.75, L * 0.10, L * 0.05),
                (0.80, L * 0.85, L * 0.06, L * 0.10),
                (1.00, L * 0.70, L * 0.02, L * 0.12)
            ]
        # 2. バラ
        elif flower_idx == 1:
            params = [
                (0.00, L * 0.18, L * 0.05, 0.00),
                (0.40, L * 0.85, L * 0.25, L * 0.15),
                (0.80, L * 0.95, L * 0.15, L * 0.25),
                (1.00, L * 0.65, -L * 0.05, L * 0.20)
            ]
        # 3. チューリップ
        elif flower_idx == 2:
            params = [
                (0.00, L * 0.20, L * 0.06, 0.00),
                (0.40, L * 0.80, L * 0.40, L * 0.10),
                (0.75, L * 0.85, L * 0.35, L * 0.30),
                (1.00, L * 0.30, L * 0.10, L * 0.50)
            ]
        # 4. ユリ
        elif flower_idx == 3:
            params = [
                (0.00, L * 0.12, L * 0.03, 0.00),
                (0.40, L * 0.38, L * 0.08, L * 0.06),
                (0.75, L * 0.32, L * 0.04, L * 0.02),
                (1.00, L * 0.06, -L * 0.04, -L * 0.20)
            ]
        # 5. ヒマワリ
        else:
            params = [
                (0.00, L * 0.14, L * 0.02, 0.00),
                (0.45, L * 0.32, L * 0.06, L * 0.03),
                (0.82, L * 0.24, L * 0.03, L * 0.05),
                (1.00, L * 0.05, L * 0.01, L * 0.03)
            ]

        for t, w, c, z in params:
            y = L * t
            wire = self.make_section_wire(w, c, z, thick, y)
            profiles.append(wire)

        petal_solid = Part.makeLoft(profiles, True)

        # サクラ先端のV字切れ込みカット（厚肉設定でも確実に貫通するZ範囲）
        if flower_idx == 0:
            try:
                notch_w = L * 0.20
                notch_h = L * 0.15
                z_cut_min = -(L * 2.0 + thick * 2.5)
                z_cut_len = (L * 4.0 + thick * 5.0)

                p1 = FreeCAD.Vector(0.0, L - notch_h, z_cut_min)
                p2 = FreeCAD.Vector(-notch_w, L + L * 0.5, z_cut_min)
                p3 = FreeCAD.Vector(notch_w, L + L * 0.5, z_cut_min)

                cutter_wire = Part.makePolygon([p1, p2, p3, p1])
                cutter_face = Part.Face(cutter_wire)
                cutter_solid = cutter_face.extrude(FreeCAD.Vector(0.0, 0.0, z_cut_len))
                petal_solid = petal_solid.cut(cutter_solid)
            except Exception:
                pass

        return petal_solid

    def _make_revolved_core(self, r_bot, z_bot, dome_poles_xz):
        """
        XZ平面の制御点列から自己交差のない花芯・花托の回転ソリッドを生成する。
        底面をフラットに閉じるため、3Dプリント時のベッド接地安定性も確保する。
        """
        p_bot_center = FreeCAD.Vector(0.0, 0.0, z_bot)
        p_bot_rim = FreeCAD.Vector(r_bot, 0.0, z_bot)
        p_top_center = dome_poles_xz[-1]

        edge_bot = Part.makeLine(p_bot_center, p_bot_rim)

        bs_dome = Part.BSplineCurve()
        bs_dome.buildFromPoles([p_bot_rim] + dome_poles_xz)
        edge_dome = bs_dome.toShape()

        edge_axis = Part.makeLine(p_top_center, p_bot_center)

        wire = Part.Wire([edge_bot, edge_dome, edge_axis])
        face = Part.Face(wire)
        return face.revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0)

    def _create_flower_center_core(self, flower_idx, L, thick):
        """
        花の種類に応じた中央の花芯（円盤・蕾芯・雌しべ柱）および花托ソリッドを生成し、
        (core_solid, core_radius) を返す。すべての花びらの根元がこの内部に結合される。
        """
        # 1. サクラ（ふっくら丸い花芯ドーム ＋ 花托ベース）
        if flower_idx == 0:
            r_core = max(L * 0.16, thick * 0.70)
            r_bot = r_core * 0.75
            z_bot = -(thick * 1.15 + L * 0.03)
            z_top = L * 0.10 + thick * 0.35
            poles = [
                FreeCAD.Vector(r_core, 0.0, z_bot * 0.20),
                FreeCAD.Vector(r_core * 1.02, 0.0, z_top * 0.55),
                FreeCAD.Vector(r_core * 0.45, 0.0, z_top),
                FreeCAD.Vector(0.0, 0.0, z_top)
            ]
            return self._make_revolved_core(r_bot, z_bot, poles), r_core

        # 2. バラ（中央の蕾芯バッド ＋ 3層の花弁根元を支える花托）
        elif flower_idx == 1:
            r_core = max(L * 0.22, thick * 0.85)
            r_bot = r_core * 0.75
            z_bot = -(thick * 1.20 + L * 0.04)
            z_top = L * 0.32 + thick * 0.35
            poles = [
                FreeCAD.Vector(r_core * 1.05, 0.0, z_bot * 0.15),
                FreeCAD.Vector(r_core * 0.85, 0.0, z_top * 0.30),
                FreeCAD.Vector(r_core * 0.55, 0.0, z_top * 0.75),
                FreeCAD.Vector(r_core * 0.22, 0.0, z_top),
                FreeCAD.Vector(0.0, 0.0, z_top)
            ]
            return self._make_revolved_core(r_bot, z_bot, poles), r_core

        # 3. チューリップ（花托ベース ＋ カップ中央の雌しべ柱）
        elif flower_idx == 2:
            r_core = max(L * 0.20, thick * 0.85)
            r_bot = r_core * 0.75
            z_bot = -(thick * 1.20 + L * 0.04)
            z_top = L * 0.35 + thick * 0.35
            r_pistil = max(L * 0.055, thick * 0.30)
            poles = [
                FreeCAD.Vector(r_core * 1.05, 0.0, 0.0),
                FreeCAD.Vector(r_core * 0.75, 0.0, z_top * 0.22),
                FreeCAD.Vector(r_pistil * 0.95, 0.0, z_top * 0.40),
                FreeCAD.Vector(r_pistil * 1.25, 0.0, z_top * 0.92),
                FreeCAD.Vector(r_pistil * 0.50, 0.0, z_top),
                FreeCAD.Vector(0.0, 0.0, z_top)
            ]
            return self._make_revolved_core(r_bot, z_bot, poles), r_core

        # 4. ユリ（6枚の花被片を束ねる花托ドーム ＋ 中央めしべ柱）
        elif flower_idx == 3:
            r_core = max(L * 0.17, thick * 0.80)
            r_bot = r_core * 0.75
            z_bot = -(thick * 1.20 + L * 0.04)
            z_top = L * 0.28 + thick * 0.35
            r_pistil = max(L * 0.045, thick * 0.25)
            poles = [
                FreeCAD.Vector(r_core * 1.05, 0.0, 0.0),
                FreeCAD.Vector(r_core * 0.70, 0.0, z_top * 0.24),
                FreeCAD.Vector(r_pistil * 0.90, 0.0, z_top * 0.45),
                FreeCAD.Vector(r_pistil * 1.30, 0.0, z_top * 0.92),
                FreeCAD.Vector(r_pistil * 0.50, 0.0, z_top),
                FreeCAD.Vector(0.0, 0.0, z_top)
            ]
            return self._make_revolved_core(r_bot, z_bot, poles), r_core

        # 5. ヒマワリ（中央の大きな丸い花芯円盤ディスク）
        else:
            r_disk = max(L * 0.38, thick * 1.25)
            r_bot = r_disk * 0.78
            z_bot = -(thick * 1.25 + L * 0.04)
            z_edge = L * 0.03 + thick * 0.35
            z_top = L * 0.13 + thick * 0.55
            poles = [
                FreeCAD.Vector(r_disk * 1.02, 0.0, z_bot * 0.25),
                FreeCAD.Vector(r_disk * 1.03, 0.0, z_edge),
                FreeCAD.Vector(r_disk * 0.88, 0.0, z_top * 0.78),
                FreeCAD.Vector(r_disk * 0.45, 0.0, z_top),
                FreeCAD.Vector(0.0, 0.0, z_top)
            ]
            return self._make_revolved_core(r_bot, z_bot, poles), r_disk

    def _place_petal(self, template_petal, azimuth_deg, tilt_deg, radial_offset, z_offset=0.0):
        """
        ローカル仰角回転 (tilt_deg) と放射方向オフセット (radial_offset, z_offset) を適用したのち、
        Z軸周りに方位角 (azimuth_deg) 回転させて偏心なく放射対称に配置する
        """
        p = template_petal.copy()
        rot_x = FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), tilt_deg)
        plc_local = FreeCAD.Placement(FreeCAD.Vector(0.0, radial_offset, z_offset), rot_x)

        rot_z = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), azimuth_deg)
        plc_azim = FreeCAD.Placement(FreeCAD.Vector(0.0, 0.0, 0.0), rot_z)

        p.Placement = plc_azim.multiply(plc_local)
        return p

    def _unify_flower_parts(self, core_solid, petal_solids):
        """中心コアと全花びらをブーリアン結合し、空中に浮いたパーツのない一体ソリッドにする"""
        if not petal_solids:
            return core_solid

        for tol in (0.0, 1e-3, 1e-2):
            try:
                fused = (
                    core_solid.multiFuse(petal_solids, tol)
                    if tol > 0.0
                    else core_solid.multiFuse(petal_solids)
                )
                if fused and not fused.isNull() and len(fused.Solids) == 1 and fused.isValid():
                    return fused
            except Exception:
                continue

        try:
            fused = core_solid.multiFuse(petal_solids, 1e-3)
            if fused and not fused.isNull() and len(fused.Solids) >= 1:
                return fused
        except Exception:
            pass

        acc = core_solid
        all_ok = True
        for p in petal_solids:
            try:
                nxt = acc.fuse(p)
                if nxt and not nxt.isNull() and len(nxt.Solids) >= 1:
                    acc = nxt
                else:
                    all_ok = False
                    break
            except Exception:
                all_ok = False
                break

        if all_ok:
            return acc

        return Part.makeCompound([core_solid] + petal_solids)

    def create_full_flower(self, flower_idx, L, thick, progress_cb=None, lang="日本語"):
        """花芯・花托コアを中心に配置し、全花びらの根元を食い込ませて一体ソリッド化する"""
        core_solid, core_r = self._create_flower_center_core(flower_idx, L, thick)
        petals = []

        # 1. サクラ（5枚 ＋ 花芯ドーム）
        if flower_idx == 0:
            petal_base = self.create_single_petal(0, L * 0.96, thick)
            r_off = min(L * 0.04, core_r * 0.35)
            for i in range(5):
                petals.append(self._place_petal(petal_base, i * 72.0, 10.0, r_off, 0.0))

        # 2. バラ（内層ほど立ち上がり外層ほど開くロゼット3層・15枚 ＋ 中心蕾コア）
        elif flower_idx == 1:
            layers = [
                (3, 0.62, 42.0, 0.0,  min(L * 0.04, core_r * 0.25), thick * 0.25),
                (5, 0.82, 26.0, 24.0, min(L * 0.06, core_r * 0.35), thick * 0.10),
                (7, 1.00, 12.0, 12.0, min(L * 0.08, core_r * 0.45), 0.0)
            ]
            for count, len_ratio, tilt, offset_ang, r_off, z_off in layers:
                tmpl = self.create_single_petal(1, L * len_ratio, thick)
                step_ang = 360.0 / float(count)
                for i in range(count):
                    petals.append(
                        self._place_petal(tmpl, offset_ang + i * step_ang, tilt, r_off, z_off)
                    )

        # 3. チューリップ（偏心修正済みの内3枚＋外3枚カップ配置 ＋ 花托・雌しべコア）
        elif flower_idx == 2:
            tmpl_in = self.create_single_petal(2, L * 0.96, thick)
            tmpl_out = self.create_single_petal(2, L * 1.00, thick)
            r_off_in = min(L * 0.04, core_r * 0.28)
            r_off_out = min(L * 0.06, core_r * 0.38)

            for i in range(3):
                petals.append(
                    self._place_petal(tmpl_in, i * 120.0, 18.0, r_off_in, thick * 0.15)
                )
                petals.append(
                    self._place_petal(tmpl_out, i * 120.0 + 60.0, 12.0, r_off_out, 0.0)
                )

        # 4. ユリ（内花被片3枚＋外花被片3枚 ＋ 花托・めしべコア）
        elif flower_idx == 3:
            tmpl_in = self.create_single_petal(3, L * 0.96, thick)
            tmpl_out = self.create_single_petal(3, L * 1.04, thick)
            r_off_in = min(L * 0.04, core_r * 0.30)
            r_off_out = min(L * 0.05, core_r * 0.38)

            for i in range(3):
                petals.append(
                    self._place_petal(tmpl_in, i * 120.0, 30.0, r_off_in, thick * 0.20)
                )
                petals.append(
                    self._place_petal(tmpl_out, i * 120.0 + 60.0, 18.0, r_off_out, 0.0)
                )

        # 5. ヒマワリ（大きな中央花芯円盤 ＋ 内部に深く食い込む外周16枚・内周16枚の2重配置）
        else:
            num_petals = 16
            step_ang = 360.0 / float(num_petals)

            tmpl_out = self.create_single_petal(4, L * 0.72, thick)
            tmpl_in = self.create_single_petal(4, L * 0.66, thick)

            # 花芯円盤 (半径 core_r) の内側深くから放射状に配置して確実に一体結合させる
            r_off_out = core_r * 0.68
            r_off_in = core_r * 0.62

            for i in range(num_petals):
                petals.append(
                    self._place_petal(tmpl_out, i * step_ang, 4.0, r_off_out, -thick * 0.10)
                )
            for i in range(num_petals):
                petals.append(
                    self._place_petal(
                        tmpl_in, i * step_ang + (step_ang * 0.5), 11.0, r_off_in, thick * 0.22
                    )
                )

        if progress_cb:
            msg = (
                "Fusing petals and flower center into a single solid..."
                if lang == "English"
                else "花芯と花びらを中心で一体結合（ソリッド化）中..."
            )
            progress_cb(70, msg)

        unified_shape = self._unify_flower_parts(core_solid, petals)
        return unified_shape, core_r

    def _apply_flower_colors(self, obj, flower_idx, is_full, core_r, thick):
        """ベースカラーを設定し、花全体モードでは中央花芯の露出面を自然に色分けする"""
        petal_colors = [
            (1.00, 0.82, 0.88),  # サクラピンク
            (0.90, 0.15, 0.25),  # ローズレッド
            (0.95, 0.35, 0.20),  # チューリップオレンジ
            (0.95, 0.95, 0.90),  # ユリホワイト
            (0.98, 0.80, 0.10)   # ヒマワリイエロー
        ]
        base_col = petal_colors[flower_idx]
        obj.ViewObject.ShapeColor = base_col

        # バラ（中央も同色の蕾花弁）または花びら単体モードは単色仕上げ
        if not is_full or flower_idx == 1 or core_r <= 0.0:
            return

        center_colors = {
            0: (0.96, 0.85, 0.35),  # サクラ花芯：淡い花粉イエロー
            2: (0.82, 0.88, 0.25),  # チューリップ雌しべ：イエローグリーン
            3: (0.92, 0.65, 0.18),  # ユリ花芯：花粉アンバーゴールド
            4: (0.28, 0.16, 0.07),  # ヒマワリ花芯円盤：ダークブラウン
        }
        c_col = center_colors.get(flower_idx)
        if c_col is None:
            return

        try:
            faces = obj.Shape.Faces
            if not faces:
                return
            r_limit = core_r + 0.25
            z_limit = -thick * 0.35
            diffuse_list = []
            has_center_face = False

            for f in faces:
                bb = f.BoundBox
                max_xy = max(abs(bb.XMin), abs(bb.XMax), abs(bb.YMin), abs(bb.YMax))
                if max_xy <= r_limit and f.CenterOfMass.z >= z_limit:
                    diffuse_list.append(c_col)
                    has_center_face = True
                else:
                    diffuse_list.append(base_col)

            if has_center_face and len(diffuse_list) == len(faces):
                obj.ViewObject.DiffuseColor = diffuse_list
        except Exception:
            pass

    def Activated(self):
        lang = get_language()

        d = FlowerDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(d) != QtWidgets.QDialog.Accepted:
            return
        vals = d.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("FlowerDesign")

        is_full = vals["is_full"]
        flower_idx = vals["flower_idx"]
        size = vals["size"]
        thick = vals["thick"]

        doc.openTransaction("CreateFlower")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("3D花びら・花製造工場", lang),
                    initial_text=translate_text("花びらの曲面を生成中...", lang)
                )

                flower_names = ["Sakura", "Rose", "Tulip", "Lily", "Sunflower"]
                base_name = flower_names[flower_idx]
                core_r = 0.0

                if is_full:
                    bar.update(35, translate_text("花びらを1枚ずつ組み立て複合化中...", lang))
                    shape, core_r = self.create_full_flower(
                        flower_idx, size, thick, progress_cb=bar.update, lang=lang
                    )
                    obj_name = f"{base_name}_Full"
                else:
                    bar.update(50, translate_text("花びら単体を生成中...", lang))
                    shape = self.create_single_petal(flower_idx, size, thick)
                    obj_name = f"{base_name}_Petal"

                bar.update(90, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", obj_name)
                obj.Shape = shape

                self._apply_flower_colors(obj, flower_idx, is_full, core_r, thick)
                obj.ViewObject.DisplayMode = "Flat Lines"

                bar.update(100, translate_text("完了しました！", lang))

            doc.commitTransaction()
            doc.recompute()
            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Flower creation error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"An error occurred during creation:\n{str(e)}"
                if lang == "English"
                else f"生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Ring_MakeFlower', Tool_MakeFlower())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeBuckle.py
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


class BuckleDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BuckleDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Belt & Strap Buckle Generator" if is_en else "ベルト・ストラップ用バックル作成")
        self.resize(420, 340)

        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "サイドリリースバックル (差し込み式・オス/メス)",
            "ピンバックル (ベルト枠＋可動ピン)",
            "ラダーロック (コキ・長さ調整パーツ)"
        ])

        self.spin_strap_w = QtWidgets.QDoubleSpinBox()
        self.spin_strap_w.setRange(15.0, 60.0)
        self.spin_strap_w.setSingleStep(1.0)
        self.spin_strap_w.setValue(25.0)
        self.spin_strap_w.setSuffix(" mm")

        self.spin_strap_t = QtWidgets.QDoubleSpinBox()
        self.spin_strap_t.setRange(1.0, 6.0)
        self.spin_strap_t.setSingleStep(0.2)
        self.spin_strap_t.setValue(2.2)
        self.spin_strap_t.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(1.8, 6.0)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setValue(2.6)
        self.spin_wall.setSuffix(" mm")

        self.spin_clear = QtWidgets.QDoubleSpinBox()
        self.spin_clear.setRange(0.15, 0.80)
        self.spin_clear.setSingleStep(0.05)
        self.spin_clear.setDecimals(2)
        self.spin_clear.setValue(0.30)
        self.spin_clear.setSuffix(" mm")

        self.chk_separate = QtWidgets.QCheckBox(
            "Output multi-part mechanisms as separate objects"
            if is_en
            else "複数パーツ（オス・メス／ピン）を別オブジェクトで出力する"
        )
        self.chk_separate.setChecked(True)

        layout.addRow("<b>バックル形式:</b>", self.combo_style)
        layout.addRow("<b>対応ベルト・テープ幅:</b>", self.spin_strap_w)
        layout.addRow("<b>対応ベルト厚み:</b>", self.spin_strap_t)
        layout.addRow("<b>本体フレーム肉厚:</b>", self.spin_wall)
        layout.addRow("<b>嵌合クリアランス (遊び):</b>", self.spin_clear)
        layout.addRow("", self.chk_separate)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.combo_style.currentIndexChanged.connect(self._sync_ui)
        self._sync_ui()

    def _sync_ui(self, *args):
        is_multi = (self.combo_style.currentIndex() in (0, 1))
        self.chk_separate.setEnabled(is_multi)
        self.spin_clear.setEnabled(is_multi)

    def get_values(self):
        return {
            "style": self.combo_style.currentIndex(),
            "strap_w": float(self.spin_strap_w.value()),
            "strap_t": float(self.spin_strap_t.value()),
            "wall": float(self.spin_wall.value()),
            "clear": float(self.spin_clear.value()),
            "separate": self.chk_separate.isChecked(),
        }


class Tool_MakeBuckle:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "buckle.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "button.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "ベルト・バックル作成",
            "ToolTip": "サイドリリース・ピンバックル・ラダーロックをベルト幅に合わせて生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _make_rounded_rect_wire(self, x0, x1, y0, y1, r, z_val=0.0):
        """XY平面 (Z=z_val) 上に自己交差のない角丸長方形ワイヤーを生成"""
        if x0 > x1:
            x0, x1 = x1, x0
        if y0 > y1:
            y0, y1 = y1, y0

        dx = max(0.2, x1 - x0)
        dy = max(0.2, y1 - y0)
        rad = max(0.0, min(r, dx * 0.45, dy * 0.45))

        if rad < 0.08:
            pts = [
                FreeCAD.Vector(x0, y0, z_val),
                FreeCAD.Vector(x1, y0, z_val),
                FreeCAD.Vector(x1, y1, z_val),
                FreeCAD.Vector(x0, y1, z_val),
                FreeCAD.Vector(x0, y0, z_val),
            ]
            return Part.makePolygon(pts)

        s = rad * math.sqrt(0.5)
        p0 = FreeCAD.Vector(x0 + rad, y0, z_val)
        p1 = FreeCAD.Vector(x1 - rad, y0, z_val)
        p2 = FreeCAD.Vector(x1, y0 + rad, z_val)
        p3 = FreeCAD.Vector(x1, y1 - rad, z_val)
        p4 = FreeCAD.Vector(x1 - rad, y1, z_val)
        p5 = FreeCAD.Vector(x0 + rad, y1, z_val)
        p6 = FreeCAD.Vector(x0, y1 - rad, z_val)
        p7 = FreeCAD.Vector(x0, y0 + rad, z_val)

        m_br = FreeCAD.Vector((x1 - rad) + s, (y0 + rad) - s, z_val)
        m_tr = FreeCAD.Vector((x1 - rad) + s, (y1 - rad) + s, z_val)
        m_tl = FreeCAD.Vector((x0 + rad) - s, (y1 - rad) + s, z_val)
        m_bl = FreeCAD.Vector((x0 + rad) - s, (y0 + rad) - s, z_val)

        return Part.Wire([
            Part.makeLine(p0, p1),
            Part.Arc(p1, m_br, p2).toShape(),
            Part.makeLine(p2, p3),
            Part.Arc(p3, m_tr, p4).toShape(),
            Part.makeLine(p4, p5),
            Part.Arc(p5, m_tl, p6).toShape(),
            Part.makeLine(p6, p7),
            Part.Arc(p7, m_bl, p0).toShape(),
        ])

    def _extrude_rounded_rect(self, x0, x1, y0, y1, r, z0, height):
        wire = self._make_rounded_rect_wire(x0, x1, y0, y1, r, z0)
        return Part.Face(wire).extrude(FreeCAD.Vector(0.0, 0.0, height))

    def _create_side_release(self, vals):
        """差し込み式サイドリリースバックル（メス受け側＋オス差し込み側の2パーツ）を生成"""
        w_strap = vals["strap_w"]
        t_strap = vals["strap_t"]
        wall = vals["wall"]
        clear = vals["clear"]

        w_in = w_strap + 4.0
        w_out = w_in + 2.0 * wall
        wall_z = max(1.6, wall * 0.72)
        h_in = max(3.6, t_strap + 1.8)
        h_out = h_in + 2.0 * wall_z

        # 腕は薄い板バネ。押し込む量に対して曲げひずみが 2 % 以下になる長さを取る
        arm_t = 1.8
        hook_out = min(wall, 3.0)                 # 爪が窓へ出る量
        arm_len = math.sqrt(1.5 * arm_t * (hook_out + clear) / 0.02)
        l_chamber = max(w_strap * 0.72, (arm_len + 1.0) / 0.60)
        slot_x = max(3.6, t_strap * 1.65)
        l_fem_loop = slot_x + wall * 2.4
        l_fem = l_chamber + l_fem_loop

        # 1. メス側（受けソケット: X = -l_fem .. 0）
        fem_body = self._extrude_rounded_rect(
            -l_fem, 0.0, -w_out * 0.5, w_out * 0.5, min(4.5, wall * 1.4), 0.0, h_out
        )
        # 差し込みポケット内部空間
        pocket_cut = self._extrude_rounded_rect(
            -l_chamber, 2.0, -w_in * 0.5, w_in * 0.5, 1.0, wall_z, h_in
        )
        # 左右ロック爪解除用の指押し窓
        d3 = l_chamber * 0.60          # 爪の後ろ（引っ掛かる面）
        d4 = d3 + 1.0
        d5 = l_chamber * 0.80          # ここから先が差し込みの斜面
        d6 = l_chamber - 1.0
        win_x0 = -(d6 - 0.6)
        win_x1 = -(d3 - clear * 0.5)
        side_win_cut = self._extrude_rounded_rect(
            win_x0, win_x1, -w_out * 0.70, w_out * 0.70, 2.0, wall_z, h_in
        )
        # 後端ベルト通しスリット
        f_slot_x0 = -l_fem + wall * 1.2
        f_slot_x1 = f_slot_x0 + slot_x
        fem_slot_cut = self._extrude_rounded_rect(
            f_slot_x0, f_slot_x1, -w_strap * 0.5, w_strap * 0.5, slot_x * 0.4, -1.0, h_out + 2.0
        )

        fem_shape = fem_body.cut(pocket_cut).cut(side_win_cut).cut(fem_slot_cut)
        fem_shape = self._safe_remove_splitter(fem_shape)

        # 2. オス側（差し込みプラグ: そのまま3D印刷できるよう右隣に配置）
        x_sh = 10.0 + l_chamber
        bar_x = max(3.2, wall * 1.25)
        l_male_loop = wall * 2.4 + slot_x * 2.0 + bar_x

        male_frame = self._extrude_rounded_rect(
            x_sh, x_sh + l_male_loop, -w_out * 0.5, w_out * 0.5, min(4.5, wall * 1.4), 0.0, h_out
        )
        m_s1_x0 = x_sh + wall * 1.2
        m_s1_x1 = m_s1_x0 + slot_x
        m_s2_x0 = m_s1_x1 + bar_x
        m_s2_x1 = m_s2_x0 + slot_x

        ms_cut1 = self._extrude_rounded_rect(
            m_s1_x0, m_s1_x1, -w_strap * 0.5, w_strap * 0.5, slot_x * 0.4, -1.0, h_out + 2.0
        )
        ms_cut2 = self._extrude_rounded_rect(
            m_s2_x0, m_s2_x1, -w_strap * 0.5, w_strap * 0.5, slot_x * 0.4, -1.0, h_out + 2.0
        )
        # 中央調整バーを上下からわずかに段落ちさせてベルトを通しやすくする
        bar_recess_t = min(1.0, wall_z * 0.45)
        bar_top_cut = Part.makeBox(
            bar_x + 0.4, w_strap, bar_recess_t + 1.0,
            FreeCAD.Vector(m_s1_x1 - 0.2, -w_strap * 0.5, h_out - bar_recess_t)
        )
        bar_bot_cut = Part.makeBox(
            bar_x + 0.4, w_strap, bar_recess_t + 1.0,
            FreeCAD.Vector(m_s1_x1 - 0.2, -w_strap * 0.5, -1.0)
        )
        male_base = male_frame.cut(ms_cut1).cut(ms_cut2).cut(bar_top_cut).cut(bar_bot_cut)

        # 中央ガイド舌片＋左右バネロック爪
        z_p0 = wall_z + clear
        h_prong = max(1.6, h_in - 2.0 * clear)
        w_guide = max(3.0, min(5.5, w_in * 0.20))

        guide_bar = self._extrude_rounded_rect(
            x_sh - (l_chamber - 1.6), x_sh + wall * 0.6,
            -w_guide * 0.5, w_guide * 0.5, w_guide * 0.45, z_p0, h_prong
        )

        y_neck_out = w_in * 0.5 - clear
        y_in = y_neck_out - arm_t
        y_catch_out = w_in * 0.5 + hook_out
        y_tip_out = max(y_in + 1.1, y_neck_out - 1.6)

        def make_spring_arm(sign_y):
            pts = [
                FreeCAD.Vector(x_sh + wall * 0.6, sign_y * y_in, z_p0),
                FreeCAD.Vector(x_sh + wall * 0.6, sign_y * y_neck_out, z_p0),
                FreeCAD.Vector(x_sh - d3, sign_y * y_neck_out, z_p0),
                FreeCAD.Vector(x_sh - d4, sign_y * y_catch_out, z_p0),
                FreeCAD.Vector(x_sh - d5, sign_y * y_catch_out, z_p0),
                FreeCAD.Vector(x_sh - d6, sign_y * y_tip_out, z_p0),
                FreeCAD.Vector(x_sh - d6, sign_y * y_in, z_p0),
                FreeCAD.Vector(x_sh + wall * 0.6, sign_y * y_in, z_p0),
            ]
            face = Part.Face(Part.makePolygon(pts))
            return face.extrude(FreeCAD.Vector(0.0, 0.0, h_prong))

        arm_pos = make_spring_arm(1.0)
        arm_neg = make_spring_arm(-1.0)

        male_shape = male_base.multiFuse([guide_bar, arm_pos, arm_neg], 1e-3)
        male_shape = self._safe_remove_splitter(male_shape)

        return [
            ("SideRelease_Female", fem_shape),
            ("SideRelease_Male", male_shape),
        ]

    def _create_pin_buckle(self, vals):
        """クラシックなベルト用ピンバックル（フレーム＋センターバーに巻かれた可動ピン）"""
        w_strap = vals["strap_w"]
        wall = vals["wall"]
        clear = vals["clear"]

        r_bar = max(1.6, wall * 0.70)
        r_barrel_in = r_bar + clear
        r_barrel_out = r_barrel_in + max(1.3, wall * 0.58)

        h_frame = max(wall * 1.8, r_barrel_out * 2.0 + 0.4)
        z_mid = h_frame * 0.5

        w_in = w_strap + 1.2
        w_out = w_in + 2.0 * wall * 1.15
        l_frame = max(30.0, w_strap * 1.05)
        l_in = max(14.0, l_frame - 2.0 * wall * 1.35)

        outer_box = self._extrude_rounded_rect(
            -l_frame * 0.5, l_frame * 0.5,
            -w_out * 0.5, w_out * 0.5, min(6.0, wall * 1.8), 0.0, h_frame
        )
        inner_cut = self._extrude_rounded_rect(
            -l_in * 0.5, l_in * 0.5,
            -w_in * 0.5, w_in * 0.5, min(3.0, wall * 0.9), -1.0, h_frame + 2.0
        )
        frame = outer_box.cut(inner_cut)

        # センターバー（ピン回転軸）
        x_bar = -l_in * 0.08
        center_bar = Part.makeCylinder(
            r_bar, w_in + wall,
            FreeCAD.Vector(x_bar, -(w_in + wall) * 0.5, z_mid),
            FreeCAD.Vector(0.0, 1.0, 0.0)
        )
        frame = frame.fuse(center_bar)

        # 前枠上面の中央にピン受けの浅いくぼみを付ける
        pin_w = max(3.2, min(6.0, w_strap * 0.16))
        notch_depth = min(1.2, h_frame * 0.22)
        notch = Part.makeBox(
            wall * 2.5, pin_w + clear * 2.5, notch_depth + 1.0,
            FreeCAD.Vector(l_in * 0.5 - 0.5, -(pin_w + clear * 2.5) * 0.5, h_frame - notch_depth)
        )
        try:
            frame = frame.cut(notch)
        except Exception:
            pass
        frame = self._safe_remove_splitter(frame)

        # 可動ピン（Print-in-Place でセンターバーを囲むバレル＋先端ツメ）
        barrel_outer = Part.makeCylinder(
            r_barrel_out, pin_w,
            FreeCAD.Vector(x_bar, -pin_w * 0.5, z_mid),
            FreeCAD.Vector(0.0, 1.0, 0.0)
        )
        barrel_hole = Part.makeCylinder(
            r_barrel_in, pin_w + 2.0,
            FreeCAD.Vector(x_bar, -(pin_w + 2.0) * 0.5, z_mid),
            FreeCAD.Vector(0.0, 1.0, 0.0)
        )

        # ピン軸本体: バレルから前枠のピン受け上へ伸びる緩やかなアーチ丸棒
        z_rest = h_frame - notch_depth + clear + pin_w * 0.36
        p0 = FreeCAD.Vector(x_bar + r_barrel_in + 0.4, 0.0, z_mid)
        p1 = FreeCAD.Vector((x_bar + l_frame * 0.5) * 0.5, 0.0, z_rest + 1.6)
        p2 = FreeCAD.Vector(l_frame * 0.5 - wall * 0.2, 0.0, z_rest)
        bz = Part.BezierCurve()
        bz.setPoles([p0, p1, p2])
        spine = Part.Wire([bz.toShape()])

        tan0 = bz.tangent(bz.FirstParameter)[0]
        tan0.normalize()
        r_tongue = max(1.3, pin_w * 0.36)
        prof = Part.Wire([Part.makeCircle(r_tongue, p0, tan0)])
        tongue = spine.makePipeShell([prof], True, True)
        tip_cap = Part.makeSphere(r_tongue, p2)

        prong = barrel_outer.fuse(tongue).fuse(tip_cap).cut(barrel_hole)
        prong = self._safe_remove_splitter(prong)

        return [
            ("PinBuckle_Frame", frame),
            ("PinBuckle_Prong", prong),
        ]

    def _create_ladder_lock(self, vals):
        """ウェビング・リュック紐の長さ調整用ラダーロック（コキ）"""
        w_strap = vals["strap_w"]
        t_strap = vals["strap_t"]
        wall = vals["wall"]

        slot_x = max(3.8, t_strap * 1.75)
        mid_bar_x = max(4.2, wall * 1.5)
        lip_ext = max(3.5, wall * 1.4)
        l_total = wall * 2.4 + slot_x * 2.0 + mid_bar_x + lip_ext

        w_in = w_strap + 0.8
        w_out = w_in + 2.0 * wall
        h_total = max(4.8, t_strap + wall * 1.7)

        body = self._extrude_rounded_rect(
            0.0, l_total, -w_out * 0.5, w_out * 0.5, min(5.0, wall * 1.6), 0.0, h_total
        )

        s1_x0 = wall * 1.2
        s1_x1 = s1_x0 + slot_x
        s2_x0 = s1_x1 + mid_bar_x
        s2_x1 = s2_x0 + slot_x

        c1 = self._extrude_rounded_rect(
            s1_x0, s1_x1, -w_in * 0.5, w_in * 0.5, slot_x * 0.38, -1.0, h_total + 2.0
        )
        c2 = self._extrude_rounded_rect(
            s2_x0, s2_x1, -w_in * 0.5, w_in * 0.5, slot_x * 0.38, -1.0, h_total + 2.0
        )

        # 中央摩擦バーの下側を少し浮かせてテープを通しやすくし、上面に滑り止めリブを3本追加
        under_cut = Part.makeBox(
            mid_bar_x + 0.4, w_in, max(1.0, h_total * 0.24),
            FreeCAD.Vector(s1_x1 - 0.2, -w_in * 0.5, -0.1)
        )
        shape = body.cut(c1).cut(c2).cut(under_cut)

        rib_r = max(0.55, min(0.95, mid_bar_x * 0.14))
        ribs = []
        for k in (-1, 0, 1):
            rx = s1_x1 + mid_bar_x * 0.5 + k * (mid_bar_x * 0.26)
            ribs.append(
                Part.makeCylinder(
                    rib_r, w_in,
                    FreeCAD.Vector(rx, -w_in * 0.5, h_total - rib_r * 0.25),
                    FreeCAD.Vector(0.0, 1.0, 0.0)
                )
            )
        try:
            shape = shape.multiFuse(ribs, 1e-3)
        except Exception:
            pass

        shape = self._safe_remove_splitter(shape)
        shape.translate(FreeCAD.Vector(-l_total * 0.5, 0.0, 0.0))
        return [("LadderLock_Buckle", shape)]

    def Activated(self):
        lang = get_language()
        dlg = BuckleDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GoodsDesign")
        doc.openTransaction("CreateBuckle")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ベルト・バックル作成", lang),
                    initial_text=translate_text("バックル機構を計算・生成中...", lang)
                )

                style = vals["style"]
                bar.update(40, translate_text("ロック爪・ベルト通し穴を成形中...", lang))
                if style == 0:
                    parts = self._create_side_release(vals)
                    colors = [(0.22, 0.24, 0.27), (0.28, 0.31, 0.35)]
                elif style == 1:
                    parts = self._create_pin_buckle(vals)
                    colors = [(0.82, 0.83, 0.86), (0.90, 0.84, 0.55)]
                else:
                    parts = self._create_ladder_lock(vals)
                    colors = [(0.24, 0.26, 0.29)]

                bar.update(85, translate_text("FreeCADへ登録中...", lang))
                if vals["separate"] or len(parts) == 1:
                    for idx, (name, sh) in enumerate(parts):
                        obj = doc.addObject("Part::Feature", name)
                        obj.Shape = sh
                        if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                            obj.ViewObject.ShapeColor = colors[idx % len(colors)]
                            obj.ViewObject.DisplayMode = "Flat Lines"
                else:
                    comp = Part.makeCompound([sh for _, sh in parts])
                    obj = doc.addObject("Part::Feature", parts[0][0] + "_Set")
                    obj.Shape = comp
                    if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                        obj.ViewObject.ShapeColor = colors[0]
                        obj.ViewObject.DisplayMode = "Flat Lines"

                doc.recompute()
                bundle_parts(doc, "ベルト・バックル")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeBuckle error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create buckle:\n{str(e)}"
                if lang == "English"
                else f"バックルの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeBuckle", Tool_MakeBuckle())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeBail.py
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


class BailDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BailDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Jewelry Findings (Bail & Clasp)" if is_en else "バチカン・金具パーツ作成")
        self.resize(400, 320)

        layout = QtWidgets.QFormLayout(self)

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "ペンダント用バチカン (チェーン通し)",
            "丸カン / Cカン (接続リング)",
            "ピアスフック (フィッシュフック型)",
            "貼り付けピアス台座 (平皿＋ポスト)"
        ])

        self.lbl_p1 = QtWidgets.QLabel("<b>全高 / 外径:</b>")
        self.spin_p1 = QtWidgets.QDoubleSpinBox()
        self.spin_p1.setRange(2.0, 50.0)
        self.spin_p1.setSingleStep(0.5)
        self.spin_p1.setValue(10.0)
        self.spin_p1.setSuffix(" mm")

        self.lbl_p2 = QtWidgets.QLabel("<b>幅 / ポスト長:</b>")
        self.spin_p2 = QtWidgets.QDoubleSpinBox()
        self.spin_p2.setRange(1.0, 30.0)
        self.spin_p2.setSingleStep(0.5)
        self.spin_p2.setValue(4.5)
        self.spin_p2.setSuffix(" mm")

        self.lbl_p3 = QtWidgets.QLabel("<b>線径 / 板厚:</b>")
        self.spin_p3 = QtWidgets.QDoubleSpinBox()
        self.spin_p3.setRange(0.4, 5.0)
        self.spin_p3.setSingleStep(0.1)
        self.spin_p3.setValue(1.2)
        self.spin_p3.setSuffix(" mm")

        self.lbl_p4 = QtWidgets.QLabel("<b>奥行 / スリット / 玉径:</b>")
        self.spin_p4 = QtWidgets.QDoubleSpinBox()
        self.spin_p4.setRange(0.0, 20.0)
        self.spin_p4.setSingleStep(0.2)
        self.spin_p4.setValue(6.0)
        self.spin_p4.setSuffix(" mm")

        layout.addRow("<b>金具タイプ:</b>", self.combo_type)
        layout.addRow(self.lbl_p1, self.spin_p1)
        layout.addRow(self.lbl_p2, self.spin_p2)
        layout.addRow(self.lbl_p3, self.spin_p3)
        layout.addRow(self.lbl_p4, self.spin_p4)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.combo_type.currentIndexChanged.connect(self._on_type_changed)
        self._on_type_changed()

    def _on_type_changed(self, *args):
        idx = self.combo_type.currentIndex()
        if idx == 0:  # バチカン
            self.lbl_p1.setText(translate_text("<b>バチカン全高 (H):</b>", get_language()))
            self.lbl_p2.setText(translate_text("<b>最大幅 (W):</b>", get_language()))
            self.lbl_p3.setText(translate_text("<b>板厚 (T):</b>", get_language()))
            self.lbl_p4.setText(translate_text("<b>通し穴の奥行 (D):</b>", get_language()))
            self.spin_p1.setValue(10.0)
            self.spin_p2.setValue(4.5)
            self.spin_p3.setValue(1.2)
            self.spin_p4.setValue(6.0)
            self.spin_p2.setEnabled(True)
            self.spin_p4.setEnabled(True)
        elif idx == 1:  # 丸カン
            self.lbl_p1.setText(translate_text("<b>丸カン外径 (D):</b>", get_language()))
            self.lbl_p2.setText(translate_text("<b>未使用:</b>", get_language()))
            self.lbl_p3.setText(translate_text("<b>線径 (d):</b>", get_language()))
            self.lbl_p4.setText(translate_text("<b>切り口スリット幅 (0で閉じ):</b>", get_language()))
            self.spin_p1.setValue(6.0)
            self.spin_p3.setValue(1.0)
            self.spin_p4.setValue(0.3)
            self.spin_p2.setEnabled(False)
            self.spin_p4.setEnabled(True)
        elif idx == 2:  # ピアスフック
            self.lbl_p1.setText(translate_text("<b>フック全高 (H):</b>", get_language()))
            self.lbl_p2.setText(translate_text("<b>カーブ幅 (W):</b>", get_language()))
            self.lbl_p3.setText(translate_text("<b>線径 (d):</b>", get_language()))
            self.lbl_p4.setText(translate_text("<b>飾り玉の直径 (0で玉なし):</b>", get_language()))
            self.spin_p1.setValue(18.0)
            self.spin_p2.setValue(9.0)
            self.spin_p3.setValue(0.8)
            self.spin_p4.setValue(2.4)
            self.spin_p2.setEnabled(True)
            self.spin_p4.setEnabled(True)
        else:  # 平皿ピアス台座
            self.lbl_p1.setText(translate_text("<b>平皿の直径 (D):</b>", get_language()))
            self.lbl_p2.setText(translate_text("<b>ポスト軸の長さ (L):</b>", get_language()))
            self.lbl_p3.setText(translate_text("<b>ポスト軸の太さ (d):</b>", get_language()))
            self.lbl_p4.setText(translate_text("<b>皿の厚み (T):</b>", get_language()))
            self.spin_p1.setValue(8.0)
            self.spin_p2.setValue(11.0)
            self.spin_p3.setValue(0.8)
            self.spin_p4.setValue(1.0)
            self.spin_p2.setEnabled(True)
            self.spin_p4.setEnabled(True)

    def get_values(self):
        return {
            "part_type": self.combo_type.currentIndex(),
            "p1": float(self.spin_p1.value()),
            "p2": float(self.spin_p2.value()),
            "p3": float(self.spin_p3.value()),
            "p4": float(self.spin_p4.value()),
        }


class Tool_MakeBail:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "bail.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "ring.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "バチカン・金具パーツ作成",
            "ToolTip": "ペンダント用バチカン・丸カン・ピアスフック・平皿台座を生成します"
        }

    def _create_pendant_bail(self, h, w, thick, depth):
        """上側がふっくら広がり下側が絞られたティアドロップ型バチカン＋下部接続カン"""
        h = max(4.0, h)
        w = max(1.5, w)
        t = max(0.5, min(thick, depth * 0.30, h * 0.25))
        d = max(t * 3.0, depth)

        ry = (d - t) * 0.5
        rz = (h - t) * 0.5
        n_pts = 36

        # YZ平面のティアドロップ中心線に沿って幅変化する角丸長方形断面を閉ロフト
        wires = []
        for i in range(n_pts):
            ang = (2.0 * math.pi * i) / float(n_pts)
            # 上半分(sin>0)をふっくら丸く、下半分(sin<0)をスマートに絞る
            sa = math.sin(ang)
            ca = math.cos(ang)
            taper_y = 1.0 if sa >= 0.0 else (0.45 + 0.55 * (1.0 + sa))
            cy = ry * ca * taper_y
            cz = rz * sa

            # 数値微分で接線と外向き法線を求める
            eps = 1e-3
            ang2 = ang + eps
            sa2 = math.sin(ang2)
            ca2 = math.cos(ang2)
            taper_y2 = 1.0 if sa2 >= 0.0 else (0.45 + 0.55 * (1.0 + sa2))
            ty = (ry * ca2 * taper_y2) - cy
            tz = (rz * sa2) - cz
            tlen = math.hypot(ty, tz)
            # 法線 (YZ平面内、外向き)
            ny = tz / tlen if tlen > 1e-9 else 1.0
            nz = -ty / tlen if tlen > 1e-9 else 0.0
            if (ny * cy + nz * cz) < 0.0:
                ny, nz = -ny, -nz

            # 上部・正面が幅広、下部ほど細く絞る優雅なシルエット
            width_scale = 0.48 + 0.52 * (0.5 * (sa + 1.0))
            hw = max(0.5, (w * width_scale) * 0.5)
            ht = t * 0.5

            sec_pts = []
            for j in range(16):
                a2 = (2.0 * math.pi * j) / 16.0
                c2 = math.cos(a2)
                s2 = math.sin(a2)
                u_x = math.copysign(hw * (abs(c2) ** 0.55), c2)
                v_n = math.copysign(ht * (abs(s2) ** 0.55), s2)
                sec_pts.append(FreeCAD.Vector(u_x, cy + ny * v_n, cz + nz * v_n))

            bs = Part.BSplineCurve()
            bs.interpolate(sec_pts, PeriodicFlag=True)
            wires.append(Part.Wire([bs.toShape()]))

        bail_body = Part.makeLoft(wires, True, False, True)

        # 下部のチャーム接続用小丸カン（XZ平面）
        r_loop = max(0.8, min(w * 0.45, h * 0.22))
        r_wire = max(0.35, t * 0.45)
        loop = Part.makeTorus(
            r_loop, r_wire,
            FreeCAD.Vector(0.0, 0.0, -rz - r_loop * 0.85),
            FreeCAD.Vector(0.0, 1.0, 0.0)
        )

        try:
            fused = bail_body.fuse(loop)
            if fused and not fused.isNull() and fused.Solids:
                return fused
        except Exception:
            pass
        return Part.makeCompound([bail_body, loop])

    def _create_jump_ring(self, outer_d, wire_d, slit_gap):
        """丸カン / Cカン"""
        wd = max(0.4, min(wire_d, outer_d * 0.40))
        r_minor = wd * 0.5
        r_major = max(r_minor + 0.3, (outer_d - wd) * 0.5)
        gap = max(0.0, min(slit_gap, r_major * 1.2))

        if gap < 0.05:
            return Part.makeTorus(r_major, r_minor)

        half_ang = math.asin(min(0.60, (gap * 0.5) / r_major))
        a_start = math.pi * 0.5 + half_ang
        a_mid = -math.pi * 0.5
        a_end = math.pi * 2.5 - half_ang

        p1 = FreeCAD.Vector(r_major * math.cos(a_start), r_major * math.sin(a_start), 0.0)
        pm = FreeCAD.Vector(r_major * math.cos(a_mid), r_major * math.sin(a_mid), 0.0)
        p2 = FreeCAD.Vector(r_major * math.cos(a_end), r_major * math.sin(a_end), 0.0)

        arc = Part.Arc(p1, pm, p2).toShape()
        spine = Part.Wire([arc])

        tan = FreeCAD.Vector(-math.sin(a_start), math.cos(a_start), 0.0)
        prof = Part.Wire([Part.makeCircle(r_minor, p1, tan)])
        return spine.makePipeShell([prof], True, True)

    def _create_earring_hook(self, h, w, wire_d, ball_d):
        """フィッシュフック型ピアス金具"""
        h = max(8.0, h)
        w = max(4.0, w)
        d = max(0.4, min(wire_d, w * 0.25))
        r_w = d * 0.5

        # YZ平面の滑らかなフック中心線（下部カンループ -> 前方 -> 頂点アーチ -> 後方先端）
        loop_r = max(1.0, d * 1.7)
        pts = [
            FreeCAD.Vector(0.0, -w * 0.42 - loop_r * 0.9, -h * 0.42),
            FreeCAD.Vector(0.0, -w * 0.42, -h * 0.50),
            FreeCAD.Vector(0.0, -w * 0.42 + loop_r * 0.85, -h * 0.42),
            FreeCAD.Vector(0.0, -w * 0.36, -h * 0.15),
            FreeCAD.Vector(0.0, -w * 0.32, h * 0.28),
            FreeCAD.Vector(0.0, 0.0, h * 0.50),
            FreeCAD.Vector(0.0, w * 0.38, h * 0.28),
            FreeCAD.Vector(0.0, w * 0.42, -h * 0.15),
            FreeCAD.Vector(0.0, w * 0.50, -h * 0.36),
        ]
        bs = Part.BSplineCurve()
        bs.interpolate(pts)
        spine = Part.Wire([bs.toShape()])

        tan0 = (pts[1] - pts[0])
        tan0.normalize()
        prof = Part.Wire([Part.makeCircle(r_w, pts[0], tan0)])
        hook = spine.makePipeShell([prof], True, True)

        extras = [
            Part.makeSphere(r_w, pts[0]),
            Part.makeSphere(r_w * 1.05, pts[-1]),
        ]
        if ball_d >= d * 1.3:
            ball_pos = FreeCAD.Vector(0.0, -w * 0.36, -h * 0.18)
            extras.append(Part.makeSphere(ball_d * 0.5, ball_pos))

        try:
            fused = hook.multiFuse(extras, 1e-3)
            if fused and not fused.isNull() and fused.Solids:
                return fused
        except Exception:
            pass
        return Part.makeCompound([hook] + extras)

    def _create_flat_pad_stud(self, pad_d, post_l, post_d, pad_t):
        """貼り付け用平皿ピアス台座（キャッチ留めくびれ溝・先端丸み付き）"""
        r_pad = max(1.5, pad_d * 0.5)
        t_pad = max(0.5, pad_t)
        r_post = max(0.25, min(post_d * 0.5, r_pad * 0.45))
        l_post = max(4.0, post_l)

        chamfer = min(0.25, t_pad * 0.35, r_pad * 0.15)
        groove_z = t_pad + l_post * 0.72
        groove_r = max(0.18, r_post * 0.78)
        tip_z = t_pad + l_post

        pts = [
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(r_pad - chamfer, 0.0, 0.0),
            FreeCAD.Vector(r_pad, 0.0, chamfer),
            FreeCAD.Vector(r_pad, 0.0, t_pad),
            FreeCAD.Vector(r_post * 1.45, 0.0, t_pad),
            FreeCAD.Vector(r_post, 0.0, t_pad + r_post * 0.8),
            FreeCAD.Vector(r_post, 0.0, groove_z - 0.35),
            FreeCAD.Vector(groove_r, 0.0, groove_z),
            FreeCAD.Vector(r_post, 0.0, groove_z + 0.35),
            FreeCAD.Vector(r_post, 0.0, tip_z - r_post),
            FreeCAD.Vector(r_post * 0.45, 0.0, tip_z - r_post * 0.2),
            FreeCAD.Vector(0.0, 0.0, tip_z),
            FreeCAD.Vector(0.0, 0.0, 0.0),
        ]
        wire = Part.makePolygon(pts)
        face = Part.Face(wire)
        return face.revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0)

    def Activated(self):
        lang = get_language()
        dlg = BailDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("JewelryDesign")
        doc.openTransaction("CreateJewelryFinding")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("バチカン・金具パーツ作成", lang),
                    initial_text=translate_text("金具パーツを生成中...", lang)
                )

                pt = vals["part_type"]
                if pt == 0:
                    shape = self._create_pendant_bail(vals["p1"], vals["p2"], vals["p3"], vals["p4"])
                    name = "Pendant_Bail"
                elif pt == 1:
                    shape = self._create_jump_ring(vals["p1"], vals["p3"], vals["p4"])
                    name = "Jump_Ring"
                elif pt == 2:
                    shape = self._create_earring_hook(vals["p1"], vals["p2"], vals["p3"], vals["p4"])
                    name = "Earring_Hook"
                else:
                    shape = self._create_flat_pad_stud(vals["p1"], vals["p2"], vals["p3"], vals["p4"])
                    name = "Earring_Stud_Pad"

                bar.update(85, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", name)
                obj.Shape = shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.93, 0.84, 0.48)
                    obj.ViewObject.DisplayMode = "Flat Lines"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeBail error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create jewelry finding:\n{str(e)}"
                if lang == "English"
                else f"金具パーツの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeBail", Tool_MakeBail())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeDeskHook.py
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


class DeskHookDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(DeskHookDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle(
            "Desk Bag & Headphone Hanger" if is_en else "机掛けバッグ・ヘッドホンハンガー作成"
        )
        self.resize(410, 340)

        layout = QtWidgets.QFormLayout(self)

        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems([
            "クランプネジ固定式 (本体＋つまみネジの2パーツ出力)",
            "ピッタリ挟み込み式 (一体型・ネジ不要)"
        ])

        self.spin_desk_t = QtWidgets.QDoubleSpinBox()
        self.spin_desk_t.setRange(12.0, 65.0)
        self.spin_desk_t.setSingleStep(1.0)
        self.spin_desk_t.setValue(28.0)
        self.spin_desk_t.setSuffix(" mm")

        self.spin_width = QtWidgets.QDoubleSpinBox()
        self.spin_width.setRange(22.0, 65.0)
        self.spin_width.setSingleStep(2.0)
        self.spin_width.setValue(36.0)
        self.spin_width.setSuffix(" mm")

        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(5.0, 12.0)
        self.spin_thick.setSingleStep(0.5)
        self.spin_thick.setValue(7.5)
        self.spin_thick.setSuffix(" mm")

        self.spin_hook_w = QtWidgets.QDoubleSpinBox()
        self.spin_hook_w.setRange(22.0, 75.0)
        self.spin_hook_w.setSingleStep(2.0)
        self.spin_hook_w.setValue(44.0)
        self.spin_hook_w.setSuffix(" mm")

        self.chk_rib = QtWidgets.QCheckBox(
            "Add side load-bearing reinforcement ribs"
            if is_en
            else "左右エッジに耐荷重アップ用の補強リブを付ける"
        )
        self.chk_rib.setChecked(True)

        layout.addRow("<b>固定方式:</b>", self.combo_mode)
        layout.addRow("<b>机の天板厚み:</b>", self.spin_desk_t)
        layout.addRow("<b>ハンガー幅 (受け幅):</b>", self.spin_width)
        layout.addRow("<b>フレーム肉厚:</b>", self.spin_thick)
        layout.addRow("<b>フックの懐幅 (掛け幅):</b>", self.spin_hook_w)
        layout.addRow("", self.chk_rib)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "mode": self.combo_mode.currentIndex(),
            "desk_t": float(self.spin_desk_t.value()),
            "width": float(self.spin_width.value()),
            "thick": float(self.spin_thick.value()),
            "hook_w": float(self.spin_hook_w.value()),
            "with_rib": self.chk_rib.isChecked(),
        }


class Tool_MakeDeskHook:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "deskhook.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "shook.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "机掛けバッグ・ヘッドホンハンガー",
            "ToolTip": "机の天板厚にジャストフィットするバッグ＆ヘッドホンハンガー（クランプネジ式／一体型）を生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _make_trapezoid_thread_solid(self, r_core, depth, pitch, length, z_start=0.0):
        """3Dプリント向け45度台形ネジ山ソリッドを生成"""
        helix = Part.makeHelix(pitch, length, r_core)
        # 45度台形断面 (XZ平面)
        h_base = pitch * 0.44
        h_tip = max(0.35, h_base - depth * 1.15)
        r_in = max(1.0, r_core - 0.35)
        r_out = r_core + depth
        pts = [
            FreeCAD.Vector(r_in, 0.0, -h_base),
            FreeCAD.Vector(r_out, 0.0, -h_tip),
            FreeCAD.Vector(r_out, 0.0, h_tip),
            FreeCAD.Vector(r_in, 0.0, h_base),
            FreeCAD.Vector(r_in, 0.0, -h_base),
        ]
        prof = Part.makePolygon(pts)
        thread = Part.Wire([helix]).makePipeShell([prof], True, True)
        if abs(z_start) > 1e-6:
            thread.translate(FreeCAD.Vector(0.0, 0.0, z_start))
        return thread

    def _create_clamp_body(self, vals, gap_h, jaw_depth):
        """C字クランプ＋幅広カーブJ字フックの本体を側面押し出しで生成"""
        W = vals["width"]
        T = vals["thick"]
        H_w = vals["hook_w"]
        # フック下垂れ深さ
        drop_h = max(34.0, H_w * 0.85)
        lip_h = max(14.0, H_w * 0.34)

        # YZ平面で外周閉ポリライン（上顎先端 -> 上顎背 -> 背骨下 -> フック底カーブ -> フック先端リップ -> 内側経路）
        # Y=0 が机エッジ前面、-Y が机天板奥側、+Y が机の前方（フック側）
        r_curve = max(12.0, H_w * 0.48)
        y_hook_end = T + H_w
        z_bot_jaw = -T
        z_hook_low = -T - drop_h

        # Cクランプ部 (上顎 + 背骨 + 下顎)
        upper_jaw = Part.makeBox(W, jaw_depth + T, T, FreeCAD.Vector(0.0, -jaw_depth, gap_h))
        spine = Part.makeBox(W, T, gap_h + T * 2.0 + drop_h * 0.45, FreeCAD.Vector(0.0, 0.0, z_bot_jaw - drop_h * 0.45))
        lower_jaw = Part.makeBox(W, jaw_depth + T, T, FreeCAD.Vector(0.0, -jaw_depth, z_bot_jaw))

        # J字カーブフック部 (YZ平面上の滑らかなBSplineに板厚を付けてX押し出し)
        j_pts = [
            FreeCAD.Vector(0.0, T * 0.5, z_bot_jaw + T * 0.3),
            FreeCAD.Vector(0.0, T * 0.5, z_hook_low + r_curve * 0.45),
            FreeCAD.Vector(0.0, T * 0.5 + H_w * 0.32, z_hook_low),
            FreeCAD.Vector(0.0, T * 0.5 + H_w * 0.72, z_hook_low + lip_h * 0.25),
            FreeCAD.Vector(0.0, y_hook_end, z_hook_low + lip_h),
        ]
        bs_c = Part.BSplineCurve()
        bs_c.interpolate(j_pts)

        n_s = 22
        p0, p1 = bs_c.FirstParameter, bs_c.LastParameter
        top_curve = []
        bot_curve = []
        ht = T * 0.5
        for i in range(n_s + 1):
            u = p0 + (p1 - p0) * (i / float(n_s))
            pt = bs_c.value(u)
            tan = bs_c.tangent(u)[0]
            # YZ平面内の法線 (ty, tz) -> (-tz, ty)
            ny, nz = -tan.z, tan.y
            nl = math.hypot(ny, nz)
            ny, nz = ny / nl, nz / nl
            top_curve.append(FreeCAD.Vector(0.0, pt.y + ny * ht, pt.z + nz * ht))
            bot_curve.append(FreeCAD.Vector(0.0, pt.y - ny * ht, pt.z - nz * ht))

        e_in = Part.BSplineCurve()
        e_in.interpolate(top_curve)
        e_out = Part.BSplineCurve()
        e_out.interpolate(list(reversed(bot_curve)))
        wire_j = Part.Wire([
            e_in.toShape(),
            Part.makeLine(top_curve[-1], bot_curve[-1]),
            e_out.toShape(),
            Part.makeLine(bot_curve[0], top_curve[0]),
        ])
        hook_j = Part.Face(wire_j).extrude(FreeCAD.Vector(W, 0.0, 0.0))

        # フック先端の丸みキャップ
        tip_cyl = Part.makeCylinder(
            ht, W,
            FreeCAD.Vector(0.0, j_pts[-1].y, j_pts[-1].z),
            FreeCAD.Vector(1.0, 0.0, 0.0)
        )

        # 上顎内側先端にズレ止めクッション突起
        pad_grip = Part.makeBox(W * 0.85, 6.0, 1.5, FreeCAD.Vector(W * 0.075, -jaw_depth + 2.0, gap_h - 1.5))

        parts = [spine, lower_jaw, hook_j, tip_cyl, pad_grip]

        # オプション: 左右の耐荷重補強サイドリブ（背骨?下顎?フック付け根を補強）
        if vals["with_rib"]:
            rib_t = max(2.2, W * 0.10)
            gus_pts = [
                FreeCAD.Vector(0.0, -jaw_depth * 0.55, gap_h),
                FreeCAD.Vector(0.0, 0.0, gap_h),
                FreeCAD.Vector(0.0, 0.0, gap_h - min(10.0, gap_h * 0.35)),
                FreeCAD.Vector(0.0, -jaw_depth * 0.55, gap_h),
            ]
            # 上顎外側背面のコーナーリブ（机と干渉しない外側）
            outer_gus = [
                FreeCAD.Vector(0.0, -jaw_depth * 0.6, gap_h + T),
                FreeCAD.Vector(0.0, T, gap_h + T),
                FreeCAD.Vector(0.0, T, z_bot_jaw),
                FreeCAD.Vector(0.0, T + 5.0, z_bot_jaw),
                FreeCAD.Vector(0.0, T + 5.0, gap_h + T + 4.0),
                FreeCAD.Vector(0.0, -jaw_depth * 0.6, gap_h + T + 4.0),
                FreeCAD.Vector(0.0, -jaw_depth * 0.6, gap_h + T),
            ]
            # 下顎下面のコーナー補強
            low_gus = [
                FreeCAD.Vector(0.0, -jaw_depth * 0.45, z_bot_jaw),
                FreeCAD.Vector(0.0, 0.0, z_bot_jaw),
                FreeCAD.Vector(0.0, 0.0, z_bot_jaw - 12.0),
                FreeCAD.Vector(0.0, -jaw_depth * 0.45, z_bot_jaw),
            ]
            lg_face = Part.Face(Part.makePolygon(low_gus))
            r_l = lg_face.extrude(FreeCAD.Vector(rib_t, 0.0, 0.0))
            r_r = lg_face.extrude(FreeCAD.Vector(rib_t, 0.0, 0.0))
            r_r.translate(FreeCAD.Vector(W - rib_t, 0.0, 0.0))
            parts.extend([r_l, r_r])

        fused = upper_jaw.multiFuse(parts, 1e-3)
        fused.translate(FreeCAD.Vector(-W * 0.5, 0.0, 0.0))
        return self._safe_remove_splitter(fused)

    def _create_clamp_screw(self, r_core, thread_d, pitch, screw_len):
        """3Dプリントで回せるローレットつまみ付きクランプボルトを生成"""
        # 1. つまみヘッド (星型ローレット円柱)
        knob_h = 12.0
        knob_r = max(11.0, r_core * 2.1)
        knob = Part.makeCylinder(knob_r, knob_h)
        n_lobes = 6
        lobe_cutters = []
        for i in range(n_lobes):
            ang = math.radians((360.0 / float(n_lobes)) * i)
            lx = (knob_r + 1.8) * math.cos(ang)
            ly = (knob_r + 1.8) * math.sin(ang)
            lobe_cutters.append(Part.makeCylinder(4.0, knob_h + 4.0, FreeCAD.Vector(lx, ly, -2.0)))
        try:
            knob = knob.cut(Part.makeCompound(lobe_cutters))
        except Exception:
            pass

        # 2. ネジ軸＋台形ネジ山
        shaft = Part.makeCylinder(r_core, screw_len, FreeCAD.Vector(0.0, 0.0, knob_h))
        thread_raw = self._make_trapezoid_thread_solid(
            r_core, thread_d, pitch, screw_len + pitch * 1.5, z_start=knob_h - pitch * 0.5
        )
        # ネジ山を軸の有効範囲 (knob_h + 1.0 ? knob_h + screw_len - 1.5) で綺麗にクリップ
        clip_cyl = Part.makeCylinder(
            r_core + thread_d + 2.0, max(4.0, screw_len - 2.5),
            FreeCAD.Vector(0.0, 0.0, knob_h + 1.0)
        )
        thread_clipped = thread_raw.common(clip_cyl)

        # 3. 先端の押し当て部。下顎のネジ穴を通して組み付けるので、軸より太くしない
        pad_h = 3.0
        pad = Part.makeCylinder(r_core, pad_h, FreeCAD.Vector(0.0, 0.0, knob_h + screw_len - 0.5))

        try:
            screw = knob.multiFuse([shaft, thread_clipped, pad], 1e-3)
            if screw and not screw.isNull() and screw.Solids:
                return self._safe_remove_splitter(screw)
        except Exception:
            pass
        return Part.makeCompound([knob, shaft, thread_clipped, pad])

    def Activated(self):
        lang = get_language()
        dlg = DeskHookDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        mode = vals["mode"]
        desk_t = vals["desk_t"]
        T = vals["thick"]
        W = vals["width"]
        jaw_depth = max(32.0, min(55.0, desk_t * 1.15))

        # クランプネジ式はネジの締め代(+12mm)を確保。一体型は上顎の突起 (1.5mm) が天板を 0.3mm 押す寸法
        gap_h = (desk_t + 12.0) if mode == 0 else (desk_t + 1.2)

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("FashionDesign")
        doc.openTransaction("CreateDeskHook")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("机掛けバッグ・ヘッドホンハンガー", lang),
                    initial_text=translate_text("クランプ本体とJ字フックを生成中...", lang)
                )

                body = self._create_clamp_body(vals, gap_h, jaw_depth)
                screw_shape = None

                if mode == 0:
                    bar.update(55, translate_text("クランプ用台形ネジ穴とつまみネジを生成中...", lang))
                    pitch = 3.0
                    thread_d = 1.15
                    clearance = 0.40
                    r_core = min(5.5, max(4.2, W * 0.16))
                    y_bolt = -jaw_depth * 0.52

                    # 下顎に雌ネジ貫通穴をカット
                    hole_core = Part.makeCylinder(
                        r_core + clearance, T + 8.0, FreeCAD.Vector(0.0, y_bolt, -T - 4.0)
                    )
                    nut_thread = self._make_trapezoid_thread_solid(
                        r_core + clearance, thread_d, pitch, T + pitch * 3.0, z_start=-T - pitch * 1.5
                    )
                    nut_thread.translate(FreeCAD.Vector(0.0, y_bolt, 0.0))
                    try:
                        cut_res = body.cut(hole_core.fuse(nut_thread))
                        if cut_res and not cut_res.isNull() and cut_res.Solids:
                            body = self._safe_remove_splitter(cut_res)
                    except Exception:
                        try:
                            body = body.cut(hole_core)
                        except Exception:
                            pass

                    screw_len = T + 18.0
                    screw_shape = self._create_clamp_screw(r_core, thread_d, pitch, screw_len)
                    # ネジを本体のすぐ横に印刷しやすい直立姿勢で配置
                    screw_shape.translate(FreeCAD.Vector(W * 0.5 + 24.0, y_bolt, 0.0))

                # 本体を底面 Z=0 に揃える（横倒し印刷も直立確認もしやすい標準姿勢）
                bb = body.BoundBox
                body.translate(FreeCAD.Vector(0.0, 0.0, -bb.ZMin))

                bar.update(92, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", "Desk_Hanger_Body")
                obj.Shape = body
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.26, 0.28, 0.32)
                    obj.ViewObject.DisplayMode = "Shaded"

                if screw_shape is not None:
                    obj_s = doc.addObject("Part::Feature", "Desk_Hanger_ClampScrew")
                    obj_s.Shape = screw_shape
                    if hasattr(obj_s, "ViewObject") and obj_s.ViewObject is not None:
                        obj_s.ViewObject.ShapeColor = (0.92, 0.52, 0.16)
                        obj_s.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeDeskHook error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create desk hook:\n{str(e)}"
                if lang == "English"
                else f"机掛けハンガーの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeDeskHook", Tool_MakeDeskHook())
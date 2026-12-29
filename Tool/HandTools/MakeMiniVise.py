# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeMiniVise.py
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts


def _exec_dialog(dlg):
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _make_knuckle_screw(length, r_min, r_maj, pitch=4.0, z0=0.0):
    n_z = max(12, int((length / pitch) * 6) + 2)
    n_th = 24
    dr = r_maj - r_min
    wires = []
    for iz in range(n_z + 1):
        z_rel = (length * iz) / float(n_z)
        taper = min(1.0, z_rel / (pitch * 0.6), (length - z_rel) / (pitch * 0.6))
        amp = dr * max(0.0, taper)
        phase_z = (2.0 * math.pi * z_rel) / pitch
        pts = []
        for k in range(n_th):
            th = (2.0 * math.pi * k) / float(n_th)
            f = max(0.0, min(1.0, 0.5 + 0.72 * math.cos(th - phase_z)))
            r = r_min + amp * f
            pts.append(FreeCAD.Vector(r * math.cos(th), r * math.sin(th), z0 + z_rel))
        pts.append(pts[0])
        wires.append(Part.makePolygon(pts))
    return Part.makeLoft(wires, True, True)


class MiniViseDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(MiniViseDialog, self).__init__(parent)
        self.setWindowTitle("卓上ミニバイス（万力）の設計")
        self.resize(430, 330)
        layout = QtWidgets.QFormLayout(self)

        self.spin_jaw_w = QtWidgets.QDoubleSpinBox()
        self.spin_jaw_w.setRange(30.0, 100.0)
        self.spin_jaw_w.setValue(50.0)
        self.spin_jaw_w.setSuffix(" mm")

        self.spin_open = QtWidgets.QDoubleSpinBox()
        self.spin_open.setRange(20.0, 100.0)
        self.spin_open.setValue(45.0)
        self.spin_open.setSuffix(" mm")

        self.spin_jaw_h = QtWidgets.QDoubleSpinBox()
        self.spin_jaw_h.setRange(14.0, 45.0)
        self.spin_jaw_h.setValue(22.0)
        self.spin_jaw_h.setSuffix(" mm")

        self.spin_clr = QtWidgets.QDoubleSpinBox()
        self.spin_clr.setRange(0.15, 0.55)
        self.spin_clr.setSingleStep(0.05)
        self.spin_clr.setValue(0.28)
        self.spin_clr.setSuffix(" mm")

        self.chk_ears = QtWidgets.QCheckBox("ベース左右にビス・クランプ固定用フランジを付ける")
        self.chk_ears.setChecked(True)

        layout.addRow("口金の幅:", self.spin_jaw_w)
        layout.addRow("最大口開き:", self.spin_open)
        layout.addRow("口金の高さ:", self.spin_jaw_h)
        layout.addRow("スライド・ネジクリアランス:", self.spin_clr)
        layout.addRow("", self.chk_ears)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "jw": float(self.spin_jaw_w.value()),
            "opening": float(self.spin_open.value()),
            "jh": float(self.spin_jaw_h.value()),
            "clr": float(self.spin_clr.value()),
            "ears": bool(self.chk_ears.isChecked()),
        }


class Tool_MakeMiniVise:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "mini_vise.png", "mini_vise.jpg", fallback="jig.png"),
            "MenuText": "卓上ミニバイス（万力）作成",
            "ToolTip": "丸棒保持V溝付きベース・スライド口金・送りネジノブの組立式ミニ万力を生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = MiniViseDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        jw = v["jw"]
        op = v["opening"]
        jh = v["jh"]
        clr = v["clr"]

        floor_t = 6.0
        rail_w = 7.0
        fix_t = 12.0
        slide_len = 22.0
        nut_t = 18.0
        total_w = jw + rail_w * 2.0
        total_l = fix_t + op + slide_len + nut_t
        z_top = floor_t + jh
        z_screw = floor_t + max(9.0, jh * 0.45)
        r_maj = 7.0
        r_min = 5.8

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateMiniVise")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("卓上ミニバイス（万力）作成", lang),
                    initial_text=translate_text("ガイドレール付きベースと雌ネジボスを成形中...", lang),
                )

                # 1. ベース本体 (X: 0..total_l, Y: -total_w/2..+total_w/2)
                base = Part.makeBox(total_l, total_w, floor_t, FreeCAD.Vector(0.0, -total_w * 0.5, 0.0))
                fixed_jaw = Part.makeBox(fix_t, total_w, jh, FreeCAD.Vector(0.0, -total_w * 0.5, floor_t))
                nut_block = Part.makeBox(nut_t, total_w, jh, FreeCAD.Vector(total_l - nut_t, -total_w * 0.5, floor_t))
                base = base.fuse(fixed_jaw).fuse(nut_block)

                # 左右のサイドガイド壁 ＋ 浮き上がり防止45°アリ溝レール
                rail_h = min(11.0, jh * 0.55)
                for sy in (-1.0, 1.0):
                    yw = (-total_w * 0.5) if sy < 0 else (jw * 0.5)
                    wall = Part.makeBox(total_l, rail_w, rail_h, FreeCAD.Vector(0.0, yw, floor_t))
                    y_in = (-jw * 0.5) if sy < 0 else (jw * 0.5)
                    d_in = -sy
                    pts_r = [
                        FreeCAD.Vector(0.0, y_in, floor_t + 3.0),
                        FreeCAD.Vector(0.0, y_in + d_in * 2.5, floor_t + 5.5),
                        FreeCAD.Vector(0.0, y_in, floor_t + 8.0),
                        FreeCAD.Vector(0.0, y_in, floor_t + 3.0),
                    ]
                    ridge = Part.Face(Part.makePolygon(pts_r)).extrude(FreeCAD.Vector(total_l, 0.0, 0.0))
                    base = base.fuse(wall).fuse(ridge)

                if v["ears"]:
                    ear_w = 12.0
                    ears = Part.makeBox(total_l * 0.6, total_w + ear_w * 2.0, floor_t, FreeCAD.Vector(total_l * 0.2, -total_w * 0.5 - ear_w, 0.0))
                    base = base.fuse(ears)
                    for sx in (total_l * 0.32, total_l * 0.68):
                        for sy in (-1.0, 1.0):
                            hy = sy * (total_w * 0.5 + ear_w * 0.5)
                            base = base.cut(Part.makeCylinder(2.6, floor_t + 2.0, FreeCAD.Vector(sx, hy, -1.0)))

                # 固定口金の縦V溝＆横V溝（丸棒・基板クランプ用）
                v_vert = Part.makeBox(4.0, 4.0, jh + 2.0, FreeCAD.Vector(fix_t - 2.8, -2.0, floor_t - 1.0))
                v_vert.rotate(FreeCAD.Vector(fix_t, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 45.0)
                base = base.cut(v_vert)

                # 後部雌ネジカット
                fem = _make_knuckle_screw(nut_t + 8.0, r_min + clr, r_maj + clr, pitch=4.0)
                fem.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0), 90.0)
                fem.translate(FreeCAD.Vector(total_l - nut_t - 4.0, 0.0, z_screw))
                base = base.cut(fem)

                bar.update(55, translate_text("移動口金ジョーを生成中...", lang))
                # 2. 移動口金ジョー (Z=0 接地で横へ配置)
                jw_eff = jw - clr * 2.0
                jaw = Part.makeBox(slide_len, jw_eff, jh - 0.3, FreeCAD.Vector(0.0, -jw_eff * 0.5, 0.0))
                for sy in (-1.0, 1.0):
                    y_edge = sy * (jw * 0.5)
                    d_in = -sy
                    pts_g = [
                        FreeCAD.Vector(-1.0, y_edge - d_in * 0.5, 3.0 - clr),
                        FreeCAD.Vector(-1.0, y_edge + d_in * (2.5 + clr), 5.5),
                        FreeCAD.Vector(-1.0, y_edge - d_in * 0.5, 8.0 + clr),
                        FreeCAD.Vector(-1.0, y_edge - d_in * 0.5, 3.0 - clr),
                    ]
                    grv = Part.Face(Part.makePolygon(pts_g)).extrude(FreeCAD.Vector(slide_len + 2.0, 0.0, 0.0))
                    jaw = jaw.cut(grv)

                # ネジ先端のT型スラストカラーを上からはめ込むTスロットポケット
                z_sc_loc = z_screw - floor_t
                t_pocket = Part.makeCylinder(5.2 + clr, 5.0 + clr * 2.0, FreeCAD.Vector(slide_len - 8.5, 0.0, z_sc_loc), FreeCAD.Vector(1.0, 0.0, 0.0))
                t_pocket_up = Part.makeBox(5.0 + clr * 2.0, (5.2 + clr) * 2.0, jh, FreeCAD.Vector(slide_len - 8.5, -(5.2 + clr), z_sc_loc))
                t_neck = Part.makeCylinder(3.3 + clr, 10.0, FreeCAD.Vector(slide_len - 4.0, 0.0, z_sc_loc), FreeCAD.Vector(1.0, 0.0, 0.0))
                t_neck_up = Part.makeBox(10.0, (3.3 + clr) * 2.0, jh, FreeCAD.Vector(slide_len - 4.0, -(3.3 + clr), z_sc_loc))
                jaw = jaw.cut(t_pocket).cut(t_pocket_up).cut(t_neck).cut(t_neck_up)
                jaw.translate(FreeCAD.Vector(0.0, total_w + 22.0, 0.0))

                bar.update(82, translate_text("送りネジノブを生成中...", lang))
                # 3. 送りネジスピンドル（ノブを Z=0 接地で直立配置）
                knob_h = 13.0
                knob_r = 16.5
                knob = Part.makeCylinder(knob_r, knob_h)
                for i in range(5):
                    ang = math.radians(72.0 * i)
                    sc = Part.makeCylinder(5.2, knob_h + 2.0, FreeCAD.Vector(19.0 * math.cos(ang), 19.0 * math.sin(ang), -1.0))
                    knob = knob.cut(sc)
                screw_l = op + nut_t + 8.0
                m_screw = _make_knuckle_screw(screw_l, r_min, r_maj, pitch=4.0, z0=knob_h - 1.0)
                zt = knob_h - 1.0 + screw_l
                neck_c = Part.makeCylinder(3.2, 5.5, FreeCAD.Vector(0.0, 0.0, zt - 0.5))
                disk_c = Part.makeCylinder(5.0, 4.6, FreeCAD.Vector(0.0, 0.0, zt + 4.5))
                spindle = knob.fuse(m_screw).fuse(neck_c).fuse(disk_c)
                spindle.translate(FreeCAD.Vector(slide_len + 28.0, total_w + 22.0, 0.0))

                for shp, nm, col in (
                    (base, "MiniVise_Base", (0.22, 0.42, 0.62)),
                    (jaw, "MiniVise_SlidingJaw", (0.30, 0.54, 0.74)),
                    (spindle, "MiniVise_LeadScrew", (0.24, 0.26, 0.30)),
                ):
                    o = doc.addObject("Part::Feature", nm)
                    o.Shape = shp
                    if hasattr(o, "ViewObject") and o.ViewObject:
                        o.ViewObject.ShapeColor = col
                        o.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "卓上ミニバイス（万力）")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeMiniVise error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ミニバイス生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeMiniVise", Tool_MakeMiniVise())
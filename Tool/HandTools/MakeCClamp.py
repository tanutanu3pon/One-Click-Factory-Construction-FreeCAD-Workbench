# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeCClamp.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts


def _t(ja, en):
    return en if get_language() == "English" else ja


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _ensure_valid_solid(shape):
    """ソリッドの向きと体積を検証し、外向き法線の正体積ソリッドに正規化する"""
    if shape is None or shape.isNull() or not shape.Solids:
        return shape
    fixed = []
    for sol in shape.Solids:
        bb = sol.BoundBox
        out_pt = FreeCAD.Vector(bb.XMax + 20.0, bb.YMax + 20.0, bb.ZMax + 20.0)
        if (
            sol.Volume > 1e-5
            and sol.Orientation == "Forward"
            and not sol.isInside(out_pt, 1e-4, False)
        ):
            fixed.append(sol)
            continue
        rebuilt = None
        if len(sol.Shells) == 1:
            sh0 = sol.Shells[0].copy()
            sh1 = sh0.copy()
            sh1.reverse()
            for sh_c in (sh0, sh1):
                try:
                    cand = Part.makeSolid(sh_c)
                    if cand.Volume > 1e-5 and not cand.isInside(out_pt, 1e-4, False):
                        rebuilt = cand
                        break
                except Exception:
                    continue
        fixed.append(rebuilt if rebuilt is not None else sol)
    return fixed[0] if len(fixed) == 1 else Part.makeCompound(fixed)


def _make_knuckle_screw(length, r_min, r_maj, pitch=4.5, z0=0.0, taper_ends=True):
    """3Dプリントに強くブーリアン演算が安定する丸山ネジソリッドを生成する"""
    n_z = max(12, int((length / pitch) * 6) + 2)
    n_th = 18
    dr = max(0.2, r_maj - r_min)

    bs_wires = []
    poly_wires = []

    for iz in range(n_z + 1):
        z_rel = (length * iz) / float(n_z)
        if taper_ends:
            taper = min(1.0, z_rel / (pitch * 0.6), (length - z_rel) / (pitch * 0.6))
            amp = dr * max(0.0, taper)
        else:
            amp = dr

        phase_z = (2.0 * math.pi * z_rel) / pitch
        pts = []
        for k in range(n_th):
            th = (2.0 * math.pi * k) / float(n_th)
            f = 0.5 + 0.5 * math.cos(th - phase_z)
            r = r_min + amp * f
            pts.append(FreeCAD.Vector(r * math.cos(th), r * math.sin(th), z0 + z_rel))

        poly_wires.append(Part.makePolygon(pts + [pts[0]]))
        try:
            bs = Part.BSplineCurve()
            bs.interpolate(pts, PeriodicFlag=True)
            bs_wires.append(Part.Wire([bs.toShape()]))
        except Exception:
            pass

    if len(bs_wires) == len(poly_wires):
        try:
            loft = Part.makeLoft(bs_wires, True, False, False, 3)
            loft = _ensure_valid_solid(loft)
            if loft and not loft.isNull() and loft.Solids:
                return loft
        except Exception:
            pass

    return _ensure_valid_solid(Part.makeLoft(poly_wires, True, True))


class CClampDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CClampDialog, self).__init__(parent)
        self.setWindowTitle("Cクランプ（シャコ万力）の設計")
        self.resize(430, 340)
        layout = QtWidgets.QFormLayout(self)

        self.spin_open = QtWidgets.QDoubleSpinBox()
        self.spin_open.setRange(25.0, 160.0)
        self.spin_open.setSingleStep(5.0)
        self.spin_open.setValue(55.0)
        self.spin_open.setSuffix(" mm")

        self.spin_throat = QtWidgets.QDoubleSpinBox()
        self.spin_throat.setRange(18.0, 100.0)
        self.spin_throat.setSingleStep(5.0)
        self.spin_throat.setValue(35.0)
        self.spin_throat.setSuffix(" mm")

        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(12.0, 30.0)
        self.spin_thick.setSingleStep(1.0)
        self.spin_thick.setValue(18.0)
        self.spin_thick.setSuffix(" mm")

        self.spin_screw_d = QtWidgets.QDoubleSpinBox()
        self.spin_screw_d.setRange(10.0, 22.0)
        self.spin_screw_d.setSingleStep(1.0)
        self.spin_screw_d.setValue(14.0)
        self.spin_screw_d.setSuffix(" mm")

        self.spin_clr = QtWidgets.QDoubleSpinBox()
        self.spin_clr.setRange(0.15, 0.60)
        self.spin_clr.setSingleStep(0.05)
        self.spin_clr.setValue(0.30)
        self.spin_clr.setSuffix(" mm")

        layout.addRow("最大口開き:", self.spin_open)
        layout.addRow("フトコロ深さ:", self.spin_throat)
        layout.addRow("フレーム厚み (Z):", self.spin_thick)
        layout.addRow("押しネジ外径:", self.spin_screw_d)
        layout.addRow("ネジ・パッド可動クリアランス:", self.spin_clr)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)
        self.spin_screw_d.valueChanged.connect(self._sync_thick)
        self.spin_clr.valueChanged.connect(self._sync_thick)
        self._sync_thick()

    def _sync_thick(self, *_args):
        # 雌ネジのまわりに 3mm の肉が残る厚みを下限にして、実際に作る厚みを画面に出す
        self.spin_thick.setMinimum(self.spin_screw_d.value() + self.spin_clr.value() * 2.0 + 6.0)

    def get_values(self):
        return {
            "opening": float(self.spin_open.value()),
            "throat": float(self.spin_throat.value()),
            "T": float(self.spin_thick.value()),
            "screw_d": float(self.spin_screw_d.value()),
            "clr": float(self.spin_clr.value()),
        }


class Tool_MakeCClamp:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "c_clamp.png", "c_clamp.jpg", fallback="jig.png"),
            "MenuText": "Cクランプ（シャコ万力）作成",
            "ToolTip": "補強リブ付きCフレーム・丸山押しネジ・首振りスイベルパッドの3点セットを生成します",
        }

    def Activated(self):
        lang = get_language()
        dlg = CClampDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        op = v["opening"]
        th = v["throat"]
        r_maj = v["screw_d"] * 0.5
        r_min = r_maj - 1.25
        clr = v["clr"]
        pitch = 4.5

        # ネジ外径に対して十分な雌ネジ肉厚を確保
        T = max(v["T"], (r_maj + clr + 3.0) * 2.0)
        beam_w = max(18.0, T * 1.20)
        jaw_h = max(18.0, r_maj * 2.4)

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("HandToolDesign")
        doc.openTransaction("CreateCClamp")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("Cクランプ（シャコ万力）作成", lang),
                    initial_text=translate_text("I断面Cフレームと雌ネジを成形中...", lang),
                )

                # 1. Cフレーム本体（押しネジ中心軸 X = 0、背骨を -X 側に配置、Z = 0..T で平置き接地）
                x_spine_in = -th
                x_spine_out = -th - beam_w
                x_tip = r_maj + 5.5
                y_bot0 = -jaw_h
                y_top1 = op + jaw_h

                outer_pts = [
                    FreeCAD.Vector(x_spine_out, y_bot0, 0.0),
                    FreeCAD.Vector(x_tip, y_bot0, 0.0),
                    FreeCAD.Vector(x_tip, 0.0, 0.0),
                    FreeCAD.Vector(x_spine_in, 0.0, 0.0),
                    FreeCAD.Vector(x_spine_in, op, 0.0),
                    FreeCAD.Vector(x_tip, op, 0.0),
                    FreeCAD.Vector(x_tip, y_top1, 0.0),
                    FreeCAD.Vector(x_spine_out, y_top1, 0.0),
                    FreeCAD.Vector(x_spine_out, y_bot0, 0.0),
                ]
                frame = Part.Face(Part.makePolygon(outer_pts)).extrude(FreeCAD.Vector(0.0, 0.0, T))

                # 上アゴ先端のフラット受け座（アンビルパッド）
                anvil_r = min(T * 0.48, r_maj + 3.5)
                anvil = Part.makeCylinder(
                    anvil_r, 2.5,
                    FreeCAD.Vector(0.0, op + 0.5, T * 0.5),
                    FreeCAD.Vector(0.0, -1.0, 0.0),
                )
                frame = frame.fuse(anvil)

                # 背骨部分のI断面ポケット肉抜き（軽量・高剛性化）
                if T >= 14.0 and (beam_w - 9.0) >= 6.0:
                    rec_d = min(2.4, T * 0.14)
                    p_pts = [
                        FreeCAD.Vector(x_spine_out + 4.5, y_bot0 + 4.5, 0.0),
                        FreeCAD.Vector(x_spine_in - 4.5, y_bot0 + 4.5, 0.0),
                        FreeCAD.Vector(x_spine_in - 4.5, y_top1 - 4.5, 0.0),
                        FreeCAD.Vector(x_spine_out + 4.5, y_top1 - 4.5, 0.0),
                        FreeCAD.Vector(x_spine_out + 4.5, y_bot0 + 4.5, 0.0),
                    ]
                    p_top = Part.Face(Part.makePolygon(p_pts)).extrude(FreeCAD.Vector(0.0, 0.0, rec_d + 0.5))
                    p_top.translate(FreeCAD.Vector(0.0, 0.0, T - rec_d))
                    p_bot = Part.Face(Part.makePolygon(p_pts)).extrude(FreeCAD.Vector(0.0, 0.0, rec_d + 0.5))
                    p_bot.translate(FreeCAD.Vector(0.0, 0.0, -0.5))
                    frame = frame.cut(p_top).cut(p_bot)

                # 下アゴの雌ネジカット ＋ 上下入口の面取りガイド
                fem_len = jaw_h + 8.0
                fem_screw = _make_knuckle_screw(
                    fem_len, r_min + clr, r_maj + clr, pitch=pitch, z0=0.0, taper_ends=False
                )
                fem_screw.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), -90.0)
                fem_screw.translate(FreeCAD.Vector(0.0, y_bot0 - 4.0, T * 0.5))
                frame = _ensure_valid_solid(frame.cut(fem_screw))

                chamf_in = Part.makeCone(
                    r_maj + clr + 1.2, r_min, 2.2,
                    FreeCAD.Vector(0.0, y_bot0 - 0.2, T * 0.5),
                    FreeCAD.Vector(0.0, 1.0, 0.0),
                )
                chamf_out = Part.makeCone(
                    r_maj + clr + 1.2, r_min, 2.2,
                    FreeCAD.Vector(0.0, 0.2, T * 0.5),
                    FreeCAD.Vector(0.0, -1.0, 0.0),
                )
                frame = _ensure_valid_solid(frame.cut(chamf_in).cut(chamf_out))

                bar.update(55, translate_text("雄ネジスピンドルと手回しノブを生成中...", lang))
                # 2. 押しネジスピンドル（ノブ底面を Z = 0 接地で直立配置）
                knob_h = 14.0
                knob_r = max(18.0, r_maj * 2.2)
                knob = Part.makeCylinder(knob_r, knob_h)
                for i in range(6):
                    ang = math.radians(60.0 * i)
                    sc = Part.makeCylinder(
                        knob_r * 0.28, knob_h + 2.0,
                        FreeCAD.Vector(
                            (knob_r * 1.12) * math.cos(ang),
                            (knob_r * 1.12) * math.sin(ang),
                            -1.0,
                        ),
                    )
                    knob = knob.cut(sc)

                thread_l = op + jaw_h + 8.0
                male_screw = _make_knuckle_screw(
                    thread_l, r_min, r_maj, pitch=pitch, z0=knob_h - 1.0, taper_ends=True
                )
                neck_z = knob_h - 1.0 + thread_l
                ball_r = max(4.2, r_min * 0.76)
                neck = Part.makeCylinder(ball_r * 0.68, 5.5, FreeCAD.Vector(0.0, 0.0, neck_z - 1.0))
                ball = Part.makeSphere(ball_r, FreeCAD.Vector(0.0, 0.0, neck_z + 4.8))
                spindle = _ensure_valid_solid(knob.fuse(male_screw).fuse(neck).fuse(ball))
                spindle.translate(FreeCAD.Vector(x_tip + knob_r + 16.0, op * 0.35, 0.0))

                bar.update(82, translate_text("スナップ式スイベルパッドを生成中...", lang))
                # 3. 首振りスイベルパッド（Z = 0 接地）
                pad_r = max(10.5, r_maj * 1.35)
                pad_h = 4.0 + ball_r * 1.65
                pad = Part.makeCylinder(pad_r, 4.0).fuse(
                    Part.makeCylinder(ball_r + 3.2, pad_h, FreeCAD.Vector(0.0, 0.0, 0.0))
                )
                sock_sp = Part.makeSphere(ball_r + clr, FreeCAD.Vector(0.0, 0.0, 4.0 + ball_r * 0.95))
                entry_cyl = Part.makeCylinder(
                    ball_r * 0.94, ball_r * 2.0, FreeCAD.Vector(0.0, 0.0, 4.0 + ball_r * 0.95)
                )
                slit1 = Part.makeBox(1.4, pad_r * 2.2, pad_h, FreeCAD.Vector(-0.7, -pad_r * 1.1, 4.2))
                slit2 = Part.makeBox(pad_r * 2.2, 1.4, pad_h, FreeCAD.Vector(-pad_r * 1.1, -0.7, 4.2))
                pad = _ensure_valid_solid(
                    pad.cut(sock_sp).cut(entry_cyl).cut(slit1).cut(slit2)
                )
                pad.translate(FreeCAD.Vector(x_tip + knob_r + 16.0, -jaw_h, 0.0))

                for shape, name, col in (
                    (frame, "CClamp_Frame", (0.85, 0.28, 0.18)),
                    (spindle, "CClamp_Spindle", (0.24, 0.27, 0.32)),
                    (pad, "CClamp_SwivelPad", (0.24, 0.27, 0.32)),
                ):
                    o = doc.addObject("Part::Feature", name)
                    o.Shape = shape
                    if hasattr(o, "ViewObject") and o.ViewObject:
                        o.ViewObject.ShapeColor = col
                        o.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "Cクランプ（シャコ万力）")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeCClamp error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None, _t("エラー", "Error"),
                _t(f"Cクランプ生成中にエラーが発生しました:\n{e}", f"An error occurred while creating the C-clamp:\n{e}")
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCClamp", Tool_MakeCClamp())
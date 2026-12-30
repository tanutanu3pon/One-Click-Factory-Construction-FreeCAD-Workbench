# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeDripper.py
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


class DripperDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(DripperDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Coffee Dripper Generator" if is_en else "コーヒードリッパー作成")
        self.resize(410, 350)

        layout = QtWidgets.QFormLayout(self)

        self.combo_shape = QtWidgets.QComboBox()
        self.combo_shape.addItems([
            "円錐V型 (V60風・大1穴)",
            "台形フラット底 (カリタ風・1〜3穴)"
        ])

        self.spin_top_d = QtWidgets.QDoubleSpinBox()
        self.spin_top_d.setRange(70.0, 160.0)
        self.spin_top_d.setSingleStep(2.0)
        self.spin_top_d.setValue(112.0)
        self.spin_top_d.setSuffix(" mm")

        self.spin_base_d = QtWidgets.QDoubleSpinBox()
        self.spin_base_d.setRange(65.0, 150.0)
        self.spin_base_d.setSingleStep(2.0)
        self.spin_base_d.setValue(105.0)
        self.spin_base_d.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(1.8, 5.0)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setValue(2.5)
        self.spin_wall.setSuffix(" mm")

        self.spin_holes = QtWidgets.QSpinBox()
        self.spin_holes.setRange(1, 3)
        self.spin_holes.setValue(3)
        self.spin_holes.setSuffix(" 穴" if not is_en else " holes")

        self.combo_rib = QtWidgets.QComboBox()
        self.combo_rib.addItems([
            "スパイラルリブ (螺旋溝・V60風)",
            "ストレート縦リブ",
            "リブなし"
        ])

        self.spin_rib_count = QtWidgets.QSpinBox()
        self.spin_rib_count.setRange(6, 24)
        self.spin_rib_count.setValue(12)
        self.spin_rib_count.setSuffix(" 本" if not is_en else " ribs")

        self.chk_handle = QtWidgets.QCheckBox(
            "Add side finger handle" if is_en else "持ち手ハンドルを付ける"
        )
        self.chk_handle.setChecked(True)

        layout.addRow("<b>ドリッパー形式:</b>", self.combo_shape)
        layout.addRow("<b>上部内径:</b>", self.spin_top_d)
        layout.addRow("<b>カップ乗せ台座外径:</b>", self.spin_base_d)
        layout.addRow("<b>肉厚:</b>", self.spin_wall)
        layout.addRow("<b>抽出穴数 (台形時):</b>", self.spin_holes)
        layout.addRow("<b>内側リブ形状:</b>", self.combo_rib)
        layout.addRow("<b>リブの本数:</b>", self.spin_rib_count)
        layout.addRow("", self.chk_handle)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.combo_shape.currentIndexChanged.connect(self._sync_ui)
        self.combo_rib.currentIndexChanged.connect(self._sync_ui)
        self._sync_ui()

    def _sync_ui(self, *args):
        is_trap = (self.combo_shape.currentIndex() == 1)
        self.spin_holes.setEnabled(is_trap)
        self.spin_rib_count.setEnabled(self.combo_rib.currentIndex() != 2)

    def get_values(self):
        return {
            "shape_type": self.combo_shape.currentIndex(),
            "top_d": float(self.spin_top_d.value()),
            "base_d": float(self.spin_base_d.value()),
            "wall": float(self.spin_wall.value()),
            "holes": int(self.spin_holes.value()),
            "rib_type": self.combo_rib.currentIndex(),
            "rib_count": int(self.spin_rib_count.value()),
            "with_handle": self.chk_handle.isChecked(),
        }


class Tool_MakeDripper:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "dripper.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "mug.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "コーヒードリッパー作成",
            "ToolTip": "円錐V型・台形型のコーヒードリッパー（スパイラルリブ・カップ台座・持ち手付き）を生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _make_ellipse_wire(self, rx, ry, z_val):
        center = FreeCAD.Vector(0.0, 0.0, z_val)
        if rx >= ry:
            ell = Part.Ellipse(center, rx, ry)
        else:
            ell = Part.Ellipse(
                FreeCAD.Vector(0.0, ry, z_val),
                FreeCAD.Vector(rx, 0.0, z_val),
                center
            )
        return Part.Wire([ell.toShape()])

    def _create_base_flange(self, r_base, r_hole_clear, wall):
        """カップ乗せ台座プレート＋ズレ止め下リング＋覗き窓を生成"""
        flange_t = max(2.6, wall * 1.1)
        r_base = max(r_base, r_hole_clear + 12.0)  # 胴の底より小さい台座にしない
        flange = Part.makeCylinder(r_base, flange_t)

        # カップ内径に引っかかる底面ズレ止めリング
        r_guide_out = max(r_hole_clear + 4.0, r_base * 0.66)
        r_guide_in = max(r_hole_clear + 1.5, r_guide_out - max(2.2, wall * 0.9))
        guide_h = 3.2
        guide = Part.makeCylinder(
            r_guide_out, guide_h, FreeCAD.Vector(0, 0, -guide_h)
        ).cut(
            Part.makeCylinder(r_guide_in, guide_h + 2.0, FreeCAD.Vector(0, 0, -guide_h - 1.0))
        )
        base = flange.fuse(guide)

        # コーヒー液面確認用の小覗き窓（±Y側に2箇所）
        r_win_pos = (r_guide_out + r_base) * 0.50
        win_r = max(2.5, min(5.5, (r_base - r_guide_out) * 0.28))
        if win_r >= 2.5:
            w1 = Part.makeCylinder(win_r, flange_t + 4.0, FreeCAD.Vector(0, r_win_pos, -2.0))
            w2 = Part.makeCylinder(win_r, flange_t + 4.0, FreeCAD.Vector(0, -r_win_pos, -2.0))
            try:
                base = base.cut(w1.fuse(w2))
            except Exception:
                pass
        return base, flange_t

    def _create_spiral_or_straight_ribs(
        self, rib_type, rib_count, r_bot_in, r_top_in, h_cone, z_start,
        is_trap=False, ry_bot_in=None, wall=0.0
    ):
        """内壁に沿うスパイラルリブまたはストレート縦リブを生成"""
        if rib_type == 2 or rib_count <= 0:
            return []

        rib_r = 1.25
        twist_rad = math.radians(75.0) if rib_type == 0 else 0.0
        n_pts = 14
        z0 = z_start + 3.0
        z1 = h_cone - 3.0
        if z1 <= z0 + 5.0:
            return []

        ry_b = ry_bot_in if (is_trap and ry_bot_in is not None) else r_bot_in
        rib_solids = []

        if not is_trap:
            pts = []
            for k in range(n_pts + 1):
                frac = k / float(n_pts)
                zk = z0 + (z1 - z0) * frac
                rk = (r_bot_in + (r_top_in - r_bot_in) * (zk / float(h_cone))) - rib_r * 0.15
                ang = twist_rad * frac
                pts.append(FreeCAD.Vector(rk * math.cos(ang), rk * math.sin(ang), zk))
            bs = Part.BSplineCurve()
            bs.interpolate(pts)
            spine = Part.Wire([bs.toShape()])
            tan0 = pts[1] - pts[0]
            tan0.normalize()
            prof = Part.Wire([Part.makeCircle(rib_r, pts[0], tan0)])
            try:
                base_rib = spine.makePipeShell([prof], True, True)
                if base_rib and not base_rib.isNull() and base_rib.Solids:
                    for i in range(rib_count):
                        rc = base_rib.copy()
                        rc.rotate(
                            FreeCAD.Vector(0, 0, 0),
                            FreeCAD.Vector(0, 0, 1),
                            (360.0 / float(rib_count)) * i
                        )
                        rib_solids.append(rc)
            except Exception:
                pass
            return rib_solids

        for i in range(rib_count):
            ang0 = (2.0 * math.pi * i) / float(rib_count)
            pts = []
            for k in range(n_pts + 1):
                frac = k / float(n_pts)
                zk = z0 + (z1 - z0) * frac
                # 内壁は Z=wall の長丸から Z=h_cone+3 の円へ広がる。同じ式で壁の位置を求める
                t_h = (zk - wall) / float(h_cone + 3.0 - wall)
                rx_k = r_bot_in + (r_top_in + 0.8 - r_bot_in) * t_h
                ry_k = ry_b + (r_top_in + 0.8 - ry_b) * t_h
                ang = ang0 + twist_rad * frac
                px = (rx_k - rib_r * 0.15) * math.cos(ang)
                py = (ry_k - rib_r * 0.15) * math.sin(ang)
                pts.append(FreeCAD.Vector(px, py, zk))
            bs = Part.BSplineCurve()
            bs.interpolate(pts)
            spine = Part.Wire([bs.toShape()])
            tan0 = pts[1] - pts[0]
            tan0.normalize()
            prof = Part.Wire([Part.makeCircle(rib_r, pts[0], tan0)])
            try:
                rib = spine.makePipeShell([prof], True, True)
                if rib and not rib.isNull() and rib.Solids:
                    rib_solids.append(rib)
            except Exception:
                continue

        return rib_solids

    def _create_side_handle(self, r_bot_out, r_top_out, h_cone, flange_t, wall, inner_cav=None):
        """
        +X側の指掛けD字ハンドルを3次ベジェ曲線で生成する。
        全制御点の Z >= flange_t + tube_r + 8.0 を厳守することで、
        カップ乗せ台座プレートへの接触・貫通を完全に防止する。
        """
        tube_r = 4.0
        z_top = h_cone * 0.84
        # 台座上面から確実にクリアランスを確保する下端高さ
        z_bot = max(flange_t + tube_r + 8.0, h_cone * 0.24)
        z_bot = min(z_bot, z_top - 18.0)

        r_at_top = r_bot_out + (r_top_out - r_bot_out) * (z_top / float(h_cone))
        r_at_bot = r_bot_out + (r_top_out - r_bot_out) * (z_bot / float(h_cone))

        # 斜面への接続時に断面上下に隙間ができないよう、肉厚奥まで少し深く差し込んでから内面トリムする
        embed = max(3.5, wall * 1.4 + tube_r * 0.5)
        reach = r_top_out + max(24.0, h_cone * 0.30)

        p0 = FreeCAD.Vector(max(2.0, r_at_top - embed), 0.0, z_top)
        p1 = FreeCAD.Vector(reach + 4.0, 0.0, z_top + 4.0)
        p2 = FreeCAD.Vector(reach + 8.0, 0.0, z_bot + (z_top - z_bot) * 0.14)
        p3 = FreeCAD.Vector(max(2.0, r_at_bot - embed), 0.0, z_bot)

        bz = Part.BezierCurve()
        bz.setPoles([p0, p1, p2, p3])
        spine = Part.Wire([bz.toShape()])

        tan0 = bz.tangent(bz.FirstParameter)[0]
        if tan0.Length < 1e-6:
            tan0 = FreeCAD.Vector(1.0, 0.0, 0.0)
        else:
            tan0.normalize()

        prof = Part.Wire([Part.makeCircle(tube_r, p0, tan0)])
        handle = spine.makePipeShell([prof], True, True)

        # ドリッパー内壁より内側へ突き出た差し込み部分を内面空洞でツライチにトリム
        if inner_cav is not None and handle and not handle.isNull():
            try:
                trimmed = handle.cut(inner_cav)
                if trimmed and not trimmed.isNull() and trimmed.Solids:
                    handle = trimmed
            except Exception:
                pass

        return handle

    def Activated(self):
        lang = get_language()
        dlg = DripperDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        shape_type = vals["shape_type"]
        r_top_in = vals["top_d"] * 0.5
        r_base = vals["base_d"] * 0.5
        wall = vals["wall"]
        r_top_out = r_top_in + wall

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("TablewareDesign")
        doc.openTransaction("CreateCoffeeDripper")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("コーヒードリッパー作成", lang),
                    initial_text=translate_text("ドリッパー本体シェルを生成中...", lang)
                )

                if shape_type == 0:  # 円錐 V60風 (半頂角30度 = 60度コーン)
                    r_bot_in = max(10.0, min(14.0, r_top_in * 0.22))
                    h_cone = max(55.0, (r_top_in - r_bot_in) / math.tan(math.radians(30.0)))
                    r_bot_out = r_bot_in + wall

                    outer_shell = Part.makeCone(r_bot_out, r_top_out, h_cone)
                    rim_ring = Part.makeTorus(
                        r_top_out - wall * 0.4, wall * 0.72, FreeCAD.Vector(0, 0, h_cone)
                    )
                    inner_cav = Part.makeCone(
                        max(2.0, r_bot_in - 1.2), r_top_in + 1.2, h_cone + 6.0,
                        FreeCAD.Vector(0, 0, -3.0)
                    )
                    base_flange, flange_t = self._create_base_flange(r_base, r_bot_out, wall)
                    body_raw = outer_shell.fuse(base_flange).fuse(rim_ring)
                    dripper_body = body_raw.cut(inner_cav)
                    ry_bot_in = None
                    obj_name = "CoffeeDripper_V60"

                else:  # 台形 カリタ風 (底面長丸フラット + 1?3抽出穴)
                    rx_bot_in = max(18.0, min(28.0, r_top_in * 0.42))
                    ry_bot_in = max(8.0, min(12.0, r_top_in * 0.18))
                    h_cone = max(62.0, (r_top_in - ry_bot_in) * 1.48)
                    rx_bot_out = rx_bot_in + wall
                    ry_bot_out = ry_bot_in + wall

                    w_ob = self._make_ellipse_wire(rx_bot_out, ry_bot_out, 0.0)
                    w_ot = self._make_ellipse_wire(r_top_out, r_top_out, h_cone)
                    outer_shell = Part.makeLoft([w_ob, w_ot], True, True)
                    rim_ring = Part.makeTorus(
                        r_top_out - wall * 0.4, wall * 0.72, FreeCAD.Vector(0, 0, h_cone)
                    )

                    w_ib = self._make_ellipse_wire(rx_bot_in, ry_bot_in, wall)
                    w_it = self._make_ellipse_wire(r_top_in + 0.8, r_top_in + 0.8, h_cone + 3.0)
                    inner_cav = Part.makeLoft([w_ib, w_it], True, True)

                    base_flange, flange_t = self._create_base_flange(r_base, rx_bot_out, wall)
                    dripper_body = outer_shell.fuse(base_flange).fuse(rim_ring).cut(inner_cav)

                    n_holes = vals["holes"]
                    hole_r = 2.6 if n_holes >= 2 else 3.8
                    hole_xs = (
                        [0.0] if n_holes == 1
                        else ([-8.0, 8.0] if n_holes == 2 else [-11.0, 0.0, 11.0])
                    )
                    hole_cutters = [
                        Part.makeCylinder(hole_r, wall + 8.0, FreeCAD.Vector(hx, 0.0, -4.0))
                        for hx in hole_xs
                    ]
                    dripper_body = dripper_body.cut(Part.makeCompound(hole_cutters))
                    r_bot_in = rx_bot_in
                    r_bot_out = rx_bot_out
                    obj_name = "CoffeeDripper_Trapezoid"

                add_parts = []
                if vals["rib_type"] != 2:
                    bar.update(50, translate_text("内側の抽出リブを生成中...", lang))
                    ribs = self._create_spiral_or_straight_ribs(
                        vals["rib_type"], vals["rib_count"],
                        r_bot_in, r_top_in, h_cone, flange_t,
                        is_trap=(shape_type == 1), ry_bot_in=ry_bot_in, wall=wall
                    )
                    add_parts.extend(ribs)

                if vals["with_handle"]:
                    bar.update(72, translate_text("持ち手ハンドルを生成中...", lang))
                    handle = self._create_side_handle(
                        r_bot_out, r_top_out, h_cone, flange_t, wall, inner_cav=inner_cav
                    )
                    if handle and not handle.isNull() and handle.Solids:
                        add_parts.append(handle)

                bar.update(84, translate_text("全パーツを一体化中...", lang))
                final_shape = dripper_body
                if add_parts:
                    for tol in (0.0, 1e-3, 1e-2):
                        try:
                            fused = (
                                dripper_body.multiFuse(add_parts, tol)
                                if tol > 0.0
                                else dripper_body.multiFuse(add_parts)
                            )
                            if fused and not fused.isNull() and fused.Solids:
                                final_shape = fused
                                break
                        except Exception:
                            continue
                    else:
                        final_shape = Part.makeCompound([dripper_body] + add_parts)

                final_shape = self._safe_remove_splitter(final_shape)

                bar.update(94, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", obj_name)
                obj.Shape = final_shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.94, 0.93, 0.90)
                    obj.ViewObject.DisplayMode = "Shaded"
                    try:
                        obj.ViewObject.Deviation = 0.15
                    except Exception:
                        pass

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeDripper error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create coffee dripper:\n{str(e)}"
                if lang == "English"
                else f"コーヒードリッパーの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeDripper", Tool_MakeDripper())
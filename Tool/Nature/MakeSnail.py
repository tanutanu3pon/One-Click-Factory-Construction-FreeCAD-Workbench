# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/MakeSnail.py
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _is_valid_solid(shape):
    if shape is None or shape.isNull():
        return False
    solids = getattr(shape, "Solids", None) or []
    return len(solids) > 0 and sum(max(0.0, s.Volume) for s in solids) > 1e-4


def _safe_remove_splitter(shape):
    try:
        cleaned = shape.removeSplitter()
        if _is_valid_solid(cleaned):
            return cleaned
    except Exception:
        pass
    return shape


class SnailShellDialog(TranslatedDialog):
    """カタツムリの貝殻（完全中実ソリッド・対数螺旋）設計ダイアログ"""
    def __init__(self, parent=None):
        super(SnailShellDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Snail Shell Generator" if is_en else "カタツムリの貝殻作成")
        self.resize(410, 320)

        layout = QtWidgets.QFormLayout(self)

        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(10.0, 300.0)
        self.spin_size.setSingleStep(5.0)
        self.spin_size.setDecimals(1)
        self.spin_size.setValue(40.0)
        self.spin_size.setSuffix(" mm")

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "標準マイマイ型 (自然な丸み)",
            "平巻き型 (アンモナイト・ヒラマキ風)",
            "高巻き型 (こんもり円錐ドーム)"
        ])

        self.spin_turns = QtWidgets.QDoubleSpinBox()
        self.spin_turns.setRange(1.5, 4.0)
        self.spin_turns.setSingleStep(0.25)
        self.spin_turns.setValue(3.0)
        self.spin_turns.setSuffix(" 回転" if not is_en else " turns")

        self.combo_hand = QtWidgets.QComboBox()
        self.combo_hand.addItems([
            "右巻き (標準)",
            "左巻き (ヒダリマキ)"
        ])

        self.chk_aperture = QtWidgets.QCheckBox(
            "Add shallow recess at opening (unchecked = 100% solid)"
            if is_en
            else "殻の入り口を少し凹ませる (OFFで完全ソリッド)"
        )
        self.chk_aperture.setChecked(False)

        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems([
            "琥珀ブラウン (定番カタツムリ)",
            "ライトベージュ (ナチュラル)",
            "翡翠グリーン",
            "パールホワイト"
        ])

        layout.addRow(
            "<b>Shell Diameter:</b>" if is_en else "<b>貝の大きさ (最大外径):</b>",
            self.spin_size
        )
        layout.addRow(
            "<b>Shell Shape:</b>" if is_en else "<b>貝のフォルム:</b>",
            self.combo_style
        )
        layout.addRow(
            "<b>Turns:</b>" if is_en else "<b>巻き数:</b>",
            self.spin_turns
        )
        layout.addRow(
            "<b>Coiling Direction:</b>" if is_en else "<b>巻き方向:</b>",
            self.combo_hand
        )
        layout.addRow("", self.chk_aperture)
        layout.addRow(
            "<b>Color:</b>" if is_en else "<b>カラー:</b>",
            self.combo_color
        )
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "size": float(self.spin_size.value()),
            "style": int(self.combo_style.currentIndex()),
            "turns": float(self.spin_turns.value()),
            # 右巻き = 頂上から見て、外へ向かって時計回り（右ねじと同じ向き）
            "handed": -1.0 if self.combo_hand.currentIndex() == 0 else 1.0,
            "with_aperture": bool(self.chk_aperture.isChecked()),
            "color_idx": int(self.combo_color.currentIndex()),
        }


class Tool_MakeSnail:
    def GetResources(self):
        icon_path = resolve_icon_path(
            __file__, "snail.png", "snail.jpg", fallback="dangomushi.png"
        )
        return {
            "Pixmap": icon_path,
            "MenuText": "カタツムリの貝殻作成",
            "ToolTip": "3D対数螺旋から中身が詰まった滑らかなカタツムリの貝殻ソリッドを生成します",
        }

    def _spiral_frame(self, theta, r0, b, h_slope, r_max, handed):
        """
        対数螺旋上の中心座標と、ねじれゼロの右手系正規直交基底 (U, V, N) を返す。
        """
        r = r0 * math.exp(b * theta)
        ang = handed * theta
        ca = math.cos(ang)
        sa = math.sin(ang)

        center = FreeCAD.Vector(
            r * ca,
            r * sa,
            h_slope * (r_max - r),
        )

        tx = b * ca - handed * sa
        ty = b * sa + handed * ca
        tz = -h_slope * b
        n_vec = FreeCAD.Vector(tx, ty, tz)
        n_vec.normalize()

        radial = FreeCAD.Vector(ca, sa, 0.0)
        u_raw = radial - n_vec * radial.dot(n_vec)
        if u_raw.Length < 1e-6:
            u_vec = FreeCAD.Vector(1.0, 0.0, 0.0)
        else:
            u_vec = u_raw
            u_vec.normalize()

        v_vec = n_vec.cross(u_vec)
        v_vec.normalize()

        return center, u_vec, v_vec, n_vec, r

    def _make_section_wire(self, center, u_vec, v_vec, rx, rz, n_pts=28):
        """正規直交基底 (U, V) 上に滑らかな楕円閉ワイヤー（周期BSpline）を生成"""
        pts = []
        for i in range(n_pts):
            phi = (2.0 * math.pi * i) / float(n_pts)
            pt = center + (u_vec * (rx * math.cos(phi))) + (v_vec * (rz * math.sin(phi)))
            pts.append(pt)
        bs = Part.BSplineCurve()
        bs.interpolate(pts, PeriodicFlag=True)
        return Part.Wire([bs.toShape()])

    def _make_sample_at_theta(self, theta, theta_max, r0, b, h_slope, r_max, handed, k_tube, aspect_z, scale_mul=1.0):
        frac = min(1.0, max(0.0, theta / max(1e-6, theta_max)))
        center, u_vec, v_vec, n_vec, r_c = self._spiral_frame(
            theta, r0, b, h_slope, r_max, handed
        )
        flare = 1.0 + 0.03 * (max(0.0, (frac - 0.94) / 0.06) ** 2)
        rx = max(0.18, r_c * k_tube * flare * scale_mul)
        rz = max(0.18, rx * aspect_z)
        wire = self._make_section_wire(center, u_vec, v_vec, rx, rz, n_pts=28)
        return center, u_vec, v_vec, n_vec, rx, rz, wire

    def _build_inner_core_solid(self, r0, r_max, M, h_slope, k_tube, aspect_z):
        """
        巻き始めの内側と底面（へそ）の空洞を完全に埋める内部中実コアを生成する。
        全周で外殻の肉厚内部に収まる寸法のため、外側の渦巻き模様を一切壊さない。
        """
        r_prev = r_max / M
        z_top = h_slope * (r_max - r0)
        z_prev = h_slope * (r_max - r_prev)
        rz_prev = r_prev * k_tube * aspect_z

        r_core_top = max(0.4, r0 * 0.92)
        r_core_bot = max(r_core_top + 0.25, r_prev * 0.80)
        z_core_bot = z_prev - rz_prev * 0.42
        core_h = max(0.8, z_top - z_core_bot)

        core = Part.makeCone(
            r_core_bot,
            r_core_top,
            core_h,
            FreeCAD.Vector(0.0, 0.0, z_core_bot),
            FreeCAD.Vector(0.0, 0.0, 1.0),
        )
        apex_cap = Part.makeSphere(
            max(0.35, r0 * k_tube * aspect_z * 0.95),
            FreeCAD.Vector(0.0, 0.0, z_top),
        )
        try:
            fused = core.fuse(apex_cap)
            if _is_valid_solid(fused):
                return fused
        except Exception:
            pass
        return core

    def _build_shell_solid(self, style_idx, turns, handed, with_aperture, progress_cb=None, lang="日本語"):
        """
        細かい角度刻み＋ruledロフト＋微小差し込みオーバーラップ＋内部コア結合で、
        継ぎ目溝ゼロ・内部100%中実の単一ソリッド貝殻を生成する。
        """
        style_params = {
            0: (2.15, 0.42, 0.92, 1.22),  # 標準マイマイ型
            1: (2.05, 0.14, 0.84, 1.20),  # 平巻き型
            2: (1.95, 0.78, 0.98, 1.20),  # 高巻き型
        }
        M, h_slope, aspect_z, overlap_alpha = style_params.get(style_idx, style_params[0])

        b = math.log(M) / (2.0 * math.pi)
        theta_max = turns * 2.0 * math.pi

        r_max = 20.0
        r0 = r_max * math.exp(-b * theta_max)

        k_touch = ((M - 1.0) / (M + 1.0)) * math.sqrt(1.0 + h_slope * h_slope)
        k_tube = min(0.76, max(0.32, k_touch * overlap_alpha))

        steps_per_turn = 48
        chunk_steps = 24
        total_steps = max(chunk_steps, int(round(turns * steps_per_turn)))
        d_theta = theta_max / float(total_steps)

        samples = []
        for i in range(total_steps + 1):
            th = i * d_theta
            samples.append(
                self._make_sample_at_theta(
                    th, theta_max, r0, b, h_slope, r_max, handed, k_tube, aspect_z, scale_mul=1.0
                )
            )

        chunk_solids = []
        idx_start = 0
        chunk_count = max(1, int(math.ceil(total_steps / float(chunk_steps))))
        c_idx = 0

        while idx_start < total_steps:
            idx_end = min(total_steps, idx_start + chunk_steps)
            if progress_cb:
                pct = 15 + int(45 * (c_idx / float(chunk_count)))
                progress_cb(pct, translate_text("対数螺旋シェルを中実ロフト生成中...", lang))

            wires = []
            if idx_start > 0:
                th_lead = max(0.0, idx_start * d_theta - 0.35 * d_theta)
                lead_sample = self._make_sample_at_theta(
                    th_lead, theta_max, r0, b, h_slope, r_max, handed, k_tube, aspect_z, scale_mul=0.96
                )
                wires.append(lead_sample[6])

            for k in range(idx_start, idx_end + 1):
                wires.append(samples[k][6])

            loft = Part.makeLoft(wires, True, True)
            if _is_valid_solid(loft):
                chunk_solids.append(loft)

            idx_start = idx_end
            c_idx += 1

        if not chunk_solids:
            raise RuntimeError(translate_text("貝殻のロフトソリッド生成に失敗しました。", get_language()))

        c0, _, _, _, rx0, rz0, _ = samples[0]
        start_cap = Part.makeSphere(min(rx0, rz0) * 0.98, c0)
        inner_core = self._build_inner_core_solid(r0, r_max, M, h_slope, k_tube, aspect_z)

        if progress_cb:
            progress_cb(65, translate_text("内部コアと巻き構造を単一ソリッドへ統合中...", lang))

        all_parts = [inner_core, start_cap] + chunk_solids
        shell_solid = None

        for tol in (1e-3, 1e-2):
            try:
                cand = all_parts[0].multiFuse(all_parts[1:], tol)
                if _is_valid_solid(cand) and len(cand.Solids) == 1 and cand.Volume >= chunk_solids[-1].Volume * 0.95:
                    shell_solid = cand
                    break
            except Exception:
                continue

        if shell_solid is None:
            acc = all_parts[0]
            leftovers = []
            for p in all_parts[1:]:
                merged = False
                for tol in (None, 1e-3, 1e-2):
                    try:
                        cand = acc.fuse(p, tol) if tol is not None else acc.fuse(p)
                        if _is_valid_solid(cand) and cand.Volume >= acc.Volume * 0.95:
                            acc = cand
                            merged = True
                            break
                    except Exception:
                        continue
                if not merged:
                    leftovers.append(p)
            shell_solid = Part.makeCompound([acc] + leftovers) if leftovers else acc

        if with_aperture:
            if progress_cb:
                progress_cb(85, translate_text("殻口（入り口）を浅く成形中...", lang))
            c_end, u_end, v_end, n_end, rx_end, rz_end, _ = samples[-1]
            r_cut = min(rx_end, rz_end) * 0.72
            depth_cut = r_cut * 0.55
            if r_cut > 0.3 and depth_cut > 0.3:
                p_out = c_end + n_end * (r_cut * 0.35)
                p_in = c_end - n_end * depth_cut
                cut_dir = p_in - p_out
                cut_len = cut_dir.Length
                cut_dir.normalize()
                try:
                    cyl = Part.makeCylinder(r_cut, cut_len, p_out, cut_dir)
                    cap_sp = Part.makeSphere(r_cut, p_in)
                    cutter = cyl.fuse(cap_sp)
                    cand_cut = shell_solid.cut(cutter)
                    if _is_valid_solid(cand_cut) and cand_cut.Volume >= shell_solid.Volume * 0.70:
                        shell_solid = cand_cut
                except Exception:
                    pass

        return _safe_remove_splitter(shell_solid)

    def create_snail_shell(self, vals, lang="日本語"):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("SnailShellDesign")
        doc.openTransaction("CreateSnailShell")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("カタツムリの貝殻作成", lang),
                    initial_text=translate_text("対数螺旋の断面プロファイルを計算中...", lang),
                )

                shell_shape = self._build_shell_solid(
                    style_idx=vals["style"],
                    turns=vals["turns"],
                    handed=vals["handed"],
                    with_aperture=vals["with_aperture"],
                    progress_cb=bar.update,
                    lang=lang,
                )

                bar.update(92, translate_text("指定サイズへスケーリング・配置中...", lang))

                target_size = max(5.0, float(vals["size"]))
                bb = shell_shape.BoundBox
                cur_dia = max(bb.XLength, bb.YLength)
                if cur_dia > 1e-6:
                    scale_factor = target_size / cur_dia
                    if abs(scale_factor - 1.0) > 1e-4:
                        mat = FreeCAD.Matrix()
                        mat.scale(scale_factor, scale_factor, scale_factor)
                        shell_shape = shell_shape.transformGeometry(mat)

                bb2 = shell_shape.BoundBox
                shell_shape.translate(
                    FreeCAD.Vector(
                        -0.5 * (bb2.XMin + bb2.XMax),
                        -0.5 * (bb2.YMin + bb2.YMax),
                        -bb2.ZMin,
                    )
                )

                colors = [
                    (0.66, 0.38, 0.18),  # 琥珀ブラウン
                    (0.84, 0.74, 0.56),  # ライトベージュ
                    (0.24, 0.58, 0.42),  # 翡翠グリーン
                    (0.92, 0.92, 0.94),  # パールホワイト
                ]
                col = colors[vals["color_idx"] % len(colors)]

                obj = doc.addObject("Part::Feature", f"SnailShell_{int(round(target_size))}mm")
                obj.Shape = shell_shape

                vo = getattr(obj, "ViewObject", None)
                if vo is not None:
                    vo.ShapeColor = col
                    vo.DisplayMode = "Shaded"
                    try:
                        vo.Deviation = 0.05
                    except Exception:
                        pass

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSnail error: {e}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create snail shell:\n{e}"
                if lang == "English"
                else f"貝殻の生成中にエラーが発生しました:\n{e}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass

    def Activated(self):
        lang = get_language()
        dlg = SnailShellDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()
        self.create_snail_shell(vals, lang=lang)


FreeCADGui.addCommand("Ring_MakeSnail", Tool_MakeSnail())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeChain.py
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


class ChainDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(ChainDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Necklace Chain Generator" if is_en else "ネックレスチェーン生成")
        self.resize(410, 340)

        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "アズキチェーン (交互90度・定番)",
            "喜平風チェーン (フラット傾斜・3D印刷向け)",
            "ロロチェーン (丸環交互)"
        ])

        self.combo_layout = QtWidgets.QComboBox()
        self.combo_layout.addItems([
            "直線配置 (Print-in-Place 3D印刷向け)",
            "U字アーチ配置 (ペンダント吊り下げ用)",
            "首回り閉ループ (ネックレス全体)"
        ])

        self.spin_wire_d = QtWidgets.QDoubleSpinBox()
        self.spin_wire_d.setRange(0.8, 6.0)
        self.spin_wire_d.setSingleStep(0.2)
        self.spin_wire_d.setValue(2.0)
        self.spin_wire_d.setSuffix(" mm")

        self.spin_link_l = QtWidgets.QDoubleSpinBox()
        self.spin_link_l.setRange(6.0, 40.0)
        self.spin_link_l.setSingleStep(0.5)
        self.spin_link_l.setValue(13.0)
        self.spin_link_l.setSuffix(" mm")

        self.spin_link_w = QtWidgets.QDoubleSpinBox()
        self.spin_link_w.setRange(4.0, 30.0)
        self.spin_link_w.setSingleStep(0.5)
        self.spin_link_w.setValue(7.5)
        self.spin_link_w.setSuffix(" mm")

        self.spin_count = QtWidgets.QSpinBox()
        self.spin_count.setRange(4, 80)
        self.spin_count.setSingleStep(2)
        self.spin_count.setValue(16)
        self.spin_count.setSuffix(" コマ" if not is_en else " links")

        layout.addRow("<b>チェーン種類:</b>", self.combo_style)
        layout.addRow("<b>配置形状:</b>", self.combo_layout)
        layout.addRow("<b>線径 (太さ):</b>", self.spin_wire_d)
        layout.addRow("<b>コマ外長 (長さ):</b>", self.spin_link_l)
        layout.addRow("<b>コマ外幅 (幅):</b>", self.spin_link_w)
        layout.addRow("<b>コマ数:</b>", self.spin_count)

        self.lbl_info = QtWidgets.QLabel("")
        self.lbl_info.setStyleSheet("color: #0b6623;")
        layout.addRow("", self.lbl_info)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.combo_style.currentIndexChanged.connect(self._sync_limits)
        self.combo_layout.currentIndexChanged.connect(self._sync_limits)
        self.spin_wire_d.valueChanged.connect(self._sync_limits)
        self.spin_link_l.valueChanged.connect(self._sync_limits)
        self.spin_link_w.valueChanged.connect(self._sync_limits)
        self.spin_count.valueChanged.connect(self._sync_limits)
        self._sync_limits()

    def _sync_limits(self, *args):
        lang = get_language()
        d = self.spin_wire_d.value()
        style = self.combo_style.currentIndex()

        # 隣コマ同士の癒着を防ぐ最小内寸ガード
        min_l = round(d * 4.6, 1)
        min_w = round(d * 3.4, 1)
        self.spin_link_l.setMinimum(min_l)
        self.spin_link_w.setMinimum(min_w)

        if style == 2:  # ロロは丸環なので幅=長さに合わせる
            self.spin_link_w.setEnabled(False)
            self.spin_link_w.blockSignals(True)
            self.spin_link_w.setValue(self.spin_link_l.value())
            self.spin_link_w.blockSignals(False)
        else:
            self.spin_link_w.setEnabled(True)

        inner_l = max(d * 2.4, self.spin_link_l.value() - 2.0 * d)
        pitch = 0.75 * inner_l + 0.5 * d
        # 首回りの輪は、コマが少ないと曲がりきれずにつながらない
        self.spin_count.setMinimum(
            min(80, _min_loop_count(self.spin_link_l.value(), pitch)) if self.combo_layout.currentIndex() == 2 else 4)
        approx_len = pitch * self.spin_count.value()
        if lang == "English":
            self.lbl_info.setText(f"Pitch: {pitch:.1f} mm / Approx. total length: {approx_len:.0f} mm")
        else:
            self.lbl_info.setText(f"コマ間隔: {pitch:.1f} mm / 概算全長: {approx_len:.0f} mm")

    def get_values(self):
        return {
            "style": self.combo_style.currentIndex(),
            "layout": self.combo_layout.currentIndex(),
            "wire_d": float(self.spin_wire_d.value()),
            "link_l": float(self.spin_link_l.value()),
            "link_w": float(self.spin_link_w.value()),
            "count": int(self.spin_count.value()),
        }


def _min_loop_count(link_l, pitch):
    """輪にしたとき、となりのコマどうしが離れない最小のコマ数（偶数）"""
    return int(math.ceil(math.pi * 2.2 * link_l / pitch)) * 2


class Tool_MakeChain:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "chain.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "ring.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "ネックレスチェーン生成",
            "ToolTip": "アズキ・喜平風・ロロチェーンを直線・アーチ・首回りループで生成します"
        }

    def _make_single_link(self, style, wire_d, link_l, link_w):
        """1コマ分のリンクソリッドをXY平面中心で生成"""
        d = max(0.8, wire_d)
        r_wire = d * 0.5
        rx = max(d * 1.4, (link_l - d) * 0.5)
        ry = max(d * 1.1, (link_w - d) * 0.5)

        if style == 2 or rx <= ry + 0.15:
            return Part.makeTorus(rx, r_wire)

        half_s = rx - ry
        p_tr = FreeCAD.Vector(half_s, ry, 0.0)
        p_tl = FreeCAD.Vector(-half_s, ry, 0.0)
        p_bl = FreeCAD.Vector(-half_s, -ry, 0.0)
        p_br = FreeCAD.Vector(half_s, -ry, 0.0)

        p_rm = FreeCAD.Vector(half_s + ry, 0.0, 0.0)
        p_lm = FreeCAD.Vector(-(half_s + ry), 0.0, 0.0)

        e_top = Part.makeLine(p_tl, p_tr)
        e_right = Part.Arc(p_tr, p_rm, p_br).toShape()
        e_bot = Part.makeLine(p_br, p_bl)
        e_left = Part.Arc(p_bl, p_lm, p_tl).toShape()
        spine = Part.Wire([e_top, e_right, e_bot, e_left])

        # 断面プロファイル（喜平風はわずかに扁平楕円にして高級感を出す）
        if style == 1:
            ell = Part.Ellipse(p_tl, r_wire * 1.10, r_wire * 0.72)
            # 楕円の法線を接線方向 (+X) に回転
            ell_shape = ell.toShape()
            ell_shape.rotate(p_tl, FreeCAD.Vector(0, 1, 0), 90.0)
            prof = Part.Wire([ell_shape])
        else:
            circ = Part.makeCircle(r_wire, p_tl, FreeCAD.Vector(1, 0, 0))
            prof = Part.Wire([circ])

        try:
            solid = spine.makePipeShell([prof], True, True)
            if solid and not solid.isNull() and solid.Solids:
                return solid
        except Exception:
            pass

        return Part.makeTorus((rx + ry) * 0.5, r_wire)

    def create_chain_shape(self, vals, progress_cb=None, lang="日本語"):
        style = vals["style"]
        layout = vals["layout"]
        d = max(0.8, vals["wire_d"])
        link_l = max(d * 4.6, vals["link_l"])
        link_w = link_l if style == 2 else max(d * 3.4, vals["link_w"])
        count = max(4, vals["count"])

        # 閉ループ配置時は交互回転が噛み合うよう偶数コマに揃える
        inner_l = link_l - 2.0 * d
        pitch = 0.75 * inner_l + 0.5 * d
        if layout == 2:
            count = max(count + count % 2, _min_loop_count(link_l, pitch))

        base_link = self._make_single_link(style, d, link_l, link_w)
        links = []

        # 配置パス上の各コマの (位置, 進行方向角度deg) を決定
        placements = []
        if layout == 0:  # 直線 (Print-in-Place 向き)
            x0 = -0.5 * (count - 1) * pitch
            for i in range(count):
                placements.append((FreeCAD.Vector(x0 + i * pitch, 0.0, 0.0), 0.0))

        elif layout == 1:  # U字アーチ配置
            total_arc = (count - 1) * pitch
            radius = max(link_l * 2.0, total_arc / math.pi)
            sweep = total_arc / radius  # コマが少ない時は半円まで広げず、コマの間隔を保つ
            for i in range(count):
                frac = i / float(max(1, count - 1))
                ang = -math.pi * 0.5 + (frac - 0.5) * sweep  # 左上 -> 下中央 -> 右上
                px = radius * math.cos(ang)
                py = radius * math.sin(ang) + radius
                tx = -math.sin(ang)
                ty = math.cos(ang)
                yaw_deg = math.degrees(math.atan2(ty, tx))
                placements.append((FreeCAD.Vector(px, py, 0.0), yaw_deg))

        else:  # 首回り閉ループ
            circ = count * pitch
            radius = max(link_l * 2.2, circ / (2.0 * math.pi))
            for i in range(count):
                ang = (2.0 * math.pi * i) / float(count)
                px = radius * math.cos(ang)
                py = radius * math.sin(ang)
                tx = -math.sin(ang)
                ty = math.cos(ang)
                yaw_deg = math.degrees(math.atan2(ty, tx))
                placements.append((FreeCAD.Vector(px, py, 0.0), yaw_deg))

        for i, (pos, yaw_deg) in enumerate(placements):
            if progress_cb and (i % max(1, count // 10) == 0):
                pct = 20 + int(65 * (i / float(count)))
                msg = (
                    f"Assembling chain links ({i + 1}/{count})..."
                    if lang == "English"
                    else f"チェーンコマを連結配置中 ({i + 1}/{count})..."
                )
                progress_cb(pct, msg)

            lk = base_link.copy()
            if style == 1:
                # 喜平風: 全コマを一定角度傾けて寝かせ、フラットかつ連続的に噛み合わせる
                roll_deg = 26.0 if (i % 2 == 0) else -26.0
                rot_roll = FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), roll_deg)
                z_lift = 0.0
            else:
                # アズキ・ロロ: 交互に90度ロール回転（Print-in-Place時は45度/-45度にすると接地しやすい）
                if layout == 0:
                    roll_deg = 45.0 if (i % 2 == 0) else -45.0
                else:
                    roll_deg = 0.0 if (i % 2 == 0) else 90.0
                rot_roll = FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), roll_deg)
                z_lift = 0.0

            rot_yaw = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), yaw_deg)
            total_rot = rot_yaw.multiply(rot_roll)
            lk.Placement = FreeCAD.Placement(
                FreeCAD.Vector(pos.x, pos.y, pos.z + z_lift), total_rot
            )
            links.append(lk)

        comp = Part.makeCompound(links)
        # 底面を Z=0 に揃えて3Dプリントしやすくする
        bb = comp.BoundBox
        comp.translate(FreeCAD.Vector(0.0, 0.0, -bb.ZMin))
        return comp

    def Activated(self):
        lang = get_language()
        dlg = ChainDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("JewelryDesign")
        doc.openTransaction("CreateNecklaceChain")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ネックレスチェーン生成", lang),
                    initial_text=translate_text("リンク形状を生成中...", lang)
                )

                shape = self.create_chain_shape(vals, progress_cb=bar.update, lang=lang)

                bar.update(90, translate_text("FreeCADへ登録中...", lang))
                names = ["Chain_Cable", "Chain_Curb", "Chain_Rolo"]
                obj = doc.addObject("Part::Feature", names[vals["style"]])
                obj.Shape = shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.94, 0.82, 0.42)
                    obj.ViewObject.DisplayMode = "Flat Lines"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeChain error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create chain:\n{str(e)}"
                if lang == "English"
                else f"チェーンの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeChain", Tool_MakeChain())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeRodStand.py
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
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _find_icon(*names):
    cur = os.path.dirname(os.path.abspath(__file__))
    for _ in range(5):
        icons_dir = os.path.join(cur, "icons")
        if os.path.isdir(icons_dir):
            for n in names:
                p = os.path.join(icons_dir, n)
                if os.path.isfile(p):
                    return p.replace("\\", "/")
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return ""


class RodStandDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(RodStandDialog, self).__init__(parent)
        self.setWindowTitle("ロッドスタンド（竿立て・ホルダー）の設計")
        self.resize(430, 340)
        layout = QtWidgets.QFormLayout(self)

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "据え置き自立ロッドスタンド (リール逃げ溝付き)",
            "壁掛け上下ペアホルダー (ビス穴固定式)",
            "バケツ・クーラー縁掛けシングルホルダー",
        ])

        self.spin_count = QtWidgets.QSpinBox()
        self.spin_count.setRange(1, 8)
        self.spin_count.setValue(3)
        self.spin_count.setSuffix(" 本")

        self.spin_id = QtWidgets.QDoubleSpinBox()
        self.spin_id.setRange(22.0, 52.0)
        self.spin_id.setValue(34.0)
        self.spin_id.setSuffix(" mm")

        self.spin_pitch = QtWidgets.QDoubleSpinBox()
        self.spin_pitch.setRange(44.0, 110.0)
        self.spin_pitch.setValue(60.0)
        self.spin_pitch.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(90.0, 260.0)
        self.spin_h.setValue(165.0)
        self.spin_h.setSuffix(" mm")

        self.spin_slit = QtWidgets.QDoubleSpinBox()
        self.spin_slit.setRange(0.0, 20.0)
        self.spin_slit.setValue(11.0)
        self.spin_slit.setSuffix(" mm")

        layout.addRow("スタンド形式:", self.combo_style)
        layout.addRow("収納本数:", self.spin_count)
        layout.addRow("ロッド筒内径:", self.spin_id)
        layout.addRow("竿同士のピッチ間隔:", self.spin_pitch)
        layout.addRow("筒・スタンド高さ:", self.spin_h)
        layout.addRow("リールフット逃げ溝幅:", self.spin_slit)

        self.combo_style.currentIndexChanged.connect(self._sync_ui)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _sync_ui(self, idx):
        self.spin_count.setEnabled(idx != 2)

    def get_values(self):
        return {
            "style": self.combo_style.currentIndex(),
            "count": int(self.spin_count.value()),
            "bore_d": float(self.spin_id.value()),
            "pitch": float(self.spin_pitch.value()),
            "H": float(self.spin_h.value()),
            "slit_w": float(self.spin_slit.value()),
        }


class Tool_MakeRodStand:
    def GetResources(self):
        return {
            "Pixmap": _find_icon("rod_stand.png", "rod_stand.jpg", "fish.png"),
            "MenuText": "ロッドスタンド（竿立て）作成",
            "ToolTip": "据え置き式・壁掛け式・バケツ掛け式のロッドスタンドを生成します",
        }

    def _make_slotted_tube(self, cx, cy, z0, h, r_in, wall, slit_w, with_bottom=True):
        r_out = r_in + wall
        outer = Part.makeCylinder(r_out, h, FreeCAD.Vector(cx, cy, z0))
        z_in = z0 + (wall * 1.4 if with_bottom else -1.0)
        inner = Part.makeCylinder(r_in, h + 4.0, FreeCAD.Vector(cx, cy, z_in))
        tube = outer.cut(inner)
        if with_bottom:
            drain = Part.makeCylinder(min(5.0, r_in * 0.35), wall * 3.0, FreeCAD.Vector(cx, cy, z0 - 1.0))
            tube = tube.cut(drain)
        if slit_w > 1.0:
            slit_h = h * 0.62
            slit_box = Part.makeBox(
                slit_w, r_out + 4.0, slit_h + 2.0,
                FreeCAD.Vector(cx - slit_w * 0.5, cy - r_out - 2.0, z0 + h - slit_h),
            )
            tube = tube.cut(slit_box)
        return tube

    def Activated(self):
        lang = get_language()
        dlg = RodStandDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        style = vals["style"]
        n = 1 if style == 2 else vals["count"]
        r_in = vals["bore_d"] * 0.5
        wall = 3.2
        r_out = r_in + wall
        pitch = max(vals["pitch"], r_out * 2.0 + 3.0)
        H = vals["H"]
        slit_w = vals["slit_w"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("RodStandDesign")
        doc.openTransaction("CreateRodStand")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ロッドスタンド（竿立て）作成", lang),
                    initial_text=translate_text("ホルダーチューブと支持フレームを生成中...", lang),
                )

                if style == 0:
                    total_w = (n - 1) * pitch + r_out * 2.0 + 24.0
                    base_d = max(115.0, r_out * 3.8)
                    base_t = 6.0
                    stand = Part.makeBox(total_w, base_d, base_t, FreeCAD.Vector(-total_w * 0.5, -base_d * 0.5, 0.0))

                    # 背面ビームとキャリーハンドル付き支柱
                    back_y = r_out + 4.0
                    back_wall_h = H + 26.0
                    back_plate = Part.makeBox(total_w, 6.0, back_wall_h, FreeCAD.Vector(-total_w * 0.5, back_y, 0.0))
                    if total_w >= 85.0:
                        hw_cut = min(70.0, total_w * 0.42)
                        handle_hole = Part.makeBox(hw_cut, 16.0, 14.0, FreeCAD.Vector(-hw_cut * 0.5, back_y - 5.0, back_wall_h - 22.0))
                        back_plate = back_plate.cut(handle_hole)
                    stand = stand.fuse(back_plate)

                    # 左右の三角ガセット補強脚
                    for sx in (-total_w * 0.5, total_w * 0.5 - 6.0):
                        pts_g = [
                            FreeCAD.Vector(0.0, back_y, base_t),
                            FreeCAD.Vector(0.0, -base_d * 0.46, base_t),
                            FreeCAD.Vector(0.0, back_y, H * 0.78),
                            FreeCAD.Vector(0.0, back_y, base_t),
                        ]
                        gus = Part.Face(Part.makePolygon(pts_g)).extrude(FreeCAD.Vector(6.0, 0.0, 0.0))
                        gus.translate(FreeCAD.Vector(sx, 0.0, 0.0))
                        stand = stand.fuse(gus)

                    x_first = -0.5 * (n - 1) * pitch
                    for i in range(n):
                        cx = x_first + i * pitch
                        tube = self._make_slotted_tube(cx, 0.0, 0.0, H, r_in, wall, slit_w, with_bottom=True)
                        web = Part.makeBox(10.0, back_y, H * 0.85, FreeCAD.Vector(cx - 5.0, 0.0, 0.0))
                        web = web.cut(Part.makeCylinder(r_in, H + 5.0, FreeCAD.Vector(cx, 0.0, wall * 1.4)))
                        # 台座と合わせると水抜き穴がふさがるので、最後に底まで通し直す
                        stand = stand.fuse(tube).fuse(web).cut(
                            Part.makeCylinder(min(5.0, r_in * 0.35), base_t + 6.0, FreeCAD.Vector(cx, 0.0, -1.0)))

                    obj = doc.addObject("Part::Feature", f"RodStand_{n}Rods")
                    obj.Shape = stand
                    if hasattr(obj, "ViewObject") and obj.ViewObject:
                        obj.ViewObject.ShapeColor = (0.24, 0.30, 0.38)
                        obj.ViewObject.DisplayMode = "Shaded"

                elif style == 1:
                    # 壁掛け上下ペアラック
                    total_w = (n - 1) * pitch + r_out * 2.0 + 36.0
                    back_y = r_out + 6.0
                    lower = Part.makeBox(total_w, 7.0, 38.0, FreeCAD.Vector(-total_w * 0.5, back_y, 0.0))
                    upper = Part.makeBox(total_w, 7.0, 26.0, FreeCAD.Vector(-total_w * 0.5, back_y, 0.0))

                    x_first = -0.5 * (n - 1) * pitch
                    for i in range(n):
                        cx = x_first + i * pitch
                        cup = self._make_slotted_tube(cx, 0.0, 0.0, 42.0, r_in, wall, slit_w, with_bottom=True)
                        w_low = Part.makeBox(12.0, back_y + 2.0, 36.0, FreeCAD.Vector(cx - 6.0, 0.0, 0.0))
                        w_low = w_low.cut(Part.makeCylinder(r_in, 50.0, FreeCAD.Vector(cx, 0.0, wall * 1.4)))
                        lower = lower.fuse(cup).fuse(w_low)

                        # 上部C字スナップクリップ
                        c_ring = Part.makeCylinder(r_out, 24.0, FreeCAD.Vector(cx, 0.0, 0.0))
                        w_up = Part.makeBox(12.0, back_y + 2.0, 24.0, FreeCAD.Vector(cx - 6.0, 0.0, 0.0))
                        c_open_w = r_in * 1.48
                        c_cut = Part.makeBox(c_open_w, r_out + 6.0, 30.0, FreeCAD.Vector(cx - c_open_w * 0.5, -r_out - 4.0, -3.0))
                        c_bore = Part.makeCylinder(r_in, 30.0, FreeCAD.Vector(cx, 0.0, -3.0))
                        upper = upper.fuse(c_ring).fuse(w_up).cut(c_bore).cut(c_cut)

                    # 両端のビス取付穴 (φ4.5mm)
                    for sx in (-total_w * 0.5 + 10.0, total_w * 0.5 - 10.0):
                        lower = lower.cut(Part.makeCylinder(2.25, 20.0, FreeCAD.Vector(sx, back_y - 5.0, 19.0), FreeCAD.Vector(0.0, 1.0, 0.0)))
                        upper = upper.cut(Part.makeCylinder(2.25, 20.0, FreeCAD.Vector(sx, back_y - 5.0, 13.0), FreeCAD.Vector(0.0, 1.0, 0.0)))

                    upper.translate(FreeCAD.Vector(0.0, -(r_out * 2.5 + 24.0), 0.0))
                    o1 = doc.addObject("Part::Feature", "WallRodRack_Lower")
                    o1.Shape = lower
                    o2 = doc.addObject("Part::Feature", "WallRodRack_UpperClip")
                    o2.Shape = upper
                    for o in (o1, o2):
                        if hasattr(o, "ViewObject") and o.ViewObject:
                            o.ViewObject.ShapeColor = (0.25, 0.46, 0.66)
                            o.ViewObject.DisplayMode = "Shaded"

                else:
                    # バケツ・クーラー縁掛けシングルホルダー
                    tube = self._make_slotted_tube(0.0, 0.0, 0.0, H, r_in, wall, slit_w, with_bottom=True)
                    hook_gap = 12.0
                    hook_t = 5.0
                    hook_w = min(32.0, r_out * 1.5)
                    y0 = r_out - 2.0
                    h_top_z = H * 0.85
                    hook_block = Part.makeBox(
                        hook_w, hook_gap + hook_t * 2.0 + 4.0, 56.0,
                        FreeCAD.Vector(-hook_w * 0.5, y0, h_top_z - 56.0),
                    )
                    hook_slot = Part.makeBox(
                        hook_w + 4.0, hook_gap, 50.0,
                        FreeCAD.Vector(-hook_w * 0.5 - 2.0, y0 + hook_t + 4.0, h_top_z - 58.0),
                    )
                    bore_clear = Part.makeCylinder(r_in, H + 4.0, FreeCAD.Vector(0.0, 0.0, wall * 1.4))
                    holder = tube.fuse(hook_block.cut(hook_slot)).cut(bore_clear)

                    obj = doc.addObject("Part::Feature", "Bucket_RodHolder")
                    obj.Shape = holder
                    if hasattr(obj, "ViewObject") and obj.ViewObject:
                        obj.ViewObject.ShapeColor = (0.20, 0.58, 0.52)
                        obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "ロッドスタンド（竿立て）")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeRodStand error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ロッドスタンド生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeRodStand", Tool_MakeRodStand())
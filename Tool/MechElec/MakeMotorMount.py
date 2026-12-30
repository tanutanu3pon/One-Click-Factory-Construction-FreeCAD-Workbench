# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeMotorMount.py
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


# (label, faceplate_w, pilot_d, bolt_pitch, bolt_d, shaft_d)
_MOTOR_PRESETS = [
    ("NEMA 17 (42mm / ピッチ31.0 / M3)", 42.0, 22.0, 31.0, 3.2, 5.0),
    ("NEMA 23 (57mm / ピッチ47.1 / M5)", 57.0, 38.1, 47.1, 5.2, 6.35),
    ("DC 37GB モーター (37mm / ピッチ25.0 / M3)", 37.0, 12.0, 25.0, 3.2, 6.0),
    ("カスタム寸法", None, None, None, None, None),
]

# (label, outer_d, width_b, bore_d)
_BEARING_SEATS = [
    ("608 (外径22 / 幅7 / 内径8 mm)", 22.0, 7.0, 8.0),
    ("6000 (外径26 / 幅8 / 内径10 mm)", 26.0, 8.0, 10.0),
    ("6200 (外径30 / 幅9 / 内径10 mm)", 30.0, 9.0, 10.0),
    ("6204 (外径47 / 幅14 / 内径20 mm)", 47.0, 14.0, 20.0),
]


class MotorMountDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(MotorMountDialog, self).__init__(parent)
        is_en = (get_language() == "English")
        self.setWindowTitle(
            "Universal Motor & Bearing Bracket Generator"
            if is_en
            else "モーター・ベアリングブラケット作成"
        )
        self.resize(440, 420)

        layout = QtWidgets.QFormLayout(self)

        self.combo_preset = QtWidgets.QComboBox()
        for item in _MOTOR_PRESETS:
            self.combo_preset.addItem(item[0])

        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            "L字ブラケット (モーター取付＋底面長穴調整)",
            "ベアリング枕座 (608/6000系 軸受保持)",
            "モーター＋ベアリング一体マウント"
        ])

        self.spin_plate_w = QtWidgets.QDoubleSpinBox()
        self.spin_plate_w.setRange(28.0, 140.0)
        self.spin_plate_w.setValue(46.0)
        self.spin_plate_w.setSuffix(" mm")

        self.spin_height = QtWidgets.QDoubleSpinBox()
        self.spin_height.setRange(24.0, 160.0)
        self.spin_height.setValue(52.0)
        self.spin_height.setSuffix(" mm")

        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(3.0, 18.0)
        self.spin_thick.setSingleStep(0.5)
        self.spin_thick.setValue(6.0)
        self.spin_thick.setSuffix(" mm")

        self.spin_pilot_d = QtWidgets.QDoubleSpinBox()
        self.spin_pilot_d.setRange(8.0, 80.0)
        self.spin_pilot_d.setValue(22.0)
        self.spin_pilot_d.setSuffix(" mm")

        self.spin_pitch = QtWidgets.QDoubleSpinBox()
        self.spin_pitch.setRange(14.0, 95.0)
        self.spin_pitch.setValue(31.0)
        self.spin_pitch.setSuffix(" mm")

        self.spin_bolt_d = QtWidgets.QDoubleSpinBox()
        self.spin_bolt_d.setRange(2.2, 10.0)
        self.spin_bolt_d.setValue(3.2)
        self.spin_bolt_d.setSuffix(" mm")

        self.combo_bearing = QtWidgets.QComboBox()
        for b_item in _BEARING_SEATS:
            self.combo_bearing.addItem(b_item[0])

        self.chk_gusset = QtWidgets.QCheckBox(
            "Add side triangular reinforcement gussets"
            if is_en
            else "左右に三角補強リブ（ガセット）を付ける"
        )
        self.chk_gusset.setChecked(True)

        self.chk_slots = QtWidgets.QCheckBox(
            "Use elongated adjustment slots on base"
            if is_en
            else "底面取付穴を位置調整しやすい長穴にする"
        )
        self.chk_slots.setChecked(True)

        layout.addRow("<b>モーター規格プリセット:</b>", self.combo_preset)
        layout.addRow("<b>ブラケット形状:</b>", self.combo_style)
        layout.addRow("<b>ブラケット幅 (X):</b>", self.spin_plate_w)
        layout.addRow("<b>立壁高さ (Z):</b>", self.spin_height)
        layout.addRow("<b>板厚 (t):</b>", self.spin_thick)
        layout.addRow("<b>センター逃げ穴径:</b>", self.spin_pilot_d)
        layout.addRow("<b>取付穴ピッチ:</b>", self.spin_pitch)
        layout.addRow("<b>取付ボルト穴径:</b>", self.spin_bolt_d)
        layout.addRow("<b>ベアリング座 (608等):</b>", self.combo_bearing)
        layout.addRow("", self.chk_gusset)
        layout.addRow("", self.chk_slots)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.combo_preset.currentIndexChanged.connect(self._on_preset_changed)
        self.combo_style.currentIndexChanged.connect(self._sync_ui)
        self._sync_ui()

    def _on_preset_changed(self, idx):
        _, fw, pilot, pitch, bolt_d, _ = _MOTOR_PRESETS[idx]
        if fw is None:
            return
        self.spin_plate_w.setValue(max(36.0, fw + 6.0))
        self.spin_height.setValue(max(44.0, fw + 10.0))
        self.spin_pilot_d.setValue(pilot)
        self.spin_pitch.setValue(pitch)
        self.spin_bolt_d.setValue(bolt_d)

    def _sync_ui(self, *args):
        style = self.combo_style.currentIndex()
        is_motor_side = style in (0, 2)
        has_bearing = style in (1, 2)
        self.spin_pilot_d.setEnabled(is_motor_side)
        self.spin_pitch.setEnabled(is_motor_side)
        self.combo_bearing.setEnabled(has_bearing)

    def get_values(self):
        b_idx = self.combo_bearing.currentIndex()
        _, b_od, b_width, b_id = _BEARING_SEATS[b_idx]
        return {
            "style": int(self.combo_style.currentIndex()),
            "plate_w": float(self.spin_plate_w.value()),
            "height": float(self.spin_height.value()),
            "thick": float(self.spin_thick.value()),
            "pilot_d": float(self.spin_pilot_d.value()),
            "pitch": float(self.spin_pitch.value()),
            "bolt_d": float(self.spin_bolt_d.value()),
            "bearing_od": float(b_od),
            "bearing_w": float(b_width),
            "bearing_id": float(b_id),
            "with_gusset": bool(self.chk_gusset.isChecked()),
            "with_slots": bool(self.chk_slots.isChecked()),
        }


class Tool_MakeMotorMount:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "motormount.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "gear.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "モーター・ベアリングブラケット作成",
            "ToolTip": "NEMA/DCモーターや608系ベアリングに対応するL字ブラケット・枕座を生成します",
        }

    def _normalize_positive_solid(self, shape):
        if shape is None or shape.isNull():
            return shape
        try:
            solids = list(getattr(shape, "Solids", []))
            if solids:
                fixed = []
                for s in solids:
                    sc = s.copy()
                    if sc.Volume < 0.0:
                        sc.reverse()
                    fixed.append(sc)
                shape = fixed[0] if len(fixed) == 1 else Part.makeCompound(fixed)
            elif shape.Volume < 0.0:
                shape.reverse()
        except Exception:
            pass
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                shape = cleaned
        except Exception:
            pass
        return shape

    def _make_slot_cutter_x(self, cx, y_center, z0, h, hole_d, slot_len, with_slot):
        """底面ベース用の丸穴またはX方向長穴カッターを生成"""
        r = hole_d * 0.5
        if not with_slot or slot_len <= hole_d + 0.5:
            return Part.makeCylinder(r, h, FreeCAD.Vector(cx, y_center, z0))
        half_span = max(0.2, (slot_len - hole_d) * 0.5)
        c1 = Part.makeCylinder(r, h, FreeCAD.Vector(cx - half_span, y_center, z0))
        c2 = Part.makeCylinder(r, h, FreeCAD.Vector(cx + half_span, y_center, z0))
        box = Part.makeBox(
            half_span * 2.0, hole_d, h,
            FreeCAD.Vector(cx - half_span, y_center - r, z0)
        )
        return c1.fuse(c2).fuse(box)

    def _make_gussets(self, plate_w, t, base_len, wall_h):
        """立壁背面と底面ベースを繋ぐ左右の三角補強リブ"""
        gus_t = max(2.4, min(t * 0.75, plate_w * 0.12))
        run_y = max(12.0, min(base_len - t - 4.0, wall_h * 0.72))
        rise_z = max(14.0, min(wall_h - t - 4.0, wall_h * 0.78))

        p0 = FreeCAD.Vector(0.0, t, t)
        p1 = FreeCAD.Vector(0.0, t + run_y, t)
        p2 = FreeCAD.Vector(0.0, t, t + rise_z)
        wire = Part.makePolygon([p0, p1, p2, p0])
        face = Part.Face(wire)

        gus_l = face.extrude(FreeCAD.Vector(gus_t, 0.0, 0.0))
        gus_l.translate(FreeCAD.Vector(-plate_w * 0.5 + 0.4, 0.0, 0.0))

        gus_r = face.extrude(FreeCAD.Vector(gus_t, 0.0, 0.0))
        gus_r.translate(FreeCAD.Vector(plate_w * 0.5 - gus_t - 0.4, 0.0, 0.0))
        return [gus_l, gus_r]

    def _build_l_bracket_base(self, plate_w, height, t, base_len):
        """L字ベースプレート（Y=0..t が立壁、Y=0..base_len が底面フランジ）"""
        vert_wall = Part.makeBox(plate_w, t, height, FreeCAD.Vector(-plate_w * 0.5, 0.0, 0.0))
        base_plate = Part.makeBox(plate_w, base_len, t, FreeCAD.Vector(-plate_w * 0.5, 0.0, 0.0))
        body = vert_wall.fuse(base_plate)
        return self._normalize_positive_solid(body)

    def _build_motor_holes(self, vals, z_center, pilot_depth=None):
        """モーターのパイロット穴と4隅ボルト穴カッター"""
        cutters = []
        r_pilot = vals["pilot_d"] * 0.5
        # pilot_depth があれば、モーター側（y=0）からその深さまでで止める
        far = vals["thick"] + 4.0 if pilot_depth is None else pilot_depth
        cutters.append(
            Part.makeCylinder(
                r_pilot, far + 4.0,
                FreeCAD.Vector(0.0, far, z_center),
                FreeCAD.Vector(0.0, -1.0, 0.0)
            )
        )
        half_p = min(vals["pitch"] * 0.5, vals["plate_w"] * 0.44)
        r_bolt = vals["bolt_d"] * 0.5
        for sx in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                bx = sx * half_p
                bz = z_center + sz * half_p
                if vals["thick"] + 1.0 < bz < vals["height"] - 1.0:
                    cutters.append(
                        Part.makeCylinder(
                            r_bolt, vals["thick"] + 8.0,
                            FreeCAD.Vector(bx, vals["thick"] + 4.0, bz),
                            FreeCAD.Vector(0.0, -1.0, 0.0)
                        )
                    )
        return cutters

    def _build_bearing_boss_and_cutters(self, vals, z_center):
        """ベアリング外径を保持するボスリング＋内径貫通穴"""
        od = vals["bearing_od"]
        bw = vals["bearing_w"]
        bore_d = vals["bearing_id"]
        t = vals["thick"]

        boss_r_out = od * 0.5 + max(3.0, t * 0.65)
        boss_len = max(bw + 2.0, t + 4.0)
        y_boss = t - 1.0

        boss = Part.makeCylinder(
            boss_r_out, boss_len,
            FreeCAD.Vector(0.0, y_boss, z_center),
            FreeCAD.Vector(0.0, 1.0, 0.0)
        )
        seat_cut = Part.makeCylinder(
            od * 0.5 + 0.08, bw + 0.4,
            FreeCAD.Vector(0.0, y_boss + boss_len - bw, z_center),
            FreeCAD.Vector(0.0, 1.0, 0.0)
        )
        through_cut = Part.makeCylinder(
            bore_d * 0.5 + 0.5, boss_len + 12.0,
            FreeCAD.Vector(0.0, -6.0, z_center),
            FreeCAD.Vector(0.0, 1.0, 0.0)
        )
        return boss, [seat_cut, through_cut]

    def Activated(self):
        lang = get_language()
        dlg = MotorMountDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        style = vals["style"]
        plate_w = vals["plate_w"]
        height = vals["height"]
        t = vals["thick"]
        base_len = max(32.0, plate_w * 0.85)
        z_center = max(t + vals["pilot_d"] * 0.5 + 4.0, height * 0.56)

        # 取付穴を黙って動かしたり省いたりせず、入らないときは知らせる
        if style in (0, 2):
            half, edge = vals["pitch"] * 0.5, vals["bolt_d"] * 0.5 + 1.0
            need_w = (half + edge) * 2.0
            need_h = z_center + max(half + edge, vals["pilot_d"] * 0.5 + 2.0)
            is_en = lang == "English"
            text = ""
            if need_w > plate_w:
                text = (f"The bolt holes do not fit. Make the bracket at least {math.ceil(need_w)} mm wide." if is_en
                        else f"取付穴が入りません。ブラケット幅を {math.ceil(need_w)} mm 以上にしてください。")
            elif need_h > height:
                text = (f"The motor holes do not fit. Make the wall higher (about {math.ceil(need_h) + 4} mm or more)." if is_en
                        else f"モーターの穴が入りません。立壁を高くしてください（{math.ceil(need_h) + 4} mm 以上が目安）。")
            elif z_center - half - edge < t:
                text = ("The lower bolt holes hit the base. Make the wall higher." if is_en
                        else "下の取付穴が底板にかかります。立壁を高くしてください。")
            if text:
                QtWidgets.QMessageBox.warning(None, translate_text("寸法エラー", lang), text)
                return

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("MechanicalDesign")
        doc.openTransaction("CreateMotorMount")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("モーター・ベアリングブラケット作成", lang),
                    initial_text=translate_text("ベースブラケットを生成中...", lang),
                )

                body = self._build_l_bracket_base(plate_w, height, t, base_len)
                add_parts = []
                cutters = []

                if vals["with_gusset"]:
                    add_parts.extend(self._make_gussets(plate_w, t, base_len, height))

                if style in (0, 2):
                    # 一体型は、奥の軸受の座を削らないように、逃げ穴をモーターの凸部の深さまでにする
                    cutters.extend(self._build_motor_holes(vals, z_center, min(2.5, t - 1.0) if style == 2 else None))

                if style in (1, 2):
                    z_b = z_center          # 一体型では、モーターの軸を軸受で支えるので同じ高さにする
                    boss, b_cuts = self._build_bearing_boss_and_cutters(vals, z_b)
                    add_parts.append(boss)
                    cutters.extend(b_cuts)

                # 底面ベース固定用の長穴/丸穴（左右2箇所）
                slot_hole_d = max(4.2, vals["bolt_d"] + 1.0)
                slot_len = min(base_len - t - 6.0, slot_hole_d * 2.2)
                y_slot = t + (base_len - t) * 0.62
                for sx in (-1.0, 1.0):
                    cutters.append(
                        self._make_slot_cutter_x(
                            sx * (plate_w * 0.33), y_slot, -2.0, t + 4.0,
                            slot_hole_d, slot_len, vals["with_slots"]
                        )
                    )

                bar.update(55, translate_text("補強リブと取付穴を加工中...", lang))
                if add_parts:
                    try:
                        fused = body.multiFuse(add_parts, 1e-3)
                        if fused and not fused.isNull() and fused.Solids:
                            body = fused
                    except Exception:
                        body = Part.makeCompound([body] + add_parts)

                if cutters:
                    try:
                        cut_res = body.cut(Part.makeCompound(cutters))
                        if cut_res and not cut_res.isNull() and cut_res.Solids:
                            body = cut_res
                    except Exception:
                        for c in cutters:
                            try:
                                nxt = body.cut(c)
                                if nxt and not nxt.isNull() and nxt.Solids:
                                    body = nxt
                            except Exception:
                                pass

                body = self._normalize_positive_solid(body)

                bar.update(90, translate_text("FreeCADへ登録中...", lang))
                names = ["MotorMount_L_Bracket", "Bearing_PillowBlock", "MotorBearing_Mount"]
                obj = doc.addObject("Part::Feature", names[style])
                obj.Shape = body
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.36, 0.44, 0.54)
                    obj.ViewObject.DisplayMode = "Shaded"
                    try:
                        obj.ViewObject.Deviation = 0.12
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
            FreeCAD.Console.PrintError(f"MakeMotorMount error: {str(e)}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"Failed to create motor mount:\n{str(e)}"
                if lang == "English"
                else f"ブラケットの生成中にエラーが発生しました:\n{str(e)}",
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeMotorMount", Tool_MakeMotorMount())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakePlanter.py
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


class PlanterDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(PlanterDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle(
            "Designer Planter & Saucer Generator" if is_en else "水受け皿付きデザイン植木鉢作成"
        )
        self.resize(410, 350)

        layout = QtWidgets.QFormLayout(self)

        self.combo_pattern = QtWidgets.QComboBox()
        self.combo_pattern.addItems([
            "モダン縦リブ (フルーティング彫刻)",
            "ダイヤ多面体 (ジオメトリック・カット)",
            "ツイスト螺旋リブ (スパイラル曲面)"
        ])

        self.spin_top_d = QtWidgets.QDoubleSpinBox()
        self.spin_top_d.setRange(55.0, 220.0)
        self.spin_top_d.setSingleStep(5.0)
        self.spin_top_d.setValue(108.0)
        self.spin_top_d.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(50.0, 200.0)
        self.spin_h.setSingleStep(5.0)
        self.spin_h.setValue(96.0)
        self.spin_h.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(2.4, 7.0)
        self.spin_wall.setSingleStep(0.2)
        self.spin_wall.setValue(3.8)
        self.spin_wall.setSuffix(" mm")

        self.spin_ribs = QtWidgets.QSpinBox()
        self.spin_ribs.setRange(8, 36)
        self.spin_ribs.setValue(24)
        self.spin_ribs.setSuffix(" 分割" if not is_en else " ribs")

        self.spin_holes = QtWidgets.QSpinBox()
        self.spin_holes.setRange(1, 5)
        self.spin_holes.setValue(5)
        self.spin_holes.setSuffix(" 穴" if not is_en else " holes")

        self.chk_saucer = QtWidgets.QCheckBox(
            "Also generate matching detachable water saucer"
            if is_en
            else "ピッタリ合う着脱式水受け皿（別パーツ）も生成する"
        )
        self.chk_saucer.setChecked(True)

        layout.addRow("<b>外装デザイン模様:</b>", self.combo_pattern)
        layout.addRow("<b>上部外径:</b>", self.spin_top_d)
        layout.addRow("<b>鉢の高さ:</b>", self.spin_h)
        layout.addRow("<b>壁の厚み:</b>", self.spin_wall)
        layout.addRow("<b>模様の分割数 (リブ/面数):</b>", self.spin_ribs)
        layout.addRow("<b>底面の水抜き穴数:</b>", self.spin_holes)
        layout.addRow("", self.chk_saucer)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.combo_pattern.currentIndexChanged.connect(self._on_pat_changed)

    def _on_pat_changed(self, *args):
        idx = self.combo_pattern.currentIndex()
        if idx == 1:  # ダイヤ多面体は8?16角くらいが最も美しい
            self.spin_ribs.setValue(12)
        else:
            self.spin_ribs.setValue(24)

    def get_values(self):
        return {
            "pattern": self.combo_pattern.currentIndex(),
            "top_d": float(self.spin_top_d.value()),
            "height": float(self.spin_h.value()),
            "wall": float(self.spin_wall.value()),
            "ribs": int(self.spin_ribs.value()),
            "holes": int(self.spin_holes.value()),
            "with_saucer": self.chk_saucer.isChecked(),
        }


class Tool_MakePlanter:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "planter.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "vase.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "水受け皿付きデザイン植木鉢作成",
            "ToolTip": "縦リブ・ダイヤ多面体・ツイスト模様の植木鉢と専用着脱式水受け皿を生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _make_fluted_wire(self, radius, z_val, ribs, amp, phase_rad=0.0):
        """滑らかな波型フルーティング閉ワイヤーを生成"""
        n_pts = max(36, ribs * 4)
        pts = []
        for i in range(n_pts):
            ang = (2.0 * math.pi * i) / float(n_pts)
            r = radius + amp * math.cos(ribs * (ang - phase_rad))
            pts.append(FreeCAD.Vector(r * math.cos(ang), r * math.sin(ang), z_val))
        bs = Part.BSplineCurve()
        bs.interpolate(pts, PeriodicFlag=True)
        return Part.Wire([bs.toShape()])

    def _make_polygon_wire(self, radius, z_val, sides, phase_rad=0.0):
        pts = []
        for i in range(sides):
            ang = phase_rad + (2.0 * math.pi * i) / float(sides)
            pts.append(FreeCAD.Vector(radius * math.cos(ang), radius * math.sin(ang), z_val))
        pts.append(pts[0])
        return Part.makePolygon(pts)

    def _create_pot_outer(self, pattern, r_bot, r_top, h, ribs, wall):
        amp = max(1.2, min(3.2, wall * 0.65))

        if pattern == 0:  # モダン縦リブ (上下フチを少し残して中央に縦溝が走る洗練造形)
            w0 = self._make_fluted_wire(r_bot, 0.0, ribs, 0.0)
            w1 = self._make_fluted_wire(r_bot + (r_top - r_bot) * 0.08, h * 0.08, ribs, amp)
            w2 = self._make_fluted_wire(r_bot + (r_top - r_bot) * 0.88, h * 0.88, ribs, amp)
            w3 = self._make_fluted_wire(r_top, h * 0.94, ribs, 0.0)
            w4 = self._make_fluted_wire(r_top + 1.2, h, ribs, 0.0)
            return Part.makeLoft([w0, w1, w2, w3, w4], True, False)

        if pattern == 1:  # ダイヤ多面体 (高さを4段に分け位相を半ピッチずつ互い違いにルールドロフト)
            sides = max(8, min(18, ribs))
            n_tiers = 4
            wires = []
            for i in range(n_tiers + 1):
                frac = i / float(n_tiers)
                zi = h * frac
                # 中腹をわずかに膨らませて立体感を演出
                ri = r_bot + (r_top - r_bot) * frac + (r_top * 0.05) * math.sin(math.pi * frac)
                phase = (math.pi / float(sides)) * (i % 2)
                wires.append(self._make_polygon_wire(ri, zi, sides, phase))
            return Part.makeLoft(wires, True, True)

        # pattern == 2: ツイスト螺旋リブ
        n_sec = 9
        twist_total = math.radians(52.0)
        wires = []
        for i in range(n_sec + 1):
            frac = i / float(n_sec)
            zi = h * frac
            ri = r_bot + (r_top - r_bot) * frac + (r_top * 0.04) * math.sin(math.pi * frac)
            local_amp = amp * (0.35 + 0.65 * math.sin(math.pi * frac))
            phase = twist_total * frac
            wires.append(self._make_fluted_wire(ri, zi, ribs, local_amp, phase))
        return Part.makeLoft(wires, True, False)

    def _create_saucer(self, r_bot, wall):
        """鉢底にピッタリ噛み合う専用水受け皿（中央に鉢を浮かせる水切りリブ付き）"""
        r_in_bot = r_bot + 3.2
        r_in_top = r_in_bot + 7.5
        saucer_h = max(14.0, wall * 4.2)
        saucer_t = max(2.6, wall * 0.85)

        pts = [
            FreeCAD.Vector(0.0, 0.0, 0.0),
            FreeCAD.Vector(r_in_bot + saucer_t, 0.0, 0.0),
            FreeCAD.Vector(r_in_top + saucer_t, 0.0, saucer_h),
            FreeCAD.Vector(r_in_top, 0.0, saucer_h),
            FreeCAD.Vector(r_in_bot, 0.0, saucer_t),
            FreeCAD.Vector(0.0, 0.0, saucer_t),
            FreeCAD.Vector(0.0, 0.0, 0.0),
        ]
        saucer = Part.Face(Part.makePolygon(pts)).revolve(
            FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360.0
        )

        # 鉢の底をわずかに浮かせて通気と排水を促す放射状スタンドリブ (6本)
        rib_h = 2.6
        rib_w = 2.4
        rib_len = max(8.0, r_bot * 0.68)
        ribs = []
        for i in range(6):
            ang = 60.0 * i
            rb = Part.makeBox(
                rib_len, rib_w, rib_h + 0.6,
                FreeCAD.Vector(r_bot * 0.18, -rib_w * 0.5, saucer_t - 0.5)
            )
            rb.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), ang)
            ribs.append(rb)
        try:
            fused = saucer.multiFuse(ribs, 1e-3)
            if fused and not fused.isNull() and fused.Solids:
                saucer = self._safe_remove_splitter(fused)
        except Exception:
            pass
        return saucer, saucer_t + rib_h

    def Activated(self):
        lang = get_language()
        dlg = PlanterDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        r_top = vals["top_d"] * 0.5
        r_bot = r_top * 0.74
        h = vals["height"]
        wall = vals["wall"]
        pattern = vals["pattern"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("FashionDesign")
        doc.openTransaction("CreateDesignerPlanter")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("水受け皿付きデザイン植木鉢作成", lang),
                    initial_text=translate_text("デザイン外殻をロフト生成中...", lang)
                )

                outer_pot = self._create_pot_outer(pattern, r_bot, r_top, h, vals["ribs"], wall)

                bar.update(45, translate_text("内部の土入れ空間と底面水抜き穴を加工中...", lang))
                # 外装の溝深さを考慮して肉厚貫通しない安全な内径を設定
                # 多面体は面の中央が角より内側へ来るので、そのぶんも引く
                sides = max(8, min(18, vals["ribs"]))
                safe_in_off = wall + (2.4 if pattern in (0, 2) else r_top * (1.0 - math.cos(math.pi / sides)))
                r_in_bot = max(10.0, r_bot - safe_in_off)
                r_in_top = max(r_in_bot + 4.0, r_top - safe_in_off)
                inner_cav = Part.makeCone(
                    r_in_bot, r_in_top, h - wall + 4.0, FreeCAD.Vector(0.0, 0.0, wall)
                )
                pot = outer_pot.cut(inner_cav)

                # 水抜き穴（中央1穴 + 周囲穴）
                n_holes = vals["holes"]
                hole_r = max(3.5, min(7.0, r_in_bot * 0.22))
                hole_cutters = [Part.makeCylinder(hole_r, wall + 8.0, FreeCAD.Vector(0.0, 0.0, -4.0))]
                if n_holes > 1:
                    sub_n = n_holes - 1
                    sub_r = max(2.6, hole_r * 0.68)
                    ring_r = r_in_bot * 0.54
                    for i in range(sub_n):
                        ang = (2.0 * math.pi * i) / float(sub_n)
                        hole_cutters.append(
                            Part.makeCylinder(
                                sub_r, wall + 8.0,
                                FreeCAD.Vector(ring_r * math.cos(ang), ring_r * math.sin(ang), -4.0)
                            )
                        )
                pot = pot.cut(Part.makeCompound(hole_cutters))
                pot = self._safe_remove_splitter(pot)

                saucer_shape = None
                z_pot_lift = 0.0
                if vals["with_saucer"]:
                    bar.update(75, translate_text("専用着脱式水受け皿を生成中...", lang))
                    saucer_shape, z_pot_lift = self._create_saucer(r_bot, wall)
                    pot.translate(FreeCAD.Vector(0.0, 0.0, z_pot_lift + 0.1))

                bar.update(92, translate_text("FreeCADへ登録中...", lang))
                obj_pot = doc.addObject("Part::Feature", "Design_Planter_Pot")
                obj_pot.Shape = pot
                if hasattr(obj_pot, "ViewObject") and obj_pot.ViewObject is not None:
                    obj_pot.ViewObject.ShapeColor = (0.78, 0.42, 0.28)  # テラコッタ
                    obj_pot.ViewObject.DisplayMode = "Shaded"
                    try:
                        obj_pot.ViewObject.Deviation = 0.15
                    except Exception:
                        pass

                if saucer_shape is not None:
                    obj_s = doc.addObject("Part::Feature", "Design_Planter_Saucer")
                    obj_s.Shape = saucer_shape
                    if hasattr(obj_s, "ViewObject") and obj_s.ViewObject is not None:
                        obj_s.ViewObject.ShapeColor = (0.86, 0.56, 0.40)
                        obj_s.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "水受け皿付きデザイン植木鉢")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakePlanter error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create planter:\n{str(e)}"
                if lang == "English"
                else f"植木鉢の生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakePlanter", Tool_MakePlanter())
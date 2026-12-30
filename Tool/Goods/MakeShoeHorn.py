# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeShoeHorn.py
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


class ShoeHornDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(ShoeHornDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Shoehorn Generator" if is_en else "靴べら（シューホーン）作成")
        self.resize(400, 320)

        layout = QtWidgets.QFormLayout(self)

        self.spin_len = QtWidgets.QDoubleSpinBox()
        self.spin_len.setRange(110.0, 480.0)
        self.spin_len.setSingleStep(10.0)
        self.spin_len.setValue(210.0)
        self.spin_len.setSuffix(" mm")

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(30.0, 60.0)
        self.spin_w.setSingleStep(2.0)
        self.spin_w.setValue(44.0)
        self.spin_w.setSuffix(" mm")

        self.spin_t = QtWidgets.QDoubleSpinBox()
        self.spin_t.setRange(2.2, 6.5)
        self.spin_t.setSingleStep(0.2)
        self.spin_t.setValue(3.4)
        self.spin_t.setSuffix(" mm")

        self.spin_cup = QtWidgets.QDoubleSpinBox()
        self.spin_cup.setRange(3.0, 16.0)
        self.spin_cup.setSingleStep(0.5)
        self.spin_cup.setValue(9.5)
        self.spin_cup.setSuffix(" mm")

        self.chk_rib = QtWidgets.QCheckBox(
            "Add dorsal reinforcement spine rib" if is_en else "背面に強度アップ用の補強リブを付ける"
        )
        self.chk_rib.setChecked(True)

        self.chk_hole = QtWidgets.QCheckBox(
            "Add hanging hole at handle top" if is_en else "持ち手先端に吊り下げ穴を開ける"
        )
        self.chk_hole.setChecked(True)

        layout.addRow("<b>全長 (携帯用140〜ロング450):</b>", self.spin_len)
        layout.addRow("<b>かかと部の最大幅:</b>", self.spin_w)
        layout.addRow("<b>基準肉厚:</b>", self.spin_t)
        layout.addRow("<b>かかとフィット湾曲深さ:</b>", self.spin_cup)
        layout.addRow("", self.chk_rib)
        layout.addRow("", self.chk_hole)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "length": float(self.spin_len.value()),
            "width": float(self.spin_w.value()),
            "thick": float(self.spin_t.value()),
            "cup": float(self.spin_cup.value()),
            "with_rib": self.chk_rib.isChecked(),
            "with_hole": self.chk_hole.isChecked(),
        }


class Tool_MakeShoeHorn:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "shoehorn.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "button.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "靴べら（シューホーン）作成",
            "ToolTip": "かかとに沿う滑らかな3D曲面と背面補強リブ・吊り下げ穴を備えた靴べらを生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _safe_loft(self, wires, prefer_smooth=True):
        """滑らかロフトを優先し、失敗時はルールドロフトへ自動フォールバック"""
        modes = (False, True) if prefer_smooth else (True, False)
        last_err = None
        for ruled in modes:
            try:
                res = Part.makeLoft(wires, True, ruled)
                if res and not res.isNull() and res.Solids:
                    return res
            except Exception as e:
                last_err = e
        if last_err:
            raise last_err
        raise RuntimeError("Failed to create loft solid.")

    def _cup_at(self, f, max_cup):
        """長さ正規化座標 f (0=かかと端 -> 1=持ち手端) に対するかかと湾曲深さ"""
        fc = max(0.0, min(1.0, f))
        if fc < 0.16:
            return max_cup
        if fc < 0.68:
            t = (fc - 0.16) / 0.52
            return max_cup * (1.0 - 0.82 * (0.5 - 0.5 * math.cos(math.pi * t)))
        t = (fc - 0.68) / 0.32
        return max_cup * 0.18 * (0.5 + 0.5 * math.cos(math.pi * t))

    def _thick_at(self, f, base_t):
        """かかと差し込み先端は薄く滑らかに、首元・持ち手はしっかり厚く"""
        fc = max(0.0, min(1.0, f))
        if fc < 0.22:
            t = fc / 0.22
            return max(1.2, base_t * (0.45 + 0.55 * (0.5 - 0.5 * math.cos(math.pi * t))))
        if fc < 0.78:
            t = (fc - 0.22) / 0.56
            return base_t * (1.0 + 0.22 * math.sin(math.pi * t))
        return base_t * 1.02

    def _spine_z_at(self, f, length, max_cup):
        """縦方向の人間工学S字そり"""
        fc = max(0.0, min(1.0, f))
        return (length * 0.036) * math.sin(math.pi * fc) + (max_cup * 0.30) * ((1.0 - fc) ** 2)

    def _create_curved_sheet_solid(self, length, width, thick, cup_d):
        """
        自己交差が構造上絶対に起きない一定幅の3D湾曲シートソリッドを生成する。
        前後・左右とも靴べら輪郭より十分大きく作り、共面ブーリアン不具合を防ぐ。
        """
        half_w_ref = max(10.0, width * 0.5)
        x_ext = half_w_ref * 1.28

        y_vals = [-6.0]
        n_y = 14
        for i in range(n_y + 1):
            y_vals.append(length * (i / float(n_y)))
        y_vals.append(length + 6.0)

        n_x = 12  # 偶数にして x=0 を必ず通る対称サンプルにする
        wires = []

        for y in y_vals:
            f = max(0.0, min(1.0, y / max(1.0, length)))
            cd = self._cup_at(f, cup_d)
            th = self._thick_at(f, thick)
            zb = self._spine_z_at(f, length, cup_d)
            ht = th * 0.5

            top_pts = []
            bot_pts = []
            for j in range(n_x + 1):
                x = -x_ext + (2.0 * x_ext * j) / float(n_x)
                u = x / half_w_ref
                # |u|<=1 は滑らかな放物線、外側余白は接線連続(C1)の直線延長にして過大な跳ね上がりを防止
                val = (u * u) if abs(u) <= 1.0 else (2.0 * abs(u) - 1.0)
                z_mid = zb - cd * (1.0 - val)
                top_pts.append(FreeCAD.Vector(x, y, z_mid + ht))
                bot_pts.append(FreeCAD.Vector(x, y, z_mid - ht))

            bs_top = Part.BSplineCurve()
            bs_top.interpolate(top_pts)
            bs_bot = Part.BSplineCurve()
            bs_bot.interpolate(list(reversed(bot_pts)))

            wire = Part.Wire([
                bs_top.toShape(),
                Part.makeLine(top_pts[-1], bot_pts[-1]),
                bs_bot.toShape(),
                Part.makeLine(bot_pts[0], top_pts[0]),
            ])
            wires.append(wire)

        return self._safe_loft(wires, prefer_smooth=True)

    def _create_plan_outline_solid(self, length, width, z_min, z_max):
        """
        XY平面上から見た美しい靴べら輪郭（かかと丸み -> くびれ -> 持ち手丸み）を
        Z方向へ貫通押し出しした型抜きソリッドと、吊り下げ穴用の基準座標を返す。
        """
        half_w = max(12.0, width * 0.5)
        y1 = min(half_w * 1.15, length * 0.17)
        half_w_top = max(6.5, half_w * 0.58)
        r_top = min(half_w_top * 1.05, length * 0.10)
        y2 = length - r_top
        y_waist = y1 + (y2 - y1) * 0.64
        half_w_waist = max(5.2, half_w * 0.44)

        right_pts = []

        # 1. かかと先端の丸み (0度 -> 90度): (0, 0) -> (half_w, y1)
        n_heel = 8
        for i in range(n_heel + 1):
            th = (math.pi * 0.5) * (i / float(n_heel))
            x = half_w * math.sin(th)
            y = y1 * (1.0 - math.cos(th))
            right_pts.append((x, y))

        # 2. かかと最大幅 -> 首元のくびれ: (half_w, y1) -> (half_w_waist, y_waist)
        n_mid1 = 8
        for i in range(1, n_mid1 + 1):
            t = i / float(n_mid1)
            y = y1 + (y_waist - y1) * t
            x = half_w + (half_w_waist - half_w) * (0.5 - 0.5 * math.cos(math.pi * t))
            right_pts.append((x, y))

        # 3. 首元のくびれ -> 持ち手幅広部: (half_w_waist, y_waist) -> (half_w_top, y2)
        n_mid2 = 6
        for i in range(1, n_mid2 + 1):
            t = i / float(n_mid2)
            y = y_waist + (y2 - y_waist) * t
            x = half_w_waist + (half_w_top - half_w_waist) * (0.5 - 0.5 * math.cos(math.pi * t))
            right_pts.append((x, y))

        # 4. 持ち手先端の丸み (0度 -> 90度): (half_w_top, y2) -> (0, length)
        n_top = 8
        for i in range(1, n_top + 1):
            th = (math.pi * 0.5) * (i / float(n_top))
            x = half_w_top * math.cos(th)
            y = y2 + r_top * math.sin(th)
            right_pts.append((x, y))

        # 左右対称に閉じた輪郭点列を構築 (先頭(0,0)と末尾(0,length)の重複を除外)
        z0 = z_min - 20.0
        outline_pts = [FreeCAD.Vector(x, y, z0) for (x, y) in right_pts]
        for (x, y) in reversed(right_pts[1:-1]):
            outline_pts.append(FreeCAD.Vector(-x, y, z0))

        try:
            bs = Part.BSplineCurve()
            bs.interpolate(outline_pts, PeriodicFlag=True)
            face = Part.Face(Part.Wire([bs.toShape()]))
            if face.isNull():
                raise RuntimeError("Null face from BSpline")
        except Exception:
            face = Part.Face(Part.makePolygon(outline_pts + [outline_pts[0]]))

        extrude_h = (z_max - z_min) + 40.0
        plan_solid = face.extrude(FreeCAD.Vector(0.0, 0.0, extrude_h))
        return plan_solid, y2, half_w_top

    def _create_spine_rib(self, length, width, thick, cup_d):
        """中腹?持ち手裏面に滑らかに沿う背面補強リブ（XZ平面直接断面ロフト）"""
        f0, f1 = 0.24, 0.80
        n_rib = 14
        wires = []

        for i in range(n_rib + 1):
            t = i / float(n_rib)
            f = f0 + (f1 - f0) * t
            y = f * length
            cd = self._cup_at(f, cup_d)
            th = self._thick_at(f, thick)
            zb = self._spine_z_at(f, length, cup_d)

            # x=0 における下面高さ
            z_bot = zb - cd - th * 0.5
            env = math.sin(math.pi * t) ** 0.72

            rib_h = max(0.35, thick * 0.85 * env)
            inset = min(1.0, th * 0.42)
            rx = max(1.1, min(width * 0.11, 4.6) * (0.40 + 0.60 * env))
            rz = (rib_h + inset) * 0.5
            z_c = z_bot + inset - rz

            pts = []
            for k in range(14):
                ang = (2.0 * math.pi * k) / 14.0
                pts.append(FreeCAD.Vector(rx * math.cos(ang), y, z_c + rz * math.sin(ang)))
            bs = Part.BSplineCurve()
            bs.interpolate(pts, PeriodicFlag=True)
            wires.append(Part.Wire([bs.toShape()]))

        return self._safe_loft(wires, prefer_smooth=True)

    def Activated(self):
        lang = get_language()
        dlg = ShoeHornDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        length = vals["length"]
        width = vals["width"]
        thick = vals["thick"]
        cup_d = min(vals["cup"], width * 0.34)

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("FashionDesign")
        doc.openTransaction("CreateShoeHorn")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("靴べら（シューホーン）作成", lang),
                    initial_text=translate_text("3D湾曲ベース曲面を生成中...", lang)
                )

                sheet_solid = self._create_curved_sheet_solid(length, width, thick, cup_d)
                sbb = sheet_solid.BoundBox

                bar.update(40, translate_text("靴べら輪郭で曲面を精密トリム中...", lang))
                plan_solid, y_hole, half_w_top = self._create_plan_outline_solid(
                    length, width, sbb.ZMin, sbb.ZMax
                )
                body = sheet_solid.common(plan_solid)
                if body.isNull() or not body.Solids:
                    raise RuntimeError("Failed to trim shoehorn outline.")

                if vals["with_rib"]:
                    bar.update(62, translate_text("背面補強リブを結合中...", lang))
                    try:
                        rib = self._create_spine_rib(length, width, thick, cup_d)
                        fused = body.fuse(rib)
                        if fused and not fused.isNull() and fused.Solids:
                            body = fused
                    except Exception as e:
                        FreeCAD.Console.PrintWarning(f"Skip shoehorn spine rib: {str(e)}\n")

                if vals["with_hole"]:
                    bar.update(78, translate_text("吊り下げ穴を加工中...", lang))
                    r_hole = max(2.6, min(5.2, half_w_top * 0.40))
                    bb = body.BoundBox
                    hole_cyl = Part.makeCylinder(
                        r_hole, (bb.ZMax - bb.ZMin) + 20.0,
                        FreeCAD.Vector(0.0, y_hole, bb.ZMin - 10.0)
                    )
                    try:
                        cut_res = body.cut(hole_cyl)
                        if cut_res and not cut_res.isNull() and cut_res.Solids:
                            body = cut_res
                    except Exception as e:
                        FreeCAD.Console.PrintWarning(f"Skip shoehorn hanging hole: {str(e)}\n")

                body = self._safe_remove_splitter(body)

                # エッジをわずかに丸めて手触り・足入れ感を向上（失敗時は安全スキップ）
                bar.update(88, translate_text("エッジを滑らかに仕上げ中...", lang))
                r_fillet = min(0.45, thick * 0.14)
                if r_fillet >= 0.15:
                    try:
                        f_body = body.makeFillet(r_fillet, body.Edges)
                        if f_body and not f_body.isNull() and f_body.Solids:
                            body = f_body
                    except Exception:
                        pass

                bb = body.BoundBox
                body.translate(FreeCAD.Vector(0.0, -length * 0.5, -bb.ZMin))

                bar.update(94, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", "Ergonomic_ShoeHorn")
                obj.Shape = body
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.64, 0.38, 0.20)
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
            FreeCAD.Console.PrintError(f"MakeShoeHorn error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create shoehorn:\n{str(e)}"
                if lang == "English"
                else f"靴べらの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeShoeHorn", Tool_MakeShoeHorn())
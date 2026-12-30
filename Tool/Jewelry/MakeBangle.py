# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeBangle.py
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


class BangleDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BangleDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("Bangle & Bracelet Generator" if is_en else "バングル・ブレスレット作成")
        self.resize(400, 340)

        layout = QtWidgets.QFormLayout(self)

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(35.0, 120.0)
        self.spin_w.setValue(62.0)
        self.spin_w.setSuffix(" mm")

        self.spin_d = QtWidgets.QDoubleSpinBox()
        self.spin_d.setRange(30.0, 100.0)
        self.spin_d.setValue(50.0)
        self.spin_d.setSuffix(" mm")

        self.spin_gap = QtWidgets.QDoubleSpinBox()
        self.spin_gap.setRange(0.0, 60.0)
        self.spin_gap.setValue(26.0)
        self.spin_gap.setSuffix(" mm")

        self.combo_sec = QtWidgets.QComboBox()
        self.combo_sec.addItems([
            "甲丸 (内側フラット・外側ドーム)",
            "平打ち (角丸フラット)",
            "丸棒 (オーバル・ラウンド)",
            "ひねり (ツイスト角丸)"
        ])

        self.spin_band_h = QtWidgets.QDoubleSpinBox()
        self.spin_band_h.setRange(2.0, 40.0)
        self.spin_band_h.setValue(8.0)
        self.spin_band_h.setSuffix(" mm")

        self.spin_band_t = QtWidgets.QDoubleSpinBox()
        self.spin_band_t.setRange(1.5, 15.0)
        self.spin_band_t.setValue(3.5)
        self.spin_band_t.setSuffix(" mm")

        self.spin_twist = QtWidgets.QDoubleSpinBox()
        self.spin_twist.setRange(0.5, 6.0)
        self.spin_twist.setSingleStep(0.5)
        self.spin_twist.setValue(1.5)
        self.spin_twist.setSuffix(" 回転" if not is_en else " turns")

        layout.addRow("<b>内径・横幅 (手首幅):</b>", self.spin_w)
        layout.addRow("<b>内径・縦幅 (手首厚):</b>", self.spin_d)
        layout.addRow("<b>C字開口幅 (0で閉じた輪):</b>", self.spin_gap)
        layout.addRow("<b>断面形状:</b>", self.combo_sec)
        layout.addRow("<b>バングル幅 (高さ):</b>", self.spin_band_h)
        layout.addRow("<b>バングル厚み:</b>", self.spin_band_t)
        layout.addRow("<b>ひねり回数 (ひねり選択時):</b>", self.spin_twist)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

        self.combo_sec.currentIndexChanged.connect(self._sync_ui)
        self.spin_w.valueChanged.connect(self._sync_ui)
        self._sync_ui()

    def _sync_ui(self, *args):
        is_twist = (self.combo_sec.currentIndex() == 3)
        self.spin_twist.setEnabled(is_twist)
        max_gap = max(0.0, round(self.spin_w.value() * 0.78, 1))
        self.spin_gap.setMaximum(max_gap)
        if self.spin_gap.value() > max_gap:
            self.spin_gap.setValue(max_gap)

    def get_values(self):
        return {
            "inner_w": float(self.spin_w.value()),
            "inner_d": float(self.spin_d.value()),
            "gap": float(self.spin_gap.value()),
            "sec_type": self.combo_sec.currentIndex(),
            "band_h": float(self.spin_band_h.value()),
            "band_t": float(self.spin_band_t.value()),
            "twist_turns": float(self.spin_twist.value()),
        }


class Tool_MakeBangle:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "bangle.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "ring.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "バングル・ブレスレット作成",
            "ToolTip": "楕円手首サイズ・C字開口・甲丸/平打ち/ひねり断面対応のバングルを生成します"
        }

    def _build_section_2d(self, sec_type, band_t, band_h, num_pts=28):
        """断面ローカル座標 (u: 外向き法線方向, v: Z方向) の2D点列を生成"""
        ht = max(0.6, band_t * 0.5)
        hh = max(0.8, band_h * 0.5)
        pts = []

        # 0: 甲丸 (内側ほぼフラット・外側なめらかドーム)
        if sec_type == 0:
            for i in range(num_pts):
                ang = (2.0 * math.pi * i) / float(num_pts)
                ca = math.cos(ang)
                sa = math.sin(ang)
                if ca >= 0.0:
                    u = ht * ca
                    v = hh * sa
                else:
                    # 内側を穏やかに平坦化しつつエッジに丸みを残す
                    u = -ht * (abs(ca) ** 0.45)
                    v = hh * sa
                pts.append((u, v))
            return pts

        # 1: 平打ち (スーパー楕円による滑らかな角丸長方形) / 3: ひねり角丸
        if sec_type in (1, 3):
            exp = 0.42 if sec_type == 1 else 0.50
            for i in range(num_pts):
                ang = (2.0 * math.pi * i) / float(num_pts)
                ca = math.cos(ang)
                sa = math.sin(ang)
                u = math.copysign(ht * (abs(ca) ** exp), ca)
                v = math.copysign(hh * (abs(sa) ** exp), sa)
                pts.append((u, v))
            return pts

        # 2: 丸棒 (オーバル / ラウンド)
        for i in range(num_pts):
            ang = (2.0 * math.pi * i) / float(num_pts)
            pts.append((ht * math.cos(ang), hh * math.sin(ang)))
        return pts

    def _make_profile_wire(self, center, normal, binormal, pts_2d, twist_rad=0.0):
        """3D空間上の指定フレームへ2D断面を配置して滑らかな閉Bスプラインワイヤーを作る"""
        ct = math.cos(twist_rad)
        st = math.sin(twist_rad)
        pts_3d = []
        for u, v in pts_2d:
            ur = u * ct - v * st
            vr = u * st + v * ct
            p = center + (normal * ur) + (binormal * vr)
            pts_3d.append(p)

        bs = Part.BSplineCurve()
        bs.interpolate(pts_3d, PeriodicFlag=True)
        return Part.Wire([bs.toShape()])

    def create_bangle_shape(self, vals):
        inner_w = max(30.0, vals["inner_w"])
        inner_d = max(25.0, vals["inner_d"])
        band_h = max(2.0, vals["band_h"])
        band_t = max(1.5, vals["band_t"])
        sec_type = vals["sec_type"]
        gap = max(0.0, min(vals["gap"], inner_w * 0.78))

        # 断面中心を通る楕円半径
        # ひねりは断面が回るので、いちばん出っ張る向きでも内径を保つ
        reach = max(band_t, band_h) if sec_type == 3 else band_t
        a = (inner_w + reach) * 0.5
        b = (inner_d + reach) * 0.5
        is_closed = (gap < 1.0)

        if is_closed:
            theta_start = -math.pi * 0.5
            theta_span = 2.0 * math.pi
            # 閉環時は対称断面なので半回転単位(180度倍数)で繋ぐ
            twist_total = round(vals["twist_turns"] * 2.0) * math.pi if sec_type == 3 else 0.0
            n_seg = max(48, int(48 + abs(twist_total) * 10))
        else:
            # 端の丸みが出る分を足して、指定した開口幅を残す
            sin_half = min(0.95, (gap * 0.5 + min(band_t, band_h) * 0.49) / max(1.0, a))
            alpha = math.asin(sin_half)
            theta_start = -math.pi * 0.5 + alpha
            theta_span = (2.0 * math.pi) - (2.0 * alpha)
            twist_total = (vals["twist_turns"] * 2.0 * math.pi) if sec_type == 3 else 0.0
            n_seg = max(44, int(44 + abs(twist_total) * 10))

        pts_2d = self._build_section_2d(sec_type, band_t, band_h)
        binormal = FreeCAD.Vector(0.0, 0.0, 1.0)
        wires = []
        end_centers = []

        total_iters = n_seg if is_closed else (n_seg + 1)
        for i in range(total_iters):
            frac = i / float(n_seg)
            th = theta_start + theta_span * frac
            cx = a * math.cos(th)
            cy = b * math.sin(th)
            center = FreeCAD.Vector(cx, cy, 0.0)

            # 楕円の厳密な外向き法線 (b*cos(th), a*sin(th), 0)
            nx = b * math.cos(th)
            ny = a * math.sin(th)
            n_len = math.hypot(nx, ny)
            normal = FreeCAD.Vector(nx / n_len, ny / n_len, 0.0) if n_len > 1e-9 else FreeCAD.Vector(1, 0, 0)

            tw = twist_total * frac
            wires.append(self._make_profile_wire(center, normal, binormal, pts_2d, tw))
            if not is_closed and (i == 0 or i == n_seg):
                end_centers.append((center, normal, tw))

        if is_closed:
            try:
                shape = Part.makeLoft(wires, True, False, True)
                if shape and not shape.isNull() and shape.Solids:
                    return shape
            except Exception:
                pass
            # フォールバック: 始点ワイヤーを末尾にも追加して閉結合
            half = len(wires) // 2
            s1 = Part.makeLoft(wires[:half + 1], True, False)
            s2 = Part.makeLoft(wires[half:] + [wires[0]], True, False)
            return s1.fuse(s2)

        body = Part.makeLoft(wires, True, False)

        # C字開口の両端を肌に優しいドームキャップで丸める
        cap_solids = []
        for c_pt, n_vec, tw in end_centers:
            r_cap = min(band_t, band_h) * 0.49
            cap = Part.makeSphere(r_cap, c_pt)
            cap_solids.append(cap)

        if cap_solids:
            try:
                fused = body.multiFuse(cap_solids, 1e-3)
                if fused and not fused.isNull() and fused.Solids:
                    return fused
            except Exception:
                pass

        return body

    def Activated(self):
        lang = get_language()
        dlg = BangleDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("JewelryDesign")
        doc.openTransaction("CreateBangle")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("バングル・ブレスレット作成", lang),
                    initial_text=translate_text("楕円バングルの曲面をロフト生成中...", lang)
                )

                bar.update(35, translate_text("断面プロファイルを計算中...", lang))
                shape = self.create_bangle_shape(vals)

                bar.update(85, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", "Bangle_Bracelet")
                obj.Shape = shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.92, 0.80, 0.45)
                    obj.ViewObject.DisplayMode = "Flat Lines"

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeBangle error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create bangle:\n{str(e)}"
                if lang == "English"
                else f"バングルの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeBangle", Tool_MakeBangle())
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakePhoneStand.py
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


class PhoneStandDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(PhoneStandDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle(
            "Phone & Tablet Stand Generator" if is_en else "スマホ・タブレットスタンド作成"
        )
        self.resize(410, 350)

        layout = QtWidgets.QFormLayout(self)

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(52.0, 200.0)
        self.spin_w.setSingleStep(5.0)
        self.spin_w.setValue(76.0)
        self.spin_w.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(70.0, 220.0)
        self.spin_h.setSingleStep(5.0)
        self.spin_h.setValue(112.0)
        self.spin_h.setSuffix(" mm")

        self.spin_angle = QtWidgets.QDoubleSpinBox()
        self.spin_angle.setRange(48.0, 78.0)
        self.spin_angle.setSingleStep(2.0)
        self.spin_angle.setValue(65.0)
        self.spin_angle.setSuffix(" deg")

        self.spin_slot = QtWidgets.QDoubleSpinBox()
        self.spin_slot.setRange(9.0, 26.0)
        self.spin_slot.setSingleStep(1.0)
        self.spin_slot.setValue(14.5)
        self.spin_slot.setSuffix(" mm")

        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(3.2, 8.0)
        self.spin_thick.setSingleStep(0.4)
        self.spin_thick.setValue(4.8)
        self.spin_thick.setSuffix(" mm")

        self.chk_cable = QtWidgets.QCheckBox(
            "Add charging cable cutout slot" if is_en else "充電ケーブル逃がし溝（前面＋背面通し穴）を設ける"
        )
        self.chk_cable.setChecked(True)

        self.chk_arch = QtWidgets.QCheckBox(
            "Add lightweight back arch cutout" if is_en else "背もたれにデザイン肉抜きアーチを開ける"
        )
        self.chk_arch.setChecked(True)

        layout.addRow("<b>スタンド全幅 (スマホ76 / タブレット140):</b>", self.spin_w)
        layout.addRow("<b>背もたれの高さ:</b>", self.spin_h)
        layout.addRow("<b>立て掛け角度 (水平から):</b>", self.spin_angle)
        layout.addRow("<b>端末の受け奥行 (ケース厚込み):</b>", self.spin_slot)
        layout.addRow("<b>フレーム板厚:</b>", self.spin_thick)
        layout.addRow("", self.chk_cable)
        layout.addRow("", self.chk_arch)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "width": float(self.spin_w.value()),
            "height": float(self.spin_h.value()),
            "angle": float(self.spin_angle.value()),
            "slot": float(self.spin_slot.value()),
            "thick": float(self.spin_thick.value()),
            "with_cable": self.chk_cable.isChecked(),
            "with_arch": self.chk_arch.isChecked(),
        }


class Tool_MakePhoneStand:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "phonestand.png").replace("\\", "/")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(base_dir, "icons", "cardholder.png").replace("\\", "/")
        return {
            "Pixmap": icon_path if os.path.exists(icon_path) else "",
            "MenuText": "スマホ・タブレットスタンド作成",
            "ToolTip": "充電ケーブル逃がし溝・背面アーチ・安定台座を備えたスマホ＆タブレットスタンドを生成します"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = shape.removeSplitter()
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _offset_polyline_2d(self, pts_yz, dist):
        """
        YZ平面上の開ポリラインを左手側法線方向へ一定距離 dist オフセットした点列を返す。
        各コーナーはマイター交点を計算して均一板厚を保つ。
        """
        n = len(pts_yz)
        segs = []
        for i in range(n - 1):
            y1, z1 = pts_yz[i]
            y2, z2 = pts_yz[i + 1]
            dy, dz = y2 - y1, z2 - z1
            L = math.hypot(dy, dz)
            ny, nz = -dz / L, dy / L
            segs.append(((y1 + ny * dist, z1 + nz * dist), (y2 + ny * dist, z2 + nz * dist)))

        out = [segs[0][0]]
        for i in range(len(segs) - 1):
            (a1y, a1z), (a2y, a2z) = segs[i]
            (b1y, b1z), (b2y, b2z) = segs[i + 1]
            d1y, d1z = a2y - a1y, a2z - a1z
            d2y, d2z = b2y - b1y, b2z - b1z
            det = d1y * d2z - d1z * d2y
            if abs(det) < 1e-6:
                out.append((a2y, a2z))
            else:
                ry, rz = b1y - a1y, b1z - a1z
                t = (ry * d2z - rz * d2y) / det
                out.append((a1y + d1y * t, a1z + d1z * t))
        out.append(segs[-1][1])
        return out

    def Activated(self):
        lang = get_language()
        dlg = PhoneStandDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        W = vals["width"]
        H = vals["height"]
        ang = math.radians(vals["angle"])
        slot = vals["slot"]
        T = vals["thick"]

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("FashionDesign")
        doc.openTransaction("CreatePhoneStand")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("スマホ・タブレットスタンド作成", lang),
                    initial_text=translate_text("A字スタンド本体を構築中...", lang)
                )

                # 充電ケーブル挿し込み余裕の高さ (底面から20mm以上浮かせて端末を受ける)
                z_cradle = 22.0 if vals["with_cable"] else 10.0
                lip_h = max(12.0, min(18.0, H * 0.14))

                # 背もたれ上端 -> 端末底受け角 -> 前面受け皿 -> 滑り止めリップ先端
                # 後ろ向き (+Y) に傾く設計
                uy, uz = math.cos(ang), math.sin(ang)       # 背もたれに沿う上向き単位ベクトル
                py, pz = -math.sin(ang), math.cos(ang)      # 背もたれに垂直な前上向き単位ベクトル

                back_len = max(55.0, H - z_cradle)
                y_cradle = 0.0
                p_top = (y_cradle + back_len * uy, z_cradle + back_len * uz)
                p_corner = (y_cradle, z_cradle)
                # 受け棚は背もたれにほぼ直交（少し水平寄りで安定保持）
                p_shelf = (y_cradle - slot * math.sin(ang), z_cradle - slot * math.cos(ang) * 0.55)
                p_lip = (p_shelf[0] + lip_h * uy * 0.72, p_shelf[1] + lip_h * uz * 0.85)

                # 後ろ支え脚とフラット底面台座 (Z = 0)
                base_depth = max(72.0, back_len * 0.82)
                y_base_front = p_shelf[0] + 4.0
                y_base_back = y_base_front + base_depth

                # 1. 前面クレードル＋背もたれシェル (ポリラインの均一板厚オフセット)
                front_line = [p_lip, p_shelf, p_corner, p_top]
                back_line = self._offset_polyline_2d(front_line, -T)
                poly_cradle = front_line + list(reversed(back_line)) + [front_line[0]]
                w_cradle = Part.makePolygon([FreeCAD.Vector(0.0, y, z) for (y, z) in poly_cradle])
                cradle_solid = Part.Face(w_cradle).extrude(FreeCAD.Vector(W, 0.0, 0.0))

                # 2. 背面A字脚＋フラット台座フレーム（倒れない安定構造）
                p_apex = (p_top[0] + T * 0.35, p_top[1] - T * 0.8)
                p_foot_back = (y_base_back, T * 0.5)
                p_foot_front = (y_base_front, T * 0.5)

                leg_top_line = [p_apex, (y_base_back, T), (y_base_front, T)]
                leg_bot_line = [
                    (p_apex[0] - T * 1.15, p_apex[1] - T * 0.6),
                    (y_base_back - T * 1.1, 0.0),
                    (y_base_front, 0.0),
                ]
                # 背面脚と底面プレートを別々に作って綺麗に融合（鋭角交差を回避）
                base_plate = Part.makeBox(
                    W, y_base_back - y_base_front, T,
                    FreeCAD.Vector(0.0, y_base_front, 0.0)
                )

                # 背もたれ上端裏と台座後端を繋ぐ斜めリアサポート
                # 脚の上端は背もたれの裏側に付ける（前へ出すと端末が当たって寝ない）
                rear_pts = [
                    FreeCAD.Vector(0.0, p_top[0] + T * 1.25, p_top[1]),
                    FreeCAD.Vector(0.0, y_base_back, 0.0),
                    FreeCAD.Vector(0.0, y_base_back - T * 1.25, 0.0),
                    FreeCAD.Vector(0.0, p_top[0], p_top[1]),
                    FreeCAD.Vector(0.0, p_top[0] + T * 1.25, p_top[1]),
                ]
                rear_leg = Part.Face(Part.makePolygon(rear_pts)).extrude(FreeCAD.Vector(W, 0.0, 0.0))

                # クレードル下部と台座前端を繋ぐ左右サポート柱（充電ケーブルを避けて左右に配置）
                pillar_w = max(12.0, (W - 24.0) * 0.36) if vals["with_cable"] else W
                p_sup_pts = [
                    FreeCAD.Vector(0.0, p_corner[0] - 1.0, p_corner[1] - T * 0.4),
                    FreeCAD.Vector(0.0, p_corner[0] + T * 1.3, p_corner[1] - T * 0.4),
                    FreeCAD.Vector(0.0, y_base_front + T * 2.2, 0.0),
                    FreeCAD.Vector(0.0, y_base_front, 0.0),
                    FreeCAD.Vector(0.0, p_corner[0] - 1.0, p_corner[1] - T * 0.4),
                ]
                sup_face = Part.Face(Part.makePolygon(p_sup_pts))

                parts = [base_plate, rear_leg]
                if vals["with_cable"]:
                    sup_l = sup_face.extrude(FreeCAD.Vector(pillar_w, 0.0, 0.0))
                    sup_r = sup_face.extrude(FreeCAD.Vector(pillar_w, 0.0, 0.0))
                    sup_r.translate(FreeCAD.Vector(W - pillar_w, 0.0, 0.0))
                    parts.extend([sup_l, sup_r])
                else:
                    parts.append(sup_face.extrude(FreeCAD.Vector(W, 0.0, 0.0)))

                bar.update(48, translate_text("各パーツを一体化中...", lang))
                body = cradle_solid.multiFuse(parts, 1e-3)

                # X中央揃え
                body.translate(FreeCAD.Vector(-W * 0.5, 0.0, 0.0))

                # 3. 充電ケーブル逃がし溝（前面リップ中央＋背面脚下部のコード通し穴）
                if vals["with_cable"]:
                    bar.update(68, translate_text("充電ケーブル逃がし溝を加工中...", lang))
                    cable_w = min(20.0, max(14.0, W * 0.24))
                    # 前面リップ＆受け棚中央のU字切り欠き
                    front_slot = Part.makeBox(
                        cable_w, slot + 35.0, z_cradle + lip_h + 15.0,
                        FreeCAD.Vector(-cable_w * 0.5, p_shelf[0] - 18.0, T + 0.5)
                    )
                    # 背面脚の下部コード通しアーチ穴
                    rear_hole_w = min(24.0, max(16.0, W * 0.28))
                    rear_hole_h = max(14.0, z_cradle * 0.72)
                    rear_slot = Part.makeBox(
                        rear_hole_w, base_depth, rear_hole_h,
                        FreeCAD.Vector(-rear_hole_w * 0.5, y_base_back - base_depth * 0.6, T + 0.5)
                    )
                    try:
                        cut1 = body.cut(front_slot.fuse(rear_slot))
                        if cut1 and not cut1.isNull() and cut1.Solids:
                            body = cut1
                    except Exception:
                        pass

                # 4. 背面＆背もたれ肉抜きアーチ
                if vals["with_arch"]:
                    bar.update(80, translate_text("デザイン肉抜きアーチを加工中...", lang))
                    arch_w = max(18.0, W * 0.42)
                    arch_r = arch_w * 0.5
                    z_a_bot = z_cradle + 22.0
                    z_a_top = p_top[1] - 24.0
                    if z_a_top > z_a_bot + arch_r:
                        span_y = base_depth + 80.0
                        y0 = p_shelf[0] - 20.0
                        c_top = Part.makeCylinder(
                            arch_r, span_y, FreeCAD.Vector(0.0, y0, z_a_top - arch_r), FreeCAD.Vector(0, 1, 0)
                        )
                        c_bot = Part.makeCylinder(
                            arch_r, span_y, FreeCAD.Vector(0.0, y0, z_a_bot + arch_r), FreeCAD.Vector(0, 1, 0)
                        )
                        mid_h = max(1.0, (z_a_top - arch_r) - (z_a_bot + arch_r))
                        b_mid = Part.makeBox(
                            arch_w, span_y, mid_h,
                            FreeCAD.Vector(-arch_r, y0, z_a_bot + arch_r)
                        )
                        arch_cut = c_top.fuse(c_bot).fuse(b_mid)
                        try:
                            cut2 = body.cut(arch_cut)
                            if cut2 and not cut2.isNull() and cut2.Solids:
                                body = cut2
                        except Exception:
                            pass

                body = self._safe_remove_splitter(body)
                bb = body.BoundBox
                body.translate(FreeCAD.Vector(0.0, -0.5 * (bb.YMin + bb.YMax), -bb.ZMin))

                bar.update(94, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", "Phone_Tablet_Stand")
                obj.Shape = body
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.38, 0.52, 0.68)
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
            FreeCAD.Console.PrintError(f"MakePhoneStand error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create phone stand:\n{str(e)}"
                if lang == "English"
                else f"スマホスタンドの生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakePhoneStand", Tool_MakePhoneStand())
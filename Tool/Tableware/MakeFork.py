# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Cutlery as Cutlery
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language, tr as _t
from Core.Tidy import tidy


# 種類ごとの初めの寸法: 幅, 長さ, 厚み, 歯の数, 切り込みの深さ, 柄の長さ, 柄の幅, 柄の厚み, 先の反り
KINDS = (None, Cutlery.BABY_FORK, Cutlery.CAKE_FORK)
PRESETS = ((26.0, 55.0, 2.2, 4, 35.0, 125.0, 10.0, 3.2, 12.0), (22.0, 36.0, 2.6, 3, 15.0, 95.0, 15.0, 9.0, 5.0), (20.0, 42.0, 2.2, 3, 22.0, 105.0, 11.0, 3.5, 6.0))


def kind_names():
    return [_t("ふつうのフォーク", "Regular fork"), _t("赤ちゃん用フォーク", "Baby fork"), _t("ケーキ用フォーク", "Cake fork")]


def kind_note(index):
    """種類の説明"""
    return (_t("大きさと歯の数を自由に決められる、基本の形です。", "The basic shape. Choose any size and number of tines."),
            _t("歯は短く、先は丸くしてあります。柄は、小さな手でもにぎりやすい太さです。", "Short tines with rounded tips, and a thick handle that is easy for small hands to hold."),
            _t("片側の歯が太く、ケーキを押し切れます。右利き用は、左側の歯が太くなります。", "One wide outer tine lets you cut through cake. It is on the left for right-handed use."))[index]


class ForkHeadDialog(TranslatedDialog):
    """【ステップ1】フォーク先端（ヘッド・歯）の設計ダイアログ"""
    def __init__(self, parent=None):
        super(ForkHeadDialog, self).__init__(parent)
        self.setWindowTitle("フォーク工場：【ステップ1】先端（ヘッド）の形状")
        self.resize(380, 260)

        layout = QtWidgets.QFormLayout(self)

        self.combo_kind = QtWidgets.QComboBox()
        self.combo_kind.addItems(kind_names())
        self.lbl_kind = QtWidgets.QLabel()
        self.lbl_kind.setWordWrap(True)
        self.chk_left = QtWidgets.QCheckBox(_t("左利き用にする", "Left-handed"))
        layout.addRow("<b>" + _t("種類:", "Type:") + "</b>", self.combo_kind)
        layout.addRow(self.lbl_kind)
        layout.addRow(self.chk_left)

        self.spin_width = QtWidgets.QDoubleSpinBox()
        self.spin_width.setRange(10.0, 200.0)
        self.spin_width.setValue(26.0)
        self.spin_width.setSuffix(" mm")

        self.spin_length = QtWidgets.QDoubleSpinBox()
        self.spin_length.setRange(10.0, 300.0)
        self.spin_length.setValue(55.0)
        self.spin_length.setSuffix(" mm")

        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(0.8, 10.0)
        self.spin_thick.setValue(2.2)
        self.spin_thick.setSuffix(" mm")

        self.spin_tines = QtWidgets.QSpinBox()
        self.spin_tines.setRange(2, 6)
        self.spin_tines.setValue(4)
        self.spin_tines.setSuffix(" 本")

        self.spin_tine_depth = QtWidgets.QDoubleSpinBox()
        self.spin_tine_depth.setRange(5.0, 200.0)
        self.spin_tine_depth.setValue(35.0)
        self.spin_tine_depth.setSuffix(" mm")

        layout.addRow("<b>ヘッド最大幅 (X方向):</b>", self.spin_width)
        layout.addRow("<b>ヘッド全体の長さ (Y方向):</b>", self.spin_length)
        layout.addRow("<b>地金の厚み (Z方向):</b>", self.spin_thick)
        layout.addRow("<b>歯（フォークの刃）の本数:</b>", self.spin_tines)
        layout.addRow("<b>スリット（切り込み）の深さ:</b>", self.spin_tine_depth)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.pick_kind()

    def pick_kind(self, *_args):
        """種類に合わせて、寸法の初めの値を入れる"""
        index = self.combo_kind.currentIndex()
        for box, value in zip((self.spin_width, self.spin_length, self.spin_thick, self.spin_tines, self.spin_tine_depth), PRESETS[index]):
            box.setValue(value)
        self.lbl_kind.setText(kind_note(index))
        self.chk_left.setEnabled(KINDS[index] == Cutlery.CAKE_FORK)

    def get_values(self):
        return {
            "kind": self.combo_kind.currentIndex(),
            "left_hand": self.chk_left.isChecked(),
            "width": self.spin_width.value(),
            "length": self.spin_length.value(),
            "thick": self.spin_thick.value(),
            "tines": self.spin_tines.value(),
            "tine_depth": self.spin_tine_depth.value()
        }


class ForkHandleDialog(TranslatedDialog):
    """【ステップ2】柄（ハンドル）と仕上げ設計ダイアログ"""
    def __init__(self, parent=None, kind=0):
        super(ForkHandleDialog, self).__init__(parent)
        self.setWindowTitle("フォーク工場：【ステップ2】柄と仕上げ")
        self.resize(380, 220)

        layout = QtWidgets.QFormLayout(self)

        self.spin_h_length = QtWidgets.QDoubleSpinBox()
        self.spin_h_length.setRange(20.0, 1000.0)
        self.spin_h_length.setValue(PRESETS[kind][5])
        self.spin_h_length.setSuffix(" mm")

        self.spin_h_width = QtWidgets.QDoubleSpinBox()
        self.spin_h_width.setRange(2.0, 50.0)
        self.spin_h_width.setValue(PRESETS[kind][6])
        self.spin_h_width.setSuffix(" mm")

        self.spin_h_thick = QtWidgets.QDoubleSpinBox()
        self.spin_h_thick.setRange(1.0, 30.0)
        self.spin_h_thick.setValue(PRESETS[kind][7])
        self.spin_h_thick.setSuffix(" mm")

        self.spin_curve = QtWidgets.QDoubleSpinBox()
        self.spin_curve.setRange(0.0, 50.0)
        self.spin_curve.setValue(PRESETS[kind][8])
        self.spin_curve.setSuffix(" mm")

        self.spin_fillet = QtWidgets.QDoubleSpinBox()
        self.spin_fillet.setRange(0.0, 3.0)
        self.spin_fillet.setValue(0.5)
        self.spin_fillet.setSingleStep(0.1)
        self.spin_fillet.setSuffix(" mm")

        layout.addRow("<b>柄の長さ:</b>", self.spin_h_length)
        layout.addRow("柄の最大幅（手元）:", self.spin_h_width)
        layout.addRow("柄の厚み:", self.spin_h_thick)
        layout.addRow("<b>すくい部（ヘッド）の湾曲高さ:</b>", self.spin_curve)
        layout.addRow("<b>【仕上げ】外周の丸み (フィレットR):</b>" if kind == 0 else _t("歯の角の丸み:", "Tine edge radius:"), self.spin_fillet)
        if kind:
            notes = [_t("柄や外側の角は、すべて丸くなります。歯の間の角は、印刷したあとに紙やすりでもなめらかにしてください。", "The handle and outer edges are always rounded. Also sand the edges between the tines after printing."), Cutlery.food_note()]
            if KINDS[kind] == Cutlery.BABY_FORK:
                notes.insert(1, Cutlery.baby_note())
            lbl_note = QtWidgets.QLabel("<br>".join(notes))
            lbl_note.setWordWrap(True)
            layout.addRow(lbl_note)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "h_length": self.spin_h_length.value(),
            "h_width": self.spin_h_width.value(),
            "h_thick": self.spin_h_thick.value(),
            "curve_h": self.spin_curve.value(),
            "fillet": self.spin_fillet.value()
        }


class Tool_MakeFork:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "fork.png").replace('\\', '/')
        return {
            'Pixmap': icon_path if os.path.exists(icon_path) else "",
            'MenuText': "フォークの作成",
            'ToolTip': "フォークを作ります。ふつうのフォークのほか、赤ちゃん用フォーク、ケーキ用フォークを選べます"
        }

    def _make_special(self, doc, head, handle):
        """赤ちゃん用・ケーキ用。角のない1つの形を作ってから、歯の間を切り抜く"""
        p = dict(head, **handle)
        p.update(kind=KINDS[head["kind"]], wall=head["thick"], curve=handle["curve_h"], dish=0.05 * head["width"])
        name = kind_names()[head["kind"]]
        bad = Cutlery.check(p)
        if bad:
            QtWidgets.QMessageBox.warning(None, _t("エラー", "Error"), bad)
            return
        doc.openTransaction("CreateFork")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=name, initial_text=_t("形を計算しています...", "Calculating the shape..."))
                shape = Cutlery.fork(p, handle["fillet"])
                bar.update(90)
                Cutlery.put(doc, "Fork_Master_Model", name, shape, (0.98, 0.80, 0.50) if p["kind"] == Cutlery.BABY_FORK else (0.85, 0.85, 0.88))
                doc.commitTransaction()
                doc.recompute()
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Fork creation error: {str(e)}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"作成できませんでした。\n{e}", f"Could not create it.\n{e}"))
            return
        if FreeCADGui.activeView():
            FreeCADGui.activeView().viewAxometric()
            FreeCADGui.activeView().fitAll()

    def Activated(self):
        lang = get_language()
        d_head = ForkHeadDialog()
        if d_head.exec_() != QtWidgets.QDialog.Accepted: return
        v_head = d_head.get_values()

        d_handle = ForkHandleDialog(kind=v_head["kind"])
        if d_handle.exec_() != QtWidgets.QDialog.Accepted: return
        v_handle = d_handle.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("ForkDesign")
        if KINDS[v_head["kind"]]:
            self._make_special(doc, v_head, v_handle)
            return

        w_max = v_head["width"]
        l_head = v_head["length"]
        t_head = v_head["thick"]
        tines = v_head["tines"]
        l_tine = v_head["tine_depth"]

        l_handle = v_handle["h_length"]
        w_handle = v_handle["h_width"]
        t_handle = v_handle["h_thick"]
        c_h = v_handle["curve_h"]
        fillet_r = v_handle["fillet"]

        with Progress.ProgressManager() as bar:
            bar.start(title=translate_text("フォーク製造ライン", lang), initial_text=translate_text("1. 曲面輪郭（Top View）を計算中...", lang))

            doc.openTransaction("CreateFork")
            try:
                half_w_head = w_max / 2.0
                half_w_neck = (w_handle * 0.65) / 2.0
                half_w_tail = w_handle / 2.0

                # ---------------------------------------------------------
                # 1. 平面曲線プロファイル（BSplineによるなめらかなくびれ曲線）
                # ---------------------------------------------------------
                bar.update(25, translate_text("柄とヘッドを綺麗な滑らか曲線で接続中...", lang))

                # 右半分の滑らかな曲線（柄の手元 -> 首元 -> ヘッド最大幅 -> 先端）
                pts_r = [
                    FreeCAD.Vector(half_w_tail * 0.9, -l_handle, 0),
                    FreeCAD.Vector(half_w_tail, -l_handle * 0.8, 0),
                    FreeCAD.Vector(half_w_neck, -l_handle * 0.15, 0),
                    FreeCAD.Vector(half_w_neck, 0, 0), # ネック（首元）
                    FreeCAD.Vector(half_w_head * 0.85, l_head * 0.25, 0),
                    FreeCAD.Vector(half_w_head, l_head * 0.55, 0),
                    FreeCAD.Vector(half_w_head * 0.82, l_head, 0)
                ]
                # 曲線は制御点まで届かないので、実際の最大幅が入力どおりになるまで頭部の制御点を広げる
                c_right = Part.BSplineCurve()
                k_head = 1.0
                for _ in range(8):
                    c_right.buildFromPoles(pts_r)
                    u0, u1 = c_right.FirstParameter, c_right.LastParameter
                    x_max = max(p.x for p in (c_right.value(u0 + (u1 - u0) * i / 120.0) for i in range(121)) if p.y > 0.0)
                    if abs(x_max - half_w_head) < 0.01 or half_w_head <= half_w_neck:
                        break
                    k_head *= half_w_head / x_max
                    for i in (4, 5):
                        pts_r[i] = FreeCAD.Vector(half_w_head * k_head * (0.85 if i == 4 else 1.0), pts_r[i].y, 0)

                # 先端の揃えライン（Y=l_head）
                edge_tip = Part.makeLine(FreeCAD.Vector(half_w_head * 0.82, l_head, 0), FreeCAD.Vector(-half_w_head * 0.82, l_head, 0))

                # 左半分の滑らかな曲線
                pts_l = [
                    FreeCAD.Vector(-half_w_head * 0.82, l_head, 0),
                    FreeCAD.Vector(-pts_r[5].x, l_head * 0.55, 0),
                    FreeCAD.Vector(-pts_r[4].x, l_head * 0.25, 0),
                    FreeCAD.Vector(-half_w_neck, 0, 0),
                    FreeCAD.Vector(-half_w_neck, -l_handle * 0.15, 0),
                    FreeCAD.Vector(-half_w_tail, -l_handle * 0.8, 0),
                    FreeCAD.Vector(-half_w_tail * 0.9, -l_handle, 0)
                ]
                c_left = Part.BSplineCurve()
                c_left.buildFromPoles(pts_l)

                edge_tail = Part.makeLine(FreeCAD.Vector(-half_w_tail * 0.9, -l_handle, 0), FreeCAD.Vector(half_w_tail * 0.9, -l_handle, 0))

                wire_top = Part.Wire([c_right.toShape(), edge_tip, c_left.toShape(), edge_tail])
                face_top = Part.Face(wire_top)

                # 長い柄は途中が高く反るので、その高さも含めて切り出す
                z_span = c_h + t_head + t_handle + l_handle * 0.1
                solid_top = face_top.extrude(FreeCAD.Vector(0, 0, z_span * 2.0))
                solid_top.translate(FreeCAD.Vector(0, 0, -z_span))

                # ---------------------------------------------------------
                # 2. 側面プロファイル（Side View - S字＋すくい部）
                # ---------------------------------------------------------
                bar.update(45, translate_text("2. 側面シルエット（Side View）を作成中...", lang))

                t_head_tip = FreeCAD.Vector(0, l_head, c_h + t_head)
                t_head_mid = FreeCAD.Vector(0, l_head * 0.3, c_h * 0.2 + t_head)
                t_neck = FreeCAD.Vector(0, 0, t_head)
                t_handle_mid = FreeCAD.Vector(0, -l_handle * 0.4, l_handle * 0.08)
                t_handle_tail = FreeCAD.Vector(0, -l_handle, -c_h * 0.15 + t_handle)

                c_side_top = Part.BSplineCurve()
                c_side_top.buildFromPoles([t_head_tip, t_head_mid, t_neck, t_handle_mid, t_handle_tail])

                b_handle_tail = FreeCAD.Vector(0, -l_handle, -c_h * 0.15)
                b_handle_mid = FreeCAD.Vector(0, -l_handle * 0.4, l_handle * 0.08 - t_handle)
                b_neck = FreeCAD.Vector(0, 0, 0)
                b_head_mid = FreeCAD.Vector(0, l_head * 0.3, c_h * 0.2)
                b_head_tip = FreeCAD.Vector(0, l_head, c_h)

                c_side_bot = Part.BSplineCurve()
                c_side_bot.buildFromPoles([b_handle_tail, b_handle_mid, b_neck, b_head_mid, b_head_tip])

                edge_side_head = Part.makeLine(b_head_tip, t_head_tip)
                edge_side_tail = Part.makeLine(t_handle_tail, b_handle_tail)

                wire_side = Part.Wire([c_side_top.toShape(), edge_side_tail, c_side_bot.toShape(), edge_side_head])
                face_side = Part.Face(wire_side)

                extrude_w = w_max * 10.0
                solid_side = face_side.extrude(FreeCAD.Vector(extrude_w, 0, 0))
                solid_side.translate(FreeCAD.Vector(-extrude_w / 2.0, 0, 0))

                # ---------------------------------------------------------
                # 3. 平面と立面の交差（Common）
                # ---------------------------------------------------------
                bar.update(65, translate_text("3. 流線型本体を抽出中...", lang))
                fork_base_solid = solid_top.common(solid_side)

                # ---------------------------------------------------------
                # 4. 歯（フォーク刃）の先細り（テーパー）スリットカット
                # ---------------------------------------------------------
                bar.update(80, translate_text("4. 歯の先端を徐々に細く（テーパー）スリット加工中...", lang))

                total_parts = tines * 1.2 + (tines - 1) * 0.8
                unit_w = w_max / total_parts
                slot_w_root = unit_w * 0.8         # 根元のスリット幅
                slot_w_tip = slot_w_root * 1.40    # 先端に向かって広げる（＝歯が細くなる）

                # 切り込みが首まで届くと歯がばらばらになるので、頭部の 7 割までに抑える
                l_tine = min(l_tine, l_head * 0.70)
                # 頭部は先端で細くなる。切り込みの間隔も同じ割合で詰め、外側の歯が消えないようにする
                y_root = l_head - l_tine
                tip_scale = 1.0 - (1.0 - 0.82) * (l_tine + 10.0) / l_tine
                cutters = []
                for i in range(tines - 1):
                    curr_x_root = -half_w_head + (i + 1) * (unit_w * 1.2) + (i + 0.5) * slot_w_root

                    # 先端側でスリット幅を広げるV字テーパーカッター
                    p_r_bot = FreeCAD.Vector(curr_x_root - slot_w_root/2.0, l_head - l_tine, 0)
                    curr_x_tip = curr_x_root * tip_scale
                    p_r_top = FreeCAD.Vector(curr_x_tip - slot_w_tip/2.0, l_head + 10.0, 0)
                    p_l_top = FreeCAD.Vector(curr_x_tip + slot_w_tip/2.0, l_head + 10.0, 0)
                    p_l_bot = FreeCAD.Vector(curr_x_root + slot_w_root/2.0, l_head - l_tine, 0)

                    wire_cutter = Part.makePolygon([p_r_bot, p_r_top, p_l_top, p_l_bot, p_r_bot])
                    face_cutter = Part.Face(wire_cutter)
                    c_box = face_cutter.extrude(FreeCAD.Vector(0, 0, (c_h + t_head) * 10.0))
                    c_box.translate(FreeCAD.Vector(0, 0, -(c_h + t_head) * 5.0))

                    # スリット奥の丸み
                    c_cyl = Part.makeCylinder(slot_w_root / 2.0, (c_h + t_head) * 10.0, FreeCAD.Vector(curr_x_root, l_head - l_tine, -(c_h + t_head) * 5.0))
                    cutters.append(c_box.fuse(c_cyl))

                if cutters:
                    cutter_comp = Part.makeCompound(cutters)
                    fork_tined = fork_base_solid.cut(cutter_comp)
                else:
                    fork_tined = fork_base_solid

                # ---------------------------------------------------------
                # 5. エッジの角丸加工（フィレット処理）
                # ---------------------------------------------------------
                bar.update(90, translate_text("5. 全外周にフィレット（丸み）を適用中...", lang))

                final_shape = fork_tined
                if fillet_r > 0.05:
                    try:
                        valid_edges = [e for e in fork_tined.Edges if e.Length > fillet_r * 2.1]
                        if valid_edges:
                            filleted = fork_tined.makeFillet(fillet_r, valid_edges)
                            if not filleted.isNull():
                                final_shape = filleted
                    except Exception as e:
                        FreeCAD.Console.PrintWarning(f"Fillet skipped: {str(e)}\n")

                final_shape = tidy(final_shape)

                bar.update(95, translate_text("FreeCADへモデルを出力中...", lang))

                obj = doc.addObject("Part::Feature", "Fork_Master_Model")
                obj.Shape = final_shape
                obj.ViewObject.ShapeColor = (0.85, 0.85, 0.88)
                obj.ViewObject.DisplayMode = "Shaded"
                if hasattr(obj.ViewObject, "Shininess"):
                    obj.ViewObject.Shininess = 0.85

                bar.update(100, translate_text("完了しました！", lang))

                doc.commitTransaction()
                doc.recompute()
                if FreeCADGui.activeView():
                    FreeCADGui.activeView().fitAll()
                    FreeCADGui.activeView().viewAxometric()

            except Exception as e:
                doc.abortTransaction()
                FreeCAD.Console.PrintError(f"Fork creation error: {str(e)}\n")
                err_title = _t("エラー", "Error")
                err_msg = _t(f"生成中にエラーが発生しました:\n{str(e)}", f"An error occurred during creation:\n{str(e)}")
                QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Ring_MakeFork', Tool_MakeFork())
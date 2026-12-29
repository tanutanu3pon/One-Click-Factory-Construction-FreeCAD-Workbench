# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeJointLure.py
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


class JointLureDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(JointLureDialog, self).__init__(parent)
        self.setWindowTitle("多連結ジョイントルアー（スイムベイト）の設計")
        self.resize(420, 340)
        layout = QtWidgets.QFormLayout(self)

        self.spin_segs = QtWidgets.QSpinBox()
        self.spin_segs.setRange(2, 5)
        self.spin_segs.setValue(3)
        self.spin_segs.setSuffix(" 節")

        self.spin_len = QtWidgets.QDoubleSpinBox()
        self.spin_len.setRange(65.0, 260.0)
        self.spin_len.setValue(125.0)
        self.spin_len.setSuffix(" mm")

        self.spin_w = QtWidgets.QDoubleSpinBox()
        self.spin_w.setRange(10.0, 48.0)
        self.spin_w.setValue(18.0)
        self.spin_w.setSuffix(" mm")

        self.spin_h = QtWidgets.QDoubleSpinBox()
        self.spin_h.setRange(14.0, 65.0)
        self.spin_h.setValue(27.0)
        self.spin_h.setSuffix(" mm")

        self.spin_clr = QtWidgets.QDoubleSpinBox()
        self.spin_clr.setRange(0.25, 1.00)
        self.spin_clr.setSingleStep(0.05)
        self.spin_clr.setValue(0.40)
        self.spin_clr.setSuffix(" mm")

        self.combo_tail = QtWidgets.QComboBox()
        self.combo_tail.addItems([
            "リアルV字フォークテール (ビッグベイト系)",
            "水押しシャッドパッドテール",
        ])

        layout.addRow("連結節数:", self.spin_segs)
        layout.addRow("ルアー全長 (L):", self.spin_len)
        layout.addRow("最大体幅 (W):", self.spin_w)
        layout.addRow("最大体高 (H):", self.spin_h)
        layout.addRow("ヒンジ可動クリアランス:", self.spin_clr)
        layout.addRow("テール形状:", self.combo_tail)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "n_segs": int(self.spin_segs.value()),
            "L": float(self.spin_len.value()),
            "W": float(self.spin_w.value()),
            "H": float(self.spin_h.value()),
            "clr": float(self.spin_clr.value()),
            "tail_type": self.combo_tail.currentIndex(),
        }


class Tool_MakeJointLure:
    def GetResources(self):
        return {
            "Pixmap": _find_icon("joint_lure.png", "joint_lure.jpg", "fish.png"),
            "MenuText": "ジョイントルアー作成",
            "ToolTip": "一体3Dプリント対応ヒンジを備えたS字系多連結スイムベイトを生成します",
        }

    def _envelope(self, t):
        if t < 0.30:
            u = t / 0.30
            ew = 0.16 + 0.84 * math.sin(0.5 * math.pi * (u ** 0.80))
            eh = 0.18 + 0.82 * math.sin(0.5 * math.pi * (u ** 0.75))
        else:
            u = (t - 0.30) / 0.70
            ew = 0.15 + 0.85 * (math.cos(0.5 * math.pi * u) ** 1.35)
            eh = 0.18 + 0.82 * (math.cos(0.5 * math.pi * u) ** 1.15)
        return ew, eh

    def _make_body(self, body_len, W, H):
        stations = [0.0, 0.06, 0.15, 0.28, 0.44, 0.60, 0.76, 0.90, 1.0]
        wires = []
        for t in stations:
            x = t * body_len
            ew, eh = self._envelope(t)
            hw = max(0.3, (W * 0.5) * ew)
            ht = max(0.3, (H * 0.52) * eh)
            hb = max(0.3, (H * 0.48) * eh)

            pts_r = [
                FreeCAD.Vector(x, 0.0, ht),
                FreeCAD.Vector(x, hw * 0.76, ht * 0.68),
                FreeCAD.Vector(x, hw, 0.0),
                FreeCAD.Vector(x, hw * 0.74, -hb * 0.68),
                FreeCAD.Vector(x, 0.0, -hb),
            ]
            pts_l = [
                FreeCAD.Vector(x, 0.0, -hb),
                FreeCAD.Vector(x, -hw * 0.74, -hb * 0.68),
                FreeCAD.Vector(x, -hw, 0.0),
                FreeCAD.Vector(x, -hw * 0.76, ht * 0.68),
                FreeCAD.Vector(x, 0.0, ht),
            ]
            bs_r = Part.BSplineCurve()
            bs_r.interpolate(pts_r)
            bs_l = Part.BSplineCurve()
            bs_l.interpolate(pts_l)
            wires.append(Part.Wire([bs_r.toShape(), bs_l.toShape()]))
        return Part.makeLoft(wires, True, False)

    def _make_tail_fin(self, x0, fin_len, H, tail_type):
        fin_t = max(1.6, fin_len * 0.10)
        if tail_type == 0:
            pts = [
                FreeCAD.Vector(x0 - 2.0, 0.0, H * 0.14),
                FreeCAD.Vector(x0 + fin_len, 0.0, H * 0.52),
                FreeCAD.Vector(x0 + fin_len * 0.62, 0.0, 0.0),
                FreeCAD.Vector(x0 + fin_len, 0.0, -H * 0.50),
                FreeCAD.Vector(x0 - 2.0, 0.0, -H * 0.14),
            ]
            pts.append(pts[0])
            face = Part.Face(Part.makePolygon(pts))
            fin = face.extrude(FreeCAD.Vector(0.0, fin_t, 0.0))
            fin.translate(FreeCAD.Vector(0.0, -fin_t * 0.5, 0.0))
            return fin
        else:
            stem = Part.makeBox(fin_len * 0.75 + 2.0, fin_t, H * 0.22, FreeCAD.Vector(x0 - 2.0, -fin_t * 0.5, -H * 0.11))
            pad = Part.makeCylinder(H * 0.30, fin_t * 1.3, FreeCAD.Vector(x0 + fin_len * 0.75, 0.0, -H * 0.05), FreeCAD.Vector(1.0, 0.0, 0.45))
            return stem.fuse(pad)

    def Activated(self):
        lang = get_language()
        dlg = JointLureDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        n_segs = vals["n_segs"]
        L = vals["L"]
        W = vals["W"]
        H = vals["H"]
        clr = vals["clr"]

        body_len = L * 0.84
        fin_len = L - body_len

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("JointLureDesign")
        doc.openTransaction("CreateJointLure")
        begin_parts(doc)
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ジョイントルアー作成", lang),
                    initial_text=translate_text("スイムベイト本体と尾ビレを生成中...", lang),
                )

                full_body = self._make_body(body_len, W, H)
                tail_fin = self._make_tail_fin(body_len, fin_len, H, vals["tail_type"])
                full_body = full_body.fuse(tail_fin)

                # 目玉ソケットとアイリング
                eye_r = max(1.8, H * 0.10)
                e1 = Part.makeSphere(eye_r, FreeCAD.Vector(body_len * 0.11, -W * 0.38, H * 0.10))
                e2 = Part.makeSphere(eye_r, FreeCAD.Vector(body_len * 0.11, W * 0.38, H * 0.10))
                full_body = full_body.cut(Part.makeCompound([e1, e2]))

                ring_R = max(2.0, L * 0.020)
                ring_r = max(0.75, ring_R * 0.36)
                nose_eye = Part.makeTorus(ring_R, ring_r, FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0))
                hook_eye1 = Part.makeTorus(ring_R, ring_r, FreeCAD.Vector(body_len * 0.28, 0.0, -H * 0.46), FreeCAD.Vector(0.0, 1.0, 0.0))
                full_body = full_body.fuse(nose_eye).fuse(hook_eye1)

                # 関節X位置（前節ほど少し長めの黄金比配分）
                weights = [1.35 - 0.18 * i for i in range(n_segs)]
                w_sum = sum(weights)
                x_cuts = [0.0]
                acc = 0.0
                for i in range(n_segs - 1):
                    acc += weights[i] / w_sum
                    x_cuts.append(acc * body_len)
                x_cuts.append(L + 15.0)

                bar.update(45, translate_text("V字スイング関節とインターロックヒンジを加工中...", lang))

                # 各関節のV字スリットとヒンジ部品パラメータを事前計算
                joint_specs = []
                for j in range(1, n_segs):
                    xj = x_cuts[j]
                    tj = xj / body_len
                    ew, eh = self._envelope(tj)
                    loc_w = W * ew
                    loc_h = H * eh

                    pin_r = max(1.0, min(2.0, loc_w * 0.12))
                    lug_r = pin_r + max(1.2, loc_w * 0.14)
                    reach = lug_r + clr + 0.6
                    xj_pin = xj + reach * 0.45
                    lug_t = max(1.6, min(loc_h * 0.20, 4.0))
                    clevis_h = lug_t + 2.0 * clr

                    # 左右スイング用のV字縦ウェッジ隙間
                    v_half_x = max(1.2, clr * 1.5 + loc_w * 0.22)
                    pts_v = [
                        FreeCAD.Vector(xj - clr, 0.0, -H),
                        FreeCAD.Vector(xj + reach + clr, W, -H),
                        FreeCAD.Vector(xj + reach + clr, -W, -H),
                    ]
                    # XY平面のクサビカッター
                    p_apex = FreeCAD.Vector(xj - clr * 1.4, 0.0, -H)
                    p_fr = FreeCAD.Vector(xj - clr * 0.6, W * 1.2, -H)
                    p_br = FreeCAD.Vector(xj + v_half_x + clr, W * 1.2, -H)
                    p_bc = FreeCAD.Vector(xj + clr * 1.2, 0.0, -H)
                    p_bl = FreeCAD.Vector(xj + v_half_x + clr, -W * 1.2, -H)
                    p_fl = FreeCAD.Vector(xj - clr * 0.6, -W * 1.2, -H)
                    v_poly = Part.makePolygon([p_fr, p_br, p_bc, p_bl, p_fl, p_apex, p_fr])
                    v_wedge = Part.Face(v_poly).extrude(FreeCAD.Vector(0.0, 0.0, H * 2.0))

                    joint_specs.append({
                        "xj": xj,
                        "xj_pin": xj_pin,
                        "pin_r": pin_r,
                        "lug_r": lug_r,
                        "lug_t": lug_t,
                        "clevis_h": clevis_h,
                        "loc_h": loc_h,
                        "v_wedge": v_wedge,
                    })

                palette = [
                    (0.22, 0.56, 0.76),
                    (0.28, 0.64, 0.82),
                    (0.35, 0.70, 0.86),
                    (0.42, 0.75, 0.88),
                    (0.50, 0.79, 0.90),
                ]

                for idx in range(n_segs):
                    bar.update(50 + int(42 * (idx / float(n_segs))))
                    xa = -15.0 if idx == 0 else joint_specs[idx - 1]["xj"]
                    xb = x_cuts[-1] if idx == n_segs - 1 else joint_specs[idx]["xj"]

                    clip_box = Part.makeBox(xb - xa, W * 3.0, H * 3.0, FreeCAD.Vector(xa, -W * 1.5, -H * 1.5))
                    seg = full_body.common(clip_box)

                    if idx > 0:
                        sp_prev = joint_specs[idx - 1]
                        seg = seg.cut(sp_prev["v_wedge"])
                        # 後節側：中央クレビス溝 ＋ 貫通縦ピン穴
                        slot_box = Part.makeBox(
                            (sp_prev["xj_pin"] - sp_prev["xj"]) + sp_prev["lug_r"] + clr + 2.0,
                            (sp_prev["lug_r"] + clr) * 2.2,
                            sp_prev["clevis_h"],
                            FreeCAD.Vector(
                                sp_prev["xj"] - 2.0,
                                -(sp_prev["lug_r"] + clr) * 1.1,
                                -sp_prev["clevis_h"] * 0.5,
                            ),
                        )
                        pin_hole = Part.makeCylinder(
                            sp_prev["pin_r"] + clr,
                            sp_prev["loc_h"] * 1.6,
                            FreeCAD.Vector(sp_prev["xj_pin"], 0.0, -sp_prev["loc_h"] * 0.8),
                        )
                        seg = seg.cut(slot_box).cut(pin_hole)

                    if idx < n_segs - 1:
                        sp_next = joint_specs[idx]
                        seg = seg.cut(sp_next["v_wedge"])
                        # 前節側：中央オス耳タブ ＋ 上下貫通ヒンジピン（後節の穴の中で連結）
                        arm_x0 = sp_next["xj"] - 3.5
                        arm_len = (sp_next["xj_pin"] - arm_x0)
                        tab_box = Part.makeBox(
                            arm_len,
                            sp_next["lug_r"] * 2.0,
                            sp_next["lug_t"],
                            FreeCAD.Vector(arm_x0, -sp_next["lug_r"], -sp_next["lug_t"] * 0.5),
                        )
                        tab_end = Part.makeCylinder(
                            sp_next["lug_r"],
                            sp_next["lug_t"],
                            FreeCAD.Vector(sp_next["xj_pin"], 0.0, -sp_next["lug_t"] * 0.5),
                        )
                        pin_h = min(sp_next["loc_h"] * 0.72, sp_next["clevis_h"] + sp_next["lug_t"] * 2.2)
                        pin_cyl = Part.makeCylinder(
                            sp_next["pin_r"],
                            pin_h,
                            FreeCAD.Vector(sp_next["xj_pin"], 0.0, -pin_h * 0.5),
                        )
                        hinge_male = tab_box.fuse(tab_end).fuse(pin_cyl)
                        seg = seg.fuse(hinge_male)

                    obj = doc.addObject("Part::Feature", f"JointLure_Seg{idx + 1}")
                    obj.Shape = seg
                    if hasattr(obj, "ViewObject") and obj.ViewObject:
                        obj.ViewObject.ShapeColor = palette[idx % len(palette)]
                        obj.ViewObject.DisplayMode = "Shaded"

                doc.recompute()
                bundle_parts(doc, "ジョイントルアー")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeJointLure error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('ジョイントルアー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeJointLure", Tool_MakeJointLure())
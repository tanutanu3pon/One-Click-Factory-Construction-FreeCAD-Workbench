# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeSpicePod.py
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts


def _exec_dialog(dlg):
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _safe_cut_seq(base, cutters):
    res = base
    for c in cutters:
        if c is None or c.isNull():
            continue
        try:
            cand = res.cut(c)
            if cand is not None and not cand.isNull() and cand.Volume > 1e-4:
                res = cand
        except Exception:
            pass
    return res


def _safe_fuse_seq(base, parts):
    res = base
    for p in parts:
        if p is None or p.isNull():
            continue
        try:
            cand = res.fuse(p)
            if cand is not None and not cand.isNull():
                res = cand
        except Exception:
            pass
    return res


def _ground_z(shape):
    bb = shape.BoundBox
    sc = shape.copy()
    sc.translate(FreeCAD.Vector(0.0, 0.0, -bb.ZMin))
    return sc


def _make_spin(val, mn, mx, step=1.0, suffix=" mm"):
    sb = QtWidgets.QDoubleSpinBox()
    sb.setRange(mn, mx)
    sb.setSingleStep(step)
    sb.setValue(val)
    if suffix:
        sb.setSuffix(suffix)
    return sb


def _make_int(val, mn, mx, suffix=""):
    sb = QtWidgets.QSpinBox()
    sb.setRange(mn, mx)
    sb.setValue(val)
    if suffix:
        sb.setSuffix(suffix)
    return sb


def _finalize_doc(doc, items, view_mode="Shaded"):
    for shp, name, color in items:
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shp
        if hasattr(obj, "ViewObject") and obj.ViewObject:
            obj.ViewObject.ShapeColor = color
            obj.ViewObject.DisplayMode = view_mode
    doc.recompute()
    if FreeCADGui.activeView():
        FreeCADGui.activeView().viewAxometric()
        FreeCADGui.activeView().fitAll()

class SpicePodDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(SpicePodDialog, self).__init__(parent)
        self.setWindowTitle("キャンプ用スパイス容器ポッドの設計")
        self.resize(420, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_d = _make_spin(36.0, 24.0, 62.0, 2.0)
        self.spin_h = _make_spin(48.0, 28.0, 95.0, 2.0)
        self.combo_hole = QtWidgets.QComboBox()
        self.combo_hole.addItems(["細粒振り出し (塩・コショウ φ2.2mm × 7穴)", "粗粒振り出し (唐辛子・ハーブ φ4.0mm × 5穴)", "中蓋なし密閉キャップ"])
        self.spin_clr = _make_spin(0.28, 0.15, 0.50, 0.05)
        layout.addRow("容器外径 (D):", self.spin_d)
        layout.addRow("容器高さ (H):", self.spin_h)
        layout.addRow("振り出し中蓋仕様:", self.combo_hole)
        layout.addRow("ねじ込みクリアランス:", self.spin_clr)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "d": float(self.spin_d.value()),
            "h": float(self.spin_h.value()),
            "hole_mode": int(self.combo_hole.currentIndex()),
            "clr": float(self.spin_clr.value()),
        }


class Tool_MakeSpicePod:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "spice_pod.png", "spice_pod.jpg", fallback="jig.png"),
            "MenuText": "スパイス容器ポッド作成",
            "ToolTip": "ねじ込みキャップ・振り出し中蓋・スタッキング段差付きのキャンプ用調味料容器を生成します",
        }

    def _make_screw(self, length, r_min, r_maj, pitch=3.2, z0=0.0):
        n_z = max(8, int((length / pitch) * 5) + 2)
        n_th = 20
        dr = r_maj - r_min
        wires = []
        for iz in range(n_z + 1):
            zr = (length * iz) / float(n_z)
            ph = (2.0 * math.pi * zr) / pitch
            pts = [FreeCAD.Vector((r_min + dr * (0.5 + 0.5 * math.cos(2.0 * math.pi * k / float(n_th) - ph))) * math.cos(2.0 * math.pi * k / float(n_th)),
                                  (r_min + dr * (0.5 + 0.5 * math.cos(2.0 * math.pi * k / float(n_th) - ph))) * math.sin(2.0 * math.pi * k / float(n_th)),
                                  z0 + zr) for k in range(n_th)]
            wires.append(Part.makePolygon(pts + [pts[0]]))
        return Part.makeLoft(wires, True, True)

    def _build(self, v, bar, lang):
        R = v["d"] * 0.5
        H = v["h"]
        clr = v["clr"]
        wall = 2.4
        r_neck_maj = R - 1.6
        r_neck_min = r_neck_maj - 0.9
        r_in = r_neck_min - wall
        neck_h = 9.0

        # 1. 容器本体（口部に雄ネジ）
        body = Part.makeCylinder(R, H - neck_h)
        neck = self._make_screw(neck_h, r_neck_min, r_neck_maj, 3.2, H - neck_h - 0.5)
        jar = _safe_fuse_seq(body, [neck])
        jar = _safe_cut_seq(jar, [
            Part.makeCylinder(r_in, H + 2.0, FreeCAD.Vector(0.0, 0.0, wall)),
            # スタッキング底凹み
            Part.makeCylinder(R * 0.65, 1.4, FreeCAD.Vector(0.0, 0.0, -0.2)),
        ])

        # 2. ねじ込みキャップ（ローレット付き）
        cap_h = neck_h + 4.5
        cap = Part.makeCylinder(R + 1.0, cap_h)
        for i in range(18):
            ang = math.radians(20.0 * i)
            cap = _safe_cut_seq(cap, [Part.makeCylinder(1.2, cap_h + 2.0, FreeCAD.Vector((R + 1.0) * math.cos(ang), (R + 1.0) * math.sin(ang), -1.0))])
        fem = self._make_screw(neck_h + 1.5, r_neck_min + clr, r_neck_maj + clr, 3.2, 3.2)
        cap = _safe_cut_seq(cap, [fem])
        cap.translate(FreeCAD.Vector(v["d"] + 12.0, 0.0, 0.0))

        items = [
            (_ground_z(jar), "SpicePod_Jar", (0.88, 0.90, 0.86)),
            (_ground_z(cap), "SpicePod_Cap", (0.86, 0.34, 0.16)),
        ]

        # 3. 振り出し中蓋スフター
        if v["hole_mode"] in (0, 1):
            sr = r_in + 1.4
            sifter = Part.makeCylinder(sr, 2.0)
            s_cuts = []
            if v["hole_mode"] == 0:
                s_cuts.append(Part.makeCylinder(1.1, 4.0, FreeCAD.Vector(0.0, 0.0, -1.0)))
                for i in range(6):
                    a = math.radians(60.0 * i)
                    s_cuts.append(Part.makeCylinder(1.1, 4.0, FreeCAD.Vector(sr * 0.45 * math.cos(a), sr * 0.45 * math.sin(a), -1.0)))
            else:
                for i in range(5):
                    a = math.radians(72.0 * i)
                    s_cuts.append(Part.makeCylinder(2.0, 4.0, FreeCAD.Vector(sr * 0.45 * math.cos(a), sr * 0.45 * math.sin(a), -1.0)))
            sifter = _safe_cut_seq(sifter, s_cuts)
            sifter.translate(FreeCAD.Vector(v["d"] * 2.0 + 22.0, 0.0, 0.0))
            items.append((_ground_z(sifter), "SpicePod_Sifter", (0.28, 0.34, 0.40)))
        return items

    def Activated(self):
        lang = get_language()
        dlg = SpicePodDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeSpicePod")
        begin_parts(doc)
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("スパイス容器ポッド作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                bundle_parts(doc, "スパイス容器ポッド")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeSpicePod error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('スパイス容器生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeSpicePod", Tool_MakeSpicePod())

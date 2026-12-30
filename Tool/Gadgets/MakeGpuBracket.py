# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Gadgets/MakeGpuBracket.py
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


HEAD_T = 5.0      # 受け座の厚み


class GpuBracketDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(GpuBracketDialog, self).__init__(parent)
        self.setWindowTitle("GPUサポートステイ（グラボ垂れ防止支柱）の設計")
        self.resize(430, 310)
        layout = QtWidgets.QFormLayout(self)
        self.spin_min_h = _make_spin(70.0, 42.0, 160.0, 2.0)
        self.spin_range = _make_spin(35.0, 15.0, 80.0, 5.0)
        self.spin_base = _make_spin(34.0, 22.0, 56.0, 2.0)
        self.spin_clr = _make_spin(0.30, 0.15, 0.60, 0.05)
        layout.addRow("最小支持高さ:", self.spin_min_h)
        layout.addRow("ねじ伸縮ストローク:", self.spin_range)
        layout.addRow("台座外径 (マグネット内蔵可):", self.spin_base)
        layout.addRow("ねじ可動クリアランス:", self.spin_clr)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)
        self.spin_min_h.valueChanged.connect(self._sync_stroke)
        self._sync_stroke()

    def _sync_stroke(self, *_args):
        # ねじを全部縮めた状態で支柱に収まる長さまで。16mm はかみ合わせに残す
        self.spin_range.setMaximum(min(80.0, self.spin_min_h.value() - HEAD_T - 22.0))

    def get_values(self):
        return {
            "h0": float(self.spin_min_h.value()),
            "rng": float(self.spin_range.value()),
            "bd": float(self.spin_base.value()),
            "clr": float(self.spin_clr.value()),
        }


class Tool_MakeGpuBracket:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "gpu_bracket.png", "gpu_bracket.jpg", fallback="jig.png"),
            "MenuText": "GPUサポートステイ作成",
            "ToolTip": "グラフィックボードの垂れ下がりを防ぐ高さ調整ねじ式サポート支柱を生成します",
        }

    def _make_screw(self, length, r_min, r_maj, pitch=4.0, z0=0.0):
        n_z = max(10, int((length / pitch) * 5) + 2)
        n_th = 18
        dr = r_maj - r_min
        wires = []
        for iz in range(n_z + 1):
            zr = (length * iz) / float(n_z)
            ph = (2.0 * math.pi * zr) / pitch
            pts = []
            for k in range(n_th):
                th = 2.0 * math.pi * k / float(n_th)
                r = r_min + dr * (0.5 + 0.5 * math.cos(th - ph))
                pts.append(FreeCAD.Vector(r * math.cos(th), r * math.sin(th), z0 + zr))
            wires.append(Part.makePolygon(pts + [pts[0]]))
        return Part.makeLoft(wires, True, True)

    def _build(self, v, bar, lang):
        h0, rng, bd, clr = v["h0"], v["rng"], v["bd"], v["clr"]
        r_base = bd * 0.5
        r_maj = 7.5
        r_min = 6.3
        body_h = h0 - HEAD_T        # いちばん縮めたとき、受け座の上面が最小支持高さになる

        # 1. アウター支柱＋底面マグネット穴 (φ10×2.2mm)
        foot = Part.makeCylinder(r_base, 6.0)
        pillar = Part.makeCylinder(r_maj + 3.4, body_h)
        outer = _safe_fuse_seq(foot, [pillar])
        fem = self._make_screw(body_h - 4.0, r_min + clr, r_maj + clr, 4.0, 5.0)
        mag_cut = Part.makeCylinder(5.2, 2.4, FreeCAD.Vector(0.0, 0.0, -0.2))
        outer = _safe_cut_seq(outer, [fem, mag_cut])

        # 2. インナー伸縮ねじロッド＋L字クッション座
        screw_l = min(body_h - 6.0, rng + 16.0)
        rod = self._make_screw(screw_l, r_min, r_maj, 4.0, 0.0)
        cap_z = screw_l - 0.5
        head = Part.makeCylinder(r_maj + 2.8, HEAD_T, FreeCAD.Vector(0.0, 0.0, cap_z))
        arm = Part.makeBox(26.0, 14.0, HEAD_T, FreeCAD.Vector(-r_maj, -7.0, cap_z))
        inner = _safe_fuse_seq(rod, [head, arm])
        # Z=0 に寝かせて強度確保
        inner.translate(FreeCAD.Vector(r_base + 26.0, 0.0, 0.0))

        return [
            (_ground_z(outer), "GpuSupport_Base", (0.18, 0.20, 0.24)),
            (_ground_z(inner), "GpuSupport_ScrewPost", (0.86, 0.30, 0.20)),
        ]

    def Activated(self):
        lang = get_language()
        dlg = GpuBracketDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("GadgetDesign")
        doc.openTransaction("Ring_MakeGpuBracket")
        begin_parts(doc)
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("GPUサポートステイ作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                bundle_parts(doc, "GPUサポートステイ")
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeGpuBracket error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('GPUサポートステイ生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeGpuBracket", Tool_MakeGpuBracket())

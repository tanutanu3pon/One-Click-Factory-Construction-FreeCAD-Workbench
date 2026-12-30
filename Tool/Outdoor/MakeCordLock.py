# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Outdoor/MakeCordLock.py
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language


def _exec_dialog(dlg):
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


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


NECK = 2.0   # あごの付け根の半幅
PAD = 3.5    # つまみの半幅


def _lock_dims(cd, n, ts):
    """輪の両脇をつまむと上下に伸びて、あごの間の穴が開く。その寸法を決める"""
    r = cd * 0.5 + 0.2              # つまんだ時の穴の半径 (ひも径 + 0.4 mm)
    travel = cd * 0.35 + 0.4        # 穴が開く量。放すと穴の高さはひも径の 65 %
    face = 0.25                     # 放した時の、あごどうしのすき間の半分
    xj = n * r + 2.0                # あごの半幅
    yb = r - travel * 0.5 + 2.2     # あごの背の高さ
    play = travel * 0.55            # 片側のつまみしろ (開く量の半分 + 1 割)
    # バネの曲げひずみを約 1.8 % までに抑える半径。あごと当たりが入る大きさも確保する
    rm = max(math.sqrt(2.0 * travel * ts / 0.018), xj + play + 2.0 + ts * 0.5, yb + 4.0 + ts * 0.5)
    return {"r": r, "open": travel, "face": face, "xj": xj, "yb": yb, "stop": xj + play,
            "ri": rm - ts * 0.5, "ro": rm + ts * 0.5}


class CordLockDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(CordLockDialog, self).__init__(parent)
        self.setWindowTitle("一体バネ式コードストッパーの設計")
        self.resize(420, 290)
        layout = QtWidgets.QFormLayout(self)
        self.spin_cord = _make_spin(4.0, 2.0, 7.0, 0.5)
        self.spin_n = _make_int(2, 1, 2, " 本")
        self.spin_ts = _make_spin(1.6, 1.2, 2.4, 0.2)
        self.spin_w = _make_spin(10.0, 6.0, 20.0, 1.0)
        self.spin_cnt = _make_int(4, 1, 10, " 個")
        layout.addRow("対応コード径 (φ):", self.spin_cord)
        layout.addRow("通すひもの本数:", self.spin_n)
        layout.addRow("バネの肉厚:", self.spin_ts)
        layout.addRow("厚み (Z高さ):", self.spin_w)
        layout.addRow("まとめ出力個数:", self.spin_cnt)
        note = QtWidgets.QLabel("両脇のつまみを押すと穴が開き、放すとひもを挟みます。寝かせたまま、粘りのある PETG で印刷してください。")
        note.setWordWrap(True)
        layout.addRow(note)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addRow(bb)

    def get_values(self):
        return {
            "cd": float(self.spin_cord.value()),
            "n": int(self.spin_n.value()),
            "ts": float(self.spin_ts.value()),
            "w": float(self.spin_w.value()),
            "cnt": int(self.spin_cnt.value()),
        }


class Tool_MakeCordLock:
    def GetResources(self):
        return {
            "Pixmap": resolve_icon_path(__file__, "cord_lock.png", "cord_lock.jpg", fallback="jig.png"),
            "MenuText": "コードストッパー作成",
            "ToolTip": "両脇をつまむと穴が開き、放すとひもを挟んで止まる、金属バネ不要の一体プリント式コードロックを生成します",
        }

    def _build(self, v, bar, lang):
        g = _lock_dims(v["cd"], v["n"], v["ts"])
        T, cnt = v["w"], v["cnt"]
        up = FreeCAD.Vector(0.0, 0.0, 1.0)
        zero = FreeCAD.Vector(0.0, 0.0, 0.0)

        # つまむと楕円になる、輪の形のバネ
        lock = Part.makeCylinder(g["ro"], T).cut(
            Part.makeCylinder(g["ri"], T + 2.0, FreeCAD.Vector(0.0, 0.0, -1.0)))

        # 上のあご。ひもの溝は、つまんだ時に丸い穴になる位置へ半径 r で彫る
        jaw = Part.makeBox(g["xj"] * 2.0, g["yb"] - g["face"], T, FreeCAD.Vector(-g["xj"], g["face"], 0.0))
        jaw = jaw.fuse(Part.makeBox(NECK * 2.0, g["ri"] + 0.4 - (g["yb"] - 0.5), T,
                                    FreeCAD.Vector(-NECK, g["yb"] - 0.5, 0.0)))
        for i in range(v["n"]):
            x = (i - (v["n"] - 1) * 0.5) * g["r"] * 2.0
            jaw = jaw.cut(Part.makeCylinder(g["r"], T + 2.0, FreeCAD.Vector(x, -g["open"] * 0.5, -1.0)))
        # 右のつまみ。内側の突起は、つまみ過ぎを止める当たり
        pad = Part.makeBox(g["ro"] + 1.5 - g["stop"], PAD * 2.0, T, FreeCAD.Vector(g["stop"], -PAD, 0.0))

        for part in (jaw, pad):
            other = part.copy()
            other.rotate(zero, up, 180.0)
            lock = lock.fuse(part).fuse(other)
        one = _ground_z(lock)
        if one.isNull() or len(one.Solids) != 1:
            raise RuntimeError(translate_text("コードストッパー生成中にエラーが発生しました", lang))

        bb = one.BoundBox
        parts = []
        cols = min(4, cnt)
        for i in range(cnt):
            cp = one.copy()
            cp.translate(FreeCAD.Vector((i % cols) * (bb.XLength + 5.0), (i // cols) * (bb.YLength + 5.0), 0.0))
            parts.append(cp)
        return [(Part.makeCompound(parts), f"CordLocks_{cnt}pc", (0.20, 0.22, 0.26))]

    def Activated(self):
        lang = get_language()
        dlg = CordLockDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("OutdoorDesign")
        doc.openTransaction("Ring_MakeCordLock")
        committed = False
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("コードストッパー作成", lang),
                    initial_text=translate_text("モデルを生成中...", lang),
                )
                items = self._build(v, bar, lang)
                _finalize_doc(doc, items)
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Ring_MakeCordLock error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("エラー", lang),
                f"{translate_text('コードストッパー生成中にエラーが発生しました', lang)}:\n{e}"
            )
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeCordLock", Tool_MakeCordLock())

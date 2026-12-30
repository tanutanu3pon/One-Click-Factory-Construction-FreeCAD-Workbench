# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/Export3MF.py
"""色分けした 3MF を、Bambu Studio や OrcaSlicer（多色の3Dプリント）に渡す"""
import os

import FreeCAD
import FreeCADGui

import Core.Progress as Progress
import Core.ThreeMF as ThreeMF
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtCore, QtWidgets
from Tool.Convert.ExportVR import _colors, _mesh_of, _shape_of, collect, file_name

SMOOTH = (0.2, 0.05, 0.01)      # 曲面のずれの上限（印刷する大きさでの mm）
SCALES = (1.0, 0.5, 0.1, 0.05, 0.02, 0.01, 0.005, 0.002, 0.001, 10.0)
HEAVY = 1000000


def _t(ja, en):
    return en if get_language() == "English" else ja


# ---------------------------------------------------------------- FreeCAD から形を取り出す
def _rgb(color):
    return tuple(min(max(int(round(c * 255)), 0), 255) for c in color[:3])


def _face_color(faces, colors, face):
    """立体の中の面が、元の形の何番目の面かを探して、その色を返す"""
    for number, other in faces.get(face.hashCode(), ()):
        if other.isSame(face):
            return colors[number]
    return colors[0]


def make_meshes(obj, gap):
    """1つの物を、部品の一覧にする。1色の立体は、同じ色どうしを1つの部品にまとめる"""
    if getattr(obj, "Mesh", None) is not None:
        mesh, place = _mesh_of(obj)
        points, facets = mesh.Topology
        out = ThreeMF.Mesh(obj.Label)
        out.add([tuple(place.multVec(p)) for p in points], facets, _rgb(_colors(obj, 0)[0][0]))
        return [out]
    shape = _shape_of(obj)
    shape.tessellate(gap)                       # 先に全体を分けると、面どうしの境目がそろう
    colors = [_rgb(c) for c in _colors(obj, len(shape.Faces))[0]]
    faces = {}
    for number, face in enumerate(shape.Faces):
        faces.setdefault(face.hashCode(), []).append((number, face))
    plain, out = {}, []
    for body in shape.Solids or [shape]:
        each = [_face_color(faces, colors, f) for f in body.Faces]
        if len(set(each)) == 1:
            if each[0] not in plain:
                plain[each[0]] = ThreeMF.Mesh(obj.Label)
                out.append(plain[each[0]])
            mesh = plain[each[0]]
        else:
            mesh = ThreeMF.Mesh(obj.Label)
            out.append(mesh)
        for face, color in zip(body.Faces, each):
            points, facets = face.tessellate(gap)
            mesh.add([(p.x, p.y, p.z) for p in points], facets, color)
    out = [m for m in out if m.triangles]
    if len(out) > 1:
        for number, mesh in enumerate(out, 1):
            mesh.name = f"{obj.Label} {number}"
    return out


# ---------------------------------------------------------------- 画面
class Export3MFDialog(TranslatedDialog):
    def __init__(self, objects, parent=None):
        super(Export3MFDialog, self).__init__(parent)
        self.objects, self.cache, self.spins = objects, {}, {}
        self.setWindowTitle(_t("色分け3MFに書き出す", "Export a Multicolor 3MF"))
        self.resize(480, 560)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(
            f"<b>{_t('色と、フィラメント（AMSなど）の番号', 'Colors and filament (AMS) numbers')}</b>"))
        note = QtWidgets.QLabel(_t("同じ番号にすると、同じ色で印刷します。", "Use the same number to print in the same color."))
        note.setWordWrap(True)
        layout.addWidget(note)
        area = QtWidgets.QScrollArea()
        area.setWidgetResizable(True)
        inner = QtWidgets.QWidget()
        self.rows = QtWidgets.QFormLayout(inner)
        area.setWidget(inner)
        layout.addWidget(area, 1)

        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.combo_scale = QtWidgets.QComboBox()
        self.combo_scale.addItems([_t("そのまま（1/1）", "Actual size (1/1)")] + [
            f"1/{1 / s:g}" if s < 1 else _t(f"{s:g} 倍", f"{s:g} times") for s in SCALES[1:]])
        self.combo_scale.currentIndexChanged.connect(self.refresh)
        form.addRow(_t("大きさ:", "Size:"), self.combo_scale)
        self.combo_smooth = QtWidgets.QComboBox()
        self.combo_smooth.addItems([_t("軽い（0.2 mm）", "Light (0.2 mm)"), _t("標準（0.05 mm）", "Standard (0.05 mm)"),
                                    _t("なめらか（0.01 mm）", "Smooth (0.01 mm)")])
        self.combo_smooth.setCurrentIndex(1)
        self.combo_smooth.currentIndexChanged.connect(self.refresh)
        form.addRow(_t("曲面の細かさ:", "Curve quality:"), self.combo_smooth)
        self.chk_one = QtWidgets.QCheckBox(_t("位置関係を保つ（全部を1つの物にする）", "Keep the arrangement (export as one object)"))
        self.chk_one.setChecked(True)
        self.chk_one.setEnabled(len(objects) > 1)
        layout.addWidget(self.chk_one)
        self.lbl_info = QtWidgets.QLabel()
        self.lbl_info.setWordWrap(True)
        layout.addWidget(self.lbl_info)
        self.btn_ok = QtWidgets.QPushButton(_t("保存先を選んで書き出す", "Choose a file and export"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(self.btn_ok, 2)
        buttons.addWidget(btn_cancel, 1)
        layout.addLayout(buttons)
        self.refresh()

    def scale(self):
        return SCALES[self.combo_scale.currentIndex()]

    def groups(self):
        """[(名前, 部品の一覧), ...]"""
        gap = SMOOTH[self.combo_smooth.currentIndex()] / self.scale()
        if gap not in self.cache:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                self.cache[gap] = [(o.Label, make_meshes(o, gap)) for o in self.objects]
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        found = [(name, meshes) for name, meshes in self.cache[gap] if meshes]
        if self.chk_one.isChecked() and len(found) > 1:
            return [(found[0][0], [m for _, meshes in found for m in meshes])]
        return found

    def slots(self):
        return {color: spin.value() for color, spin in self.spins.items()}

    def refresh(self, *_args):
        notes = []
        try:
            meshes = [m for _, ms in self.groups() for m in ms]
        except Exception as e:
            FreeCAD.Console.PrintError(f"Export3MF: {e}\n")
            meshes = []
            notes.append(str(e))
        self.btn_ok.setEnabled(bool(meshes))
        if not meshes:
            self.lbl_info.setText("<br>".join([_t("書き出せる形がありません。", "There is nothing to export.")] + notes))
            return
        colors = ThreeMF.colors_of(meshes)
        for color in colors:
            if color not in self.spins:
                self._add_color(color, meshes)
        low, high = ThreeMF.bounds(meshes)
        size = [(b - a) * self.scale() for a, b in zip(low, high)]
        count = sum(len(m.triangles) for m in meshes)
        lines = [_t(f"印刷する大きさ: {size[0]:.1f} × {size[1]:.1f} × {size[2]:.1f} mm",
                    f"Printed size: {size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f} mm"),
                 _t(f"色 {len(colors)}　部品 {len(meshes)}　三角形 {count:,}",
                    f"Colors {len(colors)}   Parts {len(meshes)}   Triangles {count:,}")]
        broken = sorted({m.name for m in meshes if m.open_edges()})
        if broken:
            notes.append(_t("閉じていない所があり、うまく印刷できないかもしれません: ", "Not closed; it may not print well: ")
                         + _t("、", ", ").join(broken[:5]))
        if len(colors) > ThreeMF.MAX_SLOTS:
            notes.append(_t(f"色が {ThreeMF.MAX_SLOTS} より多いので、近い色は同じ番号にしてください。",
                            f"There are more than {ThreeMF.MAX_SLOTS} colors; give similar colors the same number."))
        if count > HEAVY:
            notes.append(_t("三角形が多いので、開くのに時間がかかります。", "There are many triangles; opening it takes time."))
        self.lbl_info.setText("<br>".join(lines + [f"<span style='color:#b34700;'>{n}</span>" for n in notes]))

    def _add_color(self, color, meshes):
        spin = QtWidgets.QSpinBox()
        spin.setRange(1, ThreeMF.MAX_SLOTS)
        spin.setValue(min(len(self.spins) + 1, ThreeMF.MAX_SLOTS))
        self.spins[color] = spin
        names = []
        for m in meshes:
            if color in m.colors and m.name not in names:
                names.append(m.name)
        text = _t("、", ", ").join(names[:2]) + (_t(" ほか", " ...") if len(names) > 2 else "")
        text = text.replace("&", "&amp;").replace("<", "&lt;")
        code = ThreeMF.hex_color(color)
        label = QtWidgets.QLabel(f"<span style='background-color:{code};'>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;</span> {code}　{text}")
        self.rows.addRow(label, spin)


# ---------------------------------------------------------------- コマンド
class Tool_Export3MF:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "export_3mf.png").replace("\\", "/"),
            "MenuText": "色分け3MFに書き出す",
            "ToolTip": "色を付けたモデルを、Bambu StudioやOrcaSlicerで多色印刷できる3MFにします",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        chosen = FreeCADGui.Selection.getSelection() if doc else []
        objects = collect(chosen)
        if not objects:
            QtWidgets.QMessageBox.information(None, _t("物を選んでください", "Select an object"), _t(
                "印刷したい物を選んでから、もう一度押してください。\nモデル一覧で、Ctrlキーを押しながら複数選べます。\n\n"
                "色は、物や面を右クリックして「外観」で付けます。",
                "Select what you want to print, then run this tool again.\nHold Ctrl to select several items.\n\n"
                "To set colors, right-click an object or a face and choose Appearance."))
            return
        dlg = Export3MFDialog(objects, parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        title = chosen[0].Label if len(chosen) == 1 else doc.Label
        start = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~")
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            None, _t("保存するファイル", "Save as"), os.path.join(start, file_name(title) + ".3mf"), "3MF (*.3mf)")
        if not path:
            return
        if not path.lower().endswith(".3mf"):
            path += ".3mf"
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("色分け3MFに書き出す", "Export a Multicolor 3MF"),
                          initial_text=_t("書き出しています...", "Exporting..."))
                groups = dlg.groups()
                used = {c for _, meshes in groups for m in meshes for c in m.colors}
                slots = {c: n for c, n in dlg.slots().items() if c in used}
                data = ThreeMF.write(groups, slots, title, dlg.scale())
                with open(path, "wb") as f:
                    f.write(data)
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            FreeCAD.Console.PrintError(f"Export3MF: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"書き出せませんでした。\n{e}", f"Could not export.\n{e}"))
            return
        lines = "\n".join(f"{n}: " + ", ".join(ThreeMF.hex_color(c) for c in slots if slots[c] == n)
                          for n in sorted(set(slots.values())))
        QtWidgets.QMessageBox.information(None, _t("書き出しました", "Exported"), _t(
            f"{path}\n\nフィラメントの番号と色\n{lines}\n\n"
            f"先に、Bambu Studio や OrcaSlicer でフィラメントを {max(slots.values())} 色並べてから、このファイルを画面に落としてください。\n"
            "「形だけを読み込む」という知らせが出ても、部品ごとの番号は入っています。",
            f"{path}\n\nFilament numbers and colors\n{lines}\n\n"
            f"First set up {max(slots.values())} filament(s) in Bambu Studio or OrcaSlicer, then drop this file onto its window.\n"
            "A notice about loading geometry only may appear; the filament numbers are still applied."))


FreeCADGui.addCommand("Ring_Export3MF", Tool_Export3MF())

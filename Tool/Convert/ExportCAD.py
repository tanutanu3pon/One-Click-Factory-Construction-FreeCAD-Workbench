# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ExportCAD.py
"""作った物を SolidWorks・Fusion 360・Rhinoceros・KiCad に渡す"""
import math
import os
import re
import shutil
import tempfile

import FreeCAD
import FreeCADGui
import Part

import Core.Progress as Progress
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Tool.Convert.ExportVR import collect, file_name


def _t(ja, en):
    return en if get_language() == "English" else ja


def _is_mesh(obj):
    return getattr(obj, "Mesh", None) is not None


def _global_shape(obj):
    shape = obj.Shape.copy()
    shape.Placement = obj.getGlobalPlacement() if hasattr(obj, "getGlobalPlacement") else obj.Placement
    return shape


def _baked_shape(obj, move):
    """位置を形そのものに焼き込む。相手のソフトや書き出しの設定で、位置が消えるのを防ぐ"""
    place = obj.getGlobalPlacement() if hasattr(obj, "getGlobalPlacement") else obj.Placement
    shape = obj.Shape.copy()
    shape.Placement = FreeCAD.Placement()
    shape.transformShape(FreeCAD.Placement(move, FreeCAD.Rotation()).multiply(place).toMatrix(), True)
    return shape


def _ascii(text, fallback):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_") or fallback


def problems_of(objects):
    """ほかのCADで立体として扱えないおそれのある物の一覧"""
    found = []
    for obj in objects:
        if _is_mesh(obj):
            continue
        shape = obj.Shape
        if not shape.Solids:
            found.append(_t(f"{obj.Label}: 立体ではなく、面だけの形です", f"{obj.Label}: surfaces only, not a solid"))
        elif not shape.isValid():
            found.append(_t(f"{obj.Label}: 形に不正な所があります", f"{obj.Label}: the shape has errors"))
    return found


# ---------------------------------------------------------------- STEP
def write_step(objects, path, center=False):
    """色と部品名を付けて STEP に書く。center なら、底面の中央を原点に移す"""
    move = FreeCAD.Vector(0, 0, 0)
    if center:
        box = FreeCAD.BoundBox()
        for obj in objects:
            box.add(_global_shape(obj).BoundBox)
        move = FreeCAD.Vector(-(box.XMin + box.XMax) / 2, -(box.YMin + box.YMax) / 2, -box.ZMin)
    items = []
    for number, obj in enumerate(objects, 1):
        view = getattr(obj, "ViewObject", None)
        items.append((_ascii(obj.Name, f"Part_{number}"), _baked_shape(obj, move),
                      tuple(getattr(view, "ShapeColor", None) or (0.8, 0.8, 0.8))[:3],
                      int(getattr(view, "Transparency", 0) or 0)))

    # 元の書類には触らず、一時的な書類に写してから書き出す（hidden にすると色が付かない）
    active = FreeCAD.ActiveDocument
    temp = FreeCAD.newDocument("CADExport", temp=True)
    folder = tempfile.mkdtemp(prefix="clickfactory_")
    try:
        copies = []
        for name, shape, color, clear in items:
            obj = temp.addObject("Part::Feature", name)
            obj.Shape = shape
            obj.Label = name                # 日本語の名前は、相手のソフトで文字化けすることがある
            view = getattr(obj, "ViewObject", None)
            if view is not None:
                view.ShapeColor = color
                view.Transparency = clear
            copies.append(obj)
        temp.recompute()
        draft = os.path.join(folder, "model.step")
        try:
            import ImportGui
            ImportGui.export(copies, draft)     # 色も一緒に書き出す
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"ExportCAD: {e}\n")
            Part.export(copies, draft)
        if not os.path.isfile(draft) or not os.path.getsize(draft):
            raise ValueError(_t("STEPファイルを書けませんでした。", "Could not write the STEP file."))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        shutil.move(draft, path)
    finally:
        FreeCAD.closeDocument(temp.Name)
        if active is not None:
            FreeCAD.setActiveDocument(active.Name)
        shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------- 基板の外形（DXF）
def bottom_edges(objects):
    """一番下の平らな面の輪郭（穴も含む）"""
    faces = []
    for obj in objects:
        for face in _global_shape(obj).Faces:
            box = face.BoundBox
            if box.ZLength < 1e-4 and face.Area > 1e-6:
                faces.append((box.ZMin, face))
    if not faces:
        return []
    low = min(z for z, _ in faces)
    return [e for z, face in faces if z - low < 1e-3 for e in face.Edges]


def edge_items(edge):
    """線を DXF の要素にする: ("LINE", 始点, 終点) / ("ARC", 中心, 半径, 始角, 終角) / ("CIRCLE", 中心, 半径)"""
    ends = [(v.Point.x, v.Point.y) for v in edge.Vertexes]
    curve = edge.Curve
    if isinstance(curve, Part.Circle):
        c, r = (curve.Center.x, curve.Center.y), curve.Radius
        if len(ends) < 2 or abs(edge.Length - 2 * math.pi * r) < r * 1e-6:
            return [("CIRCLE", c, r)]
        first, last = edge.ParameterRange
        middle = edge.valueAt((first + last) / 2)
        a, m, b = (math.degrees(math.atan2(p[1] - c[1], p[0] - c[0])) % 360
                   for p in (ends[0], (middle.x, middle.y), ends[1]))
        if (m - a) % 360 > (b - a) % 360:       # DXF の円弧は左回りと決まっている
            a, b = b, a
        return [("ARC", c, r, a, b)]
    if len(ends) == 2 and abs(math.dist(*ends) - edge.Length) <= edge.Length * 1e-7:
        return [("LINE", ends[0], ends[1])]
    points = [(p.x, p.y) for p in edge.discretize(Deflection=0.01)]
    return [("LINE", a, b) for a, b in zip(points, points[1:]) if a != b]


def outer_items(items):
    """となり合う面の境目（同じ線が2回出る所）を除く。残すと、基板がそこで切り分けられてしまう"""
    def _key(item):
        if item[0] == "LINE":
            return ("LINE",) + tuple(sorted(tuple(round(c, 4) + 0.0 for c in p) for p in item[1:]))
        return (item[0], tuple(round(c, 4) + 0.0 for c in item[1])) + tuple(round(c, 4) + 0.0 for c in item[2:])
    keys = [_key(i) for i in items]
    return [i for i, k in zip(items, keys) if keys.count(k) == 1] if len(items) < 3000 else items


def dxf_text(items):
    """R12 形式の DXF（ほとんどのソフトが読める）"""
    out = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$INSUNITS", "70", "4", "0", "ENDSEC",
           "0", "SECTION", "2", "ENTITIES"]
    for item in items:
        out += ["0", item[0], "8", "Edge_Cuts"]
        if item[0] == "LINE":
            (x1, y1), (x2, y2) = item[1:]
            pairs = ((10, x1), (20, y1), (30, 0), (11, x2), (21, y2), (31, 0))
        else:
            (x, y), r = item[1:3]
            pairs = ((10, x), (20, y), (30, 0), (40, r))
            if item[0] == "ARC":
                pairs += ((50, item[3]), (51, item[4]))
        for code, value in pairs:
            out += [str(code), f"{value:.6f}"]
    return "\n".join(out + ["0", "ENDSEC", "0", "EOF"]) + "\n"


# ---------------------------------------------------------------- 書き出し
GUIDE_JA = """■ {name}.step
SolidWorks:  「ファイル」→「開く」で、種類を STEP にして選びます。
Fusion 360:  「ファイル」→「開く」→「マイ コンピュータから開く」で選びます。
Rhinoceros:  「ファイル」→「インポート」で選びます（画面に落としても開けます）。
形・寸法・色が渡ります。作った手順は渡らないので、寸法の変更は FreeCAD で行い、書き出し直してください。
"""
GUIDE_EN = """* {name}.step
SolidWorks:  File > Open, choose the STEP file type.
Fusion 360:  File > Open > Open from my computer.
Rhinoceros:  File > Import, or drop the file onto the window.
Shape, size and color are kept. The modeling history is not, so change dimensions in FreeCAD and export again.
"""


def write_all(folder, name, objects, targets):
    """戻り値: (書いたファイルの一覧, 注意の一覧)"""
    shapes, meshes = [o for o in objects if not _is_mesh(o)], [o for o in objects if _is_mesh(o)]
    files, notes, guide = [], [], []
    os.makedirs(folder, exist_ok=True)

    def _path(*parts):
        path = os.path.join(folder, *parts)
        files.append(os.path.join(*parts))
        return path

    if "cad" in targets and shapes:
        write_step(shapes, _path(f"{name}.step"))
        guide.append(_t(GUIDE_JA, GUIDE_EN).format(name=name))
    if meshes:
        for number, obj in enumerate(meshes, 1):
            mesh = obj.Mesh.copy()
            mesh.Placement = obj.getGlobalPlacement() if hasattr(obj, "getGlobalPlacement") else obj.Placement
            mesh.write(_path(f"{_ascii(obj.Name, f'Mesh_{number}')}.stl"))
        notes.append(_t(f"メッシュ {len(meshes)} 個は STEP にできないので、STL で書き出しました。",
                        f"{len(meshes)} mesh object(s) cannot be STEP, so they were saved as STL."))
    if "kicad3d" in targets and shapes:
        write_step(shapes, _path("KiCad", f"{name}.step"), center=True)
        guide.append(_t(
            f"■ KiCad/{name}.step（部品の立体）\n"
            "フットプリントのプロパティを開き、「3Dモデル」に追加します。底面の中央が原点です。\n",
            f"* KiCad/{name}.step (3D model of a part)\n"
            "Open the footprint properties and add it under \"3D Models\". The origin is the center of the bottom.\n"))
    if "kicad2d" in targets and shapes:
        items = outer_items([i for e in bottom_edges(shapes) for i in edge_items(e)])
        if items:
            with open(_path("KiCad", f"{name}_outline.dxf"), "w", encoding="ascii", newline="\n") as f:
                f.write(dxf_text(items))
            guide.append(_t(
                f"■ KiCad/{name}_outline.dxf（基板の外形）\n"
                "基板エディターで「ファイル」→「インポート」→「グラフィックス」を選び、レイヤーを Edge.Cuts、\n"
                "単位をミリメートルにして読み込みます。一番下の平らな面の輪郭です。\n",
                f"* KiCad/{name}_outline.dxf (board outline)\n"
                "In the PCB editor choose File > Import > Graphics, set the layer to Edge.Cuts and the unit to mm.\n"
                "It is the outline of the lowest flat face.\n"))
        else:
            notes.append(_t("下に平らな面がないので、基板の外形は作れませんでした。",
                            "There is no flat face at the bottom, so no board outline was made."))
    if notes:
        guide.append("\n".join(notes) + "\n")
    with open(os.path.join(folder, "README.txt"), "w", encoding="utf-8-sig") as f:
        f.write("\n".join(guide))
    return files, notes


# ---------------------------------------------------------------- 画面
class ExportCADDialog(TranslatedDialog):
    def __init__(self, objects, parent=None):
        super(ExportCADDialog, self).__init__(parent)
        self.setWindowTitle(_t("ほかのCADに渡す", "Send to Another CAD"))
        self.resize(500, 320)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(_t(f"渡す部品: {len(objects)} 個", f"Parts to send: {len(objects)}")))
        layout.addWidget(QtWidgets.QLabel(f"<b>{_t('渡し先（いくつでも選べます）', 'Destinations (choose any)')}</b>"))
        self.targets = {}
        for key, label, on in (
            ("cad", _t("SolidWorks・Fusion 360・ライノセラス（STEP）", "SolidWorks, Fusion 360, Rhinoceros (STEP)"), True),
            ("kicad3d", _t("KiCad：部品の立体（STEP）", "KiCad: 3D model of a part (STEP)"), False),
            ("kicad2d", _t("KiCad：基板の外形（DXF、一番下の平らな面の輪郭）",
                           "KiCad: board outline (DXF of the lowest flat face)"), False),
        ):
            box = QtWidgets.QCheckBox(label)
            box.setChecked(on)
            box.toggled.connect(self.refresh)
            layout.addWidget(box)
            self.targets[key] = box
        lines = problems_of(objects)
        meshes = sum(_is_mesh(o) for o in objects)
        text = [_t("形・寸法・色が正確に渡ります。作った手順は渡りません。",
                   "Shape, size and color are kept exactly. The modeling history is not.")]
        if meshes:
            text.append(_t(f"メッシュ {meshes} 個は STL で書き出します。", f"{meshes} mesh object(s) will be saved as STL."))
        text += [f"<span style='color:#b34700;'>{x}</span>" for x in lines[:5]]
        info = QtWidgets.QLabel("<br>".join(text))
        info.setWordWrap(True)
        layout.addWidget(info)
        layout.addStretch(1)
        buttons = QtWidgets.QHBoxLayout()
        self.btn_ok = QtWidgets.QPushButton(_t("保存先を選んで書き出す", "Choose a folder and export"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        buttons.addWidget(self.btn_ok, 2)
        buttons.addWidget(btn_cancel, 1)
        layout.addLayout(buttons)

    def chosen(self):
        return [k for k, box in self.targets.items() if box.isChecked()]

    def refresh(self, *_args):
        self.btn_ok.setEnabled(bool(self.chosen()))


# ---------------------------------------------------------------- コマンド
class Tool_ExportCAD:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "export_cad.png").replace("\\", "/"),
            "MenuText": "ほかのCADに渡す",
            "ToolTip": "作った物を、SolidWorks・Fusion 360・ライノセラス・KiCadで開ける形で書き出します",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        chosen = FreeCADGui.Selection.getSelection() if doc else []
        objects = collect(chosen)
        if not objects:
            QtWidgets.QMessageBox.information(None, _t("物を選んでください", "Select an object"), _t(
                "渡したい物を選んでから、もう一度押してください。\n"
                "モデル一覧で、Ctrlキーを押しながら複数選べます。",
                "Select what you want to send, then run this tool again.\nHold Ctrl to select several items."))
            return
        dlg = ExportCADDialog(objects, parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        start = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~")
        parent = QtWidgets.QFileDialog.getExistingDirectory(
            None, _t("保存先のフォルダーを選ぶ", "Choose a folder"), start)
        if not parent:
            return
        title = file_name(chosen[0].Label if len(chosen) == 1 else doc.Label)
        folder, number = os.path.join(parent, f"{title}_CAD"), 2
        while os.path.exists(folder):           # 前に書き出した物は上書きしない
            folder, number = os.path.join(parent, f"{title}_CAD_{number}"), number + 1
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("ほかのCADに渡す", "Send to Another CAD"),
                          initial_text=_t("書き出しています...", "Exporting..."))
                files, notes = write_all(folder, _ascii(title, "model"), objects, dlg.chosen())
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportCAD: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"書き出せませんでした。\n{e}", f"Could not export.\n{e}"))
            return
        QtWidgets.QMessageBox.information(None, _t("書き出しました", "Exported"), "\n".join(
            [folder, ""] + [_t("・", "- ") + f for f in files] + ([""] + notes if notes else [])
            + ["", _t("開き方は README.txt に書いてあります。", "See README.txt for how to open the files.")]))
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder))


FreeCADGui.addCommand("Ring_ExportCAD", Tool_ExportCAD())

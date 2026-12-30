# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ExportVR.py
"""作った物を VRChat・cluster・Resonite・Quest のブラウザー用に書き出す"""
import os
import re

import FreeCAD
import FreeCADGui

import Core.Progress as Progress
import Core.VRExport as VRExport
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets

CLUSTER_TRIANGLES, CLUSTER_MESHES, CLUSTER_MATERIALS, CLUSTER_SIZE = 5000, 8, 8, 4.0
HEAVY = 200000          # これを超えたら、重いことを知らせる
FINENESS = (150.0, 600.0, 2500.0)       # 全体の大きさ ÷ この値 = 曲面のずれの上限
SCALES = (1.0, 10.0, 0.1, 0.02, 0.01, 1000.0)


def _t(ja, en):
    return en if get_language() == "English" else ja


# ---------------------------------------------------------------- FreeCAD から形を取り出す
def collect(objects):
    """選んだ物（入れ物なら中身）のうち、形のある物の一覧"""
    found, seen = [], set()

    def _visible(obj):
        view = getattr(obj, "ViewObject", None)
        return view is None or bool(getattr(view, "Visibility", True))

    def _add(obj, chosen, depth=0):
        if obj is None or obj.Name in seen or depth > 10:
            return
        seen.add(obj.Name)
        if not chosen and not _visible(obj):
            return                              # 入れ物の中で隠してある物は出さない
        kind = getattr(obj, "TypeId", "")
        children = getattr(obj, "Group", None)
        if children is not None and not kind.startswith("PartDesign::Body"):
            for child in children:
                _add(child, False, depth + 1)
            return
        if getattr(obj, "Mesh", None) is not None and obj.Mesh.CountFacets:
            found.append(obj)
            return
        shape = getattr(obj, "Shape", None)
        if shape is not None and not shape.isNull() and shape.Faces:
            found.append(obj)

    for obj in objects:
        _add(obj, True)
    return found


def _colors(obj, faces):
    """(面ごとの色の一覧, 不透明度)"""
    view = getattr(obj, "ViewObject", None)
    base = tuple(getattr(view, "ShapeColor", None) or (0.8, 0.8, 0.8))[:3]
    alpha = 1.0 - float(getattr(view, "Transparency", 0) or 0) / 100.0
    each = list(getattr(view, "DiffuseColor", None) or [])
    if faces and len(each) == faces and faces > 1:
        return [tuple(c)[:3] for c in each], alpha
    return [base] * max(faces, 1), alpha


SURFACES = {                    # 名前: (金属感, ざらつき, 不透明度)。None は元のまま
    "plain": (0.0, 0.6, None), "plastic": (0.0, 0.35, None), "metal": (1.0, 0.3, 1.0),
    "glass": (0.0, 0.05, 0.3), "stone": (0.0, 0.95, 1.0),
}


def total_size(objects):
    box = FreeCAD.BoundBox()
    for obj in objects:
        if getattr(obj, "Mesh", None) is not None:
            box.add(_mesh_of(obj)[0].BoundBox)
        else:
            box.add(_shape_of(obj).BoundBox)
    return max(box.DiagonalLength, 1e-6)


def _place_of(obj):
    return obj.getGlobalPlacement() if hasattr(obj, "getGlobalPlacement") else obj.Placement


def _shape_of(obj):
    shape = obj.Shape.copy()
    shape.Placement = _place_of(obj)
    return shape


def _mesh_of(obj):
    """(位置を戻したメッシュ, 位置)"""
    mesh = obj.Mesh.copy()
    mesh.Placement = FreeCAD.Placement()
    return mesh, _place_of(obj)


def make_pieces(objects, fineness, surface, step=None, gap=None):
    """形を三角形にする。戻り値は VRExport.Piece の一覧（mm、z が上）"""
    gap = gap or max(total_size(objects) / FINENESS[fineness], 1e-4)
    metal, rough, fixed = SURFACES[surface]
    pieces = []
    for number, obj in enumerate(objects):
        by_color = {}

        def _piece(color, alpha):
            alpha = alpha if fixed is None else (min(fixed, alpha) if fixed < 1 else 1.0)
            material = VRExport.Material(color, alpha, metal, rough)
            if material.key() not in by_color:
                by_color[material.key()] = VRExport.Piece(obj.Label, material)
            return by_color[material.key()]

        if getattr(obj, "Mesh", None) is not None:
            mesh, place = _mesh_of(obj)
            limit = (5000, 30000, 0)[fineness]
            if limit and mesh.CountFacets > limit:
                try:                            # 細かすぎるメッシュは、形を保ちながら減らす
                    mesh.decimate(gap, 1.0 - float(limit) / mesh.CountFacets)
                except Exception as e:
                    FreeCAD.Console.PrintWarning(f"ExportVR: {obj.Label}: {e}\n")
            points, facets = mesh.Topology
            points = [place.multVec(p) for p in points]
            colors, alpha = _colors(obj, 0)
            _piece(colors[0], alpha).add_group([(p.x, p.y, p.z) for p in points], facets, crease=35)
        else:
            shape = _shape_of(obj)
            shape.tessellate(gap)               # 先に全体を分けると、面どうしの境目にすき間ができない
            colors, alpha = _colors(obj, len(shape.Faces))
            for face, color in zip(shape.Faces, colors):
                points, facets = face.tessellate(gap)
                _piece(color, alpha).add_group([(p.x, p.y, p.z) for p in points], facets)
        pieces += [p for p in by_color.values() if p.triangles]
        if step:
            step(number + 1)
    return pieces


# ---------------------------------------------------------------- 書き出し
def file_name(text):
    return re.sub(r'[\\/:*?"<>|\s]+', "_", text).strip("._")[:60] or "model"


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if isinstance(data, bytes):
        with open(path, "wb") as f:
            f.write(data)
    else:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(data)


def cluster_problems(pieces):
    """cluster のクラフトアイテムの条件に合わない点の一覧"""
    low, high = VRExport.bounds(pieces)
    size = max(b - a for a, b in zip(low, high))
    found = []
    if size > CLUSTER_SIZE:
        found.append(_t(f"大きさが {size:.1f} m あります（{CLUSTER_SIZE:g} m まで）",
                        f"It is {size:.1f} m in size (limit {CLUSTER_SIZE:g} m)"))
    if len(pieces) > CLUSTER_MESHES:
        found.append(_t(f"三角形が {VRExport.count(pieces):,} 個、部品が {len(pieces)} 個あります"
                        f"（1部品 {CLUSTER_TRIANGLES:,} 個 × {CLUSTER_MESHES} 部品まで）",
                        f"It has {VRExport.count(pieces):,} triangles in {len(pieces)} meshes "
                        f"(limit {CLUSTER_MESHES} meshes of {CLUSTER_TRIANGLES:,})"))
    if len({p.material.key() for p in pieces}) > CLUSTER_MATERIALS:
        found.append(_t(f"色の種類が多すぎます（{CLUSTER_MATERIALS} 種類まで）",
                        f"Too many colors (limit {CLUSTER_MATERIALS})"))
    return found


def write_all(folder, name, title, pieces, targets):
    """pieces は VR の座標（m、y が上）。戻り値: [(行き先, フォルダー, 注意の一覧), ...]"""
    results = []
    unity = _t(
        "Unity で開いた VRChat（または cluster）のプロジェクトの Assets に、このフォルダーごと入れてください。\n"
        "大きさは 1 = 1 m です。そのまま置けば実物の大きさになります。\n"
        "歩いてぶつかるようにするには、置いた物に Mesh Collider を付けます。\n",
        "Drop this whole folder into Assets of your VRChat (or cluster) Unity project.\n"
        "The scale is 1 = 1 m, so the model appears at its real size.\n"
        "Add a Mesh Collider if people should be able to walk on it.\n")
    if "vrchat" in targets:
        where = os.path.join(folder, "VRChat")
        body, mtl = VRExport.obj(pieces, f"{name}.mtl")
        _write(os.path.join(where, f"{name}.obj"), body)
        _write(os.path.join(where, f"{name}.mtl"), mtl)
        _write(os.path.join(where, "README.txt"), "\ufeff" + unity)
        results.append(("VRChat", where, []))
    if "cluster" in targets:
        where = os.path.join(folder, "cluster")
        light = VRExport.merge(pieces, CLUSTER_TRIANGLES)
        problems = cluster_problems(light)
        body, mtl = VRExport.obj(light, f"{name}.mtl")
        _write(os.path.join(where, f"{name}.obj"), body)
        _write(os.path.join(where, f"{name}.mtl"), mtl)
        _write(os.path.join(where, f"{name}.glb"), VRExport.glb(light, title))
        text = unity + _t(
            "\nクラフトアイテムにするときは、Cluster Creator Kit で Item を付けてアップロードします。\n",
            "\nTo make a craft item, add an Item component with Cluster Creator Kit and upload it.\n")
        if problems:
            text += _t("\nクラフトアイテムの条件に合わない点（ワールドの部品としては使えます）:\n",
                       "\nNot suitable as a craft item (it can still be used inside a world):\n")
            text += "".join(f"- {p}\n" for p in problems)
        _write(os.path.join(where, "README.txt"), "\ufeff" + text)
        results.append(("cluster", where, problems))
    if "resonite" in targets:
        where = os.path.join(folder, "Resonite")
        _write(os.path.join(where, f"{name}.glb"), VRExport.glb(pieces, title))
        _write(os.path.join(where, "README.txt"), "\ufeff" + _t(
            "Resonite の画面に .glb ファイルを落としてください。\n"
            "読み込みの画面では「3D Model」を選び、大きさはメートル（Meters）にします。\n",
            "Drop the .glb file onto the Resonite window.\n"
            "Choose \"3D Model\" in the import dialog and use meters for the scale.\n"))
        results.append(("Resonite", where, []))
    if "browser" in targets:
        where = os.path.join(folder, "Quest_Browser")
        base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        with open(os.path.join(base, "web", "vr_viewer.html"), encoding="utf-8") as f:
            template = f.read()
        _write(os.path.join(where, "index.html"), VRExport.html(pieces, title, template, get_language() == "English"))
        _write(os.path.join(where, "README.txt"), "\ufeff" + _t(
            "index.html をダブルクリックすると、パソコンのブラウザーで見られます。\n\n"
            "Quest で VR にするには、index.html を https:// で始まるページに置きます。\n"
            "GitHub Pages を使う場合: 公開リポジトリに index.html を入れ、Settings → Pages で公開し、\n"
            "表示されたアドレスを Quest のブラウザーで開いて「VRで見る」を押します。\n"
            "※公開すると、アドレスを知っている人は誰でも見られます。\n",
            "Double-click index.html to view it in a desktop browser.\n\n"
            "For VR on Quest, put index.html on a page that starts with https://.\n"
            "With GitHub Pages: add index.html to a public repository, turn on Settings > Pages,\n"
            "then open the address in the Quest browser and press \"Enter VR\".\n"
            "Anyone who knows the address can see the page.\n"))
        results.append((_t("Questのブラウザー", "Quest browser"), where, []))
    return results


# ---------------------------------------------------------------- 画面
class ExportVRDialog(TranslatedDialog):
    def __init__(self, objects, parent=None):
        super(ExportVRDialog, self).__init__(parent)
        self.objects = objects
        self.cache = {}
        self.setWindowTitle(_t("VRに書き出す", "Export to VR"))
        self.resize(500, 520)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(_t(f"書き出す部品: {len(objects)} 個", f"Parts to export: {len(objects)}")))

        layout.addWidget(QtWidgets.QLabel(f"<b>{_t('行き先（いくつでも選べます）', 'Destinations (choose any)')}</b>"))
        self.targets = {}
        for key, label in (
            ("vrchat", _t("VRChat（Unity 用の OBJ）", "VRChat (OBJ for Unity)")),
            ("cluster", _t("cluster（OBJ と GLB、軽い形に整理）", "cluster (OBJ and GLB, tidied up)")),
            ("resonite", _t("Resonite（GLB）", "Resonite (GLB)")),
            ("browser", _t("Questのブラウザー（HTML 1つ。パソコンでも見られます）",
                           "Quest browser (one HTML file, also works on a PC)")),
        ):
            box = QtWidgets.QCheckBox(label)
            box.setChecked(True)
            box.toggled.connect(self.refresh)
            layout.addWidget(box)
            self.targets[key] = box

        form = QtWidgets.QFormLayout()
        layout.addLayout(form)

        def _combo(label, items, current=0):
            box = QtWidgets.QComboBox()
            box.addItems(items)
            box.setCurrentIndex(current)
            box.currentIndexChanged.connect(self.refresh)
            form.addRow(label, box)
            return box

        self.combo_scale = _combo(_t("大きさ:", "Size:"), [
            _t("実物大", "Real size"), _t("10倍（指輪など小さな物）", "10x (rings and small items)"),
            _t("1/10", "1/10"), _t("1/50", "1/50"), _t("1/100", "1/100"),
            _t("1000倍（1 mm = 1 m の図面で作った物）", "1000x (made from a 1 mm = 1 m drawing)"),
        ])
        self.combo_fine = _combo(_t("きれいさ:", "Quality:"), [
            _t("軽い", "Light"), _t("標準", "Standard"), _t("きれい（重い）", "Fine (heavy)")], 1)
        self.surfaces = ("plain", "plastic", "metal", "glass", "stone")
        self.combo_surface = _combo(_t("材質:", "Material:"), [
            _t("今の色のまま", "Keep current look"), _t("プラスチック", "Plastic"), _t("金属", "Metal"),
            _t("ガラス", "Glass"), _t("コンクリート・石", "Concrete / stone")])
        self.chk_stand = QtWidgets.QCheckBox(_t("置いたときに床に立つようにする（足元の中央が原点）",
                                                "Stand on the floor (origin at the bottom center)"))
        self.chk_stand.setChecked(True)
        form.addRow("", self.chk_stand)

        self.lbl_info = QtWidgets.QLabel()
        self.lbl_info.setWordWrap(True)
        layout.addWidget(self.lbl_info)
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
        self.refresh()

    def chosen(self):
        return [k for k, box in self.targets.items() if box.isChecked()]

    def pieces(self):
        """今の設定での形（VR の座標）。きれいさと材質が同じなら計算し直さない"""
        key = (self.combo_fine.currentIndex(), self.surfaces[self.combo_surface.currentIndex()])
        if key not in self.cache:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                self.cache[key] = make_pieces(self.objects, *key)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        return VRExport.to_vr(self.cache[key], SCALES[self.combo_scale.currentIndex()], self.chk_stand.isChecked())

    def refresh(self, *_args):
        try:
            pieces = self.pieces()
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportVR: {e}\n")
            pieces = []
        if not pieces:
            self.lbl_info.setText(_t("この形は三角形に変換できませんでした。", "This shape could not be converted."))
            self.btn_ok.setEnabled(False)
            return
        low, high = VRExport.bounds(pieces)
        w, h, d = (b - a for a, b in zip(low, high))
        n = VRExport.count(pieces)
        lines = [_t(f"VRでの大きさ: 幅 {w:.3g} × 奥行 {d:.3g} × 高さ {h:.3g} m", f"Size in VR: {w:.3g} x {d:.3g} x {h:.3g} m (W x D x H)"),
                 _t(f"三角形の数: {n:,}", f"Triangles: {n:,}")]
        notes = []
        if max(w, h, d) < 0.05:
            notes.append(_t("とても小さいです。見やすくするなら「10倍」を選んでください。",
                            "This is very small. Choose 10x to make it easier to see."))
        if n > HEAVY:
            notes.append(_t("三角形が多く、VRで動きが重くなるかもしれません。「軽い」を試してください。",
                            "Many triangles: it may be slow in VR. Try Light."))
        if self.targets["cluster"].isChecked():
            problems = cluster_problems(VRExport.merge(pieces, CLUSTER_TRIANGLES))
            if problems:
                notes.append(_t("clusterのクラフトアイテムには使えません: ", "Not usable as a cluster craft item: ")
                             + _t("、", "; ").join(problems))
        self.lbl_info.setText("<br>".join(lines + [f"<span style='color:#b34700;'>{x}</span>" for x in notes]))
        self.btn_ok.setEnabled(bool(self.chosen()))


# ---------------------------------------------------------------- コマンド
class Tool_ExportVR:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "export_vr.png").replace("\\", "/"),
            "MenuText": "VRに書き出す",
            "ToolTip": "作った物を、VRChat・cluster・Resonite・Questのブラウザーで使える形に変換します",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        chosen = FreeCADGui.Selection.getSelection() if doc else []
        objects = collect(chosen)
        if not objects:
            QtWidgets.QMessageBox.information(None, _t("物を選んでください", "Select an object"), _t(
                "VRに持っていきたい物を選んでから、もう一度押してください。\n"
                "モデル一覧で、Ctrlキーを押しながら複数選べます。Partなどの入れ物を選ぶと、中身を全部書き出します。",
                "Select what you want to take into VR, then run this tool again.\n"
                "Hold Ctrl to select several items. Selecting a Part exports everything inside it."))
            return
        dlg = ExportVRDialog(objects, parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        start = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~")
        parent = QtWidgets.QFileDialog.getExistingDirectory(
            None, _t("保存先のフォルダーを選ぶ", "Choose a folder"), start)
        if not parent:
            return
        title = chosen[0].Label if len(chosen) == 1 else doc.Label
        name = file_name(title)
        ascii_name = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "model"
        folder, number = os.path.join(parent, f"{name}_VR"), 2
        while os.path.exists(folder):           # 前に書き出した物は上書きしない
            folder, number = os.path.join(parent, f"{name}_VR_{number}"), number + 1
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("VRに書き出す", "Export to VR"), initial_text=_t("変換しています...", "Converting..."))
                pieces = dlg.pieces()
                bar.update(40, _t("ファイルを書いています...", "Writing the files..."))
                results = write_all(folder, ascii_name, title, pieces, dlg.chosen())
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportVR: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"書き出せませんでした。\n{e}", f"Could not export.\n{e}"))
            return
        QtWidgets.QMessageBox.information(None, _t("書き出しました", "Exported"), _t(
            f"{folder}\n\n" + "\n".join(f"・{r[0]}" + ("（注意あり）" if r[2] else "") for r in results)
            + "\n\n使い方は、それぞれのフォルダーの README.txt に書いてあります。",
            f"{folder}\n\n" + "\n".join(f"- {r[0]}" + (" (see note)" if r[2] else "") for r in results)
            + "\n\nSee README.txt in each folder for how to use the files."))
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder))


FreeCADGui.addCommand("Ring_ExportVR", Tool_ExportVR())

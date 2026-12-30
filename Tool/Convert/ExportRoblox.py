# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ExportRoblox.py
"""作った物を、Roblox Studio で読み込める GLB にする"""
import os
import re

import FreeCAD
import FreeCADGui
import numpy as np

import Core.Progress as Progress
import Core.RobloxFile as RobloxFile
import Core.VRExport as VRExport
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Tool.Convert.ExportVR import FINENESS, _colors, _mesh_of, _shape_of, collect, file_name, total_size

HEAVY = 100000              # これを超えたら、重いことを知らせる


def _t(ja, en):
    return en if get_language() == "English" else ja


# ---------------------------------------------------------------- FreeCAD から形を取り出す
def make_meshes(objects, fineness, gap=None):
    """戻り値: ([RobloxFile.Mesh（mm・z が上）, ...], 閉じていない物の名前)"""
    gap = gap or max(total_size(objects) / FINENESS[fineness], 1e-4)
    found, loose = [], []
    for obj in objects:
        groups = []                             # [(点, 三角形, 色, 折り目の角度), ...]
        if getattr(obj, "Mesh", None) is not None:
            mesh, place = _mesh_of(obj)
            colors, alpha = _colors(obj, 0)
            each = [tuple(c)[:3] for c in (getattr(obj, "FaceColors", None) or [])]     # 三角形ごとの色
            if len(each) != mesh.CountFacets:
                each = None
            limit = (5000, 30000, 0)[fineness]
            if limit and mesh.CountFacets > limit and each is None:
                try:                            # 細かすぎるメッシュは、形を保ちながら減らす
                    mesh.decimate(gap, 1.0 - float(limit) / mesh.CountFacets)
                except Exception as e:
                    FreeCAD.Console.PrintWarning(f"ExportRoblox: {obj.Label}: {e}\n")
            points, facets = mesh.Topology
            points = [tuple(place.multVec(p)) for p in points]
            by_color = {}
            for i, facet in enumerate(facets):
                by_color.setdefault(each[i] if each else colors[0], []).append(facet)
            groups = [(points, rows, color, 35) for color, rows in by_color.items()]
            closed = bool(mesh.isSolid())
        else:
            shape = _shape_of(obj)
            shape.tessellate(gap)               # 先に全体を分けると、面どうしの境目にすき間ができない
            colors, alpha = _colors(obj, len(shape.Faces))
            for face, color in zip(shape.Faces, colors):
                points, facets = face.tessellate(gap)
                groups.append(([(p.x, p.y, p.z) for p in points], facets, color, None))
            closed = bool(shape.Solids)
        parts = []
        for points, facets, color, crease in groups:
            piece = VRExport.Piece(obj.Label, None)
            piece.add_group(points, facets, crease=crease)
            if piece.triangles:
                parts.append(RobloxFile.Mesh(obj.Label, piece.positions, piece.normals,
                                             [color] * len(piece.positions), piece.triangles, alpha < 0.7))
        if parts:
            whole = RobloxFile.join(parts, obj.Label)
            if whole.glass:
                whole.name = f"Glass_{whole.name}"
            found.append(whole)
            if closed:
                RobloxFile.face_out(whole)
            else:
                loose.append(obj.Label)
    return found, loose


# ---------------------------------------------------------------- 書き出し
def write_all(folder, name, title, meshes, size, loose):
    os.makedirs(folder)
    data = RobloxFile.glb(meshes, title)
    with open(os.path.join(folder, f"{name}.glb"), "wb") as f:
        f.write(data)
    w, d, h = size
    glass = any(m.glass for m in meshes)
    text = _t(
        "■ 入れ方\n"
        "1. Roblox Studio で作品を開き、「File」→「Import」（Ctrl+M）を押します。\n"
        f"2. {name}.glb を選びます。\n"
        "3. 次の設定を確かめます。\n"
        "   ・Scale Unit: Stud（初めの設定のまま。大きさは、もうスタッドに直してあります）\n"
        "   ・Anchored: オン（重力で落ちないように固定します。動かしたい物はオフ）\n"
        f"4. 大きさが、幅 {w:.1f} × 高さ {h:.1f} × 奥行 {d:.1f} スタッドになっていれば、「Import」を押します。\n\n"
        "■ 穴やくぼみに入れないとき\n"
        "  物を選び、「Properties」の CollisionFidelity を PreciseConvexDecomposition にします。\n",
        "* How to import\n"
        "1. Open your place in Roblox Studio and choose File > Import (Ctrl+M).\n"
        f"2. Select {name}.glb.\n"
        "3. Check these settings:\n"
        "   - Scale Unit: Stud (the default; the file is already in studs)\n"
        "   - Anchored: on (keeps the model from falling; turn it off for things that should move)\n"
        f"4. If the size reads about {w:.1f} wide x {h:.1f} high x {d:.1f} deep in studs, press Import.\n\n"
        "* If players cannot enter holes or hollows\n"
        "  Select the part and set CollisionFidelity to PreciseConvexDecomposition in Properties.\n")
    if glass:
        text += _t(
            "\n■ ガラスを透けさせる\n"
            "  名前が Glass_ で始まる部品が、透ける物です。\n"
            "  読み込んだ物を選び、下の1行を「Command Bar」（View メニュー）に貼って Enter を押します。\n"
            "  （全部の部品の固定も、一緒にオンになります）\n\n",
            "\n* To make glass see-through\n"
            "  Parts whose names start with Glass_ are transparent ones.\n"
            "  Select the imported model, paste this line into the Command Bar (View menu) and press Enter.\n"
            "  (It also anchors every part.)\n\n") + RobloxFile.COMMAND + "\n"
    if loose:
        text += _t("\n■ 裏側が見えないとき\n  次の物は厚みのない面です。読み込みの画面で、Make Double Sided をオンにします。\n",
                   "\n* If the back side is invisible\n  These are surfaces without thickness. Turn on Make Double Sided when importing.\n")
        text += "".join(f"  - {n}\n" for n in loose)
    text += _t("\nこれは Roblox の公式製品ではありません。Roblox Corporation の承認や提携はありません。\n",
               "\nNOT AN OFFICIAL ROBLOX PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH ROBLOX CORPORATION.\n")
    with open(os.path.join(folder, "README.txt"), "w", encoding="utf-8-sig") as f:
        f.write(text)


# ---------------------------------------------------------------- 画面
class ExportRobloxDialog(TranslatedDialog):
    def __init__(self, objects, parent=None):
        super(ExportRobloxDialog, self).__init__(parent)
        self.setWindowTitle(_t("Robloxに書き出す", "Export to Roblox"))
        self.resize(480, 380)
        self.objects = objects
        self.cache = {}
        self.meshes, self.size, self.loose = [], (0.0, 0.0, 0.0), []
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(_t(f"書き出す部品: {len(objects)} 個", f"Parts to export: {len(objects)}")))
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.combo_size = QtWidgets.QComboBox()
        self.combo_size.addItems([_t("実物大（28 cm = 1 スタッド）", "Real size (28 cm = 1 stud)"),
                                  _t("いちばん長い所の長さで決める", "Set the longest side"),
                                  _t("実物大（1 mm = 1 m の図面で作った物）", "Real size (made from a 1 mm = 1 m drawing)")])
        form.addRow(_t("大きさ:", "Size:"), self.combo_size)
        self.spin = QtWidgets.QDoubleSpinBox()
        self.spin.setRange(0.5, 10000.0)
        self.spin.setDecimals(1)
        self.spin.setValue(10.0)
        self.spin.setKeyboardTracking(False)
        self.spin.setSuffix(_t(" スタッド", " studs"))
        form.addRow(_t("長い所:", "Longest side:"), self.spin)
        self.combo_fine = QtWidgets.QComboBox()
        self.combo_fine.addItems([_t("軽い", "Light"), _t("標準", "Standard"), _t("きれい（重い）", "Fine (heavy)")])
        self.combo_fine.setCurrentIndex(1)
        form.addRow(_t("きれいさ:", "Quality:"), self.combo_fine)
        self.chk_join = QtWidgets.QCheckBox(_t("部品を1つにまとめる", "Join the parts into one"))
        self.chk_join.setEnabled(len(objects) > 1)
        form.addRow("", self.chk_join)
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

        if self.longest() < 280.0:              # 小物は、実物大だと見えないほど小さい
            self.combo_size.setCurrentIndex(1)
        self.combo_size.currentIndexChanged.connect(self.refresh)
        self.spin.valueChanged.connect(self.refresh)
        self.combo_fine.currentIndexChanged.connect(self.refresh)
        self.chk_join.toggled.connect(self.refresh)
        self.refresh()

    def raw(self):
        """今のきれいさでの形（mm）。同じきれいさなら計算し直さない"""
        key = self.combo_fine.currentIndex()
        if key not in self.cache:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                self.cache[key] = make_meshes(self.objects, key)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        return self.cache[key]

    def longest(self):
        meshes = self.raw()[0]
        if not meshes:
            return 0.0
        return float(np.ptp(np.concatenate([m.points for m in meshes]), axis=0).max())

    def refresh(self, *_args):
        way = self.combo_size.currentIndex()
        self.spin.setEnabled(way == 1)
        self.meshes = []
        try:
            meshes, self.loose = self.raw()
            if meshes:
                scale = (1.0, self.spin.value() * RobloxFile.STUD / max(self.longest(), 1e-9), 1000.0)[way]
                meshes = RobloxFile.to_studs(meshes, scale)
                if self.chk_join.isChecked():
                    meshes = [RobloxFile.join(some, name) for name, some in (
                        ("Model", [m for m in meshes if not m.glass]), ("Glass_Model", [m for m in meshes if m.glass]))
                        if some]
                self.meshes = [part for m in meshes for part in RobloxFile.split(m)]
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportRoblox: {e}\n")
        if not self.meshes:
            self.lbl_info.setText(_t("この形は三角形に変換できませんでした。", "This shape could not be converted."))
            self.btn_ok.setEnabled(False)
            return
        every = np.concatenate([m.points for m in self.meshes])
        w, h, d = (float(v) for v in np.ptp(every, axis=0))
        self.size = (w, d, h)
        n = sum(len(m.triangles) for m in self.meshes)
        meter = RobloxFile.STUD / 1000.0
        lines = [_t(f"<b>幅 {w:.1f} × 奥行 {d:.1f} × 高さ {h:.1f} スタッド</b>（{w * meter:.2f} × {d * meter:.2f} × {h * meter:.2f} m）",
                    f"<b>{w:.1f} wide x {d:.1f} deep x {h:.1f} high in studs</b> "
                    f"({w * meter:.2f} x {d * meter:.2f} x {h * meter:.2f} m)"),
                 _t(f"三角形: {n:,} 個、Robloxでの部品: {len(self.meshes)} 個", f"{n:,} triangles in {len(self.meshes)} Roblox parts")]
        notes, good = [], True
        if max(float(np.ptp(m.points, axis=0).max()) for m in self.meshes) > RobloxFile.PART_SIZE:
            good = False
            notes.append(_t(f"1つの部品が {RobloxFile.PART_SIZE:,.0f} スタッドを超えています。小さくするか、部品を分けてください。",
                            f"A part is longer than {RobloxFile.PART_SIZE:,.0f} studs. Make it smaller or divide it."))
        if max(w, d, h) < 1.0:
            notes.append(_t("とても小さいです。「いちばん長い所の長さで決める」で大きくできます。",
                            "This is very small. Use \"Set the longest side\" to enlarge it."))
        if n > HEAVY:
            notes.append(_t("三角形が多く、スマホでは重くなるかもしれません。「軽い」を試してください。",
                            "Many triangles: it may be slow on phones. Try Light."))
        if any(m.glass for m in self.meshes):
            notes.append(_t("透ける物は、読み込んだ後に1行の命令で透けさせます（README.txt に書きます）。",
                            "Glass becomes see-through with one command after importing (see README.txt)."))
        if self.loose:
            notes.append(_t("厚みのない面があり、裏側が見えません: ", "Surfaces without thickness are invisible from behind: ")
                         + _t("、", ", ").join(self.loose[:5]))
        self.lbl_info.setText("<br>".join(lines + [f"<span style='color:#b34700;'>{x}</span>" for x in notes]))
        self.btn_ok.setEnabled(good)


# ---------------------------------------------------------------- コマンド
class Tool_ExportRoblox:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "export_roblox.png").replace("\\", "/"),
            "MenuText": "Robloxに書き出す",
            "ToolTip": "作った物を、色と大きさを合わせて、Roblox Studioで読み込めるファイル（GLB）にします",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        chosen = FreeCADGui.Selection.getSelection() if doc else []
        objects = collect(chosen)
        if not objects:
            QtWidgets.QMessageBox.information(None, _t("物を選んでください", "Select an object"), _t(
                "Robloxに持っていきたい物を選んでから、もう一度押してください。\n"
                "モデル一覧で、Ctrlキーを押しながら複数選べます。",
                "Select what you want to take into Roblox, then run this tool again.\nHold Ctrl to select several items."))
            return
        try:
            dlg = ExportRobloxDialog(objects, parent=FreeCADGui.getMainWindow())
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportRoblox: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"この形は変換できませんでした。\n{e}", f"This shape could not be converted.\n{e}"))
            return
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted or not dlg.meshes:
            return
        start = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~")
        parent = QtWidgets.QFileDialog.getExistingDirectory(
            None, _t("保存先のフォルダーを選ぶ", "Choose a folder"), start)
        if not parent:
            return
        title = chosen[0].Label if len(chosen) == 1 else doc.Label
        base = file_name(title)
        name = re.sub(r"[^A-Za-z0-9_-]+", "_", base).strip("_") or "model"
        folder, number = os.path.join(parent, f"{base}_Roblox"), 2
        while os.path.exists(folder):           # 前に書き出した物は上書きしない
            folder, number = os.path.join(parent, f"{base}_Roblox_{number}"), number + 1
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("Robloxに書き出す", "Export to Roblox"),
                          initial_text=_t("書き出しています...", "Exporting..."))
                write_all(folder, name, title, dlg.meshes, dlg.size, dlg.loose)
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportRoblox: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"書き出せませんでした。\n{e}", f"Could not export.\n{e}"))
            return
        QtWidgets.QMessageBox.information(None, _t("書き出しました", "Exported"), _t(
            f"{folder}\n\nRoblox Studio の「File」→「Import」で {name}.glb を選びます。\nくわしくは README.txt に書いてあります。",
            f"{folder}\n\nIn Roblox Studio choose File > Import and select {name}.glb.\nSee README.txt for details."))
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder))


FreeCADGui.addCommand("Ring_ExportRoblox", Tool_ExportRoblox())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ExportFortnite.py
"""作った物を、フォートナイトのエディター（UEFN）で読み込める FBX にする"""
import os

import FreeCAD
import FreeCADGui
import numpy as np

import Core.FortniteFile as FortniteFile
import Core.Progress as Progress
import Core.RobloxFile as RobloxFile
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Tool.Convert.ExportCities import asset_name
from Tool.Convert.ExportRoblox import make_meshes
from Tool.Convert.ExportVR import _write, collect, file_name, total_size

SCALES = (1.0, 1000.0, 10.0, 0.1)
TILE = 5.12                 # フォートナイトの床1枚（m）
HEAVY = 2500                # 公式の目安（大きな、単純な物）


def _t(ja, en):
    return en if get_language() == "English" else ja


# ---------------------------------------------------------------- 書き出し
def write_all(folder, name, size, parts, exact):
    w, d, h = size
    found, count = FortniteFile.files(name, parts, exact)
    for file, data in found.items():
        _write(os.path.join(folder, file), data)
    clear = [m.glass for m in parts]
    text = _t(
        "■ 入れ方\n"
        "1. UEFN（Unreal Editor for Fortnite）で、自分のプロジェクトを開きます。\n"
        "2. 「コンテンツブラウザ」でプロジェクトのフォルダーを開きます。\n"
        f"3. {name}.fbx を、そこへ引っぱって入れます。\n"
        "4. 読み込みの画面で、次を確かめます（古い画面には、無い項目もあります）。\n"
        "   ・Combine Static Meshes: オン\n"
        "   ・Import Collisions（コリジョンのインポート）: オン\n"
        "   ・Import Normals（法線は、ファイルの物を使う）\n"
        "   ・マテリアルとテクスチャのインポート: オン\n"
        f"5. できた {name} を、画面へ引っぱって置きます。\n"
        f"   幅 {w * 100:.0f} × 奥行 {d * 100:.0f} × 高さ {h * 100:.0f} cm になっていれば成功です。\n\n"
        f"色が付かないときは、{name}_Colors.png も入れて、マテリアルの Base Color につなぎます。\n",
        "* How to import\n"
        "1. Open your project in UEFN (Unreal Editor for Fortnite).\n"
        "2. Open your project folder in the Content Browser.\n"
        f"3. Drag {name}.fbx into it.\n"
        "4. Check these options (some may be missing in older versions):\n"
        "   - Combine Static Meshes: on\n"
        "   - Import Collisions: on\n"
        "   - Import Normals (use the normals in the file)\n"
        "   - Import materials and textures: on\n"
        f"5. Drag {name} into the level.\n"
        f"   It should be about {w * 100:.0f} wide x {d * 100:.0f} deep x {h * 100:.0f} cm high.\n\n"
        f"If it has no colors, import {name}_Colors.png too and connect it to Base Color in the material.\n")
    if count:
        text += _t(
            f"\n■ 当たり判定\n  {count} 個の箱（UCX_ で始まる名前）が、FBX の中に入っています。名前は変えないでください。\n"
            "  なめらかな坂や丸い物は、階段のような当たり判定になります。気になるときは、スタティックメッシュの画面で\n"
            "  Collision Complexity を「Use Complex Collision As Simple」にします。\n",
            f"\n* Collision\n  {count} boxes (names starting with UCX_) are inside the FBX. Do not rename them.\n"
            "  Slopes and round shapes get stepped collision. If that matters, open the static mesh and set\n"
            "  Collision Complexity to Use Complex Collision As Simple.\n")
    else:
        text += _t("\n■ 当たり判定\n  読み込むときに、全体を包むかんたんな形を UEFN が作ります。穴の中には入れません。\n",
                   "\n* Collision\n  UEFN wraps the model in one simple shape when importing. Players cannot enter holes.\n")
    if any(clear) and not all(clear):
        text += _t(f"\n■ ガラス\n  2つ目のマテリアル（{name}_Glass）が、ガラスの所です。フォートナイトのガラスのマテリアルに差し替えてください。\n",
                   f"\n* Glass\n  The second material slot ({name}_Glass) is the glass. Replace it with a glass material.\n")
    text += _t("\nこれは Fortnite の公式製品ではありません。Epic Games の承認や提携はありません。\n",
               "\nNOT AN OFFICIAL FORTNITE PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH EPIC GAMES.\n")
    _write(os.path.join(folder, "README.txt"), "\ufeff" + text)


# ---------------------------------------------------------------- 画面
class ExportFortniteDialog(TranslatedDialog):
    def __init__(self, objects, name, parent=None):
        super(ExportFortniteDialog, self).__init__(parent)
        self.objects = objects
        self.cache = {}
        self.setWindowTitle(_t("フォートナイト（UEFN）に書き出す", "Export to Fortnite (UEFN)"))
        self.resize(500, 400)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(_t(f"書き出す部品: {len(objects)} 個（1つの物にまとめます）",
                                             f"Parts to export: {len(objects)} (joined into one mesh)")))
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.edit_name = QtWidgets.QLineEdit(name)
        self.edit_name.setToolTip(_t("半角の英数字だけが使えます", "Only letters and digits can be used"))
        form.addRow(_t("名前:", "Name:"), self.edit_name)

        def _combo(label, items, current=0):
            box = QtWidgets.QComboBox()
            box.addItems(items)
            box.setCurrentIndex(current)
            box.currentIndexChanged.connect(self.refresh)
            form.addRow(label, box)
            return box

        self.combo_hit = _combo(_t("当たり判定:", "Collision:"), [
            _t("形に合わせる（穴を通れる・中に入れる）", "Follow the shape (holes stay open)"),
            _t("かんたん（全体を包む。小物向き）", "Simple (one wrap; for small things)")])
        self.combo_scale = _combo(_t("大きさ:", "Size:"), [
            _t("実物大", "Real size"), _t("1000倍（1 mm = 1 m の図面で作った物）", "1000x (made from a 1 mm = 1 m drawing)"),
            _t("10倍", "10x"), _t("1/10", "1/10")])
        self.combo_fine = _combo(_t("きれいさ:", "Quality:"), [
            _t("軽い（おすすめ）", "Light (recommended)"), _t("標準", "Standard")])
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
        self.edit_name.textChanged.connect(self.refresh)
        self.refresh()

    def name(self):
        return asset_name(self.edit_name.text())

    def parts(self):
        """今の大きさでの部品（m・y が上）"""
        fine = self.combo_fine.currentIndex()
        if fine not in self.cache:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                self.cache[fine] = make_meshes(self.objects, fine,
                                               max(total_size(self.objects) / (400.0, 1500.0)[fine], 1e-4))
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        meshes = self.cache[fine][0]
        if not meshes:
            raise ValueError("no triangles")
        return RobloxFile.to_studs(meshes, SCALES[self.combo_scale.currentIndex()] * RobloxFile.STUD / 1000.0)

    def refresh(self, *_args):
        try:
            parts = self.parts()
            loose = self.cache[self.combo_fine.currentIndex()][1]
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportFortnite: {e}\n")
            self.lbl_info.setText(_t("この形は三角形に変換できませんでした。", "This shape could not be converted."))
            self.btn_ok.setEnabled(False)
            return
        w, h, d = (float(v) for v in np.ptp(np.concatenate([m.points for m in parts]), axis=0))
        self.size = (w, d, h)
        n = sum(len(m.triangles) for m in parts)
        lines = [_t(f"<b>幅 {w:.2f} × 奥行 {d:.2f} × 高さ {h:.2f} m</b>", f"<b>{w:.2f} wide x {d:.2f} deep x {h:.2f} m high</b>"),
                 _t(f"床のマスで約 {w / TILE:.1f} × {d / TILE:.1f} 枚（1枚 5.12 m）、三角形: {n:,} 個",
                    f"About {w / TILE:.1f} x {d / TILE:.1f} floor tiles of 5.12 m, {n:,} triangles"),
                 _t(f"UEFNでの名前: {self.name()}", f"Name in UEFN: {self.name()}")]
        notes = []
        if max(w, d, h) < 0.2:
            notes.append(_t("とても小さいです。大きさを確かめてください。", "This is very small. Check the size."))
        if n > HEAVY:
            notes.append(_t(f"三角形が、公式の目安（大きな単純な物で {HEAVY:,} 個）より多いです。たくさん置くと重くなります。",
                            f"More triangles than Epic suggests ({HEAVY:,} for a large simple object). Many copies will be slow."))
        if any(m.glass for m in parts):
            notes.append(_t("半透明の物は、読み込んだ後にガラスのマテリアルへ差し替えます（README.txt に書きます）。",
                            "Replace the glass material after importing (see README.txt)."))
        if loose:
            notes.append(_t("厚みのない面があり、裏側が見えません: ", "Surfaces without thickness are invisible from behind: ")
                         + _t("、", ", ").join(loose[:5]))
        self.lbl_info.setText("<br>".join(lines + [f"<span style='color:#b34700;'>{x}</span>" for x in notes]))
        self.btn_ok.setEnabled(True)


# ---------------------------------------------------------------- コマンド
class Tool_ExportFortnite:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "export_fortnite.png").replace("\\", "/"),
            "MenuText": "フォートナイト（UEFN）に書き出す",
            "ToolTip": "作った物を、色と当たり判定を付けて、フォートナイトの島づくり（UEFN）で使える形にします",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        chosen = FreeCADGui.Selection.getSelection() if doc else []
        objects = collect(chosen)
        if not objects:
            QtWidgets.QMessageBox.information(None, _t("物を選んでください", "Select an object"), _t(
                "島に置きたい物を選んでから、もう一度押してください。\n"
                "モデル一覧で、Ctrlキーを押しながら複数選べます。",
                "Select what you want to place on your island, then run this tool again.\n"
                "Hold Ctrl to select several items."))
            return
        title = chosen[0].Label if len(chosen) == 1 else doc.Label
        dlg = ExportFortniteDialog(objects, asset_name(title), parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        start = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~")
        parent = QtWidgets.QFileDialog.getExistingDirectory(
            None, _t("保存先のフォルダーを選ぶ", "Choose a folder"), start)
        if not parent:
            return
        base = file_name(title)
        folder, number = os.path.join(parent, f"{base}_Fortnite"), 2
        while os.path.exists(folder):           # 前に書き出した物は上書きしない
            folder, number = os.path.join(parent, f"{base}_Fortnite_{number}"), number + 1
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("フォートナイト（UEFN）に書き出す", "Export to Fortnite (UEFN)"),
                          initial_text=_t("書き出しています...", "Exporting..."))
                write_all(folder, dlg.name(), dlg.size, dlg.parts(), dlg.combo_hit.currentIndex() == 0)
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportFortnite: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"書き出せませんでした。\n{e}", f"Could not export.\n{e}"))
            return
        QtWidgets.QMessageBox.information(None, _t("書き出しました", "Exported"), _t(
            f"{folder}\n\nUEFN の「コンテンツブラウザ」へ、{dlg.name()}.fbx を引っぱって入れます。\n"
            "くわしくは README.txt に書いてあります。",
            f"{folder}\n\nDrag {dlg.name()}.fbx into the Content Browser of UEFN.\nSee README.txt for details."))
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder))


FreeCADGui.addCommand("Ring_ExportFortnite", Tool_ExportFortnite())

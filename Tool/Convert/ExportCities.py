# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ExportCities.py
"""作った物を Cities: Skylines（I と II）の建物・小物として書き出す"""
import math
import os
import re

import FreeCAD
import FreeCADGui
import numpy as np

import Core.CitiesFile as CitiesFile
import Core.Progress as Progress
import Core.RobloxFile as RobloxFile
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Tool.Convert.ExportRoblox import make_meshes
from Tool.Convert.ExportVR import _write, collect, file_name, total_size

CELL = 8.0                              # ゲームの敷地の1マス（m）
SCALES = (1.0, 1000.0, 10.0, 0.1)
LOOKS = ((0.0, 0.2), (0.0, 0.55), (0.9, 0.6), (0.0, 0.08))      # (金属感, なめらかさ)
FAR = (100, 40)                         # I の、遠くから見たときの三角形の目安（建物・小物）
HEAVY = (5000, 50000)                   # 重くなる目安（I・II）


def _t(ja, en):
    return en if get_language() == "English" else ja


def asset_name(text):
    """ゲームの決まりに合う名前（半角の英数字だけ。_ は画像の種類を表すので使えない）"""
    name = re.sub(r"[^A-Za-z0-9]+", "", text)[:40]
    return name if name and name[0].isalpha() else f"Model{name}"


# ---------------------------------------------------------------- 書き出し
def write_all(folder, name, size, solid, glass, coarse, targets, building, look):
    """solid・glass・coarse は RobloxFile.Mesh（m・y が上）。戻り値: [行き先, ...]"""
    done = []
    metallic, gloss = LOOKS[look]
    w, d, h = size
    if "two" in targets:
        where = os.path.join(folder, "CitiesSkylines2", "ProjectFiles", name)
        for file, data in CitiesFile.files_two(name, solid, glass, CitiesFile.nearer(solid), CitiesFile.nearer(glass),
                                               metallic, gloss).items():
            _write(os.path.join(where, file), data)
        kind = _t("Building（建物）", "Building") if building else _t("Static Object（小物）", "Static Object")
        _write(os.path.join(folder, "CitiesSkylines2", "README.txt"), "\ufeff" + _t(
            "■ Cities: Skylines II への入れ方\n"
            "1. ゲームのメインメニューから Editor を開きます。\n"
            "2. 画面の下の「Asset Importer」を押します。\n"
            "3. Project Root に、このフォルダーの中の ProjectFiles を選びます。\n"
            f"4. Assets Folder に、その中の {name} を選びます。\n"
            f"5. Prefab Preset で「{kind}」を選び、「Import」を押します。\n"
            f"6. 置いてみて、幅 {w:.1f} × 奥行 {d:.1f} × 高さ {h:.1f} m くらいなら成功です。\n\n"
            "※ProjectFiles の場所は、一度決めたら動かさないでください（同じ物として上書きできなくなります）。\n"
            "※ファイルの名前は変えないでください。大文字・小文字も区別されます。\n",
            "* How to import into Cities: Skylines II\n"
            "1. Open the Editor from the main menu.\n"
            "2. Press Asset Importer at the bottom of the screen.\n"
            "3. For Project Root choose the ProjectFiles folder in this folder.\n"
            f"4. For Assets Folder choose {name} inside it.\n"
            f"5. Choose the prefab preset {kind} and press Import.\n"
            f"6. It should be about {w:.1f} wide x {d:.1f} deep x {h:.1f} m high.\n\n"
            "Do not move ProjectFiles once you have imported from it, or you cannot update the same asset.\n"
            "Do not rename the files. Upper and lower case matter.\n")
            + _t("\nこれは公式の製品ではありません。Paradox Interactive の承認や提携はありません。\n",
                 "\nNOT AN OFFICIAL PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH PARADOX INTERACTIVE.\n"))
        done.append("Cities: Skylines II")
    if "one" in targets:
        where = os.path.join(folder, "CitiesSkylines1")
        whole = RobloxFile.join([m for m in (solid, glass) if m is not None], name)
        far = CitiesFile.simplify(coarse if len(coarse.triangles) < len(whole.triangles) else whole,
                                  FAR[0 if building else 1])
        for file, data in CitiesFile.files_one(name, solid, glass, far, metallic, gloss).items():
            _write(os.path.join(where, "Import", file), data)
        kind = _t("Building（建物）", "Building") if building else _t("Props（小物）", "Props")
        _write(os.path.join(where, "README.txt"), "\ufeff" + _t(
            "■ Cities: Skylines（I）への入れ方\n"
            f"1. Import フォルダーの中のファイル（{name}〜）を全部、次の場所に写します。\n"
            "   エクスプローラーの上の欄に貼り付けると開けます。\n\n"
            "   %localappdata%\\Colossal Order\\Cities_Skylines\\Addons\\Import\n\n"
            "2. ゲームのメインメニューから「アセットエディター」を開き、新規を選びます。\n"
            f"3. 「{kind}」の中から、似た大きさの物をひな形に選びます。\n"
            f"4. 読み込む形の一覧で {name} を選びます（{name}_lod は選びません。自動で使われます）。\n"
            f"5. 大きさが 幅 {w:.1f} × 奥行 {d:.1f} × 高さ {h:.1f} m でなければ、Scale を 100 にします。\n"
            "   向きが違うときは、その画面の回転のボタンで直します。\n",
            "* How to import into Cities: Skylines (I)\n"
            f"1. Copy every file ({name}...) in the Import folder to this place\n"
            "   (paste it into the address bar of File Explorer):\n\n"
            "   %localappdata%\\Colossal Order\\Cities_Skylines\\Addons\\Import\n\n"
            "2. Open the Asset Editor from the main menu and choose New.\n"
            f"3. Choose {kind} and a template of about the same size.\n"
            f"4. Select {name} in the list of models (not {name}_lod, which is used by itself).\n"
            f"5. If the size is not {w:.1f} wide x {d:.1f} deep x {h:.1f} m high, set Scale to 100.\n"
            "   If it faces the wrong way, use the rotate buttons on that screen.\n")
            + _t("\nこれは公式の製品ではありません。Paradox Interactive の承認や提携はありません。\n",
                 "\nNOT AN OFFICIAL PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH PARADOX INTERACTIVE.\n"))
        done.append("Cities: Skylines (I)")
    return done


# ---------------------------------------------------------------- 画面
class ExportCitiesDialog(TranslatedDialog):
    def __init__(self, objects, name, parent=None):
        super(ExportCitiesDialog, self).__init__(parent)
        self.objects = objects
        self.cache = {}
        self.setWindowTitle(_t("Cities: Skylinesに書き出す", "Export to Cities: Skylines"))
        self.resize(520, 480)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(_t(f"書き出す部品: {len(objects)} 個（1つの物にまとめます）",
                                             f"Parts to export: {len(objects)} (joined into one asset)")))
        layout.addWidget(QtWidgets.QLabel(f"<b>{_t('使うゲーム', 'Your game')}</b>"))
        self.targets = {}
        for key, label in (("two", "Cities: Skylines II"), ("one", _t("Cities: Skylines（最初の作品）", "Cities: Skylines (the first game)"))):
            box = QtWidgets.QCheckBox(label)
            box.setChecked(True)
            box.toggled.connect(self.refresh)
            layout.addWidget(box)
            self.targets[key] = box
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

        self.combo_kind = _combo(_t("種類:", "Type:"), [_t("建物・大きな構造物", "Building or large structure"),
                                                        _t("小物（道路設備・置物）", "Prop (road equipment and small things)")])
        self.combo_scale = _combo(_t("大きさ:", "Size:"), [
            _t("実物大", "Real size"), _t("1000倍（1 mm = 1 m の図面で作った物）", "1000x (made from a 1 mm = 1 m drawing)"),
            _t("10倍", "10x"), _t("1/10", "1/10")])
        self.combo_fine = _combo(_t("きれいさ:", "Quality:"), [
            _t("軽い（おすすめ）", "Light (recommended)"), _t("標準", "Standard")])
        self.combo_look = _combo(_t("つや:", "Finish:"), [
            _t("ふつう", "Normal"), _t("つやのある塗装・プラスチック", "Glossy paint or plastic"), _t("金属", "Metal"),
            _t("コンクリート・石", "Concrete or stone")])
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

    def chosen(self):
        return [k for k, box in self.targets.items() if box.isChecked()]

    def name(self):
        return asset_name(self.edit_name.text())

    def shapes(self):
        """(ふつうの形, ガラス, 遠く用の粗い形, 厚みのない物の名前)。mm・z が上"""
        fine = self.combo_fine.currentIndex()
        if fine not in self.cache:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                size = total_size(self.objects)
                meshes, loose = make_meshes(self.objects, fine, max(size / (400.0, 1500.0)[fine], 1e-4))
                if not meshes:
                    raise ValueError("no triangles")
                rough = make_meshes(self.objects, 0, max(size / 40.0, 1e-4))[0]
                some = [[m for m in meshes if m.glass == g] for g in (False, True)]
                self.cache[fine] = ([RobloxFile.join(s, "Model") if s else None for s in some]
                                    + [RobloxFile.join(rough or meshes, "Model"), loose])
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        return self.cache[fine]

    def ready(self):
        """今の大きさでの形（m・y が上）"""
        solid, glass, rough, _ = self.shapes()
        some = [m for m in (solid, glass, rough) if m is not None]
        # まとめて直すと、3つの形の位置がそろう
        moved = iter(RobloxFile.to_studs(some, SCALES[self.combo_scale.currentIndex()] * RobloxFile.STUD / 1000.0))
        return [None if m is None else next(moved) for m in (solid, glass, rough)]

    def refresh(self, *_args):
        try:
            solid, glass, _ = self.ready()
            loose = self.shapes()[3]
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportCities: {e}\n")
            self.lbl_info.setText(_t("この形は三角形に変換できませんでした。", "This shape could not be converted."))
            self.btn_ok.setEnabled(False)
            return
        both = [m for m in (solid, glass) if m is not None]
        w, h, d = (float(v) for v in np.ptp(np.concatenate([m.points for m in both]), axis=0))
        self.size = (w, d, h)
        n, vertices = sum(len(m.triangles) for m in both), sum(len(m.points) for m in both)
        lines = [_t(f"<b>幅 {w:.1f} × 奥行 {d:.1f} × 高さ {h:.1f} m</b>", f"<b>{w:.1f} wide x {d:.1f} deep x {h:.1f} m high</b>"),
                 _t(f"敷地の目安: {math.ceil(w / CELL - 0.01)} × {math.ceil(d / CELL - 0.01)} マス（1マス 8 m）、三角形: {n:,} 個",
                    f"Lot: about {math.ceil(w / CELL - 0.01)} x {math.ceil(d / CELL - 0.01)} cells of 8 m, {n:,} triangles"),
                 _t(f"ゲームでの名前: {self.name()}", f"Name in the game: {self.name()}")]
        notes, good, targets = [], bool(self.chosen()), self.chosen()
        if max(w, d, h) < 0.3:
            notes.append(_t("とても小さく、街の中では見えません。大きさを確かめてください。",
                            "Too small to see in a city. Check the size."))
        if max(w, d, h) > 1000:
            notes.append(_t("とても大きいです。大きさを確かめてください。", "This is very large. Check the size."))
        if "one" in targets and vertices > CitiesFile.VERTEX_LIMIT:
            good = False
            notes.append(_t(f"最初の作品では、点の数が多すぎます（{vertices:,} 個、上限 {CitiesFile.VERTEX_LIMIT:,} 個）。"
                            "「軽い」にするか、II だけに印を付けてください。",
                            f"Too many vertices for the first game ({vertices:,}, limit {CitiesFile.VERTEX_LIMIT:,}). "
                            "Choose Light, or only the second game."))
        elif ("one" in targets and n > HEAVY[0]) or n > HEAVY[1]:
            notes.append(_t("三角形が多めです。街にたくさん置くと、重くなります。", "Many triangles: placing many of them will be slow."))
        if glass is not None and "one" in targets:
            notes.append(_t("最初の作品では、半透明の物は透けず、つやのある面になります。",
                            "In the first game glass is shown as a shiny surface, not see-through."))
        if loose:
            notes.append(_t("厚みのない面があり、裏側が見えません: ", "Surfaces without thickness are invisible from behind: ")
                         + _t("、", ", ").join(loose[:5]))
        self.lbl_info.setText("<br>".join(lines + [f"<span style='color:#b34700;'>{x}</span>" for x in notes]))
        self.btn_ok.setEnabled(good)


# ---------------------------------------------------------------- コマンド
class Tool_ExportCities:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "export_cities.png").replace("\\", "/"),
            "MenuText": "Cities: Skylinesに書き出す",
            "ToolTip": "作った物を、街づくりゲームCities: Skylines（IとII）の建物や小物にします",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        chosen = FreeCADGui.Selection.getSelection() if doc else []
        objects = collect(chosen)
        if not objects:
            QtWidgets.QMessageBox.information(None, _t("物を選んでください", "Select an object"), _t(
                "街に置きたい物を選んでから、もう一度押してください。\n"
                "モデル一覧で、Ctrlキーを押しながら複数選べます。",
                "Select what you want to place in your city, then run this tool again.\nHold Ctrl to select several items."))
            return
        title = chosen[0].Label if len(chosen) == 1 else doc.Label
        dlg = ExportCitiesDialog(objects, asset_name(title), parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        start = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~")
        parent = QtWidgets.QFileDialog.getExistingDirectory(
            None, _t("保存先のフォルダーを選ぶ", "Choose a folder"), start)
        if not parent:
            return
        base = file_name(title)
        folder, number = os.path.join(parent, f"{base}_Cities"), 2
        while os.path.exists(folder):           # 前に書き出した物は上書きしない
            folder, number = os.path.join(parent, f"{base}_Cities_{number}"), number + 1
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("Cities: Skylinesに書き出す", "Export to Cities: Skylines"),
                          initial_text=_t("書き出しています...", "Exporting..."))
                solid, glass, rough = dlg.ready()
                done = write_all(folder, dlg.name(), dlg.size, solid, glass, rough, dlg.chosen(),
                                 dlg.combo_kind.currentIndex() == 0, dlg.combo_look.currentIndex())
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportCities: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"書き出せませんでした。\n{e}", f"Could not export.\n{e}"))
            return
        QtWidgets.QMessageBox.information(None, _t("書き出しました", "Exported"), _t(
            f"{folder}\n\n" + "\n".join(f"・{r}" for r in done) + "\n\n入れ方は、それぞれの README.txt に書いてあります。",
            f"{folder}\n\n" + "\n".join(f"- {r}" for r in done) + "\n\nSee README.txt in each folder for how to import it."))
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder))


FreeCADGui.addCommand("Ring_ExportCities", Tool_ExportCities())

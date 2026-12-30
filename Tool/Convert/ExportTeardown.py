# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ExportTeardown.py
"""作った物を小さな立方体（ボクセル）に置き換え、Teardown の MOD か VOX ファイルにする"""
import os
import re

import FreeCAD
import FreeCADGui
import numpy as np

import Core.BlockWorld as BlockWorld
import Core.Progress as Progress
import Core.VoxFile as VoxFile
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Tool.Convert.ExportMinecraft import make_bodies
from Tool.Convert.ExportVR import collect, file_name, total_size

LIMIT = 512                 # 一辺のマスの上限
ROOM = 30000000             # 全体のマスの上限（計算の時間とメモリーのため）
MAX_ROWS = 40               # 部品ごとに材質を選べる数


def _t(ja, en):
    return en if get_language() == "English" else ja


def mods_folder():
    """Teardown の MOD を入れる場所。なければ空"""
    home = os.path.expanduser("~")
    for top in (home, os.path.join(home, "OneDrive")):
        for documents in ("Documents", "ドキュメント"):
            path = os.path.join(top, documents, "Teardown", "mods")
            if os.path.isdir(path):
                return path
    return ""


def latin_name(text):
    """MOD の名前に使える文字（半角の英数字と空白）だけにする"""
    return re.sub(r"[^A-Za-z0-9]+", " ", text).strip()[:40].strip() or "FreeCAD Model"


# ---------------------------------------------------------------- 書き出し
def write_mod(folder, name, grid, palette, movable):
    """そのまま遊べる MOD 一式"""
    os.makedirs(os.path.join(folder, "vox"))
    with open(os.path.join(folder, "vox", "model.vox"), "wb") as f:
        f.write(VoxFile.vox(grid, palette))
    for file, text in (
        ("main.xml", VoxFile.teardown_scene(grid.shape, "MOD/vox/model.vox", movable)),
        ("main.lua", VoxFile.TEARDOWN_LUA),
        ("info.txt", f"name = {name}\nauthor = ClickFactory user\n"
                     "description = Made with FreeCAD and ClickFactory\ntags = Map\n"),
    ):
        with open(os.path.join(folder, file), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    with open(os.path.join(folder, "README.txt"), "w", encoding="utf-8-sig") as f:
        f.write(_t(
            f"■ 遊び方（パソコン版の Teardown）\n"
            f"1. このフォルダー（{os.path.basename(folder)}）が「ドキュメント」の Teardown の中の mods に\n"
            "   入っていなければ、フォルダーごとそこへ移します。\n"
            "2. Teardown を起動し、「Play」→「Mods」を開きます。\n"
            f"3. 「Local files」の一覧で {name} を選び、「Play」を押します。\n\n"
            "■ 手直しするとき\n"
            "・「Play」の代わりに「Edit」を押すと、エディターが開きます。\n"
            "・自分のマップに置くときは、vox フォルダーの model.vox を、そのマップの vox フォルダーに写します。\n\n"
            "これは Teardown の公式製品ではありません。Tuxedo Labs の承認や提携はありません。\n",
            f"* How to play (Teardown on a PC)\n"
            f"1. If this folder ({os.path.basename(folder)}) is not in Documents/Teardown/mods, move the whole folder there.\n"
            "2. Start Teardown and open Play > Mods.\n"
            f"3. Select {name} under Local files and press Play.\n\n"
            "* To change it\n"
            "- Press Edit instead of Play to open the editor.\n"
            "- To use it in your own map, copy vox/model.vox into the vox folder of that map.\n\n"
            "NOT AN OFFICIAL TEARDOWN PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH TUXEDO LABS.\n"))


# ---------------------------------------------------------------- 画面
class ExportTeardownDialog(TranslatedDialog):
    def __init__(self, objects, parent=None):
        super(ExportTeardownDialog, self).__init__(parent)
        self.setWindowTitle(_t("Teardownで壊して遊ぶ", "Smash It in Teardown"))
        self.resize(840, 600)
        gap = max(total_size(objects) / 1500.0, 1e-4)
        self.raw = [(i, body) for i, obj in enumerate(objects) for body in make_bodies([obj], gap)]
        every = np.concatenate([b[0].reshape(-1, 3) for _, b in self.raw]) if self.raw else np.zeros((1, 3))
        self.span = np.maximum(np.ptp(every, axis=0), 1e-6)
        self.longest = float(self.span.max())
        self.grid = self.palette = None

        columns = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QVBoxLayout()
        columns.addLayout(left, 1)
        form = QtWidgets.QFormLayout()
        left.addLayout(form)
        self.combo_kind = QtWidgets.QComboBox()
        self.combo_kind.addItems([_t("Teardownでそのまま遊べるMOD", "A ready-to-play Teardown mod"),
                                  _t("VOXファイルだけ（MagicaVoxelなど）", "VOX file only (MagicaVoxel and others)")])
        form.addRow(_t("作る物:", "Output:"), self.combo_kind)
        self.combo_size = QtWidgets.QComboBox()
        self.combo_size.addItems([_t("実物大", "Real size"),
                                  _t("いちばん長い所の長さで決める", "Set the longest side"),
                                  _t("実物大（1 mm = 1 m の図面で作った物）", "Real size (made from a 1 mm = 1 m drawing)")])
        self.combo_size.setCurrentIndex(0 if 1000.0 <= self.longest <= LIMIT * 100.0 else 1)
        form.addRow(_t("大きさ:", "Size:"), self.combo_size)
        self.spin = QtWidgets.QDoubleSpinBox()
        self.spin.setRange(0.5, LIMIT * VoxFile.VOXEL)
        self.spin.setDecimals(1)
        self.spin.setValue(5.0)
        self.spin.setKeyboardTracking(False)
        self.spin.setSuffix(" m")
        form.addRow(_t("長い所:", "Longest side:"), self.spin)
        names = [_t(m.ja, m.en) for m in VoxFile.MATERIALS]
        self.combo_material = QtWidgets.QComboBox()
        self.combo_material.addItems(names)
        form.addRow(_t("材質:", "Material:"), self.combo_material)
        self.chk_move = QtWidgets.QCheckBox(_t("押したり倒したりできる物にする", "Let it be pushed and knocked over"))
        form.addRow("", self.chk_move)

        self.rows = []
        if 1 < len(objects) <= MAX_ROWS:
            left.addWidget(QtWidgets.QLabel(f"<b>{_t('部品ごとの材質', 'Material of each part')}</b>"))
            area = QtWidgets.QScrollArea()
            area.setWidgetResizable(True)
            inside = QtWidgets.QWidget()
            table = QtWidgets.QFormLayout(inside)
            for obj in objects:
                box = QtWidgets.QComboBox()
                box.addItems([_t("上と同じ", "Same as above")] + names)
                box.currentIndexChanged.connect(self.refresh)
                table.addRow(obj.Label, box)
                self.rows.append(box)
            area.setWidget(inside)
            left.addWidget(area, 1)
        self.lbl_info = QtWidgets.QLabel()
        self.lbl_info.setWordWrap(True)
        left.addWidget(self.lbl_info)
        if not self.rows:
            left.addStretch(1)
        self.btn_ok = QtWidgets.QPushButton(_t("保存先を選んで書き出す", "Choose a folder and export"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        left.addWidget(self.btn_ok)
        left.addWidget(btn_cancel)

        self.view = QtWidgets.QLabel()
        self.view.setMinimumSize(400, 500)
        columns.addWidget(self.view, 1)

        self.combo_kind.currentIndexChanged.connect(self.refresh)
        self.combo_size.currentIndexChanged.connect(self.refresh)
        self.spin.valueChanged.connect(self.refresh)
        self.combo_material.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def is_mod(self):
        return self.combo_kind.currentIndex() == 0

    def cell(self):
        """1マスの大きさ（モデルの mm）"""
        way = self.combo_size.currentIndex()
        return (1000.0 * VoxFile.VOXEL, self.longest * VoxFile.VOXEL / self.spin.value(), VoxFile.VOXEL)[way]

    def material_of(self, number, alpha):
        own = self.rows[number].currentIndex() if self.rows else 0
        if own:
            return own - 1
        return VoxFile.GLASS if alpha < 0.7 else self.combo_material.currentIndex()     # 半透明の物はガラス

    def convert(self):
        bodies = []
        groups = []
        for number, (triangles, colors, alpha, closed) in self.raw:
            body = BlockWorld.Body(triangles, np.arange(len(triangles)), closed)
            bodies.append(body)
            groups.append((colors[body.b], body.areas, self.material_of(number, alpha)))
        self.palette, numbers = VoxFile.assign(groups)
        for body, own in zip(bodies, numbers):
            body.b = own - 1                        # voxelize が 1 を足して書き込む
        self.grid = BlockWorld.voxelize(bodies, self.cell(), LIMIT)

    def refresh(self, *_args):
        self.spin.setEnabled(self.combo_size.currentIndex() == 1)
        self.chk_move.setEnabled(self.is_mod())
        self.grid = None
        cells = np.ceil(self.span / self.cell())
        lines, notes = [], []
        if not self.raw:
            notes.append(_t("この形は変換できませんでした。", "This shape could not be converted."))
        elif cells.max() > LIMIT or cells.prod() > ROOM:
            size = " × ".join(f"{v * VoxFile.VOXEL:,.0f}" for v in cells)
            notes.append(_t(f"{size} m になり、大きすぎます（一辺 {LIMIT * VoxFile.VOXEL:.0f} m まで。奥行も高さもある物は、"
                            "もっと小さくなります）。「いちばん長い所の長さで決める」で小さくしてください。",
                            f"It would be {size} m, which is too large (up to {LIMIT * VoxFile.VOXEL:.0f} m a side, less for "
                            "bulky models). Set a shorter longest side."))
        else:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                self.convert()
                self.draw()
            except Exception as e:
                FreeCAD.Console.PrintError(f"ExportTeardown: {e}\n")
                notes.append(_t(f"変換できませんでした。{e}", f"Could not convert. {e}"))
                self.grid = None
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        if self.grid is not None:
            w, d, h = self.grid.shape
            lines.append("<b>" + _t(f"幅 {w * VoxFile.VOXEL:.1f} × 奥行 {d * VoxFile.VOXEL:.1f} × 高さ {h * VoxFile.VOXEL:.1f} m",
                                    f"{w * VoxFile.VOXEL:.1f} wide x {d * VoxFile.VOXEL:.1f} deep x "
                                    f"{h * VoxFile.VOXEL:.1f} m high") + "</b>")
            lines.append(_t(f"1マス 10 cm、全部で {int((self.grid > 0).sum()):,} マス",
                            f"{int((self.grid > 0).sum()):,} voxels of 10 cm"))
            if max(w, d, h) < 10:
                notes.append(_t("小さすぎて、形が分かりにくいです。", "Too small to recognize the shape."))
            used = {m.id for m in VoxFile.MATERIALS if ((self.grid >= m.first) & (self.grid < m.first + m.count)).any()}
            if self.is_mod() and used <= {"rock", "heavy_metal"}:
                notes.append(_t("この材質は、どの道具でも壊れません。", "No tool can break this material."))
        self.lbl_info.setText("<br>".join(lines + [f"<span style='color:#b34700;'>{x}</span>" for x in notes]))
        self.btn_ok.setEnabled(self.grid is not None)

    def draw(self):
        """できあがりの見本"""
        w, h = 400, 500
        grid, step = self.grid, int(np.ceil(max(self.grid.shape) / 140.0))
        for axis in range(3 if step > 1 else 0):        # 大きい物は、まとめて粗く描く
            grid = np.maximum.reduceat(grid, np.arange(0, grid.shape[axis], step), axis=axis)
        colors, flat = BlockWorld.picture(grid, self.palette[1:])
        low, high = flat.min((0, 1)), flat.max((0, 1))
        scale = min((w - 20) / (high[0] - low[0]), (h - 20) / (high[1] - low[1]))
        flat = (flat - (low + high) / 2) * scale + np.array([w / 2, h / 2])
        image = QtGui.QPixmap(w, h)
        image.fill(QtGui.QColor(200, 215, 230))
        painter = QtGui.QPainter(image)
        try:
            for color, points in zip(colors.tolist(), flat.tolist()):
                fill = QtGui.QColor(*color)
                painter.setBrush(fill)
                painter.setPen(fill.darker(118) if scale > 4 else fill)
                painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in points]))
        finally:
            painter.end()
        self.view.setPixmap(image)


# ---------------------------------------------------------------- コマンド
class Tool_ExportTeardown:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "export_teardown.png").replace("\\", "/"),
            "MenuText": "Teardownで壊して遊ぶ",
            "ToolTip": "作った物を小さな立方体に置き換えて、壊して遊べるTeardownのMODや、VOXファイルを作ります",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        chosen = FreeCADGui.Selection.getSelection() if doc else []
        objects = collect(chosen)
        if not objects:
            QtWidgets.QMessageBox.information(None, _t("物を選んでください", "Select an object"), _t(
                "壊して遊びたい物を選んでから、もう一度押してください。\n"
                "モデル一覧で、Ctrlキーを押しながら複数選べます。",
                "Select what you want to smash, then run this tool again.\nHold Ctrl to select several items."))
            return
        title = chosen[0].Label if len(chosen) == 1 else doc.Label
        try:
            dlg = ExportTeardownDialog(objects, parent=FreeCADGui.getMainWindow())
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportTeardown: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"この形は変換できませんでした。\n{e}", f"This shape could not be converted.\n{e}"))
            return
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted or dlg.grid is None:
            return
        mods = mods_folder() if dlg.is_mod() else ""
        start = mods or (os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~"))
        parent = QtWidgets.QFileDialog.getExistingDirectory(
            None, _t("保存先のフォルダーを選ぶ", "Choose a folder"), start)
        if not parent:
            return
        base, end = (latin_name(title), "") if dlg.is_mod() else (file_name(title), ".vox")
        path, number, name = os.path.join(parent, base + end), 2, base
        while os.path.exists(path):             # 前に書き出した物は上書きしない
            name = f"{base} {number}" if dlg.is_mod() else f"{base}_{number}"
            path, number = os.path.join(parent, name + end), number + 1
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("Teardownで壊して遊ぶ", "Smash It in Teardown"),
                          initial_text=_t("書き出しています...", "Exporting..."))
                if dlg.is_mod():
                    write_mod(path, name, dlg.grid, dlg.palette, dlg.chk_move.isChecked())
                else:
                    data = VoxFile.vox(dlg.grid, dlg.palette)
                    with open(path, "wb") as f:
                        f.write(data)
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportTeardown: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"書き出せませんでした。\n{e}", f"Could not export.\n{e}"))
            return
        if not dlg.is_mod():
            text = path
        elif mods and os.path.normcase(os.path.normpath(parent)) == os.path.normcase(os.path.normpath(mods)):
            text = _t(f"{path}\n\nTeardown の「Play」→「Mods」で「{name}」を選び、「Play」を押すと遊べます。",
                      f"{path}\n\nIn Teardown open Play > Mods, select \"{name}\" and press Play.")
        else:
            text = _t(f"{path}\n\nこのフォルダーを「ドキュメント」の Teardown の中の mods に入れると遊べます。\n"
                      "くわしくは README.txt に書いてあります。",
                      f"{path}\n\nMove this folder into Documents/Teardown/mods to play.\nSee README.txt for details.")
        QtWidgets.QMessageBox.information(None, _t("書き出しました", "Exported"), text)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path if dlg.is_mod() else parent))


FreeCADGui.addCommand("Ring_ExportTeardown", Tool_ExportTeardown())

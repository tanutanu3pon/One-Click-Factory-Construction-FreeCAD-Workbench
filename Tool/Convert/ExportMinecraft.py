# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ExportMinecraft.py
"""作った物をブロックに置き換え、パソコン版のマインクラフトに命令1つで建てる"""
import os

import FreeCAD
import FreeCADGui
import numpy as np

import Core.BlockWorld as BlockWorld
import Core.Progress as Progress
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Tool.Convert.ExportVR import _colors, _mesh_of, _place_of, collect, file_name, total_size

FAR = 100               # これより大きいと、遠くのブロックが置かれないことがある


def _t(ja, en):
    return en if get_language() == "English" else ja


# ---------------------------------------------------------------- FreeCAD から形を取り出す
def make_bodies(objects, gap=None):
    """[(三角形, 色, 不透明度, 閉じているか), ...]"""
    gap = gap or max(total_size(objects) / 1500.0, 1e-4)
    found = []

    def _add(faces, colors, alpha, closed):
        triangles, each = [], []
        for face, color in zip(faces, colors):
            points, facets = face.tessellate(gap)
            points = [(p.x, p.y, p.z) for p in points]
            triangles += [[points[i] for i in f] for f in facets]
            each += [color] * len(facets)
        if triangles:
            found.append((np.array(triangles, dtype=float), np.array(each, dtype=float), alpha, closed))

    for obj in objects:
        if getattr(obj, "Mesh", None) is not None:
            mesh, place = _mesh_of(obj)
            points, facets = mesh.Topology
            points = np.array([tuple(place.multVec(p)) for p in points], dtype=float)
            colors, alpha = _colors(obj, 0)
            each = [tuple(c)[:3] for c in (getattr(obj, "FaceColors", None) or [])]     # 三角形ごとの色
            if len(each) != len(facets):
                each = [colors[0]] * len(facets)
            found.append((points[np.array(facets, dtype=np.int64)], np.array(each, dtype=float), alpha,
                          bool(mesh.isSolid())))
            continue
        shape = obj.Shape.copy()
        shape.Placement = _place_of(obj)
        shape.tessellate(gap)               # 先に全体を分けると、面どうしの境目にすき間ができない
        colors, alpha = _colors(obj, len(shape.Faces))
        solids = [s.Faces for s in shape.Solids]
        if not solids:
            _add(shape.Faces, colors, alpha, False)
            continue
        if sum(len(f) for f in solids) != len(colors):
            colors = [colors[0]] * sum(len(f) for f in solids)
        at = 0
        for faces in solids:
            _add(faces, colors[at:at + len(faces)], alpha, True)
            at += len(faces)
    return found


# ---------------------------------------------------------------- 書き出し
def write_all(folder, name, title, grid, java, bedrock):
    """戻り値: 使い方の文"""
    os.makedirs(folder, exist_ok=True)
    guide = []
    about = f"{title} - ClickFactory"
    w, d, h = grid.shape
    if java:
        file = f"{name}_java.zip"
        with open(os.path.join(folder, file), "wb") as f:
            f.write(BlockWorld.java_pack(grid, name, about))
        guide.append(_t(
            f"■ Java版（1.20 以降）: {file}\n"
            "1. マインクラフトで、建てたいワールドを選び「編集」→「ワールドフォルダーを開く」を押します。\n"
            f"2. 開いたフォルダーの中の datapacks に、{file} を入れます（解凍しません）。\n"
            "3. ワールドに入り、広い場所に立って T キーを押し、次の命令を打ちます。\n\n"
            f"   /function {name}:build\n\n"
            "   北側（3マス先）に、正面をこちらに向けて建ちます。\n"
            f"   消すとき:  /function {name}:undo\n\n"
            "※チート（コマンド）を使えるワールドで動きます。使えないときは、Esc →「LANに公開」で\n"
            "  「チートの許可: オン」にすると、その回だけ使えます。\n"
            "※遊んでいる途中に入れたときは、先に /reload を打ってください。\n",
            f"* Java Edition (1.20 or later): {file}\n"
            "1. In Minecraft select your world, then Edit > Open World Folder.\n"
            f"2. Put {file} into the datapacks folder there (do not extract it).\n"
            "3. Enter the world, stand in an open place, press T and type:\n\n"
            f"   /function {name}:build\n\n"
            "   It appears 3 blocks to the north, facing you.\n"
            f"   To remove it:  /function {name}:undo\n\n"
            "Commands (cheats) must be allowed. If they are not, use Esc > Open to LAN > Allow Cheats: ON.\n"
            "If the world was already open, type /reload first.\n"))
    if bedrock:
        file = f"{name}_bedrock.mcpack"
        data, build, undo = BlockWorld.bedrock_pack(grid, name, title, about)
        with open(os.path.join(folder, file), "wb") as f:
            f.write(data)
        guide.append(_t(
            f"■ 統合版（Windows・スマホ・タブレット、1.21 以降）: {file}\n"
            f"1. {file} をダブルクリックします。マインクラフトが開き、読み込まれます。\n"
            "2. ワールドの設定（えんぴつの印）で「チート」をオンにし、「ビヘイビアーパック」→「利用可能」から\n"
            f"   「{title}」を有効にします。\n"
            "3. ワールドに入り、広い場所に立って T キーを押し、次の命令を打ちます。\n\n"
            + "".join(f"   {c}\n" for c in build)
            + "\n   北側（3マス先）に、正面をこちらに向けて建ちます。"
            + ("命令が複数あるときは、動かずに続けて打ちます。" if len(build) > 1 else "") + "\n"
            "   消すとき（建てたときと同じ場所に立って）:\n"
            + "".join(f"   {c}\n" for c in undo)
            + "\n※チートをオンにすると、そのワールドでは実績が取れなくなります。\n"
            "※PS4 などのゲーム機には、このファイルを直接は入れられません。パソコンやスマホで開いた\n"
            "  ワールドに、フレンドとして一緒に入ると見られます。\n",
            f"* Bedrock Edition (Windows, phones and tablets, 1.21 or later): {file}\n"
            f"1. Double-click {file}. Minecraft opens and imports it.\n"
            "2. In the world settings turn on Cheats, then Behavior Packs > Available >\n"
            f"   activate \"{title}\".\n"
            "3. Enter the world, stand in an open place, press T and type:\n\n"
            + "".join(f"   {c}\n" for c in build)
            + "\n   It appears 3 blocks to the north, facing you."
            + (" Type all the commands without moving." if len(build) > 1 else "") + "\n"
            "   To remove it (stand where you built it):\n"
            + "".join(f"   {c}\n" for c in undo)
            + "\nTurning on cheats disables achievements in that world.\n"
            "Consoles such as PS4 cannot import this file directly. They can join a world hosted on a PC or phone.\n"))
    rows = "".join(f"   {_t(b.ja, b.en)}: {n:,}\n" for b, n in BlockWorld.materials(grid))
    guide.append(_t(
        f"■ 大きさ: 幅 {w} × 奥行 {d} × 高さ {h} ブロック\n{rows}\n"
        "※建つ場所に元からあったブロックは、置き換わります。消しても元には戻らないので、\n"
        "  大事なワールドでは、先に「編集」→「バックアップを作成」をしておくか、新しいワールドで試してください。\n\n"
        "これは Minecraft の公式製品ではありません。Mojang および Microsoft の承認や提携はありません。\n",
        f"* Size: {w} wide x {d} deep x {h} high (blocks)\n{rows}\n"
        "Blocks already standing there are replaced, and removing the model does not bring them back.\n"
        "Make a backup first (Edit > Make Backup) or try it in a new world.\n\n"
        "NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.\n"))
    text = "\n".join(guide)
    with open(os.path.join(folder, "README.txt"), "w", encoding="utf-8-sig") as f:
        f.write(text)
    return text


# ---------------------------------------------------------------- 画面
class ExportMinecraftDialog(TranslatedDialog):
    def __init__(self, objects, name, parent=None):
        super(ExportMinecraftDialog, self).__init__(parent)
        self.setWindowTitle(_t("マインクラフトに建てる", "Build in Minecraft"))
        self.resize(780, 560)
        self.raw = make_bodies(objects)
        every = np.concatenate([b[0].reshape(-1, 3) for b in self.raw]) if self.raw else np.zeros((1, 3))
        self.longest = max(float(np.ptp(every, axis=0).max()), 1e-6)
        self.grid = None
        self.matched = None

        columns = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QVBoxLayout()
        columns.addLayout(left, 1)
        form = QtWidgets.QFormLayout()
        left.addLayout(form)
        self.combo_size = QtWidgets.QComboBox()
        self.combo_size.addItems([_t("いちばん長い所のブロック数で決める", "Set the longest side in blocks"),
                                  _t("実物大（1 m = 1 ブロック）", "Real size (1 m = 1 block)"),
                                  _t("実物大（1 mm = 1 m の図面で作った物）", "Real size (made from a 1 mm = 1 m drawing)")])
        form.addRow(_t("大きさ:", "Size:"), self.combo_size)
        self.spin = QtWidgets.QSpinBox()
        self.spin.setRange(4, BlockWorld.MAX_BLOCKS)
        self.spin.setValue(30)
        self.spin.setKeyboardTracking(False)
        self.spin.setSuffix(_t(" ブロック", " blocks"))
        form.addRow(_t("長い所:", "Longest side:"), self.spin)
        self.combo_block = QtWidgets.QComboBox()
        self.combo_block.addItems([_t("色を合わせる", "Match the colors")]
                                  + [_t(b.ja, b.en) for b in BlockWorld.SINGLE])
        form.addRow(_t("ブロック:", "Block:"), self.combo_block)
        self.edit_name = QtWidgets.QLineEdit(name)
        self.edit_name.setToolTip(_t("半角の英小文字と数字、_ が使えます", "Lowercase letters, digits and _"))
        form.addRow(_t("命令の名前:", "Command name:"), self.edit_name)

        left.addWidget(QtWidgets.QLabel(f"<b>{_t('使うマインクラフト', 'Your Minecraft')}</b>"))
        self.chk_java = QtWidgets.QCheckBox(_t("Java版（パソコン）", "Java Edition (PC)"))
        self.chk_bedrock = QtWidgets.QCheckBox(_t("統合版（Windows・スマホ・タブレット）",
                                                  "Bedrock Edition (Windows, phone, tablet)"))
        for box in (self.chk_java, self.chk_bedrock):
            box.setChecked(True)
            box.toggled.connect(self.refresh_buttons)
            left.addWidget(box)
        self.lbl_info = QtWidgets.QLabel()
        self.lbl_info.setWordWrap(True)
        left.addWidget(self.lbl_info)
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

        self.combo_size.currentIndexChanged.connect(self.refresh)
        self.spin.valueChanged.connect(self.refresh)
        self.combo_block.currentIndexChanged.connect(self.refresh)
        self.edit_name.textChanged.connect(self.refresh_buttons)
        self.refresh()

    def command_name(self):
        return BlockWorld.command_name(self.edit_name.text())

    def cell(self):
        """1ブロックの大きさ（mm）"""
        way = self.combo_size.currentIndex()
        return (self.longest / self.spin.value(), 1000.0, 1.0)[way]

    def bodies(self):
        single = self.combo_block.currentIndex() - 1
        if single >= 0:
            number = BlockWorld.find_block(BlockWorld.SINGLE[single].id)
            return [BlockWorld.Body(t, [number] * len(t), closed) for t, _, _, closed in self.raw]
        if self.matched is None:
            self.matched = [BlockWorld.Body(t, BlockWorld.nearest_blocks(c, alpha), closed)
                            for t, c, alpha, closed in self.raw]
        return self.matched

    def refresh(self, *_args):
        self.spin.setEnabled(self.combo_size.currentIndex() == 0)
        self.grid = None
        size = self.longest / self.cell()
        lines, notes = [], []
        if not self.raw:
            notes.append(_t("この形は変換できませんでした。", "This shape could not be converted."))
        elif size > BlockWorld.MAX_BLOCKS:
            notes.append(_t(f"実物大では {size:,.0f} ブロックになり、大きすぎます（{BlockWorld.MAX_BLOCKS} まで）。"
                            "ブロック数で決めてください。",
                            f"At real size it would be {size:,.0f} blocks (limit {BlockWorld.MAX_BLOCKS}). "
                            "Set the size in blocks instead."))
        else:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                self.grid = BlockWorld.voxelize(self.bodies(), self.cell())
                self.draw()
            except Exception as e:
                FreeCAD.Console.PrintError(f"ExportMinecraft: {e}\n")
                notes.append(_t(f"変換できませんでした。{e}", f"Could not convert. {e}"))
                self.grid = None
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        if self.grid is not None:
            w, d, h = self.grid.shape
            rows = BlockWorld.materials(self.grid)
            lines.append(_t(f"<b>幅 {w} × 奥行 {d} × 高さ {h} ブロック</b>", f"<b>{w} wide x {d} deep x {h} high</b>"))
            lines.append(_t(f"全部で {sum(n for _, n in rows):,} 個", f"{sum(n for _, n in rows):,} blocks"))
            lines += [f"{_t(b.ja, b.en)}: {n:,}" for b, n in rows[:6]]
            if len(rows) > 6:
                lines.append(_t(f"ほか {len(rows) - 6} 種類", f"and {len(rows) - 6} more kinds"))
            if max(w, d, h) < 6:
                notes.append(_t("小さすぎて、形が分かりにくいです。", "Too small to recognize the shape."))
            if max(w, d) > FAR:
                notes.append(_t("大きいので、遠くが欠けるときは、ゲームの設定の「シミュレーション距離」を上げてから建ててください。",
                                "Large model: if far parts are missing, raise the simulation distance in the game."))
            if h > 200:
                notes.append(_t("高いので、地面の近くに建ててください（高さ 320 が上限です）。",
                                "Tall model: build it near the ground (the world ends at height 320)."))
        self.lbl_info.setText("<br>".join(lines + [f"<span style='color:#b34700;'>{x}</span>" for x in notes]))
        self.refresh_buttons()

    def refresh_buttons(self, *_args):
        self.btn_ok.setEnabled(self.grid is not None and bool(self.command_name())
                               and (self.chk_java.isChecked() or self.chk_bedrock.isChecked()))

    def draw(self):
        """できあがりの見本"""
        w, h = 400, 500
        colors, flat = BlockWorld.picture(self.grid)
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
class Tool_ExportMinecraft:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "export_minecraft.png").replace("\\", "/"),
            "MenuText": "マインクラフトに建てる",
            "ToolTip": "作った物をブロックに置き換えて、パソコン版のマインクラフトに命令1つで建てます",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        chosen = FreeCADGui.Selection.getSelection() if doc else []
        objects = collect(chosen)
        if not objects:
            QtWidgets.QMessageBox.information(None, _t("物を選んでください", "Select an object"), _t(
                "建てたい物を選んでから、もう一度押してください。\n"
                "モデル一覧で、Ctrlキーを押しながら複数選べます。",
                "Select what you want to build, then run this tool again.\nHold Ctrl to select several items."))
            return
        title = chosen[0].Label if len(chosen) == 1 else doc.Label
        name = (BlockWorld.command_name(title) or BlockWorld.command_name(chosen[0].Name) or "model")
        try:
            dlg = ExportMinecraftDialog(objects, name, parent=FreeCADGui.getMainWindow())
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportMinecraft: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"この形は変換できませんでした。\n{e}", f"This shape could not be converted.\n{e}"))
            return
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted or dlg.grid is None:
            return
        start = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~")
        parent = QtWidgets.QFileDialog.getExistingDirectory(
            None, _t("保存先のフォルダーを選ぶ", "Choose a folder"), start)
        if not parent:
            return
        base = file_name(title)
        folder, number = os.path.join(parent, f"{base}_Minecraft"), 2
        while os.path.exists(folder):           # 前に書き出した物は上書きしない
            folder, number = os.path.join(parent, f"{base}_Minecraft_{number}"), number + 1
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("マインクラフトに建てる", "Build in Minecraft"),
                          initial_text=_t("書き出しています...", "Exporting..."))
                write_all(folder, dlg.command_name(), title, dlg.grid,
                          dlg.chk_java.isChecked(), dlg.chk_bedrock.isChecked())
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportMinecraft: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"書き出せませんでした。\n{e}", f"Could not export.\n{e}"))
            return
        QtWidgets.QMessageBox.information(None, _t("書き出しました", "Exported"), _t(
            f"{folder}\n\n入れ方と、建てる命令は、README.txt に書いてあります。",
            f"{folder}\n\nSee README.txt for how to install it and the command to type."))
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder))


FreeCADGui.addCommand("Ring_ExportMinecraft", Tool_ExportMinecraft())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ExportGameEngine.py
"""作った物を Unity・Godot・Unreal Engine 用に書き出す"""
import os
import re
import uuid

import FreeCAD
import FreeCADGui

import Core.GameEngine as GameEngine
import Core.Progress as Progress
import Core.VRExport as VRExport
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Tool.Convert.ExportVR import FINENESS, SCALES, _write, collect, file_name, make_pieces, total_size

HEAVY = 200000          # これを超えたら、重いことを知らせる


def _t(ja, en):
    return en if get_language() == "English" else ja


def is_closed(obj):
    """中身の詰まった形か（面だけの物は、裏側が見えなくなる）"""
    if getattr(obj, "Mesh", None) is not None:
        return bool(obj.Mesh.isSolid())
    return bool(obj.Shape.Solids)


# ---------------------------------------------------------------- 書き出し
def write_all(folder, name, title, groups, targets, collision, open_faces):
    """groups は VR の座標（m、y が上）。戻り値: [行き先, ...]"""
    done = []
    exact, simple, moving = (collision == k for k in (GameEngine.EXACT, GameEngine.SIMPLE, GameEngine.MOVING))
    if "unity" in targets:
        where = os.path.join(folder, "Unity", name)
        body, mtl, looks = GameEngine.unity_obj(groups, f"{name}.mtl")
        mark = uuid.uuid4().hex[:8]
        _write(os.path.join(where, f"{name}.obj"), body)
        _write(os.path.join(where, f"{name}.mtl"), mtl)
        _write(os.path.join(where, "Editor", f"ClickFactorySetup_{mark}.cs"),
               GameEngine.unity_script(f"{name}.obj", collision, looks, mark))
        text = _t(
            "■ Unity への入れ方\n"
            f"1. この {name} フォルダーを、Editor フォルダーも含めて丸ごと、Unity の「Project」の Assets に入れます。\n"
            f"2. {name}（四角い絵の付いた物）を、シーンへ引っぱって置きます。大きさは 1 = 1 m です。\n\n"
            "Editor フォルダーの .cs ファイルが、当たり判定と金属の見え方を自動で付けます。\n"
            f"付いていないときは、{name}.obj を右クリックして「Reimport」を押してください。\n",
            "* How to use it in Unity\n"
            f"1. Drop this whole {name} folder, including Editor, into Assets in the Project window.\n"
            f"2. Drag {name} into the scene. The scale is 1 = 1 m.\n\n"
            "The .cs file in the Editor folder adds the colliders and the metal look by itself.\n"
            f"If they are missing, right-click {name}.obj and choose Reimport.\n")
        if moving:
            text += _t("\n全体が1つの動く物（Rigidbody）になります。\n", "\nThe whole model becomes one moving object (Rigidbody).\n")
        if open_faces:
            text += _t("\n厚みのない面は、裏側が見えません。材質の Render Face を Both にすると見えます（URP の場合）。\n",
                       "\nSurfaces without thickness are invisible from behind. In URP set Render Face to Both.\n")
        _write(os.path.join(where, "README.txt"), "\ufeff" + text)
        done.append("Unity")
    if "godot" in targets:
        where = os.path.join(folder, "Godot")
        _write(os.path.join(where, f"{name}.glb"), GameEngine.godot_glb(groups, title, collision, open_faces))
        note = {
            GameEngine.NONE: _t("当たり判定は付いていません。", "It has no collision."),
            GameEngine.EXACT: _t("形どおりの当たり判定（StaticBody3D）が付きます。", "Exact collision (StaticBody3D) is added."),
            GameEngine.SIMPLE: _t("かんたんな当たり判定（穴やくぼみのない形）が付きます。",
                                  "Simple collision (a convex shape without holes or hollows) is added."),
            GameEngine.MOVING: _t("部品ごとに、物理で動く物（RigidBody3D）になります。",
                                  "Each part becomes a moving object (RigidBody3D)."),
        }[collision]
        _write(os.path.join(where, "README.txt"), "\ufeff" + _t(
            "■ Godot 4 への入れ方\n"
            f"1. {name}.glb を、Godot の「ファイルシステム」へ引っぱって入れます。\n"
            "2. 入った物を、3D の画面へ引っぱって置きます。大きさは 1 = 1 m です。\n\n"
            f"{note}\n名前の最後の印（-col など）で決まるので、名前は変えずに読み込んでください。\n",
            "* How to use it in Godot 4\n"
            f"1. Drag {name}.glb into the FileSystem dock.\n"
            "2. Drag it into the 3D view. The scale is 1 = 1 m.\n\n"
            f"{note}\nThis is decided by the end of the node names (such as -col), so do not rename them before importing.\n"))
        done.append("Godot")
    if "unreal" in targets:
        where = os.path.join(folder, "Unreal")
        _write(os.path.join(where, f"{name}.glb"), GameEngine.unreal_glb(groups, title, open_faces))
        text = _t(
            "■ Unreal Engine 5 への入れ方\n"
            "1. 部品の並びを保って置くには、「File」→「Import Into Level...」を選びます。\n"
            f"2. {name}.glb と、保存するフォルダーを選んで読み込みます。大きさは自動で合います。\n\n",
            "* How to use it in Unreal Engine 5\n"
            "1. To keep the arrangement of the parts, choose File > Import Into Level...\n"
            f"2. Select {name}.glb and a folder, then import. The size is converted for you.\n\n")
        if exact:
            text += _t(
                "■ 形どおりの当たり判定にする（穴を通る、上を歩くなど）\n"
                "  読み込んだ Static Mesh を開き、「Collision Complexity」を「Use Complex Collision As Simple」にします。\n",
                "* For exact collision (walking through holes, on top of roads and so on)\n"
                "  Open the imported Static Mesh and set Collision Complexity to Use Complex Collision As Simple.\n")
        elif simple or moving:
            text += _t("読み込みの画面の「Import Collisions」がオンなら、かんたんな当たり判定が自動で付きます。\n",
                       "With Import Collisions on in the import window, simple collision is added for you.\n")
            if moving:
                text += _t("物理で動かすには、置いた物の「Simulate Physics」をオンにします（可動性は Movable）。\n",
                           "To make it move, turn on Simulate Physics on the placed object (Mobility: Movable).\n")
        else:
            text += _t("当たり判定が要らないときは、読み込みの画面の「Import Collisions」をオフにします。\n",
                       "To leave out collision, turn off Import Collisions in the import window.\n")
        _write(os.path.join(where, "README.txt"), "\ufeff" + text)
        done.append("Unreal Engine")
    return done


# ---------------------------------------------------------------- 画面
class ExportGameEngineDialog(TranslatedDialog):
    def __init__(self, objects, title, parent=None):
        super(ExportGameEngineDialog, self).__init__(parent)
        self.objects, self.model_name = objects, title
        self.cache = {}
        self.setWindowTitle(_t("ゲーム制作ソフトに書き出す", "Export to Game Engines"))
        self.resize(520, 520)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(_t(f"書き出す部品: {len(objects)} 個", f"Parts to export: {len(objects)}")))
        layout.addWidget(QtWidgets.QLabel(f"<b>{_t('行き先（いくつでも選べます）', 'Destinations (choose any)')}</b>"))
        self.targets = {}
        for key, label in (("unity", _t("Unity（OBJ と、自動設定のスクリプト）", "Unity (OBJ and a setup script)")),
                           ("godot", "Godot 4 (GLB)"), ("unreal", "Unreal Engine 5 (GLB)")):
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

        self.combo_hit = _combo(_t("当たり判定:", "Collision:"), [
            _t("なし（飾り）", "None (decoration)"),
            _t("形どおり（建物・道路など、動かない物）", "Exact (buildings, roads and other fixed things)"),
            _t("かんたん（小物など、動かない物。軽い）", "Simple (small fixed things; light)"),
            _t("物理で動く物（転がる・倒れる）", "Moving object (rolls and falls)")], 1)
        self.combo_scale = _combo(_t("大きさ:", "Size:"), [
            _t("実物大", "Real size"), _t("10倍（指輪など小さな物）", "10x (rings and small items)"),
            _t("1/10", "1/10"), _t("1/50", "1/50"), _t("1/100", "1/100"),
            _t("1000倍（1 mm = 1 m の図面で作った物）", "1000x (made from a 1 mm = 1 m drawing)")])
        self.combo_fine = _combo(_t("きれいさ:", "Quality:"), [
            _t("軽い", "Light"), _t("標準", "Standard"), _t("きれい（重い）", "Fine (heavy)")], 1)
        self.surfaces = ("plain", "plastic", "metal", "glass", "stone")
        self.combo_surface = _combo(_t("材質:", "Material:"), [
            _t("今の色のまま", "Keep current look"), _t("プラスチック", "Plastic"), _t("金属", "Metal"),
            _t("ガラス", "Glass"), _t("コンクリート・石", "Concrete / stone")])
        self.chk_join = QtWidgets.QCheckBox(_t("部品を1つにまとめる", "Join the parts into one"))
        self.chk_join.setEnabled(len(objects) > 1)
        self.chk_join.toggled.connect(self.refresh)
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
        self.open_faces = not all(is_closed(o) for o in objects)
        self.refresh()

    def chosen(self):
        return [k for k, box in self.targets.items() if box.isChecked()]

    def collision(self):
        return self.combo_hit.currentIndex()

    def groups(self):
        """今の設定での形（VR の座標）。[(名前, [Piece, ...]), ...]"""
        fine = self.combo_fine.currentIndex()
        key = (fine, self.surfaces[self.combo_surface.currentIndex()])
        if key not in self.cache:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                gap = max(total_size(self.objects) / FINENESS[fine], 1e-4)
                self.cache[key] = [(o.Label, make_pieces([o], *key, gap=gap)) for o in self.objects]
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        found = [(label, some) for label, some in self.cache[key] if some]
        if not found:
            return []
        flat = VRExport.to_vr([p for _, some in found for p in some], SCALES[self.combo_scale.currentIndex()], True)
        if self.chk_join.isChecked():
            return GameEngine.clean_names([(self.model_name, VRExport.merge(flat))])
        out, at = [], 0
        for label, some in found:
            out.append((label, flat[at:at + len(some)]))
            at += len(some)
        return GameEngine.clean_names(out)

    def refresh(self, *_args):
        try:
            groups = self.groups()
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportGameEngine: {e}\n")
            groups = []
        if not groups:
            self.lbl_info.setText(_t("この形は三角形に変換できませんでした。", "This shape could not be converted."))
            self.btn_ok.setEnabled(False)
            return
        pieces = [p for _, some in groups for p in some]
        low, high = VRExport.bounds(pieces)
        w, h, d = (b - a for a, b in zip(low, high))
        n = VRExport.count(pieces)
        lines = [_t(f"<b>ゲームでの大きさ: 幅 {w:.3g} × 奥行 {d:.3g} × 高さ {h:.3g} m</b>",
                    f"<b>Size in the game: {w:.3g} x {d:.3g} x {h:.3g} m (W x D x H)</b>"),
                 _t(f"三角形: {n:,} 個、部品: {len(groups)} 個", f"{n:,} triangles in {len(groups)} parts")]
        notes = []
        if max(w, h, d) < 0.05:
            notes.append(_t("とても小さいです。「10倍」を選ぶと扱いやすくなります。",
                            "This is very small. 10x makes it easier to handle."))
        if n > HEAVY:
            notes.append(_t("三角形が多く、重くなるかもしれません。「軽い」を試してください。",
                            "Many triangles: it may be slow. Try Light."))
        if self.collision() == GameEngine.MOVING and len(groups) > 1:
            notes.append(_t("部品がばらばらに動きます。1つの物として動かすなら、「部品を1つにまとめる」に印を付けてください。",
                            "The parts will move separately. Tick \"Join the parts into one\" to move them together."))
        if self.collision() in (GameEngine.SIMPLE, GameEngine.MOVING):
            notes.append(_t("当たり判定は、穴やくぼみを埋めた形になります。", "The collision shape fills holes and hollows."))
        if self.collision() == GameEngine.EXACT and "unreal" in self.chosen():
            notes.append(_t("Unrealでは、読み込んだ後に設定を1つ変えます（README.txt に書きます）。",
                            "In Unreal, change one setting after importing (see README.txt)."))
        self.lbl_info.setText("<br>".join(lines + [f"<span style='color:#b34700;'>{x}</span>" for x in notes]))
        self.btn_ok.setEnabled(bool(self.chosen()))


# ---------------------------------------------------------------- コマンド
class Tool_ExportGameEngine:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "export_game_engine.png").replace("\\", "/"),
            "MenuText": "ゲーム制作ソフトに書き出す",
            "ToolTip": "作った物を、大きさ・色・当たり判定を付けて、Unity・Godot・Unreal Engineで使える形にします",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        chosen = FreeCADGui.Selection.getSelection() if doc else []
        objects = collect(chosen)
        if not objects:
            QtWidgets.QMessageBox.information(None, _t("物を選んでください", "Select an object"), _t(
                "ゲームに持っていきたい物を選んでから、もう一度押してください。\n"
                "モデル一覧で、Ctrlキーを押しながら複数選べます。",
                "Select what you want to use in your game, then run this tool again.\nHold Ctrl to select several items."))
            return
        title = chosen[0].Label if len(chosen) == 1 else doc.Label
        dlg = ExportGameEngineDialog(objects, title, parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        start = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~")
        parent = QtWidgets.QFileDialog.getExistingDirectory(
            None, _t("保存先のフォルダーを選ぶ", "Choose a folder"), start)
        if not parent:
            return
        base = file_name(title)
        name = re.sub(r"[^A-Za-z0-9_-]+", "_", base).strip("_") or "model"
        folder, number = os.path.join(parent, f"{base}_Game"), 2
        while os.path.exists(folder):           # 前に書き出した物は上書きしない
            folder, number = os.path.join(parent, f"{base}_Game_{number}"), number + 1
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("ゲーム制作ソフトに書き出す", "Export to Game Engines"),
                          initial_text=_t("書き出しています...", "Exporting..."))
                done = write_all(folder, name, title, dlg.groups(), dlg.chosen(), dlg.collision(), dlg.open_faces)
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportGameEngine: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"書き出せませんでした。\n{e}", f"Could not export.\n{e}"))
            return
        QtWidgets.QMessageBox.information(None, _t("書き出しました", "Exported"), _t(
            f"{folder}\n\n" + "\n".join(f"・{r}" for r in done) + "\n\n入れ方は、それぞれの README.txt に書いてあります。",
            f"{folder}\n\n" + "\n".join(f"- {r}" for r in done) + "\n\nSee README.txt in each folder for how to import it."))
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder))


FreeCADGui.addCommand("Ring_ExportGameEngine", Tool_ExportGameEngine())

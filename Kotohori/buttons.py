# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""「ボタン」の画面。会話で作った物をボタンにし、寸法を入れるだけで作る"""
import base64
import os

import FreeCAD
import FreeCADGui

from . import recipe, state, tools
from .lang import show, tr
from .qt import QtCore, QtGui, QtWidgets
from .toolspec import ToolError

MODES = (("input", tr("入力欄にする", "Input box")), ("link", tr("連動させる", "Follow")), ("fixed", tr("固定する", "Fixed")))
FILTER = tr("KOTOHORIのボタン (*.json)", "KOTOHORI button (*.json)")


def names():
    """Ollamaに教えるボタンの名前と寸法"""
    return [(r["name"], {i["name"]: i["default"] for i in r["inputs"]}) for r in recipe.load_all()[0]]


def _guard(func):
    """失敗しても画面を止めず、理由を日本語で見せる"""
    def run(*args):
        try:
            return func(*args)
        except ToolError as e:
            state.say(show(str(e)), True)
        except Exception as e:
            FreeCAD.Console.PrintError(f"[KOTOHORI] {type(e).__name__}: {e}\n")
            state.say(tr(f"うまくいきませんでした（{type(e).__name__}: {e}）", f"It did not work ({type(e).__name__}: {e})"), True)
        return None
    return run


def _wait(func, *args):
    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
    try:
        return func(*args)
    finally:
        QtWidgets.QApplication.restoreOverrideCursor()


def _ok_cancel(dialog, words):
    box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    box.button(QtWidgets.QDialogButtonBox.Ok).setText(words)
    box.button(QtWidgets.QDialogButtonBox.Cancel).setText(tr("やめる", "Cancel"))
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    return box


def _run(dialog):
    return (dialog.exec if hasattr(dialog, "exec") else dialog.exec_)() == QtWidgets.QDialog.Accepted


def _picture(data):
    pix = QtGui.QPixmap()
    try:
        pix.loadFromData(base64.b64decode(data.get("image", "")))
    except ValueError:
        pass
    return QtGui.QIcon(os.path.join(state.ICONS, "buttons.svg")) if pix.isNull() else QtGui.QIcon(pix)


class SizeDialog(QtWidgets.QDialog):
    """ボタンを押したときの入力画面"""

    def __init__(self, data):
        super().__init__(FreeCADGui.getMainWindow())
        self.setWindowTitle(data["name"])
        form, self.boxes = QtWidgets.QFormLayout(self), {}
        if not data["inputs"]:
            form.addRow(QtWidgets.QLabel(tr("変えられる寸法はありません。保存したときの形で作ります。", "There are no sizes to change. It will be built as saved.")))
        for i in data["inputs"]:
            if i.get("whole"):
                box = QtWidgets.QSpinBox()
                box.setRange(1, 500)
                box.setValue(int(i["default"]))
            else:
                box = QtWidgets.QDoubleSpinBox()
                box.setDecimals(2)
                box.setRange(-100000, 100000)
                box.setValue(float(i["default"]))
            self.boxes[i["name"]] = (box, box.value(), i["default"])
            form.addRow(show(i["name"]).replace("_", " "), box)
        form.addRow(_ok_cancel(self, tr("作る", "Build")))

    def values(self):
        """触っていない欄は、丸める前の元の値を使う"""
        return {k: box.value() for k, (box, first, _d) in self.boxes.items() if box.value() != first}


class SaveDialog(QtWidgets.QDialog):
    """どの寸法を入力欄にするかを選ぶ画面"""

    def __init__(self, label, rows):
        super().__init__(FreeCADGui.getMainWindow())
        self.setWindowTitle(tr("ボタンにする", "Save as Button"))
        self.resize(620, 460)
        self.rows = rows
        box = QtWidgets.QVBoxLayout(self)
        self.name = QtWidgets.QLineEdit(label)
        form = QtWidgets.QFormLayout()
        form.addRow(tr("ボタンの名前", "Button name"), self.name)
        box.addLayout(form)
        words = QtWidgets.QLabel(tr("次に作るとき、変えたい寸法を「入力欄にする」にします。名前は書き換えられます。\n"
                                 "「連動させる」は、ほかの寸法に合わせて自動で動きます。",
            "Set the sizes you want to change next time to \"Input box\". You can rename them.\n"
            "\"Follow\" moves automatically with another size."))
        words.setWordWrap(True)
        box.addWidget(words)
        self.table = QtWidgets.QTableWidget(len(rows), 4)
        self.table.setHorizontalHeaderLabels([tr("寸法の名前", "Size name"), tr("今の値", "Current value"), tr("あつかい", "Setting"), tr("連動のしかた", "How it follows")])
        self.choices = []
        for n, r in enumerate(rows):
            self.table.setItem(n, 0, QtWidgets.QTableWidgetItem(r["name"]))
            rule = r["template"].format(rows[r["source"]]["name"]) if r["source"] is not None else ""
            for col, text in ((1, f"{r['value']:g}"), (3, rule)):
                item = QtWidgets.QTableWidgetItem(text)
                item.setFlags(QtCore.Qt.ItemIsEnabled)
                self.table.setItem(n, col, item)
            choice = QtWidgets.QComboBox()
            keys = [k for k, _w in MODES if k != "link" or r["source"] is not None]
            choice.addItems([w for k, w in MODES if k in keys])
            choice.setCurrentIndex(keys.index(r["mode"]))
            self.table.setCellWidget(n, 2, choice)
            self.choices.append((choice, keys))
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
        box.addWidget(self.table, 1)
        box.addWidget(_ok_cancel(self, tr("ボタンにする", "Save as button")))

    def result_rows(self):
        return [dict(r, name=self.table.item(n, 0).text(), mode=keys[choice.currentIndex()])
                for n, (r, (choice, keys)) in enumerate(zip(self.rows, self.choices))]


def pick():
    """ボタンにする立体。選んでいればそれ、なければ見えている立体が1つのときだけ自動で選ぶ"""
    doc = FreeCAD.ActiveDocument
    if doc is None:
        raise ToolError(tr("先に、ボタンにしたい物を作ってください。", "First make something to turn into a button."))
    chosen = [s.Object for s in FreeCADGui.Selection.getSelectionEx(doc.Name)]
    if not chosen:
        chosen = [o for o in doc.Objects if getattr(o, "ViewObject", None) is not None and o.ViewObject.Visibility
                  and getattr(o, "Shape", None) is not None and not o.Shape.isNull() and o.Shape.Solids]
    if len(chosen) != 1:
        raise ToolError(tr("ボタンにしたい立体を、左のモデルツリーで1つだけ選んでから押してください。",
            "Select exactly one solid in the model tree on the left, then press this button."))
    return doc, tools._solid(doc, chosen[0].Name)


class Shelf(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        box = QtWidgets.QVBoxLayout(self)
        words = QtWidgets.QLabel(tr("会話で作った物を、AIなしで何度でも作れるボタンにします。",
            "Turn what you made by talking into a button you can use again without AI."))
        words.setWordWrap(True)
        make = QtWidgets.QPushButton(tr("選んだ物をボタンにする", "Turn selection into a button"))
        make.setStyleSheet("QPushButton{padding:8px;font-weight:bold;background:#1B365D;color:white;border-radius:4px;}")
        make.clicked.connect(lambda *_a: _guard(self.make)())
        bring = QtWidgets.QPushButton(tr("もらったボタンを取り込む", "Import a shared button"))
        bring.clicked.connect(lambda *_a: _guard(self.bring)())
        self.area = QtWidgets.QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setMinimumHeight(180)
        for w in (words, make):
            box.addWidget(w)
        box.addWidget(self.area, 1)
        box.addWidget(bring)
        self.refresh()

    def refresh(self):
        good, bad = recipe.load_all()
        inner = QtWidgets.QWidget()
        grid = QtWidgets.QGridLayout(inner)
        for n, data in enumerate(good):
            b = QtWidgets.QToolButton()
            b.setIcon(_picture(data))
            b.setIconSize(QtCore.QSize(112, 84))
            b.setText(data["name"])
            b.setToolTip(tr("寸法：", "Sizes: ") + (tr("、", ", ").join(show(i["name"]) for i in data["inputs"]) or tr("変更なし", "none")) + tr("\n右の▼から、配る・消すができます", "\nUse the arrow on the right to share or delete"))
            b.setToolButtonStyle(QtCore.Qt.ToolButtonTextUnderIcon)
            b.setPopupMode(QtWidgets.QToolButton.MenuButtonPopup)
            b.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            menu = QtWidgets.QMenu(b)
            for text, func in ((tr("配るためのファイルに出す", "Save to a file for sharing"), self.give), (tr("このボタンを消す", "Delete this button"), self.drop)):
                menu.addAction(text).triggered.connect(lambda *_a, f=func, k=data["name"]: _guard(f)(k))
            b.setMenu(menu)
            b.clicked.connect(lambda *_a, k=data["name"]: _guard(self.press)(k))
            grid.addWidget(b, n // 2, n % 2)
        if not good:
            hint = QtWidgets.QLabel(tr("まだボタンはありません。\n\n1. ClaudeかOllamaで、物を1つ作ります。\n"
                                    "2. 左のモデルツリーで、できた物を選びます。\n3. 上の「選んだ物をボタンにする」を押します。",
                "No buttons yet.\n\n1. Make something with Claude or Ollama.\n"
                "2. Select it in the model tree on the left.\n3. Press \"Turn selection into a button\" above."))
            hint.setWordWrap(True)
            grid.addWidget(hint, 0, 0)
        if bad:
            grid.addWidget(QtWidgets.QLabel(tr("読めなかったファイル：", "Files that could not be read: ") + tr("、", ", ").join(bad)), len(good) // 2 + 1, 0, 1, 2)
        grid.setRowStretch(len(good) // 2 + 2, 1)
        self.area.setWidget(inner)

    def make(self):
        doc, obj = pick()
        steps, ids = recipe.extract(doc, obj)
        dialog = SaveDialog(obj.Label, recipe.suggest(steps, ids[obj.Name]))
        if not _run(dialog):
            return
        name = dialog.name.text().strip()
        path = recipe.path_of(name)
        if os.path.exists(path) and not self._ask(tr(f"「{name}」はもうあります。新しい内容に置き換えますか？", f"\"{name}\" already exists. Replace it?")):
            return
        inputs, rules = recipe.rows_to_rules(dialog.result_rows())
        data, notes = _wait(recipe.make, doc, obj, name, inputs, rules, steps, ids[obj.Name], recipe.picture(doc, obj))
        recipe.save(data)
        self.refresh()
        state.say(tr(f"「{data['name']}」のボタンができました。同じ形に作り直せることも確かめました。",
            f"The button \"{data['name']}\" is ready. It was checked that it rebuilds the same shape.")
                  + ("\n\n" + "\n".join(map(show, notes)) if notes else ""))

    def press(self, name):
        data = recipe.load(name)
        dialog = SizeDialog(data)
        if not _run(dialog):
            return
        doc = tools._doc(create=True)
        obj = _wait(recipe.press, doc, data, dialog.values())
        view = FreeCADGui.getDocument(doc.Name).ActiveView
        if hasattr(view, "fitAll"):
            view.viewIsometric()
            view.fitAll()
        FreeCAD.Console.PrintMessage(tr(f"[KOTOHORI] ボタン「{name}」: 完了（{obj.Name}）\n",
            f"[KOTOHORI] Button \"{name}\": done ({obj.Name})\n"))

    def give(self, name):
        data = recipe.load(name)
        path = QtWidgets.QFileDialog.getSaveFileName(self, tr("ボタンをファイルに出す", "Save Button to a File"), name + ".json", FILTER)[0]
        if path:
            recipe.write(data, path)
            state.say(tr("ファイルに出しました。もらった人は「もらったボタンを取り込む」から使えます。",
                "Saved. Others can load it with \"Import a shared button\"."))

    def bring(self):
        path = QtWidgets.QFileDialog.getOpenFileName(self, tr("ボタンを取り込む", "Import a Button"), "", FILTER)[0]
        if not path:
            return
        data = recipe.read(path)
        if os.path.exists(recipe.path_of(data["name"])) and not self._ask(
                tr(f"「{data['name']}」はもうあります。取り込む内容に置き換えますか？",
                    f"\"{data['name']}\" already exists. Replace it with the imported one?")):
            return
        recipe.save(data)
        self.refresh()
        state.say(tr(f"「{data['name']}」を取り込みました。", f"\"{data['name']}\" was imported."))

    def drop(self, name):
        if self._ask(tr(f"「{name}」のボタンを消しますか？ 元には戻せません。\n作った立体は消えません。",
            f"Delete the button \"{name}\"? This cannot be undone.\nSolids you made with it stay.")):
            recipe.remove(name)
            QtCore.QTimer.singleShot(0, self.refresh)

    def _ask(self, words):
        box = QtWidgets.QMessageBox
        return box.question(self, "KOTOHORI", words) == box.Yes

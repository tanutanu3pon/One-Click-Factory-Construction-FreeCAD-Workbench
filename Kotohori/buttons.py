# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""「ボタン」の画面。会話で作った物をボタンにし、寸法を入れるだけで作る"""
import base64
import os

import FreeCAD
import FreeCADGui

from . import recipe, state, store, tools
from .lang import show, tr
from .qt import QtCore, QtGui, QtWidgets
from .toolspec import ToolError

MODES = (("input", tr("入力欄にする", "Input box")), ("link", tr("連動させる", "Follow")), ("fixed", tr("固定する", "Fixed")))
FILTER = tr("KOTOHORIのボタン (*.json)", "KOTOHORI button (*.json)")
COLUMNS = 2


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


def _ask(words):
    box = QtWidgets.QMessageBox
    return box.question(FreeCADGui.getMainWindow(), "KOTOHORI", words) == box.Yes


def _line(title, label, text=""):
    """1行の文字をたずねる。やめたら None"""
    text, ok = QtWidgets.QInputDialog.getText(FreeCADGui.getMainWindow(), title, label, QtWidgets.QLineEdit.Normal, text)
    return text.strip() if ok else None


class SizeDialog(QtWidgets.QDialog):
    """寸法の入力画面。name があれば、寸法の組を選んだり残したりできる"""

    def __init__(self, data, name=None, now=None, words=""):
        super().__init__(FreeCADGui.getMainWindow())
        self.data, self.name, self.now = data, name, now
        self.setWindowTitle(data["name"])
        form, self.boxes = QtWidgets.QFormLayout(self), {}
        if data.get("note"):
            note = QtWidgets.QLabel(data["note"])
            note.setTextFormat(QtCore.Qt.PlainText)
            note.setWordWrap(True)
            form.addRow(note)
        if not data["inputs"]:
            form.addRow(QtWidgets.QLabel(tr("変えられる寸法はありません。保存したときの形で作ります。", "There are no sizes to change. It will be built as saved.")))
        self.choice = QtWidgets.QComboBox()
        if data["inputs"]:
            form.addRow(tr("寸法の組", "Set of sizes"), self.choice)
        for i in data["inputs"]:
            if i.get("whole"):
                box = QtWidgets.QSpinBox()
                box.setRange(1, 500)
            else:
                box = QtWidgets.QDoubleSpinBox()
                box.setDecimals(2)
                box.setRange(-100000, 100000)
            self.boxes[i["name"]] = [box, None, i["default"]]
            form.addRow(show(i["name"]).replace("_", " "), box)
        if name and data["inputs"]:
            row = QtWidgets.QHBoxLayout()
            keep, self.forget = QtWidgets.QPushButton(tr("この寸法を残す…", "Keep these sizes...")), QtWidgets.QPushButton(tr("この組を消す", "Delete this set"))
            keep.clicked.connect(lambda *_a: _guard(self._keep)())
            self.forget.clicked.connect(lambda *_a: _guard(self._forget)())
            for b in (keep, self.forget):
                b.setAutoDefault(False)
                row.addWidget(b)
            form.addRow(row)
        form.addRow(_ok_cancel(self, words or tr("作る", "Build")))
        self._fill_choices("last" if now is None and data.get("last") else "now" if now else "first")
        self.choice.currentIndexChanged.connect(lambda *_a: self._use())
        self._use()

    def _fill_choices(self, want):
        """選ぶ欄を並べ直す。want は (種類, 名前) か、種類"""
        self.rows = [("now", tr("今の寸法", "Current sizes"), self.now)] if self.now else []
        self.rows.append(("first", tr("保存したときの寸法", "Sizes when saved"), {}))
        if self.data.get("last") and not self.now:
            self.rows.append(("last", tr("前回の寸法", "Last used sizes"), self.data["last"]))
        self.rows += [("set", s["name"], s["values"]) for s in self.data.get("sets", [])]
        self.choice.blockSignals(True)
        self.choice.clear()
        self.choice.addItems([r[1] for r in self.rows])
        self.choice.setCurrentIndex(next((n for n, r in enumerate(self.rows) if want in (r[0], r[:2])), 0))
        self.choice.blockSignals(False)

    def _use(self):
        kind, _name, some = self.rows[max(0, self.choice.currentIndex())]
        for i in self.data["inputs"]:
            slot = self.boxes[i["name"]]
            exact = some.get(i["name"], i["default"])
            slot[0].setValue(int(exact) if i.get("whole") else float(exact))
            slot[1:] = [slot[0].value(), exact]
        if self.name and self.data["inputs"]:
            self.forget.setEnabled(kind == "set")

    def _keep(self):
        kind, title, _some = self.rows[self.choice.currentIndex()]
        title = _line(tr("寸法を残す", "Keep Sizes"), tr("この寸法の組の名前（例: 大、来客用）", "Name for these sizes (e.g. Large, For guests)"), title if kind == "set" else "")
        if not title:
            return
        if any(s["name"] == store.title_of(title) for s in self.data.get("sets", [])) and not _ask(tr(f"「{title}」はもうあります。今の寸法に置き換えますか？", f"\"{title}\" already exists. Replace it with these sizes?")):
            return
        self.data = store.add_set(self.name, title, self.values())
        self._fill_choices(("set", store.title_of(title)))
        self._use()

    def _forget(self):
        kind, title, _some = self.rows[self.choice.currentIndex()]
        if kind == "set" and _ask(tr(f"寸法の組「{title}」を消しますか？", f"Delete the set of sizes \"{title}\"?")):
            self.data = store.drop_set(self.name, title)
            self._fill_choices("first")
            self._use()

    def values(self):
        """触っていない欄は、丸める前の元の値を使う"""
        return {k: exact if box.value() == first else box.value() for k, (box, first, exact) in self.boxes.items()}


class WordsDialog(QtWidgets.QDialog):
    """名前・分類・メモを変える画面"""

    def __init__(self, data, groups):
        super().__init__(FreeCADGui.getMainWindow())
        self.setWindowTitle(tr("名前・分類・メモ", "Name, Group and Note"))
        self.resize(420, 260)
        form = QtWidgets.QFormLayout(self)
        self.name, self.group = QtWidgets.QLineEdit(data["name"]), group_box(groups, data.get("group", ""))
        self.note = QtWidgets.QPlainTextEdit(data.get("note", ""))
        for words, box in ((tr("ボタンの名前", "Button name"), self.name), (tr("分類", "Group"), self.group), (tr("メモ", "Note"), self.note)):
            form.addRow(words, box)
        form.addRow(_ok_cancel(self, tr("変える", "Change")))


class PickDialog(QtWidgets.QDialog):
    """一覧から1つ選ぶ画面"""

    def __init__(self, title, words, rows, yes):
        super().__init__(FreeCADGui.getMainWindow())
        self.setWindowTitle(title)
        self.resize(480, 300)
        box = QtWidgets.QVBoxLayout(self)
        label = QtWidgets.QLabel(words)
        label.setWordWrap(True)
        self.list = QtWidgets.QListWidget()
        self.list.addItems(rows)
        self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda *_a: self.accept())
        for w in (label, self.list, _ok_cancel(self, yes)):
            box.addWidget(w)


def group_box(groups, now=""):
    """前に使った分類から選ぶか、新しく書く欄"""
    box = QtWidgets.QComboBox()
    box.setEditable(True)
    box.addItems([""] + groups)
    box.setCurrentText(now)
    box.lineEdit().setMaxLength(recipe.MAX_GROUP)
    box.lineEdit().setPlaceholderText(tr("例: 台所（空でもよい）", "e.g. Kitchen (optional)"))
    return box


def show_all(doc):
    view = FreeCADGui.getDocument(doc.Name).ActiveView
    if hasattr(view, "fitAll"):
        view.viewIsometric()
        view.fitAll()


@_guard
def press(name):
    """ボタンで作る。画面の一覧からも、ツールバーからも呼ばれる"""
    data = recipe.load(name)
    dialog = SizeDialog(data, name)
    if not _run(dialog):
        return
    values = dialog.values()
    doc = tools._doc(create=True)
    obj = _wait(recipe.press, doc, data, values)
    store.remember(name, values)
    show_all(doc)
    FreeCAD.Console.PrintMessage(tr(f"[KOTOHORI] ボタン「{name}」: 完了（{obj.Name}）\n",
        f"[KOTOHORI] Button \"{name}\": done ({obj.Name})\n"))


@_guard
def resize():
    """ボタンで作った物を選んで、寸法を変える"""
    doc = FreeCAD.ActiveDocument
    chosen = [s.Object for s in FreeCADGui.Selection.getSelectionEx(doc.Name)] if doc else []
    chosen = chosen or [o for o in (doc.Objects if doc else []) if getattr(o, recipe.MADE, "")]
    found = recipe.origin(chosen[0]) if len(chosen) == 1 else None
    if found is None:
        raise ToolError(tr("マイボタンで作った物を、左のモデルツリーで1つだけ選んでから押してください。",
            "Select exactly one thing you made with My Buttons in the model tree on the left, then press this."))
    dialog = SizeDialog(dict(found[0], name=chosen[0].Label), now=found[1], words=tr("作り直す", "Rebuild"))
    if _run(dialog):
        doc.UndoMode = 1
        new = _wait(recipe.resize, doc, chosen[0], dialog.values())
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, new.Name)


class SaveDialog(QtWidgets.QDialog):
    """どの寸法を入力欄にするかを選ぶ画面"""

    def __init__(self, label, rows, groups=()):
        super().__init__(FreeCADGui.getMainWindow())
        self.setWindowTitle(tr("ボタンにする", "Save as Button"))
        self.resize(620, 460)
        self.rows = rows
        box = QtWidgets.QVBoxLayout(self)
        self.name = QtWidgets.QLineEdit(label)
        form = QtWidgets.QFormLayout()
        self.group, self.note = group_box(list(groups)), QtWidgets.QLineEdit()
        self.note.setMaxLength(recipe.MAX_NOTE)
        self.note.setPlaceholderText(tr("材料や使い方など（空でもよい）", "Material, use and so on (optional)"))
        for text, line in ((tr("ボタンの名前", "Button name"), self.name), (tr("分類", "Group"), self.group), (tr("メモ", "Note"), self.note)):
            form.addRow(text, line)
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
        change = QtWidgets.QPushButton(tr("ボタンで作った物の寸法を変える", "Resize something a button made"))
        change.clicked.connect(lambda *_a: resize())
        self.words, self.group = QtWidgets.QLineEdit(), QtWidgets.QComboBox()
        self.words.setPlaceholderText(tr("さがす", "Search"))
        self.words.setClearButtonEnabled(True)
        self.words.textChanged.connect(lambda *_a: self.draw())
        self.group.currentIndexChanged.connect(lambda *_a: self.draw())
        line = QtWidgets.QHBoxLayout()
        line.addWidget(self.words, 1)
        line.addWidget(self.group)
        bring = QtWidgets.QPushButton(tr("もらったボタンを取り込む", "Import a shared button"))
        bring.clicked.connect(lambda *_a: _guard(self.bring)())
        more, menu = QtWidgets.QPushButton(tr("控え", "Backup")), QtWidgets.QMenu(self)
        for text, func in ((tr("全部のボタンを1つのファイルに残す", "Save all buttons to one file"), self.give_all), (tr("消したボタンを戻す", "Restore a deleted button"), self.revive),
                           (tr("保存しているフォルダを開く", "Open the folder where buttons are kept"), self.open_folder)):
            menu.addAction(text).triggered.connect(lambda *_a, f=func: _guard(f)())
        more.setMenu(menu)
        last = QtWidgets.QHBoxLayout()
        last.addWidget(bring, 1)
        last.addWidget(more)
        self.area = QtWidgets.QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setMinimumHeight(180)
        for w in (words, make, change):
            box.addWidget(w)
        box.addLayout(line)
        box.addWidget(self.area, 1)
        box.addLayout(last)
        self.good, self.bad = [], []
        self.refresh()

    def refresh(self):
        """ファイルを読み直して、並べ直す"""
        self.good, self.bad = recipe.load_all()
        now, names = self.group.currentData(), store.groups(self.good)
        self.group.blockSignals(True)
        self.group.clear()
        self.group.addItem(tr("すべての分類", "All groups"), "")
        for g in names:
            self.group.addItem(g, g)
        self.group.setCurrentIndex(names.index(now) + 1 if now in names else 0)
        self.group.setVisible(bool(names))
        self.group.blockSignals(False)
        self.draw()

    def draw(self):
        from . import bar
        inner = QtWidgets.QWidget()
        grid = QtWidgets.QGridLayout(inner)
        found, pins = store.find(self.good, self.words.text(), self.group.currentData() or ""), bar.pinned()
        for n, data in enumerate(found):
            name = data["name"]
            b = QtWidgets.QToolButton()
            b.setIcon(_picture(data))
            b.setIconSize(QtCore.QSize(112, 84))
            b.setText(name)
            tip = [data["note"]] if data.get("note") else []
            tip.append(tr("寸法：", "Sizes: ") + (tr("、", ", ").join(show(i["name"]) for i in data["inputs"]) or tr("変更なし", "none")))
            if data.get("sets"):
                tip.append(tr("寸法の組：", "Sets of sizes: ") + tr("、", ", ").join(x["name"] for x in data["sets"]))
            b.setToolTip("\n".join(tip + [tr("右の▼から、名前の変更・配る・消すなどができます", "Use the arrow on the right to rename, share, delete and more")]))
            b.setToolButtonStyle(QtCore.Qt.ToolButtonTextUnderIcon)
            b.setPopupMode(QtWidgets.QToolButton.MenuButtonPopup)
            b.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            menu = QtWidgets.QMenu(b)
            for text, func in ((tr("名前・分類・メモを変える", "Change the name, group or note"), self.describe), (tr("写しを作る", "Make a copy"), self.copy),
                               (tr("ツールバーから外す", "Remove from the toolbar") if name in pins else tr("ツールバーに出す", "Put on the toolbar"), self.pin),
                               (tr("前の内容に戻す", "Go back to an earlier version"), self.go_back), (tr("配るためのファイルに出す", "Save to a file for sharing"), self.give), (tr("このボタンを消す", "Delete this button"), self.drop)):
                menu.addAction(text).triggered.connect(lambda *_a, f=func, k=name: _guard(f)(k))
            b.setMenu(menu)
            b.clicked.connect(lambda *_a, k=name: self.press(k))
            grid.addWidget(b, n // COLUMNS, n % COLUMNS)
        if not found:
            hint = QtWidgets.QLabel(tr("見つかりませんでした。", "Nothing was found.") if self.good else tr("まだボタンはありません。\n\n1. ClaudeかOllamaで、物を1つ作ります。\n"
                                    "2. 左のモデルツリーで、できた物を選びます。\n3. 上の「選んだ物をボタンにする」を押します。",
                "No buttons yet.\n\n1. Make something with Claude or Ollama.\n"
                "2. Select it in the model tree on the left.\n3. Press \"Turn selection into a button\" above."))
            hint.setWordWrap(True)
            grid.addWidget(hint, 0, 0)
        row = (len(found) + COLUMNS - 1) // COLUMNS + 1
        if self.bad:
            lost = QtWidgets.QLabel(tr("読めなかったファイル：", "Files that could not be read: ") + tr("、", ", ").join(self.bad))
            lost.setWordWrap(True)
            grid.addWidget(lost, row, 0, 1, COLUMNS)
        grid.setRowStretch(row + 1, 1)
        self.area.setWidget(inner)

    def _later(self):
        """メニューが閉じてから並べ直す"""
        from . import bar
        QtCore.QTimer.singleShot(0, self.refresh)
        QtCore.QTimer.singleShot(0, bar.refresh)

    def make(self):
        doc, obj = pick()
        steps, ids = recipe.extract(doc, obj)
        dialog = SaveDialog(obj.Label, recipe.suggest(steps, ids[obj.Name]), store.groups(self.good))
        if not _run(dialog):
            return
        name = dialog.name.text().strip()
        old = {}
        if os.path.exists(recipe.path_of(name)):
            if not _ask(tr(f"「{name}」はもうあります。新しい内容に置き換えますか？\n今の内容は控えに残り、あとで戻せます。",
                    f"\"{name}\" already exists. Replace it?\nThe current one is kept, so you can go back to it later.")):
                return
            try:
                old = recipe.load(name)
            except ToolError:
                pass
        inputs, rules = recipe.rows_to_rules(dialog.result_rows())
        data, notes = _wait(recipe.make, doc, obj, name, inputs, rules, steps, ids[obj.Name], recipe.picture(doc, obj))
        recipe.inherit(data, old, {"group": " ".join(dialog.group.currentText().split()), "note": dialog.note.text()})
        recipe.save(data)
        self._later()
        state.say(tr(f"「{data['name']}」のボタンができました。同じ形に作り直せることも確かめました。",
            f"The button \"{data['name']}\" is ready. It was checked that it rebuilds the same shape.")
                  + ("\n\n" + "\n".join(map(show, notes)) if notes else ""))

    def press(self, name):
        press(name)
        self.good, self.bad = recipe.load_all()

    def describe(self, name):
        from . import bar
        dialog = WordsDialog(recipe.load(name), store.groups(self.good))
        if not _run(dialog):
            return
        new = store.rename(name, dialog.name.text())["name"]
        store.describe(new, dialog.group.currentText(), dialog.note.toPlainText())
        bar.renamed(name, new)
        self._later()

    def copy(self, name):
        store.copy(name)
        self._later()

    def pin(self, name):
        from . import bar
        bar.pin(name, name not in bar.pinned())
        self._later()

    def go_back(self, name):
        rows = store.versions(name)
        if not rows:
            state.say(tr(f"「{name}」には、まだ前の内容がありません。置き換えたときに残ります。", f"\"{name}\" has no earlier version yet. One is kept each time you replace it."))
            return
        dialog = PickDialog(tr("前の内容に戻す", "Go Back"), tr(f"「{name}」を、どの内容に戻しますか？ 今の内容も控えに残ります。", f"Which version of \"{name}\" do you want back? The current one is kept too."),
                            [f"{when}　{sizes}" for _f, when, sizes in rows], tr("戻す", "Go back"))
        if _run(dialog) and dialog.list.currentRow() >= 0:
            store.go_back(name, rows[dialog.list.currentRow()][0])
            self._later()

    def revive(self):
        names = store.deleted()
        if not names:
            state.say(tr("消したボタンはありません。", "There are no deleted buttons."))
            return
        dialog = PickDialog(tr("消したボタンを戻す", "Restore a Button"), tr("どのボタンを戻しますか？", "Which button do you want back?"), names, tr("戻す", "Restore"))
        if _run(dialog) and dialog.list.currentRow() >= 0:
            name = names[dialog.list.currentRow()]
            store.go_back(name, store.versions(name)[0][0])
            self._later()

    def open_folder(self):
        os.makedirs(recipe.folder(), exist_ok=True)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(recipe.folder()))

    def give_all(self):
        path = QtWidgets.QFileDialog.getSaveFileName(self, tr("全部のボタンを残す", "Save All Buttons"), "KOTOHORI_buttons.json", FILTER)[0]
        if path:
            n = store.write_all(path)
            state.say(tr(f"{n} 個のボタンを1つのファイルに残しました。ほかのパソコンでは「もらったボタンを取り込む」から戻せます。",
                f"{n} buttons were saved to one file. On another computer, load it with \"Import a shared button\"."))

    def give(self, name):
        data = recipe.load(name)
        path = QtWidgets.QFileDialog.getSaveFileName(self, tr("ボタンをファイルに出す", "Save Button to a File"), name + ".json", FILTER)[0]
        if path:
            recipe.write(store.clean(data), path)
            state.say(tr("ファイルに出しました。もらった人は「もらったボタンを取り込む」から使えます。",
                "Saved. Others can load it with \"Import a shared button\"."))

    def bring(self):
        path = QtWidgets.QFileDialog.getOpenFileName(self, tr("ボタンを取り込む", "Import a Button"), "", FILTER)[0]
        if not path:
            return
        found = store.read_any(path)
        same, both = store.clashes(found), False
        if same:
            some = tr("、", ", ").join(same[:5]) + ("…" if len(same) > 5 else "")
            box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Question, "KOTOHORI", tr(f"同じ名前で、中身の違うボタンがあります（{some}）。どうしますか？",
                f"Some buttons have the same name but different contents ({some}). What do you want to do?"), QtWidgets.QMessageBox.NoButton, FreeCADGui.getMainWindow())
            keep = box.addButton(tr("両方残す", "Keep both"), QtWidgets.QMessageBox.AcceptRole)
            over = box.addButton(tr("置き換える", "Replace"), QtWidgets.QMessageBox.DestructiveRole)
            no = box.addButton(tr("やめる", "Cancel"), QtWidgets.QMessageBox.RejectRole)
            box.setDefaultButton(keep)
            box.setEscapeButton(no)
            (box.exec if hasattr(box, "exec") else box.exec_)()
            if box.clickedButton() not in (keep, over):
                return
            both = box.clickedButton() == keep
        names = store.take(found, both)
        self._later()
        state.say(tr(f"「{names[0]}」を取り込みました。", f"\"{names[0]}\" was imported.") if len(names) == 1 else tr(f"{len(names)} 個のボタンを取り込みました。", f"{len(names)} buttons were imported."))

    def drop(self, name):
        if _ask(tr(f"「{name}」のボタンを消しますか？\nあとで「控え」の「消したボタンを戻す」から戻せます。作った立体は消えません。",
            f"Delete the button \"{name}\"?\nYou can get it back with \"Restore a deleted button\" under \"Backup\". Solids you made with it stay.")):
            recipe.remove(name)
            self._later()

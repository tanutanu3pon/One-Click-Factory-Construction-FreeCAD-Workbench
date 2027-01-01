# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/DataSheet.py
"""現場の試験の画面の土台: データシートと同じ並びの表に打ち込み、すぐ計算し、エクセルの用紙・報告書とやり取りする"""
import FreeCAD

import Core.SheetFile as SheetFile
import Core.Survey as Survey
import Tool.Construction.MakeExcelSurface as Excel
from Core.Controller import TranslatedDialog
from Core.Language import names, tr as t
from Core.QtCompat import QtCore, QtGui, QtWidgets

GOOD, BAD, NOTE = "#1b7a3d", "#c62828", "#b34700"
FIRST = 2               # 値の入る最初の列（0 = 項目、1 = 単位）


class Item:
    """表の1行。kind は in（打つ所）・out（計算する所）・head（見出し）"""
    def __init__(self, key, ja, en, unit="", digits=0, kind="in"):
        self.key, self.ja, self.en, self.unit, self.digits, self.kind = key, ja, en, unit, digits, kind

    @property
    def name(self):
        return t(self.ja, self.en)


class DataDialog(TranslatedDialog):
    """ITEMS = 表の行。work() で計算し、(各列の計算結果の一覧, 説明の一覧, 注意の一覧) を返す"""
    ITEMS = ()

    def __init__(self, title, intro, names, parent=None):
        super(DataDialog, self).__init__(parent)
        self.setWindowTitle(title)
        self.resize(900, 860)
        self.names, self.fields, self.choices = list(names), [], []
        self.busy, self.columns, self.form = False, [], None
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.refresh)
        layout = QtWidgets.QVBoxLayout(self)
        words = QtWidgets.QLabel(intro)
        words.setWordWrap(True)
        layout.addWidget(words)
        self.tabs = QtWidgets.QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.lbl_result = QtWidgets.QLabel()
        self.lbl_result.setWordWrap(True)
        layout.addWidget(self.lbl_result)
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        self.button(row, t("現場で書く用紙（Excel）", "Blank form (Excel)"), self.blank)
        self.button(row, t("用紙・計算書を読み込む", "Import a form or report"), self.load)
        self.btn_report = self.button(row, t("計算書をExcelに書き出す", "Export the report to Excel"), self.report)
        self.button(row, t("見本を入れる", "Fill in a sample"), self.sample)
        self.button(row, t("閉じる", "Close"), self.close)

    # ---- 部品
    @staticmethod
    def button(row, text, slot):
        box = QtWidgets.QPushButton(text)
        box.setAutoDefault(False)
        box.setStyleSheet("padding: 7px;")
        box.clicked.connect(slot)
        row.addWidget(box)
        return box

    def page(self, title):
        """設定の欄を並べる新しいタブ"""
        box = QtWidgets.QWidget()
        self.form = QtWidgets.QFormLayout(box)
        self.tabs.addTab(box, title)

    def spin(self, ja, en, value, low, high, step, unit, digits):
        """数値の欄。用紙や計算書にも同じ名前で入る"""
        box = QtWidgets.QDoubleSpinBox()
        box.setDecimals(digits)
        box.setRange(low, high)
        box.setSingleStep(step)
        box.setValue(value)
        box.setSuffix(f" {unit}" if unit else "")
        box.valueChanged.connect(self.later)
        self.form.addRow(t(ja, en) + ":", box)
        self.fields.append((ja, en, unit, digits, box))
        return box

    def combo(self, ja, en, items, index=0):
        box = QtWidgets.QComboBox()
        box.addItems([t(a, b) for a, b in items])
        box.setCurrentIndex(index)
        box.currentIndexChanged.connect(self.later)
        self.form.addRow(t(ja, en) + ":", box)
        self.choices.append((ja, en, items, box))
        return box

    def note(self, text):
        words = QtWidgets.QLabel(text)
        self.form.addRow(words)

    def grid(self, title, more=False):
        """データシートの表のタブ。more = 列を増やせるか"""
        page = QtWidgets.QWidget()
        side = QtWidgets.QVBoxLayout(page)
        self.tabs.addTab(page, title)
        self.table = QtWidgets.QTableWidget(len(self.ITEMS), FIRST + len(self.names))
        self.table.itemChanged.connect(self.edited)
        side.addWidget(self.table)
        if more:
            row = QtWidgets.QHBoxLayout()
            side.addLayout(row)
            self.button(row, t("列を増やす", "Add a column"), lambda *_a: self.resize_grid(len(self.names) + 1))
            self.button(row, t("右の列を消す", "Remove the last column"), lambda *_a: self.resize_grid(max(len(self.names) - 1, 1)))
        self.draw_grid({})

    def column_name(self, i):
        return f"No.{i + 1}"

    def resize_grid(self, count):
        kept = self.typed()
        self.names = [self.column_name(i) for i in range(min(count, 40))]
        self.draw_grid(kept)
        self.refresh()

    def typed(self):
        """打ってある文字。{(項目, 列): 文字}"""
        return {(item.key, c): self.cell(r, FIRST + c) for r, item in enumerate(self.ITEMS) if item.kind == "in"
                for c in range(len(self.names)) if self.cell(r, FIRST + c)}

    def draw_grid(self, texts):
        self.busy = True
        self.table.setRowCount(0)
        self.table.setColumnCount(FIRST + len(self.names))
        self.table.setRowCount(len(self.ITEMS))
        self.table.setHorizontalHeaderLabels([t("項目", "Item"), t("単位", "Unit")] + self.names)
        for r, item in enumerate(self.ITEMS):
            head = item.kind == "head"
            self.put(r, 0, item.name, True, head, False)
            self.put(r, 1, item.unit, True, head, False)
            for c in range(len(self.names)):
                self.put(r, FIRST + c, texts.get((item.key, c), ""), item.kind != "in", head)
        self.busy = False
        self.table.resizeColumnsToContents()
        for c in range(len(self.names)):
            self.table.setColumnWidth(FIRST + c, 105)

    def cell(self, row, col):
        item = self.table.item(row, col)
        return str(item.text()).strip() if item is not None else ""

    def put(self, row, col, text, fixed, head=False, right=True, color=None):
        item = QtWidgets.QTableWidgetItem(text)
        if fixed:
            item.setFlags(QtCore.Qt.ItemIsSelectable | QtCore.Qt.ItemIsEnabled)
            item.setBackground(QtGui.QBrush(QtGui.QColor(*((205, 220, 238) if head else (238, 241, 246)))))
            item.setForeground(QtGui.QBrush(QtGui.QColor(color or "#202a38")))
        if right:
            item.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.table.setItem(row, col, item)

    # ---- 計算
    def edited(self, *_args):
        if not self.busy:
            self.timer.start()

    def later(self, *_args):
        self.timer.start()

    def read(self):
        """列ごとの値と、読めなかった所。[{項目: 数か None}, ...], [説明, ...]"""
        values, wrong = [{} for _ in self.names], []
        for r, item in enumerate(self.ITEMS):
            if item.kind != "in":
                continue
            for c, name in enumerate(self.names):
                text = self.cell(r, FIRST + c)
                number = Survey.number(text) if text else None
                if text and (number is None or number < 0):
                    wrong.append(t(f"{name} の「{item.name}」を読めません。0以上の数字で入れてください。", f"{name}: \"{item.name}\" must be a number of 0 or more."))
                    number = None
                values[c][item.key] = number
        return values, wrong

    def work(self, values):
        return [{} for _ in values], [], []

    def refresh(self, *_args):
        self.timer.stop()
        values, wrong = self.read()
        found, lines, notes = self.work(values)
        self.columns = found
        self.busy = True
        for r, item in enumerate(self.ITEMS):
            if item.kind == "out":
                for c, column in enumerate(found):
                    value = column.get(item.key)
                    text = value if isinstance(value, str) else f"{value:,.{item.digits}f}" if value is not None else ""
                    self.put(r, FIRST + c, text, True, color=GOOD if text == "OK" else BAD if text == "NG" else None)
        self.busy = False
        self.lines, self.notes = lines, wrong + notes
        self.lbl_result.setText("<br>".join(lines + [f"<span style='color:{NOTE};'>{n}</span>" for n in (wrong + notes)[:6]]))
        self.btn_report.setEnabled(any(found))

    # ---- エクセル
    def ask_save(self, title, name):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, title, name, "Excel (*.xlsx)")
        return path + ".xlsx" if path and not path.lower().endswith(".xlsx") else path

    def store(self, path, sheets):
        try:
            SheetFile.save(path, sheets)
        except OSError as e:
            FreeCAD.Console.PrintError(f"DataSheet: {e}\n")
            QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), t(
                "保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてからもう一度押してください。",
                "The file could not be saved. If it is open in Excel, close it and try again."))
            return
        QtWidgets.QMessageBox.information(self, str(self.windowTitle()), t(f"書き出しました。\n{path}", f"Saved.\n{path}"))

    def file_names(self):
        """(用紙の名前, 計算書の名前)"""
        return "form.xlsx", "report.xlsx"

    def blank(self, *_args):
        path = self.ask_save(t("現場で書く用紙を作る", "Create a Blank Form"), self.file_names()[0])
        if path:
            self.store(path, [self.sheet(False)])

    def report(self, *_args):
        self.refresh()
        path = self.ask_save(t("計算書をExcelに書き出す", "Export the Report"), self.file_names()[1])
        if path:
            self.store(path, [self.sheet(True)])

    def extra_rows(self):
        """計算書の表の下に足す行"""
        return []

    def sheet(self, full):
        """用紙（full=False）か、計算書。項目の名前で読み込むので、行を足しても並べ替えても読める"""
        wide = max(len(self.names), 3)
        rows = [[(str(self.windowTitle()) + ("" if full else t("（用紙）", " (blank form)")), "title")],
                [(t("工事名:", "Project:"), "bold"), None, (t("場所:", "Location:"), "bold")],
                [(t("試験日:", "Date:"), "bold"), None, (t("試験者:", "Tested by:"), "bold")], []]
        rows.append([(t("設定", "Settings"), "head"), (t("単位", "Unit"), "head"), (t("値", "Value"), "head")])
        for ja, en, items, box in self.choices:
            rows.append([(t(ja, en), "cell"), ("", "center"), (str(box.currentText()), "cell")])
        for ja, en, unit, digits, box in self.fields:
            value = box.value()
            if full and self.idle(box):         # 使っていない欄は、計算書に出さない
                continue
            rows.append([(t(ja, en), "cell"), (unit, "center"), (f"{value:.{digits}f}" if value or full else "", "mark")])
        rows.append([])
        rows.append([(t("項目", "Item"), "head"), (t("単位", "Unit"), "head")] + [(n, "head") for n in self.names])
        for r, item in enumerate(self.ITEMS):
            if item.kind == "head":
                if not full and all(x.kind != "in" for x in self.ITEMS[r + 1:]):
                    break
                rows.append([(item.name, "label"), ("", "label")] + [("", "label")] * len(self.names))
                continue
            if item.kind == "out" and not full:
                continue
            line = [(item.name, "cell"), (item.unit, "center")]
            for c in range(len(self.names)):
                if item.kind == "in":
                    line.append((self.cell(r, FIRST + c) if full else "", "mark"))
                else:
                    line.append((self.cell(r, FIRST + c), "angle" if item.key in self.STRONG else "mark"))
            rows.append(line)
        if full:
            rows += [[]] + self.extra_rows()
            plain = [self.plain(x) for x in self.lines + self.notes]
            rows += [[]] + [[(x, "text")] for x in plain]
        else:
            rows += [[]] + [[(t("書いたら保存して、「用紙・計算書を読み込む」で読み込んでください。左の項目の名前は変えないでください。",
                                "Save the filled form and import it. Do not change the item names on the left."), "note")]]
        return SheetFile.Sheet(t("計算書", "Report") if full else t("用紙", "Form"), [44, 10] + [15] * wide, rows, 0, wide > 5)

    def idle(self, box):
        """使っていない欄か"""
        return box.value() == 0

    STRONG = ()

    @staticmethod
    def plain(text):
        """画面用の飾りを取る"""
        out, inside = "", False
        for ch in text:
            if ch == "<":
                inside = True
            elif ch == ">":
                inside = False
            elif not inside:
                out += ch
        return out

    def load(self, *_args):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, t("用紙・計算書を読み込む", "Import a Form or Report"), "", "Excel (*.xlsx *.xlsm)")
        if not path:
            return
        try:
            rows = [[str(c).strip() for c in r] for r in Excel.read_rows(path, FIRST + 40)]
        except Exception as e:
            FreeCAD.Console.PrintError(f"DataSheet: {e}\n")
            QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), t(f"ファイルを読めませんでした。\n{e}", f"The file could not be read.\n{e}"))
            return
        texts, count = {}, 0
        by_name = {}
        for r in rows:
            by_name.setdefault(r[0], r)

        def _line(ja, en):
            return next((by_name[n] for n in names(ja, en) if n in by_name), None)

        for item in self.ITEMS:
            line = _line(item.ja, item.en) if item.kind == "in" else None
            if line is None:
                continue
            for c, text in enumerate(line[FIRST:]):
                if text:
                    texts[(item.key, c)] = text
                    count = max(count, c + 1)
        if not texts:
            QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), t(
                "このツールの用紙の項目が見つかりませんでした。\n「現場で書く用紙」で作った表を選んでください。",
                "No items of this form were found.\nChoose a file made with \"Blank form\"."))
            return
        for ja, en, _unit, _digits, box in self.fields:
            line = _line(ja, en)
            value = Survey.number(line[FIRST]) if line and line[FIRST] else None
            if value is not None:
                box.setValue(value)
        for ja, en, items, box in self.choices:
            line = _line(ja, en)
            for i, pair in enumerate(items):
                if line and line[FIRST] and line[FIRST] in names(*pair):
                    box.setCurrentIndex(i)
        if count > len(self.names):
            self.names = [self.column_name(i) for i in range(count)]
        self.draw_grid(texts)
        self.refresh()

    def fill(self, rows):
        """見本の値を入れる。rows = {項目: [値, ...]}"""
        self.draw_grid({(key, c): str(v) for key, values in rows.items() for c, v in enumerate(values)})
        self.refresh()

    def sample(self, *_args):
        pass


def show(dialog):
    run = getattr(dialog, "exec", None) or dialog.exec_
    return run()

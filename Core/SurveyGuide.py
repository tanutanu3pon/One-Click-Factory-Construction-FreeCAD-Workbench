# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SurveyGuide.py
"""測量の計算で読み込む表の、書き方の案内と、記入用のエクセルのひな形"""
from html import escape

import FreeCAD

import Core.SheetFile as SheetFile
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.QtCompat import QtWidgets

BLANK_ROWS = 100


def points_guide():
    """座標の一覧。戻り値: 題、[(列の見出し, 書式, 説明), ...]、見本の行、注意書き、ひな形の名前"""
    return (
        _t("座標の一覧の書き方", "How to Write the Coordinate List"),
        [(_t("点名", "Name"), "word", _t("必ず入れます", "Required")),
         (_t("X（北） m", "N (m)"), "metre", _t("北がプラス", "North is plus")),
         (_t("Y（東） m", "E (m)"), "metre", _t("東がプラス", "East is plus")),
         (_t("Z（高さ） m", "Z (m)"), "metre", _t("空でもよい", "Optional")),
         (_t("役割", "Role"), "word", _t("空なら対象点", "Empty = target"))],
        [("KP1", "-35000.123", "12000.456", "12.300", _t("機械点", "Station")),
         ("KP2", "-34900.500", "12010.250", "12.850", _t("バック点", "Backsight")),
         ("T1", "-34950.000", "12050.000", "", ""), ("T2", "-34940.000", "12060.000", "", "")],
        [_t("A列の1行目から、この順に並べます。1行目に見出しがあっても読めます。1つの点が1行です。",
            "Start at cell A1 and keep this column order. A header row is fine. One point per row."),
         _t("座標の単位は m です。「図面の単位」の設定は関係ありません。", "Coordinates are in meters, whatever the drawing unit is."),
         _t("X は北、Y は東です（測量の決まり）。CADの横 X・縦 Y とは逆です。", "The first coordinate is north and the second is east (survey order, not CAD x-y)."),
         _t("役割に「機械点」「バック点」と書くと、その点が自動で入ります。書かなくてもかまいません。",
            "Write Station or Backsight in the Role column to fill them in automatically. This is optional."),
         _t("Excelは、一番左のシートだけを読みます。CSVも同じ並びです。SIMA（.sim）は、手直ししないでそのまま読めます。",
            "Only the leftmost Excel sheet is read. CSV uses the same order. SIMA (.sim) files are read as they are.")],
        _t("座標の一覧.xlsx", "coordinates.xlsx"))


def measured_guide():
    """現場で測った値"""
    return (
        _t("測った値の書き方", "How to Write the Measured Values"),
        [(_t("点名", "Name"), "word", _t("対象点と同じ名前なら、ずれも出ます", "Same name as a target: offset shown")),
         (_t("測った距離 m", "Measured (m)"), "metre", _t("必ず入れます", "Required")),
         (_t("測った夾角", "Measured angle"), "mark", _t("必ず入れます", "Required")),
         (_t("天頂角", "Zenith"), "mark", _t("空でもよい", "Optional"))],
        [("T1", "70.718", "45.30'15\"", ""), ("T2", "50.005", "216.52'12\"", "89.15'30\"")],
        [_t("一番かんたんなのは、書き出した「測量計算書」の「測った距離 m」と「測った夾角」の欄に書き込み、そのまま読み込む方法です。",
            "The easiest way: fill in the measured columns of the exported field sheet and import that file."),
         _t("新しく書くときは、A列の1行目から、この順に並べます。1行目に見出しがあっても読めます。",
            "For a new list, start at cell A1 and keep this column order. A header row is fine."),
         _t("角度は 45.30'15\" のように書きます（45°30′15″のこと）。数字だけの 45.3015 でも同じです。夾角は、バック点から右回りです。",
            "Write angles like 45.30'15\" (45°30′15″); plain 45.3015 means the same. Angles are clockwise from the backsight."),
         _t("Excelは、一番左のシートだけを読みます。CSVも同じ並びです。", "Only the leftmost Excel sheet is read. CSV uses the same order.")],
        _t("測った値.xlsx", "measured_values.xlsx"))


def template(guide):
    """記入用のシートと、書き方のシート。見本を間違って読み込まないように、見本は2枚目に入れる"""
    title, columns, samples, notes, _name = guide
    head = [(c[0], "head") for c in columns]
    widths = [max(16, len(c[0]) * 2 + 2) for c in columns]
    main = SheetFile.Sheet(_t("記入用", "Data"), widths, [head] + [[("", c[1]) for c in columns] for _ in range(BLANK_ROWS)], 1, False)
    rows = [[(title, "title")], [(_t("1枚目の「記入用」シートに書いて、保存してください。", "Fill in the first sheet and save the file."), "text")], [],
            [("", "head")] + [(f"{SheetFile.column(i)}", "head") for i in range(len(columns))],
            [("1", "head")] + head]
    rows += [[(str(n), "head")] + [(v, "center") for v in line] for n, line in enumerate(samples, 2)]
    rows += [[("", "head")] + [(c[2], "note") for c in columns], []] + [[(f"・{x}", "text")] for x in notes]
    return [main, SheetFile.Sheet(_t("書き方", "How to"), [6] + [max(w, 20) for w in widths], rows, 0, True)]


class GuideDialog(TranslatedDialog):
    """読み込む前に、どの列に何を書くかを見せる。chosen = 「ファイルを選ぶ」を押したか"""
    def __init__(self, parent, guide):
        super(GuideDialog, self).__init__(parent)
        self.guide, self.chosen = guide, False
        title, columns, samples, notes, _name = guide
        self.setWindowTitle(title)
        self.resize(780, 620)
        layout = QtWidgets.QVBoxLayout(self)

        def _row(first, cells, tag="td", color="#ffffff"):
            line = f"<td bgcolor='#dce6f1' align='center'><b>{first}</b></td>"
            return "<tr>" + line + "".join(f"<{tag} bgcolor='{color}' align='center'>{escape(c) or '&nbsp;'}</{tag}>" for c in cells) + "</tr>"

        sheet = _row("", [SheetFile.column(i) for i in range(len(columns))], "th", "#dce6f1")
        sheet += _row("1", [c[0] for c in columns], "th", "#fff9db")
        sheet += "".join(_row(str(n), line) for n, line in enumerate(samples, 2))
        sheet += _row("", [c[2] for c in columns], "td", "#f2f2f2")
        table = QtWidgets.QLabel(f"<table border='1' cellspacing='0' cellpadding='6' style='color:#202020;'>{sheet}</table>")
        layout.addWidget(table)
        text = QtWidgets.QLabel("<br><br>".join(f"・{escape(x)}" for x in notes))
        text.setWordWrap(True)
        layout.addWidget(text)
        layout.addStretch(1)
        self.lbl_state = QtWidgets.QLabel()
        self.lbl_state.setWordWrap(True)
        layout.addWidget(self.lbl_state)
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        for words, slot, bold in ((_t("記入用のExcelを作る", "Create a blank Excel file"), self.make, False),
                                  (_t("ファイルを選んで読み込む", "Choose a file to import"), self.choose, True),
                                  (_t("閉じる", "Close"), self.close, False)):
            button = QtWidgets.QPushButton(words)
            button.setAutoDefault(False)
            button.setStyleSheet("font-weight: bold; padding: 8px;" if bold else "padding: 8px;")
            button.clicked.connect(slot)
            row.addWidget(button)

    def choose(self, *_args):
        self.chosen = True
        self.accept()

    def make(self, *_args):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("記入用のExcelを作る", "Create a Blank Excel File"), self.guide[4], "Excel (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            SheetFile.save(path, template(self.guide))
        except OSError as e:
            FreeCAD.Console.PrintError(f"SurveyGuide: {e}\n")
            QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), _t(
                "保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてからもう一度押してください。",
                "The file could not be saved. If it is open in Excel, close it and try again."))
            return
        self.lbl_state.setText(_t(f"作りました。Excelで「記入用」のシートに書いて保存し、下のボタンで読み込んでください。<br>{escape(path)}",
                                  f"Created. Fill in the first sheet in Excel, save it, and import it with the button below.<br>{escape(path)}"))


def ask(parent, guide):
    """案内を出す。読み込みに進むなら True"""
    dlg = GuideDialog(parent, guide)
    dlg.exec()
    return dlg.chosen

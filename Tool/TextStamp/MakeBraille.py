# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/TextStamp/MakeBraille.py
"""かな・数字・英字を6点点字に変換し、点の付いたプレートを作る

点の番号:  1 4
           2 5
           3 6
1マスは 6ビットの整数で表す（点1=1, 点2=2, 点3=4, 点4=8, 点5=16, 点6=32）。
Unicode の点字は 0x2800 + この整数になる。
"""
import math
import os
import re
import unicodedata

import FreeCAD
import FreeCADGui
import Part

import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language
from Core.QtCompat import QtWidgets

MAX_CELLS = 1000


def _t(ja, en):
    return en if get_language() == "English" else ja


def _dots(numbers):
    """ "1345" のような点番号の並びを6ビットの整数にする"""
    return sum(1 << (int(n) - 1) for n in numbers)


# ---------------------------------------------------------------- 変換表
_KANA_ROWS = {
    "アイウエオ": ["1", "12", "14", "124", "24"],
    "カキクケコ": ["16", "126", "146", "1246", "246"],
    "サシスセソ": ["156", "1256", "1456", "12456", "2456"],
    "タチツテト": ["135", "1235", "1345", "12345", "2345"],
    "ナニヌネノ": ["13", "123", "134", "1234", "234"],
    "ハヒフヘホ": ["136", "1236", "1346", "12346", "2346"],
    "マミムメモ": ["1356", "12356", "13456", "123456", "23456"],
    "ヤユヨ": ["34", "346", "345"],
    "ラリルレロ": ["15", "125", "145", "1245", "245"],
    "ワヰヱヲン": ["3", "23", "235", "35", "356"],
    "ッー": ["2", "25"],
}
_BASE = {k: _dots(d) for row, cells in _KANA_ROWS.items() for k, d in zip(row, cells)}

_DAKU, _HANDAKU = _dots("5"), _dots("6")
_YOON, _YOON_DAKU, _YOON_HAN = _dots("4"), _dots("45"), _dots("46")
_SPECIAL, _SPECIAL_DAKU, _YOON_ALL = _dots("26"), _dots("256"), _dots("456")
_NUMBER, _FOREIGN, _CAPITAL, _LINK = _dots("3456"), _dots("56"), _dots("6"), _dots("36")


def _build_kana_table():
    table = {k: [v] for k, v in _BASE.items()}
    for voiced, plain in zip("ガギグゲゴザジズゼゾダヂヅデドバビブベボヴ",
                             "カキクケコサシスセソタチツテトハヒフヘホウ"):
        table[voiced] = [_DAKU, _BASE[plain]]
    for voiced, plain in zip("パピプペポ", "ハヒフヘホ"):
        table[voiced] = [_HANDAKU, _BASE[plain]]

    # 拗音: 前置点 + ア・ウ・オ段の仮名（キャ = 4の点 + カ）
    def _yoon(prefix, heads, columns):
        for head, column in zip(heads, columns):
            for small, base in zip("ャュョ", column):
                table[head + small] = [prefix, _BASE[base]]

    _yoon(_YOON, "キシチニヒミリ", ["カクコ", "サスソ", "タツト", "ナヌノ", "ハフホ", "マムモ", "ラルロ"])
    _yoon(_YOON_DAKU, "ギジヂビ", ["カクコ", "サスソ", "タツト", "ハフホ"])
    _yoon(_YOON_HAN, "ピ", ["ハフホ"])

    # 特殊音（おもに外来語）
    for prefix, pairs in (
        (_YOON, "イェエ キェケ シェセ チェテ ニェネ ヒェヘ スィシ ティチ"),
        (_YOON_DAKU, "ジェセ ズィシ ディチ"),
        (_SPECIAL, "ウィイ ウェエ ウォオ クァカ クィキ クェケ クォコ ツァタ ツィチ ツェテ ツォト "
                   "トゥツ ファハ フィヒ フェヘ フォホ"),
        (_SPECIAL_DAKU, "グァカ グィキ グェケ グォコ ドゥツ ヴァハ ヴィヒ ヴェヘ ヴォホ"),
        (_YOON_HAN, "テュツ フュユ フョヨ"),
        (_YOON_ALL, "デュツ ヴュユ ヴョヨ"),
    ):
        for item in pairs.split():
            table[item[:2]] = [prefix, _BASE[item[2]]]
    return table


KANA = _build_kana_table()

_LETTERS = {c: _dots(d) for c, d in zip(
    "abcdefghijklmnopqrstuvwxyz",
    "1 12 14 145 15 124 1245 125 24 245 13 123 134 1345 135 1234 12345 1235 234 2345 "
    "136 1236 2456 1346 13456 1356".split()
)}
_DIGITS = {d: _LETTERS[c] for d, c in zip("1234567890", "abcdefghij")}
_DIGIT_SHAPES = set(_DIGITS.values())

# 記号: (点字, 後ろに必要なマスあけ)
_JA_MARKS = {
    "。": ([_dots("256")], 2), "、": ([_dots("56")], 1), "・": ([_dots("5")], 1),
    "？": ([_dots("26")], 2), "！": ([_dots("235")], 2),
    "「": ([_dots("36")], 0), "」": ([_dots("36")], 0),
    "（": ([_dots("2356")], 0), "）": ([_dots("2356")], 0),
    "－": ([_LINK], 0), "…": ([_dots("2")] * 3, 0), "～": ([_dots("36")] * 2, 0),
}
_CLOSING = "」）。、？！"
_EN_MARKS = {
    ".": ["256"], ",": ["2"], "?": ["236"], "!": ["235"], "'": ["3"], "-": ["36"],
    ":": ["25"], ";": ["23"], "(": ["5", "126"], ")": ["5", "345"], "/": ["456", "34"],
}


def _normalize_ja(text):
    """半角カナ・ひらがな・記号の揺れを、全角カタカナと決まった記号にそろえる"""
    out = []
    for ch in unicodedata.normalize("NFKC", text):
        code = ord(ch)
        if 0x3041 <= code <= 0x3096:
            ch = chr(code + 0x60)
        out.append({
            ".": ".", "｡": "。", "､": "、", "･": "・", "?": "？", "!": "！",
            "(": "（", ")": "）", "-": "－", "‐": "－", "−": "－", "–": "－", "—": "－",
            "~": "～", "〜": "～", "　": " ", "\t": " ",
        }.get(ch, ch))
    return "".join(out).replace("...", "…").replace("・・・", "…")


def _letter_run(run):
    """英字のまとまり。全部大文字なら大文字符を2つ、それ以外は大文字の前に1つ付ける"""
    if len(run) >= 2 and run.isupper():
        return [_CAPITAL, _CAPITAL] + [_LETTERS[c.lower()] for c in run]
    cells = []
    for c in run:
        if c.isupper():
            cells.append(_CAPITAL)
        cells.append(_LETTERS[c.lower()])
    return cells


def _convert_line_ja(line, bad):
    """1行を [マスのまとまり, ...] にする。まとまりの間が空きマス。 (マス, 前の空き数) の一覧を返す"""
    cells, i, need = [], 0, 0
    words = []           # (cells, 前に置く空きマス数)
    gap = 0
    previous = ""        # "digit" / "letter" / "other"

    def _flush():
        nonlocal cells
        if cells:
            words.append((cells, gap))
            cells = []

    while i < len(line):
        ch = line[i]
        if ch == " ":
            j = i
            while j < len(line) and line[j] == " ":
                j += 1
            spaces = max(min(j - i, 3), need)
            _flush()
            gap, need, previous, i = spaces, 0, "other", j
            continue
        if need and ch not in _CLOSING:
            _flush()
            gap, previous = need, "other"
        need = 0

        code = ord(ch)
        if 0x2800 <= code <= 0x283F:      # 点字を直接貼り付けた場合
            if code == 0x2800:
                _flush()
                gap, previous = 1, "other"
            else:
                cells.append(code - 0x2800)
                previous = "other"
            i += 1
            continue

        number = re.match(r"[0-9]+(?:[.,][0-9]+)*", line[i:])
        if number:
            cells.append(_NUMBER)
            for c in number.group():
                cells.append(_dots("2") if c == "." else _dots("3") if c == "," else _DIGITS[c])
            previous, i = "digit", i + len(number.group())
            continue

        letters = re.match(r"[A-Za-z]+", line[i:])
        if letters:
            cells.append(_FOREIGN)
            cells.extend(_letter_run(letters.group()))
            previous, i = "letter", i + len(letters.group())
            continue

        unit = line[i:i + 2] if line[i:i + 2] in KANA else ch
        if unit in KANA:
            kana = KANA[unit]
            # 数字と同じ形になるア行・ラ行、英字の直後の仮名は、つなぎ符で区切る
            if previous == "letter" or (previous == "digit" and kana[0] in _DIGIT_SHAPES):
                cells.append(_LINK)
            cells.extend(kana)
            previous, i = "other", i + len(unit)
            continue

        if ch in _JA_MARKS:
            mark, need = _JA_MARKS[ch]
            cells.extend(mark)
            previous, i = "other", i + 1
            continue

        if ch not in bad:
            bad.append(ch)
        i += 1
    _flush()
    return words


def _convert_line_en(line, bad):
    """英語（Unified English Braille、縮約なし）"""
    words = []
    gap = 0
    for word in line.split(" "):
        if not word:
            gap = min(gap + 1, 3) if words else 0
            continue
        cells, i, after_number = [], 0, False
        while i < len(word):
            ch = word[i]
            code = ord(ch)
            number = re.match(r"[0-9]+(?:[.,][0-9]+)*", word[i:])
            letters = re.match(r"[A-Za-z]+", word[i:])
            if 0x2800 <= code <= 0x283F:
                cells.append(code - 0x2800)
                i, after_number = i + 1, False
            elif number:
                cells.append(_NUMBER)
                for c in number.group():
                    cells.append(_dots("256") if c == "." else _dots("2") if c == "," else _DIGITS[c])
                i, after_number = i + len(number.group()), True
            elif letters:
                run = letters.group()
                if after_number and run[0] in "abcdefghij":
                    cells.append(_dots("56"))
                cells.extend(_letter_run(run))
                i, after_number = i + len(run), False
            elif ch in _EN_MARKS:
                cells.extend(_dots(d) for d in _EN_MARKS[ch])
                i, after_number = i + 1, False
            else:
                if ch not in bad:
                    bad.append(ch)
                i += 1
        if cells:
            words.append((cells, gap if words else 0))
            gap = 1
    return words


def text_to_braille(text, japanese=True, max_cells=0):
    """文字を点字の行の一覧にする

    戻り値: (rows, bad)  rows = [[マス, ...], ...]（空きマスは 0）、bad = 変換できない文字
    """
    rows, bad = [], []
    if japanese:
        text = _normalize_ja(text)
    else:
        text = unicodedata.normalize("NFKC", text).translate(
            {0x2018: "'", 0x2019: "'", 0x2010: "-", 0x2013: "-", 0x2212: "-", 9: " "})
    for line in text.replace("\r\n", "\n").split("\n"):
        words = (_convert_line_ja if japanese else _convert_line_en)(line, bad)
        row = []
        for cells, gap in words:
            if row and max_cells and len(row) + gap + len(cells) > max_cells:
                rows.append(row)
                row = []
            row = row + ([0] * gap if row else []) + cells
            while max_cells and len(row) > max_cells:   # 1語が1行より長い場合
                rows.append(row[:max_cells])
                row = row[max_cells:]
        rows.append(row)
    while rows and not rows[-1]:
        rows.pop()
    while rows and not rows[0]:
        rows.pop(0)
    return rows, bad


def braille_to_unicode(rows):
    return "\n".join("".join(chr(0x2800 + c) for c in row) for row in rows)


def dot_positions(rows, v):
    """点の中心 (x, y) の一覧。1行目の左上の点1を原点とし、下の行ほど y が小さい"""
    points = []
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            for n in range(6):
                if cell >> n & 1:
                    points.append((
                        c * v["cell_pitch"] + (n // 3) * v["dot_h"],
                        -r * v["line_pitch"] - (n % 3) * v["dot_v"],
                    ))
    return points


def plate_bounds(rows, v):
    """マス全体（点のないマスも含む）を余白で囲んだ範囲 (x, y, 幅, 奥行き)"""
    columns = max(len(row) for row in rows)
    edge = v["margin"] + v["dot_d"] / 2.0
    width = (columns - 1) * v["cell_pitch"] + v["dot_h"] + edge * 2.0
    depth = (len(rows) - 1) * v["line_pitch"] + v["dot_v"] * 2.0 + edge * 2.0
    return -edge, edge - depth, width, depth


# ---------------------------------------------------------------- 画面
class BrailleDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(BrailleDialog, self).__init__(parent)
        self.setWindowTitle(_t("点字プレート作成", "Braille Plate Maker"))
        self.resize(560, 640)
        layout = QtWidgets.QVBoxLayout(self)

        form = QtWidgets.QFormLayout()
        self.combo_lang = QtWidgets.QComboBox()
        self.combo_lang.addItems([
            _t("日本語（かな・数字・英字）", "Japanese (kana, numbers, letters)"),
            _t("英語（UEB・縮約なし）", "English (UEB, uncontracted)"),
        ])
        self.combo_lang.setCurrentIndex(1 if get_language() == "English" else 0)
        form.addRow(_t("点字の種類:", "Braille type:"), self.combo_lang)
        layout.addLayout(form)

        self.edit_text = QtWidgets.QPlainTextEdit()
        self.edit_text.setPlainText(_t("といれ", "Restroom"))
        self.edit_text.setMaximumHeight(90)
        layout.addWidget(self.edit_text)

        self.lbl_guide = QtWidgets.QLabel()
        self.lbl_guide.setWordWrap(True)
        self.lbl_guide.setStyleSheet("color: #555555;")
        layout.addWidget(self.lbl_guide)

        self.edit_preview = QtWidgets.QPlainTextEdit()
        self.edit_preview.setReadOnly(True)
        self.edit_preview.setStyleSheet("font-size: 26px;")
        self.edit_preview.setMinimumHeight(110)
        layout.addWidget(self.edit_preview)

        self.lbl_status = QtWidgets.QLabel()
        self.lbl_status.setWordWrap(True)
        layout.addWidget(self.lbl_status)

        size_form = QtWidgets.QFormLayout()

        def _spin(label, value, low, high, step=0.1, decimals=1):
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(decimals)
            spin.setRange(low, high)
            spin.setSingleStep(step)
            spin.setValue(value)
            spin.setSuffix(" mm")
            spin.valueChanged.connect(self.update_preview)
            size_form.addRow(label, spin)
            return spin

        # 範囲は JIS T 0921:2017 の寸法に合わせてある
        self.spin_dot_h = _spin(_t("点の間隔・横 (2.0〜2.8):", "Dot spacing, horizontal (2.0-2.8):"), 2.3, 2.0, 2.8)
        self.spin_dot_v = _spin(_t("点の間隔・縦 (2.2〜2.8):", "Dot spacing, vertical (2.2-2.8):"), 2.4, 2.2, 2.8)
        self.spin_cell = _spin(_t("マスの間隔 (5.1〜6.8):", "Cell spacing (5.1-6.8):"), 6.0, 5.1, 6.8)
        self.spin_line = _spin(_t("行の間隔 (10〜15):", "Line spacing (10-15):"), 12.0, 10.0, 15.0, 0.5)
        self.spin_dia = _spin(_t("点の直径 (1.0〜1.7):", "Dot diameter (1.0-1.7):"), 1.5, 1.0, 1.7)
        self.spin_height = _spin(_t("点の高さ (0.3〜0.7):", "Dot height (0.3-0.7):"), 0.5, 0.3, 0.7, 0.05, 2)

        self.spin_wrap = QtWidgets.QSpinBox()
        self.spin_wrap.setRange(0, 60)
        self.spin_wrap.setValue(0)
        self.spin_wrap.setSpecialValueText(_t("折り返さない", "No wrapping"))
        self.spin_wrap.setSuffix(_t(" マス", " cells"))
        self.spin_wrap.valueChanged.connect(self.update_preview)
        size_form.addRow(_t("1行の最大マス数:", "Maximum cells per line:"), self.spin_wrap)

        self.chk_plate = QtWidgets.QCheckBox(_t("土台のプレートを付ける", "Add a base plate"))
        self.chk_plate.setChecked(True)
        self.chk_plate.toggled.connect(self.update_preview)
        size_form.addRow(self.chk_plate)
        self.spin_thick = _spin(_t("プレートの厚み:", "Plate thickness:"), 2.0, 0.6, 30.0, 0.5)
        self.spin_margin = _spin(_t("点の周りの余白:", "Margin around the dots:"), 6.0, 1.0, 100.0, 0.5)
        self.spin_radius = _spin(_t("プレートの角の丸み:", "Plate corner radius:"), 2.0, 0.0, 30.0, 0.5)
        layout.addLayout(size_form)

        note = QtWidgets.QLabel(_t(
            "※人が実際に使う場所に付ける前に、点字を読める方に確認してもらってください。",
            "Before installing it for real use, have a braille reader check the result."
        ))
        note.setWordWrap(True)
        note.setStyleSheet("color: #b34700;")
        layout.addWidget(note)

        buttons = QtWidgets.QHBoxLayout()
        self.btn_ok = QtWidgets.QPushButton(_t("作成する", "Create"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        buttons.addWidget(self.btn_ok, 2)
        buttons.addWidget(btn_cancel, 1)
        layout.addLayout(buttons)

        self.edit_text.textChanged.connect(self.update_preview)
        self.combo_lang.currentIndexChanged.connect(self.update_preview)
        self.update_preview()

    def get_values(self):
        return {
            "japanese": self.combo_lang.currentIndex() == 0,
            "text": self.edit_text.toPlainText(),
            "dot_h": self.spin_dot_h.value(), "dot_v": self.spin_dot_v.value(),
            "cell_pitch": self.spin_cell.value(), "line_pitch": self.spin_line.value(),
            "dot_d": self.spin_dia.value(), "dot_height": self.spin_height.value(),
            "max_cells": self.spin_wrap.value(),
            "plate": self.chk_plate.isChecked(), "thickness": self.spin_thick.value(),
            "margin": self.spin_margin.value(), "radius": self.spin_radius.value(),
        }

    def update_preview(self, *_args):
        if not hasattr(self, "spin_radius"):   # 画面を組み立てている途中
            return
        v = self.get_values()
        for spin in (self.spin_thick, self.spin_margin, self.spin_radius):
            spin.setEnabled(v["plate"])
        self.lbl_guide.setText(_t(
            "漢字は読みをかなで入力し、言葉の区切りに空白を入れます（例: ほっかいどー ちじ）。"
            "「〜は」「〜へ」は「わ」「え」、「おう」「くう」と伸ばす音は「おー」「くー」と書きます。",
            "Kanji cannot be converted. Type the reading in kana, with spaces between words."
        ) if v["japanese"] else _t(
            "英字・数字・基本的な記号を、1文字ずつ点字にします（縮約は使いません）。",
            "Letters, numbers and basic punctuation are converted one by one, without contractions."
        ))

        rows, bad = text_to_braille(v["text"], v["japanese"], v["max_cells"])
        self.edit_preview.setPlainText(braille_to_unicode(rows))
        count = sum(len(r) for r in rows)
        problem = ""
        if bad:
            chars = " ".join(bad[:15])
            problem = _t(f"点字にできない文字があります: {chars}", f"Cannot be converted: {chars}")
        elif not count:
            problem = _t("点字にする文字を入力してください。", "Please enter some text.")
        elif count > MAX_CELLS:
            problem = _t(f"文字が多すぎます（{MAX_CELLS}マスまで）。", f"Too long (maximum {MAX_CELLS} cells).")

        self.btn_ok.setEnabled(not problem)
        if problem:
            self.lbl_status.setStyleSheet("color: #c00000; font-weight: bold;")
            self.lbl_status.setText(problem)
            return
        _, _, width, depth = plate_bounds(rows, v)
        if not v["plate"]:
            width, depth = width - v["margin"] * 2, depth - v["margin"] * 2
        self.lbl_status.setStyleSheet("color: #0055aa; font-weight: bold;")
        self.lbl_status.setText(_t(
            f"{len(rows)}行・{count}マス ／ 大きさ 約 {width:.1f} × {depth:.1f} mm",
            f"{len(rows)} line(s), {count} cells / about {width:.1f} x {depth:.1f} mm"
        ))


# ---------------------------------------------------------------- 形状
def make_dot(diameter, height, root):
    """丸い点1つ。底面は z=0 で、土台に確実につながるよう root だけ下へ伸ばす"""
    r = diameter / 2.0
    sphere_r = (r * r + height * height) / (2.0 * height)
    half = math.acos((sphere_r - height) / sphere_r) / 2.0
    mid = FreeCAD.Vector(sphere_r * math.sin(half), 0, height - sphere_r + sphere_r * math.cos(half))
    top, side = FreeCAD.Vector(0, 0, height), FreeCAD.Vector(r, 0, 0)
    low_side, low = FreeCAD.Vector(r, 0, -root), FreeCAD.Vector(0, 0, -root)
    edges = [
        Part.makeLine(low, low_side), Part.makeLine(low_side, side),
        Part.Arc(side, mid, top).toShape(), Part.makeLine(top, low),
    ]
    face = Part.Face(Part.Wire(edges))
    return face.revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360)


def make_plate(x, y, width, depth, thickness, radius):
    plate = Part.makeBox(width, depth, thickness, FreeCAD.Vector(x, y, -thickness))
    radius = min(radius, width / 2.0 - 0.1, depth / 2.0 - 0.1)
    if radius > 0.05:
        corners = [e for e in plate.Edges
                   if abs(e.Vertexes[0].Point.z - e.Vertexes[-1].Point.z) > thickness * 0.5]
        plate = plate.makeFillet(radius, corners)
    return plate


class Tool_MakeBraille:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "braille.png").replace("\\", "/"),
            "MenuText": "点字プレート作成",
            "ToolTip": "かな・数字・英字を点字に変換し、JISの寸法に合わせた点字プレートを作成します",
        }

    def build_shape(self, rows, v, progress=None):
        points = dot_positions(rows, v)
        root = min(0.3, v["thickness"] * 0.5) if v["plate"] else 0.3
        dot = make_dot(v["dot_d"], v["dot_height"], root)
        dots = [dot.translated(FreeCAD.Vector(x, y, 0)) for x, y in points]
        if not v["plate"]:
            return Part.makeCompound(dots)
        if progress:
            progress(50, _t("点と土台を一体にしています...", "Joining the dots and the plate..."))
        plate = make_plate(*plate_bounds(rows, v), v["thickness"], v["radius"])
        shape = plate.fuse(dots)
        if shape.isNull() or len(shape.Solids) != 1:
            raise ValueError(_t("点と土台を一体にできませんでした。", "The dots could not be joined to the plate."))
        return shape

    def create(self, v):
        rows, bad = text_to_braille(v["text"], v["japanese"], v["max_cells"])
        if bad or not rows:
            return None
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Braille")
        doc.openTransaction("CreateBraille")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=_t("点字プレート作成", "Braille Plate Maker"),
                    initial_text=_t("点を並べています...", "Placing the dots...")
                )
                shape = self.build_shape(rows, v, bar.update)
                obj = doc.addObject("Part::Feature", "Braille_Plate" if v["plate"] else "Braille_Dots")
                obj.Shape = shape
                label = " ".join(v["text"].split())[:20]
                obj.Label = _t(f"点字_{label}", f"Braille_{label}")
                if getattr(obj, "ViewObject", None) is not None:
                    obj.ViewObject.ShapeColor = (0.95, 0.95, 0.92)
                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("完了！", get_language()))
        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"MakeBraille: {e}\n")
            QtWidgets.QMessageBox.critical(
                None, _t("エラー", "Error"),
                _t(f"点字の作成中にエラーが発生しました:\n{e}", f"An error occurred while creating the braille:\n{e}")
            )
            return None

        gui_doc = FreeCADGui.ActiveDocument
        if gui_doc is not None and hasattr(gui_doc.ActiveView, "fitAll"):
            gui_doc.ActiveView.viewTop()
            gui_doc.ActiveView.fitAll()
        return obj

    def Activated(self):
        dlg = BrailleDialog(parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
        if run() != QtWidgets.QDialog.Accepted:
            return
        self.create(dlg.get_values())


FreeCADGui.addCommand("Ring_MakeBraille", Tool_MakeBraille())

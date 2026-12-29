# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/FontPicker.py
"""文字とフォントを一緒に選ぶダイアログ（印鑑・内面刻印で使用）"""
import os
import sys
import struct
import tempfile

from Core.QtCompat import QtWidgets, QtCore, QtGui
from Core.Controller import TranslatedDialog
from Core.Language import get_language

# フォントDBへの重複登録（メモリリーク）を防ぐセッションキャッシュ
# key: 正規化ファイルパス -> value: ファミリ名 (取得失敗時は None)
_LOADED_FONT_CACHE = {}

_SUPPORTED_FONT_EXTS = (".ttf", ".otf", ".ttc")

# フォント情報のセッションキャッシュ
# key: (正規化ファイルパス, 更新時刻, サイズ) -> value: _read_font_faces の結果
_FONT_INFO_CACHE = {}


def _get_cached_font_family(font_path):
    """
    フォントファイルを初回のみ QFontDatabase へ登録してファミリ名を返す。
    2回目以降はキャッシュから即座に返し、重複登録によるメモリリークを防ぐ。
    """
    if not font_path or not os.path.isfile(font_path):
        return None

    norm_path = os.path.normcase(os.path.abspath(font_path))
    if norm_path in _LOADED_FONT_CACHE:
        return _LOADED_FONT_CACHE[norm_path]

    family_name = None
    try:
        font_id = QtGui.QFontDatabase.addApplicationFont(font_path)
        if font_id >= 0:
            families = QtGui.QFontDatabase.applicationFontFamilies(font_id)
            if families:
                family_name = families[0]
    except Exception:
        family_name = None

    _LOADED_FONT_CACHE[norm_path] = family_name
    return family_name


def _get_system_font_dirs():
    """OSごとの標準システムフォントディレクトリ一覧を返す"""
    dirs = []
    if sys.platform.startswith("win"):
        win_dir = os.environ.get("WINDIR", r"C:\Windows")
        dirs.append(os.path.join(win_dir, "Fonts"))
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            dirs.append(os.path.join(local_app, "Microsoft", "Windows", "Fonts"))
    elif sys.platform == "darwin":
        dirs.extend([
            "/System/Library/Fonts",
            "/Library/Fonts",
            os.path.expanduser("~/Library/Fonts"),
        ])
    else:
        dirs.extend([
            "/usr/share/fonts",
            "/usr/local/share/fonts",
            os.path.expanduser("~/.local/share/fonts"),
            os.path.expanduser("~/.fonts"),
        ])
    return [d for d in dirs if os.path.isdir(d)]


def _parse_font_names(name_table):
    """name テーブルから {(名前ID, 言語): 文字列} を返す。言語は "ja" / "en" / "" """
    names = {}
    count, str_offset = struct.unpack(">HH", name_table[2:6])
    for i in range(count):
        rec = name_table[6 + i * 12:18 + i * 12]
        if len(rec) < 12:
            break
        platform, _, lang_id, name_id, length, offset = struct.unpack(">6H", rec)
        if name_id not in (1, 2, 4, 16, 17):
            continue
        raw = name_table[str_offset + offset:str_offset + offset + length]
        if platform == 3:
            lang = {0x0411: "ja", 0x0409: "en"}.get(lang_id, "")
            text = raw.decode("utf-16-be", "ignore")
        elif platform == 0:
            lang = ""
            text = raw.decode("utf-16-be", "ignore")
        elif platform == 1 and lang_id == 0:
            lang = ""
            text = raw.decode("mac_roman", "ignore")
        else:
            continue
        text = text.replace("\x00", "").strip()
        if text:
            names.setdefault((name_id, lang), text)
    return names


def _read_font_faces(font_path):
    """
    フォントファイルに含まれる書体の情報をリストで返す（.ttc は複数）。
    輪郭を持たないフォント（ビットマップ・カラー絵文字）や壊れたファイルは除く。
    """
    stat = os.stat(font_path)
    key = (os.path.normcase(os.path.abspath(font_path)), stat.st_mtime, stat.st_size)
    if key in _FONT_INFO_CACHE:
        return _FONT_INFO_CACHE[key]

    faces = []
    try:
        with open(font_path, "rb") as f:
            head = f.read(12)
            offsets = [0]
            if head[:4] == b"ttcf":
                num = struct.unpack(">I", head[8:12])[0]
                offsets = list(struct.unpack(f">{num}I", f.read(4 * num))) if num <= 256 else []

            for index, start in enumerate(offsets):
                f.seek(start)
                num_tables = struct.unpack(">4sH6x", f.read(12))[1]
                tables = {}
                for _ in range(num_tables):
                    tag, _, offset, length = struct.unpack(">4sIII", f.read(16))
                    tables[tag] = (offset, length)
                if b"name" not in tables or not (tables.keys() & {b"glyf", b"CFF ", b"CFF2"}):
                    continue

                f.seek(tables[b"name"][0])
                names = _parse_font_names(f.read(tables[b"name"][1]))

                has_japanese = False
                if b"OS/2" in tables:
                    f.seek(tables[b"OS/2"][0])
                    os2 = f.read(min(tables[b"OS/2"][1], 96))
                    if len(os2) >= 50:
                        # ulUnicodeRange の 49 ビット目 = ひらがな
                        has_japanese = bool(struct.unpack(">I", os2[46:50])[0] & (1 << 17))

                faces.append({
                    "path": font_path,
                    "index": index,
                    "names": names,
                    "japanese": has_japanese,
                    "variable": b"fvar" in tables,
                })
    except (OSError, struct.error):
        faces = []

    _FONT_INFO_CACHE[key] = faces
    return faces


def _font_display_name(face, is_en):
    """一覧に表示する書体名（例: 游ゴシック Bold）"""
    names = face["names"]
    order = ("en", "", "ja") if is_en else ("ja", "en", "")
    title = next((names[(4, lang)] for lang in order if (4, lang) in names), "")
    if not title:
        title = next((names[(1, lang)] for lang in order if (1, lang) in names), "")
    if not title:
        title = os.path.basename(face["path"])
    if face["variable"]:
        title += " (variable)" if is_en else "（可変フォント）"
    return title


def _scan_available_fonts(base_dir, is_en=False):
    """
    同梱 fonts フォルダと、パソコンに入っている全フォントの一覧を返す。
    並び順は、同梱 → 日本語が使えるもの → その他。
    """
    seen = set()

    def _collect(folder):
        found = []
        for root, _, files in os.walk(folder):
            for fname in files:
                if not fname.lower().endswith(_SUPPORTED_FONT_EXTS):
                    continue
                path = os.path.join(root, fname)
                norm = os.path.normcase(os.path.abspath(path))
                if norm in seen:
                    continue
                seen.add(norm)
                try:
                    found.extend(dict(face) for face in _read_font_faces(path))
                except OSError:
                    continue
        return found

    bundled = _collect(os.path.join(base_dir, "fonts"))
    bundled.sort(key=lambda f: os.path.basename(f["path"]).lower())
    for face in bundled:
        face["label"] = ("[Bundled] " if is_en else "[同梱] ") + _font_display_name(face, is_en)

    system = []
    for folder in _get_system_font_dirs():
        system.extend(_collect(folder))
    for face in system:
        face["label"] = _font_display_name(face, is_en)
    # 「.」で始まる名前は OS 内部用のフォント
    system = [f for f in system if not f["label"].startswith(".")]
    system.sort(key=lambda f: (not f["japanese"], f["label"].lower()))

    # 同じ名前が並ぶ場合はファイル名を付けて区別する
    results = bundled + system
    counts = {}
    for face in results:
        counts[face["label"]] = counts.get(face["label"], 0) + 1
    for face in results:
        if counts[face["label"]] > 1:
            face["label"] += f" - {os.path.basename(face['path'])}"
    return results


def _get_face_file(face):
    """
    書体を単独で含むフォントファイルのパスを返す。
    FreeCAD は .ttc の先頭の書体しか読めないため、2番目以降は一時フォルダへ取り出す。
    """
    path, index = face["path"], face["index"]
    if index == 0:
        return path

    stat = os.stat(path)
    out_dir = os.path.join(tempfile.gettempdir(), "ClickFactoryFonts")
    stem = os.path.splitext(os.path.basename(path))[0]
    out_path = os.path.join(out_dir, f"{stem}_{index}_{stat.st_size}_{int(stat.st_mtime)}.ttf")
    if os.path.isfile(out_path):
        return out_path

    with open(path, "rb") as f:
        f.seek(12 + 4 * index)
        f.seek(struct.unpack(">I", f.read(4))[0])
        header = f.read(12)
        num_tables = struct.unpack(">H", header[4:6])[0]
        records = [struct.unpack(">4sIII", f.read(16)) for _ in range(num_tables)]
        directory = b""
        body = b""
        body_start = 12 + 16 * num_tables
        for tag, checksum, offset, length in records:
            f.seek(offset)
            directory += struct.pack(">4sIII", tag, checksum, body_start + len(body), length)
            body += f.read(length) + b"\0" * (-length % 4)

    os.makedirs(out_dir, exist_ok=True)
    tmp_path = f"{out_path}.{os.getpid()}.tmp"
    with open(tmp_path, "wb") as f:
        f.write(header + directory + body)
    os.replace(tmp_path, out_path)
    return out_path


def _find_missing_chars(font_path, text):
    """フォントに入っていない文字を返す。判定できない場合は空文字"""
    try:
        raw_font = QtGui.QRawFont(font_path, 16.0)
        if not raw_font.isValid():
            return ""
        chars = dict.fromkeys(ch for ch in text if not ch.isspace())
        return "".join(ch for ch in chars if not raw_font.supportsCharacter(ord(ch)))
    except Exception:
        return ""


class TextFontDialog(TranslatedDialog):
    """文字の入力欄と、フォントの選択・検索・プレビューを持つダイアログ"""
    def __init__(self, title, label, text="", parent=None):
        super(TextFontDialog, self).__init__(parent)
        is_en = (get_language() == "English")
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        self.setWindowTitle(title)
        self.resize(480, 300)
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()

        self.edit_text = QtWidgets.QLineEdit()
        self.edit_text.setText(text)
        form.addRow(label, self.edit_text)

        # フォント選択 + 参照ボタン
        font_row = QtWidgets.QHBoxLayout()
        self.combo_font = QtWidgets.QComboBox()
        self.combo_font.setMinimumContentsLength(24)
        self.combo_font.setMaxVisibleItems(25)
        self.fonts_list = _scan_available_fonts(base_dir, is_en)
        self.btn_browse_font = QtWidgets.QPushButton("..." if is_en else "参照...")
        self.btn_browse_font.setMaximumWidth(64)
        font_row.addWidget(self.combo_font, 1)
        font_row.addWidget(self.btn_browse_font)
        form.addRow("<b>Font:</b>" if is_en else "<b>フォント:</b>", font_row)

        # フォントの絞り込み
        filter_row = QtWidgets.QHBoxLayout()
        self.edit_font_filter = QtWidgets.QLineEdit()
        self.edit_font_filter.setPlaceholderText(
            "Part of the font name" if is_en else "フォント名の一部（例: 明朝、Yu、Bold）"
        )
        self.chk_japanese = QtWidgets.QCheckBox("Japanese only" if is_en else "日本語対応のみ")
        filter_row.addWidget(self.edit_font_filter, 1)
        filter_row.addWidget(self.chk_japanese)
        form.addRow("<b>Find Font:</b>" if is_en else "<b>フォントを探す:</b>", filter_row)
        self.lbl_font_count = QtWidgets.QLabel("")
        form.addRow("", self.lbl_font_count)
        self._refresh_font_combo()

        # プレビュー
        self.lbl_preview = QtWidgets.QLabel()
        self.lbl_preview.setMinimumHeight(64)
        self.lbl_preview.setMaximumHeight(90)
        align_center = (
            QtCore.Qt.AlignmentFlag.AlignCenter
            if hasattr(QtCore.Qt, "AlignmentFlag")
            else QtCore.Qt.AlignCenter
        )
        self.lbl_preview.setAlignment(align_center)
        self.lbl_preview.setStyleSheet(
            "background-color: #ffffff; color: #222222; border: 1px solid #bbbbbb; padding: 6px;"
        )
        form.addRow("<b>Preview:</b>" if is_en else "<b>フォントプレビュー:</b>", self.lbl_preview)

        layout.addLayout(form)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.validate_and_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

        self.edit_text.textChanged.connect(self.update_preview)
        self.combo_font.currentIndexChanged.connect(self.update_preview)
        self.edit_font_filter.textChanged.connect(self._on_font_filter_changed)
        self.chk_japanese.toggled.connect(self._on_font_filter_changed)
        self.btn_browse_font.clicked.connect(self.on_browse_font)
        self.update_preview()

    def on_browse_font(self, *args):
        lang = get_language()
        title = "Select Font File" if lang == "English" else "フォントファイルを選択"
        filt = "Font Files (*.ttf *.otf *.ttc);;All Files (*)"
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, title, "", filt)
        if not path or not os.path.isfile(path):
            return

        norm_target = os.path.normcase(os.path.abspath(path))
        target = None
        for i, face in enumerate(self.fonts_list):
            if os.path.normcase(os.path.abspath(face["path"])) == norm_target:
                target = i
                break

        if target is None:
            try:
                faces = [dict(face) for face in _read_font_faces(path)]
            except OSError:
                faces = []
            if not faces:
                QtWidgets.QMessageBox.warning(
                    self,
                    "Font Error" if lang == "English" else "フォントエラー",
                    "This font file cannot be used."
                    if lang == "English"
                    else "このフォントファイルは使用できません。"
                )
                return
            for face in faces:
                face["label"] = "[Custom] " + _font_display_name(face, lang == "English")
            target = len(self.fonts_list)
            self.fonts_list.extend(faces)

        # 絞り込みを解除して、選んだフォントを表示する
        for widget in (self.edit_font_filter, self.chk_japanese):
            widget.blockSignals(True)
        self.edit_font_filter.setText("")
        self.chk_japanese.setChecked(False)
        for widget in (self.edit_font_filter, self.chk_japanese):
            widget.blockSignals(False)
        self._refresh_font_combo(target)
        self.update_preview()

    def _refresh_font_combo(self, select=None):
        """絞り込み条件に合うフォントを一覧に表示する。select は選択する fonts_list の番号"""
        if select is None:
            select = self.combo_font.currentData()
        words = self.edit_font_filter.text().lower().split()
        only_japanese = self.chk_japanese.isChecked()

        self.combo_font.blockSignals(True)
        self.combo_font.clear()
        # 先頭は「自動」（番号 -1）
        self.combo_font.addItem("Automatic (standard)" if get_language() == "English" else "自動（標準）", -1)
        new_row = None
        shown = 0
        for i, face in enumerate(self.fonts_list):
            if only_japanese and not face["japanese"]:
                continue
            # 日本語名・英語名・ファイル名のどれでも探せるようにする
            haystack = " ".join(
                [face["label"], os.path.basename(face["path"]), *face["names"].values()]
            ).lower()
            if not all(word in haystack for word in words):
                continue
            if i == select:
                new_row = shown + 1
            self.combo_font.addItem(face["label"], i)
            shown += 1
        if new_row is None:
            # 検索中は最初に見つかった書体、それ以外は「自動」を選ぶ
            new_row = 1 if words and shown else 0
        self.combo_font.setCurrentIndex(new_row)
        self.combo_font.blockSignals(False)

        total = len(self.fonts_list)
        self.lbl_font_count.setText(
            f"{shown} of {total} fonts" if get_language() == "English" else f"{shown} / {total} 書体を表示中"
        )

    def _on_font_filter_changed(self, *args):
        self._refresh_font_combo()
        self.update_preview()

    def _current_face(self):
        index = self.combo_font.currentData()
        return None if index is None or int(index) < 0 else self.fonts_list[int(index)]

    def _current_font_path(self):
        """選択中の書体のファイルパスを返す。使えない場合は None"""
        face = self._current_face()
        if face is None:
            return None
        try:
            return _get_face_file(face)
        except (OSError, struct.error):
            return None

    def update_preview(self, *args):
        """選択中のフォントでプレビューを更新する（DB重複登録なし）"""
        text = self.edit_text.text().strip()
        if not text:
            text = "Preview"

        face = self._current_face()
        font_path = self._current_font_path()
        family = _get_cached_font_family(font_path) if font_path else None

        preview_font = QtGui.QFont(family, 18) if family else QtGui.QFont()
        preview_font.setPointSize(18)
        if family and face:
            # 同じファミリの太字・細字などを見分けられるよう、書体のスタイルを指定する
            names = face["names"]
            for key in ((17, "en"), (17, ""), (2, "en"), (2, "")):
                if key in names:
                    preview_font.setStyleName(names[key])
                    break
        self.lbl_preview.setFont(preview_font)
        self.lbl_preview.setText(text)

    def validate_and_accept(self):
        is_en = (get_language() == "English")
        text = self.edit_text.text()
        if not text.strip():
            QtWidgets.QMessageBox.warning(
                self,
                "Input Error" if is_en else "入力エラー",
                "Please enter at least one character." if is_en else "文字を1文字以上入力してください。"
            )
            return

        if self._current_face() is None:
            # 「自動」のときは、文字に合うフォントをツール側で選ぶ
            self.accept()
            return

        font_path = self._current_font_path()
        if not font_path or not os.path.isfile(font_path):
            QtWidgets.QMessageBox.warning(
                self,
                "Font Error" if is_en else "フォントエラー",
                "No valid font file is selected. Please select a .ttf/.otf/.ttc file."
                if is_en
                else "有効なフォントファイルが見つかりません。「参照...」から .ttf / .otf / .ttc ファイルを選択してください。"
            )
            return

        missing = _find_missing_chars(font_path, text)
        if missing:
            shown = missing[:20] + ("..." if len(missing) > 20 else "")
            answer = QtWidgets.QMessageBox.question(
                self,
                "Missing Characters" if is_en else "文字の確認",
                f"The selected font does not contain these characters:\n\n{shown}\n\n"
                "They will be missing or replaced by a box. Create anyway?"
                if is_en
                else f"選んだフォントには、次の文字が入っていません。\n\n{shown}\n\n"
                "この文字は出ないか、四角の記号になります。このまま作成しますか？",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                QtWidgets.QMessageBox.No
            )
            if answer != QtWidgets.QMessageBox.Yes:
                return

        self.accept()

    @staticmethod
    def get_text_and_font(parent, title, label, text=""):
        """(文字, フォントのパス, OKか) を返す。「自動」のときパスは空文字"""
        dlg = TextFontDialog(title, label, text, parent)
        run = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
        if run() != QtWidgets.QDialog.Accepted:
            return "", "", False
        return dlg.edit_text.text(), dlg._current_font_path() or "", True

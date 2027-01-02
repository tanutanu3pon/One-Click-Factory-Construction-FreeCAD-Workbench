# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Make3DText.py
import os
import sys
import math
import struct
import tempfile
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtCore, QtGui
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language, tr as _t
from Core.TextShape import whole_faces
from Core.Tidy import tidy

# フォントDBへの重複登録（メモリリーク）を防ぐセッションキャッシュ
# key: 正規化ファイルパス -> value: ファミリ名 (取得失敗時は None)
_LOADED_FONT_CACHE = {}

_SUPPORTED_FONT_EXTS = (".ttf", ".otf", ".ttc")

# フォント情報のセッションキャッシュ
# key: (正規化ファイルパス, 更新時刻, サイズ) -> value: _read_font_faces の結果
_FONT_INFO_CACHE = {}


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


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


def _calc_min_bottom_thickness(plate_t):
    """凹モードで底面貫通・中抜き脱落を防ぐために残す最小底肉厚 (mm)"""
    pt = max(0.5, float(plate_t))
    return max(0.5, min(1.0, round(pt * 0.30, 2)))


def _calc_max_engrave_depth(plate_t):
    """凹モードで安全に彫り込める最大深さ (mm)"""
    pt = max(0.5, float(plate_t))
    min_bot = _calc_min_bottom_thickness(pt)
    return max(0.2, round(pt - min_bot, 2))


class Text3DDialog(TranslatedDialog):
    def __init__(self, base_dir, parent=None):
        super(Text3DDialog, self).__init__(parent)
        self.base_dir = base_dir
        self._last_mode = 1
        self._saved_emboss_h = 5.0

        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle(_t("3D文字・銘板作成", "3D Text & Nameplate Generator"))
        self.resize(480, 620)

        main_layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()

        # 1. テキスト入力（複数行対応）
        self.text_edit = QtWidgets.QPlainTextEdit()
        self.text_edit.setPlainText("ClickFactory")
        self.text_edit.setMaximumHeight(76)
        form.addRow(_t("<b>テキスト (改行対応):</b>", "<b>Text (Multi-line):</b>"), self.text_edit)

        # 2. フォント選択 + 参照ボタン (.ttf / .otf / .ttc)
        font_row = QtWidgets.QHBoxLayout()
        self.combo_font = QtWidgets.QComboBox()
        self.combo_font.setMinimumContentsLength(24)
        self.combo_font.setMaxVisibleItems(25)
        self.fonts_list = _scan_available_fonts(base_dir, is_en)

        self.btn_browse_font = QtWidgets.QPushButton(_t("参照...", "..."))
        self.btn_browse_font.setMaximumWidth(64)
        self.btn_browse_font.clicked.connect(self.on_browse_font)
        font_row.addWidget(self.combo_font, 1)
        font_row.addWidget(self.btn_browse_font)
        form.addRow(_t("<b>フォント (.ttf/.otf/.ttc):</b>", "<b>Font (.ttf/.otf/.ttc):</b>"), font_row)

        # フォントの絞り込み
        filter_row = QtWidgets.QHBoxLayout()
        self.edit_font_filter = QtWidgets.QLineEdit()
        self.edit_font_filter.setPlaceholderText(
            _t("フォント名の一部（例: 明朝、Yu、Bold）", "Part of the font name")
        )
        self.chk_japanese = QtWidgets.QCheckBox(_t("日本語対応のみ", "Japanese only"))
        filter_row.addWidget(self.edit_font_filter, 1)
        filter_row.addWidget(self.chk_japanese)
        form.addRow(_t("<b>フォントを探す:</b>", "<b>Find Font:</b>"), filter_row)
        self.lbl_font_count = QtWidgets.QLabel("")
        form.addRow("", self.lbl_font_count)
        self._refresh_font_combo()

        # 3. リアルタイム・フォントプレビュー（キャッシュ利用）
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
        form.addRow(_t("<b>フォントプレビュー:</b>", "<b>Preview:</b>"), self.lbl_preview)

        # 4. 造形モード
        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems([
            "文字のみ (Text Only)",
            "凸 / 浮き出し (プレート付き)",
            "凹 / 彫り込み (プレート付き)"
        ])
        self.combo_mode.setCurrentIndex(1)
        form.addRow("<b>造形モード:</b>", self.combo_mode)

        # 5. 台座形状
        self.combo_plate = QtWidgets.QComboBox()
        self.combo_plate.addItems([
            "四角形プレート",
            "角丸プレート",
            "楕円プレート",
            "ダイカット台座 (文字輪郭)"
        ])
        self.combo_plate.setCurrentIndex(1)
        form.addRow("<b>台座の形状:</b>", self.combo_plate)

        # 6. 行揃え
        self.combo_align = QtWidgets.QComboBox()
        self.combo_align.addItems([
            "中央揃え",
            "左揃え",
            "右揃え"
        ])
        form.addRow("<b>行揃え:</b>", self.combo_align)

        # 7. 寸法スピンボックス
        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(3.0, 300.0)
        self.spin_size.setValue(20.0)
        self.spin_size.setSuffix(" mm")
        form.addRow("<b>文字サイズ:</b>", self.spin_size)

        self.lbl_text_h = QtWidgets.QLabel("<b>文字の高さ (凸):</b>")
        self.spin_text_h = QtWidgets.QDoubleSpinBox()
        self.spin_text_h.setRange(0.2, 100.0)
        self.spin_text_h.setSingleStep(0.2)
        self.spin_text_h.setDecimals(2)
        self.spin_text_h.setValue(5.0)
        self.spin_text_h.setSuffix(" mm")
        form.addRow(self.lbl_text_h, self.spin_text_h)

        self.spin_line_gap = QtWidgets.QDoubleSpinBox()
        self.spin_line_gap.setRange(0.8, 3.0)
        self.spin_line_gap.setSingleStep(0.05)
        self.spin_line_gap.setValue(1.25)
        self.spin_line_gap.setSuffix(" x")
        form.addRow("<b>行間倍率:</b>", self.spin_line_gap)

        self.spin_plate_t = QtWidgets.QDoubleSpinBox()
        self.spin_plate_t.setRange(1.0, 50.0)
        self.spin_plate_t.setSingleStep(0.5)
        self.spin_plate_t.setDecimals(2)
        self.spin_plate_t.setValue(2.0)
        self.spin_plate_t.setSuffix(" mm")
        form.addRow("<b>プレート厚み:</b>", self.spin_plate_t)

        self.spin_margin = QtWidgets.QDoubleSpinBox()
        self.spin_margin.setRange(1.0, 50.0)
        self.spin_margin.setSingleStep(0.5)
        self.spin_margin.setValue(5.0)
        self.spin_margin.setSuffix(" mm")
        form.addRow("<b>プレート余白:</b>", self.spin_margin)

        main_layout.addLayout(form)

        # 凹モード時の残存底肉厚インジケータ
        self.lbl_depth_guard = QtWidgets.QLabel("")
        self.lbl_depth_guard.setStyleSheet("color: #0b6623; font-weight: bold;")
        self.lbl_depth_guard.setWordWrap(True)
        main_layout.addWidget(self.lbl_depth_guard)

        main_layout.addWidget(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.validate_and_accept)
        btn_box.rejected.connect(self.reject)
        main_layout.addWidget(btn_box)

        # シグナル接続
        self.text_edit.textChanged.connect(self.update_preview)
        self.combo_font.currentIndexChanged.connect(self.update_preview)
        self.edit_font_filter.textChanged.connect(self._on_font_filter_changed)
        self.chk_japanese.toggled.connect(self._on_font_filter_changed)
        self.combo_mode.currentIndexChanged.connect(self._on_mode_changed)
        self.spin_plate_t.valueChanged.connect(self._sync_engrave_limits)
        self.spin_text_h.valueChanged.connect(self._update_depth_guard_label)

        self._on_mode_changed()
        self.update_preview()

    def on_browse_font(self):
        lang = get_language()
        title = _t("フォントファイルを選択", "Select Font File")
        filt = _t("フォントファイル", "Font files") + " (*.ttf *.otf *.ttc);;" + _t("すべてのファイル", "All files") + " (*)"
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
                    _t("フォントエラー", "Font Error"),
                    _t("このフォントファイルは使用できません。", "This font file cannot be used.")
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
        new_row = 0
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
                new_row = shown
            self.combo_font.addItem(face["label"], i)
            shown += 1
        if shown:
            self.combo_font.setCurrentIndex(new_row)
        self.combo_font.blockSignals(False)

        total = len(self.fonts_list)
        self.lbl_font_count.setText(
            _t(f"{shown} / {total} 書体を表示中", f"{shown} of {total} fonts")
        )

    def _on_font_filter_changed(self, *args):
        self._refresh_font_combo()
        self.update_preview()

    def _current_face(self):
        index = self.combo_font.currentData()
        return None if index is None else self.fonts_list[int(index)]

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
        text = self.text_edit.toPlainText().strip()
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

    def _on_mode_changed(self, *args):
        mode = self.combo_mode.currentIndex()
        has_plate = (mode != 0)

        self.combo_plate.setEnabled(has_plate)
        self.spin_plate_t.setEnabled(has_plate)
        self.spin_margin.setEnabled(has_plate)

        if mode == 2:
            # 凸/単体モードから凹モードへ移る際に元の文字高さを記憶
            if self._last_mode != 2:
                self._saved_emboss_h = self.spin_text_h.value()
            self.lbl_text_h.setText(
                _t("<b>彫り込み深さ (凹):</b>", "<b>Engraving Depth (Recessed):</b>")
            )
            self._sync_engrave_limits(auto_default=True)
        else:
            self.lbl_text_h.setText(
                _t("<b>文字の高さ (凸):</b>", "<b>Text Height:</b>")
            )
            self.spin_text_h.setMaximum(100.0)
            if self._last_mode == 2:
                self.spin_text_h.setValue(max(0.5, min(100.0, self._saved_emboss_h)))
            self.lbl_depth_guard.setText("")

        self._last_mode = mode

    def _sync_engrave_limits(self, *args, auto_default=False):
        """凹モード時にプレート厚みと彫り込み深さ上限を連動させ、底面貫通を防止"""
        if self.combo_mode.currentIndex() != 2:
            self.lbl_depth_guard.setText("")
            return

        plate_t = self.spin_plate_t.value()
        max_depth = _calc_max_engrave_depth(plate_t)

        self.spin_text_h.blockSignals(True)
        self.spin_text_h.setMaximum(max_depth)
        if auto_default and self.spin_text_h.value() > max_depth:
            # 初期値(5.0mm > プレート2.0mm)のまま凹にした場合、安全な標準深さへ自動調整
            safe_init = min(max_depth, max(0.4, round(plate_t * 0.50, 2)))
            self.spin_text_h.setValue(safe_init)
        elif self.spin_text_h.value() > max_depth:
            self.spin_text_h.setValue(max_depth)
        self.spin_text_h.blockSignals(False)

        self._update_depth_guard_label()

    def _update_depth_guard_label(self, *args):
        if self.combo_mode.currentIndex() != 2:
            self.lbl_depth_guard.setText("")
            return

        lang = get_language()
        plate_t = self.spin_plate_t.value()
        depth = self.spin_text_h.value()
        rem_bottom = max(0.0, plate_t - depth)
        max_depth = _calc_max_engrave_depth(plate_t)

        if lang == "English":
            self.lbl_depth_guard.setText(
                f"Bottom thickness guard: {rem_bottom:.2f} mm remaining "
                f"(max safe depth: {max_depth:.2f} mm - prevents piercing)."
            )
        else:
            self.lbl_depth_guard.setText(
                f"底面貫通防止ガード: 残存底肉厚 {rem_bottom:.2f} mm "
                f"(現在の最大彫り込み深さ: {max_depth:.2f} mm)"
            )

    def validate_and_accept(self):

        text = self.text_edit.toPlainText()
        if not text.strip():
            QtWidgets.QMessageBox.warning(
                self,
                _t("入力エラー", "Input Error"),
                _t("文字を1文字以上入力してください。", "Please enter at least one character.")
            )
            return

        font_path = self._current_font_path()
        if not font_path or not os.path.isfile(font_path):
            QtWidgets.QMessageBox.warning(
                self,
                _t("フォントエラー", "Font Error"),
                _t("有効なフォントファイルが見つかりません。「参照...」から .ttf / .otf / .ttc ファイルを選択してください。", "No valid font file is selected. Please select a .ttf/.otf/.ttc file.")
            )
            return

        missing = _find_missing_chars(font_path, text)
        if missing:
            shown = missing[:20] + ("..." if len(missing) > 20 else "")
            answer = QtWidgets.QMessageBox.question(
                self,
                _t("文字の確認", "Missing Characters"),
                _t(f"選んだフォントには、次の文字が入っていません。\n\n{shown}\n\n"
                "この文字は出ないか、四角の記号になります。このまま作成しますか？", f"The selected font does not contain these characters:\n\n{shown}\n\n"
                "They will be missing or replaced by a box. Create anyway?"),
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                QtWidgets.QMessageBox.No
            )
            if answer != QtWidgets.QMessageBox.Yes:
                return

        if self.combo_mode.currentIndex() == 2:
            plate_t = self.spin_plate_t.value()
            depth = self.spin_text_h.value()
            min_bot = _calc_min_bottom_thickness(plate_t)
            if (plate_t - depth) < (min_bot - 1e-4):
                QtWidgets.QMessageBox.warning(
                    self,
                    _t("深さエラー", "Depth Error"),
                    _t(f"底面貫通を防ぐため、彫り込み深さはプレート厚みより {min_bot:.2f} mm 以上小さくしてください。", f"Engraving depth must leave at least {min_bot:.2f} mm of bottom thickness.")
                )
                return

        self.accept()

    def get_values(self):
        return {
            "text": self.text_edit.toPlainText(),
            "font_path": self._current_font_path(),
            "mode": self.combo_mode.currentIndex(),
            "plate_shape": self.combo_plate.currentIndex(),
            "align": self.combo_align.currentIndex(),
            "size": self.spin_size.value(),
            "text_h": self.spin_text_h.value(),
            "line_gap": self.spin_line_gap.value(),
            "plate_t": self.spin_plate_t.value(),
            "margin": self.spin_margin.value(),
        }


class Tool_Make3DText:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "text3d.png").replace('\\', '/')
        return {
            'Pixmap': icon_path if os.path.exists(icon_path) else "",
            'MenuText': "3D文字・銘板作成",
            'ToolTip': "複数行テキストから3D文字、浮き出し銘板、底面貫通防止の彫り込み銘板を生成します"
        }

    def _make_char_faces(self, char_wires):
        """1文字分のワイヤー群から中抜き（O, A, 田 等）を正確に保持した2D面リストを構築"""
        valid_wires = []
        for w in char_wires:
            if w is None or w.isNull():
                continue
            if not w.isClosed():
                try:
                    pts = [v.Point for v in w.Vertexes]
                    if len(pts) >= 2 and (pts[0] - pts[-1]).Length > 1e-5:
                        w = Part.Wire(list(w.Edges) + [Part.makeLine(pts[-1], pts[0])])
                except Exception:
                    pass
            if w.isClosed():
                valid_wires.append(w)

        if not valid_wires:
            return []

        # 1. FreeCAD 標準の Bullseye FaceMaker（ネストした中抜き文字に最適）
        try:
            made = Part.makeFace(valid_wires, "Part::FaceMakerBullseye")
            if made and not made.isNull() and made.Faces:
                return list(made.Faces)
        except Exception:
            pass

        # 2. フォールバック: 面積順ソートによる手動ネスティング減算
        wire_faces = []
        for w in valid_wires:
            try:
                f = Part.Face(w)
                if f and not f.isNull() and f.Area > 1e-6:
                    wire_faces.append(f)
            except Exception:
                continue

        if not wire_faces:
            return []

        wire_faces.sort(key=lambda f: f.Area, reverse=True)
        result_faces = []
        used = [False] * len(wire_faces)

        for i, outer_f in enumerate(wire_faces):
            if used[i]:
                continue
            used[i] = True
            cur = outer_f
            bb_out = outer_f.BoundBox
            for j in range(i + 1, len(wire_faces)):
                if used[j]:
                    continue
                inner_f = wire_faces[j]
                bb_in = inner_f.BoundBox
                if (
                    bb_in.XMin >= bb_out.XMin - 1e-3
                    and bb_in.XMax <= bb_out.XMax + 1e-3
                    and bb_in.YMin >= bb_out.YMin - 1e-3
                    and bb_in.YMax <= bb_out.YMax + 1e-3
                ):
                    try:
                        cut_res = cur.cut(inner_f)
                        if cut_res and not cut_res.isNull() and cut_res.Faces:
                            cur = cut_res
                            used[j] = True
                    except Exception:
                        pass
            if cur.Faces:
                result_faces.extend(list(cur.Faces))

        return result_faces

    @staticmethod
    def _true_size(font_dir, font_file, size):
        """makeWireString に渡す大きさ。フォントごとに出来上がりの大きさがちがうので、大文字の M で合わせる

        size は字の枠の大きさ。大文字の高さは、ふつう枠の 0.73 倍になる
        """
        try:
            ys = [p.y for wires in Part.makeWireString("M", font_dir, font_file, 100.0, 0.0) for w in wires for e in w.Edges for p in e.discretize(Number=2)]
            tall = max(ys) - min(ys)
            return float(size) * 73.0 / tall if tall > 1e-3 else float(size)
        except Exception:
            return float(size)

    def _build_multiline_text_faces(self, text, font_path, size, line_gap, align_idx):
        """複数行テキストを配置・行揃えした2D面リストと全体のバウンディングボックスを返す"""
        font_dir = os.path.dirname(os.path.abspath(font_path))
        if not font_dir.endswith(os.sep):
            font_dir += os.sep
        font_file = os.path.basename(font_path)

        true_size = self._true_size(font_dir, font_file, size)
        raw_lines = text.splitlines()
        line_entries = []
        max_line_w = 0.0

        for idx, line_str in enumerate(raw_lines):
            if not line_str.strip():
                line_entries.append((idx, [], None))
                continue

            chars_wires = Part.makeWireString(line_str, font_dir, font_file, true_size, 0.0)
            line_faces = []
            for cw in chars_wires:
                if cw:
                    line_faces.extend(self._make_char_faces(cw))

            if not line_faces:
                line_entries.append((idx, [], None))
                continue

            line_faces = whole_faces(line_str, font_path, Part.makeCompound(line_faces)) or line_faces
            comp = Part.makeCompound(line_faces)
            bb = comp.BoundBox
            max_line_w = max(max_line_w, bb.XLength)
            line_entries.append((idx, line_faces, bb))

        all_faces = []
        step_y = float(size) * float(line_gap)

        for idx, line_faces, bb in line_entries:
            if not line_faces or bb is None:
                continue
            if align_idx == 0:  # 中央揃え
                dx = -bb.XMin - (bb.XLength * 0.5)
            elif align_idx == 2:  # 右揃え
                dx = -bb.XMax + (max_line_w * 0.5)
            else:  # 左揃え
                dx = -bb.XMin - (max_line_w * 0.5)

            dy = -idx * step_y
            shift = FreeCAD.Vector(dx, dy, 0.0)
            for f in line_faces:
                fc = f.copy()
                fc.translate(shift)
                all_faces.append(fc)

        if not all_faces:
            return [], None

        # テキスト全体のXY中心を原点 (0, 0) に揃える
        full_comp = Part.makeCompound(all_faces)
        full_bb = full_comp.BoundBox
        center_shift = FreeCAD.Vector(
            -(full_bb.XMin + full_bb.XMax) * 0.5,
            -(full_bb.YMin + full_bb.YMax) * 0.5,
            0.0
        )
        centered_faces = []
        for f in all_faces:
            fc = f.copy()
            fc.translate(center_shift)
            centered_faces.append(fc)

        centered_bb = Part.makeCompound(centered_faces).BoundBox
        return centered_faces, centered_bb

    def _make_rounded_rect_plate(self, x0, y0, plate_w, plate_h, plate_t, radius):
        """自己交差しない2D角丸長方形ワイヤーを押し出してプレートを作成"""
        r = min(float(radius), plate_w * 0.25, plate_h * 0.25)
        if r < 0.2:
            box = Part.makeBox(plate_w, plate_h, plate_t)
            box.translate(FreeCAD.Vector(x0, y0, 0.0))
            return box

        x1 = x0 + plate_w
        y1 = y0 + plate_h
        s = r * math.sqrt(0.5)

        p0 = FreeCAD.Vector(x0 + r, y0, 0.0)
        p1 = FreeCAD.Vector(x1 - r, y0, 0.0)
        p2 = FreeCAD.Vector(x1, y0 + r, 0.0)
        p3 = FreeCAD.Vector(x1, y1 - r, 0.0)
        p4 = FreeCAD.Vector(x1 - r, y1, 0.0)
        p5 = FreeCAD.Vector(x0 + r, y1, 0.0)
        p6 = FreeCAD.Vector(x0, y1 - r, 0.0)
        p7 = FreeCAD.Vector(x0, y0 + r, 0.0)

        m_br = FreeCAD.Vector((x1 - r) + s, (y0 + r) - s, 0.0)
        m_tr = FreeCAD.Vector((x1 - r) + s, (y1 - r) + s, 0.0)
        m_tl = FreeCAD.Vector((x0 + r) - s, (y1 - r) + s, 0.0)
        m_bl = FreeCAD.Vector((x0 + r) - s, (y0 + r) - s, 0.0)

        edges = [
            Part.makeLine(p0, p1),
            Part.Arc(p1, m_br, p2).toShape(),
            Part.makeLine(p2, p3),
            Part.Arc(p3, m_tr, p4).toShape(),
            Part.makeLine(p4, p5),
            Part.Arc(p5, m_tl, p6).toShape(),
            Part.makeLine(p6, p7),
            Part.Arc(p7, m_bl, p0).toShape(),
        ]
        wire = Part.Wire(edges)
        face = Part.Face(wire)
        return face.extrude(FreeCAD.Vector(0.0, 0.0, plate_t))

    def _join_pieces(self, plate, margin, plate_t):
        """余白が狭くて台座が文字ごとに分かれたとき、近い所どうしを帯でつないで1枚にする"""
        half = max(margin, 1.5)
        for _ in range(len(plate.Solids)):
            pieces = plate.Solids
            if len(pieces) < 2:
                break
            try:
                _, pairs, _ = min((pieces[0].distToShape(p) for p in pieces[1:]), key=lambda found: found[0])
                a, b = pairs[0]
                along = FreeCAD.Vector(b.x - a.x, b.y - a.y, 0.0)
                if along.Length < 1e-6:
                    break
                turn = math.degrees(math.atan2(along.y, along.x))
                band = Part.makeBox(along.Length + 2.0 * half, 2.0 * half, plate_t, FreeCAD.Vector(-half, -half, 0.0))
                band.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), turn)
                band.translate(FreeCAD.Vector(a.x, a.y, 0.0))
                joined = plate.fuse(band)
                if joined.isNull() or len(joined.Solids) >= len(pieces):
                    break
                plate = joined
            except Exception as e:
                FreeCAD.Console.PrintWarning(f"Make3DText: {e}\n")
                break
        return plate

    def _make_base_plate(self, plate_shape_idx, text_bb, margin, plate_t, text_faces):
        """指定された形状（四角・角丸・楕円・ダイカット）の台座プレートを生成"""
        plate_w = text_bb.XLength + (margin * 2.0)
        plate_h = text_bb.YLength + (margin * 2.0)
        x0 = text_bb.XMin - margin
        y0 = text_bb.YMin - margin
        cx = (text_bb.XMin + text_bb.XMax) * 0.5
        cy = (text_bb.YMin + text_bb.YMax) * 0.5

        # 0: 四角形プレート
        if plate_shape_idx == 0:
            plate = Part.makeBox(plate_w, plate_h, plate_t)
            plate.translate(FreeCAD.Vector(x0, y0, 0.0))
            return plate

        # 1: 角丸プレート
        if plate_shape_idx == 1:
            return self._make_rounded_rect_plate(x0, y0, plate_w, plate_h, plate_t, margin * 0.75)

        # 2: 楕円プレート（MajorRadius >= MinorRadius を厳守）
        if plate_shape_idx == 2:
            # √2倍で、文字の四角の角がちょうど楕円に乗る（それより小さいと、角の文字がはみ出す）
            rx = max(1.0, (text_bb.XLength * 0.5) * 1.4143 + margin)
            ry = max(1.0, (text_bb.YLength * 0.5) * 1.4143 + margin)
            center = FreeCAD.Vector(cx, cy, 0.0)
            if rx >= ry:
                ell = Part.Ellipse(center, rx, ry)
            else:
                ell = Part.Ellipse(
                    FreeCAD.Vector(cx, cy + ry, 0.0),
                    FreeCAD.Vector(cx + rx, cy, 0.0),
                    center
                )
            wire = Part.Wire([ell.toShape()])
            face = Part.Face(wire)
            return face.extrude(FreeCAD.Vector(0.0, 0.0, plate_t))

        # 3: ダイカット台座（各文字の外郭をオフセットして一体化）
        die_solids = []
        extrude_vec = FreeCAD.Vector(0.0, 0.0, plate_t)
        for f in text_faces:
            added = False
            try:
                outer_wire = getattr(f, "OuterWire", None)
                if outer_wire and not outer_wire.isNull():
                    off = outer_wire.makeOffset2D(margin, 0)
                    off_wires = list(off.Wires) if off and not off.isNull() else []
                    if off_wires:
                        off_wires.sort(key=lambda w: w.Length, reverse=True)
                        off_face = Part.Face(off_wires[0])
                        if off_face and not off_face.isNull() and off_face.Area > 1e-4:
                            die_solids.append(off_face.extrude(extrude_vec))
                            added = True
            except Exception:
                added = False

            if not added:
                fbb = f.BoundBox
                die_solids.append(
                    self._make_rounded_rect_plate(
                        fbb.XMin - margin, fbb.YMin - margin,
                        fbb.XLength + margin * 2.0, fbb.YLength + margin * 2.0,
                        plate_t, margin * 0.75
                    )
                )

        if not die_solids:
            return self._make_rounded_rect_plate(x0, y0, plate_w, plate_h, plate_t, margin * 0.75)

        if len(die_solids) == 1:
            return die_solids[0]

        for tol in (0.0, 1e-3, 1e-2):
            try:
                fused = (
                    die_solids[0].multiFuse(die_solids[1:], tol)
                    if tol > 0.0
                    else die_solids[0].multiFuse(die_solids[1:])
                )
                if fused and not fused.isNull() and fused.Solids:
                    return self._join_pieces(fused, margin, plate_t)
            except Exception:
                continue

        return Part.makeCompound(die_solids)

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = tidy(shape)
            if cleaned and not cleaned.isNull():
                return cleaned
        except Exception:
            pass
        return shape

    def create_3d_text(self, vals, lang="日本語"):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Text3DDesign")
        doc.openTransaction("Create3DText")

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("3D文字・銘板生成", lang),
                    initial_text=translate_text("フォントから文字輪郭を抽出中...", lang)
                )

                text_faces, text_bb = self._build_multiline_text_faces(
                    vals["text"], vals["font_path"],
                    vals["size"], vals["line_gap"], vals["align"]
                )
                if not text_faces or text_bb is None:
                    raise ValueError(
                        _t("選択したフォントから文字の輪郭を生成できませんでした。別のフォントをお試しください。", "Could not generate 2D text outlines with the selected font.")
                    )

                mode = vals["mode"]
                text_h = max(0.2, float(vals["text_h"]))
                plate_t = max(1.0, float(vals["plate_t"]))
                margin = max(1.0, float(vals["margin"]))

                # --- モード 0: 文字のみ ---
                if mode == 0:
                    bar.update(55, translate_text("文字ソリッドを押し出し中...", lang))
                    ext_vec = FreeCAD.Vector(0.0, 0.0, text_h)
                    text_solids = [f.extrude(ext_vec) for f in text_faces]
                    final_shape = (
                        text_solids[0]
                        if len(text_solids) == 1
                        else Part.makeCompound(text_solids)
                    )
                    obj_name = "Text3D_Only"
                    color = (0.20, 0.55, 0.90)

                # --- モード 1: 凸 / 浮き出し ---
                elif mode == 1:
                    bar.update(40, translate_text("台座プレートを生成中...", lang))
                    plate_solid = self._make_base_plate(
                        vals["plate_shape"], text_bb, margin, plate_t, text_faces
                    )

                    bar.update(65, translate_text("浮き出し文字を押し出し・結合中...", lang))
                    # プレート上面へわずかに食い込ませて確実にブーリアン一体化
                    overlap = min(0.15, plate_t * 0.20)
                    ext_vec = FreeCAD.Vector(0.0, 0.0, text_h + overlap)
                    z_shift = FreeCAD.Vector(0.0, 0.0, plate_t - overlap)
                    text_solids = []
                    for f in text_faces:
                        s = f.extrude(ext_vec)
                        s.translate(z_shift)
                        text_solids.append(s)

                    fused = None
                    for tol in (0.0, 1e-3, 1e-2):
                        try:
                            cand = (
                                plate_solid.multiFuse(text_solids, tol)
                                if tol > 0.0
                                else plate_solid.multiFuse(text_solids)
                            )
                            if cand and not cand.isNull() and cand.Solids:
                                fused = cand
                                break
                        except Exception:
                            continue

                    final_shape = fused if fused is not None else Part.makeCompound([plate_solid] + text_solids)
                    final_shape = self._safe_remove_splitter(final_shape)
                    obj_name = "Text3D_Emboss"
                    color = (0.85, 0.72, 0.35)

                # --- モード 2: 凹 / 彫り込み（底面貫通防止ガード付き） ---
                else:
                    bar.update(40, translate_text("台座プレートを生成中...", lang))
                    plate_solid = self._make_base_plate(
                        vals["plate_shape"], text_bb, margin, plate_t, text_faces
                    )

                    # 直接呼び出し時でも絶対に底面を突き抜けない安全クランプ
                    max_safe_depth = _calc_max_engrave_depth(plate_t)
                    eff_depth = max(0.2, min(text_h, max_safe_depth))

                    bar.update(65, translate_text("彫り込みカッターを生成・減算中...", lang))
                    cut_top_extra = 1.0
                    ext_vec = FreeCAD.Vector(0.0, 0.0, eff_depth + cut_top_extra)
                    z_start = FreeCAD.Vector(0.0, 0.0, plate_t - eff_depth)

                    cutter_solids = []
                    for f in text_faces:
                        s = f.extrude(ext_vec)
                        s.translate(z_start)
                        cutter_solids.append(s)

                    cutter_comp = (
                        cutter_solids[0]
                        if len(cutter_solids) == 1
                        else Part.makeCompound(cutter_solids)
                    )

                    engraved = None
                    try:
                        cand = plate_solid.cut(cutter_comp)
                        if cand and not cand.isNull() and cand.Solids:
                            engraved = cand
                    except Exception:
                        engraved = None

                    # 一括Cutに失敗した場合は文字ごとに順次減算へフォールバック
                    if engraved is None:
                        acc = plate_solid
                        for cs in cutter_solids:
                            try:
                                nxt = acc.cut(cs)
                                if nxt and not nxt.isNull() and nxt.Solids:
                                    acc = nxt
                            except Exception:
                                continue
                        engraved = acc

                    final_shape = self._safe_remove_splitter(engraved)
                    obj_name = "Text3D_Engrave"
                    color = (0.72, 0.78, 0.85)

                bar.update(90, translate_text("FreeCADへモデルを登録中...", lang))
                obj = doc.addObject("Part::Feature", obj_name)
                obj.Shape = final_shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = color
                    obj.ViewObject.DisplayMode = "Flat Lines"

                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            try:
                doc.abortTransaction()
            except Exception:
                pass
            FreeCAD.Console.PrintError(f"Make3DText error: {str(e)}\n")
            err_title = _t("エラー", "Error")
            err_msg = (
                _t(f"3D文字の生成中にエラーが発生しました:\n{str(e)}", f"An error occurred during 3D text generation:\n{str(e)}")
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)

    def Activated(self):
        lang = get_language()
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        dlg = Text3DDialog(base_dir, parent=FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()
        self.create_3d_text(vals, lang=lang)


FreeCADGui.addCommand('Ring_Make3DText', Tool_Make3DText())
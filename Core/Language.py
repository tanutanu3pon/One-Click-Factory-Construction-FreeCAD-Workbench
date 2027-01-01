# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Language.py
"""表示する言語の入口。文章を選ぶ所は、全部ここの tr を通す

    from Core.Language import tr as _t
    _t("高さ", "Height")

日本語と英語は、プログラムの中に並べて書く。3つ目からの言語は、英語をもとに訳した辞書
translations/dictionary_<言語>.json（例: dictionary_de.json）を置くだけでよい。訳がない文は、英語で出る。
辞書の元は translations/make_template.py で作る。数や名前が入る所は、辞書では {0} {1} と書く（順番は入れ替えてよい）。
"""
import json
import os
import re

import FreeCAD

LANG_JA = "日本語"
LANG_EN = "English"
SETTING = "User parameter:BaseApp/Preferences/Mod/ClickFactory"

# FreeCAD の設定に書かれる言語の名前 → 辞書の名前
CODES = {
    "german": "de", "french": "fr", "spanish": "es", "italian": "it", "portuguese": "pt", "dutch": "nl", "polish": "pl", "czech": "cs", "russian": "ru", "ukrainian": "uk",
    "turkish": "tr", "korean": "ko", "vietnamese": "vi", "indonesian": "id", "swedish": "sv", "norwegian": "no", "danish": "da", "finnish": "fi", "hungarian": "hu", "romanian": "ro",
    "greek": "el", "arabic": "ar", "chinese_simplified": "zh_cn", "chinese_traditional": "zh_tw", "portuguese,_brazilian": "pt_br", "spanish,_argentina": "es_ar",
}
FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "translations")
JAPANESE = re.compile("[\u3041-\u30fa\u30fc-\u30ff\u4e00-\u9fff]")
TAIL = re.compile(r"^((?:<[^>]+>|[\s・*])*)(.*?)((?:</[^>]+>|<br>|[:：\s])*)$", re.S)

_BOOKS = {}                 # 言語 -> Book（辞書がなければ None）
_GIVEN = {}                 # 言語 -> すでに訳して渡した文。画面を出すときに、同じ文をもう一度訳さないために覚えておく


# ---------------------------------------------------------------- 3つ目からの言語の辞書
class Book:
    """英語 → その言語の辞書。{0} の入った文は、型として調べる"""
    def __init__(self, words):
        self.words, self.shapes, self.seen = {}, [], {}
        for english, text in words.items():
            if not isinstance(text, str) or not text.strip():
                continue
            if re.search(r"\{\d+\}", english):
                parts = re.split(r"\{\d+\}", english)
                fixed = max(parts, key=len)
                if len(fixed.strip()) > 1:
                    pattern = "(.*?)".join(re.escape(p) for p in parts)
                    self.shapes.append((sum(map(len, parts)), fixed, re.compile(pattern + r"\Z", re.S), text))
            else:
                self.words[english] = text
        self.shapes.sort(key=lambda row: -row[0])           # 決まった文字が長い型から調べる

    def _whole(self, text):
        if text in self.words:
            return self.words[text]
        for _size, fixed, pattern, answer in self.shapes:
            if fixed in text:
                found = pattern.match(text)
                if found:
                    values = [self.find(v) or v for v in found.groups()]
                    return re.sub(r"\{(\d+)\}", lambda m: values[int(m.group(1))] if int(m.group(1)) < len(values) else m.group(0), answer)
        return None

    def find(self, text):
        """訳。なければ None"""
        if not text or not re.search("[A-Za-z]", text):
            return None
        if text not in self.seen:
            if len(self.seen) > 20000:
                self.seen.clear()
            self.seen[text] = None                          # 同じ文を中でくり返し調べない
            self.seen[text] = self._find(text)
        return self.seen[text]

    def _find(self, text):
        head, core, tail = TAIL.match(text).groups()
        # コロンや飾りも含めて辞書にあれば、それを使う。なければ、飾りを外した中身を訳す
        if text in self.words:
            return self.words[text]
        if core != text and core in self.words:
            return head + self.words[core] + tail
        number = re.match(r"(\d{3}(?:-\w)?) ([A-Z].{3,})\Z", core)
        if number and self.words.get(number.group(2)):      # 標識の番号が付いた名前。「{0} to {1}」のような形より先に調べる
            return f"{head}{number.group(1)} {self.words[number.group(2)]}{tail}"
        out = self._whole(text)
        if out is None and core and core != text:
            out = self._whole(core)
            out = None if out is None else head + out + tail
        number = re.match(r"(\d{3}(?:-\w)?) (.+)\Z", core) if out is None else None
        if number:                                          # 標識の番号のあとの名前だけを訳す
            name = self.find(number.group(2))
            out = f"{head}{number.group(1)} {name}{tail}" if name else None
        if out is None:                                     # 何行かの文は、行ごとに訳す
            pieces = re.split(r"(\n|<br>|<hr>|</tr>|</td>|</li>)", text)
            if len(pieces) > 1:
                done = [p if n % 2 else (self.find(p) or p) for n, p in enumerate(pieces)]
                out = "".join(done) if done != pieces else None
        return out


def _book(code):
    """その言語の辞書。ファイルがないか、壊れていれば None"""
    if code not in _BOOKS:
        _BOOKS[code] = None
        path = os.path.join(FOLDER, f"dictionary_{code}.json")
        if code not in ("ja", "en") and os.path.isfile(path):
            try:
                with open(path, encoding="utf-8-sig") as f:
                    words = json.load(f)
                if isinstance(words, dict):
                    _BOOKS[code] = Book(words)
            except (OSError, ValueError) as e:
                FreeCAD.Console.PrintWarning(f"[ClickFactory] dictionary_{code}.json could not be read: {e}\n")
    return _BOOKS[code]


def languages():
    """使える言語の一覧"""
    try:
        names = [re.fullmatch(r"dictionary_([a-z]{2}(?:_[a-z]{2})?)\.json", n) for n in sorted(os.listdir(FOLDER))]
    except OSError:
        names = []
    return ["ja", "en"] + [m.group(1) for m in names if m and m.group(1) not in ("ja", "en")]


# ---------------------------------------------------------------- 今の言語
def _code(name):
    """言語の名前（Japanese / ja_JP / 日本語 / German / de など）→ 辞書の名前。使えない言語は英語。空なら None"""
    s = str(name or "").strip().lower().replace("-", "_").replace(" ", "_")
    if not s:
        return None
    if s == "ja" or s.startswith(("ja_", "japanese", "日本語")):
        return "ja"
    if s == "en" or s.startswith(("en_", "english")):
        return "en"
    s = CODES.get(s, s)
    for code in (s, s.split("_")[0]):                       # pt_br がなければ pt
        if re.fullmatch("[a-z]{2}(?:_[a-z]{2})?", code) and _book(code) is not None:
            return code
    return "en"


def _detect_freecad_language():
    """FreeCAD本体の表示言語を取得する（未設定時は実際の表示言語、次にOSの言語）"""
    try:
        param_main = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
        name = param_main.GetString("Language", "")
        if name:
            return name
    except Exception:
        pass

    try:
        import FreeCADGui
        name = FreeCADGui.getLocale()
        if name:
            return name
    except Exception:
        pass

    try:
        from Core.QtCompat import QtCore
        return QtCore.QLocale.system().name()
    except Exception:
        return ""


def language_code():
    """今の表示言語（ja / en / de など）。毎回、設定を確かめる"""
    try:
        code = _code(FreeCAD.ParamGet(SETTING).GetString("Language", ""))      # ClickFactory だけの設定を先に見る
    except Exception:
        code = None
    return code or _code(_detect_freecad_language()) or "en"


def get_language():
    """もとになる言語（日本語か英語）。3つ目からの言語でも English を返し、そのあとで英語から訳す"""
    return LANG_JA if language_code() == "ja" else LANG_EN


def init_language():
    get_language()


def set_language(name):
    """ClickFactory の言語を決める。name = 日本語 / English / de など"""
    code = _code(name) or "en"
    try:
        FreeCAD.ParamGet(SETTING).SetString("Language", {"ja": "Japanese", "en": "English"}.get(code, code))

        import Core.Dictionary as Dictionary
        Dictionary.load_dictionary()
    except Exception as e:
        FreeCAD.Console.PrintWarning(f"[ClickFactory] Language setting could not be saved: {e}\n")


# ---------------------------------------------------------------- 文章を選ぶ入口
def _told(code, english):
    """英語の文の訳。訳した文は覚えておく"""
    book = _book(code)
    text = (book.find(english) if book else None) or english
    if text != english:
        given = _GIVEN.setdefault(code, set())
        if len(given) > 20000:
            given.clear()
        given.add(text)
    return text


def localize(text):
    """英語の文を、3つ目からの言語に訳す。日本語と英語の画面では、そのまま返す

    訳したあとの文が来たら、そのまま返す。ドイツ語の Kind（子ども）は、英語の kind（種類）と同じつづりなので、もう一度訳すと別の言葉になる
    """
    code = language_code()
    if code in ("ja", "en") or not isinstance(text, str) or text in _GIVEN.get(code, ()):
        return text
    return _told(code, text)


def names(ja, en):
    """その項目の、すべての言語での名前。別の言語で書き出した用紙を読むときに使う"""
    found = [ja, en]
    for code in languages()[2:]:
        book = _book(code)
        found.append((book.find(en) if book else None) or en)
    return set(found)


def tr(ja, en):
    """今の言語の文を選ぶ"""
    code = language_code()
    if code == "ja":
        return ja
    if code == "en" or not isinstance(en, str):
        return en
    return _told(code, en)

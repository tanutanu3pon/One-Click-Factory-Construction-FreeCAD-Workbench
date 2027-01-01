# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""
画面とAIへの説明の言葉を決める。
・tr   … 画面に出す言葉。ドイツ語など3つ目からの言語では、Ringのほかの道具と同じ辞書（translations）で訳す
・base … AIと画面の両方に使う言葉。日本語か英語のまま渡し、画面に出す所で show を通す
・ai   … AIだけが読む言葉。日本語か英語。辞書には入れない
・FreeCADの中では、Ringのほかの道具と同じ決まり（Core.Language）に従う
・通訳プログラム（mcp_server.py）はFreeCADの外で動くため、FreeCADが書いておいたファイルを読む
途中で言葉が混ざらないよう、起動したときに一度だけ決める。
"""
import os
import re
import sys

FILE = "language.txt"


def _detect():
    """（英語をもとにするか, 3つ目からの言語の辞書）"""
    if __package__:
        from Core import Language
        code = Language.language_code()
        return code != "ja", Language._book(code) if code not in ("ja", "en") else None
    try:
        with open(os.path.join(os.path.dirname(sys.argv[1]), FILE), encoding="utf-8") as f:
            return f.read().strip() != "Japanese", None
    except (IndexError, OSError, ValueError):
        return True, None


ENGLISH, BOOK = _detect()


def base(ja, en):
    return en if ENGLISH else ja


ai = base


def show(text):
    """英語の文を、画面の言語に訳す。訳がなければ、そのまま。" " の中の、物やボタンの名前は訳さない"""
    if not BOOK or not text:
        return text
    if text not in BOOK.words:
        names = []
        hidden = re.sub('"([^"\n]*)"', lambda m: f'"\ue000{names.append(m.group(1)) or len(names) - 1}\ue001"', text)
        found = BOOK.find(hidden) if names else None
        if found:
            return re.sub("\ue000(\\d+)\ue001", lambda m: names[int(m.group(1))], found)
    return BOOK.find(text) or text


def tr(ja, en):
    return show(en) if ENGLISH else ja


def share(folder):
    """通訳プログラムが同じ言葉を使えるように書いておく。書けなくても困るのは言葉だけ"""
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, FILE), "w", encoding="utf-8") as f:
            f.write("English" if ENGLISH else "Japanese")
    except OSError:
        pass

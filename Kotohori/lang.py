# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""
画面とAIへの説明の言葉を、日本語か英語に決める。日本語以外の言語では英語になる。
・FreeCADの中では、Ringのほかの道具と同じ決まり（Core.Language）に従う
・通訳プログラム（mcp_server.py）はFreeCADの外で動くため、FreeCADが書いておいたファイルを読む
途中で言葉が混ざらないよう、起動したときに一度だけ決める。
"""
import os
import sys

FILE = "language.txt"


def _detect():
    if __package__:
        from Core.Language import get_language
        return get_language() == "English"
    try:
        with open(os.path.join(os.path.dirname(sys.argv[1]), FILE), encoding="utf-8") as f:
            return f.read().strip() != "Japanese"
    except (IndexError, OSError, ValueError):
        return True


ENGLISH = _detect()


def tr(ja, en):
    return en if ENGLISH else ja


def share(folder):
    """通訳プログラムが同じ言葉を使えるように書いておく。書けなくても困るのは言葉だけ"""
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, FILE), "w", encoding="utf-8") as f:
            f.write("English" if ENGLISH else "Japanese")
    except OSError:
        pass

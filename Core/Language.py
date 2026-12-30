# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Language.py
import FreeCAD

LANG_JA = "日本語"
LANG_EN = "English"

_CURRENT_LANG = None


def _is_japanese(name):
    """言語名・ロケール名（Japanese / ja / ja_JP / 日本語 など）が日本語かを判定する"""
    s = str(name or "").strip().lower().replace("-", "_")
    return s == "ja" or s.startswith(("ja_", "japanese", "日本語"))


def _is_english(name):
    s = str(name or "").strip().lower().replace("-", "_")
    return s == "en" or s.startswith(("en_", "english"))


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


def init_language():
    global _CURRENT_LANG

    # 1. ClickFactory 独自の言語設定を最優先
    custom_lang = ""
    try:
        param_custom = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/ClickFactory")
        custom_lang = param_custom.GetString("Language", "")
    except Exception:
        pass

    if _is_japanese(custom_lang):
        _CURRENT_LANG = LANG_JA
        return
    if _is_english(custom_lang):
        _CURRENT_LANG = LANG_EN
        return

    # 2. FreeCAD本体の言語に従う（日本語なら日本語、それ以外はすべて英語）
    _CURRENT_LANG = LANG_JA if _is_japanese(_detect_freecad_language()) else LANG_EN


def get_language():
    # 古いキャッシュを使わず、毎回設定を確認する
    init_language()
    return _CURRENT_LANG


def set_language(lang):
    global _CURRENT_LANG
    _CURRENT_LANG = LANG_JA if _is_japanese(lang) else LANG_EN
    try:
        param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/ClickFactory")
        param.SetString("Language", "Japanese" if _CURRENT_LANG == LANG_JA else "English")

        import Core.Dictionary as Dictionary
        Dictionary.load_dictionary()
    except Exception as e:
        FreeCAD.Console.PrintWarning(f"[ClickFactory] Language setting could not be saved: {e}\n")

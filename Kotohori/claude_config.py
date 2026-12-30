# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""
Claudeのパソコン用アプリの設定ファイルに、KOTOHORIを登録する。
Windowsでは版によって置き場所が違うため、新しい場所から順に探す。
ほかの設定には触らず、書き換える前に必ず控えを取る。
"""
import glob
import json
import os
import shutil
import sys
import time

from .lang import tr

FILE = "claude_desktop_config.json"
KEY = "kotohori"


class ConfigError(Exception):
    """利用者にそのまま見せてよい日本語のエラー"""


def _newest(folders):
    def when(folder):
        path = os.path.join(folder, FILE)
        return os.path.getmtime(path if os.path.isfile(path) else folder)
    return max(folders, key=when) if folders else None


def find_config(env=None, platform=None):
    """アプリが実際に読む設定ファイルの場所。アプリが見つからなければ None"""
    env, platform = env or os.environ, platform or sys.platform
    if platform == "darwin":
        folder = os.path.join(os.path.expanduser("~"), "Library", "Application Support", "Claude")
    elif platform.startswith("win"):
        local, roaming = env.get("LOCALAPPDATA", ""), env.get("APPDATA", "")
        folder = None
        for pattern in (os.path.join(local, "Claude-Data", "[Cc]laude_*"),
                        os.path.join(local, "Packages", "Claude_*", "LocalCache", "Roaming", "Claude")):
            folder = _newest([f for f in glob.glob(pattern) if os.path.isdir(f)]) if local else None
            if folder:
                break
        folder = folder or os.path.join(roaming, "Claude")
    else:
        folder = os.path.join(os.path.expanduser("~"), ".config", "Claude")
    return os.path.join(folder, FILE) if os.path.isdir(folder) else None


def _read(path):
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
        data = json.loads(text) if text.strip() else {}
    except (OSError, ValueError) as e:
        raise ConfigError(tr(f"Claudeの設定ファイルを読めないため、変更しませんでした。\n{path}\n{e}",
            f"The Claude settings file could not be read, so nothing was changed.\n{path}\n{e}"))
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        raise ConfigError(tr(f"Claudeの設定ファイルの形が想定と違うため、変更しませんでした。\n{path}",
            f"The Claude settings file has an unexpected format, so nothing was changed.\n{path}"))
    return data


def is_registered(path, entry):
    try:
        return bool(path) and _read(path).get("mcpServers", {}).get(KEY) == entry
    except ConfigError:
        return False


def _write(path, data):
    backup = None
    if os.path.isfile(path):
        backup = f"{path}.kotohori_{time.strftime('%Y%m%d_%H%M%S')}.bak"
        shutil.copy2(path, backup)
    tmp = path + ".kotohori_tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError as e:
        raise ConfigError(tr(f"設定ファイルに書き込めませんでした。\n{path}\n{e}", f"The settings file could not be written.\n{path}\n{e}"))
    return backup


def register(path, entry):
    """登録する。すでに同じ登録があれば何もしない。控えの場所を返す"""
    data = _read(path)
    if data.get("mcpServers", {}).get(KEY) == entry:
        return None
    data.setdefault("mcpServers", {})[KEY] = entry
    return _write(path, data)


def unregister(path):
    data = _read(path)
    if KEY not in data.get("mcpServers", {}):
        return None
    del data["mcpServers"][KEY]
    return _write(path, data)

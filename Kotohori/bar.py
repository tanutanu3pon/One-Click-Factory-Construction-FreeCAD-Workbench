# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""よく使うマイボタンを、FreeCADの上のツールバーに並べる。どのワークベンチでも押せる"""
import json

import FreeCADGui

from . import buttons, recipe, state
from .lang import tr
from .qt import QtCore, QtWidgets
from .toolspec import ToolError

NAME, MOST = "KotohoriMyButtons", 30


def pinned():
    try:
        names = json.loads(state.params().GetString("Pinned", "[]"))
        return [n for n in names if isinstance(n, str)][:MOST] if isinstance(names, list) else []
    except ValueError:
        return []


def _keep(names):
    state.params().SetString("Pinned", json.dumps(names, ensure_ascii=False))
    refresh()


def pin(name, on):
    names = [n for n in pinned() if n != name]
    if on and len(names) >= MOST:
        raise ToolError(tr(f"ツールバーに出せるのは {MOST} 個までです。", f"You can pin up to {MOST} buttons."))
    _keep(names + [name] if on else names)


def renamed(old, new):
    if old in pinned():
        _keep([new if n == old else n for n in pinned()])


def refresh():
    """今の内容で並べ直す。1つもなければ、ツールバーを隠す"""
    main = FreeCADGui.getMainWindow()
    bar = main.findChild(QtWidgets.QToolBar, NAME)
    rows = []
    for name in pinned():
        try:
            rows.append(recipe.load(name))
        except ToolError:                            # 消したボタンと、読めないボタンは並べない
            continue
    if bar is None:
        if not rows:
            return
        bar = QtWidgets.QToolBar(tr("KOTOHORI マイボタン", "KOTOHORI My Buttons"), main)
        bar.setObjectName(NAME)
        bar.setIconSize(QtCore.QSize(32, 24))
        main.addToolBar(bar)
    bar.clear()
    for data in rows:
        act = bar.addAction(buttons._picture(data), data["name"])
        act.setToolTip(data["name"] + ("\n" + data["note"] if data.get("note") else ""))
        act.triggered.connect(lambda *_a, k=data["name"]: buttons.press(k))
    bar.setVisible(bool(rows))

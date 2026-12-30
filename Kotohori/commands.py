# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""ワークベンチのボタン"""
import FreeCADGui

from . import panel, state
from .lang import tr
from .qt import QtCore


class Button:
    def __init__(self, icon, text, tip, func):
        self.icon, self.text, self.tip, self.func = icon, text, tip, func

    def GetResources(self):
        return {"Pixmap": f"{state.ICONS}/{self.icon}.svg", "MenuText": self.text, "ToolTip": self.tip}

    def Activated(self, *_args):
        self.func()


BUTTONS = {
    "Kotohori_Guide": Button("guide", tr("はじめに", "Getting Started"), tr("使い方の案内を開きます", "Opens the guide"), lambda: panel.get().show_page(0)),
    "Kotohori_Claude": Button("claude", tr("Claudeとつなぐ", "Connect Claude"), tr("Claudeのアプリから作るための手順を開きます", "Opens the steps for building from the Claude app"),
                              lambda: panel.get().show_page(1)),
    "Kotohori_Ollama": Button("ollama", tr("Ollamaで作る（オフライン）", "Build with Ollama (Offline)"), tr("このパソコンの中だけで動くAIと会話して作ります", "Chat with an AI that runs only on this computer"),
                              lambda: panel.get().show_page(2)),
    "Kotohori_Buttons": Button("buttons", tr("マイボタン", "My Buttons"), tr("会話で作った物をボタンにして、寸法を入れるだけで作ります",
        "Turn what you made into a button and rebuild it by typing sizes"),
                               lambda: panel.get().show_page(3)),
    "Kotohori_SelfTest": Button("test", tr("自己診断", "Self-Test"), tr("答えの分かる形を作って、正しく動くか確かめます", "Builds shapes with known answers to check that everything works"), state.self_test),
}
for _name, _button in BUTTONS.items():
    FreeCADGui.addCommand(_name, _button)


def opened():
    """KOTOHORIに切り替えたとき"""
    p = panel.get()
    p.show()
    p.refresh_claude()
    if state.auto_start() and not state.bridge.running:
        QtCore.QTimer.singleShot(0, _auto_link)          # 注意の画面を、切り替えが終わってから出す


def _auto_link():
    try:
        if not state.bridge.running:
            state.open_link()
    except OSError:
        pass
    panel.get().refresh_claude()

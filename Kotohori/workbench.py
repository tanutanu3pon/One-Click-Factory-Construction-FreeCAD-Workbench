# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""3つ目のワークベンチ「KOTOHORI」の登録。RingのInitGui.pyから呼ばれる"""
import os

import FreeCAD
import FreeCADGui
from .lang import tr


class KotohoriWorkbench(FreeCADGui.Workbench):
    MenuText = "KOTOHORI"
    ToolTip = tr("言葉で、彫る。AIに日本語で話しかけて、FreeCADでモデルを作ります",
        "Carve with words. Talk to an AI and build models in FreeCAD")
    Icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons", "kotohori.svg").replace("\\", "/")

    def Initialize(self):
        from . import commands
        names = list(commands.BUTTONS)
        self.appendToolbar("KOTOHORI", names)
        self.appendMenu("KOTOHORI", names)

    def Activated(self):
        from . import commands
        commands.opened()

    def GetClassName(self):
        return "Gui::PythonWorkbench"


def _show_bar():
    try:
        from . import bar
        bar.refresh()
    except Exception as e:
        FreeCAD.Console.PrintWarning(f"[KOTOHORI] {type(e).__name__}: {e}\n")


def register():
    """登録したクラスを返す。InitGui.pyは複数回読まれることがあるため、2回目以降は何もしない"""
    current = FreeCADGui.listWorkbenches().get("KotohoriWorkbench")
    if current is None:
        FreeCADGui.addWorkbench(KotohoriWorkbench())
    elif not isinstance(current, KotohoriWorkbench):
        FreeCAD.Console.PrintWarning(
            tr("単独版のKOTOHORIが先に読み込まれています。Modフォルダの中の「KOTOHORI」フォルダを外へ移し、"
            "FreeCADを再起動すると、Ringに入っているKOTOHORIが使えます。\n",
                "The standalone KOTOHORI was loaded first. Move the \"KOTOHORI\" folder out of the Mod folder and restart "
                "FreeCAD to use the one included in Ring.\n"))
        return None
    if FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/KOTOHORI").GetString("Pinned", "[]") not in ("", "[]"):
        from .qt import QtCore
        QtCore.QTimer.singleShot(3000, _show_bar)    # 起動が終わって、主画面ができてから並べる
    return KotohoriWorkbench

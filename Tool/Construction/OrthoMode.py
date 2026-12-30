# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/OrthoMode.py
"""直交モード（横と縦だけに線を引く）を切り替える"""
import os

import FreeCADGui

import Core.DraftStage as DraftStage
from Core.Language import get_language
from Core.QtCompat import QtGui, QtWidgets


def _t(ja, en):
    return en if get_language() == "English" else ja


class Tool_OrthoMode:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "draft_ortho.png").replace("\\", "/"),
            "MenuText": "直交モードの入・切",
            "ToolTip": "入にすると、「線を引く」の向きが横と縦だけに固定されます。線を引いている間は、F8キーでも切り替えられます",
        }

    def Activated(self):
        on = not DraftStage.ortho()
        DraftStage.set_ortho(on)
        text = _t("直交モード: 入（線は横と縦だけになります）", "Ortho mode: ON (horizontal and vertical only)") if on else _t(
            "直交モード: 切", "Ortho mode: OFF")
        QtWidgets.QToolTip.showText(QtGui.QCursor.pos(), text)
        FreeCADGui.getMainWindow().statusBar().showMessage(text, 5000)


FreeCADGui.addCommand("Construction_OrthoMode", Tool_OrthoMode())

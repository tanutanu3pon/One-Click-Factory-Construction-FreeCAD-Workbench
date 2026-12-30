# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/DrawLine.py
"""数値を打ちながら線を引く"""
import os

import FreeCADGui

import Core.DraftStage as DraftStage


class Tool_DrawLine:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "draft_line.png").replace("\\", "/"),
            "MenuText": "線を引く（数値入力）",
            "ToolTip": "長さや角度を打ちながら、2D CADのように線を引きます。1500 と打つと、カーソルの向きに1500の線になります",
        }

    def Activated(self):
        DraftStage.LineStage().start()


FreeCADGui.addCommand("Construction_DrawLine", Tool_DrawLine())

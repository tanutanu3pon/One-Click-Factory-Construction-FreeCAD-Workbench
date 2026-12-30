# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/TrimLine.py
"""線をトリムする"""
import os

import FreeCADGui

import Core.DraftStage as DraftStage


class Tool_TrimLine:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "draft_trim.png").replace("\\", "/"),
            "MenuText": "線をトリムする",
            "ToolTip": "消したい部分をクリックすると、交わっている線の所で切り取ります",
        }

    def Activated(self):
        DraftStage.EditStage(False).start()


FreeCADGui.addCommand("Construction_TrimLine", Tool_TrimLine())

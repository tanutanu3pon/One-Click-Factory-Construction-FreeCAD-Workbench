# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/ExtendLine.py
"""線を延長する"""
import os

import FreeCADGui

import Core.DraftStage as DraftStage


class Tool_ExtendLine:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "draft_extend.png").replace("\\", "/"),
            "MenuText": "線を延長する",
            "ToolTip": "延ばしたい端の近くをクリックすると、次に当たる線まで延びます。長さを打って延ばすこともできます",
        }

    def Activated(self):
        DraftStage.EditStage(True).start()


FreeCADGui.addCommand("Construction_ExtendLine", Tool_ExtendLine())

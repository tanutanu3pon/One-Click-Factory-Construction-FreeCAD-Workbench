# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeStoneWall.py
"""石積み（間知石・割石・雑割石・雑石・玉石・野面石）を、線に沿って作る。画面と部品は MakeBlockWall と同じ"""
import os

import FreeCADGui

import Tool.Construction.MakeBlockWall as MakeBlockWall


class Tool_MakeStoneWall:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "stone_wall.png").replace("\\", "/"),
            "MenuText": "石積みを作る",
            "ToolTip": "間知石・割石・玉石などの種類・積み方・勾配を選んで、線に沿って積みます。基礎コンクリートと裏込めも作り、数量をExcelに出します",
        }

    def Activated(self):
        MakeBlockWall.start(True)


FreeCADGui.addCommand("Construction_MakeStoneWall", Tool_MakeStoneWall())

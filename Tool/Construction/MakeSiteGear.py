# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeSiteGear.py
"""フェンス・仮囲い・照明・掲示板などの保安施設を選んで置く"""
import os

import FreeCADGui

import Core.SiteGear as SiteGear
import Core.SitePlace as SitePlace
from Core.Language import tr as _t


class Tool_MakeSiteGear:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "site_gear.png").replace("\\", "/"),
            "MenuText": "保安施設を置く",
            "ToolTip": "フェンス・バリケード・仮囲い・ゲート・照明・信号・掲示板・産廃コンテナ・敷鉄板などを選び、点や線に沿って置きます",
        }

    def Activated(self):
        SitePlace.run(SiteGear.GEAR, SiteGear.GROUPS, _t("保安施設を置く", "Place Safety Facilities"))


FreeCADGui.addCommand("Construction_MakeSiteGear", Tool_MakeSiteGear())

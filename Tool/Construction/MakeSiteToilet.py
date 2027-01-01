# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeSiteToilet.py
"""仮設トイレと手洗いを選んで置く"""
import os

import FreeCADGui

import Core.SiteHouse as SiteHouse
import Core.SitePlace as SitePlace
from Core.Language import tr as _t


class Tool_MakeSiteToilet:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "site_toilet.png").replace("\\", "/"),
            "MenuText": "仮設トイレを置く",
            "ToolTip": "洋式・和式・小便器・快適トイレ・多目的・手洗いなどの仮設トイレを選んで、図面に置きます",
        }

    def Activated(self):
        SitePlace.run(SiteHouse.TOILETS, [("toilet", "仮設トイレ・手洗い", "Portable toilets and washbasins")], _t("仮設トイレを置く", "Place Portable Toilets"))


FreeCADGui.addCommand("Construction_MakeSiteToilet", Tool_MakeSiteToilet())

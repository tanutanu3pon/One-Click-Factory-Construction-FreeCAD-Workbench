# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeSiteOffice.py
"""詰所・現場事務所・休憩所・倉庫を選んで置く"""
import os

import FreeCADGui

import Core.SiteHouse as SiteHouse
import Core.SitePlace as SitePlace
from Core.Language import tr as _t


class Tool_MakeSiteOffice:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "site_office.png").replace("\\", "/"),
            "MenuText": "詰所・現場事務所を置く",
            "ToolTip": "ユニットハウス・プレハブ・警備員ボックス・休憩所テント・倉庫などを選び、大きさを決めて図面に置きます",
        }

    def Activated(self):
        SitePlace.run(SiteHouse.HOUSES, [("house", "詰所・現場事務所・倉庫", "Offices, shelters and storage")], _t("詰所・現場事務所を置く", "Place Site Offices"))


FreeCADGui.addCommand("Construction_MakeSiteOffice", Tool_MakeSiteOffice())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeTrackTram.py
"""選んだ線に沿って、路面電車の軌道を作る"""
import FreeCADGui

import Core.MakeKit as Kit
import Core.Track as Track
import Core.TrackKit as TrackKit


class TrackDialog(TrackKit.TrackDialog):
    def __init__(self, parent=None, edges=()):
        super(TrackDialog, self).__init__(Track.TRAM, edges, parent)


class Tool_MakeTrackTram:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "track_tram.png"), "MenuText": "路面電車の軌道",
                "ToolTip": "選んだ直線やカーブに沿って、路面電車の線路を作ります。道路の中に埋まった軌道か、枕木が見える専用の軌道を選べます"}

    def Activated(self):
        TrackKit.run(Track.TRAM)


FreeCADGui.addCommand("Construction_MakeTrackTram", Tool_MakeTrackTram())

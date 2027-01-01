# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeTrackJR.py
"""選んだ線に沿って、在来線（JRなど）の軌道を作る"""
import FreeCADGui

import Core.MakeKit as Kit
import Core.Track as Track
import Core.TrackKit as TrackKit


class TrackDialog(TrackKit.TrackDialog):
    def __init__(self, parent=None, edges=()):
        super(TrackDialog, self).__init__(Track.JR, edges, parent)


class Tool_MakeTrackJR:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "track_jr.png"), "MenuText": "在来線の軌道",
                "ToolTip": "選んだ直線やカーブに沿って、在来線（JRなど、軌間 1,067 mm）の線路を作ります。レール・枕木・砂利の道床・カント付き。レールの重さや枕木の数も出ます"}

    def Activated(self):
        TrackKit.run(Track.JR)


FreeCADGui.addCommand("Construction_MakeTrackJR", Tool_MakeTrackJR())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeTrackPrivate.py
"""選んだ線に沿って、私鉄の軌道を作る"""
import FreeCADGui

import Core.MakeKit as Kit
import Core.Track as Track
import Core.TrackKit as TrackKit


class TrackDialog(TrackKit.TrackDialog):
    def __init__(self, parent=None, edges=()):
        super(TrackDialog, self).__init__(Track.PRIVATE, edges, parent)


class Tool_MakeTrackPrivate:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "track_private.png"), "MenuText": "私鉄の軌道",
                "ToolTip": "選んだ直線やカーブに沿って、私鉄の線路を作ります。軌間は 1,435・1,067・1,372・762 mm から選べます。枕木と砂利の道床付き"}

    def Activated(self):
        TrackKit.run(Track.PRIVATE)


FreeCADGui.addCommand("Construction_MakeTrackPrivate", Tool_MakeTrackPrivate())

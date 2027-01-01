# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeTrackBullet.py
"""選んだ線に沿って、新幹線の軌道を作る"""
import FreeCADGui

import Core.MakeKit as Kit
import Core.Track as Track
import Core.TrackKit as TrackKit


class TrackDialog(TrackKit.TrackDialog):
    def __init__(self, parent=None, edges=()):
        super(TrackDialog, self).__init__(Track.BULLET, edges, parent)


class Tool_MakeTrackBullet:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "track_bullet.png"), "MenuText": "新幹線の軌道",
                "ToolTip": "選んだ直線やカーブに沿って、新幹線の線路を作ります。砂利と枕木のバラスト軌道か、コンクリートの板のスラブ軌道を選べます"}

    def Activated(self):
        TrackKit.run(Track.BULLET)


FreeCADGui.addCommand("Construction_MakeTrackBullet", Tool_MakeTrackBullet())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeLiplessLure.py
"""リップのないルアーを作る。バイブレーション・シンキングペンシル・スピンテール・バナナ形"""
import FreeCADGui

import Core.LureKit as Lure
import Core.MakeKit as Kit
from Core.MakeKit import t

# form は、頭からの割合・上・下（高さに対して）・幅（半分の幅に対して）。belly は、腹のフックが0・1・2個のときの位置
KINDS = (
    {"name": ("バイブレーション（平たい体で震える）", "Lipless vibration"), "size": (65, 23, 12), "ball": 6, "count": 3, "hooks": 1, "tackle": 2.5, "float": False, "tie": 0.2,
     "square": 2.2, "weight": 0.26, "color": (0.3, 0.6, 0.75), "eye": 0.12, "eye_up": -0.05,
     "form": ((0, 0.07, 0.11, 0.32), (0.04, 0.13, 0.22, 0.5), (0.15, 0.35, 0.37, 0.82), (0.33, 0.52, 0.48, 1), (0.6, 0.36, 0.36, 0.78), (0.88, 0.15, 0.16, 0.42), (1, 0.11, 0.11, 0.32)),
     "belly": ((), (0.5,), (0.44, 0.7)),
     "action": ("背中で引くので、速く巻くと細かく震えます。底まで沈めて使えます。", "It is pulled from the back, so it vibrates quickly on a fast retrieve. You can fish it near the bottom.")},
    {"name": ("シンキングペンシル（ゆらゆら沈む）", "Sinking pencil"), "size": (85, 15, 13), "ball": 6, "count": 3, "hooks": 2, "tackle": 2.5, "float": False, "weight": 0.58,
     "color": (0.72, 0.78, 0.84), "eye": 0.09,
     "form": ((0, 0.12, 0.14, 0.28), (0.04, 0.24, 0.28, 0.52), (0.16, 0.4, 0.46, 0.85), (0.38, 0.48, 0.52, 1), (0.68, 0.38, 0.44, 0.82), (0.9, 0.22, 0.25, 0.48), (1, 0.15, 0.15, 0.32)),
     "belly": ((), (0.34,), (0.3, 0.66)), "action": ("ゆっくり引くと、尾を左右にゆらします。遠くまで投げやすい形です。", "On a slow retrieve the tail sways gently. The shape casts well.")},
    {"name": ("スピンテール（尾のブレードが回る）", "Tail spinner"), "size": (42, 19, 14), "ball": 6, "count": 2, "hooks": 1, "tackle": 1.8, "float": False, "tie": 0.24,
     "style": "blade", "weight": 0.3, "color": (0.85, 0.5, 0.6), "eye": 0.14, "eye_up": 0.05,
     "form": ((0, 0.12, 0.16, 0.36), (0.05, 0.22, 0.28, 0.56), (0.2, 0.42, 0.44, 0.9), (0.38, 0.5, 0.5, 1), (0.65, 0.36, 0.38, 0.78), (0.9, 0.2, 0.2, 0.5), (1, 0.16, 0.16, 0.4)),
     "belly": ((), (0.5,), (0.4, 0.74)), "action": ("沈むときも引くときも、尾のブレードが回って光ります。", "The tail blade spins and flashes both on the fall and on the retrieve."),
     "care": ("ブレードは、小さなサルカン（よりもどし）とリングで尾につなぎます。市販の金属のブレードも使えます。", "Attach the blade to the tail with a small swivel and split ring. A metal blade from a shop also works.")},
    {"name": ("バナナ形（体の曲がりで泳ぐ）", "Banana plug"), "size": (70, 15, 16), "ball": 5, "count": 1, "hooks": 2, "tackle": 2.5, "float": False, "either": True,
     "tie": 0.2, "bend": 0.75, "weight": 0.36, "color": (0.95, 0.6, 0.25), "eye": 0.12, "eye_up": 0.0,
     "form": ((0, 0.22, 0.26, 0.66), (0.05, 0.32, 0.36, 0.84), (0.2, 0.44, 0.46, 0.98), (0.45, 0.5, 0.5, 1), (0.75, 0.38, 0.38, 0.76), (0.95, 0.22, 0.22, 0.44), (1, 0.16, 0.16, 0.32)),
     "belly": ((), (0.45,), (0.36, 0.72)),
     "action": ("下を向いた頭が水を受けて、リップがなくても潜り、大きく体を振ります。", "The down-turned head catches the water, so it dives and wobbles widely without a lip.")},
)


class LiplessLureDialog(Lure.LureDialog):
    KINDS = KINDS
    TITLE = ("バイブレーション・沈むルアー作成", "Lipless and Sinking Lures")
    FILL = 40


class Tool_MakeLiplessLure:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "lipless_lure.png"), "MenuText": "バイブレーション・沈むルアー作成",
                "ToolTip": "リップのないルアーを作ります。バイブレーション、シンキングペンシル、スピンテール、バナナ形の4種類です。おもりの位置と、浮き沈みも計算します"}

    def Activated(self):
        dlg = LiplessLureDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = dlg.plan()
            Kit.create(t("バイブレーション・沈むルアー作成", "Lipless and Sinking Lures"), "LiplessLure", lambda step: Lure.build(p, "LiplessLure", step))


FreeCADGui.addCommand("Ring_MakeLiplessLure", Tool_MakeLiplessLure())

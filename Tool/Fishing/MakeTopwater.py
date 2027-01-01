# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Fishing/MakeTopwater.py
"""水面で使うルアーを作る。ポッパー・ペンシルベイト・ダーター・スイッシャー・ノイジー・セミ"""
import FreeCADGui

import Core.LureKit as Lure
import Core.MakeKit as Kit
from Core.MakeKit import t

# form は、頭からの割合・上・下（高さに対して）・幅（半分の幅に対して）。belly は、腹のフックが0・1・2個のときの位置
KINDS = (
    {"name": ("ポッパー（口で水をはじく）", "Popper (spits water)"), "size": (70, 17, 17), "ball": 6, "count": 1, "hooks": 1, "tackle": 2.5, "float": True, "style": "cup",
     "weight": 0.66, "color": (0.9, 0.35, 0.28), "eye": 0.2, "seal": 5,
     "form": ((0, 0.47, 0.47, 0.94), (0.15, 0.49, 0.49, 0.97), (0.32, 0.5, 0.5, 1), (0.6, 0.4, 0.4, 0.8), (0.85, 0.22, 0.24, 0.46), (1, 0.13, 0.13, 0.26)),
     "belly": ((), (0.36,), (0.3, 0.6)), "action": ("軽くあおると、くぼんだ口が音としぶきを出します。", "A light twitch makes the cupped mouth pop and splash.")},
    {"name": ("ペンシルベイト（首を振る）", "Pencil bait (walks side to side)"), "size": (95, 16, 15), "ball": 6, "count": 1, "hooks": 1, "tackle": 2.5, "float": True,
     "rise": (0.08, 0.24, 0.82, 0.96), "weight": 0.8, "color": (0.25, 0.55, 0.8), "eye": 0.1,
     "form": ((0, 0.12, 0.12, 0.25), (0.04, 0.25, 0.25, 0.5), (0.15, 0.4, 0.42, 0.82), (0.4, 0.5, 0.5, 1), (0.7, 0.44, 0.46, 0.9), (0.92, 0.26, 0.26, 0.54), (1, 0.15, 0.15, 0.3)),
     "belly": ((), (0.34,), (0.28, 0.56)),
     "action": ("おもりを尾に寄せてあります。さおを小さく動かすと、左右に首を振ります。", "The weight sits near the tail. Small rod twitches make it walk left and right.")},
    {"name": ("ダーター（口の切れこみで潜って泳ぐ）", "Darter (dives and wobbles)"), "size": (90, 18, 15), "ball": 5, "count": 1, "hooks": 2, "tackle": 3.5, "float": True,
     "style": "mouth", "nose": -0.16, "rise": (0.22, 0.36, 0.75, 0.94), "lift": 0.18, "weight": 0.47, "color": (0.45, 0.62, 0.3), "eye": 0.24, "eye_up": 0.35,
     "form": ((0, 0.3, 0.34, 0.6), (0.05, 0.38, 0.42, 0.78), (0.2, 0.5, 0.5, 1), (0.45, 0.48, 0.48, 0.96), (0.75, 0.32, 0.33, 0.66), (1, 0.14, 0.14, 0.28)),
     "belly": ((), (0.33,), (0.3, 0.66)), "action": ("引くと、口の切れこみが水を受けて少し潜り、体をゆすります。", "When pulled, the notched mouth makes it dive slightly and wobble.")},
    {"name": ("スイッシャー（プロペラ付き）", "Propeller bait"), "size": (80, 16, 15), "ball": 6, "count": 1, "hooks": 1, "tackle": 2.5, "float": True, "style": "props",
     "weight": 0.62, "color": (0.95, 0.7, 0.2), "eye": 0.17,
     "form": ((0, 0.2, 0.2, 0.42), (0.08, 0.36, 0.36, 0.74), (0.35, 0.5, 0.5, 1), (0.65, 0.48, 0.48, 0.96), (0.92, 0.32, 0.32, 0.66), (1, 0.2, 0.2, 0.42)),
     "belly": ((), (0.38,), (0.28, 0.74)), "action": ("引くと、前後のプロペラが回って水しぶきを上げます。", "The front and rear propellers spin and churn the water."),
     "care": ("プロペラは立てたまま印刷し、体との間に小さなビーズかワッシャーを入れると、よく回ります。", "Print the propellers as placed. A small bead or washer against the body helps them spin.")},
    {"name": ("ノイジー（大きなカップで左右に歩く）", "Crawler with a large cup"), "size": (60, 23, 22), "ball": 6, "count": 1, "hooks": 1, "tackle": 3.5, "float": True,
     "style": "bowl", "weight": 0.52, "color": (0.35, 0.35, 0.4), "eye": 0.2, "seal": 5,
     "form": ((0, 0.4, 0.4, 0.8), (0.25, 0.5, 0.5, 1), (0.6, 0.42, 0.44, 0.88), (0.88, 0.22, 0.24, 0.48), (1, 0.14, 0.14, 0.28)),
     "belly": ((), (0.34,), (0.28, 0.66)),
     "action": ("ゆっくり引くと、カップが水を受けて、音を立てながら左右に体を振ります。", "On a slow retrieve the cup makes it paddle noisily from side to side."),
     "care": ("カップは、ふちを下にして印刷します。平らな辺を上と下に向けて、鼻の先に接着します。", "Print the cup rim down. Glue it to the nose with the flat edges at the top and bottom.")},
    {"name": ("セミ（羽付き）", "Cicada (with wings)"), "size": (40, 17, 18), "ball": 5, "count": 1, "hooks": 1, "tackle": 1.2, "float": True, "style": "wings",
     "lift": 0, "weight": 0.55, "color": (0.42, 0.32, 0.22), "eye": 0.1, "eye_up": 0.1, "seal": 4,
     "form": ((0, 0.24, 0.26, 0.52), (0.06, 0.37, 0.38, 0.84), (0.25, 0.5, 0.5, 1), (0.5, 0.46, 0.46, 0.92), (0.8, 0.28, 0.3, 0.6), (1, 0.14, 0.14, 0.3)),
     "belly": ((), (0.3,), (0.25, 0.72)),
     "action": ("水面に落として、波紋が消えるまで待ちます。軽く震わせると、羽が水をたたきます。", "Drop it on the surface and wait for the ripples to fade. Shake it gently and the wings tap the water."),
     "care": ("羽は左右の溝に差して接着します。", "Glue the wings into the slots on each side.")},
)


class TopwaterDialog(Lure.LureDialog):
    KINDS = KINDS
    TITLE = ("トップウォーター作成", "Topwater Lures")
    FILL = 10


class Tool_MakeTopwater:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "topwater.png"), "MenuText": "トップウォーター作成",
                "ToolTip": "水面で使うルアーを作ります。ポッパー、ペンシルベイト、ダーター、スイッシャー、ノイジー、セミの6種類です。おもりの位置と、浮き沈みも計算します"}

    def Activated(self):
        dlg = TopwaterDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = dlg.plan()
            Kit.create(t("トップウォーター作成", "Topwater Lures"), "Topwater", lambda step: Lure.build(p, "Topwater", step))


FreeCADGui.addCommand("Ring_MakeTopwater", Tool_MakeTopwater())

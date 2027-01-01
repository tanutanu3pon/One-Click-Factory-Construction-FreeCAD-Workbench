# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/HoseKit.py
"""水槽のホースをつなぐ部品に共通の、ホースの寸法と差し込み口の形"""
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

# (名前, 内径, 外径)
TUBES = ((("エアチューブ 4/6", "Air tube 4/6"), 4.0, 6.0), (("ホース 9/12", "Hose 9/12"), 9.0, 12.0), (("ホース 12/16", "Hose 12/16"), 12.0, 16.0),
         (("ホース 16/22", "Hose 16/22"), 16.0, 22.0), (("ホース 19/27", "Hose 19/27"), 19.0, 27.0), (("ホース 25/34", "Hose 25/34"), 25.0, 34.0))


def tube_names():
    return [t(*n[0]) for n in TUBES]


class Mouth:
    """ホースに差し込む口の寸法。grip = 抜け止めの山を、ホースの内径より太くする長さ（直径で）"""
    def __init__(self, inner, outer, grip=0.0):
        self.inner, self.outer = inner, outer
        self.wall = max(0.9, inner * 0.11)
        self.root, self.bore = inner / 2, inner / 2 - self.wall
        self.peak = inner / 2 + max(0.3, inner * 0.045) + grip / 2
        self.pitch = min(6.0, max(2.4, inner * 0.45))
        self.long = self.pitch * 3 + 1.0
        self.collar = outer / 2 + 0.5                   # ホースの端が当たる、つば

    def points(self, start):
        """外形の (半径, 高さ)。start = つばの上の高さ。先へ行くほど細い山が3つ"""
        out, z = [(self.collar, start), (self.root, start), (self.root, start + 1.0)], start + 1.0
        for i in range(3):
            tip = self.root - (self.wall * 0.35 if i == 2 else 0.0)
            out += [(self.peak, z), (tip, z + self.pitch)]
            z += self.pitch
        return out


def turned(points):
    """(半径, 高さ) の並びを、z 軸のまわりに1回転させた立体"""
    points = [vec(r, 0, z) for i, (r, z) in enumerate(points) if i == 0 or points[i - 1] != (r, z)]
    return Part.Face(Part.makePolygon(points + points[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)


def arm(mouth, near):
    """原点から z の向きに伸びる1本。near = つばの下の面までの長さ。戻り値: (外側, 穴)"""
    points = [(0.0, 0.0), (mouth.collar, 0.0), (mouth.collar, near + 1.5)] + mouth.points(near + 1.5)[1:]
    top = near + 1.5 + mouth.long
    return turned(points + [(0.0, top)]), Part.makeCylinder(mouth.bore, top + 2.0, vec(0, 0, 0))


def reach(mouth, near):
    return near + 1.5 + mouth.long


def advice():
    return [t("つないだら、バケツなどで水もれがないか確かめてから使ってください。抜けが心配な所は、ホースバンドで締めます。", "Test for leaks over a bucket before use. Secure critical joints with hose clamps."),
            t("水道の圧がかかる所や、飲み水には使わないでください。", "Not for mains pressure or drinking water.")]

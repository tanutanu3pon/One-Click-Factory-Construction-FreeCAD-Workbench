# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Lathe.py
"""輪郭を回して作る形（皿・ボール・筒）と、印刷しやすい丸いねじ"""
import math

import Part

import Core.MakeKit as Kit
from Core.MakeKit import vec


def turned(path):
    """(半径, 高さ) の輪郭を、z 軸のまわりに回した立体

    path は [("line", 点), ("arc", 途中の点, 終わりの点), ("curve", [点, ...]), ...]。始めの1つは始まりの点
    """
    def _at(p):
        return vec(p[0], 0, p[1])
    edges, now = [], _at(path[0][-1])
    for p in path[1:] + [("line", path[0][-1])]:
        if p[0] == "curve":
            curve = Part.BSplineCurve()
            curve.interpolate([now] + [_at(q) for q in p[1]])
            edges.append(curve.toShape())
            now = _at(p[1][-1])
            continue
        then = _at(p[-1])
        if (then - now).Length < 1e-7:
            continue
        edges.append(Part.Arc(now, _at(p[1]), then).toShape() if p[0] == "arc" else Part.makeLine(now, then))
        now = then
    made = Part.Face(Part.Wire(edges)).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)
    if made.Volume < 0:
        made.reverse()
    return made


def screw(radius, deep, lead, z0, z1, step=10):
    """丸いねじ。円を、中心をずらして回しながら積み上げた形（右ねじ）。radius は山と谷の中間、deep は山の高さの半分"""
    n = max(4, int(math.ceil((z1 - z0) / lead * step)))
    rings = []
    for i in range(n + 1):
        z = z0 + (z1 - z0) * i / n
        a = 2 * math.pi * z / lead
        cx, cy = deep * math.cos(a), deep * math.sin(a)
        rings.append([vec(cx + radius * math.cos(math.pi * j / 12), cy + radius * math.sin(math.pi * j / 12), z) for j in range(24)])
    return Kit.skin(rings, math.pi * radius ** 2 * (z1 - z0))


def bend(center, r, a, b):
    """中心 center・半径 r の円の、角度 a から b（度）までの弧。turned の path に入れる"""
    mid, end = math.radians((a + b) / 2), math.radians(b)
    return ("arc", (center[0] + r * math.cos(mid), center[1] + r * math.sin(mid)), (center[0] + r * math.cos(end), center[1] + r * math.sin(end)))

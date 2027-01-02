# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Prism.py
"""2つの断面をつないだ立体を、平らな面だけで作る

makeLoft は、角でななめに切った断面をつなぐと、平らなはずの面を曲面として作る。そこに丸い穴をあけると、形が壊れる。
"""
import math

import FreeCAD
import Part


def _flat(a, b, c, d):
    """4点が1つの平面にあるか（ずれ 0.0000001 mm まで）"""
    u, v, w = ([q - p for p, q in zip(a, e)] for e in (b, c, d))
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    size = math.sqrt(sum(x * x for x in n))
    return size < 1e-9 or abs(sum(x * y for x, y in zip(n, w))) / size < 1e-7


def faces_of(one, two):
    """面ごとの点の並び。ねじれた面は、三角形2つに分ける"""
    out = [list(reversed(one)), list(two)]
    for i in range(len(one)):
        j = (i + 1) % len(one)
        a, b, c, d = one[i], one[j], two[j], two[i]
        out += [[a, b, c, d]] if _flat(a, b, c, d) else [[a, b, c], [a, c, d]]
    return out


def solid(one, two, k=1.0):
    """one・two = 同じ数の点の並び（それぞれ平らな断面）。k = 図面の倍率"""
    made = []
    for face in faces_of(one, two):
        points = [FreeCAD.Vector(*(c * k for c in p)) for p in face]
        made.append(Part.Face(Part.makePolygon(points + points[:1])))
    shell = Part.makeShell(made)
    shell.sewShape()
    if shell.ShapeType != "Shell":
        shell = Part.makeShell(shell.Faces)
    out = Part.makeSolid(shell)
    if out.Volume < 0:                              # 面の向きが内と外で逆
        out.reverse()
    return out

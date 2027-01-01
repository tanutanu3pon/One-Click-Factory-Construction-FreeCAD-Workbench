# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Graduation.py
"""定規や分度器の、目盛りの線と向きを付けた文字。彫るか、盛り上げる"""
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Core.QtCompat import QtCore

ENGRAVE, RAISE = range(2)
BOARD, INK = (1.0, 0.86, 0.35), (0.08, 0.10, 0.14)


def depth(style, thick):
    """目盛りの立体の (下の高さ, 厚み)"""
    deep = min(0.6, 0.4 * thick)
    return (thick - deep, deep + 0.5) if style == ENGRAVE else (thick, 0.6)


def line_plate(x0, y0, x1, y1, wide, high, z):
    """太さのある線"""
    return Kit.plate(Kit.ribbon([(x0, y0), (x1, y1)], wide), high, z)


def turned_text(text, x, y, wide, high, angle, rise, z):
    """まん中が (x, y) で、angle 度だけ回した文字"""
    out = []
    for s in Kit.text_solids(text, wide, high, rise):
        s.rotate(vec(0, 0, 0), vec(0, 0, 1), angle)
        out.append(s.translated(vec(x, y, z)))
    return out


def turned_words(painter, place, k, text, x, y, wide, high, angle, color=(20, 25, 35)):
    """下絵に、回した文字を書く"""
    painter.save()
    painter.translate(place((x, y)))
    painter.rotate(-angle)
    Kit.words(painter, lambda _p: QtCore.QPointF(0, 0), k, 0, 0, wide * 1.2, high * 1.2, text, color)
    painter.restore()


def finish(body, marks, style, name):
    if style == ENGRAVE:
        return [(name, t("定規", "Ruler"), Kit.carve(body, marks, 0.5), BOARD)]
    return [(name, t("定規", "Ruler"), body, BOARD), (name + "_Marks", t("目盛りと文字", "Marks and text"), Part.makeCompound(marks), INK)]

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Twist.py
"""ねじった棒の形（スクリューくぎ・ドリル）。断面は、直線でつないだ多角形にする

なめらかな閉じた曲線の断面をねじりながらつなぐと、FreeCAD が、つなぎ始めの点を取り違えて失敗することがある。
角のある断面なら、角と角がそのまま対応するので、ねじ山と同じように確実に作れる
"""
import FreeCAD
import Part

import Core.MakeKit as Kit
from Core.Language import tr as t


def _loft(rings, ruled):
    made = Part.makeLoft([Part.makePolygon(r + r[:1]) for r in rings], True, ruled)
    if made.Volume < 0:
        made.reverse()
    return made


def between(a, b):
    """輪 a と b にはさまれた部分の体積（平らな三角形に分けて数える）"""
    def six(p, q, r):
        return p.x * (q.y * r.z - q.z * r.y) - p.y * (q.x * r.z - q.z * r.x) + p.z * (q.x * r.y - q.y * r.x)
    low, high = [sum(ring, FreeCAD.Vector()) * (1.0 / len(ring)) for ring in (a, b)]
    size = 0.0
    for i in range(len(a)):
        j = (i + 1) % len(a)
        size += six(a[i], a[j], b[j]) + six(a[i], b[j], b[i]) + six(low, a[j], a[i]) + six(high, b[i], b[j])
    return abs(size) / 6.0


def twisted(rings, want):
    """同じ数の点の輪郭を、順につないだ立体。want = 体積の見積もり。だめなら、短く分けて作ってからつなぐ"""
    def good(shape, share=1.0):
        return shape.isValid() and len(shape.Solids) == 1 and abs(shape.Volume / (want * share) - 1) < 0.08
    for ruled in (False, True):
        try:
            made = _loft(rings, ruled)
            if good(made):
                return made
        except Exception as e:
            FreeCAD.Console.PrintLog(f"Twist: {e}\n")
    sizes = [between(a, b) for a, b in zip(rings, rings[1:])]
    whole = sum(sizes) or 1.0
    for each in (8, 4, 2):
        parts, n = [], len(rings) - 1
        try:
            for i in range(0, n, each):
                some = rings[i:min(i + each, n) + 1]
                parts.append(next(s for s in (_loft(some, r) for r in (False, True)) if good(s, sum(sizes[i:i + each]) / whole)))
            made = Kit.join(parts[0], parts[1:])
            if good(made):
                return made
        except (StopIteration, ValueError):
            continue
        except Exception as e:
            FreeCAD.Console.PrintLog(f"Twist: {e}\n")
    raise ValueError(t("形をつなげませんでした。寸法を少し変えてみてください。", "The shape could not be created. Try slightly different dimensions."))


def area(ring):
    return abs(sum(a.x * b.y - b.x * a.y for a, b in zip(ring, ring[1:] + ring[:1]))) / 2

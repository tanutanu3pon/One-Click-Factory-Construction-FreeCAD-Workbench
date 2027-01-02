# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Tidy.py
"""つなげた形の仕上げ: いらない境目の線を消す、たくさんの部品をまとめてつなぐ、大きさを合わせる

removeSplitter は、線を消した新しい形を返すが、そのとき、もとの形の面も書き換えて壊すことがある（OpenCASCADE 8.0.2 で確認）。
必ず写しに対して行い、もとの形をそのあとも使えるようにする。
"""

import time

import FreeCAD

_rough = []                                          # 線を消す前の形: [(消したあと, 消す前), ...]。消した形では次の計算が失敗するときに使う


def sound(shape):
    """崩れも抜けもない立体か"""
    return shape is not None and not shape.isNull() and bool(shape.Solids) and shape.isValid() and all(s.isClosed() for s in shape.Solids)


def tidy(shape):
    """境目の線を消した形。消す線がないときや、消すと面が崩れるときは、もとの形を返す"""
    try:
        clean = shape.copy().removeSplitter()
        if clean is None or clean.isNull() or len(clean.Solids) < len(shape.Solids) or abs(clean.Volume - shape.Volume) > 1e-3 * abs(shape.Volume):
            return shape
        if len(clean.Faces) == len(shape.Faces) and len(clean.Edges) == len(shape.Edges) or not clean.isValid() and shape.isValid():
            return shape
        _rough.append((clean, shape))
        del _rough[:-30]
        return clean
    except Exception:
        return shape


def rough(shape):
    """tidy で線を消す前の形。覚えていなければ None"""
    return next((raw for clean, raw in reversed(_rough) if clean.isSame(shape)), None)


def weld(body, parts, tell=None, seconds=90.0, first=None):
    """1つの立体に、たくさんの部品をつなぐ。(できた形, つなげなかった部品の数) を返す

    まとめてつなぎ、崩れたら半分ずつに分けて、崩れのもとになる部品を見つける。その部品は少し回してみて、だめなら付けない
    first = はじめにまとめてつなぐときの、許す誤差（mm）。曲面が多いときは 0.01 にすると、1回でうまくいくことが多い
    """
    begin, state, lost = time.monotonic(), [body], []

    def _try(group, *more):
        try:
            made = state[0].multiFuse(group, *more)
            if sound(made) and len(made.Solids) == 1 and made.Volume >= state[0].Volume * 0.999:
                state[0] = made
                return True
        except Exception:
            pass
        return False

    def _add(group):
        if tell:
            tell(len(parts) - len(group), len(parts))
        if time.monotonic() - begin > seconds:
            lost.extend(group)
        elif _try(group) or _try(group, 1e-3):
            return
        elif len(group) > 1:
            _add(group[:len(group) // 2])
            _add(group[len(group) // 2:])
        else:
            for angle in (3.0, -4.0):
                turned = group[0].copy()
                turned.rotate(turned.BoundBox.Center, FreeCAD.Vector(1, 2, 3), angle)
                if _try([turned]):
                    return
            lost.extend(group)
    if parts and not (first and _try(list(parts), first)):
        _add(list(parts))
    return tidy(state[0]), len(lost)


def limits(shape):
    """形の範囲。BoundBox は曲面で大きめに出るので、細かい三角形の点から測る"""
    points = shape.tessellate(0.05)[0]
    return [(min(p[i] for p in points), max(p[i] for p in points)) for i in range(3)]


def settle(shape, k):
    """k 倍にして、X・Y の中央を原点に、底を Z = 0 に置く。面の種類は変えない"""
    made = shape.copy()
    if abs(k - 1.0) > 1e-6:
        made.scale(k)
    (x0, x1), (y0, y1), (z0, _z1) = limits(made)
    made.translate(FreeCAD.Vector(-(x0 + x1) / 2, -(y0 + y1) / 2, -z0))
    return made

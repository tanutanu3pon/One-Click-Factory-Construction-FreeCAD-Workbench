# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/TerrainModel.py
"""高さの表から、地形の立体（三角形の集まり）を作る。FreeCADがなくても動く"""
import numpy as np

SEA = (0.27, 0.55, 0.78)
SIDE = (0.52, 0.45, 0.38)
RAMP = ((0.00, (0.36, 0.58, 0.32)), (0.30, (0.62, 0.70, 0.38)), (0.55, (0.72, 0.60, 0.40)),
        (0.80, (0.50, 0.38, 0.30)), (1.00, (0.96, 0.96, 0.97)))


def grid(cells, circle=False):
    """-1～1 の (cells+1)×(cells+1) の点。circle なら、四角います目を円に押し広げる"""
    line = np.linspace(-1.0, 1.0, cells + 1)
    u, v = np.meshgrid(line, line)
    if not circle:
        return u, v
    wide = np.abs(u) > np.abs(v)
    radius = np.where(wide, u, v)
    with np.errstate(invalid="ignore", divide="ignore"):
        angle = np.where(wide, np.pi / 4 * v / u, np.pi / 2 - np.pi / 4 * u / v)
    angle = np.where(radius == 0.0, 0.0, angle)
    return radius * np.cos(angle), radius * np.sin(angle)


def surface(rows, cols):
    """ます目の点の番号から、上向きの三角形を作る。向きを交互にして、斜めの筋を目立たなくする"""
    i = np.arange(rows * cols).reshape(rows, cols)
    a, b, c, d = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()
    odd = (np.add.outer(np.arange(rows - 1), np.arange(cols - 1)) % 2 == 1).ravel()
    first = np.where(odd[:, None], np.stack([a, b, d], 1), np.stack([a, b, c], 1))
    second = np.where(odd[:, None], np.stack([b, c, d], 1), np.stack([a, c, d], 1))
    return np.stack([first, second], 1).reshape(-1, 3)


def solid(x, y, z, floor=0.0):
    """上の面・まわりの壁・底で閉じた立体。(点, 三角形, 上の面の三角形の数)"""
    rows, cols = z.shape
    top = np.stack([x.ravel(), y.ravel(), z.ravel()], 1)
    face = surface(rows, cols)
    i = np.arange(rows * cols).reshape(rows, cols)
    rim = np.concatenate([i[0, :-1], i[:-1, -1], i[-1, :0:-1], i[:0:-1, 0]])         # 上から見て左回り
    n, start = len(rim), len(top)
    low = top[rim].copy()
    low[:, 2] = floor
    center = np.array([[low[:, 0].mean(), low[:, 1].mean(), floor]])
    now, after = np.arange(n), (np.arange(n) + 1) % n
    walls = np.concatenate([np.stack([rim, start + now, start + after], 1),
                            np.stack([rim, start + after, rim[after]], 1)])
    base = np.stack([np.full(n, start + n), start + after, start + now], 1)
    return np.concatenate([top, low, center]), np.concatenate([face, walls, base]), len(face)


def paint(height, sea, triangles, count):
    """三角形ごとの色。低い所は緑、高い所ほど茶色と白、海は青"""
    height, sea = height.ravel(), sea.ravel()
    land = height[~sea] if (~sea).any() else np.zeros(1)
    low, high = float(land.min()), float(land.max())
    face = triangles[:count]
    level = np.clip((height[face].mean(1) - low) / max(high - low, 1e-9), 0.0, 1.0)
    if high - low < 30.0:                       # 平らな土地では、わずかな差を山のように塗らない
        level *= max(high - low, 0.0) / 30.0
    if high < 1000.0:                           # 低い山の頂上は白くしない
        level *= 0.80
    stops = [s for s, _ in RAMP]
    colors = np.stack([np.interp(level, stops, [c[k] for _, c in RAMP]) for k in range(3)], 1)
    colors[sea[face].all(1)] = SEA
    return np.concatenate([colors, np.tile(SIDE, (len(triangles) - count, 1))])


# ---------------------------------------------------------------- なめらかな1枚の面（ソリッド用）
def _spline(n):
    """0～n-1 の n 個の点を通る3次スプラインの、節と、点ごとの重みの表"""
    full = np.concatenate([[0.0] * 4, np.arange(2.0, n - 2.0), [n - 1.0] * 4])
    x = np.arange(float(n))
    b = np.zeros((n, n + 3))
    span = np.clip(np.searchsorted(full, x, side="right") - 1, 3, n - 1)
    b[np.arange(n), span] = 1.0
    for k in range(1, 4):
        new = np.zeros_like(b)
        for i in range(n + 3 - k):
            left, right = full[i + k] - full[i], full[i + k + 1] - full[i + 1]
            if left > 0:
                new[:, i] += (x - full[i]) / left * b[:, i]
            if right > 0:
                new[:, i] += (full[i + k + 1] - x) / right * b[:, i + 1]
        b = new
    return full, b[:, :n]


def _around(a, reach, choose):
    """まわり reach ますの中の、最大（または最小）"""
    out = a
    for axis in (0, 1):
        wide = np.pad(out, [(reach, reach) if k == axis else (0, 0) for k in (0, 1)], mode="edge")
        n = a.shape[axis]
        out = choose.reduce([np.take(wide, np.arange(i, i + n), axis=axis) for i in range(2 * reach + 1)])
    return out


def smooth(z, sea, floor):
    """正方形の表 z（行が y、列が x）を通る面の制御点。

    (位置 -1～1, 高さの制御点, 節, 節の重なり) を返す。海岸の段差では、面が波打たないように押さえる
    """
    n = len(z)
    full, table = _spline(n)
    poles = np.linalg.solve(table, np.linalg.solve(table, z).T).T
    place = (full[1:n + 1] + full[2:n + 2] + full[3:n + 3]) / 3.0
    if sea.any() and not sea.all():
        near = np.rint(place).astype(int)
        coast = _around(sea.astype(float), 2, np.maximum)[np.ix_(near, near)] > 0
        low = _around(z, 1, np.minimum)[np.ix_(near, near)]
        high = _around(z, 1, np.maximum)[np.ix_(near, near)]
        poles = np.where(coast, np.clip(poles, low, high), poles)
    knots = np.concatenate([[0.0], np.arange(2.0, n - 2.0), [n - 1.0]])
    mults = [4] + [1] * (len(knots) - 2) + [4]
    return place / (n - 1) * 2.0 - 1.0, np.maximum(poles, floor), knots, mults

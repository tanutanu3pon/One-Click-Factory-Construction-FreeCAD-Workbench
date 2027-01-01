# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/OpenCut.py
"""地形の面に合わせて、地面から掘る溝（開削）の土の量を計算する（FreeCAD がなくても動く）。長さは m

断面は線に直角に立てる。u は進む方向の左が +。溝の底は平らで、両わきは 1:n の斜面が地面に出るまで続く。
"""
import math

import numpy as np

GRID = 0.25                                      # 地面の高さを読む間隔
SIDE = 320                                       # 斜面を分ける数
STEP = 2.0                                       # 断面の間隔
MOST = 500                                       # 断面の数のめやす
REACH = (30.0, 60.0, 120.0, 240.0)               # 横に調べる幅


class Surface:
    """地形（三角形の集まり）。tris = (n, 3, 3) の配列"""
    def __init__(self, tris):
        t = np.asarray(tris, dtype=float).reshape(-1, 3, 3)
        flat = np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 1, 1] - t[:, 0, 1]) * (t[:, 2, 0] - t[:, 0, 0]))
        self.tris = t[flat > 1e-9]                  # 垂直な面は使わない
        self.low, self.high = (self.tris[:, :, :2].min(axis=1), self.tris[:, :, :2].max(axis=1)) if len(self.tris) else (np.zeros((0, 2)), np.zeros((0, 2)))
        self._kept = {}

    def profile(self, x, y, normal, reach):
        """(x, y) + normal * u の線の高さ。u は -reach から reach まで GRID おき。地形のない所は nan"""
        count = int(round(2 * reach / GRID)) + 1
        best = np.full(count, -np.inf)
        size = math.hypot(*normal)
        nx, ny = normal[0] / size, normal[1] / size
        ex, ey = abs(nx) * reach * size + 0.001, abs(ny) * reach * size + 0.001
        pick = (self.low[:, 0] <= x + ex) & (self.high[:, 0] >= x - ex) & (self.low[:, 1] <= y + ey) & (self.high[:, 1] >= y - ey)
        t = self.tris[pick]
        if len(t):
            dx, dy = t[:, :, 0] - x, t[:, :, 1] - y
            away, side = dx * ny - dy * nx, (dx * nx + dy * ny) / size      # 断面からの離れ、u
            away = np.where(np.abs(away) < 1e-7, 1e-7, away)
            up = away > 0
            cross = up.any(axis=1) & ~up.all(axis=1)
            away, side, up, z = away[cross], side[cross], up[cross], t[cross][:, :, 2]
            one = np.argmax(up == (up.sum(axis=1) == 1)[:, None], axis=1)   # 1つだけ反対側にある角
            row = np.arange(len(one))
            ends = []
            for other in ((one + 1) % 3, (one + 2) % 3):
                k = away[row, one] / (away[row, one] - away[row, other])
                ends.append((side[row, one] + (side[row, other] - side[row, one]) * k, z[row, one] + (z[row, other] - z[row, one]) * k))
            (u0, z0), (u1, z1) = ends
            turn = u0 > u1
            u0, u1, z0, z1 = np.where(turn, u1, u0), np.where(turn, u0, u1), np.where(turn, z1, z0), np.where(turn, z0, z1)
            first = np.clip(np.ceil((u0 + reach) / GRID - 1e-6), 0, count).astype(int)
            last = np.clip(np.floor((u1 + reach) / GRID + 1e-6), -1, count - 1).astype(int)
            many = np.maximum(last - first + 1, 0)
            at = np.repeat(np.arange(len(many)), many)
            if len(at):
                index = first[at] + np.arange(len(at)) - np.repeat(np.cumsum(many) - many, many)
                k = np.clip((index * GRID - reach - u0[at]) / np.maximum(u1 - u0, 1e-12)[at], 0, 1)
                np.maximum.at(best, index, z0[at] + (z1 - z0)[at] * k)
        return np.where(np.isfinite(best), best, np.nan)

    def profiles(self, places, reach):
        """断面ごとの高さの表。同じ場所は読み直さない"""
        key = (reach, places.tobytes())
        if key not in self._kept:
            if len(self._kept) > 12:
                self._kept.clear()
            self._kept[key] = np.array([self.profile(p[0], p[1], (p[2], p[3]), reach) for p in places])
        return self._kept[key]


def stations(nodes):
    """(始まりからの距離, x, y, 法線 x, 法線 y, 路面の高さ) の表。nodes は RoadGeometry.Route の断面（mm）"""
    far = nodes[-1][2] / 1000
    step = max(STEP, far / MOST)
    out = []
    for a, b in zip(nodes, nodes[1:]):
        many = max(1, int(math.ceil((b[2] - a[2]) / 1000 / step - 1e-6)))
        for i in range(many):
            out.append(_between(a, b, i / many))
    out.append(_between(nodes[-2], nodes[-1], 1.0))
    return np.array(out)


def _between(a, b, t):
    p = [a[0][i] + (b[0][i] - a[0][i]) * t for i in range(3)]
    return ((a[2] + (b[2] - a[2]) * t) / 1000, p[0] / 1000, p[1] / 1000, a[1][0] + (b[1][0] - a[1][0]) * t, a[1][1] + (b[1][1] - a[1][1]) * t, p[2] / 1000)


def _sum(height, u, places):
    """断面ごとの高さの表から、区間ごとの体積。曲がった所は、外側ほど長く数える"""
    if len(u) < 2:
        return np.zeros(len(places) - 1)
    px, py = places[:, 1, None] + places[:, 3, None] * u, places[:, 2, None] + places[:, 4, None] * u
    long = np.hypot(np.diff(px, axis=0), np.diff(py, axis=0))
    slab = (height[1:] + height[:-1]) / 2 * long
    return ((slab[:, 1:] + slab[:, :-1]) / 2 * np.diff(u)).sum(axis=1)


def _area(height, u):
    return ((height[:, 1:] + height[:, :-1]) / 2 * np.diff(u)).sum(axis=1) if len(u) > 1 else np.zeros(len(height))


class Cut:
    """1本の溝。right・left は底の端の u、floor は底の高さ、box = (右, 左, 上の高さ) は箱の外まわり（高さは路面から）"""
    def __init__(self, nodes, surface, right, left, floor, slope, box, cover, lean=0.0):
        self.places = p = stations(nodes)
        self.right, self.left, self.floor, self.slope = right, left, floor, slope
        self.level = p[:, 5]
        half = max(abs(right), abs(left), abs(box[0]), abs(box[1]))
        spare = box[2] + cover                          # 地形のない所の、地面の高さ
        for reach in REACH:
            if reach < half + 5 and reach != REACH[-1]:
                continue
            raw = surface.profiles(p[:, [1, 2, 3, 4]], reach) - self.level[:, None]
            grid = np.arange(raw.shape[1]) * GRID - reach
            self.reach, self.grid = reach, grid
            self._lay(raw, grid, spare)
            self._dig()
            if not self.open.any():
                break
        u = np.linspace(box[0], box[1], max(3, int((box[1] - box[0]) / GRID) + 2))
        ground = self._at(u)
        hide = np.clip(np.minimum(ground, box[2]) - floor, 0, None)
        extra = 2 * lean * lean * (ground.max(axis=1) > floor + lean)
        flat = np.hypot(np.diff(p[:, 1]), np.diff(p[:, 2]))
        self.steps = self._volume()
        filled = np.maximum(self.steps - _sum(hide, u, p) - (extra[1:] + extra[:-1]) / 2 * flat, 0)
        self.dig, self.backfill = float(self.steps.sum()), float(filled.sum())
        self.total = np.concatenate([[0.0], np.cumsum(self.steps)])
        self.area = _area(self.mid, self.u_mid) + sum(np.abs(_area(h, d)) for h, d in self.sides)
        self.cover = ground.min(axis=1) - box[2]        # 箱の上の土の、いちばん薄い所
        self.thick = ground.max(axis=1) - box[2]
        self.center = self._at(np.array([0.0]))[:, 0]
        self.deep = np.maximum(ground.max(axis=1), self.mid.max(axis=1) + floor) - floor
        share = np.concatenate([[0.0], np.diff(p[:, 0])]) / 2 + np.concatenate([np.diff(p[:, 0]), [0.0]]) / 2
        self.lost = float(share[self.none].sum())       # 地形がない長さ
        self.short = float(share[self.edge & ~self.none].sum())      # 横が、地形の外に出た長さ
        self.bare = float(share[self.cover < -0.005].sum())          # 箱が地面から出る長さ
        self.endless = float(share[self.open].sum())    # 斜面が地面に届かない長さ

    def _lay(self, raw, grid, spare):
        """地形のない所を埋める。横だけない所は、端の高さのまま水平に延ばす"""
        inside = (grid >= self.right - 1e-9) & (grid <= self.left + 1e-9)
        known = np.isfinite(raw)
        self.none = ~known[:, inside].any(axis=1)
        out = raw.copy()
        for i in np.nonzero(~known.all(axis=1))[0]:
            out[i] = spare if self.none[i] else np.interp(grid, grid[known[i]], raw[i][known[i]])
        self.known, self.ground = known, out

    def _at(self, u):
        """u の所の地面の高さ（路面から）"""
        k = np.clip((u + self.reach) / GRID, 0, len(self.grid) - 1)
        i = np.minimum(k.astype(int), len(self.grid) - 2)
        return self.ground[:, i] + (self.ground[:, i + 1] - self.ground[:, i]) * (k - i)

    def _dig(self):
        self.u_mid = np.linspace(self.right, self.left, max(3, int((self.left - self.right) / GRID) + 2))
        self.mid = np.clip(self._at(self.u_mid) - self.floor, 0, None)
        rows = len(self.ground)
        self.open, self.sides, self.out = np.zeros(rows, bool), [], [np.full(rows, self.left), np.full(rows, self.right)]
        for side, edge in ((0, self.left), (1, self.right)):
            sign = 1 if side == 0 else -1
            most = self.reach - abs(edge)
            if self.slope > 0:
                wide = min(most, max(0.1, self.slope * (float(self.ground.max()) - self.floor) * 1.01))
                d = np.linspace(0, wide, SIDE)
                h = self._at(edge + sign * d) - self.floor - d / self.slope
                on = np.cumprod(h > 0, axis=1).astype(bool)      # 最初に地面へ出る所まで
                self.open |= on[:, -1]
                last = np.maximum(on.sum(axis=1) - 1, 0)
                nxt = np.minimum(last + 1, SIDE - 1)
                row = np.arange(rows)
                a, b = h[row, last], h[row, nxt]
                more = np.where(on[:, 0] & (nxt > last), a / np.maximum(a - b, 1e-12), 0) * (d[1] - d[0])
                self.out[side] = edge + sign * (d[last] + np.clip(more, 0, d[1] - d[0]))
                self.sides.append((np.where(on, h, 0), edge + sign * d))
        k = [np.clip(np.round((u + self.reach) / GRID).astype(int), 0, len(self.grid) - 1) for u in self.out]
        row = np.arange(rows)
        self.edge = ~(self.known[row, k[0]] & self.known[row, k[1]])

    def _volume(self):
        out = _sum(self.mid, self.u_mid, self.places)
        for h, u in self.sides:
            out = out + np.abs(_sum(h, u, self.places))
        return out

    def read(self, table, far):
        """始まりから far（mm）の所の値"""
        return float(np.interp(far / 1000, self.places[:, 0], table))

    # -------- 形
    def outline(self, i, tops=12):
        """i 番目の断面: (上の点の並び, 下の点の並び)。どちらも右から左へ、(u, 路面からの高さ)"""
        thin = 0.02                                     # 地面が底より低い所も、つぶれない薄さにする
        right, left = min(self.out[1][i], self.right - thin * self.slope), max(self.out[0][i], self.left + thin * self.slope)
        u = np.linspace(right, left, tops)
        g = np.interp(u, self.grid, self.ground[i])
        under = [(right, 0.0), (self.right, self.floor), (self.left, self.floor), (left, 0.0)]
        if self.slope > 0:
            under[0], under[3] = ((w, self.floor + abs(w - e) / self.slope) for w, e in ((right, self.right), (left, self.left)))
            line = np.interp(u, [q[0] for q in under], [q[1] for q in under])
        else:
            under[0], under[3] = under[1], under[2]
            line = np.full(tops, self.floor)
        return [(float(a), float(max(b, c + thin))) for a, b, c in zip(u, g, line)], [(float(a), float(b)) for a, b in under]

    def body(self, most=80, tops=12):
        """掘る範囲の立体の、点と三角形（m）"""
        rows = sorted({int(round(k)) for k in np.linspace(0, len(self.places) - 1, min(most, len(self.places)))})
        verts, faces, size = [], [], 0
        for i in rows:
            up, down = self.outline(i, tops)
            if self.slope <= 0:
                down = down[1:3]
            _s, x, y, nx, ny, z = self.places[i]
            verts += [(x + nx * u, y + ny * u, z + h) for u, h in down + up[::-1]]
            size = len(down) + len(up)
        low = size - tops
        for n in range(len(rows) - 1):
            a, b = n * size, (n + 1) * size
            for j in range(size):
                k = (j + 1) % size
                faces += [(a + j, b + k, b + j), (a + j, a + k, b + k)]
        cap, i, j = [], 0, 0                            # 端のふた: 下の列と上の列を、交互に三角形でつなぐ
        rise = [size - 1 - q for q in range(tops)]      # 上の列を右から
        up, down = self.outline(rows[0], tops)
        down = down if self.slope > 0 else down[1:3]
        while i < low - 1 or j < tops - 1:
            tip = self.slope > 0 and i == low - 2       # 斜面の先は、上の列の端とだけつなぐ（つぶれた三角形を作らない）
            if j == tops - 1 or (self.slope > 0 and i == 0) or (i < low - 1 and not tip and down[i + 1][0] <= up[j + 1][0]):
                cap.append((i, i + 1, rise[j]))
                i += 1
            else:
                cap.append((i, rise[j + 1], rise[j]))
                j += 1
        end = (len(rows) - 1) * size
        faces += [(a, c, b) for a, b, c in cap] + [(end + a, end + b, end + c) for a, b, c in cap]
        return verts, faces

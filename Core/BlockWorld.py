# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/BlockWorld.py
"""三角形の集まりをブロックに置き換え、マインクラフトの命令にする（FreeCAD を使わない計算だけ）

座標は FreeCAD と同じ x 右・y 奥・z 上。grid[x, y, z] に、0 = 空、1〜 = PALETTE の番号 + 1 が入る。
"""
import io
import json
import re
import uuid
import zipfile

import numpy as np

MAX_BLOCKS = 256            # 一辺の上限
FILL_LIMIT = 32768          # fill 1回で置ける数
JAVA_LIMIT = 60000          # 1回の function で動く命令の数（Java版は 65,536 まで）
BEDROCK_LIMIT = 9500        # 同じく統合版（10,000 まで）

_NAMES = ("white", "light_gray", "gray", "black", "brown", "red", "orange", "yellow", "lime", "green", "cyan",
          "light_blue", "blue", "purple", "magenta", "pink")
_JA = ("白", "薄灰色", "灰色", "黒", "茶色", "赤", "オレンジ", "黄色", "黄緑", "緑", "青緑", "空色", "青", "紫", "赤紫", "ピンク")
_RGB = ((207, 213, 214), (125, 125, 115), (55, 58, 62), (8, 10, 15), (96, 60, 32), (142, 33, 33), (224, 97, 1),
        (241, 175, 21), (94, 169, 25), (73, 91, 36), (21, 119, 136), (36, 137, 199), (45, 47, 143), (100, 32, 156),
        (169, 48, 159), (214, 101, 143))


class Block:
    def __init__(self, ident, ja, en, rgb):
        self.id, self.ja, self.en, self.rgb = ident, ja, en, rgb


PALETTE = [Block(f"{n}_concrete", f"{j}のコンクリート", f"{n.replace('_', ' ').title()} Concrete", c)
           for n, j, c in zip(_NAMES, _JA, _RGB)]
PALETTE += [Block(f"{n}_stained_glass", f"{j}の色付きガラス", f"{n.replace('_', ' ').title()} Stained Glass",
                  tuple(int(v * 0.6 + 100) for v in c)) for n, j, c in zip(_NAMES, _JA, _RGB)]
SINGLE = [
    Block("stone", "石", "Stone", (126, 126, 126)),
    Block("oak_planks", "オークの板材", "Oak Planks", (162, 131, 79)),
    Block("quartz_block", "クォーツブロック", "Block of Quartz", (236, 230, 223)),
    Block("gold_block", "金ブロック", "Block of Gold", (246, 208, 62)),
    Block("iron_block", "鉄ブロック", "Block of Iron", (220, 220, 220)),
    Block("diamond_block", "ダイヤモンドブロック", "Block of Diamond", (98, 237, 228)),
    Block("glass", "ガラス", "Glass", (190, 220, 225)),
]
PALETTE += SINGLE
_CLAY = ((209, 178, 161), (135, 106, 97), (57, 42, 35), (37, 22, 16), (77, 51, 35), (143, 61, 46), (161, 83, 37),
         (186, 133, 35), (103, 117, 52), (76, 83, 42), (86, 91, 91), (113, 108, 137), (74, 59, 91), (118, 70, 86),
         (149, 88, 108), (161, 78, 78))
# 土や木のような、落ち着いた色はテラコッタのほうが近い
PALETTE += [Block(f"{n}_terracotta", f"{j}のテラコッタ", f"{n.replace('_', ' ').title()} Terracotta", c)
            for n, j, c in zip(_NAMES, _JA, _CLAY)]
_SOFT = [                       # 淡い色（コンクリートとテラコッタにはない）
    Block("cherry_planks", "サクラの板材", "Cherry Planks", (226, 179, 173)),
    Block("birch_planks", "シラカバの板材", "Birch Planks", (192, 175, 121)),
    Block("sandstone", "砂岩", "Sandstone", (216, 203, 156)),
    Block("purpur_block", "プルプァブロック", "Purpur Block", (170, 126, 170)),
    Block("amethyst_block", "アメジストブロック", "Block of Amethyst", (134, 98, 191)),
    Block("pink_wool", "ピンクの羊毛", "Pink Wool", (238, 141, 172)),
]
PALETTE += _SOFT


# ---------------------------------------------------------------- 色
def _lab(rgb):
    c = np.asarray(rgb, dtype=float)
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]])
    f = np.cbrt(xyz / np.array([0.9505, 1.0, 1.089]) + 1e-9)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


_MATCH = np.array([i for i, b in enumerate(PALETTE)     # 色合わせに使うブロックの番号。先頭の16個はコンクリート
                   if b.id.endswith(("_concrete", "_terracotta")) or b in _SOFT or b.id == "quartz_block"])
_LAB = _lab(np.array([PALETTE[i].rgb for i in _MATCH]) / 255.0)


def nearest_blocks(colors, alpha=1.0):
    """いちばん近い色のブロックの番号（色ごと）。半透明の物は色付きガラスにする"""
    colors = np.asarray(colors, dtype=float).reshape(-1, 3)
    glass = alpha < 0.7
    seen, back = np.unique(np.round(colors * 255), axis=0, return_inverse=True)
    lab, best = _lab(seen / 255.0), []
    for at in range(0, len(lab), 20000):
        far = ((lab[at:at + 20000, None] - _LAB[None, :len(_NAMES) if glass else None]) ** 2).sum(2)
        best.append(far.argmin(1))
    number = np.concatenate(best)[back.ravel()]
    return number + len(_NAMES) if glass else _MATCH[number]


def find_block(ident):
    return next(i for i, b in enumerate(PALETTE) if b.id == ident)


# ---------------------------------------------------------------- 形をブロックに置き換える
class Body:
    """1つの立体（または面の集まり）。triangles: (n, 3, 3)、blocks: 三角形ごとのブロックの番号"""

    def __init__(self, triangles, blocks, closed=True):
        self.t = np.asarray(triangles, dtype=float).reshape(-1, 3, 3)
        self.b = np.asarray(blocks, dtype=np.int64)
        cross = np.cross(self.t[:, 1] - self.t[:, 0], self.t[:, 2] - self.t[:, 0])
        double = np.linalg.norm(cross, axis=1)
        keep = double > 1e-12
        self.t, self.b, cross, double = self.t[keep], self.b[keep], cross[keep], double[keep]
        self.closed = closed
        self.areas = double / 2
        self.normals = cross / double[:, None] if len(double) else cross
        self.area = float(self.areas.sum())
        self.volume = abs(float((self.t[:, 0] * cross).sum() / 6)) if closed else 0.0


def _hits(body, axis, shape):
    """軸に平行な線（各ブロックの中心を通る）と面の交点。戻り値: 列 u, 列 v, 高さ, 三角形の番号"""
    u, v = [a for a in range(3) if a != axis]
    t = body.t
    # 線がちょうど辺や角を通るのを避けるため、目に見えないほど少しだけずらす
    pu, pv = t[:, :, u] - 0.5 - 1.7320e-4, t[:, :, v] - 0.5 - 2.2361e-4
    lo_u = np.maximum(np.ceil(pu.min(1)), 0).astype(np.int64)
    hi_u = np.minimum(np.floor(pu.max(1)), shape[u] - 1).astype(np.int64)
    lo_v = np.maximum(np.ceil(pv.min(1)), 0).astype(np.int64)
    hi_v = np.minimum(np.floor(pv.max(1)), shape[v] - 1).astype(np.int64)
    nu, nv = np.maximum(hi_u - lo_u + 1, 0), np.maximum(hi_v - lo_v + 1, 0)
    number = nu * nv
    todo = np.nonzero(number)[0]
    out = []
    total = np.cumsum(number[todo])
    start = 0
    while start < len(todo):                    # 一度に広げすぎないよう、分けて計算する
        base = total[start - 1] if start else 0
        stop = max(int(np.searchsorted(total, base + 2000000)), start + 1)
        some = todo[start:stop]
        start = stop
        n = number[some]
        tri = np.repeat(some, n)
        k = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        cu, cv = lo_u[tri] + k // nv[tri], lo_v[tri] + k % nv[tri]
        a, b = pu[tri] - cu[:, None], pv[tri] - cv[:, None]
        w0 = a[:, 1] * b[:, 2] - a[:, 2] * b[:, 1]
        w1 = a[:, 2] * b[:, 0] - a[:, 0] * b[:, 2]
        w2 = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
        s = w0 + w1 + w2
        ok = (((w0 >= 0) & (w1 >= 0) & (w2 >= 0)) | ((w0 <= 0) & (w1 <= 0) & (w2 <= 0))) & (np.abs(s) > 1e-12)
        tri, cu, cv, s = tri[ok], cu[ok], cv[ok], s[ok]
        z = t[tri][:, :, axis]
        out.append((cu, cv, (z[:, 0] * w0[ok] + z[:, 1] * w1[ok] + z[:, 2] * w2[ok]) / s, tri))
    if not out:
        empty = np.zeros(0, dtype=np.int64)
        return empty, empty, np.zeros(0), empty
    return tuple(np.concatenate(c) for c in zip(*out))


def _index(axis, cu, cv, k):
    parts = [cu, cv]
    parts.insert(axis, k)
    return tuple(parts)


def _paint(local, axis, cu, cv, k, blocks):
    ok = (k >= 0) & (k < local.shape[axis])
    local[_index(axis, cu[ok], cv[ok], k[ok])] = blocks[ok] + 1


def _scan(body, axis, local, base):
    """1方向の線で中身を詰める。戻り値: 薄くて中心にかからなかった所の (列, 列, 段, ブロック)"""
    cu, cv, z, tri = _hits(body, axis, local.shape)
    if not len(z):
        return None
    order = np.lexsort((z, cv, cu))
    cu, cv, z, tri = cu[order], cv[order], z[order], tri[order]
    facing = np.abs(body.normals[tri][:, axis]) >= 0.5
    new = np.ones(len(z), dtype=bool)
    new[1:] = (cu[1:] != cu[:-1]) | (cv[1:] != cv[:-1])
    group = np.cumsum(new) - 1
    size = np.bincount(group)
    even = body.closed & (size[group] % 2 == 0)
    place = np.arange(len(z)) - np.nonzero(new)[0][group]
    first = np.nonzero(even & (place % 2 == 0))[0]
    last = first + 1
    k0, k1 = np.ceil(z[first] - 0.5).astype(np.int64), np.ceil(z[last] - 0.5).astype(np.int64) - 1
    full = k1 >= k0
    a, b, k0, k1 = first[full], last[full], k0[full], k1[full]
    n = k1 - k0 + 1
    if len(n):
        s = np.repeat(np.arange(len(n)), n)
        k = k0[s] + np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        ok = (k >= 0) & (k < local.shape[axis])
        where = _index(axis, cu[a][s][ok], cv[a][s][ok], k[ok])
        local[where] = np.where(local[where] > 0, local[where], base + 1)
        for rows, level in ((a, k0), (b, k1)):      # 端のブロックは、面の色にする
            look = facing[rows]
            _paint(local, axis, cu[rows][look], cv[rows][look], level[look], body.b[tri[rows][look]])
    thin = ~full
    a, b = first[thin], last[thin]
    look = facing[a] | facing[b]
    a, b = a[look], b[look]
    odd = np.nonzero(~even & facing)[0]             # 閉じていない形は、面のある所だけ
    return (np.concatenate([cu[b], cu[odd]]), np.concatenate([cv[b], cv[odd]]),
            np.floor(np.concatenate([(z[a] + z[b]) / 2, z[odd] - 1e-6])).astype(np.int64),
            body.b[np.concatenate([tri[b], tri[odd]])])


def _samples(body, step=0.4):
    """面の上に点をばらまく。戻り値: (点, 三角形の番号, 1点あたりの面積)"""
    t = body.t
    if not len(t):
        return np.zeros((0, 3)), np.zeros(0, dtype=np.int64), np.zeros(0)
    # いちばん長い辺を底辺にして、底辺の方向と高さの方向で別々に分ける（細長い三角形で点を増やしすぎない）
    edge = np.stack([((t[:, (i + 1) % 3] - t[:, i]) ** 2).sum(1) for i in range(3)], 1)
    turn = (edge.argmax(1)[:, None] + np.arange(3)) % 3
    t = np.take_along_axis(t, turn[:, :, None], axis=1)
    longest = np.sqrt(edge.max(1))

    def _parts(length):                         # 1, 2, 3, 4, 6, 8, 12 … と切りのよい数にそろえ、まとめて計算する
        ladder = np.unique([int(v * 2 ** p) for p in range(0, 14) for v in (1, 1.5)])
        return ladder[np.minimum(np.searchsorted(ladder, np.ceil(length / step)), len(ladder) - 1)]

    n, m = _parts(longest), _parts(2 * body.areas / longest)
    points, tris, areas = [], [], []
    kinds, which = np.unique(n * 100000 + m, return_inverse=True)
    for number, kind in enumerate(kinds.tolist()):
        some = np.nonzero(which.ravel() == number)[0]
        n1, m1 = kind // 100000, kind % 100000
        r, q = np.meshgrid((np.arange(m1) + 0.5) / m1, (np.arange(n1) + 0.5) / n1, indexing="ij")
        r, q = r.ravel(), q.ravel()
        w = np.stack([(1 - r) * (1 - q), (1 - r) * q, r], 1)
        points.append(np.einsum("pk,tkc->tpc", w, t[some]).reshape(-1, 3))
        tris.append(np.repeat(some, len(w)))
        areas.append((body.areas[some][:, None] * ((1 - r) / (1 - r).sum())[None]).ravel())
    return np.concatenate(points), np.concatenate(tris), np.concatenate(areas)


def _near_filled(solid):
    """となり（斜めも含む）まで広げた範囲"""
    out = solid.copy()
    for axis in range(3):
        wide = out.copy()
        a, b = [slice(None)] * 3, [slice(None)] * 3
        a[axis], b[axis] = slice(1, None), slice(None, -1)
        wide[tuple(a)] |= out[tuple(b)]
        wide[tuple(b)] |= out[tuple(a)]
        out = wide
    return out


def _is_sheet(body):
    """舗装や白線のような、上から貼る薄い物か"""
    if not body.closed or not body.area:
        return False
    flat = float((np.abs(body.normals[:, 2]) * body.areas).sum() / body.area)
    return flat > 0.8 and 2 * body.volume / body.area < 0.35


def _add_sheet(body, grid):
    """薄い物は、下の物の一番上のブロックを塗りかえる。下に何もなければ、1段だけ置く"""
    top = body.normals[:, 2] * np.sign((body.normals[:, 2] * body.t[:, :, 2].mean(1) * body.areas).sum() or 1) > 0.3
    area = float(body.areas[top].sum())
    thick = body.volume / max(area, 1e-12)
    side = max(body.area - 2 * area, 1e-12)
    width = 2 * area * thick / side                 # 帯の幅の見当
    if width >= 1.0:
        cu, cv, z, tri = _hits(body, 2, grid.shape)
        up = np.abs(body.normals[tri][:, 2]) > 0.3
        cu, cv, z, b = cu[up], cv[up], z[up], body.b[tri[up]]
        order = np.argsort(z, kind="stable")
        cu, cv, z, b = cu[order], cv[order], z[order], b[order]
    else:
        points, tri, each = _samples(body, 0.2)
        ok = top[tri]
        points, tri, each = points[ok], tri[ok], each[ok]
        c = np.floor(points[:, :2]).astype(np.int64)
        ok = ((c >= 0) & (c < np.array(grid.shape[:2]))).all(1)
        c, z, tri, each = c[ok], points[ok, 2], tri[ok], each[ok]
        covered = np.zeros(grid.shape[:2])
        np.add.at(covered, (c[:, 0], c[:, 1]), each)
        ok = covered[c[:, 0], c[:, 1]] >= 0.3 * min(width, 1.0)     # かすっただけの所は塗らない
        cu, cv, z, b = c[ok, 0], c[ok, 1], z[ok], body.b[tri[ok]]
    if not len(cu):
        return
    k = np.clip(np.floor(z - max(thick, 1e-6) / 2).astype(np.int64), 0, grid.shape[2] - 1)
    before = grid.copy()
    below = np.maximum(k - 1, 0)
    level = np.where(before[cu, cv, k] > 0, k, np.where(before[cu, cv, below] > 0, below, k))
    grid[cu, cv, level] = b + 1


def _recolor(body, local, fine=3):
    """重なった面（服の下の肌など）があるとき、外から見える面の色にそろえる。6方向から見て多数決にする"""
    big = Body(body.t * fine, body.b, False)
    shape = tuple(n * fine for n in local.shape)
    cells, blocks = [], []
    for axis in range(3):
        cu, cv, z, tri = _hits(big, axis, shape)
        order = np.lexsort((z, cv, cu))
        cu, cv, z, tri = cu[order], cv[order], z[order], tri[order]
        if not len(z):
            continue
        change = (cu[1:] != cu[:-1]) | (cv[1:] != cv[:-1])
        for ends in (np.append(True, change), np.append(change, True)):
            k = np.clip(np.floor(z[ends] / fine).astype(np.int64), 0, local.shape[axis] - 1)
            cells.append(np.ravel_multi_index(_index(axis, cu[ends] // fine, cv[ends] // fine, k), local.shape))
            blocks.append(body.b[tri[ends]])
    if not cells:
        return
    votes, n = np.unique(np.concatenate(cells) * 256 + np.concatenate(blocks), return_counts=True)
    order = np.lexsort((n, votes // 256))
    votes = votes[order]
    last = np.append(votes[1:] // 256 != votes[:-1] // 256, True)
    where, block = votes[last] // 256, votes[last] % 256
    flat = local.reshape(-1)
    ok = flat[where] > 0
    flat[where[ok]] = block[ok] + 1


def voxelize(bodies, cell, limit=MAX_BLOCKS, trim=True):
    """bodies をブロックにする。cell は 1 ブロックの大きさ（mm）、limit は一辺の上限。
    trim なら、上下の空の段を切り落とす"""
    bodies = [b for b in bodies if len(b.t)]
    loose = [b for b in bodies if not b.closed]
    if len(loose) > 1:                              # 面だけの物は、重なり方を見るために1つにまとめる
        bodies = [b for b in bodies if b.closed] + [
            Body(np.concatenate([b.t for b in loose]), np.concatenate([b.b for b in loose]), False)]
    if not bodies:
        raise ValueError("no triangles")
    low = np.min([b.t.min((0, 1)) for b in bodies], axis=0)
    high = np.max([b.t.max((0, 1)) for b in bodies], axis=0)
    size = (high - low) / cell
    shape = tuple(int(v) for v in np.maximum(np.ceil(size - 1e-4), 1))
    if max(shape) > limit:
        raise ValueError(f"too large: {shape}")
    gap = (np.array(shape) - size) / 2              # 左右の端数は両側に分ける。底はぴったり地面に付ける
    gap[2] = 0
    scaled = [Body((b.t - low) / cell + gap, b.b, b.closed) for b in bodies]
    grid = np.zeros(shape, dtype=np.uint8)

    solids = sorted((b for b in scaled if not _is_sheet(b)), key=lambda b: -b.area)
    sheets = sorted((b for b in scaled if _is_sheet(b)), key=lambda b: b.t[:, :, 2].mean())
    for body in solids:
        if not len(body.t):
            continue
        base = int(np.bincount(body.b, weights=body.areas).argmax())
        local = np.zeros(shape, dtype=np.uint8)
        thin = [(axis, _scan(body, axis, local, base)) for axis in (0, 1, 2)]
        for axis, found in thin:
            if found is None:
                continue
            cu, cv, k, blocks = found
            k = np.where(k == shape[axis], k - 1, k)
            ok = (k >= 0) & (k < shape[axis])
            cu, cv, k, blocks = cu[ok], cv[ok], k[ok], blocks[ok]
            empty = local[_index(axis, cu, cv, k)] == 0
            _paint(local, axis, cu[empty], cv[empty], k[empty], blocks[empty])
        # 細い棒など、どの線にも当たらなかった所を補う
        points, tri, _ = _samples(body)
        c = np.clip(np.floor(points).astype(np.int64), 0, np.array(shape) - 1)
        lost = ~_near_filled(local > 0)[c[:, 0], c[:, 1], c[:, 2]]
        local[c[lost, 0], c[lost, 1], c[lost, 2]] = body.b[tri[lost]] + 1
        if not body.closed:
            _recolor(body, local)
        grid = np.where(local > 0, local, grid)
    for body in sheets:
        _add_sheet(body, grid)
    if not grid.any():                              # 全体が1ブロックより小さい
        grid[:] = scaled[0].b[0] + 1
    # 全部が上に浮いたときは、地面まで下ろす
    if not trim:
        return grid
    levels = np.nonzero(grid.any((0, 1)))[0]
    return grid[:, :, levels[0]:levels[-1] + 1]


def materials(grid):
    """[(ブロック, 個数), ...] 多い順"""
    n = np.bincount(grid.ravel(), minlength=len(PALETTE) + 1)[1:]
    return [(PALETTE[i], int(n[i])) for i in np.argsort(-n, kind="stable") if n[i]]


# ---------------------------------------------------------------- 見本の絵
def picture(grid, colors=None):
    """斜めから見た絵。[(色, 4つの点), ...] を奥から順に返す。点の単位はブロック。colors は番号ごとの色"""
    table = np.array([b.rgb for b in PALETTE]) if colors is None else np.asarray(colors)
    n = np.array(grid.shape)
    solid = np.zeros(n + 2, dtype=bool)
    solid[1:-1, 1:-1, 1:-1] = grid > 0
    inner = (slice(1, -1),) * 3
    faces = []
    for shade, side, corners in (
        (1.0, (slice(1, -1), slice(1, -1), slice(2, None)), ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))),
        (0.82, (slice(1, -1), slice(0, -2), slice(1, -1)), ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1))),
        (0.64, (slice(2, None), slice(1, -1), slice(1, -1)), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))),
    ):
        x, y, z = np.nonzero(solid[inner] & ~solid[side])
        colors = table[grid[x, y, z] - 1] * shade
        p = np.stack([x, y, z], 1)[:, None, :] + np.array(corners)[None]
        flat = np.stack([(p[..., 0] + p[..., 1]) * 0.866, (p[..., 0] - p[..., 1]) * 0.5 - p[..., 2]], -1)
        faces.append((x - y + z, colors.astype(int), flat))
    depth = np.concatenate([f[0] for f in faces])
    colors = np.concatenate([f[1] for f in faces])
    flat = np.concatenate([f[2] for f in faces])
    order = np.argsort(depth, kind="stable")
    return colors[order], flat[order]


# ---------------------------------------------------------------- 命令にする
def boxes(grid):
    """同じブロックが並ぶ所を、できるだけ大きな箱にまとめる。[(番号, (x0,y0,z0), (x1,y1,z1)), ...]"""
    g = grid.astype(np.int64)
    solid = np.pad(g > 0, 1)
    c = solid[1:-1, 1:-1, 1:-1]
    hidden = (c & solid[2:, 1:-1, 1:-1] & solid[:-2, 1:-1, 1:-1] & solid[1:-1, 2:, 1:-1] & solid[1:-1, :-2, 1:-1]
              & solid[1:-1, 1:-1, 2:] & solid[1:-1, 1:-1, :-2])
    if hidden.any() and not any("glass" in PALETTE[i - 1].id for i in np.unique(g[g > 0])):
        g[hidden] = np.bincount(g[g > 0]).argmax()      # 外から見えない所は、1種類にそろえる
    line = np.pad(g, ((1, 1), (0, 0), (0, 0)))
    change = np.diff(line, axis=0) != 0
    runs = []
    for z in range(g.shape[2]):
        rows = {}
        for y in range(g.shape[1]):
            edge = np.nonzero(change[:, y, z])[0]
            now = {}
            for a, b in zip(edge[:-1].tolist(), edge[1:].tolist()):
                kind = int(g[a, y, z])
                if kind:
                    now[(kind, a, b - 1)] = rows.pop((kind, a, b - 1), y)
            runs += [(k, a, b, y0, y - 1, z) for (k, a, b), y0 in rows.items()]
            rows = now
        runs += [(k, a, b, y0, g.shape[1] - 1, z) for (k, a, b), y0 in rows.items()]
    layers, out = {}, []
    for k, a, b, y0, y1, z in runs:
        key = (k, a, b, y0, y1)
        z0, z1 = layers.get(key, (z, z - 1))
        if z1 != z - 1:
            out.append((key, z0, z1))
            z0 = z
        layers[key] = (z0, z)
    out += [(key, z0, z1) for key, (z0, z1) in layers.items()]
    result = []
    for (k, a, b, y0, y1), z0, z1 in out:
        step = max(FILL_LIMIT // ((b - a + 1) * (y1 - y0 + 1)), 1)
        if (b - a + 1) * (y1 - y0 + 1) > FILL_LIMIT:    # 1段だけで上限を超える広さ
            half = FILL_LIMIT // (b - a + 1)
            result += [(k, (a, y, z), (b, min(y + half - 1, y1), z))
                       for z in range(z0, z1 + 1) for y in range(y0, y1 + 1, half)]
        else:
            result += [(k, (a, y0, z), (b, y1, min(z + step - 1, z1))) for z in range(z0, z1 + 1, step)]
    result.sort(key=lambda r: (r[1][2], r[1][1], r[1][0]))      # 下から順に建てる
    return result


def commands(grid, bedrock=False):
    """(建てる命令, 消す命令)。立っている所の 3 マス北に、正面をこちらに向けて建てる"""
    wide = grid.shape[0]
    space = "" if bedrock else "minecraft:"
    build, clear = [], []
    for kind, (x0, y0, z0), (x1, y1, z1) in boxes(grid):
        # マインクラフトは x 東・y 上・z 南。FreeCAD の奥（+y）を北にすると、左右が裏返らない
        a = (x0 - wide // 2, z0, -3 - y1)
        b = (x1 - wide // 2, z1, -3 - y0)
        where = " ".join(f"~{v if v else ''}" for v in a + b)
        name = space + PALETTE[kind - 1].id
        build.append(f"fill {where} {name}")
        clear.append(f"fill {where} {space}air replace {name}")
    return build, clear[::-1]


# ---------------------------------------------------------------- ファイル
def _zip(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
    return data.getvalue()


def command_name(text):
    """命令に使える名前（半角の小文字・数字・_）"""
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40]


def java_pack(grid, name, about):
    """Java版のデータパック（zip の中身）。/function 名前:build と 名前:undo が使える"""
    build, clear = commands(grid)
    if len(build) > JAVA_LIMIT:
        raise ValueError("too many commands")
    tag = f"clickfactory_{name}"
    seek = f"execute as @e[type=minecraft:marker,tag={tag},sort=nearest,limit=1] at @s run function {name}:clear"
    functions = {
        # 建てた場所に見えない目印を置き、どこに立っていても undo で消せるようにする
        "build": build + [f'summon minecraft:marker ~ ~ ~ {{Tags:["{tag}"]}}'],
        "undo": [seek],
        "clear": clear + ["kill @s"],
    }
    files = {"pack.mcmeta": json.dumps({"pack": {
        "description": about, "pack_format": 48, "supported_formats": [15, 9999],
        "min_format": 15, "max_format": 9999}}, ensure_ascii=True, indent=2)}
    for folder in ("function", "functions"):        # 1.21 から後は function、それより前は functions
        for key, lines in functions.items():
            files[f"data/{name}/{folder}/{key}.mcfunction"] = "\n".join(lines) + "\n"
    return _zip(files)


def bedrock_pack(grid, name, title, about):
    """統合版のビヘイビアーパック。戻り値: (mcpack の中身, 打ち込む命令の一覧, 消す命令の一覧)"""
    build, clear = commands(grid, bedrock=True)
    files = {"manifest.json": json.dumps({
        "format_version": 2,
        "header": {"name": title, "description": about, "uuid": str(uuid.uuid4()), "version": [1, 0, 0],
                   "min_engine_version": [1, 21, 0]},
        "modules": [{"type": "data", "uuid": str(uuid.uuid4()), "version": [1, 0, 0]}],
    }, ensure_ascii=False, indent=2)}
    typed = []
    for key, lines in (("build", build), ("undo", clear)):
        parts = [lines[i:i + BEDROCK_LIMIT] for i in range(0, len(lines), BEDROCK_LIMIT)]
        names = [key if len(parts) == 1 else f"{key}{i}" for i in range(1, len(parts) + 1)]
        for part, own in zip(parts, names):
            files[f"functions/{name}/{own}.mcfunction"] = "\n".join(part) + "\n"
        typed.append([f"/function {name}/{own}" for own in names])
    return _zip(files), typed[0], typed[1]

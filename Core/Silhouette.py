# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Silhouette.py
"""三角形の集まりから、図面用の線（輪郭と折れ目）を作る（FreeCAD を使わない計算だけ）

画面は XY 平面で、z が大きいほど手前。曲面の輪郭は、面の向きが表から裏に変わる所を結んで求める。
"""
import math

import numpy as np

import Core.BlockWorld as BlockWorld

PIXELS = 1200           # 見えるかどうかを調べる画面の細かさ


def smooth_normals(points, triangles):
    """メッシュ用。まわりの三角形から、角ごとの面の向きを求める"""
    t = points[triangles]
    normal = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    total = np.zeros_like(points)
    for k in range(3):
        np.add.at(total, triangles[:, k], normal)
    return _unit(total)[triangles]


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-300)


def _chains(segments):
    """(端の番号, 端の番号) の並びをつないで、番号の列にする"""
    links = {}
    for number, (a, b) in enumerate(segments):
        links.setdefault(a, []).append((b, number))
        links.setdefault(b, []).append((a, number))
    used, out = [False] * len(segments), []

    def _walk(start):
        for after, number in links[start]:
            if used[number]:
                continue
            used[number] = True
            line, here = [start, after], after
            while len(links[here]) == 2:
                step = next(((b, n) for b, n in links[here] if not used[n]), None)
                if step is None:
                    break
                used[step[1]] = True
                here = step[0]
                line.append(here)
            out.append(line)

    for node in links:
        if len(links[node]) != 2:                   # 端や枝分かれから始める
            _walk(node)
    for node in links:                              # 残りは輪になっている
        _walk(node)
    return out


def simplify(points, tolerance):
    """形をほとんど変えずに、点を減らす"""
    points = np.asarray(points, dtype=float)
    keep = np.zeros(len(points), dtype=bool)
    keep[0] = keep[-1] = True
    todo = [(0, len(points) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        p, d = points[a + 1:b] - points[a], points[b] - points[a]
        size = float(d @ d)
        along = np.clip((p @ d) / size, 0, 1) if size > 1e-30 else np.zeros(len(p))
        far = np.linalg.norm(p - along[:, None] * d, axis=1)
        k = int(far.argmax())
        if far[k] > tolerance:
            keep[a + 1 + k] = True
            todo += [(a, a + 1 + k), (a + 1 + k, b)]
    return points[keep]


def draw(corners, normals, hidden=True, crease=25.0):
    """corners, normals: (三角形, 3, 3)。戻り値: (見える線, 見えない線)。線は (点, 2) の配列"""
    corners = np.asarray(corners, dtype=float)
    normals = np.asarray(normals, dtype=float)
    flat = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    good = np.linalg.norm(flat, axis=1) > 1e-14
    corners, normals, flat = corners[good], normals[good], _unit(flat[good])
    if not len(corners):
        return [], []
    low, high = corners.min((0, 1)), corners.max((0, 1))
    pixel = max(float((high - low)[:2].max()), 1e-9) / PIXELS
    size = float((high - low).max())

    # 同じ位置の点に、同じ番号を付ける
    _, first, index = np.unique(np.round((corners.reshape(-1, 3) - low) / (size * 1e-6)).astype(np.int64), axis=0,
                                return_index=True, return_inverse=True)
    points, index = corners.reshape(-1, 3)[first], index.reshape(-1, 3)
    index_ok = (index[:, 0] != index[:, 1]) & (index[:, 1] != index[:, 2]) & (index[:, 2] != index[:, 0])
    corners, normals, flat, index = corners[index_ok], normals[index_ok], flat[index_ok], index[index_ok]
    # 面の向きは、三角形の向きにそろえる
    normals = _unit(np.where((normals * flat[:, None]).sum(-1, keepdims=True) < 0, -normals, normals))

    # 滑らかにつながる所では、となり合う面の向きをそろえる（つなぎ目がちょうど輪郭になると、見落とすため）
    total = np.zeros_like(points)
    for k in range(3):
        np.add.at(total, index[:, k], normals[:, k])
    middle = _unit(total)[index]
    near = (normals * middle).sum(-1)
    worst = np.ones(len(points))
    for k in range(3):
        np.minimum.at(worst, index[:, k], near[:, k])
    normals = np.where((worst[index] > math.cos(math.radians(crease / 2.0)))[..., None], middle, normals)

    places, segments, name = {}, [], {}

    def _node(key, place):
        if key not in name:
            name[key] = len(name)
            places[name[key]] = place
        return name[key]

    # 1. 滑らかな面の輪郭
    lean = normals[..., 2]
    lean = np.where(np.abs(lean) < 1e-9, 1e-9, lean)
    count = (lean > 0).sum(1)
    for t in np.nonzero((count == 1) | (count == 2))[0].tolist():
        ends = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            p, q = lean[t, a], lean[t, b]
            if (p > 0) != (q > 0):
                i, j = int(index[t, a]), int(index[t, b])
                k = p / (p - q)
                ends.append(_node((min(i, j), max(i, j)), corners[t, a] + (corners[t, b] - corners[t, a]) * k))
        if ends[0] != ends[1]:
            segments.append((ends[0], ends[1]))
    outline = _chains(segments)

    # 2. 折れ目と、面の端
    owner = {}
    for t, (i, j, k) in enumerate(index.tolist()):
        for a, b, c, d in ((i, j, 0, 1), (j, k, 1, 2), (k, i, 2, 0)):
            owner.setdefault((a, b) if a < b else (b, a), []).append((t, c, d) if a < b else (t, d, c))
    limit, edges = math.cos(math.radians(crease)), []
    pairs, keys = [], []
    for key, who in owner.items():
        if len(who) == 2:
            pairs.append(who[0] + who[1])
            keys.append(key)
        elif len(who) == 1:
            edges.append(key)
    if pairs:
        p = np.array(pairs)
        one = (normals[p[:, 0], p[:, 1]] * normals[p[:, 3], p[:, 4]]).sum(1)
        two = (normals[p[:, 0], p[:, 2]] * normals[p[:, 3], p[:, 5]]).sum(1)
        sharp = np.minimum(one, two) < limit
        # 折れ目でなくても、両側で表と裏が入れかわっている所は輪郭
        turn = (lean[p[:, 0], p[:, 1]] > 0) & (lean[p[:, 0], p[:, 2]] > 0)
        back = (lean[p[:, 0], p[:, 1]] < 0) & (lean[p[:, 0], p[:, 2]] < 0)
        turn2 = (lean[p[:, 3], p[:, 4]] > 0) & (lean[p[:, 3], p[:, 5]] > 0)
        back2 = (lean[p[:, 3], p[:, 4]] < 0) & (lean[p[:, 3], p[:, 5]] < 0)
        sharp = np.nonzero(sharp | (turn & back2) | (back & turn2))[0]
        edges += [keys[i] for i in sharp.tolist()]
    segments = [(_node((i, i), points[i]), _node((j, j), points[j])) for i, j in edges]
    lines = [np.array([places[n] for n in chain]) for chain in outline + _chains(segments)]

    # 3. 見えるかどうか。画面の細かいマス目ごとに、いちばん手前の面を求めて比べる
    shape = tuple(int(v) + 3 for v in np.ceil((high - low)[:2] / pixel)) + (1,)
    scaled = (corners - np.array([low[0], low[1], 0])) / pixel + np.array([1.0, 1.0, 0.0])
    cu, cv, z, _ = BlockWorld._hits(BlockWorld.Body(scaled, np.zeros(len(scaled)), False), 2, shape)
    front = np.full(shape[:2], -np.inf)
    np.maximum.at(front, (cu, cv), z)

    def _free(p):
        c = np.clip(np.floor(p[:, :2]).astype(np.int64), 0, np.array(shape[:2]) - 1)
        return front[c[:, 0], c[:, 1]] <= p[:, 2] + 4.0

    seen, unseen = [], []
    for line in lines:
        p = (line - np.array([low[0], low[1], 0])) / pixel + np.array([1.0, 1.0, 0.0])
        step = np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1)
        if step.sum() < 0.5:
            continue
        n = np.maximum(np.ceil(step / 2.0), 1).astype(int)
        at = np.concatenate([i + np.arange(k) / k for i, k in enumerate(n)] + [[len(p) - 1.0]])
        i = np.minimum(at.astype(int), len(p) - 2)
        p = p[i] + (p[i + 1] - p[i]) * (at - i)[:, None]
        way = np.gradient(p[:, :2], axis=0) if len(p) > 1 else np.zeros((1, 2))
        way = way / np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-12)
        side = np.concatenate([np.stack([-way[:, 1], way[:, 0]], 1) * 1.5, np.zeros((len(p), 1))], 1)
        ok = _free(p + side) | _free(p - side)      # 線のどちらか片側で隠れていなければ、見える
        if len(ok) > 4:                             # 1か所だけの乱れをならす
            wide = np.concatenate([ok[:1], ok[:1], ok, ok[-1:], ok[-1:]]).astype(int)
            ok = sum(wide[k:len(wide) - 4 + k] for k in range(5)) >= 3
        cut = np.nonzero(np.diff(ok.astype(int)))[0]
        starts = np.concatenate([[0], cut + 1])
        ends = np.concatenate([cut + 1, [len(p) - 1]])
        for a, b in zip(starts.tolist(), ends.tolist()):
            if b <= a or (not ok[a] and not hidden):
                continue
            part = simplify(p[a:b + 1, :2], 0.12)
            if np.linalg.norm(np.diff(part, axis=0), axis=1).sum() < 1.0:
                continue
            (seen if ok[a] else unseen).append((part - 1.0) * pixel + low[:2])
    return seen, unseen

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/FortniteFile.py
"""フォートナイトのエディター（UEFN）用の FBX を作る（FreeCAD を使わない計算だけ）

形は RobloxFile.Mesh（m・y が上）で受け取り、cm で書く。当たり判定は、箱の組み合わせで作る。
"""
import numpy as np

import Core.BlockWorld as BlockWorld
from Core.CitiesFile import SIZE, _chart, _color_places, simplify
from Core.FbxFile import Mesh as FbxMesh, fbx
from Core.RobloxFile import join

MAX_BOXES = 60              # 当たり判定の箱の数の上限


# ---------------------------------------------------------------- 当たり判定
def _volume(mesh):
    t = mesh.points[mesh.triangles] - mesh.points.min(0)
    return abs(float((t[:, 0] * np.cross(t[:, 1], t[:, 2])).sum() / 6))


def _is_box(mesh):
    size = np.ptp(mesh.points, axis=0)
    return _volume(mesh) > 0.985 * float(size.prod()) > 0


def _lines(mesh, normal, axis, cell):
    """区切る位置。壁や床の面がある所で必ず区切り、広い所は cell ごとに細かくする（cell が 0 なら細かくしない）"""
    low, high = float(mesh.points[:, axis].min()), float(mesh.points[:, axis].max())
    flat = np.abs(normal[:, axis]) > 0.9999
    marks = np.unique(np.concatenate([[low, high], mesh.points[mesh.triangles[flat, 0], axis]]))
    keep = [marks[0]]
    for v in marks[1:]:
        if v - keep[-1] > (high - low) * 1e-4:
            keep.append(v)
    keep[-1] = high
    if not cell:
        return np.array(keep)
    if len(keep) > 40:                              # 細かい段が多い物は、同じ間かくで区切る
        keep = [low, high]
    out = [keep[0]]
    for p, q in zip(keep, keep[1:]):
        out += np.linspace(p, q, max(int(round((q - p) / cell)), 1) + 1)[1:].tolist()
    return np.array(out)


def _filled(mesh, lines):
    """区切った升目の真ん中が、形の中にあるか。上へ向かう線が面を横切る数で決める"""
    mid = [(v[1:] + v[:-1]) / 2 for v in lines]
    x = mid[0] + np.diff(lines[0]) * 1.7320e-3      # 辺の真上を避けるため、少しだけずらす
    z = mid[2] + np.diff(lines[2]) * 2.2361e-3
    cross = np.zeros((len(x), len(mid[1]), len(z)), dtype=np.int32)
    for a, b, c in mesh.points[mesh.triangles]:
        i0, i1 = np.searchsorted(x, (min(a[0], b[0], c[0]), max(a[0], b[0], c[0])))
        k0, k1 = np.searchsorted(z, (min(a[2], b[2], c[2]), max(a[2], b[2], c[2])))
        d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
        if i0 >= i1 or k0 >= k1 or abs(d) < 1e-15:
            continue
        px, pz = x[i0:i1, None] - c[0], z[None, k0:k1] - c[2]
        u = ((b[2] - c[2]) * px + (c[0] - b[0]) * pz) / d
        v = ((c[2] - a[2]) * px + (a[0] - c[0]) * pz) / d
        hit = (u >= 0) & (v >= 0) & (u + v <= 1)
        y = u * a[1] + v * b[1] + (1 - u - v) * c[1]
        cross[i0:i1, :, k0:k1] += hit[:, None, :] & (y[:, None, :] > mid[1][None, :, None])
    return cross % 2 == 1


def _boxes(mesh, room):
    """1つの部品を、room 個までの箱に分ける。[(小さい角, 大きい角), ...]"""
    low, high = mesh.points.min(0), mesh.points.max(0)
    if room <= 1 or _is_box(mesh):
        return [(low, high)]
    mesh = simplify(mesh, 1500)
    corner = mesh.points[mesh.triangles]
    normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-15)
    square = (np.abs(normal).max(1) > 0.9999).all()             # 全部の面が、まっすぐな形
    real = _volume(mesh)
    for n in ((0,) if square else ()) + (40, 32, 24, 18, 14, 10, 7, 5):     # 箱が多すぎたら、粗くする
        lines = [_lines(mesh, normal, k, float((high - low).max()) / n if n else 0) for k in range(3)]
        if max(len(v) for v in lines) > 200:
            continue
        found = BlockWorld.boxes(_filled(mesh, lines).astype(np.uint8))
        if 0 < len(found) <= room:
            out = [(np.array([lines[k][a[k]] for k in range(3)]), np.array([lines[k][b[k] + 1] for k in range(3)]))
                   for _, a, b in found]
            if 0.5 * real < sum(float((b - a).prod()) for a, b in out) < 1.6 * real:
                return out
    return [(low, high)]


def collision(parts, room=MAX_BOXES):
    """部品ごとに箱を作る。部品が多いときは、小さい部品から順に1個の箱で済ませる"""
    parts = sorted(parts, key=lambda m: -float(np.ptp(m.points, axis=0).max()))[:room]
    out = []
    for i, mesh in enumerate(parts):
        out += _boxes(mesh, room - len(out) - (len(parts) - i - 1))
    return out


# ---------------------------------------------------------------- 角の情報
def smoothing(mesh):
    """なめらかにつながる面どうしを、同じ組にする。隣り合う組には、別の番号（1ビット）を付ける"""
    n = len(mesh.points)
    head = np.arange(n)
    edge = np.concatenate([mesh.triangles[:, [0, 1]], mesh.triangles[:, [1, 2]]])
    while True:                                     # 頂点を共有する三角形を、1つの組にまとめる
        a, b = head[edge[:, 0]], head[edge[:, 1]]
        new = head.copy()
        np.minimum.at(new, a, b)
        np.minimum.at(new, b, a)
        new = new[new]
        if (new == head).all():
            break
        head = new
    _, group = np.unique(head[mesh.triangles[:, 0]], return_inverse=True)
    group = group.ravel()
    _, place = np.unique(np.round(mesh.points, 5), axis=0, return_inverse=True)
    pairs = np.unique(np.stack([place.ravel()[mesh.triangles].ravel(), np.repeat(group, 3)], 1), axis=0)
    start = np.nonzero(np.append(True, pairs[1:, 0] != pairs[:-1, 0]))[0]
    near = [set() for _ in range(int(group.max()) + 1)]
    for some in np.split(pairs[:, 1], start[1:]):   # 同じ場所に集まる組どうしは、隣り合う
        some = some.tolist()
        for g in some:
            near[g].update(some)
    bit = {}
    for g in sorted(range(len(near)), key=lambda k: -len(near[k])):
        used = {bit[k] for k in near[g] if k in bit}
        bit[g] = next((k for k in range(31) if k not in used), 30)
    return (1 << np.array([bit[g] for g in range(len(near))], dtype=np.int64))[group]


# ---------------------------------------------------------------- FBX
def _box_mesh(name, low, high):
    p = np.array([[(low, high)[i >> k & 1][k] for k in range(3)] for i in range(8)])
    t = np.array([(0, 2, 1), (1, 2, 3), (4, 5, 6), (5, 7, 6), (0, 1, 4), (1, 5, 4), (2, 6, 3), (3, 6, 7),
                  (0, 4, 2), (2, 4, 6), (1, 3, 5), (3, 7, 5)])
    n = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    n = np.stack([n[(t == i).any(1)].sum(0) for i in range(8)])
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    return FbxMesh(name, p, n, t, p[:, [0, 1]] * 0 + [[(i & 1), (i >> 1 & 1)] for i in range(8)], t)


def files(name, parts, exact):
    """戻り値: ({ファイル名: 中身}, 当たり判定の箱の数)"""
    order = sorted(parts, key=lambda m: m.glass)
    whole = join(order, name)
    glass = np.concatenate([np.full(len(m.triangles), m.glass) for m in order])
    table, places = _color_places([whole])
    picture = _chart(table, SIZE)
    second = (f"{name}_Glass", glass.astype(np.int64)) if glass.any() and not glass.all() else None
    boxes = collision(parts) if exact else []
    hits = [_box_mesh(f"UCX_{name}_{i:02d}", a * 100, b * 100) for i, (a, b) in enumerate(boxes)]
    main = FbxMesh(name, whole.points * 100, whole.normals, whole.triangles, places[0], whole.triangles,
                   f"{name}_Colors", second, smoothing(whole))
    file = f"{name}_Colors.png"
    return {f"{name}.fbx": fbx(main, hits, 1.0, (f"{name}_Colors", file, picture)), file: picture}, len(boxes)

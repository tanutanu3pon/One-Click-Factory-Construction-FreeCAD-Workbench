# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/CitiesFile.py
"""Cities: Skylines（I と II）用の形と画像を作る（FreeCAD を使わない計算だけ）

形は RobloxFile.Mesh（m・y が上）で受け取る。色は小さな升目の画像にして、面ごとに場所を指す。
"""
import json

import numpy as np

import Core.VRExport as VRExport
from Core.FbxFile import Mesh as FbxMesh, fbx
from Core.RobloxFile import Mesh, png
from Core.VoxFile import reduce_colors

GRID = 16                   # 色の升目は 16 × 16
SIZE, SMALL = 512, 128      # 画像の一辺（ふつう・遠く用）
VERTEX_LIMIT = 65000        # I の、1つの形の頂点の上限
SHINE = 0.8                 # ガラスのつや


# ---------------------------------------------------------------- 遠くから見たときの、軽い形
def _flat(points, triangles, colors, name, glass):
    """頂点をまとめ直し、なめらかな所はなめらかなまま、角は角のまま見えるようにする"""
    out = []
    for color in np.unique(colors, axis=0):
        piece = VRExport.Piece(name, None)
        piece.add_group([tuple(p) for p in points.tolist()], [tuple(t) for t in triangles[(colors == color).all(1)].tolist()],
                        crease=40)
        if piece.triangles:
            out.append((piece, color))
    start, pts, nrm, col, tri = 0, [], [], [], []
    for piece, color in out:
        pts += piece.positions
        nrm += piece.normals
        col += [color] * len(piece.positions)
        tri.append(np.array(piece.triangles) + start)
        start += len(piece.positions)
    return Mesh(name, pts, nrm, col, np.concatenate(tri), glass) if tri else None


def simplify(mesh, target):
    """三角形を target 個以下に減らす。近い頂点を1つにまとめ、足りるまで粗くしていく。
    それ以上減らすと形が崩れるときは、崩れる手前で止める"""
    if len(mesh.triangles) <= target:
        return mesh
    low = mesh.points.min(0)
    longest = max(float(np.ptp(mesh.points, axis=0).max()), 1e-9)
    color = mesh.colors[mesh.triangles[:, 0]]
    whole, best = np.ptp(mesh.points, axis=0), None
    corner = mesh.points[mesh.triangles]
    normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
    outer = np.argsort(-(corner.mean(1) * normal).sum(1), kind="stable")    # 面が重なったら、外側の色を残す
    faces, color = mesh.triangles[outer], color[outer]
    for n in np.geomspace(200, 3, 36):
        cell = np.floor((mesh.points - low) / longest * n + 0.5).astype(np.int64)
        _, back = np.unique(cell, axis=0, return_inverse=True)
        back = back.ravel()
        number = np.bincount(back)
        mean = np.stack([np.bincount(back, weights=mesh.points[:, k]) for k in range(3)], 1) / number[:, None]
        far = ((mesh.points - mean[back]) ** 2).sum(1)      # 平均にいちばん近い、元の頂点を代表にする
        order = np.lexsort((far, back))
        first = np.nonzero(np.append(True, back[order][1:] != back[order][:-1]))[0]
        points = mesh.points[order[first]]
        t = back[faces]
        ok = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 2] != t[:, 0])
        t, c = t[ok], color[ok]
        turn = (t.argmin(1)[:, None] + np.arange(3)) % 3
        _, keep = np.unique(np.take_along_axis(t, turn, axis=1), axis=0, return_index=True)
        if len(keep) < 4 or (np.ptp(points[t[keep]].reshape(-1, 3), axis=0) < 0.6 * whole - 1e-9).any():
            break
        if best is None or len(keep) < len(best[1]):
            best = points, t[keep], c[keep]
        if len(keep) <= target:
            break
    if best is None or len(best[1]) >= len(mesh.triangles):
        return mesh
    return _flat(*best, mesh.name, mesh.glass) or mesh


def nearer(mesh, share=0.45, small=200):
    """少し離れたときの形（三角形を半分より少なく）。もともと少ない物は、そのまま使う"""
    if mesh is None or len(mesh.triangles) <= small:
        return mesh
    return simplify(mesh, int(len(mesh.triangles) * share))


# ---------------------------------------------------------------- 画像の場所
def _color_places(meshes):
    """戻り値: (色の表, [形ごとの、頂点が指す場所])。どの三角形も、画像の上で少しだけ広がりを持つ"""
    table, near = reduce_colors(np.concatenate([m.colors for m in meshes]),
                                np.ones(sum(len(m.points) for m in meshes)), GRID * GRID)
    out, at = [], 0
    for m in meshes:
        own = near[at:at + len(m.points)]
        at += len(m.points)
        # 形をななめに見た影を、升目の真ん中（一辺の半分）に縮めて置く
        flat = m.points @ np.array([[1.0, -0.291], [0.373, 1.0], [0.217, 0.431]])
        low, span = flat.min(0), np.maximum(np.ptp(flat, axis=0).max(), 1e-9)
        inside = 0.25 + (flat - low) / span * 0.5
        out.append(np.stack([(own % GRID + inside[:, 0]) / GRID, 1.0 - (own // GRID + inside[:, 1]) / GRID], 1))
    return table, out


def _apart(count):
    """三角形が重ならない場所（ガラス用）。戻り値: 三角形の角ごとの場所"""
    side = int(np.ceil(np.sqrt(max(count, 1) / 2.0)))
    k = np.arange(count)
    corner = np.array([[(0.06, 0.06), (0.82, 0.06), (0.06, 0.82)], [(0.94, 0.94), (0.18, 0.94), (0.94, 0.18)]])[k % 2]
    base = np.stack([k // 2 % side, k // 2 // side], 1)[:, None, :]
    return ((corner + base) / side).reshape(-1, 2)


def _chart(values, size):
    """升目ごとの値 (256, 色の数) を画像にする"""
    values = np.clip(np.round(np.asarray(values, dtype=float) * 255), 0, 255).astype(np.uint8)
    full = np.full((GRID * GRID, values.shape[1]), values[-1], dtype=np.uint8)
    full[:len(values)] = values
    k = size // GRID
    return png(np.repeat(np.repeat(full.reshape(GRID, GRID, -1), k, 0), k, 1))


def _even(value, size):
    return png(np.full((size, size, len(value)), value, dtype=np.uint8))


def _fbx(mesh, name, places, material):
    if places is None:
        n = len(mesh.triangles)
        return fbx(FbxMesh(name, mesh.points, mesh.normals, mesh.triangles, _apart(n), np.arange(3 * n), material))
    return fbx(FbxMesh(name, mesh.points, mesh.normals, mesh.triangles, places, mesh.triangles, material))


# ---------------------------------------------------------------- I と II のファイル一式
def files_one(name, solid, glass, far, metallic, gloss):
    """Cities: Skylines（I）。戻り値: {ファイル名: 中身}。ガラスも1つの形に入れ、つやで見分ける"""
    from Core.RobloxFile import join
    out = {}
    whole = join([m for m in (solid, glass) if m is not None], name)
    clear = np.concatenate([np.full(len(m.points), m.glass) for m in (solid, glass) if m is not None])
    for mesh, end, size in ((whole, "", SIZE), (far, "_lod", SMALL)):
        if mesh is None:
            continue
        table, places = _color_places([mesh])
        shine = np.full((GRID * GRID, 1), gloss * 0.4 + metallic * 0.3)
        if not end and clear.any():                 # ガラスの色の升目だけ、つやを上げる
            uv = places[0][clear]
            cell = np.floor((1.0 - uv[:, 1]) * GRID).astype(int) * GRID + np.floor(uv[:, 0] * GRID).astype(int)
            shine[np.unique(cell)] = SHINE
        out[f"{name}{end}.fbx"] = _fbx(mesh, f"{name}{end}", places[0], f"{name}{end}")
        out[f"{name}{end}_d.png"] = _chart(table, size)
        out[f"{name}{end}_s.png"] = _chart(shine, size)
        out[f"{name}{end}_n.png"] = _even((128, 128, 255), size)
        out[f"{name}{end}_c.png"] = _even((0,), size)       # 黒 = ゲームの色の変化を受けない
    return out


def files_two(name, solid, glass, near_solid, near_glass, metallic, gloss):
    """Cities: Skylines II。戻り値: {ファイル名: 中身}"""
    out = {}
    if solid is None:                               # 全部がガラスのときは、ふつうの形として渡す
        solid, near_solid, glass, near_glass = glass, near_glass, None, None
    table, places = _color_places([solid, near_solid])
    out[f"{name}.fbx"] = _fbx(solid, name, places[0], name)
    out[f"{name}_LOD1.fbx"] = _fbx(near_solid, f"{name}_LOD1", places[1], f"{name}_LOD1")
    if glass is not None:
        out[f"{name}_Gls.fbx"] = _fbx(glass, f"{name}_Gls", None, "")
        out[f"{name}_LOD1_Gls.fbx"] = _fbx(near_glass, f"{name}_LOD1_Gls", None, "")
    out[f"{name}_BaseColor.png"] = _chart(np.column_stack([table, np.ones(len(table))]), SIZE)
    out[f"{name}_ControlMask.png"] = _even((0, 0, 0, 0), SIZE)
    out[f"{name}_MaskMap.png"] = _even((round(metallic * 255), 0, 0, round(gloss * 255)), SIZE)
    out[f"{name}_Normal.png"] = _even((128, 128, 255), SIZE)
    out[f"{name}_Emissive.png"] = _even((0, 0, 0), SIZE)
    kinds = ("BaseColor", "ControlMask", "Emissive", "MaskMap", "Normal")
    out["settings.json"] = json.dumps({"sharedAssets": {
        f"{name}_LOD1_{k}.png": f"{name}_{k}.png" for k in kinds}}, indent=2).encode("ascii")
    return out

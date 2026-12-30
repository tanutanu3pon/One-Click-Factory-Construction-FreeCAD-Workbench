# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/RobloxFile.py
"""Roblox Studio の読み込み機能に合う GLB を作る（FreeCAD を使わない計算だけ）

Roblox は GLB の材質に書いた色を読まないので、色を並べた小さな画像を中に入れ、面ごとに色の場所を指す。
座標は FreeCAD と同じ x 右・y 奥・z 上の mm で受け取り、y が上の「スタッド」で書く。
"""
import json
import struct
import zlib

import numpy as np

from Core.VoxFile import reduce_colors

STUD = 280.0                # 1 スタッド（mm）
MESH_LIMIT = 10000          # 1つの部品の三角形。上限は 20,000 だが、まとめて読み込むときは 10,000
PART_SIZE = 2048.0          # 1つの部品の一辺の上限（スタッド）
SIDE, CELL = 256, 16        # 画像の一辺と、1色の大きさ（ピクセル）
COLORS = (SIDE // CELL) ** 2


class Mesh:
    """1つの部品。colors は頂点ごとの色（0〜1）"""

    def __init__(self, name, points, normals, colors, triangles, glass=False):
        self.name, self.glass = name, glass
        self.points = np.asarray(points, dtype=float).reshape(-1, 3)
        self.normals = np.asarray(normals, dtype=float).reshape(-1, 3)
        self.colors = np.asarray(colors, dtype=float).reshape(-1, 3)
        self.triangles = np.asarray(triangles, dtype=np.int64).reshape(-1, 3)

    def part(self, rows, name):
        used, back = np.unique(self.triangles[rows], return_inverse=True)
        return Mesh(name, self.points[used], self.normals[used], self.colors[used], back.reshape(-1, 3), self.glass)


def face_out(mesh):
    """閉じた形の表と裏が逆なら直す（Roblox は裏側を表示しない）"""
    t = mesh.points[mesh.triangles] - mesh.points.mean(0)
    if (t[:, 0] * np.cross(t[:, 1], t[:, 2])).sum() < 0:
        mesh.triangles, mesh.normals = mesh.triangles[:, ::-1], -mesh.normals
    return mesh


def join(meshes, name):
    """1つにまとめる"""
    start = np.cumsum([0] + [len(m.points) for m in meshes[:-1]])
    return Mesh(name, np.concatenate([m.points for m in meshes]), np.concatenate([m.normals for m in meshes]),
                np.concatenate([m.colors for m in meshes]),
                np.concatenate([m.triangles + a for m, a in zip(meshes, start)]), meshes[0].glass)


def split(mesh, limit=MESH_LIMIT):
    """三角形が多い部品を、いちばん長い方向の真ん中で、上限に収まるまで分ける"""
    middle = mesh.points[mesh.triangles].mean(1)
    todo, done = [np.arange(len(mesh.triangles))], []
    while todo:
        rows = todo.pop()
        if len(rows) <= limit:
            done.append(rows)
            continue
        some = middle[rows]
        order = np.argsort(some[:, int(np.ptp(some, axis=0).argmax())], kind="stable")
        half = len(rows) // 2
        todo += [rows[order[half:]], rows[order[:half]]]
    if len(done) == 1:
        return [mesh]
    return [mesh.part(rows, f"{mesh.name}_{i + 1}") for i, rows in enumerate(done)]


def to_studs(meshes, scale=1.0):
    """mm・z が上 から、スタッド・y が上 に直す。足元の中央を原点にする"""
    every = np.concatenate([m.points for m in meshes])
    low, high = every.min(0), every.max(0)
    base = np.array([(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]])
    turn = lambda p: np.stack([p[:, 0], p[:, 2], -p[:, 1]], 1)
    return [Mesh(m.name, turn(m.points - base) * (scale / STUD), turn(m.normals), m.colors, m.triangles, m.glass)
            for m in meshes]


# ---------------------------------------------------------------- 画像
def png(pixels):
    """(高さ, 幅, 色の数) から PNG を作る。色の数は 1（白黒）・3（RGB）・4（RGB と透明度）"""
    h, w = pixels.shape[:2]
    kind = {1: 0, 3: 2, 4: 6}[pixels.shape[2]]
    rows = b"".join(b"\0" + pixels[y].astype(np.uint8).tobytes() for y in range(h))

    def _chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, kind, 0, 0, 0))
            + _chunk(b"IDAT", zlib.compress(rows, 9)) + _chunk(b"IEND", b""))


def paint(meshes):
    """色を画像の升目に並べる。戻り値: (画像, [部品ごとの、頂点が指す画像の場所])"""
    colors = np.concatenate([m.colors for m in meshes])
    table, near = reduce_colors(colors, np.ones(len(colors)), COLORS)
    wide = SIDE // CELL
    pixels = np.full((SIDE, SIDE, 3), 255, dtype=np.uint8)
    for i, c in enumerate(np.clip(np.round(table * 255), 0, 255)):
        y, x = i // wide * CELL, i % wide * CELL
        pixels[y:y + CELL, x:x + CELL] = c
    where = np.stack([(near % wide + 0.5) / wide, (near // wide + 0.5) / wide], 1)
    return png(pixels), np.split(where, np.cumsum([len(m.points) for m in meshes])[:-1])


# ---------------------------------------------------------------- GLB
def glb(meshes, title="ClickFactory"):
    """glTF 2.0 のバイナリ。meshes はスタッドの座標"""
    meshes = [m for m in meshes if len(m.triangles)]
    if not meshes:
        raise ValueError("no triangles")
    blob, views, accessors, shapes, nodes = bytearray(), [], [], [], []

    def _view(data, target=None):
        blob.extend(b"\0" * (-len(blob) % 4))
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)})
        if target:
            views[-1]["target"] = target
        blob.extend(data)
        return len(views) - 1

    def _add(rows, kind, target, **more):
        accessors.append(dict({"bufferView": _view(rows.tobytes(), target), "count": len(rows), "type": kind,
                               "componentType": 5126 if rows.dtype.kind == "f" else 5125}, **more))
        return len(accessors) - 1

    picture, places = paint(meshes)
    names = set()
    for m, place in zip(meshes, places):
        name, k = m.name, 2
        while name in names:
            name, k = f"{m.name}_{k}", k + 1
        names.add(name)
        points = m.points.astype("<f4")
        size = np.linalg.norm(m.normals, axis=1, keepdims=True)
        normals = np.where(size > 1e-12, m.normals / np.maximum(size, 1e-12), [0.0, 1.0, 0.0])
        shapes.append({"name": f"{name}_Mesh", "primitives": [{"material": 0, "attributes": {
            "POSITION": _add(points, "VEC3", 34962, min=points.min(0).tolist(), max=points.max(0).tolist()),
            "NORMAL": _add(normals.astype("<f4"), "VEC3", 34962),
            "TEXCOORD_0": _add(place.astype("<f4"), "VEC2", 34962)},
            "indices": _add(m.triangles.astype("<u4").ravel(), "SCALAR", 34963)}]})
        nodes.append({"name": name, "mesh": len(shapes) - 1})
    image = _view(picture)
    blob.extend(b"\0" * (-len(blob) % 4))
    doc = {"asset": {"version": "2.0", "generator": "ClickFactory Workbench for FreeCAD"}, "scene": 0,
           "scenes": [{"nodes": [0]}],
           "nodes": [{"name": title, "children": list(range(1, len(nodes) + 1))}] + nodes, "meshes": shapes,
           "materials": [{"name": "Colors", "pbrMetallicRoughness": {
               "baseColorTexture": {"index": 0}, "metallicFactor": 0.0, "roughnessFactor": 0.7}}],
           "textures": [{"source": 0, "sampler": 0}],
           "samplers": [{"magFilter": 9728, "minFilter": 9728, "wrapS": 33071, "wrapT": 33071}],
           "images": [{"name": "Colors", "mimeType": "image/png", "bufferView": image}],
           "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    text = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    text += b" " * (-len(text) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + 8 + len(blob))
            + struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(blob), b"BIN\x00") + bytes(blob))


# Roblox Studio の「コマンドバー」に貼る1行。ガラスを透けさせ、全部を固定する
COMMAND = ('for _, top in game:GetService("Selection"):Get() do for _, p in top:GetDescendants() do '
           'if p:IsA("BasePart") then p.Anchored = true '
           'if p.Name:find("^Glass_") or p.Parent.Name:find("^Glass_") then p.Transparency = 0.6 end end end end')

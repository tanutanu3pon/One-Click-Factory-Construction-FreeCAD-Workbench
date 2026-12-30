# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/VoxFile.py
"""MagicaVoxel の VOX ファイルと、Teardown の MOD を作る（FreeCAD を使わない計算だけ）

grid[x, y, z] は FreeCAD と同じ x 右・y 奥・z 上。0 = 空、1〜255 = パレットの番号。
"""
import struct

import numpy as np

PART = 128                  # 1つの物の一辺。これより大きい形は分ける（Teardown が勧める大きさ）
VOXEL = 0.1                 # Teardown の 1 マス（m）


class Material:
    def __init__(self, ident, ja, en, first, count):
        self.id, self.ja, self.en, self.first, self.count = ident, ja, en, first, count


# Teardown は、色ではなくパレットの番号で材質を決める
MATERIALS = [
    Material("concrete", "コンクリート", "Concrete", 73, 16),
    Material("brick", "れんが", "Brick", 89, 16),
    Material("wood", "木", "Wood", 57, 16),
    Material("plaster", "しっくい・石こう", "Plaster", 105, 16),
    Material("glass", "ガラス", "Glass", 1, 8),
    Material("plastic", "プラスチック", "Plastic", 153, 16),
    Material("weak_metal", "うすい金属", "Weak metal", 121, 16),
    Material("dirt", "土", "Dirt", 25, 16),
    Material("grass", "草", "Grass", 9, 16),
    Material("hard_masonry", "かたいコンクリート（爆発だけで壊れる）", "Hard masonry (explosives only)", 177, 8),
    Material("hard_metal", "かたい金属（爆発だけで壊れる）", "Hard metal (explosives only)", 169, 8),
    Material("rock", "岩（壊れない）", "Rock (unbreakable)", 41, 16),
    Material("heavy_metal", "重い金属（壊れない）", "Heavy metal (unbreakable)", 137, 16),
]
GLASS = next(i for i, m in enumerate(MATERIALS) if m.id == "glass")


# ---------------------------------------------------------------- 色
def reduce_colors(colors, weights, count):
    """色を count 個までにまとめる。戻り値: (まとめた色, 元の色ごとの番号)"""
    colors = np.asarray(colors, dtype=float).reshape(-1, 3)
    weights = np.maximum(np.asarray(weights, dtype=float), 1e-12)
    seen, back = np.unique(np.round(colors * 255), axis=0, return_inverse=True)
    back = back.ravel()
    if len(seen) <= count:
        return seen / 255.0, back
    mass = np.bincount(back, weights=weights)
    chosen = [int(mass.argmax())]                   # いちばん広い色から始め、遠い色を順に足す
    far = ((seen - seen[chosen[0]]) ** 2).sum(1)
    while len(chosen) < count:
        chosen.append(int((far * np.sqrt(mass)).argmax()))
        far = np.minimum(far, ((seen - seen[chosen[-1]]) ** 2).sum(1))
    middle = seen[chosen]
    for _ in range(12):
        near = ((seen[:, None] - middle[None]) ** 2).sum(2).argmin(1)
        total = np.bincount(near, weights=mass, minlength=count)
        moved = np.stack([np.bincount(near, weights=mass * seen[:, k], minlength=count) for k in range(3)], 1)
        middle = np.where(total[:, None] > 0, moved / np.maximum(total, 1e-12)[:, None], middle)
    near = ((seen[:, None] - middle[None]) ** 2).sum(2).argmin(1)
    return middle / 255.0, near[back]


def assign(groups):
    """groups: [(色の並び, 重みの並び, MATERIALS の番号), ...]
    戻り値: (パレット 256×3（0〜255）, [グループごとの、色のパレット番号])"""
    palette = np.zeros((256, 3), dtype=np.int64)
    numbers = [None] * len(groups)
    for kind in sorted({g[2] for g in groups}):
        some = [i for i, g in enumerate(groups) if g[2] == kind]
        material = MATERIALS[kind]
        table, near = reduce_colors(np.concatenate([np.asarray(groups[i][0], dtype=float).reshape(-1, 3) for i in some]),
                                    np.concatenate([np.asarray(groups[i][1], dtype=float).ravel() for i in some]),
                                    material.count)
        palette[material.first:material.first + len(table)] = np.clip(np.round(table * 255), 0, 255)
        at = 0
        for i in some:
            n = len(np.asarray(groups[i][1]).ravel())
            numbers[i] = near[at:at + n] + material.first
            at += n
    return palette, numbers


# ---------------------------------------------------------------- VOX ファイル
def split(grid, side=PART):
    """[(置き場所 (x, y, z), 中身), ...]。空の所は切り落とす"""
    out = []
    for x in range(0, grid.shape[0], side):
        for y in range(0, grid.shape[1], side):
            for z in range(0, grid.shape[2], side):
                part = grid[x:x + side, y:y + side, z:z + side]
                if not part.any():
                    continue
                ends = []
                for axis in range(3):
                    used = np.nonzero(part.any(tuple(a for a in range(3) if a != axis)))[0]
                    ends.append((int(used[0]), int(used[-1]) + 1))
                (x0, x1), (y0, y1), (z0, z1) = ends
                out.append(((x + x0, y + y0, z + z0), part[x0:x1, y0:y1, z0:z1]))
    return out


def _chunk(name, content, children=b""):
    return name + struct.pack("<ii", len(content), len(children)) + content + children


def _text(value):
    data = value.encode("utf-8")
    return struct.pack("<i", len(data)) + data


def _dict(**items):
    return struct.pack("<i", len(items)) + b"".join(_text(k) + _text(str(v)) for k, v in items.items())


def _place(node, child, layer, where=None, name=""):
    frame = {} if where is None else {"_t": "%d %d %d" % tuple(where)}
    return _chunk(b"nTRN", struct.pack("<i", node) + _dict(**({"_name": name} if name else {}))
                  + struct.pack("<iiii", child, -1, layer, 1) + _dict(**frame))


def _look(number):
    """ガラスと金属の見え方"""
    material = next((m for m in MATERIALS if m.first <= number < m.first + m.count), None)
    if material is None:
        return None
    if material.id == "glass":
        return dict(_type="_glass", _rough="0.05", _ior="0.3", _alpha="0.5", _trans="0.5", _weight="0.5")
    if "metal" in material.id:
        return dict(_type="_metal", _metal="0.2", _rough="0.4", _weight="0.2")
    return None


def vox(grid, palette):
    """VOX ファイルの中身（bytes）。左右と前後の真ん中が原点、底が高さ 0"""
    parts = split(grid)
    if not parts:
        raise ValueError("empty")
    models, nodes = [], []
    shift = np.array([-(grid.shape[0] // 2), -(grid.shape[1] // 2), 0])
    for i, (at, part) in enumerate(parts):
        models.append(_chunk(b"SIZE", struct.pack("<iii", *part.shape)))
        cells = np.argwhere(part)
        rows = np.column_stack([cells, part[tuple(cells.T)]]).astype(np.uint8)
        models.append(_chunk(b"XYZI", struct.pack("<i", len(rows)) + rows.tobytes()))
        middle = np.array(at) + shift + np.array(part.shape) // 2       # 物の位置は、真ん中のマスで表す
        nodes.append(_place(2 + 2 * i, 3 + 2 * i, 0, middle.tolist(), f"part{i + 1}"))
        nodes.append(_chunk(b"nSHP", struct.pack("<i", 3 + 2 * i) + _dict() + struct.pack("<ii", 1, i) + _dict()))
    group = _chunk(b"nGRP", struct.pack("<i", 1) + _dict() + struct.pack("<i", len(parts))
                   + b"".join(struct.pack("<i", 2 + 2 * i) for i in range(len(parts))))
    colors = np.zeros((256, 4), dtype=np.uint8)
    colors[:255, :3] = palette[1:]                  # ファイルの中では、番号が1つずれる
    colors[:255, 3] = 255
    looks = b"".join(_chunk(b"MATL", struct.pack("<i", n) + _dict(**look))
                     for n in np.unique(grid[grid > 0]).tolist() for look in [_look(n)] if look)
    layer = _chunk(b"LAYR", struct.pack("<i", 0) + _dict() + struct.pack("<i", -1))
    body = (b"".join(models) + _place(0, 1, -1) + group + b"".join(nodes) + layer
            + _chunk(b"RGBA", colors.tobytes()) + looks)
    return b"VOX " + struct.pack("<i", 150) + _chunk(b"MAIN", b"", body)


# ---------------------------------------------------------------- Teardown の MOD
def teardown_scene(shape, file, movable=False):
    """main.xml の中身。shape はマスの数 (x, y, z)。Teardown の座標は x 右・y 上・z 手前（m）"""
    w, d = shape[0] * VOXEL, shape[1] * VOXEL
    tile = 25.0                                     # 地面は 250 マスずつに分けて敷く
    nx, nz = int(np.ceil((w / 2 + 25) / tile)), int(np.ceil((d / 2 + 30) / tile))
    ground = "".join(
        f'\t\t<voxbox pos="{i * tile:.1f} -0.5 {k * tile:.1f}" size="250 5 250" material="rock" color="0.42 0.47 0.38"/>\n'
        for i in range(-nx, nx) for k in range(-nz, nz))
    shadow = max(100, int(np.ceil(2 * max(nx, nz) * tile)))
    height = max(50, int(np.ceil(shape[2] * VOXEL + 20)))
    return (f'<scene version="1.5.0" shadowVolume="{shadow} {height} {shadow}">\n'
            '\t<environment template="sunny"/>\n'
            f'\t<spawnpoint pos="0.0 0.0 {d / 2 + max(5.0, min(20.0, max(w, shape[2] * VOXEL))):.1f}"/>\n'
            f'\t<body name="ground">\n{ground}\t</body>\n'
            f'\t<body name="model" pos="0.0 0.0 0.0" dynamic="{"true" if movable else "false"}">\n'
            f'\t\t<vox pos="0.0 0.0 0.0" file="{file}"/>\n\t</body>\n'
            '</scene>\n')


TEARDOWN_LUA = """-- Made with ClickFactory for FreeCAD
-- Gives you the tools needed to break concrete and metal
function init()
	local tools = {"blowtorch", "gun", "shotgun", "plank", "pipebomb", "bomb", "rocket", "launcher"}
	for i = 1, #tools do
		SetBool("game.tool." .. tools[i] .. ".enabled", true)
		SetFloat("game.tool." .. tools[i] .. ".ammo", 100)
	end
end
"""

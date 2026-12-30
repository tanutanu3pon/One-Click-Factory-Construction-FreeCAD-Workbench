# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/VRExport.py
"""VR 用のファイル（GLB・OBJ・ブラウザー用の HTML）を書き出す（FreeCAD には依存しない）

FreeCAD は mm で z が上、VR は m で y が上。(x, y, z) mm を (x, z, -y) m に直す。
部品は Part の一覧で受け取る。部品の中の組（group）は、なめらかにつなぐ面のまとまり。
"""
import base64
import json
import math
import struct
from array import array


class Material:
    def __init__(self, color, alpha=1.0, metallic=0.0, roughness=0.6):
        self.color = tuple(max(0.0, min(1.0, float(c))) for c in color[:3])
        self.alpha, self.metallic, self.roughness = max(0.05, min(1.0, alpha)), metallic, roughness

    def key(self):
        return tuple(round(c, 3) for c in self.color) + (round(self.alpha, 2), self.metallic, self.roughness)


class Piece:
    """材質が1つの形。positions と normals は同じ数の (x, y, z)、triangles は番号の3つ組"""

    def __init__(self, name, material, positions=None, normals=None, triangles=None):
        self.name, self.material = name, material
        self.positions, self.normals = positions or [], normals or []
        self.triangles = triangles or []

    def add_group(self, points, triangles, crease=None):
        """面のまとまりを足す。crease（度）を指定すると、それより鋭い角は折り目のまま残す"""
        flat, good = [], []
        for t in triangles:
            a, b, c = (points[i] for i in t)
            n = _cross(_sub(b, a), _sub(c, a))
            size = math.sqrt(_dot(n, n))
            if size > 1e-12:                # つぶれた三角形は捨てる
                flat.append(n)
                good.append(t)
        if crease is None:
            total = {}
            for t, n in zip(good, flat):
                for i in t:
                    s = total.get(i, (0.0, 0.0, 0.0))
                    total[i] = (s[0] + n[0], s[1] + n[1], s[2] + n[2])
            index = {}
            for t, n in zip(good, flat):
                self.triangles.append(tuple(self._vertex(index, i, points[i], total[i], n) for i in t))
            return
        limit = math.cos(math.radians(crease))
        units = [_unit(n) for n in flat]
        around = {}
        for k, t in enumerate(good):
            for i in t:
                around.setdefault(i, []).append(k)
        index = {}
        for k, t in enumerate(good):
            corner = []
            for i in t:
                s = [0.0, 0.0, 0.0]
                for m in around[i]:
                    if _dot(units[m], units[k]) >= limit:
                        for j in range(3):
                            s[j] += flat[m][j]
                corner.append(self._vertex(index, i, points[i], s, flat[k]))
            self.triangles.append(tuple(corner))

    def _vertex(self, index, i, point, normal, fallback):
        n = _unit(normal) if _dot(normal, normal) > 1e-24 else _unit(fallback)
        key = (i, round(n[0], 3), round(n[1], 3), round(n[2], 3))
        if key not in index:
            index[key] = len(self.positions)
            self.positions.append(tuple(point))
            self.normals.append(n)
        return index[key]


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a):
    s = math.sqrt(_dot(a, a)) or 1.0
    return (a[0] / s, a[1] / s, a[2] / s)


# ---------------------------------------------------------------- 大きさと向き
def bounds(pieces):
    low, high = [math.inf] * 3, [-math.inf] * 3
    for piece in pieces:
        for p in piece.positions:
            for k in range(3):
                low[k] = min(low[k], p[k])
                high[k] = max(high[k], p[k])
    return low, high


def to_vr(pieces, scale=1.0, stand=True):
    """mm・z が上 から、m・y が上 に直す。stand なら、足元の中央を原点にする"""
    low, high = bounds(pieces)
    base = ((low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]) if stand else (0.0, 0.0, 0.0)
    k = scale / 1000.0
    return [Piece(p.name, p.material,
                  [((x - base[0]) * k, (z - base[2]) * k, -(y - base[1]) * k) for x, y, z in p.positions],
                  [(x, z, -y) for x, y, z in p.normals], p.triangles) for p in pieces]


def count(pieces):
    return sum(len(p.triangles) for p in pieces)


def merge(pieces, limit=None):
    """同じ材質をまとめる。limit を指定すると、1つがその三角形の数を超えないように分ける"""
    order, groups = [], {}
    for p in pieces:
        k = p.material.key()
        if k not in groups:
            groups[k] = Piece(f"Material_{len(order) + 1}", p.material)
            order.append(k)
        g = groups[k]
        base = len(g.positions)
        g.positions = g.positions + p.positions
        g.normals = g.normals + p.normals
        g.triangles = g.triangles + [(a + base, b + base, c + base) for a, b, c in p.triangles]
    result = []
    for k in order:
        g = groups[k]
        if not limit or len(g.triangles) <= limit:
            result.append(g)
            continue
        for part, i in enumerate(range(0, len(g.triangles), limit)):
            piece, index = Piece(f"{g.name}_{part + 1}", g.material), {}
            for t in g.triangles[i:i + limit]:
                row = []
                for v in t:
                    if v not in index:
                        index[v] = len(piece.positions)
                        piece.positions.append(g.positions[v])
                        piece.normals.append(g.normals[v])
                    row.append(index[v])
                piece.triangles.append(tuple(row))
            result.append(piece)
    return result


# ---------------------------------------------------------------- GLB
def _linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _floats(rows):
    data = array("f", [v for row in rows for v in row])
    if data.itemsize != 4:
        raise ValueError("float size")
    return struct.pack(f"<{len(data)}f", *data)


def glb(pieces, title="ClickFactory", groups=None, double=False):
    """glTF 2.0 のバイナリ（.glb）。groups を [(名前, [Piece, ...]), ...] で渡すと、その単位で1つの物にする。
    double なら、裏側も見えるようにする"""
    if groups is None:
        groups = [(p.name, [p]) for p in pieces]
    blob, views, accessors, meshes, nodes, materials, known = bytearray(), [], [], [], [], [], {}

    def _view(data, target):
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), "target": target})
        blob.extend(data)
        return len(views) - 1

    names = set()

    def _part(p):
        key = p.material.key()
        if key not in known:
            known[key] = len(materials)
            m = {"name": f"Material_{len(materials) + 1}", "pbrMetallicRoughness": {
                "baseColorFactor": [round(_linear(c), 5) for c in p.material.color] + [round(p.material.alpha, 3)],
                "metallicFactor": p.material.metallic, "roughnessFactor": p.material.roughness}}
            if p.material.alpha < 0.999:
                m["alphaMode"] = "BLEND"
            if double:
                m["doubleSided"] = True
            materials.append(m)
        low, high = [math.inf] * 3, [-math.inf] * 3
        small = array("f", [v for q in p.positions for v in q])       # 32ビットに丸めた後の最小・最大
        for i, v in enumerate(small):
            low[i % 3] = min(low[i % 3], v)
            high[i % 3] = max(high[i % 3], v)
        first = len(accessors)
        n = len(p.positions)
        accessors.append({"bufferView": _view(_floats(p.positions), 34962), "componentType": 5126, "count": n,
                          "type": "VEC3", "min": low, "max": high})
        accessors.append({"bufferView": _view(_floats([_unit(q) for q in p.normals]), 34962), "componentType": 5126,
                          "count": n, "type": "VEC3"})
        flat = [i for t in p.triangles for i in t]
        wide = n > 65535
        accessors.append({"bufferView": _view(struct.pack(f"<{len(flat)}{'I' if wide else 'H'}", *flat), 34963),
                          "componentType": 5125 if wide else 5123, "count": len(flat), "type": "SCALAR"})
        return {"attributes": {"POSITION": first, "NORMAL": first + 1}, "indices": first + 2, "material": known[key]}

    for label, some in groups:
        some = [p for p in some if p.triangles]
        if not some:
            continue
        name, k = label, 2
        while name in names:
            name, k = f"{label}_{k}", k + 1
        names.add(name)
        meshes.append({"name": name, "primitives": [_part(p) for p in some]})
        nodes.append({"name": name, "mesh": len(meshes) - 1})
    if not nodes:
        raise ValueError("no triangles")
    root = {"name": title, "children": list(range(1, len(nodes) + 1))}
    doc = {"asset": {"version": "2.0", "generator": "ClickFactory Workbench for FreeCAD"}, "scene": 0,
           "scenes": [{"nodes": [0]}], "nodes": [root] + nodes, "meshes": meshes, "materials": materials,
           "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": 0}]}
    while len(blob) % 4:
        blob.append(0)
    doc["buffers"][0]["byteLength"] = len(blob)
    text = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    text += b" " * (-len(text) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + 8 + len(blob))
            + struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(blob), b"BIN\x00") + bytes(blob))


# ---------------------------------------------------------------- OBJ（Unity 用）
def _ascii(name, fallback):
    text = "".join(c if c.isascii() and (c.isalnum() or c in "_-") else "_" for c in name).strip("_")
    return text or fallback


def obj(pieces, mtl_name):
    """OBJ と MTL の文字列。Unity は追加の部品なしで読み込める"""
    lines, mats, known, used, base = [f"mtllib {mtl_name}"], [], {}, set(), 1
    for number, p in enumerate(pieces, 1):
        if not p.triangles:
            continue
        key = p.material.key()
        if key not in known:
            known[key] = f"Material_{len(known) + 1}"
            m = p.material
            r, g, b = m.color
            mats += [f"newmtl {known[key]}", f"Kd {r:.4f} {g:.4f} {b:.4f}", f"Ks {m.metallic:.2f} {m.metallic:.2f} {m.metallic:.2f}",
                     f"Ns {(1 - m.roughness) * 500:.1f}", f"d {m.alpha:.3f}", "illum 2", ""]
        name = _ascii(p.name, f"Part_{number}")
        while name in used:
            name += f"_{number}"
        used.add(name)
        lines.append(f"o {name}")
        lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in p.positions]
        lines += [f"vn {x:.4f} {y:.4f} {z:.4f}" for x, y, z in p.normals]
        lines += [f"usemtl {known[key]}", "s 1"]
        lines += ["f " + " ".join(f"{i + base}//{i + base}" for i in t) for t in p.triangles]
        base += len(p.positions)
    return "\n".join(lines) + "\n", "\n".join(mats) + "\n"


# ---------------------------------------------------------------- ブラウザー用の HTML
def viewer_data(pieces):
    """HTML に埋め込むデータ。不透明な物を先、透ける物を後に並べる"""
    out = []
    for p in sorted(merge(pieces), key=lambda q: q.material.alpha < 0.999):
        m = p.material
        flat = [i for t in p.triangles for i in t]
        rows = [q + _unit(n) for q, n in zip(p.positions, p.normals)]
        out.append({"c": [round(c, 4) for c in m.color] + [round(m.alpha, 3)], "m": m.metallic, "r": m.roughness,
                    "v": base64.b64encode(_floats(rows)).decode("ascii"),
                    "i": base64.b64encode(struct.pack(f"<{len(flat)}I", *flat)).decode("ascii")})
    return out


def html(pieces, title, template, english=False):
    low, high = bounds(pieces)
    data = {"title": title, "low": low, "high": high, "parts": viewer_data(pieces), "english": english}
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    safe = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return template.replace("@@TITLE@@", safe).replace("@@LANG@@", "en" if english else "ja").replace("@@DATA@@", text)

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/ElevationTiles.py
"""国土地理院の標高タイル（PNG）から、指定した場所の高さを調べる

タイルの仕様: https://maps.gsi.go.jp/development/demtile.html
"""
import concurrent.futures
import math
import struct
import threading
import urllib.error
import urllib.request
import zlib

import numpy as np

BASE = "https://cyberjapandata.gsi.go.jp/xyz/{}/{}/{}/{}.png"
AGENT = "ClickFactory-FreeCAD-Workbench (+https://github.com/tanutanu3pon/One-Click-Factory-Construction-FreeCAD-Workbench)"
SIZE = 256
EQUATOR = 2.0 * math.pi * 6378137.0             # タイルの座標での、赤道1周の長さ（m）
KEEP = 400                                      # 覚えておくタイルの数（FreeCADを閉じると消える）
SPACING = {"dem1a_png": 1, "dem5a_png": 5, "dem5b_png": 5, "dem5c_png": 5, "dem_png": 10}      # もとの測量の間隔（m）

_cache = {}
_lock = threading.Lock()


class TileError(Exception):
    """通信できない、または受け取ったデータが壊れている"""


# ---------------------------------------------------------------- 平面の座標 → 緯度・経度
class LocalPlane:
    """中心を (0, 0) とする平面（横メルカトル図法・GRS80）。x が東、y が北で、単位は m"""
    def __init__(self, lat, lon):
        flat = 298.257222101
        n = 1.0 / (2.0 * flat - 1.0)
        self.k = 2.0 * math.sqrt(n) / (1.0 + n)
        self.radius = 6378137.0 / (1.0 + n) * (1.0 + n ** 2 / 4.0 + n ** 4 / 64.0)
        self.alpha = (n / 2 - 2 * n ** 2 / 3 + 5 * n ** 3 / 16, 13 * n ** 2 / 48 - 3 * n ** 3 / 5, 61 * n ** 3 / 240)
        self.beta = (n / 2 - 2 * n ** 2 / 3 + 37 * n ** 3 / 96, n ** 2 / 48 + n ** 3 / 15, 17 * n ** 3 / 480)
        self.delta = (2 * n - 2 * n ** 2 / 3 - 2 * n ** 3, 7 * n ** 2 / 3 - 8 * n ** 3 / 5, 56 * n ** 3 / 15)
        self.lon = math.radians(lon)
        self.start = 0.0
        self.start = float(self.to_plane(lat, lon)[1])

    def to_plane(self, lat, lon):
        s = np.sin(np.radians(lat))
        t = np.sinh(np.arctanh(s) - self.k * np.arctanh(self.k * s))
        d = np.radians(lon) - self.lon
        xi, eta = np.arctan2(t, np.cos(d)), np.arctanh(np.sin(d) / np.sqrt(1.0 + t * t))
        y = xi + sum(a * np.sin(2 * j * xi) * np.cosh(2 * j * eta) for j, a in enumerate(self.alpha, 1))
        x = eta + sum(a * np.cos(2 * j * xi) * np.sinh(2 * j * eta) for j, a in enumerate(self.alpha, 1))
        return x * self.radius, y * self.radius - self.start

    def to_globe(self, x, y):
        xi, eta = (np.asarray(y, float) + self.start) / self.radius, np.asarray(x, float) / self.radius
        xi2 = xi - sum(b * np.sin(2 * j * xi) * np.cosh(2 * j * eta) for j, b in enumerate(self.beta, 1))
        eta2 = eta - sum(b * np.cos(2 * j * xi) * np.sinh(2 * j * eta) for j, b in enumerate(self.beta, 1))
        chi = np.arcsin(np.sin(xi2) / np.cosh(eta2))
        lat = chi + sum(d * np.sin(2 * j * chi) for j, d in enumerate(self.delta, 1))
        return np.degrees(lat), np.degrees(self.lon + np.arctan2(np.sinh(eta2), np.cos(xi2)))


# ---------------------------------------------------------------- PNG → 高さ
def read_png(data):
    """8ビットのPNGを (縦, 横, 3) の配列にする。色を少しも変えないよう、自前で読む"""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise TileError("PNG")
    pos, body, palette, head = 8, b"", None, None
    while pos + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"PLTE":
            palette = np.frombuffer(chunk, np.uint8).reshape(-1, 3)
        elif kind == b"IDAT":
            body += chunk
        elif kind == b"IEND":
            break
    if head is None or head[6] or head[3] not in (2, 3, 6) or (head[2] != 8 and head[3] != 3) or max(head[:2]) > 4096:
        raise TileError("PNG")
    w, h, depth, color = head[:4]
    step = {2: 3, 3: 1, 6: 4}[color]
    row = (w * step * depth + 7) // 8
    try:
        raw = np.frombuffer(zlib.decompress(body), np.uint8)
    except zlib.error as e:
        raise TileError(f"PNG: {e}")
    if len(raw) < (row + 1) * h or (color == 3 and palette is None):
        raise TileError("PNG")
    raw = raw[:(row + 1) * h].reshape(h, row + 1)
    out = np.zeros((h + 1, row), np.uint8)                   # 1行目の上に、0の行があるものとして計算する
    for y in range(h):
        way, line, up = raw[y, 0], raw[y, 1:], out[y]
        if way == 0:
            out[y + 1] = line
        elif way == 1:
            for c in range(step):
                out[y + 1, c::step] = np.cumsum(line[c::step], dtype=np.uint64) & 255
        elif way == 2:
            out[y + 1] = line + up
        elif way in (3, 4):
            line, up, now = line.tolist(), up.tolist(), [0] * row
            for i, v in enumerate(line):
                a, b = now[i - step] if i >= step else 0, up[i]
                if way == 3:
                    guess = (a + b) >> 1
                else:
                    c = up[i - step] if i >= step else 0
                    pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                    guess = a if pa <= pb and pa <= pc else b if pb <= pc else c
                now[i] = (v + guess) & 255
            out[y + 1] = now
        else:
            raise TileError("PNG")
    out = out[1:]
    if color == 3:
        index = out if depth == 8 else np.unpackbits(out, axis=1)[:, :w * depth].reshape(h, w, depth).dot(
            1 << np.arange(depth)[::-1])
        if index.max() >= len(palette):
            raise TileError("PNG")
        return palette[index]
    return out.reshape(h, w, step)[:, :, :3]


def heights_of(rgb):
    """公式の計算式で、色を高さ（m）に直す。データがない所は NaN"""
    rgb = rgb.astype(np.int64)
    x = rgb[..., 0] * 65536 + rgb[..., 1] * 256 + rgb[..., 2]
    h = np.where(x < 1 << 23, x, x - (1 << 24)) * 0.01
    return np.where(x == 1 << 23, np.nan, h)


# ---------------------------------------------------------------- 通信
def download(url):
    """タイルの中身。そのタイルがない（データがない）ときは None"""
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    for left in (1, 0):
        try:
            with urllib.request.urlopen(request, timeout=20) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if not left:
                raise TileError(f"HTTP {e.code}")
        except (OSError, ValueError) as e:
            if not left:
                raise TileError(str(e))


def tile(kind, z, x, y):
    key = (kind, z, x, y)
    with _lock:
        if key in _cache:
            return _cache[key]
    data = download(BASE.format(*key))
    grid = None
    if data is not None:
        grid = heights_of(read_png(data)).astype(np.float32)
        if grid.shape != (SIZE, SIZE):
            raise TileError("PNG")
    with _lock:
        while len(_cache) >= KEEP:
            _cache.pop(next(iter(_cache)))
        _cache[key] = grid
    return grid


def fetch(kind, z, wanted, step=None):
    """必要なタイルを、4つずつ並べて受け取る。step(終わった数, 全部の数) は進み具合の表示用"""
    out = {}
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
    try:
        jobs = {pool.submit(tile, kind, z, x, y): (x, y) for x, y in wanted}
        rest = set(jobs)
        while rest:
            done, rest = concurrent.futures.wait(rest, timeout=0.1, return_when=concurrent.futures.FIRST_COMPLETED)
            for job in done:
                out[jobs[job]] = job.result()
            if step:
                step(len(out), len(jobs))
    finally:
        for job in jobs:
            job.cancel()
        pool.shutdown(wait=False)
    return out


# ---------------------------------------------------------------- 高さを調べる
def pixel(lat, lon, z):
    """緯度・経度 → そのズームでの画素の位置（小数）"""
    n = SIZE * 2.0 ** z
    s = np.radians(lat)
    return (np.asarray(lon) + 180.0) / 360.0 * n, (1.0 - np.arcsinh(np.tan(s)) / math.pi) / 2.0 * n


def plan(lat, gap):
    """点の間隔 gap（m）に合う、データの種類とズームの組。くわしい物から順に並べる"""
    z = math.ceil(math.log2(EQUATOR * math.cos(math.radians(lat)) / SIZE / gap) - 1e-9)
    if z <= 14:
        return [("dem_png", max(z, 1))]
    rough = [("dem5a_png", 15), ("dem5b_png", 15), ("dem5c_png", 15), ("dem_png", 14)]
    return rough if z == 15 else [("dem1a_png", min(z, 17))] + rough


def sample(kind, z, lat, lon, step=None):
    """まわりの4つの画素から、なめらかに求める。データがない所は NaN"""
    px, py = pixel(lat, lon, z)
    x0, y0 = np.floor(px - 0.5).astype(np.int64), np.floor(py - 0.5).astype(np.int64)
    fx, fy = px - 0.5 - x0, py - 0.5 - y0
    gx, gy = np.stack([x0, x0 + 1, x0, x0 + 1]), np.stack([y0, y0, y0 + 1, y0 + 1])
    weight = np.stack([(1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy])
    keys, where = np.unique((gx // SIZE) * (1 << 32) + gy // SIZE, return_inverse=True)
    where = where.reshape(gx.shape)
    wanted = [(int(k >> 32), int(k & 0xFFFFFFFF)) for k in keys]
    got = fetch(kind, z, wanted, step)
    if all(v is None for v in got.values()):
        return np.full(np.shape(px), np.nan)
    empty = np.full((SIZE, SIZE), np.nan, np.float32)
    stack = np.stack([empty if got[k] is None else got[k] for k in wanted])
    value = stack[where, gy % SIZE, gx % SIZE].astype(float)
    good = np.isfinite(value)
    total = np.where(good, weight, 0.0).sum(0)
    with np.errstate(invalid="ignore", divide="ignore"):
        h = np.where(good, value * weight, 0.0).sum(0) / total
    return np.where(total >= 0.5 - 1e-9, h, np.nan)          # 半分以上が空なら、データなしとする


def heights(lat, lon, gap, step=None):
    """(高さの配列, {データの種類: 使った点の数})。高さが NaN の所は、海か、データがない所"""
    shape = np.shape(lat)
    lat, lon = np.ravel(lat), np.ravel(lon)
    out, used = np.full(lat.shape, np.nan), {}
    layers = plan(float(np.mean(lat)), gap)
    for i, (kind, z) in enumerate(layers):
        rest = np.flatnonzero(~np.isfinite(out))
        if not len(rest):
            break
        tell = (lambda n, all_, i=i: step((i + n / max(all_, 1)) / len(layers))) if step else None
        out[rest] = sample(kind, z, lat[rest], lon[rest], tell)
        count = int(np.isfinite(out[rest]).sum())
        if count:
            used[kind] = count
    return out.reshape(shape), used

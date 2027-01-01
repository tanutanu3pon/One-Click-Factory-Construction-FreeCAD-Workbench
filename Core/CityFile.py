# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/CityFile.py
"""PLATEAU（国土交通省の3D都市モデル）の CityGML を探して読む

ファイルは、公式の窓口（https://docs.plateauview.mlit.go.jp/）から、必要な地図の区画の分だけ受け取る。
ダウンロード済みの .gml や、市町村ごとの .zip も読める。点は (北, 東, 高さ) の m。
"""
import gzip
import hashlib
import io
import json
import math
import os
import re
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

from Core.ElevationTiles import AGENT

API = "https://api.plateauview.mlit.go.jp/datacatalog/citygml/r:{:.6f},{:.6f},{:.6f},{:.6f}?types={}"
SAMPLE_CITY = "13999"                           # 形を見せるための、見本の町
ROOF, WALL, GROUND, OTHER, ROAD, LAND = range(6)
SURFACE = {"RoofSurface": ROOF, "WallSurface": WALL, "GroundSurface": GROUND, "OuterFloorSurface": OTHER, "OuterCeilingSurface": OTHER, "ClosureSurface": None, "Window": OTHER, "Door": OTHER,
           "InteriorWallSurface": None, "CeilingSurface": None, "FloorSurface": None}
NAME = re.compile(r"(?:^|[/\\])(\d{6,10})_(bldg|tran|dem|brid)_[^/\\]*\.gml$", re.I)


class CityError(Exception):
    """reason は offline / server / none / not_citygml のどれか"""
    def __init__(self, reason, note=""):
        super().__init__(note or reason)
        self.reason = reason


class Source:
    """1つのファイル。kind は bldg・tran・dem・brid。opener() で開く"""
    def __init__(self, kind, name, opener, size=0):
        self.kind, self.name, self.open, self.size = kind, name, opener, size


class Building:
    """faces = {細かさ: [(種類, [外の輪, 穴, ...]), ...]}、foot = 外形の輪"""
    def __init__(self, key, kind):
        self.key, self.kind, self.name, self.height, self.floors = key, kind, "", None, None
        self.faces, self.foot = {}, []


# ---------------------------------------------------------------- 場所と地図の区画
def around(lat, lon, far):
    """中心から far m の四角: (南, 西, 北, 東)"""
    dy = far / 111000.0
    dx = far / (111320.0 * math.cos(math.radians(lat)))
    return lat - dy, lon - dx, lat + dy, lon + dx


def mesh_box(code):
    """地域メッシュの番号（6けた以上）→ (南, 西, 北, 東)"""
    lat, lon = int(code[:2]) / 1.5, int(code[2:4]) + 100.0
    lat, lon, h, w = lat + int(code[4]) / 12.0, lon + int(code[5]) / 8.0, 1 / 12.0, 1 / 8.0
    if len(code) >= 8:
        lat, lon, h, w = lat + int(code[6]) / 120.0, lon + int(code[7]) / 80.0, 1 / 120.0, 1 / 80.0
    for c in code[8:]:                          # 2分の1ずつ: 1 = 南西、2 = 南東、3 = 北西、4 = 北東
        h, w = h / 2, w / 2
        lat, lon = lat + h * (c in "34"), lon + w * (c in "24")
    return lat, lon, lat + h, lon + w


def touch(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


# ---------------------------------------------------------------- 受け取る
def _get(url, limit=60):
    ask = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Encoding": "gzip"})
    return urllib.request.urlopen(ask, timeout=limit)


def _keep(url):
    return os.path.join(tempfile.gettempdir(), "ClickFactory_PLATEAU", hashlib.sha1(url.encode()).hexdigest()[:16] + ".gml.gz")


def download(url, step=None, size=0):
    """受け取って、一時フォルダにしまう。次からは、しまった物を使う。戻り値: ファイルの場所"""
    path = _keep(url)
    if os.path.isfile(path):
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part = path + ".part"
    try:
        with _get(url, 120) as r, open(part, "wb") as raw:
            packed = (r.headers.get("Content-Encoding") or "").lower() == "gzip"
            whole, done = int(r.headers.get("Content-Length") or 0) or size, 0
            out = raw if packed else gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=1)
            while True:
                block = r.read(1 << 20)
                if not block:
                    break
                out.write(block)
                done += len(block)
                if step:
                    step(min(1.0, done / whole) if whole else 0.5)
            if out is not raw:
                out.close()
        os.replace(part, path)
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise CityError("offline", str(e))
    return path


def search(box, kinds):
    """範囲に重なるファイルを、公式の窓口で調べる"""
    url = API.format(box[1], box[0], box[3], box[2], ",".join(kinds))
    try:
        with _get(url) as r:
            raw = r.read()
            if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                raw = gzip.decompress(raw)
        answer = json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise CityError("none" if e.code == 404 else "server", f"HTTP {e.code}")
    except (urllib.error.URLError, OSError) as e:
        raise CityError("offline", str(e))
    except ValueError as e:
        raise CityError("server", str(e))
    return from_answer(answer, box, kinds), sorted({c.get("cityName") or "" for c in answer.get("cities") or []} - {""})


def from_answer(answer, box, kinds):
    out = []
    for city in answer.get("cities") or []:
        if str(city.get("cityCode")) == SAMPLE_CITY:
            continue
        for kind in kinds:
            for f in (city.get("files") or {}).get(kind) or []:
                code, url = str(f.get("code") or ""), str(f.get("url") or "")
                if not url.startswith("https://") or (re.fullmatch(r"\d{6,10}", code) and not touch(mesh_box(code), box)):
                    continue
                size = int(f.get("fileSize") or 0)
                out.append(Source(kind, url.rsplit("/", 1)[-1], lambda step=None, u=url, n=size: gzip.open(download(u, step, n), "rb"), size))
    return out


def local(path, box, kinds):
    """手元の .gml（となりの区画も探す）か、.zip の中から、範囲に重なるファイルを選ぶ"""
    found = []
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            names = [(i.filename, i.file_size) for i in z.infolist()]

        def _from_zip(name):
            return lambda step=None: io.BytesIO(zipfile.ZipFile(path).read(name))
        found = [(n, size, _from_zip(n)) for n, size in names]
    else:
        home = os.path.dirname(os.path.abspath(path))
        root = os.path.dirname(home) if os.path.basename(home).lower() in ("bldg", "tran", "dem", "brid") else None
        for folder in [os.path.join(root, k) for k in kinds] if root else [home]:
            if os.path.isdir(folder):
                for n in sorted(os.listdir(folder)):
                    full = os.path.join(folder, n)
                    found.append((full, os.path.getsize(full) if os.path.isfile(full) else 0, lambda step=None, f=full: open(f, "rb")))
    out = []
    for name, size, opener in found:
        m = NAME.search(name)
        if m and m.group(2).lower() in kinds and (box is None or touch(mesh_box(m.group(1)), box)):
            out.append(Source(m.group(2).lower(), os.path.basename(name.replace("\\", "/")), opener, size))
    if not out and not path.lower().endswith(".zip"):           # 名前が決まりどおりでないファイル
        out.append(Source("bldg", os.path.basename(path), lambda step=None: open(path, "rb"), os.path.getsize(path)))
    return out


def middle(path):
    """手元のファイルの、まん中の (緯度, 経度)。分からなければ None"""
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            codes = [m.group(1) for m in (NAME.search(n) for n in z.namelist()) if m and m.group(2).lower() == "bldg"]
        if not codes:
            return None
        boxes = np.array([mesh_box(c) for c in codes])
        b = boxes[np.argmin(np.hypot(*(boxes[:, :2] - np.median(boxes[:, :2], axis=0)).T))]
        return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    with open(path, "rb") as f:
        head = f.read(40000).decode("utf-8", "ignore")
    v = [re.search(rf"<gml:{n}Corner[^>]*>\s*([-\d.]+)\s+([-\d.]+)", head) for n in ("lower", "upper")]
    if all(v):
        a, b = ([float(x) for x in m.groups()] for m in v)
        if 20 <= a[0] <= 46 and 122 <= a[1] <= 154.5:
            return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    return None


# ---------------------------------------------------------------- CityGML を読む
def _tag(e):
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def _ring(e):
    for p in e.iter():
        if _tag(p) == "posList":
            v = np.array((p.text or "").split(), float)
            return v[:len(v) // 3 * 3].reshape(-1, 3)
    v = [[float(x) for x in (p.text or "").split()] for p in e.iter() if _tag(p) == "pos"]
    return np.array(v, float).reshape(-1, 3)


def _polygon(e):
    """[外の輪, 穴, ...]（緯度, 経度, 高さ）。終わりの点（始まりと同じ点）は除く"""
    out = []
    for c in e:
        if _tag(c) in ("exterior", "interior"):
            r = _ring(c)
            if len(r) > 1 and np.allclose(r[0], r[-1], atol=1e-12):
                r = r[:-1]
            if len(r) >= 3:
                out.append(r)
            elif _tag(c) == "exterior":
                return None
    return out or None


def _level(tag):
    m = re.match(r"lod(\d)", tag)
    return int(m.group(1)) if m else None


def _collect(e, item, kind, level):
    """建物の中を順にたどって、面を集める"""
    tag = _tag(e)
    if tag in SURFACE:
        kind = SURFACE[tag]
        if kind is None:
            return
    elif tag in ("interiorRoom", "interiorFurniture", "interiorBuildingInstallation", "address", "Appearance"):
        return
    elif tag == "Polygon":
        if level is not None:
            rings = _polygon(e)
            if rings:
                if level == 0:
                    item.foot.append(rings)
                else:
                    item.faces.setdefault(level, []).append((kind, rings))
        return
    found = _level(tag)
    level = found if found is not None else level
    for c in e:
        _collect(c, item, kind, level)


def _first(e):
    for p in e.iter():
        if _tag(p) in ("posList", "pos", "lowerCorner") and p.text:
            v = p.text.split(None, 2)
            return float(v[0]), float(v[1])
    return None


def _inside(p, box):
    return p is not None and box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3]


def parse(stream, box, step=None):
    """stream を少しずつ読み、box（南, 西, 北, 東）に入る物だけを返す: (建物と橋と道路の一覧, 地形の三角形の表)"""
    items, land, path, count = [], [], [], 0
    size = 0
    try:
        for event, e in ET.iterparse(stream, ("start", "end")):
            tag = _tag(e)
            if event == "start":
                if not path and tag != "CityModel":
                    raise CityError("not_citygml")
                path.append(tag)
                continue
            path.pop()
            if tag == "Triangle":                       # 地形。とても多いので、1つずつ片づける
                r = _ring(e)
                if len(r) >= 3 and _inside(r[:3].mean(0), box):
                    land.append(r[:3])
                e.clear()
            elif tag == "trianglePatches":
                e.clear()
            elif tag == "cityObjectMember":
                for c in e:
                    kind = _tag(c)
                    if kind in ("Building", "Bridge", "Road") and _inside(_first(c), box):
                        item = Building(next((v for k, v in c.attrib.items() if k.endswith("}id")), ""), kind)
                        for d in c:
                            name = _tag(d)
                            if name == "name" and d.text and not item.name:
                                item.name = d.text.strip()
                            elif name == "measuredHeight":
                                item.height = _number(d.text)
                            elif name == "storeysAboveGround":
                                item.floors = _number(d.text)
                        _collect(c, item, ROAD if kind == "Road" else OTHER, None)
                        if item.faces or item.foot:
                            items.append(item)
                e.clear()
                count += 1
                if step and count % 50 == 0:
                    size += 1
                    step(size)
    except ET.ParseError as e:
        raise CityError("not_citygml", str(e))
    return items, np.array(land, float).reshape(-1, 3, 3)


def _number(text):
    try:
        v = float(text)
        return v if 0 < v < 2000 else None              # 9999 は「不明」のしるし
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- 三角形にする
def _cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _flat(rings):
    """いちばん広く見える向きの平面に写す。戻り値: 輪ごとの2次元の点"""
    r = rings[0]
    q = np.roll(r, -1, 0)
    n = np.array([((r[:, 1] - q[:, 1]) * (r[:, 2] + q[:, 2])).sum(), ((r[:, 2] - q[:, 2]) * (r[:, 0] + q[:, 0])).sum(), ((r[:, 0] - q[:, 0]) * (r[:, 1] + q[:, 1])).sum()])
    k = int(np.argmax(np.abs(n)))
    axes = [(1, 2), (2, 0), (0, 1)][k]
    if n[k] < 0:
        axes = axes[::-1]
    return [x[:, axes].tolist() for x in rings]


def triangles(rings):
    """穴もある多角形を三角形に分ける（耳を切り落とす方法）。番号は、輪を順につないだ並び"""
    if len(rings) == 1 and len(rings[0]) == 3:
        return [(0, 1, 2)]
    flat = _flat(rings)
    spots = [p for r in flat for p in r]
    base, loops = 0, []
    for r in flat:
        loops.append(list(range(base, base + len(r))))
        base += len(r)
    chain = loops[0]
    for hole in sorted(loops[1:], key=lambda h: -max(spots[i][0] for i in h)):      # 穴を、外の輪に橋でつなぐ
        area = sum(spots[a][0] * spots[b][1] - spots[b][0] * spots[a][1] for a, b in zip(hole, hole[1:] + hole[:1]))
        if area > 0:
            hole = hole[::-1]
        k = max(range(len(hole)), key=lambda i: spots[hole[i]][0])
        hole = hole[k:] + hole[:k]
        h = spots[hole[0]]

        def _clear(j):
            p = spots[chain[j]]
            for a, b in list(zip(chain, chain[1:] + chain[:1])) + list(zip(hole, hole[1:] + hole[:1])):
                if chain[j] in (a, b) or hole[0] in (a, b):
                    continue
                a, b = spots[a], spots[b]
                if _cross(h, p, a) * _cross(h, p, b) < 0 and _cross(a, b, h) * _cross(a, b, p) < 0:
                    return False
            return True
        order = sorted(range(len(chain)), key=lambda j: math.dist(spots[chain[j]], h))
        j = next((i for i in order if _clear(i)), order[0])
        chain = chain[:j + 1] + hole + [hole[0]] + chain[j:]
    out, guard = [], 0
    while len(chain) > 3 and guard < 2:
        cut = False
        n = len(chain)
        for strict in (True, False):
            for i in range(n):
                a, b, c = chain[i - 1], chain[i], chain[(i + 1) % n]
                turn = _cross(spots[a], spots[b], spots[c])
                if turn < -1e-9 or (strict and turn <= 1e-9):
                    continue
                if turn > 1e-9 and any(spots[q] not in (spots[a], spots[b], spots[c]) and _cross(spots[a], spots[b], spots[q]) >= -1e-9 and _cross(spots[b], spots[c], spots[q]) >= -1e-9
                                       and _cross(spots[c], spots[a], spots[q]) >= -1e-9 for q in chain):
                    continue
                if turn > 1e-9:
                    out.append((a, b, c))
                chain.pop(i)
                cut = True
                break
            if cut:
                break
        if not cut:                                 # 線が交わっている形は、残りを扇の形に分ける
            guard = 2
    out += [(chain[0], chain[i], chain[i + 1]) for i in range(1, len(chain) - 1)]
    return out


def facing(points, faces):
    """三角形の、上向きの度合い（-1～1）。points は (北, 東, 高さ)"""
    p = points[:, [1, 0, 2]]
    n = np.cross(p[faces[:, 1]] - p[faces[:, 0]], p[faces[:, 2]] - p[faces[:, 0]])
    return n[:, 2] / np.maximum(np.linalg.norm(n, axis=1), 1e-12)


def mesh_of(items, level, place):
    """建物などを1つの表にまとめる。level = 使う細かさの上限、place = (緯度, 経度) → (北, 東)

    戻り値: (点, 三角形, 三角形ごとの種類, 三角形ごとの持ち主の番号)
    """
    rings, faces, kinds, owner, base = [], [], [], [], 0
    for number, item in enumerate(items):
        have = [n for n in item.faces if n <= level] or list(item.faces)
        if not have:
            continue
        for kind, polygon in item.faces[max(have) if min(have) <= level else min(have)]:
            t = triangles(_scaled(polygon))
            rings += polygon
            faces += [(a + base, b + base, c + base) for a, b, c in t]
            kinds += [kind] * len(t)
            owner += [number] * len(t)
            base += sum(len(r) for r in polygon)
    if not faces:
        return np.zeros((0, 3)), np.zeros((0, 3), int), np.zeros(0, int), np.zeros(0, int)
    p = np.concatenate(rings)
    north, east = place(p[:, 0], p[:, 1])
    points, faces, kinds = np.stack([north, east, p[:, 2]], 1), np.array(faces), np.array(kinds)
    return points, faces, kinds, np.array(owner)


def _scaled(polygon):
    """緯度・経度を、m に近い大きさにする（三角形に分けるときだけ使う）"""
    o = polygon[0][0]
    k = np.array([111000.0, 111320.0 * math.cos(math.radians(o[0])), 1.0]) if abs(o[0]) <= 90 else np.ones(3)
    return [(r - o)[:, [1, 0, 2]] * k[[1, 0, 2]] for r in polygon]

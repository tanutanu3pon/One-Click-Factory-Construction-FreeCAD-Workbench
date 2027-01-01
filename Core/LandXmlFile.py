# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/LandXmlFile.py
"""LandXML 1.2 と J-LandXML（3次元設計データ交換標準）を読む。長さは m、点は (北, 東, 高さ)"""
import math
import re
import xml.etree.ElementTree as ET

import numpy as np

UNITS = {"meter": 1.0, "millimeter": 0.001, "centimeter": 0.01, "kilometer": 1000.0, "foot": 0.3048, "ussurveyfoot": 1200.0 / 3937.0, "inch": 0.0254}
STEP = 0.5                                      # クロソイドと円を点にする間隔（m）


class LandXmlError(ValueError):
    """reason は not_landxml / empty のどれか"""
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def _tag(e):
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def _kids(e, *names):
    return [c for c in e if _tag(c) in names]


def _kid(e, name):
    return next((c for c in e if _tag(c) == name), None)


def _all(e, *names):
    return [c for c in e.iter() if _tag(c) in names]


def _num(text, other=None):
    try:
        v = float(str(text).strip())
        return v if math.isfinite(v) else other
    except (TypeError, ValueError):
        return other


def _list(e):
    return [float(v) for v in re.split(r"[\s,]+", (e.text or "").strip()) if v] if e is not None else []


class Surface:
    def __init__(self, name, kind, points, faces):
        self.name, self.kind, self.points, self.faces = name, kind, points, faces


class Section:
    """横断面。shapes = [(名前, 説明, 左右, 閉じた形か, [(中心からの離れ, 高さ), ...]), ...]、ground = [[(離れ, 高さ), ...], ...]"""
    def __init__(self, sta, name, shapes, ground):
        self.sta, self.name, self.shapes, self.ground = sta, name, shapes, ground


class Alignment:
    def __init__(self, name, start):
        self.name, self.start = name, start
        self.parts = []                         # [("line", 点の表) / ("arc", 点の表) / ("spiral", 点の表), ...]
        self.xy, self.way, self.s = np.zeros((0, 2)), np.zeros(0), np.zeros(0)
        self.pvi, self.ground, self.sections, self.jumps = [], [], [], []

    @property
    def length(self):
        return float(self.s[-1]) if len(self.s) else 0.0

    def finish(self):
        """区間をつないで、距離と向きの表を作る。点は (東, 北)、向きは東から左回り"""
        xy, way = [], []
        for _kind, points, turn in self.parts:
            for p, a in zip(points, turn):
                if xy and math.dist(xy[-1], p) < 1e-6:
                    way[-1] = math.atan2(math.sin(way[-1]) + math.sin(a), math.cos(way[-1]) + math.cos(a))
                    continue
                xy.append((float(p[0]), float(p[1])))
                way.append(float(a))
        self.xy = np.array(xy).reshape(-1, 2)
        self.way = np.unwrap(np.array(way)) if way else np.zeros(0)
        gaps = np.hypot(*np.diff(self.xy, axis=0).T) if len(xy) > 1 else np.zeros(0)
        self.s = np.concatenate([[0.0], np.cumsum(gaps)]) if len(xy) else np.zeros(0)

    def spot(self, sta, off=0.0):
        """累加距離と、中心からの離れ（右が正）→ (北, 東)。線の外は、端の向きにまっすぐ延ばす"""
        d = sta - self.start
        x, y, a = (float(np.interp(d, self.s, v)) for v in (self.xy[:, 0], self.xy[:, 1], self.way))
        over = d - min(max(d, 0.0), self.length)
        x, y = x + over * math.cos(a), y + over * math.sin(a)
        return y - off * math.cos(a), x + off * math.sin(a)

    def height(self, sta):
        """計画の高さ。縦断の範囲の外なら None"""
        p = self.pvi
        if not p or sta < p[0][0] - 1e-6 or sta > p[-1][0] + 1e-6:
            return None
        for i in range(1, len(p) - 1):
            v, z, before, after = p[i]
            if before + after > 0 and v - before <= sta <= v + after:
                g1, g2 = (z - p[i - 1][1]) / (v - p[i - 1][0]), (p[i + 1][1] - z) / (p[i + 1][0] - v)
                e = (g2 - g1) * before * after / (2 * (before + after))
                if sta <= v:
                    return z + g1 * (sta - v) + (e * ((sta - v + before) / before) ** 2 if before else 0.0)
                return z + g2 * (sta - v) + (e * ((v + after - sta) / after) ** 2 if after else 0.0)
        return float(np.interp(sta, [q[0] for q in p], [q[1] for q in p]))

    def ground_height(self, sta):
        g = self.ground
        return float(np.interp(sta, [q[0] for q in g], [q[1] for q in g])) if g and g[0][0] <= sta <= g[-1][0] else None

    def chain(self, sta):
        """累加距離 → 測点の距離（ブレーキを入れた、ふだん使う数字）"""
        out = sta
        for inside, ahead in self.jumps:
            if sta >= inside - 1e-6:
                out = ahead + sta - inside
        return out


class Data:
    def __init__(self):
        self.surfaces, self.alignments, self.points, self.system, self.notes = [], [], [], "", set()


# ---------------------------------------------------------------- 平面線形
def _spiral(a, b, length, r0, r1, left):
    """クロソイド。曲がり具合を少しずつ変えて点を並べ、始点と終点に合わせる。戻り値: (点, 向き, 合わせた倍率)"""
    n = max(8, int(math.ceil(length / STEP)))
    k0, k1 = (0.0 if r is None or r == 0 else left / r for r in (r0, r1))
    s = np.linspace(0, length, n + 1)
    turn = k0 * s + (k1 - k0) * s * s / (2 * length)
    mid = (s[1:] + s[:-1]) / 2
    half = k0 * mid + (k1 - k0) * mid * mid / (2 * length)
    h = length / n                                # シンプソンの公式で積分する
    dx = h / 6 * (np.cos(turn[:-1]) + 4 * np.cos(half) + np.cos(turn[1:]))
    dy = h / 6 * (np.sin(turn[:-1]) + 4 * np.sin(half) + np.sin(turn[1:]))
    p = np.stack([np.concatenate([[0], np.cumsum(dx)]), np.concatenate([[0], np.cumsum(dy)])], 1)
    want, got = complex(b[0] - a[0], b[1] - a[1]), complex(*p[-1])
    fix = want / got
    z = (p[:, 0] + 1j * p[:, 1]) * fix
    return np.stack([a[0] + z.real, a[1] + z.imag], 1), turn + math.atan2(fix.imag, fix.real), abs(fix)


def _arc(a, c, b, left):
    r = (math.dist(a, c) + math.dist(b, c)) / 2
    t0, t1 = math.atan2(a[1] - c[1], a[0] - c[0]), math.atan2(b[1] - c[1], b[0] - c[0])
    swing = (t1 - t0) % (2 * math.pi) if left > 0 else -((t0 - t1) % (2 * math.pi))
    n = max(8, int(math.ceil(abs(swing) * r / STEP)))
    t = t0 + swing * np.linspace(0, 1, n + 1)
    return np.stack([c[0] + r * np.cos(t), c[1] + r * np.sin(t)], 1), t + math.copysign(math.pi / 2, swing)


def _line(points):
    p = np.asarray(points, float)
    d = np.diff(p, axis=0)
    way = np.arctan2(d[:, 1], d[:, 0])
    return p, np.concatenate([way[:1], way])


def _alignment(e, k, named, notes):
    start = _num(e.get("staStart"), 0.0) * k
    out = Alignment(e.get("name") or "", start)

    def _at(node):
        """点の (東, 北)。ほかの所の点を名前で指していることもある"""
        if node is None:
            return None
        v = _list(node)
        if len(v) >= 2:
            return v[1] * k, v[0] * k
        p = named.get(node.get("pntRef"))
        return (p[1], p[0]) if p else None
    geometry = _kid(e, "CoordGeom")
    for g in (geometry if geometry is not None else ()):
        kind = _tag(g)
        a, b = _at(_kid(g, "Start")), _at(_kid(g, "End"))
        left = -1.0 if (g.get("rot") or "").lower() == "cw" else 1.0
        if kind in ("Line", "Curve", "Spiral") and (a is None or b is None):
            notes.add("geometry")
            continue
        if kind in ("Line", "Curve", "Spiral") and math.dist(a, b) < 1e-6:
            continue
        if kind == "Line":
            out.parts.append(("line", *_line([a, b])))
        elif kind == "Curve" and _at(_kid(g, "Center")):
            out.parts.append(("arc", *_arc(a, _at(_kid(g, "Center")), b, left)))
        elif kind == "Spiral":
            size = (_num(g.get("length")) or 0.0) * k or math.dist(a, b)
            radii = [(_num(g.get(n)) or 0.0) * k or None for n in ("radiusStart", "radiusEnd")]
            points, way, fix = _spiral(a, b, size, radii[0], radii[1], left)
            if abs(fix - 1) > 0.002 or (g.get("spiType") or "clothoid").lower() != "clothoid":
                notes.add("spiral")
            out.parts.append(("spiral", points, way))
        elif kind in ("IrregularLine", "Chain"):
            flat = _kid(g, "PntList2D") if _kid(g, "PntList2D") is not None else _kid(g, "PntList3D")
            v, wide = _list(flat), 3 if flat is not None and _tag(flat) == "PntList3D" else 2
            p = [(v[i + 1] * k, v[i] * k) for i in range(0, len(v) - wide + 1, wide)]
            p = [q for i, q in enumerate(p) if i == 0 or math.dist(q, p[i - 1]) > 1e-6]
            if len(p) > 1:
                out.parts.append(("line", *_line(p)))
        elif kind not in ("Feature",):
            notes.add("geometry")
    out.finish()
    for q in _kids(e, "StaEquation"):
        inside, ahead = _num(q.get("staInternal")), _num(q.get("staAhead"))
        if inside is not None and ahead is not None:
            out.jumps.append((inside * k, ahead * k))
    out.jumps.sort()
    profiles = _all(e, "ProfAlign")
    for q in (profiles[0] if profiles else ()):
        v = _list(q)
        if len(v) >= 2 and _tag(q) in ("PVI", "ParaCurve", "UnsymParaCurve", "CircCurve"):
            whole = (_num(q.get("length")) or 0.0) * k / 2
            before, after = ((_num(q.get(n)) or 0.0) * k for n in ("lengthIn", "lengthOut")) if _tag(q) == "UnsymParaCurve" else (whole, whole)
            out.pvi.append((v[0] * k, v[1] * k, before, after))
    out.pvi.sort()
    out.pvi = [q for i, q in enumerate(out.pvi) if i == 0 or q[0] - out.pvi[i - 1][0] > 1e-6]
    grounds = _all(e, "ProfSurf")
    for q in (_kids(grounds[0], "PntList2D") if grounds else ()):
        v = _list(q)
        out.ground += [(v[i] * k, v[i + 1] * k) for i in range(0, len(v) - 1, 2)]
    out.ground.sort()
    for q in _all(e, "CrossSect"):
        sta = _num(q.get("sta"))
        if sta is not None and len(out.s):
            out.sections.append(_section(q, sta * k, k, out))
    out.sections.sort(key=lambda c: c.sta)
    return out


def _property(e, label):
    for f in _kids(e, "Feature"):
        for p in _kids(f, "Property"):
            if p.get("label") == label:
                return p.get("value")
    return None


def _section(e, sta, k, line):
    plan = line.height(sta) or 0.0
    move = (_num(_property(e, "clOffset"), 0.0) * k, plan + _num(_property(e, "fhOffset"), 0.0) * k)
    shapes, ground = [], []
    for s in _kids(e, "DesignCrossSectSurf"):
        tall = (_property(s, "heightType") or s.get("heightType") or "") == "fhOffset"
        points, now = [], move
        for q in _kids(s, "CrossSectPnt"):
            v = _list(q)
            if len(v) < 2:
                continue
            if q.get("dataFormat") == "SlopeDistance":              # 勾配（％）と水平の距離
                now = now[0] + v[1] * k, now[1] + v[0] / 100 * abs(v[1]) * k
            else:
                now = v[0] * k, v[1] * k + (plan if tall else 0.0)
            points.append(now)
        if len(points) > 1:
            shapes.append((s.get("name") or "", s.get("desc") or "", s.get("side") or "", (s.get("closedArea") or "").lower() == "true", points))
    for s in _kids(e, "CrossSectSurf"):
        for q in _kids(s, "PntList2D"):
            v = _list(q)
            points = [(v[i] * k, v[i + 1] * k) for i in range(0, len(v) - 1, 2)]
            if len(points) > 1:
                ground.append(points)
    return Section(sta, e.get("name") or "", shapes, ground)


# ---------------------------------------------------------------- 面
def _surface(e, k):
    body = _kid(e, "Definition")
    points, ids, faces = [], {}, []
    for p in (_all(body, "P") if body is not None else ()):
        if p.get("id") is None:
            continue
        v = _list(p)
        if len(v) >= 2:
            ids[p.get("id")] = len(points)
            points.append((v[0] * k, v[1] * k, v[2] * k if len(v) > 2 else 0.0))
    for f in (_all(body, "F") if body is not None else ()):
        if f.get("i") == "1":                   # 見えない面
            continue
        n = [ids.get(v) for v in (f.text or "").split()]
        if len(n) >= 3 and None not in n:
            faces += [(n[0], n[i], n[i + 1]) for i in range(1, len(n) - 1)]
    if not points:                              # 点だけの面
        for q in _all(e, "PntList3D"):
            v = _list(q)
            points += [(v[i] * k, v[i + 1] * k, v[i + 2] * k) for i in range(0, len(v) - 2, 3)]
    p, t = np.array(points, float).reshape(-1, 3), np.array(faces, np.int64).reshape(-1, 3)
    if len(t):                                  # 上向きにそろえ、つぶれた三角形を除く
        a, b, c = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
        n = np.cross(b - a, c - a)
        t = t[np.linalg.norm(n, axis=1) > 1e-9]
        n = n[np.linalg.norm(n, axis=1) > 1e-9]
        t[n[:, 2] > 0] = t[n[:, 2] > 0][:, [0, 2, 1]]       # (北, 東) の順なので、図面では裏返しになる
    return Surface(e.get("name") or "", e.get("desc") or "", p, t)


def _parse(path):
    try:
        return ET.parse(path).getroot()
    except (ET.ParseError, ValueError, LookupError):
        with open(path, "rb") as f:                 # Shift_JIS など、標準の読み方ではだめな文字の組
            raw = f.read()
        found = re.match(rb"\s*<\?xml[^>]*encoding=[\"']([\w.-]+)[\"'][^>]*\?>", raw)
        for code in ([found.group(1).decode("ascii")] if found else []) + ["cp932", "utf-8-sig"]:
            try:
                return ET.fromstring(re.sub(r"^\ufeff?\s*<\?xml[^>]*\?>", "", raw.decode("cp932" if code.lower() in ("shift_jis", "shift-jis", "sjis") else code)))
            except (UnicodeDecodeError, LookupError, ET.ParseError):
                continue
        raise


def read(path, step=None):
    root = _parse(path)
    if _tag(root) != "LandXML":
        raise LandXmlError("not_landxml")
    if step:
        step(35)
    data, k = Data(), 1.0
    for u in _all(root, "Metric", "Imperial"):
        k = UNITS.get((u.get("linearUnit") or "meter").lower(), 1.0)
    for c in _kids(root, "CoordinateSystem"):
        data.system = " ".join(v for v in (c.get("horizontalDatum"), c.get("horizontalCoordinateSystemName") or c.get("desc"), c.get("verticalDatum")) if v)
    named = {}
    for c in _all(root, "CgPoint"):
        v = _list(c)
        if len(v) >= 2:
            p = (v[0] * k, v[1] * k, v[2] * k if len(v) > 2 else None)
            name = c.get("name") or ""
            named[name] = p
            data.points.append((name, *p))
    surfaces = _all(root, "Surface")
    for i, e in enumerate(surfaces):
        s = _surface(e, k)
        if len(s.points):
            data.surfaces.append(s)
        if step:
            step(35 + 45 * (i + 1) / len(surfaces))
    for e in _all(root, "Alignment"):
        line = _alignment(e, k, named, data.notes)
        if len(line.s) > 1:
            data.alignments.append(line)
    if not (data.surfaces or data.alignments or data.points):
        raise LandXmlError("empty")
    return data


# ---------------------------------------------------------------- 横断面をつないだ面
def _bridge(a, b):
    """点の数が違う2本の折れ線の間を、三角形でうめる。a, b は、それぞれの点の長さの割合"""
    i = j = 0
    out = []
    while i < len(a) - 1 or j < len(b) - 1:
        if j == len(b) - 1 or (i < len(a) - 1 and a[i + 1] <= b[j + 1]):
            out.append((i, len(a) + j, i + 1))
            i += 1
        else:
            out.append((i, len(a) + j, len(a) + j + 1))
            j += 1
    return out


def _share(points):
    d = [0.0]
    for p, q in zip(points, points[1:]):
        d.append(d[-1] + math.dist(p, q))
    return [v / max(d[-1], 1e-9) for v in d]


def skins(line, pitch=2.0):
    """設計の横断面を、線形に沿ってつないだ面: {説明か名前: (点の表, 三角形の表)}"""
    out = {}

    def _keys(section):
        seen, made = {}, {}
        for name, note, side, closed, points in section.shapes:
            if closed:                          # 数量を出すための、閉じた形は使わない
                continue
            key = (name, note, side)
            seen[key] = seen.get(key, 0) + 1
            made[key + (seen[key],)] = points
        return made
    for c0, c1 in zip(line.sections, line.sections[1:]):
        gap = c1.sta - c0.sta
        if gap < 1e-4:
            continue
        m0, m1 = _keys(c0), _keys(c1)
        for key in m0:
            if key not in m1:
                continue
            a, b = m0[key], m1[key]
            points, faces = out.setdefault(key[1] or key[0] or "Design", ([], []))
            base = len(points)
            if len(a) == len(b):
                n = max(1, int(math.ceil(gap / pitch)))
                h0, h1 = line.height(c0.sta), line.height(c1.sta)
                for i in range(n + 1):
                    u, sta = i / n, c0.sta + gap * i / n
                    h = line.height(sta)
                    bend = h - (h0 * (1 - u) + h1 * u) if None not in (h, h0, h1) else 0.0      # 縦断の曲線の分
                    for (x0, z0), (x1, z1) in zip(a, b):
                        points.append((*line.spot(sta, x0 * (1 - u) + x1 * u), z0 * (1 - u) + z1 * u + bend))
                w = len(a)
                for i in range(n):
                    for j in range(w - 1):
                        p = base + i * w + j
                        faces += [(p, p + w, p + 1), (p + 1, p + w, p + w + 1)]
            else:
                points += [(*line.spot(c0.sta, x), z) for x, z in a] + [(*line.spot(c1.sta, x), z) for x, z in b]
                faces += [tuple(base + q for q in f) for f in _bridge(_share(a), _share(b))]
    made = {}
    for key, (points, faces) in out.items():
        p, t = np.array(points, float), np.array(faces, np.int64)
        n = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
        t, n = t[np.linalg.norm(n, axis=1) > 1e-9], n[np.linalg.norm(n, axis=1) > 1e-9]
        t[n[:, 2] > 0] = t[n[:, 2] > 0][:, [0, 2, 1]]
        if len(t):
            made[key] = (p, t)
    return made

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/BatterBoard.py
"""丁張りの計算（FreeCAD には依存しない）。道路の中心線・計画高・現況高から、法面の端と、丁張りの杭・貫板を決める

長さは m。横の位置は、中心から外側への距離。side = 1 が左、-1 が右（進む方向に向かって）。
切土: 現況が計画より高い。路肩の外（側溝の幅の外）から、上へ 1:n で法面を立ち上げる。端は「法肩」
盛土: 現況が計画より低い。路肩から、下へ 1:n で法面を下ろす。端は「法尻」
丁張り: 法面の端の外側に杭を2本打ち、水平の貫板を付ける。貫板と法面の延長が交わる所に印を付け、そこから斜めの貫板を法面に合わせる
"""
import math

import numpy as np

CUT, FILL, FLAT = "cut", "fill", "flat"
FAR = 80.0                      # 法面の端を探す範囲


class BoardError(ValueError):
    pass


class Center:
    """中心線。距離から、位置と向きを出す。points = [(x, y, z), ...]、marks = 向き（なめらかな所）か None（折れ点）"""
    def __init__(self, points, marks, closed=False):
        if closed:
            points, marks = points + points[:1], marks + marks[:1]
        self.points, self.marks, self.closed = points, marks, closed
        self.away = [0.0]
        for a, b in zip(points, points[1:]):
            self.away.append(self.away[-1] + math.dist(a[:2], b[:2]))
        self.length = self.away[-1]

    def at(self, s):
        """(x, y, z, 進む向きの x, y)"""
        s = min(max(s, 0.0), self.length)
        i = int(min(max(np.searchsorted(self.away, s, side="right") - 1, 0), len(self.points) - 2))
        a, b = self.points[i], self.points[i + 1]
        size = self.away[i + 1] - self.away[i]
        t = (s - self.away[i]) / size if size > 0 else 0.0
        way = ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
        one, two = self.marks[i], self.marks[i + 1]
        if one is not None and two is not None:         # 曲線の途中は、向きをなめらかに変える
            way = (one[0] + (two[0] - one[0]) * t, one[1] + (two[1] - one[1]) * t)
        elif t < 1e-9 and 0 < i and one is None:        # 折れ点は、前後の真ん中の向き
            p = self.points[i - 1]
            back = self.away[i] - self.away[i - 1]
            way = (way[0] + (a[0] - p[0]) / back, way[1] + (a[1] - p[1]) / back)
        k = math.hypot(*way)
        way = (way[0] / k, way[1] / k) if k > 1e-9 else ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
        return tuple(a[c] + (b[c] - a[c]) * t for c in range(3)) + way


class Ground:
    """現況の地形（三角形の集まり）から、高さを読む。tris = (n, 3, 3) の配列（m）"""
    def __init__(self, tris):
        tris = np.asarray(tris, dtype=float).reshape(-1, 3, 3)
        flat = np.abs((tris[:, 1, 0] - tris[:, 0, 0]) * (tris[:, 2, 1] - tris[:, 0, 1]) - (tris[:, 1, 1] - tris[:, 0, 1]) * (tris[:, 2, 0] - tris[:, 0, 0]))
        self.tris = tris[flat > 1e-9]                   # 垂直な面は使わない
        self.low, self.high = self.tris[:, :, :2].min(axis=1), self.tris[:, :, :2].max(axis=1)

    def section(self, x, y, normal, reach, step=0.25):
        """(x, y) から normal の向きへ、-reach 〜 reach の断面: [(横の距離, 高さ), ...]。地形のない所は抜ける"""
        far = np.arange(-reach, reach + step / 2, step)
        px, py = x + normal[0] * far, y + normal[1] * far
        near = np.nonzero((self.low[:, 0] <= px.max()) & (self.high[:, 0] >= px.min()) & (self.low[:, 1] <= py.max()) & (self.high[:, 1] >= py.min()))[0]
        best = np.full(len(far), -np.inf)
        for i in near:
            a, b, c = self.tris[i]
            inside = (px >= self.low[i, 0] - 1e-9) & (px <= self.high[i, 0] + 1e-9) & (py >= self.low[i, 1] - 1e-9) & (py <= self.high[i, 1] + 1e-9)
            if not inside.any():
                continue
            d = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            u = ((px - a[0]) * (c[1] - a[1]) - (py - a[1]) * (c[0] - a[0])) / d
            v = ((b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0])) / d
            hit = inside & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
            z = a[2] + (b[2] - a[2]) * u + (c[2] - a[2]) * v
            best = np.where(hit, np.maximum(best, z), best)
        return [(float(s), float(z)) for s, z in zip(far, best) if np.isfinite(z)]


class Line:
    """横断の現況の線: [(横の距離, 高さ), ...]。外側は、端の高さのまま水平に延ばす"""
    def __init__(self, spots):
        self.spots = sorted(spots)
        self.x, self.z = np.array([p[0] for p in self.spots]), np.array([p[1] for p in self.spots])

    def at(self, x):
        return float(np.interp(x, self.x, self.z))


def slope_line(kind, start, base, v):
    """法面の折れ線（小段を含む）を、外側へ順に返す: [(外への距離, 高さ), ...]"""
    n, up = (v["cut_slope"], 1.0) if kind == CUT else (v["fill_slope"], -1.0)
    out, x, z = [(start, base)], start, base
    step, bench = v["bench_height"], v["bench_width"]
    while x < start + FAR + 40 and len(out) < 200:
        rise = step if bench > 0 and step > 0 else 60.0
        x, z = x + rise * n, z + rise * up
        out.append((x, z))
        if bench > 0 and step > 0:
            x += bench
            out.append((x, z))
        else:
            break
    return out


def _meet(line, ground, side, kind):
    """法面の線が、現況の線と最初に交わる所: (外への距離, 高さ, 何番目の区間か) か None"""
    for i, (a, b) in enumerate(zip(line, line[1:])):
        cuts = [a[0]] + sorted(float(x) * side for x in ground.x if a[0] < x * side < b[0]) + [b[0]]      # 現況の折れる所でも調べる
        before = None
        for x in cuts:
            t = (x - a[0]) / (b[0] - a[0]) if b[0] > a[0] else 0.0
            z = a[1] + (b[1] - a[1]) * t
            gap = ground.at(x * side) - z if kind == CUT else z - ground.at(x * side)
            if gap <= 1e-9:
                if before is None or before[2] <= 1e-9:
                    return x, z, i
                k = before[2] / (before[2] - gap)
                return before[0] + (x - before[0]) * k, before[1] + (z - before[1]) * k, i
            before = (x, z, gap)
    return None


def _on(line, z, last):
    """法面の線（last 番目の区間を延ばした線）の、高さ z の所の、外への距離"""
    a, b = line[last], line[last + 1]
    if abs(b[1] - a[1]) < 1e-9:                         # 端が小段の上なら、1つ前の法面で考える
        a, b = line[last - 1], line[last]
    return a[0] + (b[0] - a[0]) * (z - a[1]) / (b[1] - a[1])


def side_of(plan, ground, side, v):
    """片側の計算。plan = 中心の計画高（丁張りの基準の面）。戻り値の辞書:
    kind, shoulder, shoulder_z, start（法面の始まり）, edge, edge_z（法肩か法尻）, high（法面の高さ）, slant（法長）, stakes, board, mark ほか"""
    half = v["left"] if side > 0 else v["right"]
    fall = v["fall"] if v["fall_kind"] == "both" else {"left": v["fall"] * side, "right": -v["fall"] * side, "none": 0.0}[v["fall_kind"]]
    base = plan - half * fall / 100.0
    here = ground.at(half * side)
    out = {"side": side, "shoulder": half, "shoulder_z": base, "ground_shoulder": here}
    gap = here - base
    if abs(gap) < v["flat"]:
        kind, start, line, hit = FLAT, half, None, None
        edge, edge_z = half, base
    else:
        kind = CUT if gap > 0 else FILL
        start = half + (v["ditch"] if kind == CUT else 0.0)
        line = slope_line(kind, start, base, v)
        hit = _meet(line, ground, side, kind)
        if hit is None:
            out.update(kind=kind, start=start, lost=True)
            return out
        edge, edge_z = hit[0], hit[1]
        if abs(edge_z - base) < v["flat"]:
            kind, line, hit = FLAT, None, None
            edge, edge_z = max(edge, half), base
    out.update(kind=kind, start=start, edge=edge, edge_z=edge_z, high=abs(edge_z - base), lost=False)
    spots = [] if line is None else line[:hit[2] + 1] + [(edge, edge_z)]
    out["line"] = spots
    out["slant"] = sum(math.dist(a, b) for a, b in zip(spots, spots[1:]) if abs(a[1] - b[1]) > 1e-9)
    out["ratio"] = None if kind == FLAT else v["cut_slope"] if kind == CUT else v["fill_slope"]
    # 杭2本: 法面の端から、余裕だけ外へ
    one = edge + v["margin"]
    two = one + v["space"]
    out["stakes"] = [(x, ground.at(x * side)) for x in (one, two)]
    # 水平の貫板: 地面から決めた高さ以上で、計画（路肩）との差が切りのよい値になる高さ
    least = max(z for _x, z in out["stakes"]) + v["board"]
    unit = v["unit"]
    out["board"] = base + math.ceil((least - base) / unit - 1e-9) * unit
    out["rise"] = out["board"] - base                   # 路肩の計画高から、貫板まで（上がプラス）
    if kind == FLAT:
        out["mark"] = half
    else:
        out["mark"] = _on(line, out["board"], hit[2])
    out["to_edge"] = out["board"] - edge_z              # 貫板から、法肩・法尻まで下がる高さ
    out["ends"] = (min(out["mark"], one) - 0.15, max(two, out["mark"]) + 0.10)
    return out


def areas(plan, ground, sides, v):
    """横断の切土と盛土の面積（m²）。計画の線と現況の線の間を、細かく分けて足す"""
    cut = fill = 0.0
    for s in sides:
        if s.get("lost"):
            return None
        line = [(0.0, plan), (s["shoulder"], s["shoulder_z"])]
        if s["kind"] == CUT and s["start"] > s["shoulder"]:
            line.append((s["start"], s["shoulder_z"]))
        line += s["line"][1:]
        for a, b in zip(line, line[1:]):
            size = b[0] - a[0]
            if size <= 1e-9:
                continue
            n = max(1, int(math.ceil(size / 0.05)))
            for i in range(n):
                t = (i + 0.5) / n
                gap = ground.at((a[0] + size * t) * s["side"]) - (a[1] + (b[1] - a[1]) * t)
                if gap > 0:
                    cut += gap * size / n
                else:
                    fill -= gap * size / n
    return cut, fill


def volumes(rows):
    """平均断面法の土量: rows = [(距離, (切土, 盛土) か None), ...] → (切土, 盛土)"""
    cut = fill = 0.0
    for (s, a), (t, b) in zip(rows, rows[1:]):
        if a is not None and b is not None:
            cut += (a[0] + b[0]) / 2 * (t - s)
            fill += (a[1] + b[1]) / 2 * (t - s)
    return cut, fill


def place(center, s, away, side):
    """中心線の距離 s の所から、外へ away の点の座標 (x, y)"""
    x, y, _z, ux, uy = center.at(s)
    return x - uy * side * away, y + ux * side * away

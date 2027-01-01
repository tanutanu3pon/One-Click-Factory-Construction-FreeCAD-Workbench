# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/AreaSheet.py
"""土地や現場の面積を求める（FreeCAD には依存しない）

座標は測量の並び（X = 北、Y = 東、高さ）で、単位は m。
・座標法: 点の座標から求める。正確で、いまの地積測量図はこの方法
・三斜法: 三角形に分け、底辺 × 高さ ÷ 2 を足す
・三辺法: 三角形の3つの辺の長さから求める（ヘロンの公式）。座標がなくても、巻尺だけで測れる
"""
import math

TSUBO = 0.3025              # 1 m² = 0.3025 坪


class AreaError(ValueError):
    def __init__(self, reason, *facts):
        super().__init__(reason)
        self.reason, self.facts = reason, facts


def cut(value, digits, way="cut"):
    """端数の処理。way = cut（切り捨て）か round（四捨五入）"""
    k = 10 ** digits
    scaled = round(abs(value) * k, 6)       # 12.34 が 12.33999… になって、1つ下へ落ちるのを防ぐ
    whole = math.floor(scaled) if way == "cut" else math.floor(scaled + 0.5)
    return math.copysign(whole / k, value) if whole else 0.0


def signed(points):
    """面積（北が上、東が右の図で、左回りが正）"""
    x0, y0 = points[0][0], points[0][1]
    return sum((a[1] - y0) * (b[0] - x0) - (b[1] - y0) * (a[0] - x0) for a, b in zip(points, points[1:] + points[:1])) / 2


def crossing(points):
    """辺どうしが交わっている所: (辺の番号, 辺の番号) か None"""
    n = len(points)

    def _side(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = points[j], points[(j + 1) % n]
            if max(a[0], b[0]) < min(c[0], d[0]) or max(c[0], d[0]) < min(a[0], b[0]) or max(a[1], b[1]) < min(c[1], d[1]) or max(c[1], d[1]) < min(a[1], b[1]):
                continue
            s, t = _side(a, b, c), _side(a, b, d)
            u, v = _side(c, d, a), _side(c, d, b)
            if (s > 0) != (t > 0) and (u > 0) != (v > 0) and abs(s) + abs(t) > 1e-9 and abs(u) + abs(v) > 1e-9:
                return i, j
    return None


def heron(a, b, c):
    """3つの辺の長さから、三角形の面積。三角形にならなければ None"""
    s = (a + b + c) / 2
    inside = s * (s - a) * (s - b) * (s - c)
    return math.sqrt(inside) if min(a, b, c) > 0 and inside > 0 else None


def triangles(points):
    """多角形を三角形に分ける: [(番号, 番号, 番号), ...]。細長い三角形がなるべくできないように、形のよい角から切る"""
    turn = 1 if signed(points) > 0 else -1

    def _cross(a, b, c):
        return ((b[1] - a[1]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[1] - a[1])) * turn

    left, out = list(range(len(points))), []
    while len(left) > 3:
        best = None
        for k in range(len(left)):
            i, j, m = left[k - 1], left[k], left[(k + 1) % len(left)]
            a, b, c = points[i], points[j], points[m]
            size = _cross(a, b, c)
            if size <= 1e-12:
                continue
            if any(_cross(a, b, points[q]) >= -1e-12 and _cross(b, c, points[q]) >= -1e-12 and _cross(c, a, points[q]) >= -1e-12
                   and points[q][:2] not in (a[:2], b[:2], c[:2]) for q in left if q not in (i, j, m)):
                continue
            good = size / max(math.dist(a[:2], b[:2]), math.dist(b[:2], c[:2]), math.dist(c[:2], a[:2])) ** 2
            if best is None or good > best[0]:
                best = (good, k, (i, j, m))
        if best is None:                                # 一直線の上に残った点を外す
            flat = min(range(len(left)), key=lambda k: abs(_cross(points[left[k - 1]], points[left[k]], points[left[(k + 1) % len(left)]])))
            left.pop(flat)
            continue
        out.append(best[2])
        left.pop(best[1])
    if abs(_cross(*(points[i] for i in left))) > 1e-12:
        out.append(tuple(left))
    changed = True                                      # 隣り合う2つの三角形の対角線を入れ替えて、形を整える
    for _ in range(50):
        if not changed:
            break
        changed = False
        owner = {}
        for n, t in enumerate(out):
            for e in range(3):
                owner[(t[e], t[(e + 1) % 3])] = n
        for (a, b), n in list(owner.items()):
            m = owner.get((b, a))
            if m is None or m == n or a > b:
                continue
            c, d = next(q for q in out[n] if q not in (a, b)), next(q for q in out[m] if q not in (a, b))
            if _cross(points[c], points[a], points[d]) <= 1e-9 or _cross(points[d], points[b], points[c]) <= 1e-9:
                continue

            def _worst(*ts):
                return min(abs(_cross(*(points[i] for i in t))) / max(math.dist(points[t[e]][:2], points[t[(e + 1) % 3]][:2]) for e in range(3)) ** 2 for t in ts)

            if _worst((c, a, d), (d, b, c)) > _worst(out[n], out[m]) * 1.0001:
                out[n], out[m] = (c, a, d), (d, b, c)
                changed = True
                break
    return out


def base_and_height(a, b, c):
    """一番長い辺を底辺にする。戻り値: (底辺, 高さ, 底辺の始まり, 底辺の終わり, 頂点)"""
    sides = [(math.dist(a[:2], b[:2]), a, b, c), (math.dist(b[:2], c[:2]), b, c, a), (math.dist(c[:2], a[:2]), c, a, b)]
    long, p, q, top = max(sides, key=lambda s: s[0])
    return long, abs((q[0] - p[0]) * (top[1] - p[1]) - (q[1] - p[1]) * (top[0] - p[0])) / long, p, q, top


def slope_area(a, b, c):
    """高さも入れた、斜めの面の本当の面積"""
    u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
    return math.sqrt((u[1] * v[2] - u[2] * v[1]) ** 2 + (u[2] * v[0] - u[0] * v[2]) ** 2 + (u[0] * v[1] - u[1] * v[0]) ** 2) / 2


class Lot:
    """1つの区画。names と points は同じ数。bows = {辺の番号: 弓形の面積（外へふくらむ側が正）, ...}
    factor = 図面の距離 ÷ 現地の距離（縮尺係数）。minus = 合計から引く区画"""
    def __init__(self, title, names, points, factor=1.0, minus=False, bows=None, digits=2, way="cut", place=3):
        if len(points) < 3:
            raise AreaError("few", title)
        self.title, self.names, self.minus, self.factor = title, list(names), minus, factor
        self.points = [(round(p[0], place), round(p[1], place), p[2]) for p in points]     # 表に出す桁の座標で計算する
        n = len(self.points)
        for i in range(n):
            if self.points[i][:2] == self.points[(i + 1) % n][:2]:
                raise AreaError("same", title, self.names[i], self.names[(i + 1) % n])
        hit = crossing(self.points)
        if hit:
            raise AreaError("cross", title, *(self.names[k % n] for i in hit for k in (i, i + 1)))
        total = signed(self.points)
        if abs(total) < 1e-6:
            raise AreaError("flat", title)
        self.left = total > 0                               # 左回りか
        self.bows = bows or {}
        self.bow = sum(self.bows.values())
        self.plane = abs(total)                             # 座標のままの面積（弓形は別）
        self.exact = (self.plane + self.bow) / factor ** 2
        self.area = cut(self.exact, digits, way)

    def rows(self):
        """座標求積表: [(点名, X, Y, Y(次) - Y(前), X × それ, 次の点までの距離, 方向角, 内角), ...]"""
        out, n = [], len(self.points)
        for i, p in enumerate(self.points):
            a, b = self.points[i - 1], self.points[(i + 1) % n]
            head = math.degrees(math.atan2(b[1] - p[1], b[0] - p[0])) % 360
            back = math.degrees(math.atan2(a[1] - p[1], a[0] - p[0])) % 360
            out.append((self.names[i], p[0], p[1], b[1] - a[1], p[0] * (b[1] - a[1]), math.dist(p[:2], b[:2]), head,
                        ((head - back) if self.left else (back - head)) % 360))
        return out

    def border(self):
        return sum(r[5] for r in self.rows()) / self.factor

    def split(self, digits=2):
        """三斜求積表: ([(三角形の点の番号, 底辺, 高さ, 倍面積), ...], 面積)。底辺と高さは digits 桁に丸めてから掛ける"""
        out = []
        for t in triangles(self.points):
            long, high, *_ = base_and_height(*(self.points[i] for i in t))
            long, high = cut(long, digits, "round"), cut(high, digits, "round")
            out.append((t, long, high, round(long * high, 2 * digits)))
        return out, (sum(r[3] for r in out) / 2 + self.bow) / self.factor ** 2

    def slope(self):
        """三角形ごとの傾きを入れた面積。高さが全部同じなら None"""
        heights = [p[2] or 0.0 for p in self.points]
        if max(heights) - min(heights) < 1e-6 or self.bow:
            return None
        k = self.factor
        spots = [(p[0] / k, p[1] / k, z) for p, z in zip(self.points, heights)]
        return sum(slope_area(*(spots[i] for i in t)) for t in triangles(self.points))


def total(lots, digits=2, way="cut"):
    """区画ごとに端数を処理してから足す。引く区画は引く"""
    return cut(sum(-lot.area if lot.minus else lot.area for lot in lots), digits, "round")


def taped(rows):
    """巻尺で測った三角形: rows = [(名前, 辺, 辺, 辺, 引くか), ...] → ([(名前, a, b, c, s, 面積, 引くか), ...], 合計)"""
    out = []
    for name, a, b, c, minus in rows:
        size = heron(a, b, c)
        if size is None:
            raise AreaError("sides", name, a, b, c)
        out.append((name, a, b, c, (a + b + c) / 2, size, minus))
    return out, sum(-r[5] if r[6] else r[5] for r in out)


def bow_area(radius, angle):
    """弓形（円弧と弦の間）の面積。angle はラジアン"""
    return radius * radius * (angle - math.sin(angle)) / 2

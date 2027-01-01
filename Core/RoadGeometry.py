# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/RoadGeometry.py
"""線に沿った道路の形を計算する（FreeCAD には依存しない）

点は (x, y, z)。平面 (x, y) の向きで横断面を立て、進む方向の左を +、右を - とする。
"""
import bisect
import math


def _plan(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _unit(x, y):
    size = math.hypot(x, y)
    return (x / size, y / size)


def _turn(a, b):
    """向き a から b へ曲がる角度（左が正）"""
    return math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])


def _rotate(d, angle):
    c, s = math.cos(angle), math.sin(angle)
    return (d[0] * c - d[1] * s, d[0] * s + d[1] * c)


# ---------------------------------------------------------------- 線をつなぐ
def _tangents(points):
    """曲線を細かく分けた点から、各点での進む向きを求める（円弧なら正確な接線になる）

    None は、そこで折れていることを表す。
    """
    chords = [_unit(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:])]
    if len(chords) == 1:
        return [chords[0], chords[0]]
    sizes = [_plan(a, b) for a, b in zip(points, points[1:])]
    turns = [_turn(a, b) for a, b in zip(chords, chords[1:])]
    share = [sizes[i] / (sizes[i] + sizes[i + 1]) for i in range(len(turns))]
    kink = math.radians(20)
    middle = [None if abs(t) > kink else _rotate(chords[i], t * share[i]) for i, t in enumerate(turns)]
    first = chords[0] if abs(turns[0]) > kink else _rotate(chords[0], -turns[0] * share[0])
    last = chords[-1] if abs(turns[-1]) > kink else _rotate(chords[-1], turns[-1] * (1 - share[-1]))
    return [first] + middle + [last]


def _meet(before, after):
    """つなぎ目の向き。なめらかなら共通の向き、折れていれば None"""
    if before is None or after is None or abs(_turn(before, after)) > math.radians(1.0):
        return None
    return _unit(before[0] + after[0], before[1] + after[1])


def reverse_path(points, marks):
    return points[::-1], [None if m is None else (-m[0], -m[1]) for m in marks[::-1]]


def join_edges(edges, tolerance):
    """ばらばらの線を、端どうしがつながる順に並べる

    edges = [[点, 点, ...], ...]。3本以上が集まる点（交差点）では切る。
    戻り値: [(点の一覧, 向きの一覧, 閉じているか), ...]。向きが None の点は折れ点
    """
    edges = [list(e) for e in edges if len(e) >= 2 and sum(_plan(a, b) for a, b in zip(e, e[1:])) > tolerance]
    nodes, ends = [], []
    cells = {}

    def _node(p):
        key = (math.floor(p[0] / tolerance), math.floor(p[1] / tolerance))
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for n in cells.get((key[0] + i, key[1] + j), ()):
                    if math.dist(nodes[n], p) <= tolerance:
                        return n
        nodes.append(p)
        cells.setdefault(key, []).append(len(nodes) - 1)
        return len(nodes) - 1

    unique, seen = [], set()
    for e in edges:
        a, b = _node(e[0]), _node(e[-1])
        middle = e[len(e) // 2] if len(e) > 2 else tuple((s + t) / 2 for s, t in zip(e[0], e[-1]))
        key = (min(a, b), max(a, b)) + tuple(round(c / tolerance / 4) for c in middle)
        if key in seen:         # 同じ場所に重なった線（図面によくある）は1本にする
            continue
        seen.add(key)
        unique.append(e)
        ends.append((a, b))
    at = {}
    for i, (a, b) in enumerate(ends):
        at.setdefault(a, []).append(i)
        at.setdefault(b, []).append(i)
    used = [False] * len(unique)

    def _walk(node, first):
        """node から先へ、つながる線を順にたどる"""
        path, i = [], first
        while i is not None and not used[i]:
            used[i] = True
            forward = ends[i][0] == node
            path.append(unique[i] if forward else unique[i][::-1])
            node = ends[i][1] if forward else ends[i][0]
            nexts = [k for k in at[node] if not used[k]]
            i = nexts[0] if len(at[node]) == 2 and nexts else None
        return path, node

    chains = []
    for i, (a, b) in enumerate(ends):
        if used[i]:
            continue
        ahead, last = _walk(a, i)
        closed = last == a and len(at[a]) == 2
        behind = []
        if not closed and len(at[a]) == 2:
            nexts = [k for k in at[a] if not used[k]]
            if nexts:
                behind, _ = _walk(a, nexts[0])
        path = [p[::-1] for p in behind[::-1]] + ahead
        points, marks = [], []
        for part in path:
            part = _clean(part, [None] * len(part), False)[0]
            if len(part) < 2:
                continue
            heads = _tangents(part)
            if points:
                marks[-1] = _meet(marks[-1], heads[0])
                part, heads = part[1:], heads[1:]
            points += part
            marks += heads
        if closed and len(points) > 2:
            marks[0] = _meet(marks.pop(), marks[0])
            points.pop()
        if len(points) >= (3 if closed else 2):
            chains.append((points, marks, closed))
    return chains


def _clean(points, marks, closed):
    """平面で重なる点を取り除く"""
    size = max(max(p[k] for p in points) - min(p[k] for p in points) for k in (0, 1))
    small = max(size * 1e-7, 1e-6)
    out, kept = [points[0]], [marks[0]]
    for p, m in zip(points[1:], marks[1:]):
        if _plan(out[-1], p) > small:
            out.append(p)
            kept.append(m)
    if closed and len(out) > 1 and _plan(out[0], out[-1]) <= small:
        out.pop()
        kept.pop()
    return out, kept


def path_length(points, closed=False):
    pts = points + points[:1] if closed else points
    return sum(_plan(a, b) for a, b in zip(pts, pts[1:]))


# ---------------------------------------------------------------- 折れ点に曲線を入れる
class Curve:
    """クロソイド - 円弧 - クロソイドの曲線。折れる角度 turn、半径 radius、緩和曲線の長さ spiral"""

    def __init__(self, turn, radius, spiral):
        turn = abs(turn)
        self.radius = radius
        self.spiral = min(spiral, turn * radius)        # 折れる角度が小さければ、円弧のない形にする
        self.arc = max(0.0, turn * radius - self.spiral)
        self.total = 2 * self.spiral + self.arc
        # 始点から折れ点までの長さ（接線長）
        x, y = self._trace([0.0, self.total / 2])[-1]
        half = turn / 2
        self.tangent = x + y * math.tan(half)

    def heading(self, s):
        """始点から s 進んだ所での、はじめの向きからの角度"""
        r, ls = self.radius, self.spiral
        if s < ls:
            return s * s / (2 * r * ls)
        if s <= ls + self.arc:
            return ls / (2 * r) + (s - ls) / r
        rest = max(0.0, self.total - s)
        return (ls + self.arc) / r - (rest * rest / (2 * r * ls) if ls else 0.0)

    def _trace(self, stations):
        """向きを積分して、各位置の座標を求める"""
        x = y = 0.0
        out = [(0.0, 0.0)]
        breaks = (self.spiral, self.spiral + self.arc)
        for a, b in zip(stations, stations[1:]):
            marks = [a] + [c for c in breaks if a < c < b] + [b]
            for u, v in zip(marks, marks[1:]):
                parts = max(1, int(math.ceil((v - u) / self.radius / 0.1)))
                for i in range(parts):
                    low, size = u + (v - u) * i / parts, (v - u) / parts
                    for t, w in ((-0.7745966692414834, 5 / 18), (0.0, 8 / 18), (0.7745966692414834, 5 / 18)):
                        h = self.heading(low + size * (0.5 + t / 2))
                        x += math.cos(h) * w * size
                        y += math.sin(h) * w * size
            out.append((x, y))
        return out

    def samples(self, sag):
        """[(距離, x, y, 向き), ...]。x は始点での進む向き、y は曲がる側"""
        step = math.sqrt(8 * min(sag, self.radius) * self.radius)
        stations = [0.0]
        for size in (self.spiral, self.arc, self.spiral):
            if size > self.total * 1e-9:
                count = max(2, min(400, int(math.ceil(size / step))))
                base = stations[-1]
                stations += [base + size * k / count for k in range(1, count + 1)]
        return [(s, x, y, self.heading(s)) for s, (x, y) in zip(stations, self._trace(stations))]


def round_corners(points, marks, closed, radius, sag, spiral=None):
    """折れ点に、半径 radius の曲線を入れる

    spiral: 緩和曲線（クロソイド）。("length", 長さ) または ("a", パラメータA)。None なら円弧だけ。
    前後の線が短いときは、入る大きさまで、形を保ったまま小さくする。
    戻り値: (点の一覧, 向きの一覧, [{"radius", "spiral", "start", ...}, ...])
    """
    if radius <= 0:
        return list(points), list(marks), []
    n = len(points)
    out, heads, curves = [], [], []
    size = 0.0
    if spiral:
        size = spiral[1] if spiral[0] == "length" else spiral[1] ** 2 / radius
    for i, p in enumerate(points):
        if marks[i] is not None or (not closed and i in (0, n - 1)):
            out.append(p)
            heads.append(marks[i])
            continue
        a, b = points[i - 1], points[(i + 1) % n]
        la, lb = _plan(a, p), _plan(p, b)
        ua = ((p[0] - a[0]) / la, (p[1] - a[1]) / la)
        ub = ((b[0] - p[0]) / lb, (b[1] - p[1]) / lb)
        turn = _turn(ua, ub)
        if abs(turn) > math.radians(175):
            out.append(p)
            heads.append(None)
            continue
        # 隣も曲線を入れる折れ点なら、間の線を半分ずつ使う
        shared_a = marks[i - 1] is None and (closed or i > 1)
        shared_b = marks[(i + 1) % n] is None and (closed or i < n - 2)
        room = min(la * (0.5 if shared_a else 1.0), lb * (0.5 if shared_b else 1.0)) * 0.999
        curve = Curve(turn, radius, size)
        limited = curve.tangent > room
        if limited:
            scale = room / curve.tangent
            curve = Curve(turn, radius * scale, size * scale)
        t = curve.tangent
        side = 1.0 if turn > 0 else -1.0
        start = (p[0] - ua[0] * t, p[1] - ua[1] * t)
        z0 = p[2] + (a[2] - p[2]) * t / la
        z1 = p[2] + (b[2] - p[2]) * t / lb
        for s, x, y, h in curve.samples(sag):
            y *= side
            out.append((start[0] + ua[0] * x - ua[1] * y, start[1] + ua[1] * x + ua[0] * y,
                        z0 + (z1 - z0) * s / curve.total))
            heads.append(_rotate(ua, h * side))
        curves.append({"radius": curve.radius, "spiral": curve.spiral, "limited": limited, "start": start,
                       "turn": abs(turn), "tangent": curve.tangent, "total": curve.total})
    points, marks = _clean(out, heads, closed)
    return points, marks, curves


# ---------------------------------------------------------------- 横断面の並び
class Route:
    """横断面の並び

    nodes の1つは (点, 左向きの法線, 始点からの距離, 断面)。
    断面は (右端, 左端, 中央, 右側の傾き, 左側の傾き)。傾きは左へ 1 進んだときの高さの変化。
    """

    def __init__(self, points, marks, closed, section, grade=None, base=None, cuts=()):
        """section: 断面の決め方（Section）。grade: 縦断勾配（None なら線の高さ、関数なら距離から高さを返す）。cuts: 断面を足す距離"""
        self.closed, self.section = closed, section
        ring = points + points[:1] if closed else list(points)
        dist = [0.0]
        for a, b in zip(ring, ring[1:]):
            dist.append(dist[-1] + _plan(a, b))
        self.length = dist[-1]
        count = len(ring) - 1
        dirs = [((b[0] - a[0]) / _plan(a, b), (b[1] - a[1]) / _plan(a, b)) for a, b in zip(ring, ring[1:])]
        ring_marks = [marks[i % len(points)] for i in range(count + 1)]
        self.bends = _find_bends(ring_marks, dist, closed)
        for bend in self.bends:
            bend.update(section.plan_bend(bend))
        shape = _Development(self.bends, self.length, closed)

        self.sharp = []
        nodes, guard = [], []
        reach = max(abs(section.low), abs(section.high)) + max([b["widen"] for b in self.bends] or [0.0])
        for i, p in enumerate(ring):
            mark = ring_marks[i]
            if mark is not None:                 # なめらかな所は、曲線の向きに直角な断面
                nodes.append((p, (-mark[1], mark[0]), dist[i]))
                continue
            before = dirs[i - 1] if i else (dirs[-1] if closed else dirs[0])
            after = dirs[i] if i < count else (dirs[0] if closed else dirs[-1])
            mx, my = before[0] + after[0], before[1] + after[1]
            size = math.hypot(mx, my)
            half = size / 2                      # 折れる角の半分の余弦
            if half < 0.26:                      # 150度を超える折り返し
                self.sharp.append(dist[i])
                nodes.append((p, (-after[1], after[0]), dist[i]))
            else:
                mx, my = mx / size, my / size
                nodes.append((p, (-my / half, mx / half), dist[i]))
                near = reach * math.sqrt(max(0.0, 1 - half * half)) / half * 1.05
                guard += [(dist[i] - near, dist[i] + near)]
                if closed and i == 0:
                    guard.append((self.length - near, self.length + near))

        # 片勾配や拡幅が変わっていく区間には、断面を細かく入れる（折れ点のすぐそばは避ける）
        extra = [c for c in shape.stations(section.step) if not any(a < c < b for a, b in guard)]
        slack = self.length * 1e-7
        known = sorted(dist)
        for c in sorted(set(extra) | set(cuts)):
            if not 0 < c < self.length:
                continue
            i = min(max(bisect.bisect_right(known, c) - 1, 0), count - 1)
            if c - dist[i] <= slack or dist[i + 1] - c <= slack:
                continue
            t = (c - dist[i]) / (dist[i + 1] - dist[i])
            q = tuple(u + (v - u) * t for u, v in zip(ring[i], ring[i + 1]))
            normal = (-dirs[i][1], dirs[i][0])
            if ring_marks[i] is not None and ring_marks[i + 1] is not None:
                head = _rotate(ring_marks[i], _turn(ring_marks[i], ring_marks[i + 1]) * t)
                normal = (-head[1], head[0])
            nodes.append((q, normal, c))
        nodes.sort(key=lambda n: n[2])
        nodes = [n for k, n in enumerate(nodes) if not k or n[2] - nodes[k - 1][2] > slack or n[2] in (0.0, self.length)]
        if callable(grade):
            nodes = [((p[0], p[1], grade(s)), n, s) for p, n, s in nodes]
        elif grade is not None:
            z = ring[0][2]
            nodes = [((p[0], p[1], z + grade * s), n, s) for p, n, s in nodes]
        if base:
            nodes = [((p[0], p[1], p[2] + base), n, s) for p, n, s in nodes]
        self.nodes = [(p, n, s, section.at(shape, s)) for p, n, s in nodes]

    def tight(self):
        """道路の端が裏返る（曲がりがきつすぎる）位置の一覧"""
        bad = list(self.sharp)
        for a, b in zip(self.nodes, self.nodes[1:]):
            if any(reversed_between(a, b, a[3][k], b[3][k]) for k in (0, 1)):
                bad.append((a[2] + b[2]) / 2)
        return sorted(bad)

    def part(self, start, end):
        """距離 start から end までの断面（その位置の断面は cuts で作っておく）"""
        slack = self.length * 2e-7
        return [n for n in self.nodes if start - slack <= n[2] <= end + slack]


def _find_bends(marks, dist, closed):
    """同じ向きに曲がり続ける区間を探す

    戻り値: [{"start", "full", "ease", "end", "radius", "side"}, ...]
    full〜ease が一番きつい所（円弧の部分）。side は左なら +1、右なら -1。
    """
    count = len(marks) - 1
    bend = []
    for i in range(count):
        a, b = marks[i], marks[i + 1]
        turn = _turn(a, b) if a is not None and b is not None else 0.0
        bend.append(turn / (dist[i + 1] - dist[i]) if abs(turn) > 1e-7 else 0.0)
    length = dist[-1]
    first = 0
    if closed:          # 曲線の途中から始まらないように、始まりをずらす
        starts = [i for i in range(count) if bend[i] * bend[i - 1] <= 0]
        if not starts:
            return [{"start": -math.inf, "full": -math.inf, "ease": math.inf, "end": math.inf,
                     "radius": 1 / max(abs(k) for k in bend), "side": 1 if bend[0] > 0 else -1}] if any(bend) else []
        first = starts[0]
    order = [(first + k) % count for k in range(count)]
    place = [dist[i] + (length if i < first else 0.0) for i in order]
    after = [p + dist[i + 1] - dist[i] for p, i in zip(place, order)]
    found, k = [], 0
    while k < count:
        side = bend[order[k]]
        if not side:
            k += 1
            continue
        j = k
        while j + 1 < count and bend[order[j + 1]] * side > 0:
            j += 1
        peak = max(abs(bend[order[m]]) for m in range(k, j + 1))
        full = [m for m in range(k, j + 1) if abs(bend[order[m]]) >= peak * 0.97]
        found.append({"start": place[k], "full": place[full[0]], "ease": after[full[-1]], "end": after[j],
                      "radius": 1 / peak, "side": 1 if side > 0 else -1})
        k = j + 1
    return found


class _Development:
    """片勾配と拡幅を、曲線の前後で少しずつ変える（すりつけ）"""

    def __init__(self, bends, length, closed):
        self.length, self.closed = length, closed
        self.bends = [b for b in bends if b["tilt"] or b["widen"]]

    def _ramps(self, b):
        return min(b["start"], b["full"] - b["run"]), max(b["end"], b["ease"] + b["run"])

    def stations(self, step):
        out = []
        for b in self.bends:
            if math.isinf(b["full"]):
                continue
            low, high = self._ramps(b)
            for u, v in ((low, b["full"]), (b["ease"], high)):
                count = max(1, min(200, int(math.ceil((v - u) / step))))
                out += [u + (v - u) * k / count for k in range(count + 1)]
        if self.closed:
            return [s % self.length for s in out]
        return out

    def at(self, s, key):
        """位置 s での (左カーブ分, 右カーブ分)"""
        best = [0.0, 0.0]
        for b in self.bends:
            low, high = self._ramps(b)
            share = 0.0
            for t in ((s, s - self.length, s + self.length) if self.closed else (s,)):
                if b["full"] <= t <= b["ease"]:
                    share = 1.0
                elif low < t < b["full"]:
                    share = max(share, (t - low) / (b["full"] - low))
                elif b["ease"] < t < high:
                    share = max(share, (high - t) / (high - b["ease"]))
            k = 0 if b["side"] > 0 else 1
            best[k] = max(best[k], share * b[key])
        return best


class Section:
    """道路の断面の決め方。長さの単位は図面の単位、勾配は比（2 % なら 0.02）"""

    def __init__(self, low, high, right=0.0, left=0.0, tilt=0.0, tilt_radius=math.inf, run=0.0,
                 widen=None, both_sides=False, step=5000.0):
        """right / left: 直線部での右側・左側の傾き（左へ進んだときの高さの変化）

        tilt: 曲線部の片勾配。tilt_radius: これより大きい半径の曲線には付けない。run: 最低のすりつけ長。
        widen: 半径から拡幅量を求める関数。both_sides: 両側へ半分ずつ広げる（既定は曲線の内側）
        """
        self.low, self.high, self.right, self.left = low, high, right, left
        self.tilt, self.tilt_radius, self.run = tilt, tilt_radius, max(run, 0.0)
        self.widen, self.both_sides, self.step = widen, both_sides, step

    def plan_bend(self, bend):
        tilt = self.tilt if bend["radius"] <= self.tilt_radius * 1.001 else 0.0
        return {"tilt": tilt, "widen": self.widen(bend["radius"]) if self.widen else 0.0,
                "run": max(self.run, self.step * 1e-3)}

    def flat(self):
        return not (self.right or self.left or self.tilt)

    def at(self, shape, s):
        a, b = shape.at(s, "widen")
        low, high = self.low, self.high
        if self.both_sides:
            low, high = low - (a + b) / 2, high + (a + b) / 2
        else:                       # 左カーブは左、右カーブは右へ広げる
            low, high = low - b, high + a
        right, left = self.right, self.left
        if self.tilt:
            x, y = shape.at(s, "tilt")
            share = (x - y) / self.tilt         # +1 で左カーブの片勾配、-1 で右カーブの片勾配
            aim = -self.tilt if share > 0 else self.tilt
            share = abs(share)
            if right > 0 > left:                # 中央が高い断面は、外側の車線から先に起こす
                if aim < 0:
                    right += (aim - right) * share
                    left = min(left, right)
                else:
                    left += (aim - left) * share
                    right = max(right, left)
            else:
                right += (aim - right) * share
                left += (aim - left) * share
        return low, high, (self.low + self.high) / 2, right, left


def surface(section, u):
    """横の位置 u での路面の高さ（線の位置を 0 とする）"""
    _, _, middle, right, left = section

    def _raw(v):
        return (v - middle) * (left if v > middle else right)

    return _raw(u) - _raw(0.0)


def reversed_between(first, second, u, w):
    """横の位置 u から w へ進むとき、次の断面が後ろへ戻ってしまうか"""
    p, n, q, m = first[0], first[1], second[0], second[1]
    dx, dy = q[0] - p[0], q[1] - p[1]
    # 拡幅で端が横へ動く分は、進む向きには影響しない量として除く
    ex, ey = dx + (m[0] - n[0]) * (u + w) / 2, dy + (m[1] - n[1]) * (u + w) / 2
    return ex * dx + ey * dy <= (dx * dx + dy * dy) * 1e-3


def station_places(length, closed, interval, first=0.0, ends=True):
    """横断面の線を入れる位置（始点からの距離）。測点の数字が interval の倍数になる所と、始点・終点

    first = 始点の測点（始点が 0 でない道路のとき）。長さの単位はどれも同じにそろえる
    """
    slack = interval * 1e-4
    number = math.ceil((first - slack) / interval)
    out = []
    while number * interval - first <= length + slack:
        out.append(min(max(number * interval - first, 0.0), length))
        number += 1
    if ends:
        if not out or out[0] > slack:
            out.insert(0, 0.0)
        if length - out[-1] > slack:
            out.append(length)
    if closed and len(out) > 1 and length - out[-1] <= slack:
        out.pop()                       # 一周する道路では、終点は始点と同じ場所
    return out


def station_name(metres, style="no", unit=20.0):
    """測点の書き方。"no" なら No.3+5.5（unit m ごとに番号が進む）、"km" なら 0+065.5"""
    unit = 1000.0 if style == "km" else unit
    metres = round(metres, 2) + 0.0
    number = math.floor(metres / unit + 1e-9)
    rest = max(round(metres - number * unit, 2), 0.0)
    if style == "km":
        whole = f"{rest:06.2f}".rstrip("0").rstrip(".") if rest % 1 else f"{rest:03.0f}"
        return f"{number}+{whole}"
    return f"No.{number}" + (f"+{rest:.2f}".rstrip("0").rstrip(".") if rest else "")


def cross_line(node, over):
    """横断面の線の点（左から右へ）。路面の折れ目を通り、両端を over だけ路面の外へ水平に伸ばす"""
    (x, y, z), normal, _, sec = node
    size = math.hypot(*normal)
    low, high, middle = sec[0], sec[1], sec[2]
    spots = [(high + over / size, high), (high, high), (middle, middle), (low, low), (low - over / size, low)]
    if over <= 0:
        spots = spots[1:-1]
    return [(x + normal[0] * u, y + normal[1] * u, z + surface(sec, w)) for u, w in spots]


def full_columns(crown):
    """道路の全幅。crown なら中央にも折れ目を入れる"""
    if crown:
        return lambda sec: (sec[0], sec[2], sec[1])
    return lambda sec: (sec[0], sec[1])


def band(nodes, closed, columns, top, bottom):
    """路面に沿った帯を、多角形の面の一覧にする

    columns(断面) = 横の位置（右から左）。top / bottom = 路面からの高さ。
    面の向きは外側にそろえる。戻り値: (点の一覧, [点の番号, ...] の一覧)
    """
    rows = nodes[:-1] if closed else nodes
    m, c = len(rows), len(columns(nodes[0][3]))
    verts = []
    for p, n, _, sec in rows:
        for level in (top, bottom):
            for u in columns(sec):
                verts.append((p[0] + n[0] * u, p[1] + n[1] * u, p[2] + surface(sec, u) + level))

    def _id(i, low, j):
        return (i % m) * 2 * c + (c if low else 0) + j

    faces = []

    def _quad(a, b, d, e):
        """平らなら四角形1枚、ねじれていれば三角形2枚"""
        pa, pb, pd, pe = (verts[k] for k in (a, b, d, e))
        v1, v2, v3 = ([q[k] - pa[k] for k in range(3)] for q in (pb, pd, pe))
        cross = (v1[1] * v2[2] - v1[2] * v2[1], v1[2] * v2[0] - v1[0] * v2[2], v1[0] * v2[1] - v1[1] * v2[0])
        size = math.sqrt(sum(x * x for x in cross)) or 1.0
        if abs(sum(x * y for x, y in zip(cross, v3))) / size < 1e-6:
            faces.append((a, b, d, e))
        else:
            faces.append((a, b, d))
            faces.append((a, d, e))

    for i in range(m if closed else m - 1):
        k = i + 1
        for j in range(c - 1):
            _quad(_id(i, 0, j), _id(k, 0, j), _id(k, 0, j + 1), _id(i, 0, j + 1))
            _quad(_id(i, 1, j), _id(i, 1, j + 1), _id(k, 1, j + 1), _id(k, 1, j))
        faces.append((_id(i, 0, 0), _id(i, 1, 0), _id(k, 1, 0), _id(k, 0, 0)))
        faces.append((_id(i, 0, c - 1), _id(k, 0, c - 1), _id(k, 1, c - 1), _id(i, 1, c - 1)))
    if not closed:
        faces.append(tuple(_id(0, 0, j) for j in range(c)) + tuple(_id(0, 1, j) for j in reversed(range(c))))
        e = m - 1
        faces.append(tuple(_id(e, 1, j) for j in range(c)) + tuple(_id(e, 0, j) for j in reversed(range(c))))
    return verts, faces


def volume(verts, faces):
    """閉じた面の体積（外向きなら正）"""
    x0, y0, z0 = verts[0]
    total = 0.0
    for f in faces:
        p = [(verts[i][0] - x0, verts[i][1] - y0, verts[i][2] - z0) for i in f]
        for a, b in zip(p[1:], p[2:]):
            o = p[0]
            total += (o[0] * (a[1] * b[2] - a[2] * b[1]) - o[1] * (a[0] * b[2] - a[2] * b[0])
                      + o[2] * (a[0] * b[1] - a[1] * b[0]))
    return total / 6.0


def plan_area(nodes):
    """真上から見た道路の面積"""
    total = 0.0
    for (p, n, _, a), (q, m, _, b) in zip(nodes, nodes[1:]):
        c = [(p[0] + n[0] * a[0], p[1] + n[1] * a[0]), (q[0] + m[0] * b[0], q[1] + m[1] * b[0]),
             (q[0] + m[0] * b[1], q[1] + m[1] * b[1]), (p[0] + n[0] * a[1], p[1] + n[1] * a[1])]
        o = c[0]
        c = [(x - o[0], y - o[1]) for x, y in c]
        total += abs(sum(s[0] * t[1] - s[1] * t[0] for s, t in zip(c, c[1:] + c[:1]))) / 2
    return total

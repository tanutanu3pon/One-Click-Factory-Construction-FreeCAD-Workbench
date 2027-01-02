# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Track.py
"""鉄道の軌道の断面・カント・枕木の位置と数量の計算（FreeCAD がなくても動く）。長さは mm

横の位置 u は、進む方向の左が +。軌道の断面の点は (a, q) で、a は軌道の中心からの横の距離、q は内側のレールの上の面からの高さ。
カントは、左へ曲がる所が +。内側のレールの高さはそのままで、外側のレールを上げる。
"""
import bisect
import functools
import math

import Core.RoadGeometry as RoadGeometry

JR, PRIVATE, BULLET, TRAM = range(4)             # 在来線・私鉄・新幹線・路面電車
BALLAST, SLAB, PAVED = range(3)                  # 砂利の道床・スラブ軌道・道路の中
# レール: (日本語, 英語, 高さ, 底の幅, 頭の幅, 腹の厚さ, 頭の深さ, 底の厚さ, 断面積 cm2, 1 m の重さ kg)
RAILS = {
    "60": ("60 kg レール", "60 kg rail", 174.0, 145.0, 65.0, 16.5, 49.0, 30.1, 77.5, 60.8), "50N": ("50 kgN レール", "50 kgN rail", 153.0, 127.0, 65.0, 15.0, 49.0, 30.0, 64.02, 50.4),
    "40N": ("40 kgN レール", "40 kgN rail", 140.0, 122.0, 64.0, 14.0, 41.0, 25.5, 52.01, 40.9), "37A": ("37 kg レール", "37 kg rail", 122.24, 122.24, 62.71, 13.49, 36.12, 21.43, 47.33, 37.2),
    "30A": ("30 kg レール", "30 kg rail", 107.95, 107.95, 60.33, 12.3, 31.0, 19.0, 38.26, 30.1),
}
# 枕木: (日本語, 英語, 長さ, 底の幅, 上の幅, 高さ, コンクリートか)
SLEEPERS = {
    "pc3": ("PC枕木 3号（長さ 2,000）", "Concrete, No. 3 (2,000 long)", 2000.0, 240.0, 180.0, 174.0, True), "pc6": ("PC枕木 6号（長さ 2,000）", "Concrete, No. 6 (2,000 long)", 2000.0, 240.0, 180.0, 200.0, True),
    "pcw": ("PC枕木 標準軌（長さ 2,400）", "Concrete, standard gauge (2,400 long)", 2400.0, 240.0, 180.0, 190.0, True), "pc3t": ("PC枕木 新幹線 3T（長さ 2,400）", "Concrete, Shinkansen 3T (2,400 long)", 2400.0, 300.0, 230.0, 219.0, True),
    "wood": ("木の枕木（長さ 2,100）", "Wood (2,100 long)", 2100.0, 200.0, 200.0, 140.0, False), "woodw": ("木の枕木 標準軌（長さ 2,400）", "Wood, standard gauge (2,400 long)", 2400.0, 200.0, 200.0, 140.0, False),
    "woodn": ("木の枕木 ナローゲージ（長さ 1,500）", "Wood, narrow gauge (1,500 long)", 1500.0, 180.0, 180.0, 130.0, False),
}
GAUGES = (762, 1067, 1372, 1435)
# 種類: (日本語, 英語, つくり, 軌間, レール, 枕木, 25 m の本数, 枕木の下の道床, 曲線の半径 m, 速さ km/h, カントの上限, 線路の間隔)
KINDS = {
    JR: (("幹線（50 kgN・PC枕木）", "Main line (50 kgN, concrete sleepers)", BALLAST, 1067, "50N", "pc3", 39, 250, 400, 90, 105, 3800), ("主要な幹線（60 kg・PC枕木）", "Trunk line (60 kg, concrete sleepers)", BALLAST, 1067, "60", "pc6", 43, 250, 600, 120, 105, 3800),
         ("ローカル線（40 kgN・木の枕木）", "Local line (40 kgN, wood sleepers)", BALLAST, 1067, "40N", "wood", 37, 200, 250, 60, 105, 3800)),
    PRIVATE: (("標準軌 1,435 mm（京急・阪急・近鉄など）", "Standard gauge 1,435 mm (Keikyu, Hankyu, Kintetsu etc.)", BALLAST, 1435, "50N", "pcw", 41, 250, 300, 80, 150, 3800), ("狭軌 1,067 mm（多くの私鉄）", "Narrow gauge 1,067 mm (most private railways)", BALLAST, 1067, "50N", "pc3", 39, 250, 300, 80, 105, 3800),
              ("1,372 mm（京王線など）", "1,372 mm (Keio Line etc.)", BALLAST, 1372, "50N", "pcw", 41, 250, 300, 80, 130, 3800), ("ナローゲージ 762 mm（軽便鉄道）", "Light railway, 762 mm", BALLAST, 762, "30A", "woodn", 37, 150, 100, 35, 50, 3200)),
    BULLET: (("バラスト軌道（砂利と枕木）", "Ballasted track (ballast and sleepers)", BALLAST, 1435, "60", "pc3t", 43, 300, 2500, 210, 180, 4300), ("スラブ軌道（コンクリートの板。枕木なし）", "Slab track (concrete slabs, no sleepers)", SLAB, 1435, "60", "pc3t", 40, 300, 4000, 260, 180, 4300)),
    TRAM: (("道路の中を走る軌道（併用軌道）", "In the road (street running)", PAVED, 1067, "50N", "pc3", 37, 150, 30, 20, 0, 3000), ("専用の軌道（砂利と枕木）", "Own right of way (ballast and sleepers)", BALLAST, 1067, "50N", "pc3", 37, 200, 50, 40, 60, 3200)),
}
LEAST = {JR: 160, PRIVATE: 160, BULLET: 400}     # いちばん小さい曲線の半径（m）
STEEPEST = {JR: 35, PRIVATE: 35, BULLET: 25}     # いちばん急な勾配（千分率）
PAD, PLATE = 10.0, 40.0                          # レールの下の板: 枕木・スラブ
SHOW = 30.0                                      # 枕木が道床から出る高さ
SLAB_SIZE, MORTAR, BASE_WIDE, KNOB = (4950.0, 2340.0, 160.0), 50.0, 2800.0, 520.0      # 軌道スラブ、てん充層、路盤コンクリートの幅、突起の直径
PITCH = 5000.0                                   # スラブ1枚の割り付け
EDGE, GROOVE = 600.0, 40.0                       # 道路の中の軌道: レールの外の舗装、車輪の溝の幅
VERGE = 500.0                                    # 路盤の、道床より外の出


class TrackError(ValueError):
    """reason は bend / line / many / narrow のどれか"""
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def area(loop):
    """多角形の (面積, 重心の横の位置)"""
    total = first = 0.0
    for a, b in zip(loop, loop[1:] + loop[:1]):
        k = a[0] * b[1] - b[0] * a[1]
        total += k / 2
        first += (a[0] + b[0]) * k / 6
    return abs(total), first / total if total else 0.0


@functools.lru_cache(maxsize=None)
def rail_section(key):
    """レールの断面 [(横, 上の面からの高さ), ...]。簡単な折れ線にして、断面積が本物と同じになるように底の端の厚さを決める"""
    _ja, _en, h, b, c, w, deep, foot, cm2, _kg = RAILS[key]

    def _loop(edge):
        half = [(b / 2, 0.0), (b / 2, edge), (w / 2 + 9, foot * 0.74), (w / 2, foot * 0.74 + 9), (w / 2, h - deep - 4), (c / 2, h - deep + (c - w) / 8 + 2), (c / 2, h - 9), (c / 2 - 7, h - 1.5), (c / 2 - 18, h)]
        return [(x, z - h) for x, z in half] + [(-x, z - h) for x, z in reversed(half)]
    low, high = 3.0, foot
    for _i in range(40):
        mid = (low + high) / 2
        low, high = (mid, high) if area(_loop(mid))[0] < cm2 * 100 else (low, mid)
    return _loop(low)


class Shape:
    """断面の寸法。v = {"kind", "gauge", "rail", "sleeper", "deep", "shoulder", "fill", "soil", "base", "lines", "apart", ...}"""
    def __init__(self, v):
        self.v, self.kind = v, v["kind"]
        rail = RAILS[v["rail"]]
        self.rail_high, self.foot, self.head = rail[2], rail[3], rail[4]
        self.centers = v["gauge"] + self.head           # 左右のレールの中心の間
        self.seat = -(self.rail_high + (PLATE if self.kind == SLAB else PAD))      # 枕木・スラブの上の面
        self.long, self.wide, self.top, self.tall = SLEEPERS[v["sleeper"]][2:6]
        if self.long < self.centers + self.foot + 100 and self.kind != SLAB:
            raise TrackError("narrow")
        if self.kind == SLAB:
            self.depth = -self.seat + SLAB_SIZE[2] + MORTAR + v["base"]
        else:
            self.depth = -self.seat + self.tall + v["deep"]
        self.sides = [0.0] if v["lines"] == 1 else [-v["apart"] / 2, v["apart"] / 2]
        reach = {BALLAST: self.long / 2 + v["shoulder"], SLAB: BASE_WIDE / 2, PAVED: self.centers / 2 + EDGE}[self.kind]
        self.half = reach
        slope = v["fill"] * (self.depth + self.seat + 200) if self.kind == BALLAST else 0.0
        self.reach = max(self.sides) + reach + slope + (VERGE if v["soil"] > 0 else 0.0)

    def turn(self, side, cant, a, q):
        """軌道の断面の点 → (u, 路面の基準からの高さ)。カントの分だけ、内側のレールを中心に傾ける"""
        if not cant:
            return side + a, q
        t = math.asin(max(-0.3, min(0.3, cant / self.centers)))
        inner = math.copysign(self.centers / 2, cant)
        x = a - inner
        return side + inner + x * math.cos(t) + q * math.sin(t), -x * math.sin(t) + q * math.cos(t)

    def parts(self, cant):
        """線に沿って伸びる部品の断面: {鍵: [輪郭, ...]}。高さは、内側のレールの上の面が 0"""
        v, low = self.v, -self.depth
        move = lambda side, loop: [self.turn(side, cant, a, q) for a, q in loop]
        out = {"rail": []}
        for side in self.sides:
            for s in (-1, 1):
                out["rail"].append(move(side, [(s * self.centers / 2 + x, z) for x, z in rail_section(v["rail"])]))
        ends = None
        if self.kind == BALLAST:
            top = []
            for side in self.sides:
                top += [self.turn(side, cant, s * self.half, self.seat - SHOW) for s in (-1, 1)]
            right, left = top[0], top[-1]
            feet = (right[0] - v["fill"] * (right[1] - low), left[0] + v["fill"] * (left[1] - low))
            out["ballast"] = [[(feet[0], low)] + top + [(feet[1], low)]]
            ends = feet
        elif self.kind == SLAB:
            under = self.seat - SLAB_SIZE[2]
            out["mortar"], out["base"] = [], []
            for side in self.sides:
                w = SLAB_SIZE[1] / 2
                out["mortar"].append(move(side, [(-w, under - MORTAR), (w, under - MORTAR), (w, under), (-w, under)]))
                a, b = (self.turn(side, cant, s * BASE_WIDE / 2, under - MORTAR) for s in (-1, 1))
                out["base"].append([(a[0], low), (b[0], low), b, a])
            ends = (out["base"][0][0][0], out["base"][-1][1][0])
        else:
            inner = min(v["gauge"] / 2 - GROOVE, self.centers / 2 - self.foot / 2 - 5)
            step = -(self.rail_high - RAILS[v["rail"]][7] - 5)
            out["pave"] = []
            for side in self.sides:
                out["pave"].append([(side - inner, self.seat), (side + inner, self.seat), (side + inner, 0.0), (side - inner, 0.0)])
                for s in (-1, 1):
                    far = self.half if side == 0 or s * side > 0 else v["apart"] / 2
                    near, foot = self.centers / 2 + self.head / 2 + 1, self.centers / 2 + self.foot / 2 + 5
                    loop = [(foot, self.seat), (far, self.seat), (far, 0.0), (near, 0.0), (near, step), (foot, step)]
                    out["pave"].append([(side + s * x, z) for x, z in (loop if s > 0 else loop[::-1])])
            ends = (min(self.sides) - self.half, max(self.sides) + self.half)
            out["bed"] = [[(ends[0], low), (ends[1], low), (ends[1], self.seat), (ends[0], self.seat)]]
        if v["soil"] > 0:
            a, b = ends[0] - VERGE, ends[1] + VERGE
            out["soil"] = [[(a, low - v["soil"]), (b, low - v["soil"]), (b, low), (a, low)]]
        return out


# ---------------------------------------------------------------- 線に沿った並び
def cant_for(v, radius):
    """半径（m）の曲線に付けるカント（mm）。C = G V^2 / (127 R)"""
    if v["cant_way"] == 0 or v["kind"] == PAVED:
        return 0.0
    if v["cant_way"] == 2:
        return v["cant"]
    return min(v["gauge"] * v["speed"] ** 2 / (127 * max(radius, 1.0)), v["most"])


def _limited(values, step, run, loop):
    """となりとの差を step / run までにする。急に変わる所は、境目の前後へ半分ずつ広げる"""
    if loop:
        values = values[:-1] * 3
    most = step / (run / 2)
    low, high = list(values), list(values)
    for order in (range(1, len(values)), range(len(values) - 2, -1, -1)):
        back = -1 if order.step == 1 else 1
        for i in order:
            low[i] = min(low[i], low[i + back] + most)
            high[i] = max(high[i], high[i + back] - most)
    out = [(a + b) / 2 for a, b in zip(low, high)]
    if loop:
        n = len(out) // 3
        out = out[n:2 * n] + [out[n]]
    return out


class Path:
    """1本の線。places = [(点, 左向きの法線, 距離, カント, 曲率), ...]。点は線の高さのまま"""
    def __init__(self, points, marks, closed, shape, grade=None, cuts=(), most=1500):
        self.shape, self.closed = shape, closed
        v, wide = shape.v, shape.reach
        if closed:                                      # 輪の線は、始まりの点で切る
            points, marks = points + points[:1], marks + marks[:1]
        section = RoadGeometry.Section(-wide, wide)
        route = RoadGeometry.Route(points, marks, False, section, grade, None, cuts)
        if route.tight() or any(m is None for m in marks[1:-1]):
            raise TrackError("bend")
        nodes = route.nodes
        self.length = nodes[-1][2]
        bends = []
        for a, b in zip(nodes, nodes[1:]):
            turn = math.atan2(a[1][0] * b[1][1] - a[1][1] * b[1][0], a[1][0] * b[1][0] + a[1][1] * b[1][1])
            bends.append(turn / (b[2] - a[2]) if abs(turn) > 1e-7 else 0.0)
        self.tightest = 1 / max(abs(k) for k in bends) / 1000 if any(bends) else math.inf
        far = [n[2] for n in nodes]
        table = None
        if any(bends) and cant_for(v, self.tightest) > 0:
            count = max(2, min(4000, int(self.length / 500) + 1))
            step = self.length / (count - 1)
            want = []
            for i in range(count):
                k = bends[min(max(bisect.bisect_right(far, i * step) - 1, 0), len(bends) - 1)]
                want.append(math.copysign(cant_for(v, 1 / abs(k) / 1000), k) if k else 0.0)
            cant = _limited(want, step, v["run"], closed)
            table = [i * step for i in range(count)], cant
            extra = self._corners(*table)
            route = RoadGeometry.Route(points, marks, False, section, grade, None, sorted(set(cuts) | set(extra)))
            nodes = route.nodes
        if len(nodes) > most:
            raise TrackError("many")
        self.places = []
        for p, n, s, _sec in nodes:
            k = bends[min(max(bisect.bisect_right(far, s + 1e-6) - 1, 0), len(bends) - 1)]
            self.places.append((p, n, s, self._read(table, s), k))
        self.far = [q[2] for q in self.places]
        self.cant = max(abs(q[3]) for q in self.places)
        self.steep = max(abs(b[0][2] - a[0][2]) / (b[2] - a[2]) for a, b in zip(self.places, self.places[1:])) * 1000

    @staticmethod
    def _corners(far, cant, room=2.0):
        """カントの折れ線を、room（mm）以内のずれで間引いた位置"""
        keep, first = [0], 0
        while first < len(far) - 1:
            last, low, high = first + 1, -math.inf, math.inf
            for j in range(first + 1, len(far)):
                d = far[j] - far[first]
                t = (cant[j] - cant[first]) / d
                if not low - 1e-12 <= t <= high + 1e-12:
                    break
                low, high, last = max(low, t - room / d), min(high, t + room / d), j
            keep.append(last)
            first = last
        return [far[i] for i in keep[1:-1]]

    @staticmethod
    def _read(table, s):
        if table is None:
            return 0.0
        far, cant = table
        i = min(max(bisect.bisect_right(far, s) - 1, 0), len(far) - 2)
        return cant[i] + (cant[i + 1] - cant[i]) * (s - far[i]) / (far[i + 1] - far[i])

    def at(self, s):
        """距離 s の所: (点, 法線, 距離, カント, 曲率)"""
        i = min(max(bisect.bisect_right(self.far, s) - 1, 0), len(self.places) - 2)
        a, b = self.places[i], self.places[i + 1]
        t = (s - a[2]) / (b[2] - a[2])
        n = [a[1][j] + (b[1][j] - a[1][j]) * t for j in (0, 1)]
        return tuple(a[0][j] + (b[0][j] - a[0][j]) * t for j in range(3)), tuple(n), s, a[3] + (b[3] - a[3]) * t, a[4]

    def level(self, place):
        """内側のレールの上の面の高さ"""
        return place[0][2] + (0.0 if self.shape.v["level"] == 1 else self.shape.depth)

    def world(self, place, u, z):
        (x, y, _h), n = place[0], place[1]
        return x + n[0] * u, y + n[1] * u, self.level(place) + z

    def stand(self, s, side, q):
        """枕木などを置く向き: (原点, 進む向き, 左向き, 上向き)。q は、傾けた断面での高さ"""
        place, shape = self.at(s), self.shape
        size = math.hypot(*place[1])
        place = (place[0], (place[1][0] / size, place[1][1] / size)) + place[2:]
        zero, one = (self.world(place, *shape.turn(side, place[3], a, q)) for a in (0.0, 1000.0))
        y = _unit([b - a for a, b in zip(zero, one)])
        i = min(max(bisect.bisect_right(self.far, s) - 1, 0), len(self.places) - 2)
        a, b = self.places[i], self.places[i + 1]
        x = [place[1][1], -place[1][0], (b[0][2] - a[0][2]) / (b[2] - a[2])]
        dot = sum(p * r for p, r in zip(x, y))
        x = _unit([p - dot * r for p, r in zip(x, y)])
        z = [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]]
        return zero, x, y, z

    def sleepers(self):
        """枕木の位置（始まりからの距離）"""
        gap = 25000.0 / self.shape.v["count"]
        many = max(1, int(round(self.length / gap)))
        return [(i + 0.5) * self.length / many for i in range(many)]

    def slabs(self):
        """スラブ1枚ずつの (中心の距離, 割り付けの長さ)"""
        many = max(1, int(round(self.length / PITCH)))
        return [((i + 0.5) * self.length / many, self.length / many) for i in range(many)]


def _unit(p):
    size = math.sqrt(sum(c * c for c in p))
    return [c / size for c in p]


def quantities(paths):
    """全部の線の数量（m, 本, 枚, m3, t）"""
    shape = paths[0].shape
    v, out = shape.v, {"length": 0.0, "track": 0.0, "rail": 0.0, "sleepers": 0, "fasteners": 0, "slabs": 0}
    solid = {}
    for path in paths:
        many = len(shape.sides)
        out["length"] += path.length / 1000
        cuts = [shape.parts(p[3]) for p in path.places]
        for key in cuts[0]:
            for i in range(len(cuts[0][key])):
                for a, b, one, two in zip(path.places, path.places[1:], cuts, cuts[1:]):
                    (s1, u1), (s2, u2) = area(one[key][i]), area(two[key][i])
                    p, q = ((n[0][0] + n[1][0] * u, n[0][1] + n[1][1] * u, n[0][2]) for n, u in ((a, u1), (b, u2)))
                    far = math.dist(p[:2], q[:2])
                    solid[key] = solid.get(key, 0.0) + (s1 + s2) / 2 * far / 1e9
                    if key == "rail":
                        out["rail"] += math.dist(p, q) / 1000
        if shape.kind == SLAB:
            out["slabs"] += len(path.slabs()) * many
            out["fasteners"] += len(path.slabs()) * many * 16
        else:
            out["sleepers"] += len(path.sleepers()) * many
            out["fasteners"] += len(path.sleepers()) * many * 2
    out["track"] = out["rail"] / 2
    out["steel"] = out["rail"] * RAILS[v["rail"]][9] / 1000
    bar = (shape.wide + shape.top) / 2 * shape.long / 1e9
    if "ballast" in solid:
        solid["ballast"] = max(0.0, solid["ballast"] - out["sleepers"] * bar * (shape.tall - SHOW))
    if "bed" in solid:
        solid["bed"] = max(0.0, solid["bed"] - out["sleepers"] * bar * shape.tall)
    solid.pop("rail")
    out.update(solid)
    return out

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/LWall.py
"""L形・逆L形・逆T形の擁壁の、割付・形の点・数量・安定のめやす（FreeCAD には依存しない）

長さは mm、力は kN、土の重さは kN/m3。断面は (d, z) で表す。
d = たて壁の前面からの距離（土の側が正）、z = 底版の下からの高さ。
"""
import math

KINDS = (("L形（底版が土の側）", "L-shaped (base under the soil)"), ("逆L形（底版が前の側）", "Reverse L (base in front)"), ("逆T形（底版が両側）", "Inverted T (base on both sides)"))
CONCRETE = 24.5         # 鉄筋コンクリートの重さ kN/m3
TONS = 2.5              # 同じく t/m3
MARGIN = 100.0          # 均しコンクリートと砕石を、底版より広げる長さ
HOLE_AREA = 3.0         # 水抜き穴は、壁の面 3 m2 に1か所以上（宅地造成・建築の規則）
CORNER = math.radians(15)
MAX_PIECES = 1000


class WallError(ValueError):
    """reason = 理由の名前（言葉は画面の側で決める）"""
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


# ---------------------------------------------------------------- 断面
def toe_of(v):
    """たて壁の前へ出る底版の長さ"""
    return 0.0 if v["kind"] == 0 else v["base"] - v["low"] if v["kind"] == 1 else v["toe"]


def check(v, tall):
    toe = toe_of(v)
    heel = v["base"] - toe - v["low"]
    if v["top"] > v["low"] + 1e-6:
        return "thin"
    if tall < v["slab"] + v["haunch"] + 100:
        return "low"
    if v["kind"] != 1 and heel < max(v["haunch"], 50) or v["kind"] == 1 and toe < max(v["haunch"], 50):
        return "base"
    return None


def section(v, tall):
    """コンクリートの断面の点（d の正の側から見て左回り）。高さが違っても、点の数は同じ"""
    toe, s, a = toe_of(v), v["slab"], v["haunch"]
    end = v["base"] - toe
    out = [(-toe, 0.0), (end, 0.0)]
    if v["kind"] != 1:
        out.append((end, s))
        if a > 0:
            out += [(v["low"] + a, s), (v["low"] + (v["top"] - v["low"]) * a / (tall - s), s + a)]
        else:
            out.append((v["low"], s))
    else:
        out.append((v["low"], s))
    out += [(v["top"], tall), (0.0, tall)]
    if toe > 0:
        if v["kind"] == 1 and a > 0:
            out += [(0.0, s + a), (-a, s)]
        else:
            out.append((0.0, s))
        out.append((-toe, s))
    return [p for i, p in enumerate(out) if math.dist(p, out[i - 1]) > 1e-6]


def bed(v, high, low):
    """底版の下の層の断面。high・low = 底版の下からの深さ"""
    toe = toe_of(v)
    a, b = -toe - MARGIN, v["base"] - toe + MARGIN
    return [(a, -low), (b, -low), (b, -high), (a, -high)]


def drain(v, tall):
    """裏込め砕石の断面（天端から 300 下がった所まで）"""
    s, w = v["slab"], v["drain"]
    top = max(s + v["haunch"] + 100, tall - 300)
    a = v["haunch"] if v["kind"] != 1 else 0.0

    def _back(z):
        return v["low"] + (v["top"] - v["low"]) * (z - s) / (tall - s)

    low = [(v["low"] + a, s), (_back(s + a), s + a)] if a > 0 else [(v["low"], s)]
    return [(v["low"] + a + w, s), (_back(top) + w, top), (_back(top), top)] + low[::-1]


def area(points):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) / 2


# ---------------------------------------------------------------- 割付
class Node:
    """継ぎ目または角。at = (x, y, z)、way = 土の側への向き（角では、長さが 1 より大きい）、tall = 擁壁の高さ"""
    def __init__(self, at, way, tall):
        self.at, self.way, self.tall = at, way, tall

    def put(self, d, z):
        return self.at[0] + self.way[0] * d, self.at[1] + self.way[1] * d, self.at[2] + z


class Piece:
    """a から b までの1つ。first = ここから新しいブロックが始まる（現場打ちの曲線は、1ブロックを細かく分ける）"""
    def __init__(self, a, b, first):
        self.a, self.b, self.first = a, b, first
        self.length = math.dist(a.at[:2], b.at[:2])
        self.u = tuple((q - p) / self.length for p, q in zip(a.at[:2], b.at[:2]))


def _bend(p, q, r):
    a, b = math.atan2(q[1] - p[1], q[0] - p[0]), math.atan2(r[1] - q[1], r[0] - q[0])
    return abs((b - a + math.pi) % math.tau - math.pi)


def _runs(points, closed):
    """線を、角ごとに分ける。ゆるい曲線は1つにつなげておく"""
    pts = [p for i, p in enumerate(points) if i == 0 or math.dist(p[:2], points[i - 1][:2]) > 1.0]
    if closed and len(pts) > 1 and math.dist(pts[0][:2], pts[-1][:2]) <= 1.0:
        pts.pop()
    if len(pts) < (3 if closed else 2):
        raise WallError("line")
    n = len(pts)

    def _corner(i):
        p, q, r = pts[i - 1], pts[i], pts[(i + 1) % n]
        turn = _bend(p, q, r)
        return turn > CORNER or turn > 0.005 and min(math.dist(p[:2], q[:2]), math.dist(q[:2], r[:2])) > 250

    if not closed:
        cuts = [0] + [i for i in range(1, n - 1) if _corner(i)] + [n - 1]
        return [pts[a:b + 1] for a, b in zip(cuts, cuts[1:])]
    cuts = [i for i in range(n) if _corner(i)] or [0]
    pts = pts[cuts[0]:] + pts[:cuts[0]] + [pts[cuts[0]]]
    cuts = [c - cuts[0] for c in cuts] + [n]
    return [pts[a:b + 1] for a, b in zip(cuts, cuts[1:])]


def _split(run, block, equal, corners=(False, False)):
    """1区間を block の長さで割る: ([点, ...], [そこから新しいブロックが始まるか, ...])
    equal（現場打ち）なら等分して、曲線では 10 度ごとに細かく分ける。そうでなければ1つだけ短くする。
    短い物が角に来ると、底版の内側がつぶれるので、角のない側の端へ、両端が角（corners）ならまん中へ置く"""
    away = [0.0]
    for a, b in zip(run, run[1:]):
        away.append(away[-1] + math.dist(a[:2], b[:2]))
    whole = away[-1]
    if equal:
        n = max(1, math.ceil(whole / block - 1e-6))
        turn = sum(_bend(p, q, r) for p, q, r in zip(run, run[1:], run[2:]))
        fine = max(1, math.ceil(turn / math.radians(10) / n - 1e-6))
        marks = [whole * i / (n * fine) for i in range(n * fine + 1)]
    else:
        n = int(whole / block + 1e-6)
        fine = 1
        marks = [block * i for i in range(n + 1)]
        if whole - marks[-1] > 50 or n == 0:
            marks.append(whole)
            full = len(marks) - 2                                       # 短くない物の数
            first = full if not corners[1] else full // 2 if corners[0] else 0
            marks[first + 1:] = [whole - block * (full - j) for j in range(first, full + 1)]
        marks[-1] = whole
    if len(marks) > MAX_PIECES:
        raise WallError("many")
    out, i = [], 0
    for s in marks:
        while i < len(run) - 2 and away[i + 1] < s:
            i += 1
        t = min(1.0, max(0.0, (s - away[i]) / (away[i + 1] - away[i])))
        out.append(tuple(p + (q - p) * t for p, q in zip(run[i], run[i + 1])))
    return out, [j % fine == 0 for j in range(len(marks) - 1)]


def layout(points, closed, v):
    """線に沿って並べる。戻り値: [Piece, ...]。線は、たて壁の前面の下"""
    spots, runs = [], []
    parts = _runs(points, closed)
    for number, run in enumerate(parts):
        cut, firsts = _split(run, v["block"], v["cast"], (closed or number > 0, closed or number < len(parts) - 1))
        spots += cut if not spots else cut[1:]
        runs += firsts
    if len(runs) > MAX_PIECES:
        raise WallError("many")
    if closed and len(spots) < 4:
        raise WallError("sharp")
    away = [0.0]
    for a, b in zip(spots, spots[1:]):
        away.append(away[-1] + math.dist(a[:2], b[:2]))
    side = 1 if v["left"] else -1
    normals = []
    for a, b in zip(spots, spots[1:]):
        size = math.dist(a[:2], b[:2])
        normals.append((-side * (b[1] - a[1]) / size, side * (b[0] - a[0]) / size))
    nodes = []
    for i, p in enumerate(spots):
        a = normals[i - 1] if i else normals[-1] if closed else normals[0]
        b = normals[i] if i < len(normals) else normals[0] if closed else normals[-1]
        k = 1 + a[0] * b[0] + a[1] * b[1]
        if k < 0.3:
            raise WallError("sharp")
        rate = away[i] / away[-1]
        if closed:                                          # 一周する線は、半分の所でいちばん先の高さにして、元に戻す
            rate = 1 - abs(1 - 2 * rate)
        nodes.append(Node(p, ((a[0] + b[0]) / k, (a[1] + b[1]) / k), v["tall"] + (v["tall2"] - v["tall"]) * rate))
    for node in nodes:
        bad = check(v, node.tall)
        if bad:
            raise WallError(bad)
    out = [Piece(a, b, first) for a, b, first in zip(nodes, nodes[1:], runs)]
    toe = toe_of(v)
    for piece in out:
        for d in (-toe - MARGIN, v["base"] - toe + MARGIN):
            p, q = piece.a.put(d, 0), piece.b.put(d, 0)
            if (q[0] - p[0]) * piece.u[0] + (q[1] - p[1]) * piece.u[1] < 5:
                raise WallError("sharp")
    return out


def holes(piece, v):
    """水抜き穴の中心の線: [(手前の点, 奥の点), ...]"""
    if not v["holes"]:
        return []
    tall = min(piece.a.tall, piece.b.tall)
    n = max(1, round(piece.length / v["hole_x"]))
    first = v["slab"] + v["hole_low"]
    out, z = [], first
    normal = (-piece.u[1], piece.u[0])                      # 壁に直角。継ぎ目の way は、角ではななめを向いている
    if normal[0] * piece.a.way[0] + normal[1] * piece.a.way[1] < 0:
        normal = (piece.u[1], -piece.u[0])
    while z <= tall - 200 or z == first:
        if z + v["hole"] / 2 < tall - 20:
            for i in range(n):
                t = (i + 0.5) / n
                at = [p + (q - p) * t for p, q in zip(piece.a.at, piece.b.at)]
                out.append(tuple((at[0] + normal[0] * d, at[1] + normal[1] * d, at[2] + z) for d in (-20.0, v["low"] + v["haunch"] + 20.0)))
        z += v["hole_z"]
    return out


# ---------------------------------------------------------------- 数量
def ring(piece, shape):
    """断面 shape(tall) を両端に置いた点の並び"""
    return [piece.a.put(*p) for p in shape(piece.a.tall)], [piece.b.put(*p) for p in shape(piece.b.tall)]


def volume(one, two):
    """2つの断面をつないだ立体の体積 [mm3]"""
    o = one[0]
    total = 0.0

    def _add(a, b, c):
        nonlocal total
        a, b, c = ([p - q for p, q in zip(x, o)] for x in (a, b, c))
        total += (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6

    n = len(one)
    for i in range(1, n - 1):
        _add(one[0], one[i + 1], one[i])
        _add(two[0], two[i], two[i + 1])
    for i in range(n):
        j = (i + 1) % n
        _add(one[i], one[j], two[j])
        _add(one[i], two[j], two[i])
    return abs(total)


def _quad(a, b, c, d):
    def _tri(p, q, r):
        u, w = [y - x for x, y in zip(p, q)], [y - x for x, y in zip(p, r)]
        return math.hypot(u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]) / 2
    return _tri(a, b, c) + _tri(a, c, d)


def quantities(pieces, v):
    """数量（m, m2, m3, t）"""
    out = {"length": 0.0, "concrete": 0.0, "form": 0.0, "lean": 0.0, "stone": 0.0, "mortar": 0.0, "drain": 0.0, "holes": 0, "face": 0.0, "count": {}}
    blocks = []
    for piece in pieces:
        one, two = ring(piece, lambda t: section(v, t))
        size = volume(one, two) / 1e9
        out["concrete"] += size
        out["length"] += piece.length / 1000
        out["face"] += piece.length * ((piece.a.tall + piece.b.tall) / 2 - v["slab"]) / 1e6
        found = len(holes(piece, v))
        out["holes"] += found
        flat = section(v, piece.a.tall)
        for i, (p, q) in enumerate(zip(flat, flat[1:] + flat[:1])):       # 型枠は、上向きと下向きの面を除いた側面
            if abs(q[1] - p[1]) > 1e-6:
                j = (i + 1) % len(flat)
                out["form"] += _quad(one[i], one[j], two[j], two[i]) / 1e6
        if piece.first:                                     # 継ぎ目ごとの、端の型枠
            out["form"] += area(section(v, piece.a.tall)) / 1e6
            blocks.append(0.0)
        blocks[-1] += piece.length
        m = v["mortar"]
        for key, high, low in (("mortar", 0.0, m), ("lean", m, m + v["lean"]), ("stone", m + v["lean"], m + v["lean"] + v["stone"])):
            if low - high > 0:
                out[key] += volume(*ring(piece, lambda t, high=high, low=low: bed(v, high, low))) / 1e9
        if v["drain"] > 0:
            out["drain"] += volume(*ring(piece, lambda t: drain(v, t))) / 1e9
    for size in blocks:
        out["count"][round(size)] = out["count"].get(round(size), 0) + 1
    if pieces:                                              # 終わりの端
        out["form"] += area(section(v, pieces[-1].b.tall)) / 1e6
    out["weight"] = out["concrete"] * TONS
    return out


# ---------------------------------------------------------------- 安定のめやす（常時、長さ 1 m あたり）
def stability(v, tall):
    """転倒・滑動・地面の反力。底版のうしろの端に立てた面に、ランキンの主働土圧がはたらくとする"""
    ka = math.tan(math.radians(45 - v["angle"] / 2)) ** 2
    toe = toe_of(v)
    h, base = tall / 1000, v["base"] / 1000
    shape = [((d + toe) / 1000, z / 1000) for d, z in section(v, tall)]      # つま先からの距離
    size = area(shape)
    middle = sum((a[0] + b[0]) * (a[0] * b[1] - b[0] * a[1]) for a, b in zip(shape, shape[1:] + shape[:1])) / (6 * size)
    down, moment = size * CONCRETE, size * CONCRETE * middle
    # 底版の上に乗る土
    s, a = v["slab"], v["haunch"] if v["kind"] != 1 else 0.0         # ハンチの所はコンクリートなので、土から除く
    wall = v["low"] + (v["top"] - v["low"]) * a / (tall - s)
    soil = [((toe + v["low"] + a) / 1000, s / 1000), (base, s / 1000), (base, h), ((toe + v["top"]) / 1000, h), ((toe + wall) / 1000, (s + a) / 1000)]
    mass = area(soil)
    if mass > 1e-9:
        x = sum((a[0] + b[0]) * (a[0] * b[1] - b[0] * a[1]) for a, b in zip(soil, soil[1:] + soil[:1])) / (6 * mass)
        down += mass * v["soil"]
        moment += mass * v["soil"] * x
    push = ka * (v["soil"] * h * h / 2 + v["load"] * h)
    turn = ka * (v["soil"] * h ** 3 / 6 + v["load"] * h * h / 2)

    def _press(n, m):
        """(偏心, いちばん大きい反力)"""
        x = (m - turn) / n
        e = base / 2 - x
        if x <= 0:
            return e, math.inf
        return e, n / base * (1 + 6 * abs(e) / base) if abs(e) <= base / 6 else 2 * n / (3 * min(x, base - x)) if x < base else math.inf

    e, q1 = _press(down, moment)
    wide = max(0.0, base - (toe + v["top"]) / 1000)          # 荷重が底版の上に乗るとき（反力が大きくなる）
    _e2, q2 = _press(down + v["load"] * wide, moment + v["load"] * wide * (base - wide / 2))
    return {"ka": ka, "push": push, "down": down, "turn": turn, "resist": moment, "over": moment / turn if turn > 1e-9 else math.inf,
            "e": e, "limit": base / 6, "slide": down * v["rub"] / push if push > 1e-9 else math.inf, "q": max(q1, q2)}


def stable(r, v):
    return r["over"] >= 1.5 and abs(r["e"]) <= r["limit"] and r["slide"] >= 1.5 and r["q"] <= v["bearing"]


def suggest(v, tall):
    """高さから、厚さと底版の幅のめやすを出す。見つからないときは None"""
    v = dict(v)
    v["low"] = max(150.0, math.ceil(tall * 0.08 / 10) * 10.0)
    v["top"] = max(150.0, math.ceil(tall * 0.05 / 10) * 10.0)
    v["slab"] = v["low"]
    v["haunch"] = 0.0 if tall < 1000 else 150.0 if tall < 3000 else 200.0 if tall < 5000 else 300.0
    base = math.ceil(tall * 0.35 / 50) * 50.0
    while base <= tall * 1.6:
        v["base"] = base
        v["toe"] = round(base * 0.2 / 50) * 50.0
        if check(v, tall) is None and stable(stability(v, tall), v):
            return v
        base += 50.0
    return None

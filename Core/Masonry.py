# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Masonry.py
"""間知ブロック積みと石積みの、割付・形の点・数量（FreeCAD には依存しない）

長さは mm。断面は (d, z) で表す: d = 基礎の上の前の角からの水平の距離（土の側が正）、z = 基礎の上からの高さ。
積み上げる面は (x, s) で表す: x = 線に沿った長さ、s = 斜めの面に沿った長さ（法長）。t = 面から直角に土の側へ入った深さ。
"""
import math
import random

import Core.LWall as LWall
from Core.LWall import Node, Piece, WallError, area, ring, volume

RECT, HEX, ROUGH, ROUND = range(4)
VALLEY, COURSE, RANDOM = range(3)
PATTERNS = (("谷積み（ななめに積む）", "Diagonal (tani-zumi)"), ("布積み（横にそろえて積む）", "Level courses (nuno-zumi)"), ("乱積み（ふぞろいに積む）", "Random (ran-zumi)"))
SURFACES = (("滑面（つるつる）", "Smooth"), ("割石の模様", "Split face"), ("自然石の模様（擬石）", "Natural stone texture"))

# (日本語, 英語, 面の幅, 面の高さ, 控え, 1 m2 あたりの個数, 1個の質量 kg, 1個の体積 m3, 1個あたりの胴込めコンクリート m3 か None, 形, 使える積み方)
BLOCKS = (
    ("長方形 400×250（JIS 2A）", "Rectangular 400×250 (JIS 2A)", 400, 250, 350, 10.0, 35.0, 0.0156, None, RECT, (VALLEY, COURSE)),
    ("長方形 420×280", "Rectangular 420×280", 420, 280, 350, 8.5, 41.2, 0.0179, None, RECT, (VALLEY, COURSE)),
    ("長方形 400×300", "Rectangular 400×300", 400, 300, 350, 8.3, 42.2, 0.01848, None, RECT, (VALLEY, COURSE)),
    ("長方形 450×300（JIS 6A・質量区分A）", "Rectangular 450×300 (JIS 6A, mass class A)", 450, 300, 350, 7.4, 48.8, 0.0211, None, RECT, (VALLEY, COURSE)),
    ("長方形 450×300（JIS 6B・質量区分B）", "Rectangular 450×300 (JIS 6B, mass class B)", 450, 300, 350, 7.4, 41.7, 0.0181, None, RECT, (VALLEY, COURSE)),
    ("正方形 330×330（JIS 9A）", "Square 330×330 (JIS 9A)", 330, 330, 350, 9.2, 39.0, 0.0172, None, RECT, (VALLEY, COURSE)),
    ("正六角形 1辺200（JIS 12A・亀甲）", "Hexagonal, 200 sides (JIS 12A)", 346.41, 400, 350, 9.6, 40.5, 0.0166, None, HEX, (COURSE,)),
    ("大型 1250×800・控350（1個/m²）", "Large 1250×800, 350 deep (1 per m²)", 1250, 800, 350, 1.0, 404.0, 0.1757, 0.178, RECT, (COURSE,)),
    ("大型 1250×800・控450（1個/m²）", "Large 1250×800, 450 deep (1 per m²)", 1250, 800, 450, 1.0, 425.0, 0.1848, 0.273, RECT, (COURSE,)),
    ("大型 1250×800・控500（1個/m²）", "Large 1250×800, 500 deep (1 per m²)", 1250, 800, 500, 1.0, 433.0, 0.1883, 0.320, RECT, (COURSE,)),
    ("大型 1250×800・控550（1個/m²）", "Large 1250×800, 550 deep (1 per m²)", 1250, 800, 550, 1.0, 450.0, 0.1957, 0.361, RECT, (COURSE,)),
)
# (日本語, 英語, 控え, 1 m2 あたりの個数, 胴込めの割合, 形, はじめの積み方)
STONES = (
    ("間知石 35（控35cm）", "Kenchi stone 35 (350 deep)", 350, 16.0, 1 / 2, RECT, VALLEY),
    ("間知石 45（控45cm）", "Kenchi stone 45 (450 deep)", 450, 11.0, 1 / 2, RECT, VALLEY),
    ("間知石 50（控50cm）", "Kenchi stone 50 (500 deep)", 500, 8.2, 1 / 2, RECT, VALLEY),
    ("間知石 60（控60cm）", "Kenchi stone 60 (600 deep)", 600, 6.25, 1 / 2, RECT, VALLEY),
    ("割石 30（控30cm）", "Split stone 30 (300 deep)", 300, 16.0, 1 / 2, ROUGH, COURSE),
    ("割石 35（控35cm）", "Split stone 35 (350 deep)", 350, 11.0, 1 / 2, ROUGH, COURSE),
    ("割石 40（控40cm）", "Split stone 40 (400 deep)", 400, 8.2, 1 / 2, ROUGH, COURSE),
    ("雑割石（控35cm）", "Rough split stone (350 deep)", 350, 13.0, 1 / 2, ROUGH, VALLEY),
    ("雑石（控30cm）", "Rubble (300 deep)", 300, 21.0, 1 / 2, ROUGH, RANDOM),
    ("雑石（控35cm）", "Rubble (350 deep)", 350, 16.0, 1 / 2, ROUGH, RANDOM),
    ("雑石（控40cm）", "Rubble (400 deep)", 400, 14.0, 1 / 2, ROUGH, RANDOM),
    ("玉石（控25cm）", "Cobble (250 deep)", 250, 25.0, 1 / 3, ROUND, RANDOM),
    ("玉石（控30cm）", "Cobble (300 deep)", 300, 17.0, 1 / 3, ROUND, RANDOM),
    ("玉石（控35cm）", "Cobble (350 deep)", 350, 13.0, 1 / 3, ROUND, RANDOM),
    ("野面石（大きな自然石・控50cm）", "Large field stone (500 deep)", 500, 4.0, 1 / 3, ROUND, RANDOM),
)
LIP = 50.0              # ブロックの前の、まっすぐな部分の厚さ
STONE_TON = 2.6         # 石の重さ t/m3
TWINS = 24              # 石の表情の種類。同じ輪郭の石は、この数だけ作って使い回す
MAX_CELLS = 3000
MAX_PIECES = 1000
CREST, GROUND, TOP = 0, 1, 2


def slant(v):
    """斜めの長さ ÷ 高さ"""
    return math.sqrt(1 + v["slope"] ** 2)


def deep(v):
    """石・ブロックと、裏込めコンクリートを合わせた厚さ（面に直角）"""
    return v["depth"] + v["back"]


def standard(tall, cut):
    """高さから決める、よくある勾配と裏込めコンクリートの厚さ: (勾配, 厚さ, 高さの範囲に入っているか)"""
    steps = ((1500, 0.3), (3000, 0.3), (5000, 0.4), (7000, 0.5)) if cut else ((1500, 0.3), (3000, 0.4), (5000, 0.5))
    slope = next((n for limit, n in steps if tall <= limit), 0.5)
    return slope, {0.3: 100.0, 0.4: 150.0, 0.5: 200.0}[slope], tall <= steps[-1][0]


# ---------------------------------------------------------------- 断面
def _up(value):
    return math.ceil((value - 1.0) / 10) * 10.0


def footing(v):
    """基礎コンクリートの断面。上の面は、石・ブロックが直角に乗るように、うしろへ下がる"""
    q, n = slant(v), v["slope"]
    x, z = deep(v) / q, deep(v) * n / q
    back, low = max(_up(x), x + 1), _up(z) + v["foot"]
    return [(-v["toe"], -low), (back, -low), (back, -z), (x, -z), (0.0, 0.0), (-v["toe"], 0.0)]


def gravel(v):
    """基礎砕石の断面"""
    shape = footing(v)
    a, b, z = shape[0][0] - v["spread"], shape[1][0] + v["spread"], shape[0][1]
    return [(a, z - v["gravel"]), (b, z - v["gravel"]), (b, z), (a, z)]


def _slab(v, tall, a, b):
    """面から a～b の深さの、斜めの板の断面。下は面に直角、上は水平"""
    q, n = slant(v), v["slope"]
    top = tall - v["cap"]
    return [(a / q, -a * n / q), (b / q, -b * n / q), (n * top + b * q, top), (n * top + a * q, top)]


def lip(v):
    """前の、まっすぐな部分の厚さ。中が空いている軽いブロックは、うすくする"""
    return min(LIP, v["depth"] * (0.08 if v["body"] < 0.45 else 0.25))


def filling(v, tall):
    return _slab(v, tall, lip(v), v["depth"])


def backing(v, tall):
    return _slab(v, tall, v["depth"], deep(v))


def whole(v, tall):
    return _slab(v, tall, 0.0, deep(v))


def cap(v, tall):
    """天端コンクリートの断面"""
    n, wide = v["slope"], (deep(v) + (v["drain"] if v["wide"] else 0.0)) * slant(v)
    low = tall - v["cap"]
    return [(n * low, low), (n * low + wide, low), (n * tall + wide, tall), (n * tall, tall)]


def drain(v, tall):
    """裏込め材の断面。盛土では、うしろの面を 1:(N-0.1) にして、下ほど厚くする"""
    q, n = slant(v), v["slope"]
    top = tall - v["cap"]
    low = min(v["bury"], top - 100)
    back = n * top + (deep(v) + v["drain"]) * q
    return [(n * low + deep(v) * q, low), (back - (n if v["cut"] else n - 0.1) * (top - low), low), (back, top), (n * top + deep(v) * q, top)]


def check(v, tall):
    if tall < v["cap"] + max(300.0, v["bury"] + 100):
        return "low"
    if v["slope"] * tall > 100000 or v["depth"] < 100:
        return "depth"
    return None


# ---------------------------------------------------------------- 割付
def _runs(points, closed):
    """線を、角ごとに分ける。細かい点の並びの曲線は、1つにつなげておく"""
    pts = [p for i, p in enumerate(points) if i == 0 or math.dist(p[:2], points[i - 1][:2]) > 1.0]
    if closed and len(pts) > 1 and math.dist(pts[0][:2], pts[-1][:2]) <= 1.0:
        pts.pop()
    if len(pts) < (3 if closed else 2):
        raise WallError("line")
    n = len(pts)

    def _corner(i):
        p, q, r = pts[i - 1], pts[i], pts[(i + 1) % n]
        turn = LWall._bend(p, q, r)
        return turn > LWall.CORNER or turn > 0.005 and min(math.dist(p[:2], q[:2]), math.dist(q[:2], r[:2])) > 2000

    if closed:
        cuts = [i for i in range(n) if _corner(i)] or [0]
        pts = pts[cuts[0]:] + pts[:cuts[0]] + [pts[cuts[0]]]
        cuts = [c - cuts[0] for c in cuts] + [n]
    else:
        cuts = [0] + [i for i in range(1, n - 1) if _corner(i)] + [n - 1]
    return [pts[a:b + 1] for a, b in zip(cuts, cuts[1:])]


def _marks(run):
    """1区間を分ける点。曲線は、ずれが 30 mm までで 8 度以下になるように分ける。線の傾きが変わる所でも分ける"""
    away = [0.0]
    for a, b in zip(run, run[1:]):
        away.append(away[-1] + math.dist(a[:2], b[:2]))
    end = away[-1]
    turn = sum(LWall._bend(p, q, r) for p, q, r in zip(run, run[1:], run[2:]))
    n = 1
    if turn > math.radians(0.5):
        step = min(math.radians(8), 2 * math.acos(max(0.0, 1 - 30.0 * turn / end)))
        n = max(1, math.ceil(turn / step - 1e-6))
    marks = [end * i / n for i in range(n + 1)]
    grade = None
    for i, (a, b) in enumerate(zip(run, run[1:])):
        now = (b[2] - a[2]) / (away[i + 1] - away[i])
        if grade is not None and abs(now - grade) > 0.003 and min(abs(away[i] - m) for m in marks) > 300:
            marks.append(away[i])
        grade = now if grade is None or abs(now - grade) > 0.003 else grade
    out, i = [], 0
    for s in sorted(marks):
        while i < len(run) - 2 and away[i + 1] < s:
            i += 1
        t = min(1.0, max(0.0, (s - away[i]) / (away[i + 1] - away[i])))
        out.append(tuple(p + (q - p) * t for p, q in zip(run[i], run[i + 1])))
    return out


def layout(points, closed, v):
    """線に沿った [Piece, ...]。Piece の a・b は、基礎の上の前の角"""
    spots = []
    for run in _runs(points, closed):
        cut = _marks(run)
        spots += cut if not spots else cut[1:]
    if len(spots) > MAX_PIECES:
        raise WallError("many")
    if closed and len(spots) < 4:
        raise WallError("sharp")
    away = [0.0]
    for a, b in zip(spots, spots[1:]):
        away.append(away[-1] + math.dist(a[:2], b[:2]))
    side = 1 if v["left"] else -1
    normals = [(-side * (b[1] - a[1]) / math.dist(a[:2], b[:2]), side * (b[0] - a[0]) / math.dist(a[:2], b[:2])) for a, b in zip(spots, spots[1:])]
    down = {CREST: 0.0, GROUND: v["bury"], TOP: v["tall"]}[v["line"]]      # 選んだ線から、基礎の上までの深さ
    nodes = []
    for i, p in enumerate(spots):
        a = normals[i - 1] if i else normals[-1] if closed else normals[0]
        b = normals[i] if i < len(normals) else normals[0] if closed else normals[-1]
        k = 1 + a[0] * b[0] + a[1] * b[1]
        if k < 0.3:
            raise WallError("sharp")
        rate = away[i] / away[-1]
        rate = 1 - abs(1 - 2 * rate) if closed else rate
        tall = v["tall"] if v["line"] == TOP else v["tall"] + (v["tall2"] - v["tall"]) * rate
        bad = check(v, tall)
        if bad:
            raise WallError(bad)
        way = ((a[0] + b[0]) / k, (a[1] + b[1]) / k)
        nodes.append(Node(Node(p, way, tall).put(-v["slope"] * down, -down), way, tall))
    ends = [-v["toe"] - v["spread"]] + [p[0] for node in nodes for p in (drain(v, node.tall) if v["drain"] > 0 else whole(v, node.tall))]
    out = []
    for i, (a, b) in enumerate(zip(nodes, nodes[1:])):
        way = (normals[i][1] * side, -normals[i][0] * side)              # 進む向き
        for d in (0.0, min(ends), max(ends)):
            p, q = a.put(d, 0), b.put(d, 0)
            if (q[0] - p[0]) * way[0] + (q[1] - p[1]) * way[1] < 5:
                raise WallError("sharp")
        out.append(Piece(a, b, True))
    return out


# ---------------------------------------------------------------- 石・ブロックの並び（面の上の多角形）
def _dice(*key):
    return random.Random(repr(key))


def _valley(a, b, x0, x1, top):
    """谷積み。いちばん下は、上がとがった根石を並べる"""
    r = math.sqrt(0.5)
    w, h = b / r, b / 2
    for i in range(math.floor(x0 / w), math.ceil(x1 / w)):
        x = i * w
        yield ("root", i), [(x, 0.0), (x + w, 0.0), (x + w, h), (x + w / 2, h + w / 2), (x, h)]
    rows = math.ceil((top - h) / (a * r)) + 1
    reach = math.ceil((rows * a * r + w) / w) + 1
    for i in range(math.floor(x0 / w) - reach, math.ceil(x1 / w) + 2):
        for j in range(rows):
            x, s = i * w + j * a * r, h + j * a * r                 # 下の角
            if x + a * r < x0 or x - b * r > x1 or s > top:
                continue
            yield ("side", i, j), [(x, s), (x + a * r, s + a * r), (x + (a - b) * r, s + (a + b) * r), (x - b * r, s + b * r)]


def _course(a, b, x0, x1, top, loose):
    """布積み。loose = 幅のばらつき（0～0.3）"""
    def _joint(i, j):
        return (i + 0.5 * (j % 2) + (_dice("joint", i, j).uniform(-loose, loose) if loose else 0.0)) * a

    for j in range(math.ceil(top / b - 1e-6)):
        for i in range(math.floor(x0 / a) - 2, math.ceil(x1 / a) + 2):
            p, q = _joint(i, j), _joint(i + 1, j)
            if q > x0 and p < x1:
                yield ("course", i, j), [(p, j * b), (q, j * b), (q, (j + 1) * b), (p, (j + 1) * b)]


def _hexagon(side, x0, x1, top):
    w = side * math.sqrt(3)
    for j in range(math.ceil(top / (1.5 * side)) + 1):
        s = side / 2 + j * 1.5 * side
        for i in range(math.floor(x0 / w) - 2, math.ceil(x1 / w) + 2):
            x = (i + 0.5 * (j % 2)) * w
            if x + w / 2 > x0 and x - w / 2 < x1:
                yield ("hexagon", i, j), [(x, s - side), (x + w / 2, s - side / 2), (x + w / 2, s + side / 2), (x, s + side), (x - w / 2, s + side / 2), (x - w / 2, s - side / 2)]


def _half(shape, nx, ns, limit):
    """多角形のうち、nx*x + ns*s <= limit の側"""
    out = []
    for p, q in zip(shape, shape[1:] + shape[:1]):
        a, b = nx * p[0] + ns * p[1] - limit, nx * q[0] + ns * q[1] - limit
        if a <= 0:
            out.append(p)
        if a < 0 < b or b < 0 < a:
            t = a / (a - b)
            out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out


def _ragged(cell, x0, x1, top):
    """乱積み。ばらつかせた点のまわりを、いちばん近い点ごとに分ける"""
    a, b = cell * 1.075, cell / 1.075

    def _seed(i, j):
        dice = _dice("seed", i, j)
        return (i + 0.5 * (j % 2) + dice.uniform(-0.27, 0.27)) * a, (j + 0.5 + dice.uniform(-0.22, 0.22)) * b

    for j in range(math.ceil(top / b) + 1):
        for i in range(math.floor(x0 / a) - 2, math.ceil(x1 / a) + 2):
            x, s = _seed(i, j)
            if x + 1.5 * a < x0 or x - 1.5 * a > x1:
                continue
            shape = [(x - 2 * a, s - 2 * b), (x + 2 * a, s - 2 * b), (x + 2 * a, s + 2 * b), (x - 2 * a, s + 2 * b)]
            for m in range(max(0, j - 2), j + 3):
                for k in range(i - 3, i + 4):
                    if (k, m) != (i, j):
                        p, r = _seed(k, m)
                        shape = _half(shape, p - x, r - s, (p * p + r * r - x * x - s * s) / 2)
            yield ("ragged", i, j), shape


def sizes(v):
    """1つの面の幅と高さ"""
    if not v["stone"]:
        return v["wide_face"], v["tall_face"]
    a = 1e6 / v["rate"]
    ratio = 1.15 if v["form"] == RECT else 1.25
    return math.sqrt(a * ratio), math.sqrt(a / ratio)


def cells(v, x0, x1, top):
    """x0～x1、0～top にかかる石・ブロックの面: (目印, [(x, s), ...])"""
    a, b = sizes(v)
    if v["form"] == HEX:
        found = _hexagon(b / 2, x0, x1, top)
    elif v["pattern"] == RANDOM:
        found = _ragged(math.sqrt(a * b), x0, x1, top)
    elif v["pattern"] == VALLEY:
        found = _valley(a, b, x0, x1, top)
    else:
        found = _course(a, b, x0, x1, top, {RECT: 0.06, ROUGH: 0.16, ROUND: 0.2}[v["form"]] if v["stone"] else 0.0)
    for key, shape in found:
        shape = _half(shape, 0.0, -1.0, 0.0)
        shape = [p for i, p in enumerate(shape) if math.dist(p, shape[i - 1]) > 1e-3]
        if len(shape) > 2 and area(shape) > 400:
            yield key, shape


# ---------------------------------------------------------------- 1つの立体
def _corner(shape, k):
    """角を落とす"""
    out = []
    for p, q in zip(shape, shape[1:] + shape[:1]):
        out += [(p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k), (q[0] + (p[0] - q[0]) * k, q[1] + (p[1] - q[1]) * k)]
    return out


def _bulk(steps):
    """面積 1 の面を、深さごとの倍率で重ねた立体の体積"""
    return sum((b - a) * (p * p + p * q + q * q) / 3 for (a, p), (b, q) in zip(steps, steps[1:]))


def _steps(v, half, dice):
    """深さごとの倍率 [(t, 倍率), ...]。体積が決まった量になるように、うしろの細さを決める"""
    h, joint = v["depth"], 1 - min(0.12, (6.0 if v["stone"] else 2.5) / half)
    look = {RECT: 1, ROUGH: 1, ROUND: 3, HEX: 0}[v["form"]] if v["stone"] else v["surface"]
    edge = lip(v)
    puff = dice.uniform(0.7, 1.25)
    if look == 0:
        front = [(0.0, 1 - 10 / half), (min(10.0, edge / 2), 1.0), (edge, 1.0)]
    elif look == 1:
        front = [(-26.0 * puff, 0.60), (-10.0 * puff, 0.86), (0.0, 1.0), (edge, 1.0)]
    elif look == 2:
        front = [(-42.0 * puff, 0.42), (-26.0 * puff, 0.74), (0.0, 1.0), (edge, 1.0)]
    else:
        front = [(-0.20 * h * puff, 0.42), (-0.14 * h * puff, 0.72), (-0.03 * h * puff, 0.94), (0.12 * h, 1.0), (0.30 * h, 1.0)]
    front = [(t, k * joint) for t, k in front]
    low, high = 0.05, joint
    solid = [p for p in front if p[0] >= 0] if look != 3 else front      # 模様のでっぱりは、体積に数えない
    for _ in range(30):                                     # うしろの細さを、はさみうちで決める
        k = (low + high) / 2
        low, high = (k, high) if _bulk(solid + [(h, k)]) < v["body"] * h else (low, k)
    return front + [(h, k)]


def _cut(faces, plane):
    """凸の立体（面の点の並び）を、a*x + b*y + c*z <= e の側だけ残す"""
    a, b, c, e = plane
    out, lid, hit = [], [], False
    for face in faces:
        far = [a * p[0] + b * p[1] + c * p[2] - e for p in face]
        if max(far) <= 1e-6:
            out.append(face)
            continue
        hit = True
        new = []
        for i, p in enumerate(face):
            q, m, n = face[(i + 1) % len(face)], far[i], far[(i + 1) % len(face)]
            if m <= 1e-6:
                new.append(p)
                if m >= -1e-6:
                    lid.append(p)
            if m < -1e-6 and n > 1e-6 or n < -1e-6 and m > 1e-6:
                t = m / (m - n)
                spot = tuple(u + (w - u) * t for u, w in zip(p, q))
                new.append(spot)
                lid.append(spot)
        new = [p for i, p in enumerate(new) if math.dist(p, new[i - 1]) > 1e-4]
        if len(new) > 2:
            out.append(new)
    if not hit:
        return faces
    flat = []
    for p in lid:
        if all(math.dist(p, q) > 1e-3 for q in flat):
            flat.append(p)
    if len(out) < 3 or len(flat) < 3:
        return []
    size = math.sqrt(a * a + b * b + c * c)                 # ふたの面を、外から見て左回りに並べる
    n = (a / size, b / size, c / size)
    u = (0.0, -n[2], n[1]) if abs(n[0]) < 0.7 else (n[2], 0.0, -n[0])
    w = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0])
    mid = [sum(p[i] for p in flat) / len(flat) for i in range(3)]

    def _angle(p):
        r = [p[i] - mid[i] for i in range(3)]
        return math.atan2(sum(x * y for x, y in zip(r, w)), sum(x * y for x, y in zip(r, u)))

    out.append(sorted(flat, key=_angle))
    return out


def content(faces):
    """面の点の並びで表した立体の体積"""
    o, out = faces[0][0], 0.0
    for face in faces:
        for q, r in zip(face[1:], face[2:]):
            a, b, c = ([m - n for m, n in zip(p, o)] for p in (face[0], q, r))
            out += a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])
    return out / 6


def _body(flat, v, twin):
    """1つの石・ブロック: 面の点 (x, d, z) の並び。flat = はじめの点を原点にした輪郭、twin = 表情の番号"""
    q, n = slant(v), v["slope"]
    dice = _dice("stone", twin)
    size = area(flat)
    mx = sum((p[0] + r[0]) * (p[0] * r[1] - r[0] * p[1]) for p, r in zip(flat, flat[1:] + flat[:1])) / (6 * size)
    ms = sum((p[1] + r[1]) * (p[0] * r[1] - r[0] * p[1]) for p, r in zip(flat, flat[1:] + flat[:1])) / (6 * size)
    half = max(30.0, math.sqrt(size) / 2)
    off = (0.0, 0.0) if _plain(v) else (dice.uniform(-0.3, 0.3) * half, dice.uniform(-0.3, 0.3) * half)
    if v["stone"] and v["form"] == ROUND:
        flat = _corner(_corner(flat, 0.24), 0.25)
    elif v["stone"] and v["form"] == ROUGH:
        flat = _corner(flat, 0.07)
    layers = []
    for t, k in _steps(v, half, dice):
        layer = []
        for x, s in flat:
            x, s = mx + (x - mx) * k, ms + (s - ms) * k
            if t < 0:
                x, s = x + off[0] * (1 - k), s + off[1] * (1 - k)
            layer.append((x, (s * n + t) / q, (s - t * n) / q))
        layers.append(layer)
    faces = [layers[0], layers[-1][::-1]]                   # 前の面は (x, s) で左回り = 手前から見て左回り
    for one, two in zip(layers, layers[1:]):
        m = len(one)
        faces += [[one[i], two[i], two[(i + 1) % m], one[(i + 1) % m]] for i in range(m)]
    return faces


def _plain(v):
    """表面が平らで、1つずつの表情がない物"""
    return v["form"] == HEX or not v["stone"] and v["surface"] == 0


def bodies(pieces, v):
    """石・ブロックの立体を1つずつ: (何番目の Piece か, [面の点の並び, ...], 同じ形の目印 か None)。点は置く場所の座標

    同じ形の目印 = (鍵, [もとの形の面, ...], (原点, 進む向き))。鍵が同じ物は、もとの形を1つ作り、原点へ動かして向きを合わせればよい。
    """
    q, n = slant(v), v["slope"]
    start, known = 0.0, {}
    hand = 1.0 if v["left"] else -1.0
    alike = not v["stone"] or v["pattern"] == VALLEY           # 布積み・乱積みの石は、輪郭が1つずつちがう
    for number, piece in enumerate(pieces):
        a, b, u, long = piece.a, piece.b, piece.u, piece.length
        side = (-u[1] * hand, u[0] * hand)
        ka, kb = a.way[0] * u[0] + a.way[1] * u[1], b.way[0] * u[0] + b.way[1] * u[1]
        ta, tb = a.tall - v["cap"], b.tall - v["cap"]
        top = max(ta, tb)
        reach = n * top + v["depth"] * q                    # 土の側へ、いちばん遠い所
        x0, x1 = min(0.0, ka * reach) - 60, max(long, long + kb * reach) + 60
        planes = [(-1.0, ka, 0.0, 0.0), (1.0, -kb, 0.0, long), (-(tb - ta) / long, 0.0, 1.0, ta)]
        rise = (b.at[2] - a.at[2]) / long
        for key, flat in cells(v, start + x0, start + x1, top * q):
            if min(p[1] for p in flat) > top * q - 25:
                continue
            x, s = flat[0]
            local = [(p[0] - x, p[1] - s) for p in flat]
            twin = 0 if _plain(v) else _dice("twin", *key).randrange(TWINS)
            mark = (twin, tuple((round(p[0], 3), round(p[1], 3)) for p in local))
            if mark not in known:
                known = known if alike else {}
                known[mark] = _body(local, v, twin)
            move = (x - start, s * n / q, s / q)
            shifted = [[(p[0] + move[0], p[1] + move[1], p[2] + move[2]) for p in face] for face in known[mark]]
            faces = shifted
            for plane in planes:
                faces = _cut(faces, plane) if faces else faces
            if len(faces) < 4 or abs(content(faces)) < 2e4:
                continue

            def _put(p):
                return a.at[0] + u[0] * p[0] + side[0] * p[1], a.at[1] + u[1] * p[0] + side[1] * p[1], a.at[2] + rise * p[0] + p[2]

            def _turn(made):
                return made if v["left"] else [face[::-1] for face in made]
            same = None
            if alike and faces is shifted:                  # どこも切れていない
                same = (mark, round(rise, 9)), _turn([[(p[0], p[1] * hand, p[2] + rise * p[0]) for p in face] for face in known[mark]]), (_put(move), u)
            yield number, _turn([[_put(p) for p in face] for face in faces]), same
        start += long


def many(rows, v):
    """おおよその石・ブロックの数"""
    return round(sum(face_area(r, v) for r in rows) * v["rate"])


# ---------------------------------------------------------------- 水抜きと数量
def face_area(pieces, v):
    """積む面（法面）の面積 m2"""
    n, out = v["slope"], 0.0
    for p in pieces:
        a, b = p.a.tall - v["cap"], p.b.tall - v["cap"]
        out += LWall._quad(p.a.at, p.b.at, p.b.put(n * b, b), p.a.put(n * a, a)) / 1e6
    return out


def _inside(p, spots, gap):
    """角では、面から離れるほど端がななめに切れる。どの (d, z) でも端から gap 離れる範囲（p.a からの距離）"""
    def _along(node, d, z):
        x, y = node.put(d, z)[:2]
        return (x - p.a.at[0]) * p.u[0] + (y - p.a.at[1]) * p.u[1]
    near, far = max(_along(p.a, *s) for s in spots) + gap, min(_along(p.b, *s) for s in spots) - gap
    return (near, far) if near <= far else ((near + far) / 2,) * 2


def pipes(pieces, v):
    """水抜きパイプの中心の線: [(何番目の Piece か, 前の点, 奥の点), ...]"""
    if not v["pipes"]:
        return []
    q, n = slant(v), v["slope"]
    low = v["bury"] + 100.0
    top = min(min(p.a.tall, p.b.tall) for p in pieces) - v["cap"] - 200
    rows = max(1, round((top - low) * q / 1000))
    total = sum(p.length for p in pieces)
    each = max(1, math.ceil(face_area(pieces, v) / v["per"] / rows - 1e-6))
    gap, out, start = total / each, [], 0.0
    low = min(low, max(100.0, top))
    for number, p in enumerate(pieces):
        side = (-p.u[1], p.u[0]) if v["left"] else (p.u[1], -p.u[0])
        for j in range(rows):
            z = low + max(0.0, top - low) * j / rows
            first = gap * (0.25 if j % 2 else 0.75)
            i = max(0, math.ceil((start - first) / gap))
            while first + i * gap < start + p.length and i < each:
                near, far = _inside(p, [(n * z - 40, z), (n * z + deep(v) * q + 40, z)], v["pipe"] / 2 + 60)
                t = min(max(first + i * gap - start, near), far) / p.length
                at = [a + (b - a) * t for a, b in zip(p.a.at, p.b.at)]
                ends = []
                for d, rise in ((n * z - 40, -2.0), (n * z + deep(v) * q + 40, deep(v) * q * 0.03)):
                    ends.append((at[0] + side[0] * d, at[1] + side[1] * d, at[2] + z + rise))
                out.append((number, ends[0], ends[1]))
                i += 1
        start += p.length
    return out


def quantities(pieces, v):
    """数量（m, m2, m3, t, 個）"""
    face, length = face_area(pieces, v), sum(p.length for p in pieces) / 1000
    out = {"length": length, "face": face, "count": face * v["rate"], "slope": sum((p.a.tall + p.b.tall) / 2 - v["cap"] for p in pieces) / len(pieces) * slant(v) / 1000}
    out["mass"] = out["count"] * v["mass"] / 1000
    out["fill"] = face * v["fill"]

    def _sum(shape):
        return sum(volume(*ring(p, shape)) for p in pieces) / 1e9

    out["back"] = _sum(lambda t: backing(v, t)) if v["back"] > 0 else 0.0
    foot = footing(v)
    out["foot"] = _sum(lambda t: foot)
    out["foot_form"] = length * ((foot[5][1] - foot[0][1]) + (foot[2][1] - foot[1][1])) / 1000 + 2 * area(foot) / 1e6
    out["gravel"] = _sum(lambda t: gravel(v)) if v["gravel"] > 0 else 0.0
    out["bed"] = length * (gravel(v)[1][0] - gravel(v)[0][0]) / 1000 if v["gravel"] > 0 else 0.0
    out["cap"] = _sum(lambda t: cap(v, t)) if v["cap"] > 0 else 0.0
    out["cap_form"] = length * 2 * v["cap"] * slant(v) / 1000 + 2 * area(cap(v, 1000.0)) / 1e6 if v["cap"] > 0 else 0.0
    out["drain"] = _sum(lambda t: drain(v, t)) if v["drain"] > 0 else 0.0
    out["pipes"] = len(pipes(pieces, v))
    out["pipe_long"] = out["pipes"] * deep(v) * slant(v) / 1000
    out["joints"] = max(0, math.ceil(length / (v["joint"] / 1000) - 1e-6) - 1) if v["joint"] > 0 else 0
    tall = sum((p.a.tall + p.b.tall) / 2 * p.length for p in pieces) / sum(p.length for p in pieces)
    out["joint_area"] = out["joints"] * (area(whole(v, tall)) + area(foot) + (area(cap(v, tall)) if v["cap"] > 0 else 0.0)) / 1e6
    return out

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/LineWork.py
"""平面の線の計算: 端をつなぐ・交わる所を探す・延ばす・切る（FreeCAD がなくても動く）

線の表し方は DxfFile.flatten と同じ:
line=(x0, y0, x1, y1)、arc=(中心x, y, 長い半径, 短い半径, 向き, 始まり, 進む角度)、path=[(line か arc, 中身, 逆向きか), ...]、
spline=(次数, 点, 重み, 節)、curve=[点, ...]"""
import math
import unicodedata

FULL = 2 * math.pi


def arc_at(v, t):
    x, y, big, small, turn = v[:5]
    a, b, c, s = big * math.cos(t), small * math.sin(t), math.cos(turn), math.sin(turn)
    return x + a * c - b * s, y + a * s + b * c


def is_full(v):
    return v[6] >= FULL - 1e-9


def _tip(part, last):
    """path の中の1本の、進む向きで見た始まり（last なら終わり）の点"""
    kind, v, back = part
    if kind == "line":
        return v[2:] if last != back else v[:2]
    return arc_at(v, v[5] + v[6] if last != back else v[5])


def ends(kind, v):
    """(始まりの点, 終わりの点)。輪になっていれば None"""
    if kind == "line":
        return v[:2], v[2:]
    if kind == "arc":
        return None if is_full(v) else (arc_at(v, v[5]), arc_at(v, v[5] + v[6]))
    if kind == "path":
        a, b = _tip(v[0], False), _tip(v[-1], True)
        return None if math.dist(a, b) < 1e-7 else (a, b)
    if kind == "spline":
        degree, poles, _, knots = v
        loose = knots[degree] - knots[0] > 1e-9 or knots[-1] - knots[-1 - degree] > 1e-9
        return None if loose or math.dist(poles[0], poles[-1]) < 1e-7 else (poles[0], poles[-1])
    return None if math.dist(v[0], v[-1]) < 1e-7 else (v[0], v[-1])


def _way(kind, v, last):
    """端から、線の中へ向かう方向（長さ1）"""
    if kind == "path":
        kind, v, back = v[-1 if last else 0]
        return _way(kind, v, last != back)
    if kind == "arc":
        t = v[5] + v[6] if last else v[5]
        step = min(v[6], 0.01) * (-1 if last else 1)
        a, b = arc_at(v, t), arc_at(v, t + step)
    elif kind == "line":
        a, b = (v[2:], v[:2]) if last else (v[:2], v[2:])
    else:
        p = v[1] if kind == "spline" else v
        a, b = (p[-1], p[-2]) if last else (p[0], p[1])
    size = math.dist(a, b) or 1.0
    return (b[0] - a[0]) / size, (b[1] - a[1]) / size


class _Spots:
    """近い点どうしに、同じ番号を付ける"""

    def __init__(self, gap):
        self.gap, self.size = gap, gap * 20
        self.cells, self.points, self.same = {}, [], {}

    def number(self, p):
        key = (round(p[0], 9), round(p[1], 9))
        found = self.same.get(key)
        if found is not None:
            return found
        x, y = p[0] / self.size, p[1] / self.size
        i, j = math.floor(x), math.floor(y)
        near = 0.051
        for a in ((i,) if near < x - i < 1 - near else (i - 1, i, i + 1)):
            for b in ((j,) if near < y - j < 1 - near else (j - 1, j, j + 1)):
                for n in self.cells.get((a, b), ()):
                    if math.dist(self.points[n], p) <= self.gap:
                        self.same[key] = n
                        return n
        n = self.same[key] = len(self.points)
        self.points.append(p)
        self.cells.setdefault((i, j), []).append(n)
        return n


def drop_copies(figures):
    """ぴったり重なった線を1本にする。戻り値: (残り, 除いた数)"""
    seen, out = set(), []
    for fig in figures:
        kind, v = fig[0], fig[1]
        if kind == "line":
            a, b = (round(v[0], 6), round(v[1], 6)), (round(v[2], 6), round(v[3], 6))
            if a == b:
                continue
            key = (a, b) if a < b else (b, a)
        elif kind == "arc":
            key = tuple(round(c, 6) for c in v)
        else:
            out.append(fig)
            continue
        if key not in seen:
            seen.add(key)
            out.append(fig)
    return out, len(figures) - len(out)


def join(figures, gap):
    """端の合う線をつなぐ。戻り値: [([(種類, 中身, 逆向きか), ...], 輪になっているか), ...]
    枝分かれでは、いちばんまっすぐに続く線どうしをつなぐ"""
    pieces, chains, spots, at, spare = [], [], _Spots(gap), {}, []
    for fig in figures:
        kind, v = fig[0], fig[1]
        two = ends(kind, v)
        if two is None:
            chains.append(([(kind, v, False)], True if kind != "spline" else math.dist(v[1][0], v[1][-1]) < 1e-7))
            continue
        n = len(pieces)
        numbers = spots.number(two[0]), spots.number(two[1])
        if numbers[0] == numbers[1] and kind == "line":        # すき間より短い線は、点とみなして省く
            spare.append(([(kind, v, False)], False))
            continue
        pieces.append((kind, v))
        at.setdefault(numbers[0], []).append((n, 0))
        at.setdefault(numbers[1], []).append((n, 1))
    mate = {}
    for group in at.values():
        if len(group) == 2:
            mate[group[0]], mate[group[1]] = group[1], group[0]
        elif len(group) > 2 and len(group) <= 40:
            ways = [_way(*pieces[n], side == 1) for n, side in group]
            pairs = sorted((ways[i][0] * ways[j][0] + ways[i][1] * ways[j][1], i, j)
                           for i in range(len(group)) for j in range(i))
            for _, i, j in pairs:
                if group[i] not in mate and group[j] not in mate:
                    mate[group[i]], mate[group[j]] = group[j], group[i]
    used = [False] * len(pieces)

    def _follow(n, side):
        """n 番の線に side の端から入り、行き止まりか元の線まで進む"""
        chain = []
        while not used[n]:
            used[n] = True
            chain.append(pieces[n] + (side == 1,))
            after = mate.get((n, 1 - side))
            if after is None:
                return chain, False
            n, side = after
        return chain, True

    for n in range(len(pieces)):                    # 先に、端のある線から
        for side in (0, 1):
            if not used[n] and (n, side) not in mate:
                chains.append(_follow(n, side))
    for n in range(len(pieces)):
        if not used[n]:
            chains.append(_follow(n, 0))
    return chains or spare


def unfold(chain):
    """path もばらして、進む順の [(種類, 中身, 逆向きか), ...] にする"""
    out = []
    for kind, v, back in chain:
        if kind == "path":
            out += [(k, u, own != back) for k, u, own in (reversed(v) if back else v)]
        else:
            out.append((kind, v, back))
    return out


def chain_ends(chain):
    """つないだ線の、進む向きで見た (始まり, 終わり)"""
    kind, v, back = chain[0]
    first = (ends(kind, v) or (spot_of(kind, v),) * 2)[1 if back else 0]
    kind, v, back = chain[-1]
    return first, (ends(kind, v) or (spot_of(kind, v),) * 2)[0 if back else 1]


def spot_of(kind, v):
    """輪になった線の、代表の点"""
    return arc_at(v, v[5]) if kind == "arc" else v[1][0] if kind == "spline" else v[0] if kind == "curve" else v[0][1][:2]


def gap_needed(chains):
    """離れている線を全部つなぐのに必要なすき間。もう1本なら 0、つなげない輪があれば None"""
    if len(chains) < 2:
        return 0.0
    if any(closed for _, closed in chains):
        return None
    tips = [chain_ends(chain) for chain, _ in chains]
    near = {n: min(math.dist(p, q) for p in tips[0] for q in tips[n]) for n in range(1, len(tips))}
    widest = 0.0
    while near:                                     # 近い順につないでいき、いちばん広い所を求める
        n = min(near, key=near.get)
        widest = max(widest, near.pop(n))
        for m in near:
            near[m] = min(near[m], min(math.dist(p, q) for p in tips[n] for q in tips[m]))
    return widest


def fit_joints(parts, closed, gap):
    """つなぎ目の位置を決める。parts は unfold の結果。戻り値: [(始まりの点, 終わりの点), ...]
    円弧や曲線は動かさず、できるだけ直線の端を動かして合わせる"""
    tips = [chain_ends([part]) for part in parts]
    count = len(parts)
    starts, stops = [t[0] for t in tips], [t[1] for t in tips]
    for i in range(count if closed else count - 1):
        j = (i + 1) % count
        a, b = tips[i][1], tips[j][0]
        if math.dist(a, b) < 1e-9:
            meet = a
        elif parts[i][0] == "line" and parts[j][0] == "line":
            hit = _line_line(parts[i][1][:2], parts[i][1][2:], parts[j][1][:2], parts[j][1][2:])
            meet = None
            if hit:                                 # 延ばして交わる角。平行に近いときは、遠くなるので使わない
                meet = spot("line", parts[i][1], hit[0])
                if max(math.dist(meet, a), math.dist(meet, b)) > 2 * gap:
                    meet = None
            meet = meet or ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        elif parts[i][0] == "line":
            meet = b
        elif parts[j][0] == "line":
            meet = a
        else:
            meet = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        stops[i] = starts[j] = meet
    return list(zip(starts, stops))


# ---------------------------------------------------------------- 交わる所
def _line_line(p, q, a, b):
    """無限に延ばした直線 pq と ab の交点の (pq での位置, ab での位置)。0 が始まり、1 が終わり"""
    dx, dy, ex, ey = q[0] - p[0], q[1] - p[1], b[0] - a[0], b[1] - a[1]
    d = dx * ey - dy * ex
    if abs(d) < 1e-12 * (math.hypot(dx, dy) * math.hypot(ex, ey) + 1e-300):
        return None
    fx, fy = a[0] - p[0], a[1] - p[1]
    return (fx * ey - fy * ex) / d, (fx * dy - fy * dx) / d


def _line_arc(p, q, v):
    """無限に延ばした直線 pq と、丸ごとの円・楕円の交点の (直線での位置, 円での角度)"""
    x, y, big, small, turn = v[:5]
    if big < 1e-12 or small < big * 1e-9:
        return []
    c, s = math.cos(turn), math.sin(turn)

    def _unit(a, b):
        a, b = a - x, b - y
        return (a * c + b * s) / big, (-a * s + b * c) / small

    (ax, ay), (bx, by) = _unit(*p), _unit(*q)
    dx, dy = bx - ax, by - ay
    size = dx * dx + dy * dy
    if size < 1e-300:
        return []
    near = -(ax * dx + ay * dy) / size
    away = (ax + near * dx) ** 2 + (ay + near * dy) ** 2
    if away > 1 + 1e-9:
        return []
    half = math.sqrt(max(1 - away, 0.0) / size)
    return [(t, math.atan2(ay + t * dy, ax + t * dx)) for t in ((near - half, near + half) if half * math.sqrt(size) > 1e-7
                                                                 else (near,))]


def _arc_arc(v, w):
    """丸ごとの円どうしの交点（楕円は点の並びで近似する）"""
    if v[2] - v[3] < v[2] * 1e-9 and w[2] - w[3] < w[2] * 1e-9:
        r, q, d = v[2], w[2], math.dist(v[:2], w[:2])
        if d < 1e-9 or d > r + q + 1e-9 or d < abs(r - q) - 1e-9:
            return []
        a = (r * r - q * q + d * d) / (2 * d)
        h = math.sqrt(max(r * r - a * a, 0.0))
        ux, uy = (w[0] - v[0]) / d, (w[1] - v[1]) / d
        mx, my = v[0] + a * ux, v[1] + a * uy
        return [(mx - h * uy, my + h * ux), (mx + h * uy, my - h * ux)] if h > 1e-9 * r else [(mx, my)]
    out, n = [], 720                                # 楕円: 細かい線で当たりを付けてから、位置を詰める
    marks = [_outside(w, *arc_at(v, FULL * i / n)) for i in range(n)]
    for i in range(n):
        lo, hi = FULL * i / n, FULL * (i + 1) / n
        a, b = marks[i], marks[(i + 1) % n]
        if (a < 0) == (b < 0):
            continue
        for _ in range(50):
            mid = (lo + hi) / 2
            if (_outside(w, *arc_at(v, mid)) < 0) == (a < 0):
                lo = mid
            else:
                hi = mid
        out.append(arc_at(v, (lo + hi) / 2))
    return out


def _outside(v, x, y):
    c, s = math.cos(v[4]), math.sin(v[4])
    a, b = x - v[0], y - v[1]
    return ((a * c + b * s) / v[2]) ** 2 + ((-a * s + b * c) / v[3]) ** 2 - 1


def arc_angle(v, x, y):
    c, s = math.cos(v[4]), math.sin(v[4])
    a, b = x - v[0], y - v[1]
    return math.atan2((-a * s + b * c) / v[3], (a * c + b * s) / v[2])


def on_arc(v, t, slack=1e-9):
    """角度 t が円弧の上にあれば、始まりから測った角度。なければ None"""
    if is_full(v):
        return (t - v[5]) % FULL
    a = (t - v[5]) % FULL
    if a <= v[6] + slack:
        return a
    return 0.0 if FULL - a <= slack else None


def crossings(one, two, free=False):
    """one の線の上で、two と交わる点。free なら、one は延ばした先（直線は無限、円弧は丸ごと）で考える"""
    kind, v = one
    other, w = two
    if other == "path":
        return [p for part in w for p in crossings(one, part[:2], free)]
    if other in ("curve", "spline"):
        w = w if other == "curve" else w[1]
        return [p for a, b in zip(w, w[1:]) for p in crossings(one, ("line", tuple(a) + tuple(b)), free)]
    if kind not in ("line", "arc"):
        return [p for a, b in zip(v, v[1:]) for p in crossings(("line", tuple(a) + tuple(b)), two)]
    out = []
    if kind == "line":
        p, q = v[:2], v[2:]
        slack = 1e-7 / (math.dist(p, q) or 1.0)
        if other == "line":
            hit = _line_line(p, q, w[:2], w[2:])
            other_slack = 1e-7 / (math.dist(w[:2], w[2:]) or 1.0)
            hits = [hit[0]] if hit and -other_slack <= hit[1] <= 1 + other_slack else []
        else:
            hits = [t for t, a in _line_arc(p, q, w) if on_arc(w, a, 1e-7 / max(w[2], 1e-7)) is not None]
        for t in hits:
            if free or -slack <= t <= 1 + slack:
                out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
        return out
    slack = 1e-7 / max(v[2], 1e-7)
    if other == "line":
        other_slack = 1e-7 / (math.dist(w[:2], w[2:]) or 1.0)
        found = [(w[0] + (w[2] - w[0]) * t, w[1] + (w[3] - w[1]) * t) for t, _ in _line_arc(w[:2], w[2:], v)
                 if -other_slack <= t <= 1 + other_slack]
    else:
        found = [p for p in _arc_arc(v, w) if on_arc(w, arc_angle(w, *p), 1e-7 / max(w[2], 1e-7)) is not None]
    return [p for p in found if free or on_arc(v, arc_angle(v, *p), slack) is not None]


# ---------------------------------------------------------------- 位置（線に沿った長さの代わりの数）
def where(kind, v, x, y):
    """点に最も近い所の位置。直線は 0〜1、円弧は始まりからの角度、curve は「何番目の点」"""
    if kind == "line":
        dx, dy = v[2] - v[0], v[3] - v[1]
        return ((x - v[0]) * dx + (y - v[1]) * dy) / ((dx * dx + dy * dy) or 1.0)
    if kind == "arc":
        t = (arc_angle(v, x, y) - v[5]) % FULL
        if t <= v[6]:
            return t
        return v[6] if t - v[6] < FULL - t else 0.0
    best = (math.inf, 0.0)
    for i, (a, b) in enumerate(zip(v, v[1:])):
        t = min(max(where("line", tuple(a) + tuple(b), x, y), 0.0), 1.0)
        away = math.dist((x, y), (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        if away < best[0]:
            best = (away, i + t)
    return best[1]


def spot(kind, v, t):
    if kind == "line":
        return v[0] + (v[2] - v[0]) * t, v[1] + (v[3] - v[1]) * t
    if kind == "arc":
        return arc_at(v, v[5] + t)
    i = min(max(int(t), 0), len(v) - 2)
    return spot("line", tuple(v[i]) + tuple(v[i + 1]), t - i)


def span(kind, v):
    """終わりの位置"""
    return 1.0 if kind == "line" else v[6] if kind == "arc" else float(len(v) - 1)


def is_loop(kind, v):
    return is_full(v) if kind == "arc" else kind == "curve" and math.dist(v[0], v[-1]) < 1e-7


def trim_part(kind, v, others, x, y):
    """クリックした点 (x, y) を含む、交点から交点までの部分 (始まり, 終わり)。
    輪の上では 終わり < 始まり のこともある。切れる所がなければ None"""
    end, loop = span(kind, v), is_loop(kind, v)
    long = {"line": lambda: math.dist(v[:2], v[2:]), "arc": lambda: v[2]}.get(kind, lambda: 1.0)()
    slack = 1e-6 / max(long, 1e-6)
    cuts = []
    for two in others:
        for p in crossings((kind, v), two):
            t = where(kind, v, *p)
            if loop:
                t %= end
                if t > end - slack:
                    t = 0.0
            elif t < slack or t > end - slack:      # 端で触れているだけの線では切れない
                continue
            cuts.append(t)
    cuts.sort()
    cuts = [t for i, t in enumerate(cuts) if i == 0 or t - cuts[i - 1] > slack]
    at = where(kind, v, x, y)
    if loop:
        if len(cuts) < 2:
            return None
        after = next((i for i, t in enumerate(cuts) if t > at), 0)
        return cuts[after - 1], cuts[after]
    if not cuts:
        return None
    return max([0.0] + [t for t in cuts if t <= at]), min([end] + [t for t in cuts if t > at])


def remains(kind, v, part):
    """part を切り取った残りの範囲 [(始まり, 終わり), ...]。輪は、終わりが1周を越えることがある"""
    a, b = part
    end = span(kind, v)
    if is_loop(kind, v):
        if kind == "arc":
            return [(b, a if a > b else a + end)]
        return [(b, a)] if a > b else [r for r in ((0.0, a), (b, end)) if r[1] - r[0] > 1e-9]
    return [r for r in ((0.0, a), (b, end)) if r[1] - r[0] > 1e-9 * max(end, 1.0)]


def extend_to(kind, v, others, last):
    """last の側の端を、次に当たる線まで延ばした図形。当たらなければ None"""
    best = None
    if kind == "line":
        long = math.dist(v[:2], v[2:])
        for two in others:
            for p in crossings((kind, v), two, True):
                t = where(kind, v, *p)
                over = (t - 1 if last else -t) * long
                if over > 1e-6 and (best is None or over < best):
                    best = over
        return None if best is None else longer(kind, v, last, best)
    if kind != "arc" or is_full(v):
        return None
    rest = FULL - v[6]
    for two in others:
        for p in crossings((kind, v), two, True):
            t = (arc_angle(v, *p) - v[5]) % FULL
            if t <= v[6]:
                continue
            over = t - v[6] if last else FULL - t
            if 1e-9 < over < rest and over * v[2] > 1e-6 and (best is None or over < best):
                best = over
    return None if best is None else _wider(v, last, best)


def _wider(v, last, angle):
    return ("arc", v[:5] + ((v[5], v[6] + angle) if last else (v[5] - angle, v[6] + angle)))


def longer(kind, v, last, length):
    """last の側の端を length だけ延ばす（マイナスなら縮める）。できなければ None"""
    if kind == "line":
        long = math.dist(v[:2], v[2:])
        if long < 1e-9 or long + length < 1e-6:
            return None
        k = length / long
        dx, dy = (v[2] - v[0]) * k, (v[3] - v[1]) * k
        return ("line", (v[0], v[1], v[2] + dx, v[3] + dy) if last else (v[0] - dx, v[1] - dy, v[2], v[3]))
    if kind != "arc" or is_full(v) or v[2] - v[3] > v[2] * 1e-9:
        return None
    angle = length / v[2]
    return _wider(v, last, angle) if 1e-6 < (v[6] + angle) * v[2] and v[6] + angle < FULL else None


# ---------------------------------------------------------------- 数値の直接入力
def straight(last, point):
    """直交モード: last から見て、横か縦の近い方にそろえる"""
    dx, dy = point[0] - last[0], point[1] - last[1]
    return (point[0], last[1]) if abs(dx) >= abs(dy) else (last[0], point[1])


def along_angle(last, point, angle):
    """last から角度 angle（度）の線の上に落とした点"""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    t = (point[0] - last[0]) * c + (point[1] - last[1]) * s
    return last[0] + t * c, last[1] + t * s


def read_input(text, last, toward, unit=1.0):
    """打った文字を点にする。toward はカーソルの位置（向きに使う）。戻り値: ("point", (x, y))、("angle", 度)、読めなければ None

    1500 = カーソルの向きに1500、1500<30 = 30度の向きに1500、300,200 か @300,200 = 今の点から横300・縦200、
    #300,200 = 原点から、<30 = 向きだけを30度に固定"""
    text = unicodedata.normalize("NFKC", text).replace("、", ",").replace("，", ",").replace("−", "-").replace("ー", "-")
    text = text.replace(" ", "")
    origin = text.startswith("#")
    text = text.lstrip("@#")
    try:
        if "," in text:
            x, y = (float(p) * unit for p in text.split(","))
            base = (0.0, 0.0) if origin or last is None else last
            found = base[0] + x, base[1] + y
        elif "<" in text:
            size, angle = text.split("<")
            if not size:
                return ("angle", float(angle)) if last is not None and math.isfinite(float(angle)) else None
            base = (0.0, 0.0) if origin or last is None else last
            a = math.radians(float(angle))
            found = base[0] + float(size) * unit * math.cos(a), base[1] + float(size) * unit * math.sin(a)
        else:
            if last is None or toward is None or math.dist(last, toward) < 1e-12:
                return None
            k = float(text) * unit / math.dist(last, toward)
            found = last[0] + (toward[0] - last[0]) * k, last[1] + (toward[1] - last[1]) * k
    except ValueError:
        return None
    return ("point", found) if all(math.isfinite(c) and abs(c) < 1e12 for c in found) else None

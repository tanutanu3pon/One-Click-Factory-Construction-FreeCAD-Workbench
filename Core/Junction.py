# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Junction.py
"""平面交差点の形を計算する（FreeCAD には依存しない）。長さの単位は m

腕（交差点から外へ伸びる道路）ごとに、中心線に沿った長さ s と、横の位置 u で考える。
u は外へ向かって左が +。左側通行なので、出て行く車線が +、入ってくる車線が -。
"""
import math

MAIN, SIDE = 0, 1                                    # 主道路と従道路
SAG = 0.01                                           # 円弧を短い直線で表すときのずれ
LINE = 0.15                                          # 白線の幅
THROUGH = math.radians(165)                          # 隣の腕との角度がこれより大きければ、角はなく真っすぐ続く

# 道路構造令 第5条・第8条・第13条: (名前, 車線の幅, 左の路肩, 設計速度の選択肢)。4級・5級の車道 4 m は 2 m ずつに分ける
CLASSES = (
    ("3-1", 3.5, 1.25, (80, 60)), ("3-2", 3.25, 0.75, (60, 50, 40)), ("3-3", 3.0, 0.75, (60, 50, 40, 30)), ("3-4", 2.75, 0.75, (50, 40, 30, 20)), ("3-5", 2.0, 0.5, (40, 30, 20)),
    ("4-1", 3.25, 0.5, (60, 50, 40)), ("4-2", 3.0, 0.5, (60, 50, 40, 30)), ("4-3", 3.0, 0.5, (50, 40, 30, 20)), ("4-4", 2.0, 0.5, (40, 30, 20)))
SPEEDS = (80, 60, 50, 40, 30, 20)
TURN_LANE = 3.0                                      # 第27条4項 屈折車線の幅の標準
# 道路構造令の解説と運用にある、隅切り長の標準値（第4種どうし。級の組み合わせ）
CORNER_CUT = {(1, 1): 12, (1, 2): 10, (1, 3): 5, (1, 4): 3, (2, 2): 10, (2, 3): 5, (2, 4): 3, (3, 3): 5, (3, 4): 3, (4, 4): 3}
# 本線を横へずらすすりつけ: 地方部は V×ずれ÷2、都市部は V×ずれ÷3。この長さより短くしない
SHIFT_RURAL = {80: 85, 60: 60, 50: 40, 40: 35, 30: 30, 20: 25}
SHIFT_URBAN = {80: 60, 60: 40, 50: 35, 40: 30, 30: 25, 20: 20}
# 車線へ入るテーパ: V×幅÷6。減速に要るこの長さより短くしない
SLOW_MAIN = {80: 60, 60: 40, 50: 30, 40: 20, 30: 10, 20: 10}
SLOW_OTHER = {80: 45, 60: 30, 50: 20, 40: 15, 30: 10, 20: 10}
# 導流路の幅（普通自動車）: (外側の半径の下限, 幅)。交通島があるときは、両側に 0.5 m ずつ足す
SLIP_WIDE = ((60, 3.5), (40, 4.0), (30, 4.5), (25, 5.0), (21, 5.5), (19, 6.0), (17, 6.5), (16, 7.0), (15, 7.5), (14, 8.0), (0, 8.5))


def grade_of(name):
    """("4-2") → (種 4, 級 2)"""
    return int(name[0]), int(name[2])


def corner_cut(one, two):
    """隅切り長の標準値。第3種は表がないので、同じ級の第4種の値を参考にする（5級は4級と同じ）"""
    a, b = sorted(min(grade_of(n)[1], 4) for n in (one, two))
    return float(CORNER_CUT[a, b])


def shift_length(name, speed, move):
    """本線のシフトに要る長さ"""
    if move <= 1e-6:
        return 0.0
    rural = grade_of(name)[0] == 3
    return max(speed * move / (2.0 if rural else 3.0), (SHIFT_RURAL if rural else SHIFT_URBAN)[speed])


def taper_length(name, speed, wide, road):
    """右折・左折車線へ入るテーパの長さ"""
    table = SLOW_MAIN if grade_of(name)[0] == 3 and road == MAIN else SLOW_OTHER
    return max(speed * wide / 6.0, table[speed])


def slip_width(radius):
    """左折導流路の、縁石から島までの幅の標準値。radius は歩道側の縁石の半径（車にとっては内側）"""
    wide = 3.5
    while wide < 8.5 and next(w for low, w in SLIP_WIDE if radius + wide >= low) > wide:
        wide += 0.5
    return wide + 1.0


# ---------------------------------------------------------------- 点と線
def add(p, d, k=1.0):
    return (p[0] + d[0] * k, p[1] + d[1] * k)


def unit(a, b):
    x, y = b[0] - a[0], b[1] - a[1]
    size = math.hypot(x, y) or 1.0
    return (x / size, y / size)


def gap(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def span(points):
    return sum(gap(a, b) for a, b in zip(points, points[1:]))


def meet(a, b, c, d, slack=1e-9):
    """線分 ab と cd が交わる所の (ab 上の割合, cd 上の割合)。交わらなければ None"""
    rx, ry, sx, sy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
    det = rx * sy - ry * sx
    if abs(det) < 1e-12 * (math.hypot(rx, ry) * math.hypot(sx, sy) + 1e-30):
        return None
    qx, qy = c[0] - a[0], c[1] - a[1]
    t, w = (qx * sy - qy * sx) / det, (qx * ry - qy * rx) / det
    return (t, w) if -slack <= t <= 1 + slack and -slack <= w <= 1 + slack else None


def nearest(points, p):
    """折れ線でいちばん近い所: (離れ, 始まりからの長さ)"""
    best, run = (1e30, 0.0), 0.0
    for a, b in zip(points, points[1:]):
        size = gap(a, b)
        if size < 1e-12:
            continue
        f = min(max(((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / size ** 2, 0.0), 1.0)
        far = gap(p, (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
        if far < best[0]:
            best = (far, run + size * f)
        run += size
    return best


def between(points, t0, t1):
    """折れ線の、始まりからの長さ t0～t1 の部分"""
    out, run = [], 0.0
    for a, b in zip(points, points[1:]):
        size = gap(a, b)
        lo, hi = max(t0, run), min(t1, run + size)
        if size > 1e-12 and hi >= lo:
            for t in (lo, hi):
                f = (t - run) / size
                q = tuple(x + (y - x) * f for x, y in zip(a, b))
                if not out or gap(out[-1], q) > 1e-7:
                    out.append(q)
        run += size
    return out


def crossings(one, two):
    """2本の折れ線が交わる所: [(one の長さ, two の長さ, 点), ...]"""
    out, run = [], 0.0
    boxes = [(min(c[0], d[0]), max(c[0], d[0]), min(c[1], d[1]), max(c[1], d[1])) for c, d in zip(two, two[1:])]
    sizes = [gap(c, d) for c, d in zip(two, two[1:])]
    for a, b in zip(one, one[1:]):
        size, other = gap(a, b), 0.0
        x0, x1, y0, y1 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
        for k, (c, d) in enumerate(zip(two, two[1:])):
            q = boxes[k]
            if q[0] <= x1 and q[1] >= x0 and q[2] <= y1 and q[3] >= y0:
                f = meet(a, b, c, d)
                if f:
                    out.append((run + size * f[0], other + sizes[k] * f[1], tuple(u + (w - u) * f[0] for u, w in zip(a, b))))
            other += sizes[k]
        run += size
    return out


def inside(ring, p):
    """点が多角形の中にあるか"""
    odd = False
    for a, b in zip(ring, ring[1:] + ring[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
            odd = not odd
    return odd


def within(path, p):
    """点が、折れ線の左（道路の側）にあるか"""
    best, side = 1e30, 0.0
    for k, (a, b) in enumerate(zip(path, path[1:])):
        size = gap(a, b) or 1e-12
        f = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / size ** 2
        g = min(max(f, 0.0), 1.0)
        q = (a[0] + (b[0] - a[0]) * g, a[1] + (b[1] - a[1]) * g)
        far = gap(p, q)
        if far < best - 1e-9:
            best = far
            c = path[k - 1] if f < 0 and k else a    # 角にいちばん近いときは、前後の線の平均の向きで決める
            d = path[k + 2] if f > 1 and k + 2 < len(path) else b
            x, y = add(unit(c, q), unit(q, d)) if (f < 0 or f > 1) and gap(c, q) > 1e-9 and gap(q, d) > 1e-9 else unit(a, b)
            side = x * (p[1] - q[1]) - y * (p[0] - q[0])
    return side >= -1e-9


def area(ring):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) / 2


def tangled(ring):
    """輪郭が自分と交わっているか"""
    n = len(ring)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = ring[j], ring[(j + 1) % n]
            if max(c[0], d[0]) < min(a[0], b[0]) or min(c[0], d[0]) > max(a[0], b[0]) or max(c[1], d[1]) < min(a[1], b[1]) or min(c[1], d[1]) > max(a[1], b[1]):
                continue
            if meet(a, b, c, d, -1e-9):
                return True
    return False


def tidy(points, small=1e-4, closed=False):
    """重なった点を除く"""
    out = []
    for p in points:
        if not out or gap(out[-1], p) > small:
            out.append(p)
    while closed and len(out) > 2 and gap(out[0], out[-1]) <= small:
        out.pop()
    return out


def plain(ring):
    """まっすぐな辺の途中の点を除いた輪郭"""
    ring = tidy(ring, closed=True)
    out = []
    for i, p in enumerate(ring):
        a, b = out[-1] if out else ring[-1], ring[(i + 1) % len(ring)]
        long = gap(a, b)
        if long < 1e-9 or abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / long > 1e-6 or (p[0] - a[0]) * (b[0] - p[0]) + (p[1] - a[1]) * (b[1] - p[1]) < 0:
            out.append(p)
    return out if len(out) > 2 else ring


def normals(points):
    """各点での、進む向きの左を向いた法線（折れ点では、平行な線がつながるように伸ばす）"""
    heads = [unit(a, b) for a, b in zip(points, points[1:])]
    out = []
    for i in range(len(points)):
        a, b = heads[max(i - 1, 0)], heads[min(i, len(heads) - 1)]
        x, y = -(a[1] + b[1]), a[0] + b[0]
        size = math.hypot(x, y) or 1.0
        x, y = x / size, y / size
        k = 1.0 / max(-x * a[1] + y * a[0], 0.3)
        out.append((x * k, y * k))
    return out


def aside(points, move):
    """折れ線を左へ move だけずらす。move は数か、点ごとの一覧"""
    moves = move if isinstance(move, (list, tuple)) else [move] * len(points)
    return [add(p, n, m) for p, n, m in zip(points, normals(points), moves)]


def strip(points, left, right):
    """折れ線に沿った帯の輪郭（left・right は左への位置）"""
    return aside(points, left) + aside(points, right)[::-1]


def clip(ring, n, low, high):
    """凸の多角形から、low <= 点・n <= high の部分を切り取る"""
    for sign, limit in ((1, low), (-1, -high)):
        out = []
        for a, b in zip(ring, ring[1:] + ring[:1]):
            fa, fb = (sign * (q[0] * n[0] + q[1] * n[1]) - limit for q in (a, b))
            if fa >= 0:
                out.append(a)
            if (fa > 0) != (fb > 0) and abs(fa - fb) > 1e-12:
                k = fa / (fa - fb)
                out.append((a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k))
        ring = out
        if len(ring) < 3:
            return []
    return ring


def soft_joint(one, two, radius):
    """左が内側になる2本の折れ線の角を、内側に接する円弧で丸める。戻り値: (one の残り, 円弧, two の残り)"""
    for _ in range(12):
        hits = crossings(aside(one, radius), aside(two, radius))
        if hits:
            c = min(hits, key=lambda q: gap(q[2], two[0]))[2]
            sa, sb = nearest(one, c)[1], nearest(two, c)[1]
            p, q = between(one, sa, sa)[0], between(two, sb, sb)[0]
            if sa > 0.2 * span(one) and sb < 0.8 * span(two) and abs(gap(c, p) - radius) < 0.05 and abs(gap(c, q) - radius) < 0.05:
                a0 = math.atan2(p[1] - c[1], p[0] - c[0])
                sweep = (math.atan2(q[1] - c[1], q[0] - c[0]) - a0) % (2 * math.pi)
                arc = [(c[0] + gap(c, p) * math.cos(a0 + sweep * i / 8), c[1] + gap(c, p) * math.sin(a0 + sweep * i / 8)) for i in range(1, 8)]
                return between(one, 0.0, sa), arc, between(two, sb, span(two))
        radius *= 0.7
    return one, [], two


def dense(ring, step):
    """輪郭の辺を、step 以下の長さに分ける"""
    out = []
    for a, b in zip(ring, ring[1:] + ring[:1]):
        m = max(1, int(math.ceil(gap(a, b) / step)))
        out += [(a[0] + (b[0] - a[0]) * i / m, a[1] + (b[1] - a[1]) * i / m) for i in range(m)]
    return out


# ---------------------------------------------------------------- 選んだ線から交差点を見つける
def reach_out(chains, near, far):
    """端が、ほかの線まで届いていないとき、まっすぐ伸ばしてつなぐ。戻り値: (線の一覧, 伸ばした数)"""
    made, count = [list(c) for c in chains], 0
    for i, line in enumerate(made):
        for end in (0, -1):
            tip, before = line[end], line[1 if end == 0 else -2]
            others = [c for k, c in enumerate(made) if k != i]
            if not others or min(nearest(c, tip)[0] for c in others) <= near:
                continue
            goal = add(tip, unit(before, tip), far)
            hits = [(gap(tip, q[2]), q[2]) for c in others for q in crossings([tip[:2], goal], [p[:2] for p in c])]
            if hits:
                p = min(hits)[1] + tuple(tip[2:])
                line.insert(0, p) if end == 0 else line.append(p)
                count += 1
    return made, count


def find(chains, near):
    """交差点の候補: [(点, [腕の中心線, ...]), ...]。腕は、交差点から外へ向かう点の並び"""
    flat = [[p[:2] for p in c] for c in chains]
    spots = []
    for i, one in enumerate(flat):
        for two in flat[i + 1:]:
            spots += [q[2] for q in crossings(one, two)]
            for a, b in ((one, two), (two, one)):
                spots += [tip for tip in (a[0], a[-1]) if nearest(b, tip)[0] <= near]
    groups = []
    for p in spots:
        for g in groups:
            if gap(g[0], p) <= max(4 * near, 1.0):
                break
        else:
            groups.append([p])
    out = []
    for (p, *_rest) in groups:
        legs = []
        for line, plain in zip(chains, flat):
            far, t = nearest(plain, p)
            if far > max(2 * near, 0.02):
                continue
            whole = span(plain)
            hub = between(line, t, t)[:1] or [line[0]]
            if whole - t > 1.0:
                legs.append(hub + [q for q in between(line, t, whole)[1:]])
            if t > 1.0:
                legs.append(hub + between(line, 0.0, t)[::-1][1:])
        kept = []
        for leg in legs:
            d = heading(leg)
            if len(leg) >= 2 and all(abs(turn(d, heading(k))) > math.radians(8) for k in kept):
                kept.append(leg)
        if len(kept) >= 3:
            z = sum(k[0][2] for k in kept) / len(kept)
            out.append((p + (z,), [[p + (z,)] + k[1:] for k in kept]))
    return out


def heading(points, far=3.0):
    """中心線の始まりの向き"""
    part = between([p[:2] for p in points], 0.0, far)
    return unit(part[0], part[-1]) if len(part) > 1 else unit(points[0], points[1])


def turn(a, b):
    """向き a から b への角度（左が +）"""
    return math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])


# ---------------------------------------------------------------- 腕
class Leg:
    """交差点から外へ伸びる道路1本"""

    def __init__(self, line, road):
        self.line = [tuple(p) for p in tidy(line, 1e-3)]
        self.road = road
        self.partner = None                          # 向かい側の腕の番号
        self.d = unit(self.line[0], self.line[1])
        self.own = span(self.line)
        flat = [p[:2] for p in self.line]
        first, last = unit(flat[0], flat[1]), unit(flat[-2], flat[-1])
        self.pts = [add(flat[0], first, -80.0)] + flat[:1] + flat[1:] + [add(flat[-1], last, 3000.0)]        # 前後は、まっすぐ続く物とする
        self.run = [-80.0]
        for a, b in zip(self.pts, self.pts[1:]):
            self.run.append(self.run[-1] + gap(a, b))
        self.n = normals(self.pts)
        self.curved = len(flat) > 2

    def at(self, s, u=0.0):
        k = 0
        while k < len(self.run) - 2 and self.run[k + 1] < s:
            k += 1
        f = (s - self.run[k]) / (self.run[k + 1] - self.run[k])
        a, b, n, m = self.pts[k], self.pts[k + 1], self.n[k], self.n[k + 1]
        return (a[0] + (b[0] - a[0]) * f + (n[0] + (m[0] - n[0]) * f) * u, a[1] + (b[1] - a[1]) * f + (n[1] + (m[1] - n[1]) * f) * u)

    def steps(self, s0, s1, extra=()):
        """s0～s1 で、線が曲がる所"""
        return sorted({s0, s1} | {s for s in list(self.run[1:-1]) + list(extra) if min(s0, s1) < s < max(s0, s1)})

    def reach(self, p):
        """点が、中心線のどの長さの所にあるか"""
        return nearest(self.pts, p)[1] - 80.0

    def path(self, s0, s1, u, extra=()):
        """横の位置 u(s) の線。u は数か関数"""
        f = u if callable(u) else (lambda _s: u)
        row = [self.at(s, f(s)) for s in self.steps(s0, s1, extra)]
        return row if s1 >= s0 else row[::-1]

    def ring(self, points):
        """(s, u) の多角形を平面へ移す。曲がった道路では、辺を細かく分ける"""
        out = []
        for (s0, u0), (s1, u1) in zip(points, points[1:] + points[:1]):
            m = max(1, int(abs(s1 - s0) / 1.0)) if self.curved else 1
            out += [self.at(s0 + (s1 - s0) * i / m, u0 + (u1 - u0) * i / m) for i in range(m)]
        return out


def steps_of(rows):
    """[(s, 値), ...] を結ぶ折れ線の関数。両端の外は同じ値"""
    def value(s):
        if s <= rows[0][0]:
            return rows[0][1]
        for (a, p), (b, q) in zip(rows, rows[1:]):
            if s <= b:
                return p + (q - p) * (s - a) / (b - a) if b > a else q
        return rows[-1][1]
    return value


def arrange(lines, swap=False):
    """腕を左回りに並べ、主道路と従道路に分ける"""
    lines = sorted(lines, key=lambda k: math.atan2(*heading(k)[::-1]) % (2 * math.pi))
    n = len(lines)
    dirs = [heading(k) for k in lines]
    if n == 4:
        pairs = [(0, 2), (1, 3)]
        if swap:
            pairs.reverse()
        legs = [Leg(k, MAIN if i in pairs[0] else SIDE) for i, k in enumerate(lines)]
        for a, b in pairs:
            legs[a].partner, legs[b].partner = b, a
        return legs
    a, b = max(((i, j) for i in range(n) for j in range(i + 1, n)), key=lambda q: abs(turn(dirs[q[0]], dirs[q[1]])))
    legs = [Leg(k, MAIN if i in (a, b) else SIDE) for i, k in enumerate(lines)]
    legs[a].partner, legs[b].partner = b, a
    return legs


# ---------------------------------------------------------------- 計画
class Plan:
    """設定 v から、交差点のすべての形を平面で決める

    v["roads"] = (主道路, 従道路)。それぞれ kind, speed, lanes, wide, shoulder, median, walk, right, right_wide, right_long,
    left, left_wide, left_long, cross, stop, center。v["corners"] は (車道のR, 隅切り) の一覧か None（標準値）
    """

    def __init__(self, legs, v):
        self.legs, self.v, self.notes, self.errors = legs, v, [], []
        self.white, self.yellow, self.medians = [], [], []
        n = len(legs)
        for i, leg in enumerate(legs):
            r = v["roads"][leg.road]
            leg.r = r
            leg.moves = {}
            for j, other in enumerate(legs):
                if j != i:
                    angle = turn((-leg.d[0], -leg.d[1]), other.d)
                    leg.moves[j] = "S" if j == leg.partner else ("L" if angle > 0 else "R")
            kinds = set(leg.moves.values())
            leg.bay = r["right_wide"] if r["right"] and "R" in kinds else 0.0
            leg.extra = r["left_wide"] if r["left"] and "L" in kinds else 0.0
            leg.kinds = kinds
        for leg in legs:                             # まん中の幅は、向かい側とそろえる（直進の車が横へずれないように）
            pair = [leg] + ([legs[leg.partner]] if leg.partner is not None else [])
            leg.mid = max([leg.r["median"]] + [k.bay for k in pair])
            leg.half = leg.mid / 2 + leg.r["lanes"] * leg.r["wide"] + leg.r["shoulder"]
        self.angles = [turn(legs[i].d, legs[(i + 1) % n].d) % (2 * math.pi) for i in range(n)]
        self.slip, number = [], 0                    # 角ごとに、左折導流路を付けるか
        for angle in self.angles:
            self.slip.append(angle < THROUGH and bool(v["slip"]) and v["slip"][number % 4])
            number += angle < THROUGH
        for i, leg in enumerate(legs):
            leg.island = {1: self.slip[i], -1: self.slip[i - 1]}                          # その側に三角の島があるか
            leg.tip = {1: 0.0, -1: 0.0}
        self.islands = []
        self.cross_places(n)
        self.sections()
        self.corners(n)
        lost = [number for kind, number, _x in self.notes if kind == "island"]
        if lost:                                     # 島を作れない角は、ふつうの角に戻して計算し直す
            self.__init__(legs, dict(v, slip=[on and k + 1 not in lost for k, on in enumerate(v["slip"])]))
            self.notes += [("island", number, 0.0) for number in lost]
            return
        self.outline()

    # -------- 横断歩道・停止線の位置と、幅の変わり方
    def cross_places(self, n):
        v, legs = self.v, self.legs
        reach = [[] for _ in legs]
        for i in range(n):
            if self.angles[i] >= THROUGH:
                continue
            a, b = legs[i], legs[(i + 1) % n]
            one = [a.at(s, a.half) for s in a.steps(-60.0, 400.0)]
            two = [b.at(s, -(b.half + b.extra)) for s in b.steps(-60.0, 400.0)]
            hit = crossings(one, two)
            if not hit:
                self.errors.append("corner")
                continue
            p = min(hit, key=lambda q: gap(q[2], a.pts[1]))[2]
            radius, cut = self.sizes(a, b, sum(1 for k in range(i) if self.angles[k] < THROUGH))
            walk = a.r["walk"] or b.r["walk"]
            bend = self.round(one, two, radius if walk else cut, "radius" if walk else v["cut_shape"], v["cut_by"])["arc"]
            if self.slip[i]:                         # 導流路の角では、横断歩道は島で終わる
                reach[i].append(a.reach(p))
                reach[(i + 1) % n].append(b.reach(p))
                continue
            for leg, row in ((a, reach[i]), (b, reach[(i + 1) % n])):                     # するどい角では、丸みの外まで横断歩道を下げる
                row.append(max(leg.reach(p), min(leg.reach(q) for q in bend) + 0.5 - v["setback"]))
        for leg, row in zip(legs, reach):
            leg.edge = max(max(row), 0.5) if row else leg.half         # 交わる道路の車道の端
            s = leg.edge + v["setback"]
            leg.cross = (s, s + v["cross_wide"]) if leg.r["cross"] else None
            s = leg.cross[1] if leg.cross else s
            leg.begin = s                                              # 白線の始まり
            leg.stop = s + (v["stop_gap"] if leg.cross else 0.0)

    def sizes(self, a, b, number):
        """角の (車道のR, 隅切り)"""
        if self.v["corners"]:
            return self.v["corners"][number % len(self.v["corners"])]
        cut = corner_cut(a.r["kind"], b.r["kind"])
        return {12.0: 12.0, 10.0: 10.0, 5.0: 6.0, 3.0: 5.0}[cut], cut

    def sections(self):
        v = self.v
        for k, leg in enumerate(self.legs):
            r, s = leg.r, leg.stop
            swing = [leg.edge + v["slip_radius"] / math.tan(self.angles[i] / 2) for i, on in ((k, self.slip[k]), (k - 1, self.slip[k - 1])) if on]
            name, speed = r["kind"], r["speed"]
            move = (leg.mid - r["median"]) / 2
            auto = v["auto_taper"]
            leg.store = s + r["right_long"] if leg.bay else s
            leg.open = leg.store + ((taper_length(name, speed, leg.bay, leg.road) if auto else v["taper"]) if leg.bay else (5.0 if move > 0 else 0.0))
            leg.shift = leg.open + (shift_length(name, speed, move) if auto or move <= 1e-6 else v["shift"])
            leg.left_end = s + r["left_long"] if leg.extra else s
            if leg.extra and self.slip[k - 1]:       # 導流路の曲がりが終わるまで、左折車線を続ける
                leg.left_end = max(leg.left_end, swing[-1] + 8.0)
            leg.left_open = leg.left_end + ((taper_length(name, speed, leg.extra, leg.road) if auto else v["taper"]) if leg.extra else 0.0)
            leg.end = max(v["arm"], leg.stop + 5.0, *([leg.shift + 5.0] if leg.mid else []), *([leg.left_open + 5.0] if leg.extra else []), *(q + 8.0 for q in swing))
            leg.center = steps_of([(leg.open, leg.mid), (leg.shift, r["median"])])
            lanes = r["lanes"] * r["wide"]
            added = steps_of([(leg.left_end, leg.extra), (leg.left_open, 0.0)])
            leg.added = added
            leg.side = {1: (lambda q, k=leg, w=lanes, h=r["shoulder"]: k.center(q) / 2 + w + h),
                        -1: (lambda q, k=leg, w=lanes, h=r["shoulder"]: k.center(q) / 2 + w + h + k.added(q))}
            leg.cuts = [leg.store, leg.open, leg.shift, leg.left_end, leg.left_open]

    # -------- 角（車道の端の丸みと、隅切り）
    def kerb(self, leg, side, more):
        """車道の端（more = 歩道の幅を足すと、道路の端）を、内から外へ"""
        return leg.path(-60.0, leg.end, lambda s: side * (leg.side[side](s) + more), leg.cuts)

    def corners(self, n):
        v, legs = self.v, self.legs
        self.inner, self.outer, self.ends, self.chosen = [], [], [], []
        number = 0
        for i in range(n):
            a, b = legs[i], legs[(i + 1) % n]
            wa, wb = a.r["walk"], b.r["walk"]
            through = self.angles[i] >= THROUGH
            if through:
                radius = cut = 0.0
            else:
                radius, cut = self.sizes(a, b, number)
                number += 1
            if self.slip[i]:
                self.slip_corner(i, a, b, number)
                continue
            far = self.round(self.kerb(a, 1, wa), self.kerb(b, -1, wb), cut, v["cut_shape"], v["cut_by"])
            if not wa and not wb:
                near, used = far, 0.0                # 歩道がなければ、隅切りの線が車道の端
            else:
                used = radius
                for _ in range(40):
                    near = self.round(self.kerb(a, 1, 0.0), self.kerb(b, -1, 0.0), used, "radius", "")
                    if used < 0.3 or self.fits(near, far, wa, wb):
                        break
                    used *= 0.92
                if radius - used > 0.05:
                    self.notes.append(("radius", number, used))
            self.inner.append(near)
            self.outer.append(far)
            if not through:
                self.chosen.append({"radius": used, "cut": cut, "length": gap(*far["cut"]) if far["cut"] else 0.0, "side": far["a"], "walk": bool(wa or wb), "at": far["tip"], "from": a, "to": b})

    def slip_corner(self, i, a, b, number):
        """左折導流路の角。大きな丸みの縁石と、三角の島"""
        v, used = self.v, self.v["slip_radius"]
        wa, wb = a.r["walk"], b.r["walk"]
        for _ in range(40):
            near = self.round(self.kerb(a, 1, 0.0), self.kerb(b, -1, 0.0), used, "radius", "")
            far = self.round(self.kerb(a, 1, wa), self.kerb(b, -1, wb), max(used - max(wa, wb), 1.0) + 0.05, "radius", "") if wa or wb else near
            if used < 6.0 or (not wa and not wb and near["long"] is not None) or ((wa or wb) and far["long"] is not None and self.fits(near, far, wa, wb)):
                break
            used *= 0.94
        if v["slip_radius"] - used > 0.05:
            self.notes.append(("radius", number, used))
        self.inner.append(near)
        self.outer.append(far)
        wide = v["slip_wide"] or slip_width(used)
        self.chosen.append({"radius": used, "cut": 0.0, "length": 0.0, "side": 0.0, "walk": bool(wa or wb), "at": far["tip"], "from": a, "to": b, "slip": wide})
        self.make_island(a, b, near, wide, number)

    def make_island(self, a, b, near, wide, number):
        """直進の道路2本の縁と、導流路の内側の線に囲まれた三角の島"""
        one = self.kerb(a, 1, 0.0)
        two = b.path(-60.0, b.end, lambda s: -(b.side[-1](s) - b.added(s)), b.cuts)
        rim = tidy(aside(tidy(near["points"], 1e-3), wide), 1e-3)
        hub = self.legs[0].pts[1]
        tips = crossings(one, two)
        out = None
        if tips:
            ta, tb, tip = min(tips, key=lambda q: gap(q[2], hub))
            ha = [q for q in crossings(one, rim) if q[0] > ta + 0.5]
            hb = [q for q in crossings(two, rim) if q[0] > tb + 0.5]
            if ha and hb and within(rim, tip):
                qa, qb = min(ha), min(hb)
                if qb[1] > qa[1]:
                    sides = [between(one, ta, qa[0]), between(rim, qa[1], qb[1]), between(two, tb, qb[0])[::-1]]
                    size, arcs = area(tidy(sides[0] + sides[1] + sides[2], closed=True)), []
                    for n in range(3):               # 3つの角を丸める
                        k = (n + 1) % 3
                        sides[n], arc, sides[k] = soft_joint(sides[n], sides[k], 0.6)
                        arcs.append(arc)
                    ring = tidy([p for n in range(3) for p in sides[n] + arcs[n]], 1e-3, closed=True)
                    if size > 3.0 and len(ring) > 2 and not tangled(ring) and area(ring) > 2.0:
                        out = ring
        path = near["points"]
        mid = nearest(path, near["arc"][len(near["arc"]) // 2])[1]
        half = self.v["cross_wide"] / 2
        place = {"from": a, "to": b, "near": near, "wide": wide, "zone": (mid - half, mid + half) if a.cross or b.cross else None, "ring": None, "kerbs": [], "open": False}
        near["slip"] = place
        if out is None:
            self.notes.append(("island", number, 0.0))
            a.island[1] = b.island[-1] = False
            place["zone"] = (mid - half, mid + half) if place["zone"] else None
            return
        a.tip[1], b.tip[-1] = a.reach(qa[2]), b.reach(qb[2])
        place["rim"] = between(rim, qa[1], qb[1])
        ring = place["ring"] = out
        center = nearest(rim, near["arc"][len(near["arc"]) // 2])[1]
        rows = dense(ring, 0.15)
        free = []
        for p in rows:                               # 横断歩道につながる所は、縁石を付けない
            clear = False
            for leg, line in ((a, one), (b, two)):
                clear |= bool(leg.cross) and leg.cross[0] <= leg.reach(p) <= leg.cross[1] and nearest(line, p)[0] < 0.06
            if place["zone"] and not clear:
                far, t = nearest(rim, p)
                clear = far < 0.06 and abs(t - center) <= half
            free.append(clear)
        place["middle"], place["half"] = center, half
        place["open"] = any(free)
        if all(free) or not any(free):
            m = len(rows) // 2
            place["kerbs"] = [] if all(free) else [rows[:m + 1], rows[m:] + rows[:1]]
        else:
            k = free.index(True)
            rows, free = rows[k:] + rows[:k], free[k:] + free[:k]
            run = []
            for p, clear in zip(rows + rows[:1], free + [True]):
                if not clear:
                    run.append(p)
                elif run:
                    if len(run) > 2:
                        place["kerbs"].append(run)
                    run = []
        for leg, side in ((a, 1), (b, -1)):
            if leg.cross and leg.cross[1] > leg.tip[side] - 0.3:
                self.notes.append(("narrow", number, 0.0))
                break
        self.islands.append(place)

    @staticmethod
    def fits(near, far, wa, wb):
        """車道の丸みが、歩道の中に収まっているか"""
        if near["long"] is None:
            return False
        row = near["arc"]
        if not all(within(far["points"], p) for p in row[1:-1]):
            return False
        keep = 0.55 * min([w for w in (wa, wb) if w] or [0.0])
        if wa and wb and nearest(far["points"], row[len(row) // 2])[0] < keep:
            return False
        return (wa or near["sa"] <= far["sa"] + 1e-6) and (wb or near["sb"] <= far["sb"] + 1e-6)

    def round(self, one, two, size, shape, by):
        """2本の縁をつなぐ。one は内から外へ向かう左の縁、two は次の腕の右の縁。points は one の外端から two の外端まで"""
        hub = self.legs[0].pts[1]
        hits = crossings(one, two)
        la, lb = span(one), span(two)
        if not hits:                                 # ほとんど真っすぐ。中心のまん前でつなぐ
            ta, tb = nearest(one, hub)[1], nearest(two, hub)[1]
            a, b = between(one, ta, la), between(two, tb, lb)
            mid = ((a[0][0] + b[0][0]) / 2, (a[0][1] + b[0][1]) / 2)
            points = a[:0:-1] + [mid] + b[1:]
            return {"points": tidy(points), "arc": [mid], "cut": None, "a": 0.0, "sa": ta, "sb": tb, "tip": mid, "hub": hub, "long": 0.0}
        ta, tb, tip = min(hits, key=lambda q: gap(q[2], hub))
        da, db = unit(tip, between(one, ta, min(ta + 1.0, la))[-1]), unit(tip, between(two, tb, min(tb + 1.0, lb))[-1])
        angle = abs(turn(da, db))
        out = {"tip": tip, "hub": hub, "cut": None, "a": 0.0, "long": 0.0}
        if size < 0.05 or angle > math.radians(174):
            points, out["arc"], out["sa"], out["sb"] = between(one, ta, la)[::-1] + between(two, tb, lb)[1:], [tip], ta, tb
        else:
            if shape == "radius":
                arc = self.arc(one, two, size, tip)
                if arc is None:
                    arc = ([tip, tip], ta, tb)
                    out["long"] = None
                row, sa, sb = arc
            else:
                back = size if by == "side" else size / (2 * math.sin(angle / 2))                          # 角から、両側へ測った長さ
                back = min(back, 0.9 * (la - ta), 0.9 * (lb - tb))
                sa, sb = ta + back, tb + back
                row = [between(one, sa, sa)[0], between(two, sb, sb)[0]]
                out["a"], out["cut"] = back, (row[0], row[1])
                if shape == "arc":
                    bent = self.arc(one, two, back * math.tan(angle / 2), tip)
                    if bent:
                        row, sa, sb = bent
            points, out["arc"], out["sa"], out["sb"] = between(one, sa, la)[::-1][:-1] + list(row) + between(two, sb, lb)[1:], list(row), sa, sb
        out["points"] = tidy(points)
        return out

    @staticmethod
    def arc(one, two, radius, tip):
        """2本の縁に接する円弧。戻り値: (点の並び, one の接点の長さ, two の接点の長さ)"""
        hits = crossings(aside(one, radius), aside(two, -radius))          # 道路の外側へずらした線の交わる所が、円の中心
        if not hits:
            return None
        c = min(hits, key=lambda q: gap(q[2], tip))[2]
        sa, sb = nearest(one, c)[1], nearest(two, c)[1]
        if sa > span(one) - 0.2 or sb > span(two) - 0.2:
            return None
        p, q = between(one, sa, sa)[0], between(two, sb, sb)[0]
        a0, a1 = math.atan2(p[1] - c[1], p[0] - c[0]), math.atan2(q[1] - c[1], q[0] - c[0])
        sweep = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        m = max(4, int(math.ceil(abs(sweep) / (2 * math.acos(max(1 - SAG / radius, 0.0))))) if radius > SAG else 4)
        r0, r1 = gap(c, p), gap(c, q)
        row = [(c[0] + (r0 + (r1 - r0) * i / m) * math.cos(a0 + sweep * i / m), c[1] + (r0 + (r1 - r0) * i / m) * math.sin(a0 + sweep * i / m)) for i in range(m + 1)]
        return [p] + row[1:-1] + [q], sa, sb

    # -------- 面
    def outline(self):
        n, v = len(self.legs), self.v
        self.pave = tidy([p for k in self.inner for p in k["points"]], closed=True)
        self.site = tidy([p for k in self.outer for p in k["points"]], closed=True)
        self.walks, self.kerbs, self.ramps, self.tiles = [], [], [], []
        if tangled(self.pave) or tangled(self.site) or area(self.pave) <= 0:
            self.errors.append("shape")
            return
        drop = max(v["walk_high"] - 0.02, 0.0) / 0.05                  # 2 cm の段まで、5% で下げるのに要る奥行き
        for i in range(n):
            a, b = self.legs[i], self.legs[(i + 1) % n]
            wa, wb = a.r["walk"], b.r["walk"]
            near, far = self.inner[i], self.outer[i]
            zones = self.zones(near["points"], a, b) if "slip" not in near else [near["slip"]["zone"]] if near["slip"]["zone"] else []
            self.edge_line(near, a, b, zones)
            if not wa and not wb:
                continue
            path, rim = near["points"], far["points"]
            whole = span(path)
            lo = 0.0 if wa else self.length_at(path, far, 0)
            hi = whole if wb else self.length_at(path, far, 1)
            rim = between(rim, 0.0 if wa else self.length_at(rim, far, 0), span(rim) if wb else self.length_at(rim, far, 1))
            zones = [(max(p, lo), min(q, hi)) for p, q in zones if min(q, hi) - max(p, lo) > 0.3]
            least = min(w for w in (wa, wb) if w)
            dip = min(drop, least * 0.6)
            edge, now = [], lo                       # 歩道の車道側の縁。横断歩道の所は、下げる坂の分だけ奥へ
            for p, q in zones + [(hi, hi)]:
                part = between(path, now, p)
                if p - now > 0.2:
                    self.kerbs.append(part)
                edge += part
                if q > p:
                    row = between(path, p, q)
                    back = aside(row, -dip)
                    if dip > 0.02 and self.holds(back, far) and not tangled(tidy(row + back[::-1], closed=True)):
                        self.ramps.append((row, back))
                        edge += back
                    else:
                        edge += row
                    tile = strip(row, -(dip + 0.10), -(dip + 0.70))
                    if v["tiles"] and self.holds(aside(row, -(dip + 0.75)), far) and not tangled(tidy(tile, closed=True)):
                        self.tiles.append(tile)
                now = q
            ring = tidy(edge + rim[::-1], closed=True)
            if len(ring) > 2 and abs(area(ring)) > 0.01 and not tangled(ring):
                self.walks.append(ring)
            else:
                self.errors.append("walk")

    @staticmethod
    def holds(row, far):
        """歩道の中に収まるか"""
        return all(within(far["points"], p) and nearest(far["points"], p)[0] > 0.03 for p in row)

    @staticmethod
    def length_at(path, far, last):
        """歩道のない側の道路で、隅切りが終わる所の長さ"""
        p = far["arc"][-1 if last else 0]
        return nearest(path, p)[1]

    def zones(self, path, a, b):
        """縁に沿った、横断歩道の範囲 [(始まり, 終わり), ...]"""
        out = []
        for leg, row, back in ((a, path, False), (b, path[::-1], True)):
            if not leg.cross:
                continue
            whole, run, marks, low = span(path), 0.0, [], (1e9, 0.0)
            for p, q in zip(row, row[1:]):
                s, t = leg.reach(p), leg.reach(q)
                for goal in leg.cross[::-1][len(marks):]:
                    if s >= goal >= t and s > t:
                        marks.append(run + gap(p, q) * (s - goal) / (s - t))
                run += gap(p, q)
                low = min(low, (t, run))
                if len(marks) == 2 or t > low[0] + 1.0:
                    break
            if len(marks) == 1:
                marks.append(low[1])
            if len(marks) == 2:
                out.append((whole - marks[1], whole - marks[0]) if back else tuple(marks))
        out.sort()
        if len(out) == 2 and out[1][0] - out[0][1] < 0.3:
            out = [(out[0][0], max(out[0][1], out[1][1]))]
        return out

    def edge_line(self, near, a, b, zones):
        """車道外側線"""
        if not self.v["edge"]:
            return
        path = near["points"]
        whole = span(path)
        p, q = nearest(path, near["arc"][0])[1], nearest(path, near["arc"][-1])[1]
        ha, hb = a.r["shoulder"] + LINE / 2, b.r["shoulder"] + LINE / 2
        now = 0.0
        for z0, z1 in zones + [(whole, whole)]:
            if z0 - now > 0.5:
                row, run, moves = between(path, now, z0), now, []
                for k, here in enumerate(row):
                    run += gap(row[k - 1], here) if k else 0.0
                    moves.append(ha if run <= p else hb if run >= q else ha + (hb - ha) * (run - p) / (q - p))
                self.white.append(strip(row, [m + LINE / 2 for m in moves], [m - LINE / 2 for m in moves]))
            now = z1

    # -------- 標示
    def band(self, leg, s0, s1, u, wide=LINE):
        """中心線に沿った白線"""
        if s1 - s0 < 0.1:
            return
        f = u if callable(u) else (lambda _s: u)
        self.white.append(leg.path(s0, s1, lambda s: f(s) + wide / 2, leg.cuts) + leg.path(s1, s0, lambda s: f(s) - wide / 2, leg.cuts))

    def dashes(self, leg, s0, s1, u, on=5.0, off=5.0, wide=LINE):
        s = s0
        while s < s1 - 0.3:
            self.band(leg, s, min(s + on, s1), u, wide)
            s += on + off

    def marks(self):
        """白線・横断歩道・矢印・ゼブラ"""
        for leg in self.legs:
            r = leg.r
            lanes, wide = r["lanes"], r["wide"]
            solid = min(leg.stop + 30.0, leg.end)    # 停止線の手前 30 m は実線
            if leg.cross:
                self.zebra_crossing(leg)
            if r["stop"]:
                right = -leg.mid / 2 + leg.bay if leg.mid else 0.0
                s, u = leg.stop, -(leg.half + (0.0 if leg.island[-1] else leg.extra) - r["shoulder"])
                self.white.append(leg.ring([(s, u), (s + 0.45, u), (s + 0.45, right), (s, right)]))
            if r["center"]:
                if leg.mid:
                    self.middle(leg)
                else:
                    self.band(leg, leg.begin, solid, 0.0)
                    self.dashes(leg, solid + 5.0, leg.end, 0.0)
                for i in range(1, lanes):            # 車線境界線
                    self.band(leg, leg.stop, solid, lambda s, i=i: -leg.center(s) / 2 - i * wide)
                    self.dashes(leg, solid + 5.0, leg.end, lambda s, i=i: -leg.center(s) / 2 - i * wide)
                    self.dashes(leg, leg.begin, leg.end, lambda s, i=i: leg.center(s) / 2 + i * wide)
            if leg.extra:
                edge = -(leg.mid / 2 + lanes * wide)
                at = lambda s: -(leg.center(s) / 2 + lanes * wide)
                self.band(leg, leg.stop, leg.left_end, at if leg.mid else edge)
                self.dashes(leg, leg.left_end, leg.left_open, at if leg.mid else edge, 2.0, 2.0)
            if self.v["arrows"]:
                self.arrows(leg)
        if self.v["guide"]:
            self.guides()
        for k in self.inner:
            if "slip" in k:
                self.slip_marks(k["slip"])

    def slip_marks(self, place):
        """導流路の横断歩道と、島のまわりの白線"""
        a, b, wide, path = place["from"], place["to"], place["wide"], place["near"]["points"]
        if place["zone"]:
            row = between(path, *place["zone"])
            m = int((wide / 2 - 0.375) / 0.9)
            for i in range(-m, m + 1):
                self.white.append(strip(row, wide / 2 + 0.9 * i + 0.225, wide / 2 + 0.9 * i - 0.225))
        if not place["ring"]:
            return
        if self.v["edge"]:
            whole, lo, hi = span(place["rim"]), 0.5, span(place["rim"]) - 0.5
            first = nearest(place["rim"], place["rim"][0])[1]
            mid = whole / 2 if not place["zone"] else min(max(nearest(place["rim"], between(path, sum(place["zone"]) / 2, sum(place["zone"]) / 2)[0])[1], 0.0), whole)
            cut = place["half"] + 0.1 if place["zone"] else 0.0
            for t0, t1 in ((lo, mid - cut), (mid + cut, hi)):
                if t1 - t0 > 0.5:
                    self.white.append(strip(between(place["rim"], first + t0, first + t1), -0.20, -0.35))
            for leg, side, start, arc in ((a, 1, a.begin, place["near"]["arc"][0]), (b, -1, b.stop, place["near"]["arc"][-1])):
                if side < 0 and leg.extra:           # 左折車線があれば、車線の線がその役をする
                    continue
                at = lambda s, k=leg, w=side: w * (k.side[w](s) - (k.added(s) if w < 0 else 0.0) - k.r["shoulder"] - LINE / 2)
                self.band(leg, start, leg.tip[side], at)
                self.dashes(leg, leg.tip[side] + 1.0, leg.reach(arc), at, 2.0, 2.0)

    def zebra_crossing(self, leg):
        wide, pitch = 0.45, 0.90
        s0, s1 = leg.cross
        m = int((leg.half + leg.extra + 30.0) / pitch)
        for way in (1, -1):                          # まん中から両側へ、車道の端まで
            for i in range(0 if way > 0 else 1, m + 1):
                u = way * i * pitch
                ring = leg.ring([(s0, u - wide / 2), (s1, u - wide / 2), (s1, u + wide / 2), (s0, u + wide / 2)])
                if not all(inside(self.pave, p) for p in ring) or (leg.island[way] and abs(u) + wide / 2 > leg.half):
                    break
                self.white.append(ring)

    def middle(self, leg):
        """右折車線の線と、残りのまん中（ゼブラ・縁石の中央帯）"""
        r, mid, bay, s = leg.r, leg.mid, leg.bay, leg.stop
        low = lambda q: -leg.center(q) / 2
        high = lambda q: leg.center(q) / 2
        stop = leg.end if r["median"] else leg.shift
        div = -mid / 2 + bay
        if bay:
            self.band(leg, s, leg.store, lambda q: -mid / 2)                                # 直進車線との境
            self.dashes(leg, leg.store, leg.open, lambda q: -mid / 2, 2.0, 2.0)
            self.band(leg, s, leg.store, div if mid - bay > 0.05 else mid / 2)
            floor = steps_of([(leg.store, div), (leg.open, -mid / 2)])
        else:
            floor = lambda q: -mid / 2
        under = lambda q: floor(q) if q <= leg.open else low(q)
        spots = sorted({q for q in (s, leg.store, leg.open, leg.shift, stop) if s <= q <= stop})
        if leg.bay:
            self.band(leg, leg.store, leg.open, under)
            self.band(leg, leg.open, stop, low)
        else:
            self.band(leg, s, stop, under)
        self.band(leg, leg.store if bay and mid - bay <= 0.05 else s, stop, high)
        if r["kerb"]:
            row = [q for q in spots if high(q) - under(q) > 0.9]
            full = [(q0 + (q1 - q0) * i / 20.0) for q0, q1 in zip(spots, spots[1:]) for i in range(21)]
            wide = [q for q in full if high(q) - under(q) >= 0.9]
            if wide and wide[-1] - wide[0] > 1.0:
                a, b = wide[0] + (0.5 if wide[0] <= s + 1e-6 else 0.0), wide[-1]
                row = sorted({a, b} | {q for q in row if a < q < b})
                self.medians.append(leg.ring([(q, under(q) + 0.25) for q in row] + [(q, high(q) - 0.25) for q in row[::-1]]))
            return
        k = math.sqrt(0.5)
        thick, pitch = self.v["stripe"], self.v["stripe"] + self.v["stripe_gap"]
        for q0, q1 in zip(spots, spots[1:]):
            cell = tidy([(q0, under(q0)), (q1, under(q1)), (q1, high(q1)), (q0, high(q0))], closed=True)
            if len(cell) < 3 or abs(area(cell)) < 0.02:
                continue
            rows = [p[0] * k + p[1] * k for p in cell]
            for i in range(int(math.floor(min(rows) / pitch)) - 1, int(math.ceil(max(rows) / pitch)) + 1):
                piece = tidy(clip(cell, (k, k), i * pitch, i * pitch + thick), 1e-3, True)
                if len(piece) >= 3 and abs(area(piece)) > 0.01:
                    self.white.append(leg.ring(piece))

    def arrows(self, leg):
        """進行方向別の矢印。入ってくる車線ごとに、行ける向きを示す"""
        r, rows = leg.r, []
        if leg.bay:
            rows.append((-leg.mid / 2 + leg.bay / 2, {"R"}, leg.store - leg.stop))
        for i in range(r["lanes"]):
            kinds = {"S"} & leg.kinds
            if i == 0 and "R" in leg.kinds and not leg.bay:
                kinds.add("R")
            if i == r["lanes"] - 1 and "L" in leg.kinds and not leg.extra:
                kinds.add("L")
            rows.append((-leg.mid / 2 - (i + 0.5) * r["wide"], kinds, leg.end - leg.stop))
        if leg.extra:
            rows.append((-(leg.mid / 2 + r["lanes"] * r["wide"] + leg.extra / 2), {"L"}, leg.left_end - leg.stop))
        if len(rows) < 2:                            # 1車線だけなら、矢印はいらない
            return
        for u, kinds, room in rows:
            base = leg.stop + 10.0
            if kinds == {"L"} and leg.extra and leg.island[-1]:
                base, room = max(base, leg.tip[-1] + 6.5), leg.left_end - leg.stop
            for s in (base, base + 20.0):
                if s - leg.stop > room or (s > leg.open and leg.mid > r["median"]):
                    continue
                for shape in arrow(kinds):
                    self.white.append(leg.ring([(s - x, u - y) for x, y in shape]))

    def guides(self):
        """右折する車を導く破線"""
        for leg in self.legs:
            for j, kind in leg.moves.items():
                if kind != "R" or not leg.bay:
                    continue
                goal = self.legs[j]
                a, b = leg.at(leg.edge, -leg.mid / 2 + 0.2), goal.at(goal.edge, goal.mid / 2 + goal.r["wide"] - 0.2)
                da, db = (-leg.d[0], -leg.d[1]), goal.d
                f = meet(add(a, da, 0.0), add(a, da, 200.0), add(b, db, -200.0), b)
                if not f:
                    continue
                c = add(a, da, 200.0 * f[0])
                row = [tuple((1 - t) ** 2 * p + 2 * t * (1 - t) * q + t * t * w for p, q, w in zip(a, c, b)) for t in [i / 40.0 for i in range(41)]]
                whole, s = span(row), 1.0
                while s < whole - 1.0:
                    part = tidy(between(row, s, min(s + 2.0, whole)))
                    if len(part) > 1:
                        self.white.append(strip(part, LINE / 2, -LINE / 2))
                    s += 4.0

    # -------- 信号機を立てる所
    def free(self, p, away=0.4):
        """柱を立てられる所か（車道の外か、島の上）"""
        for k in self.islands:
            if inside(k["ring"], p):
                return nearest(k["ring"] + k["ring"][:1], p)[0] >= min(away, 0.35)
        return not inside(self.pave, p) and nearest(self.pave + self.pave[:1], p)[0] >= away

    def stand(self, start, way, most=14.0, away=0.4):
        """start から way の向きへ進んで、最初に柱を立てられる所"""
        for i in range(int(most / 0.2) + 1):
            p = add(start, way, 0.2 * i)
            if self.free(p, away):
                return p
        return None

    def signals(self):
        """車の信号は交差点の向こう側の左、歩行者の信号は横断歩道の両端"""
        v = self.v
        self.poles, self.walkers = [], []
        if not v["signal"]:
            return
        hub = self.legs[0].pts[1]
        for leg in self.legs:
            r, arrow_on = leg.r, bool(leg.bay) and v["signal_arrow"]
            go = (-leg.d[0], -leg.d[1])
            left = (-go[1], go[0])
            spots = []
            if leg.partner is not None:
                q = self.legs[leg.partner]
                s = q.edge + 1.2
                if q.cross:
                    s = min(s, q.cross[0] - 0.4)
                for s in (s, (q.cross[1] if q.cross else s) + 0.6, q.begin + 4.0, q.begin + 9.0):           # 斜めの交差で立てられないときは、少し先へ
                    n = unit(q.at(s), q.at(s, 1.0))
                    p = self.stand(q.at(s, q.half + 0.5), n, 7.0)
                    if p:
                        break
                spots.append((p, q.at(s, q.mid / 2 + q.r["lanes"] * q.r["wide"] / 2)))
            else:
                side = leg.mid / 2 + r["lanes"] * r["wide"]
                p = self.stand(add(hub, left, side + 0.6), go, 60.0)
                spots.append((p, add(p, left, -(r["lanes"] * r["wide"] / 2 + 0.6)) if p else None))
            if v["signal_near"]:
                s, out = leg.stop, leg.half + leg.extra
                if leg.island[-1]:                   # 島があれば、島の上に立てる
                    s, out = min(s, leg.tip[-1] - 2.5), leg.half
                for s in (s, leg.stop + 3.0, leg.stop + 8.0):
                    n = unit(leg.at(s), leg.at(s, -1.0))
                    p = self.stand(leg.at(s, -(out + 0.5)), n, 12.0)
                    if p:
                        break
                spots.append((p, leg.at(s, -(leg.mid / 2 + r["lanes"] * r["wide"] / 2))))
            for p, goal in spots:
                if p is None:
                    continue
                far = min(max(gap(p, goal), 1.0), 8.0)
                self.poles.append({"at": p, "head": add(p, unit(p, goal), far), "face": leg.d, "arrow": arrow_on})
            if leg.cross and v["signal_walk"]:
                for side in (1, -1):
                    edge = leg.half + (leg.extra if side < 0 and not leg.island[-1] else 0.0)
                    for s in (leg.cross[1] + 0.5, leg.cross[0] - 0.5):
                        n = unit(leg.at(s), leg.at(s, float(side)))
                        p = self.stand(leg.at(s, side * (edge + 0.4)), n, 3.0 if s > leg.cross[1] else 8.0)
                        if p:
                            self.walkers.append({"at": p, "face": (-n[0], -n[1])})
                            break

    # -------- まとめ
    def amounts(self):
        return {"pave": abs(area(self.pave)), "site": abs(area(self.site)), "walk": sum(abs(area(k)) for k in self.walks) + sum(abs(area(a + b[::-1])) for a, b in self.ramps),
                "kerb": sum(span(k) for k in self.kerbs) + sum(span(k) for i in self.islands for k in i["kerbs"]), "island": sum(abs(area(i["ring"])) for i in self.islands), "white": sum(abs(area(k)) for k in self.white)}


def arrow(kinds):
    """長さ 5 m の矢印。x が進む向き、y が左。重なってよい多角形の一覧"""
    out, w = [], LINE / 2
    if "S" in kinds or not kinds:
        out.append([(0, -w), (3.0, -w), (3.0, -0.35), (5.0, 0), (3.0, 0.35), (3.0, w), (0, w)])
    for kind, side in (("L", 1), ("R", -1)):
        if kind in kinds:
            if "S" not in kinds:
                out.append([(0, -w), (2.6, -w), (2.6, w), (0, w)])
            out.append([(1.9, 0), (2.9, 0.62 * side), (3.3, 0.62 * side), (2.3, 0)][::side])
            out.append([(2.3, 0.60 * side), (3.9, 0.60 * side), (3.1, 1.25 * side)][::-side])
    return out


def lean(legs, far=60.0):
    """腕の線の高さに、いちばん合う平面: (x の傾き, y の傾き, 平面からの最大のずれ)"""
    hub = legs[0].line[0]
    rows = []
    for leg in legs:
        run = 0.0
        for a, b in zip(leg.line, leg.line[1:]):
            size, m = gap(a, b), max(1, int(gap(a, b) / 5.0))
            for i in range(1, m + 1):
                if run + size * i / m <= max(far, leg.end):
                    rows.append([a[k] + (b[k] - a[k]) * i / m - hub[k] for k in range(3)])
            run += size
    sxx, sxy, syy = (sum(r[i] * r[j] for r in rows) for i, j in ((0, 0), (0, 1), (1, 1)))
    sxz, syz = (sum(r[i] * r[2] for r in rows) for i in (0, 1))
    det = sxx * syy - sxy * sxy
    if not rows or abs(det) < 1e-9:
        return 0.0, 0.0, 0.0
    gx, gy = (sxz * syy - syz * sxy) / det, (syz * sxx - sxz * sxy) / det
    return gx, gy, max(abs(r[2] - gx * r[0] - gy * r[1]) for r in rows)


def sample(kind, angle, far):
    """線を選ばないときの、見本の腕。kind: 十字路・T字路・Y字路"""
    a = math.radians(angle)
    dirs = {"cross": (0.0, a, math.pi, math.pi + a), "tee": (0.0, math.pi, math.pi + a), "wye": (math.radians(30), math.radians(150), math.radians(270))}[kind]
    return [[(0.0, 0.0, 0.0), (far * math.cos(d), far * math.sin(d), 0.0)] for d in dirs]

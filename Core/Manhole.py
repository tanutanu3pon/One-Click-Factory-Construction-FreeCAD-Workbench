# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Manhole.py
"""人孔（マンホール）の、部材の積み方・管の取り合い・数量（FreeCAD には依存しない）

長さは mm、質量は kg。z = 0 が地面。x の正の向きが下流。角度は、下流から左回りに測る。
"""
import math

ROUND, OVAL, BOX = range(3)
PRECAST, CAST = range(2)
WALLS = (300, 600, 900, 1200, 1500, 1800)
LONG = (600, 900, 1200, 1500, 1800, 2100, 2400)
TON = 2.5               # 鉄筋コンクリート t/m3
FRAME = 110.0           # ふたの受枠の高さ
OPEN = 600.0            # ふたの下の、出入口の内径
NECK = 410.0            # 出入口の部分の外側の半径
GAP_MIN = 100.0         # 管の穴どうしの間（内側の面）
CHAMBER = 1800.0        # 3号より大きい人孔の、下の部屋の高さ


class HoleError(ValueError):
    """reason = 理由の名前（言葉は画面の側で決める）"""
    def __init__(self, reason, value=None):
        super().__init__(reason)
        self.reason, self.value = reason, value


class Kind:
    def __init__(self, ja, en, shape, wide, deep, wall, thick, base, walls, bodies, cones, slab, midway, joint, limit, mass, base_mass):
        self.ja, self.en, self.shape, self.wide, self.deep = ja, en, shape, wide, deep          # wide = 足掛金物の向きの内のり、deep = それと直角の内のり
        self.wall, self.thick = wall, thick                 # 壁の厚さ（Ⅰ種、Ⅱ種。Ⅱ種がなければ None）
        self.base = base                                    # 底版: (外径、高さ)
        self.walls, self.bodies = walls, bodies             # 直壁と管取付壁の高さ
        self.cones = cones                                  # 斜壁: (高さ、上の内径、質量)
        self.slab = slab                                    # 平らな床版: (高さ、上の内径、質量)
        self.midway, self.joint, self.limit = midway, joint, limit      # つなげる管の内径（中間点、会合点）、深さの限度 m
        self.mass, self.base_mass = mass, base_mass         # 壁 1 m あたりの質量、底版の質量


KINDS = (
    Kind("ミニ人孔（内径600）", "Mini, 600 dia.", ROUND, 600, 600, 75, None, (800, 130), (300, 600, 900), (600, 900), ((300, 600, 144),), ((150, 600, 80),), 300, 300, 4.0, 388, 164),
    Kind("0号人孔（内径750）", "No. 0, 750 dia.", ROUND, 750, 750, 75, None, (950, 130), WALLS, WALLS[1:], ((300, 600, 169), (450, 600, 263), (600, 600, 370)), ((150, 600, 120),), 450, 350, 5.0, 476, 231),
    Kind("1号人孔（内径900）", "No. 1, 900 dia.", ROUND, 900, 900, 75, 100, (1100, 130), WALLS, WALLS[1:], ((300, 600, 220), (450, 600, 310), (600, 600, 419)), ((150, 600, 218),), 500, 400, 5.0, 560, 310),
    Kind("2号人孔（内径1200）", "No. 2, 1200 dia.", ROUND, 1200, 1200, 100, 125, (1450, 150), LONG, LONG[1:], ((300, 600, 462), (450, 600, 547), (600, 600, 782)), ((200, 600, 622),), 800, 500, 5.0, 1000, 619),
    Kind("3号人孔（内径1500）", "No. 3, 1500 dia.", ROUND, 1500, 1500, 125, 150, (1800, 150), LONG, LONG[2:], ((300, 900, 735), (450, 900, 952), (600, 900, 1180)), ((200, 600, 1060),), 1100, 700, 5.0, 1563, 955),
    Kind("4号人孔（内径1800）", "No. 4, 1800 dia.", ROUND, 1800, 1800, 160, 160, (2120, 262), LONG, LONG[3:], (), ((300, 900, 2200), (300, 600, 2460)), 1200, 800, 5.0, 2410, 2200),
    Kind("5号人孔（内径2200）", "No. 5, 2200 dia.", ROUND, 2200, 2200, 190, 190, (2580, 292), LONG, LONG[3:], (), ((300, 900, 3490), (300, 600, 3750)), 1500, 1100, 5.0, 3490, 3630),
    Kind("楕円人孔（内のり600×900）", "Oval, 600×900", OVAL, 900, 600, 75, None, (1050, 130), (300, 600, 900), (600, 900), (), ((150, 600, 135),), 400, 400, 4.0, 475, 197),
)
RINGS = ((150, 89), (100, 59), (50, 29))
NUMBER_ONE = 2          # 上の細い部分に使う 1号

# 管: 呼び径 -> (内径, 外径)
PIPES = (
    ("塩ビ管（VU）", "PVC (VU)", {100: (107.8, 114), 150: (154.8, 165), 200: (203, 216), 250: (251.4, 267), 300: (299.6, 318), 350: (349, 370), 400: (396.4, 420), 450: (443.6, 470), 500: (490.8, 520), 600: (594.4, 630)}),
    ("ヒューム管（外圧管）", "Reinforced concrete", {d: (d, d + 2 * w) for d, w in {150: 26, 200: 27, 250: 28, 300: 30, 350: 32, 400: 35, 450: 38, 500: 42, 600: 50, 700: 58, 800: 66, 900: 75, 1000: 82, 1100: 88,
                                                                                     1200: 95, 1350: 103, 1500: 112}.items()}),
)


class Pipe:
    """name = 番号（0 = 下流）、angle = 下流からの角度、rise = 下流の管底からの高さ、drop = 副管の (内径, 外径, 呼び径) か None"""
    def __init__(self, number, kind, size, angle, rise, drop=None):
        self.number, self.kind, self.size, self.angle, self.rise = number, kind, size, angle % 360, rise
        self.inner, self.outer = PIPES[kind][2][size]
        self.drop = drop

    @property
    def wall(self):
        return (self.outer - self.inner) / 2


class Hole:
    """壁にあける穴。z = 中心の高さ"""
    def __init__(self, pipe, angle, z, inner, outer, gap):
        self.pipe, self.angle, self.z, self.inner, self.outer, self.radius = pipe, angle, z, inner, outer, outer / 2 + gap


class Block:
    """積む部材1つ。z = 下の高さ。wide・deep = 下の内のり、top = 上の内径、shift = 中心のずれ、top_shift = 上の中心のずれ（足掛金物の側へ）"""
    def __init__(self, role, z, tall, wide, deep, wall, shape, mass, shift=0.0, top=None, top_shift=0.0, text=("", "")):
        self.role, self.z, self.tall, self.wide, self.deep, self.wall, self.shape, self.mass = role, z, tall, wide, deep, wall, shape, mass
        self.shift, self.top, self.top_shift, self.text = shift, top, top_shift, text


def drop_size(size):
    """本管の呼び径から決める、副管の呼び径（めやす）"""
    return 100 if size <= 150 else 150 if size <= 200 else 200 if size <= 400 else 250


def ray(shape, wide, deep, angle, turn):
    """中心から angle の向きへ、内側の面までの距離。turn = wide の向き（足掛金物の向き）"""
    c, s = abs(math.cos(math.radians(angle - turn))), abs(math.sin(math.radians(angle - turn)))
    if shape == ROUND:
        return wide / 2
    if shape == BOX:
        return min(wide / 2 / c if c > 1e-9 else math.inf, deep / 2 / s if s > 1e-9 else math.inf)
    r, half = deep / 2, (wide - deep) / 2                   # 長円 = 半円2つと直線
    if s > 1e-9 and r / s * c <= half:
        return r / s
    return half * c + math.sqrt(max(0.0, r * r - (half * s) ** 2))


def under_of(v):
    """下流の管底から、底版の上まで"""
    if v["under"] > 0:
        return v["under"]
    out = v["pipes"][0]
    return max(100.0, math.ceil((out.wall + v["gap"] + 30) / 10) * 10.0)


def holes_of(v):
    """壁の穴の一覧"""
    low, out = -v["depth"], []
    for p in v["pipes"]:
        z = low + p.rise
        out.append(Hole(p, p.angle, z + p.inner / 2, p.inner, p.outer, v["gap"]))
        if p.drop:
            out.append(Hole(p, p.angle, low + p.drop[0] / 2, p.drop[0], p.drop[1], v["gap"]))
    return out


# ---------------------------------------------------------------- 部材の組み合わせ
def _stacks(tall, sizes, memo):
    """高さの合計が tall になる組み合わせ（いちばん少ない数と、その次まで）"""
    if tall in memo:
        return memo[tall]
    found = []

    def _walk(rest, top, picked):
        if rest == 0:
            found.append(tuple(picked))
            return
        if len(picked) >= limit:
            return
        for s in sizes[::-1]:
            if s <= top and s <= rest:
                _walk(rest - s, s, picked + [s])

    limit = 0
    while not found and limit <= math.ceil(tall / sizes[-1]) + 3:
        _walk(tall, tall, [])
        limit += 1
    if found and tall:                                      # もう1つ多い組み合わせも候補にする
        found.clear()
        _walk(tall, tall, [])
    memo[tall] = sorted(set(found), key=len)[:12]
    return memo[tall]


def _orders(stack):
    out = [stack, stack[::-1]]
    if 2 < len(stack) <= 4:
        import itertools
        out += list(itertools.permutations(stack))
    return list(dict.fromkeys(out))


def _clear(holes, joints, first, margin):
    """穴が、部材の継ぎ目や、直壁の上の端にかからないか。joints = 継ぎ目の高さの並び（下から）"""
    for h in holes:
        low, high = h.z - h.radius, h.z + h.radius
        if low < first + 5:
            return False
        inside = [(a, b) for a, b in zip(joints, joints[1:]) if a - 1e-6 <= h.z <= b]
        if not inside:
            return False
        a, b = inside[0]
        if high > b - margin or a > first + 1 and low < a + margin:
            return False
    return True


def _rings(tall):
    out = []
    for size, mass in RINGS:
        while tall >= size:
            out.append((size, mass))
            tall -= size
    return out


def solve(v):
    """組立人孔の部材を、地面から管底までの深さに合わせて選ぶ: ([Block, ...]（下から）, 調整モルタルの厚さ, 穴と継ぎ目のすき間の余裕)"""
    kind, one = KINDS[v["kind"]], KINDS[NUMBER_ONE]
    strong = v["strong"] and kind.thick is not None
    bottom = -v["depth"] - under_of(v)                      # 底版の上
    whole = -bottom - FRAME
    total = math.floor((whole - 20) / 50 + 1e-6) * 50       # モルタルは 20～70 mm
    mortar = whole - total
    if total < 150:
        raise HoleError("shallow")
    holes = holes_of(v)
    lids = ([] if v["roof"] == 2 else [(h, o, m, False) for h, o, m in kind.cones]) + ([] if v["roof"] == 1 and kind.cones else [(h, o, m, True) for h, o, m in kind.slab])
    memo, small, picks = {}, {}, []
    top_hole = max(h.z + h.radius for h in holes) - bottom
    room = min(CHAMBER, v["depth"])
    for ring in range(0, 351, 50):
        for tall, opening, mass, flat in lids:
            uppers = [(0, None)]
            if opening > OPEN:
                uppers = [(u + c[0], (u, c)) for c in one.cones for u in range(0, 9001, 300) if _stacks(u, one.walls, small) or u == 0]
            for high, upper in uppers:
                rest = total - ring - tall - high
                if rest < kind.bodies[0]:
                    continue
                for body in kind.bodies:
                    more = rest - body
                    if more < 0 or more and not _stacks(more, kind.walls, memo) or rest < top_hole:
                        continue
                    pieces = 2 + (len(_stacks(more, kind.walls, memo)[0]) if more else 0) + len(_rings(ring)) * 0.4 + (1 + (len(_stacks(upper[0], one.walls, small)[0]) if upper[0] else 0) if upper else 0)
                    cost = pieces + (0.8 if ring == 0 else max(0, ring - 200) / 100) + (1.6 if flat and kind.cones else 0) + body * 2e-4
                    if kind.wide >= 1500:                   # 大きい部屋は、低すぎても、むだに高くてもよくない
                        cost += max(0.0, room - rest) / 150 + max(0.0, rest - max(room + 300, top_hole + 100)) / 300
                    picks.append((cost, ring, tall, opening, mass, flat, upper, body, more))
    if not picks:
        raise HoleError("shallow" if total < 1500 else "fit")
    picks.sort(key=lambda p: (p[0], p[1], p[2], p[7]))
    chosen = None
    for margin in (100.0, 50.0, 0.0):
        for pick in picks:
            body, more = pick[7], pick[8]
            for stack in (_stacks(more, kind.walls, memo) if more else [()]):
                for order in _orders(stack):
                    joints = [bottom, bottom + body]
                    for s in order:
                        joints.append(joints[-1] + s)
                    if _clear(holes, joints, bottom, margin):
                        chosen = (pick, order, margin)
                        break
                if chosen:
                    break
            if chosen:
                break
        if chosen:
            break
    if not chosen:
        raise HoleError("holes")
    (_cost, ring, tall, opening, mass, flat, upper, body, _more), order, margin = chosen
    wall = kind.thick if strong else kind.wall
    rate = kind.mass
    if strong:                                              # Ⅱ種は壁が厚い分だけ重くする
        rate = math.pi * (kind.wide + wall) * wall * TON / 1000
    wide, thick = kind.base
    if kind.shape == ROUND:
        wide = max(wide, kind.wide + 2 * wall + 50)
    base_mass = kind.base_mass * (wide / kind.base[0]) ** 2
    out = [Block("base", bottom - thick, thick, wide, wide - (kind.wide - kind.deep), 0.0, kind.shape, base_mass, text=("底版", "Base slab")),
           Block("body", bottom, body, kind.wide, kind.deep, wall, kind.shape, rate * body / 1000, text=("管取付壁（く体）", "Pipe entry wall"))]
    z = bottom + body
    for s in order:
        out.append(Block("wall", z, s, kind.wide, kind.deep, wall, kind.shape, rate * s / 1000, text=("直壁", "Straight wall")))
        z += s
    shift = (kind.wide - opening) / 2
    out.append(Block("slab" if flat else "cone", z, tall, kind.wide, kind.deep, wall, kind.shape, mass, 0.0, opening, shift, ("床版（平らなふた）", "Flat top slab") if flat else ("斜壁", "Cone")))
    z += tall
    if upper:
        thin = one.thick if strong else one.wall
        per = math.pi * (one.wide + thin) * thin * TON / 1000 if strong else one.mass
        for s in (_stacks(upper[0], one.walls, small)[0] if upper[0] else ()):
            out.append(Block("wall", z, s, one.wide, one.deep, thin, ROUND, per * s / 1000, shift, text=("直壁（1号）", "Straight wall (No. 1)")))
            z += s
        c = upper[1]
        out.append(Block("cone", z, c[0], one.wide, one.deep, thin, ROUND, c[2], shift, OPEN, shift + (one.wide - OPEN) / 2, ("斜壁（1号）", "Cone (No. 1)")))
        z += c[0]
        shift += (one.wide - OPEN) / 2
    for size, weight in _rings(ring):
        out.append(Block("ring", z, size, OPEN, OPEN, NECK - OPEN / 2, ROUND, weight, shift, text=("調整リング", "Adjusting ring")))
        z += size
    return out, mortar, margin


def cast(v):
    """現場打ちの人孔: solve と同じ形で返す"""
    bottom = -v["depth"] - under_of(v)
    shape, wide, deep, wall, slab = v["form"], v["wide"], v["deep"] if v["form"] == BOX else v["wide"], v["wall"], v["slab"]
    if min(wide, deep) < OPEN:
        raise HoleError("narrow")
    ring = 100.0
    mortar = 30.0
    tall = -bottom - FRAME - mortar - ring - slab
    if tall < 300:
        raise HoleError("shallow")
    holes = holes_of(v)
    for h in holes:
        if h.z + h.radius > bottom + tall - 50 or h.z - h.radius < bottom + 5:
            raise HoleError("holes")

    def _solid(a, b, h):
        return (a * b if shape == BOX else math.pi * a * a / 4) * h / 1e9

    outer = (wide + 2 * wall, deep + 2 * wall)
    hole = math.pi * OPEN ** 2 / 4 * slab / 1e9
    shift = (wide - OPEN) / 2
    out = [Block("base", bottom - v["floor"], v["floor"], *outer, 0.0, shape, _solid(*outer, v["floor"]) * TON * 1000, text=("底版（現場打ち）", "Base (cast in place)")),
           Block("body", bottom, tall, wide, deep, wall, shape, (_solid(*outer, tall) - _solid(wide, deep, tall)) * TON * 1000, text=("側壁（現場打ち）", "Walls (cast in place)")),
           Block("slab", bottom + tall, slab, wide, deep, wall, shape, (_solid(*outer, slab) - hole) * TON * 1000, 0.0, OPEN, shift, ("頂版（現場打ち）", "Top slab (cast in place)")),
           Block("ring", bottom + tall + slab, ring, OPEN, OPEN, NECK - OPEN / 2, ROUND, 59, shift, text=("調整リング", "Adjusting ring"))]
    return out, mortar, 100.0


def assemble(v):
    return cast(v) if v["cast"] else solve(v)


# ---------------------------------------------------------------- 調べる
def room_of(v):
    """下の部屋の (形, 足掛金物の向きの内のり, それと直角の内のり)"""
    if v["cast"]:
        return v["form"], v["wide"], v["deep"] if v["form"] == BOX else v["wide"]
    kind = KINDS[v["kind"]]
    return kind.shape, kind.wide, kind.deep


def spacing(v):
    """高さが重なる穴どうしの、内側の面での間: [(間, 番号, 番号), ...]"""
    shape, wide, deep = room_of(v)
    holes, out = holes_of(v), []
    for i, a in enumerate(holes):
        for b in holes[i + 1:]:
            if a.pipe is b.pipe:
                continue
            up = abs(a.z - b.z)
            turn = abs((a.angle - b.angle + 180) % 360 - 180)
            ra, rb = (ray(shape, wide, deep, h.angle, v["ladder"]) for h in (a, b))
            if shape == ROUND:                              # 面に沿った長さ
                side = math.radians(turn) * wide / 2
                half = sum(math.asin(min(1.0, h.radius / (wide / 2))) * wide / 2 for h in (a, b))
            else:
                side = math.sqrt(ra * ra + rb * rb - 2 * ra * rb * math.cos(math.radians(turn)))
                half = a.radius + b.radius
            if up >= a.radius + b.radius:
                gap = up - a.radius - b.radius
                gap = max(gap, side - half)
            else:
                gap = side - half if up < 1 else max(side - half, math.hypot(side, up) - half)
            out.append((gap, a.pipe.number, b.pipe.number))
    return out


def bench_of(v):
    """インバートの、まん中の高さ（z）"""
    return -v["depth"] + v["pipes"][0].inner * v["bench"]


def rungs(blocks, v):
    """足掛金物の高さ z の並び（上から）と、管の穴に当たって付けられない数"""
    if not v["steps"]:
        return [], 0
    top = next(b.z for b in blocks if b.role == "ring") if any(b.role == "ring" for b in blocks) else blocks[-1].z + blocks[-1].tall
    shape, wide, deep = room_of(v)
    low = bench_of(v) + 0.1 * wide / 2 + 60
    out, lost, z = [], 0, top - 150.0
    while z > low:
        hit = False
        for h in holes_of(v):
            turn = abs((h.angle - v["ladder"] + 180) % 360 - 180)
            if abs(h.z - z) < h.radius + 20 and turn < 90 and math.sin(math.radians(turn)) * ray(shape, wide, deep, h.angle, v["ladder"]) < h.radius + 170:
                hit = True
        if hit:
            lost += 1
        else:
            out.append(z)
        z -= 300.0
    return out, lost


def quantities(blocks, mortar, v):
    """数量"""
    shape, wide, deep = room_of(v)
    plan = {ROUND: math.pi * wide * wide / 4, BOX: wide * deep, OVAL: math.pi * deep * deep / 4 + (wide - deep) * deep}[shape]
    reach = math.sqrt(plan / math.pi)
    bottom = -v["depth"] - under_of(v)
    tall = bench_of(v) - bottom
    channel = 0.0
    level = -v["depth"]
    ends = [(p.drop[0] if p.drop else p.inner) for p in v["pipes"][1:]]
    for i, d in enumerate(ends or [v["pipes"][0].inner]):   # 流れる溝の分を引く（曲がりは、まっすぐとみなす）
        r, up = d / 2, max(0.0, bench_of(v) - level)
        part = math.pi * r * r / 2 + max(0.0, up - r) * d if up >= r else r * r * math.acos(1 - up / r) - (r - up) * math.sqrt(max(0.0, 2 * r * up - up * up))
        channel += (part + 0.05 * reach * d) * reach * (2 if i == 0 else 1)
    base = blocks[0]
    spread = v["spread"]
    foot = {ROUND: math.pi * (base.wide + 2 * spread) ** 2 / 4, BOX: (base.wide + 2 * spread) * (base.deep + 2 * spread),
            OVAL: math.pi * (base.deep + 2 * spread) ** 2 / 4 + (base.wide - base.deep) * (base.deep + 2 * spread)}[shape]
    out = {"bench": max(0.0, plan * (tall + 0.1 * reach * 2 / 3) - channel) / 1e9, "coat": plan * 1.2 / 1e6, "gravel": foot * v["gravel"] / 1e9, "bed": foot / 1e6, "lean": foot * v["lean"] / 1e9,
           "mortar": math.pi * (NECK ** 2 - (OPEN / 2) ** 2) * mortar / 1e9, "rungs": len(rungs(blocks, v)[0]), "seals": max(0, len(blocks) - 1), "holes": {}}
    out["mass"] = sum(b.mass for b in blocks) / 1000
    out["heavy"] = max(b.mass for b in blocks) / 1000
    for h in holes_of(v):
        key = round(h.radius * 2)
        out["holes"][key] = out["holes"].get(key, 0) + 1
    out["drops"] = sum(p.rise for p in v["pipes"] if p.drop) / 1000
    out["guard"] = sum((math.pi * ((p.drop[1] / 2 + 100) ** 2 - (p.drop[1] / 2) ** 2) * (p.rise + 100)) for p in v["pipes"] if p.drop) / 1e9 if v["guard"] else 0.0
    if v["cast"]:
        cast_ = [b for b in blocks if b.role != "ring"]
        out["concrete"] = sum(b.mass for b in cast_) / TON / 1000
        body, slab = blocks[1], blocks[2]
        round_ = shape != BOX
        inner = math.pi * wide if round_ else 2 * (wide + deep)
        outer = math.pi * (wide + 2 * body.wall) if round_ else 2 * (wide + deep + 4 * body.wall)
        out["form"] = ((inner * body.tall) + outer * (body.tall + slab.tall + base.tall) + plan - math.pi * OPEN ** 2 / 4 + math.pi * OPEN * slab.tall) / 1e6
    return out

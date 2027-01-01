# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/CinderBlock.py
"""コンクリートブロック積み（塀と土留め）の、割付・鉄筋・数量・決まりの確認・安定計算（FreeCAD には依存しない）

長さは mm、力は kN。壁の断面は (d, z) で表す: d = 壁の中心からの距離（うしろの側・土の側が正）、z = 前の地面からの高さ。
s = 線に沿った長さ。1段は 200 mm、1個の長さは 400 mm（どちらも目地 10 mm を含む）。
"""
import math

import Core.LWall as LWall
from Core.LWall import WallError

LONG, RISE, JOINT = 400.0, 200.0, 10.0
FENCE, RETAIN = 0, 1
STACK, HALF = 0, 1
CENTER, FRONT, BACK = 0, 1, 2
# (日本語, 英語, 厚さ, 型枠状か, 1個の質量のめやす kg)
KINDS = (
    ("空洞ブロック 厚さ100", "Hollow block, 100 thick", 100.0, False, 10.0), ("空洞ブロック 厚さ120", "Hollow block, 120 thick", 120.0, False, 12.0),
    ("空洞ブロック 厚さ150", "Hollow block, 150 thick", 150.0, False, 15.5), ("空洞ブロック 厚さ190", "Hollow block, 190 thick", 190.0, False, 19.5),
    ("型枠状ブロック 厚さ150", "Form block, 150 thick", 150.0, True, 11.0), ("型枠状ブロック 厚さ180", "Form block, 180 thick", 180.0, True, 13.0),
    ("型枠状ブロック 厚さ200", "Form block, 200 thick", 200.0, True, 14.5), ("型枠状ブロック 厚さ250", "Form block, 250 thick", 250.0, True, 17.0),
)
FEET = (("I形（まっすぐな基礎）", "Strip (I-shaped)"), ("逆T形（底が両側へ広い）", "Inverted T"), ("L形（底がうしろへ広い）", "L-shaped, toward the back"))
BASES = (("L形（底版が土の側）", "L-shaped (base under the soil)"), ("逆L形（底版が前の側）", "Reverse L (base in front)"), ("逆T形（底版が両側）", "Inverted T (base on both sides)"))
BARS = {10: (71.33, 0.560), 13: (126.7, 0.995), 16: (198.6, 1.56), 19: (286.5, 2.25), 22: (387.1, 3.04)}     # 呼び径: (断面積 mm2, 質量 kg/m)
CONCRETE = 24.5                     # 鉄筋コンクリートの重さ kN/m3
FILLED = {True: 23.0, False: 21.0}  # 中を全部詰めたブロックの壁の重さ kN/m3（型枠状, 空洞）
COVER = 70.0                        # 基礎・底版の、鉄筋の中心までの厚さ
HOLLOW_SOIL = 400.0                 # 空洞ブロックで土を受けられる高さ
SPREAD = 100.0                      # 砕石などを基礎より広げる長さ
YOUNG = 15.0                        # 鉄筋とコンクリートのヤング係数の比
MAX_BLOCKS = 6000


def thick(v):
    return KINDS[v["kind"]][2]


def form(v):
    return KINDS[v["kind"]][3]


def start(v):
    """ブロックのいちばん下の高さ（前の地面から）"""
    return v["up"] if v["mode"] == FENCE else v["slab"] - v["embed"]


def top(v):
    """壁の天端の高さ（前の地面から）"""
    return start(v) + v["rows"] * RISE + v["cap"]


def reach_of(v):
    """底版の、壁の面から前へ出る長さと、うしろへ出る長さ"""
    if v["base"] == 0:
        return 0.0, v["heel"]
    return v["toe"], v["heel"] if v["base"] == 2 else 0.0


def footing(v):
    """基礎の断面: [(d0, d1, z0, z1), ...]。下から順に並べる"""
    if v["mode"] == RETAIN:
        toe, heel = reach_of(v)
        return [(-thick(v) / 2 - toe, thick(v) / 2 + heel, -v["embed"], v["slab"] - v["embed"])]
    half, low = v["stem"] / 2, v["up"] - v["deep"]
    if v["foot"] == 0:
        return [(-half, half, low, v["up"])]
    a, b = (-v["wide"] / 2, v["wide"] / 2) if v["foot"] == 1 else (-half, v["wide"] - half)
    return [(a, b, low, low + v["thin"]), (-half, half, low + v["thin"], v["up"])]


def beds(v):
    """基礎の下の層: [(名前, d0, d1, z0, z1), ...]"""
    a, b, low, _high = footing(v)[0]
    out = []
    for key in ("lean", "gravel"):
        if v[key] > 0:
            out.append((key, a - SPREAD, b + SPREAD, low - v[key], low))
            low -= v[key]
    return out


# ---------------------------------------------------------------- 線
class Run:
    """角から角までの1区間。points は壁の中心の線"""
    def __init__(self, points, first, last, corner_a, corner_b, side):
        self.points, self.side = points, side
        self.corner_a, self.corner_b = corner_a, corner_b
        self.away = [0.0]
        for a, b in zip(points, points[1:]):
            self.away.append(self.away[-1] + math.dist(a[:2], b[:2]))
        self.long = self.away[-1]
        self.first, self.last = first, last                 # 両端の、うしろへの向き（角では長さが 1 より大きい）
        self.straight = len(points) == 2

    def _find(self, s):
        i = 0
        while i < len(self.points) - 2 and self.away[i + 1] < s:
            i += 1
        return i, (s - self.away[i]) / (self.away[i + 1] - self.away[i])

    def ahead(self, s):
        """進む向き"""
        i, _t = self._find(s)
        a, b = self.points[i], self.points[i + 1]
        size = math.dist(a[:2], b[:2])
        return (b[0] - a[0]) / size, (b[1] - a[1]) / size

    def way(self, s):
        """うしろへの向き"""
        if s <= 1e-6:
            return self.first
        if s >= self.long - 1e-6:
            return self.last
        x, y = self.ahead(s)
        return -y * self.side, x * self.side

    def height(self, s):
        i, t = self._find(s)
        return self.points[i][2] + (self.points[i + 1][2] - self.points[i][2]) * t

    def put(self, s, d=0.0, along=0.0):
        """s の所から、うしろへ d、進む向きへ along だけ動いた点 (x, y)"""
        i, t = self._find(s)
        a, b = self.points[i], self.points[i + 1]
        x, y = self.way(s)
        out = a[0] + (b[0] - a[0]) * t + x * d, a[1] + (b[1] - a[1]) * t + y * d
        if along:
            p, q = self.ahead(s)
            out = out[0] + p * along, out[1] + q * along
        return out

    def cut(self, a, b):
        """a から b までを、曲線では細かく分けた s の並び"""
        n = 1 if self.straight else max(1, math.ceil((b - a) / LONG - 1e-6))
        return [a + (b - a) * i / n for i in range(n + 1)]


def _mitre(a, b):
    k = 1 + a[0] * b[0] + a[1] * b[1]
    if k < 0.3:
        raise WallError("sharp")
    return (a[0] + b[0]) / k, (a[1] + b[1]) / k


def runs_of(points, closed, v):
    """選んだ線を、壁の中心の線に直して、角ごとに分ける"""
    side = 1 if v["left"] else -1
    parts = LWall._runs(points, closed)
    shift = {CENTER: 0.0, FRONT: 1.0, BACK: -1.0}[v["face"]] * thick(v) / 2

    def _normal(p, q):
        size = math.dist(p[:2], q[:2])
        return -side * (q[1] - p[1]) / size, side * (q[0] - p[0]) / size

    ends = [(_normal(*part[:2]), _normal(*part[-2:])) for part in parts]
    out = []
    for i, part in enumerate(parts):
        joined_a, joined_b = i > 0 or closed, i < len(parts) - 1 or closed
        first = _mitre(ends[i - 1][1], ends[i][0]) if joined_a else ends[i][0]
        last = _mitre(ends[i][1], ends[(i + 1) % len(parts)][0]) if joined_b else ends[i][1]
        ways = [first] + [_mitre(_normal(p, q), _normal(q, r)) for p, q, r in zip(part, part[1:], part[2:])] + [last]
        moved = [(p[0] + w[0] * shift, p[1] + w[1] * shift, p[2]) for p, w in zip(part, ways)]
        for (p, q), (a, b) in zip(zip(part, part[1:]), zip(moved, moved[1:])):
            if (q[0] - p[0]) * (b[0] - a[0]) + (q[1] - p[1]) * (b[1] - a[1]) <= 0 or math.dist(a[:2], b[:2]) < 1:
                raise WallError("sharp")
        smooth = closed and len(parts) == 1                 # なめらかな輪は、始まりも角とみなさない
        out.append(Run(moved, first, last, joined_a and not smooth, joined_b and not smooth, side))
        out[-1].loop = smooth
    if sum(r.long for r in out) < 100:
        raise WallError("line")
    return out


def marks(a, b, first=LONG):
    """a から b までを 400 mm ごとに区切る。はんぱが 200 mm より短いときは、最後の2つを同じ長さにする"""
    out, x = [a], a + first
    while x < b - 1e-6:
        out.append(x)
        x += LONG
    out.append(b)
    if len(out) > 2 and out[-1] - out[-2] < RISE - 1e-6:
        out[-2] = (out[-3] + out[-1]) / 2
    return out


class Panel:
    """段の高さがそろった1枚。base = 前の地面の高さとみなす高さ"""
    def __init__(self, run, a, b, base):
        self.run, self.a, self.b, self.base = run, a, b, base

    @property
    def open_a(self):
        return self.a <= 1e-6 and not self.run.corner_a and not self.run.loop

    @property
    def open_b(self):
        return self.b >= self.run.long - 1e-6 and not self.run.corner_b and not self.run.loop


def panels_of(runs, v):
    """線の高さが変わる所は、1段（200 mm）ずつの階段にする。壁は、いつも地面より低い方へ合わせる"""
    zero = runs[0].points[0][2]
    side = max(max(abs(a), abs(b)) for a, b, *_z in footing(v)) + SPREAD
    out = []
    for run in runs:
        cuts = marks(0.0, run.long)
        steps = []
        for a, b in zip(cuts, cuts[1:]):
            low = min(run.height(a), run.height(b), *(p[2] for p, s in zip(run.points, run.away) if a < s < b))
            steps.append(math.floor((low - zero) / RISE + 1e-4))
        for flag, order in ((run.corner_a, range(len(steps))), (run.corner_b, range(len(steps) - 1, -1, -1))):
            if flag:                                        # 角の近くでは、広い基礎どうしが合うように段を変えない
                way = run.first if order[0] == 0 else run.last
                far = side * math.sqrt(max(0.0, way[0] ** 2 + way[1] ** 2 - 1)) + 100
                near = [i for i in order if (cuts[i] if order[0] == 0 else run.long - cuts[i + 1]) < far]
                level = min(steps[i] for i in near)
                for i in near:
                    steps[i] = level
        i = 0
        while i < len(steps):
            j = i
            while j + 1 < len(steps) and steps[j + 1] == steps[i]:
                j += 1
            out.append(Panel(run, cuts[i], cuts[j + 1], zero + steps[i] * RISE))
            i = j + 1
    return out


# ---------------------------------------------------------------- 部品
class Prism:
    """平面の形 outline を z から tall だけ立ち上げた物。holes = 中の穴"""
    def __init__(self, role, outline, z, tall, holes=()):
        self.role, self.outline, self.z, self.tall, self.holes = role, outline, z, tall, holes

    @property
    def volume(self):
        return (abs(_area(self.outline)) - sum(abs(_area(h)) for h in self.holes)) * self.tall


class Bar:
    """鉄筋。points = 折れ線"""
    def __init__(self, role, size, points):
        self.role, self.size, self.points = role, size, points

    @property
    def long(self):
        return sum(math.dist(a, b) for a, b in zip(self.points, self.points[1:]))


def _area(points):
    return LWall.area(points)


def _plate(run, a, b, d0, d1):
    """線に沿った四角（平面）"""
    out = [run.put(a, d0), run.put(b, d0), run.put(b, d1), run.put(a, d1)]
    x, y = run.ahead((a + b) / 2)
    for p, q in ((out[0], out[1]), (out[3], out[2])):
        if (q[0] - p[0]) * x + (q[1] - p[1]) * y < 3:
            raise WallError("sharp")
    return out


class Wall:
    """1本の線の上の壁。blocks・others = Prism、bars = Bar"""
    def __init__(self, points, closed, v):
        self.v = v
        self.runs = runs_of(points, closed, v)
        self.panels = panels_of(self.runs, v)
        self.long = sum(r.long for r in self.runs)
        if self.long / LONG * v["rows"] > MAX_BLOCKS:
            raise WallError("many")
        self.blocks, self.others, self.bars, self.wings = [], [], [], []
        self.taken = []                                     # 控え壁のある場所
        self.full, self.cut, self.grooved = 0, 0, 0         # ブロックの数（そのまま・切る物・横筋の入る物）
        for panel in self.panels:
            self._panel(panel)
        if v["mode"] == FENCE and v["wing"]:
            self._wings()

    # ---- 壁
    def _layers(self, panel, rects):
        """[(名前, d0, d1, z0, z1), ...] を、線に沿って伸ばす"""
        cuts = panel.run.cut(panel.a, panel.b)
        for role, d0, d1, z0, z1 in rects:
            for a, b in zip(cuts, cuts[1:]):
                self.others.append(Prism(role, _plate(panel.run, a, b, d0, d1), panel.base + z0, z1 - z0))

    def _holes(self, run, a, b):
        """ブロックの中の穴（まっすぐで、切っていない物だけ）"""
        t, web = thick(self.v), 30.0
        n = 2 if form(self.v) else 3
        size, half = (b - a - web * (n + 1)) / n, t / 2 - web
        out = []
        for i in range(n):
            p = a + web + i * (size + web)
            out.append([run.put(p, -half), run.put(p + size, -half), run.put(p + size, half), run.put(p, half)])
        return out

    def _courses(self):
        """横筋を入れる段（下から 1, 2, ...）。いちばん上の段には必ず入れる"""
        step = max(1, round(self.v["across_gap"] / RISE))
        rows = self.v["rows"]
        return sorted({r for r in range(step, rows, step)} | {rows})

    def _panel(self, panel):
        v, run = self.v, panel.run
        t, z0 = thick(v), panel.base + start(v)
        grooved = self._courses()
        for r in range(v["rows"]):
            z = z0 + r * RISE
            cuts = marks(panel.a, panel.b, LONG if v["bond"] == STACK or r % 2 == 0 or panel.b - panel.a <= LONG else LONG / 2)
            for a, b in zip(cuts, cuts[1:]):
                p = a + (JOINT / 2 if a > 1e-6 or run.loop else 0.0)
                q = b - (JOINT / 2 if b < run.long - 1e-6 or run.loop else 0.0)
                whole = b - a > LONG - 1 and (p > a or not run.corner_a) and (q < b or not run.corner_b)
                holes = self._holes(run, p, q) if v["holes"] and run.straight and whole else ()
                self.blocks.append(Prism("block", _plate(run, p, q, -t / 2, t / 2), z + JOINT, RISE - JOINT, holes))
                self.full += b - a > LONG - 15
                self.cut += b - a <= LONG - 15
                self.grooved += r + 1 in grooved
                if b < run.long - 1e-6 or run.loop:
                    x = min(b, run.long - 1e-3)
                    self.others.append(Prism("joint", [run.put(x, d, e) for d, e in ((-t / 2 + 3, -5), (-t / 2 + 3, 5), (t / 2 - 3, 5), (t / 2 - 3, -5))], z + JOINT, RISE - JOINT))
        rects = [("joint", -t / 2 + 3, t / 2 - 3, start(v) + r * RISE, start(v) + r * RISE + JOINT) for r in range(v["rows"])]
        if v["cap"] > 0:
            rects.append(("cap", -t / 2 - v["lip"], t / 2 + v["lip"], top(v) - v["cap"], top(v)))
        rects += [("base", *r) for r in footing(v)] + beds(v)
        if v["mode"] == RETAIN and v["drain"] > 0 and v["soil_top"] - 300 > start(v) + 100:
            rects.append(("drain", t / 2, t / 2 + v["drain"], start(v), v["soil_top"] - 300))
        self._layers(panel, rects)
        self._bars(panel, grooved)
        if v["mode"] == RETAIN and v["weep"] > 0:
            self._weep(panel)

    def _weep(self, panel):
        """水抜きの管。前の地面のすぐ上の段から、縦に 1 m ごと"""
        v, run, t = self.v, panel.run, thick(self.v)
        z = start(v) + (math.ceil((max(0.0, -start(v)) + 1) / RISE) + 0.5) * RISE
        n = max(1, round((panel.b - panel.a) / v["weep_gap"]))
        self.pipes = getattr(self, "pipes", [])
        while z < v["soil_top"] - 200:
            for i in range(n):
                s = panel.a + (panel.b - panel.a) * (i + 0.5) / n
                s = panel.a + (round((s - panel.a) / LONG - 0.5) + 0.5) * LONG      # ブロックのまん中
                s = min(max(s, panel.a + 60), panel.b - 60)
                self.pipes.append(tuple((*run.put(s, d), panel.base + z) for d in (-t / 2 - 20, t / 2 + 20)))
            z += 1000.0

    # ---- 鉄筋
    def _spots(self, panel, gap):
        """縦筋の位置。両端と角には必ず入れる"""
        a, b = panel.a, panel.b
        first = a if a <= 1e-6 and panel.run.corner_a else a + 80
        last = None if b >= panel.run.long - 1e-6 and panel.run.corner_b or panel.run.loop else b - 80
        out = [first]
        x = a + gap
        while x < b - 1e-6:
            if x - out[-1] > 60 and (last is None and x < b - 60 or last is not None and x < last - 60):
                out.append(x)
            x += gap
        if last is not None and last > out[-1] + 60:
            out.append(last)
        return out

    def _bars(self, panel, grooved):
        v, run, base = self.v, panel.run, panel.base
        rects = footing(v)
        low, shelf = rects[0][2] + COVER, start(v)
        size, d = v["bar"], bar_place(v)
        high = shelf + v["rows"] * RISE - 40
        straight = shelf - low
        # 縦筋。基礎の中で折り曲げて、呼び径の 40 倍を定着させる
        room = (thick(v) / 2 + reach_of(v)[0], thick(v) / 2 + reach_of(v)[1]) if v["mode"] == RETAIN else None
        leg = max(15.0 * size, 40.0 * size - straight)
        for s in self._spots(panel, v["bar_gap"]):
            def _at(e, z, f=0.0, s=s):
                return (*run.put(s, e, f), base + z)
            if room:                                        # 土留めは、底版の広い方へ折り曲げる
                sign = -1 if room[0] >= room[1] else 1
                foot = [_at(d + sign * min(leg, max(room) - COVER - sign * d), low + size)]
            else:
                f = leg if s + leg < run.long or s < leg else -leg
                foot = [_at(d, low + size, f)]
            f = 100 if s < run.long / 2 else -100
            self.bars.append(Bar("upright", size, foot + [_at(d, low + size), _at(d, high), _at(d, high, f)]))
        # 横筋
        def _line(e, z, trim=40.0):
            a = panel.a + (trim if panel.open_a else 0.0)
            b = panel.b - (trim if panel.open_b else 0.0)
            return [(*run.put(s, e), base + z) for s in run.cut(a, b)]
        for r in grooved:
            self.bars.append(Bar("across", v["across"], _line(d - (size + v["across"]) / 2, shelf + r * RISE - 60)))
        # 基礎・底版
        thin = 10
        if v["mode"] == FENCE:
            self.bars.append(Bar("base", v["across"], _line(-size, shelf - COVER)))
            a, b, z0, _z1 = rects[0]
            if v["foot"] == 0:
                self.bars.append(Bar("base", v["across"], _line(-size, low + size + 15)))
            else:
                for e in (a + COVER, 0.0, b - COVER):
                    self.bars.append(Bar("base", thin, _line(e, z0 + COVER + 12)))
                for s in self._spots(panel, v["bar_gap"]):
                    self.bars.append(Bar("base", thin, [(*run.put(s, e), base + z0 + COVER) for e in (a + 50, b - 50)]))
            return
        a, b, z0, z1 = rects[0]
        for z in (z0 + COVER, z1 - COVER):
            for s in self._spots(panel, v["slab_gap"]):
                self.bars.append(Bar("base", v["slab_bar"], [(*run.put(s, e), base + z) for e in (a + 60, b - 60)]))
            n = max(1, math.ceil((b - a - 2 * COVER) / 250))
            for i in range(n + 1):
                self.bars.append(Bar("base", thin, _line(a + COVER + (b - a - 2 * COVER) * i / n, z + (12 if z < (z0 + z1) / 2 else -12))))

    # ---- 控え壁（羽）
    def _wings(self):
        """控え壁の位置を決めて作る。角では、直角の壁が控え壁の代わりになる"""
        v, t = self.v, thick(self.v)
        for run in self.runs:
            spots = []
            n = max(1, math.ceil(run.long / v["wing_gap"] - 1e-6))
            while True:                                     # 目地の位置に寄せても、間隔が決まりを超えないようにする
                inside = sorted({round(run.long * i / n / LONG) * LONG for i in range(1, n)} - {0.0})
                inside = [s for s in inside if t < s < run.long - t]
                ends = [0.0] + inside + [run.long]
                if max(b - a for a, b in zip(ends, ends[1:])) <= v["wing_gap"] + 1e-6 or n > run.long / LONG:
                    break
                n += 1
            if run.loop:
                inside = [0.0] + inside
            if v["wing_ends"] and not run.loop and run.long > 2 * t:
                spots += [t / 2] if not run.corner_a else []
                spots += [run.long - t / 2] if not run.corner_b and run.long > LONG else []
            for s in sorted(spots + inside):
                self._wing(run, s)

    def _wing(self, run, s):
        v, t = self.v, thick(self.v)
        base = next(p.base for p in self.panels if p.run is run and p.a - 1e-6 <= s <= p.b + 1e-6)
        sides = (1, -1) if v["wing_side"] == 2 else (1,) if v["wing_side"] == 0 else (-1,)
        rows, size = v["rows"] - v["wing_down"], v["bar"]
        s = min(max(s, 1e-3), run.long - 1e-3)

        def _box(role, e0, e1, wide, z, tall):
            shape = [run.put(s, e, f) for e, f in ((e0, -wide / 2), (e0, wide / 2), (e1, wide / 2), (e1, -wide / 2))]
            return Prism(role, shape, base + z, tall)

        for sign in sides:
            near, far = t / 2, t / 2 + v["wing_long"]
            spots = [run.put(s, sign * (near + (far - near) * i / 8)) for i in range(9)]
            if any(math.dist(p, q) < t * 1.1 for old in self.taken for p in spots for q in old):
                continue                                    # 角の内側で、となりの壁の控え壁とぶつかる
            self.taken.append(spots)
            self.wings.append((run, s, sign, base))
            for r in range(rows):
                z = start(v) + r * RISE
                cuts = marks(near, far, LONG if v["bond"] == STACK or r % 2 == 0 or far - near <= LONG else LONG / 2)
                self.others.append(_box("joint", sign * near, sign * (far - 3), t - 6, z, JOINT))
                for a, b in zip(cuts, cuts[1:]):
                    self.others.append(_box("joint", sign * a, sign * (a + JOINT), t - 6, z + JOINT, RISE - JOINT))
                    self.blocks.append(_box("wing", sign * (a + JOINT), sign * b, t, z + JOINT, RISE - JOINT))
                    self.full += b - a > LONG - 15
                    self.cut += b - a <= LONG - 15
                    self.grooved += r + 1 in self._courses()
            if v["cap"] > 0:
                self.others.append(_box("cap", sign * (near + v["lip"]), sign * (far + v["lip"]), t + 2 * v["lip"], start(v) + rows * RISE, v["cap"]))
            for a, b, z0, z1 in footing(v):
                edge, wide = b if sign > 0 else -a, b - a
                end = far + (wide - t) / 2
                if end > edge + 1:
                    self.others.append(_box("base", sign * edge, sign * end, wide, z0, z1 - z0))
            for key, a, b, z0, z1 in beds(v):
                edge, wide = b if sign > 0 else -a, b - a
                end = far + (wide - t) / 2
                if end > edge + 1:
                    self.others.append(_box(key, sign * edge, sign * end, wide, z0, z1 - z0))
            # 鉄筋。先の端に縦筋を入れ、横筋は壁の中まで伸ばす
            low, high = footing(v)[0][2] + COVER + size, start(v) + rows * RISE - 40
            leg = max(15.0 * size, 40.0 * size - (start(v) - low))
            stands = [e for e in marks(near, far)[1:-1] if far - 80 - e > 100] + [far - 80]
            for e in stands:
                back = e - min(leg, e + thick(v) / 2 - 10)
                self.bars.append(Bar("wing", size, [(*run.put(s, sign * x), base + z) for x, z in ((back, low), (e, low), (e, high), (e - 80, high))]))
            for r in sorted({r for r in self._courses() if r < rows} | {rows}):
                z = base + start(v) + r * RISE - 60
                self.bars.append(Bar("wing", v["across"], [(*run.put(s, sign * x), z) for x in (0.0, far - 40)]))
            for z in (shelf_low(v), start(v) - COVER):
                self.bars.append(Bar("wing", v["across"], [(*run.put(s, sign * x), base + z) for x in (0.0, far - 40)]))


def shelf_low(v):
    return footing(v)[0][2] + COVER + v["bar"] + 15


def bar_place(v):
    """縦筋の位置（壁の中心から）。土留めで「土の側」を選んだときは、うしろの面へ寄せる"""
    return max(0.0, thick(v) / 2 - v["bar_cover"]) if v["mode"] == RETAIN and v["bar_back"] else 0.0


# ---------------------------------------------------------------- 数量
def quantities(walls, v):
    """数量（m, m2, m3, t, kg）"""
    out = {"long": sum(w.long for w in walls) / 1000, "full": sum(w.full for w in walls), "cut": sum(w.cut for w in walls), "grooved": sum(w.grooved for w in walls),
           "wings": sum(len(w.wings) for w in walls), "holes": sum(len(getattr(w, "pipes", ())) for w in walls), "steel": {}, "bars": {}}
    for key in ("joint", "cap", "base", "lean", "gravel", "drain"):
        out[key] = sum(p.volume for w in walls for p in w.others if p.role == key) / 1e9
    out["face"] = out["long"] * v["rows"] * RISE / 1000 + out["wings"] * (v["rows"] - v["wing_down"]) * RISE * v["wing_long"] / 1e6
    out["weight"] = (out["full"] + out["cut"] * 0.6) * KINDS[v["kind"]][4] / 1000
    # 中に詰めるモルタル・コンクリート: 型枠状と、土を受ける空洞ブロックは全部、そのほかは鉄筋の入る穴だけ
    t = thick(v)
    if form(v):
        out["fill"] = out["face"] * t / 1000 * 0.55
    elif v["mode"] == RETAIN:
        out["fill"] = out["face"] * t / 1000 * 0.35
    else:
        up = sum(b.points[2][2] - b.points[1][2] for w in walls for b in w.bars if b.role in ("upright", "wing") and len(b.points) == 4)
        side = sum(b.long for w in walls for b in w.bars if b.role == "across")
        out["fill"] = (up * (t - 60) * 80 + side * (t - 60) * 70) / 1e9
    out["shutter"] = 0.0                                    # 型枠: 基礎の両側と、開いた端
    for w in walls:
        for p in w.others:
            if p.role == "base":
                a, b = p.outline[:2], p.outline[2:]
                out["shutter"] += (math.dist(*a) + math.dist(*b)) * p.tall / 1e6
        for panel in w.panels:
            ends = panel.open_a + panel.open_b
            out["shutter"] += ends * sum((b - a) * (z1 - z0) for a, b, z0, z1 in footing(v)) / 1e6
    for w in walls:
        for b in w.bars:
            size = b.long / 1000
            out["steel"][b.size] = out["steel"].get(b.size, 0.0) + size * BARS[b.size][1]
            n, m = out["bars"].get((b.role, b.size), (0, 0.0))
            out["bars"][b.role, b.size] = n + 1, m + size
    return out


# ---------------------------------------------------------------- 塀の決まり（建築基準法施行令 第62条の8）
def rules(v):
    """[(名前, 今の値, 限度, 満たしているか), ...]。限度が None の物は、この高さでは決まりがない"""
    tall = top(v)
    out = [("height", tall, 2200.0, tall <= 2200 + 1e-6), ("thick", thick(v), 150.0 if tall > 2000 else 100.0, thick(v) >= (150 if tall > 2000 else 100)),
           ("bar_gap", v["bar_gap"], 800.0, v["bar_gap"] <= 800), ("across_gap", min(v["across_gap"], v["rows"] * RISE), 800.0, min(v["across_gap"], v["rows"] * RISE) <= 800)]
    if tall > 1200:
        out += [("wing_gap", v["wing_gap"] if v["wing"] else None, 3400.0, v["wing"] and v["wing_gap"] <= 3400),
                ("wing_long", v["wing_long"] if v["wing"] else None, tall / 5, v["wing"] and v["wing_long"] >= tall / 5 - 1e-6),
                ("deep", v["deep"], 350.0, v["deep"] >= 350), ("embed", v["deep"] - v["up"], 300.0, v["deep"] - v["up"] >= 300 - 1e-6)]
    return out


# ---------------------------------------------------------------- 土留めの安定計算（長さ 1 m あたり）
def pressure(angle, quake):
    """主働土圧係数。quake = 水平震度（0 ならランキン、地震のときは物部・岡部。壁面は鉛直、地表は水平、壁面摩擦なし）"""
    phi, tilt = math.radians(angle), math.atan(quake)
    spare = max(0.0, math.sin(phi) * math.sin(phi - tilt)) / math.cos(tilt)
    return math.cos(phi - tilt) ** 2 / (math.cos(tilt) ** 2 * (1 + math.sqrt(spare)) ** 2)


def _press(down, moment, base):
    """底版の下の反力: (ずれ e, 前の端, うしろの端, 反力のある長さ)。つま先から測る"""
    x = moment / down
    e = base / 2 - x
    if x <= 0 or x >= base:
        return e, math.inf, math.inf, 0.0
    if abs(e) <= base / 6:
        return e, down / base * (1 + 6 * e / base), down / base * (1 - 6 * e / base), base
    long = 3 * min(x, base - x)
    return (e, 2 * down / long, 0.0, long) if e > 0 else (e, 0.0, 2 * down / long, long)


def section(moment, shear, size, gap, depth, strength, quake):
    """鉄筋コンクリートの断面の応力度（許容応力度法）。moment kN·m/m、shear kN/m、depth = 有効せい mm"""
    steel = BARS[size][0] * 1000 / gap
    p = steel / (1000 * depth)
    k = math.sqrt(2 * YOUNG * p + (YOUNG * p) ** 2) - YOUNG * p
    j = 1 - k / 3
    m = abs(moment) * 1e6
    return {"steel": m / (steel * j * depth), "steel_max": 295.0 if quake else 196.0,
            "concrete": 2 * m / (k * j * 1000 * depth ** 2), "concrete_max": strength * (2 / 3 if quake else 1 / 3),
            "shear": abs(shear) * 1000 / (1000 * j * depth), "shear_max": min(strength / 30, 0.49 + strength / 100) * (1.5 if quake else 1.0),
            "moment": abs(moment), "force": abs(shear), "area": steel, "depth": depth}


def passed(r):
    return r["steel"] <= r["steel_max"] and r["concrete"] <= r["concrete_max"] and r["shear"] <= r["shear_max"]


def stability(v, quake=0.0):
    """安定計算。quake = 水平震度（0 は、ふだんの状態）。底版のうしろの端に立てた面に、土圧がはたらくとする"""
    t = thick(v) / 1000
    toe, heel = (x / 1000 for x in reach_of(v))
    base, slab = toe + t + heel, v["slab"] / 1000
    tall = (v["soil_top"] + v["embed"]) / 1000              # 底版の下から、うしろの地表まで
    soil = max(0.0, tall - slab)
    wall = (v["rows"] * RISE + v["cap"]) / 1000
    load = v["load_quake"] if quake else v["load"]
    k = pressure(v["angle"], quake)
    parts = [("slab", base * slab * CONCRETE, base / 2, slab / 2), ("wall", t * wall * FILLED[form(v)], toe + t / 2, slab + wall / 2),
             ("soil", heel * soil * v["soil"], base - heel / 2, slab + soil / 2)]
    down = sum(p[1] for p in parts)
    resist = sum(p[1] * p[2] for p in parts)
    inertia = quake * down
    push = k * (v["soil"] * tall ** 2 / 2 + load * tall)
    turn = k * (v["soil"] * tall ** 3 / 6 + load * tall ** 2 / 2) + quake * sum(p[1] * p[3] for p in parts)
    force = push + inertia
    cases = [_press(down, resist - turn, base)]              # 地面の荷重が、底版の上に乗る場合と乗らない場合
    cases.append(_press(down + load * heel, resist + load * heel * (base - heel / 2) - turn, base))
    worst = max(max(c[1], c[2]) for c in cases)
    out = {"k": k, "parts": parts, "down": down, "resist": resist, "push": push, "inertia": inertia, "force": force, "turn": turn, "base": base, "tall": tall,
           "over": resist / turn if turn > 1e-9 else math.inf, "slide": down * v["rub"] / force if force > 1e-9 else math.inf, "e": cases[0][0], "q": worst,
           "over_min": 1.2 if quake else 1.5, "slide_min": 1.2 if quake else 1.5, "e_max": base / 3 if quake else base / 6, "q_max": v["bearing"] * (1.5 if quake else 1.0),
           "quake": quake}
    out["good"] = {"over": out["over"] >= out["over_min"], "e": abs(out["e"]) <= out["e_max"], "slide": out["slide"] >= out["slide_min"], "q": worst <= out["q_max"]}
    # たて壁の付け根
    own = parts[1][1]
    m = k * (v["soil"] * soil ** 3 / 6 + load * soil ** 2 / 2) + quake * own * wall / 2
    s = k * (v["soil"] * soil ** 2 / 2 + load * soil) + quake * own
    depth = thick(v) / 2 + bar_place(v)
    out["stem"] = section(m, s, v["bar"], v["bar_gap"], depth, v["strength"], bool(quake))
    # 底版の、前へ出た所と、うしろへ出た所
    for name, size in (("toe", toe), ("heel", heel)):
        big = (0.0, 0.0)
        for i, (e, q1, q2, long) in enumerate(cases):
            if size <= 0 or long <= 0:
                continue
            m = s = 0.0
            for n in range(200):
                far = size * (n + 0.5) / 200                # 壁の面からの距離
                x = toe - far if name == "toe" else base - heel + far
                if long >= base - 1e-9:
                    q = q1 + (q2 - q1) * x / base
                else:
                    y = x if e > 0 else base - x
                    q = max(q1, q2) * max(0.0, 1 - y / long)
                net = q - slab * CONCRETE - (soil * v["soil"] + (load if i else 0.0) if name == "heel" else 0.0)
                m += net * far * size / 200
                s += net * size / 200
            if abs(m) > abs(big[0]):
                big = (m, s)
        if size > 0:
            out[name] = section(big[0], big[1], v["slab_bar"], v["slab_gap"], v["slab"] - COVER, v["base_strength"], bool(quake))
    return out


def cases(v):
    return [stability(v)] + ([stability(v, v["quake"])] if v["quake"] > 0 else [])


def fine(v):
    """安定も断面も、すべて満たしているか"""
    return all(all(r["good"].values()) and all(passed(r[key]) for key in ("stem", "toe", "heel") if key in r) for r in cases(v))


def limits(v):
    """作る前に直してもらう所の名前。なければ None"""
    if v["mode"] == FENCE:
        if v["deep"] <= v["up"] + 50:
            return "shallow"
        if v["foot"] and (v["wide"] <= v["stem"] + 20 or v["thin"] >= v["deep"]):
            return "foot"
        if v["stem"] < thick(v) - 1e-6:
            return "stem"
        if v["wing"] and v["wing_down"] >= v["rows"]:
            return "wing"
        return None
    if v["slab"] > v["embed"] + RISE * v["rows"]:
        return "slab"
    if v["soil_top"] > top(v) + 1e-6:
        return "soil"
    if v["soil_top"] <= 0:
        return "flat"
    return None


UPRIGHTS = ((10, 400.0), (13, 400.0), (10, 200.0), (16, 400.0), (13, 200.0), (16, 200.0), (19, 200.0))
SLABS = ((13, 250.0), (13, 200.0), (13, 150.0), (16, 200.0), (16, 150.0), (19, 200.0), (19, 150.0))


def suggest(v):
    """安定と断面を満たす、底版の幅・厚さと鉄筋を探す。ブロックの種類は、足りなければ厚い型枠状へ上げる。見つからないときは None"""
    start_kind = v["kind"] if form(v) else 4
    if not form(v) and v["soil_top"] <= HOLLOW_SOIL:
        start_kind = v["kind"]
    order = [start_kind] + [k for k in range(4, len(KINDS)) if KINDS[k][2] > KINDS[start_kind][2]]
    tall = v["soil_top"] + v["embed"]
    for kind in order:
        w = dict(v, kind=kind)
        for slab in [s for s in (200.0, 250.0, 300.0, 350.0, 400.0) if s >= min(400.0, tall * 0.08)]:
            w["slab"] = slab
            w["rows"] = max(1, math.ceil((v["soil_top"] + v["embed"] - slab - v["cap"]) / RISE - 1e-6))
            size = 100.0
            while size <= tall * 2:
                size += 50.0
                w["toe"], w["heel"] = (0.0, size) if v["base"] == 0 else (size, 0.0) if v["base"] == 1 else (round(size * 0.25 / 50) * 50.0 or 50.0, size)
                if not all(all(r["good"].values()) for r in cases(w)):
                    continue
                for w["bar"], w["bar_gap"] in UPRIGHTS:
                    if not form(w) and w["bar_gap"] < 400 or KINDS[kind][2] < 200 and w["bar"] > 16:
                        continue                            # 穴に入らない
                    if all(passed(r["stem"]) for r in cases(w)):
                        break
                else:
                    break                                   # 鉄筋では足りない。厚いブロックにする
                for w["slab_bar"], w["slab_gap"] in SLABS:
                    if fine(w):
                        return w
                break
    return None

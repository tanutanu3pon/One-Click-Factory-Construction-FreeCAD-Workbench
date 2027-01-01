# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Tunnel.py
"""トンネルの断面と数量の計算（FreeCAD がなくても動く）。長さは mm

断面の点は (u, z)。u は進む方向の左が +、z は路面が 0。線は、車道の中心の路面を通る。
輪郭は [("line", 点), ("arc", 途中の点, 終わりの点), ...] で表し、最初の1つは始まりの点。
"""
import math

HORSE, GATE, ROUND, BOX = range(4)               # 馬蹄形・側壁がまっすぐ・円形・箱形
# 支保パターン: (ロックボルトの長さ m, 周方向の間隔 m, 延長方向の間隔 m, 打つ範囲, 鋼アーチ, 建てる間隔 m, 吹付け, 覆工, インバート, 余掘り 発破, 余掘り 機械)
# 長野県土木事業設計基準の標準支保パターン（内空の幅 8.5～12.5 m 程度）。Cの余掘りの機械と同じ値を、Bの機械にも使う
TOP, UPPER, ALL = range(3)                       # 上の120度・上半分・全部
PATTERNS = {
    "B": (3.0, 1.5, 2.0, TOP, "", 0.0, 50, 300, 0, 270, 130), "CI": (3.0, 1.5, 1.5, UPPER, "", 0.0, 100, 300, 0, 220, 130),
    "CII": (3.0, 1.5, 1.2, ALL, "H-125", 1.2, 100, 300, 0, 200, 130), "DI": (4.0, 1.2, 1.0, ALL, "H-125", 1.0, 150, 300, 450, 170, 130),
    "DII": (4.0, 1.2, 1.0, ALL, "H-150", 1.0, 200, 300, 500, 170, 130),
}
HALF = ("CII",)                                  # 鋼アーチを上半分だけに建てるパターン
STEEL = {"H-125": 23.6, "H-150": 31.1}           # 1 m の重さ（kg）
# 土の種類: (日本語, 英語, ほぐした土 L, 締めた土 C, 地山 1 m3 の重さ t の目安)
GROUNDS = (("土砂（砂質土）", "Soil (sandy)", 1.20, 0.90, 1.8), ("土砂（粘性土）", "Soil (clayey)", 1.30, 0.90, 1.8), ("軟岩Ⅰ", "Soft rock I", 1.30, 1.15, 2.2),
           ("軟岩Ⅱ", "Soft rock II", 1.50, 1.20, 2.2), ("中硬岩", "Medium hard rock", 1.60, 1.25, 2.5), ("硬岩", "Hard rock", 1.65, 1.40, 2.5))
ROOM = 50.0                                      # 通す物と壁のすき間
OVERLAY = 200.0                                  # 舗装を重ねるための、高さの余裕
LEAN = 100.0                                     # 箱形の下の均しコンクリート


class TunnelError(ValueError):
    """reason は small / bend / line / many / floor のどれか"""
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


# ---------------------------------------------------------------- 輪郭の道具
def flat(path, turn=5.0):
    """輪郭を点の並びにする"""
    out = [path[0][-1]]
    for part in path[1:]:
        a, c = out[-1], part[-1]
        if part[0] == "line" or math.dist(a, c) < 1e-9:
            out.append(c)
            continue
        b = part[1]
        d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
        if abs(d) < 1e-6:
            out.append(c)
            continue
        q = [p[0] ** 2 + p[1] ** 2 for p in (a, b, c)]
        x = (q[0] * (b[1] - c[1]) + q[1] * (c[1] - a[1]) + q[2] * (a[1] - b[1])) / d
        y = (q[0] * (c[0] - b[0]) + q[1] * (a[0] - c[0]) + q[2] * (b[0] - a[0])) / d
        r, t0, t1, t2 = math.hypot(a[0] - x, a[1] - y), *(math.atan2(p[1] - y, p[0] - x) for p in (a, b, c))
        sweep = (t2 - t0) % (2 * math.pi)
        if (t1 - t0) % (2 * math.pi) > sweep:
            sweep -= 2 * math.pi
        n = max(2, int(math.ceil(abs(math.degrees(sweep)) / turn)))
        out += [(x + r * math.cos(t0 + sweep * i / n), y + r * math.sin(t0 + sweep * i / n)) for i in range(1, n)] + [c]
    return out


def back(path):
    """逆向きの輪郭"""
    points = [p[-1] for p in path]
    return [("line", points[-1])] + [("arc", path[i][1], points[i - 1]) if path[i][0] == "arc" else ("line", points[i - 1]) for i in range(len(path) - 1, 0, -1)]


def join(*paths):
    """輪郭をまっすぐな線でつないで、1つの輪にする"""
    out = list(paths[0])
    for p in paths[1:]:
        out += [("line", p[0][-1])] + list(p[1:])
    return [q for i, q in enumerate(out) if i == 0 or math.dist(q[-1], out[i - 1][-1]) > 1e-6]


def measure(path):
    """(面積, 重心の u)"""
    p = flat(path, 1.0)
    area = first = 0.0
    for a, b in zip(p, p[1:] + p[:1]):
        k = a[0] * b[1] - b[0] * a[1]
        area += k / 2
        first += (a[0] + b[0]) * k / 6
    return abs(area), first / area if area else 0.0


def length(path):
    p = flat(path, 1.0)
    return sum(math.dist(a, b) for a, b in zip(p, p[1:]))


def rect(u0, z0, u1, z1):
    return [("line", (u0, z0)), ("line", (u1, z0)), ("line", (u1, z1)), ("line", (u0, z1))]


# ---------------------------------------------------------------- 断面
class Shape:
    """内空の形。wide = 内空の幅、tall = 路面から内空の頂上まで、mid = 断面の中心の u"""
    def __init__(self, v, wide, tall):
        self.kind, self.wide, self.tall = v["kind"], wide, tall
        self.mid = (v["left"] - v["right"]) / 2
        self.zb = -(v["pave"] + v["base"])              # 路盤の下
        self.r = wide / 2
        self.level = tall - self.r                      # 上の半円の中心の高さ
        self.low = 2 * self.r                           # 馬蹄形の下の壁の半径
        self.haunch = v["haunch"] if self.kind == BOX else 0.0

    def half(self, z, off=0.0):
        """高さ z での、中心から壁までの幅"""
        d, r = z - self.level, self.r + off
        if self.kind == BOX:
            return r
        if d > 0 or self.kind == ROUND:
            return math.sqrt(max(r * r - d * d, 0.0)) if abs(d) < r else -1.0
        if self.kind == GATE:
            return r
        q = self.low + off
        return q * math.sqrt(max(1 - (d / q) ** 2, 0.0)) - (self.low - self.r)

    def wall(self, z0, z1, side, off=0.0):
        """壁に沿って z0 から z1 へ。side は左が 1、右が -1（半円の中心より下か、円形で使う）"""
        a, b = ((self.mid + side * self.half(z, off), z) for z in (z0, z1))
        if self.kind in (GATE, BOX) or abs(z1 - z0) < 1e-9:
            return [("line", a), ("line", b)]
        m = (z0 + z1) / 2
        return [("line", a), ("arc", (self.mid + side * self.half(m, off), m), b)]

    def arch(self, off, foot):
        """右の足もとから頂上を回って、左の足もとまで"""
        r, c, s = self.r + off, self.mid, self.level
        if self.kind == ROUND:
            h = self.half(foot, off)
            return [("line", (c - h, foot)), ("arc", (c, s + r), (c + h, foot))]
        top = [("line", (c - r, s)), ("arc", (c, s + r), (c + r, s))]
        if foot >= s - 1e-6:
            return top
        return join(self.wall(foot, s, -1, off), top, self.wall(s, foot, 1, off))

    def fits(self, points, car):
        """通す物の角と、舗装・路盤の幅が中に入るか"""
        if self.kind == BOX and any(self.tall - z < ROOM - 1e-6 or self.tall - z + self.r - abs(u - self.mid) < self.haunch for u, z in points):
            return False
        return self.half(self.zb) >= car / 2 and all(abs(u - self.mid) <= self.half(z) - ROOM + 1e-6 for u, z in points)


def step_of(v):
    return 250.0 if max(v["left"], v["right"]) > 0 else 0.0


def clearance(v):
    """通す物の角の点"""
    w, out = v["car"] / 2, []
    out += [(s * w, z) for s in (-1, 1) for z in (0.0, v["high"] + OVERLAY)]
    for s, path in ((1, v["left"]), (-1, v["right"])):
        if path > 0:
            out += [(s * (w + path), z) for z in (250.0, 250.0 + (2500.0 if path >= 1500 else 2000.0))]
    return out


def automatic(v):
    """通す物が入る、小さめの (幅, 高さ)"""
    points, span = clearance(v), v["car"] + v["left"] + v["right"]
    top = max(z for _u, z in points)
    if v["kind"] == BOX:
        wide, mid = span + 2 * ROOM, (v["left"] - v["right"]) / 2
        need = max(z + max(ROOM, v["haunch"] + ROOM - (wide / 2 - abs(u - mid))) for u, z in points)       # 角の補強にも当てない
        return wide, math.ceil(need / 50 - 1e-9) * 50.0
    low = -(v["pave"] + v["base"])
    r = math.ceil((span / 2 + ROOM) / 50) * 50.0
    for _i in range(1000):
        if v["kind"] == ROUND:
            tries = [q * 50.0 for q in range(int(r / 100), int(2 * r / 50) + 1)]
        elif v["kind"] == GATE:
            tries = [r + q * 50.0 for q in range(int(top / 50) + 2)]
        else:
            tries = [r * (1 + q) for q in (0.2, 0.25, 0.3, 0.35, 0.4, 0.45)]
        for tall in tries:
            if v["kind"] == ROUND and tall - 2 * r > low - 0.02 * r:
                continue                                # 路盤の下まで、円の中に入れる
            tall = math.ceil(tall / 50) * 50.0
            if Shape(v, 2 * r, tall).fits(points, v["car"]):
                return 2 * r, tall
        r += 50.0
    raise TunnelError("small")


class Plan:
    """断面の部品と寸法。pieces = [(鍵, 輪郭), ...]、dig = 掘る断面（設計）"""
    def __init__(self, v):
        self.v, self.cuts = v, None                     # cuts: 地形に合わせて掘るときの、線ごとの OpenCut.Cut
        kind = v["kind"]
        wide, tall = automatic(v) if v["auto"] else (v["wide"], v["tall"])
        self.twin = kind == BOX and v["twin"]
        s = self.shape = Shape(v, wide, tall)
        zb, step, w = s.zb, step_of(v), v["car"] / 2
        if (kind in (HORSE, GATE) and s.level < (step if kind == HORSE else -1e-6)) or (kind == HORSE and -zb + s.level > 0.9 * s.low) or not s.fits(clearance(v), v["car"]):
            raise TunnelError("small")
        self.pattern = PATTERNS[v["pattern"]] if kind in (HORSE, GATE) else None
        line, spray, under = v["lining"], 0.0, 0.0
        self.pieces = pieces = []
        self.floor_z = zb
        if self.pattern:
            spray, under = float(self.pattern[6]), v["under"]
        if kind in (HORSE, GATE):
            pieces.append(("lining", join(s.arch(0, zb), back(s.arch(line, zb)))))
            if spray:
                pieces.append(("spray", join(s.arch(line, zb), back(s.arch(line + spray, zb)))))
            self.out = line + spray
            hi, ho, c = s.half(zb), s.half(zb, self.out), s.mid
            if under > 0:
                sag = (2 * hi) ** 2 / (8 * 4 * s.r)         # インバートの半径は、上の半円の4倍
                inner = [("line", (c - hi, zb)), ("arc", (c, zb - sag), (c + hi, zb))]
                outer = [("line", (c - ho, zb)), ("arc", (c, zb - sag - under), (c + ho, zb))]
                pieces.append(("under", join(inner, back(outer))))
                pieces.append(("fill", inner))
                self.dig = join(s.arch(self.out, zb), back(outer))
                self.floor_z = zb - sag - under
            else:
                self.dig = s.arch(self.out, zb)
        elif kind == ROUND:
            if tall - 2 * s.r > zb - 1:
                raise TunnelError("floor")
            at, second, gap = s.level, v["second"], v["void"]
            ring = self.ring = v["segment"] or max(125.0, math.ceil(0.04 * (2 * s.r + 2 * second) / 0.92 / 25) * 25.0)       # 0 なら、外径の4％
            edges = [(key, a, b) for key, a, b in (("lining", 0.0, second), ("segment", second, second + ring), ("grout", second + ring, second + ring + gap)) if b > a]
            for key, a, b in edges:
                for side in (1, -1):
                    def _semi(off, side=side):
                        r = s.r + off
                        return [("line", (s.mid - r, at)), ("arc", (s.mid, at + side * r), (s.mid + r, at))]
                    pieces.append((key, join(_semi(a), back(_semi(b)))))
            self.out = second + ring + gap
            r = s.r + self.out
            self.dig = [("line", (s.mid - r, at)), ("arc", (s.mid, at + r), (s.mid + r, at)), ("arc", (s.mid, at - r), (s.mid - r, at))]
            h = s.half(zb)
            pieces.append(("fill", [("line", (s.mid - h, zb)), ("arc", (s.mid, at - s.r), (s.mid + h, zb))]))
            self.floor_z = at - r
        else:
            self._box(wide, tall, zb, line, pieces)
        # 路面
        for c in self.centers():
            if v["pave"] > 0:
                pieces.append(("pave", rect(c - w, -v["pave"], c + w, 0.0)))
            if v["base"] > 0:
                pieces.append(("base", rect(c - w, zb, c + w, -v["pave"])))
            for side in (1, -1):
                if kind == BOX:
                    end = c + s.mid + side * wide / 2
                    pieces.append(("path", rect(min(c + side * w, end), zb, max(c + side * w, end), step)))
                else:
                    pieces.append(("path", join([("line", (side * w, zb)), ("line", (side * w, step))], s.wall(step, zb, side))))
        self.top = max(z for _u, z in flat(self.dig if kind != BOX else self.pieces[0][1]))

    def centers(self):
        """車道の中心の u（2連の箱では2つ）"""
        if not self.twin:
            return [0.0]
        gap = self.shape.wide / 2 + self.v["middle"] / 2
        return [-gap - self.shape.mid, gap - self.shape.mid]

    def _box(self, wide, tall, zb, t, pieces):
        """上の板と壁は1つの部品、下の板は別の部品"""
        v, h = self.v, self.v["haunch"]
        mids = [c + self.shape.mid for c in self.centers()]
        left, right = max(mids) + wide / 2 + t, min(mids) - wide / 2 - t
        path = [("line", (right, zb)), ("line", (right, tall + t)), ("line", (left, tall + t)), ("line", (left, zb))]
        for m in sorted(mids, reverse=True):
            a, b = m + wide / 2, m - wide / 2
            path += [("line", (a, zb))] + ([("line", (a, tall - h)), ("line", (a - h, tall)), ("line", (b + h, tall)), ("line", (b, tall - h))] if h > 0 else [("line", (a, tall)), ("line", (b, tall))]) + [("line", (b, zb))]
        pieces.append(("lining", path))
        pieces.append(("slab", rect(right, zb - t, left, zb)))
        pieces.append(("lean", rect(right - LEAN, zb - t - LEAN, left + LEAN, zb - t)))
        self.out, self.sides, self.floor_z = t, (right, left), zb - t - LEAN
        top, slope = tall + t + v["cover"], v["slope"]
        a, b, deep = right - v["work"], left + v["work"], top - self.floor_z
        self.dig = [("line", (a, self.floor_z)), ("line", (b, self.floor_z)), ("line", (b + slope * deep, top)), ("line", (a - slope * deep, top))]
        self.trench = (a, b)

    # -------- 支保
    def bolts(self):
        """1列のロックボルトの (根もと, 先)"""
        if not self.pattern:
            return []
        long, gap, _far, where = self.pattern[0] * 1000, self.pattern[1] * 1000, self.pattern[2], self.pattern[3]
        s, off = self.shape, self.v["lining"] + self.pattern[6]
        r, out = s.r + off, []
        reach = math.radians(60 if where == TOP else 90) * r
        for i in range(int(reach / gap) + 1):
            for side in ((1,) if i == 0 else (1, -1)):
                a = math.pi / 2 + side * i * gap / r
                out.append(tuple((s.mid + q * math.cos(a), s.level + q * math.sin(a)) for q in (r, r + long)))
        if where == ALL:                                # 上の半円より下の壁
            z = s.level - (gap - (reach - int(reach / gap) * gap))
            while z > s.zb + 300:
                h = s.half(z, off)
                tip = (z - s.level) / (s.low + off) if s.kind == HORSE else 0.0
                for side in (1, -1):
                    out.append(((s.mid + side * h, z), (s.mid + side * (h + long * math.sqrt(1 - tip * tip)), z + long * tip)))
                z -= gap
        return out

    def opening(self):
        """坑門の穴（路面から上）の輪郭の一覧"""
        s = self.shape
        if s.kind == BOX:
            return [rect(c + s.mid - s.wide / 2, 0.0, c + s.mid + s.wide / 2, s.tall) for c in self.centers()]
        return [s.arch(0, 0.0)]

    def front(self):
        """坑門の壁の外まわり: (右, 下, 左, 上)"""
        v, s = self.v, self.shape
        if s.kind == BOX:
            right, left = self.sides
        else:
            wide = s.r + self.out
            right, left = s.mid - wide, s.mid + wide
        return right - v["wing"], min(s.zb - v["foot"], self.floor_z), left + v["wing"], s.tall + (self.out if s.kind != BOX else v["lining"]) + v["above"]


# ---------------------------------------------------------------- 線に沿った量
def track(nodes, u):
    """中心から u だけ横の所の、線の長さ（勾配も入れる）"""
    p = [(q[0][0] + q[1][0] * u, q[0][1] + q[1][1] * u, q[0][2]) for q in nodes]
    return sum(math.dist(a, b) for a, b in zip(p, p[1:]))


def flat_track(nodes, u):
    """水平の長さ。断面は鉛直に立てるので、体積はこちらで計算する"""
    p = [(q[0][0] + q[1][0] * u, q[0][1] + q[1][1] * u) for q in nodes]
    return sum(math.dist(a, b) for a, b in zip(p, p[1:]))


def quantities(plan, nodes, cut=None):
    """1本のトンネルの数量（m, m2, m3, t）。cut があれば、掘る量は地形に合わせた値にする"""
    v, s = plan.v, plan.shape
    far = flat_track(nodes, 0.0)
    out = {"length": far / 1000}

    def _volume(path):
        area, c = measure(path)
        return area * flat_track(nodes, c) / 1e9
    for key, path in plan.pieces:
        out[key] = out.get(key, 0.0) + _volume(path)
    out["dig_area"] = measure(plan.dig)[0] / 1e6
    out["dig"] = _volume(plan.dig)
    inner = s.wide * (s.tall - s.zb) * len(plan.centers()) if s.kind == BOX else math.pi * s.r ** 2 if s.kind == ROUND else measure(s.arch(0, s.zb))[0]
    out["inner_area"] = inner / 1e6
    out["over"] = out["trim"] = 0.0
    if plan.pattern:
        p = plan.pattern
        arch = s.arch(plan.out, s.zb)
        out["over"] = length(arch) * v["over"] * far / 1e9             # 設計より余分に掘れる分
        spray = length(s.arch(v["lining"], s.zb)) * far / 1e6
        out["sheet"] = spray
        out["bolts"] = len(plan.bolts()) * (int(far / 1000 / p[2]) + 1)
        out["bolt_length"] = out["bolts"] * p[0]
        if p[4]:
            out["ribs"] = int(far / 1000 / p[5]) + 1
            out["rib_mass"] = out["ribs"] * length(s.arch(v["lining"] + p[6] / 2, s.level if v["pattern"] in HALF else s.zb)) / 1000 * STEEL[p[4]] / 1000
    if s.kind == ROUND:
        out["thick"] = plan.ring
        out["rings"] = int(math.ceil(far / v["ring"] - 1e-6))
    if s.kind == BOX:
        right, left = plan.sides
        outer = (left - right) * (s.tall - s.zb + 2 * v["lining"]) + (left - right + 2 * LEAN) * LEAN
        out["backfill"] = out["dig"] - outer * far / 1e9
        if cut is not None:
            out["dig"], out["backfill"], out["dig_most"] = cut.dig, cut.backfill, float(cut.area.max())
            out["dig_area"] = cut.dig / (far / 1000)
    ground = GROUNDS[v["ground"]]
    out["bank"] = out["dig"] + out["over"]
    out["loose"], out["fill_up"] = out["bank"] * ground[2], out["bank"] * ground[3]
    out["mass"] = out["bank"] * v["heavy"]
    out["trucks"] = int(math.ceil(out["mass"] / v["truck"] - 1e-9))
    if v["portal"]:
        right, low, left, top = plan.front()
        out["portal"] = ((left - right) * (top - low) - sum(measure(h)[0] for h in plan.opening())) * v["thick"] * len(v["portal"]) / 1e9
    return out

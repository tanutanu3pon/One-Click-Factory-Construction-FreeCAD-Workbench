# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SweptPath.py
"""車両の軌跡（車輪と車体の通り道）を計算する（FreeCAD には依存しない）

長さは m、角度はラジアン（左回りが正）。タイヤは横に滑らないものとして、車軸の動きを解く。
連結車は、連結点に引かれる車軸の動きを、1両ずつ順に解く。
"""
import math

import numpy as np

from Core.Language import tr as _t

STEP = 0.1              # 計算のきざみ
FOLD = math.radians(70)         # 連結部の折れ角がこれを超えると、車体どうしが当たるおそれがある
MAX_LENGTH = 1500.0


# ---------------------------------------------------------------- 車両
# 1両目: 前の張り出し, ホイールベース, 後ろの張り出し, 幅, 高さ, 最小回転半径
# trail: 引かれる車の一覧 [(連結点（前の車の後輪から。前が正）, 連結点から車軸まで, 連結点より前, 車軸より後ろ, 幅), ...]
#        連結点より前と車軸より後ろが 0 の物は、車体のない台車（ドリー）
# load: 車体から出る物 (前へ, 後ろへ, 幅)。shape: car / bus / truck / crane
def _car(ja, en, shape, front, base, rear, width, height, radius, trail=(), load=(0.0, 0.0, 0.0)):
    return {"ja": ja, "en": en, "shape": shape, "front": front, "base": base, "rear": rear, "width": width, "height": height,
            "radius": radius, "trail": [list(x) for x in trail], "load": list(load)}


VEHICLES = (
    _car("【設計車両】小型自動車", "[Design] Small car", "car", 0.8, 2.7, 1.2, 1.7, 2.0, 6.0),
    _car("【設計車両】小型自動車等", "[Design] Small vehicle", "truck", 1.0, 3.7, 1.3, 2.0, 2.8, 7.0),
    _car("【設計車両】普通自動車", "[Design] Standard vehicle (truck, bus)", "truck", 1.5, 6.5, 4.0, 2.5, 3.8, 12.0),
    _car("【設計車両】セミトレーラ連結車", "[Design] Semitrailer", "truck", 1.3, 4.0, 0.6, 2.5, 3.8, 12.0, [(0.0, 9.0, 1.0, 2.2, 2.5)]),
    _car("軽自動車", "Kei car", "car", 0.55, 2.5, 0.35, 1.48, 1.8, 4.5),
    _car("タクシー（ジャパンタクシー級）", "Taxi (JPN Taxi class)", "car", 0.8, 2.75, 0.85, 1.695, 1.75, 5.3),
    _car("ワゴン車（10〜14人乗り）", "Van (10 to 14 seats)", "bus", 1.2, 3.11, 1.07, 1.88, 2.29, 6.1),
    _car("マイクロバス", "Minibus", "bus", 1.2, 3.94, 1.85, 2.08, 2.65, 6.5),
    _car("中型路線バス（9 m）", "Midsize city bus (9 m)", "bus", 2.0, 4.4, 2.59, 2.3, 3.0, 7.6),
    _car("大型路線バス（10.5 m）", "City bus (10.5 m)", "bus", 2.1, 5.3, 3.03, 2.49, 3.05, 8.3),
    _car("大型観光バス（12 m）", "Coach (12 m)", "bus", 2.45, 6.08, 3.46, 2.49, 3.5, 8.8),
    _car("連節バス（18 m）", "Articulated bus (18 m)", "bus", 2.7, 5.5, 1.6, 2.5, 3.26, 9.7, [(-2.0, 4.35, -0.4, 3.44, 2.5)]),
    _car("2tトラック（ショート）", "2 t truck (short)", "truck", 1.1, 2.5, 1.09, 1.695, 2.0, 5.0),
    _car("2tトラック（ロング）", "2 t truck (long)", "truck", 1.1, 3.4, 1.7, 2.0, 2.9, 6.5),
    _car("4tトラック", "4 t truck", "truck", 1.25, 4.8, 2.45, 2.3, 3.5, 8.0),
    _car("10tトラック（12 m）", "10 t truck (12 m)", "truck", 1.4, 7.2, 3.39, 2.49, 3.8, 10.5),
    _car("10tダンプトラック", "10 t dump truck", "truck", 1.4, 4.54, 1.85, 2.49, 3.41, 6.7),
    _car("生コン車（10t級）", "Concrete mixer truck (10 t class)", "truck", 1.4, 4.54, 2.2, 2.49, 3.75, 6.9),
    _car("ごみ収集車（2t級）", "Garbage truck (2 t class)", "truck", 1.1, 2.8, 1.7, 1.9, 2.5, 5.3),
    _car("はしご付き消防車", "Fire ladder truck", "truck", 1.7, 5.6, 3.6, 2.5, 3.6, 9.5),
    _car("ラフタークレーン（25t）", "Rough-terrain crane (25 t)", "crane", 1.6, 3.88, 2.2, 2.62, 3.47, 8.5, (), (3.7, 0.0, 0.6)),
    _car("海上コンテナトレーラー（40ft）", "Container semitrailer (40 ft)", "truck", 1.4, 3.3, 0.8, 2.49, 4.1, 5.6, [(0.5, 9.2, 0.9, 2.5, 2.49)]),
    _car("低床トレーラー（重機運搬）", "Low-bed semitrailer (machinery)", "truck", 1.4, 4.3, 0.9, 2.99, 3.8, 6.8, [(0.4, 10.3, 0.7, 1.6, 2.99)]),
    _car("フルトレーラー（21 m）", "Full trailer (21 m)", "truck", 1.4, 6.6, 2.5, 2.49, 3.8, 9.8, [(-2.3, 3.2, 0.0, 0.0, 2.49), (0.0, 5.6, 1.0, 1.4, 2.49)]),
    _car("寸法を自分で決める", "Custom", "truck", 1.2, 4.0, 1.5, 2.2, 3.0, 7.5),
)


class PathError(ValueError):
    pass


class Vehicle:
    """計算に使う形。後輪の車軸（4輪とも切る車は、前後の車輪のまん中）を基準にする"""
    def __init__(self, spec, both=False):
        self.spec = spec
        base, front, rear = spec["base"], spec["front"], spec["rear"]
        self.track = max(spec["width"] - 0.35, spec["width"] * 0.8)         # 左右の車輪の中心の間
        shift = base / 2 if both else 0.0
        self.both, self.full = both, base
        self.arm = base - shift                                             # 基準の点から前輪まで
        self.units = [{"ahead": self.arm + front, "behind": rear + shift, "width": spec["width"], "hitch": 0.0, "size": 0.0,
                       "axles": [self.arm] + ([-shift] if both else [0.0]), "body": True}]
        for hitch, size, ahead, behind, width in spec["trail"]:
            self.units.append({"ahead": size + ahead, "behind": behind, "width": width, "hitch": hitch + shift, "size": size,
                               "axles": [0.0], "body": abs(ahead) + abs(behind) > 1e-9})
        across = spec["radius"] ** 2 - self.arm ** 2
        inner = math.sqrt(across) - self.track / 2 if across > 0 else 0.0
        if inner <= self.track / 4:
            raise PathError(_t("最小回転半径が、ホイールベースに比べて小さすぎます。", "The turning radius is too small for this wheelbase."))
        self.inner = inner                                                  # 一番小さく回るときの、基準の点の半径
        self.lock = math.atan(self.arm / inner)                             # 前輪の切れ角の上限（左右の平均）

    @property
    def tight(self):
        """一番小さく回るときの、前輪の車軸の中心の半径"""
        return math.hypot(self.inner, self.arm)

    @property
    def length(self):
        """まっすぐなときの全長（積荷を除く）"""
        low, high, base = -self.units[0]["behind"], self.units[0]["ahead"], 0.0
        for u in self.units[1:]:
            base += u["hitch"] - u["size"]
            low, high = min(low, base - u["behind"]), max(high, base + u["ahead"])
        return high - low

    def boxes(self, margin=0.0):
        """車体の四角: [(何両目か, 後ろ, 前, 幅の半分), ...]。積荷は、最後の車（1両なら車体）に付く"""
        out = [(i, -u["behind"] - margin, u["ahead"] + margin, u["width"] / 2 + margin)
               for i, u in enumerate(self.units) if u["body"]]
        front, rear, width = self.spec["load"]
        if (front > 0 or rear > 0) and width > 0:
            i = max(n for n, u in enumerate(self.units) if u["body"])
            u = self.units[i]
            out.append((i, -u["behind"] - rear - margin, u["ahead"] + front + margin, width / 2 + margin))
        return out


# ---------------------------------------------------------------- 走る線を作る
def _wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def curvature_line(pieces, start=(0.0, 0.0), heading=0.0):
    """曲がりぐあい（1/半径、左が正）の区間から、点の並びを作る。pieces = [(長さ, 始めの曲率, 終わりの曲率), ...]"""
    out = [(start[0], start[1])]
    x, y, a = start[0], start[1], heading
    for size, k0, k1 in pieces:
        if size <= 1e-9:
            continue
        n = max(1, int(math.ceil(size / STEP)))
        h = size / n
        for i in range(n):
            ka, kb = k0 + (k1 - k0) * i / n, k0 + (k1 - k0) * (i + 1) / n
            middle = a + ka * h / 2 + (kb - ka) * h / 8
            x, y = x + math.cos(middle) * h, y + math.sin(middle) * h
            a += (ka + kb) / 2 * h
            out.append((x, y))
    return out


def turn_pieces(angle, radius, spiral):
    """angle（左が正）だけ曲がる、クロソイド - 円弧 - クロソイドの区間"""
    side = 1.0 if angle > 0 else -1.0
    size = abs(angle)
    if radius <= 0 or size < 1e-9:
        return []
    if spiral / radius > size:                  # 曲がる角が小さくて、円弧が残らない
        spiral = size * radius
        peak = side / radius
        return [(spiral, 0.0, peak), (spiral, peak, 0.0)]
    k = side / radius
    return [(spiral, 0.0, k), (size * radius - spiral, k, k), (spiral, k, 0.0)]


def lane_change(width, length):
    """length の間に、横へ width（左が正）ずれる線。曲がりぐあいが、なめらかに変わる形"""
    n = max(8, int(length / STEP))
    return [(length * i / n, width * (i / n - math.sin(2 * math.pi * i / n) / (2 * math.pi))) for i in range(n + 1)]


def place(points, start, heading):
    c, s = math.cos(heading), math.sin(heading)
    return [(start[0] + c * x - s * y, start[1] + s * x + c * y) for x, y in points]


def resample(points, step=STEP):
    """等間隔に近い点にそろえる。角の点は残す"""
    out = [tuple(points[0][:2])]
    for a, b in zip(points, points[1:]):
        size = math.dist(a[:2], b[:2])
        if size < 1e-6:
            continue
        n = max(1, int(math.ceil(size / step - 1e-6)))
        out += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(1, n + 1)]
    return out


def path_length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


# ---------------------------------------------------------------- 車の動き
def _drag(heading, size, old, new):
    """長さ size の棒の先を old から new へ動かしたときの、棒の新しい向き（後ろの端は、棒の向きにだけ動く）"""
    move = math.dist(old, new)
    if move < 1e-12:
        return heading
    way = math.atan2(new[1] - old[1], new[0] - old[0])
    off = _wrap(way - heading)
    if abs(off) > math.pi - 1e-9:
        return heading
    return _wrap(way - 2 * math.atan(math.tan(off / 2) * math.exp(-move / size)))


class Motion:
    """車の動きの記録。x, y = 1両目の基準の点、head[n] = 各車の向き、steer = 前輪の切れ角、run = 走った長さ（バックも足す）"""
    def __init__(self, vehicle, angles):
        self.car, self.angles = vehicle, list(angles)
        self.x, self.y, self.heads, self.steer, self.speed, self.way = [], [], [], [], [], []
        self.broken = False                         # 連結部が折れすぎて、途中で止まったか
        self.wait = []                              # 止まってハンドルを切った秒数

    def add(self, x, y, heads, steer, speed, way, wait=0.0):
        self.x.append(x)
        self.y.append(y)
        self.heads.append(list(heads))
        self.steer.append(steer)
        self.speed.append(speed)
        self.way.append(way)
        self.wait.append(wait)

    def close(self):
        self.x, self.y, self.steer = (np.array(a, float) for a in (self.x, self.y, self.steer))
        self.speed, self.way, self.wait = (np.array(a, float) for a in (self.speed, self.way, self.wait))
        self.heads = np.array(self.heads, float)
        moved = np.hypot(np.diff(self.x), np.diff(self.y))
        self.run = np.concatenate([[0.0], np.cumsum(moved)])
        self.time = np.concatenate([[0.0], np.cumsum(moved / np.maximum(self.speed[1:], 0.01) + self.wait[1:])])
        return self

    def axis(self, unit):
        """unit 両目の基準の点（車軸の中心）の並び"""
        x, y = self.x.copy(), self.y.copy()
        for n in range(1, unit + 1):
            u, a, b = self.car.units[n], self.heads[:, n - 1], self.heads[:, n]
            x += np.cos(a) * u["hitch"] - np.cos(b) * u["size"]
            y += np.sin(a) * u["hitch"] - np.sin(b) * u["size"]
        return x, y

    def spot(self, unit, ahead, left):
        """unit 両目の車体の、ある点の通り道 (N, 2)"""
        x, y = self.axis(unit)
        a = self.heads[:, unit]
        return np.stack([x + np.cos(a) * ahead - np.sin(a) * left, y + np.sin(a) * ahead + np.cos(a) * left], 1)

    def box(self, unit, back, ahead, half):
        """車体の四角の通り道 (N, 4, 2)。左回り"""
        return np.stack([self.spot(unit, back, -half), self.spot(unit, ahead, -half), self.spot(unit, ahead, half), self.spot(unit, back, half)], 1)

    def fold(self):
        """連結部の折れ角 (N, 連結の数)"""
        return (np.diff(self.heads, axis=1) + math.pi) % (2 * math.pi) - math.pi


def _hitch(x, y, heading, unit):
    return x + math.cos(heading) * unit["hitch"], y + math.sin(heading) * unit["hitch"]


class _Train:
    """今の位置と向き。1両目を動かすと、後ろの車がついてくる"""
    def __init__(self, car, x, y, heading, angles):
        self.car, self.x, self.y = car, x, y
        self.heads = [heading]
        for n in range(1, len(car.units)):
            self.heads.append(_wrap(self.heads[-1] - (angles[n - 1] if n - 1 < len(angles) else 0.0)))

    def _joints(self):
        out, x, y = [], self.x, self.y
        for n, u in enumerate(self.car.units[1:], 1):
            point = _hitch(x, y, self.heads[n - 1], u)
            out.append(point)
            x, y = point[0] - math.cos(self.heads[n]) * u["size"], point[1] - math.sin(self.heads[n]) * u["size"]
        return out

    def move(self, x, y, heading):
        old = self._joints()
        self.x, self.y, self.heads[0] = x, y, _wrap(heading)
        for n, u in enumerate(self.car.units[1:], 1):
            point = _hitch(x, y, self.heads[n - 1], u)
            self.heads[n] = _drag(self.heads[n], u["size"], old[n - 1], point)
            x, y = point[0] - math.cos(self.heads[n]) * u["size"], point[1] - math.sin(self.heads[n]) * u["size"]


def follow(car, points, speed, guide="front", entry=0.0, angles=()):
    """決めた点が、線の上を正確に通るように走る

    guide: front（前輪の車軸の中心）, rear（後輪の車軸の中心）, nose（車の前の端の中心）。entry: 走り始めの、線に対する車の向き
    """
    reach = {"front": car.arm, "rear": 0.0, "nose": car.units[0]["ahead"]}[guide]
    ways = [math.atan2(b[1] - a[1], b[0] - a[0]) for a, b in zip(points, points[1:])]
    heading = ways[0] + (entry if reach > 0 else 0.0)
    train = _Train(car, points[0][0] - math.cos(heading) * reach, points[0][1] - math.sin(heading) * reach, heading, angles)
    out = Motion(car, angles)
    out.add(train.x, train.y, train.heads, 0.0, speed, 1)
    for i, (a, b) in enumerate(zip(points, points[1:])):
        if reach > 0:
            new = _drag(train.heads[0], reach, a, b)
            slip = (_wrap(ways[i] - train.heads[0]) + _wrap(ways[i] - new)) / 2
            steer = math.atan2(car.arm * math.sin(slip), reach * math.cos(slip))
        else:
            after = ways[min(i + 1, len(ways) - 1)]
            new = ways[i] + _wrap(after - ways[i]) / 2
            steer = math.atan(car.arm * _wrap(new - train.heads[0]) / math.dist(a, b))
        train.move(b[0] - math.cos(new) * reach, b[1] - math.sin(new) * reach, new)
        out.add(train.x, train.y, train.heads, steer, speed, 1)
    out.steer[0] = out.steer[1]
    return out.close()


def back_up(car, points, speed):
    """バックで、一番後ろの車の車軸が線の上を通るように走る"""
    if any(abs(u["hitch"]) > 0.8 for u in car.units[1:]) or len(car.units) > 2:
        raise PathError(_t("連節バスとフルトレーラーは、線に沿ったバックを計算できません。「ハンドル操作の表」を使ってください。",
                           "Reversing along a line is not available for articulated buses and full trailers. Use the steering table."))
    pts = np.array(points, float)

    def _heading(p):
        d = np.gradient(p, axis=0)
        return np.unwrap(np.arctan2(-d[:, 1], -d[:, 0]))        # 車の前は、進む向きの反対

    last = _heading(pts)
    heads, base = [last], pts
    if len(car.units) == 2:                         # 連結点の動きから、引く車の向きが決まる
        u = car.units[1]
        joint = pts + u["size"] * np.stack([np.cos(last), np.sin(last)], 1)
        first = _heading(joint)
        base = joint - u["hitch"] * np.stack([np.cos(first), np.sin(first)], 1)
        heads = [first, last]
    moved = np.hypot(*np.diff(base, axis=0).T)
    turn = np.diff(heads[0])
    steer = np.arctan2(-car.arm * turn, np.maximum(moved, 1e-9))
    out = Motion(car, ())
    for i in range(len(base)):
        out.add(base[i, 0], base[i, 1], [h[i] for h in heads], float(steer[max(i - 1, 0)]), speed, -1)
    return out.close()


def drive(car, points, speed, rate, preview, entry=0.0, offset=0.0, angles=()):
    """運転手のように、少し先の線を見ながらハンドルを切って走る。切れ角と、切る速さに限りがある"""
    path = np.array(points, float)
    along = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])
    way = math.atan2(path[1, 1] - path[0, 1], path[1, 0] - path[0, 0])
    heading = way + entry
    fx, fy = path[0, 0] - math.sin(way) * offset, path[0, 1] + math.cos(way) * offset
    train = _Train(car, fx - math.cos(heading) * car.arm, fy - math.sin(heading) * car.arm, heading, angles)
    out = Motion(car, angles)
    steer, near = 0.0, 0.0
    out.add(train.x, train.y, train.heads, steer, speed, 1)
    end = path[-1] - path[-2]
    end = end / np.hypot(*end)
    for _ in range(int((along[-1] * 1.5 + 60) / STEP)):
        h = train.heads[0]
        fx, fy = train.x + math.cos(h) * car.arm, train.y + math.sin(h) * car.arm
        window = (along >= near - 0.5) & (along <= near + 5.0)
        k = np.flatnonzero(window)
        near = max(near, along[k[np.argmin((path[k, 0] - fx) ** 2 + (path[k, 1] - fy) ** 2)]])
        if near >= along[-1] - 1e-6 and (fx - path[-1, 0]) * end[0] + (fy - path[-1, 1]) * end[1] >= 0:
            break
        s = near + preview
        if s <= along[-1]:
            tx, ty = np.interp(s, along, path[:, 0]), np.interp(s, along, path[:, 1])
        else:
            tx, ty = path[-1] + end * (s - along[-1])
        want = _wrap(math.atan2(ty - fy, tx - fx) - h)
        want = max(-car.lock, min(car.lock, want))
        most = rate * STEP / speed
        steer += max(-most, min(most, want - steer))
        _advance(train, steer, STEP)
        out.add(train.x, train.y, train.heads, steer, speed, 1)
    return out.close()


def _advance(train, steer, step):
    """切れ角 steer のまま、step（バックは負）だけ動く"""
    car = train.car
    curve = math.tan(steer) / car.arm
    h = train.heads[0]
    new = h + curve * step
    size = step if abs(curve * step) < 1e-9 else 2 * math.sin(curve * step / 2) / curve
    train.move(train.x + math.cos((h + new) / 2) * size, train.y + math.sin((h + new) / 2) * size, new)


def operate(car, rows, start, heading, rate, angles=()):
    """ハンドル操作の表のとおりに走る。rows = [(長さ m, 切れ角の割合 -1〜1（左が正）, 速さ m/s, 1 前進・-1 バック, 止まって切るか), ...]
    start = 走り始めの、前輪の車軸の中心"""
    train = _Train(car, start[0] - math.cos(heading) * car.arm, start[1] - math.sin(heading) * car.arm, heading, angles)
    out = Motion(car, angles)
    steer = 0.0
    first = rows[0] if rows else (0, 0, 1, 1, False)
    out.add(train.x, train.y, train.heads, 0.0, first[2], first[3])
    for size, share, speed, way, still in rows:
        want = max(-1.0, min(1.0, share)) * car.lock
        wait = 0.0
        if still:
            wait, steer = abs(want - steer) / rate, want
        n = max(1, int(round(size / STEP))) if size > 0 else 0
        for _ in range(n):
            step = size / n
            most = rate * step / speed
            steer += max(-most, min(most, want - steer))
            _advance(train, steer, step * way)
            out.add(train.x, train.y, train.heads, steer, speed, way, wait)
            wait = 0.0
            if any(abs(_wrap(a - b)) > math.radians(100) for a, b in zip(train.heads, train.heads[1:])):
                out.broken = True
                return out.close()
    return out.close()


# ---------------------------------------------------------------- 通った範囲
def thin(motion, step=0.2):
    """形を作るのに使う、間を抜いた番号。向きが大きく変わる所は細かくする"""
    keep, last = [0], 0
    for i in range(1, len(motion.x)):
        turn = np.max(np.abs((motion.heads[i] - motion.heads[last] + math.pi) % (2 * math.pi) - math.pi))
        straight = turn < 1e-4 and motion.way[i] == motion.way[last]
        far = motion.run[i] - motion.run[last]          # ゆるいカーブほど、間を広くする（ずれは 1 mm ほどまで）
        if far >= (5.0 if straight else min(5.0, max(step, 0.004 / max(turn, 1e-9)))) - 1e-9 or turn > math.radians(2) or motion.way[i] != motion.way[last]:
            keep.append(i)
            last = i
        elif turn >= 1e-4 and i - 1 > last and motion.run[i] - motion.run[last] > 3 * step:
            keep.append(i - 1)                      # まっすぐから曲がり始める所
            last = i - 1
    if keep[-1] != len(motion.x) - 1:
        keep.append(len(motion.x) - 1)
    return np.array(keep)


def hull(points):
    """凸包（左回り）"""
    pts = sorted(set(map(tuple, points.tolist() if hasattr(points, "tolist") else points)))
    if len(pts) < 3:
        return pts

    def _half(ps):
        out = []
        for p in ps:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]) <= 1e-12:
                out.pop()
            out.append(p)
        return out[:-1]

    return _half(pts) + _half(pts[::-1])


def sweep(motion, margin=0.0):
    """車体が通った範囲を、凸多角形の集まりで返す: [(多角形, 走った長さ, 車体の向き), ...]"""
    keep = thin(motion)
    out = []
    for box in motion.car.boxes(margin):
        shapes = motion.box(*box)[keep]
        if len(keep) == 1:
            out.append((hull(shapes[0]), 0.0, float(motion.heads[0, box[0]])))
        for a, b, i in zip(shapes, shapes[1:], keep):
            out.append((hull(np.vstack([a, b])), float(motion.run[i]), float(motion.heads[i, box[0]])))
    return out


def _planes(polys):
    """凸多角形の集まりを、半平面の表にする: (法線 (M, E, 2), 位置 (M, E), 範囲)"""
    most = max(len(p) for p in polys)
    normal, level = np.zeros((len(polys), most, 2)), np.full((len(polys), most), -1e9)
    box = np.zeros((len(polys), 4))
    for i, p in enumerate(polys):
        a = np.array(p)
        d = np.roll(a, -1, 0) - a
        size = np.hypot(d[:, 0], d[:, 1])
        ok = size > 1e-9
        n = np.stack([-d[ok, 1], d[ok, 0]], 1) / size[ok, None]         # 内側を向く
        normal[i, :len(n)], level[i, :len(n)] = n, (n * a[ok]).sum(1)
        box[i] = a[:, 0].min(), a[:, 1].min(), a[:, 0].max(), a[:, 1].max()
    return normal, level, box


def _inside(p, q, normal, level, grow):
    """線分 pq のうち、各多角形（grow だけ広げる）の中に入る区間 (始まり, 終わり)"""
    a = normal @ p - level + grow
    b = normal @ q - level + grow
    with np.errstate(divide="ignore", invalid="ignore"):
        cut = a / (a - b)
    low = np.where((a < 0) & (b >= 0), cut, 0.0).max(1)
    high = np.where((b < 0) & (a >= 0), cut, 1.0).min(1)
    high[((a < 0) & (b < 0)).any(1)] = -1.0
    return low, high


def _spans(p, q, normal, level):
    """_inside を、いくつもの線分 (S, 2) でまとめて計算する: 始まりと終わり (多角形の数, S)"""
    x, y, level = normal[:, :, :1], normal[:, :, 1:], level[:, :, None]
    a = x * p[:, 0] + y * p[:, 1] - level
    b = x * q[:, 0] + y * q[:, 1] - level
    with np.errstate(divide="ignore", invalid="ignore"):
        cut = a / (a - b)
    low = np.where((a < 0) & (b >= 0), cut, 0.0).max(1)
    high = np.where((b < 0) & (a >= 0), cut, 1.0).min(1)
    high[((a < 0) & (b < 0)).any(1)] = -1.0
    return low, high


def outline(polys):
    """凸多角形の集まりを1つに合わせた、外側（と穴）の線: [点の一覧, ...]"""
    polys = [p for p in polys if len(p) >= 3]
    if not polys:
        return []
    # まっすぐ走る所では、となりの形と辺がぴったり重なる。1つずつ 0.01 mm ほど違う大きさにして、重なりをほどく
    shift = np.random.default_rng(1).uniform(1e-6, 1e-5, len(polys))
    swollen = []
    for p, grow in zip(polys, shift):
        a = np.array(p)
        middle = a.mean(0)
        way = a - middle
        swollen.append([tuple(q) for q in a + way / np.hypot(way[:, 0], way[:, 1])[:, None] * grow])
    polys = swollen
    normal, level, box = _planes(polys)
    tiny = 1e-6
    pieces = []
    for i, poly in enumerate(polys):
        near = np.flatnonzero((box[:, 0] <= box[i, 2] + tiny) & (box[:, 2] >= box[i, 0] - tiny)
                              & (box[:, 1] <= box[i, 3] + tiny) & (box[:, 3] >= box[i, 1] - tiny))
        near = near[near != i]
        p = np.array(poly)
        q = np.roll(p, -1, 0)
        left = np.hypot(*(q - p).T) >= 1e-9
        p, q = p[left], q[left]
        # はじめに、走った順で前後の形と、とびとびに選んだ形だけと比べる。1つの形の中に全部入っている辺は、ここでほとんど除ける
        k = int(np.searchsorted(near, i))
        for part in (near[max(0, k - 12):k + 12], near[::max(1, len(near) // 40)], None):
            if part is None:                                # 残った辺の近くの形、すべてと比べる
                small, large = np.minimum(p, q).min(0) - tiny, np.maximum(p, q).max(0) + tiny
                part = near[(box[near, 0] <= large[0]) & (box[near, 2] >= small[0]) & (box[near, 1] <= large[1]) & (box[near, 3] >= small[1])]
            low, high = _spans(p, q, normal[part], level[part])
            left = ~((low <= 0) & (high >= 1)).any(0)
            p, q, low, high = p[left], q[left], low[:, left], high[:, left]
            if not len(p):
                break
        for n in range(len(p)):
            a, b = p[n], q[n]
            size = math.dist(a, b)
            some = high[:, n] > low[:, n]
            order = np.argsort(low[some, n], kind="stable")
            starts = np.append(low[some, n][order], 1.0)
            ends = np.maximum.accumulate(np.append(0.0, high[some, n][order]))      # ここまでは、ほかの形の中
            for m in np.flatnonzero((starts - ends) * size > 1e-9):
                pieces.append((a + (b - a) * ends[m], a + (b - a) * starts[m]))
    return _chain(pieces)


def _chain(pieces, reach=0.02):
    """線分を、端どうしがつながる順に並べて輪にする"""
    if not pieces:
        return []
    starts = np.array([a for a, _ in pieces])
    ends = np.array([b for _, b in pieces])
    free = np.ones(len(pieces), bool)
    loops = []
    for first in range(len(pieces)):
        if not free[first]:
            continue
        free[first] = False
        loop, now = [starts[first], ends[first]], first
        while True:
            gap = np.hypot(starts[:, 0] - ends[now, 0], starts[:, 1] - ends[now, 1])
            gap[~free] = 1e9
            nxt = int(np.argmin(gap))
            home = math.dist(ends[now], starts[first])
            if home <= min(gap[nxt], reach) or gap[nxt] > reach:
                break
            free[nxt] = False
            if gap[nxt] > 1e-5:
                loop.append(starts[nxt])
            loop.append(ends[nxt])
            now = nxt
        area = sum(p[0] * q[1] - p[1] * q[0] for p, q in zip(loop, loop[1:] + loop[:1])) / 2
        if len(loop) > 2 and abs(area) > 1e-3:
            loops.append(_tidy([(float(p[0]), float(p[1])) for p in loop]))
    return sorted((p for p in loops if len(p) > 2), key=lambda p: -abs(area_of(p)))


def area_of(loop):
    return sum(p[0] * q[1] - p[1] * q[0] for p, q in zip(loop, loop[1:] + loop[:1])) / 2


def _tidy(loop, near=0.002):
    """ほぼ一直線の点と、重なった点を除く（ずれは 2 mm まで）"""
    if math.dist(loop[0], loop[-1]) < 1e-4:
        loop = loop[:-1]
    far = max(range(len(loop)), key=lambda i: math.dist(loop[0], loop[i]))
    return _simplify(loop[:far + 1], near)[:-1] + _simplify(loop[far:] + loop[:1], near)[:-1]


def _simplify(points, near):
    """折れ線の点を減らす（ずれは near まで）"""
    if len(points) < 3:
        return list(points)
    pts = np.array(points, float)
    keep = np.zeros(len(pts), bool)
    keep[[0, -1]] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        d = pts[b] - pts[a]
        size = math.hypot(*d)
        rest = pts[a + 1:b] - pts[a]
        off = np.abs(rest[:, 0] * d[1] - rest[:, 1] * d[0]) / size if size > 1e-9 else np.hypot(rest[:, 0], rest[:, 1])
        k = int(np.argmax(off))
        if off[k] > near:
            keep[a + 1 + k] = True
            stack += [(a, a + 1 + k), (a + 1 + k, b)]
    return [points[i] for i in np.flatnonzero(keep)]


# ---------------------------------------------------------------- 測る
def wheel_tracks(motion):
    """車輪の通り道: [(前輪か, 何両目か, 左右 (1 左, -1 右), 点の並び), ...]"""
    out = []
    for n, unit in enumerate(motion.car.units):
        half = (motion.car.track if n == 0 else max(unit["width"] - 0.35, unit["width"] * 0.8)) / 2
        for ahead in unit["axles"]:
            for side in (1, -1):
                out.append((n == 0 and ahead == motion.car.arm, n, side, motion.spot(n, ahead, side * half)))
    return out


def _gap_to_line(points, line):
    """各点から、折れ線までの一番短い距離"""
    a, d = line[:-1], np.diff(line, axis=0)
    size = np.maximum((d ** 2).sum(1), 1e-18)
    out = np.empty(len(points))
    middle, half = a + d / 2, np.sqrt(size) / 2
    for i in range(0, len(points), 40):
        part = points[i:i + 40]
        center = part.mean(0)
        reach = np.sqrt(((part - center) ** 2).sum(1)).max()
        far = np.sqrt(((middle - center) ** 2).sum(1))
        near = far - half <= far.min() + 2 * reach + 1e-9          # 遠すぎて、一番近くにはなれない線を先に除く
        r = part[:, None, :] - a[None, near]
        t = np.clip((r * d[None, near]).sum(2) / size[near], 0, 1)
        out[i:i + 40] = np.sqrt(((r - t[..., None] * d[None, near]) ** 2).sum(2)).min(1)
    return out


def steering_rate(motion):
    """線のとおりに走るのに必要な、ハンドルを切る速さ（前輪の角度で rad/s）"""
    ds, dv = np.diff(motion.run), np.abs(np.diff(motion.steer))
    ok = ds > 1e-6
    rate = dv[ok] / ds[ok] * motion.speed[1:][ok]
    if len(rate) > 6:                           # 1点だけのとびは、線を点に分けたためなので、ならして見る
        rate = np.convolve(rate, np.ones(5) / 5, "same")
    return float(rate.max()) if len(rate) else 0.0


def measure(motion, polys, guide):
    """軌跡のまとめ。guide = 走る線（なければ前輪の中心の通り道）"""
    car = motion.car
    front = motion.spot(0, car.arm, 0.0)
    lateral = {}
    # 占有幅: 前輪の中心の通り道に直角な線の上で、車体が通った幅
    normal, level, _ = _planes([p[0] for p in polys])
    runs, faces = np.array([p[1] for p in polys]), np.array([p[2] for p in polys])
    long = car.length + sum(car.spec["load"][:2]) + 3.0
    widest, spot, table = 0.0, None, []
    marks = np.flatnonzero(np.diff(np.floor(motion.run / 0.5), prepend=-1.0) > 0)
    for i in marks:
        ahead = front[min(i + 1, len(front) - 1)] - front[max(i - 1, 0)]
        size = math.hypot(*ahead)
        if size < 1e-6:
            continue
        side = np.array([-ahead[1], ahead[0]]) / size
        way = math.atan2(ahead[1], ahead[0]) + (math.pi if motion.way[i] < 0 else 0.0)
        near = (np.abs(runs - motion.run[i]) <= long) & (np.cos(faces - way) > 0.17)     # 向きの大きく違う所は、別の場所とみなす
        p, q = front[i] - side * 30, front[i] + side * 30
        low, high = _inside(p, q, normal[near], level[near], 0.0)
        ok = high > low
        if not ok.any():
            continue
        a = b = 0.5                                         # 前輪の中心から、途切れずに続く範囲
        for s, e in sorted(zip(low[ok], high[ok])):
            if s <= b + 0.002 and e >= a:
                a, b = min(a, s), max(b, e)
        left, right = float(b * 60 - 30), float(30 - a * 60)
        table.append((int(i), left, right))
        if left + right > widest:
            widest, spot = left + right, front[i]
    lateral["width"], lateral["width_at"], lateral["sides"] = widest, spot, table
    # 内輪差: 前輪の通り道と、一番後ろの車輪の通り道のずれ
    tracks = wheel_tracks(motion)
    last = max(n for _, n, _, _ in tracks)
    worst = 0.0
    keep = slice(None, None, 3)
    for side in (1, -1):
        a = next(p for f, _, s, p in tracks if f and s == side)
        b = [p for f, n, s, p in tracks if not f and n == last and s == side][-1]
        # 走り始めと終わりは、比べる相手がないので除く
        inside = (motion.run > 0.02) & (motion.run < motion.run[-1] - car.length)
        pts = a[inside][keep]
        if len(pts):
            worst = max(worst, float(_gap_to_line(pts, b).max()))
    lateral["offtrack"] = worst
    # 後ろの角の振り出し: 曲がる向きと反対へ、まっすぐ走るときの車体の横から出る量
    swing = 0.0
    line = np.array(guide, float)
    if len(line) > 1 and (motion.way > 0).all():
        i, back, _, half = car.boxes()[-1]
        for side in (1, -1):
            corner = motion.spot(i, back, side * half)[keep]
            near = np.searchsorted(motion.run, np.maximum(motion.run[keep] - car.length * 1.2, 0.0))
            for n, (p, k) in enumerate(zip(corner, near)):
                part = front[k:n * 3 + 1:3]
                if len(part) < 2:
                    continue
                net = _wrap(motion.heads[n * 3, 0] - motion.heads[k, 0])
                if side * net > -0.01:                      # 曲がる向きの外側だけを見る
                    continue
                d = part - p
                j = int(np.argmin((d ** 2).sum(1)))
                if 0 < j < len(part) - 1:
                    t = part[j + 1] - part[j - 1]
                    out = (t[0] * -d[j][1] - t[1] * -d[j][0]) / math.hypot(*t) * side
                    swing = max(swing, float(out) - half)
    lateral["swing"] = swing
    lateral["steer"] = float(np.abs(motion.steer).max())
    lateral["over"] = np.abs(motion.steer) > car.lock * 1.002 + 1e-6
    lateral["fold"] = float(np.abs(motion.fold()).max()) if len(car.units) > 1 else 0.0
    curve = np.abs(np.tan(np.clip(motion.steer, -1.5, 1.5))) / car.arm
    lateral["radius"] = float(1 / curve.max()) if curve.max() > 1e-6 else math.inf
    lateral["side_g"] = float((motion.speed ** 2 * curve).max() / 9.81)
    lateral["rate"] = steering_rate(motion)
    lateral["length"], lateral["time"] = float(motion.run[-1]), float(motion.time[-1])
    return lateral


def clearance(polys, lines):
    """障害物の線までの一番短い距離と、ぶつかる所。lines = [点の並び, ...]
    戻り値: (距離, 車体側の点, 障害物側の点, [ぶつかる多角形の番号, ...])"""
    segs = [(a[:2], b[:2]) for line in lines for a, b in zip(line, line[1:]) if math.dist(a[:2], b[:2]) > 1e-9]
    if not segs or not polys:
        return None
    a, b = np.array([s[0] for s in segs], float), np.array([s[1] for s in segs], float)
    shapes = [p[0] for p in polys]
    normal, level, box = _planes(shapes)
    hits, best = set(), (math.inf, None, None)
    for p, q in zip(a, b):
        near = np.flatnonzero((box[:, 0] <= max(p[0], q[0])) & (box[:, 2] >= min(p[0], q[0]))
                              & (box[:, 1] <= max(p[1], q[1])) & (box[:, 3] >= min(p[1], q[1])))
        if len(near):
            low, high = _inside(p, q, normal[near], level[near], -1e-6)
            hits.update(int(i) for i in near[high >= low])
    if hits:
        return 0.0, None, None, sorted(hits)
    ea = np.array([p for s in shapes for p in s])
    eb = np.array([p for s in shapes for p in s[1:] + s[:1]])

    def _closest(points, start, end, swap):
        nonlocal best
        d = end - start
        size = np.maximum((d ** 2).sum(1), 1e-18)
        for i in range(0, len(points), 100):
            part = points[i:i + 100]
            r = part[:, None] - start[None]
            t = np.clip((r * d[None]).sum(2) / size, 0, 1)
            foot = start[None] + t[..., None] * d[None]
            far = ((part[:, None] - foot) ** 2).sum(2)
            m = int(np.argmin(far))
            j, k = divmod(m, far.shape[1])
            value = math.sqrt(far[j, k])
            if value < best[0]:
                pair = (tuple(part[j]), tuple(foot[j, k]))
                best = (value,) + (pair[::-1] if swap else pair)

    _closest(np.vstack([a, b[-1:], b]), ea, eb, True)       # 障害物の点から、車体の辺へ
    _closest(ea, a, b, False)                               # 車体の角から、障害物の辺へ
    return best + ([],)


def frames(motion, pitch):
    """pitch m ごとに車を描く番号（始まりと終わりを含む）"""
    total = motion.run[-1]
    places = [0.0]
    while places[-1] + pitch < total - pitch * 0.3:
        places.append(places[-1] + pitch)
    return [int(np.searchsorted(motion.run, s)) for s in places] + [len(motion.x) - 1]

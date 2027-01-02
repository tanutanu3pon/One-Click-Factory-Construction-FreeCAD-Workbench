# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/FoodKit.py
"""野菜とフルーツに共通の部品: ふくらみのある形、曲がった形、葉、へた、茎"""
import math

import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
import Core.RoadKit as Road
import Core.Twist as Twist
from Core.MakeKit import t, vec

GREEN, LEAF, STEM = (0.36, 0.62, 0.24), (0.24, 0.50, 0.20), (0.45, 0.36, 0.20)


def spun(points):
    """(半径, 高さ) の点をなめらかに通る線を、軸のまわりに回した形。始めと終わりは、軸の上の点"""
    return Lathe.turned([("line", points[0]), ("curve", list(points[1:]))])


def lobed(rows, wave, n=36):
    """高さごとの輪を重ねた形。rows = [(z, 半径), ...]、wave(角度, 何番目の割合) = 半径にかける値"""
    rings, areas = [], []
    for i, (z, r) in enumerate(rows):
        u = i / (len(rows) - 1)
        ring = [vec(r * wave(2 * math.pi * j / n, u) * math.cos(2 * math.pi * j / n), r * wave(2 * math.pi * j / n, u) * math.sin(2 * math.pi * j / n), z) for j in range(n)]
        rings.append(ring)
        areas.append(Twist.area(ring))
    want = sum((a + b) / 2 * (q[0] - p[0]) for a, b, p, q in zip(areas, areas[1:], rows, rows[1:]))
    return Twist.twisted(rings, want)


def along(path, n=12, corner=0.0):
    """折れ線に沿って、太さの変わる丸い形。path = [(x, z, 半径), ...]（y = 0 の面の中で曲がる）"""
    rings, size = [], 0.0
    for i, (x, z, r) in enumerate(path):
        (ax, az, _a), (bx, bz, _b) = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
        q = math.hypot(bx - ax, bz - az)
        nx, nz = (bz - az) / q, -(bx - ax) / q       # 道の向きと直角（面の中）
        rings.append([vec(x + r * math.cos(a) * nx, r * math.sin(a), z + r * math.cos(a) * nz) for a in (2 * math.pi * (j + corner) / n for j in range(n))])
    for a, b in zip(path, path[1:]):
        size += math.hypot(b[0] - a[0], b[1] - a[1]) * (a[2] ** 2 + a[2] * b[2] + b[2] ** 2) / 3 * n / 2 * math.sin(2 * math.pi / n)
    return Twist.twisted(rings, size)


def leaf(long_, wide, thick=1.2, tilt=0.0, turn=0.0, at=(0, 0, 0)):
    """葉1枚。根元が at、turn の向きへ、tilt だけ上へ向く"""
    ring = [(0, -0.06 * wide), (0.22 * long_, -0.38 * wide), (0.45 * long_, -0.5 * wide), (0.72 * long_, -0.34 * wide), (long_, 0), (0.72 * long_, 0.34 * wide), (0.45 * long_, 0.5 * wide), (0.22 * long_, 0.38 * wide), (0, 0.06 * wide)]
    return put(Kit.plate(ring, thick, -thick / 2), tilt, turn, at)


def put(shape, tilt, turn, at):
    shape.rotate(vec(0, 0, 0), vec(0, 1, 0), -tilt)
    shape.rotate(vec(0, 0, 0), vec(0, 0, 1), turn)
    shape.translate(vec(*at))
    return shape


def crown(n, long_, wide, thick, tilt, z, r0=0.0, turn=0.0):
    """へた: とがった葉を n 枚、輪にならべる"""
    out = []
    for i in range(n):
        ring = [(0, -wide / 2), (long_ * 0.5, -wide * 0.42), (long_, 0), (long_ * 0.5, wide * 0.42), (0, wide / 2)]
        a = 360.0 * i / n + turn
        out.append(put(Kit.plate(ring, thick, 0), tilt, a, (r0 * math.cos(math.radians(a)), r0 * math.sin(math.radians(a)), z)))
    return out


def stem(points, d):
    """曲がった茎"""
    return Road.rod([tuple(p) for p in points], d)


def tone(c):
    return tuple(int(255 * q) for q in c)


class FoodDialog(Kit.KitDialog):
    """種類を選んで、大きさと個数を決める画面。KINDS = [(日本語, 英語, 普通の大きさ mm, 作る関数, 下絵の関数), ...]"""
    PICTURE = (360, 320)
    KINDS = ()

    def setup(self, heading):
        self.combo_kind = self.combo(heading, [t(k[0], k[1]) for k in self.KINDS])
        self.spin_size = self.spin(t("大きさ（長いほう）:", "Size (longest side):"), self.KINDS[0][2], 8, 600, 5)
        self.spin_nx = self.whole(t("個数:", "Quantity:"), 1, 1, 20)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        self.spin_size.setValue(self.KINDS[self.combo_kind.currentIndex()][2])
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "size": self.spin_size.value(), "count": self.spin_nx.value()}

    def status(self):
        v = self.values()
        k = self.KINDS[v["kind"]]
        lines = ["<b>" + t(f"{k[0]} {v['size']:g} mm、{v['count']} 個", f"{k[1]}, {v['size']:g} mm, {v['count']} pcs") + "</b>", t(f"本物は、およそ {k[2]:g} mm です。", f"The real one is about {k[2]:g} mm.")]
        notes = [t("飾りやおままごとの模型です。小さく作るときは、子どもが口に入れないように気をつけてください。", "A model for display or play. Keep small ones away from toddlers who may swallow them.")]
        if v["size"] < 40:
            notes.append(t("小さいと、へたや葉が薄くて印刷できないことがあります。", "At this size, leaves and stems may be too thin to print."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        rows = self.KINDS[v["kind"]][4](100.0)
        every = [p for ring, _c in rows for p in ring]
        place, _k = Kit.fit([(min(p[0] for p in every), min(p[1] for p in every)), (max(p[0] for p in every), max(p[1] for p in every))], width, height, 24)
        for ring, color in rows:
            Kit.polygon(painter, place, ring, tone(color))


def build(kinds, v):
    """count 個を、重ならないように並べる"""
    rows = kinds[v["kind"]][3](v["size"])
    low = min(r[2].BoundBox.ZMin for r in rows)
    x0, x1 = min(r[2].BoundBox.XMin for r in rows), max(r[2].BoundBox.XMax for r in rows)
    y0, y1 = min(r[2].BoundBox.YMin for r in rows), max(r[2].BoundBox.YMax for r in rows)
    side = int(math.ceil(math.sqrt(v["count"])))
    out = []
    for i in range(v["count"]):
        at = vec((i % side) * (x1 - x0) * 1.08, (i // side) * (y1 - y0) * 1.08, -low)
        out += [(r[0], r[1], r[2].translated(at)) + tuple(r[3:]) for r in rows]
    return out


def mirror(points, n=6):
    """右半分の (半径, 高さ) の点をなめらかにつないで、左右そろった輪郭にする"""
    fine, last = [], len(points) - 1
    for i in range(last):
        a, b, c, d = points[max(i - 1, 0)], points[i], points[i + 1], points[min(i + 2, last)]
        for j in range(n):
            u = j / n
            fine.append(tuple(0.5 * (2 * q + (r - p) * u + (2 * p - 5 * q + 4 * r - w) * u * u + (3 * q - p - 3 * r + w) * u ** 3) for p, q, r, w in zip(a, b, c, d)))
    fine.append(points[-1])
    return fine + [(-x, z) for x, z in fine[::-1]]

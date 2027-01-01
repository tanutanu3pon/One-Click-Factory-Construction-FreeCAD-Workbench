# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/ArrayPlan.py
"""配列複写の位置の計算。戻り値は [(動かす x, y, z, 回す角度), ...]。角度は度で、base を中心に回してから動かす"""
import math

import Part


def grid(cols, rows, levels, dx, dy, dz, angle=0.0, stagger=False):
    """格子状。先頭は元の位置"""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    out = []
    for k in range(levels):
        for j in range(rows):
            for i in range(cols):
                x, y = i * dx + (dx / 2 if stagger and j % 2 else 0.0), j * dy
                out.append((x * c - y * s, x * s + y * c, k * dz, 0.0))
    return out


def polar(base, center, count, fill=360.0, rings=1, gap=0.0, more=False, turn=True):
    """同心円状。base は元の物の位置。外へ rings 本の輪を、gap の間かくで並べる。先頭は元の位置"""
    rx, ry = base[0] - center[0], base[1] - center[1]
    r, first = math.hypot(rx, ry), math.atan2(ry, rx)
    full = abs(abs(fill) - 360.0) < 1e-9
    out = []
    for k in range(rings):
        R = r + k * gap
        n = max(1, round(count * R / r)) if more and r > 1e-9 else count
        for i in range(n):
            step = fill * i / (n if full else max(n - 1, 1))
            a = first + math.radians(step)
            out.append((center[0] + R * math.cos(a) - base[0], center[1] + R * math.sin(a) - base[1], 0.0, step if turn else 0.0))
    return out


class Path:
    """線に沿った道のりから、点と向きを求める"""
    def __init__(self, edges):
        self.parts, self.size = [], 0.0              # (線, 逆向きか, 始まりの道のり, 長さ)
        ends = [(e.valueAt(e.ParameterRange[0]), e.valueAt(e.ParameterRange[1])) for e in edges]
        now = None
        if len(edges) > 1:                           # 次の線につながるほうを、終わりにする
            a, b = ends[0]
            now = b if min((a - p).Length for p in ends[1]) < min((b - p).Length for p in ends[1]) else a
        for edge, (a, b) in zip(edges, ends):
            back = now is not None and (b - now).Length < (a - now).Length
            now = a if back else b
            self.parts.append((edge, back, self.size, edge.Length))
            self.size += edge.Length
        first = ends[0][1] if self.parts[0][1] else ends[0][0]
        self.closed = (first - now).Length < 1e-4 * max(self.size, 1e-9)

    def at(self, s):
        """(点, 進む向きの角度（度）)"""
        s = min(max(s, 0.0), self.size)
        edge, back, start, size = next((p for p in self.parts if s <= p[2] + p[3] + 1e-9), self.parts[-1])
        t = min(max(s - start, 0.0), size)
        u = edge.getParameterByLength(size - t if back else t)
        d = edge.tangentAt(u)
        if back:
            d = d * -1
        return edge.valueAt(u), math.degrees(math.atan2(d.y, d.x))


def paths(edges):
    """ばらばらの線を、つながったものごとにまとめる"""
    return [Path(group) for group in Part.sortEdges(edges)]


def along(path, base, by_count, count, pitch, start=0.0, align=True, extra=0.0):
    """線に沿って並べる。個数なら両端まで等しく、間かくなら始まりから順に置く"""
    size = path.size - (0.0 if path.closed else start)
    shift = start if not path.closed else start % max(path.size, 1e-9)
    if by_count:
        step = path.size / count if path.closed else size / max(count - 1, 1)
        stops = [shift + step * i for i in range(count)]
    else:
        n = int(size / pitch + 1e-6) + 1
        if path.closed and n > 1 and size - (n - 1) * pitch < 0.5 * pitch * 1e-3:
            n -= 1                                   # ちょうど1周すると、始まりと重なる
        stops = [shift + pitch * i for i in range(n)]
    out = []
    for s in stops:
        p, a = path.at(s % path.size if path.closed else s)
        out.append((p.x - base[0], p.y - base[1], p.z - base[2], (a if align else 0.0) + extra))
    return out

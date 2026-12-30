# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/OffsetPath.py
"""つながった線の平行線（オフセット）を計算する（FreeCAD がなくても動く）

考え方: 線ごとに平行線を作って角をつなぎ、「元の線から指定の寸法より近い所」をすべて取り除く。
きつい角やヘアピンで線がぶつかっても、残るのは必ず指定の寸法だけ離れた線になる"""
import math

import numpy as np

import Core.LineWork as LineWork

FULL = LineWork.FULL


def three_points(a, b, c):
    """3点を通る円弧 (a から b を通って c)。戻り値: ("arc", 中身, 逆向きか)。まっすぐなら None"""
    ax, ay, bx, by, cx, cy = a + b + c
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return None
    p, q, r = ax * ax + ay * ay, bx * bx + by * by, cx * cx + cy * cy
    x = (p * (by - cy) + q * (cy - ay) + r * (ay - by)) / d
    y = (p * (cx - bx) + q * (ax - cx) + r * (bx - ax)) / d
    s, m, e = (math.atan2(v - y, u - x) for u, v in (a, b, c))
    radius = math.dist((x, y), a)
    if (m - s) % FULL < (e - s) % FULL:
        return "arc", (x, y, radius, radius, 0.0, s, (e - s) % FULL), False
    return "arc", (x, y, radius, radius, 0.0, e, (s - e) % FULL), True


class Path:
    """直線と円弧だけでできた1本の線。segments は進む順の [(種類, 中身, 逆向きか), ...]"""

    def __init__(self, chain, closed, gap=0.01):
        parts = LineWork.unfold(chain)
        spots = LineWork.fit_joints(parts, closed and len(parts) > 1, gap)
        self.closed, self.segments = closed, []
        for (kind, v, back), (start, stop) in zip(parts, spots):
            start, stop = tuple(start), tuple(stop)
            if kind == "arc" and v[2] - v[3] < v[2] * 1e-9:
                a, b = LineWork.chain_ends([(kind, v, back)])
                if math.dist(a, start) < 1e-9 and math.dist(b, stop) < 1e-9:
                    self.segments.append((kind, tuple(v[:5]) + (v[5], v[6]), back))
                    continue
                made = three_points(start, LineWork.arc_at(v, v[5] + v[6] / 2), stop)
                if made:
                    self.segments.append(made)
                    continue
            if kind == "line" or kind == "arc" and v[2] - v[3] < v[2] * 1e-9:
                self._line(start, stop)
                continue
            points = ([LineWork.arc_at(v, v[5] + v[6] * i / 180) for i in range(181)] if kind == "arc"
                      else [tuple(p) for p in v])       # 楕円・自由曲線は、細かい直線にする
            points = points[::-1] if back else points
            for a, b in zip([start] + points[1:-1], points[1:-1] + [stop]):
                self._line(a, b)
        self._prepare()

    def _line(self, a, b):
        if math.dist(a, b) > 1e-9:
            self.segments.append(("line", tuple(a) + tuple(b), False))

    def _prepare(self):
        lines = [v for kind, v, _ in self.segments if kind == "line"]
        arcs = [v for kind, v, _ in self.segments if kind == "arc"]
        self.lines, self.arcs = np.array(lines, dtype=float).reshape(-1, 4), np.array(arcs, dtype=float).reshape(-1, 7)

    def away(self, x, y):
        """点から線までの、いちばん近い距離"""
        best = math.inf
        if len(self.lines):
            s = self.lines
            dx, dy = s[:, 2] - s[:, 0], s[:, 3] - s[:, 1]
            t = np.clip(((x - s[:, 0]) * dx + (y - s[:, 1]) * dy) / (dx * dx + dy * dy), 0, 1)
            best = float(np.hypot(s[:, 0] + dx * t - x, s[:, 1] + dy * t - y).min())
        if len(self.arcs):
            a = self.arcs
            rx, ry = x - a[:, 0], y - a[:, 1]
            inside = (np.arctan2(ry, rx) - a[:, 5]) % FULL <= a[:, 6]
            ring = np.abs(np.hypot(rx, ry) - a[:, 2])
            tips = [np.hypot(a[:, 0] + a[:, 2] * np.cos(t) - x, a[:, 1] + a[:, 2] * np.sin(t) - y)
                    for t in (a[:, 5], a[:, 5] + a[:, 6])]
            best = min(best, float(np.where(inside, ring, np.minimum(*tips)).min()))
        return best

    def corners(self):
        """つなぎ目 (前の線の番号, 次の線の番号)"""
        n = len(self.segments)
        if n == 1:
            return []
        return [(i, (i + 1) % n) for i in range(n if self.closed else n - 1)]

    def tip(self, i, last):
        return LineWork.chain_ends([self.segments[i]])[1 if last else 0]

    def heading(self, i, last):
        """i 番の線の、始まり（last なら終わり）での進む向き"""
        kind, v, back = self.segments[i]
        if kind == "line":
            size = math.dist(v[:2], v[2:])
            return (v[2] - v[0]) / size, (v[3] - v[1]) / size
        t = v[5] + v[6] if last != back else v[5]
        k = -1.0 if back else 1.0
        return -math.sin(t) * k, math.cos(t) * k


def _parallel(segment, d):
    """1本の線の、進む向きの左へ d ずらした線。円弧がつぶれるときは None"""
    kind, v, back = segment
    if kind == "line":
        size = math.dist(v[:2], v[2:])
        nx, ny = -(v[3] - v[1]) / size * d, (v[2] - v[0]) / size * d
        return "line", (v[0] + nx, v[1] + ny, v[2] + nx, v[3] + ny), back
    r = v[2] + d if back else v[2] - d
    return ("arc", (v[0], v[1], r, r) + tuple(v[4:]), back) if r > 1e-6 else None


def _raw(path, d, corner):
    """片側の平行線（ぶつかった所を取り除く前）。戻り値: ([(線, 元の線から離れる向き), ...], とがった角の四角形の一覧)"""
    side, wide = (1.0 if d > 0 else -1.0), abs(d)
    lines = [_parallel(s, d) for s in path.segments]
    extra, kites = [], []
    for i, j in path.corners():
        a, b, p = path.heading(i, True), path.heading(j, False), path.tip(i, True)
        turn = math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])
        if abs(turn) < 1e-9:
            continue
        if turn * side > 0 and math.pi - abs(turn) > 1e-9:      # 内側の角では、平行線どうしが交わる
            back = wide * math.tan(abs(turn) / 2)
            pair = [path.segments[n][1] for n in (i, j) if path.segments[n][0] == "line"]
            if abs(turn) < 0.09 and len(pair) == 2 and all(math.dist(v[:2], v[2:]) > 2.01 * back for v in pair):
                # 曲線を細かく分けた所のごく浅い角は、交点がぼやけるので、先に合わせておく
                meet = p[0] - a[1] * d - a[0] * back, p[1] + a[0] * d - a[1] * back
                lines[i] = "line", lines[i][1][:2] + meet, False
                lines[j] = "line", meet + lines[j][1][2:], False
            continue
        start = p[0] - a[1] * d, p[1] + a[0] * d
        stop = p[0] - b[1] * d, p[1] + b[0] * d
        half = abs(turn) / 2
        sharp = corner == "sharp" and 1 / max(math.cos(half), 1e-9) <= 4.0      # とがりすぎる角は、丸くする
        if sharp or abs(turn) < 0.09:
            reach = wide * math.tan(half)
            meet = start[0] + a[0] * reach, start[1] + a[1] * reach
            kites.append((p, start, meet, stop) if side < 0 else (p, stop, meet, start))
            for n, last, near, way in ((i, True, start, a), (j, False, stop, b)):
                line = lines[n]
                if line is not None and line[0] == "line":      # 直線は、角までそのまま延ばす
                    v = line[1]
                    lines[n] = "line", (v[:2] + meet if last else meet + v[2:]), line[2]
                else:
                    piece = near + meet if last else meet + near
                    extra.append((("line", piece, False), (-way[1] * side, way[0] * side)))
        else:
            first, last = (start, stop) if turn > 0 else (stop, start)      # 角のまわりを、外側から回る
            s, e = (math.atan2(q[1] - p[1], q[0] - p[0]) for q in (first, last))
            extra.append((("arc", (p[0], p[1], wide, wide, 0.0, s, (e - s) % FULL), False), p))
    out = []
    for segment, line in zip(path.segments, lines):
        if line is None:
            continue
        kind, v, back = segment
        if kind == "line":
            size = math.dist(v[:2], v[2:])
            out.append((line, (-(v[3] - v[1]) / size * side, (v[2] - v[0]) / size * side)))
        else:                                       # 円弧は、中心から離れる向きか近づく向き
            out.append((line, (v[0], v[1], 1.0 if (side < 0) != back else -1.0)))
    return out + extra, kites


def _outward(way, x, y):
    """元の線から離れる向き（長さ1）"""
    if len(way) == 2 and abs(math.hypot(*way) - 1) < 1e-9 and not isinstance(way, _Center):
        return way
    k = way[2] if len(way) == 3 else 1.0
    size = math.dist((x, y), way[:2]) or 1.0
    return (x - way[0]) / size * k, (y - way[1]) / size * k


class _Center(tuple):
    """角の丸みの中心"""


def _covered(corner, edge, x, y):
    """点が、ほかのとがった角の中に入っているか（角の点は左回り）"""
    if not len(corner):
        return False
    left = edge[:, :, 0] * (y - corner[:, :, 1]) - edge[:, :, 1] * (x - corner[:, :, 0])
    return bool((left > 0).all(axis=1).any())


def _box(kind, v):
    if kind == "line":
        return min(v[0], v[2]), min(v[1], v[3]), max(v[0], v[2]), max(v[1], v[3])
    return v[0] - v[2], v[1] - v[2], v[0] + v[2], v[1] + v[2]


def _cut(v, kind, a, b):
    if kind == "line":
        return LineWork.spot(kind, v, a) + LineWork.spot(kind, v, b)
    return tuple(v[:5]) + (v[5] + a, b - a)


def _clean(path, pieces, wide, kites):
    """元の線に近すぎる所を取り除く。戻り値: [(種類, 中身), ...]"""
    walls = [s[:2] for d in (wide, -wide) for s in (_parallel(g, d) for g in path.segments) if s]
    knots = {path.tip(i, last) for i in range(len(path.segments)) for last in (False, True)}
    if not (path.closed and len(path.segments) == 1):
        walls += [("arc", (x, y, wide, wide, 0.0, 0.0, FULL)) for x, y in knots]
    walls += [("line", a + b) for k in kites for a, b in ((k[1], k[2]), (k[2], k[3]))]
    corner = np.array(kites, dtype=float).reshape(-1, 4, 2)
    edge = np.roll(corner, -1, axis=1) - corner
    boxes = np.array([_box(*w) for w in walls], dtype=float).reshape(-1, 4)
    step = max(1e-4, wide * 1e-5)
    out = []
    for (kind, v, _), way in pieces:
        long = math.dist(v[:2], v[2:]) if kind == "line" else v[2] * v[6]
        if long < 1e-7:
            continue
        end, loop = LineWork.span(kind, v), LineWork.is_loop(kind, v)
        a, b, c, d = _box(kind, v)
        near = (boxes[:, 0] <= c + 1e-6) & (boxes[:, 2] >= a - 1e-6) & (boxes[:, 1] <= d + 1e-6) & (boxes[:, 3] >= b - 1e-6)
        cuts = [0.0, end]
        for n in np.nonzero(near)[0]:
            cuts += [LineWork.where(kind, v, *p) for p in LineWork.crossings((kind, v), walls[n])]
        slack = 1e-7 / long * end
        cuts = sorted(t for t in cuts if 0 <= t <= end)
        cuts = [t for i, t in enumerate(cuts) if i == 0 or t - cuts[i - 1] > slack]
        cuts[-1] = end
        keep = []
        for s, e in zip(cuts, cuts[1:]):
            x, y = LineWork.spot(kind, v, (s + e) / 2)
            nx, ny = _outward(way, x, y)
            # 少し外へ動いたとき、その分だけ離れるなら本物。挟まれた所では、反対側の線に近づいてしまう
            px, py = x + nx * step, y + ny * step
            if path.away(px, py) >= wide + step * 0.999 and not _covered(corner, edge, px, py):
                if keep and abs(keep[-1][1] - s) < 1e-12:
                    keep[-1][1] = e
                else:
                    keep.append([s, e])
        if loop and len(keep) > 1 and keep[0][0] <= slack and keep[-1][1] >= end - slack:
            keep[0][0] = keep.pop()[0] - end        # 円の継ぎ目をまたぐ所を、1つにまとめる
        out += [(kind, _cut(v, kind, s, e)) for s, e in keep if (e - s) / end * long > 1e-6]
    return out


def _tips(path):
    """開いた線の両端 [(点, 外へ向かう向き), ...]"""
    a, b = path.heading(0, False), path.heading(len(path.segments) - 1, True)
    return [(path.tip(0, False), (-a[0], -a[1])), (path.tip(len(path.segments) - 1, True), b)]


def offset(path, distance, both=False, corner="sharp", cap="open"):
    """平行線を求める。distance は進む向きの左がプラス。
    corner: "sharp"（角のまま）/ "round"（丸く）、cap: "open" / "flat" / "round"（両側のとき、両端を閉じる）
    戻り値: [(LineWork.join と同じ形の線, 輪になっているか), ...]"""
    wide = abs(distance)
    if wide < 1e-9:
        return []
    pieces, kites = [], []
    for d in ((wide, -wide) if both else (distance,)):
        more, tops = _raw(path, d, corner)
        pieces += more
        kites += tops
    pieces = [(line, _Center(way) if len(way) == 2 and line[0] == "arc" else way) for line, way in pieces]
    closing = both and cap != "open" and not path.closed
    if closing and cap == "round":
        for p, way in _tips(path):
            a = math.atan2(way[1], way[0])
            pieces.append((("arc", (p[0], p[1], wide, wide, 0.0, a - math.pi / 2, math.pi), False), _Center(p)))
    found = _clean(path, pieces, wide, kites)
    if closing and cap == "flat":
        ends = [q for kind, v in found for q in (LineWork.ends(kind, v) or ())]
        for p, way in _tips(path):
            a, b = ((p[0] - way[1] * k, p[1] + way[0] * k) for k in (wide, -wide))
            if all(any(math.dist(q, c) < 1e-4 for q in ends) for c in (a, b)):      # 端の角が残っているときだけ閉じる
                found.append(("line", a + b))
    found, _ = LineWork.drop_copies(found)
    chains = LineWork.join(found, max(1e-3, wide * 1e-4))
    if closing and cap == "flat":                   # 折り返しの間が埋まったとき、並んだ2つの端をまとめて、まっすぐ閉じる
        for n, (chain, closed) in enumerate(chains):
            a, b = LineWork.chain_ends(chain)
            size = math.dist(a, b)
            if not closed and size > 1e-6 and all(
                    abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / size < 1e-2 for p, _ in _tips(path)):
                chains[n] = chain + [("line", tuple(b) + tuple(a), False)], True
    return chains

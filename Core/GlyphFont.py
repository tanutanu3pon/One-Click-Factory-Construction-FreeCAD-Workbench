# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/GlyphFont.py
"""フォント（.ttf）から文字の輪郭を読む（追加のライブラリは使わない）

看板の文字を、画面・立体・印刷用のファイルで同じ形にするために使う。
"""
import math
import os
import struct

_FONTS = {}


class GlyphFont:
    """1つのフォント。長さは、文字の大きさを 1 とした値で返す"""
    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = f.read()
        base = struct.unpack(">L", self.data[12:16])[0] if self.data[:4] == b"ttcf" else 0                     # .ttc は、はじめの書体を使う
        count = struct.unpack(">H", self.data[base + 4:base + 6])[0]
        self.table = {}
        for i in range(count):
            tag, _, start, size = struct.unpack(">4sLLL", self.data[base + 12 + 16 * i:base + 28 + 16 * i])
            self.table[tag.decode("latin1")] = (start, size)
        head = self.table["head"][0]
        self.em = struct.unpack(">H", self.data[head + 18:head + 20])[0]
        wide = struct.unpack(">h", self.data[head + 50:head + 52])[0]
        self.glyphs = struct.unpack(">H", self.data[self.table["maxp"][0] + 4:self.table["maxp"][0] + 6])[0]
        start = self.table["loca"][0]
        if wide:
            self.loca = struct.unpack(f">{self.glyphs + 1}L", self.data[start:start + 4 * (self.glyphs + 1)])
        else:
            self.loca = [2 * v for v in struct.unpack(f">{self.glyphs + 1}H", self.data[start:start + 2 * (self.glyphs + 1)])]
        hhea = self.table["hhea"][0]
        self.metrics = struct.unpack(">H", self.data[hhea + 34:hhea + 36])[0]
        self.map = self._read_map()
        self.made = {}

    def _read_map(self):
        base = self.table["cmap"][0]
        count = struct.unpack(">H", self.data[base + 2:base + 4])[0]
        found = {}
        for i in range(count):
            platform, encoding, offset = struct.unpack(">HHL", self.data[base + 4 + 8 * i:base + 12 + 8 * i])
            kind = struct.unpack(">H", self.data[base + offset:base + offset + 2])[0]
            if (platform, encoding) in ((3, 10), (0, 4), (0, 6), (3, 1), (0, 3)) and kind in (4, 12):
                found[kind] = base + offset
        out = {}
        if 4 in found:
            p = found[4]
            n = struct.unpack(">H", self.data[p + 6:p + 8])[0] // 2
            ends = struct.unpack(f">{n}H", self.data[p + 14:p + 14 + 2 * n])
            starts = struct.unpack(f">{n}H", self.data[p + 16 + 2 * n:p + 16 + 4 * n])
            shift = struct.unpack(f">{n}h", self.data[p + 16 + 4 * n:p + 16 + 6 * n])
            place = p + 16 + 6 * n
            ranges = struct.unpack(f">{n}H", self.data[place:place + 2 * n])
            for i in range(n):
                for code in range(starts[i], min(ends[i], 0xFFFE) + 1):
                    if ranges[i] == 0:
                        glyph = (code + shift[i]) & 0xFFFF
                    else:
                        q = place + 2 * i + ranges[i] + 2 * (code - starts[i])
                        glyph = struct.unpack(">H", self.data[q:q + 2])[0]
                        glyph = (glyph + shift[i]) & 0xFFFF if glyph else 0
                    if glyph:
                        out[code] = glyph
        if 12 in found:
            p = found[12]
            n = struct.unpack(">L", self.data[p + 12:p + 16])[0]
            for i in range(n):
                a, b, g = struct.unpack(">LLL", self.data[p + 16 + 12 * i:p + 28 + 12 * i])
                for code in range(a, b + 1):
                    out.setdefault(code, g + code - a)
        return out

    def has(self, char):
        return ord(char) in self.map

    def _advance(self, glyph):
        i = min(glyph, self.metrics - 1)
        p = self.table["hmtx"][0] + 4 * i
        return struct.unpack(">H", self.data[p:p + 2])[0]

    def _contours(self, glyph, depth=0):
        """[[(x, y, 線の上の点か), ...], ...]"""
        start, end = self.loca[glyph], self.loca[glyph + 1]
        if start == end or depth > 5:
            return []
        d, p = self.data, self.table["glyf"][0] + start
        count = struct.unpack(">h", d[p:p + 2])[0]
        p += 10
        if count < 0:                                       # ほかの字を組み合わせた字
            out = []
            while True:
                flags, part = struct.unpack(">HH", d[p:p + 4])
                p += 4
                if flags & 1:
                    dx, dy = struct.unpack(">hh", d[p:p + 4])
                    p += 4
                else:
                    dx, dy = struct.unpack(">bb", d[p:p + 2])
                    p += 2
                a, b, c, e = 1.0, 0.0, 0.0, 1.0
                if flags & 8:
                    a = e = struct.unpack(">h", d[p:p + 2])[0] / 16384
                    p += 2
                elif flags & 0x40:
                    a, e = (v / 16384 for v in struct.unpack(">hh", d[p:p + 4]))
                    p += 4
                elif flags & 0x80:
                    a, b, c, e = (v / 16384 for v in struct.unpack(">hhhh", d[p:p + 8]))
                    p += 8
                if not flags & 2:
                    dx = dy = 0
                out += [[(a * x + c * y + dx, b * x + e * y + dy, on) for x, y, on in loop] for loop in self._contours(part, depth + 1)]
                if not flags & 0x20:
                    return out
        ends = struct.unpack(f">{count}H", d[p:p + 2 * count])
        p += 2 * count
        p += 2 + struct.unpack(">H", d[p:p + 2])[0]
        total = ends[-1] + 1
        flags = []
        while len(flags) < total:
            f = d[p]
            p += 1
            flags.append(f)
            if f & 8:
                flags += [f] * d[p]
                p += 1

        def _axis(short, same):
            nonlocal p
            out, value = [], 0
            for f in flags[:total]:
                if f & short:
                    value += d[p] if f & same else -d[p]
                    p += 1
                elif not f & same:
                    value += struct.unpack(">h", d[p:p + 2])[0]
                    p += 2
                out.append(value)
            return out

        xs = _axis(2, 16)
        ys = _axis(4, 32)
        loops, first = [], 0
        for e in ends:
            loops.append([(xs[i], ys[i], bool(flags[i] & 1)) for i in range(first, e + 1)])
            first = e + 1
        return loops

    def letter(self, char, fine=1):
        """(送り幅, [輪郭の点の一覧, ...])。ない字は □ にする。fine を大きくすると、曲線がなめらかになる"""
        if fine > 1:
            return self._letter(char, fine)
        if char not in self.made:
            self.made[char] = self._letter(char, 1)
        return self.made[char]

    def _letter(self, char, fine):
        glyph = self.map.get(ord(char))
        if glyph is None:
            if char.isspace():
                return 1.0 if char == "　" else 0.3, []
            box = [(0.1, -0.05), (0.9, -0.05), (0.9, 0.75), (0.1, 0.75)]
            return 1.0, [box, [(0.16, 0.01), (0.16, 0.69), (0.84, 0.69), (0.84, 0.01)]]
        loops = []
        for loop in self._contours(glyph):
            pts, n = [], len(loop)
            if n < 3:
                continue
            for i in range(n):                              # 線の外の点が続くときは、間に線の上の点を足す
                a, b = loop[i], loop[(i + 1) % n]
                pts.append(a)
                if not a[2] and not b[2]:
                    pts.append(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, True))
            k = next(i for i, q in enumerate(pts) if q[2])
            pts = pts[k:] + pts[:k] + [pts[k]]
            out, i = [pts[0][:2]], 1
            while i < len(pts):
                if pts[i][2]:
                    out.append(pts[i][:2])
                    i += 1
                    continue
                a, b, c = out[-1], pts[i], pts[i + 1]
                size = abs(a[0] - 2 * b[0] + c[0]) + abs(a[1] - 2 * b[1] + c[1])
                steps = 1 if size < self.em * 0.004 else 2 if size < self.em * 0.03 else 3 if size < self.em * 0.12 else 5
                steps = steps * fine if steps > 1 else 1
                for s in range(1, steps + 1):
                    t = s / steps
                    out.append(tuple((1 - t) ** 2 * a[m] + 2 * t * (1 - t) * b[m] + t * t * c[m] for m in (0, 1)))
                i += 2
            clean = [out[0]]
            for q in out[1:]:
                if abs(q[0] - clean[-1][0]) + abs(q[1] - clean[-1][1]) > 0.5:
                    clean.append(q)
            if abs(clean[0][0] - clean[-1][0]) + abs(clean[0][1] - clean[-1][1]) <= 0.5:
                clean.pop()
            if len(clean) > 2:
                loops.append([(x / self.em, y / self.em) for x, y in clean])
        return self._advance(glyph) / self.em, loops


def merged(loops, near=1e-7):
    """重なった輪郭や、自分と交わる輪郭を、重なりのない輪郭にまとめる。重なりがなければ loops をそのまま返す

    交わる点が輪郭の角とほとんど重なると、輪がつながらないことがある。そのときは、目に見えない量（文字の大きさの 5 万分の 1 ほど）だけずらして、やり直す。
    """
    out = _merge(loops, near)
    for k in range(1, 13):
        if out is not None:
            return out
        moved = []
        for n, loop in enumerate(loops):
            a = 1.7 * n + 0.9 * k
            dx, dy = 2e-5 * math.cos(a), 2e-5 * math.sin(a)
            moved.append([(x + dx + 4e-6 * math.sin(3.1 * i + k), y + dy + 4e-6 * math.cos(2.3 * i + k)) for i, (x, y) in enumerate(loop)])
        out = _merge(moved, near)
    return loops if out is None else out


def _merge(loops, near):
    """merged の中身。輪がつながらないときは None

    明朝体などは、1文字を重なった部品の組み合わせで描いている。そのまま面にすると、形が壊れる。
    """
    edges = [(a, b) for loop in loops for a, b in zip(loop, loop[1:] + loop[:1])]
    first, home = [], []                            # 同じ輪郭で、次に来る辺を調べるための表
    for loop in loops:
        first += [len(home)] * len(loop)
        home += [len(loop)] * len(loop)
    boxes = [(min(a[0], b[0]) - near, min(a[1], b[1]) - near, max(a[0], b[0]) + near, max(a[1], b[1]) + near) for a, b in edges]
    cuts = [[] for _ in edges]
    order = sorted(range(len(edges)), key=lambda i: boxes[i][0])
    for n, i in enumerate(order):
        (ax, ay), (bx, by) = edges[i]
        low, top, right = boxes[i][1], boxes[i][3], boxes[i][2]
        for j in order[n + 1:]:
            if boxes[j][0] > right:
                break
            if boxes[j][1] > top or boxes[j][3] < low:
                continue
            if first[i] == first[j] and (abs(i - j) == 1 or abs(i - j) == home[i] - 1):
                continue                            # となり合う辺
            (cx, cy), (dx, dy) = edges[j]
            ux, uy, vx, vy = bx - ax, by - ay, dx - cx, dy - cy
            cross = ux * vy - uy * vx
            p, q = math.hypot(ux, uy), math.hypot(vx, vy)
            if abs(cross) > 1e-9 * p * q:
                s, t = ((cx - ax) * vy - (cy - ay) * vx) / cross, ((cx - ax) * uy - (cy - ay) * ux) / cross
                if -near / p <= s <= 1 + near / p and -near / q <= t <= 1 + near / q:
                    cuts[i].append(s)
                    cuts[j].append(t)
            elif abs((cx - ax) * uy - (cy - ay) * ux) <= near * p:         # 同じ直線の上
                cuts[i] += [((x - ax) * ux + (y - ay) * uy) / p ** 2 for x, y in edges[j]]
                cuts[j] += [((x - cx) * vx + (y - cy) * vy) / q ** 2 for x, y in edges[i]]
    if not any(cuts):
        return loops

    def _turns(x, y):
        """点のまわりを、輪郭が何回まわるか。0 なら文字の外"""
        count = 0
        for (x0, y0), (x1, y1) in edges:
            if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
                count += 1 if y1 > y0 else -1
        return count

    def _key(p):
        return round(p[0], 6), round(p[1], 6)

    kept, last = {}, None
    for i, (a, b) in enumerate(edges):
        if i == first[i]:
            last = None
        size = math.dist(a, b)
        marks = sorted({0.0, 1.0} | {c for c in cuts[i] if near < c * size < size - near})
        ends = [(a[0] + (b[0] - a[0]) * m, a[1] + (b[1] - a[1]) * m) for m in marks]
        if any(c * size <= near for c in cuts[i]):
            last = None
        for k, (p, q) in enumerate(zip(ends, ends[1:])):
            if last is None or k:                    # 交わる点から交わる点までは、内と外が変わらない
                mx, my, e = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, 3e-7 / max(size, 1e-9)
                nx, ny = -(b[1] - a[1]) * e, (b[0] - a[0]) * e
                last = bool(_turns(mx + nx, my + ny)), bool(_turns(mx - nx, my - ny))
            if last[0] != last[1] and _key(p) != _key(q):
                p1, q1 = (p, q) if last[0] else (q, p)
                kept[_key(p1), _key(q1)] = (p1, q1)
        if any((1 - c) * size <= near for c in cuts[i]):
            last = None
    ways = {}
    for (p, _q), edge in kept.items():
        ways.setdefault(p, []).append(edge)
    out = []
    while ways:
        start = next(iter(ways))
        loop, now, came = [], start, None
        while now in ways:
            rows = ways[now]
            pick = 0
            if len(rows) > 1 and came:               # 点で触れ合う所では、いちばん左へ曲がる
                pick = max(range(len(rows)), key=lambda k: (math.atan2(rows[k][1][1] - rows[k][0][1], rows[k][1][0] - rows[k][0][0]) - came + math.pi) % (2 * math.pi))
            a, b = rows.pop(pick)
            if not rows:
                del ways[now]
            loop.append(a)
            came, now = math.atan2(b[1] - a[1], b[0] - a[0]), _key(b)
            if now == start:
                break
        if now != start:
            return None
        loop = [p for p, q in zip(loop, loop[1:] + loop[:1]) if math.dist(p, q) > 1e-4]
        if len(loop) > 2 and abs(sum(p[0] * q[1] - p[1] * q[0] for p, q in zip(loop, loop[1:] + loop[:1]))) > 2e-5:
            out.append(loop)
    return out


def get(name="MPLUS1p-Bold.ttf"):
    """Ring に入っているフォントを開く（2回目からは使い回す）"""
    if name not in _FONTS:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        folder = {"M": "M_PLUS_1p", "R": "Roboto", "N": "Noto_Serif_JP"}[name[0]]
        _FONTS[name] = GlyphFont(os.path.join(base, "fonts", folder, name))
    return _FONTS[name]

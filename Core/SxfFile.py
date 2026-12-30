# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SxfFile.py
"""電子納品の図面 SXF（.sfc / .p21 と、それを ZIP にした .sfz / .p2z）を読み書きする（FreeCAD を使わない計算だけ）

SXF Ver.3.1 仕様書（国土交通省の電子納品のページで公開）の決まりに沿って作った。
読んだ図形の座標は用紙の mm で、用紙の左下が原点。部分図の縮尺は、図形ごとに控えておく。
"""
import io
import math
import re
import time
import zipfile
from collections import Counter

from Core.JwwFile import PAPERS, _at, _move_arc, _mul, arc_points


class SxfError(Exception):
    pass


# 既定義の色・線種・線幅（番号は 1 から）
COLORS = (("black", (0, 0, 0)), ("red", (255, 0, 0)), ("green", (0, 255, 0)), ("blue", (0, 0, 255)),
          ("yellow", (255, 255, 0)), ("magenta", (255, 0, 255)), ("cyan", (0, 255, 255)), ("white", (255, 255, 255)),
          ("deeppink", (192, 0, 128)), ("brown", (192, 128, 64)), ("orange", (255, 128, 0)),
          ("lightgreen", (128, 192, 128)), ("lightblue", (0, 128, 255)), ("lavender", (128, 64, 255)),
          ("lightgray", (192, 192, 192)), ("darkgray", (128, 128, 128)))
LINES = ("continuous", "dashed", "dashed spaced", "long dashed dotted", "long dashed double-dotted",
         "long dashed triplicate-dotted", "dotted", "chain", "chain double dash", "dashed dotted",
         "double-dashed dotted", "dashed double-dotted", "double-dashed double-dotted",
         "dashed triplicate-dotted", "double-dashed triplicate-dotted")
WIDTHS = (0.13, 0.18, 0.25, 0.35, 0.5, 0.7, 1.0, 1.4, 2.0)
SHEETS = {0: (841, 1189), 1: (594, 841), 2: (420, 594), 3: (297, 420), 4: (210, 297)}      # 縦に置いたとき
ARROW = 10.0                # 矢印の大きさ（用紙の mm）= これ × 倍率
MAX_FIGURES = 2000000
MAX_VISITS = 2000000        # 部品をたどる回数の上限（入れ子が爆発するファイルで固まるのを防ぐ）
MAX_HATCH = 20000           # 1つのハッチングで引く線の上限
MAX_FILE = 512 * 1024 * 1024
ONE = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _color_code(name):
    name = re.sub(r"\s+", "", name).lower()
    return next((i for i, (n, _) in enumerate(COLORS, 1) if n == name), None)


def _line_name(name):
    return " ".join(name.split()).lower()


# ================================================================ 図面
class Style:
    __slots__ = ("layer", "color", "line", "width")

    def __init__(self, layer="", color=(0, 0, 0), line="continuous", width=0.13):
        self.layer, self.color, self.line, self.width = layer, color, line, width


class Figure:
    """kind と v は次のとおり（座標は用紙の mm）
    line: (x0, y0, x1, y1) / arc: (x, y, 長い半径, 短い半径, 向き, 始まり, 進む角度) / curve: 点の並び /
    text: (x, y, 向き(度), 高さ, 0=左 1=中央 2=右, 文字, 書体, 幅) / point: (x, y) / fill: 輪郭の一覧（外側, 穴...）
    """
    __slots__ = ("kind", "v", "style", "part")

    def __init__(self, kind, v, style, part):
        self.kind, self.v, self.style, self.part = kind, v, style, part


class Part:
    """部分図。matrix は、部分図の座標を用紙の座標にする変形"""

    def __init__(self, name, matrix):
        self.name, self.matrix = name, matrix
        size = math.sqrt(abs(matrix[0] * matrix[3] - matrix[1] * matrix[2])) or 1.0
        scale = 1.0 / size
        near = round(scale) if scale >= 1 else 1.0 / max(round(size), 1)
        self.scale = float(near) if near and abs(scale / near - 1) < 1e-6 else scale


class Drawing:
    def __init__(self):
        self.title, self.size, self.version = "", (0.0, 0.0), ""
        self.figures, self.hidden_layers, self.skipped = [], set(), Counter()
        self.parts = [Part("", ONE)]            # 0番は、用紙に直接かいた物
        self.warning, self.visits = False, 0

    # ------------------------------------------------ 読みながら図形を足す
    def visit(self):
        self.visits += 1
        if self.visits > MAX_VISITS:
            raise SxfError("too many nested parts")

    def add(self, kind, v, m, style, part):
        if len(self.figures) >= MAX_FIGURES:
            raise SxfError("too many figures")
        self.figures.append(Figure(kind, moved(kind, v, m), style, part))

    def arrow(self, m, tip, way, size, code, style, part):
        """寸法線や引き出し線の先の印。way は部分図の中での、先の向き"""
        x, y = _at(m, *tip)
        dx, dy = m[0] * way[0] + m[1] * way[1], m[2] * way[0] + m[3] * way[1]
        long, size = math.hypot(dx, dy), abs(size) * ARROW
        if long < 1e-12 or size < 1e-9:
            return
        c, s = dx / long, dy / long
        here = (c, -s, s, c, x, y)
        side = size * 0.18
        if code in (3, 4, 7):                       # 丸
            ring = (0.0, 0.0, size * 0.2, size * 0.2, 0.0, 0.0, 2 * math.pi)
            self.add("fill", [arc_points(ring)[:-1]], here, style, part) if code == 7 else self.add("arc", ring, here, style, part)
        elif code in (2, 5):                        # 四角
            b = size * 0.2
            box = [(-b, -b), (b, -b), (b, b), (-b, b)]
            self.add("fill" if code == 5 else "curve", [box] if code == 5 else box + box[:1], here, style, part)
        elif code in (8, 10):                       # 斜め線
            self.add("line", (-side, -side, side, side), here, style, part)
        elif code == 6:
            self.add("fill", [[(-size, side), (0.0, 0.0), (-size, -side)]], here, style, part)
        else:
            points = [(-size, side), (0.0, 0.0), (-size, -side)]
            if code in (1, 11):
                points.append(points[0])
            self.add("curve", points, here, style, part)

    def hatch(self, loops, m, start, gap, angle, style, part):
        """輪郭の中を、同じ間隔の線で埋める"""
        for line in hatch_lines(loops, start, gap, angle):
            self.add("line", line, m, style, part)


def moved(kind, v, m):
    if m is ONE:
        return v
    if kind == "line":
        return _at(m, v[0], v[1]) + _at(m, v[2], v[3])
    if kind == "arc":
        x, y, big, small, turn, start, sweep = v
        return _move_arc(m, x, y, big, start, sweep, turn, small / big if big else 1.0)
    if kind == "curve":
        return [_at(m, x, y) for x, y in v]
    if kind == "fill":
        return [[_at(m, x, y) for x, y in loop] for loop in v]
    if kind == "text":
        a = math.radians(v[2])
        x, y = _at(m, v[0], v[1])
        cx, cy = m[0] * math.cos(a) + m[1] * math.sin(a), m[2] * math.cos(a) + m[3] * math.sin(a)
        ux, uy = -m[0] * math.sin(a) + m[1] * math.cos(a), -m[2] * math.sin(a) + m[3] * math.cos(a)
        return (x, y, math.degrees(math.atan2(cy, cx)), v[3] * math.hypot(ux, uy)) + tuple(v[4:7]) + (
            v[7] * math.hypot(cx, cy),)
    return _at(m, *v)


def inverse(m):
    d = m[0] * m[3] - m[1] * m[2]
    if abs(d) < 1e-300:
        return ONE
    a, b, c, e = m[3] / d, -m[1] / d, -m[2] / d, m[0] / d
    return a, b, c, e, -(a * m[4] + b * m[5]), -(c * m[4] + e * m[5])


def _placement(x, y, degrees, kx, ky):
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return c * kx, -s * ky, s * kx, c * ky, x, y


def _arc(x, y, big, small, turn, start, stop, back):
    """角度は度。back なら右まわり"""
    sweep = (stop - start) % 360.0
    if back:
        sweep = -((start - stop) % 360.0)
    if abs(sweep) < 1e-9:
        sweep = 360.0
    start = math.radians(start)
    sweep = math.radians(sweep)
    if sweep < 0:
        start, sweep = start + sweep, -sweep
    return x, y, big, small, math.radians(turn), start, sweep


def bezier_points(p, steps=16):
    """3次ベジエ曲線をつないだスプライン。点の数は 3n+1"""
    if len(p) < 4 or (len(p) - 1) % 3:
        return list(p)
    out = [p[0]]
    for i in range(0, len(p) - 1, 3):
        a, b, c, d = p[i:i + 4]
        for n in range(1, steps + 1):
            t = n / steps
            u = 1 - t
            k = u ** 3, 3 * u * u * t, 3 * u * t * t, t ** 3
            out.append(tuple(k[0] * a[j] + k[1] * b[j] + k[2] * c[j] + k[3] * d[j] for j in (0, 1)))
    return out


def clothoid_points(x, y, a, back, degrees, start, stop):
    """クロソイド。a はパラメータ、start と stop は曲線の長さ"""
    if a <= 0:
        return []
    steps = min(max(int(abs(stop - start) / a * 40), 8), 2000)

    def _spot(length):
        """長さ length の所（級数で求める）"""
        t = length * length / (2 * a * a)
        u = v = 0.0
        term = length
        for n in range(60):                         # cos と sin を展開して、項ごとに積分した物
            if n % 2 == 0:
                u += (-1) ** (n // 2) * term / (2 * n + 1)
            else:
                v += (-1) ** (n // 2) * term / (2 * n + 1)
            term *= t / (n + 1)
            if abs(term) < 1e-15 * max(length, 1e-9):
                break
        return u, -v if back else v

    turn = _placement(x, y, degrees, 1.0, 1.0)
    return [_at(turn, *_spot(start + (stop - start) * i / steps)) for i in range(steps + 1)]


def hatch_lines(loops, start, gap, angle):
    gap = abs(gap)
    points = [p for loop in loops for p in loop]
    if gap < 1e-9 or len(points) < 3:
        return []
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    turned = [[(x * c + y * s, -x * s + y * c) for x, y in loop] for loop in loops]
    base = -start[0] * s + start[1] * c
    low, high = min(p[1] for q in turned for p in q), max(p[1] for q in turned for p in q)
    first, last = math.ceil((low - base) / gap), math.floor((high - base) / gap)
    if last - first > MAX_HATCH:
        return []
    out = []
    for n in range(first, last + 1):
        v = base + n * gap
        hits = []
        for loop in turned:
            for p, q in zip(loop, loop[1:] + loop[:1]):
                if (p[1] > v) != (q[1] > v):
                    hits.append(p[0] + (v - p[1]) * (q[0] - p[0]) / (q[1] - p[1]))
        hits.sort()
        for u0, u1 in zip(hits[::2], hits[1::2]):
            if u1 - u0 > 1e-9:
                out.append((u0 * c - v * s, u0 * s + v * c, u1 * c - v * s, u1 * s + v * c))
    return out


def join_loops(pieces):
    """つながった点の並びを、1つの輪にする"""
    out = []
    for p in pieces:
        p = list(p)
        if out and len(p) > 1 and math.dist(out[-1], p[-1]) < math.dist(out[-1], p[0]):
            p.reverse()
        out += p[1:] if out and p and math.dist(out[-1], p[0]) < 1e-6 * max(1.0, abs(p[0][0]), abs(p[0][1])) else p
    if len(out) > 2 and math.dist(out[0], out[-1]) < 1e-6 * max(1.0, abs(out[0][0]), abs(out[0][1])):
        out.pop()
    return out


def _outline(kind, v):
    return [v[:2], v[2:]] if kind == "line" else arc_points(v) if kind == "arc" else v


def _text(x, y, high, wide, degrees, base, down, text, font):
    """基点（1〜9。左下が1、右上が9）を、文字の下の線の上に直す"""
    row, side = divmod(min(max(int(base) or 1, 1), 9) - 1, 3)
    a = math.radians(degrees)
    if down:                                        # 縦書きは、1文字ずつ改行して並べる
        shift = (max(wide, high), max(wide, high) / 2.0, 0.0)[row] - high
        text = "\n".join(text)
    else:
        shift = -row * high / 2.0
    return x - math.sin(a) * shift, y + math.cos(a) * shift, degrees, high, side, text, font, wide


# ================================================================ 読む（共通）
def decode(data):
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp932", "replace")


def read(data):
    """.sfc / .p21 / .sfz / .p2z の中身を読む"""
    if data[:4] == b"PK\x03\x04":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            found = [i for i in z.infolist() if i.filename.lower().endswith((".sfc", ".p21"))]
            if not found:
                raise SxfError("no drawing in the archive")
            if found[0].file_size > MAX_FILE:
                raise SxfError("too large")
            data = z.read(found[0])
    text = decode(data)
    if "ISO-10303-21" not in text[:4096]:
        raise SxfError("not an SXF file")
    if re.search(r"/\*SXF", text):
        return _SfcReader(text).run()
    if re.search(r"DRAUGHTING", text):
        return _P21Reader(text).run()
    raise SxfError("not an SXF drawing")


# ================================================================ SFC を読む
_FEATURE = re.compile(r"/\*SXF[\d.]*\s+#(\d+)\s*=\s*(\w+?)_feature\s*\((.*?)\)\s*SXF[\d.]*\s*\*/", re.S | re.I)
_VALUE = re.compile(r"\s*(?:\\'(.*?)\\'|'((?:[^']|'')*)')\s*(?:,|$)", re.S)
_SAME = {"composite_curve": "composite_curve_org", "symbol_externally_defined": "externally_defined_symbol",
         "fill_area_style_tiles_hatching": "fill_area_style_tiles"}
DRAWN = {"line", "polyline", "circle", "arc", "ellipse", "ellipse_arc", "spline", "clothoid", "text_string",
         "point_marker", "externally_defined_symbol", "linear_dim", "curve_dim", "angular_dim", "radius_dim",
         "diameter_dim", "label", "balloon", "externally_defined_hatch", "fill_area_style_colour",
         "fill_area_style_hatching", "fill_area_style_tiles", "sfig_locate"}


def _number(text):
    try:
        out = float(text)
    except ValueError:
        return 0.0
    return out if math.isfinite(out) else 0.0


def _numbers(text):
    return [_number(t) for t in text.strip().strip("()").split(",") if t.strip()]


class _Feature:
    def __init__(self, name, values):
        self.name, self.p = name, values

    def s(self, i):
        return self.p[i] if i < len(self.p) else ""

    def f(self, i):
        return _number(self.s(i))

    def i(self, i):
        return int(self.f(i))

    def xy(self, i):
        return self.f(i), self.f(i + 1)

    def points(self, i):
        return list(zip(_numbers(self.s(i)), _numbers(self.s(i + 1))))


class _SfcReader:
    def __init__(self, text):
        self.text, self.d = text, Drawing()
        self.layers, self.fonts, self.colors, self.lines, self.widths = [], [], {}, {}, {}
        self.figs, self.curves, self.sheet = {}, [], None

    def run(self):
        found = re.search(r"FILE_NAME\s*\((.*?)\)\s*;", self.text, re.S)
        version = re.search(r"\$\$([\d.]+)", found.group(1)) if found else None
        self.d.version = version.group(1) if version else ""
        own_color, own_line, own_width, waiting = 16, 16, 10, []
        for match in _FEATURE.finditer(self.text):
            name = _SAME.get(match.group(2).lower(), match.group(2).lower())
            values = [a.replace("\\\\", "\\") if a is not None and b == "" else b.replace("''", "'")
                      for a, b in ((m.group(1), m.group(2) or "") for m in _VALUE.finditer(match.group(3)))]
            f = _Feature(name, values)
            if name == "layer":
                self.layers.append((f.s(0), f.i(1) != 0))
            elif name == "pre_defined_colour":
                code = _color_code(f.s(0))
                if code:
                    self.colors[code] = COLORS[code - 1][1]
            elif name == "user_defined_colour":
                own_color += 1
                self.colors[own_color] = tuple(min(max(f.i(k), 0), 255) for k in range(3))
            elif name == "pre_defined_font":
                line = _line_name(f.s(0))
                if line in LINES:
                    self.lines[LINES.index(line) + 1] = line
            elif name == "user_defined_font":
                own_line += 1
                self.lines[own_line] = "dashed" if f.i(1) else "continuous"
            elif name == "width":
                wide = f.f(0)
                code = next((i for i, w in enumerate(WIDTHS, 1) if abs(w - wide) < 1e-6), None)
                if code is None:
                    own_width += 1
                    code = own_width
                self.widths[code] = wide
            elif name == "text_font":
                self.fonts.append(f.s(0))
            elif name == "composite_curve_org":
                self.curves.append((f, waiting))
                waiting = []
            elif name == "sfig_org":
                self.figs.setdefault(f.s(0), (f.i(1), waiting))
                waiting = []
            elif name == "drawing_sheet":
                self.sheet = self.sheet or (f, waiting)
                waiting = []
            elif name in DRAWN:
                waiting.append(f)
        d = self.d
        d.hidden_layers = {n for n, seen in self.layers if not seen}
        top = waiting
        if self.sheet:
            f, top = self.sheet
            d.title = f.s(0).strip()
            size = SHEETS.get(f.i(1))
            d.size = (size if f.i(2) == 0 else size[::-1]) if size else f.xy(3)
        else:
            d.warning = True
        self._draw(top, ONE, "", 0, ())
        return d

    def _style(self, f, layer, color=1, line=2, width=3):
        n = f.i(0)
        own = self.layers[n - 1][0] if 0 < n <= len(self.layers) else layer
        c, t, w = (f.i(k) if k is not None else 0 for k in (color, line, width))
        return Style(own, self.colors.get(c, COLORS[c - 1][1] if 0 < c <= 16 else (0, 0, 0)),
                     self.lines.get(t, LINES[t - 1] if 0 < t <= 15 else "continuous"),
                     self.widths.get(w, WIDTHS[w - 1] if 0 < w <= 9 else 0.13))

    def shape(self, f):
        """線の図形を (種類, 中身) にする"""
        name = f.name
        if name == "line":
            return "line", f.xy(4) + f.xy(6)
        if name == "polyline":
            p = f.points(5)
            return ("line", p[0] + p[1]) if len(p) == 2 else ("curve", p)
        if name == "circle":
            return "arc", f.xy(4) + (f.f(6), f.f(6), 0.0, 0.0, 2 * math.pi)
        if name == "arc":
            return "arc", _arc(*f.xy(4), f.f(6), f.f(6), 0.0, f.f(8), f.f(9), f.i(7) == 1)
        if name == "ellipse":
            return "arc", f.xy(4) + (f.f(6), f.f(7), math.radians(f.f(8)), 0.0, 2 * math.pi)
        if name == "ellipse_arc":
            return "arc", _arc(*f.xy(4), f.f(6), f.f(7), f.f(9), f.f(10), f.f(11), f.i(8) == 1)
        if name == "spline":
            return "curve", bezier_points(f.points(6))
        if name == "clothoid":
            return "curve", clothoid_points(*f.xy(4), f.f(6), f.i(7) == 1, f.f(8), f.f(9), f.f(10))
        return None

    def _draw(self, items, m, layer, part, open_figs):
        d = self.d
        for f in items:
            d.visit()
            name = f.name
            if name == "sfig_locate":
                kind, inside = self.figs.get(f.s(1), (0, None))
                if inside is None or f.s(1) in open_figs or len(open_figs) > 30:
                    d.warning = True
                    continue
                n = f.i(0)
                home = self.layers[n - 1][0] if 0 < n <= len(self.layers) else layer
                here = _mul(m, _placement(*f.xy(2), f.f(4), f.f(5) or 1.0, f.f(6) or 1.0))
                own = part
                if kind in (1, 2):
                    d.parts.append(Part(f.s(1), here))
                    own = len(d.parts) - 1
                self._draw(inside, here, home, own, open_figs + (f.s(1),))
                continue
            if "hatch" in name or name.startswith("fill_area"):
                self._fill(f, m, layer, part)
                continue
            style = self._style(f, layer, *((1, None, None) if name in ("text_string", "point_marker") else
                                            (2, None, None) if name == "externally_defined_symbol" else (1, 2, 3)))
            shape = self.shape(f)
            if shape:
                if shape[0] != "curve" or len(shape[1]) > 1:
                    d.add(*shape, m, style, part)
            elif name == "text_string":
                self._words(f, 3, f.i(2), m, style, part)
            elif name == "point_marker":
                d.add("point", f.xy(2), m, style, part)
            elif name == "externally_defined_symbol":
                d.skipped["symbol"] += 1
                d.add("point", f.xy(4), m, style, part)
            else:
                self._note(f, m, style, part)

    def _words(self, f, at, font, m, style, part):
        """at から: 文字, x, y, 高さ, 幅, 間隔, 向き, 傾き, 基点, 書き出し方向"""
        text = f.s(at)
        if not text.strip():
            return
        name = self.fonts[font - 1] if 0 < font <= len(self.fonts) else ""
        self.d.add("text", _text(*f.xy(at + 1), f.f(at + 3), f.f(at + 4), f.f(at + 6), f.i(at + 8), f.i(at + 9) == 2,
                                 text, name), m, style, part)

    def _note(self, f, m, style, part):
        """寸法線・引き出し線・バルーン"""
        d, name, words = self.d, f.name, None

        def _tip(at, way):                          # way: 線の内側から先へ向かう向き
            back = -1.0 if f.i(at + 1) == 2 else 1.0
            d.arrow(m, f.xy(at + 2), (way[0] * back, way[1] * back), f.f(at + 4), f.i(at), style, part)

        def _helper(at):
            if f.i(at) == 1:
                d.add("line", f.xy(at + 3) + f.xy(at + 5), m, style, part)

        if name in ("linear_dim", "radius_dim", "diameter_dim"):
            a, b = f.xy(4), f.xy(6)
            d.add("line", a + b, m, style, part)
            out, back = (b[0] - a[0], b[1] - a[1]), (a[0] - b[0], a[1] - b[1])
            if name == "linear_dim":
                _helper(8), _helper(15), _tip(22, back), _tip(27, out)
                words = 32
            elif name == "radius_dim":
                _tip(8, out if math.dist(f.xy(10), b) <= math.dist(f.xy(10), a) else back)
                words = 13
            else:
                _tip(8, back), _tip(13, out)
                words = 18
        elif name in ("curve_dim", "angular_dim"):
            x, y = f.xy(4)
            d.add("arc", _arc(x, y, f.f(6), f.f(6), 0.0, f.f(7), f.f(8), False), m, style, part)
            _helper(9), _helper(16)
            for at, k in ((23, 1.0), (28, -1.0)):
                px, py = f.xy(at + 2)
                _tip(at, ((py - y) * k, -(px - x) * k))
            words = 33
        else:
            p = f.points(5)
            code, size, words = (7, 8, 9) if name == "label" else (10, 11, 12)
            if len(p) > 1:
                d.add("curve", p, m, style, part)
                if f.i(code):
                    d.arrow(m, p[0], (p[0][0] - p[1][0], p[0][1] - p[1][1]), f.f(size), f.i(code), style, part)
            if name == "balloon":
                d.add("arc", f.xy(7) + (f.f(9), f.f(9), 0.0, 0.0, 2 * math.pi), m, style, part)
        if f.i(words) == 1:
            self._words(f, words + 2, f.i(words + 1), m, style, part)

    def _fill(self, f, m, layer, part):
        d, name = self.d, f.name
        at = 2 + f.i(1) if name == "fill_area_style_hatching" else 12 if name == "fill_area_style_tiles" else 2
        numbers = [f.i(at)] + [int(n) for n in _numbers(f.s(at + 2))]
        loops = []
        for n in numbers:
            if not 0 < n <= len(self.curves):
                continue
            curve, pieces = self.curves[n - 1]
            shapes = [s for s in (self.shape(p) for p in pieces) if s]
            loop = join_loops([_outline(*s) for s in shapes])
            if len(loop) > 2:
                loops.append(loop)
            if curve.i(3) == 1:                     # 輪郭の線も見せる
                style = self._style(_Feature("", [f.s(0), curve.s(0), curve.s(1), curve.s(2)]), layer)
                for s in shapes:
                    d.add(*s, m, style, part)
        if not loops:
            return
        if name == "fill_area_style_colour":
            d.add("fill", loops, m, self._style(f, layer, 1, None, None), part)
        elif name == "fill_area_style_hatching":
            for k in range(f.i(1)):
                v = _numbers(f.s(2 + k))
                if len(v) == 7:
                    style = self._style(_Feature("", [f.s(0)] + [str(x) for x in v[:3]]), layer)
                    d.hatch(loops, m, v[3:5], v[5], v[6], style, part)
        elif name != "externally_defined_hatch" or "area_control" not in f.s(1).lower():
            d.skipped["hatch"] += 1


# ================================================================ P21 を読む
class _Ref(int):
    pass


class _Word(str):
    """.T. や .RIGHT. のような決まった語"""


_ENTITY = re.compile(r"#(\d+)\s*=\s*([^';]*(?:'[^']*'[^';]*)*);")
_TOKEN = re.compile(r"\s*(?:('[^']*(?:''[^']*)*')|#(\d+)|\.(\w+)\.|([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)|(\w+)|([(),$*]))")


def step_text(text):
    text = text[1:-1].replace("''", "'")
    if "\\" not in text:
        return text

    def _hex(match):
        try:
            return bytes.fromhex(match.group(2)).decode("utf-16-be" if match.group(1) == "2" else "utf-32-be", "replace")
        except ValueError:
            return ""
    text = re.sub(r"\\X([24])\\([0-9A-Fa-f]*)\\X0\\", _hex, text)
    text = re.sub(r"\\X\\([0-9A-Fa-f]{2})", lambda q: chr(int(q.group(1), 16)), text)
    text = re.sub(r"\\S\\(.)", lambda q: chr(ord(q.group(1)) + 128), text)
    return re.sub(r"\\P[A-I]\\", "", text).replace("\\\\", "\\")


def parse_entity(body):
    """{型の名前: 値の一覧}"""
    stack, out, word = [], {}, None
    top = []
    now = top
    for text, ref, enum, number, name, mark in _TOKEN.findall(body):
        if name:
            word = name.upper()
        elif mark == "(":
            stack.append((now, word))
            now, word = [], None
        elif mark == ")":
            if not stack:
                raise SxfError("broken entity")
            inner = now
            now, label = stack.pop()
            if label and (not stack or (len(stack) == 1 and stack[0][1] is None)):
                out[label] = inner
            now.append((label, inner) if label else inner)
        elif text:
            now.append(step_text(text))
        elif ref:
            now.append(_Ref(ref))
        elif enum:
            now.append(_Word(enum.upper()))
        elif number:
            now.append(float(number))
        elif mark in ("$", "*"):
            now.append(None)
    return out


def _refs(value):
    if isinstance(value, _Ref):
        return [value]
    if isinstance(value, (list, tuple)):
        return [r for v in value for r in _refs(v)]
    return []


def _first(value, kind):
    if isinstance(value, kind) and not isinstance(value, (_Ref, _Word)):
        return value
    if isinstance(value, tuple):
        value = value[1]
    if isinstance(value, list):
        for v in value:
            found = _first(v, kind)
            if found is not None:
                return found
    return None


class _P21Reader:
    def __init__(self, text):
        self.d, self.cache = Drawing(), {}
        found = re.search(r"\$\$([\d.]+)", text[:4096])
        self.d.version = found.group(1) if found else ""
        text = text[text.find("DATA;") + 5:]
        self.raw = {int(n): body for n, body in _ENTITY.findall(text)}
        self.layers, self.hidden, self.drawn = {}, set(), set()

    def get(self, number, name=None):
        if number is None:
            return None if name else {}
        if number not in self.cache:
            try:
                self.cache[number] = parse_entity(self.raw.get(number, ""))
            except (SxfError, ValueError):
                self.cache[number], self.d.warning = {}, True
        found = self.cache[number]
        return found.get(name) if name else found

    def all(self, name):
        for number, body in self.raw.items():
            if name in body:
                v = self.get(number, name)
                if v is not None:
                    yield number, v

    def run(self):
        d = self.d
        sheet = next(self.all("DRAWING_SHEET_REVISION"), None)
        if sheet is None:
            raise SxfError("no drawing sheet")
        invisible = {r for _, v in self.all("INVISIBILITY") for r in _refs(v)}
        for number, v in self.all("PRESENTATION_LAYER_ASSIGNMENT"):
            name = _first(v[:1], str) or ""
            for r in _refs(v[2:]):
                self.layers[int(r)] = "" if "dummy" in name.lower() else name
            if number in invisible:
                d.hidden_layers.add(name)
        self.hidden = {r for r in invisible if not self.get(r, "PRESENTATION_LAYER_ASSIGNMENT")}
        title = next(self.all("DRAUGHTING_TITLE"), (0, []))[1]
        d.title = title[2].strip() if len(title) > 2 and isinstance(title[2], str) else ""
        items = _refs(sheet[1][1])
        boxes = [self.get(r, "PLANAR_BOX") for r in items] + [v for _, v in self.all("PLANAR_BOX")]
        box = next((b for b in boxes if b and len(b) > 2), None)
        if box:
            d.size = float(box[1] or 0), float(box[2] or 0)
        self._items(items, ONE, "", 0, ())
        return d

    # ------------------------------------------------ 位置と形
    def point(self, r):
        v = self.get(r, "CARTESIAN_POINT")
        p = v[1] if v and len(v) > 1 and isinstance(v[1], list) else [0.0, 0.0]
        return float(p[0]), float(p[1])

    def axis(self, r):
        v = self.get(r, "AXIS2_PLACEMENT_2D") or []
        x, y = self.point(v[1]) if len(v) > 1 and v[1] is not None else (0.0, 0.0)
        way = self.get(v[2], "DIRECTION") if len(v) > 2 and v[2] is not None else None
        c, s = (float(way[1][0]), float(way[1][1])) if way else (1.0, 0.0)
        long = math.hypot(c, s) or 1.0
        c, s = c / long, s / long
        return c, -s, s, c, x, y

    def target(self, r):
        v = self.get(r, "SYMBOL_TARGET") or [None, None, 1.0, 1.0]
        kx = float(v[2] or 1.0)
        return _mul(self.axis(v[1]), (kx, 0.0, 0.0, float((v[3] if len(v) > 3 else 0) or kx), 0.0, 0.0))

    def curves(self, r, depth=0):
        """線の図形の一覧 [(種類, 中身), ...]。線でなければ空"""
        e = self.get(r)
        if depth > 5:
            return []
        if "POLYLINE" in e:
            p = [self.point(q) for q in _refs(e["POLYLINE"][1])]
            return [("line", p[0] + p[1])] if len(p) == 2 else [("curve", p)] if len(p) > 2 else []
        if "TRIMMED_CURVE" in e:
            return self._trimmed(e["TRIMMED_CURVE"])
        for name in ("CIRCLE", "ELLIPSE"):
            if name in e:
                x, y, big, small, turn = self._round(e[name], name)
                return [("arc", (x, y, big, small, turn, 0.0, 2 * math.pi))]
        if "BEZIER_CURVE" in e:
            return [("curve", bezier_points([self.point(q) for q in _refs(e["BEZIER_CURVE"][2])]))]
        if "COMPOSITE_CURVE" in e:
            out = []
            for q in _refs(e["COMPOSITE_CURVE"][1]):
                v = self.get(q, "COMPOSITE_CURVE_SEGMENT")
                out += self.curves(v[2], depth + 1) if v else []
            return out
        return []

    def _round(self, v, name):
        m = self.axis(v[1])
        big = float(v[2])
        small = big if name == "CIRCLE" else float(v[3])
        return m[4], m[5], big, small, math.atan2(m[2], m[0])

    def _trimmed(self, v):
        base, ahead = self.get(v[1]), v[4] != "F"

        def _end(trim):
            r = _refs(trim)
            return self.point(r[0]) if r else _first(trim, float)

        a, b = _end(v[2]), _end(v[3])
        if a is None or b is None:
            return []
        if "LINE" in base:
            if not isinstance(a, tuple) or not isinstance(b, tuple):
                return []
            return [("line", a + b)]
        for name in ("CIRCLE", "ELLIPSE"):
            if name in base:
                x, y, big, small, turn = self._round(base[name], name)

                def _angle(p):
                    if not isinstance(p, tuple):
                        return math.degrees(p)
                    dx, dy = p[0] - x, p[1] - y
                    c, s = math.cos(turn), math.sin(turn)
                    return math.degrees(math.atan2((-dx * s + dy * c) / (small or 1), (dx * c + dy * s) / (big or 1)))

                return [("arc", _arc(x, y, big, small, math.degrees(turn), _angle(a), _angle(b), not ahead))]
        return []

    # ------------------------------------------------ 見た目
    def _style(self, refs, layer):
        out, seen, queue = Style(layer), set(), list(refs)
        while queue:
            r = queue.pop()
            if r in seen:
                continue
            seen.add(r)
            e = self.get(r)
            if "DRAUGHTING_PRE_DEFINED_COLOUR" in e:
                code = _color_code(e["DRAUGHTING_PRE_DEFINED_COLOUR"][0])
                out.color = COLORS[code - 1][1] if code else out.color
            elif "COLOUR_RGB" in e:
                out.color = tuple(min(max(int(round((c or 0) * 255)), 0), 255) for c in e["COLOUR_RGB"][1:4])
            elif "DRAUGHTING_PRE_DEFINED_CURVE_FONT" in e:
                out.line = _line_name(e["DRAUGHTING_PRE_DEFINED_CURVE_FONT"][0])
            elif "CURVE_STYLE_FONT" in e:
                out.line = "dashed" if _refs(e["CURVE_STYLE_FONT"]) else "continuous"
            elif "LENGTH_MEASURE_WITH_UNIT" in e:
                out.width = _first(e["LENGTH_MEASURE_WITH_UNIT"], float) or out.width
            else:
                queue += [q for v in e.values() for q in _refs(v)]
        return out

    # ------------------------------------------------ たどって図形にする
    def _items(self, items, m, layer, part, path):
        group = {r for q in items for r in self._members(q)}
        before, self.drawn = self.drawn, set()
        for r in items:
            if r not in group:
                self._item(r, m, layer, part, path)
        self.drawn = before

    def _members(self, r):
        """寸法などのまとまりに入っている物（まとまりの中のまとまりも）"""
        out, queue = [], [r]
        while queue:
            inside = [q for q in _refs(self.get(queue.pop(), "DRAUGHTING_CALLOUT") or []) if q not in out]
            out += inside
            queue += inside
        return out

    def _item(self, r, m, layer, part, path):
        self.d.visit()
        if r in path or len(path) > 60 or r in self.hidden:
            return
        try:
            self._show(r, m, layer, part, path)
        except (IndexError, TypeError, ValueError, AttributeError, OverflowError, ZeroDivisionError):
            self.d.warning = True                   # 壊れた図形は飛ばして、残りを読む

    def _show(self, r, m, layer, part, path):
        e, path = self.get(r), path + (r,)
        layer = self.layers.get(int(r), "") or layer
        if "DRAUGHTING_CALLOUT" in e:
            layer = layer or next((self.layers[int(q)] for q in self._members(r) if self.layers.get(int(q))), "")
            for q in _refs(e["DRAUGHTING_CALLOUT"]):
                if q not in self.drawn:             # 寸法の数字は、2つのまとまりに入っていることがある
                    self.drawn.add(q)
                    self._item(q, m, layer, part, path)
            return
        if "STYLED_ITEM" not in e:
            if "MAPPED_ITEM" in e:
                self._mapped(e["MAPPED_ITEM"], m, layer, part, path)
            return
        values = [v for v in e["STYLED_ITEM"] if not isinstance(v, str)]
        if len(values) < 2 or not isinstance(values[1], _Ref):
            return
        looks, goal = _refs(values[0]), values[1]
        e, d = self.get(goal), self.d
        if "MAPPED_ITEM" in e:
            self._mapped(e["MAPPED_ITEM"], m, layer, part, path)
        elif "TEXT_LITERAL_WITH_EXTENT" in e:
            self._words(e["TEXT_LITERAL_WITH_EXTENT"], m, self._style(looks, layer), part)
        elif "ANNOTATION_FILL_AREA" in e:
            self._fill(e["ANNOTATION_FILL_AREA"], looks, m, layer, part)
        elif "DEFINED_SYMBOL" in e:
            self._symbol(e["DEFINED_SYMBOL"], m, self._style(looks, layer), part, self.get(r))
        else:
            curves = self.curves(goal)
            if curves:
                style = self._style(looks, layer)
                for kind, v in curves:
                    d.add(kind, v, m, style, part)
            elif goal not in path:
                self._item(goal, m, layer, part, path)

    def _mapped(self, v, m, layer, part, path):
        source = self.get(v[0], "SYMBOL_REPRESENTATION_MAP")
        figure = self.get(source[1], "DRAUGHTING_SUBFIGURE_REPRESENTATION") if source else None
        if not figure:
            return
        here = _mul(m, _mul(self.target(v[1]), inverse(self.axis(source[0]))))
        name = figure[0] if isinstance(figure[0], str) else ""
        found = re.match(r"\$\$SXF_F\w_(.*)", name, re.S)
        if found:
            self.d.parts.append(Part(found.group(1), here))
            part = len(self.d.parts) - 1
        self._items(_refs(figure[1]), here, layer, part, path + (source[1],))

    def _words(self, v, m, style, part):
        text = v[1] if isinstance(v[1], str) else ""
        extent = self.get(v[6], "PLANAR_EXTENT") if len(v) > 6 else None
        if not text.strip() or not extent:
            return
        name = (v[0] or "").lower() if isinstance(v[0], str) else ""
        side = 1 if "left" in name else 3 if "right" in name else 2
        row = 1 if re.search("middleline|centreline", name) else 2 if re.search("topline|capline", name) else 0
        here, high, wide = self.axis(v[2]), abs(float(extent[2] or 0)), abs(float(extent[1] or 0))
        # P21 では、行ごとに決まった分だけ位置がずれている（共通ライブラリの書き方）。SFC の基点に戻す
        x, y = _at(here, 0.0, (-0.5, 0.5, 1.0)[row] * high)
        font = _first(self.get(v[5], "EXTERNALLY_DEFINED_TEXT_FONT"), str) or ""
        self.d.add("text", _text(x, y, high, wide, math.degrees(math.atan2(here[2], here[0])), row * 3 + side,
                                 v[4] == "DOWN", text, font), m, style, part)

    def _symbol(self, v, m, style, part, owner):
        kind, target = self.get(v[1]), self.get(v[2], "SYMBOL_TARGET")
        if not target:
            return
        here = self.axis(target[1])
        if "PRE_DEFINED_TERMINATOR_SYMBOL" in kind:
            name = kind["PRE_DEFINED_TERMINATOR_SYMBOL"][0].lower()
            codes = ("blanked arrow", "blanked box", "blanked dot", "dimension origin", "filled box", "filled arrow",
                     "filled dot", "integral symbol", "open arrow", "slash", "unfilled arrow")
            code = codes.index(name) + 1 if name in codes else 9
            way = (here[0], here[2])
            line = self.get(next(iter(_refs(owner.get("TERMINATOR_SYMBOL"))), None), "STYLED_ITEM")
            if "LEADER_TERMINATOR" in owner and line and isinstance(line[-1], _Ref):
                # 引き出し線の印の向きは、書いたソフトで逆のことがあるので、線の形から決める
                points = [q for c in self.curves(line[-1]) for q in _outline(*c)]
                if len(points) > 1:
                    if math.dist(points[0], here[4:]) > math.dist(points[-1], here[4:]):
                        points.reverse()
                    way = (points[0][0] - points[1][0], points[0][1] - points[1][1])
            self.d.arrow(m, here[4:], way, float(target[2] or 1.0), code, style, part)
            return
        if "PRE_DEFINED_POINT_MARKER_SYMBOL" not in kind:
            self.d.skipped["symbol"] += 1
        self.d.add("point", here[4:], m, style, part)

    def _fill(self, v, looks, m, layer, part):
        d, loops = self.d, []
        for r in _refs(v[1]):
            loop = join_loops([_outline(*s) for s in self.curves(r)])
            if len(loop) > 2:
                loops.append(loop)
        if not loops:
            return
        styles = [q for r in looks for p in _refs(self.get(r, "PRESENTATION_STYLE_ASSIGNMENT") or [])
                  for q in _refs((self.get(p, "FILL_AREA_STYLE") or [None, []])[1])]
        for q in styles:
            e = self.get(q)
            if "FILL_AREA_STYLE_COLOUR" in e:
                d.add("fill", loops, m, self._style(_refs(e["FILL_AREA_STYLE_COLOUR"]), layer), part)
            elif "FILL_AREA_STYLE_HATCHING" in e:
                w = e["FILL_AREA_STYLE_HATCHING"]
                repeat = self.get(w[2], "ONE_DIRECTION_REPEAT_FACTOR")
                vector = self.get(repeat[1], "VECTOR") if repeat else None
                if vector:
                    way = self.get(vector[1], "DIRECTION")
                    long = math.hypot(*way[1][:2]) if way else 1.0
                    # 向きの長さと倍率のどちらかに、間隔が入っている
                    gap = float(vector[2]) * (long if abs(float(vector[2]) - 1.0) < 1e-9 else 1.0)
                    d.hatch(loops, m, self.point(w[3]), gap, math.degrees(float(w[5] or 0)),
                            self._style([w[1]], layer), part)
            elif "area_control" not in str(e).lower():
                d.skipped["hatch"] += 1


# ================================================================ 書く
def nearest_color(rgb):
    """近い色の番号。黒は、背景が黒いCADで見えなくなるので、白（印刷では黒）にする"""
    if max(rgb) < 60 or min(rgb) > 235:
        return 8
    return min(range(2, 17), key=lambda i: 1e9 if i == 8 else sum((a - b) ** 2 for a, b in zip(rgb, COLORS[i - 1][1])))


def text_width(text, high):
    return high * sum(1.0 if ord(c) > 0xFF and not 0xFF61 <= ord(c) <= 0xFF9F else 0.5 for c in text)


def _deg(radians):
    out = math.degrees(radians) % 360.0
    return 0.0 if out > 360.0 - 1e-9 else out


class Writer:
    """部分図を1つ置いた図面を作る。図形の座標は実寸の mm、place は部分図の原点を置く用紙の位置"""

    def __init__(self, paper=3, scale=1.0, place=(0.0, 0.0), title="", name="1"):
        self.paper, self.scale, self.place = paper, float(scale), place
        self.title, self.name = title or "drawing", name
        self.layers, self.items = [], []

    def _add(self, kind, layer, color, line, width, v):
        if layer not in self.layers:
            if len(self.layers) >= 255 and layer != "OTHERS":
                return self._add(kind, "OTHERS", color, line, width, v)
            self.layers.append(layer)
        code = min(range(len(WIDTHS)), key=lambda i: abs(WIDTHS[i] - width)) + 1
        self.items.append((kind, self.layers.index(layer) + 1, color, line, code, v))

    def line(self, x0, y0, x1, y1, layer, color=8, line=1, width=0.25):
        if math.hypot(x1 - x0, y1 - y0) >= 1e-6:
            self._add("line", layer, color, line, width, (x0, y0, x1, y1))

    def curve(self, points, layer, color=8, line=1, width=0.25):
        p = [q for i, q in enumerate(points) if i == 0 or math.dist(q, points[i - 1]) > 1e-9]
        if len(p) == 2:
            self.line(*p[0], *p[1], layer, color, line, width)
        elif len(p) > 2:
            self._add("curve", layer, color, line, width, p)

    def arc(self, x, y, big, small, turn, start, sweep, layer, color=8, line=1, width=0.25):
        if big < 1e-6 or abs(sweep) < 1e-9:
            return
        if small < 1e-6:
            self.curve(arc_points((x, y, big, small, turn, start, sweep)), layer, color, line, width)
            return
        self._add("arc", layer, color, line, width, (x, y, big, small, turn, start, sweep))

    def text(self, x, y, text, high, degrees, layer, color=8):
        if text.strip():
            self._add("text", layer, color, 1, 0.25, (x, y, text, high, degrees % 360.0))

    def point(self, x, y, layer, color=8):
        self._add("point", layer, color, 1, 0.25, (x, y))

    def _tables(self):
        used = [sorted({i[k] for i in self.items}) for k in (2, 3, 4)]
        return [u or [d] for u, d in zip(used, (8, 1, 3))]

    def _sheet(self):
        name, wide, high = PAPERS[self.paper]
        return (self.paper if self.paper in SHEETS else 9), wide, high

    # ------------------------------------------------ SFC
    def sfc(self, file_name="drawing.sfc"):
        rows = []

        def _s(text):
            return "\\'" + text.replace("\\", "\\\\").replace("\r", " ").replace("\n", " ") + "\\'"

        def _put(name, *values):
            rows.append(f"/*SXF\r\n#{(len(rows) + 1) * 10} = {name}_feature(" + ",".join(
                v if v.startswith("\\'") else f"'{v}'" for v in values) + ")\r\nSXF*/\r\n\r\n")

        n = "{:.6f}".format
        a = "{:.13f}".format
        colors, lines, widths = self._tables()
        for c in colors:
            _put("pre_defined_colour", _s(COLORS[c - 1][0]))
        for c in lines:
            _put("pre_defined_font", _s(LINES[c - 1]))
        for c in widths:
            _put("width", n(WIDTHS[c - 1]))
        _put("text_font", _s("ＭＳ ゴシック"))
        for kind, layer, color, line, width, v in self.items:
            head = [str(layer), str(color), str(line), str(width)]
            if kind == "line":
                _put("line", *head, *map(n, v))
            elif kind == "curve":
                _put("polyline", *head, str(len(v)), *("(" + ",".join(n(p[k]) for p in v) + ")" for k in (0, 1)))
            elif kind == "arc":
                x, y, big, small, turn, start, sweep = v
                full, same = abs(sweep) >= 2 * math.pi - 1e-9, abs(big - small) < 1e-9 * big
                back = "1" if sweep < 0 else "0"
                if same and full:
                    _put("circle", *head, n(x), n(y), n(big))
                elif same:
                    _put("arc", *head, n(x), n(y), n(big), back, a(_deg(turn + start)), a(_deg(turn + start + sweep)))
                elif full:
                    _put("ellipse", *head, n(x), n(y), n(big), n(small), a(_deg(turn)))
                else:
                    _put("ellipse_arc", *head, n(x), n(y), n(big), n(small), back, a(_deg(turn)), a(_deg(start)),
                         a(_deg(start + sweep)))
            elif kind == "text":
                x, y, text, high, degrees = v
                _put("text_string", head[0], head[1], "1", _s(text), n(x), n(y), n(high), n(text_width(text, high)),
                     n(0.0), a(degrees), a(0.0), "1", "1")
            else:
                _put("point_marker", head[0], head[1], n(v[0]), n(v[1]), "4", a(0.0), a(1.0))
        k = "{:.14f}".format(1.0 / self.scale)
        _put("sfig_org", _s(self.name), "1")
        _put("sfig_locate", "0", _s(self.name), n(self.place[0]), n(self.place[1]), a(0.0), k, k)
        kind, wide, high = self._sheet()
        _put("drawing_sheet", _s(self.title), str(kind), "1", str(wide), str(high))
        for layer in self.layers:
            _put("layer", _s(layer), "1")
        text = self._head("SCADEC level2 feature_mode", file_name, lambda t: t.replace("'", "''")) + "\r\n" + "".join(rows)
        return (text + "ENDSEC;\r\nEND-ISO-10303-21;\r\n").encode("cp932", "replace")

    @staticmethod
    def _head(mode, file_name, clean):
        t = time.localtime()
        now = f"{t.tm_year}-{t.tm_mon}-{t.tm_mday}T{t.tm_hour}:{t.tm_min}:{t.tm_sec}"
        return ("ISO-10303-21;\r\nHEADER;\r\n"
                f"FILE_DESCRIPTION(('{mode}'),\r\n        '2;1');\r\n"
                f"FILE_NAME('{clean(file_name)}',\r\n        '{now}',\r\n        (''),\r\n        (''),\r\n"
                "        'ClickFactory$$3.0',\r\n        'FreeCAD',\r\n        '');\r\n"
                "FILE_SCHEMA(('ASSOCIATIVE_DRAUGHTING'));\r\nENDSEC;\r\nDATA;\r\n")

    # ------------------------------------------------ P21
    def p21(self, file_name="drawing.p21"):
        g = _Graph()
        colors, lines, widths = self._tables()
        unit = g.group(("LENGTH_UNIT", ""), ("NAMED_UNIT", "*"), ("SI_UNIT", ".MILLI.,.METRE."))
        angle = g.group(("NAMED_UNIT", "*"), ("PLANE_ANGLE_UNIT", ""), ("SI_UNIT", "$,.RADIAN."))
        space = g.group(("GEOMETRIC_REPRESENTATION_CONTEXT", "2"),
                        ("GLOBAL_UNIT_ASSIGNED_CONTEXT", f"(#{angle},#{unit})"), ("REPRESENTATION_CONTEXT", "'ID1','2D'"))
        color_id = {c: g.put("DRAUGHTING_PRE_DEFINED_COLOUR", _q(COLORS[c - 1][0])) for c in colors}
        line_id = {c: g.put("DRAUGHTING_PRE_DEFINED_CURVE_FONT", _q(LINES[c - 1])) for c in lines}
        width_id = {c: g.put("LENGTH_MEASURE_WITH_UNIT", f"POSITIVE_LENGTH_MEASURE({WIDTHS[c - 1]:.6f}),#{unit}") for c in widths}
        source = g.put("EXTERNAL_SOURCE", "IDENTIFIER('scadec')")
        font = g.put("EXTERNALLY_DEFINED_TEXT_FONT", f"IDENTIFIER({_q('ＭＳ ゴシック')}),#{source}")
        styles, members, inside = {}, {}, []
        for kind, layer, color, line, width, v in self.items:
            if kind == "text":
                item = self._p21_text(g, v, color_id[color], font)
            elif kind == "point":
                look = g.put("SYMBOL_STYLE", f"' ',#{g.put('SYMBOL_COLOUR', f'#{color_id[color]}')}")
                spot = g.put("SYMBOL_TARGET", f"' ',#{g.axis(*v)},{_r(1.0)},{_r(1.0)}")
                mark = g.put("PRE_DEFINED_POINT_MARKER_SYMBOL", "'dot'")
                goal = g.put("DEFINED_SYMBOL", f"' ',#{mark},#{spot}")
                item = g.styled("ANNOTATION_SYMBOL_OCCURRENCE", g.put("PRESENTATION_STYLE_ASSIGNMENT", f"(#{look})"), goal)
            else:
                key = (color, line, width)
                if key not in styles:
                    look = g.put("CURVE_STYLE", f"' ',#{line_id[line]},#{width_id[width]},#{color_id[color]}")
                    styles[key] = g.put("PRESENTATION_STYLE_ASSIGNMENT", f"(#{look})")
                item = g.styled("ANNOTATION_CURVE_OCCURRENCE", styles[key], self._p21_curve(g, kind, v))
            inside.append(item)
            members.setdefault(layer, []).append(item)
        zero, label = g.axis(0.0, 0.0), _q("$$SXF_FM_" + self.name)
        figure = g.put("DRAUGHTING_SUBFIGURE_REPRESENTATION", f"{label},({_list(inside + [zero])}),#{space}")
        source = g.put("SYMBOL_REPRESENTATION_MAP", f"#{zero},#{figure}")
        spot = g.put("SYMBOL_TARGET", f"' ',#{g.axis(*self.place)},{_r(1 / self.scale)},{_r(1 / self.scale)}")
        goal = g.group(("ANNOTATION_SYMBOL", ""), ("GEOMETRIC_REPRESENTATION_ITEM", ""),
                       ("MAPPED_ITEM", f"#{source},#{spot}"), ("REPRESENTATION_ITEM", "' '"))
        none = g.put("PRESENTATION_STYLE_ASSIGNMENT", "(NULL_STYLE(.NULL.))")
        placed = g.group(("ANNOTATION_OCCURRENCE", ""), ("ANNOTATION_SUBFIGURE_OCCURRENCE", ""),
                         ("ANNOTATION_SYMBOL_OCCURRENCE", ""), ("DRAUGHTING_ANNOTATION_OCCURRENCE", ""),
                         ("GEOMETRIC_REPRESENTATION_ITEM", ""), ("REPRESENTATION_ITEM", label),
                         ("STYLED_ITEM", f"(#{none}),#{goal}"))
        plan = g.put("DRAWING_DEFINITION", "' ',' '")
        edition = g.put("DRAUGHTING_DRAWING_REVISION", f"'01',#{plan},' '")
        g.put("DRAUGHTING_TITLE", f"(#{edition}),'JAPANESE',{_q(self.title)}")
        kind, wide, high = self._sheet()
        box = g.put("PLANAR_BOX", f"' ',{wide:.6f},{high:.6f},#{g.axis(0.0, 0.0)}")
        name = "FREE" if kind == 9 else f"A{kind}_horizontal"
        sheet = g.put("DRAWING_SHEET_REVISION", f"'{name}',(#{placed},#{box}),#{space},'01'")
        g.put("DRAWING_SHEET_REVISION_USAGE", f"#{sheet},#{edition},'01'")
        g.put("PRESENTATION_SIZE", f"#{sheet},#{box}")
        self._p21_papers(g, edition)
        for name, items in [("$$SXF_dummy_layer_for_subfigure", [placed])] + [
                (self.layers[n - 1], members[n]) for n in sorted(members)]:
            group = g.put("PRESENTATION_LAYER_ASSIGNMENT", f"{_q(name)},' ',({_list(items)})")
            g.put("PRESENTATION_LAYER_USAGE", f"#{group},#{sheet}")
        text = self._head("SCADEC level2 AP202_mode", file_name, lambda t: _q(t)[1:-1])
        text += "".join(f"#{n}={body};\r\n" for n, body in g.rows)
        return (text + "ENDSEC;\r\nEND-ISO-10303-21;\r\n").encode("ascii")

    @staticmethod
    def _p21_papers(g, edition):
        """図面の契約・承認・作成者の欄（中身は空。形として要る）"""
        kind = g.put("CONTRACT_TYPE", "' '")
        g.put("DRAUGHTING_CONTRACT_ASSIGNMENT", f"#{g.put('CONTRACT', _contract(kind))},(#{edition})")
        state = g.put("APPROVAL_STATUS", "' '")
        seal = g.put("APPROVAL", f"#{state},' '")
        day = g.put("CALENDAR_DATE", "{},{},{}".format(time.localtime().tm_year, time.localtime().tm_mday, time.localtime().tm_mon))
        g.put("APPROVAL_DATE_TIME", f"#{day},#{seal}")
        g.put("DRAUGHTING_APPROVAL_ASSIGNMENT", f"#{seal},(#{edition})")
        for role in ("creator", "owner"):
            who = g.put("ORGANIZATION_ROLE", f"'{role}'")
            body = g.put("ORGANIZATION", "$,' ',' '")
            g.put("DRAUGHTING_ORGANIZATION_ASSIGNMENT", f"#{body},#{who},(#{edition})")

    @staticmethod
    def _p21_curve(g, kind, v):
        if kind == "line":
            a, b = g.point(*v[:2]), g.point(*v[2:])
            long = math.hypot(v[2] - v[0], v[3] - v[1])
            way = g.put("DIRECTION", f"' ',({_r((v[2] - v[0]) / long)},{_r((v[3] - v[1]) / long)})")
            vector = g.put("VECTOR", f"' ',#{way},1.000000")
            base = g.put("LINE", f"' ',#{a},#{vector}")
            return g.put("TRIMMED_CURVE", f"' ',#{base},(#{a}),(#{b}),.T.,.CARTESIAN.")
        if kind == "curve":
            return g.put("POLYLINE", f"' ',({_list([g.point(*p) for p in v])})")
        x, y, big, small, turn, start, sweep = v
        if abs(big - small) < 1e-9 * big:
            base = g.put("CIRCLE", f"' ',#{g.axis(x, y)},{big:.6f}")
            start += turn
        else:
            base = g.put("ELLIPSE", f"' ',#{g.axis(x, y, turn)},{big:.6f},{small:.6f}")
        if abs(sweep) >= 2 * math.pi - 1e-9:
            return base
        a, b = (_r(math.radians(_deg(t))) for t in (start, start + sweep))
        return g.put("TRIMMED_CURVE", f"' ',#{base},(PARAMETER_VALUE({a})),(PARAMETER_VALUE({b})),"
                                      f"{'.T.' if sweep > 0 else '.F.'},.PARAMETER.")

    @staticmethod
    def _p21_text(g, v, color, font):
        x, y, text, high, degrees = v
        wide, a = text_width(text, high), math.radians(degrees)
        # 共通ライブラリの書き方に合わせて、下そろえの文字は高さの半分だけ上に置く
        axis = g.axis(x - math.sin(a) * high / 2, y + math.cos(a) * high / 2, a)
        size = g.put("PLANAR_EXTENT", f"' ',{wide:.6f},{high:.6f}")
        goal = g.put("TEXT_LITERAL_WITH_EXTENT",
                     f"'$$SXF_baseline left',{_q(text)},#{axis},'baseline left',.RIGHT.,#{font},#{size}")
        look = g.put("TEXT_STYLE_FOR_DEFINED_FONT", f"#{color}")
        style = g.group(("TEXT_STYLE", f"' ',#{look}"),
                        ("TEXT_STYLE_WITH_BOX_CHARACTERISTICS",
                         f"(BOX_HEIGHT({high:.6f}),BOX_WIDTH({wide:.6f}),BOX_SLANT_ANGLE({_r(0.0)}),BOX_ROTATE_ANGLE({_r(0.0)}))"),
                        ("TEXT_STYLE_WITH_SPACING", "LENGTH_MEASURE(0.000000)"))
        return g.styled("ANNOTATION_TEXT_OCCURRENCE", g.put("PRESENTATION_STYLE_ASSIGNMENT", f"(#{style})"), goal)


def _contract(kind):
    return f"' ',' ',#{kind}"


def _r(value):
    return f"{value:.14f}"


def _list(items):
    return ",".join(f"#{i}" for i in items)


def _q(text):
    """STEP の文字列。英数字のほかは番号で書く"""
    out, wide = [], []

    def _flush():
        if wide:
            out.append("\\X2\\" + "".join(wide).encode("utf-16-be").hex().upper() + "\\X0\\")
            wide.clear()

    for c in text:
        if 0x20 <= ord(c) < 0x7F:
            _flush()
            out.append({"'": "''", "\\": "\\\\"}.get(c, c))
        elif ord(c) > 0x7F and ord(c) <= 0xFFFF and not 0xD800 <= ord(c) <= 0xDFFF:
            wide.append(c)
        else:
            _flush()
            out.append(" " if ord(c) < 0x7F else "?")
    _flush()
    return "'" + ("".join(out) or " ") + "'"


class _Graph:
    def __init__(self):
        self.rows, self.points = [], {}

    def _new(self, body):
        number = (len(self.rows) + 1) * 10
        self.rows.append((number, body))
        return number

    def put(self, name, values):
        return self._new(f"{name}({values})")

    def group(self, *parts):
        return self._new("(\r\n" + "\r\n".join(f"{name}({values})" for name, values in parts) + "\r\n)")

    def point(self, x, y):
        key = f"({x:.6f},{y:.6f})"
        if key not in self.points:
            self.points[key] = self.put("CARTESIAN_POINT", f"' ',{key}")
        return self.points[key]

    def axis(self, x, y, turn=0.0):
        way = self.put("DIRECTION", f"' ',({_r(math.cos(turn))},{_r(math.sin(turn))})")
        return self.put("AXIS2_PLACEMENT_2D", f"' ',#{self.point(x, y)},#{way}")

    def styled(self, name, style, goal):
        parts = [name, "ANNOTATION_OCCURRENCE", "DRAUGHTING_ANNOTATION_OCCURRENCE", "GEOMETRIC_REPRESENTATION_ITEM"]
        parts = sorted(parts)
        return self.group(*((p, "") for p in parts), ("REPRESENTATION_ITEM", "' '"), ("STYLED_ITEM", f"(#{style}),#{goal}"))

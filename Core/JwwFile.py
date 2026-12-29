# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/JwwFile.py
"""Jw_cad の図面（.jww）を読み書きする（FreeCAD を使わない計算だけ）

Jw_cad の作者が公開している「Jw_cadのデータ形式」に沿って作った。
図面の中の座標は用紙の mm で、用紙の中央が原点。実寸は、レイヤグループの縮尺の分母を掛けて求める。
"""
import math
import re
import struct

MAGIC = b"JwwData."
VERSION = 600               # 書き出しに使う版（Jw_cad 6.00 以降で開ける）
PAPERS = {0: ("A0", 1189, 841), 1: ("A1", 841, 594), 2: ("A2", 594, 420), 3: ("A3", 420, 297), 4: ("A4", 297, 210),
          8: ("2A", 1682, 1189), 9: ("3A", 2378, 1682), 10: ("4A", 3364, 2378), 11: ("5A", 4756, 3364),
          12: ("10m", 10000, 7071), 13: ("50m", 50000, 35355), 14: ("100m", 100000, 70711)}
# 線色 0〜9 の標準の色（0 は背景、9 はグレー）
PENS = ((255, 255, 255), (0, 192, 192), (0, 0, 0), (0, 192, 0), (192, 192, 0), (192, 0, 192), (0, 0, 255),
        (0, 128, 128), (255, 0, 128), (128, 128, 128))
MAX_FIGURES = 2000000       # 部品を展開したときの上限（壊れたファイルで止まらなくなるのを防ぐ）
KINDS = ("CDataSen", "CDataEnko", "CDataTen", "CDataMoji", "CDataSolid", "CDataBlock", "CDataSunpou")


class JwwError(Exception):
    pass


# ================================================================ 読む
class _Reader:
    def __init__(self, data):
        self.d, self.at, self.names, self.version = data, 0, [None], 0

    def get(self, form):
        size = struct.calcsize("<" + form)
        if self.at + size > len(self.d):
            raise JwwError("end of file")
        out = struct.unpack_from("<" + form, self.d, self.at)
        self.at += size
        return out if len(out) > 1 else out[0]

    def take(self, size):
        if size < 0 or self.at + size > len(self.d):
            raise JwwError("end of file")
        out = self.d[self.at:self.at + size]
        self.at += size
        return out

    def _length(self):
        n = self.get("B")
        if n == 0xFF:
            n = self.get("H")
            if n == 0xFFFF:
                n = self.get("I")
        return n

    def text(self):
        n = self._length()
        if n == 0xFFFE:                             # Ver.7 からの Unicode の文字列
            return self.take(self._length() * 2).decode("utf-16-le", "replace")
        return self.take(n).decode("cp932", "replace")

    def count(self):
        n = self.get("H")
        return self.get("I") if n == 0xFFFF else n

    def kind(self):
        """次の図形の種類（MFC の CArchive の決まり）"""
        tag = self.get("H")
        if tag == 0xFFFF:
            self.get("H")
            name = self.take(self.get("H")).decode("ascii", "replace")
            self.names.append(name)
        else:
            number = self.get("I") if tag == 0x7FFF else ((tag & 0x8000) << 16) | (tag & 0x7FFF)
            if number == 0:
                return None
            number, known = number & 0x7FFFFFFF, number & 0x80000000
            if not known or number >= len(self.names) or not self.names[number]:
                raise JwwError("bad figure tag")
            name = self.names[number]
        self.names.append(None)
        return name


class Style:
    __slots__ = ("curve", "line", "pen", "width", "layer", "group", "flag")

    def moved(self, home):
        out = Style()
        for k in Style.__slots__:
            setattr(out, k, getattr(self, k))
        out.layer, out.group = home.layer, home.group
        return out


class Figure:
    """kind: "line" / "arc" / "point" / "text" / "solid" / "block" / "dim"。中身は v（座標などの並び）"""
    __slots__ = ("kind", "style", "v")

    def __init__(self, kind, style, v):
        self.kind, self.style, self.v = kind, style, v


def _style(r):
    s = Style()
    s.curve, s.line, s.pen = r.get("IBH")
    s.width = r.get("H") if r.version >= 351 else 0
    s.layer, s.group, s.flag = r.get("HHH")
    s.layer, s.group = s.layer & 15, s.group & 15
    return s


def _figure(r, name):
    if name not in KINDS:
        raise JwwError(f"unknown figure {name}")
    s = _style(r)
    if name == "CDataSen":
        return Figure("line", s, r.get("4d"))
    if name == "CDataEnko":
        return Figure("arc", s, r.get("7dI"))
    if name == "CDataTen":
        v = r.get("2dI")
        return Figure("point", s, v + (r.get("I2d") if s.line == 100 else (0, 0.0, 1.0)))
    if name == "CDataMoji":
        return Figure("text", s, r.get("4dI4d") + (r.text(), r.text()))
    if name == "CDataSolid":
        return Figure("solid", s, r.get("8d") + ((r.get("I"),) if s.pen == 10 else (None,)))
    if name == "CDataBlock":
        return Figure("block", s, r.get("5dI"))
    parts = [_figure(r, "CDataSen"), _figure(r, "CDataMoji")]
    if r.version >= 420:
        r.get("H")
        parts += [_figure(r, "CDataSen"), _figure(r, "CDataSen")]
        for _ in range(4):
            _figure(r, "CDataTen")
    return Figure("dim", s, tuple(parts))


def _figures(r, out):
    for _ in range(r.count()):
        name = r.kind()
        if name:
            out.append(_figure(r, name))
    return out


class Drawing:
    def __init__(self):
        self.version, self.memo, self.paper, self.write_group = VERSION, "", 3, 0
        self.scales = [1.0] * 16
        self.group_names, self.layer_names = [""] * 16, [[""] * 16 for _ in range(16)]
        self.group_states, self.layer_states = [2] * 16, [[2] * 16 for _ in range(16)]
        self.colors = {i: c for i, c in enumerate(PENS)}
        self.figures, self.blocks = [], {}
        self.warning = ""

    def color(self, pen):
        """線色の番号の (赤, 緑, 青)。0〜255"""
        return self.colors.get(pen, (0, 0, 0))

    def hidden(self, style):
        """非表示のレイヤにあるか"""
        return self.group_states[style.group] == 0 or self.layer_states[style.group][style.layer] == 0


def _rgb(number):
    return number & 255, (number >> 8) & 255, (number >> 16) & 255


def _header(r, d):
    v = r.version
    d.memo, d.paper = r.text(), r.get("I")
    d.write_group = r.get("I") & 15
    for g in range(16):
        d.group_states[g], _, d.scales[g], _ = r.get("IIdI")
        for n in range(16):
            d.layer_states[g][n] = r.get("II")[0]
    r.take(4 * 21 + 24 + 8 + 40)
    for g in range(16):
        for n in range(16):
            d.layer_names[g][n] = r.text()
    for g in range(16):
        d.group_names[g] = r.text()
    r.take(28 + (16 if v >= 300 else 0) + 4 + 48 + (8 * 28 + 56 if v >= 300 else 4 * 24) + 88)
    for n in range(10):
        d.colors[n] = _rgb(r.get("II")[0])
    r.take(10 * 16 + 8 * 16 + 5 * 20 + 4 * 16 + 11 * 4)
    r.take((60 if v >= 223 else 0) + (32 if v >= 225 else 0) + (8 if v >= 230 else 0))
    if v >= 420:
        for n in range(257):
            d.colors[100 + n] = _rgb(r.get("II")[0])
        for _ in range(257):
            r.text()
            r.take(16)
        r.take(33 * 16)
        for _ in range(33):
            r.text()
            r.take(84)
    r.take(10 * 28 + 32 + 16 + 4 + 48)


def read(data):
    if data[:8] != MAGIC:
        raise JwwError("format")
    r, d = _Reader(data), Drawing()
    r.at = 8
    d.version = r.version = r.get("I")
    try:
        _header(r, d)
        body = r.at
        n = r.count()
        good = n == 0 or (r.get("H") == 0xFFFF and r.d[r.at + 4:r.at + 9] == b"CData")
        r.at = body
        if not good:
            raise JwwError("header")
    except JwwError:                    # 知らない版でも、図形の始まりを探して読む
        found = re.search(rb"\xff\xff[\x00-\xff]{2}[\x08-\x0b]\x00CData", data[100:], re.S)
        if not found:
            raise JwwError("format") from None
        r.at = 100 + found.start() - 2
        if data[r.at - 4:r.at - 2] == b"\xff\xff":
            r.at -= 4
    try:
        _figures(r, d.figures)
        for _ in range(r.count()):
            if r.kind() != "CDataList":
                raise JwwError("bad block list")
            _style(r)
            number = r.get("III")[0]
            r.text()
            d.blocks[number] = []
            _figures(r, d.blocks[number])
    except JwwError as e:               # 途中で読めなくなっても、そこまでは使う
        if not d.figures:
            raise
        d.warning = str(e)
    return d


# ---------------------------------------------------------------- 図形をばらす
def _mul(a, b):
    """2つの変形 (a, b, c, d, x, y) をまとめる。x' = a*x + b*y + x0、y' = c*x + d*y + y0"""
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[0] * b[4] + a[1] * b[5] + a[4], a[2] * b[4] + a[3] * b[5] + a[5])


def _at(m, x, y):
    return m[0] * x + m[1] * y + m[4], m[2] * x + m[3] * y + m[5]


def _move_arc(m, x, y, r, start, sweep, tilt, flat):
    """円弧・楕円弧の変形。戻り値: (中心 x, y, 長い半径, 短い半径, 長い半径の向き, 始まり, 進む角度)"""
    c, s, short = math.cos(tilt), math.sin(tilt), r * flat
    ux, uy = m[0] * r * c + m[1] * r * s, m[2] * r * c + m[3] * r * s
    vx, vy = -m[0] * short * s + m[1] * short * c, -m[2] * short * s + m[3] * short * c
    x, y = _at(m, x, y)
    # 中心 + u cos t + v sin t の形から、長い軸と短い軸を求める
    p, q = 2 * (ux * vx + uy * vy), ux * ux + uy * uy - vx * vx - vy * vy
    turn = 0.0 if math.hypot(p, q) < 1e-9 * (ux * ux + uy * uy) else 0.5 * math.atan2(p, q)
    c, s = math.cos(turn), math.sin(turn)
    ax, ay, bx, by = ux * c + vx * s, uy * c + vy * s, -ux * s + vx * c, -uy * s + vy * c
    big, small = math.hypot(ax, ay), math.hypot(bx, by)
    start -= turn
    if ax * by - ay * bx < 0:                       # 裏返しになったら、回る向きも逆にする
        start, sweep = -start, -sweep
    if sweep < 0:
        start, sweep = start + sweep, -sweep
    return x, y, big, small, math.atan2(ay, ax), start, sweep


def arc_points(arc, step=math.pi / 36):
    x, y, big, small, turn, start, sweep = arc
    n = max(int(math.ceil(abs(sweep) / step)), 2)
    c, s = math.cos(turn), math.sin(turn)
    out = []
    for i in range(n + 1):
        t = start + sweep * i / n
        a, b = big * math.cos(t), small * math.sin(t)
        out.append((x + a * c - b * s, y + a * s + b * c))
    return out


def _solid(m, s, v):
    """塗りつぶしの輪郭の一覧 [外側, 穴...]"""
    if s.line < 101:
        p = [_at(m, v[i], v[i + 1]) for i in (0, 4, 6, 2)]
        out = [q for i, q in enumerate(p) if math.dist(q, p[i - 1]) > 1e-9]
        return [out] if len(out) > 2 else []
    x, y, r, flat, tilt, start, sweep, mode = v[:8]
    full = abs(sweep) < 1e-12 or abs(sweep) >= 2 * math.pi - 1e-9 or (s.line == 101 and mode == 100)
    if s.line not in (101, 105, 106) or r <= 0:
        return []

    def _arc(radius):
        return arc_points(_move_arc(m, x, y, radius, start, 2 * math.pi if full else sweep, tilt, flat))

    outer = _arc(r)
    if s.line in (105, 106):
        if mode <= 0:
            return [outer[:-1]]
        return [outer[:-1], _arc(mode)[:-1]] if full else [outer + _arc(mode)[::-1]]
    if full:
        return [outer[:-1]]
    if mode == 5:
        return [outer]
    if mode == -1:                                  # 円弧の外側（両端の接線の交点まで）
        half = min(abs(sweep) / 2, 1.5)
        return [outer + [arc_points(_move_arc(m, x, y, r / math.cos(half), start + sweep / 2, 1e-9, tilt, flat))[0]]]
    return [outer + [_at(m, x, y)]]


def flatten(drawing, scale=None, corner=True):
    """図面の中の図形を、部品（ブロック）を展開しながら1つずつ返す。corner なら用紙の左下を原点にする。
    scale が None なら、レイヤグループごとの縮尺で実寸にする。数を渡すと、全部をその倍率にする。

    (種類, Style, 中身): "line" (x0, y0, x1, y1) / "arc" 7つの数（_move_arc と同じ） / "point" (x, y)
    "text" (x, y, 向き(度), 高さ, 幅, 書体, 文字) / "fill" (輪郭の一覧, 色または None)
    """
    left = [MAX_FIGURES]
    _, wide, _ = PAPERS.get(drawing.paper, PAPERS[3])
    ox, oy = (wide / 2.0, wide / 2.0 / math.sqrt(2.0)) if corner else (0.0, 0.0)     # Jw_cad の DXF と同じ置き方

    def _walk(figures, m, home, depth):
        for f in figures:
            left[0] -= 1
            if left[0] < 0:
                raise JwwError("too many figures")
            s, v = f.style, f.v
            if home is not None:                    # 部品の中の図形は、部品を置いたレイヤに入れる
                s = s.moved(home)
            else:
                k = drawing.scales[s.group] if scale is None else scale
                m = (k, 0.0, 0.0, k, k * ox, k * oy)
            if f.kind == "line":
                yield "line", s, _at(m, v[0], v[1]) + _at(m, v[2], v[3])
            elif f.kind == "arc":
                x, y, r, start, sweep, tilt, flat, full = v
                if r > 0:
                    yield "arc", s, _move_arc(m, x, y, r, 0.0 if full else start,
                                              2 * math.pi if full else sweep, tilt, flat)
            elif f.kind == "point":
                if not v[2]:                        # 仮点は印刷されないので入れない
                    yield "point", s, _at(m, v[0], v[1])
            elif f.kind == "text":
                if not v[10] or v[10].startswith("^@") or (v[0] == 0 and v[1] == -1000):
                    continue                        # 画像の置き場所や印刷の設定が、文字として入っている
                a = math.radians(v[8])
                c, n = math.cos(a), math.sin(a)
                turn = math.degrees(math.atan2(m[2] * c + m[3] * n, m[0] * c + m[1] * n))
                yield "text", s, _at(m, v[0], v[1]) + (
                    turn, v[6] * math.hypot(m[1], m[3]), v[5] * math.hypot(m[0], m[2]), v[9], v[10])
            elif f.kind == "solid":
                loops = _solid(m, s, v)
                if loops:
                    yield "fill", s, (loops, None if v[8] is None else _rgb(v[8]))
                elif s.line == 111 and v[2] > 0:
                    x, y, r, flat, tilt, start, sweep, mode = v[:8]
                    yield "arc", s, _move_arc(m, x, y, r, start, 2 * math.pi if mode == 100 else sweep, tilt, flat)
            elif f.kind == "dim":
                parts = [p for i, p in enumerate(v) if i < 2 or math.dist(p.v[:2], p.v[2:4]) > 1e-9]
                yield from _walk(parts, m, s, depth + 1)
            elif f.kind == "block" and depth < 32:
                x, y, sx, sy, a, number = v
                c, n = math.cos(a), math.sin(a)
                yield from _walk(drawing.blocks.get(number, []), _mul(m, (c * sx, -n * sy, n * sx, c * sy, x, y)),
                                 s, depth + 1)

    yield from _walk(drawing.figures, None, None, 0)


# ================================================================ 書く
def _string(text):
    data = text.encode("cp932", "replace")
    n = len(data)
    if n < 0xFF:
        return struct.pack("<B", n) + data
    if n < 0xFFFE:
        return struct.pack("<BH", 0xFF, n) + data
    return struct.pack("<BHI", 0xFF, 0xFFFF, n) + data


def nearest_pen(rgb):
    """いちばん近い線色の番号（1〜8）。rgb は 0〜255"""
    return min(range(1, 9), key=lambda i: sum((a - b) ** 2 for a, b in zip(PENS[i], rgb)))


# 線種 2〜9（点線3つ、一点鎖線2つ、二点鎖線2つ、補助線）と、倍長線種: (模様, 点の数, 画面の間隔, 印刷の間隔)
_LINES = ((0x99999999, 4, 1, 10), (0xC3C3C3C3, 8, 1, 10), (0xE7E7E7E7, 8, 1, 10), (0xF9A0F99F, 16, 1, 10),
          (0xFFF99FFF, 32, 1, 10), (0xF24FF24F, 16, 1, 10), (0xFFF24FFF, 32, 1, 10), (0x22222222, 4, 1, 10))
_LONG_LINES = ((0xFFF99FFF, 32, 2, 20), (0xFFF24FFF, 32, 2, 20), (0xFFFE7FFF, 32, 2, 20), (0xFFFE7FFF, 32, 4, 40))


def _make_header(d):
    out = [MAGIC, struct.pack("<I", VERSION), _string(d.memo), struct.pack("<II", d.paper, 0)]

    def add(form, *values):
        out.append(struct.pack("<" + form, *values))

    for g in range(16):
        add("IIdI", 3 if g == 0 else 2, 0, d.scales[g], 0)
        for n in range(16):
            add("II", 3 if n == 0 else 2, 0)
    add("20Ii", *[0] * 21)                          # ダミー、寸法の設定、線描画の最大幅
    add("3d2I", 0, 0, 1, 0, 0)                      # プリンタの原点と倍率、設定、目盛
    add("5d", 15, 5, 5, 0, 0)
    for g in range(16):
        out.extend(_string(name) for name in d.layer_names[g])
    out.extend(_string(name) for name in d.group_names)
    add("2dId2dI", 4, 36, 0, 0, 0, 50, 0)           # 日影、天空図、2.5D
    add("6d", 1, 0, 0, 1, 0, 0)                     # 画面の倍率、範囲記憶
    for _ in range(8):
        add("3dI", 1, 0, 0, 0xFFFFFFFF)
    add("3dI3dI", 0, 0, 0, 0, 0, 0, 0, 1)
    add("11d", *[0] * 11)                           # 複線の間隔
    colors = [r | g << 8 | b << 16 for r, g, b in PENS]
    for color in colors:
        add("II", color, 1)
    for color in colors:
        add("IId", color, 1, 0.5)
    for row in _LINES:
        add("4I", *row)
    for n in range(5):
        add("5I", 0xCCB2CCAA, 1 if n < 2 else 2, n + 3, 1 if n < 2 else 2, 5 * (n + 1))
    for row in _LONG_LINES:
        add("4I", *row)
    add("11I", 0, 0, 0, 0, 0, 0, 1, 1, 0, 0, 10)    # 描き方と印刷の設定
    add("5I5d", 0, 0, 0, 0, 0, 2000, 1000000, 1000000, 1000000, 35.264389682754654)
    add("4d2I", 0, 0, 0, 0, 0, 0x808080)
    for n in range(257):                            # SXF の線色と線種は、番号だけ合わせておく
        add("II", colors[n] if 0 < n < 9 else 0, 18)
    for n in range(257):
        out.append(_string(""))
        add("IId", colors[n] if 0 < n < 9 else 0, 18, 0.18)
    for n in range(33):
        add("4I", *((0, 0, 0, 0) if n == 0 else (0xFFFFFFFF, 32, 1, 10)))
    for n in range(33):
        out.append(_string(""))
        add("I10d", 0, *[0] * 10)
    for size, gap, pen in ((2, 0, 1), (2.5, 0, 1), (3, 0.5, 2), (4, 0.5, 2), (5, 0.5, 3), (6, 0.5, 3), (7, 1, 4),
                           (8, 1, 4), (9, 1, 5), (10, 1, 5)):
        add("3dI", size, size, gap, pen)
    add("3d2I", 3, 3, 0.5, 2, 3)
    add("2dI6d", 5, 0, 0, -1, 0, 1, -1, 0, 1)
    return b"".join(out)


class Writer:
    """図形を足して write() でファイルの中身にする。座標は用紙の mm（用紙の中央が原点）"""

    def __init__(self, paper=3, scale=1.0, memo=""):
        self.head = Drawing()
        self.head.paper, self.head.memo = paper, memo
        self.head.scales = [float(scale)] * 16
        self.items, self.next_curve = [], 1

    def name_layer(self, layer, name):
        self.head.layer_names[0][layer] = name

    def curve(self):
        """ひとつながりの曲線であることを示す番号"""
        self.next_curve += 1
        return self.next_curve - 1

    def _add(self, name, form, values, layer, pen, line, curve=0, tail=b""):
        self.items.append((name, struct.pack("<IBHHHHH" + form, curve, line, pen, 0, layer, 0, 0, *values) + tail))

    def line(self, x0, y0, x1, y1, layer=0, pen=2, line=1, curve=0):
        self._add("CDataSen", "4d", (x0, y0, x1, y1), layer, pen, line, curve)

    def arc(self, x, y, big, small, turn, start, sweep, layer=0, pen=2, line=1):
        full = abs(sweep) >= 2 * math.pi - 1e-9
        self._add("CDataEnko", "7dI", (x, y, big, 0.0 if full else start % (2 * math.pi),
                                       2 * math.pi if full else sweep, turn, small / big, int(full)), layer, pen, line)

    def point(self, x, y, layer=0, pen=2):
        self._add("CDataTen", "2dI", (x, y, 0), layer, pen, 1)

    def text(self, x, y, text, height, turn=0.0, layer=0, pen=2):
        """height は文字の高さ（用紙の mm）、turn は向き（度）"""
        text = text.replace("²", "^u2").replace("³", "^u3")     # Jw_cad での上付き文字の書き方
        cells = sum(len(c.encode("cp932", "replace")) for c in text)
        long, a = cells * height / 2.0, math.radians(turn)
        self._add("CDataMoji", "4dI4d", (x, y, x + long * math.cos(a), y + long * math.sin(a), 0,
                                         height, height, 0.0, turn),
                  layer, pen, 1, tail=_string("ＭＳ ゴシック") + _string(text))

    def write(self):
        out, known, number, n = [_make_header(self.head)], {}, 0, len(self.items)
        out.append(struct.pack("<H", n) if n < 0xFFFF else struct.pack("<HI", 0xFFFF, n))
        for name, body in self.items:
            if name not in known:
                number += 1
                known[name] = number
                out.append(struct.pack("<HHH", 0xFFFF, VERSION, len(name)) + name.encode("ascii"))
            elif known[name] < 0x7FFF:
                out.append(struct.pack("<H", 0x8000 | known[name]))
            else:
                out.append(struct.pack("<HI", 0x7FFF, 0x80000000 | known[name]))
            number += 1
            out.append(body)
        out.append(struct.pack("<H", 0))            # 部品の定義はなし
        return b"".join(out)

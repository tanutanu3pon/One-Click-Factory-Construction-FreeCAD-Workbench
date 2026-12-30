# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/DxfFile.py
"""DXF を速く読み、軽い DXF を書く。画層は「見えるかどうか」にだけ使い、図形は平面（XY）にそろえる"""
import math
import re
import struct
from collections import Counter

from Core.JwwFile import _move_arc
from Core.LineWork import arc_at

UNITS = {1: 25.4, 2: 304.8, 3: 1609344.0, 4: 1.0, 5: 10.0, 6: 1000.0, 7: 1000000.0, 8: 0.0000254, 9: 0.0254,
         10: 914.4, 13: 0.001, 14: 100.0}
SAME = (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0)      # 3行4列の変形
DEEPEST = 24


class DxfError(Exception):
    pass


class Drawing:
    def __init__(self):
        self.header, self.layers, self.blocks = {}, {}, {}
        self.model, self.paper = [], []             # (種類, 番号の一覧, 値の一覧)
        self.encoding = "cp932"
        self.skipped = Counter()

    def unit(self):
        """1目盛りが何 mm か。書いていなければ None"""
        try:
            return UNITS.get(int(self.header.get("$INSUNITS", ("0",))[0]))
        except ValueError:
            return None

    def text(self, raw):
        """文字の番号（latin-1 で持っている）を、本当の文字に直す"""
        raw = str(raw)
        if not raw.isascii():
            data = raw.encode("latin-1", "replace")
            for name in dict.fromkeys(("utf-8", self.encoding, "cp932")):
                try:
                    raw = data.decode(name)
                    break
                except (UnicodeDecodeError, LookupError):
                    continue
            else:
                raw = data.decode(self.encoding, "replace")
        if "\\" in raw:
            raw = re.sub(r"\\[Uu]\+([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), raw)
            raw = re.sub(r"\\[Mm]\+([1-5])([0-9A-Fa-f]{4})", _wide_letter, raw)
        return raw


def _wide_letter(m):
    page = {"1": "cp932", "2": "cp950", "3": "cp949", "4": "johab", "5": "cp936"}[m.group(1)]
    return bytes.fromhex(m.group(2)).decode(page, "replace")


# ---------------------------------------------------------------- 読む
def _split_text(data):
    lines = data.decode("latin-1").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    codes = [c.strip() for c in lines[0::2]]
    values = lines[1::2]
    while codes and not codes[-1]:
        codes.pop()
    del codes[len(values):]
    return codes, values


def _split_binary(data):
    codes, values, at, end = [], [], 22, len(data)
    short = data[at:at + 1] == b"\0" and data[at + 1:at + 2] != b"\0"       # R12 までは番号が1バイト
    while at < end:
        if short:
            code, at = data[at], at + 1
            if code == 255:
                code, at = struct.unpack_from("<H", data, at)[0], at + 2
        else:
            code, at = struct.unpack_from("<H", data, at)[0], at + 2
        if 10 <= code <= 59 or 110 <= code <= 149 or 210 <= code <= 239 or 460 <= code <= 469 or 1010 <= code <= 1059:
            value, at = struct.unpack_from("<d", data, at)[0], at + 8
        elif 60 <= code <= 79 or 170 <= code <= 179 or 270 <= code <= 289 or 370 <= code <= 389 \
                or 400 <= code <= 409 or 1060 <= code <= 1070:
            value, at = struct.unpack_from("<h", data, at)[0], at + 2
        elif 90 <= code <= 99 or 420 <= code <= 429 or 440 <= code <= 459 or code == 1071:
            value, at = struct.unpack_from("<i", data, at)[0], at + 4
        elif 160 <= code <= 169:
            value, at = struct.unpack_from("<q", data, at)[0], at + 8
        elif 290 <= code <= 299:
            value, at = data[at], at + 1
        elif 310 <= code <= 319 or code == 1004:
            value, at = "", at + 1 + data[at]
        else:
            stop = data.index(b"\0", at)
            value, at = data[at:stop].decode("latin-1"), stop + 1
        codes.append(str(code))
        values.append(value)
    return codes, values


def read(data):
    """DXF の中身（bytes）を読む"""
    try:
        if data.startswith(b"AutoCAD Binary DXF"):
            codes, values = _split_binary(data)
        else:
            if data.startswith(b"\xef\xbb\xbf"):
                data = data[3:]
            codes, values = _split_text(data)
    except (struct.error, IndexError, ValueError) as e:
        raise DxfError(str(e))
    starts = [i for i, c in enumerate(codes) if c == "0"]
    if not starts:
        raise DxfError("no DXF tags")
    starts.append(len(codes))
    d = Drawing()
    section, block, table = "", None, ""
    seen = False
    for s, e in zip(starts, starts[1:]):
        kind = str(values[s]).strip().upper()
        if kind == "SECTION":
            section = str(values[s + 1]).strip().upper() if e > s + 1 else ""
            seen = True
            if section == "HEADER":
                _header(d, codes[s:e], values[s:e])
        elif kind == "ENDSEC":
            section = ""
        elif section == "TABLES":
            if kind == "LAYER":
                tags = dict(zip(codes[s:e], values[s:e]))
                d.layers[_key(tags.get("2", ""))] = (_int(tags.get("62", 7)) < 0, bool(_int(tags.get("70", 0)) & 1))
        elif section == "BLOCKS":
            if kind == "BLOCK":
                tags = dict(zip(codes[s:e], values[s:e]))
                block = []
                d.blocks[_key(tags.get("2", ""))] = (
                    (_float(tags.get("10")), _float(tags.get("20")), _float(tags.get("30"))), block)
            elif kind == "ENDBLK":
                block = None
            elif block is not None:
                block.append((kind, codes[s + 1:e], values[s + 1:e]))
        elif section == "ENTITIES":
            item = (kind, codes[s + 1:e], values[s + 1:e])
            paper = "67" in item[1] and _int(item[2][item[1].index("67")]) == 1
            (d.paper if paper else d.model).append(item)
    if not seen:
        raise DxfError("no sections")
    return d


def _header(d, codes, values):
    name = None
    for c, v in zip(codes[2:], values[2:]):
        if c == "9":
            name = str(v).strip()
            d.header[name] = []
        elif name:
            d.header[name].append(str(v).strip())
    d.header = {k: v or ("0",) for k, v in d.header.items()}
    page = d.header.get("$DWGCODEPAGE", ("",))[0].lower().replace("ansi_", "cp").replace("dos", "cp")
    if d.header.get("$ACADVER", ("",))[0] >= "AC1021":
        d.encoding = "utf-8"
    elif re.fullmatch(r"cp\d+", page):
        d.encoding = page


def _key(name):
    return str(name).strip().upper()


def _float(v, other=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return other


def _int(v, other=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return int(_float(v, other))


# ---------------------------------------------------------------- 変形（3行4列）
def _mul(a, b):
    return tuple(a[r] * b[c] + a[r + 1] * b[c + 4] + a[r + 2] * b[c + 8] + (a[r + 3] if c == 3 else 0.0)
                 for r in (0, 4, 8) for c in range(4))


def _flat(m, z=0.0):
    """高さ z の平面の上での、平面の変形 (a, b, c, d, x, y)"""
    return m[0], m[1], m[4], m[5], m[2] * z + m[3], m[6] * z + m[7]


def _xy(m, x, y, z=0.0):
    return m[0] * x + m[1] * y + m[2] * z + m[3], m[4] * x + m[5] * y + m[6] * z + m[7]


def _axes(tags):
    """押し出し方向から決まる、図形ごとの座標の向き。普通の向きなら None"""
    if "210" not in tags and "230" not in tags:
        return None
    x, y, z = _float(tags.get("210")), _float(tags.get("220")), _float(tags.get("230"), 1.0)
    size = math.sqrt(x * x + y * y + z * z)
    if size < 1e-12 or (abs(x) < 1e-12 and abs(y) < 1e-12 and z > 0):
        return None
    x, y, z = x / size, y / size, z / size
    if abs(x) < 1 / 64 and abs(y) < 1 / 64:
        ax, ay, az = z, 0.0, -x
    else:
        ax, ay, az = -y, x, 0.0
    size = math.sqrt(ax * ax + ay * ay + az * az)
    ax, ay, az = ax / size, ay / size, az / size
    bx, by, bz = y * az - z * ay, z * ax - x * az, x * ay - y * ax
    return ax, bx, x, 0.0, ay, by, y, 0.0, az, bz, z, 0.0


# ---------------------------------------------------------------- 文字
def plain_text(text):
    text = re.sub(r"%%[uUoOkK]", "", text)
    for code, letter in (("d", "°"), ("p", "±"), ("c", "φ")):
        text = text.replace("%%" + code, letter).replace("%%" + code.upper(), letter)
    text = re.sub(r"%%(\d{3})", lambda m: {127: "°", 128: "±", 129: "φ"}.get(int(m.group(1)), chr(int(m.group(1)))), text)
    return text.replace("%%%", "%").replace("^I", " ").strip("\r\n")


def plain_mtext(text):
    """MTEXT の飾りの指示を外して、行に分ける"""
    keep = {"\\\\": "\x01", "\\{": "\x02", "\\}": "\x03"}
    text = re.sub(r"\\[\\{}]", lambda m: keep[m.group(0)], text)
    text = re.sub(r"\\[PNX]", "\n", text).replace("\\~", " ")
    text = re.sub(r"\\S([^;]*);", lambda m: re.sub(r"[\^#]\s*", "/", m.group(1)).strip("/ "), text)
    text = re.sub(r"\\[fFHWQTCcApK][^;\\\n]*;", "", text)
    text = re.sub(r"\\[Cc]\d+|\\[LlOoKk]", "", text).replace("{", "").replace("}", "")
    for mark, letter in (("\x01", "\\"), ("\x02", "{"), ("\x03", "}")):
        text = text.replace(mark, letter)
    return plain_text(text).replace("^J", "\n")


def fold(line, room):
    """文字の高さの room 倍の幅に収まるように、行を折り返す（枠の付いた長い注記のため）"""
    out, now, used, gap = [], "", 0.0, 0
    for c in line:
        wide = 1.1 if ord(c) > 0x2E80 else 0.75
        if used + wide > room and now.strip():
            cut = gap if c != " " and gap and ord(c) <= 0x2E80 else len(now)     # 英語は単語の間で折る
            out.append(now[:cut].rstrip())
            now = now[cut:].lstrip()
            used, gap = sum(1.1 if ord(k) > 0x2E80 else 0.75 for k in now), 0
        now += c
        used += wide
        if c == " " or ord(c) > 0x2E80:
            gap = len(now)
    return out + [now]


# ---------------------------------------------------------------- 図形をばらす
def bulge_arc(m, x0, y0, x1, y1, bulge):
    """ポリラインの円弧の部分"""
    dx, dy = x1 - x0, y1 - y0
    k = (1 - bulge * bulge) / (4 * bulge)
    cx, cy = (x0 + x1) / 2 - dy * k, (y0 + y1) / 2 + dx * k
    return _move_arc(m, cx, cy, math.hypot(x0 - cx, y0 - cy), math.atan2(y0 - cy, x0 - cx), 4 * math.atan(bulge), 0.0, 1.0)


def _polyline(m, points, closed):
    """points: [(x, y, ふくらみ), ...]。m は平面の変形"""
    segments, count = [], len(points)
    a, b, c, d, e, f = m
    spots = [(a * x + b * y + e, c * x + d * y + f) for x, y, _ in points]
    for i in range(count if closed else count - 1):
        j = (i + 1) % count
        if abs(spots[i][0] - spots[j][0]) < 1e-9 and abs(spots[i][1] - spots[j][1]) < 1e-9:
            continue
        x, y, bulge = points[i]
        if abs(bulge) > 1e-9:
            v = bulge_arc(m, x, y, points[j][0], points[j][1], bulge)
            back = math.dist(arc_at(v, v[5]), spots[i]) > math.dist(arc_at(v, v[5] + v[6]), spots[i])
            segments.append(("arc", v, back))
        else:
            segments.append(("line", spots[i] + spots[j], False))
    return segments


class _Walker:
    def __init__(self, drawing, hidden, dims, texts):
        self.d, self.hidden, self.dims, self.texts = drawing, hidden, dims, texts
        self.out, self.skipped = [], Counter()

    # -------- 見えるかどうか
    def unseen(self, tags, home):
        if self.hidden:
            return False
        if _int(tags.get("60", 0)) == 1:
            return True
        name = _key(tags.get("8", "0"))
        off, frozen = self.d.layers.get(home if name == "0" and home else name, (False, False))
        return off or frozen

    def walk(self, items, m, home, dim, depth):
        plain, out, flat = m is SAME, self.out, _flat(m)
        poly, quiet = None, False
        for kind, codes, values in items:
            tags = dict(zip(codes, values))
            if kind == "ATTRIB" and quiet:           # 隠れた部品に付いた文字は、一緒に隠れる
                continue
            quiet = False
            if poly is not None:                    # 古い形のポリライン（点が後に続く）
                if kind == "VERTEX":
                    poly[1].append(tags)
                    continue
                self.old_polyline(*poly)
                poly = None
            if kind in ("SEQEND", "ATTDEF", "VIEWPORT"):
                continue
            if self.unseen(tags, home):
                if kind != "INSERT":
                    continue
                name = _key(tags.get("8", "0"))     # 表示を消しただけの画層なら、中の別の画層は見える
                if _int(tags.get("60", 0)) == 1 or self.d.layers.get(name, (0, 0))[1]:
                    quiet = True
                    continue
            try:
                if kind == "LINE":
                    v = (float(tags["10"]), float(tags["20"]), float(tags["11"]), float(tags["21"]))
                    if not plain:
                        v = _xy(m, v[0], v[1], _float(tags.get("30"))) + _xy(m, v[2], v[3], _float(tags.get("31")))
                    out.append(("line", v, dim))
                elif kind == "POLYLINE":
                    if _int(tags.get("70", 0)) & 80:
                        self.skipped["3D"] += 1
                    poly = (tags, [], m, dim)
                elif kind == "INSERT" or kind == "ACAD_TABLE":
                    self.insert(tags, m, home, dim, depth)
                elif kind == "DIMENSION" or kind == "ARC_DIMENSION" or kind == "LARGE_RADIAL_DIMENSION":
                    self.dimension(tags, m, home, depth)
                else:
                    work = getattr(self, "on_" + kind.lower(), None)
                    if work is None:
                        self.skipped[kind] += 1
                    else:
                        work(tags, codes, values, m, flat, dim)
            except (KeyError, ValueError, ZeroDivisionError, OverflowError, IndexError):
                self.skipped["?"] += 1
        if poly is not None:
            self.old_polyline(*poly)

    # -------- 図形
    @staticmethod
    def plane(tags, m, z="30"):
        axes = _axes(tags)
        return _flat(m if axes is None else _mul(m, axes), _float(tags.get(z)))

    def on_circle(self, tags, codes, values, m, flat, dim):
        v = _move_arc(self.plane(tags, m), float(tags["10"]), float(tags["20"]), abs(float(tags["40"])), 0.0, 2 * math.pi, 0.0, 1.0)
        self.out.append(("arc", v, dim))

    def on_arc(self, tags, codes, values, m, flat, dim):
        start, stop = math.radians(float(tags["50"])), math.radians(float(tags["51"]))
        sweep = (stop - start) % (2 * math.pi) or 2 * math.pi
        v = _move_arc(self.plane(tags, m), float(tags["10"]), float(tags["20"]), abs(float(tags["40"])), start, sweep, 0.0, 1.0)
        self.out.append(("arc", v, dim))

    def on_ellipse(self, tags, codes, values, m, flat, dim):
        # 中心と長い軸は、図形ごとの座標ではなく全体の座標で書かれている
        x, y, z = (_float(tags.get(k)) for k in ("11", "21", "31"))
        nx, ny, nz = _float(tags.get("210")), _float(tags.get("220")), _float(tags.get("230"), 1.0)
        k = _float(tags.get("40"), 1.0) / (math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0)
        axes = (x, (ny * z - nz * y) * k, 0.0, float(tags["10"]), y, (nz * x - nx * z) * k, 0.0, float(tags["20"]),
                z, (nx * y - ny * x) * k, 0.0, _float(tags.get("30")))
        start, stop = _float(tags.get("41")), _float(tags.get("42"), 2 * math.pi)
        sweep = (stop - start) % (2 * math.pi)
        if sweep < 1e-9:
            sweep = 2 * math.pi
        self.out.append(("arc", _move_arc(_flat(_mul(m, axes)), 0.0, 0.0, 1.0, start, sweep, 0.0, 1.0), dim))

    def on_lwpolyline(self, tags, codes, values, m, flat, dim):
        points = []
        for c, v in zip(codes, values):
            if c == "10":
                points.append([float(v), 0.0, 0.0])
            elif points:
                if c == "20":
                    points[-1][1] = float(v)
                elif c == "42":
                    points[-1][2] = float(v)
        self.path(_polyline(self.plane(tags, m, "38"), points, _int(tags.get("70", 0)) & 1), dim)

    def path(self, segments, dim):
        if len(segments) == 1:
            self.out.append(segments[0][:2] + (dim,))
        elif segments:
            self.out.append(("path", segments, dim))

    def old_polyline(self, tags, vertices, m, dim):
        flag = _int(tags.get("70", 0))
        if flag & 80:                               # 網目・多面体
            return
        points = [v for v in vertices if not _int(v.get("70", 0)) & 16]
        if flag & 8:
            spots = [_xy(m, _float(v.get("10")), _float(v.get("20")), _float(v.get("30"))) + (0.0,) for v in points]
            self.path(_polyline((1.0, 0.0, 0.0, 1.0, 0.0, 0.0), spots, flag & 1), dim)
        else:
            spots = [(_float(v.get("10")), _float(v.get("20")), _float(v.get("42"))) for v in points]
            self.path(_polyline(self.plane(tags, m), spots, flag & 1), dim)

    def on_spline(self, tags, codes, values, m, flat, dim):
        poles, knots, weights, fits = [], [], [], []
        for c, v in zip(codes, values):
            if c == "10" or c == "11":
                (poles if c == "10" else fits).append([float(v), 0.0, 0.0])
            elif c in ("20", "30"):
                if poles:
                    poles[-1][1 if c == "20" else 2] = float(v)
            elif c in ("21", "31"):
                if fits:
                    fits[-1][1 if c == "21" else 2] = float(v)
            elif c == "40":
                knots.append(float(v))
            elif c == "41":
                weights.append(float(v))
        degree = _int(tags.get("71", 3))
        if len(poles) >= 2 and len(knots) == len(poles) + degree + 1:
            spots = [_xy(m, *p) for p in poles]
            weights = weights if len(weights) == len(poles) and max(weights) - min(weights) > 1e-12 else None
            self.out.append(("spline", (degree, spots, weights, knots), dim))
        elif len(fits) >= 2:
            self.path(_polyline((1.0, 0.0, 0.0, 1.0, 0.0, 0.0), [_xy(m, *p) + (0.0,) for p in fits], False), dim)
        else:
            self.skipped["SPLINE"] += 1

    on_helix = on_spline

    def on_point(self, tags, codes, values, m, flat, dim):
        if not dim:                                 # 寸法の中の点は、測った位置の目印なので要らない
            self.out.append(("point", _xy(m, float(tags["10"]), float(tags["20"]), _float(tags.get("30"))), dim))

    def on_solid(self, tags, codes, values, m, flat, dim):
        plane = self.plane(tags, m)
        spots = [(float(tags[a]), float(tags[b]), 0.0) for a, b in (("10", "20"), ("11", "21"), ("13", "23"), ("12", "22"))
                 if a in tags]
        self.path(_polyline(plane, spots, True), dim)

    on_trace = on_solid

    def on_3dface(self, tags, codes, values, m, flat, dim):
        spots = [_xy(m, float(tags[a]), float(tags[b]), _float(tags.get(c))) + (0.0,)
                 for a, b, c in (("10", "20", "30"), ("11", "21", "31"), ("12", "22", "32"), ("13", "23", "33")) if a in tags]
        self.path(_polyline((1.0, 0.0, 0.0, 1.0, 0.0, 0.0), spots, True), dim)

    def on_mline(self, tags, codes, values, m, flat, dim):
        joints, wait = [], 0
        for c, v in zip(codes, values):
            if c == "11":
                joints.append([float(v), 0.0, 0.0, 0.0, []])
            elif joints:
                if c == "21":
                    joints[-1][1] = float(v)
                elif c == "13":
                    joints[-1][2] = float(v)
                elif c == "23":
                    joints[-1][3] = float(v)
                elif c == "74":
                    wait = _int(v)
                elif c == "41" and wait:
                    joints[-1][4].append(float(v))
                    wait = 0
        for n in range(min((len(j[4]) for j in joints), default=0)):
            spots = [(j[0] + j[2] * j[4][n], j[1] + j[3] * j[4][n], 0.0) for j in joints]
            self.path(_polyline(flat, spots, _int(tags.get("71", 0)) & 2), dim)

    # -------- 文字
    def words(self, m, x, y, z, ux, uy, high, side, lines, up=0.0):
        """up: 1行目の下の線を、基準の点からどれだけ上げるか（文字の高さの倍数）"""
        px, py = _xy(m, x, y, z)
        ax, ay = m[0] * ux + m[1] * uy, m[4] * ux + m[5] * uy
        bx, by = -m[0] * uy + m[1] * ux, -m[4] * uy + m[5] * ux
        size = math.hypot(ax, ay)
        tall = high * abs(ax * by - ay * bx) / size if size > 1e-12 else 0.0
        lines = [line for line in lines]
        while lines and not lines[-1].strip():
            lines.pop()
        if tall < 1e-9 or not lines:
            return
        turn = math.atan2(ay, ax)
        px, py = px - math.sin(turn) * tall * up, py + math.cos(turn) * tall * up
        return px, py, math.degrees(turn), tall, side, "\n".join(lines)

    def on_text(self, tags, codes, values, m, flat, dim):
        if not (self.texts or dim) or _int(tags.get("70", 0)) & 1 and "2" in tags:     # 見えない属性
            return
        axes = _axes(tags)
        place = m if axes is None else _mul(m, axes)
        across, along = _int(tags.get("72", 0)), _int(tags.get("73", tags.get("74", 0)) if "2" not in tags else tags.get("74", 0))
        x, y, side, up = _float(tags.get("10")), _float(tags.get("20")), 0, 0.0
        if (across or along) and across not in (3, 5) and "11" in tags:
            x, y = _float(tags["11"]), _float(tags.get("21"))
            side = {1: 1, 4: 1, 2: 2}.get(across, 0)
            up = {1: 0.2, 2: -0.5, 3: -1.0}.get(along, -0.5 if across == 4 else 0.0)
        a = math.radians(_float(tags.get("50")))
        text = plain_text(self.d.text(tags.get("1", "")))
        found = self.words(place, x, y, _float(tags.get("30")), math.cos(a), math.sin(a), _float(tags.get("40"), 1.0), side,
                           [text], up)
        if found:
            self.out.append(("text", found, dim))

    on_attrib = on_text

    def on_mtext(self, tags, codes, values, m, flat, dim):
        if not (self.texts or dim):
            return
        if "101" in codes:                          # 段組みの情報は、同じ番号を別の意味で使う
            stop = codes.index("101")
            codes, values = codes[:stop], values[:stop]
            tags = dict(zip(codes, values))
        raw = "".join(str(v) for c, v in zip(codes, values) if c == "3") + str(tags.get("1", ""))
        lines = plain_mtext(self.d.text(raw)).split("\n")
        if "11" in tags:
            ux, uy = _float(tags["11"]), _float(tags.get("21"))
            size = math.hypot(ux, uy) or 1.0
            ux, uy = ux / size, uy / size
        else:
            a = math.radians(_float(tags.get("50")))
            ux, uy = math.cos(a), math.sin(a)
        room = _float(tags.get("41")) / (_float(tags.get("40"), 1.0) or 1.0)
        if room > 1:                                # 1割の余裕を見て、本来1行の物を折らないようにする
            lines = [part for line in lines for part in fold(line, room * 1.1)]
        spot = _int(tags.get("71", 1)) or 1
        rows = (len(lines) - 1) * 5 / 3
        up = (-1.0, rows / 2 - 0.5, rows)[min((spot - 1) // 3, 2)]
        found = self.words(m, _float(tags.get("10")), _float(tags.get("20")), _float(tags.get("30")), ux, uy,
                           _float(tags.get("40"), 1.0), (spot - 1) % 3, lines, up)
        if found:
            self.out.append(("text", found, dim))

    # -------- 引き出し線
    def on_leader(self, tags, codes, values, m, flat, dim):
        if not self.dims:
            return
        spots = []
        for c, v in zip(codes, values):
            if c == "10":
                spots.append([float(v), 0.0, 0.0])
            elif c == "20" and spots:
                spots[-1][1] = float(v)
        self.path(_polyline(flat, spots, False), True)

    def on_multileader(self, tags, codes, values, m, flat, dim):
        if not self.dims:
            return
        lines, text, high, spot, inside, leader = [], "", 0.0, None, 0, False
        land = None
        for c, v in zip(codes, values):
            if c in ("300", "302", "304") and str(v).endswith("{"):
                inside, leader = inside + 1, str(v).startswith("LEADER_LINE")
                if leader:
                    lines.append([])
            elif c in ("301", "303", "305") and str(v).strip() == "}":
                inside -= 1
                if leader and land and lines[-1]:   # 矢印の先から、折れ点をつないで、引き出し線の根元まで
                    lines[-1].append([*land, 0.0])
                leader = False
            elif inside and leader and c == "10":
                lines[-1].append([float(v), 0.0, 0.0])
            elif inside and leader and c == "20" and lines[-1]:
                lines[-1][-1][1] = float(v)
            elif inside == 2 and c == "10":
                land = [float(v), 0.0]
            elif inside == 2 and c == "20" and land:
                land[1] = float(v)
            elif inside == 1:
                if c == "304":
                    text = str(v)
                elif c == "41":
                    high = high or float(v)
                elif c == "12":
                    spot = [float(v), 0.0]
                elif c == "22" and spot:
                    spot[1] = float(v)
        for line in lines:
            self.path(_polyline(flat, line, False), True)
        if text and spot and high > 0:
            found = self.words(m, spot[0], spot[1], 0.0, 1.0, 0.0, high, 0, plain_mtext(self.d.text(text)).split("\n"), -1.0)
            if found:
                self.out.append(("text", found, True))

    on_mleader = on_multileader

    # -------- 部品（ブロック）と寸法
    def insert(self, tags, m, home, dim, depth):
        found = self.d.blocks.get(_key(tags.get("2", "")))
        if found is None or depth > DEEPEST:
            self.skipped["INSERT"] += 1
            return
        (bx, by, bz), items = found
        axes = _axes(tags)
        place = m if axes is None else _mul(m, axes)
        a = math.radians(_float(tags.get("50")))
        c, s = math.cos(a), math.sin(a)
        kx, ky, kz = (_float(tags.get(k), 1.0) for k in ("41", "42", "43"))
        x, y, z = (_float(tags.get(k)) for k in ("10", "20", "30"))
        name = _key(tags.get("8", "0"))
        inner = home if name == "0" and home else name
        columns, rows = max(_int(tags.get("70", 1), 1), 1), max(_int(tags.get("71", 1), 1), 1)
        for i in range(min(columns, 1000)):
            for j in range(min(rows, 1000)):
                dx, dy = i * _float(tags.get("44")), j * _float(tags.get("45"))
                own = (c * kx, -s * ky, 0.0, x + c * (dx - kx * bx) - s * (dy - ky * by),
                       s * kx, c * ky, 0.0, y + s * (dx - kx * bx) + c * (dy - ky * by), 0.0, 0.0, kz, z - kz * bz)
                self.walk(items, _mul(place, own), inner, dim, depth + 1)

    def dimension(self, tags, m, home, depth):
        if not self.dims:
            return
        block = self.d.blocks.get(_key(tags.get("2", "")))
        if block is not None and block[1] and depth <= DEEPEST:
            move = tuple(_float(tags.get(k)) for k in ("12", "22", "32"))
            place = _mul(m, (1, 0, 0, move[0], 0, 1, 0, move[1], 0, 0, 1, move[2])) if any(move) else m
            self.walk(block[1], place, _key(tags.get("8", "0")), True, depth + 1)
            return
        if _int(tags.get("70", 0)) & 7 > 1:         # 図のない寸法のうち、長さ寸法だけは自分で描く
            self.skipped["DIMENSION"] += 1
            return
        ax, ay, bx, by, x, y = (float(tags[k]) for k in ("13", "23", "14", "24", "10", "20"))
        a = math.radians(_float(tags.get("50"))) if _int(tags.get("70", 0)) & 7 == 0 else math.atan2(by - ay, bx - ax)
        c, s = math.cos(a), math.sin(a)
        level = -x * s + y * c
        ends = [(t * c - level * s, t * s + level * c) for t in (ax * c + ay * s, bx * c + by * s)]
        flat = _flat(m)
        for p, q in ((ends[0], ends[1]), ((ax, ay), ends[0]), ((bx, by), ends[1])):
            self.path(_polyline(flat, [p + (0.0,), q + (0.0,)], False), True)
        long = math.dist(*ends)
        text = plain_mtext(self.d.text(tags.get("1", "")) or "<>").replace("<>", f"{long:.4g}" if long < 1000 else f"{long:.0f}")
        high = _float(self.d.header.get("$DIMTXT", ("2.5",))[0], 2.5) * (_float(self.d.header.get("$DIMSCALE", ("1",))[0], 1.0) or 1.0)
        found = self.words(m, (ends[0][0] + ends[1][0]) / 2, (ends[0][1] + ends[1][1]) / 2, 0.0, c, s, high, 1, [text], 0.3)
        if found:
            self.out.append(("text", found, True))


def flatten(drawing, hidden=False, dims=True, texts=True):
    """図形の一覧 [(種類, 中身, 寸法かどうか), ...] と、読まなかった物の数。座標は図面のまま。
    line=(x0, y0, x1, y1)、arc=(中心x, y, 長い半径, 短い半径, 向き, 始まり, 進む角度)、path=[(line か arc, 中身, 逆向きか), ...]、
    spline=(次数, 点, 重み, 節)、point=(x, y)、text=(x, y, 角度, 高さ, 0左/1中/2右, 文字)"""
    w = _Walker(drawing, hidden, dims, texts)
    w.walk(drawing.model, SAME, "", False, 0)
    if not w.out and drawing.paper:
        w.walk(drawing.paper, SAME, "", False, 0)
    return w.out, w.skipped


# ---------------------------------------------------------------- 書く
def _number(v):
    v = round(v, 10) + 0.0
    return repr(v)


def _text(value, old):
    """日本語は \\U+XXXX で書くと、どの国の CAD でも読める。古い CAD には、そのまま Shift-JIS で渡す"""
    value = str(value).replace("\n", " ")
    return value if old else "".join(c if ord(c) < 128 else "\\U+%04X" % ord(c) for c in value)


class Writer:
    """old=True は R12（LINE・ARC・CIRCLE・POLYLINE だけ。Jw_cad など）、False は 2000 形式"""

    def __init__(self, old=False, unit=4):
        self.old, self.unit = old, unit
        self.body, self.handle, self.count = [], 0x100, 0
        self.box = [math.inf, math.inf, -math.inf, -math.inf]

    def _next(self):
        self.handle += 1
        return "%X" % self.handle

    def _open(self, kind, name, layer, color):
        out = ["0", kind]
        if not self.old:
            out += ["5", self._next(), "330", "1F", "100", "AcDbEntity"]
        out += ["8", _text(layer, self.old)]
        if color:
            out += ["62", str(color)]
        if not self.old:
            out += ["100", name]
        self.count += 1
        return out

    def _see(self, x, y):
        b = self.box
        b[0], b[1], b[2], b[3] = min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y)

    def line(self, x0, y0, x1, y1, layer="0", color=0):
        self._see(x0, y0)
        self._see(x1, y1)
        self.body += self._open("LINE", "AcDbLine", layer, color) + [
            "10", _number(x0), "20", _number(y0), "30", "0.0", "11", _number(x1), "21", _number(y1), "31", "0.0"]

    def arc(self, x, y, r, start, sweep, layer="0", color=0):
        """角度はラジアン。1周なら円にする"""
        self._see(x - r, y - r)
        self._see(x + r, y + r)
        full = sweep >= 2 * math.pi - 1e-9
        self.body += self._open("CIRCLE" if full else "ARC", "AcDbCircle", layer, color) + [
            "10", _number(x), "20", _number(y), "30", "0.0", "40", _number(r)]
        if not full:
            self.body += [] if self.old else ["100", "AcDbArc"]
            self.body += ["50", _number(math.degrees(start) % 360), "51", _number(math.degrees(start + sweep) % 360)]

    def polyline(self, points, closed=False, layer="0", color=0):
        """points: [(x, y, 次の点までのふくらみ), ...]"""
        for p in points:
            self._see(p[0], p[1])
        if not self.old:
            self.body += self._open("LWPOLYLINE", "AcDbPolyline", layer, color) + [
                "90", str(len(points)), "70", "1" if closed else "0", "43", "0.0"]
            for x, y, bulge in points:
                self.body += ["10", _number(x), "20", _number(y)] + (["42", _number(bulge)] if bulge else [])
            return
        self.body += self._open("POLYLINE", "", layer, color) + [
            "66", "1", "10", "0.0", "20", "0.0", "30", "0.0", "70", "1" if closed else "0"]
        for x, y, bulge in points:
            self.body += ["0", "VERTEX", "8", _text(layer, True), "10", _number(x), "20", _number(y), "30", "0.0"] + (
                ["42", _number(bulge)] if bulge else [])
        self.body += ["0", "SEQEND", "8", _text(layer, True)]

    def write(self, layers=("0",)):
        box = self.box if self.count else [0.0, 0.0, 1.0, 1.0]
        names = ["0"] + [n for n in dict.fromkeys(layers) if n != "0"]
        out = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009" if self.old else "AC1015",
               "9", "$DWGCODEPAGE", "3", "ANSI_932", "9", "$INSBASE", "10", "0.0", "20", "0.0", "30", "0.0",
               "9", "$EXTMIN", "10", _number(box[0]), "20", _number(box[1]), "30", "0.0",
               "9", "$EXTMAX", "10", _number(box[2]), "20", _number(box[3]), "30", "0.0"]
        if not self.old:
            out += ["9", "$HANDSEED", "5", "%X" % (self.handle + 100 + len(names)), "9", "$INSUNITS", "70", str(self.unit),
                    "9", "$MEASUREMENT", "70", "1"]
        out += ["0", "ENDSEC", "0", "SECTION", "2", "TABLES"]
        out += self._old_tables(names) if self.old else self._tables(names, box)
        out += ["0", "ENDSEC", "0", "SECTION", "2", "BLOCKS"]
        if not self.old:
            for name, owner, a, b in (("*Model_Space", "1F", "20", "21"), ("*Paper_Space", "1B", "1C", "1D")):
                sheet = ["67", "1"] if owner == "1B" else []
                out += ["0", "BLOCK", "5", a, "330", owner, "100", "AcDbEntity"] + sheet + ["8", "0", "100", "AcDbBlockBegin",
                        "2", name, "70", "0", "10", "0.0", "20", "0.0", "30", "0.0", "3", name, "1", "",
                        "0", "ENDBLK", "5", b, "330", owner, "100", "AcDbEntity"] + sheet + ["8", "0", "100", "AcDbBlockEnd"]
        out += ["0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"] + self.body + ["0", "ENDSEC"]
        if not self.old:
            out += ["0", "SECTION", "2", "OBJECTS", "0", "DICTIONARY", "5", "C", "330", "0", "100", "AcDbDictionary",
                    "281", "1", "3", "ACAD_GROUP", "350", "D", "0", "DICTIONARY", "5", "D", "330", "C",
                    "100", "AcDbDictionary", "281", "1", "0", "ENDSEC"]
        out += ["0", "EOF", ""]
        lines = [c if i % 2 else c.rjust(3) for i, c in enumerate(out[:-1])] + [""]
        return "\r\n".join(lines).encode("cp932", "replace")

    @staticmethod
    def _old_tables(names):
        out = ["0", "TABLE", "2", "LTYPE", "70", "1", "0", "LTYPE", "2", "CONTINUOUS", "70", "64", "3", "Solid line",
               "72", "65", "73", "0", "40", "0.0", "0", "ENDTAB", "0", "TABLE", "2", "LAYER", "70", str(len(names))]
        for n in names:
            out += ["0", "LAYER", "2", _text(n, True), "70", "0", "62", "7", "6", "CONTINUOUS"]
        return out + ["0", "ENDTAB"]

    def _tables(self, names, box):
        def _table(name, handle, count):
            return ["0", "TABLE", "2", name, "5", handle, "330", "0", "100", "AcDbSymbolTable", "70", str(count)]

        def _record(kind, handle, owner, name, text, key="5"):
            return ["0", kind, key, handle, "330", owner, "100", "AcDbSymbolTableRecord", "100", name, "2", text]

        high = max(box[3] - box[1], (box[2] - box[0]) / 1.6, 1.0) * 1.1
        end = ["0", "ENDTAB"]
        out = _table("VPORT", "8", 1) + _record("VPORT", "30", "8", "AcDbViewportTableRecord", "*Active") + [
            "70", "0", "10", "0.0", "20", "0.0", "11", "1.0", "21", "1.0",
            "12", _number((box[0] + box[2]) / 2), "22", _number((box[1] + box[3]) / 2), "13", "0.0", "23", "0.0",
            "14", "10.0", "24", "10.0", "15", "10.0", "25", "10.0", "16", "0.0", "26", "0.0", "36", "1.0",
            "17", "0.0", "27", "0.0", "37", "0.0", "40", _number(high), "41", "1.6", "42", "50.0", "43", "0.0", "44", "0.0",
            "50", "0.0", "51", "0.0", "71", "0", "72", "100", "73", "1", "74", "3", "75", "0", "76", "0", "77", "0", "78", "0"] + end
        out += _table("LTYPE", "5", 3)
        for handle, name in (("14", "ByBlock"), ("15", "ByLayer"), ("16", "Continuous")):
            out += _record("LTYPE", handle, "5", "AcDbLinetypeTableRecord", name) + [
                "70", "0", "3", "Solid line" if handle == "16" else "", "72", "65", "73", "0", "40", "0.0"]
        out += end + _table("LAYER", "2", len(names))
        for i, n in enumerate(names):
            out += _record("LAYER", "10" if i == 0 else self._next(), "2", "AcDbLayerTableRecord", _text(n, False)) + [
                "70", "0", "62", "7", "6", "Continuous", "370", "-3"]
        out += end + _table("STYLE", "3", 1) + _record("STYLE", "11", "3", "AcDbTextStyleTableRecord", "Standard") + [
            "70", "0", "40", "0.0", "41", "1.0", "50", "0.0", "71", "0", "42", "2.5", "3", "txt", "4", ""] + end
        out += _table("VIEW", "6", 0) + end + _table("UCS", "7", 0) + end
        out += _table("APPID", "9", 1) + _record("APPID", "12", "9", "AcDbRegAppTableRecord", "ACAD") + ["70", "0"] + end
        out += _table("DIMSTYLE", "A", 1) + ["100", "AcDbDimStyleTable"] + _record(
            "DIMSTYLE", "27", "A", "AcDbDimStyleTableRecord", "Standard", "105") + ["70", "0"] + end
        out += _table("BLOCK_RECORD", "1", 2)
        for handle, name in (("1F", "*Model_Space"), ("1B", "*Paper_Space")):
            out += _record("BLOCK_RECORD", handle, "1", "AcDbBlockTableRecord", name)
        return out + end

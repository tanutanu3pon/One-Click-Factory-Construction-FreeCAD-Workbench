# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/PointGrid.py
"""点群（LAS・LAZ・テキスト）を少しずつ読み、ます目ごとの高さにして、地形の面にする

点は (東, 北, 高さ) の m。大きなファイルでも、全部を一度に覚えない。
"""
import os
import struct

import numpy as np

CHUNK = 1_000_000
RGB = {2: 20, 3: 28, 5: 28, 7: 30, 8: 30, 10: 30}        # 点の形式ごとの、色の始まる所
SIZE = (20, 28, 26, 34, 57, 63, 30, 36, 38, 59, 67)
NOISE = (7, 18)                                   # 分類: 低いノイズ・高いノイズ
LOWEST, MIDDLE, HIGHEST = range(3)


class CloudError(ValueError):
    """reason は not_las / need_laz / empty / text のどれか"""
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class Cloud:
    """点群のファイル。blocks() は (東, 北, 高さ, 分類 か None, 色 か None) を少しずつ返す"""
    def __init__(self, path):
        self.path, self.count, self.low, self.high = path, 0, None, None
        self.classes, self.colored, self.swap = {}, False, False
        with open(path, "rb") as f:
            head = f.read(375)
        self.kind = "las" if head[:4] == b"LASF" else "text"
        if self.kind == "las":
            self._las(head)
        else:
            self._text()

    # -------- LAS
    def _las(self, head):
        if len(head) < 227:
            raise CloudError("not_las")
        self.start, _n, form = struct.unpack_from("<IIB", head, 96)
        self.wide, old = struct.unpack_from("<HI", head, 105)
        self.packed, self.form = bool(form & 0x80), form & 0x3F
        self.count = old
        if head[25] >= 4 and struct.unpack_from("<H", head, 94)[0] >= 375 and len(head) >= 255:
            self.count = struct.unpack_from("<Q", head, 247)[0] or old
        self.scale, self.move = np.array(struct.unpack_from("<3d", head, 131)), np.array(struct.unpack_from("<3d", head, 155))
        box = struct.unpack_from("<6d", head, 179)
        self.high, self.low = np.array(box[0::2]), np.array(box[1::2])
        if self.form > 10 or self.count == 0:
            raise CloudError("empty" if self.count == 0 else "not_las")
        self.colored = self.form in RGB
        if self.packed:
            self.kind = "laz"
            try:
                import laspy                        # noqa: F401
            except ImportError:
                raise CloudError("need_laz")
            return
        if self.wide < SIZE[self.form]:
            raise CloudError("not_las")
        fields = [("x", "<i4", 0), ("y", "<i4", 4), ("z", "<i4", 8), ("c", "u1", 16 if self.form >= 6 else 15), ("flag", "u1", 15)]
        if self.colored:
            fields.append(("rgb", ("<u2", (3,)), RGB[self.form]))
        names, forms, spots = zip(*fields)
        real = max(0, (os.path.getsize(self.path) - self.start) // self.wide)      # 途中で切れたファイルでも、あるだけ読む
        self.count = min(self.count, real)
        if not self.count:
            raise CloudError("empty")
        self.table = np.memmap(self.path, np.dtype({"names": names, "formats": forms, "offsets": spots, "itemsize": self.wide}), "r", self.start, (self.count,))

    def _open(self, t):
        code = t["c"] if self.form >= 6 else t["c"] & 31
        bad = (t["flag"] & (4 if self.form >= 6 else 128)) != 0                     # 使わないと印の付いた点
        p = np.stack([t[a] for a in "xyz"], 1) * self.scale + self.move
        rgb = np.asarray(t["rgb"], np.float32) if self.colored else None
        good = ~bad & ~np.isin(code, NOISE)
        return p[good], code[good], rgb[good] if rgb is not None else None

    # -------- テキスト
    def _text(self):
        with open(self.path, "rb") as f:
            lines = f.read(20000).decode("cp932", "ignore").splitlines()[:-1] or [""]
        self.skip, self.cols = None, 0
        for i, line in enumerate(lines[:60]):
            v = self._numbers(line)
            if v is not None and len(v) >= 3:
                self.skip, self.cols = i, len(v)
                break
        if self.skip is None:
            raise CloudError("text")
        rows = [v for v in (self._numbers(s) for s in lines[self.skip:self.skip + 200]) if v is not None and len(v) == self.cols]
        t = np.array(rows)
        last = t[:, -3:]
        self.colored = self.cols >= 6 and bool(((last >= 0) & (last <= 65535) & (last == np.round(last))).all())
        self.first = 1 if self.cols in (4, 7) and len(t) > 2 and bool((np.diff(t[:, 0]) == 1).all()) else 0        # 1列目が番号のとき
        self.count = int(os.path.getsize(self.path) / max(1.0, np.mean([len(s) + 1 for s in lines[self.skip:self.skip + 200]])))
        self.low = self.high = None

    @staticmethod
    def _numbers(line):
        try:
            return [float(v) for v in line.replace(",", " ").replace(";", " ").split()]
        except ValueError:
            return None

    def _rows(self):
        with open(self.path, "rb") as f:
            for _i in range(self.skip):
                f.readline()
            rest = b""
            while True:
                raw = f.read(24_000_000)
                part = rest + raw
                if raw:
                    cut = part.rfind(b"\n") + 1
                    part, rest = part[:cut], part[cut:]
                if part.strip():
                    text = part.replace(b",", b" ").replace(b";", b" ")
                    try:
                        t = np.array(text.split(), dtype=np.float64).reshape(-1, self.cols)
                    except ValueError:                  # 文字や、列の足りない行がまじっているとき
                        t = np.array([v for v in (self._numbers(s) for s in text.decode("cp932", "ignore").splitlines()) if v is not None and len(v) == self.cols]).reshape(-1, self.cols)
                    yield t
                if not raw:
                    return

    # -------- まとめて
    def blocks(self, step=None):
        """step には、読んだ割合（0～1）を伝える"""
        if self.kind == "las":
            for i in range(0, self.count, CHUNK):
                p, code, rgb = self._open(self.table[i:i + CHUNK])
                yield self._turn(p), code, rgb
                if step:
                    step(min(1.0, (i + CHUNK) / self.count))
        elif self.kind == "laz":
            import laspy
            with laspy.open(self.path) as f:
                done = 0
                for c in f.chunk_iterator(CHUNK):
                    p, code = np.stack([np.asarray(c.x), np.asarray(c.y), np.asarray(c.z)], 1), np.asarray(c.classification)
                    rgb = np.stack([np.asarray(c.red), np.asarray(c.green), np.asarray(c.blue)], 1).astype(np.float32) if self.colored else None
                    good = ~np.isin(code, NOISE)
                    yield self._turn(p[good]), code[good], rgb[good] if rgb is not None else None
                    done += len(p)
                    if step:
                        step(min(1.0, done / max(1, self.count)))
        else:
            size, done = os.path.getsize(self.path), 0
            for t in self._rows():
                done += len(t)
                yield self._turn(t[:, self.first:self.first + 3]), None, t[:, -3:].astype(np.float32) if self.colored else None
                if step:
                    step(min(1.0, done / max(1, self.count)) if size else 1.0)

    def _turn(self, p):
        return p[:, [1, 0, 2]] if self.swap else p

    def scan(self, step=None, want=120_000):
        """下絵のための見本の点と、全体の広さ、分類ごとの割合を調べる"""
        picks, codes, colors, total = [], [], [], 0
        if self.kind == "las":                              # とびとびに読むので、大きくても速い
            p, code, rgb = self._open(self.table[::max(1, self.count // want)])
            picks, codes, colors, total = [p], [code], [rgb], len(p)
            if step:
                step(1.0)
        else:
            low, high = np.full(3, np.inf), np.full(3, -np.inf)
            for p, code, rgb in self.blocks(step):
                if not len(p):
                    continue
                low, high, total = np.minimum(low, p.min(0)), np.maximum(high, p.max(0)), total + len(p)
                k = max(1, len(p) * max(1, self.count // CHUNK) // want)
                picks.append(p[::k])
                codes.append(code[::k] if code is not None else None)
                colors.append(rgb[::k] if rgb is not None else None)
            if total:
                self.count, self.low, self.high = total, low, high
        if not total:
            raise CloudError("empty")
        self.sample = np.concatenate(picks)
        if self.kind == "las":                              # 見出しの範囲が間違っているファイルがある
            self.low, self.high = np.minimum(self.low, self.sample.min(0)), np.maximum(self.high, self.sample.max(0))
            if (self.high - self.low)[:2].max() > 1.5 * np.ptp(self.sample[:, :2], axis=0).max() + 10:
                self.low, self.high = self.sample.min(0), self.sample.max(0)
        if codes[0] is not None:
            n, c = np.unique(np.concatenate(codes), return_counts=True)
            self.classes = {int(a): float(b) / c.sum() for a, b in zip(n, c)}
        self.shade = np.concatenate(colors) if self.colored else None
        if self.shade is not None:
            top = float(self.shade.max())
            self.colored = top > 0
            self.full = 65535.0 if top > 255 else 255.0      # 色が16ビットか8ビットか
        return self

    def spacing(self):
        """点の間隔の目安（m）"""
        size = (self.high - self.low)[:2]
        return float(np.sqrt(max(size[0] * size[1], 1e-6) / max(self.count, 1)))


# ---------------------------------------------------------------- ます目にする
class Field:
    """z は 行 = 北へ、列 = 東への表。点のない所は NaN"""
    def __init__(self, east, north, cell, z, color, shift):
        self.east, self.north, self.cell, self.z, self.color = east, north, cell, z, color
        self.shift = shift                      # 使った点の、ますの中心からのずれ（東, 北）

    def level(self):
        """坂道で低めに出ないように、まわりの傾きを使って、ますの中心の高さに直す"""
        if min(self.z.shape) < 3:
            return
        flat = _run_mean(_spread(self.z))
        north, east = np.gradient(flat, self.cell)
        move = np.clip(east * self.shift[0] + north * self.shift[1], -self.cell, self.cell)
        self.z = self.z - move

    def points(self):
        rows, cols = self.z.shape
        e, n = np.meshgrid(self.east + (np.arange(cols) + 0.5) * self.cell, self.north + (np.arange(rows) + 0.5) * self.cell)
        return np.stack([n.ravel(), e.ravel(), self.z.ravel()], 1)


def raster(cloud, box, cell, way=LOWEST, ground=False, step=None):
    """box = (西, 南, 東, 北)。way = 1つのます目の中の、いちばん低い点・平均・いちばん高い点"""
    cols, rows = (max(2, int(np.ceil((box[i + 2] - box[i]) / cell - 1e-6))) for i in (0, 1))
    size = rows * cols
    best, total, count = np.full(size, np.nan), np.zeros(size), np.zeros(size)
    shade = np.zeros((size, 3)) if cloud.colored else None
    shift = np.zeros((2, size))
    for p, code, rgb in cloud.blocks(step):
        ix, iy = np.floor((p[:, 0] - box[0]) / cell), np.floor((p[:, 1] - box[1]) / cell)
        good = (ix >= 0) & (ix < cols) & (iy >= 0) & (iy < rows) & np.isfinite(p[:, 2])
        if ground and code is not None:
            good &= code == 2
        if not good.any():
            continue
        at, z = (iy[good] * cols + ix[good]).astype(np.int64), p[good, 2]
        side = [p[good, i] - box[i] - (v[good] + 0.5) * cell for i, v in ((0, ix), (1, iy))]
        if way == MIDDLE:
            total += np.bincount(at, z, size)
            for i in (0, 1):
                shift[i] += np.bincount(at, side[i], size)
        else:
            order = np.lexsort((z if way == LOWEST else -z, at))
            spot, first = np.unique(at[order], return_index=True)
            pick = z[order][first]
            new = np.isnan(best[spot]) | (pick < best[spot] if way == LOWEST else pick > best[spot])
            best[spot[new]] = pick[new]
            for i in (0, 1):
                shift[i][spot[new]] = side[i][order][first][new]
        count += np.bincount(at, minlength=size)
        if shade is not None and rgb is not None:
            for i in range(3):
                shade[:, i] += np.bincount(at, rgb[good, i], size)
    if not count.any():
        raise CloudError("empty")
    with np.errstate(all="ignore"):
        if way == MIDDLE:
            best = np.where(count > 0, total / count, np.nan)
            shift = np.where(count > 0, shift / count, 0.0)
        color = np.clip(shade / count[:, None] / cloud.full, 0, 1).reshape(rows, cols, 3) if shade is not None else None
    return Field(box[0], box[1], cell, best.reshape(rows, cols), color, shift.reshape(2, rows, cols))


def _run(a, reach, choose):
    """まわり reach ますの最大か最小。少しずつ広げるので、広くても覚える量が増えない"""
    while reach > 0:
        k = min(reach, 3)
        for axis in (0, 1):
            wide = np.pad(a, [(k, k) if i == axis else (0, 0) for i in (0, 1)], mode="edge")
            n = a.shape[axis]
            a = choose.reduce([np.take(wide, np.arange(i, i + n), axis=axis) for i in range(2 * k + 1)])
        reach -= k
    return a


def _spread(z):
    """NaN の所を、まわりの値でうめる（粗い絵から順に細かくする）"""
    hole = np.isnan(z)
    if not hole.any():
        return z
    if min(z.shape) <= 2 or hole.all():
        return np.where(hole, np.nanmean(z) if not hole.all() else 0.0, z)
    rows, cols = z.shape
    pad = np.pad(z, ((0, rows % 2), (0, cols % 2)), constant_values=np.nan)
    four = np.stack([pad[a::2, b::2] for a in (0, 1) for b in (0, 1)])
    n = np.isfinite(four).sum(0)
    small = _spread(np.where(n > 0, np.nansum(four, 0) / np.maximum(n, 1), np.nan))
    out = np.where(hole, np.repeat(np.repeat(small, 2, 0), 2, 1)[:rows, :cols], z)
    for _i in range(12):                            # 段差をならす
        wide = np.pad(out, 1, mode="edge")
        out = np.where(hole, (wide[:-2, 1:-1] + wide[2:, 1:-1] + wide[1:-1, :-2] + wide[1:-1, 2:]) / 4, out)
    return out


def _run_mean(z):
    wide = np.pad(z, 1, mode="edge")
    return sum(wide[a:a + z.shape[0], b:b + z.shape[1]] for a in range(3) for b in range(3)) / 9


def drop_pits(z):
    """まわりよりとびぬけて低い点（井戸や、測り間違い）を消す"""
    full = _spread(z)
    near = _run(_run(full, 1, np.maximum), 1, np.minimum)
    return np.where(near - full > 1.5, np.nan, z)


def bare(z, cell, size):
    """木や建物をなるべく取り除く。size = 取り除く物の幅（m）。だんだん広い窓で、急に高くなる所を見つける"""
    now, gone, before, reach = _spread(z), np.zeros(z.shape, bool), 0, 1
    last = max(1, int(np.ceil(size / 2 / cell)))
    while before < last:
        reach = min(reach, last)
        flat = _run(_run(now, reach, np.minimum), reach, np.maximum)
        gone |= now - flat > min(0.25 + 0.4 * (reach - before) * cell, 2.5)
        now, before, reach = flat, reach, reach * 2
    return np.where(gone, np.nan, z)


def fill(z, reach):
    """すき間が reach ます以内の穴をうめる。外まわりは広げない"""
    have = np.isfinite(z).astype(np.int8)
    if reach < 1 or have.all():
        return z
    wide = np.pad(have, reach)
    closed = _run(_run(wide, reach, np.maximum), reach, np.minimum)[reach:-reach, reach:-reach] > 0
    return np.where(closed, _spread(z), np.nan)


def surface(field, colors=None):
    """ます目を三角形にする。点のない所は張らない。戻り値: (点, 三角形, 三角形の色 か None)"""
    from Core.TerrainModel import surface as net
    points = field.points()
    good = np.isfinite(points[:, 2])
    faces = net(*field.z.shape)
    faces = faces[good[faces].all(1)]
    used = np.zeros(len(points), bool)
    used[faces.ravel()] = True
    place = np.cumsum(used) - 1
    paint = None
    if colors is not None:
        flat = colors.reshape(-1, 3)
        flat = np.stack([_spread(flat[:, i].reshape(field.z.shape)).ravel() for i in range(3)], 1)
        paint = flat[faces].mean(1)
    return points[used], place[faces], paint

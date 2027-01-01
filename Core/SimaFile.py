# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SimaFile.py
"""測量データ共通フォーマット SIMA（.sim）の読み書き（FreeCAD には依存しない）

座標は測量の並び（X = 北、Y = 東、標高）で、単位は m。1行の先頭の3文字が、データの種類を表す。
"""
import csv
import math


class SimaError(ValueError):
    pass


class Sima:
    """points = [(点名, 北, 東, 高さ か None), ...]
    lots = [(画地の名前, [点の番号, ...]), ...]、routes = [(路線の名前, [点の番号, ...], [追加距離 か None, ...]), ...]"""
    def __init__(self):
        self.name, self.points, self.lots, self.routes = "", [], [], []
        self.missing = 0            # 座標のない点を指している行の数
        self.curved = False         # 円弧やクロソイドの区間があるか
        self.sections = False       # 縦断・横断の成果が入っているか

    def spot(self, i):
        """点の座標（北, 東, 高さ）。高さがなければ 0"""
        _name, north, east, z = self.points[i]
        return north, east, z or 0.0


def decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    for code in ("utf-8-sig", "cp932"):
        try:
            return raw.decode(code)
        except UnicodeDecodeError:
            pass
    return raw.decode("cp932", errors="replace")


def _number(text):
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def is_sima(text):
    return any(line.lstrip().upper().startswith("A01,") for line in text.splitlines())


def read(raw):
    text = decode(raw) if isinstance(raw, bytes) else raw
    out, waiting, numbers, names = Sima(), [], {}, {}
    now = None                      # 読んでいる画地か路線: (種類, 名前, [(番号, 点名, 追加距離), ...])
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            row = [c.strip() for c in next(csv.reader([line.strip()]))]
        except (csv.Error, StopIteration):
            continue
        kind, row = row[0].upper(), row + [""] * 6
        if kind == "G00":
            out.name = out.name or row[2]
        elif kind == "A01":
            north, east = _number(row[3]), _number(row[4])
            if north is None or east is None:
                continue
            name = row[2] or row[1] or f"P{len(out.points) + 1}"
            numbers.setdefault(row[1], []).append(len(out.points))
            names.setdefault(name, []).append(len(out.points))
            out.points.append((name, north, east, _number(row[5])))
        elif kind in ("D00", "F00"):
            now = (kind, row[2] or row[1], [])
            waiting.append(now)
        elif kind in ("D99", "F99"):
            now = None
        elif kind == "B01" and now:
            now[2].append([row[1], row[2], None])
        elif kind == "B03" and now and now[2]:          # 構成点の追加距離
            now[2][-1][2] = next((v for v in map(_number, row[1:]) if v is not None), None)
        elif kind in ("C01", "C02") and now:
            out.curved = True
        elif kind in ("H01", "I02"):
            out.sections = True
    if not out.points:
        raise SimaError("empty")
    for kind, name, members in waiting:                 # 座標より先に画地が書いてあるファイルもあるので、最後につなぐ
        found, away = [], []
        for number, label, far in members:
            same = numbers.get(number, [])
            if label and len(same) != 1 or (label and same and out.points[same[0]][0] != label):
                same = [i for i in same if out.points[i][0] == label] or names.get(label, []) or same
            if same:
                if not found or found[-1] != same[0]:
                    found.append(same[0])
                    away.append(far)
            else:
                out.missing += 1
        if kind == "D00":
            if len(found) > 1 and found[0] == found[-1]:
                found.pop()                             # 最初の点に戻る書き方
            if len(found) >= 3:
                out.lots.append((name, found))
        elif len(found) >= 2:
            out.routes.append((name, found, away))
    return out


def read_file(path):
    with open(path, "rb") as f:
        return read(f.read())


def along(data, route):
    """路線の点の、始まりからの距離。追加距離が書いてあればそれを使い、なければ座標から足していく"""
    _name, members, away = route
    out = []
    for k, i in enumerate(members):
        if away[k] is not None:
            out.append(away[k])
        elif k == 0:
            out.append(0.0)
        else:
            out.append(out[-1] + math.dist(data.spot(members[k - 1])[:2], data.spot(i)[:2]))
    return out


def write(name, points, lots):
    """points = [(点名, 北, 東, 高さ か None), ...]、lots = [(名前, [点の番号, ...]), ...]。戻り値はファイルの中身"""
    def _clean(text):
        return str(text).replace(",", " ").replace('"', " ").replace("\r", " ").replace("\n", " ").strip()

    rows = [f"G00,03,{_clean(name)},", "Z00,座標データ,", "A00,"]
    rows += [f"A01,{i},{_clean(p[0])},{p[1]:.3f},{p[2]:.3f},{'' if p[3] is None else format(p[3], '.3f')}," for i, p in enumerate(points, 1)]
    rows.append("A99,")
    if lots:
        rows.append("Z00,画地データ,")
        for n, (lot, members) in enumerate(lots, 1):
            rows.append(f"D00,{n},{_clean(lot)},1,")
            rows += [f"B01,{i + 1},{_clean(points[i][0])}," for i in members]
            rows.append("D99,")
    rows.append("G99,")
    return ("\r\n".join(rows) + "\r\n").encode("cp932", errors="replace")

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/RoadProfile.py
"""道路の縦断計画: 勾配の変わる点と縦断曲線（放物線）から、好きな位置の高さを求める（FreeCAD には依存しない）

位置（追加距離）と高さは m、勾配は比（2 % なら 0.02）。
"""
import bisect
import math
import re
import unicodedata

import numpy as np

# 道路構造令の値。設計速度 km/h: (縦断勾配の標準の上限 %（普通道路）, 凸形の最小半径, 凹形の最小半径, 縦断曲線の最小の長さ)
STANDARD = {120: (2, 11000, 4000, 100), 100: (3, 6500, 3000, 85), 80: (4, 3000, 2000, 70), 60: (5, 1400, 1000, 50),
            50: (6, 800, 700, 40), 40: (7, 450, 450, 35), 30: (8, 250, 250, 25), 20: (9, 100, 100, 20)}
SAME = 1e-6             # これより小さい勾配の差には、曲線を入れない


def read_station(text, style="no", unit=20.0):
    """測点を、始まりからの追加距離（m）にする。読めなければ None
    No.3+5.5、No.3、3+5.5（style が "km" なら 3 km + 5.5 m）、数字だけなら m"""
    text = unicodedata.normalize("NFKC", str(text)).strip().replace(",", "").replace("−", "-")
    found = re.fullmatch(r"no\.?\s*(-?\d+)(?:\s*\+\s*(\d+(?:\.\d*)?))?\s*m?", text, re.I)
    if found:
        return int(found[1]) * unit + float(found[2] or 0.0)
    found = re.fullmatch(r"(-?\d+)\s*\+\s*(\d+(?:\.\d*)?)\s*m?", text)
    if found:
        return int(found[1]) * (1000.0 if style == "km" else unit) + float(found[2])
    found = re.fullmatch(r"-?(?:\d+(?:\.\d*)?|\.\d+)\s*m?", text)
    return float(text.rstrip("m ")) if found else None


class Profile:
    """勾配の変わる点（位置, 高さ, 縦断曲線の長さ）から作る計画高"""
    def __init__(self, stations, heights, lengths):
        self.s, self.z = [float(v) for v in stations], [float(v) for v in heights]
        self.grades = [(b - a) / (t - s) for s, t, a, b in zip(self.s, self.s[1:], self.z, self.z[1:])]
        self.curves = {}
        for i in range(1, len(self.s) - 1):
            size, one, two = float(lengths[i]), self.grades[i - 1], self.grades[i]
            if size > 1e-9 and abs(two - one) > SAME:
                self.curves[i] = {"start": self.s[i] - size / 2, "end": self.s[i] + size / 2, "length": size, "in": one, "out": two,
                                  "base": self.z[i] - one * size / 2, "radius": size / abs(two - one), "crest": two < one}

    @property
    def length(self):
        return self.s[-1] - self.s[0]

    def _curve(self, s):
        """s を含む曲線（曲線の端では None）"""
        k = bisect.bisect_right(self.s, s)
        for i in (k - 1, k):
            c = self.curves.get(i)
            if c and c["start"] + 1e-7 < s < c["end"] - 1e-7:
                return c
        return None

    def height(self, s):
        """計画高。計画の外は、端の勾配のまま延ばす"""
        c = self._curve(s)
        if c:
            x = s - c["start"]
            return c["base"] + c["in"] * x + (c["out"] - c["in"]) * x * x / (2 * c["length"])
        i = min(max(bisect.bisect_right(self.s, s) - 1, 0), len(self.grades) - 1)
        return self.z[i] + self.grades[i] * (s - self.s[i])

    def grade(self, s):
        c = self._curve(s)
        if c:
            return c["in"] + (c["out"] - c["in"]) * (s - c["start"]) / c["length"]
        i = min(max(bisect.bisect_right(self.s, s) - 1, 0), len(self.grades) - 1)
        return self.grades[i]

    def kind(self, s):
        """(上りか下りか, 曲線の形)。up / down / flat と、crest（凸） / sag（凹） / 空"""
        g, c = self.grade(s), self._curve(s)
        way = "up" if g > SAME else "down" if g < -SAME else "flat"
        return way, ("crest" if c["crest"] else "sag") if c else ""

    def tops(self):
        """曲線の中で、一番高い所と一番低い所。[(位置, "high" か "low"), ...]"""
        out = []
        for c in self.curves.values():
            if c["in"] * c["out"] < 0:
                out.append((c["start"] - c["in"] * c["length"] / (c["out"] - c["in"]), "high" if c["crest"] else "low"))
        return out

    def cuts(self, step=1.0):
        """道路を作るときに断面を足す位置。曲線の端と、曲線の中の step ごと"""
        out = []
        for c in self.curves.values():
            n = max(2, int(math.ceil(c["length"] / step)))
            out += [c["start"] + c["length"] * k / n for k in range(n + 1)]
        return sorted(set(out + self.s))

    def lines(self):
        """保存用の文字の並び"""
        return [f"{s!r};{z!r};{self.curves[i]['length'] if i in self.curves else 0.0!r}" for i, (s, z) in enumerate(zip(self.s, self.z))]


def from_lines(lines):
    rows = [[float(v) for v in line.split(";")] for line in lines]
    return Profile(*zip(*rows))


def _lengths(stations, heights, fixed, speed):
    """縦断曲線の長さを決める。fixed が None の点は、設計速度から自動で決め、入らないときは短くする
    戻り値: (長さの一覧, 重なる区間の番号の一覧)"""
    n = len(stations)
    gaps = [b - a for a, b in zip(stations, stations[1:])]
    grades = [(b - a) / g for a, b, g in zip(heights, heights[1:], gaps)]
    out = [0.0] * n
    for i in range(1, n - 1):
        change = grades[i] - grades[i - 1]
        if abs(change) <= SAME:
            continue
        if fixed[i] is not None:
            out[i] = fixed[i]
        elif speed:
            _, crest, sag, least = STANDARD[speed]
            out[i] = math.ceil(max(least, abs(change) * (crest if change < 0 else sag)) / 5.0 - 1e-9) * 5.0
    bad = []
    for i, gap in enumerate(gaps):              # となりの曲線と重ならないようにする
        room, a, b = 2.0 * gap, out[i], out[i + 1]
        if a + b <= room + 1e-9:
            continue
        free = [k for k in (i, i + 1) if fixed[k] is None and out[k] > 0]
        rest = room - sum(out[k] for k in (i, i + 1) if k not in free)
        if not free or rest < 0:
            bad.append(i)
            continue
        total = sum(out[k] for k in free)
        for k in free:
            out[k] = min(out[k], math.floor(out[k] * rest / total * 100.0) / 100.0)
    return out, bad


def design(stations, heights, fixed, through=False, speed=None):
    """計画を作る。through = 登録した高さを必ず通る（False なら、登録した高さは前後の勾配の線の交点）
    戻り値: (Profile, 曲線が重なる区間の番号の一覧)"""
    lengths, bad = _lengths(stations, heights, fixed, speed)
    if not through or bad:
        return Profile(stations, heights, lengths), bad
    aim = np.array(heights, dtype=float)
    points = aim
    for _ in range(12):
        m = np.eye(len(aim))                    # 曲線の中央の高さ = 交点の高さ + 勾配の差 × 長さ ÷ 8
        for i in range(1, len(aim) - 1):
            a, b = lengths[i] / 8.0 / (stations[i] - stations[i - 1]), lengths[i] / 8.0 / (stations[i + 1] - stations[i])
            m[i, i - 1:i + 2] += (a, -a - b, b)
        points = np.linalg.solve(m, aim)
        again, bad = _lengths(stations, points, fixed, speed)
        again = [max(a, b) if fixed[i] is None and a > 0 else b for i, (a, b) in enumerate(zip(lengths, again))]
        if again == lengths or bad:
            break
        # 長くした曲線が重ならないかを、もう一度確かめる
        fits = all(a + b <= 2 * (t - s) + 1e-9 for a, b, s, t in zip(again, again[1:], stations, stations[1:]))
        if not fits:
            break
        lengths = again
    return Profile(stations, points, lengths), bad


def listing(profile, places, marked=()):
    """places の位置の高さに、曲線の端・頂点などを加えた一覧。[(位置, 高さ, 勾配, 種類, [印, ...]), ...]"""
    marks = {}

    def _add(s, name=None):
        key = round(s, 3)
        marks.setdefault(key, (s, []))
        if name:
            marks[key][1].append(name)

    for s in places:
        _add(s)
    _add(profile.s[0], "start")
    _add(profile.s[-1], "end")
    for i, s in enumerate(profile.s[1:-1], 1):
        _add(s, "pvi" if i in profile.curves else "point")
    for c in profile.curves.values():
        _add(c["start"], "bvc")
        _add(c["end"], "evc")
    for s, name in profile.tops():
        _add(s, name)
    return [(s, profile.height(s), profile.grade(s), profile.kind(s), names) for _key, (s, names) in sorted(marks.items())]

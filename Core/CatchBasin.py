# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/CatchBasin.py
"""集水桝の数量の計算（長さは mm、数量は m³・m²）。FreeCAD を使わない

天端（いちばん上の面）が z = 0、底版の上の面が z = -D。壁の穴は、底版の上からの高さで決める
面の順: 0 = 手前（-y）、1 = 右（+x）、2 = 奥（+y）、3 = 左（-x）
"""
import math

NONE, PIPE, DITCH, INLET = range(4)                  # つながる物: なし・管・側溝・横の取入口
FLAT, INVERT, SOAK = range(3)                        # 底: 平ら・インバート・底なし（浸透）
OPEN, GRATE, SLAB = range(3)                         # ふた: なし・グレーチング・コンクリート
SMALL = 300.0                                        # 内径がこれ以下の管の穴は、コンクリートの数量から引かない決まりが多い
WEEP, STRIPS = 50.0, 400


class BasinError(ValueError):
    def __init__(self, reason):
        super(BasinError, self).__init__(reason)
        self.reason = reason


def settle(v):
    """入力をそろえる。作れないときは BasinError"""
    v = dict(v)
    if v["round"]:
        v["L"] = v["B"]
    v["e"], v["g"] = (v["lid_t"], v["ledge"]) if v["lid"] != OPEN else (0.0, 0.0)
    v["tb"] = 0.0 if v["bottom"] == SOAK else v["slab"]
    if v["g"] > v["wall"] - 50:
        raise BasinError("ledge")
    if v["D"] < v["e"] + 100:
        raise BasinError("shallow")
    sides = [dict(s) for s in v["sides"]]
    v["hi"], v["channel"] = 0.0, 0.0
    if v["bottom"] == INVERT:
        ends = [sides[n] for n in (1, 3) if sides[n]["type"] == PIPE]
        if not ends:
            raise BasinError("channel")
        size = max(s["size"] for s in ends)
        for s in ends:
            s["size"], s["z"] = size, 0.0
        v["channel"], v["hi"] = size, size / 2
        if size > v["L"] - 40:
            raise BasinError("wide")
    top = v["D"] - v["e"]
    for n, s in enumerate(sides):
        if s["type"] == NONE:
            continue
        if not (v["bottom"] == INVERT and n in (1, 3) and s["type"] == PIPE):
            s["z"] = max(s["z"], v["hi"])
        width = v["L"] if n in (1, 3) else v["B"]
        if s["size"] > width - (40 if v["round"] else 0):
            raise BasinError("wide")
        high = s["size"] if s["type"] == PIPE else s["h"]
        if s["type"] != DITCH and s["z"] + high > top - 30 or s["type"] == DITCH and s["z"] > v["D"] - 30:
            raise BasinError("high")
    v["sides"] = sides
    return v


def plan_area(v, grow=0.0):
    """内側の線から grow だけ広げた平面の面積（mm²）"""
    if v["round"]:
        return math.pi * (v["B"] / 2 + grow) ** 2
    return (v["B"] + 2 * grow) * (v["L"] + 2 * grow)


def around(v, grow=0.0):
    return math.pi * (v["B"] + 2 * grow) if v["round"] else 2 * (v["B"] + v["L"] + 4 * grow)


def _thick(v, y, ledge=False):
    """壁の中心から横に y の所の、壁の厚み"""
    g = v["g"] if ledge else 0.0
    if not v["round"]:
        return v["wall"] - g
    a, b = v["B"] / 2 + g, v["B"] / 2 + v["wall"]
    return math.sqrt(b * b - y * y) - math.sqrt(max(a * a - y * y, 0.0))


def _over(half, work):
    """-half から half までの積分"""
    d = 2 * half / STRIPS
    return sum(work(-half + d * (i + 0.5)) for i in range(STRIPS)) * d


def opening(v, s):
    """壁にあける穴の体積（mm³）"""
    half = s["size"] / 2
    if s["type"] == PIPE:
        if not v["round"]:
            return math.pi * half ** 2 * v["wall"]
        return half * sum(2 * half * math.cos(a) ** 2 * _thick(v, half * math.sin(a)) for a in (math.pi * ((i + 0.5) / STRIPS - 0.5) for i in range(STRIPS))) * math.pi / STRIPS
    if s["type"] == INLET:
        return s["h"] * _over(half, lambda y: _thick(v, y))
    if s["type"] == DITCH:
        low = max(v["D"] - v["e"] - s["z"], 0.0)
        return _over(half, lambda y: low * _thick(v, y) + (v["D"] - s["z"] - low) * _thick(v, y, True))
    return 0.0


def weeps(v):
    """浸透桝の壁の小さな穴: [(面, 横の位置, 底からの高さ), ...]。つながる物がある面には、あけない"""
    if v["bottom"] != SOAK:
        return []
    rows = [z for z in (200.0 + 300.0 * i for i in range(40)) if z < v["D"] - v["e"] - 200]
    out = []
    for n, s in enumerate(v["sides"]):
        if s["type"] != NONE:
            continue
        wide = (v["L"] if n in (1, 3) else v["B"]) - 200
        cols = [0.0] if v["round"] or wide < 200 else [-wide / 2 + wide * i / int(wide // 200) for i in range(int(wide // 200) + 1)]
        out += [(n, y, z) for z in rows for y in cols]
    return out


def steps(v):
    """足掛け金物の高さ（天端から下へ）"""
    if not v["steps"]:
        return []
    return [d for d in (300.0 + 300.0 * i for i in range(60)) if d < v["D"] - v["hi"] - 150]


def rings(v):
    """組立式の、下からの部材の高さ。いちばん下は底版つき"""
    if v["cast"]:
        return [v["D"] + v["tb"]]
    left, out = v["D"], []
    while left > 1e-6:
        h = min(v["block"], left)
        if 0 < left - h < 100:                       # うすすぎる部材を残さない
            h = left
        out.append(h)
        left -= h
    out[0] += v["tb"]
    return out


def quantities(v):
    """1か所あたりの数量"""
    w, D = v["wall"], v["D"]
    shell = plan_area(v, w) * (D + v["tb"]) - plan_area(v) * D - (plan_area(v, v["g"]) - plan_area(v)) * v["e"]
    fill = 0.0
    if v["hi"]:
        r = v["hi"]
        # 溝の長さは、左右の内側の壁まで
        long_ = (lambda y: v["B"]) if not v["round"] else (lambda y: 2 * math.sqrt(v["B"] ** 2 / 4 - y * y))
        fill = plan_area(v) * r - sum((r * math.cos(a)) ** 2 * long_(r * math.sin(a)) for a in (math.pi * ((i + 0.5) / STRIPS - 0.5) for i in range(STRIPS))) * math.pi / STRIPS
    small = large = 0.0
    form = around(v, w) * (D + v["tb"]) + around(v) * (D - v["hi"])
    for s in v["sides"]:
        cut = opening(v, s)
        if s["type"] == PIPE and s["size"] <= SMALL:
            small += cut
            continue
        large += cut
        if s["type"] == PIPE:
            form -= 2 * math.pi * s["size"] ** 2 / 4
        elif s["type"] == DITCH:
            form += -2 * s["size"] * (D - s["z"]) + 2 * (D - s["z"]) * w
        elif s["type"] == INLET:
            form += -2 * s["size"] * s["h"] + 2 * (s["size"] + s["h"]) * w
    holes = weeps(v)
    spot = {"type": PIPE, "size": WEEP}
    if holes and v["round"]:
        small += len(holes) * opening(v, spot)
    else:
        small += len(holes) * math.pi * WEEP ** 2 / 4 * w
    count = shell + fill - large
    m = v["margin"]
    bed = plan_area(v, w + m)
    lean, stone = bed * v["lean"], bed * v["stone"]
    if v["bottom"] == SOAK:                          # まわりにも砕石を入れる
        stone += (plan_area(v, w + m) - plan_area(v, w)) * max(D - 300, 0)
    deep = D + v["tb"] + v["lean"] + v["stone"]
    a, b = v["B"] + 2 * (w + m + v["work"]), v["L"] + 2 * (w + m + v["work"])
    a2, b2 = a + 2 * v["slope"] * deep, b + 2 * v["slope"] * deep
    dig = deep / 6 * (a * b + (a + a2) * (b + b2) + a2 * b2)
    gone = plan_area(v, w) * (D + v["tb"]) + lean + stone
    lid = (plan_area(v, v["g"] - 5) * v["lid_t"] * 1.0) if v["lid"] == SLAB else 0.0
    q = {"concrete": count, "real": count - small, "small": small, "lid": lid, "lean": lean, "stone": stone, "dig": dig, "fill": dig - gone, "gone": gone}
    q = {k: x / 1e9 for k, x in q.items()}
    q["form"] = form / 1e6
    q["weight"] = q["real"] * 2.45
    q["steps"], q["blocks"], q["weeps"] = len(steps(v)), len(rings(v)), len(holes)
    return q


def sump(v):
    """泥のたまる深さ。つながる物がなければ None"""
    low = [s["z"] for s in v["sides"] if s["type"] in (PIPE, DITCH)]
    return min(low) if low else None

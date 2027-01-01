# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/ThrustBlock.py
"""スラストブロックの計算（FreeCAD には依存しない）

長さは m、力は kN、圧力と土圧は kN/m2。x = 水平に押される向き、y = 横、z = 上。
式は、土地改良事業計画設計基準「パイプライン」9.8 スラスト力の検討の考え方による。
"""
import math

import numpy as np

WATER = 9.8             # 水の単位体積重量
KINDS = ("hbend", "tee", "cap", "reducer", "valve", "vbend")

# 管の外径 mm。(日本語, 英語, {呼び径: 外径})
PIPES = (
    ("ダクタイル鉄管（日本）", "Ductile iron (Japan, JIS/JWWA)", {
        75: 93.0, 100: 118.0, 150: 169.0, 200: 220.0, 250: 271.6, 300: 322.8, 350: 374.0, 400: 425.6, 450: 476.8, 500: 528.0, 600: 630.8,
        700: 733.0, 800: 836.0, 900: 939.0, 1000: 1041.0, 1100: 1144.0, 1200: 1246.0, 1350: 1400.0, 1500: 1554.0}),
    ("ダクタイル鉄管（ISO 2531・EN 545）", "Ductile iron (ISO 2531 / EN 545)", {
        80: 98.0, 100: 118.0, 125: 144.0, 150: 170.0, 200: 222.0, 250: 274.0, 300: 326.0, 350: 378.0, 400: 429.0, 450: 480.0, 500: 532.0,
        600: 635.0, 700: 738.0, 800: 842.0, 900: 945.0, 1000: 1048.0, 1200: 1255.0, 1400: 1462.0, 1600: 1668.0}),
    ("塩ビ管（水道用 VP・HIVP）", "PVC (Japan, VP / HIVP)", {50: 60.0, 75: 89.0, 100: 114.0, 150: 165.0}),
    ("ポリエチレン管（水道配水用）", "Polyethylene (Japan, HPPE)", {50: 63.0, 75: 90.0, 100: 125.0, 150: 180.0, 200: 250.0}),
    ("鋼管", "Steel (Japan, JIS)", {
        80: 89.1, 100: 114.3, 125: 139.8, 150: 165.2, 200: 216.3, 250: 267.4, 300: 318.5, 350: 355.6, 400: 406.4, 450: 457.2, 500: 508.0,
        600: 609.6, 700: 711.2, 800: 812.8, 900: 914.4, 1000: 1016.0, 1200: 1219.2, 1500: 1524.0}),
)
# 土の目安: (日本語, 英語, 単位体積重量, 水中の単位体積重量, 内部摩擦角, 底面の摩擦係数)
SOILS = (
    ("砂・砂質土", "Sand / sandy soil", 18.0, 10.0, 30.0, 0.5), ("砂利・れき", "Gravel", 20.0, 11.0, 35.0, 0.6),
    ("かたい粘土", "Stiff clay", 18.0, 9.0, 20.0, 0.5), ("やわらかい粘土", "Soft clay", 16.0, 7.0, 10.0, 0.3),
)


def area(d):
    return math.pi * d * d / 4.0


def thrust(v):
    """押す力。(水平, 上向きが正の鉛直)"""
    a, b = area(v["d"]), area(v["d2"])
    push = (v["pressure"] + v["speed"] ** 2) * a            # 流れの向きが変わる力も少し入る（水の密度 × 流速²）
    if v["kind"] == "hbend":
        return 2.0 * push * math.sin(math.radians(v["angle"]) / 2.0), 0.0
    if v["kind"] == "vbend":
        one, two = math.radians(v["slope1"]), math.radians(v["slope2"])
        return push * (math.cos(one) - math.cos(two)), push * (math.sin(one) - math.sin(two))
    return {"tee": v["pressure"] * b, "cap": v["pressure"] * a, "valve": v["pressure"] * a, "reducer": v["pressure"] * (a - b)}[v["kind"]], 0.0


def legs(v):
    """管の中心の折れ点から出る管。[(向き, 外径), ...]"""
    d, e = v["d"], v["d2"]
    if v["kind"] == "hbend":
        half = math.radians(v["angle"]) / 2.0
        return [((-math.sin(half), s * math.cos(half), 0.0), d) for s in (1.0, -1.0)]
    if v["kind"] == "tee":
        return [((0.0, 1.0, 0.0), d), ((0.0, -1.0, 0.0), d), ((-1.0, 0.0, 0.0), e)]
    if v["kind"] == "vbend":
        one, two = math.radians(v["slope1"]), math.radians(v["slope2"])
        flip = -1.0 if math.cos(one) < math.cos(two) else 1.0           # 押される向きを +x にそろえる
        return [((-flip * math.cos(one), 0.0, -math.sin(one)), d), ((flip * math.cos(two), 0.0, math.sin(two)), d)]
    out = [((-1.0, 0.0, 0.0), d)]
    if v["kind"] != "cap":
        out.append(((1.0, 0.0, 0.0), e if v["kind"] == "reducer" else d))
    return out


def turn(v):
    """曲管の曲がる角度（度）"""
    return v["angle"] if v["kind"] == "hbend" else abs(v["slope2"] - v["slope1"]) if v["kind"] == "vbend" else 0.0


def bow(v):
    """曲管の丸みで、管が折れ点から内側へ寄る長さ"""
    return 1.5 * v["d"] * (1.0 / math.cos(math.radians(turn(v)) / 2.0) - 1.0)


def through(v):
    """ブロックの背面を突き抜けて出る管の断面積"""
    return {"reducer": area(v["d2"]), "valve": area(v["d"]), "vbend": area(v["d"])}.get(v["kind"], 0.0)


def least(v):
    """管を包むのに要る大きさ (幅, 高さ, 奥行き)"""
    big = max(v["d"], v["d2"]) if v["kind"] == "tee" else v["d"]
    wrap = big + 2.0 * v["wrap"]
    wide, deep = wrap, wrap
    if v["kind"] == "hbend":
        wide = max(wide, 3.0 * v["d"] * math.sin(math.radians(v["angle"]) / 2.0))
        deep += bow(v)
    if v["kind"] == "vbend":                    # 縦の曲管は、丸みが斜めに寄る分だけ高さと奥行きが要る
        more = math.sqrt(2.0) * bow(v)
        return wide, wrap + more, deep + more
    return wide, wrap, deep


def front(v, deep):
    """ブロックの前の面から、管の中心の折れ点までの長さ"""
    if v["kind"] in ("reducer", "valve", "vbend"):
        return deep / 2.0
    return v["wrap"] + v["d"] / 2.0 + (bow(v) if v["kind"] == "hbend" else 0.0) + 0.0 * deep


def _stress(z, v):
    """深さ z での、土の重さによる鉛直の有効な圧力"""
    dry = np.minimum(z, v["water"])
    return v["soil"] * dry + v["wet"] * (z - dry)


def _pile(z, v):
    """0 から z までの _stress の合計（積分）"""
    dry = np.minimum(z, v["water"])
    rest = z - dry
    return v["soil"] * dry * dry / 2.0 + v["soil"] * dry * rest + v["wet"] * rest * rest / 2.0


def check(v, wide, high, deep):
    """ブロックの大きさ（数でも、数の並びでもよい）に対する計算。戻り値は、途中の値も入った辞書"""
    wide, high, deep = (np.asarray(x, dtype=float) for x in (wide, high, deep))
    push, lift = thrust(v)
    push = abs(push)
    middle = v["cover"] + v["d"] / 2.0
    roof = np.minimum(v["roof"], max(v["cover"] - v["wrap"], 0.0))      # ブロックの上の土の厚さの最小
    top = np.maximum(middle - high / 2.0, roof)
    foot = top + high
    before = front(v, deep)
    base = wide * deep
    inside, water = 0.0, 0.0
    for d, size in legs(v):                     # ブロックの中を通る管の長さ
        reach = np.full(np.broadcast(wide, high, deep).shape, np.inf)
        for way, limits in ((d[0], (before, deep - before)), (d[1], (wide / 2.0, wide / 2.0)), (d[2], (foot - middle, middle - top))):
            if abs(way) > 1e-9:
                reach = np.minimum(reach, (limits[1] if way > 0 else limits[0]) / abs(way))
        inside = inside + reach * area(size)
        water = water + reach * area(size) * 0.9 * WATER                # 管の重さは入れず、水だけを見込む（安全側）
    concrete = np.maximum(wide * high * deep - inside, 0.0)
    w1, w3 = base * _stress(top, v), concrete * v["concrete"]
    under = np.clip(foot - np.maximum(top, v["water"]), 0.0, None)
    float_ = WATER * base * under
    weight = w1 + water + w3 - float_
    rub = v["friction"] * np.maximum(weight - max(lift, 0.0), 0.0)
    kp = math.tan(math.radians(45.0 + v["phi"] / 2.0)) ** 2
    hole = through(v)
    back = np.maximum(kp * (wide * (_pile(foot, v) - _pile(top, v)) - hole * _stress(np.float64(middle), v)), 0.0) * v["passive"]
    face = np.maximum(wide * high - hole, 0.0)
    if v["method"] == "bearing":
        rub, back = 0.0 * weight, face * v["bearing"]
    total = base * v["soil"] * top + water + w3
    ground = (total + max(-lift, 0.0)) / base
    tail = deep - before
    return {"push": push, "lift": lift, "middle": middle, "top": top, "foot": foot, "front": before, "tail": tail, "base": base,
            "concrete": concrete, "w1": w1, "w2": water, "w3": w3, "float": float_, "weight": weight, "rub": rub, "back": back,
            "resist": rub + back, "kp": kp, "hole": hole, "face": face, "ground": ground,
            "slide": (rub + back) / push if push > 1e-9 else np.full(np.shape(weight), np.inf),
            "hold": weight / lift if lift > 1e-9 else np.full(np.shape(weight), np.inf)}


def good(v, r):
    """滑り・浮き上がり・沈下のどれも満たすか"""
    return (r["slide"] >= v["safe"] - 1e-9) & (r["hold"] >= v["safe_up"] - 1e-9) & (r["ground"] <= v["capacity"] + 1e-9)


def spread(v, wide, high, tail):
    """管の力が、鉄筋のないコンクリートの中を45°で広がって、背面の端まで届くか"""
    hand = {"hbend": 2.0, "tee": 2.0}.get(v["kind"], 1.0) * v["d"]
    return (wide <= hand + 2.0 * tail + 1e-9) & (high <= v["d"] + 2.0 * tail + 1e-9)


def smallest(v, others=()):
    """条件を満たす、コンクリートが一番少ない大きさ (幅, 高さ, 奥行き)。見つからなければ None
    others = 同じ大きさにそろえる、ほかの曲がり"""
    every = [v] + list(others)
    low = [max(sizes) for sizes in zip(*(least(x) for x in every))]
    unit = 0.05 if v["d"] < 0.35 else 0.1
    for step in (unit, unit * 2, unit * 5):
        sizes = [math.ceil(x / step - 1e-9) * step + step * np.arange(46) for x in low]
        b, h, t = np.meshgrid(*sizes, indexing="ij")
        r = check(v, b, h, t)
        fine = good(v, r) & spread(v, b, h, r["tail"])
        for x in others:
            q = check(x, b, h, t)
            fine &= good(x, q) & spread(x, b, h, q["tail"])
        if v["kind"] != "vbend" and (fine & (h <= b + 1e-9)).any():     # 横長のほうが、掘る深さが少なく安定する
            fine &= h <= b + 1e-9
        if fine.any():
            cost = np.where(fine, r["concrete"] + 1e-4 * (abs(b - h) + abs(t - h)), np.inf)
            k = np.unravel_index(int(cost.argmin()), cost.shape)
            return tuple(round(float(x[k]), 3) for x in (b, h, t))
    return None

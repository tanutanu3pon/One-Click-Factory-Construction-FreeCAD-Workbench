# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/TrenchShoring.py
"""簡易土留め（溝掘りの土留め）の計算（FreeCAD には依存しない）

深さ 3 m までの小規模な土留めの慣用計算。単位は m、kN。土圧はランキン・レゾールの式による。
・根入れ: 一番下の切梁（切梁がないときは矢板の先）のまわりで、主働土圧と受働土圧のモーメントがつり合う長さの 1.2 倍。掘削深さの半分以上
・矢板: 切梁と切梁の間、一番下の切梁と仮想支点（受働土圧の合力の位置）の間を、単純ばりとして計算する
・腹起し: 切梁と切梁の間を単純ばりとして計算する
切梁を入れる前の途中の掘削も、1段ずつ調べる。
"""
import math

WATER = 9.8                     # 水の単位体積重量 kN/m³
DIG_BELOW = 0.5                 # 切梁を入れるために、その位置より余分に掘る深さ m
STEP = 0.01

# 土の種類: 日本語, 英語, 単位体積重量 kN/m³, 内部摩擦角 °, 粘着力 kN/m²
SOILS = [("砂・砂質土（ゆるい）", "Sand, loose", 17, 25, 0), ("砂・砂質土（ふつう）", "Sand, medium", 18, 30, 0), ("砂・砂質土（締まっている）", "Sand, dense", 19, 35, 0),
         ("れき・砂れき", "Gravel", 20, 35, 0), ("埋め戻し土・盛土", "Fill", 18, 25, 0), ("粘性土（やわらかい）", "Clay, soft", 15, 0, 20),
         ("粘性土（ふつう）", "Clay, medium", 16, 0, 35), ("粘性土（かたい）", "Clay, stiff", 17, 0, 60)]

# 矢板: 日本語, 英語, 種類, 断面係数 cm³/m, 1枚の幅 m, 1枚の質量 kg/m, 高さ m, 厚さ m, 許容曲げ応力 N/mm²
SHEETS = [("軽量鋼矢板 LSP-1（t5）", "Light sheet pile LSP-1 (t5)", "steel", 33.3, 0.250, 12.9, 0.036, 0.005, 210),
          ("軽量鋼矢板 LSP-2（t4）", "Light sheet pile LSP-2 (t4)", "steel", 48.6, 0.250, 11.8, 0.035, 0.004, 210),
          ("軽量鋼矢板 LSP-2（t5）", "Light sheet pile LSP-2 (t5)", "steel", 59.7, 0.250, 14.8, 0.036, 0.005, 210),
          ("軽量鋼矢板 LSP-2N（t5）", "Light sheet pile LSP-2N (t5)", "steel", 96.5, 0.250, 14.8, 0.043, 0.005, 210),
          ("軽量鋼矢板 LSP-3A（t4）", "Light sheet pile LSP-3A (t4)", "steel", 115.0, 0.333, 14.2, 0.050, 0.004, 210),
          ("軽量鋼矢板 LSP-3B（t5）", "Light sheet pile LSP-3B (t5)", "steel", 171.0, 0.333, 21.6, 0.074, 0.005, 210),
          ("軽量鋼矢板 LSP-3B（t6）", "Light sheet pile LSP-3B (t6)", "steel", 204.0, 0.333, 25.9, 0.075, 0.006, 210),
          ("木矢板 厚さ30mm", "Timber sheeting 30 mm", "wood", 150.0, 0.200, 0.2 * 0.030 * 500, 0.030, 0.030, 10.5),
          ("木矢板 厚さ45mm", "Timber sheeting 45 mm", "wood", 337.5, 0.200, 0.2 * 0.045 * 500, 0.045, 0.045, 10.5),
          ("木矢板 厚さ60mm", "Timber sheeting 60 mm", "wood", 600.0, 0.200, 0.2 * 0.060 * 500, 0.060, 0.060, 10.5)]
# 腹起し: 日本語, 英語, 断面係数 cm³, 幅（溝の内側へ出る寸法）m, 高さ m, 許容曲げ応力 N/mm²
WALERS = [("アルミ腹起し 130×70", "Aluminum waler 130 x 70", 61.0, 0.070, 0.130, 150), ("H形鋼 H-100", "H-100", 75.6, 0.100, 0.100, 210), ("H形鋼 H-150", "H-150", 216.0, 0.150, 0.150, 210),
          ("H形鋼 H-200", "H-200", 472.0, 0.200, 0.200, 210), ("木材 150×150", "Timber 150 x 150", 562.5, 0.150, 0.150, 10.5)]
KINDS = [("矢板と、腹起し・切梁", "Sheets with walers and struts"), ("たて込み簡易土留め（スライドレール方式）", "Drag box, slide rail type"), ("たて込み簡易土留め（縦ばりプレート方式）", "Drag box, vertical beam type")]


class ShoringError(ValueError):
    def __init__(self, reason, *facts):
        super().__init__(reason)
        self.reason, self.facts = reason, facts


class Soil:
    """一様な土。water = 地面から地下水までの深さ（なければ None）"""
    def __init__(self, weight, angle, stick, load, water=None):
        self.weight, self.angle, self.stick, self.load, self.water = weight, angle, stick, load, water
        t = math.tan(math.radians(45 - angle / 2))
        self.ka, self.kp = t * t, 1 / (t * t)

    def over(self, z, top=0.0, load=0.0):
        """深さ z で、土の重さによる鉛直の圧力（水の中は、水中の重さ）。top = 土の表面の深さ"""
        if z <= top:
            return load
        dry = z if self.water is None else min(max(self.water, top), z)
        return load + self.weight * (dry - top) + max(self.weight - 9.0, 1.0) * (z - dry)

    def active(self, z):
        """うしろの土が押す力 kN/m²。粘性土は、0.3 × 土の重さを下限にする"""
        over = self.over(z, 0.0, self.load)
        value = self.ka * over - 2 * self.stick * math.sqrt(self.ka)
        low = 0.3 * self.over(z) if self.stick > 0 else 0.0
        return max(value, low, 0.0)

    def passive(self, z, bottom):
        """掘った底より下の土が支える力 kN/m²"""
        return self.kp * self.over(z, bottom) + 2 * self.stick * math.sqrt(self.kp) if z >= bottom else 0.0

    def push(self, z, bottom):
        """水圧の差 kN/m²（溝の中の水は、底までくみ出しているとする）"""
        if self.water is None or z <= self.water:
            return 0.0
        return WATER * (z - self.water) if z <= bottom else WATER * max(bottom - self.water, 0.0) if self.water < bottom else 0.0


def beam(points):
    """単純ばり。points = [(位置, 荷重), ...]（等間隔でなくてよい）。戻り値: (左の反力, 右の反力, 一番大きいモーメント, その位置)"""
    a, b = points[0][0], points[-1][0]
    size = b - a
    if size <= 1e-9:
        return 0.0, 0.0, 0.0, a
    total = moment = 0.0
    for (x0, p0), (x1, p1) in zip(points, points[1:]):
        d = x1 - x0
        total += (p0 + p1) / 2 * d
        moment += d * (p0 * (2 * x0 + x1) + p1 * (x0 + 2 * x1)) / 6 - a * (p0 + p1) / 2 * d
    right = moment / size
    left = total - right
    shear, m, best = left, 0.0, (0.0, a)
    for (x0, p0), (x1, p1) in zip(points, points[1:]):
        d = x1 - x0
        n = max(1, int(d / STEP))
        for i in range(n):                      # せん断力が 0 になる所を探す
            h = d / n
            q0, q1 = p0 + (p1 - p0) * i / n, p0 + (p1 - p0) * (i + 1) / n
            m += shear * h - h * h * (2 * q0 + q1) / 6
            shear -= (q0 + q1) / 2 * h
            if abs(m) > abs(best[0]):
                best = (m, x0 + d * (i + 1) / n)
    return left, right, abs(best[0]), best[1]


def _line(a, b, work):
    n = max(2, int(math.ceil((b - a) / STEP)))
    return [(a + (b - a) * i / n, work(a + (b - a) * i / n)) for i in range(n + 1)]


def stage(soil, bottom, struts):
    """1つの掘削の段階を計算する。bottom = そのときの底の深さ、struts = 効いている切梁の深さの一覧
    戻り値の辞書: need = つり合いの根入れ、moment、loads = [(切梁の深さ, 反力 kN/m), ...]、point = 仮想支点の深さ"""
    def _back(z):
        return soil.active(z) + soil.push(z, bottom)

    pivot = struts[-1] if struts else None
    push = lean = 0.0                           # うしろから押す力と、前から支える力の、支点まわりのモーメント
    arm_push = arm_hold = force_push = force_hold = 0.0
    z = 0.0 if pivot is None else pivot
    need = None
    limit = bottom + 12.0
    while z < limit:
        mid = z + STEP / 2
        p = _back(mid) * STEP
        r = soil.passive(mid, bottom) * STEP
        force_push += p
        force_hold += r
        arm_push += p * mid
        arm_hold += r * mid
        z += STEP
        if pivot is None:                       # 自立: 矢板の先のまわり
            push, lean = force_push * z - arm_push, force_hold * z - arm_hold
        else:
            push, lean = arm_push - force_push * pivot, arm_hold - force_hold * pivot
        if z >= bottom and lean >= push:
            need = max(z - bottom, 0.0)
            break
    if need is None:
        raise ShoringError("embed", bottom)
    out = {"bottom": bottom, "struts": list(struts), "need": need, "loads": [], "spans": []}
    if pivot is None:
        shear = moment = best = 0.0
        z = 0.0
        while z < bottom + need:                # 差し引きの力が 0 になる所で、モーメントが一番大きい
            mid = z + STEP / 2
            moment += shear * STEP
            shear += (_back(mid) - soil.passive(mid, bottom)) * STEP
            best = max(best, moment)
            z += STEP
        out.update(moment=best, point=None)
        return out
    center = arm_hold / force_hold if force_hold > 0 else bottom
    out["point"] = center

    def _load(z):
        return max(_back(z) - soil.passive(z, bottom), 0.0) if z > bottom else _back(z)

    loads = [0.0] * len(struts)
    top = _line(0.0, struts[0], _back) if struts[0] > 0 else [(0.0, 0.0), (0.0, 0.0)]
    above = sum((a[1] + b[1]) / 2 * (b[0] - a[0]) for a, b in zip(top, top[1:]))
    hang = sum((a[1] + b[1]) / 2 * (b[0] - a[0]) * (struts[0] - (a[0] + b[0]) / 2) for a, b in zip(top, top[1:]))
    loads[0] += above
    most = hang
    out["spans"].append((0.0, struts[0], hang))
    marks = struts + [max(center, bottom + 0.01)]
    for i, (a, b) in enumerate(zip(marks, marks[1:])):
        left, right, m, _at = beam(_line(a, b, _load))
        loads[i] += left
        if i + 1 < len(struts):
            loads[i + 1] += right
        most = max(most, m)
        out["spans"].append((a, b, m))
    out.update(moment=most, loads=list(zip(struts, loads)))
    return out


def strut_levels(depth, count, first, last):
    """切梁の深さの一覧。first = 1段目の深さ、last = 掘った底から一番下の切梁までの高さ"""
    if count <= 0:
        return []
    first = min(first, depth - 0.3)
    if count == 1:
        return [round(first, 3)]
    low = max(depth - last, first + 0.3 * (count - 1))
    return [round(first + (low - first) * i / (count - 1), 3) for i in range(count)]


def advise(depth):
    """深さから、切梁の段数のめやす"""
    return 0 if depth <= 1.2 else 1 if depth <= 2.0 else 2 if depth <= 3.5 else 3


class Design:
    """土留めの検討。v = 設定（画面の get_values）"""
    def __init__(self, v):
        self.v = v
        self.depth, self.width = v["depth"], v["width"]
        self.soil = Soil(v["weight"], v["angle"], v["stick"], v["load"], v["water"])
        self.levels = strut_levels(self.depth, v["count"], v["first"], v["last"])
        self.checks, self.stages = [], []       # checks = [(鍵, 値, 限度, 単位, よいか), ...]
        if any(b - a < 0.2 for a, b in zip(self.levels, self.levels[1:])) or (self.levels and self.levels[-1] > self.depth - 0.1):
            raise ShoringError("levels")
        if v["kind"] == 0:
            self._sheets()
        else:
            self._box()
        self._ground()

    # ---- 矢板と切梁
    def _sheets(self):
        v = self.v
        for i, d in enumerate(self.levels):
            dig = min(d + DIG_BELOW, self.depth)
            if dig < self.depth - 1e-9:
                self.stages.append(stage(self.soil, dig, self.levels[:i]))
        self.stages.append(stage(self.soil, self.depth, self.levels))
        if v["remove"] and len(self.levels) > 1:                # 埋め戻しながら、下の切梁から外すとき
            for i in range(len(self.levels) - 1, 0, -1):
                self.stages.append(dict(stage(self.soil, min(self.levels[i] + 0.3, self.depth), self.levels[:i]), back=True))
        toe = max(s["bottom"] + s["need"] * 1.2 for s in self.stages)
        self.embed = max(toe - self.depth, self.depth / 2)
        self.long = math.ceil((v["above"] + self.depth + self.embed) / 0.5 - 1e-6) * 0.5
        self.embed_used = self.long - v["above"] - self.depth
        self.moment = max(s["moment"] for s in self.stages)
        self.loads = {}
        for s in self.stages:
            for d, r in s["loads"]:
                self.loads[d] = max(self.loads.get(d, 0.0), r)
        self.reaction = max(self.loads.values(), default=0.0)
        self.sheet = self._pick(SHEETS, v["sheet"], self.moment, 3, 8, v["family"])
        self.checks.append(("sheet", self.moment * 1000 / SHEETS[self.sheet][3], SHEETS[self.sheet][8], "N/mm²"))
        self.waler, self.waler_moment, self.strut_force = None, 0.0, 0.0
        if self.levels:
            self.waler_moment = self.reaction * v["pitch"] ** 2 / 8
            self.waler = self._pick(WALERS, v["waler"], self.waler_moment, 2, 5, None)
            self.checks.append(("waler", self.waler_moment * 1000 / WALERS[self.waler][2], WALERS[self.waler][5], "N/mm²"))
            self.strut_force = self.reaction * v["pitch"]
            self.checks.append(("strut", self.strut_force, v["strut"], "kN"))

    @staticmethod
    def _pick(table, index, moment, z, limit, family):
        """index が None なら、もつ物の中で一番軽い（小さい）物"""
        if index is not None:
            return index
        rows = [i for i, r in enumerate(table) if family is None or r[2] == family]
        good = [i for i in rows if moment * 1000 / table[i][z] <= table[i][limit]]
        if family is None:
            good = [i for i in good if i != len(table) - 1] or good             # 木材は、自動では選ばない
        return min(good, key=lambda i: table[i][z]) if good else max(rows, key=lambda i: table[i][z] * table[i][limit])

    # ---- たて込み簡易土留め
    def _box(self):
        """パネルにかかる土圧と、切梁の力だけを出す。部材の強さは製品のカタログの値と比べる"""
        soil, deep = self.soil, self.depth
        self.embed = self.embed_used = self.v["panel_in"]
        self.long = deep + self.embed + self.v["above"]
        self.top_pressure = soil.active(deep) + soil.push(deep, deep)
        line = _line(0.0, deep, lambda z: soil.active(z) + soil.push(z, deep))
        whole = sum((a[1] + b[1]) / 2 * (b[0] - a[0]) for a, b in zip(line, line[1:]))
        self.loads, marks = {}, [0.0] + [(a + b) / 2 for a, b in zip(self.levels, self.levels[1:])] + [deep]
        for d, a, b in zip(self.levels, marks, marks[1:]):      # 切梁の間を半分ずつ受け持つ
            part = _line(a, b, lambda z: soil.active(z) + soil.push(z, deep))
            self.loads[d] = sum((p[1] + q[1]) / 2 * (q[0] - p[0]) for p, q in zip(part, part[1:]))
        self.reaction = max(self.loads.values(), default=whole)
        self.strut_force = self.reaction * self.v["panel"]
        self.moment, self.sheet, self.waler, self.waler_moment = 0.0, None, None, 0.0
        if self.v["panel_limit"] > 0:
            self.checks.append(("panel", self.top_pressure, self.v["panel_limit"], "kN/m²"))
        self.checks.append(("strut", self.strut_force, self.v["strut"], "kN"))

    # ---- 掘った底の安定
    def _ground(self):
        soil = self.soil
        self.boil = self.heave = None
        head = 0.0 if soil.water is None else self.depth - soil.water
        if head > 0 and soil.stick <= 0:                        # 砂: ボイリング（テルツァギーの方法）
            self.boil = 2 * max(soil.weight - 9.0, 1.0) * self.embed_used / (WATER * head)
        if soil.stick > 0 and soil.angle < 20:                  # 粘土: ヒービング（安定数）
            self.heave = (soil.weight * self.depth + soil.load) / soil.stick

    def passed(self):
        return all(value <= limit for _k, value, limit, _u in self.checks) and (self.boil is None or self.boil >= 1.5) and (self.heave is None or self.heave < 5.14)


def layout(length, pitch):
    """長さ length に、間隔が pitch を超えないように並べる: 始まりからの位置の一覧"""
    n = max(1, math.ceil(length / pitch - 1e-6))
    return [(i + 0.5) * length / n for i in range(n)]

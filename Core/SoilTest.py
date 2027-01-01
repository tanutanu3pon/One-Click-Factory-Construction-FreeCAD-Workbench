# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SoilTest.py
"""現場の試験の計算（FreeCAD には依存しない）: 砂置換法（JIS A 1214）と、骨材の水分（JIS A 1125、フライパン法）

質量は g、密度は g/cm3、割合は %。
"""
import math

# 締固め度の規格値: (日本語, 英語, 1つずつの下限, {孔の数: 平均の下限})。国の「品質管理基準及び規格値」による
STANDARDS = (
    ("下層路盤", "Lower base course", 93.0, {3: 97.0, 6: 96.0, 10: 95.0}),
    ("上層路盤（粒度調整）", "Upper base course (graded)", 93.0, {3: 96.5, 6: 95.5, 10: 95.0}),
    ("上層路盤（セメント安定処理）", "Upper base course (cement treated)", 93.0, {3: 96.5, 6: 95.5, 10: 95.0}),
    ("路床・構造物の取付け部（A・B法）", "Subgrade (compaction test A/B)", 95.0, {}),
    ("路床・構造物の取付け部（C・D・E法）", "Subgrade (compaction test C/D/E)", 90.0, {}),
    ("路体（A・B法）", "Embankment (compaction test A/B)", 90.0, {}),
)
# 土の最大粒径 mm: 試験孔の体積の目安 cm3
HOLES = ((4.75, 700.0), (13.2, 1400.0), (26.5, 2100.0), (53.0, 2800.0))
SPREAD = 0.85           # 較正のばらつきの限度（平均に対する %）


def near(value, digits):
    """四捨五入（5 は必ず切り上げる）"""
    k = 10.0 ** digits
    return math.copysign(math.floor(abs(value) * k + 0.5 + 1e-7) / k, value) if value else 0.0


def water_density(celsius):
    """水の密度 g/cm3"""
    return 1.0 - (celsius + 288.9414) / (508929.2 * (celsius + 68.12963)) * (celsius - 3.9863) ** 2


def average(values):
    """較正の平均。戻り値: (平均, ばらつき %) か None"""
    values = [v for v in values if v]
    if not values:
        return None
    middle = sum(values) / len(values)
    return middle, (max(values) - min(values)) / middle * 100.0


def moisture(wet, dry, dish):
    """含水比・含水率（乾いた質量に対する %）。値がおかしければ None"""
    if wet is None or dry is None:
        return None
    base = dry - (dish or 0.0)
    return (wet - dry) / base * 100.0 if base > 0 and wet >= dry else None


def sand(hole, density, funnel, most=0.0, grain=0.0):
    """砂置換法の1つの孔。hole = {soil, before, after, w}、density = 砂の密度、funnel = 漏斗を満たす砂
    most = 最大乾燥密度、grain = 土粒子の密度（どちらも 0 なら使わない）。求められなければ None"""
    used = hole["before"] - hole["after"] - funnel
    if used <= 0 or hole["soil"] <= 0 or density <= 0:
        return None
    volume = near(used / density, 0)
    dry = near(hole["soil"] * 100.0 / (hole["w"] + 100.0), 0)
    if volume <= 0:
        return None
    out = {"used": used, "volume": volume, "dry": dry, "wet_density": near(hole["soil"] / volume, 3), "dry_density": near(dry / volume, 3)}
    if most > 0:
        out["degree"] = near(out["dry_density"] / most * 100.0, 1)
    if grain > 0:
        solid = out["dry_density"] / grain * 100.0
        liquid = out["dry_density"] * hole["w"]
        out["air"] = near(100.0 - solid - liquid, 1)
        out["wetness"] = near(liquid / (100.0 - solid) * 100.0, 1) if solid < 100.0 else None
    return out


def judge(degrees, low, means):
    """締固め度の判定。戻り値: (1つずつの合否, 平均, 平均の下限か None, 全体の合否)"""
    each = [d >= low - 1e-9 for d in degrees]
    middle = near(sum(degrees) / len(degrees), 1)
    count = len(degrees)
    need = means.get(10 if count >= 10 else count)
    return each, middle, need, all(each) and (need is None or middle >= need - 1e-9)


def surface(water, soak):
    """含水率と吸水率から、表面水率（表面が乾いた状態の質量に対する %）"""
    return (water - soak) / (1.0 + soak / 100.0)


def site_mix(mix, coarse_in_fine, fine_in_coarse, fine_water, coarse_water):
    """示方配合を現場配合に直す。mix = {"W", "C", "S", "G"}（1 m3 の kg。骨材は表面が乾いた状態）

    coarse_in_fine = 細骨材に混じる 5 mm より大きい粒の %、fine_in_coarse = 粗骨材に混じる 5 mm より小さい粒の %
    """
    a, b, total = coarse_in_fine, fine_in_coarse, mix["S"] + mix["G"]
    fine = (100.0 * mix["S"] - b * total) / (100.0 - (a + b))
    coarse = (100.0 * mix["G"] - a * total) / (100.0 - (a + b))
    return {"S0": fine, "G0": coarse, "S": fine * (1 + fine_water / 100.0), "G": coarse * (1 + coarse_water / 100.0), "C": mix["C"],
            "W": mix["W"] - fine * fine_water / 100.0 - coarse * coarse_water / 100.0}

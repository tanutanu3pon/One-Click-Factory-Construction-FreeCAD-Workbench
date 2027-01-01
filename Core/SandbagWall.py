# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SandbagWall.py
"""大型土のうを、線に沿って何段も積む（FreeCAD には依存しない）

長さは m。袋どうしがくっつくように1つずつ置くので、カーブでは自然に少しずつずれる。
"""
import math

import numpy as np

from Core.Language import tr as _t

FINE = 0.05             # 線を細かく分ける長さ
MAX_BAGS = 6000

# 袋: (日本語, 英語, 入れられる質量の上限 t, 置ける期間, 1袋の土 m³, 置いたときの高さ m, 色)
BAGS = (
    ("普通の大型土のう（1t用）", "Standard bulk bag (1 t)", 1.0, ("2か月くらいまで", "up to about 2 months"), 0.6, 0.65, (0.20, 0.45, 0.80)),
    ("耐候性大型土のう（1年・短期仮設）", "Weather-resistant bag (1 year)", 2.0, ("1年まで", "up to 1 year"), 1.0, 1.0, (0.16, 0.17, 0.19)),
    ("耐候性大型土のう（3年・長期仮設）", "Weather-resistant bag (3 years)", 2.0, ("3年まで", "up to 3 years"), 1.0, 1.0, (0.10, 0.11, 0.12)),
)
# 土: (日本語, 英語, 地山の乾燥密度 t/m³, 含水比 %, 変化率 L, 袋に詰めたときの乾燥密度 t/m³)
SOILS = (
    ("砂質土（普通土）", "Sandy soil", 1.60, 13.0, 1.20, 1.50),
    ("砂", "Sand", 1.60, 10.0, 1.20, 1.50),
    ("礫質土", "Gravelly soil", 1.80, 8.0, 1.20, 1.65),
    ("粘性土", "Clayey soil", 1.20, 40.0, 1.30, 1.10),
)


class BagError(ValueError):
    pass


# ---------------------------------------------------------------- 線
class Line:
    """平面の折れ線。z は線に沿って変わってもよい"""
    def __init__(self, points, closed):
        pts = [tuple(p) for p in points]
        if closed and math.dist(pts[0][:2], pts[-1][:2]) < 1e-6:
            pts.pop()
        self.closed = closed
        self.corners = pts
        ring = pts + pts[:1] if closed else pts
        self.a = np.array([p[:2] for p in ring[:-1]], float)
        self.d = np.diff(np.array([p[:2] for p in ring], float), axis=0)
        self.z = np.array([p[2] for p in ring], float)
        self.size = np.hypot(self.d[:, 0], self.d[:, 1])
        self.length = float(self.size.sum())

    def near(self, points):
        """各点から線までの距離と、一番近い所の高さ"""
        points = np.asarray(points, float)
        far, high = np.empty(len(points)), np.empty(len(points))
        for i in range(0, len(points), 400):
            r = points[i:i + 400, None, :] - self.a[None]
            t = np.clip((r * self.d[None]).sum(2) / (self.size ** 2)[None], 0, 1)
            gap = np.hypot(*np.moveaxis(r - t[..., None] * self.d[None], 2, 0))
            k = gap.argmin(1)
            n = np.arange(len(k))
            far[i:i + 400] = gap[n, k]
            high[i:i + 400] = self.z[k] + (self.z[k + 1] - self.z[k]) * t[n, k]
        return far, high

    def offset(self, distance):
        """左へ distance ずらした線の点（細かい並び）。角の外側は丸く回り、内側は近すぎる所を除く"""
        way = self.d / self.size[:, None]
        left = np.stack([-way[:, 1], way[:, 0]], 1)
        out = []
        count = len(self.a)
        for i in range(count):
            n = max(1, int(math.ceil(self.size[i] / FINE)))
            for k in range(n + 1):
                out.append(self.a[i] + self.d[i] * k / n + left[i] * distance)
            j = i + 1
            if j == count:
                if not self.closed:
                    break
                j = 0
            turn = math.atan2(way[i, 0] * way[j, 1] - way[i, 1] * way[j, 0], way[i] @ way[j])
            if turn * distance < 0:                     # 角の外側
                steps = max(1, int(abs(turn * distance) / FINE))
                base = math.atan2(left[i, 1], left[i, 0])
                corner = self.a[j]
                for k in range(1, steps):
                    a = base + turn * k / steps
                    out.append(corner + np.array([math.cos(a), math.sin(a)]) * distance)
        out = np.array(out)
        if abs(distance) > 1e-9:
            out = out[self.near(out)[0] >= abs(distance) - 1e-3]
        if len(out) < 2:
            return out
        keep = np.concatenate([[True], np.hypot(*np.diff(out, axis=0).T) > 1e-6])
        return out[keep]


def _cumulate(points):
    return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(points, axis=0).T))])


def _step(points, closed, pitch, start, end, touch):
    """points の上に、となりとの距離が pitch、ほかの袋とは touch 以上になるように中心を置く"""
    along = _cumulate(points)
    first = np.array([np.interp(start, along, points[:, k]) for k in (0, 1)])
    out, i = [first], int(np.searchsorted(along, start))
    most = along[-1] - end
    while True:
        last = out[-1]
        gap = np.hypot(points[i:, 0] - last[0], points[i:, 1] - last[1])
        ahead = np.flatnonzero(gap >= pitch)
        if not len(ahead):
            break
        k = i + int(ahead[0])
        p, q = (points[k - 1] if k > 0 else last), points[k]
        # p から q の間で、last からちょうど pitch はなれる所
        d, r = q - p, p - last
        a, b, c = d @ d, 2 * (r @ d), r @ r - pitch * pitch
        root = b * b - 4 * a * c
        t = min(max((-b + math.sqrt(root)) / (2 * a), 0.0), 1.0) if root >= 0 and a > 0 else 1.0
        spot = p + d * t
        s = along[max(k - 1, 0)] + (along[k] - along[max(k - 1, 0)]) * t
        others = np.array(out[:-1])
        while len(others) and np.hypot(others[1:, 0] - spot[0], others[1:, 1] - spot[1]).min(initial=1e9) < touch - 1e-6:
            s += FINE                                       # 折り返しの内側で、前に置いた袋に当たる所はとばす
            if s > most:
                break
            spot = np.array([np.interp(s, along, points[:, n]) for n in (0, 1)])
        if s > most + 1e-6:
            break
        if closed and math.dist(spot, out[0]) < touch - 1e-6 and len(out) > 1:
            break
        out.append(spot)
        i = int(np.searchsorted(along, s))
        if len(out) > MAX_BAGS:
            raise BagError(_t(f"袋が {MAX_BAGS:,} 枚を超えます。線を分けてください。", f"More than {MAX_BAGS:,} bags. Split the line."))
    return np.array(out)


def place_row(points, closed, size, shift):
    """1列分の袋の中心。shift = 千鳥のために、始まりを半袋ずらすか。あまりは、袋と袋のすき間に均等に分ける
    戻り値: (中心 (N, 2), 袋と袋のすき間)"""
    if len(points) < 2:
        return np.zeros((0, 2)), 0.0
    if closed:
        points = np.vstack([points, points[:1]])
        start, end = (size / 2 if shift else 0.0), 0.0
        if shift:                                           # 始まりの位置を回してから、同じように置く
            along = _cumulate(points)
            k = int(np.searchsorted(along, start))
            points = np.vstack([points[k:-1], points[:k + 1]])
            start = 0.0
    else:
        start = end = size / 2 + (size / 2 if shift else 0.0)
    if _cumulate(points)[-1] < start + end - 1e-6:
        return np.zeros((0, 2)), 0.0
    best = _step(points, closed, size, start, end, size)
    low, high = size, size * 1.5
    if len(best) > 1:
        for _ in range(22):                                 # 枚数を変えずに、広げられるだけ広げる
            middle = (low + high) / 2
            found = _step(points, closed, middle, start, end, size)
            good = len(found) == len(best)
            if good and closed:
                good = math.dist(found[-1], found[0]) >= middle - 1e-6
            if good:
                low, best = middle, found
            else:
                high = middle
    return best, low - size


# ---------------------------------------------------------------- 積む
class Wall:
    """1本の線の大型土のう。v = 設定"""
    def __init__(self, points, closed, v):
        self.v = v
        self.line = line = Line(points, closed)
        if line.length < v["size"]:
            raise BagError(_t(f"線（{line.length:.2f} m）が、袋1つより短くなっています。「図面の単位」を確かめてください。",
                              f"The line ({line.length:.2f} m) is shorter than one bag. Check \"Drawing unit\"."))
        area = sum(p[0] * q[1] - p[1] * q[0] for p, q in zip(line.corners, line.corners[1:] + line.corners[:1])) / 2
        inside = 1 if area > 0 else -1
        self.back = {"left": 1, "right": -1}.get(v["back"], inside if closed else 1)        # うしろ（積み下がる側）が左なら 1
        size, high = v["size"], v["high"]
        self.move = v["slope"] * high                       # 1段ごとに下げる長さ
        first = size / 2 if v["base"] == "face" else 0.0
        self.tiers = []
        total = 0
        for k in range(v["tiers"]):
            rows = []
            for row, deep in enumerate(self._depths(k)):
                distance = self.back * (first + deep)
                points = line.offset(distance)
                spots, gap = place_row(points, closed, size, v["stagger"] and k % 2 == 1)
                if not len(spots):
                    continue
                far = _cumulate(points)[-1] + (math.dist(points[-1], points[0]) if closed else 0.0)
                rows.append({"spots": spots, "gap": gap, "row": row, "length": far, "z": line.near(spots)[1] + k * high})
                total += len(spots)
                if total > MAX_BAGS:
                    raise BagError(_t(f"袋が {MAX_BAGS:,} 枚を超えます。線を分けるか、段数を減らしてください。", f"More than {MAX_BAGS:,} bags. Split the line or use fewer tiers."))
            if not rows:
                raise BagError(_t(f"{k + 1}段目が入りません。カーブの内側がせまいか、線が短すぎます。", f"Tier {k + 1} does not fit. The inside of the curve is too tight or the line is too short."))
            self.tiers.append(rows)
        self.bags = total
        self.height = v["tiers"] * high
        self.shifts = [self._shift(k, rows[0]) if rows[0]["row"] == 0 else [] for k, rows in enumerate(self.tiers)]

    def _depths(self, k):
        """k 段目（0から）の各列の、一番下の段の前列からうしろへの長さ"""
        v, size = self.v, self.v["size"]
        front, up, top = self.move * k, v["tiers"] - 1 - k, v["rows"]
        if v["shape"] == "parallel":                        # どの段も同じ列数で、うしろへずらす
            return [front + size * j for j in range(top)]
        wide = size * top + self.move * up * (2 if v["shape"] == "both" else 1)     # この段に要る奥行き
        rows = max(top, int(math.floor(wide / size + 0.5)))
        if v["shape"] == "back":                            # うしろの面をまっすぐ立てる。前の面の勾配は変えない
            return [front + size * j for j in range(rows)]
        middle = self.move * (v["tiers"] - 1) + size * (top - 1) / 2                # 両側に勾配: まん中から左右へ
        return [middle + size * (j - (rows - 1) / 2) for j in range(rows)]

    def _shift(self, tier, row):
        """前の2袋を結んだ線から、次の袋をどれだけずらすか"""
        spots, out = row["spots"], []
        n = len(spots)
        order = range(n) if self.line.closed and n > 3 else range(2, n)
        along = 0.0
        for i in order:
            a, b, c = spots[i - 2], spots[i - 1], spots[i]
            size = math.dist(a, b)
            way = (b - a) / size
            left = np.array([-way[1], way[0]])
            move = float((c - b) @ left)
            along = self.v["size"] / 2 + sum(math.dist(p, q) for p, q in zip(spots[:i], spots[1:i + 1]))
            out.append({"tier": tier, "bag": i, "move": move, "back": move * self.back, "way": way, "from": a, "last": b, "spot": c,
                        "z": float(row["z"][i]), "along": along})
        return out

    def check(self):
        """(強い注意, 知らせること)"""
        v, bad, good = self.v, [], []
        bag = BAGS[v["bag"]]
        mass = v["volume"] * v["wet"]
        if mass > bag[2] + 1e-9:
            bad.append(_t(f"1袋が {mass:.2f} t になり、この袋の上限 {bag[2]:g} t を超えます。土を {bag[2] / v['wet']:.2f} m³ 以下にするか、耐候性の袋にしてください。",
                          f"One bag weighs {mass:.2f} t, over its {bag[2]:g} t limit. Fill {bag[2] / v['wet']:.2f} m³ or less, or use weather-resistant bags.")
                       if v["bag"] == 0 else
                       _t(f"1袋が {mass:.2f} t になり、この袋の上限 {bag[2]:g} t を超えます。土を {bag[2] / v['wet']:.2f} m³ 以下にしてください。",
                          f"One bag weighs {mass:.2f} t, over its {bag[2]:g} t limit. Fill {bag[2] / v['wet']:.2f} m³ or less."))
        full = math.pi / 4 * v["size"] ** 2 * v["high"]
        if not 0.7 <= v["volume"] / full <= 1.2:
            good.append(_t(f"袋の大きさから見た体積は {full:.2f} m³ です。1袋の土の量か、置いたときの高さを見直してください。",
                           f"The bag size gives {full:.2f} m³. Check the fill volume or the placed height."))
        if v["tiers"] > 1 and v["slope"] < 0.5 - 1e-9:
            bad.append(_t("勾配が 1:0.5 より急です。大型土のうは、1:0.5 より緩くするのが基本です。", "Steeper than 1:0.5. Large sandbags are normally stacked at 1:0.5 or flatter."))
        if self.height > 8.0 + 1e-9:
            bad.append(_t(f"高さが {self.height:.1f} m です。耐候性大型土のうの適用は 8 m 程度まで（仮締切は 3 m まで）です。",
                          f"The height is {self.height:.1f} m. The usual limit is about 8 m (3 m for cofferdams)."))
        if v["bag"] == 0:
            good.append(_t("普通の大型土のうは、外に置けるのが2か月くらいです。それより長く置くときは、耐候性を使ってください。",
                           "Standard bags last about 2 months outdoors. Use weather-resistant bags for longer periods."))
        if v["tiers"] > 1 and v["rows"] == 1 and v["shape"] == "parallel" and self.move > v["size"] / 2 + 1e-9:
            good.append(_t("上の段の半分以上が、下の段からはみ出します。うしろに盛土や地山があることが前提です。",
                           "More than half of each upper bag overhangs the tier below. Fill or natural ground is needed behind it."))
        return bad, good


def quantities(walls, v):
    """数量: [(項目, 値, 単位), ...]"""
    bags = sum(w.bags for w in walls)
    spare = math.ceil(bags * v["spare"] / 100 - 1e-9)
    inside = bags * v["volume"]
    ground = inside * v["packed"] / v["dry"] * (1 + v["loss"] / 100)        # 土の粒の量は、どの状態でも同じ
    loose = ground * v["swell"]
    mass = ground * v["dry"] * (1 + v["water"] / 100)
    return [
        (_t("袋（積む枚数）", "Bags placed"), bags, _t("枚", "pcs")),
        (_t("袋（予備を入れた枚数）", "Bags including spares"), bags + spare, _t("枚", "pcs")),
        (_t("袋に詰める土量", "Soil in the bags"), round(inside, 1), "m³"),
        (_t("必要な土量（地山の土量）", "Soil needed (in the ground)"), round(ground, 1), "m³"),
        (_t("必要な土量（ほぐした土量・運ぶ土量）", "Soil needed (loose, for hauling)"), round(loose, 1), "m³"),
        (_t("1袋の質量", "Mass of one bag"), round(v["volume"] * v["wet"], 2), "t"),
        (_t("運ぶ土の質量", "Mass of soil to haul"), round(mass, 1), "t"),
        (_t(f"ダンプの台数（{v['truck']:g} t 積み）", f"Truckloads ({v['truck']:g} t each)"), math.ceil(mass / v["truck"] - 1e-9), _t("台", "loads")),
    ]

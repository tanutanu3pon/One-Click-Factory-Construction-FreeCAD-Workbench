# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeGutter.py
"""側溝。上ぶた式U形・落ちふた式U形・VS側溝（自由勾配側溝）・現場打ち。ふた（コンクリート・グレーチング）と基礎も作る

断面は x が左右、z が高さ。部材の底を z = 0 として作り、最後に、ふたの上の面を z = 0 へ移す。水は y = 0 の側へ流れる
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.RoadKit as Road
from Core.MakeKit import t, vec

UPPER, DROP1, DROP3, VS, CAST = range(5)
OPEN, SLAB, GRATE, MIXED = range(4)
#   上ぶた式（JIS A 5372）: 呼び名: 上の内幅, 下の内幅, 深さ, 上の壁, 下の壁, 底, 底の外幅, 角, ふたの厚さ
UPPERS = {"150": (150, 140, 150, 30, 35, 35, 160, 30, 35), "180": (180, 170, 180, 35, 40, 40, 190, 50, 40), "240": (240, 220, 240, 45, 50, 50, 240, 50, 45), "300A": (300, 260, 240, 50, 60, 60, 300, 50, 60), "300B": (300, 260, 300, 50, 60, 60, 300, 50, 60), "300C": (300, 260, 360, 50, 60, 60, 300, 50, 60),
          "360A": (360, 310, 300, 50, 65, 65, 360, 50, 65), "360B": (360, 310, 360, 50, 65, 65, 360, 50, 65), "450": (450, 400, 450, 55, 70, 70, 430, 70, 70), "600": (600, 540, 600, 70, 80, 80, 600, 70, 75)}
#   落ちふた式（JIS A 5372）: 上の内幅, 下の内幅, 深さ, ふたの横の壁, ふたを受ける幅, 下の壁, 底, 底の角, ふたの厚さ, 上の厚い所の高さ, 角
DROPS1 = {"250": (250, 230, 250, 40, 55, 55, 55, 20, 90, 120, 50), "300A": (300, 280, 300, 40, 55, 60, 60, 20, 95, 120, 50), "300B": (300, 270, 400, 40, 55, 65, 65, 20, 95, 120, 50), "300C": (300, 260, 500, 40, 55, 70, 70, 20, 95, 120, 50),
          "400A": (400, 370, 400, 40, 55, 65, 65, 20, 110, 135, 50), "400B": (400, 360, 500, 40, 55, 70, 70, 20, 110, 135, 50), "500A": (500, 460, 500, 45, 60, 70, 70, 20, 125, 150, 50), "500B": (500, 450, 600, 45, 60, 75, 75, 20, 125, 150, 50)}
DROPS3 = {"250": (250, 230, 250, 45, 55, 65, 65, 30, 90, 120, 50), "300A": (300, 280, 300, 50, 55, 70, 70, 40, 95, 140, 50), "300B": (300, 270, 400, 50, 55, 70, 70, 40, 95, 140, 50), "300C": (300, 260, 500, 50, 55, 80, 80, 40, 95, 140, 50),
          "400A": (400, 370, 400, 55, 55, 70, 70, 40, 110, 155, 50), "400B": (400, 360, 500, 55, 55, 80, 80, 40, 110, 155, 50), "500A": (500, 460, 500, 60, 60, 80, 80, 40, 125, 155, 50), "500B": (500, 450, 600, 60, 60, 90, 90, 40, 125, 175, 50)}
#   VS側溝: 内幅: 外幅, ふたの幅, ふたの厚さ, [(深さがこれ以下, 壁の厚さ), ...]。壁の厚さはメーカーで少し違う
VSS = {"300": (500, 400, 95, ((500, 55), (700, 65), (900, 75), (1e9, 85))), "400": (610, 500, 110, ((600, 60), (800, 70), (1000, 80), (1e9, 90))), "500": (720, 600, 125, ((500, 60), (800, 70), (1100, 80), (1e9, 90))), "600": (830, 700, 140, ((600, 65), (900, 75), (1200, 85), (1e9, 95))),
       "700": (970, 820, 150, ((1e9, 80),)), "800": (1080, 920, 160, ((1e9, 85),)), "900": (1190, 1030, 170, ((1e9, 90),)), "1000": (1300, 1130, 180, ((1e9, 95),))}
TABLES = {UPPER: UPPERS, DROP1: DROPS1, DROP3: DROPS3, VS: VSS}
LENGTHS = {UPPER: 600.0, DROP1: 2000.0, DROP3: 2000.0, VS: 1995.0, CAST: 10000.0}


def names(kind):
    if kind == CAST:
        return [t("寸法を入力する", "Enter the sizes")]
    return list(TABLES[kind])


def corner(a, c, b, r, n=5):
    """角 c を、半径 r の丸みで置きかえた点の並び（a の側から b の側へ）"""
    u, w = [(a[i] - c[i]) / math.dist(a, c) for i in (0, 1)], [(b[i] - c[i]) / math.dist(b, c) for i in (0, 1)]
    half = math.acos(max(-1, min(1, u[0] * w[0] + u[1] * w[1]))) / 2
    back, far = r / math.tan(half), r / math.sin(half)
    m = (u[0] + w[0], u[1] + w[1])
    k = math.hypot(*m)
    o = (c[0] + m[0] / k * far, c[1] + m[1] / k * far)
    p, q = (c[0] + u[0] * back, c[1] + u[1] * back), (c[0] + w[0] * back, c[1] + w[1] * back)
    a0, a1 = math.atan2(p[1] - o[1], p[0] - o[0]), math.atan2(q[1] - o[1], q[0] - o[0])
    turn = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    return [(o[0] + r * math.cos(a0 + turn * i / n), o[1] + r * math.sin(a0 + turn * i / n)) for i in range(n + 1)]


def mirror(right):
    """右半分の点（下から上へ）から、全体の輪郭を作る"""
    return right + [(-x, z) for x, z in right[::-1]]


def plan(v):
    """断面と割り付け"""
    p = dict(v)
    k = v["kind"]
    if k == UPPER:
        a, b, c, d, e, f, g, r, tk = UPPERS[v["size"]]
        H, s = c + f, (b + 2 * e - g) / 2
        inner = [(a / 2, H)] + corner((a / 2, H), (b / 2, f), (-b / 2, f), r)
        outer = [(g / 2, 0), (b / 2 + e, s), (a / 2 + d, H)]
        p.update(a=a, b=b, c=c, H=H, foot=g, seat=H, lid_w=a + 2 * d, lid_t=tk, lid_l=600.0 - 2, ring=outer + inner + [(-x, z) for x, z in (inner[::-1] + outer[::-1])], top=a)
    elif k in (DROP1, DROP3):
        a, b, c, d, q, e, f, h, tk, thick, r = TABLES[k][v["size"]]
        H, w, W = f + c + tk, b / 2 + e, a / 2 + q + 5 + d
        outer = [(w - h, 0), (w, h), (w, H - thick - h), (W, H - thick), (W, H)]
        inner = [(W - d, H), (W - d, H - tk), (a / 2, H - tk)] + corner((a / 2, H - tk), (b / 2, f), (-b / 2, f), r)
        p.update(a=a, b=b, c=c, H=H, foot=2 * (w - h), seat=H - tk, lid_w=a + 2 * q, lid_t=tk, lid_l=495.0, ring=outer + inner + [(-x, z) for x, z in (inner[::-1] + outer[::-1])], top=a + 2 * q + 10)
    elif k == VS:
        B, lw, tk, walls = VSS[v["size"]]
        a = float(v["size"])
        e = next(x for top, x in walls if v["deep"] <= top)
        c, H = v["deep"], v["deep"] + tk + 50
        low = H - tk - 45
        outer = [(a / 2 + e, 0), (a / 2 + e, low - (B / 2 - a / 2 - e)), (B / 2, low), (B / 2, H)]
        p.update(a=a, b=a, c=c, H=H, foot=a + 2 * e, seat=H - tk, lid_w=lw, lid_t=tk, lid_l=495.0, wall=e, outer=outer, top=lw + 10)
        p["ring"] = outer + [(-x, z) for x, z in outer[::-1]] + [(-a / 2, 0), (-a / 2, H - tk), (a / 2, H - tk), (a / 2, 0)]
    else:
        a, c, w, f = v["inner"], v["deep"], v["wall"], v["floor"]
        tk = v["cover_t"] if v["cover"] else 0.0
        q = min(50.0, w - 60) if v["cover"] else 0.0
        H = f + c + tk
        inner = ([(a / 2 + q, H), (a / 2 + q, H - tk)] if tk else []) + [(a / 2, H - tk), (a / 2, f)]
        p.update(a=a, b=a, c=c, H=H, foot=a + 2 * w, seat=H - tk, lid_w=a + 2 * q - 10, lid_t=tk, lid_l=495.0, ring=[(a / 2 + w, 0), (a / 2 + w, H)] + inner + [(-x, z) for x, z in inner[::-1]] + [(-a / 2 - w, H), (-a / 2 - w, 0)], top=a + 2 * q)
    L, joint = LENGTHS[k], 5.0 if k != CAST else 10.0
    if k == CAST:                                    # 現場打ちは、10 m ごとに目地
        n = max(1, int(math.ceil(v["long"] / 10010 - 1e-9)))
        L = (v["long"] - joint * (n - 1)) / n
    else:
        n = max(1, int(round(v["long"] / (L + joint))))
    p.update(n=n, L=L, pitch=L + joint, total=n * (L + joint) - joint)
    lids = []                                        # ふたの中心の位置
    if v["cover"]:
        for i in range(n):
            y0 = i * p["pitch"]
            if k == VS:
                lids += [y0 + L / 2 - 250, y0 + L / 2 + 250]
            else:
                m = 1 if k == UPPER else max(1, int(L // 500))
                lids += [y0 + L * (j + 0.5) / m for j in range(m)]
                p["lid_l"] = min(p["lid_l"], L / m - 2)
    every = v["every"]
    p["lids"] = [(y, v["cover"] == GRATE or v["cover"] == MIXED and (i + 1) % every == 0) for i, y in enumerate(lids)]
    p["rise"] = v["slope"] / 100 * p["total"] if k == VS else 0.0
    p["zero"] = p["H"] + (p["lid_t"] if k == UPPER and v["cover"] else 0.0)
    return p


def lid(p, grate):
    """ふた1枚。中心が原点、上の面が z = 0"""
    w, L, tk = p["lid_w"], p["lid_l"], p["lid_t"]
    if grate:
        high = min(tk - 2, 50.0)
        made = Road.grating(w - 6, L, high)
        sides = [Part.makeBox(3, L, tk - 1, vec(s * (w / 2 - 1.5) - 1.5, -L / 2, -tk + 1)) for s in (-1, 1)]
        if p["kind"] != UPPER and tk > 60:           # 厚いふたの受けに合わせる、足
            sides += [Part.makeBox(20, L, 4, vec((w / 2 - 23) if s > 0 else -(w / 2 - 3), -L / 2, -tk + 1)) for s in (-1, 1)]
        return Part.makeCompound(list(made.Solids) + sides)
    hole = min(120.0, 0.4 * w)
    body = Part.makeBox(w, L, tk, vec(-w / 2, -L / 2, -tk))
    return Kit.carve(body, [Part.makeBox(hole, 20, tk + 2, vec(-hole / 2, s * (L / 2 - 10) - 10, -tk - 1)) for s in (-1, 1)])


def lid_volume(p):
    return p["lid_w"] * p["lid_l"] * p["lid_t"] - 2 * min(120.0, 0.4 * p["lid_w"]) * 20 * p["lid_t"]


def body_volume(p):
    """部材1本の体積（mm³）"""
    x = Road.area(p["ring"]) * p["L"]
    return x - p["top"] * p["lid_t"] * (p["L"] - 990) if p["kind"] == VS else x


def amounts(p):
    """数量"""
    flat = sum(1 for _y, g in p["lids"] if not g)
    q = {"flat": flat, "grate": len(p["lids"]) - flat, "body": body_volume(p) * p["n"] / 1e9, "lid": lid_volume(p) * flat / 1e9 if flat else 0.0}
    q["heavy"], q["lid_heavy"] = body_volume(p) / 1e9 * 2450, lid_volume(p) / 1e9 * 2450 if p["lid_t"] else 0.0
    long_ = p["total"]
    q["invert"] = p["a"] * (50 * long_ + p["rise"] * long_ / 2) / 1e9 if p["kind"] == VS else 0.0
    q["mortar"] = p["foot"] * p["bed"] * long_ / 1e9
    q["base"] = (p["foot"] + 100) * p["base"] * long_ / 1e9
    q["stone"] = (p["foot"] + 200) * long_ / 1e6
    return q


def flow(p):
    """水深8割のときの流量（マニングの式）: (m³/s, m/s, 水深 mm)"""
    c = p["c"] - (p["rise"] if p["kind"] == VS else 0.0)
    h = 0.8 * c / 1000
    a, b = p["a"] / 1000, p["b"] / 1000
    top = b + (a - b) * 0.8
    wet = (top + b) / 2 * h
    edge = b + 2 * math.hypot(h, (top - b) / 2)
    n = 0.015 if p["kind"] in (VS, CAST) else 0.013
    speed = (wet / edge) ** (2 / 3) * math.sqrt(p["slope"] / 100) / n
    return wet * speed, speed, h * 1000


def build(v, step=None):
    p = plan(v)
    k, L = p["kind"], p["L"]
    one = Road.sweep(p["ring"], L)
    if k == VS:
        one = Kit.carve(one, [Part.makeBox(p["top"], L - 990, p["lid_t"] + 10, vec(-p["top"] / 2, 495, p["seat"]))])
    rows = [("Gutter_Body", t("側溝", "Gutter"), Part.makeCompound([one.translated(vec(0, i * p["pitch"], 0)) for i in range(p["n"])]), Road.GREY)]
    for grate, name, label, color in ((False, "Gutter_Lid", t("コンクリートのふた", "Concrete covers"), Road.LIGHT), (True, "Gutter_Grate", t("グレーチング", "Gratings"), Road.STEEL)):
        ys = [y for y, g in p["lids"] if g == grate]
        if ys:
            cover = lid(p, grate)
            rows.append((name, label, Part.makeCompound([cover.translated(vec(0, y, p["zero"])) for y in ys]), color))
    long_ = p["total"]
    if k == VS:                                      # 底のコンクリート。奥ほど厚くして、水の流れる勾配を作る
        ring = [vec(-p["a"] / 2, 0, 0), vec(-p["a"] / 2, long_, 0), vec(-p["a"] / 2, long_, 50 + p["rise"]), vec(-p["a"] / 2, 0, 50)]
        rows.append(("Gutter_Invert", t("底のコンクリート（インバート）", "Invert concrete"), Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(p["a"], 0, 0)), Road.DARK))
    low = 0.0
    for name, label, thick, wide, color in (("Gutter_Mortar", t("敷モルタル", "Bedding mortar"), p["bed"], p["foot"], Road.MORTAR), ("Gutter_Base", t("基礎コンクリート", "Concrete base"), p["base"], p["foot"] + 100, Road.DARK), ("Gutter_Stone", t("基礎砕石", "Crushed stone"), p["stone"], p["foot"] + 200, Road.STONE)):
        if thick > 0:
            rows.append((name, label, Part.makeBox(wide, long_, thick, vec(-wide / 2, 0, low - thick)), color))
            low -= thick
    for row in rows:
        row[2].translate(vec(0, 0, -p["zero"]))
    return rows


class GutterDialog(Kit.KitDialog):
    PICTURE = (440, 360)

    def __init__(self, parent=None):
        super(GutterDialog, self).__init__(t("側溝を作る", "Roadside Gutters"), parent)
        self.page(t("側溝", "Gutter"))
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("上ぶた式U形側溝（1種・2種）", "U-gutter, cover on top (class 1, 2)"), t("落ちふた式U形側溝（1種・歩道）", "U-gutter, recessed cover (class 1, sidewalk)"), t("落ちふた式U形側溝（3種・車道）", "U-gutter, recessed cover (class 3, road)"), t("VS側溝（自由勾配側溝）", "Variable-slope gutter (open bottom)"), t("現場打ちの側溝", "Cast-in-place gutter")], DROP3)
        self.combo_size = self.combo(t("大きさ（内幅）:", "Size (inner width):"), names(DROP3), 2)
        self.spin_deep = self.spin(t("深さ（VS側溝・現場打ち）:", "Depth (variable-slope, cast):"), 500, 150, 2000, 100, decimals=0)
        self.spin_inner = self.spin(t("内幅（現場打ち）:", "Inner width (cast):"), 500, 150, 2000, 50, decimals=0)
        self.spin_wall = self.spin(t("壁の厚さ（現場打ち）:", "Wall thickness (cast):"), 150, 100, 400, 10, decimals=0)
        self.spin_floor = self.spin(t("底の厚さ（現場打ち）:", "Floor thickness (cast):"), 150, 100, 400, 10, decimals=0)
        self.spin_long = self.spin(t("長さ:", "Length:"), 10, 0.6, 200, 1, " m", 2)
        self.spin_slope = self.spin(t("流れる勾配:", "Flow slope:"), 0.5, 0.05, 20, 0.1, " %", 2)
        self.page(t("ふた", "Covers"))
        self.combo_cover = self.combo(t("ふた:", "Covers:"), [t("なし", "None"), t("コンクリート", "Concrete"), t("グレーチング", "Grating"), t("コンクリートと、ときどきグレーチング", "Concrete with a grating at intervals")], MIXED)
        self.spin_every = self.whole(t("グレーチングを入れる間隔（枚ごと）:", "One grating in every:"), 10, 2, 100)
        self.spin_cover = self.spin(t("ふたの厚さ（現場打ち）:", "Cover thickness (cast):"), 100, 30, 200, 5, decimals=0)
        self.page(t("基礎と図面", "Base and drawing"))
        self.spin_bed = self.spin(t("敷モルタルの厚さ:", "Bedding mortar:"), 30, 0, 50, 5, decimals=0)
        self.spin_base = self.spin(t("基礎コンクリートの厚さ:", "Concrete base:"), 0, 0, 300, 10, decimals=0)
        self.spin_stone = self.spin(t("基礎砕石の厚さ:", "Crushed stone:"), 100, 0, 400, 10, decimals=0)
        Road.unit_combo(self)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        k = self.combo_kind.currentIndex()
        was, self._ready = self._ready, False
        self.combo_size.clear()
        self.combo_size.addItems(names(k))
        self.combo_size.setCurrentIndex({UPPER: 4, DROP1: 2, DROP3: 2}.get(k, 0))
        self.spin_bed.setValue(0 if k in (VS, CAST) else 30)
        self.spin_base.setValue(50 if k == VS else 0)
        self._ready = was
        self.refresh()

    def values(self):
        k = self.combo_kind.currentIndex()
        sizes = names(k)
        return {"kind": k, "size": sizes[max(0, min(self.combo_size.currentIndex(), len(sizes) - 1))], "deep": self.spin_deep.value(), "inner": self.spin_inner.value(), "wall": self.spin_wall.value(), "floor": self.spin_floor.value(), "long": self.spin_long.value() * 1000, "slope": self.spin_slope.value(),
                "cover": self.combo_cover.currentIndex(), "every": self.spin_every.value(), "cover_t": self.spin_cover.value(), "bed": self.spin_bed.value(), "base": self.spin_base.value(), "stone": self.spin_stone.value(), "scale": Road.unit_of(self)}

    def status(self):
        v = self.values()
        k = v["kind"]
        self.combo_size.setEnabled(k != CAST)
        self.spin_deep.setEnabled(k in (VS, CAST))
        for box in (self.spin_inner, self.spin_wall, self.spin_floor):
            box.setEnabled(k == CAST)
        self.spin_cover.setEnabled(k == CAST and v["cover"] != OPEN)
        self.spin_every.setEnabled(v["cover"] == MIXED)
        if k == VS and v["deep"] < 300:
            return [], [t("VS側溝の深さは、300 mm 以上にしてください。", "Use a depth of 300 mm or more for this type.")], False
        p, notes = plan(v), []
        if k == VS and p["rise"] > p["c"] - 150:
            return [], [t("この長さと勾配では、奥の底が上がりすぎます。深くするか、短くするか、勾配をゆるくしてください。", "The floor rises too much over this length. Make it deeper or shorter, or reduce the slope.")], False
        if p["n"] * (1 + len(p["lids"]) / max(p["n"], 1)) > 900:
            return [], [t("数が多すぎます。長さを短くしてください。", "Too many parts. Shorten the length.")], False
        q = amounts(p)
        rate, speed, deep = flow(p)
        unit = t(f"1本 {p['L'] / 1000:g} m・約 {q['heavy']:.0f} kg", f"{p['L'] / 1000:g} m and about {q['heavy']:.0f} kg each") if k != CAST else t(f"コンクリート {q['body']:.3f} m³", f"concrete {q['body']:.3f} m³")
        lines = ["<b>" + t(f"長さ {p['total'] / 1000:.2f} m、側溝 {p['n']} 本（{unit}）", f"Length {p['total'] / 1000:.2f} m, {p['n']} units ({unit})") + "</b>"]
        if p["lids"]:
            lines.append(t(f"ふた: コンクリート {q['flat']} 枚（1枚 約 {q['lid_heavy']:.0f} kg）、グレーチング {q['grate']} 枚", f"Covers: {q['flat']} concrete (about {q['lid_heavy']:.0f} kg each), {q['grate']} gratings"))
        parts = [t(f"砕石 {q['stone']:.2f} m²", f"crushed stone {q['stone']:.2f} m²")] if v["stone"] else []
        parts += [t(f"モルタル {q['mortar']:.3f} m³", f"mortar {q['mortar']:.3f} m³")] if v["bed"] else []
        parts += [t(f"基礎コンクリート {q['base']:.3f} m³", f"base concrete {q['base']:.3f} m³")] if v["base"] else []
        parts += [t(f"底のコンクリート {q['invert']:.3f} m³", f"invert concrete {q['invert']:.3f} m³")] if k == VS else []
        if parts:
            lines.append(t("、", ", ").join(parts))
        lines.append(t(f"流せる水（水深8割、勾配 {v['slope']:g} %）: 約 {rate:.3f} m³/秒、流速 {speed:.2f} m/秒", f"Capacity (80 % full, {v['slope']:g} % slope): about {rate:.3f} m³/s at {speed:.2f} m/s"))
        if speed < 0.6:
            notes.append(t("流れが遅いので、泥がたまりやすくなります。", "The flow is slow, so silt may settle."))
        elif speed > 3:
            notes.append(t("流れが速いので、底や壁がすり減りやすくなります。", "The flow is fast and may wear the floor and walls."))
        if k == VS:
            lines.append(t(f"底のコンクリートは、下流で 50 mm、上流で {50 + p['rise']:.0f} mm です。", f"The invert is 50 mm thick downstream and {50 + p['rise']:.0f} mm upstream."))
            notes.append(t("VS側溝の壁の厚さや細かい形は、メーカーで違います。", "Wall thickness and details of this type differ between makers."))
        else:
            lines.append(t("側溝は水平に作ります。勾配は、水の量の計算だけに使います。", "The gutter is drawn level. The slope is used only for the flow calculation."))
        if v["cover"] == OPEN:
            notes.append(t("ふたがないと、人や車が落ちるおそれがあります。", "Without covers, people or wheels may fall in."))
        notes.append(Road.table_note())
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        deep, half = p["bed"] + p["base"] + p["stone"], max(max(x for x, _z in p["ring"]), p["foot"] / 2 + 100) + 60
        place, k = Kit.fit([(-half, -deep), (half, p["zero"] + 20)], width, height, 14)

        def _tone(c):
            return tuple(int(255 * q) for q in c)
        Kit.polygon(painter, place, Kit.box(-half, -deep, half, p["zero"]), (226, 216, 200), None)
        low = 0.0
        for thick, wide, color in ((p["bed"], p["foot"], Road.MORTAR), (p["base"], p["foot"] + 100, Road.DARK), (p["stone"], p["foot"] + 200, Road.STONE)):
            if thick > 0:
                Kit.polygon(painter, place, Kit.box(-wide / 2, low - thick, wide / 2, low), _tone(color))
                low -= thick
        floor = p["H"] - p["c"] - (p["lid_t"] if p["kind"] != UPPER else 0.0)
        Kit.polygon(painter, place, [(-p["a"] / 2, p["seat"]), (-p["b"] / 2, floor), (p["b"] / 2, floor), (p["a"] / 2, p["seat"])], (250, 250, 250), None)
        side = p["top"] / 2
        Kit.polygon(painter, place, Kit.box(-side, p["seat"], side, p["zero"]), (250, 250, 250), None)
        wet = floor + 0.8 * p["c"]
        Kit.polygon(painter, place, [(-p["b"] / 2, floor), (p["b"] / 2, floor), (p["b"] / 2 + (p["a"] - p["b"]) * 0.4, wet), (-p["b"] / 2 - (p["a"] - p["b"]) * 0.4, wet)], (196, 224, 244), None)
        if p["kind"] == VS:
            for s in (1, -1):
                Kit.polygon(painter, place, [(s * x, z) for x, z in p["outer"] + [(p["top"] / 2, p["H"]), (p["top"] / 2, p["seat"]), (p["a"] / 2, p["seat"]), (p["a"] / 2, 0)]], _tone(Road.GREY))
            Kit.polygon(painter, place, Kit.box(-p["a"] / 2, 0, p["a"] / 2, 50), _tone(Road.DARK))
        else:
            Kit.polygon(painter, place, p["ring"], _tone(Road.GREY))
        if p["lids"]:
            z = p["zero"]
            if p["cover"] == GRATE:
                n = max(3, int(p["lid_w"] / 30))
                for i in range(n):
                    x = -p["lid_w"] / 2 + p["lid_w"] * i / n
                    Kit.polygon(painter, place, Kit.box(x + 4, z - min(p["lid_t"], 50), x + p["lid_w"] / n - 4, z), _tone(Road.STEEL))
            else:
                Kit.polygon(painter, place, Kit.box(-p["lid_w"] / 2, z - p["lid_t"], p["lid_w"] / 2, z), _tone(Road.LIGHT))
        Kit.words(painter, place, k, 0, floor + 0.55 * p["c"], p["b"] * 0.9, p["c"] * 0.16, f"{p['a']:g} × {p['c']:g}", (30, 90, 170))


class Tool_MakeGutter:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "gutter.png"), "MenuText": "側溝を作る",
                "ToolTip": "道路の側溝を、ふたと基礎まで作ります。上ぶた式・落ちふた式のU形側溝（JIS の寸法）、VS側溝（自由勾配側溝）、現場打ち。コンクリートのふたとグレーチングを選べ、数量と流せる水の量が出ます"}

    def Activated(self):
        Road.make(t("側溝を作る", "Roadside Gutters"), "Gutter", build, GutterDialog(FreeCADGui.getMainWindow()), lambda v: {"Gutter_m3": amounts(plan(v))["body"]})


FreeCADGui.addCommand("Construction_MakeGutter", Tool_MakeGutter())

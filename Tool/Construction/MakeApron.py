# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeApron.py
"""街渠のエプロン。境界ブロックの前に打つ、車道側のコンクリート（雨水を集めて流す所）。車道の面が z = 0"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.RoadKit as Road
from Core.MakeKit import t, vec

WITH, LOW, ONLY = range(3)
UNIT, GAP = 600.0, 10.0


def plan(v):
    """断面と、長さ方向の割り付けを決める。エプロンの先（車道の側）が x = W + b"""
    p = dict(v)
    row = p["row"] = Road.KERBS[v["block"]]
    s, W, T = v["slope"] / 100, v["wide"], v["thick"]
    if v["kind"] == ONLY:
        b = 0.0
        p["drop"] = W * s
        p["ring"] = [(0.0, -T), (W, -T), (W, 0.0), (0.0, -p["drop"])]
        p["long"] = v["long"]
        p["count"] = 0
    else:
        b, h = row[3], row[4]
        up = v["show"]                               # エプロンの低い所から、ブロックの上まで
        x = Road.slant(row, h - up)
        p["drop"] = (W + b - x) * s
        p["foot"] = -p["drop"] - (h - up)            # ブロックの底の高さ
        p["high"] = h if v["kind"] == WITH else h - up + v["low"]
        seat = p["foot"] - v["bed"]
        low = p["low_z"] = min(-T, seat - 100)
        p["ring"] = [(-50.0, low), (b + 50, low)] + ([(b + 50, -T)] if low < -T else []) + [(b + W, -T), (b + W, 0.0), (x, -p["drop"]), (b, p["foot"]), (b, seat), (-50.0, seat)]
        p["count"] = max(1, int(round((v["long"] + GAP) / (UNIT + GAP))))
        p["long"] = p["count"] * (UNIT + GAP) - GAP
        p["seat"] = seat
    p["b"] = b
    cuts = [v["joint"] * i for i in range(1, 400) if v["joint"] > 0 and v["joint"] * i < p["long"] - 500]
    p["cuts"] = cuts
    edges = [0.0] + [q for c in cuts for q in (c - 5, c + 5)] + [p["long"]]
    p["parts"] = list(zip(edges[::2], edges[1::2]))
    p["g"] = min(400.0, W - 90)                      # 集水口の幅
    spots = []
    if v["grate"] > 0 and p["g"] >= 150:
        for i in range(400):
            y = (i + 0.5) * v["grate"]
            if y > p["long"] - 350:
                break
            near = [c for c in cuts if abs(c - y) < 400]
            spots.append(near[0] + 700 if near and near[0] + 1050 < p["long"] else near[0] - 700 if near else max(y, 350))
    p["spots"] = spots
    return p


def amounts(p):
    """数量（m³・m²）"""
    ring = Road.area(p["ring"])
    clear = sum(b - a for a, b in p["parts"])
    hole = 0.0
    if p["spots"]:
        x0 = p["b"] + 45
        hole = len(p["spots"]) * 500.0 * cut_area(p, x0, x0 + p["g"])
    low = min(z for _x, z in p["ring"])
    q = {"concrete": (ring * clear - hole) / 1e9, "form": (p["thick"] + (p.get("seat", -p["drop"]) - low)) * clear / 1e6 + 2 * ring * len(p["parts"]) / 1e6}
    wide = max(x for x, _z in p["ring"]) - min(x for x, _z in p["ring"]) + 100
    q["stone"] = wide * p["long"] / 1e6
    return q


def cut_area(p, x0, x1, n=400):
    """断面の、x0 から x1 までの面積"""
    def _top(x):
        return (x - p["b"] - p["wide"]) * p["slope"] / 100

    def _low(x):
        return p["low_z"] if p["kind"] != ONLY and x < p["b"] + 50 else -p["thick"]
    d = (x1 - x0) / n
    return sum(_top(x0 + d * (i + 0.5)) - _low(x0 + d * (i + 0.5)) for i in range(n)) * d


def build(v, step=None):
    p = plan(v)
    b, W, g, s = p["b"], v["wide"], p["g"], v["slope"] / 100
    low = min(z for _x, z in p["ring"])
    bodies, x0 = [], b + 45
    for a, c in p["parts"]:
        one = Road.sweep(p["ring"], c - a, a)
        one = Kit.carve(one, [Part.makeBox(g, 500, 200 - low, vec(x0, y - 250, low - 50)) for y in p["spots"] if a < y < c])
        bodies.append(one)
    rows = [("Apron_Body", t("エプロン（コンクリート）", "Apron (concrete)"), Part.makeCompound(bodies), Road.LIGHT)]
    if p["cuts"]:
        rows.append(("Apron_Joint", t("伸縮目地", "Expansion joints"), Part.makeCompound([Road.sweep(p["ring"], 10, c - 5) for c in p["cuts"]]), Road.BLACK))
    if p["spots"]:
        lid = Road.grating(g - 8, 492, 44)
        lid.rotate(vec(0, 0, 0), vec(0, 1, 0), -math.degrees(math.atan(s)))
        x = x0 + g / 2
        rows.append(("Apron_Grate", t("集水口のグレーチング", "Inlet gratings"), Part.makeCompound([lid.translated(vec(x, y, (x - b - W) * s)) for y in p["spots"]]), Road.STEEL))
    if p["count"]:
        one = Road.kerb(p["row"], UNIT, p["high"])
        one.translate(vec(0, 0, p["foot"]))
        rows.append(("Apron_Kerb", t("境界ブロック", "Kerb blocks"), Part.makeCompound([Road.seat(one, UNIT / 2 + i * (UNIT + GAP)) for i in range(p["count"])]), Road.GREY))
        if v["bed"]:
            rows.append(("Apron_Mortar", t("敷モルタル", "Bedding mortar"), Road.sweep(Kit.box(0, p["seat"], b, p["foot"]), p["long"]), Road.MORTAR))
    if v["stone"]:
        left, right = min(x for x, _z in p["ring"]) - 50, b + W + 50
        if p["count"] and low < -v["thick"]:
            m = b + 50
            ring = [(left, low - v["stone"]), (m, low - v["stone"]), (m, -v["thick"] - v["stone"]), (right, -v["thick"] - v["stone"]), (right, -v["thick"]), (m, -v["thick"]), (m, low), (left, low)]
            if -v["thick"] - v["stone"] < low + 1:   # 段が小さいときは、上の砕石が下の段とつながる
                ring = [(left, low - v["stone"]), (m, low - v["stone"]), (right, low - v["stone"]), (right, -v["thick"]), (m, -v["thick"]), (m, low), (left, low)]
        else:
            ring = Kit.box(left, low - v["stone"], right, low)
        rows.append(("Apron_Stone", t("基礎砕石", "Crushed stone"), Road.sweep(ring, p["long"]), Road.STONE))
    return rows


class ApronDialog(Kit.KitDialog):
    PICTURE = (460, 340)

    def __init__(self, parent=None):
        super(ApronDialog, self).__init__(t("エプロン（街渠）を作る", "Gutter Apron"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("境界ブロックとエプロン（ふつうの街渠）", "Kerb and apron (standard)"), t("車の乗入れ部（低いブロック）", "Driveway (lowered kerb)"), t("エプロンだけ", "Apron only")])
        self.combo_block = self.combo(t("境界ブロック:", "Kerb block:"), [t(k[0], k[1]) for k in Road.KERBS[:6]], 1)
        self.spin_show = self.spin(t("エプロンから上に出る高さ:", "Kerb height above the apron:"), 150, 50, 260, 10, decimals=0)
        self.spin_low = self.spin(t("乗入れ部の、ブロックの高さ:", "Lowered kerb height:"), 50, 0, 150, 10, decimals=0)
        self.spin_long = self.spin(t("長さ:", "Length:"), 10, 1, 200, 1, " m", 2)
        self.spin_wide = self.spin(t("エプロンの幅:", "Apron width:"), 500, 200, 1500, 50, decimals=0)
        self.spin_thick = self.spin(t("車道側の厚さ:", "Thickness at the road side:"), 200, 100, 400, 10, decimals=0)
        self.spin_slope = self.spin(t("横の勾配:", "Cross slope:"), 6, 0, 12, 0.5, " %")
        self.spin_joint = self.spin(t("伸縮目地の間隔（0 = なし）:", "Expansion joint spacing (0 = none):"), 10, 0, 50, 1, " m")
        self.spin_grate = self.spin(t("集水口の間隔（0 = なし）:", "Inlet spacing (0 = none):"), 0, 0, 50, 5, " m")
        self.spin_bed = self.spin(t("敷モルタルの厚さ:", "Bedding mortar:"), 20, 0, 50, 5, decimals=0)
        self.spin_stone = self.spin(t("基礎砕石の厚さ:", "Crushed stone:"), 100, 0, 400, 10, decimals=0)
        Road.unit_combo(self)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "block": self.combo_block.currentIndex(), "show": self.spin_show.value(), "low": self.spin_low.value(), "long": self.spin_long.value() * 1000, "wide": self.spin_wide.value(), "thick": self.spin_thick.value(),
                "slope": self.spin_slope.value(), "joint": self.spin_joint.value() * 1000, "grate": self.spin_grate.value() * 1000, "bed": self.spin_bed.value(), "stone": self.spin_stone.value(), "scale": Road.unit_of(self)}

    def status(self):
        v = self.values()
        for box in (self.combo_block, self.spin_show, self.spin_bed):
            box.setEnabled(v["kind"] != ONLY)
        self.spin_low.setEnabled(v["kind"] == LOW)
        h = Road.KERBS[v["block"]][4]
        if v["kind"] != ONLY and v["show"] > h - 40:
            return [], [t("ブロックの高さに対して、出しすぎです。", "Too much of the block is exposed.")], False
        if v["kind"] == LOW and v["low"] >= v["show"]:
            return [], [t("乗入れ部の高さは、ほかの所より低くしてください。", "Make the driveway lower than the rest.")], False
        if v["joint"] and v["joint"] < 2000 or v["grate"] and v["grate"] < 2000:
            return [], [t("目地と集水口の間隔は、2 m 以上にしてください。", "Use a spacing of 2 m or more for joints and inlets.")], False
        if v["thick"] - v["wide"] * v["slope"] / 100 < 60:
            return [], [t("低い所のコンクリートが薄すぎます。厚くするか、勾配をゆるくしてください。", "The concrete is too thin at the low side. Make it thicker or reduce the slope.")], False
        p, notes = plan(v), []
        q = amounts(p)
        each = q["concrete"] / p["long"] * 1e4
        lines = ["<b>" + t(f"長さ {p['long'] / 1000:.2f} m、コンクリート {q['concrete']:.3f} m³（10 m あたり {each:.3f} m³）", f"Length {p['long'] / 1000:.2f} m, concrete {q['concrete']:.3f} m³ ({each:.3f} m³ per 10 m)") + "</b>",
                 t(f"型枠 約 {q['form']:.2f} m²、基礎砕石 {q['stone']:.2f} m²", f"Formwork about {q['form']:.2f} m², crushed stone {q['stone']:.2f} m²") + (t(f"、境界ブロック {p['count']} 個", f", {p['count']} kerb blocks") if p["count"] else ""),
                 t(f"車道より {p['drop']:.0f} mm 低い所を、雨水が流れます。", f"Rain runs along a line {p['drop']:.0f} mm below the road.")]
        if p["spots"]:
            lines.append(t(f"集水口 {len(p['spots'])} か所。下の桝は「集水桝を作る」で作れます。", f"{len(p['spots'])} inlets. Make the basins below with the Catch Basin tool."))
        elif v["grate"]:
            notes.append(t("集水口を付けるには、幅か長さが足りません。", "Too narrow or too short for an inlet."))
        if not v["joint"] or v["joint"] > 10000:
            notes.append(t("伸縮目地は、10 m 以内ごとに入れるのがふつうです。", "Expansion joints are usually placed every 10 m or less."))
        notes.append(Road.table_note())
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        b, W, ring = p["b"], p["wide"], p["ring"]
        low = min(z for _x, z in ring)
        top = p["foot"] + p["row"][4] if p["count"] else 60

        def _tone(c):
            return tuple(int(255 * q) for q in c)
        place, k = Kit.fit([(-150, low - p["stone"]), (b + W + 250, top + 40)], width, height, 12)
        deep = -p["thick"] if p["count"] and low < -p["thick"] else low
        if p["stone"]:
            Kit.polygon(painter, place, Kit.box(min(x for x, _z in ring) - 50, low - p["stone"], b + 50 if deep != low else b + W + 50, low), _tone(Road.STONE))
            if deep != low:
                Kit.polygon(painter, place, Kit.box(b + 50, deep - p["stone"], b + W + 50, deep), _tone(Road.STONE))
        Kit.polygon(painter, place, Kit.box(b + W, -100, b + W + 250, 0), _tone(Road.ASPHALT))
        Kit.polygon(painter, place, ring, _tone(Road.LIGHT))
        if p["count"]:
            Kit.polygon(painter, place, Kit.box(0, p["seat"], b, p["foot"]), _tone(Road.MORTAR))
            Kit.polygon(painter, place, [(x, z + p["foot"]) for x, z in Road.kerb_points(p["row"], p["high"])], _tone(Road.GREY))
        Kit.words(painter, place, k, b + W * 0.55, 35, W * 0.8, 28, f"{W:g} mm / {p['slope']:g} %", (30, 90, 170))
        Kit.words(painter, place, k, b + W + 125, 35, 220, 28, t("車道", "Road"))


class Tool_MakeApron:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "gutter_apron.png"), "MenuText": "エプロン（街渠）を作る",
                "ToolTip": "境界ブロックの前に打つ、雨水を集めるコンクリートのエプロン（街渠）を作ります。幅・厚さ・横の勾配、伸縮目地、集水口のグレーチング、基礎砕石を決められ、コンクリートの量が出ます"}

    def Activated(self):
        Road.make(t("エプロン（街渠）を作る", "Gutter Apron"), "Apron", build, ApronDialog(FreeCADGui.getMainWindow()), lambda v: {"ConcreteApron_m3": amounts(plan(v))["concrete"]})


FreeCADGui.addCommand("Construction_MakeApron", Tool_MakeApron())

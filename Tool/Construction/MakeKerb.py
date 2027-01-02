# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeKerb.py
"""歩車道境界ブロック・地先境界ブロック。車の乗入れ部（切下げ）と曲線、基礎も作る。車道の面が z = 0"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.RoadKit as Road
from Core.MakeKit import t, vec

PIECES = (600, 1000, 2000)


def plan(v):
    """ブロックの並びを決める"""
    p = dict(v)
    row = p["row"] = Road.KERBS[v["kind"]]
    b, h = row[3], row[4]
    p["under"] = h - v["show"]                       # 車道の面から、ブロックの底まで
    p["low"] = p["under"] + v["low"]
    unit = v["piece"] + v["joint"]
    if v["R"] > 0:                                   # 内側でぶつからないように、内側の間隔を目地の幅にする
        turn = 2 * math.atan(unit / 2 / (v["R"] - b))
        p["pitch"] = v["R"] * turn
        p["open"] = 2 * (v["R"] * math.sin(turn / 2) - v["piece"] / 2 * math.cos(turn / 2))
    else:
        p["pitch"], p["open"] = unit, v["joint"]
    n = max(1, int(round(v["long"] / p["pitch"])))
    if v["way"]:
        k = int(math.ceil(v["way_wide"] / p["pitch"] - 1e-9))
        side = max(1, int(math.ceil((n - k - 2) / 2)))
        p["order"] = ["full"] * side + ["down"] + ["low"] * k + ["up"] + ["full"] * side
    else:
        p["order"] = ["full"] * n
    p["total"] = len(p["order"]) * p["pitch"] - (0 if v["R"] > 0 else v["joint"])
    return p


def amounts(p):
    """数量: 個数と、コンクリート・モルタル・砕石（m³・m²）"""
    row = p["row"]
    full, low = (Road.area(Road.kerb_points(row, h, 24)) for h in (row[4], p["low"]))
    ends = [Road.kerb_points(row, h) for h in (row[4], p["low"])]
    mid = Road.area([((x0 + x1) / 2, (z0 + z1) / 2) for (x0, z0), (x1, z1) in zip(*ends)])
    slope = (Road.area(ends[0]) + 4 * mid + Road.area(ends[1])) / 6                     # すりつけは、高さが変わる立体
    one = {"full": full, "low": low, "up": slope, "down": slope}
    q = {k: p["order"].count(k) for k in one}
    q["volume"] = sum(one[k] for k in p["order"]) * p["piece"] / 1e9
    q["heavy"] = full * p["piece"] / 1e9 * Road.WEIGHT * 1000
    long_ = p["total"] * ((p["R"] - row[3] / 2) / p["R"] if p["R"] > 0 else 1.0)
    q["mortar"], q["base"], q["form"] = row[3] * p["bed"] * long_ / 1e9, (row[3] + 100) * p["base"] * long_ / 1e9, 2 * p["base"] * long_ / 1e6
    q["stone"] = (row[3] + 200) * long_ / 1e6
    return q


def build(v, step=None):
    p = plan(v)
    row, R = p["row"], v["R"]
    b, h, L, z = row[3], row[4], v["piece"], -p["under"]
    shapes = {"full": Road.kerb(row, L, h)}
    if v["way"]:
        shapes.update(low=Road.kerb(row, L, p["low"]), down=Road.kerb(row, L, h, p["low"]), up=Road.kerb(row, L, p["low"], h))
    sets = {}
    for i, k in enumerate(p["order"]):
        one = Road.seat(shapes[k], (i + 0.5) * p["pitch"] - (0 if R > 0 else v["joint"] / 2), R, b)
        sets.setdefault("slope" if k in ("up", "down") else k, []).append(one)
    names = {"full": ("Kerb_Block", t("境界ブロック", "Kerb blocks"), Road.GREY), "slope": ("Kerb_Slope", t("すりつけブロック", "Transition blocks"), Road.LIGHT), "low": ("Kerb_Low", t("乗入れ部のブロック（切下げ）", "Lowered blocks"), Road.LIGHT)}
    rows = [(names[k][0], names[k][1], Part.makeCompound(sets[k]), names[k][2]) for k in ("full", "slope", "low") if k in sets]
    for shape in rows:
        shape[2].translate(vec(0, 0, z))
    long_ = p["total"]

    def _slab(name, label, x0, x1, z0, z1, color):
        rows.append((name, label, Road.sweep([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], long_, 0, R, b), color))
    if v["foot"]:
        m, c, g = p["bed"], p["base"], p["stone"]
        if m:
            _slab("Kerb_Mortar", t("敷モルタル", "Bedding mortar"), 0, b, z - m, z, Road.MORTAR)
        if c:
            _slab("Kerb_Base", t("基礎コンクリート", "Concrete base"), -50, b + 50, z - m - c, z - m, Road.DARK)
        if g:
            _slab("Kerb_Stone", t("基礎砕石", "Crushed stone"), -100, b + 100, z - m - c - g, z - m - c, Road.STONE)
    if v["pave"]:
        deep = min(100.0, p["under"] * 0.8)
        if deep > 10:
            rows.append(("Kerb_Road", t("車道の舗装", "Road pavement"), Road.sweep([(Road.slant(row, p["under"] - deep), -deep), (b + 1500, -deep), (b + 1500, 0), (Road.slant(row, p["under"]), 0)], long_, 0, R, b), Road.ASPHALT))
        if not v["way"]:
            top = min(50.0, v["show"]) if row[6] else v["show"]
            x0, x1 = ((b - Road.slant(row, p["under"] + q) for q in (top, max(top - 60, -p["under"] * 0.8))) if row[6] else (0.0, 0.0))
            low = max(top - 60, -p["under"] * 0.8)
            rows.append(("Kerb_Walk", t("歩道の舗装", "Sidewalk pavement"), Road.sweep([(-1200, low), (x1, low), (x0, top), (-1200, top)], long_, 0, R, b), (0.66, 0.55, 0.48)))
    return rows


class KerbDialog(Kit.KitDialog):
    PICTURE = (440, 340)

    def __init__(self, parent=None):
        super(KerbDialog, self).__init__(t("歩車道境界ブロックを作る", "Road Kerbs"), parent)
        self.page(t("ブロック", "Blocks"))
        self.combo_kind = self.combo(t("種類（上の幅/下の幅×高さ）:", "Type (top/bottom width x height):"), [t(k[0], k[1]) for k in Road.KERBS], 1)
        self.combo_piece = self.combo(t("1個の長さ:", "Block length:"), [f"{q} mm" for q in PIECES])
        self.spin_long = self.spin(t("全体の長さ:", "Total length:"), 6, 0.6, 300, 1, " m", 2)
        self.spin_show = self.spin(t("車道から上に出る高さ:", "Height above the road:"), 150, 0, 260, 10, decimals=0)
        self.spin_joint = self.spin(t("目地の幅:", "Joint width:"), 10, 1, 30, 1, decimals=0)
        self.spin_R = self.spin(t("曲線の半径（0 = まっすぐ）:", "Curve radius (0 = straight):"), 0, 0, 1000, 1, " m")
        self.page(t("車の乗入れ部", "Driveway"))
        self.chk_way = self.check(t("乗入れ部を作る（ブロックを低くする）", "Add a driveway (lowered kerb)"))
        self.spin_way = self.spin(t("低くする幅:", "Lowered width:"), 3.6, 0.6, 30, 0.6, " m", 2)
        self.spin_low = self.spin(t("低い所の、車道からの高さ:", "Lowered height above the road:"), 50, 0, 150, 10, decimals=0)
        self.page(t("基礎と図面", "Base and drawing"))
        self.chk_foot = self.check(t("基礎も作る", "Also make the base"), True)
        self.spin_bed = self.spin(t("敷モルタルの厚さ:", "Bedding mortar:"), 20, 0, 50, 5, decimals=0)
        self.spin_base = self.spin(t("基礎コンクリートの厚さ:", "Concrete base:"), 100, 0, 400, 10, decimals=0)
        self.spin_stone = self.spin(t("基礎砕石の厚さ:", "Crushed stone:"), 100, 0, 400, 10, decimals=0)
        self.chk_pave = self.check(t("舗装も作る（見本）", "Also make pavement (for display)"))
        Road.unit_combo(self)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        self.spin_show.setValue((100, 150, 200, 100, 150, 200, 0, 0, 0)[self.combo_kind.currentIndex()])
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "piece": PIECES[self.combo_piece.currentIndex()], "long": self.spin_long.value() * 1000, "show": self.spin_show.value(), "joint": self.spin_joint.value(), "R": self.spin_R.value() * 1000,
                "way": self.chk_way.isChecked(), "way_wide": self.spin_way.value() * 1000, "low": self.spin_low.value(), "foot": self.chk_foot.isChecked(), "bed": self.spin_bed.value(), "base": self.spin_base.value(), "stone": self.spin_stone.value(),
                "pave": self.chk_pave.isChecked(), "scale": Road.unit_of(self)}

    def status(self):
        v = self.values()
        for box in (self.spin_way, self.spin_low):
            box.setEnabled(v["way"])
        for box in (self.spin_bed, self.spin_base, self.spin_stone):
            box.setEnabled(v["foot"])
        row, notes = Road.KERBS[v["kind"]], []
        if v["show"] > row[4] - 30:
            return [], [t("ブロックの高さに対して、出しすぎです。底を車道の面より 30 mm 以上、下にしてください。", "Too much of the block is exposed. Keep the bottom at least 30 mm below the road.")], False
        if v["way"] and v["low"] >= v["show"]:
            return [], [t("乗入れ部の高さは、ほかの所より低くしてください。", "Make the driveway lower than the rest.")], False
        if v["R"] and v["R"] < max(1000, v["piece"]):
            return [], [t("半径が小さすぎます。", "The radius is too small.")], False
        p = plan(v)
        if v["R"] and p["total"] > 2 * math.pi * v["R"] * 0.98:
            return [], [t("この半径では、1周をこえます。長さを短くしてください。", "This is more than a full circle. Shorten the length.")], False
        if len(p["order"]) > 400:
            return [], [t("ブロックが多すぎます。400 個までにしてください。", "Too many blocks. Use 400 or fewer.")], False
        q = amounts(p)
        lines = ["<b>" + t(f"全長 {p['total'] / 1000:.2f} m、ブロック {len(p['order'])} 個（1個 約 {q['heavy']:.0f} kg）", f"Length {p['total'] / 1000:.2f} m, {len(p['order'])} blocks (about {q['heavy']:.0f} kg each)") + "</b>"]
        if v["way"]:
            lines.append(t(f"ふつう {q['full']} 個、すりつけ {q['up'] + q['down']} 個、低いブロック {q['low']} 個", f"{q['full']} standard, {q['up'] + q['down']} transition, {q['low']} lowered"))
        if v["foot"]:
            lines.append(t(f"基礎コンクリート {q['base']:.3f} m³、型枠 {q['form']:.2f} m²、モルタル {q['mortar']:.3f} m³、砕石 {q['stone']:.2f} m²", f"Base concrete {q['base']:.3f} m³, formwork {q['form']:.2f} m², mortar {q['mortar']:.3f} m³, crushed stone {q['stone']:.2f} m²"))
        if p["open"] > 25:
            notes.append(t(f"この曲がりでは、外側の目地が約 {p['open']:.0f} mm 開きます。短いブロックか、曲線用のブロックを使ってください。", f"On this curve the outer joints open to about {p['open']:.0f} mm. Use shorter or curved blocks."))
        if v["way"]:
            notes.append(t("乗入れ部の幅と段差は、市や県の基準で決まっています。工事には道路管理者の承認が必要です。", "Driveway width and height are set by local rules. Work needs the road authority's approval."))
        notes.append(Road.table_note())
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        p = plan(v)
        row = p["row"]
        b, h, z = row[3], row[4], -p["under"]
        foot = (p["bed"] + p["base"] + p["stone"]) if v["foot"] else 0
        wide, deep = 2.6 * b + 300, h + foot
        x0, x1 = b / 2 - wide / 2, b / 2 + wide / 2
        gap = 0.45 * h
        place, k = Kit.fit([(x0, z - foot), (x1, z + h + gap + 0.5 * h)], width, height, 12)

        def _tone(c):
            return tuple(int(255 * q) for q in c)
        Kit.polygon(painter, place, Kit.box(Road.slant(row, p["under"]), -min(100, p["under"]), x1, 0), _tone(Road.ASPHALT), None)
        top = min(50.0, v["show"]) if row[6] else v["show"]
        Kit.polygon(painter, place, Kit.box(x0, top - 60, 0, top), (170, 142, 124), None)
        if v["foot"]:
            low = z
            for name, grow, color in (("bed", 0, Road.MORTAR), ("base", 50, Road.DARK), ("stone", 100, Road.STONE)):
                if p[name]:
                    Kit.polygon(painter, place, Kit.box(-grow, low - p[name], b + grow, low), _tone(color))
                    low -= p[name]
        Kit.polygon(painter, place, [(x, q + z) for x, q in Road.kerb_points(row, h)], _tone(Road.GREY))
        Kit.words(painter, place, k, (x0 - 0) / 2, z + h + gap * 0.25, wide * 0.3, h * 0.16, t("歩道", "Sidewalk"))
        Kit.words(painter, place, k, (b + x1) / 2, z + h + gap * 0.25, wide * 0.3, h * 0.16, t("車道", "Road"))
        s, n = wide / len(p["order"]), z + h + gap    # 上の帯: 車道から見た並び
        m = min(1.0, 0.4 * h / h)
        for i, kind in enumerate(p["order"]):
            a, c = (p["low"] if kind in e else h for e in (("up", "low"), ("down", "low")))
            Kit.polygon(painter, place, [(x0 + i * s, n), (x0 + (i + 1) * s * 0.999, n), (x0 + (i + 1) * s * 0.999, n + c * m), (x0 + i * s, n + a * m)], _tone(Road.GREY if kind == "full" else Road.YELLOW))
        Kit.polyline(painter, place, [(x0, n + p["under"] * m), (x1, n + p["under"] * m)], (200, 40, 40), 2)


class Tool_MakeKerb:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "road_kerb.png"), "MenuText": "歩車道境界ブロックを作る",
                "ToolTip": "歩道と車道の間の境界ブロック（片面・両面の A・B・C 種）と、地先境界ブロックを並べます。車の乗入れ部（切下げとすりつけ）、曲線、基礎もでき、個数と数量が出ます"}

    def Activated(self):
        Road.make(t("歩車道境界ブロックを作る", "Road Kerbs"), "Kerb", build, KerbDialog(FreeCADGui.getMainWindow()), lambda v: {"Blocks_m3": amounts(plan(v))["volume"]})


FreeCADGui.addCommand("Construction_MakeKerb", Tool_MakeKerb())

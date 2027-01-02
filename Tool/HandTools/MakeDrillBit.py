# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeDrillBit.py
"""ドリルビット。先が z = 0、軸が上。断面を、ねじりながら積み上げて作る"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
import Core.Twist as Twist
from Core.MakeKit import t, vec

STEEL, WOOD, STONE = range(3)
ROUND, HEXA, SDS = range(3)
DIAMETERS = (1.0, 1.5, 2.0, 2.5, 3.0, 3.2, 3.5, 4.0, 4.2, 4.5, 5.0, 5.5, 6.0, 6.5, 6.8, 7.0, 8.0, 8.5, 9.0, 10.0, 10.2, 10.5, 11.0, 12.0, 12.5, 13.0, 14.5, 16.0, 18.0, 20.0, 25.0)
TAPS = {2.5: "M3", 3.3: "M4", 4.2: "M5", 5.0: "M6", 6.8: "M8", 8.5: "M10", 10.2: "M12", 14.0: "M16"}               # ねじの下穴
COLORS = ((0.62, 0.64, 0.68), (0.88, 0.74, 0.34), (0.20, 0.21, 0.24), (0.38, 0.50, 0.66))


def kind_names():
    return [t("鉄工用（先 118度）", "For metal (118 degree point)"), t("木工用（まん中にとがった先）", "For wood (brad point)"), t("コンクリート用（超硬の刃付き）", "For masonry (carbide tip)")]


def usual(d):
    """径から (全長, みぞの長さ)。ストレートドリルの、よくある長さ"""
    small = {1.0: (34, 12), 1.5: (40, 18), 2.0: (49, 24), 2.5: (57, 30)}            # 細い物は、規格の表のまま
    if d in small:
        return small[d]
    return round(33 + 9.5 * d ** 0.93 + 12 * math.log(d + 0.4) + 6), round(12 + 9.0 * d ** 0.9)


def section(d, turn, steps=36):
    """2枚刃の断面。切れ刃の側は急に、うしろの側はゆるやかに、しんの太さまでへこむ"""
    R, web = d / 2, 0.11 * d + 0.12
    out = []
    for i in range(steps):
        a = 2 * math.pi * i / steps
        f = (a % math.pi) / math.pi                  # 0～1 で、刃1枚とみぞ1つ
        if f < 0.47:
            r = R
        elif f < 0.62:
            r = R - (R - web) * (0.5 - 0.5 * math.cos(math.pi * (f - 0.47) / 0.15))
        elif f < 0.70:
            r = web
        else:
            r = web + (R - web) * (0.5 - 0.5 * math.cos(math.pi * (f - 0.70) / 0.30)) ** 1.3
        out.append(vec(r * math.cos(a + turn), r * math.sin(a + turn), 0))
    return out


def point(p):
    """先の高さ"""
    half = math.radians({STEEL: 59, WOOD: 80, STONE: 65}[p["kind"]])
    return p["d"] / 2 / math.tan(half)


def bit(p):
    d, R, L, F = p["d"], p["d"] / 2, p["long"], p["flute"]
    lead = d * {STEEL: 6.0, WOOD: 6.0, STONE: 7.0}[p["kind"]]                        # 1回転で進む長さ
    tip, turns = point(p), F / lead
    n = max(8, int(math.ceil(turns * 14)))
    rings = []
    for i in range(n + 1):
        z = F * i / n
        ring = section(d, 2 * math.pi * z / lead)
        rings.append([vec(q.x, q.y, z) for q in ring])
    body = Twist.twisted(rings, Twist.area(rings[0]) * F)
    if p["kind"] == WOOD:                            # まん中のとがった先と、外のけがき刃
        spur = 0.30 * d
        body = body.common(Lathe.turned([("line", q) for q in ((0, 0.02), (0.55 * R, 0.16 * d), (0.80 * R, 0.16 * d), (R + 1, -0.02 * d), (R + 1, F + 1), (0, F + 1))]))
        body = Kit.join(body, [Lathe.turned([("line", q) for q in ((0, -spur), (0.16 * d, 0.05 * d), (0.11 * d, 0.45 * d), (0, 0.45 * d))])])
    else:
        body = body.common(Lathe.turned([("line", q) for q in ((0, 0), (R + 1, tip * (R + 1) / R), (R + 1, F + 1), (0, F + 1))]))
    s = p["shank"] / 2
    grow = abs(s - R) * 1.2 + 0.02                   # 太さのちがう軸へは、円すいでつなぐ
    top = F - 0.6 * d
    path = [(0, top), (0.55 * R, top), (R, F - 0.05 * d), (R, F + 1.2 * d), (s, F + 1.2 * d + grow)]
    if p["grip"] == HEXA:
        w = p["shank"]
        neck = Lathe.turned([("line", q) for q in path[:-1] + [(w / 2, F + 1.2 * d + grow), (w / 2, L - 24), (0, L - 24)]])
        rod = Kit.plate([(w / math.sqrt(3) * math.cos(math.pi * i / 3), w / math.sqrt(3) * math.sin(math.pi * i / 3)) for i in range(6)], 26, L - 26)
        groove = Lathe.turned([("line", (w * 0.405, L - 11.6)), ("line", (w, L - 11.6)), ("line", (w, L - 7.2)), ("line", (w * 0.405, L - 7.2))])
        shaft = [neck, Kit.carve(rod, [groove])]
    elif p["grip"] == SDS:
        rod = Lathe.turned([("line", q) for q in path[:-1] + [(5.0, F + 1.2 * d + grow), (5.0, L - 0.8), (4.2, L), (0, L)]])
        cuts = [Part.makeBox(4, 2.8, 24, vec(3.4, -1.4, L - 23)), Part.makeBox(4, 2.8, 24, vec(-7.4, -1.4, L - 23))]
        balls = []
        for a in (90, 270):                          # 抜け止めの玉が入る、長い丸溝
            x, y = 5.9 * math.cos(math.radians(a)), 5.9 * math.sin(math.radians(a))
            balls += [Part.makeCylinder(2.6, 14, vec(x, y, L - 29))]
        shaft = [Kit.carve(rod, cuts + balls)]
    else:
        shaft = [Lathe.turned([("line", q) for q in path + [(s, L - 0.5), (s - min(0.5, 0.3 * s), L), (0, L)]])]
    return Kit.join(body, shaft)


def carbide(p):
    """コンクリート用の、先の刃（超硬チップ）"""
    d, tip = p["d"], point(p)
    w, T, high = d * 1.06, 0.20 * d + 0.3, 0.75 * d
    ring = [vec(-w / 2, -T / 2, tip * 1.02), vec(0, -T / 2, -0.06 * d), vec(w / 2, -T / 2, tip * 1.02), vec(w / 2, -T / 2, high), vec(-w / 2, -T / 2, high)]
    return Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, T, 0))


def plan(v):
    p = dict(v)
    p["shank"] = {ROUND: v["d"] if v["d"] <= 13 else 13.0, HEXA: 6.35, SDS: 10.0}[v["grip"]]
    low = v["flute"] + 1.2 * v["d"] + abs(p["shank"] - v["d"]) + {ROUND: 15, HEXA: 30, SDS: 42}[v["grip"]]
    p["long"] = max(v["long"], low)
    return p


def build(v, step=None):
    out, x = [], 0.0
    last = 0.0
    for d in v["sizes"]:
        long_, flute = (v["long"], v["flute"]) if len(v["sizes"]) == 1 else usual(d)
        p = plan(dict(v, d=d, long=long_, flute=flute))
        wide = max(d, p["shank"]) / 2
        x += last + wide + 3 if out else 0
        last = wide
        shape = bit(p)
        name = t(f"ドリル φ{d:g}", f"Drill {d:g} mm")
        rows = [("DrillBit", name, shape, COLORS[v["color"]])]
        if v["kind"] == STONE:
            chip = carbide(p)
            rows = [("DrillBit", name, Kit.carve(shape, [chip]), COLORS[v["color"]]), ("DrillBit_Tip", t("超硬の刃", "Carbide tip"), chip, COLORS[1])]
        for a, b, s, c in rows:
            s.translate(vec(x, 0, 0))
            out.append((a, b, s, c))
        if step:
            step(90 * len(out) / (len(v["sizes"]) * len(rows)))
    return out


class DrillBitDialog(Kit.KitDialog):
    PICTURE = (460, 220)

    def __init__(self, parent=None):
        super(DrillBitDialog, self).__init__(t("ドリルビット作成", "Drill Bits"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), kind_names())
        self.combo_d = self.combo(t("径:", "Diameter:"), [f"{d:g} mm" + (f"（{TAPS[d]} " + t("の下穴", "tap drill") + "）" if d in TAPS else "") for d in DIAMETERS] + [t("自分で入れる", "Custom")], 12)
        self.spin_d = self.spin(t("径（自分で入れる）:", "Custom diameter:"), 6, 0.8, 40, 0.1, decimals=2)
        self.combo_grip = self.combo(t("軸の形:", "Shank:"), [t("丸軸（ドリルチャック用）", "Round (drill chuck)"), t("六角軸 6.35 mm（インパクト用）", "Hex 6.35 mm (impact driver)"), t("SDSプラス（ハンマードリル用）", "SDS-plus (hammer drill)")])
        self.spin_long = self.spin(t("全体の長さ:", "Overall length:"), 93, 15, 600, 5)
        self.spin_flute = self.spin(t("みぞの長さ:", "Flute length:"), 57, 5, 500, 5)
        self.chk_set = self.check(t("セットで作る（2・3・4・5・6・8・10 mm）", "Make a set (2, 3, 4, 5, 6, 8 and 10 mm)"))
        self.combo_color = self.combo(t("色:", "Color:"), [t("銀色", "Silver"), t("金色（チタンコート）", "Gold (titanium coated)"), t("黒", "Black"), t("コバルト", "Cobalt")])
        for box in (self.combo_d, self.combo_kind, self.combo_grip):
            box.currentIndexChanged.connect(self.pick)
        self.spin_d.valueChanged.connect(self.pick)
        self.pick()
        self.start()

    def size(self):
        i = self.combo_d.currentIndex()
        return DIAMETERS[i] if i < len(DIAMETERS) else self.spin_d.value()

    def pick(self, *_args):
        long_, flute = usual(self.size())
        was, self._ready = self._ready, False
        self.spin_flute.setValue(flute)
        self.spin_long.setValue(long_ + (20 if self.combo_grip.currentIndex() == HEXA else 50 if self.combo_grip.currentIndex() == SDS else 0))
        self._ready = was
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "d": self.size(), "sizes": [2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0] if self.chk_set.isChecked() else [self.size()], "grip": self.combo_grip.currentIndex(), "long": self.spin_long.value(), "flute": self.spin_flute.value(), "color": self.combo_color.currentIndex()}

    def status(self):
        v = self.values()
        many = len(v["sizes"]) > 1
        self.spin_d.setEnabled(self.combo_d.currentIndex() == len(DIAMETERS) and not many)
        for box in (self.combo_d, self.spin_long, self.spin_flute):
            box.setEnabled(not many)
        p = plan(v)
        good, notes = True, []
        if not many and v["flute"] < 2.5 * v["d"]:
            notes.append(t("みぞの長さを、径の2.5倍以上にしてください。", "Make the flute at least 2.5 times the diameter."))
            good = False
        if not many and v["flute"] > 20 * v["d"]:
            notes.append(t("みぞが長すぎます（径の20倍まで）。", "The flute is too long (20 times the diameter at most)."))
            good = False
        lines = ["<b>" + (t("7本のセット", "Set of 7") if many else t(f"径 {v['d']:g} mm、全長 {p['long']:.0f} mm、みぞ {v['flute']:.0f} mm", f"{v['d']:g} mm, {p['long']:.0f} mm long, {v['flute']:.0f} mm flute")) + "</b>"]
        if not many:
            speed = {STEEL: 25000, WOOD: 40000, STONE: 20000}[v["kind"]] / (math.pi * v["d"])
            lines.append(t(f"回す速さのめやす: 毎分 約 {min(speed, 6000):,.0f} 回転（{'軟らかい鉄' if v['kind'] == STEEL else '木' if v['kind'] == WOOD else 'コンクリート'}）", f"Suggested speed: about {min(speed, 6000):,.0f} rpm ({'mild steel' if v['kind'] == STEEL else 'wood' if v['kind'] == WOOD else 'concrete'})"))
        notes.append("<b>" + t("形を見せるための模型です。3Dプリントした物や、自分で作った物を、電動工具に付けて回さないでください。折れて飛びます。", "This is a model for display. Never spin a printed or home-made bit in a power tool. It can break and fly apart.") + "</b>")
        return lines, notes, good

    def paint(self, painter, width, height):
        """横から見た図（先が左）"""
        v = self.values()
        sizes = v["sizes"]
        tone = tuple(int(255 * c) for c in COLORS[v["color"]])
        dark = tuple(int(c * 0.6) for c in tone)
        rows, y = [], 0.0
        for d in sizes:
            long_, flute = (v["long"], v["flute"]) if len(sizes) == 1 else usual(d)
            p = plan(dict(v, d=d, long=long_, flute=flute))
            w = max(d, p["shank"])
            y -= w / 2
            rows.append((p, y))
            y -= w / 2 + 2.5
        place, _k = Kit.fit([(-2, 0), (max(p["long"] for p, _y in rows), min(y, -12))], width, height)
        for p, y in rows:
            d, R, F, L, s = p["d"], p["d"] / 2, p["flute"], p["long"], p["shank"] / 2
            tip = point(p)
            e = F + 1.2 * d
            grow = abs(s - R) * 1.2
            out = [(0, 0), (tip, R), (e, R), (e + grow, s), (L, s)]
            if p["kind"] == WOOD:
                out = [(-0.3 * d, 0), (0.05 * d, 0.16 * d), (0.16 * d, 0.5 * R), (-0.02 * d, R), (e, R), (e + grow, s), (L, s)]
            Kit.polygon(painter, place, [(x, y + q) for x, q in out] + [(x, y - q) for x, q in out[::-1]], tone)
            lead = 3.0 * d
            z = 0.3 * d
            while z + 0.5 * lead < F:                # みぞ
                band = [(z + lead * 0.5 * i / 8, R * math.cos(math.pi * i / 8)) for i in range(9)]
                Kit.polygon(painter, place, [(a, y + b) for a, b in band] + [(min(a + 0.9 * d, F + 0.3 * d), y + b) for a, b in band[::-1]], dark, None)
                z += lead
            if p["kind"] == STONE:
                Kit.polygon(painter, place, [(-0.06 * d, y), (tip, y + 0.53 * d), (0.75 * d, y + 0.53 * d), (0.75 * d, y - 0.53 * d), (tip, y - 0.53 * d)], (226, 190, 92))


class Tool_MakeDrillBit:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "drill_bit.png"), "MenuText": "ドリルビット作成",
                "ToolTip": "ドリルの刃（ドリルビット）を作ります。1～25 mm の31種類の径から選べ、鉄工用・木工用・コンクリート用、丸軸・六角軸・SDSプラスがあります。ねじの下穴の径も分かります"}

    def Activated(self):
        dlg = DrillBitDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("ドリルビット作成", "Drill Bits"), "DrillBit", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeDrillBit", Tool_MakeDrillBit())

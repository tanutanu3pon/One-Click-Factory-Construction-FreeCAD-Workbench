# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Pet/MakePetBowl.py
"""ペットの食器。早食いを防ぐ皿、ひげに当たらない浅い皿、傾いた皿と、高さを上げる台"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

PLAIN, SPIRAL, PILLAR, WIND, TILT = range(5)
ALONE, STAND = range(2)
TURN, WALL, FLOOR, LIP = 12.0, 3.0, 3.0, 7.0         # 傾き（度）・壁と底の厚み・台に掛かるふち
#        内側の半径 深さ  早食い防止の通り道  台の高さ
PETS = ((65, 40, 18, 90), (80, 50, 24, 160), (95, 60, 32, 250), (65, 28, 16, 80), (55, 40, 16, 60), (28, 14, 9, 30), (28, 18, 9, 40))
COLOR = ((0.55, 0.78, 0.92), (0.96, 0.78, 0.45))


def pet_names():
    return [t("小型犬", "Small dog"), t("中型犬", "Medium dog"), t("大型犬", "Large dog"), t("猫", "Cat"), t("うさぎ", "Rabbit"), t("ハムスター", "Hamster"), t("小鳥", "Small bird")]


def kind_names():
    return [t("ふつうの皿", "Plain"), t("早食い防止（うずまき）", "Slow feeder (spiral)"), t("早食い防止（柱）", "Slow feeder (pillars)"), t("早食い防止（風車）", "Slow feeder (pinwheel)"), t("傾いた皿（顔の短い子・首を曲げにくい子）", "Tilted (flat-faced or stiff-necked pets)")]


def plan(v):
    p = dict(v)
    p["r"] = v["wide"] / 2
    p["R"] = p["r"] + WALL
    p["c"] = min(v["deep"] * 0.5, p["r"] * 0.35)     # 底の丸み
    p["H"] = v["deep"] + FLOOR
    a = math.radians(TURN)
    p["mid"] = v["deep"] * math.cos(a) + p["r"] * math.sin(a) + FLOOR                 # 傾いた皿の、まん中の高さ
    p["edge"] = (p["R"] + LIP if v["set"] == STAND else p["R"] + 7)
    r, c = p["r"], p["c"]
    full = math.pi * (r * r * v["deep"] - (r * r * c - (r - c) ** 2 * c - 2 * (r - c) * math.pi * c * c / 4 - 2 * c ** 3 / 3))
    p["full"] = full / 1000
    p["ridges"] = ridges(p)
    p["room"] = p["full"] - sum(size * v["deep"] * 0.6 for _ring, size in p["ridges"]) / 1000
    p["cell"] = 2 * p["edge"] + 22                   # 台の、皿1つ分の幅
    return p


def ridges(p):
    """早食い防止の山: [(上から見た輪郭, 面積), ...]"""
    r, gap, out = p["r"] - p["c"] * 0.6, p["way"], []
    thick = max(3.0, gap * 0.28)
    if p["kind"] == SPIRAL:
        step, line, a = gap + thick, [], 0.0
        while True:
            d = gap * 0.45 + step * a / (2 * math.pi)
            if d > r - gap * 0.7:
                break
            line.append((d * math.cos(a), d * math.sin(a)))
            a += min(math.pi / 9, 4.0 / d + 0.1)
        if len(line) > 5:
            out.append((Kit.band(line, thick), thick * sum(math.dist(x, y) for x, y in zip(line, line[1:]))))
    elif p["kind"] == WIND:
        n = max(3, int(2 * math.pi * r * 0.45 / (gap + thick)))
        for i in range(n):
            turn = 2 * math.pi * i / n
            line = [(d * math.cos(turn + 1.1 * (d / r - 0.3)), d * math.sin(turn + 1.1 * (d / r - 0.3))) for d in (r * (0.34 + 0.50 * j / 8) for j in range(9))]
            out.append((Kit.band(line, thick), thick * sum(math.dist(x, y) for x, y in zip(line, line[1:]))))
    elif p["kind"] == PILLAR:
        d = thick * 1.3
        step = gap + 2 * d
        m = int(r / step) + 2
        for j in range(-m, m + 1):
            for i in range(-m, m + 1):
                x, y = (i + (0.5 if j % 2 else 0)) * step, j * step * math.sqrt(3) / 2
                if math.hypot(x, y) < r - d - gap * 0.4:
                    out.append(((x, y, d), math.pi * d * d))
    return out


def bowl(p):
    r, R, c, H = p["r"], p["R"], p["c"], p["H"]
    f = FLOOR
    if p["kind"] == TILT:
        a = math.radians(TURN)
        top = p["mid"] + (R + LIP + 2) * math.tan(a) + 2
        foot = R + 7
        body = Lathe.turned([("line", (0, 0)), ("line", (foot, 0)), ("line", (foot, 3)), ("line", (R + 2, top)), ("line", (0, top))])
        hole = Lathe.turned([("line", (0, -p["deep"])), ("line", (r - c, -p["deep"])), Lathe.bend((r - c, -p["deep"] + c), c, -90, 0), ("line", (r, 40)), ("line", (0, 40))])
        over = Part.makeBox(6 * R, 6 * R, 3 * R, vec(-3 * R, -3 * R, 0))
        for one in (hole, over):
            one.rotate(vec(0, 0, 0), vec(1, 0, 0), TURN)             # 手前（-y）が低い
            one.translate(vec(0, 0, p["mid"]))
        return Kit.carve(body, [over, hole])
    inner = [("line", (r, H - WALL / 2)), ("line", (r, f + c)), Lathe.bend((r - c, f + c), c, 0, -90), ("line", (0, f))]
    rim = Lathe.bend((r + WALL / 2, H - WALL / 2), WALL / 2, 0, 180)
    if p["set"] == STAND:
        b = min(c + 2, H - LIP - 7)
        b = max(b, 1.0)
        outer = [("line", (0, 0)), ("line", (R - b, 0)), Lathe.bend((R - b, b), b, -90, 0), ("line", (R, H - LIP - 5)), ("line", (R + LIP, H - 5)), ("line", (R + LIP, H - 1.5)), ("arc", (R + LIP - 0.44, H - 0.44), (R + LIP - 1.5, H)), ("line", (r, H))]
        made = Lathe.turned(outer + inner[1:])
    else:
        made = Lathe.turned([("line", (0, 0)), ("line", (R + 7, 0)), ("line", (R + 7, 2.5)), ("line", (R, H - WALL / 2)), rim] + inner[1:])
    high = p["deep"] * 0.6
    parts = []
    for ring, _size in p["ridges"]:
        if p["kind"] == PILLAR:
            x, y, d = ring
            parts.append(Lathe.turned([("line", (0, f - 0.5)), ("line", (d, f - 0.5)), ("line", (d, f + high - d * 0.8)), ("curve", [(d * 0.72, f + high - d * 0.25), (0, f + high)])]).translated(vec(x, y, 0)))
        else:
            parts.append(Kit.plate(ring, high + 0.5, f - 0.5))
    return Kit.join(made, parts)


def stand(p):
    """皿を落としてのせる台。下の開いた箱。手前に名前を彫る"""
    n, a, high, wall = p["count"], p["cell"], p["high"], 4.0
    w = n * a
    box = Kit.slab(-w / 2, -a / 2, w, a, high, 16)
    cuts = [Kit.slab(-w / 2 + wall, -a / 2 + wall, w - 2 * wall, a - 2 * wall, high - 5, 12).translated(vec(0, 0, -0.01))]
    cuts += [Part.makeCylinder(p["R"] + 0.6, 30, vec((i - (n - 1) / 2) * a, 0, high - 20)) for i in range(n)]
    open_ = high - 22
    if open_ > 12:                                   # 両わきに、風が通る窓
        cuts.append(Part.makeBox(w + 10, a - 50, open_, vec(-w / 2 - 5, -a / 2 + 25, -1)))
    name = p["name"].strip()
    if name:
        for s in Kit.text_solids(name, w - 50, min(high * 0.45, 34), 2.0):
            s.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
            s.translate(vec(0, -a / 2 + 1.0, high / 2 - 2))
            cuts.append(s)
    return Kit.carve(box, cuts)


def build(v, step=None):
    p = plan(v)
    out = []
    one = bowl(p)
    if v["set"] == ALONE:
        return [("PetBowl", t("ペットの食器", "Pet bowl"), one, COLOR[0])]
    if step:
        step(50)
    base = stand(p)
    out.append(("PetBowl_Stand", t("食器台", "Bowl stand"), base, COLOR[1]))
    for i in range(v["count"]):
        x = (i - (v["count"] - 1) / 2) * p["cell"]
        out.append((f"PetBowl_Bowl{i + 1}", t("ペットの食器", "Pet bowl"), one.translated(vec(x, 0, v["high"] - (p["H"] - LIP - 5) - 0.55)), COLOR[0]))
    return out


class PetBowlDialog(Kit.KitDialog):
    PICTURE = (400, 360)

    def __init__(self, parent=None):
        super(PetBowlDialog, self).__init__(t("ペット食器作成", "Pet Bowl"), parent)
        self.combo_pet = self.combo(t("ペット:", "Pet:"), pet_names())
        self.combo_kind = self.combo(t("皿の形:", "Bowl type:"), kind_names(), SPIRAL)
        self.spin_wide = self.spin(t("内側の直径:", "Inner diameter:"), 130, 30, 300, 5)
        self.spin_deep = self.spin(t("深さ:", "Depth:"), 40, 8, 120, 1)
        self.spin_way = self.spin(t("山と山の間（早食い防止）:", "Gap between ridges (slow feeder):"), 18, 6, 60, 1)
        self.combo_set = self.combo(t("作る物:", "Make:"), [t("皿だけ（床に置く）", "Bowl only (sits on the floor)"), t("皿と、高さを上げる台", "Bowl and raised stand")])
        self.spin_count = self.whole(t("皿の数（台にのせる）:", "Bowls on the stand:"), 2, 1, 2)
        self.spin_high = self.spin(t("台の高さ:", "Stand height:"), 90, 20, 400, 5)
        self.line_name = self.line(t("台に彫る名前（空でもよい）:", "Name on the stand (optional):"), "", "", 12)
        self.combo_pet.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        r, deep, way, high = PETS[self.combo_pet.currentIndex()]
        for box, x in ((self.spin_wide, 2 * r), (self.spin_deep, deep), (self.spin_way, way), (self.spin_high, max(high, deep + 20))):
            box.setValue(x)

    def values(self):
        kind = self.combo_kind.currentIndex()
        return {"pet": self.combo_pet.currentIndex(), "kind": kind, "wide": self.spin_wide.value(), "deep": self.spin_deep.value(), "way": self.spin_way.value(), "set": ALONE if kind == TILT else self.combo_set.currentIndex(),
                "count": self.spin_count.value(), "high": max(self.spin_high.value(), self.spin_deep.value() + 12), "name": self.line_name.text()}

    def status(self):
        v = self.values()
        p = plan(v)
        both = v["set"] == STAND
        self.combo_set.setEnabled(v["kind"] != TILT)
        self.spin_way.setEnabled(v["kind"] in (SPIRAL, PILLAR, WIND))
        for box in (self.spin_count, self.spin_high, self.line_name):
            box.setEnabled(both)
        high = p["mid"] + p["R"] * math.tan(math.radians(TURN)) if v["kind"] == TILT else p["H"]
        lines = ["<b>" + t(f"すりきり 約 {p['room']:.0f} mL", f"Holds about {p['room']:.0f} mL to the brim") + "</b>", t(f"皿の直径 {2 * p['edge']:.0f} mm、高さ {high:.0f} mm", f"Bowl {2 * p['edge']:.0f} mm across, {high:.0f} mm high")]
        if both:
            lines.append(t(f"台 {p['cell'] * v['count']:.0f} × {p['cell']:.0f} × {v['high']:.0f} mm", f"Stand {p['cell'] * v['count']:.0f} x {p['cell']:.0f} x {v['high']:.0f} mm"))
        notes = [t("印刷した皿は、積み重ねのすき間に菌が残りやすいです。食べ物がふれる面は、食品用のコーティングをするか、毎回洗って乾かし、傷んだら取り替えてください。", "Bacteria can stay between printed layers. Coat the inside with a food-safe finish, or wash and dry it every time and replace it when worn.")]
        if v["kind"] in (SPIRAL, PILLAR, WIND):
            notes.append(t("鼻先や舌がはさまらないか、始めはそばで見てください。山の間は、鼻先より広くするか、舌だけが届く幅にします。", "Watch the first meals to be sure the muzzle or tongue cannot get stuck in the gaps."))
            if not p["ridges"]:
                notes.append(t("この大きさでは山が入りません。山の間を小さくしてください。", "No ridges fit at this size. Reduce the gap."))
        if both:
            notes.append(t("台の高さが合うかは、体つきや持病で変わります。大型犬では、獣医師に相談すると安心です。", "The right height depends on the pet's build and health. For large dogs, ask your vet."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        r, R = p["r"], p["R"]
        blue, pale = (140, 199, 235), (214, 236, 248)
        tall = p["high"] + 8 if p["set"] == STAND else p["H"] + (R if p["kind"] == TILT else 0) * 0.45
        up = tall + 14 + p["edge"]
        place, _k = Kit.fit([(-p["edge"] - 8, 0), (p["edge"] + 8, up + p["edge"])], width, height, 12)
        Kit.polygon(painter, place, Kit.circle(0, up, p["edge"], 64), blue)
        Kit.polygon(painter, place, Kit.circle(0, up, r, 64), pale)
        for ring, _size in p["ridges"]:
            points = Kit.circle(ring[0], ring[1], ring[2], 20) if p["kind"] == PILLAR else ring
            Kit.polygon(painter, place, [(x, up + y) for x, y in points], blue)
        low = 0.0
        if p["set"] == STAND:
            low = p["high"] - (p["H"] - LIP - 5)
            a = p["cell"] / 2
            for s in (-1, 1):
                Kit.polygon(painter, place, [(s * a, 0), (s * a, p["high"]), (s * (R + 0.6), p["high"]), (s * (R + 0.6), p["high"] - 5), (s * (a - 4), p["high"] - 5), (s * (a - 4), 0)], (245, 200, 115))
        if p["kind"] == TILT:
            a = math.radians(TURN)
            k = math.tan(a)
            zl, zr = p["mid"] - R * k, p["mid"] + R * k

            def _spin(x, z):
                return x * math.cos(a) - z * math.sin(a), p["mid"] + x * math.sin(a) + z * math.cos(a)
            Kit.polygon(painter, place, [(-R - 7, 0), (R + 7, 0), (R + 7, 3), (R + 2, zr), (-R - 2, zl), (-R - 7, 3)], blue)
            Kit.polygon(painter, place, [_spin(-r, 0), _spin(-r, -p["deep"] * 0.6), _spin(-r + p["c"], -p["deep"]), _spin(r - p["c"], -p["deep"]), _spin(r, -p["deep"] * 0.6), _spin(r, 0)], pale)
            return
        c, f, H = p["c"], FLOOR, p["H"]
        curve = [(r - c + c * math.cos(x), f + c + c * math.sin(x)) for x in (-math.pi / 2 * j / 8 for j in range(9))]
        out = [(R, 0), (R, H - LIP - 5), (R + LIP, H - 5), (R + LIP, H), (r, H)] if p["set"] == STAND else [(R + 7, 0), (R + 7, 2.5), (R, H), (r, H)]
        half = [(0, 0)] + out + curve + [(0, f)]
        for s in (-1, 1):
            Kit.polygon(painter, place, [(s * x, low + z) for x, z in half], blue)


class Tool_MakePetBowl:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pet_bowl.png"), "MenuText": "ペット食器作成",
                "ToolTip": "犬・猫・うさぎ・ハムスター・小鳥の食器を作ります。早食いを防ぐ3種類の皿、ひげに当たりにくい浅い皿、傾いた皿、名前を彫れる食器台があります"}

    def Activated(self):
        dlg = PetBowlDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("ペット食器作成", "Pet Bowl"), "PetBowl", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakePetBowl", Tool_MakePetBowl())

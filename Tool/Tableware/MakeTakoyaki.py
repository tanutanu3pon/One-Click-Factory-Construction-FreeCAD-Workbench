# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Tableware/MakeTakoyaki.py
"""たこ焼き器。金属で作ってもらうための形と、印刷して遊ぶおままごとセットがある"""
import math

import FreeCADGui
import Part

import Core.Charm as Charm
import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

REAL, PLAY = range(2)
IRON, ALUMI = range(2)
GROUPS = ((3, 2), (4, 3), (4, 4), (6, 3), (6, 4), (7, 4))
DENSE, SHRINK = (7.2, 2.7), (1.0, 1.3)               # g/cm³ と、鋳物が冷えて縮む割合のめやす（%）
PLATE, BALL, SAUCE, WOOD, AONORI = (0.25, 0.26, 0.29), (0.90, 0.66, 0.33), (0.35, 0.17, 0.08), (0.87, 0.72, 0.48), (0.25, 0.55, 0.22)


def plan(v):
    p = dict(v)
    p["nx"], p["ny"] = GROUPS[v["group"]]
    p["r"] = v["size"] / 2
    p["pitch"] = v["size"] + v["gap"]
    edge = v["thick"] + 8                            # いちばん外の穴から、ふちまで
    p["W"] = (p["nx"] - 1) * p["pitch"] + v["size"] + 2 * edge
    p["H"] = (p["ny"] - 1) * p["pitch"] + v["size"] + 2 * edge
    p["spots"] = [((i - (p["nx"] - 1) / 2) * p["pitch"], (j - (p["ny"] - 1) / 2) * p["pitch"]) for j in range(p["ny"]) for i in range(p["nx"])]
    p["ball"] = math.pi * v["size"] ** 3 / 6 / 1000  # たこ焼き1個（mL）
    p["balls"] = min(len(p["spots"]), 8)
    return p


def griddle(p):
    """鉄板。上の面が z = 0。丸い穴の下は、同じ厚みで下へふくらむ"""
    w, h, thin, r = p["W"], p["H"], p["thick"], p["r"]
    tub = Kit.tub(w, h, thin + p["rim"], max(thin, 3.0), thin, 14).translated(vec(0, 0, -thin))
    far = r + thin
    side = math.sqrt(far ** 2 - thin ** 2 / 4)
    low = Lathe.turned([("line", (0, -thin / 2)), ("line", (side, -thin / 2)), Lathe.bend((0, 0), far, math.degrees(math.asin(-thin / 2 / far)), -90)])
    cups = [low.translated(vec(x, y, 0)) for x, y in p["spots"]]
    hand = []
    if p["hands"]:
        bar = Kit.slab(-w / 2 - 30, -min(h * 0.3, 40), w + 60, 2 * min(h * 0.3, 40), thin - 0.6, 12).translated(vec(0, 0, -thin + 0.3))
        hand = [bar]
    lip = math.sqrt(r ** 2 - 1.0)
    bowl = Lathe.turned([("line", (0, 1)), ("line", (lip + 1.5, 1)), ("line", (lip, -1)), Lathe.bend((0, 0), r, math.degrees(math.asin(-1 / r)), -90)])
    tools = [bowl.translated(vec(x, y, 0)) for x, y in p["spots"]]
    if p["hands"]:
        a = min(h * 0.3, 40) - 12
        tools += [Kit.slab(s * (w / 2 + 17) - 6, -a, 12, 2 * a, thin + 4, 6).translated(vec(0, 0, -thin - 2)) for s in (-1, 1)]
    return Kit.carve(Kit.join(tub, cups + hand), tools)


def frame(p):
    """鉄板をのせる台。四角い枠の側面に、窓をあける"""
    high, w, h = p["r"] + p["thick"] + 14, p["W"] - 2, p["H"] - 2
    body = Kit.slab(-w / 2, -h / 2, w, h, high, 13).cut(Kit.slab(-w / 2 + 4, -h / 2 + 4, w - 8, h - 8, high + 2, 9).translated(vec(0, 0, -1)))
    a, b = w / 2 - 22, h / 2 - 22
    cuts = [Part.makeBox(2 * a, h + 10, high * 0.45, vec(-a, -h / 2 - 5, -1))]
    if b > 8:
        cuts.append(Part.makeBox(w + 10, 2 * b, high * 0.45, vec(-w / 2 - 5, -b, -1)))
    return Kit.carve(body, cuts).translated(vec(0, 0, -p["thick"] - high))


def pick(play):
    """ピック。遊び用は先まで丸い1本、調理用は、金属の串を差す柄だけ"""
    if play:
        return Lathe.turned([("line", (0, 0)), ("line", (6, 0)), ("curve", [(7.2, 20), (5.5, 50), (6.2, 70)]), ("arc", (5.5, 74), (3.2, 75)), ("line", (2.6, 135)), ("arc", (1.9, 136.9), (0, 137.6))])
    body = Lathe.turned([("line", (0, 0)), ("line", (6, 0)), ("curve", [(7.5, 25), (6.0, 60), (7.0, 95)]), ("arc", (6.0, 99.5), (3.6, 101)), ("line", (0, 101))])
    return Kit.carve(body, [Part.makeCylinder(1.6, 62, vec(0, 0, 41))])


def takoyaki(p):
    """おもちゃのたこ焼き。(生地, ソース, 青のり)"""
    r = p["r"] - 1.0
    ball = Part.makeSphere(r).common(Part.makeBox(4 * r, 4 * r, 3 * r, vec(-2 * r, -2 * r, -0.9 * r)))
    edge = [(r * (0.74 + 0.10 * math.sin(5 * a)) * math.cos(a), r * (0.74 + 0.10 * math.sin(5 * a)) * math.sin(a)) for a in (2 * math.pi * i / 40 for i in range(40))]
    column = Charm.flat(("loop", edge), [], 2 * r, r * 0.3)
    sauce = Part.makeSphere(r + 0.9).common(column).cut(Part.makeSphere(r))
    dots = []
    for i in range(9):
        a, d = 2.4 * i, r * 0.17 * math.sqrt(i + 0.4)
        x, y = d * math.cos(a), d * math.sin(a)
        z = math.sqrt((r + 0.9) ** 2 - d * d)
        dots.append(Part.makeCylinder(1.1, 1.6, vec(x, y, z - 0.9)))
    return ball, sauce, Part.makeCompound(dots)


def boat(p):
    """舟皿。2列に並ぶ"""
    n = int(math.ceil(p["balls"] / 2))
    a, b, high = n * (p["size"] + 2) + 6, 2 * (p["size"] + 2) + 6, p["size"] * 0.45

    def _hull(grow, z0, z1):
        return Part.makeLoft([Kit.rounded(0, 0, a + 2 * grow, b + 2 * grow, 6 + grow, z0), Kit.rounded(0, 0, a + 26 + 2 * grow, b + 14 + 2 * grow, 14 + grow, z1)], True, True)
    return Kit.carve(_hull(2.0, 0, high), [_hull(0, 2.0, high + 2.0)])


def build(v, step=None):
    p = plan(v)
    tell = step or (lambda n: None)
    real = v["use"] == REAL
    plate = griddle(p)
    tell(50)
    if real and v["shrink"]:
        k = 1 + SHRINK[v["metal"]] / 100
        plate.scale(k)
    name = t("たこ焼き器", "Takoyaki pan")
    if real:
        name += t("（縮みを足した型の寸法）", " (pattern size with shrinkage)") if v["shrink"] else ""
    out = [("Takoyaki_Pan", name, plate, PLATE)]
    if v["picks"]:
        for i in range(2):
            one = pick(not real)
            one.translate(vec(-p["W"] / 2 + 20 + 24 * i, -p["H"] / 2 - 40, -p["thick"]))
            out.append((f"Takoyaki_Pick{i + 1}", t("ピック", "Pick") if not real else t("ピックの柄（3 mm の金属の串を差す）", "Pick handle (for a 3 mm metal skewer)"), one, WOOD))
    if not real:
        out.insert(1, ("Takoyaki_Frame", t("台", "Base"), frame(p), (0.80, 0.25, 0.20)))
        ground = -p["thick"] - (p["r"] + p["thick"] + 14)
        dish = boat(p)
        x0, y0 = p["W"] / 2 + (30 if p["hands"] else 0) + math.ceil(p["balls"] / 2) * (p["size"] + 2) / 2 + 30, 0
        dish.translate(vec(x0, y0, ground))
        out.append(("Takoyaki_Boat", t("舟皿", "Boat plate"), dish, WOOD))
        for one in out:
            if one[0].startswith("Takoyaki_Pick"):
                one[2].translate(vec(0, 0, ground + p["thick"]))
        parts = takoyaki(p)
        n = int(math.ceil(p["balls"] / 2))
        for i in range(p["balls"]):
            x = x0 + (i % n - (n - 1) / 2) * (p["size"] + 2)
            y = (i // n - 0.5) * (p["size"] + 2)
            for (key, text, color), shape in zip((("Ball", t("たこ焼き", "Takoyaki"), BALL), ("Sauce", t("ソース", "Sauce"), SAUCE), ("Aonori", t("青のり", "Green seaweed"), AONORI)), parts):
                out.append((f"Takoyaki_{key}{i + 1}", f"{text} {i + 1}", shape.translated(vec(x, y, ground + 2.0 + 0.9 * (p["r"] - 1.0))), color))
    return out


def volume(p):
    """鉄板の体積のめやす（cm³）"""
    thin, r = p["thick"], p["r"]
    wall = max(thin, 3.0)
    n = len(p["spots"])
    flat = (p["W"] * p["H"] - n * math.pi * r * r) * thin + 2 * (p["W"] + p["H"] - 2 * wall) * wall * p["rim"]
    cup = 2 / 3 * math.pi * ((r + thin) ** 3 - r ** 3) - math.pi * ((r + thin) ** 2 - r ** 2) * thin
    hand = 2 * 30 * 2 * min(p["H"] * 0.3, 40) * thin * 0.7 if p["hands"] else 0
    return (flat + n * max(cup, 0) + hand) / 1000


class TakoyakiDialog(Kit.KitDialog):
    PICTURE = (420, 380)

    def __init__(self, parent=None):
        super(TakoyakiDialog, self).__init__(t("たこ焼き器作成", "Takoyaki Pan"), parent)
        self.combo_use = self.combo(t("使い方:", "Use:"), [t("本物（金属で作ってもらう）", "Real cooking (made in metal)"), t("おままごとセット（印刷して遊ぶ）", "Pretend-play set (3D print)")], PLAY)
        self.combo_group = self.combo(t("穴の数:", "Number of wells:"), [t(f"{a * b} 個（{a} × {b}）", f"{a * b} ({a} x {b})") for a, b in GROUPS], 0)
        self.spin_size = self.spin(t("たこ焼きの直径:", "Takoyaki diameter:"), 40, 20, 80, 1)
        self.spin_gap = self.spin(t("穴と穴の間:", "Space between wells:"), 8, 4, 30, 1)
        self.spin_thick = self.spin(t("板の厚さ:", "Plate thickness:"), 3, 2, 12, 0.5)
        self.spin_rim = self.spin(t("まわりのふちの高さ:", "Rim height:"), 8, 0.5, 30, 0.5)
        self.chk_hands = self.check(t("両側に取っ手を付ける", "Handles on both sides"), True)
        self.chk_picks = self.check(t("ピックも2本作る", "Also make two picks"), True)
        self.combo_metal = self.combo(t("金属:", "Metal:"), [t("鋳鉄", "Cast iron"), t("アルミ", "Aluminum")])
        self.chk_shrink = self.check(t("鋳物の型用に、冷えて縮む分だけ大きくする", "Enlarge for casting shrinkage (pattern size)"), False)
        self.combo_use.currentIndexChanged.connect(self.pick_use)
        self.start()

    def pick_use(self, *_args):
        real = self.combo_use.currentIndex() == REAL
        self.spin_thick.setValue(5 if real else 3)
        self.combo_group.setCurrentIndex(3 if real else 0)

    def values(self):
        return {"use": self.combo_use.currentIndex(), "group": self.combo_group.currentIndex(), "size": self.spin_size.value(), "gap": self.spin_gap.value(), "thick": self.spin_thick.value(), "rim": self.spin_rim.value(),
                "hands": self.chk_hands.isChecked(), "picks": self.chk_picks.isChecked(), "metal": self.combo_metal.currentIndex(), "shrink": self.chk_shrink.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        real = v["use"] == REAL
        self.combo_metal.setEnabled(real)
        self.chk_shrink.setEnabled(real)
        n = len(p["spots"])
        lines = ["<b>" + t(f"一度に {n} 個、鉄板 {p['W'] + (60 if v['hands'] else 0):.0f} × {p['H']:.0f} mm", f"{n} at a time, pan {p['W'] + (60 if v['hands'] else 0):.0f} x {p['H']:.0f} mm") + "</b>"]
        if real:
            lines.append(t(f"生地と具: 1個 約 {p['ball']:.0f} mL、全部で約 {p['ball'] * n:.0f} mL", f"Batter and filling: about {p['ball']:.0f} mL each, {p['ball'] * n:.0f} mL in total"))
            lines.append(t(f"重さ 約 {volume(p) * DENSE[v['metal']] / 1000:.1f} kg（{self.combo_metal.currentText()}）", f"About {volume(p) * DENSE[v['metal']] / 1000:.1f} kg ({self.combo_metal.currentText()})"))
            if v["shrink"]:
                lines.append(t(f"縮みしろ {SHRINK[v['metal']]:g}% を足した大きさで作ります。割合は、鋳物屋さんに確かめてください。", f"Made {SHRINK[v['metal']]:g}% larger. Confirm the allowance with the foundry."))
            notes = ["<b>" + t("3Dプリンターの樹脂で作った物は、火や熱で溶けて燃えることがあります。焼く物は、必ず鋳鉄かアルミで、業者に作ってもらってください。", "3D-printed plastic melts and can catch fire. Always have the real pan made in cast iron or aluminum by a manufacturer.") + "</b>",
                     t("アルミの板は、IHでは使えません。コンロに合うか、安定してのるかも確かめてください。", "Aluminum does not work on induction. Check that it fits your stove and sits steadily.")]
        else:
            lines.append(t(f"鉄板・台・ピック・舟皿と、たこ焼き {p['balls']} 個のセット。ソースと青のりは色を変えて印刷できます。", f"Pan, base, picks, boat plate and {p['balls']} takoyaki. Print the sauce and seaweed in other colors."))
            notes = [t("火やコンロに近づけないでください。おもちゃ専用で、本物の食べ物には使えません。", "Keep away from fire and stoves. This is a toy only, not for real food."),
                     t("たこ焼きとピックは、3歳未満の子がのどに詰まらせたり、けがをしたりするおそれがあります。大人といっしょに遊んでください。", "Takoyaki and picks are a choking and injury hazard for children under 3. Play together with an adult.")]
        return lines, notes, True

    def paint(self, painter, width, height):
        """上から見た絵と、切った形"""
        v = self.values()
        p = plan(v)
        w, h, r, thin = p["W"] / 2, p["H"] / 2, p["r"], v["thick"]
        drop = h + r + thin + 30
        place, _k = Kit.fit([(-w - 34, h + 4), (w + 34, -drop - r - thin - 4)], width, height, 12)
        dark, batter = tuple(int(255 * c) for c in PLATE), (236, 190, 110)
        if v["hands"]:
            b = min(p["H"] * 0.3, 40)
            Kit.polygon(painter, place, Kit.box(-w - 30, -b, w + 30, b), dark)
            for s in (-1, 1):
                Kit.polygon(painter, place, Kit.box(s * (w + 17) - 6, -b + 12, s * (w + 17) + 6, b - 12), (255, 255, 255))
        Kit.polygon(painter, place, Kit.box(-w, -h, w, h), dark)
        Kit.polygon(painter, place, Kit.box(-w + 3, -h + 3, w - 3, h - 3), (88, 91, 98))
        for i, (x, y) in enumerate(p["spots"]):
            Kit.polygon(painter, place, Kit.circle(x, y, r), (48, 50, 55))
            if i % 3 != 2:
                Kit.polygon(painter, place, Kit.circle(x, y, r * 0.95), batter)
                Kit.polygon(painter, place, Kit.circle(x, y, r * 0.6, 16), (96, 50, 24), None)
        row, x = [(-w, -drop), (-w, -drop + v["rim"]), (-w + 3, -drop + v["rim"]), (-w + 3, -drop)], None
        for i in range(p["nx"]):
            x = (i - (p["nx"] - 1) / 2) * p["pitch"]
            row += [(x - r * math.cos(a), -drop - r * math.sin(a)) for a in (math.pi * j / 20 for j in range(21))]
        row += [(w - 3, -drop), (w - 3, -drop + v["rim"]), (w, -drop + v["rim"]), (w, -drop - thin)]
        for i in reversed(range(p["nx"])):
            x = (i - (p["nx"] - 1) / 2) * p["pitch"]
            a0 = math.asin(min(thin / (r + thin), 1.0))
            row += [(x + (r + thin) * math.cos(a), -drop - (r + thin) * math.sin(a)) for a in (a0 + (math.pi - 2 * a0) * j / 20 for j in range(21))]
        Kit.polygon(painter, place, row + [(-w, -drop - thin)], dark)


class Tool_MakeTakoyaki:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "takoyaki.png"), "MenuText": "たこ焼き器作成",
                "ToolTip": "たこ焼き器を作ります。金属で作ってもらうための本物の形と、たこ焼き・ピック・舟皿の付いた、印刷して遊ぶおままごとセットがあります"}

    def Activated(self):
        dlg = TakoyakiDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("たこ焼き器作成", "Takoyaki Pan"), "Takoyaki", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeTakoyaki", Tool_MakeTakoyaki())

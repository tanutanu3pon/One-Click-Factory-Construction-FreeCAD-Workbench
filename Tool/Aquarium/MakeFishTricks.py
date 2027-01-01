# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Aquarium/MakeFishTricks.py
"""魚に芸を教える練習セット（輪くぐり・スラローム・サッカーゴール）を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.96, 0.42, 0.40), (0.98, 0.80, 0.34), (0.96, 0.97, 0.98), (0.40, 0.66, 0.84))


def plan(v):
    p = dict(v)
    p["r"] = v["size"] / 2                           # 輪の内側の半径
    p["band"] = 5.0
    return p


def foot(w, d, slot):
    """石を入れて重しにする、受け皿の形の台。まん中に差し込み口"""
    body = Kit.tub(w, d, 9.0, 2.0, 2.0, 8)
    block = Kit.slab(-slot[0] / 2 - 2.5, -slot[1] / 2 - 2.5, slot[0] + 5, slot[1] + 5, 9.0, 2)
    return Kit.carve(Kit.join(body, [block]), [Part.makeBox(slot[0] + 0.35, slot[1] + 0.35, 9, vec(-slot[0] / 2 - 0.175, -slot[1] / 2 - 0.175, 2.0))])


def hoop(p):
    """輪と足。寝かせて印刷する"""
    r, b, stem = p["r"], p["band"], p["stem"]
    ring = Part.makeCylinder(r + b, 4.0)
    leg = Part.makeBox(8, stem + b + 9.0, 4.0, vec(-4, -r - b - stem - 7.0, 0))
    body = Kit.carve(Kit.join(ring, [leg]), [Part.makeCylinder(r, 6.0, vec(0, 0, -1))])
    return Kit.soften(body, [e for e in body.Edges if e.BoundBox.ZLength < 0.01 and e.BoundBox.XLength > r], 1.2)        # ひれを傷つけないように、角を丸める


def goal(p):
    """網のあるゴール。口が手前（-y）"""
    w, h, d, q = p["size"] * 2.0, p["size"] * 1.25, p["size"] * 0.7, 2.4
    body = Part.makeBox(w, d, h, vec(-w / 2, 0, 0)).cut(Part.makeBox(w - 2 * q, d, h - q + 1, vec(-w / 2 + q, -q, -1)))
    tools, hole, pitch = [], 6.0, 8.4
    xs = [pitch * (i - (int((w - 8) / pitch) - 1) / 2) for i in range(int((w - 8) / pitch))]
    zs = [6.0 + pitch * i for i in range(int((h - 8) / pitch))]
    ys = [6.0 + pitch * i for i in range(int((d - 8) / pitch))]
    tools += [Part.makeBox(hole, 3 * q, hole, vec(x - hole / 2, d - 2 * q, z - hole / 2 + 3)) for x in xs for z in zs]
    tools += [Part.makeBox(w + 4, hole, hole, vec(-w / 2 - 2, y - hole / 2 + 3, z - hole / 2 + 3)) for y in ys for z in zs]
    tools += [Part.makeBox(hole, hole, 3 * q, vec(x - hole / 2, y - hole / 2 + 3, h - 2 * q)) for x in xs for y in ys]
    return Kit.carve(body, tools)


def poles(p):
    """スラロームの棒。台と一体"""
    n, gap, high = p["poles"], p["size"] * 1.1, p["size"] * 1.6
    w = gap * (n - 1) + 26
    base = Kit.tub(w, 30, 9.0, 2.0, 2.0, 8)
    parts = []
    for i in range(n):
        x = gap * (i - (n - 1) / 2)
        parts += [Part.makeCone(4.0, 2.6, high, vec(x, 0, 1.0)), Part.makeSphere(3.6, vec(x, 0, high + 2.0))]
    return Kit.join(base, parts), w


def build(p, step=None):
    out, y = [], 0.0
    r, b = p["r"], p["band"]
    for i in range(p["hoops"]):
        x = i * (2 * r + 2 * b + 26)
        one, two = hoop(p), foot(max(46.0, 1.3 * r), 34.0, (8.0, 4.0))
        if p["set"]:
            one.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
            one.translate(vec(x, 2.0, r + b + p["stem"] + 9.1))
            two.translate(vec(x, 0, 0))
        else:
            one.translate(vec(x, 0, 0))
            two.translate(vec(x, r + b + 24, 0))
        out += [(f"FishTricks_Hoop_{i + 1}", t(f"輪 {i + 1}", f"Hoop {i + 1}"), one, COLORS[0]), (f"FishTricks_Foot_{i + 1}", t(f"輪の台 {i + 1}", f"Hoop base {i + 1}"), two, COLORS[3])]
    y = -(r * 2 + b + p["stem"] + 30) if not p["set"] else -60.0
    if p["poles"] >= 2:
        shape, w = poles(p)
        out.append(("FishTricks_Poles", t("スラロームの棒", "Slalom poles"), shape.translated(vec(w / 2 - r, y, 0)), COLORS[1]))
        y -= 30
    if p["goal"]:
        shape = goal(p)
        size = p["size"]
        out.append(("FishTricks_Goal", t("サッカーゴール", "Soccer goal"), shape.translated(vec(size, y - size * 0.8 - 10, 0)), COLORS[2]))
        ball = Part.makeSphere(p["ball"] / 2, vec(0, 0, p["ball"] / 2 * 0.92))
        ball = ball.common(Part.makeBox(2 * p["ball"], 2 * p["ball"], 2 * p["ball"], vec(-p["ball"], -p["ball"], 0)))                                                            # 底を少し平らにして、印刷しやすくする
        out.append(("FishTricks_Ball", t("ボール", "Ball"), ball.translated(vec(size, y - size * 0.8 - 30, 0)), COLORS[1]))
    return out


class FishTricksDialog(Kit.KitDialog):
    PICTURE = (460, 220)

    def __init__(self, parent=None):
        super(FishTricksDialog, self).__init__(t("魚の芸の練習セット作成", "Fish Training Set"), parent)
        self.spin_size = self.spin(t("輪の内側の大きさ:", "Hoop inside diameter:"), 50, 20, 120, 5)
        self.spin_hoops = self.whole(t("輪の数:", "Number of hoops:"), 2, 0, 5)
        self.spin_stem = self.spin(t("輪を浮かせる高さ:", "Hoop height above the base:"), 25, 5, 120, 5)
        self.spin_poles = self.whole(t("スラロームの棒の数（0 = なし）:", "Slalom poles (0 = none):"), 4, 0, 6)
        self.chk_goal = self.check(t("サッカーゴールとボールも作る", "Make a soccer goal and ball"), True)
        self.spin_ball = self.spin(t("ボールの大きさ:", "Ball diameter:"), 16, 8, 40, 1)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"size": self.spin_size.value(), "hoops": self.spin_hoops.value(), "stem": self.spin_stem.value(), "poles": self.spin_poles.value(), "goal": self.chk_goal.isChecked(), "ball": self.spin_ball.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        good = v["hoops"] > 0 or v["poles"] >= 2 or v["goal"]
        lines = ["<b>" + t(f"輪 {v['hoops']} 個・内側 {v['size']:.0f} mm（魚の体の幅の 2 倍以上が目安）", f"{v['hoops']} hoop(s), {v['size']:.0f} mm inside (at least twice the width of the fish)") + "</b>",
                 t("教え方: 輪の向こう側に、いつも同じ合図でえさを出します。くぐれたらすぐ、ごほうびをあげます。1日5分くらいを、毎日続けます。", "Training: always offer food beyond the hoop with the same signal, and reward at once when the fish swims through. Practise about five minutes every day."),
                 t("動画のこつ: 1日目から毎日同じ向きで撮っておくと、できるようになるまでの変化が1本の動画になります。", "Video idea: film from the same angle every day, and the progress becomes a story of its own.")]
        notes = []
        if not good:
            notes.append(t("作る物を1つ以上選んでください。", "Choose at least one part."))
        notes += [t("台に小石を入れて、重しにしてください。角とバリを紙やすりで取り、よく洗ってから水槽に入れます。", "Put pebbles in the bases as ballast. Sand off edges and burrs, and wash well before use."),
                  t("えさのやりすぎに注意し、魚がおびえているときは、すぐにやめてください。ボールは、魚が飲み込めない大きさにします。", "Do not overfeed, and stop at once if the fish is stressed. The ball must be too large to swallow.")]
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        r, b, s = p["r"], p["band"], p["size"]
        x, far, items = 0.0, 0.0, []
        for _i in range(p["hoops"]):
            items.append(("hoop", x + r + b))
            x += 2 * r + 2 * b + 14
        if p["poles"] >= 2:
            items.append(("poles", x + 10))
            x += s * 1.1 * (p["poles"] - 1) + 34
        if p["goal"]:
            items.append(("goal", x + s))
            x += 2 * s + 10
        far = max(x, 10.0)
        place, _k = Kit.fit([(0, 0), (far, max(2 * r + 2 * b + p["stem"] + 9, s * 1.7))], width, height)
        for kind, c in items:
            if kind == "hoop":
                z = r + b + p["stem"] + 9
                Kit.polygon(painter, place, Kit.box(c - 23, 0, c + 23, 9), (140, 190, 222))
                Kit.polygon(painter, place, Kit.box(c - 4, 9, c + 4, z - r), (244, 140, 134))
                Kit.polygon(painter, place, Kit.circle(c, z, r + b, 48), (244, 140, 134))
                Kit.polygon(painter, place, Kit.circle(c, z, r, 48), (250, 250, 250))
                Kit.polygon(painter, place, [(c - r * 0.5, z), (c - r * 0.1, z + r * 0.24), (c + r * 0.34, z), (c + r * 0.62, z + r * 0.22), (c + r * 0.62, z - r * 0.22), (c + r * 0.34, z), (c - r * 0.1, z - r * 0.24)], (250, 170, 80))
            elif kind == "poles":
                Kit.polygon(painter, place, Kit.box(c - 10, 0, c + s * 1.1 * (p["poles"] - 1) + 10, 9), (250, 214, 116))
                for i in range(p["poles"]):
                    q = c + s * 1.1 * i
                    Kit.polygon(painter, place, [(q - 4, 9), (q + 4, 9), (q + 2.6, s * 1.6), (q - 2.6, s * 1.6)], (250, 214, 116))
            else:
                Kit.polygon(painter, place, Kit.box(c - s, 0, c + s, s * 1.25), (226, 230, 236))
                for i in range(int((2 * s - 8) / 8.4)):
                    for j in range(int((s * 1.25 - 8) / 8.4)):
                        u, w = c + 8.4 * (i - (int((2 * s - 8) / 8.4) - 1) / 2), 9 + 8.4 * j
                        Kit.polygon(painter, place, Kit.box(u - 3, w - 3, u + 3, w + 3), (250, 250, 250))
                Kit.polygon(painter, place, Kit.circle(c, p["ball"] / 2, p["ball"] / 2), (250, 200, 90))


class Tool_MakeFishTricks:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "fish_tricks.png"), "MenuText": "魚の芸の練習セット作成",
                "ToolTip": "魚に芸を教える練習セットを作ります。輪くぐり、スラロームの棒、サッカーゴールとボールがあります"}

    def Activated(self):
        dlg = FishTricksDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("魚の芸の練習セット作成", "Fish Training Set"), "FishTricks", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeFishTricks", Tool_MakeFishTricks())

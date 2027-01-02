# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Jewelry/MakeEarring.py
"""ピアス・イヤリングの飾りを、左右1組で作る。市販の金具を丸カンで下げる型と、裏にポストの皿を貼る型"""
import math

import FreeCADGui
import Part

import Core.Charm as Charm
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

HOOP, DROP, FLOWER, GEM, LEAF, FAN = range(6)
HANG, GLUE = range(2)
PRINTER, FINE = range(2)
COLOR = (0.93, 0.80, 0.42)
#           厚み 線の幅 穴 いちばん細い幅
SETTING = ((2.0, 1.8, 1.8, 1.2), (1.2, 1.0, 1.4, 0.7))


def design(v):
    """(外の輪郭, 穴の輪郭の一覧, 皿を貼る所)。高さは size、中央が原点、吊る所が上"""
    S, w, kind = v["size"], v["bar"], v["kind"]
    half = S / 2
    if kind == HOOP:
        return ("round", 0, 0, half), [("round", 0, 0, half - w)], (0, half - w / 2)
    if kind == DROP:
        big, tip = 0.33 * S, min(0.9 * w, 0.16 * S)
        low, high = -half + big, half - tip
        holes, r = [], 0.3 * w
        if big - w > r + 0.3:                        # 内側も、同じ幅を残したしずくの形にぬく
            top = low + (high - low) * (big - w - r) / (big - tip)
            if top > low + 0.5:
                holes = [Charm.hull(low, big - w, top, r)]
        return Charm.hull(low, big, high, tip), holes, (0, half - v["pad"] / 2)
    if kind == FLOWER:
        n = v["petals"]
        turn = math.pi / n
        k = 1.14 * math.sin(turn)                    # 花びらの丸の半径 ÷ 中央からの距離。となりと少し重なる大きさ
        far = half / (1 + k)
        r = k * far
        meet = far * math.cos(turn) + math.sqrt(r * r - (far * math.sin(turn)) ** 2)
        up = math.pi / 2
        outer = [("line", (meet * math.cos(up - turn), meet * math.sin(up - turn)))]
        for i in range(n):
            a = up + 2 * turn * i
            outer.append(("arc", (half * math.cos(a), half * math.sin(a)), (meet * math.cos(a + turn), meet * math.sin(a + turn))))
        core = 0.17 * half
        holes = [("round", 0, 0, core)] if v["mount"] == HANG and core > 0.5 and far * math.cos(turn) - core > w else []
        big = min(r - w, far * math.sin(turn) - 0.35 * w)                  # 花びらの中の、しずくの形の穴
        small = 0.3 * big
        near = core + w + small
        if big > 0.5 and far - near > 1.1 * (big - small) and near * math.sin(turn) - small > 0.25 * w:
            holes += [turned(Charm.hull(-far, big, -near, small), math.pi + 2 * turn * i) for i in range(n)]
        elif big > 0.5 and far - big > core + 0.8 * w:
            holes += [("round", far * math.cos(up + 2 * turn * i), far * math.sin(up + 2 * turn * i), big) for i in range(n)]
        return outer, holes, (0, 0)
    if kind == GEM:
        corner = [(half * math.cos(math.radians(90 + 60 * i)), half * math.sin(math.radians(90 + 60 * i))) for i in range(6)]
        holes = []
        for a, b in zip(corner, corner[1:] + corner[:1]):
            cell = Charm.inset([(0.0, 0.0), a, b], [w * 0.4, w, w * 0.4])
            if cell and Charm.area(Charm.polygon(cell)) > 0.6:
                holes.append(Charm.polygon(cell))
        return Charm.polygon(corner), holes, (0, 0)
    if kind == LEAF:
        wide = 0.26 * S                              # 葉の幅の半分
        R = (half * half + wide * wide) / (2 * wide)
        cx = R - wide
        outer = [("line", (0.0, half)), ("arc", (-wide, 0.0), (0.0, -half)), ("arc", (wide, 0.0), (0.0, half))]
        side, x0 = R - w, 0.4 * w                    # 右半分の、ふちと主脈を除いた所
        holes = []
        if side > cx + x0 + 0.5:
            y = math.sqrt(side ** 2 - (cx + x0) ** 2)
            a = math.asin(y / side)
            right = [(side * math.cos(a * (i / 15 - 1)) - cx, side * math.sin(a * (i / 15 - 1))) for i in range(31)]
            n, slant = 5, math.radians(38)
            dx, dy, step = math.cos(slant), math.sin(slant), 2 * y / 4.6
            for i in range(-1, n + 1):
                base = -y * 1.15 + step * i          # 主脈の上の、葉脈の高さ
                up = 0.35 * w / dx
                cell = Charm.clip(right, (x0, base + up), (x0 + dx, base + up + dy))
                cell = Charm.clip(cell, (x0 + dx, base + step - up + dy), (x0, base + step - up)) if len(cell) > 2 else []
                if len(cell) > 2 and Charm.area(Charm.polygon(cell)) > 0.6:
                    holes += [Charm.polygon(cell), Charm.polygon([(-p[0], p[1]) for p in reversed(cell)])]
        return outer, holes, (0, 0)
    spread, ribs = math.radians(84), 5               # 扇
    top, R = half, S
    at = lambda r, a: (r * math.sin(a), top - r * math.cos(a))
    outer = [("line", (0.0, top)), ("line", at(R, -spread / 2)), ("arc", at(R, 0), at(R, spread / 2))]
    holes, far, room = [], R - w, spread / ribs
    for i in range(ribs):
        a, b = -spread / 2 + spread * i / ribs, -spread / 2 + spread * (i + 1) / ribs
        cell, side = [], (0.9 * w if i == 0 else 0.35 * w, 0.9 * w if i == ribs - 1 else 0.35 * w)
        near = max(0.38 * S, (sum(side) + 0.5) / room)
        for r, back in ((far, False), (near, True)):
            g = [q / r for q in side]
            arc = [a + g[0] + (b - g[1] - a - g[0]) * k / 4 for k in range(5)]
            if arc[-1] - arc[0] < 0.25 / r or far - near < 0.6:
                cell = []
                break
            cell += [at(r, q) for q in (reversed(arc) if back else arc)]
        if cell:
            holes.append([("line", cell[0]), ("arc", cell[2], cell[4]), ("line", cell[5]), ("arc", cell[7], cell[9])])
    return outer, holes, (0, half - 0.45 * S)


def turned(path, angle):
    c, s = math.cos(angle), math.sin(angle)
    return [(p[0],) + tuple((x * c - y * s, x * s + y * c) for x, y in p[1:]) for p in path]


def plan(v):
    p = dict(v)
    p["outer"], p["holes"], p["spot"] = design(v)
    rim = max(min(0.9 * v["bar"], 2.0), SETTING[v["making"]][3])
    p["ring"] = v["hole"] / 2 + rim                  # 丸カンを通す輪の、外の半径
    p["eye"] = v["size"] / 2 + v["hole"] / 2
    p["disc"] = v["pad"] / 2 + max(SETTING[v["making"]][3], 0.8)
    p["dent"] = min(0.5, 0.3 * v["thick"])
    xs = [q[0] for q in Charm.points(p["outer"])]
    ys = [q[1] for q in Charm.points(p["outer"])]
    extra = p["ring"] if v["mount"] == HANG else p["disc"]
    p["wide"] = max(max(xs) - min(xs), 2 * extra)
    p["top"] = p["eye"] + p["ring"] if v["mount"] == HANG else max(max(ys), p["spot"][1] + p["disc"])
    p["low"] = min(min(ys), p["spot"][1] - p["disc"] if v["mount"] == GLUE else 0)
    flat = Charm.area(p["outer"]) - sum(Charm.area(h) for h in p["holes"])
    if v["mount"] == HANG:
        flat += 0.75 * math.pi * (p["ring"] ** 2 - (v["hole"] / 2) ** 2)
    p["volume"] = flat * v["thick"]
    return p


def build(p, step=None):
    T = p["thick"]
    body = Charm.flat(p["outer"], p["holes"], T)
    if step:
        step(30)
    if p["mount"] == HANG:
        body = Kit.carve(Kit.join(body, [Part.makeCylinder(p["ring"], T, vec(0, p["eye"], 0))]), [Part.makeCylinder(p["hole"] / 2, T + 2, vec(0, p["eye"], -1))])
    else:
        x, y = p["spot"]
        body = Kit.carve(Kit.join(body, [Part.makeCylinder(p["disc"], T, vec(x, y, 0))]), [Part.makeCylinder(p["pad"] / 2 + 0.1, p["dent"] + 1, vec(x, y, -1))])
    if step:
        step(60)
    if p["soft"]:                                    # 表の面の角を落とす。裏は平らなまま、印刷台に付ける
        edges = [e for e in body.Edges if e.BoundBox.ZMin > T - 1e-3]
        body = Kit.soften(body, edges, min(0.3, 0.2 * T, 0.2 * p["bar"]), True)
    if step:
        step(85)
    if p["count"] == 1:
        return [("Earring", t("ピアス・イヤリング", "Earring"), body, COLOR)]
    other, far = body.copy(), (p["wide"] + 4) / 2
    body.translate(vec(-far, 0, 0))
    other.translate(vec(far, 0, 0))
    return [("Earring_Left", t("ピアス・イヤリング 左", "Earring, left"), body, COLOR), ("Earring_Right", t("ピアス・イヤリング 右", "Earring, right"), other, COLOR)]


class EarringDialog(Kit.KitDialog):
    PICTURE = (340, 380)

    def __init__(self, parent=None):
        super(EarringDialog, self).__init__(t("ピアス・イヤリング作成", "Earrings"), parent)
        self.combo_kind = self.combo(t("デザイン:", "Design:"), [t("フープ（輪）", "Hoop"), t("しずく", "Drop"), t("花", "Flower"), t("六角の透かし", "Hexagon lattice"), t("葉の透かし", "Leaf lattice"), t("扇", "Folding fan")], DROP)
        self.combo_making = self.combo(t("作り方:", "Made by:"), [t("家庭用の3Dプリンター（フィラメント）", "Home 3D printer (filament)"), t("光造形・鋳造", "Resin printing or casting")])
        self.combo_mount = self.combo(t("金具の付け方:", "Attachment:"), [t("丸カンを通す穴", "Hole for a jump ring"), t("裏に皿付きの金具を貼る", "Glue a flat pad on the back")])
        self.spin_size = self.spin(t("飾りの高さ:", "Charm height:"), 30, 12, 80, 1)
        self.spin_thick = self.spin(t("厚み:", "Thickness:"), SETTING[0][0], 0.8, 6, 0.1)
        self.spin_bar = self.spin(t("線の幅:", "Line width:"), SETTING[0][1], 0.7, 5, 0.1)
        self.spin_petals = self.whole(t("花びらの数:", "Number of petals:"), 5, 4, 8)
        self.spin_hole = self.spin(t("丸カンを通す穴の直径:", "Jump ring hole diameter:"), SETTING[0][2], 1, 5, 0.1)
        self.spin_pad = self.spin(t("貼る皿の直径:", "Diameter of the glue pad:"), 6, 3, 12, 0.5)
        self.chk_soft = self.check(t("表の角を落とす", "Bevel the front edges"), True)
        self.chk_pair = self.check(t("左右2つ作る", "Make a pair"), True)
        self.combo_making.currentIndexChanged.connect(self.pick_making)
        self.start()

    def pick_making(self, *_args):
        for box, value in zip((self.spin_thick, self.spin_bar, self.spin_hole), SETTING[self.combo_making.currentIndex()]):
            box.setValue(value)

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "making": self.combo_making.currentIndex(), "mount": self.combo_mount.currentIndex(), "size": self.spin_size.value(), "thick": self.spin_thick.value(),
                "bar": min(self.spin_bar.value(), 0.16 * self.spin_size.value()), "petals": self.spin_petals.value(), "hole": self.spin_hole.value(), "pad": self.spin_pad.value(),
                "soft": self.chk_soft.isChecked(), "count": 2 if self.chk_pair.isChecked() else 1}

    def status(self):
        v = self.values()
        self.spin_petals.setEnabled(v["kind"] == FLOWER)
        self.spin_hole.setEnabled(v["mount"] == HANG)
        self.spin_pad.setEnabled(v["mount"] == GLUE)
        p = plan(v)
        high, g = p["top"] - p["low"], p["volume"] / 1000
        lines = ["<b>" + t(f"1つの大きさ 幅 {p['wide']:.1f} × 高さ {high:.1f} mm", f"Each one: {p['wide']:.1f} mm wide, {high:.1f} mm high") + "</b>"]
        if v["making"] == PRINTER:
            lines.append(t(f"1つの重さの目安: 樹脂で約 {g * 1.24:.1f} g", f"Approximate weight of each: {g * 1.24:.1f} g in plastic"))
        else:
            lines.append(t(f"1つの重さの目安: 樹脂で約 {g * 1.2:.1f} g、銀（SV925）で約 {g * 10.4:.1f} g", f"Approximate weight of each: {g * 1.2:.1f} g in resin, {g * 10.4:.1f} g in sterling silver"))
        lines.append(t("裏を下にして、支えなしで印刷できます。", "Print it with the back down, without supports."))
        notes = []
        least = SETTING[v["making"]][3]
        if min(v["thick"], v["bar"]) < least:
            notes.append(t(f"厚みか線の幅が {least} mm より細く、折れやすくなります。", f"The thickness or line width is under {least} mm, so it may break."))
        if self.spin_bar.value() > v["bar"] + 1e-6:
            notes.append(t(f"線の幅は、飾りの高さに合わせて {v['bar']:.1f} mm にします。", f"The line width is limited to {v['bar']:.1f} mm for this height."))
        if (g * 10.4 if v["making"] == FINE else g * 1.24) > 8:
            notes.append(t("1つが 8 g をこえます。耳たぶに重く感じることがあるので、小さくするか薄くしてください。", "Each one is over 8 g, which can feel heavy on the earlobe. Make it smaller or thinner."))
        notes.append(t("耳に通す金具は、市販の金属の物を使ってください。印刷した樹脂を、耳の穴に通さないでください。はだに合わないときは、使うのをやめてください。",
                       "Use store-bought metal findings for the part that goes through the ear. Never put printed plastic through a piercing. Stop using them if they irritate your skin."))
        notes.append(t("小さい部品です。小さい子やペットの口に入らないようにしてください。", "These are small parts. Keep them away from small children and pets."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        half = p["wide"] / 2 + 1
        place, _k = Kit.fit([(-half, p["low"] - 1), (half, p["top"] + 1)], width, height)
        gold, white = (238, 208, 120), (255, 255, 255)
        if p["mount"] == HANG:
            Kit.polygon(painter, place, Kit.circle(0, p["eye"], p["ring"]), gold)
        Kit.polygon(painter, place, Charm.points(p["outer"]), gold)
        for hole in p["holes"]:
            Kit.polygon(painter, place, Charm.points(hole), white)
        if p["mount"] == HANG:
            Kit.polygon(painter, place, Kit.circle(0, p["eye"], p["hole"] / 2), white)
        else:
            x, y = p["spot"]
            Kit.polygon(painter, place, Kit.circle(x, y, p["disc"]), gold)
            Kit.polygon(painter, place, Kit.circle(x, y, p["pad"] / 2), (214, 180, 90))


class Tool_MakeEarring:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "earring.png"), "MenuText": "ピアス・イヤリング作成",
                "ToolTip": "フープ、しずく、花、六角、葉、扇の飾りを、左右1組で作ります。丸カンで下げる型と、裏に市販の金具を貼る型があります"}

    def Activated(self):
        dlg = EarringDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ピアス・イヤリング作成", "Earrings"), "Earring", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeEarring", Tool_MakeEarring())

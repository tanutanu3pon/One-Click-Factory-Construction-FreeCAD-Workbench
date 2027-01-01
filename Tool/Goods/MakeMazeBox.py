# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Goods/MakeMazeBox.py
"""迷路を解かないと開かない、筒形のからくり箱を作る

内側の筒の外がわに迷路のみぞがあり、外側の筒の内がわにあるピンが、その中を通る。迷路は番号ごとに変わる。
"""
import math
import random

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.92, 0.60, 0.26), (0.26, 0.48, 0.70))
DEEP = 2.2                                           # みぞの深さ
WALL = 1.8                                           # みぞの底と、外側の筒の厚さ
WIDE = 2.8                                           # みぞの幅


def plan(v):
    p = dict(v)
    p["r"] = v["inside"] / 2 + WALL + DEEP           # 内側の筒の、外の半径
    p["cols"] = max(6, int(2 * math.pi * p["r"] / v["cell"]))
    p["step"] = 2 * math.pi / p["cols"]
    p["rows"] = max(3, int((v["high"] - 8) / v["cell"]))
    p["low"] = 9.0                                   # いちばん下の段の、みぞの中心の高さ
    p["foot"] = 5.0                                  # 台の厚さ
    p["tall"] = p["low"] + v["cell"] * (p["rows"] - 1) + v["cell"] * 0.9
    p["ways"], p["road"], p["door"] = maze(p["cols"], p["rows"], v["seed"])
    return p


def maze(cols, rows, seed):
    """(つながっている所の一覧, 正しい道, 入口の列)。列は筒を一周してつながる"""
    dice = random.Random(seed * 7919 + cols * 31 + rows)
    door = dice.randrange(cols)
    seen, came, stack = {(door, rows - 1)}, {}, [(door, rows - 1)]
    while stack:
        c, r = stack[-1]
        near = [q for q in (((c + 1) % cols, r), ((c - 1) % cols, r), (c, r + 1), (c, r - 1)) if 0 <= q[1] < rows and q not in seen]
        if not near:
            stack.pop()
            continue
        q = dice.choice(near)
        seen.add(q)
        came[q] = (c, r)
        stack.append(q)
    best = []
    for c in range(cols):                            # いちばん下の段で、入口からもっとも遠い所をゴールにする
        q, road = (c, 0), [(c, 0)]
        while q in came:
            q = came[q]
            road.append(q)
        if len(road) > len(best):
            best = road
    return [(a, b) for a, b in came.items()], best[::-1], door


def runs(p):
    """みぞを、まっすぐな1本ずつにまとめる: 縦 (列, 下の段, 上の段) と 横 (段, 始めの列, 進む数)"""
    cols, rows = p["cols"], p["rows"]
    up = {(a[0], min(a[1], b[1])) for a, b in p["ways"] if a[0] == b[0] and a[1] != b[1]}
    side = set()
    for a, b in p["ways"]:
        if a[1] == b[1]:
            side.add((a[0] if (a[0] + 1) % cols == b[0] else b[0], a[1]))
    tall, flat = [], []
    for c in range(cols):
        r = 0
        while r < rows - 1:
            s = r
            while (c, r) in up:
                r += 1
            if r > s:
                tall.append((c, s, r))
            else:
                r += 1
    for r in range(rows):
        row = {c for c, q in side if q == r}
        for c in row:
            if (c - 1) % cols not in row:
                n = 1
                while (c + n) % cols in row and n < cols:
                    n += 1
                flat.append((r, c, n))
        if len(row) == cols:
            flat.append((r, 0, cols - 1))
    return tall, flat


def level(p, r):
    return p["low"] + p["cell"] * r


def inner(p):
    """迷路のある、内側の筒。台が下"""
    r, foot, tall = p["r"], p["foot"], p["tall"]
    body = Kit.join(Part.makeCylinder(r, foot + tall), [Part.makeCylinder(r + WALL + 1.2, foot)])
    tall_, flat = runs(p)
    tools = [Part.makeCylinder(p["inside"] / 2, tall + foot, vec(0, 0, foot - 2.0))]
    a0, half = p["step"], WIDE / 2

    def _post(c, z0, z1):
        box = Part.makeBox(DEEP + 2, WIDE, z1 - z0, vec(r - DEEP, -half, z0 + foot))
        box.rotate(vec(0, 0, 0), vec(0, 0, 1), math.degrees(c * a0))
        return box
    for c, s, e in tall_:
        tools.append(_post(c, level(p, s) - half, level(p, e) + half))
    tools.append(_post(p["door"], level(p, p["rows"] - 1) - half, tall + 1))                # 入口は、上へ抜ける
    for q, c, n in flat:
        lean = half / r
        a, b = c * a0 - lean, (c + n) * a0 + lean
        m = max(2, int((b - a) / 0.14))
        arc = [a + (b - a) * i / m for i in range(m + 1)]
        ring = [((r + 2) * math.cos(k), (r + 2) * math.sin(k)) for k in arc] + [((r - DEEP) * math.cos(k), (r - DEEP) * math.sin(k)) for k in arc[::-1]]
        tools.append(Kit.plate(ring, WIDE, level(p, q) - half + foot))
    return Kit.carve(body, tools)


def outer(p):
    """ピンのある、外側の筒。口が下、ふたが上"""
    r, tall = p["r"] + p["play"], p["tall"]
    high = tall + 1.0 + 2.4
    body = Kit.carve(Part.makeCylinder(r + WALL + 0.6, high), [Part.makeCylinder(r, tall + 2.0, vec(0, 0, -1))])
    c = p["road"][-1][0] * p["step"]                 # 閉めたときに、ゴールの所へ来る向き
    d = vec(-math.cos(c), -math.sin(c), 0)
    z = level(p, 0)
    size = WIDE / 2 - 0.35
    pin = [Part.makeCylinder(size, 1.0 + p["play"] + 0.5, vec(-d.x * (r + 0.5), -d.y * (r + 0.5), z), d), Part.makeCone(size, size * 0.55, DEEP - 0.9, vec(-d.x * (r - 1.0 - p["play"] + 0.01), -d.y * (r - 1.0 - p["play"] + 0.01), z), d)]
    return Kit.join(body, pin)


def build(p, step=None):
    one = inner(p)
    if step:
        step(70)
    two = outer(p)
    if p["set"]:
        two.translate(vec(0, 0, p["foot"] + 0.05))
    else:
        two.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        two.translate(vec(2 * p["r"] + 2 * WALL + 14, 0, p["tall"] + 3.4))
    return [("MazeBox_Inner", t("内側の筒（迷路）", "Inner tube (maze)"), one, COLORS[0]), ("MazeBox_Outer", t("外側の筒（ピン付き）", "Outer tube (with pin)"), two, COLORS[1])]


class MazeBoxDialog(Kit.KitDialog):
    PICTURE = (460, 300)

    def __init__(self, parent=None):
        super(MazeBoxDialog, self).__init__(t("迷路のからくり箱作成", "Maze Puzzle Box"), parent)
        self.spin_inside = self.spin(t("中に入れられる太さ:", "Inside diameter:"), 30, 12, 90, 1)
        self.spin_high = self.spin(t("迷路の高さ:", "Maze height:"), 70, 30, 180, 5)
        self.spin_cell = self.spin(t("道と道の間隔（小さいほど難しい）:", "Path spacing (smaller = harder):"), 7, 5, 15, 0.5)
        self.spin_seed = self.whole(t("迷路の番号（変えると別の迷路になります）:", "Maze number (change it for a new maze):"), 1, 1, 9999)
        self.spin_play = self.spin(t("筒と筒のすき間:", "Clearance between the tubes:"), 0.3, 0.1, 0.8, 0.05, decimals=2)
        self.chk_answer = self.check(t("絵に、正しい道を出す", "Show the solution in the picture"), True)
        self.chk_set = self.check(t("閉めた形で置く（外すと、印刷できるように並べる）", "Show closed (off = laid out for printing)"))
        self.start()

    def values(self):
        return {"inside": self.spin_inside.value(), "high": self.spin_high.value(), "cell": self.spin_cell.value(), "seed": self.spin_seed.value(), "play": self.spin_play.value(), "answer": self.chk_answer.isChecked(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = ["<b>" + t(f"太さ {2 * (p['r'] + v['play'] + WALL + 0.6):.0f} × 高さ {p['tall'] + p['foot'] + 3.4:.0f} mm・開けるまで {len(p['road'])} マス", f"{2 * (p['r'] + v['play'] + WALL + 0.6):.0f} mm dia. x {p['tall'] + p['foot'] + 3.4:.0f} mm, {len(p['road'])} steps to open") + "</b>",
                 t("外側の筒のピンを迷路に通し、下まで進めると閉まります。開けるときは、手さぐりで逆にたどります。", "Guide the pin of the outer tube through the maze to the bottom to close it. To open, feel your way back."),
                 t("動画のこつ: 中にお菓子や手紙を入れて、何分で開けられるか挑戦してもらうと盛り上がります。", "Video idea: hide a treat or a note inside and time how long it takes someone to open it.")]
        notes = [t("みぞのバリを取り、ろうそくのろうを少し塗ると、なめらかに動きます。", "Remove burrs from the grooves and rub in a little candle wax for smooth movement.")]
        if p["cols"] * p["rows"] > 260:
            notes.append(t("道が多いので、作るのに時間がかかります。", "With this many paths it takes a while to build."))
        if p["cell"] < WIDE + 2.0:
            notes.append(t("道と道の間の壁が薄くなります。", "The walls between the paths get thin."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """迷路を切り開いた絵"""
        p = plan(self.values())
        cols, rows, c = p["cols"], p["rows"], p["cell"]
        place, _k = Kit.fit([(-c, -c), (cols * c, rows * c)], width, height)
        Kit.polygon(painter, place, Kit.box(-c * 0.6, -c * 0.9, cols * c - c * 0.4, (rows - 1) * c + c * 0.9), (240, 176, 104))
        pale, half = (255, 244, 226), WIDE / 2
        tall, flat = runs(p)
        for q, a, b in tall + [(p["door"], rows - 1, rows - 0.1)]:
            Kit.polygon(painter, place, Kit.box(q * c - half, a * c - half, q * c + half, b * c + half * (b < rows - 1 or b == int(b))), pale, None)
        for r, a, n in flat:
            for s in ((0, -cols) if a + n >= cols else (0,)):
                x0, x1 = max((a + s) * c - half, -c * 0.6), min((a + n + s) * c + half, cols * c - c * 0.4)
                if x1 > x0:
                    Kit.polygon(painter, place, Kit.box(x0, r * c - half, x1, r * c + half), pale, None)
        if p["answer"]:
            for (x0, y0), (x1, y1) in zip(p["road"], p["road"][1:]):
                if abs(x0 - x1) <= 1:
                    Kit.polygon(painter, place, Kit.box(min(x0, x1) * c - 0.5, min(y0, y1) * c - 0.5, max(x0, x1) * c + 0.5, max(y0, y1) * c + 0.5), (214, 60, 60), None)
        for (x, y), color in ((p["road"][0], (60, 130, 200)), (p["road"][-1], (214, 60, 60))):
            Kit.polygon(painter, place, Kit.circle(x * c, y * c, half * 0.9), color)


class Tool_MakeMazeBox:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "maze_box.png"), "MenuText": "迷路のからくり箱作成",
                "ToolTip": "迷路を解かないと開かない、筒形のからくり箱を作ります。番号を変えると、毎回違う迷路になります。中にお菓子や手紙を入れて遊べます"}

    def Activated(self):
        dlg = MazeBoxDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("迷路のからくり箱作成", "Maze Puzzle Box"), "MazeBox", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeMazeBox", Tool_MakeMazeBox())

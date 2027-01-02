# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeJungleGym.py
"""ジャングルジム。四角・段々・ドーム・球。パイプの交わる所は、金具の玉"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PlayKit as Play
import Core.RoadKit as Road
from Core.MakeKit import t, vec

CUBE, STEP, DOME, GLOBE = range(4)
PIPES = (27.2, 34.0, 42.7)


def levels(v):
    """四角と段々の、マス目ごとの段の数 {(i, j): 段}"""
    nx, ny, nz = v["nx"], v["ny"], v["nz"]
    if v["kind"] == CUBE:
        return {(i, j): nz for i in range(nx) for j in range(ny)}
    return {(i, j): min(nz, 1 + min(i, j, nx - 1 - i, ny - 1 - j)) for i in range(nx) for j in range(ny)}


def frame(v):
    """四角と段々の、節と棒: (節の集まり, 棒の集まり)。整数の目盛り"""
    nodes, bars = set(), set()
    for (i, j), n in levels(v).items():
        for k in range(n):
            corner = [(i + a, j + b, k + c) for a, b, c in ((0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0), (0, 0, 1), (1, 0, 1), (0, 1, 1), (1, 1, 1))]
            nodes.update(corner)
            for a in corner:
                for axis in range(3):
                    b = tuple(a[q] + (q == axis) for q in range(3))
                    if b in corner and not (axis < 2 and a[2] == 0):           # 地面の高さの横棒は付けない
                        bars.add((a, b))
    return nodes, bars


def rings(v):
    """ドームと球の、横の輪: [(高さの角度, 半径, z), ...]"""
    R, n = v["R"], v["rings"]
    if v["kind"] == DOME:
        return [(a, R * math.cos(a), R * math.sin(a)) for a in (math.pi / 2 * i / (n + 1) for i in range(1, n + 1))]
    lift = R + 350
    return [(a, R * math.cos(a), lift + R * math.sin(a)) for a in (-math.pi / 2 + math.pi * i / (n + 1) for i in range(1, n + 1))]


def build(v, step=None):
    d, color = v["d"], Play.PAINTS[v["paint"]]
    posts = []
    if v["kind"] in (CUBE, STEP):
        c, mx, my = v["cell"], v["nx"] * v["cell"] / 2, v["ny"] * v["cell"] / 2
        nodes, bars = frame(v)

        def _at(p):
            return (p[0] * c - mx, p[1] * c - my, p[2] * c)
        pipes = [Play.pipe(_at(a), _at(b), d) for a, b in sorted(bars)]
        feet = sorted(p for p in nodes if p[2] == 0)
        pipes += [Play.pipe((*_at(p)[:2], -300), _at(p), d) for p in feet]
        joints = [Play.ball(_at(p), 1.5 * d) for p in sorted(nodes) if p[2] > 0]
        posts = [(*_at(p)[:2], d) for p in feet]
    else:
        R, n = v["R"], v["ribs"]
        pipes, joints = [], []
        lift = 0.0 if v["kind"] == DOME else R + 350
        a0, a1 = (0, 90) if v["kind"] == DOME else (-90, 90)
        for i in range(n):                           # たての骨（弓形）
            turn = 360.0 * i / n
            one = Play.arc_pipe(R, d, a0, a1)
            one.rotate(vec(0, 0, 0), vec(0, 0, 1), turn)
            pipes.append(one.translated(vec(0, 0, lift)))
            q = math.radians(turn)
            if v["kind"] == DOME:
                pipes.append(Play.pipe((R * math.cos(q), R * math.sin(q), -300), (R * math.cos(q), R * math.sin(q), 0), d))
                posts.append((R * math.cos(q), R * math.sin(q), d))
            joints += [Play.ball((r * math.cos(q), r * math.sin(q), z), 1.5 * d) for _a, r, z in rings(v)]
        pipes += [Part.makeTorus(r, d / 2, vec(0, 0, z), vec(0, 0, 1)) for _a, r, z in rings(v)]
        joints.append(Play.ball((0, 0, lift + R), 2.2 * d + 40))
        if v["kind"] == GLOBE:                       # まん中の柱と、下の台
            pipes.append(Play.pipe((0, 0, Play.DEEP), (0, 0, lift + R), 101.6))
            posts.append((0, 0, 101.6))
    rows = [("Play_Frame", t("パイプ", "Pipes"), Play.many(pipes), color), ("Play_Joint", t("つなぎの金具", "Joints"), Play.many(joints), Play.PAINTS[1] if v["paint"] != 1 else Play.PAINTS[2])]
    if v["foot"]:
        deep, wide = (350.0, min(220.0, 0.55 * v["cell"])) if v["kind"] in (CUBE, STEP) else (350.0, 300.0) if v["kind"] == DOME else (600.0, 800.0)
        rows.append(("Play_Base", t("基礎コンクリート", "Concrete footings"), Play.footings(posts, deep, wide), Road.DARK))
    size, fall = GymDialog.room(None, v)
    return Play.ground(rows, dict(v, foot=False), posts, size, fall)


class GymDialog(Play.PlayDialog):
    def __init__(self, parent=None):
        super(GymDialog, self).__init__(t("ジャングルジムを作る", "Jungle Gym"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("四角", "Box"), t("段々（ピラミッド）", "Stepped (pyramid)"), t("ドーム", "Dome"), t("球（グローブ）", "Globe")])
        self.spin_nx = self.whole(t("マスの数（横）:", "Cells across:"), 4, 1, 8)
        self.spin_ny = self.whole(t("マスの数（奥）:", "Cells deep:"), 3, 1, 8)
        self.spin_nz = self.whole(t("段の数:", "Levels:"), 4, 1, 7)
        self.spin_cell = self.spin(t("マスの大きさ:", "Cell size:"), 450, 250, 700, 10, decimals=0)
        self.spin_R = self.spin(t("半径（ドーム・球）:", "Radius (dome, globe):"), 1500, 700, 2500, 50, decimals=0)
        self.spin_ribs = self.whole(t("たての骨の数:", "Vertical ribs:"), 12, 6, 24)
        self.spin_rings = self.whole(t("横の輪の数:", "Horizontal rings:"), 3, 1, 8)
        self.combo_d = self.combo(t("パイプの太さ:", "Pipe diameter:"), [f"{d:g} mm" for d in PIPES], 1)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.tail(0)

    def pick(self, *_args):
        k = self.combo_kind.currentIndex()
        for box, x in zip((self.spin_nx, self.spin_ny, self.spin_nz, self.spin_R, self.spin_rings, self.spin_ribs), ((4, 3, 4, 1500, 3, 12), (7, 7, 4, 1500, 3, 12), (4, 3, 4, 1500, 3, 12), (4, 3, 4, 1000, 5, 10))[k]):
            box.setValue(x)
        self.refresh()

    def values(self):
        return dict(self.common(), kind=self.combo_kind.currentIndex(), nx=self.spin_nx.value(), ny=self.spin_ny.value(), nz=self.spin_nz.value(), cell=self.spin_cell.value(), R=self.spin_R.value(), ribs=self.spin_ribs.value(), rings=self.spin_rings.value(), d=PIPES[self.combo_d.currentIndex()])

    def refused(self, v):
        box = v["kind"] in (CUBE, STEP)
        for w in (self.spin_nx, self.spin_ny, self.spin_nz, self.spin_cell):
            w.setEnabled(box)
        for w in (self.spin_R, self.spin_ribs, self.spin_rings):
            w.setEnabled(not box)
        return ""

    def room(self, v):
        if v["kind"] in (CUBE, STEP):
            a, b = v["nx"] * v["cell"] / 2, v["ny"] * v["cell"] / 2
            return (-a, a, -b, b), max(levels(v).values()) * v["cell"]
        R = v["R"]
        return (-R, R, -R, R), R if v["kind"] == DOME else 2 * R + 350

    def notes(self, v):
        _size, fall = self.room(v)
        if v["kind"] in (CUBE, STEP):
            gap = v["cell"] - v["d"]
            _nodes, bars = frame(v)
            long_ = len(bars) * v["cell"]
        else:
            q = rings(v)
            a = [0.0] + [r[0] for r in q] if v["kind"] == DOME else [r[0] for r in q]
            high = min([v["R"] * (y - x) for x, y in zip(a, a[1:])] or [9999.0]) - v["d"]
            gap = min(high, 2 * math.pi * max(r[1] for r in q) / v["ribs"] - v["d"])
            long_ = v["ribs"] * v["R"] * math.pi * (0.5 if v["kind"] == DOME else 1.0) + sum(2 * math.pi * r[1] for r in q)
        lines = ["<b>" + t(f"いちばん上の高さ {fall / 1000:.2f} m、パイプの長さ 約 {long_ / 1000:.0f} m", f"Top height {fall / 1000:.2f} m, about {long_ / 1000:.0f} m of pipe") + "</b>", t(f"広い所のすき間は {gap:.0f} mm です。", f"The main openings are {gap:.0f} mm.")]
        notes = []
        if 100 <= gap < 230:
            notes.append("<b>" + t("すき間が 10～23 cm だと、頭や体がはさまります。23 cm 以上に広げてください。", "Openings of 10 to 23 cm can trap a head or body. Make them 23 cm or larger.") + "</b>")
        if v["kind"] in (DOME, GLOBE):
            notes.append(t("上のほうは骨が集まって、すき間がせまくなります。頭がはさまらないか、確かめてください。", "The openings narrow toward the top where the ribs meet. Check that no head can get stuck."))
        if v["kind"] == GLOBE:
            notes.append(t("回る形は、振り落とされる事故があり、多くの公園でなくなりました。この模型は、回らない形です。", "Spinning globes caused accidents and were removed from many parks. This model does not spin."))
        return lines, notes

    def sketch(self, v):
        color, d = Play.PAINTS[v["paint"]], v["d"] * 1.1
        rows = []
        if v["kind"] in (CUBE, STEP):
            c, mx = v["cell"], v["nx"] * v["cell"] / 2
            tall = {}
            for (i, j), n in levels(v).items():
                tall[i] = max(tall.get(i, 0), n)
            seen = set()
            for i, n in tall.items():
                for k in range(1, n + 1):
                    rows.append(Play.stroke((i * c - mx, k * c), ((i + 1) * c - mx, k * c), d, color))
                for x in (i, i + 1):
                    for k in range(n):
                        if (x, k) not in seen:
                            seen.add((x, k))
                            rows.append(Play.stroke((x * c - mx, k * c), (x * c - mx, (k + 1) * c), d, color))
            return rows
        R, lift = v["R"], 0.0 if v["kind"] == DOME else v["R"] + 350
        if v["kind"] == GLOBE:
            rows.append(Play.stroke((0, 0), (0, lift + R), 101, (0.6, 0.62, 0.66)))
        a0 = 0.0 if v["kind"] == DOME else -math.pi / 2
        for i in range(v["ribs"]):
            q = math.cos(2 * math.pi * i / v["ribs"])
            pts = [(R * q * math.cos(a), lift + R * math.sin(a)) for a in (a0 + (math.pi / 2 - a0) * k / 16 for k in range(17))]
            rows += Play.strokes(pts, d, color)
        return rows + [Play.stroke((-r, z), (r, z), d, color) for _a, r, z in rings(v)]


class Tool_MakeJungleGym:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "jungle_gym.png"), "MenuText": "ジャングルジムを作る",
                "ToolTip": "公園のジャングルジムを作ります。四角・段々（ピラミッド）・ドーム・球の4種類。マスの大きさと段の数を決められ、頭がはさまるすき間がないか確かめます"}

    def Activated(self):
        Road.make(t("ジャングルジムを作る", "Jungle Gym"), "JungleGym", build, GymDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeJungleGym", Tool_MakeJungleGym())

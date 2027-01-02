# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeMonkeyBar.py
"""うんてい。まっすぐ・山形・太鼓はしご・輪。進む向きが x、幅の向きが y"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PlayKit as Play
import Core.RoadKit as Road
from Core.MakeKit import t, vec

PLAIN, ARCH, DRUM, RING = range(4)
RAIL, RUNG, POST = 48.6, 27.2, 60.5


def curve(v):
    """弓形の (半径, 中心の z, 端の角度（度、水平から）)。山形は柱の上、太鼓はしごは地面から"""
    half, rise = v["long"] / 2, v["rise"] if v["kind"] == ARCH else v["high"]
    R = (half * half + rise * rise) / (2 * rise)
    base = v["high"] if v["kind"] == ARCH else 0.0
    return R, base + rise - R, math.degrees(math.atan2(R - rise, half))


def rungs(v):
    """にぎる棒の位置 (x, z) と、実際の間隔"""
    if v["kind"] == PLAIN:
        n = max(2, int(round((v["long"] - 200) / v["pitch"])))
        step = (v["long"] - 200) / n
        return [(-v["long"] / 2 + 100 + step * i, v["high"]) for i in range(n + 1)], step
    R, cz, a0 = curve(v)
    lo = a0 + math.degrees((100 if v["kind"] == ARCH else 300) / R)
    n = max(2, int(round(math.radians(180 - 2 * lo) * R / v["pitch"])))
    spots = [math.radians(lo + (180 - 2 * lo) * i / n) for i in range(n + 1)]
    return [(R * math.cos(a), cz + R * math.sin(a)) for a in spots], math.radians(180 - 2 * lo) / n * R


def ring_count(v):
    return max(6, int(round(2 * math.pi * (v["R"] - v["wide"] / 2) / v["pitch"])))


def build(v, step=None):
    color, H, w, rows = Play.PAINTS[v["paint"]], v["high"], v["wide"] / 2, []
    frame, steps, posts = [], [], []
    if v["kind"] == RING:
        R, n = v["R"], ring_count(v)
        frame = [Part.makeTorus(r, RAIL / 2, vec(0, 0, H), vec(0, 0, 1)) for r in (R - w, R + w)]
        for i in range(n):
            c, s = math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)
            steps.append(Play.pipe(((R - w) * c, (R - w) * s, H), ((R + w) * c, (R + w) * s, H), RUNG))
        for i in range(v["legs"]):
            a = 2 * math.pi * (round(n * i / v["legs"]) + 0.5) / n
            for r in (R - w, R + w):
                posts.append((r * math.cos(a), r * math.sin(a), POST))
                frame.append(Play.pipe((*posts[-1][:2], Play.DEEP), (*posts[-1][:2], H), POST))
    else:
        spots, _gap = rungs(v)
        steps = [Play.pipe((x, -w, z), (x, w, z), RUNG) for x, z in spots]
        L = v["long"] / 2
        if v["kind"] == PLAIN:
            frame = [Play.pipe((-L, y, H), (L, y, H), RAIL) for y in (-w, w)]
        else:
            R, cz, a0 = curve(v)
            for y in (-w, w):
                frame.append(Play.arc_pipe(R, RAIL, a0, 180 - a0).translated(vec(0, y, cz)))
        if v["kind"] == DRUM:
            posts = [(x, y, RAIL) for x in (-L, L) for y in (-w, w)]
            frame += [Play.pipe((x, y, Play.DEEP), (x, y, 0), RAIL) for x, y, _d in posts] + [Play.ball((x, y, 0), RAIL) for x, y, _d in posts]
        else:
            posts = [(x, y, POST) for x in (-L, L) for y in (-w, w)]
            frame += [Play.pipe((x, y, Play.DEEP), (x, y, H), POST) for x, y, _d in posts] + [Play.ball((x, y, H), POST * 1.15) for x, y, _d in posts]
            steps += [Play.pipe((x, -w, z), (x, w, z), 34) for x in (-L, L) for z in ladder(H)]                                       # 両端の、登るはしご
    rows = [("Play_Frame", t("柱と枠", "Frame"), Play.many(frame), color), ("Monkey_Rung", t("にぎる棒", "Rungs"), Play.many(steps), Play.PAINTS[1] if v["paint"] != 1 else Play.PAINTS[2])]
    return Play.ground(rows, v, posts, *MonkeyDialog.room(None, v), wide=300.0)


def ladder(H):
    """両端のはしごの段の高さ。体の通る 23 cm 以上のすき間を空ける"""
    n = max(1, int((H - 300) // 320))
    return [300 + 320 * i for i in range(n) if 300 + 320 * i < H - 290]


class MonkeyDialog(Play.PlayDialog):
    def __init__(self, parent=None):
        super(MonkeyDialog, self).__init__(t("うんていを作る", "Monkey Bars"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("まっすぐ", "Straight"), t("山形", "Arched"), t("太鼓はしご", "Arch ladder (from the ground)"), t("輪の形", "Ring")])
        self.spin_long = self.spin(t("長さ:", "Length:"), 3500, 1500, 8000, 100, decimals=0)
        self.spin_high = self.spin(t("高さ:", "Height:"), 1900, 1000, 2600, 50, decimals=0)
        self.spin_wide = self.spin(t("幅:", "Width:"), 600, 400, 1000, 50, decimals=0)
        self.spin_pitch = self.spin(t("棒の間隔:", "Rung spacing:"), 300, 200, 500, 10, decimals=0)
        self.spin_rise = self.spin(t("山の高さ（山形）:", "Arch rise (arched):"), 400, 100, 900, 50, decimals=0)
        self.spin_R = self.spin(t("輪の半径（まん中の線）:", "Ring radius (center line):"), 1500, 900, 3000, 50, decimals=0)
        self.spin_legs = self.whole(t("柱の組の数（輪の形）:", "Pairs of posts (ring):"), 4, 3, 8)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.tail(2)

    def pick(self, *_args):
        k = self.combo_kind.currentIndex()
        self.spin_long.setValue((3500, 4500, 3200, 3500)[k])
        self.spin_high.setValue((1900, 1800, 1400, 2000)[k])
        self.refresh()

    def values(self):
        return dict(self.common(), kind=self.combo_kind.currentIndex(), long=self.spin_long.value(), high=self.spin_high.value(), wide=self.spin_wide.value(), pitch=self.spin_pitch.value(), rise=self.spin_rise.value(), R=self.spin_R.value(), legs=self.spin_legs.value())

    def refused(self, v):
        k = v["kind"]
        self.spin_long.setEnabled(k != RING)
        self.spin_rise.setEnabled(k == ARCH)
        self.spin_R.setEnabled(k == RING)
        self.spin_legs.setEnabled(k == RING)
        if k == DRUM and v["high"] > 0.5 * v["long"]:
            return t("太鼓はしごの高さは、長さの半分までにしてください。", "An arch ladder can be at most half as high as it is long.")
        if k == ARCH and v["rise"] > 0.5 * v["long"]:
            return t("山が高すぎます。低くするか、長くしてください。", "The arch is too high. Lower it or make it longer.")
        return ""

    def top(self, v):
        return v["high"] + (v["rise"] if v["kind"] == ARCH else 0.0)

    def room(self, v):
        if v["kind"] == RING:
            r = v["R"] + v["wide"] / 2 + 30
            return (-r, r, -r, r), v["high"]
        return (-v["long"] / 2 - 30, v["long"] / 2 + 30, -v["wide"] / 2 - 30, v["wide"] / 2 + 30), MonkeyDialog.top(self, v)

    def notes(self, v):
        if v["kind"] == RING:
            n = ring_count(v)
            gap = 2 * math.pi * (v["R"] - v["wide"] / 2) / n - RUNG
        else:
            spots, step = rungs(v)
            n, gap = len(spots), step - RUNG
        lines = ["<b>" + t(f"にぎる棒 {n} 本、棒のすき間 {gap:.0f} mm", f"{n} rungs with {gap:.0f} mm gaps") + "</b>", t(f"いちばん高い所は {self.top(v) / 1000:.2f} m です。", f"The highest point is {self.top(v) / 1000:.2f} m.")]
        notes = []
        if gap < 230:
            notes.append("<b>" + t("棒のすき間が 23 cm より小さいと、頭や体がはさまります。間隔を広げてください。", "Gaps under 23 cm can trap a head or body. Increase the spacing.") + "</b>")
        if v["kind"] in (PLAIN, ARCH, RING) and v["high"] > 2100:
            notes.append(t("低学年には高すぎます。手をのばして届く 1.8～2.0 m が目安です。", "Too high for younger children. 1.8 to 2.0 m within arm's reach is typical."))
        if v["kind"] != DRUM:
            notes.append(t("上に乗って歩くと危険です。", "Walking on top is dangerous."))
        return lines, notes

    def sketch(self, v):
        color, H, rows = Play.PAINTS[v["paint"]], v["high"], []
        dot = Play.PAINTS[1] if v["paint"] != 1 else Play.PAINTS[2]
        if v["kind"] == RING:
            r = v["R"] + v["wide"] / 2
            rows += [Play.stroke((r * math.cos(math.pi * i / 4), 0), (r * math.cos(math.pi * i / 4), H), POST, color) for i in range(5)] + [Play.stroke((-r, H), (r, H), 60, color)]
            n = ring_count(v)
            return rows + [(Kit.circle(r * math.cos(2 * math.pi * i / n), H, 22, 12), dot) for i in range(n // 2 + 1)]
        L = v["long"] / 2
        if v["kind"] != DRUM:
            rows += [Play.stroke((x, 0), (x, H), POST, color) for x in (-L, L)] + [(Kit.circle(x, z, 20, 12), dot) for x in (-L, L) for z in ladder(H)]
        if v["kind"] == PLAIN:
            rows.append(Play.stroke((-L, H), (L, H), RAIL, color))
        else:
            R, cz, a0 = curve(v)
            rows += Play.strokes([(R * math.cos(a), cz + R * math.sin(a)) for a in (math.radians(a0 + (180 - 2 * a0) * i / 40) for i in range(41))], RAIL, color)
        return rows + [(Kit.circle(x, z, 20, 12), dot) for x, z in rungs(v)[0]]


class Tool_MakeMonkeyBar:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "monkey_bar.png"), "MenuText": "うんていを作る",
                "ToolTip": "公園のうんていを作ります。まっすぐ・山形・太鼓はしご・輪の4種類。長さと高さ、棒の間隔を決められ、頭がはさまるすき間がないか確かめます"}

    def Activated(self):
        Road.make(t("うんていを作る", "Monkey Bars"), "MonkeyBar", build, MonkeyDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeMonkeyBar", Tool_MakeMonkeyBar())

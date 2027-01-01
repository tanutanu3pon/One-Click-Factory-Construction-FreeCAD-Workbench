# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakePillowBlock.py
"""玉軸受（ベアリング）を入れる軸受台を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

SOLID, SPLIT, FLANGE = range(3)
# (名前, 内径, 外径, 幅)
BEARINGS = (("623", 3, 10, 4), ("625", 5, 16, 5), ("688", 8, 16, 5), ("608", 8, 22, 7), ("6000", 10, 26, 8), ("6001", 12, 28, 8), ("6200", 10, 30, 9), ("6201", 12, 32, 10), ("6202", 15, 35, 11), ("6003", 17, 35, 10),
            ("6004", 20, 42, 12), ("6204", 20, 47, 14), ("6205", 25, 52, 15))
BOLTS = ((3.0, 3.4, 6.2), (4.0, 4.5, 8.0), (5.0, 5.5, 9.6), (6.0, 6.6, 11.5), (8.0, 9.0, 14.5))                  # 呼び, 通し穴, 頭の座ぐり
COLORS = ((0.28, 0.45, 0.62), (0.90, 0.60, 0.22))


def plan(v):
    p = dict(v)
    if v["bearing"] < len(BEARINGS):
        _name, p["d"], p["D"], p["B"] = BEARINGS[v["bearing"]]
    p["size"], p["free"], p["head"] = BOLTS[v["bolt"]]
    p["pocket"] = (p["D"] + v["play"]) / 2
    lip = max(1.2, p["D"] * 0.06)                    # 軸受の外側の輪だけに当たる、奥のつば
    p["eye"] = p["D"] / 2 - lip
    p["r"] = p["pocket"] + v["wall"]
    p["back"] = 2.5                                  # 奥のつばの厚さ
    p["deep"] = p["B"] + p["back"] * (2 if v["type"] == SPLIT else 1) + 0.2
    p["foot"] = max(6.0, 0.9 * v["wall"] + 2)
    p["gap"] = 1.0                                   # 上下に割った間。締めると軸受を押さえる
    side = p["head"] + 3
    p["ear"] = p["pocket"] + 1.5 + p["free"] / 2     # 上下をとめるねじの位置
    body = max(p["r"], p["ear"] + p["head"] / 2 + 1.5) if v["type"] == SPLIT else p["r"]
    p["half"] = body                                 # 本体の半分の幅
    p["bolt_x"] = body + side / 2
    p["wide"] = 2 * (body + side)
    p["thick"] = max(p["deep"], p["head"] + 3)
    p["square"] = 2 * max(p["r"] + 1, (p["pocket"] + p["head"] / 2 + 1.5) / math.sqrt(2) + p["head"] / 2 + 1.5)
    return p


def along(r, y0, y1, z):
    """前後（y）を向いた円柱"""
    return Part.makeCylinder(r, y1 - y0, vec(0, y0, z), vec(0, 1, 0))


def holes(p):
    """軸受の入る穴。y = 0 が手前"""
    high, deep = p["high"], p["deep"]
    start = p["back"] if p["type"] == SPLIT else -1.0
    return [along(p["eye"], -1, deep + 2, high), along(p["pocket"], start, deep - p["back"], high)]


def foot(p):
    """足の穴は、長穴（左右に少し動かせる）"""
    y = p["deep"] / 2
    tools = []
    for s in (-1, 1):
        x, r, more = s * p["bolt_x"], p["free"] / 2, 1.0
        for dx in (-more, more):
            tools.append(Part.makeCylinder(r, p["foot"] + 2, vec(x + dx, y, -1)))
        tools.append(Part.makeBox(2 * more, 2 * r, p["foot"] + 2, vec(x - more, y - r, -1)))
    return tools


def pillow(p):
    high, deep, r = p["high"], p["deep"], p["r"]
    y0 = (deep - p["thick"]) / 2
    base = Kit.slab(-p["wide"] / 2, y0, p["wide"], p["thick"], p["foot"], 3)
    if p["type"] == SOLID:
        body = Kit.join(base, [Part.makeBox(2 * r, deep, high, vec(-r, 0, 0)), along(r, 0, deep, high)])
        return [("PillowBlock", t("軸受台", "Pillow block"), Kit.carve(body, holes(p) + foot(p)), COLORS[0])]
    w, ear = p["half"], p["ear"]
    cap_h = max(0.35 * p["D"], p["size"] * 1.2)      # 上の押さえの、耳の高さ
    low = Kit.join(base, [Part.makeBox(2 * w, deep, high - p["gap"] / 2, vec(-w, 0, 0))])
    down = min(high - 2.0, max(10.0, 3 * p["size"]))
    tap = [Part.makeCylinder(p["size"] / 2 - 0.15 * p["size"] / 2, down, vec(s * ear, deep / 2, high - down + 1)) for s in (-1, 1)]
    low = Kit.carve(low, holes(p) + foot(p) + tap)
    half = along(r, 0, deep, high).common(Part.makeBox(2 * r + 2, deep + 2, r + 2, vec(-r - 1, -1, high + p["gap"] / 2)))
    cap = Kit.join(Part.makeBox(2 * w, deep, cap_h, vec(-w, 0, high + p["gap"] / 2)), [half])
    top = high + p["gap"] / 2 + cap_h
    tools = [Part.makeCylinder(p["free"] / 2, 2 * r + cap_h, vec(s * ear, deep / 2, high - 1)) for s in (-1, 1)]
    tools += [Part.makeCylinder(p["head"] / 2, r + 5, vec(s * ear, deep / 2, top)) for s in (-1, 1)]
    cap = Kit.carve(cap, holes(p) + tools)
    return [("PillowBlock_Base", t("軸受台（下）", "Pillow block (base)"), low, COLORS[0]), ("PillowBlock_Cap", t("上の押さえ", "Cap"), cap, COLORS[1])]


def flange(p):
    """板に取り付ける角形。寝かせて作る"""
    size, high = p["square"], p["foot"]
    body = Kit.join(Kit.slab(-size / 2, -size / 2, size, size, high, 4), [Part.makeCylinder(p["r"], max(p["deep"], high))])
    at = size / 2 - p["head"] / 2 - 1.5
    tools = [Part.makeCylinder(p["eye"], p["deep"] + 2, vec(0, 0, -1)), Part.makeCylinder(p["pocket"], max(p["deep"], high) + 1, vec(0, 0, p["back"]))]
    tools += [Part.makeCylinder(p["free"] / 2, high + 2, vec(x, y, -1)) for x in (-at, at) for y in (-at, at)]
    return [("FlangeBlock", t("軸受台（板に付ける角形）", "Flange block"), Kit.carve(body, tools), COLORS[0])]


def build(p, step=None):
    if p["type"] == FLANGE:
        return flange(p)
    out = pillow(p)
    if p["type"] == SPLIT and not p["set"]:
        cap = out[1][2]
        cap.translate(vec(0, p["thick"] + 8, -p["high"] - p["gap"] / 2))
    return out


class PillowBlockDialog(Kit.KitDialog):
    PICTURE = (440, 320)

    def __init__(self, parent=None):
        super(PillowBlockDialog, self).__init__(t("軸受台作成", "Bearing Block"), parent)
        self.combo_type = self.combo(t("形:", "Shape:"), [t("一体形（横から軸受を入れる）", "One-piece (bearing goes in from the side)"), t("上下に割れる形（ねじで締める）", "Split (bolted cap)"), t("板に付ける角形", "Square flange")], 1)
        self.combo_bearing = self.combo(t("軸受の型番:", "Bearing:"), [f"{n}（{d} × {D} × {b} mm）" for n, d, D, b in BEARINGS] + [t("自分で決める", "Custom")], 3)
        self.spin_d = self.spin(t("軸受の内径:", "Bearing bore:"), 8, 3, 60, 1)
        self.spin_D = self.spin(t("軸受の外径:", "Bearing outer diameter:"), 22, 8, 120, 1)
        self.spin_B = self.spin(t("軸受の幅:", "Bearing width:"), 7, 2, 40, 1)
        self.spin_high = self.spin(t("底から軸の中心まで:", "Shaft height above the base:"), 25, 8, 200, 1)
        self.spin_wall = self.spin(t("軸受のまわりの厚さ:", "Wall around the bearing:"), 5, 2.5, 25, 0.5)
        self.combo_bolt = self.combo(t("ねじ:", "Screw:"), ["M3", "M4", "M5", "M6", "M8"], 1)
        self.spin_play = self.spin(t("軸受と穴のすき間（直径で）:", "Bearing fit clearance (diameter):"), 0.1, -0.2, 0.6, 0.05, decimals=2)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"type": self.combo_type.currentIndex(), "bearing": self.combo_bearing.currentIndex(), "d": self.spin_d.value(), "D": self.spin_D.value(), "B": self.spin_B.value(), "high": self.spin_high.value(),
                "wall": self.spin_wall.value(), "bolt": self.combo_bolt.currentIndex(), "play": self.spin_play.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        own = v["bearing"] >= len(BEARINGS)
        for box in (self.spin_d, self.spin_D, self.spin_B):
            box.setEnabled(own)
        self.spin_high.setEnabled(v["type"] != FLANGE)
        self.chk_set.setEnabled(v["type"] == SPLIT)
        p = plan(v)
        notes, good = [], True
        if v["type"] == FLANGE:
            at = p["square"] - p["head"] - 3
            lines = ["<b>" + t(f"大きさ {p['square']:.1f} mm 角・厚さ {max(p['deep'], p['foot']):.1f} mm", f"{p['square']:.1f} mm square, {max(p['deep'], p['foot']):.1f} mm thick") + "</b>", t(f"取り付け穴の間隔 {at:.1f} mm", f"Hole spacing {at:.1f} mm")]
        else:
            lines = ["<b>" + t(f"幅 {p['wide']:.1f} × 奥行き {p['thick']:.1f} mm", f"Width {p['wide']:.1f} x depth {p['thick']:.1f} mm") + "</b>", t(f"取り付け穴の間隔 {2 * p['bolt_x']:.1f} mm", f"Hole spacing {2 * p['bolt_x']:.1f} mm")]
            least = p["pocket"] + 3
            if v["high"] < least:
                notes.append(t(f"軸の中心が低すぎます。{math.ceil(least)} mm 以上にしてください。", f"The shaft is too low. Use {math.ceil(least)} mm or more."))
                good = False
        if v["type"] == SPLIT and (p["deep"] < p["free"] + 3 or p["ear"] - p["head"] / 2 < 0.36 * p["D"] + 1.5):
            notes.append(t("この軸受には、ねじが太すぎます。細いねじを選んでください。", "The screws are too thick for this bearing. Choose thinner ones."))
            good = False
        if p["d"] >= p["D"] - 4:
            notes.append(t("軸受の内径と外径が近すぎます。", "The bearing bore and outer diameter are too close."))
            good = False
        notes.append(t("軸受は、買った物を入れてください。樹脂の台は熱に弱いので、速く回す所や重い物には向きません。", "Use a purchased bearing. Plastic housings soften with heat, so avoid high speed and heavy loads."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        dark, orange = tuple(int(c * 255) for c in COLORS[0]), tuple(int(c * 255) for c in COLORS[1])

        def _ring(x, y, r, a=0.0, b=360.0):
            return [(x + r * math.cos(math.radians(a + (b - a) * i / 36)), y + r * math.sin(math.radians(a + (b - a) * i / 36))) for i in range(37)]

        def _box(x0, y0, x1, y1):
            return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        r = p["r"]
        if p["type"] == FLANGE:
            s, z = p["square"] / 2, 0.0
            place, _k = Kit.fit([(-s, -s), (s, s)], width, height)
            Kit.polygon(painter, place, _box(-s, -s, s, s), dark)
            at = s - p["head"] / 2 - 1.5
            for x in (-at, at):
                for y in (-at, at):
                    Kit.polygon(painter, place, _ring(x, y, p["free"] / 2), (255, 255, 255))
            Kit.polygon(painter, place, _ring(0, 0, r), dark)
        else:
            z = p["high"]
            place, _k = Kit.fit([(-p["wide"] / 2, 0), (p["wide"] / 2, z + r)], width, height)
            Kit.polygon(painter, place, _box(-p["wide"] / 2, 0, p["wide"] / 2, p["foot"]), dark)
            if p["type"] == SOLID:
                Kit.polygon(painter, place, [(-r, 0), (r, 0)] + _ring(0, z, r, 0, 180), dark)
            else:
                w = p["half"]
                Kit.polygon(painter, place, _box(-w, 0, w, z - p["gap"] / 2), dark)
                Kit.polygon(painter, place, _ring(0, z + p["gap"] / 2, r, 0, 180), orange)
                Kit.polygon(painter, place, _box(-w, z + p["gap"] / 2, w, z + max(0.35 * p["D"], p["size"] * 1.2)), orange)
        Kit.polygon(painter, place, _ring(0, z, p["D"] / 2), (214, 218, 224))
        Kit.polygon(painter, place, _ring(0, z, p["d"] / 2 + 0.3 * (p["D"] - p["d"]) / 2), (190, 196, 204))
        Kit.polygon(painter, place, _ring(0, z, p["d"] / 2), (255, 255, 255))


class Tool_MakePillowBlock:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pillow_block.png"), "MenuText": "軸受台作成",
                "ToolTip": "玉軸受（ベアリング）を入れて軸を支える台を作ります。608 や 6000 番台の型番を選ぶだけで寸法が入り、一体形・上下に割れる形・板に付ける角形から選べます"}

    def Activated(self):
        dlg = PillowBlockDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("軸受台作成", "Bearing Block"), "PillowBlock", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePillowBlock", Tool_MakePillowBlock())

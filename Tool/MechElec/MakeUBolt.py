# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeUBolt.py
"""Uボルト。丸い物用・角形・V形。ねじ山付きのナットと当て板も作れる。足は下（-z）へ伸び、足の先が z = 0"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec
import Tool.MechElec.MakeBoltNut as BoltNut
from Tool.MechElec.MakeBoltNut import SIZES, ridge

ROUND, SQUARE, VEE = range(3)
STEEL, GOLD, PLATE = (0.74, 0.76, 0.80), (0.86, 0.72, 0.38), (0.55, 0.60, 0.68)


def kind_names():
    return [t("丸形（パイプ用）", "Round (for pipes)"), t("角形（角パイプ・角材用）", "Square (for square tube)"), t("V形（太さのちがう丸棒用）", "V-shaped (for various round bars)")]


def plan(v):
    p = dict(v)
    p["d"], p["P"] = SIZES[v["size"]][:2]
    p["half"] = (v["inner"] + p["d"]) / 2            # 中心から、足の中心まで
    p["bend"] = max(1.5 * p["d"], 4.0)               # 角の曲がりの半径（棒の中心）
    p["rise"] = {ROUND: p["half"], SQUARE: p["bend"], VEE: p["half"]}[v["kind"]]                             # 足の上の端から、棒の中心のてっぺんまで
    p["leg"] = v["long"] - p["rise"]                                      # まっすぐな足の長さ
    p["stack"] = SIZES[v["size"]][4] * (2 if v["nuts"] == 4 and v["sheet"] else 1 if v["nuts"] else 0) + v["sheet"]                # ナットと当て板を重ねた厚さ
    p["gap"] = max(0.0, min(0.3 * v["thread"], v["thread"] - p["P"] - p["stack"]))                       # 足の先から、いちばん下のナットまで。上のナットが、ねじのない所にかからないようにする
    return p


def spine(p):
    """足の上の端から端までの、棒の中心線: [("line"/"arc", ...)]。x が横、z が上"""
    a, h, b = p["half"], p["leg"], p["bend"]
    c = b * (1 - math.sqrt(0.5))
    if p["kind"] == ROUND:
        return [("line", (-a, h)), ("arc", (0, h + a), (a, h))]
    if p["kind"] == SQUARE:
        return [("line", (-a, h)), ("arc", (-a + c, h + b - c), (-a + b, h + b)), ("line", (a - b, h + b)), ("arc", (a - c, h + b - c), (a, h))]
    # V形: 45度の斜めの棒を、3つの丸みでつなぐ
    q = b * math.tan(math.radians(22.5))             # 角から、丸みの始まりまで
    e = math.sqrt(0.5)
    top = h + a                                      # 2本の斜めの線が交わる所（丸める前）
    w = b * math.tan(math.radians(45)) * e
    return [("line", (-a, h - q)), ("arc", (-a + b * (1 - math.cos(math.radians(22.5))), h - q + b * math.sin(math.radians(22.5))), (-a + q * e, h + q * e)), ("line", (-w, top - w)), ("arc", (0, top - b * (math.sqrt(2) - 1)), (w, top - w)), ("line", (a - q * e, h + q * e)),
            ("arc", (a - b * (1 - math.cos(math.radians(22.5))), h - q + b * math.sin(math.radians(22.5))), (a, h - q))]


def center(a, m, b):
    """(x, z) の3点を通る円の中心"""
    ax, az, bx, bz = m[0] - a[0], m[1] - a[1], b[0] - a[0], b[1] - a[1]
    d = 2 * (ax * bz - az * bx)
    p, q = ax * ax + az * az, bx * bx + bz * bz
    return vec(a[0] + (bz * p - az * q) / d, 0, a[1] + (ax * q - bx * p) / d)


def bar(p):
    """ねじのない、曲げた棒"""
    r, parts = p["d"] / 2, []
    path = spine(p)
    now = path[0][1]
    for s in path[1:]:
        a, b = vec(now[0], 0, now[1]), vec(s[-1][0], 0, s[-1][1])
        if s[0] == "line":
            if (b - a).Length > 1e-6:
                parts.append(Part.makeCylinder(r, (b - a).Length, a, b - a))
        else:
            c = center(now, s[1], s[-1])
            way = (a - c).cross(vec(0, 1, 0))
            turn = math.degrees(math.atan2((a - c).cross(b - c).dot(vec(0, 1, 0)), (a - c).dot(b - c)))
            turn = turn if turn > 1e-6 else turn + 360                               # 上を通る側へ回す
            piece = Part.Face(Part.Wire([Part.makeCircle(r, a, way)])).revolve(c, vec(0, 1, 0), turn)
            if piece.Volume < 0:
                piece.reverse()
            parts.append(piece)
        now = s[-1]
    low = path[0][1][1]
    core = r - 0.6134 * p["P"] if p["real"] else r
    cut = min(p["thread"], low - 1)
    tip = min(0.6134 * p["P"], 0.2 * cut)            # 足の先。1本だけ作り、左右に写す
    leg = Kit.join(Part.makeCylinder(core, cut - tip + 0.5, vec(0, 0, tip)), [Part.makeCone(core - tip * 0.9, core, tip)])
    if p["real"]:                                    # 山は、太い軸の手前で終わらせる。山の先と太い軸は同じ太さなので、食い込ませると、合わせる計算に1本30秒かかる
        leg = Kit.join(leg, [ridge(core, 0.6134 * p["P"], p["P"], 0.5 * p["P"], cut - 0.55 * p["P"], True)])
    for s in (-1, 1):
        x = vec(s * p["half"], 0, 0)
        parts += [Part.makeCylinder(r, low - cut, x + vec(0, 0, cut)), leg.translated(x)]
    return Kit.join(parts[0], parts[1:])


def build(v, step=None):
    p = plan(v)
    d = p["d"]
    out = [("UBolt", t(f"Uボルト M{d}", f"U-bolt M{d}"), bar(p), STEEL)]
    if step:
        step(50)
    m = SIZES[v["size"]][4]
    gap = p["gap"]
    if p["nuts"]:
        gap = math.floor(gap / p["P"] + 1e-6) * p["P"]                         # 足のねじ山と、ナットのねじ山の位置をそろえる
        one = BoltNut.nut({"d": d, "P": p["P"], "m": m, "s": SIZES[v["size"]][2], "play": p["play"], "real": p["real"]})
        rows = [gap] + ([gap + m + p["sheet"]] if p["nuts"] == 4 and p["sheet"] else [])
        high = one.copy()                            # 上のナットは、進んだ分だけ回すと、ねじ山が合う
        high.rotate(vec(0, 0, 0), vec(0, 0, 1), 360.0 * (m + p["sheet"]) / p["P"])
        out += [("UBolt_Nut", t(f"ナット M{d}", f"Nut M{d}"), nut.translated(vec(s * p["half"], 0, z)), GOLD) for s in (-1, 1) for z, nut in zip(rows, (one, high))]
    if p["sheet"] > 0:
        wide, long_ = 3.0 * d, 2 * p["half"] + 3.5 * d
        plate = Kit.slab(-long_ / 2, -wide / 2, long_, wide, p["sheet"], 0.5 * d)
        plate = Kit.carve(plate, [Part.makeCylinder(d / 2 + 0.5, p["sheet"] + 2, vec(s * p["half"], 0, -1)) for s in (-1, 1)])
        plate.translate(vec(0, 0, gap + (m if p["nuts"] else 0)))
        out.append(("UBolt_Plate", t("当て板", "Plate"), plate, PLATE))
    return out


def straight(p):
    """曲げる前の、まっすぐな棒の長さ"""
    a, b = p["half"], p["bend"]
    return {ROUND: math.pi * a + 2 * p["leg"], SQUARE: math.pi * b + 2 * (a - b) + 2 * p["leg"], VEE: 2 * math.sqrt(2) * a + 2 * p["leg"] - b * (4 * math.tan(math.radians(22.5)) + 2 - math.pi)}[p["kind"]]


class UBoltDialog(Kit.KitDialog):
    PICTURE = (380, 380)

    def __init__(self, parent=None):
        super(UBoltDialog, self).__init__(t("Uボルト作成", "U-Bolts"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), kind_names())
        self.combo_size = self.combo(t("ねじの太さ:", "Thread size:"), [f"M{s[0]}（P {s[1]:g}）" for s in SIZES], 1)
        self.spin_inner = self.spin(t("内側の幅（はさむ物の太さ）:", "Inside width (size of the item):"), 36, 8, 1000, 1)
        self.spin_long = self.spin(t("全体の高さ（足の先から、内側の上まで）:", "Height (leg tip to the inside top):"), 60, 15, 1500, 5)
        self.spin_thread = self.spin(t("ねじを切る長さ:", "Thread length:"), 25, 6, 500, 5)
        self.combo_nuts = self.combo(t("ナット:", "Nuts:"), [t("なし", "None"), t("2個", "Two"), t("4個（当て板を両側からはさむ）", "Four (both sides of the plate)")], 1)
        self.spin_sheet = self.spin(t("当て板の厚さ（0 = なし）:", "Plate thickness (0 = none):"), 4, 0, 40, 1)
        self.chk_real = self.check(t("ねじ山を作る（外すと、ただの丸い棒と穴）", "Model real threads (off = plain rod and hole)"), True)
        self.spin_play = self.spin(t("ねじのすき間（直径で。印刷して合わせるとき 0.4）:", "Thread clearance (diameter, 0.4 for printed parts):"), 0.2, 0, 1.2, 0.05, decimals=2)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "size": self.combo_size.currentIndex(), "inner": self.spin_inner.value(), "long": self.spin_long.value() + SIZES[self.combo_size.currentIndex()][0] / 2, "thread": self.spin_thread.value(), "nuts": (0, 2, 4)[self.combo_nuts.currentIndex()],
                "sheet": self.spin_sheet.value(), "real": self.chk_real.isChecked(), "play": self.spin_play.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        good, notes = True, []
        low = spine(p)[0][1][1]
        if low < p["thread"] + 1 or p["thread"] < 4 * p["P"]:
            notes.append(t("ねじを切る長さが、足のまっすぐな所に合いません。高さを増やすか、ねじの長さを変えてください（ピッチの4倍以上）。", "The thread does not fit the straight leg. Make it taller or change the thread length (at least 4 pitches)."))
            good = False
        if v["inner"] < 1.5 * p["d"] or v["kind"] != ROUND and p["half"] < p["bend"] + 1:
            notes.append(t("内側の幅がせますぎて、曲げられません。", "The inside width is too small to bend."))
            good = False
        if v["nuts"] and p["stack"] + p["P"] > p["thread"]:
            notes.append(t("ねじが短く、ナットと当て板が入りきりません。", "The thread is too short for the nuts and plate."))
        lines = ["<b>" + t(f"M{p['d']}、内側の幅 {v['inner']:g} mm、足の間隔 {2 * p['half']:g} mm", f"M{p['d']}, {v['inner']:g} mm inside, legs {2 * p['half']:g} mm apart") + "</b>",
                 t(f"曲げる前の、まっすぐな棒の長さ 約 {straight(p):.0f} mm", f"Straight bar before bending: about {straight(p):.0f} mm")]
        if v["kind"] == VEE:
            lines.append(t(f"直径 {v['inner'] * 0.45:.0f}～{v['inner'] * 0.95:.0f} mm くらいの丸い物を、ずれずに押さえます。", f"Centers round items of about {v['inner'] * 0.45:.0f} to {v['inner'] * 0.95:.0f} mm."))
        notes.append(t("樹脂で印刷した物は、力のかかる所には使えません。強さは計算していません。", "Printed plastic parts are not for loads. Strength is not calculated."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        d, a, path = p["d"], p["half"], spine(p)
        points = [(-a, 0), path[0][1]]
        for s in path[1:]:
            points += Kit.make_arc(points[-1], s[1], s[2], 10) if s[0] == "arc" else [s[1]]
        points.append((a, 0))
        top = max(z for _x, z in points) + d
        place, _k = Kit.fit([(-a - 2 * d, -d * 0.3), (a + 2 * d, top)], width, height)
        inner = p["inner"] / 2 * (0.94 if p["kind"] == ROUND else 0.7)
        if p["kind"] != SQUARE:
            z = top - d - d / 2 - (inner if p["kind"] == ROUND else inner * math.sqrt(2) - p["bend"] * (math.sqrt(2) - 1) + 0.2 * d)
            Kit.polygon(painter, place, Kit.circle(0, z, inner, 48), (214, 226, 238))
        else:
            q = 0.96 * p["inner"] / 2
            Kit.polygon(painter, place, Kit.box(-q, top - 1.6 * d - 2 * q, q, top - 1.6 * d), (214, 226, 238))
        Kit.polygon(painter, place, Kit.ribbon(points, d), (190, 196, 206))
        for s in (-1, 1):
            n = int(p["thread"] / p["P"])
            for i in range(n):
                Kit.polyline(painter, place, [(s * a - d / 2, i * p["P"]), (s * a + d / 2, (i + 0.5) * p["P"])], (110, 116, 126))
        z, m = p["gap"], SIZES[p["size"]][4]
        if p["nuts"]:
            for s in (-1, 1):
                Kit.polygon(painter, place, Kit.box(s * a - 0.9 * d, z, s * a + 0.9 * d, z + m), (226, 190, 104))
                if p["nuts"] == 4 and p["sheet"]:
                    Kit.polygon(painter, place, Kit.box(s * a - 0.9 * d, z + m + p["sheet"], s * a + 0.9 * d, z + 2 * m + p["sheet"]), (226, 190, 104))
        if p["sheet"]:
            z += m if p["nuts"] else 0
            Kit.polygon(painter, place, Kit.box(-a - 1.75 * d, z, a + 1.75 * d, z + p["sheet"]), (140, 153, 173))


class Tool_MakeUBolt:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "u_bolt.png"), "MenuText": "Uボルト作成",
                "ToolTip": "Uボルトを作ります。丸形・角形・V形の3種類で、M6～M24。本物のねじ山と、ナット・当て板も付けられ、曲げる前の棒の長さも出ます"}

    def Activated(self):
        dlg = UBoltDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("Uボルト作成", "U-Bolts"), "UBolt", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeUBolt", Tool_MakeUBolt())

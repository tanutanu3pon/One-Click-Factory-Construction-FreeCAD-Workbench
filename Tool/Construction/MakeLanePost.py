# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeLanePost.py
"""車線分離標（センターのオレンジのポール）・ゴムの縁石・道路鋲・チャッターバー。路面が z = 0、道の進む向きが y"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
import Core.RoadKit as Road
from Core.MakeKit import t, vec

POLE, CURB, STUD, BAR = range(4)
PAINTS = (Road.ORANGE, (0.10, 0.50, 0.30), (0.12, 0.35, 0.70), (0.93, 0.80, 0.12), (0.45, 0.30, 0.20))


def pole(H, base, z=0.0):
    """根元が広がったポール。z が台の上の高さ"""
    r = 40.0
    path = [("line", (0, z))]
    if base:
        R = base / 2
        path += [("line", (R, z)), ("line", (R, z + 12)), ("line", (R * 0.72, z + 38)), ("line", (r + 10, z + 42)), ("curve", [(r + 3, z + 60), (r, z + 90)])]
    else:
        path += [("line", (r + 12, z)), ("curve", [(r + 3, z + 25), (r, z + 60)])]
    path += [("line", (r, H - 22)), Lathe.bend((r - 22, H - 22), 22, 0, 90), ("line", (0, H))]
    return Lathe.turned(path)


def bands(H, z=0.0):
    """反射テープの下の高さ"""
    n = 2 if H - z < 600 else 3
    return [H - 75 - 60 - i * 110 for i in range(n) if H - 135 - i * 110 > z + 100]


def frustum(a, b, h, s, c=None):
    """上の細い台。下が a×b、上が s だけ内側"""
    c = s if c is None else c
    rows = [[vec(x * (a / 2 - p), y * (b / 2 - q), z) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for p, q, z in ((0, 0, 0), (s, c, h))]
    made = Part.makeLoft([Part.makePolygon(q + q[:1]) for q in rows], True, True)
    if made.Volume < 0:
        made.reverse()
    return made


def unit(v):
    """1か所分: [(名前, 表示名, 形, 色), ...]"""
    k, H, color = v["kind"], v["high"], PAINTS[v["paint"]]
    if k == POLE:
        tape = [Road.sleeve(40, 1.2, z, z + 60) for z in bands(H)]
        return [("Lane_Post", t("車線分離標", "Delineator posts"), pole(H, v["base"]), color), ("Lane_Band", t("反射テープ", "Reflective bands"), Part.makeCompound(tape), Road.WHITE)]
    if k == CURB:                                    # 長さ 1 m のゴムの縁石に、ポールを1本
        L, w, h = 1000.0, 200.0, 80.0
        body = frustum(w, L, h, 45, 20)
        body = Kit.carve(body, [Part.makeCylinder(13, h, vec(0, s * 380, h - 30)) for s in (-1, 1)])
        marks, angle = [], math.degrees(math.atan(45 / h))
        for s in (-1, 1):
            for y in (-250, 250):
                m = Part.makeBox(8, 120, 40, vec(-4, -60, -20))
                m.rotate(vec(0, 0, 0), vec(0, 1, 0), -s * angle)
                m.translate(vec(s * (w / 2 - 22.5 + 1.5), y, h / 2))
                marks.append(m.cut(body))
        tape = [Road.sleeve(40, 1.2, z, z + 60) for z in bands(H + h, h)]
        return [("Lane_Curb", t("ゴムの縁石", "Rubber curb"), body, Road.BLACK), ("Lane_Post", t("車線分離標", "Delineator posts"), pole(H + h, 0, h), color), ("Lane_Band", t("反射テープ", "Reflective bands"), Part.makeCompound(tape + marks), Road.WHITE)]
    a, b, h, s = (100.0, 100.0, 22.0, 24.0) if k == STUD else (150.0, 300.0, 50.0, 40.0)
    if k == BAR:                                     # 車の進む向きに長い台
        a, b = 150.0, 300.0
    body = frustum(a, b, h, s * 0.6, s)
    feet = [0.0] if k == STUD else [-80.0, 80.0]
    body = Kit.join(body, [Part.makeCylinder(10 if k == STUD else 9, 60 if k == STUD else 70, vec(0, y, -60 if k == STUD else -70 + 5)) for y in feet])
    marks, angle = [], math.degrees(math.atan(h / s))
    wide, tall = (a - 2 * s) * 0.9, math.hypot(h, s) * 0.55
    for q in (-1, 1):                                # 前と後ろの反射板
        m = Part.makeBox(wide, tall, 4, vec(-wide / 2, -tall / 2, -2))
        m.rotate(vec(0, 0, 0), vec(1, 0, 0), -q * angle)
        m.translate(vec(0, q * (b / 2 - s / 2), h / 2))
        marks.append(m.cut(body))
    return [("Lane_Stud", t("道路鋲", "Road studs") if k == STUD else t("チャッターバー", "Traffic bars"), body, (0.80, 0.81, 0.83)), ("Lane_Mark", t("反射板", "Reflectors"), Part.makeCompound(marks), Road.YELLOW)]


def places(v):
    gap = max(v["gap"], 1005.0) if v["kind"] == CURB else v["gap"]
    n = max(1, int(round(v["long"] / gap)) + 1) if v["kind"] != CURB else max(1, int(round(v["long"] / gap)))
    return [i * gap for i in range(n)], gap


def build(v, step=None):
    ys, _gap = places(v)
    R = v["R"]
    rows = [(a, b, Part.makeCompound([Road.seat(s, y, R, 0.0) for y in ys]), c) for a, b, s, c in unit(v)]
    if v["line"]:
        a, b = ys[0] - 500, ys[-1] + 500
        off = {CURB: 180.0}.get(v["kind"], v["base"] / 2 + 75 if v["kind"] == POLE else 150.0)
        strips = [Road.sweep(Kit.box(x - 75, 0, x + 75, 2), b - a, a, R, 0.0) for x in ((-off - 20, off + 20) if v["line"] == 2 else (0.0,))]
        if v["line"] == 1:                           # まん中の線は、物の下を抜く
            strips = [q.cut(Part.makeCompound([Road.seat(s, y, R, 0.0) for y in ys for _a, _b, s, _c in unit(v)[:1]])) for q in strips]
        rows.append(("Lane_Line", t("黄色の線", "Yellow lines"), Part.makeCompound(strips), Road.YELLOW))
    return rows


class LanePostDialog(Kit.KitDialog):
    PICTURE = (420, 340)

    def __init__(self, parent=None):
        super(LanePostDialog, self).__init__(t("車線分離標（センターのポール）を作る", "Lane Delineators"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("車線分離標（ポール）", "Delineator post"), t("ゴムの縁石とポール", "Rubber curb with posts"), t("道路鋲（路面の反射板）", "Road stud (reflector)"), t("チャッターバー", "Traffic bar")])
        self.combo_high = self.combo(t("ポールの高さ:", "Post height:"), ["400 mm", "650 mm", "800 mm", "1000 mm"], 2)
        self.combo_base = self.combo(t("台の大きさ:", "Base size:"), ["200 mm", "250 mm"])
        self.combo_paint = self.combo(t("色:", "Color:"), [t("オレンジ", "Orange"), t("緑", "Green"), t("青", "Blue"), t("黄色", "Yellow"), t("茶色（景観用）", "Brown (scenic areas)")])
        self.spin_long = self.spin(t("並べる長さ:", "Run length:"), 20, 0, 500, 5, " m")
        self.spin_gap = self.spin(t("間隔:", "Spacing:"), 2, 0.5, 30, 0.5, " m", 2)
        self.spin_R = self.spin(t("曲線の半径（0 = まっすぐ）:", "Curve radius (0 = straight):"), 0, 0, 2000, 10, " m")
        self.combo_line = self.combo(t("黄色の線:", "Yellow line:"), [t("なし", "None"), t("1本（まん中）", "One (center)"), t("2本（両側）", "Two (both sides)")], 2)
        Road.unit_combo(self)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "high": (400.0, 650.0, 800.0, 1000.0)[self.combo_high.currentIndex()], "base": (200.0, 250.0)[self.combo_base.currentIndex()], "paint": self.combo_paint.currentIndex(), "long": self.spin_long.value() * 1000, "gap": self.spin_gap.value() * 1000,
                "R": self.spin_R.value() * 1000, "line": self.combo_line.currentIndex(), "scale": Road.unit_of(self)}

    def status(self):
        v = self.values()
        k = v["kind"]
        self.combo_high.setEnabled(k in (POLE, CURB))
        self.combo_base.setEnabled(k == POLE)
        self.combo_paint.setEnabled(k in (POLE, CURB))
        ys, gap = places(v)
        if len(ys) > 400:
            return [], [t("数が多すぎます。400 か所までにしてください。", "Too many. Use 400 or fewer.")], False
        if v["R"] and (v["R"] < 5000 or ys[-1] + 1000 > 2 * math.pi * v["R"] * 0.98):
            return [], [t("半径が小さすぎるか、1周をこえます。", "The radius is too small or the run exceeds a full circle.")], False
        lines = ["<b>" + t(f"{len(ys)} か所、間隔 {gap / 1000:.2f} m、長さ {(ys[-1] - ys[0]) / 1000:.1f} m", f"{len(ys)} places, {gap / 1000:.2f} m apart, {(ys[-1] - ys[0]) / 1000:.1f} m long") + "</b>"]
        notes = []
        if k == POLE:
            lines.append(t("車が当たると倒れて、元にもどる樹脂のポールです。台は接着剤かアンカーで留めます。", "A flexible post that bends when hit and springs back. The base is glued or anchored."))
        elif k == CURB:
            lines.append(t("縁石は1個 1 m です。すき間なく並べるときは、間隔を 1 m にしてください。", "Each curb is 1 m long. Use 1 m spacing for a continuous row."))
        if gap > 5000 and k in (POLE, CURB):
            notes.append(t("間隔が広いと、間を通りぬける車が出ます。", "With wide spacing, cars may cut through."))
        if k == BAR:
            notes.append(t("二輪車が乗ると転ぶおそれがあります。置く場所は、道路管理者と決めてください。", "Motorcycles can fall on these. Decide the location with the road authority."))
        notes.append(t("間隔・高さ・色は、道路管理者と警察の決まりに合わせてください。", "Follow the road authority and police rules for spacing, height and color."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        k, H, color = v["kind"], v["high"], tuple(int(255 * c) for c in PAINTS[v["paint"]])
        if k in (POLE, CURB):
            h = 80 if k == CURB else 0
            place, m = Kit.fit([(-520, -40), (520, H + h + 60)], width, height)
            Kit.polygon(painter, place, Kit.box(-620, -40, 620, 0), (105, 110, 116), None)
            for x in ([0] if k == CURB else [-320, 0, 320]):
                if k == CURB:
                    Kit.polygon(painter, place, [(-500, 0), (500, 0), (480, h), (-480, h)], (45, 45, 48))
                    for q in (-250, 250):
                        Kit.polygon(painter, place, Kit.box(q - 60, 22, q + 60, 58), (250, 250, 250))
                R = 52 if k == CURB else v["base"] / 2
                Kit.polygon(painter, place, [(x - R, h), (x + R, h), (x + R * (1 if k == CURB else 0.72), h + (12 if k == CURB else 38)), (x + 40, h + 90), (x + 40, h + H - 22), (x + 22, h + H), (x - 22, h + H), (x - 40, h + H - 22), (x - 40, h + 90), (x - R * (1 if k == CURB else 0.72), h + (12 if k == CURB else 38))], color)
                for z in bands(H + h, h):
                    Kit.polygon(painter, place, Kit.box(x - 41, z, x + 41, z + 60), (250, 250, 250))
            Kit.words(painter, place, m, 430 if k == POLE else 330, (H + h) / 2, 200, 50, f"{H:g}", (30, 90, 170))
            return
        a, b, h, s = (100, 100, 22, 24) if k == STUD else (150, 300, 50, 40)
        place, m = Kit.fit([(-0.75 * b, -75), (0.75 * b, h + a * 1.5)], width, height)
        Kit.polygon(painter, place, Kit.box(-b, -90, b, 0), (105, 110, 116), None)
        for y in ([0] if k == STUD else [-80, 80]):
            Kit.polygon(painter, place, Kit.box(y - 10, -62, y + 10, 0), (200, 204, 210))
        Kit.polygon(painter, place, [(-b / 2, 0), (b / 2, 0), (b / 2 - s, h), (-b / 2 + s, h)], (205, 208, 213))
        z = h + 0.3 * a + a / 2                      # 上から見た図
        Kit.polygon(painter, place, Kit.box(-b / 2, z - a / 2, b / 2, z + a / 2), (205, 208, 213))
        i = s * 0.6
        Kit.polygon(painter, place, Kit.box(-b / 2 + s, z - a / 2 + i, b / 2 - s, z + a / 2 - i), (225, 228, 232))
        for q in (-1, 1):
            x = q * (b / 2 - s / 2)
            Kit.polygon(painter, place, Kit.box(x - s * 0.28, z - a / 2 + i, x + s * 0.28, z + a / 2 - i), (246, 200, 30))


class Tool_MakeLanePost:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "lane_post.png"), "MenuText": "車線分離標（センターのポール）を作る",
                "ToolTip": "道路の中央や車線の境に並ぶ、オレンジのポール（車線分離標・ポストコーン）を並べます。ゴムの縁石、道路鋲、チャッターバーも選べ、曲線と黄色の線も作れます"}

    def Activated(self):
        Road.make(t("車線分離標（センターのポール）を作る", "Lane Delineators"), "LanePost", build, LanePostDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeLanePost", Tool_MakeLanePost())

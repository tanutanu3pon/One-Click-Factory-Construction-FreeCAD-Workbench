# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeSeesaw.py
"""シーソー。板・4人乗り・ばね付き。板の向きが x、軸が y"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PlayKit as Play
import Core.RoadKit as Road
from Core.MakeKit import t, vec

PLANK, FOUR, SPRING = range(3)
BUMP = 180.0                                         # 地面から出ているタイヤの高さ


def tilt(v):
    """下がった側が、タイヤ（ばね付きは、地面の上 200）に当たるときの傾き（度）"""
    reach, low = v["long"] / 2 - 150, (BUMP if v["kind"] != SPRING else 200.0) + 30
    return math.degrees(math.asin(max(0.0, min(0.9, (v["pivot"] - low) / reach))))


def beam(v):
    """水平に置いたときの、板と座る所: [(名前, 形, 色の種類)]。軸の中心が z = 0"""
    L, out = v["long"], []
    if v["kind"] == FOUR:
        out.append(("Seesaw_Board", Play.pipe((-L / 2, 0, 30), (L / 2, 0, 30), 89.1)))
        ys = (-330.0, 330.0)
        out += [("Seesaw_Board", Play.pipe((s * (L / 2 - 250), -330, 30), (s * (L / 2 - 250), 330, 30), 60.5)) for s in (-1, 1)]
    else:
        out.append(("Seesaw_Board", Part.makeBox(L, v["wide"], 60, vec(-L / 2, -v["wide"] / 2, 0))))
        ys = (0.0,)
    for s in (-1, 1):
        for y in ys:
            x, z = s * (L / 2 - 250), 60.0 if v["kind"] != FOUR else 74.0
            wide = max(v["wide"], 280.0) if v["kind"] != FOUR else 300.0
            out.append(("Seesaw_Seat", Part.makeBox(330, wide, 35, vec(x - 165, y - wide / 2, z))))
            g = x - s * 330                          # つかまる所（逆U字）
            if v["kind"] == FOUR:
                out.append(("Seesaw_Grip", Play.pipe((x - s * 165, y, z + 10), (g, y, z + 10), 34)))
            out.append(("Seesaw_Grip", Road.rod([(g, y - 130, z), (g, y - 130, z + 300), (g, y + 130, z + 300), (g, y + 130, z)], 27.2, 50)))
    return out


def build(v, step=None):
    color, P = Play.PAINTS[v["paint"]], v["pivot"]
    a = tilt(v) if v["down"] else 0.0
    found = {}
    for name, shape in beam(v):
        shape.rotate(vec(0, 0, 0), vec(0, 1, 0), a)
        found.setdefault(name, []).append(shape.translated(vec(0, 0, P)))
    rows = [("Seesaw_Board", t("板", "Board"), Play.many(found["Seesaw_Board"]), Play.WOOD if v["kind"] != FOUR else color), ("Seesaw_Seat", t("座面", "Seats"), Play.many(found["Seesaw_Seat"]), Play.PAINTS[2] if v["paint"] != 2 else Play.PAINTS[0]), ("Seesaw_Grip", t("つかまる所", "Handles"), Play.many(found["Seesaw_Grip"]), Road.STEEL)]
    posts, L = [], v["long"]
    if v["kind"] == SPRING:                          # 太いばね2つと、上下の板
        n, coil, low = 7, 28.0, 30.0
        top = P - 30.0
        springs = [Part.makeTorus(75, coil / 2, vec(x, 0, low + coil / 2 + (top - low - coil) * i / (n - 1)), vec(0, 0, 1)) for x in (-130, 130) for i in range(n)]
        rods = [Part.makeCylinder(40, top - low, vec(x, 0, low)) for x in (-130, 130)]
        rows += [("Seesaw_Spring", t("ばね", "Springs"), Play.many(springs), color), ("Seesaw_Core", t("ばねの芯（ゴム）", "Spring cores (rubber)"), Play.many(rods), Play.RUBBER), ("Seesaw_Plate", t("上下の板", "Plates"), Play.many([Part.makeBox(480, 240, 30, vec(-240, -120, z)) for z in (0, top)]), Road.STEEL)]
        if v["foot"]:
            rows.append(("Play_Base", t("基礎コンクリート", "Concrete footings"), Part.makeBox(900, 600, 500, vec(-450, -300, -500)), Road.DARK))
    else:
        w = (v["wide"] if v["kind"] == PLANK else 90.0) / 2 + 60
        parts = [Play.pipe((s * 260 * (P - Play.DEEP) / P, y, Play.DEEP), (0, y, P - 35), 60.5) for s in (-1, 1) for y in (-w, w)] + [Play.pipe((0, -w - 45, P - 35), (0, w + 45, P - 35), 48.6)]
        parts += [Play.pipe((-130, y, P / 2 - 17), (130, y, P / 2 - 17), 34) for y in (-w, w)]
        rows.append(("Play_Frame", t("支える台", "Support"), Play.many(parts), color))
        posts = [(s * 310, y, 110) for s in (-1, 1) for y in (-w, w)]
        ys = (0.0,) if v["kind"] == PLANK else (-330.0, 330.0)
        x = (L / 2 - 150) * math.cos(math.radians(tilt(v)))
        r = 200.0                                    # 半分うめたタイヤ
        tires = [Kit.carve(Part.makeTorus(r, 80, vec(s * x, y, BUMP - r - 80), vec(0, 1, 0)), [Part.makeTorus(r - 45, 55, vec(s * x, y, BUMP - r - 80), vec(0, 1, 0))]) for s in (-1, 1) for y in ys]
        rows.append(("Seesaw_Tire", t("当たりを受けるタイヤ（半分うめる）", "Tire bumpers (half buried)"), Play.many(tires), Play.RUBBER))
        if v["foot"]:
            rows.append(("Play_Base", t("基礎コンクリート", "Concrete footings"), Kit.carve(Part.makeBox(1000, 2 * w + 300, 500, vec(-500, -w - 150, -550)), [Play.pipe((s * 260 * (P - Play.DEEP) / P, y, Play.DEEP), (0, y, P - 35), 60.5) for s in (-1, 1) for y in (-w, w)]), Road.DARK))
    return Play.ground(rows, dict(v, foot=False), posts, *SeesawDialog.room(None, v))


class SeesawDialog(Play.PlayDialog):
    def __init__(self, parent=None):
        super(SeesawDialog, self).__init__(t("シーソーを作る", "Seesaw"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("板（2人乗り）", "Plank (2 seats)"), t("4人乗り", "4 seats"), t("ばね付き（2人乗り）", "With springs (2 seats)")])
        self.spin_long = self.spin(t("板の長さ:", "Length:"), 3000, 1500, 4500, 100, decimals=0)
        self.spin_pivot = self.spin(t("軸の高さ:", "Pivot height:"), 550, 350, 900, 10, decimals=0)
        self.spin_wide = self.spin(t("板の幅:", "Board width:"), 240, 150, 400, 10, decimals=0)
        self.chk_down = self.check(t("片側が下がった形で作る", "Make it with one side down"), True)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.tail(3)

    def pick(self, *_args):
        k = self.combo_kind.currentIndex()
        self.spin_long.setValue((3000, 3200, 2000)[k])
        self.spin_pivot.setValue((550, 550, 450)[k])
        self.refresh()

    def values(self):
        return dict(self.common(), kind=self.combo_kind.currentIndex(), long=self.spin_long.value(), pivot=self.spin_pivot.value(), wide=self.spin_wide.value(), down=self.chk_down.isChecked())

    def refused(self, v):
        self.spin_wide.setEnabled(v["kind"] != FOUR)
        if tilt(v) < 3:
            return t("軸が低すぎて、動きません。軸を高くしてください。", "The pivot is too low to move. Raise it.")
        return ""

    def top(self, v):
        """上がった側の座面の高さ"""
        a = math.radians(tilt(v))
        return v["pivot"] + (v["long"] / 2 - 250) * math.sin(a) + 90

    def room(self, v):
        w = 480.0 if v["kind"] == FOUR else max(v["wide"], 280.0) / 2 + 60
        return (-v["long"] / 2, v["long"] / 2, -w, w), SeesawDialog.top(self, v)

    def notes(self, v):
        a = tilt(v)
        lines = ["<b>" + t(f"傾き {a:.0f}° ずつ、上がった座面の高さ {self.top(v):.0f} mm", f"Tilts {a:.0f} degrees each way, raised seat {self.top(v):.0f} mm high") + "</b>"]
        notes = []
        if a > 20:
            notes.append("<b>" + t("傾きが 20° を超えると、座面からすべり落ちやすくなります。軸を低くするか、板を長くしてください。", "Over 20 degrees, riders may slide off. Lower the pivot or use a longer board.") + "</b>")
        notes.append(t("板の下に、手や足を入れないように、タイヤなどの当たりを必ず付けてください。", "Always fit bumpers such as tires so that hands and feet are not crushed under the board.") if v["kind"] != SPRING else t("ばねの間に、指をはさまないように、カバーを付けてください。", "Cover the springs so that fingers are not pinched."))
        return lines, notes

    def sketch(self, v):
        color, P, L = Play.PAINTS[v["paint"]], v["pivot"], v["long"]
        a = math.radians(tilt(v) if v["down"] else 0)
        c, s_ = math.cos(a), -math.sin(a)

        def _turn(ring):
            return [(x * c - z * s_, P + x * s_ + z * c) for x, z in ring]
        rows = []
        if v["kind"] == SPRING:
            rows += [(Kit.box(-240, 0, 240, 30), Road.STEEL), (Kit.box(-240, P - 30, 240, P), Road.STEEL)]
            rows += [Play.stroke((x - 75, 50 + (P - 100) * i / 6), (x + 75, 50 + (P - 100) * i / 6), 28, color) for x in (-130, 130) for i in range(7)]
        else:
            rows += [Play.stroke((s * 260, 0), (0, P - 35), 60, color) for s in (-1, 1)]
            x = (L / 2 - 150) * math.cos(math.radians(tilt(v)))
            rows += [([(s * x + 280 * math.cos(q), BUMP - 280 + 280 * math.sin(q)) for q in (0.36 + (math.pi - 0.72) * i / 20 for i in range(21))], Play.RUBBER) for s in (-1, 1)]
        rows.append((_turn(Kit.box(-L / 2, -15 if v["kind"] == FOUR else 0, L / 2, 75 if v["kind"] == FOUR else 60)), Play.WOOD if v["kind"] != FOUR else color))
        for s in (-1, 1):
            x = s * (L / 2 - 250)
            rows += [(_turn(Kit.box(x - 165, 60, x + 165, 95)), Play.PAINTS[2] if v["paint"] != 2 else Play.PAINTS[0]), (_turn(Kit.box(x - s * 330 - 14, 60, x - s * 330 + 14, 375)), Road.STEEL)]
        return rows


class Tool_MakeSeesaw:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "seesaw.png"), "MenuText": "シーソーを作る",
                "ToolTip": "公園のシーソーを作ります。板・4人乗り・ばね付きの3種類。長さと軸の高さから、傾きと、上がったときの座面の高さが出ます"}

    def Activated(self):
        Road.make(t("シーソーを作る", "Seesaw"), "Seesaw", build, SeesawDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeSeesaw", Tool_MakeSeesaw())

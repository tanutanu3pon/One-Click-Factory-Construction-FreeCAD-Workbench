# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakePillCase.py
"""1日分ずつ取り出せる、薬のケースを作る

1日分が1本の細長い箱。ふたを横へ滑らせると、朝・昼・夕・寝る前の順に、1つずつ開く。
"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

WALL = 2.6                                           # 横の壁。中にふたのみぞを切る
THIN = 1.4                                           # 仕切りと底
LID = 2.2                                            # ふたの厚さ
COLORS = ((0.93, 0.95, 0.97), (0.45, 0.70, 0.88), (0.80, 0.84, 0.88))


def marks():
    return [t("月", "MON"), t("火", "TUE"), t("水", "WED"), t("木", "THU"), t("金", "FRI"), t("土", "SAT"), t("日", "SUN")]


def times(n):
    full = [t("朝", "AM"), t("昼", "Noon"), t("夕", "PM"), t("寝", "Bed")]
    return {1: [""], 2: [full[0], full[2]], 3: full[:3], 4: full}[n]


def plan(v):
    p = dict(v)
    n = v["times"]
    p["long"] = n * v["cell"] + (n + 1) * THIN
    p["wide"] = v["cell"] + 2 * WALL
    p["high"] = THIN + v["deep"] + LID
    p["tray"] = (p["long"] + 1.0 + 2 * 2.0, v["days"] * (p["wide"] + 0.6) + 0.6 + 2 * 2.0)
    return p


def lid_ring(half, low, high, play):
    """ふたの断面（y, z）。下が広い台形で、上へは抜けない"""
    return [(-half - 1.3 + play, low), (half + 1.3 - play, low), (half + 0.1 - play, high), (-half - 0.1 + play, high)]


def bar(ring, x, long):
    """断面（y, z）を x の向きへ伸ばす"""
    points = [vec(x, y, z) for y, z in ring]
    return Part.Face(Part.makePolygon(points + points[:1])).extrude(vec(long, 0, 0))


def case(p):
    half, top = p["cell"] / 2, p["high"]
    body = Kit.slab(0, -p["wide"] / 2, p["long"], p["wide"], top, 2)
    floor = top - LID
    tools = [Part.makeBox(p["cell"], p["cell"], p["deep"] + 1, vec(THIN + i * (p["cell"] + THIN), -half, THIN)) for i in range(p["times"])]
    tools.append(bar(lid_ring(half, floor, top + 0.01, 0.0), -1, p["long"] + 1 - THIN))
    body = Kit.carve(body, tools)
    bump = Part.makeCylinder(0.6, p["cell"] * 0.5, vec(THIN / 2, -p["cell"] / 4, floor - 0.25), vec(0, 1, 0))           # 閉めたときに、かちっと止まる山
    return Kit.join(body, [bump])


def lid(p, day):
    """ふた。裏が z = 0"""
    half, play = p["cell"] / 2, p["play"]
    long = p["long"] - THIN - play
    body = bar(lid_ring(half, 0.0, LID - 0.1, play), 0, long)
    tools = [Part.makeCylinder(0.75, p["cell"] * 0.5 + 1, vec(THIN / 2, -p["cell"] / 4 - 0.5, -0.25), vec(0, 1, 0))]
    names = times(p["times"])
    for i, name in enumerate(names):
        words = (day if i == 0 and not name else name)
        if i == 0 and name:
            words = f"{day} {name}"
        if words:
            at = THIN + p["cell"] / 2 + i * (p["cell"] + THIN) + (1.5 if i == 0 else 0)
            tools += [s.translated(vec(at, 0, LID - 0.1 - 0.6)) for s in Kit.text_solids(words, p["cell"] * 0.72, p["cell"] * 0.42, 1.0)]
    tools.append(Part.makeCylinder(4.0, p["cell"] * 0.6, vec(2.2, -p["cell"] * 0.3, LID + 3.1), vec(0, 1, 0)))           # 爪を掛けるくぼみ
    return Kit.carve(body, tools)


def build(p, step=None):
    out = []
    gap = p["wide"] + 0.6
    for i in range(p["days"]):
        day = marks()[i % 7]
        y = 2.6 + gap * i + p["wide"] / 2 if p["holder"] else (p["wide"] + 4) * i
        x, z = (2.5, 1.6) if p["holder"] else (0.0, 0.0)
        one, top = case(p), lid(p, day)
        one.translate(vec(x, y, z))
        top.translate(vec(x, y, z + p["high"] - LID + 0.05) if p["set"] else vec(-p["long"] - 8, y, 0))
        out += [(f"PillCase_{i + 1}", t(f"ケース {day}", f"Case {day}"), one, COLORS[0]), (f"PillCase_Lid_{i + 1}", t(f"ふた {day}", f"Lid {day}"), top, COLORS[1])]
        if step:
            step(10 + 80 * (i + 1) // p["days"])
    if p["holder"]:
        x1, y1 = p["tray"]
        high = p["high"] * 0.55
        tray = Kit.carve(Kit.slab(0, 0, x1, y1, high, 3), [Kit.slab(2, 2, x1 - 4, y1 - 4, high, 1.5).translated(vec(0, 0, 1.6))])
        if not p["set"]:
            tray.translate(vec(p["long"] + 12, 0, 0))
        out.append(("PillCase_Tray", t("受け皿", "Tray"), tray, COLORS[2]))
    return out


class PillCaseDialog(Kit.KitDialog):
    PICTURE = (440, 300)

    def __init__(self, parent=None):
        super(PillCaseDialog, self).__init__(t("薬のケース作成", "Pill Organizer"), parent)
        self.spin_days = self.whole(t("何日分:", "Days:"), 7, 1, 14)
        self.spin_times = self.whole(t("1日の回数:", "Doses per day:"), 4, 1, 4)
        self.spin_cell = self.spin(t("ひと区切りの大きさ:", "Compartment size:"), 20, 12, 40, 1)
        self.spin_deep = self.spin(t("ひと区切りの深さ:", "Compartment depth:"), 14, 8, 30, 1)
        self.spin_play = self.spin(t("ふたのすき間:", "Lid clearance:"), 0.25, 0.1, 0.5, 0.05, decimals=2)
        self.chk_holder = self.check(t("全部を入れる受け皿も作る", "Make a tray for all the cases"), True)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"days": self.spin_days.value(), "times": self.spin_times.value(), "cell": self.spin_cell.value(), "deep": self.spin_deep.value(), "play": self.spin_play.value(), "holder": self.chk_holder.isChecked(),
                "set": self.chk_set.isChecked()}

    def status(self):
        p = plan(self.values())
        lines = ["<b>" + t(f"1日分 {p['long']:.0f} × {p['wide']:.0f} × {p['high']:.0f} mm が {p['days']} 本", f"{p['days']} cases, {p['long']:.0f} x {p['wide']:.0f} x {p['high']:.0f} mm each") + "</b>",
                 t("ふたを横へ滑らせると、朝から順に1つずつ開きます。", "Slide the lid sideways to open one dose at a time, morning first.")]
        if p["holder"]:
            lines.append(t(f"受け皿 {p['tray'][0]:.0f} × {p['tray'][1]:.0f} mm", f"Tray {p['tray'][0]:.0f} x {p['tray'][1]:.0f} mm"))
        notes = [t("湿気や光に弱い薬、シートから出してはいけない薬があります。入れてよいか、薬剤師に確かめてください。", "Some medicines must stay in their blister because of moisture or light. Ask your pharmacist first."),
                 t("子どもでも開けられます。手の届かない所に置いてください。", "It is not child-resistant. Keep it out of the reach of children.")]
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        gap = p["wide"] + 1
        place, _k = Kit.fit([(0, 0), (p["long"], gap * p["days"])], width, height)
        for i in range(p["days"]):
            y = gap * (p["days"] - 1 - i)
            Kit.polygon(painter, place, Kit.box(0, y, p["long"], y + p["wide"]), (236, 241, 246))
            for k in range(p["times"]):
                x = THIN + k * (p["cell"] + THIN)
                Kit.polygon(painter, place, Kit.box(x, y + WALL, x + p["cell"], y + WALL + p["cell"]), (255, 255, 255) if i == 0 and k == 0 else (125, 184, 226))


class Tool_MakePillCase:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pill_case.png"), "MenuText": "薬のケース作成",
                "ToolTip": "飲み忘れを防ぐ薬のケースを作ります。1日分ずつ取り外せ、ふたを滑らせると、朝・昼・夕・寝る前の順に1つずつ開きます"}

    def Activated(self):
        dlg = PillCaseDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("薬のケース作成", "Pill Organizer"), "PillCase", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePillCase", Tool_MakePillCase())

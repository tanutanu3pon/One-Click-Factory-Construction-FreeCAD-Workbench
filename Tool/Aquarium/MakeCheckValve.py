# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Aquarium/MakeCheckValve.py
"""水槽のホース用の逆止弁を作る。玉が自分の重さで穴をふさぎ、下から上へだけ流れる"""
import math

import FreeCADGui
import Part

import Core.HoseKit as Hose
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

BALLS = ((("ガラス玉（ビー玉）", "Glass"), 2.5), (("ステンレスの玉", "Stainless steel"), 7.9), (("プラスチックの玉（POM）", "Plastic (POM)"), 1.41), (("印刷した玉（PLA）", "Printed (PLA)"), 1.24))
WALL = 2.0
PLUG = 6.0              # 上の部品が、下の部品に入る長さ
FIT = 0.1               # そのすき間（片側）。接着する


def least_ball(bore):
    """この穴をふさげる、いちばん小さい玉の直径（0.5 mm きざみ）"""
    return max(5.0, math.ceil((bore + 0.4) / math.sqrt(0.125) * 2) / 2)


def plan(v):
    p = dict(v)
    m = p["mouth"] = Hose.Mouth(*v["tube"], v["grip"])
    p["least"] = least_ball(m.bore)
    ball = p["ball"] = max(v["ball"], p["least"]) if v["own"] else p["least"]
    p["room"] = math.sqrt((ball / 2) ** 2 + m.bore ** 2) + 0.4           # 玉の横を、ホースと同じ広さで流れる
    p["lift"] = max(1.5, m.bore * 0.9)
    p["out"] = p["room"] + WALL
    p["seat"] = p["room"] - m.bore                                      # 45°の受けの高さ
    p["touch"] = ball * math.sqrt(0.125)                                # 玉が当たる円の半径
    # 受けの下の端を z=0 とした、玉の中心（閉じているとき）
    p["ball_z"] = p["touch"] - m.bore + ball / 2 * math.sqrt(0.5)
    p["ceiling"] = p["ball_z"] + ball / 2 + p["lift"]                    # 上の部品の下の面
    p["low"] = 3.0                                                      # 受けの下の厚み
    # 開くのに要る圧（水の深さ cm）。水の中では、浮く力のぶん軽くなる
    mass = math.pi / 6 * (ball / 10) ** 3 * (BALLS[v["stuff"]][1] - (1.0 if v["water"] else 0.0))   # g
    p["open"] = mass / (math.pi * (p["touch"] / 10) ** 2)
    return p


def build(p, step=None):
    m, room, out = p["mouth"], p["room"], p["out"]
    top = p["ceiling"] + PLUG
    collar = -p["low"]
    lower = [(0.0, top), (out, top), (out, collar)]
    lower += [(r, 2 * collar - z) for r, z in m.points(collar)[1:]]        # 下向きの口は、つばの高さで折り返した形
    end = collar - m.long
    body = Hose.turned(lower + [(0.0, end)])
    arrow = [vec(-2.5, -out - 0.8, p["ball_z"] - 2.5), vec(2.5, -out - 0.8, p["ball_z"] - 2.5), vec(0, -out - 0.8, p["ball_z"] + 3.0)]      # 流れる向きの印
    body = Kit.join(body, [Part.Face(Part.makePolygon(arrow + arrow[:1])).extrude(vec(0, 0.8 + WALL * 0.6, 0))])
    body = Kit.carve(body, [Hose.turned([(0.0, end - 1), (m.bore, end - 1), (m.bore, 0.0), (room, p["seat"]), (room, top + 1), (0.0, top + 1)])])
    if step:
        step(55)
    # 上の部品。下の面の十字のみぞで、玉が上がりきっても流れが止まらない
    upper = [(0.0, p["ceiling"]), (room - FIT, p["ceiling"]), (room - FIT, top), (out, top), (out, top + 3.0)] + m.points(top + 3.0)[1:]
    cap = Hose.turned(upper + [(0.0, top + 3.0 + m.long)])
    slot = max(1.2, m.bore * 0.9)
    deep = min(PLUG - 2.0, max(1.5, m.bore * 0.8))
    cap = Kit.carve(cap, [Part.makeCylinder(m.bore, PLUG + 8.0 + m.long, vec(0, 0, p["ceiling"] - 1)), Part.makeBox(4 * room, slot, deep + 1, vec(-2 * room, -slot / 2, p["ceiling"] - 1)),
                          Part.makeBox(slot, 4 * room, deep + 1, vec(-slot / 2, -2 * room, p["ceiling"] - 1))])
    lift = p["ball"] + m.long if p["apart"] else 0.0
    parts = [("CheckValve", t("下の部品（入口）", "Lower part (inlet)"), body, (0.47, 0.72, 0.80)), ("CheckValve_Top", t("上の部品（出口）", "Upper part (outlet)"), cap.translated(vec(0, 0, 2 * lift)), (0.95, 0.72, 0.35))]
    ball = Part.makeSphere(p["ball"] / 2, vec(0, 0, p["ball_z"] + (top + lift * 0.9 - p["ball_z"] if p["apart"] else 0.0)))
    return parts + [("CheckValve_Ball", t("玉", "Ball"), ball, (0.75, 0.78, 0.82))]


class CheckValveDialog(Kit.KitDialog):
    def __init__(self, parent=None):
        super(CheckValveDialog, self).__init__(t("逆止弁作成", "Check Valve"), parent)
        self.combo_tube = self.combo(t("ホース:", "Hose:"), Hose.tube_names() + [t("自分で測った寸法", "My own measurements")])
        self.spin_in = self.spin(t("内径:", "Inner diameter:"), 4.0, 3.0, 40.0, 0.5)
        self.spin_out = self.spin(t("外径:", "Outer diameter:"), 6.0, 4.0, 60.0, 0.5)
        self.combo_flow = self.combo(t("流す物:", "What flows:"), [t("空気", "Air"), t("水", "Water")])
        self.combo_stuff = self.combo(t("玉の種類:", "Ball:"), [t(*b[0]) for b in BALLS])
        self.chk_own = self.check(t("玉の直径を自分で決める", "Set the ball diameter myself"), False)
        self.spin_ball = self.spin(t("玉の直径:", "Ball diameter:"), 6.0, 4.0, 80.0, 0.5)
        self.spin_grip = self.spin(t("差し込みのきつさ（＋できつい）:", "Fit (+ is tighter):"), 0.0, -0.6, 1.5, 0.1, " mm", 2)
        self.chk_apart = self.check(t("部品をばらした形で作る", "Show the parts apart"), True)
        self.start()

    def refresh(self, *args):
        if getattr(self, "chk_apart", None) is not None:
            own = self.combo_tube.currentIndex() == len(Hose.TUBES)
            for box, on in ((self.spin_in, own), (self.spin_out, own), (self.spin_ball, self.chk_own.isChecked())):
                box.setEnabled(on)
        super(CheckValveDialog, self).refresh(*args)

    def values(self):
        i = self.combo_tube.currentIndex()
        tube = Hose.TUBES[i][1:] if i < len(Hose.TUBES) else (self.spin_in.value(), self.spin_out.value())
        return {"tube": tube, "water": self.combo_flow.currentIndex() == 1, "stuff": self.combo_stuff.currentIndex(), "own": self.chk_own.isChecked(), "ball": self.spin_ball.value(),
                "grip": self.spin_grip.value(), "apart": self.chk_apart.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        lines = [t(f"<b>玉の直径: {p['ball']:g} mm</b>（この穴には {p['least']:g} mm 以上）", f"<b>Ball: {p['ball']:g} mm in diameter</b> (at least {p['least']:g} mm for this bore)"),
                 t(f"太さ φ{p['out'] * 2:.0f} mm、開くのに要る圧: 水の深さ {p['open']:.1f} cm 分（めやす）", f"Body {p['out'] * 2:.0f} mm in diameter. Opens at about {p['open']:.1f} cm of water pressure."),
                 t("<b>矢印を上に向けて、まっすぐ立てて使います。</b>横にすると、玉が閉まりません。", "<b>Mount it upright with the arrow up.</b> The ball does not close when it lies on its side."),
                 t("玉を入れてから、上の部品を接着します。玉が当たる斜めの面は、玉に細かい紙やすりを巻いて、なめらかにします。", "Put in the ball, then glue the upper part. Smooth the sloped seat with fine sandpaper on the ball.")]
        lines += Hose.advice()
        notes = [t("印刷した弁は、少しもれることがあります。水が戻ると困る所では、市販の逆止弁も使うか、ポンプを水面より高く置いてください。",
                   "A printed valve may leak a little. Where backflow would do harm, also use a commercial check valve or keep the pump above the water level.")]
        good = v["tube"][1] > v["tube"][0] + 0.5
        if not good:
            notes.append(t("外径を、内径より 0.5 mm 以上大きくしてください。", "The outer diameter must exceed the inner by more than 0.5 mm."))
        if v["own"] and v["ball"] < p["least"]:
            notes.append(t(f"玉が小さくて穴をふさげないので、{p['least']:g} mm にします。", f"That ball is too small to close the bore. Using {p['least']:g} mm."))
        return lines, notes, good

    def paint(self, painter, width, height):
        """縦に切った図"""
        p = plan(self.values())
        m, room, out = p["mouth"], p["room"], p["out"]
        top, end = p["ceiling"] + PLUG, -p["low"] - m.long
        high = top + 3.0 + m.long
        place, _k = Kit.fit([(-out, end), (out, high)], width, height)
        lower = [(out, top), (out, -p["low"])] + [(r, -2 * p["low"] - z) for r, z in m.points(-p["low"])[1:]] + [(m.bore, end), (m.bore, 0), (room, p["seat"]), (room, top)]
        upper = [(room, p["ceiling"]), (room, top), (out, top), (out, top + 3.0)] + m.points(top + 3.0)[1:] + [(m.bore, high), (m.bore, p["ceiling"])]
        for points, color in ((lower, (120, 184, 204)), (upper, (242, 184, 89))):
            for side in (1, -1):
                Kit.polygon(painter, place, [(side * r, z) for r, z in points], color)
        r = p["ball"] / 2
        Kit.polygon(painter, place, [(r * math.cos(a / 24 * math.pi), p["ball_z"] + r * math.sin(a / 24 * math.pi)) for a in range(48)], (190, 200, 212))


class Tool_MakeCheckValve:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "check_valve.png"), "MenuText": "逆止弁作成", "ToolTip": "水槽のホースで、水や空気が逆に流れるのを止める弁を作ります。中の玉が穴をふさぐ仕組みです"}

    def Activated(self):
        dlg = CheckValveDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("逆止弁作成", "Check Valve"), "CheckValve", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeCheckValve", Tool_MakeCheckValve())

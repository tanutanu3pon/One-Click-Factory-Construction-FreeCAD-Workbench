# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeCam.py
"""円板カムを作る。回すと、当てたローラー（従動節）が決めたとおりに上下する

ローラーの中心が通る線を先に決め、その線に沿って動くローラーに削られずに残る形を、カムの輪郭にする。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

ROUND, EVEN, WAVE, SMOOTH = range(4)
STEPS = 240
COLORS = ((0.85, 0.35, 0.30), (0.40, 0.55, 0.75))


def lift(v, a):
    """角度 a（0～360 度）での上がり（0～1）"""
    if v["type"] == ROUND:
        return 0.5 - 0.5 * math.cos(math.radians(a))
    up, stay, down = v["up"], v["stay"], v["down"]
    if a < up:
        x = a / up
    elif a < up + stay:
        return 1.0
    elif a < up + stay + down:
        x = 1 - (a - up - stay) / down
    else:
        return 0.0
    return {EVEN: x, WAVE: 0.5 - 0.5 * math.cos(math.pi * x), SMOOTH: x - math.sin(2 * math.pi * x) / (2 * math.pi)}[v["type"]]


def outline(v):
    """(カムの輪郭, 一番急な所の圧力角, 一番小さい曲がりの半径)"""
    base, r = v["base"] + v["roller"], v["roller"]
    far = [base + v["rise"] * lift(v, 360.0 * i / STEPS) for i in range(STEPS)]
    one = 2 * math.pi / STEPS
    steep, tight, out = 0.0, 1e9, []
    for i, q in enumerate(far):
        k1 = (far[(i + 1) % STEPS] - far[i - 1]) / (2 * one)
        k2 = (far[(i + 1) % STEPS] - 2 * q + far[i - 1]) / one ** 2
        steep = max(steep, math.degrees(math.atan(abs(k1) / q)))
        bend = q * q + 2 * k1 * k1 - q * k2
        if bend > 1e-9:                              # 外へふくらむ所だけ、ローラーが入れる丸みかを見る
            tight = min(tight, (q * q + k1 * k1) ** 1.5 / bend)
        near = q                                     # この向きで、ローラーに削られずに残る長さ
        for j in range(-int(math.asin(r / base) / one) - 1, int(math.asin(r / base) / one) + 2) if r else ():
            p, a = far[(i + j) % STEPS], j * one
            if abs(p * math.sin(a)) <= r:
                near = min(near, p * math.cos(a) - math.sqrt(r * r - (p * math.sin(a)) ** 2))
        out.append((near * math.cos(i * one), near * math.sin(i * one)))
    return out, steep, tight


def build(v, step=None):
    ring, _steep, _tight = outline(v)
    thick = v["thick"]
    body = Kit.plate(ring, thick)
    hub = min(v["bore"] / 2 + 3.5, v["base"] - 0.3)
    if v["hub"] > 0:
        body = Kit.join(body, [Part.makeCylinder(hub, thick + v["hub"])])
    tools = [Kit.bore_tool(v["bore"], v["kind"], thick + v["hub"] + 2, -1)]
    if v["hub"] >= 5:
        tools.append(Part.makeCylinder(1.45, v["base"] + 2, vec(0, 0, thick + v["hub"] / 2), vec(1, 0, 0)))
    out = [("Cam", t("カム", "Cam"), Kit.carve(body, tools), COLORS[0])]
    if v["follower"] and v["roller"] >= 3:
        wheel = Part.makeCylinder(v["roller"], thick).cut(Part.makeCylinder(min(1.6, v["roller"] * 0.4), thick + 2, vec(0, 0, -1)))
        wheel.translate(vec(v["base"] + v["roller"], 0, 0))
        out.append(("Cam_Roller", t("ローラー（M3 のねじで留める）", "Roller (on an M3 screw)"), wheel, COLORS[1]))
    return out


class CamDialog(Kit.KitDialog):
    PICTURE = (400, 400)

    def __init__(self, parent=None):
        super(CamDialog, self).__init__(t("カム作成", "Disc Cam"), parent)
        self.combo_type = self.combo(t("動き方:", "Motion:"), [t("偏心カム（いつもなめらかに上下）", "Eccentric (always moving)"), t("等速（同じ速さで上がる・ハート形）", "Constant speed (heart cam)"),
                                                           t("単弦（ゆっくり動き始める）", "Harmonic (soft start)"), t("サイクロイド（速く回すとき）", "Cycloidal (for high speed)")], 2)
        self.spin_base = self.spin(t("いちばん低い所の半径:", "Base radius:"), 18, 4, 100, 1)
        self.spin_rise = self.spin(t("上がる高さ（ストローク）:", "Lift (stroke):"), 12, 1, 80, 1)
        self.spin_up = self.spin(t("上がる角度:", "Rise angle:"), 120, 20, 340, 5, "°", 0)
        self.spin_stay = self.spin(t("上で止まる角度:", "Dwell at the top:"), 60, 0, 300, 5, "°", 0)
        self.spin_down = self.spin(t("下がる角度:", "Return angle:"), 120, 20, 340, 5, "°", 0)
        self.spin_roller = self.spin(t("当てるローラーの半径（0 = とがった先）:", "Follower roller radius (0 = pointed):"), 5, 0, 30, 0.5)
        self.spin_thick = self.spin(t("カムの厚さ:", "Cam thickness:"), 8, 2, 40, 1)
        self.combo_kind = self.combo(t("軸の穴の形:", "Bore shape:"), Kit.bore_names())
        self.spin_bore = self.spin(t("軸の穴:", "Bore:"), 6, 2, 40, 0.5, decimals=2)
        self.spin_hub = self.spin(t("ボス（軸のまわりの出っぱり）の高さ:", "Hub height:"), 0, 0, 30, 1)
        self.chk_follower = self.check(t("ローラーも作る", "Make the roller too"), True)
        self.start()

    def values(self):
        return {"type": self.combo_type.currentIndex(), "base": self.spin_base.value(), "rise": self.spin_rise.value(), "up": self.spin_up.value(), "stay": self.spin_stay.value(), "down": self.spin_down.value(),
                "roller": self.spin_roller.value(), "thick": self.spin_thick.value(), "kind": self.combo_kind.currentIndex(), "bore": self.spin_bore.value(), "hub": self.spin_hub.value(), "follower": self.chk_follower.isChecked()}

    def status(self):
        v = self.values()
        for box in (self.spin_up, self.spin_stay, self.spin_down):
            box.setEnabled(v["type"] != ROUND)
        self.chk_follower.setEnabled(v["roller"] >= 3)
        notes, good = [], True
        rest = 360 - v["up"] - v["stay"] - v["down"]
        if v["type"] != ROUND and rest < -1e-6:
            return [], [t(f"角度の合計が 360° を {-rest:.0f}° 超えています。", f"The angles exceed 360° by {-rest:.0f}°.")], False
        _ring, steep, tight = outline(v)
        lines = ["<b>" + t(f"一番大きい半径 {v['base'] + v['rise']:g} mm", f"Largest radius {v['base'] + v['rise']:g} mm") + "</b>", t(f"一番急な所の角度（圧力角） {steep:.0f}°", f"Steepest pressure angle {steep:.0f}°")]
        if v["type"] != ROUND:
            lines.append(t(f"下で止まる角度 {max(rest, 0):.0f}°", f"Dwell at the bottom {max(rest, 0):.0f}°"))
        if v["bore"] * (1 / math.sqrt(3) if v["kind"] == 2 else 0.5) + 1.2 > v["base"]:
            notes.append(t("軸の穴が大きすぎます。いちばん低い所の半径を大きくしてください。", "The bore is too large. Increase the base radius."))
            good = False
        if v["roller"] and tight < v["roller"] + 0.3:
            notes.append(t("カムの先がとがるので、いちばん高い所で、上がる高さが少し足りなくなります。気になるときは、ローラーを小さくするか、カムを大きくしてください。", "The tip of the cam gets sharp, so the lift falls slightly short at the top. Use a smaller roller or a larger cam if it matters."))
        if steep > 35:
            notes.append(t("急すぎて、ローラーが引っかかることがあります。30° くらいまでが目安です。半径か、上がる角度を大きくしてください。", "Too steep; the follower may jam. Aim for 30° or less: increase the radius or the rise angle."))
        return lines, notes, good

    def paint(self, painter, width, height):
        """上がカム、下が動きのグラフ"""
        v = self.values()
        ring, _s, _t = outline(v)
        far = v["base"] + v["rise"] + 2 * v["roller"]
        place, _k = Kit.fit([(-far, -far), (far, far)], width, height - 100)
        Kit.polygon(painter, place, ring, tuple(int(c * 255) for c in COLORS[0]))
        for x, r, c in ((0.0, v["bore"] / 2, (255, 255, 255)), (v["base"] + v["roller"], v["roller"], tuple(int(c * 255) for c in COLORS[1]))):
            if r:
                Kit.polygon(painter, place, [(x + r * math.cos(i / 18 * math.pi), r * math.sin(i / 18 * math.pi)) for i in range(36)], c)
        graph = [(a, 60.0 * lift(v, float(a))) for a in range(0, 360, 4)] + [(360, 60.0 * lift(v, 359.99))]
        top, _k = Kit.fit([(0, 0), (360, 60)], width, 90)

        def _low(q):
            s = top(q)
            return type(s)(s.x(), s.y() + height - 95)
        Kit.polygon(painter, _low, [(0, 0)] + graph + [(360, 0)], (225, 232, 242))


class Tool_MakeCam:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "cam.png"), "MenuText": "カム作成",
                "ToolTip": "回すと部品を上下に動かす円板カムを作ります。偏心・等速（ハート形）・単弦・サイクロイドの動き方と、上がる高さ、止まる角度を選べます"}

    def Activated(self):
        dlg = CamDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("カム作成", "Disc Cam"), "Cam", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeCam", Tool_MakeCam())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Model/MakePropeller.py
"""プロペラ。飛行機用と船用のスクリュー。軸が z、進む向きが +z"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
import Core.Twist as Twist
from Core.MakeKit import t, vec

AIR, SHIP = range(2)
COLORS = ((0.20, 0.20, 0.22), (0.95, 0.45, 0.12), (0.82, 0.62, 0.28), (0.92, 0.92, 0.90), (0.82, 0.83, 0.86))


def chord(v, u):
    """翼の付け根（u = 0）から先（u = 1）までの、羽根の幅"""
    R = v["d"] / 2
    if v["kind"] == SHIP:
        return R * v["wide"] / 100 * 2.0 * (0.34 + 0.9 * u * (1.35 - u) * 1.4) * (math.sqrt(max(1 - ((u - 0.55) / 0.45) ** 2, 0.0)) * 0.92 + 0.08 if u > 0.55 else 1.0)
    return R * v["wide"] / 100 * (0.62 + 1.55 * u * (1 - u) + 0.1 * (1 - u)) * (1.0 if u < 0.86 else 0.30 + 0.70 * math.sqrt(max(1 - ((u - 0.86) / 0.14) ** 2, 0.0)))


def thick(v, u):
    """羽根の厚さ（幅に対する割合）"""
    return (0.20 - 0.11 * u) if v["kind"] == AIR else (0.17 - 0.09 * u)


def section(c, th, n=7):
    """羽根の断面: 下が平らに近い翼型。(幅の向き, 厚みの向き)"""
    up, low = [], []
    for i in range(n + 1):
        x = (1 - math.cos(math.pi * i / n)) / 2
        h = 5 * th * (0.2969 * math.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1015 * x ** 4) + 0.004 * x
        up.append(((x - 0.4) * c, (1.5 * h + 0.002) * c))
        low.append(((x - 0.4) * c, -0.5 * h * c))
    return up[::-1] + low[1:]


def angle(v, r):
    """半径 r の所のひねりの角度"""
    return math.atan2(v["pitch"], 2 * math.pi * r)


def blade(v):
    """羽根1枚（+x の向き）"""
    R, r0 = v["d"] / 2, v["hub"] / 2 * 0.72
    n, rings, want = 11, [], 0.0
    hand = -1 if v["left"] else 1
    last = None
    for i in range(n):
        u = i / (n - 1)
        r = r0 + (R - r0) * u
        c, a = max(chord(v, u), 0.02 * R), angle(v, max(r, 0.18 * R))
        pts = [vec(r, hand * (q * math.cos(a) - h * math.sin(a)), q * math.sin(a) + h * math.cos(a)) for q, h in section(c, max(thick(v, u), v["least"] / c * 0.5 if c > 0 else 0))]
        rings.append(pts)
        here = Twist.area([vec(q, h, 0) for q, h in section(c, max(thick(v, u), v["least"] / c * 0.5))])
        if last is not None:
            want += (here + last) / 2 * (R - r0) / (n - 1)
        last = here
    return Twist.twisted(rings, want)


def build(v, step=None):
    one = blade(v)
    R, h = v["d"] / 2, v["hub"] / 2
    a = angle(v, max(h * 0.72, 0.18 * R))
    half = max(chord(v, 0.0) * 0.62 * math.sin(a) + 1.0, 0.45 * h, v["boss"] / 2)               # 軸の筒は、羽根の付け根より長く
    if v["kind"] == SHIP:
        hub = Lathe.turned([("line", (0, -half)), ("line", (h, -half)), ("line", (h * 0.94, half)), ("curve", [(h * 0.72, half + 0.7 * h), (h * 0.4, half + 1.15 * h), (0, half + 1.3 * h)])] if v["nose"] else [("line", q) for q in ((0, -half), (h, -half), (h * 0.94, half), (0, half))])
    elif v["nose"]:                                  # 先の丸いスピナー
        hub = Lathe.turned([("line", (0, -half)), ("line", (h, -half)), ("line", (h, half * 0.4)), ("curve", [(h * 0.9, half * 0.4 + 0.75 * h), (h * 0.55, half * 0.4 + 1.5 * h), (0, half * 0.4 + 1.9 * h)])])
    else:
        hub = Part.makeCylinder(h, 2 * half, vec(0, 0, -half))
    blades = []
    for i in range(v["count"]):
        q = one.copy()
        q.rotate(vec(0, 0, 0), vec(0, 0, 1), 360.0 * i / v["count"])
        blades.append(q)
    body = Kit.join(hub, blades)
    deep = 2 * half * (0.9 if v["nose"] else 2.0)
    body = Kit.carve(body, [Kit.bore_tool(v["shaft"], v["bore"], deep + 2, -half - 2)])
    return [("Propeller", t("プロペラ", "Propeller") if v["kind"] == AIR else t("スクリュー", "Marine propeller"), body, COLORS[v["color"]])]


class PropellerDialog(Kit.KitDialog):
    PICTURE = (380, 380)

    def __init__(self, parent=None):
        super(PropellerDialog, self).__init__(t("プロペラ作成", "Propeller"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("飛行機・ドローン・風車", "Airplane, drone or windmill"), t("船のスクリュー", "Boat propeller")])
        self.spin_d = self.spin(t("直径:", "Diameter:"), 127, 15, 600, 1)
        self.spin_pitch = self.spin(t("ピッチ（1回転で進む長さ）:", "Pitch (advance per turn):"), 76, 5, 800, 1)
        self.spin_count = self.whole(t("羽根の数:", "Number of blades:"), 2, 2, 8)
        self.spin_wide = self.spin(t("羽根の幅（半径に対して）:", "Blade width (of the radius):"), 18, 8, 60, 1, " %", 0)
        self.spin_least = self.spin(t("羽根のいちばん薄い厚さ:", "Minimum blade thickness:"), 0.8, 0.3, 5, 0.1)
        self.chk_left = self.check(t("逆回転用にする（左回り）", "Counter-rotating (left-hand)"))
        self.spin_hub = self.spin(t("中央の筒の直径:", "Hub diameter:"), 14, 4, 120, 1)
        self.spin_boss = self.spin(t("中央の筒の長さ:", "Hub length:"), 9, 2, 120, 1)
        self.spin_shaft = self.spin(t("軸の穴の直径:", "Shaft hole diameter:"), 5, 0.8, 40, 0.1)
        self.combo_bore = self.combo(t("穴の形:", "Hole shape:"), Kit.bore_names())
        self.chk_nose = self.check(t("先を丸くする（スピナー）", "Rounded nose (spinner)"))
        self.combo_color = self.combo(t("色:", "Color:"), [t("黒", "Black"), t("オレンジ", "Orange"), t("金色", "Gold"), t("白", "White"), t("銀色", "Silver")])
        self.spin_rpm = self.whole(t("回転数（めやすの計算用）:", "Speed (for the estimate):"), 8000, 50, 60000, " rpm")
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        rows = ((127, 76, 2, 18, 14, 9, 5, 8000, 0), (40, 42, 3, 38, 11, 13, 4, 3000, 2))[self.combo_kind.currentIndex()]
        was, self._ready = self._ready, False
        for box, x in zip((self.spin_d, self.spin_pitch, self.spin_count, self.spin_wide, self.spin_hub, self.spin_boss, self.spin_shaft, self.spin_rpm), rows):
            box.setValue(x)
        self.combo_color.setCurrentIndex(rows[-1])
        self._ready = was
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "d": self.spin_d.value(), "pitch": self.spin_pitch.value(), "count": self.spin_count.value(), "wide": self.spin_wide.value(), "least": self.spin_least.value(), "left": self.chk_left.isChecked(), "hub": self.spin_hub.value(), "boss": self.spin_boss.value(), "shaft": self.spin_shaft.value(), "bore": self.combo_bore.currentIndex(),
                "nose": self.chk_nose.isChecked(), "color": self.combo_color.currentIndex(), "rpm": self.spin_rpm.value()}

    def status(self):
        v = self.values()
        if v["hub"] > 0.5 * v["d"] or v["hub"] < v["shaft"] + 2:
            return [], [t("中央の筒は、軸の穴より 2 mm 以上太く、直径の半分より細くしてください。", "The hub must be at least 2 mm wider than the hole and under half the diameter.")], False
        room = 2 * math.pi * v["hub"] / 2 / v["count"]
        if chord(v, 0.0) * math.cos(angle(v, v["hub"] / 2)) > 1.25 * room:
            return [], [t("付け根で羽根どうしが重なります。羽根を減らすか、細くするか、筒を太くしてください。", "The blades overlap at the hub. Use fewer or narrower blades, or a larger hub.")], False
        speed, tip = v["pitch"] * v["rpm"] / 60000, math.pi * v["d"] * v["rpm"] / 60000
        inch = f"{v['d'] / 25.4:.1f} × {v['pitch'] / 25.4:.1f}"
        lines = ["<b>" + t(f"{inch} インチ（直径 × ピッチ）", f"{inch} inches (diameter x pitch)") + "</b>", t(f"{v['rpm']} 回転のとき、進む速さは最大で約 {speed:.1f} m/秒、羽根の先は約 {tip:.0f} m/秒です。", f"At {v['rpm']} rpm: about {speed:.1f} m/s forward at most, blade tips at about {tip:.0f} m/s.")]
        notes = ["<b>" + t("回るプロペラは、とても危険です。顔や手を近づけず、割れて飛ぶことも考えて、保護めがねをかけてください。", "A spinning propeller is dangerous. Keep face and hands away and wear eye protection in case it breaks.") + "</b>"]
        if tip > 120 and v["kind"] == AIR:
            notes.append(t("3Dプリントの羽根には速すぎます。市販のプロペラを使ってください。", "Too fast for a 3D-printed blade. Use a commercial propeller."))
        if not 0.4 <= v["pitch"] / v["d"] <= 1.6:
            notes.append(t("ピッチは、直径の 0.4〜1.6 倍がふつうです。", "Pitch is usually 0.4 to 1.6 times the diameter."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        R, h = v["d"] / 2, v["hub"] / 2
        tone = tuple(int(255 * c) for c in COLORS[v["color"]])
        light = tuple(min(255, int(c * 1.25) + 18) for c in tone)
        place, _k = Kit.fit([(-R, -R), (R, R)], width, height)
        Kit.polyline(painter, place, [(R * math.cos(math.pi * i / 45), R * math.sin(math.pi * i / 45)) for i in range(91)], (200, 205, 214), 1)
        hand = -1 if v["left"] else 1
        for i in range(v["count"]):
            b = 2 * math.pi * i / v["count"] + math.pi / 2
            front, back = [], []
            for j in range(25):
                u = j / 24
                r = h * 0.72 + (R - h * 0.72) * u
                c = chord(v, u) * math.cos(angle(v, max(r, 0.18 * R)))
                for out, q in ((front, 0.6 * c), (back, -0.4 * c)):
                    q *= hand
                    out.append((r * math.cos(b) - q * math.sin(b), r * math.sin(b) + q * math.cos(b)))
            Kit.polygon(painter, place, front + back[::-1], tone)
            mid = [((a[0] * 0.55 + c_[0] * 0.45), (a[1] * 0.55 + c_[1] * 0.45)) for a, c_ in zip(front, back)]
            Kit.polygon(painter, place, mid + back[::-1], light, None)
        Kit.polygon(painter, place, Kit.circle(0, 0, h, 48), tone)
        if not v["nose"]:
            Kit.polygon(painter, place, Kit.circle(0, 0, v["shaft"] / 2, 30), (255, 255, 255))


class Tool_MakePropeller:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "propeller.png"), "MenuText": "プロペラ作成",
                "ToolTip": "飛行機やドローンのプロペラと、船のスクリューを作ります。直径・ピッチ・羽根の数・軸の穴の形を決められ、逆回転用もできます。進む速さと羽根の先の速さのめやすが出ます"}

    def Activated(self):
        dlg = PropellerDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("プロペラ作成", "Propeller"), "Propeller", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakePropeller", Tool_MakePropeller())

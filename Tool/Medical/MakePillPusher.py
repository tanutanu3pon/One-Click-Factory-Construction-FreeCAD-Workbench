# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakePillPusher.py
"""薬のシート（PTP）から、錠剤を押し出す道具を作る

シートを横のすき間に入れ、上から棒を押すと、錠剤が下へ落ちる。指先の力がいらず、手のひらで押せる。
"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.55, 0.78, 0.86), (0.95, 0.62, 0.30))
GAP = 9.0                                            # シートを入れるすき間の高さ
GUIDE = 14.0                                         # 棒をまっすぐに保つ、上の部分の厚さ
ROOM = 24.0                                          # 錠剤が落ちる部屋の高さ
FLOOR = 3.0
KNOB = 10.0


def plan(v):
    p = dict(v)
    p["hole"] = v["pill"] + 3.0                      # 落ちる穴
    p["rod"] = v["pill"] + 1.0                       # 押す棒の直径
    p["wide"] = max(44.0, p["hole"] + 24)
    p["slot"] = FLOOR + ROOM + 4.0                   # すき間の下の面
    p["high"] = p["slot"] + GAP + GUIDE
    p["push"] = GUIDE + GAP + 3.0 + 1.0              # 棒の長さ。押し切ると、すき間の下へ 3 mm 出る
    return p


def body(p):
    """y = 0 が穴の中心。奥は +y、手前は -y"""
    w, front = p["wide"], p["wide"] / 2
    back = p["reach"] + 8.0
    block = Kit.slab(-w / 2, -front, w, front + back, p["high"], 6)
    tools = [Part.makeBox(w + 2, front + p["reach"] + 1, GAP, vec(-w / 2 - 1, -front - 1, p["slot"])),
             Part.makeCylinder(p["hole"] / 2, 8, vec(0, 0, p["slot"] - 6)), Part.makeCylinder(p["rod"] / 2 + 0.3, GUIDE + 2, vec(0, 0, p["slot"] + GAP - 1)),
             Part.makeBox(w - 10, front + p["hole"] / 2 + 3 + 1, ROOM, vec(-w / 2 + 5, -front - 1, FLOOR))]
    return Kit.carve(block, tools)


def pusher(p):
    """つまみを下にして印刷する向き"""
    r = min(p["wide"] / 2, 24.0)
    knob = Kit.join(Part.makeCylinder(r, KNOB - 2.5, vec(0, 0, 2.5)), [Part.makeCone(r - 2.5, r, 2.5)])
    rod = Part.makeCylinder(p["rod"] / 2, p["push"] - 1.0, vec(0, 0, KNOB))
    tip = Part.makeCone(p["rod"] / 2, p["rod"] / 2 - 1.0, 1.0, vec(0, 0, KNOB + p["push"] - 1.0))
    return Kit.join(knob, [rod, tip])


def build(p, step=None):
    one, two = body(p), pusher(p)
    if p["set"]:
        two.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        two.translate(vec(0, 0, p["high"] + KNOB + GUIDE * 0.6 + GAP))
    else:
        one.rotate(vec(0, 0, 0), vec(1, 0, 0), -90)                                     # 奥の面を下にすると、支えなしで印刷できる
        one.translate(vec(0, 0, p["reach"] + 8.0))
        two.translate(vec(p["wide"] / 2 + 32, -p["high"] / 2, 0))
    return [("PillPusher_Body", t("本体", "Body"), one, COLORS[0]), ("PillPusher_Button", t("押す棒", "Push button"), two, COLORS[1])]


class PillPusherDialog(Kit.KitDialog):
    PICTURE = (380, 320)

    def __init__(self, parent=None):
        super(PillPusherDialog, self).__init__(t("錠剤の押し出し器作成", "Blister Pill Popper"), parent)
        self.spin_pill = self.spin(t("錠剤・カプセルの大きさ（長いほう）:", "Pill or capsule size (longest side):"), 10, 5, 24, 1)
        self.spin_reach = self.spin(t("シートが奥へ入る長さ:", "How far the blister slides in:"), 26, 12, 60, 1)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"pill": self.spin_pill.value(), "reach": self.spin_reach.value(), "set": self.chk_set.isChecked()}

    def status(self):
        p = plan(self.values())
        lines = ["<b>" + t(f"本体 {p['wide']:.0f} × {p['wide'] / 2 + p['reach'] + 8:.0f} × {p['high']:.0f} mm・落ちる穴 {p['hole']:.0f} mm", f"Body {p['wide']:.0f} x {p['wide'] / 2 + p['reach'] + 8:.0f} x {p['high']:.0f} mm, drop hole {p['hole']:.0f} mm") + "</b>",
                 t("ふくらんだ側を上にしてシートを差し込み、手のひらで棒を押します。錠剤は下の部屋に落ちます。", "Slide the blister in with the bubbles up and press the button with your palm. The pill drops into the room below.")]
        notes = [t("錠剤は、飲む直前に出してください。割れやすい薬や、押すと傷む薬もあります。迷ったら薬剤師に聞いてください。", "Take pills out just before use. Some break or spoil when pressed. Ask your pharmacist if unsure."),
                 t("シートを1つずつ切り離したまま飲み込む事故があります。シートは切らずに使ってください。", "People have swallowed blister pieces by accident. Do not cut the blister into single pieces."), Kit.not_medical()]
        return lines, notes, True

    def paint(self, painter, width, height):
        """横から見た断面"""
        p = plan(self.values())
        front, back, hole = -p["wide"] / 2, p["reach"] + 8, p["hole"] / 2
        up = GUIDE * 0.6 + GAP
        place, _k = Kit.fit([(front, 0), (back, p["high"] + up + KNOB)], width, height)
        blue, orange, white = (140, 199, 219), (242, 158, 77), (255, 255, 255)
        Kit.polygon(painter, place, Kit.box(front, 0, back, p["high"]), blue)
        Kit.polygon(painter, place, Kit.box(front, FLOOR, hole + 3, FLOOR + ROOM), white)
        Kit.polygon(painter, place, Kit.box(-hole, FLOOR + ROOM, hole, p["slot"]), white)
        Kit.polygon(painter, place, Kit.box(front, p["slot"], p["reach"], p["slot"] + GAP), white)
        Kit.polygon(painter, place, Kit.box(front - 6, p["slot"] + 1, p["reach"] - 2, p["slot"] + 2), (190, 195, 202))
        Kit.polygon(painter, place, Kit.box(-p["pill"] / 2, p["slot"] + 2, p["pill"] / 2, p["slot"] + 6), (250, 250, 250))
        r, z = p["rod"] / 2, p["high"] + up
        Kit.polygon(painter, place, Kit.box(-r, z - p["push"], r, z), orange)
        Kit.polygon(painter, place, Kit.box(-min(p["wide"] / 2, 24), z, min(p["wide"] / 2, 24), z + KNOB), orange)


class Tool_MakePillPusher:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pill_pusher.png"), "MenuText": "錠剤の押し出し器作成",
                "ToolTip": "薬のシートから錠剤を押し出す道具を作ります。シートを差し込み、手のひらで棒を押すだけで、錠剤が下の部屋に落ちます"}

    def Activated(self):
        dlg = PillPusherDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("錠剤の押し出し器作成", "Blister Pill Popper"), "PillPusher", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePillPusher", Tool_MakePillPusher())

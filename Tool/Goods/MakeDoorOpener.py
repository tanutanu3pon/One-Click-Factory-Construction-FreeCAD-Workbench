# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Goods/MakeDoorOpener.py
"""ドアオープナー。手でさわらずに引っかける物・足で開ける物・ひじで開ける物"""
import math

import FreeCADGui
import Part

import Core.Charm as Charm
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

CARRY, FOOT, ELBOW = range(3)
COLORS = ((0.88, 0.70, 0.36), (0.20, 0.45, 0.80), (0.25, 0.26, 0.28), (0.92, 0.92, 0.90), (0.90, 0.35, 0.30))


def carry(v):
    """持ち歩く物: 指の輪、ボタンを押す先、取っ手に引っかけるかぎ。横に寝かせた板"""
    r, w, th = v["finger"] / 2, 7.0, v["thick"]
    R, hook = r + w, v["hook"] / 2
    L = R + hook + w + 14                            # 輪の中心から、かぎの中心まで
    grip = Part.makeCylinder(R, th)
    stem = Part.makeBox(L, 2 * w, th, vec(0, -R, 0))
    ring = Kit.hook_ring(hook, w, 110, th, -115)     # 口は下（-y）の奥へ向ける
    ring.translate(vec(L, -R + 2 * w + hook - 1, 0))
    tip = Kit.join(Part.makeBox(22, 9, th, vec(-R - 16, -4.5, 0)), [Part.makeCylinder(4.5, th, vec(-R - 16, 0, 0))])
    body = Kit.join(grip, [stem, ring, tip])
    return Kit.carve(body, [Part.makeCylinder(r, th + 2, vec(0, 0, -1)), Part.makeCylinder(2.2, th + 2, vec(R + 7, -R + w, -1))])


def foot(v):
    """ドアの下に付ける物: 板がドアに付き、前へ出た段を靴で引く。ドアの面が y = 0"""
    W, H, out, th = v["wide"], 95.0, 62.0, v["thick"]
    plate = Kit.slab(-W / 2, 0, W, H, th, 10)
    plate.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)     # 立てる。厚みは -y の側
    step = Kit.slab(-W / 2, -out, W, out, th, 12)
    lip = Part.makeBox(W - 24, th, 9, vec(-W / 2 + 12, -out, 0))
    ribs = []
    for x in (-W / 2, W / 2 - th):                   # 両はしの三角の補強
        ring = [vec(x, -0.1, 0.5), vec(x, -out * 0.75, 0.5), vec(x, -out * 0.75, th), vec(x, -th, H * 0.6), vec(x, -0.1, H * 0.6)]
        ribs.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(th, 0, 0)))
    grips = [Part.makeBox(W - 2 * th - 8, 2, 1.5 + th, vec(-W / 2 + th + 4, -out * (0.35 + 0.13 * i), 0)) for i in range(4)]
    body = Kit.join(plate, [step, lip] + ribs + grips)
    screws = []
    for x in (-W / 2 + th + 9, W / 2 - th - 9):
        for z in (H - 12, H * 0.62 if W < 60 else H * 0.5):
            screws += [Part.makeCylinder(2.3, th + 4, vec(x, 2, z), vec(0, -1, 0)), Part.makeCone(2.3, 4.6, 2.4, vec(x, -th + 2.3, z), vec(0, -1, 0)), Part.makeCylinder(4.6, out, vec(x, -th - 0.05, z), vec(0, -1, 0))]
    return Kit.carve(body, screws)


def elbow(v):
    """レバーハンドルに付ける物: レバーを2枚ではさみ、上のくぼみにひじをのせて押し下げる。レバーは x の向き、厚みが z"""
    a, b, th, L, wing, R = v["lever_h"] + 0.8, v["lever_t"] + 0.8, v["thick"], 46.0, 13.0, 46.0
    deep, wide = b / 2 + th, a + 2 * wing
    bolts = [Part.makeCylinder(2.2, 2 * deep + 20, vec(x, s * (a + wing) / 2, -10)) for x in (-L / 4, L / 4) for s in (-1, 1)]
    back, front = Kit.slab(-L / 2, -wide / 2, L, wide, deep, 5), Kit.slab(-L / 2, -wide / 2, L, wide, deep, 5).translated(vec(0, 0, deep))
    yc = wide / 2 + R * math.sin(math.radians(58)) + th + 3                                    # ひじの受けの弧の中心
    arc = [math.radians(-58 + 116 * i / 24) for i in range(25)]
    ring = [(yc + (R + th) * math.sin(q), R + th - (R + th) * math.cos(q)) for q in arc] + [(yc + R * math.sin(q), R + th - R * math.cos(q)) for q in arc[::-1]]
    ring = [vec(-L / 2, y, z) for y, z in ring]
    pad = Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(L, 0, 0))
    neck = Part.makeBox(L * 0.8, yc - wide / 2 + 4, th, vec(-L * 0.4, wide / 2 - 4, 0))
    room = Part.makeBox(L + 2, a, b, vec(-L / 2 - 1, -a / 2, th))
    back = Kit.carve(Kit.join(back, [pad, neck]), [room] + bolts)
    return [("Opener_Body", t("ひじの受け（後ろ）", "Arm rest (rear half)"), back), ("Opener_Clamp", t("押さえ（前）", "Clamp (front half)"), Kit.carve(front, [room] + bolts))]


def build(v, step=None):
    c = COLORS[v["color"]]
    if v["kind"] == CARRY:
        return [("Opener_Body", t("ドアオープナー", "Door opener"), carry(v), c)]
    if v["kind"] == FOOT:
        return [("Opener_Body", t("足で開けるドアオープナー", "Foot door opener"), foot(v), c)]
    return [(a, b, s, c) for a, b, s in elbow(v)]


class DoorOpenerDialog(Kit.KitDialog):
    PICTURE = (400, 320)

    def __init__(self, parent=None):
        super(DoorOpenerDialog, self).__init__(t("ドアオープナー作成", "Door Opener"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("持ち歩く（引っかける・ボタンを押す）", "Carry-around (hook and button pusher)"), t("足で開ける（ドアの下に付ける）", "Foot pull (fixed to the door bottom)"), t("ひじで開ける（レバーに付ける）", "Elbow rest (fixed to the lever)")])
        self.spin_thick = self.spin(t("厚さ:", "Thickness:"), 6, 3, 12, 0.5)
        self.spin_finger = self.spin(t("指の輪の内径:", "Finger ring inner diameter:"), 25, 16, 40, 1)
        self.spin_hook = self.spin(t("かぎの内側の幅:", "Hook opening:"), 24, 12, 45, 1)
        self.spin_wide = self.spin(t("足で引く板の幅:", "Foot plate width:"), 80, 50, 150, 5)
        self.spin_h = self.spin(t("レバーの高さ（縦の幅）:", "Lever height:"), 20, 8, 40, 1)
        self.spin_t = self.spin(t("レバーの厚さ（手前から奥）:", "Lever thickness (front to back):"), 14, 5, 35, 1)
        self.combo_color = self.combo(t("色:", "Color:"), [t("金色", "Gold"), t("青", "Blue"), t("黒", "Black"), t("白", "White"), t("赤", "Red")])
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        self.spin_thick.setValue((6, 5, 4)[self.combo_kind.currentIndex()])
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "thick": self.spin_thick.value(), "finger": self.spin_finger.value(), "hook": self.spin_hook.value(), "wide": self.spin_wide.value(), "lever_h": self.spin_h.value(), "lever_t": self.spin_t.value(), "color": self.combo_color.currentIndex()}

    def status(self):
        v = self.values()
        k = v["kind"]
        for boxes, n in (((self.spin_finger, self.spin_hook), CARRY), ((self.spin_wide,), FOOT), ((self.spin_h, self.spin_t), ELBOW)):
            for box in boxes:
                box.setEnabled(k == n)
        notes = []
        if k == CARRY:
            lines = [t("かぎで取っ手を引き、先のとがった所でエレベーターのボタンや電気のスイッチを押します。", "Pull handles with the hook and press buttons and switches with the tip."), t("小さな穴に、キーホルダーの輪を通せます。", "A key ring fits through the small hole.")]
            notes = [t("使ったあとは、洗うか消毒してください。金属で作ると、電気のスイッチやコンセントで感電するおそれがあります。", "Wash or disinfect it after use. A metal one can conduct electricity near switches and outlets.")]
        elif k == FOOT:
            lines = [t("ドアを手前に引くほうの面の、床から少し上に、木ねじ（4 mm）4本で付けます。", "Fix it just above the floor on the pull side with four 4 mm wood screws.")]
            notes = [t("ドアノブやラッチのないドア（押し引きするだけのドア）で使えます。", "Works on doors without a latch."), t("つまずかないように、通路の側には付けないでください。防火ドアには穴をあけないでください。", "Place it where nobody trips. Do not drill into fire doors."), t("樹脂で作るときは、厚さ 6 mm 以上がおすすめです。", "For plastic, 6 mm or thicker is recommended.")]
        else:
            lines = [t("M4 のボルトとナット4組で、レバーを前後からはさみます。", "Clamp the lever front and back with four M4 bolts and nuts."), t("上のくぼみにひじをのせて、下へ押して開けます。", "Rest your forearm in the curve and push down.")]
            notes = [t("レバーの寸法を、ノギスで測って入れてください。ゆるいときは、ゴムの板をはさみます。", "Measure the lever with calipers. Add a rubber sheet if it is loose.")]
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        k, th, tone = v["kind"], v["thick"], tuple(int(255 * c) for c in COLORS[v["color"]])
        if k == CARRY:
            r, w = v["finger"] / 2, 7
            R, hook = r + w, v["hook"] / 2
            L = R + hook + w + 14
            cy = -R + 2 * w + hook - 1
            place, _k = Kit.fit([(-R - 21, -R - 2), (L + hook + w, max(R, cy + hook + w))], width, height)
            Kit.polygon(painter, place, Kit.box(-R - 16, -4.5, 0, 4.5), tone, None)
            Kit.polygon(painter, place, Kit.circle(-R - 16, 0, 4.5, 20), tone, None)
            Kit.polygon(painter, place, Kit.box(0, -R, L, -R + 2 * w), tone, None)
            arc = [math.radians(-115 + 180 + 55 + 250 * i / 30) for i in range(31)]
            Kit.polygon(painter, place, [(L + (hook + w) * math.cos(a), cy + (hook + w) * math.sin(a)) for a in arc] + [(L + hook * math.cos(a), cy + hook * math.sin(a)) for a in arc[::-1]], tone, None)
            Kit.polygon(painter, place, Kit.circle(0, 0, R, 48), tone, None)
            Kit.polygon(painter, place, Kit.circle(0, 0, r, 48), (255, 255, 255), None)
            Kit.polygon(painter, place, Kit.circle(R + 7, -R + w, 2.2, 16), (255, 255, 255), None)
        elif k == FOOT:
            place, _k = Kit.fit([(-90, -12), (70, 135)], width, height)
            Kit.polygon(painter, place, Kit.box(0, 8, 36, 135), (206, 172, 128))
            Kit.polygon(painter, place, Kit.box(-95, -12, 75, 0), (170, 172, 176), None)
            Kit.polygon(painter, place, [(0, 10), (-62, 10), (-62, 19), (-62 + th, 19), (-62 + th, 10 + th), (-46, 10 + th), (-th, 67), (-th, 105), (0, 105)], tone)
            for z in (93, 57 if v["wide"] >= 60 else 69):
                Kit.polygon(painter, place, Kit.box(-th, z - 2, 24, z + 2), (120, 126, 134))
            Kit.polygon(painter, place, [(-88, 2), (-20, 2), (-14, 8), (-26, 10), (-40, 30), (-62, 36), (-88, 36)], None, (90, 130, 190))
        else:
            a, b = v["lever_h"] + 0.8, v["lever_t"] + 0.8
            place, _k = Kit.fit([(-15, -a / 2 - 18), (b + 2 * th + 62, a / 2 + 85)], width, height)
            Kit.polygon(painter, place, Kit.box(0, -a / 2 - 13, b + 2 * th, a / 2 + 13), tone)
            Kit.polygon(painter, place, Kit.box(th, -a / 2, th + b, a / 2), (196, 200, 206))
            cy, R = a / 2 + 13 + 24, 46
            arc = [math.radians(180 - 58 + 116 * i / 20) for i in range(21)]
            Kit.polygon(painter, place, [(R + th + (R + th) * math.cos(q), cy + (R + th) * math.sin(q)) for q in arc] + [(R + th + R * math.cos(q), cy + R * math.sin(q)) for q in arc[::-1]], tone)
            for y in (-a / 2 - 6.5, a / 2 + 6.5):
                Kit.polygon(painter, place, Kit.box(-3, y - 2, b + 2 * th + 4, y + 2), (120, 126, 134))


class Tool_MakeDoorOpener:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "door_opener.png"), "MenuText": "ドアオープナー作成",
                "ToolTip": "手でさわらずにドアを開ける道具を作ります。取っ手に引っかける携帯用、ドアの下に付けて靴で引く物、レバーに付けてひじで押す物の3種類です"}

    def Activated(self):
        dlg = DoorOpenerDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("ドアオープナー作成", "Door Opener"), "DoorOpener", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeDoorOpener", Tool_MakeDoorOpener())

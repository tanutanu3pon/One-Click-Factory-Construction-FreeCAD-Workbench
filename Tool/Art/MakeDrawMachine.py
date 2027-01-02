# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Art/MakeDrawMachine.py
"""小さな歯車のつまみを回すと、きれいな模様を描く機械（お絵かきマシン）を作る

歯数の違う2つの歯車のピンに腕をつなぎ、腕が重なる所にペンを差す。歯数が1つ違うと、模様が少しずつずれて広がる。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Tool.MechElec.MakeSpurGears import outline

COLORS = ((0.34, 0.40, 0.50), (0.95, 0.62, 0.24), (0.30, 0.62, 0.80), (0.88, 0.36, 0.42))
MODULE, FACE = 2.0, 6.0                              # 歯車の大きさと厚さ
DRIVE = 20                                           # つまみの付いた、回す歯車の歯数
POST, SCREW = 3.5, 1.7                               # 歯車の軸と、腕を留める M3 のねじ穴の半径


def holes(z):
    """腕を付けられる穴の、中心からの長さの一覧"""
    top = MODULE * z / 2 - 6.5
    return [10.0 + 4.0 * i for i in range(int((top - 10.0) / 4.0) + 1)]


def plan(v):
    p = dict(v)
    p["far"] = MODULE * (v["z1"] + v["z2"]) / 2 + 0.3
    p["up"] = MODULE * (v["z1"] + DRIVE) / 2 + 0.3   # 回す歯車は、歯車1の奥。腕は手前にしか来ないので、つまみに当たらない
    for k in ("1", "2"):
        rows = holes(v["z" + k])
        p["pin" + k] = rows[min(v["hole" + k], len(rows)) - 1]
    return p


def pen(p, turn):
    """歯車1を turn（ラジアン）回したときの、ペンの位置"""
    a, b = turn, math.pi - turn * p["z1"] / p["z2"] + math.radians(p["shift"])
    x1, y1 = p["pin1"] * math.cos(a), p["pin1"] * math.sin(a)
    x2, y2 = p["far"] + p["pin2"] * math.cos(b), p["pin2"] * math.sin(b)
    dx, dy = x2 - x1, y2 - y1
    d = math.hypot(dx, dy)
    f = (d * d + p["arm1"] ** 2 - p["arm2"] ** 2) / (2 * d)
    h = math.sqrt(max(p["arm1"] ** 2 - f * f, 0.0))
    return x1 + dx / d * f + dy / d * h, y1 + dy / d * f - dx / d * h


def rounds(p):
    """模様が元に戻るまでに、歯車1が回る回数"""
    return p["z2"] // math.gcd(p["z1"], p["z2"])


def curve(p, most=2400):
    n = rounds(p)
    m = min(most, max(120, n * 72))
    return [pen(p, 2 * math.pi * n * i / m) for i in range(m)]


def reach(p):
    """腕がいつも届くか。(いちばん近い, いちばん遠い) ピンの間"""
    return p["far"] - p["pin1"] - p["pin2"], p["far"] + p["pin1"] + p["pin2"]


def gear(z):
    tools = [Part.makeCylinder(POST + 0.25, FACE + 2, vec(0, 0, -1))]
    for k in range(3):                               # 穴の列を3つの向きに付けて、模様の始まりを変えられるようにする
        a = 2 * math.pi * k / 3
        tools += [Part.makeCylinder(1.25, FACE + 2, vec(q * math.cos(a), q * math.sin(a), -1)) for q in holes(z)]
    return Kit.carve(Kit.plate(outline(MODULE, z, 0.25), FACE), tools)


def arm(long, pen_r):
    """腕。片方がねじ穴、片方がペンの輪"""
    line = [(0.0, 0.0), (long, 0.0)]
    end = Part.makeCylinder(pen_r + 4.0, 4.0, vec(long, 0, 0))
    end.rotate(vec(long, 0, 0), vec(0, 0, 1), 180)   # 円柱の継ぎ目の線を、腕の中へ隠す。外に出ると、穴をあけたとき形が崩れる
    body = Kit.join(Kit.plate(Kit.ribbon(line, 9.0), 4.0), [Part.makeCylinder(6.0, 4.0), end])
    return Kit.carve(body, [Part.makeCylinder(SCREW, 6, vec(0, 0, -1)), Part.makeCylinder(pen_r, 6, vec(long, 0, -1))])


def build(p, step=None):
    r1, r2, far = MODULE * p["z1"] / 2 + 4, MODULE * p["z2"] / 2 + 4, p["far"]
    top = max(r2, p["up"] + DRIVE + 4.0)
    plate = Kit.slab(-r1 - 12, -14.0, r1 + far + r2 + 24, top + 16.0, 4.0, 8)
    base = Kit.join(plate, [Part.makeCylinder(q, h, vec(x, y, z)) for x, y in ((0.0, 0.0), (far, 0.0), (0.0, p["up"])) for q, h, z in ((POST + 3.0, 1.5, 3.9), (POST, FACE + 1.7, 3.9))])
    base = Kit.carve(base, [Part.makeCylinder(2.2, 6, vec(x, y, -1)) for x in (-r1 - 5, far + r2 + 5) for y in (-7.0, top - 5.0)])
    one, two = gear(p["z1"]), gear(p["z2"])
    small = Kit.carve(Kit.plate(outline(MODULE, DRIVE, 0.25), FACE), [Part.makeCylinder(POST + 0.25, FACE + 2, vec(0, 0, -1))])
    small = Kit.join(small, [Part.makeCylinder(4.5, 30.0, vec(11.0, 0, FACE - 1.0))])
    size = p["pen"] / 2 + 0.2
    a1, a2 = arm(p["arm1"], size), arm(p["arm2"], size)
    if step:
        step(70)
    z = 5.5
    if p["set"]:
        shift = math.degrees(math.pi + math.pi / p["z2"])                                 # 歯がかみ合う向き
        off = 90.0 % (360.0 / p["z1"])               # 歯車1の、真上にいちばん近い歯とのずれ
        small.rotate(vec(0, 0, 0), vec(0, 0, 1), 270.0 + off * p["z1"] / DRIVE + 180.0 / DRIVE)
        small.translate(vec(0, p["up"], z))
        one.translate(vec(0, 0, z))
        two.rotate(vec(0, 0, 0), vec(0, 0, 1), shift)
        two.translate(vec(far, 0, z))
        x, y = pen(p, 0.0)
        b = math.pi + math.radians(p["shift"])
        for q, (u, w), h in ((a1, (p["pin1"], 0.0), z + FACE + 0.5), (a2, (far + p["pin2"] * math.cos(b), p["pin2"] * math.sin(b)), z + FACE + 5.0)):
            q.rotate(vec(0, 0, 0), vec(0, 0, 1), math.degrees(math.atan2(y - w, x - u)))
            q.translate(vec(u, w, h))
    else:
        y = top + 20
        one.translate(vec(0, y + r1, 0))
        two.translate(vec(r1 + r2 + 12, y + r2, 0))
        small.translate(vec(r1 + 2 * r2 + 44, y + 24, 0))
        a1.translate(vec(0, -30, 0))
        a2.translate(vec(0, -52, 0))
    return [("DrawMachine_Base", t("台", "Base"), base, COLORS[0]), ("DrawMachine_Gear_1", t("歯車1", "Gear 1"), one, COLORS[1]), ("DrawMachine_Gear_2", t("歯車2", "Gear 2"), two, COLORS[2]), ("DrawMachine_Drive", t("回す歯車（つまみ付き）", "Drive gear (with knob)"), small, COLORS[3]),
            ("DrawMachine_Arm_1", t("腕1", "Arm 1"), a1, COLORS[3]), ("DrawMachine_Arm_2", t("腕2", "Arm 2"), a2, COLORS[3])]


class DrawMachineDialog(Kit.KitDialog):
    PICTURE = (420, 420)

    def __init__(self, parent=None):
        super(DrawMachineDialog, self).__init__(t("お絵かきマシン作成", "Drawing Machine"), parent)
        self.spin_z1 = self.whole(t("歯車1の歯数:", "Teeth, gear 1:"), 36, 24, 70)
        self.spin_z2 = self.whole(t("歯車2の歯数:", "Teeth, gear 2:"), 37, 24, 70)
        self.spin_hole1 = self.whole(t("腕1を付ける穴（内側から何番目）:", "Hole for arm 1 (counted from the inside):"), 3, 1, 14)
        self.spin_hole2 = self.whole(t("腕2を付ける穴（内側から何番目）:", "Hole for arm 2 (counted from the inside):"), 4, 1, 14)
        self.combo_shift = self.combo(t("歯車2の、穴の列:", "Row of holes on gear 2:"), ["1", "2", "3"])
        self.spin_arm1 = self.spin(t("腕1の長さ:", "Length of arm 1:"), 120, 60, 200, 5)
        self.spin_arm2 = self.spin(t("腕2の長さ:", "Length of arm 2:"), 120, 60, 200, 5)
        self.spin_pen = self.spin(t("ペンの太さ:", "Pen diameter:"), 10, 5, 16, 0.5)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"z1": self.spin_z1.value(), "z2": self.spin_z2.value(), "hole1": self.spin_hole1.value(), "hole2": self.spin_hole2.value(), "shift": 120.0 * self.combo_shift.currentIndex(), "arm1": self.spin_arm1.value(), "arm2": self.spin_arm2.value(),
                "pen": self.spin_pen.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        n = rounds(p)
        near, far = reach(p)
        row = curve(p, 1200)
        w, h = max(x for x, _y in row) - min(x for x, _y in row), max(y for _x, y in row) - min(y for _x, y in row)
        lines = ["<b>" + t(f"つまみを {n * p['z1'] / DRIVE:.0f} 回まわすと、模様が完成します・大きさ 約 {w:.0f} × {h:.0f} mm", f"The pattern closes after {n * p['z1'] / DRIVE:.0f} turns of the knob, size about {w:.0f} x {h:.0f} mm") + "</b>",
                 t("腕を付ける穴と、歯車の組み合わせを変えると、まったく違う模様になります。上の絵が、描ける模様です。", "Change the holes and gears for completely different patterns. The picture shows what it will draw."),
                 t("動画のこつ: 真上から早送りで撮ると、模様が育っていく気持ちよい映像になります。ペンの色を途中で替えるのもおすすめです。", "Video idea: film from straight above and speed it up. Change the pen color along the way.")]
        notes, good = [], True
        if far > v["arm1"] + v["arm2"] - 4 or near < abs(v["arm1"] - v["arm2"]) + 4:
            notes.append(t("腕の長さが合わず、途中で動かなくなります。腕を長くするか、内側の穴に付けてください。", "The arms do not reach all the way round. Use longer arms or inner holes."))
            good = False
        elif max(y for _x, y in row) > -22.0 - v["pen"] / 2:
            notes.append(t("ペンが台に当たります。腕を長くするか、内側の穴に付けてください。", "The pen hits the base. Use longer arms or inner holes."))
            good = False
        if n < 4:
            notes.append(t("すぐに元へ戻る、単純な模様になります。歯数を1つずらすと、細かい模様になります。", "This repeats quickly and gives a simple pattern. Change one gear by a single tooth for a finer one."))
        notes.append(t("台を、4つの穴で板に留めるか、両面テープで机に貼ります。腕は M3 × 12 のねじで、ゆるめに留めます。", "Screw the base to a board or stick it to the table. Attach the arms loosely with M3 x 12 screws."))
        if max(MODULE * (p["z1"] + p["z2"] / 2) + MODULE * p["z2"] / 2 + 20, max(v["arm1"], v["arm2"])) > 215:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        row = curve(p)
        r1, r2, far = MODULE * p["z1"] / 2, MODULE * p["z2"] / 2, p["far"]
        place, _k = Kit.fit([(-r1, p["up"] + DRIVE), (far + r2, r2)] + row, width, height)
        Kit.polygon(painter, place, Kit.circle(0, 0, r1, 60), (250, 206, 148))
        Kit.polygon(painter, place, Kit.circle(far, 0, r2, 60), (160, 206, 226))
        Kit.polygon(painter, place, Kit.circle(0, p["up"], DRIVE, 40), (244, 176, 184))
        Kit.polygon(painter, place, Kit.circle(0, p["up"] + 11, 4.5), (214, 90, 104))
        Kit.polygon(painter, place, row, None, (70, 60, 130))
        x, y = pen(p, 0.0)
        b = math.pi + math.radians(p["shift"])
        for u, w in ((p["pin1"], 0.0), (far + p["pin2"] * math.cos(b), p["pin2"] * math.sin(b))):
            Kit.polygon(painter, place, Kit.ribbon([(u, w), (x, y)], 5.0), (236, 130, 142))
        Kit.polygon(painter, place, Kit.circle(x, y, p["pen"] / 2), (90, 90, 100))


class Tool_MakeDrawMachine:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "draw_machine.png"), "MenuText": "お絵かきマシン作成",
                "ToolTip": "つまみを回すと、きれいな模様を描く機械を作ります。歯車と穴を変えると模様が変わり、描ける模様を作る前に見られます"}

    def Activated(self):
        dlg = DrawMachineDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("お絵かきマシン作成", "Drawing Machine"), "DrawMachine", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeDrawMachine", Tool_MakeDrawMachine())

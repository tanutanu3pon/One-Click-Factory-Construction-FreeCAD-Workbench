# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Model/MakeModelTire.py
"""模型のタイヤとホイール。車軸の向きが y、地面が z = 0"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

SLICK, ROAD, VEE, BLOCK = range(4)
FIVE, TEN, DISC, MESH = range(4)
COLORS = ((0.80, 0.81, 0.84), (0.20, 0.20, 0.22), (0.90, 0.74, 0.36), (0.95, 0.95, 0.94), (0.80, 0.18, 0.16))


def tire(v):
    """タイヤ。軸が z、幅のまん中が z = 0"""
    R, r, h = v["d"] / 2, v["rim"] / 2, v["wide"] / 2
    c = min(0.35 * (R - r), 0.7 * h)                 # 肩の丸み
    lip = min(0.10 * v["wide"], 0.3 * (R - r))
    path = [("line", (r, -h + lip)), ("line", (r + lip * 0.5, -h)), ("arc", (R - c * 0.45, -h + c * 0.08), (R - 0.02 * R, -h + c))]
    top = R
    if v["tread"] in (ROAD, VEE):                    # まわりのみぞ
        n, g, deep = (4 if v["wide"] > 0.45 * R else 3) if v["tread"] == ROAD else 1, 0.05 * v["wide"], 0.035 * v["d"]
        flat = 2 * (h - c)
        path.append(("line", (top, -h + c)))
        for i in range(n):
            z = -flat / 2 + flat * (i + 0.5) / n if n > 1 else 0.0
            path += [("line", (top, z - g)), ("line", (top - deep, z - g * 0.6)), ("line", (top - deep, z + g * 0.6)), ("line", (top, z + g))]
        path += [("line", (top, h - c)), ("line", (R - 0.02 * R, h - c))]
    else:
        path += [("line", (top, -h + c)), ("line", (top, h - c)), ("line", (R - 0.02 * R, h - c))]
    path += [("arc", (R - c * 0.45, h - c * 0.08), (r + lip * 0.5, h)), ("line", (r, h - lip))]
    body = Lathe.turned(path)
    cuts = []
    if v["tread"] in (VEE, BLOCK, ROAD):             # 横のみぞ
        n = {ROAD: 28, VEE: 22, BLOCK: 18}[v["tread"]]
        g = {ROAD: 0.018, VEE: 0.035, BLOCK: 0.075}[v["tread"]] * v["d"]
        deep = {ROAD: 0.025, VEE: 0.035, BLOCK: 0.06}[v["tread"]] * v["d"]
        for i in range(n):
            for s in (-1, 1):
                one = Part.makeBox(4 * deep, g, h * 1.3, vec(R - deep, -g / 2, h * 0.28 if v["tread"] != VEE else 0.0))
                if v["tread"] == VEE:                # ハの字
                    one.rotate(vec(R, 0, 0), vec(1, 0, 0), -32)
                if s < 0:
                    one.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
                a = 360.0 * (i + (0.5 if s < 0 and v["tread"] != VEE else 0.0)) / n
                one.rotate(vec(0, 0, 0), vec(0, 0, 1), a)
                cuts.append(one)
        if v["tread"] == BLOCK:                      # まん中にも、短いみぞ
            for i in range(n):
                one = Part.makeBox(4 * deep, g * 0.8, h * 0.56, vec(R - deep, -g * 0.4, -h * 0.28))
                one.rotate(vec(0, 0, 0), vec(0, 0, 1), 360.0 * (i + 0.25) / n)
                cuts.append(one)
    return Kit.carve(body, cuts)


def wheel(v):
    """ホイール。表が -z の側（外へ向く側）"""
    r, h, w = v["rim"] / 2 - 0.05, v["wide"] / 2, max(0.05 * v["rim"], 0.9)
    lip = min(0.10 * v["wide"], 0.3 * (v["d"] / 2 - r))
    ring = [(r - w, -h + lip * 0.2), (r + lip * 0.30, -h + lip * 0.2), (r, -h + lip), (r, h - lip), (r + lip * 0.30, h - lip * 0.2), (r - w, h - lip * 0.2)]
    rim = Lathe.turned([("line", q) for q in ring])
    hub = max(v["shaft"] / 2 + 1.2, 0.17 * r)
    z0 = -h + lip * 0.6 + v["dish"] / 100 * v["wide"] * 0.5
    th = max(0.10 * v["wide"], 1.0)
    face = []
    if v["spoke"] == DISC:
        face.append(Part.makeCylinder(r - w / 2, th, vec(0, 0, z0)))
    else:
        n = {FIVE: 5, TEN: 10, MESH: 8}[v["spoke"]]
        for i in range(n):
            a0 = 360.0 * i / n + 90
            wide0, wide1 = {FIVE: (0.34, 0.22), TEN: (0.13, 0.10), MESH: (0.11, 0.08)}[v["spoke"]]
            quad = [(0, -wide0 * r / 2), (r - w / 2, -wide1 * r / 2), (r - w / 2, wide1 * r / 2), (0, wide0 * r / 2)]
            if v["spoke"] == MESH:                   # ななめに交わる細い棒
                for s in (-1, 1):
                    one = Kit.plate([(x, y) for x, y in ((-0.1 * r, -0.05 * r), (r * 0.9, -0.04 * r), (r * 0.9, 0.04 * r), (-0.1 * r, 0.05 * r))], th, z0)
                    one.rotate(vec(0, 0, 0), vec(0, 0, 1), s * 16)
                    one.translate(vec(0.10 * r, -s * 0.16 * r, 0))
                    one.rotate(vec(0, 0, 0), vec(0, 0, 1), a0)
                    face.append(one.common(Part.makeCylinder(r - w / 2, 4 * th, vec(0, 0, z0 - th))))
            else:
                one = Kit.plate(quad, th, z0)
                one.rotate(vec(0, 0, 0), vec(0, 0, 1), a0)
                face.append(one)
    face.append(Part.makeCylinder(hub, h * 1.2, vec(0, 0, z0)))
    body = Kit.join(rim, face)
    cuts = [Kit.bore_tool(v["shaft"], v["bore"], 4 * h, z0 + (1.0 if v["cap"] else -h))]
    if v["spoke"] == DISC:                           # 円板の丸い窓
        k = 8
        q = 0.60 * r
        cuts += [Part.makeCylinder(min(0.13 * r, math.pi * q / k * 0.7), 4 * th, vec(q * math.cos(2 * math.pi * i / k), q * math.sin(2 * math.pi * i / k), z0 - th)) for i in range(k)] if q - 0.13 * r > hub + 0.5 else []
    return Kit.carve(body, cuts)


def build(v, step=None):
    a, b = tire(v), wheel(v)
    for s in (a, b):
        s.rotate(vec(0, 0, 0), vec(1, 0, 0), -90)    # 表を手前（-y）へ向ける
        s.translate(vec(0, 0, v["d"] / 2))
    gap = v["d"] * 1.08
    rows = []
    for i in range(v["count"]):
        rows += [("Model_Tire", t(f"タイヤ {i + 1}", f"Tire {i + 1}"), a.translated(vec(gap * i, 0, 0)), (0.13, 0.13, 0.14)), ("Model_Wheel", t(f"ホイール {i + 1}", f"Wheel {i + 1}"), b.translated(vec(gap * i, 0, 0)), COLORS[v["color"]])]
    return rows


class ModelTireDialog(Kit.KitDialog):
    PICTURE = (420, 320)

    def __init__(self, parent=None):
        super(ModelTireDialog, self).__init__(t("模型のタイヤ作成", "Model Tire and Wheel"), parent)
        self.spin_d = self.spin(t("タイヤの外径:", "Tire diameter:"), 60, 10, 300, 1)
        self.spin_wide = self.spin(t("タイヤの幅:", "Tire width:"), 24, 3, 150, 1)
        self.spin_rim = self.spin(t("ホイールの直径:", "Wheel diameter:"), 40, 5, 250, 1)
        self.combo_tread = self.combo(t("タイヤの模様:", "Tread:"), [t("なし（レース用）", "Slick (racing)"), t("道路用のみぞ", "Road"), t("ハの字のみぞ", "V-shaped"), t("ブロック（オフロード）", "Blocks (off-road)")], ROAD)
        self.combo_spoke = self.combo(t("ホイールの形:", "Wheel style:"), [t("5本の棒", "Five spokes"), t("10本の棒", "Ten spokes"), t("円板", "Disc"), t("網目", "Mesh")])
        self.spin_dish = self.spin(t("ホイールの面の奥まり:", "Wheel face depth:"), 20, 0, 80, 5, " %", 0)
        self.spin_shaft = self.spin(t("車軸の穴の直径:", "Axle hole diameter:"), 4, 1, 40, 0.5)
        self.combo_bore = self.combo(t("穴の形:", "Hole shape:"), Kit.bore_names())
        self.chk_cap = self.check(t("穴を表まで通さない", "Do not cut the hole through the front"), True)
        self.combo_color = self.combo(t("ホイールの色:", "Wheel color:"), [t("銀色", "Silver"), t("黒", "Black"), t("金色", "Gold"), t("白", "White"), t("赤", "Red")])
        self.spin_count = self.whole(t("個数:", "Quantity:"), 1, 1, 10)
        self.start()

    def values(self):
        return {"d": self.spin_d.value(), "wide": self.spin_wide.value(), "rim": self.spin_rim.value(), "tread": self.combo_tread.currentIndex(), "spoke": self.combo_spoke.currentIndex(), "dish": self.spin_dish.value(), "shaft": self.spin_shaft.value(), "bore": self.combo_bore.currentIndex(), "cap": self.chk_cap.isChecked(), "color": self.combo_color.currentIndex(), "count": self.spin_count.value()}

    def status(self):
        v = self.values()
        if v["rim"] > 0.88 * v["d"] or v["rim"] < 0.3 * v["d"]:
            return [], [t("ホイールは、タイヤの外径の 30〜88 % にしてください。", "Make the wheel 30 to 88 % of the tire diameter.")], False
        if v["shaft"] + 4 > 0.6 * v["rim"]:
            return [], [t("車軸の穴が太すぎます。", "The axle hole is too large.")], False
        if v["wide"] > 1.2 * v["d"]:
            return [], [t("タイヤの幅が広すぎます。", "The tire is too wide.")], False
        lines = ["<b>" + t(f"1周で {math.pi * v['d']:.0f} mm 進みます。", f"One turn moves {math.pi * v['d']:.0f} mm.") + "</b>", t(f"本物の乗用車（外径 約 630 mm）とくらべると、約 1/{630 / v['d']:.0f} の大きさです。", f"Compared with a car tire (about 630 mm), this is about 1/{630 / v['d']:.0f} scale.")]
        notes = [t("タイヤをやわらかい材料（TPU など）で作ると、すべりにくくなります。ホイールには、引っぱってはめます。", "Print the tire in TPU for grip and stretch it onto the wheel.")]
        if v["rim"] < 12:
            notes.append(t("小さなホイールの細い棒は、印刷でつぶれることがあります。円板がおすすめです。", "Thin spokes may not print at this size. Use the disc."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        R, r, h = v["d"] / 2, v["rim"] / 2, v["wide"] / 2
        tone = tuple(int(255 * c) for c in COLORS[v["color"]])
        place, _k = Kit.fit([(-R, -R), (R + 0.3 * R + 2 * h, R)], width, height)
        Kit.polygon(painter, place, Kit.circle(0, 0, R, 90), (44, 44, 48))
        Kit.polygon(painter, place, Kit.circle(0, 0, r, 72), tone)
        w = max(0.05 * v["rim"], 0.9)
        q = r - w
        if v["spoke"] != DISC:
            Kit.polygon(painter, place, Kit.circle(0, 0, q, 60), (70, 72, 78))
            n = {FIVE: 5, TEN: 10, MESH: 16}[v["spoke"]]
            wide0 = {FIVE: 0.34, TEN: 0.13, MESH: 0.08}[v["spoke"]] * r / 2
            for i in range(n):
                a = 2 * math.pi * i / n + math.pi / 2
                b = a + (0.35 if i % 2 else -0.35) if v["spoke"] == MESH else a
                c, s, c1, s1 = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
                Kit.polygon(painter, place, [(-s * wide0, c * wide0), (q * c1 - s * wide0 * 0.65, q * s1 + c * wide0 * 0.65), (q * c1 + s * wide0 * 0.65, q * s1 - c * wide0 * 0.65), (s * wide0, -c * wide0)], tone)
        else:
            for i in range(8):
                Kit.polygon(painter, place, Kit.circle(0.6 * r * math.cos(math.pi * i / 4), 0.6 * r * math.sin(math.pi * i / 4), 0.13 * r, 20), (70, 72, 78))
        Kit.polygon(painter, place, Kit.circle(0, 0, max(v["shaft"] / 2 + 1.2, 0.17 * r), 30), tone)
        x = R + 0.3 * R                              # 正面から見たタイヤ
        c = min(0.35 * (R - r), 0.7 * h)
        Kit.polygon(painter, place, [(x, -R + c), (x + c * 0.5, -R), (x + 2 * h - c * 0.5, -R), (x + 2 * h, -R + c), (x + 2 * h, R - c), (x + 2 * h - c * 0.5, R), (x + c * 0.5, R), (x, R - c)], (44, 44, 48))
        if v["tread"] == ROAD:
            for i in range(4):
                Kit.polyline(painter, place, [(x + 2 * h * (i + 1) / 5, -R), (x + 2 * h * (i + 1) / 5, R)], (120, 122, 128), 2)
        elif v["tread"] == VEE:
            for i in range(-6, 7):
                y = R * i / 7
                Kit.polyline(painter, place, [(x, y + h * 0.5), (x + h, y), (x + 2 * h, y + h * 0.5)], (120, 122, 128), 2)
        elif v["tread"] == BLOCK:
            for i in range(-6, 7):
                y = R * i / 7
                for a, b in ((0, 0.6), (1.4, 2)):
                    Kit.polyline(painter, place, [(x + a * h, y), (x + b * h, y)], (150, 152, 158), 4)
                Kit.polyline(painter, place, [(x + 0.75 * h, y + R / 14), (x + 1.25 * h, y + R / 14)], (150, 152, 158), 4)


class Tool_MakeModelTire:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "model_tire.png"), "MenuText": "模型のタイヤ作成",
                "ToolTip": "模型の車のタイヤとホイールを作ります。タイヤの模様4種類、ホイールの形4種類、車軸の穴の形（丸・Dカット・六角）と大きさを決められます"}

    def Activated(self):
        dlg = ModelTireDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("模型のタイヤ作成", "Model Tire and Wheel"), "ModelTire", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeModelTire", Tool_MakeModelTire())

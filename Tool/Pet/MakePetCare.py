# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Pet/MakePetCare.py
"""散歩とお手入れの道具。ふん袋のケース、フードスクープ、くし"""
import math

import FreeCADGui
import Part

import Core.Charm as Charm
import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

BAG, SCOOP, COMB = range(3)
PITCH, DEEP, LOOSE, TURNS = 5.0, 0.8, 0.4, 12.0      # ふたのねじ
COLORS = ((0.45, 0.72, 0.90), (0.95, 0.70, 0.35), (0.62, 0.80, 0.50))


def kind_names():
    return [t("ふん袋のケース", "Poop bag holder"), t("フードスクープ（計量）", "Food scoop"), t("くし", "Comb")]


def plan(v):
    p = dict(v)
    p["r"] = v["roll"] / 2 + 1.5                     # ケースの内側の半径
    p["R"] = p["r"] + 2.4
    p["high"] = v["bag"] + 3 + 2.4                   # 本体の高さ
    p["Rc"] = p["R"] + 0.6 + DEEP + LOOSE + 2.2      # ふたの外の半径
    a = (v["volume"] * 1000 / (math.pi * 1.1 * 1.1236)) ** (1 / 3)                    # 下の半径 a、上は 1.12 倍、深さは 1.1 倍
    p["a"], p["b"], p["deep"] = a, 1.12 * a, 1.1 * a
    p["teeth"] = max(3, int((v["comb"] - 4) / (v["space"] + 2.2)))
    return p


def bag_body(p):
    """下に底、上にねじ。横の細い口から、袋を1枚ずつ引き出す"""
    r, R, H = p["r"], p["R"], p["high"]
    body = Lathe.turned([("line", (0, 0)), ("line", (R - 1.5, 0)), ("line", (R, 1.5)), ("line", (R, H - TURNS - 4)), ("line", (R + 1.9, H - TURNS - 2.1)), ("line", (R + 1.9, H - TURNS - 1.4)), ("line", (R - 0.4, H - TURNS - 1.4)), ("line", (R - 0.4, H - 0.5)), ("line", (0, H - 0.5))])
    body = Kit.join(body, [Lathe.screw(R + 0.6, DEEP, PITCH, H - TURNS - 2, H)])
    low, top = 7.0, H - TURNS - 9
    mid = (low + top) / 2
    slot = [Part.makeBox(R + 5, 3.2, top - low, vec(0, -1.6, low)), Part.makeCylinder(min(7.0, (top - low) / 2 - 1), R + 5, vec(0, 0, mid), vec(1, 0, 0))]
    return Kit.carve(body, [Part.makeCylinder(r, H, vec(0, 0, 2.4))] + slot)


def bag_cap(p):
    """ふた。横の耳の穴に、リードの金具や輪を通す。上を下にして印刷する"""
    Rc = p["Rc"]
    ear = Charm.flat(Charm.hull(0, Rc + 0.6, Rc + 5, 8), [], 4, 0)
    skirt = Part.makeCylinder(Rc, TURNS + 3.0, vec(0, 0, 0.5))
    grips = [Part.makeCylinder(1.4, TURNS + 4, vec((Rc + 0.6) * math.cos(a), (Rc + 0.6) * math.sin(a), 4)) for a in (2 * math.pi * i / 24 for i in range(24))]
    return Kit.carve(Kit.join(ear, [skirt]), [Lathe.screw(p["R"] + 0.6 + LOOSE, DEEP, PITCH, 3.5, TURNS + 5), Part.makeCylinder(4.2, 10, vec(0, Rc + 5, -2))] + grips)


def scoop(p):
    """カップの口を下にして印刷できるように、柄の上の面を、口とそろえる"""
    a, b, deep, w = p["a"], p["b"], p["deep"], 2.2
    high = deep + 2.5
    cup = Lathe.turned([("line", (0, 0)), ("line", (a + w - 3, 0)), Lathe.bend((a + w - 3, 3), 3, -90, 0), ("line", (b + w, high)), ("line", (0, high))])
    end = b + w + p["handle"]
    bar = Charm.flat([("line", (b * 0.5, -8)), ("line", (end - 11, -11)), ("arc", (end, 0), (end - 11, 11)), ("line", (b * 0.5, 8))], [("round", end - 11, 0, 4)], 4.5, high - 4.7)
    hole = Lathe.turned([("line", (0, 2.5)), ("line", (a - 4, 2.5)), Lathe.bend((a - 4, 6.5), 4, -90, 0), ("line", (b, high)), ("line", (b, high + 1)), ("line", (0, high + 1))])
    return Kit.carve(Kit.join(cup, [bar]), [hole])


def comb(p):
    """くし。歯の先は丸い"""
    n, gap, wide = p["teeth"], p["space"], 2.2
    step, long_ = gap + wide, p["tooth"]
    total = n * step - gap
    ring = [(0.0, 0.0)]
    for i in range(n):
        x = i * step
        ring += [(x, -long_ + 1.1)] + [(x + 1.1 + 1.1 * math.cos(a), -long_ + 1.1 + 1.1 * math.sin(a)) for a in (math.pi * (1 + j / 6) for j in range(1, 6))] + [(x + wide, -long_ + 1.1)]
        if i < n - 1:
            ring += [(x + wide, 0.0), (x + step, 0.0)]
    grip = p["grip"]
    ring += [(total, 0.0), (total, 16.0), (0.0, 16.0)]
    teeth = Kit.plate(ring, 4.0)
    bar = Charm.flat([("line", (total - 20, 1.0)), ("line", (total + grip - 9, -1.0)), ("arc", (total + grip, 8.0), (total + grip - 9, 17.0)), ("line", (total - 20, 15.0))], [("round", total + grip - 10, 8.0, 3.5)], 5.6, 0.0)
    return Kit.join(bar, [teeth.translated(vec(0, 0, 0.8))])


def build(v, step=None):
    p = plan(v)
    if v["kind"] == SCOOP:
        return [("PetCare_Scoop", kind_names()[SCOOP], scoop(p), COLORS[1])]
    if v["kind"] == COMB:
        return [("PetCare_Comb", kind_names()[COMB], comb(p), COLORS[2])]
    body, top = bag_body(p), bag_cap(p)
    top.translate(vec(2 * p["Rc"] + 12, 0, 0))
    return [("PetCare_Bag", t("ケースの本体", "Holder body"), body, COLORS[0]), ("PetCare_BagCap", t("ケースのふた", "Holder cap"), top, COLORS[1])]


class PetCareDialog(Kit.KitDialog):
    PICTURE = (400, 320)

    def __init__(self, parent=None):
        super(PetCareDialog, self).__init__(t("散歩とお手入れの道具作成", "Walk and Grooming Goods"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), kind_names())
        self.spin_roll = self.spin(t("袋のロールの直径:", "Bag roll diameter:"), 33, 20, 70, 1)
        self.spin_bag = self.spin(t("袋のロールの長さ:", "Bag roll length:"), 62, 30, 150, 1)
        self.spin_volume = self.spin(t("すくう量（すりきり）:", "Scoop volume (level):"), 100, 10, 500, 10, " mL", 0)
        self.spin_density = self.spin(t("フード 100 mL の重さ:", "Weight of 100 mL of food:"), 40, 5, 120, 1, " g", 0)
        self.spin_handle = self.spin(t("柄の長さ:", "Handle length:"), 80, 40, 200, 5)
        self.spin_comb = self.spin(t("くしの幅:", "Comb width:"), 80, 30, 200, 5)
        self.spin_space = self.spin(t("歯と歯の間:", "Space between teeth:"), 2, 0.8, 8, 0.2)
        self.spin_tooth = self.spin(t("歯の長さ:", "Tooth length:"), 28, 10, 60, 1)
        self.spin_grip = self.spin(t("持つ所の長さ:", "Grip length:"), 90, 40, 200, 5)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "roll": self.spin_roll.value(), "bag": self.spin_bag.value(), "volume": self.spin_volume.value(), "density": self.spin_density.value(), "handle": self.spin_handle.value(), "comb": self.spin_comb.value(),
                "space": self.spin_space.value(), "tooth": self.spin_tooth.value(), "grip": self.spin_grip.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        for kind, boxes in ((BAG, (self.spin_roll, self.spin_bag)), (SCOOP, (self.spin_volume, self.spin_density, self.spin_handle)), (COMB, (self.spin_comb, self.spin_space, self.spin_tooth, self.spin_grip))):
            for box in boxes:
                box.setEnabled(v["kind"] == kind)
        if v["kind"] == BAG:
            return ["<b>" + t(f"太さ {2 * p['Rc']:.0f} mm・高さ {p['high'] + 3:.0f} mm", f"{2 * p['Rc']:.0f} mm across, {p['high'] + 3:.0f} mm high") + "</b>", t("ふたを回して開け、ロールを入れ、横の口から袋を引き出します。ふたの穴に金具を通して、リードに付けます。", "Unscrew the cap, drop in a roll and pull bags out of the side slot. Clip the cap to the leash.")], [
                t("ロールの大きさは、メーカーでちがいます。測って入れてください。", "Roll sizes differ. Measure yours and enter it.")], True
        if v["kind"] == SCOOP:
            return ["<b>" + t(f"すりきり {v['volume']:.0f} mL、約 {v['volume'] * v['density'] / 100:.0f} g", f"{v['volume']:.0f} mL level, about {v['volume'] * v['density'] / 100:.0f} g") + "</b>", t(f"カップの口 {2 * p['b']:.0f} mm・深さ {p['deep']:.0f} mm", f"Cup {2 * p['b']:.0f} mm across, {p['deep']:.0f} mm deep"),
                    t("口を下にすると、支えなしで印刷できます。", "Print it upside down, without supports.")], [
                t("同じ量でも、フードの粒で重さが変わります。始めに、はかりで 100 mL の重さを量ってください。与える量は、フードの袋か獣医師の指示に合わせます。", "The weight depends on the kibble. Weigh 100 mL of your food first, and follow the food label or your vet for the amount.")], True
        notes = [t("歯の角は、紙やすりで丸くしてください。皮ふに強く当てず、もつれた毛は、無理に引っぱらないでください。", "Sand the teeth smooth. Do not press on the skin or pull at tangles.")]
        if v["space"] < 1.2:
            notes.append(t("すき間がせまいので、歯がくっつくことがあります。細いノズルで印刷してください。", "The gaps are narrow and teeth may fuse. Print with a fine nozzle."))
        return ["<b>" + t(f"歯 {p['teeth']} 本、全長 {p['teeth'] * (v['space'] + 2.2) - v['space'] + v['grip']:.0f} mm", f"{p['teeth']} teeth, {p['teeth'] * (v['space'] + 2.2) - v['space'] + v['grip']:.0f} mm overall") + "</b>",
                t("毛の長い子は 3～5 mm、仕上げや短い毛は 1.5～2 mm がめやすです。", "As a guide, 3-5 mm for long hair, 1.5-2 mm for finishing or short hair.")], notes, True

    def paint(self, painter, width, height):
        v = self.values()
        p = plan(v)
        blue, tan, green, white = (140, 196, 232), (244, 186, 100), (160, 206, 132), (255, 255, 255)
        if v["kind"] == BAG:
            Rc, R, H = p["Rc"], p["R"], p["high"]
            place, _k = Kit.fit([(-Rc, 0), (Rc + 14, H + 4)], width, height)
            Kit.polygon(painter, place, Kit.box(-R, 0, R, H), blue)
            Kit.polygon(painter, place, Kit.box(Rc - 2, H, Rc + 13, H + 4), tan)
            Kit.polygon(painter, place, Kit.box(-Rc, H - TURNS - 0.5, Rc, H + 4), tan)
            low, top = 7.0, H - TURNS - 9
            Kit.polygon(painter, place, Kit.box(-1.6, low, 1.6, top), white)
            Kit.polygon(painter, place, Kit.circle(0, (low + top) / 2, min(7.0, (top - low) / 2 - 1)), (70, 80, 95))
        elif v["kind"] == SCOOP:
            a, b, high = p["a"], p["b"], p["deep"] + 2.5
            end = b + 2.2 + v["handle"]
            place, _k = Kit.fit([(-b - 2.2, 0), (end, high)], width, height)
            Kit.polygon(painter, place, Kit.box(b, high - 4.7, end, high), tan)
            Kit.polygon(painter, place, [(-a - 2.2, 3), (-a + 0.8, 0), (a - 0.8, 0), (a + 2.2, 3), (b + 2.2, high), (-b - 2.2, high)], tan)
            Kit.polygon(painter, place, [(-a, 6.5), (-a + 4, 2.5), (a - 4, 2.5), (a, 6.5), (b, high), (-b, high)], (196, 140, 84))
        else:
            n, step = p["teeth"], v["space"] + 2.2
            total = n * step - v["space"]
            place, _k = Kit.fit([(0, -v["tooth"]), (total + v["grip"], 17)], width, height)
            Kit.polygon(painter, place, [(total - 20, 1), (total + v["grip"] - 9, -1), (total + v["grip"], 8), (total + v["grip"] - 9, 17), (total - 20, 15)], tan)
            Kit.polygon(painter, place, Kit.circle(total + v["grip"] - 10, 8, 3.5, 20), white)
            for i in range(n):
                Kit.polygon(painter, place, Kit.box(i * step, -v["tooth"], i * step + 2.2, 1), green)
            Kit.polygon(painter, place, Kit.box(0, 0, total, 16), green)


class Tool_MakePetCare:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pet_care.png"), "MenuText": "散歩とお手入れの道具作成",
                "ToolTip": "散歩に付けるふん袋のケース、量を決めてすくえるフードスクープ、毛の長さに合わせて歯の間を選べるくしを作ります"}

    def Activated(self):
        dlg = PetCareDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("散歩とお手入れの道具作成", "Walk and Grooming Goods"), "PetCare", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakePetCare", Tool_MakePetCare())

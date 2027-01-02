# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Stationery/MakePencilHolder.py
"""短くなった鉛筆を使う補助軸。輪で締める型・差し込むだけの型・2本をつなぐ型"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

RING, PUSH, JOINT = range(3)
HEX, ROUND = range(2)
COLOR, GOLD = (0.16, 0.34, 0.60), (0.88, 0.70, 0.25)
GRIP, SWELL, PARK = 26.0, 0.8, 8.0                   # 締める所の長さ、先のふくらみ、輪の長さ


def across(v):
    """鉛筆の断面を囲む円の直径"""
    return v["pencil"] * 2 / math.sqrt(3) if v["shape"] == HEX else v["pencil"]


def plan(v):
    p = dict(v)
    p["hole"] = v["pencil"] + v["play"]
    p["round"] = across(dict(v, pencil=p["hole"]))
    p["small"] = p["round"] + 2 * v["wall"]          # 締める所の、根元の外径
    p["tip"] = p["small"] + SWELL + v["play"]
    p["ring_in"] = p["small"] + 0.62 * (SWELL + v["play"]) - v["play"]           # 62% まで進めると、すき間がなくなる
    p["outer"] = max(v["outer"], p["tip"] if v["kind"] == RING else p["small"])
    p["ring_out"] = max(p["outer"], p["ring_in"] + 2.6)
    deep = v["deep"]
    p["long"] = 2 * deep + 3 if v["kind"] == JOINT else max(v["long"], deep + 8)
    p["deep"] = deep if v["kind"] != RING else max(deep, GRIP + 8)
    p["long"] = max(p["long"], p["deep"] + 8)
    return p


def bore(p, deep, z):
    """鉛筆の穴。z から上へ"""
    if p["shape"] == ROUND:
        return Part.makeCylinder(p["hole"] / 2, deep, vec(0, 0, z))
    return Kit.bore_tool(p["hole"], 2, deep, z)


def ribs(p, z, high):
    """差し込んだ鉛筆を止める、細い山。六角は面のまん中、丸は6か所"""
    r, out = p["hole"] / 2, []
    for i in range(0, 6, 2):
        a = math.radians(60 * i + 30)
        size = min(0.9, ((p["outer"] - p["hole"]) / 2 - 0.3 + p["play"] / 2 + 0.15) / 2)      # 外へ突き出ない太さ
        d = r - p["play"] / 2 - 0.15 + size          # 鉛筆へ 0.15 mm だけ食い込む
        out.append(Part.makeCylinder(size, high, vec(d * math.cos(a), d * math.sin(a), z)))
    return out


def barrel(p, high, z):
    """外側。六角にすると、机の上で転がらない"""
    d = p["outer"]
    if p["body"] == ROUND:
        return Part.makeCylinder(d / 2, high, vec(0, 0, z))
    flat = Kit.bore_tool(d, 2, high, z)              # 対辺が d の六角
    rod = Part.makeCylinder(d / math.sqrt(3) * 0.965, high, vec(0, 0, z))
    rod.rotate(vec(0, 0, 0), vec(0, 0, 1), 30)       # 円柱の継ぎ目の線が六角の角に残ると、あとの切り込みで形が崩れる
    return flat.common(rod)


def build(p, step=None):
    L, deep = p["long"], p["deep"]
    if p["kind"] == JOINT:
        body = barrel(p, L, 0)
        body = Kit.carve(body, [bore(p, deep + 1, -1), bore(p, deep + 1, L - deep)])
        body = Kit.join(body, ribs(p, 2.0, deep - 3) + ribs(p, L - deep + 1, deep - 3))
        return [("PencilHolder", t("鉛筆のつなぎ", "Pencil joiner"), body, COLOR)]
    if p["kind"] == PUSH:
        body = Kit.carve(barrel(p, L, 0), [bore(p, deep + 1, -1), Part.makeCone(p["round"] / 2 + 0.6, p["round"] / 2 - 0.4, 1.2, vec(0, 0, -0.01))])
        body = Kit.join(body, ribs(p, 3.0, deep - 4))
        return [("PencilHolder", t("鉛筆の補助軸", "Pencil extender"), body, COLOR)]
    # 輪で締める型。先（z = 0）へ向けて少し太くし、切り込みを入れる
    body = Kit.join(Part.makeCone(p["tip"] / 2, p["small"] / 2, GRIP, vec(0, 0, 0)), [barrel(p, L - GRIP, GRIP)])
    slots = [Part.makeBox(p["outer"], 1.2, GRIP + 3, vec(0, -0.6, -1)) for _ in range(3)]
    for i, s in enumerate(slots):
        s.rotate(vec(0, 0, 0), vec(0, 0, 1), 120 * i + 30)
    body = Kit.carve(body, [bore(p, deep + 1, -1)] + slots)
    if step:
        step(60)
    lean = (p["tip"] - p["small"]) / GRIP            # 輪の内側も、同じ傾きにする
    a, b = p["ring_in"] / 2, (p["ring_in"] - lean * PARK) / 2
    b = max(b, p["small"] / 2 + 0.05)
    ring = Kit.carve(Part.makeCylinder(p["ring_out"] / 2, PARK), [Part.makeCone(a, b, PARK + 0.02, vec(0, 0, -0.01))])
    away = p["ring_out"] / 2 + p["outer"] / 2 + 8
    return [("PencilHolder", t("鉛筆の補助軸", "Pencil extender"), body, COLOR), ("PencilHolder_Ring", t("締める輪", "Clamp ring"), ring.translated(vec(away, 0, 0)), GOLD)]


class PencilHolderDialog(Kit.KitDialog):
    PICTURE = (460, 300)

    def __init__(self, parent=None):
        super(PencilHolderDialog, self).__init__(t("鉛筆の補助軸作成", "Pencil Extender"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("輪で締める（太さが少し違っても使える）", "Clamp ring (fits slightly different pencils)"), t("差し込むだけ", "Push-in"), t("短い鉛筆を2本つなぐ", "Join two short pencils")])
        self.combo_shape = self.combo(t("鉛筆の形:", "Pencil shape:"), [t("六角", "Hexagonal"), t("丸（色鉛筆など）", "Round (colored pencils)")])
        self.spin_pencil = self.spin(t("鉛筆の太さ（六角は向かい合う面の間）:", "Pencil thickness (flat to flat if hexagonal):"), 7.0, 4, 14, 0.1, decimals=2)
        self.spin_play = self.spin(t("すき間:", "Clearance:"), 0.3, 0.1, 0.8, 0.05, decimals=2)
        self.spin_deep = self.spin(t("差し込む深さ:", "Insertion depth:"), 40, 12, 90, 1)
        self.spin_long = self.spin(t("全体の長さ:", "Overall length:"), 120, 40, 220, 5)
        self.spin_outer = self.spin(t("軸の太さ:", "Barrel thickness:"), 12.5, 7, 30, 0.5)
        self.spin_wall = self.spin(t("締める所の肉厚:", "Wall at the grip:"), 1.3, 0.8, 4, 0.1)
        self.combo_body = self.combo(t("軸の形:", "Barrel shape:"), [t("六角（転がらない）", "Hexagonal (does not roll)"), t("丸", "Round")])
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "shape": self.combo_shape.currentIndex(), "pencil": self.spin_pencil.value(), "play": self.spin_play.value(), "deep": self.spin_deep.value(), "long": self.spin_long.value(),
                "outer": self.spin_outer.value(), "wall": self.spin_wall.value(), "body": self.combo_body.currentIndex()}

    def status(self):
        v = self.values()
        self.spin_long.setEnabled(v["kind"] != JOINT)
        p = plan(v)
        lines = ["<b>" + t(f"長さ {p['long']:.0f} mm・太さ {p['outer']:.1f} mm", f"{p['long']:.0f} mm long, {p['outer']:.1f} mm thick") + "</b>"]
        notes = []
        if p["outer"] > v["outer"] + 0.05:
            notes.append(t(f"鉛筆が入るように、軸を {p['outer']:.1f} mm まで太くしました。", f"The barrel was widened to {p['outer']:.1f} mm so that the pencil fits."))
        if v["kind"] == RING:
            lines.append(t("輪を先のほうからはめて、根元に寄せておきます。鉛筆を差したら、輪を先へずらすと締まります。", "Slip the ring on over the tip and park it at the back. Insert the pencil and slide the ring toward the tip to tighten."))
            notes.append(t("先を下にして立てて印刷し、PETG など、ねばりのある材料を使ってください。", "Print it standing with the tip down. A tough material such as PETG works best."))
        elif v["kind"] == PUSH:
            lines.append(t("中の細い山が、鉛筆を止めます。", "Thin ribs inside hold the pencil."))
        else:
            lines.append(t("両側から1本ずつ差し込みます。", "Insert one pencil from each side."))
        notes.append(t("鉛筆の太さは、ノギスで測ってください。きついときはすき間を増やし、ゆるいときは減らします。", "Measure the pencil with calipers. Increase the clearance if it is tight, reduce it if loose."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """横向きの断面。左が先"""
        p = plan(self.values())
        L, deep, o = p["long"], p["deep"], p["outer"] / 2
        h = p["hole"] / 2
        show = 14.0
        place, k = Kit.fit([(-show - 22, -p["ring_out"] / 2 - 4), (L + (show + 22 if p["kind"] == JOINT else 0), p["ring_out"] / 2 + 4)], width, height)
        blue, wood = (150, 180, 220), (250, 215, 150)
        if p["kind"] == RING:
            side = [(0, p["tip"] / 2), (GRIP, p["small"] / 2), (GRIP, o), (L, o)]
        else:
            side = [(0, o), (L, o)]
        Kit.polygon(painter, place, side + [(x, -y) for x, y in side[::-1]], blue)
        for s in ((1, 0), (-1, L)) if p["kind"] == JOINT else ((1, 0),):
            def _x(a, s=s):
                return s[1] + s[0] * a
            Kit.polygon(painter, place, Kit.box(_x(0), -h, _x(deep), h), (255, 255, 255))
            g = p["pencil"] / 2
            Kit.polygon(painter, place, [(_x(deep - 2), -g), (_x(-show), -g), (_x(-show - 14), -1), (_x(-show - 18), 0), (_x(-show - 14), 1), (_x(-show), g), (_x(deep - 2), g)], wood)
        if p["kind"] == RING:
            x = 0.62 * GRIP
            r = p["ring_out"] / 2
            for s in (1, -1):
                Kit.polygon(painter, place, Kit.box(GRIP - x - 2, s * (p["ring_in"] / 2), GRIP - x - 2 + PARK, s * r), (225, 180, 70))


class Tool_MakePencilHolder:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pencil_holder.png"), "MenuText": "鉛筆の補助軸作成",
                "ToolTip": "短くなった鉛筆を最後まで使える補助軸を作ります。輪で締める型、差し込むだけの型、短い鉛筆を2本つなぐ型があります"}

    def Activated(self):
        dlg = PencilHolderDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("鉛筆の補助軸作成", "Pencil Extender"), "PencilHolder", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePencilHolder", Tool_MakePencilHolder())

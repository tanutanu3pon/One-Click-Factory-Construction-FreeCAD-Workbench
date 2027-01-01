# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeRatchet.py
"""片方の向きにだけ回るラチェット（つめ車・つめ・土台）を作る

つめ車は上から見て反時計回りに回り、時計回りには、つめがつっかえて止まる。
つめと、つめを押し戻す板ばねは、ひとつの部品として印刷する。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.85, 0.62, 0.22), (0.80, 0.30, 0.28), (0.45, 0.52, 0.62))
PIN = 3.0                                            # つめの軸の半径
BOSS = 6.0                                           # つめの根元の半径
FLOOR = 4.0                                          # 土台の厚さ
LIFT = 1.0                                           # 土台から、つめ車を浮かせる高さ
LAND = 0.1                                           # 歯先の平らな所（歯と歯の間に対する割合）
LEAF = 1.2                                           # 板ばねの厚さ


def plan(v):
    p = dict(v)
    r, h = v["out"] / 2, v["deep"]
    step = 360.0 / v["z"]
    far = max(math.sqrt((r + BOSS + 2) ** 2 - r * r), r * math.tan(math.radians(step + 9)))
    mid = r - h / 2
    p.update(r=r, root=r - h, step=step, pivot=(far, mid + far * math.tan(math.radians(6))))      # 軸を少し高くして、つめが自分で食い込むようにする
    p["leaf"] = max(20.0, 1.5 * LEAF * h * 1.2 / (far * 0.008))                      # ばねの曲がりが、樹脂で無理のない範囲に収まる長さ
    px, py = p["pivot"]
    p["stop"] = (px + LEAF / 2 + 2.5, py + p["leaf"] - 3)
    p["box"] = (-r - 5, -r - 5, max(px + BOSS, p["stop"][0] + 2.5) + 5, max(r, p["stop"][1] + 2.5) + 5)
    return p


def wheel_ring(p):
    """つめ車の輪郭。歯の垂直な面のひとつが、真上（90 度）に来る"""
    points = []
    for i in range(p["z"]):
        a = math.radians(90 + p["step"] * i)
        for q in (p["root"], p["r"]):
            points.append((q * math.cos(a), q * math.sin(a)))
        b = a + math.radians(p["step"]) * LAND       # 歯先のとがりを少し落とす
        points.append((p["r"] * math.cos(b), p["r"] * math.sin(b)))
    return points


def pawl_ring(p):
    px, py = p["pivot"]
    gap, r = 0.15, p["r"]
    end = math.degrees(math.atan2(py, px))
    start = 90 - p["step"] * (1 - LAND)              # 手前の歯先の角。ここから先は、つめ車のまわりに沿わせる
    under = [(gap, p["root"] + 0.5)]
    n = max(3, int((start - end) / 5))
    for i in range(n + 1):
        a = math.radians(start + (end - start) * i / n)
        q = r + 0.7 + 0.8 * i / n
        under.append((q * math.cos(a), q * math.sin(a)))
    top = r + max(3.0, 0.8 * p["deep"])
    return under + [(px, py), (px, py + BOSS * 0.9), (gap, max(top, r + 3.0))]


def round_ring(x, y, r, n=32):
    return [(x + r * math.cos(2 * math.pi * i / n), y + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def wheel(p):
    body = Kit.plate(wheel_ring(p), p["wide"])
    hub = min(p["bore"] / 2 + 4, p["root"] - 0.5)
    if p["hub"] > 0:
        body = Kit.join(body, [Part.makeCylinder(hub, p["wide"] + p["hub"])])
    return Kit.carve(body, [Kit.bore_tool(p["bore"], p["kind"], p["wide"] + p["hub"] + 2, -1)])


def pawl(p):
    px, py = p["pivot"]
    leaf = Part.makeBox(LEAF, p["leaf"], p["wide"], vec(px - LEAF / 2, py, 0))
    body = Kit.join(Kit.plate(pawl_ring(p), p["wide"]), [Part.makeCylinder(BOSS, p["wide"], vec(px, py, 0)), leaf])
    return Kit.carve(body, [Part.makeCylinder(PIN + p["play"], p["wide"] + 2, vec(px, py, -1))])


def base(p):
    x0, y0, x1, y1 = p["box"]
    (px, py), (sx, sy) = p["pivot"], p["stop"]
    high = LIFT + p["wide"]
    shaft = p["bore"] / math.sqrt(3) if p["kind"] == 2 else p["bore"] / 2
    ring = min(shaft + 2.5, p["root"] - 0.5)
    parts = [Part.makeCylinder(ring, FLOOR + LIFT), Part.makeCylinder(BOSS - 1, FLOOR + LIFT, vec(px, py, 0)), Part.makeCylinder(PIN, FLOOR + high + 0.6, vec(px, py, 0)),
             Part.makeCylinder(2.5, FLOOR + high, vec(sx, sy, 0))]
    body = Kit.join(Kit.slab(x0, y0, x1 - x0, y1 - y0, FLOOR, 4), parts)
    tools = [Part.makeCylinder(shaft + 0.2, FLOOR + LIFT + 2, vec(0, 0, -1)), Part.makeCylinder(1.25, high, vec(px, py, FLOOR + 1.6))]
    tools += [Part.makeCylinder(1.7, FLOOR + 2, vec(x, y, -1)) for x in (x0 + 5, x1 - 5) for y in (y0 + 5, y1 - 5)]
    return Kit.carve(body, tools)


def build(p, step=None):
    out = [("Ratchet_Wheel", t("つめ車", "Ratchet wheel"), wheel(p), COLORS[0])]
    if step:
        step(35)
    if not p["all"]:
        return out
    out += [("Ratchet_Pawl", t("つめ（板ばね付き）", "Pawl (with leaf spring)"), pawl(p), COLORS[1]), ("Ratchet_Base", t("土台", "Base plate"), base(p), COLORS[2])]
    if p["set"]:
        for _n, _l, shape, _c in out[:2]:
            shape.translate(vec(0, 0, FLOOR + LIFT))
    else:
        x0, _y0, x1, _y1 = p["box"]
        out[0][2].translate(vec(x1 - x0 + 2, 0, 0))
        out[1][2].translate(vec(2 * (x1 - x0) + 4, 0, 0))
    return out


class RatchetDialog(Kit.KitDialog):
    PICTURE = (400, 360)

    def __init__(self, parent=None):
        super(RatchetDialog, self).__init__(t("ラチェット作成", "Ratchet and Pawl"), parent)
        self.spin_out = self.spin(t("つめ車の外径:", "Wheel outer diameter:"), 50, 20, 200, 1)
        self.spin_z = self.whole(t("歯数:", "Teeth:"), 18, 10, 60)
        self.spin_deep = self.spin(t("歯の深さ:", "Tooth depth:"), 3, 1, 12, 0.5)
        self.spin_wide = self.spin(t("厚さ:", "Thickness:"), 8, 3, 40, 1)
        self.combo_kind = self.combo(t("軸の穴の形:", "Bore shape:"), Kit.bore_names())
        self.spin_bore = self.spin(t("軸の穴:", "Bore:"), 8, 2, 60, 0.5, decimals=2)
        self.spin_hub = self.spin(t("ボス（軸のまわりの出っぱり）の高さ:", "Hub height:"), 4, 0, 30, 1)
        self.chk_all = self.check(t("つめと土台も作る", "Make the pawl and base too"), True)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.spin_play = self.spin(t("軸と穴のすき間:", "Pin clearance:"), 0.25, 0.1, 0.8, 0.05, decimals=2)
        self.start()

    def values(self):
        return {"out": self.spin_out.value(), "z": self.spin_z.value(), "deep": self.spin_deep.value(), "wide": self.spin_wide.value(), "kind": self.combo_kind.currentIndex(), "bore": self.spin_bore.value(),
                "hub": self.spin_hub.value(), "all": self.chk_all.isChecked(), "set": self.chk_set.isChecked(), "play": self.spin_play.value()}

    def status(self):
        v = self.values()
        for box in (self.chk_set, self.spin_play):
            box.setEnabled(v["all"])
        p = plan(v)
        x0, y0, x1, y1 = p["box"]
        lines = ["<b>" + t(f"{p['step']:g}° ごとに止まります。", f"It stops every {p['step']:g}°.") + "</b>", t("上から見て反時計回りに回り、時計回りには止まります。", "Seen from above it turns counterclockwise and locks clockwise.")]
        if v["all"]:
            lines.append(t(f"土台 {x1 - x0:.0f} × {y1 - y0:.0f} mm", f"Base {x1 - x0:.0f} x {y1 - y0:.0f} mm"))
        notes, good = [], True
        if v["bore"] * (1 / math.sqrt(3) if v["kind"] == 2 else 0.5) + 2 > p["root"]:
            notes.append(t("軸の穴が大きすぎます。", "The bore is too large."))
            good = False
        if v["deep"] > 0.9 * 2 * p["r"] * math.sin(math.radians(p["step"] / 2)):
            notes.append(t("歯が深すぎて、とがってしまいます。歯数を減らすか、浅くしてください。", "The teeth are too deep and get thin. Use fewer or shallower teeth."))
            good = False
        if v["all"]:
            notes.append(t("人を持ち上げる物や、外れるとけがをする物には使わないでください。", "Do not use it to lift people or anywhere a failure could cause injury."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        x0, y0, x1, y1 = p["box"]
        if not p["all"]:
            x0, y0, x1, y1 = -p["r"], -p["r"], p["r"], p["r"]
        place, _k = Kit.fit([(x0, y0), (x1, y1)], width, height)
        if p["all"]:
            Kit.polygon(painter, place, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (222, 226, 232))
        Kit.polygon(painter, place, wheel_ring(p), tuple(int(c * 255) for c in COLORS[0]))
        Kit.polygon(painter, place, round_ring(0, 0, p["bore"] / 2), (255, 255, 255))
        if p["all"]:
            (px, py), (sx, sy) = p["pivot"], p["stop"]
            red = tuple(int(c * 255) for c in COLORS[1])
            Kit.polygon(painter, place, [(px - LEAF / 2, py), (px + LEAF / 2, py), (px + LEAF / 2, py + p["leaf"]), (px - LEAF / 2, py + p["leaf"])], red)
            Kit.polygon(painter, place, pawl_ring(p), red)
            Kit.polygon(painter, place, round_ring(px, py, BOSS), red)
            Kit.polygon(painter, place, round_ring(px, py, PIN), (235, 238, 242))
            Kit.polygon(painter, place, round_ring(sx, sy, 2.5), (115, 133, 158))


class Tool_MakeRatchet:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "ratchet.png"), "MenuText": "ラチェット作成",
                "ToolTip": "片方の向きにだけ回るラチェットを作ります。つめ車・板ばね付きのつめ・土台の3つで、歯数を変えると止まる間隔が変わります"}

    def Activated(self):
        dlg = RatchetDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ラチェット作成", "Ratchet and Pawl"), "Ratchet", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeRatchet", Tool_MakeRatchet())

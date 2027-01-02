# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Stationery/MakePenCap.py
"""ペンのキャップを作る。丸い軸のペン用と、六角の鉛筆用。通気の穴とクリップを付けられる"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

PEN, PENCIL = range(2)
DOME, FLAT, CAT = range(3)
COLOR = (0.20, 0.42, 0.68)
SIZES = (0.0, 8.0, 10.5, 13.0, 7.0)                  # 太さの目安（自分で測る・細い・ふつう・太い・鉛筆）


def plan(v):
    p = dict(v)
    p["hole"] = v["pen"] + v["play"]
    p["round"] = p["hole"] * 2 / math.sqrt(3) if v["kind"] == PENCIL else p["hole"]
    p["outer"] = p["round"] + 2 * v["wall"]
    p["nib"] = max(0.62 * p["round"], 4.0)           # 先の細い部屋
    p["neck"] = (p["round"] - p["nib"]) / 2 + 0.01   # 45度でせばめて、支えなしで印刷する
    p["roof"] = p["nib"] / 2
    p["inside"] = max(v["hold"] + p["neck"] + v["tip"], v["hold"] + p["neck"] + 2)
    top = {DOME: 0.0, FLAT: 0.0, CAT: 0.0}[v["top"]]
    p["long"] = p["inside"] + p["roof"] + v["wall"] + top
    p["reach"] = 1.3 + 2.0                           # クリップの、軸からの出
    return p


def room(p):
    """中の空洞（下が開いた側）"""
    hold, r, n = p["hold"], p["round"] / 2, p["nib"] / 2
    hole = Part.makeCylinder(p["hole"] / 2, hold + 1, vec(0, 0, -1)) if p["kind"] == PEN else Kit.bore_tool(p["hole"], 2, hold + 1, -1)
    parts = [Part.makeCone(r, n, p["neck"], vec(0, 0, hold)), Part.makeCylinder(n, p["inside"] - hold - p["neck"] + 0.01, vec(0, 0, hold + p["neck"] - 0.005)), Part.makeCone(n, 0.3, p["roof"], vec(0, 0, p["inside"]))]
    if p["kind"] == PENCIL:                          # 六角の角も、45度でせばめる
        parts[0] = parts[0].common(Kit.bore_tool(p["hole"], 2, p["neck"], hold))
    return [hole] + parts


def build(p, step=None):
    L, o = p["long"], p["outer"] / 2
    if p["top"] == DOME:
        k = min(0.75 * o, L - p["hold"])
        bend = [(o * math.cos(math.pi / 2 * i / 10), L - k + k * math.sin(math.pi / 2 * i / 10)) for i in range(11)]
        side = [(0, 0), (o, 0)] + bend[:-1] + [(0, L)]
    else:
        side = [(0, 0), (o, 0), (o, L - 0.8), (o - 0.8, L), (0, L)]
    ring = [vec(x, 0, z) for x, z in side]
    body = Part.Face(Part.makePolygon(ring + ring[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)
    body.rotate(vec(0, 0, 0), vec(0, 0, 1), 180)     # 回した面の継ぎ目の線を、クリップの反対側へ回す。重なると形が崩れる
    extra = []
    if p["clip"]:                                    # 先が下まで届くので、支えなしで印刷できる
        w, far = min(0.5 * p["outer"], 6.0), o + p["reach"]
        head = L - max(0.8 * o, 3.0) - 1.0
        low = head - p["reach"] - 3.0
        arm = [(o - 0.6 * p["wall"], low), (o + 1.3, low + 1.3 + 0.6 * p["wall"]), (o + 1.3, 3.2), (o + 0.25, 2.0), (o + 0.25, 1.0), (o + 0.9, 0), (far, 0), (far, head - 1.2), (far - 1.2, head), (o - 0.6 * p["wall"], head)]
        points = [vec(x, -w / 2, z) for x, z in arm]
        extra.append(Part.Face(Part.makePolygon(points + points[:1])).extrude(vec(0, w, 0)))
    if p["top"] == CAT:
        r = 0.42 * o
        for s in (-1, 1):
            extra.append(Part.makeCone(r, 0.25, 1.9 * r, vec(0, s * (o - 0.8 - r), L - 0.3)))
    body = Kit.join(body, extra)
    if step:
        step(40)
    tools = room(p)
    if p["vent"]:
        tools.append(Part.makeCylinder(min(1.6, 0.42 * p["nib"]), L + 10, vec(0, 0, p["inside"] - 1)))
    body = Kit.carve(body, tools)
    if step:
        step(70)
    grips, r = [], p["hole"] / 2                     # 細い山で軽くとめる
    for i in range(0, 6, 2):
        a = math.radians(60 * i + 30)
        size = min(0.9, (p["wall"] - 0.3 + p["play"] / 2 + p["bite"]) / 2)        # 外へ突き出ない太さ
        d = r - p["play"] / 2 - p["bite"] + size
        high = max(p["hold"] - 5, 3)
        grips.append(Part.makeCylinder(size, high, vec(d * math.cos(a), d * math.sin(a), 2.5)))
    return [("PenCap", t("ペンのキャップ", "Pen cap") if p["kind"] == PEN else t("鉛筆のキャップ", "Pencil cap"), Kit.join(body, grips), COLOR)]


class PenCapDialog(Kit.KitDialog):
    PICTURE = (340, 380)

    def __init__(self, parent=None):
        super(PenCapDialog, self).__init__(t("ペンのキャップ作成", "Pen Cap"), parent)
        self.combo_kind = self.combo(t("使う物:", "For:"), [t("ペン（丸い軸）", "Pen (round barrel)"), t("鉛筆（六角）", "Pencil (hexagonal)")])
        self.combo_size = self.combo(t("太さの目安:", "Typical sizes:"), [t("自分で測る", "Measure it yourself"), t("細いペン 約8 mm", "Slim pen, about 8 mm"), t("ふつうのペン 約10.5 mm", "Regular pen, about 10.5 mm"), t("太いペン・マーカー 約13 mm", "Thick pen or marker, about 13 mm")])
        self.spin_pen = self.spin(t("はまる所の太さ:", "Thickness where the cap fits:"), 9, 4, 30, 0.1, decimals=2)
        self.spin_play = self.spin(t("すき間:", "Clearance:"), 0.3, 0.1, 0.8, 0.05, decimals=2)
        self.spin_bite = self.spin(t("とめる強さ（山の食い込み）:", "Grip (how far the ribs press):"), 0.15, 0, 0.5, 0.05, decimals=2)
        self.spin_hold = self.spin(t("はまる所の長さ:", "Length that fits on the pen:"), 15, 6, 60, 1)
        self.spin_tip = self.spin(t("その先の、細くなった所の長さ:", "Length of the narrower tip:"), 14, 2, 60, 1)
        self.spin_wall = self.spin(t("肉厚:", "Wall thickness:"), 1.4, 0.8, 4, 0.1)
        self.combo_top = self.combo(t("頭の形:", "Top shape:"), [t("丸い", "Rounded"), t("平ら", "Flat"), t("ねこの耳", "Cat ears")])
        self.chk_clip = self.check(t("ポケットにとめるクリップを付ける", "Add a pocket clip"), True)
        self.chk_vent = self.check(t("頭に空気の通る穴をあける（安全のため）", "Air hole in the top (for safety)"), True)
        self.combo_size.currentIndexChanged.connect(self.pick_size)
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.start()

    def pick_size(self, *_args):
        if self.combo_size.currentIndex():
            self.spin_pen.setValue(SIZES[self.combo_size.currentIndex()])

    def pick_kind(self, *_args):
        if self.combo_kind.currentIndex() == PENCIL:
            self.combo_size.setCurrentIndex(0)
            self.spin_pen.setValue(SIZES[4])
            self.spin_tip.setValue(20)

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "pen": self.spin_pen.value(), "play": self.spin_play.value(), "bite": self.spin_bite.value(), "hold": self.spin_hold.value(), "tip": self.spin_tip.value(), "wall": self.spin_wall.value(),
                "top": self.combo_top.currentIndex(), "clip": self.chk_clip.isChecked(), "vent": self.chk_vent.isChecked()}

    def status(self):
        v = self.values()
        self.combo_size.setEnabled(v["kind"] == PEN)
        p = plan(v)
        lines = ["<b>" + t(f"長さ {p['long']:.1f} mm・太さ {p['outer']:.1f} mm", f"{p['long']:.1f} mm long, {p['outer']:.1f} mm thick") + "</b>",
                 t(f"ペン先まで {p['inside']:.0f} mm 入ります。口を下にして、支えなしで印刷できます。", f"Room for {p['inside']:.0f} mm of the pen. Print it with the opening down, without supports.")]
        notes = [t("太さはノギスで測ってください。きついときは、すき間を増やすか、とめる強さを弱くします。", "Measure the pen with calipers. If it is tight, increase the clearance or reduce the grip.")]
        if v["vent"]:
            notes.append(t("穴から空気が入るので、インクは乾きやすくなります。鉛筆や、乾きにくいペンに向いています。", "Air gets in through the hole, so ink dries faster. Best for pencils and pens that do not dry out easily."))
        else:
            notes.append("<b>" + t("穴のないキャップは、飲み込むと息ができなくなるおそれがあります。子どもの手の届く所では使わないでください。", "A cap without an air hole can block breathing if swallowed. Keep it away from children.") + "</b>")
        if v["vent"]:
            notes.append(t("穴があっても、小さい子には渡さないでください。安全規格に合うかは確かめていません。", "Even with the hole, do not give it to small children. It has not been tested to any safety standard."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """縦の断面"""
        p = plan(self.values())
        L, o, hold = p["long"], p["outer"] / 2, p["hold"]
        ears = 0.8 * o if p["top"] == CAT else 0
        place, _k = Kit.fit([(-o - 2, -18), (o + p["reach"] + 2, L + ears)], width, height)
        blue = (150, 185, 225)
        if p["clip"]:
            far, head = o + p["reach"], L - max(0.8 * o, 3.0) - 1.0
            Kit.polygon(painter, place, [(o - 0.5, head - p["reach"] - 3), (o + 1.3, head - p["reach"] - 1), (o + 1.3, 3.2), (o + 0.25, 2), (o + 0.25, 1), (o + 0.9, 0), (far, 0), (far, head - 1.2), (far - 1.2, head), (o - 0.5, head)], blue)
        if p["top"] == CAT:
            r = 0.42 * o
            for s in (-1, 1):
                x = s * (o - 0.8 - r)
                Kit.polygon(painter, place, [(x - r, L - 0.3), (x + r, L - 0.3), (x, L + 1.6 * r)], blue)
        if p["top"] == DOME:
            k = min(0.75 * o, L - hold)
            top = [(o * math.cos(math.pi * i / 20), L - k + k * math.sin(math.pi * i / 20)) for i in range(21)]
        else:
            top = [(o, L - 0.8), (o - 0.8, L), (-o + 0.8, L), (-o, L - 0.8)]
        Kit.polygon(painter, place, [(-o, 0), (o, 0)] + top, blue)
        h, n, z = p["hole"] / 2, p["nib"] / 2, hold + p["neck"]
        Kit.polygon(painter, place, [(-h, 0), (h, 0), (h, hold), (n, z), (n, p["inside"]), (0.3, p["inside"] + p["roof"]), (-0.3, p["inside"] + p["roof"]), (-n, p["inside"]), (-n, z), (-h, hold)], (255, 255, 255))
        if p["vent"]:
            r = min(1.6, 0.42 * p["nib"])
            Kit.polygon(painter, place, Kit.box(-r, p["inside"], r, L + 0.2), (255, 255, 255), None)
        g = p["pen"] / 2
        Kit.polygon(painter, place, [(-g, -18), (g, -18), (g, hold - 0.5), (0.45 * n, p["inside"] - 4), (0, p["inside"] - 1.5), (-0.45 * n, p["inside"] - 4), (-g, hold - 0.5)], (250, 222, 170))


class Tool_MakePenCap:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pen_cap.png"), "MenuText": "ペンのキャップ作成",
                "ToolTip": "ペンや鉛筆の太さに合わせて、なくしたキャップの代わりを作ります。クリップ、通気の穴、ねこの耳も付けられます"}

    def Activated(self):
        dlg = PenCapDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ペンのキャップ作成", "Pen Cap"), "PenCap", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePenCap", Tool_MakePenCap())

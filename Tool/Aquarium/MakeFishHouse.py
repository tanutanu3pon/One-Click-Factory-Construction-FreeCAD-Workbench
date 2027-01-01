# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Aquarium/MakeFishHouse.py
"""金魚や熱帯魚の隠れ家を作る。家・どうくつ・土管・お城の4種類。どれも出入口が2つ以上ある"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

HOUSE, CAVE, PIPES, CASTLE = range(4)
KINDS = (("おうち（三角屋根）", "Cottage"), ("どうくつ", "Cave"), ("土管（3本重ね）", "Stacked pipes"), ("お城", "Castle"))
BRIM = 10.0             # 砂利をのせて押さえる、つばの幅
MARGIN = 6.0            # 出入口のまわりに残す壁


def plan(v):
    """出入口は、魚の長さから決める（丸い体の金魚でも通れるように、幅は長さの 0.6 倍、高さは 0.7 倍）"""
    p = dict(v)
    p["door_w"], p["door_h"] = max(16.0, v["fish"] * 0.6), max(18.0, v["fish"] * 0.7)
    wall = v["wall"]
    kind = v["kind"]
    p["pipe"] = max(p["door_h"], 20.0)
    if kind == PIPES:
        r = p["pipe"] / 2 + wall
        p["r"], p["span"] = r, 2 * r - wall * 0.8
        p["w"], p["d"], p["h"] = p["span"] + 2 * r, v["deep"], 2 * r + p["span"] * math.sqrt(3) / 2 + wall * 0.5
        return p
    p["w"] = max(v["wide"], p["door_w"] + 2 * (wall + MARGIN))
    p["d"] = max(v["deep"], p["door_w"] + 2 * (wall + MARGIN))
    if kind == HOUSE:
        p["eave"] = max(v["tall"] - p["w"] / 2, p["door_h"] + 4.0)       # 屋根は 45°（サポートなしで印刷できる）
        p["h"] = p["eave"] + p["w"] / 2
    elif kind == CAVE:
        p["w"] = p["d"] = max(v["wide"], v["deep"], p["door_h"] * 2 + 2 * wall + 8, p["door_w"] * 1.8)
        p["h"] = p["w"] / 2
    else:
        p["tower"] = max(9.0, min(p["w"], p["d"]) * 0.14)
        p["w"], p["d"] = max(p["w"], p["door_w"] + 2 * p["tower"] + 2 * MARGIN), max(p["d"], p["door_w"] + 2 * p["tower"] + 2 * MARGIN)
        p["h"] = max(v["tall"], p["door_h"] * 1.25 + 10)
    return p


def arch(p, long, x=0.0, z=0.0):
    """上が丸い出入口の形。y の向きに突き抜ける。つばがあるときは、つばを切らない高さから始める"""
    wide, tall, foot = p["door_w"], p["door_h"], 2.4 if p["brim"] else -5.0
    r = wide / 2
    low = max(0.0, tall - r)
    path = [("line", (x - r, z + foot)), ("line", (x + r, z + foot)), ("line", (x + r, z + low)), ("arc", (x, z + low + r), (x - r, z + low))]
    shape = Kit.make_face(path).extrude(vec(0, 0, long))
    shape.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
    return shape.translated(vec(0, long / 2, 0))


def brim(p, w, d):
    return Kit.slab(-w / 2 - BRIM, -d / 2 - BRIM, w + 2 * BRIM, d + 2 * BRIM, 2.4, 12.0) if p["brim"] else None


def _house(p):
    w, d, wall, e = p["w"], p["d"], p["wall"], p["eave"]

    def _five(x, low, side, peak, y, long):
        points = [vec(-x, y, low), vec(x, y, low), vec(x, y, side), vec(0, y, peak), vec(-x, y, side)]
        return Part.Face(Part.makePolygon(points + points[:1])).extrude(vec(0, long, 0))

    body = _five(w / 2, 0, e, e + w / 2, -d / 2, d)
    slope = wall * math.sqrt(2)
    roof = [vec(-w / 2 - 4, -d / 2 - 3, e - 4), vec(-w / 2 - 4 + slope, -d / 2 - 3, e - 4), vec(0, -d / 2 - 3, e + w / 2), vec(w / 2 + 4 - slope, -d / 2 - 3, e - 4), vec(w / 2 + 4, -d / 2 - 3, e - 4), vec(0, -d / 2 - 3, e + w / 2 + 2.0)]
    parts = [Part.Face(Part.makePolygon(roof + roof[:1])).extrude(vec(0, d + 6, 0)), brim(p, w, d)]
    stack = w * 0.09                                    # えんとつ。中の空気が抜ける穴にもなる
    parts.append(Part.makeCylinder(stack, w * 0.3 + 6, vec(w * 0.25, d * 0.15, e + w * 0.2)))
    body = Kit.join(body, parts)
    x = w / 2 - wall
    cut = [_five(x, -1.0, e, e + x, -d / 2 + wall, d - 2 * wall), Part.makeCylinder(max(1.5, stack - 2.0), w * 0.3 + 12, vec(w * 0.25, d * 0.15, e + w * 0.12)), arch(p, d + 20)]
    window = min(e * 0.22, d * 0.16)
    if window > 5:                                      # 横の丸窓。魚の頭がはさまらない大きさか、付けないかのどちらか
        size = max(window, p["fish"] * 0.36)
        if size < min(e * 0.4, d * 0.3):
            cut.append(Part.makeCylinder(size, w + 20, vec(-w / 2 - 10, 0, e * 0.52), vec(1, 0, 0)))
    return Kit.carve(body, cut)


def _cave(p):
    r, wall = p["w"] / 2, p["wall"]
    body = Part.makeSphere(r)
    lumps = []                                          # 岩のでこぼこ
    for i in range(16):
        a, b = i * 2.399963, math.asin(0.10 + 0.75 * ((i * 7) % 16) / 16)
        size = r * (0.20 + 0.05 * ((i * 5) % 4))
        k = r * 0.90
        lumps.append(Part.makeSphere(size, vec(k * math.cos(b) * math.cos(a), k * math.cos(b) * math.sin(a), k * math.sin(b))))
    body = Kit.join(body, lumps + [brim(p, 2 * r, 2 * r)])
    far = 4 * r
    cut = [Part.makeSphere(r - wall), Part.makeBox(2 * far, 2 * far, far, vec(-far, -far, -far))]
    side = arch(p, far)
    turned = arch(p, far / 2).translated(vec(0, -far / 4, 0))
    turned.rotate(vec(0, 0, 0), vec(0, 0, 1), 90)
    cut += [side, turned, Part.makeCylinder(2.0, far, vec(0, 0, 0))]
    return Kit.carve(body, cut)


def _pipes(p):
    r, d, half = p["r"], p["d"], p["span"] / 2
    spots = [(-half, r), (half, r), (0.0, r + p["span"] * math.sqrt(3) / 2)]
    tubes = [Part.makeCylinder(r, d, vec(x, -d / 2, z), vec(0, 1, 0)) for x, z in spots]
    rings = [Part.makeCylinder(r + 1.6, 8.0, vec(x, y, z), vec(0, 1, 0)) for x, z in spots for y in (-d / 2, d / 2 - 8.0)]
    base = Part.makeBox(2 * half + r, d, p["wall"] + 1.0, vec(-half - r / 2, -d / 2, 0))
    body = Kit.join(tubes[0], tubes[1:] + rings + [base])
    cut = [Part.makeCylinder(r - p["wall"], d + 4, vec(x, -d / 2 - 2, z), vec(0, 1, 0)) for x, z in spots]
    cut.append(Part.makeBox(8 * r, d + 4, 10.0, vec(-4 * r, -d / 2 - 2, -10.0)))           # 底を平らにする
    return Kit.carve(body, cut)


def _castle(p):
    w, d, h, wall, q = p["w"], p["d"], p["h"], p["wall"], p["tower"]
    low = h * 0.8
    corners = [(a * (w / 2 - q), b * (d / 2 - q)) for a in (-1, 1) for b in (-1, 1)]
    inside = Part.makeBox(w - 2 * q - 2 * wall + q, d - 2 * q - 2 * wall + q, h + 4, vec(-(w - 2 * q - 2 * wall + q) / 2, -(d - 2 * q - 2 * wall + q) / 2, -2))
    x, y = w - q, d - q
    body = Part.makeBox(x, y, low, vec(-x / 2, -y / 2, 0))
    body = Kit.join(body, [Part.makeCylinder(q, h, vec(a, b, 0)) for a, b in corners] + [brim(p, w, d)])
    cut = [inside] + [Part.makeCylinder(max(2.0, q - wall), h + 4, vec(a, b, -2)) for a, b in corners]
    cut.append(arch(p, d + 20))
    tooth = max(5.0, q * 0.7)                           # 上のぎざぎざ
    for size, across in ((x, True), (y, False)):
        room = size - 2 * q
        n = max(1, int(room / (2 * tooth)))
        for i in range(n):
            c = (i - (n - 1) / 2) * 2 * tooth
            cut.append(Part.makeBox(tooth, d + 20, tooth, vec(c - tooth / 2, -d / 2 - 10, low - tooth)) if across else Part.makeBox(w + 20, tooth, tooth, vec(-w / 2 - 10, c - tooth / 2, low - tooth)))
    for a, b in corners:
        cut += [Part.makeBox(4 * q, q * 0.6, q * 0.6, vec(a - 2 * q, b - q * 0.3, h - q * 0.6)), Part.makeBox(q * 0.6, 4 * q, q * 0.6, vec(a - q * 0.3, b - 2 * q, h - q * 0.6))]
    return Kit.carve(body, cut)


def build(p, step=None):
    shape = (_house, _cave, _pipes, _castle)[p["kind"]](p)
    if step:
        step(75)
    color = ((0.90, 0.62, 0.45), (0.55, 0.52, 0.48), (0.70, 0.42, 0.30), (0.78, 0.78, 0.76))[p["kind"]]
    return [("FishHouse", t(*KINDS[p["kind"]]), shape, color)]


class FishHouseDialog(Kit.KitDialog):
    def __init__(self, parent=None):
        super(FishHouseDialog, self).__init__(t("金魚のおうち作成", "Fish House"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t(*k) for k in KINDS])
        self.spin_fish = self.spin(t("いちばん大きい魚の長さ（尾びれまで）:", "Largest fish, nose to tail:"), 60, 15, 250, 5)
        self.spin_wide = self.spin(t("幅:", "Width:"), 90, 40, 300, 5)
        self.spin_deep = self.spin(t("奥行:", "Depth:"), 90, 40, 300, 5)
        self.spin_tall = self.spin(t("高さ:", "Height:"), 100, 40, 300, 5)
        self.spin_wall = self.spin(t("壁の厚み:", "Wall thickness:"), 3.0, 2.0, 8.0, 0.4)
        self.chk_brim = self.check(t("砂利で押さえる、つばを付ける", "Add a brim to hold it down with gravel"), True)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "fish": self.spin_fish.value(), "wide": self.spin_wide.value(), "deep": self.spin_deep.value(), "tall": self.spin_tall.value(),
                "wall": self.spin_wall.value(), "brim": self.chk_brim.isChecked()}

    def refresh(self, *args):
        if getattr(self, "chk_brim", None) is not None:
            kind = self.combo_kind.currentIndex()
            self.spin_wide.setEnabled(kind != PIPES)
            self.spin_tall.setEnabled(kind in (HOUSE, CASTLE))
            self.chk_brim.setEnabled(kind != PIPES)
        super(FishHouseDialog, self).refresh(*args)

    def status(self):
        v = self.values()
        p = plan(v)
        door = t(f"直径 {p['pipe']:.0f} mm", f"{p['pipe']:.0f} mm in diameter") if v["kind"] == PIPES else t(f"幅 {p['door_w']:.0f} × 高さ {p['door_h']:.0f} mm", f"{p['door_w']:.0f} wide x {p['door_h']:.0f} mm high")
        lines = [t(f"<b>大きさ: 幅 {p['w']:.0f} × 奥行 {p['d']:.0f} × 高さ {p['h']:.0f} mm</b>", f"<b>Size: {p['w']:.0f} wide x {p['d']:.0f} deep x {p['h']:.0f} mm high</b>"),
                 t(f"出入口: {door}", f"Openings: {door}"),
                 t("PETG か PLA の、色を塗らない物で作ります。中が空だと浮くので、詰まり（インフィル）は 100% にします。", "Use unpainted PETG or PLA. Print with 100% infill so that it does not float."),
                 t("ひれが切れないように、角と糸くずを紙やすりで落とし、よく洗って、1日水につけてから入れます。", "Sand edges and strings so that fins are not torn, rinse well, and soak for a day first."),
                 t("印刷は、土管だけ立てて、ほかはこのままの向きで。", "Print the pipes standing on end, the others as shown.")]
        notes = []
        if p["w"] > v["wide"] + 0.5 and v["kind"] != PIPES or p["d"] > v["deep"] + 0.5:
            notes.append(t("魚が通れる出入口に合わせて、入れた数より大きくしました。", "Made larger than entered so that the fish can pass through."))
        if p["d"] < v["fish"] * 1.1 and v["kind"] != PIPES:
            notes.append(t("魚の長さより奥行が短いので、中で向きを変えにくいです。", "It is shorter than the fish, so the fish cannot turn easily inside."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        w, h, k = p["w"] / 2, p["h"], p["kind"]
        place, _k = Kit.fit([(-w - BRIM, 0), (w + BRIM, h)], width, height)
        color = ((230, 158, 115), (140, 133, 122), (178, 107, 76), (199, 199, 194))[k]
        water = (225, 240, 250)
        if k == PIPES:
            for x, z in ((-p["span"] / 2, p["r"]), (p["span"] / 2, p["r"]), (0, p["r"] + p["span"] * 0.866)):
                for r, c in ((p["r"], color), (p["r"] - p["wall"], water)):
                    Kit.polygon(painter, place, [(x + r * math.cos(a / 24 * math.pi), z + r * math.sin(a / 24 * math.pi)) for a in range(48)], c)
            return
        if k == HOUSE:
            outline = [(-w, 0), (w, 0), (w, p["eave"]), (0, h), (-w, p["eave"])]
        elif k == CAVE:
            outline = [(w * math.cos(a / 24 * math.pi), w * math.sin(a / 24 * math.pi)) for a in range(25)]
        else:
            q = 2 * p["tower"]
            outline = [(-w, 0), (w, 0), (w, h), (w - q, h), (w - q, h * 0.8), (-w + q, h * 0.8), (-w + q, h), (-w, h)]
        Kit.polygon(painter, place, outline, color)
        r, low = p["door_w"] / 2, max(0.0, p["door_h"] - p["door_w"] / 2)
        Kit.polygon(painter, place, [(-r, 0), (r, 0)] + [(r * math.cos(a / 16 * math.pi), low + r * math.sin(a / 16 * math.pi)) for a in range(17)], water)


class Tool_MakeFishHouse:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "fish_house.png"), "MenuText": "金魚のおうち作成", "ToolTip": "金魚や熱帯魚の隠れ家を作ります。家・どうくつ・土管・お城から選べ、出入口は魚の大きさに合わせます"}

    def Activated(self):
        dlg = FishHouseDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("金魚のおうち作成", "Fish House"), "FishHouse", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeFishHouse", Tool_MakeFishHouse())

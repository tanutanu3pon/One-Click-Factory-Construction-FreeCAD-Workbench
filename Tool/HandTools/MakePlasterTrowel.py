# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakePlasterTrowel.py
"""左官工事で使う、プラスチックのこてを作る

板（こて）と柄を別に作り、板の背のレールへ柄を差し込む。レールの大きさはどの種類でも同じなので、柄は1本で使い回せる。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

SQUARE, POOL, POINT, COMB, INSIDE, OUTSIDE, JOINT = range(7)
PLATES = (SQUARE, POOL, POINT, COMB)                 # 平らな板のこて。ほかは、断面を長さの分だけ押し出す
SIZES = (("小", "Small", 150.0, 60.0), ("中", "Medium", 210.0, 80.0), ("大", "Large", 270.0, 95.0))
NOTCHES = (("四角", "Square"), ("V形", "V-shaped"), ("半円", "Half round"))
RAIL_LOW, RAIL_TOP, RAIL_TALL, RAIL_LONG = 12.0, 17.0, 7.0, 84.0      # 背のレール: 根元の幅・上の幅・高さ・長さ
HAND_WIDE, BASE_TALL = 28.0, 15.0                    # 柄の幅、柄の足の高さ
GRIP_LONG, GRIP_TALL, NECK = 116.0, 27.0, 37.0       # 握る所の長さ・太さ、板と握る所の間


def plan(v):
    p = dict(v)
    p["edge"] = min(1.2, v["thick"])                                # 板のふちの厚さ
    p["rail"] = min(RAIL_LONG, v["long"] - 20.0)
    p["wing"] = v["broad"] / 2                                      # 隅用の、片方の羽の幅
    p["pitch"] = 2 * v["notch"]
    p["teeth"] = max(1, int((v["long"] - 12.0) / p["pitch"])) if v["kind"] == COMB else 0
    p["least"] = {INSIDE: 2 * (HAND_WIDE / 2 + 1 + v["thick"] * math.sqrt(0.5)) * math.sqrt(2) + 2, OUTSIDE: 40.0, JOINT: 26.0}.get(v["kind"], 34.0)
    return p


# ---------------------------------------------------------------- 板
def corner_points(long, broad, r, steps=6):
    """角の丸い四角の点。角ごとに steps + 1 個"""
    out = []
    for x, y, a in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        cx, cy = x * (long / 2 - r), y * (broad / 2 - r)
        out += [(cx + r * math.cos(math.radians(a + 90 * i / steps)), cy + r * math.sin(math.radians(a + 90 * i / steps))) for i in range(steps + 1)]
    return out


def outline(p):
    """平らなこての輪郭。右（+x）が先"""
    long, broad = p["long"], p["broad"]
    if p["kind"] == POOL:
        return corner_points(long, broad, min(broad * 0.45, 40.0), 12)
    if p["kind"] == POINT:                                           # 先のとがった、木の葉の形
        start, n, half = -long * 0.10, 16, broad / 2
        side = [(start + (long / 2 - start) * i / n, half * (1 - (i / n) ** 1.7)) for i in range(n + 1)]
        side[-1] = (long / 2, 0.0)
        back = [(-long / 2 + 3, half * 0.86), (-long / 2, half * 0.86 - 3)]
        upper = [(x, y) for x, y in reversed(side)] + back
        return upper + [(x, -y) for x, y in reversed(upper[1:])]
    return corner_points(long, broad, 2.0, 3)


def rail(p, z=0.0):
    """柄を差し込むレール。上が広い台形"""
    a, b, h, n = RAIL_LOW / 2, RAIL_TOP / 2, RAIL_TALL, p["rail"]
    points = [vec(-n / 2, y, z + q) for y, q in ((-a, -0.3), (a, -0.3), (a, 0), (b, h), (-b, h), (-a, 0), (-a, -0.3))]
    return Part.Face(Part.makePolygon(points)).extrude(vec(n, 0, 0))


def screw(p, z):
    """柄を止めるねじ（M3）の下穴"""
    return Part.makeCylinder(1.3, 2 * RAIL_TOP, vec(0, -RAIL_TOP, z + RAIL_TALL / 2), vec(0, 1, 0))


def plate(p):
    """下の面が平らで、ふちへ向かって薄くなる板"""
    ring, thick, edge = outline(p), p["thick"], p["edge"]
    whole = Part.Face(Part.makePolygon([vec(x, y) for x, y in ring + ring[:1]])).extrude(vec(0, 0, edge))
    parts = [rail(p, thick), Kit.slab(-p["long"] * 0.40, -4, p["long"] * (0.62 if p["kind"] == POINT else 0.80), 8, thick + 3.0, 3.9)]
    if thick - edge > 0.05:
        inset = min(12.0, p["broad"] * 0.2)
        kx, ky = 1 - 2 * inset / p["long"], 1 - 2 * inset / p["broad"]
        low = Part.makePolygon([vec(x, y, edge) for x, y in ring + ring[:1]])
        high = Part.makePolygon([vec(x * kx, y * ky, thick) for x, y in ring + ring[:1]])
        parts.insert(0, Part.makeLoft([low, high], True, True))
    body = Kit.join(whole, parts)
    tools = [screw(p, thick)]
    if p["kind"] == COMB:
        n, w, deep, y = p["teeth"], p["notch"], p["deep"], -p["broad"] / 2
        for i in range(n):
            x = (i - (n - 1) / 2) * p["pitch"]
            if p["shape"] == 0:
                tools.append(Part.makeBox(w, deep + 1, thick + 2, vec(x - w / 2, y - 1, -1)))
            elif p["shape"] == 1:
                tri = [vec(x - w / 2, y - 0.01, -1), vec(x + w / 2, y - 0.01, -1), vec(x, y + deep, -1)]
                tools.append(Part.Face(Part.makePolygon(tri + tri[:1])).extrude(vec(0, 0, thick + 2)))
            else:
                r = w / 2
                tools.append(Kit.make_face([("line", (x - r, y - 1)), ("line", (x + r, y - 1)), ("line", (x + r, y + deep - r)), ("arc", (x, y + deep), (x - r, y + deep - r))]).extrude(vec(0, 0, thick + 2)).translated(vec(0, 0, -1)))
    return Kit.carve(body, tools)


# ---------------------------------------------------------------- 断面を押し出すこて（入隅・出隅・目地）
def section(p):
    """断面の輪郭 [(y, z), ...] と、レールの付く高さ"""
    r, thick, s = p["round"], p["thick"], math.sqrt(0.5)
    if p["kind"] == JOINT:
        a, deep, half = p["groove"] / 2, p["depth"], max(p["groove"] / 2 + 8.0, 13.0)
        keel = [(a * math.cos(math.pi * i / 16), -deep * math.sin(math.pi * i / 16)) for i in range(17)]     # 右から左へ、下へふくらむ
        return [(half, thick), (half, 0.0)] + keel + [(-half, 0.0), (-half, thick)], thick
    if p["kind"] == INSIDE:                                          # 角が下を向いた V。角の丸みは、外へふくらむ
        cz, far = r / s, p["wing"] * s
        nose = [(r * math.sin(a), cz - r * math.cos(a)) for a in (math.pi / 4 * (1 - i / 6) for i in range(13))]
        flat = HAND_WIDE / 2 + 1.0                                    # 柄の足が、羽に当たらずに入る幅
        top = flat + thick / s
        inner = [(flat, top), (far - thick * s, far + thick * s)]
        return [(far, far)] + nose + [(-far, far), (-inner[1][0], inner[1][1]), (-inner[0][0], inner[0][1]), inner[0], inner[1]], top
    far = p["wing"] * s                                              # 出隅: 屋根の形。内側の角の丸み r だけ、角を丸く仕上げる
    cz = -r / s
    nose = [(r * math.sin(a), cz + r * math.cos(a)) for a in (math.pi / 4 * (1 - i / 6) for i in range(13))]
    flat, top = RAIL_TOP / 2 + 2.0, thick / s + 1.0
    out = thick / s
    return [(far, -far)] + nose + [(-far, -far), (-far - thick * s, -far + thick * s), (-flat, out - flat), (-flat, top), (flat, top), (flat, out - flat), (far + thick * s, -far + thick * s)], top


def profile(p):
    ring, top = section(p)
    points = [vec(-p["long"] / 2, y, z) for y, z in ring]
    body = Part.Face(Part.makePolygon(points + points[:1])).extrude(vec(p["long"], 0, 0))
    return Kit.carve(Kit.join(body, [rail(p, top)]), [screw(p, top)])


# ---------------------------------------------------------------- 柄
def handle(p):
    """横に倒した向き（印刷の向き）で作る。x が長さ、y が高さ、z が幅。足の下の面が y=0"""
    foot = RAIL_LONG + 8.0
    parts = [Kit.slab(-13, BASE_TALL - 4, 26, NECK - BASE_TALL + 12, HAND_WIDE, 1.0), Kit.slab(-GRIP_LONG / 2, NECK, GRIP_LONG, GRIP_TALL, HAND_WIDE, GRIP_TALL / 2 - 0.2)]
    body = Kit.join(Kit.slab(-foot / 2, 0, foot, BASE_TALL, HAND_WIDE, 3.0), parts)
    long = [e for e in body.Edges if all(q.Point.y > NECK + 0.5 for q in e.Vertexes) and (all(abs(q.Point.z) < 1e-3 for q in e.Vertexes) or all(abs(q.Point.z - HAND_WIDE) < 1e-3 for q in e.Vertexes))]
    body = Kit.soften(body, long, 5.0)
    g, m = p["play"], HAND_WIDE / 2
    a, b, h = RAIL_LOW / 2 + g, RAIL_TOP / 2 + g, RAIL_TALL + g
    slot = [vec(-foot, y, m + z) for z, y in ((-a, -1), (a, -1), (a, 0), (b, h), (-b, h), (-a, 0), (-a, -1))]
    tools = [Part.Face(Part.makePolygon(slot)).extrude(vec(2 * foot, 0, 0)), Part.makeCylinder(1.7, HAND_WIDE + 2, vec(0, RAIL_TALL / 2, -1)), Part.makeCylinder(3.2, 2.6, vec(0, RAIL_TALL / 2, HAND_WIDE - 2.5))]
    return Kit.carve(body, tools)


def rail_top(p):
    """柄の足が当たる面の高さ"""
    return p["thick"] if p["kind"] in PLATES else section(p)[1]


def build(p, step=None):
    blade = plate(p) if p["kind"] in PLATES else profile(p)
    if step:
        step(55)
    out = []
    if not p["ready"]:
        out.append(("Trowel_Blade", t("こて", "Trowel blade"), blade, (0.90, 0.90, 0.86)))
        if p["hand"]:
            grip = handle(p)
            grip.translate(vec(0, 0, -HAND_WIDE / 2))
            grip.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
            grip.translate(vec(0, 0, rail_top(p)))
            out.append(("Trowel_Handle", t("柄", "Handle"), grip, (0.80, 0.42, 0.22)))
        return out
    if p["kind"] not in PLATES:                                      # 断面を下にして立てる
        blade.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)
        blade.translate(vec(0, 0, p["long"] / 2))
    out.append(("Trowel_Blade", t("こて", "Trowel blade"), blade, (0.90, 0.90, 0.86)))
    if p["hand"]:
        grip = handle(p)
        grip.translate(vec(0, max(p["broad"], 40.0) / 2 + 15, 0))
        out.append(("Trowel_Handle", t("柄", "Handle"), grip, (0.80, 0.42, 0.22)))
    return out


# ---------------------------------------------------------------- 画面
class PlasterTrowelDialog(Kit.KitDialog):
    PICTURE = (440, 320)

    def __init__(self, parent=None):
        super(PlasterTrowelDialog, self).__init__(t("左官こて作成", "Plaster Trowels"), parent)
        self.combo_kind = self.combo(t("こての種類:", "Trowel type:"), [
            t("角ごて（四角）", "Square trowel"), t("プールごて（角が丸い）", "Pool trowel (rounded)"), t("剣先ごて（先がとがる）", "Pointed trowel"), t("くしごて（くし目を付ける）", "Notched trowel"),
            t("入隅ごて（内側の角）", "Inside corner trowel"), t("出隅ごて（外側の角）", "Outside corner trowel"), t("目地ごて（みぞを付ける）", "Jointing trowel")])
        self.combo_size = self.combo(t("大きさ:", "Size:"), [t(f"{ja}（{a:.0f} × {b:.0f}）", f"{en} ({a:.0f} x {b:.0f})") for ja, en, a, b in SIZES] + [t("自由に決める", "Custom")], 1)
        self.spin_long = self.spin(t("こての長さ:", "Blade length:"), 210, 100, 360, 5)
        self.spin_broad = self.spin(t("こての幅:", "Blade width:"), 80, 34, 160, 5)
        self.spin_thick = self.spin(t("板の厚さ:", "Thickness:"), 3.0, 1.6, 6.0, 0.2)
        self.combo_shape = self.combo(t("くし目の形:", "Notch shape:"), [t(ja, en) for ja, en in NOTCHES])
        self.spin_notch = self.spin(t("くし目の幅:", "Notch width:"), 5, 2, 20, 1)
        self.spin_deep = self.spin(t("くし目の深さ:", "Notch depth:"), 5, 2, 20, 1)
        self.spin_round = self.spin(t("角の丸み（半径）:", "Corner radius:"), 3, 0.5, 30, 1)
        self.spin_groove = self.spin(t("目地の幅:", "Joint width:"), 10, 4, 30, 1)
        self.spin_depth = self.spin(t("目地のへこみの深さ:", "Joint depth:"), 4, 1, 15, 0.5)
        self.chk_hand = self.check(t("柄も作る", "Also make the handle"), True)
        self.spin_play = self.spin(t("柄の差し込みのすき間:", "Handle fit clearance:"), 0.25, 0.1, 0.6, 0.05, decimals=2)
        self.chk_ready = self.check(t("印刷する向きに並べる", "Lay the parts out for printing"))
        self.start()

    def values(self):
        size = self.combo_size.currentIndex()
        own = size >= len(SIZES)
        return {"kind": self.combo_kind.currentIndex(), "long": self.spin_long.value() if own else SIZES[size][2], "broad": self.spin_broad.value() if own else SIZES[size][3], "thick": self.spin_thick.value(),
                "shape": self.combo_shape.currentIndex(), "notch": self.spin_notch.value(), "deep": max(self.spin_deep.value(), self.spin_notch.value() / 2) if self.combo_shape.currentIndex() == 2 else self.spin_deep.value(),
                "round": self.spin_round.value(), "groove": self.spin_groove.value(), "depth": self.spin_depth.value(), "hand": self.chk_hand.isChecked(), "play": self.spin_play.value(), "ready": self.chk_ready.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        kind, own = p["kind"], self.combo_size.currentIndex() >= len(SIZES)
        for box, on in ((self.spin_long, own), (self.spin_broad, own and kind != JOINT), (self.combo_shape, kind == COMB), (self.spin_notch, kind == COMB), (self.spin_deep, kind == COMB),
                        (self.spin_round, kind in (INSIDE, OUTSIDE)), (self.spin_groove, kind == JOINT), (self.spin_depth, kind == JOINT), (self.spin_play, p["hand"])):
            box.setEnabled(on)
        size = {INSIDE: t(f"長さ {p['long']:.0f} mm、羽の幅 {p['wing']:.0f} mm ずつ、角の丸み R{p['round']:g}", f"{p['long']:.0f} mm long, wings {p['wing']:.0f} mm each, corner radius {p['round']:g} mm"),
                JOINT: t(f"長さ {p['long']:.0f} mm、目地の幅 {p['groove']:g} mm、深さ {p['depth']:g} mm", f"{p['long']:.0f} mm long, joint {p['groove']:g} mm wide and {p['depth']:g} mm deep")}
        size[OUTSIDE] = size[INSIDE]
        lines = ["<b>" + size.get(kind, t(f"{p['long']:.0f} × {p['broad']:.0f} × {p['thick']:g} mm", f"{p['long']:.0f} x {p['broad']:.0f} x {p['thick']:g} mm")) + "</b>",
                 {SQUARE: t("壁や床を平らにならす、基本のこてです。", "The basic trowel for flattening walls and floors."), POOL: t("角が丸いので、こて跡が残りにくい形です。広い面の仕上げに使います。", "Rounded corners leave fewer marks. For finishing large areas."),
                  POINT: t("せまい所や、すみへ材料を塗り込むのに使います。", "For working material into tight places and corners."), COMB: t(f"接着剤や下塗りに、くし目を付けます（{p['teeth']} 本）。", f"Combs adhesive or base coats ({p['teeth']} notches)."),
                  INSIDE: t("壁と壁の内側の角を、決まった丸みに仕上げます。", "Finishes inside corners to the chosen radius."), OUTSIDE: t("壁の外側の角を、決まった丸みに仕上げます。", "Finishes outside corners to the chosen radius."),
                  JOINT: t("れんがやブロックの目地を、丸くへこませてならします。", "Presses brick and block joints into a rounded hollow.")}[kind],
                 t("印刷は、板の平らな面を下にします。下の面が、ならす面になります。", "Print the blade with its flat side down. That side does the smoothing.") if kind in PLATES
                 else t("こては、断面を下にして立てて印刷します。当たる面の段は、紙やすりで取ってください。", "Print the blade standing on its end. Sand the layer lines off the working faces.")]
        if p["hand"]:
            lines.append(t("柄は横に倒して印刷します。背のレールへ横から差し込み、M3 のねじ（長さ 20 mm）か接着剤で止めます。柄は、どの種類のこてにも使えます。",
                           "Print the handle on its side. Slide it onto the rail and fix it with an M3 screw (20 mm) or glue. The same handle fits every type."))
        notes, good = [], True
        if p["broad"] < p["least"] and kind != JOINT:
            notes.append(t(f"幅が足りません。{math.ceil(p['least'])} mm 以上にしてください。", f"Too narrow. Use {math.ceil(p['least'])} mm or more."))
            good = False
        if kind == COMB and p["deep"] > p["broad"] / 2 - RAIL_TOP / 2 - 6:
            notes.append(t("くし目が深すぎて、柄のレールに届きます。", "The notches are so deep that they reach the handle rail."))
            good = False
        if kind in (INSIDE, OUTSIDE) and p["round"] > p["wing"] * 0.6:
            notes.append(t("角の丸みが、羽の幅のわりに大きすぎます。", "The corner radius is too large for the wing width."))
            good = False
        if p["long"] > 220:
            notes.append(t("長さが 220 mm を超えます。プリンターに入る大きさか確かめてください。", "It is longer than 220 mm. Check that it fits your printer."))
        notes.append(t("プラスチックは、砂の多いモルタルではすり減ります。仕上げの押さえ、しっくい、珪藻土、接着剤に向いています。", "Plastic wears down on sandy mortar. It suits finishing passes, lime plaster, diatomaceous earth and adhesives."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        cream, wood = (232, 230, 220), (206, 110, 58)
        if p["kind"] in PLATES:
            ring = outline(p)
            place, _k = Kit.fit([(-p["long"] / 2, -p["broad"] / 2), (p["long"] / 2, p["broad"] / 2)], width, height)
            Kit.polygon(painter, place, ring, cream)
            for i in range(p["teeth"]):
                x, y, w = (i - (p["teeth"] - 1) / 2) * p["pitch"], -p["broad"] / 2, p["notch"]
                shape = [(x - w / 2, y), (x, y + p["deep"]), (x + w / 2, y)] if p["shape"] == 1 else [(x - w / 2, y), (x - w / 2, y + p["deep"]), (x + w / 2, y + p["deep"]), (x + w / 2, y)]
                Kit.polygon(painter, place, shape, (255, 255, 255))
            if p["hand"]:
                a, b = GRIP_LONG / 2, HAND_WIDE / 2
                Kit.polygon(painter, place, [(x, y) for x, y in corner_points(2 * a, 2 * b, 12)], wood)
            return
        ring, top = section(p)
        high = top + (NECK + GRIP_TALL if p["hand"] else RAIL_TALL)
        place, _k = Kit.fit([(min(q[0] for q in ring), min(q[1] for q in ring)), (max(q[0] for q in ring), high)], width, height)
        Kit.polygon(painter, place, ring, cream)
        if p["hand"]:
            for a, z0, z1 in ((HAND_WIDE / 2, 0, BASE_TALL), (HAND_WIDE / 2, BASE_TALL, NECK), (HAND_WIDE / 2, NECK, NECK + GRIP_TALL)):
                Kit.polygon(painter, place, [(-a, top + z0), (a, top + z0), (a, top + z1), (-a, top + z1)], wood)
        a, b = RAIL_LOW / 2, RAIL_TOP / 2
        Kit.polygon(painter, place, [(-a, top), (a, top), (b, top + RAIL_TALL), (-b, top + RAIL_TALL)], cream)


class Tool_MakePlasterTrowel:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "plaster_trowel.png"), "MenuText": "左官こて作成",
                "ToolTip": "左官工事で使う、プラスチックのこてを作ります。角ごて・プールごて・剣先ごて・くしごて・入隅ごて・出隅ごて・目地ごての7種類から選べ、柄は差し込み式で使い回せます"}

    def Activated(self):
        dlg = PlasterTrowelDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("左官こて作成", "Plaster Trowels"), "PlasterTrowel", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePlasterTrowel", Tool_MakePlasterTrowel())

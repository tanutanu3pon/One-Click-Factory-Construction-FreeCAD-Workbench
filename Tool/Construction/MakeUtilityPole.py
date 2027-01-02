# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeUtilityPole.py
"""電柱。コンクリート柱に、腕金・がいし・変圧器・通信線・街灯・足場ボルト・支線を付け、電線でつないで並べる

地面が z = 0、電線の向きが y、腕金の向きが x
"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
import Core.RoadKit as Road
from Core.MakeKit import t, vec

#   長さ m: (末口 mm, 根入れ m, 参考質量 kg)。太さは、1 m 下がるごとに 1000/75 mm 増える
POLES = {7: (120, 1.2, 270), 8: (120, 1.4, 320), 9: (190, 1.5, 590), 10: (190, 1.7, 680), 11: (190, 1.9, 770), 12: (190, 2.0, 860), 13: (190, 2.2, 960), 14: (190, 2.4, 1070), 15: (190, 2.5, 1180), 16: (190, 2.5, 1290)}
LENGTHS = tuple(POLES)
POWER, PHONE, BOTH = range(3)
BROWN, GLASS = (0.86, 0.87, 0.88), (0.93, 0.93, 0.90)


def plan(v):
    p = dict(v)
    L = v["length"]
    tip, deep, heavy = POLES[L]
    p.update(tip=tip, deep=deep * 1000, heavy=heavy, top=(L - deep) * 1000)
    p["butt"] = tip + L * 1000 / 75
    top = p["top"]
    p["power"], p["phone"] = v["kind"] != PHONE, v["kind"] != POWER
    p["z_high"] = top - 250                          # 高圧線の腕金
    p["z_low"] = top - 1700                          # 低圧線（3本たて）のまん中
    p["z_trans"] = top - 3300                        # 変圧器の底
    low = top - 300 if not p["power"] else min(6200.0, (p["z_trans"] if v["trans"] else p["z_low"] - 300) - 500)
    p["z_phone"] = low
    p["z_lamp"] = min(5000.0, low - 400) if p["phone"] else min(5000.0, top - 2200)
    return p


def radius(p, z):
    """高さ z の所の、柱の半径"""
    return (p["tip"] + (p["top"] - z) / 75) / 2


def wires(p):
    """電線の付く所: [(x, z, 種類), ...]"""
    out = []
    if p["power"]:
        out += [(x, p["z_high"] + 37 + 190, "high") for x in (-750, 330, 750)]
        r = radius(p, p["z_low"])
        out += [(-(r + 95), p["z_low"] + dz, "low") for dz in (-250, 0, 250)]
    if p["phone"]:
        r = radius(p, p["z_phone"])
        out.append((r + 75, p["z_phone"], "phone"))
    return out


def clearance(p):
    """たるみを入れた、いちばん低い電線の高さ（mm）: {種類: 高さ}"""
    sag = p["span"] * p["sag"] / 100 if p["count"] > 1 else 0.0
    out = {}
    for _x, z, kind in wires(p):
        out[kind] = min(out.get(kind, 1e9), z - sag)
    return out


def ring(p, z, high, thick=5.0):
    """柱に巻く帯"""
    return Road.sleeve(radius(p, z), thick, z, z + high, radius(p, z + high))


def insulator(x, z, big=True):
    """ピンがいし（腕金の上に立てる）"""
    k = 1.0 if big else 0.6
    path = [(0, 0), (12, 0), (12, 60), (48, 62), (52, 80), (30, 92), (44, 100), (46, 116), (26, 128), (34, 140), (34, 158), (22, 164), (22, 176), (32, 182), (30, 196), (0, 200)]
    return Lathe.turned([("line", (q * k, h * k)) for q, h in path]).translated(vec(x, 0, z))


def furniture(v, p):
    """1本分の部品（柱を除く）: {名前: [形, ...]}"""
    out = {}

    def _add(name, *shapes):
        out.setdefault(name, []).extend(shapes)
    if p["power"]:
        z, r = p["z_high"], radius(p, p["z_high"])
        arm = Part.makeBox(1800, 75, 75, vec(-900, r - 5, z - 37))      # 柱の横に抱かせる腕金
        _add("Pole_Arm", Kit.join(arm, [ring(p, z - 20, 40, 6)]))
        _add("Pole_Insulator", *[insulator(x, z + 37).translated(vec(0, r + 32, 0)) for x in (-750, 330, 750)])
        z, r = p["z_low"], radius(p, p["z_low"] - 330)
        rack = Part.makeBox(40, 40, 660, vec(-(r + 45), -20, z - 330))
        _add("Pole_Arm", rack, ring(p, z - 300, 40), ring(p, z + 260, 40))
        for dz in (-250, 0, 250):
            x = -(radius(p, p["z_low"]) + 95)
            _add("Pole_Insulator", Lathe.turned([("line", q) for q in ((0, -38), (30, -38), (34, -20), (24, 0), (34, 20), (30, 38), (0, 38))]).translated(vec(x, 0, z + dz)))
            _add("Pole_Arm", Part.makeBox(abs(x) - r - 30 + 20, 30, 5, vec(x - 20, -15, z + dz - 44)))
    if p["power"] and v["trans"]:                    # 柱上変圧器
        z, r = p["z_trans"], radius(p, p["z_trans"])
        R, H = 250.0, 750.0
        x = r + R + 90
        body = Lathe.turned([("line", (0, 0)), ("line", (R, 0)), ("line", (R, H - 60)), ("line", (R + 15, H - 60)), ("line", (R + 15, H - 30)), ("line", (0, H + 20))])
        body.translate(vec(x, 0, z))
        fins = [Part.makeBox(40, 12, H * 0.6, vec(R - 6, -6, H * 0.15)) for _i in range(10)]
        for i, f in enumerate(fins):
            f.rotate(vec(0, 0, 0), vec(0, 0, 1), -99 + 22 * i)
            f.translate(vec(x, 0, z))
        _add("Pole_Trans", body, *fins)
        _add("Pole_Arm", ring(p, z + 90, 60), ring(p, z + H - 200, 60), Part.makeBox(95, 120, 50, vec(r, -60, z + 95)), Part.makeBox(95, 120, 50, vec(r, -60, z + H - 195)))
        _add("Pole_Insulator", *[insulator(x + dx, z + H + 2).translated(vec(0, dy, 0)) for dx, dy in ((-90, -90), (-90, 90))])
    if p["phone"]:
        z, r = p["z_phone"], radius(p, p["z_phone"])
        _add("Pole_Arm", ring(p, z - 25, 50), Part.makeBox(80, 40, 50, vec(r, -20, z - 25)))
        box = Part.makeCylinder(85, 520, vec(r + 75, 350, z - 110), vec(0, 1, 0))             # ケーブルをつなぐ箱
        _add("Pole_Closure", box)
    if v["lamp"]:
        z, r = p["z_lamp"], radius(p, p["z_lamp"])
        _add("Pole_Arm", Road.rod([(-r + 10, 0, z), (-r - 700, 0, z + 250)], 34), ring(p, z - 40, 80))
        head = Part.makeBox(480, 200, 70, vec(-240, -100, -35))
        head.rotate(vec(0, 0, 0), vec(0, 1, 0), 10)
        head.translate(vec(-r - 880, 0, z + 265))
        _add("Pole_Lamp", head)
    if v["steps"]:                                   # 足場ボルト。子どもが登れないように、1.8 m より上だけ
        z, side = 1900.0, 1
        stop = p["top"] - 700
        while z < stop:
            r = radius(p, z)
            a = math.radians(45 if side > 0 else 225)
            _add("Pole_Step", Part.makeCylinder(8, 160, vec((r - 5) * math.cos(a), (r - 5) * math.sin(a), z), vec(math.cos(a), math.sin(a), 0)))
            z, side = z + 450, -side
    if v["cover"]:                                   # 黄色と黒の巻き板
        for i in range(8):
            _add("Pole_Yellow" if i % 2 == 0 else "Pole_Black", ring(p, 300 + 200 * i, 200, 4))
    return out


def stay(p, way):
    """支線。way = +1 / -1 の向き（y）へ、柱のまわりから斜めに地面へ引く"""
    z = (p["z_low"] + 400) if p["power"] else p["z_phone"] - 200
    far = z * math.tan(math.radians(p["lean"]))
    r = radius(p, z)
    a, b = vec(0, way * (r - 4), z), vec(0, way * (r + far), 0)
    u = b - a
    long_ = u.Length
    u.normalize()
    rope = Part.makeCylinder(7, long_ - 250, a, u)
    bar = Part.makeCylinder(10, 1550, b - u * 250, u)                                      # 地中へ入る棒
    block = Part.makeBox(400, 400, 200, vec(-200, -200, -100))                            # 支線アンカー（根かせ）
    block.translate(b + u * 1300)
    guard = Kit.carve(Part.makeCylinder(28, 2000, b - u * 2150, u), [Part.makeCylinder(21, 2040, b - u * 2170, u)])
    zig = Lathe.turned([("line", q) for q in ((7, -70), (35, -70), (45, 0), (35, 70), (7, 70))])      # 玉がいし
    axis = vec(0, 0, 1)
    turn = math.degrees(math.acos(max(-1, min(1, axis.dot(u)))))
    zig.rotate(vec(0, 0, 0), axis.cross(u), turn)
    zig.translate(a + u * (long_ * 0.45))
    return {"Pole_Stay": [rope, bar, ring(p, z - 30, 60)], "Pole_Guard": [guard], "Pole_Insulator": [zig], "Pole_Anchor": [block]}


def build(v, step=None):
    p = plan(v)
    n, span, top = v["count"], v["span"], p["top"]
    r0, r1 = p["butt"] / 2, p["tip"] / 2
    wall = 40.0 if p["tip"] > 150 else 30.0
    body = Lathe.turned([("line", q) for q in ((r0 - wall, -p["deep"]), (r0, -p["deep"]), (r1, top), (0, top), (0, top - 60), (r1 - wall, top - 60))])
    sets = {"Pole_Body": [body]}
    sets.update(furniture(v, p))
    ys = [i * span for i in range(n)]
    sets = {k: [s.translated(vec(0, y, 0)) for y in ys for s in q] for k, q in sets.items()}
    ends = ([(0.0, -1)] if v["stay"] else []) + ([(ys[-1], 1)] if v["stay"] and n > 1 else [])
    for y, way in ends:
        for k, q in stay(p, way).items():
            sets.setdefault(k, []).extend(s.translated(vec(0, y, 0)) for s in q)
    if v["foot"]:                                    # 根かせ
        r = radius(p, -500)
        sets["Pole_Block"] = [Part.makeBox(1200, 150, 250, vec(-600, y + r, -625)) for y in ys]
    if v["text"].strip():                            # 電柱番号の札
        z, r = 2100.0, radius(p, 2100)
        sets["Pole_Plate"] = [Part.makeBox(150, 6, 300, vec(-75, y - r - 8, z - 150)) for y in ys]
        mark = Part.makeCompound(Road.stand_text(v["text"].strip(), 130, 90, 1.5, 0, -r - 8, z))
        sets["Pole_Text"] = [mark.translated(vec(0, y, 0)) for y in ys]
    looks = (("Pole_Body", t("コンクリート柱", "Concrete poles"), (0.72, 0.72, 0.69)), ("Pole_Arm", t("腕金と金具", "Arms and fittings"), Road.STEEL), ("Pole_Insulator", t("がいし", "Insulators"), GLASS), ("Pole_Trans", t("変圧器", "Transformers"), (0.66, 0.70, 0.72)), ("Pole_Closure", t("通信線の接続箱", "Cable closures"), Road.BLACK),
             ("Pole_Lamp", t("街灯", "Street lights"), BROWN), ("Pole_Step", t("足場ボルト", "Climbing steps"), Road.STEEL), ("Pole_Yellow", t("巻き板（黄色）", "Guard bands (yellow)"), Road.YELLOW), ("Pole_Black", t("巻き板（黒）", "Guard bands (black)"), Road.BLACK), ("Pole_Stay", t("支線（ワイヤー）", "Guy wires"), Road.STEEL),
             ("Pole_Guard", t("支線の黄色いカバー", "Guy wire guards"), Road.YELLOW), ("Pole_Anchor", t("支線の根かせ", "Guy anchors"), Road.GREY), ("Pole_Block", t("根かせ", "Ground blocks"), Road.GREY), ("Pole_Plate", t("番号の札", "Number plates"), Road.WHITE), ("Pole_Text", t("番号", "Numbers"), Road.BLACK))
    rows = [(k, label, sets[k][0] if len(sets[k]) == 1 else Part.makeCompound(sets[k]), color) for k, label, color in looks if sets.get(k)]
    if v["wire"] and n > 1:                          # 電線。たるみを付けた、本当の太さの線
        sag, many = span * v["sag"] / 100, 12
        for kind, name, label, d, color in (("high", "Wire_High", t("高圧線", "High-voltage lines"), 14, Road.BLACK), ("low", "Wire_Low", t("低圧線", "Low-voltage lines"), 12, (0.25, 0.25, 0.28)), ("phone", "Wire_Phone", t("通信線", "Communication cables"), 24, (0.16, 0.16, 0.18))):
            lines = []
            for x, z, q in wires(p):
                if q != kind:
                    continue
                y0 = radius(p, p["z_high"]) + 32 if kind == "high" else 0.0
                spots = [vec(x, y0 + i * span + span * u, z - 4 * sag * u * (1 - u)) for i in range(n - 1) for u in (j / many for j in range(many))] + [vec(x, y0 + (n - 1) * span, z)]
                lines += [Part.makeCylinder(d / 2, (b - a).Length, a, b - a) for a, b in zip(spots, spots[1:])]
            if lines:
                rows.append((name, label, Part.makeCompound(lines), color))
    return rows


class UtilityPoleDialog(Kit.KitDialog):
    PICTURE = (340, 460)

    def __init__(self, parent=None):
        super(UtilityPoleDialog, self).__init__(t("電柱を作る", "Utility Poles"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("電力柱（電気の線だけ）", "Power pole (electric lines only)"), t("電話柱（通信線だけ）", "Telephone pole (communication only)"), t("電力と通信の共用柱", "Shared pole (electric and communication)")], BOTH)
        self.combo_length = self.combo(t("柱の長さ（根入れを含む）:", "Pole length (including buried part):"), [t(f"{q} m（末口 {POLES[q][0] / 10:g} cm）", f"{q} m (top {POLES[q][0] / 10:g} cm)") for q in LENGTHS], LENGTHS.index(14))
        self.spin_count = self.whole(t("本数:", "Number of poles:"), 1, 1, 20)
        self.spin_span = self.spin(t("柱の間隔:", "Spacing:"), 30, 10, 60, 5, " m")
        self.chk_wire = self.check(t("電線を張る（2本以上のとき）", "String the wires (two or more poles)"), True)
        self.spin_sag = self.spin(t("電線のたるみ（間隔に対して）:", "Wire sag (of the spacing):"), 1.5, 0.5, 5, 0.5, " %")
        self.chk_trans = self.check(t("変圧器を付ける", "Add a transformer"), True)
        self.chk_lamp = self.check(t("街灯を付ける", "Add a street light"))
        self.chk_steps = self.check(t("足場ボルトを付ける", "Add climbing steps"), True)
        self.chk_cover = self.check(t("根元に黄色と黒の巻き板を付ける", "Add yellow and black guard bands"))
        self.chk_stay = self.check(t("端の電柱を、支線（ワイヤー）で引っ張る", "Brace the end poles with guy wires"), True)
        self.spin_lean = self.spin(t("支線の角度（柱から）:", "Guy wire angle (from the pole):"), 35, 15, 60, 5, "°", 0)
        self.chk_foot = self.check(t("根かせを付ける", "Add a ground block"))
        self.line_text = self.line(t("番号の札（空なら付けない）:", "Number plate (blank for none):"), t("例: 12-3", "e.g. 12-3"), "", 12)
        Road.unit_combo(self)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        self.combo_length.setCurrentIndex(LENGTHS.index(8 if self.combo_kind.currentIndex() == PHONE else 14))
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "length": LENGTHS[self.combo_length.currentIndex()], "count": self.spin_count.value(), "span": self.spin_span.value() * 1000, "wire": self.chk_wire.isChecked(), "sag": self.spin_sag.value(), "trans": self.chk_trans.isChecked(), "lamp": self.chk_lamp.isChecked(),
                "steps": self.chk_steps.isChecked(), "cover": self.chk_cover.isChecked(), "stay": self.chk_stay.isChecked(), "lean": self.spin_lean.value(), "foot": self.chk_foot.isChecked(), "text": self.line_text.text(), "scale": Road.unit_of(self)}

    def status(self):
        v = self.values()
        self.chk_trans.setEnabled(v["kind"] != PHONE)
        for box in (self.spin_span, self.chk_wire, self.spin_sag):
            box.setEnabled(v["count"] > 1)
        self.spin_lean.setEnabled(v["stay"])
        if v["kind"] != PHONE and v["length"] < 10:
            return [], [t("電気の線を付ける柱は、10 m 以上にしてください。", "Use a pole of 10 m or more for electric lines.")], False
        p, notes = plan(v), []
        lines = ["<b>" + t(f"地上 {p['top'] / 1000:.1f} m、根入れ {p['deep'] / 1000:.1f} m、1本 約 {p['heavy']} kg", f"{p['top'] / 1000:.1f} m above ground, {p['deep'] / 1000:.1f} m buried, about {p['heavy']} kg each") + "</b>",
                 t(f"太さ: 上 {p['tip']} mm、地面 {2 * radius(p, 0):.0f} mm、下 {p['butt']:.0f} mm", f"Diameter: top {p['tip']} mm, ground {2 * radius(p, 0):.0f} mm, bottom {p['butt']:.0f} mm")]
        low = clearance(p)
        names = {"high": t("高圧線", "high-voltage"), "low": t("低圧線", "low-voltage"), "phone": t("通信線", "communication")}
        lines.append(t("電線のいちばん低い所: ", "Lowest wires: ") + t("、", ", ").join(f"{names[k]} {z / 1000:.1f} m" for k, z in low.items()))
        bad = [names[k] for k, z in low.items() if z < (5000 if k == "phone" else 6000)]
        if bad:
            notes.append("<b>" + t("道路を横断する高さが足りません（電気の線は 6 m 以上、通信線は 5 m 以上）: ", "Too low to cross a road (6 m for electric, 5 m for communication lines): ") + t("、", ", ").join(bad) + "</b>")
        if v["stay"]:
            z = (p["z_low"] + 400) if p["power"] else p["z_phone"] - 200
            lines.append(t(f"支線は、柱から約 {(z * math.tan(math.radians(v['lean']))) / 1000:.1f} m 離れた地面へ引きます。", f"Guy wires reach the ground about {(z * math.tan(math.radians(v['lean']))) / 1000:.1f} m from the pole."))
            if v["lean"] < 25:
                notes.append(t("支線の角度が小さいと、引っ張る力が大きくなります。", "A small guy wire angle greatly increases its tension."))
        elif v["count"] > 1 and v["wire"]:
            notes.append(t("端の電柱は、電線に引っ張られます。支線を付けるのがふつうです。", "End poles are pulled by the wires and normally need guy wires."))
        notes.append(t("形を見るための模型です。電線の高さや強さは、電力会社・通信会社の基準と、電気設備の技術基準で確かめてください。", "A model for display. Check wire heights and strength against utility and electrical standards."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        p = plan(v)
        top = p["top"]
        place, k = Kit.fit([(-2100, -p["deep"] - 200), (2100, top + 500)], width, height, 8)

        def _tone(c):
            return tuple(int(255 * q) for q in c)
        Kit.polygon(painter, place, Kit.box(-4500, -p["deep"] - 400, 4500, 0), (228, 218, 202), None)
        if v["stay"]:                                # 支線は、本当は電線の向き。図では横に描く
            z = (p["z_low"] + 400) if p["power"] else p["z_phone"] - 200
            far = z * math.tan(math.radians(v["lean"]))
            Kit.polyline(painter, place, [(radius(p, z), z), (far, 0)], (90, 96, 104), 2)
            u = 2000 / math.hypot(z, far)
            Kit.polyline(painter, place, [(far * (1 - u), z * u), (far, 0)], (236, 180, 20), 6)
        Kit.polygon(painter, place, [(-p["butt"] / 2, -p["deep"]), (p["butt"] / 2, -p["deep"]), (p["tip"] / 2, top), (-p["tip"] / 2, top)], (186, 186, 178))
        if p["power"]:
            Kit.polygon(painter, place, Kit.box(-900, p["z_high"] - 37, 900, p["z_high"] + 37), _tone(Road.STEEL))
            for x in (-750, 330, 750):
                Kit.polygon(painter, place, Kit.box(x - 50, p["z_high"] + 37, x + 50, p["z_high"] + 237), (250, 250, 245))
            r = radius(p, p["z_low"])
            Kit.polygon(painter, place, Kit.box(-r - 45, p["z_low"] - 330, -r - 5, p["z_low"] + 330), _tone(Road.STEEL))
            for dz in (-250, 0, 250):
                Kit.polygon(painter, place, Kit.box(-r - 130, p["z_low"] + dz - 38, -r - 60, p["z_low"] + dz + 38), (250, 250, 245))
            if v["trans"]:
                r = radius(p, p["z_trans"])
                Kit.polygon(painter, place, Kit.box(r, p["z_trans"] + 95, r + 90, p["z_trans"] + 600), _tone(Road.STEEL))
                Kit.polygon(painter, place, Kit.box(r + 90, p["z_trans"], r + 590, p["z_trans"] + 750), (170, 180, 186))
        if p["phone"]:
            r = radius(p, p["z_phone"])
            Kit.polygon(painter, place, Kit.box(r, p["z_phone"] - 110, r + 170, p["z_phone"] + 60), (40, 40, 44))
        if v["lamp"]:
            r, z = radius(p, p["z_lamp"]), p["z_lamp"]
            Kit.polyline(painter, place, [(-r, z), (-r - 700, z + 250)], (120, 126, 134), 3)
            Kit.polygon(painter, place, [(-r - 1120, z + 210), (-r - 640, z + 270), (-r - 650, z + 340), (-r - 1130, z + 280)], (250, 232, 150))
        if v["steps"]:
            z, side = 1900, 1
            while z < top - 700:
                r = radius(p, z)
                Kit.polyline(painter, place, [(side * r, z), (side * (r + 110), z)], (90, 96, 104), 2)
                z, side = z + 450, -side
        if v["cover"]:
            for i in range(8):
                r = radius(p, 300 + 200 * i) + 10
                Kit.polygon(painter, place, Kit.box(-r, 300 + 200 * i, r, 500 + 200 * i), (246, 200, 30) if i % 2 == 0 else (40, 40, 42))
        if v["text"].strip():
            Kit.polygon(painter, place, Kit.box(-150, 1950, 150, 2250), (255, 255, 255))
        Kit.polyline(painter, place, [(-4500, 0), (4500, 0)], (90, 90, 90), 2)
        Kit.words(painter, place, k, -1250, top * 0.35, 1500, 380, f"{top / 1000:.1f} m", (30, 90, 170))
        Kit.words(painter, place, k, -1250, -p["deep"] / 2, 1500, 380, f"{p['deep'] / 1000:.1f} m", (30, 90, 170))


class Tool_MakeUtilityPole:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "utility_pole.png"), "MenuText": "電柱を作る",
                "ToolTip": "コンクリートの電柱を作ります。腕金・がいし・変圧器・通信線・街灯・足場ボルトを付け、等間隔に並べて電線を張れます。端の電柱を引っ張る支線（ワイヤー）も選べます"}

    def Activated(self):
        Road.make(t("電柱を作る", "Utility Poles"), "UtilityPole", build, UtilityPoleDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeUtilityPole", Tool_MakeUtilityPole())

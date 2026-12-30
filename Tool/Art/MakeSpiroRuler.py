# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Art/MakeSpiroRuler.py
"""輪の中で歯車を転がし、穴にペンを入れて花のような模様を描く定規を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

WHEELS = (24, 30, 32, 36, 40, 42, 45, 48, 50, 52, 54, 56, 60, 63, 64, 66, 70, 72, 75, 80, 84)
RINGS = (72, 96, 105, 120, 144)
EXTRA = (30, 40, 52, 63)                    # 「歯車のセット」で一緒に作る歯数
ADD, DED = 0.75, 1.0                        # 歯先と歯元の高さ（モジュールの倍数）。ペンの力で外れず、角も当たらない高さ
PRESSURE = math.radians(22)
BAND = 12.0                                 # 輪の幅の目安
SHOWN = ((214, 40, 57), (28, 110, 200), (30, 150, 85))


def gear(teeth, module, add, ded, thicker=0.0):
    """歯車の輪郭（点の一覧）。thicker は、歯を太らせる幅（細くするなら負）。輪の内側の穴にも、これを太らせて使う"""
    pitch = module * teeth / 2
    base = pitch * math.cos(PRESSURE)
    top, root = pitch + add * module, pitch - ded * module
    involute = math.tan(PRESSURE) - PRESSURE
    half = math.pi / (2 * teeth) + thicker / (2 * pitch)

    def spread(r):                          # 半径 r での、歯の中心からの角度
        a = math.acos(min(base / r, 1.0))
        return half + involute - (math.tan(a) - a)

    low = max(root, base)
    radii = [low + (top - low) * k / 3 for k in range(4)]
    side = [(r, spread(r)) for r in radii]
    if side[-1][1] < 0.2 / top:             # 歯先がとがりすぎるときは、少しだけ平らに残す
        side[-1] = (top, 0.2 / top)
    if root < base - 1e-6:
        side.insert(0, (root, side[0][1]))
    out = []
    for n in range(teeth):
        middle = 2 * math.pi * n / teeth
        out += [(r, middle - a) for r, a in side] + [(r, middle + a) for r, a in reversed(side)]
    return [(r * math.cos(a), r * math.sin(a)) for r, a in out]


def outer_teeth(v):
    """輪の外側の歯数。内側より、輪の幅の分だけ多い"""
    count = v["ring"] + 2 * BAND / v["module"] + 2 * (ADD + DED)
    return int(math.ceil(count / 12.0) * 12)


def pen_holes(teeth, v):
    """ペンの穴 [(中心からの距離, 角度), ...]。外から内へ、うずまきに並べる"""
    edge = v["module"] * (teeth / 2 - DED) - v["pen"] / 2 - 1.6
    gap = v["pen"] + 1.4
    out, angle = [], math.pi / 2
    far = edge
    while far > 2.0 and len(out) < 24:
        out.append((far, angle))
        then = far - v["step"]
        if then <= 2.0:
            break
        turn = 0.0                          # となりの穴と gap 以上はなれる角度まで回す
        while turn < math.pi:
            spot = (then * math.cos(angle + turn), then * math.sin(angle + turn))
            if all(math.hypot(spot[0] - r * math.cos(a), spot[1] - r * math.sin(a)) >= gap for r, a in out):
                break
            turn += 0.02
        else:
            break
        angle += turn
        far = then
    return out


def label_spot(teeth, v, holes, wide, high):
    """歯数の数字を彫る、穴のない場所の中心。なければ None"""
    limit = v["module"] * (teeth / 2 - DED) - 1.2
    best = None
    for i in range(0, 24):
        far = limit * i / 24
        for k in range(1 if i == 0 else 48):
            a = 2 * math.pi * k / 48
            x, y = far * math.cos(a), far * math.sin(a)
            if math.hypot(abs(x) + wide / 2, abs(y) + high / 2) > limit:
                continue
            room = min([math.hypot(max(abs(r * math.cos(b) - x) - wide / 2, 0), max(abs(r * math.sin(b) - y) - high / 2, 0)) for r, b in holes] or [9.0])
            if room >= v["pen"] / 2 + 0.8 and (best is None or room > best[0] + 0.01):
                best = (room, x, y)
    return best and (best[1], best[2])


def curve(v, far, count=None):
    """描かれる模様の点。輪の中心が原点"""
    small = v["wheel"]
    big = outer_teeth(v) if v["outside"] else v["ring"]
    turns = small // math.gcd(big, small)
    a, b = v["module"] * big / 2, v["module"] * small / 2
    n = count or min(turns * 90, 9000)
    out = []
    for i in range(n + 1):
        s = 2 * math.pi * turns * i / n
        if v["outside"]:
            out.append(((a + b) * math.cos(s) - far * math.cos((a + b) / b * s), (a + b) * math.sin(s) - far * math.sin((a + b) / b * s)))
        else:
            out.append(((a - b) * math.cos(s) + far * math.cos((a - b) / b * s), (a - b) * math.sin(s) - far * math.sin((a - b) / b * s)))
    return out


def wheels(v):
    """作る歯車の歯数。輪の中で転がせる大きさだけ"""
    return [v["wheel"]] + [z for z in EXTRA if v["set"] and z != v["wheel"] and z <= v["ring"] - 14]


def plate(points, thick, inner=(), rounds=()):
    """輪郭を押し出した板。inner は中の穴の輪郭、rounds は丸い穴 (x, y, 半径)。穴も1枚の面に描いて、一度に押し出す"""
    wires = [Part.Wire(Part.makePolygon([vec(*p) for p in points + points[:1]]))]
    wires += [Part.Wire(Part.makePolygon([vec(*p) for p in q + q[:1]])) for q in inner]
    wires += [Part.Wire(Part.makeCircle(r, vec(x, y, 0))) for x, y, r in rounds]
    shape = Part.Face(wires).extrude(vec(0, 0, thick))
    whole = abs(area(points)) - sum(abs(area(q)) for q in inner) - sum(math.pi * r * r for _, _, r in rounds)
    if shape.isNull() or len(shape.Solids) != 1 or abs(shape.Volume - whole * thick) > 1e-3 * whole * thick:
        shape = Part.Face(wires[0]).extrude(vec(0, 0, thick))       # うまく描けないときは、1つずつ抜く
        tools = [Part.Face(w).extrude(vec(0, 0, thick + 2)) for w in wires[1:]]
        for tool in tools:
            tool.translate(vec(0, 0, -1))
        shape = Kit.carve(shape, tools)
    return shape


def area(points):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) / 2


def number(value, x, y, thick, size):
    out = []
    for solid in Kit.text_solids(str(value), 30.0, size, 2.0, size):
        solid.translate(vec(x, y, thick - 0.6))
        out.append(solid)
    return out


def build(v, step=None):
    say = step or (lambda *_: None)
    m, thick, gap = v["module"], v["thick"], v["gap"]
    say(10, t("輪を作っています...", "Creating the ring..."))
    outer = outer_teeth(v)
    ring = plate(gear(outer, m, ADD, DED, -gap / 2), thick, [gear(v["ring"], m, DED, ADD, gap / 2)])
    middle = (m * (v["ring"] / 2 + DED) + m * (outer / 2 - DED)) / 2
    ring = Kit.carve(ring, number(v["ring"], 0, middle, thick, 5.0) + number(outer, 0, -middle, thick, 5.0))
    out = [("Spiro_Ring", t("模様定規の輪", "Spiro ring"), ring, (0.2, 0.5, 0.8))]
    colors = ((0.93, 0.35, 0.3), (0.97, 0.7, 0.15), (0.3, 0.7, 0.45), (0.6, 0.4, 0.75), (0.2, 0.7, 0.75))
    teeth = wheels(v)
    right = m * (outer / 2 + ADD) + 6.0
    top = right - 6.0
    y, widest = top, 0.0
    for i, z in enumerate(teeth):
        say(30 + 60 * i / len(teeth), t(f"歯車を作っています（{z} 枚歯）...", f"Creating the {z}-tooth wheel..."))
        holes = pen_holes(z, v)
        wheel = plate(gear(z, m, ADD, DED, -gap / 2), thick, (), [(r * math.cos(a), r * math.sin(a), v["pen"] / 2) for r, a in holes])
        tools = []
        size = 5.0
        spot = label_spot(z, v, holes, size * 1.5, size)
        if spot is None:
            size = 3.6
            spot = label_spot(z, v, holes, size * 1.5, size)
        if spot:
            tools += number(z, spot[0], spot[1], thick, size)
        wheel = Kit.carve(wheel, tools)
        r = m * (z / 2 + ADD)
        if y - 2 * r < -top and i:                  # 縦に並ばなくなったら、次の列へ
            right, y, widest = right + widest + 4.0, top, 0.0
        wheel.translate(vec(right + r, y - r, 0))
        y -= 2 * r + 4.0
        widest = max(widest, 2 * r)
        out.append((f"Spiro_Wheel_{z}", t(f"歯車 {z}", f"Wheel {z}"), wheel, colors[i % len(colors)]))
    return out


class SpiroDialog(Kit.KitDialog):
    PICTURE = (430, 430)

    def __init__(self, parent=None):
        super(SpiroDialog, self).__init__(t("模様が描ける歯車定規作成", "Spiral Pattern Ruler Maker"), parent)
        self.heading(t("描きたい模様", "Pattern"))
        self.combo_ring = self.combo(t("輪の内側の歯:", "Ring teeth:"), [t(f"{z} 枚", str(z)) for z in RINGS], 1)
        self.combo_wheel = self.combo(t("転がす歯車の歯:", "Wheel teeth:"), [t(f"{z} 枚", str(z)) for z in WHEELS], WHEELS.index(52))
        self.chk_outside = self.check(t("輪の外側を転がした模様を見る", "Preview rolling around the outside"), False)
        self.spin_first = self.whole(t("下絵に使う穴（外から）:", "Hole to preview (from outside):"), 2, 1, 24, t(" 番目", ""))
        self.chk_three = self.check(t("穴を変えて、3色で重ねて見る", "Preview three holes in three colors"), True)
        self.heading(t("作る物", "Parts"))
        self.chk_set = self.check(t("ほかの大きさの歯車も一緒に作る（セット）", "Also make a set of other wheels"), True)
        self.spin_module = self.spin(t("歯の大きさ（モジュール）:", "Tooth size (module):"), 1.2, 1.0, 2.0, 0.1, "", 2)
        self.spin_pen = self.spin(t("ペンの穴の直径:", "Pen hole diameter:"), 2.6, 1.0, 8.0, 0.1)
        self.spin_pen.setToolTip(t("ペン先の細い所が、すっと通る大きさ。ボールペンは2.6 mm前後です。", "Just large enough for the pen tip. About 2.6 mm for ball pens."))
        self.spin_step = self.spin(t("穴ごとの、中心へ寄る長さ:", "Step between holes:"), 2.0, 0.5, 6.0, 0.5)
        self.spin_thick = self.spin(t("厚み:", "Thickness:"), 3.0, 1.6, 6.0, 0.2)
        self.spin_gap = self.spin(t("歯のすき間:", "Tooth clearance:"), 0.3, 0.1, 0.6, 0.05, " mm", 2)
        self.start()

    def values(self):
        return {"ring": RINGS[self.combo_ring.currentIndex()], "wheel": WHEELS[self.combo_wheel.currentIndex()],
                "outside": self.chk_outside.isChecked(), "first": self.spin_first.value(), "three": self.chk_three.isChecked(),
                "set": self.chk_set.isChecked(), "module": self.spin_module.value(), "pen": self.spin_pen.value(),
                "step": self.spin_step.value(), "thick": self.spin_thick.value(), "gap": self.spin_gap.value()}

    def status(self):
        v = self.values()
        big = outer_teeth(v) if v["outside"] else v["ring"]
        share = math.gcd(big, v["wheel"])
        size = v["module"] * (outer_teeth(v) + 2 * ADD)
        holes = pen_holes(v["wheel"], v)
        lines = [t(f"<b>花びら {big // share} 枚の模様</b>（{v['wheel'] // share} 周で、始めの所に戻ります）",
                   f"<b>{big // share} petals</b> (closes after {v['wheel'] // share} turns)"),
                 t(f"輪の直径: {size:.0f} mm / ペンの穴: {len(holes)} 個 / 歯車: {len(wheels(v))} 枚",
                   f"Ring: {size:.0f} mm / Pen holes: {len(holes)} / Wheels: {len(wheels(v))}"),
                 t("輪を、はがせる粘着剤などで紙に留め、歯車を軽く押しつけながら回します。", "Fix the ring to the paper with removable putty and roll the wheel gently.")]
        notes, good = [], True
        if v["wheel"] > v["ring"] - 14:
            good = False
            notes.append(t("この歯車は、輪の中で転がすには大きすぎます。輪を大きくするか、歯車を小さくしてください。",
                           "This wheel is too large for the ring. Choose a larger ring or a smaller wheel."))
        elif not holes:
            good = False
            notes.append(t("歯車が小さく、ペンの穴をあけられません。", "The wheel is too small for a pen hole."))
        elif v["first"] > len(holes):
            notes.append(t(f"この歯車の穴は {len(holes)} 個までなので、下絵はいちばん内側の穴です。", f"This wheel has only {len(holes)} holes; the innermost is previewed."))
        if size > 250:
            notes.append(t("輪が大きいので、プリンターに乗るか確かめてください。", "The ring is large. Check that it fits your printer."))
        return lines, notes, good

    def paint(self, painter, width, height):
        from Core.QtCompat import QtCore, QtGui
        v = self.values()
        holes = pen_holes(v["wheel"], v)
        if not holes or v["wheel"] > v["ring"] - 14:
            return
        m = v["module"]
        reach = m * (outer_teeth(v) / 2 + ADD) + (2 * m * (v["wheel"] / 2 + ADD) if v["outside"] else 0)
        place, k = Kit.fit([(-reach, -reach), (reach, reach)], width, height, 8)
        body = QtGui.QPainterPath()
        for points in (gear(outer_teeth(v), m, ADD, DED), gear(v["ring"], m, DED, ADD)):
            body.addPolygon(QtGui.QPolygonF([place(p) for p in points + points[:1]]))
        painter.setPen(QtGui.QPen(QtGui.QColor(120, 150, 185)))
        painter.setBrush(QtGui.QBrush(QtGui.QColor(214, 228, 243)))
        painter.drawPath(body)
        small = m * v["wheel"] / 2
        shift = m * outer_teeth(v) / 2 + small if v["outside"] else m * v["ring"] / 2 - small
        first = min(v["first"], len(holes)) - 1
        picks = [first] + ([i for i in (first + 3, first + 6) if i < len(holes)] if v["three"] else [])
        painter.setBrush(QtCore.Qt.NoBrush)
        for color, i in zip(SHOWN, picks):
            painter.setPen(QtGui.QPen(QtGui.QColor(*color), 1.1))
            painter.drawPolyline(QtGui.QPolygonF([place(p) for p in curve(v, holes[i][0])]))
        Kit.polygon(painter, place, [(x + shift, y) for x, y in gear(v["wheel"], m, ADD, DED)], (250, 205, 90, 95), (190, 140, 40))
        painter.setPen(QtGui.QPen(QtGui.QColor(150, 105, 25)))
        for i, (r, a) in enumerate(holes):
            tone = SHOWN[picks.index(i)] if i in picks else (255, 255, 255)
            painter.setBrush(QtGui.QBrush(QtGui.QColor(*tone)))
            painter.drawEllipse(place((shift + r * math.cos(a), r * math.sin(a))), v["pen"] / 2 * k, v["pen"] / 2 * k)


class Tool_MakeSpiroRuler:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "art_spiro.png"), "MenuText": "模様が描ける歯車定規作成",
                "ToolTip": "輪の中で歯車を転がすと、花のような模様が描ける定規を作ります。描ける模様は、作る前に画面で見られます"}

    def Activated(self):
        dlg = SpiroDialog(FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        v = dlg.values()
        Kit.create(t("模様が描ける歯車定規作成", "Spiral Pattern Ruler Maker"), "SpiroRuler", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeSpiroRuler", Tool_MakeSpiroRuler())

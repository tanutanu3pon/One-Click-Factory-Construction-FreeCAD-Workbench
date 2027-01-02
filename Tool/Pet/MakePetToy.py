# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Pet/MakePetToy.py
"""おやつの入る遊び道具。転がすとおやつが出るボール、起き上がりこぼし、手や鼻で探す手さぐりトレー"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

BALL, ROLY, TRAY = range(3)
PITCH, DEEP, LOOSE, NECK = 5.0, 0.8, 0.4, 10.0       # ふたのねじ: 1回転で進む長さ・山の高さの半分・すき間・長さ
#       直径 穴  トレーの1マス
PETS = ((75, 16, 60), (95, 20, 75), (120, 26, 90), (60, 13, 55), (60, 14, 50))
COLORS = ((0.96, 0.62, 0.32), (0.45, 0.72, 0.90), (0.55, 0.78, 0.48))


def pet_names():
    return [t("小型犬", "Small dog"), t("中型犬", "Medium dog"), t("大型犬", "Large dog"), t("猫", "Cat"), t("うさぎ", "Rabbit")]


def kind_names():
    return [t("おやつボール", "Treat ball"), t("起き上がりこぼし", "Roly-poly treat toy"), t("手さぐりトレー", "Foraging tray")]


def plan(v):
    p = dict(v)
    R = p["R"] = v["size"] / 2
    p["T"] = 3.5
    p["top"] = R if v["kind"] == BALL else 1.45 * R  # 上半分の高さ
    p["n"] = math.sqrt(max(R * R - (NECK + 1) ** 2, 1)) - DEEP - LOOSE - 3.5     # ねじの太さの半分
    p["nr"] = p["n"] - DEEP - 2.6                    # ねじの内側
    p["fill"] = R * 0.30                             # 起き上がりこぼしの、中まで詰まった所の上の面（中心からの深さ）
    return p


def upper_r(p, z):
    """上半分の、高さ z の半径"""
    return p["R"] * math.sqrt(max(1 - (z / p["top"]) ** 2, 0))


def weight(p):
    """起き上がりこぼしの (重心の高さ, 体積 cm³)。0 が玉の中心。マイナスなら起き上がる。えさは入れない"""
    R, T, N = p["R"], p["T"], 400
    mass = moment = 0.0
    for i in range(N):
        z = -R + (R + p["top"]) * (i + 0.5) / N
        dz = (R + p["top"]) / N
        if z < 0:
            out = math.sqrt(max(R * R - z * z, 0))
            hole = p["nr"] if z > -p["fill"] else 0.0
        else:
            out = upper_r(p, z)
            k = 1 - (z / (p["top"] - T)) ** 2
            hole = min((R - T) * math.sqrt(k), p["nr"] if z < zero(p) else 1e9) if k > 0 else 0.0
        a = math.pi * max(out * out - hole * hole, 0) * dz
        mass += a
        moment += a * z
    return moment / mass, mass / 1000


def zero(p):
    """上半分の内側で、丸い天井が始まる高さ"""
    return (p["top"] - p["T"]) * math.sqrt(max(1 - (p["nr"] / (p["R"] - p["T"])) ** 2, 0))


def halves(p):
    """(下, 上)。どちらも、合わせ目が z = 0"""
    R, T, nr = p["R"], p["T"], p["nr"]
    r = R - T
    if p["kind"] == BALL:
        z0 = -math.sqrt(r * r - nr * nr)
        room = [("line", (0, -r)), ("arc", (r * math.sin(0.5 * math.asin(nr / r)), -r * math.cos(0.5 * math.asin(nr / r))), (nr, z0))]
    else:
        room = [("line", (0, -p["fill"])), ("line", (nr, -p["fill"]))]
    room += [("line", (nr, NECK + 2)), ("line", (0, NECK + 2))]
    low = Lathe.turned([("line", (0, -R)), ("arc", (R * math.sqrt(0.5), -R * math.sqrt(0.5)), (R, 0)), ("line", (0, 0))])
    neck = Lathe.turned([("line", (0, -2)), ("line", (p["n"] - 0.1, -2)), ("line", (p["n"] - 0.1, 1.5)), ("line", (0, 1.5))])
    low = Kit.carve(Kit.join(low, [neck, Lathe.screw(p["n"], DEEP, PITCH, 0.8, NECK)]), [Lathe.turned(room)])

    def _dome(wide, high, a0=0.0, n=14):
        """だ円の曲線。角度 a0 から頂上まで"""
        return [(wide * math.cos(a), high * math.sin(a)) for a in (a0 + (math.pi / 2 - a0) * i / n for i in range(n + 1))]
    top = Lathe.turned([("line", (0, 0)), ("line", (R, 0)), ("curve", [(x if i < 13 else 0.0, z) for i, (x, z) in enumerate(_dome(R, p["top"])[1:])])])
    zc = zero(p)
    inner = _dome(r, p["top"] - T, math.asin(min(zc / (p["top"] - T), 1.0)))
    hole = Lathe.turned([("line", (0, -1)), ("line", (nr, -1)), ("line", (nr, inner[0][1])), ("curve", [(x if i < 13 else 0.0, z) for i, (x, z) in enumerate(inner[1:])])])
    cut = [hole, Lathe.screw(p["n"] + LOOSE, DEEP, PITCH, -0.6, NECK + 0.6)]
    d = p["hole"] / 2
    for i in range(p["holes"]):
        a = 2 * math.pi * i / p["holes"]
        if p["kind"] == BALL:
            up = math.radians(58)
            way = vec(math.cos(a) * math.cos(up), math.sin(a) * math.cos(up), math.sin(up))
            start, far = way * (R * 0.55), R
        else:
            way, start, far = vec(math.cos(a), math.sin(a), 0), vec(0, 0, 0.72 * R), 1.3 * R
        cut.append(Part.makeCylinder(d, far, start, way))
    return low, Kit.carve(top, cut)


def cells(p):
    """トレーのくぼみ: [(種類, x, y), ...]。種類は 0 = 丸いくぼみ、1 = 長い溝、2 = 柱のある四角、3 = 輪の溝"""
    n, m, c = p["nx"], p["ny"], p["cell"]
    return [((i + 2 * j + (j % 2)) % 4, (i - (n - 1) / 2) * c, (j - (m - 1) / 2) * c) for j in range(m) for i in range(n)]


def tray(p):
    c, high = p["cell"], p["high"]
    w, h = p["nx"] * c + 12, p["ny"] * c + 12
    half, deep = c / 2 - 4, high - 3.0
    cut = []
    for kind, x, y in cells(p):
        if kind == 0:
            b = min(deep * 0.6, half * 0.5)
            one = Lathe.turned([("line", (0, 3)), ("line", (half - b, 3)), Lathe.bend((half - b, 3 + b), b, -90, 0), ("line", (half, high + 1)), ("line", (0, high + 1))])
        elif kind == 1:
            wide = (2 * half - 5) / 2
            one = Part.makeCompound([Kit.slab(-half, s * (wide / 2 + 2.5) - wide / 2, 2 * half, wide, deep + 1, wide / 2 - 0.5).translated(vec(0, 0, 3)) for s in (-1, 1)])
        elif kind == 2:
            one = Kit.slab(-half, -half, 2 * half, 2 * half, deep + 1, 6).translated(vec(0, 0, 3))
            q = half * 0.45
            one = one.cut(Part.makeCompound([Part.makeCylinder(half * 0.14, deep + 4, vec(a * q, b * q, 2)) for a in (-1, 1) for b in (-1, 1)]))
        else:
            one = Lathe.turned([("line", (half * 0.38, 3)), ("line", (half, 3)), ("line", (half, high + 1)), ("line", (half * 0.38, high + 1))])
        cut += [s.translated(vec(x, y, 0)) for s in one.Solids]
    return Kit.carve(Kit.slab(-w / 2, -h / 2, w, h, high, 10), cut)


def build(v, step=None):
    p = plan(v)
    if v["kind"] == TRAY:
        return [("PetToy_Tray", kind_names()[TRAY], tray(p), COLORS[2])]
    low, top = halves(p)
    gap = p["R"] + 8 if v["open"] else 0
    low.translate(vec(-gap, 0, p["R"]))
    top.translate(vec(gap, 0, 0 if v["open"] else p["R"]))
    return [("PetToy_Lower", t("下の半分", "Lower half"), low, COLORS[0]), ("PetToy_Upper", t("上の半分（穴あき）", "Upper half (with holes)"), top, COLORS[1])]


class PetToyDialog(Kit.KitDialog):
    PICTURE = (400, 340)

    def __init__(self, parent=None):
        super(PetToyDialog, self).__init__(t("おやつの遊び道具作成", "Treat Toys"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), kind_names())
        self.combo_pet = self.combo(t("ペット:", "Pet:"), pet_names())
        self.spin_size = self.spin(t("ボールの直径:", "Ball diameter:"), 75, 50, 200, 5)
        self.spin_hole = self.spin(t("おやつの出る穴の直径:", "Treat hole diameter:"), 16, 5, 50, 1)
        self.spin_holes = self.whole(t("穴の数:", "Number of holes:"), 2, 1, 4)
        self.chk_open = self.check(t("開けて並べる（印刷の向き）", "Laid out open (for printing)"), False)
        self.spin_cell = self.spin(t("トレーの1マス:", "Tray cell size:"), 60, 25, 150, 5)
        self.spin_nx = self.whole(t("横のマスの数:", "Cells across:"), 3, 1, 8)
        self.spin_ny = self.whole(t("縦のマスの数:", "Cells down:"), 2, 1, 8)
        self.spin_high = self.spin(t("トレーの高さ:", "Tray height:"), 24, 10, 80, 1)
        self.combo_pet.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        size, hole, cell = PETS[self.combo_pet.currentIndex()]
        for box, x in ((self.spin_size, size), (self.spin_hole, hole), (self.spin_cell, cell)):
            box.setValue(x)

    def values(self):
        size = self.spin_size.value()
        return {"kind": self.combo_kind.currentIndex(), "pet": self.combo_pet.currentIndex(), "size": size, "hole": min(self.spin_hole.value(), size * 0.3), "holes": self.spin_holes.value(), "open": self.chk_open.isChecked(),
                "cell": self.spin_cell.value(), "nx": self.spin_nx.value(), "ny": self.spin_ny.value(), "high": self.spin_high.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        flat = v["kind"] == TRAY
        for box in (self.spin_size, self.spin_hole, self.spin_holes, self.chk_open):
            box.setEnabled(not flat)
        for box in (self.spin_cell, self.spin_nx, self.spin_ny, self.spin_high):
            box.setEnabled(flat)
        notes = []
        if flat:
            lines = ["<b>" + t(f"トレー {v['nx'] * v['cell'] + 12:.0f} × {v['ny'] * v['cell'] + 12:.0f} mm、くぼみ {v['nx'] * v['ny']} か所", f"Tray {v['nx'] * v['cell'] + 12:.0f} x {v['ny'] * v['cell'] + 12:.0f} mm with {v['nx'] * v['ny']} cells") + "</b>",
                     t("丸いくぼみ・長い溝・柱のある四角・輪の溝を、順に並べます。えさを入れて、前足や鼻先で出してもらいます。", "Round wells, long slots, pegged squares and ring grooves. Hide food in them for paws and noses to find.")]
        else:
            lines = ["<b>" + t(f"直径 {v['size']:.0f} mm、上と下はねじで開きます", f"{v['size']:.0f} mm across, the halves screw together") + "</b>", t("おやつは、穴より少し小さい物を入れます。出にくいときは、穴を大きくしてください。", "Use treats slightly smaller than the holes. Enlarge the holes if they do not come out.")]
            if v["kind"] == ROLY:
                g, size = weight(p)
                lines.append(t(f"重心は、玉の中心より {abs(g):.1f} mm {'下' if g < 0 else '上'}です。" + ("倒しても起き上がります。" if g < -1 else "このままでは起き上がりません。"), f"Center of gravity is {abs(g):.1f} mm {'below' if g < 0 else 'above'} the ball center. " + ("It rights itself." if g < -1 else "It will not right itself.")))
                lines.append(t("下の半分は、中まで詰めて（充填率100%）印刷してください。上の半分は、軽く印刷します。", "Print the lower half solid (100% infill) and the upper half light."))
            notes.append("<b>" + t("口に入る大きさの物は、のどに詰まります。口にすっぽり入らないか、必ず確かめてください。迷ったら、大きいほうにします。", "A ball that fits in the mouth can choke the pet. Check that it cannot fit, and choose the larger size if unsure.") + "</b>")
        notes.append(t("かみくだく子には向きません。遊ぶときはそばで見て、割れや欠けが出たら、すぐに捨ててください。", "Not for strong chewers. Watch the pet while it plays, and throw the toy away as soon as it cracks or chips."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        one, two, white = (246, 166, 90), (120, 186, 230), (255, 255, 255)
        if p["kind"] == TRAY:
            w, h = p["nx"] * p["cell"] + 12, p["ny"] * p["cell"] + 12
            place, _k = Kit.fit([(-w / 2, -h / 2), (w / 2, h / 2)], width, height)
            green, dark = (160, 210, 145), (104, 160, 92)
            Kit.polygon(painter, place, Kit.box(-w / 2, -h / 2, w / 2, h / 2), green)
            half = p["cell"] / 2 - 4
            for kind, x, y in cells(p):
                if kind == 0:
                    Kit.polygon(painter, place, Kit.circle(x, y, half), dark)
                elif kind == 1:
                    for s in (-1, 1):
                        m = y + s * (half / 2 + 1.25)
                        Kit.polygon(painter, place, Kit.box(x - half, m - half / 2 + 1.25, x + half, m + half / 2 - 1.25), dark)
                elif kind == 2:
                    Kit.polygon(painter, place, Kit.box(x - half, y - half, x + half, y + half), dark)
                    for a in (-1, 1):
                        for b in (-1, 1):
                            Kit.polygon(painter, place, Kit.circle(x + a * half * 0.45, y + b * half * 0.45, half * 0.14, 16), green)
                else:
                    Kit.polygon(painter, place, Kit.circle(x, y, half), dark)
                    Kit.polygon(painter, place, Kit.circle(x, y, half * 0.38), green)
            return
        R, T, nr = p["R"], p["T"], p["nr"]
        place, _k = Kit.fit([(-R, -R), (R, p["top"])], width, height)
        Kit.polygon(painter, place, [(R * math.cos(a), R * math.sin(a)) for a in (math.pi + math.pi * i / 40 for i in range(41))], one)
        Kit.polygon(painter, place, [(R * math.cos(a), p["top"] * math.sin(a)) for a in (math.pi * i / 40 for i in range(41))], two)
        n = p["n"] + DEEP
        Kit.polygon(painter, place, Kit.box(-n, 0, n, NECK), one)
        r, top = R - T, p["top"] - T
        zc = zero(p)
        a0 = math.asin(min(zc / top, 1.0))
        dome = [(r * math.cos(a), top * math.sin(a)) for a in (a0 + (math.pi - 2 * a0) * i / 30 for i in range(31))]
        if p["kind"] == BALL:
            low = [(r * math.cos(a), r * math.sin(a)) for a in (math.pi + a0 + (math.pi - 2 * a0) * i / 30 for i in range(31))]
        else:
            low = [(-nr, -p["fill"]), (nr, -p["fill"])]
        Kit.polygon(painter, place, dome + low, white)
        d = p["hole"] / 2
        if p["kind"] == BALL:
            a = math.radians(58)
            ux, uz = math.cos(a), math.sin(a)
            Kit.polygon(painter, place, [(ux * s - uz * q, uz * s + ux * q) for s, q in ((r - 3, -d), (R + 1, -d), (R + 1, d), (r - 3, d))], white, None)
        else:
            z = 0.72 * R
            x = upper_r(p, z)
            Kit.polygon(painter, place, Kit.box(x - T * 2 - 3, z - d, x + 4, z + d), white, None)
            g = weight(p)[0]
            Kit.polygon(painter, place, Kit.circle(0, g, R * 0.05, 16), (215, 50, 40))
        for i in range(7):                           # おやつ
            Kit.polygon(painter, place, Kit.circle(nr * 0.6 * math.cos(2.4 * i), (-r * 0.55 if p["kind"] == BALL else -p["fill"] + d) + d * 0.9 * (i % 3), d * 0.55, 12), (176, 116, 62))


class Tool_MakePetToy:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pet_toy.png"), "MenuText": "おやつの遊び道具作成",
                "ToolTip": "犬や猫のための、おやつの入る遊び道具を作ります。転がすとおやつが出るボール、起き上がりこぼし、前足や鼻で探す手さぐりトレーの3種類です"}

    def Activated(self):
        dlg = PetToyDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("おやつの遊び道具作成", "Treat Toys"), "PetToy", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakePetToy", Tool_MakePetToy())

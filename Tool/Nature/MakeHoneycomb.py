# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/MakeHoneycomb.py
"""ハチの巣の断面。ミツバチの巣板（六角の部屋が裏表にならぶ）と、スズメバチの巣を半分に切った形"""
import math
import random

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

FRAME, PIECE, HORNET = range(3)
WAX, HONEY, CAP, WOOD, LARVA, PAPER, COMB = (0.96, 0.78, 0.36), (0.88, 0.50, 0.08), (0.90, 0.72, 0.42), (0.74, 0.55, 0.36), (0.98, 0.97, 0.92), (0.72, 0.56, 0.38), (0.86, 0.80, 0.68)


def hexa(x, y, r, turn=30):
    return [(x + r * math.cos(math.radians(60 * i + turn)), y + r * math.sin(math.radians(60 * i + turn))) for i in range(6)]


def cells(v):
    """巣の部屋の中心の一覧。大きさ（向かい合う辺の間）が cell、壁が wall"""
    p = v["cell"] + v["wall"]
    nx, ny = v["nx"], v["ny"]
    out = []
    for j in range(ny):
        for i in range(nx):
            x, y = (i - (nx - 1) / 2 + (0.25 if j % 2 else -0.25)) * p, (j - (ny - 1) / 2) * p * math.sqrt(3) / 2
            if v["kind"] == PIECE and (x / ((nx + 0.3) * p / 2)) ** 2 + (y / ((ny + 0.6) * p * math.sqrt(3) / 4)) ** 2 > 0.92:
                continue
            out.append((x, y))
    return out, p


def border(v, spots, p):
    """巣板の外の形"""
    a, b = v["cell"] / 2, v["cell"] / math.sqrt(3)
    if v["kind"] == FRAME:
        x1, y1 = max(x for x, _y in spots) + a + v["wall"] * 1.5, max(y for _x, y in spots) + b + v["wall"] * 1.5
        x0, y0 = min(x for x, _y in spots) - a - v["wall"] * 1.5, min(y for _x, y in spots) - b - v["wall"] * 1.5
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    far = max(math.hypot(x, y) for x, y in spots) * 2
    ring = []                                        # いちばん外の部屋を、少し離れて囲む線
    for i in range(36):
        c, s = math.cos(math.pi * i / 18), math.sin(math.pi * i / 18)
        ring.append((max(x * c + y * s for x, y in spots) + b + v["wall"] * 1.6, c, s))
    out = []
    for (d0, c0, s0), (d1, c1, s1) in zip(ring, ring[1:] + ring[:1]):
        k = c0 * s1 - c1 * s0
        out.append(((d0 * s1 - d1 * s0) / k, (c0 * d1 - c1 * d0) / k))
    return [q for q in out if math.hypot(*q) < far * 3]


def bees(v):
    """ミツバチの巣板"""
    spots, p = cells(v)
    ring, r, deep, mid = border(v, spots, p), v["cell"] / math.sqrt(3), v["deep"], 1.0
    holes = [hexa(x, y, r) for x, y in spots]
    top = Kit.pierced(ring, holes, deep, mid / 2)
    plate = Kit.plate(ring, mid, -mid / 2)
    both = [top]
    if v["double"]:                                  # 裏の部屋は、表の壁の角に中心が来るようにずれる
        dx = p / 2 if v["kind"] == PIECE else 0.0
        x0, x1, y0, y1 = min(q[0] for q in ring), max(q[0] for q in ring), min(q[1] for q in ring), max(q[1] for q in ring)
        back = []
        for x, y in [(x + dx, y + p / math.sqrt(3) / 2) for x, y in spots]:
            pts = hexa(x, y, r)
            if v["kind"] == FRAME and all(x0 + v["wall"] * 0.5 < a < x1 - v["wall"] * 0.5 and y0 + v["wall"] * 0.5 < b < y1 - v["wall"] * 0.5 for a, b in pts) or v["kind"] == PIECE and all(inside(q, ring, 0.3) for q in pts):
                back.append(pts)
        both.append(Kit.pierced(ring, back, deep, -mid / 2 - deep))
    rows = [("Hive_Comb", t("巣板（ろう）", "Comb (wax)"), Kit.join(plate, both), WAX)]
    luck = random.Random(v["seed"])
    honey, caps, larvae = [], [], []
    for x, y in spots:                               # 上のほうはハチミツ、下のほうは子ども
        up = (y - min(q[1] for q in spots)) / max(max(q[1] for q in spots) - min(q[1] for q in spots), 1)
        dice = luck.random()
        if dice > v["fill"] / 100:
            continue
        z = mid / 2
        if up + luck.uniform(-0.15, 0.15) > 0.42:
            h = deep * luck.uniform(0.55, 0.9)
            honey.append(Kit.plate(hexa(x, y, r - 0.02), h, z))
            if luck.random() < 0.3:
                honey.pop()
                honey.append(Kit.plate(hexa(x, y, r - 0.02), deep - 1.0, z))
                caps.append(Kit.plate(hexa(x, y, r - 0.02), 1.3, z + deep - 1.0))
        elif luck.random() < 0.5:
            caps.append(Kit.join(Kit.plate(hexa(x, y, r - 0.02), 1.2, z + deep - 1.2), [Part.makeCone(r * 0.72, r * 0.35, 0.8, vec(x, y, z + deep - 0.05))]))
        else:                                        # 丸まった幼虫
            q = v["cell"] * 0.2
            one = Part.makeTorus(v["cell"] / 2 - q - 0.3, q, vec(0, 0, 0), vec(0, 0, 1))
            one = one.cut(Part.makeBox(v["cell"], v["cell"], 4 * q, vec(0, 0, -2 * q)))
            one.rotate(vec(0, 0, 0), vec(0, 0, 1), luck.uniform(0, 360))
            larvae.append(one.translated(vec(x, y, z + q + 0.02)))
    for name, label, many, color, *clear in (("Hive_Honey", t("ハチミツ", "Honey"), honey, HONEY, 25), ("Hive_Cap", t("ふたをした部屋", "Capped cells"), caps, CAP), ("Hive_Larva", t("幼虫", "Larvae"), larvae, LARVA)):
        if many:
            rows.append((name, label, Part.makeCompound(many), color, *clear))
    if v["kind"] == FRAME:                           # 養蜂箱の木の枠
        (x0, y0), _a, (x1, y1), _b = ring
        w, d = 9.0, (2 * deep + mid if v["double"] else deep + mid) * 0.9
        zc = 0.0 if v["double"] else (deep + mid) / 2 - mid / 2
        bar = [Part.makeBox(x1 - x0 + 2 * w + 36, w * 1.3, d, vec(x0 - w - 18, y1, zc - d / 2)), Part.makeBox(x1 - x0 + 2 * w, w, d, vec(x0 - w, y0 - w, zc - d / 2))] + [Part.makeBox(w, y1 - y0, d, vec(x, y0, zc - d / 2)) for x in (x0 - w, x1)]
        rows.append(("Hive_Frame", t("木の枠", "Wooden frame"), Kit.join(bar[0], bar[1:]), WOOD))
    low = min(r_[2].BoundBox.ZMin for r_ in rows)
    for r_ in rows:
        r_[2].translate(vec(0, 0, -low))
    return rows


def inside(q, ring, gap):
    """出っ張りだけの多角形の、ふちから gap 以上の内側か"""
    for a, b in zip(ring, ring[1:] + ring[:1]):
        L = math.dist(a, b)
        if L > 1e-9 and ((b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0])) / L < gap:
            return False
    return True


def girth(R, H, z):
    """スズメバチの巣の、高さ z の半径（上が太い、たまごの形）"""
    u = 2 * z / H - 1
    return R * math.sqrt(max(1 - u * u, 0.0)) * (1 + 0.12 * u)


def hornet(v):
    """半分に切ったスズメバチの巣。切り口は y = 0、奥が +y"""
    R, H, th = v["nest"] / 2, v["nest"] * 1.15, max(2.0, 0.045 * v["nest"])

    def _egg(r, h, z0):
        pts = [(girth(r, h, h * (1 - math.cos(math.pi * i / 16)) / 2), z0 + h * (1 - math.cos(math.pi * i / 16)) / 2) for i in range(1, 16)]
        return Lathe.turned([("line", (0, z0)), ("curve", pts + [(0, z0 + h)])])
    shell = Kit.carve(_egg(R, H, 0), [_egg(R - th, H - 2 * th, th)])
    door = Part.makeCylinder(0.11 * R, 2 * R, vec(0, 0, H * 0.34), vec(0.85, 0.5, -0.1))
    shell = Kit.carve(shell, [Part.makeBox(4 * R, 2 * R, 2 * H, vec(-2 * R, -2 * R, -H / 2)), door])
    twig = Part.makeCylinder(0.07 * R, 2.6 * R, vec(-1.3 * R, 0.25 * R, H + 0.02 * R), vec(1, 0, 0))
    rows = [("Hive_Shell", t("巣の外側（紙のような皮）", "Outer shell (paper)"), Kit.join(shell, [Part.makeCylinder(0.10 * R, 0.10 * R, vec(0, 0.25 * R, H - 0.07 * R))]).cut(twig), PAPER), ("Hive_Branch", t("木の枝", "Branch"), twig, (0.42, 0.30, 0.20))]
    n, size, wall, layers, posts = v["layers"], v["cell"], v["wall"], [], []
    p, r = size + wall, size / math.sqrt(3)
    gap = (H - 2 * th) * 0.80 / n
    high = gap * 0.52
    for k in range(n):
        z = th + (H - 2 * th) * 0.13 + gap * k
        q = min(girth(R - th, H - 2 * th, z - th), girth(R - th, H - 2 * th, z + high - th)) * 0.9
        ring = [(q * math.cos(math.pi * i / 24), 0.3 + q * math.sin(math.pi * i / 24)) for i in range(25)]
        holes, m = [], int(q / p) + 2
        for j in range(m * 2):
            for i in range(-m, m + 1):
                pts = hexa((i + (0.5 if j % 2 else 0)) * p, 0.3 + wall + r + j * p * math.sqrt(3) / 2, r)
                if all(inside(s, ring, wall * 0.6) for s in pts):
                    holes.append(pts)
        part = Kit.plate(ring, 1.4, z + high - 1.4)
        layers.append(Kit.join(part, [Kit.pierced(ring, holes, high - 1.4, z)]) if holes else Kit.plate(ring, high, z))
        if k < n - 1:                                # 段と段をつなぐ柱
            posts += [Part.makeCylinder(max(1.2, 0.03 * R), gap - high, vec(x * q, 0.3 * q, z + high)) for x in (-0.45, 0, 0.45)]
    rows.append(("Hive_Comb", t("巣の段（部屋は下向き）", "Comb layers (cells face down)"), Part.makeCompound(layers), COMB))
    if posts:
        rows.append(("Hive_Post", t("段をつなぐ柱", "Pillars between layers"), Part.makeCompound(posts), (0.60, 0.46, 0.30)))
    return rows


def build(v, step=None):
    return hornet(v) if v["kind"] == HORNET else bees(v)


class HoneycombDialog(Kit.KitDialog):
    PICTURE = (400, 360)

    def __init__(self, parent=None):
        super(HoneycombDialog, self).__init__(t("ハチの巣の断面作成", "Honeycomb and Nest Section"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("ミツバチの巣板（木の枠付き）", "Honeybee comb in a wooden frame"), t("ミツバチの巣のかけら", "Piece of honeycomb"), t("スズメバチの巣（半分に切った形）", "Hornet nest (cut in half)")])
        self.spin_cell = self.spin(t("部屋の大きさ（向かい合う辺の間）:", "Cell size (across flats):"), 10, 4, 40, 1)
        self.spin_wall = self.spin(t("部屋の壁の厚さ:", "Cell wall thickness:"), 1, 0.4, 4, 0.2)
        self.spin_deep = self.spin(t("部屋の深さ:", "Cell depth:"), 14, 3, 60, 1)
        self.spin_nx = self.whole(t("横の数:", "Cells across:"), 12, 3, 25)
        self.spin_ny = self.whole(t("縦の数:", "Cells down:"), 9, 3, 20)
        self.chk_double = self.check(t("裏にも部屋を作る（本物と同じ）", "Cells on both sides (like the real thing)"), True)
        self.spin_fill = self.whole(t("中身の入った部屋の割合:", "Filled cells:"), 65, 0, 100, " %")
        self.spin_seed = self.whole(t("中身の並びの番号:", "Pattern number:"), 1, 1, 999)
        self.spin_nest = self.spin(t("巣の直径（スズメバチ）:", "Nest diameter (hornet):"), 160, 60, 400, 10)
        self.spin_layers = self.whole(t("巣の段の数（スズメバチ）:", "Comb layers (hornet):"), 5, 2, 9)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        self.spin_cell.setValue(8 if self.combo_kind.currentIndex() == HORNET else 10)
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "cell": self.spin_cell.value(), "wall": self.spin_wall.value(), "deep": self.spin_deep.value(), "nx": self.spin_nx.value(), "ny": self.spin_ny.value(), "double": self.chk_double.isChecked(), "fill": self.spin_fill.value(), "seed": self.spin_seed.value(), "nest": self.spin_nest.value(), "layers": self.spin_layers.value()}

    def status(self):
        v = self.values()
        wasp = v["kind"] == HORNET
        for box in (self.spin_deep, self.spin_nx, self.spin_ny, self.chk_double, self.spin_fill, self.spin_seed):
            box.setEnabled(not wasp)
        for box in (self.spin_nest, self.spin_layers):
            box.setEnabled(wasp)
        if wasp:
            if v["nest"] / (v["cell"] + v["wall"]) > 42:
                return [], [t("部屋が多すぎます。部屋を大きくするか、巣を小さくしてください。", "Too many cells. Use larger cells or a smaller nest.")], False
            if v["nest"] / v["layers"] < 14 or v["cell"] > v["nest"] / 6:
                return [], [t("この大きさには、段が多すぎるか、部屋が大きすぎます。", "Too many layers or cells too large for this nest.")], False
            return ["<b>" + t(f"直径 {v['nest']:g} mm、高さ {v['nest'] * 1.15:.0f} mm、{v['layers']} 段", f"{v['nest']:g} mm wide, {v['nest'] * 1.15:.0f} mm high, {v['layers']} layers") + "</b>", t("スズメバチの巣は、下を向いた部屋の段が、柱でつり下がっています。", "In a hornet nest, layers of downward cells hang from pillars.")], [], True
        spots, _p = cells(v)
        lines = ["<b>" + t(f"部屋の数 {len(spots)}{'（裏表で約 2 倍）' if v['double'] else ''}", f"{len(spots)} cells{' per side' if v['double'] else ''}") + "</b>", t("本物のミツバチの部屋は、約 5 mm です。表と裏の部屋は、半分ずれて並びます。", "Real honeybee cells are about 5 mm across. Front and back cells are offset by half.")]
        notes = [t("細い壁は、3Dプリンタのノズルの太さの2倍（0.8 mm）以上にしてください。", "Keep the walls at least twice the printer nozzle width (0.8 mm).")] if v["wall"] < 0.8 else []
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()

        def _tone(c):
            return tuple(int(255 * q) for q in c)
        if v["kind"] == HORNET:
            R, H = v["nest"] / 2, v["nest"] * 1.15
            th = max(2.0, 0.045 * v["nest"])
            place, _k = Kit.fit([(-R * 1.25, 0), (R * 1.25, H * 1.06)], width, height)

            def _egg(r, h, z0):
                ring = [(girth(r, h, h * (1 - math.cos(math.pi * i / 30)) / 2), z0 + h * (1 - math.cos(math.pi * i / 30)) / 2) for i in range(31)]
                return ring + [(-x, z) for x, z in ring[::-1]]
            Kit.polygon(painter, place, Kit.box(-R * 1.25, H - 0.02 * R, R * 1.25, H + 0.1 * R), (108, 78, 52))
            Kit.polygon(painter, place, _egg(R, H, 0), _tone(PAPER))
            Kit.polygon(painter, place, _egg(R - th, H - 2 * th, th), (92, 68, 44))
            gap = (H - 2 * th) * 0.80 / v["layers"]
            for k in range(v["layers"]):
                z = th + (H - 2 * th) * 0.13 + gap * k
                q = min(girth(R - th, H - 2 * th, z - th), girth(R - th, H - 2 * th, z + gap * 0.52 - th)) * 0.9
                Kit.polygon(painter, place, Kit.box(-q, z, q, z + gap * 0.52), _tone(COMB))
                n = max(2, int(2 * q / (v["cell"] + v["wall"])))
                for i in range(n):
                    x = -q + 2 * q * (i + 0.5) / n
                    Kit.polygon(painter, place, Kit.box(x - v["cell"] / 2, z, x + v["cell"] / 2, z + gap * 0.52 - 1.4), (126, 98, 66), None)
                if k < v["layers"] - 1:
                    for x in (-0.45, 0, 0.45):
                        Kit.polygon(painter, place, Kit.box(x * q - 1.5, z + gap * 0.52, x * q + 1.5, z + gap), (160, 124, 82))
            return
        spots, p = cells(v)
        ring = border(v, spots, p)
        xs, ys = [q[0] for q in ring], [q[1] for q in ring]
        m = 12 if v["kind"] == FRAME else 0
        place, _k = Kit.fit([(min(xs) - m - 16, min(ys) - m), (max(xs) + m + 16, max(ys) + m)], width, height, 8)
        if m:
            Kit.polygon(painter, place, Kit.box(min(xs) - 9, min(ys) - 9, max(xs) + 9, max(ys) + 11), _tone(WOOD))
            Kit.polygon(painter, place, Kit.box(min(xs) - 27, max(ys), max(xs) + 27, max(ys) + 12), _tone(WOOD))
        Kit.polygon(painter, place, ring, _tone(WAX))
        luck = random.Random(v["seed"])
        for x, y in spots:
            dice, up = luck.random(), (y - min(ys)) / max(max(ys) - min(ys), 1)
            color = (150, 104, 34)
            if dice <= v["fill"] / 100:
                color = (228, 138, 24) if up > 0.45 else (236, 196, 120) if dice * 100 % 2 < 1 else (250, 246, 234)
            Kit.polygon(painter, place, hexa(x, y, v["cell"] / math.sqrt(3)), color, (200, 150, 60))


class Tool_MakeHoneycomb:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "honeycomb.png"), "MenuText": "ハチの巣の断面作成",
                "ToolTip": "ハチの巣の中のつくりが見える模型を作ります。ハチミツや幼虫の入ったミツバチの巣板（木の枠付き・かけら）と、半分に切ったスズメバチの巣の3種類です"}

    def Activated(self):
        dlg = HoneycombDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("ハチの巣の断面作成", "Honeycomb and Nest Section"), "Honeycomb", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeHoneycomb", Tool_MakeHoneycomb())

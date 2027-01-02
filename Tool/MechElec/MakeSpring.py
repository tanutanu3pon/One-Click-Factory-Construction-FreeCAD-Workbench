# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeSpring.py
"""ばね。圧縮・引張り・ねじり・円すい・皿ばね・うず巻き・板ばね。巻くばねは、z 軸のまわりの右巻き"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

PUSH, PULL, TWIST, TAPER, DISC, SPIRAL, LEAF = range(7)
# 材質: (縦弾性係数 E, 横弾性係数 G, ふだん使える応力のめやす N/mm²)
METALS = ((206000.0, 78500.0, 700.0), (186000.0, 68500.0, 600.0), (2100.0, 780.0, 15.0))
COLORS = ((0.45, 0.48, 0.54), (0.80, 0.82, 0.86), (0.30, 0.60, 0.85))


def kind_names():
    return [t("圧縮ばね（押すばね）", "Compression spring"), t("引張りばね（両端にフック）", "Extension spring (with hooks)"), t("ねじりばね（腕が付く）", "Torsion spring (with arms)"), t("円すいばね（つぶすと薄くなる）", "Conical spring"),
            t("皿ばね（重ねて使う）", "Disc springs (stacked)"), t("うず巻きばね（ぜんまい）", "Spiral spring (clock spring)"), t("重ね板ばね（車の足まわり）", "Leaf spring (vehicle suspension)")]


def coil(points, r, want):
    """点の並びを通るなめらかな線に沿って、半径 r の丸い針金を作る"""
    curve = Part.BSplineCurve()
    curve.interpolate(points)
    path = curve.toShape()
    ring = Part.Wire([Part.makeCircle(r, points[0], points[1] - points[0])])
    try:
        made = Part.Wire([path]).makePipeShell([ring], True, True)
        if made.Volume < 0:
            made.reverse()
        if made.isValid() and abs(made.Volume / want - 1) < 0.05:
            return made
    except Exception:
        pass
    parts = []                                       # 予備: 短い円柱と玉をつなぐ
    for a, b in zip(points, points[1:]):
        parts.append(Part.makeCylinder(r, (b - a).Length, a, b - a))
    parts += [Part.makeSphere(r * 1.0005, q) for q in points[1:-1]]
    return Kit.join(parts[0], parts[1:])


def length(points):
    return sum((b - a).Length for a, b in zip(points, points[1:]))


def winding(p):
    """圧縮ばね・円すいばねの、針金の中心の点。両端の1巻きは、くっつけて座にする"""
    d, n, H = p["d"], p["turns"], p["high"]
    total = n + 2
    out, each = [], 16
    N = int(total * each)
    seat = 1.04 * d                                  # 両端の座巻きで、1巻きごとに上がる分。針金どうしは、わずかに離す
    rise = (H - d) - 2 * seat
    for i in range(N + 1):
        u = total * i / N
        z = u * seat if u <= 1 else seat + rise * (u - 1) / n if u <= 1 + n else seat + rise + (u - 1 - n) * seat
        f = u / total
        R = p["D"] / 2 if p["kind"] != TAPER else p["D"] / 2 + (p["D2"] - p["D"]) / 2 * f
        a = 2 * math.pi * u
        out.append(vec(R * math.cos(a), R * math.sin(a), d / 2 + z))
    return out


def hooked(p):
    """引張りばね: くっついて巻いた胴と、両端の丸いフック"""
    d, n, R = p["d"], p["turns"], p["D"] / 2
    N, pitch = int(n * 16), d * 1.02
    body = [vec(R * math.cos(2 * math.pi * n * i / N), R * math.sin(2 * math.pi * n * i / N), pitch * n * i / N) for i in range(N + 1)]
    top = body[-1].z

    def _hook(end, up):
        """胴の端から、中心線の上に立つ輪へ。輪は、軸と端の点を含む面の中"""
        a = math.atan2(end.y, end.x)
        ux, uy = math.cos(a), math.sin(a)
        mid = end.z + up * (R + 1.4 * d)
        points = []
        for i in range(13):                          # 輪の中心は軸の上。胴の横から上がって、ぐるりと 240 度
            f = math.radians(10 + 240 * i / 12)
            x, z = R * math.cos(f), R * math.sin(f)
            points.append(vec(ux * x, uy * x, mid + up * z))
        return points
    return _hook(body[0], -1)[::-1] + body + _hook(body[-1], 1), top


def armed(p):
    """ねじりばね: くっついて巻いた胴と、2本のまっすぐな腕（接線の向き）"""
    d, R, n = p["d"], p["D"] / 2, p["turns"] + p["angle"] / 360.0
    N, pitch = int(n * 20), d * 1.05
    body = [vec(R * math.cos(2 * math.pi * n * i / N), R * math.sin(2 * math.pi * n * i / N), d / 2 + pitch * n * i / N) for i in range(N + 1)]
    return body


def rolled(p):
    """うず巻きの、中心線の点 [(x, y), ...]"""
    a, b, n = p["core"] / 2, p["D"] / 2, p["turns"]
    N = int(n * 36)
    return [((a + (b - a) * i / N) * math.cos(2 * math.pi * n * i / N), (a + (b - a) * i / N) * math.sin(2 * math.pi * n * i / N)) for i in range(N + 1)]


def build(v, step=None):
    p = dict(v)
    k, d, color = p["kind"], p["d"], COLORS[p["metal"]]
    name = kind_names()[k].split("（")[0].split(" (")[0]
    if k in (PUSH, TAPER):
        points = winding(p)
        shape = coil(points, d / 2, math.pi * d * d / 4 * length(points))
        if p["ground"]:                              # 両端を、平らに研ぐ
            D = max(p["D"], p["D2"]) * 2
            shape = Kit.carve(shape, [Part.makeBox(D, D, D, vec(-D / 2, -D / 2, 0.35 * d - D)), Part.makeBox(D, D, D, vec(-D / 2, -D / 2, p["high"] - 0.35 * d))])
            shape.translate(vec(0, 0, -0.35 * d))
        rows = [("Spring", name, shape, color)]
    elif k == PULL:
        points, _top = hooked(p)
        shape = coil(points, d / 2, math.pi * d * d / 4 * length(points))
        shape.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)
        shape.translate(vec(0, 0, p["D"] / 2 + d / 2))
        rows = [("Spring", name, shape, color)]
    elif k == TWIST:
        points = armed(p)
        body = coil(points, d / 2, math.pi * d * d / 4 * length(points))
        a, b = points[0], points[-1]
        way1, way2 = vec(a.y, -a.x, 0), vec(-b.y, b.x, 0)
        arms = [Part.makeCylinder(d / 2, p["arm"], q, w) for q, w in ((a, way1), (b, way2))]
        rows = [("Spring", name, Kit.join(body, arms + [Part.makeSphere(d / 2 * 1.0005, a), Part.makeSphere(d / 2 * 1.0005, b)]), color)]
    elif k == DISC:
        a, b, T, h = p["inner"] / 2, p["D"] / 2, p["sheet"], p["bow"]
        one = Lathe.turned([("line", q) for q in ((b, 0), (b, T), (a, h + T), (a, h))])
        rows, z = [], 0.0
        for i in range(p["turns_"]):
            s = one.copy()
            if i % 2:                                # 1枚おきに裏返すと、たわみが増える
                s.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
                s.translate(vec(0, 0, z + h + T))
            else:
                s.translate(vec(0, 0, z))
            rows.append(("Spring", f"{name} {i + 1}", s, color))
            z += h + T
    elif k == SPIRAL:
        points = rolled(p)
        ring = Kit.ribbon(points, p["sheet"])
        strip = Kit.plate(ring, p["width"])
        c = p["core"] / 2
        hub = Part.makeCylinder(c + 0.1 * p["sheet"], p["width"])
        end = points[-1]
        eye = Part.makeCylinder(2.2 * p["sheet"] + 1, p["width"], vec(end[0], end[1], 0))
        whole = Kit.join(strip, [hub, eye])
        rows = [("Spring", name, Kit.carve(whole, [Part.makeBox(1.1 * c, 1.1 * c, p["width"] + 2, vec(-0.55 * c, -0.55 * c, -1)), Part.makeCylinder(1.2 * p["sheet"] + 0.4, p["width"] + 2, vec(end[0], end[1], -1))]), color)]
    else:
        rows = leaves(p, color)
    return rows


def leaves(p, color):
    """重ね板ばね。弧に曲げた板を、短い順に下へ重ね、まん中を U の金具で締める"""
    L, h, T, W, n = p["span"], p["bow"], p["sheet"], p["width"], p["turns_"]
    R = (L * L / 4 + h * h) / (2 * h)                # 端が上がる弧の半径。弧の中心は上
    half = math.asin(L / 2 / R)
    rows, eye = [], 1.6 * T + 3
    for i in range(n):
        q = half * (1 - i / (n + 0.6))
        r0, r1 = R + i * T, R + (i + 1) * T - 0.02
        at = lambda r, a: (r * math.sin(a), R - r * math.cos(a))
        face = Kit.make_face([("line", at(r0, -q)), ("arc", at(r0, 0), at(r0, q)), ("line", at(r1, q)), ("arc", at(r1, 0), at(r1, -q))])
        leaf = face.extrude(vec(0, 0, W))
        if i == 0:
            spots = [at(R + T / 2 - eye, s * half) for s in (-1, 1)]
            leaf = Kit.carve(Kit.join(leaf, [Part.makeCylinder(eye, W, vec(x, y, 0)) for x, y in spots]), [Part.makeCylinder(eye - T, W + 2, vec(x, y, -1)) for x, y in spots])
        rows.append(("Spring_Leaf", t(f"板 {i + 1}", f"Leaf {i + 1}"), leaf, color))
    c = 3 * T + 4
    low = -n * T
    clip = Kit.carve(Part.makeBox(2 * c, n * T + 2 * T + 2, W + 2 * T, vec(-c, low - T - 1, -T)), [Part.makeBox(4 * c, n * T + 2, W + 0.4, vec(-2 * c, low - 1, -0.2))])
    if h > 0:
        rows.append(("Spring_Clip", t("まん中の締め金", "Center clamp"), clip, (0.25, 0.27, 0.30)))
    for row in rows:                                 # 立てる: 板の幅を y、上を z にする
        row[2].rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
        row[2].translate(vec(0, W, n * T + T + 1))
    return rows


def force(p):
    """ばねの計算: (ばね定数, 単位, いちばん大きく使うときのたわみ, そのときの力, 応力, 応力のめやす)"""
    E, G, limit = METALS[p["metal"]]
    k, d = p["kind"], p["d"]
    if k in (PUSH, PULL, TAPER):
        D = p["D"] if k != TAPER else (p["D"] + p["D2"]) / 2
        big = max(p["D"], p["D2"]) if k == TAPER else D
        n = p["turns"]
        rate = G * d ** 4 / (8 * n * (D ** 3 if k != TAPER else (p["D"] + p["D2"]) * (p["D"] ** 2 + p["D2"] ** 2) / 4))
        move = max(p["high"] - (n + 2 + (0.3 if p["ground"] else 1)) * d, 0) if k != PULL else 0.5 * n * d * (D / d) / 2
        c = big / d
        wahl = (4 * c - 1) / (4 * c - 4) + 0.615 / c if c > 1.2 else 9
        load = rate * move
        return rate, "N/mm", move, load, wahl * 8 * load * big / (math.pi * d ** 3), limit
    if k == TWIST:
        n = p["turns"] + p["angle"] / 360 + 2 * p["arm"] / (3 * math.pi * p["D"])
        rate = E * d ** 4 / (64 * p["D"] * n) * math.pi / 180                        # 1度あたり N・mm
        turn = limit * 0.9 * math.pi * d ** 3 / 32 / rate
        return rate, "N·mm/°", turn, rate * turn, limit * 0.9, limit
    if k == DISC:
        a, b, T, h = p["inner"], p["D"], p["sheet"], p["bow"]
        q = b / a
        alpha = ((q - 1) / q) ** 2 / ((q + 1) / (q - 1) - 2 / math.log(q)) / math.pi
        one = lambda s: 4 * E / (1 - 0.3 ** 2) * T ** 4 / (alpha * b * b) * s / T * ((h / T - s / T) * (h / T - s / (2 * T)) + 1)
        return one(0.75 * h) / (0.75 * h) / p["turns_"], "N/mm", 0.75 * h * p["turns_"], one(0.75 * h), 0, limit
    if k == SPIRAL:
        long_ = math.pi * p["turns"] * (p["D"] + p["core"]) / 2
        rate = E * p["width"] * p["sheet"] ** 3 / 12 / long_ * math.pi / 180
        top = limit * 1.3 * p["width"] * p["sheet"] ** 2 / 6
        return rate, "N·mm/°", top / rate, top, limit * 1.3, limit * 1.3
    L, T, W, n = p["span"], p["sheet"], p["width"], p["turns_"]
    rate = 8 * E * n * W * T ** 3 / (3 * L ** 3)
    move = min(p["bow"], limit * L * L / (4 * E * T) * 0.9)
    return rate, "N/mm", move, rate * move, 1.5 * rate * move * L / (n * W * T * T), limit


def num(x):
    """3けたくらいの、読みやすい数字"""
    return f"{x:,.0f}" if x >= 100 else f"{x:.3g}"


class SpringDialog(Kit.KitDialog):
    PICTURE = (400, 340)

    def __init__(self, parent=None):
        super(SpringDialog, self).__init__(t("ばね作成", "Springs"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), kind_names())
        self.spin_d = self.spin(t("針金の太さ（線径）:", "Wire diameter:"), 2, 0.3, 30, 0.1, decimals=2)
        self.spin_D = self.spin(t("巻きの直径（針金の中心で）・外径:", "Coil diameter (wire center) or outside:"), 16, 2, 500, 1)
        self.spin_D2 = self.spin(t("円すいの、上の直径:", "Conical: top diameter:"), 8, 2, 500, 1)
        self.spin_turns = self.spin(t("巻き数（働く所）:", "Active coils:"), 6, 1, 40, 0.5, "", 1)
        self.spin_high = self.spin(t("自由な高さ（押していないとき）:", "Free height (unloaded):"), 45, 3, 1000, 1)
        self.chk_ground = self.check(t("両端を平らに研ぐ", "Grind both ends flat"), True)
        self.spin_arm = self.spin(t("ねじりばねの腕の長さ:", "Torsion: arm length:"), 25, 2, 500, 1)
        self.spin_angle = self.spin(t("ねじりばねの腕の角度:", "Torsion: arm angle:"), 90, 0, 350, 5, "°", 0)
        self.spin_inner = self.spin(t("皿ばねの内径・うず巻きの軸の直径:", "Disc inside or spiral core diameter:"), 8.2, 1, 300, 0.5)
        self.spin_sheet = self.spin(t("板の厚さ:", "Sheet thickness:"), 1, 0.1, 40, 0.1, decimals=2)
        self.spin_width = self.spin(t("板の幅:", "Strip width:"), 10, 1, 300, 1)
        self.spin_bow = self.spin(t("皿の深さ・板ばねのそり:", "Disc cone height or leaf camber:"), 0.6, 0.05, 500, 0.1, decimals=2)
        self.spin_span = self.spin(t("板ばねの長さ:", "Leaf spring length:"), 200, 30, 3000, 10)
        self.spin_count = self.whole(t("重ねる枚数:", "Number of sheets:"), 4, 1, 30)
        self.combo_metal = self.combo(t("材質:", "Material:"), [t("ばね鋼・ピアノ線", "Spring steel or music wire"), t("ばね用ステンレス", "Spring stainless steel"), t("樹脂（3Dプリント）", "Plastic (3D print)")])
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        k = self.combo_kind.currentIndex()
        rows = {PUSH: dict(d=2, D=16, turns=6, high=45), PULL: dict(d=1.6, D=12, turns=18), TWIST: dict(d=2, D=16, turns=4, arm=25, angle=90), TAPER: dict(d=1.6, D=24, D2=10, turns=5, high=35), DISC: dict(D=16, inner=8.2, sheet=0.9, bow=0.35, count=4),
                SPIRAL: dict(D=50, inner=10, sheet=1.2, width=10, turns=5), LEAF: dict(span=200, sheet=3, width=25, bow=25, count=4)}[k]
        was, self._ready = self._ready, False
        for name, x in rows.items():
            getattr(self, "spin_" + name).setValue(x)
        self._ready = was
        self.refresh()

    def values(self):
        k = self.combo_kind.currentIndex()
        return {"kind": k, "d": self.spin_d.value(), "D": self.spin_D.value(), "D2": self.spin_D2.value(), "turns": self.spin_turns.value(), "high": self.spin_high.value(), "ground": self.chk_ground.isChecked() and k in (PUSH, TAPER), "arm": self.spin_arm.value(), "angle": self.spin_angle.value(),
                "inner": self.spin_inner.value(), "core": self.spin_inner.value(), "sheet": self.spin_sheet.value(), "width": self.spin_width.value(), "bow": self.spin_bow.value(), "span": self.spin_span.value(), "turns_": self.spin_count.value(), "metal": self.combo_metal.currentIndex()}

    def trouble(self, v):
        """作れない寸法の理由。なければ None"""
        k, d = v["kind"], v["d"]
        if k in (PUSH, PULL, TWIST, TAPER):
            if min(v["D"], v["D2"] if k == TAPER else v["D"]) < 3 * d or v["D"] > 25 * d:
                return t("巻きの直径は、針金の太さの 3～25 倍にしてください。", "Use a coil diameter of 3 to 25 times the wire.")
            if k in (PUSH, TAPER) and v["high"] < (1.25 * v["turns"] + 3) * d:
                return t("高さが足りず、針金どうしがくっつきます。高くするか、巻き数を減らしてください。", "Too low, so the coils touch. Make it taller or use fewer coils.")
            if k == TAPER and abs(v["D"] - v["D2"]) / 2 / (v["turns"] + 2) > 3 * d:
                return t("上と下の直径が、ちがいすぎます。巻き数を増やしてください。", "The end diameters differ too much. Add coils.")
        elif k == DISC:
            if v["D"] < 1.5 * v["inner"] or v["bow"] > 1.5 * v["sheet"] or v["sheet"] > (v["D"] - v["inner"]) / 4:
                return t("皿ばねは、外径を内径の1.5倍以上、皿の深さを板の厚さの1.5倍以下にしてください。", "For disc springs, the outside must be at least 1.5 times the inside, and the cone height at most 1.5 times the thickness.")
        elif k == SPIRAL:
            if (v["D"] - v["core"]) / 2 < 1.6 * v["sheet"] * v["turns"] or v["core"] < 4 * v["sheet"]:
                return t("すき間が足りません。外径を大きくするか、板を薄く、巻き数を少なくしてください。", "Not enough room. Use a larger outside, thinner sheet or fewer coils.")
        elif v["bow"] > 0.35 * v["span"] or v["bow"] < 0.01 * v["span"] or v["sheet"] > 0.05 * v["span"] or v["sheet"] * v["turns_"] > 0.3 * v["span"]:
            return t("板ばねのそりや厚さが、長さに合いません。", "The camber or thickness does not suit the length.")
        return None

    def status(self):
        v = self.values()
        k = v["kind"]
        coils = k in (PUSH, PULL, TWIST, TAPER)
        for box, on in ((self.spin_d, coils), (self.spin_D, k != LEAF), (self.spin_D2, k == TAPER), (self.spin_turns, coils or k == SPIRAL), (self.spin_high, k in (PUSH, TAPER)), (self.chk_ground, k in (PUSH, TAPER)), (self.spin_arm, k == TWIST), (self.spin_angle, k == TWIST),
                        (self.spin_inner, k in (DISC, SPIRAL)), (self.spin_sheet, not coils), (self.spin_width, k in (SPIRAL, LEAF)), (self.spin_bow, k in (DISC, LEAF)), (self.spin_span, k == LEAF), (self.spin_count, k in (DISC, LEAF))):
            box.setEnabled(on)
        bad = self.trouble(v)
        if bad:
            return [], [bad], False
        rate, unit, move, load, stress, limit = force(v)
        lines = ["<b>" + t(f"ばねの強さ（ばね定数） 約 {num(rate)} {unit}", f"Spring rate about {num(rate)} {unit}") + "</b>"]
        angle = "°" in unit
        lines.append(t(f"{'回せる角度' if angle else 'たわみ'} 約 {num(move)}{'度' if angle else ' mm'} で、力 約 {num(load)} {'N·mm' if angle else 'N'}" + ("" if angle else f"（約 {num(load / 9.80665)} kg）"), f"About {num(load)} {'N·mm' if angle else 'N'}" + ("" if angle else f" ({num(load / 9.80665)} kg)") + f" at {num(move)}{' degrees' if angle else ' mm'} of deflection"))
        notes = []
        if coils and k != TWIST:
            points = hooked(v)[0] if k == PULL else winding(v)
            lines.append(t(f"針金の長さ 約 {length(points):,.0f} mm", f"Wire length about {length(points):,.0f} mm"))
            if stress > limit:
                notes.append(t(f"そこまで使うと、ばねがへたります。たわみは {num(move * limit / stress)} mm までがめやすです。", f"The spring would set at that deflection. Keep it under about {num(move * limit / stress)} mm."))
        if v["metal"] == 2:
            notes.append(t("樹脂のばねは、押したままだと、だんだん弱くなります。軽い力の所に使ってください。", "Plastic springs relax under constant load. Use them only for light forces."))
        notes.append(t("力は、ばねの計算式のめやすです。安全にかかわる所や、くり返し動く所には、メーカーのばねを使ってください。", "Forces come from standard spring formulas as a guide. Use a maker's spring for safety or repeated motion."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        if self.trouble(v):
            return
        k, tone = v["kind"], tuple(int(255 * c) for c in COLORS[v["metal"]])
        back = tuple(int(c * 0.62) for c in tone)
        if k in (PUSH, PULL, TAPER, TWIST):
            points = winding(v) if k in (PUSH, TAPER) else hooked(v)[0] if k == PULL else armed(v)
            if k == TWIST:                           # 上から見た図
                flat = [(q.x, q.y) for q in points]
                a, b, L = points[0], points[-1], v["arm"]
                R = v["D"] / 2
                flat = [(a.x + a.y / R * L, a.y - a.x / R * L)] + flat + [(b.x - b.y / R * L, b.y + b.x / R * L)]
                place, _k = Kit.fit(flat + [(-R, -R), (R, R)], width, height, 30)
                for r, c in ((R + v["d"] / 2, tone), (R - v["d"] / 2, (255, 255, 255))):
                    Kit.polygon(painter, place, Kit.circle(0, 0, r, 60), c)
                for ends in (flat[:2], flat[-2:]):
                    Kit.polygon(painter, place, Kit.ribbon(ends, v["d"]), tone)
                return
            flat = [((q.x, q.z), q.y) for q in points] if k != PULL else [((q.z, q.x if abs(q.y) < 1e-9 else q.x), q.y) for q in points]
            place, kk = Kit.fit([q for q, _y in flat], width, height, 30)
            wide = max(2, int(v["d"] * kk))
            for front in (False, True):              # 奥の線を先に、手前の線をあとに描く
                for (a, ya), (b, yb) in zip(flat, flat[1:]):
                    if ((ya + yb) / 2 <= 1e-9) == front:
                        Kit.polyline(painter, place, [a, b], tone if front else back, wide)
        elif k == DISC:
            a, b, T, h = v["inner"] / 2, v["D"] / 2, v["sheet"], v["bow"]
            n = v["turns_"]
            place, _k = Kit.fit([(-b, 0), (b, max(n * (h + T), 0.4 * b))], width, height)
            for i in range(n):
                z = i * (h + T)
                for s in (-1, 1):
                    q = [(b, 0), (b, T), (a, h + T), (a, h)] if i % 2 == 0 else [(b, h + T), (b, h), (a, 0), (a, T)]
                    Kit.polygon(painter, place, [(s * x, z + y) for x, y in q], tone)
        elif k == SPIRAL:
            points = rolled(v)
            place, _k = Kit.fit([(-v["D"] / 2, -v["D"] / 2), (v["D"] / 2, v["D"] / 2)], width, height)
            Kit.polygon(painter, place, Kit.ribbon(points, v["sheet"]), tone)
            c = v["core"] / 2
            Kit.polygon(painter, place, Kit.circle(0, 0, c), tone)
            Kit.polygon(painter, place, Kit.box(-0.55 * c, -0.55 * c, 0.55 * c, 0.55 * c), (255, 255, 255))
        else:
            L, h, T, n = v["span"], v["bow"], v["sheet"], v["turns_"]
            R = (L * L / 4 + h * h) / (2 * h)
            half = math.asin(L / 2 / R)
            place, _k = Kit.fit([(-L / 2 - 6 * T, -n * T - 2 * T), (L / 2 + 6 * T, h + 5 * T)], width, height)
            for i in range(n):
                q = half * (1 - i / (n + 0.6))
                arc = [(r * math.sin(a), R - r * math.cos(a)) for r, cs in ((R + i * T, range(-15, 16)), (R + (i + 1) * T, range(15, -16, -1))) for a in (q * c / 15 for c in cs)]
                Kit.polygon(painter, place, arc, tone)
            eye = 1.6 * T + 3
            for s in (-1, 1):
                x, y = (R + T / 2 - eye) * math.sin(s * half), R - (R + T / 2 - eye) * math.cos(half)
                Kit.polygon(painter, place, Kit.circle(x, y, eye), tone)
                Kit.polygon(painter, place, Kit.circle(x, y, eye - T), (255, 255, 255))
            Kit.polygon(painter, place, Kit.box(-3 * T - 4, -n * T - T, 3 * T + 4, T), (70, 74, 82))


class Tool_MakeSpring:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "spring.png"), "MenuText": "ばね作成",
                "ToolTip": "ばねを作ります。圧縮ばね・引張りばね・ねじりばね・円すいばね・皿ばね・うず巻きばね（ぜんまい）・重ね板ばねの7種類で、ばねの強さ（ばね定数）と力のめやすも出ます"}

    def Activated(self):
        dlg = SpringDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("ばね作成", "Springs"), "Spring", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeSpring", Tool_MakeSpring())

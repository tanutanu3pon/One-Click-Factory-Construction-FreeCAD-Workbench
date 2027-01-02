# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeSlide.py
"""すべり台。まっすぐ・幅広・波形・らせん。すべる向きが x、台の前の端が x = 0、幅の向きが y"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PlayKit as Play
import Core.RoadKit as Road
import Core.Twist as Twist
from Core.MakeKit import t, vec

PLAIN, WIDE, WAVE, SPIRAL = range(4)
DECK, POST, END, SIDE, FLOOR = 800.0, 89.1, 200.0, 170.0, 25.0         # 台の奥行き、柱、出口の高さ、両側の壁の高さ、床の厚み
SWING = 750.0                                        # らせんの、まん中の線の半径（これより小さくしない）


def path(v):
    """すべる面の道 [(x, z), ...]"""
    H, a = v["high"], math.radians(v["angle"])
    R1, R2 = 500.0, 900.0                            # 始まりと終わりの丸み
    pts = [(-30.0, H), (80.0, H)]
    pts += [(80 + R1 * math.sin(a * i / 6), H - R1 * (1 - math.cos(a * i / 6))) for i in range(1, 7)]
    x1, z1 = pts[-1]
    z2 = END + R2 * (1 - math.cos(a))
    x2 = x1 + (z1 - z2) / math.tan(a)
    n = 24 if v["kind"] == WAVE else 2
    for i in range(1, n):
        u = i / n
        up = 0.0
        if v["kind"] == WAVE:                        # 2つのこぶ。始まりと終わりでは、傾きを変えない
            up = 0.035 * (z1 - z2) / math.sin(a) * (1 - math.cos(4 * math.pi * u))
        pts.append((x1 + (x2 - x1) * u + up * math.sin(a), z1 + (z2 - z1) * u + up * math.cos(a)))
    pts += [(x2 + R2 * (math.sin(a) - math.sin(a * (1 - i / 8))), END + R2 * (1 - math.cos(a * (1 - i / 8)))) for i in range(9)]
    return pts + [(pts[-1][0] + 500, END)]


def swing(v):
    """らせんの半径。回りすぎると、柱や階段に当たり、出口も階段の前に来るので、225° までにおさまる大きさにする"""
    return max(SWING, (v["high"] - END) / ((math.radians(225) - 0.55) * math.tan(math.radians(v["angle"]))))


def spiral(v):
    """らせんの (中心の角度, 高さ) の列。中心は (80, -半径)。時計回りに下りる"""
    drop = v["high"] - END
    turn = drop / (swing(v) * math.tan(math.radians(v["angle"]))) + 0.55                    # 始まりと終わりの、ゆるい所の分
    n = max(8, int(math.ceil(math.degrees(turn) / 12)))
    out = []
    for i in range(n + 1):
        u = i / n
        e = 0.28 / turn                              # 両端の、傾きをならす幅
        s = (u * u / (2 * e) if u < e else u - e / 2 if u < 1 - e else 1 - e - (1 - u) ** 2 / (2 * e)) / (1 - e)
        out.append((turn * u, v["high"] - drop * s))
    return out


def chute(v):
    """すべる面と、両側の壁"""
    w = v["wide"]
    if v["kind"] != SPIRAL:
        p = path(v)
        return Kit.join(Play.wall(Play.ribbon(p, -FLOOR, 0), -w / 2 - 35, w / 2 + 35), [Play.wall(Play.ribbon(p, -FLOOR, SIDE), s * (w / 2 + 17.5) - 17.5, s * (w / 2 + 17.5) + 17.5) for s in (-1, 1)])
    parts = []                                       # 床と、左右の壁を、別々に作る（どれも四角い断面）
    for q0, q1, low, high in ((-w / 2, w / 2, -FLOOR, 0.0), (-w / 2 - 35, -w / 2, -FLOOR, SIDE), (w / 2, w / 2 + 35, -FLOOR, SIDE)):
        box = [(q0, low), (q1, low), (q1, high), (q0, high)]
        rings = [[vec(80 + (swing(v) + q) * math.sin(a), -swing(v) + (swing(v) + q) * math.cos(a), z + h) for q, h in box] for a, z in spiral(v)]
        sizes = [Twist.between(a, b) for a, b in zip(rings, rings[1:])]
        try:
            parts.append(Twist.twisted(rings, sum(sizes)))
        except ValueError:                           # つなげないときは、短い区切りを並べる
            parts += [Twist._loft([a, b], True) for a, b in zip(rings, rings[1:])]
        parts.append(Part.makeBox(110, q1 - q0, high - low, vec(-30, q0, v["high"] + low)))            # 台から、らせんの始まりまで
    return Play.many(parts)


def rail_high(v):
    """台のまわりの柵の高さ"""
    return 1100.0 if v["high"] > 2000 else 800.0


def build(v, step=None):
    H, color, w = v["high"], Play.PAINTS[v["paint"]], max(DECK, v["wide"] + 260)
    guard, top = rail_high(v), H + (1900.0 if v["roof"] else rail_high(v))
    xs, ys = (-DECK + POST / 2, -POST / 2), (-w / 2 + POST / 2, w / 2 - POST / 2)
    posts = [(x, y, POST) for x in xs for y in ys]
    parts = [Play.pipe((x, y, Play.DEEP), (x, y, top), POST) for x, y, _d in posts]
    bars = []
    for y in ys:                                     # 左右の柵。たての棒のすき間は 10 cm より小さく
        bars += [Play.pipe((xs[0], y, H + z), (xs[1], y, H + z), 34) for z in (60, guard - 40)]
        n = int(math.ceil((xs[1] - xs[0] - POST) / 110))
        bars += [Play.pipe((xs[0] + (xs[1] - xs[0]) * i / n, y, H + 60), (xs[0] + (xs[1] - xs[0]) * i / n, y, H + guard - 40), 17.3) for i in range(1, n)]
    bars.append(Play.pipe((xs[1], ys[0], H + 760), (xs[1], ys[1], H + 760), 34))                       # すわってすべるための横棒
    lean = 0.30                                      # はしごの傾き（高さに対する、奥への出）
    half = min(w / 2 - POST, 250)

    def _foot(z):
        return -DECK - 25 - lean * (H - z)
    low = -120.0
    rails = [Play.pipe((_foot(low), s * half, low), (_foot(H), s * half, H), 48.6) for s in (-1, 1)]
    hands = [Play.pipe((_foot(200) - 130, s * (half + 50), 850), (xs[0], s * (half + 50), H + 700), 34) for s in (-1, 1)] + [Play.pipe((_foot(200) - 130, s * (half + 50), low), (_foot(200) - 130, s * (half + 50), 850), 34) for s in (-1, 1)]
    n = max(2, int(round(H / 230)))
    steps = [Part.makeBox(150, 2 * half, 30, vec(_foot(H * i / n) - 75, -half, H * i / n - 30)) for i in range(1, n)]
    rows = [("Play_Frame", t("柱", "Posts"), Play.many(parts), color), ("Slide_Deck", t("台", "Platform"), Kit.carve(Part.makeBox(DECK, w, 40, vec(-DECK, -w / 2, H - 40 - FLOOR)), [Part.makeCylinder(POST / 2, 300, vec(x, y, H - 200)) for x, y, _d in posts]), Play.WOOD),
            ("Slide_Chute", t("すべる面", "Slide"), chute(v), (0.80, 0.82, 0.85) if v["steel"] else Play.PAINTS[1 if v["paint"] != 1 else 2]), ("Slide_Rail", t("柵と横棒", "Guard rails"), Play.many(bars), color),
            ("Slide_Ladder", t("階段", "Steps"), Play.many(rails + steps), Road.STEEL), ("Slide_Hand", t("手すり", "Handrails"), Play.many(hands), color)]
    held = []
    if v["kind"] == SPIRAL:                          # まん中の柱と、面を支える腕
        rows.append(("Slide_Pole", t("中心の柱", "Center pole"), Play.pipe((80, -swing(v), Play.DEEP), (80, -swing(v), H + 300), 114.3), color))
        posts.append((80, -swing(v), 114.3))
        inside = swing(v) - v["wide"] / 2 - 20
        held = [Play.pipe((80, -swing(v), z - FLOOR - 25), (80 + inside * math.sin(a), -swing(v) + inside * math.cos(a), z - FLOOR - 25), 42.7) for a, z in spiral(v)[2:-1:4]]
    else:                                            # すべる面の途中の支え
        p = path(v)
        spot = next((q for q in p if q[1] < 0.55 * H), p[-3]) if H > 1200 else p[-2]
        for x, z in {spot, p[-2]}:
            for s in (-1, 1):
                held.append(Play.pipe((x, s * v["wide"] * 0.4, Play.DEEP), (x, s * v["wide"] * 0.4, z - FLOOR - 4), 48.6))
                posts.append((x, s * v["wide"] * 0.4, 48.6))
    if held:
        rows.append(("Slide_Support", t("支え", "Supports"), Play.many(held), Road.STEEL))
    if v["roof"]:                                    # 4つの面が集まる屋根
        a, b, up = DECK / 2 + 120, w / 2 + 120, 450.0
        low_, peak = [vec(-DECK / 2 + sx * a, sy * b, top) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))], vec(-DECK / 2, 0, top + up)
        faces = [Part.Face(Part.makePolygon([p, q, peak, p])) for p, q in zip(low_, low_[1:] + low_[:1])] + [Part.Face(Part.makePolygon(low_ + low_[:1]))]
        roof = Part.Solid(Part.Shell(faces))
        if roof.Volume < 0:
            roof.reverse()
        rows.append(("Slide_Roof", t("屋根", "Roof"), roof, Play.PAINTS[0 if v["paint"] != 0 else 3]))
    return Play.ground(rows, v, posts, *SlideDialog.room(None, v), wide=300.0)


class SlideDialog(Play.PlayDialog):
    def __init__(self, parent=None):
        super(SlideDialog, self).__init__(t("すべり台を作る", "Playground Slide"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("まっすぐ", "Straight"), t("幅広（ならんですべれる）", "Wide (side by side)"), t("波形", "Wavy"), t("らせん", "Spiral")])
        self.spin_high = self.spin(t("台の高さ:", "Platform height:"), 1600, 800, 3000, 100, decimals=0)
        self.spin_wide = self.spin(t("すべる面の幅:", "Slide width:"), 400, 350, 2000, 50, decimals=0)
        self.spin_angle = self.spin(t("すべる面の傾き:", "Slide angle:"), 32, 20, 45, 1, "°", 0)
        self.chk_steel = self.check(t("すべる面はステンレス（はずすと樹脂）", "Stainless slide (off: plastic)"), True)
        self.chk_roof = self.check(t("屋根を付ける", "Add a roof"))
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.tail(0)

    def pick(self, *_args):
        k = self.combo_kind.currentIndex()
        self.spin_wide.setValue((400, 1000, 400, 450)[k])
        self.spin_high.setValue((1600, 1600, 1800, 2200)[k])
        self.refresh()

    def values(self):
        return dict(self.common(), kind=self.combo_kind.currentIndex(), high=self.spin_high.value(), wide=self.spin_wide.value(), angle=self.spin_angle.value(), steel=self.chk_steel.isChecked(), roof=self.chk_roof.isChecked())

    def refused(self, v):
        a = math.radians(v["angle"])
        if v["kind"] != SPIRAL and v["high"] - END < 1400 * (1 - math.cos(a)) + 60:
            return t("台が低すぎて、この傾きの面が入りません。台を高くするか、傾きをゆるくしてください。", "The platform is too low for this angle. Raise it or reduce the angle.")
        if v["kind"] == SPIRAL and v["wide"] > 700:
            return t("らせんの幅は 70 cm までにしてください。", "Keep a spiral slide 70 cm wide or less.")
        if v["kind"] == SPIRAL and v["high"] < 1400:
            return t("らせんは、台の高さを 1.4 m 以上にしてください。", "A spiral slide needs a platform at least 1.4 m high.")
        return ""

    def room(self, v):
        w = max(DECK, v["wide"] + 260) / 2
        back = -DECK - 200 - 0.3 * v["high"]
        if v["kind"] == SPIRAL:
            r = swing(v) + v["wide"] / 2 + 35
            return (min(back, 80 - r), 80 + r, -swing(v) - r, max(w, v["wide"] / 2 + 35)), v["high"]
        return (back, path(v)[-1][0], -w, w), v["high"]

    def notes(self, v):
        if v["kind"] == SPIRAL:
            q = spiral(v)
            long_ = sum(math.hypot(swing(v) * (b[0] - a[0]), b[1] - a[1]) for a, b in zip(q, q[1:]))
        else:
            p = path(v)
            long_ = sum(math.dist(a, b) for a, b in zip(p, p[1:]))
        lines = ["<b>" + t(f"すべる長さ {long_ / 1000:.1f} m、台の高さ {v['high'] / 1000:.1f} m", f"Slide length {long_ / 1000:.1f} m, platform {v['high'] / 1000:.1f} m high") + "</b>", t(f"台のまわりの柵は {rail_high(v) / 10:.0f} cm。すき間は 10 cm より小さくしてあります。", f"Guard rails {rail_high(v) / 10:.0f} cm high, with gaps under 10 cm.")]
        if v["kind"] == SPIRAL:
            lines.append(t(f"{spiral(v)[-1][0] / 2 / math.pi:.1f} 回まわって下ります。", f"Makes {spiral(v)[-1][0] / 2 / math.pi:.1f} turns on the way down."))
        notes = []
        if v["angle"] > 38:
            notes.append(t("傾きが急で、速くなりすぎます。30～35°が目安です。", "This is steep and too fast. 30 to 35 degrees is typical."))
        if v["angle"] < 26:
            notes.append(t("傾きがゆるいので、途中で止まることがあります。", "This is gentle. Children may stop halfway."))
        if v["steel"]:
            notes.append("<b>" + t("金属の面は、夏の日なたで、やけどするほど熱くなります。北向きか、日かげに置いてください。", "Metal slides can get hot enough to burn in the summer sun. Face it north or put it in the shade.") + "</b>")
        return lines, notes

    def sketch(self, v):
        H, color = v["high"], Play.PAINTS[v["paint"]]
        guard, top = rail_high(v), H + (1900.0 if v["roof"] else rail_high(v))
        rows = [Play.stroke((-DECK - 25 - 0.3 * H, 0), (-DECK - 25, H), 50, Road.STEEL)]
        n = max(2, int(round(H / 230)))
        rows += [(Kit.box(-DECK - 25 - 0.3 * (H - H * i / n) - 75, H * i / n - 30, -DECK - 25 - 0.3 * (H - H * i / n) + 75, H * i / n), Road.STEEL) for i in range(1, n)]
        rows += [Play.stroke((-DECK + 45, H + z), (-45, H + z), 34, color) for z in (60, guard - 40)] + [Play.stroke((-DECK + 45 + 101 * i, H + 60), (-DECK + 45 + 101 * i, H + guard - 40), 17, color) for i in range(1, 7)]
        rows += [Play.stroke((x, 0), (x, top), POST, color) for x in (-DECK + 45, -45)]
        rows.append((Kit.box(-DECK, H - 65, 0, H - 25), Play.WOOD))
        skin = (0.80, 0.82, 0.85) if v["steel"] else Play.PAINTS[1 if v["paint"] != 1 else 2]
        if v["kind"] == SPIRAL:
            rows.append(Play.stroke((80, 0), (80, H + 300), 114, color))
            q = spiral(v)
            r = swing(v) + v["wide"] / 2
            quads = []
            for (a, za), (b, zb) in zip(q, q[1:]):
                quads.append((math.cos((a + b) / 2), [(80 + r * math.sin(a), za), (80 + r * math.sin(b), zb), (80 + r * math.sin(b), zb + SIDE), (80 + r * math.sin(a), za + SIDE)]))
            for c, ring in sorted(quads, key=lambda q: -q[0]):
                rows.append((ring, tuple(x * (0.75 if c > 0 else 1.0) for x in skin)))
        else:
            p = path(v)
            rows += [Play.stroke((x, 0), (x, z), 48, Road.STEEL) for x, z in (next((q for q in p if q[1] < 0.55 * H), p[-3]), p[-2])]
            rows.append((Play.ribbon(p, -FLOOR, SIDE), skin))
        if v["roof"]:
            rows.append(([(-DECK - 120, top), (120, top), (-DECK / 2, top + 450)], Play.PAINTS[0 if v["paint"] != 0 else 3]))
        return rows


class Tool_MakeSlide:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "slide.png"), "MenuText": "すべり台を作る",
                "ToolTip": "公園のすべり台を作ります。まっすぐ・幅広・波形・らせんの4種類。台の高さ、幅、傾きを決められ、階段、手すり、柵、屋根まで作ります"}

    def Activated(self):
        Road.make(t("すべり台を作る", "Playground Slide"), "Slide", build, SlideDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeSlide", Tool_MakeSlide())

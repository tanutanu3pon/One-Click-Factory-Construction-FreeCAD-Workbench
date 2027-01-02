# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Pet/MakeSmallPetToy.py
"""小動物と小鳥の遊び道具。回し車・トンネル・ブランコ・はしご"""
import math

import FreeCADGui
import Part

import Core.Charm as Charm
import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

WHEEL, TUNNEL, SWING, LADDER = range(4)
PIN, GAP = 7.0, 0.35                                 # 回し車の軸の半径と、すき間
COLORS = ((0.52, 0.78, 0.88), (0.95, 0.74, 0.42), (0.60, 0.80, 0.52))
#         回し車の内径 幅   トンネルの内幅 長さ
SMALLS = ((200, 70, 55, 150), (300, 90, 75, 200), (380, 120, 100, 250), (0, 0, 180, 300))
#       止まり木の太さ 幅  はしごの段の間
BIRDS = ((9, 70, 25), (13, 110, 32), (18, 150, 42))


def kind_names():
    return [t("回し車（ハムスターなど）", "Exercise wheel (hamsters)"), t("トンネル", "Tunnel"), t("ブランコ（小鳥）", "Swing (birds)"), t("はしご（小鳥）", "Ladder (birds)")]


def small_names():
    return [t("小さいハムスター（ドワーフ）", "Dwarf hamster"), t("ゴールデンハムスター", "Syrian hamster"), t("デグー・チンチラ", "Degu or chinchilla"), t("うさぎ・モルモット", "Rabbit or guinea pig")]


def bird_names():
    return [t("文鳥・カナリア", "Finch or canary"), t("セキセイインコ", "Budgie"), t("オカメインコ", "Cockatiel")]


def wheel(p):
    """回し車。背中の板が z = 0 から。走る面は、足がすべらない、ゆるい波"""
    R, w, wall = p["inner"] / 2, p["width"], 2.6
    back = Lathe.turned([("line", (PIN + GAP, 0)), ("line", (R + wall - 0.9, 0)), ("line", (R + wall - 0.9, 3)), ("line", (19, 3)), ("line", (15, 14)), ("line", (PIN + GAP, 14))])
    n = int(round(2 * math.pi * R / 13))
    wave = [((R + 0.5 * math.cos(n * a)) * math.cos(a), (R + 0.5 * math.cos(n * a)) * math.sin(a)) for a in (2 * math.pi * i / (4 * n) for i in range(4 * n))]
    rim = Charm.flat(("round", 0, 0, R + wall), [("loop", wave)], w, 0.5)
    return Kit.join(back, [rim])


def holder(p):
    """台。軸の付いた背中の板と、下の板。回し車と同じ向き（軸が z）で作る"""
    R, w = p["inner"] / 2, p["width"]
    down = R + 2.6 + 6
    half = max(R * 0.62, 50)
    panel = Charm.flat(Charm.polygon([(-half, -down - 8), (half, -down - 8), (half, -down + 12), (17, 6), (17 * 0.7, 15), (0, 20), (-17 * 0.7, 15), (-17, 6), (-half, -down + 12)]), [], 8, -10)
    foot = Part.makeBox(2 * half - 1, 8, w + 22, vec(-half + 0.5, -down - 7.7, -9.7))
    pin = Lathe.turned([("line", (0, -6)), ("line", (13, -6)), ("line", (13, -0.5)), ("line", (PIN, -0.5)), ("line", (PIN, 15)), ("line", (0, 15))])
    return Kit.carve(Kit.join(panel, [foot, pin]), [Part.makeCylinder(2.1, 22, vec(0, 0, -5))])


def cap():
    """軸の先の留め具。M5 のねじ1本で留める"""
    return Kit.carve(Part.makeCylinder(12, 4), [Part.makeCylinder(2.7, 6, vec(0, 0, -1)), Part.makeCylinder(5.2, 3, vec(0, 0, 2))])


def tunnel(p):
    """かまぼこ形のトンネル。床はなく、横に丸い窓"""
    r, long_, wall = p["tunnel"] / 2, p["long"], 3.0
    leg = r * 0.5

    def _arch(grow, low, y0, y1):
        q = r + grow
        face = Part.Face(Charm.wire([("line", (-q, low)), ("line", (q, low)), ("line", (q, leg)), ("arc", (0, leg + q), (-q, leg))]))
        made = face.extrude(vec(0, 0, y1 - y0))
        made.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
        return made.translated(vec(0, y1, 0))
    body = _arch(wall, 0, 0, long_)
    cut = [_arch(0, -1, -1, long_ + 1)]
    d = r * 0.55
    n = max(1, int((long_ - d) / (2.1 * d)))
    for i in range(n):
        y = long_ * (i + 0.5) / n
        cut.append(Part.makeCylinder(d / 2, 2 * r + 20, vec(-r - 10, y, leg + d * 0.1), vec(1, 0, 0)))
    return Kit.carve(body, cut)


def swing(p):
    """ブランコ。わくの上の輪に、金具かひもを通す。平らに置いて印刷する"""
    d, w = p["perch"], p["span"]
    high, bar = w * 1.15, max(5.0, d * 0.5)
    thick = d * 0.62
    a = w / 2
    outer = [("line", (-a - bar, 0)), ("line", (a + bar, 0)), ("line", (a + bar, high - a * 0.6)), ("arc", (0, high + bar), (-a - bar, high - a * 0.6))]
    inner = [("line", (-a, bar)), ("line", (a, bar)), ("line", (a, high - a * 0.6 - 1)), ("arc", (0, high), (-a, high - a * 0.6 - 1))]
    frame = Charm.flat(outer, [inner], thick)
    ring = Charm.flat(("round", 0, high + bar + 5.5, 9), [("round", 0, high + bar + 5.5, 4)], thick - 0.6, 0.3)
    # 止まり木。下を少しだけ平らにして、寝かせて印刷できるようにする
    cut = d * 0.42
    perch = Part.makeCylinder(d / 2, w + 2 * bar + 6, vec(-a - bar - 3, bar / 2, cut), vec(1, 0, 0)).common(Part.makeBox(4 * w, 4 * d, 2 * d, vec(-2 * w, -2 * d, 0.25)))
    hole = Part.makeCylinder(4, thick + 4, vec(0, high + bar + 5.5, -2))
    return Kit.carve(Kit.join(frame, [ring, perch]), [hole])


def ladder(p):
    d, w, step, n = p["perch"], p["span"] * 0.8, p["step"], p["rungs"]
    rail, thick = max(5.0, d * 0.5), d * 0.66
    long_ = step * n
    a = w / 2
    holes = [Charm.polygon(Kit.box(-a, -step * 0.2, a, step * (n - 0.8)))]
    frame = Charm.flat([("line", (-a - rail, -step * 0.5)), ("line", (a + rail, -step * 0.5)), ("line", (a + rail, long_ - step * 0.5)), ("line", (-a - rail, long_ - step * 0.5))], holes, thick)
    rungs = [Part.makeCylinder(d / 2, w + rail, vec(-a - rail / 2, step * i, d * 0.42), vec(1, 0, 0)).common(Part.makeBox(4 * w, 2 * d, 2 * d, vec(-2 * w, step * i - d, 0.25))) for i in range(n)]
    hooks = []
    for s in (-1, 1):                                # かごの棒に掛けるかぎ
        x = s * (a + rail / 2)
        hooks.append(Kit.hook_ring(2.6, 2.8, 110, thick - 0.6, -90).translated(vec(x, long_ - step * 0.5 + 4.6, 0.3)))
    return Kit.join(frame, rungs + hooks)


def build(v, step=None):
    kind = v["kind"]
    if kind == TUNNEL:
        return [("PetPlay_Tunnel", kind_names()[kind], tunnel(v), COLORS[1])]
    if kind == SWING:
        return [("PetPlay_Swing", kind_names()[kind], swing(v), COLORS[2])]
    if kind == LADDER:
        return [("PetPlay_Ladder", kind_names()[kind], ladder(v), COLORS[2])]
    one, two, three = wheel(v), holder(v), cap()
    if v["flat"]:
        R = v["inner"] / 2
        two.translate(vec(2.2 * R + 30, 0, 10))
        three.translate(vec(0, 0, 4))                # 回し車のまん中の空いた所に置く
        three = three.translated(vec(R * 0.5, 0, 0))
    else:
        three.translate(vec(0, 0, 15.05))
        for s in (one, two, three):
            s.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
            s.translate(vec(0, 0, v["inner"] / 2 + 2.6 + 6 + 8))
    return [("PetPlay_Wheel", t("回し車", "Wheel"), one, COLORS[0]), ("PetPlay_Holder", t("台と軸", "Stand and axle"), two, COLORS[1]), ("PetPlay_Cap", t("軸の留め具（M5 のねじで留める）", "Axle cap (fixed with an M5 screw)"), three, COLORS[2])]


class SmallPetDialog(Kit.KitDialog):
    PICTURE = (380, 360)

    def __init__(self, parent=None):
        super(SmallPetDialog, self).__init__(t("小動物と小鳥の遊び道具作成", "Small Pet and Bird Toys"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), kind_names())
        self.combo_small = self.combo(t("小動物:", "Small animal:"), small_names())
        self.combo_bird = self.combo(t("小鳥:", "Bird:"), bird_names(), 1)
        self.spin_inner = self.spin(t("回し車の内径:", "Wheel inner diameter:"), 200, 120, 450, 10)
        self.spin_width = self.spin(t("走る面の幅:", "Running width:"), 70, 40, 200, 5)
        self.chk_flat = self.check(t("並べて置く（印刷の向き）", "Laid out for printing"), False)
        self.spin_tunnel = self.spin(t("トンネルの内側の幅:", "Tunnel inner width:"), 55, 30, 300, 5)
        self.spin_long = self.spin(t("トンネルの長さ:", "Tunnel length:"), 150, 50, 500, 10)
        self.spin_perch = self.spin(t("止まり木の太さ:", "Perch diameter:"), 13, 6, 40, 0.5)
        self.spin_span = self.spin(t("止まり木の幅:", "Perch width:"), 110, 50, 300, 5)
        self.spin_rungs = self.whole(t("はしごの段の数:", "Ladder rungs:"), 6, 2, 20)
        self.spin_step = self.spin(t("段と段の間:", "Rung spacing:"), 32, 15, 100, 1)
        self.combo_small.currentIndexChanged.connect(self.pick_small)
        self.combo_bird.currentIndexChanged.connect(self.pick_bird)
        self.start()

    def pick_small(self, *_args):
        a, b, c, d = SMALLS[self.combo_small.currentIndex()]
        if a:
            self.spin_inner.setValue(a)
            self.spin_width.setValue(b)
        self.spin_tunnel.setValue(c)
        self.spin_long.setValue(d)

    def pick_bird(self, *_args):
        for box, x in zip((self.spin_perch, self.spin_span, self.spin_step), BIRDS[self.combo_bird.currentIndex()]):
            box.setValue(x)

    def values(self):
        d = self.spin_perch.value()
        return {"kind": self.combo_kind.currentIndex(), "small": self.combo_small.currentIndex(), "bird": self.combo_bird.currentIndex(), "inner": self.spin_inner.value(), "width": self.spin_width.value(), "flat": self.chk_flat.isChecked(),
                "tunnel": self.spin_tunnel.value(), "long": self.spin_long.value(), "perch": d, "span": max(self.spin_span.value(), 3 * d), "rungs": self.spin_rungs.value(), "step": max(self.spin_step.value(), d * 1.8)}

    def status(self):
        v = self.values()
        kind = v["kind"]
        for box, on in ((self.combo_small, kind in (WHEEL, TUNNEL)), (self.combo_bird, kind in (SWING, LADDER)), (self.spin_inner, kind == WHEEL), (self.spin_width, kind == WHEEL), (self.chk_flat, kind == WHEEL), (self.spin_tunnel, kind == TUNNEL),
                        (self.spin_long, kind == TUNNEL), (self.spin_perch, kind in (SWING, LADDER)), (self.spin_span, kind in (SWING, LADDER)), (self.spin_rungs, kind == LADDER), (self.spin_step, kind == LADDER)):
            box.setEnabled(on)
        notes = []
        if kind == WHEEL:
            out = v["inner"] + 5.2
            lines = ["<b>" + t(f"内径 {v['inner']:.0f} mm・幅 {v['width']:.0f} mm", f"{v['inner']:.0f} mm inside, {v['width']:.0f} mm wide") + "</b>", t(f"外径 {out:.0f} mm・高さ {out + 14:.0f} mm。走る面は、すき間のない壁です。", f"{out:.0f} mm outside, {out + 14:.0f} mm high. The running surface is solid."),
                     t("別に、M5 × 20 mm のねじが1本要ります。", "You also need one M5 x 20 mm screw.")]
            least = (200, 300, 380, 1000)[v["small"]]
            if v["small"] == 3:
                notes.append("<b>" + t("うさぎやモルモットは、背骨を痛めるので、回し車は使いません。", "Rabbits and guinea pigs must not use wheels. It hurts their backs.") + "</b>")
            elif v["inner"] < least:
                notes.append("<b>" + t(f"この子には {least} mm 以上をすすめます。小さいと、背中がそって背骨を痛めます。", f"At least {least} mm is recommended for this animal. A small wheel bends and harms the spine.") + "</b>")
            if out > 220:
                notes.append(t(f"直径 {out:.0f} mm を印刷できる、大きいプリンターが要ります。", f"You need a large printer that can print {out:.0f} mm across."))
            notes.append(t("軽く回るか、軸のねじがゆるまないかを、ときどき見てください。かじって欠けたら、取り替えます。", "Check now and then that it turns freely and the screw is tight. Replace it when chewed."))
        elif kind == TUNNEL:
            lines = ["<b>" + t(f"内側の幅 {v['tunnel']:.0f} mm・高さ {v['tunnel'] * 0.75:.0f} mm・長さ {v['long']:.0f} mm", f"{v['tunnel']:.0f} mm wide, {v['tunnel'] * 0.75:.0f} mm high, {v['long']:.0f} mm long inside") + "</b>", t("床のない、かまぼこ形です。中で止まっても、持ち上げて出せます。", "An arch without a floor, so you can lift it off if the pet stays inside.")]
            notes.append(t("かじる子には、木や段ボールのほうが向いています。欠けらを食べていないか、見てください。", "For chewers, wood or cardboard is better. Make sure they do not eat the pieces."))
        else:
            lines = ["<b>" + t(f"止まり木の太さ {v['perch']:g} mm・幅 {v['span']:.0f} mm", f"Perch {v['perch']:g} mm thick, {v['span']:.0f} mm wide") + "</b>", t("足の指が、止まり木のまわりを3/4ほどつかめる太さが合っています。", "The toes should wrap about three quarters of the way around the perch.")]
            if kind == LADDER:
                lines.append(t(f"長さ {v['step'] * v['rungs']:.0f} mm。上のかぎを、かごの横の棒に掛けます。", f"{v['step'] * v['rungs']:.0f} mm long. Hang the hooks on a cage bar."))
            else:
                lines.append(t("上の輪に、ステンレスの金具か輪を通してつるします。", "Hang it by the ring with a stainless steel link."))
            notes.append(t("いつも止まる所には、太さのちがう天然の木を使ってください。印刷した物は遊ぶときだけにして、かじって欠けたら取り替えます。", "Use natural wood of different thicknesses for everyday perches. Use printed ones only for play, and replace them when chewed."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        kind = v["kind"]
        blue, tan, green, white = (150, 205, 228), (242, 190, 108), (154, 205, 133), (255, 255, 255)
        if kind == WHEEL:
            R = v["inner"] / 2
            down, half = R + 8.6, max(R * 0.62, 50)
            place, _k = Kit.fit([(-R - 3, -down - 8), (R + 3, R + 3)], width, height)
            Kit.polygon(painter, place, [(-half, -down - 8), (half, -down - 8), (half, -down + 12), (17, 6), (0, 20), (-17, 6), (-half, -down + 12)], tan)
            Kit.polygon(painter, place, Kit.circle(0, 0, R + 2.6, 80), blue)
            Kit.polygon(painter, place, Kit.circle(0, 0, R, 80), (222, 240, 247))
            Kit.polygon(painter, place, Kit.circle(0, 0, 12, 32), green)
            s = (22, 32, 45, 0)[v["small"]]          # 走る子
            if s:
                y = -R + s * 0.75
                Kit.polygon(painter, place, [(-s * 0.2 + s * 1.25 * math.cos(a), y + s * 0.62 * math.sin(a)) for a in (math.pi * i / 16 for i in range(32))], (214, 160, 104))
                Kit.polygon(painter, place, Kit.circle(s * 0.95, y + s * 0.18, s * 0.5, 24), (228, 178, 124))
                Kit.polygon(painter, place, Kit.circle(s * 0.75, y + s * 0.62, s * 0.18, 16), (214, 160, 104))
                Kit.polygon(painter, place, Kit.circle(s * 1.12, y + s * 0.28, s * 0.07, 12), (40, 40, 45))
        elif kind == TUNNEL:
            r = v["tunnel"] / 2
            long_, leg, d = v["long"], r * 0.5, r * 0.55
            place, _k = Kit.fit([(-r - 3, 0), (r + 23 + long_, 1.5 * r + 3)], width, height)
            arch = [(-r - 3, 0), (r + 3, 0)] + [((r + 3) * math.cos(a), leg + (r + 3) * math.sin(a)) for a in (math.pi * i / 30 for i in range(31))]
            hole = [(-r, 0), (r, 0)] + [(r * math.cos(a), leg + r * math.sin(a)) for a in (math.pi * i / 30 for i in range(31))]
            Kit.polygon(painter, place, arch, tan)
            Kit.polygon(painter, place, hole, white)
            x = r + 20
            Kit.polygon(painter, place, Kit.box(x, 0, x + long_, 1.5 * r + 3), tan)
            n = max(1, int((long_ - d) / (2.1 * d)))
            for i in range(n):
                Kit.polygon(painter, place, Kit.circle(x + long_ * (i + 0.5) / n, leg + d * 0.1, d / 2), white)
        elif kind == SWING:
            d, w = v["perch"], v["span"]
            high, bar, a = w * 1.15, max(5.0, d * 0.5), w / 2
            place, _k = Kit.fit([(-a - bar - 6, -d), (a + bar + 6, high + bar + 16)], width, height)
            Kit.polygon(painter, place, Kit.circle(0, high + bar + 5.5, 9), green)
            Kit.polygon(painter, place, Kit.circle(0, high + bar + 5.5, 4), white)
            for grow, z0, color in ((bar, 0, green), (0, bar, white)):
                q = a + grow
                z1 = high - a * 0.6
                Kit.polygon(painter, place, [(-q, z0), (q, z0), (q, z1)] + [(p[0], p[1]) for p in Kit.make_arc((q, z1), (0, high + grow), (-q, z1), 24)], color)
            Kit.polygon(painter, place, Kit.box(-a - bar - 3, bar / 2 - d / 2, a + bar + 3, bar / 2 + d / 2), tan)
        else:
            d, w, step, n = v["perch"], v["span"] * 0.8, v["step"], v["rungs"]
            rail, a = max(5.0, d * 0.5), w / 2
            place, _k = Kit.fit([(-a - rail, -step * 0.5), (a + rail, step * (n - 0.5) + 10)], width, height)
            Kit.polygon(painter, place, Kit.box(-a - rail, -step * 0.5, a + rail, step * (n - 0.5)), green)
            Kit.polygon(painter, place, Kit.box(-a, -step * 0.2, a, step * (n - 0.8)), white)
            for i in range(n):
                Kit.polygon(painter, place, Kit.box(-a - rail / 2, step * i - d / 2, a + rail / 2, step * i + d / 2), tan)
            for s in (-1, 1):
                Kit.polygon(painter, place, Kit.circle(s * (a + rail / 2), step * (n - 0.5) + 4.6, 5.4, 24), green)
                Kit.polygon(painter, place, Kit.circle(s * (a + rail / 2), step * (n - 0.5) + 4.6, 2.6, 16), white)


class Tool_MakeSmallPetToy:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pet_wheel.png"), "MenuText": "小動物と小鳥の遊び道具作成",
                "ToolTip": "ハムスターの回し車、トンネル、小鳥のブランコとはしごを作ります。動物を選ぶと、合う大きさが入ります"}

    def Activated(self):
        dlg = SmallPetDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("小動物と小鳥の遊び道具作成", "Small Pet and Bird Toys"), "PetPlay", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeSmallPetToy", Tool_MakeSmallPetToy())

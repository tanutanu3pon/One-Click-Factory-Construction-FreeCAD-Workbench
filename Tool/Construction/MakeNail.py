# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeNail.py
"""くぎ。頭が上、先が下（先が z = 0）"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
import Core.Twist as Twist
from Core.MakeKit import t, vec
from Core.PipeKit import finish

ROUND, THICK, THIN, CONCRETE, SCREW, RINGS, ROOF, FINISH, JAPANESE, DOUBLE, STAPLE = range(11)
# 呼び: (長さ, 胴の径, 頭の径)
N = {"N19": (19, 1.5, 3.6), "N22": (22, 1.5, 3.6), "N25": (25, 1.7, 4.0), "N32": (32, 1.9, 4.5), "N38": (38, 2.15, 5.1), "N45": (45, 2.45, 5.8), "N50": (50, 2.75, 6.6), "N65": (65, 3.05, 7.3), "N75": (75, 3.4, 7.9), "N90": (90, 3.75, 8.8),
     "N100": (100, 4.2, 9.8), "N115": (115, 4.2, 9.8), "N125": (125, 4.6, 10.3), "N150": (150, 5.2, 11.5)}
CN = {"CN40": (38.1, 2.51, 6.35), "CN45": (44.5, 2.51, 6.35), "CN50": (50.8, 2.87, 6.76), "CN55": (57.2, 2.87, 6.76), "CN65": (63.5, 3.33, 7.14), "CN70": (69.9, 3.33, 7.14), "CN75": (76.2, 3.76, 7.92), "CN85": (82.6, 3.76, 7.92), "CN90": (88.9, 4.11, 8.74), "CN100": (101.6, 4.88, 10.31)}
BN = {"BN50": (50.8, 2.51, 6.76), "BN65": (63.5, 2.87, 7.54), "BN75": (76.2, 3.25, 7.92), "BN90": (88.9, 3.43, 8.74)}


def _plain(rows):
    return {f"{d:g}×{long_:g}": (long_, d, head) for long_, d, head in rows}


SIZES = {ROUND: N, THICK: CN, THIN: BN, CONCRETE: _plain([(25, 2.9, 6.5), (32, 2.9, 6.5), (38, 3.4, 7.5), (50, 3.8, 8.5), (65, 4.1, 9.0), (75, 4.5, 10.0)]), SCREW: _plain([(32, 2.1, 5.0), (38, 2.3, 5.5), (50, 2.75, 6.5), (65, 3.05, 7.0), (75, 3.4, 7.8), (90, 3.75, 8.6)]),
         RINGS: _plain([(25, 1.9, 4.6), (32, 2.1, 5.0), (38, 2.3, 5.5), (50, 2.75, 6.5), (65, 3.05, 7.0)]), ROOF: _plain([(38, 2.4, 16.0), (50, 2.75, 18.0), (65, 3.05, 20.0), (75, 3.4, 20.0)]), FINISH: _plain([(25, 1.25, 1.9), (32, 1.45, 2.2), (38, 1.65, 2.5), (45, 1.85, 2.8)]),
         JAPANESE: _plain([(45, 3.0, 7.0), (60, 4.0, 9.0), (90, 5.0, 12.0), (120, 6.0, 14.0), (150, 7.5, 17.0)]), DOUBLE: _plain([(32, 2.1, 0), (45, 2.45, 0), (60, 2.75, 0), (75, 3.4, 0)]), STAPLE: _plain([(60, 6.0, 90), (75, 8.0, 120), (90, 9.0, 150), (100, 9.0, 180)])}
USUAL = (6, 2, 0, 3, 2, 3, 1, 2, 1, 1, 1)
METAL = {"steel": ((0.66, 0.68, 0.71), 7.85), "stainless": ((0.82, 0.84, 0.86), 7.93), "brass": ((0.86, 0.72, 0.36), 8.5), "zinc": ((0.80, 0.79, 0.70), 7.85), "black": ((0.25, 0.25, 0.27), 7.85)}


def kind_names():
    return [t("丸くぎ N（ふつうの鉄のくぎ）", "Common wire nail N"), t("太め丸くぎ CN（ツーバイフォー用）", "Thick nail CN (2x4 framing)"), t("細め丸くぎ BN", "Thin nail BN"), t("コンクリートくぎ（たてみぞ付き）", "Concrete nail (fluted)"), t("スクリューくぎ（ねじれた胴）", "Screw-shank nail"),
            t("リングくぎ（輪のぎざぎざ）", "Ring-shank nail"), t("傘くぎ（波板・屋根用）", "Umbrella roofing nail"), t("仕上げくぎ（小さな頭）", "Finishing nail (small head)"), t("和くぎ（四角い胴・巻頭）", "Japanese nail (square, rolled head)"), t("合くぎ（両方がとがる）", "Double-pointed nail"),
            t("かすがい（コの字）", "Timber dog (staple)")]


def four(d, z0, z1, tip=0.0):
    """四角い棒。z1（上）が太さ d、z0（下）が太さ tip"""
    if abs(d - tip) < 1e-9:
        return Part.makeBox(d, d, z1 - z0, vec(-d / 2, -d / 2, z0))
    return Part.makeLoft([Part.makePolygon([vec(a * s / 2, b * s / 2, z) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))]) for s, z in ((tip, z0), (d, z1))], True, True)


def nail(k, long_, d, head):
    r, tip = d / 2, 1.6 * d
    if k == STAPLE:                                  # head = 全体の幅。うめこむ足が long_
        half = head / 2
        legs = [four(d, -long_ + 2.2 * d, 0, d).translated(vec(s * (half - d / 2), 0, 0)) for s in (-1, 1)]
        tips = []
        for s in (-1, 1):                            # 足の先は、外側の面をまっすぐ残して、くさびにする
            x = s * half
            tips.append(Part.Face(Part.makePolygon([vec(x, -r, -long_ + 2.2 * d), vec(x - s * d, -r, -long_ + 2.2 * d), vec(x, -r, -long_), vec(x, -r, -long_ + 2.2 * d)])).extrude(vec(0, d, 0)))
        for q in tips:
            if q.Volume < 0:
                q.reverse()
        made = Kit.join(Part.makeBox(head, d, d, vec(-half, -r, 0)), legs + tips)
        made.translate(vec(0, 0, long_))
        return made
    if k == DOUBLE:
        return Lathe.turned([("line", p) for p in ((0, 0), (r, tip), (r, long_ - tip), (0, long_))])
    if k == JAPANESE:                                # 胴は四角で、だんだん細くなる。頭は、平たくたたいて巻く
        R = 0.55 * d
        body = [four(d, 0.35 * long_, long_ - R, d), four(d, 0, 0.35 * long_, 0.25 * d)]
        roll = Part.makeCylinder(R, head, vec(-head / 2, 0.5 * d - R + 0.35 * d, long_ - R), vec(1, 0, 0))
        return Kit.join(body[0], [body[1], roll])
    thick = {ROOF: 0.9, FINISH: 0.9 * d, CONCRETE: 0.55 * d}.get(k, 0.38 * d)
    h = head / 2
    if k == ROOF:                                    # 浅い傘の形
        top = [(r, long_ - 0.28 * h - thick), (h, long_ - 0.28 * h - 0.9 - 0.14 * h), (h, long_ - 0.28 * h - 0.14 * h), (0, long_)]
    elif k == FINISH:
        top = [(r, long_ - 1.6 * d), (h, long_ - 0.8 * d), (h, long_ - 0.1 * d), (0.7 * h, long_), (0, long_)]
    else:
        top = [(r, long_ - thick - 0.3 * (h - r)), (h, long_ - thick), (h, long_), (0, long_)]
    side, low = [(0, 0), (r, tip)], tip + 0.06 * long_
    if k == RINGS:
        pitch = 0.55 * d
        n = int((long_ * 0.68 - low) / pitch)
        for i in range(n):                           # 抜けにくい向きの、のこぎりの歯
            z = low + i * pitch
            side += [(r, z), (1.14 * r, z + 0.85 * pitch), (r, z + 0.999 * pitch)]
    body = Lathe.turned([("line", p) for p in side + top])
    if k == CONCRETE:
        z0, n = low, 8
        cut = [Part.makeCylinder(0.16 * r, long_ * 0.86 - z0, vec(1.02 * r * math.cos(2 * math.pi * i / n + 0.1), 1.02 * r * math.sin(2 * math.pi * i / n + 0.1), z0)) for i in range(n)]
        body = Kit.carve(body, cut)
    return body


def twisted(long_, d, head):
    """スクリューくぎ。角の丸い四角を、ねじりながら積み上げる"""
    r, tip, z1 = d / 2, 1.6 * d, 0.70 * long_
    z0 = tip + 0.04 * long_
    lead = 9.0 * d                                   # 1回転で進む長さ
    n = max(12, int((z1 - z0) / lead * 24))
    rings = []
    for i in range(n + 1):
        z, turn = z0 + (z1 - z0) * i / n, 2 * math.pi * (z1 - z0) * i / n / lead
        fade = min(1.0, 4.0 * i / n, 4.0 * (n - i) / n)
        rings.append([vec(q * math.cos(a + turn), q * math.sin(a + turn), z) for q, a in ((r * (0.93 + 0.12 * fade * math.cos(4 * a)), a) for a in (2 * math.pi * j / 24 for j in range(24)))])
    plain = nail(ROUND, long_, d, head)
    low = Lathe.turned([("line", p) for p in ((0, 0), (0.93 * r, tip), (0.93 * r, z0 + 0.01), (0, z0 + 0.01))])
    top = plain.common(Part.makeBox(4 * head, 4 * head, long_, vec(-2 * head, -2 * head, z1 - 0.01)))
    return Kit.join(Twist.twisted(rings, sum(Twist.area(q) for q in rings) / len(rings) * (z1 - z0)), [low, top])


def build(v, step=None):
    k, long_, d, head = v["kind"], v["long"], v["d"], v["head"]
    one = twisted(long_, d, head) if k == SCREW else nail(k, long_, d, head)
    color = METAL[v["metal"]][0]
    out, gap = [], max(head * 1.5, 4 * d, 6.0) if k != STAPLE else 4 * d
    row = int(math.ceil(math.sqrt(v["count"])))
    for i in range(v["count"]):
        shape = one.copy()
        if v["lie"] and k != STAPLE:
            shape.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)
            shape.translate(vec(0, i * gap, max(head, d) / 2))
        elif k == STAPLE:
            shape.translate(vec(0, i * gap, 0))
        else:
            shape.translate(vec((i % row) * gap, (i // row) * gap, 0))
        out.append(("Nail", kind_names()[k].split("（")[0].split(" (")[0] + f" {d:g}×{long_:g}", shape, color))
    return finish(out, v["scale"])


def volume(v):
    k, L, d, h = v["kind"], v["long"], v["d"], v["head"]
    if k == STAPLE:
        return d * d * (h + 2 * L - 2.2 * d)
    a = d * d * (0.35 * 0.44 + 0.65) * L if k == JAPANESE else math.pi / 4 * d * d * (L - 1.07 * d)
    return a + (0 if k in (DOUBLE, JAPANESE) else math.pi / 4 * (h * h - d * d) * (0.9 if k == ROOF else 0.45 * d))


class NailDialog(Kit.KitDialog):
    PICTURE = (440, 260)

    def __init__(self, parent=None):
        super(NailDialog, self).__init__(t("くぎを作る", "Nails"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), kind_names())
        self.combo_size = self.combo(t("大きさ（胴の径×長さ）:", "Size (shank x length):"), list(N), USUAL[0])
        self.spin_long = self.spin(t("長さ:", "Length:"), 50, 8, 500, 1)
        self.spin_d = self.spin(t("胴の太さ:", "Shank diameter:"), 2.75, 0.8, 30, 0.1, decimals=2)
        self.spin_head = self.spin(t("頭の直径:", "Head diameter:"), 6.6, 0.0, 400, 0.1, decimals=2)
        self.combo_metal = self.combo(t("材質:", "Material:"), [t("鉄", "Steel"), t("ステンレス", "Stainless steel"), t("真ちゅう", "Brass"), t("亜鉛めっき", "Zinc plated"), t("黒（酸化皮膜）", "Black oxide")])
        self.spin_count = self.whole(t("本数:", "Quantity:"), 1, 1, 100)
        self.chk_lie = self.check(t("寝かせて並べる", "Lay them down"), False)
        self.combo_scale = self.combo(t("図面の単位:", "Drawing unit:"), [t("1 = 1 mm", "1 = 1 mm"), t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.combo_size.currentIndexChanged.connect(self.pick)
        self.start()

    def pick_kind(self, *_args):
        k = self.combo_kind.currentIndex()
        self.combo_size.blockSignals(True)
        self.combo_size.clear()
        self.combo_size.addItems(list(SIZES[k]))
        self.combo_size.setCurrentIndex(USUAL[k])
        self.combo_size.blockSignals(False)
        self.pick()

    def pick(self, *_args):
        rows = list(SIZES[self.combo_kind.currentIndex()].values())
        was, self._ready = self._ready, False
        for box, x in zip((self.spin_long, self.spin_d, self.spin_head), rows[min(max(self.combo_size.currentIndex(), 0), len(rows) - 1)]):
            box.setValue(x)
        self._ready = was
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "long": self.spin_long.value(), "d": self.spin_d.value(), "head": self.spin_head.value(), "metal": list(METAL)[self.combo_metal.currentIndex()], "count": self.spin_count.value(), "lie": self.chk_lie.isChecked(),
                "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0}

    def status(self):
        v = self.values()
        k, L, d, h = v["kind"], v["long"], v["d"], v["head"]
        self.spin_head.setEnabled(k != DOUBLE)
        self.chk_lie.setEnabled(k != STAPLE)
        good, notes = True, []
        if L < 8 * d and k != STAPLE or k == STAPLE and (L < 4 * d or h < 5 * d):
            notes.append(t("長さに対して、太すぎます。", "Too thick for its length."))
            good = False
        if k not in (DOUBLE, STAPLE, JAPANESE) and h < 1.15 * d or k == ROOF and h < 3 * d or k == JAPANESE and h < d:
            notes.append(t("頭が小さすぎます。", "The head is too small."))
            good = False
        if k not in (STAPLE,) and h > 0.6 * L:
            notes.append(t("頭が大きすぎます。", "The head is too large."))
            good = False
        kg = volume(v) * METAL[v["metal"]][1] / 1e6
        lines = ["<b>" + kind_names()[k] + "</b>", t(f"長さ {L:g} mm、胴 {d:g} mm、1本 約 {kg * 1000:.2g} g、1 kg で 約 {1 / kg:,.0f} 本", f"{L:g} mm long, {d:g} mm shank, about {kg * 1000:.2g} g each, {1 / kg:,.0f} per kg")]
        lines.append({ROUND: t("木造の、ふつうの工事に使う、いちばん多いくぎです。", "The most common nail for timber work."), THICK: t("枠組壁工法（ツーバイフォー）で指定される、太いくぎです。", "The thicker nail specified for 2x4 framing."), THIN: t("CN より細い、ツーバイフォー用のくぎです。", "A thinner nail than CN for 2x4 framing."),
                      CONCRETE: t("焼入れした、かたいくぎです。たてのみぞで、割れにくくなります。", "Hardened. The flutes help keep the concrete from cracking."), SCREW: t("回りながら入り、抜けにくいくぎです。床板や梱包に。", "Turns as it enters and holds well. For floors and crates."), RINGS: t("輪のぎざぎざで、いちばん抜けにくいくぎです。", "The rings give the best holding power."),
                      ROOF: t("波板のやまに打ちます。下に、ゴムやフェルトの座を入れます。", "Driven through the crests of corrugated sheet, over a rubber or felt washer."), FINISH: t("頭が小さく、目立ちません。造作や額に。", "The small head hardly shows. For trim and frames."), JAPANESE: t("社寺や古い建物の修理に使う、鍛造のくぎの形です。", "The forged shape used to repair temples and old buildings."),
                      DOUBLE: t("板と板を、はぎ合わせるときに、間に入れます。", "Hidden between boards to join them edge to edge."), STAPLE: t(f"梁や土台をつなぎます。全体の幅 {h:g} mm、打ち込む足 {L:g} mm。", f"Ties beams and sills. {h:g} mm wide with {L:g} mm legs.")}[k])
        notes.append(t("N・CN・BN は JIS A 5508 の寸法のめやす、ほかは、よくある品のめやすです。建物の工事では、図面で決められたくぎを使ってください。", "N, CN and BN follow JIS A 5508 as a guide. Others are typical sizes. Use the nails specified in the drawings for buildings."))
        return lines, notes, good

    def paint(self, painter, width, height):
        v = self.values()
        k, L, d, h = v["kind"], v["long"], v["d"], v["head"]
        r, tone = d / 2, tuple(int(255 * c) for c in METAL[v["metal"]][0])
        if k == STAPLE:
            place, _k = Kit.fit([(-h / 2, 0), (h / 2, L + d)], width, height)
            x = h / 2
            Kit.polygon(painter, place, [(-x, L + d), (x, L + d), (x, 0), (x - d, 2.2 * d), (x - d, L), (d - x, L), (d - x, 2.2 * d), (-x, 0)], tone)
            return
        wide = max(h, 2.2 * d)
        place, kk = Kit.fit([(0, -wide * 0.9), (L, wide * 0.9)], width, height)
        y = lambda pts: pts + [(a, -b) for a, b in pts[::-1]]
        tip = 1.6 * d
        if k == DOUBLE:
            side = [(0, 0), (tip, r), (L - tip, r), (L, 0)]
        elif k == JAPANESE:
            side = [(0, 0.25 * r), (0.35 * L, r), (L - d, r), (L - d, h / 2), (L, h / 2)]
        else:
            thick = {ROOF: 0.9, FINISH: 0.9 * d, CONCRETE: 0.55 * d}.get(k, 0.38 * d)
            side = [(0, 0), (tip, r)]
            if k == RINGS:
                z = tip + 0.06 * L
                while z < 0.68 * L:
                    side += [(z, r), (z + 0.45 * d, 1.2 * r)]
                    z += 0.55 * d
            side += {ROOF: [(L - 0.42 * h, r), (L - 0.21 * h - 0.9, h / 2), (L - 0.21 * h, h / 2), (L, 0)], FINISH: [(L - 1.6 * d, r), (L - 0.8 * d, h / 2), (L, h / 2)]}.get(k, [(L - thick - 0.15 * (h - d), r), (L - thick, h / 2), (L, h / 2)])
        Kit.polygon(painter, place, y(side), tone)
        low, high = tip + 0.06 * L, 0.68 * L
        if k == CONCRETE:
            for q in (-0.6, -0.2, 0.2, 0.6):
                Kit.polyline(painter, place, [(low, q * r), (0.86 * L, q * r)], (110, 110, 115))
        if k == SCREW:
            n = int((high - low) / (2.2 * d))
            for i in range(n):
                z = low + i * 2.2 * d
                Kit.polyline(painter, place, [(z, -r), (z + 2.2 * d, r)], (110, 110, 115), 2)


class Tool_MakeNail:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "nail.png"), "MenuText": "くぎを作る",
                "ToolTip": "くぎを作ります。丸くぎ N・太め CN・細め BN・コンクリートくぎ・スクリューくぎ・リングくぎ・傘くぎ・仕上げくぎ・和くぎ・合くぎ・かすがいの11種類で、大きさを選ぶと寸法が入ります"}

    def Activated(self):
        dlg = NailDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("くぎを作る", "Nails"), "Nail", lambda step: build(v, step), checked=True)


FreeCADGui.addCommand("Construction_MakeNail", Tool_MakeNail())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeSwing.py
"""ブランコ。平らな座面・幼児用のいす形・皿形（ブランコの網かご）・タイヤ。横木が x の向き、前後が y"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PlayKit as Play
import Core.RoadKit as Road
from Core.MakeKit import t, vec

FLAT, CHAIR, NEST, TIRE = range(4)
LEG, BEAM, THIN = 60.5, 89.1, 12.0
WIDTH = {FLAT: 500.0, CHAIR: 400.0, NEST: 1000.0, TIRE: 700.0}         # 吊る所の幅
SIDE = 650.0                                         # 柱や、となりの座面とのすき間


def bay(v):
    """1区画の幅"""
    n = v["seats"]
    return n * WIDTH[v["kind"]] + (n + 1) * SIDE


def spread(v):
    """柱の足の、前後の開き（片側）"""
    return 0.27 * v["high"]


def layout(v):
    """(柱の列の x, 座面の中心の x)"""
    w, n = bay(v), v["seats"]
    posts = [w * (i - v["bays"] / 2) for i in range(v["bays"] + 1)]
    step = WIDTH[v["kind"]] + SIDE
    return posts, [a + SIDE + WIDTH[v["kind"]] / 2 + step * i for a in posts[:-1] for i in range(n)]


def fence_y(v):
    """境界柵までの距離（横木の中心から）"""
    return 4000.0 if v["high"] > 2300 or v["kind"] == NEST else 3500.0


def seat(v, x):
    """座面1つ: [(種類, 形), ...]。種類は seat（座面）、chain（くさり）、net（網）"""
    k, z, top, w = v["kind"], v["seat"], v["high"] - BEAM / 2, WIDTH[v["kind"]]
    out = []

    def _chain(a, b):
        out.append(("chain", Play.pipe(a, b, THIN)))
        out.append(("chain", Play.ball(b, 34)))
        out.append(("chain", Play.ball(a, 28)))
    if k == FLAT:
        out.append(("seat", Part.makeBox(w - 40, 200, 40, vec(x - w / 2 + 20, -100, z - 40))))
        for s in (-1, 1):
            _chain((x + s * (w / 2 - 45), 0, z - 5), (x + s * (w / 2 - 45), 0, top))
    elif k == CHAIR:                                 # 足を通す穴のある、深いいす
        a, d, h = w - 40, 280.0, 240.0
        body = Part.makeBox(a, d, h, vec(x - a / 2, -d / 2, z))
        cuts = [Part.makeBox(a - 50, d - 50, h, vec(x - a / 2 + 25, -d / 2 + 25, z + 25))]
        cuts += [Part.makeBox((a - 110) / 2, 60, 125, vec(x + (-a / 2 + 25 if s < 0 else 30), -d / 2 - 20, z + 25)) for s in (-1, 1)]
        out.append(("seat", Kit.carve(body, cuts)))
        for s in (-1, 1):
            _chain((x + s * (a / 2 - 12), 0, z + h - 15), (x + s * (a / 2 - 12), 0, top))
    elif k == NEST:                                  # 輪に網を張った皿
        r = w / 2
        out.append(("seat", Part.makeTorus(r, 45, vec(x, 0, z), vec(0, 0, 1))))
        for i in range(-3, 4):
            q = i * r / 3.6
            half = math.sqrt(r * r - q * q) - 20
            sag = 60 * (1 - (q / r) ** 2)
            for turn in (0, 1):
                pts = [(-half, q), (0, q), (half, q)] if not turn else [(q, -half), (q, 0), (q, half)]
                zs = (z, z - sag, z)
                out += [("net", Play.pipe((x + a[0], a[1], za), (x + b[0], b[1], zb), 16)) for (a, za), (b, zb) in zip(zip(pts, zs), zip(pts[1:], zs[1:]))]
        for s in (-1, 1):
            for e in (-1, 1):
                _chain((x + s * r * 0.8, e * r * 0.6, z + 30), (x + s * r * 0.8, 0, top))
    else:                                            # 横にしたタイヤを、3本のくさりで1点から吊る
        r = w / 2 - 90
        out.append(("seat", Kit.carve(Part.makeTorus(r, 90, vec(x, 0, z), vec(0, 0, 1)), [Part.makeTorus(r - 50, 62, vec(x, 0, z), vec(0, 0, 1))])))
        hub = (x, 0, top - 250)
        for i in range(3):
            a = math.radians(90 + 120 * i)
            _chain((x + r * math.cos(a), r * math.sin(a), z + 85), hub)
        _chain(hub, (x, 0, top))
    return out


def fence(x0, x1, y):
    """境界柵1枚（高さ 65 cm）"""
    n = max(1, int(math.ceil((x1 - x0) / 2000)))
    step = (x1 - x0) / n
    parts = [Play.pipe((x0 + i * step, y, Play.DEEP), (x0 + i * step, y, 650), 48.6) for i in range(n + 1)]
    parts += [Play.pipe((x0, y, z), (x1, y, z), 42.7 if z < 600 else 48.6) for z in (350, 625)]
    return parts, [(x0 + i * step, y, 48.6) for i in range(n + 1)]


def build(v, step=None):
    H, e, color = v["high"], spread(v), Play.PAINTS[v["paint"]]
    cols, seats = layout(v)
    parts, posts = [Play.pipe((cols[0] - 80, 0, H), (cols[-1] + 80, 0, H), BEAM)], []
    for x in cols:
        for s in (-1, 1):
            low = s * e * (H - Play.DEEP) / H            # 地面の下まで、まっすぐ伸ばす
            parts.append(Play.pipe((x, low, Play.DEEP), (x, 0, H), LEG))
            posts.append((x, s * e * (1 + 250 / H), LEG, parts[-1]))
        z = 0.42 * H
        parts.append(Play.pipe((x, -e * (1 - z / H), z), (x, e * (1 - z / H), z), 48.6))
    rows = [("Play_Frame", t("柱と横木", "Frame"), Play.many(parts), color)]
    found = {}
    for x in seats:
        for name, shape in seat(v, x):
            found.setdefault(name, []).append(shape)
    rows.append(("Swing_Seat", t("座面", "Seats"), Play.many(found["seat"]), Play.RUBBER if v["kind"] != CHAIR else (0.20, 0.45, 0.78)))
    rows.append(("Swing_Chain", t("くさり", "Chains"), Play.many(found["chain"]), Play.CHAIN))
    if "net" in found:
        rows.append(("Swing_Net", t("網", "Net"), Play.many(found["net"]), (0.20, 0.40, 0.70)))
    if v["fence"]:
        y = fence_y(v)
        for s in (-1, 1):
            made, spots = fence(cols[0] - 200, cols[-1] + 200, s * y)
            rows.append(("Swing_Fence", t("境界柵", "Boundary fence"), Play.many(made), Play.PAINTS[1]))
            posts += spots
    return Play.ground(rows, v, posts, *SwingDialog.room(None, v))


class SwingDialog(Play.PlayDialog):
    def __init__(self, parent=None):
        super(SwingDialog, self).__init__(t("ブランコを作る", "Swing Set"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("平らな座面", "Flat seats"), t("幼児用（いす形）", "Toddler bucket seats"), t("皿形（寝ころべる網）", "Nest (lie-down net)"), t("タイヤ", "Tire")])
        self.spin_seats = self.whole(t("1区画の座面の数:", "Seats per bay:"), 2, 1, 2)
        self.spin_bays = self.whole(t("区画の数:", "Number of bays:"), 1, 1, 4)
        self.spin_high = self.spin(t("横木の高さ:", "Height of the beam:"), 2500, 1600, 3000, 50, decimals=0)
        self.spin_seat = self.spin(t("座面の高さ（地面から）:", "Seat height above ground:"), 400, 300, 700, 10, decimals=0)
        self.chk_fence = self.check(t("前後に境界柵を立てる", "Add boundary fences in front and behind"), True)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.tail(2)

    def pick(self, *_args):
        k = self.combo_kind.currentIndex()
        self.spin_seats.setValue(2 if k in (FLAT, CHAIR) else 1)
        self.spin_high.setValue((2500, 2000, 2500, 2400)[k])
        self.spin_seat.setValue((400, 400, 450, 500)[k])
        self.refresh()

    def values(self):
        return dict(self.common(), kind=self.combo_kind.currentIndex(), seats=self.spin_seats.value(), bays=self.spin_bays.value(), high=self.spin_high.value(), seat=self.spin_seat.value(), fence=self.chk_fence.isChecked())

    def refused(self, v):
        if v["high"] - v["seat"] < 900:
            return t("くさりが短すぎます。横木を高くするか、座面を低くしてください。", "The chains are too short. Raise the beam or lower the seats.")
        return ""

    def room(self, v):
        cols, _seats = layout(v)
        y = fence_y(v) if v["fence"] else spread(v)
        return (cols[0] - 80, cols[-1] + 80, -y, y), 0.0 if v["fence"] else v["high"] - v["seat"] - 300

    def notes(self, v):
        long_ = v["high"] - BEAM / 2 - v["seat"]
        cols, seats = layout(v)
        lines = ["<b>" + t(f"{len(seats)} 人乗り、幅 {(cols[-1] - cols[0]) / 1000:.1f} m", f"{len(seats)} seats, {(cols[-1] - cols[0]) / 1000:.1f} m wide") + "</b>", t(f"くさりの長さ {long_:.0f} mm。1往復に約 {2 * math.pi * math.sqrt(long_ / 9810):.1f} 秒かかります。", f"Chains {long_:.0f} mm long. One full swing takes about {2 * math.pi * math.sqrt(long_ / 9810):.1f} s.")]
        notes = []
        if v["seat"] < 350 or v["seat"] > 500:
            notes.append(t("座面と地面のすき間は、35～45 cm が目安です（皿形は 40～50 cm）。", "The gap under the seat should be 35 to 45 cm (40 to 50 cm for a nest)."))
        if not v["fence"]:
            notes.append("<b>" + t("動いているブランコに、ほかの子がぶつかる事故が多いです。境界柵を付けてください。", "Many accidents happen when children run into a moving swing. Add boundary fences.") + "</b>")
        if v["kind"] == TIRE:
            notes.append(t("全部の向きに揺れるので、柱に当たらない広さか確かめてください。", "It swings in every direction. Make sure it cannot hit the posts."))
        return lines, notes

    def sketch(self, v):
        H, color = v["high"], Play.PAINTS[v["paint"]]
        cols, seats = layout(v)
        rows = []
        if v["fence"]:
            a, b = cols[0] - 200, cols[-1] + 200
            rows += [Play.stroke((a, z), (b, z), 30, (0.95, 0.85, 0.50)) for z in (350, 625)]
        for x in cols:
            rows.append(Play.stroke((x, 0), (x, H), LEG * 1.3, color))
            if v["foot"]:
                rows.append((Kit.box(x - 200, -550, x + 200, -50), Road.DARK))
        rows.append(Play.stroke((cols[0] - 80, H), (cols[-1] + 80, H), BEAM, color))
        w, z, k = WIDTH[v["kind"]] / 2, v["seat"], v["kind"]
        for x in seats:
            if k == TIRE:
                rows += [Play.stroke((x + s * 250, z + 80), (x, H - 300), 18, Play.CHAIN) for s in (-1, 0, 1)] + [Play.stroke((x, H - 300), (x, H), 18, Play.CHAIN)]
            else:
                rows += [Play.stroke((x + s * (w - 45), z), (x + s * (w - 45), H), 18, Play.CHAIN) for s in (-1, 1)]
            rows.append((Kit.box(x - w + 20, z - (90 if k == TIRE else 40), x + w - 20, z + (90 if k == TIRE else 240 if k == CHAIR else 45 if k == NEST else 0)), (0.20, 0.45, 0.78) if k == CHAIR else Play.RUBBER))
        return rows


class Tool_MakeSwing:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "swing.png"), "MenuText": "ブランコを作る",
                "ToolTip": "公園のブランコを作ります。平らな座面・幼児用のいす形・寝ころべる皿形・タイヤの4種類。区画の数、高さ、前後の境界柵を決められ、必要な広さが出ます"}

    def Activated(self):
        Road.make(t("ブランコを作る", "Swing Set"), "Swing", build, SwingDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeSwing", Tool_MakeSwing())

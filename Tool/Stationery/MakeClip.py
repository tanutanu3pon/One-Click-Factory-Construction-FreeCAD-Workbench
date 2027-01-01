# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Stationery/MakeClip.py
"""紙をとめるクリップ。ゼムクリップ・絵の形・名札付き・厚い束をはさむU字の4種類"""
import math
import functools

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

GEM, SHAPE, LABEL, JAW = range(4)
HEART, STAR, ROUND, DROP, LEAF, CAT = range(6)
COLORS = ((0.25, 0.52, 0.85), (0.90, 0.35, 0.45), (0.95, 0.75, 0.25), (0.30, 0.62, 0.42))


def arc(cx, cy, r, a, b, n=14):
    return [(cx + r * math.cos(math.radians(a + (b - a) * i / n)), cy + r * math.sin(math.radians(a + (b - a) * i / n))) for i in range(n + 1)]


def art(kind, s):
    """絵の形の輪郭。高さか幅が、およそ s"""
    if kind == HEART:
        return [(16 * math.sin(a) ** 3 * s / 33, (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a) + 2.5) * s / 33) for a in [-2 * math.pi * i / 72 for i in range(72)]]
    if kind == STAR:                                 # 角を丸めた、ふっくらした星
        row = []
        for i in range(120):
            a = 2 * math.pi * i / 120
            k = 0.5 + 0.5 * math.cos(5 * a)
            r = s * (0.355 + 0.165 * k ** 1.5)
            row.append((r * math.sin(-a), r * math.cos(-a)))
        return row
    if kind == ROUND:
        return Kit.circle(0, 0, s / 2, 72)
    if kind == DROP:
        return [(0.43 * s * math.sin(a) * math.sin(a / 2) ** 0.9 * (1 if a <= math.pi else 1), 0.5 * s * math.cos(a)) for a in [2 * math.pi * i / 72 for i in range(72)]][::-1]
    if kind == LEAF:
        return [(0.34 * s * math.sin(a) * (1 - 0.25 * math.cos(a)), 0.56 * s * math.cos(a)) for a in [-2 * math.pi * i / 72 for i in range(72)]]
    r = 0.42 * s                                     # ねこの顔
    left = [(r * math.cos(math.radians(a)), 0.88 * r * math.sin(math.radians(a)) - 0.06 * s) for a in range(140, 401, 6)]
    return left + [(0.40 * s, 0.50 * s), (0.17 * s, 0.315 * s), (-0.17 * s, 0.315 * s), (-0.40 * s, 0.50 * s)]


def spread(points, p):
    """点 p から、輪郭までの近さ。外にあれば負"""
    best, inside = 1e9, False
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
        dx, dy = x1 - x0, y1 - y0
        f = min(max(((p[0] - x0) * dx + (p[1] - y0) * dy) / max(dx * dx + dy * dy, 1e-12), 0), 1)
        best = min(best, math.hypot(x0 + dx * f - p[0], y0 + dy * f - p[1]))
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < dx * (p[1] - y0) / (y1 - y0) + x0:
            inside = not inside
    return best if inside else -best


def slit(half, top, low):
    """舌を切り出す U の線（まん中の線）。上が根元、下が先"""
    return [(-half, top)] + [(x, y) for x, y in arc(0, low + half, half, 180, 360)] + [(half, top)]


@functools.lru_cache(maxsize=64)
def tongue(out, half, high, low, wide, gap):
    """舌のまわりに wide（ふちの幅）が残る、いちばん大きな舌をさがす。(評価, 切る線, 幅の半分, 長さ) か None"""
    out, found = list(out), None
    for k in [1.0 - 0.07 * i for i in range(10)]:
        hk = half * k
        for top in [high - (high - low) * f for f in (0.10, 0.16, 0.22, 0.28, 0.34, 0.40)]:
            for bot in [low + (high - low) * f for f in (0.08, 0.14, 0.20, 0.26, 0.33, 0.40)]:
                score = (top - bot) * (0.6 + k)
                if top - bot < 2.4 * hk or found is not None and score <= found[0]:
                    continue
                spots = [(-hk, top), (hk, top), (0, bot), (-hk, bot + hk), (hk, bot + hk), (-hk, (top + bot) / 2), (hk, (top + bot) / 2), (-0.71 * hk, bot + 0.29 * hk), (0.71 * hk, bot + 0.29 * hk)]
                if all(spread(out, q) >= wide + gap / 2 for q in spots):
                    found = (score, slit(hk, top, bot), hk, top - bot)
    return found


def plan(v):
    p = dict(v)
    s, wide = v["size"], v["wide"]
    p["fail"], p["outline"], p["cut"], p["line"] = "", None, None, None
    if v["kind"] == GEM:
        # 3重に巻いた線。外から 長い輪・短い輪・中の舌
        w, gap = wide, 0.7
        pitch = w + gap
        R = [max(0.5 * (v["gem"] - w) - pitch * i, 0) for i in range(3)]
        if R[2] < 0.5 * w - 1e-6:
            p["fail"] = "narrow"
            return p
        a, b, c = R
        d = pitch / 2
        # 始まり: 外側の左 → 上の半円 → 右を下へ → 下の半円 → 左を上へ → 中の半円 → 舌
        top, low = s / 2 - w / 2 - a, -s / 2 + w / 2 + (a + b) / 2
        line = [(-a, -0.18 * s)] + arc(0, top, a, 180, 0) + arc(a - (a + b) / 2, low, (a + b) / 2, 0, -180)
        x = a - (a + b)                              # 左の2本目
        m = (b + c) / 2
        line += arc(x + m, top - pitch * 1.2, m, 180, 0) + [(x + 2 * m, -0.20 * s)]
        p["line"], p["w"], p["h"] = line, v["gem"], s
        return p
    if v["kind"] == JAW:
        T, L, c = v["thick"], s, v["paper"]
        r = (c + 1.0 + T) / 2
        jaw = max(0.3, c - 1.6) / 2 + T / 2          # 紙を入れないときの、先のすき間
        # 先は口が開いていて、紙を入れやすい
        up = [(0.62 * L * i / 10, r + (jaw - r) * (0.5 - 0.5 * math.cos(math.pi * i / 10))) for i in range(11)]
        up += [(0.80 * L, jaw)] + [(0.80 * L + 0.2 * L * i / 6, jaw + 0.09 * L * (i / 6) ** 1.6) for i in range(1, 7)]
        p["line"] = [(x, y) for x, y in up[::-1]] + arc(0, 0, r, 90, 270)[1:-1] + [(x, -y) for x, y in up]
        p["w"], p["h"], p["jaw"] = L + r + T / 2, 2 * max(r, jaw + 0.09 * L) + T, 2 * jaw - T
        # 紙をはさんだときの、曲げの目安（付け根のひずみ）
        bend = max(c - p["jaw"], 0) / 2
        p["strain"] = 1.5 * T * bend / (0.8 * L) ** 2
        return p
    if v["kind"] == SHAPE:
        out = art(v["art"], s)
        xs, ys = [q[0] for q in out], [q[1] for q in out]
        high, low, mid = max(ys), min(ys), 0.0
        half = 0.17 * s
    else:
        w, h = max(v["label_w"], 20), max(s, v["label_h"] + 18)
        c = 3.0                                      # 角の丸み
        out = arc(w / 2 - c, c - h / 2, c, -90, 0, 6) + arc(w / 2 - c, h / 2 - c, c, 0, 90, 6) + arc(c - w / 2, h / 2 - c, c, 90, 180, 6) + arc(c - w / 2, c - h / 2, c, 180, 270, 6)
        high, low = h / 2 - v["label_h"], -h / 2
        half = min(0.24 * w, 9.0)
        xs, ys = [q[0] for q in out], [q[1] for q in out]
        p["text_at"] = (0.0, h / 2 - v["label_h"] / 2)
    p["outline"], p["w"], p["h"] = out, max(xs) - min(xs), max(ys) - min(ys)
    found = tongue(tuple(out), half, high, low, wide, v["gap"])
    if found is None:
        p["fail"] = "small"
        return p
    p["cut"], p["tongue"], p["reach"] = found[1], 2 * found[2] - v["gap"], found[3]
    return p


def one(p):
    T = p["thick"]
    if p["line"]:
        w = p["wide"] if p["kind"] == GEM else T
        high = T if p["kind"] == GEM else p["deep"]
        row = p["line"]
        return Kit.plate(Kit.band(row, w), high), None
    body = Kit.pierced(p["outline"], [Kit.band(p["cut"], p["gap"])], T)            # 根元は丸く抜けるので、割れにくい
    ink = None
    if p["kind"] == LABEL and p["text"].strip():
        x, y = p["text_at"]
        ink = [s.translated(vec(x, y, T)) for s in Kit.text_solids(p["text"], p["w"] - 4, p["label_h"] * 0.62, 0.6)]
    return body, ink


def build(p, step=None):
    body, ink = one(p)
    n = p["count"]
    cols = math.ceil(math.sqrt(n * (p["h"] + 4) / (p["w"] + 4)))
    bodies, inks = [], []
    for i in range(n):
        at = vec((i % cols) * (p["w"] + 4), -(i // cols) * (p["h"] + 4), 0)
        bodies.append(body.translated(at))
        inks += [s.translated(at) for s in ink or ()]
        if step:
            step(20 + 60 * (i + 1) // n)
    out = [("Clip", t("クリップ", "Clip"), bodies[0] if n == 1 else Part.makeCompound(bodies), COLORS[p["kind"]])]
    if inks:
        out.append(("Clip_Text", t("文字", "Text"), Part.makeCompound(inks), (0.10, 0.12, 0.16)))
    return out


class ClipDialog(Kit.KitDialog):
    PICTURE = (420, 320)

    def __init__(self, parent=None):
        super(ClipDialog, self).__init__(t("クリップ作成", "Paper Clips"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("ゼムクリップ", "Classic paper clip"), t("絵の形のクリップ（しおりにもなる）", "Picture clip (also a bookmark)"), t("名札付きクリップ（見出し）", "Label clip (index tab)"), t("U字クリップ（厚い束）", "U clip (thick stacks)")])
        self.combo_art = self.combo(t("絵の形:", "Picture:"), [t("ハート", "Heart"), t("星", "Star"), t("丸", "Circle"), t("しずく", "Drop"), t("葉っぱ", "Leaf"), t("ねこ", "Cat")])
        self.edit_text = self.line(t("名札の文字:", "Label text:"), "", t("見積書", "Invoice"), 20)
        self.spin_size = self.spin(t("長さ（高さ）:", "Length (height):"), 45, 18, 150, 1)
        self.spin_gem = self.spin(t("ゼムクリップの幅:", "Width of the paper clip:"), 16, 8, 60, 0.5)
        self.spin_label_w = self.spin(t("名札の幅:", "Label width:"), 40, 20, 120, 1)
        self.spin_label_h = self.spin(t("名札の高さ:", "Label height:"), 12, 6, 40, 1)
        self.spin_wide = self.spin(t("線・ふちの幅:", "Line or rim width:"), 2, 1.2, 8, 0.1)
        self.spin_thick = self.spin(t("厚み:", "Thickness:"), 1.4, 0.8, 5, 0.1)
        self.spin_gap = self.spin(t("切り込みの幅:", "Slit width:"), 0.8, 0.4, 2, 0.1)
        self.spin_paper = self.spin(t("はさむ束の厚さ:", "Stack thickness:"), 5, 1, 30, 0.5)
        self.spin_deep = self.spin(t("U字クリップの幅:", "Width of the U clip:"), 15, 5, 60, 1)
        self.spin_count = self.whole(t("作る数:", "Quantity:"), 4, 1, 60)
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.start()

    def pick_kind(self, *_args):
        size, wide, thick = ((45, 2.0, 1.4), (34, 2.2, 1.2), (48, 2.4, 1.2), (42, 2.0, 2.0))[self.combo_kind.currentIndex()]
        self.spin_size.setValue(size)
        self.spin_wide.setValue(wide)
        self.spin_thick.setValue(thick)

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "art": self.combo_art.currentIndex(), "text": self.edit_text.text(), "size": self.spin_size.value(), "gem": self.spin_gem.value(), "label_w": self.spin_label_w.value(), "label_h": self.spin_label_h.value(),
                "wide": self.spin_wide.value(), "thick": self.spin_thick.value(), "gap": self.spin_gap.value(), "paper": self.spin_paper.value(), "deep": self.spin_deep.value(), "count": self.spin_count.value()}

    def status(self):
        v = self.values()
        kind = v["kind"]
        for box, on in ((self.combo_art, kind == SHAPE), (self.edit_text, kind == LABEL), (self.spin_label_w, kind == LABEL), (self.spin_label_h, kind == LABEL), (self.spin_gem, kind == GEM), (self.spin_wide, kind != JAW),
                        (self.spin_gap, kind in (SHAPE, LABEL)), (self.spin_paper, kind == JAW), (self.spin_deep, kind == JAW)):
            box.setEnabled(on)
        p = plan(v)
        if p["fail"] == "narrow":
            return [], [t("幅がせまくて、3重に巻けません。幅を広げるか、線を細くしてください。", "It is too narrow for three loops. Make it wider or the line thinner.")], False
        if p["fail"]:
            return [], [t("舌を切り出す場所がありません。大きくするか、ふちの幅を細くしてください。", "There is no room for the tongue. Make it larger or the rim narrower.")], False
        if kind == GEM and v["size"] < 1.8 * v["gem"]:
            return [], [t("長さは、幅の1.8倍以上にしてください。", "The length must be at least 1.8 times the width.")], False
        if kind == JAW and v["size"] < 3 * v["paper"]:
            return [], [t("束の厚さに対して短すぎます。長さを、束の厚さの3倍以上にしてください。", "It is too short for this stack. Make it at least three times the stack thickness.")], False
        lines = ["<b>" + t(f"1つ {p['w']:.1f} × {p['h']:.1f} mm・{v['count']}個", f"Each {p['w']:.1f} x {p['h']:.1f} mm, {v['count']} pieces") + "</b>"]
        notes = []
        if kind == JAW:
            lines.append(t(f"先のすき間は {p['jaw']:.1f} mm です。{v['paper']:g} mm の束を入れると開いて、はさみます。", f"The jaw gap is {p['jaw']:.1f} mm. It opens around a {v['paper']:g} mm stack and grips it."))
            if p["strain"] > 0.02:
                notes.append(t("曲がり方が大きく、折れるかもしれません。長くするか、薄くしてください。", "It bends a lot and may break. Make it longer or thinner."))
            notes.append(t("横に寝かせたまま（この向きのまま）印刷すると、折れにくくなります。", "Print it lying on its side as shown. It is much stronger that way."))
        else:
            lines.append(t("まん中の舌を少し持ち上げて、紙の端を差し込みます。数枚までが目安です。", "Lift the middle tongue slightly and slide the edge of the paper in. Good for a few sheets."))
        notes.append(t("くり返し曲がるので、PLA より PETG や TPU が長持ちします。", "It bends many times, so PETG or TPU lasts longer than PLA."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        if p["fail"]:
            return
        color = tuple(int(120 + 135 * c) for c in COLORS[p["kind"]])
        if p["line"]:
            ring = Kit.band(p["line"], p["wide"] if p["kind"] == GEM else p["thick"])
            spots = list(ring)
            if p["kind"] == JAW:
                spots.append((1.25 * p["size"], 0))
            place, _k = Kit.fit(spots, width, height)
            if p["kind"] == JAW:
                c = p["paper"] / 2
                for i in range(7):
                    y = -c + 2 * c * i / 6
                    Kit.polyline(painter, place, [(0.1 * p["size"], y), (1.25 * p["size"], y)], (185, 190, 200))
            Kit.polygon(painter, place, ring, color)
            return
        place, _k = Kit.fit(p["outline"], width, height)
        Kit.polygon(painter, place, p["outline"], color)
        Kit.polygon(painter, place, Kit.band(p["cut"], p["gap"]), (255, 255, 255))
        if p["kind"] == LABEL:
            x, y = p["text_at"]
            Kit.words(painter, place, _k, x, y, p["w"] - 4, p["label_h"] * 0.62, p["text"], (25, 30, 40))


class Tool_MakeClip:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "clip.png"), "MenuText": "クリップ作成",
                "ToolTip": "紙をとめるクリップを作ります。ゼムクリップ、ハートや星などの絵の形、名札付き、厚い束をはさむU字の4種類です"}

    def Activated(self):
        dlg = ClipDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("クリップ作成", "Paper Clips"), "Clip", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeClip", Tool_MakeClip())

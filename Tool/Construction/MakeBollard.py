# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeBollard.py
"""乗り入れ禁止ポール（ボラード）。固定・差し込み・上下式・石・くさり付き。地面が z = 0、道の幅の向きが x"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
import Core.RoadKit as Road
from Core.MakeKit import t, vec

FIXED, PULL, SINK, STONE, CHAIN = range(5)
PIPES = (60.5, 76.3, 89.1, 101.6, 114.3, 139.8, 165.2, 216.3)
PAINTS = ((0.78, 0.80, 0.83), (0.97, 0.78, 0.10), (0.90, 0.25, 0.15), (0.32, 0.22, 0.16))
LINK_R, LINK_D = 27.0, 10.0                          # くさりの輪の、中心の半径と線の太さ


def places(v):
    """ポールの中心の位置（x）と、すき間"""
    n, d = v["count"], v["d"]
    clear = (v["wide"] - n * d) / (n + 1)
    return [clear + d / 2 + i * (clear + d) for i in range(n)], clear


def post(v):
    """ポール1本の、地上と地中の形"""
    k, r, H, deep = v["kind"], v["d"] / 2, v["high"], v["deep"]
    low = -H if k == SINK and v["down"] else 0.0
    if k == STONE:
        c = min(0.25 * r, 30)
        return Lathe.turned([("line", (0, -deep)), ("line", (r, -deep)), ("line", (r, H - c)), Lathe.bend((r - c, H - c), c, 0, 90), ("line", (0, H))])
    c = min(0.35 * r, 30)
    foot = -deep if k != SINK else -60.0
    return Lathe.turned([("line", (0, foot + low)), ("line", (r, foot + low)), ("line", (r, H - c + low)), Lathe.bend((r - c, H - c + low), c, 0, 90), ("line", (0, H + low))])


def links(a, b, droop):
    """2点の間のくさりの輪の位置と傾き: [(x, z, 傾き), ...]。droop は、たるみの割合"""
    span, pitch = b[0] - a[0], 2 * LINK_R - LINK_D - 1

    def _at(s, u):                                   # 放物線
        return a[0] + span * u, a[1] + (b[1] - a[1]) * u - 4 * s * u * (1 - u)

    def _long(s, n=200):
        q = [_at(s, i / n) for i in range(n + 1)]
        return sum(math.dist(c, d) for c, d in zip(q, q[1:]))
    n = max(2, int(math.ceil(_long(droop * span) / pitch)))
    lo, hi = 0.0, 2.0 * span
    for _i in range(60):                             # 長さが、輪の数とちょうど合うたるみ
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _long(mid) < n * pitch else (lo, mid)
    fine = 2000
    q = [_at(lo, i / fine) for i in range(fine + 1)]
    out, gone, want = [], 0.0, pitch / 2
    for c, d in zip(q, q[1:]):
        step = math.dist(c, d)
        while want <= gone + step and len(out) < n:
            out.append((c[0] + (d[0] - c[0]) * (want - gone) / step, c[1] + (d[1] - c[1]) * (want - gone) / step, math.degrees(math.atan2(d[1] - c[1], d[0] - c[0]))))
            want += pitch
        gone += step
    return out


def build(v, step=None):
    k, d, H, deep = v["kind"], v["d"], v["high"], v["deep"]
    r = d / 2
    xs, clear = places(v)
    low = -H if k == SINK and v["down"] else 0.0
    one = post(v)
    if k == PULL:                                    # 抜くときの取っ手（コの字）
        one = Kit.join(one, [Road.rod([(-r * 0.45, 0, H - 3), (-r * 0.45, 0, H + 35), (r * 0.45, 0, H + 35), (r * 0.45, 0, H - 3)], min(10, 0.3 * r), min(10, 0.3 * r))])
    eye = H - 90
    if k == CHAIN:                                   # くさりを通す輪
        one = Kit.join(one, [Part.makeTorus(18, 5, vec(s * (r + 15), 0, eye), vec(0, 0, 1)) for s in (-1, 1)])
    color = (0.66, 0.66, 0.64) if k == STONE else PAINTS[v["paint"]]
    rows = [("Bollard_Post", t("ポール", "Posts"), Part.makeCompound([one.translated(vec(x, 0, 0)) for x in xs]), color)]
    if k != STONE and v["band"]:
        tops = [z for z in (H - 190, H - 290) if z > 80]
        if k == CHAIN:
            tops = [z - 60 for z in tops if z > 140]
        if tops and not low:
            bands = [Road.sleeve(r, 1.5, z, z + 60) for z in tops]
            rows.append(("Bollard_Band", t("反射テープ", "Reflective bands"), Part.makeCompound([q.translated(vec(x, 0, 0)) for x in xs for q in bands]), Road.WHITE if v["paint"] in (1, 2) else Road.YELLOW))
    if k in (PULL, SINK):                            # 地中のさや管とふた
        hole = deep + 20 if k == PULL else H + 90
        pipe = Lathe.turned([("line", p) for p in ((0, -hole - 5), (r + 9, -hole - 5), (r + 9, -6), (r + 35, -6), (r + 35, 0), (r + 4, 0), (r + 4, -hole), (0, -hole))])
        rows.append(("Bollard_Sleeve", t("地中のさや管", "Ground sleeves"), Part.makeCompound([pipe.translated(vec(x, 0, 0)) for x in xs]), Road.STEEL))
        foot, rr = hole + 5, r + 9
    else:
        foot, rr = deep, r
    if v["foot"]:
        w = max(300.0, 2 * rr + 160)
        base = Kit.carve(Part.makeBox(w, w, foot + 80, vec(-w / 2, -w / 2, -foot - 80)), [Part.makeCylinder(rr, foot + 10, vec(0, 0, -foot))] + ([Part.makeCylinder(r + 35, 16, vec(0, 0, -6))] if k in (PULL, SINK) else []))
        rows.append(("Bollard_Base", t("基礎コンクリート", "Concrete footings"), Part.makeCompound([base.translated(vec(x, 0, 0)) for x in xs]), Road.DARK))
    if k == CHAIN and len(xs) > 1:
        reach = r + 15 + 18 + LINK_R - LINK_D / 2 - 5    # 最初の輪の中心まで
        half = (2 * LINK_R - LINK_D - 1) / 2
        rings = []
        for a, b in zip(xs, xs[1:]):
            for i, (x, z, a_) in enumerate(links((a + reach - half, eye), (b - reach + half, eye), v["droop"] / 100)):
                ring = Part.makeTorus(LINK_R, LINK_D / 2, vec(0, 0, 0), vec(0, 1, 0) if i % 2 == 0 else vec(-math.sin(math.radians(a_)), 0, math.cos(math.radians(a_))))
                ring.translate(vec(x, 0, z))
                rings.append(ring)
        rows.append(("Bollard_Chain", t("くさり", "Chain"), Part.makeCompound(rings), Road.YELLOW))
    text = v["text"].strip()
    if text and not low:                             # 中央に近いポールに、文字の板
        x = min(xs, key=lambda q: abs(q - v["wide"] / 2))
        w, h, z = max(300.0, 2.6 * d), 130.0, H * 0.48
        y = -r - 9.0
        rows.append(("Bollard_Plate", t("文字の板", "Sign plate"), Kit.carve(Part.makeBox(w, r + 9, h, vec(x - w / 2, y, z - h / 2)), [Part.makeCylinder(r, h + 20, vec(x, 0, z - h / 2 - 10)), Part.makeBox(w + 20, r + 10, h + 20, vec(x - w / 2 - 10, -r + 1, z - h / 2 - 10))]), Road.WHITE))
        rows.append(("Bollard_Text", t("文字", "Text"), Part.makeCompound(Road.stand_text(text, w - 30, h - 40, 2, x, y, z)), Road.RED))
    return rows


class BollardDialog(Kit.KitDialog):
    PICTURE = (440, 340)

    def __init__(self, parent=None):
        super(BollardDialog, self).__init__(t("乗り入れ禁止ポールを作る", "Bollards"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("固定式（埋め込み）", "Fixed (embedded)"), t("差し込み式（抜いて車を通せる）", "Removable (lifts out)"), t("上下式（地中に下げられる）", "Retractable (sinks into the ground)"), t("石の柱", "Stone post"), t("くさり付き", "With chains")])
        self.spin_wide = self.spin(t("ふさぐ道の幅:", "Width to close:"), 4, 0.8, 50, 0.5, " m", 2)
        self.spin_count = self.whole(t("本数:", "Number of posts:"), 3, 1, 40)
        self.combo_d = self.combo(t("太さ:", "Diameter:"), [f"{d:g} mm" for d in PIPES], 4)
        self.spin_high = self.spin(t("地面からの高さ:", "Height above ground:"), 800, 300, 1200, 50, decimals=0)
        self.spin_deep = self.spin(t("埋める深さ:", "Depth in the ground:"), 250, 100, 800, 50, decimals=0)
        self.combo_paint = self.combo(t("色:", "Color:"), [t("ステンレス", "Stainless"), t("黄色", "Yellow"), t("赤", "Red"), t("こげ茶", "Dark brown")])
        self.chk_band = self.check(t("反射テープを付ける", "Add reflective bands"), True)
        self.chk_down = self.check(t("下げた状態で作る（上下式）", "Make it lowered (retractable type)"))
        self.spin_droop = self.spin(t("くさりのたるみ:", "Chain sag:"), 12, 3, 30, 1, " %", 0)
        self.line_text = self.line(t("文字の板（空なら付けない）:", "Sign text (blank for none):"), t("例: 乗り入れ禁止", "e.g. NO ENTRY"), "", 20)
        self.chk_foot = self.check(t("基礎コンクリートも作る", "Also make the footings"), True)
        Road.unit_combo(self)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "wide": self.spin_wide.value() * 1000, "count": self.spin_count.value(), "d": PIPES[self.combo_d.currentIndex()], "high": self.spin_high.value(), "deep": self.spin_deep.value(), "paint": self.combo_paint.currentIndex(), "band": self.chk_band.isChecked(),
                "down": self.chk_down.isChecked(), "droop": self.spin_droop.value(), "text": self.line_text.text(), "foot": self.chk_foot.isChecked(), "scale": Road.unit_of(self)}

    def status(self):
        v = self.values()
        k = v["kind"]
        self.chk_down.setEnabled(k == SINK)
        self.spin_droop.setEnabled(k == CHAIN)
        self.spin_deep.setEnabled(k != SINK)
        for box in (self.combo_paint, self.chk_band):
            box.setEnabled(k != STONE)
        _xs, clear = places(v)
        if clear < (250 if k == CHAIN else 100):
            return [], [t("本数が多すぎて、並びません。本数を減らすか、幅を広げてください。", "Too many posts to fit. Use fewer posts or a wider opening.")], False
        if k == CHAIN and v["count"] > 1 and v["droop"] / 100 * clear > v["high"] - 200:
            return [], [t("くさりが地面に届きます。たるみを減らしてください。", "The chain touches the ground. Reduce the sag.")], False
        lines = ["<b>" + t(f"{v['count']} 本、すき間は {clear:.0f} mm", f"{v['count']} posts with {clear:.0f} mm gaps") + "</b>"]
        notes = []
        if clear < 900:
            notes.append("<b>" + t("車いすが通るには、すき間を 90 cm 以上にしてください。", "Wheelchairs need a gap of 90 cm or more.") + "</b>")
        elif clear >= 1400:
            notes.append(t("すき間が 1.4 m 以上あると、軽自動車が入れることがあります。", "With gaps of 1.4 m or more, small cars may get through."))
        else:
            lines.append(t("車いすは通れて、車は入れないすき間です。バイクと自転車は通れます。", "Wheelchairs can pass but cars cannot. Motorcycles and bicycles still can."))
        if k == SINK:
            lines.append(t(f"地中に {v['high'] + 95:.0f} mm のさや管が要ります。水抜きを忘れないでください。", f"Needs a {v['high'] + 95:.0f} mm deep sleeve. Remember the drainage."))
        if k == CHAIN:
            notes.append(t("くさりは、夜は見えにくく、人や自転車が引っかかります。反射する物や明かりを付けてください。", "Chains are hard to see at night and can trip people and cyclists. Add reflectors or lighting."))
        if v["d"] < 100 and k != STONE:
            notes.append(t("目の見えにくい人のために、太さ 10 cm 以上で、地面と違う色がおすすめです。", "For people with low vision, 10 cm or thicker in a contrasting color is recommended."))
        notes.append(t("道路に立てるには、道路管理者の許可が要ります。救急車や消防車の通り道は、ふさがないでください。", "Placing these on a road needs the road authority's permission. Do not block routes for ambulances and fire engines."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        k, d, H, W = v["kind"], v["d"], v["high"], v["wide"]
        xs, clear = places(v)
        deep = (H + 95) if k == SINK else v["deep"] + 80
        place, m = Kit.fit([(-150, -deep), (W + 150, H + 150)], width, height)

        def _tone(c):
            return tuple(int(255 * q) for q in c)
        color = _tone((0.66, 0.66, 0.64) if k == STONE else PAINTS[v["paint"]])
        low = -H if k == SINK and v["down"] else 0
        for x in xs:
            if v["foot"]:
                w = max(300.0, d + 160) / 2
                Kit.polygon(painter, place, Kit.box(x - w, -deep, x + w, 0), _tone(Road.DARK))
            if k in (PULL, SINK):
                Kit.polygon(painter, place, Kit.box(x - d / 2 - 9, -deep + 20, x + d / 2 + 9, 0), (235, 238, 242))
            c = 0.18 * d
            Kit.polygon(painter, place, [(x - d / 2, -v["deep"] if k != SINK else low - 60), (x - d / 2, H - c + low), (x - d / 2 + c, H + low), (x + d / 2 - c, H + low), (x + d / 2, H - c + low), (x + d / 2, -v["deep"] if k != SINK else low - 60)], color)
            if v["band"] and k != STONE and not low:
                for z in (H - 190, H - 290):
                    Kit.polygon(painter, place, Kit.box(x - d / 2, z, x + d / 2, z + 60), _tone(Road.WHITE if v["paint"] in (1, 2) else Road.YELLOW))
        if k == CHAIN:
            for a, b in zip(xs, xs[1:]):
                Kit.polyline(painter, place, [(a + d / 2 + (b - a - d) * u, H - 90 - 4 * v["droop"] / 100 * (b - a - d) * u * (1 - u)) for u in (i / 20 for i in range(21))], (220, 170, 20), 4)
        for x in (-60, W + 60):                      # 両側の壁
            Kit.polygon(painter, place, Kit.box(x - 60, 0, x + 60, H * 1.15), (190, 190, 186))
        Kit.polyline(painter, place, [(-150, 0), (W + 150, 0)], (90, 90, 90), 2)
        if v["text"].strip() and not low:
            x = min(xs, key=lambda q: abs(q - W / 2))
            w = max(150.0, 1.3 * d)
            Kit.polygon(painter, place, Kit.box(x - w, H * 0.48 - 65, x + w, H * 0.48 + 65), (250, 250, 250))
            Kit.words(painter, place, m, x, H * 0.48, 2 * w - 20, 90, v["text"].strip(), (200, 30, 35))
        Kit.words(painter, place, m, xs[0] - d / 2 - clear / 2, H * 0.3, clear * 0.9, H * 0.14, f"{clear:.0f}", (30, 90, 170))


class Tool_MakeBollard:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "bollard.png"), "MenuText": "乗り入れ禁止ポールを作る",
                "ToolTip": "車の進入を防ぐポールを、道の幅に合わせて等間隔に並べます。固定式・差し込み式・上下式・石の柱・くさり付きの5種類。車いすが通れるか、車が入れないかも確かめます"}

    def Activated(self):
        Road.make(t("乗り入れ禁止ポールを作る", "Bollards"), "Bollard", build, BollardDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeBollard", Tool_MakeBollard())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakePipeReducer.py
"""レデューサー（片落管）。太い管から細い管へつなぐ。同心と偏心"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
import Core.PipeKit as Pipe
import Core.PipeTable as Table
from Core.MakeKit import t, vec
from Core.PipeKit import FLANGE, PLAIN, SOCKET

SAME, LOW, HIGH = range(3)
STEPS = 12


def ends(v):
    od, thick = Table.pipe(v["kind"], v["small"], True)
    return Pipe.End(v["kind"], v["dn"], v["od"], v["t"], v["big_end"], v["name"]), Pipe.End(v["kind"], v["small"], od, thick, v["small_end"], v["name"])


def legs(v, one, two):
    """両端のまっすぐな長さと、つなぐ部分の長さ"""
    a, b = max(one.least(), v["long"] * 0.08), max(two.least(), v["long"] * 0.08)
    return a, b, max(v["long"] - a - b, (one.od - two.od) * 0.6, 8.0)


def shift(v, one, two):
    """細いほうの中心のずれ（上が +）"""
    return {SAME: 0.0, LOW: -1.0, HIGH: 1.0}[v["form"]] * (one.od - two.od) / 2


def curve(a, b):
    """a から b へ、なめらかに変わる値の並び"""
    return [a + (b - a) * (0.5 - 0.5 * math.cos(math.pi * i / STEPS)) for i in range(STEPS + 1)]


def horn(r1, r2, z0, long_, side):
    """太さ r1 から r2 へ変わる、中まで詰まった形。side = 中心のずれ"""
    rs, zs = curve(r1, r2), [z0 + long_ * i / STEPS for i in range(STEPS + 1)]
    if not side:
        return Lathe.turned([("line", (0, zs[0])), ("line", (rs[0], zs[0])), ("curve", list(zip(rs[1:], zs[1:]))), ("line", (0, zs[-1]))])
    return Part.makeLoft([Part.Wire([Part.makeCircle(r, vec(0, d, z))]) for r, d, z in zip(rs, curve(0.0, side), zs)], True, False)


def swept(r1, r2, t1, t2, mid, side):
    """中心のずれる部分の、中空の形。z = 0 から mid まで。体積を、高さごとの輪の面積の合計とくらべて確かめる"""
    want = sum(math.pi * (a * a - b * b) for a, b in zip(curve(r1, r2), curve(r1 - t1, r2 - t2)))
    want = (want - math.pi * (r1 ** 2 - (r1 - t1) ** 2 + r2 ** 2 - (r2 - t2) ** 2) / 2) * mid / STEPS
    for plain in (False, True):                      # なめらかな面でだめなら、平らな円すいの面で作る
        try:
            if plain:
                out, hole = (Part.makeLoft([Part.Wire([Part.makeCircle(r, vec(0, d, z))]) for r, d, z in ((a, 0, 0), (b, side, mid))], True, True) for a, b in ((r1, r2), (r1 - t1, r2 - t2)))
            else:
                out, hole = horn(r1, r2, 0, mid, side), horn(r1 - t1, r2 - t2, 0, mid, side)
            made = out.cut(hole)
            if made.isValid() and len(made.Solids) == 1 and abs(made.Volume / want - 1) < (0.15 if plain else 0.03):
                return made
        except Exception:
            continue
    raise ValueError(t("形をつなげませんでした。寸法を少し変えてみてください。", "The shape could not be created. Try slightly different dimensions."))


def build(v, step=None):
    one, two = ends(v)
    a, b, mid = legs(v, one, two)
    side, L = shift(v, one, two), a + b + mid
    r1, r2 = one.od / 2, two.od / 2
    # 太いほうの端が z = 0、細いほうの端が z = L
    first, last = Pipe.placed([one.body(a)], vec(0, 0, 0), vec(0, 0, -1))[0], Pipe.placed([two.body(b)], vec(0, side, L), vec(0, 0, 1))[0]
    tool1, tool2 = Pipe.placed(one.tools(), vec(0, 0, 0), vec(0, 0, -1)), Pipe.placed(two.tools(), vec(0, side, L), vec(0, 0, 1))
    # 3つの部分を、それぞれ中空にしてからつなぐ。一度に抜くと、なめらかにつながる面どうしで計算が崩れる
    first = Kit.carve(first, [Part.makeCylinder(r1 - one.t, a + 20, vec(0, 0, -10))] + tool1)
    last = Kit.carve(last, [Part.makeCylinder(r2 - two.t, b + 20, vec(0, side, L - b - 10))] + tool2)
    shape = Kit.join(first, [swept(r1, r2, one.t, two.t, mid, side).translated(vec(0, 0, a)), last])
    shape.rotate(vec(0, 0, 0), vec(1, 1, 1), 120)    # z を x に、y を z にする（流れが x の向き、ずれが上下）
    return [("Pipe_Reducer", f"{form_names()[v['form']]} {Pipe.unit(v['dn'], v['kind'])}×{v['small']}", shape, Pipe.color_of(v["kind"]))]


def form_names():
    return [t("同心レデューサー", "Concentric reducer"), t("偏心レデューサー（下をそろえる）", "Eccentric reducer (flat bottom)"), t("偏心レデューサー（上をそろえる）", "Eccentric reducer (flat top)")]


class ReducerDialog(Pipe.PipeDialog):
    PICTURE = (420, 300)
    DN0 = 150

    def __init__(self, parent=None):
        super(ReducerDialog, self).__init__(t("レデューサーを作る", "Pipe Reducer"), parent)

    def sizes(self):
        return Table.sizes(self.kind())[1:]          # いちばん細い管より細い物はない

    def before(self):
        self.combo_small = self.combo(t("細いほうの呼び径:", "Small end size:"), ["100A"])
        self.combo_form = self.combo(t("形:", "Shape:"), form_names())

    def fields(self):
        self.combo_big = self.combo(t("太いほうの端:", "Large end:"), Pipe.end_names())
        self.combo_end = self.combo(t("細いほうの端:", "Small end:"), Pipe.end_names())
        self.spin_long = self.spin(t("長さ（端から端）:", "Length (end to end):"), 140, 15, 5000, 5, decimals=1)
        for box in (self.combo_small, self.combo_big, self.combo_end):
            box.currentIndexChanged.connect(lambda *_a: self.hold(self.lengths))

    def pick_kind(self, *_args):
        super(ReducerDialog, self).pick_kind()
        group = Table.group(self.kind())
        form = FLANGE if group == Table.IRONS else SOCKET if group == Table.PLASTIC else PLAIN
        self.combo_big.setCurrentIndex(form)
        self.combo_end.setCurrentIndex(form)

    def rows(self):
        return [d for d in Table.sizes(self.kind()) if d < self.dn()]

    def small(self):
        rows = self.rows()
        return rows[min(max(self.combo_small.currentIndex(), 0), len(rows) - 1)]

    def fill(self):
        rows = self.rows()
        self.relist(self.combo_small, rows, [Pipe.unit(d, self.kind()) for d in rows], rows[-2] if len(rows) > 2 else rows[-1])
        self.lengths()

    def lengths(self):
        v = self.raw()
        long_, _sure = Table.reducer(v["kind"], v["dn"], v["small"])
        v["long"] = long_
        try:
            self.spin_long.setValue(round(sum(legs(v, *ends(v))), 1))
        except ValueError:
            self.spin_long.setValue(long_)

    def raw(self):
        v = self.base()
        v.update({"small": self.small(), "form": self.combo_form.currentIndex(), "big_end": self.combo_big.currentIndex(), "small_end": self.combo_end.currentIndex()})
        return v

    def values(self):
        v = self.raw()
        v["long"] = self.spin_long.value()
        return v

    def status(self):
        v = self.values()
        try:
            one, two = ends(v)
        except ValueError:
            return [], [Pipe.no_flange()], False
        a, b, mid = legs(v, one, two)
        L = a + b + mid
        area1, area2 = Pipe.ring_area(one.od, one.t), Pipe.ring_area(two.od, two.t)
        volume = area1 * a + area2 * b + (area1 + area2) / 2 * math.hypot(mid, (one.od - two.od) / 2) + one.extra() + two.extra()
        self.weight = Pipe.mass(v["kind"], volume)
        lines = ["<b>" + self.heading_line(v) + f" × {v['small']}</b>", t(f"長さ {L:g} mm", f"Length {L:g} mm"), t(f"細いほう 外径 {two.od:g}・厚さ {two.t:g} mm", f"Small end: outside {two.od:g}, wall {two.t:g} mm")]
        if v["form"] != SAME:
            lines.append(t(f"中心のずれ {abs(shift(v, one, two)):.1f} mm", f"Offset of centers {abs(shift(v, one, two)):.1f} mm"))
        lines.append(t(f"重さ 約 {self.weight:,.3g} kg", f"About {self.weight:,.3g} kg"))
        table, sure = Table.reducer(v["kind"], v["dn"], v["small"])
        notes = [Pipe.table_note()] if sure and abs(L - table) < 0.1 else [Pipe.guide_note()]
        if v["form"] == LOW:
            notes.append(t("水を抜きやすい向きです（ポンプの吸込み側では、上をそろえて空気だまりを防ぎます）。", "Easy to drain. On a pump suction line, use a flat top to avoid trapped air."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        try:
            one, two = ends(v)
        except ValueError:
            return
        a, b, mid = legs(v, one, two)
        side, L = shift(v, one, two), a + b + mid
        R = max(one.od, one.bell, one.face[0] if one.face else 0) / 2
        place, k = Kit.fit([(0, -R), (L, R)], width, height, 20)
        tone = Pipe.tone(v["kind"])
        rs, ds = curve(one.od / 2, two.od / 2), curve(0.0, side)
        xs = [a + mid * i / STEPS for i in range(STEPS + 1)]
        Kit.polygon(painter, place, [(x, d + r) for x, r, d in zip(xs, rs, ds)] + [(x, d - r) for x, r, d in reversed(list(zip(xs, rs, ds)))], tone)
        Kit.polygon(painter, place, Pipe.leg(one, a, (a, 0), math.pi), tone)
        Kit.polygon(painter, place, Pipe.leg(two, b, (L - b, side), 0.0), tone)
        Kit.polyline(painter, place, [(0, 0), (a, 0)] + list(zip(xs, ds)) + [(L, side)], (200, 60, 50))
        Kit.words(painter, place, k, L * 0.45, one.od * 0.2, L * 0.6, 17 / k, f"L = {L:g}")


class Tool_MakePipeReducer:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pipe_reducer.png"), "MenuText": "レデューサーを作る",
                "ToolTip": "太い管から細い管へつなぐレデューサー（片落管）を作ります。同心と、上か下をそろえた偏心があり、端は、切ったまま・フランジ・受口から選べます"}

    def Activated(self):
        Pipe.make(t("レデューサーを作る", "Pipe Reducer"), "PipeReducer", build, ReducerDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakePipeReducer", Tool_MakePipeReducer())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeAnchor.py
"""コンクリートアンカー。コンクリートの面が z = 0、埋まる側が下（-z）"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Core.PipeKit import finish

PIN, DROP, WEDGE, RESIN, LHOOK, JHOOK, HEADED = range(7)
SIZES = (6, 8, 10, 12, 16, 20, 24)
# 種類ごとに、ねじの太さから (穴の直径, 埋め込み深さ, 取り付けられる物の厚さのめやす)
DRILL = {PIN: (6.4, 8.5, 10.5, 12.7, 17, 21.5, 25), DROP: (8.5, 10.5, 12.7, 16, 20, 25, 30), WEDGE: (6.5, 8.5, 10.5, 12.5, 16.5, 20.5, 24.5), RESIN: (8, 10, 12, 14.5, 18, 24, 28)}
DEPTH = {PIN: (30, 35, 40, 50, 70, 90, 110), DROP: (25, 30, 40, 50, 60, 80, 95), WEDGE: (35, 45, 55, 70, 85, 105, 125), RESIN: (60, 80, 90, 100, 130, 200, 230)}
ZINC, DARK, RESIN_COLOR, CONCRETE, PLATE = (0.80, 0.80, 0.74), (0.55, 0.58, 0.62), (0.55, 0.72, 0.62), (0.74, 0.74, 0.71), (0.45, 0.58, 0.72)


def kind_names():
    return [t("芯棒打込み式（オールアンカー）", "Pin-drive anchor"), t("めねじ・打込み式（グリップアンカー）", "Drop-in anchor (female thread)"), t("締付け式（ウェッジアンカー）", "Wedge anchor"), t("接着系（ケミカルアンカー）", "Adhesive anchor (resin)"),
            t("先に埋めるL形アンカーボルト", "Cast-in L bolt"), t("先に埋めるJ形アンカーボルト", "Cast-in J bolt"), t("先に埋める頭付き・定着板付き", "Cast-in bolt with an end plate")]


def usual(kind, d):
    i = SIZES.index(d)
    if kind in DRILL:
        return float(DRILL[kind][i]), float(DEPTH[kind][i])
    return float(d), 20.0 * d if kind != HEADED else 12.0 * d


def six(w, high, z):
    r = w / math.sqrt(3)
    return Kit.plate([(r * math.cos(math.pi * i / 3), r * math.sin(math.pi * i / 3)) for i in range(6)], high, z)


def turned(*points):
    return Lathe.turned([("line", p) for p in points])


def nut(d, z):
    return six(1.5 * d + 1, 0.8 * d, z).cut(Part.makeCylinder(d / 2 + 0.02, d + 2, vec(0, 0, z - 1)))


def washer(d, z):
    return Part.makeCylinder(1.1 * d + 1, 0.15 * d + 0.5, vec(0, 0, z)).cut(Part.makeCylinder(d / 2 + 0.25, d, vec(0, 0, z - 1)))


def bent(d, deep, kind):
    """先を曲げた棒。下の端が z = -deep"""
    r, q = d / 2, 2.0 * d                            # 曲がりの半径（棒の中心）
    z = -deep + r                                    # 横へ伸びる部分の中心の高さ
    ring = Part.Face(Part.Wire([Part.makeCircle(r, vec(0, 0, z + q), vec(0, 0, 1))]))
    turn = 90 if kind == LHOOK else 180
    hook = ring.revolve(vec(q, 0, z + q), vec(0, 1, 0), -turn)
    if hook.Volume < 0:
        hook.reverse()
    tail = Part.makeCylinder(r, 3 * d, vec(q, 0, z), vec(1, 0, 0)) if kind == LHOOK else Part.makeCylinder(r, 4 * d, vec(2 * q, 0, z + q), vec(0, 0, 1))
    return hook, tail, z + q


def anchor(p):
    """1本分: [(名前, 表示名, 形, 色), ...]"""
    k, d, h, deep, item = p["kind"], float(p["d"]), p["drill"] / 2, p["deep"], p["item"]
    r, out = d / 2, []
    grip = item + (0.15 * d + 0.5) + 0.8 * d + 0.35 * d                              # 面から上へ出る長さ

    def _add(part, label, shape, color=ZINC):
        out.append((part, label, shape, color))
    body = t("本体", "Body")
    if k == PIN:                                     # 中心の棒を打つと、先の割れ目が広がる
        slit = [Part.makeBox(3 * d, 0.12 * d + 0.3, 0.42 * deep, vec(-1.5 * d, -0.06 * d - 0.15, -deep - 0.5)), Part.makeBox(0.12 * d + 0.3, 3 * d, 0.42 * deep, vec(-0.06 * d - 0.15, -1.5 * d, -deep - 0.5))]
        core = 0.27 * d
        shell = turned((0, -deep), (0.92 * r, -deep), (r, -deep + 0.1 * d), (r, grip), (0, grip))
        _add("Anchor_Body", body, Kit.carve(shell, slit + [Part.makeCylinder(core + 0.05, deep + grip + 2, vec(0, 0, -deep - 1))]))
        _add("Anchor_Pin", t("芯棒（打ち込んだところ）", "Pin (driven in)"), turned((0, -deep + 0.05 * d), (0.5 * core, -deep + 0.05 * d), (core, -deep + 0.5 * d), (core, grip), (1.5 * core, grip), (1.5 * core, grip + 0.1 * d), (0, grip + 0.1 * d)), DARK)
    elif k == DROP:
        slit = [Part.makeBox(4 * h, 0.1 * d + 0.3, 0.4 * deep, vec(-2 * h, -0.05 * d - 0.15, -deep - 0.5)), Part.makeBox(0.1 * d + 0.3, 4 * h, 0.4 * deep, vec(-0.05 * d - 0.15, -2 * h, -deep - 0.5))]
        q = h - 0.15
        hole = turned((0, 1), (r, 1), (r, -0.55 * deep), (0.78 * r, -0.6 * deep), (0.5 * r, -deep - 1), (0, -deep - 1))
        _add("Anchor_Body", body, Kit.carve(turned((0, -deep), (q, -deep), (q, 0), (0, 0)), [hole] + slit))
        _add("Anchor_Pin", t("コーン（奥で広げるくさび）", "Expansion cone"), turned((0, -deep + 0.03 * deep), (0.47 * r, -0.97 * deep), (0.66 * r, -0.72 * deep), (0, -0.72 * deep)), DARK)
        if item > 0:
            long_ = item + 0.15 * d + 0.5
            _add("Anchor_Bolt", t("ボルト", "Bolt"), Kit.join(six(1.5 * d + 1, 0.65 * d, long_), [Part.makeCylinder(0.985 * r, long_ + 0.45 * deep + 0.1, vec(0, 0, -0.45 * deep))]), DARK)
    elif k == WEDGE:                                 # 先の円すいが、締めるときに、薄い筒を広げる
        q = 0.80 * r
        stem = turned((0, -deep), (0.93 * r, -deep), (0.93 * r, -deep + 0.45 * d), (q, -deep + 1.3 * d), (q, -deep + 2.6 * d), (r, -deep + 2.6 * d + 0.2 * d), (r, grip), (0, grip))
        clip = turned((q + 0.05, -deep + 1.32 * d), (h - 0.1, -deep + 1.32 * d), (r + 0.02, -deep + 2.55 * d), (q + 0.05, -deep + 2.55 * d))
        _add("Anchor_Body", body, stem)
        _add("Anchor_Pin", t("広がるクリップ", "Expansion clip"), Kit.carve(clip, [Part.makeBox(2 * d, 0.2 * d, 2 * d, vec(0, -0.1 * d, -deep + 1.0 * d))]), DARK)
    elif k == RESIN:                                 # 先を斜めに切った全ねじ
        _add("Anchor_Body", t("全ねじボルト", "Threaded rod"), Kit.carve(Part.makeCylinder(r, deep + grip, vec(0, 0, -deep)), [wedge_cut(d, deep)]))
        _add("Anchor_Resin", t("接着剤", "Resin"), Kit.carve(Part.makeCylinder(h, deep + 2, vec(0, 0, -deep - 2)), [Part.makeCylinder(r, deep + 1, vec(0, 0, -deep))]), RESIN_COLOR)
    else:
        if k == HEADED:
            w = 3.2 * d
            parts = [Part.makeCylinder(r, deep + grip, vec(0, 0, -deep)), Part.makeBox(w, w, 0.5 * d, vec(-w / 2, -w / 2, -deep + 0.8 * d)), six(1.5 * d + 1, 0.8 * d, -deep)]
            _add("Anchor_Body", body, Kit.join(parts[0], parts[1:]))
        else:
            hook, tail, z = bent(d, deep, k)
            _add("Anchor_Body", body, Kit.join(Part.makeCylinder(r, grip - z, vec(0, 0, z)), [hook, tail]))
    if k != DROP:
        _add("Anchor_Nut", t("ナットと座金", "Nut and washer"), Part.makeCompound([nut(d, item + 0.15 * d + 0.5), washer(d, item)]), DARK)
    return out


def wedge_cut(d, deep):
    """全ねじの先を、45度に切り落とす形"""
    ring = [vec(-d / 2 - 1, -d, -deep - 1), vec(d, -d, -deep - 1), vec(d, -d, -deep + 1.5 * d)]
    return Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, 2 * d, 0))


def spots(p):
    return [((i - (p["nx"] - 1) / 2) * p["pitch"], (j - (p["ny"] - 1) / 2) * p["pitch"]) for i in range(p["nx"]) for j in range(p["ny"])]


def reach(p):
    """中心から、いちばん遠い所までの横の長さ（曲げた先）"""
    d = p["d"]
    return {LHOOK: 5 * d, JHOOK: 4.5 * d, HEADED: 1.6 * d}.get(p["kind"], p["drill"] / 2)


def build(v, step=None):
    p = dict(v)
    rows = anchor(p)
    name = kind_names()[p["kind"]].split("（")[0].split(" (")[0] + f" M{p['d']}"
    out = [(a, f"{name} {b}", s.translated(vec(x, y, 0)), c) for x, y in spots(p) for a, b, s, c in rows]
    edge = max(1.5 * p["deep"], 60.0)
    wide, far = (p["nx"] - 1) * p["pitch"], (p["ny"] - 1) * p["pitch"]
    if p["block"]:
        high = p["deep"] * 1.4 + 20
        box = Part.makeBox(wide + 2 * edge, far + 2 * edge, high, vec(-wide / 2 - edge, -far / 2 - edge, -high))
        if p["kind"] in DRILL:
            hole = Part.makeCylinder(p["drill"] / 2, p["deep"] + (2.0 if p["kind"] == RESIN else 5.0) + 1, vec(0, 0, -p["deep"] - (2.0 if p["kind"] == RESIN else 5.0)))
        else:
            hole = Kit.join(rows[0][2], [Part.makeCylinder(p["d"] / 2 + 0.01, 2, vec(0, 0, -1))])
        box = Kit.carve(box, [hole.translated(vec(x, y, 0)) for x, y in spots(p)])
        out.append(("Anchor_Concrete", t("コンクリート", "Concrete"), box, CONCRETE, 70))
    if p["item"] > 0:
        e = 3.0 * p["d"]
        plate = Part.makeBox(wide + 2 * e, far + 2 * e, p["item"], vec(-wide / 2 - e, -far / 2 - e, 0))
        out.append(("Anchor_Plate", t("取り付ける物", "Fixture"), Kit.carve(plate, [Part.makeCylinder(p["d"] / 2 + 1, p["item"] + 2, vec(x, y, -1)) for x, y in spots(p)]), PLATE, 40))
    return finish(out, p["scale"])


def cone(p, fc):
    """コンクリートがすり鉢の形にこわれる力（kN）。0.31 √Fc × 投影面積（日本建築学会の式）"""
    d = {HEADED: 3.2 * p["d"]}.get(p["kind"], p["drill"] if p["kind"] in DRILL else p["d"])
    return 0.31 * math.sqrt(fc) * math.pi * p["deep"] * (p["deep"] + d) / 1000


class AnchorDialog(Kit.KitDialog):
    PICTURE = (400, 400)

    def __init__(self, parent=None):
        super(AnchorDialog, self).__init__(t("コンクリートアンカーを作る", "Concrete Anchors"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), kind_names())
        self.combo_size = self.combo(t("ねじの太さ:", "Thread size:"), [f"M{d}" for d in SIZES], 3)
        self.spin_deep = self.spin(t("コンクリートに埋まる長さ:", "Embedded length:"), 50, 15, 2000, 5)
        self.spin_drill = self.spin(t("あける穴の直径:", "Drill diameter:"), 12.7, 4, 80, 0.5)
        self.spin_item = self.spin(t("取り付ける物の厚さ（0 = なし）:", "Fixture thickness (0 = none):"), 9, 0, 300, 1)
        self.spin_fc = self.spin(t("コンクリートの強さ Fc:", "Concrete strength Fc:"), 21, 15, 60, 3, " N/mm²", 0)
        self.spin_nx = self.whole(t("横の数:", "Number across:"), 1, 1, 10)
        self.spin_ny = self.whole(t("縦の数:", "Number down:"), 1, 1, 10)
        self.spin_pitch = self.spin(t("間隔:", "Spacing:"), 200, 30, 5000, 50)
        self.chk_block = self.check(t("まわりのコンクリートも作る（すき通る）", "Also make the concrete around it (see-through)"), True)
        self.combo_scale = self.combo(t("図面の単位:", "Drawing unit:"), [t("1 = 1 mm", "1 = 1 mm"), t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        for box in (self.combo_kind, self.combo_size):
            box.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        drill, deep = usual(self.combo_kind.currentIndex(), SIZES[self.combo_size.currentIndex()])
        was, self._ready = self._ready, False
        self.spin_drill.setValue(drill)
        self.spin_deep.setValue(deep)
        self._ready = was
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "d": SIZES[self.combo_size.currentIndex()], "deep": self.spin_deep.value(), "drill": self.spin_drill.value(), "item": self.spin_item.value(), "nx": self.spin_nx.value(), "ny": self.spin_ny.value(), "pitch": self.spin_pitch.value(),
                "block": self.chk_block.isChecked(), "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0}

    def status(self):
        v = self.values()
        k, d = v["kind"], v["d"]
        self.spin_drill.setEnabled(k in DRILL)
        good, notes = True, []
        if k in DRILL and v["drill"] < d + (1.5 if k in (DROP, RESIN) else 0.3) or k == DROP and v["drill"] < 1.25 * d or k in DRILL and v["drill"] > 2.2 * d + 4:
            notes.append(t("穴の直径が、ねじの太さに合いません。", "The drill diameter does not suit the thread."))
            good = False
        if v["deep"] < {DROP: 2.2, WEDGE: 4.0, LHOOK: 8.0, JHOOK: 8.0, HEADED: 4.0}.get(k, 3.0) * d:
            notes.append(t("埋まる長さが短すぎます。", "The embedded length is too short."))
            good = False
        if v["nx"] * v["ny"] > 1 and v["pitch"] < 2 * reach(v) + 4 * d:
            notes.append(t("間隔がせますぎます。", "The spacing is too small."))
            good = False
        pull = cone(v, self.spin_fc.value())
        lines = ["<b>" + t(f"M{d}、埋まる長さ {v['deep']:g} mm、{v['nx'] * v['ny']} 本", f"M{d}, embedded {v['deep']:g} mm, {v['nx'] * v['ny']} pcs") + "</b>"]
        if k in DRILL:
            lines.append(t(f"穴: 直径 {v['drill']:g} mm、深さ {v['deep'] + (2 if k == RESIN else 5):g} mm。穴の中の粉を、ブラシとブロワーで取ってから入れます。", f"Hole: {v['drill']:g} mm, {v['deep'] + (2 if k == RESIN else 5):g} mm deep. Brush and blow out the dust first."))
        else:
            lines.append(t("コンクリートを打つ前に、型板で位置を決めて、固定しておきます。", "Set it with a template before the concrete is poured."))
        if k not in (LHOOK, JHOOK):
            lines.append(t(f"コンクリートがすり鉢の形にこわれる力: 約 {pull:.1f} kN（長い間かける力は、その 1/3 の {pull / 3:.1f} kN がめやす）", f"Concrete cone failure: about {pull:.1f} kN (use about 1/3, {pull / 3:.1f} kN, for long-term loads)"))
            if v["nx"] * v["ny"] > 1 and v["pitch"] < 2 * v["deep"] + v["drill"]:
                notes.append(t("間隔がせまいので、すり鉢の形が重なり、上の力より弱くなります。", "The cones overlap at this spacing, so the strength is lower than shown."))
        if k == RESIN:
            notes.append(t("天井につるす物には、接着系を使わないでください（火事の熱や、長い間の力で抜けることがあります）。", "Do not use adhesive anchors for hanging loads from a ceiling. Heat or long-term load can pull them out."))
        notes.append(t("寸法は、よくある品のめやすです。アンカーの鋼材・付着・端の近さの強さは計算していません。使うときは、メーカーの表と、設計者の指示に従ってください。", "Sizes are typical guides. Steel, bond and edge strength are not calculated. Follow the maker's tables and the designer's instructions."))
        return lines, notes, good

    def paint(self, painter, width, height):
        v = self.values()
        k, d, h, deep, item = v["kind"], float(v["d"]), v["drill"] / 2, v["deep"], v["item"]
        r = d / 2
        grip = item + 1.3 * d + 0.5
        side = max(2.6 * d, 0.34 * (deep + grip), reach(v) + d)
        place, _k = Kit.fit([(-side, -deep * 1.08), (side, grip + 0.2 * d)], width, height, 12)
        zinc, dark, tone = (212, 210, 190), (128, 134, 142), (226, 226, 222)
        Kit.polygon(painter, place, Kit.box(-3 * side, -deep * 1.3, 3 * side, 0), tone, None)
        if item:
            for s in (-1, 1):
                Kit.polygon(painter, place, Kit.box(s * (r + 1), 0, s * 3 * d, item), (150, 176, 206))
        if k in DRILL:
            Kit.polygon(painter, place, Kit.box(-h, -deep - (2 if k == RESIN else 5), h, 0), (170, 205, 186) if k == RESIN else (250, 250, 250))
        if k == DROP:
            Kit.polygon(painter, place, Kit.box(-h + 0.15, -deep, h - 0.15, 0), zinc)
            Kit.polygon(painter, place, Kit.box(-r, -0.55 * deep, r, 0), (250, 250, 250))
            Kit.polygon(painter, place, [(-0.47 * r, -0.97 * deep), (0.47 * r, -0.97 * deep), (0.66 * r, -0.72 * deep), (-0.66 * r, -0.72 * deep)], dark)
            if item:
                Kit.polygon(painter, place, Kit.box(-r, -0.45 * deep, r, item + 0.15 * d), dark)
                Kit.polygon(painter, place, Kit.box(-0.85 * d, item + 0.15 * d, 0.85 * d, item + 0.8 * d), dark)
        elif k in (LHOOK, JHOOK):
            q = 2 * d
            z = -deep + r + q
            n = 12
            end = math.pi / 2 if k == LHOOK else math.pi
            mid = [(0, grip), (0, z)] + [(q - q * math.cos(a), z - q * math.sin(a)) for a in (end * i / n for i in range(1, n + 1))] + ([(q + 3 * d, z - q)] if k == LHOOK else [(2 * q, z + 4 * d)])
            Kit.polygon(painter, place, Kit.ribbon(mid, d), zinc)
        else:
            q = 0.8 * r
            shape = {PIN: [(0.92 * r, -deep), (r, -deep + 0.1 * d), (r, grip)], WEDGE: [(0.93 * r, -deep), (0.93 * r, -deep + 0.45 * d), (q, -deep + 1.3 * d), (q, -deep + 2.6 * d), (r, -deep + 2.8 * d), (r, grip)]}.get(k, [(r, -deep), (r, grip)])
            Kit.polygon(painter, place, shape + [(-x, z) for x, z in shape[::-1]], zinc)
            if k == PIN:
                Kit.polygon(painter, place, Kit.box(-0.27 * d, -deep + 0.1 * d, 0.27 * d, grip + 0.1 * d), dark)
            if k == WEDGE:
                for s in (-1, 1):
                    Kit.polygon(painter, place, [(s * q, -deep + 1.32 * d), (s * h, -deep + 1.32 * d), (s * r, -deep + 2.55 * d), (s * q, -deep + 2.55 * d)], dark)
            if k == HEADED:
                Kit.polygon(painter, place, Kit.box(-1.6 * d, -deep + 0.8 * d, 1.6 * d, -deep + 1.3 * d), dark)
                Kit.polygon(painter, place, Kit.box(-0.85 * d, -deep, 0.85 * d, -deep + 0.8 * d), dark)
        if k != DROP:
            Kit.polygon(painter, place, Kit.box(-1.1 * d - 1, item, 1.1 * d + 1, item + 0.15 * d + 0.5), dark)
            Kit.polygon(painter, place, Kit.box(-0.85 * d, item + 0.15 * d + 0.5, 0.85 * d, item + 0.95 * d + 0.5), dark)
        Kit.polyline(painter, place, [(-3 * side, 0), (3 * side, 0)], (90, 90, 90), 2)


class Tool_MakeAnchor:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "concrete_anchor.png"), "MenuText": "コンクリートアンカーを作る",
                "ToolTip": "コンクリートに物を止めるアンカーを作ります。あと施工の芯棒打込み式・めねじ・ウェッジ・接着系と、先に埋めるL形・J形・定着板付きの7種類です。穴の直径と深さ、コンクリートがこわれる力のめやすも出ます"}

    def Activated(self):
        dlg = AnchorDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("コンクリートアンカーを作る", "Concrete Anchors"), "Anchor", lambda step: build(v, step), checked=True)


FreeCADGui.addCommand("Construction_MakeAnchor", Tool_MakeAnchor())

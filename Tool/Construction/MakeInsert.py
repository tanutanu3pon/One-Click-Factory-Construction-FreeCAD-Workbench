# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeInsert.py
"""コンクリートに埋め込む、めねじの金物（インサート）。コンクリートの面が z = 0、埋まる側が上"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Core.PipeKit import finish

FORM, DECK, FOAM, CERAMIC, SKIRT, ROD = range(6)
SCREWS = {"M6": 6.0, "M8": 8.0, "W3/8": 9.525, "M10": 10.0, "W1/2": 12.7, "M12": 12.0, "W5/8": 15.875, "M16": 16.0, "M20": 20.0, "M24": 24.0}
# セラミックス製: (ねじ, かぶり): (全長, ねじ部の外径, かぶり部の外径, かぶり部の内径)
CERAMICS = {("M12", 35): (60, 26, 28, 16), ("M12", 50): (75, 26, 28, 16), ("M12", 70): (95, 26, 28, 16), ("M16", 35): (70, 34, 32, 18), ("M16", 50): (85, 34, 32, 18), ("M16", 70): (107, 34, 32, 18)}
METAL, PLASTIC, CERA, STEEL, CONCRETE, INSULATION = (0.80, 0.76, 0.58), (0.92, 0.45, 0.25), (0.95, 0.93, 0.88), (0.66, 0.69, 0.73), (0.74, 0.74, 0.71), (0.96, 0.90, 0.66)


def kind_names():
    return [t("型枠用（くぎで止める）", "For formwork (nailed)"), t("デッキプレート用（穴に打ち込む）", "For steel deck (snap-in)"), t("断熱材用（断熱材を打ち込むとき）", "For insulated formwork"),
            t("セラミックス製（さびない。トンネル・橋）", "Ceramic (rust-free, for tunnels and bridges)"), t("スカート形（製品のつり上げ・つなぎ）", "Skirted (precast lifting and joints)"), t("アンカー筋付き（長ナット＋鉄筋）", "With anchor bar (long nut and rebar)")]


def usual(kind, screw):
    """種類とねじから、よくある寸法: 埋め込み・胴の外径・ねじの深さ・つばの径"""
    d = SCREWS[screw]
    if kind == CERAMIC:
        long_, a, b, _c = CERAMICS[("M16" if d > 14 else "M12", 35)]
        return float(long_), float(max(a, b)), 25.0 if d < 14 else 35.0, 0.0
    if kind == SKIRT:
        return max(30.0, 3.1 * d), 1.45 * d + 1, 1.6 * d, 2.1 * d
    if kind == ROD:
        return 15 * d, 1.5 * d, 2.0 * d, 0.0
    return 4.2 * d, 1.35 * d + 2, 1.7 * d, 2.6 * d + 8


def plan(v):
    p = dict(v)
    p["d"] = SCREWS[v["screw"]]
    p["r"] = p["d"] / 2
    p["base"] = v["foam"] if v["kind"] == FOAM else 0.0                              # 金物が始まる高さ
    p["R"] = max(v["body"] / 2, p["r"] + 1.0)
    p["head"] = max(1.45 * p["R"], p["R"] + 2.5)     # 抜け止めの頭
    p["H"] = p["base"] + v["long"]                   # いちばん奥
    p["hole"] = min(v["thread"], v["long"] - 3)
    return p


def outside(p):
    """金物の外側の輪郭 [(半径, 高さ), ...]。下から上へ"""
    R, H, z, k = p["R"], p["H"], p["base"], p["kind"]
    if k == CERAMIC:
        out, n = [(R, 0), (R, p["cover"])], max(3, int((H - p["cover"]) / 7))
        for i in range(n):                           # 抜け止めのみぞ
            a = p["cover"] + (H - p["cover"]) * i / n
            b = (H - p["cover"]) / n
            out += [(R * 0.90, a + 0.15 * b), (R * 0.90, a + 0.35 * b), (R * 0.985, a + 0.5 * b), (R * 0.985, a + b)]
        return out
    if k == SKIRT:
        s = 0.34 * p["long"]
        return [(p["flange"] / 2, z), (p["flange"] / 2, z + 1.5), (R, z + 1.5 + p["flange"] / 2 - R), (R, H - s), (1.45 * R, H)]
    if k == ROD:
        return [(R, z), (R, z + 3 * p["d"])]
    head = min(0.22 * p["long"], p["head"] - R + 3)
    return [(R, z), (R, H - head - (p["head"] - R)), (p["head"], H - head), (p["head"], H)]


def metal(p):
    k, r = p["kind"], p["r"]
    side = outside(p)
    if k == ROD:
        nut = Kit.plate([(1.06 * p["R"] * math.cos(math.pi * i / 3), 1.06 * p["R"] * math.sin(math.pi * i / 3)) for i in range(6)], side[-1][1])
        nut = Kit.carve(nut, [Part.makeCylinder(r, 2.0 * p["d"] + 1, vec(0, 0, -1))])
        bar, H = 0.475 * p["d"], p["H"]              # 先を直角に曲げた鉄筋
        ring = Part.Face(Part.Wire([Part.makeCircle(bar, vec(3 * bar, 0, H - bar), vec(1, 0, 0))]))
        bend = ring.revolve(vec(3 * bar, 0, H - 4 * bar), vec(0, 1, 0), -90)
        if bend.Volume < 0:
            bend.reverse()
        return Kit.join(nut, [Part.makeCylinder(bar, H - 4 * bar - 2.2 * p["d"], vec(0, 0, 2.2 * p["d"])), bend, Part.makeCylinder(bar, min(8 * p["d"], 0.5 * p["long"]), vec(3 * bar, 0, H - bar), vec(1, 0, 0))])
    shape = Lathe.turned([("line", (0, side[0][1]))] + [("line", q) for q in side] + [("line", (0, side[-1][1]))])
    if k == CERAMIC:
        c = p["cover"]
        tools = [Lathe.turned([("line", (0, -1)), ("line", (p["clear"], -1)), ("line", (p["clear"], c)), ("line", (r, c)), ("line", (r, p["H"] - 7)), ("line", (0, p["H"] - 7))])]
    elif k == SKIRT:
        s = 0.34 * p["long"]
        room = [("line", (0, p["H"] - 0.8 * s)), ("line", (0.72 * p["R"], p["H"] - 0.8 * s)), ("line", (1.45 * p["R"] - 2.0, p["H"] + 1)), ("line", (0, p["H"] + 1))]
        tools = [Part.makeCylinder(r, min(p["thread"], p["long"] - 0.8 * s - 2) + 1, vec(0, 0, -1)), Lathe.turned(room)]
    else:
        tools = [Part.makeCylinder(r, p["hole"] + 1, vec(0, 0, p["base"] - 1))]
    return Kit.carve(shape, tools)


def extras(p):
    """金物のほかの部品: [(名前, 表示名, 形, 色), ...]"""
    k, r, out = p["kind"], p["r"], []
    F = p["flange"] / 2
    if k == FORM:
        cap = Kit.carve(Part.makeCylinder(F, 2.5), [Part.makeCylinder(p["R"] + 0.01, 4, vec(0, 0, -1))])
        out.append(("Insert_Plastic", t("つば（樹脂）", "Plastic flange"), cap, PLASTIC))
        q = (F + p["R"]) / 2
        nail = Lathe.turned([("line", p_) for p_ in ((0, -14), (0.9, -11), (0.9, 2.5), (2.0, 2.5), (2.0, 3.5), (0, 3.5))])
        out.append(("Insert_Nails", t("くぎ", "Nails"), Part.makeCompound([nail.translated(vec(q * math.cos(a), q * math.sin(a), 0)) for a in (math.pi * 2 * i / 3 for i in range(3))]), STEEL))
    elif k == DECK:
        cap = Kit.carve(Part.makeCylinder(F, 2.5), [Part.makeCylinder(p["R"] + 0.01, 4, vec(0, 0, -1))])
        out.append(("Insert_Plastic", t("つば（デッキにのる）", "Flange (sits on the deck)"), cap, PLASTIC))
        tube = Lathe.turned([("line", (r + 0.4, -32)), ("line", (p["R"] - 1.5, -32)), ("line", (p["R"], -24)), ("line", (p["R"], -12)), ("line", (p["R"] + 1.8, -3)), ("line", (p["R"], -3)), ("line", (p["R"], 0)), ("line", (r + 0.4, 0))])
        out.append(("Insert_Guide", t("つめ付きの案内（デッキの下へ出る）", "Clip sleeve (below the deck)"), tube, PLASTIC))
    elif k == FOAM:
        cap = Kit.carve(Part.makeCylinder(F, 2.5, vec(0, 0, 0)), [Part.makeCylinder(r + 0.4, 4, vec(0, 0, -1))])
        tube = Kit.carve(Part.makeCylinder(p["R"], p["foam"] - 2.5, vec(0, 0, 2.5)), [Part.makeCylinder(r + 0.4, p["foam"] + 2, vec(0, 0, -1))])
        out.append(("Insert_Guide", t("断熱材を通る筒", "Sleeve through the insulation"), Kit.join(cap, [tube]), PLASTIC))
    return out


def spots(p):
    return [((i - (p["nx"] - 1) / 2) * p["pitch"], (j - (p["ny"] - 1) / 2) * p["pitch"]) for i in range(p["nx"]) for j in range(p["ny"])]


def around(p):
    """まわりのコンクリートなど"""
    edge = max(1.6 * p["long"], 60.0)
    wide, deep = (p["nx"] - 1) * p["pitch"] + 2 * edge, (p["ny"] - 1) * p["pitch"] + 2 * edge
    hang = max(8 * p["d"], 0.5 * p["long"]) + 4 * p["d"] if p["kind"] == ROD else 0.0
    thick = max(1.5 * p["long"], 60.0)
    low = p["base"]
    side = outside(p)
    holes = []
    if p["kind"] == ROD:
        holes = [Kit.join(metal(p), [Part.makeCylinder(p["r"] + 0.5, 2.0 * p["d"] + 1, vec(0, 0, -1))])]
    else:
        ring = [("line", (0, low - 1)), ("line", (side[0][0], low - 1))] + [("line", q) for q in side] + [("line", (0, side[-1][1]))]
        holes = [Lathe.turned(ring)]
        if p["kind"] in (FORM, DECK):
            holes.append(Part.makeCylinder(p["flange"] / 2, 3.5, vec(0, 0, -1)))
            if p["kind"] == FORM:
                q = (p["flange"] / 2 + p["R"]) / 2
                holes += [Part.makeCylinder(2.0, 4.5, vec(q * math.cos(a), q * math.sin(a), -1)) for a in (math.pi * 2 * i / 3 for i in range(3))]
        holes = [Kit.join(holes[0], holes[1:])] if len(holes) > 1 else holes
    box = Part.makeBox(wide + hang, deep, low + thick, vec(-wide / 2, -deep / 2, low))
    box = Kit.carve(box, [h.translated(vec(x, y, 0)) for h in holes for x, y in spots(p)])
    out = [("Insert_Concrete", t("コンクリート", "Concrete"), box, CONCRETE, 70)]
    if p["kind"] == FOAM:
        foam = Part.makeBox(wide, deep, low, vec(-wide / 2, -deep / 2, 0))
        cap = Kit.join(Part.makeCylinder(p["flange"] / 2, 3.5, vec(0, 0, -1)), [Part.makeCylinder(p["R"], low + 1, vec(0, 0, 0))])
        out.append(("Insert_Insulation", t("断熱材", "Insulation"), Kit.carve(foam, [cap.translated(vec(x, y, 0)) for x, y in spots(p)]), INSULATION, 50))
    if p["kind"] == DECK:
        deck = Part.makeBox(wide, deep, 1.2, vec(-wide / 2, -deep / 2, -1.2))
        out.append(("Insert_Deck", t("デッキプレート（平らな所）", "Steel deck (flat part)"), Kit.carve(deck, [Part.makeCylinder(p["R"] + 0.6, 4, vec(x, y, -3)) for x, y in spots(p)]), STEEL, 40))
    return out


def build(v, step=None):
    p = plan(v)
    name = f"{kind_names()[p['kind']].split('（')[0].split(' (')[0]} {p['screw']}"
    color = CERA if p["kind"] == CERAMIC else METAL if p["kind"] != ROD else STEEL
    rows = [("Insert_Body", name, metal(p), color)] + extras(p)
    out = []
    for x, y in spots(p):
        out += [(a, b, s.translated(vec(x, y, 0)), c) for a, b, s, c in rows]
    if p["block"]:
        out += around(p)
    return finish(out, p["scale"])


def cone(p, fc):
    """コンクリートがすり鉢の形にこわれる力（kN）。0.31 √Fc × 投影面積（日本建築学会の式）"""
    le = p["long"] + (p["base"] if p["kind"] != FOAM else 0)
    wide = {SKIRT: 2 * 1.45 * p["R"], CERAMIC: 2 * p["R"], ROD: 2 * p["R"]}.get(p["kind"], 2 * p["head"])
    return 0.31 * math.sqrt(fc) * math.pi * le * (le + wide) / 1000


class InsertDialog(Kit.KitDialog):
    PICTURE = (420, 380)

    def __init__(self, parent=None):
        super(InsertDialog, self).__init__(t("インサートを作る", "Concrete Inserts"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), kind_names())
        self.combo_screw = self.combo(t("ねじの太さ:", "Thread size:"), list(SCREWS), 2)
        self.spin_long = self.spin(t("コンクリートに埋まる長さ:", "Embedded length:"), 40, 15, 1000, 5)
        self.spin_body = self.spin(t("胴の外径:", "Body diameter:"), 15, 6, 80, 1)
        self.spin_thread = self.spin(t("ねじの深さ:", "Thread depth:"), 16, 5, 200, 1)
        self.spin_flange = self.spin(t("つばの直径:", "Flange diameter:"), 32, 8, 120, 1)
        self.combo_cover = self.combo(t("かぶり（セラミックス製）:", "Cover (ceramic):"), ["35 mm", "50 mm", "70 mm"])
        self.spin_foam = self.spin(t("断熱材の厚さ:", "Insulation thickness:"), 25, 10, 200, 5)
        self.spin_fc = self.spin(t("コンクリートの強さ Fc:", "Concrete strength Fc:"), 21, 15, 60, 3, " N/mm²", 0)
        self.spin_nx = self.whole(t("横の数:", "Number across:"), 1, 1, 10)
        self.spin_ny = self.whole(t("縦の数:", "Number down:"), 1, 1, 10)
        self.spin_pitch = self.spin(t("間隔:", "Spacing:"), 200, 30, 5000, 50)
        self.chk_block = self.check(t("まわりのコンクリートも作る（すき通る）", "Also make the concrete around it (see-through)"), True)
        self.combo_scale = self.combo(t("図面の単位:", "Drawing unit:"), [t("1 = 1 mm", "1 = 1 mm"), t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        for box in (self.combo_kind, self.combo_screw, self.combo_cover):
            box.currentIndexChanged.connect(self.pick)
        self.pick()
        self.start()

    def pick(self, *_args):
        kind, screw = self.combo_kind.currentIndex(), list(SCREWS)[self.combo_screw.currentIndex()]
        rows = list(usual(kind, screw))
        if kind == CERAMIC:
            rows[0] = float(CERAMICS[("M16" if SCREWS[screw] > 14 else "M12", (35, 50, 70)[self.combo_cover.currentIndex()])][0])
        was, self._ready = self._ready, False
        for box, x in zip((self.spin_long, self.spin_body, self.spin_thread, self.spin_flange), rows):
            if x:
                box.setValue(round(x))
        self._ready = was
        self.refresh()

    def values(self):
        kind, screw = self.combo_kind.currentIndex(), list(SCREWS)[self.combo_screw.currentIndex()]
        return {"kind": kind, "screw": screw, "long": self.spin_long.value(), "body": self.spin_body.value(), "thread": self.spin_thread.value(), "flange": self.spin_flange.value(), "cover": (35, 50, 70)[self.combo_cover.currentIndex()],
                "clear": CERAMICS[("M16" if SCREWS[screw] > 14 else "M12", 35)][3] / 2, "foam": self.spin_foam.value(), "nx": self.spin_nx.value(), "ny": self.spin_ny.value(), "pitch": self.spin_pitch.value(),
                "block": self.chk_block.isChecked(), "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0}

    def status(self):
        v = self.values()
        p = plan(v)
        kind = v["kind"]
        self.combo_cover.setEnabled(kind == CERAMIC)
        self.spin_foam.setEnabled(kind == FOAM)
        self.spin_flange.setEnabled(kind in (FORM, DECK, FOAM, SKIRT))
        self.spin_thread.setEnabled(kind not in (CERAMIC, ROD))
        good, notes = True, []
        if v["body"] < p["d"] + 2:
            notes.append(t("胴が細すぎて、ねじの穴が入りません。", "The body is too thin for the thread."))
            good = False
        if kind == CERAMIC and (p["d"] not in (12.0, 16.0) or v["long"] < v["cover"] + 15):
            notes.append(t("セラミックス製は M12 と M16 です。埋まる長さは、かぶり＋15 mm 以上にしてください。", "Ceramic inserts come in M12 and M16. Embed at least the cover plus 15 mm."))
            good = False
        if kind in (FORM, DECK, FOAM) and v["flange"] < v["body"] + 6 or kind == SKIRT and v["flange"] < v["body"]:
            notes.append(t("つばを、胴より大きくしてください。", "Make the flange larger than the body."))
            good = False
        if kind not in (CERAMIC, ROD) and v["long"] < 1.6 * p["d"] or kind == SKIRT and v["long"] < 2.4 * p["d"] or kind == ROD and v["long"] < 8 * p["d"]:
            notes.append(t("埋まる長さが短すぎます。", "The embedded length is too short."))
            good = False
        if v["nx"] * v["ny"] > 1 and v["pitch"] < 3 * p["head"]:
            notes.append(t("間隔がせますぎます。", "The spacing is too small."))
            good = False
        fc = self.spin_fc.value()
        pull = cone(p, fc)
        need = {FORM: 0, DECK: 32, FOAM: v["foam"], CERAMIC: v["cover"]}.get(kind, 0)
        lines = ["<b>" + t(f"{p['screw']}、埋まる長さ {v['long']:g} mm、{v['nx'] * v['ny']} 個", f"{p['screw']}, embedded {v['long']:g} mm, {v['nx'] * v['ny']} pcs") + "</b>",
                 t(f"ボルトは、面から {need + 1.0 * p['d']:.0f} mm 以上 入れます。", f"The bolt must enter at least {need + 1.0 * p['d']:.0f} mm from the surface.")]
        if kind != ROD:
            lines.append(t(f"コンクリートがすり鉢の形にこわれる力: 約 {pull:.1f} kN（長い間かける力は、その 1/3 の {pull / 3:.1f} kN がめやす）", f"Concrete cone failure: about {pull:.1f} kN (use about 1/3, {pull / 3:.1f} kN, for long-term loads)"))
            if v["nx"] * v["ny"] > 1 and v["pitch"] < 2 * v["long"] + p["head"] * 2:
                notes.append(t("間隔がせまいので、すり鉢の形が重なり、上の力より弱くなります。", "The cones overlap at this spacing, so the strength is lower than shown."))
        if kind == DECK:
            lines.append(t(f"デッキの穴は φ{2 * p['R'] + 1.2:.0f} くらい。", f"Drill the deck about {2 * p['R'] + 1.2:.0f} mm."))
        notes.append(t("寸法は、よくある品のめやすです（ねじは、ただの丸い穴で作ります）。金物そのものやボルトの強さは計算していません。使うときは、メーカーの表の許容荷重に従ってください。",
                       "Sizes are typical guides, and threads are plain holes. The strength of the insert and bolt is not calculated. Follow the maker's allowable loads."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        k, r, R, H = p["kind"], p["r"], p["R"], p["H"]
        far = max(p["flange"] / 2, p["head"], R) * 1.9
        place, kk = Kit.fit([(-far, -32 if k == DECK else -8), (far, H * 1.18)], width, height, 14)
        tone = lambda c: tuple(int(255 * x) for x in c)
        Kit.polygon(painter, place, Kit.box(-far * 1.6, p["base"], far * 1.6, H * 1.16), (226, 226, 222), None)
        if k == FOAM:
            Kit.polygon(painter, place, Kit.box(-far * 1.6, 0, far * 1.6, p["base"]), (252, 240, 190), None)
        if k == DECK:
            for s in (-1, 1):
                Kit.polygon(painter, place, Kit.box(s * (R + 0.6), -1.2, s * far * 1.6, 0), tone(STEEL))
            Kit.polygon(painter, place, [(-R, 0), (-R, -3), (-R - 1.8, -3), (-R, -12), (-R, -24), (1.5 - R, -32), (R - 1.5, -32), (R, -24), (R, -12), (R + 1.8, -3), (R, -3), (R, 0)], tone(PLASTIC))
        side = outside(p)
        body = tone(CERA if k == CERAMIC else METAL)
        if k == ROD:
            bar = 0.475 * p["d"]
            Kit.polygon(painter, place, [(-bar, 2 * p["d"]), (bar, 2 * p["d"]), (bar, H - 4 * bar), (3 * bar, H - 2 * bar), (far * 1.5, H - 2 * bar), (far * 1.5, H), (2 * bar, H), (-bar, H - 3 * bar)], tone(STEEL))
        Kit.polygon(painter, place, side + [(-a, b) for a, b in side[::-1]], body)
        if k == CERAMIC:
            Kit.polygon(painter, place, Kit.box(-p["clear"], 0, p["clear"], p["cover"]), (255, 255, 255))
            Kit.polygon(painter, place, Kit.box(-r, p["cover"], r, H - 7), (255, 255, 255))
        else:
            Kit.polygon(painter, place, Kit.box(-r, p["base"], r, p["base"] + (2 * p["d"] if k == ROD else p["hole"])), (255, 255, 255))
        if k in (FORM, DECK, FOAM):
            inner = R if k != FOAM else r + 0.4
            for s in (-1, 1):
                Kit.polygon(painter, place, Kit.box(s * inner, 0, s * p["flange"] / 2, 2.5), tone(PLASTIC))
                if k == FOAM:
                    Kit.polygon(painter, place, Kit.box(s * inner, 2.5, s * R, p["base"]), tone(PLASTIC))
        Kit.polyline(painter, place, [(-far * 1.6, 0), (far * 1.6, 0)], (90, 90, 90), 2)
        Kit.words(painter, place, kk, 0, H * 1.09, far * 1.6, H * 0.07, t("コンクリート", "Concrete"), (120, 120, 115))


class Tool_MakeInsert:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "insert.png"), "MenuText": "インサートを作る",
                "ToolTip": "コンクリートに埋め込んで、あとからボルトを付けるためのめねじ（インサート）を作ります。型枠用・デッキプレート用・断熱材用・セラミックス製・スカート形・アンカー筋付きの6種類です"}

    def Activated(self):
        dlg = InsertDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("インサートを作る", "Concrete Inserts"), "Insert", lambda step: build(v, step), checked=True)


FreeCADGui.addCommand("Construction_MakeInsert", Tool_MakeInsert())

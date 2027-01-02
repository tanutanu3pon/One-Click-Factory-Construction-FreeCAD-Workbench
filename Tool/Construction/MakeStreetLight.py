# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeStreetLight.py
"""街灯。道路用（1本腕・曲がり・両腕）・公園の丸い灯り・昔風・足もと灯・ソーラー・防犯灯。道の向きが x、車道の側が -y"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
import Core.PlayKit as Play
import Core.RoadKit as Road
from Core.MakeKit import t, vec

ROAD, BOW, TWIN, GLOBE, OLD, LOW, SOLAR, GUARD = range(8)
#   種類ごとの、普通の高さ、腕の長さ、間隔（m）
USUAL = ((10000, 1500, 35), (8000, 2000, 30), (10000, 2000, 35), (4500, 0, 20), (4000, 0, 15), (900, 0, 5), (5000, 800, 20), (5000, 600, 30))
LAMP, GLASS, NIGHT = (0.99, 0.95, 0.75), (0.98, 0.97, 0.90), (1.0, 0.92, 0.55)
COLORS = ((0.78, 0.80, 0.83), (0.30, 0.22, 0.16), (0.20, 0.21, 0.23), (0.95, 0.95, 0.94), (0.16, 0.34, 0.26))
ONE, ZIGZAG, FACE = range(3)


def pole_d(v):
    """柱の太さ: (地面の所, 上の端)。高さ 8 m で 165、10 m で 175 mm くらい"""
    H = v["high"]
    if v["kind"] in (ROAD, BOW, TWIN):
        return max(120.0, 125 + 0.005 * H), 80.0
    if v["kind"] == GUARD:
        return 300.0, 250.0                          # コンクリートの電柱
    return max(76.3, 0.018 * H + 20), max(60.5, 0.010 * H + 20)


def head(wide, long_, thick, x, y, z, out, lean):
    """平たい LED の灯具。取り付け口が (x, y, z)、out の向き（±1、-y が車道）へ長く、lean 度だけ上向き"""
    body = Part.makeBox(wide, long_, thick, vec(-wide / 2, 0, -thick / 2))
    lens = Part.makeBox(wide - 50, 0.62 * long_, 8, vec(-wide / 2 + 25, 0.30 * long_, -thick / 2 - 8))
    made = []
    for q in (body, lens):
        q.rotate(vec(0, 0, 0), vec(1, 0, 0), lean)
        if out < 0:
            q.rotate(vec(0, 0, 0), vec(0, 0, 1), 180)
        made.append(q.translated(vec(x, y, z)))
    return made


def one(v):
    """街灯1本: {名前: [形, ...]}。柱の中心が原点、地面が z = 0"""
    k, H, A = v["kind"], v["high"], v["arm"]
    d0, d1 = pole_d(v)
    out = {"Light_Pole": [], "Light_Head": [], "Light_Lens": []}
    poles, heads, lenses = out["Light_Pole"], out["Light_Head"], out["Light_Lens"]

    def _lamp(y, z, s, wide=300.0, long_=650.0, thick=110.0):
        a, b = head(wide, long_, thick, 0, y, z, s, v["lean"])
        heads.append(a)
        lenses.append(b)
    low = -v["deep"] + 100 if not v["plate"] else 0.0
    if k == GUARD:                                   # 電柱に付ける防犯灯
        poles.append(Part.makeCone(d0 / 2, d1 / 2, H + 2500, vec(0, 0, 0)))
        r = d0 / 2 + (d1 - d0) / 2 * H / (H + 2500)
        heads.append(Kit.carve(Part.makeCylinder(r + 8, 80, vec(0, 0, H - 300)), [Part.makeCylinder(r, 200, vec(0, 0, H - 360))]))
        heads.append(Road.rod([(0, -r - 4, H - 260), (0, -r - 0.5 * A, H - 40), (0, -r - A, H)], 34, 150 if A > 400 else 60))
        _lamp(-r - A + 20, H, -1, 160, 420, 80)
        return out
    if k == LOW:                                     # 足もと灯
        r = d0 * 0.8
        poles.append(Part.makeCylinder(r, 0.72 * H - low, vec(0, 0, low)))
        lenses.append(Part.makeCylinder(0.86 * r, 0.18 * H, vec(0, 0, 0.72 * H)))
        heads.append(Lathe.turned([("line", (0, 0.90 * H)), ("line", (r, 0.90 * H)), ("line", (r, 0.96 * H)), ("line", (0.6 * r, H)), ("line", (0, H))]))
        return out
    top = {BOW: H - A * 0.55, GLOBE: H - 420, OLD: H - 620}.get(k, H)
    poles.append(Part.makeCone((d0 + (d0 - d1) * -low / top) / 2, d1 / 2, top - low, vec(0, 0, low)))
    if k == ROAD:
        poles.append(Play.ball((0, 0, H), d1 * 1.1))
        poles.append(Play.pipe((0, 0, H - 60), (0, -A, H - 60 + A * math.tan(math.radians(v["lean"]))), 60.5))
        _lamp(-A + 40, H - 60 + A * math.tan(math.radians(v["lean"])), -1)
    elif k == TWIN:
        poles.append(Play.ball((0, 0, H), d1 * 1.1))
        z = H - 60 + A * math.tan(math.radians(v["lean"]))
        for s in (-1, 1):
            poles.append(Play.pipe((0, 0, H - 60), (0, s * A, z), 60.5))
            _lamp(s * (A - 40), z, s)
    elif k == BOW:                                   # 先が弓のように曲がる柱
        R = 0.55 * A
        poles.append(Play.ball((0, 0, top), d1))
        poles.append(Road.rod([(0, 0, top), (0, 0, H), (0, -A, H + A * 0.06)], 72, R))
        _lamp(-A + 40, H + A * 0.06, -1)
    elif k == GLOBE:                                 # 丸い灯り
        heads.append(Part.makeCylinder(105, 50, vec(0, 0, top)))
        lenses.append(Kit.carve(Part.makeSphere(200, vec(0, 0, top + 225)), [Part.makeCylinder(105, 300, vec(0, 0, top - 250))]))
        heads.append(Kit.carve(Part.makeSphere(212, vec(0, 0, top + 225)), [Part.makeBox(600, 600, 600, vec(-300, -300, top + 225 + 110 - 600)), Part.makeSphere(201, vec(0, 0, top + 225))]))
    elif k == OLD:                                   # 昔風の四角い灯り（下がせまい）
        def _quad(r, z):
            ring = [vec(x * r, y * r, z) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            return Part.makePolygon(ring + ring[:1])

        def _solid(r0, z0, r1, z1):
            made = Part.makeLoft([_quad(r0, z0), _quad(r1, z1)], True, True)
            if made.Volume < 0:
                made.reverse()
            return made
        lenses.append(_solid(100, top + 40, 165, top + 400))
        heads += [_solid(125, top, 105, top + 40), _solid(195, top + 400, 195, top + 425), _solid(190, top + 425, 45, top + 560), Play.ball((0, 0, top + 590), 70)]
        heads += [Play.pipe((sx * 103, sy * 103, top + 35), (sx * 168, sy * 168, top + 405), 16) for sx in (-1, 1) for sy in (-1, 1)]
        poles += [Road.sleeve(d1 / 2 + 2, 22, z, z + 40, d1 / 2 + 2) for z in (top - 90, top - 420)] + [Lathe.turned([("line", (0, 0)), ("line", (d0, 0)), ("line", (d0, 120)), ("line", (0.72 * d0, 200)), ("line", (0.72 * d0, 520)), ("line", (d0 / 2 + 4, 620)), ("line", (0, 620))])]
        poles.append(Play.pipe((-280, 0, top - 250), (280, 0, top - 250), 34))
        poles += [Play.ball((s * 280, 0, top - 250), 56) for s in (-1, 1)]
    elif k == SOLAR:                                 # 太陽電池と電池箱
        poles.append(Play.ball((0, 0, H), d1))
        poles.append(Play.pipe((0, 0, H - 700), (0, -A, H - 700 + A * 0.12), 48.6))
        _lamp(-A + 30, H - 700 + A * 0.12, -1, 220, 520, 90)
        panel = [Part.makeBox(1000, 700, 35, vec(-500, -350, 40)), Part.makeBox(960, 660, 6, vec(-480, -330, 75))]
        for q in panel:
            q.rotate(vec(0, 0, 0), vec(1, 0, 0), 30 if v["south"] else -30)
        heads.append(panel[0].translated(vec(0, 0, H)))
        out["Light_Panel"] = [panel[1].translated(vec(0, 0, H))]
        heads.append(Part.makeBox(300, 200, 400, vec(-150, d1 / 2 - 5, H - 1700)))
    if v["plate"]:                                   # 底の板とボルト
        b = 1.9 * d0
        poles.append(Kit.carve(Part.makeBox(b, b, 22, vec(-b / 2, -b / 2, 0)), [Part.makeCylinder(d0 / 2 - 2, 60, vec(0, 0, -20))]))
        out["Light_Bolt"] = [Part.makeCylinder(12, 560, vec(x * 0.39 * b, y * 0.39 * b, -480)) for x in (-1, 1) for y in (-1, 1)] + [nut(vec(x * 0.39 * b, y * 0.39 * b, 22)) for x in (-1, 1) for y in (-1, 1)]
    if k in (ROAD, BOW, TWIN):                       # 点検のふた
        heads.append(Kit.carve(Part.makeBox(95, 40, 300, vec(-47.5, d0 / 2 - 22, 600)), [Part.makeCylinder(d0 / 2 - 6, 400, vec(0, 0, 550))]))
    return out


def nut(at):
    ring = [vec(21 * math.cos(math.radians(60 * i)), 21 * math.sin(math.radians(60 * i)), 0) for i in range(7)]
    return Part.Face(Part.makePolygon(ring[:6] + ring[:1])).extrude(vec(0, 0, 19)).translated(at)


def places(v):
    """街灯の位置: [(x, 車道の反対側か), ...]。反対側は、道の幅だけ離して向かい合わせにする"""
    n, gap = v["count"], v["gap"]
    if v["lay"] == FACE:
        return [(i * gap, far) for i in range(n) for far in (False, True)]
    return [(i * gap, v["lay"] == ZIGZAG and i % 2 == 1) for i in range(n)]


def build(v, step=None):
    k, parts = v["kind"], one(v)
    spots = places(v)

    def _put(shape, x, far):
        q = shape.copy()
        if far:
            q.rotate(vec(0, 0, 0), vec(0, 0, 1), 180)
            q.translate(vec(0, -v["road"] - 1000, 0))
        q.translate(vec(x, 0, 0))
        return q
    names = {"Light_Pole": (t("電柱", "Utility pole") if k == GUARD else t("柱", "Poles"), (0.74, 0.74, 0.71) if k == GUARD else COLORS[v["color"]]), "Light_Head": (t("灯具", "Lamp housings"), (0.62, 0.64, 0.68) if k in (ROAD, BOW, TWIN, SOLAR, GUARD) else COLORS[v["color"]]),
             "Light_Lens": (t("光る所", "Light-emitting parts"), LAMP), "Light_Panel": (t("太陽電池", "Solar panels"), (0.10, 0.16, 0.36)), "Light_Bolt": (t("アンカーボルト", "Anchor bolts"), Road.STEEL)}
    rows = [(name, names[name][0], Play.many([_put(s, x, far) for x, far in spots for s in shapes]), names[name][1]) for name, shapes in parts.items() if shapes]
    if v["foot"] and k != GUARD:
        wide = 500.0 if v["high"] > 3000 else 300.0
        deep = v["deep"]
        d0, d1 = pole_d(v)
        r = d0 * 0.8 if k == LOW else d0 / 2 + (d0 - d1) / 2 * deep / (0.6 * v["high"]) + 2          # 柱は、地面の下でも少し太くなる
        base = Part.makeCylinder(wide / 2, deep, vec(0, 0, -deep)) if v["high"] > 3000 else Part.makeBox(wide, wide, deep, vec(-wide / 2, -wide / 2, -deep))
        base = Kit.carve(base, [Part.makeCylinder(12, 600, vec(x * 0.74 * d0, y * 0.74 * d0, -480)) for x in (-1, 1) for y in (-1, 1)] if v["plate"] else [Part.makeCylinder(r, deep, vec(0, 0, -deep + 100))])
        rows.append(("Light_Base", t("基礎コンクリート", "Concrete footings"), Play.many([_put(base, x, far) for x, far in spots]), Road.DARK))
    if v["beam"]:                                    # 光の広がりの目安
        beams = []
        for y, z, _s in lamps(v):
            beams.append(Part.makeCone(1.6 * z, 60, z - 60, vec(0, y, 0)))
        rows.append(("Light_Beam", t("光の広がり（目安）", "Light spread (rough)"), Play.many([_put(b, x, far) for x, far in spots for b in beams]), NIGHT, 82))
    return rows


def lamps(v):
    """光の出る所 (y, z, 左右)"""
    k, H, A = v["kind"], v["high"], v["arm"]
    if k == TWIN:
        return [(s * (A + 350), H - 100, s) for s in (-1, 1)]
    return [({ROAD: -A - 350, BOW: -A - 350, SOLAR: -A - 250, GUARD: -A - 350}.get(k, 0.0), {SOLAR: H - 750, LOW: 0.8 * H, GLOBE: H - 200, OLD: H - 400}.get(k, H - 80), -1)]


class LightDialog(Play.PlayDialog):
    PICTURE = (440, 360)
    PLAY = False

    def __init__(self, parent=None):
        super(LightDialog, self).__init__(t("街灯を作る", "Street Lights"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("道路照明（まっすぐな腕）", "Road light (straight arm)"), t("道路照明（曲がった柱）", "Road light (curved pole)"), t("道路照明（両側に腕）", "Road light (two arms)"), t("公園・歩道（丸い灯り）", "Park and sidewalk (globe)"), t("昔風（ガス灯の形）", "Old style (gas lamp shape)"), t("足もと灯", "Bollard light"), t("ソーラー式", "Solar"), t("防犯灯（電柱に付ける）", "Security light (on a utility pole)")])
        self.spin_high = self.spin(t("灯具の高さ:", "Lamp height:"), 10, 0.4, 15, 0.5, " m", 2)
        self.spin_arm = self.spin(t("腕の長さ:", "Arm length:"), 1500, 300, 3000, 100, decimals=0)
        self.spin_lean = self.spin(t("灯具の上向きの角度:", "Lamp tilt:"), 5, 0, 15, 1, "°", 0)
        self.spin_count = self.whole(t("本数（片側・向かい合わせは組の数）:", "Number of lights (pairs when opposite):"), 1, 1, 40)
        self.spin_gap = self.spin(t("間隔:", "Spacing:"), 35, 1, 60, 1, " m", 1)
        self.combo_lay = self.combo(t("並べ方:", "Layout:"), [t("片側", "One side"), t("互い違い（千鳥）", "Staggered"), t("向かい合わせ", "Opposite pairs")])
        self.spin_road = self.spin(t("車道の幅:", "Roadway width:"), 7, 2, 40, 0.5, " m", 1)
        self.combo_color = self.combo(t("柱の色:", "Pole color:"), [t("めっき", "Galvanized"), t("こげ茶", "Dark brown"), t("黒", "Black"), t("白", "White"), t("深緑", "Dark green")])
        self.chk_plate = self.check(t("底の板とボルトで立てる（はずすと埋め込み）", "Base plate with bolts (off: embedded)"))
        self.chk_south = self.check(t("太陽電池を車道の側へ向ける（ソーラー式）", "Face the solar panel toward the road (solar)"), True)
        self.chk_beam = self.check(t("光の広がりも表示する", "Show the light spread"))
        self.chk_foot = self.check(t("基礎コンクリートも作る", "Also make the footings"), True)
        Road.unit_combo(self)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        high, arm, gap = USUAL[self.combo_kind.currentIndex()]
        self.spin_high.setValue(high / 1000)
        if arm:
            self.spin_arm.setValue(arm)
        self.spin_gap.setValue(gap)
        self.refresh()

    def values(self):
        H, k = self.spin_high.value() * 1000, self.combo_kind.currentIndex()
        return {"kind": k, "high": H, "arm": self.spin_arm.value(), "lean": self.spin_lean.value(), "count": self.spin_count.value(), "gap": self.spin_gap.value() * 1000, "lay": self.combo_lay.currentIndex(), "road": self.spin_road.value() * 1000, "color": self.combo_color.currentIndex(),
                "plate": self.chk_plate.isChecked() and k not in (GUARD, LOW), "south": self.chk_south.isChecked(), "beam": self.chk_beam.isChecked(), "foot": self.chk_foot.isChecked(), "scale": Road.unit_of(self), "deep": 2100.0 if H > 9000 else 1600.0 if H > 6000 else 1000.0 if H > 2000 else 400.0}

    def refused(self, v):
        k, H = v["kind"], v["high"]
        arms = k in (ROAD, BOW, TWIN, SOLAR, GUARD)
        self.spin_arm.setEnabled(arms)
        self.spin_lean.setEnabled(arms)
        self.chk_plate.setEnabled(k not in (GUARD, LOW))
        self.chk_south.setEnabled(k == SOLAR)
        self.spin_road.setEnabled(v["lay"] != ONE)
        self.combo_color.setEnabled(k != GUARD)
        if k == LOW and H > 1500:
            return t("足もと灯の高さは 1.5 m までにしてください。", "Keep a bollard light 1.5 m high or less.")
        if k != LOW and H < 2200:
            return t("この種類の高さは 2.2 m 以上にしてください。", "This type must be at least 2.2 m high.")
        if k in (ROAD, BOW, TWIN) and H < 4000:
            return t("道路照明の高さは 4 m 以上にしてください。", "Road lights must be at least 4 m high.")
        return ""

    def room(self, v):
        return (0, 0, 0, 0), 0.0

    def notes(self, v):
        k, H, gap, n = v["kind"], v["high"], v["gap"], len(places(v))
        lines = ["<b>" + (t(f"{n} 本、間隔 {gap / 1000:g} m", f"{n} lights, {gap / 1000:g} m apart") if v["count"] > 1 else t(f"{n} 本", f"{n} lights")) + "</b>"]
        if k != GUARD:
            lines.append(t(f"基礎の深さ {v['deep'] / 1000:g} m（めやす。強さは計算していません）。", f"Footing depth {v['deep'] / 1000:g} m (typical; strength is not calculated)."))
        notes = []
        if v["count"] > 1 and gap > 3.5 * H and k in (ROAD, BOW, TWIN):
            notes.append("<b>" + t(f"間隔が広く、間が暗くなります。高さの 3.5 倍（{3.5 * H / 1000:.0f} m）までがめやすです。", f"The spacing leaves dark areas. Up to 3.5 times the height ({3.5 * H / 1000:.0f} m) is typical.") + "</b>")
        if k in (ROAD, BOW, TWIN, SOLAR, GUARD) and H < 4700:
            notes.append(t("車道の上に出る物は、路面から 4.5 m 以上あけてください。", "Anything over a roadway needs at least 4.5 m of clearance."))
        if k in (GLOBE, OLD):
            notes.append(t("丸い灯りや昔風の灯りは、上や横にも光がもれます。家の窓や畑の近くでは、光を下へ向ける物を選んでください。", "Globe and old-style lamps also shine up and sideways. Near windows or fields, choose lamps that shine downward."))
        if k == SOLAR:
            notes.append(t("太陽電池は南へ向け、建物や木のかげに入らない所に立ててください。", "Face the solar panel south, away from the shade of buildings and trees."))
        if k == GUARD:
            notes.append(t("電柱に付けるには、電力会社か通信会社の許可が要ります。", "Attaching it to a utility pole needs permission from its owner."))
        notes.append(t("明るさは計算していません。道路に立てるには、照明の計算と道路管理者の許可、電気工事は資格のある人が必要です。", "Brightness is not calculated. Road lights need a lighting design, the road authority's permission and a licensed electrician."))
        return lines, notes

    def paint(self, painter, width, height):
        """道の向きに見た横断の図"""
        v = self.values()
        if self.refused(v):
            return
        k, H, A = v["kind"], v["high"], v["arm"]
        d0, d1 = pole_d(v)
        both = v["lay"] != ONE
        W = v["road"] + 1000 if both else max(A + 2500, 0.45 * H)
        place, m = Kit.fit([(-W - (0.15 * H if both else 0), -0.12 * H), (0.25 * H + (A if k == TWIN else 0), 1.08 * H + (600 if k == GUARD else 0))], width, height)
        color = Play.tone((0.72, 0.72, 0.69) if k == GUARD else COLORS[v["color"]])

        def _draw(pts, c, far=False):
            Kit.polygon(painter, place, [(-W - x, z) if far else (x, z) for x, z in pts], c)
        Kit.polygon(painter, place, Kit.box(-W - 0.15 * H, -0.02 * H, 0.25 * H, 0), (196, 190, 176))
        Kit.polygon(painter, place, Kit.box(-W + (500 if both else 0), -0.02 * H, -500, 0), (84, 88, 94))
        big = max(1.0, 0.012 * H / d1)                   # 細すぎて見えないのを防ぐ
        for far in ((False, True) if both else (False,)):
            for y, z, _s in lamps(v):
                _draw([(y - 30, z), (y + 30, z), (y + 0.8 * z, 0), (y - 0.8 * z, 0)], (255, 248, 218), far)
        for far in ((False, True) if both else (False,)):
            top = {GLOBE: H - 420, OLD: H - 620, LOW: 0.72 * H, BOW: H - 0.55 * A, GUARD: H + 0.06 * H}.get(k, H)
            r0, r1 = (d0 * 0.8, d0 * 0.8) if k == LOW else (d0 / 2 * big, d1 / 2 * big)
            _draw([(-r0, 0), (r0, 0), (r1, top), (-r1, top)], color, far)
            thick = 60 * big
            if k in (ROAD, TWIN, SOLAR, GUARD):
                z = {SOLAR: H - 700}.get(k, H - 60)
                for s in ((-1, 1) if k == TWIN else (-1,)):
                    _draw(Play.stroke((0, z if k != GUARD else H - 260), (s * A, z + 0.08 * A), thick, None)[0], color, far)
                    _draw(Play.stroke((s * A, z + 0.08 * A), (s * (A + 650), z + 0.14 * A), 130 * min(big, 1.6), None)[0], (150, 156, 166), far)
            if k == BOW:
                R = 0.55 * A
                arc = [(-R + R * math.cos(q), H - R + R * math.sin(q)) for q in (math.pi / 2 * i / 10 for i in range(11))] + [(-A, H)]
                for a, b in zip(arc, arc[1:]):
                    _draw(Play.stroke(a, b, thick, None)[0], color, far)
                _draw(Play.stroke((-A, H), (-A - 650, H + 40), 130 * min(big, 1.6), None)[0], (150, 156, 166), far)
            if k == GLOBE:
                _draw(Kit.circle(0, top + 225, 205, 40), (255, 250, 222), far)
            if k == OLD:
                _draw([(-100, top + 40), (100, top + 40), (165, top + 400), (-165, top + 400)], (255, 246, 205), far)
                _draw([(-195, top + 400), (195, top + 400), (45, top + 560), (-45, top + 560)], color, far)
            if k == LOW:
                _draw(Kit.box(-0.7 * d0, 0.72 * H, 0.7 * d0, 0.9 * H), (255, 246, 205), far)
                _draw([(-0.8 * d0, 0.9 * H), (0.8 * d0, 0.9 * H), (0.5 * d0, H), (-0.5 * d0, H)], color, far)
            if k == SOLAR:
                lo, hi = (-110, 250) if v["south"] else (250, -110)
                _draw(Play.stroke((-320, H + lo), (320, H + hi), 60, None)[0], (26, 42, 92), far)
        Kit.words(painter, place, m, 0.14 * H, 0.5 * H, 0.2 * H, 0.05 * H, f"{H / 1000:g} m", (30, 90, 170))


class Tool_MakeStreetLight:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "street_light.png"), "MenuText": "街灯を作る",
                "ToolTip": "街灯を並べます。道路照明（まっすぐな腕・曲がった柱・両側に腕）・公園の丸い灯り・昔風・足もと灯・ソーラー式・電柱に付ける防犯灯の8種類。片側・互い違い・向かい合わせに並べられます"}

    def Activated(self):
        Road.make(t("街灯を作る", "Street Lights"), "StreetLight", build, LightDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeStreetLight", Tool_MakeStreetLight())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeStairs.py
"""コンクリートの階段。まっすぐ・折り返し・らせん。下の床が z = 0、+x へ上がる"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Core.PipeKit import finish

SLAB, SOLID, TURN, SPIRAL, SPIRAL_CAST = range(5)
# 建築基準法施行令 第23条: (幅, 1段の高さの上限, 踏面の下限, 踊場までの高さの上限)
RULES = (None, (750, 230, 150, 4000), (1400, 160, 260, 3000), (1400, 180, 260, 3000), (1200, 200, 240, 4000), (750, 220, 210, 4000))
CONCRETE, STEEL = (0.76, 0.76, 0.73), (0.62, 0.66, 0.70)


def kind_names():
    return [t("まっすぐ（下が斜めの床版）", "Straight (sloping slab)"), t("まっすぐ（中まで詰まった、土の上の階段）", "Straight (solid, on the ground)"), t("折り返し（踊り場付き）", "U-turn with a landing"), t("らせん（中心柱に踏板）", "Spiral (treads on a center column)"), t("らせん（下までつながったコンクリート）", "Spiral (cast in one piece)")]


def plan(v):
    p = dict(v)
    n = p["n"] = max(2, int(math.ceil(v["high"] / v["rise"] - 1e-9)))
    r = p["r"] = v["high"] / n                       # 1段の高さ（同じ高さに割る）
    if v["kind"] < SPIRAL:
        go = p["go"] = v["go"]
        p["slope"] = math.atan2(r, go)
        p["drop"] = v["thick"] / math.cos(p["slope"])                                # 床版の厚さを、まっすぐ下へ測った長さ
        p["n1"] = n - n // 2 if v["kind"] == TURN else n
        p["n2"] = n - p["n1"]
        p["run"] = (p["n1"] - (1 if v["kind"] == TURN else 0)) * go                  # 踊り場の始まり。折り返さないときは、階段の終わり
    else:
        R, rp = v["outer"] / 2, v["pole"] / 2
        p["R"], p["rp"] = R, rp
        p["turn"] = math.radians(v["step"])
        p["go"] = (rp + 300) * p["turn"]             # 踏面は、狭いほうの端から 300 mm の所で測る
        p["wide"] = R - rp
        p["deep"] = v["thick"] if v["kind"] == SPIRAL else r + v["thick"]           # 踏板1枚の、上下の厚さ
        p["head"] = r * 2 * math.pi / p["turn"] - p["deep"]                          # 1周上の段の下まで
    return p


def profile(n, r, go, drop, style):
    """横から見た階段の輪郭 [(x, z), ...]。始まりの段の前面が x = 0、終わりが x = n go（いちばん上の段は、上の床と同じ高さ）

    style: "slab" 床版 / "solid" 中まで詰める / "hang" 下の端が、踊り場（x < 0、厚さ drop）につながる
    """
    steps = [(0.0, 0.0)]
    for i in range(n):
        steps += [(i * go, (i + 1) * r), ((i + 1) * go, (i + 1) * r)]
    end, low = n * go, n * r - drop
    if style == "hang":
        return [(-go, 0.0)] + steps + [(end, low), (0.0, -drop), (-go, -drop)]
    if style == "solid" or low <= 0:
        return steps + [(end, 0.0)]
    return steps + [(end, low), (drop * go / r, 0.0)]


def area(points):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2


def sheet(points, y0, wide):
    """(x, z) の輪郭を、y0 から wide だけ厚くする"""
    ring = [vec(x, y0, z) for x, z in points]
    return Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, wide, 0))


def sector(r0, r1, a0, a1, z0, z1):
    """輪の一部の板"""
    def _at(r, a):
        return r * math.cos(a), r * math.sin(a)
    m = (a0 + a1) / 2
    face = Kit.make_face([("line", _at(r0, a0)), ("line", _at(r1, a0)), ("arc", _at(r1, m), _at(r1, a1)), ("line", _at(r0, a1)), ("arc", _at(r0, m), _at(r0, a0))])
    face.translate(vec(0, 0, z0))
    return face.extrude(vec(0, 0, z1 - z0))


def flights(p):
    """まっすぐな階段: [(輪郭, y の始まり), ...]"""
    W, r, go, drop = p["wide"], p["r"], p["go"], p["drop"]
    if p["kind"] != TURN:
        return [(profile(p["n1"], r, go, drop, "solid" if p["kind"] == SOLID else "slab"), 0.0)]
    h = p["n1"] * r
    back = [(p["run"] - x, z + h) for x, z in profile(p["n2"], r, go, drop, "hang")]
    return [(profile(p["n1"], r, go, drop, "slab"), 0.0), (back, W + p["gap"])]


def treads(p):
    """らせん: [(始まりの角度, 終わりの角度, 下の面, 上の面), ...]。最後は、上の床につなぐ踊り場"""
    out = []
    for i in range(p["n"]):
        top = (i + 1) * p["r"]
        last = i == p["n"] - 1
        out.append((i * p["turn"], i * p["turn"] + (math.radians(p["top"]) if last else p["turn"]), max(0.0, top - p["deep"]), top))
    return out


def concrete(p):
    """コンクリートの体積（mm³）"""
    if p["kind"] < SPIRAL:
        whole = sum(area(q) for q, _y in flights(p)) * p["wide"]
        if p["kind"] == TURN:                        # 上りと下りは、踊り場の中へ1段分ずつ重なる
            whole += ((2 * p["wide"] + p["gap"]) * p["land"] - 2 * p["wide"] * p["go"]) * p["drop"]
        return whole
    return math.pi * p["rp"] ** 2 * p["high"] + sum((b - a) * (z1 - z0) for a, b, z0, z1 in treads(p)) * (p["R"] ** 2 - p["rp"] ** 2) / 2


def rail(points, posts, high):
    """手すり。points = 段の角の並び（床の高さ）、posts = 支柱を立てる所"""
    up = vec(0, 0, high)
    parts = [Part.makeCylinder(17.0, high, q) for q in posts]
    for a, b in zip(points, points[1:]):
        parts.append(Part.makeCylinder(21.3, (b - a).Length, a + up, b - a))
    parts += [Part.makeSphere(21.3, q + up) for q in points]
    return Part.makeCompound(parts)


def rails(p):
    H, e, out = p["hand"], 60.0, []
    if p["kind"] < SPIRAL:
        W, go, r = p["wide"], p["go"], p["r"]
        sides = [e, W - e] if p["both"] else [e] if p["kind"] != TURN else [W - e]
        for y in sides:
            row = [vec((i + 0.5) * go, y, (i + 1) * r) for i in range(p["n1"] - (p["kind"] == TURN))]
            if p["kind"] == TURN and y == sides[-1] and p["n2"] > 1:                 # 内側は、踊り場を回ってつながる
                far = W + p["gap"] + e
                turn = [vec(p["run"] + e, y, p["n1"] * r), vec(p["run"] + e, far, p["n1"] * r)]
                back = [vec(p["run"] - (i + 0.5) * go, far, (p["n1"] + i + 1) * r) for i in range(p["n2"])]
                path = [row[0], row[-1]] + turn + [back[0], back[-1]] if row and back else turn
                out.append(rail(path, row[::2] + turn + back[::2], H))
            elif len(row) > 1:
                out.append(rail([row[0], row[-1]], row[::2] + ([row[-1]] if len(row) % 2 == 0 else []), H))
        if p["kind"] == TURN and p["both"] and p["n2"] > 2:
            y, h = 2 * W + p["gap"] - e, p["n1"] * r
            row = [vec(p["run"] - (i + 0.5) * go, y, h + (i + 1) * r) for i in range(p["n2"])]
            out.append(rail([row[0], row[-1]], row[::2], H))
        return out
    row = [vec((p["R"] - e) * math.cos((a + b) / 2), (p["R"] - e) * math.sin((a + b) / 2), top) for a, b, _z, top in treads(p)[:-1]]
    return [rail(row, row, H)]


def build(v, step=None):
    p = plan(v)
    if p["kind"] < SPIRAL:
        parts = [sheet(q, y, p["wide"]) for q, y in flights(p)]
        if p["kind"] == TURN:
            h = p["n1"] * p["r"]
            parts.append(Part.makeBox(p["land"], 2 * p["wide"] + p["gap"], p["drop"], vec(p["run"], 0, h - p["drop"])))
    else:
        parts = [Part.makeCylinder(p["rp"], p["high"])] + [sector(0.5 * p["rp"], p["R"], a, b, z0, z1) for a, b, z0, z1 in treads(p)]
    body = Kit.join(parts[0], parts[1:])
    out = [("Stairs_Body", kind_names()[p["kind"]].split("（")[0].split(" (")[0] + t(f"階段 {p['n']} 段", f" stairs, {p['n']} risers"), body, CONCRETE)]
    if step:
        step(70)
    if p["hand"] > 0:
        out += [("Stairs_Rail", t("手すり", "Handrail"), s, STEEL) for s in rails(p)]
    return finish(out, p["scale"])


class StairsDialog(Kit.KitDialog):
    PICTURE = (440, 340)

    def __init__(self, parent=None):
        super(StairsDialog, self).__init__(t("階段を作る", "Concrete Stairs"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), kind_names())
        self.combo_rule = self.combo(t("建物の使い道（法の寸法とくらべる）:", "Building use (compare with Japanese code):"), [t("くらべない", "Do not compare"), t("住宅", "House"), t("小学校", "Elementary school"), t("中学校・高校・劇場・大きな店", "High school, theater, large shop"),
                                       t("上の階の居室が 200 ㎡を超える建物", "Upper floor rooms over 200 m²"), t("そのほか（事務所など）", "Others (offices etc.)")], 1)
        self.spin_high = self.spin(t("上る高さ（床から床）:", "Height (floor to floor):"), 2800, 150, 30000, 100)
        self.spin_rise = self.spin(t("1段の高さ（これ以下にする）:", "Riser height (at most):"), 180, 80, 300, 5)
        self.spin_go = self.spin(t("踏面（1段の奥行き）:", "Tread depth:"), 270, 120, 600, 5)
        self.spin_wide = self.spin(t("階段の幅:", "Stair width:"), 900, 400, 10000, 50)
        self.spin_thick = self.spin(t("床版・踏板の厚さ:", "Slab or tread thickness:"), 150, 40, 500, 10)
        self.spin_land = self.spin(t("踊り場の奥行き:", "Landing depth:"), 900, 400, 5000, 50)
        self.spin_gap = self.spin(t("上りと下りのすき間:", "Gap between flights:"), 100, 0, 3000, 50)
        self.spin_outer = self.spin(t("らせん: 外側の直径:", "Spiral: outer diameter:"), 2200, 900, 12000, 100)
        self.spin_pole = self.spin(t("らせん: 中心柱の直径:", "Spiral: column diameter:"), 250, 80, 3000, 50)
        self.spin_step = self.spin(t("らせん: 1段で回る角度:", "Spiral: angle per step:"), 27, 8, 60, 1, "°")
        self.spin_top = self.spin(t("らせん: 上の踊り場の角度:", "Spiral: top landing angle:"), 60, 20, 180, 5, "°")
        self.spin_hand = self.spin(t("手すりの高さ（0 = なし）:", "Handrail height (0 = none):"), 900, 0, 1500, 50)
        self.chk_both = self.check(t("手すりを両側に付ける", "Handrails on both sides"))
        self.combo_scale = self.combo(t("図面の単位:", "Drawing unit:"), [t("1 = 1 mm", "1 = 1 mm"), t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "high": self.spin_high.value(), "rise": self.spin_rise.value(), "go": self.spin_go.value(), "wide": self.spin_wide.value(), "thick": self.spin_thick.value(), "land": self.spin_land.value(), "gap": self.spin_gap.value(),
                "outer": self.spin_outer.value(), "pole": self.spin_pole.value(), "step": self.spin_step.value(), "top": self.spin_top.value(), "hand": self.spin_hand.value(), "both": self.chk_both.isChecked(), "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0}

    def status(self):
        v = self.values()
        k = v["kind"]
        spiral = k >= SPIRAL
        for box, on in ((self.spin_go, not spiral), (self.spin_wide, not spiral), (self.spin_thick, k != SOLID), (self.spin_land, k == TURN), (self.spin_gap, k == TURN), (self.spin_outer, spiral), (self.spin_pole, spiral), (self.spin_step, spiral), (self.spin_top, spiral), (self.chk_both, not spiral)):
            box.setEnabled(on)
        if spiral and v["outer"] < v["pole"] + 600:
            return [], [t("外側の直径を、中心柱より 600 mm 以上 大きくしてください。", "Make the outer diameter at least 600 mm larger than the column.")], False
        p = plan(v)
        if p["n"] > 120 or k == TURN and p["n"] < 4:
            return [], [t("段の数が合いません。高さか、1段の高さを変えてください（折り返しは4段から、全体で120段まで）。", "The number of steps does not work. Change the height or riser (U-turn from 4 steps, 120 at most).")], False
        good, notes = True, []
        if k == TURN and v["land"] < p["go"]:
            return [], [t("踊り場の奥行きを、踏面より長くしてください。", "Make the landing deeper than a tread.")], False
        self.volume = concrete(p)
        lines = ["<b>" + t(f"{p['n']} 段、1段の高さ {p['r']:.1f} mm、踏面 {p['go']:.0f} mm", f"{p['n']} risers of {p['r']:.1f} mm, treads {p['go']:.0f} mm") + "</b>"]
        if spiral:
            lines.append(t(f"回る角度 {v['step'] * (p['n'] - 1) + v['top']:.0f}度、通る幅 {p['wide']:.0f} mm。踏面は、柱から 300 mm の所の長さです。", f"Turns {v['step'] * (p['n'] - 1) + v['top']:.0f} degrees, clear width {p['wide']:.0f} mm. Tread depth is measured 300 mm from the column."))
            if v["step"] * p["n"] > 360:
                lines.append(t(f"頭の上のあき {p['head']:.0f} mm", f"Headroom {p['head']:.0f} mm"))
                if p["head"] < 2000:
                    notes.append("<b>" + t("頭の上のあきが 2 m より小さく、頭をぶつけます。1段の角度を小さくしてください。", "Headroom is under 2 m. Use a smaller angle per step.") + "</b>")
        else:
            lines.append(t(f"こう配 {math.degrees(p['slope']):.1f}度、水平の長さ {p['run'] + (v['land'] if k == TURN else 0):,.0f} mm", f"Slope {math.degrees(p['slope']):.1f} degrees, horizontal length {p['run'] + (v['land'] if k == TURN else 0):,.0f} mm"))
        lines.append(t(f"コンクリート {self.volume / 1e9:.3f} m³（約 {self.volume / 1e9 * 2.4:.2f} t、鉄筋込み）", f"Concrete {self.volume / 1e9:.3f} m³ (about {self.volume / 1e9 * 2.4:.2f} t with rebar)"))
        feel = 2 * p["r"] + p["go"]
        if not 550 <= feel <= 650:
            notes.append(t(f"1段の高さ×2＋踏面 = {feel:.0f} mm。550～650 mm が、上りやすいめやすです。", f"Twice the riser plus the tread = {feel:.0f} mm. 550 to 650 mm is comfortable."))
        rule = RULES[self.combo_rule.currentIndex()]
        if rule:
            bad = []
            if p["wide"] < rule[0]:
                bad.append(t(f"幅 {rule[0]} mm 以上", f"width {rule[0]} mm or more"))
            if p["r"] > rule[1]:
                bad.append(t(f"1段の高さ {rule[1]} mm 以下", f"riser {rule[1]} mm or less"))
            if p["go"] < rule[2]:
                bad.append(t(f"踏面 {rule[2]} mm 以上", f"tread {rule[2]} mm or more"))
            tall = p["n1"] * p["r"] if k == TURN else v["high"]
            if tall > rule[3]:
                bad.append(t(f"高さ {rule[3] / 1000:g} m 以内ごとに踊り場", f"a landing every {rule[3] / 1000:g} m of height"))
            if bad:
                notes.append("<b>" + t("建築基準法施行令の寸法に合いません: ", "Does not meet the Japanese building code: ") + t("、", ", ").join(bad) + "</b>")
            else:
                lines.append(t("建築基準法施行令 第23条・第24条の、幅・段の高さ・踏面・踊り場の寸法に合っています。", "Meets the width, riser, tread and landing sizes of the Japanese building code (Articles 23 and 24)."))
        if k in (SLAB, TURN) and v["thick"] < 120 or k == SPIRAL and v["thick"] < 60:
            notes.append(t("薄いので、強さを必ず確かめてください。", "This is thin. Be sure to check its strength."))
        notes.append(t("鉄筋と強さは計算していません。建てる前に、建築士と、市や県の条例を確かめてください。", "Rebar and strength are not calculated. Check with an architect and local rules before building."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        grey, blue, dark = (206, 206, 200), (110, 125, 145), (170, 170, 165)
        if p["kind"] < SPIRAL:
            rows = [q for q, _y in flights(p)]
            top = p["high"] + p["hand"] * 1.05
            right = p["run"] + (p["land"] if p["kind"] == TURN else 0)
            left = min(0, p["run"] - p["n2"] * p["go"])
            place, k = Kit.fit([(left, 0), (right, top)], width, height)
            if p["kind"] == TURN:
                h = p["n1"] * p["r"]
                Kit.polygon(painter, place, rows[1], dark)
                Kit.polygon(painter, place, Kit.box(p["run"], h - p["drop"], p["run"] + p["land"], h), grey)
            Kit.polygon(painter, place, rows[0], grey)
            if p["hand"] and p["n1"] > 2:
                a, b = (0.5 * p["go"], p["r"]), ((p["n1"] - 0.5 - (p["kind"] == TURN)) * p["go"], (p["n1"] - (p["kind"] == TURN)) * p["r"])
                Kit.polyline(painter, place, [a, (a[0], a[1] + p["hand"]), (b[0], b[1] + p["hand"]), b], blue, 3)
                if p["kind"] == TURN and p["n2"] > 2:
                    h = p["n1"] * p["r"]
                    c = (p["run"] - (p["n2"] - 0.5) * p["go"], h + p["n2"] * p["r"] + p["hand"])
                    Kit.polyline(painter, place, [(b[0], b[1] + p["hand"]), (p["run"] + 60, h + p["hand"]), (p["run"] - 0.5 * p["go"], h + p["r"] + p["hand"]), c], blue, 3)
            Kit.polyline(painter, place, [(-right, 0), (2 * right, 0)], (90, 90, 90), 2)
            return
        R, rp = p["R"], p["rp"]                      # らせんは、上から見た図
        place, k = Kit.fit([(-R, -R), (R, R)], width, height)
        many = treads(p)
        for n, (a, b, _z, top) in enumerate(many):
            f = 0.62 + 0.38 * n / max(len(many) - 1, 1)
            ring = [(r * math.cos(c), r * math.sin(c)) for r, cs in ((rp, range(9)), (R, range(8, -1, -1))) for c in (a + (b - a) * i / 8 for i in cs)]
            Kit.polygon(painter, place, ring, tuple(int(c * f) for c in (222, 222, 216)))
            if (n + 1) % 2 or n == len(many) - 1:
                Kit.words(painter, place, k, (rp + R) / 2 * math.cos((a + b) / 2), (rp + R) / 2 * math.sin((a + b) / 2), R * 0.2, R * 0.11, str(n + 1))
        Kit.polygon(painter, place, Kit.circle(0, 0, rp, 40), (150, 152, 150))


class Tool_MakeStairs:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "stairs.png"), "MenuText": "階段を作る",
                "ToolTip": "コンクリートの階段を作ります。まっすぐ（床版・中まで詰まった形）、踊り場で折り返す形、らせん階段2種類です。高さから段の数を決め、コンクリートの量と、建築基準法の寸法に合うかを示します"}

    def Activated(self):
        dlg = StairsDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            made = Kit.create(t("階段を作る", "Concrete Stairs"), "Stairs", lambda step: build(v, step), checked=True)
            if made and hasattr(made[0], "addProperty"):
                made[0].addProperty("App::PropertyFloat", "ConcreteStairs_m3", "Stairs", "")
                made[0].ConcreteStairs_m3 = round(concrete(plan(v)) / 1e9, 5)


FreeCADGui.addCommand("Construction_MakeStairs", Tool_MakeStairs())

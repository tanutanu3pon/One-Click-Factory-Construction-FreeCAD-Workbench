# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Art/MakeClayTool.py
"""粘土工作の道具を作る: 両側の先を選べるヘラと棒、のばし棒、スタンプ。先は子ども向けに、とがらせない

ヘラは平らに寝かせた形で考える。x が長さの向き、下の面が z = 0
"""
import math

import FreeCAD
import FreeCADGui
import Part

import Core.Charm as Charm
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

STICK, SET, ROLLER, STAMP = range(4)
FLAT, ROUND, KNIFE, POINT, COMB, LOOP, BALL, PLAIN = range(8)
SMOOTH, GROOVE, RINGS, DOTS = range(4)
STAR, HEART, FLOWER, DONUT, PAW, STRIPE, LETTER = range(7)
WHO = ((130, 15, 10), (150, 13, 8), (170, 11, 7))    # 長さ・持つ所の幅・厚み（小さい子・小学生・大人）
PAIRS = ((FLAT, POINT), (ROUND, BALL), (KNIFE, COMB), (LOOP, PLAIN))
EDGE = {FLAT: 1.6, ROUND: 1.6, KNIFE: 1.6, COMB: 3.0, LOOP: 2.6, POINT: 4.0}       # 先のいちばん薄い所
COLORS = ((0.96, 0.62, 0.30), (0.36, 0.68, 0.90), (0.48, 0.76, 0.44), (0.92, 0.50, 0.60))


def tip_names():
    return [t("平たいヘラ", "Flat spatula"), t("丸いヘラ", "Rounded spatula"), t("切るヘラ（ナイフの形）", "Cutting tool (knife shape)"), t("細い棒", "Thin stick"),
            t("くし（すじを付ける）", "Comb (makes lines)"), t("輪（けずる・かき出す）", "Loop (scrapes and hollows)"), t("丸い玉", "Ball"), t("なし（丸い端）", "None (rounded end)")]


def head(tip, p):
    """片側の先。(長さ, 輪郭の部品, 穴)。持つ所との境目 (0, -幅/2) から、先を回って (0, 幅/2) まで"""
    w, L, half = p["grip"] / 2, p["tip_long"], p["tip_wide"] / 2
    if tip == PLAIN:
        return w, [("arc", (w, 0.0), (0.0, w))], []

    def flare(to, far):
        """持つ所の幅から to まで、なめらかに変える（下側の線）"""
        return [(far * u, -(w + (to - w) * (3 * u * u - 2 * u ** 3))) for u in (i / 6 for i in range(1, 7))]
    back = lambda low: [(x, -y) for x, y in reversed(low)][1:] + [(0.0, w)]
    if tip == KNIFE:
        bend = (0.66 * L, 0.55 * w)
        return L, [("line", (L - 2.5, -w)), ("arc", (L - 2.5 + 2.5 * math.sin(math.pi / 4), -w + 2.5 - 2.5 * math.cos(math.pi / 4)), (L, -w + 2.5)), ("arc", bend, (0.12 * L, w)), ("line", (0.0, w))], []
    if tip in (POINT, BALL):
        r = 2.2 if tip == POINT else min(0.55 * p["ball"] / 2, w, 4.0)
        end = L - r if tip == POINT else L - p["ball"] / 2
        low = flare(r, end)
        return L, [("curve", low), ("arc", (end + r, 0.0), (end, r)), ("curve", back(low))], []
    if tip == COMB:
        tooth, slot, deep = 2.6, 2.2, min(9.0, 0.3 * L)
        n = max(3, int((2 * half + slot) // (tooth + slot)))
        half = (n * tooth + (n - 1) * slot) / 2
        low = flare(half, 0.5 * L)
        out, r, q = [("curve", low)], tooth / 2, slot / 2
        for i in range(n):
            y = -half + i * (tooth + slot)
            out += [("line", (L - r, y)), ("arc", (L, y + r), (L - r, y + tooth))]
            if i < n - 1:
                out += [("line", (L - deep + q, y + tooth)), ("arc", (L - deep, y + tooth + q), (L - deep + q, y + tooth + slot))]
        return L, out + [("line", (0.5 * L, half)), ("curve", back(low))], []
    if tip == FLAT:
        c = min(3.0, 0.3 * half)
        k = c * (1 - math.sqrt(0.5))
        low = flare(half, 0.55 * L)
        return L, [("curve", low), ("line", (L - c, -half)), ("arc", (L - k, -half + k), (L, -half + c)), ("line", (L, half - c)), ("arc", (L - k, half - k), (L - c, half)), ("line", (0.55 * L, half)), ("curve", back(low))], []
    half = min(half, 0.45 * L)                       # 丸いヘラと輪。先は半円
    far = min(0.55 * L, L - half)
    low = flare(half, far)
    path = [("curve", low), ("line", (L - half, -half)), ("arc", (L, 0.0), (L - half, half)), ("line", (far, half)), ("curve", back(low))]
    return L, path, [("round", L - half, 0.0, half - 3.0)] if tip == LOOP else []


def stick_plan(v, tips):
    """両側の先をつないだ、1本の輪郭"""
    right, left = head(tips[0], v), head(tips[1], v)
    hold = max(v["long"] - right[0] - left[0], 30.0)
    w = v["grip"] / 2
    a = (hold + left[0] - right[0]) / 2              # 全体の中央が原点
    b = a - hold
    path = [("line", (a, -w))] + Charm.moved(right[1], a) + [("line", (b, w))] + Charm.moved(left[1], b, 0, math.pi)
    holes = [Charm.moved(h, a) for h in right[2]] + [Charm.moved(h, b, 0, math.pi) for h in left[2]]
    return {"path": path, "holes": holes, "hold": hold, "total": hold + right[0] + left[0], "mid": (a + b) / 2, "ends": ((tips[0], 1, right[0], a), (tips[1], -1, left[0], -b))}


def stick(v, tips, name=""):
    """ヘラを1本。中央が原点"""
    q, T = stick_plan(v, tips), v["thick"]
    body = Charm.flat(q["path"], q["holes"], T)
    body = Kit.soften(body, [e for e in body.Edges if e.BoundBox.ZMin > T - 1e-3], 0.9, True)
    body = Kit.soften(body, [e for e in body.Edges if e.BoundBox.ZMax < 1e-3], 0.4, True)
    wide, cuts, balls = max(v["tip_wide"], v["grip"]) + 10, [], []
    for tip, side, long_, root in q["ends"]:          # root = 中央から、持つ所の端まで
        if tip in EDGE and EDGE[tip] < T - 0.3:      # 先へ向かって、上の面を斜めにけずる
            x0, x1, e = root + 0.3 * long_, root + long_, EDGE[tip]
            k = (T - e) / (x1 - x0)
            ring = [vec(side * x, -wide / 2, z) for x, z in ((x0 - 1 / k, T + 1), (x1 + 5, e - 5 * k), (x1 + 5, T + 1))]
            cuts.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, wide, 0)))
        if tip == BALL:                              # 玉の底を少し平らにして、印刷台に付ける
            r = v["ball"] / 2
            x = side * (root + long_ - r)
            ball = Part.makeSphere(r, vec(x, 0, 0.76 * r))
            balls.append(ball.cut(Part.makeBox(4 * r, 4 * r, 2 * r, vec(x - 2 * r, -2 * r, -2 * r))))
    body = Kit.carve(body, cuts)
    body = Kit.join(body, balls)
    if name:
        letters = Kit.text_solids(name, 0.8 * q["hold"], 0.55 * v["grip"], 2.0)
        for solid in letters:
            solid.translate(vec(q["mid"], 0, T - 0.7))
        body = Kit.carve(body, letters)
    return body


def roller(v):
    """のばし棒。立てて印刷する。両端の輪で、粘土の厚みがそろう"""
    R, L, g = v["fat"] / 2, v["roll"], v["even"]
    side = [(0, 0), (R + g - 1.5, 0), (R + g, 1.5)]
    if g > 0:
        side += [(R + g, 8), (R, 8 + g), (R, L - 8 - g), (R + g, L - 8)]
    side += [(R + g, L - 1.5), (R + g - 1.5, L), (0, L)]
    ring = [vec(x, 0, z) for x, z in side]
    body = Part.Face(Part.makePolygon(ring + ring[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)
    low, high = (11 + g, L - 11 - g) if g > 0 else (6, L - 6)
    tools = []
    if v["pattern"] == GROOVE:
        n = max(8, int(2 * math.pi * R / 7))
        for i in range(n):
            a = 2 * math.pi * (i + 0.5) / n
            tools.append(Part.makeCylinder(1.5, high - low, vec((R + 0.5) * math.cos(a), (R + 0.5) * math.sin(a), low)))
    elif v["pattern"] == RINGS:
        n = max(2, int((high - low) / 8))
        for i in range(n):
            z = low + (high - low) * (i + 0.5) / n
            cut = [vec(R - 1.4, 0, z), vec(R + 1, 0, z - 2.4), vec(R + 1, 0, z + 2.4)]                 # 45度のみぞ。支えなしで印刷できる
            tools.append(Part.Face(Part.makePolygon(cut + cut[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 360))
    elif v["pattern"] == DOTS:
        r = max(3.0, (2 * math.pi * R * (high - low) / 72) ** 0.5 / 3.2)                              # 多くても 72 個ほど
        rows, n = max(1, int((high - low) / (2.9 * r))), max(4, int(2 * math.pi * R / (3.2 * r)))
        for j in range(rows):
            z = low + (high - low) * (j + 0.5) / rows
            for i in range(n):
                a = 2 * math.pi * (i + 0.5 * (j % 2) + 0.25) / n
                tools.append(Part.makeSphere(r, vec((R + r - 1.4) * math.cos(a), (R + r - 1.4) * math.sin(a), z)))
    return Kit.carve(body, tools)


def picture(v):
    """スタンプの模様。[(外の輪郭, 穴), ...]"""
    s, kind = v["face"], v["mark"]
    if kind == STAR:
        ring = [((s / 2 if i % 2 == 0 else 0.23 * s) * math.cos(math.pi / 2 + math.pi * i / 5), (s / 2 if i % 2 == 0 else 0.23 * s) * math.sin(math.pi / 2 + math.pi * i / 5)) for i in range(10)]
        return [(Charm.polygon(ring), [])]
    if kind == HEART:
        return [(Charm.heart(0.92 * s), [])]
    if kind == FLOWER:
        return [(Charm.blossom(s / 2), [("round", 0, 0, 0.12 * s)])]
    if kind == DONUT:
        return [(("round", 0, 0, s / 2), [("round", 0, 0, 0.34 * s)]), (("round", 0, 0, 0.16 * s), [])]
    if kind == PAW:
        pad = [(0.25 * s * math.cos(2 * math.pi * i / 16), -0.16 * s + (0.19 + 0.03 * math.cos(4 * math.pi * i / 16)) * s * math.sin(2 * math.pi * i / 16)) for i in range(16)]
        toes = [(-0.34, 0.06, 0.085), (-0.13, 0.24, 0.1), (0.13, 0.24, 0.1), (0.34, 0.06, 0.085)]
        return [(("loop", pad), [])] + [(("round", x * s, y * s, r * s), []) for x, y, r in toes]
    n, out = 4, []                                   # しま
    for i in range(n):
        x = (i - (n - 1) / 2) * 0.23 * s
        y = math.sqrt((s / 2) ** 2 - (abs(x) + 0.06 * s) ** 2)
        out.append((Charm.polygon(Kit.box(x - 0.06 * s, -y, x + 0.06 * s, y)), []))
    return out


def stamp(v):
    """スタンプ。持つ所を下にして立てて印刷する"""
    R, r, H = v["face"] / 2 + 1.5, max(7.0, min(v["face"] / 2, 9.0)), 42.0
    up = max(R - r, 0.0)                             # 45度で広げて、支えなしで印刷する
    side = [(0, 0), (r - 1.5, 0), (r, 1.5), (r, H - 3 - up)] + ([(R, H - 3)] if up > 0.01 else []) + [(max(R, r), H), (0, H)]
    ring = [vec(x, 0, z) for x, z in side]
    body = Part.Face(Part.makePolygon(ring + ring[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)
    if v["mark"] == LETTER:
        raised = []
        for solid in Kit.text_solids(v["letter"], 0.78 * v["face"], 0.74 * v["face"], v["relief"] + 0.3):
            solid = solid.mirror(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(1, 0, 0))                  # 押すと正しい向きになる
            solid.translate(vec(0, 0, H - 0.3))
            raised.append(solid)
    else:
        raised = [Charm.flat(outer, holes, v["relief"] + 0.3, H - 0.3) for outer, holes in picture(v)]
    return Kit.join(body, raised)


def build(v, step=None):
    names = tip_names()
    if v["kind"] == STICK:
        return [("ClayTool", t("粘土のヘラ", "Clay tool"), stick(v, v["tips"], v["name"]), COLORS[0])]
    if v["kind"] == SET:
        made, gap = [], max(v["tip_wide"], v["grip"]) + 5
        for i, tips in enumerate(PAIRS):
            body = stick(v, tips, v["name"])
            body.translate(vec(0, (1.5 - i) * gap, 0))
            made.append((f"ClayTool{i + 1}", f"{names[tips[0]]} / {names[tips[1]]}", body, COLORS[i]))
            if step:
                step(20 * (i + 1))
        return made
    if v["kind"] == ROLLER:
        return [("ClayRoller", t("粘土ののばし棒", "Clay rolling pin"), roller(v), COLORS[1])]
    return [("ClayStamp", t("粘土のスタンプ", "Clay stamp"), stamp(v), COLORS[2])]


class ClayToolDialog(Kit.KitDialog):
    PICTURE = (420, 300)

    def __init__(self, parent=None):
        super(ClayToolDialog, self).__init__(t("粘土の道具作成", "Clay Tools"), parent)
        self.combo_kind = self.combo(t("作る物:", "Make:"), [t("ヘラ・棒（両側の先を選ぶ）", "Modeling stick (choose both ends)"), t("おすすめセット（4本）", "Recommended set (4 sticks)"), t("のばし棒", "Rolling pin"), t("スタンプ", "Stamp")], SET)
        self.page(t("ヘラ・棒", "Sticks"))
        self.left.removeWidget(self.tabs)            # 「作る物」を、ページより上に置く
        self.left.insertWidget(1, self.tabs)
        self.combo_who = self.combo(t("使う人:", "For:"), [t("小さい子（6才くらいまで）", "Small children (up to about 6)"), t("小学生", "School children"), t("大人", "Adults")], 1)
        self.combo_one = self.combo(t("片側の先:", "First end:"), tip_names(), FLAT)
        self.combo_two = self.combo(t("反対側の先:", "Other end:"), tip_names(), POINT)
        self.spin_long = self.spin(t("全体の長さ:", "Total length:"), WHO[1][0], 90, 230, 5)
        self.spin_grip = self.spin(t("持つ所の幅:", "Grip width:"), WHO[1][1], 8, 22, 1)
        self.spin_thick = self.spin(t("厚み:", "Thickness:"), WHO[1][2], 5, 14, 0.5)
        self.spin_tip_wide = self.spin(t("先の幅:", "Tip width:"), 20, 12, 45, 1)
        self.spin_tip_long = self.spin(t("先の長さ:", "Tip length:"), 42, 30, 70, 1)
        self.spin_ball = self.spin(t("玉の直径:", "Ball diameter:"), 12, 8, 25, 1)
        self.line_name = self.line(t("彫る名前:", "Name to engrave:"), t("空なら彫りません", "Leave empty for none"), "", 12)
        self.page(t("のばし棒", "Rolling pin"))
        self.spin_roll = self.spin(t("長さ:", "Length:"), 150, 60, 250, 5)
        self.spin_fat = self.spin(t("太さ:", "Diameter:"), 28, 18, 60, 1)
        self.spin_even = self.spin(t("粘土の厚みをそろえる輪（0 でなし）:", "Rings for an even clay thickness (0 = none):"), 4, 0, 12, 0.5)
        self.combo_pattern = self.combo(t("模様:", "Pattern:"), [t("なし（なめらか）", "None (smooth)"), t("たてのすじ", "Lengthwise lines"), t("輪のすじ", "Rings"), t("水玉", "Dots")])
        self.page(t("スタンプ", "Stamp"))
        self.combo_mark = self.combo(t("模様:", "Pattern:"), [t("星", "Star"), t("ハート", "Heart"), t("花", "Flower"), t("二重丸", "Double circle"), t("足あと", "Paw print"), t("しま", "Stripes"), t("文字", "Letters")])
        self.line_letter = self.line(t("スタンプの文字:", "Stamp letters:"), t("例: あ、A、たろう", "e.g. A, Ken"), t("あ", "A"), 6)
        self.spin_face = self.spin(t("模様の大きさ:", "Pattern size:"), 24, 14, 50, 1)
        self.spin_relief = self.spin(t("模様の高さ:", "Pattern height:"), 3, 1, 6, 0.5)
        self.combo_who.currentIndexChanged.connect(self.pick_who)
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.start()

    def pick_who(self, *_args):
        for box, value in zip((self.spin_long, self.spin_grip, self.spin_thick), WHO[self.combo_who.currentIndex()]):
            box.setValue(value)

    def pick_kind(self, *_args):
        self.tabs.setCurrentIndex(max(self.combo_kind.currentIndex() - 1, 0))

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "tips": (self.combo_one.currentIndex(), self.combo_two.currentIndex()), "long": self.spin_long.value(), "grip": self.spin_grip.value(), "thick": self.spin_thick.value(),
                "tip_wide": self.spin_tip_wide.value(), "tip_long": self.spin_tip_long.value(), "ball": self.spin_ball.value(), "name": self.line_name.text().strip(),
                "roll": self.spin_roll.value(), "fat": self.spin_fat.value(), "even": self.spin_even.value(), "pattern": self.combo_pattern.currentIndex(),
                "mark": self.combo_mark.currentIndex(), "letter": self.line_letter.text().strip(), "face": self.spin_face.value(), "relief": self.spin_relief.value()}

    def status(self):
        v = self.values()
        kind = v["kind"]
        for box in (self.combo_one, self.combo_two):
            box.setEnabled(kind == STICK)
        for box in (self.combo_who, self.spin_long, self.spin_grip, self.spin_thick, self.spin_tip_wide, self.spin_tip_long, self.spin_ball, self.line_name):
            box.setEnabled(kind in (STICK, SET))
        for box in (self.spin_roll, self.spin_fat, self.spin_even, self.combo_pattern):
            box.setEnabled(kind == ROLLER)
        for box in (self.combo_mark, self.spin_face, self.spin_relief):
            box.setEnabled(kind == STAMP)
        self.line_letter.setEnabled(kind == STAMP and v["mark"] == LETTER)
        lines, notes, good = [], [], True
        if kind in (STICK, SET):
            total = max(stick_plan(v, tips)["total"] for tips in (PAIRS if kind == SET else (v["tips"],)))
            lines.append("<b>" + t(f"長さ {total:.0f} mm・持つ所 {v['grip']:.0f} × {v['thick']:.0f} mm", f"{total:.0f} mm long, grip {v['grip']:.0f} x {v['thick']:.0f} mm") + "</b>")
            lines.append(t("寝かせたまま、支えなしで印刷できます。横の向きに積むので、折れにくくなります。", "Print them lying flat, without supports. This also makes them harder to snap."))
            if total > v["long"] + 0.5:
                notes.append(t(f"持つ所が短くなりすぎないように、長さを {total:.0f} mm にします。", f"The length is set to {total:.0f} mm to leave enough room for the grip."))
        elif kind == ROLLER:
            wide = v["fat"] + 2 * v["even"]
            lines.append("<b>" + t(f"長さ {v['roll']:.0f} mm・太さ {wide:.0f} mm", f"{v['roll']:.0f} mm long, {wide:.0f} mm thick") + "</b>")
            if v["even"] > 0:
                lines.append(t(f"両端の輪が台に当たり、粘土が {v['even']:.1f} mm の厚みにそろいます。のばせる幅は約 {v['roll'] - 2 * (8 + v['even']):.0f} mm です。", f"The end rings touch the table, so the clay comes out {v['even']:.1f} mm thick, up to about {v['roll'] - 2 * (8 + v['even']):.0f} mm wide."))
            lines.append(t("立てて印刷します。倒れないように、縁（ブリム）を付けてください。", "Print it standing up. Add a brim so that it does not fall over."))
        else:
            lines.append("<b>" + t(f"模様 {v['face']:.0f} mm・高さ {42 + v['relief']:.0f} mm", f"{v['face']:.0f} mm pattern, {42 + v['relief']:.0f} mm high") + "</b>")
            lines.append(t("模様を上にして立てて、支えなしで印刷できます。文字は、押すと正しい向きになります。", "Print it standing with the pattern up, without supports. Letters come out the right way round when stamped."))
            if v["mark"] == LETTER and not v["letter"]:
                notes.append(t("スタンプの文字を入れてください。", "Enter the letters for the stamp."))
                good = False
        notes.append(t("先は丸くしてありますが、ふちは紙やすりでなめらかにしてから渡してください。小さい子は、大人といっしょに使ってください。", "The tips are blunt, but sand the edges smooth before giving them to a child. Small children should use them with an adult."))
        notes.append(t("粘土用です。クッキーの生地など、食べる物には使わないでください。使ったあとは、ぬるま湯で洗います。熱い湯では曲がることがあります。", "For clay only, not for cookie dough or other food. Wash in lukewarm water, because hot water can bend them."))
        return lines, notes, good

    def paint(self, painter, width, height):
        v = self.values()
        colors = [tuple(int(130 + 125 * c) for c in color) for color in COLORS]
        white = (255, 255, 255)
        if v["kind"] in (STICK, SET):
            rows = PAIRS if v["kind"] == SET else (v["tips"],)
            gap = max(v["tip_wide"], v["grip"]) + 5
            plans = [stick_plan(v, tips) for tips in rows]
            far = max(q["total"] for q in plans) / 2 + 6
            place, k = Kit.fit([(-far, -gap * len(rows) / 2), (far, gap * len(rows) / 2)], width, height)
            for i, q in enumerate(plans):
                y = ((len(rows) - 1) / 2 - i) * gap
                Kit.polygon(painter, place, [(a, b + y) for a, b in Charm.points(q["path"])], colors[i])
                for hole in q["holes"]:
                    Kit.polygon(painter, place, [(a, b + y) for a, b in Charm.points(hole)], white)
                for tip, side, long_, root in q["ends"]:
                    if tip == BALL:
                        Kit.polygon(painter, place, Kit.circle(side * (root + long_ - v["ball"] / 2), y, v["ball"] / 2), colors[i])
                if v["name"]:
                    Kit.words(painter, place, k, q["mid"], y, 0.8 * q["hold"], 0.55 * v["grip"], v["name"])
        elif v["kind"] == ROLLER:
            R, L, g = v["fat"] / 2, v["roll"], v["even"]
            place, _k = Kit.fit([(0, -R - g), (L, R + g)], width, height)
            half = [(0, R + g), (8, R + g), (8 + g, R), (L - 8 - g, R), (L - 8, R + g), (L, R + g)]
            Kit.polygon(painter, place, half + [(x, -y) for x, y in reversed(half)], colors[1])
            a, b = (11 + g, L - 11 - g) if g > 0 else (6, L - 6)
            if v["pattern"] == GROOVE:
                for i in range(-3, 4):
                    Kit.polyline(painter, place, [(a, R * math.sin(i * 0.42)), (b, R * math.sin(i * 0.42))])
            elif v["pattern"] == RINGS:
                n = max(2, int((b - a) / 8))
                for i in range(n):
                    x = a + (b - a) * (i + 0.5) / n
                    Kit.polyline(painter, place, [(x, -R), (x, R)])
            elif v["pattern"] == DOTS:
                for i in range(8):
                    for j in range(3):
                        Kit.polygon(painter, place, Kit.circle(a + (b - a) * (i + 0.5) / 8, (j - 1) * 0.6 * R, min(0.2 * R, (b - a) / 24)), white)
        else:
            s = v["face"]
            place, k = Kit.fit([(-s / 2 - 3, -s / 2 - 3), (s / 2 + 3, s / 2 + 3)], width, height)
            Kit.polygon(painter, place, Kit.circle(0, 0, s / 2 + 1.5), (225, 240, 220))
            if v["mark"] == LETTER:
                Kit.words(painter, place, k, 0, 0, 0.78 * s, 0.74 * s, v["letter"])
            else:
                for outer, holes in picture(v):
                    Kit.polygon(painter, place, Charm.points(outer), colors[2])
                    for hole in holes:
                        Kit.polygon(painter, place, Charm.points(hole), (225, 240, 220))


class Tool_MakeClayTool:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "clay_tool.png"), "MenuText": "粘土の道具作成",
                "ToolTip": "粘土工作のヘラ、棒、くし、のばし棒、スタンプを作ります。両側の先を選べ、子どもの手に合う太さにでき、名前も彫れます"}

    def Activated(self):
        dlg = ClayToolDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("粘土の道具作成", "Clay Tools"), "ClayTool", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeClayTool", Tool_MakeClayTool())

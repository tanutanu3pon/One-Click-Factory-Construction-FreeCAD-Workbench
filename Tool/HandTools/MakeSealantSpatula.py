# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/HandTools/MakeSealantSpatula.py
"""シーリング（コーキング）をならすヘラを作る。目地の幅に合わせて、大きさの違う物を何本かまとめて作れる"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

FLAT, ROUND, SLANT, STEP, CORNER, BENT = range(6)
COLORS = ((0.95, 0.55, 0.20), (0.25, 0.62, 0.84), (0.42, 0.72, 0.38), (0.90, 0.78, 0.25), (0.70, 0.45, 0.75), (0.85, 0.38, 0.38))
PLAY = 0.6                                           # 段付きの先を、目地の幅より細くする分
SIDE = 8.0                                           # 段付きの、目地の両わきに当たる所の幅


def plan(v):
    p = dict(v)
    p["count"] = 1 if v["kind"] == CORNER else v["count"]
    p["widths"] = [v["width"] + i * v["step"] for i in range(p["count"])]
    p["radii"] = [v["radius"] + i * v["step"] for i in range(4)]     # 隅用の板の、四すみの丸み
    p["card"] = max(60.0, 2 * p["radii"][-1] + 24.0, p["radii"][-1] + p["radii"][-2] + 24.0)
    p["tip"] = min(v["tip"], v["thick"])
    return p


def grip(width):
    """持つ所の半分の幅"""
    return min(13.0, max(7.0, width * 0.42))


def outline(p, w):
    """平らなヘラの輪郭（Kit.make_face の path）。先が x=0、持つ所が x=長さ"""
    long, half, hand = p["long"], w / 2, grip(w)
    neck, join = long * 0.34, long * 0.48
    if p["kind"] == STEP:
        a, deep, wide = max(half - PLAY / 2, 0.8), p["deep"], half + SIDE
        head = [("line", (0, -a)), ("line", (deep, -a)), ("line", (deep, -wide)), ("line", (deep + 14, -wide))]
        tail = [("line", (deep + 14, wide)), ("line", (deep, wide)), ("line", (deep, a)), ("line", (0, a))]
        neck = max(neck, deep + 22)
        join = max(join, neck + 8)
    elif p["kind"] == ROUND:
        head, tail = [("arc", (0, 0), (half, -half))], [("line", (half, half))]
        neck = max(neck, half + 6)
        join = max(join, neck + 8)
    elif p["kind"] == SLANT:
        back = min(w * math.tan(math.radians(p["slant"])), long * 0.25)
        head, tail = [("line", (0, -half))], [("line", (back, half))]
    else:
        c = min(1.0, half * 0.3)                                     # 角で材料をひっかかないように、少し丸める
        d = c * (1 - math.sqrt(0.5))
        head = [("line", (0, -half + c)), ("arc", (d, -half + d), (c, -half))]
        tail = [("line", (c, half)), ("arc", (d, half - d), (0, half - c))]
    middle = [("line", (neck, -(half if p["kind"] != STEP else half + SIDE))), ("line", (join, -hand)), ("line", (long - hand, -hand)), ("arc", (long, 0), (long - hand, hand)), ("line", (join, hand)),
              ("line", (neck, half if p["kind"] != STEP else half + SIDE))]
    if p["kind"] == ROUND:
        return tail + head + middle
    return head + middle + tail


def number(text, wide, high, x, y, z, turn=0.0):
    """彫り込む数字"""
    out = []
    for s in Kit.text_solids(text, wide, high, 2.0):
        if turn:
            s.rotate(vec(0, 0, 0), vec(0, 0, 1), turn)
        out.append(s.translated(vec(x, y, z)))
    return out


def label(w):
    return f"{w:g}"


def flat(p, w):
    """寝かせて印刷するヘラ。下の面は平ら、先へ向かって上の面が薄くなる"""
    thick, long = p["thick"], p["long"]
    body = Kit.make_face(outline(p, w)).extrude(vec(0, 0, thick))
    slope = max(long * 0.3, (p["deep"] + 6.0) if p["kind"] == STEP else 0.0)
    wide = w + 2 * SIDE + 10
    tools = []
    if thick - p["tip"] > 0.05:
        side = Part.Face(Part.makePolygon([vec(-1, -wide, p["tip"]), vec(slope, -wide, thick), vec(slope, -wide, thick + 2), vec(-1, -wide, thick + 2), vec(-1, -wide, p["tip"])]))
        tools.append(side.extrude(vec(0, 2 * wide, 0)))
    hand = grip(w)
    tools.append(Part.makeCylinder(min(3.0, hand * 0.4), thick + 2, vec(long - hand, 0, -1)))
    if p["mark"]:
        tools += number(label(w), long * 0.2, hand * 1.1, long * 0.66, 0, thick - 0.6)
    return Kit.carve(body, tools)


def bent(p, w):
    """横から見た形を幅の分だけ押し出した、曲がったヘラ。せまい所でも手が壁に当たらない。横に倒して印刷する"""
    thick, long, rise = p["thick"], p["long"], p["rise"]
    a, b = long * 0.32, long * 0.32 + rise
    c = thick * math.tan(math.radians(22.5))
    points = [(0, 0), (a, 0), (b, rise), (long, rise), (long, rise + thick), (b - c, rise + thick), (a - c, thick), (a * 0.75, thick), (0, p["tip"])]
    body = Part.Face(Part.makePolygon([vec(x, y) for x, y in points + points[:1]])).extrude(vec(0, 0, w))
    inner = [e for e in body.Edges if len(e.Vertexes) == 2 and abs(e.Vertexes[0].Point.z - e.Vertexes[1].Point.z) > w * 0.9 and any(abs(e.Vertexes[0].Point.x - x) < 1e-3 and abs(e.Vertexes[0].Point.y - y) < 1e-3 for x, y in ((a, 0), (b, rise), (b - c, rise + thick), (a - c, thick)))]
    return Kit.soften(body, inner, min(4.0, rise * 0.4))


def card(p):
    """四すみの丸みが違う板。入隅（壁と床の角など）のシーリングを、選んだ丸みでならす"""
    s, thick, r = p["card"], p["thick"], p["radii"]
    corners = ((0, 0), (s, 0), (s, s), (0, s))
    k = 1 - math.sqrt(0.5)
    path = []
    for (x, y), q, (dx, dy), (ex, ey) in zip(corners, r, ((0, 1), (-1, 0), (0, -1), (1, 0)), ((1, 0), (0, 1), (-1, 0), (0, -1))):
        path.append(("line", (x + dx * q, y + dy * q)))
        path.append(("arc", (x + (dx + ex) * q * k, y + (dy + ey) * q * k), (x + ex * q, y + ey * q)))
    body = Kit.make_face(path).extrude(vec(0, 0, thick))
    top = [e for e in body.Edges if all(abs(v.Point.z - thick) < 1e-3 for v in e.Vertexes)]
    body = Kit.soften(body, top, max(thick - p["tip"], 0.2), True)
    tools = [Part.makeCylinder(min(9.0, s * 0.15), thick + 2, vec(s / 2, s / 2, -1))]
    if p["mark"]:
        for (x, y), q in zip(corners, r):
            d = (q * 0.3 + 12.0) / math.sqrt(2) * 1.25
            tools += number("R" + label(q), 11, 5.5, x + (d if x == 0 else -d), y + (d if y == 0 else -d), thick - 0.6)
    return Kit.carve(body, tools)


def build(p, step=None):
    if p["kind"] == CORNER:
        return [("SealantSpatula", t("隅用のヘラ", "Corner spatula"), card(p), COLORS[0])]
    out, y = [], 0.0
    for i, w in enumerate(p["widths"]):
        half = max(w / 2 + (SIDE if p["kind"] == STEP else 0.0), grip(w))
        shape = bent(p, w) if p["kind"] == BENT else flat(p, w)
        room = (p["rise"] + p["thick"]) if p["kind"] == BENT else 2 * half
        shape.translate(vec(0, y if p["kind"] == BENT else y + half, 0))
        y += room + 6.0
        out.append((f"SealantSpatula_{i + 1}", t(f"ヘラ {label(w)} mm", f"Spatula {label(w)} mm"), shape, COLORS[i % len(COLORS)]))
        if step:
            step(20 + 70 * (i + 1) / p["count"])
    return out


class SealantSpatulaDialog(Kit.KitDialog):
    PICTURE = (440, 320)

    def __init__(self, parent=None):
        super(SealantSpatulaDialog, self).__init__(t("シーリング用ヘラ作成", "Sealant Spatulas"), parent)
        self.combo_kind = self.combo(t("ヘラの種類:", "Spatula type:"), [
            t("平ベラ（先がまっすぐ）", "Flat (straight tip)"), t("丸ベラ（先が半円）", "Round (half-circle tip)"), t("斜めベラ（先が斜め）", "Slanted tip"),
            t("段付きベラ（深さをそろえる）", "Stepped (sets the depth)"), t("隅用の板（四すみの丸みが違う）", "Corner card (four radii)"), t("曲がりベラ（せまい所用）", "Offset (for tight places)")])
        self.spin_width = self.spin(t("いちばん細い幅（目地の幅）:", "Smallest width (joint width):"), 8, 3, 80, 1)
        self.spin_count = self.whole(t("作る本数:", "Number of pieces:"), 4, 1, 6)
        self.spin_step = self.spin(t("1本ごとに増やす大きさ:", "Size increase per piece:"), 2, 0.5, 20, 0.5)
        self.spin_radius = self.spin(t("隅用のいちばん小さい丸み:", "Smallest corner radius:"), 4, 1, 25, 1)
        self.spin_long = self.spin(t("ヘラの長さ:", "Length:"), 140, 80, 220, 5)
        self.spin_thick = self.spin(t("持つ所の厚さ:", "Handle thickness:"), 4, 1.6, 8, 0.2)
        self.spin_tip = self.spin(t("先の厚さ:", "Tip thickness:"), 0.8, 0.4, 3, 0.1)
        self.spin_slant = self.spin(t("先の斜めの角度:", "Tip slant angle:"), 30, 10, 60, 5, "°", 0)
        self.spin_deep = self.spin(t("目地へ入る深さ:", "Depth into the joint:"), 5, 1, 30, 0.5)
        self.spin_rise = self.spin(t("曲げて持ち上げる高さ:", "Offset height:"), 18, 6, 40, 1)
        self.chk_mark = self.check(t("大きさの数字を彫る", "Engrave the size"), True)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "width": self.spin_width.value(), "count": self.spin_count.value(), "step": self.spin_step.value(), "radius": self.spin_radius.value(),
                "long": self.spin_long.value(), "thick": self.spin_thick.value(), "tip": self.spin_tip.value(), "slant": self.spin_slant.value(), "deep": self.spin_deep.value(),
                "rise": self.spin_rise.value(), "mark": self.chk_mark.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        kind = p["kind"]
        for box, on in ((self.spin_width, kind != CORNER), (self.spin_count, kind != CORNER), (self.spin_step, kind == CORNER or p["count"] > 1), (self.spin_radius, kind == CORNER), (self.spin_long, kind != CORNER),
                        (self.spin_slant, kind == SLANT), (self.spin_deep, kind == STEP), (self.spin_rise, kind == BENT), (self.chk_mark, kind != BENT)):
            box.setEnabled(on)
        if kind == CORNER:
            lines = ["<b>" + t("四すみの丸み: ", "Corner radii: ") + " / ".join(f"R{label(r)}" for r in p["radii"]) + "</b>", t(f"板の大きさ: {p['card']:.0f} × {p['card']:.0f} mm", f"Card size: {p['card']:.0f} x {p['card']:.0f} mm")]
            use = t("壁と床の角などに板を立てて当て、手前へ引いてならします。", "Hold the card upright in the inside corner and pull it toward you.")
        else:
            lines = ["<b>" + t("幅: ", "Widths: ") + " / ".join(label(w) for w in p["widths"]) + " mm</b>"]
            use = {FLAT: t("サッシまわりなどの平らな仕上げに使います。", "For flat finishes, such as around window frames."), ROUND: t("目地を少しへこませた、丸い仕上げに使います。", "For a slightly hollow, rounded finish."),
                   SLANT: t("すみや、段のある所の仕上げに使います。", "For edges and stepped places."), STEP: t("肩を目地の両わきに当てて引くと、深さがそろいます。先の幅は目地より 0.6 mm 細くします。", "Run the shoulders along both sides of the joint for an even depth. The tip is 0.6 mm narrower than the joint."),
                   BENT: t("手が壁に当たるせまい所で使います。", "For tight places where your hand would touch the wall.")}[kind]
        lines += [use, t("横に倒して印刷します。", "Print it lying on its side.") if kind == BENT else t("平らな面を下にして印刷します。下の面が、ならす面です。", "Print with the flat side down. That side smooths the sealant."),
                  t("PP や PETG は材料が付きにくく、しなりもあります。先を紙やすりでなめらかにすると、きれいに仕上がります。", "PP and PETG resist sticking and flex a little. Sand the tip smooth for a clean finish.")]
        notes, good = [], True
        if v["tip"] > v["thick"]:
            notes.append(t("先の厚さを、持つ所の厚さまでにします。", "The tip is limited to the handle thickness."))
        if p["tip"] < 0.6:
            notes.append(t("先が 0.6 mm より薄いと、欠けやすくなります。", "A tip under 0.6 mm chips easily."))
        if kind in (ROUND, FLAT, SLANT, STEP) and max(p["widths"]) > p["long"] * 0.6:
            notes.append(t("幅が長さのわりに大きすぎます。長くするか、本数か幅を減らしてください。", "Too wide for its length. Make it longer, or reduce the width or the number."))
            good = False
        if kind == STEP and p["deep"] > p["long"] * 0.2:
            notes.append(t("目地へ入る深さが、長さのわりに深すぎます。", "The depth is too large for this length."))
            good = False
        if kind == BENT and p["rise"] + p["thick"] > p["long"] * 0.32:
            notes.append(t("曲げが大きすぎます。長くするか、持ち上げる高さを減らしてください。", "The offset is too large. Make it longer or reduce the offset."))
            good = False
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        if p["kind"] == CORNER:
            s = p["card"]
            place, _k = Kit.fit([(0, 0), (s, s)], width, height)
            ring = []
            for (x, y), r, a in zip(((0, 0), (s, 0), (s, s), (0, s)), p["radii"], (180, 270, 0, 90)):
                cx, cy = (r if x == 0 else s - r), (r if y == 0 else s - r)
                ring += [(cx + r * math.cos(math.radians(a + 90 * i / 10)), cy + r * math.sin(math.radians(a + 90 * i / 10))) for i in range(11)]
            Kit.polygon(painter, place, ring, (242, 165, 95))
            Kit.polygon(painter, place, [(s / 2 + s * 0.15 * math.cos(i / 24 * math.pi), s / 2 + s * 0.15 * math.sin(i / 24 * math.pi)) for i in range(48)], (255, 255, 255))
            return
        rows, y = [], 0.0
        for w in p["widths"]:
            if p["kind"] == BENT:
                a, b, c = p["long"] * 0.32, p["long"] * 0.32 + p["rise"], p["thick"] * math.tan(math.radians(22.5))
                ring = [(0, 0), (a, 0), (b, p["rise"]), (p["long"], p["rise"]), (p["long"], p["rise"] + p["thick"]), (b - c, p["rise"] + p["thick"]), (a - c, p["thick"]), (a * 0.75, p["thick"]), (0, p["tip"])]
                rows.append([(q[0], q[1] + y) for q in ring])
                y += p["rise"] + p["thick"] + 6
                continue
            ring, now = [], None
            for q in outline(p, w):
                if q[0] == "arc" and now:
                    e = Kit.make_arc(now, q[1], q[2])
                    ring += e
                else:
                    ring.append(q[-1])
                now = q[-1]
            half = max(abs(q[1]) for q in ring)
            rows.append([(q[0], q[1] + y + half) for q in ring])
            y += 2 * half + 6
        place, _k = Kit.fit([(0, 0), (p["long"], y)], width, height)
        for i, ring in enumerate(rows):
            Kit.polygon(painter, place, ring, tuple(int(c * 255) for c in COLORS[i % len(COLORS)]))


class Tool_MakeSealantSpatula:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "sealant_spatula.png"), "MenuText": "シーリング用ヘラ作成",
                "ToolTip": "シーリング（コーキング）をならすヘラを作ります。平・丸・斜め・段付き・隅用・曲がりの6種類から選べ、幅を少しずつ変えた物を最大6本まとめて作れます"}

    def Activated(self):
        dlg = SealantSpatulaDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("シーリング用ヘラ作成", "Sealant Spatulas"), "SealantSpatula", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeSealantSpatula", Tool_MakeSealantSpatula())

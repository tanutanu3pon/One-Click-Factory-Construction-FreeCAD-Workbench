# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/TextStamp/MakeLeafletStand.py
"""名刺立てとチラシ立てを作る。名刺からA4まで、段と列を増やせる

まっすぐ立てた形で考え、最後に全体をうしろへ傾ける（高さに合わせて奥へずらす）。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.30, 0.46, 0.60), (0.97, 0.97, 0.95), (0.98, 0.96, 0.90))
SIZES = (("card", 91.0, 55.0), ("card_tall", 55.0, 91.0), ("third", 100.0, 210.0), ("post", 100.0, 148.0), ("a5", 148.0, 210.0), ("b5", 182.0, 257.0), ("a4", 210.0, 297.0), ("own", 0.0, 0.0))
FLOOR = 3.0
RISE = 0.8


def plan(v):
    p = dict(v)
    w, d = v["wall"], v["deep"]
    p["in"] = v["paper_w"] + 3.0                     # 紙の入る幅
    p["total"] = v["cols"] * p["in"] + (v["cols"] + 1) * w
    p["pitch"] = d + w                               # 段ごとの奥行き
    p["k"] = math.tan(math.radians(v["lean"]))
    p["front"] = v["paper_h"] * v["lip"] / 100       # 手前の壁の高さ（紙の底から）
    p["back"] = max(v["paper_h"] * 0.72, p["front"] + 5)
    p["floors"] = [FLOOR + i * v["step"] for i in range(v["rows"])]
    p["last"] = v["rows"] * p["pitch"]               # いちばんうしろの壁の、手前の面
    p["top"] = p["floors"][-1] + p["back"]
    cg = max(i * p["pitch"] + w + d / 2 + p["k"] * (z + v["paper_h"] / 2) for i, z in enumerate(p["floors"]))      # 紙の重心の、前からの位置
    p["foot"] = max(cg + 12.0, p["last"] + w)        # うしろの足の先
    p["long"] = max(p["foot"], p["last"] + w + p["k"] * p["top"])
    return p


def side(p, points):
    """まっすぐ立てた横の形 (y, z) を、傾けて返す"""
    return [(y + z * p["k"], z) for y, z in points]


def prism(points, x, wide):
    """横の形を、x から wide だけ伸ばした立体"""
    ring = [vec(x, y, z) for y, z in points]
    body = Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(wide, 0, 0))
    if body.Volume < 0:
        body.reverse()
    return body


def cheek(p):
    """横の板の形（階段状に上がり、うしろに足が付く）。傾けたあとの座標"""
    w = p["wall"]
    points = [(0.0, 0.0)]
    for i, z in enumerate(p["floors"]):              # 段ごとに、手前の壁の高さまで上がる
        points += [(i * p["pitch"], z + p["front"]), ((i + 1) * p["pitch"], z + p["front"])]
    up = points + [(p["last"], p["top"]), (p["last"] + w, p["top"])]
    out = side(p, [q for n, q in enumerate(up) if n == 0 or math.dist(q, up[n - 1]) > 1e-6])
    brace = FLOOR + (p["top"] - FLOOR) * 0.7
    y = p["last"] + w + brace * p["k"]
    out.append((y, brace))
    out += [(max(p["foot"], p["last"] + w + 0.5), 6.0), (max(p["foot"], p["last"] + w + 0.5), 0.0)]
    return out


def build(p, step=None):
    w, total = p["wall"], p["total"]
    x0 = -total / 2
    shape = cheek(p)
    parts = [prism(shape, x0 + n * (p["in"] + w), w) for n in range(p["cols"] + 1)]
    for i in range(p["rows"] + 1):                   # 手前・段の間・うしろの壁。どれも床まで下ろし、下から支える
        y = i * p["pitch"]
        high = p["floors"][i] + p["front"] if i < p["rows"] else p["top"]
        for n in range(p["cols"]):                   # 列ごとに作って、あとで1つにまとめる
            left = x0 + n * (p["in"] + w)
            right = x0 + total if n == p["cols"] - 1 else left + p["in"] + w
            ring = [(left, 0), (right, 0), (right, high)]
            if p["notch"] and i < p["rows"]:         # 紙をつまむ切り欠き
                ring += bite(p, left + w + p["in"] / 2, high)
            face = [vec(x, y + h * p["k"], h) for x, h in ring + [(left, high)]]
            wall = Part.Face(Part.makePolygon(face + face[:1])).extrude(vec(0, w, 0))
            if wall.Volume < 0:
                wall.reverse()
            parts.append(wall)
    for i, z in enumerate(p["floors"]):
        y = i * p["pitch"]
        parts.append(prism(side(p, [(y, z - FLOOR), (y + p["pitch"] + w, z - FLOOR), (y + p["pitch"] + w, z), (y, z)]), x0, total))
    foot = max(p["foot"], p["last"] + w + 0.5)
    if foot - p["last"] > 14:                        # 足をつなぐ棒
        parts.append(Part.makeBox(total, 8.0, 4.0, vec(x0, foot - 8.0, 0)))
    body = Kit.join(parts[0], parts[1:])
    if step:
        step(50)
    out = [("LeafletStand_Body", t("本体", "Body"), body, COLORS[0])]
    if p["text"].strip():
        high, mid = label(p)
        solids = Kit.text_solids(p["text"], total * 0.86, high, RISE + 0.3)
        whole = Part.makeCompound(solids)
        whole.translate(vec(0, 0, -0.3))
        whole.rotate(vec(0, 0, 0), vec(1, 0, 0), 90 - p["lean"])
        whole.translate(vec(0, mid * p["k"], mid))
        out.append(("LeafletStand_Text", t("文字", "Text"), whole, COLORS[1]))
    if p["paper"]:
        sheets = []
        for n in range(p["cols"]):
            x = x0 + w + 1.5 + n * (p["in"] + w)
            for i, z in enumerate(p["floors"]):
                y = i * p["pitch"] + w + 0.3
                sheets.append(prism(side(p, [(y, z + 0.2), (y + p["deep"] - 0.6, z + 0.2), (y + p["deep"] - 0.6, z + p["paper_h"]), (y, z + p["paper_h"])]), x, p["paper_w"]))
        out.append(("LeafletStand_Paper", t("紙（見本）", "Paper (sample)"), Part.makeCompound(sheets), COLORS[2], 20))
    return out


def bite(p, cx, high):
    """切り欠きの輪郭 (x, z)。右から左へ。底の角は丸い"""
    wide, deep = notch(p)
    r = min(wide / 2 - 0.5, deep - 0.2)
    half = [(wide / 2, high)] + [(wide / 2 - r + r * math.cos(a), high - deep + r - r * math.sin(a)) for a in [math.pi / 2 * j / 8 for j in range(9)]]
    return [(cx + x, z) for x, z in half] + [(cx - x, z) for x, z in half[::-1]]


def notch(p):
    """切り欠きの (幅, 深さ)"""
    return min(p["paper_w"] * 0.45, 60.0), p["front"] * (0.45 if p["text"].strip() else 0.7)


def label(p):
    """文字の (高さ, まん中の高さ)。手前の壁の、切り欠きの下"""
    top = FLOOR + p["front"] - (notch(p)[1] if p["notch"] else 0.0)
    return min((top - 3.0) * 0.8, p["total"] * 0.2, 30.0), top / 2


class LeafletStandDialog(Kit.KitDialog):
    PICTURE = (460, 330)

    def __init__(self, parent=None):
        super(LeafletStandDialog, self).__init__(t("名刺・チラシ立て作成", "Card and Leaflet Stand"), parent)
        self.combo_size = self.combo(t("入れる紙:", "Paper:"), [t("名刺（横向き）91 × 55 mm", "Business card, landscape 91 x 55 mm"), t("名刺（縦向き）55 × 91 mm", "Business card, portrait 55 x 91 mm"), t("A4の三つ折り 100 × 210 mm", "A4 folded in three 100 x 210 mm"), t("はがき 100 × 148 mm", "Postcard 100 x 148 mm"),
                                                                       t("A5 148 × 210 mm", "A5 148 x 210 mm"), t("B5 182 × 257 mm", "B5 182 x 257 mm"), t("A4 210 × 297 mm", "A4 210 x 297 mm"), t("自分で決める", "Custom")], 2)
        self.spin_w = self.spin(t("紙の幅:", "Paper width:"), 120, 30, 320, 1)
        self.spin_h = self.spin(t("紙の高さ:", "Paper height:"), 180, 30, 420, 1)
        self.spin_deep = self.spin(t("入れる厚さ:", "Stack thickness:"), 25, 5, 80, 1)
        self.spin_rows = self.whole(t("段の数（前後）:", "Tiers (front to back):"), 1, 1, 5)
        self.spin_cols = self.whole(t("列の数（左右）:", "Columns (side by side):"), 1, 1, 5)
        self.spin_step = self.spin(t("うしろの段を高くする量:", "Rise per tier:"), 50, 5, 150, 5)
        self.spin_lean = self.spin(t("うしろへ傾ける角度:", "Lean back:"), 15, 0, 30, 1, "°", 0)
        self.spin_lip = self.spin(t("手前の壁の高さ（紙に対して）:", "Front wall height (share of the paper):"), 30, 12, 60, 5, " %", 0)
        self.spin_wall = self.spin(t("壁の厚さ:", "Wall thickness:"), 2.4, 1.2, 6, 0.2)
        self.chk_notch = self.check(t("紙をつまむ切り欠き", "Cut-out for picking up the paper"), True)
        self.edit_text = self.line(t("手前の文字（空けてもよい）:", "Text on the front (optional):"), "", t("ご自由にどうぞ", "Please take one"), 30)
        self.chk_paper = self.check(t("紙の見本も置く（印刷しない）", "Show sample paper (do not print)"))
        self.start()

    def values(self):
        name, wide, high = SIZES[self.combo_size.currentIndex()]
        if name == "own":
            wide, high = self.spin_w.value(), self.spin_h.value()
        return {"size": name, "paper_w": wide, "paper_h": high, "deep": self.spin_deep.value(), "rows": self.spin_rows.value(), "cols": self.spin_cols.value(), "step": min(self.spin_step.value(), 0.6 * high), "lean": self.spin_lean.value(), "lip": self.spin_lip.value(),
                "wall": self.spin_wall.value(), "notch": self.chk_notch.isChecked(), "text": self.edit_text.text(), "paper": self.chk_paper.isChecked()}

    def status(self):
        v = self.values()
        for w in (self.spin_w, self.spin_h):
            w.setEnabled(v["size"] == "own")
        self.spin_step.setEnabled(v["rows"] > 1)
        p = plan(v)
        each = {"card": 0.22, "card_tall": 0.22, "third": 0.33, "post": 0.22}.get(v["size"], 0.10)                      # 1枚の厚さの目安
        count = int((v["deep"] - 1) / each)
        lines = ["<b>" + t(f"幅 {p['total']:.0f} × 奥行き {p['long']:.0f} × 高さ {p['top']:.0f} mm", f"{p['total']:.0f} mm wide x {p['long']:.0f} mm deep x {p['top']:.0f} mm high") + "</b>",
                 t(f"入れる所 {v['rows'] * v['cols']} か所・1か所に 約 {count} 枚", f"{v['rows'] * v['cols']} pocket(s), about {count} sheets each"),
                 t("立てたまま、支えなしで印刷できます。", "Print it standing up, without supports.")]
        notes, good = [], True
        if max(p["total"], p["long"], p["top"]) > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。入らないときは、列や段を減らして分けて作ります。", "It is large. Check that it fits your printer, or make it in parts with fewer columns or tiers."))
        if v["text"].strip() and label(p)[0] < 4.0:
            notes.append(t("手前の文字が小さくなります。手前の壁を高くしてください。", "The front text becomes small. Make the front wall higher."))
            good = label(p)[0] > 1.5
        if v["rows"] > 1 and v["step"] < 0.12 * v["paper_h"]:
            notes.append(t("うしろの段のチラシが、前の段に隠れます。段を高くしてください。", "The leaflets behind are hidden by those in front. Raise the tiers more."))
        if v["wall"] < 2.0 and v["paper_h"] > 200:
            notes.append(t("紙が大きいので、壁は 2 mm 以上にしてください。", "For large paper use walls of at least 2 mm."))
        return lines, notes, good

    def paint(self, painter, width, height):
        """左が正面、右が横から見た形"""
        p = plan(self.values())
        total, top, tall = p["total"], p["top"], p["floors"][-1] + p["paper_h"]
        gap = 0.12 * total + 10
        place, k = Kit.fit([(0, 0), (total + gap + p["long"] + tall * p["k"] * 0.4, tall)], width, height)
        blue, pale, paper = (120, 156, 186), (160, 190, 212), (252, 248, 236)
        w = p["wall"]
        for i in reversed(range(p["rows"])):
            z = p["floors"][i]
            if i == p["rows"] - 1:
                Kit.polygon(painter, place, Kit.box(0, 0, total, top), pale)
            for n in range(p["cols"]):
                x = w + 1.5 + n * (p["in"] + w)
                Kit.polygon(painter, place, Kit.box(x, z, x + p["paper_w"], z + p["paper_h"]), paper)
            Kit.polygon(painter, place, Kit.box(0, 0, total, z + p["front"]), blue)
            if p["notch"]:
                wide, deep = notch(p)
                for n in range(p["cols"]):
                    cx = w + p["in"] / 2 + n * (p["in"] + w)
                    Kit.polygon(painter, place, Kit.box(cx - wide / 2, z + p["front"] - deep, cx + wide / 2, z + p["front"]), paper)
        if p["text"].strip():
            high, mid = label(p)
            Kit.words(painter, place, k, total / 2, mid, total * 0.86, high, p["text"], (255, 255, 255))
        x0 = total + gap
        for i, z in enumerate(p["floors"]):
            y = i * p["pitch"] + w
            Kit.polygon(painter, place, [(x0 + a, b) for a, b in side(p, [(y, z), (y + p["deep"], z), (y + p["deep"], z + p["paper_h"]), (y, z + p["paper_h"])])], paper)
        Kit.polygon(painter, place, [(x0 + a, b) for a, b in cheek(p)], blue)


class Tool_MakeLeafletStand:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "leaflet_stand.png"), "MenuText": "名刺・チラシ立て作成",
                "ToolTip": "名刺立てやチラシ立てを作ります。名刺、三つ折り、はがき、A5、B5、A4に合わせ、段と列を増やせます。手前に文字も入れられます"}

    def Activated(self):
        dlg = LeafletStandDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("名刺・チラシ立て作成", "Card and Leaflet Stand"), "LeafletStand", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeLeafletStand", Tool_MakeLeafletStand())

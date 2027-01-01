# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakeEarGuard.py
"""マスクのひもで耳が痛くならないようにする、イヤーガードを作る

バンド形: 頭のうしろでひもを引っかける板。段を変えて、長さを合わせる。
耳カバー形: 耳のうしろに当てる、やわらかいカバー（左右2個）。みぞにひもをはめる。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

BAND, COVER = 0, 1
STEM = 12.0                                          # 段の所の、芯の幅
ARM = 5.0                                            # 引っかける腕の幅
REACH = 11.0                                         # 腕が芯から出る長さ
BARB = 11.0                                          # 腕の先が、内側へ曲がって伸びる長さ（腕の外の面から）
SIZES = (("大人", "Adult", 150.0, 29.0), ("大人（小さめ）", "Adult, small", 130.0, 26.0), ("子ども", "Child", 110.0, 22.0))


def plan(v):
    p = dict(v)
    p["pitch"] = max(16.0, ARM + BARB + 1.0)                        # 段と段の間に、ひもの入る所を残す
    p["steps"] = max(1, min(v["steps"], int((v["long"] - 12) / 2 / p["pitch"])))     # まん中に 8 mm 以上残る段数まで
    p["pad"] = v["long"] - 2 * (p["steps"] * p["pitch"] + 2.0)      # まん中の、段のない所の長さ
    p["most"], p["least"] = v["long"], v["long"] - 2 * (p["steps"] - 1) * p["pitch"]
    p["wide"] = STEM + 2 * REACH
    return p


def hooks(p):
    """腕の外の面の位置（中心から）。外の段から順に"""
    return [p["long"] / 2 - i * p["pitch"] for i in range(p["steps"])]


def band(p):
    """平らに置いて印刷する板"""
    thick, half = p["thick"], p["long"] / 2
    body = Kit.slab(-half, -STEM / 2, 2 * half, STEM, thick, STEM / 2 - 0.2)
    parts = [Kit.slab(-p["pad"] / 2, -p["broad"] / 2, p["pad"], p["broad"], thick, p["broad"] / 2 - 0.2)] if p["pad"] > p["broad"] + 1 else []
    tall = p["wide"]
    for x in hooks(p):
        for s in (-1, 1):
            a = x - ARM if s > 0 else -x
            parts.append(Kit.slab(a, -tall / 2, ARM, tall, thick, ARM / 2 - 0.1))                       # 横の腕
            b = x - BARB if s > 0 else -x
            for side in (-1, 1):                                                                        # 先のかえし。ひもが外れるのを防ぐ
                parts.append(Kit.slab(b, side * (tall / 2 - ARM / 2) - ARM / 2, BARB, ARM, thick, ARM / 2 - 0.1))
    body = Kit.join(body, parts)
    if p["holes"] and p["pad"] > 24:
        n = max(1, int((p["pad"] - 12) / 12))
        step = (p["pad"] - 12) / n
        r = min(3.2, p["broad"] / 2 - 4)
        if r > 1.2:
            body = Kit.carve(body, [Part.makeCylinder(r, thick + 2, vec((i - (n - 1) / 2) * step, 0, -1)) for i in range(n)])
    return body


def letters(p):
    return Kit.text_solids(p["text"], p["pad"] - p["broad"] * 0.7, p["broad"] * 0.62, 0.8)


def cover(p):
    """耳のうしろの丸みに沿う、みぞ付きの弓形。原点は丸みの中心"""
    r, deep, wide, cord = p["round"], 5.5, 8.0, p["cord"]
    neck = cord * 0.7                                               # みぞの入口は、ひもより細くして外れにくくする
    path = [(r, -wide / 2 + 1.2), (r + 1.2, -wide / 2), (r + deep - 0.8, -wide / 2), (r + deep, -wide / 2 + 0.8), (r + deep, -neck / 2), (r + deep - 1.2, -neck / 2),
            (r + deep - 1.2 - cord * 0.35, -cord / 2), (r + deep - 1.2 - cord * 1.15, -cord / 2)]
    path += [(x, -z) for x, z in reversed(path)]
    face = Part.Face(Part.makePolygon([vec(x, 0, z + wide / 2) for x, z in path + path[:1]]))
    return face.revolve(vec(0, 0, 0), vec(0, 0, 1), p["angle"])


def build(p, step=None):
    color = (0.55, 0.78, 0.86)
    if p["kind"] == COVER:
        one = cover(p)
        other = one.copy()
        other.translate(vec(2 * p["round"] + 24, 0, 0))
        return [("EarGuard_1", t("耳カバー 1", "Ear cover 1"), one, color), ("EarGuard_2", t("耳カバー 2", "Ear cover 2"), other, color)]
    out, body = [], band(p)
    if step:
        step(60)
    if p["text"].strip() and p["pad"] > p["broad"] + 1:
        solids = letters(p)
        if p["carved"]:
            body = Kit.carve(body, [s.translated(vec(0, 0, p["thick"] - 0.6)) for s in solids])
        else:
            out.append(("EarGuard_Text", t("文字", "Text"), Part.makeCompound([s.translated(vec(0, 0, p["thick"])) for s in solids]), (0.95, 0.95, 0.95)))
    return [("EarGuard_Band", t("イヤーガード", "Ear guard"), body, color)] + out


class EarGuardDialog(Kit.KitDialog):
    PICTURE = (460, 220)

    def __init__(self, parent=None):
        super(EarGuardDialog, self).__init__(t("イヤーガード作成", "Ear Guard for Masks"), parent)
        self.combo_kind = self.combo(t("形:", "Shape:"), [t("頭のうしろで留めるバンド", "Band behind the head"), t("耳のうしろに当てるカバー（2個）", "Covers behind the ears (pair)")])
        self.combo_size = self.combo(t("大きさ:", "Size:"), [t(ja, en) for ja, en, _a, _b in SIZES] + [t("自由に決める", "Custom")])
        self.spin_long = self.spin(t("バンドの長さ:", "Band length:"), 150, 90, 220, 5)
        self.spin_steps = self.whole(t("引っかける段の数（片側）:", "Hook steps (each side):"), 3, 1, 5)
        self.spin_broad = self.spin(t("まん中の幅:", "Width of the middle:"), 22, 12, 40, 1)
        self.spin_thick = self.spin(t("板の厚さ:", "Thickness:"), 1.6, 0.8, 4.0, 0.2)
        self.chk_holes = self.check(t("まん中に通気の穴をあける", "Add vent holes in the middle"))
        self.edit_text = self.line(t("文字（名前など）:", "Text (name etc.):"), t("なくてもよい", "Optional"), "", 20)
        self.chk_carved = self.check(t("文字を彫る（オフなら浮き出し）", "Engrave the text (off = raised)"))
        self.spin_round = self.spin(t("耳のうしろの丸みの半径:", "Radius behind the ear:"), 29, 16, 40, 1)
        self.spin_angle = self.spin(t("カバーの角度:", "Cover angle:"), 150, 90, 200, 10, "°", 0)
        self.spin_cord = self.spin(t("マスクのひもの太さ:", "Mask cord thickness:"), 3.0, 1.5, 4.0, 0.5)
        self.start()

    def values(self):
        size = self.combo_size.currentIndex()
        own = size >= len(SIZES)
        kind, text = self.combo_kind.currentIndex(), self.edit_text.text()
        return {"kind": kind, "long": self.spin_long.value() if own else SIZES[size][2], "round": self.spin_round.value() if own else SIZES[size][3], "steps": self.spin_steps.value(),
                "broad": self.spin_broad.value(), "thick": self.spin_thick.value(), "holes": self.chk_holes.isChecked() and not text.strip(), "text": text, "carved": self.chk_carved.isChecked(),
                "angle": self.spin_angle.value(), "cord": self.spin_cord.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        band_, own = v["kind"] == BAND, self.combo_size.currentIndex() >= len(SIZES)
        for box in (self.spin_steps, self.spin_broad, self.spin_thick, self.edit_text):
            box.setEnabled(band_)
        self.spin_long.setEnabled(band_ and own)
        self.chk_holes.setEnabled(band_ and not v["text"].strip())
        self.chk_carved.setEnabled(band_ and bool(v["text"].strip()))
        self.spin_round.setEnabled(not band_ and own)
        for box in (self.spin_angle, self.spin_cord):
            box.setEnabled(not band_)
        notes = []
        if band_:
            lines = [t(f"<b>大きさ: {p['long']:.0f} × {max(p['wide'], p['broad'] if p['pad'] > p['broad'] else 0):.0f} × {p['thick']:.1f} mm</b>",
                       f"<b>Size: {p['long']:.0f} x {max(p['wide'], p['broad'] if p['pad'] > p['broad'] else 0):.0f} x {p['thick']:.1f} mm</b>"),
                     t(f"左右のひもをかける幅: {p['least']:.0f}～{p['most']:.0f} mm（{p['steps']}段）", f"Distance between the hooks: {p['least']:.0f} to {p['most']:.0f} mm ({p['steps']} steps)"),
                     t("マスクのひもを、耳ではなく、頭のうしろのこの板に引っかけます。", "Hook the mask loops onto this band behind the head instead of over the ears."),
                     t("平らに置いて印刷します。やわらかく曲がる PETG・PP・TPU が向いています。", "Print it flat. PETG, PP or TPU bends easily.")]
            if p["steps"] < v["steps"]:
                notes.append(t(f"この長さでは、段の数を {p['steps']} にします。", f"At this length the number of steps is reduced to {p['steps']}."))
            if v["text"].strip() and p["pad"] <= p["broad"] + 1:
                notes.append(t("まん中が短くて、文字が入りません。", "The middle is too short for the text."))
            if p["thick"] > 2.4:
                notes.append(t("厚いと曲がりにくく、頭に当たって痛いことがあります。", "A thick band is stiff and may press on the head."))
            if v["text"].strip() and v["carved"] and p["thick"] < 1.2:
                notes.append(t("板が薄いので、文字は浮き出しのほうがきれいです。", "The band is thin. Raised text works better."))
        else:
            lines = [t(f"<b>丸みの半径 {p['round']:.0f} mm、角度 {p['angle']:.0f}°、2個</b>", f"<b>Radius {p['round']:.0f} mm, {p['angle']:.0f} degrees, 2 pieces</b>"),
                     t("みぞを外に向けて耳のうしろに当て、ひもをみぞにはめます。", "Place it behind the ear with the groove facing out, and press the cord into the groove."),
                     t("寝かせたまま、TPU などのやわらかい材料で印刷します。", "Print it lying down in a soft material such as TPU.")]
        lines.append(t("印刷したあと、角やバリを紙やすりで取ってください。使うたびに洗って乾かします。", "After printing, sand off any burrs. Wash and dry it after each use."))
        notes.append(t("医療機器ではありません。はだに合わないときや痛いときは、使うのをやめてください。", "This is not a medical device. Stop using it if it irritates your skin or hurts."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        blue = (140, 199, 219)
        if p["kind"] == COVER:
            r, deep = p["round"], 5.5
            turn = [math.radians(90 - p["angle"] / 2 + p["angle"] * i / 40) for i in range(41)]
            place, _k = Kit.fit([(-r - deep, -r * 0.4), (r + deep, r + deep)], width, height)
            for a, b, color in ((r, r + deep, blue), (r + deep - 1.2 - p["cord"], r + deep - 1.2, (250, 250, 250))):
                Kit.polygon(painter, place, [(a * math.cos(q), a * math.sin(q)) for q in turn] + [(b * math.cos(q), b * math.sin(q)) for q in reversed(turn)], color)
            return
        half, tall = p["long"] / 2, p["wide"] / 2
        place, _k = Kit.fit([(-half, -max(tall, p["broad"] / 2)), (half, max(tall, p["broad"] / 2))], width, height)

        def _box(x0, x1, y0, y1):
            Kit.polygon(painter, place, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], blue, None)
        _box(-half, half, -STEM / 2, STEM / 2)
        if p["pad"] > p["broad"] + 1:
            r = p["broad"] / 2
            c = p["pad"] / 2 - r
            turn = [math.pi * i / 12 for i in range(13)]
            Kit.polygon(painter, place, [(c + r * math.sin(a), r * math.cos(a)) for a in turn] + [(-c - r * math.sin(a), -r * math.cos(a)) for a in turn], blue, None)
        for x in hooks(p):
            for s in (-1, 1):
                a, b = sorted((s * x, s * (x - ARM)))
                _box(a, b, -tall, tall)
                a, b = sorted((s * x, s * (x - BARB)))
                _box(a, b, tall - ARM, tall)
                _box(a, b, -tall, ARM - tall)
        if p["text"].strip():
            from Core.QtCompat import QtCore, QtGui
            painter.setPen(QtGui.QPen(QtGui.QColor(30, 60, 80)))
            painter.drawText(QtCore.QRectF(0, 0, width, height), QtCore.Qt.AlignCenter, p["text"].strip())


class Tool_MakeEarGuard:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "ear_guard.png"), "MenuText": "イヤーガード作成",
                "ToolTip": "マスクのひもで耳が痛くならないようにする道具を作ります。頭のうしろで留めるバンドと、耳のうしろに当てるやわらかいカバーから選べ、バンドには名前も入れられます"}

    def Activated(self):
        dlg = EarGuardDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("イヤーガード作成", "Ear Guard for Masks"), "EarGuard", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeEarGuard", Tool_MakeEarGuard())

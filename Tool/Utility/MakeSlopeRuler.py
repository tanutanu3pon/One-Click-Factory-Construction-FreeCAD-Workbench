# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Utility/MakeSlopeRuler.py
"""勾配定規を作る。三角定規の型・線を引く扇形・糸とおもりで勾配を測る型"""
import math
import re

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Core.Graduation import RAISE, depth, finish, line_plate, turned_text, turned_words

EARTH, ROOF, PERCENT, OWN = range(4)
SET, FAN, PLUMB = range(3)
LISTS = {EARTH: (0.3, 0.5, 0.6, 0.8, 1.0, 1.2, 1.5, 1.8, 2.0), ROOF: (1, 2, 3, 4, 5, 6, 7, 8, 10), PERCENT: (5, 10, 15, 20, 25, 30, 40, 50)}


def angle_of(unit, n):
    """勾配の数字から、水平との角度（ラジアン）"""
    return math.atan2(1.0, n) if unit in (EARTH, OWN) else math.atan(n / 10.0) if unit == ROOF else math.atan(n / 100.0)


def name_of(unit, n):
    return f"1:{n:.1f}" if unit in (EARTH, OWN) and abs(n * 10 - round(n * 10)) < 1e-9 else f"1:{n:g}" if unit in (EARTH, OWN) else t(f"{n:g}寸", f"{n:g}/10") if unit == ROOF else f"{n:g}%"


def read(text):
    """「0.5, 1, 1.5」のような入力を数字にする"""
    out = []
    for word in re.split(r"[,、，\s]+", text.strip()):
        word = word.split(":")[-1].split("：")[-1]
        try:
            n = float(word)
        except ValueError:
            continue
        if 0.05 <= n <= 20 and n not in out:
            out.append(n)
    return sorted(out)


def plan(v):
    p = dict(v)
    unit = v["unit"]
    p["names"] = names = sorted(read(v["own"]) if unit == OWN else LISTS[unit], key=lambda n: angle_of(unit, n))
    p["lines"] = [(angle_of(unit, n), name_of(unit, n)) for n in names]
    p["texts"], p["ticks"], p["slots"], p["fail"] = [], [], [], ""            # texts: (文字, x, y, 幅, 高さ, 向き（度）), ticks: (x0, y0, x1, y1)
    if not names:
        p["fail"] = "empty"
        return p
    size = v["size"]
    if v["kind"] == SET:
        a, name = p["lines"][min(v["pick"], len(names) - 1)]
        c, s = math.cos(a), math.sin(a)
        w, h = (size, size * s / c) if c >= s else (size * c / s, size)
        p["w"], p["h"], p["angle"], p["name"] = w, h, a, name
        p["outline"] = [(0, 0), (w, 0), (w, h)]
        r = w * h / (w + h + math.hypot(w, h))       # 内側にぴったり入る円の半径
        band = max(5.0, min(0.42 * r, 14.0))
        p["hole"] = None
        if r - band > 4:
            k = (r - band) / r                       # 内側の三角の穴
            cx, cy = w - r, r
            p["hole"] = [(cx + (x - cx) * k, cy + (y - cy) * k) for x, y in p["outline"]]
        high = min(6.0, band * 0.62)
        if w >= h:
            p["texts"].append((name, w * 0.55, band / 2, w * 0.5, high, 0.0))
        else:
            p["texts"].append((name, w - band / 2, h * 0.45, h * 0.5, high, 90.0))
        if r < 7:
            p["fail"] = "thin"
        return p
    if v["kind"] == FAN:
        edge = 3.0
        p["w"] = p["h"] = size
        R = size - edge
        if p["lines"][0][0] * R < 4 or (math.pi / 2 - p["lines"][-1][0]) * R < 4:
            p["fail"] = "edge"
        gaps = [b[0] - a[0] for a, b in zip(p["lines"], p["lines"][1:])]
        slot = v["slot"]
        ends, wide = [], 0.0
        for i, (a, name) in enumerate(p["lines"]):
            near = min([g for g in (gaps[i - 1] if i else None, gaps[i] if i < len(gaps) else None) if g is not None] + [a, math.pi / 2 - a])
            high = min(3.6, 0.78 * near * (R - 9))
            long = min(0.62 * high * len(name) + 1, 0.3 * R)
            out = R - long - 2.5
            start = max(0.14 * R, (slot + 1.4) / near)          # となりの溝との間に、1.4 mm 以上を残す
            if high < 1.8 or out - start < 12:
                p["fail"] = p["fail"] or "close"
                continue
            p["slots"].append((a, start, out))
            m = R - long / 2 - 1
            p["texts"].append((name, m * math.cos(a), m * math.sin(a), long, high, math.degrees(a)))
        q = [(0.0, 0.0), (size, 0.0)] + [(size * math.cos(math.pi / 2 * i / 24), size * math.sin(math.pi / 2 * i / 24)) for i in range(1, 25)]
        p["outline"], p["hole"] = q, None
        return p
    # 糸とおもり。下の辺を斜面に当てると、糸が勾配の線を指す
    steep = p["lines"][-1][0]
    R = p["radius"] = size
    under, side = 40.0, 7.0
    p["pivot"], p["top"] = (0.0, 0.0), 9.0
    p["w"], p["h"] = 2 * (R + side), R + under + p["top"]
    x = R + side
    p["outline"], p["hole"] = [(-x, -R - under), (x, -R - under), (x, p["top"]), (-x, p["top"])], None
    if steep > math.radians(82):
        p["fail"] = "steep"
    rows = [a for a, _name in p["lines"]]
    tight = min([b - a for a, b in zip(rows, rows[1:])] + [9.0]) * 0.6 * R < 3.0       # 近い勾配があれば、文字を2段に分ける
    jump = 2 if tight else 1
    far = [b - a for a, b in zip(rows, rows[jump:])]
    high = min(3.2, 0.72 * min(far + [9.0]) * (0.42 if tight else 0.58) * R, 1.5 * rows[0] * 0.5 * R)
    if high < 1.5:
        p["fail"] = p["fail"] or "close"
    long = min(0.62 * max(high, 0.1) * max(len(name) for _a, name in p["lines"]) + 1, 0.22 * R)
    for i, (a, name) in enumerate(p["lines"]):
        inner = tight and i % 2 == 1
        edge = 0.80 * R - (long + 2.4 if inner else 0.0)
        for s in (-1, 1):
            dx, dy = s * math.sin(a), -math.cos(a)
            p["ticks"].append((edge * dx, edge * dy, R * dx, R * dy))
            m = edge - long / 2 - 1.2
            p["texts"].append((name, m * dx, m * dy, long, high, -90 + s * math.degrees(a) + (180 if s < 0 else 0)))
    for k in range(-80, 81, 5):                      # 外側に、角度の目盛り（5度ごと）
        a = math.radians(k)
        far = R + (4.5 if k % 15 == 0 else 2.5)
        if k and far * abs(math.sin(a)) < x - 1:
            p["ticks"].append(((R + 1) * math.sin(a), -(R + 1) * math.cos(a), far * math.sin(a), -far * math.cos(a)))
    p["ticks"].append((0, -0.2 * R, 0, -R - 5))
    return p


def build(p, step=None):
    T = p["thick"]
    z, rise = depth(p["style"], T)
    holes = [p["hole"]] if p["hole"] else []
    holes += [Kit.band([(start * math.cos(a), start * math.sin(a)), (out * math.cos(a), out * math.sin(a))], p["slot"]) for a, start, out in p["slots"]]
    if p["kind"] == PLUMB:
        holes.append(Kit.circle(0, 0, 0.9, 20))
    body = Kit.pierced(p["outline"], holes, T)
    if step:
        step(30)
    marks = [line_plate(*q, 0.5, rise, z) for q in p["ticks"]]
    for n, q in enumerate(p["texts"]):
        marks += turned_text(*q, rise, z)
        if step:
            step(30 + 40 * (n + 1) // len(p["texts"]))
    return finish(body, marks, p["style"], "SlopeRuler")


class SlopeRulerDialog(Kit.KitDialog):
    PICTURE = (440, 380)

    def __init__(self, parent=None):
        super(SlopeRulerDialog, self).__init__(t("勾配定規作成", "Slope Ruler"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("三角定規（1つの勾配）", "Set square (one slope)"), t("扇形（勾配の線を引く）", "Fan (draw slope lines)"), t("糸とおもり（現場の勾配を測る）", "Plumb line (measure a slope on site)")], FAN)
        self.combo_unit = self.combo(t("勾配の表し方:", "Slopes as:"), [t("のり面（1:0.5 など）", "Earthwork (1:0.5 = vertical:horizontal)"), t("屋根（4寸 など）", "Roof (rise in 10)"), t("％", "Percent"), t("自分で決める", "Custom")])
        self.edit_own = self.line(t("自分で決める勾配（1:○ の○）:", "Custom slopes (the n of 1:n):"), "0.5, 1, 1.5", "0.5, 0.8, 1.0, 1.5", 80)
        self.combo_pick = self.combo(t("三角定規の勾配:", "Slope of the set square:"), ["1:1.0"])
        self.spin_size = self.spin(t("大きさ（長いほうの辺・半径）:", "Size (longer side or radius):"), 120, 50, 300, 5)
        self.spin_thick = self.spin(t("厚み:", "Thickness:"), 2, 1, 10, 0.2)
        self.spin_slot = self.spin(t("鉛筆を通す溝の幅:", "Slot width for the pencil:"), 1.2, 0.8, 3, 0.1)
        self.combo_style = self.combo(t("目盛りの作り方:", "Graduation style:"), [t("彫る", "Engraved"), t("盛り上げる", "Raised")], RAISE)
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.start()

    def pick_kind(self, *_args):
        self.spin_size.setValue((120, 120, 85)[self.combo_kind.currentIndex()])

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "unit": self.combo_unit.currentIndex(), "own": self.edit_own.text(), "pick": max(self.combo_pick.currentIndex(), 0), "size": self.spin_size.value(), "thick": self.spin_thick.value(),
                "slot": self.spin_slot.value(), "style": self.combo_style.currentIndex()}

    def status(self):
        v = self.values()
        kind = v["kind"]
        p = plan(v)
        names = [name for _a, name in p["lines"]]
        if names and [self.combo_pick.itemText(i) for i in range(self.combo_pick.count())] != names:
            keep = self.combo_pick.currentText()     # 勾配の一覧が変わったら、選ぶ欄も入れかえる
            self.combo_pick.blockSignals(True)
            self.combo_pick.clear()
            self.combo_pick.addItems(names)
            self.combo_pick.setCurrentIndex(names.index(keep) if keep in names else len(names) // 2)
            self.combo_pick.blockSignals(False)
            v = self.values()
            p = plan(v)
        self.edit_own.setEnabled(v["unit"] == OWN)
        self.combo_pick.setEnabled(kind == SET)
        self.spin_slot.setEnabled(kind == FAN)
        bad = {"empty": t("勾配を、0.5, 1, 1.5 のように入れてください。", "Enter the slopes like 0.5, 1, 1.5."),
               "thin": t("勾配が急すぎるかゆるすぎて、三角定規が細くなります。大きくするか、扇形にしてください。", "This slope makes the set square too thin. Make it larger or use the fan."),
               "edge": t("水平か垂直に近い勾配があります。大きくするか、その勾配を外してください。", "Some slopes are too close to horizontal or vertical. Make it larger or remove them."),
               "close": t("勾配の線が近すぎて、文字が入りません。大きくするか、数を減らしてください。", "The slope lines are too close for the text. Make it larger or use fewer slopes."),
               "steep": t("勾配が急すぎて、糸が板の外へ出ます。", "The slope is too steep for the plumb line.")}
        if p["fail"]:
            return [], [bad[p["fail"]]], False
        lines = ["<b>" + t(f"大きさ {p['w']:.1f} × {p['h']:.1f} mm", f"Size {p['w']:.1f} x {p['h']:.1f} mm") + "</b>"]
        notes = []
        if kind == SET:
            lines.append(f"{p['name']} = {math.degrees(p['angle']):.2f}° = {100 * math.tan(p['angle']):.1f}%")
        else:
            lines.append("　".join(f"{name}={math.degrees(a):.1f}°" for a, name in p["lines"]))
        if kind == FAN:
            lines.append(t("左下の角を始まりの点に合わせ、下の辺を水平の線に合わせて、溝に鉛筆を通します。裏返すと、反対向きの勾配になります。", "Put the lower left corner on the start point and the bottom edge on a horizontal line, then draw through a slot. Turn it over for the other direction."))
        if kind == PLUMB:
            lines.append(t(f"上の穴に糸を通し、先に5円玉などのおもりを結びます。糸の長さは、穴からおもりの上まで {p['radius'] + 10:.0f} mm です。下の辺を斜面に当てて、糸が指す線を読みます。", f"Thread a string through the top hole and tie on a small weight such as a washer, {p['radius'] + 10:.0f} mm below the hole. Hold the bottom edge on the slope and read the line under the string."))
            notes.append(t("目安を知るための道具です。出来形の検査には、検査用の測定器を使ってください。", "This is for a rough check only. Use a proper instrument for inspections."))
        if v["unit"] in (EARTH, OWN):
            notes.append(t("1:0.5 は、縦 1 に対して横 0.5 という意味です。", "1:0.5 means 1 vertical to 0.5 horizontal."))
        if max(p["w"], p["h"]) > 220:
            notes.append(t("220 mm を超えています。印刷機に入るか確かめてください。", "It is larger than 220 mm. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        if p["fail"]:
            return
        place, k = Kit.fit(p["outline"], width, height)
        Kit.polygon(painter, place, p["outline"], (255, 226, 130))
        if p["hole"]:
            Kit.polygon(painter, place, p["hole"], (255, 255, 255))
        for a, start, out in p["slots"]:
            c, s = math.cos(a), math.sin(a)
            Kit.polyline(painter, place, [(start * c, start * s), (out * c, out * s)], (40, 50, 65), max(2, int(p["slot"] * k)))
        for x0, y0, x1, y1 in p["ticks"]:
            Kit.polyline(painter, place, [(x0, y0), (x1, y1)], (40, 50, 65))
        for text, x, y, wide, high, angle in p["texts"]:
            turned_words(painter, place, k, text, x, y, wide, high, angle)
        if p["kind"] == PLUMB:
            a, R = math.radians(-25), p["radius"]
            end = ((R + 10) * math.sin(a), -(R + 10) * math.cos(a))
            Kit.polyline(painter, place, [(0, 0), end], (215, 40, 45), 2)
            Kit.polygon(painter, place, Kit.circle(end[0] * 1.13, end[1] * 1.13, 9), (225, 180, 90))
            Kit.polygon(painter, place, Kit.circle(0, 0, 1.2), (255, 255, 255))


class Tool_MakeSlopeRuler:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "slope_ruler.png"), "MenuText": "勾配定規作成",
                "ToolTip": "のり面（1:0.5 など）、屋根の寸、％の勾配定規を作ります。三角定規、勾配の線を引く扇形、糸とおもりで現場の勾配を測る型があります"}

    def Activated(self):
        dlg = SlopeRulerDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("勾配定規作成", "Slope Ruler"), "SlopeRuler", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeSlopeRuler", Tool_MakeSlopeRuler())

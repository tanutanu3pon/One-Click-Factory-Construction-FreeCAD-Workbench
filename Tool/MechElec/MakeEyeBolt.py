# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeEyeBolt.py
"""アイボルト（JIS B 1168）と、アイナット（JIS B 1169）。座面が z = 0、輪は上、ねじは下"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Tool.MechElec.MakeBoltNut import ridge

# ねじ: (ピッチ, 輪の外径 a, 内径 b, 太さ c, 座の径 D, 座の高さ t, 輪の中心の高さ h, ねじの長さ l, 逃げの長さ e, 逃げの径 g, 使用荷重 kN, 重さ kg)
BOLTS = {6: (1.0, 26, 16, 5, 13, 4.9, 13.5, 12.5, 3, 4.5, 0.588, 0.015), 8: (1.25, 32.6, 20, 6.3, 16, 5, 17, 15, 3, 6, 0.785, 0.03), 10: (1.5, 41, 25, 8, 20, 7, 21, 18, 4, 7.7, 1.47, 0.06),
         12: (1.75, 50, 30, 10, 25, 9, 26, 22, 5, 9.4, 2.16, 0.12), 14: (2.0, 60, 35, 12.5, 30, 11, 30, 27, 5, 11.1, 3.23, 0.20), 16: (2.0, 60, 35, 12.5, 30, 11, 30, 27, 5, 13, 4.41, 0.22),
         18: (2.5, 72, 40, 16, 35, 13, 35, 30, 6, 14.4, 5.29, 0.37), 20: (2.5, 72, 40, 16, 35, 13, 35, 30, 6, 16.4, 6.18, 0.40), 22: (2.5, 81, 45, 18, 40, 15, 40, 35, 7, 18.3, 7.74, 0.57),
         24: (3.0, 90, 50, 20, 45, 18, 45, 38, 8, 19.6, 9.32, 0.80), 27: (3.0, 110, 60, 25, 60, 22, 55, 45, 8, 22.6, 11.7, 1.50), 30: (3.5, 110, 60, 25, 60, 22, 55, 45, 8, 25, 14.7, 1.54),
         33: (3.5, 110, 60, 25, 60, 22, 55, 45, 8, 27.3, 18.6, 1.59), 36: (4.0, 133, 70, 31.5, 70, 26, 65, 55, 10, 30.3, 22.6, 2.83), 39: (4.0, 133, 70, 31.5, 70, 26, 65, 55, 10, 33, 27.9, 2.90),
         42: (4.5, 151, 80, 35.5, 80, 30, 75, 65, 12, 35.6, 33.3, 4.10), 45: (4.5, 151, 80, 35.5, 80, 30, 75, 65, 12, 38, 38.7, 4.34), 48: (5.0, 170, 90, 40, 90, 35, 85, 70, 12, 41, 44.1, 5.88),
         52: (5.0, 170, 90, 40, 90, 35, 85, 70, 12, 44.9, 54.9, 6.16), 56: (5.5, 210, 110, 50, 110, 42, 105, 80, 14, 48.3, 66.2, 10.85), 64: (6.0, 210, 110, 50, 110, 42, 105, 90, 14, 55.7, 88.3, 11.6)}
# ねじ: (ピッチ, a, b, c, D, t, h, 奥の穴の径 d', 使用荷重 kN, 重さ kg)
NUTS = {6: (1.0, 26, 16, 5, 13, 10, 19, 8, 0.588, 0.015), 8: (1.25, 32.6, 20, 6.3, 16, 12, 23, 8.5, 0.785, 0.03), 10: (1.5, 41, 25, 8, 20, 15, 28, 10.6, 1.47, 0.06), 12: (1.75, 50, 30, 10, 25, 19, 36, 12.5, 2.16, 0.125),
        16: (2.0, 60, 35, 12.5, 30, 23, 42, 17, 4.41, 0.22), 18: (2.5, 72, 40, 16, 35, 28, 50, 21.2, 5.29, 0.39), 20: (2.5, 72, 40, 16, 35, 28, 50, 21.2, 6.18, 0.38), 24: (3.0, 90, 50, 20, 45, 38, 66, 25, 9.32, 0.80),
        27: (3.0, 110, 60, 25, 60, 46, 80, 31.5, 11.7, 1.62), 30: (3.5, 110, 60, 25, 60, 46, 80, 31.5, 14.7, 1.58)}
COLORS = ((0.72, 0.75, 0.80), (0.86, 0.72, 0.38))


def plan(v):
    p = dict(v)
    table = NUTS if v["nut"] else BOLTS
    row = table[v["d"]]
    p["P"], p["a"], p["b"], p["c"], p["D"], p["t"], p["h"] = row[:7]
    p["load"], p["kg"] = row[-2:]
    if v["nut"]:
        p["deep"] = row[7]
        p["usual"] = 0.0
    else:
        p["usual"], p["e"], p["g"] = row[7:10]
    return p


def ring(p):
    """輪と座。座から輪へ、すぼまりながらつながる"""
    c = p["c"] / 2
    low = p["h"] - p["b"] / 2 - 0.02 * p["b"]        # 輪の内側の、いちばん低い所より、少しだけ下
    top = max(0.62 * p["c"], 0.25 * p["D"])
    base = Lathe.turned([("line", (0, 0)), ("line", (p["D"] / 2, 0)), ("line", (p["D"] / 2, min(p["t"], low - 0.5))), ("line", (top, low)), ("line", (0, low))])
    return Kit.join(Part.makeTorus(p["b"] / 2 + c, c, vec(0, 0, p["h"]), vec(0, 1, 0)), [base])


def bolt(p):
    r = (p["d"] - p["play"] / 2) / 2
    high, long_, e = 0.6134 * p["P"], p["long"], min(p["e"], 0.3 * p["long"])
    core = r - high if p["real"] else r
    tip = min(high, 0.2 * long_)
    shank = Lathe.turned([("line", (0, 0.5)), ("line", (min(p["g"] / 2, r), 0.5)), ("line", (min(p["g"] / 2, r), -e)), ("line", (core, -e - 0.5)), ("line", (core, -long_ + tip)), ("line", (core - tip * 0.9, -long_)), ("line", (0, -long_))])
    shape = Kit.join(ring(p), [shank])
    if p["real"]:
        shape = Kit.join(shape, [ridge(core, high, p["P"], -long_ + 0.5 * p["P"], -e - 0.5 - 0.7 * p["P"], True)])
    return shape


def nut(p):
    wide, pitch = p["play"] / 4, p["P"]
    r = p["d"] / 2 + wide
    low = r - 0.5413 * pitch if p["real"] else r
    end = p["h"]                                     # 穴は、輪の中まで通す
    lip = 0.6 * pitch
    deep = max(p["deep"] / 2, r + 0.05)
    hole = Lathe.turned([("line", (0, -1)), ("line", (r + 0.1 * pitch + 1, -1)), ("line", (low, r + 0.1 * pitch - low + 0.001)), ("line", (low, p["t"] - lip)), ("line", (deep, p["t"])), ("line", (deep, end)), ("line", (0, end))])
    shape = Kit.carve(ring(p), [hole])
    return Kit.carve(shape, [ridge(low, 0.5413 * pitch, pitch, -1.5 * pitch, p["t"] + 0.5 * pitch, False)]) if p["real"] else shape


def build(v, step=None):
    p = plan(v)
    shape = nut(p) if p["nut"] else bolt(p)
    name = (t("アイナット", "Eye nut") if p["nut"] else t("アイボルト", "Eye bolt")) + f" M{p['d']}"
    gap = p["a"] * 1.25
    return [("EyeNut" if p["nut"] else "EyeBolt", name + (f" ({i + 1})" if p["count"] > 1 else ""), shape.translated(vec(i * gap, 0, 0)) if i else shape, COLORS[p["nut"]]) for i in range(p["count"])]


class EyeBoltDialog(Kit.KitDialog):
    PICTURE = (360, 400)

    def __init__(self, parent=None):
        super(EyeBoltDialog, self).__init__(t("アイボルト作成", "Eye Bolts"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("アイボルト（おねじ）", "Eye bolt (male thread)"), t("アイナット（めねじ）", "Eye nut (female thread)")])
        self.combo_size = self.combo(t("ねじの太さ:", "Thread size:"), [f"M{d}" for d in BOLTS], 3)
        self.spin_long = self.spin(t("ねじの長さ:", "Thread length:"), 22, 5, 300, 1)
        self.chk_real = self.check(t("ねじ山を作る（外すと、ただの丸い棒と穴）", "Model real threads (off = plain rod and hole)"), True)
        self.spin_play = self.spin(t("ねじのすき間（直径で。印刷して合わせるとき 0.4）:", "Thread clearance (diameter, 0.4 for printed parts):"), 0.0, 0, 1.2, 0.05, decimals=2)
        self.spin_count = self.whole(t("個数:", "Quantity:"), 1, 1, 20)
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.combo_size.currentIndexChanged.connect(self.pick)
        self.start()

    def sizes(self):
        return list(NUTS if self.combo_kind.currentIndex() == 1 else BOLTS)

    def size(self):
        rows = self.sizes()
        return rows[min(max(self.combo_size.currentIndex(), 0), len(rows) - 1)]

    def pick_kind(self, *_args):
        """アイナットは、太さの種類が少ない。今の太さに近い物を選ぶ"""
        rows = self.sizes()
        want = getattr(self, "last", 12)
        self.combo_size.blockSignals(True)
        self.combo_size.clear()
        self.combo_size.addItems([f"M{d}" for d in rows])
        self.combo_size.setCurrentIndex(min(range(len(rows)), key=lambda i: abs(rows[i] - want)))
        self.combo_size.blockSignals(False)
        self.pick()

    def pick(self, *_args):
        self.last = self.size()
        if self.combo_kind.currentIndex() == 0:
            self.spin_long.setValue(BOLTS[self.last][7])
        self.refresh()

    def values(self):
        d = self.size()
        return {"nut": self.combo_kind.currentIndex() == 1, "d": d, "long": self.spin_long.value(), "real": self.chk_real.isChecked(), "play": self.spin_play.value(), "count": self.spin_count.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        self.spin_long.setEnabled(not v["nut"])
        good, notes = True, []
        lines = ["<b>" + (f"JIS B 1169  M{p['d']}" if v["nut"] else f"JIS B 1168  M{p['d']}") + "</b>",
                 t(f"輪の外径 {p['a']:g}・内径 {p['b']:g}・太さ {p['c']:g} mm、座の径 {p['D']:g} mm", f"Ring {p['a']:g} outside, {p['b']:g} inside, {p['c']:g} mm thick, seat {p['D']:g} mm"),
                 t(f"座面から輪の上まで {p['h'] + p['a'] / 2:g} mm、重さ 約 {p['kg']:g} kg（鋼）", f"Seat to top {p['h'] + p['a'] / 2:g} mm, about {p['kg']:g} kg in steel"),
                 t(f"使用荷重（規格の鋼の品）: 垂直づり {p['load']:g} kN（約 {p['load'] / 9.80665 * 1000:.0f} kg）。45度づりは、2個で同じ値", f"Rated load (standard steel parts): {p['load']:g} kN (about {p['load'] / 9.80665 * 1000:.0f} kg) vertical, or the same for two at 45 degrees")]
        if not v["nut"]:
            if p["long"] < 4 * p["P"] + p["e"] and v["real"]:
                notes.append(t("ねじが短すぎます。長くしてください。", "The thread is too short. Make it longer."))
                good = False
            elif p["long"] < p["usual"]:
                notes.append(t(f"規格の長さ {p['usual']:g} mm より短いので、上の荷重では使えません。", f"Shorter than the standard {p['usual']:g} mm, so the rated load does not apply."))
        notes.append("<b>" + t("3Dプリントした物や、自分で削った物で、物をつらないでください。つるときは、規格の刻印のある鋼の品を使います。", "Never lift with a printed or home-made part. Use a marked standard steel part for lifting.") + "</b>")
        notes.append(t("横向きに引くと、曲がって折れます。座面を相手にぴったり付けて使います。", "Side loads bend and break it. The seat must sit flat on the part."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        tone = tuple(int(255 * c) for c in COLORS[p["nut"]])
        bottom = 0 if p["nut"] else -p["long"]
        place, k = Kit.fit([(-p["a"] / 2, bottom), (p["a"] / 2 + p["D"] * 0.2, p["h"] + p["a"] / 2)], width, height, 26)
        D, low = p["D"] / 2, p["h"] - p["b"] / 2
        if not p["nut"]:
            r, n = p["d"] / 2, max(int((p["long"] - p["e"]) / p["P"]), 1)
            side = [(p["g"] / 2, 0), (p["g"] / 2, -p["e"])]
            for i in range(n):
                z = -p["e"] - i * p["P"]
                side += [(r, z - p["P"] * 0.25), (r - (0.6134 * p["P"] if p["real"] else 0), z - p["P"] * 0.75)]
            side.append((r - 0.6134 * p["P"], -p["long"]))
            Kit.polygon(painter, place, side + [(-x, z) for x, z in side[::-1]], tone)
        top = max(0.62 * p["c"], 0.25 * p["D"])
        Kit.polygon(painter, place, Kit.circle(0, p["h"], p["a"] / 2, 60), tone)
        Kit.polygon(painter, place, [(-D, 0), (D, 0), (D, min(p["t"], low - 0.5)), (top, low), (-top, low), (-D, min(p["t"], low - 0.5))], tone)
        Kit.polygon(painter, place, Kit.circle(0, p["h"], p["b"] / 2, 60), (255, 255, 255))
        if p["nut"]:
            Kit.polyline(painter, place, [(-p["d"] / 2, 0), (-p["d"] / 2, p["t"])], (110, 90, 40))
            Kit.polyline(painter, place, [(p["d"] / 2, 0), (p["d"] / 2, p["t"])], (110, 90, 40))
        Kit.words(painter, place, k, 0, p["h"], p["b"] * 0.8, p["b"] * 0.25, f"φ{p['b']:g}")


class Tool_MakeEyeBolt:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "eye_bolt.png"), "MenuText": "アイボルト作成",
                "ToolTip": "輪の付いたボルト（アイボルト JIS B 1168、M6～M64）と、アイナット（JIS B 1169、M6～M30）を作ります。ねじの太さを選ぶと規格の寸法が入り、使用荷重と重さも出ます"}

    def Activated(self):
        dlg = EyeBoltDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("アイボルト作成", "Eye Bolts"), "EyeBolt", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeEyeBolt", Tool_MakeEyeBolt())

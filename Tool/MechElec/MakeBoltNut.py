# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeBoltNut.py
"""ボルト・ナット・座金を、ねじ山つきで作る（メートル並目ねじ M6～M24）

山の形は、角度 60°、おねじの高さ 0.6134 P、めねじの高さ 0.5413 P、平らな山の先 P/8（P はピッチ）。
すき間は、ボルトを細く、ナットを太く、半分ずつ分ける。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

# (呼び径, ピッチ, 二面幅, 頭の高さ, ナットの高さ, 六角穴の二面幅, 座金の内径, 外径, 厚さ)
SIZES = ((6, 1.0, 10, 4.0, 5.2, 5, 6.4, 12, 1.6), (8, 1.25, 13, 5.3, 6.8, 6, 8.4, 16, 1.6), (10, 1.5, 16, 6.4, 8.4, 8, 10.5, 20, 2.0), (12, 1.75, 18, 7.5, 10.8, 10, 13.0, 24, 2.5),
         (16, 2.0, 24, 10.0, 14.8, 14, 17.0, 30, 3.0), (20, 2.5, 30, 12.5, 18.0, 17, 21.0, 37, 3.0), (24, 3.0, 36, 15.0, 21.5, 19, 25.0, 44, 4.0))
HEX, SOCKET, KNOB = range(3)
COLORS = ((0.66, 0.70, 0.76), (0.90, 0.68, 0.25), (0.55, 0.60, 0.68))
SLOPE = math.tan(math.radians(30))


def plan(v):
    p = dict(v)
    p["d"], p["P"], p["s"], p["k"], p["m"], p["hex"], *p["washer_size"] = SIZES[v["size"]]
    if v["head"] != HEX:
        p["k"] = float(p["d"]) if v["head"] == SOCKET else 0.9 * p["d"]
    p["thread"] = min(v["thread"], v["long"])
    return p


def ridge(r_in, high, pitch, z0, z1, fade):
    """らせんに巻いた山。根元は r_in で、その内側へ少し入り込ませて、芯の円柱とつなぐ。fade: 両端を芯の中へ消す"""
    tip = pitch / 16
    foot = tip + high * SLOPE
    sink = 0.35 * high
    turns = (z1 - z0) / pitch
    n = max(12, int(math.ceil(turns * 16)))
    short = min(0.2, 0.3 / turns)                    # 両端の、山がだんだん低くなる長さ（全体に対する割合）
    rows = []
    for i in range(n + 1):
        f = i / n
        a, z = 2 * math.pi * turns * f, z0 + (z1 - z0) * f
        up = high
        if fade:
            x = min(1.0, f / short, (1 - f) / short)
            up = -0.2 * sink + (high + 0.2 * sink) * (0.5 - 0.5 * math.cos(math.pi * x))
        ring = [vec(r * math.cos(a), r * math.sin(a), z + h) for r, h in ((r_in - sink, -foot), (r_in - sink, foot), (r_in + up, tip), (r_in + up, -tip))]
        rows.append(Part.makePolygon(ring + ring[:1]))
    about = (foot + tip) * (high + 2 * sink) * 2 * math.pi * r_in * turns
    for ruled in (False, True):                      # なめらかな面で作れないときは、平らな面をつないで作る
        try:
            solid = Part.makeLoft(rows, True, ruled)
            if solid.isValid() and (ruled or 0.3 * about < abs(solid.Volume) < 1.7 * about):
                break
        except Exception:
            if ruled:
                raise
    if solid.Volume < 0:
        solid.reverse()
    return solid


def six(s, high, z=0.0):
    r = s / math.sqrt(3)
    return Kit.plate([(r * math.cos(math.radians(60 * i)), r * math.sin(math.radians(60 * i))) for i in range(6)], high, z)


def bolt(p):
    d, pitch, k = p["d"], p["P"], p["k"]
    r = (d - p["play"] / 2) / 2                      # 直径で、すき間の半分だけ細くする
    high = 0.6134 * pitch
    core = r - high
    if p["head"] == HEX:
        head = six(p["s"], k).common(Part.makeCone(0.475 * p["s"], 0.475 * p["s"] + k / SLOPE, k))
    elif p["head"] == SOCKET:
        head = Part.makeCylinder(0.75 * d, k)
    else:
        big = 1.5 * d
        head = Kit.carve(Part.makeCylinder(big, k), [Part.makeCylinder(0.35 * d, k + 2, vec((big + 0.18 * d) * math.cos(a * math.pi / 3), (big + 0.18 * d) * math.sin(a * math.pi / 3), -1)) for a in range(6)])
    end = k + p["long"]
    smooth = p["long"] - p["thread"]
    drop = min(high, p["long"] * 0.2)                # 先の面取り
    parts = [Part.makeCylinder(core if p["real"] else r, p["long"] + 0.5 - drop, vec(0, 0, k - 0.5)), Part.makeCone(core if p["real"] else r, (core if p["real"] else r) - drop, drop, vec(0, 0, end - drop))]
    if p["real"] and smooth > 0.2:
        parts.append(Part.makeCylinder(r, smooth + 0.5, vec(0, 0, k - 0.5)))
    shape = Kit.join(head, parts)
    if p["real"]:
        first = k + max(smooth, 0.0) + 0.55 * pitch  # 太い軸へは食い込ませない（山の先と同じ太さなので、合わせる計算がとても遅くなる）
        shape = Kit.join(shape, [ridge(core, high, pitch, first, end - 0.5 * pitch, True)])
    if p["head"] == SOCKET:
        shape = Kit.carve(shape, [six(p["hex"] + 0.2, 0.55 * d + 1, -1)])
    return shape


def nut(p):
    d, pitch, m, s = p["d"], p["P"], p["m"], p["s"]
    wide = p["play"] / 4                             # 半径で、すき間の半分だけ太くする
    cone = 0.475 * s
    body = six(s, m).common(Part.makeCone(cone, cone + m / SLOPE, m)).common(Part.makeCone(cone + m / SLOPE, cone, m))
    low = d / 2 + wide - 0.5413 * pitch
    if not p["real"]:
        return Kit.carve(body, [Part.makeCylinder(d / 2 + wide, m + 2, vec(0, 0, -1))])
    top = d / 2 + wide + 0.1 * pitch                 # 入口の面取り
    deep = top - low
    side = [(0, -1), (top + 1, -1), (low, deep), (low, m - deep), (top + 1, m + 1), (0, m + 1)]                      # 面取りと下穴を、1つの回した形にする
    ring = [vec(x, 0, z) for x, z in side]
    bore = Part.Face(Part.makePolygon(ring + ring[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)
    if bore.Volume < 0:
        bore.reverse()
    thread = ridge(low, 0.5413 * pitch, pitch, -1.5 * pitch, m + 1.5 * pitch, False)
    try:
        return Kit.carve(Kit.carve(body, [bore]), [thread])
    except ValueError:                               # だめなときは、入口の面取りなしで作る
        return Kit.carve(body, [Part.makeCylinder(low, m + 2, vec(0, 0, -1)), thread])


def build(p, step=None):
    out, x = [], 0.0
    name = f"M{p['d']}"
    far = {HEX: p["s"] / math.sqrt(3), SOCKET: 0.75 * p["d"], KNOB: 1.5 * p["d"]}[p["head"]]
    if p["bolt"]:
        out.append(("Bolt", t(f"ボルト {name} × {p['long']:g}", f"Bolt {name} x {p['long']:g}"), bolt(p), COLORS[0]))
        x = far + 4
    if step:
        step(50)
    if p["nut"]:
        shape = nut(p)
        r = p["s"] / math.sqrt(3)
        x += r if x else 0
        shape.translate(vec(x, 0, 0))
        out.append(("Nut", t(f"ナット {name}", f"Nut {name}"), shape, COLORS[1]))
        x += r + 4
    if p["washer"]:
        inner, outer, thick = p["washer_size"]
        x += outer / 2 if x else 0
        ring = Part.makeCylinder(outer / 2, thick).cut(Part.makeCylinder((inner + 0.2) / 2, thick + 2, vec(0, 0, -1)))
        ring.translate(vec(x, 0, 0))
        out.append(("Washer", t(f"座金 {name}", f"Washer {name}"), ring, COLORS[2]))
    return out


class BoltNutDialog(Kit.KitDialog):
    PICTURE = (460, 260)

    def __init__(self, parent=None):
        super(BoltNutDialog, self).__init__(t("ボルト・ナット作成", "Bolts and Nuts"), parent)
        self.combo_size = self.combo(t("ねじの太さ:", "Thread size:"), [f"M{s[0]}（P {s[1]:g}）" for s in SIZES], 3)
        self.chk_bolt = self.check(t("ボルトを作る", "Make the bolt"), True)
        self.combo_head = self.combo(t("頭の形:", "Head:"), [t("六角", "Hexagonal"), t("六角穴付き（六角レンチで回す）", "Socket head (hex key)"), t("つまみ（手で回す）", "Knob (hand-turned)")])
        self.spin_long = self.spin(t("首の下の長さ:", "Length under the head:"), 40, 8, 150, 5)
        self.spin_thread = self.spin(t("ねじを切る長さ:", "Thread length:"), 30, 6, 150, 5)
        self.chk_nut = self.check(t("ナットを作る", "Make the nut"), True)
        self.chk_washer = self.check(t("座金（ワッシャー）を作る", "Make the washer"), True)
        self.chk_real = self.check(t("ねじ山を作る（外すと、ただの丸い棒と穴）", "Model real threads (off = plain rod and hole)"), True)
        self.spin_play = self.spin(t("ボルトとナットのすき間（直径で）:", "Bolt-to-nut clearance (diameter):"), 0.4, 0, 1.2, 0.05, decimals=2)
        self.start()

    def values(self):
        return {"size": self.combo_size.currentIndex(), "bolt": self.chk_bolt.isChecked(), "head": self.combo_head.currentIndex(), "long": self.spin_long.value(), "thread": self.spin_thread.value(),
                "nut": self.chk_nut.isChecked(), "washer": self.chk_washer.isChecked(), "real": self.chk_real.isChecked(), "play": self.spin_play.value()}

    def status(self):
        v = self.values()
        for box in (self.combo_head, self.spin_long, self.spin_thread):
            box.setEnabled(v["bolt"])
        p = plan(v)
        lines = ["<b>" + t(f"M{p['d']}・ピッチ {p['P']:g} mm・二面幅 {p['s']} mm", f"M{p['d']}, pitch {p['P']:g} mm, {p['s']} mm across flats") + "</b>", t(f"頭の高さ {p['k']:g} mm・ナットの高さ {p['m']:g} mm", f"Head height {p['k']:g} mm, nut height {p['m']:g} mm")]
        notes, good = [], True
        if not (v["bolt"] or v["nut"] or v["washer"]):
            notes.append(t("作る物を1つ以上選んでください。", "Choose at least one part."))
            good = False
        if v["bolt"] and v["real"] and p["thread"] < 4 * p["P"]:
            notes.append(t(f"ねじが短すぎます。{math.ceil(4 * p['P'])} mm 以上にしてください。", f"The thread is too short. Use {math.ceil(4 * p['P'])} mm or more."))
            good = False
        if v["play"] > 0.45 * p["P"]:
            notes.append(t("すき間が大きいので、ねじがゆるくなります。", "This clearance makes a loose thread."))
        if v["real"] and v["size"] < 2:
            notes.append(t("M6・M8 の山は細かいので、0.4 mm のノズルでは、うまく出ないことがあります。M10 以上がおすすめです。", "M6 and M8 threads are fine and may not print well with a 0.4 mm nozzle. M10 or larger is recommended."))
        if v["bolt"] and v["real"] and p["thread"] / p["P"] > 30:
            notes.append(t("ねじが長いので、作るのに少し時間がかかります。", "A long thread takes a while to build."))
        notes.append(t("樹脂のボルトは、金属よりずっと弱い物です。力のかかる所や、人が乗る物には使わないでください。", "Plastic bolts are far weaker than metal. Do not use them under load or to support people."))
        return lines, notes, good

    def paint(self, painter, width, height):
        """左にボルトの横向き、右にナットと座金"""
        p = plan(self.values())
        d, pitch = p["d"], p["P"]
        grey, gold = tuple(int(c * 255) for c in COLORS[0]), tuple(int(c * 255) for c in COLORS[1])
        full = p["k"] + p["long"]
        half = {HEX: p["s"] / math.sqrt(3), SOCKET: 0.75 * d, KNOB: 1.5 * d}[p["head"]]
        x = (full + 6 if p["bolt"] else 0) + p["s"] / math.sqrt(3)
        last = x + p["s"] / math.sqrt(3) + 4 + p["washer_size"][1]
        place, _k = Kit.fit([(0, -max(half, p["washer_size"][1] / 2)), (last, max(half, p["washer_size"][1] / 2))], width, height)
        if p["bolt"]:
            Kit.polygon(painter, place, [(0, -half), (p["k"], -half), (p["k"], half), (0, half)], grey)
            up, down = [], []
            start = full - p["thread"]
            if p["real"]:
                n = int(p["thread"] / pitch)
                for i in range(n):
                    z = start + i * pitch
                    up += [(z, d / 2 - 0.6134 * pitch), (z + pitch / 2, d / 2)]
                    down += [(z + pitch / 2, 0.6134 * pitch - d / 2), (z + pitch, -d / 2)]
            shank = [(p["k"], d / 2), (start, d / 2)] + up + [(full, d / 2 - 0.6134 * pitch), (full, 0.6134 * pitch - d / 2)] + down[::-1] + [(start, -d / 2), (p["k"], -d / 2)]
            Kit.polygon(painter, place, shank, grey)

        def _round(cx, r, n=36):
            return [(cx + r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)) for i in range(n)]
        if p["nut"]:
            Kit.polygon(painter, place, _round(x, p["s"] / math.sqrt(3), 6), gold)
            Kit.polygon(painter, place, _round(x, d / 2), (255, 255, 255))
        if p["washer"]:
            at = last - p["washer_size"][1] / 2
            Kit.polygon(painter, place, _round(at, p["washer_size"][1] / 2), grey)
            Kit.polygon(painter, place, _round(at, p["washer_size"][0] / 2), (255, 255, 255))


class Tool_MakeBoltNut:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "bolt_nut.png"), "MenuText": "ボルト・ナット作成",
                "ToolTip": "M6～M24 のボルト・ナット・座金を、本物のねじ山つきで作ります。頭は六角・六角穴付き・つまみから選べ、3D プリンター用にすき間を調整できます"}

    def Activated(self):
        dlg = BoltNutDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ボルト・ナット作成", "Bolts and Nuts"), "BoltNut", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeBoltNut", Tool_MakeBoltNut())

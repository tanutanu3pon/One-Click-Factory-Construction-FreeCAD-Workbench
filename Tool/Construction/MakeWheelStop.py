# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeWheelStop.py
"""車止め。駐車場のタイヤ止め（コンクリート・ゴム・パイプ）と、歩道や公園の入口の逆U字の柵。地面が z = 0"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.RoadKit as Road
from Core.MakeKit import t, vec

BLOCK, RUBBER, PIPE, ARCH = range(4)
PAINTS = ((0.74, 0.76, 0.79), (0.97, 0.78, 0.10), (0.32, 0.22, 0.16), (0.96, 0.96, 0.96))


def profile(wide, high, top, r):
    """上の細い、角の丸い断面"""
    a, b = wide / 2, top / 2
    c = r * (1 - math.sqrt(0.5))
    return [("line", (-a, 0.0)), ("line", (a, 0.0)), ("line", (b, high - r)), ("arc", (b - c, high - c), (b - r, high)), ("line", (-b + r, high)), ("arc", (-b + c, high - c), (-b, high - r))]


def piece(v):
    """車止め1個: [(名前, 表示名, 形, 色), ...]。中心が原点、車は -y の側から来る。長い向きは x"""
    k, L, H = v["kind"], v["size"], v["high"]
    if k in (BLOCK, RUBBER):
        wide, top = (150.0, 110.0) if k == BLOCK else (150.0, 90.0)
        n = 1 if k == BLOCK else 5
        out = []
        for i in range(n):                           # ゴムは、黒と黄色を交互に並べる
            one = Road.sweep(profile(wide, H, top, 15 if k == BLOCK else 25), L / n, -L / 2 + i * L / n)
            one.rotate(vec(0, 0, 0), vec(0, 0, 1), -90)
            out.append(one)
        holes = [Part.makeCylinder(8, H + 40, vec(s * L * (0.3 if n == 1 else 0.4), 0, -20)) for s in (-1, 1)] + [Part.makeCylinder(16, H, vec(s * L * (0.3 if n == 1 else 0.4), 0, H - 25)) for s in (-1, 1)]
        if n == 1:
            body = Kit.carve(out[0], holes)
            slope = math.degrees(math.atan((wide - top) / 2 / (H - 15)))
            marks = []
            for s in (-1, 1):                        # 反射板
                m = Part.makeBox(90, 6, 40, vec(-45, -3, -20))
                m.rotate(vec(0, 0, 0), vec(1, 0, 0), -slope)
                m.translate(vec(s * L * 0.3, -(wide + top) / 4 - 2.0, H * 0.5))
                marks.append(m.cut(body))
            return [("Stop_Body", t("車止め（コンクリート）", "Wheel stop (concrete)"), body, Road.LIGHT), ("Stop_Mark", t("反射板", "Reflectors"), Part.makeCompound(marks), Road.YELLOW)]
        out = [Kit.carve(q, [h for h in holes if abs(h.BoundBox.Center.x - q.BoundBox.Center.x) < L / n / 2]) for q in out]
        return [("Stop_Body", t("車止め（ゴム・黒）", "Wheel stop (rubber, black)"), Part.makeCompound(out[::2]), Road.BLACK), ("Stop_Mark", t("車止め（黄色）", "Wheel stop (yellow)"), Part.makeCompound(out[1::2]), Road.YELLOW)]
    d, deep = v["d"], v["deep"]
    bend = min(150.0 if k == ARCH else 80.0, L / 3, H * 0.45)
    bend = max(bend, d * 0.75)
    a, z = L / 2 - d / 2, H - d / 2
    bar = Road.rod([(-a, 0, -deep), (-a, 0, z), (a, 0, z), (a, 0, -deep)], d, bend)
    extra = []
    if k == PIPE and L > 1200:                       # 長いときは、中央にも足を付ける
        extra.append(Part.makeCylinder(d / 2 * 0.98, z + deep, vec(0, 0, -deep)))
    if k == ARCH and v["rail"]:                      # 白い杖で気づける、低い横棒
        extra.append(Part.makeCylinder(d / 2 * 0.7, 2 * a, vec(-a, 0, 200), vec(1, 0, 0)))
    if extra:
        bar = Kit.join(bar, extra)
    color = PAINTS[v["paint"]]
    out = [("Stop_Body", t("車止めのパイプ", "Pipe barrier"), bar, color)]
    if k == ARCH and H > 450:
        out.append(("Stop_Mark", t("反射テープ", "Reflective bands"), Part.makeCompound([Road.sleeve(d / 2, 1.5, H * 0.55, H * 0.55 + 60).translated(vec(s * a, 0, 0)) for s in (-1, 1)]), Road.YELLOW if v["paint"] != 1 else Road.RED))
    feet = [-a, a] + ([0.0] if k == PIPE and L > 1200 else [])
    w = 250.0
    bases = [Kit.carve(Part.makeBox(w, w, deep + 50, vec(x - w / 2, -w / 2, -deep - 50)), [Part.makeCylinder(d / 2, deep + 5, vec(x, 0, -deep))]) for x in feet]
    out.append(("Stop_Base", t("基礎コンクリート", "Concrete footings"), Part.makeCompound(bases), Road.DARK))
    return out


def places(v):
    """車止めの中心の位置（x）と、全体の幅"""
    if v["kind"] == ARCH:
        step = v["size"] + v["clear"]
        return [i * step for i in range(v["count"])], v["count"] * step - v["clear"]
    each = [0.0] if v["kind"] == PIPE else [-v["pair"] / 2, v["pair"] / 2]
    return [(i + 0.5) * v["stall"] + q for i in range(v["count"]) for q in each], v["count"] * v["stall"]


def build(v, step=None):
    one = piece(v)
    xs, wide = places(v)
    rows = [(a, b, Part.makeCompound([s.translated(vec(x, 0, 0)) for x in xs]), c) for a, b, s, c in one]
    if v["lines"] and v["kind"] != ARCH:
        back = v["back"]                             # 枠の奥の線は、車止めの前の面から back だけ先
        face = v["d"] / 2 if v["kind"] == PIPE else 75.0
        y1 = back - face
        rows.append(("Stop_Line", t("駐車枠の白線", "Stall lines"), Part.makeCompound([Part.makeBox(150, v["depth"], 2, vec(i * v["stall"] - 75, y1 - v["depth"], 0)) for i in range(v["count"] + 1)]), Road.WHITE))
    return rows


class WheelStopDialog(Kit.KitDialog):
    PICTURE = (420, 360)

    def __init__(self, parent=None):
        super(WheelStopDialog, self).__init__(t("車止めを作る", "Wheel Stops and Barriers"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), [t("駐車場の車止め（コンクリート）", "Parking wheel stop (concrete)"), t("駐車場の車止め（ゴム、黒と黄色）", "Parking wheel stop (rubber, black and yellow)"), t("駐車場の車止め（低いパイプ）", "Parking wheel stop (low pipe)"), t("逆U字の車止め（歩道や公園の入口）", "Arch barrier (sidewalk or park entrance)")])
        self.spin_size = self.spin(t("車止めの幅:", "Width of one stop:"), 600, 300, 2500, 50, decimals=0)
        self.spin_high = self.spin(t("高さ:", "Height:"), 120, 70, 1000, 10, decimals=0)
        self.combo_d = self.combo(t("パイプの太さ:", "Pipe diameter:"), ["48.6 mm", "60.5 mm", "76.3 mm", "89.1 mm", "101.6 mm", "114.3 mm"], 1)
        self.spin_deep = self.spin(t("地面に埋める深さ:", "Depth in the ground:"), 250, 100, 600, 50, decimals=0)
        self.combo_paint = self.combo(t("パイプの色:", "Pipe color:"), [t("ステンレス", "Stainless"), t("黄色", "Yellow"), t("こげ茶", "Dark brown"), t("白", "White")])
        self.chk_rail = self.check(t("低い横棒を付ける（白い杖で気づけるように）", "Add a low rail (detectable with a white cane)"), True)
        self.spin_count = self.whole(t("駐車する台数・柵の数:", "Number of stalls or barriers:"), 3, 1, 50)
        self.spin_stall = self.spin(t("1台の幅:", "Stall width:"), 2500, 1800, 4000, 50, decimals=0)
        self.spin_depth = self.spin(t("枠の奥行き:", "Stall depth:"), 5000, 3000, 13000, 100, decimals=0)
        self.spin_pair = self.spin(t("左右の車止めの、中心の間隔:", "Spacing of the two stops:"), 1500, 700, 2500, 50, decimals=0)
        self.spin_back = self.spin(t("枠の奥から、車止めの前の面まで:", "From the stall end to the stop face:"), 900, 300, 2000, 50, decimals=0)
        self.chk_lines = self.check(t("駐車枠の白線も作る", "Also make the stall lines"), True)
        self.spin_clear = self.spin(t("柵と柵のすき間:", "Gap between barriers:"), 1000, 300, 3000, 50, decimals=0)
        Road.unit_combo(self)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        size, high, d = ((600, 120, 1), (600, 100, 1), (1800, 120, 1), (700, 700, 2))[self.combo_kind.currentIndex()]
        was, self._ready = self._ready, False
        self.spin_size.setValue(size)
        self.spin_high.setValue(high)
        self.combo_d.setCurrentIndex(d)
        self._ready = was
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "size": self.spin_size.value(), "high": self.spin_high.value(), "d": (48.6, 60.5, 76.3, 89.1, 101.6, 114.3)[self.combo_d.currentIndex()], "deep": self.spin_deep.value(), "paint": self.combo_paint.currentIndex(), "rail": self.chk_rail.isChecked(), "count": self.spin_count.value(),
                "stall": self.spin_stall.value(), "depth": self.spin_depth.value(), "pair": self.spin_pair.value(), "back": self.spin_back.value(), "lines": self.chk_lines.isChecked(), "clear": self.spin_clear.value(), "scale": Road.unit_of(self)}

    def status(self):
        v = self.values()
        k, pipe = v["kind"], v["kind"] in (PIPE, ARCH)
        for box in (self.combo_d, self.spin_deep, self.combo_paint):
            box.setEnabled(pipe)
        for box in (self.spin_stall, self.spin_depth, self.spin_back, self.chk_lines):
            box.setEnabled(k != ARCH)
        self.chk_rail.setEnabled(k == ARCH)
        self.spin_clear.setEnabled(k == ARCH)
        self.spin_pair.setEnabled(k in (BLOCK, RUBBER))
        notes, good = [], True
        if k in (BLOCK, RUBBER):
            if v["pair"] < v["size"] + 20 or v["pair"] + v["size"] > v["stall"] - 100:
                return [], [t("左右の車止めが、ぶつかるか、枠からはみ出します。", "The two stops collide or stick out of the stall.")], False
            if v["high"] > 200:
                return [], [t("高さは 200 mm までにしてください。", "Use a height of 200 mm or less.")], False
        elif v["size"] < 4 * v["d"] + 100 or v["high"] < 1.6 * v["d"] or k == PIPE and (v["size"] > v["stall"] - 200 or v["high"] > 300) or k == ARCH and v["rail"] and v["high"] < 350:
            return [], [t("この幅・高さ・太さの組み合わせでは作れません。", "This width, height and pipe size do not work together.")], False
        xs, wide = places(v)
        lines = ["<b>" + t(f"車止め {len(xs)} 個、全体の幅 {wide / 1000:.2f} m", f"{len(xs)} stops, {wide / 1000:.2f} m wide in total") + "</b>"]
        if k != ARCH:
            lines.append(t(f"駐車 {v['count']} 台。タイヤが当たってから、車の後ろが約 {v['back'] / 10:.0f} cm まで出てもよい位置です。", f"{v['count']} stalls. The car may overhang the stop by up to about {v['back'] / 10:.0f} cm."))
            if v["high"] > 130:
                notes.append(t("車の下が低いと、ぶつかることがあります。120 mm 以下がふつうです。", "Low cars may scrape. 120 mm or less is usual."))
            if v["back"] < 800:
                notes.append(t("車の後ろが、枠の奥の壁や柵に当たるおそれがあります。", "The rear of the car may hit a wall or fence behind the stall."))
            notes.append(t("人がつまずかないように、通路には置かないでください。アンカーピンと接着剤で、しっかり留めます。", "Keep them out of walkways so nobody trips. Fix them firmly with anchor pins and adhesive."))
        else:
            if v["clear"] < 900:
                notes.append("<b>" + t("車いすが通るには、すき間を 90 cm 以上にしてください。", "Wheelchairs need a gap of 90 cm or more.") + "</b>")
            elif v["clear"] >= 1400:
                notes.append(t("すき間が 1.4 m 以上あると、軽自動車が入れることがあります。", "With gaps of 1.4 m or more, small cars may get through."))
            else:
                lines.append(t("車いすは通れて、車は入れないすき間です。", "Wheelchairs can pass but cars cannot."))
            notes.append(Road.table_note())
        return lines, notes, good

    def paint(self, painter, width, height):
        v = self.values()
        k, L, H = v["kind"], v["size"], v["high"]

        def _tone(c):
            return tuple(int(255 * q) for q in c)
        if k != ARCH:                                # 上から見た駐車枠
            n = min(v["count"], 3)
            wide, deep = n * v["stall"], v["depth"]
            place, m = Kit.fit([(-200, -deep), (wide + 200, 200)], width, height)
            Kit.polygon(painter, place, Kit.box(-200, -deep, wide + 200, 200), (105, 110, 116), None)
            for i in range(n + 1):
                Kit.polygon(painter, place, Kit.box(i * v["stall"] - 75, -deep, i * v["stall"] + 75, 0), (250, 250, 250), None)
            xs, _w = places(dict(v, count=n))
            thick = v["d"] if k == PIPE else 150
            for x in xs:
                parts = 5 if k == RUBBER else 1
                for j in range(parts):
                    c = _tone(PAINTS[v["paint"]]) if k == PIPE else (230, 230, 224) if k == BLOCK else ((40, 40, 42), (246, 200, 30))[j % 2]
                    Kit.polygon(painter, place, Kit.box(x - L / 2 + j * L / parts, -v["back"], x - L / 2 + (j + 1) * L / parts, -v["back"] + thick), c)
            x = 0.5 * v["stall"]                     # 車のめやす
            Kit.polyline(painter, place, [(x - 850, -v["back"] - 3700), (x - 850, -120), (x + 850, -120), (x + 850, -v["back"] - 3700), (x - 850, -v["back"] - 3700)], (150, 200, 240), 2)
            return
        n, d, step = min(v["count"], 3), v["d"], L + v["clear"]
        place, m = Kit.fit([(-200, -v["deep"] - 60), (n * step - v["clear"] + 200, H + 80)], width, height)
        for i in range(n):
            x0 = i * step
            for x in (x0 + d / 2, x0 + L - d / 2):
                Kit.polygon(painter, place, Kit.box(x - 125, -v["deep"] - 50, x + 125, 0), _tone(Road.DARK))
            r = max(min(150.0, L / 3, H * 0.45), 0.75 * d)

            def _bow(g):                             # 外側・内側の線
                q = max(r + d / 2 - g, 1)
                return [(x0 + g, -v["deep"])] + [(x0 + g + q - q * math.cos(a), H - g - q + q * math.sin(a)) for a in (math.pi / 2 * j / 8 for j in range(9))] + [(x0 + L - g - q + q * math.sin(a), H - g - q + q * math.cos(a)) for a in (math.pi / 2 * j / 8 for j in range(9))] + [(x0 + L - g, -v["deep"])]
            Kit.polygon(painter, place, _bow(0) + _bow(d)[::-1], _tone(PAINTS[v["paint"]]))
            if v["rail"]:
                Kit.polygon(painter, place, Kit.box(x0 + d, 200 - 0.35 * d, x0 + L - d, 200 + 0.35 * d), _tone(PAINTS[v["paint"]]))
            for x in (x0, x0 + L - d):
                Kit.polygon(painter, place, Kit.box(x, H * 0.55, x + d, H * 0.55 + 60), _tone(Road.YELLOW if v["paint"] != 1 else Road.RED))
        Kit.polyline(painter, place, [(-200, 0), (n * step - v["clear"] + 200, 0)], (90, 90, 90), 2)
        if n > 1:
            Kit.words(painter, place, m, L + v["clear"] / 2, H * 0.3, v["clear"] * 0.9, H * 0.12, f"{v['clear']:g} mm", (30, 90, 170))


class Tool_MakeWheelStop:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "wheel_stop.png"), "MenuText": "車止めを作る",
                "ToolTip": "駐車場の車止め（コンクリート・ゴム・低いパイプ）を駐車枠に合わせて並べます。歩道や公園の入口に置く、逆U字の車止めも作れます"}

    def Activated(self):
        Road.make(t("車止めを作る", "Wheel Stops and Barriers"), "WheelStop", build, WheelStopDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeWheelStop", Tool_MakeWheelStop())

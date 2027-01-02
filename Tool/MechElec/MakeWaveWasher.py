# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MechElec/MakeWaveWasher.py
"""ウェーブワッシャー（波形のばね座金）。薄い輪が、ぐるりと波を打つ"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

# 呼び: (内径, 外径, 板厚, 自由高さ, 山の数)
SCREWS = {4: (4.3, 8.0, 0.2, 1.5, 3), 5: (5.4, 9.0, 0.3, 1.5, 3), 6: (6.4, 11.0, 0.3, 1.5, 3), 8: (8.5, 12.5, 0.3, 2.0, 3), 10: (10.5, 14.5, 0.3, 2.0, 3), 12: (12.5, 17.0, 0.3, 2.5, 3), 14: (14.5, 20.0, 0.3, 2.5, 3), 16: (16.7, 22.5, 0.3, 2.5, 3), 18: (18.7, 26.0, 0.3, 3.0, 3),
          20: (20.7, 29.1, 0.3, 3.0, 3), 24: (26.4, 34.2, 0.3, 3.5, 3), 30: (30.4, 39.3, 0.3, 3.5, 3)}
BEARINGS = {"6200": (19.7, 28.7, 0.25, 2.25, 3), "6201": (21.5, 30.4, 0.25, 3.03, 3), "6202": (24.3, 33.3, 0.25, 3.43, 3), "6203": (29.3, 38.3, 0.30, 4.03, 3), "6204": (31.9, 45.0, 0.30, 5.03, 3), "6205": (39.8, 49.9, 0.40, 5.43, 3),
            "6206": (45.8, 60.0, 0.45, 6.13, 3), "6207": (51.8, 69.8, 0.50, 6.83, 3), "6208": (57.3, 77.8, 0.50, 7.03, 3), "6210": (65.0, 87.0, 0.45, 7.44, 4)}
BOLT, BEARING, FREE = range(3)
E_MPA = (206000.0, 193000.0, 2100.0)                 # 鋼・ステンレス・樹脂（PETG くらい）
COLORS = ((0.45, 0.48, 0.53), (0.82, 0.84, 0.87), (0.30, 0.55, 0.85))


def build(v, step=None):
    a, b, T, n = v["inner"] / 2, v["outer"] / 2, v["thick"], v["waves"]
    amp = (v["high"] - T) / 2
    m = 12 * n                                       # 1つの波を、12 に分ける
    grid = []
    for r in (a, b):                                 # ふちの曲線。半径の向きには、まっすぐ（1つの波の高さは、内も外も同じ）
        rows = []
        for z in (-T / 2, T / 2):
            curve = Part.BSplineCurve()
            curve.interpolate([vec(r * math.cos(2 * math.pi * i / m), r * math.sin(2 * math.pi * i / m), z + amp * math.cos(2 * math.pi * n * i / m)) for i in range(m)], PeriodicFlag=True)
            rows.append(Part.Wire([curve.toShape()]))
        grid.append(rows)
    (il, ih), (ol, oh) = grid
    want = math.pi * (b * b - a * a) * T
    try:
        faces = [Part.makeRuledSurface(p, q) for p, q in ((il, ol), (ih, oh), (il, ih), (ol, oh))]
        shell = Part.makeShell([f for s in faces for f in s.Faces])
        shell.sewShape()
        solid = Part.makeSolid(shell.Shells[0])
        if solid.Volume < 0:
            solid.reverse()
        good = solid.isValid() and abs(solid.Volume / want - 1) < 0.05
    except Exception:
        good = False
    if not good:
        solid = sliced(a, b, T, amp, n)
    solid.translate(vec(0, 0, v["high"] / 2))
    gap = v["outer"] * 1.2
    name = t("ウェーブワッシャー", "Wave washer") + f" φ{v['inner']:g}×{v['outer']:g}"
    row = int(math.ceil(math.sqrt(v["count"])))
    return [("WaveWasher", name, solid.translated(vec((i % row) * gap, (i // row) * gap, 0)), COLORS[v["metal"]]) for i in range(v["count"])]


def sliced(a, b, T, amp, n):
    """予備の作り方: 波を半分ずつに分けて、断面の四角をつなぐ"""
    parts, each = [], 8
    for k in range(2 * n):
        rows = []
        for i in range(each + 1):
            f = math.pi * (k + i / each) / n
            z, c, s = amp * math.cos(n * f), math.cos(f), math.sin(f)
            ring = [vec(r * c, r * s, z + h) for r, h in ((a, -T / 2), (b, -T / 2), (b, T / 2), (a, T / 2))]
            rows.append(Part.makePolygon(ring + ring[:1]))
        one = Part.makeLoft(rows, True, False)
        if one.Volume < 0:
            one.reverse()
        parts.append(one)
    return Kit.join(parts[0], parts[1:])


def spring(v):
    """(1 mm つぶすのに要る力 N, 平らになるときの力 N, そのときの曲げ応力 N/mm²)。波形ばねの近似式に、ベアリング用の品の荷重の表に合わせた 0.73 をかける"""
    b, D, T, n = (v["outer"] - v["inner"]) / 2, (v["outer"] + v["inner"]) / 2, v["thick"], v["waves"]
    k = 0.73 * E_MPA[v["metal"]] * b * T ** 3 * n ** 4 / (2.4 * D ** 3) * v["outer"] / v["inner"]
    load = k * (v["high"] - T)
    return k, load, 3 * math.pi * load * D / (4 * b * T * T * n * n)


class WaveWasherDialog(Kit.KitDialog):
    PICTURE = (380, 360)

    def __init__(self, parent=None):
        super(WaveWasherDialog, self).__init__(t("ウェーブワッシャー作成", "Wave Washers"), parent)
        self.combo_use = self.combo(t("使う所:", "Use:"), [t("ねじ（ゆるみ止め・がた取り）", "Screws (anti-rattle)"), t("ベアリング（軽く押さえる）", "Bearings (preload)"), t("寸法を自由に決める", "Custom size")])
        self.combo_size = self.combo(t("大きさ:", "Size:"), [f"M{d}" for d in SCREWS], 3)
        self.spin_inner = self.spin(t("内径:", "Inner diameter:"), 8.5, 2, 400, 0.5, decimals=2)
        self.spin_outer = self.spin(t("外径:", "Outer diameter:"), 12.5, 3, 500, 0.5, decimals=2)
        self.spin_thick = self.spin(t("板の厚さ:", "Sheet thickness:"), 0.3, 0.05, 10, 0.05, decimals=2)
        self.spin_high = self.spin(t("自由な高さ（押していないとき）:", "Free height (unloaded):"), 2.0, 0.2, 60, 0.1, decimals=2)
        self.spin_waves = self.whole(t("山の数:", "Number of waves:"), 3, 2, 12)
        self.combo_metal = self.combo(t("材質:", "Material:"), [t("ばね鋼", "Spring steel"), t("ばね用ステンレス", "Spring stainless steel"), t("樹脂（3Dプリント）", "Plastic (3D print)")], 1)
        self.spin_count = self.whole(t("個数:", "Quantity:"), 1, 1, 50)
        self.combo_use.currentIndexChanged.connect(self.pick_use)
        self.combo_size.currentIndexChanged.connect(self.pick)
        self.start()

    def pick_use(self, *_args):
        use = self.combo_use.currentIndex()
        if use != FREE:
            self.combo_size.blockSignals(True)
            self.combo_size.clear()
            self.combo_size.addItems([f"M{d}" for d in SCREWS] if use == BOLT else list(BEARINGS))
            self.combo_size.setCurrentIndex(3)
            self.combo_size.blockSignals(False)
        self.pick()

    def pick(self, *_args):
        use = self.combo_use.currentIndex()
        if use != FREE:
            rows = list((SCREWS if use == BOLT else BEARINGS).values())
            was, self._ready = self._ready, False
            for box, x in zip((self.spin_inner, self.spin_outer, self.spin_thick, self.spin_high, self.spin_waves), rows[min(max(self.combo_size.currentIndex(), 0), len(rows) - 1)]):
                box.setValue(x)
            self._ready = was
        self.refresh()

    def values(self):
        return {"inner": self.spin_inner.value(), "outer": self.spin_outer.value(), "thick": self.spin_thick.value(), "high": self.spin_high.value(), "waves": self.spin_waves.value(), "metal": self.combo_metal.currentIndex(), "count": self.spin_count.value()}

    def status(self):
        v = self.values()
        self.combo_size.setEnabled(self.combo_use.currentIndex() != FREE)
        wide = (v["outer"] - v["inner"]) / 2
        if wide < 0.5 or v["high"] < 1.3 * v["thick"] or v["thick"] > wide or v["high"] > 0.25 * v["outer"] + v["thick"]:
            return [], [t("この寸法では、波の形になりません。外径を内径より大きく、高さは板の厚さの1.3倍から、外径の1/4までにしてください。", "These sizes do not make a wave washer. Make the outside larger than the inside, with a height from 1.3 times the thickness to a quarter of the outside diameter.")], False
        k, load, stress = spring(v)
        lines = ["<b>" + t(f"内径 {v['inner']:g}・外径 {v['outer']:g}・板 {v['thick']:g}・高さ {v['high']:g} mm、山 {v['waves']} つ", f"{v['inner']:g} inside, {v['outer']:g} outside, {v['thick']:g} sheet, {v['high']:g} mm high, {v['waves']} waves") + "</b>",
                 t(f"ばねの強さ 約 {k:.3g} N/mm、半分までつぶす力 約 {load / 2:.3g} N", f"Spring rate about {k:.3g} N/mm, about {load / 2:.3g} N at half deflection"),
                 t(f"平らになるまでの力 約 {load:.3g} N（約 {load / 9.80665:.2g} kg）", f"About {load:.3g} N ({load / 9.80665:.2g} kg) to flatten it")]
        notes = []
        safe = (v["high"] - v["thick"]) * min((1300, 1150, 40)[v["metal"]] / stress, 1.0)
        lines.append(t(f"高さ {v['high'] - safe:.2f} mm までなら、はなすと元に戻ります。それより押すと、少しへたります。", f"It springs back fully down to {v['high'] - safe:.2f} mm. Beyond that it sets a little."))
        if v["metal"] == 2:
            notes.append(t("樹脂のばねは、押したままだと、だんだん弱くなります。板の厚さは 0.8 mm 以上がおすすめです。", "Plastic springs relax under constant load. A thickness of 0.8 mm or more is recommended."))
        notes.append(t("力は、よく使われる近似式のめやすです（実物は 2〜3割 ちがうことがあります）。大事な所には、メーカーの品を使ってください。", "Forces come from a common approximate formula and may be off by 20 to 30%. Use a maker's part where it matters."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        b, a, n = v["outer"] / 2, v["inner"] / 2, v["waves"]
        amp, T, k = (v["high"] - v["thick"]) / 2, v["thick"], 0.34 * v["outer"] / max(v["high"], 1e-6)            # 横から見た図は、高さを強めて描く
        k = max(1.0, min(k, 6.0))
        drop = -b - 1.1 * v["high"] * k
        place, _k = Kit.fit([(-b, b), (b, drop - 0.6 * v["high"] * k)], width, height)
        tone = tuple(int(255 * c) for c in COLORS[v["metal"]])
        Kit.polygon(painter, place, Kit.circle(0, 0, b, 72), tone)
        for i in range(2 * n):                       # 山と谷を、濃さで示す
            f0, f1 = math.pi * (i - 0.25) / n, math.pi * (i + 0.25) / n
            ring = [(r * math.cos(f), r * math.sin(f)) for r, fs in ((a, (0, 1, 2, 3, 4)), (b, (4, 3, 2, 1, 0))) for f in (f0 + (f1 - f0) * q / 4 for q in fs)]
            Kit.polygon(painter, place, ring, tuple(min(255, int(c * (1.18 if i % 2 == 0 else 0.72))) for c in tone), None)
        Kit.polygon(painter, place, Kit.circle(0, 0, a, 72), (255, 255, 255))
        xs = [(-b + 2 * b * i / 80) for i in range(81)]
        line = [(x, drop + k * amp * math.cos(n * math.acos(max(-1.0, min(1.0, x / b))))) for x in xs]
        Kit.polygon(painter, place, [(x, z - k * T / 2) for x, z in line] + [(x, z + k * T / 2) for x, z in line[::-1]], tone)


class Tool_MakeWaveWasher:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "wave_washer.png"), "MenuText": "ウェーブワッシャー作成",
                "ToolTip": "波形に曲がった薄いばね座金（ウェーブワッシャー）を作ります。ねじ M4～M30 とベアリング 6200～6210 に合う寸法を選べ、ばねの強さのめやすも出ます"}

    def Activated(self):
        dlg = WaveWasherDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("ウェーブワッシャー作成", "Wave Washers"), "WaveWasher", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeWaveWasher", Tool_MakeWaveWasher())

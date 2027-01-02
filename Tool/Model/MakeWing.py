# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Model/MakeWing.py
"""模型飛行機の翼。NACA 4桁の翼型。前のふちが x = 0、後ろへ +x、左右が y、上が +z"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.Twist as Twist
from Core.MakeKit import t, vec

SOLID, FRAME, SHEET = range(3)
FOILS = (("2412", 2, 4, 12), ("4412", 4, 4, 12), ("0012", 0, 4, 12), ("2415", 2, 4, 15), ("6409", 6, 4, 9))
COLORS = ((0.94, 0.94, 0.92), (0.85, 0.20, 0.18), (0.18, 0.42, 0.78), (0.96, 0.76, 0.16), (0.90, 0.76, 0.54))


def foil(v, n=14):
    """翼型の輪郭（弦の長さ 1）。後ろのふちの上から、前を通って、下へ。後ろのふちは少し厚みを残す"""
    m, p, th = v["camber"] / 100, v["peak"] / 10, v["fat"] / 100
    up, low = [], []
    for i in range(n + 1):
        x = (1 - math.cos(math.pi * i / n)) / 2      # 前のふちに点を多く集める
        half = 5 * th * (0.2969 * math.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1015 * x ** 4) + 0.0015 * x
        if m > 0:
            yc = m / p ** 2 * (2 * p * x - x * x) if x < p else m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * x - x * x)
            s = math.atan(2 * m / p ** 2 * (p - x) if x < p else 2 * m / (1 - p) ** 2 * (p - x))
        else:
            yc = s = 0.0
        up.append((x - half * math.sin(s), yc + half * math.cos(s)))
        low.append((x + half * math.sin(s), yc - half * math.cos(s)))
    return up[::-1] + low[1:]


def station(v, u):
    """翼の付け根（u = 0）から先（u = 1）までの所の、(y, 弦の長さ, 前のふちの x, 高さ, ねじり)"""
    y = v["half"] * u
    c = v["root"] + (v["tip"] - v["root"]) * u
    return y, c, y * math.tan(math.radians(v["sweep"])), y * math.tan(math.radians(v["rise"])), -v["twist"] * u


def ring(v, u, side=1):
    """u の所の輪郭の点。弦の前から 1/4 の所を中心に、ねじり下げる"""
    y, c, x0, z0, tw = station(v, u)
    a = math.radians(tw)
    out = []
    for x, z in foil(v):
        q, h = (x - 0.25) * c, z * c
        out.append(vec(x0 + 0.25 * c + q * math.cos(a) + h * math.sin(a), side * y, z0 - q * math.sin(a) + h * math.cos(a)))
    return out


def bar(v, frac, d, side, grow=0.0):
    """翼の中を通る棒（桁）。前から frac の所"""
    def _at(u):
        y, c, x0, z0, tw = station(v, u)
        m, p = v["camber"] / 100, v["peak"] / 10
        yc = m / p ** 2 * (2 * p * frac - frac ** 2) if frac < p else m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * frac - frac ** 2)
        q = (frac - 0.25) * c
        return vec(x0 + frac * c, side * y, z0 + yc * c - q * math.sin(math.radians(tw)))
    a, b = _at(0.0), _at(v["reach"] / 100)
    u = b - a
    long_ = u.Length
    u.normalize()
    return Part.makeCylinder(d / 2, long_ + 2 * grow, a - u * grow, u)


def rib(v, u, th, side):
    """リブ1枚（肉抜きと、棒の穴つき）"""
    pts = ring(v, u, side)
    face = Part.Face(Part.makePolygon(pts + pts[:1]))
    body = face.extrude(vec(0, side * th, 0))
    if body.Volume < 0:
        body.reverse()
    y, c, x0, _z, _t = station(v, u)
    cuts = [bar(v, f, d + 0.2, side, 6) for f, d in spars(v) if u <= v["reach"] / 100 + 1e-9]
    for f in (0.14, 0.44, 0.58):                     # 軽くする穴
        r = 0.27 * v["fat"] / 100 * c * (1.0 if f < 0.5 else 0.8)
        if r > 1.2:
            x = x0 + f * c
            m, p = v["camber"] / 100, v["peak"] / 10
            yc = m / p ** 2 * (2 * p * f - f ** 2) if f < p else m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * f - f ** 2)
            z = station(v, u)[3] + yc * c - (f - 0.25) * c * math.sin(math.radians(station(v, u)[4]))
            cuts.append(Part.makeCylinder(r, 4 * th, vec(x, side * (y - 1.5 * th), z), vec(0, side, 0)))
    return Kit.carve(body, cuts)


def spars(v):
    """棒（桁）の [(前からの位置, 直径), ...]"""
    return [(0.30, v["rod"])] + ([(0.72, v["rod"] * 0.6)] if v["second"] else [])


def area(v):
    """翼の面積（mm²、左右とも）"""
    return (v["root"] + v["tip"]) * v["half"]


def build(v, step=None):
    color, sides, rows = COLORS[v["color"]], ((1, -1) if v["both"] else (1,)), []
    if v["kind"] == SOLID:
        flat = Twist.area([vec(x, z, 0) for x, z in foil(v)])
        want = flat * v["half"] * (v["root"] ** 2 + v["root"] * v["tip"] + v["tip"] ** 2) / 3
        for s in sides:
            n = 1 if v["twist"] == 0 else 4
            body = Twist.twisted([ring(v, i / n, s) for i in range(n + 1)], want)
            if v["rod"] > 0:
                body = Kit.carve(body, [bar(v, f, d, s, 1.0) for f, d in spars(v)])
            rows.append(("Wing_Skin", t("右の翼", "Right wing") if s > 0 else t("左の翼", "Left wing"), body, color))
        return rows
    n, th = v["ribs"], v["rib_t"]
    wood = (0.86, 0.70, 0.48)
    for s in sides:
        plates = []
        for i in range(n):
            u = i * (1 - th / v["half"]) / (n - 1)
            one = rib(v, u, th, s)
            if v["kind"] == SHEET:                   # 切り出すために、寝かせて並べる
                one.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
                b = one.BoundBox
                one.translate(vec(-b.XMin + (v["root"] + 10) * (0 if s > 0 else 1), -b.YMin + i * (v["root"] * (v["fat"] + v["camber"]) / 100 + 8), -b.ZMin))
            plates.append(one)
        rows.append(("Wing_Rib", t("リブ（右）", "Ribs (right)") if s > 0 else t("リブ（左）", "Ribs (left)"), Part.makeCompound(plates), wood))
        if v["kind"] == FRAME:
            rows.append(("Wing_Spar", t("桁の棒", "Spars"), Part.makeCompound([bar(v, f, d, s) for f, d in spars(v)]), (0.25, 0.26, 0.28)))
    return rows


class WingDialog(Kit.KitDialog):
    PICTURE = (460, 320)

    def __init__(self, parent=None):
        super(WingDialog, self).__init__(t("飛行機の翼作成", "Airplane Wing"), parent)
        self.page(t("形", "Shape"))
        self.combo_kind = self.combo(t("作り方:", "Construction:"), [t("中まで詰まった翼", "Solid wing"), t("骨組み（リブと棒）", "Frame (ribs and spars)"), t("リブだけ（切り出し用に並べる）", "Ribs only (laid flat for cutting)")])
        self.combo_foil = self.combo(t("翼型:", "Airfoil:"), ["NACA " + f[0] for f in FOILS] + [t("自分で決める", "Custom")])
        self.spin_camber = self.spin(t("反り:", "Camber:"), 2, 0, 9, 1, " %", 0)
        self.spin_peak = self.spin(t("反りのいちばん高い所（前から）:", "Position of maximum camber:"), 4, 2, 6, 1, " /10", 0)
        self.spin_fat = self.spin(t("厚さ:", "Thickness:"), 12, 5, 25, 1, " %", 0)
        self.spin_span = self.spin(t("翼の幅（左右の端から端まで）:", "Wingspan:"), 600, 60, 3000, 20)
        self.spin_root = self.spin(t("付け根の弦の長さ:", "Root chord:"), 120, 20, 600, 5)
        self.spin_tip = self.spin(t("先の弦の長さ:", "Tip chord:"), 80, 8, 600, 5)
        self.spin_sweep = self.spin(t("後ろへ下げる角度（後退角）:", "Sweep angle:"), 3, -10, 50, 1, "°")
        self.spin_rise = self.spin(t("先を上げる角度（上反角）:", "Dihedral angle:"), 4, -10, 20, 1, "°")
        self.spin_twist = self.spin(t("先のねじり下げ:", "Washout at the tip:"), 2, 0, 8, 0.5, "°")
        self.page(t("骨組みと色", "Frame and color"))
        self.chk_both = self.check(t("左右とも作る", "Make both sides"), True)
        self.spin_rod = self.spin(t("棒（桁）の直径:", "Spar diameter:"), 6, 0, 30, 0.5)
        self.chk_second = self.check(t("後ろにも細い棒を通す", "Add a thinner rear spar"), True)
        self.spin_reach = self.spin(t("棒の長さ（翼に対して）:", "Spar length (of the wing):"), 85, 10, 100, 5, " %", 0)
        self.spin_ribs = self.whole(t("リブの数（片側）:", "Ribs per side:"), 7, 2, 30)
        self.spin_rib = self.spin(t("リブの厚さ:", "Rib thickness:"), 3, 0.8, 10, 0.5)
        self.combo_color = self.combo(t("色:", "Color:"), [t("白", "White"), t("赤", "Red"), t("青", "Blue"), t("黄色", "Yellow"), t("木の色", "Wood")])
        self.spin_weight = self.spin(t("飛行機全体の重さ（めやすの計算用）:", "Total airplane weight (for the estimate):"), 500, 5, 20000, 50, " g", 0)
        self.combo_foil.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        i = self.combo_foil.currentIndex()
        if i < len(FOILS):
            was, self._ready = self._ready, False
            for box, x in zip((self.spin_camber, self.spin_peak, self.spin_fat), FOILS[i][1:]):
                box.setValue(x)
            self._ready = was
        self.refresh()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "camber": self.spin_camber.value(), "peak": self.spin_peak.value(), "fat": self.spin_fat.value(), "half": self.spin_span.value() / 2, "root": self.spin_root.value(), "tip": self.spin_tip.value(), "sweep": self.spin_sweep.value(), "rise": self.spin_rise.value(), "twist": self.spin_twist.value(), "both": self.chk_both.isChecked(),
                "rod": self.spin_rod.value(), "second": self.chk_second.isChecked(), "reach": self.spin_reach.value(), "ribs": self.spin_ribs.value(), "rib_t": self.spin_rib.value(), "color": self.combo_color.currentIndex(), "weight": self.spin_weight.value()}

    def status(self):
        v = self.values()
        own = self.combo_foil.currentIndex() == len(FOILS)
        for box in (self.spin_camber, self.spin_peak, self.spin_fat):
            box.setEnabled(own)
        for box in (self.spin_ribs, self.spin_rib):
            box.setEnabled(v["kind"] != SOLID)
        if v["kind"] != SOLID and v["rod"] < 1:
            return [], [t("骨組みには、棒が要ります。直径を 1 mm 以上にしてください。", "The frame needs a spar of 1 mm or more.")], False
        if v["kind"] != SOLID and v["ribs"] * v["rib_t"] > 0.6 * v["half"]:
            return [], [t("リブが多すぎます。", "Too many ribs.")], False
        end = v["root"] + (v["tip"] - v["root"]) * v["reach"] / 100
        if v["rod"] > 0.72 * v["fat"] / 100 * min(v["root"], end) or v["second"] and v["rod"] * 0.6 > 0.42 * v["fat"] / 100 * min(v["root"], end):
            return [], [t("棒が、翼の厚さからはみ出します。細くするか、短くするか、翼を厚くしてください。", "The spar is thicker than the wing. Use a thinner or shorter spar, or a thicker airfoil.")], False
        s = area(v) / 1e6
        ratio = (2 * v["half"]) ** 2 / area(v)
        mac = 2 / 3 * (v["root"] + v["tip"] - v["root"] * v["tip"] / (v["root"] + v["tip"]))
        speed = math.sqrt(2 * v["weight"] / 1000 * 9.80665 / (1.225 * s * 1.1))
        lines = ["<b>" + t(f"翼の面積 {s * 100:.2f} dm²、縦横の比 {ratio:.1f}、平均の弦 {mac:.0f} mm", f"Wing area {s * 100:.2f} dm², aspect ratio {ratio:.1f}, mean chord {mac:.0f} mm") + "</b>",
                 t(f"重さ {v['weight']:g} g の飛行機なら、失速する速さは約 {speed:.1f} m/秒（時速 {speed * 3.6:.0f} km）です。", f"At {v['weight']:g} g, the stall speed is about {speed:.1f} m/s ({speed * 3.6:.0f} km/h).")]
        notes = [t("めやすの計算です。重心は、平均の弦の前から 25〜30 % の所に合わせるのが基本です。", "A rough estimate. Balance the plane at 25 to 30 % of the mean chord.")]
        if v["weight"] / (s * 100) > 60:
            notes.append(t("翼の面積に対して重いので、速く飛ばないと落ちます。", "Heavy for this wing area. It must fly fast."))
        if v["tip"] < 0.4 * v["root"]:
            notes.append(t("先が細すぎると、翼の先から失速して、急に傾くことがあります。", "Very narrow tips may stall first and make the plane roll."))
        notes.append(t("飛ばす場所と、100 g 以上の無人機の決まり（日本の航空法）を確かめてください。", "Check where you may fly and the local drone rules (in Japan, 100 g or more)."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        tone = tuple(int(255 * c) for c in COLORS[v["color"]]) if v["kind"] == SOLID else (244, 232, 208)
        H, far = v["half"], station(v, 1)[2] + v["tip"]
        deep = max(far, v["root"])
        left = -H if v["both"] else 0
        k = (H - left) / 1.0
        cross = 0.40 * k                             # 下に描く翼型の大きさ
        base = -deep - 0.10 * k - 0.12 * cross
        place, _k = Kit.fit([(left, 0.0), (H, base - 0.09 * cross)], width, height, 12)
        for s in ((1, -1) if v["both"] else (1,)):
            Kit.polygon(painter, place, [(0, 0), (s * H, -station(v, 1)[2]), (s * H, -far), (0, -v["root"])], tone)
            if v["kind"] != SOLID:
                for i in range(v["ribs"]):
                    y, c, x0, _z, _t = station(v, i / (v["ribs"] - 1))
                    Kit.polyline(painter, place, [(s * y, -x0), (s * y, -x0 - c)], (176, 132, 78), 2)
            if v["rod"] > 0:
                for f, _d in spars(v):
                    _y, c1, x1, _z, _t = station(v, v["reach"] / 100)
                    Kit.polyline(painter, place, [(0, -f * v["root"]), (s * _y, -x1 - f * c1)], (90, 94, 102), 2)
        x0 = (left + H) / 2 - cross / 2
        Kit.polygon(painter, place, [(x0 + x * cross, base + z * cross) for x, z in foil(v)], tone)


class Tool_MakeWing:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "wing.png"), "MenuText": "飛行機の翼作成",
                "ToolTip": "模型飛行機の翼を作ります。NACA の翼型、先細り・後退角・上反角・ねじり下げを決められます。詰まった翼のほか、リブと棒の骨組みもでき、面積と失速する速さのめやすが出ます"}

    def Activated(self):
        dlg = WingDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("飛行機の翼作成", "Airplane Wing"), "Wing", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeWing", Tool_MakeWing())

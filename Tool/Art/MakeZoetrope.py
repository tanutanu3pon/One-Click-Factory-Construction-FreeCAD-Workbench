# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Art/MakeZoetrope.py
"""回して動画に撮ると、模型が動いて見える円盤（立体ゾートロープ）を作る

カメラの1コマごとに、円盤がちょうど模型1つ分だけ進むと、模型は同じ場所で動いて見える。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.22, 0.24, 0.30), (0.98, 0.56, 0.30), (0.42, 0.72, 0.52))
BALL, FLOWER, HEART, WAVE = range(4)


def plan(v):
    p = dict(v)
    p["r"] = v["size"] / 2
    p["ring"] = p["r"] * 0.78                        # 模型の並ぶ円の半径
    p["room"] = 2 * math.pi * p["ring"] / v["count"]                                     # 模型1つ分の幅
    p["big"] = min(p["room"] * 0.44, p["r"] * 0.20)  # 模型の大きさ（半径）
    return p


def speed(fps, count):
    """動画の1秒のコマ数から、円盤の回す速さ（1分の回転数）"""
    return 60.0 * fps / count


def phase(p, i):
    return (i * p["loops"] / p["count"]) % 1.0


def ball(p, f):
    """はずむ玉。床に近いほど、つぶれる"""
    b, h = p["big"], p["tall"]
    up = 4 * f * (1 - f)                             # 0 = 床、1 = いちばん上
    flat = 1.0 - 0.38 * max(0.0, 1 - up / 0.22)
    body = Part.makeSphere(b).transformGeometry(Kit.stretch(1 / math.sqrt(flat), 1 / math.sqrt(flat), flat))
    z = b * flat - 0.8 + (h - 2 * b) * up
    body.translate(vec(0, 0, z))
    return Kit.join(body, [Part.makeCylinder(min(1.4, b * 0.3), z + 0.5, vec(0, 0, -0.5))]) if z > b * flat else body


def flower(p, f):
    """つぼみから開いて、また閉じる花"""
    b, h = p["big"], p["tall"] * 0.62
    open_ = 0.5 - 0.5 * math.cos(2 * math.pi * f)
    lean = 8.0 + 72.0 * open_                        # 花びらの、まっすぐ上からの傾き
    size = b * (0.70 + 0.28 * open_)
    w = size * 0.42
    leaf = [(0, -0.3 * w)] + [(size * i / 10, -w * math.sin(math.pi * min(1.0, 0.12 + 0.88 * i / 10)) ** 0.7) for i in range(1, 10)] + [(size, 0)] + [(size * i / 10, w * math.sin(math.pi * min(1.0, 0.12 + 0.88 * i / 10)) ** 0.7) for i in range(9, 0, -1)] + [(0, 0.3 * w)]
    parts = [Part.makeSphere(b * 0.26, vec(0, 0, h + b * 0.06))]
    for k in range(6):
        petal = Kit.plate(leaf, 1.3, -0.65)
        petal.rotate(vec(0, 0, 0), vec(0, 1, 0), -(90.0 - lean))
        petal.translate(vec(b * 0.10, 0, h))
        petal.rotate(vec(0, 0, 0), vec(0, 0, 1), 60 * k)
        parts.append(petal)
    return Kit.join(Part.makeCylinder(min(1.6, b * 0.3), h + 0.6, vec(0, 0, -0.5)), parts)


def heart(p, f):
    """どきどきする心臓のように、大きさの変わるハート"""
    beat = math.exp(-((f - 0.16) / 0.09) ** 2) + 0.65 * math.exp(-((f - 0.44) / 0.09) ** 2)
    size = p["big"] * (0.64 + 0.40 * beat)
    ring = []
    for i in range(48):
        a = 2 * math.pi * (i + 0.5) / 48
        ring.append((size / 17 * 16 * math.sin(a) ** 3, size / 17 * (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))))
    thick = max(2.0, p["big"] * 0.5)
    body = Kit.plate(ring[::-1], thick, -thick / 2)
    body.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
    z = p["tall"] * 0.55
    body.translate(vec(0, 0, z))
    return Kit.join(body, [Part.makeCylinder(min(1.6, thick / 2), z - size * 0.6, vec(0, 0, -0.5))])


def figures(p):
    """(模型の番号, 形)。円盤の上の面が z = 0、外を向く"""
    out = []
    for i in range(p["count"]):
        f, a = phase(p, i), 360.0 * i / p["count"]
        if p["kind"] == WAVE:                        # 3列の柱が、波のように上下する
            group = []
            for k, q in enumerate((0.50, 0.70, 0.90)):
                r = min(p["room"] * q / 0.78 * 0.40, p["r"] * 0.075)
                h = p["tall"] * (0.22 + 0.74 * (0.5 + 0.5 * math.sin(2 * math.pi * (f + k / 3))))
                group.append(Part.makeCylinder(r, h + 0.5, vec(p["r"] * q, 0, -0.5)))
            for one in group:
                one.rotate(vec(0, 0, 0), vec(0, 0, 1), a)
                out.append((i, one))
            continue
        one = {BALL: ball, FLOWER: flower, HEART: heart}[p["kind"]](p, f)
        one.rotate(vec(0, 0, 0), vec(0, 0, 1), 90)
        one.translate(vec(p["ring"], 0, 0))
        one.rotate(vec(0, 0, 0), vec(0, 0, 1), a)
        out.append((i, one))
    return out


def build(p, step=None):
    thick, r = 3.0, p["r"]
    disc = Part.makeCylinder(r, thick)
    tools = []
    if p["hub"] == 0:                                # レコードプレーヤー
        tools.append(Part.makeCylinder(3.7, thick + 2, vec(0, 0, -1)))
    elif p["hub"] == 1:                              # 608 の軸受を入れて、こまのように手で回す
        disc = Kit.join(disc, [Part.makeCylinder(15.0, 10.0)])
        tools += [Part.makeCylinder(11.05, 7.2, vec(0, 0, 2.9)), Part.makeCylinder(9.0, 12, vec(0, 0, -1))]
    else:                                            # 電動ドライバーの六角ビット（6.35 mm）
        disc = Kit.join(disc, [Part.makeCylinder(9.0, 16.0)])
        q = 6.55 / math.sqrt(3)
        tools.append(Kit.plate([(q * math.cos(math.radians(60 * i)), q * math.sin(math.radians(60 * i))) for i in range(6)], 20, -1))
    mark = Part.makeBox(5, 1.2, 1.0, vec(r - 6, -0.6, thick - 0.6))
    tools.append(mark)
    disc = Kit.carve(disc, tools)
    rows = figures(p)
    shapes = []
    for n, (_i, one) in enumerate(rows):
        shapes.append(one.translated(vec(0, 0, thick)))
        if step and n % 4 == 0:
            step(20 + 70 * n // len(rows))
    return [("Zoetrope_Disc", t("円盤", "Turntable disc"), disc, COLORS[0]), ("Zoetrope_Figures", t("模型", "Figures"), Part.makeCompound(shapes), COLORS[2] if p["kind"] == WAVE else COLORS[1])]


class ZoetropeDialog(Kit.KitDialog):
    PICTURE = (460, 300)

    def __init__(self, parent=None):
        super(ZoetropeDialog, self).__init__(t("回すと動く円盤作成", "3D Zoetrope"), parent)
        self.combo_kind = self.combo(t("動き:", "Animation:"), [t("はずむ玉", "Bouncing ball"), t("咲く花", "Blooming flower"), t("どきどきハート", "Beating heart"), t("波打つ柱", "Waving columns")])
        self.spin_size = self.spin(t("円盤の大きさ:", "Disc diameter:"), 180, 100, 320, 5)
        self.spin_count = self.whole(t("模型の数（コマ数）:", "Number of figures (frames):"), 18, 8, 48)
        self.spin_loops = self.whole(t("1周で動きをくり返す回数:", "Repeats per turn:"), 1, 1, 6)
        self.spin_tall = self.spin(t("模型の高さ:", "Figure height:"), 40, 12, 120, 2)
        self.combo_hub = self.combo(t("回し方:", "How to spin it:"), [t("レコードプレーヤー（穴 7.4 mm）", "Record player (7.4 mm hole)"), t("608 の軸受で、手で回す", "By hand on a 608 bearing"), t("電動ドライバー（六角 6.35 mm）", "Electric screwdriver (6.35 mm hex)")], 1)
        self.combo_fps = self.combo(t("動画のコマ数（1秒）:", "Video frame rate:"), ["24", "25", "30", "60"], 2)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "size": self.spin_size.value(), "count": self.spin_count.value(), "loops": self.spin_loops.value(), "tall": self.spin_tall.value(), "hub": self.combo_hub.currentIndex(),
                "fps": (24, 25, 30, 60)[self.combo_fps.currentIndex()]}

    def status(self):
        v = self.values()
        p = plan(v)
        rpm = speed(v["fps"], v["count"])
        lines = ["<b>" + t(f"{v['fps']} コマ/秒の動画なら、1分に {rpm:.1f} 回転", f"For {v['fps']} fps video, spin it at {rpm:.1f} rpm") + "</b>",
                 t("この速さで回して動画に撮ると、模型が動いて見えます。目で直接見ても、ぼやけて見えるだけです。", "Filmed at this speed, the figures come alive. To the naked eye they are only a blur."),
                 t("動画のこつ: シャッターを 1/1000 秒より速くし、明るい光を当てます。ゆっくり速くしていくと、ぴたっと動き出す瞬間が撮れます。", "Video idea: use a shutter faster than 1/1000 s and bright light. Speed it up slowly to catch the moment the figures start to move.")]
        notes, good = [], True
        if v["hub"] == 0:
            near = min((33.33, 45.0, 78.0), key=lambda q: abs(q - rpm))
            best = 60.0 * v["fps"] / near
            notes.append(t(f"レコードプレーヤーの {near:.0f} 回転には、模型 {best:.0f} 個がちょうど合います。", f"For a record player at {near:.0f} rpm, {best:.0f} figures match exactly."))
        if p["big"] < 2.2:
            notes.append(t("模型が小さすぎます。数を減らすか、円盤を大きくしてください。", "The figures are too small. Use fewer of them or a larger disc."))
            good = p["big"] > 1.2
        if v["kind"] in (BALL, HEART) and v["tall"] < 3.2 * p["big"]:
            notes.append(t("模型の高さが足りず、動きが小さくなります。", "The figures are low, so the movement is small."))
            good = good and v["tall"] > 2.4 * p["big"]
        if v["size"] > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        notes.append(t("ちかちかする光や映像は、体調が悪くなる人がいます。動画には、初めに注意書きを入れてください。速く回しすぎると、模型が折れて飛ぶことがあります。", "Flickering light and images can make some people ill. Put a warning at the start of the video. If it spins too fast, figures may break off and fly away."))
        return lines, notes, good

    def paint(self, painter, width, height):
        """上が円盤、下が動きのコマ"""
        p = plan(self.values())
        n, h = p["count"], p["tall"]
        gap = 2.6 * p["big"]
        m = min(n, 10)
        place, _k = Kit.fit([(0, 0), (gap * m, max(h * 1.1, gap * m * 0.5))], width, height)
        Kit.polygon(painter, place, Kit.box(0, -2, gap * m, 0), (70, 76, 92))
        orange, green = (250, 166, 110), (130, 190, 146)
        for i in range(m):
            f, x, b = phase(p, int(i * n / m)), gap * (i + 0.5), p["big"]
            if p["kind"] == BALL:
                up = 4 * f * (1 - f)
                flat = 1.0 - 0.38 * max(0.0, 1 - up / 0.22)
                z = b * flat + (h - 2 * b) * up
                Kit.polygon(painter, place, [(x + b / math.sqrt(flat) * math.cos(a / 16 * math.pi), z + b * flat * math.sin(a / 16 * math.pi)) for a in range(32)], orange)
            elif p["kind"] == FLOWER:
                open_ = 0.5 - 0.5 * math.cos(2 * math.pi * f)
                z, size = h * 0.62, b * (0.70 + 0.28 * open_)
                Kit.polygon(painter, place, Kit.box(x - 0.6, 0, x + 0.6, z), green)
                for a in (-1.0, -0.5, 0.0, 0.5, 1.0):
                    q = math.radians(8.0 + 72.0 * open_) * a
                    Kit.polygon(painter, place, Kit.ribbon([(x, z), (x + size * 0.5 * math.sin(q), z + size * 0.5 * math.cos(q)), (x + size * math.sin(q), z + size * math.cos(q))], size * 0.3), orange)
            elif p["kind"] == HEART:
                beat = math.exp(-((f - 0.16) / 0.09) ** 2) + 0.65 * math.exp(-((f - 0.44) / 0.09) ** 2)
                s, z = b * (0.64 + 0.40 * beat) / 17, h * 0.55
                Kit.polygon(painter, place, Kit.box(x - 0.6, 0, x + 0.6, z), green)
                Kit.polygon(painter, place, [(x + s * 16 * math.sin(a / 24 * math.pi) ** 3, z + s * (13 * math.cos(a / 24 * math.pi) - 5 * math.cos(a / 12 * math.pi) - 2 * math.cos(a / 8 * math.pi) - math.cos(a / 6 * math.pi))) for a in range(48)], (236, 90, 100))
            else:
                Kit.polygon(painter, place, Kit.box(x - gap * 0.3, 0, x + gap * 0.3, h * (0.22 + 0.74 * (0.5 + 0.5 * math.sin(2 * math.pi * f)))), green)


class Tool_MakeZoetrope:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "zoetrope.png"), "MenuText": "回すと動く円盤作成",
                "ToolTip": "回して動画に撮ると、模型が動いて見える円盤を作ります。はずむ玉・咲く花・ハート・波があり、回す速さも計算します"}

    def Activated(self):
        dlg = ZoetropeDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("回すと動く円盤作成", "3D Zoetrope"), "Zoetrope", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeZoetrope", Tool_MakeZoetrope())

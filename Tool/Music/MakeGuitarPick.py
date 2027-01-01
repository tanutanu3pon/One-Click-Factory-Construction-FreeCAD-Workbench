# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Music/MakeGuitarPick.py
"""ギター・ベース・ウクレレのピックを、形・厚み・すべり止め・名前を選んで作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

# 形: (日本語, 英語, 幅, 高さ, 先の丸み, 肩の丸み, 辺のふくらみ)。丸みとふくらみは、幅に対する割合
SHAPES = (
    ("標準（ティアドロップ）", "Standard (teardrop)", 25.5, 30.0, 0.11, 0.25, 1.75),
    ("小さめ（ジャズ・速弾き）", "Small (jazz)", 21.0, 24.0, 0.07, 0.25, 1.9),
    ("おにぎり（大きい三角）", "Large triangle", 30.0, 29.5, 0.13, 0.13, 1.9),
    ("細長いしずく", "Slim drop", 19.0, 29.0, 0.10, 0.36, 2.4),
    ("丸い三角（3つの角が同じ）", "Rounded triangle (three equal tips)", 26.0, 25.0, 0.19, 0.19, 1.5),
)
GRIPS = (("なし", "None"), ("つぶつぶ", "Dots"), ("横すじ", "Ridges"), ("親指のくぼみ", "Thumb recess"), ("丸い穴", "Round hole"))
RAISE = 0.35            # すべり止めと文字の出っ張り


def outline(shape, wide, high):
    """ピックの輪郭。3つの角の円を、ふくらんだ円弧でなめらかにつなぐ。先が下、原点は全体の中央
    戻り値: [(中心x, 中心y, 半径, 始まりの角度, 進む角度), ...] 左回り"""
    _, _, _, _, tip, shoulder, bulge = SHAPES[shape]
    rt, rs = tip * wide, shoulder * wide
    big = bulge * wide                              # 横の辺の円弧の半径
    top = max(bulge * 1.25 * wide, rs * 1.5)        # 上の辺の円弧の半径

    def _between(a, ra, b, rb, radius):
        """円 a と b の両方に内側から接する、半径 radius の円の中心（進む向きの左側）"""
        p, q, d = radius - ra, radius - rb, math.dist(a, b)
        along = (p * p - q * q + d * d) / (2 * d)
        side = math.sqrt(max(p * p - along * along, 0.0))
        ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
        return a[0] + ux * along - uy * side, a[1] + uy * along + ux * side

    def _make(half, tall):
        circles = [((0.0, 0.0), rt), ((half, tall), rs), ((-half, tall), rs)]      # 先, 右肩, 左肩（左回り）
        sides = [_between(circles[i][0], circles[i][1], circles[(i + 1) % 3][0], circles[(i + 1) % 3][1], r)
                 for i, r in enumerate((big, top, big))]
        arcs = []
        for i, (center, r) in enumerate(circles):
            before, after = sides[i - 1], sides[i]
            start = math.atan2(center[1] - before[1], center[0] - before[0])
            stop = math.atan2(center[1] - after[1], center[0] - after[0])
            arcs.append((center[0], center[1], r, start, (stop - start) % (2 * math.pi)))
            follow = circles[(i + 1) % 3][0]
            radius = (big, top, big)[i]
            end = math.atan2(follow[1] - after[1], follow[0] - after[0])
            arcs.append((after[0], after[1], radius, stop, (end - stop) % (2 * math.pi)))
        points = arc_points(arcs, 0.015)
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        return arcs, max(xs) - min(xs), max(ys) - min(ys), min(ys)

    half, tall = wide / 2 - rs, high - rt - rs      # 幅と高さがぴったりになるまで、肩の位置を合わせる
    for _ in range(40):
        arcs, w, h, low = _make(half, tall)
        half = max(half + (wide - w) / 2, 0.3)
        tall = max(tall + high - h, 0.5)
    return [(x, y - low - high / 2, r, s, a) for x, y, r, s, a in arcs]


def arc_points(arcs, step=0.06):
    out = []
    for x, y, r, start, sweep in arcs:
        n = max(int(math.ceil(sweep / step)), 2)
        out += [(x + r * math.cos(start + sweep * i / n), y + r * math.sin(start + sweep * i / n)) for i in range(n)]
    return out


def room(points, y):
    """高さ y での、輪郭の半分の幅"""
    best = 0.0
    for a, b in zip(points, points[1:] + points[:1]):
        if (a[1] - y) * (b[1] - y) < 0:
            best = max(best, abs(a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1])))
    return best


def text_place(points, v):
    """文字の (中心の y, 使える幅, 使える高さ)"""
    y = v["high"] * 0.17
    tall = v["high"] * 0.24
    return y, 2 * min(room(points, y - tall / 2), room(points, y + tall / 2)) - 3.0, tall


def grip_marks(points, v):
    """すべり止めの位置。つぶつぶは [(x, y)], 横すじは [(y, 半分の長さ)]"""
    y0, _, tall = text_place(points, v)
    low = -v["high"] * 0.16
    if v["tip"] < v["thick"] - 0.02:                # 先を薄くするときは、斜めの所に粒が浮かないよう、平らな所だけに付ける
        low = -v["high"] * 0.12 + 0.9
    keep = (y0 - tall / 2 - 1.2, y0 + tall / 2 + 1.2) if v["text"] else None
    out = []
    if v["grip"] == 1:
        gap, row = 2.4, 0
        y = low
        while y < v["high"] / 2 - 2.5:
            if not (keep and keep[0] < y < keep[1]):
                reach = min(room(points, y - 0.7), room(points, y + 0.7)) - 2.2
                shift = gap / 2 if row % 2 else 0.0
                n = int((reach + shift) // gap) + 1
                out += [(k * gap + shift, y) for k in range(-n - 1, n + 1) if abs(k * gap + shift) <= reach]
            y += gap * 0.87
            row += 1
    elif v["grip"] == 2:
        y = low
        while y < v["high"] / 2 - 2.5:
            if not (keep and keep[0] < y < keep[1]):
                reach = min(room(points, y - 0.5), room(points, y + 0.5)) - 2.2
                if reach > 1.5:
                    out.append((y, reach))
            y += 2.0
    return out


def build_pick(v, step=None):
    arcs = outline(v["shape"], v["wide"], v["high"])
    points = arc_points(arcs)
    thick = v["thick"]
    edges = [Part.ArcOfCircle(Part.Circle(vec(x, y), vec(0, 0, 1), r), s, s + a).toShape() for x, y, r, s, a in arcs]
    pick = Part.Face(Part.Wire(edges)).extrude(vec(0, 0, thick))
    if v["round"] > 0:                              # 弦の当たる縁を、上下とも丸める
        rims = [e for e in pick.Edges if abs(e.Vertexes[0].Point.z - e.Vertexes[-1].Point.z) < 1e-6]
        pick = Kit.soften(pick, rims, min(v["round"], thick * 0.42))
    if step:
        step(40, t("すべり止めを付けています...", "Adding the grip..."))
    tip = min(v["tip"], thick)
    if tip < thick - 0.02:                          # 先に向かって、上の面だけを斜めに薄くする
        low, y1 = -v["high"] / 2, -v["high"] * 0.12
        slope = (thick - tip) / (y1 - low)
        side = Part.makePolygon([vec(-v["wide"], low - 1, tip - slope), vec(-v["wide"], y1, thick),
                                 vec(-v["wide"], y1, thick + 1), vec(-v["wide"], low - 1, thick + 1),
                                 vec(-v["wide"], low - 1, tip - slope)])
        pick = pick.cut(Part.Face(side).extrude(vec(2 * v["wide"], 0, 0)))
    y0, wide, tall = text_place(points, v)
    marks = grip_marks(points, v)
    extra = []
    if v["grip"] == 1:                              # 半球より低い、なだらかな粒
        r = (0.8 ** 2 + RAISE ** 2) / (2 * RAISE)
        extra += [Part.makeSphere(r, vec(x, y, thick + RAISE - r)).common(
            Part.makeCylinder(1.2, RAISE + 0.2, vec(x, y, thick - 0.15))) for x, y in marks]
    elif v["grip"] == 2:
        for y, reach in marks:
            extra.append(Part.makeBox(2 * reach, 0.8, RAISE + 0.15, vec(-reach, y - 0.4, thick - 0.15)))
    elif v["grip"] == 3 and not v["text"]:
        deep, r = min(0.4, thick * 0.35), min(v["wide"] * 0.27, 7.0)
        ball = (r * r + deep * deep) / (2 * deep)   # 指の腹に合う、浅い球のくぼみ
        pick = pick.cut(Part.makeSphere(ball, vec(0, y0, thick - deep + ball)))
    elif v["grip"] == 4 and not v["text"]:
        pick = pick.cut(Part.makeCylinder(min(v["wide"] * 0.14, 3.5), thick + 2, vec(0, y0, -1)))
    if step:
        step(65, t("文字を付けています...", "Adding the text..."))
    if v["text"]:
        for solid in Kit.text_solids(v["text"], wide, tall, RAISE + 0.15):
            solid.translate(vec(0, y0, thick - 0.15))
            extra.append(solid)
    if extra:
        pick = pick.multiFuse(extra)
    return pick


class GuitarPickDialog(Kit.KitDialog):
    def __init__(self, parent=None):
        super(GuitarPickDialog, self).__init__(t("ギターピック作成", "Guitar Pick Maker"), parent)
        en = 1 if t("", "en") else 0
        self.combo_shape = self.combo(t("形:", "Shape:"), [s[en] for s in SHAPES])
        self.spin_wide = self.spin(t("幅:", "Width:"), SHAPES[0][2], 14.0, 45.0, 0.5)
        self.spin_high = self.spin(t("高さ:", "Height:"), SHAPES[0][3], 16.0, 50.0, 0.5)
        self.combo_shape.currentIndexChanged.connect(self._shape)
        self.spin_thick = self.spin(t("厚み:", "Thickness:"), 0.8, 0.4, 4.0, 0.1, " mm", 2)
        self.spin_tip = self.spin(t("先の厚み:", "Tip thickness:"), 0.8, 0.3, 4.0, 0.1, " mm", 2)
        self.spin_round = self.spin(t("縁の丸み:", "Edge rounding:"), 0.2, 0.0, 1.0, 0.05, " mm", 2)
        self.combo_grip = self.combo(t("すべり止め:", "Non-slip grip:"), [g[en] for g in GRIPS], 1)
        self.edit_text = self.line(t("入れる文字:", "Text:"), t("例: KENJI（空欄なら入れない）", "e.g. KENJI (optional)"), "", 14)
        self.spin_count = self.whole(t("一度に作る枚数:", "How many:"), 1, 1, 24, t(" 枚", ""))
        self.start()

    def _shape(self, *_args):
        _, _, wide, high, *_rest = SHAPES[self.combo_shape.currentIndex()]
        self.spin_wide.setValue(wide)
        self.spin_high.setValue(high)

    def values(self):
        return {"shape": self.combo_shape.currentIndex(), "wide": self.spin_wide.value(), "high": self.spin_high.value(),
                "thick": self.spin_thick.value(), "tip": self.spin_tip.value(), "round": self.spin_round.value(),
                "grip": self.combo_grip.currentIndex(), "text": self.edit_text.text().strip(), "count": self.spin_count.value()}

    def status(self):
        v = self.values()
        thick = v["thick"]
        feel = (t("とてもやわらかい（ウクレレ・じゃかじゃか弾き）", "Extra light: very flexible, strumming") if thick < 0.45 else
                t("やわらかい（コード弾き向き）", "Light: flexible, for strumming") if thick < 0.6 else
                t("ふつう（何にでも使える）", "Medium: all-round") if thick < 0.88 else
                t("かため（単音・ロック向き）", "Heavy: firm, for lead playing") if thick <= 1.5 else
                t("とてもかたい（ジャズ・速弾き・ベース向き）", "Extra heavy: very stiff, for jazz and bass"))
        lines = [f"<b>{thick:g} mm: {feel}</b>",
                 t("寝かせて印刷します。材料は、しなって割れにくいナイロンやPETGがおすすめです。PLAは割れやすいので、厚めに。",
                   "Print it flat. Nylon or PETG lasts longest; PLA is brittle, so make it thicker."),
                 t("印刷したあと、縁を細かい紙やすりでみがくと、弦のひっかかりがなくなります。",
                   "Polish the edge with fine sandpaper for a smooth attack.")]
        notes = []
        if v["tip"] > thick:
            notes.append(t("先の厚みは、全体の厚みまでになります。", "The tip cannot be thicker than the pick."))
        if v["text"] and v["grip"] in (3, 4):
            notes.append(t("文字を入れるときは、くぼみと穴は付きません。", "Recess and hole are not used together with text."))
        ratio = v["high"] / v["wide"]
        good = 0.8 <= ratio <= 2.0
        if not good:
            notes.append(t("幅と高さの釣り合いが悪く、ピックの形になりません。", "The width and height do not make a pick shape."))
        return lines, notes, good

    def paint(self, painter, width, height):
        from Core.QtCompat import QtCore, QtGui
        v = self.values()
        points = arc_points(outline(v["shape"], v["wide"], v["high"]))
        place, k = Kit.fit(points, width, height, 24)
        Kit.polygon(painter, place, points, (235, 120, 60))
        if v["tip"] < v["thick"] - 0.02:
            y = -v["high"] * 0.12
            half = room(points, y)
            painter.setPen(QtGui.QPen(QtGui.QColor(255, 235, 220)))
            painter.drawLine(place((-half, y)), place((half, y)))
        light = QtGui.QBrush(QtGui.QColor(255, 190, 150))
        y0, wide, tall = text_place(points, v)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(light)
        for mark in grip_marks(points, v):
            if v["grip"] == 1:
                painter.drawEllipse(place(mark), 0.8 * k, 0.8 * k)
            else:
                Kit.polygon(painter, place, [(-mark[1], mark[0] - 0.4), (mark[1], mark[0] - 0.4), (mark[1], mark[0] + 0.4),
                                             (-mark[1], mark[0] + 0.4)], (255, 190, 150), None)
        if v["grip"] in (3, 4) and not v["text"]:
            r = min(v["wide"] * 0.27, 7.0) if v["grip"] == 3 else min(v["wide"] * 0.14, 3.5)
            painter.setBrush(QtGui.QBrush(QtGui.QColor(*((205, 95, 40) if v["grip"] == 3 else (255, 255, 255)))))
            painter.drawEllipse(place((0, y0)), r * k, r * k)
        if v["text"]:
            painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255)))
            font = painter.font()
            font.setBold(True)
            font.setPixelSize(max(int(min(tall, wide / max(len(v["text"]), 1) * 1.5) * k * 0.9), 6))
            painter.setFont(font)
            painter.drawText(QtCore.QRectF(place((-v["wide"], y0 + tall)), place((v["wide"], y0 - tall))),
                             QtCore.Qt.AlignCenter, v["text"])


class Tool_MakeGuitarPick:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "music_pick.png"), "MenuText": "ギターピック作成",
                "ToolTip": "形・厚み・すべり止め・名前を選んで、自分だけのギターピックを作ります"}

    def Activated(self):
        dlg = GuitarPickDialog(FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        v = dlg.values()

        def _build(step):
            step(10)
            shape = build_pick(v, step)
            row = int(math.ceil(math.sqrt(v["count"])))
            out = []
            for n in range(v["count"]):
                copy = shape.copy()
                copy.translate(vec((n % row) * (v["wide"] + 4), -(n // row) * (v["high"] + 4)))
                out.append(("GuitarPick", t("ピック", "Pick"), copy, (0.92, 0.42, 0.2)))
            return out

        Kit.create(t("ギターピック作成", "Guitar Pick Maker"), "GuitarPick", _build)


FreeCADGui.addCommand("Ring_MakeGuitarPick", Tool_MakeGuitarPick())

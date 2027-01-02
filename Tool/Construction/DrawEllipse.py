# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/DrawEllipse.py
"""だ円（楕円）と、だ円の弧を描く。クリックと、数字の入力のどちらでも描ける"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PointStage as PointStage
from Core.DraftStage import unit
from Core.MakeKit import t, vec
from Core.QtCompat import QtWidgets
from Core.Undo import undo_step

CENTER, AXIS, BOX, SIZE = range(4)


def oval(mode, points, wide=0.0, high=0.0, turn=0.0):
    """クリックした点から、(中心, 横の半分, 縦の半分, 傾き)。点が足りなければ None"""
    if mode == SIZE:
        return (points[0], wide / 2, high / 2, math.radians(turn)) if points and min(wide, high) > 0 else None
    if len(points) < 2:
        return None
    p, q = points[0], points[1]
    if mode == BOX:
        found = (((p[0] + q[0]) / 2, (p[1] + q[1]) / 2), abs(p[0] - q[0]) / 2, abs(p[1] - q[1]) / 2, 0.0)
    else:
        mid = p if mode == CENTER else ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        a, way = math.dist(mid, q), math.atan2(q[1] - mid[1], q[0] - mid[0])
        if len(points) < 3:
            return None
        x, y = points[2][0] - mid[0], points[2][1] - mid[1]
        found = (mid, a, abs(y * math.cos(way) - x * math.sin(way)), way)       # 軸からの離れが、もう一方の半分
    return found if min(found[1:3]) > 1e-6 else None


def spot(found, angle):
    """中心から angle の向きにある、だ円の上の点"""
    (x, y), a, b, way = found
    s = math.atan2(math.sin(angle) * a, math.cos(angle) * b)
    u, w = a * math.cos(s), b * math.sin(s)
    return x + u * math.cos(way) - w * math.sin(way), y + u * math.sin(way) + w * math.cos(way)


def run(found, arc=None, n=96):
    """下絵の点の並び。arc = (始まり, 終わり) の角度（度）"""
    a, b = arc or (0.0, 360.0)
    size = (b - a) % 360 or 360.0
    return [spot(found, math.radians(a + size * i / n)) for i in range(n + 1)]


def edge_of(found, arc=None, height=0.0):
    (x, y), a, b, way = found
    mid, z = vec(x, y, height), vec(0, 0, 1)
    if abs(a - b) < 1e-7 * max(a, b):
        curve, first = Part.Circle(mid, z, a), None
        curve.XAxis = vec(math.cos(way), math.sin(way), 0)
    else:
        curve, first = Part.Ellipse(mid, max(a, b), min(a, b)), way + (math.pi / 2 if b > a else 0)
        curve.XAxis = vec(math.cos(first), math.sin(first), 0)
    if arc is None:
        return curve.toShape()
    ends = [curve.parameter(vec(*spot(found, math.radians(d)), height)) for d in arc]
    if ends[1] <= ends[0] + 1e-9:
        ends[1] += 2 * math.pi
    return curve.toShape(*ends)


def around(a, b):
    """だ円の周の長さ（ラマヌジャンの式）"""
    h = ((a - b) / (a + b)) ** 2
    return math.pi * (a + b) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))


class EllipseStage(PointStage.PointStage):
    def __init__(self):
        memory = Kit.memory()
        self.mode, self.color = min(max(memory.GetInt("EllipseMode", CENTER), 0), 3), min(max(memory.GetInt("EllipseColor", 1), 0), 3)
        super(EllipseStage, self).__init__(t("だ円を描く", "Ellipse"), [""], 3, self.make, self.sketch)
        self._steps()

    def _steps(self):
        wide = t("もう一方の幅をクリック（長さを打って Enter でもよい）", "Click the width of the other axis, or type its half length and press Enter")
        self.steps, self.need = {
            CENTER: ([t("中心をクリック", "Click the center"), t("軸の端をクリック（1500<30 なら、30度の向きに半分が1500）", "Click the end of an axis (1500<30: half length 1500 at 30 degrees)"), wide], 3),
            AXIS: ([t("軸の片方の端をクリック", "Click one end of an axis"), t("軸の反対側の端をクリック", "Click the other end of the axis"), wide], 3),
            BOX: ([t("囲む四角の角をクリック", "Click one corner of the bounding box"), t("反対側の角をクリック", "Click the opposite corner")], 2),
            SIZE: ([t("下の欄に幅と高さを入れて、中心をクリック", "Enter the width and height below, then click the center")], 1)}[self.mode]

    def extra(self, layout):
        form = QtWidgets.QFormLayout()

        def _spin(label, value, low, high, suffix):
            box = QtWidgets.QDoubleSpinBox()
            box.setDecimals(3)
            box.setRange(low, high)
            box.setValue(value)
            box.setSuffix(suffix)
            box.valueChanged.connect(lambda *_a: self.guard(self.redraw))
            form.addRow(label, box)
            return box
        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems([t("中心と軸の端", "Center and axis end"), t("軸の両端", "Both ends of an axis"), t("四角で囲む", "Bounding box"), t("寸法を入れる", "Enter the size")])
        self.combo_mode.setCurrentIndex(self.mode)
        self.combo_mode.currentIndexChanged.connect(self._pick)
        form.addRow(t("描き方:", "Method:"), self.combo_mode)
        self.spin_wide = _spin(t("横の幅:", "Width:"), 200.0, 0.001, 1e7, " mm")
        self.spin_high = _spin(t("縦の高さ:", "Height:"), 100.0, 0.001, 1e7, " mm")
        self.spin_turn = _spin(t("傾き:", "Rotation:"), 0.0, -360.0, 360.0, "°")
        self.chk_arc = QtWidgets.QCheckBox(t("一部だけ描く（だ円の弧）", "Draw only a part (elliptical arc)"))
        self.chk_arc.toggled.connect(lambda *_a: self._shut())
        form.addRow(self.chk_arc)
        self.spin_from = _spin(t("始まりの角度:", "Start angle:"), 0.0, -360.0, 360.0, "°")
        self.spin_to = _spin(t("終わりの角度:", "End angle:"), 180.0, -360.0, 360.0, "°")
        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems(PointStage.color_names())
        self.combo_color.setCurrentIndex(self.color)
        self.combo_color.currentIndexChanged.connect(self._keep)
        form.addRow(t("線の色:", "Line color:"), self.combo_color)
        layout.addLayout(form)
        self._shut()
        return self.combo_mode

    def _shut(self):
        for box in (self.spin_wide, self.spin_high, self.spin_turn):
            box.setEnabled(self.mode == SIZE)
        for box in (self.spin_from, self.spin_to):
            box.setEnabled(self.chk_arc.isChecked())
        if self.panel is not None:
            self.guard(self.redraw)

    def _pick(self, number):
        self.mode, self.points = number, []
        self._steps()
        self._keep()
        self._shut()
        self.refresh_panel()

    def _keep(self, *_args):
        self.color = self.combo_color.currentIndex()
        Kit.memory().SetInt("EllipseMode", self.mode)
        Kit.memory().SetInt("EllipseColor", self.color)

    def typed(self, text):
        """3つ目は、数字1つなら、もう一方の軸の半分の長さ"""
        try:
            size = float(text.replace(",", "") if len(self.points) == 2 and self.need == 3 else "x") * unit()[1]
        except ValueError:
            super(EllipseStage, self).typed(text)
            return
        p, q = self.points
        mid = p if self.mode == CENTER else ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        far = math.dist(mid, q)
        if size > 0 and far > 0:
            self.add((mid[0] - (q[1] - mid[1]) / far * size, mid[1] + (q[0] - mid[0]) / far * size))

    def part(self):
        return (self.spin_from.value(), self.spin_to.value()) if self.chk_arc.isChecked() else None

    def found(self, points):
        return oval(self.mode, points, self.spin_wide.value(), self.spin_high.value(), self.spin_turn.value())

    def sketch(self, points):
        found = self.found(points)
        return [points] if found is None else [run(found, self.part())] + ([points[:2]] if self.need == 3 else [])

    def make(self, points):
        found = self.found(points)
        if found is None:
            self.say(t("大きさのあるだ円にしてください。", "The ellipse needs some size."), True)
            return True
        arc = self.part()
        with undo_step(self.doc, "Ellipse"):
            obj = self.doc.addObject("Part::Feature", "Ellipse")
            obj.Label = t("だ円の弧", "Elliptical arc") if arc else t("だ円", "Ellipse")
            obj.Shape = edge_of(found, arc)
            PointStage.drafting_group(self.doc).addObject(obj)
            view = getattr(obj, "ViewObject", None)
            if view is not None:
                view.LineColor = PointStage.COLORS[self.color][2]
            self.doc.recompute()
        self.field.update([obj.Name])
        name, size = unit()
        a, b = 2 * found[1] / size, 2 * found[2] / size
        text = t(f"{a:,.6g} × {b:,.6g} {name} のだ円を描きました。", f"Ellipse of {a:,.6g} x {b:,.6g} {name} drawn.")
        if not arc:
            text += t(f"周の長さ {around(a / 2, b / 2):,.6g} {name}、面積 {math.pi * a * b / 4:,.6g} {name}²", f" Perimeter {around(a / 2, b / 2):,.6g} {name}, area {math.pi * a * b / 4:,.6g} {name}²")
        self.say(text)
        return True


class Tool_DrawEllipse:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "draft_ellipse.png"), "MenuText": "だ円を描く",
                "ToolTip": "だ円（楕円）と、だ円の弧を描きます。中心と軸の端、軸の両端、四角で囲む、寸法を入れる、の4つの描き方があり、数字も打てます（AutoCADの楕円 ELLIPSE）"}

    def Activated(self):
        EllipseStage().start()


FreeCADGui.addCommand("Construction_DrawEllipse", Tool_DrawEllipse())

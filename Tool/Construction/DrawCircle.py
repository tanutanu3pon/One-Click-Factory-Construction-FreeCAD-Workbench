# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/DrawCircle.py
"""円と、円の弧を描く。クリックと、数字の入力のどちらでも描ける"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PointStage as PointStage
from Core.DraftStage import unit
from Core.MakeKit import t, vec
from Core.QtCompat import QtWidgets
from Core.Undo import undo_step
from Tool.Construction.DrawEllipse import edge_of, run

CENTER, SIZE, TWO, THREE = range(4)


def ring(mode, points, wide=0.0):
    """クリックした点から、(中心, 半径)。点が足りないとき・3点が一直線のときは None"""
    if mode == SIZE:
        return (points[0], wide / 2) if points and wide > 0 else None
    if len(points) < 2:
        return None
    p, q = points[:2]
    if mode == CENTER:
        mid, r = p, math.dist(p, q)
    elif mode == TWO:
        mid, r = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2), math.dist(p, q) / 2
    else:
        if len(points) < 3:
            return None
        ax, ay, bx, by = q[0] - p[0], q[1] - p[1], points[2][0] - p[0], points[2][1] - p[1]
        d = 2 * (ax * by - ay * bx)
        if abs(d) < 1e-9 * max(ax * ax + ay * ay, bx * bx + by * by, 1e-12):
            return None
        a, b = ax * ax + ay * ay, bx * bx + by * by
        x, y = (by * a - ay * b) / d, (ax * b - bx * a) / d
        mid, r = (p[0] + x, p[1] + y), math.hypot(x, y)
    return (mid, r) if r > 1e-6 else None


def cross(found):
    """中心線（十字）の2本。円から、半径の15% だけはみ出す"""
    (x, y), r = found
    far = 1.15 * r
    return [[(x - far, y), (x + far, y)], [(x, y - far), (x, y + far)]]


class CircleStage(PointStage.PointStage):
    def __init__(self):
        memory = Kit.memory()
        self.mode, self.color = min(max(memory.GetInt("CircleMode", CENTER), 0), 3), min(max(memory.GetInt("CircleColor", 1), 0), 3)
        super(CircleStage, self).__init__(t("円（〇）を描く", "Circle"), [""], 2, self.make, self.sketch)
        self._steps()

    def _steps(self):
        self.steps, self.need = {
            CENTER: ([t("中心をクリック", "Click the center"), t("円の通る点をクリック（半径を打って Enter でもよい）", "Click a point on the circle, or type the radius and press Enter")], 2),
            SIZE: ([t("下の欄に直径を入れて、中心をクリック", "Enter the diameter below, then click the center")], 1),
            TWO: ([t("直径の片方の端をクリック", "Click one end of the diameter"), t("直径の反対側の端をクリック", "Click the other end of the diameter")], 2),
            THREE: ([t("円の通る点をクリック（1つ目）", "Click the first point on the circle"), t("円の通る点をクリック（2つ目）", "Click the second point on the circle"), t("円の通る点をクリック（3つ目）", "Click the third point on the circle")], 3)}[self.mode]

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

        def _check(label):
            box = QtWidgets.QCheckBox(label)
            box.toggled.connect(lambda *_a: self._shut())
            form.addRow(box)
            return box
        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems([t("中心と半径", "Center and radius"), t("直径を入れる", "Enter the diameter"), t("直径の両端（2点）", "Two ends of the diameter"), t("3点を通る", "Through three points")])
        self.combo_mode.setCurrentIndex(self.mode)
        self.combo_mode.currentIndexChanged.connect(self._pick)
        form.addRow(t("描き方:", "Method:"), self.combo_mode)
        self.spin_wide = _spin(t("直径:", "Diameter:"), 100.0, 0.001, 1e7, " mm")
        self.chk_cross = _check(t("中心線（十字）も描く", "Also draw center lines"))
        self.chk_arc = _check(t("一部だけ描く（円弧）", "Draw only a part (arc)"))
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
        self.spin_wide.setEnabled(self.mode == SIZE)
        if hasattr(self, "spin_to"):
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
        Kit.memory().SetInt("CircleMode", self.mode)
        Kit.memory().SetInt("CircleColor", self.color)

    def typed(self, text):
        """中心を決めたあとは、数字1つなら半径"""
        try:
            size = float(text.replace(",", "") if len(self.points) == 1 and self.mode == CENTER else "x") * unit()[1]
        except ValueError:
            super(CircleStage, self).typed(text)
            return
        if size > 0:
            x, y = self.points[0][:2]
            self.add((x + size, y))

    def part(self):
        return (self.spin_from.value(), self.spin_to.value()) if self.chk_arc.isChecked() else None

    def found(self, points):
        return ring(self.mode, points, self.spin_wide.value())

    def sketch(self, points):
        found = self.found(points)
        if found is None:
            return [points]
        (mid, r), lines = found, cross(found) if self.chk_cross.isChecked() else []
        return [run((mid, r, r, 0.0), self.part())] + ([points[:2]] if self.mode in (CENTER, TWO) else []) + lines

    def make(self, points):
        found = self.found(points)
        if found is None:
            self.say(t("円になりません。3点のときは、一直線に並ばない点にしてください。", "No circle fits. Three points must not lie on one line."), True)
            return True
        (mid, r), arc = found, self.part()
        with undo_step(self.doc, "Circle"):
            made = [(t("円弧", "Arc") if arc else t("円", "Circle"), edge_of((mid, r, r, 0.0), arc))]
            if self.chk_cross.isChecked():
                made.append((t("中心線", "Center lines"), Part.makeCompound([Part.makeLine(vec(*a), vec(*b)) for a, b in cross(found)])))
            names = []
            for label, shape in made:
                obj = self.doc.addObject("Part::Feature", "Circle" if shape is made[0][1] else "CircleCross")
                obj.Label, obj.Shape = label, shape
                PointStage.drafting_group(self.doc).addObject(obj)
                view = getattr(obj, "ViewObject", None)
                if view is not None:
                    view.LineColor = PointStage.COLORS[self.color][2]
                    if shape is not made[0][1]:
                        view.LineWidth, view.DrawStyle = 1.0, "Dashdot"
                names.append(obj.Name)
            self.doc.recompute()
        self.field.update(names)
        name, size = unit()
        d = 2 * r / size
        text = t(f"直径 {d:,.6g} {name}（半径 {d / 2:,.6g}）の円を描きました。", f"Circle of diameter {d:,.6g} {name} (radius {d / 2:,.6g}) drawn.")
        if arc:
            turn = (arc[1] - arc[0]) % 360 or 360.0
            text += t(f"弧の長さ {math.pi * d * turn / 360:,.6g} {name}", f" Arc length {math.pi * d * turn / 360:,.6g} {name}")
        else:
            text += t(f"円周 {math.pi * d:,.6g} {name}、面積 {math.pi * d * d / 4:,.6g} {name}²", f" Circumference {math.pi * d:,.6g} {name}, area {math.pi * d * d / 4:,.6g} {name}²")
        self.say(text)
        return True


class Tool_DrawCircle:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "draft_circle.png"), "MenuText": "円（〇）を描く",
                "ToolTip": "円と円弧を描きます。中心と半径、直径を入れる、直径の両端、3点を通る、の4つの描き方があり、数字も打てます。中心線も付けられます（AutoCADの円 CIRCLE）"}

    def Activated(self):
        CircleStage().start()


FreeCADGui.addCommand("Construction_DrawCircle", Tool_DrawCircle())

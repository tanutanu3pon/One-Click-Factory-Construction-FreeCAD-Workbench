# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/PointStage.py
"""画面で決まった数の点をクリックしてもらう。吸着・座標の入力は「線を引く」と同じ"""
import math

import FreeCAD

from Core.DraftStage import GREEN, SNAP, SNAP_NAMES, YELLOW, LineStage, marker, snapping, unit
from Core.Language import tr as _t
import Core.LineWork as LineWork
from Core.MakeKit import vec
from Core.QtCompat import QtCore, QtGui, QtWidgets

COLORS = (("赤", "Red", (0.85, 0.10, 0.10)), ("黒", "Black", (0.05, 0.05, 0.05)), ("青", "Blue", (0.10, 0.30, 0.85)), ("緑", "Green", (0.05, 0.50, 0.20)))


def color_names():
    return [_t(ja, en) for ja, en, _c in COLORS]


def drafting_group(doc):
    """「線を引く」で描いた線と同じ入れ物"""
    group = next((o for o in doc.Objects if o.Name.startswith("ClickDrafting")), None)
    if group is None:
        group = doc.addObject("App::DocumentObjectGroup", "ClickDrafting")
        group.Label = _t("作図", "Drafting")
    return group


def typical_size(doc):
    """見えている物の大きさから、文字や記号の大きさの目安を決める（mm）"""
    low, high = None, None
    for obj in doc.Objects if doc else ():
        shape, view = getattr(obj, "Shape", None), getattr(obj, "ViewObject", None)
        if shape is None or shape.isNull() or not shape.Vertexes or getattr(obj, "Group", None) is not None or not getattr(view, "Visibility", True):
            continue
        b = shape.BoundBox
        if b.DiagonalLength < 1e9:
            low = (b.XMin, b.YMin) if low is None else (min(low[0], b.XMin), min(low[1], b.YMin))
            high = (b.XMax, b.YMax) if high is None else (max(high[0], b.XMax), max(high[1], b.YMax))
    far = math.dist(low, high) if low else 0.0
    if far < 1e-6:
        return 10.0
    raw = far / 40
    step = 10 ** math.floor(math.log10(raw))
    return next(step * k for k in (1, 2, 2.5, 5, 10) if raw <= step * k * 1.0001)


def edge_of(part, height=0.0):
    """CadMarks の部品を、線にする"""
    import Part
    import Core.CadMarks as CadMarks
    def _at(f):
        return vec(*CadMarks.spot(part, f), height)
    if part[0] == "line":
        return Part.makeLine(_at(0), _at(1))
    if abs(part[4]) > 2 * math.pi - 1e-9:
        return Part.Circle(vec(*part[1], height), vec(0, 0, 1), part[2]).toShape()
    return Part.Arc(_at(0), _at(0.5), _at(1)).toShape()


def wire_of(parts, height=0.0):
    import Part
    return Part.Wire([edge_of(p, height) for p in parts])


class PointStage(LineStage):
    """need 個の点がそろうと done(点の一覧) を呼ぶ。need が 0 なら、Enter か右クリックで終わるまで続ける（3点以上）"""
    solids = True

    def __init__(self, name, steps, need, done, ghost=None, straight=False):
        super(PointStage, self).__init__()
        self._name, self.steps, self.need, self.done, self.ghost, self.straight = name, steps, need, done, ghost, straight

    def title(self):
        return self._name

    def hint(self):
        return _t("例: 0,0　300,200　1500<30", "e.g. 0,0   300,200   1500<30")

    def guide(self):
        k = min(len(self.points), len(self.steps) - 1)
        return "<b>" + self.steps[k] + "</b><br>" + _t("座標を打って Enter でもかまいません（#300,200 は原点から）。<br>U … 1つ戻す　／　Esc … 終わる",
                                                       "You can also type coordinates and press Enter (#300,200 is absolute).<br>U ... undo / Esc ... finish")

    def extra(self, layout):
        return None

    def aim(self):
        if self.straight:
            return super(PointStage, self).aim()
        if self.point is None:
            return None
        last = self.points[-1] if self.points else None
        self.snap = self.field.snap(*self.point, SNAP * self.pixel, last) if snapping() else None
        if self.angle is not None and last is not None:
            return LineWork.along_angle(last, self.point, self.angle)
        return tuple(self.snap[1:]) if self.snap else self.point

    def _toward(self, goal):
        return super(PointStage, self)._toward(goal) if self.straight else goal

    def redraw(self):
        goal = self.aim()
        if goal is None:
            return
        typed = self.panel.entry.text().strip()
        found = LineWork.read_input(typed, self.points[-1] if self.points else None, self._toward(goal), unit()[1]) if typed else None
        runs = {}
        if found and found[0] == "point":
            goal = found[1]
        elif self.snap:
            runs[GREEN] = marker(*self.snap, 6 * self.pixel)
        points = self.points + [goal]
        runs[YELLOW] = self.ghost(points) if self.ghost else [points]
        text = _t(*SNAP_NAMES[self.snap[0]]) + "　" if self.snap and GREEN in runs else ""
        self.show(runs, text + f"{goal[0] / unit()[1]:,.6g}, {goal[1] / unit()[1]:,.6g}")

    def add(self, goal):
        goal = tuple(float(c) for c in goal)
        if self.points and math.dist(self.points[-1], goal) < 1e-6:
            return
        if not self.need and len(self.points) > 2 and math.dist(self.points[0], goal) <= SNAP * self.pixel:
            self.complete()                          # 始まりの点に戻ったら、閉じる
            return
        self.points.append(goal)
        self.angle = None
        if self.need and len(self.points) >= self.need:
            self.complete()
            return
        self.panel.refresh()
        self.redraw()

    def complete(self):
        points, self.points, self.angle = self.points, [], None
        keep = self.done(points)                     # True を返すと、続けてもう1つ置ける
        if not keep:
            self.close()
            return
        self.panel.refresh()
        self.redraw()

    def typed(self, text):
        if text.upper() == "C" and not self.need:
            self.finish()
        else:
            super(PointStage, self).typed(text)

    def undo(self):
        if self.points:
            self.points.pop()
        else:
            self.doc.undo()
            self.field.rebuild()
        self.panel.refresh()
        self.redraw()

    def finish(self):
        if not self.need and len(self.points) > 2:
            self.complete()
        elif self.points:
            self.points = []
            self.panel.refresh()
            self.redraw()
        else:
            self.close()

    escape = finish

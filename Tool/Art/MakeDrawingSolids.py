# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Art/MakeDrawingSolids.py
"""デッサンの練習に使う、石膏のような立体（果物・器・柱・布・多面体など）を作る。形は Core/PlasterShapes.py"""
import math

import FreeCAD
import FreeCADGui

import Core.MakeKit as Kit
from Core.MakeKit import t
from Core.PlasterShapes import GROUPS, SOLIDS
from Core.QtCompat import QtCore, QtGui, QtWidgets

PLASTER = (0.95, 0.94, 0.91)
FIRST = ("Apple", "Vase", "Hanging cloth", "Fluted column", "Drilled cube", "Faceted egg")
PICTURES, SHOT, ACROSS = "plaster_preview.png", 176, 8     # 下絵を1枚にまとめた絵。1つの画素数と、横に並ぶ数
THIN = {"Vase": 0.0199, "Jar with handles": 0.027, "Goblet": 0.0258, "Bowl": 0.035, "Mug": 0.045}      # 器の壁の、いちばん薄い所（大きさ 1 あたり）
# 大きさ 1 あたりの (幅, 奥行)。SOLIDS と同じ順。形を直したら、下絵と一緒に作り直す
SPREAD = (
    (0.942, 0.941), (0.641, 0.639), (1.0, 0.66), (1.056, 0.484), (0.98, 0.944), (0.764, 0.765), (0.661, 0.661),
    (0.856, 0.802), (0.315, 0.315), (0.514, 0.514), (1.004, 0.72), (0.999, 1.0), (0.46, 0.46), (0.92, 0.42),
    (0.6, 0.9), (0.51, 0.51), (0.84, 0.296), (1.0, 0.7), (0.627, 0.585), (1.0, 1.0), (1.0, 1.0), (0.8, 0.633),
    (1.0, 1.0), (0.913, 0.854), (0.86, 0.72), (0.86, 0.651), (1.043, 1.027), (0.8, 0.8), (0.846, 0.846),
    (0.958, 0.958), (1.041, 0.902), (0.999, 1.051), (0.91, 1.051), (1.0, 1.0), (1.01, 1.01), (0.87, 0.87),
    (0.64, 0.64), (0.719, 0.72), (0.699, 0.699), (0.713, 0.62), (0.717, 0.624),
)


def layout(picks, size):
    """左から並べ、いっぱいになったら次の段へ。戻り値: ([(番号, x, y), ...], 全体の幅, 全体の奥行)"""
    sizes = [(i, SPREAD[i][0] * size + 8.0, SPREAD[i][1] * size + 8.0) for i in picks]
    if not sizes:
        return [], 0.0, 0.0
    limit = max(math.sqrt(sum(w * d for _, w, d in sizes)) * 1.15, max(w for _, w, _ in sizes))
    out, x, y, deep, wide = [], 0.0, 0.0, 0.0, 0.0
    for i, w, d in sizes:
        if x and x + w > limit:
            x, y, deep = 0.0, y - deep, 0.0
        out.append((i, x + w / 2, y - d / 2))
        x, deep = x + w, max(deep, d)
        wide = max(wide, x)
    return out, wide, deep - y


def build(v, step=None):
    say = step or (lambda *_: None)
    out, lost = [], []
    places, _, _ = layout(v["picks"], v["size"])
    for n, (i, x, y) in enumerate(places):
        _, ja, en, make, _ = SOLIDS[i]
        say(5 + 90 * n / len(places), t(f"{ja}を作っています...", f"Creating: {en}..."))
        try:
            shape = Kit.check_shape(make(v["size"]), t(ja, en))
        except Exception as e:                      # 1つ作れなくても、ほかの形は作る
            FreeCAD.Console.PrintError(f"{ja}: {e}\n")
            lost.append(t(ja, en))
            continue
        points = shape.tessellate(v["size"] / 100)[0]
        xs, ys = [p.x for p in points], [p.y for p in points]
        shape.translate(FreeCAD.Vector(x - (min(xs) + max(xs)) / 2, y - (min(ys) + max(ys)) / 2, 0))
        out.append((f"Plaster_{i + 1}", t(ja, en), shape, PLASTER))
    if lost:
        text = t("次の形は作れませんでした: ", "These could not be created: ") + t("、", ", ").join(lost)
        if not out:
            raise ValueError(text)
        QtWidgets.QMessageBox.warning(None, t("お知らせ", "Notice"), text)
    return out


class SolidsDialog(Kit.KitDialog):
    PICTURE = (520, 440)

    def __init__(self, parent=None):
        super(SolidsDialog, self).__init__(t("デッサン用の立体作成", "Drawing Practice Solids Maker"), parent)
        self.spin_size = self.spin(t("大きさ（いちばん長い所の目安）:", "Size (approx. longest side):"), 80.0, 30.0, 240.0, 5.0)
        self.sheet = QtGui.QPixmap(Kit.icon(__file__, PICTURES))
        self.marks = []
        for g, name in enumerate(GROUPS):
            row = QtWidgets.QHBoxLayout()
            title = QtWidgets.QLabel(f"<b>{t(*name)}</b>")
            row.addWidget(title)
            row.addStretch(1)
            button = QtWidgets.QPushButton(t("全部", "All"))
            button.clicked.connect(lambda *_, g=g: self.flip(g))
            row.addWidget(button)
            self.form.addRow(row)
            grid = QtWidgets.QGridLayout()
            own = [i for i, s in enumerate(SOLIDS) if s[0] == g]
            for n, i in enumerate(own):                 # 1段に4つずつ
                mark = QtWidgets.QCheckBox(t(SOLIDS[i][1], SOLIDS[i][2]))
                mark.setChecked(SOLIDS[i][2] in FIRST)
                mark.toggled.connect(self.refresh)
                grid.addWidget(mark, n // 4, n % 4)
                self.marks.append(mark)
            self.form.addRow(grid)
        self.start()

    def flip(self, group):
        own = [m for m, s in zip(self.marks, SOLIDS) if s[0] == group]
        on = not all(m.isChecked() for m in own)
        ready, self._ready = self._ready, False
        for m in own:
            m.setChecked(on)
        self._ready = ready
        self.refresh()

    def values(self):
        return {"size": self.spin_size.value(), "picks": [i for i, m in enumerate(self.marks) if m.isChecked()]}

    def status(self):
        v = self.values()
        if not v["picks"]:
            return [], [t("作る立体を、1つ以上選んでください。", "Select at least one solid.")], False
        places, wide, deep = layout(v["picks"], v["size"])
        lines = [t(f"<b>{len(places)} 個・並べた広さ {wide:.0f} × {deep:.0f} mm</b>", f"<b>{len(places)} solids, {wide:.0f} x {deep:.0f} mm in total</b>"),
                 t("つやのない白で印刷し、片側から光を当てると、石膏のように影が見やすくなります。",
                   "Print in matte white and light from one side to see shadows like plaster.")]
        notes = []
        need = [t(SOLIDS[i][1], SOLIDS[i][2]) for i in v["picks"] if SOLIDS[i][4]]
        if need:
            names = t("、", ", ").join(need[:4]) + (t(" など", " etc.") if len(need) > 4 else "")
            notes.append(t(f"サポートを付けて印刷: {names}", f"Print with supports: {names}"))
        if any(SOLIDS[i][0] == 1 for i in v["picks"]):
            notes.append(t("器は見て描くための物です。食器には使わないでください。", "The vessels are for drawing only, not for food or drink."))
        thin = [t(SOLIDS[i][1], SOLIDS[i][2]) for i in v["picks"] if THIN.get(SOLIDS[i][2], 1.0) * v["size"] < 1.2]
        if thin:
            names = t("、", ", ").join(thin)
            notes.append(t(f"器の壁が 1.2 mm より薄くなり、うまく印刷できないことがあります。大きくしてください: {names}",
                            f"The walls will be under 1.2 mm and may not print well. Make them larger: {names}"))
        if max(wide, deep) > 250:
            notes.append(t("一度に全部は乗らないことがあります。分けて印刷してください。", "They may not fit at once. Print them separately."))
        return lines, notes, bool(places)

    def paint(self, painter, width, height):
        picks = self.values()["picks"]
        if not picks:
            return
        across = 1
        while math.ceil(len(picks) / across) * (width / across) > height:        # いちばん大きく見える並べ方
            across += 1
        cell = min(width / across, height / math.ceil(len(picks) / across), SHOT * 1.1)
        left = (width - cell * min(across, len(picks))) / 2
        top = (height - cell * math.ceil(len(picks) / across)) / 2
        painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
        for n, i in enumerate(picks):
            spot = QtCore.QRectF(left + (n % across) * cell + 3, top + (n // across) * cell + 3, cell - 6, cell - 6)
            painter.drawPixmap(spot, self.sheet, QtCore.QRectF(i % ACROSS * SHOT, i // ACROSS * SHOT, SHOT, SHOT))


class Tool_MakeDrawingSolids:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "art_solids.png"), "MenuText": "デッサン用の立体作成",
                "ToolTip": "デッサンの練習に使う、石膏のような立体を作ります。果物・器・柱・布・多面体など41種類から選べます"}

    def Activated(self):
        dlg = SolidsDialog(FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        v = dlg.values()
        Kit.create(t("デッサン用の立体作成", "Drawing Practice Solids Maker"), "DrawingSolids", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeDrawingSolids", Tool_MakeDrawingSolids())

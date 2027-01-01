# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/DrawCloud.py
"""雲マーク（図面の変更した所を囲む、もくもくした線）を描く"""
import FreeCAD
import FreeCADGui

import Core.CadMarks as CadMarks
import Core.MakeKit as Kit
import Core.PointStage as PointStage
from Core.DraftStage import outline
from Core.MakeKit import t
from Core.QtCompat import QtWidgets
from Core.Undo import undo_step
from Tool.Construction.JoinLine import Joiner, Source

RECT, FREE, OVAL = range(3)
GAP = 0.01


def add_cloud(doc, parts, color, height=0.0):
    obj = doc.addObject("Part::Feature", "RevisionCloud")
    obj.Label = t("雲マーク", "Revision cloud")
    obj.Shape = PointStage.wire_of(parts, height)
    PointStage.drafting_group(doc).addObject(obj)
    view = getattr(obj, "ViewObject", None)
    if view is not None:
        view.LineColor, view.LineWidth = color, 2.0
    return obj


class CloudStage(PointStage.PointStage):
    """画面をクリックして囲む。囲み方と弧の大きさは、左の欄で選ぶ"""
    def __init__(self):
        memory = Kit.memory()
        self.kind, self.size, self.color = min(max(memory.GetInt("CloudKind", RECT), 0), 2), memory.GetFloat("CloudSize", 0.0), min(max(memory.GetInt("CloudColor", 0), 0), 3)
        super(CloudStage, self).__init__(t("雲マークを描く", "Revision Cloud"), [""], 2, self.make, self.sketch)
        self._steps()

    def _steps(self):
        if self.kind == FREE:
            self.need = 0
            self.steps = [t("囲む形の角を、順にクリック", "Click the corners in order"), t("次の角をクリック。Enter か右クリック、始まりの点のクリックで閉じます", "Click the next corner. Press Enter, right-click, or click the first point to close")]
        else:
            self.need = 2
            self.steps = [t("囲む所の角をクリック", "Click one corner of the area"), t("反対側の角をクリック", "Click the opposite corner")]

    def extra(self, layout):
        form = QtWidgets.QFormLayout()
        self.combo_kind = QtWidgets.QComboBox()
        self.combo_kind.addItems([t("四角に囲む", "Rectangle"), t("多角形に囲む", "Polygon"), t("だ円に囲む", "Ellipse")])
        self.combo_kind.setCurrentIndex(self.kind)
        self.combo_kind.currentIndexChanged.connect(self._pick)
        form.addRow(t("囲み方:", "Shape:"), self.combo_kind)
        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setDecimals(2)
        self.spin_size.setRange(0.0, 1000000.0)
        self.spin_size.setSuffix(" mm")
        self.spin_size.setSpecialValueText(t("自動", "Automatic"))
        self.spin_size.setValue(self.size)
        self.spin_size.valueChanged.connect(self._keep)
        form.addRow(t("弧1つの幅（0 なら自動）:", "Arc width (0: automatic):"), self.spin_size)
        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems(PointStage.color_names())
        self.combo_color.setCurrentIndex(self.color)
        self.combo_color.currentIndexChanged.connect(self._keep)
        form.addRow(t("線の色:", "Line color:"), self.combo_color)
        layout.addLayout(form)
        return self.combo_kind

    def _pick(self, number):
        self.kind, self.points = number, []
        self._steps()
        self._keep()
        self.refresh_panel()

    def _keep(self, *_args):
        self.size, self.color = self.spin_size.value(), self.combo_color.currentIndex()
        memory = Kit.memory()
        memory.SetInt("CloudKind", self.kind)
        memory.SetFloat("CloudSize", self.size)
        memory.SetInt("CloudColor", self.color)

    def parts(self, points):
        if self.kind != FREE:
            (x0, y0), (x1, y1) = points[0], points[-1]
            x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
            if min(x1 - x0, y1 - y0) < 1e-6:
                return []
            points = CadMarks.box(x0, y0, x1, y1) if self.kind == RECT else CadMarks.oval(x0, y0, x1, y1)
        if len(points) < 3:
            return []
        size = self.size or CadMarks.auto_size(points, True)
        size = max(size, CadMarks.auto_size(points, True) * 30 / 2000)          # 弧が多すぎると、止まって見える
        return CadMarks.cloud(points, True, size)

    def sketch(self, points):
        parts = self.parts(points) if len(points) > 1 else []
        return [CadMarks.run(parts, 0.3)] if parts else [points]

    def make(self, points):
        parts = self.parts(points)
        if not parts:
            self.say(t("大きさのある形に囲んでください。", "Enclose an area with some size."), True)
            return True
        with undo_step(self.doc, "Revision cloud"):
            obj = add_cloud(self.doc, parts, PointStage.COLORS[self.color][2])
            self.doc.recompute()
        self.field.update([obj.Name])
        self.say(t("雲マークを描きました。続けて、もう1つ描けます。", "Cloud drawn. You can draw another one."))
        return True


class CloudDialog(Kit.KitDialog):
    """選んだ線を、雲に変える"""
    def __init__(self, rows, parent=None):
        self.rows = rows                             # [(点の並び, 閉じているか), ...]
        super(CloudDialog, self).__init__(t("選んだ線を雲マークにする", "Turn Lines into a Revision Cloud"), parent)
        size = min(CadMarks.auto_size(p, c) * (1 if c else 2.5) for p, c in rows)
        self.spin_size = self.spin(t("弧1つの幅:", "Arc width:"), size, 0.01, 1000000, size / 5, decimals=2)
        self.chk_flip = self.check(t("ふくらむ向きを反対にする", "Bulge to the other side"))
        self.combo_color = self.combo(t("線の色:", "Line color:"), PointStage.color_names(), min(max(Kit.memory().GetInt("CloudColor", 0), 0), 3))
        self.chk_hide = self.check(t("元の線を隠す", "Hide the original lines"), True)
        self.start()

    def clouds(self):
        return [CadMarks.cloud(p, c, self.spin_size.value(), self.chk_flip.isChecked()) for p, c in self.rows]

    def status(self):
        size = self.spin_size.value()
        count = sum(CadMarks.auto_size(p, c) * 30 / size for p, c in self.rows)
        if count > 5000:
            return [], [t("弧が多すぎます。幅を大きくしてください。", "Too many arcs. Use a larger width.")], False
        return [t(f"弧の数: 約 {count:,.0f}", f"About {count:,.0f} arcs")], [], True

    def paint(self, painter, width, height):
        runs = [CadMarks.run(parts) for parts in self.clouds() if parts]
        place, _k = Kit.fit([p for r in runs for p in r], width, height)
        for (points, closed), r in zip(self.rows, runs):
            Kit.polyline(painter, place, points + (points[:1] if closed else []), (170, 175, 185))
            Kit.polyline(painter, place, r, (215, 30, 40), 2)


def rows_of(joiner):
    """つないだ線を、点の並びにする"""
    out = []
    for chain, closed in joiner.join(GAP):
        points = []
        for kind, v, back in chain:
            row = [tuple(p) for p in outline(kind, v)]
            points += (row[::-1] if back else row)[1 if points else 0:]
        out.append((points, closed or kind == "arc" and len(chain) == 1 and abs(chain[0][1][6]) > 6.283))
    return [(p, c) for p, c in out if len(p) > 1]


class Tool_DrawCloud:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "draft_cloud.png"), "MenuText": "雲マークを描く",
                "ToolTip": "図面の変更した所を、もくもくした雲の線で囲みます。画面をクリックして囲むか、先に線を選んでおくと、その線を雲に変えます（AutoCADの雲マーク REVCLOUD）"}

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        source = Source(doc) if doc and FreeCADGui.Selection.getSelection() else None
        if source is None or not source.edges:
            CloudStage().start()
            return
        joiner = Joiner(source.edges)
        if not joiner.flat:
            QtWidgets.QMessageBox.information(None, t("線の高さがそろっていません", "Lines at different heights"), t("雲にできるのは、同じ高さで水平に描いた線です。", "Only horizontal lines at the same height can become a cloud."))
            return
        rows = rows_of(joiner)
        if not rows:
            return
        dlg = CloudDialog(rows, FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        color = dlg.combo_color.currentIndex()
        Kit.memory().SetInt("CloudColor", color)
        try:
            with undo_step(doc, "Revision cloud"):
                for parts in dlg.clouds():
                    if parts:
                        add_cloud(doc, parts, PointStage.COLORS[color][2], joiner.height)
                if dlg.chk_hide.isChecked():
                    for name, numbers in source.uses.items():
                        obj = doc.getObject(name)
                        if len(numbers) == len(obj.Shape.Edges):
                            obj.ViewObject.Visibility = False
                doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"DrawCloud: {e}\n")
            QtWidgets.QMessageBox.critical(None, t("エラー", "Error"), t(f"作成できませんでした。\n{e}", f"Could not create it.\n{e}"))
            return
        FreeCADGui.Selection.clearSelection()


FreeCADGui.addCommand("Construction_DrawCloud", Tool_DrawCloud())

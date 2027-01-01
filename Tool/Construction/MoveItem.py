# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MoveItem.py
"""選んだ物を、画面をクリックするか数字を打って移動する。コピーもできる"""
import FreeCAD
import FreeCADGui

import Core.ItemEdit as ItemEdit
import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Core.PointStage import PointStage
from Core.QtCompat import QtWidgets
from Core.Undo import undo_step


class MoveStage(PointStage):
    def __init__(self, roots):
        self.roots, self.up, self.keep = roots, 0.0, False
        super(MoveStage, self).__init__(t("移動する", "Move"), [t("動かす基準の点をクリック", "Click the base point"), t("移動先をクリック。距離を打ってもかまいません（1500 … カーソルの向き、300,200 … 横と縦）",
                                                                                                "Click the new position, or type a distance (1500 ... toward the cursor, 300,200 ... X and Y)")], 2, self.make, self.sketch, straight=True)

    def extra(self, layout):
        self.chk_keep = QtWidgets.QCheckBox(t("元の物を残す（コピー）", "Keep the original (copy)"))
        self.chk_keep.toggled.connect(self._keep)
        layout.addWidget(self.chk_keep)
        form = QtWidgets.QFormLayout()
        self.spin_up = QtWidgets.QDoubleSpinBox()
        self.spin_up.setDecimals(3)
        self.spin_up.setRange(-1e7, 1e7)
        self.spin_up.setSuffix(" mm")
        self.spin_up.valueChanged.connect(self._keep)
        form.addRow(t("高さ方向にも動かす:", "Also move in height:"), self.spin_up)
        layout.addLayout(form)
        return self.chk_keep

    def _keep(self, *_args):
        self.keep, self.up = self.chk_keep.isChecked(), self.spin_up.value()

    def sketch(self, points):
        if len(points) < 2:
            return []
        (ax, ay), (bx, by) = points[:2]
        return [[(x + bx - ax, y + by - ay) for x, y in r] for root in self.roots for r in root.runs] + [[points[0], points[1]]]

    def make(self, points):
        (ax, ay), (bx, by) = points[:2]
        step, still = vec(bx - ax, by - ay, self.up), []
        with undo_step(self.doc, "Copy" if self.keep else "Move"):
            for root in self.roots:
                if self.keep:
                    ItemEdit.copy(self.doc, root, step)
                elif not ItemEdit.move(root, step):
                    still.append(root.obj.Label)
            self.doc.recompute()
        if self.keep:                                # コピーは、同じ基準の点から続けて置ける
            self.field.rebuild()
            self.points = [points[0]]
            self.say(t("コピーしました。続けて、次の場所にも置けます。終わるときは Esc を2回押してください。", "Copied. Click again to place another copy, or press Esc twice to finish."))
            return True
        if still:
            QtWidgets.QMessageBox.information(None, self.title(), t(
                "ほかの物に固定されているため、動かせなかった物があります:\n" + "\n".join(still[:10]), "These items are attached to something else and could not be moved:\n" + "\n".join(still[:10])))
        return False


def pick_roots(title):
    """選んだ物。なければ案内を出して None"""
    roots = [ItemEdit.Root(o) for o in ItemEdit.chosen()] if FreeCAD.ActiveDocument else []
    if not roots:
        QtWidgets.QMessageBox.information(None, title, t("物や線を選んでから、もう一度押してください。\nCtrlキーを押しながらクリックすると、続けて選べます。", "Select solids or lines, then run this tool again.\nHold Ctrl to select several."))
        return None
    return roots


class Tool_MoveItem:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "draft_move.png"), "MenuText": "移動する",
                "ToolTip": "選んだ立体や線を移動します。基準の点と移動先をクリックするか、距離を数字で打ちます。元の物を残してコピーもできます（AutoCADの移動 MOVE と複写 COPY）"}

    def Activated(self):
        roots = pick_roots(t("移動する", "Move"))
        if roots:
            FreeCADGui.Selection.clearSelection()
            MoveStage(roots).start()


FreeCADGui.addCommand("Construction_MoveItem", Tool_MoveItem())

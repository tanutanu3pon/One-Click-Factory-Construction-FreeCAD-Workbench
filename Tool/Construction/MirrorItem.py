# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MirrorItem.py
"""選んだ物を、クリックした線で折り返す（ミラー）"""
import math

import FreeCADGui

import Core.ItemEdit as ItemEdit
import Core.MakeKit as Kit
from Core.MakeKit import t
from Core.PointStage import PointStage
from Core.QtCompat import QtWidgets
from Core.Undo import undo_step
from Tool.Construction.MoveItem import pick_roots


class MirrorStage(PointStage):
    def __init__(self, roots):
        self.roots, self.keep = roots, Kit.memory().GetBool("MirrorKeep", True)
        super(MirrorStage, self).__init__(t("ミラー（折り返す）", "Mirror"), [t("折り返す線の、1つ目の点をクリック", "Click the first point of the mirror line"),
                                                                     t("折り返す線の、2つ目の点をクリック。直交モード（F8）なら、まっすぐ縦か横になります", "Click the second point. Ortho mode (F8) keeps it vertical or horizontal")], 2, self.make, self.sketch, straight=True)

    def extra(self, layout):
        self.chk_keep = QtWidgets.QCheckBox(t("元の物を残す", "Keep the original"))
        self.chk_keep.setChecked(self.keep)
        self.chk_keep.toggled.connect(self._keep)
        layout.addWidget(self.chk_keep)
        return self.chk_keep

    def _keep(self, on):
        self.keep = bool(on)
        Kit.memory().SetBool("MirrorKeep", self.keep)

    def sketch(self, points):
        if len(points) < 2 or math.dist(points[0], points[1]) < 1e-6:
            return []
        a, b = points[:2]
        far = max([math.dist(a, b)] + [math.dist(a, p) for root in self.roots for r in root.runs for p in r[:1]]) / math.dist(a, b)
        d = ((b[0] - a[0]) * far, (b[1] - a[1]) * far)
        line = [(a[0] - d[0], a[1] - d[1]), (a[0] + d[0], a[1] + d[1])]
        return [[ItemEdit.flip(p, a, b) for p in r] for root in self.roots for r in root.runs] + [line]

    def make(self, points):
        with undo_step(self.doc, "Mirror"):
            for root in self.roots:
                ItemEdit.mirror(self.doc, root, points[0], points[1], self.keep)
            self.doc.recompute()
        return False


class Tool_MirrorItem:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "draft_mirror.png"), "MenuText": "ミラー（折り返す）",
                "ToolTip": "選んだ立体や線を、クリックした線で左右反対に折り返します。元の物を残すか選べます。吹き出しの文字は、読める向きのままです（AutoCADの鏡像 MIRROR）"}

    def Activated(self):
        roots = pick_roots(t("ミラー（折り返す）", "Mirror"))
        if roots:
            FreeCADGui.Selection.clearSelection()
            MirrorStage(roots).start()


FreeCADGui.addCommand("Construction_MirrorItem", Tool_MirrorItem())

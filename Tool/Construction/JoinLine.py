# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/JoinLine.py
"""見た目はつながっている直線・円弧・曲線を、データの上でも1本の線に結合する（3Dプリンターの中心線など）"""
import math
import os

import FreeCAD
import FreeCADGui
import Part

import Core.LineWork as LineWork
from Core.Controller import TranslatedDialog
from Core.JwwFile import arc_points
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step
from Tool.Convert.ExportJWW import collect_shapes, edge_figures
from Tool.Convert.ExportVR import _place_of

SMALL, AUTO = 0.01, 1.0         # はじめのすき間と、聞かずに合わせる上限（mm）
FLAT = 1e-3
COLORS = ((30, 120, 220), (230, 120, 20), (30, 150, 80), (170, 60, 190), (200, 40, 50), (0, 150, 170))


def _t(ja, en):
    return en if get_language() == "English" else ja


# ---------------------------------------------------------------- 選んだ線を集める
class Source:
    """線の一覧。edges は画面全体の座標、uses は {物の名前: 使う線の番号の集まり}"""

    def __init__(self, doc):
        self.edges, self.uses, self.everything = [], {}, False
        chosen = FreeCADGui.Selection.getSelectionEx()
        whole = []
        for sel in chosen:
            obj = sel.Object
            picked = {int(n.split(".")[-1][4:]) - 1 for n in (sel.SubElementNames or ()) if n.split(".")[-1].startswith("Edge")}
            if picked and getattr(obj, "Group", None) is None:
                self._use(obj, picked)
            else:
                whole.append(obj)
        if not chosen:                              # 何も選んでいなければ、見えている線すべて
            self.everything = True
            whole = [o for o in doc.Objects if getattr(getattr(o, "ViewObject", None), "Visibility", False)
                     and getattr(o, "Group", None) is None]
        for obj in collect_shapes(whole):
            if getattr(obj, "Mesh", None) is None:
                self._use(obj, None)

    def _use(self, obj, numbers):
        shape = getattr(obj, "Shape", None)
        if shape is None or shape.isNull() or shape.Faces or obj.Name in self.uses:
            return
        shape = shape.copy()
        shape.Placement = _place_of(obj)
        edges = shape.Edges
        numbers = set(range(len(edges))) if numbers is None else {n for n in numbers if 0 <= n < len(edges)}
        if numbers:
            self.uses[obj.Name] = numbers
            self.edges += [edges[n] for n in sorted(numbers)]


class Joiner:
    """線をつなぐ計算。高さのそろった線は、すき間を埋めてつなぐ。立体的な線は、端の合う所だけをつなぐ"""

    def __init__(self, edges):
        self.edges = edges
        boxes = [e.BoundBox for e in edges]
        self.height = boxes[0].ZMin
        self.flat = all(b.ZLength < FLAT and abs(b.ZMin - self.height) < FLAT for b in boxes)
        self.figures, self.own, self.copies = [], {}, 0
        if self.flat:
            sag = max(max(b.DiagonalLength for b in boxes) / 5000.0, 1e-6)
            for edge in edges:
                kind, v = edge_figures(edge, sag)[0]
                self.own[id(v)] = edge              # 中身から元の線を引けるように、控えておく
                self.figures.append((kind, v))
            self.keep = list(self.figures)          # id が使い回されないように、消えないようにしておく
            self.figures, self.copies = LineWork.drop_copies(self.figures)

    def join(self, gap):
        return LineWork.join(self.figures, gap)

    def branches(self, gap):
        """3本以上の線が集まっている所の数"""
        spots, count = LineWork._Spots(gap), {}
        for kind, v in self.figures:
            for p in LineWork.ends(kind, v) or ():
                n = spots.number(p)
                count[n] = count.get(n, 0) + 1
        return sum(1 for c in count.values() if c > 2)

    def widest(self, chains):
        """実際に埋めるすき間のうち、いちばん広い所"""
        found = 0.0
        for chain, closed in chains:
            tips = [LineWork.chain_ends([p]) for p in chain]
            pairs = list(zip(tips, tips[1:])) + ([(tips[-1], tips[0])] if closed and len(tips) > 1 else [])
            found = max([found] + [math.dist(a[1], b[0]) for a, b in pairs])
        return found

    def wire(self, chain, closed, gap):
        edges = []
        spots = LineWork.fit_joints(chain, closed and len(chain) > 1, gap)

        def _at(p):
            return FreeCAD.Vector(p[0], p[1], self.height)

        for (kind, v, back), (start, stop) in zip(chain, spots):
            own = self.own[id(v)]
            a, b = LineWork.chain_ends([(kind, v, back)])
            still = math.dist(start, a) < 1e-7 and math.dist(stop, b) < 1e-7
            if still:
                edges.append(own)
            elif kind == "line":
                if math.dist(start, stop) > 1e-7:
                    edges.append(Part.makeLine(_at(start), _at(stop)))
            elif kind == "arc" and v[2] - v[3] < v[2] * 1e-9 and math.dist(a, b) > 4 * gap:
                middle = LineWork.arc_at(v, v[5] + v[6] / 2)            # 円弧は、円弧のまま端だけを合わせる
                edges.append(Part.Arc(_at(start), _at(middle), _at(stop)).toShape())
            else:                                   # 自由な曲線は形を変えず、短い線で継ぐ
                if math.dist(start, a) > 1e-7:
                    edges.append(Part.makeLine(_at(start), _at(a)))
                edges.append(own)
                if math.dist(stop, b) > 1e-7:
                    edges.append(Part.makeLine(_at(b), _at(stop)))
        return Part.Wire(edges)

    def wires(self, gap):
        if not self.flat:
            return [Part.Wire(group) for group in Part.sortEdges(self.edges)]
        return [self.wire(chain, closed, gap) for chain, closed in self.join(gap)]


# ---------------------------------------------------------------- 書類に入れる
def replace(doc, source, wires, keep):
    """結合した線を入れて、使った線を消す（keep なら隠す）"""
    first = doc.getObject(next(iter(source.uses)))
    home = next((p for p in getattr(first, "InList", []) if getattr(p, "TypeId", "") == "App::DocumentObjectGroup"), None)
    made = []
    for wire in wires:
        obj = doc.addObject("Part::Feature", "JoinedLine")
        obj.Label = _t("中心線", "Centerline")
        obj.Shape = wire
        if home is not None:
            home.addObject(obj)
        view = getattr(obj, "ViewObject", None)
        if view is not None:
            view.LineWidth, view.LineColor = 3.0, (0.85, 0.1, 0.1)
        made.append(obj)
    for name, numbers in source.uses.items():
        obj = doc.getObject(name)
        plain = getattr(obj, "TypeId", "") == "Part::Feature" and all(
            getattr(p, "TypeId", "") == "App::DocumentObjectGroup" for p in getattr(obj, "InList", []))
        count = len(obj.Shape.Edges)
        if keep or not plain:                       # スケッチなど、ほかで使われるかもしれない物は隠すだけ
            if len(numbers) == count:
                obj.ViewObject.Visibility = False
            continue
        if len(numbers) == count:
            doc.removeObject(name)
            continue
        place = obj.Placement
        base = obj.Shape.copy()
        base.Placement = FreeCAD.Placement()
        rest = [e for n, e in enumerate(base.Edges) if n not in numbers]
        obj.Shape = Part.makeCompound([Part.Wire(g) if len(g) > 1 else g[0] for g in Part.sortEdges(rest)])
        obj.Placement = place
    return made


# ---------------------------------------------------------------- 画面
class JoinDialog(TranslatedDialog):
    def __init__(self, source, joiner, parent=None):
        super(JoinDialog, self).__init__(parent)
        self.source, self.joiner, self.chains, self.need = source, joiner, [], None
        self.setWindowTitle(_t("線を1本に結合する", "Join Lines into One"))
        self.resize(760, 420)
        columns = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QVBoxLayout()
        columns.addLayout(left, 1)
        self.lbl_info = QtWidgets.QLabel()
        self.lbl_info.setWordWrap(True)
        left.addWidget(self.lbl_info)
        form = QtWidgets.QFormLayout()
        self.spin_gap = QtWidgets.QDoubleSpinBox()
        self.spin_gap.setDecimals(3)
        self.spin_gap.setRange(0.001, 1000.0)
        self.spin_gap.setSuffix(" mm")
        self.spin_gap.setValue(SMALL)
        self.spin_gap.setEnabled(joiner.flat)
        form.addRow(_t("この長さまでの切れ目はつなぐ:", "Join ends closer than:"), self.spin_gap)
        left.addLayout(form)
        hint = QtWidgets.QLabel(_t("くっついて見えても、少し離れている線があります。1本にならないときだけ、大きくしてください。",
                                   "Ends that look connected may be slightly apart. Increase this only if the lines do not become one."))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #666;")
        left.addWidget(hint)
        self.btn_fit = QtWidgets.QPushButton()
        self.btn_fit.clicked.connect(self._fit)
        left.addWidget(self.btn_fit)
        self.chk_keep = QtWidgets.QCheckBox(_t("元の線を消さずに、隠して残す", "Keep the original lines (hidden)"))
        left.addWidget(self.chk_keep)
        left.addStretch(1)
        self.btn_ok = QtWidgets.QPushButton()
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        left.addWidget(self.btn_ok)
        left.addWidget(btn_cancel)
        self.view = QtWidgets.QLabel()
        self.view.setMinimumSize(420, 380)
        columns.addWidget(self.view, 1)
        if joiner.flat:                             # 1 mm までのすき間なら、はじめから合わせておく
            need = LineWork.gap_needed(joiner.join(SMALL))
            if need and SMALL < need <= AUTO:
                self.spin_gap.setValue(self._round(need))
        self.spin_gap.valueChanged.connect(self.refresh)
        self.refresh()

    @staticmethod
    def _round(need):
        return math.ceil(need * 1.001 * 1000) / 1000.0

    def _fit(self, *_args):
        if self.need:
            self.spin_gap.setValue(self._round(self.need))

    def gap(self):
        return self.spin_gap.value()

    def refresh(self, *_args):
        lines = []
        if self.source.everything:
            lines.append(_t("何も選んでいないので、見えている線をすべて使います。", "Nothing is selected, so all visible lines are used."))
        if not self.joiner.flat:
            count = len(Part.sortEdges(self.joiner.edges))
            lines += [_t(f"線 {len(self.joiner.edges):,} 本 → <b>{count:,} 本</b>", f"{len(self.joiner.edges):,} line(s) → <b>{count:,}</b>"),
                      _t("高さの違う線があるので、端がぴったり合う所だけをつなぎます。",
                         "The lines have different heights, so only ends that match exactly are joined.")]
            self.lbl_info.setText("<br>".join(lines))
            self.btn_fit.setVisible(False)
            self.btn_ok.setText(_t("結合する", "Join"))
            return
        self.chains = self.joiner.join(self.gap())
        count = len(self.chains)
        total = sum(self.joiner.own[id(v)].Length for _, v in self.joiner.figures)
        forks = self.joiner.branches(self.gap()) if count > 1 else 0
        size = f"{total / 1000:,.3f} m" if total >= 1000 else f"{total:,.2f} mm"
        mark = "#1b6e3c" if count == 1 else "#b34700"
        lines.append(_t(f"線 {len(self.joiner.edges):,} 本 → <b style='color:{mark};'>{count:,} 本</b>",
                        f"{len(self.joiner.edges):,} line(s) → <b style='color:{mark};'>{count:,}</b>"))
        lines.append(_t(f"全長 およそ {size}", f"Total length about {size}"))
        if count == 1:
            lines.append(_t("閉じた形（一周しています）", "Closed (a full loop)") if self.chains[0][1]
                         else _t("開いた形（始まりと終わりがあります）", "Open (has two ends)"))
        gap = self.joiner.widest(self.chains)
        if gap > 1e-6:
            lines.append(_t(f"埋めるすき間: 最大 {gap:.3g} mm", f"Gaps to close: up to {gap:.3g} mm"))
        if self.joiner.copies:
            lines.append(_t(f"ぴったり重なった線 {self.joiner.copies:,} 本は、1本にします。",
                            f"{self.joiner.copies:,} duplicate line(s) will be merged."))
        self.need = LineWork.gap_needed(self.chains)
        ask = count > 1 and not forks and self.need is not None and self.gap() < self.need <= total * 0.05
        self.btn_fit.setVisible(ask)
        if ask:
            lines.append("<span style='color:#b34700;'>" + _t(
                f"絵の赤い丸が、線の切れている端です。全部つなぐには、{self.need:.3g} mm のすき間を埋める必要があります。",
                f"The red circles are loose ends. Closing gaps of {self.need:.3g} mm would join everything.") + "</span>")
            self.btn_fit.setText(_t(f"すき間を {self._round(self.need):g} mm に合わせる", f"Set the gap to {self._round(self.need):g} mm"))
        if count > 1:
            if forks:
                lines.append("<span style='color:#b34700;'>" + _t(
                    f"3本以上の線が集まる所が {forks:,} か所あります。枝分かれした線は、1本にはできません。"
                    "余分な線をトリムで消すか、つなぐ線だけを選んでください。",
                    f"Three or more lines meet at {forks:,} place(s). A branching line cannot become one line; "
                    "trim the extra lines or select only the ones to join.") + "</span>")
            elif self.need is None:
                lines.append("<span style='color:#b34700;'>" + _t(
                    "閉じた輪と、ほかの線が混ざっています。", "Closed loops are mixed with other lines.") + "</span>")
            elif not ask and self.need > self.gap():
                lines.append("<span style='color:#b34700;'>" + _t(
                    f"線どうしが {self.need:,.0f} mm 離れています。間の線が足りないか、別の線が混ざっていないか見てください。",
                    f"The lines are {self.need:,.0f} mm apart. A line may be missing, or unrelated lines may be included.") + "</span>")
        self.lbl_info.setText("<br>".join(lines))
        self.btn_ok.setText(_t("1本に結合する", "Join into one line") if count == 1
                            else _t(f"{count:,} 本にまとめる", f"Join into {count:,} lines"))
        self._draw()

    def _draw(self):
        w, h = 420, 380
        runs = []
        for n, (chain, closed) in enumerate(self.chains):
            for kind, v, _ in chain:
                runs.append((n, arc_points(v, math.pi / 60) if kind == "arc" else [v[:2], v[2:]] if kind == "line" else v))
        xs, ys = [p[0] for _, r in runs for p in r], [p[1] for _, r in runs for p in r]
        z = min((w - 50) / max(max(xs) - min(xs), 1e-9), (h - 50) / max(max(ys) - min(ys), 1e-9))
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2

        def _p(p):
            return QtCore.QPointF(w / 2 + (p[0] - cx) * z, h / 2 - (p[1] - cy) * z)

        image = QtGui.QPixmap(w, h)
        image.fill(QtGui.QColor(255, 255, 255))
        painter = QtGui.QPainter(image)
        try:
            for n, run in runs:
                pen = QtGui.QPen(QtGui.QColor(*COLORS[n % len(COLORS)]))
                pen.setWidth(2)
                painter.setPen(pen)
                painter.drawPolyline(QtGui.QPolygonF([_p(p) for p in run]))
            if len(self.chains) > 1:
                pen = QtGui.QPen(QtGui.QColor(220, 30, 30))
                pen.setWidth(2)
                painter.setPen(pen)
                for chain, closed in self.chains[:200]:
                    if not closed:
                        for p in LineWork.chain_ends(chain):
                            painter.drawEllipse(_p(p), 6.0, 6.0)
        finally:
            painter.end()
        self.view.setPixmap(image)


# ---------------------------------------------------------------- コマンド
class Tool_JoinLine:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "draft_join.png").replace("\\", "/"),
            "MenuText": "線を1本に結合する",
            "ToolTip": "直線や円弧をつないだ中心線などを、データの上でも1本の線にします。小さなすき間も埋められます",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        source = Source(doc) if doc else None
        if source is None or not source.edges:
            QtWidgets.QMessageBox.information(None, _t("線を選んでください", "Select lines"), _t(
                "つなぎたい線を選んでから、もう一度押してください。\nCtrlキーを押しながらクリックすると、続けて選べます。",
                "Select the lines to join, then run this tool again.\nHold Ctrl to select several lines."))
            return
        joiner = Joiner(source.edges)
        dlg = JoinDialog(source, joiner, parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        try:
            wires = joiner.wires(dlg.gap())
            with undo_step(doc, "Join lines"):
                made = replace(doc, source, wires, dlg.chk_keep.isChecked())
                doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"JoinLine: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"結合できませんでした。元の線はそのままです。\n{e}", f"Could not join. The lines are unchanged.\n{e}"))
            return
        FreeCADGui.Selection.clearSelection()
        for obj in made:
            FreeCADGui.Selection.addSelection(obj)
        FreeCAD.Console.PrintMessage(_t(f"線 {len(source.edges):,} 本を {len(made):,} 本に結合しました。\n",
                                        f"Joined {len(source.edges):,} line(s) into {len(made):,}.\n"))


FreeCADGui.addCommand("Construction_JoinLine", Tool_JoinLine())

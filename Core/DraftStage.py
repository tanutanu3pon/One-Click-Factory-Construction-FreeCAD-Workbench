# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/DraftStage.py
"""2D CAD のように画面で作図するための土台: マウスと数字の受け取り、吸着、下描きの表示、線の書き換え"""
import math

import FreeCAD
import FreeCADGui
import numpy as np
import Part

import Core.LineWork as LineWork
from Core.JwwFile import arc_points
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step
# 使うときではなく最初に読む。あとから読むと、名前とアイコンのないまま登録されてしまう
from Tool.Convert.ExportJWW import edge_figures
from Tool.Convert.ExportVR import _place_of
from Tool.Convert.ImportJWW import make_edge

PICK = 10               # 線を選べる近さ（画面の点）
SNAP = 13               # 吸着する近さ（画面の点）
YELLOW, GREEN, RED, GRAY = (1.0, 0.55, 0.0), (0.0, 0.75, 0.2), (1.0, 0.1, 0.1), (0.5, 0.5, 0.5)
SNAP_NAMES = {"end": ("端点", "Endpoint"), "cross": ("交点", "Intersection"), "middle": ("中点", "Midpoint"),
              "center": ("中心", "Center"), "foot": ("垂線", "Perpendicular"), "near": ("線の上", "On line")}
UNITS = (("mm", 1.0), ("cm", 10.0), ("m", 1000.0))

_active = None          # 今動いている作図


# ---------------------------------------------------------------- 設定
def _memory():
    return FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/ClickFactory")


def ortho():
    return _memory().GetBool("DraftOrtho", False)


def set_ortho(on):
    _memory().SetBool("DraftOrtho", bool(on))
    if _active is not None:
        _active.refresh_panel()


def snapping():
    return _memory().GetBool("DraftSnap", True)


def set_snapping(on):
    _memory().SetBool("DraftSnap", bool(on))
    if _active is not None:
        _active.refresh_panel()


def unit():
    return UNITS[min(max(_memory().GetInt("DraftUnit", 0), 0), len(UNITS) - 1)]


def active():
    return _active


# ---------------------------------------------------------------- 図面にある線の一覧
class Field:
    """見えている線を集めて、近くの線・吸着する点を速く探す。solids なら、立体の角と稜線にも吸着する"""

    def __init__(self, doc, solids=False):
        self.doc, self.solids, self.room = doc, solids, 0
        self.lines = {}                             # 物の名前 → [(種類, 中身, 高さ), ...]
        self.rebuild()

    def rebuild(self):
        self.lines, self.room = {}, 6000            # 立体の稜線は、多すぎると重くなるので、合わせてこの数まで
        for obj in self.doc.Objects:
            self._try(obj)
        self._pack()

    def update(self, names):
        """書き換えた物だけを読み直す"""
        for name in names:
            self.lines.pop(name, None)
            obj = self.doc.getObject(name)
            if obj is not None:
                self._try(obj)
        self._pack()

    def _try(self, obj):
        try:
            self._read(obj)
        except Exception as e:                      # 読めない物が1つあっても、作図は続けられるようにする
            FreeCAD.Console.PrintLog(f"DraftStage: {obj.Name}: {e}\n")

    def _read(self, obj):
        # グループは、中の線をまとめた形を返すが、線そのものではない（中の物を1つずつ読む）
        if getattr(obj, "Group", None) is not None or not hasattr(obj, "Placement"):
            return
        shape = getattr(obj, "Shape", None)
        view = getattr(obj, "ViewObject", None)
        if shape is None or shape.isNull() or view is None or not getattr(view, "Visibility", True):
            return
        solid = bool(shape.Faces)
        if solid and not self.solids:
            return
        edges = shape.Edges
        if not edges or solid and len(edges) > min(self.room, 1500):
            return
        if solid:
            self.room -= len(edges)
        shape = shape.copy()
        shape.Placement = _place_of(obj)
        gap = max(shape.BoundBox.DiagonalLength / 20000.0, 1e-6)
        out = []
        for edge in shape.Edges:
            try:
                if solid and max(edge.BoundBox.XLength, edge.BoundBox.YLength) < 1e-6:
                    out.append(None)                # 真上から見ると点になる、縦の稜線
                    continue
                kind, v = edge_figures(edge, gap)[0]
                out.append((kind, v, edge.Vertexes[0].Point.z))
            except Exception:
                out.append(None)
        self.lines[obj.Name] = out

    def _pack(self):
        self.items = [(name, n) + item for name, found in self.lines.items() for n, item in enumerate(found) if item]
        segments, owner, spots = [], [], []
        for i, (_, _, kind, v, _) in enumerate(self.items):
            if kind == "line":
                segments.append(v)
                owner.append(i)
                spots += [(v[0], v[1], 0, i), (v[2], v[3], 0, i), ((v[0] + v[2]) / 2, (v[1] + v[3]) / 2, 2, i)]
                continue
            points = arc_points(v, math.pi / 60) if kind == "arc" else v
            segments += [tuple(a) + tuple(b) for a, b in zip(points, points[1:])]
            owner += [i] * (len(points) - 1)
            two = LineWork.ends(kind, v)
            if two:
                spots += [tuple(two[0]) + (0, i), tuple(two[1]) + (0, i)]
            if kind == "arc":
                spots.append((v[0], v[1], 3, i))
                if two:
                    spots.append(LineWork.arc_at(v, v[5] + v[6] / 2) + (2, i))
                else:                               # 円は、上下左右の点
                    spots += [LineWork.arc_at(v, k * math.pi / 2 - v[4]) + (0, i) for k in range(4)]
        self.segments = np.array(segments, dtype=float).reshape(-1, 4)
        self.owner = np.array(owner, dtype=np.int64)
        self.spots = np.array(spots, dtype=float).reshape(-1, 4)
        s, count = self.segments, len(self.items)
        self.boxes = np.empty((count, 4))
        if count:
            for k, (work, a, b) in enumerate(((np.minimum, 0, 2), (np.minimum, 1, 3), (np.maximum, 0, 2), (np.maximum, 1, 3))):
                self.boxes[:, k] = np.inf if k < 2 else -np.inf
                work.at(self.boxes[:, k], self.owner, work(s[:, a], s[:, b]))

    def _away(self, x, y):
        s = self.segments
        dx, dy = s[:, 2] - s[:, 0], s[:, 3] - s[:, 1]
        t = np.clip(((x - s[:, 0]) * dx + (y - s[:, 1]) * dy) / np.maximum(dx * dx + dy * dy, 1e-300), 0, 1)
        return np.hypot(s[:, 0] + dx * t - x, s[:, 1] + dy * t - y)

    def pick(self, x, y, reach):
        """いちばん近い線の番号。近くになければ None"""
        if not len(self.segments):
            return None
        away = self._away(x, y)
        k = int(away.argmin())
        return int(self.owner[k]) if away[k] <= reach else None

    def figure(self, i):
        return self.items[i][2:4]

    def touching(self, i, stretch=False):
        """i 番の線と交わるかもしれない線。stretch なら、延ばした先まで含める"""
        kind, v = self.figure(i)
        slack = 1e-6
        if stretch and kind == "line":
            dx, dy = v[2] - v[0], v[3] - v[1]
            size = math.hypot(dx, dy) or 1.0
            sides = [((self.boxes[:, a] - v[0]) * dy - (self.boxes[:, b] - v[1]) * dx) / size for a in (0, 2) for b in (1, 3)]
            keep = (np.min(sides, axis=0) <= slack) & (np.max(sides, axis=0) >= -slack)
        else:
            box = self.boxes[i]
            if stretch and kind == "arc":
                box = np.array([v[0] - v[2], v[1] - v[2], v[0] + v[2], v[1] + v[2]])
            keep = ((self.boxes[:, 0] <= box[2] + slack) & (self.boxes[:, 2] >= box[0] - slack)
                    & (self.boxes[:, 1] <= box[3] + slack) & (self.boxes[:, 3] >= box[1] - slack))
        return [self.figure(int(n)) for n in np.nonzero(keep)[0] if n != i]

    def snap(self, x, y, reach, last=None):
        """吸着する点 (名前, x, y)。近くになければ None"""
        found = []
        if len(self.spots):
            away = np.hypot(self.spots[:, 0] - x, self.spots[:, 1] - y)
            for k in np.nonzero(away <= reach)[0]:
                found.append((float(away[k]), int(self.spots[k, 2]), float(self.spots[k, 0]), float(self.spots[k, 1])))
        near = []
        if len(self.segments):
            away = self._away(x, y)
            near = sorted({int(n) for n in self.owner[away <= reach]}, key=lambda n: n)[:16]
        for a in range(len(near)):
            for b in range(a):
                for p in LineWork.crossings(self.figure(near[a]), self.figure(near[b])):
                    if math.dist(p, (x, y)) <= reach:
                        found.append((math.dist(p, (x, y)), 1, p[0], p[1]))
        if found:                                   # 同じくらい近ければ、端点・交点・中点・中心の順
            _, kind, px, py = min(found, key=lambda f: (round(f[0] / reach * 4), f[1], f[0]))
            return ("end", "cross", "middle", "center")[kind], px, py
        best = None
        for n in near:
            kind, v = self.figure(n)
            if last is not None:
                if kind == "line" and math.dist(v[:2], v[2:]) > 1e-9:
                    t = LineWork.where(kind, v, *last)
                    p = LineWork.spot(kind, v, t)
                    if -1e-9 <= t <= 1 + 1e-9 and math.dist(p, (x, y)) <= reach and math.dist(p, last) > 1e-9:
                        return "foot", p[0], p[1]
            t = min(max(LineWork.where(kind, v, x, y), 0.0), LineWork.span(kind, v))
            p = LineWork.spot(kind, v, t)
            if best is None or math.dist(p, (x, y)) < math.dist(best[1:], (x, y)):
                best = ("near", p[0], p[1])
        return best


# ---------------------------------------------------------------- 線の書き換え
def new_edge(kind, v, height=0.0):
    edge = make_edge(kind, v)
    if edge is not None and height:
        edge.translate(FreeCAD.Vector(0, 0, height))
    return edge


def pieces_of(edge, item, ranges):
    """線の、残す範囲だけの形を作る（画面全体の座標）"""
    kind, v, height = item
    out = []
    for a, b in ranges:
        if kind == "line":
            out.append(new_edge("line", LineWork.spot(kind, v, a) + LineWork.spot(kind, v, b), height))
        elif kind == "arc":
            out.append(new_edge("arc", tuple(v[:5]) + (v[5] + a, b - a), height))
        else:                                       # 自由な曲線は、元の曲線をそのまま短くする
            curve = edge.Curve
            if a > b:                               # 輪の継ぎ目をまたぐときは、2つに分ける
                parts = ((a, LineWork.span(kind, v)), (0.0, b))
            else:
                parts = ((a, b),)
            first, last = edge.ParameterRange
            for p, q in parts:
                ends = []
                for t, side in ((p, 0.0), (q, LineWork.span(kind, v))):
                    x, y = LineWork.spot(kind, v, t)
                    at = [(edge.valueAt(u) - FreeCAD.Vector(x, y, height)).Length for u in (first, last)]
                    if t == side:                   # 元の端は、元の値をそのまま使う
                        u = first if (at[0] <= at[1]) == (len(ends) == 0 or not edge.isClosed()) else last
                        if edge.isClosed():
                            u = _seam(edge, v, t == 0.0, first, last)
                    else:
                        u = curve.parameter(FreeCAD.Vector(x, y, height))
                    ends.append(u)
                if abs(ends[1] - ends[0]) > 1e-9:
                    out.append(curve.toShape(min(ends), max(ends)))
    return [e for e in out if e is not None]


def _seam(edge, v, start, first, last):
    """輪になった曲線の継ぎ目が、曲線の値では始まりと終わりのどちらか"""
    p = edge.valueAt(first + (last - first) * 0.02)
    forward = math.dist((p.x, p.y), v[1]) <= math.dist((p.x, p.y), v[-2])
    return first if start == forward else last


def replace_edge(obj, number, edges, place):
    """物の number 番の線を edges（画面全体の座標）に置き換える。戻り値: 書き換えた物の名前の一覧"""
    doc = obj.Document
    base = obj.Shape.copy()
    base.Placement = FreeCAD.Placement()
    back = place.inverse()
    for edge in edges:
        edge.Placement = back.multiply(edge.Placement)
    children = list(base.SubShapes) if base.ShapeType == "Compound" else [base]
    if sum(len(c.Edges) for c in children) != len(base.Edges):
        children = list(base.Edges)
    out = []
    for child in children:
        count = len(child.Edges)
        if not 0 <= number < count:
            out.append(child)
            number -= count
            continue
        rest = [e for n, e in enumerate(child.Edges) if n != number] + edges
        number = -1
        if child.ShapeType == "Edge":
            out += edges
        elif rest:
            out += [Part.Wire(group) if len(group) > 1 else group[0] for group in Part.sortEdges(rest)]
    names = [obj.Name]
    if getattr(obj, "TypeId", "") != "Part::Feature":       # スケッチや Draft の線は、ふつうの線の写しに置き換える
        copy = doc.addObject("Part::Feature", "Line")
        copy.Label = obj.Label
        for parent in getattr(obj, "InList", []):
            if getattr(parent, "Group", None) is not None and obj in parent.Group:
                parent.addObject(copy)
                break
        obj.ViewObject.Visibility = False
        FreeCAD.Console.PrintMessage(_t(f"{obj.Label}: 元の線は隠して、切れる線の写しに置き換えました。\n",
                                        f"{obj.Label}: replaced by an editable copy; the original is hidden.\n"))
        keep, obj = obj, copy
        names.append(copy.Name)
        obj.Placement = keep.Placement
    if not out:
        doc.removeObject(obj.Name)
        return names
    spot = obj.Placement
    obj.Shape = out[0] if len(out) == 1 else Part.makeCompound(out)
    obj.Placement = spot
    return names


# ---------------------------------------------------------------- 下描きの表示
class Preview:
    def __init__(self, view):
        from pivy import coin
        self.scene = view.getSceneGraph()
        self.root = coin.SoAnnotation()
        style = coin.SoPickStyle()
        style.style = coin.SoPickStyle.UNPICKABLE
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        self.root.addChild(style)
        self.root.addChild(light)
        self.sets = {}
        for color, width in ((GRAY, 1), (YELLOW, 2), (RED, 4), (GREEN, 3)):
            group, tone, pen = coin.SoSwitch(), coin.SoBaseColor(), coin.SoDrawStyle()
            tone.rgb = color
            pen.lineWidth = width
            points, lines = coin.SoCoordinate3(), coin.SoLineSet()
            for node in (tone, pen, points, lines):
                group.addChild(node)
            keep = coin.SoSeparator()               # 色が次の組に移らないように、1組ずつ区切る
            keep.addChild(group)
            self.root.addChild(keep)
            self.sets[color] = (group, points, lines)
            self._fill(group, points, lines, [])
        self.scene.addChild(self.root)

    @staticmethod
    def _fill(group, points, lines, runs):
        runs = [r for r in runs if len(r) > 1]
        if not runs:
            group.whichChild = -1                   # 何も描かない
            return
        spots = [(float(p[0]), float(p[1]), 0.0) for r in runs for p in r]
        points.point.setNum(len(spots))
        points.point.setValues(0, len(spots), spots)
        lines.numVertices.setNum(len(runs))
        lines.numVertices.setValues(0, len(runs), [len(r) for r in runs])
        group.whichChild = -3                       # 全部描く

    def show(self, runs):
        """runs: {色: [点の並び, ...]}"""
        for color, (group, points, lines) in self.sets.items():
            self._fill(group, points, lines, runs.get(color, []))

    def close(self):
        self.scene.removeChild(self.root)


def outline(kind, v):
    return arc_points(v, math.pi / 60) if kind == "arc" else [v[:2], v[2:]] if kind == "line" else v


def marker(kind, x, y, r):
    """吸着の目印。形で種類が分かる"""
    if kind == "end":
        return [[(x - r, y - r), (x + r, y - r), (x + r, y + r), (x - r, y + r), (x - r, y - r)]]
    if kind == "middle":
        return [[(x - r, y - r), (x + r, y - r), (x, y + r), (x - r, y - r)]]
    if kind == "center":
        return [[(x + r * math.cos(a * math.pi / 12), y + r * math.sin(a * math.pi / 12)) for a in range(25)]]
    if kind == "cross":
        return [[(x - r, y - r), (x + r, y + r)], [(x - r, y + r), (x + r, y - r)]]
    if kind == "foot":
        return [[(x - r, y + r), (x - r, y - r), (x + r, y - r)], [(x - r, y), (x, y), (x, y - r)]]
    return [[(x - r, y - r), (x + r, y + r), (x - r, y + r), (x + r, y - r), (x - r, y - r)]]


# ---------------------------------------------------------------- 数字の入力欄
class Entry(QtWidgets.QLineEdit):
    """画面にカーソルを置いたまま、数字を打てる欄。FreeCAD の数字キーの近道（視点の切り替え）も止める"""

    def __init__(self, stage, parent=None):
        super(Entry, self).__init__(parent)
        self.stage = stage
        self.setAttribute(QtCore.Qt.WA_InputMethodEnabled, False)       # 日本語入力のままでも、数字がそのまま入る

    def event(self, event):
        if event.type() == QtCore.QEvent.ShortcutOverride:
            event.accept()
            return True
        return super(Entry, self).event(event)

    def keyPressEvent(self, event):
        key, plain = event.key(), not self.text()
        if key == QtCore.Qt.Key_F8:
            set_ortho(not ortho())
        elif key == QtCore.Qt.Key_F3:
            set_snapping(not snapping())
        elif key in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter) or key == QtCore.Qt.Key_Space:
            text = self.text().strip()
            self.clear()
            self.stage.guard(self.stage.typed, text)
        elif key == QtCore.Qt.Key_Escape:
            if plain:
                self.stage.guard(self.stage.escape)
            else:
                self.clear()
        elif key == QtCore.Qt.Key_Z and event.modifiers() & QtCore.Qt.ControlModifier:
            self.stage.guard(self.stage.undo)
        else:
            super(Entry, self).keyPressEvent(event)


class Panel:
    """左の作業欄"""

    def __init__(self, stage):
        self.stage = stage
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(stage.title())
        layout = QtWidgets.QVBoxLayout(self.form)
        self.lbl_guide = QtWidgets.QLabel()
        self.lbl_guide.setWordWrap(True)
        layout.addWidget(self.lbl_guide)
        self.entry = Entry(stage)
        self.entry.setPlaceholderText(stage.hint())
        self.entry.setStyleSheet("font-size: 16px; padding: 5px;")
        self.entry.textChanged.connect(lambda *_: stage.guard(stage.redraw))
        layout.addWidget(self.entry)
        self.chk_ortho = QtWidgets.QCheckBox(_t("直交モード（F8）", "Ortho mode (F8)"))
        self.chk_snap = QtWidgets.QCheckBox(_t("端点・交点・中点などに吸着（F3）", "Snap to endpoints, intersections... (F3)"))
        self.chk_ortho.toggled.connect(set_ortho)
        self.chk_snap.toggled.connect(set_snapping)
        row = QtWidgets.QFormLayout()
        self.combo_unit = QtWidgets.QComboBox()
        self.combo_unit.addItems([u[0] for u in UNITS])
        self.combo_unit.setCurrentIndex([u[0] for u in UNITS].index(unit()[0]))
        self.combo_unit.currentIndexChanged.connect(self._unit)
        row.addRow(_t("打つ数字の単位:", "Unit of typed numbers:"), self.combo_unit)
        layout.addWidget(self.chk_ortho)
        layout.addWidget(self.chk_snap)
        layout.addLayout(row)
        self.extra = stage.extra(layout)
        btn_undo = QtWidgets.QPushButton(_t("1つ戻す（U）", "Undo one step (U)"))
        btn_undo.clicked.connect(lambda *_: stage.guard(stage.undo))
        layout.addWidget(btn_undo)
        self.lbl_state = QtWidgets.QLabel()
        self.lbl_state.setWordWrap(True)
        layout.addWidget(self.lbl_state)
        layout.addStretch(1)
        self.refresh()

    def _unit(self, number):
        _memory().SetInt("DraftUnit", number)
        self.stage.guard(self.stage.redraw)

    def refresh(self):
        for box, on in ((self.chk_ortho, ortho()), (self.chk_snap, snapping())):
            box.blockSignals(True)
            box.setChecked(on)
            box.blockSignals(False)
        self.lbl_guide.setText(self.stage.guide())

    def getStandardButtons(self):
        button = QtWidgets.QDialogButtonBox.Close
        return button if isinstance(button, int) else getattr(button, "value", button)

    def reject(self):
        self.stage.close(False)
        return True

    def accept(self):
        return self.reject()


# ---------------------------------------------------------------- 作図の流れ
class Stage:
    """作図の道具の共通部分。hover / click / typed などを、それぞれの道具で書く"""

    solids = False                                  # 立体の角にも吸着するか

    def __init__(self):
        self.doc = self.view = self.panel = self.preview = self.field = self.tip = None
        self.calls, self.name, self.point, self.pixel, self.shift = [], "", None, 1.0, False

    # -------- 道具ごとに変える所
    def title(self):
        return ""

    def hint(self):
        return ""

    def guide(self):
        return ""

    def extra(self, layout):
        return None

    def redraw(self):
        pass

    def click(self):
        pass

    def finish(self):
        self.close()

    def escape(self):
        self.close()

    def typed(self, text):
        pass

    # -------- 始まりと終わり
    def start(self):
        global _active
        if _active is not None:
            _active.close(False)
            FreeCADGui.Control.closeDialog()
        if FreeCAD.ActiveDocument is None:
            FreeCAD.newDocument("Drawing")
        self.doc = FreeCAD.ActiveDocument
        self.name = self.doc.Name
        view = FreeCADGui.ActiveDocument.ActiveView if FreeCADGui.ActiveDocument else None
        if view is None or not hasattr(view, "getSceneGraph"):
            QtWidgets.QMessageBox.information(None, self.title(), _t(
                "モデルを表示している画面（3Dビュー）を開いてから、もう一度押してください。",
                "Open the 3D view of the model, then run this tool again."))
            return False
        if FreeCADGui.Control.activeDialog():
            QtWidgets.QMessageBox.information(None, self.title(), _t(
                "左の作業欄で開いている操作を閉じてから、もう一度押してください。",
                "Close the task that is open in the left panel, then run this tool again."))
            return False
        self.view = view
        if abs(view.getViewDirection().z) < 0.999:  # 作図は真上から
            view.viewTop()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            self.field = Field(self.doc, self.solids)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        from pivy import coin
        _active = self
        try:
            self.preview = Preview(view)
            self.panel = Panel(self)
            FreeCADGui.Control.showDialog(self.panel)
            for event, work in ((coin.SoLocation2Event, self._moved), (coin.SoMouseButtonEvent, self._pressed)):
                kind = event.getClassTypeId()
                self.calls.append((kind, view.addEventCallbackPivy(kind, work)))
            self.tip = QtWidgets.QLabel(None, QtCore.Qt.ToolTip)
            self.tip.setAttribute(QtCore.Qt.WA_ShowWithoutActivating)
            self.tip.setStyleSheet("background: #fff8dc; color: #202020; border: 1px solid #888; padding: 3px; font-size: 13px;")
            self.panel.entry.setFocus()
        except Exception:
            self.close()
            raise
        return True

    def close(self, panel=True):
        global _active
        if _active is not self:
            return
        _active = None
        for kind, call in self.calls:
            try:
                self.view.removeEventCallbackPivy(kind, call)
            except Exception:                       # 画面が先に閉じられたとき
                pass
        self.calls = []
        if self.preview is not None:
            try:
                self.preview.close()
            except Exception:
                pass
        if self.tip is not None:
            self.tip.hide()
            self.tip.deleteLater()
            self.tip = None
        if panel and self.panel is not None:        # 入力欄の処理が終わってから閉じる
            QtCore.QTimer.singleShot(0, lambda: FreeCADGui.Control.closeDialog())

    def guard(self, work, *args):
        """画面からの呼び出しで失敗しても、FreeCAD を道連れにしない"""
        if _active is not self:
            return
        try:
            if FreeCAD.ActiveDocument is None or FreeCAD.ActiveDocument.Name != self.name:
                QtCore.QTimer.singleShot(0, self.close)
                return
            work(*args)
        except Exception as e:
            FreeCAD.Console.PrintError(f"{self.title()}: {e}\n")
            self.say(_t(f"うまくいきませんでした。{e}", f"It did not work. {e}"), True)

    def refresh_panel(self):
        if self.panel is not None:
            self.panel.refresh()
            self.guard(self.redraw)

    def say(self, text, bad=False):
        if self.panel is not None:
            self.panel.lbl_state.setText(f"<span style='color:{'#b34700' if bad else '#1b6e3c'};'>{text}</span>")

    # -------- マウス
    def _on_plane(self, x, y):
        """画面の点を、高さ0の平面の上の点にする"""
        p = self.view.getPoint(x, y)
        if self.view.getCameraType() == "Perspective":
            eye = self.view.getCameraNode().position.getValue().getValue()
            d = FreeCAD.Vector(p.x - eye[0], p.y - eye[1], p.z - eye[2])
        else:
            d = self.view.getViewDirection()
        if abs(d.z) < 1e-9:
            return None
        t = -p.z / d.z
        return p.x + d.x * t, p.y + d.y * t

    def _moved(self, call):
        self.guard(self._move, call.getEvent())

    def _move(self, event):
        x, y = event.getPosition().getValue()
        point, side = self._on_plane(x, y), self._on_plane(x + 10, y)
        if point is None or side is None:
            return
        self.point, self.pixel, self.shift = point, max(math.dist(point, side) / 10.0, 1e-9), bool(event.wasShiftDown())
        if self.panel is not None and QtWidgets.QApplication.mouseButtons() == QtCore.Qt.NoButton and not self.panel.entry.hasFocus():
            self.panel.entry.setFocus()             # いつでも数字を打てるように
        self.redraw()

    def _pressed(self, call):
        from pivy import coin
        event = call.getEvent()
        button = event.getButton()
        if button not in (coin.SoMouseButtonEvent.BUTTON1, coin.SoMouseButtonEvent.BUTTON2):
            return
        call.setHandled()                           # 選択や右クリックのメニューを出さない
        if event.getState() != coin.SoMouseButtonEvent.DOWN:
            return
        self.guard(self._move, event)
        # 画面の描画の途中で物を作ると落ちることがあるので、マウスの処理が終わってから動かす
        work = self.click if button == coin.SoMouseButtonEvent.BUTTON1 else self.finish
        QtCore.QTimer.singleShot(0, lambda: self.guard(work))

    def show(self, runs, text=""):
        self.preview.show(runs)
        if self.tip is None:
            return
        if not text:
            self.tip.hide()
            return
        self.tip.setText(text)
        self.tip.adjustSize()
        self.tip.move(QtGui.QCursor.pos() + QtCore.QPoint(22, 20))
        self.tip.show()

    def undo(self):
        self.doc.undo()
        self.field.rebuild()
        self.redraw()


# ---------------------------------------------------------------- トリムと延長
class EditStage(Stage):
    """extend=False はトリム、True は延長。Shift を押している間は、もう一方になる（AutoCAD と同じ）"""

    def __init__(self, extend):
        super(EditStage, self).__init__()
        self.extend, self.plan = extend, None

    def title(self):
        return _t("線を延長する", "Extend Lines") if self.extend else _t("線をトリムする", "Trim Lines")

    def hint(self):
        return _t("延ばす長さ（空なら、次の線まで）", "Length (empty: up to the next line)") if self.extend else ""

    def guide(self):
        if self.extend:
            return _t("<b>延ばしたい端の近くをクリック</b><br>次に当たる線まで延びます。長さを打っておくと、その長さだけ延びます"
                      "（マイナスなら縮みます）。<br>Shift+クリック: トリム　／　右クリック・Esc: 終わる",
                      "<b>Click near the end to extend</b><br>It extends to the next line, or by the length you type (negative shortens)."
                      "<br>Shift+click: trim / Right-click or Esc: finish")
        return _t("<b>消したい部分をクリック</b><br>交わっている線を境目にして、赤い部分だけが消えます。"
                  "<br>Shift+クリック: 延長　／　右クリック・Esc: 終わる",
                  "<b>Click the part to remove</b><br>The red part between the crossing lines is removed."
                  "<br>Shift+click: extend / Right-click or Esc: finish")

    def _length(self):
        """打ってある長さ。(長さか None, 読めたか)"""
        text = self.panel.entry.text().strip()
        if not text:
            return None, True
        found = LineWork.read_input(text, (0.0, 0.0), (1.0, 0.0), unit()[1])
        return (found[1][0], True) if found and found[0] == "point" and "," not in text and "<" not in text else (None, False)

    def redraw(self):
        self.plan = None
        if self.point is None:
            return
        i = self.field.pick(*self.point, PICK * self.pixel)
        if i is None:
            self.show({})
            return
        name, number, kind, v, height = self.field.items[i]
        here = {GRAY: [outline(kind, v)]}
        if self.extend != self.shift:
            last = LineWork.where(kind, v, *self.point) > LineWork.span(kind, v) / 2
            length, good = self._length() if self.extend else (None, True)
            if not good:
                self.show(here, _t("長さは数字だけで打ってください", "Type the length as a number"))
                return
            if length is None:
                made = LineWork.extend_to(kind, v, self.field.touching(i, True), last)
                problem = _t("この先に、当たる線がありません", "No line to extend to")
            else:
                made = LineWork.longer(kind, v, last, length)
                problem = _t("この長さにはできません", "This length is not possible")
            if made is None:
                if kind not in ("line", "arc"):
                    problem = _t("自由な曲線は延長できません", "Free curves cannot be extended")
                self.show(here, problem)
                return
            over = self._size(made) - self._size((kind, v))
            self.plan = ("extend", i, made)
            if kind == "line":
                a, b = (v[2:], made[1][2:]) if last else (v[:2], made[1][:2])
                extra = [a, b]
            else:
                w = made[1]
                extra = arc_points(tuple(w[:5]) + ((v[5] + v[6], w[6] - v[6]) if last else (w[5], v[5] - w[5])), math.pi / 60)
            self.show({**here, (RED if over < 0 else GREEN): [extra]}, f"{over / unit()[1]:+,.4g} {unit()[0]}")
            return
        part = LineWork.trim_part(kind, v, self.field.touching(i), *self.point)
        if part is None:
            self.show(here, _t("交わっている線がありません", "No crossing line"))
            return
        self.plan = ("trim", i, part)
        a, b = part
        if kind == "arc":
            cut = arc_points(tuple(v[:5]) + (v[5] + a, (b - a) % LineWork.FULL or LineWork.FULL), math.pi / 60)
        elif kind == "line":
            cut = [LineWork.spot(kind, v, a), LineWork.spot(kind, v, b)]
        else:
            end = LineWork.span(kind, v)
            steps = [(a, b)] if a < b else [(a, end), (0.0, b)]
            cut = [LineWork.spot(kind, v, t) for p, q in steps for t in
                   [p] + [float(k) for k in range(int(p) + 1, int(math.ceil(q)))] + [q]]
        self.show({RED: [cut]})

    @staticmethod
    def _size(figure):
        kind, v = figure
        return math.dist(v[:2], v[2:]) if kind == "line" else v[2] * v[6]

    def click(self):
        if self.plan is None:
            return
        way, i, made = self.plan
        name, number, kind, v, height = self.field.items[i]
        obj = self.doc.getObject(name)
        if obj is None:
            self.field.rebuild()
            return
        place = _place_of(obj)
        shape = obj.Shape.copy()
        shape.Placement = place
        with undo_step(self.doc, "Trim" if way == "trim" else "Extend"):
            if way == "trim":
                edges = pieces_of(shape.Edges[number], (kind, v, height), LineWork.remains(kind, v, made))
            else:
                edges = [new_edge(made[0], made[1], height)]
            names = replace_edge(obj, number, edges, place)
            self.doc.recompute()
        self.field.update(names)
        self.say(_t("トリムしました", "Trimmed") if way == "trim" else _t("延長しました", "Extended"))
        self.redraw()

    def typed(self, text):
        if text.upper() == "U":
            self.undo()
        elif text:                                  # Enter を押しても、打った長さを残す
            self.panel.entry.setText(text)
        else:
            self.finish()


# ---------------------------------------------------------------- 線を引く
class LineStage(Stage):
    def __init__(self):
        super(LineStage, self).__init__()
        self.points, self.names, self.angle, self.snap = [], [], None, None

    def title(self):
        return _t("線を引く（数値入力）", "Draw Lines (Type Numbers)")

    def hint(self):
        return _t("例: 1500　1500<30　300,200", "e.g. 1500   1500<30   300,200")

    def guide(self):
        if not self.points:
            return _t("<b>始まりの点をクリック</b><br>座標を打ってもかまいません（例: 0,0 と打って Enter）。",
                      "<b>Click the start point</b><br>Or type its coordinates (e.g. 0,0 and Enter).")
        return _t("<b>次の点をクリック、または数字を打って Enter</b><br>"
                  "1500 … カーソルの向きに 1500<br>1500&lt;30 … 30度の向きに 1500<br>300,200 … 今の点から 横300・縦200<br>"
                  "#300,200 … 原点からの座標<br>&lt;30 … 向きを30度に固定<br>"
                  "C … 閉じる　／　U … 1つ戻す<br>Enter・右クリック … 線を終える",
                  "<b>Click the next point, or type numbers and Enter</b><br>"
                  "1500 ... 1500 toward the cursor<br>1500&lt;30 ... 1500 at 30 degrees<br>300,200 ... relative X, Y<br>"
                  "#300,200 ... absolute X, Y<br>&lt;30 ... lock the angle to 30 degrees<br>"
                  "C ... close / U ... undo<br>Enter or right-click ... end the line")

    def extra(self, layout):
        box = QtWidgets.QCheckBox(_t("引き終わったら、つながった線を1本にまとめる", "Join the lines into one when finished"))
        box.setChecked(_memory().GetBool("DraftJoin", False))
        box.toggled.connect(lambda on: _memory().SetBool("DraftJoin", bool(on)))
        layout.addWidget(box)
        return box

    def aim(self):
        """カーソルの指す点。吸着・角度の固定・直交モードを、この順に効かせる"""
        if self.point is None:
            return None
        last = self.points[-1] if self.points else None
        self.snap = self.field.snap(*self.point, SNAP * self.pixel, last) if snapping() else None
        if last is not None and snapping() and len(self.points) > 2 and math.dist(self.points[0], self.point) <= SNAP * self.pixel:
            self.snap = ("end",) + tuple(self.points[0])
        strong = self.snap is not None and self.snap[0] != "near"
        if last is None or (strong and self.angle is None):
            return tuple(self.snap[1:]) if self.snap else self.point
        if self.angle is not None:
            return LineWork.along_angle(last, self.snap[1:] if strong else self.point, self.angle)
        if ortho():
            self.snap = None
            return LineWork.straight(last, self.point)
        return tuple(self.snap[1:]) if self.snap else self.point

    def _toward(self, goal):
        """長さだけを打ったときの向き"""
        last = self.points[-1] if self.points else None
        if last is None or self.point is None:
            return goal
        if self.angle is not None:
            return goal
        return LineWork.straight(last, self.point) if ortho() else goal

    def redraw(self):
        goal = self.aim()
        if goal is None:
            return
        runs = {}
        text = _t(*SNAP_NAMES[self.snap[0]]) if self.snap else ""
        if self.snap:
            runs[GREEN] = marker(*self.snap, 6 * self.pixel)
        if self.points:
            last, typed = self.points[-1], self.panel.entry.text().strip()
            if typed:
                found = LineWork.read_input(typed, last, self._toward(goal), unit()[1])
                if found and found[0] == "point":
                    goal, runs = found[1], {}
            runs[YELLOW] = [[last, goal]]
            size = math.dist(last, goal)
            turn = math.degrees(math.atan2(goal[1] - last[1], goal[0] - last[0])) % 360 if size > 1e-12 else 0.0
            text = f"{size / unit()[1]:,.6g} {unit()[0]}　{turn:.4g}°" + (f"　{text}" if text and not typed else "")
        else:
            text = (text + "　" if text else "") + f"{goal[0] / unit()[1]:,.6g}, {goal[1] / unit()[1]:,.6g}"
        self.show(runs, text)

    def click(self):
        goal = self.aim()
        if goal is not None:
            self.panel.entry.clear()
            self.add(goal)

    def add(self, goal):
        goal = tuple(float(c) for c in goal)
        if self.points:
            last = self.points[-1]
            if math.dist(last, goal) < 1e-6:
                return
            with undo_step(self.doc, "Line"):
                group = next((o for o in self.doc.Objects if o.Name.startswith("ClickDrafting")), None)
                if group is None:
                    group = self.doc.addObject("App::DocumentObjectGroup", "ClickDrafting")
                    group.Label = _t("作図", "Drafting")
                obj = self.doc.addObject("Part::Feature", "Line")
                obj.Shape = Part.makeLine(FreeCAD.Vector(*last, 0), FreeCAD.Vector(*goal, 0))
                group.addObject(obj)
                self.doc.recompute()
            self.names.append(obj.Name)
            self.field.update([obj.Name])
            unit_name, size = unit()
            self.say(_t(f"長さ {math.dist(last, goal) / size:,.6g} {unit_name} の線を引きました",
                        f"Line of {math.dist(last, goal) / size:,.6g} {unit_name}"))
        self.points.append(goal)
        self.angle = None
        self.panel.refresh()
        self.redraw()

    def typed(self, text):
        word = text.upper()
        if not text:
            self.finish()
        elif word == "U":
            self.undo()
        elif word == "C":
            if len(self.points) > 2:
                self.add(self.points[0])
                self.end_chain()
            else:
                self.say(_t("閉じるには、2本以上の線が要ります。", "Draw at least two lines before closing."), True)
        else:
            goal = self.aim()
            found = LineWork.read_input(text, self.points[-1] if self.points else None, self._toward(goal), unit()[1])
            if found is None:
                self.say(_t(f"「{text}」は読めませんでした。", f"\"{text}\" was not understood.")
                         + ("" if self.points else _t("始まりの点は 0,0 のように打ってください。", " Type the start point like 0,0.")), True)
            elif found[0] == "angle":
                self.angle = found[1]
                self.say(_t(f"向きを {found[1]:g}° に固定しました。長さを打つか、クリックしてください。",
                            f"Angle locked to {found[1]:g} degrees. Type a length or click."))
                self.redraw()
            else:
                self.add(found[1])

    def undo(self):
        if len(self.points) > 1:
            self.doc.undo()
            self.points.pop()
            self.field.update([self.names.pop()])
        elif self.points:
            self.points.pop()
        else:
            self.say(_t("戻す線がありません。", "Nothing to undo."), True)
        self.panel.refresh()
        self.redraw()

    def end_chain(self):
        """つながった線を終える（道具は、そのまま続ける）"""
        names, points = self.names, self.points
        self.points, self.names, self.angle = [], [], None
        if len(names) > 1 and self.panel.extra.isChecked():
            with undo_step(self.doc, "Join lines"):
                first = self.doc.getObject(names[0])
                first.Shape = Part.makePolygon([FreeCAD.Vector(*p, 0) for p in points])
                for name in names[1:]:
                    self.doc.removeObject(name)
                self.doc.recompute()
            self.field.update(names)
        self.panel.refresh()
        self.redraw()

    def finish(self):
        if self.points:
            self.end_chain()
        else:
            self.close()

    escape = finish

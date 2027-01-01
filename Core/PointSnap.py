# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/PointSnap.py
"""図面の点に吸い付いて選ぶ。カーソルの近くの頂点・線の端・円の中心・線の交点に印を出し、クリックでその点を受け取る"""
import math

import FreeCAD
import FreeCADGui
import numpy as np

import Core.LineWork as LineWork
from Core.JwwFile import arc_points
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Tool.Convert.ExportJWW import edge_figures

REACH = 30              # 吸い付く近さ（画面の点）
RING = 9                # 印の大きさ（画面の点）
CROWD = 40              # 一度に交点を調べる、カーソルの近くの線分の数


def world_shape(obj):
    """物の形を、画面全体の座標で返す。形がなければ None"""
    shape = getattr(obj, "Shape", None)
    if shape is None or shape.isNull():
        return None
    shape = shape.copy()
    if hasattr(obj, "getGlobalPlacement") and hasattr(obj, "Placement"):
        shape.Placement = obj.getGlobalPlacement()
    return shape


def center_of(edge):
    """閉じた円なら中心。それ以外は None"""
    curve = getattr(edge, "Curve", None)
    if curve is not None and hasattr(curve, "Radius") and hasattr(curve, "Center") and edge.isClosed():
        return curve.Center
    return None


def _visible(obj):
    for _ in range(20):
        if obj is None:
            return True
        view = getattr(obj, "ViewObject", None)
        if view is None or not getattr(view, "Visibility", True):
            return False
        obj = obj.getParentGeoFeatureGroup() if hasattr(obj, "getParentGeoFeatureGroup") else None
    return True


def nearest(points, origin, direction, pixel, reach, focal=None):
    """視線（origin から direction の向き）に一番近い点。(番号, 画面の上の距離) か、reach（画面の点）より遠ければ None。
    pixel = 画面の1点の大きさ。focal = 遠近のある表示で、pixel を測った所までの距離"""
    if not len(points):
        return None
    d = np.asarray(direction, dtype=float)
    d = d / np.linalg.norm(d)
    w = points - np.asarray(origin, dtype=float)
    depth = w @ d
    away = np.linalg.norm(w - np.outer(depth, d), axis=1)
    if focal is None:
        away = away / pixel
    else:
        away = np.where(depth > 0, away / (pixel * np.maximum(depth, 1e-9) / focal), np.inf)
    best = float(away.min())
    if not best <= reach:
        return None
    same = np.nonzero(away <= best + 1.5)[0]        # 重なって見える点は、手前を選ぶ
    front = same[depth[same] <= depth[same].min() + pixel]                      # 同じ奥行きなら、近いほう
    return int(front[away[front].argmin()]), best


def on_screen(points, origin, direction, side, up, focal=None):
    """点を、カーソルを原点にした画面の座標にする。side・up = 画面の右と上へ1点進む分の動き"""
    d = np.asarray(direction, dtype=float)
    d = d / np.linalg.norm(d)
    w = points - np.asarray(origin, dtype=float)
    flat = np.column_stack((w @ side / (side @ side), w @ up / (up @ up)))
    if focal is None:
        return flat
    axis = np.cross(side, up)                       # 画面に垂直な向き。画面までの距離で、大きさをそろえる
    axis = axis / np.linalg.norm(axis)
    depth, plane = w @ axis, float(d @ axis) * focal
    ratio = depth / plane
    out = flat / np.where(ratio > 1e-9, ratio, np.nan)[:, None]
    middle = d * focal
    return out - np.array((middle @ side / (side @ side), middle @ up / (up @ up)))


def _meet(a, b):
    """真上から見た2つの線分の交点。なければ None"""
    ux, uy, vx, vy = a[3] - a[0], a[4] - a[1], b[3] - b[0], b[4] - b[1]
    det = ux * vy - uy * vx
    if abs(det) <= 1e-12 * math.hypot(ux, uy) * math.hypot(vx, vy):
        return None
    wx, wy = b[0] - a[0], b[1] - a[1]
    s, t = (wx * vy - wy * vx) / det, (wx * uy - wy * ux) / det
    if not (-1e-6 <= s <= 1 + 1e-6 and -1e-6 <= t <= 1 + 1e-6):
        return None
    return a[0] + ux * s, a[1] + uy * s


def _polish(p, one, two):
    """折れ線で求めた曲線の交点を、元の曲線の上の正確な交点に近づける"""
    x, y, z = p
    for _ in range(6):
        ways = []
        for edge in (one, two):
            u = edge.Curve.parameter(FreeCAD.Vector(x, y, z))
            ways.append((edge.valueAt(u), edge.tangentAt(u)))
        (q, a), (r, b) = ways
        det = a.x * b.y - a.y * b.x
        if abs(det) < 1e-9:
            return p
        s = ((r.x - q.x) * b.y - (r.y - q.y) * b.x) / det
        nx, ny = q.x + a.x * s, q.y + a.y * s
        moved, x, y = math.dist((x, y), (nx, ny)), nx, ny
        if moved < 1e-7:
            break
    return x, y, z


def _height(p, segments):
    """線分の並びの、p に一番近い所の高さ"""
    best = (math.inf, 0.0)
    for s in segments:
        t = min(max(LineWork.where("line", (s[0], s[1], s[3], s[4]), *p), 0.0), 1.0)
        away = math.dist(p, (s[0] + (s[3] - s[0]) * t, s[1] + (s[4] - s[1]) * t))
        best = min(best, (away, s[2] + (s[5] - s[2]) * t))
    return best[1]


class PointSnap:
    """start() から stop() まで、クリックを受け取る。
    taken(点, 点の名前) = 点を選んだとき、text(点, 点の名前) = カーソルの横に出す文字、skip(物) = 相手にしない物"""

    def __init__(self, taken, text, skip):
        self.taken, self.text, self.skip = taken, text, skip
        self.view = self.root = self.tip = self.timer = self.near = self.last = None
        self.calls, self.held, self.state, self.trouble = [], False, None, ""
        self.points, self.names, self.edges = np.empty((0, 3)), {}, []
        self.segments, self.owner = np.empty((0, 6)), np.empty(0, dtype=np.int64)

    def start(self):
        if self.timer is None:
            self.timer = QtCore.QTimer()
            self.timer.timeout.connect(self._check)
        self.last = self.state = None
        self._check()
        self.timer.start(700)

    def stop(self):
        if self.timer is not None:
            self.timer.stop()
        self._leave()

    # ---- 図面の画面と点の一覧
    def _check(self):
        """見ている画面や、図面の中の物が変わっていたら、用意し直す（途中で図面を読み込んでもよいように）"""
        try:
            gui = FreeCADGui.ActiveDocument
            view = gui.ActiveView if gui else None
            if view is None or not hasattr(view, "addEventCallbackPivy"):
                self._leave()
                self.state = None
                return
            if view is not self.view:
                self._leave()
                self._enter(view)
            doc = FreeCAD.ActiveDocument
            state = (doc.Name, tuple((o.Name, bool(getattr(o.ViewObject, "Visibility", True))) for o in doc.Objects))
            if state != self.state:
                self.state = state
                self._collect(doc)
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"PointSnap: {e}\n")

    def _enter(self, view):
        from pivy import coin
        self.view = view
        for event, work in ((coin.SoLocation2Event, self._moved), (coin.SoMouseButtonEvent, self._pressed)):
            kind = event.getClassTypeId()
            self.calls.append((kind, view.addEventCallbackPivy(kind, work)))
        self.scene, self.root = view.getSceneGraph(), coin.SoAnnotation()       # いつも手前に見える印
        style, light, tone, pen = coin.SoPickStyle(), coin.SoLightModel(), coin.SoBaseColor(), coin.SoDrawStyle()
        style.style = coin.SoPickStyle.UNPICKABLE
        light.model = coin.SoLightModel.BASE_COLOR
        tone.rgb = (1.0, 0.45, 0.0)
        pen.lineWidth = 3
        self.group, self.spots, self.lines = coin.SoSwitch(), coin.SoCoordinate3(), coin.SoLineSet()
        for node in (style, light, tone, pen, self.spots, self.lines):
            self.group.addChild(node)
        self.group.whichChild = -1
        self.root.addChild(self.group)
        self.scene.addChild(self.root)

    def _leave(self):
        for kind, call in self.calls:
            try:
                self.view.removeEventCallbackPivy(kind, call)
            except Exception:                       # 画面が先に閉じられたとき
                pass
        if self.root is not None:
            try:
                self.scene.removeChild(self.root)
            except Exception:
                pass
        if self.tip is not None:
            self.tip.hide()
            self.tip.deleteLater()
        self.calls, self.view, self.root, self.tip, self.near, self.held = [], None, None, None, None, False

    def _collect(self, doc):
        points, self.names, self.edges, segments, owner = [], {}, [], [], []
        for obj in doc.Objects:
            # グループは中の物をまとめた形を返すので、中の物を1つずつ読む
            if getattr(obj, "Group", None) or self.skip(obj) or not _visible(obj):
                continue
            try:
                shape = world_shape(obj)
                if shape is None:
                    continue
                corners = [tuple(v.Point) for v in shape.Vertexes]
                if len(corners) == 1 and not shape.Edges:
                    self.names[len(points)] = obj.Label
                points += corners
                points += [tuple(c) for c in (center_of(e) for e in shape.Edges) if c is not None]
                if shape.Faces:                     # 立体や面の縁は、頂点だけを使う
                    continue
                gap = max(shape.BoundBox.DiagonalLength / 20000.0, 1e-6)
                for edge in shape.Edges:
                    kind, v = edge_figures(edge, gap)[0]
                    if kind == "arc":
                        z = edge.Vertexes[0].Point.z
                        run = [(x, y, z) for x, y in arc_points(v, math.pi / 60)]
                    elif kind == "line":
                        run = [tuple(p.Point) for p in edge.Vertexes]
                    else:
                        run = [tuple(p) for p in edge.discretize(Deflection=gap)]
                    segments += [a + b for a, b in zip(run, run[1:])]
                    owner += [len(self.edges)] * (len(run) - 1)
                    self.edges.append((edge, kind, v))
            except Exception as e:                  # 読めない物が1つあっても、ほかの点は選べるようにする
                FreeCAD.Console.PrintLog(f"PointSnap: {obj.Name}: {e}\n")
        self.points = np.array(points, dtype=float).reshape(-1, 3)
        self.segments = np.array(segments, dtype=float).reshape(-1, 6)
        self.owner = np.array(owner, dtype=np.int64)
        self.near = None

    def crossings(self, look, reach):
        """カーソルの近くの、線と線の交点。look = 点の並びを画面の座標にする働き"""
        if len(self.segments) < 2:
            return []
        a, b = look(self.segments[:, :3]), look(self.segments[:, 3:])
        d = b - a
        with np.errstate(invalid="ignore"):
            t = np.clip(-(a * d).sum(axis=1) / np.maximum((d * d).sum(axis=1), 1e-300), 0, 1)
            away = np.hypot(*(a + d * t[:, None]).T)
            close = np.nonzero(away <= reach)[0]
        close = close[np.argsort(away[close])][:CROWD]
        groups = {}
        for k in close:
            groups.setdefault(int(self.owner[k]), []).append(tuple(float(c) for c in self.segments[k]))
        found, keys = [], sorted(groups)
        for n, i in enumerate(keys):
            for j in keys[:n]:
                (one, kind, v), (two, other, w) = self.edges[i], self.edges[j]
                if kind != "curve" and other != "curve":            # 直線と円弧は、正確な式で求める
                    hits = LineWork.crossings((kind, v), (other, w))
                else:
                    hits = [p for p in (_meet(p, q) for p in groups[i] for q in groups[j]) if p is not None]
                    hits = [_polish(p + (_height(p, groups[i]),), one, two)[:2] for p in hits]
                # 高さの違う線が真上から見て交わっているときは、上の線の点にする
                found += [(p[0], p[1], max(_height(p, groups[i]), _height(p, groups[j]))) for p in hits]
        return found

    # ---- マウス
    def _find(self, x, y):
        """カーソルに近い点を探して、印を付ける"""
        p, side, up = (np.array(tuple(self.view.getPoint(int(a), int(b)))) for a, b in ((x, y), (x + 10, y), (x, y + 10)))
        side, up = (side - p) / 10.0, (up - p) / 10.0
        pixel = max(float(np.linalg.norm(side)), 1e-12)
        ratio = float(FreeCADGui.getMainWindow().devicePixelRatioF())           # 拡大表示の画面でも同じ近さに
        if self.view.getCameraType() == "Perspective":
            origin = np.array(self.view.getCameraNode().position.getValue().getValue(), dtype=float)
            direction = p - origin
            focal = float(np.linalg.norm(direction))
        else:
            origin, direction, focal = p, np.array(tuple(self.view.getViewDirection())), None
        reach = REACH * ratio
        spot = nearest(self.points, origin, direction, pixel, reach, focal)
        self.near = None                            # (位置, 点の名前, 交点か)
        if spot is not None:
            self.near = tuple(float(c) for c in self.points[spot[0]]), self.names.get(spot[0], ""), False
        try:
            cross = self.crossings(lambda q: on_screen(q, origin, direction, side, up, focal), reach)
            hit = nearest(np.array(cross, dtype=float).reshape(-1, 3), origin, direction, pixel, reach, focal)
            if hit is not None and (spot is None or hit[1] < spot[1] - 1.5):        # 同じくらい近ければ、点や線の端
                self.near = tuple(round(c, 7) for c in cross[hit[0]]), "", True
        except Exception as e:                      # 交点が求められなくても、点は選べるようにする
            self._report(e)
        if self.near != self.last:
            self.last = None
        try:
            self._mark(origin, side, up, ratio, focal)
        except Exception as e:                      # 印を描けなくても、点は選べるようにする
            self._report(e)

    def _mark(self, origin, side, up, ratio, focal):
        """選ばれる点に印を描き、カーソルの横に座標を出す"""
        if self.near is None:
            self.group.whichChild = -1
            if self.tip is not None:
                self.tip.hide()
            return
        place, name, cross = self.near
        spot = np.array(place)
        size = RING * ratio
        if focal is not None:
            size *= float(np.linalg.norm(spot - origin)) / focal
        ring = [spot + (side * math.cos(a) + up * math.sin(a)) * size for a in np.linspace(0, 2 * math.pi, 25)]
        a, b = (side + up, side - up) if cross else (side, up)                  # 交点は×、ほかの点は＋
        dot = [spot - a * size, spot + a * size, spot - b * size, spot + b * size]
        self.spots.point.setValues(0, 29, [tuple(float(v) for v in q) for q in ring + dot])
        self.lines.numVertices.setValues(0, 3, [25, 2, 2])
        self.group.whichChild = -3
        if self.tip is None:
            self.tip = QtWidgets.QLabel(None, QtCore.Qt.ToolTip)
            self.tip.setAttribute(QtCore.Qt.WA_ShowWithoutActivating)
            self.tip.setStyleSheet("background: #fff8dc; color: #202020; border: 1px solid #888; padding: 3px; font-size: 13px;")
        text = self.text(FreeCAD.Vector(*place), name)
        if cross:
            text += _t("（交点）", " (intersection)")
        self.tip.setText(text)
        self.tip.adjustSize()
        self.tip.move(QtGui.QCursor.pos() + QtCore.QPoint(22, 20))
        self.tip.show()

    def _moved(self, call):
        try:
            if self.view is not None:
                self._find(*call.getEvent().getPosition().getValue())
        except Exception as e:                      # 画面からの呼び出しで失敗しても、FreeCAD を道連れにしない
            self.near = None
            self._report(e)

    def _report(self, e):
        """マウスを動かすたびに同じ文が出ないように、1回だけ知らせる"""
        if str(e) != self.trouble:
            self.trouble = str(e)
            FreeCAD.Console.PrintWarning(f"PointSnap: {e}\n")

    def _pressed(self, call):
        from pivy import coin
        event = call.getEvent()
        if self.view is None or event.getButton() != coin.SoMouseButtonEvent.BUTTON1:
            return
        if event.getState() != coin.SoMouseButtonEvent.DOWN:
            if self.held:                           # 押したときに受け取ったので、離したときも選択をさせない
                self.held = False
                call.setHandled()
            return
        self._moved(call)
        self.held = self.near is not None
        if not self.held:
            return                                  # 近くに点がない。ふつうの選択にまかせる
        call.setHandled()
        if self.near == self.last:                  # 同じ点を続けて押した（ダブルクリックなど）
            return
        self.last = self.near
        point, name = FreeCAD.Vector(*self.near[0]), self.near[1]
        QtCore.QTimer.singleShot(0, lambda: self.taken(point, name))            # 画面の処理が終わってから動かす

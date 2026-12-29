# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ExportJWW.py
"""作った物を Jw_cad の図面（.jww）にする。立体は、上・正面・右から見た図にする"""
import math
import os

import FreeCAD
import FreeCADGui
import numpy as np
import Part

import Core.JwwFile as JwwFile
import Core.Progress as Progress
import Core.Silhouette as Silhouette
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Tool.Convert.ExportVR import _mesh_of, _place_of, collect, file_name

SCALES = (0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 30, 50, 100, 200, 250, 300, 500, 600, 1000, 2000, 2500, 5000, 10000)
SOLID, DASHED = 1, 2
LINE_STYLES = {"Solid": 1, "Dashed": 3, "Dotted": 2, "Dashdot": 5}
EXACT = ("Plane", "Cylinder", "Cone", "Sphere", "Toroid")       # FreeCAD の投影で、輪郭が正確に出る面
# 見る向き: 画面の右, 画面の上, 手前（FreeCAD の向き）
VIEWS = {"top": ((1, 0, 0), (0, 1, 0), (0, 0, 1)), "front": ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
         "right": ((0, 1, 0), (0, 0, 1), (1, 0, 0))}


def _t(ja, en):
    return en if get_language() == "English" else ja


# ---------------------------------------------------------------- 図形を取り出す
def edge_figures(edge, gap):
    """線を [("line", 座標), ("arc", 7つの数), ("curve", 点の並び)] にする（z は無視）"""
    ends = [(v.Point.x, v.Point.y) for v in edge.Vertexes]
    curve = edge.Curve
    first, last = edge.ParameterRange
    if isinstance(curve, (Part.Circle, Part.Ellipse)) and abs(abs(curve.Axis.z) - 1) < 1e-9:
        circle = isinstance(curve, Part.Circle)
        big = curve.Radius if circle else curve.MajorRadius
        small = big if circle else curve.MinorRadius
        sweep = min(last - first, 2 * math.pi)
        x, y = curve.Center.x, curve.Center.y
        if circle:                                  # 向きの基準によらないよう、端の点から角度を求める
            full = sweep >= 2 * math.pi - 1e-9
            p = edge.valueAt(first if curve.Axis.z > 0 else last)
            return [("arc", (x, y, big, small, 0.0, 0.0 if full else math.atan2(p.y - y, p.x - x), sweep))]
        turn = math.atan2(curve.XAxis.y, curve.XAxis.x)
        return [("arc", (x, y, big, small, turn, first if curve.Axis.z > 0 else -last, sweep))]
    if len(ends) == 2 and abs(math.dist(*ends) - edge.Length) <= max(edge.Length, 1e-9) * 1e-7:
        return [("line", ends[0] + ends[1])]
    points = [(p.x, p.y) for p in edge.discretize(Deflection=gap)]
    flat = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
    if len(points) > 2 and abs(math.dist(points[0], points[-1]) - flat) <= max(flat, 1e-9) * 1e-9:
        return [("line", points[0] + points[-1])]   # 横から見て、まっすぐに見える線
    return [("curve", points)]


def turned(shape, view):
    """view の向きから見たときに、画面が XY 平面になるように回す"""
    right, up, near = VIEWS[view]
    m = FreeCAD.Matrix(*right, 0, *up, 0, *near, 0, 0, 0, 0, 1)
    out = shape.copy()
    out.Placement = FreeCAD.Placement(m).multiply(shape.Placement)
    return out


def _clean(figures):
    """長さのない線と、ぴったり重なった線を除く"""
    seen, out = set(), []
    for fig in figures:
        kind, v = fig[0], fig[1]
        if kind == "line":
            if math.dist(v[:2], v[2:]) < 1e-6:
                continue
            key = tuple(sorted((tuple(round(c, 4) + 0.0 for c in v[:2]), tuple(round(c, 4) + 0.0 for c in v[2:]))))
        elif kind == "arc":
            if v[2] < 1e-6 or v[3] < 1e-6 or v[6] < 1e-9:
                continue
            key = tuple(round(c, 4) + 0.0 for c in v)
        elif kind == "curve":
            key = tuple((round(x, 4) + 0.0, round(y, 4) + 0.0) for x, y in v)
            key = min(key, key[::-1])
        else:
            key = v
        if (kind, key) not in seen:
            seen.add((kind, key))
            out.append(fig)
    return out


def _pen(obj):
    color = tuple(getattr(getattr(obj, "ViewObject", None), "LineColor", None) or (0, 0, 0))[:3]
    return JwwFile.nearest_pen([c * 255 for c in color])


def _is_exact(shape):
    try:
        return all(type(f.Surface).__name__.split(".")[-1] in EXACT for f in shape.Faces)
    except Exception:
        return False


def face_triangles(face, gap):
    """面を三角形にする。戻り値: (角の位置, 角での面の向き)。どちらも (三角形, 3, 3)"""
    nodes, facets = face.tessellate(gap)
    if not facets:
        return np.zeros((0, 3, 3)), np.zeros((0, 3, 3))
    points, facets = np.array([(p.x, p.y, p.z) for p in nodes], dtype=float), np.array(facets, dtype=np.int64)
    normals = None
    try:                                            # 曲面の本当の向きを使うと、輪郭がなめらかになる
        uv = face.getUVNodes()
        if len(uv) == len(nodes) and all(
                (face.valueAt(*uv[i]) - nodes[i]).Length < gap for i in range(0, len(uv), max(len(uv) // 8, 1))):
            normals = np.array([tuple(face.normalAt(*p)) for p in uv], dtype=float)[facets]
            if not np.isfinite(normals).all() or (np.linalg.norm(normals, axis=-1) < 0.5).any():
                normals = None
    except Exception:
        normals = None
    return points[facets], Silhouette.smooth_normals(points, facets) if normals is None else normals


class Source:
    """選んだ物。立体・面は見える線に、線だけの物はそのままの線にする"""

    def __init__(self, objects, texts):
        self.solids, self.wires, self.meshes, self.texts = [], [], [], []
        self.triangles = None
        for obj in objects:
            if getattr(obj, "Mesh", None) is not None:
                mesh, place = _mesh_of(obj)
                nodes, facets = mesh.Topology
                self.meshes.append((np.array([tuple(place.multVec(p)) for p in nodes], dtype=float),
                                    np.array(facets, dtype=np.int64)))
                continue
            shape = obj.Shape.copy()
            shape.Placement = _place_of(obj)
            if shape.Faces and shape.BoundBox.ZLength > 1e-6:
                self.solids.append(shape)
            else:
                self.wires.append((obj, shape))
        for obj in texts:
            place = _place_of(obj)
            view = getattr(obj, "ViewObject", None)
            size = getattr(view, "FontSize", 0)
            size = float(getattr(size, "Value", size) or 0) * float(getattr(view, "ScaleMultiplier", 1) or 1)
            x = place.Rotation.multVec(FreeCAD.Vector(1, 0, 0))
            self.texts.append((obj, place.Base, math.degrees(math.atan2(x.y, x.x)), size or 3.0, list(obj.Text)))

        # 自由な曲面やメッシュがあるときは、FreeCAD の投影では輪郭が抜けるので、自分で計算する
        self.exact = not self.meshes and all(_is_exact(s) for s in self.solids)

    def size(self):
        """全体の大きさの目安"""
        found = [s.BoundBox.DiagonalLength for s in self.solids] + [s.BoundBox.DiagonalLength for _, s in self.wires]
        found += [float(np.linalg.norm(np.ptp(p, axis=0))) for p, _ in self.meshes]
        return max(found + [1e-3])

    def _silhouette(self, view, hidden):
        if self.triangles is None:
            gap, found = self.size() / 1500.0, []
            for shape in self.solids:
                shape.tessellate(gap)               # 先に全体を分けると、面どうしの境目がそろう
                found += [face_triangles(f, gap) for f in shape.Faces]
            found += [(p[t], Silhouette.smooth_normals(p, t)) for p, t in self.meshes]
            self.triangles = [np.concatenate([f[i] for f in found]) for i in (0, 1)]
        turn = np.array(VIEWS[view], dtype=float).T
        seen, unseen = Silhouette.draw(self.triangles[0] @ turn, self.triangles[1] @ turn, hidden)
        out = []
        for lines, name, pen, line in ((seen, _t("外形線", "Outline"), 2, SOLID),
                                       (unseen, _t("かくれ線", "Hidden"), 1, DASHED)):
            for points in lines:
                p = [tuple(q) for q in points.tolist()]
                out.append(("line", p[0] + p[1], name, pen, line) if len(p) == 2 else ("curve", p, name, pen, line))
        return out

    def look(self, view, hidden, gap):
        """1方向から見た図形: [(種類, 中身, レイヤの名前, 線色, 線種), ...]"""
        out = []
        if (self.solids or self.meshes) and not self.exact:
            out += self._silhouette(view, hidden)
        elif self.solids:
            import TechDraw
            shape = Part.makeCompound([turned(s, view) for s in self.solids])
            groups = TechDraw.projectEx(shape, FreeCAD.Vector(0, 0, 1))
            seen = [e for i in (0, 3) for e in groups[i].Edges]
            unseen = [e for i in (5, 8) for e in groups[i].Edges] if hidden else []
            for edges, name, pen, line in ((seen, _t("外形線", "Outline"), 2, SOLID),
                                           (unseen, _t("かくれ線", "Hidden"), 1, DASHED)):
                for edge in edges:
                    out += [(k, v, name, pen, line) for k, v in edge_figures(edge, gap)]
        for obj, shape in self.wires:
            style = str(getattr(getattr(obj, "ViewObject", None), "DrawStyle", "Solid"))
            pen, line, flat = _pen(obj), LINE_STYLES.get(style, SOLID), turned(shape, view)
            edges = flat.Edges
            for edge in edges:
                out += [(k, v, _layer_name(obj), pen, line) for k, v in edge_figures(edge, gap)]
            if not edges:
                out += [("point", (v.Point.x, v.Point.y), _layer_name(obj), pen, line) for v in flat.Vertexes]
        if view == "top":
            for obj, base, turn, size, lines in self.texts:
                a = math.radians(turn)
                for n, text in enumerate(lines):
                    if text.strip():
                        out.append(("text", (base.x + n * size * 1.4 * math.sin(a), base.y - n * size * 1.4 * math.cos(a),
                                             text, size, turn), _layer_name(obj), 2, SOLID))
        return _clean(out)


def _layer_name(obj):
    """読み込んだ図面なら元のレイヤの名前、そうでなければ物の名前"""
    parent = obj
    for _ in range(4):
        parent = next((p for p in getattr(parent, "InList", []) if getattr(p, "Group", None) is not None), None)
        if parent is None:
            break
        if parent.Name.startswith("Layer"):
            return parent.Label
    return obj.Label


def bounds(figures):
    xs, ys = [], []
    for kind, v, *_ in figures:
        points = ([v[:2], v[2:]] if kind == "line" else JwwFile.arc_points(v, 0.2) if kind == "arc"
                  else v if kind == "curve" else [v[:2]])
        xs += [p[0] for p in points]
        ys += [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def moved(figure, dx, dy, k=1.0):
    """ずらしてから k 倍する"""
    kind, v = figure[0], figure[1]
    if kind == "line":
        v = ((v[0] + dx) * k, (v[1] + dy) * k, (v[2] + dx) * k, (v[3] + dy) * k)
    elif kind == "arc":
        v = ((v[0] + dx) * k, (v[1] + dy) * k, v[2] * k, v[3] * k) + tuple(v[4:])
    elif kind == "curve":
        v = [((x + dx) * k, (y + dy) * k) for x, y in v]
    elif kind == "text":
        v = ((v[0] + dx) * k, (v[1] + dy) * k, v[2], v[3] * k, v[4])
    else:
        v = ((v[0] + dx) * k, (v[1] + dy) * k)
    return (kind, v) + tuple(figure[2:])


def arrange(source, way, hidden, gap):
    """way: "top" / "front" / "right" / "three"（三面図、第三角法）"""
    if way != "three":
        return source.look(way, hidden, gap)
    top, front, right = (source.look(v, hidden, gap) for v in ("top", "front", "right"))
    a, b, c = bounds(top), bounds(front), bounds(right)
    if not (a and b and c):
        return top + front + right
    space = 0.2 * max(a[2] - a[0], a[3] - a[1], b[3] - b[1])
    up, side = b[3] + space - a[1], b[2] + space - c[0]     # 平面図は正面図の上、右側面図は右に置く
    return front + [moved(f, 0, up) for f in top] + [moved(f, side, 0) for f in right]


def ratio(scale):
    return f"1/{scale:g}" if scale >= 1 else f"{1 / scale:g}/1"


def write_file(path, figures, paper, scale, unit=1.0, keep=False, memo=""):
    """figures は FreeCAD の mm。unit は図面の単位の倍率、keep なら座標を変えない。戻り値: 図形の数"""
    k = unit / scale
    if keep:
        wide = JwwFile.PAPERS[paper][1]
        figures = [moved(f, 0, 0, k) for f in figures]
        figures = [moved(f, -wide / 2.0, -wide / 2.0 / math.sqrt(2.0)) for f in figures]
    else:
        x0, y0, x1, y1 = bounds(figures)
        figures = [moved(f, -(x0 + x1) / 2, -(y0 + y1) / 2, k) for f in figures]
    w = JwwFile.Writer(paper, scale, memo)
    layers = {}
    for _, _, name, _, _ in figures:                # レイヤは16枚まで。それより多いときは、最後の1枚にまとめる
        layers.setdefault(name, min(len(layers), 15))
    for name, number in layers.items():
        if number < 15 or len(layers) <= 16:
            w.name_layer(number, name)
        else:
            w.name_layer(15, _t("その他", "Others"))
    for kind, v, name, pen, line in figures:
        style = {"layer": layers[name], "pen": pen}
        if kind == "line":
            w.line(*v, line=line, **style)
        elif kind == "arc":
            w.arc(*v, line=line, **style)
        elif kind == "curve":
            curve = w.curve()
            for a, b in zip(v, v[1:]):
                w.line(*a, *b, line=line, curve=curve, **style)
        elif kind == "text":
            w.text(v[0], v[1], v[2], v[3], v[4], **style)
        else:
            w.point(*v, **style)
    data = w.write()
    with open(path, "wb") as f:
        f.write(data)
    return len(w.items)


def find_texts(objects):
    found, seen = [], set()

    def _add(obj, depth=0):
        if obj is None or obj.Name in seen or depth > 10:
            return
        seen.add(obj.Name)
        if depth and not getattr(getattr(obj, "ViewObject", None), "Visibility", True):
            return
        for child in getattr(obj, "Group", None) or []:
            _add(child, depth + 1)
        text = getattr(obj, "Text", None)
        if isinstance(text, (list, tuple)) and text and hasattr(obj, "Placement"):
            found.append(obj)

    for obj in objects:
        _add(obj)
    return found


# ---------------------------------------------------------------- 画面
class ExportJWWDialog(TranslatedDialog):
    def __init__(self, source, parent=None):
        super(ExportJWWDialog, self).__init__(parent)
        self.source, self.cache, self.figures = source, {}, []
        self.setWindowTitle(_t("Jw_cadに書き出す", "Export to Jw_cad"))
        self.resize(820, 520)
        columns = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QVBoxLayout()
        columns.addLayout(left, 1)
        form = QtWidgets.QFormLayout()
        left.addLayout(form)

        def _combo(label, items, current=0):
            box = QtWidgets.QComboBox()
            box.addItems(items)
            box.setCurrentIndex(current)
            box.currentIndexChanged.connect(self.refresh)
            form.addRow(label, box)
            return box

        self.views = ("top", "front", "right", "three")
        self.combo_view = _combo(_t("図:", "View:"), [
            _t("平面図（上から）", "Plan (from above)"), _t("正面図", "Front"), _t("右側面図", "Right side"),
            _t("三面図", "Three views")], 3 if source.solids or source.meshes else 0)
        self.papers = (4, 3, 2, 1, 0)
        self.combo_paper = _combo(_t("用紙:", "Paper:"), [JwwFile.PAPERS[p][0] for p in self.papers], 1)
        self.combo_scale = _combo(_t("縮尺:", "Scale:"), [_t("自動（用紙に収まる大きさ）", "Automatic (fits the paper)")]
                                  + [ratio(s) for s in SCALES])
        self.units = (1.0, 1000.0)
        self.combo_unit = _combo(_t("単位:", "Unit:"), [
            _t("FreeCADの寸法のまま", "FreeCAD dimensions"), _t("1 mm を 1 m とする", "Treat 1 mm as 1 m")])
        self.combo_place = _combo(_t("置き方:", "Position:"), [
            _t("用紙の中央に置く", "Center on the paper"),
            _t("座標を変えない（用紙の左下が原点）", "Keep coordinates (origin at the lower left)")])
        self.chk_hidden = QtWidgets.QCheckBox(_t("かくれ線も描く（点線）", "Draw hidden lines (dashed)"))
        self.chk_hidden.setChecked(not source.meshes)       # 細かいメッシュでは、線が多くなりすぎる
        self.chk_hidden.setEnabled(bool(source.solids or source.meshes))
        self.chk_hidden.toggled.connect(self.refresh)
        left.addWidget(self.chk_hidden)
        self.lbl_info = QtWidgets.QLabel()
        self.lbl_info.setWordWrap(True)
        left.addWidget(self.lbl_info)
        left.addStretch(1)
        self.btn_ok = QtWidgets.QPushButton(_t("保存先を選んで書き出す", "Choose a file and export"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        left.addWidget(self.btn_ok)
        left.addWidget(btn_cancel)
        self.view = QtWidgets.QLabel()
        self.view.setMinimumSize(460, 340)
        columns.addWidget(self.view, 1)
        self.refresh()

    def paper(self):
        return self.papers[self.combo_paper.currentIndex()]

    def unit(self):
        return self.units[self.combo_unit.currentIndex()]

    def keep(self):
        return self.combo_place.currentIndex() == 1

    def scale(self):
        number = self.combo_scale.currentIndex()
        if number:
            return SCALES[number - 1]
        _, wide, high = JwwFile.PAPERS[self.paper()]
        x0, y0, x1, y1 = bounds(self.figures)
        u = self.unit()
        need = max((x1 - x0) * u / (wide * 0.9), (y1 - y0) * u / (high * 0.9))
        return next((s for s in SCALES if s >= need), SCALES[-1])

    def refresh(self, *_args):
        key = (self.views[self.combo_view.currentIndex()], self.chk_hidden.isChecked())
        notes = []
        if key not in self.cache:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                self.cache[key] = arrange(self.source, key[0], key[1], self.source.size() / 20000.0)
            except Exception as e:
                FreeCAD.Console.PrintError(f"ExportJWW: {e}\n")
                self.cache[key] = []
                notes.append(str(e))
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        self.figures = self.cache[key]
        if not self.figures or bounds(self.figures) is None:
            self.lbl_info.setText(_t("この向きでは、図にできる線がありません。", "There is nothing to draw in this view.")
                                  + "<br>" + "<br>".join(notes))
            self.btn_ok.setEnabled(False)
            return
        self.btn_ok.setEnabled(True)
        scale, (name, wide, high) = self.scale(), JwwFile.PAPERS[self.paper()]
        x0, y0, x1, y1 = bounds(self.figures)
        k = self.unit() / scale
        lines = [_t(f"<b>{name}　縮尺 {ratio(scale)}</b>", f"<b>{name}   Scale {ratio(scale)}</b>"),
                 _t(f"用紙の上の大きさ: {(x1 - x0) * k:.1f} × {(y1 - y0) * k:.1f} mm",
                    f"Size on paper: {(x1 - x0) * k:.1f} x {(y1 - y0) * k:.1f} mm"),
                 _t(f"図形の数: {len(self.figures):,}", f"Figures: {len(self.figures):,}")]
        base = wide / math.sqrt(2.0)
        out = (x0 * k < -0.01 or y0 * k < -0.01 or x1 * k > wide + 0.01 or y1 * k > base + 0.01) if self.keep() else (
            (x1 - x0) * k > wide or (y1 - y0) * k > high)
        if out:
            notes.append(_t("用紙からはみ出します（図形は消えません）。", "It does not fit on the paper (nothing is lost)."))
        if not self.source.exact:
            lines.append(_t("曲面があるので、円なども短い線をつないで描きます。",
                            "Because of the free-form surfaces, circles are drawn as short lines."))
        self.lbl_info.setText("<br>".join(lines + [f"<span style='color:#b34700;'>{x}</span>" for x in notes]))
        self.draw(k, wide, high)

    def draw(self, k, wide, high):
        w, h = 460, 340
        z = min((w - 20) / wide, (h - 20) / high)
        x0, y0, x1, y1 = bounds(self.figures)
        cx, cy = (wide / 2.0 / k, wide / 2.0 / math.sqrt(2.0) / k) if self.keep() else ((x0 + x1) / 2, (y0 + y1) / 2)

        def _p(p):
            return QtCore.QPointF(w / 2 + (p[0] - cx) * k * z, h / 2 - (p[1] - cy) * k * z)

        image = QtGui.QPixmap(w, h)
        image.fill(QtGui.QColor(205, 210, 218))
        painter = QtGui.QPainter(image)
        try:
            painter.fillRect(QtCore.QRectF((w - wide * z) / 2, (h - high * z) / 2, wide * z, high * z),
                             QtGui.QColor(255, 255, 255))
            for kind, v, _, pen, line in self.figures:
                ink = QtGui.QPen(QtGui.QColor(*JwwFile.PENS[pen]))
                if line != SOLID:
                    ink.setStyle(QtCore.Qt.DashLine)
                painter.setPen(ink)
                points = ([v[:2], v[2:]] if kind == "line" else JwwFile.arc_points(v) if kind == "arc"
                          else v if kind == "curve" else [])
                if points:
                    painter.drawPolyline(QtGui.QPolygonF([_p(p) for p in points]))
                elif kind == "text":
                    a, long = math.radians(v[4]), len(v[2]) * v[3] * 0.7
                    painter.drawLine(_p(v[:2]), _p((v[0] + long * math.cos(a), v[1] + long * math.sin(a))))
                else:
                    painter.drawEllipse(_p(v), 1.5, 1.5)
        finally:
            painter.end()
        self.view.setPixmap(image)


# ---------------------------------------------------------------- コマンド
class Tool_ExportJWW:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "export_jww.png").replace("\\", "/"),
            "MenuText": "Jw_cadに書き出す",
            "ToolTip": "作った物を、用紙と縮尺を選んでJw_cadの図面（.jww）にします。立体は三面図にもできます",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        chosen = FreeCADGui.Selection.getSelection() if doc else []
        source = Source(collect_shapes(chosen), find_texts(chosen))
        if not (source.solids or source.wires or source.meshes or source.texts):
            QtWidgets.QMessageBox.information(None, _t("物を選んでください", "Select an object"), _t(
                "図面にしたい物を選んでから、もう一度押してください。\nモデル一覧で、Ctrlキーを押しながら複数選べます。",
                "Select what you want to draw, then run this tool again.\nHold Ctrl to select several items."))
            return
        dlg = ExportJWWDialog(source, parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted or not dlg.figures:
            return
        title = chosen[0].Label if len(chosen) == 1 else doc.Label
        start = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~")
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            None, _t("保存するファイル", "Save as"), os.path.join(start, file_name(title) + ".jww"), "Jw_cad (*.jww)")
        if not path:
            return
        if not path.lower().endswith(".jww"):
            path += ".jww"
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("Jw_cadに書き出す", "Export to Jw_cad"),
                          initial_text=_t("書き出しています...", "Exporting..."))
                scale = dlg.scale()
                write_file(path, dlg.figures, dlg.paper(), scale, dlg.unit(), dlg.keep(), "FreeCAD / Click Factory")
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportJWW: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"書き出せませんでした。\n{e}", f"Could not export.\n{e}"))
            return
        QtWidgets.QMessageBox.information(None, _t("書き出しました", "Exported"), _t(
            f"{path}\n\n{JwwFile.PAPERS[dlg.paper()][0]}　縮尺 {ratio(scale)}",
            f"{path}\n\n{JwwFile.PAPERS[dlg.paper()][0]}   Scale {ratio(scale)}"))


def collect_shapes(objects):
    """形のある物の一覧。線だけの物も含める（入れ物の中で隠してある物は除く）"""
    found, seen = [], {o.Name for o in collect(objects)}

    def _add(obj, chosen, depth=0):
        if obj is None or depth > 10:
            return
        view = getattr(obj, "ViewObject", None)
        if not chosen and view is not None and not getattr(view, "Visibility", True):
            return
        children = getattr(obj, "Group", None)
        if children is not None and not getattr(obj, "TypeId", "").startswith("PartDesign::Body"):
            for child in children:
                _add(child, False, depth + 1)
            return
        shape = getattr(obj, "Shape", None)
        if obj not in found and (obj.Name in seen or (
                shape is not None and not shape.isNull() and (shape.Edges or shape.Vertexes))):
            found.append(obj)

    for obj in objects:
        _add(obj, True)
    return found


FreeCADGui.addCommand("Ring_ExportJWW", Tool_ExportJWW())

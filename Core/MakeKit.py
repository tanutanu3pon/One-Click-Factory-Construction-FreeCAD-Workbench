# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/MakeKit.py
"""ものづくりの道具に共通の部品: 画面の土台・文字の立体・作成と取り消し"""
import math
import os

import FreeCAD
import FreeCADGui
import Part

import Core.Progress as Progress
from Core.Controller import TranslatedDialog, resolve_icon_path
from Core.Language import tr as t
from Core.Parts import begin_parts, bundle_parts
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Tidy import rough, tidy

NOTE = "#b34700"


def memory():
    return FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/ClickFactory")


def icon(caller, name):
    return resolve_icon_path(caller, name)


# ---------------------------------------------------------------- 画面の土台
class KitDialog(TranslatedDialog):
    """左に入力、右に下絵と案内。値が変わるたびに status() と paint() を呼ぶ"""

    PICTURE = (400, 330)

    def __init__(self, title, parent=None):
        super(KitDialog, self).__init__(parent)
        self.setWindowTitle(title)
        self._ready, self._good = False, False
        columns = QtWidgets.QHBoxLayout(self)
        left = self.left = QtWidgets.QVBoxLayout()
        self.tabs = None
        columns.addLayout(left, 3)
        self.form = QtWidgets.QFormLayout()
        left.addLayout(self.form)
        left.addStretch(1)
        right = QtWidgets.QVBoxLayout()
        columns.addLayout(right, 2)
        self.picture = QtWidgets.QLabel()
        self.picture.setFixedSize(*self.PICTURE)
        self.picture.setStyleSheet("background-color: white; border: 1px solid #aaaaaa;")
        right.addWidget(self.picture)
        self.lbl_status = QtWidgets.QLabel()
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setMaximumWidth(self.PICTURE[0])
        right.addWidget(self.lbl_status)
        right.addStretch(1)
        self.btn_make = QtWidgets.QPushButton(t("立体にする", "Create 3D model"))
        self.btn_make.setStyleSheet("background-color: #007ACC; color: white; font-weight: bold; padding: 10px;")
        self.btn_make.clicked.connect(self.accept)
        right.addWidget(self.btn_make)
        btn_close = QtWidgets.QPushButton(t("閉じる", "Close"))
        btn_close.clicked.connect(self.reject)
        right.addWidget(btn_close)

    def page(self, text):
        """入力欄が多いとき、見出しの付いたページに分ける。次の入力欄から、このページに入る"""
        if self.tabs is None:
            self.tabs = QtWidgets.QTabWidget()
            self.left.insertWidget(0, self.tabs)
        page = QtWidgets.QWidget()
        self.form = QtWidgets.QFormLayout(page)
        self.tabs.addTab(page, text)

    # -------- 入力欄
    def spin(self, label, value, low, high, step=1.0, unit=" mm", decimals=1):
        box = QtWidgets.QDoubleSpinBox()
        box.setDecimals(decimals)
        box.setRange(low, high)
        box.setSingleStep(step)
        box.setValue(value)
        box.setSuffix(unit)
        box.valueChanged.connect(self.refresh)
        self.form.addRow(label, box)
        return box

    def whole(self, label, value, low, high, unit=""):
        box = QtWidgets.QSpinBox()
        box.setRange(low, high)
        box.setValue(value)
        box.setSuffix(unit)
        box.valueChanged.connect(self.refresh)
        self.form.addRow(label, box)
        return box

    def combo(self, label, items, current=0):
        box = QtWidgets.QComboBox()
        box.addItems(list(items))
        box.setCurrentIndex(current)
        box.currentIndexChanged.connect(self.refresh)
        self.form.addRow(label, box)
        return box

    def check(self, label, on=False):
        box = QtWidgets.QCheckBox(label)
        box.setChecked(on)
        box.toggled.connect(self.refresh)
        self.form.addRow(box)
        return box

    def line(self, label, hint="", value="", limit=40):
        box = QtWidgets.QLineEdit()
        box.setMaxLength(limit)
        box.setText(value)
        box.setPlaceholderText(hint)
        box.textChanged.connect(self.refresh)
        self.form.addRow(label, box)
        return box

    def heading(self, text):
        self.form.addRow(QtWidgets.QLabel(f"<b>{text}</b>"))

    def button(self, text, work):
        box = QtWidgets.QPushButton(text)
        box.clicked.connect(lambda *_: work())
        self.form.addRow(box)
        return box

    # -------- 道具ごとに書く所
    def status(self):
        """(案内の行の一覧, 注意の行の一覧, 作れるか)"""
        return [], [], True

    def paint(self, painter, width, height):
        """下絵を描く"""

    def start(self):
        self._ready = True
        self.refresh()

    def refresh(self, *_args):
        if not self._ready:
            return
        lines, notes, good = self.status()
        self.lbl_status.setText("<br>".join(list(lines) + [f"<span style='color:{NOTE};'>{n}</span>" for n in notes]))
        self._good = bool(good)
        self.btn_make.setEnabled(self._good)
        image = QtGui.QPixmap(*self.PICTURE)
        image.fill(QtGui.QColor(255, 255, 255))
        painter = QtGui.QPainter(image)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            self.paint(painter, *self.PICTURE)
        except Exception as e:                      # 下絵が描けなくても、作成はできるようにする
            FreeCAD.Console.PrintLog(f"MakeKit: {e}\n")
        finally:
            painter.end()
        self.picture.setPixmap(image)

    def accept(self):
        if self._good:                              # 作れない寸法のときは、Enter を押しても進まない
            super(KitDialog, self).accept()

    def run(self):
        call = getattr(self, "exec", None) or self.exec_
        return call() == QtWidgets.QDialog.Accepted


def fit(points, width, height, margin=18):
    """点が枠に収まるように、図面の座標から画面の座標への関数を作る。戻り値: (関数, 倍率)"""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    k = min((width - 2 * margin) / max(max(xs) - min(xs), 1e-6), (height - 2 * margin) / max(max(ys) - min(ys), 1e-6))
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return (lambda p: QtCore.QPointF(width / 2 + (p[0] - cx) * k, height / 2 - (p[1] - cy) * k)), k


def polygon(painter, place, points, fill=None, line=(40, 50, 65)):
    painter.setPen(QtGui.QPen(QtGui.QColor(*line)) if line else QtCore.Qt.NoPen)
    painter.setBrush(QtGui.QBrush(QtGui.QColor(*fill)) if fill else QtCore.Qt.NoBrush)
    painter.drawPolygon(QtGui.QPolygonF([place(p) for p in points]))


def polyline(painter, place, points, color=(40, 50, 65), width=1):
    """下絵に、開いた線を描く"""
    pen = QtGui.QPen(QtGui.QColor(*color))
    pen.setWidth(width)
    painter.setPen(pen)
    painter.drawPolyline(QtGui.QPolygonF([place(p) for p in points]))


def words(painter, place, k, x, y, wide, high, text, color=(40, 50, 65), left=False):
    """下絵に文字を書く。幅 wide・高さ high に収め、まん中（left なら左端）を (x, y) に合わせる"""
    size = min(high, wide / max(sum(1.0 if ord(c) > 255 else 0.6 for c in text), 1.0)) * k
    font = painter.font()
    font.setPixelSize(max(4, int(size)))
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QtGui.QPen(QtGui.QColor(*color)))
    q, w = place((x, y)), wide * k + 20
    spot = QtCore.QRectF(q.x() if left else q.x() - w / 2, q.y() - size, w, 2 * size)
    painter.drawText(spot, (QtCore.Qt.AlignLeft if left else QtCore.Qt.AlignHCenter) | QtCore.Qt.AlignVCenter, text)


# ---------------------------------------------------------------- 形の部品
def vec(x, y, z=0.0):
    return FreeCAD.Vector(x, y, z)


def make_face(path):
    """輪郭から面を作る。path は [("line", 終わりの点), ("arc", 途中の点, 終わりの点), ...]、最初の1つは始まりの点"""
    edges, now = [], vec(*path[0][-1])
    for p in path[1:] + path[:1]:
        then = vec(*p[-1])
        if (then - now).Length < 1e-7:
            continue
        if p[0] == "arc":
            edges.append(Part.Arc(now, vec(*p[1]), then).toShape())
        else:
            edges.append(Part.makeLine(now, then))
        now = then
    return Part.Face(Part.Wire(edges))


def make_arc(a, b, c, steps=12):
    """3つの点を通る円弧の、始まりを除いた点の並び（下絵用）"""
    arc = Part.Arc(vec(*a), vec(*b), vec(*c)).toShape()
    points = [(q.x, q.y) for q in arc.discretize(Number=steps + 1)]
    if math.dist(points[0], a) > math.dist(points[-1], a):
        points.reverse()
    return points[1:]


def slab(x, y, wide, deep, thick, radius):
    """角の丸い板。左下が (x, y)、下の面が z=0。thick が 0 なら面だけ"""
    r = min(radius, wide / 2 - 0.1, deep / 2 - 0.1)
    c = r * (1 - math.sqrt(0.5))
    x1, y1 = x + wide, y + deep
    path = [("line", (x + r, y)), ("line", (x1 - r, y)), ("arc", (x1 - c, y + c), (x1, y + r)), ("line", (x1, y1 - r)),
            ("arc", (x1 - c, y1 - c), (x1 - r, y1)), ("line", (x + r, y1)), ("arc", (x + c, y1 - c), (x, y1 - r)),
            ("line", (x, y + r)), ("arc", (x + c, y + c), (x + r, y))]
    face = make_face(path)
    return face.extrude(vec(0, 0, thick)) if thick else face


def rounded(cx, cy, wide, deep, radius, z=0.0):
    """角の丸い四角の輪郭（ロフト用）。中心が (cx, cy)、高さが z"""
    face = slab(cx - wide / 2, cy - deep / 2, wide, deep, 0, radius)
    wire = face.OuterWire
    wire.translate(vec(0, 0, z))
    return wire


def stretch(x, y, z):
    """縦・横・高さを、別々の倍率で伸ばす変形（transformGeometry に渡す）"""
    m = FreeCAD.Matrix()
    m.scale(x, y, z)
    return m


def font_path():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "fonts", "M_PLUS_1p", "MPLUS1p-Bold.ttf")


def text_solids(text, wide, high, depth, size=None):
    """幅 wide・高さ high に収まる文字の立体の一覧。文字の中央が原点、厚みは z=0 から depth まで"""
    from Tool.TextStamp.Make3DText import Tool_Make3DText
    text = text.strip()
    if not text:
        return []
    faces, box = Tool_Make3DText()._build_multiline_text_faces(text, font_path(), 10.0, 1.2, 0)
    if not faces or box is None or box.XLength <= 0 or box.YLength <= 0:
        raise ValueError(t(f"「{text}」を立体の文字にできませんでした。", f"\"{text}\" could not be converted."))
    k = min(wide / box.XLength, high / box.YLength)
    if size:
        k = min(k, size / 10.0)
    grow = FreeCAD.Matrix()
    grow.scale(k, k, 1.0)
    return [face.transformGeometry(grow).extrude(vec(0, 0, depth)) for face in faces]


def bore_names():
    """軸の穴の種類（bore_tool の kind と同じ順）"""
    return [t("丸い穴", "Round"), t("Dカット", "D-cut"), t("六角", "Hexagonal")]


def bore_tool(d, kind, high, z=0.0):
    """軸の穴を抜く立体。中心が原点で、z から上へ high。Dカットの平らな面は +x の側、六角の d は二面幅"""
    if kind == 2:
        r = d / math.sqrt(3)
        ring = [vec(r * math.cos(math.radians(60 * i)), r * math.sin(math.radians(60 * i)), z) for i in range(6)]
        return Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, 0, high))
    hole = Part.makeCylinder(d / 2, high, vec(0, 0, z))
    if kind == 1:                                    # 5 mm の軸で、平らな面までが 4.5 mm になる割合
        hole = hole.common(Part.makeBox(d * 0.9, 2 * d, high, vec(-d / 2, -d, z)))
    return hole


def plate(points, high, z=0.0):
    """点の並びを輪郭にした板"""
    ring = [vec(x, y, z) for x, y in points]
    return Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, 0, high))


def ribbon(points, wide):
    """折れ線に幅を付けた、帯の輪郭"""
    left, right = [], []
    for i, (x, y) in enumerate(points):
        (ax, ay), (bx, by) = points[max(i - 1, 0)], points[min(i + 1, len(points) - 1)]
        size = math.hypot(bx - ax, by - ay)
        nx, ny = -(by - ay) / size * wide / 2, (bx - ax) / size * wide / 2
        left.append((x + nx, y + ny))
        right.append((x - nx, y - ny))
    return left + right[::-1]


def band(points, wide, n=8):
    """両端を丸めた、幅のある線の輪郭"""
    half = len(points)
    ring = ribbon(points, wide)
    left, right = ring[:half], ring[half:]           # right は終わりから始まりへ並ぶ

    def _cap(a, b):
        cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        start = math.atan2(a[1] - cy, a[0] - cx)
        return [(cx + wide / 2 * math.cos(start - math.pi * i / n), cy + wide / 2 * math.sin(start - math.pi * i / n)) for i in range(1, n)]
    return left + _cap(left[-1], right[0]) + right + _cap(right[-1], left[0])


def pierced(outer, holes, high, z=0.0):
    """穴のあいた板。切り抜きの計算をしないので、細い穴が多くても崩れない"""
    from Core.TextShape import face_of
    return face_of(list(outer), [list(h) for h in holes], z).extrude(vec(0, 0, high))


def tub(wide, deep, high, wall, floor, radius):
    """上が開いた箱。中心が原点"""
    return slab(-wide / 2, -deep / 2, wide, deep, high, radius).cut(slab(-wide / 2 + wall, -deep / 2 + wall, wide - 2 * wall, deep - 2 * wall, high, max(radius - wall, 0.6)).translated(vec(0, 0, floor)))


def circle(x, y, r, n=32):
    """円の輪郭（絵のための点の並び）"""
    return [(x + r * math.cos(2 * math.pi * i / n), y + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def box(x0, y0, x1, y1):
    """四角の輪郭"""
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def skin_note():
    return t("ふちは紙やすりでなめらかにし、使ったあとは洗って乾かしてください。はだに合わないときは、使うのをやめてください。",
             "Sand the edges smooth, and wash and dry it after use. Stop using it if it irritates your skin.")


def hook_ring(r, wall, open_, high, turn=0.0):
    """棒をはさむ C の形。内側の半径 r、口の開き open_（度）。turn は口の向き（0 = -x）"""
    mid, out, half = r + wall / 2, r + wall, open_ / 2
    disc = Part.makeCylinder(out, high)
    disc.rotate(vec(0, 0, 0), vec(0, 0, 1), turn + 180)                              # 円柱の継ぎ目の線を、切り取る口の中へ向ける
    ends = [math.radians(turn + 180 + a) for a in (-half, half)]
    m = max(2, int(math.ceil(open_ / 15)))
    fan = [(0.0, 0.0)] + [(3 * out * math.cos(a), 3 * out * math.sin(a)) for a in [ends[0] + (ends[1] - ends[0]) * i / m for i in range(m + 1)]]
    tips = [Part.makeCylinder(wall * 0.7, high, vec(mid * math.cos(a), mid * math.sin(a), 0)) for a in ends]
    return carve(join(carve(disc, [plate(fan, high + 2, -1)]), tips), [Part.makeCylinder(r, high + 2, vec(0, 0, -1))])


def bottle_socket(body, neck, pitch, play, z, deep=12.0):
    """ペットボトルの口をねじ込む穴を、body の上（z から上へ deep）に付ける。口は上を向く

    ボトルの口のねじは、外径が約 27.4 mm、山の高さが約 1.2 mm。めねじは、山を1巻き半だけ内側へ出す
    """
    r = (neck + play) / 2
    body = carve(join(body, [Part.makeCylinder(r + 2.6, deep + 0.5, vec(0, 0, z - 0.5))]), [Part.makeCylinder(r, deep + 1, vec(0, 0, z))])
    high, tip, foot = 1.0, 0.16 * pitch, 0.30 * pitch
    rows, n, turns = [], 30, 1.5
    low = z + deep - 1.2 - foot - turns * pitch
    for i in range(n + 1):
        a, f = 2 * math.pi * turns * i / n, min(1.0, i / 4, (n - i) / 4)
        near = r + 0.15 - (high + 0.15) * (0.5 - 0.5 * math.cos(math.pi * f))            # 両端は、壁の中へ消す
        ring = [vec(q * math.cos(a), q * math.sin(a), low + turns * pitch * i / n + h) for q, h in ((near, -tip), (near, tip), (r + 0.8, foot), (r + 0.8, -foot))]
        rows.append(Part.makePolygon(ring + ring[:1]))
    for ruled in (False, True):
        try:
            ridge = Part.makeLoft(rows, True, ruled)
            if ridge.isValid():
                break
        except Exception:
            if ruled:
                raise
    if ridge.Volume < 0:
        ridge.reverse()
    return join(body, [ridge])


def bottle_note():
    return t("ペットボトルの口は、メーカーで少し違います。まず1つ印刷して、ねじ込めるか確かめ、きついときは、すき間を増やしてください。",
             "Bottle necks differ slightly between makers. Print one first and check the fit. If it is tight, increase the clearance.")


def not_medical():
    return t("医療機器ではありません。体に合わないときや痛いときは、使うのをやめてください。治療中の人は、先に医師や作業療法士に相談してください。",
             "This is not a medical device. Stop using it if it hurts or does not suit you. If you are under treatment, ask your doctor or therapist first.")


def skin(rings, want):
    """とじた輪郭（同じ数の点の並び）を順につないだ立体。want は、見積もった体積。大きく違えば、つなぎ方を変える"""
    wires = []
    for ring in rings:
        curve = Part.BSplineCurve()
        curve.interpolate(ring, PeriodicFlag=True)
        wires.append(Part.Wire([curve.toShape()]))
    spare = None
    for ruled in (False, True):
        try:
            made = Part.makeLoft(wires, True, ruled)
            if made.isNull() or not made.Solids:
                continue
            if made.Volume < 0:
                made.reverse()
            if made.isValid() and abs(made.Volume - want) < 0.05 * want:
                return made
            spare = spare or made
        except Exception as e:
            FreeCAD.Console.PrintLog(f"MakeKit: {e}\n")
    if spare is None:
        raise ValueError(t("形をつなげませんでした。寸法を少し変えてみてください。", "The shape could not be created. Try slightly different dimensions."))
    return spare


def check_shape(shape, label):
    """壊れた形を書類に入れないための検査"""
    if shape is None or shape.isNull() or not shape.Solids or shape.Volume <= 1e-6:
        raise ValueError(t(f"{label}の形を作れませんでした。寸法を少し変えてみてください。",
                           f"{label} could not be created. Try slightly different dimensions."))
    if not shape.isValid():
        FreeCAD.Console.PrintWarning(t(f"{label}: 形に小さな乱れがあります。\n", f"{label}: the shape has minor defects.\n"))
    return shape


# 円柱の継ぎ目の線が、ほかの部品とちょうど重なると、合わせる・引く計算が失敗することがある。そのときは、形を変えずに作り方だけを変えてやり直す。
retried = []                                        # やり直した記録（自動点検が読む）: [(fuse か cut, 何番目の作り方か), ...]


def _spun(shape, angle=37.0):
    """丸い棒・円すい・玉なら、自分の軸で回した写し（形は同じで、継ぎ目の向きだけが変わる）。ほかの形はそのまま"""
    faces = shape.Faces
    if len(shape.Solids) != 1 or len(faces) > 3:
        return shape
    for face in faces:
        kind = type(face.Surface).__name__
        if kind in ("Cylinder", "Cone", "Sphere"):
            center = face.Surface.Apex if kind == "Cone" else face.Surface.Center
            made = shape.copy()
            made.rotate(center, face.Surface.Axis, angle)
            return made if abs(made.Volume - shape.Volume) < 1e-6 * abs(shape.Volume) and made.BoundBox.Center.distanceToPoint(shape.BoundBox.Center) < 0.01 else shape
    return shape


def _attempt(base, parts, one, many, fits):
    """parts を base に合わせる（または引く）。one・many は、1つずつ・まとめて行う関数の名前。fits = 体積などの確かめ

    崩れていない形ができるまで、作り方を変えて試す。どれも崩れるときは、fits に合った最初の形を返す。1つもなければ None
    """
    def _steps(body, tools):
        if len(tools) > 60:
            return None
        for tool in tools:
            body = getattr(body, one)(tool)
        return body

    def _mended():
        made = spare.copy()
        made.fix(1e-4, 1e-5, 1e-3)
        return made
    raw = rough(base)                                # 境目の線を消す前の形があれば、それでも試す
    ways = [lambda: getattr(base, many)(parts), lambda: getattr(raw, many)(parts) if raw is not None else None]
    ways += [lambda: getattr(_spun(base), many)([_spun(p, 53.0 + 17.0 * i) for i, p in enumerate(parts)]), lambda: _steps(base, parts), lambda: _steps(_spun(base, 101.0), [_spun(p, 19.0 + 23.0 * i) for i, p in enumerate(parts)]),
             lambda: getattr(base, many)(parts, 1e-4), lambda: _mended() if spare is not None else None]
    spare = None
    for n, way in enumerate(ways):
        try:
            made = way()
            if made is None or not fits(made):
                continue
            if made.isValid():
                if n:
                    retried.append((one, n))
                return made
            spare = spare or made
        except Exception:
            continue
    retried.append((one, "崩れたまま" if spare is not None else "失敗"))
    return spare


def join(base, parts):
    """形を1つにまとめる。境目の線も消す"""
    parts = [p for p in parts if p is not None]
    if not parts:
        return base
    sizes = [abs(p.Volume) for p in [base] + parts]

    def fits(shape):
        return not shape.isNull() and bool(shape.Solids) and max(sizes) * 0.999 < shape.Volume < sum(sizes) * 1.001
    whole = _attempt(base, parts, "fuse", "multiFuse", fits)
    if whole is None:
        raise ValueError(t("部品を1つにまとめる計算がうまくいきませんでした。寸法を少し変えてみてください。", "Joining the parts failed. Try slightly different dimensions."))
    return tidy(whole)


def carve(base, tools, keep=0.0):
    """形から tools を引く。本体が消えるなど、体積がおかしければ、やり方を変えて引き直す。keep は、必ず残るはずの体積の割合

    大きさ（BoundBox）では確かめない。曲面では、同じ形でも測り方で大きめに出ることがあり、正しい形を失敗と間違える
    """
    tools = [p for p in tools if p is not None]
    if not tools:
        return base
    whole = abs(base.Volume)
    least = max(whole - sum(abs(p.Volume) for p in tools), keep * whole, 0.0) - 1e-3 * whole

    def sound(shape):
        return not shape.isNull() and bool(shape.Solids) and max(least, 0.0) < shape.Volume <= whole * 1.001
    made = _attempt(base, tools, "cut", "cut", sound)
    if made is None:
        raise ValueError(t("穴あけの計算がうまくいきませんでした。寸法を少し変えてみてください。",
                           "Cutting the holes failed. Try slightly different dimensions."))
    return made


def soften(shape, edges, radius, chamfer=False):
    """角を丸める（chamfer なら斜めに落とす）。無理なときは、半径を小さくして試し、それでもだめなら元のまま"""
    if not edges or radius <= 0:
        return shape
    for k in (1.0, 0.7, 0.4):
        try:
            made = shape.makeChamfer(radius * k, edges) if chamfer else shape.makeFillet(radius * k, edges)
            if not made.isNull() and made.isValid() and made.Solids and 0 < made.Volume <= shape.Volume * 1.001:
                return made
        except Exception:
            continue
    return shape


# ---------------------------------------------------------------- 作成
def create(title, name, build, checked=False):
    """build(進み具合を伝える関数) が返す [(名前, 表示名, 形, 色), ...] を書類に入れる。取り消しは1回で済む

    checked: 形の検査を build の中で済ませたとき True。同じ形を何千も並べる物は、1つだけ調べればよい

    5つ目に透け具合（0～100）を足してもよい。面のない形（線だけ）は、色を線に付ける
    """
    doc = FreeCAD.ActiveDocument or FreeCAD.newDocument(name)
    doc.openTransaction("Create" + name)
    begin_parts(doc)
    made = []
    try:
        with Progress.ProgressManager() as bar:
            bar.start(title=title, initial_text=t("形を計算しています...", "Calculating the shape..."))
            for part, label, shape, color, *clear in build(lambda done, text="": bar.update(int(done), text) if text else bar.update(int(done))):
                wires = shape is not None and not shape.isNull() and not shape.Faces and bool(shape.Edges)
                if not wires and not checked:
                    check_shape(shape, label)
                obj = doc.addObject("Part::Feature", part)
                obj.Label = label
                obj.Shape = shape
                view = getattr(obj, "ViewObject", None)
                if view is not None:
                    view.ShapeColor = color
                    if wires:
                        view.LineColor = color
                        view.LineWidth = 1.0
                    else:
                        view.DisplayMode = "Shaded"
                    if clear and clear[0]:
                        view.Transparency = clear[0]
                made.append(obj)
            bundle_parts(doc, title)
            del retried[:-50]
            doc.commitTransaction()
            doc.recompute()
            bar.update(100, t("完了しました", "Done"))
    except Exception as e:
        doc.abortTransaction()
        FreeCAD.Console.PrintError(f"{name}: {e}\n")
        QtWidgets.QMessageBox.critical(None, t("エラー", "Error"), t(f"作成できませんでした。\n{e}", f"Could not create it.\n{e}"))
        return None
    gui = FreeCADGui.ActiveDocument
    if gui is not None and hasattr(gui.ActiveView, "fitAll"):
        gui.ActiveView.viewIsometric()
        gui.ActiveView.fitAll()
    return made

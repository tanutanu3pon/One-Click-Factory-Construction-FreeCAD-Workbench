# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeBlockWall.py
"""間知ブロック積みを、線に沿って作る。基礎コンクリート・胴込め・裏込め・天端も作り、数量をExcelに出す

石積み（MakeStoneWall）も、この画面と部品を使う。
"""
import datetime
import os

import FreeCAD
import FreeCADGui
import Part

import Core.Masonry as Masonry
import Core.Prism as Prism
import Core.Progress as Progress
import Core.RoadGeometry as RoadGeometry
import Core.SheetFile as SheetFile
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step
from Tool.Construction.MakeScaffold import line_points, selected_lines

PICTURE = (400, 300)
FRONT = (400, 220)
RED = "#c62828"
SLOPES = (0.3, 0.4, 0.5)
STONE_COLORS = ((0.62, 0.61, 0.58), (0.55, 0.55, 0.54), (0.69, 0.67, 0.62))
COLORS = {"block": (0.76, 0.77, 0.76), "fill": (0.60, 0.61, 0.60), "back": (0.52, 0.54, 0.55), "foot": (0.68, 0.69, 0.67), "gravel": (0.52, 0.47, 0.40),
          "cap": (0.72, 0.73, 0.71), "drain": (0.66, 0.60, 0.50), "pipe": (0.35, 0.38, 0.42)}


def title(stone):
    return _t("石積みを作る", "Stone Masonry Wall") if stone else _t("間知ブロック積みを作る", "Kenchi Block Wall")


def why(e):
    texts = {
        "line": lambda: _t("使える線がありません。", "No usable line was found."),
        "many": lambda: _t("線が細かすぎるか、長すぎます。線を分けてください。", "The line is too long or too detailed. Split it."),
        "sharp": lambda: _t("折れ点や曲がりがきつくて、裏込めや基礎の内側がつぶれます。曲がりをゆるくするか、裏込め材の厚さを小さくするか、線を分けてください。",
                            "A bend is too tight for the backfill or footing. Ease the bend, thin the backfill, or split the line."),
        "low": lambda: _t("高さが足りません。根入れと天端コンクリートの分より、高くしてください。", "Too low for the embedment and the cap."),
        "depth": lambda: _t("控えは 100 mm 以上にしてください。", "The stone depth must be 100 mm or more."),
    }
    return texts[e.reason]() if e.reason in texts else str(e)


def kind_name(v):
    rows = Masonry.STONES if v["stone"] else Masonry.BLOCKS
    return _t(*rows[v["kind"]][:2]) if v["kind"] < len(rows) else _t("自分で決めた寸法", "Custom size")


def fill_name(v):
    return _t("胴込め材（砕石・栗石）", "Core fill (crushed stone)") if v["dry"] else _t("胴込めコンクリート", "Core concrete")


# ---------------------------------------------------------------- 線と割付
def plan(edges, v):
    """[Piece の並び, ...]。線がないときは、原点から X の向きにまっすぐ作る"""
    if not edges:
        return [Masonry.layout([(0.0, 0.0, 0.0), (v["length"], 0.0, 0.0)], False, v)]
    lines = [line_points(e, v["scale"]) for e in edges]
    return [Masonry.layout(points, closed, v) for points, _ways, closed in RoadGeometry.join_edges(lines, 10.0)]


# ---------------------------------------------------------------- 形
def _loft(piece, shape, k):
    return Prism.solid(*Masonry.ring(piece, shape), k)


def _solid(faces, k):
    """面の点の並びから、1つの立体を作る"""
    made = []
    for face in faces:
        points = [FreeCAD.Vector(*(c * k for c in p)) for p in face]
        made.append(Part.Face(Part.makePolygon(points + points[:1])))
    shell = Part.makeShell(made)
    shell.sewShape()
    if shell.ShapeType != "Shell":
        shell = Part.makeShell(shell.Faces)
    return Part.makeSolid(shell)


def _place(shape, spot, k):
    """もとの形を、置く場所へ動かす。spot = (原点, 進む向き)"""
    (x, y, z), u = spot
    one = Part.makeCompound([shape])
    one.Placement = FreeCAD.Placement(FreeCAD.Matrix(u[0], -u[1], 0, x * k, u[1], u[0], 0, y * k, 0, 0, 1, z * k, 0, 0, 0, 1))
    return one


def _tube(a, b, radius, k):
    a, b = (FreeCAD.Vector(*(c * k for c in p)) for p in (a, b))
    return Part.makeCylinder(radius * k, (b - a).Length, a, b - a)


def _limits(points, gap=0.0):
    """点の並びの、X・Y・Z の範囲"""
    return [(min(p[i] for p in points) - gap, max(p[i] for p in points) + gap) for i in range(3)]


def build(rows, v, step=None):
    """部品ごとの形: [(名前, [形, ...], 色), ...]"""
    k, r = v["scale"], v["pipe"] / 2
    parts = {key: [] for key in ("face", "face2", "face3", "fill", "back", "foot", "gravel", "cap", "drain", "pipe")}
    known = {}                                              # 同じ形の石・ブロックは、1つだけ作って使い回す
    total, done = max(1, sum(Masonry.many([p], v) for p in rows)), 0
    for pieces in rows:
        lines = Masonry.pipes(pieces, v)
        outer = [[] for _ in pieces]                        # 穴をあけるための円柱と、その範囲
        for number, a, b in lines:
            outer[number].append((_tube(a, b, r, k), _limits((a, b), r)))
            parts["pipe"].append(outer[number][-1][0].cut(_tube(a, b, max(r - 2.0, r * 0.8), k)))

        def _hole(shape, number, points=None):
            """points があれば、その範囲にかかるパイプの穴だけをあける"""
            box = _limits(points) if points else None
            found = [pipe for pipe, area in outer[number] if box is None or all(p[0] < q[1] and q[0] < p[1] for p, q in zip(box, area))]
            return shape.cut(Part.makeCompound(found)) if found else shape

        stones = [[] for _ in pieces]
        if v["each"]:
            for number, faces, same in Masonry.bodies(pieces, v):
                if same is None:
                    shape = _solid(faces, k)
                else:
                    if same[0] not in known:
                        known[same[0]] = _solid(same[1], k)
                    shape = _place(known[same[0]], same[2], k)
                shape = _hole(shape, number, [p for face in faces for p in face])
                stones[number].append(shape)
                tone = Masonry._dice("tone", done).choice(("face", "face2", "face3")) if v["stone"] else "face"
                parts[tone].append(shape)
                done += 1
                if step and done % 20 == 0:
                    step(min(1.0, done / total) * 0.7)
        for number, piece in enumerate(pieces):
            if v["each"]:
                fill = _loft(piece, lambda t: Masonry.filling(v, t), k)
                if v["carve"] and stones[number]:
                    fill = fill.cut(Part.makeCompound(stones[number]))
                parts["fill"].append(_hole(fill, number))
            else:
                parts["face"].append(_hole(_loft(piece, lambda t: Masonry._slab(v, t, 0.0, v["depth"]), k), number))
            if v["back"] > 0:
                parts["back"].append(_hole(_loft(piece, lambda t: Masonry.backing(v, t), k), number))
            parts["foot"].append(_loft(piece, lambda t: Masonry.footing(v), k))
            if v["gravel"] > 0:
                parts["gravel"].append(_loft(piece, lambda t: Masonry.gravel(v), k))
            if v["cap"] > 0:
                parts["cap"].append(_loft(piece, lambda t: Masonry.cap(v, t), k))
            if v["drain"] > 0:
                parts["drain"].append(_loft(piece, lambda t: Masonry.drain(v, t), k))
            if step:
                step(0.7 + 0.3 * (number + 1) / len(pieces))
    name = _t("石", "Stones") if v["stone"] else _t("間知ブロック", "Kenchi blocks")
    first = STONE_COLORS if v["stone"] else (COLORS["block"],) * 3
    names = [("face", name, first[0]), ("face2", name, first[1]), ("face3", name, first[2]), ("fill", fill_name(v), COLORS["drain" if v["dry"] else "fill"]),
             ("back", _t("裏込めコンクリート", "Backing concrete"), COLORS["back"]), ("foot", _t("基礎コンクリート", "Foundation concrete"), COLORS["foot"]),
             ("gravel", _t("基礎砕石", "Crushed stone base"), COLORS["gravel"]), ("cap", _t("天端コンクリート", "Cap concrete"), COLORS["cap"]),
             ("drain", _t("裏込め材（砕石）", "Backfill stone"), COLORS["drain"]), ("pipe", _t("水抜きパイプ", "Weep pipes"), COLORS["pipe"])]
    return [(label, parts[key], color) for key, label, color in names if parts[key]]


# ---------------------------------------------------------------- 数量
def total(rows, v):
    all_ = [Masonry.quantities(r, v) for r in rows]
    out = {key: sum(q[key] for q in all_) for key in all_[0]}
    out["slope"] = sum(q["slope"] * q["length"] for q in all_) / out["length"]
    return out


def table(q, v):
    """[(項目, 値, 単位), ...]"""
    pattern = _t("亀甲積み", "Hexagonal bond") if v["form"] == Masonry.HEX else _t(*Masonry.PATTERNS[v["pattern"]])
    out = [(_t("石の種類", "Stone") if v["stone"] else _t("ブロックの種類", "Block"), kind_name(v), ""), (_t("積み方", "Bond"), pattern, "")]
    if v["stone"]:
        out.append((_t("構造", "Construction"), _t("空石積み", "Dry masonry") if v["dry"] else _t("練石積み", "Mortared masonry"), ""))
    else:
        out.append((_t("表面", "Surface"), _t(*Masonry.SURFACES[v["surface"]]), ""))
    out += [(_t("勾配", "Batter"), f"1:{v['slope']:g}", ""), (_t("延長（基礎の上の前の線）", "Length (front line on the footing)"), round(q["length"], 2), "m"),
            (_t("法長（平均・天端コンクリートを除く）", "Slope length (mean, without cap)"), round(q["slope"], 2), "m"), (_t("積む面積（法面）", "Masonry area (on the slope)"), round(q["face"], 1), "m²"),
            (_t("石", "Stones") if v["stone"] else _t("間知ブロック", "Kenchi blocks"), int(-(-round(q["count"], 3) // 1)), _t("個", "pcs")),
            (_t("その質量", "Their mass"), round(q["mass"], 2), "t"), (fill_name(v), round(q["fill"], 2), "m³")]
    for key, ja, en in (("back", "裏込めコンクリート", "Backing concrete"), ("foot", "基礎コンクリート", "Foundation concrete")):
        if q[key] > 0:
            out.append((_t(ja, en), round(q[key], 2), "m³"))
    out.append((_t("基礎の型枠", "Foundation formwork"), round(q["foot_form"], 1), "m²"))
    if q["gravel"] > 0:
        out += [(_t(f"基礎砕石（厚さ {v['gravel']:g} mm）", f"Crushed stone base ({v['gravel']:g} mm)"), round(q["bed"], 1), "m²"), (_t("基礎砕石の体積", "Crushed stone base, volume"), round(q["gravel"], 2), "m³")]
    if q["cap"] > 0:
        out += [(_t("天端コンクリート", "Cap concrete"), round(q["cap"], 2), "m³"), (_t("天端の型枠", "Cap formwork"), round(q["cap_form"], 1), "m²")]
    if q["drain"] > 0:
        out.append((_t("裏込め材（砕石）", "Backfill stone"), round(q["drain"], 2), "m³"))
    if q["pipes"]:
        out += [(_t(f"水抜きパイプ（外径 {v['pipe']:g}）", f"Weep pipes (OD {v['pipe']:g})"), q["pipes"], _t("本", "pcs")), (_t("水抜きパイプの長さ", "Weep pipes, total length"), round(q["pipe_long"], 1), "m"),
                (_t("吸出し防止材", "Filter mats"), q["pipes"], _t("枚", "pcs"))]
    if q["joints"]:
        out += [(_t("伸縮目地", "Expansion joints"), q["joints"], _t("か所", "pcs")), (_t("目地材の面積", "Joint filler area"), round(q["joint_area"], 2), "m²")]
    return out


def basis(v):
    out = [
        _t("材料のロスは入っていません。個数は、面積 × 1 m² あたりの個数です。端や天端の役物（根石・隅石）は、別に数えていません。",
           "No waste is included. The count is area × pieces per m². Special corner and edge units are not counted separately."),
        _t("勾配・裏込めコンクリート・基礎の形は、県の標準図にならっためやすです。発注者や地域で違うので、設計図に合わせてください。",
           "Batter, backing and footing follow typical Japanese prefectural standard drawings. Follow your own design drawings."),
        _t("もたれて土を押さえる壁なので、地盤のよい所、盛土は 5 m・切土は 7 m までが目安です。安定の計算はしていません。",
           "This wall leans on firm ground: up to about 5 m for fill and 7 m for cut. No stability calculation is made."),
        _t("宅地の造成や、建築の確認申請が要る壁には、別の決まり（角度・厚さ・水抜き穴の大きさ）があります。",
           "Housing land and permit work in Japan have other rules for angle, thickness and weep holes."),
    ]
    if v["dry"]:
        out.append(_t("空石積みは、コンクリートで固めません。低くて、上に重い物が乗らない所に使ってください。", "Dry masonry has no concrete. Use it only for low walls without loads on top."))
    return out


def save_excel(path, q, v, rows):
    head = [(h, "head") for h in (_t("項目", "Item"), _t("値", "Value"), _t("単位", "Unit"))]

    def _lines(items):
        return [[(a, "label"), (float(b) if isinstance(b, float) else b, "metre" if isinstance(b, float) else "center"), (c, "center")] for a, b, c in items]

    today = _t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}")
    name = _t("石積みの数量表", "Stone Masonry Quantities") if v["stone"] else _t("間知ブロック積みの数量表", "Kenchi Block Wall Quantities")
    foot = Masonry.footing(v)
    sizes = [(_t("直高（始まり）", "Height at the start"), v["tall"], "mm"), (_t("直高（終わり）", "Height at the end"), v["tall2"], "mm"), (_t("根入れ", "Embedment"), v["bury"], "mm"),
             (_t("控え", "Stone depth"), v["depth"], "mm"), (_t("裏込めコンクリートの厚さ", "Backing concrete"), v["back"], "mm"), (_t("裏込め材の厚さ（上）", "Backfill stone, top"), v["drain"], "mm"),
             (_t("基礎コンクリートの幅", "Footing width"), foot[1][0] - foot[0][0], "mm"), (_t("基礎コンクリートの高さ（前）", "Footing height, front"), foot[5][1] - foot[0][1], "mm"),
             (_t("基礎コンクリートの高さ（うしろ）", "Footing height, back"), foot[2][1] - foot[1][1], "mm"), (_t("天端コンクリートの高さ", "Cap height"), v["cap"], "mm")]
    lines = [[(name, "title")], [(today, "note")], [], head] + _lines(table(q, v))
    lines += [[], [(_t("寸法", "Sizes"), "bold")], head] + _lines([(a, int(round(b)), c) for a, b, c in sizes])
    lines += [[]] + [[(f"・{text}", "note")] for text in basis(v)]
    sheets = [SheetFile.Sheet(_t("数量", "Quantities"), [40, 38, 10], lines, 0, False)]
    lines = [[(_t("位置", "Positions"), "title")], [], [(h, "head") for h in (_t("番号", "No."), _t("長さ mm", "Length, mm"), _t("高さ（始） mm", "Start height, mm"), _t("高さ（終） mm", "End height, mm"), "X", "Y", "Z")]]
    n = 0
    for pieces in rows:
        for piece in pieces:
            n += 1
            lines.append([(n, "center"), (round(piece.length), "center"), (round(piece.a.tall), "center"), (round(piece.b.tall), "center")] + [(round(float(c) / 1000, 3), "metre") for c in piece.a.at])
    lines += [[], [(_t("X・Y・Z は、基礎コンクリートの上の、前の角の位置（m）です。", "X, Y, Z: front corner on top of the footing, in meters."), "note")]]
    sheets.append(SheetFile.Sheet(_t("位置", "Positions"), [8, 14, 16, 16, 14, 14, 12], lines, repeat=3))
    SheetFile.save(path, sheets)


# ---------------------------------------------------------------- 絵
def _sheet(size):
    image = QtGui.QPixmap(*size)
    image.fill(QtGui.QColor("#f7f9fb"))
    paint = QtGui.QPainter(image)
    paint.setRenderHint(QtGui.QPainter.Antialiasing)
    return image, paint


def picture(v, tall):
    """断面の図（QPixmap）"""
    w, h = PICTURE
    image, paint = _sheet(PICTURE)
    shapes = [(Masonry.footing(v), "#cfd4d6")]
    if v["gravel"] > 0:
        shapes.append((Masonry.gravel(v), "#bcaaa4"))
    if v["drain"] > 0:
        shapes.append((Masonry.drain(v, tall), "#d9c7a0"))
    if v["back"] > 0:
        shapes.append((Masonry.backing(v, tall), "#aab4ba"))
    shapes.append((Masonry._slab(v, tall, 0.0, v["depth"]), "#c5a888" if v["stone"] else "#dfe3e5"))
    if v["cap"] > 0:
        shapes.append((Masonry.cap(v, tall), "#cfd4d6"))
    every = [p for shape, _color in shapes for p in shape]
    left, right = min(p[0] for p in every) - 500, max(p[0] for p in every) + 400
    low, high = min(p[1] for p in every), tall
    k = min((w - 70) / (right - left), (h - 40) / (high - low))
    x0, y0 = 60 - left * k + (w - 70 - (right - left) * k) / 2, h - 20 + low * k

    def _p(d, z):
        return QtCore.QPointF(x0 + d * k, y0 - z * k)

    def _fill(points, color, edge="#37474f"):
        paint.setPen(QtGui.QPen(QtGui.QColor(edge), 1.2))
        paint.setBrush(QtGui.QColor(color))
        paint.drawPolygon(QtGui.QPolygonF([_p(*p) for p in points]))

    back = v["slope"] * tall
    _fill([(0, low), (right, low), (right, tall), (back, tall)], "#eadfca", "#eadfca")
    _fill([(left, low), (0, low), (v["slope"] * v["bury"], v["bury"]), (left, v["bury"])], "#eadfca", "#eadfca")
    for points, color in shapes:
        _fill(points, color)
    paint.setPen(QtGui.QPen(QtGui.QColor("#6d4c41"), 2))
    paint.drawLine(_p(left, v["bury"]), _p(v["slope"] * v["bury"], v["bury"]))
    paint.setPen(QtGui.QPen(QtGui.QColor("#1565c0"), 1.2))
    a, b = _p(left + 150, 0), _p(left + 150, tall)
    paint.drawLine(a, b)
    paint.drawText(QtCore.QRectF(a.x() - 58, (a.y() + b.y()) / 2 - 10, 54, 20), QtCore.Qt.AlignCenter, f"{tall:,.0f}")
    spot = _p(v["slope"] * tall * 0.62, tall * 0.62)
    paint.drawText(QtCore.QRectF(spot.x() - 62, spot.y() - 22, 56, 20), QtCore.Qt.AlignCenter, f"1:{v['slope']:g}")
    paint.end()
    return image


def front_picture(v):
    """積み方を前から見た図（QPixmap）"""
    w, h = FRONT
    image, paint = _sheet(FRONT)
    a, b = Masonry.sizes(v)
    wide = max(2600.0, a * 5.5)
    k = w / wide
    for key, shape in Masonry.cells(v, 0.0, wide, h / k):
        dice = Masonry._dice("tone", *key)
        if v["form"] == Masonry.ROUND:
            shape = Masonry._corner(Masonry._corner(shape, 0.24), 0.25)
        tone = dice.randint(-12, 12)
        base = (196, 186, 170) if v["stone"] else (208, 212, 214)
        paint.setPen(QtGui.QPen(QtGui.QColor("#455a64"), 1.4))
        paint.setBrush(QtGui.QColor(*(c + tone for c in base)))
        paint.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x * k, h - s * k) for x, s in shape]))
    paint.end()
    return image


# ---------------------------------------------------------------- 画面
class MasonryDialog(TranslatedDialog):
    def __init__(self, edges, stone, parent=None):
        super(MasonryDialog, self).__init__(parent)
        self.edges, self.stone, self.rows, self.busy = edges, stone, [], True
        self.setWindowTitle(title(stone))
        self.resize(1000, 780)
        whole = QtWidgets.QVBoxLayout(self)
        columns = QtWidgets.QHBoxLayout()
        whole.addLayout(columns, 1)
        self.tabs = QtWidgets.QTabWidget()
        columns.addWidget(self.tabs, 1)
        side = QtWidgets.QVBoxLayout()
        columns.addLayout(side)
        self.lbl_picture = QtWidgets.QLabel()
        side.addWidget(self.lbl_picture)
        self.lbl_front = QtWidgets.QLabel()
        side.addWidget(self.lbl_front)
        side.addStretch(1)
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.refresh)
        form = None

        def _page(text):
            nonlocal form
            page = QtWidgets.QWidget()
            form = QtWidgets.QFormLayout(page)
            self.tabs.addTab(page, text)

        def _spin(label, value, low, high, step, suffix=" mm", decimals=0):
            box = QtWidgets.QDoubleSpinBox()
            box.setDecimals(decimals)
            box.setRange(low, high)
            box.setSingleStep(step)
            box.setValue(value)
            box.setSuffix(suffix)
            box.valueChanged.connect(self._later)
            form.addRow(label, box)
            return box

        def _combo(label, texts, work=None):
            box = QtWidgets.QComboBox()
            box.addItems(texts)
            box.currentIndexChanged.connect(work or self._later)
            form.addRow(label, box)
            return box

        def _check(text, on):
            box = QtWidgets.QCheckBox(text)
            box.setChecked(on)
            box.toggled.connect(self._later)
            form.addRow("", box)
            return box

        _page(_t("石と積み方", "Stone and bond") if stone else _t("ブロックと積み方", "Block and bond"))
        rows = Masonry.STONES if stone else Masonry.BLOCKS
        self.combo_kind = _combo(_t("石の種類:", "Stone:") if stone else _t("ブロックの種類:", "Block:"), [_t(*r[:2]) for r in rows] + [_t("自分で寸法を決める", "Custom size")], self._kind)
        self.spin_wide = _spin(_t("面の幅:", "Face width:"), 420, 100, 3000, 10)
        self.spin_high = _spin(_t("面の高さ:", "Face height:"), 280, 100, 2000, 10)
        self.spin_depth = _spin(_t("控え（奥行き）:", "Depth:"), 350, 100, 1500, 10)
        self.spin_rate = _spin(_t("1 m² あたりの個数:", "Pieces per m²:"), 8.5, 0.5, 60, 0.5, _t(" 個", " pcs"), 2)
        self.combo_pattern = _combo(_t("積み方:", "Bond:"), [_t(*p) for p in Masonry.PATTERNS[:3 if stone else 2]])
        self.combo_surface = _combo(_t("表面:", "Surface:"), [_t(*s) for s in Masonry.SURFACES])
        self.combo_dry = _combo(_t("構造:", "Construction:"), [_t("練石積み（コンクリートで固める）", "Mortared (with concrete)"), _t("空石積み（コンクリートを使わない）", "Dry (no concrete)")])
        self.chk_each = _check(_t("石を1つずつ作る", "Model every stone") if stone else _t("ブロックを1つずつ作る", "Model every block"), True)
        self.chk_carve = _check(_t("胴込めを、石やブロックの形にくり抜く（時間がかかります）", "Carve the core around every piece (slow)"), False)
        note = QtWidgets.QLabel(_t("くり抜かないときは、胴込めと石・ブロックのうしろが重なった形になります。数量は、どちらでも同じ正しい値です。",
                                   "Without carving, the core overlaps the tails of the pieces. The quantities are correct either way."))
        note.setWordWrap(True)
        note.setStyleSheet("color: #666;")
        form.addRow(note)

        _page(_t("高さと勾配", "Height and batter"))
        self.combo_cut = _combo(_t("場所:", "Ground:"), [_t("盛土", "Fill"), _t("切土", "Cut")])
        self.spin_tall = _spin(_t("直高（基礎の上から天端まで）:", "Height (footing to top):"), 3000, 500, 15000, 100)
        self.chk_taper = _check(_t("終わりの高さを変える", "Different height at the end"), False)
        self.spin_tall2 = _spin(_t("終わりの直高:", "Height at the end:"), 3000, 500, 15000, 100)
        self.combo_slope = _combo(_t("勾配:", "Batter:"), [_t("3分（1:0.3）", "1:0.3"), _t("4分（1:0.4）", "1:0.4"), _t("5分（1:0.5）", "1:0.5"), _t("自分で決める", "Custom")], self._slope)
        self.combo_slope.setCurrentIndex(1)
        self.spin_slope = _spin(_t("勾配 1:N の N:", "N of the batter 1:N:"), 0.4, 0.05, 1.5, 0.05, "", 2)
        self.btn_guide = QtWidgets.QPushButton(_t("高さに合わせて、勾配と裏込めコンクリートのめやすを入れる", "Suggest batter and backing from the height"))
        self.btn_guide.clicked.connect(self.guide)
        form.addRow("", self.btn_guide)
        self.spin_length = _spin(_t("延長（線を選んでいないとき）:", "Length (without a line):"), 10000, 500, 1000000, 1000)
        self.combo_line = _combo(_t("選んだ線の位置:", "The line is:"), [_t("基礎の上の、前の角", "Front corner on the footing"), _t("前の地面と壁の境目", "Where the wall meets the ground"), _t("天端の前の角", "Front edge of the top")])
        self.combo_side = _combo(_t("土のある側:", "Soil side:"), [_t("進む方向の左", "Left of the line"), _t("進む方向の右", "Right of the line")])
        self.combo_scale = _combo(_t("図面の単位:", "Drawing unit:"), [_t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"), _t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])

        _page(_t("基礎と裏側", "Footing and backing"))
        self.spin_bury = _spin(_t("根入れ（前の地面から基礎の上まで）:", "Embedment (ground to footing top):"), 300, 0, 3000, 50)
        self.spin_toe = _spin(_t("基礎コンクリートが前に出る長さ:", "Footing toe:"), 100, 0, 1000, 10)
        self.spin_foot = _spin(_t("基礎コンクリートのうしろの高さ:", "Footing height at the back:"), 100, 50, 2000, 10)
        self.spin_gravel = _spin(_t("基礎砕石の厚さ:", "Crushed stone base:"), 100, 0, 1000, 50)
        self.spin_spread = _spin(_t("基礎砕石を広げる長さ（片側）:", "Stone base beyond the footing:"), 100, 0, 500, 50)
        self.spin_back = _spin(_t("裏込めコンクリートの厚さ:", "Backing concrete:"), 150, 0, 1000, 50)
        self.spin_drain = _spin(_t("裏込め材（砕石）の上の厚さ:", "Backfill stone, thickness at the top:"), 300, 0, 2000, 50)
        self.spin_cap = _spin(_t("天端コンクリートの高さ:", "Cap concrete height:"), 100, 0, 500, 10)
        self.chk_wide = _check(_t("天端コンクリートで、裏込め材の上もおおう", "Extend the cap over the backfill stone"), True)
        self.chk_pipes = _check(_t("水抜きパイプを入れる", "Weep pipes"), True)
        self.spin_pipe = _spin(_t("パイプの外径:", "Pipe outside diameter:"), 60, 30, 200, 5)
        self.spin_per = _spin(_t("何 m² に1本入れるか:", "Wall area per pipe:"), 2, 0.5, 10, 0.5, " m²", 1)
        self.spin_joint = _spin(_t("伸縮目地の間隔（0 = なし）:", "Expansion joint spacing (0 = none):"), 10000, 0, 50000, 1000)

        page = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(page)
        self.lbl_result = QtWidgets.QLabel()
        box.addWidget(self.lbl_result)
        self.lbl_note = QtWidgets.QLabel()
        self.lbl_note.setWordWrap(True)
        self.lbl_note.setStyleSheet("color: #666;")
        box.addWidget(self.lbl_note)
        box.addStretch(1)
        self.tabs.addTab(page, _t("数量", "Quantities"))

        self.lbl_check = QtWidgets.QLabel()
        self.lbl_check.setWordWrap(True)
        whole.addWidget(self.lbl_check)
        row = QtWidgets.QHBoxLayout()
        whole.addLayout(row)
        self.btn_ok = QtWidgets.QPushButton(_t("石積みを作る", "Create wall") if stone else _t("ブロック積みを作る", "Create wall"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        self.btn_excel = QtWidgets.QPushButton(_t("数量をExcelに出す", "Export to Excel"))
        self.btn_excel.setStyleSheet("padding: 8px;")
        self.btn_excel.clicked.connect(self.export)
        shut = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        shut.setStyleSheet("padding: 8px;")
        shut.clicked.connect(self.reject)
        for button, wide in ((self.btn_ok, 2), (self.btn_excel, 2), (shut, 1)):
            row.addWidget(button, wide)
        self.combo_kind.setCurrentIndex(0 if stone else 1)
        self._kind()
        self.busy = False
        self.refresh()

    def _later(self, *_args):
        if not self.busy:
            self.timer.start()

    def _kind(self, *_args):
        """種類を変えたら、寸法と積み方をその種類の値にする"""
        i = self.combo_kind.currentIndex()
        if self.stone and i < len(Masonry.STONES):
            row = Masonry.STONES[i]
            self.spin_depth.setValue(row[2])
            self.spin_rate.setValue(row[3])
            self.combo_pattern.setCurrentIndex(row[6])
        elif not self.stone and i < len(Masonry.BLOCKS):
            row = Masonry.BLOCKS[i]
            for box, value in ((self.spin_wide, row[2]), (self.spin_high, row[3]), (self.spin_depth, row[4]), (self.spin_rate, row[5])):
                box.setValue(value)
            if self.combo_pattern.currentIndex() not in row[10]:
                self.combo_pattern.setCurrentIndex(row[10][0])
        self._later()

    def _slope(self, *_args):
        i = self.combo_slope.currentIndex()
        if i < len(SLOPES) and hasattr(self, "spin_slope"):
            self.spin_slope.setValue(SLOPES[i])
        self._later()

    def get_values(self):
        i, tall = self.combo_kind.currentIndex(), self.spin_tall.value()
        wide, high, depth, rate = self.spin_wide.value(), self.spin_high.value(), self.spin_depth.value(), self.spin_rate.value()
        pattern, dry = self.combo_pattern.currentIndex(), self.stone and self.combo_dry.currentIndex() == 1
        if self.stone:
            _ja, _en, _d, _r, part, shape, _p = Masonry.STONES[i] if i < len(Masonry.STONES) else ("", "", 0, 0, 1 / 2, Masonry.ROUGH, 0)
            body, fill = 1 - part, depth / 1000 * part          # body = 面×控えのうち、石がしめる割合
            mass = body * depth / 1000 / rate * Masonry.STONE_TON * 1000
        elif i < len(Masonry.BLOCKS):
            _ja, _en, wide, high, depth, rate, mass, size, fill, shape, allowed = Masonry.BLOCKS[i]
            body = size * rate / (depth / 1000)
            fill = depth / 1000 - size * rate if fill is None else fill * rate
            pattern = pattern if pattern in allowed else allowed[0]
        else:
            rate, body, shape = 1e6 / (wide * high), 0.5, Masonry.RECT
            fill, mass = depth / 1000 * 0.5, body * depth / 1000 / rate * 2300
        return {
            "stone": self.stone, "kind": i, "wide_face": wide, "tall_face": high, "depth": depth, "rate": rate, "mass": mass, "body": body, "fill": fill, "form": shape,
            "pattern": pattern, "surface": self.combo_surface.currentIndex(), "dry": dry, "each": self.chk_each.isChecked(), "carve": self.chk_carve.isChecked(),
            "cut": self.combo_cut.currentIndex() == 1, "tall": tall, "tall2": self.spin_tall2.value() if self.chk_taper.isChecked() and self.combo_line.currentIndex() != Masonry.TOP else tall,
            "slope": self.spin_slope.value() if self.combo_slope.currentIndex() == len(SLOPES) else SLOPES[self.combo_slope.currentIndex()], "length": self.spin_length.value(),
            "line": self.combo_line.currentIndex() if self.edges else 0, "left": self.combo_side.currentIndex() == 0, "scale": 0.001 if self.edges and self.combo_scale.currentIndex() == 1 else 1.0,
            "bury": self.spin_bury.value(), "toe": self.spin_toe.value(), "foot": self.spin_foot.value(), "gravel": self.spin_gravel.value(), "spread": self.spin_spread.value(),
            "back": 0.0 if dry else self.spin_back.value(), "drain": self.spin_drain.value(), "cap": self.spin_cap.value(), "wide": self.chk_wide.isChecked(),
            "pipes": self.chk_pipes.isChecked() and not dry, "pipe": self.spin_pipe.value(), "per": self.spin_per.value(), "joint": 0.0 if dry else self.spin_joint.value(),
        }

    def guide(self):
        v = self.get_values()
        slope, back, _fits = Masonry.standard(max(v["tall"], v["tall2"]), v["cut"])
        self.busy = True
        self.combo_slope.setCurrentIndex(SLOPES.index(slope))
        self.spin_slope.setValue(slope)
        self.spin_back.setValue(back)
        self.busy = False
        self.refresh()

    def advice(self, v):
        """気をつけること"""
        out, tall = [], max(v["tall"], v["tall2"])
        slope, _back, fits = Masonry.standard(tall, v["cut"])
        if not fits:
            out.append(_t(f"高さ {tall / 1000:g} m は、石積み・ブロック積みのふつうの範囲（盛土 5 m・切土 7 m）を超えています。設計者の計算が要ります。",
                          f"{tall / 1000:g} m is beyond the usual range (5 m for fill, 7 m for cut). An engineer must design it."))
        elif v["slope"] < slope - 1e-6:
            out.append(_t(f"高さ {tall / 1000:g} m の{'切土' if v['cut'] else '盛土'}では、勾配 1:{slope:g} よりゆるくするのが標準です。今は 1:{v['slope']:g} で、立ちすぎです。",
                          f"For {tall / 1000:g} m in {'cut' if v['cut'] else 'fill'}, the standard batter is 1:{slope:g} or flatter. 1:{v['slope']:g} is too steep."))
        if not v["stone"] and v["rate"] * v["mass"] < 350:
            out.append(_t(f"このブロックは 1 m² あたり {v['rate'] * v['mass']:.0f} kg です。公共工事では 350 kg 以上（質量区分A）を求められることが多いです。",
                          f"This block weighs {v['rate'] * v['mass']:.0f} kg per m². Japanese public works often ask for 350 kg or more (mass class A)."))
        if v["dry"] and tall > 2000:
            out.append(_t("空石積みにしては高いです。練石積みも考えてください。", "This is high for dry masonry. Consider mortared masonry."))
        count = Masonry.many(self.rows, v)
        if v["each"] and count > 800:
            out.append(_t(f"約 {count:,} 個を1つずつ作るので、時間がかかります。急ぐときは「1つずつ作る」を外してください。",
                          f"About {count:,} pieces will take a while. Turn off \"Model every\" to go faster."))
        return out

    def refresh(self):
        v = self.get_values()
        custom = v["kind"] >= len(Masonry.STONES if self.stone else Masonry.BLOCKS)
        for box, on in ((self.spin_wide, custom and not self.stone), (self.spin_high, custom and not self.stone), (self.spin_depth, custom or self.stone), (self.spin_rate, self.stone),
                        (self.combo_surface, not self.stone), (self.combo_dry, self.stone), (self.combo_pattern, self.stone or custom or len(Masonry.BLOCKS[v["kind"]][10]) > 1),
                        (self.chk_carve, v["each"]), (self.spin_tall2, self.chk_taper.isChecked()), (self.chk_taper, v["line"] != Masonry.TOP), (self.spin_slope, self.combo_slope.currentIndex() == len(SLOPES)),
                        (self.spin_length, not self.edges), (self.combo_line, bool(self.edges)), (self.combo_scale, bool(self.edges)), (self.spin_back, not v["dry"]), (self.chk_pipes, not v["dry"]),
                        (self.spin_pipe, v["pipes"]), (self.spin_per, v["pipes"]), (self.spin_joint, not v["dry"]), (self.chk_wide, v["cap"] > 0 and v["drain"] > 0)):
            box.setEnabled(on)
        bad, self.rows = "", []
        try:
            self.rows = plan(self.edges, v)
            if not self.rows:
                bad = _t("使える線がありません。", "No usable line was found.")
            elif v["each"] and Masonry.many(self.rows, v) > Masonry.MAX_CELLS:
                bad = _t(f"数が多すぎます（1つずつ作れるのは {Masonry.MAX_CELLS:,} 個まで）。「1つずつ作る」を外すか、線を分けてください。",
                         f"Too many pieces to model one by one (limit {Masonry.MAX_CELLS:,}). Turn that option off or split the line.")
        except Masonry.WallError as e:
            bad = why(e)
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeMasonry: {e}\n")
            bad = str(e)
        good = []
        if not bad:
            self.lbl_picture.setPixmap(picture(v, max(v["tall"], v["tall2"])))
            self.lbl_front.setPixmap(front_picture(v))
            q = total(self.rows, v)
            self.lbl_result.setText("<br>".join(f"{a}: <b>{b:,}</b> {c}" if isinstance(b, (int, float)) else f"{a}: <b>{b}</b>" for a, b, c in table(q, v)))
            self.lbl_note.setText("<br>".join(f"・{text}" for text in basis(v)))
            good = [f"<span style='color:{RED};'>{text}</span>" for text in self.advice(v)]
            name = _t("石", "stones") if self.stone else _t("ブロック", "blocks")
            good.append(_t(f"面積 {q['face']:,.1f} m²　{name} {-(-round(q['count'], 3) // 1):,.0f} 個　基礎コンクリート {q['foot']:,.2f} m³", f"{q['face']:,.1f} m², {-(-round(q['count'], 3) // 1):,.0f} {name}, footing {q['foot']:,.2f} m³"))
        else:
            self.lbl_result.setText("")
        self.lbl_check.setText(f"<span style='color:{RED};'>{bad}</span>" if bad else "<br>".join(good))
        self.btn_ok.setEnabled(not bad)
        self.btn_excel.setEnabled(not bad)

    def export(self):
        self.timer.stop()
        self.refresh()
        if not self.btn_ok.isEnabled():
            return
        name = _t("石積みの数量.xlsx", "stone_wall_quantities.xlsx") if self.stone else _t("間知ブロック積みの数量.xlsx", "block_wall_quantities.xlsx")
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("数量をExcelに出す", "Export to Excel"), name, "Excel (*.xlsx)")
        if not path:
            return
        path = path if path.lower().endswith(".xlsx") else path + ".xlsx"
        v = self.get_values()
        try:
            save_excel(path, total(self.rows, v), v, self.rows)
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeMasonry: {e}\n")
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(
                f"保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてください。\n{e}", f"Could not save. If the file is open in Excel, close it first.\n{e}"))
            return
        self.lbl_check.setText(_t(f"保存しました: {path}", f"Saved: {path}"))

    def accept(self):
        self.timer.stop()
        self.refresh()                                      # 入力した直後に押されても、最新の値で調べる
        if self.btn_ok.isEnabled():
            super(MasonryDialog, self).accept()


# ---------------------------------------------------------------- コマンド
def create(rows, v):
    doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Masonry_Wall")
    busy = _t("積んでいます...", "Building the wall...")
    try:
        with Progress.ProgressManager() as bar:
            bar.start(title=title(v["stone"]), initial_text=busy)
            with undo_step(doc, "CreateMasonry"):
                parts = build(rows, v, lambda rate: bar.update(5 + int(rate * 85), busy))
                q = total(rows, v)
                box = doc.addObject("App::Part", "StoneWall" if v["stone"] else "BlockWall")
                tall = max(v["tall"], v["tall2"]) / 1000
                box.Label = (_t("石積み", "Stone wall") if v["stone"] else _t("間知ブロック積み", "Kenchi block wall")) + _t(
                    f"（H{tall:g} m・1:{v['slope']:g}・{q['length']:,.1f} m）", f" (H{tall:g} m, 1:{v['slope']:g}, {q['length']:,.1f} m)")
                box.addProperty("App::PropertyStringList", "WallList", "Quantities")
                box.WallList = [f"{a}\t{b}\t{c}" for a, b, c in table(q, v)]
                for name, shapes, color in parts:
                    obj = doc.addObject("Part::Feature", "Masonry_Part")
                    obj.Shape = Part.makeCompound(shapes)
                    obj.Label = name
                    view = getattr(obj, "ViewObject", None)
                    if view is not None:
                        view.ShapeColor = color
                        view.LineWidth = 1
                        if v["stone"] and v["each"] and name == parts[0][0]:
                            view.DisplayMode = "Shaded"             # 石が多く、輪郭の線で真っ黒に見えるので、線を出さない
                    box.addObject(obj)
                bar.update(95, _t("画面を更新しています...", "Updating the view..."))
                doc.recompute()
    except Exception as e:
        FreeCAD.Console.PrintError(f"MakeMasonry: {e}\n")
        QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"壁を作れませんでした。\n{e}", f"The wall could not be created.\n{e}"))
        return
    view = FreeCADGui.ActiveDocument
    if view is not None and hasattr(view.ActiveView, "fitAll"):
        view.ActiveView.fitAll()


def start(stone):
    edges = selected_lines() if FreeCAD.ActiveDocument else []
    dlg = MasonryDialog(edges, stone, parent=FreeCADGui.getMainWindow())
    if (getattr(dlg, "exec", None) or dlg.exec_)() == QtWidgets.QDialog.Accepted:
        create(dlg.rows, dlg.get_values())


class Tool_MakeBlockWall:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "block_wall.png").replace("\\", "/"),
            "MenuText": "間知ブロック積みを作る",
            "ToolTip": "間知ブロックの種類・積み方・勾配を選んで、線に沿って積みます。基礎コンクリートと裏込めも作り、数量をExcelに出します",
        }

    def Activated(self):
        start(False)


FreeCADGui.addCommand("Construction_MakeBlockWall", Tool_MakeBlockWall())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeBlockFence.py
"""コンクリートブロック積み（塀）を、線に沿って作る。控え壁（羽）・鉄筋・基礎も作り、数量と決まりの確認を出す

画面の共通部分（BlockDialog）と、形・数量の表は、土留め（MakeBlockRetaining.py）でも使う。
"""
import datetime
import os

import FreeCAD
import FreeCADGui
import Part

import Core.CinderBlock as Block
import Core.Progress as Progress
import Core.RoadGeometry as RoadGeometry
import Core.SheetFile as SheetFile
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step
from Tool.Construction.MakeScaffold import line_points, selected_lines

PICTURE = (400, 380)
RED, GREEN = "#c62828", "#2e7d32"
# 部品: 名前と色。並びは作る順
PARTS = (
    ("block", ("ブロック", "Blocks"), (0.72, 0.73, 0.72)), ("wing", ("控え壁のブロック", "Buttress blocks"), (0.66, 0.68, 0.68)), ("joint", ("目地", "Joints"), (0.52, 0.53, 0.53)),
    ("cap", ("笠木", "Cap"), (0.80, 0.80, 0.78)), ("base", ("基礎コンクリート", "Concrete footing"), (0.62, 0.64, 0.64)), ("lean", ("均しコンクリート", "Lean concrete"), (0.55, 0.56, 0.55)),
    ("gravel", ("基礎砕石", "Crushed stone base"), (0.52, 0.47, 0.40)), ("drain", ("裏込め砕石", "Drainage stone"), (0.66, 0.60, 0.50)),
)
STEEL, PIPE = (0.55, 0.27, 0.13), (0.35, 0.45, 0.55)
ROLES = {"upright": ("縦筋", "Vertical bars"), "across": ("横筋", "Horizontal bars"), "base": ("基礎の鉄筋", "Footing bars"), "wing": ("控え壁の鉄筋", "Buttress bars")}


def why(e):
    texts = {
        "line": lambda: _t("使える線がありません。", "No usable line was found."),
        "many": lambda: _t(f"ブロックが多すぎます（{Block.MAX_BLOCKS:,} 個まで）。線を分けてください。", f"Too many blocks (limit {Block.MAX_BLOCKS:,}). Split the line."),
        "sharp": lambda: _t("線の角や曲がりがきつすぎて、ブロックか基礎がつぶれます。線をゆるくするか、基礎の幅を小さくしてください。",
                            "A bend is too tight for the blocks or the footing. Ease the line or narrow the footing."),
        "shallow": lambda: _t("基礎の高さが足りません。地面から出る分より、50 mm 以上高くしてください。", "The footing is too low. Make it at least 50 mm taller than the part above ground."),
        "foot": lambda: _t("基礎の底の幅を立ち上がりより広くし、底の厚さを基礎の高さより小さくしてください。", "Make the footing base wider than its stem and thinner than the footing height."),
        "stem": lambda: _t("基礎の立ち上がりの幅を、ブロックの厚さ以上にしてください。", "The footing stem must be at least as thick as the blocks."),
        "wing": lambda: _t("控え壁の段数がなくなりました。「壁より低くする段数」を小さくしてください。", "The buttress has no courses left. Reduce how much lower it is than the wall."),
        "slab": lambda: _t("底版が厚すぎます。", "The base slab is too thick."),
        "soil": lambda: _t("うしろの土が、壁より高くなっています。段数を増やしてください。", "The soil is higher than the wall. Add courses."),
        "flat": lambda: _t("うしろの土の高さを、0 より大きくしてください。", "Set a soil height above zero."),
    }
    return texts[e.reason]() if e.reason in texts else str(e)


# ---------------------------------------------------------------- 線と形
def plan(edges, v):
    """[Wall, ...]。線がないときは、原点から X の向きにまっすぐ作る"""
    if not edges:
        return [Block.Wall([(0.0, 0.0, 0.0), (v["length"], 0.0, 0.0)], False, v)]
    lines = [line_points(e, v["scale"]) for e in edges]
    return [Block.Wall(points, closed, v) for points, _ways, closed in RoadGeometry.join_edges(lines, 10.0)]


def _prism(p, k):
    def _wire(points):
        points = [FreeCAD.Vector(x * k, y * k, p.z * k) for x, y in points]
        return Part.makePolygon(points + points[:1])
    face = Part.Face([_wire(p.outline)] + [_wire(h) for h in p.holes])
    return face.extrude(FreeCAD.Vector(0, 0, p.tall * k))


def _rod(points, size, k):
    points = [FreeCAD.Vector(*(c * k for c in p)) for p in points]
    return [Part.makeCylinder(size * k / 2, (b - a).Length, a, b - a) for a, b in zip(points, points[1:]) if (b - a).Length > 1e-9]


def build(walls, v, step=None):
    """部品ごとの形: [(名前, [形, ...], 色), ...]"""
    k = v["scale"]
    groups = {key: [] for key, _name, _color in PARTS}
    prisms = [p for w in walls for p in w.blocks + w.others]
    bars = [b for w in walls for b in w.bars] if v["steel"] else []
    whole = len(prisms) + len(bars)
    for n, p in enumerate(prisms):
        groups[p.role].append(_prism(p, k))
        if step and n % 50 == 0:
            step(n / whole)
    out = [(_t(*name), groups[key], color) for key, name, color in PARTS if groups[key]]
    rods = []
    for n, b in enumerate(bars):
        rods += _rod(b.points, b.size, k)
        if step and n % 50 == 0:
            step((len(prisms) + n) / whole)
    if rods:
        out.append((_t("鉄筋", "Rebar"), rods, STEEL))
    pipes = [s for w in walls for p in getattr(w, "pipes", ()) for s in _rod(p, v["weep"], k)]
    if pipes:
        out.append((_t("水抜き管", "Weep pipes"), pipes, PIPE))
    return out


# ---------------------------------------------------------------- 数量の表
def table(q, v):
    """[(項目, 値, 単位), ...]"""
    pcs = _t("個", "pcs")
    out = [(_t("種類", "Type"), _t(*Block.KINDS[v["kind"]][:2]), ""), (_t("延長", "Length"), round(q["long"], 2), "m"), (_t("段数", "Courses"), v["rows"], _t("段", "courses")),
           (_t("壁の面積（控え壁も）", "Wall area (with buttresses)"), round(q["face"], 1), "m²"), (_t("ブロック（そのまま使う物）", "Blocks, full"), q["full"], pcs)]
    if q["cut"]:
        out.append((_t("ブロック（切って使う物・半分の物）", "Blocks, cut or half"), q["cut"], pcs))
    out.append((_t("このうち、横筋を入れるブロック", "Of these, blocks for horizontal bars"), q["grooved"], pcs))
    if q["wings"]:
        out.append((_t("控え壁（羽）", "Buttresses"), q["wings"], _t("か所", "pcs")))
    if q["holes"]:
        out.append((_t(f"水抜き管 φ{v['weep']:g}", f"Weep pipes, dia. {v['weep']:g}"), q["holes"], _t("か所", "pcs")))
    names = (("fill", ("中に詰めるモルタル・コンクリート（めやす）", "Mortar or concrete fill (guide)")), ("joint", ("目地モルタル", "Joint mortar")), ("cap", ("笠木", "Cap")),
             ("base", ("基礎コンクリート", "Concrete footing")), ("lean", ("均しコンクリート", "Lean concrete")), ("gravel", ("基礎砕石", "Crushed stone base")), ("drain", ("裏込め砕石", "Drainage stone")))
    out += [(_t(*name), round(q[key], 2), "m³") for key, name in names if q[key] > 0]
    out.append((_t("基礎の型枠", "Footing formwork"), round(q["shutter"], 1), "m²"))
    out += [(_t(f"鉄筋 D{size}", f"Rebar D{size}"), round(mass, 1), "kg") for size, mass in sorted(q["steel"].items())]
    return out


def bar_table(q):
    """[(場所, 太さ, 本数, 長さの合計 m, 質量 kg), ...]"""
    return [(_t(*ROLES[role]), f"D{size}", n, round(m, 1), round(m * Block.BARS[size][1], 1)) for (role, size), (n, m) in sorted(q["bars"].items(), key=lambda x: (list(ROLES).index(x[0][0]), x[0][1]))]


def quantity_sheet(title, q, v, sizes):
    """数量のシート（寸法と鉄筋の表も入れる）"""
    head = [(h, "head") for h in (_t("項目", "Item"), _t("値", "Value"), _t("単位", "Unit"))]

    def _lines(items):
        return [[(a, "label"), (float(b) if isinstance(b, float) else b, "metre" if isinstance(b, float) else "center"), (c, "center")] for a, b, c in items]

    today = _t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}")
    lines = [[(title, "title")], [(today, "note")], [], head] + _lines(table(q, v))
    lines += [[], [(_t("寸法", "Sizes"), "bold")], head] + _lines(sizes)
    lines += [[], [(_t("鉄筋の内訳", "Rebar breakdown"), "bold")], [(h, "head") for h in (_t("場所", "Place"), _t("太さ", "Size"), _t("本数", "Count"), _t("長さの合計 m", "Total length, m"), _t("質量 kg", "Mass, kg"))]]
    lines += [[(a, "label"), (b, "center"), (n, "center"), (m, "metre"), (w, "metre")] for a, b, n, m, w in bar_table(q)]
    lines += [[], [(_t("鉄筋の重ね継手と、切りむだは入っていません。ブロックの質量は種類ごとのめやすです。", "Laps and cutting waste are not included. Block masses are typical values."), "note")]]
    return SheetFile.Sheet(_t("数量", "Quantities"), [44, 34, 12, 18, 14], lines, 0, False)


def sizes_of(v):
    """寸法の表"""
    out = [(_t("壁の高さ（前の地面から）", "Wall height above the front ground"), int(round(Block.top(v))), "mm"), (_t("笠木の高さ", "Cap height"), int(v["cap"]), "mm"),
           (_t("縦筋", "Vertical bars"), f"D{v['bar']} @{v['bar_gap']:g}", ""), (_t("横筋", "Horizontal bars"), f"D{v['across']} @{v['across_gap']:g}", "")]
    if v["mode"] == Block.FENCE:
        out += [(_t("基礎の形", "Footing shape"), _t(*Block.FEET[v["foot"]]), ""), (_t("基礎の高さ（全体）", "Footing height (total)"), int(v["deep"]), "mm"),
                (_t("根入れ（地面から基礎の底まで）", "Depth below ground"), int(v["deep"] - v["up"]), "mm"), (_t("立ち上がりの幅", "Stem width"), int(v["stem"]), "mm")]
        if v["foot"]:
            out += [(_t("底の幅", "Base width"), int(v["wide"]), "mm"), (_t("底の厚さ", "Base thickness"), int(v["thin"]), "mm")]
        if v["wing"]:
            out += [(_t("控え壁の間隔（最大）", "Buttress spacing (max.)"), int(v["wing_gap"]), "mm"), (_t("控え壁の出", "Buttress length"), int(v["wing_long"]), "mm")]
    else:
        toe, heel = Block.reach_of(v)
        out += [(_t("底版の形", "Base shape"), _t(*Block.BASES[v["base"]]), ""), (_t("底版の幅（全体）", "Base width (total)"), int(round(toe + heel + Block.thick(v))), "mm"),
                (_t("前へ出る長さ", "Toe length"), int(toe), "mm"), (_t("土の側へ出る長さ", "Heel length"), int(heel), "mm"), (_t("底版の厚さ", "Base thickness"), int(v["slab"]), "mm"),
                (_t("根入れ（地面から底版の下まで）", "Depth below ground"), int(v["embed"]), "mm"), (_t("うしろの土の高さ", "Soil height behind"), int(v["soil_top"]), "mm"),
                (_t("底版の主筋", "Main bars in the base"), f"D{v['slab_bar']} @{v['slab_gap']:g}", "")]
    return out


# ---------------------------------------------------------------- 決まり（塀）
def rule_rows(v):
    """[(項目, 今の値, 決まり, よいか), ...]"""
    names = {"height": ("地面からの高さ", "Height above ground"), "thick": ("壁の厚さ", "Wall thickness"), "bar_gap": ("縦筋の間隔", "Vertical bar spacing"), "across_gap": ("横筋の間隔", "Horizontal bar spacing"),
             "wing_gap": ("控え壁の間隔", "Buttress spacing"), "wing_long": ("控え壁の出（高さの1/5）", "Buttress length (1/5 of height)"), "deep": ("基礎の高さ", "Footing height"), "embed": ("根入れ", "Depth below ground")}
    out = []
    for key, value, limit, ok in Block.rules(v):
        small = key in ("height", "bar_gap", "across_gap", "wing_gap")
        out.append((_t(*names[key]), _t("なし", "None") if value is None else f"{value:,.0f} mm", _t(f"{limit:,.0f} mm 以下", f"{limit:,.0f} mm or less") if small else _t(f"{limit:,.0f} mm 以上", f"{limit:,.0f} mm or more"), ok))
    return out


def fence_notes():
    return [
        _t("建築基準法施行令 第62条の8（補強コンクリートブロック造の塀）の寸法の決まりを確かめています。風や地震に対する計算はしていません。",
           "Checks the size rules for reinforced block fences in Japan (Building Standards Act Enforcement Order, Art. 62-8). Wind and earthquake are not calculated."),
        _t("塀に土をかけないでください。土を受けるときは「ブロック積み土留めを作る」を使ってください。", "Do not pile soil against a fence. Use the block retaining wall tool instead."),
        _t("自治体によって、もっときびしい決まりや届け出があります。工事の前に確かめてください。", "Local rules may be stricter or require a notice. Check before building."),
    ]


def save_excel(path, q, v):
    lines = [[(_t("決まりの確認", "Rule Check"), "title")], [], [(h, "head") for h in (_t("項目", "Item"), _t("今の値", "Current"), _t("決まり", "Rule"), _t("判定", "Result"))]]
    lines += [[(a, "label"), (b, "center"), (c, "center"), ("OK" if ok else "NG", "strong")] for a, b, c, ok in rule_rows(v)]
    lines += [[]] + [[(f"・{text}", "note")] for text in fence_notes()]
    SheetFile.save(path, [quantity_sheet(_t("ブロック塀の数量表", "Block Fence Quantities"), q, v, sizes_of(v)), SheetFile.Sheet(_t("決まりの確認", "Rule Check"), [34, 18, 24, 10], lines, 0, False)])


# ---------------------------------------------------------------- 断面の絵
def picture(v):
    """断面の図（QPixmap）。左が前、右がうしろ"""
    w, h = PICTURE
    image = QtGui.QPixmap(w, h)
    image.fill(QtGui.QColor("#f7f9fb"))
    t, shelf, tall = Block.thick(v), Block.start(v), Block.top(v)
    feet, beds = Block.footing(v), Block.beds(v)
    wing = v["mode"] == Block.FENCE and v["wing"]
    low = min(r[3] for r in beds) if beds else feet[0][2]
    left = min([r[0] for r in feet] + [r[1] for r in beds]) - 150
    right = max([r[1] for r in feet] + [r[2] for r in beds] + ([t / 2 + v["wing_long"]] if wing else [])) + 150
    if wing and v["wing_side"]:
        left = min(left, -t / 2 - v["wing_long"] - 150)
    k = min((w - 80) / (right - left), (h - 60) / (tall - low))
    x0, y0 = 60 - left * k + (w - 80 - (right - left) * k) / 2, 22 + tall * k

    def _p(d, z):
        return QtCore.QPointF(x0 + d * k, y0 - z * k)

    paint = QtGui.QPainter(image)
    paint.setRenderHint(QtGui.QPainter.Antialiasing)

    def _box(d0, d1, z0, z1, color, edge="#455a64"):
        paint.setPen(QtGui.QPen(QtGui.QColor(edge), 1.2))
        paint.setBrush(QtGui.QColor(color))
        paint.drawRect(QtCore.QRectF(_p(d0, z1), _p(d1, z0)))

    soil = "#e6d7be"
    back = v["soil_top"] if v["mode"] == Block.RETAIN else 0.0
    _box(left, 0, low, 0, soil, soil)
    _box(0, right, low, back, soil, soil)
    if v["mode"] == Block.RETAIN and v["drain"] > 0 and back - 300 > shelf + 100:
        _box(t / 2, t / 2 + v["drain"], shelf, back - 300, "#cbb994", "#cbb994")
    for key, a, b, z0, z1 in beds:
        _box(a, b, z0, z1, "#b0bec5" if key == "lean" else "#bcaaa4")
    if wing:
        z1 = shelf + (v["rows"] - v["wing_down"]) * Block.RISE
        for sign in ((1, -1) if v["wing_side"] == 2 else (1,) if v["wing_side"] == 0 else (-1,)):
            a, b = sorted((sign * t / 2, sign * (t / 2 + v["wing_long"])))
            _box(a, b, shelf, z1, "#e3e6e8", "#90a4ae")
    for a, b, z0, z1 in feet:
        _box(a, b, z0, z1, "#cfd4d6", "#263238")
    for r in range(v["rows"]):
        _box(-t / 2, t / 2, shelf + r * Block.RISE, shelf + (r + 1) * Block.RISE, "#d9dcdd", "#263238")
    if v["cap"] > 0:
        _box(-t / 2 - v["lip"], t / 2 + v["lip"], tall - v["cap"], tall, "#eceff1", "#263238")
    paint.setPen(QtGui.QPen(QtGui.QColor("#a0522d"), 2.2))
    d = Block.bar_place(v)
    paint.drawLine(_p(d, feet[0][2] + Block.COVER), _p(d, shelf + v["rows"] * Block.RISE - 40))
    if v["mode"] == Block.RETAIN:
        a, b, z0, z1 = feet[0]
        for z in (z0 + Block.COVER, z1 - Block.COVER):
            paint.drawLine(_p(a + 60, z), _p(b - 60, z))
    paint.setPen(QtGui.QPen(QtGui.QColor("#1565c0"), 1.2))
    a, b = _p(left, 0), _p(left, tall)
    paint.drawLine(a, b)
    paint.drawText(QtCore.QRectF(a.x() - 58, (a.y() + b.y()) / 2 - 10, 54, 20), QtCore.Qt.AlignCenter, f"{tall:,.0f}")
    a, b = _p(feet[0][0], low), _p(feet[0][1], low)
    y = min(h - 24.0, a.y() + 8)
    paint.drawLine(QtCore.QPointF(a.x(), y), QtCore.QPointF(b.x(), y))
    paint.drawText(QtCore.QRectF((a.x() + b.x()) / 2 - 50, y + 1, 100, 20), QtCore.Qt.AlignCenter, f"{feet[0][1] - feet[0][0]:,.0f}")
    paint.setPen(QtGui.QPen(QtGui.QColor("#455a64"), 1.0))
    paint.drawText(QtCore.QRectF(4, 2, 120, 18), QtCore.Qt.AlignLeft, _t("前", "Front"))
    paint.drawText(QtCore.QRectF(w - 124, 2, 120, 18), QtCore.Qt.AlignRight, _t("うしろ", "Back"))
    paint.end()
    return image


# ---------------------------------------------------------------- 画面の共通部分
class BlockDialog(TranslatedDialog):
    """左にタブ、右に断面の絵と数量。塀と土留めの共通の親"""
    MODE, OUT = Block.FENCE, ("ブロック塀の数量.xlsx", "block_fence_quantities.xlsx")

    def __init__(self, edges, title, button, parent=None):
        super(BlockDialog, self).__init__(parent)
        self.edges, self.walls, self.busy = edges, [], True
        self.setWindowTitle(title)
        self.resize(1000, 760)
        whole = QtWidgets.QVBoxLayout(self)
        columns = QtWidgets.QHBoxLayout()
        whole.addLayout(columns, 1)
        self.tabs = QtWidgets.QTabWidget()
        columns.addWidget(self.tabs, 1)
        side = QtWidgets.QVBoxLayout()
        columns.addLayout(side)
        self.lbl_picture = QtWidgets.QLabel()
        side.addWidget(self.lbl_picture)
        self.lbl_result = QtWidgets.QLabel()
        side.addWidget(self.lbl_result)
        side.addStretch(1)
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(300)
        self.timer.timeout.connect(self.refresh)
        self.form = None
        self.pages()
        self.lbl_check = QtWidgets.QLabel()
        self.lbl_check.setWordWrap(True)
        whole.addWidget(self.lbl_check)
        row = QtWidgets.QHBoxLayout()
        whole.addLayout(row)
        self.btn_ok = QtWidgets.QPushButton(button)
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        self.btn_excel = QtWidgets.QPushButton(_t("数量をExcelに出す", "Export to Excel"))
        self.btn_excel.setStyleSheet("padding: 8px;")
        self.btn_excel.clicked.connect(self.export)
        shut = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        shut.setStyleSheet("padding: 8px;")
        shut.clicked.connect(self.reject)
        for b, wide in ((self.btn_ok, 2), (self.btn_excel, 2), (shut, 1)):
            row.addWidget(b, wide)
        self.busy = False
        self.refresh()

    # ---- 入力らん
    def page(self, text):
        page = QtWidgets.QWidget()
        self.form = QtWidgets.QFormLayout(page)
        self.tabs.addTab(page, text)

    def spin(self, label, value, low, high, step, suffix=" mm", decimals=0):
        box = QtWidgets.QDoubleSpinBox()
        box.setDecimals(decimals)
        box.setRange(low, high)
        box.setSingleStep(step)
        box.setValue(value)
        box.setSuffix(suffix)
        box.valueChanged.connect(self.later)
        self.form.addRow(label, box)
        return box

    def combo(self, label, texts, index=0, work=None):
        box = QtWidgets.QComboBox()
        box.addItems(texts)
        box.setCurrentIndex(index)
        box.currentIndexChanged.connect(work or self.later)
        self.form.addRow(label, box)
        return box

    def check(self, text, on):
        box = QtWidgets.QCheckBox(text)
        box.setChecked(on)
        box.toggled.connect(self.later)
        self.form.addRow("", box)
        return box

    def note(self, text):
        label = QtWidgets.QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet("color: #666;")
        self.form.addRow(label)
        return label

    def layout_page(self, back):
        """線と並べ方のページ。back = うしろの側の聞き方"""
        self.page(_t("線と並べ方", "Line and layout"))
        self.combo_bond = self.combo(_t("積み方:", "Bond:"), [_t("いも目地（縦の目地をそろえる）", "Stack bond"), _t("うま目地（半分ずらす）", "Running bond")])
        self.combo_face = self.combo(_t("線の位置:", "The line is:"), [_t("壁の中心", "Center of the wall"), _t("壁の前の面", "Front face of the wall"), _t("壁のうしろの面", "Back face of the wall")], 1 if self.MODE == Block.RETAIN else 0)
        self.combo_side = self.combo(back, [_t("進む方向の左", "Left of the line"), _t("進む方向の右", "Right of the line")])
        self.spin_length = self.spin(_t("延長（線を選んでいないとき）:", "Length (without a line):"), 8000, 400, 1000000, 400)
        self.combo_scale = self.combo(_t("図面の単位:", "Drawing unit:"), [_t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"), _t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        self.chk_holes = self.check(_t("ブロックの中の穴も作る（重くなります）", "Model the block cavities (heavier)"), False)
        self.chk_steel = self.check(_t("鉄筋も作る", "Model the rebar"), True)
        self.note(_t("選んだ線の高さが、前の地面の高さになります。線が坂のときは、1段（200 mm）ずつの階段にします。<br>長さがブロックの倍数でない所は、端のブロックを切って合わせます。",
                     "The line lies on the front ground. On a slope, the wall steps by one course (200 mm).<br>End blocks are cut to fit the length."))

    def common_values(self):
        return {"mode": self.MODE, "bond": self.combo_bond.currentIndex(), "face": self.combo_face.currentIndex(), "left": self.combo_side.currentIndex() == 0, "length": self.spin_length.value(),
                "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0, "holes": self.chk_holes.isChecked(), "steel": self.chk_steel.isChecked()}

    def later(self, *_args):
        if not self.busy:
            self.timer.start()

    # ---- 計算と出力。pages・get_values・enable・judge・write は、それぞれの道具で決める
    def refresh(self):
        v = self.get_values()
        self.spin_length.setEnabled(not self.edges)
        self.combo_scale.setEnabled(bool(self.edges))
        self.enable(v)
        bad, self.walls = "", []
        try:
            reason = Block.limits(v)
            if reason:
                raise Block.WallError(reason)
            self.walls = plan(self.edges, v)
            if not self.walls:
                raise Block.WallError("line")
        except Block.WallError as e:
            bad = why(e)
        except Exception as e:
            FreeCAD.Console.PrintError(f"{type(self).__name__}: {e}\n")
            bad = str(e)
        if bad:
            self.lbl_result.setText("")
            self.lbl_check.setText(f"<span style='color:{RED};'>{bad}</span>")
        else:
            self.lbl_picture.setPixmap(picture(v))
            self.lbl_result.setText("<br>".join(f"{a}: <b>{b:,}</b> {c}" if isinstance(b, (int, float)) else f"{a}: <b>{b}</b>" for a, b, c in table(Block.quantities(self.walls, v), v)))
        self.judge(v, bad)
        self.btn_ok.setEnabled(not bad)
        self.btn_excel.setEnabled(not bad)

    def export(self):
        self.timer.stop()
        self.refresh()
        if not self.btn_ok.isEnabled():
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("数量をExcelに出す", "Export to Excel"), _t(*self.OUT), "Excel (*.xlsx)")
        if not path:
            return
        path = path if path.lower().endswith(".xlsx") else path + ".xlsx"
        v = self.get_values()
        try:
            self.write(path, Block.quantities(self.walls, v), v)
        except Exception as e:
            FreeCAD.Console.PrintError(f"{type(self).__name__}: {e}\n")
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(
                f"保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてください。\n{e}", f"Could not save. If the file is open in Excel, close it first.\n{e}"))
            return
        self.lbl_check.setText(_t(f"保存しました: {path}", f"Saved: {path}"))

    def accept(self):
        self.timer.stop()
        self.refresh()                                      # 入力した直後に押されても、最新の値で調べる
        if self.btn_ok.isEnabled():
            super(BlockDialog, self).accept()


def create(walls, v, title, label, name):
    """形を作って、文書に置く"""
    doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Block_Wall")
    busy = _t("ブロックを積んでいます...", "Laying blocks...")
    try:
        with Progress.ProgressManager() as bar:
            bar.start(title=title, initial_text=busy)
            with undo_step(doc, f"Create{name}"):
                parts = build(walls, v, lambda rate: bar.update(5 + int(rate * 85), busy))
                box = doc.addObject("App::Part", name)
                box.Label = label
                box.addProperty("App::PropertyStringList", "WallList", "Quantities")
                box.WallList = [f"{a}\t{b}\t{c}" for a, b, c in table(Block.quantities(walls, v), v)]
                for text, shapes, color in parts:
                    obj = doc.addObject("Part::Feature", f"{name}_Part")
                    obj.Shape = Part.makeCompound(shapes)
                    obj.Label = text
                    obj.ViewObject.ShapeColor = color
                    box.addObject(obj)
                doc.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
    except Exception as e:
        FreeCAD.Console.PrintError(f"{name}: {e}\n")
        QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"ブロックの壁を作れませんでした。\n{e}", f"The block wall could not be created.\n{e}"))


# ---------------------------------------------------------------- 塀の画面
class BlockFenceDialog(BlockDialog):
    def __init__(self, edges, parent=None):
        super(BlockFenceDialog, self).__init__(edges, _t("ブロック塀を作る", "Concrete Block Fence"), _t("ブロック塀を作る", "Create fence"), parent)

    def pages(self):
        self.page(_t("ブロックと鉄筋", "Blocks and rebar"))
        self.combo_kind = self.combo(_t("ブロックの種類:", "Block type:"), [_t(*k[:2]) for k in Block.KINDS], 2)
        self.spin_rows = self.spin(_t("段数（1段 200 mm）:", "Courses (200 mm each):"), 8, 1, 30, 1, "")
        self.chk_cap = self.check(_t("笠木をのせる", "Add a cap"), True)
        self.spin_cap = self.spin(_t("笠木の高さ:", "Cap height:"), 60, 20, 200, 10)
        self.spin_lip = self.spin(_t("笠木が壁より出る長さ:", "Cap overhang:"), 10, 0, 100, 5)
        sizes = [f"D{s}" for s in (10, 13, 16)]
        self.combo_bar = self.combo(_t("縦筋の太さ:", "Vertical bar size:"), sizes)
        self.combo_bar_gap = self.combo(_t("縦筋の間隔:", "Vertical bar spacing:"), ["400 mm", "800 mm"])
        self.combo_across = self.combo(_t("横筋の太さ:", "Horizontal bar size:"), sizes)
        self.combo_across_gap = self.combo(_t("横筋の間隔:", "Horizontal bar spacing:"), ["400 mm", "600 mm", "800 mm"])

        self.page(_t("控え壁（羽）", "Buttresses"))
        self.chk_wing = self.check(_t("控え壁をつける", "Add buttresses"), True)
        self.combo_wing_side = self.combo(_t("つける側:", "Side:"), [_t("うしろ", "Back"), _t("前", "Front"), _t("両側", "Both sides")])
        self.spin_wing_gap = self.spin(_t("間隔（これより広くしない）:", "Spacing (no wider than):"), 3400, 800, 10000, 200)
        self.spin_wing_long = self.spin(_t("壁の面から出る長さ:", "Length from the wall face:"), 400, 200, 2000, 100)
        self.spin_wing_down = self.spin(_t("壁より低くする段数:", "Courses lower than the wall:"), 2, 0, 20, 1, "")
        self.chk_wing_ends = self.check(_t("壁の両端にもつける", "Also at both ends"), True)
        self.note(_t("高さが 1.2 m を超える塀には、3.4 m 以内ごとに控え壁が要ります。出る長さは、高さの 1/5 以上です。<br>直角に曲がる角には、つけません（曲がった先の壁が支えになります）。",
                     "In Japan, fences over 1.2 m need a buttress at least every 3.4 m, projecting 1/5 of the height or more.<br>None is added at corners, where the returning wall gives support."))

        self.page(_t("基礎", "Footing"))
        self.combo_foot = self.combo(_t("基礎の形:", "Footing shape:"), [_t(*f) for f in Block.FEET], 1)
        self.spin_deep = self.spin(_t("基礎の高さ（全体）:", "Footing height (total):"), 400, 100, 2000, 50)
        self.spin_up = self.spin(_t("地面から上に出す高さ:", "Height above ground:"), 50, 0, 1000, 50)
        self.spin_stem = self.spin(_t("立ち上がりの幅:", "Stem width:"), 150, 100, 1000, 10)
        self.spin_wide = self.spin(_t("底の幅:", "Base width:"), 400, 150, 3000, 50)
        self.spin_thin = self.spin(_t("底の厚さ:", "Base thickness:"), 150, 80, 1000, 10)
        self.spin_lean = self.spin(_t("均しコンクリートの厚さ:", "Lean concrete:"), 0, 0, 500, 10)
        self.spin_gravel = self.spin(_t("基礎砕石の厚さ:", "Crushed stone base:"), 100, 0, 1000, 50)

        self.layout_page(_t("うしろの側:", "Back side:"))

        self.page(_t("決まりの確認", "Rule check"))
        self.lbl_rules = QtWidgets.QLabel()
        self.form.addRow(self.lbl_rules)
        self.note("<br>".join(fence_notes()))

    def get_values(self):
        v = self.common_values()
        v.update({
            "kind": self.combo_kind.currentIndex(), "rows": int(self.spin_rows.value()), "cap": self.spin_cap.value() if self.chk_cap.isChecked() else 0.0, "lip": self.spin_lip.value(),
            "bar": (10, 13, 16)[self.combo_bar.currentIndex()], "bar_gap": (400.0, 800.0)[self.combo_bar_gap.currentIndex()], "across": (10, 13, 16)[self.combo_across.currentIndex()],
            "across_gap": (400.0, 600.0, 800.0)[self.combo_across_gap.currentIndex()], "wing": self.chk_wing.isChecked(), "wing_side": self.combo_wing_side.currentIndex(),
            "wing_gap": self.spin_wing_gap.value(), "wing_long": self.spin_wing_long.value(), "wing_down": int(self.spin_wing_down.value()), "wing_ends": self.chk_wing_ends.isChecked(),
            "foot": self.combo_foot.currentIndex(), "deep": self.spin_deep.value(), "up": self.spin_up.value(), "stem": self.spin_stem.value(), "wide": self.spin_wide.value(),
            "thin": self.spin_thin.value(), "lean": self.spin_lean.value(), "gravel": self.spin_gravel.value(),
        })
        return v

    def enable(self, v):
        for box in (self.spin_cap, self.spin_lip):
            box.setEnabled(self.chk_cap.isChecked())
        for box in (self.combo_wing_side, self.spin_wing_gap, self.spin_wing_long, self.spin_wing_down, self.chk_wing_ends):
            box.setEnabled(v["wing"])
        for box in (self.spin_wide, self.spin_thin):
            box.setEnabled(v["foot"] > 0)

    def judge(self, v, bad):
        rows = rule_rows(v)
        self.lbl_rules.setText("<br>".join(f"{a}: <b>{b}</b>（{c}） " + (f"<span style='color:{GREEN};'>OK</span>" if ok else f"<span style='color:{RED};'>NG</span>") for a, b, c, ok in rows))
        if bad:
            return
        names = "・".join(r[0] for r in rows if not r[3])
        self.lbl_check.setText(f"<span style='color:{RED};'>" + _t(f"塀の決まりに合っていません（{names}）。形は作れます。", f"The fence rules are not met ({names}). The model can still be created.") + "</span>" if names
                               else _t("塀の寸法の決まりに合っています。", "The fence size rules are met."))

    def write(self, path, q, v):
        save_excel(path, q, v)


class Tool_MakeBlockFence:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "block_fence.png").replace("\\", "/"),
            "MenuText": "ブロック塀を作る",
            "ToolTip": "選んだ線の上に、コンクリートブロックを積んで塀を作ります。控え壁（羽）・鉄筋・基礎も作り、決まりの確認と数量を出します",
        }

    def Activated(self):
        dlg = BlockFenceDialog(selected_lines(), parent=FreeCADGui.getMainWindow())
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            v = dlg.get_values()
            long = sum(w.long for w in dlg.walls) / 1000
            create(dlg.walls, v, _t("ブロック塀を作る", "Concrete Block Fence"), _t(f"ブロック塀（{v['rows']}段・{long:,.1f} m）", f"Block fence ({v['rows']} courses, {long:,.1f} m)"), "BlockFence")

    def IsActive(self):
        return True


FreeCADGui.addCommand("Construction_MakeBlockFence", Tool_MakeBlockFence())

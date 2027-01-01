# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeLWall.py
"""L形・逆L形・逆T形の擁壁を、線に沿って並べて、数量と安定のめやすを出す"""
import datetime
import os

import FreeCAD
import FreeCADGui
import Part

import Core.LWall as LWall
import Core.Progress as Progress
import Core.RoadGeometry as RoadGeometry
import Core.SheetFile as SheetFile
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step
from Tool.Construction.MakeScaffold import line_points, selected_lines

PICTURE = (400, 380)
RED = "#c62828"
WALL, LEAN, STONE, MORTAR, DRAIN = (0.74, 0.75, 0.74), (0.60, 0.61, 0.60), (0.52, 0.47, 0.40), (0.45, 0.46, 0.47), (0.66, 0.60, 0.50)


def why(e):
    texts = {
        "line": lambda: _t("使える線がありません。", "No usable line was found."),
        "many": lambda: _t(f"数が多すぎます（{LWall.MAX_PIECES} 個まで）。線を分けてください。", f"Too many pieces (limit {LWall.MAX_PIECES}). Split the line."),
        "sharp": lambda: _t("折れ点や曲がりがきつくて、底版の内側がつぶれます。1つの長さか底版の幅を小さくするか、線を分けてください。",
                            "A bend is too tight for this base. Shorten the pieces or the base, or split the line."),
        "thin": lambda: _t("たて壁は、上の厚さを下の厚さより大きくできません。", "The wall cannot be thicker at the top than at the bottom."),
        "low": lambda: _t("高さが足りません。底版の厚さとハンチの合計より、100 mm 以上高くしてください。", "Too low. The height must exceed base plus haunch by 100 mm."),
        "base": lambda: _t("底版の幅が足りません。たて壁の厚さ・つま先・ハンチの合計より広くしてください。", "The base is too narrow for the wall, toe and haunch."),
    }
    return texts[e.reason]() if e.reason in texts else str(e)


# ---------------------------------------------------------------- 線と割付
def plan(edges, v):
    """[Piece の並び, ...]。線がないときは、原点から X の向きにまっすぐ作る"""
    if not edges:
        return [LWall.layout([(0.0, 0.0, 0.0), (v["length"], 0.0, 0.0)], False, v)]
    lines = [line_points(e, v["scale"]) for e in edges]
    return [LWall.layout(points, closed, v) for points, _ways, closed in RoadGeometry.join_edges(lines, 10.0)]


# ---------------------------------------------------------------- 形
def _loft(piece, shape, k):
    wires = []
    for ring in LWall.ring(piece, shape):
        points = [FreeCAD.Vector(*(c * k for c in p)) for p in ring]
        wires.append(Part.makePolygon(points + points[:1]))
    return Part.makeLoft(wires, True, True)


def build(rows, v, step=None):
    """部品ごとの形: [(名前, [形, ...], 色), ...]"""
    k, m = v["scale"], v["mortar"]
    out = [(_t("擁壁", "Wall"), [], WALL)]
    layers = [(_t("敷モルタル", "Mortar bed"), MORTAR, 0.0, m), (_t("均しコンクリート", "Lean concrete"), LEAN, m, m + v["lean"]),
              (_t("基礎砕石", "Crushed stone base"), STONE, m + v["lean"], m + v["lean"] + v["stone"])]
    layers = [(name, color, a, b, []) for name, color, a, b in layers if b > a]
    back, total, done = [], sum(len(r) for r in rows), 0
    for pieces in rows:
        for piece in pieces:
            solid = _loft(piece, lambda t: LWall.section(v, t), k)
            pipes = []
            for a, b in LWall.holes(piece, v):
                a, b = (FreeCAD.Vector(*(c * k for c in p)) for p in (a, b))
                pipes.append(Part.makeCylinder(v["hole"] / 2 * k, (b - a).Length, a, b - a))
            if pipes:
                solid = solid.cut(Part.makeCompound(pipes))
            out[0][1].append(solid)
            for _name, _color, a, b, shapes in layers:
                shapes.append(_loft(piece, lambda t, a=a, b=b: LWall.bed(v, a, b), k))
            if v["drain"] > 0:
                back.append(_loft(piece, lambda t: LWall.drain(v, t), k))
            done += 1
            if step:
                step(done / total)
    out += [(name, shapes, color) for name, color, _a, _b, shapes in layers]
    if back:
        out.append((_t("裏込め砕石", "Drainage stone"), back, DRAIN))
    return out


# ---------------------------------------------------------------- 数量と安定
def total(rows, v):
    all_ = [LWall.quantities(r, v) for r in rows]
    out = {key: sum(q[key] for q in all_) for key in all_[0] if key != "count"}
    out["count"] = {}
    for q in all_:
        for size, n in q["count"].items():
            out["count"][size] = out["count"].get(size, 0) + n
    return out


def table(q, v):
    """[(項目, 値, 単位), ...]"""
    out = [(_t("種類", "Type"), _t(*LWall.KINDS[v["kind"]]), ""), (_t("作り方", "Method"), _t("現場打ち", "Cast in place") if v["cast"] else _t("プレキャスト", "Precast"), ""),
           (_t("延長（前面の線）", "Length (front line)"), round(q["length"], 2), "m"),
           (_t("前面の面積（底版より上）", "Front face area (above the base)"), round(q["face"], 1), "m²")]
    for size, n in sorted(q["count"].items(), reverse=True):
        out.append((_t(f"長さ {size:,} mm のもの", f"Pieces {size:,} mm long"), n, _t("か所" if v["cast"] else "個", "pcs")))
    out += [(_t("コンクリート", "Concrete"), round(q["concrete"], 2), "m³"), (_t("擁壁の質量", "Wall mass"), round(q["weight"], 2), "t")]
    if v["cast"]:
        out.append((_t("型枠（側面と継ぎ目）", "Formwork (sides and joints)"), round(q["form"], 1), "m²"))
    for key, ja, en in (("mortar", "敷モルタル", "Mortar bed"), ("lean", "均しコンクリート", "Lean concrete"), ("stone", "基礎砕石", "Crushed stone base"), ("drain", "裏込め砕石", "Drainage stone")):
        if q[key] > 0:
            out.append((_t(ja, en), round(q[key], 2), "m³"))
    if v["holes"]:
        out.append((_t(f"水抜き穴 φ{v['hole']:g}", f"Weep holes, dia. {v['hole']:g}"), q["holes"], _t("か所", "pcs")))
    return out


def verdicts(r, v):
    """[(項目, 値, 限度の言葉, 単位, よいか), ...]"""
    return [(_t("転倒の安全率", "Overturning safety factor"), r["over"], _t("1.5 以上", "1.5 or more"), "", r["over"] >= 1.5),
            (_t("力の中心のずれ", "Eccentricity"), abs(r["e"]), _t(f"幅の1/6 = {r['limit']:.3f} 以下", f"B/6 = {r['limit']:.3f} or less"), "m", abs(r["e"]) <= r["limit"]),
            (_t("滑動の安全率", "Sliding safety factor"), r["slide"], _t("1.5 以上", "1.5 or more"), "", r["slide"] >= 1.5),
            (_t("地面の反力（最大）", "Largest bearing pressure"), r["q"], _t(f"{v['bearing']:g} 以下", f"{v['bearing']:g} or less"), "kN/m²", r["q"] <= v["bearing"])]


def basis():
    return [
        _t("ふだんの状態（常時）だけの、めやすです。地震・水圧・斜めの盛土・地盤の全体すべりは入っていません。", "A guide for normal conditions only. Earthquake, water pressure, sloping backfill and global stability are not included."),
        _t("鉄筋の量と、コンクリートの強さは計算していません。", "Reinforcement and concrete strength are not calculated."),
        _t("土圧はランキンの式で、底版のうしろの端に立てた面にはたらくとしています。前の土の抵抗は入れていません。", "Rankine active pressure acts on a vertical plane at the heel. Passive resistance is ignored."),
        _t("工事に使う寸法は、メーカーの認定品の寸法か、設計者の構造計算で決めてください。高さ 2 m を超えると、確認申請が要ることがあります。",
           "Use certified product sizes or an engineer's design for construction. Walls over 2 m may need a permit in Japan."),
    ]


def save_excel(path, q, v, r, rows):
    head = [(h, "head") for h in (_t("項目", "Item"), _t("値", "Value"), _t("単位", "Unit"))]

    def _lines(items):
        return [[(a, "label"), (float(b) if isinstance(b, float) else b, "metre" if isinstance(b, float) else "center"), (c, "center")] for a, b, c in items]

    today = _t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}")
    sizes = [(_t("高さ（始まり）", "Height at the start"), v["tall"], "mm"), (_t("高さ（終わり）", "Height at the end"), v["tall2"], "mm"), (_t("底版の幅", "Base width"), v["base"], "mm"),
             (_t("つま先の長さ", "Toe length"), LWall.toe_of(v), "mm"), (_t("たて壁の厚さ（上）", "Wall thickness, top"), v["top"], "mm"), (_t("たて壁の厚さ（下）", "Wall thickness, bottom"), v["low"], "mm"),
             (_t("底版の厚さ", "Base thickness"), v["slab"], "mm"), (_t("ハンチ", "Haunch"), v["haunch"], "mm")]
    lines = [[(_t("L形擁壁の数量表", "L-shaped Retaining Wall Quantities"), "title")], [(today, "note")], [], head] + _lines(table(q, v))
    lines += [[], [(_t("寸法", "Sizes"), "bold")], head] + _lines([(a, int(round(b)), c) for a, b, c in sizes])
    sheets = [SheetFile.Sheet(_t("数量", "Quantities"), [40, 30, 10], lines, 0, False)]
    lines = [[(_t("割付", "Layout"), "title")], [], [(h, "head") for h in (_t("番号", "No."), _t("長さ mm", "Length, mm"), _t("高さ（始） mm", "Start height, mm"), _t("高さ（終） mm", "End height, mm"), "X", "Y", "Z")]]
    n = 0
    for pieces in rows:
        for piece in pieces:
            n += 1
            lines.append([(n, "center"), (round(piece.length), "center"), (round(piece.a.tall), "center"), (round(piece.b.tall), "center")] + [(round(float(c) / 1000, 3), "metre") for c in piece.a.at])
    lines += [[], [(_t("X・Y・Z は、前面の下の角の位置（m）です。", "X, Y, Z: bottom front corner in meters."), "note")]]
    sheets.append(SheetFile.Sheet(_t("割付", "Layout"), [8, 14, 16, 16, 14, 14, 12], lines, repeat=3))
    tall = max(v["tall"], v["tall2"])
    lines = [[(_t("安定のめやす", "Stability Guide"), "title")], [(_t(f"高さ {tall / 1000:g} m の所、長さ 1 m あたり", f"At {tall / 1000:g} m high, per meter of length"), "note")], [], head]
    lines += _lines([(_t("土の重さ γ", "Soil weight"), float(v["soil"]), "kN/m³"), (_t("内部摩擦角 φ", "Friction angle"), float(v["angle"]), "°"), (_t("地面の上の荷重 q", "Surcharge"), float(v["load"]), "kN/m²"),
                     (_t("底の摩擦係数 μ", "Base friction"), float(v["rub"]), ""), (_t("主働土圧係数 Ka", "Ka"), round(r["ka"], 3), ""), (_t("土圧の合力", "Total earth pressure"), round(r["push"], 2), "kN/m"),
                     (_t("下向きの力", "Vertical force"), round(r["down"], 2), "kN/m"), (_t("倒そうとするモーメント", "Overturning moment"), round(r["turn"], 2), "kN·m/m"), (_t("ふんばるモーメント", "Resisting moment"), round(r["resist"], 2), "kN·m/m")])
    lines += [[], [(h, "head") for h in (_t("項目", "Item"), _t("値", "Value"), _t("単位", "Unit"), _t("限度", "Limit"), _t("判定", "Result"))]]
    lines += [[(a, "label"), (round(min(b, 9999.0), 3), "metre"), (u, "center"), (c, "center"), ("OK" if ok else "NG", "strong")] for a, b, c, u, ok in verdicts(r, v)]
    lines += [[]] + [[(f"・{text}", "note")] for text in basis()]
    sheets.append(SheetFile.Sheet(_t("安定", "Stability"), [34, 16, 12, 28, 10], lines, 0, False))
    SheetFile.save(path, sheets)


# ---------------------------------------------------------------- 断面の絵
def picture(v, tall):
    """断面の図（QPixmap）"""
    w, h = PICTURE
    image = QtGui.QPixmap(w, h)
    image.fill(QtGui.QColor("#f7f9fb"))
    shape = LWall.section(v, tall)
    toe, m = LWall.toe_of(v), v["mortar"]
    deep = m + v["lean"] + v["stone"]
    left, right = -toe - 250, v["base"] - toe + 250
    k = min((w - 90) / (right - left), (h - 70) / (tall + deep))
    x0, y0 = 50 - left * k + (w - 90 - (right - left) * k) / 2, h - 40 - deep * k

    def _p(d, z):
        return QtCore.QPointF(x0 + d * k, y0 - z * k)

    paint = QtGui.QPainter(image)
    paint.setRenderHint(QtGui.QPainter.Antialiasing)

    def _fill(points, color, edge="#455a64"):
        paint.setPen(QtGui.QPen(QtGui.QColor(edge), 1.4))
        paint.setBrush(QtGui.QColor(color))
        paint.drawPolygon(QtGui.QPolygonF([_p(*p) for p in points]))

    _fill([(right, v["slab"]), (right, tall), (v["top"], tall), (v["low"], v["slab"])], "#e6d7be", "#e6d7be")
    if v["drain"] > 0:
        _fill(LWall.drain(v, tall), "#cbb994")
    for a, b, color in ((0.0, m, "#90a4ae"), (m, m + v["lean"], "#b0bec5"), (m + v["lean"], deep, "#bcaaa4")):
        if b > a:
            _fill(LWall.bed(v, a, b), color)
    _fill(shape, "#d5d8da", "#263238")
    paint.setPen(QtGui.QPen(QtGui.QColor("#1565c0"), 1.2))
    a, b = _p(left + 60, 0), _p(left + 60, tall)
    paint.drawLine(a, b)
    paint.drawText(QtCore.QRectF(2, (a.y() + b.y()) / 2 - 10, 58, 20), QtCore.Qt.AlignCenter, f"{tall:,.0f}")
    a, b = _p(-toe, -deep), _p(v["base"] - toe, -deep)
    y = min(h - 24.0, a.y() + 10)
    paint.drawLine(QtCore.QPointF(a.x(), y), QtCore.QPointF(b.x(), y))
    paint.drawText(QtCore.QRectF((a.x() + b.x()) / 2 - 50, y + 1, 100, 20), QtCore.Qt.AlignCenter, f"{v['base']:,.0f}")
    paint.end()
    return image


# ---------------------------------------------------------------- 画面
class LWallDialog(TranslatedDialog):
    def __init__(self, edges, parent=None):
        super(LWallDialog, self).__init__(parent)
        self.edges, self.rows, self.busy = edges, [], True
        self.setWindowTitle(_t("L形擁壁を作る", "L-shaped Retaining Wall"))
        self.resize(980, 760)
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

        _page(_t("形と寸法", "Shape and size"))
        self.combo_kind = _combo(_t("種類:", "Type:"), [_t(*k) for k in LWall.KINDS])
        self.spin_tall = _spin(_t("高さ（底版の下から天端まで）:", "Height (base to top):"), 2000, 300, 10000, 100)
        self.chk_taper = _check(_t("終わりの高さを変える", "Different height at the end"), False)
        self.spin_tall2 = _spin(_t("終わりの高さ:", "Height at the end:"), 2000, 300, 10000, 100)
        self.spin_base = _spin(_t("底版の幅（全体）:", "Base width (total):"), 1600, 300, 10000, 50)
        self.spin_toe = _spin(_t("つま先の長さ（逆T形だけ）:", "Toe length (inverted T only):"), 300, 50, 5000, 50)
        self.spin_top = _spin(_t("たて壁の厚さ（上）:", "Wall thickness at the top:"), 150, 80, 1500, 10)
        self.spin_low = _spin(_t("たて壁の厚さ（下）:", "Wall thickness at the bottom:"), 160, 80, 2000, 10)
        self.spin_slab = _spin(_t("底版の厚さ:", "Base thickness:"), 160, 80, 2000, 10)
        self.spin_haunch = _spin(_t("ハンチ（角の三角の補強）:", "Haunch:"), 150, 0, 1000, 50)
        self.btn_guide = QtWidgets.QPushButton(_t("高さから、厚さと底版の幅のめやすを入れる", "Suggest sizes from the height"))
        self.btn_guide.clicked.connect(self.guide)
        form.addRow("", self.btn_guide)

        _page(_t("並べ方", "Layout"))
        self.combo_cast = _combo(_t("作り方:", "Method:"), [_t("プレキャスト（工場で作った物を並べる）", "Precast units"), _t("現場打ち（決まった間隔で継ぎ目を入れる）", "Cast in place with joints")], self._method)
        self.spin_block = _spin(_t("1つの長さ・継ぎ目の間隔:", "Unit length / joint spacing:"), 2000, 300, 30000, 100)
        self.spin_length = _spin(_t("延長（線を選んでいないとき）:", "Length (without a line):"), 10000, 300, 1000000, 1000)
        self.combo_side = _combo(_t("土のある側:", "Soil side:"), [_t("進む方向の左", "Left of the line"), _t("進む方向の右", "Right of the line")])
        self.combo_scale = _combo(_t("図面の単位:", "Drawing unit:"), [_t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"), _t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        form.addRow(QtWidgets.QLabel(_t("選んだ線が、たて壁の前面の下になります。線の高さが、底版の下の高さです。<br>角では、底版をななめに切って合わせます。",
                                        "The line is the bottom front edge of the wall, at the underside of the base.<br>Bases are mitered at corners.")))

        _page(_t("基礎と水抜き", "Bedding and drainage"))
        self.spin_mortar = _spin(_t("敷モルタルの厚さ:", "Mortar bed:"), 20, 0, 100, 5)
        self.spin_lean = _spin(_t("均しコンクリートの厚さ:", "Lean concrete:"), 100, 0, 500, 10)
        self.spin_stone = _spin(_t("基礎砕石の厚さ:", "Crushed stone base:"), 150, 0, 1000, 50)
        self.chk_holes = _check(_t("水抜き穴をあける", "Weep holes"), True)
        self.spin_hole = _spin(_t("穴の直径:", "Hole diameter:"), 75, 30, 200, 5)
        self.spin_hole_low = _spin(_t("いちばん下の穴（底版の上から）:", "Lowest hole above the base:"), 400, 50, 3000, 50)
        self.spin_hole_x = _spin(_t("横の間隔:", "Horizontal spacing:"), 2000, 300, 5000, 100)
        self.spin_hole_z = _spin(_t("縦の間隔:", "Vertical spacing:"), 1000, 300, 5000, 100)
        self.chk_drain = _check(_t("裏込め砕石も作る", "Add drainage stone behind the wall"), False)
        self.spin_drain = _spin(_t("裏込め砕石の幅:", "Drainage stone width:"), 300, 100, 2000, 50)

        _page(_t("安定のめやす", "Stability guide"))
        self.spin_soil = _spin(_t("うしろの土の重さ γ:", "Soil weight:"), 19, 10, 25, 0.5, " kN/m³", 1)
        self.spin_angle = _spin(_t("土の内部摩擦角 φ:", "Friction angle:"), 30, 15, 45, 1, "°", 1)
        self.spin_load = _spin(_t("地面の上の荷重 q:", "Surcharge:"), 10, 0, 100, 1, " kN/m²", 1)
        self.spin_rub = _spin(_t("底の摩擦係数 μ:", "Base friction:"), 0.5, 0.2, 0.8, 0.05, "", 2)
        self.spin_bearing = _spin(_t("地面が支えられる力（許容支持力度）:", "Allowable bearing pressure:"), 100, 20, 1000, 10, " kN/m²")
        self.lbl_stable = QtWidgets.QLabel()
        form.addRow(self.lbl_stable)
        note = QtWidgets.QLabel("<br>".join(basis()))
        note.setWordWrap(True)
        note.setStyleSheet("color: #666;")
        form.addRow(note)

        self.lbl_check = QtWidgets.QLabel()
        self.lbl_check.setWordWrap(True)
        whole.addWidget(self.lbl_check)
        row = QtWidgets.QHBoxLayout()
        whole.addLayout(row)
        self.btn_ok = QtWidgets.QPushButton(_t("擁壁を作る", "Create wall"))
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
        self.busy = False
        self.refresh()

    def _later(self, *_args):
        if not self.busy:
            self.timer.start()

    def _method(self, *_args):
        """作り方を変えたら、長さと敷モルタルをよくある値にする"""
        cast = self.combo_cast.currentIndex() == 1
        self.spin_block.setValue(10000 if cast else 2000)
        self.spin_mortar.setValue(0 if cast else 20)
        self._later()

    def get_values(self):
        tall = self.spin_tall.value()
        return {
            "kind": self.combo_kind.currentIndex(), "tall": tall, "tall2": self.spin_tall2.value() if self.chk_taper.isChecked() else tall,
            "base": self.spin_base.value(), "toe": self.spin_toe.value(), "top": self.spin_top.value(), "low": self.spin_low.value(), "slab": self.spin_slab.value(),
            "haunch": self.spin_haunch.value(), "cast": self.combo_cast.currentIndex() == 1, "block": self.spin_block.value(), "length": self.spin_length.value(),
            "left": self.combo_side.currentIndex() == 0, "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0,
            "mortar": self.spin_mortar.value(), "lean": self.spin_lean.value(), "stone": self.spin_stone.value(), "holes": self.chk_holes.isChecked(),
            "hole": self.spin_hole.value(), "hole_low": self.spin_hole_low.value(), "hole_x": self.spin_hole_x.value(), "hole_z": self.spin_hole_z.value(),
            "drain": self.spin_drain.value() if self.chk_drain.isChecked() else 0.0, "soil": self.spin_soil.value(), "angle": self.spin_angle.value(),
            "load": self.spin_load.value(), "rub": self.spin_rub.value(), "bearing": self.spin_bearing.value(),
        }

    def guide(self):
        v = self.get_values()
        found = LWall.suggest(v, max(v["tall"], v["tall2"]))
        if found is None:
            QtWidgets.QMessageBox.information(self, _t("めやすが見つかりません", "No suggestion"), _t(
                "この条件では、底版を広げても安定しませんでした。\n逆L形は、底版に土の重さが乗らないので、滑りやすい形です。\n種類を変えるか、「安定のめやす」の土と荷重を見直してください。",
                "No base width was stable under these conditions.\nA reverse L has no soil on its base and slides easily.\nChange the type, or review the soil and load."))
            return
        self.busy = True
        for box, key in ((self.spin_base, "base"), (self.spin_toe, "toe"), (self.spin_top, "top"), (self.spin_low, "low"), (self.spin_slab, "slab"), (self.spin_haunch, "haunch")):
            box.setValue(found[key])
        self.busy = False
        self.refresh()

    def refresh(self):
        v = self.get_values()
        self.spin_tall2.setEnabled(self.chk_taper.isChecked())
        self.spin_toe.setEnabled(v["kind"] == 2)
        self.spin_length.setEnabled(not self.edges)
        self.combo_scale.setEnabled(bool(self.edges))
        self.spin_drain.setEnabled(self.chk_drain.isChecked())
        for box in (self.spin_hole, self.spin_hole_low, self.spin_hole_x, self.spin_hole_z):
            box.setEnabled(v["holes"])
        bad, good, self.rows = "", [], []
        tall = max(v["tall"], v["tall2"])
        try:
            self.rows = plan(self.edges, v)
            if not self.rows:
                bad = _t("使える線がありません。", "No usable line was found.")
        except LWall.WallError as e:
            bad = why(e)
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeLWall: {e}\n")
            bad = str(e)
        if not bad:
            q, r = total(self.rows, v), LWall.stability(v, tall)
            self.lbl_picture.setPixmap(picture(v, tall))
            self.lbl_result.setText("<br>".join(f"{a}: <b>{b:,}</b> {c}" if isinstance(b, (int, float)) else f"{a}: <b>{b}</b>" for a, b, c in table(q, v)))
            lines = [f"{a}: <b>{'∞' if b == float('inf') else f'{b:.2f}'}</b> {u}（{c}）" + ("" if ok else f" <span style='color:{RED};'>NG</span>") for a, b, c, u, ok in verdicts(r, v)]
            self.lbl_stable.setText(_t(f"高さ {tall / 1000:g} m の所:", f"At {tall / 1000:g} m high:") + "<br>" + "<br>".join(lines))
            if not LWall.stable(r, v):
                names = "・".join(row[0] for row in verdicts(r, v) if not row[4])
                good.append(f"<span style='color:{RED};'>" + _t(f"安定のめやすを満たしていません（{names}）。形は作れます。", f"The stability guide is not met ({names}). The model can still be created.") + "</span>")
            if v["holes"] and q["holes"] and q["face"] / q["holes"] > LWall.HOLE_AREA:
                good.append(_t(f"水抜き穴が少なめです（{q['face'] / q['holes']:.1f} m² に1か所）。3 m² に1か所以上、内径 75 mm 以上が決まりです。",
                               f"Few weep holes (one per {q['face'] / q['holes']:.1f} m²). Japanese rules ask for one per 3 m², 75 mm or larger."))
            elif v["holes"] and v["hole"] < 75:
                good.append(_t("水抜き穴は、内径 75 mm 以上が決まりです。", "Japanese rules ask for weep holes of 75 mm or larger."))
        else:
            self.lbl_result.setText("")
            self.lbl_stable.setText("")
        self.lbl_check.setText(f"<span style='color:{RED};'>{bad}</span>" if bad else "<br>".join(good))
        self.btn_ok.setEnabled(not bad)
        self.btn_excel.setEnabled(not bad)

    def export(self):
        self.timer.stop()
        self.refresh()
        if not self.btn_ok.isEnabled():
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("数量をExcelに出す", "Export to Excel"), _t("L形擁壁の数量.xlsx", "l_wall_quantities.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        path = path if path.lower().endswith(".xlsx") else path + ".xlsx"
        v = self.get_values()
        try:
            save_excel(path, total(self.rows, v), v, LWall.stability(v, max(v["tall"], v["tall2"])), self.rows)
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeLWall: {e}\n")
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(
                f"保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてください。\n{e}", f"Could not save. If the file is open in Excel, close it first.\n{e}"))
            return
        self.lbl_check.setText(_t(f"保存しました: {path}", f"Saved: {path}"))

    def accept(self):
        self.timer.stop()
        self.refresh()                                      # 入力した直後に押されても、最新の値で調べる
        if self.btn_ok.isEnabled():
            super(LWallDialog, self).accept()


# ---------------------------------------------------------------- コマンド
class Tool_MakeLWall:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "l_wall.png").replace("\\", "/"),
            "MenuText": "L形擁壁を作る",
            "ToolTip": "L形・逆L形・逆T形の擁壁を、線に沿って並べます。水抜き穴と基礎も作り、数量と安定のめやすを出します",
        }

    def create(self, rows, v):
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Retaining_Wall")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("L形擁壁を作る", "L-shaped Retaining Wall"), initial_text=_t("擁壁を並べています...", "Placing the wall..."))
                with undo_step(doc, "CreateLWall"):
                    parts = build(rows, v, lambda rate: bar.update(5 + int(rate * 85), _t("擁壁を並べています...", "Placing the wall...")))
                    q = total(rows, v)
                    box = doc.addObject("App::Part", "LWall")
                    box.Label = _t(f"{LWall.KINDS[v['kind']][0].split('（')[0]}擁壁（H{max(v['tall'], v['tall2']):g}・{q['length']:,.1f} m）",
                                   f"{LWall.KINDS[v['kind']][1].split(' (')[0]} wall (H{max(v['tall'], v['tall2']):g}, {q['length']:,.1f} m)")
                    box.addProperty("App::PropertyStringList", "WallList", "Quantities")
                    box.WallList = [f"{a}\t{b}\t{c}" for a, b, c in table(q, v)]
                    for name, shapes, color in parts:
                        obj = doc.addObject("Part::Feature", "LWall_Part")
                        obj.Shape = Part.makeCompound(shapes)
                        obj.Label = name
                        view = getattr(obj, "ViewObject", None)
                        if view is not None:
                            view.ShapeColor = color
                        box.addObject(obj)
                    bar.update(95, _t("画面を更新しています...", "Updating the view..."))
                    doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeLWall: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"擁壁を作れませんでした。\n{e}", f"The wall could not be created.\n{e}"))
            return
        view = FreeCADGui.ActiveDocument
        if view is not None and hasattr(view.ActiveView, "fitAll"):
            view.ActiveView.fitAll()

    def Activated(self):
        edges = selected_lines() if FreeCAD.ActiveDocument else []
        dlg = LWallDialog(edges, parent=FreeCADGui.getMainWindow())
        if (getattr(dlg, "exec", None) or dlg.exec_)() == QtWidgets.QDialog.Accepted:
            self.create(dlg.rows, dlg.get_values())


FreeCADGui.addCommand("Construction_MakeLWall", Tool_MakeLWall())

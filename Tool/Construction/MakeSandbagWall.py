# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeSandbagWall.py
"""描いた線に沿って大型土のうを積み、必要な土量と袋の枚数を出す"""
import datetime
import math
import os

import FreeCAD
import FreeCADGui
import Part

import Core.Progress as Progress
import Core.RoadGeometry as RoadGeometry
import Core.SandbagWall as Sandbag
import Core.SheetFile as SheetFile
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtWidgets
from Core.Undo import undo_step
from Tool.Construction.MakePathRoad import Letters, selected_edges

RED = (0.86, 0.10, 0.12)
MAX_MARKS = 1500


def _points(edge, scale):
    ends = [v.Point for v in edge.Vertexes]
    if len(ends) == 2 and abs((ends[1] - ends[0]).Length - edge.Length) <= edge.Length * 1e-7:
        pts = ends
    else:
        pts = edge.discretize(Number=max(13, min(3000, int(edge.Length / scale / 0.1) + 2)))
    return [(p.x / scale, p.y / scale, p.z / scale) for p in pts]


def plan(edges, v):
    """線と設定から、積み方を決める。戻り値: ([Wall, ...], [作れない理由, ...])"""
    chains = RoadGeometry.join_edges([_points(e, v["scale"]) for e in edges], 0.01)
    out, errors = [], []
    for i, (points, _, closed) in enumerate(chains):
        try:
            out.append(Sandbag.Wall(points, closed, v))
        except Sandbag.BagError as e:
            errors.append(_t(f"線{i + 1}: {e}", f"Line {i + 1}: {e}") if len(chains) > 1 else str(e))
    return out, errors


# ---------------------------------------------------------------- 形
def bag_solid(v, k, open_top):
    """袋1つの形。角の丸い、少しふくらんだ円柱。open_top なら、口を結んだ所と吊りベルトも付ける"""
    r, h = v["size"] / 2, v["high"]
    c = min(0.14, r * 0.3, h * 0.25)
    outline = [(0, 0), (r - c, 0), (r - c * 0.3, c * 0.3), (r, c), (r, h - c), (r - c * 0.3, h - c * 0.3), (r - c, h), (0, h)]
    points = [FreeCAD.Vector(x * k, 0, z * k) for x, z in outline]
    solid = Part.Face(Part.makePolygon(points + points[:1])).revolve(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 360)
    if not open_top:
        return solid
    parts = [solid, Part.makeCone(0.16 * k, 0.05 * k, 0.12 * k, FreeCAD.Vector(0, 0, h * k)),
             Part.makeCone(0.05 * k, 0.11 * k, 0.07 * k, FreeCAD.Vector(0, 0, (h + 0.12) * k))]
    for side in (1, -1):
        parts.append(Part.makeTorus(0.2 * k, 0.02 * k, FreeCAD.Vector(0, side * r * 0.55 * k, (h - 0.02) * k), FreeCAD.Vector(0, 1, 0)))
    return Part.makeCompound(parts)


def make_tiers(walls, v):
    """段ごとの形: [(段の番号, 形), ...]。同じ袋の形を使い回す"""
    k = v["scale"]
    plain, topped = bag_solid(v, k, False), bag_solid(v, k, True)
    out = []
    for n in range(v["tiers"]):
        shapes = []
        for wall in walls:
            above = [p for row in wall.tiers[n + 1] for p in row["spots"]] if n + 1 < v["tiers"] else []
            for row in wall.tiers[n]:
                for (x, y), z in zip(row["spots"], row["z"]):
                    covered = any(abs(p[0] - x) < v["size"] and math.dist(p, (x, y)) < v["size"] * 0.95 for p in above)
                    shape = Part.makeCompound([plain if covered else topped])
                    shape.Placement = FreeCAD.Placement(FreeCAD.Vector(x * k, y * k, z * k), FreeCAD.Rotation())
                    shapes.append(shape)
        out.append((n, Part.makeCompound(shapes)))
    return out


def shown_shifts(walls, v):
    """寸法を付ける袋の一覧"""
    return [(wall, s) for wall in walls for tier in (wall.shifts if v["marks"] == "all" else wall.shifts[:1])
            for s in tier if abs(s["move"]) >= v["least"] / 100 - 1e-9]


def make_marks(walls, v):
    """カーブのずらしの寸法線。戻り値: (線の形, 文字の形) か None"""
    k, half, text = v["scale"], v["size"] / 2, v["text"]
    letters = Letters(text * k)
    lines, words = [], []
    for wall, s in shown_shifts(walls, v)[:MAX_MARKS]:
        way = s["way"]
        front = (way[1] * wall.back, -way[0] * wall.back)           # 前（うしろの反対）の向き
        z = s["z"] + 0.03

        def _p(base, ahead, out):
            return (base[0] + way[0] * ahead + front[0] * out, base[1] + way[1] * ahead + front[1] * out)

        def _line(*points):
            lines.append(Part.makePolygon([FreeCAD.Vector(p[0] * k, p[1] * k, z * k) for p in points]))

        ahead = (s["spot"][0] - s["last"][0]) * way[0] + (s["spot"][1] - s["last"][1]) * way[1]
        off = -s["back"]                                            # 前の2袋の面から、前へ出る量（下がるなら負）
        a, b = half, half + off                                     # 前の2袋の面 と 次の袋の面
        _line(_p(s["from"], 0, half), _p(s["last"], ahead + 0.12, half))        # 前の2袋の面を延ばした線
        _line(_p(s["last"], ahead - 0.12, b), _p(s["last"], ahead + 0.12, b))
        out = max(a, b) + 0.12
        _line(_p(s["last"], ahead, min(a, b)), _p(s["last"], ahead, out))
        for t in (a, b):                                            # 寸法線の端の斜めの印
            _line(_p(s["last"], ahead - 0.04, t - 0.04), _p(s["last"], ahead + 0.04, t + 0.04))
        shape = letters.write(f"{abs(s['move']) * 100:.1f}cm", (0, 0, 0), 0.0)
        shape.translate(FreeCAD.Vector(shape.BoundBox.XLength / 2, 0, 0))
        turn = math.atan2(way[1], way[0])
        if math.cos(turn) < -1e-6:
            turn += math.pi
        shape = Part.makeCompound([shape])
        x, y = _p(s["last"], ahead, out + text * 0.75)
        shape.Placement = FreeCAD.Placement(FreeCAD.Vector(x * k, y * k, z * k), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), math.degrees(turn)))
        words.append(shape)
    return (Part.makeCompound(lines), Part.makeCompound(words)) if lines else None


# ---------------------------------------------------------------- 数量
def tier_rows(walls):
    """段ごとの一覧: [(線, 段, 列の数, 枚数, 前の面が下がる長さ m, 袋と袋のすき間 cm), ...]"""
    out = []
    for n, wall in enumerate(walls, 1):
        for k, rows in enumerate(wall.tiers):
            out.append((n, k + 1, len(rows), sum(len(r["spots"]) for r in rows), round(wall.move * k, 3), round(max(r["gap"] for r in rows) * 100, 1)))
    return out


def conditions(v):
    bag, soil = Sandbag.BAGS[v["bag"]], v["soil_name"]
    return [
        (_t("袋の種類", "Bag"), _t(bag[0], bag[1]), ""), (_t("置ける期間のめやす", "Outdoor life"), _t(*bag[3]), ""),
        (_t("袋の直径", "Bag diameter"), v["size"], "m"), (_t("置いたときの高さ", "Placed height"), v["high"], "m"),
        (_t("1袋に入れる土の量", "Soil per bag"), v["volume"], "m³"), (_t("段数", "Tiers"), v["tiers"], _t("段", "")),
        (_t("勾配", "Slope"), f"1:{v['slope']:g}", ""), (_t("積む高さ", "Height"), round(v["tiers"] * v["high"], 2), "m"),
        (_t("1段ごとに下げる長さ", "Setback per tier"), round(v["slope"] * v["high"] * 100, 1), "cm"),
        (_t("積み方", "Arrangement"), v["shape_name"], ""), (_t("一番上の段の列の数", "Rows on the top tier"), v["rows"], _t("列", "")),
        (_t("土の種類", "Soil"), soil, ""), (_t("地山の乾燥密度", "Dry density in the ground"), v["dry"], "t/m³"),
        (_t("含水比", "Water content"), v["water"], "%"), (_t("土量の変化率 L", "Swell factor L"), v["swell"], ""),
        (_t("袋の中の乾燥密度", "Dry density in the bag"), v["packed"], "t/m³"), (_t("袋の中の湿った密度", "Wet density in the bag"), round(v["wet"], 3), "t/m³"),
        (_t("土のロス", "Soil loss"), v["loss"], "%"), (_t("袋の予備", "Spare bags"), v["spare"], "%"),
    ]


def cautions():
    return [
        _t("安定計算（滑り・転倒・地盤の支持力・水の流れ）は入っていません。別に検討してください。", "Stability (sliding, overturning, bearing, water flow) is not checked. Verify it separately."),
        _t("ずらす長さは、手前の2袋の前の面を結んだ線から測ります。", "Each shift is measured from the line along the faces of the two previous bags."),
    ]


def save_excel(path, walls, v):
    def _rows(rows):
        return [[(a, "label"), (b, "deg" if isinstance(b, (int, float)) else "cell"), (c, "center")] for a, b, c in rows]

    head = [(_t("項目", "Item"), "head"), (_t("数量", "Quantity"), "head"), (_t("単位", "Unit"), "head")]
    lines = [[(_t("大型土のうの数量表", "Large sandbag quantities"), "title")],
             [(_t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}"), "note")], [], head]
    lines += _rows([(_t("線の長さ", "Line length"), round(sum(w.line.length for w in walls), 2), "m")] + Sandbag.quantities(walls, v))
    lines += [[], [(_t("条件", "Conditions"), "bold")], [(_t("項目", "Item"), "head"), (_t("値", "Value"), "head"), (_t("単位", "Unit"), "head")]] + _rows(conditions(v))
    texts = [t for w in walls for part in w.check() for t in part]
    lines += [[]] + [[(t, "note")] for t in list(dict.fromkeys(texts)) + cautions()]
    sheets = [SheetFile.Sheet(_t("数量", "Quantities"), [42, 40, 10], lines, landscape=False)]
    lines = [[(_t("段ごとの枚数", "Bags per tier"), "title")], [], [(n, "head") for n in (
        _t("線", "Line"), _t("段（下から）", "Tier (from the bottom)"), _t("列の数", "Rows"), _t("枚数", "Bags"),
        _t("一番下の段から下げる長さ m", "Setback from the bottom tier, m"), _t("袋と袋のすき間 cm", "Gap between bags, cm"))]]
    lines += [[(a, "center"), (b, "center"), (c, "center"), (d, "deg"), (e, "milli"), (f, "deg")] for a, b, c, d, e, f in tier_rows(walls)]
    sheets.append(SheetFile.Sheet(_t("段ごと", "Tiers"), [8, 16, 10, 10, 28, 20], lines, repeat=3, landscape=False))
    lines = [[(_t("カーブのずらし（前の列）", "Shifts on curves (front row)"), "title")], [(cautions()[1], "note")], [(n, "head") for n in (
        _t("線", "Line"), _t("段（下から）", "Tier"), _t("袋の番号", "Bag no."), _t("始まりからの長さ m", "Distance from start, m"), _t("ずらす長さ cm", "Shift, cm"),
        _t("ずらす向き", "Direction"), _t("袋の中心 X m", "Bag center X, m"), _t("袋の中心 Y m", "Bag center Y, m"))]]
    for n, wall in enumerate(walls, 1):
        for tier in wall.shifts:
            for s in tier:
                if abs(s["move"]) >= 0.0005:
                    way = _t("うしろへ", "back") if s["back"] > 0 else _t("前へ", "forward")
                    lines.append([(n, "center"), (s["tier"] + 1, "center"), (s["bag"] + 1, "center"), (round(s["along"], 2), "deg"), (round(abs(s["move"]) * 100, 1), "strong"),
                                  (way, "center"), (round(float(s["spot"][0]), 3), "metre"), (round(float(s["spot"][1]), 3), "metre")])
    if len(lines) == 3:
        lines.append([(_t("カーブはありません", "No curves"), "cell")])
    sheets.append(SheetFile.Sheet(_t("カーブのずらし", "Shifts"), [8, 14, 12, 22, 16, 14, 18, 18], lines, repeat=3))
    SheetFile.save(path, sheets)


# ---------------------------------------------------------------- 画面
class SandbagDialog(TranslatedDialog):
    def __init__(self, edges, parent=None):
        super(SandbagDialog, self).__init__(parent)
        self.edges, self.walls = edges, []
        self.busy = True
        self.setWindowTitle(_t("大型土のうを積む", "Stack Large Sandbags"))
        self.resize(600, 780)
        layout = QtWidgets.QVBoxLayout(self)
        self.tabs = QtWidgets.QTabWidget()
        layout.addWidget(self.tabs)
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(350)
        self.timer.timeout.connect(self.refresh)
        form = None

        def _page(text):
            nonlocal form
            page = QtWidgets.QWidget()
            form = QtWidgets.QFormLayout(page)
            self.tabs.addTab(page, text)

        def _title(text):
            form.addRow(QtWidgets.QLabel(f"<b>{text}</b>"))

        def _spin(label, value, low, high, step, suffix, decimals=2):
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(decimals)
            spin.setRange(low, high)
            spin.setSingleStep(step)
            spin.setValue(value)
            spin.setSuffix(suffix)
            spin.valueChanged.connect(self._later)
            form.addRow(label, spin)
            return spin

        def _combo(label, texts, work=None):
            box = QtWidgets.QComboBox()
            box.addItems(texts)
            box.currentIndexChanged.connect(work or self._later)
            form.addRow(label, box)
            return box

        _page(_t("袋と積み方", "Bags and stacking"))
        _title(_t("袋", "Bags"))
        self.combo_bag = _combo(_t("袋の種類:", "Bag:"), [_t(b[0], b[1]) for b in Sandbag.BAGS], self.on_bag)
        self.spin_size = _spin(_t("袋の直径:", "Diameter:"), 1.10, 0.5, 2.0, 0.05, " m")
        self.spin_high = _spin(_t("置いたときの高さ（1段の高さ）:", "Placed height (one tier):"), 1.0, 0.3, 2.0, 0.05, " m")
        self.spin_volume = _spin(_t("1袋に入れる土の量:", "Soil per bag:"), 1.0, 0.1, 3.0, 0.05, " m³")
        _title(_t("積み方", "Stacking"))
        self.spin_tiers = _spin(_t("段数:", "Tiers:"), 3, 1, 12, 1, _t(" 段", ""), 0)
        self.spin_slope = _spin(_t("勾配 1:n の n（高さ1に対して下げる長さ）:", "Slope 1:n (setback per unit height):"), 0.5, 0.0, 3.0, 0.1, "")
        self.shapes = [_t("うしろへずらして積む（どの段も同じ列数）", "Step back (same rows on every tier)"),
                       _t("うしろの面を立てる（下の段ほど列が多い）", "Vertical back (more rows below)"),
                       _t("両側に勾配を付ける（堤防・仮締切の形）", "Slope on both sides (levee, cofferdam)")]
        self.combo_shape = _combo(_t("積む形:", "Shape:"), self.shapes)
        self.spin_rows = _spin(_t("一番上の段の列の数:", "Rows on the top tier:"), 1, 1, 10, 1, _t(" 列", ""), 0)
        self.chk_stagger = QtWidgets.QCheckBox(_t("千鳥に積む（1段ごとに半袋ずらす）", "Stagger (half a bag every other tier)"))
        self.chk_stagger.setChecked(True)
        self.chk_stagger.toggled.connect(self._later)
        form.addRow("", self.chk_stagger)
        _title(_t("線", "Line"))
        self.combo_base = _combo(_t("線の位置:", "The line is:"), [
            _t("一番下の段の前の面", "Front face of the bottom tier"), _t("一番下の段の前列の、袋の中心", "Bag centers of the front bottom row")])
        self.combo_back = _combo(_t("うしろ（積み下がる側）:", "Back side (steps back to):"), [
            _t("自動（一周する線は内側、それ以外は進む方向の左）", "Automatic (inside a loop, otherwise left)"),
            _t("進む方向の左", "Left of the line"), _t("進む方向の右", "Right of the line")])
        self.combo_scale = _combo(_t("図面の単位:", "Drawing unit:"), [
            _t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"), _t("1 = 1 m（m単位の図面をそのまま読み込んだ線）", "1 = 1 m (drawing made in meters)")])

        _page(_t("土の状態", "Soil"))
        self.combo_soil = _combo(_t("土の種類（標準の値を入れる）:", "Soil (fills typical values):"),
                                 [_t(s[0], s[1]) for s in Sandbag.SOILS] + [_t("数値で入れる", "Enter values")], self.on_soil)
        self.spin_dry = _spin(_t("地山の乾燥密度:", "Dry density in the ground:"), 1.6, 0.5, 2.5, 0.05, " t/m³")
        self.spin_water = _spin(_t("含水比:", "Water content:"), 13, 0, 200, 1, " %", 1)
        self.spin_swell = _spin(_t("土量の変化率 L（ほぐした土 ÷ 地山）:", "Swell factor L (loose ÷ in ground):"), 1.2, 1.0, 2.0, 0.05, "")
        self.spin_packed = _spin(_t("袋に詰めたときの乾燥密度:", "Dry density in the bag:"), 1.5, 0.5, 2.5, 0.05, " t/m³")
        self.lbl_wet = QtWidgets.QLabel()
        form.addRow(self.lbl_wet)
        _title(_t("見込み", "Allowances"))
        self.spin_loss = _spin(_t("土のロス:", "Soil loss:"), 5, 0, 50, 1, " %", 1)
        self.spin_spare = _spin(_t("袋の予備:", "Spare bags:"), 5, 0, 50, 1, " %", 1)
        self.spin_truck = _spin(_t("ダンプ1台に積む質量:", "Load per truck:"), 10, 1, 40, 1, " t", 1)

        _page(_t("カーブの寸法", "Curve dimensions"))
        self.combo_marks = _combo(_t("寸法線を付ける段:", "Dimension:"), [
            _t("一番下の段だけ", "Bottom tier only"), _t("全部の段", "Every tier"), _t("付けない", "None")])
        self.spin_least = _spin(_t("これより小さいずれは書かない:", "Hide shifts smaller than:"), 1.0, 0.1, 50, 0.5, " cm", 1)
        self.spin_text = _spin(_t("文字の高さ:", "Text height:"), 0.20, 0.03, 2.0, 0.05, " m")
        self.lbl_shift = QtWidgets.QLabel()
        form.addRow(self.lbl_shift)
        note = QtWidgets.QLabel(_t(
            "カーブでは、袋どうしをくっつけたまま、1袋ごとに少しずつ向きを変えます。<br>"
            "寸法は、手前の2袋の前の面を結んだ線から、次の袋の前の面までの長さです。<br>"
            "手前の2袋に水糸か定規を当てて、その分だけ前かうしろへずらして置きます。",
            "On curves the bags stay in contact and turn a little one by one.<br>"
            "Each dimension runs from the line along the faces of the two previous bags<br>to the face of the next bag. Hold a string along the two bags and shift the next one."))
        form.addRow(note)

        self.lbl_result = QtWidgets.QLabel()
        layout.addWidget(self.lbl_result)
        self.lbl_check = QtWidgets.QLabel()
        self.lbl_check.setWordWrap(True)
        layout.addWidget(self.lbl_check)
        layout.addStretch(1)
        buttons = QtWidgets.QHBoxLayout()
        self.btn_ok = QtWidgets.QPushButton(_t("大型土のうを積む", "Stack sandbags"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        self.btn_excel = QtWidgets.QPushButton(_t("数量をExcelに出す", "Export to Excel"))
        self.btn_excel.setStyleSheet("padding: 8px;")
        self.btn_excel.clicked.connect(self.export)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        for button, wide in ((self.btn_ok, 2), (self.btn_excel, 2), (btn_cancel, 1)):
            buttons.addWidget(button, wide)
        layout.addLayout(buttons)
        self.busy = False
        self.combo_bag.setCurrentIndex(1)
        self.refresh()

    def _later(self, *_args):
        if not self.busy:
            self.timer.start()

    def on_bag(self, *_args):
        bag = Sandbag.BAGS[self.combo_bag.currentIndex()]
        self.spin_volume.setValue(bag[4])
        self.spin_high.setValue(bag[5])
        self._later()

    def on_soil(self, *_args):
        i = self.combo_soil.currentIndex()
        if i < len(Sandbag.SOILS):
            for spin, value in zip((self.spin_dry, self.spin_water, self.spin_swell, self.spin_packed), Sandbag.SOILS[i][2:]):
                spin.setValue(value)
        self._later()

    def get_values(self):
        shape = self.combo_shape.currentIndex()
        water, packed = self.spin_water.value(), self.spin_packed.value()
        return {
            "bag": self.combo_bag.currentIndex(), "size": self.spin_size.value(), "high": self.spin_high.value(), "volume": self.spin_volume.value(),
            "tiers": int(self.spin_tiers.value()), "slope": self.spin_slope.value(), "shape": ("parallel", "back", "both")[shape], "shape_name": self.shapes[shape],
            "rows": int(self.spin_rows.value()), "stagger": self.chk_stagger.isChecked(), "base": ("face", "center")[self.combo_base.currentIndex()],
            "back": ("auto", "left", "right")[self.combo_back.currentIndex()], "scale": 1000.0 if self.combo_scale.currentIndex() == 0 else 1.0,
            "soil_name": self.combo_soil.currentText(), "dry": self.spin_dry.value(), "water": water, "swell": self.spin_swell.value(), "packed": packed,
            "wet": packed * (1 + water / 100), "loss": self.spin_loss.value(), "spare": self.spin_spare.value(), "truck": self.spin_truck.value(),
            "marks": ("bottom", "all", "none")[self.combo_marks.currentIndex()], "least": self.spin_least.value(), "text": self.spin_text.value(),
        }

    def refresh(self):
        """設定を変えるたびに、並べ方と数量を計算し直す"""
        v = self.get_values()
        self.spin_least.setEnabled(v["marks"] != "none")
        self.spin_text.setEnabled(v["marks"] != "none")
        self.lbl_wet.setText(_t(f"袋の中の湿った密度: <b>{v['wet']:.2f} t/m³</b>　1袋の質量: <b>{v['volume'] * v['wet']:.2f} t</b>",
                                f"Wet density in the bag: <b>{v['wet']:.2f} t/m³</b>, mass of one bag: <b>{v['volume'] * v['wet']:.2f} t</b>"))
        bad, good, stop = [], [], []
        try:
            self.walls, stop = plan(self.edges, v)
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSandbagWall: {e}\n")
            self.walls, stop = [], [str(e)]
        if not self.walls and not stop:
            stop.append(_t("使える線がありません。", "No usable line was found."))
        text, shift = "", ""
        if self.walls and not stop:
            for wall in self.walls:
                a, b = wall.check()
                bad += a
                good += b
            rows = [(_t("線の長さ", "Line length"), round(sum(w.line.length for w in self.walls), 2), "m"),
                    (_t("積む高さ（1段ごとに下げる長さ）", "Height (setback per tier)"), f"{v['tiers'] * v['high']:.2f} m（{v['slope'] * v['high'] * 100:.0f} cm）", "")]
            rows += Sandbag.quantities(self.walls, v)
            text = "<table>" + "".join(f"<tr><td>{a}　</td><td><b>{b if isinstance(b, str) else format(b, ',')}</b> {c}</td></tr>" for a, b, c in rows) + "</table>"
            moves = [abs(s["move"]) * 100 for w in self.walls for s in w.shifts[0]]
            curved = [m for m in moves if m >= 0.05]
            count = len(shown_shifts(self.walls, v)) if v["marks"] != "none" else 0
            shift = _t(f"一番下の段: カーブでずらす袋 {len(curved)} 枚、ずらす長さは最大 {max(curved):.1f} cm<br>書く寸法: {min(count, MAX_MARKS):,} か所",
                       f"Bottom tier: {len(curved)} bags are shifted, {max(curved):.1f} cm at most<br>Dimensions to draw: {min(count, MAX_MARKS):,}") if curved else _t(
                "カーブはありません。", "There are no curves.")
        self.lbl_result.setText(text)
        self.lbl_shift.setText(shift)
        bad, good = list(dict.fromkeys(bad)), list(dict.fromkeys(good))
        self.lbl_check.setText("<br>".join([f"<span style='color:#c62828;'>{e}</span>" for e in (stop + bad)[:4]] + good[:4]))
        self.btn_ok.setEnabled(bool(self.walls) and not stop)
        self.btn_excel.setEnabled(bool(self.walls) and not stop)

    def export(self):
        self.timer.stop()
        self.refresh()
        if not self.btn_excel.isEnabled():
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("数量をExcelに出す", "Export to Excel"), _t("大型土のうの数量.xlsx", "sandbag_quantities.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            save_excel(path, self.walls, self.get_values())
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSandbagWall: {e}\n")
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(
                f"保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてください。\n{e}",
                f"Could not save. If the file is open in Excel, close it first.\n{e}"))
            return
        self.lbl_check.setText(_t(f"保存しました: {path}", f"Saved: {path}"))

    def accept(self):
        self.timer.stop()
        self.refresh()                  # 入力した直後に押されても、最新の値で調べる
        if self.btn_ok.isEnabled():
            super(SandbagDialog, self).accept()


# ---------------------------------------------------------------- コマンド
class Tool_MakeSandbagWall:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "sandbag_wall.png").replace("\\", "/"),
            "MenuText": "大型土のうを積む",
            "ToolTip": "描いた線に沿って大型土のうを積みます。カーブで袋をずらす長さを寸法線で書き、必要な土量と袋の枚数をExcelに出します",
        }

    def create(self, walls, v):
        doc = FreeCAD.ActiveDocument
        color = Sandbag.BAGS[v["bag"]][6]
        rows = Sandbag.quantities(walls, v)
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("大型土のうを積む", "Stack Large Sandbags"), initial_text=_t("袋を並べています...", "Placing the bags..."))
                with undo_step(doc, "MakeSandbagWall"):
                    box = doc.addObject("App::Part", "SandbagWall")
                    box.Label = _t(f"大型土のう（{v['tiers']}段・{sum(w.bags for w in walls):,}枚）", f"Sandbags ({v['tiers']} tiers, {sum(w.bags for w in walls):,} bags)")
                    box.addProperty("App::PropertyStringList", "Quantities", "Quantities")
                    box.Quantities = [f"{a}: {b} {c}".strip() for a, b, c in rows + conditions(v)]

                    def _add(name, label, shape, paint, flat=False):
                        obj = doc.addObject("Part::Feature", name)
                        obj.Shape = shape
                        obj.Label = label
                        view = getattr(obj, "ViewObject", None)
                        if view is not None:
                            view.LineColor = paint if flat else tuple(min(1.0, c * 0.6) for c in paint)
                            view.LineWidth = 2 if flat else 1
                            if shape.Faces:
                                view.ShapeColor = paint
                                view.DisplayMode = "Shaded"
                        box.addObject(obj)

                    bar.update(10)
                    for n, shape in make_tiers(walls, v):
                        shade = 0.10 * (n % 2)                  # 段の境が見えるように、1段おきに少し明るくする
                        _add("SandbagTier", _t(f"{n + 1}段目", f"Tier {n + 1}"), shape, tuple(min(1.0, c + shade) for c in color))
                    if v["marks"] != "none":
                        bar.update(80, _t("カーブの寸法を書いています...", "Drawing the dimensions..."))
                        marks = make_marks(walls, v)
                        if marks:
                            _add("SandbagShiftLines", _t("ずらす長さの寸法線", "Shift dimension lines"), marks[0], RED, True)
                            _add("SandbagShiftText", _t("ずらす長さ（cm）", "Shift (cm)"), marks[1], RED, True)
                    bar.update(95, _t("画面を更新しています...", "Updating the view..."))
                    doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSandbagWall: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"大型土のうを積めませんでした。\n{e}", f"The sandbags could not be created.\n{e}"))
            return None
        return rows

    def Activated(self):
        edges = selected_edges() if FreeCAD.ActiveDocument else []
        if not edges:
            QtWidgets.QMessageBox.information(None, _t("線を選んでください", "Select a line"), _t(
                "大型土のうを並べたい線を選んでから、もう一度押してください。\n\n"
                "使える線:\n"
                "・ドラフトの線、連続線、円、円弧、スプライン\n"
                "・スケッチの線\n"
                "・読み込んだDXFなどの線（レイヤーやグループごと選べます）",
                "Select the line for the sandbags, then run this tool again.\n\n"
                "You can use:\n"
                "- Draft lines, wires, circles, arcs and splines\n"
                "- Sketch lines\n"
                "- Lines imported from DXF and other files (a whole layer or group is fine)"))
            return
        dlg = SandbagDialog(edges, parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        rows = self.create(dlg.walls, dlg.get_values())
        if not rows:
            return
        gui_doc = FreeCADGui.ActiveDocument
        if gui_doc is not None and hasattr(gui_doc.ActiveView, "fitAll"):
            gui_doc.ActiveView.fitAll()
        QtWidgets.QMessageBox.information(None, _t("大型土のうを積みました", "Sandbags stacked"), "\n".join(f"{a}: {b:,} {c}" for a, b, c in rows) + "\n\n" + _t(
            "数量は、モデル一覧の「大型土のう」のプロパティにも残ります。\n安定計算は入っていません。別に検討してください。",
            "The quantities are also stored in the properties of the model.\nStability is not checked. Verify it separately."))


FreeCADGui.addCommand("Construction_MakeSandbagWall", Tool_MakeSandbagWall())

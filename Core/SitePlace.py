# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SitePlace.py
"""詰所・トイレ・保安施設を選んで置く画面と、立体を作る働き（3つのボタンで共通）"""
import math

import FreeCAD
import FreeCADGui
import Part

import Core.Progress as Progress
import Core.RoadGeometry as RoadGeometry
import Core.SiteKit as SiteKit
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step
from Tool.Construction.MakePathRoad import edge_points, selected_edges
from Tool.Construction.MakeSignBoard import listed, places, save_excel

MAX_ITEMS = 400
FRONTS = {"right": 0.0, "left": math.pi, "ahead": math.pi / 2, "back": -math.pi / 2}
_icons = {}


def picture(kit, w, h, turn=-32.0):
    """見本の絵"""
    data = SiteKit.render(kit, w, h, turn).tobytes()
    return QtGui.QPixmap.fromImage(QtGui.QImage(data, w, h, 3 * w, QtGui.QImage.Format_RGB888).copy())


# ---------------------------------------------------------------- 立体
def _polygon(points):
    points = [FreeCAD.Vector(*p) for p in points]
    points = [p for p, q in zip(points, points[1:] + points[:1]) if (p - q).Length > 1e-6]      # 同じ点が続くと作れない
    return Part.makePolygon(points + points[:1])


def shapes_of(kit):
    """部品の集まりを、名前と色ごとの形にする: [(名前, 色, 形), ...]"""
    out = {}
    for name, color, kind, data in kit.parts:
        try:
            if kind == "box":
                x0, y0, z0, x1, y1, z1 = data
                shape = Part.makeBox(x1 - x0, y1 - y0, z1 - z0, FreeCAD.Vector(x0, y0, z0))
            elif kind == "rod":
                a, b, r, r2 = data
                a, b = FreeCAD.Vector(*a), FreeCAD.Vector(*b)
                shape = Part.makeCylinder(r, (b - a).Length, a, b - a) if abs(r - r2) < 1e-6 else Part.makeCone(r, r2, (b - a).Length, a, b - a)
            else:
                points, holes, way = data
                shape = Part.makeFace([_polygon(points)] + [_polygon(q) for q in holes], "Part::FaceMakerBullseye") if holes else Part.Face(_polygon(points))
                if any(abs(c) > 1e-9 for c in way):
                    shape = shape.extrude(FreeCAD.Vector(*way))
        except Exception as e:                          # 部品が1つ作れなくても、残りは作る
            FreeCAD.Console.PrintLog(f"SitePlace: {name}: {e}\n")
            continue
        out.setdefault((name, tuple(color)), []).append(shape)
    return [(name, color, Part.makeCompound(shapes)) for (name, color), shapes in out.items()]


# ---------------------------------------------------------------- 並べ方
def _runs(points, closed):
    """折れ線を、角（30度より急な所）で切る"""
    points = [p for i, p in enumerate(points) if i == 0 or math.dist(p[:2], points[i - 1][:2]) > 1.0]
    out, now = [], points[:1]
    for i in range(1, len(points)):
        now.append(points[i])
        if i + 1 < len(points):
            a = math.atan2(points[i][1] - points[i - 1][1], points[i][0] - points[i - 1][0])
            b = math.atan2(points[i + 1][1] - points[i][1], points[i + 1][0] - points[i][0])
            if abs((b - a + math.pi) % math.tau - math.pi) > math.radians(30):
                out.append(now)
                now = [points[i]]
    return out + [now] if len(now) > 1 else out


def along(edges, unit, scale):
    """線に沿って、すき間なく並べる: [(x, y, z, 向き, 1つの幅, 列の終わりか), ...]（mm）"""
    k = 1.0 if scale == 1000.0 else 1000.0
    lines = [[(p[0] * k, p[1] * k, p[2] * k) for p in edge_points(e, 20.0 / k)] for e in edges]
    out = []
    for points, _ways, closed in RoadGeometry.join_edges(lines, 10.0):
        for run in _runs(points, closed):
            away = [0.0]
            for a, b in zip(run, run[1:]):
                away.append(away[-1] + math.dist(a[:2], b[:2]))
            n = max(1, math.ceil(away[-1] / unit - 0.02))
            if len(out) + n > MAX_ITEMS:
                return out + [None] * (MAX_ITEMS + 1 - len(out))
            spots, i = [], 0
            for j in range(n + 1):
                s = away[-1] * j / n
                while i < len(run) - 2 and away[i + 1] < s:
                    i += 1
                t = min(1.0, max(0.0, (s - away[i]) / max(away[i + 1] - away[i], 1e-9)))
                spots.append(tuple(run[i][c] + (run[i + 1][c] - run[i][c]) * t for c in range(3)))
            for j, (a, b) in enumerate(zip(spots, spots[1:])):
                out.append(tuple((p + q) / 2 for p, q in zip(a, b)) + (math.atan2(b[1] - a[1], b[0] - a[0]), math.dist(a[:2], b[:2]), j == n - 1))
    return out


def spots_of(item, v):
    """置く場所: ([(x, y, z, 向き, 幅 か None, 列の終わりか), ...], 説明)"""
    turn = FRONTS[v["face"]] + math.radians(v["turn"])
    edges = selected_edges() if FreeCAD.ActiveDocument and FreeCADGui.Selection.getSelectionEx() else []
    if item.line and edges and v["way"] == "fill":
        found = along(edges, v["size"][0], v["scale"])
        if v["face"] not in ("right", "left"):
            turn = math.radians(v["turn"])
        out = []
        for s in found:
            if s is None:
                out.append(s)
                continue
            x, y, z, way, wide, last = s
            side = v["side"] * 1000
            out.append((x - math.sin(way) * side, y + math.cos(way) * side, z, way + turn, wide, last or abs(turn) > 1))
        return out, _t(f"選んだ線に沿って、すき間なく {len(found)} 個", f"{len(found)} in a row along the selected lines")
    base, text = places(dict(v, way="one" if v["way"] == "one" else "many"))
    out = []
    many, step = v["count"], v["size"][0] + v["gap"] * 1000
    from_line = bool(edges)
    for x, y, z, way in base:
        a = (way if from_line else 0.0) + turn
        side = v["side"] * 1000
        x, y = x - math.sin(way) * side, y + math.cos(way) * side
        for j in range(many):
            t = (j - (many - 1) / 2) * step
            out.append((x + math.cos(a) * t, y + math.sin(a) * t, z, a, None, True))
    if many > 1:
        text += _t(f"、横に {many} 個ずつ（合計 {len(out)} 個）", f", {many} side by side ({len(out)} in total)")
    return out, text


def options_text(item, v):
    """設定を、数量表に書く言葉にする"""
    out = []
    for key, ja, en, value in item.extra:
        now = v["options"].get(key)
        if isinstance(value, bool):
            if now:
                out.append(_t(ja, en))
        elif str(now).strip():
            out.append(str(now) if key == "name" else f"{_t(ja, en)}: {_t(str(now), SiteKit.WORDS.get(now, str(now)))}")
    return " / ".join(out)


def create(item, group, v, title):
    """選んだ物を図面に作る。戻り値: できた物 か None"""
    doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Site")
    k = v["scale"] / 1000.0
    spots, _text = spots_of(item, v)
    try:
        with Progress.ProgressManager() as bar:
            bar.start(title=title, initial_text=_t("形を作っています...", "Creating the shapes..."))
            with undo_step(doc, "SitePlace"):
                made, parts = {}, {}
                for n, (x, y, z, a, wide, last) in enumerate(spots):
                    key = (round(wide or v["size"][0], 1), last)
                    if key not in made:                 # 同じ幅の物は、形を使い回す
                        size = (key[0],) + tuple(v["size"][1:])
                        made[key] = shapes_of(item.build(size, dict(v["options"], last=last)))
                    place = FreeCAD.Placement(FreeCAD.Vector(x * k, y * k, z * k), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), math.degrees(a)))
                    for name, color, shape in made[key]:
                        if k != 1.0:
                            shape = shape.copy()
                            shape.scale(k)
                        one = Part.makeCompound([shape])
                        one.Placement = place
                        parts.setdefault((name, color), []).append(one)
                    if n % 20 == 0:
                        bar.update(5 + 60 * n // len(spots))
                box = doc.addObject("App::Part", "SiteFacility")
                name = _t(item.ja, item.en)
                box.Label = name + (_t(f"（{len(spots)}個）", f" ({len(spots)})") if len(spots) > 1 else "")
                box.addProperty("App::PropertyStringList", "SignFacts", "Schedule")
                w, d, h = v["size"]
                box.SignFacts = [group, name, options_text(item, v), f"{w:.0f} × {d:.0f} × {h:.0f}", "", str(len(spots))]
                for n, ((label, color), shapes) in enumerate(parts.items()):
                    obj = doc.addObject("Part::Feature", "SitePart")
                    obj.Shape, obj.Label = Part.makeCompound(shapes), _t(label, SiteKit.PARTS.get(label, label))
                    view = getattr(obj, "ViewObject", None)
                    if view is not None:
                        view.ShapeColor, view.LineColor, view.LineWidth = color, tuple(c * 0.6 for c in color), 1
                        if label == "窓":
                            view.Transparency = 50
                        if not obj.Shape.Solids:
                            view.DisplayMode = "Shaded"
                    box.addObject(obj)
                    bar.update(65 + 30 * n // len(parts))
                doc.recompute()
    except Exception as e:
        FreeCAD.Console.PrintError(f"SitePlace: {e}\n")
        QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"作れませんでした。\n{e}", f"Could not create.\n{e}"))
        return None
    return box


# ---------------------------------------------------------------- 画面
class PlaceDialog(TranslatedDialog):
    """items = [Item, ...]、groups = [(鍵, 日本語, 英語), ...]"""
    def __init__(self, items, groups, title, parent=None):
        super(PlaceDialog, self).__init__(parent)
        self.setWindowTitle(title)
        self.resize(1060, 760)
        self.items, self.groups, self.item, self.shown, self.busy = items, groups, None, [], True
        self.kept, self.view_turn = {}, -32.0
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.refresh)
        self.icon_timer = QtCore.QTimer(self)
        self.icon_timer.setInterval(0)
        self.icon_timer.timeout.connect(self.more_icons)
        whole = QtWidgets.QVBoxLayout(self)
        columns = QtWidgets.QHBoxLayout()
        whole.addLayout(columns, 1)
        side = QtWidgets.QVBoxLayout()
        columns.addLayout(side, 5)
        self.combo_group = QtWidgets.QComboBox()
        self.combo_group.addItems([_t(f"すべて（{len(items)} 種類）", f"All ({len(items)})")] + [f"{_t(ja, en)}（{sum(i.group == key for i in items)}）" for key, ja, en in groups])
        self.combo_group.setVisible(len(groups) > 1)
        side.addWidget(self.combo_group)
        self.list = QtWidgets.QListWidget()
        self.list.setViewMode(QtWidgets.QListView.IconMode)
        self.list.setResizeMode(QtWidgets.QListView.Adjust)
        self.list.setMovement(QtWidgets.QListView.Static)
        self.list.setIconSize(QtCore.QSize(128, 98))
        self.list.setGridSize(QtCore.QSize(148, 156))
        self.list.setWordWrap(True)
        side.addWidget(self.list, 1)

        side = QtWidgets.QVBoxLayout()
        columns.addLayout(side, 5)
        self.lbl_picture = QtWidgets.QLabel()
        self.lbl_picture.setAlignment(QtCore.Qt.AlignCenter)
        side.addWidget(self.lbl_picture)
        row = QtWidgets.QHBoxLayout()
        side.addLayout(row)
        for text, step in ((_t("← 回して見る", "← Turn"), 30.0), (_t("回して見る →", "Turn →"), -30.0)):
            button = QtWidgets.QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(lambda *_a, s=step: self.spin_view(s))
            row.addWidget(button)
        self.lbl_name = QtWidgets.QLabel()
        side.addWidget(self.lbl_name)
        self.tabs = QtWidgets.QTabWidget()
        side.addWidget(self.tabs, 1)

        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.tabs.addTab(page, _t("大きさと種類", "Size and options"))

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

        def _combo(label, texts):
            box = QtWidgets.QComboBox()
            box.addItems(texts)
            box.currentIndexChanged.connect(self._later)
            form.addRow(label, box)
            return box

        self.spin_w = _spin(_t("幅:", "Width:"), 1000, 50, 40000, 100, " mm", 0)
        self.spin_d = _spin(_t("奥行き:", "Depth:"), 1000, 20, 30000, 100, " mm", 0)
        self.spin_h = _spin(_t("高さ:", "Height:"), 1000, 5, 15000, 100, " mm", 0)
        self.btn_reset = QtWidgets.QPushButton(_t("大きさを元に戻す", "Reset the size"))
        self.btn_reset.setAutoDefault(False)
        self.btn_reset.clicked.connect(self.reset)
        form.addRow("", self.btn_reset)
        self.rows = []                                  # 種類ごとの設定の欄（見出し, 選ぶ欄, 文字の欄, チェック）
        for _i in range(5):
            label, box, edit, check = QtWidgets.QLabel(), QtWidgets.QComboBox(), QtWidgets.QLineEdit(), QtWidgets.QCheckBox()
            box.currentIndexChanged.connect(self._later)
            edit.textChanged.connect(self._later)
            check.toggled.connect(self._later)
            form.addRow(label, box)
            form.addRow(edit)
            form.addRow(check)
            self.rows.append((label, box, edit, check))

        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.tabs.addTab(page, _t("置く場所", "Placement"))
        self.lbl_place = QtWidgets.QLabel()
        form.addRow(self.lbl_place)
        self.combo_way = _combo(_t("線を選んだとき:", "On a line:"), [_t("線に沿って、すき間なく並べる", "Fill the line without gaps"), _t("間をあけて、くり返し置く", "Repeat at intervals"), _t("線の始まりに1か所だけ置く", "One place at the start")])
        self.spin_first = _spin(_t("線の始まりから最初の1つまで:", "Start to the first:"), 0.0, 0.0, 100000.0, 1.0, " m")
        self.spin_pitch = _spin(_t("くり返す間隔:", "Interval:"), 10.0, 0.3, 10000.0, 1.0, " m")
        self.spin_side = _spin(_t("線から横へ離す（左がプラス）:", "Offset from the line (left is +):"), 0.0, -100.0, 100.0, 0.5, " m")
        self.spin_count = _spin(_t("1か所に、横に並べる数:", "Side by side at each place:"), 1, 1, 30, 1, _t(" 個", ""), 0)
        self.spin_gap = _spin(_t("となりとの間:", "Gap between them:"), 0.1, 0.0, 50.0, 0.1, " m")
        self.combo_face = _combo(_t("正面の向き:", "Front faces:"), [
            _t("線の右側（点のときは図面の下）", "Right of the line (down for points)"), _t("線の左側（点のときは図面の上）", "Left of the line (up for points)"),
            _t("線の進む向き（点のときは図面の右）", "Along the line (right for points)"), _t("線の始まりの向き（点のときは図面の左）", "Back along the line (left for points)")])
        self.spin_turn = _spin(_t("さらに回す角度（左回り）:", "Extra rotation (counterclockwise):"), 0.0, -180.0, 180.0, 5.0, "°", 1)
        self.combo_scale = _combo(_t("図面の単位:", "Drawing unit:"), ["1 = 1 mm", "1 = 1 m"])
        form.addRow(QtWidgets.QLabel(_t("先に図面の点か線を選んでから、このボタンを押すと、そこに置けます。<br>何も選ばないと、原点に置きます。",
                                       "Select points or lines before opening this tool to place items there.<br>With no selection, the item goes to the origin.")))
        note = QtWidgets.QLabel(_t("大きさは、よくある製品の寸法のめやすです。使う製品に合わせて直してください。形は簡略に描いています。",
                                   "Sizes are typical values. Adjust them to the product you use. Shapes are simplified."))
        note.setWordWrap(True)
        note.setStyleSheet("color: #666;")
        whole.addWidget(note)
        self.lbl_state = QtWidgets.QLabel()
        self.lbl_state.setWordWrap(True)
        whole.addWidget(self.lbl_state)
        row = QtWidgets.QHBoxLayout()
        whole.addLayout(row)
        self.btn_ok = QtWidgets.QPushButton(_t("図面に置く", "Place in the drawing"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        self.btn_excel = QtWidgets.QPushButton(_t("置いてある物の数量をExcelに出す", "Export the schedule to Excel"))
        self.btn_excel.setStyleSheet("padding: 8px;")
        self.btn_excel.clicked.connect(self.export)
        self.btn_excel.setEnabled(bool(listed(FreeCAD.ActiveDocument)))
        btn_cancel = QtWidgets.QPushButton(_t("閉じる", "Close"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        for button, wide in ((self.btn_ok, 3), (self.btn_excel, 2), (btn_cancel, 1)):
            button.setAutoDefault(False)
            row.addWidget(button, wide)
        self.combo_group.currentIndexChanged.connect(self.fill)
        self.list.currentRowChanged.connect(self.choose)
        self.finished.connect(self.halt)
        self.busy = False
        self.fill()

    def _later(self, *_args):
        if not self.busy:
            self.timer.start()

    def halt(self, *_args):
        self.timer.stop()
        self.icon_timer.stop()

    def spin_view(self, step):
        self.view_turn = (self.view_turn + step) % 360.0
        self.refresh()

    # ---- 一覧
    def fill(self, *_args):
        i = self.combo_group.currentIndex()
        self.shown = [s for s in self.items if i <= 0 or s.group == self.groups[i - 1][0]]
        self.busy = True
        self.list.clear()
        for s in self.shown:
            item = QtWidgets.QListWidgetItem(_t(s.ja, s.en))
            item.setToolTip(_t(s.ja, s.en))
            item.setSizeHint(QtCore.QSize(144, 152))
            if s.key in _icons:
                item.setIcon(_icons[s.key])
            self.list.addItem(item)
        self.busy = False
        self.icon_timer.start()
        self.list.setCurrentRow(0)
        self.choose(0)

    def more_icons(self):
        """一覧の小さい絵を、1つずつ描く（画面を待たせないように）"""
        for n, s in enumerate(self.shown):
            if s.key not in _icons:
                try:
                    _icons[s.key] = QtGui.QIcon(picture(s.build(), 128, 98))
                except Exception as e:
                    FreeCAD.Console.PrintLog(f"SitePlace: {s.key}: {e}\n")
                    _icons[s.key] = QtGui.QIcon()
                item = self.list.item(n)
                if item is not None:
                    item.setIcon(_icons[s.key])
                return
        self.icon_timer.stop()

    def keep(self):
        """選び直しても、直した大きさと設定を覚えておく"""
        if self.item is not None:
            self.kept[self.item.key] = (self.size_now(), self.options())

    def choose(self, row, *_args):
        if self.busy or not 0 <= row < len(self.shown):
            return
        self.keep()
        self.item = self.shown[row]
        size, options = self.kept.get(self.item.key, (self.item.size, self.item.defaults()))
        self.busy = True
        for spin, value in zip((self.spin_w, self.spin_d, self.spin_h), size):
            spin.setValue(value)
        for n, (label, box, edit, check) in enumerate(self.rows):
            kind = None
            if n < len(self.item.extra):
                key, ja, en, value = self.item.extra[n]
                kind = "check" if isinstance(value, bool) else "box" if isinstance(value, list) else "edit"
                now = options.get(key, value)
                if kind == "check":
                    check.setText(_t(ja, en))
                    check.setChecked(bool(now))
                elif kind == "box":
                    label.setText(_t(ja, en) + ":")
                    box.clear()
                    box.addItems([_t(x, SiteKit.WORDS.get(x, x)) for x in value])
                    box.setCurrentIndex(value.index(now) if now in value else 0)
                else:
                    label.setText(_t(ja, en) + ":")
                    now = str(now[0] if isinstance(now, tuple) else now)
                    edit.setText(_t(now, SiteKit.TITLES.get(now, now)))
            label.setVisible(kind in ("box", "edit"))
            box.setVisible(kind == "box")
            edit.setVisible(kind == "edit")
            check.setVisible(kind == "check")
        self.combo_way.setCurrentIndex(0 if self.item.line else 1)
        self.busy = False
        self.refresh()

    def reset(self, *_args):
        if self.item is not None:
            for spin, value in zip((self.spin_w, self.spin_d, self.spin_h), self.item.size):
                spin.setValue(value)
            self.refresh()

    # ---- 設定
    def size_now(self):
        return self.spin_w.value(), self.spin_d.value(), self.spin_h.value()

    def options(self):
        out = {}
        for (key, _ja, _en, value), (_label, box, edit, check) in zip(self.item.extra, self.rows):
            out[key] = check.isChecked() if isinstance(value, bool) else value[max(0, box.currentIndex())] if isinstance(value, list) else str(edit.text())
        return out

    def get_values(self):
        way = ("fill", "many", "one")[self.combo_way.currentIndex()]
        return {
            "size": self.size_now(), "options": self.options(), "way": "many" if way == "fill" and not self.item.line else way, "first": self.spin_first.value(),
            "pitch": self.spin_pitch.value(), "side": self.spin_side.value(), "count": int(self.spin_count.value()), "gap": self.spin_gap.value(),
            "face": ("right", "left", "ahead", "back")[self.combo_face.currentIndex()], "turn": self.spin_turn.value(),
            "scale": 1000.0 if self.combo_scale.currentIndex() == 0 else 1.0,
        }

    def refresh(self):
        if self.item is None:
            return
        v = self.get_values()
        self.spin_first.setEnabled(v["way"] != "fill")
        self.spin_pitch.setEnabled(v["way"] == "many")
        ok, text = True, ""
        try:
            self.lbl_picture.setPixmap(picture(self.item.build(v["size"], v["options"]), 470, 320, self.view_turn))
            w, d, h = v["size"]
            tsubo = _t(f"　床 {w * d / 1e6:.1f} m²（{w * d / 1e6 * 0.3025:.1f} 坪）", f", floor {w * d / 1e6:.1f} m²") if self.item.group == "house" else ""
            self.lbl_name.setText(f"<b>{_t(self.item.ja, self.item.en)}</b>　{w:,.0f} × {d:,.0f} × {h:,.0f} mm{tsubo}")
            spots, text = spots_of(self.item, v)
            self.lbl_place.setText(f"<b>{text}</b>")
            if len(spots) > MAX_ITEMS:
                ok, text = False, _t(f"一度に置けるのは {MAX_ITEMS} 個までです。線を分けるか、間を広げてください。", f"The limit is {MAX_ITEMS} items at once. Split the line or widen the interval.")
            elif not spots:
                ok, text = False, _t("線が短くて、置く場所がありません。", "The line is too short.")
        except Exception as e:
            FreeCAD.Console.PrintError(f"SitePlace: {e}\n")
            ok, text = False, str(e)
        self.lbl_state.setText(text if ok else f"<span style='color:#c62828;'>{text}</span>")
        self.btn_ok.setEnabled(ok)

    def export(self, *_args):
        rows = listed(FreeCAD.ActiveDocument)
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("数量をExcelに出す", "Export to Excel"), _t("保安施設の数量表.xlsx", "site_schedule.xlsx"), "Excel (*.xlsx)")
        if not path or not rows:
            return
        path = path if path.lower().endswith(".xlsx") else path + ".xlsx"
        try:
            save_excel(path, rows)
        except Exception as e:
            FreeCAD.Console.PrintError(f"SitePlace: {e}\n")
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(f"保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてください。\n{e}", f"Could not save. If the file is open in Excel, close it first.\n{e}"))
            return
        self.lbl_state.setText(_t(f"保存しました: {path}", f"Saved: {path}"))

    def accept(self):
        self.timer.stop()
        self.refresh()                                  # 入力した直後に押されても、最新の値で置く
        if self.btn_ok.isEnabled():
            super(PlaceDialog, self).accept()


def run(items, groups, title):
    """ボタンが押されたときの流れ"""
    dlg = PlaceDialog(items, groups, title, FreeCADGui.getMainWindow())
    start = getattr(dlg, "exec", None) or dlg.exec_
    if start() != QtWidgets.QDialog.Accepted:
        return
    group = next((_t(ja, en) for key, ja, en in groups if key == dlg.item.group), "")
    if create(dlg.item, group, dlg.get_values(), title) is None:
        return
    gui_doc = FreeCADGui.ActiveDocument
    if gui_doc is not None and hasattr(gui_doc.ActiveView, "fitAll"):
        gui_doc.ActiveView.fitAll()

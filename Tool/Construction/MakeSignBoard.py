# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeSignBoard.py
"""工事看板・交通標識・立入禁止・産廃・法令の掲示などの看板を選んで、図面に置く"""
import datetime
import math
import os

import FreeCAD
import FreeCADGui
import Part

import Core.CurveMirror as CurveMirror
import Core.Progress as Progress
import Core.RoadGeometry as RoadGeometry
import Core.SheetFile as SheetFile
import Core.SignArt as Art
import Core.SignBoard as SignBoard
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.PointSnap import world_shape
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.TextShape import face_of
from Core.Undo import undo_step
from Tool.Construction.MakePathRoad import edge_points, selected_edges

PLATE, STEP = 3.0, 0.8                          # 板の厚さと、重なる色どうしのすき間（mm）
PIPE, POLE = 48.6, 60.5
MAX_SIGNS, ROWS = 500, 13
MOUNTS = ("stand", "legs", "pole", "none")
HEIGHTS = {"stand": 0.10, "legs": 1.00, "pole": 1.80, "none": 0.0}
FACES = ("ahead", "back", "left", "right")
FIXINGS = ("pole", "none")                      # カーブミラーの取り付け方
_icons = {}


def names_of(sign):
    return _t(sign.ja, sign.en)


# ---------------------------------------------------------------- 画面に描く
def picture(board, w, h, back=(236, 240, 242)):
    """看板を、w × h の絵にする"""
    image = QtGui.QPixmap(w, h)
    image.fill(QtGui.QColor(*back))
    painter = QtGui.QPainter(image)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        k = min((w - 6) / board.w, (h - 6) / board.h)
        x0, y0 = (w - board.w * k) / 2, (h + board.h * k) / 2
        painter.setPen(QtCore.Qt.NoPen)
        for color, shapes in board.ink:
            painter.setBrush(QtGui.QColor(*(round(c * 255) for c in color)))
            for outer, holes in shapes:
                path = QtGui.QPainterPath()
                for loop in [outer] + holes:
                    path.addPolygon(QtGui.QPolygonF([QtCore.QPointF(x0 + p[0] * k, y0 - p[1] * k) for p in loop]))
                    path.closeSubpath()
                painter.drawPath(path)
    except Exception as e:
        FreeCAD.Console.PrintLog(f"MakeSignBoard: {e}\n")
    finally:
        painter.end()
    return image


# ---------------------------------------------------------------- 形
def sign_shapes(board, scale):
    """看板の板と、色ごとの面: (板, [(色, 形), ...])。板の左下が原点で、+Z が表（mm）"""
    def _p(loop):
        return [(p[0] * scale, p[1] * scale) for p in loop]

    plate = face_of(_p(board.outline)).extrude(FreeCAD.Vector(0, 0, -PLATE))
    colors = {}
    for level, color, shapes in Art.layers(board):
        for outer, holes in shapes:
            if abs(Art.area(outer)) * scale * scale < 0.5:
                continue
            try:
                colors.setdefault(color, []).append(face_of(_p(outer), [_p(q) for q in holes], STEP * (level + 0.25)))
            except Exception as e:                      # 1つの形が作れなくても、残りは作る
                FreeCAD.Console.PrintLog(f"MakeSignBoard: {e}\n")
    return plate, [(c, Part.makeCompound(faces)) for c, faces in colors.items()]


def _bar(a, b, thick, square=False):
    """a から b への棒"""
    a, b = FreeCAD.Vector(*a), FreeCAD.Vector(*b)
    way = b - a
    if not square:
        return Part.makeCylinder(thick / 2, way.Length, a, way)
    bar = Part.makeBox(thick, thick, way.Length, FreeCAD.Vector(-thick / 2, -thick / 2, 0))
    bar.Placement = FreeCAD.Placement(a, FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), way))
    return bar


def mount_shape(kind, w, low, high):
    """支える物。看板の表は -Y の向き、板の中心が X = 0。low, high = 板の下と上の高さ（mm）"""
    back = PLATE + 1
    if kind == "stand":                                 # 鉄の枠と、うしろの足
        t = 25.0
        y = back + t / 2
        parts = [_bar((s * (w / 2 - t / 2), y, 0), (s * (w / 2 - t / 2), y, high), t, True) for s in (1, -1)]
        parts += [_bar((-w / 2 + t, y, z), (w / 2 - t, y, z), t, True) for z in (low + t / 2, high - t / 2)]
        lean = high * 0.42
        parts += [_bar((s * (w / 2 - t * 2), y + t, high * 0.92), (s * (w / 2 - t * 2), y + lean, 0), t, True) for s in (1, -1)]
        return Part.makeCompound(parts + [_bar((-w / 2 + t * 2, y + lean * 0.86, high * 0.13), (w / 2 - t * 2, y + lean * 0.86, high * 0.13), t, True)])
    if kind == "legs":                                  # 単管2本と、横の単管
        y = back + PIPE * 1.5
        half = max(w / 2 - 80, w * 0.3)
        parts = [_bar((s * half, y, -500), (s * half, y, high + 60), PIPE) for s in (1, -1)]
        gap = min(120.0, (high - low) / 4)
        return Part.makeCompound(parts + [_bar((-w / 2 - 60, back + PIPE / 2, z), (w / 2 + 60, back + PIPE / 2, z), PIPE) for z in (low + gap, high - gap)])
    if kind == "pole":                                  # 標識の柱
        y = back + POLE / 2
        spots = (0.0,) if w <= 1000 else (-w / 2 + 250, w / 2 - 250)
        parts = []
        for x in spots:
            parts += [_bar((x, y, -600), (x, y, high + 50), POLE), Part.makeSphere(POLE / 2, FreeCAD.Vector(x, y, high + 50))]
        return Part.makeCompound(parts)
    return None


def mirror_size(mirror):
    w, h = mirror["face"]
    one = f"φ{w:.0f}" if w == h else f"{w:.0f} × {h:.0f}"
    return one if mirror["count"] == 1 else _t(f"{one}（2面）", f"{one} (x2)")


def sign_pieces(v):
    """看板の部品: [(名前, 形（地面の中心が原点、表は -Y）, 色), ...]"""
    sign, stand = v["sign"], FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), 90)
    pieces = []

    def _add(name, board, s, x, y, z):
        plate, colors = sign_shapes(board, s)
        set_up = FreeCAD.Placement(FreeCAD.Vector(x, y, z), stand)
        for label, shape, color in [(_t("板", "Plate"), plate, (0.80, 0.81, 0.83))] + [(name, shape, color) for color, shape in colors]:
            shape.Placement = set_up
            pieces.append((label, Part.makeCompound([shape]), color))

    if sign.mirror:
        pieces += CurveMirror.pieces(sign.mirror, v)
        text = str(v["words"].get("text", sign.fields[0][3]))
        spot = CurveMirror.board_place(sign.mirror, v)
        if text.strip() and spot:
            _add(_t("注意板", "Notice plate"), SignBoard.notice_board(text), 1.0, *spot)
        return pieces
    boards = [(sign, sign.draw(v["words"]), v["size"])]
    if v["plate"]:
        boards.append((v["plate"][0], v["plate"][0].draw(v["plate"][1]), v["size"]))
    low = v["high"] * 1000
    tall = sum(b.h * s for _s, b, s in boards) + 20 * (len(boards) - 1)
    top = low + tall
    for item, board, s in boards:
        _add(names_of(item), board, s, -board.w * s / 2, 0, top - board.h * s)
        top -= board.h * s + 20
    legs = mount_shape(v["mount"], max(b.w * s for _s, b, s in boards), low, low + tall)
    if legs is not None:
        pieces.append((_t("支える物", "Mount"), legs, (0.55, 0.57, 0.60) if v["mount"] != "pole" else (0.90, 0.91, 0.92)))
    return pieces


# ---------------------------------------------------------------- 置く場所
def places(v):
    """置く場所の一覧: ([(x, y, z, 向き), ...]（mm。向きは、見る人が進む方向のラジアン）, 説明)"""
    k = 1.0 if v["scale"] == 1000.0 else 1000.0         # 図面の1を mm にする
    spots, chosen = [], FreeCADGui.Selection.getSelectionEx() if FreeCAD.ActiveDocument else []
    for s in chosen:
        shape = world_shape(s.Object)
        if shape is None:
            continue
        names = [n.split(".")[-1] for n in (s.SubElementNames or ()) if n.split(".")[-1].startswith("Vertex")]
        if names:
            spots += [shape.getElement(n).Point for n in names]
        elif not shape.Edges and shape.Vertexes:
            spots += [p.Point for p in shape.Vertexes]
    if spots:
        return [(p.x * k, p.y * k, p.z * k, math.radians(90)) for p in spots], _t(f"選んだ点 {len(spots)} か所", f"{len(spots)} selected point(s)")
    edges = selected_edges() if chosen else []
    if not edges:
        return [(0.0, 0.0, 0.0, math.radians(90))], _t("原点に1枚（点や線を選んでから開くと、そこに並びます）", "One at the origin (select points or lines first to place along them)")
    runs = [[(p[0] * k, p[1] * k, p[2] * k) for p in e] for e in (edge_points(e, 20.0 / k) for e in edges)]
    out = []
    chains = RoadGeometry.join_edges(runs, 10.0)
    for points, _ways, _closed in chains:
        away = [0.0]
        for a, b in zip(points, points[1:]):
            away.append(away[-1] + math.dist(a[:2], b[:2]))
        s = v["first"] * 1000
        while s <= away[-1] + 1e-6 and len(out) <= MAX_SIGNS:
            i = min(max(0, sum(d <= s + 1e-9 for d in away) - 1), len(points) - 2)
            while i > 0 and away[i + 1] - away[i] < 1e-9:
                i -= 1
            t = (s - away[i]) / max(away[i + 1] - away[i], 1e-9)
            a, b = points[i], points[i + 1]
            out.append(tuple(a[j] + (b[j] - a[j]) * t for j in range(3)) + (math.atan2(b[1] - a[1], b[0] - a[0]),))
            if v["way"] == "one":
                break
            s += v["pitch"] * 1000
    text = _t(f"選んだ線 {len(chains)} 本に沿って {len(out)} か所", f"{len(out)} place(s) along {len(chains)} line(s)")
    return out, text


def placements(v):
    """看板ごとの置き方（FreeCAD の Placement）。看板の左下 → 図面。もう1つは支柱用（中心・地面が原点）"""
    spots, text = places(v)
    turn = {"ahead": 0.0, "back": math.pi, "left": math.pi / 2, "right": -math.pi / 2}[v["face"]] + math.radians(v["turn"])
    out = []
    for x, y, z, way in spots:
        side = v["side"] * 1000
        x, y = x - math.sin(way) * side, y + math.cos(way) * side
        out.append((x, y, z, way + turn - math.pi / 2))
    return out, text


# ---------------------------------------------------------------- 数量
def listed(doc):
    """図面に置いてある看板: [(分類, 名前, 文字, 大きさ, 支え方, 枚数), ...]（同じ物はまとめる）"""
    out = {}
    for obj in doc.Objects if doc else []:
        facts = list(getattr(obj, "SignFacts", ()) or ())
        if len(facts) == 6:
            key = tuple(facts[:5])
            out[key] = out.get(key, 0) + int(facts[5])
    return [k + (n,) for k, n in out.items()]


def save_excel(path, rows):
    lines = [[(_t("看板・保安施設の数量表", "Sign and Site Facility Schedule"), "title")], [(_t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}"), "note")], [],
             [(h, "head") for h in ("No.", _t("分類", "Group"), _t("名前", "Name"), _t("文字・設定", "Text and options"), _t("大きさ mm", "Size, mm"), _t("取り付け方", "Mount"), _t("数", "Count"))]]
    for n, (group, name, words, size, mount, count) in enumerate(rows, 1):
        lines.append([(n, "center"), (group, "cell"), (name, "cell"), (words, "cell"), (size, "center"), (mount, "cell"), (count, "center")])
    lines += [[None, None, None, None, None, (_t("合計", "Total"), "label"), (sum(r[-1] for r in rows), "center")], [],
              [(_t("交通標識の本物を道路に立てられるのは、公安委員会と道路管理者です。工事で使うときは、道路使用許可の条件に従ってください。",
                   "Official road signs may only be installed by the road authorities. Follow the conditions of your road use permit."), "note")]]
    SheetFile.save(path, [SheetFile.Sheet(_t("数量", "Schedule"), [6, 32, 42, 52, 16, 22, 8], lines, 4)])


# ---------------------------------------------------------------- 画面
class SignDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(SignDialog, self).__init__(parent)
        self.setWindowTitle(_t("看板・標識を置く", "Place Signs"))
        self.resize(1120, 800)
        self.sign, self.words, self.shown, self.busy = None, {}, [], True
        self.mounts = MOUNTS
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self.refresh)
        self.painter_timer = QtCore.QTimer(self)
        self.painter_timer.setInterval(0)
        self.painter_timer.timeout.connect(self.more_icons)
        whole = QtWidgets.QVBoxLayout(self)
        columns = QtWidgets.QHBoxLayout()
        whole.addLayout(columns, 1)

        # ---- 左: 一覧
        side = QtWidgets.QVBoxLayout()
        columns.addLayout(side, 5)
        self.combo_group = QtWidgets.QComboBox()
        self.combo_group.addItems([_t(f"すべて（{len(SignBoard.SIGNS)} 種類）", f"All ({len(SignBoard.SIGNS)})")]
                                  + [f"{_t(ja, en)}（{len(SignBoard.search('', key))}）" for key, ja, en in SignBoard.GROUPS])
        side.addWidget(self.combo_group)
        self.edit_find = QtWidgets.QLineEdit()
        self.edit_find.setPlaceholderText(_t("言葉で探す（例: 立入禁止、徐行、316、ヘルメット）", "Search (e.g. keep out, 316, hard hat)"))
        side.addWidget(self.edit_find)
        self.list = QtWidgets.QListWidget()
        self.list.setViewMode(QtWidgets.QListView.IconMode)
        self.list.setResizeMode(QtWidgets.QListView.Adjust)
        self.list.setMovement(QtWidgets.QListView.Static)
        self.list.setIconSize(QtCore.QSize(96, 96))
        self.list.setGridSize(QtCore.QSize(124, 148))
        self.list.setWordWrap(True)
        side.addWidget(self.list, 1)
        self.lbl_count = QtWidgets.QLabel()
        side.addWidget(self.lbl_count)

        # ---- 右: 見本と設定
        side = QtWidgets.QVBoxLayout()
        columns.addLayout(side, 5)
        self.lbl_picture = QtWidgets.QLabel()
        self.lbl_picture.setAlignment(QtCore.Qt.AlignCenter)
        side.addWidget(self.lbl_picture)
        self.lbl_name = QtWidgets.QLabel()
        self.lbl_name.setWordWrap(True)
        side.addWidget(self.lbl_name)
        self.tabs = QtWidgets.QTabWidget()
        side.addWidget(self.tabs, 1)
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        area = QtWidgets.QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(page)
        self.tabs.addTab(area, _t("文字", "Text"))
        form.addRow(QtWidgets.QLabel(_t("文字は自由に書き換えられます。改行したい所に ｜ か | を入れてください。", "Edit the text freely. Use | for a new line.")))
        self.fields = []
        for _i in range(ROWS):
            label, edit = QtWidgets.QLabel(), QtWidgets.QLineEdit()
            edit.textChanged.connect(self.typed)
            form.addRow(label, edit)
            self.fields.append((label, edit))
        self.lbl_empty = QtWidgets.QLabel(_t("この標識には、書き換える文字がありません。", "This sign has no text to edit."))
        form.addRow(self.lbl_empty)

        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.tabs.addTab(page, _t("大きさと取り付け方", "Size and mount"))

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

        self.spin_size = _spin(_t("大きさの倍率:", "Size factor:"), 1.0, 0.1, 5.0, 0.1, _t(" 倍", "x"))
        self.lbl_size = QtWidgets.QLabel()
        form.addRow(self.lbl_size)
        self.mount_names = [_t("自立スタンド（鉄の枠）", "Free-standing frame"), _t("単管2本", "Two scaffold tubes"), _t("標識の柱（φ60.5）", "Sign pole (60.5 mm)"), _t("板だけ（壁・フェンス・バリケード用）", "Plate only (walls, fences)")]
        self.fixing_names = [_t("カーブミラーの柱", "Mirror pole"), _t("壁に付ける（柱なし）", "Wall mounted (no pole)")]
        self.combo_mount = _combo(_t("取り付け方:", "Mount:"), self.mount_names)
        self.spin_high = _spin(_t("地面から板の下まで:", "Ground to plate:"), 1.0, 0.0, 20.0, 0.1, " m")
        plates = SignBoard.search("", "plate")
        self.combo_plate = _combo(_t("下に付ける補助標識:", "Plate below:"), [_t("付けない", "None")] + [names_of(p) for p in plates])
        self.edit_plate = QtWidgets.QLineEdit()
        self.edit_plate.textChanged.connect(self._later)
        form.addRow(_t("補助標識の文字:", "Plate text:"), self.edit_plate)

        self.page_mirror = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(self.page_mirror)
        self.tabs.addTab(self.page_mirror, _t("カーブミラー", "Mirror"))
        self.spin_yaw = _spin(_t("鏡を横へ向ける角度（1面。見る人の右が＋）:", "Turn the mirror sideways (single, viewer's right is +):"), 0.0, -80.0, 80.0, 5.0, "°", 0)
        self.spin_open = _spin(_t("2つの鏡の開き（2面）:", "Angle between the mirrors (double):"), 90.0, 0.0, 150.0, 5.0, "°", 0)
        self.spin_tilt = _spin(_t("鏡を下へ向ける角度:", "Tilt down:"), 5.0, 0.0, 30.0, 1.0, "°", 0)
        self.spin_bend = _spin(_t("柱の上を横へずらす（曲げた柱。見る人の左が＋）:", "Offset the pole top (bent pole, viewer's left is +):"), 0.0, -1500.0, 1500.0, 50.0, " mm", 0)
        self.chk_base = QtWidgets.QCheckBox(_t("基礎のコンクリートも作る", "Add the concrete foundation"))
        self.chk_base.setChecked(True)
        self.chk_base.toggled.connect(self._later)
        form.addRow(self.chk_base)
        self.spin_wide = _spin(_t("基礎の幅:", "Foundation width:"), 300.0, 200.0, 1000.0, 50.0, " mm", 0)
        self.spin_deep = _spin(_t("基礎の深さ:", "Foundation depth:"), 1000.0, 300.0, 3000.0, 50.0, " mm", 0)
        self.lbl_mirror = QtWidgets.QLabel()
        self.lbl_mirror.setWordWrap(True)
        form.addRow(self.lbl_mirror)

        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.tabs.addTab(page, _t("置く場所", "Placement"))
        self.lbl_place = QtWidgets.QLabel()
        form.addRow(self.lbl_place)
        self.combo_way = _combo(_t("線を選んだとき:", "On a line:"), [_t("間をあけて、くり返し置く", "Repeat at intervals"), _t("1枚だけ置く", "Place one")])
        self.spin_first = _spin(_t("線の始まりから最初の1枚まで:", "Start to the first sign:"), 0.0, 0.0, 100000.0, 1.0, " m")
        self.spin_pitch = _spin(_t("看板と看板の間:", "Interval:"), 20.0, 0.3, 10000.0, 1.0, " m")
        self.spin_side = _spin(_t("線から横へ離す（左がプラス）:", "Offset from the line (left is +):"), 0.0, -100.0, 100.0, 0.5, " m")
        self.combo_face = _combo(_t("看板の向き:", "Facing:"), [
            _t("線の向きに進む人・車から見える", "Seen by traffic along the line"), _t("反対に進む人・車から見える", "Seen by oncoming traffic"),
            _t("線の右側から見える", "Seen from the right side"), _t("線の左側から見える", "Seen from the left side")])
        self.spin_turn = _spin(_t("さらに回す角度（左回り）:", "Extra rotation (counterclockwise):"), 0.0, -180.0, 180.0, 5.0, "°", 1)
        self.combo_scale = _combo(_t("図面の単位:", "Drawing unit:"), ["1 = 1 mm", "1 = 1 m"])
        form.addRow(QtWidgets.QLabel(_t(
            "先に図面の点か線を選んでから、このボタンを押すと、そこに置けます。<br>何も選ばないときや点を選んだときは、上（北）へ進む人から見える向きに置きます。",
            "Select points or lines before opening this tool to place signs there.<br>For points, the sign faces a viewer looking up (north).")))

        note = QtWidgets.QLabel(_t(
            "交通標識の絵は、この道具のために描いた簡略な物で、法令の標準の図とは細部が違います。計画図や安全の打ち合わせ用です。"
            "本物の規制標識などを道路に立てられるのは、公安委員会と道路管理者だけです。",
            "The pictograms are simplified drawings made for this tool, not the official artwork. Use them for plans and safety briefings. "
            "Real road signs may only be installed by the road authorities."))
        note.setWordWrap(True)
        note.setStyleSheet("color: #666;")
        whole.addWidget(note)
        self.lbl_state = QtWidgets.QLabel()
        self.lbl_state.setWordWrap(True)
        whole.addWidget(self.lbl_state)
        row = QtWidgets.QHBoxLayout()
        whole.addLayout(row)
        self.btn_ok = QtWidgets.QPushButton(_t("看板を置く", "Place the sign"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        self.btn_svg = QtWidgets.QPushButton(_t("印刷用に書き出す（SVG・実寸）", "Export for printing (SVG, full size)"))
        self.btn_svg.clicked.connect(self.export_svg)
        self.btn_excel = QtWidgets.QPushButton(_t("置いてある看板の一覧をExcelに出す", "Export the sign schedule to Excel"))
        self.btn_excel.clicked.connect(self.export_excel)
        btn_cancel = QtWidgets.QPushButton(_t("閉じる", "Close"))
        btn_cancel.clicked.connect(self.reject)
        for button, wide in ((self.btn_ok, 3), (self.btn_svg, 2), (self.btn_excel, 2), (btn_cancel, 1)):
            button.setAutoDefault(False)
            if button is not self.btn_ok:
                button.setStyleSheet("padding: 8px;")
            row.addWidget(button, wide)
        self.combo_group.currentIndexChanged.connect(self.fill)
        self.edit_find.textChanged.connect(self.fill)
        self.list.currentRowChanged.connect(self.choose)
        self.combo_plate.currentIndexChanged.connect(self.plate_changed)
        self.finished.connect(self.halt)
        self.busy = False
        self.btn_excel.setEnabled(bool(listed(FreeCAD.ActiveDocument)))
        self.combo_group.setCurrentIndex(1)
        if not self.shown:
            self.fill()

    def _later(self, *_args):
        if not self.busy:
            self.timer.start()

    def halt(self, *_args):
        self.timer.stop()
        self.painter_timer.stop()

    # ---- 一覧
    def fill(self, *_args):
        i = self.combo_group.currentIndex()
        words = str(self.edit_find.text())
        found = SignBoard.search(words, SignBoard.GROUPS[i - 1][0] if i > 0 else None)
        elsewhere = not found and i > 0 and bool(words.strip())
        if elsewhere:                                   # 選んだ分類になければ、全部から探す
            found = SignBoard.search(words)
        self.shown = found
        self.busy = True
        self.list.clear()
        for sign in found:
            item = QtWidgets.QListWidgetItem(names_of(sign))
            item.setToolTip(names_of(sign))
            item.setSizeHint(QtCore.QSize(120, 144))
            if sign.key in _icons:
                item.setIcon(_icons[sign.key])
            self.list.addItem(item)
        self.busy = False
        self.lbl_count.setText(_t(f"{len(found)} 種類", f"{len(found)} sign(s)")
                               + (_t("（この分類にないので、全部の中から探しました）", " (searched in all groups)") if elsewhere else ""))
        self.painter_timer.start()
        if found:
            self.list.setCurrentRow(0)
            self.choose(0)
        else:
            self.sign = None
            self.refresh()

    def more_icons(self):
        """一覧の小さい絵を、少しずつ描く（画面を待たせないように）"""
        count = 0
        for n, sign in enumerate(self.shown):
            if sign.key not in _icons:
                try:
                    _icons[sign.key] = QtGui.QIcon(picture(sign.draw(), 96, 96, (255, 255, 255)))
                except Exception as e:
                    FreeCAD.Console.PrintLog(f"MakeSignBoard: {sign.key}: {e}\n")
                    _icons[sign.key] = QtGui.QIcon()
                item = self.list.item(n)
                if item is not None:
                    item.setIcon(_icons[sign.key])
                count += 1
                if count >= 6:
                    return
        self.painter_timer.stop()

    def choose(self, row, *_args):
        if self.busy or not 0 <= row < len(self.shown):
            return
        self.sign = self.shown[row]
        words = self.words.get(self.sign.key, {})
        self.busy = True
        for n, (label, edit) in enumerate(self.fields):
            on = n < len(self.sign.fields)
            label.setVisible(on)
            edit.setVisible(on)
            if on:
                key, ja, en, text = self.sign.fields[n]
                label.setText(_t(ja, en) + ":")
                edit.setText(words.get(key, text).replace("\n", "｜"))
        self.lbl_empty.setVisible(not self.sign.fields)
        mirror = self.sign.mirror
        mounts = FIXINGS if mirror else MOUNTS
        if mounts is not self.mounts:
            self.mounts = mounts
            self.combo_mount.clear()
            self.combo_mount.addItems(self.fixing_names if mirror else self.mount_names)
        self.combo_mount.setCurrentIndex(self.mounts.index(self.sign.post))
        self.spin_high.setValue(CurveMirror.standard_height(mirror) if mirror else HEIGHTS[self.sign.post])
        if mirror:
            self.spin_deep.setValue(mirror["deep"])
        self.busy = False
        self.refresh()

    def typed(self, *_args):
        if self.busy or self.sign is None:
            return
        self.words[self.sign.key] = {f[0]: str(edit.text()) for f, (_l, edit) in zip(self.sign.fields, self.fields)}
        self.timer.start()

    def plate_changed(self, *_args):
        i = self.combo_plate.currentIndex()
        self.edit_plate.setEnabled(i > 0)
        self.edit_plate.setText(SignBoard.search("", "plate")[i - 1].fields[0][3].replace("|", "｜") if i > 0 else "")
        self._later()

    # ---- 設定
    def get_values(self):
        plate = None
        i = self.combo_plate.currentIndex()
        if i > 0:
            plate = (SignBoard.search("", "plate")[i - 1], {"text": str(self.edit_plate.text())})
        at = max(self.combo_mount.currentIndex(), 0)
        names = self.mount_names if self.mounts is MOUNTS else self.fixing_names
        return {
            "yaw": self.spin_yaw.value(), "open": self.spin_open.value(), "tilt": self.spin_tilt.value(), "bend": self.spin_bend.value(), "base": self.chk_base.isChecked(), "wide": self.spin_wide.value(), "deep": self.spin_deep.value(),
            "sign": self.sign, "words": dict(self.words.get(self.sign.key, {})) if self.sign else {}, "size": self.spin_size.value(), "plate": plate,
            "mount": self.mounts[at], "mount_name": names[at], "high": self.spin_high.value(),
            "way": ("many", "one")[self.combo_way.currentIndex()], "first": self.spin_first.value(), "pitch": self.spin_pitch.value(), "side": self.spin_side.value(),
            "face": FACES[self.combo_face.currentIndex()], "turn": self.spin_turn.value(), "scale": 1000.0 if self.combo_scale.currentIndex() == 0 else 1.0,
        }

    def refresh(self):
        v = self.get_values()
        mirror = self.sign.mirror if self.sign else None
        self.edit_plate.setEnabled(v["plate"] is not None and not mirror)
        self.combo_plate.setEnabled(not mirror)
        self.spin_size.setEnabled(not mirror)
        self.page_mirror.setEnabled(bool(mirror))
        if self.sign is None:
            self.lbl_name.setText(_t("看板が見つかりません。ほかの言葉で探してください。", "No sign was found. Try other words."))
            self.btn_ok.setEnabled(False)
            self.btn_svg.setEnabled(False)
            return
        text, ok = "", True
        try:
            board = self.sign.draw(v["words"])
            self.lbl_picture.setPixmap(picture(board, 480, 330))
            k = v["size"]
            self.lbl_name.setText(f"<b>{names_of(self.sign)}</b>　{_t('幅', 'W')} {board.w * k:,.0f} × {_t('高さ', 'H')} {board.h * k:,.0f} mm")
            self.lbl_size.setText(_t(f"できあがり: 幅 {board.w * k:,.0f} × 高さ {board.h * k:,.0f} mm", f"Result: {board.w * k:,.0f} x {board.h * k:,.0f} mm"))
            if mirror:
                text = self.describe(mirror, v)
                self.lbl_name.setText(f"<b>{names_of(self.sign)}</b>")
                self.lbl_size.setText(mirror_size(mirror))
                self.lbl_mirror.setText(text)
            spots, where = placements(v)
            self.lbl_place.setText(f"<b>{where}</b>")
            text = where
            if len(spots) > MAX_SIGNS:
                ok, text = False, _t(f"一度に置けるのは {MAX_SIGNS} 枚までです。間を広げてください。", f"The limit is {MAX_SIGNS} signs at once. Widen the interval.")
            elif not spots:
                ok, text = False, _t("線が短くて、置く場所がありません。最初の1枚までの長さを短くしてください。", "The line is too short. Reduce the distance to the first sign.")
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSignBoard: {e}\n")
            ok, text = False, str(e)
        self.lbl_state.setText(text if ok else f"<span style='color:#c62828;'>{text}</span>")
        self.btn_ok.setEnabled(ok)
        self.btn_svg.setEnabled(ok and not mirror)

    def describe(self, mirror, v):
        """カーブミラーの寸法と、気を付けること"""
        plan = CurveMirror.settle(mirror, v)
        single = mirror["count"] == 1
        pole = not plan["wall"]
        for box, on in ((self.spin_yaw, single), (self.spin_open, not single), (self.spin_bend, pole), (self.chk_base, pole), (self.spin_wide, pole and v["base"]), (self.spin_deep, pole and v["base"])):
            box.setEnabled(on)
        out = [_t(f"鏡の曲がりの半径 {mirror['curve']:,.0f} mm", f"Mirror curvature radius {mirror['curve']:,.0f} mm")]
        if pole:
            out.append(_t(f"柱 φ{mirror['pole']:g} × 3.2 mm・長さ {plan['length']:,.0f} mm（市販の長さのめやす {mirror['length']:,.0f} mm）",
                          f"Pole {mirror['pole']:g} x 3.2 mm, {plan['length']:,.0f} mm long (common length: about {mirror['length']:,.0f} mm)"))
        if v["high"] < 2.5:
            out.append(_t("歩道の上に出すときは、鏡の下を 2.5 m 以上にしてください。", "Over a sidewalk, keep at least 2.5 m below the mirror."))
        out.append(_t("鏡の角度は、現場で見ながら合わせます。柱と基礎は、風の強さや地盤に合わせて確かめてください。", "Adjust the mirror angle on site. Check the pole and foundation for local wind and soil."))
        return "<br>".join(out)

    def _save(self, title, name, kind, tail, work):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, title, name, kind)
        if not path:
            return
        path = path if path.lower().endswith(tail) else path + tail
        try:
            work(path)
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSignBoard: {e}\n")
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(f"保存できませんでした。同じ名前のファイルを開いていたら、閉じてください。\n{e}", f"Could not save. Close the file if it is open.\n{e}"))
            return
        self.lbl_state.setText(_t(f"保存しました: {path}", f"Saved: {path}"))

    def export_svg(self, *_args):
        self.timer.stop()
        self.refresh()
        if not self.btn_svg.isEnabled():
            return
        v = self.get_values()

        def _write(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write(Art.svg(self.sign.draw(v["words"]), v["size"]))

        plain = "".join(c for c in self.sign.ja if c.isalnum() or c in "-_ ")
        self._save(_t("印刷用に書き出す", "Export for printing"), f"{plain}.svg", "SVG (*.svg)", ".svg", _write)

    def export_excel(self, *_args):
        rows = listed(FreeCAD.ActiveDocument)
        if rows:
            self._save(_t("看板の一覧をExcelに出す", "Export the sign schedule"), _t("看板の数量表.xlsx", "sign_schedule.xlsx"), "Excel (*.xlsx)", ".xlsx", lambda p: save_excel(p, rows))

    def accept(self):
        self.timer.stop()
        self.refresh()                                  # 入力した直後に押されても、最新の値で置く
        if self.btn_ok.isEnabled():
            super(SignDialog, self).accept()


# ---------------------------------------------------------------- コマンド
class Tool_MakeSignBoard:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "sign_board.png").replace("\\", "/"),
            "MenuText": "看板・標識を置く",
            "ToolTip": "工事看板・交通標識・カーブミラー・立入禁止・産廃・法令の掲示などから選び、文字を直して図面に置きます。印刷用の書き出しと、数量表もできます",
        }

    def create(self, v):
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Signs")
        sign, k = v["sign"], v["scale"] / 1000.0
        spots, _text = placements(v)
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("看板・標識を置く", "Place Signs"), initial_text=_t("看板を作っています...", "Creating the signs..."))
                with undo_step(doc, "MakeSignBoard"):
                    pieces = sign_pieces(v)
                    bar.update(40)

                    box = doc.addObject("App::Part", "SignBoard")
                    box.Label = f"{names_of(sign)}" + (_t(f"（{len(spots)}枚）", f" ({len(spots)})") if len(spots) > 1 else "")
                    box.addProperty("App::PropertyStringList", "SignFacts", "Sign")
                    group = next(_t(ja, en) for key, ja, en in SignBoard.GROUPS if key == sign.group)
                    words = {f[0]: f[3] for f in sign.fields}
                    words.update(v["words"])
                    text = " / ".join(str(words[f[0]]).replace("|", " ").replace("｜", " ").strip() for f in sign.fields if str(words[f[0]]).strip())
                    if v["plate"] and not sign.mirror:
                        text += _t(" ＋補助標識: ", " + plate: ") + v["plate"][1]["text"].replace("｜", " ").replace("|", " ")
                    board = sign.draw(v["words"])
                    size = mirror_size(sign.mirror) if sign.mirror else f"{board.w * v['size']:.0f} × {board.h * v['size']:.0f}"
                    box.SignFacts = [group, names_of(sign), text, size, v["mount_name"], str(len(spots))]
                    at = [FreeCAD.Placement(FreeCAD.Vector(x * k, y * k, z * k), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), math.degrees(a))) for x, y, z, a in spots]
                    for n, (label, shape, color) in enumerate(pieces):
                        if k != 1.0:
                            shape = shape.copy()
                            shape.scale(k)
                        copies = []
                        for place in at:
                            one = Part.makeCompound([shape])
                            one.Placement = place
                            copies.append(one)
                        obj = doc.addObject("Part::Feature", "SignPart")
                        obj.Shape, obj.Label = Part.makeCompound(copies), label
                        view = getattr(obj, "ViewObject", None)
                        if view is not None:
                            view.ShapeColor = view.LineColor = color
                            view.DisplayMode = "Shaded"
                            view.LineWidth = 1
                        box.addObject(obj)
                        bar.update(40 + 50 * (n + 1) // len(pieces))
                    doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeSignBoard: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"看板を置けませんでした。\n{e}", f"The sign could not be placed.\n{e}"))
            return None
        return box

    def Activated(self):
        dlg = SignDialog(parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        if self.create(dlg.get_values()) is None:
            return
        gui_doc = FreeCADGui.ActiveDocument
        if gui_doc is not None and hasattr(gui_doc.ActiveView, "fitAll"):
            gui_doc.ActiveView.fitAll()


FreeCADGui.addCommand("Construction_MakeSignBoard", Tool_MakeSignBoard())

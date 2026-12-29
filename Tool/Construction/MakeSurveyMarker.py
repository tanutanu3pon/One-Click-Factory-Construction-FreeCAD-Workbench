# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeSurveyMarker.py
"""測量鋲・傘（明示板）・境界プレート・境界杭を作る

高さは、鋲・プレート・杭の一番上を z=0 とし、地中に入る部分をマイナス側に作る。
"""
import math
import os

import FreeCAD
import FreeCADGui
import Part

import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts
from Core.QtCompat import QtWidgets


def _t(ja, en):
    return en if get_language() == "English" else ja


KINDS = ("nail", "umbrella", "nail_set", "plate", "plastic", "concrete")
MARKS = ("cross", "arrow", "diagonal", "tee", "minus", "none")

# 鋲: 名前, 頭の直径, 軸の直径, 全長, 頭の厚み
NAILS = (
    ("No.01", 6.0, 4.0, 27.0, 2.0), ("No.1", 9.0, 5.0, 43.0, 3.0), ("No.2", 15.0, 7.0, 55.0, 5.0),
    ("No.5", 20.0, 9.0, 130.0, 5.0), ("No.7", 20.0, 9.0, 205.0, 5.0),
)
# 傘: 名前, 外径, 上面の直径, 鋲の頭が入るくぼみの直径, 穴の直径, 高さ
UMBRELLAS = ((27.0, 15.0, 10.0, 5.0, 4.0), (47.0, 27.0, 20.0, 10.0, 7.0))
PLATES = (35.0, 45.0, 50.0)
PLASTICS = ((45.0, 450.0), (45.0, 600.0), (60.0, 600.0))
CONCRETES = ((100.0, 600.0), (120.0, 600.0))
COLORS = (
    ("赤", "Red", (0.85, 0.08, 0.08)), ("黄", "Yellow", (1.0, 0.82, 0.05)), ("青", "Blue", (0.05, 0.25, 0.80)),
    ("緑", "Green", (0.05, 0.55, 0.20)), ("橙", "Orange", (1.0, 0.45, 0.05)), ("桃", "Pink", (1.0, 0.45, 0.65)),
    ("白", "White", (0.96, 0.96, 0.96)), ("黒", "Black", (0.08, 0.08, 0.08)),
)
METAL, PLASTIC, CONCRETE = (0.75, 0.76, 0.78), (0.62, 0.64, 0.66), (0.72, 0.71, 0.68)


# ---------------------------------------------------------------- 形
def _v(x, y, z=0.0):
    return FreeCAD.Vector(x, y, z)


def _prism(points, z_low, z_high):
    pts = [_v(x, y, z_low) for x, y in points]
    return Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(_v(0, 0, z_high - z_low))


def _bar(x0, x1, y0, y1, low, high):
    return _prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], low, high)


def boundary_point(mark, size):
    """印が指し示す境界の点（標の中心からの位置）"""
    half = size / 2.0
    return {"arrow": (0.0, half), "diagonal": (half, half), "tee": (0.0, half)}.get(mark, (0.0, 0.0))


def mark_solid(mark, size, line, depth):
    """上面 (z=0) から depth だけ彫る印の形。矢印の先は、辺の中央または角に届く"""
    if mark == "none":
        return None
    half, w, low, high = size / 2.0, line / 2.0, -depth, 1.0
    if mark == "cross":
        return _bar(-half, half, -w, w, low, high).fuse(_bar(-w, w, -half, half, low, high))
    if mark == "minus":
        return _bar(-half, half, -w, w, low, high)
    if mark == "tee":
        # 横棒を辺に沿わせ、交点が境界の辺の上に来るようにする
        return _bar(-half, half, half - line, half, low, high).fuse(
            _bar(-w, w, -half, half - w, low, high))
    # 矢印: 先端を原点に置いて上向きに描き、向きと位置を合わせる
    reach = size if mark == "arrow" else size * math.sqrt(2.0)
    head, wide = reach * 0.34, max(line * 1.7, reach * 0.17)
    tail = reach * 0.80
    shape = _prism([(0, 0), (-wide, -head), (-w, -head), (-w, -tail), (w, -tail), (w, -head), (wide, -head)],
                   low, high)
    if mark == "diagonal":
        shape.rotate(_v(0, 0, 0), _v(0, 0, 1), -45)
    x, y = boundary_point(mark, size)
    shape.translate(_v(x, y, 0))
    return shape


def engrave(body, mark):
    """印を彫る。戻り値: (彫った本体, 溝を埋める色付きの部品)"""
    if mark is None:
        return body, None
    fill = body.common(mark)
    if fill.isNull() or not fill.Solids:
        raise ValueError(_t("印を彫れませんでした。", "The mark could not be engraved."))
    return body.cut(mark), fill


def _revolve(points):
    """(半径, 高さ) の点を結んだ断面を1回転させる"""
    pts = [_v(r, 0, z) for r, z in points]
    return _outward(Part.Face(Part.makePolygon(pts + [pts[0]])).revolve(_v(0, 0, 0), _v(0, 0, 1), 360))


def _outward(solid):
    """裏返しの立体は、結合や切り抜きが逆になるので表に直す"""
    if solid.Volume < 0:
        solid.reverse()
    return solid


def make_nail(head_d, shank_d, length, head_h):
    r, s, edge = head_d / 2.0, shank_d / 2.0, head_h * 0.18
    tip = min(shank_d * 1.6, (length - head_h) * 0.5)
    return _revolve([
        (0, 0), (r - edge, 0), (r, -edge), (r, -head_h), (s, -head_h),
        (s, -(length - tip)), (0, -length),
    ])


def make_umbrella(outer, top, recess, hole, height, head_h, clearance=0.2):
    """傘。戻り値: (形, くぼみの底の高さ)。上面が z=0"""
    depth = min(head_h, height - 1.2)
    rim = min(1.0, height * 0.25)
    h, c = hole / 2.0 + clearance / 2.0, recess / 2.0
    return _revolve([
        (h, -height), (outer / 2.0, -height), (outer / 2.0, -height + rim), (top / 2.0, 0),
        (c, 0), (c, -depth), (h, -depth),
    ]), -depth


def _box(size, z_low, z_high):
    return Part.makeBox(size, size, z_high - z_low, _v(-size / 2.0, -size / 2.0, z_low))


def _soften_top(solid, z, width):
    """上の縁を面取りする"""
    if width <= 0.01:
        return solid
    edges = [e for e in solid.Edges if all(abs(p.Point.z - z) < 1e-6 for p in e.Vertexes)]
    return solid.makeChamfer(width, edges)


def make_plate(size, thickness, chamfer, bolt_d, bolt_l):
    plate = _soften_top(_box(size, -thickness, 0), 0, chamfer)
    if bolt_l > 0:
        plate = plate.fuse(Part.makeCylinder(bolt_d / 2.0, bolt_l + 0.5, _v(0, 0, -thickness - bolt_l)))
    return plate


def make_plastic_pile(size, length, cap_h):
    """(キャップ, 杭の本体)。本体の先はとがらせる"""
    cap = _soften_top(_box(size, -cap_h, 0), 0, size * 0.05)
    body_size = size - 3.0
    taper = min(size * 1.8, (length - cap_h) * 0.4)
    shaft = _box(body_size, -(length - taper), -cap_h)

    def _square(half, z):
        pts = [_v(-half, -half, z), _v(half, -half, z), _v(half, half, z), _v(-half, half, z)]
        return Part.makePolygon(pts + [pts[0]])

    point = _outward(Part.makeLoft(
        [_square(body_size / 2.0, -(length - taper)), _square(size * 0.10, -length)], True, True))
    return cap, shaft.fuse(point).removeSplitter()


def build_parts(v):
    """[(名前, 表示名, 形, 色), ...] を作る"""
    kind, parts = v["kind"], []
    color, mark_color = v["color"], v["mark_color"]
    if kind in ("nail", "nail_set"):
        name, head_d, shank_d, length, head_h = v["nail"]
        nail = make_nail(head_d, shank_d, length, head_h)
        size = head_d * 0.84
        mark = None
        if v["mark"] != "none":
            # 頭が小さいので、鋲の印は十字に固定し、中心に小さなくぼみを付ける
            line = max(0.5, head_d * 0.07)
            mark = mark_solid("cross", size, line, head_h * 0.20)
            pit = Part.makeCone(0.0, head_d * 0.09, head_h * 0.40, _v(0, 0, -head_h * 0.40))
            mark = mark.fuse(pit)
        nail, fill = engrave(nail, mark)
        drop = 0.0
        if kind == "nail_set":
            fits = [u for u in UMBRELLAS if u[2] >= head_d and u[3] >= shank_d]
            shape, floor = make_umbrella(*(fits[0] if fits else UMBRELLAS[-1]), head_h)
            drop = floor + head_h          # 頭の裏が、くぼみの底に載る高さ
            parts.append(("Survey_Umbrella", _t("傘", "Umbrella"), shape, color))
        for key, label, shape, tint in (
            ("Survey_Nail", _t(f"測量鋲_{name}", f"Survey nail {name}"), nail, METAL),
            ("Survey_Nail_Mark", _t("鋲の印", "Nail mark"), fill, mark_color),
        ):
            if shape is not None:
                shape.translate(_v(0, 0, drop))
                parts.append((key, label, shape, tint))
        return parts

    if kind == "umbrella":
        head_h = 3.0 if v["umbrella"][0] < 30 else 5.0
        shape, _ = make_umbrella(*v["umbrella"], head_h)
        return [("Survey_Umbrella", _t("傘", "Umbrella"), shape, color)]

    size = v["size"]
    mark = mark_solid(v["mark"], size, v["line"], v["depth"])
    if kind == "plate":
        bolt = (v["bolt_d"], v["bolt_l"]) if v["bolt"] else (0.0, 0.0)
        body = make_plate(size, v["thickness"], min(1.0, v["thickness"] * 0.2), *bolt)
        body, fill = engrave(body, mark)
        parts.append(("Boundary_Plate", _t("境界プレート", "Boundary plate"), body, METAL))
    elif kind == "plastic":
        cap, shaft = make_plastic_pile(size, v["length"], v["cap"])
        cap, fill = engrave(cap, mark)
        parts.append(("Boundary_Cap", _t("境界杭_頭", "Boundary pile cap"), cap, color))
        parts.append(("Boundary_Pile", _t("境界杭_本体", "Boundary pile body"), shaft, PLASTIC))
    else:
        body = _soften_top(_box(size, -v["length"], 0), 0, size * 0.05)
        body, fill = engrave(body, mark)
        parts.append(("Boundary_Pile", _t("コンクリート境界杭", "Concrete boundary pile"), body, CONCRETE))
    if fill is not None:
        parts.append(("Boundary_Mark", _t("境界の印", "Boundary mark"), fill, mark_color))
    if v["at_point"]:
        x, y = boundary_point(v["mark"], size)
        for part in parts:
            part[2].translate(_v(-x, -y, 0))
    return parts


# ---------------------------------------------------------------- 画面
class SurveyMarkerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(SurveyMarkerDialog, self).__init__(parent)
        self.setWindowTitle(_t("測量鋲・境界標の作成", "Survey Marker Maker"))
        self.resize(460, 480)
        layout = QtWidgets.QVBoxLayout(self)
        self.form = QtWidgets.QFormLayout()
        layout.addLayout(self.form)
        self.rows = []

        def _add(label, widget, kinds):
            caption = QtWidgets.QLabel(label)
            self.form.addRow(caption, widget)
            self.rows.append((caption, widget, kinds))
            return widget

        def _combo(label, items, kinds):
            box = QtWidgets.QComboBox()
            box.addItems(items)
            return _add(label, box, kinds)

        def _spin(label, value, low, high, step, kinds):
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(1)
            spin.setRange(low, high)
            spin.setSingleStep(step)
            spin.setValue(value)
            spin.setSuffix(" mm")
            return _add(label, spin, kinds)

        self.combo_kind = _combo(_t("種類:", "Type:"), [
            _t("測量鋲", "Survey nail"),
            _t("傘（鋲の下に付ける明示板）", "Umbrella (colored disc under the nail)"),
            _t("測量鋲 ＋ 傘のセット", "Survey nail + umbrella set"),
            _t("境界プレート（金属標）", "Boundary plate"),
            _t("プラスチック境界杭", "Plastic boundary pile"),
            _t("コンクリート境界杭", "Concrete boundary pile"),
        ], KINDS)
        self.combo_kind.setCurrentIndex(2)

        self.combo_nail = _combo(
            _t("鋲の大きさ:", "Nail size:"),
            [_t(f"{n}  頭 φ{d:g} ／ 長さ {length:g} mm", f"{n}  head {d:g} / length {length:g} mm")
             for n, d, _s, length, _h in NAILS], ("nail", "nail_set"))
        self.combo_nail.setCurrentIndex(1)
        self.combo_umbrella = _combo(
            _t("傘の大きさ:", "Umbrella size:"),
            [_t(f"外径 {u[0]:g} mm", f"Diameter {u[0]:g} mm") for u in UMBRELLAS], ("umbrella",))
        self.combo_plate = _combo(
            _t("プレートの大きさ:", "Plate size:"), [f"{s:g} × {s:g} mm" for s in PLATES], ("plate",))
        self.combo_plate.setCurrentIndex(2)
        self.spin_thick = _spin(_t("プレートの厚み:", "Plate thickness:"), 10.0, 2.0, 30.0, 0.5, ("plate",))
        self.chk_bolt = QtWidgets.QCheckBox(_t("埋め込み用のボルトを付ける", "Add an anchor bolt"))
        self.chk_bolt.setChecked(True)
        _add("", self.chk_bolt, ("plate",))
        self.spin_bolt_d = _spin(_t("ボルトの太さ:", "Bolt diameter:"), 8.0, 3.0, 20.0, 1.0, ("plate",))
        self.spin_bolt_l = _spin(_t("ボルトの長さ:", "Bolt length:"), 80.0, 5.0, 200.0, 5.0, ("plate",))
        self.combo_plastic = _combo(
            _t("杭の大きさ:", "Pile size:"),
            [_t(f"{s:g} mm角 ／ 長さ {n:g} mm", f"{s:g} mm square / length {n:g} mm") for s, n in PLASTICS],
            ("plastic",))
        self.combo_plastic.setCurrentIndex(1)
        self.spin_cap = _spin(_t("色付きの頭の高さ:", "Colored cap height:"), 50.0, 15.0, 150.0, 5.0, ("plastic",))
        self.combo_concrete = _combo(
            _t("杭の大きさ:", "Pile size:"),
            [_t(f"{s:g} mm角 ／ 長さ {n:g} mm", f"{s:g} mm square / length {n:g} mm") for s, n in CONCRETES],
            ("concrete",))

        marked = ("plate", "plastic", "concrete")
        self.combo_mark = _combo(_t("印:", "Mark:"), [
            _t("十字（中心が境界）", "Cross (center)"),
            _t("矢印（辺の中央が境界）", "Arrow (middle of the edge)"),
            _t("斜め矢印（角が境界）", "Diagonal arrow (corner)"),
            _t("T字（交点が境界）", "T shape (junction)"),
            _t("マイナス（線の上が境界）", "Minus (along the line)"),
            _t("印なし", "None"),
        ], marked)
        self.chk_nail_mark = QtWidgets.QCheckBox(_t("頭に十字と中心のくぼみを付ける", "Cross and center point on the head"))
        self.chk_nail_mark.setChecked(True)
        _add("", self.chk_nail_mark, ("nail", "nail_set"))
        self.combo_turn = _combo(_t("印の向き:", "Mark direction:"), ["0°", "90°", "180°", "270°"], marked)
        self.combo_color = _combo(
            _t("色:", "Color:"), [_t(c[0], c[1]) for c in COLORS], ("umbrella", "nail_set", "plastic"))
        self.combo_mark_color = _combo(
            _t("印の色:", "Mark color:"), [_t(c[0], c[1]) for c in COLORS], ("nail", "nail_set") + marked)
        self.chk_point = QtWidgets.QCheckBox(_t("境界の点を原点 (0, 0) に合わせる", "Put the boundary point at the origin (0, 0)"))
        self.chk_point.setChecked(True)
        _add("", self.chk_point, marked)

        note = QtWidgets.QLabel(_t(
            "※模型・説明用の形です。実際の境界標の設置には、専門家の確認が必要です。",
            "For models and explanation only. Real boundary markers require a qualified professional."
        ))
        note.setWordWrap(True)
        note.setStyleSheet("color: #b34700;")
        layout.addWidget(note)
        layout.addStretch(1)
        buttons = QtWidgets.QHBoxLayout()
        btn_ok = QtWidgets.QPushButton(_t("作成する", "Create"))
        btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        buttons.addWidget(btn_ok, 2)
        buttons.addWidget(btn_cancel, 1)
        layout.addLayout(buttons)

        self.combo_kind.currentIndexChanged.connect(self._on_kind_changed)
        self.chk_bolt.toggled.connect(self._on_kind_changed)
        self._on_kind_changed()

    def _on_kind_changed(self, *_args):
        """選んだ種類に関係のある欄だけを表示する"""
        kind = KINDS[self.combo_kind.currentIndex()]
        for caption, widget, kinds in self.rows:
            caption.setVisible(kind in kinds)
            widget.setVisible(kind in kinds)
        for spin in (self.spin_bolt_d, self.spin_bolt_l):
            spin.setEnabled(self.chk_bolt.isChecked())
        if kind == "plastic" and self.combo_color.currentIndex() == self.combo_mark_color.currentIndex():
            self.combo_mark_color.setCurrentIndex(6)     # 赤い頭には白い印
        elif kind in ("plate", "concrete") and self.combo_mark_color.currentIndex() == 6:
            self.combo_mark_color.setCurrentIndex(0)

    def get_values(self):
        kind = KINDS[self.combo_kind.currentIndex()]
        if kind == "plate":
            size, length = PLATES[self.combo_plate.currentIndex()], 0.0
        elif kind == "plastic":
            size, length = PLASTICS[self.combo_plastic.currentIndex()]
        else:
            size, length = CONCRETES[self.combo_concrete.currentIndex()]
        thickness = self.spin_thick.value()
        if kind in ("nail", "nail_set"):
            mark = "cross" if self.chk_nail_mark.isChecked() else "none"
        else:
            mark = MARKS[self.combo_mark.currentIndex()]
        return {
            "kind": kind, "size": size, "length": length, "mark": mark,
            "nail": NAILS[self.combo_nail.currentIndex()],
            "umbrella": UMBRELLAS[self.combo_umbrella.currentIndex()],
            "thickness": thickness, "bolt": self.chk_bolt.isChecked(),
            "bolt_d": self.spin_bolt_d.value(), "bolt_l": self.spin_bolt_l.value(),
            "cap": self.spin_cap.value(), "line": size * 0.09,
            "depth": min(thickness * 0.3, 1.5) if kind == "plate" else size * 0.05,
            "turn": self.combo_turn.currentIndex() * 90,
            "color": COLORS[self.combo_color.currentIndex()][2],
            "mark_color": COLORS[self.combo_mark_color.currentIndex()][2],
            "at_point": self.chk_point.isChecked(),
        }


# ---------------------------------------------------------------- コマンド
class Tool_MakeSurveyMarker:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "surveymarker.png").replace("\\", "/"),
            "MenuText": "測量鋲・境界標の作成",
            "ToolTip": "測量鋲、傘（明示板）、境界プレート、プラスチック杭、コンクリート杭を作成します",
        }

    def create(self, v):
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("SurveyMarker")
        doc.openTransaction("CreateSurveyMarker")
        begin_parts(doc)
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=_t("測量鋲・境界標の作成", "Survey Marker Maker"),
                    initial_text=_t("形を作っています...", "Creating the shape...")
                )
                parts = build_parts(v)
                bar.update(70, _t("部品を配置しています...", "Placing the parts..."))
                for name, label, shape, color in parts:
                    if shape.isNull() or not shape.Solids:
                        raise ValueError(label)
                    if v["turn"] and v["kind"] in ("plate", "plastic", "concrete"):
                        shape.rotate(_v(0, 0, 0), _v(0, 0, 1), v["turn"])
                    obj = doc.addObject("Part::Feature", name)
                    obj.Shape = shape
                    obj.Label = label
                    if getattr(obj, "ViewObject", None) is not None:
                        obj.ViewObject.ShapeColor = color
                bundle_parts(doc, "測量鋲・境界標")
                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("完了！", get_language()))
        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"MakeSurveyMarker: {e}\n")
            QtWidgets.QMessageBox.critical(
                None, _t("エラー", "Error"),
                _t(f"作成中にエラーが発生しました:\n{e}", f"An error occurred while creating the marker:\n{e}")
            )
            return False

        gui_doc = FreeCADGui.ActiveDocument
        if gui_doc is not None and hasattr(gui_doc.ActiveView, "fitAll"):
            gui_doc.ActiveView.viewIsometric()
            gui_doc.ActiveView.fitAll()
        return True

    def Activated(self):
        dlg = SurveyMarkerDialog(parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
        if run() != QtWidgets.QDialog.Accepted:
            return
        self.create(dlg.get_values())


FreeCADGui.addCommand("Construction_MakeSurveyMarker", Tool_MakeSurveyMarker())

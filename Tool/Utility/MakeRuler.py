# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Utility/MakeRuler.py
"""長さ・幅・厚みを指定して、定規・縮尺定規・三角スケールを作る

目盛りの 0 が x=0、目盛りのある辺が y=0、定規の上面が z=0。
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

STEPS = (1, 5, 10)
STYLES = ("engrave", "inlay", "raise")
KINDS = ("plain", "scale", "triangle")
SCALES = (50, 100, 200, 250, 300, 400, 500, 600, 1000)
PRESETS = ((100, 200, 300, 400, 500, 600), (100, 200, 250, 300, 500, 600))
SCALE_MARGIN = 14.0     # 縮尺の名前（1/100 など）を書く、目盛りの外側の幅
TIP = 0.8               # 三角スケールの、とがった角を落とす幅


def _t(ja, en):
    return en if get_language() == "English" else ja


def ruler_layout(v):
    """定規の寸法と、目盛り・数字の位置を決める

    戻り値の ticks は [(x, 長さ)]、numbers は [(x, 文字)]。どちらも下の辺を基準にする。
    """
    length, width, margin = v["length"], v["width"], v["margin"]
    # 穴は右端から3 mm内側に置き、最後の数字と重ならないように8 mm空ける
    right = max(margin, v["hole"] + 11.0) if v["hole"] > 0 else margin
    share = 0.24 if v["both"] else 0.32
    long_tick = min(8.0, width * share)
    line = v["line"]
    ticks = []
    for i in range(int(math.floor(length + 1e-6)) + 1):
        if i % v["step"]:
            continue
        # 端ぎりぎりの線は、定規からはみ出すので描かない
        if i - line / 2.0 < -margin + 0.05 or i + line / 2.0 > length + right - 0.05:
            continue
        ticks.append((float(i), long_tick * (1.0 if i % 10 == 0 else 0.78 if i % 5 == 0 else 0.55)))

    size = min(3.2, width * (0.12 if v["both"] else 0.14))      # 数字の高さ
    number_y = long_tick + max(0.4, width * 0.02) + size * 0.5
    numbers = []
    if v["numbers"]:
        every = 10 if size * 1.9 < 10.0 or not v["mm"] else 20
        for i in range(0, int(math.floor(length + 1e-6)) + 1, every):
            text = str(i if v["mm"] else i // 10)
            half = size * 0.36 * len(text)
            if i - half < -margin + 0.3 or i + half > length + right - 0.3:
                continue
            numbers.append((float(i), text))
    return {
        "x0": -margin, "x1": length + right, "right": right, "long": long_tick,
        "ticks": ticks, "numbers": numbers, "size": size, "number_y": number_y,
        "used": number_y + size * 0.5 if numbers else long_tick,
    }


def scale_steps(scale):
    """縮尺に合わせた (細かい線, 中くらいの線, 数字) の間隔 [m]

    細かい線は紙の上で約1 mm以上、数字は約9 mm以上の間隔になるように選ぶ。
    """
    per_m = 1000.0 / scale
    fine = next(s for s in (0.05, 0.1, 0.2, 0.5, 1, 2, 5) if s * per_m > 0.95)
    number = next(s for s in (1, 2, 5, 10, 20, 50) if s * per_m > 9.0)
    middle = {1: 0.5, 2: 1, 5: 1, 10: 5, 20: 10, 50: 10}[number]
    return fine, middle, number


def scale_layout(scale, length, width, both, start=0.0):
    """縮尺の目盛り1本分。start は、辺から目盛りが始まるまでのすき間"""
    fine, middle, number = scale_steps(scale)
    per_m = 1000.0 / scale
    long_tick = min(8.0, width * (0.13 if start else 0.22 if both else 0.30))
    size = min(3.2, width * (0.09 if start else 0.12 if both else 0.14))      # 数字の高さ
    ticks, numbers = [], []

    def _multiple(value, unit):
        return abs(value / unit - round(value / unit)) < 1e-6

    for i in range(int(math.floor(length / per_m / fine + 1e-6)) + 1):
        meters = i * fine
        part = 1.0 if _multiple(meters, number) else 0.75 if _multiple(meters, middle) else 0.5
        ticks.append((meters * per_m, long_tick * part))
        if part == 1.0:
            numbers.append((meters * per_m, str(int(round(meters)))))
    number_y = start + long_tick + max(0.4, width * 0.02) + size * 0.5
    return {"ticks": ticks, "numbers": numbers, "size": size, "number_y": number_y, "start": start,
            "used": number_y + size * 0.5, "title": f"1/{scale}"}


def engrave_depth(thickness):
    return min(0.6, thickness * 0.4)


class RulerDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(RulerDialog, self).__init__(parent)
        self.setWindowTitle(_t("定規・三角スケールの作成", "Ruler & Triangular Scale Maker"))
        self.resize(430, 460)
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()

        self.rows = []

        def _row(label, widget, kinds):
            caption = QtWidgets.QLabel(label)
            form.addRow(caption, widget)
            self.rows.append((caption, widget, kinds))
            return caption

        def _spin(label, value, low, high, step, decimals=1, kinds=KINDS):
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(decimals)
            spin.setRange(low, high)
            spin.setSingleStep(step)
            spin.setValue(value)
            spin.setSuffix(" mm")
            spin.valueChanged.connect(self.update_status)
            _row(label, spin, kinds)
            return spin

        def _combo(label, items, index=0, kinds=KINDS):
            box = QtWidgets.QComboBox()
            box.addItems(items)
            box.setCurrentIndex(index)
            box.currentIndexChanged.connect(self.update_status)
            _row(label, box, kinds)
            return box

        def _check(text, on, kinds=KINDS):
            box = QtWidgets.QCheckBox(text)
            box.setChecked(on)
            box.toggled.connect(self.update_status)
            _row("", box, kinds)
            return box

        flat, plain = ("plain", "scale"), ("plain",)
        names = [f"1/{s}" for s in SCALES]
        self.combo_kind = _combo(_t("種類:", "Type:"), [
            _t("普通の定規", "Standard ruler"),
            _t("縮尺定規（平らな板）", "Scale ruler (flat)"),
            _t("三角スケール（6種類の縮尺）", "Triangular scale (6 scales)"),
        ])
        self.spin_length = _spin(_t("測れる長さ:", "Measuring length:"), 150.0, 10.0, 1000.0, 10.0)
        self.spin_width = _spin(_t("幅:", "Width:"), 25.0, 8.0, 100.0, 1.0, kinds=flat)
        self.spin_side = _spin(_t("三角形の一辺:", "Side of the triangle:"), 30.0, 20.0, 60.0, 1.0, kinds=("triangle",))
        self.spin_thick = _spin(_t("厚み:", "Thickness:"), 2.0, 0.8, 20.0, 0.2, kinds=flat)
        self.spin_margin = _spin(_t("目盛りの外側の余白:", "Margin outside the scale:"), 5.0, 0.0, 50.0, 1.0, kinds=plain)
        self.combo_step = _combo(_t("目盛りの間隔:", "Graduation:"), ["1 mm", "5 mm", "10 mm"], kinds=plain)
        self.combo_number = _combo(_t("数字:", "Numbers:"), [
            _t("cm で書く (1, 2, 3 …)", "In cm (1, 2, 3 ...)"),
            _t("mm で書く (10, 20, 30 …)", "In mm (10, 20, 30 ...)"),
            _t("入れない", "None"),
        ], kinds=plain)
        self.combo_preset = _combo(_t("縮尺の組み合わせ:", "Set of scales:"), [
            _t("一般（100・200・300・400・500・600）", "General (100, 200, 300, 400, 500, 600)"),
            _t("250入り（100・200・250・300・500・600）", "With 250 (100, 200, 250, 300, 500, 600)"),
            _t("自由に選ぶ", "Custom"),
        ], kinds=("triangle",))
        self.scale_boxes = []
        for i in range(6):
            face, edge = i // 2 + 1, _t(("手前の辺", "奥の辺")[i % 2], ("near edge", "far edge")[i % 2])
            box = _combo(_t(f"縮尺 {face}面目・{edge}:", f"Scale, face {face}, {edge}:"), names,
                         SCALES.index(PRESETS[0][i]), kinds=("scale", "triangle") if i < 2 else ("triangle",))
            self.scale_boxes.append(box)
        self.combo_style = _combo(_t("目盛りの作り方:", "Graduation style:"), [
            _t("彫る", "Engraved"),
            _t("別の色で埋め込む（多色プリンター向き）", "Flush inlay (for multi-color printers)"),
            _t("盛り上げる", "Raised"),
        ])
        self.spin_line = _spin(_t("線の太さ:", "Line width:"), 0.4, 0.2, 0.7, 0.05, 2)
        self.chk_both = _check(_t("両側の辺に目盛りを付ける", "Graduations on both edges"), False, kinds=plain)
        self.spin_hole = _spin(_t("つり下げ穴の直径（0 = なし）:", "Hanging hole (0 = none):"), 5.0, 0.0, 20.0, 1.0, kinds=plain)
        self.spin_radius = _spin(_t("角の丸み:", "Corner radius:"), 2.0, 0.0, 20.0, 0.5, kinds=flat)
        self.edit_name = QtWidgets.QLineEdit()
        self.edit_name.setPlaceholderText(_t("例: Hori Lab（空欄なら入れない）", "e.g. Hori Lab (optional)"))
        self.edit_name.textChanged.connect(self.update_status)
        _row(_t("入れる文字:", "Text:"), self.edit_name, plain)
        layout.addLayout(form)

        self.lbl_status = QtWidgets.QLabel()
        self.lbl_status.setWordWrap(True)
        layout.addWidget(self.lbl_status)
        layout.addStretch(1)

        buttons = QtWidgets.QHBoxLayout()
        self.btn_ok = QtWidgets.QPushButton(_t("作成する", "Create"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        buttons.addWidget(self.btn_ok, 2)
        buttons.addWidget(btn_cancel, 1)
        layout.addLayout(buttons)
        self.combo_kind.currentIndexChanged.connect(self._on_kind_changed)
        self.combo_preset.currentIndexChanged.connect(self._on_preset_changed)
        self._on_kind_changed()

    def _on_kind_changed(self, *_args):
        """選んだ種類に関係のある欄だけを表示する"""
        kind = KINDS[self.combo_kind.currentIndex()]
        for caption, widget, kinds in self.rows:
            caption.setVisible(kind in kinds)
            widget.setVisible(kind in kinds)
        self._on_preset_changed()

    def _on_preset_changed(self, *_args):
        triangle = KINDS[self.combo_kind.currentIndex()] == "triangle"
        preset = self.combo_preset.currentIndex()
        fixed = triangle and preset < len(PRESETS)
        for i, box in enumerate(self.scale_boxes):
            if fixed:
                box.setCurrentIndex(SCALES.index(PRESETS[preset][i]))
            box.setEnabled(not fixed)
        self.update_status()

    def get_values(self):
        kind = KINDS[self.combo_kind.currentIndex()]
        return {
            "kind": kind, "scales": [SCALES[b.currentIndex()] for b in self.scale_boxes],
            "length": self.spin_length.value(),
            "width": self.spin_side.value() if kind == "triangle" else self.spin_width.value(),
            "thickness": self.spin_thick.value(), "margin": self.spin_margin.value(),
            "step": STEPS[self.combo_step.currentIndex()],
            "numbers": self.combo_number.currentIndex() != 2, "mm": self.combo_number.currentIndex() == 1,
            "style": STYLES[self.combo_style.currentIndex()], "line": self.spin_line.value(),
            "both": self.chk_both.isChecked(), "hole": self.spin_hole.value(),
            "radius": self.spin_radius.value(), "name": self.edit_name.text().strip(),
        }

    def update_status(self, *_args):
        if not hasattr(self, "edit_name"):      # 画面を組み立てている途中
            return
        v = self.get_values()
        if v["kind"] != "plain":
            self._show_scale_status(v)
            return
        plan = ruler_layout(v)
        lines = [_t(
            f"全体の大きさ: {plan['x1'] - plan['x0']:g} × {v['width']:g} × {v['thickness']:g} mm",
            f"Overall size: {plan['x1'] - plan['x0']:g} x {v['width']:g} x {v['thickness']:g} mm"
        )]
        if v["hole"] > v["width"] - 4.0:
            lines.append(_t("穴が大きすぎます。幅より4 mm以上小さくしてください。",
                            "The hole is too large. Make it at least 4 mm smaller than the width."))
            self.btn_ok.setEnabled(False)
        else:
            self.btn_ok.setEnabled(True)
        if v["name"] and free_band(v, plan)[1] < 3.0:
            lines.append(_t("幅がせまいので、文字は入りません。", "The ruler is too narrow for the text."))
        lines.append(_t(
            "印刷すると少し縮むことがあります。使う前に、正確な定規と比べてください。",
            "Prints can shrink slightly. Compare it with an accurate ruler before use."
        ))
        self.lbl_status.setText("\n".join(lines))

    def _show_scale_status(self, v):
        total = v["length"] + SCALE_MARGIN * 2
        used = v["scales"][:6 if v["kind"] == "triangle" else 2]
        reach = "、".join(f"1/{s}: {v['length'] * s / 1000.0:g} m" for s in dict.fromkeys(used))
        if get_language() == "English":
            reach = reach.replace("、", ", ")
        lines = [
            _t(f"全体の長さ: {total:g} mm（目盛りの外側に、縮尺の名前を書く余白が付きます）",
               f"Overall length: {total:g} mm (including margins for the scale names)"),
            _t(f"測れる範囲 ／ {reach}", f"Range / {reach}"),
            _t("数字の単位は m です。", "Numbers are in meters."),
        ]
        if v["kind"] == "triangle":
            lines.append(_t("目盛りの数が多いので、作成に時間がかかることがあります。",
                            "This may take a while because there are many graduations."))
        lines.append(_t(
            "印刷すると少し縮むことがあります。使う前に、正確な定規と比べてください。",
            "Prints can shrink slightly. Compare it with an accurate ruler before use."
        ))
        self.btn_ok.setEnabled(True)
        self.lbl_status.setText("\n".join(lines))


def free_band(v, plan):
    """数字と重ならずに文字を入れられる帯の (中心の y, 高さ)"""
    low = plan["used"] + 0.8
    high = v["width"] - (plan["used"] + 0.8 if v["both"] else 1.5)
    return (low + high) / 2.0, high - low


class Tool_MakeRuler:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "ruler.png").replace("\\", "/"),
            "MenuText": "定規・三角スケールの作成",
            "ToolTip": "長さ・幅・厚みを指定して、定規・縮尺定規・三角スケールを作成します",
        }

    def _text_solids(self, text, size, x, y, z, height, max_width=None):
        """中心が (x, y) に来る文字の立体"""
        from Tool.TextStamp.Make3DText import Tool_Make3DText

        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        font = os.path.join(base_dir, "fonts", "M_PLUS_1p", "MPLUS1p-Bold.ttf")
        maker = Tool_Make3DText()
        if not getattr(self, "_font_ratio", 0):
            # フォントの大きさと、実際にできる数字の高さは違うので、一度測って合わせる
            _, sample = maker._build_multiline_text_faces("0", font, 10.0, 1.2, 0)
            self._font_ratio = 10.0 / sample.YLength if sample is not None and sample.YLength > 0 else 1.0
        faces, box = maker._build_multiline_text_faces(text, font, size * self._font_ratio, 1.2, 0)
        if not faces or box is None:
            raise ValueError(_t(f"文字を立体にできませんでした: {text}", f"The text could not be converted: {text}"))
        if max_width and box.XLength > max_width:
            scale = max_width / box.XLength
            matrix = FreeCAD.Matrix()
            matrix.scale(scale, scale, 1.0)
            faces = [f.transformGeometry(matrix) for f in faces]
        solids = []
        for face in faces:
            face.translate(FreeCAD.Vector(x, y, z))
            solids.append(face.extrude(FreeCAD.Vector(0, 0, height)))
        return solids

    def build_shapes(self, v, progress=None):
        """(定規の本体, 目盛りと数字) を作る。彫る場合、2つ目は None"""
        plan = ruler_layout(v)
        x0, x1, width, thickness = plan["x0"], plan["x1"], v["width"], v["thickness"]
        body = Part.makeBox(x1 - x0, width, thickness, FreeCAD.Vector(x0, 0, -thickness))
        radius = min(v["radius"], width / 2.0 - 0.1, (x1 - x0) / 2.0 - 0.1)
        if radius > 0.05:
            # 目盛りのある辺の端は、0 の線が欠けない範囲で丸める
            radius = min(radius, max(0.0, v["margin"] - v["line"])) if v["margin"] < radius else radius
        if radius > 0.05:
            corners = [e for e in body.Edges
                       if abs(e.Vertexes[0].Point.z - e.Vertexes[-1].Point.z) > thickness * 0.5]
            body = body.makeFillet(radius, corners)
        if v["hole"] > 0:
            center = FreeCAD.Vector(x1 - 3.0 - v["hole"] / 2.0, width / 2.0, -thickness - 1)
            body = body.cut(Part.makeCylinder(v["hole"] / 2.0, thickness + 2, center))

        if v["style"] == "raise":
            z, height = 0.0, 0.4
        else:
            height = engrave_depth(thickness)
            z = -height
        marks = [
            Part.makeBox(v["line"], length, height, FreeCAD.Vector(x - v["line"] / 2.0, 0, z))
            for x, length in plan["ticks"]
        ]
        for x, text in plan["numbers"]:
            marks += self._text_solids(text, plan["size"], x, plan["number_y"], z, height)
        if progress:
            progress(45, _t("目盛りを付けています...", "Adding the graduations..."))
        if v["both"]:
            # 反対の辺は、定規を半回転させたときに同じ向きで読めるようにする
            axis = FreeCAD.Vector(v["length"] / 2.0, width / 2.0, 0)
            opposite = []
            for mark in marks:
                turned = mark.copy()
                turned.rotate(axis, FreeCAD.Vector(0, 0, 1), 180)
                opposite.append(turned)
            marks += opposite
        if v["name"]:
            y, band = free_band(v, plan)
            if band >= 3.0:
                marks += self._text_solids(
                    v["name"], min(5.0, band * 0.55), v["length"] / 2.0, y, z, height, v["length"] * 0.8)

        if marks and v["style"] != "raise":
            body = body.cut(marks)
        if body.isNull() or not body.Solids:
            raise ValueError(_t("定規の形を作れませんでした。", "The ruler could not be created."))
        if v["style"] == "engrave" or not marks:
            return body, None
        return body, Part.makeCompound(marks)

    def _scale_marks(self, plan, v, z, height, cache):
        """1本分の縮尺（線・数字・縮尺の名前）。辺が y=0、面が z=0"""
        up = FreeCAD.Vector(0, 0, height)
        line, start = v["line"], plan["start"]
        marks = [
            Part.makeBox(line, length, height, FreeCAD.Vector(x - line / 2.0, start, z))
            for x, length in plan["ticks"]
        ]

        def _text(text, x, max_width=None):
            key = (text, round(plan["size"], 3), max_width)
            if key not in cache:
                cache[key] = self._text_solids(text, plan["size"], 0, 0, z, up.z, max_width)
            for solid in cache[key]:
                copy = solid.copy()
                copy.translate(FreeCAD.Vector(x, plan["number_y"], 0))
                marks.append(copy)

        for x, text in plan["numbers"]:
            _text(text, x)
        # 縮尺の名前は、0 の数字の左側（目盛りの外）に書く
        room = SCALE_MARGIN - plan["size"] * 0.5 - 2.0
        _text(plan["title"], -SCALE_MARGIN + 1.0 + room / 2.0, room)
        return marks

    def _opposite(self, marks, length, width):
        """反対の辺の目盛り。半回転させたときに同じ向きで読める"""
        for mark in marks:
            mark.rotate(FreeCAD.Vector(length / 2.0, width / 2.0, 0), FreeCAD.Vector(0, 0, 1), 180)
        return marks

    def _triangle_body(self, side, length):
        """断面が三角形の棒。1つ目の面が z=0、その手前の辺が y=0"""
        high = side * math.sqrt(3.0) / 2.0
        corners = [(0.0, 0.0), (side, 0.0), (side / 2.0, -high)]
        points = []
        for i, (y, z) in enumerate(corners):
            for near in (corners[i - 1], corners[(i + 1) % 3]):   # とがった角を少し落とす
                points.append((y + (near[0] - y) * TIP / side, z + (near[1] - z) * TIP / side))
        start = -SCALE_MARGIN
        wire = [FreeCAD.Vector(start, y, z) for y, z in points]
        body = Part.Face(Part.makePolygon(wire + [wire[0]])).extrude(
            FreeCAD.Vector(length + SCALE_MARGIN * 2, 0, 0))
        # 持ちやすいように、各面の中央に浅い溝を付ける
        half, depth = side * 0.14, side * 0.05
        radius = (half * half + depth * depth) / (2.0 * depth)
        grooves = []
        for i in range(3):
            groove = Part.makeCylinder(
                radius, length + SCALE_MARGIN * 2 + 2,
                FreeCAD.Vector(start - 1, side / 2.0, radius - depth), FreeCAD.Vector(1, 0, 0))
            grooves.append(self._turn_face(groove, side, i))
        return body.cut(grooves)

    @staticmethod
    def _turn_face(shape, side, index):
        """1つ目の面に作った形を、index 番目の面へ回す"""
        if index:
            center = FreeCAD.Vector(0, side / 2.0, -side * math.sqrt(3.0) / 6.0)
            shape.rotate(center, FreeCAD.Vector(1, 0, 0), 120 * index)
        return shape

    def build_scale(self, v, progress=None):
        """縮尺定規・三角スケールの (本体, 目盛りと数字)"""
        length, width = v["length"], v["width"]
        triangle = v["kind"] == "triangle"
        if triangle:
            body = self._triangle_body(width, length)
            depth, start = 0.5, TIP
        else:
            body = Part.makeBox(length + SCALE_MARGIN * 2, width, v["thickness"],
                                FreeCAD.Vector(-SCALE_MARGIN, 0, -v["thickness"]))
            radius = min(v["radius"], width / 2.0 - 0.1, SCALE_MARGIN - 1.0)
            if radius > 0.05:
                corners = [e for e in body.Edges
                           if abs(e.Vertexes[0].Point.z - e.Vertexes[-1].Point.z) > v["thickness"] * 0.5]
                body = body.makeFillet(radius, corners)
            depth, start = engrave_depth(v["thickness"]), 0.0
        z, height = (0.0, 0.4) if v["style"] == "raise" else (-depth, depth)

        marks, cache = [], {}
        faces = 3 if triangle else 1
        for face in range(faces):
            for edge in range(2):
                plan = scale_layout(v["scales"][face * 2 + edge], length, width, True, start)
                group = self._scale_marks(plan, v, z, height, cache)
                if edge:
                    group = self._opposite(group, length, width)
                marks += [self._turn_face(m, width, face) for m in group]
            if progress:
                progress(15 + int(35 * (face + 1) / faces), _t("目盛りを作っています...", "Creating the graduations..."))
        if v["style"] != "raise":
            if progress:
                progress(55, _t("目盛りを彫っています（少し時間がかかります）...", "Engraving the graduations..."))
            body = body.cut(marks)
        if body.isNull() or not body.Solids:
            raise ValueError(_t("定規の形を作れませんでした。", "The ruler could not be created."))
        return body, None if v["style"] == "engrave" else Part.makeCompound(marks)

    @staticmethod
    def _paint_marks(obj, v, color):
        """彫った目盛りと数字の底を黒く表示する（画面の色だけ。形は変わらない）"""
        depth = 0.5 if v["kind"] == "triangle" else engrave_depth(v["thickness"])
        side = v["width"]
        colors = []
        for face in obj.Shape.Faces:
            c = face.CenterOfMass
            if v["kind"] == "triangle":
                inner = side * math.sqrt(3.0) / 6.0
                y, z = c.y - side / 2.0, c.z + inner
                gap = inner - max(
                    y * math.cos(math.radians(a)) + z * math.sin(math.radians(a)) for a in (90, 210, 330))
            else:
                gap = -c.z
            flat = face.Surface.TypeId == "Part::GeomPlane"
            colors.append((0.05, 0.05, 0.05) if flat and abs(gap - depth) < 1e-3 else color)
        obj.ViewObject.DiffuseColor = colors

    def create(self, v):
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Ruler")
        doc.openTransaction("CreateRuler")
        begin_parts(doc)
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=_t("定規・三角スケールの作成", "Ruler & Triangular Scale Maker"),
                    initial_text=_t("定規の形を作っています...", "Creating the ruler...")
                )
                build = self.build_shapes if v["kind"] == "plain" else self.build_scale
                body, marks = build(v, bar.update)
                title = {
                    "plain": _t("定規", "Ruler"), "scale": _t("縮尺定規", "Scale_ruler"),
                    "triangle": _t("三角スケール", "Triangular_scale"),
                }[v["kind"]]
                for name, label, shape, color in (
                    ("Ruler", f"{title}_{v['length']:g}mm", body, (1.0, 0.86, 0.35)),
                    ("Ruler_Marks", _t("定規の目盛り", "Ruler graduations"), marks, (0.08, 0.08, 0.08)),
                ):
                    if shape is None:
                        continue
                    obj = doc.addObject("Part::Feature", name)
                    obj.Shape = shape
                    obj.Label = label
                    if getattr(obj, "ViewObject", None) is not None:
                        obj.ViewObject.ShapeColor = color
                        try:
                            obj.ViewObject.LineWidth = 1.0
                            if name == "Ruler" and v["style"] == "engrave":
                                self._paint_marks(obj, v, color)
                        except Exception as e:
                            FreeCAD.Console.PrintWarning(f"MakeRuler color: {e}\n")
                bundle_parts(doc, "定規・三角スケール")
                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("完了！", get_language()))
        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"MakeRuler: {e}\n")
            QtWidgets.QMessageBox.critical(
                None, _t("エラー", "Error"),
                _t(f"定規の作成中にエラーが発生しました:\n{e}", f"An error occurred while creating the ruler:\n{e}")
            )
            return False

        gui_doc = FreeCADGui.ActiveDocument
        if gui_doc is not None and hasattr(gui_doc.ActiveView, "fitAll"):
            if v["kind"] == "triangle":
                gui_doc.ActiveView.viewIsometric()
            else:
                gui_doc.ActiveView.viewTop()
            gui_doc.ActiveView.fitAll()
        return True

    def Activated(self):
        dlg = RulerDialog(parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
        if run() != QtWidgets.QDialog.Accepted:
            return
        self.create(dlg.get_values())


FreeCADGui.addCommand("Ring_MakeRuler", Tool_MakeRuler())

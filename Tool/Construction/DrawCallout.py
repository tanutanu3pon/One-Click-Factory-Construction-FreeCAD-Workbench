# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/DrawCallout.py
"""吹き出し・引出線・丸番号を、フォントを選んで図面に置く。厚みのある立体にもできる"""
import re

import FreeCAD
import FreeCADGui
import Part

import Core.CadMarks as CadMarks
import Core.MakeKit as Kit
import Core.PointStage as PointStage
from Core.CadMarks import BOXED, BURST, LEADER, NUMBER, OVAL, ROUND, SQUARE, THOUGHT
from Core.FontPicker import TextFontDialog
from Core.MakeKit import t, vec
from Core.Parts import begin_parts, bundle_parts
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step

PAPER = (1.0, 1.0, 0.94)


def kind_names():
    return [t("角の丸い吹き出し", "Rounded bubble"), t("四角い吹き出し", "Square bubble"), t("だ円の吹き出し", "Oval bubble"), t("考えごと（雲）", "Thought (cloud)"), t("さけび（ギザギザ）", "Shout (spiky)"),
            t("引出線（下線つき）", "Leader with underline"), t("引出線（枠つき）", "Leader with frame"), t("丸番号", "Numbered circle")]


class TextBox(QtWidgets.QPlainTextEdit):
    """何行でも書ける入力欄。1行の欄と同じ名前で使えるようにする"""
    def text(self):
        return self.toPlainText()

    def setText(self, text):
        self.setPlainText(text)


class CalloutDialog(TextFontDialog):
    def __init__(self, size, parent=None):
        super(CalloutDialog, self).__init__(t("吹き出し・引出線を置く", "Callouts & Leaders"), t("文字:", "Text:"), t("ここを確認", "Check here"), parent)
        memory = Kit.memory()
        self.resize(560, 600)
        form = QtWidgets.QFormLayout()
        self.combo_kind = QtWidgets.QComboBox()
        self.combo_kind.addItems(kind_names())
        self.combo_kind.setCurrentIndex(min(max(memory.GetInt("CalloutKind", ROUND), 0), NUMBER))
        form.addRow(t("種類:", "Type:"), self.combo_kind)
        self.picture = QtWidgets.QLabel()
        self.picture.setFixedSize(440, 170)
        self.picture.setStyleSheet("background-color: white; border: 1px solid #aaaaaa;")
        form.addRow(self.picture)
        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setDecimals(2)
        self.spin_size.setRange(0.1, 1000000.0)
        self.spin_size.setValue(size)
        self.spin_size.setSuffix(" mm")
        self.combo_mark = QtWidgets.QComboBox()
        self.combo_mark.addItems([t("矢印", "Arrow"), t("黒丸", "Dot"), t("なし", "None")])
        self.combo_mark.setCurrentIndex(min(max(memory.GetInt("CalloutMark", 0), 0), 2))
        form.addRow(t("文字の大きさ:", "Text size:"), self._pair(self.spin_size, t("引出線の先:", "End of the leader:"), self.combo_mark))
        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems(PointStage.color_names())
        self.combo_color.setCurrentIndex(min(max(memory.GetInt("CalloutColor", 1), 0), 3))
        self.chk_fill = QtWidgets.QCheckBox(t("中を塗って、後ろの線を隠す", "Fill the inside to hide lines behind it"))
        self.chk_fill.setChecked(memory.GetBool("CalloutFill", False))
        form.addRow(t("線と文字の色:", "Color:"), self._pair(self.combo_color, "", self.chk_fill))
        self.chk_solid = QtWidgets.QCheckBox(t("厚みのある立体にする（3Dプリント用）", "Make it solid (for 3D printing)"))
        self.spin_thick = QtWidgets.QDoubleSpinBox()
        self.spin_thick.setRange(0.4, 1000.0)
        self.spin_thick.setValue(2.0)
        self.spin_thick.setSuffix(" mm")
        self.spin_thick.setToolTip(t("文字は、板の厚さの半分だけ盛り上がります", "The text rises by half of the board thickness"))
        form.addRow(t("立体:", "Solid:"), self._pair(self.chk_solid, t("板の厚さ:", "Board thickness:"), self.spin_thick))
        self.layout().insertLayout(1, form)
        for signal in (self.combo_kind.currentIndexChanged, self.combo_mark.currentIndexChanged, self.combo_color.currentIndexChanged, self.chk_fill.toggled, self.chk_solid.toggled):
            signal.connect(self.draw)
        self.draw()

    @staticmethod
    def _pair(first, label, second):
        """1行に2つ並べて、画面の高さをおさえる"""
        row = QtWidgets.QHBoxLayout()
        row.addWidget(first, 1)
        if label:
            row.addWidget(QtWidgets.QLabel(label))
        row.addWidget(second, 1)
        return row

    def make_entry(self):
        box = TextBox()
        box.setMaximumHeight(70)
        return box

    def draw(self, *_args):
        kind = self.combo_kind.currentIndex()
        bubble = kind <= BURST
        self.combo_mark.setEnabled(not bubble)
        self.chk_solid.setEnabled(bubble)
        self.chk_fill.setEnabled(kind != LEADER and not (bubble and self.chk_solid.isChecked()))
        self.spin_thick.setEnabled(bubble and self.chk_solid.isChecked())
        wide, high = (9, 12) if kind == NUMBER else (64, 12)
        form = CadMarks.callout(kind, wide, high, 12, (40, 30), (-45, -28), self.combo_mark.currentIndex())
        image = QtGui.QPixmap(440, 170)
        image.fill(QtGui.QColor(255, 255, 255))
        painter = QtGui.QPainter(image)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            place, k = Kit.fit([(-50, -32), (110, 66)], 440, 170, 8)
            color = tuple(int(255 * c) for c in PointStage.COLORS[self.combo_color.currentIndex()][2])
            fill = (255, 255, 240) if self.chk_fill.isChecked() and self.chk_fill.isEnabled() else (225, 232, 245) if self.chk_solid.isChecked() and bubble else None
            for loop in form["loops"]:
                Kit.polygon(painter, place, CadMarks.run(loop), fill, color)
            for line in form["lines"]:
                Kit.polyline(painter, place, CadMarks.run(line), color)
            for points in form["fills"]:
                Kit.polygon(painter, place, points, color, color)
            for (x, y), r in form["dots"]:
                Kit.polygon(painter, place, Kit.circle(x, y, r), color, color)
            Kit.words(painter, place, k, 40, 30, wide * 1.2, high, "1" if kind == NUMBER else t("文字の見本", "Sample"), color)
        except Exception as e:                       # 下絵が描けなくても、置けるようにする
            FreeCAD.Console.PrintLog(f"DrawCallout: {e}\n")
        finally:
            painter.end()
        self.picture.setPixmap(image)

    def values(self):
        kind = self.combo_kind.currentIndex()
        memory = Kit.memory()
        memory.SetInt("CalloutKind", kind)
        memory.SetInt("CalloutMark", self.combo_mark.currentIndex())
        memory.SetInt("CalloutColor", self.combo_color.currentIndex())
        memory.SetBool("CalloutFill", self.chk_fill.isChecked())
        return {"kind": kind, "text": self.edit_text.text().strip("\n"), "font": self._current_font_path() or Kit.font_path(), "size": self.spin_size.value(), "mark": self.combo_mark.currentIndex(),
                "color": PointStage.COLORS[self.combo_color.currentIndex()][2], "solid": kind <= BURST and self.chk_solid.isChecked(), "fill": kind != LEADER and self.chk_fill.isChecked(), "thick": self.spin_thick.value()}


class Words:
    """文字の面。まん中が原点"""
    def __init__(self, v):
        from Tool.TextStamp.Make3DText import Tool_Make3DText
        faces, b = Tool_Make3DText()._build_multiline_text_faces(v["text"], v["font"], v["size"], 1.3, 1 if v["kind"] == LEADER else 0)
        if not faces or b is None:
            raise ValueError(t("文字を形にできませんでした。別のフォントを選んでください。", "The text could not be converted. Choose another font."))
        middle = vec(-(b.XMin + b.XMax) / 2, -(b.YMin + b.YMax) / 2, -b.ZMin)
        self.faces = [f.translated(middle) for f in faces]
        self.wide, self.high = b.XLength, b.YLength
        edges = [e for f in self.faces for e in f.Edges]
        self.runs = [[(p.x, p.y) for p in e.discretize(Number=5)] for e in edges] if len(edges) <= 600 else [[(x, y) for x, y in CadMarks.box(-self.wide / 2, -self.high / 2, self.wide / 2, self.high / 2)]]


def put(doc, v, words, tip, at):
    """吹き出しを書類に入れる"""
    form = CadMarks.callout(v["kind"], words.wide, words.high, v["size"], at, tip, v["mark"])
    begin_parts(doc)
    made = []

    def _add(name, label, shape, color, lines=False):
        obj = doc.addObject("Part::Feature", name)
        obj.Label, obj.Shape = label, shape
        view = getattr(obj, "ViewObject", None)
        if view is not None:
            view.LineColor = v["color"] if lines else color
            if lines:
                view.LineWidth = 2.0
            else:
                view.ShapeColor = color
                view.DisplayMode = "Shaded"
        made.append(obj)

    here = vec(*at, 0)
    step = 0.01 * v["size"] if v["fill"] and form["loops"] and not v["solid"] else 0.0       # 塗るときは、後ろの線・塗り・線・文字の順に少しずつ上げる
    wires = [PointStage.wire_of(loop, 2 * step) for loop in form["loops"]]
    if v["solid"]:
        plates = [Part.Face(w).extrude(vec(0, 0, v["thick"])) for w in wires]
        _add("Callout_Board", t("吹き出しの板", "Bubble board"), plates[0] if len(plates) == 1 else Part.makeCompound(plates), PAPER)
        rise = [f.translated(here + vec(0, 0, v["thick"])).extrude(vec(0, 0, v["thick"] / 2)) for f in words.faces]
        _add("Callout_Text", t("文字", "Text"), Part.makeCompound(rise), v["color"])
    else:
        up = 3 * step
        if step:
            _add("Callout_Paper", t("塗り", "Fill"), Part.makeCompound([Part.Face(PointStage.wire_of(loop, step)) for loop in form["loops"]]), PAPER)
        lines = wires + [PointStage.wire_of(line, 2 * step) for line in form["lines"] if line]
        if lines:
            _add("Callout_Line", t("線", "Lines"), lines[0] if len(lines) == 1 else Part.makeCompound(lines), v["color"], True)
        ink = [f.translated(here + vec(0, 0, up)) for f in words.faces]
        marks = [Part.Face(Part.makePolygon([vec(x, y, up) for x, y in points + points[:1]])) for points in form["fills"]]
        marks += [Part.Face(Part.Wire([Part.Circle(vec(*c, up), vec(0, 0, 1), r).toShape()])) for c, r in form["dots"]]
        if marks:                                    # ミラーのとき、文字は裏返さず、矢印は裏返すので、分けておく
            _add("Callout_Mark", t("矢印", "Arrow"), Part.makeCompound(marks), v["color"])
        _add("Callout_Text", t("文字", "Text"), Part.makeCompound(ink), v["color"])
    title = " ".join(v["text"].split())[:20]
    part = bundle_parts(doc, t("吹き出し", "Callout"))
    (part or made[0]).Label = t(f"吹き出し {title}", f"Callout {title}")
    return made


def following(text):
    """丸番号の、次の番号。数字で終わらない文字なら、そのまま"""
    m = re.search(r"(\d+)$", text)
    return text[:m.start()] + str(int(m.group(1)) + 1).zfill(len(m.group(1))) if m else text


class CalloutStage(PointStage.PointStage):
    def __init__(self, v):
        self.v, self.words, self.failed = v, Words(v), False
        super(CalloutStage, self).__init__(t("吹き出し・引出線を置く", "Callouts & Leaders"),
                                           [t("指す所（しっぽや矢印の先）をクリック", "Click the point to indicate (tip of the tail or arrow)"), t("文字を置く所をクリック", "Click where the text goes")], 2, self.make, self.sketch)

    def sketch(self, points):
        if len(points) < 2:
            return [points]
        v, (tip, at) = self.v, points[:2]
        form = CadMarks.callout(v["kind"], self.words.wide, self.words.high, v["size"], at, tip, v["mark"])
        runs = [CadMarks.run(p, 0.25) for p in form["loops"] + form["lines"] if p] + [p + p[:1] for p in form["fills"]] + [Kit.circle(x, y, r, 12) for (x, y), r in form["dots"]]
        return runs + [[(x + at[0], y + at[1]) for x, y in r] for r in self.words.runs]

    def make(self, points):
        with undo_step(self.doc, "Callout"):
            made = put(self.doc, self.v, self.words, points[0], points[1])
            self.doc.recompute()
        self.field.update([o.Name for o in made])
        if self.v["kind"] != NUMBER:
            return False
        self.v["text"] = following(self.v["text"])   # 丸番号は、次の番号を続けて置ける
        self.words = Words(self.v)
        self.say(t(f"次は「{self.v['text']}」です。終わるときは Esc を押してください。", f"Next: \"{self.v['text']}\". Press Esc to finish."))
        return True


class Tool_DrawCallout:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "draft_callout.png"), "MenuText": "吹き出し・引出線を置く",
                "ToolTip": "吹き出し、引出線、丸番号を図面に置きます。8種類の形とフォントを選び、指す所と文字の所をクリックします。厚みのある立体にもできます（AutoCADのマルチ引出線 MLEADER）"}

    def Activated(self):
        dlg = CalloutDialog(PointStage.typical_size(FreeCAD.ActiveDocument), FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        try:
            stage = CalloutStage(dlg.values())
        except Exception as e:
            FreeCAD.Console.PrintError(f"DrawCallout: {e}\n")
            QtWidgets.QMessageBox.critical(None, t("エラー", "Error"), t(f"作成できませんでした。\n{e}", f"Could not create it.\n{e}"))
            return
        QtCore.QTimer.singleShot(0, stage.start)     # 画面が閉じてから、クリックを受け取る


FreeCADGui.addCommand("Construction_DrawCallout", Tool_DrawCallout())

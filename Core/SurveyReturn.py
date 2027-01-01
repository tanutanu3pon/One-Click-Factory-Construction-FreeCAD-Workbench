# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SurveyReturn.py
"""測量の計算の逆: 現場で測った距離と夾角から、点の座標と、設計とのずれを求める画面"""
import math

import FreeCAD
import Part

import Core.SheetFile as SheetFile
import Core.Survey as Survey
import Core.SurveyGuide as SurveyGuide
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtWidgets
from Core.Undo import undo_step

LIMIT = 2000


def titles():
    return [_t("点名", "Name"), _t("測った距離 m", "Distance (m)"), _t("測った夾角", "Angle"), _t("天頂角", "Zenith"),
            _t("X（北）m", "N (m)"), _t("Y（東）m", "E (m)"), _t("Z（高さ）m", "Z (m)"),
            _t("北へのずれ mm", "Off N (mm)"), _t("東へのずれ mm", "Off E (mm)"), _t("設計とのずれ mm", "Offset (mm)")]


class ReturnDialog(TranslatedDialog):
    """main = 測量の計算の画面。機械点・バック点・対象点・距離の補正は、そちらの物を使う
    letters(高さ) = 点名の文字を作る物、read_sheet(ファイル, 列の数) = エクセルの行の一覧"""
    def __init__(self, main, letters, read_sheet):
        super(ReturnDialog, self).__init__(main)
        self.main, self.letters, self.read_sheet = main, letters, read_sheet
        self.answer, self.busy = None, False
        self.setWindowTitle(_t("測った値から点の座標を出す", "Coordinates from Measured Values"))
        self.resize(980, 620)
        layout = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel(_t(
            "点名・測った距離・測った夾角を表に打ちます。角度は 45.30'15\" か 45.3015 のように打ちます。書き出した「測量計算書」に測った値を書き込んで、そのまま読み込むこともできます。"
            "対象点と同じ点名なら、設計とのずれも出ます。",
            "Type the name, the distance and the angle, such as 45.30'15\" or 45.3015. You can also fill in the exported field sheet and import it. "
            "If a name matches a target, the offset from the design is shown."))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.lbl_base = QtWidgets.QLabel()
        self.lbl_base.setWordWrap(True)
        layout.addWidget(self.lbl_base)

        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.combo_kind = QtWidgets.QComboBox()
        self.combo_kind.addItems([_t("水平距離", "Horizontal distance"), _t("斜距離（天頂角も入れる）", "Slope distance (zenith angle needed)")])
        form.addRow(_t("測った距離:", "Distance is:"), self.combo_kind)
        self.combo_angle = QtWidgets.QComboBox()
        self.combo_angle.addItems([_t("度分秒（45.3015 は 45°30′15″）", "Deg-min-sec (45.3015 means 45°30′15″)"),
                                   _t("小数の度（45.3015 は 45.3015°）", "Decimal degrees (45.3015 means 45.3015°)")])
        form.addRow(_t("数字だけの角度:", "Plain numbers are:"), self.combo_angle)
        row = QtWidgets.QHBoxLayout()
        self.spin_ih, self.spin_th = main._spin(0, 10, main.spin_ih.value(), 3, " m", 0.01), main._spin(0, 20, main.spin_th.value(), 3, " m", 0.01)
        row.addWidget(QtWidgets.QLabel(_t("器械高:", "Instrument:")))
        row.addWidget(self.spin_ih)
        row.addWidget(QtWidgets.QLabel(_t("目標高:", "Target:")))
        row.addWidget(self.spin_th)
        form.addRow(_t("高さ（天頂角があるとき）:", "Heights (with zenith):"), row)

        self.table = QtWidgets.QTableWidget(12, 10)
        self.table.setHorizontalHeaderLabels(titles())
        layout.addWidget(self.table, 1)

        def _button(row, text, slot):
            button = QtWidgets.QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(slot)
            row.addWidget(button)
            return button

        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        _button(row, _t("測った値を読み込む（測量計算書・Excel・CSV）", "Import measured values (field sheet, Excel, CSV)"), self.load)
        _button(row, _t("行を増やす", "Add rows"), lambda *_a: self.table.setRowCount(self.table.rowCount() + 10))
        _button(row, _t("すべて消す", "Clear"), self.clear)
        self.lbl_state = QtWidgets.QLabel()
        self.lbl_state.setWordWrap(True)
        layout.addWidget(self.lbl_state)
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        self.btn_run = _button(row, _t("計算開始", "Calculate"), self.calculate)
        self.btn_run.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_draw = _button(row, _t("図面に点を描く", "Draw the points"), self.draw)
        self.btn_save = _button(row, _t("Excelに書き出す", "Export to Excel"), self.export)
        close = _button(row, _t("閉じる", "Close"), self.close)
        for button in (self.btn_draw, self.btn_save, close):
            button.setStyleSheet("padding: 8px;")
        self.table.itemChanged.connect(self.edited)
        self.combo_kind.currentIndexChanged.connect(self.forget)
        self.combo_angle.currentIndexChanged.connect(self.forget)
        self.spin_ih.valueChanged.connect(self.forget)
        self.spin_th.valueChanged.connect(self.forget)
        self.renew()

    # ---- 表
    def cell(self, row, col):
        item = self.table.item(row, col)
        return str(item.text()).strip() if item is not None else ""

    def put(self, row, col, text, fixed=False):
        item = QtWidgets.QTableWidgetItem(text)
        if fixed:
            item.setFlags(QtCore.Qt.ItemIsSelectable | QtCore.Qt.ItemIsEnabled)
        if col:
            item.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.table.setItem(row, col, item)

    def edited(self, *_args):
        if not self.busy:
            self.forget()

    def forget(self, *_args):
        self.answer = None
        busy, self.busy = self.busy, True
        for row in range(self.table.rowCount()):
            for col in range(4, 10):
                if self.cell(row, col):
                    self.put(row, col, "", True)
        self.busy = busy
        self.btn_draw.setEnabled(False)
        self.btn_save.setEnabled(False)

    def clear(self, *_args):
        self.table.setRowCount(0)
        self.table.setRowCount(12)
        self.forget()
        self.say("")

    def renew(self):
        """元の画面の機械点などを表示し直す"""
        ends = []
        for role, label in ((0, _t("機械点", "Station")), (1, _t("バック点", "Backsight"))):
            p = self.main.point(role)
            ends.append(f"{label}: {self.main.cell(role, 1)}（{p[0]:.3f}, {p[1]:.3f}）" if p else
                        f"<span style='color:#b34700;'>{label}: {_t('まだ入っていません', 'not set')}</span>")
        self.lbl_base.setText("　".join(ends) + f"<br>{self.main.facts_text()}")
        self.forget()

    def say(self, text):
        self.lbl_state.setText(text)

    def warn(self, text):
        QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), text)

    # ---- 読み込み
    def load(self, *_args):
        if not SurveyGuide.ask(self, SurveyGuide.measured_guide()):
            return
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, _t("測った値の表を選ぶ", "Choose the measured values"), "", _t("測った値", "Measured values") + " (*.xlsx *.xlsm *.csv *.txt)")
        if not path:
            return
        try:
            if path.lower().endswith((".xlsx", ".xlsm")):
                rows = self.read_sheet(path, 20)
            else:
                with open(path, "rb") as f:
                    rows = Survey.rows_of(f.read())
            found, sheet = Survey.measured_of(rows)
        except Exception as e:
            FreeCAD.Console.PrintError(f"SurveyReturn: {e}\n")
            self.warn(_t(f"ファイルを読めませんでした。\n{e}", f"The file could not be read.\n{e}"))
            return
        if not found:
            self.warn(_t("測量計算書の「測った距離 m」の欄に、まだ数字がありません。", "The measured distance column of the field sheet is still empty.")
                      if sheet else _t("測った値が見つかりませんでした。\nA列から、点名・距離・夾角・天頂角（なくてもよい）の順に並べてください。",
                                       "No measured values were found.\nUse the order: name, distance, angle, zenith (optional), starting in column A."))
            return
        notes = []
        if sheet and sheet["station"] and sheet["back"]:
            if not self.adopt(sheet):
                return
            self.combo_kind.setCurrentIndex(0)      # 計算書の「測った距離」は水平距離
            if sheet["assumed"]:
                notes.append(_t(f"測った夾角が空の {sheet['assumed']} 点は、計算した夾角どおりに測ったものとします。",
                                f"{sheet['assumed']} point(s) without a measured angle use the calculated angle."))
            if not sheet["facts"].startswith(self.main.facts_text()):
                notes.append(_t(f"<span style='color:#b34700;'>距離の補正が、計算書を作ったときと違います。元の画面で同じ設定にしてください。</span><br>計算書: {sheet['facts']}",
                                f"<span style='color:#b34700;'>The distance correction differs from the field sheet. Set the same one in the main window.</span><br>Field sheet: {sheet['facts']}"))
        self.busy = True
        self.table.setRowCount(0)
        self.table.setRowCount(max(min(len(found), LIMIT), 12))
        for r, line in enumerate(found[:LIMIT]):
            for col, text in enumerate(line):
                self.put(r, col, text)
        self.busy = False
        self.renew()
        self.say("<br>".join([_t(f"{min(len(found), LIMIT)} 点を読み込みました。", f"{min(len(found), LIMIT)} point(s) imported.")] + notes))

    def adopt(self, sheet):
        """計算書の機械点・バック点・対象点を、元の画面に入れる。違う点が入っていたら確かめる。やめるなら False"""
        ends = (sheet["station"], sheet["back"])
        now = [self.main.point(0), self.main.point(1)]
        same = all(p is not None and math.dist(p, e[1]) < 0.002 for p, e in zip(now, ends))
        if same and self.main.table.rowCount() > 2:
            return True
        if any(now) and not same:
            box = QtWidgets.QMessageBox
            if box.question(self, str(self.windowTitle()), _t(
                    "この計算書の機械点・バック点は、今の画面と違います。\n計算書の点に入れ替えますか？",
                    "The station or backsight in this sheet differs from the main window.\nReplace them with the points in the sheet?"),
                    box.Yes | box.No) != box.Yes:
                return False
        self.main.adopt(ends, sheet["targets"])
        return True

    # ---- 計算
    def calculate(self, *_args):
        self.forget()
        station, back = self.main.point(0), self.main.point(1)
        if station is None or back is None:
            self.warn(_t("元の画面で、機械点とバック点を入れてください。", "Set the station and the backsight in the main window."))
            return False
        fix, facts, trouble = self.main.correction()
        if trouble:
            self.warn(trouble)
            return False
        design = {}
        for _r, name, p in self.main.targets():
            if p is not None and name:
                design.setdefault(name, p)
        decimal, slope = self.combo_angle.currentIndex() == 1, self.combo_kind.currentIndex() == 1
        out, bad = [], []
        for r in range(self.table.rowCount()):
            name, length, angle, zenith = (self.cell(r, c) for c in range(4))
            if not (length or angle):
                continue
            size, turn = Survey.number(length), Survey.read_angle(angle, decimal)
            lean = Survey.read_angle(zenith, decimal) if zenith else None
            item = None
            if size is not None and turn is not None and (lean is not None or not zenith):
                try:
                    item = Survey.locate(station, back, turn, size, fix, lean, slope, (self.spin_ih.value(), self.spin_th.value()))
                except Survey.SurveyError:
                    self.warn(_t("機械点とバック点が同じ位置です。", "The station and the backsight are the same point."))
                    return False
            if item is None:
                bad.append(str(r + 1))
                continue
            item.update(row=r, name=name or f"M{r + 1}", length=size, zenith=lean, design=design.get(name))
            if item["design"]:
                item["off"] = tuple((item["point"][i] - item["design"][i]) * 1000.0 for i in range(2))
            out.append(item)
        if bad:
            self.warn(_t(f"{'、'.join(bad[:5])} 行目を計算できません。\n距離と角度を確かめてください。斜距離のときは、天頂角（0°〜180°）も要ります。",
                         f"Row {', '.join(bad[:5])} cannot be calculated.\nCheck the distance and the angle. Slope distances also need a zenith angle (0 to 180 degrees)."))
            return False
        if not out:
            self.warn(_t("測った距離と夾角を入れてください。", "Enter the measured distances and angles."))
            return False
        self.busy = True
        for item in out:
            r, p = item["row"], item["point"]
            self.put(r, 0, item["name"])
            self.put(r, 2, Survey.dms(item["angle"]))           # どう読んだかが分かるように、度分秒に直して見せる
            if item["zenith"] is not None:
                self.put(r, 3, Survey.dms(item["zenith"]))
            for col, text in ((4, f"{p[0]:.4f}"), (5, f"{p[1]:.4f}"), (6, f"{p[2]:.4f}" if item["level"] else "")):
                self.put(r, col, text, True)
            if item["design"]:
                for col, text in ((7, f"{item['off'][0]:+.0f}"), (8, f"{item['off'][1]:+.0f}"), (9, f"{math.hypot(*item['off']):.0f}")):
                    self.put(r, col, text, True)
        self.busy = False
        self.table.resizeColumnsToContents()
        self.answer = {"station": (self.main.cell(0, 1), station), "back": (self.main.cell(1, 1), back), "points": out, "facts": facts}
        self.btn_draw.setEnabled(True)
        self.btn_save.setEnabled(True)
        text = _t(f"<b>{len(out)} 点の座標を出しました。</b>", f"<b>{len(out)} point(s) calculated.</b>")
        compared = [i for i in out if i["design"]]
        if compared:
            worst = max(compared, key=lambda i: math.hypot(*i["off"]))
            text += _t(f"設計とのずれが一番大きいのは {worst['name']} の {math.hypot(*worst['off']):.0f} mm です。",
                       f" The largest offset is {math.hypot(*worst['off']):.0f} mm at {worst['name']}.")
        self.say(text)
        return True

    # ---- 図面とExcel
    def draw(self, *_args):
        """測った点を、点名の付いた点として図面に描く。別の機械点で測った点も残るように、前の点は消さない"""
        if self.answer is None:
            return
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Survey")
        k = 1.0 if self.main.combo_unit.currentIndex() == 1 else 1000.0
        station, points = self.answer["station"], self.answer["points"]
        red = (0.86, 0.10, 0.12)
        size = max(p["plan"] for p in points) * k * 0.02
        try:
            with undo_step(doc, "SurveyReturn"):
                group = doc.addObject("App::DocumentObjectGroup", "SurveyMeasured")
                group.Label = _t(f"測った点（{station[0]}から）", f"Measured points (from {station[0]})")
                letters, names = self.letters(size), []
                for item in points:
                    p = FreeCAD.Vector(item["point"][1] * k, item["point"][0] * k, item["point"][2] * k)
                    obj = doc.addObject("Part::Feature", "Measured")
                    obj.Label, obj.Shape = item["name"], Part.Vertex(p)
                    if getattr(obj, "ViewObject", None) is not None:
                        obj.ViewObject.PointColor, obj.ViewObject.PointSize = red, 8
                    group.addObject(obj)
                    plain = "".join(item["name"].split())
                    if plain and all(32 < ord(c) < 127 for c in plain):         # 使うフォントには英数字しかない
                        names.append(letters.write(plain, p + FreeCAD.Vector(-size * 0.5, -size, 0), 0.0))
                if names:
                    obj = doc.addObject("Part::Feature", "Survey_MeasuredNames")
                    obj.Label, obj.Shape = _t("点名", "Point names"), Part.makeCompound(names)
                    if getattr(obj, "ViewObject", None) is not None:
                        obj.ViewObject.ShapeColor, obj.ViewObject.DisplayMode, obj.ViewObject.Selectable = red, "Shaded", False
                    group.addObject(obj)
                doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"SurveyReturn: {e}\n")
            self.warn(_t(f"図面に描けませんでした。\n{e}", f"The points could not be drawn.\n{e}"))
            return
        self.say(_t(f"{len(points)} 点を図面に描きました。", f"{len(points)} point(s) drawn."))

    def export(self, *_args):
        if self.answer is None:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, _t("Excelに書き出す", "Export to Excel"), _t("測量結果.xlsx", "survey_result.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            SheetFile.save(path, [sheet_of(self.answer)])
        except OSError as e:
            FreeCAD.Console.PrintError(f"SurveyReturn: {e}\n")
            self.warn(_t("保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてからもう一度押してください。",
                         "The file could not be saved. If it is open in Excel, close it and try again."))
            return
        QtWidgets.QMessageBox.information(self, str(self.windowTitle()), _t(f"書き出しました。\n{path}", f"Saved.\n{path}"))


def sheet_of(done):
    """測った点の座標と、設計とのずれの表"""
    head = titles()
    rows = [[(_t("測量結果（測った点の座標）", "Survey Result: Coordinates of Measured Points"), "title")],
            [(_t("現場名:", "Site:"), "bold"), None, None, (_t("日付:", "Date:"), "bold"), None, (_t("観測者:", "Observer:"), "bold")]]
    for label, (name, p) in ((_t("機械点", "Station"), done["station"]), (_t("バック点", "Backsight"), done["back"])):
        rows.append([(f"{label}: {name}　X {p[0]:.3f}　Y {p[1]:.3f}　Z {p[2]:.3f}", "text")])
    rows += [[(" / ".join(f"{k}: {v}" for k, v in done["facts"]), "note")], [(t, "head") for t in head]]
    top = len(rows)
    for i in done["points"]:
        p = i["point"]
        line = [(i["name"], "cell"), (i["length"], "metre"), (Survey.dms(i["angle"]), "deg"),
                (Survey.dms(i["zenith"]) if i["zenith"] is not None else "", "deg"),
                (round(p[0], 4), "metre"), (round(p[1], 4), "metre"), (round(p[2], 4) if i["level"] else "", "metre")]
        if i["design"]:
            line += [(round(i["off"][0]), "milli"), (round(i["off"][1]), "milli"), (round(math.hypot(*i["off"])), "center")]
        else:
            line += [("", "milli"), ("", "milli"), ("", "center")]
        rows.append(line)
    return SheetFile.Sheet(_t("測量結果", "Result"), [16, 15, 15, 14, 15, 15, 13, 15, 15, 17], rows, top, True,
                           ["A1:J1", "A3:J3", "A4:J4", "A5:J5"])

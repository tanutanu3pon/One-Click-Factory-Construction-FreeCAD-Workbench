# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/CalcRoadProfile.py
"""測点の高さから、道路の天端の高さを細かく計算する（縦断計画）"""
import math
import os

import FreeCAD
import FreeCADGui
import Part

import Core.RoadGeometry as RoadGeometry
import Core.RoadProfile as RoadProfile
import Core.SheetFile as SheetFile
import Core.SimaFile as SimaFile
import Core.Survey as Survey
import Core.SurveyGuide as SurveyGuide
import Tool.Construction.MakeExcelSurface as Excel
from Core.Controller import TranslatedDialog
from Core.Language import get_language, tr as _t
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step
from Tool.Construction.MakePathRoad import Letters, saved_profiles

MAX_POINTS, MAX_ROWS, SHOWN = 500, 100000, 3000
SAMPLE = (("No.0", "10.000", ""), ("No.5", "14.000", ""), ("No.10", "11.000", ""), ("No.15", "12.500", ""))
PICTURE = (900, 270)
RED, BLUE, GREEN, GRAY = (200, 40, 40), (30, 100, 200), (20, 140, 70), (150, 160, 175)


def kind_text(kind):
    way, curve = kind
    text = {"up": _t("上り", "Up"), "down": _t("下り", "Down"), "flat": _t("水平", "Level")}[way]
    return text + {"crest": _t("・山なり（凸）", ", crest"), "sag": _t("・谷なり（凹）", ", sag"), "": ""}[curve]


def mark_text(names):
    words = {"start": _t("始点", "Start"), "end": _t("終点", "End"), "pvi": _t("勾配の変わる点", "Grade point (PVI)"),
             "point": _t("登録した点", "Entered point"), "bvc": _t("曲線の始まり", "Curve start (BVC)"), "evc": _t("曲線の終わり", "Curve end (EVC)"),
             "high": _t("山の頂上", "High point"), "low": _t("谷の底", "Low point")}
    return "、".join(words[n] for n in names) if get_language() != "English" else ", ".join(words[n] for n in names)


def guide():
    """読み込む表の書き方（案内の画面とひな形に使う）"""
    return (
        _t("測点の高さの書き方", "How to Write the Station Heights"),
        [(_t("測点", "Station"), "word", _t("必ず入れます", "Required")),
         (_t("計画高 m", "Height (m)"), "metre", _t("必ず入れます", "Required")),
         (_t("縦断曲線の長さ m", "Curve length (m)"), "metre", _t("空なら自動", "Empty = automatic"))],
        [("No.0", "10.000", ""), ("No.5", "14.000", "60"), ("No.10+5.5", "11.000", ""), ("No.15", "12.500", "")],
        [_t("A列の1行目から、この順に並べます。1行目に見出しがあっても読めます。", "Start at cell A1 and keep this column order. A header row is fine."),
         _t("測点は No.3+5.5 のほか、始まりからの距離 65.5（m）でも書けます。", "Stations can be No.3+5.5, 0+065.5, or a plain distance such as 65.5 (m)."),
         _t("入れるのは、勾配の変わる所だけで十分です。まっすぐな坂の途中の測点は、書かなくても計算します。",
            "Enter only the points where the grade changes. Heights between them are calculated."),
         _t("Excelは、一番左のシートだけを読みます。CSVも同じ並びです。", "Only the leftmost Excel sheet is read. CSV uses the same order."),
         _t("SIMA（.sim）は、路線の点か、No.3+5 のような名前の点の標高を、計画高として読みます。", "SIMA (.sim): the elevations of route points, or of points named like No.3+5, are used.")],
        _t("測点の高さ.xlsx", "station_heights.xlsx"))


class ProfileDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(ProfileDialog, self).__init__(parent)
        self.setWindowTitle(_t("道路の高さを計算（縦断計画）", "Road Heights (Vertical Profile)"))
        self.resize(960, 840)
        self.busy, self.plan, self.rows = False, None, []
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.refresh)
        layout = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel(_t(
            "勾配の変わる測点と、その高さを入れます。間の高さは自動で計算し、勾配の変わり目は放物線（縦断曲線）でなめらかにつなぎます。",
            "Enter the stations where the grade changes and their heights. Heights in between are calculated, and grade changes are "
            "smoothed with parabolic vertical curves."))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.picture = QtWidgets.QLabel()
        self.picture.setAlignment(QtCore.Qt.AlignCenter)
        layout.addWidget(self.picture)
        self.lbl_check = QtWidgets.QLabel()
        self.lbl_check.setWordWrap(True)
        layout.addWidget(self.lbl_check)
        tabs = QtWidgets.QTabWidget()
        layout.addWidget(tabs, 1)

        # ---- 1. 測点の高さ
        page = QtWidgets.QWidget()
        side = QtWidgets.QVBoxLayout(page)
        tabs.addTab(page, _t("① 測点の高さを入れる", "1. Station heights"))
        self.table = QtWidgets.QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([
            _t("測点", "Station"), _t("計画高 m", "Height (m)"), _t("曲線の長さ m（空なら自動）", "Curve length (empty: auto)"),
            _t("距離 m", "Distance (m)"), _t("この先の勾配 %", "Next grade %"), _t("曲線", "Curve"), _t("使う長さ m", "Used length (m)"),
            _t("半径 m", "Radius (m)"), _t("曲線を入れた高さ m", "Final height (m)")])
        self.table.itemChanged.connect(self.edited)
        side.addWidget(self.table)
        row = QtWidgets.QHBoxLayout()
        side.addLayout(row)
        self._button(row, _t("行を増やす", "Add rows"), lambda *_a: self.table.setRowCount(self.table.rowCount() + 5))
        self._button(row, _t("選んだ行を消す", "Delete rows"), self.delete_rows)
        self._button(row, _t("すべて消す", "Clear"), self.clear_rows)
        self._button(row, _t("Excel・CSV・SIMAから読み込む", "Import Excel / CSV / SIMA"), self.load)

        # ---- 2. 計算の決め方
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        tabs.addTab(page, _t("② 計算の決め方", "2. Settings"))

        def _combo(label, items, index=0):
            box = QtWidgets.QComboBox()
            box.addItems(items)
            box.setCurrentIndex(index)
            box.currentIndexChanged.connect(self.later)
            form.addRow(label, box)
            return box

        def _spin(label, value, low, high, step, suffix, decimals):
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(decimals)
            spin.setRange(low, high)
            spin.setSingleStep(step)
            spin.setValue(value)
            spin.setSuffix(suffix)
            spin.valueChanged.connect(self.later)
            form.addRow(label, spin)
            return spin

        self.combo_through = _combo(_t("入れた高さの意味:", "The entered height is:"), [
            _t("前後の坂をまっすぐ延ばして交わる点（設計図の書き方）", "The point where the two grades meet (PVI, as on drawings)"),
            _t("道路が必ず通る高さ（曲線を入れても、その高さになる）", "The final road height (the curve passes through it)")])
        self.speeds = sorted(RoadProfile.STANDARD, reverse=True)
        self.combo_speed = _combo(_t("設計速度（曲線の長さを自動で決める）:", "Design speed (for automatic curves):"),
                                  [f"{s} km/h" for s in self.speeds] + [_t("使わない（長さが空の所は折れたまま）", "None (no curve where the length is empty)")],
                                  self.speeds.index(40))
        self.spin_pitch = _spin(_t("高さを出す間隔:", "Interval:"), 1.0, 0.1, 100, 1, " m", 2)
        self.combo_style = _combo(_t("測点の書き方:", "Station format:"), ["No.1+5.5", "0+025.5"], 1 if get_language() == "English" else 0)
        self.spin_unit = _spin(_t("No. が1つ進む長さ:", "Length of one No.:"), 20.0, 1, 1000, 10, " m", 1)
        self.combo_fall = _combo(_t("道路の端の高さ（横断勾配）:", "Edge heights (cross fall):"), [
            _t("出さない", "Not calculated"), _t("中央が高い（両側へ下がる）", "Crown (both sides down)"),
            _t("左へ下がる（進む方向に向かって）", "Down to the left (facing forward)"),
            _t("右へ下がる（進む方向に向かって）", "Down to the right (facing forward)")])
        self.spin_half = _spin(_t("中心から端までの幅（片側）:", "Half width:"), 3.0, 0.1, 50, 0.5, " m", 3)
        self.spin_fall = _spin(_t("横断勾配:", "Cross fall:"), 2.0, 0, 12, 0.5, " %", 2)
        note = QtWidgets.QLabel(_t(
            "自動の曲線の長さは、道路構造令（第22条）の最小の半径と最小の長さから決め、5 m 単位に切り上げます。<br>"
            "曲線がとなりと重なるときは、入る長さまで短くして、注意を出します。",
            "Automatic lengths follow the minimum radius and length of the Japanese Road Structure Ordinance (Article 22), rounded up to 5 m.<br>"
            "If a curve would overlap the next one, it is shortened and a note is shown."))
        form.addRow(note)

        # ---- 3. 高さの一覧
        page = QtWidgets.QWidget()
        side = QtWidgets.QVBoxLayout(page)
        tabs.addTab(page, _t("③ 高さの一覧", "3. Heights"))
        self.list = QtWidgets.QTableWidget(0, 8)
        side.addWidget(self.list)
        self.lbl_list = QtWidgets.QLabel()
        side.addWidget(self.lbl_list)

        self.lbl_state = QtWidgets.QLabel()
        self.lbl_state.setWordWrap(True)
        layout.addWidget(self.lbl_state)
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        row.addWidget(QtWidgets.QLabel(_t("計画の名前:", "Profile name:")))
        self.edit_name = QtWidgets.QLineEdit()
        row.addWidget(self.edit_name)
        row.addWidget(QtWidgets.QLabel(_t("図面の単位:", "Drawing unit:")))
        self.combo_scale = QtWidgets.QComboBox()
        self.combo_scale.addItems(["1 = 1 mm", "1 = 1 m"])
        row.addWidget(self.combo_scale)
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        self.btn_draw = self._button(row, _t("縦断図を描いて、計画を保存", "Draw and save the profile"), self.draw, True)
        self.btn_save = self._button(row, _t("Excelに書き出す", "Export to Excel"), self.export, True)
        self._button(row, _t("閉じる", "Close"), self.close, True)

        saved = saved_profiles()
        if saved:                               # 前に保存した計画の続きから
            name, plan = saved[-1]
            style, unit = self.numbering()
            self.fill([(RoadGeometry.station_name(s, style, unit), f"{z:.4f}",
                        f"{plan.curves[i]['length']:g}" if i in plan.curves else ("0" if 0 < i < len(plan.s) - 1 else ""))
                       for i, (s, z) in enumerate(zip(plan.s, plan.z))])
            self.edit_name.setText(name)
            self.say(_t(f"保存してある「{name}」を開きました。", f"Opened the saved profile \"{name}\"."))
        else:
            self.fill([(RoadGeometry.station_name(RoadProfile.read_station(s), *self.numbering()), z, c) for s, z, c in SAMPLE])
            self.edit_name.setText(_t("縦断計画1", "Profile 1"))
            self.say(_t("表に入っているのは見本です。書きかえるか、「すべて消す」を押して入れてください。",
                        "The table holds a sample. Edit it, or press Clear and enter your own."))
        self.refresh()

    @staticmethod
    def _button(row, text, slot, large=False):
        button = QtWidgets.QPushButton(text)
        button.setAutoDefault(False)
        if large:
            button.setStyleSheet("padding: 8px;")
        button.clicked.connect(slot)
        row.addWidget(button)
        return button

    # ---- 表
    def cell(self, row, col):
        item = self.table.item(row, col)
        return str(item.text()).strip() if item is not None else ""

    @staticmethod
    def _put(table, row, col, text, fixed=False, right=True):
        item = QtWidgets.QTableWidgetItem(text)
        if fixed:
            item.setFlags(QtCore.Qt.ItemIsSelectable | QtCore.Qt.ItemIsEnabled)
            if table.columnCount() == 9:        # 入力の表で、計算した欄を見分けられるように
                item.setBackground(QtGui.QBrush(QtGui.QColor(238, 241, 246)))
                item.setForeground(QtGui.QBrush(QtGui.QColor(40, 50, 65)))
        if right:
            item.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        table.setItem(row, col, item)

    def fill(self, rows):
        self.busy = True
        self.table.setRowCount(0)
        self.table.setRowCount(max(len(rows) + 3, 8))
        for r, line in enumerate(rows):
            for c, text in enumerate(line):
                self._put(self.table, r, c, text, right=c > 0)
        self.busy = False
        self.table.resizeColumnsToContents()

    def edited(self, *_args):
        if not self.busy:
            self.timer.start()

    def later(self, *_args):
        self.timer.start()

    def delete_rows(self, *_args):
        for r in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(r)
        self.refresh()

    def clear_rows(self, *_args):
        self.fill([])
        self.say("")
        self.refresh()

    def say(self, text):
        self.lbl_state.setText(text)

    def warn(self, text):
        QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), text)

    def numbering(self):
        return ("no", "km")[self.combo_style.currentIndex()], self.spin_unit.value()

    def name(self, s):
        return RoadGeometry.station_name(s, *self.numbering())

    # ---- 計算
    def read(self):
        """表を読む。([(行, 位置, 高さ, 長さか None), ...] 位置の順, 困りごとの一覧)"""
        found, bad = [], []
        for r in range(self.table.rowCount()):
            station, height, size = (self.cell(r, c) for c in range(3))
            if not (station or height or size):
                continue
            s, z = RoadProfile.read_station(station, *self.numbering()), Survey.number(height)
            length = Survey.number(size) if size else None
            if s is None:
                bad.append(_t(f"{r + 1}行目: 測点を読めません（No.3+5.5 か 65.5 のように書きます）。", f"Row {r + 1}: the station cannot be read (use No.3+5.5 or 65.5)."))
            elif z is None:
                bad.append(_t(f"{r + 1}行目: 高さを数字で入れてください。", f"Row {r + 1}: enter the height as a number."))
            elif size and (length is None or length < 0):
                bad.append(_t(f"{r + 1}行目: 曲線の長さを数字で入れてください。", f"Row {r + 1}: enter the curve length as a number."))
            else:
                found.append((r, s, z, length))
        found.sort(key=lambda f: f[1])
        for a, b in zip(found, found[1:]):
            if b[1] - a[1] < 0.01:
                bad.append(_t(f"{a[0] + 1}行目と{b[0] + 1}行目が、同じ測点です。", f"Rows {a[0] + 1} and {b[0] + 1} have the same station."))
        if not bad and len(found) < 2:
            bad.append(_t("測点と高さを、2つ以上入れてください。", "Enter at least two stations with heights."))
        if len(found) > MAX_POINTS:
            bad.append(_t(f"測点は {MAX_POINTS} 個までです。", f"The limit is {MAX_POINTS} stations."))
        return found, bad

    def speed(self):
        i = self.combo_speed.currentIndex()
        return self.speeds[i] if i < len(self.speeds) else None

    def refresh(self):
        self.timer.stop()
        self.spin_unit.setEnabled(self.combo_style.currentIndex() == 0)
        falling = self.combo_fall.currentIndex() > 0
        self.spin_half.setEnabled(falling)
        self.spin_fall.setEnabled(falling)
        points, bad = self.read()
        notes, self.plan, self.rows = [], None, []
        if not bad:
            speed = self.speed()
            plan, cross = RoadProfile.design([p[1] for p in points], [p[2] for p in points], [p[3] for p in points],
                                             self.combo_through.currentIndex() == 1, speed)
            for i in cross:
                bad.append(_t(f"{self.name(points[i][1])} と {self.name(points[i + 1][1])} の間で、曲線が重なります。曲線の長さを短くするか、空にしてください。",
                              f"Curves overlap between {self.name(points[i][1])} and {self.name(points[i + 1][1])}. Shorten them or leave the length empty."))
            count = plan.length / self.spin_pitch.value()
            if count > MAX_ROWS:
                bad.append(_t(f"一覧が {MAX_ROWS:,} 行を超えます。間隔を広げてください。", f"More than {MAX_ROWS:,} rows. Use a larger interval."))
            if not bad:
                self.plan = plan
                notes = self.check(plan, speed)
                places = RoadGeometry.station_places(plan.length, False, self.spin_pitch.value(), plan.s[0])
                self.rows = RoadProfile.listing(plan, [s + plan.s[0] for s in places])
        self.show_points(points)
        self.show_list()
        self.paint()
        self.lbl_check.setText("<br>".join([f"<span style='color:#c62828;'>{b}</span>" for b in bad[:3]]
                                           + [f"<span style='color:#b34700;'>{n}</span>" for n in notes[:4]]))
        self.btn_draw.setEnabled(self.plan is not None)
        self.btn_save.setEnabled(self.plan is not None)

    def check(self, plan, speed):
        """道路構造令の値と比べて、気をつける所"""
        if not speed:
            sharp = [i for i in range(1, len(plan.s) - 1) if i not in plan.curves and abs(plan.grades[i] - plan.grades[i - 1]) > RoadProfile.SAME]
            return [_t(f"{self.name(plan.s[i])} は、曲線がないので折れています。", f"{self.name(plan.s[i])} has no curve and stays sharp.") for i in sharp[:3]]
        limit, crest, sag, least = RoadProfile.STANDARD[speed]
        notes = []
        steep = [i for i, g in enumerate(plan.grades) if abs(g) * 100 > limit + 1e-6]
        if steep:
            i = max(steep, key=lambda k: abs(plan.grades[k]))
            notes.append(_t(f"{self.name(plan.s[i])} から先の勾配 {plan.grades[i] * 100:+.2f}% は、{speed} km/h の標準の上限 {limit}% を超えています。",
                            f"The grade {plan.grades[i] * 100:+.2f}% after {self.name(plan.s[i])} exceeds the {limit}% standard for {speed} km/h."))
        for i in range(1, len(plan.s) - 1):
            c = plan.curves.get(i)
            if c is None:
                if abs(plan.grades[i] - plan.grades[i - 1]) > RoadProfile.SAME:
                    notes.append(_t(f"{self.name(plan.s[i])} は、曲線がないので折れています。", f"{self.name(plan.s[i])} has no curve and stays sharp."))
                continue
            need = crest if c["crest"] else sag
            if c["radius"] < need - 0.5 or c["length"] < least - 0.005:
                notes.append(_t(
                    f"{self.name(plan.s[i])} の曲線（半径 {c['radius']:,.0f} m・長さ {c['length']:g} m）は、{speed} km/h の最小値（{need:,} m・{least} m）より小さいです。",
                    f"The curve at {self.name(plan.s[i])} (radius {c['radius']:,.0f} m, length {c['length']:g} m) is below the minimum for {speed} km/h ({need:,} m, {least} m)."))
        return notes

    def show_points(self, points):
        """入力の表の右側に、計算した値を出す"""
        busy, self.busy = self.busy, True
        found = {p[0]: i for i, p in enumerate(points)}
        for r in range(self.table.rowCount()):
            texts = [""] * 6
            if r in found:
                i, plan = found[r], self.plan
                texts[0] = f"{points[i][1]:.3f}"
                if plan is not None:
                    c = plan.curves.get(i)
                    texts[1] = f"{plan.grades[i] * 100:+.3f}" if i < len(plan.grades) else ""
                    if c:
                        texts[2:5] = [_t("山（凸）", "Crest") if c["crest"] else _t("谷（凹）", "Sag"), f"{c['length']:g}", f"{c['radius']:,.0f}"]
                    texts[5] = f"{plan.height(points[i][1]):.3f}"
            for k, text in enumerate(texts):
                self._put(self.table, r, 3 + k, text, True)
        self.busy = busy

    def columns(self):
        """一覧の見出しと書式"""
        out = [(_t("測点", "Station"), "word"), (_t("距離 m", "Distance (m)"), "metre"), (_t("計画高 m", "Height (m)"), "strong")]
        if self.combo_fall.currentIndex():
            out += [(_t("左端の高さ m", "Left edge (m)"), "metre"), (_t("右端の高さ m", "Right edge (m)"), "metre")]
        return out + [(_t("勾配 %", "Grade %"), "metre"), (_t("区間", "Section"), "cell"), (_t("印", "Note"), "cell")]

    def values(self, row):
        """一覧の1行の値"""
        s, z, grade, kind, names = row
        out = [self.name(s), round(s, 3), round(z, 3)]
        way = self.combo_fall.currentIndex()
        if way:
            drop = self.spin_half.value() * self.spin_fall.value() / 100.0
            left, right = {1: (-drop, -drop), 2: (-drop, drop), 3: (drop, -drop)}[way]
            out += [round(z + left, 3), round(z + right, 3)]
        return out + [round(grade * 100.0, 3) + 0.0, kind_text(kind), mark_text(names)]

    def show_list(self):
        columns = self.columns()
        self.list.setRowCount(0)
        self.list.setColumnCount(len(columns))
        self.list.setHorizontalHeaderLabels([c[0] for c in columns])
        shown = self.rows[:SHOWN]
        self.list.setRowCount(len(shown))
        for r, row in enumerate(shown):
            for c, (value, (_title, style)) in enumerate(zip(self.values(row), columns)):
                self._put(self.list, r, c, f"{value:.3f}" if isinstance(value, float) else str(value), True, style in ("metre", "strong"))
        self.list.resizeColumnsToContents()
        text = _t(f"{len(self.rows):,} 行", f"{len(self.rows):,} rows") if self.rows else ""
        if len(self.rows) > SHOWN:
            text += _t(f"（画面には {SHOWN:,} 行まで出します。Excelには全部書き出します）", f" (the first {SHOWN:,} are shown; Excel gets all of them)")
        self.lbl_list.setText(text)

    # ---- 絵
    def paint(self):
        w, h = PICTURE
        image = QtGui.QPixmap(w, h)
        image.fill(QtGui.QColor(255, 255, 255))
        painter = QtGui.QPainter(image)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            if self.plan is not None:
                self._paint(painter, w, h)
        except Exception as e:                  # 絵が描けなくても、計算は使えるようにする
            FreeCAD.Console.PrintLog(f"CalcRoadProfile: {e}\n")
        finally:
            painter.end()
        self.picture.setPixmap(image)

    def _paint(self, painter, w, h):
        plan = self.plan
        start, size = plan.s[0], plan.length
        tops = [plan.height(start + size * k / 400.0) for k in range(401)]
        low, high = min(tops + plan.z), max(tops + plan.z)
        tall = max(high - low, size * 1e-3, 0.01)
        left, right, top, foot = 62, 24, 34, 46

        def _p(s, z):
            return QtCore.QPointF(left + (s - start) / size * (w - left - right), h - foot - (z - low) / tall * (h - top - foot))

        def _pen(color, width=1.0, dash=False):
            pen = QtGui.QPen(QtGui.QColor(*color))
            pen.setWidthF(width)
            if dash:
                pen.setStyle(QtCore.Qt.DashLine)
            painter.setPen(pen)

        def _text(x, y, wide, text, flag):
            painter.drawText(QtCore.QRectF(x, y, wide, 16), flag, text)

        middle, side = QtCore.Qt.AlignHCenter, QtCore.Qt.AlignRight
        for z in (low, (low + high) / 2, high):
            _pen((225, 230, 238))
            painter.drawLine(_p(start, z), _p(plan.s[-1], z))
            _pen((70, 80, 95))
            _text(0, _p(start, z).y() - 8, left - 6, f"{z:.2f}", side)
        last = -1e9
        for s, z in zip(plan.s, plan.z):
            _pen(GRAY, 1.0, True)
            painter.drawLine(_p(s, low), _p(s, plan.height(s)))
            x = _p(s, z).x()
            if x - last > 62:                   # 測点が混んでいる所は、名前を間引く
                last = x
                _pen((70, 80, 95))
                _text(min(max(x - 45, 0), w - 90), h - foot + 5, 90, self.name(s), middle)
                _text(min(max(x - 45, 0), w - 90), h - foot + 21, 90, f"{plan.height(s):.3f}", middle)
        _pen(GRAY, 1.0, True)
        painter.drawPolyline(QtGui.QPolygonF([_p(s, z) for s, z in zip(plan.s, plan.z)]))
        parts = [(start, plan.s[-1], BLUE)] + [(c["start"], c["end"], RED if c["crest"] else GREEN) for c in plan.curves.values()]
        for a, b, color in parts:
            _pen(color, 2.6)
            painter.drawPolyline(QtGui.QPolygonF([_p(a + (b - a) * k / 200.0, plan.height(a + (b - a) * k / 200.0)) for k in range(201)]))
        for i, g in enumerate(plan.grades):
            a, b = _p(plan.s[i], plan.z[i]), _p(plan.s[i + 1], plan.z[i + 1])
            if b.x() - a.x() > 60:
                _pen(BLUE)
                _text((a.x() + b.x()) / 2 - 40, max((a.y() + b.y()) / 2 - 32, 0), 80, f"{g * 100:+.2f}%", middle)
        _pen((70, 80, 95))
        _text(w - 330, 3, 320, _t("青: 坂　赤: 山なり（凸）　緑: 谷なり（凹）　※高さは大きく描いています",
                                  "Blue: grade  Red: crest  Green: sag  (heights exaggerated)"), side)

    # ---- 読み込みと書き出し
    def load(self, *_args):
        if not SurveyGuide.ask(self, guide()):
            return
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, _t("測点の高さを選ぶ", "Choose the station heights"), "",
                                                        _t("測点の高さ", "Station heights") + " (*.xlsx *.xlsm *.csv *.txt *.sim)")
        if not path:
            return
        try:
            if path.lower().endswith((".xlsx", ".xlsm")):
                rows = Excel.read_rows(path, 3)
            elif path.lower().endswith(".sim"):
                rows = self.sima_rows(SimaFile.read_file(path))
            else:
                with open(path, "rb") as f:
                    rows = Survey.rows_of(f.read())
        except SimaFile.SimaError:
            self.warn(_t("SIMAに、標高の入った点が見つかりませんでした。", "No points with elevation were found in the SIMA file."))
            return
        except Exception as e:
            FreeCAD.Console.PrintError(f"CalcRoadProfile: {e}\n")
            self.warn(_t(f"ファイルを読めませんでした。\n{e}", f"The file could not be read.\n{e}"))
            return
        found = []
        for cells in rows:
            cells = ([str(c).strip() for c in cells] + ["", "", ""])[:3]
            if RoadProfile.read_station(cells[0], *self.numbering()) is not None and Survey.number(cells[1]) is not None:
                found.append(cells)
        if not found:
            self.warn(_t("測点と高さが見つかりませんでした。\nA列に測点、B列に高さを入れてください。",
                         "No stations were found.\nPut the station in column A and the height in column B."))
            return
        self.fill(found[:MAX_POINTS])
        self.say(_t(f"{min(len(found), MAX_POINTS)} 点を読み込みました。", f"{min(len(found), MAX_POINTS)} station(s) imported."))
        self.refresh()

    def sima_rows(self, data):
        """SIMAから、測点と高さの表を作る。路線があればその点を、なければ測点の名前（No.3+5 など）の点を使う"""
        for route in data.routes:
            far = SimaFile.along(data, route)
            rows = [[f"{s:.3f}", str(data.points[i][3]), ""] for i, s in zip(route[1], far) if data.points[i][3] is not None]
            if len(rows) >= 2:
                return rows
        rows = [[name, str(z), ""] for name, _n, _e, z in data.points if z is not None]
        if not rows:
            raise SimaFile.SimaError("height")
        return rows

    def ready(self):
        """打った直後に押されても、最新の値で動くように"""
        self.refresh()
        return self.plan is not None

    def export(self, *_args):
        if not self.ready():
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("Excelに書き出す", "Export to Excel"),
                                                        _t("道路の高さ.xlsx", "road_heights.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            SheetFile.save(path, self.sheets())
        except OSError as e:
            FreeCAD.Console.PrintError(f"CalcRoadProfile: {e}\n")
            self.warn(_t("保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてからもう一度押してください。",
                         "The file could not be saved. If it is open in Excel, close it and try again."))
            return
        self.say(_t(f"書き出しました。{path}", f"Saved. {path}"))

    def sheets(self):
        plan, columns = self.plan, self.columns()
        last = SheetFile.column(len(columns) - 1)
        rows = [[(_t(f"道路の高さ（{self.edit_name.text()}）", f"Road Heights ({self.edit_name.text()})"), "title")],
                [(_t(f"{self.name(plan.s[0])} ～ {self.name(plan.s[-1])}　延長 {plan.length:,.3f} m　間隔 {self.spin_pitch.value():g} m",
                     f"{self.name(plan.s[0])} to {self.name(plan.s[-1])}, length {plan.length:,.3f} m, interval {self.spin_pitch.value():g} m"), "text")],
                [(c[0], "head") for c in columns]]
        rows += [[(v, c[1]) for v, c in zip(self.values(row), columns)] for row in self.rows]
        widths = [16 if c[1] != "cell" else 24 for c in columns]
        main = SheetFile.Sheet(_t("高さの一覧", "Heights"), widths, rows, 3, False, [f"A1:{last}1", f"A2:{last}2"])
        heads = [_t("測点", "Station"), _t("距離 m", "Distance (m)"), _t("交点の高さ m", "PVI height (m)"), _t("この先の勾配 %", "Next grade %"), _t("曲線", "Curve"),
                 _t("曲線の長さ m", "Curve length (m)"), _t("半径 m", "Radius (m)"), _t("曲線を入れた高さ m", "Final height (m)")]
        about = [[(_t("縦断計画", "Vertical profile"), "title")], [(h, "head") for h in heads]]
        for i, (s, z) in enumerate(zip(plan.s, plan.z)):
            c = plan.curves.get(i)
            about.append([(self.name(s), "word"), (round(s, 3), "metre"), (round(z, 4), "metre"),
                          (round(plan.grades[i] * 100, 4), "metre") if i < len(plan.grades) else ("", "metre"),
                          ((_t("山（凸）", "Crest") if c["crest"] else _t("谷（凹）", "Sag")) if c else "", "center"),
                          (round(c["length"], 3) if c else "", "metre"), (round(c["radius"], 1) if c else "", "metre"),
                          (round(plan.height(s), 3), "strong")])
        speed = self.speed()
        words = [_t("縦断曲線は放物線です。高さ = 曲線の始まりの高さ + i1・x + (i2 - i1)・x² ÷ (2L)（i1・i2 は前後の勾配、x は曲線の始まりからの距離）",
                    "Vertical curves are parabolas: height = start height + i1 x + (i2 - i1) x^2 / (2L), where i1 and i2 are the grades and x is the distance from the curve start.")]
        if speed:
            limit, crest, sag, least = RoadProfile.STANDARD[speed]
            words.append(_t(f"設計速度 {speed} km/h（道路構造令の標準: 勾配 {limit}% 以下、凸の半径 {crest:,} m 以上、凹の半径 {sag:,} m 以上、曲線の長さ {least} m 以上）",
                            f"Design speed {speed} km/h (Japanese standard: grade up to {limit}%, crest radius {crest:,} m, sag radius {sag:,} m, curve length {least} m or more)"))
        if self.combo_fall.currentIndex():
            words.append(_t(f"端の高さ: 中心から {self.spin_half.value():g} m、横断勾配 {self.spin_fall.value():g}%（曲線部の片勾配と拡幅は入っていません）",
                            f"Edges: {self.spin_half.value():g} m from the center, cross fall {self.spin_fall.value():g}% (superelevation and widening not included)"))
        about += [[]] + [[(x, "note")] for x in words + [n for n in self.check(plan, speed)]]
        return [main, SheetFile.Sheet(_t("縦断計画", "Profile"), [16, 14, 16, 16, 12, 16, 14, 20], about, 0, True)]

    # ---- 縦断図
    def draw(self, *_args):
        if not self.ready():
            return
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Road")
        name = str(self.edit_name.text()).strip() or _t("縦断計画", "Profile")
        try:
            with undo_step(doc, "CalcRoadProfile"):
                place = None
                for old in [o for o in doc.Objects if getattr(o, "RoadProfile", None) and o.Label == name]:
                    place = old.Placement       # 同じ名前なら、同じ場所で入れ替える
                    for child in list(old.Group):
                        if child in doc.Objects and child.Name.startswith("RoadProfile_"):
                            doc.removeObject(child.Name)
                    doc.removeObject(old.Name)
                self._place(doc, name, place)
                doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"CalcRoadProfile: {e}\n")
            self.warn(_t(f"縦断図を描けませんでした。\n{e}", f"The profile could not be drawn.\n{e}"))
            return
        self.say(_t(f"<b>「{name}」を保存しました。</b>「線に沿って道路を作成」の「高さの決め方」で選ぶと、この高さの道路ができます。",
                    f"<b>Saved \"{name}\".</b> Choose it under Height in \"Road Along a Line\" to build a road with these heights."))
        view = FreeCADGui.ActiveDocument.ActiveView if FreeCADGui.ActiveDocument else None
        if view is not None and hasattr(view, "fitAll"):
            view.fitAll()

    def _place(self, doc, name, place):
        plan = self.plan
        k = 1.0 if self.combo_scale.currentIndex() == 1 else 1000.0
        start, size = plan.s[0], plan.length
        steps = [start + size * i / 200.0 for i in range(201)]
        low, high = min(plan.height(s) for s in steps), max(plan.height(s) for s in steps)
        base = math.floor(low - max(high - low, 1.0) * 0.15)
        exaggerate = next((e for e in (1, 2, 5, 10, 20, 50, 100) if (high - base) * e >= size * 0.2), 100)
        text = size * 0.008

        def _v(s, z):
            return FreeCAD.Vector((s - start) * k, (z - base) * exaggerate * k, 0)

        edges, marks = [], []
        cuts = sorted(set([start, plan.s[-1]] + plan.cuts(max(size / 2000.0, 1.0))))
        spots = [_v(s, plan.height(s)) for s in cuts]
        edges.append(Part.makePolygon([p for i, p in enumerate(spots) if not i or (p - spots[i - 1]).Length > 1e-6]))
        frame = [Part.makeLine(_v(start, base), _v(plan.s[-1], base))]
        step = max(self.spin_unit.value() if self.combo_style.currentIndex() == 0 else 20.0, 0.001)
        while size / step > 60:                 # 文字が重ならないように、長い道路では間引く
            step *= 5 if size / step > 240 else 2
        letters = Letters(text * k)
        wanted = sorted({round(s + start, 3) for s in RoadGeometry.station_places(size, False, step, start)} | {round(s, 3) for s in plan.s})
        for s in wanted:
            z = plan.height(s)
            frame.append(Part.makeLine(_v(s, base), _v(s, z)))
            for words, far in ((self.name(s), 1.0), (f"{z:.3f}", 11.0)):
                marks.append(letters.write(words, _v(s, base) + FreeCAD.Vector(0, -text * k * far, 0), math.pi / 2))
        marks.append(letters.write(f"DL={base:.2f}  V:H={exaggerate}:1", _v(start, base) + FreeCAD.Vector(-text * k * 2, 0, 0), 0.0))
        box = doc.addObject("App::Part", "RoadProfile")
        box.Label = name
        box.addProperty("App::PropertyStringList", "RoadProfile", "Alignment", "station;height;curve length (m)")
        box.RoadProfile = plan.lines()
        if place is not None:
            box.Placement = place
        else:                                   # 今ある図面の下に置く
            boxes = [o.Shape.BoundBox for o in doc.Objects if getattr(o, "Shape", None) is not None and not o.Shape.isNull()]
            boxes = [b for b in boxes if b.DiagonalLength < 1e12]
            if boxes:
                tall = (high - base) * exaggerate * k
                box.Placement = FreeCAD.Placement(FreeCAD.Vector(min(b.XMin for b in boxes), min(b.YMin for b in boxes) - tall - size * k * 0.05, 0),
                                                  FreeCAD.Rotation())
        for key, label, shape, color in (("Line", _t("計画高の線", "Profile line"), edges[0], (0.80, 0.12, 0.12)),
                                         ("Frame", _t("測点の線", "Station lines"), Part.makeCompound(frame), (0.45, 0.50, 0.58)),
                                         ("Names", _t("測点と高さ", "Stations and heights"), Part.makeCompound(marks), (0.10, 0.25, 0.60))):
            obj = doc.addObject("Part::Feature", f"RoadProfile_{key}")
            obj.Label, obj.Shape = label, shape
            view = getattr(obj, "ViewObject", None)
            if view is not None:
                view.ShapeColor = view.LineColor = color
                view.LineWidth = 3 if key == "Line" else 1
                if key == "Names":
                    view.DisplayMode = "Shaded"
            box.addObject(obj)


# ---------------------------------------------------------------- コマンド
class Tool_CalcRoadProfile:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "road_profile.png").replace("\\", "/"),
            "MenuText": "道路の高さを計算（縦断計画）",
            "ToolTip": "測点の高さから、上り・下り・縦断曲線を計算し、1 m ごとの道路の高さを出します。Excelに書き出せます",
        }

    def Activated(self):
        dlg = ProfileDialog(parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        run()


FreeCADGui.addCommand("Construction_CalcRoadProfile", Tool_CalcRoadProfile())

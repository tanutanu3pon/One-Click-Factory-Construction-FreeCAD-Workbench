# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Music/MakeSoundWave.py
"""録音した声や曲の波の形を、飾れる立体にする"""
import math
import os
import tempfile

import FreeCAD
import FreeCADGui
import numpy as np
import Part

import Core.AudioFile as AudioFile
import Core.MakeKit as Kit
from Core.MakeKit import make_face, slab, t, vec
from Core.QtCompat import QtCore, QtGui, QtWidgets

STYLES = (("棒をつないだ飾り（寝かせて印刷）", "Bars (print flat)"), ("なめらかな波（寝かせて印刷）", "Smooth wave (print flat)"),
          ("台座に立つ棒（置いて飾る）", "Bars on a stand"), ("回して作る柱（置き物）", "Turned column"),
          ("丸く並べた棒（メダル）", "Bars around a disc"))
BARS, SMOOTH, STAND, COLUMN, DISC = range(5)
BASE = 8.0              # 台座の高さ
MARGIN = 4.0
PLATE = 2.0             # 後ろの板の厚み
RECORD_LIMIT = 60       # 録音できる長さ（秒）


def sample_wave():
    """音を選ぶ前に見せる、見本の波"""
    rate = 4000
    x = np.arange(rate * 3) / rate
    swell = sum(a * np.exp(-((x - c) / w) ** 2) for a, c, w in ((0.6, 0.4, 0.16), (1.0, 0.9, 0.2), (0.45, 1.5, 0.25), (0.8, 2.2, 0.3)))
    return rate, (swell * (0.6 + 0.4 * np.sin(2 * math.pi * 5.3 * x)) * np.sin(2 * math.pi * 180 * x)).astype(np.float32)


# ---------------------------------------------------------------- 輪郭（FreeCAD がなくても動く）
# 輪郭は [("line", 終わりの点), ("arc", 途中の点, 終わりの点), ...]。最初の1つは始まりの点
def bar_layout(count, long):
    pitch = long / count
    return pitch, pitch * 0.62


def comb(tops, long, low, rail):
    """上へ伸びる棒の並び。rail の高さから生え、左下 (0, low) から始めて右へ進む"""
    pitch, wide = bar_layout(len(tops), long)
    r = wide / 2
    out = [("line", (0.0, low)), ("line", (0.0, rail))]
    for i, top in enumerate(tops):
        x0 = i * pitch + (pitch - wide) / 2
        top = max(top, rail + r + 0.05)
        out += [("line", (x0, rail)), ("line", (x0, top - r)), ("arc", (x0 + r, top), (x0 + wide, top - r)), ("line", (x0 + wide, rail))]
    return out + [("line", (long, rail))]


def mirrored(path):
    """上半分の輪郭に、上下をひっくり返した下半分をつなぐ。path は (0, 0) から始まり、右端の (長さ, 高さ) で終わる"""
    points = [p[-1] for p in path]
    back = []
    for i in range(len(path) - 1, 0, -1):
        before = points[i - 1]
        if path[i][0] == "arc":
            back.append(("arc", (path[i][1][0], -path[i][1][1]), (before[0], -before[1])))
        else:
            back.append(("line", (before[0], -before[1])))
    return path + [("line", (points[-1][0], -points[-1][1]))] + back


def smooth_curve(values, times=4):
    """行き過ぎのない、なめらかな線で間を埋める"""
    y = np.asarray(values, dtype=float)
    n = len(y)
    d = np.diff(y)
    m = np.zeros(n)
    for i in range(1, n - 1):
        m[i] = 0.0 if d[i - 1] * d[i] <= 0 else 2 * d[i - 1] * d[i] / (d[i - 1] + d[i])
    out = []
    for i in range(n - 1):
        for k in range(times):
            s = k / times
            out.append((i + s, (2 * s ** 3 - 3 * s * s + 1) * y[i] + (s ** 3 - 2 * s * s + s) * m[i]
                        + (3 * s * s - 2 * s ** 3) * y[i + 1] + (s ** 3 - s * s) * m[i + 1]))
    return out + [(n - 1.0, float(y[-1]))]


def disc_outline(level, v):
    """丸く並べた棒。真上から右回りに時間が進む"""
    size, high = v["long"] / 2, v["high"]
    core = max(size - high, size * 0.35)
    high = size - core
    count = len(level)
    wide = 2 * math.pi * core / count * 0.6
    r = wide / 2
    half = math.asin(min(r / core, 0.9))

    def _spot(a, along, side):
        """角度 a の向きに along、右に side の点"""
        s, c = math.sin(a), math.cos(a)
        return along * s + side * c, along * c - side * s

    out, root = [], core * math.cos(half)
    for i, value in enumerate(level):
        a = 2 * math.pi * i / count
        top = core + max(value * high, r + 0.05)
        if not out:
            out.append(("line", _spot(a, root, -r)))
        out += [("line", _spot(a, top - r, -r)), ("arc", _spot(a, top, 0), _spot(a, top - r, r)), ("line", _spot(a, root, r))]
        follow = 2 * math.pi * (i + 1) / count
        out.append(("arc", _spot((a + follow) / 2, core, 0), _spot(follow, root, -r)))
    return out, core


def outline(level, v):
    """正面から見た輪郭"""
    long, high = v["long"], v["high"]
    if v["style"] == BARS:
        rail = max(high * 0.03, 0.9)
        return mirrored([("line", (0.0, 0.0))] + comb([x * high / 2 for x in level], long, 0.0, rail)[1:])
    if v["style"] == SMOOTH:
        thin = max(high * 0.03, 0.9)
        curve = smooth_curve([0.0] + list(level) + [0.0])
        k = long / curve[-1][0]
        return mirrored([("line", (0.0, 0.0))] + [("line", (x * k, max(y * high / 2, thin))) for x, y in curve])
    if v["style"] == STAND:
        path = comb([x * high for x in level], long, -1.0, 0.6)
        return path + [("line", (long, -1.0)), ("line", (0.0, -1.0))]
    if v["style"] == DISC:
        return disc_outline(level, v)[0]
    return column_profile(level, v)


def column_profile(level, v):
    """柱の右半分の輪郭（x が半径、y が高さ）"""
    big, thin = v["high"] / 2, max(v["high"] * 0.09, 2.0)
    curve = smooth_curve([0.0] + list(level) + [0.0])
    k = v["long"] / curve[-1][0]
    return [("line", (thin + y * (big - thin), x * k)) for x, y in curve]


def sample(path):
    """輪郭を点の並びにする（下絵用）"""
    out = [path[0][-1]]
    for p in path[1:]:
        if p[0] == "line":
            out.append(p[1])
            continue
        a, m, b = out[-1], p[1], p[2]
        out += [((1 - s) ** 2 * a[0] + 2 * s * (1 - s) * (2 * m[0] - (a[0] + b[0]) / 2) + s * s * b[0],
                 (1 - s) ** 2 * a[1] + 2 * s * (1 - s) * (2 * m[1] - (a[1] + b[1]) / 2) + s * s * b[1]) for s in (0.25, 0.5, 0.75, 1.0)]
    return out


# ---------------------------------------------------------------- 立体
def label_band(v):
    return min(max(v["high"] * 0.28, 7.0), 14.0) if v["label"] else 0.0


def build(level, v, step=None):
    """[(名前, 表示名, 形, 色), ...]"""
    thick, long, high, style = v["thick"], v["long"], v["high"], v["style"]
    wave_color, base_color = (0.12, 0.47, 0.78), (0.96, 0.95, 0.92)
    say = step or (lambda *_: None)
    if style == COLUMN:
        path = column_profile(level, v)
        points = [vec(r, 0, z + BASE) for (_, (r, z)) in path]
        foot = max(high * 0.36, 9.0)
        profile = None
        try:                                        # 1本のなめらかな曲線にすると、面も1枚になる
            curve = Part.BSplineCurve()
            curve.interpolate(points)
            profile = [curve.toShape()]
        except Exception:
            pass
        shape = None
        for side in (profile, [Part.makeLine(a, b) for a, b in zip(points, points[1:])]):
            if side is None:
                continue
            say(40, t("柱を回して作っています...", "Turning the column..."))
            low, top = points[0], points[-1]
            wire = Part.Wire([Part.makeLine(vec(0, 0, 0.5), vec(low.x, 0, 0.5)), Part.makeLine(vec(low.x, 0, 0.5), low)] + side
                             + [Part.makeLine(top, vec(0, 0, top.z)), Part.makeLine(vec(0, 0, top.z), vec(0, 0, 0.5))])
            shape = Part.Face(wire).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)
            if shape.isValid() and shape.Solids and shape.Volume > 0:
                break
        base = Part.makeCylinder(foot, BASE)
        base = Kit.soften(base, [e for e in base.Edges if all(abs(q.Point.z - BASE) < 1e-6 for q in e.Vertexes)], 1.5)
        whole = shape.fuse(base)
        parts = [("SoundWave", t("声の柱", "Sound column"), whole, wave_color)]
        if v["label"]:                              # 名前は、台の上ではなく底に彫る（見せたいのは波の形なので）
            say(70, t("文字を彫っています...", "Engraving the text..."))
            marks = Kit.text_solids(v["label"], foot * 1.55, foot * 0.7, 0.8)
            for m in marks:
                m.rotate(vec(0, 0, 0), vec(0, 1, 0), 180)           # 裏返して、下から読めるようにする
                m.translate(vec(0, 0, 0.6))
            parts[0] = parts[0][:2] + (whole.cut(marks), wave_color)
        return parts

    say(30, t("波の形を作っています...", "Creating the wave..."))
    wave = make_face(outline(level, v)).extrude(vec(0, 0, thick))
    if style == STAND:
        deep = thick + 2 * MARGIN
        wave.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)                 # 立てる。奥行きは y の -thick〜0
        wave.translate(vec(0, thick, BASE))
        base = slab(-MARGIN, -MARGIN, long + 2 * MARGIN, deep, BASE, 3.0)
        base = Kit.soften(base, [e for e in base.Edges if all(abs(q.Point.z - BASE) < 1e-6 for q in e.Vertexes)], 0.8)
        out = [("SoundWave", t("音の波", "Sound wave"), wave, wave_color)]
        if v["label"]:
            say(70, t("文字を付けています...", "Adding the text..."))
            marks = []
            for m in Kit.text_solids(v["label"], long * 0.9, BASE * 0.62, 1.0):
                m.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
                m.translate(vec(long / 2, -MARGIN + 0.4, BASE / 2 - 0.2))
                marks.append(m)
            base = base.fuse(marks)
        whole = wave.fuse(base)                     # 1つの形にして、そのまま印刷できるようにする
        return [out[0][:2] + (whole, wave_color)]
    if style == DISC:
        core = disc_outline(level, v)[1]
        if v["label"]:
            say(70, t("文字を付けています...", "Adding the text..."))
            marks = Kit.text_solids(v["label"], core * 1.5, core * 0.8, 1.0)
            for m in marks:
                m.translate(vec(0, 0, thick - 0.2))
            wave = wave.fuse(marks)
        if v["hole"]:
            top = core * 0.72
            wave = wave.cut(Part.makeCylinder(min(2.0, core * 0.1), thick + 4, vec(0, top, -1)))
        return [("SoundWave", t("音の波のメダル", "Sound wave disc"), wave, wave_color)]
    if v["plate"]:
        band = label_band(v)
        x, y = -MARGIN * 1.5, -high / 2 - MARGIN * 1.5 - band
        plate = slab(x, y, long + 3 * MARGIN, high + 3 * MARGIN + band, PLATE, 4.0)
        if v["label"]:
            say(70, t("文字を付けています...", "Adding the text..."))
            marks = Kit.text_solids(v["label"], long * 0.94, band * 0.72, min(thick, 1.2) + 0.2)
            for m in marks:
                m.translate(vec(long / 2, -high / 2 - MARGIN * 0.5 - band / 2, PLATE - 0.2))
        else:
            marks = []
        wave.translate(vec(0, 0, PLATE - 0.2))      # 少しめり込ませて、板とすき間なくつなぐ
        front = wave.fuse(marks) if marks else wave
        front = front.cut(plate)
        return [("SoundWave_Plate", t("後ろの板", "Back plate"), plate, base_color),
                ("SoundWave", t("音の波", "Sound wave"), front, wave_color)]
    if v["hole"]:
        wave = wave.fuse(Part.makeCylinder(5.0, thick, vec(-3.8, 0, 0))).cut(Part.makeCylinder(2.2, thick + 2, vec(-3.8, 0, -1)))
    return [("SoundWave", t("音の波", "Sound wave"), wave, wave_color)]


# ---------------------------------------------------------------- 画面
class SoundWaveDialog(Kit.KitDialog):
    PICTURE = (440, 380)

    def __init__(self, parent=None):
        super(SoundWaveDialog, self).__init__(t("音の波のオブジェ作成", "Sound Wave Art Maker"), parent)
        en = 1 if t("", "en") else 0
        self.rate, self.wave = sample_wave()
        self.title, self.problem = "", ""
        self.recorder, self.seconds = AudioFile.Recorder(), 0
        self.button(t("録音した音を選ぶ（WAV）", "Choose a recording (WAV)"), self.choose)
        self.btn_record = self.button("", self.record)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._tick)
        self._record_text()
        if not self.recorder.usable():
            self.btn_record.setVisible(False)
        self.spin_from = self.spin(t("使う所の始まり:", "Start:"), 0.0, 0.0, 3.0, 0.1, t(" 秒", " s"), 2)
        self.spin_to = self.spin(t("使う所の終わり:", "End:"), 3.0, 0.0, 3.0, 0.1, t(" 秒", " s"), 2)
        self.combo_style = self.combo(t("形:", "Style:"), [s[en] for s in STYLES], STAND)
        self.spin_long = self.spin(t("長さ:", "Length:"), 120.0, 20.0, 400.0, 5.0)
        self.spin_high = self.spin(t("波の高さ:", "Wave height:"), 40.0, 5.0, 200.0, 1.0)
        self.spin_thick = self.spin(t("厚み:", "Thickness:"), 6.0, 0.8, 60.0, 0.5)
        self.spin_count = self.whole(t("棒の数・細かさ:", "Number of bars:"), 40, 8, 160)
        self.chk_lift = self.check(t("小さい音も大きく見せる", "Make quiet sounds more visible"), True)
        self.edit_label = self.line(t("入れる文字:", "Text:"), t("例: はじめての「ママ」 2026.12.30", "e.g. First words 2026"))
        self.chk_plate = self.check(t("後ろに板を付ける（別の色で印刷できます）", "Add a back plate (can be another color)"), False)
        self.chk_hole = self.check(t("ひもを通す穴を付ける", "Add a hole for a string"), False)
        self.start()

    # -------- 音を入れる
    def _load(self, data, title):
        try:
            rate, wave = AudioFile.read_wav(data)
            if float(np.abs(wave).max()) < 1e-4:
                raise AudioFile.AudioError(t("音が入っていません。", "The recording is silent."))
        except AudioFile.AudioError as e:
            QtWidgets.QMessageBox.information(self, t("読み込めません", "Cannot read"), t(
                f"この音は読めませんでした。WAV形式の録音を選んでください。\n（{e}）",
                f"This file could not be read. Please choose a WAV recording.\n({e})"))
            return
        self.rate, self.wave, self.title = rate, wave, title
        start, stop = AudioFile.quiet_ends(rate, wave)
        self._ready = False
        for box, value in ((self.spin_from, start), (self.spin_to, stop)):
            box.setRange(0.0, len(wave) / rate)
            box.setValue(value)
        self._ready = True
        self.refresh()

    def choose(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, t("録音した音を選ぶ", "Choose a recording"), "", "WAV (*.wav *.wave)")
        if not path:
            return
        try:
            if os.path.getsize(path) > 500 * 1024 * 1024:
                raise OSError(t("ファイルが大きすぎます（500MBまで）。", "The file is too large (500 MB max)."))
            with open(path, "rb") as f:
                data = f.read()
        except OSError as e:
            QtWidgets.QMessageBox.information(self, t("読み込めません", "Cannot read"), str(e))
            return
        self._load(data, os.path.splitext(os.path.basename(path))[0])

    def _record_text(self):
        self.btn_record.setText(t(f"■ 録音を止める（{self.seconds} 秒）", f"Stop recording ({self.seconds} s)") if self.recorder.on
                                else t("● このパソコンのマイクで録音する", "Record with this computer's microphone"))

    def record(self):
        if self.recorder.on:
            self._stop()
            return
        try:
            self.recorder.begin()
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"MakeSoundWave: {e}\n")
            QtWidgets.QMessageBox.information(self, t("録音できません", "Cannot record"), t(
                "マイクが使えませんでした。\nつながっているか、Windowsの設定の「プライバシー」→「マイク」で許可されているかを見てください。",
                "The microphone could not be used.\nCheck that it is connected and allowed in the Windows privacy settings."))
            return
        self.seconds = 0
        self.timer.start(1000)
        self._record_text()

    def _tick(self):
        self.seconds += 1
        self._record_text()
        if self.seconds >= RECORD_LIMIT:
            self._stop()

    def _stop(self):
        self.timer.stop()
        path = os.path.join(tempfile.gettempdir(), f"click_record_{os.getpid()}.wav")
        data = None
        try:
            self.recorder.finish(path)
            with open(path, "rb") as f:
                data = f.read()
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"MakeSoundWave: {e}\n")
            QtWidgets.QMessageBox.information(self, t("録音できません", "Cannot record"),
                                              t("録音を保存できませんでした。", "The recording could not be saved."))
        finally:                                    # 声の録音は、パソコンに残さない
            if os.path.exists(path):
                os.remove(path)
        self._record_text()
        if data:
            self._load(data, t("録音した声", "Recording"))

    def done(self, code):
        self.timer.stop()
        self.recorder.cancel()
        super(SoundWaveDialog, self).done(code)

    # -------- 計算
    def values(self):
        style = self.combo_style.currentIndex()
        return {"style": style, "long": self.spin_long.value(), "high": self.spin_high.value(), "thick": self.spin_thick.value(),
                "label": self.edit_label.text().strip(), "plate": self.chk_plate.isChecked() and style in (BARS, SMOOTH),
                "hole": self.chk_hole.isChecked() and (style == DISC or style in (BARS, SMOOTH) and not self.chk_plate.isChecked())}

    def level(self):
        start, stop = self.spin_from.value(), self.spin_to.value()
        return AudioFile.levels(self.rate, self.wave, start, stop, self.spin_count.value(), 0.6 if self.chk_lift.isChecked() else 1.0)

    def bar_width(self, v):
        count = self.spin_count.value()
        if v["style"] == DISC:
            return 2 * math.pi * max(v["long"] / 2 - v["high"], v["long"] * 0.175) / count * 0.6
        return bar_layout(count, v["long"])[1]

    def status(self):
        v = self.values()
        style = v["style"]
        self.chk_plate.setEnabled(style in (BARS, SMOOTH))
        self.chk_hole.setEnabled(style == DISC or style in (BARS, SMOOTH) and not self.chk_plate.isChecked())
        self.spin_thick.setEnabled(style != COLUMN)
        lines, notes, good = [], [], True
        if self.title:
            lines.append(f"<b>{self.title}</b>".replace("&", "&amp;"))
        else:
            notes.append(t("今は見本の波です。上のボタンで、あなたの録音を選んでください。",
                           "This is a sample wave. Choose your own recording above."))
        if self.spin_to.value() - self.spin_from.value() < 0.05:
            return lines, notes + [t("使う所が短すぎます。", "The selected part is too short.")], False
        if max(self.level()) <= 0:
            return lines, notes + [t("この範囲には、音がありません。", "There is no sound in this part.")], False
        if style in (BARS, STAND, DISC):
            wide = self.bar_width(v)
            lines.append(t(f"棒1本の太さ: {wide:.2f} mm", f"Bar width: {wide:.2f} mm"))
            if wide < 0.8:
                notes.append(t("棒が細くて、うまく印刷できないかもしれません。数を減らすか、長くしてください。",
                               "The bars are very thin. Use fewer bars or a longer model."))
            if style == STAND and wide < 1.6 and v["high"] > 30:
                notes.append(t("立てて印刷すると折れやすい細さです。厚みを増やすか、数を減らしてください。",
                               "Thin upright bars break easily. Use fewer bars or more thickness."))
        size = {BARS: (v["long"], v["high"], v["thick"]), SMOOTH: (v["long"], v["high"], v["thick"]),
                STAND: (v["long"] + 2 * MARGIN, v["thick"] + 2 * MARGIN, v["high"] + BASE),
                COLUMN: (v["high"], v["high"], v["long"] + BASE), DISC: (v["long"], v["long"], v["thick"])}[style]
        if v["plate"]:
            size = (v["long"] + 3 * MARGIN, v["high"] + 3 * MARGIN + label_band(v), v["thick"] + PLATE - 0.2)
        lines.append(t("大きさ: ", "Size: ") + " × ".join(f"{s:.0f}" for s in size) + " mm")
        if style == COLUMN:
            path = column_profile(self.level(), v)
            steep = max((b[1][0] - a[1][0]) / max(b[1][1] - a[1][1], 1e-6) for a, b in zip(path, path[1:]))
            if steep > 1.2:
                notes.append(t("急に太くなる所があるので、サポートを付けて印刷してください。細かさを減らすと、なだらかになります。",
                               "Some parts flare out steeply; print with supports or use fewer steps."))
            if v["label"]:
                lines.append(t("文字は、台の底に彫ります。", "The text is engraved under the base."))
        elif v["label"] and style in (BARS, SMOOTH) and not v["plate"]:
            notes.append(t("文字を入れるには、「後ろに板を付ける」に印を付けてください。", "Turn on the back plate to add text."))
        if style == DISC and v["hole"] and v["label"]:
            notes.append(t("穴は、文字のすぐ上に開きます。", "The hole is placed just above the text."))
        return lines, notes, good

    def paint(self, painter, width, height):
        v = self.values()
        strip = 64                                  # 上に音の全体、下に形
        blocks = 220
        size = max(len(self.wave) // blocks, 1)
        painter.fillRect(0, 0, width, strip, QtGui.QColor(243, 246, 250))
        total = len(self.wave) / self.rate
        a, b = (x / total * width for x in (self.spin_from.value(), self.spin_to.value()))
        painter.fillRect(QtCore.QRectF(a, 0, max(b - a, 0), strip), QtGui.QColor(205, 226, 250))
        painter.setPen(QtGui.QPen(QtGui.QColor(70, 110, 160)))
        top = max(float(np.abs(self.wave).max()), 1e-6)
        for i in range(min(blocks, len(self.wave) // size)):
            peak = float(np.abs(self.wave[i * size:(i + 1) * size]).max()) / top * (strip / 2 - 4)
            x = (i + 0.5) / blocks * width
            painter.drawLine(QtCore.QPointF(x, strip / 2 - peak), QtCore.QPointF(x, strip / 2 + peak))
        points = sample(outline(self.level(), v))
        blue, pale = (45, 125, 205), (225, 222, 214)
        style, extra = v["style"], []
        if style == COLUMN:
            points = points + [(-x, y) for x, y in reversed(points)]
            foot = max(v["high"] * 0.36, 9.0)
            extra = [(-foot, -BASE), (foot, -BASE), (foot, 0), (-foot, 0)]
        elif style == STAND:
            extra = [(-MARGIN, -BASE), (v["long"] + MARGIN, -BASE), (v["long"] + MARGIN, 0), (-MARGIN, 0)]
        elif v["plate"]:
            low, side = -v["high"] / 2 - 1.5 * MARGIN - label_band(v), 1.5 * MARGIN
            extra = [(-side, low), (v["long"] + side, low), (v["long"] + side, v["high"] / 2 + side), (-side, v["high"] / 2 + side)]
        elif v["hole"] and style != DISC:
            extra = [(-8.8, 0), (-3.8, 5), (1.2, 0), (-3.8, -5)]
        painter.translate(0, strip)
        place, k = Kit.fit(points + extra, width, height - strip)
        if extra and style != COLUMN:
            Kit.polygon(painter, place, extra, pale if v["plate"] else blue)
        Kit.polygon(painter, place, points, blue, None if style != COLUMN else (45, 125, 205))
        if extra and style == COLUMN:
            Kit.polygon(painter, place, extra, blue)
        if v["label"] and (style in (STAND, DISC) or v["plate"]):
            center, room, tall = {STAND: ((v["long"] / 2, -BASE / 2), v["long"] * 0.9, BASE * 0.62)}.get(
                style, ((v["long"] / 2, -v["high"] / 2 - MARGIN / 2 - label_band(v) / 2), v["long"] * 0.94, label_band(v) * 0.72))
            if style == DISC:
                core = disc_outline([1.0] * self.spin_count.value(), v)[1]
                center, room, tall = (0, 0), core * 1.5, core * 0.8
            font = painter.font()
            font.setBold(True)
            font.setPixelSize(max(int(min(tall, room / len(v["label"]) * 1.3) * k), 5))
            painter.setFont(font)
            painter.setPen(QtGui.QPen(QtGui.QColor(30, 60, 100) if v["plate"] else QtGui.QColor(255, 255, 255)))
            painter.drawText(QtCore.QRectF(place((center[0] - room, center[1] + tall)), place((center[0] + room, center[1] - tall))),
                             QtCore.Qt.AlignCenter, v["label"])


class Tool_MakeSoundWave:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "music_wave.png"), "MenuText": "音の波のオブジェ作成",
                "ToolTip": "録音した声や曲の波の形を、そのまま飾れる立体にします。このパソコンのマイクでも録音できます"}

    def Activated(self):
        dlg = SoundWaveDialog(FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        level, v = dlg.level(), dlg.values()
        Kit.create(t("音の波のオブジェ作成", "Sound Wave Art Maker"), "SoundWave", lambda step: build(level, v, step))


FreeCADGui.addCommand("Ring_MakeSoundWave", Tool_MakeSoundWave())

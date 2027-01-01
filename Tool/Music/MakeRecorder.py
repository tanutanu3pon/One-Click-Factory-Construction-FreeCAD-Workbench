# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Music/MakeRecorder.py
"""音階を選ぶと、長さと指穴の位置を計算して、吹いて鳴らせる縦笛を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.Sound as Sound
from Core.Language import localize
from Core.MakeKit import t, vec

HANDS = (("大人", "Adult", 22.0, 9.0), ("子ども（小学生くらい）", "Child", 18.0, 7.5), ("小さい子ども", "Small child", 15.5, 6.5))
EDGE = 0.4              # 音を鳴らす刃の先の厚み。印刷で消えない、いちばん薄いくらい
SLOT = 1.1              # 息の通り道の高さ
SOCKET = 16.0           # つなぎ目の差し込みの深さ
RAMP = math.tan(math.radians(14))


def usual_bore(first, a4=440.0):
    """音の高さに合う、ふつうの内径"""
    return round(min(max(Sound.sound_speed(25) / (2 * Sound.frequency(first, a4)) / 24, 7.0), 20.0) * 2) / 2


def plan(v):
    """寸法をすべて決める。z は、笛の先が 0、吹き口が top"""
    steps = Sound.SCALES[v["scale"]][2]
    notes = [v["first"] + s for s in steps]
    freqs = [Sound.frequency(n, v["a4"]) for n in notes]
    bore, wall = v["bore"], v["wall"]
    wide, high = 0.62 * bore, max(0.31 * bore, 2.6)
    window = Sound.window_length(bore, wide, high, wall) + v["extra"] * bore
    _, _, reach, widest = HANDS[v["hand"]]
    long, spots, sizes = Sound.finger_holes(freqs, bore, wall, window, v["celsius"], reach, widest)
    r = bore / 2
    p = {"notes": notes, "freqs": freqs, "long": long, "spots": spots, "sizes": sizes, "r": r, "outer": r + wall,
         "half": math.degrees(math.asin(0.62)), "edge": long, "roof": long + high, "way": max(24.0, 2 * bore), "window": window}
    p["top"] = p["roof"] + p["way"]
    p["ramp"] = (wall - EDGE) / RAMP
    # つなぎ目は、指穴・刃・飾りにかからない所で、なるべく上下が同じ長さになる位置
    low = spots[-1] + sizes[-1] / 2 + 6 + SOCKET
    high_end = p["edge"] - p["ramp"] - 8
    p["split"] = min(max((p["top"] + SOCKET) / 2, low), high_end) if v["split"] and low < high_end else None
    return p


def _turn(points, start=0.0, sweep=360.0):
    """(半径, 高さ) の輪郭を、z 軸のまわりに回した立体。start は正面（+y）から測った角度"""
    face = Part.Face(Part.makePolygon([vec(r, 0, z) for r, z in points + points[:1]]))
    solid = face.revolve(vec(0, 0, 0), vec(0, 0, 1), sweep)
    if start + 90:
        solid.rotate(vec(0, 0, 0), vec(0, 0, 1), start + 90)
    return solid


def _ring(z, inner, outer, long):
    """飾りの輪の輪郭（上下は 45 度の斜面なので、サポートなしで印刷できる）"""
    d = outer - inner
    return [(inner, z - d), (outer, z), (outer, z + long), (inner, z + long + d)]


def build(v, step=None):
    say = step or (lambda *_: None)
    p = plan(v)
    r, outer, top, split = p["r"], p["outer"], p["top"], p["split"]
    say(20, t("本体を作っています...", "Creating the body..."))
    bead = outer + 1.2
    foot = [(0.0, 0.0), (bead - 0.6, 0.0), (bead, 0.6), (bead, 5.0), (outer, 5.0 + bead - outer)]
    neck = p["edge"] - p["ramp"] - 4.0              # 刃の少し下の、飾りの輪
    crown = _ring(neck - 3.0, outer, outer + 0.8, 2.0)

    def _holes():
        out = []
        for z, d in zip(p["spots"], p["sizes"]):
            out.append(Part.makeCylinder(d / 2, outer + 5, vec(0, 0, z), vec(0, 1, 0)))
            out.append(Part.makeCone(d / 2, d / 2 + 1.0, 1.0, vec(0, outer - 0.55, z), vec(0, 1, 0)))      # 指に当たる縁を斜めにする
        return out

    parts = []
    if split is None:
        pipe = _turn(foot + crown + [(outer, top), (0.0, top)])
        pipe = Kit.carve(pipe, [Part.makeCylinder(r, p["roof"] + 1, vec(0, 0, -1))] + _holes())
        head = pipe
    else:
        say(35, t("つなぎ目と指穴を作っています...", "Making the joint and finger holes..."))
        lower = _turn(foot + [(outer, split - 0.8), (outer - 0.8, split), (0.0, split)])
        lower = Kit.carve(lower, [Part.makeCylinder(r, split + 2, vec(0, 0, -1))] + _holes())
        parts.append(("Recorder_Lower", t("縦笛の下", "Recorder lower part"), lower))
        sleeve = outer + v["gap"]
        cuff = sleeve + 2.2
        start = split - SOCKET
        shell = [(0.0, start), (cuff - 0.6, start), (cuff, start + 0.6), (cuff, split + 2.0), (outer, split + 2.0 + cuff - outer)]
        ring = crown if neck - 5 > split + 2.0 + cuff - outer else []
        head = _turn(shell + ring + [(outer, top), (0.0, top)])
        head = Kit.carve(head, [Part.makeCylinder(r, p["roof"] - start + 1, vec(0, 0, start - 1)),
                         Part.makeCylinder(sleeve, SOCKET + 1, vec(0, 0, start - 1))])
    say(60, t("歌口を作っています...", "Making the mouthpiece..."))
    half, sweep = p["half"], 2 * p["half"]
    low, roof, edge = r - 0.35, p["roof"], p["edge"]
    cutters = [
        _turn([(low, roof - 0.01), (low + SLOT, roof - 0.01), (low + SLOT + 0.5, top + 1), (low, top + 1)], -half, sweep),    # 息の通り道
        _turn([(r - 0.6, edge), (outer + 2, edge), (outer + 2, roof), (r - 0.6, roof)], -half, sweep),                        # 窓
        _turn([(r + EDGE, edge + 0.01), (outer + 1, edge + 0.01), (outer + 1, edge - (outer + 1 - r - EDGE) / RAMP)], -half, sweep)]  # 刃
    head = Kit.carve(head, cutters)
    back = low - 4.4                                # くちびるに当たる所を、後ろから斜めに薄くする
    knife = [(back, top + 1), (back, top), (-outer - 0.01, top - 26.0), (-outer - 3, top - 26.0), (-outer - 3, top + 1)]
    head = head.cut(Part.Face(Part.makePolygon([vec(-outer - 3, y, z) for y, z in knife + knife[:1]])).extrude(vec(2 * outer + 6, 0, 0)))
    rim = [e for e in head.Edges if all(abs(q.Point.z - top) < 1e-6 for q in e.Vertexes)
           and max(math.hypot(q.Point.x, q.Point.y) for q in e.Vertexes) > low + SLOT + 0.6 or
           all(abs(q.Point.z - top) < 1e-6 and abs(q.Point.y - back) < 1e-6 for q in e.Vertexes)]
    head = Kit.soften(head, rim, 0.8)
    parts.insert(0, ("Recorder_Head", t("縦笛の上（吹き口）", "Recorder head"), head) if split else
                 ("Recorder", t("縦笛", "Recorder"), head))
    out = []
    for n, (name, label, shape) in enumerate(parts):    # 吹き口を下にして、印刷する向きに並べる
        if n == 0:
            shape.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        shape.translate(vec(n * (outer * 2 + 16), 0, -shape.BoundBox.ZMin))
        out.append((name, label, shape, (0.93, 0.9, 0.78) if n == 0 else (0.45, 0.28, 0.16)))
    return out


class RecorderDialog(Kit.KitDialog):
    PICTURE = (400, 250)

    def __init__(self, parent=None):
        super(RecorderDialog, self).__init__(t("縦笛作成", "Recorder Maker"), parent)
        self.base_extra = Kit.memory().GetFloat("RecorderExtra", 0.0)
        self.cache = {}
        en = 1 if t("", "en") else 0
        self.lowest = 67
        self.scales = [i for i, s in enumerate(Sound.SCALES) if len(s[2]) <= 7]
        self.combo_scale = self.combo(t("音階:", "Musical scale:"), [f"{localize(Sound.SCALES[i][en])} / " + t(f"穴 {len(Sound.SCALES[i][2]) - 1} つ", f"{len(Sound.SCALES[i][2]) - 1} holes")
                                                           for i in self.scales])
        self.combo_first = self.combo(t("いちばん低い音:", "Lowest note:"), [
            t(f"{Sound.note_name(n)}（{Sound.note_name(n, True)}）", f"{Sound.note_name(n)} ({Sound.note_name(n, True)})") for n in range(self.lowest, 87)], 5)
        self.combo_first.currentIndexChanged.connect(self._first)
        self.combo_hand = self.combo(t("手の大きさ:", "Hand size:"), [h[en] for h in HANDS])
        self.spin_bore = self.spin(t("管の内径:", "Bore:"), usual_bore(72), 6.0, 24.0, 0.5)
        self.spin_wall = self.spin(t("壁の厚み:", "Wall thickness:"), 2.5, 2.4, 4.0, 0.1)
        self.chk_split = self.check(t("上と下の2つに分ける（短く印刷できて、持ち運べる）", "Make it in two parts (shorter prints)"), True)
        self.spin_gap = self.spin(t("差し込みのすき間:", "Joint clearance:"), 0.15, 0.0, 0.6, 0.05, " mm", 2)
        self.heading(t("音の合わせ込み", "Tuning"))
        self.spin_a4 = self.spin(t("ラ（A4）の高さ:", "A4:"), 440.0, 415.0, 466.0, 1.0, " Hz")
        self.spin_temp = self.spin(t("笛の中の温度:", "Air temperature inside:"), 25.0, 0.0, 40.0, 1.0, " ℃")
        self.spin_off = self.spin(t("前に作った笛の音のずれ:", "Error of your last print:"), 0.0, -300.0, 300.0, 5.0, t(" セント", " cents"))
        self.spin_off.setToolTip(t("穴を全部押さえた、いちばん低い音をチューナーで測ります。高ければプラス、低ければマイナス。",
                                   "Measure the lowest note (all holes closed). Plus if sharp, minus if flat."))
        self.button(t("補正を最初の値に戻す", "Reset the correction"), self._reset)
        self.start()

    def _first(self, *_args):
        self.spin_bore.setValue(usual_bore(self.lowest + self.combo_first.currentIndex(), self.spin_a4.value()))

    def _reset(self):
        self.base_extra = 0.0
        self.spin_off.setValue(0.0)
        self.refresh()

    def values(self):
        v = {"scale": self.scales[self.combo_scale.currentIndex()], "first": self.lowest + self.combo_first.currentIndex(),
             "hand": self.combo_hand.currentIndex(), "bore": self.spin_bore.value(), "wall": self.spin_wall.value(),
             "split": self.chk_split.isChecked(), "gap": self.spin_gap.value(), "a4": self.spin_a4.value(),
             "celsius": self.spin_temp.value(), "extra": self.base_extra}
        if self.spin_off.value():                   # ずれを、窓の補正（内径の何倍か）に直す
            half = Sound.sound_speed(v["celsius"]) / (2 * Sound.frequency(v["first"], v["a4"]))
            v["extra"] += half * (2 ** (-self.spin_off.value() / 1200.0) - 1) / v["bore"]
        return v

    def plan(self):
        v = self.values()
        key = tuple(sorted(v.items()))
        if key not in self.cache:
            self.cache = {key: plan(v)}
        return self.cache[key]

    def status(self):
        v = self.values()
        self.spin_gap.setEnabled(v["split"])
        if not -1.5 <= v["extra"] <= 2.5:
            return [], [t("補正が大きすぎます。測った音と、ずれの数を確かめてください。", "The correction is out of range. Check your measurement.")], False
        p = self.plan()
        lines = [t(f"<b>全体の長さ: {p['top']:.0f} mm</b>", f"<b>Overall length: {p['top']:.0f} mm</b>")]
        if p["split"]:
            lines.append(t(f"印刷の高さ: 上 {p['top'] - p['split'] + SOCKET:.0f} mm、下 {p['split']:.0f} mm",
                           f"Print height: head {p['top'] - p['split'] + SOCKET:.0f} mm, lower part {p['split']:.0f} mm"))
        count = len(p["spots"])
        rows = ""
        for k, note in enumerate(p["notes"]):
            marks = "".join("○" if i < k else "●" for i in range(count))[::-1]
            place = f"{p['spots'][k - 1]:.1f} mm / φ{p['sizes'][k - 1]:.1f}" if k else "—"
            rows += (f"<tr><td>{Sound.note_name(note, True)}</td><td>&nbsp;{Sound.note_name(note)}&nbsp;</td>"
                     f"<td>&nbsp;{marks}&nbsp;</td><td>&nbsp;{place}</td></tr>")
        lines.append("<table><tr><td></td><td></td><td>" + t("吹き口側 ← 指穴", "Mouth &larr; holes") + "</td><td>&nbsp;"
                     + t("先からの位置と大きさ", "From the foot / size") + f"</td></tr>{rows}</table>")
        lines.append(t("●は押さえる、○は離す。下から順に指を上げると、音が上がります。強めに吹くと、1オクターブ上が出ます。",
                       "● closed, ○ open. Lift fingers from the bottom to go up; blow harder for the next octave."))
        lines.append(t("印刷は、吹き口を下に、ふち（ブリム）を付けて。中にサポートを入れないでください。",
                       "Print with the mouthpiece down and a brim. Do not use supports inside."))
        notes, good = [], True
        gaps = [b - a for a, b in zip(p["spots"], p["spots"][1:])]
        if min(p["spots"][0], *(gaps or [99])) < 9 or p["spots"][-1] > p["edge"] - p["ramp"] - 6:
            good = False
            notes.append(t("指穴が近すぎて作れません。いちばん低い音を下げてください。", "The holes are too close together. Choose a lower first note."))
        elif gaps and min(gaps) < HANDS[v["hand"]][2] * 0.72:
            notes.append(t("指穴の間がせまく、指が当たるかもしれません。低い音から始めると広くなります。",
                           "The holes are close together. A lower first note gives more room."))
        if gaps and max(gaps) > HANDS[v["hand"]][2] * 1.75:
            notes.append(t("指穴の間が広く、指が届きにくいかもしれません。", "Some holes are far apart and may be hard to reach."))
        if v["split"] and not p["split"]:
            notes.append(t("短い笛なので、2つには分けません。", "This recorder is too short to split."))
        ratio = p["long"] / v["bore"]
        if ratio > 30:
            notes.append(t("長さのわりに細いので、低い音が出にくいかもしれません。内径を太くしてください。",
                           "The bore is narrow for this length; low notes may be weak."))
        elif ratio < 15:
            notes.append(t("長さのわりに太いので、高い音が出にくいかもしれません。内径を細くしてください。",
                           "The bore is wide for this length; high notes may be weak."))
        if abs(v["extra"]) > 1e-6:
            notes.append(t(f"音の補正を使っています（{v['extra']:+.2f}）。", f"Using a tuning correction ({v['extra']:+.2f})."))
        return lines, notes, good

    def paint(self, painter, width, height):
        from Core.QtCompat import QtCore, QtGui
        v, p = self.values(), self.plan()
        o, top = p["outer"], p["top"]
        body = [(0, -o - 1.2), (0, o + 1.2), (5, o + 1.2), (6, o), (top, o), (top, -o), (6, -o), (5, -o - 1.2)]
        place, k = Kit.fit(body + [(0, o * 4), (0, -o * 4)], width, height, 14)
        Kit.polygon(painter, place, body, (236, 228, 200))
        if p["split"]:
            c = o + v["gap"] + 2.2
            a, b = p["split"] - SOCKET, p["split"] + 2
            Kit.polygon(painter, place, [(0, -o - 1.2), (0, o + 1.2), (5, o + 1.2), (6, o), (a, o), (a, -o), (6, -o), (5, -o - 1.2)], (150, 98, 60))
            Kit.polygon(painter, place, [(a, -c), (a, c), (b, c), (b, -c)], (236, 228, 200))
        half = p["r"] * 0.62
        Kit.polygon(painter, place, [(p["edge"], -half), (p["edge"], half), (p["roof"], half), (p["roof"], -half)], (60, 45, 35))
        Kit.polygon(painter, place, [(p["edge"] - p["ramp"], -half), (p["edge"] - p["ramp"], half), (p["edge"], half), (p["edge"], -half)], (205, 192, 155))
        painter.setBrush(QtGui.QBrush(QtGui.QColor(60, 45, 35)))
        painter.setPen(QtCore.Qt.NoPen)
        for z, d in zip(p["spots"], p["sizes"]):
            painter.drawEllipse(place((z, 0)), d / 2 * k, d / 2 * k)
        painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90)))
        painter.drawText(QtCore.QRectF(6, 6, width - 12, 20), QtCore.Qt.AlignRight, t("吹き口 →", "Mouthpiece →"))
        painter.drawText(QtCore.QRectF(6, 6, width - 12, 20), QtCore.Qt.AlignLeft, t("← 先", "← Foot"))


class Tool_MakeRecorder:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "music_recorder.png"), "MenuText": "縦笛作成",
                "ToolTip": "音階と手の大きさを選ぶだけで、長さと指穴の位置を計算して、吹いて鳴らせる縦笛を作ります"}

    def Activated(self):
        dlg = RecorderDialog(FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        v = dlg.values()
        if Kit.create(t("縦笛作成", "Recorder Maker"), "Recorder", lambda step: build(v, step)):
            Kit.memory().SetFloat("RecorderExtra", v["extra"])


FreeCADGui.addCommand("Ring_MakeRecorder", Tool_MakeRecorder())

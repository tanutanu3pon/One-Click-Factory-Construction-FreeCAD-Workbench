# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Music/MakePanPipe.py
"""音階とキーを選ぶだけで、管の長さを計算してパンパイプを作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.Sound as Sound
from Core.MakeKit import t, vec

END = 0.82              # 開いた口の補正（内径の何倍か）。唇で少しふさがる分も含めた目安
FLOOR = 2.0             # 管の底の厚み


def plan(v):
    """管ごとの (音, 周波数, 内径, 中の長さ, 中心の x)"""
    notes = Sound.scale_notes(v["first"], v["scale"], v["count"])
    low = Sound.frequency(notes[0], v["a4"])
    pipes, x = [], 0.0
    for i, note in enumerate(notes):
        freq = Sound.frequency(note, v["a4"])
        bore = max(v["bore"] * (low / freq) ** 0.45, 6.0, v["bore"] * 0.5) if v["taper"] else v["bore"]
        if i:
            x += (pipes[-1][2] + bore) / 2 + v["wall"]
        pipes.append((note, freq, bore, Sound.stopped_pipe(freq, bore, v["end"], v["celsius"]), x))
    return pipes


def body_profile(pipes, wall):
    """正面から見た外形（吹き口が z=0、管は下へ伸びる）。底は、管の底より FLOOR 以上離れたなめらかな斜めの線"""
    left = pipes[0][4] - pipes[0][2] / 2 - wall
    right = pipes[-1][4] + pipes[-1][2] / 2 + wall
    steps = []                                      # 底の線が必ず下を通る点
    for _, _, bore, long, x in pipes:
        steps += [(x - bore / 2 - wall / 2, long + FLOOR), (x + bore / 2 + wall / 2, long + FLOOR)]
    steps[0], steps[-1] = (left, steps[0][1]), (right, steps[-1][1])
    hull = []                                       # 出っ張りだけをつないだ、いちばん外側の線
    for p in steps:
        while len(hull) > 1 and (hull[-1][0] - hull[-2][0]) * (p[1] - hull[-2][1]) >= (hull[-1][1] - hull[-2][1]) * (p[0] - hull[-2][0]):
            hull.pop()
        hull.append(p)
    return left, right, hull


def build_body(pipes, wall, label, step=None):
    left, right, hull = body_profile(pipes, wall)
    thick = max(p[2] for p in pipes) + 2 * wall
    r = thick / 2
    longest = max(h for _, h in hull)
    # 上から見た外形（両端が丸い長丸）を下へ伸ばし、正面の外形で切り抜く
    a, b = left + r, right - r
    if b - a < 0.01:
        b = a + 0.01

    def _oval(q):
        return Part.Face(Part.Wire([
            Part.makeLine(vec(a, -q), vec(b, -q)), Part.Arc(vec(b, -q), vec(b + q, 0), vec(b, q)).toShape(),
            Part.makeLine(vec(b, q), vec(a, q)), Part.Arc(vec(a, q), vec(a - q, 0), vec(a, -q)).toShape()
        ])).extrude(vec(0, 0, -longest - 1))

    block = _oval(r)
    front = [vec(left - 1, -r - 1, 1), vec(left - 1, -r - 1, -hull[0][1])]
    front += [vec(x, -r - 1, -h) for x, h in hull] + [vec(right + 1, -r - 1, -hull[-1][1]), vec(right + 1, -r - 1, 1)]
    points = [p for i, p in enumerate(front) if i == 0 or (p - front[i - 1]).Length > 1e-6]
    knife = Part.Face(Part.makePolygon(points + points[:1])).extrude(vec(0, thick + 2, 0))
    body = block.common(knife)
    if step:
        step(35, t("吹き口をなめらかにしています...", "Rounding the mouth edge..."))
    top = [e for e in body.Edges if all(abs(q.Point.z) < 1e-6 for q in e.Vertexes)]
    body = Kit.soften(body, top, min(wall * 0.6, 1.2))
    if label:                                       # 両端は面が丸いので、文字もその丸みに沿わせて、同じ高さだけ浮かせる
        if step:
            step(45, t("音の名前を付けています...", "Adding the note names..."))
        marks = []
        for note, _, bore, long, x in pipes:
            for solid in Kit.text_solids(Sound.note_name(note, label == 1), (bore + wall) * 0.8 - 0.8, 7.0, r, 7.0):
                solid.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)            # 文字を正面（-y 側）に立てる
                solid.translate(vec(x, -0.6, -min(12.0, long * 0.3)))
                marks.append(solid)
        body = body.fuse(_oval(r + 0.5).common(Part.makeCompound(marks)))
    if step:
        step(70, t("管をくり抜いています...", "Boring the pipes..."))
    tools = [Part.makeCylinder(bore / 2, long + 1, vec(x, 0, 1), vec(0, 0, -1)) for _, _, bore, long, x in pipes]
    for one, two in zip(pipes, pipes[1:]):          # 管の境目に、浅い溝を入れる（壁がいちばん厚い所なので弱くならない）
        x = (one[4] + one[2] / 2 + two[4] - two[2] / 2) / 2
        tools += [Part.makeCylinder(0.9, longest + 4, vec(x, y, 2), vec(0, 0, -1)) for y in (-r - 0.25, r + 0.25)]
    body = Kit.carve(body, tools)
    return body


class PanPipeDialog(Kit.KitDialog):
    def __init__(self, parent=None):
        super(PanPipeDialog, self).__init__(t("パンパイプ作成", "Pan Pipe Maker"), parent)
        self.base_end = Kit.memory().GetFloat("PanPipeEnd", END)
        en = 1 if t("", "en") else 0
        self.combo_scale = self.combo(t("音階:", "Musical scale:"), [s[en] for s in Sound.SCALES])
        self.lowest = 60
        self.combo_first = self.combo(t("いちばん低い音:", "Lowest note:"), [
            t(f"{Sound.note_name(n)}（{Sound.note_name(n, True)}）", f"{Sound.note_name(n)} ({Sound.note_name(n, True)})") for n in range(self.lowest, 85)], 12)
        self.spin_count = self.whole(t("管の本数:", "Number of pipes:"), 8, 2, 20, t(" 本", ""))
        self.spin_bore = self.spin(t("いちばん太い管の内径:", "Widest bore:"), 10.0, 6.0, 20.0, 0.5)
        self.chk_taper = self.check(t("高い音の管ほど細くする（高い音が鳴らしやすい）", "Make higher pipes thinner (easier to play)"), True)
        self.spin_wall = self.spin(t("壁の厚み:", "Wall thickness:"), 1.6, 1.2, 4.0, 0.2)
        self.combo_label = self.combo(t("音の名前:", "Note names:"), [t("付けない", "None"), t("ドレミ", "Do re mi"), "C D E"],
                                      1 if not en else 2)
        self.heading(t("音の合わせ込み", "Tuning"))
        self.spin_a4 = self.spin(t("ラ（A4）の高さ:", "A4:"), 440.0, 415.0, 466.0, 1.0, " Hz")
        self.spin_temp = self.spin(t("吹くときの気温:", "Temperature:"), 20.0, -10.0, 45.0, 1.0, " ℃")
        self.spin_off = self.spin(t("前に作った物の音のずれ:", "Error of your last print:"), 0.0, -300.0, 300.0, 5.0, t(" セント", " cents"))
        self.spin_off.setToolTip(t("チューナーで、いちばん長い管を測ります。高ければプラス、低ければマイナス。",
                                   "Measure the longest pipe with a tuner. Plus if sharp, minus if flat."))
        self.btn_reset = self.button(t("補正を最初の値に戻す", "Reset the correction"), self._reset)
        self.start()

    def _reset(self):
        self.base_end = END
        self.spin_off.setValue(0.0)
        self.refresh()

    def values(self):
        v = {"scale": self.combo_scale.currentIndex(), "first": self.lowest + self.combo_first.currentIndex(),
             "count": self.spin_count.value(), "bore": self.spin_bore.value(), "taper": self.chk_taper.isChecked(),
             "wall": self.spin_wall.value(), "label": self.combo_label.currentIndex(), "a4": self.spin_a4.value(),
             "celsius": self.spin_temp.value(), "end": self.base_end}
        if self.spin_off.value():
            v["end"] = Sound.corrected_end(Sound.frequency(v["first"], v["a4"]), v["bore"], self.base_end, v["celsius"],
                                           self.spin_off.value())
        return v

    def status(self):
        v = self.values()
        pipes = plan(v)
        left, right, hull = body_profile(pipes, v["wall"])
        lines = [t(f"<b>大きさ: 幅 {right - left:.0f} × 高さ {max(h for _, h in hull):.0f} mm</b>",
                   f"<b>Size: {right - left:.0f} wide x {max(h for _, h in hull):.0f} mm high</b>")]
        rows = "".join(
            f"<tr><td>{i}</td><td>&nbsp;{Sound.note_name(p[0])}&nbsp;</td><td>{Sound.note_name(p[0], True)}</td>"
            f"<td align='right'>&nbsp;{p[1]:.1f} Hz</td><td align='right'>&nbsp;&nbsp;{p[3]:.1f} mm</td></tr>"
            for i, p in enumerate(pipes, 1))
        lines.append("<table>" + "<tr><td></td><td></td><td></td><td></td><td>" + t("中の長さ", "Bore length") + f"</td></tr>{rows}</table>")
        lines.append(t("印刷は、吹き口を下にするとサポートがいりません。壁のすき間から息がもれないように、詰まり（インフィル）は多めに。",
                       "Print with the mouth down: no supports needed. Use dense walls so that no air leaks."))
        notes, good = [], True
        thin = [i for i, p in enumerate(pipes, 1) if p[3] < p[2] * 2.0]
        if any(p[3] < 8.0 for p in pipes):
            good = False
            notes.append(t("短すぎる管があります。いちばん低い音を下げるか、本数を減らしてください。",
                           "Some pipes are too short. Lower the first note or use fewer pipes."))
        elif thin:
            notes.append(t(f"{thin[0]} 本目から先は、太さのわりに短いので、鳴らしにくいかもしれません。",
                           f"Pipe {thin[0]} and above are short for their width and may be hard to play."))
        fat = [i for i, p in enumerate(pipes, 1) if p[3] > p[2] * 26]
        if fat:
            notes.append(t("いちばん長い管が細すぎて、鳴らしにくいかもしれません。内径を太くしてください。",
                           "The longest pipe is very thin for its length. Use a wider bore."))
        if abs(v["end"] - END) > 1e-6:
            notes.append(t(f"音の補正を使っています（{v['end']:.2f}、最初の値は {END}）。", f"Using a tuning correction ({v['end']:.2f}; default {END})."))
        if not 0.0 <= v["end"] <= 2.5:
            good = False
            notes.append(t("補正が大きすぎます。測った管と、ずれの数を確かめてください。", "The correction is out of range. Check your measurement."))
        return lines, notes, good

    def paint(self, painter, width, height):
        v = self.values()
        pipes = plan(v)
        left, right, hull = body_profile(pipes, v["wall"])
        outline = [(left, 0)] + [(x, -h) for x, h in hull] + [(right, 0)]
        place, k = Kit.fit(outline + [(left, 6)], width, height)
        Kit.polygon(painter, place, outline, (214, 178, 122))
        for note, _, bore, long, x in pipes:
            Kit.polygon(painter, place, [(x - bore / 2, 0), (x - bore / 2, -long), (x + bore / 2, -long), (x + bore / 2, 0)],
                        (120, 82, 45), None)


class Tool_MakePanPipe:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "music_panpipe.png"), "MenuText": "パンパイプ作成",
                "ToolTip": "音階とキーを選ぶだけで、管の長さを1本ずつ計算して、吹いて鳴らせるパンパイプを作ります"}

    def Activated(self):
        dlg = PanPipeDialog(FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        v = dlg.values()

        def _build(step):
            step(10)
            shape = build_body(plan(v), v["wall"], v["label"], step)
            return [("PanPipe", t("パンパイプ", "Pan Pipe"), shape, (0.84, 0.66, 0.42))]

        if Kit.create(t("パンパイプ作成", "Pan Pipe Maker"), "PanPipe", _build):
            Kit.memory().SetFloat("PanPipeEnd", v["end"])       # 次に作るときのために、補正を覚えておく


FreeCADGui.addCommand("Ring_MakePanPipe", Tool_MakePanPipe())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Music/MakeMusicBox.py
"""好きな曲を鳴らす、手回しのオルゴールを作る

ドラムのピンが、くしの歯をはじいて鳴らす。歯の長さは、片側を固定した板が震える速さの式 f = 0.1615 × 厚さ ÷ 長さ² × √(E/ρ) で決める。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Tool.Music.MakeSlideWhistle import note

COLORS = ((0.90, 0.72, 0.42), (0.32, 0.36, 0.44), (0.92, 0.50, 0.50), (0.50, 0.70, 0.62))
TUNES = (("きらきら星", "Twinkle, Twinkle", "ドドソソララソーファファミミレレドー"), ("歓喜の歌", "Ode to Joy", "ミミファソソファミレドドレミミーレレー"), ("メリーさんのひつじ", "Mary Had a Little Lamb", "ミレドレミミミーレレレーミソソーミレドレミミミレレレミレドー"))
NAMES = {"ド": 0, "レ": 2, "ミ": 4, "ファ": 5, "ソ": 7, "ラ": 9, "シ": 11, "C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
SPEED = 1630.0                                       # PLA の中を伝わる音の速さ √(E/ρ)（m/s）の目安
WIDE, GAP = 4.2, 0.9                                 # 歯の幅と、歯の間
THICK = 2.0                                          # 歯の厚さ
STEP = 5.0                                           # 1拍ごとに、ドラムの表面が進む長さ
PIN = 2.0                                            # ピンの出っぱり
HEX = 7.0                                            # 軸の六角の二面幅


def read(text):
    """曲の文字を、[音の高さ か None, ...] にする。ー は伸ばす、休みは ・ か空白。＋ と － で1オクターブ、＃ で半音"""
    out, i = [], 0
    text = text.replace("　", " ").upper()
    while i < len(text):
        two, one = text[i:i + 2], text[i]
        if two == "ファ" or one in NAMES:
            name = two if two == "ファ" else one
            i += len(name)
            n = 72 + NAMES[name]                     # まん中のドより1オクターブ上から
            while i < len(text) and text[i] in "＋+－-＃#♯":
                n += {"＋": 12, "+": 12, "－": -12, "-": -12}.get(text[i], 1)
                i += 1
            out.append(n)
        else:
            if one in "ー〜~・. ":
                out.append(None)
            i += 1
    return out


def plan(v):
    p = dict(v)
    tune = read(v["text"])[:96]
    p["tune"] = tune
    p["notes"] = sorted({n for n in tune if n is not None})[:24]
    p["steps"] = len(tune) + v["rest"]
    p["r"] = max(16.0, p["steps"] * STEP / (2 * math.pi))
    p["wide"] = len(p["notes"]) * (WIDE + GAP) + GAP + 4.0
    p["long"] = [1000 * math.sqrt(0.1615 * SPEED * THICK / 1000 / (440.0 * 2 ** ((n - 69) / 12.0) * v["tune"] / 100)) for n in p["notes"]]              # 歯の長さ（mm）
    p["axis"] = max(p["r"] + PIN + 8.0, 32.0)        # 軸の高さ。ハンドルが机に当たらないようにする
    p["tip"] = p["r"] + 0.8                          # 歯の先の位置
    p["root"] = p["tip"] + max(p["long"] or [20.0])
    return p


def six(d, high, z=0.0):
    r = d / math.sqrt(3)
    return Kit.plate([(r * math.cos(math.radians(60 * i)), r * math.sin(math.radians(60 * i))) for i in range(6)], high, z)


def column(p, n):
    """音 n の歯の、まん中の位置（端から）"""
    return 2.0 + GAP + WIDE / 2 + p["notes"].index(n) * (WIDE + GAP)


def drum(p):
    """ピンの付いたドラム。軸は z の向き"""
    r = p["r"]
    body = Part.makeCylinder(r, p["wide"])
    pins = []
    for i, n in enumerate(p["tune"]):
        if n in p["notes"]:
            a = 2 * math.pi * i / p["steps"]
            d = vec(math.cos(a), math.sin(a), 0)
            z = column(p, n)
            pins.append(Part.makeCone(1.5, 0.7, PIN + 0.8, vec(d.x * (r - 0.8), d.y * (r - 0.8), z), d))
    body = Kit.join(body, pins)
    tools = [six(HEX + 0.3, p["wide"] + 2, -1)]
    if r > 24:                                       # 軽くする穴
        q = min((r - 11) / 2, 14.0)
        at = (r - 4 + 7) / 2
        m = max(3, min(8, int(2 * math.pi * at / (2 * q + 4))))
        tools += [Part.makeCylinder(q - 0.5, p["wide"] + 2, vec(at * math.cos(2 * math.pi * i / m), at * math.sin(2 * math.pi * i / m), -1)) for i in range(m)]
    return Kit.carve(body, tools)


def comb(p):
    """くし。歯の先が y = 0、歯は +y へ伸びる"""
    deep = max(p["long"])
    w, back = p["wide"], deep + 20.0
    ring = [(0, back), (w, back)]
    for n, long in reversed(list(zip(p["notes"], p["long"]))):
        x = column(p, n)
        ring += [(min(w, x + (WIDE + GAP) / 2) if n != p["notes"][-1] else w, long), (x - (WIDE + GAP) / 2 if n != p["notes"][0] else 0, long)]
    clean = [q for i, q in enumerate(ring) if q != ring[i - 1]]
    body = Kit.plate(clean, 7.0)
    teeth = [Part.makeBox(WIDE, long + 1.0, THICK, vec(column(p, n) - WIDE / 2, 0, 0)) for n, long in zip(p["notes"], p["long"])]
    body = Kit.join(body, teeth)
    return Kit.carve(body, [Part.makeCylinder(1.7, 9, vec(x, back - 8, -1)) for x in screws(p)])


def screws(p):
    w = p["wide"]
    return [w / 2] if w < 22 else [6.0, w - 6.0] if w < 70 else [6.0, w / 2, w - 6.0]


def stand(p):
    """台。ドラムの軸は x の向き"""
    w, axis, far = p["wide"], p["axis"], p["root"] + 21.0
    side, room = 6.0, 1.0
    x0, x1 = -room - side, w + room + side
    y0 = -p["r"] - 8.0
    base = Kit.slab(x0, y0, x1 - x0, far - y0, 4.0, 4)
    parts = []
    for x in (x0, x1 - side):                        # 軸受けの板
        ring = [vec(x, -20, 3.5), vec(x, 20, 3.5), vec(x, 10, axis + 10), vec(x, -10, axis + 10)]
        parts.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(side, 0, 0)))
    shelf = p["root"] + 1.0
    parts.append(Part.makeBox(w, far - shelf, axis - THICK / 2 - 3.5, vec(0, shelf, 3.5)))                         # くしを載せる台
    body = Kit.join(base, parts)
    hole = HEX / math.sqrt(3) + 0.35
    tools = [Part.makeCylinder(hole, x1 - x0 + 2, vec(x0 - 1, 0, axis), vec(1, 0, 0))]
    tools += [Part.makeCylinder(1.25, 14, vec(x, p["tip"] + max(p["long"]) + 12.0, axis - THICK / 2 - 13)) for x in screws(p)]
    return Kit.carve(body, tools)


def crank(p):
    long = p["wide"] + 2 * 7.0 + 8.0
    arm = Kit.join(Kit.slab(-7, -7, 36, 14, 6, 6.5), [six(HEX, long + 5.5, 0.5)])
    return Kit.carve(arm, [Part.makeCylinder(3.1, 8, vec(22, 0, -1))])


def knob():
    """ハンドルの、指でつまむ所。腕の外側から差し込む"""
    return Kit.join(Part.makeCylinder(5.5, 18), [Part.makeCylinder(3.0, 23.5)])


def build(p, step=None):
    one, two, three, four = stand(p), drum(p), comb(p), crank(p)
    if step:
        step(80)
    five = knob()
    ring = Kit.carve(Part.makeCylinder(7.5, 6), [six(HEX + 0.12, 8, -1)])
    if p["set"]:
        two.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)
        two.translate(vec(0, 0, p["axis"]))
        three.translate(vec(0, p["tip"], p["axis"] - THICK / 2))
        five.translate(vec(22, 0, -18.05))
        for q in (four, five):
            q.rotate(vec(0, 0, 0), vec(0, 0, 1), 180)
            q.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)
            q.translate(vec(-7.0 - 6.6, 0, p["axis"]))
        ring.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)
        ring.translate(vec(p["wide"] + 7.5, 0, p["axis"]))
    else:
        x = p["wide"] + 20
        two.translate(vec(x + p["r"] + 6, 0, 0))
        three.translate(vec(x, p["r"] + 10, 0))
        four.translate(vec(x + 2 * p["r"] + 24, 0, 0))
        ring.translate(vec(x + 2 * p["r"] + 24, 30, 0))
        five.translate(vec(x + 2 * p["r"] + 46, 30, 0))
    return [("MusicBox_Base", t("台", "Base"), one, COLORS[1]), ("MusicBox_Drum", t("ドラム", "Drum"), two, COLORS[0]), ("MusicBox_Comb", t("くし（音の出る歯）", "Comb"), three, COLORS[3]), ("MusicBox_Crank", t("ハンドル", "Crank handle"), four, COLORS[2]), ("MusicBox_Knob", t("ハンドルのつまみ（接着する）", "Crank knob (glue on)"), five, COLORS[0]),
            ("MusicBox_Ring", t("抜け止め（接着する）", "End cap (glue on)"), ring, COLORS[2])]


class MusicBoxDialog(Kit.KitDialog):
    PICTURE = (460, 260)

    def __init__(self, parent=None):
        super(MusicBoxDialog, self).__init__(t("手回しオルゴール作成", "Hand-Cranked Music Box"), parent)
        self.combo_tune = self.combo(t("曲:", "Tune:"), [t(ja, en) for ja, en, _s in TUNES] + [t("自分で書く", "Write my own")])
        self.edit_text = self.line(t("自分で書く曲（ドレミ か CDE）:", "My tune (CDE or do-re-mi in katakana):"), t("例: ドレミーミレドー", "e.g. CDE~EDC~"), t("ドレミーミレドー", "CDE~EDC~"), 200)
        self.spin_rest = self.whole(t("曲の終わりの休み（拍）:", "Rest at the end (beats):"), 2, 0, 16)
        self.spin_tune = self.spin(t("音の高さの調整（高い材料や低い音は、ここで直す）:", "Pitch adjustment:"), 100, 60, 160, 1, " %", 0)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        i = self.combo_tune.currentIndex()
        return {"text": self.edit_text.text() if i >= len(TUNES) else TUNES[i][2], "own": i >= len(TUNES), "rest": self.spin_rest.value(), "tune": self.spin_tune.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        self.edit_text.setEnabled(v["own"])
        p = plan(v)
        if not p["notes"]:
            return [], [t("曲を、ドレミか CDE で書いてください。", "Write the tune with CDE or do-re-mi.")], False
        lines = ["<b>" + t(f"{len(p['notes'])} 音・{p['steps']} 拍・ドラムの直径 {2 * p['r']:.0f} mm", f"{len(p['notes'])} notes, {p['steps']} beats, drum {2 * p['r']:.0f} mm dia.") + "</b>",
                 t("使う音", "Pitches used") + ": " + " ".join(f"{note(440.0 * 2 ** ((n - 69) / 12.0))}" for n in p["notes"]) + t(f"（歯の長さ {min(p['long']):.1f}～{max(p['long']):.1f} mm）", f" (teeth {min(p['long']):.1f} to {max(p['long']):.1f} mm)"),
                 t("書き方: 「ー」で1拍伸ばす、「・」で休み、「＋」で1オクターブ上、「－」で1オクターブ下、「＃」で半音上。", "How to write: ~ holds a beat, . is a rest, + is an octave up, - is an octave down, # is a half step up."),
                 t("動画のこつ: 木の箱や机の上に置くと、音がぐっと大きくなります。歯を少しずつ削ると音が高くなるので、調律の様子も見どころです。", "Video idea: placed on a wooden box or table, it sounds much louder. Filing the teeth raises the pitch, so show the tuning as well.")]
        notes = [t("樹脂の歯なので、市販のオルゴールより音は小さく、ポコポコした音になります。音の高さは目安で、材料と印刷で変わります。", "With plastic teeth the sound is quieter and softer than a metal music box. The pitch is approximate and depends on the material and printing."),
                 t("くしは、寝かせて、中をすき間なく（インフィル 100%）印刷します。M3 のねじで留めます。", "Print the comb flat with 100% infill, and fix it with M3 screws.")]
        if 2 * p["r"] > 200 or p["wide"] > 200:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """曲の譜面（ピンの並び）"""
        p = plan(self.values())
        n, m = max(1, p["steps"]), max(1, len(p["notes"]))
        place, _k = Kit.fit([(0, 0), (n, max(m, n * 0.45))], width, height)
        high = max(m, n * 0.45) / m
        for j in range(m):
            Kit.polygon(painter, place, Kit.box(0, j * high, n, (j + 1) * high), (250, 240, 220) if j % 2 else (244, 228, 200), (226, 206, 170))
        for i, q in enumerate(p["tune"]):
            if q in p["notes"]:
                j = p["notes"].index(q)
                Kit.polygon(painter, place, Kit.box(i + 0.12, j * high + 0.12 * high, i + 0.88, (j + 1) * high - 0.12 * high), (226, 96, 96))


class Tool_MakeMusicBox:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "music_box.png"), "MenuText": "手回しオルゴール作成",
                "ToolTip": "好きな曲を鳴らす、手回しのオルゴールを作ります。ドレミで曲を書くと、ピンの並びと歯の長さを計算します"}

    def Activated(self):
        dlg = MusicBoxDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("手回しオルゴール作成", "Hand-Cranked Music Box"), "MusicBox", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeMusicBox", Tool_MakeMusicBox())

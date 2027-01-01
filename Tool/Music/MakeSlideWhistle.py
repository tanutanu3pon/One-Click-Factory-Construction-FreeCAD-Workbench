# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Music/MakeSlideWhistle.py
"""棒を動かすと音の高さが変わる笛、スライドホイッスルを作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.30, 0.66, 0.86), (0.98, 0.72, 0.28))
WALL = 2.4
BLOCK = 24.0                                         # 吹き口の長さ


def whistle(r, long, flue=1.1):
    """縦笛の頭と管。吹き口が z = 0、管は上へ。歌口（窓）は +x の側。管の先は開いている"""
    out, wide, cut = r + WALL, r * 1.15, max(4.5, r * 0.62)                               # 窓の幅（半分は wide / 2）と、窓の長さ
    body = Part.makeCylinder(out, BLOCK + long)
    lip = math.sqrt(r * r - wide * wide / 4)         # 息の当たる刃の位置（中心からの長さ）。刃のまわりは、管の中を平らにする
    flat = cut + (out - lip) * 2.6 + 2.0             # 平らにする長さ
    ramp = [vec(lip, -wide, BLOCK + cut), vec(out + 3, -wide, BLOCK + cut), vec(out + 3, -wide, BLOCK + cut + (out + 3 - lip) * 2.6)]
    bore = Part.makeCylinder(r, long + 1, vec(0, 0, BLOCK)).cut(Part.makeBox(r, 2 * r, flat, vec(lip, -r, BLOCK)))
    tools = [bore,
             Part.makeBox(flue, wide, BLOCK + 2, vec(lip - flue * 0.5, -wide / 2, -1)),                              # 息の通り道
             Part.makeBox(out, wide, cut, vec(lip - 1.5, -wide / 2, BLOCK)),                                       # 窓
             Part.Face(Part.makePolygon(ramp + ramp[:1])).extrude(vec(0, 2 * wide, 0)).common(Part.makeBox(4 * out, wide, long + BLOCK, vec(0, -wide / 2, 0)))]           # 刃のななめ
    back = [vec(-out - 1, -2 * out, -1), vec(0, -2 * out, -1), vec(0, -2 * out, 0), vec(-out - 1, -2 * out, BLOCK * 0.9)]
    beak = Part.Face(Part.makePolygon(back + back[:1])).extrude(vec(0, 4 * out, 0))       # くわえやすいように、裏を斜めに落とす
    return Kit.carve(body, tools + [beak])


def pitch(r, long):
    """先の閉じた管の音の高さ（Hz）の目安"""
    return 343000.0 / (4 * (long + 1.2 * r + 4.0))


def note(f):
    n = int(round(12 * math.log(f / 440.0, 2))) + 69
    return ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")[n % 12] + str(n // 12 - 1)


def plan(v):
    p = dict(v)
    p["r"] = v["bore"] / 2
    p["rod"] = max(2.5, p["r"] * 0.42)
    p["head"] = 12.0                                 # ピストンの長さ
    return p


def build(p, step=None):
    r, long, rod = p["r"], p["long"], p["rod"]
    body = whistle(r, long)
    head = Kit.carve(Part.makeCylinder(r - p["play"], p["head"]), [Part.makeCylinder(r + 1, 2.4, vec(0, 0, p["head"] / 2 - 1.2)).cut(Part.makeCylinder(r - p["play"] - 1.2, 4, vec(0, 0, p["head"] / 2 - 2)))])        # 毛糸かOリングを巻くみぞ
    reach = long + 18.0
    stick = Kit.join(head, [Part.makeCylinder(rod, reach, vec(0, 0, p["head"] - 0.5))])
    ring = Part.makeCylinder(r + WALL, 3.0).cut(Part.makeCylinder(rod + 0.5, 5, vec(0, 0, -1)))
    sleeve = Part.makeCylinder(r - 0.15, 8.0).cut(Part.makeCylinder(rod + 0.5, 10, vec(0, 0, -1)))
    cap = Kit.join(ring, [sleeve.translated(vec(0, 0, 2.9))])
    knob = Kit.carve(Kit.join(Part.makeCylinder(r + 2, 6), [Part.makeCylinder(rod + 3, 12)]), [Part.makeCylinder(rod + 0.12, 12, vec(0, 0, 2))])
    top = BLOCK + long
    if p["set"]:
        stick.translate(vec(0, 0, BLOCK + long * 0.55))
        cap.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        cap.translate(vec(0, 0, top + 3.02))
        knob.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        knob.translate(vec(0, 0, BLOCK + long * 0.55 + p["head"] - 0.5 + reach + 2.05))
    else:
        gap = 2 * (r + WALL) + 8
        for i, q in enumerate((stick, cap, knob)):
            q.translate(vec(gap * (i + 1), 0, 0))
    return [("SlideWhistle_Body", t("笛の胴", "Whistle body"), body, COLORS[0]), ("SlideWhistle_Piston", t("動かす棒", "Piston"), stick, COLORS[1]), ("SlideWhistle_Cap", t("管のふた", "End cap"), cap, COLORS[0]),
            ("SlideWhistle_Knob", t("つまみ", "Knob"), knob, COLORS[1])]


class SlideWhistleDialog(Kit.KitDialog):
    PICTURE = (460, 180)

    def __init__(self, parent=None):
        super(SlideWhistleDialog, self).__init__(t("スライドホイッスル作成", "Slide Whistle"), parent)
        self.spin_bore = self.spin(t("管の内側の太さ:", "Bore diameter:"), 15, 9, 26, 0.5)
        self.spin_long = self.spin(t("管の長さ:", "Pipe length:"), 130, 60, 200, 5)
        self.spin_play = self.spin(t("動かす棒のすき間:", "Piston clearance:"), 0.25, 0.1, 0.8, 0.05, decimals=2)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"bore": self.spin_bore.value(), "long": self.spin_long.value(), "play": self.spin_play.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        low, high = pitch(p["r"], v["long"] - p["head"] - 8), pitch(p["r"], 18.0)
        lines = ["<b>" + t(f"音の高さの目安 {low:.0f}～{high:.0f} Hz（{note(low)}～{note(high)}）", f"Approximate range {low:.0f} to {high:.0f} Hz ({note(low)} to {note(high)})") + "</b>",
                 t("棒のみぞに、毛糸か細いOリングを巻いて、息がもれないようにします。つまみとふたは接着します。", "Wrap yarn or a thin O-ring in the piston groove to seal it. Glue on the knob and the cap."),
                 t("動画のこつ: 物が落ちる場面や、失敗した場面の効果音にぴったりです。音程のアプリで、曲を吹くのにも挑戦できます。", "Video idea: a perfect sound effect for falling objects and funny fails. Or try playing a tune with a tuner app.")]
        notes = [t("息の通り道（高さ 1.1 mm）が糸引きでふさがると鳴りません。0.15 mm くらいの細かい層で、支えなしで立てて印刷してください。", "It will not sound if stringing blocks the 1.1 mm windway. Print upright without supports in fine layers of about 0.15 mm."),
                 t("口に当たる所は紙やすりでなめらかにし、使ったあとは洗って乾かしてください。ほかの人と一緒に使わないでください。", "Sand the mouthpiece smooth, wash and dry it after use, and do not share it.")]
        return lines, notes, True

    def paint(self, painter, width, height):
        """横にした断面。左が吹き口"""
        p = plan(self.values())
        r, o, long, rod = p["r"], p["r"] + WALL, p["long"], p["rod"]
        end = BLOCK + long
        place, _k = Kit.fit([(0, -o), (end + long * 0.75, o + 3)], width, height)
        blue, gold, white = (120, 190, 226), (250, 196, 104), (255, 255, 255)
        cut, lip = max(4.5, r * 0.62), r * 0.82
        flat = BLOCK + cut + (o - lip) * 2.6 + 2
        Kit.polygon(painter, place, [(0, 0), (BLOCK * 0.84, -o), (end, -o), (end, o), (0, o)], blue)
        Kit.polygon(painter, place, [(BLOCK, -r), (end, -r), (end, r), (flat, r), (flat, lip), (BLOCK, lip)], white)
        Kit.polygon(painter, place, Kit.box(0, lip - 0.55, BLOCK, lip + 0.55), white)
        Kit.polygon(painter, place, [(BLOCK, lip - 0.3), (BLOCK, o + 0.3), (BLOCK + cut + (o + 0.3 - lip) * 2.6, o + 0.3), (BLOCK + cut, lip)], white)
        x = BLOCK + long * 0.55
        Kit.polygon(painter, place, Kit.box(x, -r + 0.3, x + p["head"], r - 0.3), gold)
        Kit.polygon(painter, place, Kit.box(x + p["head"], -rod, end + long * 0.7, rod), gold)
        Kit.polygon(painter, place, Kit.box(end, -o, end + 3, o), blue)
        Kit.polygon(painter, place, Kit.box(end + long * 0.7, -o, end + long * 0.7 + 6, o), gold)


class Tool_MakeSlideWhistle:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "slide_whistle.png"), "MenuText": "スライドホイッスル作成",
                "ToolTip": "棒を動かすと音の高さが変わる笛を作ります。音の範囲の目安も出ます。動画の効果音にも使えます"}

    def Activated(self):
        dlg = SlideWhistleDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("スライドホイッスル作成", "Slide Whistle"), "SlideWhistle", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeSlideWhistle", Tool_MakeSlideWhistle())

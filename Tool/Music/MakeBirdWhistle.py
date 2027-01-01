# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Music/MakeBirdWhistle.py
"""水を入れて吹くと、小鳥のさえずりのように鳴る水笛を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Tool.Music.MakeSlideWhistle import BLOCK, WALL, note, pitch, whistle

COLORS = ((0.98, 0.84, 0.36), (0.36, 0.70, 0.84), (0.95, 0.50, 0.24))


def plan(v):
    p = dict(v)
    p["r"] = v["bore"] / 2
    p["cup"] = max(v["cup"] / 2, p["r"] + WALL + 7.0)                                     # 器の、内側の半径
    p["high"] = v["high"]
    p["long"] = v["high"] + 14.0                     # 歌口から下の、管の長さ。窓は器の上に出る
    return p


def bird(p):
    """小鳥の形をした器"""
    r, high, w = p["cup"], p["high"], 2.4
    body = Part.makeCylinder(r + w, high)
    head = Part.makeSphere(r * 0.52, vec(-r * 1.15, 0, high * 0.86))
    beak = Part.makeCone(r * 0.20, 0.6, r * 0.5, vec(-r * 1.15 - r * 0.42, 0, high * 0.84), vec(-1, 0, -0.15))
    ring = [vec(r * 0.7, -r * 0.34, high * 0.52), vec(r * 1.9, -r * 0.34, high * 1.02), vec(r * 1.78, -r * 0.34, high * 1.16), vec(r * 0.7, -r * 0.34, high * 0.98)]
    tail = Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, r * 0.68, 0))
    body = Kit.join(body, [head, beak, tail])
    tools = [Part.makeCylinder(r, high * 1.6, vec(0, 0, 2.4))]
    tools.append(Part.makeCylinder(r + 2.8, high, vec(0, 0, high)))                       # ふたの載る所をあける
    for s in (-1, 1):                                # 目
        tools.append(Part.makeSphere(r * 0.075, vec(-r * 1.32, s * r * 0.47, high * 0.95)))
    return Kit.carve(body, tools)


def build(p, step=None):
    cup = bird(p)
    pipe = whistle(p["r"], p["long"])
    o = p["r"] + WALL
    top = BLOCK + p["long"]
    tools = [Part.makeBox(4 * o, 4.0, 7.0, vec(-2 * o, -2.0, top - 7.0)), Part.makeBox(4.0, 4 * o, 7.0, vec(-2.0, -2 * o, top - 7.0))]                  # 水が出入りする切れ目（管の先）
    pipe = Kit.carve(pipe, tools)
    lid = Part.makeCylinder(p["cup"] - 0.3, 4.0).cut(Part.makeCylinder(o + 0.25, 6, vec(0, 0, -1)))
    rim = Part.makeCylinder(p["cup"] + 2.4, 2.0).cut(Part.makeCylinder(o + 0.25, 4, vec(0, 0, -1)))
    lid = Kit.join(rim, [lid.translated(vec(0, 0, 1.9))])
    air = [Part.makeCylinder(2.2, 9, vec((p["cup"] + o) / 2 * math.cos(math.radians(a)), (p["cup"] + o) / 2 * math.sin(math.radians(a)), -1)) for a in (60, 120, 240, 300)]
    lid = Kit.carve(lid, air)
    if p["set"]:
        for q in (pipe, lid):
            q.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
        pipe.translate(vec(0, 0, 2.5 + top))
        lid.translate(vec(0, 0, p["high"] + 2.02))
    else:
        pipe.translate(vec(0, 3 * p["cup"], 0))
        lid.translate(vec(3 * p["cup"], 3 * p["cup"], 0))
    return [("BirdWhistle_Cup", t("小鳥の器", "Bird cup"), cup, COLORS[0]), ("BirdWhistle_Pipe", t("笛", "Whistle"), pipe, COLORS[1]), ("BirdWhistle_Lid", t("笛を支えるふた", "Lid that holds the whistle"), lid, COLORS[2])]


class BirdWhistleDialog(Kit.KitDialog):
    PICTURE = (380, 320)

    def __init__(self, parent=None):
        super(BirdWhistleDialog, self).__init__(t("小鳥の水笛作成", "Water Bird Whistle"), parent)
        self.spin_bore = self.spin(t("管の内側の太さ:", "Bore diameter:"), 11, 8, 18, 0.5)
        self.spin_cup = self.spin(t("器の太さ:", "Cup diameter:"), 42, 30, 80, 1)
        self.spin_high = self.spin(t("器の高さ:", "Cup height:"), 48, 30, 90, 1)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"bore": self.spin_bore.value(), "cup": self.spin_cup.value(), "high": self.spin_high.value(), "set": self.chk_set.isChecked()}

    def status(self):
        p = plan(self.values())
        f = pitch(p["r"], p["long"] * 0.55)
        water = math.pi * p["cup"] ** 2 * (p["high"] - 2.4) * 0.45 / 1000
        lines = ["<b>" + t(f"水は 約 {water:.0f} mL・音の高さの目安 {f:.0f} Hz（{note(f)}）", f"About {water:.0f} mL of water, pitch about {f:.0f} Hz ({note(f)})") + "</b>",
                 t("器の半分くらいまで水を入れ、笛を差して、そっと吹きます。水がゆれて、音がふるえます。", "Fill the cup about halfway, insert the whistle and blow gently. The moving water makes the sound warble."),
                 t("動画のこつ: 水の量を変えると、鳴き声が変わります。庭で吹いて、本物の鳥が返事をするか試してみましょう。", "Video idea: the song changes with the water level. Try it in the garden and see whether real birds answer.")]
        notes = [t("飲み水だけを使い、そのたびに水を捨てて、洗って乾かしてください。中の水を吸い込まないでください。", "Use drinking water only. Empty, wash and dry it every time, and do not suck the water in."),
                 t("息の通り道が糸引きでふさがると鳴りません。0.15 mm くらいの細かい層で、立てて印刷してください。", "It will not sound if stringing blocks the windway. Print upright in fine layers of about 0.15 mm.")]
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        r, h, o = p["cup"] + 2.4, p["high"], p["r"] + WALL
        top = 2.5 + BLOCK + p["long"]
        place, _k = Kit.fit([(-r * 2, 0), (r * 2, top)], width, height)
        gold, blue = (250, 220, 120), (128, 196, 222)
        Kit.polygon(painter, place, Kit.box(-o, 2.5, o, top), blue)
        z = top - BLOCK
        Kit.polygon(painter, place, Kit.box(0, z - 6, o + 0.5, z), (255, 255, 255))
        Kit.polygon(painter, place, [(r * 0.6, h * 0.52), (r * 1.85, h * 1.02), (r * 1.72, h * 1.16), (r * 0.6, h * 0.98)], gold)
        Kit.polygon(painter, place, Kit.box(-r, 0, r, h), gold)
        Kit.polygon(painter, place, Kit.circle(-r * 1.1, h * 0.86, r * 0.5), gold)
        Kit.polygon(painter, place, [(-r * 1.5, h * 0.95), (-r * 2.0, h * 0.80), (-r * 1.5, h * 0.74)], (240, 140, 80))
        Kit.polygon(painter, place, Kit.circle(-r * 1.25, h * 0.95, r * 0.08), (40, 40, 46))
        Kit.polygon(painter, place, Kit.box(-r - 1, h, r + 1, h + 2), (240, 140, 80))
        Kit.polygon(painter, place, [(-r * 0.85, h * 0.45)] + [(-r * 0.85 + 1.7 * r * i / 24, h * 0.45 + 1.2 * math.sin(i)) for i in range(25)] + [(r * 0.85, 4), (-r * 0.85, 4)], (196, 228, 244), None)


class Tool_MakeBirdWhistle:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "bird_whistle.png"), "MenuText": "小鳥の水笛作成",
                "ToolTip": "水を入れて吹くと、小鳥のさえずりのように鳴る水笛を作ります。水の量で鳴き声が変わります"}

    def Activated(self):
        dlg = BirdWhistleDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("小鳥の水笛作成", "Water Bird Whistle"), "BirdWhistle", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeBirdWhistle", Tool_MakeBirdWhistle())

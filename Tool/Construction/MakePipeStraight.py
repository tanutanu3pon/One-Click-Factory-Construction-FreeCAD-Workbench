# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakePipeStraight.py
"""直管。両端を、切ったまま・受口にできる"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PipeKit as Pipe
import Core.PipeTable as Table
from Core.MakeKit import t, vec
from Core.PipeKit import PLAIN, SOCKET


def build(v, step=None):
    one, two = (Pipe.End(v["kind"], v["dn"], v["od"], v["t"], f, v["name"]) for f in (PLAIN, SOCKET if v["socket"] else PLAIN))
    L = v["long"]
    extra = two.deep if v["socket"] else 0.0         # 有効長に、受口の深さを足す
    body = two.body(L + extra)
    shape = Kit.carve(body, [Part.makeCylinder(v["od"] / 2 - v["t"], L + extra + 20, vec(0, 0, -L - extra - 10))] + two.tools())
    shape.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)     # x の向きに寝かせる
    rows, name = [], t("直管", "Straight pipe")
    for i in range(v["count"]):
        rows.append(("Pipe_Straight", f"{name} {Pipe.unit(v['dn'], v['kind'])}", shape.translated(vec((i + 1) * L + extra, 0, v["od"] / 2)), Pipe.color_of(v["kind"])))
    return rows


class StraightDialog(Pipe.PipeDialog):
    PICTURE = (440, 260)
    FITTING = False
    KINDS = list(range(len(Table.KINDS)))

    def __init__(self, parent=None):
        super(StraightDialog, self).__init__(t("直管を作る", "Straight Pipe"), parent)

    def fields(self):
        self.spin_long = self.spin(t("1本の長さ（有効長）:", "Length of one pipe (laying length):"), 5500, 50, 20000, 100)
        self.chk_socket = self.check(t("片方の端を受口にする", "Socket at one end"))
        self.spin_count = self.whole(t("つなぐ本数:", "Number of pipes in a row:"), 1, 1, 50)

    def fill(self):
        self.combo_class.setEnabled(False)
        self.spin_long.setValue(Table.stock(self.kind(), self.dn()))
        self.chk_socket.setChecked(Table.group(self.kind()) in (Table.IRONS, Table.HUME))

    def values(self):
        v = self.base()
        v.update({"long": self.spin_long.value(), "socket": self.chk_socket.isChecked(), "count": self.spin_count.value()})
        return v

    def status(self):
        v = self.values()
        a = Pipe.ring_area(v["od"], v["t"])
        per = Pipe.mass(v["kind"], a * 1000)
        end = Pipe.End(v["kind"], v["dn"], v["od"], v["t"], SOCKET if v["socket"] else PLAIN, v["name"])
        whole = Pipe.mass(v["kind"], a * (v["long"] + end.deep) + end.extra())
        inner = v["od"] - 2 * v["t"]
        self.weight = whole
        lines = ["<b>" + self.heading_line(v) + "</b>", t(f"外径 {v['od']:g}・厚さ {v['t']:g}・内径 {inner:g} mm", f"Outside {v['od']:g}, wall {v['t']:g}, inside {inner:g} mm"),
                 t(f"重さ 約 {per:,.4g} kg/m、1本 約 {whole:,.4g} kg、全部で 約 {whole * v['count']:,.4g} kg", f"About {per:,.4g} kg/m, {whole:,.4g} kg each, {whole * v['count']:,.4g} kg in total"),
                 t(f"全長 {v['long'] * v['count'] / 1000:g} m、中に入る水 {math.pi / 4 * inner ** 2 * v['long'] * v['count'] / 1e6:,.4g} L", f"Total length {v['long'] * v['count'] / 1000:g} m, holds {math.pi / 4 * inner ** 2 * v['long'] * v['count'] / 1e6:,.4g} L of water")]
        notes = [Pipe.table_note()]
        if v["socket"]:
            notes.append(t("受口の形は、めやすです。メーカーや継手の種類で変わります。", "The socket shape is a guide. It varies with the maker and joint type."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        end = Pipe.End(v["kind"], v["dn"], v["od"], v["t"], SOCKET if v["socket"] else PLAIN, v["name"])
        long_, R = v["od"] * 3.2 + end.deep * 1.5, max(v["od"], end.bell) / 2
        place, k = Kit.fit([(-R * 2.9, -R), (long_, R)], width, height, 20)
        tone = Pipe.tone(v["kind"])
        Kit.polygon(painter, place, Kit.circle(-R * 1.8, 0, v["od"] / 2, 48), tone)
        Kit.polygon(painter, place, Kit.circle(-R * 1.8, 0, v["od"] / 2 - v["t"], 48), (255, 255, 255))
        Kit.polygon(painter, place, Pipe.leg(end, long_, (0, 0), 0.0), tone)
        gap = long_ * 0.42
        Kit.polygon(painter, place, [(gap, -R - 9), (gap + R * 0.3, R + 9), (gap + R * 0.3 + 12 / k, R + 9), (gap + 12 / k, -R - 9)], (255, 255, 255), None)     # 途中を省いた印
        Kit.words(painter, place, k, long_ * 0.2, 0, long_ * 0.35, 16 / k, Pipe.unit(v["dn"], v["kind"]))


class Tool_MakePipeStraight:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pipe_straight.png"), "MenuText": "直管を作る",
                "ToolTip": "鋼管・ステンレス管・ダクタイル鋳鉄管・塩ビ管・ポリエチレン管・ヒューム管の直管を、呼び径を選ぶだけで作ります。重さと、中に入る水の量も出します"}

    def Activated(self):
        Pipe.make(t("直管を作る", "Straight Pipe"), "PipeStraight", build, StraightDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakePipeStraight", Tool_MakePipeStraight())

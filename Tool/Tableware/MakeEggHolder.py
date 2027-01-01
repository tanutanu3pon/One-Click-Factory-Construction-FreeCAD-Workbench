# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Tableware/MakeEggHolder.py
"""冷蔵庫の中で卵を受ける台を作る。1段でも、支柱を立てて何段も重ねても使える"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

# 農林水産省の鶏卵の規格の重さ（それぞれの上の限り g）
SIZES = (("S", 52), ("MS", 58), ("M", 64), ("L", 70), ("LL", 76))
LEAST = 40.0            # いちばん軽い卵（SS）の重さ g
PLATE, WALL = 3.0, 2.4
POLE, PIN, BOSS = 4.0, 2.5, 5.5      # 支柱・差し込み・受けの半径


def egg(mass):
    """重さから、卵の太さと長さ（mm）のめやすを出す。比重 1.09、長さは太さの 1.31 倍とする"""
    wide = (mass / 1.09 * 1000 * 6 / (math.pi * 1.31 * 0.98)) ** (1 / 3)
    return wide, wide * 1.31


def plan(v):
    p = dict(v)
    p["egg_w"], p["egg_l"] = egg(v["mass"])
    p["hole"] = min(p["egg_w"] * 0.80, egg(LEAST)[0] * 0.97)                         # 小さい卵も落ちない穴
    p["sink"] = p["egg_l"] / 2 * (1 - math.sqrt(1 - (p["hole"] / p["egg_w"]) ** 2)) * 1.3  # 板より下へ出る長さ（とがった方）
    p["tall"] = max(v["tall"], p["sink"] + PLATE + 3)
    p["pitch"] = p["egg_w"] + v["gap"]
    edge = 6.0 if v["layers"] > 1 else 2.0
    p["wide"], p["deep"] = p["pitch"] * v["cols"] + 2 * edge, p["pitch"] * v["rows"] + 2 * edge
    p["spots"] = [((i - (v["cols"] - 1) / 2) * p["pitch"], (j - (v["rows"] - 1) / 2) * p["pitch"]) for i in range(v["cols"]) for j in range(v["rows"])]
    p["above"] = p["egg_l"] - p["sink"]
    p["pole"] = p["above"] + 6.0                                                      # 上の段の台が、卵に当たらない高さ
    p["whole"] = p["tall"] + (p["tall"] + p["pole"]) * (v["layers"] - 1) + p["above"]
    x, y = p["wide"] / 2 - BOSS - 1.0, p["deep"] / 2 - BOSS - 1.0
    p["corners"] = [(a, b) for a in (-x, x) for b in (-y, y)] if v["layers"] > 1 else []
    return p


def tray(p):
    w, d, h = p["wide"], p["deep"], p["tall"]
    body = Kit.slab(-w / 2, -d / 2, w, d, h, 9.0)
    body = Kit.carve(body, [Kit.slab(-w / 2 + WALL, -d / 2 + WALL, w - 2 * WALL, d - 2 * WALL, h - PLATE, 9.0 - WALL)])
    if p["corners"]:
        body = Kit.join(body, [Part.makeCylinder(BOSS, h - 0.5, vec(x, y, 0)) for x, y in p["corners"]])
    r = p["hole"] / 2
    tools = [Part.makeCylinder(r, PLATE + 4, vec(x, y, h - PLATE - 2)) for x, y in p["spots"]]
    tools += [Part.makeCone(r, r + 1.5, 1.51, vec(x, y, h - 1.5)) for x, y in p["spots"]]      # 殻に当たる角を落とす
    for x, y in p["corners"]:
        tools += [Part.makeCylinder(PIN + 0.15, 8.0, vec(x, y, 0)), Part.makeCylinder(PIN + 0.15, 8.0, vec(x, y, h - 8.0))]
    return Kit.carve(body, tools)


def pole(p):
    return Kit.join(Part.makeCylinder(POLE, p["pole"], vec(0, 0, 0)), [Part.makeCylinder(PIN, p["pole"] + 14.0, vec(0, 0, -7.0))])


def build(p, step=None):
    out, one = [], tray(p)
    if step:
        step(60)
    z = 0.0
    stick = pole(p) if p["corners"] else None
    for i in range(p["layers"]):
        number = f" {i + 1}" if p["layers"] > 1 else ""
        out.append((f"EggHolder_{i + 1}", t("卵入れ", "Egg holder") + number, one.translated(vec(0, 0, z)), (0.93, 0.90, 0.82)))
        if stick is not None and i < p["layers"] - 1:
            for n, (x, y) in enumerate(p["corners"]):
                out.append((f"EggHolder_Pole_{i + 1}_{n + 1}", t("支柱", "Pole") + f" {i * 4 + n + 1}", stick.translated(vec(x, y, z + p["tall"])), (0.62, 0.70, 0.76)))
        z += p["tall"] + p["pole"]
    return out


class EggHolderDialog(Kit.KitDialog):
    def __init__(self, parent=None):
        super(EggHolderDialog, self).__init__(t("卵入れ作成", "Egg Holder"), parent)
        self.combo_size = self.combo(t("いちばん大きい卵:", "Largest egg size:"), [t(f"{n}（{m} g まで）", f"{n} (up to {m} g)") for n, m in SIZES], 3)
        self.spin_cols = self.whole(t("横の数:", "Across:"), 2, 1, 8)
        self.spin_rows = self.whole(t("奥への数:", "Deep:"), 5, 1, 10)
        self.spin_layers = self.whole(t("段の数:", "Layers:"), 1, 1, 4)
        self.spin_gap = self.spin(t("卵と卵のすき間:", "Gap between eggs:"), 4, 1, 20, 1)
        self.spin_tall = self.spin(t("台の高さ:", "Tray height:"), 24, 15, 60, 1)
        self.start()

    def values(self):
        return {"mass": SIZES[self.combo_size.currentIndex()][1], "cols": self.spin_cols.value(), "rows": self.spin_rows.value(), "layers": self.spin_layers.value(),
                "gap": self.spin_gap.value(), "tall": self.spin_tall.value()}

    def status(self):
        p = plan(self.values())
        lines = [t(f"<b>入る数: {len(p['spots']) * p['layers']} 個</b>", f"<b>Holds {len(p['spots']) * p['layers']} eggs</b>"),
                 t(f"大きさ: 幅 {p['wide']:.0f} × 奥行 {p['deep']:.0f} × 高さ {p['whole']:.0f} mm（卵を入れたとき）", f"Size: {p['wide']:.0f} wide x {p['deep']:.0f} deep x {p['whole']:.0f} mm high (with eggs)"),
                 t(f"卵の大きさのめやす: 太さ {p['egg_w']:.0f} × 長さ {p['egg_l']:.0f} mm（重さから計算）", f"Assumed egg: {p['egg_w']:.0f} x {p['egg_l']:.0f} mm (from the weight)"),
                 t("とがった方を下にして入れます。穴は、小さい卵でも落ちない大きさです。", "Put the pointed end down. The holes also hold smaller eggs."),
                 t("印刷は、台を裏返して板を下にすると、サポートがいりません。", "Print the tray upside down, plate on the bed. No supports needed.")]
        notes = []
        if p["tall"] > self.spin_tall.value() + 0.01:
            notes.append(t(f"卵が下に当たらないように、台の高さを {p['tall']:.0f} mm にします。", f"The tray is raised to {p['tall']:.0f} mm so that the eggs do not touch the shelf."))
        if max(p["wide"], p["deep"]) > 220:
            notes.append(t("1辺が 220 mm を超えます。プリンターに入る大きさか確かめてください。", "One side is over 220 mm. Check that it fits your printer."))
        if p["layers"] > 1:
            notes.append(t("支柱は、台の四すみの穴に差し込みます。重ねたまま持ち運ばないでください。", "Push the poles into the corner holes. Do not carry it while stacked."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        w = p["wide"] / 2
        place, _k = Kit.fit([(-w, 0), (w, p["whole"])], width, height)
        z = 0.0
        for i in range(p["layers"]):
            for c in range(p["cols"]):
                x = (c - (p["cols"] - 1) / 2) * p["pitch"]
                mid = z + p["tall"] - p["sink"] + p["egg_l"] / 2
                ring = [(x + p["egg_w"] / 2 * math.cos(a / 24 * math.pi), mid + p["egg_l"] / 2 * math.sin(a / 24 * math.pi)) for a in range(48)]
                Kit.polygon(painter, place, ring, (238, 205, 170))
            Kit.polygon(painter, place, [(-w, z), (w, z), (w, z + p["tall"]), (-w, z + p["tall"])], (205, 215, 222))
            if i < p["layers"] - 1:
                for x in {c[0] for c in p["corners"]}:
                    a, b = z + p["tall"], z + p["tall"] + p["pole"]
                    Kit.polygon(painter, place, [(x - POLE, a), (x + POLE, a), (x + POLE, b), (x - POLE, b)], (120, 140, 155))
            z += p["tall"] + p["pole"]


class Tool_MakeEggHolder:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "egg_holder.png"), "MenuText": "卵入れ作成", "ToolTip": "冷蔵庫の中で卵が転がらないように受ける台を作ります。卵の大きさと並べる数を選べ、段重ねもできます"}

    def Activated(self):
        dlg = EggHolderDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("卵入れ作成", "Egg Holder"), "EggHolder", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeEggHolder", Tool_MakeEggHolder())

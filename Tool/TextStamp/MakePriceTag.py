# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/TextStamp/MakePriceTag.py
"""値札立てを作る。文字が盛り上がった型と、数字のこまを差し替えて値段を変えられる型"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.96, 0.95, 0.90), (0.16, 0.18, 0.22), (0.82, 0.22, 0.18), (0.30, 0.34, 0.40))
RAISED, TILES = range(2)
FOOT = 14.0                                          # 台の高さ
SINK = 11.0                                          # 板を差し込む深さ
RISE = 0.8                                           # 文字の盛り上がり
THIN, LIP, UNDER = 1.2, 1.2, 1.2                     # こまの薄い縁・押さえの厚さと、押さえの出っぱり


def with_tax(price, rate, cents=False):
    """税込みの値段。1円（cents なら 0.01）未満は切り捨て。誤差が出ないように整数で計算する"""
    small = round(price * 100) * (1000 + round(rate * 10)) // 1000
    return small / 100 if cents else small // 100


def written(price, cents):
    return f"{price:,.2f}" if cents else f"{int(price):,}"


def tile_width(ch, high):
    return high * (0.34 if ch in ",." else 1.0 if ord(ch) > 255 else 0.66)


def plan(v):
    p = dict(v)
    p["thick"] = 3.0 if v["kind"] == RAISED else 2.0
    number = written(with_tax(v["price"], v["rate"], v["cents"]) if v["tax"] else v["price"], v["cents"])
    p["text"] = v["unit"] + number if v["front"] else number + v["unit"]
    w, h, edge = v["wide"], v["high"], 5.0
    p["edge"] = edge
    rows = h - 2 * edge
    small = bool(v["small"].strip())
    p["name_h"] = rows * 0.28 if v["name"].strip() else 0.0
    p["small_h"] = rows * 0.15 if small else 0.0
    gaps = 3.0 * (bool(p["name_h"]) + small)
    p["price_h"] = rows - p["name_h"] - p["small_h"] - gaps
    p["small_y"] = edge + p["small_h"] / 2           # 板の下から測った、文字のまん中
    p["price_y"] = edge + p["small_h"] + 3.0 * small + p["price_h"] / 2
    p["name_y"] = h - edge - p["name_h"] / 2
    p["tile"] = p["price_h"] - 2 * (UNDER + 2.0)     # こまの、数字の面の高さ
    p["sizes"] = [(ch, tile_width(ch, p["tile"])) for ch in p["text"]]
    p["used"] = sum(x + 0.15 for _ch, x in p["sizes"])
    p["rail"] = w - 2 * edge
    lean = math.radians(v["lean"])
    p["a"] = lean
    p["slot"] = v["deep"] * 0.32                     # 台の前から、溝まで
    wp, wf = w * (h + SINK) * p["thick"], w * v["deep"] * FOOT
    p["heavy"] = (wp * (p["slot"] + math.sin(lean) * (h - SINK) / 2) + wf * v["deep"] / 2) / (wp + wf)               # 重心の、前からの位置
    return p


def lean_back(shape, p):
    """寝かせて作った板を、台の溝に立てた形にする"""
    shape.translate(vec(0, SINK, 0))
    shape.rotate(vec(0, 0, 0), vec(1, 0, 0), 90 - p["lean"])
    shape.translate(vec(0, p["slot"], FOOT - SINK * math.cos(p["a"])))
    return shape


def words(text, wide, high, x, y, z, rise=RISE):
    """文字の立体を1つにまとめ、まん中を (x, y) に置く"""
    solids = [k.translated(vec(x, y, z)) for k in Kit.text_solids(text, wide, high, rise)]
    return Part.makeCompound(solids) if solids else None


def tile(ch, wide, p):
    """数字のこま。(板, 文字)。左下が原点"""
    h = p["tile"]
    body = Kit.join(Part.makeBox(wide, h + 2 * UNDER, THIN), [Part.makeBox(wide, h, THIN + LIP + 0.2, vec(0, UNDER, 0))])
    top = THIN + LIP + 0.2
    if ch in ",.":
        mark = Kit.plate([(wide * 0.30, UNDER + h * 0.22), (wide * 0.62, UNDER + h * 0.22), (wide * 0.62, UNDER + h * 0.10), (wide * 0.40, UNDER - 0.2), (wide * 0.26, UNDER - 0.2), (wide * 0.42, UNDER + h * 0.08), (wide * 0.30, UNDER + h * 0.08)] if ch == "," else Kit.box(wide * 0.3, UNDER + h * 0.06, wide * 0.7, UNDER + h * 0.22), RISE, top)
        if ch == ",":
            mark = mark.common(Part.makeBox(wide, h, 5, vec(0, UNDER, top - 1)))
        return body, mark
    return body, words(ch, wide * 0.82, h * 0.84, wide / 2, UNDER + h / 2, top)


def rail(p):
    """こまを差し込むレール。左が止まり、右から入れる。z は板の表面から"""
    x0, y0, long = -p["rail"] / 2, p["price_y"] - p["price_h"] / 2, p["rail"]
    play = p["play"]
    wall = 2.0 - play / 2
    parts, deep = [], THIN + play                    # 薄い縁の入る深さ
    for s in (0, 1):
        y = y0 if s == 0 else y0 + p["price_h"] - wall
        lip = y0 if s == 0 else y0 + p["price_h"] - wall - UNDER
        parts += [Part.makeBox(long, wall, deep + LIP + 0.2, vec(x0, y, -0.2)), Part.makeBox(long, wall + UNDER, LIP, vec(x0, lip, deep))]
    parts.append(Part.makeBox(2.0, p["price_h"], deep + LIP + 0.2, vec(x0 - 1.0, y0, -0.2)))
    return Kit.join(parts[0], parts[1:])


def build(p, step=None):
    w, h, T = p["wide"], p["high"], p["thick"]
    board = Kit.slab(-w / 2, -SINK, w, h + SINK, T, 3.0)
    ink, red, tiles, marks = [], [], [], []
    if p["name_h"]:
        ink.append(words(p["name"], w - 2 * p["edge"], p["name_h"], 0, p["name_y"], T))
    if p["small_h"]:
        ink.append(words(p["small"], w - 2 * p["edge"], p["small_h"], 0, p["small_y"], T))
    if step:
        step(30)
    if p["kind"] == RAISED:
        red.append(words(p["text"], w - 2 * p["edge"], p["price_h"], 0, p["price_y"], T))
    else:
        board = Kit.join(board, [rail(p).translated(vec(0, 0, T))])
        x = -p["rail"] / 2 + 1.2
        y = p["price_y"] - p["tile"] / 2 - UNDER
        for ch, size in p["sizes"]:
            a, b = tile(ch, size, p)
            tiles.append(a.translated(vec(x, y, T + p["play"] / 2)))
            marks.append(b.translated(vec(x, y, T + p["play"] / 2)))
            x += size + 0.15
    if step:
        step(60)
    foot = Kit.slab(-w / 2, 0, w, p["deep"], FOOT, 4)
    gap = Part.makeBox(w + 2, h + SINK + 5, T + p["play"], vec(-w / 2 - 1, -SINK, -p["play"] / 2))
    foot = Kit.carve(foot, [lean_back(gap, p)])
    groups = [("PriceTag_Board", t("値札の板", "Price board"), [board], COLORS[0]), ("PriceTag_Text", t("商品名と小さな字", "Product name and small text"), [k for k in ink if k], COLORS[1]), ("PriceTag_Price", t("値段", "Price"), [k for k in red if k], COLORS[2]),
              ("PriceTag_Tiles", t("数字のこま", "Number tiles"), tiles, (1.0, 1.0, 1.0)), ("PriceTag_Digits", t("こまの数字", "Tile numbers"), marks, COLORS[2])]
    out = []
    for name, label, shapes, color in groups:
        if shapes:
            whole = shapes[0] if len(shapes) == 1 else Part.makeCompound(shapes)
            out.append((name, label, lean_back(whole, p) if p["set"] else whole, color))
    if not p["set"]:
        foot.translate(vec(0, -SINK - p["deep"] - 8, 0))
    out.append(("PriceTag_Foot", t("台", "Base"), foot, COLORS[3]))
    if p["kind"] == TILES and p["spare"]:
        y = -p["tile"] - 2 * UNDER - 10 - (0 if p["set"] else SINK + p["deep"] + 8)
        plates, texts = [], []
        for _n in range(p["spare"]):
            x = -w / 2
            for ch in "0123456789":
                size = tile_width(ch, p["tile"])
                a, b = tile(ch, size, p)
                plates.append(a.translated(vec(x, y, 0)))
                texts.append(b.translated(vec(x, y, 0)))
                x += size + 3
            y -= p["tile"] + 2 * UNDER + 4
        out += [("PriceTag_Spare", t("予備のこま", "Spare tiles"), Part.makeCompound(plates), (1.0, 1.0, 1.0)), ("PriceTag_SpareDigits", t("予備のこまの数字", "Spare tile numbers"), Part.makeCompound(texts), COLORS[2])]
    return out


class PriceTagDialog(Kit.KitDialog):
    PICTURE = (460, 330)

    def __init__(self, parent=None):
        super(PriceTagDialog, self).__init__(t("値札立て作成", "Price Tag Stand"), parent)
        self.combo_kind = self.combo(t("型:", "Type:"), [t("値段の文字が盛り上がった型", "Raised price"), t("数字のこまを差し替える型", "Changeable number tiles")], 1)
        self.edit_name = self.line(t("商品名（空けてもよい）:", "Product name (optional):"), "", t("手作りクッキー", "Homemade Cookies"), 24)
        self.spin_price = self.spin(t("値段:", "Price:"), float(t("1280", "12.50")), 0, 9999999, 10, "", 2)
        self.chk_cents = self.check(t("小数点より下も書く（ドル・ユーロなど）", "Write two decimals (dollars, euros)"), t("円", "$") == "$")
        self.edit_unit = self.line(t("単位:", "Unit:"), "", t("円", "$"), 4)
        self.chk_front = self.check(t("単位を、数字の前に書く（¥や$のとき）", "Put the unit before the number (for ¥ or $)"), t("円", "$") == "$")
        self.chk_tax = self.check(t("入れた値段は税抜き。消費税を足して表示する", "The price is before tax: add tax to it"))
        self.spin_rate = self.spin(t("税率:", "Tax rate:"), 10, 0, 30, 1, " %", 1)
        self.edit_small = self.line(t("小さな字（空けてもよい）:", "Small text (optional):"), "", t("税込", "tax included"), 30)
        self.spin_wide = self.spin(t("値札の幅:", "Tag width:"), 110, 50, 250, 5)
        self.spin_high = self.spin(t("値札の高さ:", "Tag height:"), 62, 30, 180, 2)
        self.spin_lean = self.spin(t("うしろへ傾ける角度:", "Lean back:"), 15, 0, 35, 1, "°", 0)
        self.spin_deep = self.spin(t("台の奥行き:", "Base depth:"), 40, 25, 120, 1)
        self.spin_play = self.spin(t("差し込みのすき間:", "Fit clearance:"), 0.3, 0.1, 0.8, 0.05, decimals=2)
        self.spin_spare = self.whole(t("予備のこま（0～9 を何組）:", "Spare tiles (sets of 0 to 9):"), 1, 0, 5)
        self.chk_set = self.check(t("組み立てた形で置く（外すと、印刷できるように並べる）", "Show assembled (off = laid out for printing)"), True)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "name": self.edit_name.text(), "price": self.spin_price.value(), "cents": self.chk_cents.isChecked(), "unit": self.edit_unit.text().strip(), "front": self.chk_front.isChecked(), "tax": self.chk_tax.isChecked(), "rate": self.spin_rate.value(),
                "small": self.edit_small.text(), "wide": self.spin_wide.value(), "high": self.spin_high.value(), "lean": self.spin_lean.value(), "deep": self.spin_deep.value(), "play": self.spin_play.value(), "spare": self.spin_spare.value(), "set": self.chk_set.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        tiles = v["kind"] == TILES
        self.spin_spare.setEnabled(tiles)
        self.spin_rate.setEnabled(v["tax"])
        lines = ["<b>" + t(f"表示: {p['text']}", f"Shows: {p['text']}") + "</b>"]
        if v["tax"]:
            lines.append(t(f"{written(v['price'], v['cents'])} に {v['rate']:g}% を足しました（端数は切り捨て）。", f"{written(v['price'], v['cents'])} plus {v['rate']:g}% (fractions dropped)."))
        if tiles:
            lines.append(t("こまはレールの右から差し込みます。値段が変わったら、数字だけ入れ替えます。", "Slide the tiles in from the right. When the price changes, swap only the numbers."))
        lines.append(t("板と文字は寝かせて印刷します。文字の高さで色を変えると、くっきりした2色になります。", "Print the board flat. Change the color at the height of the letters for a clear two-color tag."))
        notes, good = [], True
        if tiles and p["used"] > p["rail"] - 1.5:
            notes.append(t(f"数字が入りきりません。幅をあと {p['used'] - p['rail'] + 2:.0f} mm 広げるか、高さを低くしてください。", f"The numbers do not fit. Make the tag {p['used'] - p['rail'] + 2:.0f} mm wider, or lower."))
            good = False
        if p["price_h"] < 8 or (tiles and p["tile"] < 8):
            notes.append(t("値段の文字が小さすぎます。値札を高くするか、商品名か小さな字を空けてください。", "The price is too small. Make the tag higher, or leave out the name or the small text."))
            good = False
        if 0 < p["small_h"] < 3.5:
            notes.append(t("小さな字がつぶれるかもしれません。", "The small text may not print clearly."))
        if p["heavy"] > 0.85 * v["deep"]:
            notes.append(t("うしろへ倒れやすい形です。台の奥行きを増やすか、傾きを減らしてください。", "It may tip over backwards. Make the base deeper or lean it less."))
            good = good and p["heavy"] < v["deep"]
        if max(v["wide"], v["high"] + SINK) > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        notes.append(t("日本では、お客さんに見せる値段は、税込みで書く決まりです（免税事業者を除く）。", "In Japan, prices shown to consumers must include tax (tax-exempt businesses excepted)."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        w, h = p["wide"], p["high"]
        place, k = Kit.fit([(-w / 2, -FOOT), (w / 2, h)], width, height)
        Kit.polygon(painter, place, Kit.box(-w / 2, 0, w / 2, h), (250, 248, 238))
        Kit.polygon(painter, place, Kit.box(-w / 2 - 2, -FOOT, w / 2 + 2, 0), (110, 120, 136))
        long = w - 2 * p["edge"]
        if p["name_h"]:
            Kit.words(painter, place, k, 0, p["name_y"], long, p["name_h"], p["name"], (40, 46, 56))
        if p["small_h"]:
            Kit.words(painter, place, k, 0, p["small_y"], long, p["small_h"], p["small"], (40, 46, 56))
        if p["kind"] == RAISED:
            Kit.words(painter, place, k, 0, p["price_y"], long, p["price_h"], p["text"], (204, 52, 44))
            return
        y0, y1 = p["price_y"] - p["price_h"] / 2, p["price_y"] + p["price_h"] / 2
        Kit.polygon(painter, place, Kit.box(-long / 2, y0, long / 2, y1), (226, 224, 214))
        x = -long / 2 + 1.2
        for ch, size in p["sizes"]:
            Kit.polygon(painter, place, Kit.box(x, p["price_y"] - p["tile"] / 2, x + size, p["price_y"] + p["tile"] / 2), (255, 255, 255))
            Kit.words(painter, place, k, x + size / 2, p["price_y"], size * 0.9, p["tile"] * 0.9, ch, (204, 52, 44))
            x += size + 0.15


class Tool_MakePriceTag:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "price_tag.png"), "MenuText": "値札立て作成",
                "ToolTip": "お店や販売会で使う値札立てを作ります。文字が盛り上がった型と、数字のこまを差し替えて値段を変えられる型があります。税抜きの値段から、税込みの値段も計算できます"}

    def Activated(self):
        dlg = PriceTagDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("値札立て作成", "Price Tag Stand"), "PriceTag", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakePriceTag", Tool_MakePriceTag())

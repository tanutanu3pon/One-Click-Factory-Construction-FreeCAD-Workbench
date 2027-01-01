# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/TextStamp/MakeBusinessCard.py
"""立体の名刺を作る。文字とQRコードが盛り上がる"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Tool.TextStamp.MakeQRCode import make_code_solids, make_qr

COLORS = ((0.97, 0.97, 0.95), (0.13, 0.15, 0.20), (0.16, 0.42, 0.62))
SIZES = ((91.0, 55.0), (85.0, 55.0), (88.9, 50.8))   # 日本・ヨーロッパ・アメリカ
NONE, URL, CONTACT = range(3)
EDGE = 5.0


def contact(v):
    """スマホの連絡先に登録できる文字列（MECARD）"""
    def _safe(text):
        return "".join("\\" + c if c in '\\;:,"' else c for c in text.strip())
    rows = [("N", v["name"]), ("ORG", v["company"]), ("TEL", v["tel"]), ("EMAIL", v["mail"]), ("URL", v["url"])]
    return "MECARD:" + "".join(f"{k}:{_safe(x)};" for k, x in rows if x.strip()) + ";"


def plan(v):
    """文字の行ごとの位置を決める。行は (文字, 高さ, 左下の y, 色の番号)"""
    p = dict(v)
    w, h = v["wide"], v["high"]
    p["matrix"], p["fail"] = None, ""
    if v["code"] != NONE:
        text = v["url"].strip() if v["code"] == URL else contact(v)
        if not text or (v["code"] == CONTACT and not v["name"].strip()):
            p["fail"] = "empty"
        else:
            try:
                p["matrix"] = make_qr(text, "L")[0]
            except ValueError:
                p["fail"] = "long"
    side = 0.0
    if p["matrix"]:
        n = len(p["matrix"])
        side = min(v["code_size"], h - 2 * EDGE, w * 0.55)
        p["module"] = side / n
        p["code_x"], p["code_y"] = w / 2 - EDGE - side, -side / 2
    p["side"] = side
    p["left"] = -w / 2 + EDGE
    p["text_w"] = w - 2 * EDGE - (side + 4.0 if side else 0.0)
    top = [(v["company"], 1.0, 2), (v["role"], 0.8, 1)]
    mid = [(v["name"], 1.9, 1), (v["kana"], 0.75, 1)]
    low = [(v["tel"], 0.8, 1), (v["mail"], 0.8, 1), (v["url"] if v["show_url"] else "", 0.8, 1), (v["address"], 0.8, 1)]
    groups = [[r for r in g if r[0].strip()] for g in (top, mid, low)]
    groups = [g for g in groups if g]
    units = sum(r[1] for g in groups for r in g) + sum(0.38 * (len(g) - 1) for g in groups) + 0.9 * (len(groups) - 1)
    p["unit"] = min((h - 2 * EDGE) / units, h * 0.095) if groups else 0.0                 # 高さ 1.0 にあたる mm
    rows, y = [], h / 2 - EDGE
    room = (h - 2 * EDGE) - units * p["unit"]
    for i, g in enumerate(groups):
        for k, (text, size, color) in enumerate(g):
            y -= size * p["unit"]
            rows.append((text, size * p["unit"], y, color))
            y -= 0.38 * p["unit"] if k < len(g) - 1 else 0.0
        y -= 0.9 * p["unit"] + (room / (len(groups) - 1) if len(groups) > 1 else 0.0)
    p["rows"] = rows
    return p


def build(p, step=None):
    w, h, T = p["wide"], p["high"], p["thick"]
    out = [("BusinessCard_Board", t("名刺の板", "Card"), Kit.slab(-w / 2, -h / 2, w, h, T, p["round"]), COLORS[0])]
    ink = {1: [], 2: []}
    for n, (text, high, y, color) in enumerate(p["rows"]):
        solids = Kit.text_solids(text, p["text_w"], high, p["rise"])
        if solids:
            x0 = min(k.BoundBox.XMin for k in solids)
            ink[color] += [k.translated(vec(p["left"] - x0, y + high / 2, T)) for k in solids]                        # 左をそろえる
        if step:
            step(10 + 60 * (n + 1) // len(p["rows"]))
    if p["frame"]:
        a, b = 1.6, 2.4
        ink[2].append(Kit.slab(-w / 2 + a, -h / 2 + a, w - 2 * a, h - 2 * a, p["rise"], max(p["round"] - a, 0.6)).cut(Kit.slab(-w / 2 + b, -h / 2 + b, w - 2 * b, h - 2 * b, p["rise"] + 2, max(p["round"] - b, 0.4)).translated(vec(0, 0, -1))).translated(vec(0, 0, T)))
    for color, name, label in ((1, "BusinessCard_Text", t("文字", "Text")), (2, "BusinessCard_Accent", t("会社名と枠", "Company name and frame"))):
        if ink[color]:
            out.append((name, label, Part.makeCompound(ink[color]), COLORS[color]))
    if p["matrix"]:
        code = Part.makeCompound(make_code_solids(p["matrix"], p["module"], 0.0, p["rise"]))
        out.append(("BusinessCard_Code", t("QRコード", "QR code"), code.translated(vec(p["code_x"], p["code_y"], T)), COLORS[1]))
    return out


class BusinessCardDialog(Kit.KitDialog):
    PICTURE = (460, 290)

    def __init__(self, parent=None):
        super(BusinessCardDialog, self).__init__(t("名刺作成", "3D Business Card"), parent)
        self.combo_size = self.combo(t("大きさ:", "Size:"), [t("日本 91 × 55 mm", "Japan 91 x 55 mm"), t("ヨーロッパ 85 × 55 mm", "Europe 85 x 55 mm"), t("アメリカ 88.9 × 50.8 mm", "USA 88.9 x 50.8 mm")])
        self.edit_company = self.line(t("会社・屋号:", "Company:"), "", t("山田商店", "Yamada Shop"), 40)
        self.edit_role = self.line(t("肩書:", "Job title:"), "", t("代表", "Owner"), 40)
        self.edit_name = self.line(t("名前:", "Name:"), "", t("山田 太郎", "Taro Yamada"), 30)
        self.edit_kana = self.line(t("ふりがな・ローマ字:", "Reading of the name:"), "", "TARO YAMADA", 40)
        self.edit_tel = self.line(t("電話:", "Phone:"), "03-0000-0000", "", 30)
        self.edit_mail = self.line(t("メール:", "E-mail:"), "name@example.com", "", 60)
        self.edit_url = self.line(t("ホームページ:", "Website:"), "https://example.com", "https://example.com", 120)
        self.chk_url = self.check(t("ホームページの住所を、文字でも入れる", "Also write the website address as text"))
        self.edit_address = self.line(t("住所:", "Address:"), "", "", 60)
        self.combo_code = self.combo(t("QRコード:", "QR code:"), [t("入れない", "None"), t("ホームページを開く", "Open the website"), t("連絡先を登録する", "Save the contact")], URL)
        self.spin_code = self.spin(t("QRコードの大きさ:", "QR code size:"), 28, 15, 45, 1)
        self.spin_thick = self.spin(t("板の厚さ:", "Board thickness:"), 1.2, 0.6, 4, 0.2)
        self.spin_rise = self.spin(t("文字の盛り上がり:", "Letter height above the board:"), 0.6, 0.2, 2, 0.1)
        self.spin_round = self.spin(t("角の丸み:", "Corner radius:"), 3, 0.5, 15, 0.5)
        self.chk_frame = self.check(t("まわりに細い枠を付ける", "Add a thin frame"))
        self.start()

    def values(self):
        wide, high = SIZES[self.combo_size.currentIndex()]
        return {"wide": wide, "high": high, "company": self.edit_company.text(), "role": self.edit_role.text(), "name": self.edit_name.text(), "kana": self.edit_kana.text(), "tel": self.edit_tel.text(), "mail": self.edit_mail.text(), "url": self.edit_url.text(),
                "show_url": self.chk_url.isChecked(), "address": self.edit_address.text(), "code": self.combo_code.currentIndex(), "code_size": self.spin_code.value(), "thick": self.spin_thick.value(), "rise": self.spin_rise.value(), "round": self.spin_round.value(),
                "frame": self.chk_frame.isChecked()}

    def status(self):
        v = self.values()
        self.spin_code.setEnabled(v["code"] != NONE)
        p = plan(v)
        lines = ["<b>" + t(f"{v['wide']:g} × {v['high']:g} mm・厚さ {v['thick'] + v['rise']:.1f} mm", f"{v['wide']:g} x {v['high']:g} mm, {v['thick'] + v['rise']:.1f} mm thick") + "</b>",
                 t(f"高さ {v['thick']:.1f} mm の所でフィラメントの色を変えると、2色の名刺になります。", f"Change the filament color at {v['thick']:.1f} mm for a two-color card.")]
        notes, good = [], True
        if p["matrix"]:
            lines.append(t(f"QRコードの1マス {p['module']:.2f} mm", f"QR module {p['module']:.2f} mm"))
            if p["module"] < 0.8:
                notes.append(t("QRコードのマスが細かく、読めないことがあります。大きくするか、中身を短くしてください（0.8 mm 以上が目安）。", "The QR code is very fine and may not scan. Make it larger or shorten its contents (0.8 mm or more is a good guide)."))
            notes.append(t("QRコードは、白い板に黒い文字のように、板を明るく、文字を暗くしてください。配る前に、スマホで読めるか確かめます。", "For the QR code, use a light board and dark letters. Check that a phone can read it before handing it out."))
        elif p["fail"] == "empty":
            notes.append(t("QRコードの中身がありません。ホームページか名前を入れてください。", "The QR code has no contents. Enter the website or the name."))
            good = False
        elif p["fail"] == "long":
            notes.append(t("QRコードに入れる中身が長すぎます。", "The QR code contents are too long."))
            good = False
        if not p["rows"] and not p["matrix"]:
            notes.append(t("文字を入れてください。", "Enter some text."))
            good = False
        small = [high for text, high, _y, _c in p["rows"] if min(high, 1.5 * p["text_w"] / max(len(text), 1)) < 2.4]
        if small:
            notes.append(t("小さな字が、つぶれるかもしれません。行を減らすか、短くするか、細いノズル（0.2 mm）を使ってください。", "Some letters are very small. Use fewer or shorter lines, or a fine 0.2 mm nozzle."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        w, h = p["wide"], p["high"]
        place, k = Kit.fit([(-w / 2, -h / 2), (w / 2, h / 2)], width, height)
        Kit.polygon(painter, place, Kit.box(-w / 2, -h / 2, w / 2, h / 2), (250, 250, 246))
        ink = {1: (34, 38, 50), 2: (40, 106, 158)}
        if p["frame"]:
            Kit.polygon(painter, place, Kit.box(-w / 2 + 2, -h / 2 + 2, w / 2 - 2, h / 2 - 2), None, ink[2])
        for text, high, y, color in p["rows"]:
            Kit.words(painter, place, k, p["left"], y + high / 2, p["text_w"], high, text, ink[color], left=True)
        if p["matrix"]:
            n, m = len(p["matrix"]), p["module"]
            for j, row in enumerate(p["matrix"]):
                for i, dark in enumerate(row):
                    if dark:
                        x, y = p["code_x"] + i * m, p["code_y"] + (n - 1 - j) * m
                        Kit.polygon(painter, place, Kit.box(x, y, x + m, y + m), ink[1], None)


class Tool_MakeBusinessCard:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "business_card.png"), "MenuText": "名刺作成",
                "ToolTip": "文字が盛り上がった、立体の名刺を作ります。ホームページを開くQRコードや、連絡先を登録できるQRコードも入れられます"}

    def Activated(self):
        dlg = BusinessCardDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("名刺作成", "3D Business Card"), "BusinessCard", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeBusinessCard", Tool_MakeBusinessCard())

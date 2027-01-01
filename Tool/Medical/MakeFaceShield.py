# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakeFaceShield.py
"""透明なシートを留めて使う、フェイスシールドの枠を作る

シートは、2穴パンチ（間隔 80 mm）で穴をあけた A4 の透明シートを、横長にして使う。
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLORS = ((0.30, 0.62, 0.80), (0.80, 0.90, 0.96))
PITCH = 80.0                                         # 2穴パンチの穴の間隔
BAND = 2.4                                           # 帯の厚さ
PINS = (-1.5 * PITCH, -0.5 * PITCH, 0.5 * PITCH, 1.5 * PITCH)


def plan(v):
    p = dict(v)
    k = v["head"] / (math.pi * (3 * (77 + 97) - math.sqrt((3 * 77 + 97) * (77 + 3 * 97))))                             # 頭囲から、頭の横と前後の大きさを決める
    p["a"], p["b"] = 77 * k, 97 * k
    return p


def inner(p):
    """額に当たる帯の中心の線。左のこめかみの後ろから、前を通って右へ"""
    a, b = p["a"] + BAND / 2, p["b"] + BAND / 2
    front = [(a * math.cos(math.radians(q)), b * math.sin(math.radians(q))) for q in range(0, 181, 5)]
    return [(a - 3, -p["back"]), (a, -p["back"] * 0.5)] + front + [(-a, -p["back"] * 0.5), (-a + 3, -p["back"])]


def outer(p):
    """シートを留める帯の中心の線"""
    a, b = p["a"] + BAND / 2 + 9, p["b"] + BAND / 2 + p["gap"]
    low = -p["back"] * 0.5
    front = [(a * math.cos(math.radians(q)), b * math.sin(math.radians(q))) for q in range(0, 181, 5)]
    return [(p["a"] + BAND / 2, low)] + front + [(-p["a"] - BAND / 2, low)]


def along(line, at):
    """線のまん中から at だけ進んだ所の (x, y, 向きの角度)"""
    total = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
    left = total / 2 + at
    for a, b in zip(line, line[1:]):
        size = math.dist(a, b)
        if left <= size:
            f = left / size
            return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, math.atan2(b[1] - a[1], b[0] - a[0])
        left -= size
    return line[-1][0], line[-1][1], 0.0


def build(p, step=None):
    high, line, edge = p["high"], inner(p), outer(p)
    parts = [Kit.plate(Kit.ribbon(edge, BAND), high)]
    parts += [Part.makeCylinder(3.6, high, vec(x, y, 0)) for x, y in (line[0], line[-1])]                                   # ゴムひもを掛ける、両端のふくらみ
    for at in PINS:
        x, y, a = along(edge, at)
        d = vec(math.sin(a), -math.cos(a), 0)                                           # 外向き
        parts.append(Part.makeCylinder(2.6, BAND / 2 + 2.6, vec(x, y, high / 2), d))
        far = BAND / 2 + 2.5
        parts.append(Part.makeCone(3.0, 2.0, 2.2, vec(x + d.x * far, y + d.y * far, high / 2), d))                      # 先を少し太くして、シートを抜けにくくする
    body = Kit.join(Kit.plate(Kit.ribbon(line, BAND), high), parts)
    out = [("FaceShield_Frame", t("枠", "Frame"), body, COLORS[0])]
    if p["sheet"]:                                   # 大きさを見るためのシート（印刷しない）
        count, row = 60, []
        for i in range(count + 1):
            x, y, a = along(edge, -148 + 296 * i / count)
            row.append((x + math.sin(a) * (BAND / 2 + 0.6), y - math.cos(a) * (BAND / 2 + 0.6)))
        film = Kit.plate(Kit.ribbon([q for q, r in zip(row, row[1:] + [None]) if r is None or math.dist(q, r) > 0.5], 0.4), 210, high / 2 + 8 - 210)
        out.append(("FaceShield_Sheet", t("シート（見本・印刷しない）", "Sheet (for reference, do not print)"), film, COLORS[1], 70))
    return out


class FaceShieldDialog(Kit.KitDialog):
    PICTURE = (380, 320)

    def __init__(self, parent=None):
        super(FaceShieldDialog, self).__init__(t("フェイスシールドの枠作成", "Face Shield Frame"), parent)
        self.spin_head = self.spin(t("頭のまわりの長さ:", "Head circumference:"), 560, 460, 640, 5)
        self.spin_gap = self.spin(t("額とシートの間:", "Gap between forehead and sheet:"), 32, 20, 60, 1)
        self.spin_back = self.spin(t("こめかみから後ろへ伸ばす長さ:", "Length behind the temples:"), 40, 15, 70, 5)
        self.spin_high = self.spin(t("帯の高さ:", "Band height:"), 12, 8, 30, 1)
        self.chk_sheet = self.check(t("シートの見本も置く（印刷しない）", "Show the sheet too (do not print)"))
        self.start()

    def values(self):
        return {"head": self.spin_head.value(), "gap": self.spin_gap.value(), "back": self.spin_back.value(), "high": self.spin_high.value(), "sheet": self.chk_sheet.isChecked()}

    def status(self):
        v = self.values()
        p = plan(v)
        edge = outer(p)
        wide, deep = 2 * max(x for x, _y in edge) + BAND, max(y for _x, y in edge) + BAND / 2 + 5 + v["back"] + 4
        lines = ["<b>" + t(f"大きさ {wide:.0f} × {deep:.0f} × {v['high']:.0f} mm", f"Size {wide:.0f} x {deep:.0f} x {v['high']:.0f} mm") + "</b>",
                 t("A4 の透明シートを横長に置き、上のふちに、2穴パンチ（間隔 80 mm）で4つの穴をあけます。まん中から左右に 40 mm と 120 mm の所です。", "Use a clear A4 sheet in landscape. Punch four holes along the top edge with a two-hole punch (80 mm apart), at 40 mm and 120 mm on each side of the center."),
                 t("両端のふくらみに、輪ゴムか平ゴムを掛けて、頭のうしろで留めます。額の所には、すき間テープなどを貼ります。", "Loop elastic over the two rounded ends behind the head, and stick foam tape on the forehead band.")]
        notes = [t("しぶきを防ぐための物です。感染を防ぐ性能や、飛んでくる破片への強さは確かめていません。工具の作業や医療の現場では、規格に合った保護具を使ってください。", "It only blocks splashes. Protection against infection or flying debris has not been tested. Use certified protection for power tools or clinical work."),
                 t("シートは燃えやすいので、火のそばでは使わないでください。", "The sheet burns easily. Keep it away from flames.")]
        if max(wide, deep) > 215:
            notes.insert(0, t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        line, edge = inner(p), outer(p)
        place, _k = Kit.fit([(x * 1.06, y * 1.04) for x, y in edge + line], width, height)
        blue = (77, 158, 204)
        Kit.polygon(painter, place, Kit.ribbon(edge, BAND), blue)
        Kit.polygon(painter, place, Kit.ribbon(line, BAND), blue)
        for x, y in (line[0], line[-1]):
            Kit.polygon(painter, place, Kit.circle(x, y, 3.6), blue)
        for at in PINS:
            x, y, a = along(edge, at)
            Kit.polygon(painter, place, [(x + math.sin(a) * u - math.cos(a) * w, y - math.cos(a) * u - math.sin(a) * w) for u, w in ((0, -2.6), (6, -2.6), (6, 2.6), (0, 2.6))], (230, 130, 70))


class Tool_MakeFaceShield:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "face_shield.png"), "MenuText": "フェイスシールドの枠作成",
                "ToolTip": "透明なシートを留めて使うフェイスシールドの枠を作ります。A4 の透明シートに2穴パンチで穴をあけて、差し込みます"}

    def Activated(self):
        dlg = FaceShieldDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("フェイスシールドの枠作成", "Face Shield Frame"), "FaceShield", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeFaceShield", Tool_MakeFaceShield())

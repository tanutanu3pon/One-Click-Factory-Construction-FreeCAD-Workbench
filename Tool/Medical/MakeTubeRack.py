# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Medical/MakeTubeRack.py
"""試験管や採血管、遠心管を立てておく台を作る"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

COLOR = (0.94, 0.94, 0.90)
# (名前, 英語, 直径, 長さ)
TUBES = (("試験管・採血管 13 × 100 mm", "Test or blood tube 13 x 100 mm", 13.0, 100.0), ("試験管・採血管 16 × 100 mm", "Test or blood tube 16 x 100 mm", 16.0, 100.0), ("試験管 18 × 180 mm", "Test tube 18 x 180 mm", 18.0, 180.0),
         ("遠心管 15 mL", "Centrifuge tube 15 mL", 17.0, 120.0), ("遠心管 50 mL", "Centrifuge tube 50 mL", 30.0, 115.0), ("マイクロチューブ 1.5 mL", "Micro tube 1.5 mL", 11.0, 39.0))


def plan(v):
    p = dict(v)
    own = v["tube"] >= len(TUBES)
    p["d"], p["tall"] = (v["d"], v["tall"]) if own else TUBES[v["tube"]][2:]
    p["hole"] = p["d"] + v["play"]
    p["pitch"] = max(p["hole"] + v["rib"], 0 if own else {5: 17.0}.get(v["tube"], 0))                                 # マイクロチューブは、ふたが当たらない間隔
    p["size"] = (p["pitch"] * v["cols"] + v["rib"], p["pitch"] * v["rows"] + v["rib"])
    p["high"] = max(14.0, p["tall"] * v["part"] / 100) + 3
    return p


def build(p, step=None):
    w, d = p["size"]
    high = p["high"]
    body = Kit.slab(-w / 2, -d / 2, w, d, high, 4)
    xs = [p["pitch"] * (i - (p["cols"] - 1) / 2) for i in range(p["cols"])]
    ys = [p["pitch"] * (j - (p["rows"] - 1) / 2) for j in range(p["rows"])]
    tools = [Part.makeCylinder(p["hole"] / 2, high, vec(x, y, 3)) for x in xs for y in ys]
    low, top = 8.0, high - 8.0
    if p["window"] and top - low > 10:               # 中が見える窓。上をとがらせて、支えなしで印刷する
        half = p["hole"] * 0.28
        for x in xs:
            ring = [vec(x + a, -d / 2 - 1, z) for a, z in ((-half, low), (half, low), (half, top - half), (0, top), (-half, top - half))]
            tools.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, d + 2, 0)))
    return [("TubeRack", t("試験管立て", "Tube rack"), Kit.carve(body, tools), COLOR)]


class TubeRackDialog(Kit.KitDialog):
    PICTURE = (420, 260)

    def __init__(self, parent=None):
        super(TubeRackDialog, self).__init__(t("試験管立て作成", "Test Tube Rack"), parent)
        self.combo_tube = self.combo(t("管の種類:", "Tube:"), [t(ja, en) for ja, en, _d, _l in TUBES] + [t("自分で決める", "Custom")], 1)
        self.spin_d = self.spin(t("管の太さ:", "Tube diameter:"), 16, 5, 60, 0.5)
        self.spin_tall = self.spin(t("管の長さ:", "Tube length:"), 100, 20, 250, 5)
        self.spin_cols = self.whole(t("横に並ぶ数:", "Across:"), 6, 1, 12)
        self.spin_rows = self.whole(t("縦に並ぶ数:", "Down:"), 2, 1, 8)
        self.spin_part = self.spin(t("管の長さのうち、台に入る割合:", "Share of the tube inside the rack:"), 50, 25, 80, 5, " %", 0)
        self.spin_rib = self.spin(t("穴と穴の間:", "Wall between holes:"), 4, 1.5, 20, 0.5)
        self.spin_play = self.spin(t("穴のすき間:", "Hole clearance:"), 0.8, 0.2, 3, 0.1)
        self.chk_window = self.check(t("中が見える窓をあける", "Add windows to see the contents"), True)
        self.start()

    def values(self):
        return {"tube": self.combo_tube.currentIndex(), "d": self.spin_d.value(), "tall": self.spin_tall.value(), "cols": self.spin_cols.value(), "rows": self.spin_rows.value(), "part": self.spin_part.value(),
                "rib": self.spin_rib.value(), "play": self.spin_play.value(), "window": self.chk_window.isChecked()}

    def status(self):
        v = self.values()
        for box in (self.spin_d, self.spin_tall):
            box.setEnabled(v["tube"] >= len(TUBES))
        p = plan(v)
        lines = ["<b>" + t(f"{v['cols'] * v['rows']} 本・{p['size'][0]:.0f} × {p['size'][1]:.0f} × {p['high']:.0f} mm", f"{v['cols'] * v['rows']} tubes, {p['size'][0]:.0f} x {p['size'][1]:.0f} x {p['high']:.0f} mm") + "</b>"]
        notes = []
        if min(p["size"]) < 0.3 * p["tall"]:
            notes.append(t("細くて倒れやすい台です。列を増やすか、穴の間を広げてください。", "The rack is narrow and may tip over. Add a row or widen the walls."))
        if max(p["size"]) > 220:
            notes.append(t("大きいので、プリンターに収まるか確かめてください。", "It is large. Check that it fits your printer."))
        notes.append(t("PLA は約 60 ℃で柔らかくなります。熱湯や滅菌器には入れないでください。", "PLA softens at about 60 °C. Do not put it in boiling water or a sterilizer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """正面"""
        p = plan(self.values())
        w = p["size"][0]
        place, _k = Kit.fit([(-w / 2, 0), (w / 2, max(p["tall"] + 3, p["high"]))], width, height)
        r = p["d"] / 2
        for i in range(p["cols"]):
            x = p["pitch"] * (i - (p["cols"] - 1) / 2)
            Kit.polygon(painter, place, [(x - r, p["tall"] + 3), (x + r, p["tall"] + 3), (x + r, 3 + r)] + [(x + r * math.cos(math.radians(a)), 3 + r + r * math.sin(math.radians(a))) for a in range(-15, -180, -15)] + [(x - r, 3 + r)], (210, 228, 242))
        Kit.polygon(painter, place, Kit.box(-w / 2, 0, w / 2, p["high"]), (238, 238, 228))
        if p["window"] and p["high"] > 26:
            half, top = p["hole"] * 0.28, p["high"] - 8
            for i in range(p["cols"]):
                x = p["pitch"] * (i - (p["cols"] - 1) / 2)
                Kit.polygon(painter, place, [(x - half, 8), (x + half, 8), (x + half, top - half), (x, top), (x - half, top - half)], (210, 228, 242))


class Tool_MakeTubeRack:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "tube_rack.png"), "MenuText": "試験管立て作成",
                "ToolTip": "試験管・採血管・遠心管・マイクロチューブを立てる台を作ります。種類と本数を選ぶだけで、中が見える窓も付きます"}

    def Activated(self):
        dlg = TubeRackDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("試験管立て作成", "Test Tube Rack"), "TubeRack", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeTubeRack", Tool_MakeTubeRack())

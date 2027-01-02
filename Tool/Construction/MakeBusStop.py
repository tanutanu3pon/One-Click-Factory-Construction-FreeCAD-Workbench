# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeBusStop.py
"""バス停。標識柱（丸い頭・四角い板・明かりの入る箱）と、上屋・ベンチ。道路は -y の側、歩道の面が z = 0"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
import Core.RoadKit as Road
from Core.MakeKit import t, vec

ROUND, BOARD, LIT = range(3)
COLORS = ((0.13, 0.38, 0.72), (0.12, 0.52, 0.32), (0.85, 0.22, 0.18), (0.95, 0.55, 0.10), (0.35, 0.37, 0.40))
WOOD = (0.72, 0.52, 0.34)


def panel(wide, high, thick, x, y, z, r=0.0):
    """立った板。中心が (x, z)、厚みの中心が y"""
    if r <= 0:
        return Part.makeBox(wide, thick, high, vec(x - wide / 2, y - thick / 2, z - high / 2))
    made = Kit.slab(-wide / 2, -high / 2, wide, high, thick, r)
    made.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)
    made.translate(vec(x, y + thick / 2, z))
    return made


def both(text, wide, high, x, y, z):
    """板の表と裏の文字。y は (手前の面, 奥の面)"""
    if not text:
        return []
    return Road.stand_text(text, wide, high, 1.5, x, y[0], z) + Road.stand_text(text, wide, high, 1.5, x, y[1], z, True)


def sign(v):
    """標識柱。柱の中心が原点: {名前: [形, ...]}"""
    k, stop, line = v["kind"], v["stop"].strip(), v["line"].strip()
    out = {"Bus_Post": [], "Bus_Plate": [], "Bus_Color": [], "Bus_Text": [], "Bus_Name": [], "Bus_Base": []}
    if k == LIT:                                     # 明かりの入る四角い箱
        w, d, H = 420.0, 160.0, v["high"]
        out["Bus_Post"] += [Part.makeBox(w + 40, d + 40, 80, vec(-w / 2 - 20, -d / 2 - 20, 0)), Part.makeBox(w + 20, d + 20, 50, vec(-w / 2 - 10, -d / 2 - 10, H - 50))]
        out["Bus_Plate"].append(Part.makeBox(w, d, H - 530, vec(-w / 2, -d / 2, 80)))
        out["Bus_Color"].append(Part.makeBox(w, d, 400, vec(-w / 2, -d / 2, H - 450)))
        out["Bus_Text"] += both("BUS", w * 0.8, 130, 0, (-d / 2, d / 2), H - 170) + both(line, w * 0.85, 110, 0, (-d / 2, d / 2), H - 350)
        out["Bus_Name"] += both(stop, w * 0.88, 150, 0, (-d / 2, d / 2), H - 600)
        front = -d / 2
        z0, sheet_w, sheet_h = 1150.0, w * 0.82, 620.0
        out["Bus_Base"].append(Part.makeBox(w + 180, d + 240, 300, vec(-w / 2 - 90, -d / 2 - 120, -300)))
    else:
        H, r = v["high"], 30.0
        post_top = H if k == BOARD else H - 430
        if v["fixed"]:
            out["Bus_Base"].append(Kit.carve(Part.makeBox(350, 350, 450, vec(-175, -175, -450)), [Part.makeCylinder(r, 410, vec(0, 0, -400))]))
            out["Bus_Post"].append(Part.makeCylinder(r, post_top + 400, vec(0, 0, -400)))
        else:                                        # 動かせる、丸いコンクリートの台
            out["Bus_Base"].append(Kit.carve(Lathe.turned([("line", (0, 0)), ("line", (230, 0)), ("line", (230, 60)), ("curve", [(190, 130), (110, 165), (60, 175)]), ("line", (0, 175))]), [Part.makeCylinder(r, 200, vec(0, 0, 20))]))
            out["Bus_Post"].append(Part.makeCylinder(r, post_top - 20, vec(0, 0, 20)))
        front = -r
        if k == ROUND:
            R = 225.0
            disc = Part.makeCylinder(R, 20, vec(0, 10, H - R), vec(0, -1, 0))
            hub = [Part.makeCylinder(r + 6, 60, vec(0, 0, H - 2 * R - 40))]
            out["Bus_Color"].append(disc)
            out["Bus_Post"][0] = Kit.carve(out["Bus_Post"][0], [Part.makeBox(2 * R, 20.2, 2 * R, vec(-R, -10.1, H - 2 * R - 0.5))])
            out["Bus_Post"] += [Kit.carve(h, [Part.makeCylinder(r, 80, vec(0, 0, H - 2 * R - 50))]) for h in hub]
            out["Bus_Text"] += both(line or "BUS", 2 * R * 0.72, 130, 0, (-10, 10), H - R)
            z = H - 2 * R - 150
            out["Bus_Plate"].append(Kit.carve(panel(520, 160, 2 * r + 16, 0, 0, z), [Part.makeCylinder(r, 200, vec(0, 0, z - 100))]))
            out["Bus_Name"] += both(stop, 480, 110, 0, (-r - 8, r + 8), z)
        else:
            w, h = 520.0, 620.0
            z = H - h / 2 + 30
            cut = [Part.makeCylinder(r, h + 20, vec(0, 0, z - h / 2 - 20))]
            deep = 2 * r + 16
            out["Bus_Color"].append(Kit.carve(panel(w, h * 0.42, deep, 0, 0, z + h * 0.29), cut))
            out["Bus_Plate"].append(Kit.carve(panel(w, h * 0.58, deep, 0, 0, z - h * 0.21), cut))
            out["Bus_Text"] += both("BUS", w * 0.8, 130, 0, (-deep / 2, deep / 2), z + h * 0.35) + both(line, w * 0.85, 75, 0, (-deep / 2, deep / 2), z + h * 0.16)
            out["Bus_Name"] += both(stop, w * 0.9, 150, 0, (-deep / 2, deep / 2), z - h * 0.2)
        z0, sheet_w, sheet_h = 1150.0, 420.0, 560.0
        out["Bus_Plate"].append(Kit.carve(panel(sheet_w + 40, sheet_h + 40, 2 * r + 12, 0, 0, z0 + sheet_h / 2), [Part.makeCylinder(r, sheet_h + 100, vec(0, 0, z0 - 50))]))
        front = -r - 6
    # 時刻表（歩道の側から見る。線だけの見本）
    back = -front
    sheets = []
    for i in range(11):
        sheets.append(Part.makeBox(sheet_w * 0.9, 1.2, 2.5, vec(-sheet_w * 0.45, back, z0 + 30 + i * (sheet_h - 120) / 10)))
    for x in (-0.45, -0.3, 0.45):
        sheets.append(Part.makeBox(2.5, 1.2, sheet_h - 120, vec(sheet_w * x - (2.5 if x > 0 else 0), back + 1.2, z0 + 30)))
    out["Bus_Name"] += sheets + Road.stand_text(t("時刻表", "Timetable"), sheet_w * 0.6, 50, 1.5, 0, back, z0 + sheet_h - 45, True)
    return {a: q for a, q in out.items() if q}


def bench(x, y, wide, back):
    """ベンチ。座る面の高さ 420。中心が (x, y)、道路の側（-y）を向く"""
    wood = [Part.makeBox(wide, 85, 30, vec(x - wide / 2, y - 180 + i * 95, 390)) for i in range(4)]
    if back:
        wood += [Part.makeBox(wide, 25, 85, vec(x - wide / 2, y + 205, 560 + i * 110)) for i in range(3)]
    iron = []
    for s in (-1, 1):
        q = x + s * (wide / 2 - 200) - 25
        leg = [(y - 170, 0), (y - 120, 0), (y - 120, 340), (y + 150, 340), (y + 150, 0), (y + 200, 0)] + ([(y + 230, 0), (y + 230, 560), (y + 255, 860), (y + 230, 860), (y + 205, 560)] if back else []) + [(y + 200, 390), (y - 170, 390)]
        if back:
            leg = [(y - 170, 0), (y - 120, 0), (y - 120, 340), (y + 155, 340), (y + 155, 0), (y + 205, 0), (y + 205, 865), (y + 190, 865), (y + 190, 390), (y - 170, 390)]
        ring = [vec(q, a, b) for a, b in leg]
        iron.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(50, 0, 0)))
    return wood, iron


def shelter(v):
    """上屋。左右の中心が x = 0、前（道路の側）の端が y = 0、奥が +y"""
    W, D, H = v["roof_w"], v["roof_d"], v["roof_h"]
    n = max(2, int(math.ceil(W / 2500)) + 1)
    xs = [-W / 2 + 150 + (W - 300) * i / (n - 1) for i in range(n)]
    y = D - 200                                      # 柱は奥に1列。前へ張り出す屋根
    posts, glass = [], []
    for x in xs:
        posts.append(Part.makeBox(100, 100, H + 300, vec(x - 50, y - 50, -300)))
        ring = [vec(x - 25, y - 50, H - 180), vec(x - 25, y - 50, H), vec(x - 25, 250, H + 0.04 * D), vec(x - 25, 250, H + 0.04 * D - 60)]
        posts.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(50, 0, 0)))
    roof = Part.Face(Part.makePolygon([vec(-W / 2, 0, H + 0.04 * D + 10), vec(-W / 2, 0, H + 0.04 * D + 70), vec(-W / 2, D, H + 70), vec(-W / 2, D, H + 0.5), vec(-W / 2, y - 50, H + 0.5), vec(-W / 2, 0, H + 0.04 * D + 10)])).extrude(vec(W, 0, 0))
    if v["wall"]:
        for a, b in zip(xs, xs[1:]):
            glass.append(Part.makeBox(b - a - 110, 10, H - 700, vec(a + 55, y - 5, 350)))
            posts += [Part.makeBox(b - a - 100, 40, 40, vec(a + 50, y - 20, z)) for z in (310, H - 350)]
    return posts, glass, roof, y


def build(v, step=None):
    rows = []
    look = {"Bus_Post": (t("柱と枠", "Posts and frames"), Road.STEEL), "Bus_Plate": (t("白い板", "White panels"), Road.WHITE), "Bus_Color": (t("色の板", "Colored panels"), COLORS[v["color"]]), "Bus_Text": (t("白い文字", "White lettering"), Road.WHITE), "Bus_Name": (t("停留所の名前と時刻表", "Stop name and timetable"), Road.BLACK), "Bus_Base": (t("土台", "Base"), Road.GREY)}
    set_x = -(v["roof_w"] / 2 + 600) if v["roof"] else 0.0
    for name, shapes in sign(v).items():
        rows.append((name, look[name][0], Part.makeCompound([s.translated(vec(set_x, 400, 0)) for s in shapes]), look[name][1]))
    y_bench = 1000.0
    if v["roof"]:
        posts, glass, roof, y = shelter(v)
        rows.append(("Shelter_Frame", t("上屋の柱", "Shelter frame"), Part.makeCompound(posts), Road.STEEL))
        rows.append(("Shelter_Roof", t("上屋の屋根", "Shelter roof"), roof, COLORS[v["color"]]))
        if glass:
            rows.append(("Shelter_Glass", t("透明の壁", "Clear panels"), Part.makeCompound(glass), (0.72, 0.85, 0.92), 60))
        y_bench = y - 350
    if v["bench"]:
        x0 = 0.0 if v["roof"] else set_x + 500 + v["bench_w"] / 2 + 100
        n = max(1, int((v["roof_w"] - 400) // (v["bench_w"] + 200))) if v["roof"] else 1
        n = min(n, v["bench"])
        wood, iron = [], []
        for i in range(n):
            a, b = bench(x0 + (i - (n - 1) / 2) * (v["bench_w"] + 200), y_bench, v["bench_w"], True)
            wood += a
            iron += b
        rows += [("Bench_Wood", t("ベンチの板", "Bench slats"), Part.makeCompound(wood), WOOD), ("Bench_Leg", t("ベンチの足", "Bench legs"), Part.makeCompound(iron), (0.30, 0.31, 0.33))]
    return rows


class BusStopDialog(Kit.KitDialog):
    PICTURE = (460, 320)

    def __init__(self, parent=None):
        super(BusStopDialog, self).__init__(t("バス停を作る", "Bus Stop"), parent)
        self.page(t("標識", "Sign"))
        self.combo_kind = self.combo(t("標識の形:", "Sign type:"), [t("丸い頭の標識柱", "Round head"), t("四角い板の標識柱", "Square board"), t("明かりの入る箱形", "Illuminated box")])
        self.line_stop = self.line(t("停留所の名前:", "Stop name:"), "", t("市役所前", "City Hall"), 20)
        self.line_line = self.line(t("会社の名前・系統:", "Company or route:"), "", t("市バス", "City Bus"), 16)
        self.combo_color = self.combo(t("色:", "Color:"), [t("青", "Blue"), t("緑", "Green"), t("赤", "Red"), t("オレンジ", "Orange"), t("灰色", "Grey")])
        self.spin_high = self.spin(t("標識の高さ:", "Sign height:"), 2500, 2000, 3500, 50, decimals=0)
        self.chk_fixed = self.check(t("地面に固定する（外すと、動かせる台）", "Fix to the ground (off: movable base)"), True)
        self.page(t("上屋とベンチ", "Shelter and bench"))
        self.chk_roof = self.check(t("上屋（屋根）を付ける", "Add a shelter"), True)
        self.spin_roof_w = self.spin(t("屋根の横の長さ:", "Roof length:"), 4000, 2000, 15000, 500, decimals=0)
        self.spin_roof_d = self.spin(t("屋根の奥行き:", "Roof depth:"), 1800, 1200, 3000, 100, decimals=0)
        self.spin_roof_h = self.spin(t("屋根の下の高さ:", "Clear height under the roof:"), 2500, 2200, 3500, 100, decimals=0)
        self.chk_wall = self.check(t("奥に透明の壁を付ける", "Add clear panels at the back"), True)
        self.spin_bench = self.whole(t("ベンチの数:", "Number of benches:"), 1, 0, 6)
        self.spin_bench_w = self.spin(t("ベンチの長さ:", "Bench length:"), 1500, 900, 2400, 100, decimals=0)
        Road.unit_combo(self)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "stop": self.line_stop.text(), "line": self.line_line.text(), "color": self.combo_color.currentIndex(), "high": self.spin_high.value(), "fixed": self.chk_fixed.isChecked(), "roof": self.chk_roof.isChecked(), "roof_w": self.spin_roof_w.value(), "roof_d": self.spin_roof_d.value(),
                "roof_h": self.spin_roof_h.value(), "wall": self.chk_wall.isChecked(), "bench": self.spin_bench.value(), "bench_w": self.spin_bench_w.value(), "scale": Road.unit_of(self)}

    def status(self):
        v = self.values()
        self.chk_fixed.setEnabled(v["kind"] != LIT)
        for box in (self.spin_roof_w, self.spin_roof_d, self.spin_roof_h, self.chk_wall):
            box.setEnabled(v["roof"])
        self.spin_bench_w.setEnabled(v["bench"] > 0)
        notes = []
        lines = ["<b>" + t(f"標識の高さ {v['high'] / 1000:.2f} m", f"Sign height {v['high'] / 1000:.2f} m") + (t(f"、上屋 {v['roof_w'] / 1000:.1f} × {v['roof_d'] / 1000:.1f} m", f", shelter {v['roof_w'] / 1000:.1f} x {v['roof_d'] / 1000:.1f} m") if v["roof"] else "") + "</b>"]
        if v["roof"]:
            fit = max(1, int((v["roof_w"] - 400) // (v["bench_w"] + 200)))
            if v["bench"] > fit:
                notes.append(t(f"この屋根の下には、ベンチは {fit} 台までです。", f"Only {fit} benches fit under this roof."))
            lines.append(t("屋根の雨水は、道路ではなく奥へ流れます。", "Rain on the roof drains to the back, not toward the road."))
        elif v["bench"] > 1:
            notes.append(t("屋根がないときは、ベンチは1台だけ置きます。", "Without a shelter, only one bench is placed."))
        if not v["fixed"] and v["kind"] != LIT:
            notes.append(t("動かせる台は、強い風で倒れることがあります。", "A movable base can fall over in strong wind."))
        lines.append(t("点字ブロックは「点字ブロックを作る」で足せます。", "Add tactile paving with the Tactile Paving tool."))
        notes.append(t("歩道に置くには、道路管理者の許可が要ります。車いすが通れる幅（2 m 以上がめやす）を残してください。", "Placing it on a sidewalk needs permission. Leave room for wheelchairs (about 2 m or more)."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        H, k = v["high"], v["kind"]
        tone = tuple(int(255 * c) for c in COLORS[v["color"]])
        sx = -(v["roof_w"] / 2 + 600) if v["roof"] else 0
        right = v["roof_w"] / 2 if v["roof"] else (700 + v["bench_w"] if v["bench"] else 500)
        top = max(H, v["roof_h"] + 200 if v["roof"] else 0)
        place, m = Kit.fit([(sx - 450, -250), (right + 200, top + 100)], width, height, 10)
        steel, white = (176, 182, 190), (255, 255, 255)
        Kit.polygon(painter, place, Kit.box(sx - 900, -250, right + 900, 0), (214, 208, 198), None)
        if v["roof"]:
            W, h = v["roof_w"], v["roof_h"]
            n = max(2, int(math.ceil(W / 2500)) + 1)
            xs = [-W / 2 + 150 + (W - 300) * i / (n - 1) for i in range(n)]
            if v["wall"]:
                Kit.polygon(painter, place, Kit.box(xs[0], 350, xs[-1], h - 350), (214, 232, 242))
            for x in xs:
                Kit.polygon(painter, place, Kit.box(x - 50, 0, x + 50, h), steel)
            Kit.polygon(painter, place, Kit.box(-W / 2, h, W / 2, h + 140), tone)
        if v["bench"]:
            n = min(v["bench"], max(1, int((v["roof_w"] - 400) // (v["bench_w"] + 200)))) if v["roof"] else 1
            for i in range(n):
                x = (0 if v["roof"] else sx + 600 + v["bench_w"] / 2) + (i - (n - 1) / 2) * (v["bench_w"] + 200)
                b = v["bench_w"] / 2
                for s in (-1, 1):
                    Kit.polygon(painter, place, Kit.box(x + s * (b - 200) - 25, 0, x + s * (b - 200) + 25, 860), (80, 82, 86))
                for z in (390, 560, 670, 780):
                    Kit.polygon(painter, place, Kit.box(x - b, z, x + b, z + (30 if z == 390 else 85)), (186, 136, 88))
        if k == LIT:
            Kit.polygon(painter, place, Kit.box(sx - 230, 0, sx + 230, H), steel)
            Kit.polygon(painter, place, Kit.box(sx - 210, 80, sx + 210, H - 50), white)
            Kit.polygon(painter, place, Kit.box(sx - 210, H - 450, sx + 210, H - 50), tone)
            Kit.words(painter, place, m, sx, H - 170, 330, 130, "BUS", white)
            Kit.words(painter, place, m, sx, H - 350, 350, 110, v["line"].strip(), white)
            Kit.words(painter, place, m, sx, H - 600, 370, 150, v["stop"].strip())
            z0 = 1150
        else:
            Kit.polygon(painter, place, Kit.box(sx - 30, 0, sx + 30, H - 100), steel)
            if not v["fixed"]:
                Kit.polygon(painter, place, [(sx - 230, 0), (sx + 230, 0), (sx + 230, 60), (sx + 60, 175), (sx - 60, 175), (sx - 230, 60)], (196, 196, 190))
            if k == ROUND:
                Kit.polygon(painter, place, Kit.circle(sx, H - 225, 225, 48), tone)
                Kit.words(painter, place, m, sx, H - 225, 324, 130, v["line"].strip() or "BUS", white)
                Kit.polygon(painter, place, Kit.box(sx - 260, H - 680, sx + 260, H - 520), white)
                Kit.words(painter, place, m, sx, H - 600, 480, 110, v["stop"].strip())
            else:
                z = H - 280
                Kit.polygon(painter, place, Kit.box(sx - 260, z - 310, sx + 260, z + 310), white)
                Kit.polygon(painter, place, Kit.box(sx - 260, z + 50, sx + 260, z + 310), tone)
                Kit.words(painter, place, m, sx, z + 217, 416, 130, "BUS", white)
                Kit.words(painter, place, m, sx, z + 99, 440, 75, v["line"].strip(), white)
                Kit.words(painter, place, m, sx, z - 124, 468, 150, v["stop"].strip())
            z0 = 1150
        Kit.polygon(painter, place, Kit.box(sx - 200, z0, sx + 200, z0 + 560), white)
        for i in range(8):
            Kit.polyline(painter, place, [(sx - 170, z0 + 50 + i * 60), (sx + 170, z0 + 50 + i * 60)], (150, 156, 166), 1)


class Tool_MakeBusStop:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "bus_stop.png"), "MenuText": "バス停を作る",
                "ToolTip": "バス停を作ります。丸い頭・四角い板・明かりの入る箱形の標識に、停留所の名前と系統を入れられます。上屋（屋根）・透明の壁・ベンチも付けられます"}

    def Activated(self):
        Road.make(t("バス停を作る", "Bus Stop"), "BusStop", build, BusStopDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeBusStop", Tool_MakeBusStop())

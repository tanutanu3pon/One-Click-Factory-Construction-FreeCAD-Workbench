# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeSandbox.py
"""砂場。四角・丸・六角・ひょうたん形。地面が z = 0"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PlayKit as Play
import Core.RoadKit as Road
from Core.MakeKit import t, vec

BOX, ROUND, HEXA, GOURD = range(4)


def outline(v, grow=0.0):
    """砂の所の輪郭を、grow だけ広げた面"""
    a, b = v["long"] / 2 + grow, v["wide"] / 2 + grow
    if v["kind"] == BOX:
        return Part.Face(Part.makePolygon([vec(*p, 0) for p in ((-a, -b), (a, -b), (a, b), (-a, b), (-a, -b))]))
    if v["kind"] == ROUND:
        return Part.Face(Part.Wire([Part.makeCircle(a, vec(0, 0, 0))]))
    if v["kind"] == HEXA:
        r = v["long"] / 2 + grow / math.cos(math.pi / 6)
        ring = [vec(r * math.cos(math.radians(60 * i)), r * math.sin(math.radians(60 * i)), 0) for i in range(6)]
        return Part.Face(Part.makePolygon(ring + ring[:1]))
    (x1, r1), (x2, r2) = gourd(v)                    # 大小2つの円をつないだ形
    r1, r2 = r1 + grow, r2 + grow
    d = x2 - x1
    c = (d * d + r1 * r1 - r2 * r2) / (2 * d)        # 2つの円の交わる所
    h = math.sqrt(r1 * r1 - c * c)
    p, q = vec(x1 + c, h, 0), vec(x1 + c, -h, 0)
    return Part.Face(Part.Wire([Part.Arc(p, vec(x1 - r1, 0, 0), q).toShape(), Part.Arc(q, vec(x2 + r2, 0, 0), p).toShape()]))


def gourd(v):
    """ひょうたん形の2つの円: (中心の x, 半径)"""
    L = v["long"]
    r1, r2 = 0.31 * L, 0.235 * L
    return (-L / 2 + r1, r1), (L / 2 - r2, r2)


def solid(v, grow, z0, z1):
    made = outline(v, grow).extrude(vec(0, 0, z1 - z0))
    if made.Volume < 0:
        made.reverse()
    return made.translated(vec(0, 0, z0))


def build(v, step=None):
    rim, H, D = v["rim"], v["high"], v["deep"]
    edge = solid(v, rim, -D - 100, H)
    edge = Kit.carve(edge, [solid(v, 0, -D - 200, H + 100)])
    if v["soft"]:                                    # 上の角を丸める
        edge = Kit.soften(edge, [e for e in edge.Edges if e.BoundBox.ZMin > H - 1], min(30, 0.35 * rim, 0.5 * H))
    top = H - 100 if H > 120 else 0.0                # 砂の面は、ふちより少し下
    rows = [("Sandbox_Edge", t("砂場のふち", "Sandbox edge"), edge, (0.86, 0.84, 0.78) if v["edge"] == 0 else Play.WOOD), ("Sandbox_Sand", t("砂", "Sand"), solid(v, 0, -D, top), Play.SAND), ("Sandbox_Drain", t("水はけの砕石", "Drainage gravel"), solid(v, 0, -D - 100, -D), Road.STONE)]
    if v["hill"]:                                    # 砂の山とトンネル
        r = 0.17 * min(v["long"], v["wide"] if v["kind"] == BOX else v["long"] * (0.62 if v["kind"] == GOURD else 1))
        x = gourd(v)[0][0] if v["kind"] == GOURD else -0.18 * v["long"]
        hill = Part.makeCone(1.25 * r, 0.35 * r, r, vec(x, 0, top))
        rows.append(("Sandbox_Hill", t("砂の山", "Sand hill"), Kit.carve(hill, [Part.makeCylinder(0.27 * r, 3 * r, vec(x, -1.5 * r, top + 0.05 * r), vec(0, 1, 0))]), (0.84, 0.72, 0.50)))
    if v["zone"]:
        rows.append(("Play_Zone", t("安全領域（物を置かない広さ）", "Safety zone (keep clear)"), Kit.carve(solid(v, rim + 1500, -21, -1), [solid(v, rim, -40, 20)]), Play.MAT))
    return rows


class SandboxDialog(Play.PlayDialog):
    PLAY = False

    def __init__(self, parent=None):
        super(SandboxDialog, self).__init__(t("砂場を作る", "Sandbox"), parent)
        self.combo_kind = self.combo(t("形:", "Shape:"), [t("四角", "Rectangle"), t("丸", "Circle"), t("六角", "Hexagon"), t("ひょうたん形", "Gourd shape")])
        self.spin_long = self.spin(t("長さ（直径）:", "Length (diameter):"), 4, 1, 12, 0.5, " m", 2)
        self.spin_wide = self.spin(t("幅（四角）:", "Width (rectangle):"), 3, 1, 12, 0.5, " m", 2)
        self.spin_deep = self.spin(t("砂の深さ:", "Sand depth:"), 400, 200, 800, 50, decimals=0)
        self.combo_edge = self.combo(t("ふち:", "Edge:"), [t("コンクリート", "Concrete"), t("木", "Wood")])
        self.spin_rim = self.spin(t("ふちの幅:", "Edge width:"), 150, 80, 500, 10, decimals=0)
        self.spin_high = self.spin(t("ふちの高さ（地面から）:", "Edge height above ground:"), 150, 50, 450, 10, decimals=0)
        self.chk_soft = self.check(t("ふちの角を丸める", "Round the edges"), True)
        self.chk_hill = self.check(t("砂の山とトンネルも作る", "Also make a sand hill with a tunnel"), True)
        self.chk_zone = self.check(t("安全領域の広さを、地面に表示する", "Show the safety zone on the ground"))
        Road.unit_combo(self)
        self.start()

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "long": self.spin_long.value() * 1000, "wide": self.spin_wide.value() * 1000, "deep": self.spin_deep.value(), "edge": self.combo_edge.currentIndex(), "rim": self.spin_rim.value(), "high": self.spin_high.value(),
                "soft": self.chk_soft.isChecked(), "hill": self.chk_hill.isChecked(), "zone": self.chk_zone.isChecked(), "scale": Road.unit_of(self)}

    def refused(self, v):
        self.spin_wide.setEnabled(v["kind"] == BOX)
        return ""

    def room(self, v):
        return (0, 0, 0, 0), 0.0

    def notes(self, v):
        a = area(v)
        m3 = a * (v["deep"] + max(v["high"] - 100, 0) * (v["high"] > 120)) * 1e-9
        lines = ["<b>" + t(f"砂 {m3:.1f} m³（約 {m3 * 1.6:.1f} t）、広さ {a * 1e-6:.1f} m²", f"Sand {m3:.1f} m³ (about {m3 * 1.6:.1f} t), area {a * 1e-6:.1f} m²") + "</b>", t(f"下の砕石 {a * 1e-10:.2f} m³。底に水抜きの管を入れると、雨のあと早く乾きます。", f"Gravel {a * 1e-10:.2f} m³. A drain pipe at the bottom helps it dry after rain.")]
        notes = [t("猫や犬のふんを防ぐため、使わないときはネットかシートをかけてください。ときどき砂を掘り返して日に当てると清潔です。", "Cover it with a net or sheet when not in use to keep cats and dogs out. Turn the sand over in the sun now and then."),
                 t("ガラスや石が混じっていないか、使う前に確かめてください。", "Check for glass and stones before children play.")]
        if v["edge"] == 1:
            notes.append(t("木のふちは、くさりとささくれに気をつけて、毎年点検してください。", "Check a wooden edge every year for rot and splinters."))
        if not v["soft"]:
            notes.insert(0, t("ふちの角がとがっていると、転んだときに危険です。丸めてください。", "Sharp edges are dangerous in a fall. Round them."))
        return lines, notes

    def paint(self, painter, width, height):
        """上から見た図"""
        v = self.values()

        def _ring(grow):
            a, b = v["long"] / 2 + grow, v["wide"] / 2 + grow
            if v["kind"] == BOX:
                return Kit.box(-a, -b, a, b)
            if v["kind"] == ROUND:
                return Kit.circle(0, 0, a, 60)
            if v["kind"] == HEXA:
                r = v["long"] / 2 + grow / math.cos(math.pi / 6)
                return [(r * math.cos(math.radians(60 * i)), r * math.sin(math.radians(60 * i))) for i in range(6)]
            (x1, r1), (x2, r2) = gourd(v)
            r1, r2, d = r1 + grow, r2 + grow, x2 - x1
            c = (d * d + r1 * r1 - r2 * r2) / (2 * d)
            a1, a2 = math.acos(c / r1), math.acos((d - c) / r2)
            return [(x1 + r1 * math.cos(a1 + (2 * math.pi - 2 * a1) * i / 40), r1 * math.sin(a1 + (2 * math.pi - 2 * a1) * i / 40)) for i in range(41)] + [(x2 - r2 * math.cos(a2 + (2 * math.pi - 2 * a2) * i / 30), -r2 * math.sin(a2 + (2 * math.pi - 2 * a2) * i / 30)) for i in range(31)]
        out = _ring(v["rim"])
        place, k = Kit.fit([(min(p[0] for p in out), min(p[1] for p in out)), (max(p[0] for p in out), max(p[1] for p in out))], width, height, 24)
        Kit.polygon(painter, place, out, (200, 196, 184) if v["edge"] == 0 else (176, 128, 80))
        Kit.polygon(painter, place, _ring(0), (228, 204, 154))
        if v["hill"]:
            r = 0.17 * min(v["long"], v["wide"] if v["kind"] == BOX else v["long"] * (0.62 if v["kind"] == GOURD else 1))
            x = gourd(v)[0][0] if v["kind"] == GOURD else -0.18 * v["long"]
            Kit.polygon(painter, place, Kit.circle(x, 0, 1.25 * r, 40), (212, 180, 126))
            Kit.polygon(painter, place, Kit.circle(x, 0, 0.35 * r, 30), (196, 162, 106))
        Kit.words(painter, place, k, 0.22 * v["long"], 0, 0.4 * v["long"], 0.1 * v["long"], f"{v['long'] / 1000:g} m" + (f" × {v['wide'] / 1000:g} m" if v["kind"] == BOX else ""), (110, 84, 44))


def area(v):
    """砂の広さ（mm²）"""
    if v["kind"] == BOX:
        return v["long"] * v["wide"]
    if v["kind"] == ROUND:
        return math.pi * v["long"] ** 2 / 4
    if v["kind"] == HEXA:
        return 6 * 0.5 * (v["long"] / 2) ** 2 * math.sin(math.pi / 3)
    (x1, r1), (x2, r2) = gourd(v)
    d = x2 - x1
    c = (d * d + r1 * r1 - r2 * r2) / (2 * d)
    a1, a2 = math.acos(c / r1), math.acos((d - c) / r2)
    return math.pi * (r1 * r1 + r2 * r2) - r1 * r1 * (a1 - math.sin(a1) * math.cos(a1)) - r2 * r2 * (a2 - math.sin(a2) * math.cos(a2))


class Tool_MakeSandbox:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "sandbox.png"), "MenuText": "砂場を作る",
                "ToolTip": "公園の砂場を作ります。四角・丸・六角・ひょうたん形の4種類。ふちはコンクリートか木を選べ、砂と砕石の量が出ます。砂の山とトンネルも付けられます"}

    def Activated(self):
        Road.make(t("砂場を作る", "Sandbox"), "Sandbox", build, SandboxDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_MakeSandbox", Tool_MakeSandbox())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeJunction.py
"""交わる線や、つながった線から、平面交差点（十字路・T字路・Y字路）を作る

形の計算は Core/Junction.py。ここは画面と、立体にする所。
"""
import math

import FreeCAD
import FreeCADGui
import Part

import Core.Junction as Junction
import Core.MakeKit as Kit
import Core.Progress as Progress
import Core.RoadGeometry as RoadGeometry
from Core.MakeKit import t, vec
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step
from Tool.Construction.MakePathRoad import edge_points, selected_edges

PAINT = 0.005                                        # 白線の厚み（見やすいように厚めにする）
KERB = 0.15                                          # 縁石の幅
DEEP = 0.10                                          # 歩道の板を、路面より下へ延ばす深さ
ASPHALT, WHITE, YELLOW = (0.20, 0.20, 0.20), (1.0, 1.0, 1.0), (0.96, 0.78, 0.12)
WALK, STONE, ISLAND = (0.72, 0.70, 0.66), (0.60, 0.60, 0.58), (0.50, 0.62, 0.45)
STEEL, CASE, RED, AMBER, GREEN = (0.62, 0.64, 0.66), (0.13, 0.14, 0.16), (0.90, 0.10, 0.10), (0.98, 0.72, 0.05), (0.05, 0.72, 0.58)


def class_names():
    return [t(f"第{n[0]}種第{n[2]}級", f"Type {n[0]}, Class {n[2]}") for n, *_rest in Junction.CLASSES]


# ---------------------------------------------------------------- 線を読む
def read_lines(edges, k):
    """選んだ線から、交差点の候補を探す。長さは m。戻り値: (候補の一覧, 伸ばした線の数)"""
    rows = [[tuple(c * k for c in p) for p in edge_points(e, 0.01 / k)] for e in edges]
    chains = []
    for points, _marks, closed in RoadGeometry.join_edges(rows, 0.001):
        chains.append(points + points[:1] if closed else points)
    for near in (0.001, 0.01, 0.1, 1.0):             # 線の端のわずかなすき間は、つながっている物とする
        spots = Junction.find(chains, near)
        if spots:
            return spots, 0
    longer, count = Junction.reach_out(chains, 0.01, 10.0)
    return (Junction.find(longer, 0.01), count) if count else ([], 0)


# ---------------------------------------------------------------- 立体
class Solids:
    """平面の形を、交差点の面に載せた立体にする"""

    def __init__(self, hub, gx, gy, base, k):
        self.hub, self.gx, self.gy, self.base, self.k = hub, gx, gy, base, k

    def point(self, p, up):
        z = self.hub[2] + self.base + self.gx * (p[0] - self.hub[0]) + self.gy * (p[1] - self.hub[1]) + up
        return vec(p[0] / self.k, p[1] / self.k, z / self.k)

    def plate(self, ring, low, high):
        """輪郭 ring の板。low～high は路面からの高さ"""
        ring = Junction.plain(ring)
        points = [self.point(p, low) for p in ring]
        body = Part.Face(Part.makePolygon(points + points[:1])).extrude(vec(0, 0, (high - low) / self.k))
        if body.Volume < 0:
            body.reverse()
        return body

    def slope(self, one, two, low, high1, high2):
        """線 one で高さ high1、線 two で高さ high2 になる、坂の板"""
        out = []
        for a, b, c, d in zip(one, one[1:], two[1:], two):
            if Junction.gap(a, b) < 1e-4 or abs(Junction.area([a, b, c, d])) < 1e-6:
                continue
            if Junction.area([a, b, c, d]) < 0:
                a, b, c, d = b, a, d, c
            floor = [self.point(p, low) for p in (a, b, c, d)]
            roof = [self.point(p, h) for p, h in ((a, high1), (b, high1), (c, high2), (d, high2))]
            faces = [floor[::-1], [roof[0], roof[1], roof[2]], [roof[0], roof[2], roof[3]]] + [[floor[i], floor[(i + 1) % 4], roof[(i + 1) % 4], roof[i]] for i in range(4)]
            shell = Part.makeShell([Part.Face(Part.makePolygon(f + f[:1])) for f in faces])
            shell.sewShape()
            body = Part.makeSolid(shell if shell.ShapeType == "Shell" else Part.makeShell(shell.Faces))
            if body.Volume < 0:
                body.reverse()
            out.append(body)
        return out


# ---------------------------------------------------------------- 信号機
class Face:
    """信号の灯器の面。中心から、見る人の右と上へ測って形を描き、手前へ伸ばす"""

    def __init__(self, made, p, up, face):
        size = math.hypot(*face)
        self.k, self.out = made.k, (face[0] / size, face[1] / size)
        self.right = (-self.out[1], self.out[0])     # 見る人から見た右
        self.spot = made.point(p, up)

    def point(self, x, y, z):
        """右へ x、上へ y、手前へ z"""
        return self.spot + vec((self.right[0] * x + self.out[0] * z) / self.k, (self.right[1] * x + self.out[1] * z) / self.k, y / self.k)

    def plate(self, points, z0, z1):
        ring = [self.point(x, y, z0) for x, y in points]
        body = Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(self.out[0] * (z1 - z0) / self.k, self.out[1] * (z1 - z0) / self.k, 0))
        if body.Volume < 0:
            body.reverse()
        return body

    def lamp(self, x, y, r):
        return Part.makeCylinder(r / self.k, 0.03 / self.k, self.point(x, y, 0.07), vec(self.out[0], self.out[1], 0))

    def hood(self, x, y, r):
        """灯の上のひさし"""
        arc = [math.pi * i / 10 for i in range(11)]
        return self.plate([(x + (r + 0.02) * math.cos(a), y + (r + 0.02) * math.sin(a)) for a in arc] + [(x + r * math.cos(a), y + r * math.sin(a)) for a in arc[::-1]], 0.07, 0.25)


def signal_solids(plan, v, made):
    """車両用と歩行者用の信号機。[(名前, 表示名, 形, 色), ...]"""
    steel, case, lights = [], [], {"Red": [], "Yellow": [], "Green": []}
    k, low = made.k, v["signal_high"]

    def pole(p, high, r):
        steel.append(Part.makeCylinder(r / k, (high + 0.3) / k, made.point(p, -0.3)))

    for one in plan.poles:
        flat = not v["signal_tall"]
        wide, tall = (1.15, 0.42) if flat else (0.42, 1.15)
        up = low + tall / 2
        pole(one["at"], low + tall + 0.25, 0.10)
        a, b = made.point(one["at"], up), made.point(Junction.add(one["head"], one["face"], -0.0), up)
        b = b - vec(0, 0, b.z - a.z)                 # 腕は水平にする
        steel.append(Part.makeCylinder(0.04 / k, (b - a).Length, a, b - a))
        face = Face(made, one["head"], up, one["face"])
        face.spot = b
        case.append(face.plate(Kit.box(-wide / 2, -tall / 2, wide / 2, tall / 2), -0.07, 0.07))
        for n, color in enumerate(("Green", "Yellow", "Red")):                            # 横型は右端が赤、縦型はいちばん上が赤
            x, y = ((n - 1) * 0.37, 0.0) if flat else (0.0, (n - 1) * 0.37)
            lights[color].append(face.lamp(x, y, 0.15))
            case.append(face.hood(x, y, 0.16))
        if one["arrow"]:                             # 右折の矢印は、赤の下（縦型は、いちばん下）
            x, y = (0.37 if flat else 0.0), -tall / 2 - 0.20
            case.append(face.plate(Kit.box(x - 0.20, y - 0.20, x + 0.20, y + 0.20), -0.07, 0.07))
            case.append(face.hood(x, y, 0.16))
            lights["Green"].append(face.plate([(x - 0.11, y - 0.025), (x + 0.01, y - 0.025), (x + 0.01, y - 0.09), (x + 0.12, y), (x + 0.01, y + 0.09), (x + 0.01, y + 0.025), (x - 0.11, y + 0.025)], 0.07, 0.10))
    for one in plan.walkers:
        up = v["signal_walk_high"] + 0.36
        pole(one["at"], up + 0.50, 0.07)
        face = Face(made, Junction.add(one["at"], one["face"], 0.15), up, one["face"])
        case.append(face.plate(Kit.box(-0.18, -0.36, 0.18, 0.36), -0.09, 0.07))
        for color, y in (("Red", 0.17), ("Green", -0.17)):
            lights[color].append(face.plate(Kit.box(-0.125, y - 0.125, 0.125, y + 0.125), 0.07, 0.10))
    out = [("SignalPole", t("信号の柱", "Signal poles"), steel, STEEL), ("SignalHead", t("信号の灯器", "Signal heads"), case, CASE),
           ("SignalRed", t("赤の灯", "Red lights"), lights["Red"], RED), ("SignalYellow", t("黄の灯", "Yellow lights"), lights["Yellow"], AMBER), ("SignalGreen", t("青の灯", "Green lights"), lights["Green"], GREEN)]
    return [(name, label, pack(shapes), color) for name, label, shapes, color in out if shapes]


def pack(shapes):
    return shapes[0] if len(shapes) == 1 else Part.makeCompound(shapes)


def build(plan, v, step=None):
    """[(名前, 表示名, 形, 色), ...]"""
    made = Solids(plan.legs[0].line[0], v["lean"][0], v["lean"][1], v["base"], v["unit"])
    parts, deep = [], 0.0
    for name, label, thick, color in (("Pavement", t("舗装", "Pavement"), v["pave"], ASPHALT), ("UpperBase", t("上層路盤", "Upper base"), v["upper"], (0.55, 0.55, 0.55)), ("LowerBase", t("下層路盤", "Lower base"), v["lower"], (0.45, 0.35, 0.25))):
        if thick > 0:
            parts.append((name, label, made.plate(plan.pave, -deep - thick, -deep), color))
            deep += thick
    if step:
        step(30)
    high, stone = v["walk_high"], v["kerb_high"]
    walks = [made.plate(k, -DEEP, high) for k in plan.walks]
    for front, back in plan.ramps:
        walks += made.slope(front, back, -DEEP, min(0.02, high), high)
    if walks:
        parts.append(("Sidewalk", t("歩道", "Sidewalk"), pack(walks), WALK))
    if stone > high + 1e-6 and plan.kerbs:
        kerbs = [made.plate(Junction.strip(k, 0.0, -KERB), high, stone) for k in plan.kerbs if Junction.span(k) > 0.2]
        parts.append(("Kerb", t("縁石", "Kerb"), pack(kerbs), STONE))
    for name, label, flat, color in (("Island", t("三角の島", "Traffic islands"), False, ISLAND), ("IslandWalk", t("三角の島（横断歩道がつながる）", "Traffic islands (with crossings)"), True, WALK)):
        some = [k for k in plan.islands if k["open"] == flat]                             # 横断歩道がつながる島は、歩く面を低くして、残りの縁だけ縁石にする
        if some:
            parts.append((name, label, pack([made.plate(k["ring"], 0.0, 0.02 if flat else 0.15) for k in some]), color))
    rims = [k for i in plan.islands if i["open"] for k in i["kerbs"] if Junction.span(k) > 0.3]
    if rims:
        parts.append(("IslandKerb", t("島の縁石", "Island kerbs"), pack([made.plate(Junction.strip(k, KERB, 0.0), 0.02, 0.15) for k in rims]), STONE))
    if plan.medians:
        parts.append(("Median", t("中央帯", "Median"), pack([made.plate(k, 0.0, 0.15) for k in plan.medians]), ISLAND))
    if step:
        step(60)
    parts += signal_solids(plan, v, made)
    if plan.white:
        parts.append(("Marking", t("白線と標示", "Road markings"), pack([made.plate(k, 0.0, PAINT) for k in plan.white]), WHITE))
    if plan.tiles:
        parts.append(("Tactile", t("点字ブロック", "Tactile paving"), pack([made.plate(k, high, high + PAINT) for k in plan.tiles]), YELLOW))
    return parts


def rest_lines(plan, v):
    """交差点の先に残る中心線。(表示名, 形) の一覧"""
    out, k = [], v["unit"]
    for leg, name in zip(plan.legs, leg_names(plan.legs)):
        points = Junction.between(leg.line, leg.end, leg.own) if leg.own - leg.end > 1.0 else []
        points = [vec(*(c / k for c in p)) for p in Junction.tidy(points, 1e-3)]
        if len(points) > 1:
            out.append((name, Part.makePolygon(points)))
    return out


def leg_names(legs):
    """主1・主2・従1・従2"""
    count, out = [0, 0], []
    for leg in legs:
        count[leg.road] += 1
        n = count[leg.road]
        out.append(t(f"主{n}", f"Main {n}") if leg.road == Junction.MAIN else t(f"従{n}", f"Minor {n}"))
    return out


# ---------------------------------------------------------------- 画面
class JunctionDialog(Kit.KitDialog):
    PICTURE = (560, 420)

    def __init__(self, edges, parent=None):
        super(JunctionDialog, self).__init__(t("交差点を作成", "Road Intersection"), parent)
        self.edges, self.spots, self.longer, self.plan, self.busy = edges, [], 0, None, False
        whole = self.form
        note = QtWidgets.QLabel()
        note.setWordWrap(True)
        whole.addRow(note)
        tabs = QtWidgets.QTabWidget()
        whole.addRow(tabs)

        def page(text):
            box = QtWidgets.QWidget()
            self.form = QtWidgets.QFormLayout(box)
            tabs.addTab(box, text)

        page(t("形", "Layout"))
        if edges:
            self.combo_unit = self.combo(t("図面の単位:", "Drawing unit:"), [t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"), t("1 = 1 m（m単位の図面をそのまま読み込んだ線）", "1 = 1 m (drawing made in meters)")])
            self.combo_unit.currentIndexChanged.connect(self.read)
            self.combo_spot = self.combo(t("作る交差点:", "Intersection to make:"), ["1"])
            note.setText(t("選んだ線の交わる所を、交差点にします。", "An intersection is made where the selected lines meet."))
        else:
            self.combo_shape = self.combo(t("交差点の形:", "Shape:"), [t("十字路", "Crossroads"), t("T字路", "T-junction"), t("Y字路", "Y-junction")])
            self.spin_angle = self.spin(t("交差角:", "Crossing angle:"), 90, 45, 135, 5, "°", 0)
            note.setText(t("線を選んでいないので、原点に作ります。交わる線や、つながった線を選んでから押すと、その線の交点が交差点になります。", "No lines are selected, so it is made at the origin. Select crossing or connected lines first to make the intersection where they meet."))
        self.chk_swap = self.check(t("主道路と従道路を入れ替える（十字路）", "Swap the main and minor roads (crossroads)"))
        self.spin_arm = self.spin(t("交差点の中心からの長さ（右左折車線があるときは、自動で長くなります）:", "Length from the center (longer with turn lanes):"), 40, 15, 300, 5, " m", 0)
        self.combo_lean = self.combo(t("高さ:", "Height:"), [t("線の高さに合う平面", "Plane that fits the lines"), t("水平（交点の高さ）", "Level (height of the crossing point)")])
        self.spin_base = self.spin(t("高さの調整:", "Height offset:"), 0, -100000, 100000, 50, " mm", 0)
        self.spin_pave = self.spin(t("舗装の厚み:", "Pavement:"), 100, 10, 2000, 10, " mm", 0)
        self.spin_upper = self.spin(t("上層路盤の厚み:", "Upper base:"), 150, 0, 5000, 10, " mm", 0)
        self.spin_lower = self.spin(t("下層路盤の厚み:", "Lower base:"), 300, 0, 5000, 10, " mm", 0)
        self.spin_walk_high = self.spin(t("歩道の高さ:", "Sidewalk height:"), 50, 0, 250, 10, " mm", 0)
        self.spin_kerb_high = self.spin(t("縁石の高さ:", "Kerb height:"), 150, 0, 300, 10, " mm", 0)
        self.chk_rest = self.check(t("交差点の先に残る線も作る（「線に沿って道路を作成」で続きを作れます）", "Also make the remaining lines (continue them with \"Road Along a Line\")"), bool(edges))

        self.roads = []
        for road, text in ((Junction.MAIN, t("主道路", "Main road")), (Junction.SIDE, t("従道路", "Minor road"))):
            page(text)
            w = {}
            w["kind"] = self.combo(t("道路の区分（道路構造令）:", "Road class (Road Structure Ordinance):"), class_names(), 6 if road == Junction.MAIN else 7)
            w["speed"] = self.combo(t("設計速度:", "Design speed:"), [f"{s} km/h" for s in Junction.SPEEDS], 2 if road == Junction.MAIN else 3)
            w["lanes"] = self.whole(t("車線の数（片側）:", "Lanes (each way):"), 1, 1, 4)
            w["wide"] = self.spin(t("車線の幅:", "Lane width:"), 3.0, 2.0, 4.5, 0.25, " m", 2)
            w["shoulder"] = self.spin(t("路肩の幅:", "Shoulder width:"), 0.5, 0.25, 3.5, 0.25, " m", 2)
            w["median"] = self.spin(t("中央帯の幅（0 = なし）:", "Median width (0 = none):"), 0, 0, 10, 0.25, " m", 2)
            w["kerb"] = self.check(t("まん中を縁石の中央帯にする（外すとゼブラ）", "Raised median (off = zebra hatching)"))
            w["walk"] = self.spin(t("歩道の幅（0 = なし）:", "Sidewalk width (0 = none):"), 3.0 if road == Junction.MAIN else 2.0, 0, 12, 0.5, " m", 2)
            w["right"] = self.check(t("右折車線", "Right-turn lane"), road == Junction.MAIN)
            w["right_wide"] = self.spin(t("右折車線の幅:", "Right-turn lane width:"), 3.0, 2.0, 4.0, 0.25, " m", 2)
            w["right_long"] = self.spin(t("右折車がたまる長さ:", "Right-turn storage length:"), 30, 5, 200, 5, " m", 0)
            w["left"] = self.check(t("左折車線", "Left-turn lane"))
            w["left_wide"] = self.spin(t("左折車線の幅:", "Left-turn lane width:"), 3.0, 2.0, 4.0, 0.25, " m", 2)
            w["left_long"] = self.spin(t("左折車がたまる長さ:", "Left-turn storage length:"), 30, 5, 200, 5, " m", 0)
            w["cross"] = self.check(t("横断歩道（この道路を渡る）", "Crosswalks (across this road)"), True)
            w["stop"] = self.check(t("停止線", "Stop lines"), True)
            w["center"] = self.check(t("中央線と車線の線", "Center and lane lines"), True)
            w["kind"].currentIndexChanged.connect(lambda _n, r=road: self.fill_road(r))
            self.roads.append(w)

        page(t("隅切り", "Corners"))
        self.chk_auto = self.check(t("標準値を使う（外すと、角ごとに数値で決める）", "Use the standard values (off = set each corner)"), True)
        self.combo_cut = self.combo(t("隅切りの形:", "Corner cut shape:"), [t("斜めにまっすぐ切る", "Straight cut"), t("丸くする", "Rounded")])
        self.combo_by = self.combo(t("隅切りの長さの測り方:", "How the corner cut is measured:"), [t("斜めの辺の長さ", "Length of the slanted side"), t("角から両側へ測った長さ", "Length along each side")])
        self.cuts = []
        for n in range(1, 5):
            self.cuts.append((self.spin(t(f"角{n} 隅切りの長さ:", f"Corner {n}, cut length:"), 5.0, 0, 30, 0.5, " m", 1), self.spin(t(f"角{n} 車道の端の丸み（半径）:", f"Corner {n}, kerb radius:"), 6.0, 0, 40, 0.5, " m", 1)))
        self.info = QtWidgets.QLabel(t("歩道があるときは、隅切りは道路の外側の端、丸みは車道の端に付きます。歩道がない角は、隅切りの線が車道の端になります。", "With sidewalks, the cut is at the outer edge of the road and the radius is at the kerb. Without sidewalks, the cut line is the edge of the roadway."))
        self.info.setWordWrap(True)
        self.form.addRow(self.info)

        page(t("左折導流路", "Slip lanes"))
        note = QtWidgets.QLabel(t("左折する車だけが通る、大きく曲がる車道と、三角の島を作ります。角の番号は、絵の赤い数字です。", "Makes a wide curve for left-turning vehicles only, with a triangular island. Corner numbers are shown in red in the picture."))
        note.setWordWrap(True)
        self.form.addRow(note)
        self.slips = [self.check(t(f"角{n} に付ける", f"At corner {n}")) for n in range(1, 5)]
        self.spin_slip = self.spin(t("歩道側の縁石の半径:", "Radius of the outer kerb:"), 30, 18, 100, 1, " m", 0)
        self.chk_slip = self.check(t("車道の幅を、半径から決める（普通自動車）", "Lane width from the radius (ordinary vehicles)"), True)
        self.spin_slip_wide = self.spin(t("縁石から島までの幅:", "Width from kerb to island:"), 5.5, 3.5, 12, 0.5, " m", 1)

        page(t("信号機", "Signals"))
        self.chk_signal = self.check(t("信号機を付ける", "Add traffic signals"))
        self.combo_signal = self.combo(t("灯器の向き:", "Signal head:"), [t("横型", "Horizontal"), t("縦型（雪の多い地方など）", "Vertical (snowy areas)")])
        self.spin_signal = self.spin(t("車の信号の、下の端の高さ:", "Height under the vehicle signals:"), 5.5, 4.5, 8, 0.1, " m", 1)
        self.chk_signal_arrow = self.check(t("右折車線があれば、右折の矢印も付ける", "Right-turn arrow where there is a right-turn lane"), True)
        self.chk_signal_near = self.check(t("停止線の横にも付ける", "Also beside the stop line"))
        self.chk_signal_walk = self.check(t("歩行者用の信号", "Pedestrian signals"), True)
        self.spin_signal_walk = self.spin(t("歩行者用の、下の端の高さ:", "Height under the pedestrian signals:"), 2.7, 2.5, 4, 0.1, " m", 1)

        page(t("標示", "Markings"))
        self.spin_back = self.spin(t("交わる車道の端から横断歩道まで:", "From the crossing roadway to the crosswalk:"), 3.0, 0.5, 15, 0.5, " m", 1)
        self.spin_cross = self.spin(t("横断歩道の幅:", "Crosswalk width:"), 4.0, 2.0, 15, 0.5, " m", 1)
        self.spin_stop = self.spin(t("横断歩道から停止線まで:", "From the crosswalk to the stop line:"), 2.0, 1.0, 5, 0.5, " m", 1)
        self.chk_taper = self.check(t("右左折車線のすりつけの長さを、設計速度から計算する", "Calculate the taper lengths from the design speed"), True)
        self.spin_taper = self.spin(t("車線が広がる所の長さ（テーパ）:", "Turn lane taper length:"), 20, 5, 200, 5, " m", 0)
        self.spin_shift = self.spin(t("直進車線をずらす所の長さ:", "Through lane shift length:"), 35, 5, 300, 5, " m", 0)
        self.spin_stripe = self.spin(t("ゼブラの線の幅:", "Zebra stripe width:"), 0.45, 0.15, 1.0, 0.05, " m", 2)
        self.spin_stripe_gap = self.spin(t("ゼブラの線の間隔:", "Gap between zebra stripes:"), 1.0, 0.3, 4.0, 0.1, " m", 2)
        self.chk_edge = self.check(t("車道外側線", "Edge lines"), True)
        self.chk_arrows = self.check(t("右折・左折・直進の矢印（2車線以上のとき）", "Lane arrows (two or more lanes)"), True)
        self.chk_guide = self.check(t("交差点の中の、右折の案内線", "Right-turn guide lines inside the intersection"), True)
        self.chk_tiles = self.check(t("横断歩道の手前の点字ブロック", "Tactile paving at the crosswalks"), True)
        self.form = whole

        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self.draw_now)
        if edges:
            length = sum(e.Length for e in edges) / len(edges)
            if length < 1000:                        # 平均 1 m もない線は、m 単位の図面とみなす
                self.combo_unit.setCurrentIndex(1)
            self.read()
        self.start()

    # -------- 入力
    def start(self):
        self._ready = True
        self.draw_now()

    def refresh(self, *_args):
        """数値を続けて変えている間は待ち、止まってから描き直す"""
        if self._ready and not self.busy:
            self.timer.start()

    def draw_now(self):
        super(JunctionDialog, self).refresh()

    def accept(self):
        self.timer.stop()
        self.draw_now()                              # 待っている変更を取り込んでから決める
        super(JunctionDialog, self).accept()

    def read(self, *_args):
        k = 1.0 if self.combo_unit.currentIndex() else 0.001
        try:
            self.spots, self.longer = read_lines(self.edges, k)
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"MakeJunction: {e}\n")
            self.spots = []
        self.busy = True
        self.combo_spot.clear()
        self.combo_spot.addItems([t(f"{i + 1}（{len(legs)} 本の道路）", f"{i + 1} ({len(legs)} roads)") for i, (_p, legs) in enumerate(self.spots)] or ["-"])
        self.busy = False
        self.refresh()

    def fill_road(self, road):
        """道路の区分を変えたら、その標準の幅と速度を入れる"""
        w = self.roads[road]
        _name, wide, shoulder, speeds = Junction.CLASSES[w["kind"].currentIndex()]
        self.busy = True
        w["wide"].setValue(wide)
        w["shoulder"].setValue(shoulder)
        w["speed"].setCurrentIndex(Junction.SPEEDS.index(speeds[0]))
        if wide < 2.5:                               # 車道 4 m の道路は、車線を分けない
            w["lanes"].setValue(1)
            w["center"].setChecked(False)
            w["right"].setChecked(False)
            w["left"].setChecked(False)
        else:
            w["center"].setChecked(True)
        self.busy = False
        self.refresh()

    def road_values(self, w):
        out = {k: w[k].value() for k in ("lanes", "wide", "shoulder", "median", "walk", "right_wide", "right_long", "left_wide", "left_long")}
        out.update({k: w[k].isChecked() for k in ("kerb", "right", "left", "cross", "stop", "center")})
        out["kind"] = Junction.CLASSES[w["kind"].currentIndex()][0]
        out["speed"] = Junction.SPEEDS[w["speed"].currentIndex()]
        return out

    def values(self):
        mm = 0.001
        return {
            "roads": tuple(self.road_values(w) for w in self.roads), "swap": self.chk_swap.isChecked(), "arm": self.spin_arm.value(), "unit": 1.0 if self.edges and self.combo_unit.currentIndex() else 0.001,
            "level": self.combo_lean.currentIndex() == 1, "base": self.spin_base.value() * mm, "pave": self.spin_pave.value() * mm, "upper": self.spin_upper.value() * mm, "lower": self.spin_lower.value() * mm,
            "walk_high": self.spin_walk_high.value() * mm, "kerb_high": self.spin_kerb_high.value() * mm, "rest": self.chk_rest.isChecked(),
            "corners": None if self.chk_auto.isChecked() else [(r.value(), c.value()) for c, r in self.cuts], "cut_shape": "arc" if self.combo_cut.currentIndex() else "line", "cut_by": "side" if self.combo_by.currentIndex() else "long",
            "slip": [w.isChecked() for w in self.slips], "slip_radius": self.spin_slip.value(), "slip_wide": None if self.chk_slip.isChecked() else self.spin_slip_wide.value(),
            "signal": self.chk_signal.isChecked(), "signal_tall": self.combo_signal.currentIndex() == 1, "signal_high": self.spin_signal.value(), "signal_arrow": self.chk_signal_arrow.isChecked(), "signal_near": self.chk_signal_near.isChecked(),
            "signal_walk": self.chk_signal_walk.isChecked(), "signal_walk_high": self.spin_signal_walk.value(),
            "setback": self.spin_back.value(), "cross_wide": self.spin_cross.value(), "stop_gap": self.spin_stop.value(), "auto_taper": self.chk_taper.isChecked(), "taper": self.spin_taper.value(), "shift": self.spin_shift.value(),
            "stripe": self.spin_stripe.value(), "stripe_gap": self.spin_stripe_gap.value(), "edge": self.chk_edge.isChecked(), "arrows": self.chk_arrows.isChecked(), "guide": self.chk_guide.isChecked(), "tiles": self.chk_tiles.isChecked()}

    def lines(self, v):
        """腕の中心線（m）"""
        if self.edges:
            n = self.combo_spot.currentIndex()
            return self.spots[n][1] if 0 <= n < len(self.spots) else []
        return Junction.sample(("cross", "tee", "wye")[self.combo_shape.currentIndex()], self.spin_angle.value(), v["arm"])

    # -------- 計算と案内
    def status(self):
        self.plan = None
        v = self.values()
        for w in self.roads:
            for key in ("right", "left"):
                for more in ("_wide", "_long"):
                    w[key + more].setEnabled(w[key].isChecked())
        on = any(v["slip"])
        self.spin_slip.setEnabled(on)
        self.chk_slip.setEnabled(on)
        self.spin_slip_wide.setEnabled(on and v["slip_wide"] is not None)
        for w in (self.combo_signal, self.spin_signal, self.chk_signal_arrow, self.chk_signal_near, self.chk_signal_walk, self.spin_signal_walk):
            w.setEnabled(v["signal"])
        self.spin_taper.setEnabled(not v["auto_taper"])
        self.spin_shift.setEnabled(not v["auto_taper"])
        if not self.edges:
            self.spin_angle.setEnabled(self.combo_shape.currentIndex() != 2)
        lines = self.lines(v)
        if not lines:
            return [], [t("線の交わる所が見つかりません。3本か4本の道路が集まるように、交わる線か、端がつながった線を選んでください。図面の単位も確かめてください。", "No crossing was found. Select crossing or connected lines where three or four roads meet, and check the drawing unit.")], False
        if len(lines) > 4:
            return [], [t("道路が5本以上集まっています。道路構造令（第27条）では、特別な箇所を除き、5本以上を同じ平面で交わらせないと定めています。線を減らしてください。", "Five or more roads meet here. Article 27 of the Road Structure Ordinance does not allow this at grade except in special places. Select fewer lines.")], False
        legs = Junction.arrange(lines, v["swap"])
        plan = Junction.Plan(legs, v)
        self.chk_swap.setEnabled(len(legs) == 4)
        for n, (cut, radius) in enumerate(self.cuts):
            used = n < len(plan.chosen)
            slip = used and "slip" in plan.chosen[n]
            self.slips[n].setEnabled(used)
            cut.setEnabled(used and not slip and v["corners"] is not None)
            radius.setEnabled(used and not slip and v["corners"] is not None)
            if used and not slip and v["corners"] is None:        # 標準値を欄にも見せる
                self.busy = True
                cut.setValue(plan.chosen[n]["cut"])
                radius.setValue(plan.chosen[n]["radius"])
                self.busy = False
        if plan.errors:
            return [], [t("この寸法では、形が重なって作れません。丸みや幅を小さくするか、交差点の中心からの長さを変えてください。", "These sizes overlap. Use smaller radii or widths, or change the length from the center.")], False
        plan.marks()
        plan.signals()
        gx, gy, far = Junction.lean(legs)
        v["lean"] = (0.0, 0.0) if v["level"] else (gx, gy)
        self.plan, self.v = plan, v
        a = plan.amounts()
        kind = {4: t("十字路", "Crossroads"), 3: t("T字路", "T-junction") if max(plan.angles) >= Junction.THROUGH else t("Y字路", "Y-junction")}[len(legs)]
        rows = ["<b>" + t(f"{kind}・車道 {a['pave']:,.0f} m²・歩道 {a['walk']:,.0f} m²", f"{kind}, roadway {a['pave']:,.0f} m², sidewalk {a['walk']:,.0f} m²") + "</b>"]
        rows.append(t("隅切り: ", "Corner cuts: ") + " / ".join(f"{n + 1}: " + t(f"導流路 R{c['radius']:.0f}・幅 {c['slip']:.1f} m", f"slip lane R{c['radius']:.0f}, {c['slip']:.1f} m wide") if "slip" in c else f"{n + 1}: {c['length']:.1f} m (R{c['radius']:.1f})" if c["walk"] else f"{n + 1}: {c['length']:.1f} m" for n, c in enumerate(plan.chosen)))
        for leg, name in zip(legs, leg_names(legs)):
            if leg.bay or leg.extra:
                parts = []
                if leg.bay:
                    parts.append(t(f"右折車線 {leg.store - leg.stop:.0f} m＋テーパ {leg.open - leg.store:.0f} m＋シフト {leg.shift - leg.open:.0f} m", f"right-turn lane {leg.store - leg.stop:.0f} m + taper {leg.open - leg.store:.0f} m + shift {leg.shift - leg.open:.0f} m"))
                if leg.extra:
                    parts.append(t(f"左折車線 {leg.left_end - leg.stop:.0f} m＋テーパ {leg.left_open - leg.left_end:.0f} m", f"left-turn lane {leg.left_end - leg.stop:.0f} m + taper {leg.left_open - leg.left_end:.0f} m"))
                rows.append(f"{name}: " + " / ".join(parts))
        if plan.poles or plan.walkers:
            rows.append(t(f"信号機: 車 {len(plan.poles)} 基・歩行者 {len(plan.walkers)} 基", f"Signals: {len(plan.poles)} vehicle, {len(plan.walkers)} pedestrian"))
        return rows, self.advice(plan, v, math.hypot(*v["lean"]), far), True

    def advice(self, plan, v, tilt, far):
        """道路構造令と、その解説で決まっている値との違い"""
        notes, legs = [], plan.legs
        if self.longer:
            notes.append(t("線の端が届いていなかったので、まっすぐ伸ばしてつなぎました。", "A line did not reach the other one, so it was extended."))
        sharp = min(min(k, math.pi - k) if k < math.pi else math.pi for k in [a % math.pi or math.pi for a in plan.angles if a < Junction.THROUGH] or [math.pi / 2])
        sharp = math.degrees(sharp)
        if sharp < 59.9:
            notes.append(t(f"交差角が {sharp:.0f}° です。やむを得ないときでも 60° 以上が目安です。", f"The crossing angle is {sharp:.0f}°. It should be at least 60° even where unavoidable."))
        elif sharp < 74.9:
            notes.append(t(f"交差角が {sharp:.0f}° です。75° 以上が原則です。", f"The crossing angle is {sharp:.0f}°. As a rule it should be 75° or more."))
        if tilt > 0.02501:
            notes.append(t(f"交差点の面の勾配が {tilt * 100:.1f}% です。交差点の近くは 2.5% 以下が目安です。", f"The intersection slopes {tilt * 100:.1f}%. Near an intersection it should be 2.5% or less."))
        if not v["level"] and far > 0.05:
            notes.append(t(f"線の高さが1つの平面に乗らず、最大 {far * 1000:,.0f} mm ずれます。", f"The lines do not lie in one plane. The largest difference is {far * 1000:,.0f} mm."))
        for road, title in ((0, t("主道路", "Main road")), (1, t("従道路", "Minor road"))):
            r = v["roads"][road]
            _n, wide, shoulder, speeds = next(c for c in Junction.CLASSES if c[0] == r["kind"])
            kind, grade = Junction.grade_of(r["kind"])
            turning = any(k.bay or k.extra for k in legs if k.road == road)
            least = wide
            if turning and kind == 4 and grade < 4:  # 第27条3項: 屈折車線のある所は、ほかの車線を縮められる
                least = 3.0 if grade == 1 else 2.75
            if r["wide"] < least - 1e-6:
                notes.append(t(f"{title}: 車線の幅が、この区分の {least:g} m より狭いです。", f"{title}: lanes are narrower than {least:g} m for this class."))
            if wide < 2.5 and r["lanes"] > 1:
                notes.append(t(f"{title}: この区分の車道は、幅 4 m の1車線が標準です。", f"{title}: this class normally has a single 4 m roadway."))
            if r["speed"] not in speeds:
                notes.append(t(f"{title}: 設計速度が、この区分の値（{'・'.join(str(s) for s in speeds)} km/h）と違います。", f"{title}: the design speed is not one of those for this class ({', '.join(str(s) for s in speeds)} km/h)."))
            if r["shoulder"] < min(shoulder, {1.25: 0.75, 0.75: 0.5}.get(shoulder, shoulder)) - 1e-6:
                notes.append(t(f"{title}: 路肩が、この区分の幅より狭いです。", f"{title}: the shoulder is narrower than allowed for this class."))
            if 0 < r["walk"] < 2.0 - 1e-6:
                notes.append(t(f"{title}: 歩道は 2 m 以上（人の多い所は 3.5 m 以上）です。", f"{title}: sidewalks must be at least 2 m wide (3.5 m where there are many pedestrians)."))
            if any(k.bay for k in legs if k.road == road) and (r["right_wide"] < Junction.TURN_LANE - 1e-6 or r["right_long"] < 30 - 1e-6):
                notes.append(t(f"{title}: 右折車線は、幅 3 m が標準で、たまる長さは 30 m 以上が目安です。", f"{title}: right-turn lanes are normally 3 m wide with at least 30 m of storage."))
            if any(k.extra for k in legs if k.road == road) and r["left_wide"] < Junction.TURN_LANE - 1e-6:
                notes.append(t(f"{title}: 左折車線は、幅 3 m が標準です。", f"{title}: left-turn lanes are normally 3 m wide."))
            if r["cross"] and v["cross_wide"] < 3.0 - 1e-6:
                notes.append(t(f"{title}: 横断歩道の幅は、3 m 以上が目安です。", f"{title}: crosswalks should be at least 3 m wide."))
        for kind, number, used in plan.notes:
            if kind == "radius":
                notes.append(t(f"角{number}: 歩道が残るように、車道の丸みを R{used:.1f} m に小さくしました。", f"Corner {number}: the kerb radius was reduced to {used:.1f} m to keep the sidewalk."))
            elif kind == "island":
                notes.append(t(f"角{number}: この半径では三角の島を作れないので、ふつうの角にしました。半径を大きくしてください。", f"Corner {number}: no island fits with this radius, so a normal corner was made. Use a larger radius."))
            else:
                notes.append(t(f"角{number}: 島が小さく、横断歩道が島からはみ出します。導流路の半径を大きくするか、横断歩道を狭くしてください。", f"Corner {number}: the island is too small for the crosswalk. Use a larger slip lane radius or a narrower crosswalk."))
        if v["signal"] and v["signal_arrow"] and any(k["arrow"] for k in plan.poles) and v["signal_high"] < 5.0 - 1e-6:
            notes.append(t("右折の矢印は、信号の下の端より 0.4 m 低くなります。高さを 5 m 以上にしてください。", "The right-turn arrow hangs 0.4 m below the signal. Use a height of 5 m or more."))
        if v["corners"] is not None:
            for n, c in enumerate(plan.chosen):
                standard = Junction.corner_cut(c["from"].r["kind"], c["to"].r["kind"])
                if "slip" not in c and c["cut"] < standard - 1e-6:
                    notes.append(t(f"角{n + 1}: 隅切りが、標準の {standard:g} m より短いです。", f"Corner {n + 1}: the cut is shorter than the standard {standard:g} m."))
        elif any(v["roads"][r]["kind"][0] == "3" for r in (0, 1)):
            notes.append(t("隅切りの標準値は第4種の道路の物です。第3種では参考の値です。", "The standard corner cuts are for Type 4 roads. For Type 3 they are only a guide."))
        longest = [name for leg, name in zip(legs, leg_names(legs)) if self.edges and leg.end > leg.own + 0.05]
        if longest:
            notes.append(t(f"{'・'.join(longest)}: 線が短いので、その先をまっすぐ伸ばして作ります。", f"{', '.join(longest)}: the line is short, so the road is extended straight."))
        others = [p for n, (p, _legs) in enumerate(self.spots) if n != self.combo_spot.currentIndex()] if self.edges else []
        if any(far < 0.5 and along < leg.end for p in others for leg in legs for far, along in [Junction.nearest(leg.line, p)]):
            notes.append(t("となりの交差点まで届いて重なります。中心からの長さか、右左折車線を短くしてください。", "It reaches the next intersection and overlaps it. Shorten the length from the center or the turn lanes."))
        return notes

    def paint(self, painter, width, height):
        plan = self.plan
        if plan is None:
            return
        painter.fillRect(0, 0, width, height, QtGui.QColor(232, 240, 226))
        place, k = Kit.fit(plan.site, width, height, 22)
        for rings, color in ((plan.walks, (196, 192, 184)), ([plan.pave], (84, 88, 94)), ([a + b[::-1] for a, b in plan.ramps], (168, 168, 176)), (plan.tiles, (240, 200, 50)), (plan.medians + [k["ring"] for k in plan.islands if not k["open"]], (140, 176, 124)), ([k["ring"] for k in plan.islands if k["open"]], (196, 192, 184)), (plan.white, (255, 255, 255))):
            for ring in rings:
                Kit.polygon(painter, place, ring, color, None)
        for one in plan.poles:                       # 信号機: 柱は丸、腕は線
            Kit.polygon(painter, place, Junction.strip([one["at"], one["head"]], 1.5 / k, -1.5 / k), (230, 120, 30), None)
            Kit.polygon(painter, place, Kit.circle(*one["at"], 3.5 / k, 12), (230, 120, 30), None)
        for one in plan.walkers:
            Kit.polygon(painter, place, Kit.circle(*one["at"], 2.5 / k, 10), (40, 110, 220), None)
        font = painter.font()
        font.setPixelSize(12)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QtGui.QPen(QtGui.QColor(190, 40, 40)))
        hub = plan.legs[0].line[0]
        for n, c in enumerate(plan.chosen):
            d = Junction.unit(hub, c["at"])
            q = place(Junction.add(c["at"], d, 8.0 + 14.0 / k))
            painter.drawText(QtCore.QRectF(q.x() - 12, q.y() - 9, 24, 18), QtCore.Qt.AlignCenter, str(n + 1))
        painter.setPen(QtGui.QPen(QtGui.QColor(30, 70, 150)))
        for leg, name in zip(plan.legs, leg_names(plan.legs)):
            q = place(leg.at(leg.end * 0.86, leg.half + leg.r["walk"] + 12.0 / k))
            painter.drawText(QtCore.QRectF(q.x() - 30, q.y() - 9, 60, 18), QtCore.Qt.AlignCenter, name)


# ---------------------------------------------------------------- 作成
def create(plan, v):
    doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Junction")
    try:
        with Progress.ProgressManager() as bar:
            bar.start(title=t("交差点を作成", "Road Intersection"), initial_text=t("形を計算しています...", "Calculating the shape..."))
            with undo_step(doc, "CreateJunction"):
                parts = build(plan, v, lambda n: bar.update(n))
                for _name, label, shape, _color in parts:
                    Kit.check_shape(shape, label)
                box = doc.addObject("App::Part", "Junction")
                box.Label = t("交差点", "Road Intersection")
                a = plan.amounts()
                for name, value in (("RoadwayArea_m2", a["pave"]), ("SidewalkArea_m2", a["walk"]), ("SiteArea_m2", a["site"]), ("KerbLength_m", a["kerb"]), ("IslandArea_m2", a["island"]), ("VehicleSignals", len(plan.poles)), ("PedestrianSignals", len(plan.walkers)), ("MarkingArea_m2", a["white"]), ("Marking_15cm_m", a["white"] / 0.15),
                                    ("Pavement_m3", a["pave"] * v["pave"]), ("UpperBase_m3", a["pave"] * v["upper"]), ("LowerBase_m3", a["pave"] * v["lower"])):
                    box.addProperty("App::PropertyFloat", name, "Quantities")
                    setattr(box, name, round(value, 3))
                for name, label, shape, color in parts:
                    obj = doc.addObject("Part::Feature", "Junction_" + name)
                    obj.Label = label
                    obj.Shape = shape
                    view = getattr(obj, "ViewObject", None)
                    if view is not None:
                        view.ShapeColor = color
                        view.DisplayMode = "Shaded"
                    box.addObject(obj)
                rest = rest_lines(plan, v) if v["rest"] else []
                for name, shape in rest:             # 道路の道具で選びやすいように、交差点の入れ物には入れない
                    obj = doc.addObject("Part::Feature", "JunctionLine")
                    obj.Label = t(f"道路の続き（{name}）", f"Road line ({name})")
                    obj.Shape = shape
                    view = getattr(obj, "ViewObject", None)
                    if view is not None:
                        view.LineColor = (0.10, 0.35, 0.85)
                        view.LineWidth = 3
                bar.update(95, t("画面を更新しています...", "Updating the view..."))
                doc.recompute()
    except Exception as e:
        FreeCAD.Console.PrintError(f"MakeJunction: {e}\n")
        QtWidgets.QMessageBox.critical(None, t("エラー", "Error"), t(f"作成できませんでした。\n{e}", f"Could not create it.\n{e}"))
        return None
    return a, len(rest)


class Tool_MakeJunction:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "junction.png"), "MenuText": "交差点を作成",
                "ToolTip": "交わる線や、つながった線を選んで押すと、そこを交差点にします。十字路・T字路・Y字路に対応し、道路の区分、隅切り、右折・左折車線、左折導流路と三角の島、横断歩道、停止線、ゼブラ、信号機を数値で決められます"}

    def Activated(self):
        edges = selected_edges() if FreeCAD.ActiveDocument else []
        dlg = JunctionDialog(edges, FreeCADGui.getMainWindow())
        if not dlg.run() or dlg.plan is None:
            return
        v = dlg.v
        made = create(dlg.plan, v)
        if not made:
            return
        gui = FreeCADGui.ActiveDocument
        if gui is not None and hasattr(gui.ActiveView, "fitAll"):
            gui.ActiveView.fitAll()
        a, rest = made
        more = t(f"\n\n「道路の続き」の線を {rest} 本残しました。線を選んで「線に沿って道路を作成」を押すと、続きの道路を作れます。", f"\n\n{rest} remaining road line(s) were added. Select one and use \"Road Along a Line\" to continue the road.") if rest else ""
        QtWidgets.QMessageBox.information(None, t("交差点ができました", "Intersection created"), t(
            f"車道: {a['pave']:,.1f} m²\n歩道: {a['walk']:,.1f} m²\n縁石: {a['kerb']:,.1f} m\n白線と標示: {a['white']:,.1f} m²（幅15cmにすると {a['white'] / 0.15:,.0f} m）\n\n数量は「交差点」のプロパティにも残ります。横断歩道・停止線などは、警察との協議で決まります。",
            f"Roadway: {a['pave']:,.1f} m²\nSidewalk: {a['walk']:,.1f} m²\nKerb: {a['kerb']:,.1f} m\nMarkings: {a['white']:,.1f} m² ({a['white'] / 0.15:,.0f} m at 15 cm width)\n\nThe quantities are also stored in the properties of the intersection. Crosswalks and stop lines are decided with the police.") + more)


FreeCADGui.addCommand("Construction_MakeJunction", Tool_MakeJunction())

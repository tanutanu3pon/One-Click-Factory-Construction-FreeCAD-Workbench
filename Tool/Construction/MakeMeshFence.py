# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeMeshFence.py
"""金網フェンスを、選んだ線に沿って作る。門扉、忍び返し（有刺鉄線）、基礎も付けられる

高さごとの支柱・埋込み・基礎・中の補強線の値は、丸パイプのフェンスのカタログに合わせた。
金網は本数がとても多いので、ふだんは線で描く。3Dプリントやほかのソフトへ渡すときは立体を、軽くしたいときは板を選ぶ。
"""
import math

import FreeCAD
import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.RoadGeometry as RoadGeometry
import Core.SheetFile as SheetFile
from Core.Language import tr as _t
from Core.QtCompat import QtWidgets
from Tool.Construction.MakePipeGuard import COLORS, CONCRETE, MOST, GuardError, _plan, marks_of, pipe, runs, tube_mass, vec, walk
from Tool.Construction.MakeScaffold import line_points, selected_lines

# 高さ、支柱（太さ・厚さ）、埋込み、基礎の幅、基礎の深さ、中の補強線の本数
SPECS = ((1200, (48.6, 2.3), 250, 180, 450, 1), (1500, (48.6, 2.3), 250, 180, 450, 2), (1800, (60.5, 2.3), 250, 180, 450, 2),
         (2000, (60.5, 2.3), 300, 200, 450, 2), (2500, (60.5, 2.3), 350, 300, 500, 3), (3000, (60.5, 3.2), 400, 300, 600, 4))
RAIL = (38.1, 1.6)                                   # 胴縁（上下の横のパイプ）
BRACE = 4.0                                          # 中の補強線の太さ
GATE_POST = (76.3, 2.8)
ARM = 450.0                                          # 忍び返しの長さ
LEAN = math.radians(30)                              # 忍び返しの、鉛直からの傾き
BARBS = 3
BARB = 2.5
DIAMOND, GRID = 0, 1
LINES, SOLID, SHEET = range(3)
LIMITS = {LINES: 40000, SOLID: 8000}                 # 作ってよい金網の線の数
MESH_COLOR = (0.60, 0.64, 0.66)


class Fence:
    """1本の線の上の柵。posts = [(x, y, z, 向き, 種類), ...]（種類: end・corner・middle・gate）、spans = [(支柱, 次の支柱, 門か), ...]"""
    def __init__(self, points, closed, v, gate=None):
        self.posts, self.spans, self.long = [], [], 0.0
        for part in runs(points, closed, True):
            long = sum(_plan(a, b) for a, b in zip(part, part[1:]))
            if long / v["pitch"] > MOST:
                raise GuardError(_t("数が多すぎます。線を分けてください。", "Too many pieces. Split the line."))
            marks, doors = marks_of(long, v), []
            if gate is not None and self.long - 1e-6 <= gate < self.long + long:
                a = gate - self.long
                if a <= 300.0:                                       # 端とのすき間が細くなるときは、端に付ける
                    a = 0.0
                elif abs(long - a - v["gate_w"]) <= 300.0:
                    a = long - v["gate_w"]
                b = a + v["gate_w"]
                if b > long + 1e-6:
                    raise GuardError(_t("門扉が、線の角か端からはみ出します。位置か幅を変えてください。", "The gate runs past a corner or the end of the line. Change its position or width."))
                left = marks_of(a, v) if a > 1 else [a]
                right = [b + m for m in marks_of(long - b, v)] if long - b > 1 else [b]
                marks, doors, gate = left + right, [len(left) - 1], None
            spots = [list(p) + ["middle"] for p in walk(part, marks)]
            spots[0][4], spots[-1][4] = ("corner" if self.posts else "end"), "end"
            for i in doors:
                spots[i][4] = spots[i + 1][4] = "gate"
            start = len(self.posts)
            if self.posts and math.dist(self.posts[-1][:3], spots[0][:3]) < 1.0:
                old = self.posts[-1]
                old[3] += math.remainder(spots[0][3] - old[3], 2 * math.pi) / 2
                old[4] = "gate" if "gate" in (old[4], spots[0][4]) else "corner"
                spots, start = spots[1:], start - 1
            self.posts += spots
            self.spans += [[i, i + 1, i - start in doors] for i in range(start, len(self.posts) - 1)]
            self.long += long
        self.missed = gate is not None                              # 門の位置が、線の長さを超えている
        self.closed = closed and len(self.posts) > 3 and math.dist(self.posts[0][:3], self.posts[-1][:3]) < 1.0
        if self.closed:
            last = self.posts.pop()
            first = self.posts[0]
            turn = math.remainder(first[3] - last[3], 2 * math.pi)
            first[3] = last[3] + turn / 2
            first[4] = "gate" if "gate" in (first[4], last[4]) else "corner" if abs(turn) > math.radians(30) else "middle"
            self.spans[-1][1] = 0


def plan(edges, v):
    gate = v["gate_at"] if v["gate"] else None
    if not edges:
        return [Fence([(0.0, 0.0, 0.0), (v["length"], 0.0, 0.0)], False, v, gate)]
    lines = [line_points(e, v["scale"]) for e in edges]
    out = []
    for points, _ways, closed in RoadGeometry.join_edges(lines, 10.0):
        out.append(Fence(points, closed, v, gate if not out else None))
    return out


# ---------------------------------------------------------------- 1つのパネル
class Panel:
    """支柱と支柱の間。金網の線は、横が線に沿った長さ s、縦が地面からの高さ h の平面で考え、坂では縦にずらす"""
    def __init__(self, a, b, v, door):
        self.a, self.b, self.door = a, b, door
        self.flat = _plan(a, b)
        self.way = ((b[0] - a[0]) / self.flat, (b[1] - a[1]) / self.flat)
        self.rise = 0.0 if door else (b[2] - a[2]) / self.flat
        self.base = max(a[2], b[2]) if door else a[2]
        self.top = v["tall"] - RAIL[0] / 2
        self.low = v["gap"] + RAIL[0] / 2
        self.r = (GATE_POST[0] if door else v["post"]) / 2
        self.leaves = []
        if door:
            n = 2 if v["gate_w"] > 1500 else 1                       # 1.5 m より広い門は両開き
            free, play = self.flat - 2 * self.r, 20.0
            wide = (free - play * (n + 1)) / n
            self.leaves = [(self.r + play + i * (wide + play), self.r + play + i * (wide + play) + wide) for i in range(n)]

    def at(self, s, h):
        return self.a[0] + self.way[0] * s, self.a[1] + self.way[1] * s, self.base + self.rise * s + h

    def fields(self):
        """金網を張る範囲: [(s0, s1), ...]"""
        r = RAIL[0] / 2
        return [(a + r, b - r) for a, b in self.leaves] if self.door else [(self.r, self.flat - self.r)]

    def wires(self, v):
        """金網の線: [((s, h), (s, h)), ...]"""
        out, z0, z1 = [], self.low, self.top
        for s0, s1 in self.fields():
            if v["weave"] == GRID:
                n = max(1, round((s1 - s0) / v["mesh"]))
                out += [((s0 + (s1 - s0) * i / n, z0), (s0 + (s1 - s0) * i / n, z1)) for i in range(1, n)]
                m = max(1, round((z1 - z0) / (v["mesh"] * 3)))
                out += [((s0, z0 + (z1 - z0) * i / m), (s1, z0 + (z1 - z0) * i / m)) for i in range(1, m)]
                continue
            step, tall = v["mesh"] * math.sqrt(2), z1 - z0
            for i in range(1, math.ceil((s1 - s0 + tall) / step)):
                c = i * step                                         # 下の辺（左へ延ばした先も含む）と交わる所
                a, b = max(0.0, c - tall), min(s1 - s0, c)
                if b - a > 1.0:
                    out.append(((s0 + a, z0 + c - a), (s0 + b, z0 + c - b)))
                    out.append(((s1 - a, z0 + c - a), (s1 - b, z0 + c - b)))
        return out

    def braces(self, v):
        """中の補強線の高さ"""
        n = 1 if self.door else v["braces"]
        return [self.low + (self.top - self.low) * (i + 1) / (n + 1) for i in range(n)] if n else []


def panels(fences, v):
    return [Panel(f.posts[a], f.posts[b], v, door) for f in fences for a, b, door in f.spans]


def count_wires(v, long):
    """金網の線の、おおよその数"""
    if v["weave"] == GRID:
        return int(long / v["mesh"])
    return int(long / v["pitch"] * 2 * (v["pitch"] + v["tall"]) / (v["mesh"] * math.sqrt(2)))


# ---------------------------------------------------------------- 数量
def quantities(fences, v):
    q = {"long": sum(f.long for f in fences) / 1000, "area": 0.0, "rail": 0.0, "brace": 0.0, "barb": 0.0, "gates": 0, "steep": 0.0}
    for key in ("end", "corner", "middle", "gate"):
        q[key] = sum(1 for f in fences for p in f.posts if p[4] == key)
    steel = 0.0
    for p in panels(fences, v):
        slope = math.hypot(1.0, p.rise)
        q["steep"] = max(q["steep"], math.degrees(math.atan(abs(p.rise))))
        for s0, s1 in p.fields():
            q["area"] += (s1 - s0) * (p.top - p.low) / 1e6
            if not p.door:
                q["brace"] += (s1 - s0) * slope * len(p.braces(v)) / 1000
        if p.door:
            q["gates"] += 1
            steel += sum(3 * (b - a) + 2 * (p.top - p.low) for a, b in p.leaves) / 1000 * tube_mass(*RAIL)
        else:
            q["rail"] += 2 * (p.flat - 2 * p.r) * slope / 1000
            q["barb"] += BARBS * p.flat * slope / 1000 if v["barbed"] else 0.0
    posts = q["end"] + q["corner"] + q["middle"]
    q["holes"] = posts + q["gate"]
    q["steel"] = steel + posts * (v["tall"] + v["embed"]) / 1000 * tube_mass(v["post"], v["post_t"]) + q["gate"] * (v["tall"] + v["gate_embed"]) / 1000 * tube_mass(*GATE_POST) + q["rail"] * tube_mass(*RAIL)
    each = 2 / (v["mesh"] / 1000) if v["weave"] == DIAMOND else (1 + 1 / 3) / (v["mesh"] / 1000)
    q["net"] = q["area"] * each * 0.006165 * v["wire"] ** 2
    q["concrete"] = (posts * v["base_w"] ** 2 * v["base_h"] + q["gate"] * v["gate_base"] ** 2 * v["gate_deep"]) / 1e9 if v["base_w"] else 0.0
    return q


def table(q, v):
    pcs = _t("本", "pcs")
    out = [(_t("種類", "Type"), title_of(v), ""), (_t("延長（門扉を含む）", "Length (including the gate)"), round(q["long"], 2), "m"),
           (_t("中間の支柱", "Line posts"), q["middle"], pcs), (_t("端の支柱", "End posts"), q["end"], pcs), (_t("角の支柱", "Corner posts"), q["corner"], pcs)]
    if q["gates"]:
        out += [(_t("門柱", "Gate posts"), q["gate"], pcs), (_t("門扉", "Gate"), q["gates"], _t("か所", "pcs"))]
    out += [(_t("金網の面積", "Mesh area"), round(q["area"], 1), "m²"), (_t("胴縁（上下の横パイプ）", "Top and bottom rails"), round(q["rail"], 1), "m")]
    if q["brace"]:
        out.append((_t("中の補強線", "Tension wires"), round(q["brace"], 1), "m"))
    if q["barb"]:
        out.append((_t("有刺鉄線", "Barbed wire"), round(q["barb"], 1), "m"))
    out += [(_t("パイプの質量（計算）", "Pipe mass (calculated)"), round(q["steel"], 1), "kg"), (_t("金網の質量（めやす）", "Mesh mass (guide)"), round(q["net"], 1), "kg")]
    if q["concrete"]:
        out += [(_t("基礎ブロック", "Footing blocks"), q["holes"], _t("個", "pcs")), (_t("基礎のコンクリート（管の分を引かない）", "Footing concrete (tubes not deducted)"), round(q["concrete"], 2), "m³")]
    return out


def title_of(v):
    name = _t(f"金網フェンス 高さ {v['tall']:.0f} mm", f"Mesh fence, {v['tall']:.0f} mm high")
    return name + (_t("・忍び返し付き", ", with barbed wire") if v["barbed"] else "")


def size_rows(v):
    out = [(_t("支柱", "Post"), f"φ{v['post']:g} × {v['post_t']:g} × {v['tall'] + v['embed']:.0f}", "mm"), (_t("支柱の間隔", "Post spacing"), round(v["pitch"]), "mm"), (_t("埋込みの深さ", "Embedment"), round(v["embed"]), "mm"),
           (_t("胴縁（上下の横パイプ）", "Top and bottom rails"), f"φ{RAIL[0]:g} × {RAIL[1]:g}", "mm"),
           (_t("金網", "Mesh"), (_t("ひし形", "Diamond") if v["weave"] == DIAMOND else _t("縦横", "Grid")) + f" φ{v['wire']:g} × {v['mesh']:g}" + ("" if v["weave"] == DIAMOND else f" × {v['mesh'] * 3:g}"), "mm"),
           (_t("地面と金網のすき間", "Gap under the fence"), round(v["gap"]), "mm")]
    if v["base_w"]:
        out.append((_t("基礎", "Footing"), f"{v['base_w']:.0f} × {v['base_w']:.0f} × {v['base_h']:.0f}", "mm"))
    if v["gate"]:
        out.append((_t("門扉の幅（門柱の中心から中心）", "Gate width (post center to center)"), round(v["gate_w"]), "mm"))
        out.append((_t("門柱", "Gate posts"), f"φ{GATE_POST[0]:g} × {GATE_POST[1]:g}", "mm"))
    return out


def notes_of(q, v):
    out = [_t("寸法はカタログに合わせためやすです。風や人が押す力の計算はしていません。", "Sizes follow a catalog as a guide. Wind and crowd loads are not calculated.")]
    if q["steep"] >= 35:
        out.append(_t(f"坂が {q['steep']:.0f}° あります。35° 以上では、ふつうの金網フェンスは使えません。階段状にしてください。", f"The slope is {q['steep']:.0f} degrees. Ordinary mesh fences cannot be used at 35 degrees or more. Step the fence instead."))
    elif q["steep"] >= 10:
        out.append(_t(f"坂が {q['steep']:.0f}° あります。10° 以上では、傾斜用の金網を使います。", f"The slope is {q['steep']:.0f} degrees. Use mesh made for slopes at 10 degrees or more."))
    if v["barbed"]:
        out.append(_t("忍び返しが、道路やとなりの土地へ出ないようにしてください。人が触れる高さには使わないでください。", "Keep the barbed wire arms inside your own land, and do not use them within reach of people."))
        if v["tall"] < 1800:
            out.append(_t("忍び返しは、高さ 1800 mm 以上の柵に付けるのがふつうです。", "Barbed wire is normally fitted to fences 1800 mm high or more."))
    if v["base_w"] and v["base_h"] < v["embed"]:
        out.append(_t("支柱が基礎の底より下へ出ます。基礎を深くしてください。", "The posts go below the footing. Make the footing deeper."))
    return out


# ---------------------------------------------------------------- 形
def build(fences, v, step=None):
    k = v["scale"]
    posts, rails, wires, barbs, feet, doors = [], [], [], [], [], []
    side = 1 if v["left"] else -1
    out_x, out_z = ARM * math.sin(LEAN), ARM * math.cos(LEAN)

    def _tip(p, share=1.0):
        """忍び返しの腕の上の点。角では、両側の線に届くように長くする"""
        return p[0] - math.sin(p[3]) * side * out_x * share, p[1] + math.cos(p[3]) * side * out_x * share, p[2] + v["tall"] + out_z * share
    for f in fences:
        for p in f.posts:
            gate = p[4] == "gate"
            size, deep, w, h = (GATE_POST[0], v["gate_embed"], v["gate_base"], v["gate_deep"]) if gate else (v["post"], v["embed"], v["base_w"], v["base_h"])
            posts.append(pipe((p[0], p[1], p[2] - deep), (p[0], p[1], p[2] + v["tall"]), size, k))
            if v["barbed"]:
                posts.append(pipe((p[0], p[1], p[2] + v["tall"] - 10), _tip(p), 34.0, k))
            if v["base_w"] and w and h:
                box = Part.makeBox(w * k, w * k, h * k, FreeCAD.Vector(-w / 2, -w / 2, -h) * k)
                box.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), math.degrees(p[3]))
                box.translate(vec(p[:3]) * k)
                feet.append(box)
        for a, b, door in f.spans:
            if v["barbed"] and not door:
                for i in range(BARBS):
                    share = (i + 1) / BARBS * 0.96
                    barbs.append((_tip(f.posts[a], share), _tip(f.posts[b], share)))
    whole = panels(fences, v)
    for n, p in enumerate(whole):
        if p.door:
            for s0, s1 in p.leaves:
                r = RAIL[0] / 2
                for s in (s0 + r, s1 - r):
                    doors.append(pipe(p.at(s, p.low - r), p.at(s, p.top + r), RAIL[0], k))
                for h in (p.low, (p.low + p.top) / 2, p.top):
                    doors.append(pipe(p.at(s0 + r, h), p.at(s1 - r, h), RAIL[0], k))
        else:
            for h in (p.low, p.top):
                rails.append(pipe(p.at(0, h), p.at(p.flat, h), RAIL[0], k))
        if v["show"] == SHEET:
            for s0, s1 in p.fields():
                corners = [vec(p.at(s, h)) * k for s, h in ((s0, p.low), (s1, p.low), (s1, p.top), (s0, p.top))]
                wires.append(Part.Face(Part.makePolygon(corners + corners[:1])).extrude(FreeCAD.Vector(-p.way[1], p.way[0], 0) * (v["wire"] * k)))
        else:
            lines = [(p.at(*a), p.at(*b), v["wire"]) for a, b in p.wires(v)]
            lines += [(p.at(s0, h), p.at(s1, h), BRACE) for s0, s1 in p.fields() if not p.door for h in p.braces(v)]
            wires += [Part.makeLine(vec(a) * k, vec(b) * k) if v["show"] == LINES else pipe(a, b, size, k) for a, b, size in lines]
        if step and n % 5 == 0:
            step(n / len(whole))
    out = [(name, label, Part.makeCompound(shapes), color) for name, label, shapes, color in (
        ("MeshFence_Posts", _t("支柱", "Posts"), posts, v["color"]), ("MeshFence_Rails", _t("胴縁", "Rails"), rails, v["color"]), ("MeshFence_Gate", _t("門扉", "Gate"), doors, v["color"]),
        ("MeshFence_Barbs", _t("有刺鉄線", "Barbed wire"), [Part.makeLine(vec(a) * k, vec(b) * k) if v["show"] == LINES else pipe(a, b, BARB, k) for a, b in barbs], MESH_COLOR),
        ("MeshFence_Footings", _t("基礎", "Footings"), feet, CONCRETE)) if shapes]
    out.append(("MeshFence_Mesh", _t("金網", "Mesh"), Part.makeCompound(wires), MESH_COLOR, 65 if v["show"] == SHEET else 0))
    return out


# ---------------------------------------------------------------- 画面
class MeshFenceDialog(Kit.KitDialog):
    PICTURE = (460, 320)

    def __init__(self, edges, parent=None):
        super(MeshFenceDialog, self).__init__(_t("金網フェンスを作る", "Chain-Link Fence"), parent)
        self.edges, self.fences = edges, []
        self.combo_tall = self.combo(_t("高さ:", "Height:"), [f"{s[0]} mm" for s in SPECS], 2)
        self.combo_tall.currentIndexChanged.connect(self.fill)
        self.combo_weave = self.combo(_t("金網の形:", "Mesh type:"), [_t("ひし形金網", "Diamond (chain-link)"), _t("縦横の金網（溶接）", "Welded grid")])
        self.spin_mesh = self.spin(_t("網目の大きさ:", "Mesh size:"), 50, 25, 150, 5, decimals=0)
        self.spin_wire = self.spin(_t("金網の線の太さ:", "Mesh wire thickness:"), 3.2, 2.0, 6.0, 0.4)
        self.combo_color = self.combo(_t("柱の色:", "Post color:"), [_t(ja, en) for ja, en, _c in COLORS], 5)
        self.chk_barbed = self.check(_t("忍び返し（有刺鉄線3本）を付ける", "Add barbed wire arms (3 strands)"))
        self.combo_side = self.combo(_t("忍び返しを倒す側:", "Arms lean to the:"), [_t("進む方向の左", "Left of the line"), _t("進む方向の右", "Right of the line")])
        self.chk_gate = self.check(_t("門扉を付ける", "Add a gate"))
        self.spin_gate_w = self.spin(_t("門扉の幅:", "Gate width:"), 1000, 800, 8000, 100, decimals=0)
        self.spin_gate_at = self.spin(_t("門扉の位置（線の始まりから）:", "Gate position (from the start):"), 4000, 0, 1000000, 500, decimals=0)
        self.spin_pitch = self.spin(_t("支柱の間隔:", "Post spacing:"), 2000, 1000, 3000, 100, decimals=0)
        self.spin_embed = self.spin(_t("埋込みの深さ:", "Embedment:"), 250, 50, 1500, 50, decimals=0)
        self.spin_base_w = self.spin(_t("基礎の幅（0 = 基礎なし）:", "Footing width (0 = none):"), 180, 0, 1000, 10, decimals=0)
        self.spin_base_h = self.spin(_t("基礎の深さ:", "Footing depth:"), 450, 100, 1500, 50, decimals=0)
        self.chk_even = self.check(_t("支柱を等間隔に割り付ける（端に半端を出さない）", "Space the posts evenly (no short span at the end)"))
        self.combo_show = self.combo(_t("金網の描き方:", "Draw the mesh as:"), [_t("線（ふだんはこれ）", "Lines (normal)"), _t("立体（3Dプリント・ほかのソフト用。重い）", "Solids (for 3D printing or other software; heavy)"), _t("半透明の板（軽い）", "See-through sheets (light)")])
        self.spin_length = self.spin(_t("延長（線を選んでいないとき）:", "Length (without a line):"), 10000, 1000, 1000000, 1000, decimals=0)
        self.combo_scale = self.combo(_t("図面の単位:", "Drawing unit:"), [_t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"), _t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        self.button(_t("数量をExcelに出す", "Export to Excel"), self.export)
        self.chk_barbed.toggled.connect(self.fill)
        self.fill()
        self.start()

    def fill(self, *_args):
        """高さを選び直したら、その高さの埋込みと基礎を入れる"""
        tall, _post, embed, wide, deep, _braces = SPECS[self.combo_tall.currentIndex()]
        ready, self._ready = self._ready, False
        if self.chk_barbed.isChecked() and tall <= 2000:             # 忍び返しの分、基礎を大きくする
            wide = 250
        for box, value in ((self.spin_embed, embed), (self.spin_base_w, wide), (self.spin_base_h, deep)):
            box.setValue(value)
        self._ready = ready
        self.refresh()

    def values(self):
        tall, post, _embed, _wide, _deep, braces = SPECS[self.combo_tall.currentIndex()]
        base_w, base_h, embed = self.spin_base_w.value(), self.spin_base_h.value(), self.spin_embed.value()
        return {"tall": float(tall), "post": post[0], "post_t": post[1], "braces": braces, "weave": self.combo_weave.currentIndex(), "mesh": self.spin_mesh.value(), "wire": self.spin_wire.value(),
                "color": COLORS[self.combo_color.currentIndex()][2], "barbed": self.chk_barbed.isChecked(), "left": self.combo_side.currentIndex() == 0, "gate": self.chk_gate.isChecked(),
                "gate_w": self.spin_gate_w.value(), "gate_at": self.spin_gate_at.value(), "gate_embed": max(embed, 400.0), "gate_base": max(base_w, 400.0) if base_w else 0.0, "gate_deep": max(base_h, 600.0),
                "pitch": self.spin_pitch.value(), "embed": embed, "base_w": base_w, "base_h": base_h if base_w else 0.0, "gap": 50.0, "even": self.chk_even.isChecked(), "show": self.combo_show.currentIndex(),
                "length": self.spin_length.value(), "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0}

    def status(self):
        v = self.values()
        self.spin_length.setEnabled(not self.edges)
        self.combo_scale.setEnabled(bool(self.edges))
        self.combo_side.setEnabled(v["barbed"])
        self.spin_gate_w.setEnabled(v["gate"])
        self.spin_gate_at.setEnabled(v["gate"])
        self.spin_base_h.setEnabled(v["base_w"] > 0)
        self.fences = []
        try:
            self.fences = [f for f in plan(self.edges, v) if f.spans]
            if not self.fences:
                raise GuardError(_t("使える線がありません。", "No usable line was found."))
            if v["gate"] and self.fences[0].missed:
                raise GuardError(_t("門扉の位置が、線の長さを超えています。", "The gate position is beyond the end of the line."))
            if v["show"] in LIMITS and count_wires(v, sum(f.long for f in self.fences)) > LIMITS[v["show"]]:
                raise GuardError(_t("金網の線が多すぎます。「半透明の板」で描くか、網目を大きくするか、線を分けてください。", "Too many mesh wires. Draw see-through sheets, use a larger mesh, or split the line."))
        except GuardError as e:
            return [], [str(e)], False
        q = quantities(self.fences, v)
        lines = [f"{a}: <b>{b:,}</b> {c}" if isinstance(b, (int, float)) else f"<b>{b}</b>" for a, b, c in table(q, v)]
        return lines, notes_of(q, v), True

    def paint(self, painter, width, height):
        """2スパン（門扉があれば1つは門扉）の正面の絵"""
        v = self.values()
        deep = max(v["embed"], v["base_h"], 300.0)
        spots = [0.0, v["pitch"], v["pitch"] + (v["gate_w"] if v["gate"] else v["pitch"])]
        high = v["tall"] + (ARM * math.cos(LEAN) if v["barbed"] else 0)
        place, _k = Kit.fit([(-300, -deep - 60), (spots[-1] + 300, high + 60)], width, height)
        color = tuple(int(c * 255) for c in v["color"])

        def _box(x0, x1, z0, z1, fill, line=(40, 50, 65)):
            Kit.polygon(painter, place, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], fill, line)
        _box(-300, spots[-1] + 300, -deep - 60, 0, (230, 215, 190), None)
        for i, (a, b) in enumerate(zip(spots, spots[1:])):
            p = Panel((a, 0.0, 0.0), (b, 0.0, 0.0), v, v["gate"] and i == 1)
            step = max(1, int(len(p.wires(v)) / 160))
            for (s0, h0), (s1, h1) in p.wires(v)[::step]:
                Kit.polygon(painter, place, [(a + s0, h0), (a + s1, h1)], None, (130, 145, 155))
            for s0, s1 in p.leaves or [(0.0, b - a)]:
                for h in (p.low, p.top):
                    _box(a + s0, a + s1, h - RAIL[0] / 2, h + RAIL[0] / 2, color)
                if p.door:
                    for s in (s0, s1 - RAIL[0]):
                        _box(a + s, a + s + RAIL[0], p.low, p.top, color)
        for i, x in enumerate(spots):
            gate = v["gate"] and i > 0
            r, w, h = (GATE_POST[0] / 2, v["gate_base"] / 2, v["gate_deep"]) if gate else (v["post"] / 2, v["base_w"] / 2, v["base_h"])
            if w:
                _box(x - w, x + w, -min(h, deep), 0, (190, 192, 190))
            _box(x - r, x + r, -min(v["gate_embed"] if gate else v["embed"], deep), high, color)
        if v["barbed"]:
            for i in range(BARBS):
                z = v["tall"] + ARM * math.cos(LEAN) * (i + 1) / BARBS * 0.96
                Kit.polygon(painter, place, [(spots[0], z), (spots[1] if v["gate"] else spots[-1], z)], None, (90, 100, 110))

    def export(self):
        self.refresh()
        if not self._good:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("数量をExcelに出す", "Export to Excel"), _t("金網フェンスの数量.xlsx", "mesh_fence_quantities.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        path = path if path.lower().endswith(".xlsx") else path + ".xlsx"
        v = self.values()
        try:
            save_excel(path, quantities(self.fences, v), v)
        except Exception as e:
            FreeCAD.Console.PrintError(f"MeshFence: {e}\n")
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(
                f"保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてください。\n{e}", f"Could not save. If the file is open in Excel, close it first.\n{e}"))
            return
        QtWidgets.QMessageBox.information(self, _t("保存", "Saved"), _t(f"保存しました: {path}", f"Saved: {path}"))


def save_excel(path, q, v):
    head = [(h, "head") for h in (_t("項目", "Item"), _t("値", "Value"), _t("単位", "Unit"))]

    def _rows(items):
        return [[(a, "label"), (b, "metre" if isinstance(b, float) else "center"), (c, "center")] for a, b, c in items]
    lines = [[(_t("金網フェンスの数量表", "Chain-Link Fence Quantities"), "title")], [], head] + _rows(table(q, v))
    lines += [[], [(_t("寸法", "Sizes"), "bold")], head] + _rows(size_rows(v)) + [[]] + [[(f"・{n}", "note")] for n in notes_of(q, v)]
    SheetFile.save(path, [SheetFile.Sheet(_t("数量", "Quantities"), [44, 52, 12], lines, 0, False)])


class Tool_MakeMeshFence:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "mesh_fence.png"), "MenuText": "金網フェンスを作る",
                "ToolTip": "選んだ線に沿って、金網フェンスを作ります。高さ 1200～3000 mm、ひし形か縦横の金網を選べ、門扉、忍び返し（有刺鉄線）、基礎も付けられます。支柱の数や金網の面積などの数量も出します"}

    def Activated(self):
        dlg = MeshFenceDialog(selected_lines(), FreeCADGui.getMainWindow())
        if dlg.run():
            v, fences = dlg.values(), dlg.fences
            busy = _t("柵を並べています...", "Placing the barrier...")
            Kit.create(_t("金網フェンスを作る", "Chain-Link Fence"), "MeshFence", lambda step: build(fences, v, lambda rate: step(5 + int(rate * 80), busy)))


FreeCADGui.addCommand("Construction_MakeMeshFence", Tool_MakeMeshFence())

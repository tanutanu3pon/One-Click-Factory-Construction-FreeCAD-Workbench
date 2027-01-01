# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeManhole.py
"""人孔（マンホール）を作る。深さに合わせて部材を選び、管・インバート・副管・基礎まで作って、数量をExcelに出す"""
import datetime
import math
import os

import FreeCAD
import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.Manhole as Manhole
import Core.Progress as Progress
import Core.SheetFile as SheetFile
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step

SECTION = (400, 420)
PLAN = (400, 260)
RED = "#c62828"
ROWS = 4                # 管の数（下流1本と、流れこむ管3本まで）
OUTSIDE = 700.0         # 壁から外へ出す管の長さ
UP = FreeCAD.Vector(0, 0, 1)
COLORS = {"base": (0.62, 0.63, 0.62), "body": (0.73, 0.74, 0.73), "wall": (0.78, 0.79, 0.78), "cone": (0.72, 0.73, 0.72), "slab": (0.72, 0.73, 0.72), "ring": (0.66, 0.67, 0.67),
          "mortar": (0.55, 0.56, 0.56), "frame": (0.28, 0.30, 0.33), "lid": (0.36, 0.38, 0.41), "bench": (0.63, 0.61, 0.56), "steps": (0.20, 0.45, 0.72), "pipe": (0.55, 0.62, 0.68),
          "seal": (0.18, 0.19, 0.20), "drop": (0.55, 0.62, 0.68), "guard": (0.66, 0.66, 0.63), "gravel": (0.52, 0.47, 0.40), "lean": (0.58, 0.59, 0.58)}


def why(e):
    texts = {
        "shallow": lambda: _t("深さが足りません。この人孔の部材が入る深さにしてください。", "Too shallow for the parts of this manhole."),
        "fit": lambda: _t("この深さに合う部材の組み合わせがありません。深さを変えるか、小さい号数にしてください。", "No combination of parts fits this depth. Change the depth or use a smaller size."),
        "holes": lambda: _t("管の穴が、部材の継ぎ目や上の端にかかってしまいます。段差か深さを変えるか、管を細くしてください。", "A pipe hole hits a joint or the top of the wall. Change the drop, the depth or the pipe size."),
        "narrow": lambda: _t("内のりは 600 mm 以上にしてください。", "The inside must be at least 600 mm."),
        "wide": lambda: _t(f"{e.value} の管が太すぎて、この人孔の中に入りません。号数を大きくしてください。", f"The {e.value} pipe is too large for this manhole. Use a larger size."),
        "same": lambda: _t("同じ向き、同じ高さの管があります。角度を変えてください。", "Two pipes share the same direction and level. Change an angle."),
    }
    return texts[e.reason]() if e.reason in texts else str(e)


def pipe_name(p):
    return _t("下流", "Outlet") if p.number == 0 else _t(f"流入{p.number}", f"Inlet {p.number}")


def pipe_text(kind, size):
    return f"{_t(*Manhole.PIPES[kind][:2])} φ{size}"


def kind_text(v):
    if v["cast"]:
        size = f"{v['wide']:g}×{v['deep']:g}" if v["form"] == Manhole.BOX else f"φ{v['wide']:g}"
        return _t(f"現場打ち人孔（内のり {size}）", f"Cast-in-place manhole ({size})")
    kind = Manhole.KINDS[v["kind"]]
    return _t(kind.ja, kind.en) + (_t(" Ⅱ種", ", class II") if v["strong"] and kind.thick else "")


# ---------------------------------------------------------------- 選んである点
def picked_points():
    """選んである点の位置。面や線も選んであるときは、点だけを使う"""
    out = []
    if not FreeCAD.ActiveDocument:
        return out
    for s in FreeCADGui.Selection.getSelectionEx():
        for shape in list(s.SubObjects or ()) or [getattr(s.Object, "Shape", None)]:
            if shape is not None and not shape.isNull() and len(shape.Vertexes) == 1:
                p = shape.Vertexes[0].Point
                if all((p - q).Length > 1e-6 for q in out):
                    out.append(FreeCAD.Vector(p))
    return out


# ---------------------------------------------------------------- 形
class Maker:
    """図面の単位に合わせて形を作る。k = 1 mm の大きさ"""
    def __init__(self, v):
        self.v, self.k = v, v["scale"]
        self.shape, self.wide, self.deep = Manhole.room_of(v)
        a = math.radians(v["ladder"])
        self.side = (math.cos(a), math.sin(a))              # 足掛金物の向き

    def at(self, x, y, z):
        return FreeCAD.Vector(x * self.k, y * self.k, z * self.k)

    def turned(self, a, b, z):
        """足掛金物の向きに a、その左へ b だけ進んだ点"""
        c, s = self.side
        return self.at(a * c - b * s, a * s + b * c, z)

    def rod(self, one, two, radius):
        return Part.makeCylinder(radius * self.k, (two - one).Length, one, two - one)

    def prism(self, shape, wide, deep, z, tall, shift=0.0):
        """丸・長円・四角の柱"""
        if shape == Manhole.ROUND:
            return Part.makeCylinder(wide / 2 * self.k, tall * self.k, self.turned(shift, 0, z), UP)
        a, b = wide / 2, deep / 2
        if shape == Manhole.BOX:
            points = [self.turned(x, y, z) for x, y in ((-a, -b), (a, -b), (a, b), (-a, b))]
            wire = Part.makePolygon(points + points[:1])
        else:
            h = a - b
            p = [self.turned(x, y, z) for x, y in ((-h, -b), (h, -b), (a, 0), (h, b), (-h, b), (-a, 0))]
            wire = Part.Wire([Part.LineSegment(p[0], p[1]).toShape(), Part.Arc(p[1], p[2], p[3]).toShape(), Part.LineSegment(p[3], p[4]).toShape(), Part.Arc(p[4], p[5], p[0]).toShape()])
        return Part.Face(wire).extrude(self.at(0, 0, tall))

    def taper(self, low, z0, shift0, high, z1, shift1):
        """中心がずれた、円すいの形"""
        wires = [Part.Wire([Part.makeCircle(r * self.k, self.turned(s, 0, z), UP)]) for r, s, z in ((low, shift0, z0), (high, shift1, z1))]
        return Part.makeLoft(wires, True, True)

    def block(self, b):
        """積む部材1つの形"""
        if b.role == "base":
            return self.prism(b.shape, b.wide, b.deep, b.z, b.tall)
        if b.role == "cone":
            outer = self.taper(b.wide / 2 + b.wall, b.z, b.shift, max(Manhole.NECK, b.top / 2 + 110), b.z + b.tall, b.top_shift)
            return Kit.carve(outer, [self.taper(b.wide / 2, b.z, b.shift, b.top / 2, b.z + b.tall, b.top_shift)])
        outer = self.prism(b.shape, b.wide + 2 * b.wall, b.deep + 2 * b.wall, b.z, b.tall, b.shift)
        if b.role == "slab":
            return Kit.carve(outer, [self.prism(Manhole.ROUND, b.top, b.top, b.z - 5, b.tall + 10, b.top_shift)])
        return Kit.carve(outer, [self.prism(b.shape, b.wide, b.deep, b.z - 5, b.tall + 10, b.shift)])

    def reach(self, angle):
        """中心から、内側の面と外側の面まで"""
        wall = self.v["blocks"][1].wall
        return (Manhole.ray(self.shape, self.wide, self.deep, angle, self.v["ladder"]),
                Manhole.ray(self.shape, self.wide + 2 * wall, self.deep + 2 * wall, angle, self.v["ladder"]))

    def radial(self, angle, start, end, z, radius):
        a = math.radians(angle)
        return self.rod(self.at(start * math.cos(a), start * math.sin(a), z), self.at(end * math.cos(a), end * math.sin(a), z), radius)

    def section(self, angle, distance, z, radius, top):
        """溝の断面（下が半円、上はまっすぐ）。angle の向きの、中心から distance の所に、流れに直角に立てる"""
        a = math.radians(angle)
        c, s = math.cos(a), math.sin(a)

        def _p(y, h):
            return self.at(distance * c - y * s, distance * s + y * c, h)

        mid = z + radius
        top = max(top, mid + 5)
        return Part.Face(Part.Wire([Part.Arc(_p(-radius, mid), _p(0, z), _p(radius, mid)).toShape(), Part.LineSegment(_p(radius, mid), _p(radius, top)).toShape(),
                                    Part.LineSegment(_p(radius, top), _p(-radius, top)).toShape(), Part.LineSegment(_p(-radius, top), _p(-radius, mid)).toShape()]))

    def channel(self, angle, radius, level, top):
        """流入の向きから下流へ流れる溝。まっすぐか、なめらかな曲がり"""
        far = max(self.wide, self.deep) / 2 * (1.2 if self.shape == Manhole.BOX else 1.02)
        phi = (angle + 180) % 360 - 180                     # -180～180
        face = self.section(angle, far, level, radius, top)
        if abs(abs(phi) - 180) < 0.5:
            return [face.extrude(self.at(-2 * far * math.cos(math.radians(angle)), -2 * far * math.sin(math.radians(angle)), 0))]
        half = math.radians(abs(phi)) / 2
        bend = far * math.tan(half)
        if bend < radius * 1.15:                            # 向きが近すぎて曲げられないときは、まん中で合わせる
            a = math.radians(angle)
            return [face.extrude(self.at(-far * math.cos(a), -far * math.sin(a), 0)), self.section(0, far, level, radius, top).extrude(self.at(-far, 0, 0)),
                    Part.makeCylinder(radius * self.k, max(5.0, top - level - radius) * self.k, self.at(0, 0, level + radius), UP), Part.makeSphere(radius * self.k, self.at(0, 0, level + radius))]
        way = math.radians(phi / 2)
        center = self.at(far / math.cos(half) * math.cos(way), far / math.cos(half) * math.sin(way), 0)
        return [face.revolve(center, UP, (180 - abs(phi)) * (1 if phi > 0 else -1))]


def build(v, step=None):
    """部品ごとの形: [(名前, 種類, 形), ...]。下流が x の正の向き、z = 0 が地面"""
    m, blocks, out = Maker(v), v["blocks"], []
    bottom, level = blocks[1].z, -v["depth"]
    holes = Manhole.holes_of(v)
    pipes, seals, drops, guards, room = [], [], [], [], m.prism(m.shape, m.wide, m.deep, bottom - 5, blocks[1].tall + sum(b.tall for b in blocks[2:]) + 10)
    cuts = []
    for h in holes:
        near, far = m.reach(h.angle)
        cuts.append((h, m.radial(h.angle, near * 0.5, far + 60, h.z, h.radius)))

    # 部材。同じ種類が続くときは番号を付ける
    names = [_t(*b.text) for b in blocks]
    for i, b in enumerate(blocks):
        shape = m.block(b)
        if b.role in ("body", "wall") and b.shift == 0:
            found = [(h, c) for h, c in cuts if h.z + h.radius > b.z and h.z - h.radius < b.z + b.tall]
            for h, c in found:                              # 穴のすき間をふさぐ継手
                seals.append(Kit.carve(shape.common(c), [m.radial(h.angle, 0.0, max(m.reach(h.angle)) + 100, h.z, h.outer / 2)]))
            shape = Kit.carve(shape, [c for _h, c in found])
        size = f" H{b.tall:g}" if b.role != "base" else f" t{b.tall:g}"
        out.append((names[i] + size, b.role, shape))
        if step:
            step((i + 1) / len(blocks) * 0.5)

    # 管と副管
    for p in v["pipes"]:
        near, far = m.reach(p.angle)
        z = level + p.rise + p.inner / 2
        end = far + OUTSIDE
        if p.drop:
            inner, outer, _size = p.drop
            place = far + 150 + outer / 2
            low = level + inner / 2
            a = math.radians(p.angle)
            spot = (place * math.cos(a), place * math.sin(a))
            end = max(end, place + outer / 2 + 400)
            solids = []
            for r, extra in ((outer / 2, 0.0), (inner / 2, 5.0)):
                shaft = m.rod(m.at(*spot, low), m.at(*spot, z), r)
                foot = m.radial(p.angle, near * 0.6 - extra, place, low, r)
                solids.append(Kit.join(shaft, [foot, Part.makeSphere(r * m.k, m.at(*spot, low))]))
            hollow = m.radial(p.angle, near * 0.55, end + 5, z, p.inner / 2)
            drops.append(Kit.carve(solids[0], [solids[1], room, hollow]))
            pipe = Kit.carve(m.radial(p.angle, near * 0.6, end, z, p.outer / 2), [hollow, room, m.rod(m.at(*spot, low), m.at(*spot, z), inner / 2)])
            if v["guard"]:
                cover = m.rod(m.at(*spot, low - outer / 2 - 100), m.at(*spot, z - p.outer / 2), outer / 2 + 100)
                shell = m.prism(m.shape, m.wide + 2 * blocks[1].wall, m.deep + 2 * blocks[1].wall, bottom - 1000, -bottom + 1000)
                guards.append(Kit.carve(cover, [solids[0], shell]))
        else:
            pipe = Kit.carve(m.radial(p.angle, near * 0.6, end, z, p.outer / 2), [m.radial(p.angle, near * 0.55, end + 5, z, p.inner / 2), room])
        pipes.append(pipe)
    out.append((_t("管", "Pipes"), "pipe", Part.makeCompound(pipes)))
    out.append((_t("管の継手", "Pipe seals"), "seal", Part.makeCompound(seals)))
    if drops:
        out.append((_t("副管", "Drop pipes"), "drop", Part.makeCompound(drops)))
    if guards:
        out.append((_t("副管を巻くコンクリート", "Drop pipe concrete"), "guard", Part.makeCompound(guards)))
    if step:
        step(0.7)

    # インバート
    crest, reach = Manhole.bench_of(v), max(m.wide, m.deep) / 2 * (1.42 if m.shape == Manhole.BOX else 1.0)
    tall = crest - bottom + 0.1 * reach
    body = m.prism(m.shape, m.wide, m.deep, bottom, tall)
    tools = [Part.makeCone(0.0, reach * 1.5 * m.k, reach * 0.15 * m.k, m.at(0, 0, crest), UP)]
    top = crest + 0.2 * reach
    inlets = [(p.angle, (p.drop[0] if p.drop else p.inner) / 2) for p in v["pipes"][1:]] or [(180.0, v["pipes"][0].inner / 2)]
    for angle, radius in inlets:
        tools += m.channel(angle, radius, level, top)
    main = v["pipes"][0].inner / 2
    if main > max(r for _a, r in inlets) + 1:               # 下流の管が太いときは、出口を広げる
        far = m.reach(0)[0]
        tools.append(m.section(0, far * 1.05, level, main, top).extrude(m.at(-far * 0.6, 0, 0)))
    out.append((_t("インバート", "Channel and benching"), "bench", Kit.carve(body, tools)))

    # 足掛金物
    marks, _lost = Manhole.rungs(blocks, v)
    bars, wall = [], m.wide / 2
    for z in marks:
        a, b, c, d = m.turned(wall + 40, -150, z), m.turned(wall - 150, -150, z), m.turned(wall - 150, 150, z), m.turned(wall + 40, 150, z)
        bars += [m.rod(a, b, 11), m.rod(b, c, 11), m.rod(c, d, 11)] + [Part.makeSphere(11 * m.k, p) for p in (b, c)]
    if bars:
        out.append((_t("足掛金物", "Steps"), "steps", Part.makeCompound(bars)))

    # ふた・受枠・調整モルタル
    last = blocks[-1]
    shift, z = last.top_shift if last.role in ("cone", "slab") else last.shift, last.z + last.tall
    mortar = Kit.carve(m.prism(Manhole.ROUND, 2 * Manhole.NECK, 0, z, v["mortar"], shift), [m.prism(Manhole.ROUND, Manhole.OPEN, 0, z - 5, v["mortar"] + 10, shift)])
    out.append((_t("調整モルタル", "Bedding mortar"), "mortar", mortar))
    z += v["mortar"]
    frame = Kit.join(m.prism(Manhole.ROUND, 2 * Manhole.NECK, 0, z, 20, shift), [m.prism(Manhole.ROUND, 710, 0, z, -z, shift)])
    out.append((_t("受枠", "Frame"), "frame", Kit.carve(frame, [m.prism(Manhole.ROUND, Manhole.OPEN, 0, z - 5, -z + 10, shift), m.prism(Manhole.ROUND, 654, 0, -50, 60, shift)])))
    pads = []
    for i in range(-3, 4):
        for j in range(-3, 4):
            if math.hypot(i, j) * 82 < 270:
                pads.append(m.prism(Manhole.ROUND, 58, 0, -8, 8, 0).translated(m.turned(shift + i * 82, j * 82, 0)))
    out.append((_t("ふた", "Cover"), "lid", Kit.join(m.prism(Manhole.ROUND, 648, 0, -50, 43, shift), pads)))

    # 基礎
    base, z = blocks[0], blocks[0].z
    for role, text, thick, grow in (("lean", _t("均しコンクリート", "Lean concrete"), v["lean"], v["spread"]), ("gravel", _t("基礎砕石", "Crushed stone base"), v["gravel"], v["spread"])):
        if thick > 0:
            out.append((text, role, m.prism(base.shape, base.wide + 2 * grow, base.deep + 2 * grow, z - thick, thick)))
            z -= thick
    if v["open"]:                                           # 前の半分を切り取って、中を見せる
        far = max(m.wide, m.deep) + 4000
        knife = Part.makeBox(2 * far * m.k, far * m.k, (-z + 200) * m.k, m.at(-far, -far, z - 100))
        cut = []
        for name, role, shape in out:
            rest = shape.cut(knife)
            if not rest.isNull() and rest.Solids:
                cut.append((name, role, rest))
        out = cut
    if step:
        step(1.0)
    return out


# ---------------------------------------------------------------- 数量
def table(q, v):
    """[(項目, 値, 単位), ...]（人孔1か所の分）"""
    blocks = v["blocks"]
    out = [(_t("種類", "Type"), kind_text(v), ""), (_t("地面から管底までの深さ", "Depth to invert"), round(v["depth"] / 1000, 3), "m")]
    count = {}
    for b in blocks:
        if v["cast"] and b.role != "ring":
            continue
        key = (_t(*b.text), b.tall)
        count[key] = count.get(key, 0) + 1
    for (name, tall), n in count.items():
        out.append((f"{name} {'t' if name == _t('底版', 'Base slab') else 'H'}{tall:g}", n, _t("個", "pcs")))
    if v["cast"]:
        out += [(_t("人孔のコンクリート", "Structural concrete"), round(q["concrete"], 2), "m³"), (_t("型枠", "Formwork"), round(q["form"], 1), "m²")]
    out += [(_t("ふたと受枠（φ600）", "Cover and frame (600 dia.)"), 1, _t("組", "set")), (_t("調整モルタル", "Bedding mortar"), round(q["mortar"], 3), "m³")]
    if q["rungs"]:
        out.append((_t("足掛金物", "Steps"), q["rungs"], _t("本", "pcs")))
    if not v["cast"]:
        out.append((_t("継ぎ目の止水材", "Joint seals"), q["seals"], _t("か所", "pcs")))
    for size, n in sorted(q["holes"].items()):
        out.append((_t(f"管の穴あけ φ{size}", f"Pipe holes, {size} dia."), n, _t("か所", "pcs")))
    out += [(_t("管の継手", "Pipe seals"), sum(q["holes"].values()), _t("個", "pcs")), (_t("インバートコンクリート", "Benching concrete"), round(q["bench"], 3), "m³"), (_t("インバートの上塗り（約）", "Benching finish (approx.)"), round(q["coat"], 2), "m²")]
    if q["drops"] > 0:
        out.append((_t("副管の高さの合計", "Drop pipes, total height"), round(q["drops"], 2), "m"))
    if q["guard"] > 0:
        out.append((_t("副管を巻くコンクリート（約）", "Drop pipe concrete (approx.)"), round(q["guard"], 3), "m³"))
    if q["lean"] > 0:
        out.append((_t("均しコンクリート", "Lean concrete"), round(q["lean"], 3), "m³"))
    if q["gravel"] > 0:
        out += [(_t(f"基礎砕石（厚さ {v['gravel']:g} mm）", f"Crushed stone base ({v['gravel']:g} mm)"), round(q["bed"], 2), "m²"), (_t("基礎砕石の体積", "Crushed stone base, volume"), round(q["gravel"], 3), "m³")]
    out.append((_t("部材の質量の合計（ふたを除く）", "Mass of the parts (without cover)"), round(q["mass"], 2), "t"))
    if not v["cast"]:
        out.append((_t("いちばん重い部材", "Heaviest part"), round(q["heavy"], 2), "t"))
    return out


def basis(v):
    out = []
    if not v["cast"]:
        out.append(_t("部材の寸法と質量は、組立マンホールのカタログの参考値です。メーカーで少し違うので、注文の前に確かめてください。",
                      "Part sizes and masses are catalog reference values for Japanese precast manholes. Check with the maker before ordering."))
    out += [_t("つなげる管の太さの限度は、壁を大きく弱めないための、カタログの目安です。", "Pipe size limits are catalog guides that keep the wall strong enough."),
            _t("鉄筋・浮き上がり・地震・地盤の計算はしていません。材料のロスは入っていません。", "Reinforcement, uplift, earthquake and ground are not calculated. No waste is included."),
            _t("インバートの形、足掛金物の向き、副管の付け方は、市町村の標準図に合わせてください。", "Match the benching, step position and drop pipes to the local standard drawings.")]
    return out


def save_excel(path, v, q, count):
    head = [(h, "head") for h in (_t("項目", "Item"), _t("値", "Value"), _t("単位", "Unit"))]

    def _lines(items):
        return [[(a, "label"), (float(b) if isinstance(b, float) else b, "milli" if isinstance(b, float) else "center"), (c, "center")] for a, b, c in items]

    today = _t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}")
    lines = [[(_t("人孔の数量表", "Manhole Quantities"), "title")], [(today, "note")], [(_t(f"1か所の分です。置く数: {count} か所", f"For one manhole. Number to place: {count}"), "note")], [], head] + _lines(table(q, v))
    lines += [[]] + [[(f"・{text}", "note")] for text in basis(v)]
    sheets = [SheetFile.Sheet(_t("数量", "Quantities"), [40, 40, 10], lines, 0, False)]
    ground = v["ground"]
    lines = [[(_t("部材の積み方（上から）", "Parts from top to bottom"), "title")], [(_t(f"地盤高 {ground:.3f} m", f"Ground level {ground:.3f} m"), "note")], [],
             [(h, "head") for h in (_t("部材", "Part"), _t("高さ mm", "Height, mm"), _t("上の高さ m", "Top level, m"), _t("下の高さ m", "Bottom level, m"), _t("質量 kg", "Mass, kg"))]]
    z = v["blocks"][-1].z + v["blocks"][-1].tall
    rows = [(_t("ふたと受枠", "Cover and frame"), Manhole.FRAME, -Manhole.FRAME, None), (_t("調整モルタル", "Bedding mortar"), v["mortar"], z, None)]
    rows += [(_t(*b.text), b.tall, b.z, b.mass) for b in v["blocks"][::-1]]
    low = v["blocks"][0].z
    for name, thick in ((_t("均しコンクリート", "Lean concrete"), v["lean"]), (_t("基礎砕石", "Crushed stone base"), v["gravel"])):
        if thick > 0:
            low -= thick
            rows.append((name, thick, low, None))
    for name, tall, bottom, mass in rows:
        lines.append([(name, "label"), (round(tall), "center"), (round(ground + (bottom + tall) / 1000, 3), "milli"), (round(ground + bottom / 1000, 3), "milli"), (round(mass) if mass else "", "center")])
    sheets.append(SheetFile.Sheet(_t("部材", "Parts"), [30, 12, 16, 16, 12], lines, 0, False))
    lines = [[(_t("管", "Pipes"), "title")], [], [(h, "head") for h in (_t("名前", "Name"), _t("管", "Pipe"), _t("下流からの角度", "Angle from outlet"), _t("管底高 m", "Invert level, m"), _t("段差 mm", "Drop, mm"), _t("穴の直径 mm", "Hole, mm"), _t("副管", "Drop pipe"))]]
    for p in v["pipes"]:
        lines.append([(pipe_name(p), "label"), (pipe_text(p.kind, p.size), "center"), (round(p.angle, 1), "deg"), (round(ground + (p.rise - v["depth"]) / 1000, 3), "milli"), (round(p.rise), "center"),
                      (round(p.outer + 2 * v["gap"]), "center"), (f"φ{p.drop[2]}" if p.drop else "－", "center")])
    sheets.append(SheetFile.Sheet(_t("管", "Pipes"), [12, 26, 16, 14, 10, 14, 10], lines))
    SheetFile.save(path, sheets)


# ---------------------------------------------------------------- 絵
def _sheet(size):
    image = QtGui.QPixmap(*size)
    image.fill(QtGui.QColor("#f7f9fb"))
    paint = QtGui.QPainter(image)
    paint.setRenderHint(QtGui.QPainter.Antialiasing)
    return image, paint


def section_picture(v):
    """足掛金物の側を右にした、断面の図（QPixmap）。管は、流れこむ物を左、下流を右に描く"""
    w, h = SECTION
    image, paint = _sheet(SECTION)
    blocks = v["blocks"]
    low = blocks[0].z - v["gravel"] - v["lean"]
    wide = blocks[0].wide / 2 + v["spread"] + 350
    k = min((w - 170) / (2 * wide), (h - 34) / -low)
    x0, y0 = 20 + wide * k, 16.0

    def _p(x, z):
        return QtCore.QPointF(x0 + x * k, y0 - z * k)

    def _fill(points, color, edge="#37474f", thick=1.2):
        paint.setPen(QtGui.QPen(QtGui.QColor(edge), thick))
        paint.setBrush(QtGui.QColor(color))
        paint.drawPolygon(QtGui.QPolygonF([_p(*p) for p in points]))

    def _box(a, b, c, d, color, edge="#37474f"):
        _fill([(a, c), (b, c), (b, d), (a, d)], color, edge)

    _box(-wide, wide, low, 0, "#eadfca", "#eadfca")
    base = blocks[0]
    z = base.z
    for thick, color in ((v["lean"], "#b0bec5"), (v["gravel"], "#bcaaa4")):
        if thick > 0:
            _box(-base.wide / 2 - v["spread"], base.wide / 2 + v["spread"], z - thick, z, color)
            z -= thick
    _box(-base.wide / 2, base.wide / 2, base.z, base.z + base.tall, "#c3c9cc")
    for i, b in enumerate(blocks[1:]):
        r, s, z = b.wide / 2, b.shift, b.z + b.tall
        r1, s1 = (b.top / 2, b.top_shift) if b.role in ("cone", "slab") else (r, s)
        neck = max(Manhole.NECK, r1 + 110) if b.role == "cone" else r + b.wall
        color = "#d5dadd" if i % 2 else "#e3e7e9"
        if b.role == "slab":
            _box(s - r - b.wall, s + r + b.wall, b.z, z, color)
            _box(s1 - r1, s1 + r1, b.z, z, "#ffffff")
        else:
            o1 = s1 if b.role == "cone" else s
            _fill([(s - r - b.wall, b.z), (s + r + b.wall, b.z), (o1 + neck, z), (o1 - neck, z)], color)
            _fill([(s - r, b.z), (s + r, b.z), (s1 + r1, z), (s1 - r1, z)], "#ffffff")
        paint.setPen(QtGui.QPen(QtGui.QColor("#263238"), 1))
        y = _p(0, (b.z + z) / 2).y()
        paint.drawText(QtCore.QRectF(w - 146, y - 9, 144, 18), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, f"{_t(*b.text).split('（')[0].split(' (')[0]} {b.tall:g}")
    shift = blocks[-1].top_shift if blocks[-1].role in ("cone", "slab") else blocks[-1].shift
    _box(shift - Manhole.NECK, shift + Manhole.NECK, -Manhole.FRAME - v["mortar"], -Manhole.FRAME, "#90a4ae")
    _box(shift - 355, shift + 355, -Manhole.FRAME, 0, "#455a64")
    r, crest, floor = blocks[1].wide / 2, Manhole.bench_of(v), blocks[1].z
    _box(-r, r, floor, crest, "#c9c0ae")
    out = v["pipes"][0]
    _box(-r, r, -v["depth"], crest, "#bbdefb", "#64b5f6")
    far = r + blocks[1].wall + 250
    for p in v["pipes"]:
        a, b = (r, far) if p.number == 0 else (-far, -r)
        z = p.rise - v["depth"]
        _box(a, b, z - p.wall, z + p.inner + p.wall, "#90a4ae")
        _box(a, b, z, z + p.inner, "#e3f2fd", "#64b5f6")
        if p.drop:
            d = p.drop
            x = -r - blocks[1].wall - 150
            _box(x - d[1], x, -v["depth"], z, "#90a4ae")
            _box(x, -r, -v["depth"], d[1] - v["depth"], "#90a4ae")
    paint.setPen(QtGui.QPen(QtGui.QColor("#1565c0"), 2))
    for z in Manhole.rungs(blocks, v)[0]:
        paint.drawLine(_p(r - 150, z), _p(r, z))
    paint.setPen(QtGui.QPen(QtGui.QColor("#6d4c41"), 2))
    paint.drawLine(_p(-wide, 0), _p(wide, 0))
    paint.end()
    return image


def plan_picture(v):
    """上から見た、管の向きの図（QPixmap）"""
    w, h = PLAN
    image, paint = _sheet(PLAN)
    shape, wide, deep = Manhole.room_of(v)
    wall = v["blocks"][1].wall
    k = min(w, h) / (max(wide, deep) + 2 * wall + 1500)

    def _p(x, y):
        return QtCore.QPointF(w / 2 + x * k, h / 2 - y * k)

    def _ring(grow):
        points = []
        for i in range(72):
            a = i * 5.0
            r = Manhole.ray(shape, wide + 2 * grow, deep + 2 * grow, a, v["ladder"])
            points.append(_p(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))))
        return QtGui.QPolygonF(points)

    size = max(wide, deep) / 2 + wall
    for p in v["pipes"]:
        a, r, far = math.radians(p.angle), p.outer / 2, size + 420
        c, s = math.cos(a), math.sin(a)
        paint.setPen(QtGui.QPen(QtGui.QColor("#37474f"), 1.2))
        paint.setBrush(QtGui.QColor("#90caf9" if p.number == 0 else "#b0bec5"))
        paint.drawPolygon(QtGui.QPolygonF([_p(x * c - y * s, x * s + y * c) for x, y in ((0, -r), (far, -r), (far, r), (0, r))]))
        spot = _p((far + 170) * c, (far + 170) * s)
        paint.drawText(QtCore.QRectF(spot.x() - 40, spot.y() - 9, 80, 18), QtCore.Qt.AlignCenter, pipe_name(p))
    paint.setPen(QtGui.QPen(QtGui.QColor("#263238"), 1.4))
    paint.setBrush(QtGui.QColor("#cfd8dc"))
    paint.drawPolygon(_ring(wall))
    paint.setBrush(QtGui.QColor("#ffffff"))
    paint.drawPolygon(_ring(0.0))
    a = math.radians(v["ladder"])
    r = Manhole.ray(shape, wide, deep, v["ladder"], v["ladder"])
    paint.setPen(QtGui.QPen(QtGui.QColor("#1565c0"), 3))
    points = [_p(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)) for x, y in ((r, -150), (r - 150, -150), (r - 150, 150), (r, 150))]
    for one, two in zip(points, points[1:]):
        paint.drawLine(one, two)
    paint.setPen(QtGui.QPen(QtGui.QColor("#455a64"), 1.2, QtCore.Qt.DashLine))
    paint.setBrush(QtCore.Qt.NoBrush)
    s = v["blocks"][-1].shift
    paint.drawEllipse(_p(s * math.cos(a), s * math.sin(a)), Manhole.OPEN / 2 * k, Manhole.OPEN / 2 * k)
    paint.end()
    return image


# ---------------------------------------------------------------- 画面
class ManholeDialog(TranslatedDialog):
    def __init__(self, points, parent=None):
        super(ManholeDialog, self).__init__(parent)
        self.points, self.found, self.busy = points, None, True
        self.setWindowTitle(_t("人孔（マンホール）を作る", "Manhole"))
        self.resize(1020, 780)
        whole = QtWidgets.QVBoxLayout(self)
        columns = QtWidgets.QHBoxLayout()
        whole.addLayout(columns, 1)
        self.tabs = QtWidgets.QTabWidget()
        columns.addWidget(self.tabs, 1)
        side = QtWidgets.QVBoxLayout()
        columns.addLayout(side)
        self.lbl_section = QtWidgets.QLabel()
        side.addWidget(self.lbl_section)
        self.lbl_plan = QtWidgets.QLabel()
        side.addWidget(self.lbl_plan)
        side.addStretch(1)
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.refresh)
        form = None

        def _page(text):
            nonlocal form
            page = QtWidgets.QWidget()
            form = QtWidgets.QFormLayout(page)
            self.tabs.addTab(page, text)
            return page

        def _number(value, low, high, step, suffix=" mm", decimals=0):
            box = QtWidgets.QDoubleSpinBox()
            box.setDecimals(decimals)
            box.setRange(low, high)
            box.setSingleStep(step)
            box.setValue(value)
            box.setSuffix(suffix)
            box.valueChanged.connect(self._later)
            return box

        def _spin(label, *args, **kw):
            box = _number(*args, **kw)
            form.addRow(label, box)
            return box

        def _choice(texts, work=None):
            box = QtWidgets.QComboBox()
            box.addItems(texts)
            box.currentIndexChanged.connect(work or self._later)
            return box

        def _combo(label, texts, work=None):
            box = _choice(texts, work)
            form.addRow(label, box)
            return box

        def _check(text, on):
            box = QtWidgets.QCheckBox(text)
            box.setChecked(on)
            box.toggled.connect(self._later)
            form.addRow("", box)
            return box

        _page(_t("種類と深さ", "Type and depth"))
        self.combo_kind = _combo(_t("種類:", "Type:"), [_t(f"組立 {k.ja}", f"Precast {k.en}") for k in Manhole.KINDS] + [_t("現場打ち 円形", "Cast in place, round"), _t("現場打ち 角形", "Cast in place, rectangular")])
        self.combo_kind.setCurrentIndex(2)
        self.spin_depth = _spin(_t("地面から下流の管底までの深さ:", "Depth from ground to outlet invert:"), 2000, 500, 15000, 100)
        self.chk_strong = _check(_t("壁の厚いⅡ種を使う（5 m より深い所など）", "Use class II with thicker walls (deeper than 5 m)"), False)
        self.combo_roof = _combo(_t("上の部分:", "Top:"), [_t("自動で選ぶ", "Automatic"), _t("斜壁（ななめの壁）", "Cone"), _t("平らな床版（浅い所）", "Flat slab (shallow)")])
        self.spin_wide = _spin(_t("内のり（足掛金物の向き・直径）:", "Inside, step direction or diameter:"), 900, 600, 5000, 50)
        self.spin_deep = _spin(_t("内のり（それと直角の向き）:", "Inside, other direction:"), 900, 600, 5000, 50)
        self.spin_wall = _spin(_t("壁の厚さ:", "Wall thickness:"), 200, 100, 800, 10)
        self.spin_slab = _spin(_t("頂版の厚さ:", "Top slab thickness:"), 200, 100, 800, 10)
        self.spin_floor = _spin(_t("底版の厚さ:", "Base slab thickness:"), 200, 100, 1000, 10)
        self.lbl_kind = QtWidgets.QLabel()
        self.lbl_kind.setWordWrap(True)
        form.addRow(self.lbl_kind)

        page = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(page)
        grid = QtWidgets.QGridLayout()
        box.addLayout(grid)
        for i, text in enumerate((_t("管", "Pipe"), _t("管の種類", "Material"), _t("呼び径", "Size"), _t("下流からの角度", "Angle from outlet"), _t("下流との段差", "Drop to outlet"), _t("副管", "Drop pipe"))):
            grid.addWidget(QtWidgets.QLabel(f"<b>{text}</b>"), 0, i)
        self.rows = []
        for i in range(ROWS):
            use = QtWidgets.QCheckBox(_t("下流", "Outlet") if i == 0 else _t(f"流入{i}", f"Inlet {i}"))
            use.setChecked(i < 2)
            use.toggled.connect(self._later)
            use.setEnabled(i > 0)
            kind = _choice([_t(*p[:2]) for p in Manhole.PIPES], lambda _n, row=i: self._sizes(row))
            size = _choice([])
            angle = _number((0, 180, 90, 270)[i], 0, 359, 5, "°")
            rise = _number((0, 20, 20, 20)[i], 0, 14000, 10)
            drop = QtWidgets.QCheckBox(_t("付ける", "Add"))
            drop.toggled.connect(self._later)
            for j, widget in enumerate((use, kind, size, angle, rise, drop)):
                grid.addWidget(widget, i + 1, j)
            for widget in (angle, rise, drop) if i == 0 else ():
                widget.setEnabled(False)
            self.rows.append((use, kind, size, angle, rise, drop))
            self._sizes(i)
        note = QtWidgets.QLabel(_t("角度は、下流の向きを 0° として、上から見て左回りです。まっすぐ流れこむ管は 180° です。<br>段差は、下流の管底と、流れこむ管の管底との高さの差です。",
                                   "Angles are counterclockwise from the outlet, seen from above. A straight inlet is 180°.<br>The drop is the inlet invert above the outlet invert."))
        note.setWordWrap(True)
        note.setStyleSheet("color: #666;")
        box.addWidget(note)
        box.addStretch(1)
        self.tabs.addTab(page, _t("管", "Pipes"))

        _page(_t("中と基礎", "Inside and base"))
        self.combo_bench = _combo(_t("インバートの高さ:", "Benching height:"), [_t("下流の管の半分", "Half the outlet pipe"), _t("下流の管の上まで", "Top of the outlet pipe")])
        self.chk_steps = _check(_t("足掛金物を付ける（300 mm ごと）", "Steps every 300 mm"), True)
        self.spin_ladder = _spin(_t("足掛金物の向き（下流からの角度）:", "Step direction from the outlet:"), 45, 0, 359, 5, "°")
        self.spin_gap = _spin(_t("管のまわりのすき間（穴の余裕）:", "Gap around the pipes:"), 25, 0, 150, 5)
        self.spin_under = _spin(_t("管底から底版の上まで（0 = 自動）:", "Invert to top of base (0 = automatic):"), 0, 0, 1000, 10)
        self.spin_lean = _spin(_t("均しコンクリートの厚さ:", "Lean concrete:"), 0, 0, 300, 10)
        self.spin_gravel = _spin(_t("基礎砕石の厚さ:", "Crushed stone base:"), 200, 0, 1000, 50)
        self.spin_spread = _spin(_t("基礎を底版より広げる長さ（片側）:", "Base beyond the slab:"), 100, 0, 500, 50)
        self.chk_guard = _check(_t("副管をコンクリートで巻く", "Encase drop pipes in concrete"), True)

        _page(_t("置き方", "Placement"))
        many = len(points)
        form.addRow(QtWidgets.QLabel(_t(f"選んだ点 {many} か所に作ります。" if many else "点を選んでいないので、原点に作ります。", f"Creates {many} at the selected points." if many else "No point selected: created at the origin.")))
        self.combo_place = _combo(_t("点の高さ:", "The points are at:"), [_t("地面の高さ", "Ground level"), _t("下流の管底の高さ", "Outlet invert level")])
        self.spin_flow = _spin(_t("下流の向き（図面の X から左回り）:", "Outlet direction from drawing X:"), 0, 0, 359, 5, "°")
        self.combo_scale = _combo(_t("図面の単位:", "Drawing unit:"), [_t("1 = 1 mm（FreeCADで描いた図）", "1 = 1 mm (drawn in FreeCAD)"), _t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        self.spin_ground = _spin(_t("地盤高（Excelの表に使う）:", "Ground level (for the Excel tables):"), 0, -500, 5000, 0.1, " m", 3)
        self.chk_open = _check(_t("前の半分を切り取って、中が見える形にする", "Cut away the front half to show the inside"), False)

        page = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(page)
        self.lbl_result = QtWidgets.QLabel()
        box.addWidget(self.lbl_result)
        self.lbl_note = QtWidgets.QLabel()
        self.lbl_note.setWordWrap(True)
        self.lbl_note.setStyleSheet("color: #666;")
        box.addWidget(self.lbl_note)
        box.addStretch(1)
        self.tabs.addTab(page, _t("数量", "Quantities"))

        self.lbl_check = QtWidgets.QLabel()
        self.lbl_check.setWordWrap(True)
        whole.addWidget(self.lbl_check)
        row = QtWidgets.QHBoxLayout()
        whole.addLayout(row)
        self.btn_ok = QtWidgets.QPushButton(_t("人孔を作る", "Create manhole"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        self.btn_excel = QtWidgets.QPushButton(_t("数量をExcelに出す", "Export to Excel"))
        self.btn_excel.setStyleSheet("padding: 8px;")
        self.btn_excel.clicked.connect(self.export)
        shut = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        shut.setStyleSheet("padding: 8px;")
        shut.clicked.connect(self.reject)
        for button, wide in ((self.btn_ok, 2), (self.btn_excel, 2), (shut, 1)):
            row.addWidget(button, wide)
        self.busy = False
        self.refresh()

    def _later(self, *_args):
        if not self.busy:
            self.timer.start()

    def _sizes(self, i):
        """管の種類を変えたら、呼び径の一覧を入れ替える。同じ呼び径があれば選び直す"""
        if i >= len(self.rows):
            return
        kind, box = self.rows[i][1].currentIndex(), self.rows[i][2]
        sizes = list(Manhole.PIPES[kind][2])
        try:
            now = int(box.currentText())
        except ValueError:
            now = 200
        box.blockSignals(True)
        box.clear()
        box.addItems([str(s) for s in sizes])
        box.setCurrentIndex(sizes.index(now) if now in sizes else len(sizes) - 1)
        box.blockSignals(False)
        self._later()

    def get_values(self):
        i, pipes = self.combo_kind.currentIndex(), []
        for n, (use, kind, size, angle, rise, drop) in enumerate(self.rows):
            if n and not use.isChecked():
                continue
            big, step = int(size.currentText()), rise.value() if n else 0.0
            low = None
            if n and drop.isChecked():
                small = Manhole.drop_size(big)
                low = (*Manhole.PIPES[0][2][small], small)
                if step < low[1] / 2 + Manhole.PIPES[kind.currentIndex()][2][big][1] / 2 + 100:       # 低すぎて、上下の管が重なる
                    low = None
            pipes.append(Manhole.Pipe(n, kind.currentIndex(), big, angle.value() if n else 0.0, step, low))
        count = len(Manhole.KINDS)
        return {
            "kind": min(i, count - 1), "cast": i >= count, "form": Manhole.BOX if i == count + 1 else Manhole.ROUND, "depth": self.spin_depth.value(), "strong": self.chk_strong.isChecked(),
            "roof": self.combo_roof.currentIndex(), "wide": self.spin_wide.value(), "deep": self.spin_deep.value(), "wall": self.spin_wall.value(), "slab": self.spin_slab.value(), "floor": self.spin_floor.value(),
            "pipes": pipes, "bench": 0.5 if self.combo_bench.currentIndex() == 0 else 1.0, "steps": self.chk_steps.isChecked(), "ladder": self.spin_ladder.value(), "gap": self.spin_gap.value(),
            "under": self.spin_under.value(), "lean": self.spin_lean.value(), "gravel": self.spin_gravel.value(), "spread": self.spin_spread.value(), "guard": self.chk_guard.isChecked(),
            "place": self.combo_place.currentIndex(), "flow": self.spin_flow.value(), "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0, "ground": self.spin_ground.value(), "open": self.chk_open.isChecked(),
        }

    def advice(self, v):
        """気をつけること"""
        out = []
        shape, wide, deep = Manhole.room_of(v)
        kind = Manhole.KINDS[v["kind"]]
        meet = len(v["pipes"]) > 2
        if not v["cast"]:
            most = kind.joint if meet else kind.midway
            for p in v["pipes"]:
                if p.inner > most * 1.01:
                    out.append(_t(f"{pipe_name(p)}の φ{p.size} は、この人孔につなげる目安（{'会合点' if meet else '中間点'}で φ{most} まで）を超えています。号数を大きくしてください。",
                                  f"{pipe_name(p)} {p.size} exceeds the guide for this manhole ({most} at a {'junction' if meet else 'through manhole'}). Use a larger size."))
            limit = 10.0 if v["strong"] and kind.thick else kind.limit
            if v["depth"] / 1000 > limit:
                more = _t("Ⅱ種を選ぶか、", "Choose class II, or ") if kind.thick and not v["strong"] else ""
                out.append(_t(f"深さ {v['depth'] / 1000:g} m は、この人孔の目安（{limit:g} m まで）を超えています。{more}メーカーに確かめてください。",
                              f"{v['depth'] / 1000:g} m is deeper than the guide ({limit:g} m). {more}{'ask' if more else 'Ask'} the maker."))
        for p in v["pipes"][1:]:
            if p.inner > v["pipes"][0].inner * 1.02:
                out.append(_t(f"{pipe_name(p)}の管が、下流の管より太いです。", f"{pipe_name(p)} is larger than the outlet pipe."))
        for gap, a, b in Manhole.spacing(v):
            if gap < Manhole.GAP_MIN:
                one, two = (pipe_name(next(p for p in v["pipes"] if p.number == n)) for n in (a, b))
                out.append(_t(f"{one}と{two}の穴の間が {max(0, gap):.0f} mm です。100 mm 以上あけてください。", f"Only {max(0, gap):.0f} mm between the holes of {one} and {two}. Keep 100 mm or more."))
        for p, (_u, _k, _s, _a, _r, drop) in ((p, self.rows[p.number]) for p in v["pipes"][1:]):
            if p.rise >= 600 and not p.drop:
                out.append(_t(f"{pipe_name(p)}の段差が {p.rise:g} mm です。60 cm 以上なら、副管を付けるのがふつうです。", f"{pipe_name(p)} drops {p.rise:g} mm. A drop pipe is usual from 600 mm."))
            elif drop.isChecked() and not p.drop:
                out.append(_t(f"{pipe_name(p)}は段差が小さいので、副管は作りません。", f"{pipe_name(p)} drops too little for a drop pipe."))
        if v["margin"] < 100:
            out.append(_t(f"管の穴から部材の継ぎ目までが、{v['margin']:g} mm 以上しか取れませんでした。" if v["margin"] else "管の穴が、部材の継ぎ目に近すぎます。", f"A pipe hole is close to a joint (at least {v['margin']:g} mm)."))
        lost = Manhole.rungs(v["blocks"], v)[1]
        if lost:
            out.append(_t(f"管に当たるので、足掛金物を {lost} 本はぶきました。向きを変えてください（まっすぐな流れなら 90° がおすすめです）。", f"{lost} steps were left out because they hit a pipe. Change the direction (90° suits a straight run)."))
        if v["depth"] >= 5000 and not v["cast"]:
            out.append(_t("深い人孔では、3～5 m ごとに中間の踊り場が要ることがあります。このプログラムでは作りません。", "Deep manholes may need landings every 3 to 5 m. They are not modeled."))
        return out

    def solve(self, v):
        """部材を選んで v に入れる"""
        _shape, _wide, deep = Manhole.room_of(v)
        for p in v["pipes"]:
            if p.outer + 2 * v["gap"] > deep - 50:
                raise Manhole.HoleError("wide", f"φ{p.size}")
        for i, a in enumerate(v["pipes"]):
            for b in v["pipes"][i + 1:]:
                if abs((a.angle - b.angle + 180) % 360 - 180) < 3 and abs(a.rise - b.rise) < (a.outer + b.outer) / 2:
                    raise Manhole.HoleError("same")
        v["blocks"], v["mortar"], v["margin"] = Manhole.assemble(v)
        return v

    def refresh(self):
        v = self.get_values()
        kind = Manhole.KINDS[v["kind"]]
        for box, on in ((self.chk_strong, not v["cast"] and kind.thick is not None), (self.combo_roof, not v["cast"] and bool(kind.cones)), (self.spin_wide, v["cast"]), (self.spin_deep, v["cast"] and v["form"] == Manhole.BOX),
                        (self.spin_wall, v["cast"]), (self.spin_slab, v["cast"]), (self.spin_floor, v["cast"]), (self.chk_guard, any(p.drop for p in v["pipes"])), (self.combo_place, bool(self.points))):
            box.setEnabled(on)
        for use, *others in self.rows[1:]:
            for box in others:
                box.setEnabled(use.isChecked())
        bad, self.found = "", None
        try:
            self.found = self.solve(v)
        except Manhole.HoleError as e:
            bad = why(e)
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeManhole: {e}\n")
            bad = str(e)
        if v["cast"]:
            self.lbl_kind.setText("")
        else:
            self.lbl_kind.setText(_t(f"つなげる管の目安: 中間点で φ{kind.midway}、会合点で φ{kind.joint} まで。深さの目安: Ⅰ種 {kind.limit:g} m" + ("、Ⅱ種 10 m まで。" if kind.thick else " まで。"),
                                     f"Guide: pipes up to {kind.midway} (through) or {kind.joint} (junction), depth up to {kind.limit:g} m" + (", or 10 m for class II." if kind.thick else ".")))
        good = []
        if not bad:
            self.lbl_section.setPixmap(section_picture(v))
            self.lbl_plan.setPixmap(plan_picture(v))
            q = Manhole.quantities(v["blocks"], v["mortar"], v)
            self.lbl_result.setText("<br>".join(f"{a}: <b>{b:,}</b> {c}" if isinstance(b, (int, float)) else f"{a}: <b>{b}</b>" for a, b, c in table(q, v)))
            self.lbl_note.setText("<br>".join(f"・{text}" for text in basis(v)))
            good = [f"<span style='color:{RED};'>{text}</span>" for text in self.advice(v)]
            good.append(_t(f"下から: {'、'.join(f'{b.text[0]} {b.tall:g}' for b in v['blocks'])}、モルタル {v['mortar']:.0f}", f"From the bottom: {', '.join(f'{b.text[1]} {b.tall:g}' for b in v['blocks'])}, mortar {v['mortar']:.0f}"))
        else:
            self.lbl_result.setText("")
        self.lbl_check.setText(f"<span style='color:{RED};'>{bad}</span>" if bad else "<br>".join(good))
        self.btn_ok.setEnabled(not bad)
        self.btn_excel.setEnabled(not bad)

    def export(self):
        self.timer.stop()
        self.refresh()
        if self.found is None:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("数量をExcelに出す", "Export to Excel"), _t("人孔の数量.xlsx", "manhole_quantities.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        path = path if path.lower().endswith(".xlsx") else path + ".xlsx"
        v = self.found
        try:
            save_excel(path, v, Manhole.quantities(v["blocks"], v["mortar"], v), max(1, len(self.points)))
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeManhole: {e}\n")
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(
                f"保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてください。\n{e}", f"Could not save. If the file is open in Excel, close it first.\n{e}"))
            return
        self.lbl_check.setText(_t(f"保存しました: {path}", f"Saved: {path}"))

    def accept(self):
        self.timer.stop()
        self.refresh()                                      # 入力した直後に押されても、最新の値で調べる
        if self.found is not None:
            super(ManholeDialog, self).accept()


# ---------------------------------------------------------------- コマンド
class Tool_MakeManhole:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "manhole.png").replace("\\", "/"),
            "MenuText": "人孔（マンホール）を作る",
            "ToolTip": "組立人孔か現場打ち人孔を、深さに合わせて組み立てます。管・インバート・副管・足掛金物・基礎も作り、数量をExcelに出します",
        }

    def create(self, points, v):
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Manhole")
        busy = _t("人孔を組み立てています...", "Building the manhole...")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("人孔（マンホール）を作る", "Manhole"), initial_text=busy)
                with undo_step(doc, "CreateManhole"):
                    parts = build(v, lambda rate: bar.update(5 + int(rate * 80), busy))
                    lines = [f"{a}\t{b}\t{c}" for a, b, c in table(Manhole.quantities(v["blocks"], v["mortar"], v), v)]
                    for number, spot in enumerate(points or [FreeCAD.Vector(0, 0, 0)], 1):
                        box = doc.addObject("App::Part", "Manhole")
                        mark = f" No.{number}" if len(points) > 1 else ""
                        box.Label = f"{kind_text(v)} H{v['depth'] / 1000:g} m{mark}"
                        lift = v["depth"] * v["scale"] if points and v["place"] == 1 else 0.0
                        box.Placement = FreeCAD.Placement(spot + FreeCAD.Vector(0, 0, lift), FreeCAD.Rotation(UP, v["flow"]))
                        box.addProperty("App::PropertyStringList", "PartsList", "Quantities")
                        box.PartsList = lines
                        for name, role, shape in parts:
                            obj = doc.addObject("Part::Feature", "Manhole_Part")
                            obj.Shape = shape
                            obj.Label = name
                            view = getattr(obj, "ViewObject", None)
                            if view is not None:
                                view.ShapeColor = COLORS[role]
                            box.addObject(obj)
                    bar.update(95, _t("画面を更新しています...", "Updating the view..."))
                    doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeManhole: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"人孔を作れませんでした。\n{e}", f"The manhole could not be created.\n{e}"))
            return
        view = FreeCADGui.ActiveDocument
        if view is not None and hasattr(view.ActiveView, "fitAll"):
            view.ActiveView.fitAll()

    def Activated(self):
        points = picked_points()
        dlg = ManholeDialog(points, parent=FreeCADGui.getMainWindow())
        if (getattr(dlg, "exec", None) or dlg.exec_)() == QtWidgets.QDialog.Accepted:
            self.create(points, dlg.found)


FreeCADGui.addCommand("Construction_MakeManhole", Tool_MakeManhole())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakePipeGuard.py
"""パイプの防護柵（パイプガード）を、選んだ線に沿って作る

ガードパイプ（車両用）、横断防止柵、転落防止柵、車止め（アーチ形）、単管の柵。本数・延長・質量・基礎のコンクリート量も出す。
ガードパイプの支柱とビームの寸法は「車両用防護柵標準仕様」の形式ごとの値（メーカーのカタログと、市の標準図で確かめた物）。
ビームの高さは、支柱の高さに合わせて割り付けた値なので、正式な図面では製品のカタログで確かめること。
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
from Tool.Construction.MakeScaffold import line_points, selected_lines

GUARD, CROSS, FALL, ARCH, TUBE = range(5)
CORNER = math.radians(30)                            # これより急な折れ点には、必ず支柱を立てる
MOST = 4000                                          # 支柱の数の上限


class Spec:
    """1つの形式。長さは mm。weight は、カタログの参考質量（kg/m、塗装品）"""
    def __init__(self, kind, name, post, beam, rows, up, embed, pitch, weight=None, base=(0, 0), wide=0, bars=0, color=0):
        self.kind, self.name, self.post, self.beam, self.rows, self.up, self.embed, self.pitch = kind, name, post, beam, rows, up, embed, pitch
        self.weight, self.base, self.wide, self.bars, self.color = weight, base, wide, bars, color


def _guards():
    out = []
    for place, ja, en in (("p", "歩車道境界", "between road and sidewalk"), ("", "路側", "roadside")):
        for grade, post, beam, deep in (("C", (114.3, 4.5), (48.6, 2.4), 1400), ("B", (114.3, 4.5), (48.6, 3.2), 1500), ("A", (139.8, 4.5), (60.5, 3.8), 1650)):
            up = 825 if grade == "A" else 800
            soil, block = {("p", "C"): (24.8, 18.3), ("p", "B"): (28.0, 20.9), ("p", "A"): (39.2, 29.2), ("", "C"): (20.2, 18.3), ("", "B"): (23.3, 20.9), ("", "A"): (33.0, 29.2)}[place, grade]
            gap = 2 if place else 3
            out.append(Spec(GUARD, (f"ガードパイプ Gp-{grade}{place}-{gap}E（{ja}・土中）", f"Guard pipe Gp-{grade}{place}-{gap}E ({en}, in soil)"), post, beam, 3, up, deep, gap * 1000, soil))
            out.append(Spec(GUARD, (f"ガードパイプ Gp-{grade}{place}-2B（{ja}・コンクリートに建てる）", f"Guard pipe Gp-{grade}{place}-2B ({en}, in concrete)"), post, beam, 3, up, 400, 2000, block))
    return out


SPECS = _guards() + [
    Spec(CROSS, ("横断防止柵（高さ 800）", "Pedestrian crossing barrier (800 high)"), (60.5, 2.8), (42.7, 2.3), 3, 800, 350, 2000, None, (300, 450)),
    Spec(FALL, ("転落防止柵（高さ 1100・縦の桟）", "Fall prevention railing (1100 high, vertical bars)"), (76.3, 2.8), (48.6, 2.4), 2, 1100, 400, 2000, None, (400, 500), 0, 140),
    Spec(ARCH, ("車止め アーチ形 φ60.5 高さ 650 × 幅 700", "Arch barrier 60.5 dia., 650 high x 700 wide"), (60.5, 2.8), (60.5, 2.8), 0, 650, 250, 1500, None, (300, 350), 700),
    Spec(ARCH, ("車止め アーチ形 φ60.5 高さ 650 × 幅 1000", "Arch barrier 60.5 dia., 650 high x 1000 wide"), (60.5, 2.8), (60.5, 2.8), 0, 650, 250, 2000, None, (300, 350), 1000),
    Spec(ARCH, ("車止め アーチ形 φ76.3 高さ 800 × 幅 1000", "Arch barrier 76.3 dia., 800 high x 1000 wide"), (76.3, 3.2), (76.3, 3.2), 0, 800, 250, 2000, None, (300, 350), 1000),
    Spec(TUBE, ("単管の柵 φ48.6（工事用）", "Scaffold tube fence, 48.6 dia. (for work sites)"), (48.6, 2.4), (48.6, 2.4), 2, 1100, 500, 1800, None),
]
COLORS = (("白", "White", (0.93, 0.94, 0.94)), ("ダークブラウン", "Dark brown", (0.28, 0.20, 0.16)), ("グレーベージュ", "Gray beige", (0.67, 0.63, 0.56)),
          ("ダークグレー", "Dark gray", (0.30, 0.31, 0.32)), ("黄色", "Yellow", (0.95, 0.76, 0.12)), ("亜鉛めっき", "Galvanized", (0.72, 0.75, 0.77)))
CONCRETE = (0.66, 0.67, 0.66)


BAR = 19.0                                           # 縦の桟の太さ


class GuardError(Exception):
    pass


# ---------------------------------------------------------------- 線に沿った割り付け
def _plan(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def runs(points, closed, gentle=False):
    """折れ線を、急な角で切る: [[点, ...], ...]。閉じた線で角があれば、角から始める

    gentle なら、長い直線どうしがゆるく折れる点（5 度より大きい）でも切る。曲線を細かく分けた点では切らない
    """
    points = [points[0]] + [b for a, b in zip(points, points[1:]) if _plan(a, b) > 1e-6]
    if len(points) < 2:
        return []

    def _sharp(a, b, c):
        turn = math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0])
        turn = abs(math.remainder(turn, 2 * math.pi))
        return turn > CORNER or gentle and turn > math.radians(5) and min(_plan(a, b), _plan(b, c)) >= 1000.0
    if closed:
        if _plan(points[0], points[-1]) > 1e-6:
            points = points + points[:1]
        ring = points[:-1]
        n = len(ring)
        first = next((i for i in range(n) if _sharp(ring[i - 1], ring[i], ring[(i + 1) % n])), 0)
        points = ring[first:] + ring[:first] + [ring[first]]
    out, now = [], [points[0]]
    for i in range(1, len(points)):
        now.append(points[i])
        if i < len(points) - 1 and _sharp(points[i - 1], points[i], points[i + 1]):
            out.append(now)
            now = [points[i]]
    return out + [now]


def walk(line, marks):
    """折れ線の始まりからの平面の長さ marks にある点と向き: [(x, y, z, 向き rad), ...]"""
    out, done, i = [], 0.0, 0
    long = [_plan(a, b) for a, b in zip(line, line[1:])]
    for m in marks:
        while i < len(long) - 1 and done + long[i] < m - 1e-6:
            done += long[i]
            i += 1
        a, b = line[i], line[i + 1]
        k = min(1.0, max(0.0, (m - done) / long[i]))
        out.append(tuple(p + (q - p) * k for p, q in zip(a, b)) + (math.atan2(b[1] - a[1], b[0] - a[0]),))
    return out


def marks_of(long, v):
    """1つの区間の、支柱の位置"""
    if v["even"]:
        n = max(1, math.ceil(long / v["pitch"] - 1e-6))
        return [long * i / n for i in range(n + 1)]
    n = int(long / v["pitch"] + 1e-6)
    out = [v["pitch"] * i for i in range(n + 1)]
    if long - out[-1] > 300 or n == 0:                # 半端が短いときは、最後の支柱を端へ寄せる
        out.append(long)
    else:
        out[-1] = long
    return out


class Line:
    """1本の線の上の柵。posts = [(x, y, z), ...]、spans = [(支柱の番号, 次の番号), ...]、arches = [(x, y, z, 向き), ...]"""
    def __init__(self, points, closed, v):
        self.closed, self.posts, self.spans, self.arches, self.long = closed, [], [], [], 0.0
        for part in runs(points, closed, True):
            long = sum(_plan(a, b) for a, b in zip(part, part[1:]))
            self.long += long
            if v["kind"] == ARCH:
                if long < v["wide"]:
                    continue
                n = int((long - v["wide"]) / v["pitch"] + 1e-6) + 1
                if n > MOST:
                    raise GuardError(_t("数が多すぎます。線を分けてください。", "Too many pieces. Split the line."))
                first = (long - (n - 1) * v["pitch"]) / 2
                self.arches += walk(part, [first + v["pitch"] * i for i in range(n)])
                continue
            if long / v["pitch"] > MOST:
                raise GuardError(_t("数が多すぎます。線を分けてください。", "Too many pieces. Split the line."))
            spots = [p[:3] for p in walk(part, marks_of(long, v))]
            if self.posts and math.dist(self.posts[-1], spots[0]) < 1.0:
                spots = spots[1:]
                start = len(self.posts) - 1
            else:
                start = len(self.posts)
            self.posts += spots
            self.spans += [(i, i + 1) for i in range(start, len(self.posts) - 1)]
        if closed and len(self.posts) > 2 and math.dist(self.posts[0], self.posts[-1]) < 1.0:
            self.posts.pop()
            n = len(self.posts)
            self.spans = [(a, b % n) for a, b in self.spans]
            self.closed = True
        else:
            self.closed = False

    def shifted(self, off):
        """支柱の並びを、左へ off だけずらした点（ビームの通り道）。角では留めにする"""
        n, out = len(self.posts), []
        for i, p in enumerate(self.posts):
            ways = []
            for a, b in ((i - 1, i), (i, i + 1)):
                if not self.closed and (a < 0 or b >= n):
                    continue
                q, r = self.posts[a % n], self.posts[b % n]
                s = _plan(q, r)
                if s > 1e-6:
                    ways.append((-(r[1] - q[1]) / s, (r[0] - q[0]) / s))
            if not ways:
                out.append(p)
                continue
            x, y = sum(w[0] for w in ways) / len(ways), sum(w[1] for w in ways) / len(ways)
            size = max(x * x + y * y, 0.12)
            out.append((p[0] + x / size * off, p[1] + y / size * off, p[2]))
        return out


def heights(v):
    """ビームの中心の高さ"""
    if v["kind"] == ARCH:
        return []
    top = v["up"] - (50.0 if v["kind"] == GUARD else v["beam"] / 2)
    if v["kind"] == TUBE:
        top = v["up"] - 100.0
    if v["rows"] == 1:
        return [top]
    low = 120.0 if v["kind"] == FALL else top / v["rows"]
    return [low + (top - low) * i / (v["rows"] - 1) for i in range(v["rows"])]


def shift(v):
    """支柱の中心からビームの中心までの、横のずれ"""
    if v["kind"] in (GUARD, TUBE):
        return (v["post"] / 2 + v["beam"] / 2 + (30.0 if v["kind"] == GUARD else 0.0)) * (1 if v["left"] else -1)
    return 0.0


def plan(edges, v):
    if not edges:
        return [Line([(0.0, 0.0, 0.0), (v["length"], 0.0, 0.0)], False, v)]
    lines = [line_points(e, v["scale"]) for e in edges]
    return [Line(points, closed, v) for points, _ways, closed in RoadGeometry.join_edges(lines, 10.0)]


# ---------------------------------------------------------------- 数量
def tube_mass(size, thick):
    """鋼管 1 m の質量 kg"""
    return 0.02466 * thick * (size - thick)


def bars_of(length, v):
    """縦の桟の、支柱の間での位置"""
    clear = length - v["post"]
    n = max(0, math.ceil((clear + BAR) / v["bars"]) - 1) if v["bars"] else 0
    return [v["post"] / 2 + (clear + BAR) * (i + 1) / (n + 1) - BAR / 2 for i in range(n)]


def arch_length(v):
    bend = bend_of(v)
    return 2 * (v["up"] + v["embed"] - v["post"] / 2 - bend) + (v["wide"] - v["post"] - 2 * bend) + math.pi * bend


def bend_of(v):
    """アーチの曲げ半径（管の中心）"""
    return min(v["post"] * 2.5, (v["wide"] - v["post"]) * 0.45, v["up"] * 0.6)


def quantities(lines, v):
    q = {"long": sum(x.long for x in lines) / 1000, "posts": sum(len(x.posts) for x in lines), "arches": sum(len(x.arches) for x in lines), "beam": 0.0, "bars": 0, "covered": 0.0}
    rows, off = heights(v), shift(v)
    for x in lines:
        path = x.shifted(off)
        for a, b in x.spans:
            s = math.dist(path[a], path[b])
            q["beam"] += s * len(rows) / 1000
            q["covered"] += _plan(x.posts[a], x.posts[b]) / 1000
            q["bars"] += len(bars_of(_plan(x.posts[a], x.posts[b]), v))
    if v["kind"] == ARCH:
        steel = q["arches"] * arch_length(v) / 1000 * tube_mass(v["post"], v["post_t"])
    else:
        steel = q["posts"] * (v["up"] + v["embed"]) / 1000 * tube_mass(v["post"], v["post_t"]) + q["beam"] * tube_mass(v["beam"], v["beam_t"])
        if q["bars"]:
            steel += q["bars"] * (rows[-1] - rows[0]) / 1000 * tube_mass(BAR, 1.6)
    q["steel"] = steel
    q["holes"] = q["posts"] + 2 * q["arches"]
    q["concrete"] = q["holes"] * v["base_w"] ** 2 * v["base_h"] / 1e9
    return q


def table(q, v):
    pcs = _t("本", "pcs")
    out = [(_t("種類", "Type"), v["name"], ""), (_t("線の延長", "Line length"), round(q["long"], 2), "m")]
    if v["kind"] == ARCH:
        out.append((_t("車止め", "Arches"), q["arches"], _t("基", "pcs")))
    else:
        out += [(_t("支柱", "Posts"), q["posts"], pcs), (_t("ビーム（横のパイプ）の合計", "Rails, total length"), round(q["beam"], 1), "m")]
        if q["bars"]:
            out.append((_t("縦の桟", "Vertical bars"), q["bars"], pcs))
    out.append((_t("鋼管の質量（計算）", "Tube mass (calculated)"), round(q["steel"], 1), "kg"))
    if v["weight"]:
        out.append((_t("参考質量（カタログ値 × 延長）", "Reference mass (catalog value x length)"), round(v["weight"] * q["covered"], 1), "kg"))
    if q["concrete"] > 0:
        out.append((_t("基礎のコンクリート（管の分を引かない）", "Footing concrete (tubes not deducted)"), round(q["concrete"], 2), "m³"))
        out.append((_t("基礎の数", "Footings"), q["holes"], _t("か所", "pcs")))
    return out


def size_rows(v):
    out = [(_t("支柱", "Post"), f"φ{v['post']:g} × {v['post_t']:g}", "mm"), (_t("地面からの高さ", "Height above ground"), round(v["up"]), "mm"), (_t("埋込みの深さ", "Embedment"), round(v["embed"]), "mm")]
    if v["kind"] == ARCH:
        out.append((_t("車止めの幅（外側）", "Arch width (outside)"), round(v["wide"]), "mm"))
        out.append((_t("置く間隔（中心から中心）", "Spacing (center to center)"), round(v["pitch"]), "mm"))
    else:
        out.append((_t("ビーム", "Rail"), f"φ{v['beam']:g} × {v['beam_t']:g} × {v['rows']}", "mm"))
        out.append((_t("ビームの中心の高さ", "Rail center heights"), " / ".join(f"{h:.0f}" for h in heights(v)), "mm"))
        out.append((_t("支柱の間隔", "Post spacing"), round(v["pitch"]), "mm"))
    if v["base_w"] and v["base_h"]:
        out.append((_t("基礎", "Footing"), f"{v['base_w']:.0f} × {v['base_w']:.0f} × {v['base_h']:.0f}", "mm"))
    return out


def notes_of(v):
    out = []
    if v["kind"] == GUARD:
        out.append(_t("車両用の柵は、種別（C・B・A）と形を道路管理者と決めます。この図は形と数量のめやすで、性能を確かめる物ではありません。",
                      "The grade (C, B, A) and shape of a vehicle barrier are decided with the road authority. This model is a guide to shape and quantity, not proof of performance."))
        out.append(_t("ビームの高さは割り付けた値です。製品の図面で確かめてください。", "Rail heights are laid out by this tool. Check them against the product drawing."))
        out.append(_t("土中に打ち込む前に、埋設物を確かめてください。", "Check for buried pipes and cables before driving posts."))
    if v["kind"] == CROSS and not 700 <= v["up"] <= 800:
        out.append(_t("横断防止の柵の高さは、700～800 mm が標準です。", "Crossing barriers are normally 700 to 800 mm high."))
    if v["kind"] == FALL and v["up"] < 1100:
        out.append(_t("転落防止の柵の高さは、1100 mm が標準です。", "Fall prevention railings are normally 1100 mm high."))
    if v["kind"] in (CROSS, FALL):
        out.append(_t("支柱・ビーム・基礎の寸法は、よくある大きさのめやすです。強さの計算はしていません。", "Post, rail and footing sizes are common values. Strength is not calculated."))
    if v["kind"] == ARCH:
        out.append(_t("車止めの間隔は、車いすが通れるように 900 mm 以上あけた場所を残してください。", "Leave at least one gap of 900 mm or more so that wheelchairs can pass."))
    if v["kind"] == TUBE:
        out.append(_t("工事用の仮の柵です。人が落ちる所の手すりには、足場の決まりに合った物を使ってください。", "This is a temporary site fence. Where people could fall, use a guardrail that meets the scaffold rules."))
    return out


# ---------------------------------------------------------------- 形
def vec(p):
    return FreeCAD.Vector(*p)


def pipe(a, b, size, k):
    a, b = vec(a) * k, vec(b) * k
    return Part.makeCylinder(size * k / 2, (b - a).Length, a, b - a)


def arch(v, k):
    """幅が X の向き、まん中が原点、地面が z=0 のアーチ"""
    r, bend, half, low, top = v["post"] / 2, bend_of(v), (v["wide"] - v["post"]) / 2, -v["embed"], v["up"] - v["post"] / 2
    parts = [pipe((s * half, 0, low), (s * half, 0, top - bend), v["post"], k) for s in (-1, 1)]
    if half - bend > 0.5:
        parts.append(pipe((bend - half, 0, top), (half - bend, 0, top), v["post"], k))
    for s in (-1, 1):
        ring = Part.Face(Part.Wire([Part.makeCircle(r * k, vec((s * half, 0, top - bend)) * k, FreeCAD.Vector(0, 0, 1))]))
        parts.append(ring.revolve(vec((s * (half - bend), 0, top - bend)) * k, FreeCAD.Vector(0, 1, 0), -90.0 * s))
    return parts


def build(lines, v, step=None):
    k = v["scale"]
    posts, rails, bars, caps, feet = [], [], [], [], []
    rows, off = heights(v), shift(v)
    whole = max(1, sum(len(x.posts) + len(x.arches) for x in lines))
    done = 0

    def _foot(x, y, z, turn):
        if v["base_w"] and v["base_h"]:
            w = v["base_w"] * k
            box = Part.makeBox(w, w, v["base_h"] * k, FreeCAD.Vector(-w / 2, -w / 2, -v["base_h"] * k))
            box.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), math.degrees(turn))
            box.translate(vec((x, y, z)) * k)
            feet.append(box)
    one = arch(v, k) if v["kind"] == ARCH else []
    for x in lines:
        for px, py, pz, turn in x.arches:
            for shape in one:
                copy = shape.copy()
                copy.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), math.degrees(turn))
                copy.translate(vec((px, py, pz)) * k)
                posts.append(copy)
            half = (v["wide"] - v["post"]) / 2
            for s in (-1, 1):
                _foot(px + s * half * math.cos(turn), py + s * half * math.sin(turn), pz, turn)
            done += 1
            if step and done % 20 == 0:
                step(done / whole)
        path = x.shifted(off)
        ways = {}
        for a, b in x.spans:
            ways.setdefault(a, math.atan2(x.posts[b][1] - x.posts[a][1], x.posts[b][0] - x.posts[a][0]))
            ways[b] = ways.get(b, ways[a])
        for i, p in enumerate(x.posts):
            posts.append(pipe((p[0], p[1], p[2] - v["embed"]), (p[0], p[1], p[2] + v["up"]), v["post"], k))
            _foot(*p, ways.get(i, 0.0))
            if v["kind"] == GUARD:                                   # 支柱とビームをつなぐ金具
                for h in rows:
                    caps.append(pipe((p[0], p[1], p[2] + h), (path[i][0], path[i][1], path[i][2] + h), v["beam"] * 0.6, k))
            done += 1
            if step and done % 20 == 0:
                step(done / whole)
        used = {}
        for a, b in x.spans:
            used[a], used[b] = used.get(a, 0) + 1, used.get(b, 0) + 1
        for a, b in x.spans:
            p, q = path[a], path[b]
            s = math.dist(p, q)
            way = [(c - d) / s for c, d in zip(q, p)]
            over = {GUARD: 150.0, TUBE: 150.0}.get(v["kind"], 0.0)
            p1 = p if used[a] > 1 else tuple(c - w * over for c, w in zip(p, way))
            q1 = q if used[b] > 1 else tuple(c + w * over for c, w in zip(q, way))
            for h in rows:
                rails.append(pipe((p1[0], p1[1], p1[2] + h), (q1[0], q1[1], q1[2] + h), v["beam"], k))
            flat = _plan(x.posts[a], x.posts[b])
            for m in bars_of(flat, v):
                c = [i + (j - i) * m / flat for i, j in zip(p, q)]
                bars.append(pipe((c[0], c[1], c[2] + rows[0]), (c[0], c[1], c[2] + rows[-1]), BAR, k))
        if off:                                                      # 折れ点でビームの継ぎ目を丸くふさぐ
            for i, n in used.items():
                if n > 1:
                    for h in rows:
                        rails.append(Part.makeSphere(v["beam"] * k / 2, vec((path[i][0], path[i][1], path[i][2] + h)) * k))
    out = []
    for name, label, shapes, color in (("PipeGuard_Posts", _t("支柱", "Posts") if v["kind"] != ARCH else _t("車止め", "Arches"), posts, v["color"]), ("PipeGuard_Rails", _t("ビーム", "Rails"), rails, v["color"]),
                                       ("PipeGuard_Bars", _t("縦の桟", "Vertical bars"), bars, v["color"]), ("PipeGuard_Brackets", _t("取付け金具", "Brackets"), caps, v["color"]),
                                       ("PipeGuard_Footings", _t("基礎", "Footings"), feet, CONCRETE)):
        if shapes:
            out.append((name, label, Part.makeCompound(shapes), color))
    return out


# ---------------------------------------------------------------- 画面
class PipeGuardDialog(Kit.KitDialog):
    PICTURE = (460, 300)

    def __init__(self, edges, parent=None):
        super(PipeGuardDialog, self).__init__(_t("パイプガードを作る", "Pipe Guard"), parent)
        self.edges, self.lines = edges, []
        self.combo_spec = self.combo(_t("種類:", "Type:"), [_t(*s.name) for s in SPECS])
        self.combo_spec.currentIndexChanged.connect(self.fill)
        self.combo_color = self.combo(_t("色:", "Color:"), [_t(ja, en) for ja, en, _c in COLORS], 1)
        self.combo_side = self.combo(_t("ビームを付ける側:", "Rails on the:"), [_t("進む方向の左", "Left of the line"), _t("進む方向の右", "Right of the line")])
        self.spin_up = self.spin(_t("地面からの高さ:", "Height above ground:"), 800, 300, 2000, 50, decimals=0)
        self.spin_embed = self.spin(_t("埋込みの深さ:", "Embedment:"), 1400, 0, 3000, 50, decimals=0)
        self.spin_pitch = self.spin(_t("支柱・車止めの間隔:", "Spacing of posts or arches:"), 2000, 500, 6000, 100, decimals=0)
        self.spin_rows = self.whole(_t("ビームの段数:", "Number of rails:"), 3, 1, 6)
        self.spin_wide = self.spin(_t("車止めの幅:", "Arch width:"), 700, 300, 3000, 50, decimals=0)
        self.spin_base_w = self.spin(_t("基礎の幅（0 = 基礎なし）:", "Footing width (0 = none):"), 0, 0, 1500, 50, decimals=0)
        self.spin_base_h = self.spin(_t("基礎の深さ:", "Footing depth:"), 0, 0, 2000, 50, decimals=0)
        self.chk_even = self.check(_t("支柱を等間隔に割り付ける（端に半端を出さない）", "Space the posts evenly (no short span at the end)"))
        self.spin_length = self.spin(_t("延長（線を選んでいないとき）:", "Length (without a line):"), 12000, 1000, 1000000, 1000, decimals=0)
        self.combo_scale = self.combo(_t("図面の単位:", "Drawing unit:"), [_t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"), _t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        self.button(_t("数量をExcelに出す", "Export to Excel"), self.export)
        self.fill()
        self.start()

    def fill(self, *_args):
        """種類を選び直したら、その形式の寸法を入れる"""
        s = SPECS[self.combo_spec.currentIndex()]
        ready, self._ready = self._ready, False
        for box, value in ((self.spin_up, s.up), (self.spin_embed, s.embed), (self.spin_pitch, s.pitch), (self.spin_rows, max(1, s.rows)), (self.spin_wide, s.wide or 700), (self.spin_base_w, s.base[0]), (self.spin_base_h, s.base[1])):
            box.setValue(value)
        self._ready = ready
        self.refresh()

    def values(self):
        s = SPECS[self.combo_spec.currentIndex()]
        return {"kind": s.kind, "name": _t(*s.name), "post": s.post[0], "post_t": s.post[1], "beam": s.beam[0], "beam_t": s.beam[1], "weight": s.weight, "bars": s.bars,
                "up": self.spin_up.value(), "embed": self.spin_embed.value(), "pitch": self.spin_pitch.value(), "rows": max(2, self.spin_rows.value()) if s.kind == FALL else self.spin_rows.value(),
                "wide": max(self.spin_wide.value(), s.post[0] * 4), "base_w": self.spin_base_w.value(), "base_h": self.spin_base_h.value() if self.spin_base_w.value() else 0.0, "even": self.chk_even.isChecked(),
                "left": self.combo_side.currentIndex() == 0, "color": COLORS[self.combo_color.currentIndex()][2], "length": self.spin_length.value(),
                "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0}

    def status(self):
        v = self.values()
        self.spin_length.setEnabled(not self.edges)
        self.combo_scale.setEnabled(bool(self.edges))
        self.combo_side.setEnabled(v["kind"] in (GUARD, TUBE))
        self.spin_rows.setEnabled(v["kind"] != ARCH)
        self.spin_wide.setEnabled(v["kind"] == ARCH)
        self.chk_even.setEnabled(v["kind"] != ARCH)
        self.spin_base_h.setEnabled(v["base_w"] > 0)
        self.lines = []
        try:
            if v["kind"] == ARCH and v["pitch"] < v["wide"]:
                raise GuardError(_t("間隔を、車止めの幅より大きくしてください。", "Make the spacing larger than the arch width."))
            if v["kind"] != ARCH and len(heights(v)) > 1 and heights(v)[1] - heights(v)[0] < v["beam"] * 1.2:
                raise GuardError(_t("ビームどうしがぶつかります。段数を減らすか、高くしてください。", "The rails collide. Use fewer rails or more height."))
            self.lines = [x for x in plan(self.edges, v) if x.spans or x.arches]
            if not self.lines:
                raise GuardError(_t("使える線がありません。", "No usable line was found."))
        except GuardError as e:
            return [], [str(e)], False
        q = quantities(self.lines, v)
        lines = [f"{a}: <b>{b:,}</b> {c}" if isinstance(b, (int, float)) else f"<b>{b}</b>" for a, b, c in table(q, v)]
        notes = notes_of(v)
        if v["base_w"] and v["base_h"] and v["base_h"] < v["embed"]:
            notes.append(_t("支柱が基礎の底より下へ出ます。基礎を深くしてください。", "The posts go below the footing. Make the footing deeper."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """2スパン分の正面の絵"""
        v = self.values()
        soil = min(v["embed"], 500.0)
        deep = max(soil, v["base_h"])
        arches = v["kind"] == ARCH
        spots = [0.0, v["pitch"]] if arches else [0.0, v["pitch"], 2 * v["pitch"]]
        edge = (v["wide"] / 2 if arches else 0) + 300
        place, _k = Kit.fit([(spots[0] - edge, -deep - 60), (spots[-1] + edge, v["up"] + 60)], width, height)
        color = tuple(int(c * 255) for c in v["color"])

        def _box(x0, x1, z0, z1, fill, line=(40, 50, 65)):
            Kit.polygon(painter, place, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], fill, line)
        _box(spots[0] - edge, spots[-1] + edge, -deep - 60, 0, (230, 215, 190), None)
        r, w = v["post"] / 2, v["base_w"] / 2
        legs = [x + s * (v["wide"] / 2 - r) for x in spots for s in (-1, 1)] if arches else spots
        for x in legs:
            if w and v["base_h"]:
                _box(x - w, x + w, -v["base_h"], 0, (190, 192, 190))
            if not arches:
                _box(x - r, x + r, -soil, v["up"], color)
        for x in spots if arches else []:
            bend, half, top = bend_of(v) + r, v["wide"] / 2, v["up"]

            def _edge(half, top, bend, x=x):
                turn = [i * math.pi / 16 for i in range(9)]
                return [(x - half, -soil)] + [(x - half + bend - bend * math.cos(a), top - bend + bend * math.sin(a)) for a in turn] + [(x + half - bend + bend * math.sin(a), top - bend + bend * math.cos(a)) for a in turn] + [(x + half, -soil)]

            Kit.polygon(painter, place, _edge(half, top, bend) + _edge(half - 2 * r, top - 2 * r, bend - 2 * r)[::-1], color)
        rows, b = heights(v), v["beam"] / 2
        for m in (a + d for a in spots[:-1] for d in bars_of(v["pitch"], v)) if rows else []:
            _box(m - BAR / 2, m + BAR / 2, rows[0], rows[-1], color)
        for h in rows:
            _box(spots[0] - 150 * (v["kind"] in (GUARD, TUBE)), spots[-1] + 150 * (v["kind"] in (GUARD, TUBE)), h - b, h + b, color)

    def export(self):
        self.refresh()
        if not self._good:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("数量をExcelに出す", "Export to Excel"), _t("パイプガードの数量.xlsx", "pipe_guard_quantities.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        path = path if path.lower().endswith(".xlsx") else path + ".xlsx"
        v = self.values()
        try:
            save_excel(path, quantities(self.lines, v), v)
        except Exception as e:
            FreeCAD.Console.PrintError(f"PipeGuard: {e}\n")
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(
                f"保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてください。\n{e}", f"Could not save. If the file is open in Excel, close it first.\n{e}"))
            return
        QtWidgets.QMessageBox.information(self, _t("保存", "Saved"), _t(f"保存しました: {path}", f"Saved: {path}"))


def save_excel(path, q, v):
    head = [(h, "head") for h in (_t("項目", "Item"), _t("値", "Value"), _t("単位", "Unit"))]

    def _rows(items):
        return [[(a, "label"), (b, "metre" if isinstance(b, float) else "center"), (c, "center")] for a, b, c in items]
    lines = [[(_t("パイプガードの数量表", "Pipe Guard Quantities"), "title")], [], head] + _rows(table(q, v))
    lines += [[], [(_t("寸法", "Sizes"), "bold")], head] + _rows(size_rows(v)) + [[]] + [[(f"・{n}", "note")] for n in notes_of(v)]
    SheetFile.save(path, [SheetFile.Sheet(_t("数量", "Quantities"), [44, 52, 12], lines, 0, False)])


class Tool_MakePipeGuard:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pipe_guard.png"), "MenuText": "パイプガードを作る",
                "ToolTip": "選んだ線に沿って、パイプの柵を作ります。ガードパイプ、横断防止柵、転落防止柵、アーチ形の車止め、単管の柵から選べ、本数・質量・基礎のコンクリート量も出します"}

    def Activated(self):
        dlg = PipeGuardDialog(selected_lines(), FreeCADGui.getMainWindow())
        if dlg.run():
            v, lines = dlg.values(), dlg.lines
            busy = _t("柵を並べています...", "Placing the barrier...")
            Kit.create(_t("パイプガードを作る", "Pipe Guard"), "PipeGuard", lambda step: build(lines, v, lambda rate: step(5 + int(rate * 80), busy)))


FreeCADGui.addCommand("Construction_MakePipeGuard", Tool_MakePipeGuard())

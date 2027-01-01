# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeGuardrail.py
"""波形のビームのガードレールを、選んだ線に沿って作る

支柱・ビーム・ブラケットの寸法は「車両用防護柵標準仕様」の形式ごとの値（メーカーのカタログと、国・県の標準図で確かめた物）。
ビームの断面・取付け高さ・張り出し・袖ビーム・ブラケットの形は、次の標準図による。
  C・B・A 種: 国土交通省 東北地方整備局「路側用ガードレール（標準型）Gr-( )-4E」（平成15年、VIII-2）
  SC 種:      国土交通省 北陸地方整備局「路側用ガードレール（SC種）」（道-II-5）、鳥取県の防護柵工の図 5-6
図に数字のない所（山の平らな部分の幅など）は、図の線を測った値。線に沿った割り付けは、パイプガード（MakePipeGuard.py）と同じ物を使う。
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

PIECE = 4000.0                                       # ビーム1枚が受け持つ長さ（板は 4330。330 は重なり）
LAP = 160.0                                          # ビームと袖ビームが、端の支柱の中心から重なる長さ
TIP = 500.0                                          # 端の支柱の中心から、袖ビームの先までの長さ
HOOK = 50.0                                          # 半円の先の、まっすぐな部分
LIP = 20.0                                           # 袖ビームの上下の折り返し
# ビームの断面の中心線の上半分: {山の深さ: [(出, 高さ), ...]}。出は、ブラケットに当たる谷を 0 として道路の側を正とする
WAVES = {50.0: [(0.0, 22.0), (50.0, 83.0), (50.0, 140.0), (14.0, 175.0)], 75.0: [(0.0, 27.0), (75.0, 83.0), (75.0, 146.0), (31.0, 175.0)],
         85.0: [(85.0, 16.0), (0.0, 73.0), (0.0, 119.0), (85.0, 176.0), (85.0, 208.0), (0.0, 250.0)]}
FOLD = math.radians(100)                             # これより急な角では、ビームを切って両方に袖を付ける


class Spec:
    """1つの形式。beam は厚さ・幅・山の深さ、curl は袖ビームの厚さ・幅・巻込みの外径。up は支柱の頭まで、mid はビームの中心までの高さ。
    arm は、支柱の面からビームの谷の裏まで（ブラケットの高さ）。weight は、カタログの参考質量（kg/m、塗装品）"""
    def __init__(self, name, post, beam, up, mid, embed, pitch, bracket, arm, curl, weight):
        self.name, self.post, self.beam, self.up, self.mid, self.embed, self.pitch = name, post, beam, up, mid, embed, pitch
        self.bracket, self.arm, self.curl, self.weight = bracket, arm, curl, weight


def _specs():
    out = []
    small, wide = (4.5, 70.0, 300.0), (6.0, 270.0, 300.0)            # ブラケット: 厚さ・高さ・長さ
    for grade, post, beam, up, mid, deep, bracket, arm, curl, soil, block in (
            ("C", (114.3, 4.5), (2.3, 350.0, 50.0), 700, 600, 1400, small, 31.0, (2.3, 356.0, 200.0), 16.0, 16.4),
            ("B", (114.3, 4.5), (3.2, 350.0, 50.0), 700, 600, 1500, small, 31.0, (2.3, 356.0, 200.0), 19.4, 19.5),
            ("A", (139.8, 4.5), (4.0, 350.0, 75.0), 700, 600, 1650, small, 31.0, (3.2, 356.0, 250.0), 26.0, 25.8),
            ("SC", (139.8, 4.5), (4.0, 500.0, 85.0), 850, 675, 1650, wide, 35.0, (3.2, 507.0, 250.0), 37.8, 38.8)):
        out.append(Spec((f"Gr-{grade}-4E（土中・支柱 4 m ごと）", f"Gr-{grade}-4E (in soil, posts every 4 m)"), post, beam, up, mid, deep, 4000, bracket, arm, curl, soil))
        out.append(Spec((f"Gr-{grade}-2B（コンクリートに建てる・支柱 2 m ごと）", f"Gr-{grade}-2B (in concrete, posts every 2 m)"), post, beam, up, mid, 400, 2000, bracket, arm, curl, block))
    return out


SPECS = _specs()


# ---------------------------------------------------------------- 波形の断面
def wave(deep):
    """断面の中心線: [(出, 高さ), ...]。山の深さで形が決まる"""
    half = WAVES[deep]
    return [(d, -z) for d, z in reversed(half)] + half


def plate(deep, thick):
    """厚さを付けた断面の輪郭。谷の裏の面が 0"""
    line = wave(deep)
    sides = []
    for s in (-1, 1):
        out = []
        for i, p in enumerate(line):
            ways = []
            for a, b in ((i - 1, i), (i, i + 1)):
                if a >= 0 and b < len(line):
                    x, y = line[b][0] - line[a][0], line[b][1] - line[a][1]
                    size = math.hypot(x, y)
                    ways.append((y / size, -x / size))
            nx, ny = sum(w[0] for w in ways) / len(ways), sum(w[1] for w in ways) / len(ways)
            k = s * thick / 2 / (nx * nx + ny * ny)
            out.append((p[0] + nx * k + thick / 2, p[1] + ny * k))
        sides.append(out)
    return sides[0] + sides[1][::-1]


def spread(deep):
    """板を平らに広げた幅"""
    line = wave(deep)
    return sum(math.dist(a, b) for a, b in zip(line, line[1:]))


# ---------------------------------------------------------------- 線に沿った割り付け
class Rail:
    """1本のガードレール。posts = [(x, y, z, 向き), ...]、path = ビームの通り道の点、closed なら輪になる"""
    def __init__(self, path, posts, closed):
        self.path, self.posts, self.closed = path, posts, closed
        self.long = sum(_plan(a, b) for a, b in zip(path, path[1:] + (path[:1] if closed else [])))


def _turn(a, b, c):
    return math.remainder(math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0]), 2 * math.pi)


def _thin(path):
    """まっすぐな所の点を省く"""
    out = path[:1]
    for p, q in zip(path[1:], path[2:]):
        a = out[-1]
        s = _plan(a, p) / max(_plan(a, q), 1e-9)
        if abs(_turn(a, p, q)) > math.radians(0.3) or abs(a[2] + (q[2] - a[2]) * s - p[2]) > 2.0:
            out.append(p)
    return out + path[-1:]


def _marks(part, long):
    """ビームの断面を置く位置。1 m ごとと、はっきり曲がる点"""
    bends, now = [], 0.0
    for a, b, c in zip(part, part[1:], part[2:]):
        now += _plan(a, b)
        if abs(_turn(a, b, c)) > math.radians(1.5) and now - (bends[-1] if bends else 0.0) > 250.0 and long - now > 250.0:
            bends.append(now)
    fixed = [0.0] + bends + [long]
    out = set(fixed)
    for a, b in zip(fixed, fixed[1:]):
        n = max(1, round((b - a) / 1000.0))
        out |= {a + (b - a) * i / n for i in range(1, n)}
    return sorted(out)


def rails_of(points, closed, v):
    """線を、角の急な所で切って Rail の一覧にする"""
    parts = [p for p in runs(points, closed) if sum(_plan(a, b) for a, b in zip(p, p[1:])) >= 1000.0]
    whole = sum(_plan(a, b) for p in parts for a, b in zip(p, p[1:]))
    if whole / v["pitch"] > MOST:
        raise GuardError(_t("数が多すぎます。線を分けてください。", "Too many pieces. Split the line."))
    out, path, posts = [], [], []
    for part in parts:
        long = sum(_plan(a, b) for a, b in zip(part, part[1:]))
        spots = walk(part, marks_of(long, v))
        line = _thin([p[:3] for p in walk(part, _marks(part, long))])
        joined = path and math.dist(path[-1], line[0]) < 1.0
        if joined and abs(_turn(path[-2], path[-1], line[1])) <= FOLD:
            old = posts.pop()
            half = math.remainder(spots[0][3] - old[3], 2 * math.pi) / 2
            posts += [old[:3] + (old[3] + half,)] + spots[1:]
            path += line[1:]
        else:
            if path:
                out.append(Rail(path, posts, False))
            path, posts = line, spots
    if path:
        out.append(Rail(path, posts, False))
    if closed and len(out) == 1 and len(path) > 3 and math.dist(path[0], path[-1]) < 1.0 and abs(_turn(path[-2], path[0], path[1])) <= FOLD:
        last = posts.pop()
        half = math.remainder(posts[0][3] - last[3], 2 * math.pi) / 2
        posts[0] = posts[0][:3] + (last[3] + half,)
        out = [Rail(path[:-1], posts, True)]
    return out


def plan(edges, v):
    if not edges:
        return rails_of([(0.0, 0.0, 0.0), (v["length"], 0.0, 0.0)], False, v)
    lines = [line_points(e, v["scale"]) for e in edges]
    return [r for points, _ways, closed in RoadGeometry.join_edges(lines, 10.0) for r in rails_of(points, closed, v)]


def sides_of(v):
    side = 1 if v["left"] else -1
    return (side, -side) if v["both"] else (side,)


def front(v):
    """支柱の面から、ビームの前までの長さ"""
    return v["arm"] + v["deep"] + v["thick"]


def reach(v):
    """支柱の中心から、ビームの谷の裏までの長さ"""
    return v["post"] / 2 + v["arm"]


# ---------------------------------------------------------------- 数量
def quantities(rails, v):
    n = len(sides_of(v))
    q = {"long": sum(r.long for r in rails) / 1000, "posts": sum(len(r.posts) for r in rails)}
    q["brackets"] = q["posts"] * n
    q["beams"] = sum(math.ceil(r.long / PIECE - 1e-6) for r in rails) * n
    q["ends"] = sum(0 if r.closed else 2 for r in rails) * n if v["curl"] else 0
    q["steel"] = q["posts"] * (v["up"] + v["embed"]) / 1000 * tube_mass(v["post"], v["post_t"]) + q["beams"] * 4.33 * v["thick"] * spread(v["deep"]) * 0.00785
    q["mass"] = v["weight"] * q["long"] if n == 1 else 0.0
    q["concrete"] = q["posts"] * v["base_w"] ** 2 * v["base_h"] / 1e9
    return q


def table(q, v):
    pcs = _t("本", "pcs")
    out = [(_t("種類", "Type"), v["name"], ""), (_t("延長（袖を除く）", "Length (without end pieces)"), round(q["long"], 2), "m"), (_t("支柱", "Posts"), q["posts"], pcs),
           (_t("ビーム（長さ 4330）", "Beams (4330 long)"), q["beams"], _t("枚", "pcs")), (_t("ブラケット", "Brackets"), q["brackets"], _t("個", "pcs"))]
    if q["ends"]:
        out.append((_t("袖ビーム", "End pieces"), q["ends"], _t("枚", "pcs")))
    out.append((_t("支柱とビームの質量（計算）", "Mass of posts and beams (calculated)"), round(q["steel"], 1), "kg"))
    if q["mass"]:
        out.append((_t("参考質量（カタログ値 × 延長）", "Reference mass (catalog value x length)"), round(q["mass"], 1), "kg"))
    if q["concrete"] > 0:
        out.append((_t("基礎のコンクリート（管の分を引かない）", "Footing concrete (tubes not deducted)"), round(q["concrete"], 2), "m³"))
    return out


def size_rows(v):
    out = [(_t("支柱", "Post"), f"φ{v['post']:g} × {v['post_t']:g} × {v['up'] + v['embed']:.0f}", "mm"), (_t("ビーム", "Rail"), f"{v['thick']:g} × {v['wide']:.0f} × {'4330' if v['wide'] < 400 else '4320'}", "mm"),
           (_t("波の深さ", "Wave depth"), round(v["deep"]), "mm"), (_t("袖ビーム", "End pieces"), f"{v['end'][0]:g} × {v['end'][1]:g} × {TIP + LAP:g}（φ{v['end'][2]:g}）", "mm"),
           (_t("ブラケット", "Brackets"), " × ".join(f"{x:g}" for x in v["bracket"]), "mm"), (_t("支柱の面からビームの前まで", "Post face to front of beam"), round(front(v)), "mm"), (_t("地面からビームの中心まで", "Ground to beam center"), round(v["mid"]), "mm"),
           (_t("地面からビームの上まで", "Ground to top of beam"), round(v["mid"] + v["wide"] / 2), "mm"), (_t("地面から支柱の頭まで", "Ground to top of post"), round(v["up"]), "mm"),
           (_t("埋込みの深さ", "Embedment"), round(v["embed"]), "mm"), (_t("支柱の間隔", "Post spacing"), round(v["pitch"]), "mm")]
    if v["base_w"] and v["base_h"]:
        out.append((_t("基礎", "Footing"), f"{v['base_w']:.0f} × {v['base_w']:.0f} × {v['base_h']:.0f}", "mm"))
    return out


def notes_of(v):
    out = [_t("車両用の柵は、種別（C・B・A など）と形を道路管理者と決めます。この図は形と数量のめやすで、性能を確かめる物ではありません。",
              "The grade (C, B, A and so on) and shape of a vehicle barrier are decided with the road authority. This model is a guide to shape and quantity, not proof of performance.")]
    out.append(_t("ビームの断面・高さ・袖ビーム・金具は、国土交通省の地方整備局と県の標準図に合わせています。角の丸みとボルトは省いています。",
                  "The beam section, heights, end pieces and brackets follow the standard drawings of Japan's road authorities. Rounded corners and bolts are left out."))
    if v["both"]:
        out.append(_t("両側のビームは、中央分離帯の形のめやすです。分離帯用の形式（Gr-Cm など）とは、支柱や金具が違います。", "Beams on both sides show the look of a median barrier. Median types such as Gr-Cm use different posts and fittings."))
    if v["embed"] > 500:
        out.append(_t("土中に打ち込む前に、埋設物を確かめてください。", "Check for buried pipes and cables before driving posts."))
    return out


# ---------------------------------------------------------------- 形
def _face(p, way, side, v, stretch=1.0):
    """通り道の点に立てた、ビームの断面の輪郭（mm）。way は線の向き、道路の側は side"""
    nx, ny = -math.sin(way) * side, math.cos(way) * side
    base = reach(v)
    return [(p[0] + nx * (base + d) * stretch, p[1] + ny * (base + d) * stretch, p[2] + v["mid"] + z) for d, z in plate(v["deep"], v["thick"])]


def beam(rail, side, v, k):
    """角では留めにして、断面をつないだビーム"""
    path, n = list(rail.path), len(rail.path)
    if not rail.closed:                                              # 端では、支柱の中心より先まで出る
        for i, j in ((0, 1), (-1, -2)):
            a, b = path[i], path[j]
            size = _plan(a, b)
            path[i] = tuple(a[m] - (b[m] - a[m]) / size * LAP for m in range(3))
    wires = []
    for i, p in enumerate(path):
        before = path[i - 1] if i or rail.closed else None
        after = path[(i + 1) % n] if i < n - 1 or rail.closed else None
        ways = [math.atan2(b[1] - a[1], b[0] - a[0]) for a, b in ((before, p), (p, after)) if a is not None and b is not None]
        half = math.remainder(ways[-1] - ways[0], 2 * math.pi) / 2
        points = [vec(q) * k for q in _face(p, ways[0] + half, side, v, 1 / math.cos(half))]
        wires.append(Part.makePolygon(points + points[:1]))
    if rail.closed:
        wires.append(wires[0])
    return [Part.makeLoft([a, b], True, True) for a, b in zip(wires, wires[1:])]


def curl(p, way, side, end, v, k):
    """袖ビーム。end が 1 なら線の終わり、-1 なら始まりに付き、道路と反対の側へ半円に巻く。
    平らな板の上下を折り返した形で、ビームの前に重なる"""
    t, wide, size = v["end"]
    face = v["post"] / 2 + front(v) + t                              # 支柱の中心から、板の前の面まで
    r = face if v["both"] else size / 2                              # 両側のときは、支柱のまん中で左右が合うように 90 度だけ曲げる
    x = TIP - r
    ux, uy = math.cos(way) * end, math.sin(way) * end
    nx, ny = -math.sin(way) * side, math.cos(way) * side
    grip = v["deep"] - WAVES[v["deep"]][-1][0] + v["thick"] + t      # 重なる所では、折り返しがビームの縁まで届く

    def _at(s, w):
        return ((p[0] + ux * s + nx * w) * k, (p[1] + uy * s + ny * w) * k)

    def _strip(a, b, start):
        """板の前の面から a 〜 b だけ奥の帯（上から見た形）。start は、奥の側の線の始まり"""
        q = math.sqrt(0.5)
        if v["both"]:
            path = [("line", _at(-LAP, face - a)), ("line", _at(x, face - a)), ("arc", _at(x + (r - a) * q, (r - a) * q), _at(TIP - a, 0)), ("line", _at(TIP - b, 0)),
                    ("arc", _at(x + (r - b) * q, (r - b) * q), _at(x, face - b))]
        else:
            path = [("line", _at(-LAP, face - a)), ("line", _at(x, face - a)), ("arc", _at(TIP - a, face - r), _at(x, face - 2 * r + a)), ("line", _at(x - HOOK, face - 2 * r + a)),
                    ("line", _at(x - HOOK, face - 2 * r + b)), ("line", _at(x, face - 2 * r + b)), ("arc", _at(TIP - b, face - r), _at(x, face - b))]
        return Kit.make_face(path + [("line", _at(s, w)) for s, w in start])

    low = p[2] + v["mid"] - wide / 2
    out = _strip(0.0, t, [(-LAP, face - t)]).extrude(FreeCAD.Vector(0, 0, wide * k))
    out.translate(FreeCAD.Vector(0, 0, low * k))
    lips = []
    for z in (low, low + wide - t):
        lip = _strip(t, LIP, [(264.0, face - LIP), (172.0, face - grip), (-LAP, face - grip)]).extrude(FreeCAD.Vector(0, 0, t * k))
        lip.translate(FreeCAD.Vector(0, 0, z * k))
        lips.append(lip)
    return Kit.join(out, lips)


def bracket(v, k):
    """支柱とビームの間の、帽子の形に曲げた板。原点は支柱の中心、+y が道路の側"""
    t, h, wide = v["bracket"]
    near, far, half = v["post"] / 2, reach(v), 50.0                   # half は、支柱に当たる台の幅の半分
    out = []
    for x, y, w, d in ((-half, near, 2 * half, t), (-half, near + t, t, far - near - t), (half - t, near + t, t, far - near - t),
                       (-wide / 2, far - t, wide / 2 - half, t), (half, far - t, wide / 2 - half, t)):
        out.append(Part.makeBox(w * k, d * k, h * k, FreeCAD.Vector(x, y, -h / 2) * k))
    return Part.makeCompound(out)


def build(rails, v, step=None):
    k = v["scale"]
    posts, beams, arms, ends, feet = [], [], [], [], []
    one = bracket(v, k)
    whole, done = max(1, sum(len(r.posts) for r in rails)), 0
    for r in rails:
        for side in sides_of(v):
            beams += beam(r, side, v, k)
            if v["curl"] and not r.closed:
                a, b = r.path[0], r.path[1]
                ends.append(curl(a, math.atan2(b[1] - a[1], b[0] - a[0]), side, -1, v, k))
                a, b = r.path[-2], r.path[-1]
                ends.append(curl(b, math.atan2(b[1] - a[1], b[0] - a[0]), side, 1, v, k))
        for x, y, z, way in r.posts:
            posts.append(pipe((x, y, z - v["embed"]), (x, y, z + v["up"]), v["post"], k))
            for side in sides_of(v):
                arm = one.copy()
                arm.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), math.degrees(way) + (0 if side > 0 else 180))
                arm.translate(vec((x, y, z + v["mid"])) * k)
                arms.append(arm)
            if v["base_w"] and v["base_h"]:
                w = v["base_w"] * k
                box = Part.makeBox(w, w, v["base_h"] * k, FreeCAD.Vector(-w / 2, -w / 2, -v["base_h"] * k))
                box.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), math.degrees(way))
                box.translate(vec((x, y, z)) * k)
                feet.append(box)
            done += 1
            if step and done % 20 == 0:
                step(done / whole)
    return [(name, label, Part.makeCompound(shapes), color) for name, label, shapes, color in (
        ("Guardrail_Posts", _t("支柱", "Posts"), posts, v["color"]), ("Guardrail_Beams", _t("ビーム", "Rails"), beams, v["color"]), ("Guardrail_Ends", _t("袖ビーム", "End pieces"), ends, v["color"]),
        ("Guardrail_Brackets", _t("ブラケット", "Brackets"), arms, v["color"]), ("Guardrail_Footings", _t("基礎", "Footings"), feet, CONCRETE)) if shapes]


# ---------------------------------------------------------------- 画面
class GuardrailDialog(Kit.KitDialog):
    PICTURE = (460, 320)

    def __init__(self, edges, parent=None):
        super(GuardrailDialog, self).__init__(_t("ガードレールを作る", "Guardrail"), parent)
        self.edges, self.rails = edges, []
        self.combo_spec = self.combo(_t("形式:", "Type:"), [_t(*s.name) for s in SPECS])
        self.combo_spec.currentIndexChanged.connect(self.fill)
        self.combo_color = self.combo(_t("色:", "Color:"), [_t(ja, en) for ja, en, _c in COLORS], 0)
        self.combo_side = self.combo(_t("道路の側（ビームが向く側）:", "Road side (beam faces it):"), [_t("進む方向の左", "Left of the line"), _t("進む方向の右", "Right of the line")], 1)
        self.chk_both = self.check(_t("両側にビームを付ける（中央分離帯）", "Beams on both sides (median)"))
        self.chk_curl = self.check(_t("端に袖ビームを付ける", "Add curved end pieces"), True)
        self.spin_mid = self.spin(_t("ビームの中心の高さ:", "Beam center height:"), 600, 400, 1000, 10, decimals=0)
        self.spin_embed = self.spin(_t("埋込みの深さ:", "Embedment:"), 1400, 100, 3000, 50, decimals=0)
        self.spin_pitch = self.spin(_t("支柱の間隔:", "Post spacing:"), 4000, 1000, 4000, 500, decimals=0)
        self.spin_base_w = self.spin(_t("基礎の幅（0 = 基礎なし）:", "Footing width (0 = none):"), 0, 0, 1500, 50, decimals=0)
        self.spin_base_h = self.spin(_t("基礎の深さ:", "Footing depth:"), 500, 100, 2000, 50, decimals=0)
        self.chk_even = self.check(_t("支柱を等間隔に割り付ける（端に半端を出さない）", "Space the posts evenly (no short span at the end)"))
        self.spin_length = self.spin(_t("延長（線を選んでいないとき）:", "Length (without a line):"), 12000, 1000, 1000000, 4000, decimals=0)
        self.combo_scale = self.combo(_t("図面の単位:", "Drawing unit:"), [_t("1 = 1 mm（FreeCADで描いた線）", "1 = 1 mm (drawn in FreeCAD)"), _t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        self.button(_t("数量をExcelに出す", "Export to Excel"), self.export)
        self.fill()
        self.start()

    def fill(self, *_args):
        """形式を選び直したら、その寸法を入れる"""
        s = SPECS[self.combo_spec.currentIndex()]
        ready, self._ready = self._ready, False
        for box, value in ((self.spin_mid, s.mid), (self.spin_embed, s.embed), (self.spin_pitch, s.pitch)):
            box.setValue(value)
        self._ready = ready
        self.refresh()

    def values(self):
        s = SPECS[self.combo_spec.currentIndex()]
        mid = self.spin_mid.value()
        return {"name": _t(*s.name), "post": s.post[0], "post_t": s.post[1], "thick": s.beam[0], "wide": s.beam[1], "deep": s.beam[2], "bracket": s.bracket, "arm": s.arm, "end": s.curl, "weight": s.weight,
                "up": s.up + mid - s.mid, "mid": mid, "embed": self.spin_embed.value(), "pitch": self.spin_pitch.value(), "base_w": self.spin_base_w.value(),
                "base_h": self.spin_base_h.value() if self.spin_base_w.value() else 0.0, "even": self.chk_even.isChecked(), "both": self.chk_both.isChecked(), "curl": self.chk_curl.isChecked(),
                "left": self.combo_side.currentIndex() == 0, "color": COLORS[self.combo_color.currentIndex()][2], "length": self.spin_length.value(),
                "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0}

    def status(self):
        v = self.values()
        self.spin_length.setEnabled(not self.edges)
        self.combo_scale.setEnabled(bool(self.edges))
        self.spin_base_h.setEnabled(v["base_w"] > 0)
        self.rails = []
        try:
            self.rails = plan(self.edges, v)
            if not self.rails:
                raise GuardError(_t("使える線がありません。1 m 以上の線を選んでください。", "No usable line was found. Select a line of 1 m or more."))
        except GuardError as e:
            return [], [str(e)], False
        lines = [f"{a}: <b>{b:,}</b> {c}" if isinstance(b, (int, float)) else f"<b>{b}</b>" for a, b, c in table(quantities(self.rails, v), v)]
        notes = notes_of(v)
        if v["base_w"] and v["base_h"] < v["embed"]:
            notes.append(_t("支柱が基礎の底より下へ出ます。基礎を深くしてください。", "The posts go below the footing. Make the footing deeper."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """左が断面、右が正面"""
        v = self.values()
        color = tuple(int(c * 255) for c in v["color"])
        soil = min(v["embed"], 450.0)
        deep = max(soil, v["base_h"])
        r, top = v["post"] / 2, v["mid"] + v["wide"] / 2
        far = 700.0 + 1600.0
        place, _k = Kit.fit([(-420, -deep - 40), (far, top + 60)], width, height)

        def _box(x0, x1, z0, z1, fill, line=(40, 50, 65)):
            Kit.polygon(painter, place, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], fill, line)
        _box(-420, 420, -deep - 40, 0, (230, 215, 190), None)
        _box(480, far, -deep - 40, 0, (230, 215, 190), None)
        w = v["base_w"] / 2
        for x in (0.0, 780.0, 1980.0):
            if w:
                _box(x - min(w, 400), x + min(w, 400), -v["base_h"], 0, (190, 192, 190))
            _box(x - r, x + r, -soil, v["up"], color)
        for side in sides_of(v):
            s = -side                                                # 線の向きに見たとき、左が道路
            _box(*sorted((s * r, s * reach(v))), v["mid"] - v["bracket"][1] / 2, v["mid"] + v["bracket"][1] / 2, color)
            Kit.polygon(painter, place, [(s * (reach(v) + d), v["mid"] + h) for d, h in plate(v["deep"], max(v["thick"], 9.0))], color)
        _box(500, far - 20, v["mid"] - v["wide"] / 2, top, color)
        for _d, h in wave(v["deep"])[1:-1]:
            Kit.polygon(painter, place, [(500, v["mid"] + h), (far - 20, v["mid"] + h)], None, (120, 130, 140))

    def export(self):
        self.refresh()
        if not self._good:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, _t("数量をExcelに出す", "Export to Excel"), _t("ガードレールの数量.xlsx", "guardrail_quantities.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        path = path if path.lower().endswith(".xlsx") else path + ".xlsx"
        v = self.values()
        try:
            save_excel(path, quantities(self.rails, v), v)
        except Exception as e:
            FreeCAD.Console.PrintError(f"Guardrail: {e}\n")
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), _t(
                f"保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてください。\n{e}", f"Could not save. If the file is open in Excel, close it first.\n{e}"))
            return
        QtWidgets.QMessageBox.information(self, _t("保存", "Saved"), _t(f"保存しました: {path}", f"Saved: {path}"))


def save_excel(path, q, v):
    head = [(h, "head") for h in (_t("項目", "Item"), _t("値", "Value"), _t("単位", "Unit"))]

    def _rows(items):
        return [[(a, "label"), (b, "metre" if isinstance(b, float) else "center"), (c, "center")] for a, b, c in items]
    lines = [[(_t("ガードレールの数量表", "Guardrail Quantities"), "title")], [], head] + _rows(table(q, v))
    lines += [[], [(_t("寸法", "Sizes"), "bold")], head] + _rows(size_rows(v)) + [[]] + [[(f"・{n}", "note")] for n in notes_of(v)]
    SheetFile.save(path, [SheetFile.Sheet(_t("数量", "Quantities"), [44, 52, 12], lines, 0, False)])


class Tool_MakeGuardrail:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "guardrail.png"), "MenuText": "ガードレールを作る",
                "ToolTip": "選んだ線に沿って、波形のビームのガードレールを作ります。C・B・A・SC 種の形式を選べ、カーブにも沿います。端の袖ビームや両側のビームも付けられ、支柱・ビームの数と質量を出します"}

    def Activated(self):
        dlg = GuardrailDialog(selected_lines(), FreeCADGui.getMainWindow())
        if dlg.run():
            v, rails = dlg.values(), dlg.rails
            busy = _t("柵を並べています...", "Placing the barrier...")
            Kit.create(_t("ガードレールを作る", "Guardrail"), "Guardrail", lambda step: build(rails, v, lambda rate: step(5 + int(rate * 80), busy)))


FreeCADGui.addCommand("Construction_MakeGuardrail", Tool_MakeGuardrail())

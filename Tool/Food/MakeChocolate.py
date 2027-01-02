# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Food/MakeChocolate.py
"""チョコレートを作る。チョコレート用の3Dプリンターで作る形と、シリコーン型を作るための原型

1粒は、部品（piece）の集まりで表す。作る形・下絵・重さの見積もりを、同じ部品から求める
  ("soft", [輪, ...])      なめらかな面。輪は同じ数の点で、下から上へ
  ("facet", [輪, ...])     平らな面のカット。次の輪の点は、前の輪の辺のまん中の上に来る
  ("prism", [輪, ...])     平らな面。次の輪の点は、前の輪の点の上に来る
  ("flat", 輪郭, 下, 高さ)  板（Core/Charm.py の輪郭）
  ("dome", x, y, 下, 半径, 高さ)  丸い粒
"""
import math

import FreeCADGui
import Part

import Core.Charm as Charm
import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Core.Tidy import sound, weld

HEART, CAT, BEAR, PAW, GEM, CUT, GEAR, STAR, ROSE, SWIRL, MUM, GIFT, BAR, WORD = range(14)
MIXES = ((HEART, CAT, BEAR, PAW), (GEM, CUT, GEAR, STAR), (ROSE, SWIRL, MUM, GIFT), (HEART, GEM, ROSE, CAT, CUT, SWIRL, BEAR, STAR, GIFT))
REAL, MASTER = range(2)
MILK, DARK, WHITE, BERRY, MATCHA, VARIOUS = range(6)
COLORS = ((0.46, 0.27, 0.15), (0.25, 0.14, 0.09), (0.96, 0.90, 0.76), (0.94, 0.62, 0.69), (0.60, 0.69, 0.38))
SUITED = (BERRY, WHITE, MILK, BERRY, DARK, BERRY, DARK, WHITE, BERRY, MILK, MATCHA, WHITE, MILK, DARK)                 # 詰め合わせのとき、デザインに合う色
DENSITY, KCAL = 1.3, 5.6                             # チョコレート 1 cm³ の重さ（g）と、1 g のエネルギー（kcal）の目安
TRAY = (0.90, 0.92, 0.95)


# ---------------------------------------------------------------- 輪郭の点
def ring_of(far, n=72):
    """中央から各方向への距離 far(角度) の輪"""
    return [(far(2 * math.pi * i / n) * math.cos(2 * math.pi * i / n), far(2 * math.pi * i / n) * math.sin(2 * math.pi * i / n)) for i in range(n)]


def smooth(ring, times):
    """とがった所を丸める"""
    n = len(ring)
    for _k in range(times):
        ring = [tuple((ring[i - 1][j] + 2 * ring[i][j] + ring[(i + 1) % n][j]) / 4 for j in (0, 1)) for i in range(n)]
    return ring


def sized(ring, wide):
    """大きいほうの寸法が wide になるように伸ばし、中央を原点に置く"""
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    k = wide / max(max(xs) - min(xs), max(ys) - min(ys))
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    return [((x - cx) * k, (y - cy) * k) for x, y in ring]


def heart_ring(n=72):
    return [(16 * math.sin(a) ** 3, 13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)) for a in (2 * math.pi * i / n for i in range(n))][::-1]


def union_ring(circles, spikes=(), n=72):
    """中央を含む円と、ほかの円・三角を合わせた外側の輪"""
    def far(a):
        ux, uy, best = math.cos(a), math.sin(a), 0.0
        for cx, cy, r in circles:
            b = cx * ux + cy * uy
            d = r * r - (cx * cx + cy * cy - b * b)
            if d >= 0:
                best = max(best, b + math.sqrt(d))
        for tri in spikes:
            for p, q in zip(tri, tri[1:] + tri[:1]):
                ex, ey = q[0] - p[0], q[1] - p[1]
                det = ux * ey - uy * ex
                if abs(det) > 1e-9:
                    s, k = (p[0] * ey - p[1] * ex) / det, (p[0] * uy - p[1] * ux) / det
                    if 0 <= k <= 1:
                        best = max(best, s)
        return best
    return ring_of(far, n)


def dome_rings(ring, z0, high, power=2.3, last=0.22, steps=9, at=(0.0, 0.0), turn=None):
    """輪を縮めながら積み上げた、ふっくらした形。power が大きいほど、上が平ら。last = いちばん上の大きさの割合"""
    end = math.acos(last ** (power / 2))
    top = math.sin(end) ** (2 / power)
    out = []
    for i in range(steps + 1):
        a = end * i / steps
        k, z = math.cos(a) ** (2 / power), math.sin(a) ** (2 / power) / top
        b = turn(z) if turn else 0.0
        c, s = math.cos(b) * k, math.sin(b) * k
        out.append([(at[0] + x * c - y * s, at[1] + x * s + y * c, z0 + high * z) for x, y in ring])
    return out


def scaled(ring, k, z):
    return [(x * k, y * k, z) for x, y in ring]


def middles(ring, k, z):
    """辺のまん中を k 倍した輪"""
    return [((p[0] + q[0]) / 2 * k, (p[1] + q[1]) / 2 * k, z) for p, q in zip(ring, ring[1:] + ring[:1])]


def strip(x, y, long_, wide, angle=0.0):
    """角の丸い細い帯の輪郭"""
    r = wide / 2
    h = max(long_ / 2 - r, 0.05)
    return Charm.moved([("line", (-h, -r)), ("line", (h, -r)), ("arc", (h + r, 0.0), (h, r)), ("line", (-h, r)), ("arc", (-h - r, 0.0), (-h, -r))], x, y, angle)


# ---------------------------------------------------------------- デザイン
def piece(kind, S, H, text=""):
    """1粒の部品の一覧。中央が原点、底が z = 0。S = 大きさ、H = 高さ。丸い粒は、支えなしで作れるように、半球より低くする"""
    return [q[:5] + (min(q[5], 0.92 * q[4]),) if q[0] == "dome" else q for q in _piece(kind, S, H, text)]


def _piece(kind, S, H, text):
    fine, up = max(0.055 * S, 1.6), max(0.1 * H, 1.2)                     # 細い線の幅と、盛り上げる高さ（ノズルより太く）
    if kind == HEART:
        return [("soft", dome_rings(sized(smooth(heart_ring(), 10), S), 0, H, 2.2, 0.2))]
    if kind in (CAT, BEAR):
        if kind == CAT:
            ears = [[(s * 0.28, 0.75), (s * 0.86, 1.28), (s * 0.95, 0.25)] for s in (-1, 1)]
            ring = sized(smooth(union_ring([(0, 0, 1.0)], ears), 3), S)
        else:
            ring = sized(smooth(union_ring([(0, 0, 1.0), (0.72, 0.76, 0.40), (-0.72, 0.76, 0.40)]), 2), S)
        top = H - up
        low = -0.07 * S
        out = [("soft", dome_rings(ring, 0, top, 3.6, 0.72, 8))] + [("dome", s * 0.17 * S, low + 0.07 * S, top, 0.052 * S, up) for s in (-1, 1)]
        if kind == CAT:
            out.append(("dome", 0.0, low - 0.045 * S, top, 0.045 * S, up * 0.9))
            for s in (-1, 1):
                out += [("flat", strip(s * 0.235 * S, low - 0.05 * S + d * S, 0.14 * S, fine, s * tilt), top, up * 0.7) for d, tilt in ((0.0, 0.12), (-0.085, -0.16))]
        else:
            out += [("dome", 0.0, low - 0.085 * S, top, 0.13 * S, up), ("dome", 0.0, low - 0.045 * S, top + 0.55 * up, 0.05 * S, up)]
        return out
    if kind == PAW:
        base = 0.66 * H
        ring = ring_of(lambda a: S / 2, 36)
        pad = sized(smooth(union_ring([(0, 0.10, 0.66), (0.42, -0.24, 0.50), (-0.42, -0.24, 0.50)], n=48), 5), 0.46 * S)
        return [("soft", dome_rings(ring, 0, base, 4.0, 0.78, 8)), ("soft", dome_rings(pad, base - 0.3, H - base + 0.3, 2.6, 0.42, 7, (0.0, -0.1 * S)))] + [
            ("dome", x * S, y * S, base, r * S, (H - base) * 0.9) for x, y, r in ((-0.255, 0.085, 0.073), (-0.095, 0.225, 0.082), (0.095, 0.225, 0.082), (0.255, 0.085, 0.073))]
    if kind == GEM:
        n = 8
        ring = [(S / 2 * math.cos(2 * math.pi * i / n), S / 2 * math.sin(2 * math.pi * i / n)) for i in range(n)]
        a = [("prism", [scaled(ring, 0.94, 0), scaled(ring, 1.0, 0.3 * H)])]
        mid = middles(ring, 0.84 / math.cos(math.pi / n), 0.72 * H)
        return [("facet", a[0][1] + [mid, middles([p[:2] for p in mid], 0.52 / 0.84 / math.cos(math.pi / n), H)], 1)]
    if kind == CUT:
        full = sized(smooth(heart_ring(144), 6), S)
        ring = full[::12]
        mid = middles(ring, 0.80, 0.74 * H)
        return [("facet", [scaled(ring, 0.95, 0), scaled(ring, 1.0, 0.3 * H), mid, middles([p[:2] for p in mid], 0.56, H)], 1)]
    if kind == GEAR:
        n, ring = 10, []
        for i in range(n):
            for d, r in ((-0.27, 0.40), (-0.17, 0.5), (0.17, 0.5), (0.27, 0.40)):
                a = 2 * math.pi * (i + d) / n
                ring.append((r * S * math.cos(a), r * S * math.sin(a)))
        top = 0.72 * H
        inner = [(0.27 * S * math.cos(math.radians(60 * i + 30)), 0.27 * S * math.sin(math.radians(60 * i + 30))) for i in range(6)]
        return [("prism", [scaled(ring, 1.0, 0), scaled(ring, 1.0, top - 0.06 * S), scaled(ring, 0.92, top)]), ("prism", [scaled(inner, 1.0, top - 0.2), scaled(inner, 0.72, H)])]
    if kind == STAR:
        ring = [((0.5 if i % 2 == 0 else 0.25) * S * math.cos(math.pi / 2 + math.pi * i / 5), (0.5 if i % 2 == 0 else 0.25) * S * math.sin(math.pi / 2 + math.pi * i / 5)) for i in range(10)]
        return [("prism", [scaled(ring, 0.95, 0), scaled(ring, 1.0, 0.28 * H), [(0.0, 0.0, H)]])]
    if kind == ROSE:
        out, layers = [], ((1.0, 6, 0.0, 0.42), (0.80, 5, 0.5, 0.60), (0.60, 5, 0.1, 0.76), (0.41, 4, 0.55, 0.89), (0.23, 3, 0.2, 1.0))
        low = 0.0                                    # 上の段は、下の段の中から始める。底の面が重なると、まとめる計算が失敗しやすい
        for k, n, shift, z in layers:
            ring = smooth(ring_of(lambda a: 0.5 * S * k * (0.80 + 0.20 * abs(math.cos(n * (a + shift) / 2)) ** 0.8), 72), 1)
            out.append(("soft", dome_rings(ring, low, H * z - low, *((5.0, 0.80, 8) if n > 3 else (3.0, 0.35, 9)))))
            low = 0.5 * H * z
        return out
    if kind == SWIRL:
        ring = ring_of(lambda a: 0.5 * S * (0.92 + 0.08 * math.cos(7 * a)), 84)
        return [("soft", dome_rings(ring, 0, H, 1.7, 0.14, 12, (0.0, 0.0), lambda z: 1.5 * z))]
    if kind == MUM:
        ring = ring_of(lambda a: 0.5 * S * (0.94 + 0.06 * math.cos(14 * a)), 112)
        return [("soft", dome_rings(ring, 0, 0.82 * H, 2.4, 0.34, 9)), ("dome", 0.0, 0.0, 0.80 * H, 0.15 * S, 0.2 * H)]
    if kind == GIFT:
        square = smooth(union_ring([(0, 0, 0.5)], [[(-1, -1), (1, -1), (1, 1), (-1, 1)]]), 2)
        box, body = sized(square, 0.94 * S), 0.72 * H
        out = [("soft", dome_rings(box, 0, body, 7.0, 0.86, 8))]
        w = max(0.17 * S, 2.4)
        a, b = S / 2, w / 2                          # 十字のリボン
        cross = [(b, -a), (b, -b), (a, -b), (a, b), (b, b), (b, a), (-b, a), (-b, b), (-a, b), (-a, -b), (-b, -b), (-b, -a)]
        out.append(("prism", [scaled(cross, 1.0, 0), scaled(cross, 1.0, body - 0.5), scaled(cross, 0.95, body + 0.9)]))
        for s in (-1, 1):
            loop = [(s * (0.01 + 0.28 * (0.5 - 0.5 * math.cos(q))) * S, 0.15 * S * math.sin(q) * (0.5 - 0.5 * math.cos(q)) ** 0.5) for q in (2 * math.pi * i / 40 for i in range(40))]
            loop = smooth(loop if s > 0 else loop[::-1], 2)
            cx = s * 0.17 * S
            turned = Charm.moved(("loop", [(x - cx, y) for x, y in loop]), 0, 0, s * 0.5)[1]
            out.append(("soft", dome_rings(turned, body - 0.2, H - body + 0.2, 2.6, 0.35, 7, (cx * math.cos(0.5), 0.17 * S * math.sin(0.5)))))
        out.append(("dome", 0.0, 0.02 * S, body + 0.5, 0.10 * S, H - body))
        return out
    wide, deep = 1.5 * S, S                          # 板チョコ
    base = 0.45 * H
    plate = [(-wide / 2, -deep / 2), (wide / 2, -deep / 2), (wide / 2, deep / 2), (-wide / 2, deep / 2)]
    out = [("prism", [scaled(plate, 1.0, 0), scaled(plate, 1.0, base - 0.8), [(x - math.copysign(0.8, x), y - math.copysign(0.8, y), base) for x, y in plate]])]
    if kind == BAR:
        m, n, e = 4, 3, 1.4
        a, b = (wide - 2 * e) / m, (deep - 2 * e) / n
        for i in range(m):
            for j in range(n):
                cx, cy = -wide / 2 + e + a * (i + 0.5), -deep / 2 + e + b * (j + 0.5)
                half, tall, q = (a / 2 - 0.5, b / 2 - 0.5), H - base, min(H - base, 0.3 * min(a, b))
                cell = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
                out.append(("prism", [[(cx + sx * half[0], cy + sy * half[1], base - 0.2) for sx, sy in cell], [(cx + sx * (half[0] - q), cy + sy * (half[1] - q), base + tall) for sx, sy in cell]]))
        return out
    e, w = 2.0, max(0.05 * S, 1.8)                   # 文字の板。まわりに縁
    rim = lambda d: [("line", (-wide / 2 + d, -deep / 2 + d)), ("line", (wide / 2 - d, -deep / 2 + d)), ("line", (wide / 2 - d, deep / 2 - d)), ("line", (-wide / 2 + d, deep / 2 - d))]
    out.append(("flat", rim(e), base - 0.2, 0.7 * (H - base) + 0.2, [rim(e + w)]))
    out.append(("text", text, wide - 2 * (e + w) - 3, deep - 2 * (e + w) - 3, base - 0.2, H - base + 0.2))
    return out


def span(kind, S):
    """1粒が占める幅と奥行き"""
    return (1.5 * S, S) if kind in (BAR, WORD) else (S, S)


# ---------------------------------------------------------------- 立体・体積・下絵
def cast(rings):
    """平らな面だけの立体。輪の点の数が1つなら、とがった先"""
    def go(way):
        faces = [list(reversed(rings[0]))]
        for i, (a, b) in enumerate(zip(rings, rings[1:])):
            n = len(a)
            for j in range(n):
                k = (j + 1) % n
                if len(b) == 1:
                    faces.append([a[j], a[k], b[0]])
                elif way(i):
                    faces += [[a[j], a[k], b[j]], [b[j], a[k], b[k]]]
                else:
                    faces.append([a[j], a[k], b[k], b[j]])
        if len(rings[-1]) > 1:
            faces.append(list(rings[-1]))
        made = []
        for face in faces:
            points = [vec(*p) for p in face]
            made.append(Part.Face(Part.makePolygon(points + points[:1])))
        shell = Part.makeShell(made)
        shell.sewShape()
        if shell.ShapeType != "Shell":
            shell = Part.makeShell(shell.Faces)
        out = Part.makeSolid(shell)
        if out.Volume < 0:
            out.reverse()
        return out
    return go


def volume(part):
    """部品の体積の見積もり"""
    def flat(ring):
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2
    if part[0] in ("soft", "facet", "prism"):
        total = 0.0
        for a, b in zip(part[1], part[1][1:]):
            p, q = flat(a), flat(b) if len(b) > 2 else 0.0
            total += (b[0][2] - a[0][2]) * (p + q + math.sqrt(p * q)) / 3
        return total
    if part[0] == "flat":
        return (Charm.area(part[1]) - sum(Charm.area(h) for h in (part[4] if len(part) > 4 else []))) * part[3]
    if part[0] == "dome":
        _n, _x, _y, _z, r, h = part
        return math.pi * h * (3 * r * r + h * h) / 6
    return 0.35 * part[2] * part[3] * part[5]


def weight(kind, S, H, text):
    """1粒の重さ（g）の目安。重なった所の分だけ、少なめに見る"""
    parts = piece(kind, S, H, text)
    if kind == ROSE:                                 # 花びらの段は、下の段の中を通っている
        total, low = 0.0, 0.0
        for part in parts:
            rings = part[1]
            total += volume(("soft", [[(x, y, max(z, low)) for x, y, z in r] for r in rings]))          # 下の段より上の分だけ
            low = rings[-1][0][2]
    elif kind == GIFT:
        total = volume(parts[0]) * 1.06 + sum(volume(q) for q in parts[2:])
    else:
        total = sum(volume(q) for q in parts)
    return total / 1000 * DENSITY


def solid(part, plain=False):
    """部品の立体。plain なら、なめらかな面のかわりに、細かい平らな面で作る"""
    kind = part[0]
    if kind == "soft" and plain:
        return cast([ring[::2] for ring in part[1]])(lambda i: True)
    if kind == "soft":
        return Kit.skin([[vec(*p) for p in ring] for ring in part[1]], volume(part))
    if kind == "facet":
        return cast(part[1])(lambda i: i >= part[2])
    if kind == "prism":
        return cast(part[1])(lambda i: False)
    if kind == "flat":
        return Charm.flat(part[1], part[4] if len(part) > 4 else [], part[3] + 0.3, part[2] - 0.3)
    _n, x, y, z, r, h = part                         # 丸い粒。底を少し埋めて、土台とつなぐ
    c = math.sqrt(0.5)
    R = (r * r + h * h) / (2 * h)
    a = math.asin(min(r / R, 1.0)) / 2 if h <= r else (math.pi - math.asin(min(r / R, 1.0))) / 2
    mid = (R * math.sin(a), h - R + R * math.cos(a))
    edges = [Part.makeLine(vec(0, 0, -0.4), vec(r, 0, -0.4)), Part.makeLine(vec(r, 0, -0.4), vec(r, 0, 0)), Part.Arc(vec(r, 0, 0), vec(mid[0], 0, mid[1]), vec(0, 0, h)).toShape(), Part.makeLine(vec(0, 0, h), vec(0, 0, -0.4))]
    made = Part.Face(Part.Wire(edges)).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)
    made.rotate(vec(0, 0, 0), vec(0, 0, 1), 45 * c)
    made.translate(vec(x, y, z))
    return made


def unite(solids, name):
    """立体を1つにまとめる。(形, うまくいったか)。うまくいかないときは、重ねただけの形"""
    solids = [q for q in solids if q is not None]
    if len(solids) == 1:
        return solids[0], sound(solids[0])
    for n, way in enumerate((lambda: (Kit.join(solids[0], solids[1:]), 0), lambda: weld(solids[0], solids[1:], None, 40.0, 0.01))):
        try:
            made, lost = way()
            if not lost and sound(made) and len(made.Solids) == 1:
                return made, True
            Kit.retried.append((name, f"まとめ方{n + 1}: つなげない部品 {lost}・立体 {len(made.Solids)}・正しい形 {made.isValid()}"))
        except Exception as e:
            Kit.retried.append((name, f"まとめ方{n + 1}: {e}"))
    Kit.retried.append((name, "部品: " + "、".join(f"{'○' if sound(q) else '×'}{q.Volume:.0f}" for q in solids)))
    return Part.makeCompound(solids), False


def make_piece(kind, S, H, text=""):
    """1粒の立体。なめらかな面でまとめられないときは、細かい平らな面で作り直す"""
    spare = None
    for plain in (False, True):
        try:
            made = []
            for part in piece(kind, S, H, text):
                if part[0] == "text":
                    for letter in Kit.text_solids(part[1], part[2], part[3], part[5]):
                        letter.translate(vec(0, 0, part[4]))
                        made.append(letter)
                else:
                    made.append(solid(part, plain))
            shape, good = unite(made, f"チョコ{kind}{'（平らな面）' if plain else ''}")
            if good:
                return shape
            spare = spare or shape
        except Exception as e:
            Kit.retried.append((f"チョコ{kind}", str(e)))
    if spare is None:
        raise ValueError(t("形を作れませんでした。大きさか高さを少し変えてみてください。", "The shape could not be created. Try slightly different dimensions."))
    return spare                                     # 部品が重なったままでも、スライサーは1つの形として読める


def layout(v):
    """[(デザイン, x, y, 色), ...] と、全体の幅・奥行き"""
    kinds = [v["kind"]] * v["count"] if v["mix"] < 0 else list(MIXES[v["mix"]])
    n = len(kinds)
    cols = {1: 1, 2: 2, 4: 2, 6: 3, 9: 3, 12: 4}.get(n, int(math.ceil(math.sqrt(n))))
    rows = int(math.ceil(n / cols))
    a = max(span(k, v["size"])[0] for k in kinds) + v["gap"]
    b = max(span(k, v["size"])[1] for k in kinds) + v["gap"]
    out = []
    for i, k in enumerate(kinds):
        tint = v["color"] if v["color"] != VARIOUS else SUITED[k] if v["mix"] >= 0 else (i * 2 + i // cols) % 5
        out.append((k, (i % cols - (cols - 1) / 2) * a, ((rows - 1) / 2 - i // cols) * b, tint))
    return out, cols * a - v["gap"], rows * b - v["gap"]


WALL, FLOOR, OVER = 2.0, 2.0, 6.0                    # 原型の箱の壁・底の厚みと、チョコの上に残すシリコーンの厚み


def build(v, step=None):
    spots, wide, deep = layout(v)
    done, made = {}, []
    for k, _x, _y, _tint in spots:
        if k not in done:
            done[k] = make_piece(k, v["size"], v["high"], v["text"])
            if step:
                step(5 + 70 * len(done) / len({s[0] for s in spots}))
    if v["use"] == REAL:
        names = kind_names()
        for i, (k, x, y, tint) in enumerate(spots):
            one = done[k].copy()
            one.translate(vec(x, y, 0))
            made.append((f"Chocolate{i + 1}", names[k], one, COLORS[tint]))
        return made
    side = v["gap"]
    a, b = wide + 2 * side, deep + 2 * side
    tray = Kit.slab(-a / 2 - WALL, -b / 2 - WALL, a + 2 * WALL, b + 2 * WALL, FLOOR + v["high"] + OVER, 4.0)
    tray = Kit.carve(tray, [Kit.slab(-a / 2, -b / 2, a, b, v["high"] + OVER + 1, 2.5).translated(vec(0, 0, FLOOR))])
    lumps = []
    for k, x, y, _tint in spots:
        one = done[k].copy()
        one.translate(vec(x, y, FLOOR - 0.2))         # 底を少し埋めて、箱とつなぐ
        lumps.append(one)
    return [("ChocolateMaster", t("チョコ型の原型", "Chocolate mold master"), unite([tray] + lumps, "チョコの原型")[0], TRAY)]


def kind_names():
    return [t("ふっくらハート", "Puffy heart"), t("ねこ", "Cat"), t("くま", "Bear"), t("肉球", "Paw"), t("宝石カット", "Gem cut"), t("ハートの宝石カット", "Faceted heart"), t("歯車", "Gear"), t("星のカット", "Faceted star"),
            t("バラ", "Rose"), t("うずまきドーム", "Swirl dome"), t("菊の花", "Chrysanthemum"), t("リボンの箱", "Gift box"), t("板チョコ", "Chocolate bar"), t("文字の板チョコ", "Message bar")]


class ChocolateDialog(Kit.KitDialog):
    PICTURE = (400, 360)

    def __init__(self, parent=None):
        super(ChocolateDialog, self).__init__(t("チョコレート作成", "Chocolates"), parent)
        groups = [t("かわいい", "Cute")] * 4 + [t("かっこいい", "Cool")] * 4 + [t("上品", "Elegant")] * 4 + [t("板", "Bar")] * 2
        self.combo_mix = self.combo(t("中身:", "Contents:"), [t("同じデザインを並べる", "One design, repeated"), t("かわいい4種の詰め合わせ", "Assortment: 4 cute designs"), t("かっこいい4種の詰め合わせ", "Assortment: 4 cool designs"), t("上品な4種の詰め合わせ", "Assortment: 4 elegant designs"), t("9種の詰め合わせ", "Assortment: 9 designs")], 4)
        self.combo_kind = self.combo(t("デザイン:", "Design:"), [f"{g}: {n}" for g, n in zip(groups, kind_names())])
        self.combo_count = self.combo(t("数:", "Count:"), ["1", "2", "4", "6", "9", "12"], 3)
        self.line_text = self.line(t("板チョコの文字:", "Text on the bar:"), t("例: ありがとう", "e.g. Thank you"), t("ありがとう", "LOVE"), 14)
        self.combo_use = self.combo(t("作り方:", "Made by:"), [t("チョコレート用の3Dプリンターで作る", "Chocolate 3D printer"), t("シリコーン型の原型を、ふつうの3Dプリンターで作る", "Master for a silicone mold (regular 3D printer)")])
        self.spin_size = self.spin(t("1粒の大きさ:", "Size of each piece:"), 32, 20, 70, 1)
        self.spin_high = self.spin(t("高さ:", "Height:"), 13, 7, 30, 0.5)
        self.spin_gap = self.spin(t("粒の間:", "Spacing:"), 8, 4, 25, 1)
        self.combo_color = self.combo(t("見本の色:", "Preview color:"), [t("ミルク", "Milk"), t("ビター", "Dark"), t("ホワイト", "White"), t("いちご", "Strawberry"), t("抹茶", "Matcha"), t("いろいろ", "Various")], VARIOUS)
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.start()

    def pick_kind(self, *_args):
        if self.combo_kind.currentIndex() in (BAR, WORD):                 # 板チョコは、大きく薄く1枚から
            self.combo_count.setCurrentIndex(0)
            self.spin_size.setValue(50)
            self.spin_high.setValue(9)

    def values(self):
        return {"mix": self.combo_mix.currentIndex() - 1, "kind": self.combo_kind.currentIndex(), "count": int(self.combo_count.currentText()), "text": self.line_text.text().strip(), "use": self.combo_use.currentIndex(),
                "size": self.spin_size.value(), "high": self.spin_high.value(), "gap": self.spin_gap.value(), "color": self.combo_color.currentIndex()}

    def status(self):
        v = self.values()
        one = v["mix"] < 0
        self.combo_kind.setEnabled(one)
        self.combo_count.setEnabled(one)
        self.line_text.setEnabled(one and v["kind"] == WORD)
        self.combo_color.setEnabled(v["use"] == REAL)
        spots, wide, deep = layout(v)
        each = {k: weight(k, v["size"], v["high"], v["text"]) for k in {s[0] for s in spots}}
        grams = sum(each[s[0]] for s in spots)
        lines, notes, good = [], [], True
        if v["use"] == REAL:
            lines.append("<b>" + t(f"{len(spots)} 粒・全体 {wide:.0f} × {deep:.0f} mm", f"{len(spots)} pieces, {wide:.0f} x {deep:.0f} mm in all") + "</b>")
            lines.append(t(f"中まで詰めると、全部で約 {grams:.0f} g・約 {grams * KCAL / 10:.0f}0 kcal です。", f"If solid: about {grams:.0f} g and {grams * KCAL / 10:.0f}0 kcal in all."))
            lines.append(t("底が平らで、支えなしで作れる形です。", "Flat-bottomed shapes that need no supports."))
            if grams > 60:
                notes.append(t("1回に出せる量は、60 g ほどの機種が多くあります。足りないときは、数を減らすか、中の詰め具合（インフィル）を下げてください。", "Many machines hold about 60 g at a time. If that is not enough, make fewer pieces or lower the infill."))
            if v["size"] < 26:
                notes.append(t("ノズルは 0.8～1 mm と太めです。小さい粒では、目やひげなどの細かい所がつぶれやすくなります。", "Chocolate nozzles are wide (0.8 to 1 mm), so fine details such as eyes and whiskers may blur on small pieces."))
            notes.append(t("機械の作れる広さを確かめてください。温度やテンパリングは、機械とチョコレートの説明書に従ってください。", "Check the build area of your machine. Follow the instructions for the machine and the chocolate for temperature and tempering."))
        else:
            a, b = wide + 2 * v["gap"], deep + 2 * v["gap"]
            pour = (a * b * (v["high"] + OVER) - grams / DENSITY * 1000) / 1000
            lines.append("<b>" + t(f"原型の箱 {a + 2 * WALL:.0f} × {b + 2 * WALL:.0f} × {FLOOR + v['high'] + OVER:.0f} mm", f"Master box: {a + 2 * WALL:.0f} x {b + 2 * WALL:.0f} x {FLOOR + v['high'] + OVER:.0f} mm") + "</b>")
            lines.append(t(f"流し込むシリコーンは約 {pour:.0f} mL、できた型に入るチョコレートは約 {grams:.0f} g です。", f"Pour about {pour:.0f} mL of silicone. The finished mold holds about {grams:.0f} g of chocolate."))
            lines.append(t("手順: 原型を印刷 → 食品用シリコーンを流す → 固まったら外す → できた型にチョコレートを流す", "Steps: print the master, pour in food-grade silicone, remove it once cured, then pour chocolate into the silicone mold."))
            notes.append("<b>" + t("印刷した原型に、チョコレートを直接入れないでください。型には、食品に使えると書かれたシリコーンだけを使い、説明書のとおりに固めて洗ってください。", "Do not put chocolate directly into the printed master. Use only silicone labeled as food-grade, then cure and wash it as instructed.") + "</b>")
            notes.append(t("チョコレートの表面は、原型の表面の写しになります。積み重ねの線を紙やすりで消すと、つやが出ます。", "The chocolate copies the surface of the master. Sand away the layer lines for a glossy finish."))
        if one and v["kind"] == WORD and not v["text"]:
            notes.append(t("板チョコの文字を入れてください。", "Enter the text for the bar."))
            good = False
        notes.append(t("贈る相手の食物アレルギー（乳・大豆・ナッツなど）を確かめてください。犬や猫には食べさせないでください。", "Check for food allergies (milk, soy, nuts and so on) before giving them. Never feed chocolate to dogs or cats."))
        return lines, notes, good

    def paint(self, painter, width, height):
        """上から見た絵。高い所ほど明るくする"""
        v = self.values()
        spots, wide, deep = layout(v)
        edge = v["gap"] + WALL if v["use"] == MASTER else 3
        place, k = Kit.fit([(-wide / 2 - edge, -deep / 2 - edge), (wide / 2 + edge, deep / 2 + edge)], width, height, 8)
        if v["use"] == MASTER:
            Kit.polygon(painter, place, Kit.box(-wide / 2 - edge, -deep / 2 - edge, wide / 2 + edge, deep / 2 + edge), (205, 210, 218))
            Kit.polygon(painter, place, Kit.box(-wide / 2 - v["gap"], -deep / 2 - v["gap"], wide / 2 + v["gap"], deep / 2 + v["gap"]), (232, 235, 240))
        done = {s[0]: piece(s[0], v["size"], v["high"], v["text"]) for s in spots}
        H = v["high"]
        for kind, x, y, tint in spots:
            base = COLORS[tint] if v["use"] == REAL else TRAY

            def shade(z):
                f = 0.78 + 0.42 * max(0.0, min(1.0, z / H))
                return tuple(int(max(0, min(255, 255 * c * f + 22 * (f - 0.78)))) for c in base)
            line = tuple(int(150 * c) for c in base)
            for part in done[kind]:
                if part[0] in ("soft", "facet", "prism"):
                    rings = part[1]
                    for i, ring in enumerate(rings):
                        if len(ring) > 2 and (part[0] != "soft" or i % 2 == 0 or i == len(rings) - 1):
                            Kit.polygon(painter, place, [(x + p[0], y + p[1]) for p in ring], shade(ring[0][2]), line if i == 0 or part[0] != "soft" else None)
                        if i and part[0] != "soft":
                            low = rings[i - 1]
                            for j, p in enumerate(low):
                                near = [ring[0]] if len(ring) == 1 else [ring[j], ring[j - 1]] if part[0] == "facet" and i > part[2] else [ring[j]]
                                for q in near:
                                    Kit.polyline(painter, place, [(x + p[0], y + p[1]), (x + q[0], y + q[1])], line)
                elif part[0] == "flat":
                    Kit.polygon(painter, place, [(x + p[0], y + p[1]) for p in Charm.points(part[1])], shade(part[2] + part[3]), line)
                    for hole in part[4] if len(part) > 4 else []:
                        Kit.polygon(painter, place, [(x + p[0], y + p[1]) for p in Charm.points(hole)], shade(part[2]), line)
                elif part[0] == "dome":
                    Kit.polygon(painter, place, Kit.circle(x + part[1], y + part[2], part[4]), shade(part[3] + part[5]), line)
                else:
                    Kit.words(painter, place, k, x, y, part[2], part[3], part[1], (255, 250, 235) if sum(base) < 1.5 else line)


class Tool_MakeChocolate:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "chocolate.png"), "MenuText": "チョコレート作成",
                "ToolTip": "ハート、ねこ、宝石カット、バラ、板チョコなど14種類のチョコレートを作ります。チョコレート用の3Dプリンターで作る形と、シリコーン型の原型を選べます"}

    def Activated(self):
        dlg = ChocolateDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("チョコレート作成", "Chocolates"), "Chocolate", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeChocolate", Tool_MakeChocolate())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/NoodleFlow.py
"""製麺機のアニメーションの絵: 筒の中でへっていく生地と、口金から出て、どんぶりにたまる麺

図面には何も作らず、3D の画面にだけ絵を重ねる。麺の長さは、へった生地の体積から求める。
たまった麺の形は、始めに全部計算しておき、出てきた所までを見せる。だから、本数が多くてもなめらかに動く。
"""
import math

STEP = 2.5                                           # たまった麺を区切る間隔（mm）
HANG = 18                                            # 落ちている途中の麺を区切る数
CLAYS = ((0.95, 0.35, 0.38), (0.98, 0.72, 0.22), (0.36, 0.74, 0.42), (0.28, 0.60, 0.92), (0.72, 0.46, 0.86), (0.98, 0.58, 0.74))
FOODS = ((0.98, 0.86, 0.48), (0.99, 0.97, 0.90), (0.62, 0.53, 0.45))


def bowl_size(p):
    """どんぶりの半径。台の足の間に入る大きさ"""
    return min(p["leg"] * math.sqrt(2) - 6.5 - 1.5, 1.2 * p["R"] + 14)


def bowl_floor(r, R):
    """どんぶりの内側の高さ（中央からの距離 r）"""
    k = min(r / R, 1.0)
    return 3.0 + 19.0 * k ** 3


def pile(p, n):
    """たまった麺 n 本の、中心の線。落ちた順に下から上へ積む。[[(x, y, z), ...], ...]"""
    R = bowl_size(p) * 0.80
    tall = min(1.7 * p["volume"] / (math.pi * R * R), 32.0)                  # すき間もふくめた、山の高さ。口金に届かないようにする
    thick = max(abs(q[1]) for q in p["shape"])
    out = []
    for i, (x0, y0) in enumerate(p["holes"]):
        line, u, a, b = [], 0.0, 2.399 * i, 1.7 * i
        big, small = R * (0.40 + 0.10 * math.sin(1.3 * i)), R * (0.44 + 0.10 * math.cos(2.1 * i))
        while len(line) < n:                         # くるくる回る輪の中心が、どんぶりの中をゆっくり動く
            f = len(line) / max(n - 1, 1)
            x = 0.22 * x0 + big * math.cos(a) + small * math.cos(b)
            y = 0.22 * y0 + big * math.sin(a) + small * math.sin(b)
            r = math.hypot(x, y)
            if r > R:
                x, y, r = x * R / r, y * R / r, R
            z = bowl_floor(r, R / 0.80) + thick + tall * f * (1.25 - 0.75 * (r / R) ** 2) + 0.8 * math.sin(0.22 * u + i)
            line.append((x, y, z))
            a += 0.16 * STEP / big
            b += 0.92 * STEP / small * (1 if i % 3 else -1)
            u += 1
        out.append(line)
    return out


def unit(d):
    size = math.sqrt(sum(c * c for c in d)) or 1.0
    return tuple(c / size for c in d)


def flat_side(q, r):
    """線の向き q→r に直角で、水平な向き"""
    return unit((q[1] - r[1], r[0] - q[0], 0.0))


def tube(line, shape, sides):
    """中心の線に沿って、断面を並べた点。1行が1つの断面（始めの点で閉じる）。sides = 断面の横の向き"""
    rows = []
    for i, q in enumerate(line):
        a, b = line[max(i - 1, 0)], line[min(i + 1, len(line) - 1)]
        d = unit(tuple(y - x for x, y in zip(a, b)))
        k = sum(x * y for x, y in zip(sides[i], d))
        side = unit(tuple(x - k * y for x, y in zip(sides[i], d)))
        up = (d[1] * side[2] - d[2] * side[1], d[2] * side[0] - d[0] * side[2], d[0] * side[1] - d[1] * side[0])
        rows += [tuple(q[n] + side[n] * x + up[n] * y for n in range(3)) for x, y in shape + shape[:1]]
    return rows


def hanging(hole, goal, side, top, done, flow):
    """口金から落ちている麺の中心の線と、断面の横の向き。done = 出てきた長さ。goal = どんぶりに着く所"""
    x0, y0 = hole
    tall = top - goal[2]
    reach = min(done / tall, 1.0)                    # まだ着いていないときは、途中まで
    if side[0] < 0:
        side = tuple(-c for c in side)
    line, sides = [], []
    for k in range(HANG):
        f = reach * k / (HANG - 1)
        m = f ** 2.2
        sway = 0.8 * math.sin(flow + 5 * f) * math.sin(math.pi * f) * f
        line.append((x0 + (goal[0] - x0) * m + sway, y0 + (goal[1] - y0) * m + 0.6 * sway, top - tall * f))
        sides.append(unit((1 + (side[0] - 1) * m, side[1] * m, 0.0)))
    return line, sides


def outline(shape, most=8):
    """絵のための、点の少ない断面"""
    return shape if len(shape) <= 12 else shape[::max(1, len(shape) // most)]


class Scene:
    """3D の画面に重ねる絵"""
    def __init__(self, view, p, top, color):
        from pivy import coin
        self.coin, self.p, self.top = coin, p, top
        self.shape = outline([tuple(q) for q in p["shape"]], 8 if len(p["holes"]) < 50 else 5)
        self.rows = len(self.shape) + 1
        self.count = max(4, int(math.ceil(p["length"] / STEP)) + 1)
        self.lines = pile(p, self.count)
        self.root = coin.SoSeparator()
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        hint = coin.SoShapeHints()
        hint.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE         # 面の両側に光を当てる
        hint.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE
        hint.creaseAngle = 1.0
        for node in (pick, hint):
            self.root.addChild(node)
        R = bowl_size(p)
        wall = [(0.0, 1.5), (0.45 * R, 1.6)] + [(R * k / 12, bowl_floor(R * k / 12, R)) for k in range(6, 13)]
        skin = [(R + 1.6, 22.0), (0.80 * R, 9.0), (0.52 * R, 2.6), (0.50 * R, 0.0)]
        self._mesh([(r * math.cos(math.pi * j / 24), r * math.sin(math.pi * j / 24), z) for r, z in wall + skin for j in range(49)], 49, len(wall + skin), (0.90, 0.36, 0.32))
        r = p["bore"] / 2 - 0.3
        self.dough = self._mesh([(0.0, 0.0, 0.0)] * (4 * 49), 49, 4, (1, 1, 1))
        self.dough_r = r
        self.piles, self.falls = [], []
        self.sides = [[flat_side(a[max(i - 1, 0)], a[min(i + 1, len(a) - 1)]) for i in range(len(a))] for a in self.lines]
        for line, sides in zip(self.lines, self.sides):
            self.piles.append(self._mesh(tube(line, self.shape, sides), self.rows, 0, (1, 1, 1)))
            self.falls.append(self._mesh([(0.0, 0.0, 0.0)] * (HANG * self.rows), self.rows, 0, (1, 1, 1)))
        self.paint(color)
        self.scene = view.getSceneGraph()
        self.scene.addChild(self.root)

    def _mesh(self, points, across, along, color):
        """格子の面。(点, 面, 色, 見せるか)。along = 0 なら、始めは見せない"""
        coin = self.coin
        keep, tone, spots, mesh = coin.SoSeparator(), coin.SoMaterial(), coin.SoCoordinate3(), coin.SoQuadMesh()
        tone.diffuseColor = color
        tone.specularColor = (0.25, 0.25, 0.25)
        tone.shininess = 0.4
        spots.point.setValues(0, len(points), points)
        mesh.verticesPerRow = across
        mesh.verticesPerColumn = max(along, 2)
        shown = coin.SoSwitch()
        shown.whichChild = coin.SO_SWITCH_ALL if along else coin.SO_SWITCH_NONE
        for node in (tone, spots, mesh):
            keep.addChild(node)
        shown.addChild(keep)
        self.root.addChild(shown)
        return spots, mesh, tone, shown

    def paint(self, color):
        for i, (one, two) in enumerate(zip(self.piles, self.falls)):
            tone = CLAYS[i % len(CLAYS)] if color == 0 else FOODS[color - 1]
            one[2].diffuseColor = tone
            two[2].diffuseColor = tone
        self.dough[2].diffuseColor = (0.93, 0.66, 0.70) if color == 0 else FOODS[color - 1]

    def show(self, now):
        p = self.p
        low, high = p["zd"], p["zd"] + max(p["dough"] * (1 - now), 0.05)
        ring = [(math.cos(math.pi * j / 24), math.sin(math.pi * j / 24)) for j in range(49)]
        points = [(x * r, y * r, z) for r, z in ((0.0, low), (self.dough_r, low), (self.dough_r, high), (0.0, high)) for x, y in ring]
        self.dough[0].point.setValues(0, len(points), points)
        done = p["length"] * now
        all_, none = self.coin.SO_SWITCH_ALL, self.coin.SO_SWITCH_NONE
        for hole, line, sides, heap, fall in zip(p["holes"], self.lines, self.sides, self.piles, self.falls):
            # 出てきた長さ = 落ちている分 + たまった分
            landed = max(0.0, done - (self.top - line[0][2])) / STEP
            k = min(int(landed), len(line) - 2)
            f = min(landed - k, 1.0)
            goal = tuple(a + (b - a) * f for a, b in zip(line[k], line[k + 1]))
            heap[1].verticesPerColumn = k + 2
            heap[3].whichChild = all_ if landed > 0 else none
            fall[3].whichChild = all_ if done >= 0.3 else none
            if done < 0.3:
                continue
            way, turn = hanging(hole, goal, sides[k], self.top, done, 9.0 * now)
            points = tube(way, self.shape, turn)
            fall[0].point.setValues(0, len(points), points)
            fall[1].verticesPerColumn = HANG

    def close(self):
        try:
            self.scene.removeChild(self.root)
        except Exception:                            # 画面が先に閉じた
            pass

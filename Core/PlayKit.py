# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/PlayKit.py
"""公園の遊具と街灯に共通の部品: パイプの骨組み、基礎、まわりの安全領域、下絵の線

寸法と安全の数字は、国土交通省「都市公園における遊具の安全確保に関する指針（改訂第2版）」と、札幌市の造園工事標準図をもとにしている
"""
import math

import Part

import Core.MakeKit as Kit
import Core.RoadKit as Road
from Core.MakeKit import t, vec

PAINTS = ((0.90, 0.26, 0.20), (0.97, 0.76, 0.14), (0.18, 0.48, 0.80), (0.28, 0.62, 0.34), (0.95, 0.52, 0.16), (0.76, 0.78, 0.81))
WOOD, RUBBER, SAND, MAT, CHAIN = (0.72, 0.52, 0.32), (0.16, 0.16, 0.18), (0.88, 0.78, 0.58), (0.84, 0.76, 0.60), (0.70, 0.72, 0.76)
GROUND = (150, 128, 96)


def paint_combo(dlg, label, now=0):
    return dlg.combo(label, [t("赤", "Red"), t("黄色", "Yellow"), t("青", "Blue"), t("緑", "Green"), t("オレンジ", "Orange"), t("めっき（塗らない）", "Galvanized (unpainted)")], now)


def pipe(a, b, d):
    """2点を結ぶパイプ（中は詰めて作る）"""
    way = vec(*b) - vec(*a)
    return Part.makeCylinder(d / 2, way.Length, vec(*a), way)


def ball(p, d):
    return Part.makeSphere(d / 2, vec(*p))


def arc_pipe(R, d, a0, a1):
    """x-z の面の中の、弓形のパイプ。角度は水平から上へ"""
    p = math.radians(a0)
    spot, way = vec(R * math.cos(p), 0, R * math.sin(p)), vec(-math.sin(p), 0, math.cos(p))
    made = Part.Face(Part.Wire([Part.makeCircle(d / 2, spot, way)])).revolve(vec(0, 0, 0), vec(0, -1, 0), a1 - a0)
    if made.Volume < 0:
        made.reverse()
    return made


def many(shapes):
    return Part.makeCompound([s for s in shapes if s is not None])


def near(fall):
    """遊具のまわりに空けておく広さ（mm）。落ちる高さが 60 cm までなら 1.5 m、それより高ければ 1.8 m"""
    return 1500.0 if fall <= 600 else 1800.0


def footings(posts, deep=500.0, wide=400.0):
    """柱の根元のコンクリート。posts = [(x, y, 太さ), ...]。ななめの柱は、4つ目にその形を付ける。柱は地面の下 deep - 100 まで入る"""
    out = []
    for x, y, d, *own in posts:
        block = Part.makeBox(wide, wide, deep, vec(x - wide / 2, y - wide / 2, -deep - 50))
        out.append(Kit.carve(block, own or [Part.makeCylinder(d / 2, deep, vec(x, y, -deep + 50))]))
    return many(out)


DEEP = -450.0                                        # 柱の下の端の高さ


def ground(rows, v, posts, size, fall, wide=400.0):
    """基礎と、安全領域の広さを示す薄い板を足す。size = (x0, x1, y0, y1)"""
    if v["foot"] and posts:
        rows.append(("Play_Base", t("基礎コンクリート", "Concrete footings"), footings(posts, 500.0, wide), Road.DARK))
    if v["zone"]:
        n = near(fall)
        x0, x1, y0, y1 = size
        rows.append(("Play_Zone", t("安全領域（物を置かない広さ）", "Safety zone (keep clear)"), Part.makeBox(x1 - x0 + 2 * n, y1 - y0 + 2 * n, 20, vec(x0 - n, y0 - n, -21)), MAT))
    return rows


def zone_line(size, fall):
    n = near(fall)
    w, h = [(a + 2 * n) / 1000 for a in (size[1] - size[0], size[3] - size[2])]
    return t(f"安全領域: まわりに {n / 1000:g} m ずつ。全体で {w:.1f} × {h:.1f} m の広さが要ります。", f"Safety zone: {n / 1000:g} m on every side, {w:.1f} x {h:.1f} m in total.")


def ribbon(path, low, high):
    """(x, z) の道に沿う帯の輪郭。道の左側（上）を + として、low から high までの厚み"""
    def _side(k):
        out = []
        for i, (x, z) in enumerate(path):
            (ax, az), (bx, bz) = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
            q = math.hypot(bx - ax, bz - az)
            out.append((x - (bz - az) / q * k, z + (bx - ax) / q * k))
        return out
    return _side(low) + _side(high)[::-1]


def wall(ring, y0, y1):
    """(x, z) の輪郭を、y0 から y1 まで伸ばした形"""
    made = Road.sheet(ring, y0).extrude(vec(0, y1 - y0, 0))
    if made.Volume < 0:
        made.reverse()
    return made


def tone(c):
    return tuple(int(255 * q) for q in c)


def stroke(a, b, d, color):
    """下絵の太い線"""
    q = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
    nx, nz = -(b[1] - a[1]) / q * d / 2, (b[0] - a[0]) / q * d / 2
    return [(a[0] + nx, a[1] + nz), (b[0] + nx, b[1] + nz), (b[0] - nx, b[1] - nz), (a[0] - nx, a[1] - nz)], color


def strokes(points, d, color):
    return [stroke(a, b, d, color) for a, b in zip(points, points[1:])]


class PlayDialog(Kit.KitDialog):
    """遊具の画面。size(v) = (広さ, 落ちる高さ)、sketch(v) = [(輪郭, 色), ...]、check(v) = (行, 注意, だめな理由) を、それぞれの道具で作る"""
    PICTURE = (440, 320)
    PLAY = True

    def tail(self, now=0, label=None):
        """どの道具にもある欄"""
        self.combo_paint = paint_combo(self, label or t("色:", "Color:"), now)
        self.chk_foot = self.check(t("基礎コンクリートも作る", "Also make the footings"), True)
        self.chk_zone = self.check(t("安全領域の広さを、地面に表示する", "Show the safety zone on the ground"))
        Road.unit_combo(self)
        self.start()

    def common(self):
        return {"paint": self.combo_paint.currentIndex(), "foot": self.chk_foot.isChecked(), "zone": self.chk_zone.isChecked(), "scale": Road.unit_of(self)}

    def refused(self, v):
        """作れないときの理由"""
        return ""

    def status(self):
        v = self.values()
        why = self.refused(v)
        if why:
            return [], [why], False
        size, fall = self.room(v)
        lines, notes = self.notes(v)
        if self.PLAY:
            lines.append(zone_line(size, fall))
            if fall > 3000:
                notes.append("<b>" + t("落ちる高さが 3 m を超えます。国の指針では、児童用でも 3 m まで、幼児用は 2 m までです。", "The fall height is over 3 m. Japanese guidelines allow up to 3 m for children and 2 m for preschoolers.") + "</b>")
            elif fall > 2000:
                notes.append(t("落ちる高さが 2 m を超えるので、幼児（3～6才）には向きません。", "With a fall height over 2 m, it is not suitable for preschoolers (ages 3 to 6)."))
            notes.append(t("下の地面は、砂やゴムチップなどのやわらかい物にしてください。コンクリートやアスファルトの上には置けません。", "Use a soft surface such as sand or rubber chips below. Never place it on concrete or asphalt."))
            notes.append(t("形を考えるための模型です。本物は、強さの計算と、遊具の安全基準（JPFA-SP-S）に合うことを、専門の会社に確かめてもらってください。", "This is a design model. Have a specialist check the strength and the playground safety standard before building a real one."))
        return lines, notes, True

    def paint(self, painter, width, height):
        v = self.values()
        if self.refused(v):
            return
        rows = self.sketch(v)
        every = [p for ring, _c in rows for p in ring]
        x0, x1 = min(p[0] for p in every), max(p[0] for p in every)
        z0, z1 = min(min(p[1] for p in every), -200), max(p[1] for p in every)
        place, k = Kit.fit([(x0 - 200, z0 - 50), (x1 + 200, z1 + 150)], width, height)
        for ring, color in rows:
            Kit.polygon(painter, place, ring, tone(color))
        Kit.polyline(painter, place, [(x0 - 200, 0), (x1 + 200, 0)], GROUND, 3)

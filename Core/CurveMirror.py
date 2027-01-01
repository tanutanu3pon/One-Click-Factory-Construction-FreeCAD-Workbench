# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/CurveMirror.py
"""道路のカーブミラー（道路反射鏡）の形。看板・標識を置く道具から使う。長さは mm

地面での柱の中心が原点で、鏡は -Y（見る人の側）を向く。見る人の右が +X。
"""
import math

import FreeCAD
import Part

from Core.Language import tr as _t
from Core.SignArt import box
from Core.TextShape import face_of

ORANGE, GLASS, STEEL, STONE = (0.96, 0.42, 0.05), (0.74, 0.85, 0.92), (0.96, 0.42, 0.05), (0.72, 0.72, 0.70)
RIM, DEEP, HOOD = 20.0, 45.0, 130.0                    # 枠の幅、枠の奥行き、フードの出
ARM, ROOM = 50.0, 90.0                                # 腕の太さ、柱と鏡の背中の間
BOARD = (180.0, 600.0)                                 # 注意板


def _v(x, y, z):
    return FreeCAD.Vector(x, y, z)


def _bar(a, b, thick):
    a, b = _v(*a), _v(*b)
    return Part.makeCylinder(thick / 2, (b - a).Length, a, b - a)


def sizes(spec):
    """(鏡の幅, 鏡の高さ, 枠も入れた幅の半分, 枠も入れた高さの半分)"""
    w, h = spec["face"]
    return w, h, w / 2 + RIM, h / 2 + RIM


def standard_height(spec):
    """決まった長さの柱を使ったときの、地面から鏡の下まで（m）"""
    return round((spec["length"] - spec["deep"] + 100 - 2 * sizes(spec)[3]) / 50) * 0.05


def head(spec):
    """鏡1面: {"rim": 枠と背中とフード, "glass": 鏡}。鏡のふちの高さが Z = 0、表は +Z、上が +Y"""
    w, h, half, tall = sizes(spec)
    big = spec["curve"]                                 # 鏡の曲がりの半径
    if w == h:
        r = w / 2
        rise = big - math.sqrt(big * big - r * r)
        front = 10.0
        body = Part.makeCylinder(half, DEEP + front, _v(0, 0, -DEEP)).cut(Part.makeCylinder(r, front + 1, _v(0, 0, 0)))
        mid = r * 0.5
        high = math.sqrt(big * big - mid * mid) - (big - rise)
        wire = Part.Wire([Part.makeLine(_v(0, 0, 0), _v(r, 0, 0)), Part.Arc(_v(r, 0, 0), _v(mid, 0, high), _v(0, 0, rise)).toShape(), Part.makeLine(_v(0, 0, rise), _v(0, 0, 0))])
        glass = Part.Face(wire).revolve(_v(0, 0, 0), _v(0, 0, 1), 360)
        arc = [math.radians(a) for a in range(20, 161, 5)]
        loop = [((half + 4) * math.cos(a), (half + 4) * math.sin(a)) for a in arc] + [((half + 0.5) * math.cos(a), (half + 0.5) * math.sin(a)) for a in reversed(arc)]
    else:
        far = math.hypot(w / 2, h / 2)
        low = math.sqrt(big * big - far * far)          # 角の所が Z = 0
        front = math.sqrt(big * big - (h / 2) ** 2) - low + 5
        outer = face_of(box(-half, -tall, 2 * half, 2 * tall, 50.0)).extrude(_v(0, 0, DEEP + front))
        outer.translate(_v(0, 0, -DEEP))
        pocket = face_of(box(-w / 2, -h / 2, w, h, 30.0))
        body = outer.cut(pocket.extrude(_v(0, 0, front + 1)))
        glass = pocket.extrude(_v(0, 0, big)).common(Part.makeSphere(big, _v(0, 0, -low)))
        a, b, foot = half + 4, half + 0.5, tall * 0.1
        loop = [(a, foot), (a, tall + 4), (-a, tall + 4), (-a, foot), (-b, foot), (-b, tall + 0.5), (b, tall + 0.5), (b, foot)]
    hood = face_of(loop).extrude(_v(0, 0, HOOD + 30))
    hood.translate(_v(0, 0, front - 30))
    return {"rim": Part.makeCompound([body, hood]), "glass": glass}


def settle(spec, v):
    """置く寸法をまとめる: {"z": 鏡の中心の高さ, "heads": [(x, y, 横へ向ける角度), ...], "post": 柱の折れ点, "deep": 基礎の深さ, "length": 柱の長さ}"""
    _w, _h, half, tall = sizes(spec)
    z = v["high"] * 1000 + tall
    on_post = v["mount"] == "pole"
    shift = -v["bend"] if on_post else 0.0              # 左へずらすのが +
    back = (spec["pole"] / 2 if on_post else 0.0) + ROOM
    if spec["count"] == 1:
        turn = v["yaw"]
        away = math.radians(abs(turn))
        heads = [(shift, -(back + DEEP * math.cos(away) + max(0.0, half * math.sin(away) - 40)), turn)]
    else:
        away = math.radians(v["open"] / 2)
        side = half * math.cos(away) + DEEP * math.sin(away) + 20
        heads = [(shift + s * side, -(back + DEEP), s * v["open"] / 2) for s in (-1, 1)]
    deep = v["deep"] if v["base"] else spec["deep"]
    foot, top = -(deep - 100), z + tall
    post = [(0.0, 0.0, foot), (0.0, 0.0, top)]
    if abs(shift) > 1:
        end = z - tall - 60                            # 折り曲げは、鏡の下で終える
        post = [(0.0, 0.0, foot), (0.0, 0.0, max(end - abs(shift) * 1.2, 100.0)), (shift, 0.0, max(end, 200.0)), (shift, 0.0, top)]
    length = sum(math.dist(a, b) for a, b in zip(post, post[1:]))
    return {"z": z, "heads": heads, "post": post, "deep": deep, "length": length, "wall": not on_post}


def pieces(spec, v):
    """[(名前, 形, 色), ...]。v = {"high"（m）, "mount", "bend", "yaw", "open", "tilt", "base", "wide", "deep"}"""
    plan, out = settle(spec, v), []
    one = head(spec)
    stand = FreeCAD.Rotation(_v(1, 0, 0), 90)
    rims, mirrors, arms = [], [], []
    z = plan["z"]
    for x, y, turn in plan["heads"]:
        spin = FreeCAD.Rotation(_v(0, 0, 1), turn).multiply(stand).multiply(FreeCAD.Rotation(_v(1, 0, 0), v["tilt"]))
        for key, into in (("rim", rims), ("glass", mirrors)):
            shape = one[key].copy()
            shape.Placement = FreeCAD.Placement(_v(x, y, z), spin)
            into.append(shape)
        a = math.radians(turn)                          # 鏡の背中の中心
        hold = (x - (DEEP - 5) * math.sin(a), y + (DEEP - 5) * math.cos(a), z + (DEEP - 5) * math.sin(math.radians(v["tilt"])))
        root = (plan["post"][-1][0], 0.0, hold[2]) if not plan["wall"] else (x, 0.0, hold[2])
        arms.append(_bar(root, hold, ARM))
        if plan["wall"]:
            arms.append(Part.makeBox(160, 8, 160, _v(x - 80, -8, hold[2] - 80)))
    out.append((_t("枠とフード", "Frame and hood"), Part.makeCompound(rims), ORANGE))
    out.append((_t("鏡", "Mirror"), Part.makeCompound(mirrors), GLASS))
    if not plan["wall"]:
        post, r = plan["post"], spec["pole"] / 2
        arms += [_bar(a, b, 2 * r) for a, b in zip(post, post[1:])] + [Part.makeSphere(r, _v(*p)) for p in post[1:]]
        if v["base"]:
            w = v["wide"]
            hole = Part.makeCylinder(r, plan["deep"], _v(0, 0, post[0][2]))
            out.append((_t("基礎のコンクリート", "Concrete foundation"), Part.makeBox(w, w, plan["deep"], _v(-w / 2, -w / 2, -plan["deep"])).cut(hole), STONE))
    out.append((_t("柱と金具", "Pole and brackets") if not plan["wall"] else _t("壁に付ける金具", "Wall brackets"), Part.makeCompound(arms), STEEL))
    return out


def board_place(spec, v):
    """注意板の左下の (x, y, z)。付ける高さがないときは None"""
    plan = settle(spec, v)
    if plan["wall"]:
        return None
    top = plan["post"][1][2] - 40 if len(plan["post"]) > 2 else plan["z"] - sizes(spec)[3] - 60
    return (-BOARD[0] / 2, -(spec["pole"] / 2 + 5), top - BOARD[1]) if top - BOARD[1] > 100 else None

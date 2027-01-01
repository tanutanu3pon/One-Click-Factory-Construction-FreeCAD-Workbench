# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SiteHouse.py
"""詰所・現場事務所・倉庫と、仮設トイレの一覧（FreeCAD には依存しない）。大きさは、レンタル品のよくある寸法"""
import math

from Core.SiteKit import (BLACK, BLUE, DARK, GLASS, GRAY, GREEN, IVORY, LAMP, ORANGE, PINK, RED, RUBBER, STEEL, WHITE, WOOD, YELLOW, ZINC, Item)

HOUSES, TOILETS = [], []
WALLS = {"白": WHITE, "アイボリー": IVORY, "グレー": (0.74, 0.76, 0.78), "青": (0.45, 0.62, 0.80), "緑": (0.55, 0.70, 0.58), "木目": (0.70, 0.54, 0.38)}
COLORS = ("colors", "壁の色", "Wall color", list(WALLS))
NAMES = ("name", "正面に書く名前（空でもよい）", "Name on the front (optional)")


# ---------------------------------------------------------------- 建物の部品
def _window(k, x, z, w, h, y, side=-1, bars=True):
    """引き違いの窓。side = -1 は正面、1 はうしろ"""
    d = 40
    y0 = y - d if side < 0 else y
    k.part("窓").box(x, y0 + 10, z, w, 20, h, GLASS)
    k.part("窓わく").frame(x - 30, z - 30, w + 60, h + 60, y0, 35, d, ZINC)
    k.box(x + w / 2 - 18, y0, z, 36, d, h, ZINC)


def _side_window(k, y, z, w, h, x, side):
    d = 40
    x0 = x if side > 0 else x - d
    k.part("窓").box(x0 + 10, y, z, 20, w, h, GLASS)
    k.part("窓わく")
    for a, b, c, e in ((y - 30, z - 30, w + 60, 35), (y - 30, z + h - 5, w + 60, 35), (y - 30, z, 35, h), (y + w - 5, z, 35, h), (y + w / 2 - 18, z, 36, h)):
        k.box(x0, a, b, d, c, e, ZINC)


def _door(k, x, z, w, h, y, color=GRAY, glass=True, side=-1):
    d = 45
    y0 = y - d if side < 0 else y
    k.part("ドア").box(x, y0, z, w, d - 10, h, color)
    if glass:
        k.part("窓").box(x + w * 0.2, y0 - (3 if side < 0 else -(d - 10)), z + h * 0.52, w * 0.6, 3, h * 0.36, GLASS)
    k.part("窓わく").frame(x - 40, z - 1, w + 80, h + 41, y0, 40, d, ZINC)
    k.part("取っ手").box(x + w - 110, y0 - (25 if side < 0 else -(d - 10)), z + h * 0.42, 70, 25, 25, DARK)


def _aircon(k, x, y, z=0.0):
    k.part("エアコンの室外機").box(x, y, z, 780, 280, 550, WHITE)
    k.rod((x + 280, y + 281, z + 275), (x + 280, y + 292, z + 275), 220, GRAY)
    k.box(x + 60, y + 20, z - 0.0, 60, 240, 1, DARK)


def _stairs(k, x, y, high, wide, way, landing=900):
    """外の階段。x = のぼりきる所、way = 1 なら右から左へのぼる"""
    n = max(3, round(high / 200))
    tread = 230.0
    k.part("外階段")
    k.box(x if way > 0 else x - landing, y - wide, high - 50, landing, wide, 50, STEEL)
    start = x + landing if way > 0 else x - landing
    for i in range(n - 1):
        z = high - high * (i + 1) / n
        a = start + way * tread * i
        k.box(min(a, a + way * tread), y - wide, z - 30, tread, wide, 30, STEEL)
    end = start + way * tread * (n - 1)
    for yy in (y - wide, y - 40):
        k.plate([(start, yy, high - 200), (end, yy, 0), (end + way * 1, yy, 200), (start, yy, high)], (0, 40, 0), DARK)
    k.part("手すり")
    for h in (550, 1100):
        for yy in (y - wide + 20,):
            k.rod((start, yy, high + h), (end, yy, high / n + h), 17, ZINC)
            k.rod((start, yy, high + h), (x if way > 0 else x, yy, high + h), 17, ZINC)
    far = x if way > 0 else x
    for h in (550, 1100):
        k.rod((far, y - wide + 20, high + h), (far, y - 20, high + h), 17, ZINC)
    for i in range(4):
        t = i / 3
        px, pz = start + (end - start) * t, high + (high / n - high) * t
        k.rod((px, y - wide + 20, pz), (px, y - wide + 20, pz + 1100), 17, ZINC)
    k.rod((far, y - wide + 20, 0), (far, y - wide + 20, high + 1100), 30, STEEL)
    k.rod((start, y - wide + 20, 0), (start, y - wide + 20, high), 30, STEEL)


def _desk(k, x, y, z, turn=1):
    k.part("机").box(x, y, z + 680, 1200, 700, 25, WOOD)
    for a, b in ((20, 20), (1140, 20), (20, 640), (1140, 640)):
        k.box(x + a, y + b, z, 40, 40, 680, GRAY)
    cy = y - 420 if turn > 0 else y + 720
    k.part("いす").box(x + 380, cy, z + 400, 440, 420, 60, BLUE)
    k.box(x + 380, cy - 20 if turn > 0 else cy + 390, z + 480, 440, 50, 380, BLUE)
    for a, b in ((390, 10), (780, 10), (390, 380), (780, 380)):
        k.box(x + a, cy + b, z, 25, 25, 400, DARK)


def _inside(k, w, d, z, wall):
    """机・いす・ロッカーを、部屋の大きさに合わせて並べる"""
    room = (w - 2 * wall, d - 2 * wall)
    cols = int((room[0] - 700) // 1300)
    rows = 2 if room[1] >= 4400 else 1
    for r in range(rows):
        for c in range(max(0, cols)):
            y = room[1] / 2 - 720 if r == 0 else -room[1] / 2 + 1350
            _desk(k, -w / 2 + wall + 120 + 1300 * c, y, z)
    if room[0] > 1500:
        k.part("ロッカー").box(w / 2 - wall - 480, d / 2 - wall - 420, z, 450, 400, 1790, GRAY)
    if room[0] > 3000:
        k.part("ホワイトボード").box(w / 2 - wall - 30, -500, z + 900, 20, min(1500, room[1] * 0.45), 900, WHITE)


def _shell(k, w, d, h, z, wall_color, wall=70, roof=True, seams=True):
    """床・壁・柱・屋根の箱。z = 床の下の高さ"""
    k.part("床").box(-w / 2, -d / 2, z, w, d, 140, DARK)
    k.part("壁")
    for x, y, a, b in ((-w / 2, -d / 2, w, wall), (-w / 2, d / 2 - wall, w, wall), (-w / 2, -d / 2 + wall, wall, d - 2 * wall), (w / 2 - wall, -d / 2 + wall, wall, d - 2 * wall)):
        k.box(x, y, z + 140, a, b, h - 260, wall_color)
    k.part("柱と枠")
    for sx in (-1, 1):
        for sy in (-1, 1):
            k.box(sx * w / 2 - (90 if sx > 0 else -0) - (0 if sx > 0 else 6), sy * d / 2 - (90 if sy > 0 else 0) - (0 if sy > 0 else 6), z + 140, 96, 96, h - 260, STEEL)
    if seams:
        n = max(2, round(w / 900))
        for i in range(1, n):
            for y in (-d / 2 - 4, d / 2):
                k.box(-w / 2 + w * i / n - 8, y, z + 140, 16, 4, h - 260, tuple(c * 0.86 for c in wall_color))
    if roof:
        k.part("屋根").box(-w / 2 - 20, -d / 2 - 20, z + h - 120, w + 40, d + 40, 120, STEEL)


def _name_board(k, text, w, y, z, door):
    """ドアの右上に、名前の板を付ける"""
    if text.strip():
        long = min(w * 0.42, 260.0 * max(2, len(text)))
        x = max(-w / 2 + 120, min(door + 1100, w / 2 - long - 120)) if w > 2400 else -long / 2
        k.part("名前の板").box(x, y - 50, z, long, 12, 260, WHITE)
        k.words(text, x + 25, z + 25, long - 50, 210, y - 51.5, BLACK)


def _unit(units=1, floors=1, single=False):
    """ユニットハウス。units = 奥行きの方向につなぐ数、floors = 階数"""
    def _work(k, w, d, h, v):
        color, one = WALLS[v["colors"]], h / floors
        for f in range(floors):
            z = one * f
            _shell(k, w, d, one, z, color, roof=f < floors - 1 or not v["open"])
            y = -d / 2
            door = -w / 2 + 200
            if w >= 2400 or not single:
                _door(k, door, z + 150, 800, 1850, y)
                rest = w - 1300
                n = max(1, int(rest // 1900))
                for i in range(n):
                    ww = min(1650, rest / n - 250)
                    _window(k, -w / 2 + 1200 + rest / n * i + (rest / n - ww) / 2 - 40, z + 1000, ww, 900, y)
            else:
                _door(k, -w / 2 + 160, z + 150, 750, 1850, y)
                if w - 1150 > 400:
                    _window(k, -w / 2 + 1060, z + 1000, w - 1250, 800, y)
            n = max(1, int(w // 2600))
            for i in range(n):
                _window(k, -w / 2 + w * (i + 0.5) / n - 600 if w > 1800 else -500, z + 1000, 1200 if w > 1800 else 1000, 900, d / 2, 1)
            for u in range(1, units):
                k.part("つなぎ目")
                yy = -d / 2 + d * u / units
                k.box(-w / 2 - 8, yy - 40, z + 140, 8, 80, one - 260, STEEL)
                k.box(w / 2, yy - 40, z + 140, 8, 80, one - 260, STEEL)
            for u in range(units):
                _side_window(k, -d / 2 + d * (u + 0.5) / units - 400, z + 1000, 800, 900, w / 2, 1) if d / units > 1700 and not single else None
            if v["inside"]:
                _inside(k, w, d, z + 140, 70)
            if v["aircon"]:
                _aircon(k, w / 2 - 900, d / 2 + 60, z if f == 0 else z + 200)
                if f:
                    k.part("室外機の台").box(w / 2 - 950, d / 2, z + 150, 880, 400, 50, STEEL)
        if floors > 1:
            _stairs(k, -w / 2 + 100, -d / 2 - 50, one + 140, 800, 1)
        k.part("階段の踏み台").box(-w / 2 + 200, -d / 2 - 350, 0, 800, 300, 90, GRAY) if floors == 1 else None
        k.part("基礎のブロック")
        _name_board(k, v["name"], w, -d / 2, h / floors - 420 if floors == 1 else h - 420, -w / 2 + 200)
    return _work


INSIDE = [("inside", "机・いす・ロッカーを入れる", "Desks, chairs and locker", False), ("open", "一番上の屋根を描かない（中が見える）", "Hide the top roof", False), ("aircon", "エアコンの室外機", "Air conditioner", True)]


def _house(ja, en, size, work, name="", extra=INSIDE, note=("", "")):
    HOUSES.append(Item("house", ja, en, size, work, False, [NAMES + (name,), COLORS] + list(extra), note))


for _ja, _en, _size, _name in (("ユニットハウス 1坪", "Unit house, 3.4 m²", (1850, 1850, 2603), "詰所"), ("ユニットハウス 2坪", "Unit house, 6.8 m²", (3650, 1850, 2603), "詰所"), ("ユニットハウス 3.2坪", "Unit house, 10.5 m²", (4550, 2300, 2603), "作業員詰所"),
                               ("ユニットハウス 3.8坪", "Unit house, 12.5 m²", (5450, 2300, 2603), "現場事務所"), ("ユニットハウス 5坪", "Unit house, 16.7 m²", (7250, 2300, 2603), "現場事務所")):
    _house(_ja, _en, _size, _unit(1, 1, True), _name)
for _n, _area in ((2, "8坪"), (3, "12坪"), (4, "16坪")):
    _house(f"ユニットハウス {_n}連棟（{_area}）", f"Unit house, {_n} joined", (5600, 2330 * _n, 2697), _unit(_n, 1), "現場事務所")
_house("ユニットハウス 2階建（3.2坪×2）", "Unit house, 2 floors, small", (4550, 2300, 5266), _unit(1, 2), "現場事務所")
_house("ユニットハウス 2階建（3.8坪×2）", "Unit house, 2 floors", (5450, 2300, 5266), _unit(1, 2), "現場事務所")
_house("ユニットハウス 2階建・2連棟（16坪）", "Unit house, 2 floors, 2 joined", (5600, 4660, 5394), _unit(2, 2), "現場事務所")
_house("ユニットハウス 2階建・3連棟（24坪）", "Unit house, 2 floors, 3 joined", (5600, 6990, 5394), _unit(3, 2), "現場事務所")


def _gable(floors):
    """切妻屋根のプレハブ（組み立てハウス）"""
    def _work(k, w, d, h, v):
        rise = d * 0.12
        body = h - rise
        one, color = body / floors, WALLS[v["colors"]]
        for f in range(floors):
            z = one * f
            _shell(k, w, d, one, z, color, 50, roof=f < floors - 1)
            n = max(2, round(w / 1800))
            for i in range(n):
                x = -w / 2 + w * i / n
                if i == 0:
                    _door(k, x + 150, z + 150, 800, 1800, -d / 2)
                else:
                    _window(k, x + 150, z + 950, w / n - 300, 900, -d / 2)
                _window(k, x + 150, z + 950, w / n - 300, 900, d / 2, 1)
            if v["inside"]:
                _inside(k, w, d, z + 140, 50)
        if not v["open"]:
            k.part("屋根")
            for s in (-1, 1):
                a, b, t = (s * (d / 2 + 300), body - rise * 0.25), (0, h), 60
                k.plate([(-w / 2 - 250, a[0], a[1]), (-w / 2 - 250, b[0], b[1]), (-w / 2 - 250, b[0], b[1] - t), (-w / 2 - 250, a[0], a[1] - t)], (w + 500, 0, 0), (0.35, 0.45, 0.58))
            for x in (-w / 2, w / 2 - 50):
                edge = h - rise * 1.25 * (d / 2) / (d / 2 + 300) - 75          # 屋根の下の面に合わせる
                k.part("壁").plate([(x, -d / 2, body - 122), (x, d / 2, body - 122), (x, d / 2, max(edge, body - 120)), (x, 0, h - 75), (x, -d / 2, max(edge, body - 120))], (50, 0, 0), color)
        if floors > 1:
            _stairs(k, -w / 2 + 100, -d / 2 - 50, one + 140, 800, 1)
        if v["aircon"]:
            for i in range(max(1, int(w // 5400))):
                _aircon(k, -w / 2 + 300 + 5400 * i, d / 2 + 60)
        _name_board(k, v["name"], w, -d / 2, body - 580, -w / 2 + 200)
    return _work


for _ja, _en, _size, _f in (("プレハブ 平屋 小（5.4×3.6m）", "Prefab, 1 floor, 5.4 x 3.6 m", (5400, 3600, 3000), 1), ("プレハブ 平屋 中（7.2×5.4m）", "Prefab, 1 floor, 7.2 x 5.4 m", (7200, 5400, 3250), 1), ("プレハブ 平屋 大（10.8×5.4m）", "Prefab, 1 floor, 10.8 x 5.4 m", (10800, 5400, 3250), 1),
                            ("プレハブ 2階建 中（7.2×5.4m）", "Prefab, 2 floors, 7.2 x 5.4 m", (7200, 5400, 5900), 2), ("プレハブ 2階建 大（10.8×7.2m）", "Prefab, 2 floors, 10.8 x 7.2 m", (10800, 7200, 6150), 2), ("プレハブ 2階建 特大（16.2×7.2m）", "Prefab, 2 floors, 16.2 x 7.2 m", (16200, 7200, 6150), 2)):
    _house(_ja, _en, _size, _gable(_f), "○○工事　現場事務所")


def _box_office(k, w, d, h, v):
    """警備員ボックス。4面に窓"""
    color = WALLS[v["colors"]]
    k.part("床").box(-w / 2, -d / 2, 0, w, d, 100, DARK)
    k.part("壁")
    for x, y, a, b in ((-w / 2, -d / 2, w, 40), (-w / 2, d / 2 - 40, w, 40), (-w / 2, -d / 2 + 40, 40, d - 80), (w / 2 - 40, -d / 2 + 40, 40, d - 80)):
        k.box(x, y, 100, a, b, h * 0.36, color)
        k.box(x, y, h * 0.82, a, b, h * 0.18 - 80, color)
    for x in (-w / 2, w / 2 - 60):
        for y in (-d / 2, d / 2 - 60):
            k.box(x, y, 100, 60, 60, h - 180, color)
    k.part("窓")
    z, t = 100 + h * 0.36, h * 0.82 - 100 - h * 0.36
    for x, y, a, b in ((-w / 2 + 60, -d / 2 + 15, w - 120, 10), (-w / 2 + 60, d / 2 - 25, w - 120, 10), (w / 2 - 25, -d / 2 + 60, 10, d - 120)):
        k.box(x, y, z, a, b, t, GLASS)
    k.part("ドア").box(-w / 2 - 12, -d / 2 + 80, 110, 12, d - 160, h * 0.8 - 40, GRAY)
    k.part("屋根").box(-w / 2 - 120, -d / 2 - 180, h - 80, w + 240, d + 300, 80, (0.20, 0.42, 0.62))
    k.part("回転灯").rod((0, 0, h), (0, 0, h + 60), 60, DARK)
    k.rod((0, 0, h + 60), (0, 0, h + 190), 55, RED)
    if v["name"].strip():
        k.part("名前の板").box(-w / 2 + 60, -d / 2 - 14, h * 0.18, w - 120, 12, 240, WHITE)
        k.words(v["name"], -w / 2 + 80, h * 0.18 + 30, w - 160, 180, -d / 2 - 15.5, BLACK)


_house("警備員ボックス（小）", "Guard booth, small", (1000, 1000, 2300), _box_office, "警備", [])
_house("守衛所・受付（1.8×1.8m）", "Gatehouse, 1.8 x 1.8 m", (1800, 1800, 2500), _box_office, "受付", [])


def _tent(k, w, d, h, v):
    """集会用のテント（休憩所）"""
    rise = min(w, d) * 0.28
    eave = h - rise
    k.part("柱")
    n = max(1, round(w / 2700))
    for i in range(n + 1):
        for y in (-d / 2, d / 2):
            k.rod((-w / 2 + w * i / n, y, 0), (-w / 2 + w * i / n, y, eave), 21, ZINC)
        k.path([(-w / 2 + w * i / n, -d / 2, eave), (-w / 2 + w * i / n, 0, h), (-w / 2 + w * i / n, d / 2, eave)], 21, ZINC)
    for y, z in ((-d / 2, eave), (d / 2, eave), (0, h)):
        k.rod((-w / 2, y, z), (w / 2, y, z), 21, ZINC)
    k.part("天幕")
    for s in (-1, 1):
        k.plate([(-w / 2 - 60, 0, h + 30), (w / 2 + 60, 0, h + 30), (w / 2 + 60, s * (d / 2 + 60), eave + 20), (-w / 2 - 60, s * (d / 2 + 60), eave + 20)], (0, 0, 8), WHITE)
        k.box(-w / 2 - 60, s * (d / 2 + 60) - 4, eave - 230, w + 120, 8, 250, WHITE)
    k.words(v["name"], -w / 2 + 200, eave - 210, w - 400, 200, -d / 2 - 66, BLUE)
    if v["inside"]:
        for i in range(max(1, int(w // 2400))):
            x = -w / 2 + 400 + 2400 * i
            k.part("長机").box(x, -225, 680, 1800, 450, 30, WOOD)
            for a in (100, 1670):
                k.box(x + a, -200, 0, 30, 400, 680, GRAY)
            k.part("いす")
            for y in (-700, 450):
                for j in range(3):
                    k.box(x + 100 + 580 * j, y, 400, 420, 350, 40, BLUE)
                    for a in (10, 385):
                        k.box(x + 100 + 580 * j + a, y + 20, 0, 25, 310, 400, DARK)


_T = [("inside", "長机といすを入れる", "Tables and chairs", True)]
_house("休憩所テント 2間×3間（3.6×5.4m）", "Rest tent, 5.4 x 3.6 m", (5400, 3600, 3000), _tent, "休憩所", _T)
_house("休憩所テント 1.5間×2間（2.7×3.6m）", "Rest tent, 3.6 x 2.7 m", (3600, 2700, 2800), _tent, "休憩所", _T)


def _smoking(k, w, d, h, v):
    """囲いと屋根のある喫煙所"""
    color = WALLS[v["colors"]]
    k.part("柱")
    for x in (-w / 2, w / 2 - 60):
        for y in (-d / 2, d / 2 - 60):
            k.box(x, y, 0, 60, 60, h - 80, STEEL)
    k.part("囲い").box(-w / 2 + 60, d / 2 - 40, 150, w - 120, 25, h - 550, color)
    for x in (-w / 2 + 10, w / 2 - 35):
        k.box(x, -d / 2 + 60, 150, 25, d - 120, h - 550, color)
    k.part("屋根").box(-w / 2 - 100, -d / 2 - 150, h - 80, w + 200, d + 250, 80, STEEL)
    k.part("灰皿").rod((0, 200, 0), (0, 200, 700), 130, ZINC)
    k.part("ベンチ").box(-w / 2 + 200, d / 2 - 480, 400, w - 400, 350, 40, WOOD)
    for x in (-w / 2 + 260, w / 2 - 320):
        k.box(x, d / 2 - 460, 0, 60, 310, 400, STEEL)
    k.part("消火器").rod((w / 2 - 200, -d / 2 + 250, 0), (w / 2 - 200, -d / 2 + 250, 420), 75, RED)
    if v["name"].strip():
        k.part("名前の板").box(-500, -d / 2 - 165, h - 330, 1000, 12, 240, WHITE)
        k.words(v["name"], -470, h - 300, 940, 180, -d / 2 - 167, BLUE)


_house("喫煙所（屋根と囲い）", "Smoking shelter", (2700, 1800, 2400), _smoking, "喫煙所", [])


def _container(k, w, d, h, v):
    """海上コンテナの倉庫。短い面に両開きの扉"""
    color = {"白": (0.85, 0.86, 0.86)}.get(v["colors"], WALLS[v["colors"]])
    k.part("枠")
    for x in (-w / 2, w / 2 - 120):
        for y in (-d / 2, d / 2 - 120):
            k.box(x, y, 0, 120, 120, h, tuple(c * 0.75 for c in color))
    for y in (-d / 2, d / 2 - 100):
        k.box(-w / 2 + 120, y, 0, w - 240, 100, 150, tuple(c * 0.75 for c in color))
        k.box(-w / 2 + 120, y, h - 100, w - 240, 100, 100, tuple(c * 0.75 for c in color))
    k.part("壁")
    n = max(6, round((w - 240) / 280))
    p = (w - 240) / n
    for s in (-1, 1):
        y = s * (d / 2 - 45)
        for i in range(n):
            x = -w / 2 + 120 + p * i
            k.box(x, y - 3, 150, p * 0.5, 6, h - 250, color)
            k.box(x + p * 0.5, y - 3 + s * 28, 150, p * 0.5, 6, h - 250, tuple(c * 0.93 for c in color))
    k.box(w / 2 - 60, -d / 2 + 120, 0, 30, d - 240, h, color)
    k.part("床と屋根").box(-w / 2 + 60, -d / 2 + 100, 100, w - 120, d - 200, 50, WOOD)
    if not v["open"]:
        k.box(-w / 2, -d / 2, h - 30, w, d, 30, color)
    k.part("扉")
    for s in (-1, 1):
        k.box(-w / 2 - 5, min(0, s * (d / 2 - 120)) + 5, 130, 50, d / 2 - 130, h - 240, tuple(c * 0.9 for c in color))
        for t in (0.3, 0.7):
            k.rod((-w / 2 - 30, s * (d / 2 - 120) * t, 60), (-w / 2 - 30, s * (d / 2 - 120) * t, h - 60), 17, ZINC)
    k.words(v["name"], -w * 0.25, h * 0.4, w * 0.5, h * 0.22, -d / 2 + 11, BLACK)


_O = [("open", "屋根を描かない（中が見える）", "Hide the roof", False)]
_house("倉庫コンテナ 20フィート", "Storage container, 20 ft", (6058, 2438, 2591), _container, "資材置場", _O)
_house("倉庫コンテナ 10フィート", "Storage container, 10 ft", (2991, 2438, 2591), _container, "倉庫", _O)


def _shutter(k, w, d, h, v):
    """シャッターの物置"""
    _shell(k, w, d, h, 0, WALLS[v["colors"]], 50, roof=not v["open"])
    k.part("シャッター").box(-w / 2 + 150, -d / 2 - 25, 140, w - 300, 25, h - 480, ZINC)
    for i in range(int((h - 480) // 90)):
        k.box(-w / 2 + 150, -d / 2 - 31, 140 + 90 * i, w - 300, 6, 45, GRAY)
    _name_board(k, v["name"], min(w, 2300), -d / 2, h - 330, 0)


_house("シャッター倉庫 2坪", "Shutter storage", (3650, 1850, 2500), _shutter, "倉庫", _O)


# ---------------------------------------------------------------- 仮設トイレ
def _bowl(k, kind, z, w, d):
    """便器。奥の壁の側に置く"""
    y = d / 2 - 90
    k.part("便器")
    if kind == "洋式":
        k.box(-190, y - 200, z, 380, 180, 780, WHITE)
        k.box(-130, y - 560, z, 260, 380, 330, WHITE)
        k.rod((0, y - 480, z + 330), (0, y - 480, z + 400), 190, WHITE)
        k.box(-185, y - 480, z + 330, 370, 290, 70, WHITE)
        k.part("ふた").box(-185, y - 215, z + 400, 370, 30, 420, IVORY)
        k.part("手すり").path([(w / 2 - 80, y - 600, z + 650), (w / 2 - 80, y - 150, z + 650), (w / 2 - 80, y - 150, z + 1200)], 16, ZINC)
    elif kind == "和式":
        k.box(-150, y - 700, z, 300, 620, 60, WHITE)
        k.box(-85, y - 640, z + 60, 170, 500, 4, (0.72, 0.80, 0.85))
        k.box(-150, y - 180, z, 300, 60, 200, WHITE)
    else:
        k.box(-190, y - 330, z + 100, 380, 330, 1000, WHITE)
        k.box(-120, y - 334, z + 420, 240, 6, 560, (0.72, 0.80, 0.85))
    k.part("紙巻き").rod((-w / 2 + 90, y - 420, z + 750), (-w / 2 + 90, y - 300, z + 750), 55, WHITE) if kind != "小便器" else None


DOOR_SIGNS = {"男女共用": ((0.25, 0.30, 0.36), "男女共用"), "男性用": (BLUE, "男性用"), "女性用": ((0.85, 0.20, 0.40), "女性用"), "多目的": (GREEN, "多目的")}


def _figure(k, x, z, size, y, color, skirt):
    """ドアの人の印（自作の簡単な形）"""
    k.rod((x, y, z + size * 0.86), (x, y - 3, z + size * 0.86), size * 0.12, color)
    if skirt:
        k.plate([(x - size * 0.09, y - 1.5, z + size * 0.70), (x + size * 0.09, y - 1.5, z + size * 0.70), (x + size * 0.27, y - 1.5, z + size * 0.28), (x - size * 0.27, y - 1.5, z + size * 0.28)], (0, 0, 0), color)
    else:
        k.box(x - size * 0.17, y - 3, z + size * 0.32, size * 0.34, 3, size * 0.38, color)
    for s in (-1, 1):
        k.box(x + s * size * 0.08 - size * 0.055, y - 3, z, size * 0.11, 3, size * 0.32, color)


def _cabin(k, w, d, h, v, kind, tank=True, clean=False, wide=False):
    """トイレ1室"""
    use = v.get("use", "男女共用")
    tone = {"白": WHITE, "青": (0.35, 0.58, 0.80), "ピンク": PINK, "緑": (0.45, 0.68, 0.52), "グレー": (0.76, 0.78, 0.80)}[v["tone"]]
    base = 420.0 if tank else 160.0
    room = h - base
    k.part("便槽と床").box(-w / 2, -d / 2 + (300 if tank else 0), 0, w, d - (300 if tank else 0), base, DARK if not tank else (0.42, 0.44, 0.47))
    if tank:
        k.part("踏み台").box(-w / 2 + 40, -d / 2, 0, w - 80, 300, base / 2, GRAY)
        k.part("点検口").box(-120, d / 2, 80, 240, 20, 220, GRAY)
    front, t = -d / 2 + (300 if tank else 0), 30
    deep = d / 2 - front
    k.part("壁")
    k.box(-w / 2, front, base, t, deep, room - 90, WHITE)
    k.box(w / 2 - t, front, base, t, deep, room - 90, WHITE)
    k.box(-w / 2 + t, d / 2 - t, base, w - 2 * t, t, room - 90, WHITE)
    k.box(-w / 2 + t, front, h - 260, w - 2 * t, t, 170, WHITE)
    dw = w - 2 * t - 40 if not wide else 910
    x0 = -w / 2 + t + 20
    if wide:
        k.box(x0 + dw + 20, front, base, w - 2 * t - dw - 40, t, room - 90, WHITE)
    k.part("ドア")
    if v["door"]:                                           # 開けた形（左の丁番で90度）
        k.box(x0, front - dw, base + 20, 28, dw, room - 300, tone)
        _bowl(k, kind, base, w, d)
        if clean:
            k.part("手洗い").box(w / 2 - t - 330, front + 120, base + 720, 330, 260, 130, WHITE)
            k.part("鏡").box(w / 2 - t - 12, front + 130, base + 1000, 10, 240, 420, GLASS)
        k.part("棚").box(-w / 2 + t, d / 2 - t - 260, base + 1250, 180, 230, 18, WOOD)
    else:
        k.box(x0, front - 8, base + 20, dw, 28, room - 300, tone)
        k.part("取っ手").box(x0 + dw - 110, front - 45, base + 860, 45, 37, 130, DARK)
        color, text = DOOR_SIGNS[use]
        k.part("印")
        z, size = base + room * 0.42, min(330.0, dw * 0.42)
        mid = x0 + dw / 2
        if use in ("男女共用", "多目的"):
            _figure(k, mid - size * 0.33, z, size, front - 9, BLUE, False)
            _figure(k, mid + size * 0.33, z, size, front - 9, (0.85, 0.20, 0.40), True)
        else:
            _figure(k, mid, z, size, front - 9, color, use == "女性用")
        k.words(text, x0 + 60, z - 190, dw - 120, 120, front - 9.5, color)
    k.part("屋根").box(-w / 2 - 25, front - 60, h - 90, w + 50, deep + 85, 60, (0.86, 0.90, 0.93))
    k.box(-w / 2 + 40, front, h - 30, w - 80, deep - 60, 30, (0.86, 0.90, 0.93))
    k.part("臭突（換気の筒）").rod((w / 2 - 120, d / 2 + 45, 200), (w / 2 - 120, d / 2 + 45, h + 250), 38, GRAY)
    k.rod((w / 2 - 120, d / 2 + 45, h + 250), (w / 2 - 120, d / 2 + 45, h + 330), 75, GRAY)
    k.part("明かり").box(-90, front - 70, h - 190, 180, 40, 70, LAMP)


USE = ("use", "使う人", "Users", ["男女共用", "男性用", "女性用"])
TONE = ("tone", "ドアの色", "Door color", ["青", "ピンク", "緑", "白", "グレー"])
OPEN = ("door", "ドアを開けて、中を描く", "Open the door", False)


def _toilet(ja, en, size, work, extra, note=("", "")):
    TOILETS.append(Item("toilet", ja, en, size, work, False, extra, note))


def _simple(kind, tank, clean=False):
    return lambda k, w, d, h, v: _cabin(k, w, d, h, v, kind, tank, clean)


_toilet("標準 洋式（簡易水洗・便槽付き）", "Standard, western style, with tank", (850, 1590, 2590), _simple("洋式", True), [USE, TONE, OPEN])
_toilet("標準 和式（簡易水洗・便槽付き）", "Standard, squat style, with tank", (850, 1590, 2590), _simple("和式", True), [USE, TONE, OPEN])
_toilet("小便器（便槽付き）", "Urinal, with tank", (850, 1590, 2590), _simple("小便器", True), [("use", "使う人", "Users", ["男性用"]), TONE, OPEN])
_toilet("水洗 洋式（下水につなぐ）", "Flush, western style", (850, 1125, 2240), _simple("洋式", False), [USE, TONE, OPEN])
_toilet("水洗 和式（下水につなぐ）", "Flush, squat style", (850, 1125, 2240), _simple("和式", False), [USE, TONE, OPEN])
_toilet("快適トイレ（洋式・手洗いと鏡付き）", "Comfort toilet with washbasin and mirror", (1150, 1590, 2590), _simple("洋式", True, True), [USE, TONE, OPEN])


def _with_wash(k, w, d, h, v):
    """トイレと手洗い室の2室"""
    from Core.SiteKit import Kit
    one = Kit()
    _cabin(one, w / 2, d, h, v, "洋式", True)
    k.add(one, -w / 4)
    base, front = 420.0, -d / 2 + 300
    k.part("便槽と床").box(0, front, 0, w / 2, d - 300, base, (0.42, 0.44, 0.47))
    k.part("踏み台").box(40, -d / 2, 0, w / 2 - 80, 300, base / 2, GRAY)
    k.part("壁").box(w / 2 - 30, front, base, 30, d - 300, h - base - 90, WHITE)
    k.box(0, d / 2 - 30, base, w / 2, 30, h - base - 90, WHITE)
    k.part("屋根").box(0, front - 60, h - 90, w / 2 + 25, d - 215, 60, (0.86, 0.90, 0.93))
    k.part("手洗い").box(80, d / 2 - 480, base + 700, w / 2 - 160, 450, 160, WHITE)
    k.part("鏡").box(140, d / 2 - 42, base + 1050, w / 2 - 280, 10, 600, GLASS)
    k.part("蛇口").path([(w / 4, d / 2 - 90, base + 860), (w / 4, d / 2 - 90, base + 1000), (w / 4, d / 2 - 230, base + 1000)], 14, ZINC)


_toilet("洋式＋手洗い室（2室）", "Western style with wash room", (1705, 1590, 2590), _with_wash, [USE, TONE, OPEN])


def _barrier_free(k, w, d, h, v):
    """車いすで入れる多目的トイレ。正面にスロープ"""
    _cabin(k, w, d, h, dict(v, use="多目的"), "洋式", False, True, True)
    k.part("スロープ").plate([(-w / 2, -d / 2 - 1900, 0), (-w / 2, -d / 2, 0), (-w / 2, -d / 2, 160)], (1100, 0, 0), GRAY)
    k.part("手すり")
    for x in (-w / 2 + 20, -w / 2 + 1080):
        k.path([(x, -d / 2 - 1850, 0), (x, -d / 2 - 1850, 850), (x, -d / 2 - 60, 1000), (x, -d / 2 - 60, 160)], 19, ZINC)


_toilet("多目的トイレ（車いす・スロープ付き）", "Accessible toilet with ramp", (1702, 2197, 2311), _barrier_free, [TONE, OPEN])


def _basin(k, w, d, h, v):
    """手洗いユニット"""
    k.part("水槽").box(-w / 2, d / 2 - d * 0.45, 0, w, d * 0.45, h * 0.62, (0.86, 0.90, 0.94))
    k.part("流し").box(-w / 2, -d / 2, h * 0.46, w, d * 0.55, h * 0.12, WHITE)
    k.box(-w / 2 + 60, -d / 2 + 50, h * 0.58, w - 120, d * 0.55 - 100, 3, (0.70, 0.76, 0.80))
    k.part("脚")
    for x in (-w / 2, w / 2 - 50):
        k.box(x, -d / 2, 0, 50, 50, h * 0.46, ZINC)
    k.part("蛇口")
    for x in (-w * 0.22, w * 0.22):
        k.path([(x, d / 2 - d * 0.45, h * 0.70), (x, d / 2 - d * 0.62, h * 0.70), (x, d / 2 - d * 0.62, h * 0.65)], 13, ZINC)
    k.part("せっけん").box(-50, d / 2 - d * 0.45 - 60, h * 0.60, 100, 60, 150, GREEN)
    k.part("鏡").box(-w * 0.38, d / 2 - 30, h * 0.64, w * 0.76, 12, h * 0.34, GLASS)


_toilet("手洗いユニット（2口）", "Hand washing unit", (1030, 690, 1450), _basin, [])


def _row(k, w, d, h, v):
    """男性用と女性用を並べ、目隠しの塀を付ける"""
    from Core.SiteKit import Kit
    n = int(v["count"])
    each = 850.0
    gap = (w - each * n) / max(n - 1, 1)
    women = max(1, n // 3)
    for i in range(n):
        one = Kit()
        man = i < n - women
        kind = "小便器" if man and i == 0 and n > 2 else "洋式"
        _cabin(one, each, min(d - 1100, 1590), h, dict(v, use="男性用" if man else "女性用", tone="青" if man else "ピンク"), kind, True)
        k.add(one, -w / 2 + each / 2 + (each + gap) * i, d / 2 - min(d - 1100, 1590) / 2)
    k.part("目隠しの塀")
    m = max(1, round((w * 0.72) / 1800))
    for i in range(m):
        x = -w / 2 + (w - 700) * i / m
        k.box(x + 20, -d / 2, 80, (w - 700) / m - 40, 25, 1700, (0.86, 0.88, 0.84))
        k.rod((x, -d / 2 + 12, 0), (x, -d / 2 + 12, 1850), 24, ZINC)
    k.rod((w / 2 - 700, -d / 2 + 12, 0), (w / 2 - 700, -d / 2 + 12, 1850), 24, ZINC)


_toilet("トイレのまとまり（男女別・目隠しの塀付き）", "Toilet block, men and women, with screen", (4200, 3000, 2590), _row, [("count", "室の数", "Cabins", ["4", "2", "3", "5", "6"]), TONE, OPEN])

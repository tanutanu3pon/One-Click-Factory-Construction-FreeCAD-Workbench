# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SiteGear.py
"""保安の設備と、現場の施設の一覧（FreeCAD には依存しない）。大きさは、よくある製品の寸法のめやす"""
import math

from Core.SiteKit import (BLACK, BLUE, DARK, GLASS, GRAY, GREEN, IVORY, LAMP, ORANGE, RED, RUBBER, STEEL, WHITE, WOOD, YELLOW, ZINC, Item)

GEAR = []
GROUPS = [("fence", "フェンス・バリケード", "Fences and barricades"), ("hoarding", "仮囲い・ゲート", "Hoarding and gates"), ("road", "道路の保安", "Road safety"),
          ("light", "照明・信号・電気", "Lighting, signals, power"), ("safety", "安全・掲示", "Safety and notices"), ("clean", "ごみ・水・洗車", "Waste, water, wheel wash"), ("way", "通路・足もと", "Walkways and ground")]
NAME = ("name", "書く文字（空でもよい）", "Text (optional)")


def _gear(group, ja, en, size, work, line=False, extra=(), note=("", "")):
    GEAR.append(Item(group, ja, en, size, work, line, extra, note))


def _legs(k, w, d):
    """フェンスの足とおもり"""
    k.part("足")
    for x in (-w / 2 + 60, w / 2 - 60):
        k.rod((x, -d / 2, 25), (x, d / 2, 25), 17, ZINC)
    k.part("おもり").rod((-w / 2, 0, 0), (-w / 2, 0, 90), 130, GRAY)


# ---------------------------------------------------------------- フェンス・バリケード
def _guard(kind):
    """ガードフェンス。kind = tiger（下がトラ柄）、mesh（全部あみ）、door（扉付き）"""
    def _work(k, w, d, h, v):
        _legs(k, w, d)
        k.part("わく")
        for x in (-w / 2 + 20, w / 2 - 20):
            k.rod((x, 0, 30), (x, 0, h), 19, ZINC)
        for z in (90, h * 0.42, h - 20) if kind != "mesh" else (90, h - 20):
            k.rod((-w / 2 + 20, 0, z), (w / 2 - 20, 0, z), 15, ZINC)
        k.part("あみ")
        low = 90 if kind == "mesh" else h * 0.42
        n = max(4, round(w / 150))
        for i in range(1, n):
            x = -w / 2 + 20 + (w - 40) * i / n
            k.rod((x, 0, low), (x, 0, h - 20), 3.5, ZINC)
        m = max(3, round((h - low) / 150))
        for i in range(1, m):
            z = low + (h - 20 - low) * i / m
            k.rod((-w / 2 + 20, 0, z), (w / 2 - 20, 0, z), 3.5, ZINC)
        if kind != "mesh":
            k.part("トラ柄の板")
            _tiger(k, -w / 2 + 40, w / 2 - 40, 105, h * 0.42 - 15, 0, 6)
        if kind == "door":
            k.part("扉")
            k.frame(-w * 0.22, 60, w * 0.46, h - 110, -30, 30, 22, YELLOW)
            k.box(w * 0.24 - 150, -55, h * 0.5, 40, 25, 160, DARK)
    return _work


def _tiger(k, x0, x1, z0, z1, y, thick, dark=BLACK, light=YELLOW, wide=130.0):
    """黄色と黒の斜めのしまの板"""
    k.box(x0, y - thick / 2, z0, x1 - x0, thick, z1 - z0, light)
    tall, x = z1 - z0, x0 - (z1 - z0)
    for side in (-1, 1):
        yy = y + side * (thick / 2 + 0.6)
        x = x0 - tall
        while x < x1:
            pts = [(x, z0), (x + wide, z0), (x + wide + tall, z1), (x + tall, z1)]
            out = _clip(pts, x0, x1)
            if len(out) > 2:
                k.plate([(p[0], yy, p[1]) for p in out], (0, 0, 0), dark)
            x += wide * 2


def _clip(points, low, high):
    for s, limit in ((1, low), (-1, -high)):
        out = []
        for p, q in zip(points, points[1:] + points[:1]):
            a, b = s * p[0] - limit, s * q[0] - limit
            if a >= 0:
                out.append(p)
            if (a > 1e-9 and b < -1e-9) or (a < -1e-9 and b > 1e-9):
                t = a / (a - b)
                out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
        points = out
    return points


def _plastic(k, w, d, h, v):
    """プラスチックフェンス"""
    color = {"緑": GREEN, "青": BLUE, "黄": YELLOW, "赤": RED, "オレンジ": ORANGE}[v["color"]]
    k.part("わく").frame(-w / 2 + 5, 100, w - 10, h - 100, -22, 60, 45, color)
    k.part("格子")
    n = max(4, round(w / 125))
    for i in range(1, n):
        k.box(-w / 2 + w * i / n - 14, -12, 160, 28, 24, h - 220, color)
    k.box(-w / 2 + 65, -14, h * 0.62, w - 130, 28, 150, WHITE)
    k.part("足")
    for x in (-w / 2 + 120, w / 2 - 170):
        k.box(x, -d / 2, 0, 50, d, 60, RUBBER)
        k.box(x, -22, 0, 50, 45, 110, color)


def _type_a(k, w, d, h, v):
    """A型バリケード"""
    k.part("わく")
    for s in (-1, 1):
        for x in (-w / 2 + 20, w / 2 - 20):
            k.rod((x, s * d / 2, 0), (x, s * 25, h), 13, YELLOW)
        k.rod((-w / 2 + 20, s * 25, h), (w / 2 - 20, s * 25, h), 13, YELLOW)
    k.part("しまの板")
    for t in (0.88, 0.58):
        y = -(d / 2 + (25 - d / 2) * t) - 14
        _tiger(k, -w / 2, w / 2, h * t - 75, h * t + 75, y, 12, wide=110)
        _tiger(k, -w / 2, w / 2, h * t - 75, h * t + 75, -y, 12, wide=110)


def _tube(k, w, d, h, v):
    """単管バリケード: 樹脂の台2つと、単管2本"""
    k.part("台")
    for x in (-w / 2, w / 2) if v["last"] else (-w / 2,):
        for s in (-1, 1):
            k.plate([(x - 22, s * d / 2, 0), (x - 22, s * (d / 2 - 90), 0), (x - 22, s * 25, h), (x - 22, s * 75, h)], (44, 0, 0), YELLOW)
        k.box(x - 22, -d * 0.32, h * 0.30, 44, d * 0.64, 60, YELLOW)
        k.box(x - 22, -80, h - 90, 44, 160, 90, YELLOW)
    k.part("単管")
    for z in (h * 0.92, h * 0.45):
        k.stripes((-w / 2 - 150, 0, z), (w / 2 + 150, 0, z), 24.3, (YELLOW, BLACK), 200)


def _rail(k, w, d, h, v):
    """単管の手すり（手すり・中さん・つま先板）"""
    k.part("単管").rod((-w / 2, 0, 0), (-w / 2, 0, h + 50), 24.3, ZINC)
    if v["last"]:
        k.rod((w / 2, 0, 0), (w / 2, 0, h + 50), 24.3, ZINC)
    for z in (h, h * 0.48):
        k.rod((-w / 2 - 60, 30, z), (w / 2 + 60, 30, z), 24.3, ZINC)
    k.part("つま先の板").box(-w / 2, 40, 20, w, 20, 120, YELLOW)


def _rope(k, w, d, h, v):
    """ピンとトラロープ"""
    k.part("ピン")
    for x in (-w / 2, w / 2) if v["last"] else (-w / 2,):
        k.rod((x, 0, -200), (x, 0, h), 8, YELLOW)
        k.rod((x, 0, h), (x, 0, h + 50), 25, YELLOW)
    k.part("トラロープ")
    for z in (h - 40, h * 0.5):
        pts = [(-w / 2 + w * i / 10, 0, z - 70 * math.sin(math.pi * i / 10)) for i in range(11)]
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            k.rod(a, b, 6, (YELLOW, BLACK)[i % 2])


_C = ("color", "色", "Color", ["緑", "青", "黄", "赤", "オレンジ"])
_gear("fence", "ガードフェンス（トラ柄 1.8×1.8m）", "Guard fence, striped, 1.8 x 1.8 m", (1800, 600, 1800), _guard("tiger"), True)
_gear("fence", "ガードフェンス（オールメッシュ 1.8×1.8m）", "Guard fence, all mesh", (1800, 600, 1800), _guard("mesh"), True)
_gear("fence", "ガードフェンス（扉付き 1.8×1.8m）", "Guard fence with door", (1800, 600, 1800), _guard("door"))
_gear("fence", "ガードフェンス（低い 1.8×1.2m）", "Guard fence, low", (1800, 600, 1200), _guard("tiger"), True)
_gear("fence", "ガードフェンス（半分の幅 0.9×1.8m）", "Guard fence, half width", (900, 600, 1800), _guard("tiger"), True)
_gear("fence", "プラスチックフェンス", "Plastic fence", (1000, 450, 1180), _plastic, True, [_C])
_gear("fence", "A型バリケード", "A-frame barricade", (1200, 600, 800), _type_a, True)
_gear("fence", "単管バリケード", "Tube barricade", (2000, 640, 800), _tube, True)
_gear("fence", "単管の手すり", "Tube guardrail", (1800, 100, 900), _rail, True)
_gear("fence", "ピンとトラロープ", "Pins and striped rope", (2000, 100, 1100), _rope, True)


# ---------------------------------------------------------------- 仮囲い・ゲート
def _braces(k, w, h, last):
    k.part("支えの単管")
    for x in (-w / 2, w / 2) if last else (-w / 2,):
        k.rod((x, 70, -500), (x, 70, h), 24.3, ZINC)
        k.rod((x, 80, h * 0.75), (x, h * 0.5, 0), 24.3, ZINC)
    for z in (h * 0.12, h * 0.5, h * 0.9):
        k.rod((-w / 2, 45, z), (w / 2, 45, z), 24.3, ZINC)


def _hoarding(flat, clear=False):
    """仮囲い。flat = 平らな白いパネル、clear = 上が透明"""
    def _work(k, w, d, h, v):
        _braces(k, w, h, v["last"])
        color = _COLORS[v["color"]]
        k.part("パネル")
        n = max(1, round(w / 500))
        p = w / n
        for i in range(n):
            x = -w / 2 + p * i
            if flat:
                top = h * 0.62 if clear else h
                k.box(x + 3, -20, 0, p - 6, 27, top, color)
                if clear:
                    k.box(x + 3, -12, top, p - 6, 8, h - top, GLASS)
            else:
                for j in range(4):
                    k.box(x + p * j / 4, -20 if j % 2 else 0, 0, p / 4, 4, h, color)
                    k.box(x + p * j / 4 - 2, -20, 0, 4, 24, h, color)
        k.words(v["name"], -w / 2 + 80, h * 0.4, w - 160, h * 0.2, -22, GREEN)
    return _work


def _folding(k, w, d, h, v):
    """キャスター付きの伸びるゲート（アコーディオン）"""
    n = max(4, round(w / 450))
    p = w / n
    k.part("縦の棒")
    for i in range(n + 1):
        k.box(-w / 2 + p * i - 15, -15, 60, 30, 30, h - 60, ORANGE if v["color"] == "オレンジ" else ZINC)
    k.part("斜めの棒")
    for i in range(n):
        x = -w / 2 + p * i
        for z0, z1 in ((100, h * 0.5), (h * 0.5, h - 60)):
            k.rod((x, -8, z0), (x + p, -8, z1), 9, ZINC)
            k.rod((x, 8, z1), (x + p, 8, z0), 9, ZINC)
    k.part("車輪")
    for i in range(0, n + 1, 2):
        k.box(-w / 2 + p * i - 20, -d / 2, 55, 40, d, 30, DARK)
        for s in (-1, 1):
            k.rod((-w / 2 + p * i - 18, s * (d / 2 - 30), 38), (-w / 2 + p * i + 18, s * (d / 2 - 30), 38), 38, RUBBER)


def _panel_gate(k, w, d, h, v):
    """パネルゲート（柱と、折りたたみの扉）。通用口付き"""
    color = {"白": WHITE, "アイボリー": IVORY, "緑": (0.48, 0.66, 0.52), "青": (0.40, 0.58, 0.78)}[v["color"]]
    post = 200.0
    k.part("柱")
    for x in (-w / 2 - post, w / 2):
        k.box(x, -post / 2, 0, post, post, h, GRAY)
    k.part("はり").box(-w / 2 - post, -post / 2, h, w + 2 * post, post, 250, GRAY)
    n = max(2, round(w / 900))
    n += n % 2
    p = w / n
    k.part("扉")
    if v["open"]:
        for s in (-1, 1):
            for i in range(n // 2):
                x = s * (w / 2 - 60 - 75 * i)
                k.box(x - 25, -p / 2, 60, 50, p, h - 160, color)
    else:
        for i in range(n):
            x = -w / 2 + p * i
            k.box(x + 6, -25, 60, p - 12, 50, h - 160, color)
            k.box(x + 6, -31, h * 0.33, p - 12, 6, 60, GRAY)
            k.box(x + 6, -31, h * 0.66, p - 12, 6, 60, GRAY)
        k.part("取っ手").box(-140, -60, 1000, 60, 30, 200, DARK)
        k.box(80, -60, 1000, 60, 30, 200, DARK)
    k.words(v["name"], -w * 0.4, h + 30, w * 0.8, 190, -post / 2 - 1.5, BLUE)


def _swing_gate(k, w, d, h, v):
    """両開きのメッシュの門"""
    k.part("柱")
    for x in (-w / 2, w / 2):
        k.rod((x, 0, -500), (x, 0, h + 100), 50, ZINC)
    for s in (-1, 1):
        x0 = min(s * 15, s * (w / 2 - 70))
        long = w / 2 - 85
        k.part("扉")
        if v["open"]:
            x = s * (w / 2 - 70)
            for y in (0, -long):
                k.rod((x, y, 80), (x, y, h), 21, ZINC)
            for z in (80, h * 0.5, h):
                k.rod((x, 0, z), (x, -long, z), 21, ZINC)
            for i in range(1, 10):
                k.rod((x, -long * i / 10, 80), (x, -long * i / 10, h), 3.5, ZINC)
        else:
            for x in (x0, x0 + long):
                k.rod((x, 0, 80), (x, 0, h), 21, ZINC)
            for z in (80, h * 0.5, h):
                k.rod((x0, 0, z), (x0 + long, 0, z), 21, ZINC)
            m = max(4, round(long / 150))
            for i in range(1, m):
                k.rod((x0 + long * i / m, 0, 80), (x0 + long * i / m, 0, h), 3.5, ZINC)


# ---- 仮囲いの種類をふやす部品
_COLORS = {"白": WHITE, "アイボリー": IVORY, "グレー": GRAY, "緑": (0.48, 0.66, 0.52), "青": (0.40, 0.58, 0.78), "茶": (0.48, 0.34, 0.24), "黒": (0.20, 0.21, 0.23),
           "黄": YELLOW, "オレンジ": ORANGE, "赤": RED}
_STONE = (0.72, 0.72, 0.70)


def _dice(seed):
    """いつも同じ並びになる、0〜1 の数"""
    now = seed
    while True:
        now = (now * 1103515245 + 12345) % 2147483648
        yield now / 2147483648


def _flat(k, w, z0, z1, color, wide=500.0, thick=27.0, name="パネル"):
    """平らなパネルを、すき間 6 mm で並べる"""
    k.part(name)
    n = max(1, round(w / wide))
    for i in range(n):
        k.box(-w / 2 + w / n * i + 3, -20, z0, w / n - 6, thick, z1 - z0, color)


def _wood(k, w, d, h, v):
    _braces(k, w, h, v["last"])
    tones = [(0.62, 0.43, 0.27), (0.68, 0.48, 0.31), (0.57, 0.39, 0.24), (0.71, 0.52, 0.35)] if v["tone"] == "明るい木" else [(0.36, 0.24, 0.16), (0.41, 0.28, 0.19), (0.32, 0.21, 0.14), (0.44, 0.31, 0.21)]
    dice = _dice(7)
    n = max(4, round(h / 150))
    k.part("木目のパネル")
    m = max(1, round(w / 1000))
    for i in range(m):
        for j in range(n):
            k.box(-w / 2 + w / m * i + 2, -20, h / n * j, w / m - 4, 27, h / n - 4, tones[int(next(dice) * 4)])
    k.words(v["name"], -w / 2 + 80, h * 0.4, w - 160, h * 0.18, -22, WHITE)


def _leafy(k, w, d, h, v):
    """つる植物や人工の葉をつけたパネル"""
    _braces(k, w, h, v["last"])
    _flat(k, w, 0, h, (0.24, 0.40, 0.24))
    dice = _dice(11)
    k.part("葉")
    greens = [(0.24, 0.50, 0.22), (0.33, 0.60, 0.27), (0.18, 0.40, 0.20), (0.45, 0.68, 0.33)]
    for j in range(max(3, round(h / 260))):
        for i in range(max(3, round(w / 260))):
            size = 150 + 110 * next(dice)
            x = min(w / 2 - size, max(-w / 2, -w / 2 + 260 * i + 60 * next(dice)))
            z = min(h - size, 260 * j + 60 * next(dice))
            k.box(x, -40 - 45 * next(dice), z, size, 25, size, greens[int(next(dice) * 4)])
    k.part("わく").frame(-w / 2, 0, w, h, -28, 45, 40, WOOD)


def _banded(k, w, d, h, v):
    _braces(k, w, h, v["last"])
    _flat(k, w, 0, h, WHITE)
    color = _COLORS[v["band"]]
    k.part("帯")
    k.box(-w / 2, -22, h * 0.10, w, 2, h * 0.14, color)
    k.box(-w / 2, -22, h * 0.27, w, 2, h * 0.03, color)
    k.words(v["name"], -w / 2 + 80, h * 0.5, w - 160, h * 0.18, -22, color)


def _town(k, w, d, h, v):
    """街並みと木の絵をはったパネル（絵はこのプログラムのオリジナル）"""
    _braces(k, w, h, v["last"])
    _flat(k, w, 0, h, (0.80, 0.90, 0.96))
    dice = _dice(5)
    k.part("絵 丘").plate([(-w / 2, -21.5, 60), (w / 2, -21.5, 60)] + [(w / 2 - w * i / 12, -21.5, h * (0.30 + 0.05 * math.cos(math.tau * i / 12))) for i in range(13)], (0, 0, 0), (0.62, 0.80, 0.55))
    k.part("絵 建物")
    x = -w / 2 + 60
    tones = [(0.95, 0.76, 0.55), (0.93, 0.62, 0.55), (0.98, 0.90, 0.68), (0.66, 0.76, 0.88)]
    while x < w / 2 - 420:
        wide, tall = 240 + 160 * next(dice), h * (0.22 + 0.30 * next(dice))
        k.box(x, -23, h * 0.2, wide, 1.0, tall, tones[int(next(dice) * 4)])
        for r in range(int(tall / 240)):
            for c in range(2):
                k.box(x + wide * (0.18 + 0.38 * c), -24, h * 0.2 + 90 + r * 230, wide * 0.24, 0.8, 110, WHITE)
        x += wide + 50 + 260 * next(dice)
    k.part("絵 木")
    for i in range(max(2, round(w / 700))):
        x = min(w / 2 - 230, -w / 2 + 240 + 700 * i + 100 * next(dice))
        k.box(x - 18, -25.5, h * 0.12, 36, 0.8, h * 0.14, (0.50, 0.35, 0.24))
        k.plate([(x + 150 * math.cos(t), -26, h * 0.31 + 170 * math.sin(t)) for t in (math.tau * a / 14 for a in range(14))], (0, 0, 0), (0.34, 0.62, 0.36))
    k.words(v["name"], -w / 2 + 80, h * 0.80, w - 160, h * 0.14, -23, BLUE)


def _window(k, w, d, h, v):
    """のぞき窓のあるパネル"""
    _braces(k, w, h, v["last"])
    color = _COLORS[v["color"]]
    n = max(1, round(w / 1000))
    p = w / n
    for i in range(n):
        x = -w / 2 + p * i
        a, b, z0, z1 = x + p * 0.2, x + p * 0.8, h * 0.38, h * 0.62
        k.part("パネル")
        k.box(x + 3, -20, 0, p - 6, 27, z0, color)
        k.box(x + 3, -20, z1, p - 6, 27, h - z1, color)
        k.box(x + 3, -20, z0, a - x - 3, 27, z1 - z0, color)
        k.box(b, -20, z0, x + p - 3 - b, 27, z1 - z0, color)
        k.part("窓").box(a, -9, z0, b - a, 5, z1 - z0, GLASS)


def _clear_all(k, w, d, h, v):
    """全面が透明（曲がり角の見通し用）"""
    _braces(k, w, h, v["last"])
    n = max(1, round(w / 1000))
    for i in range(n):
        x = -w / 2 + w / n * i
        k.part("わく").frame(x + 3, 0, w / n - 6, h, -20, 35, 30, ZINC)
        k.box(x + 38, -18, h * 0.5 - 15, w / n - 76, 24, 30, ZINC)
        k.part("窓").box(x + 38, -8, 35, w / n - 76, 5, h - 70, GLASS)


def _airy(k, w, d, h, v):
    """上があみで、風を通す"""
    _braces(k, w, h, v["last"])
    low = h * 0.6
    _flat(k, w, 0, low, _COLORS[v["color"]])
    k.part("あみのわく").frame(-w / 2 + 3, low, w - 6, h - low, -18, 30, 25, ZINC)
    k.part("あみ")
    n, m = max(4, round(w / 120)), max(3, round((h - low) / 120))
    for i in range(1, n):
        k.rod((-w / 2 + w * i / n, -6, low + 30), (-w / 2 + w * i / n, -6, h - 30), 3, ZINC)
    for j in range(1, m):
        z = low + (h - low) * j / m
        k.rod((-w / 2 + 33, -6, z), (w / 2 - 33, -6, z), 3, ZINC)


def _with_door(k, w, d, h, v):
    """人の通用口が付いた仮囲い"""
    _braces(k, w, h, v["last"])
    color, wide, tall = _COLORS[v["color"]], 900.0, min(2000.0, h - 300)
    k.part("パネル")
    side = (w - wide) / 2
    for x in (-w / 2, wide / 2):
        n = max(1, round(side / 500))
        for i in range(n):
            k.box(x + side / n * i + 3, -20, 0, side / n - 6, 27, h, color)
    k.box(-wide / 2, -20, tall + 60, wide, 27, h - tall - 60, color)
    k.part("扉のわく").frame(-wide / 2, 0, wide, tall + 60, -35, 40, 55, GRAY)
    k.part("扉")
    if v["open"]:
        k.box(-wide / 2 + 40, -35 - wide + 80, 50, 40, wide - 80, tall - 40, DARK)
    else:
        k.box(-wide / 2 + 45, -28, 50, wide - 90, 36, tall - 45, (0.55, 0.62, 0.70))
        k.part("取っ手").box(wide / 2 - 130, -62, 950, 30, 34, 160, DARK)
    k.words("通用口", -wide / 2, tall + 110, wide, 170, -22, BLUE)


def _on_blocks(k, w, d, h, v):
    """掘らずに、コンクリートのおもりで立てる仮囲い"""
    k.part("支えの単管")
    marks = (-w / 2, w / 2) if v["last"] else (-w / 2,)
    for x in marks:
        k.rod((x, 70, 0), (x, 70, h), 24.3, ZINC)
        k.rod((x, 80, h * 0.75), (x, d - 200, 450), 24.3, ZINC)
        k.rod((x, 70, 480), (x, d - 200, 480), 24.3, ZINC)
    for z in (h * 0.12, h * 0.5, h * 0.9):
        k.rod((-w / 2, 45, z), (w / 2, 45, z), 24.3, ZINC)
    k.part("コンクリートのおもり")
    for x in marks:
        k.box(x - 250, max(300.0, d - 700), 0, 500, 500, 500, _STONE)
    _flat(k, w, 0, h, _COLORS[v["color"]])
    k.words(v["name"], -w / 2 + 80, h * 0.4, w - 160, h * 0.2, -22, GREEN)


def _on_barrier(k, w, d, h, v):
    """コンクリートの防護柵の上に立てる、車道ぎわの仮囲い"""
    base, half = 800.0, min(d, 600.0) / 2
    k.part("コンクリートの防護柵")
    k.plate([(-w / 2 + 5, y, z) for y, z in ((-half, 0), (half, 0), (half, 120), (half * 0.45, 330), (half * 0.35, base), (-half * 0.35, base), (-half * 0.45, 330), (-half, 120))], (w - 10, 0, 0), _STONE)
    k.part("反射板")
    for i in range(max(2, round(w / 1000))):
        k.box(-w / 2 + w * (i + 0.5) / max(2, round(w / 1000)) - 50, -half * 0.45 - 12, 480, 100, 12, 60, ORANGE)
    k.part("支えの柱")
    n = max(1, round(w / 1500))
    for i in range(n + 1 if v["last"] else n):
        x = -w / 2 + w * i / n
        k.box(x - 30, 10, base, 60, 60, h - base, ZINC)
    k.part("パネル")
    n = max(1, round(w / 500))
    for i in range(n):
        k.box(-w / 2 + w / n * i + 3, -20, base + 10, w / n - 6, 27, h - base - 10, _COLORS[v["color"]])


def _sound(k, w, d, h, v):
    """防音パネル（横長のパネルを積み重ねる）"""
    k.part("支えの単管")
    for x in (-w / 2, w / 2) if v["last"] else (-w / 2,):
        for y in (90, 990):
            k.rod((x, y, -300), (x, y, h), 24.3, ZINC)
        for j in range(max(1, round(h / 1700))):
            z = (j + 0.9) * h / max(1, round(h / 1700))
            k.rod((x, 90, z), (x, 990, z), 24.3, ZINC)
        k.rod((x, 90, 100), (x, 990, h * 0.45), 24.3, ZINC)
    k.part("防音パネル")
    n, m = max(1, round(w / 1800)), max(2, round(h / 600))
    for i in range(n):
        for j in range(m):
            x, z = -w / 2 + w / n * i, h / m * j
            k.box(x + 4, -30, z + 3, w / n - 8, 75, h / m - 6, _COLORS[v["color"]])
            for r in range(1, 5):                               # 表のみぞ
                k.box(x + 40, -33, z + h / m * r / 5 - 6, w / n - 80, 4, 12, GRAY)
    k.words(v["name"], -w / 2 + 80, h * 0.5, w - 160, h * 0.12, -35, BLUE)


def _sheet(net):
    """防音シート（net=False）・防じんのあみのシート（net=True）を単管の枠に張る"""
    def _work(k, w, d, h, v):
        _braces(k, w, h, v["last"])
        color = {"グレー": (0.56, 0.60, 0.64), "白": WHITE, "青": (0.30, 0.50, 0.75), "緑": (0.36, 0.60, 0.42)}[v["color"]]
        n = max(1, round(w / 1800))
        for i in range(n):
            x = -w / 2 + w / n * i
            k.part("シート").box(x + 8, 8, 30, w / n - 16, 4, h - 40, color)
            k.part("ふちと金具")
            k.frame(x + 8, 30, w / n - 16, h - 40, 2, 45, 6, DARK)
            for j in range(max(3, round(h / 450)) + 1):
                z = 55 + (h - 90) * j / max(3, round(h / 450))
                for s in (x + 30, x + w / n - 30):
                    k.rod((s, -4, z), (s, 3, z), 16, ZINC)
            if net:
                k.part("あみ目")
                for j in range(1, round(h / 200)):
                    k.box(x + 55, 6, h * j / round(h / 200), w / n - 110, 2, 6, WHITE)
                for j in range(1, round(w / n / 200)):
                    k.box(x + w / n * j / round(w / n / 200), 6, 80, 6, 2, h - 140, WHITE)
        k.words(v["name"], -w / 2 + 120, h * 0.42, w - 240, h * 0.16, -1, WHITE if color != WHITE else BLUE)
    return _work


def _plywood(k, w, d, h, v):
    """合板と角材の塀"""
    k.part("角材")
    for x in (-w / 2 + 30, 0, w / 2 - 30) if v["last"] else (-w / 2 + 30, 0):
        k.box(x - 30, 0, -400, 60, 60, h + 380, (0.70, 0.54, 0.36))
        k.rod((x, 50, h * 0.7), (x, h * 0.45, 0), 24, (0.70, 0.54, 0.36))
    for z in (h * 0.1, h * 0.5, h * 0.88):
        k.box(-w / 2, 60, z, w, 40, 60, (0.70, 0.54, 0.36))
    k.part("合板")
    n = max(1, round(w / 900))
    for i in range(n):
        k.box(-w / 2 + w / n * i + 2, -12, 20, w / n - 4, 12, h - 20, (0.83, 0.68, 0.48) if i % 2 else (0.80, 0.64, 0.44))
    k.words(v["name"], -w / 2 + 80, h * 0.4, w - 160, h * 0.2, -14, DARK)


def _canopy(k, w, d, h, v):
    """歩道の上に、落下物よけの屋根（朝顔）が出た仮囲い"""
    _braces(k, w, h, v["last"])
    _flat(k, w, 0, h, _COLORS[v["color"]])
    out, up = d, d * 0.36
    k.part("屋根の支え")
    for x in (-w / 2 + 24, w / 2 - 24) if v["last"] else (-w / 2 + 24,):
        k.rod((x, 60, h - 100), (x, -out, h + up), 24.3, ZINC)
        k.rod((x, 60, h - 1000), (x, -out * 0.62, h - 100 + up * 0.62), 24.3, ZINC)
        k.rod((x, 60, h), (x, 60, h + up), 24.3, ZINC)
    k.part("落下物よけの板")
    n = max(1, round(w / 500))
    for i in range(n):
        x0, x1 = -w / 2 + w / n * i + 3, -w / 2 + w / n * (i + 1) - 3
        k.plate([(x0, 60, h - 70), (x1, 60, h - 70), (x1, -out, h + up + 30), (x0, -out, h + up + 30)], (0, 0, 8), ZINC)


def _lit(k, w, d, h, v):
    """上に照明の付いた仮囲い"""
    _braces(k, w, h, v["last"])
    _flat(k, w, 0, h, _COLORS[v["color"]])
    n = max(1, round(w / 1500))
    for i in range(n):
        x = -w / 2 + w * (i + 0.5) / n
        k.part("照明の腕").path([(x, 45, h * 0.9), (x, 45, h + 180), (x, -320, h + 230)], 14, DARK)
        k.part("照明").box(x - 170, -420, h + 170, 340, 130, 60, DARK)
        k.box(x - 150, -405, h + 162, 300, 100, 10, LAMP)
    k.words(v["name"], -w / 2 + 80, h * 0.42, w - 160, h * 0.2, -22, BLUE)


def _notices(k, w, d, h, v):
    """工事のお知らせをはる場所のある仮囲い"""
    _braces(k, w, h, v["last"])
    _flat(k, w, 0, h, _COLORS[v["color"]])
    x0, z0, wide, tall = -w / 2 + w * 0.08, h * 0.32, w * 0.84, h * 0.42
    k.part("お知らせの板").box(x0, -30, z0, wide, 8, tall, GREEN)
    k.words("工事のお知らせ", x0, z0 + tall - 170, wide, 140, -32, WHITE)
    k.part("はり紙")
    n = max(2, round(wide / 520))
    for i in range(n):
        p = wide / n
        x = x0 + p * i + 40
        k.box(x, -34, z0 + 50, p - 80, 3, tall - 260, WHITE)
        for j in range(4):
            k.box(x + 40, -36, z0 + 110 + (tall - 380) * j / 4, (p - 160) * (1 if j % 3 else 0.6), 2, 22, BLUE if j == 3 else GRAY)


# ---- 門
def _slide_gate(k, w, d, h, v):
    """横に引く門。レールの上を、骨組みの付いた扉が動く"""
    color = _COLORS[v["color"]]
    k.part("柱")
    for x in (-w / 2 - 150, w / 2):
        k.box(x, 40, 0, 150, 150, h + 100, GRAY)
    k.part("レール").box(-w / 2 - 150, -30, 0, 2 * w + 300, 60, 25, STEEL)
    x0 = w / 2 - 100 if v["open"] else -w / 2 - 40
    wide = w + 80
    k.part("扉のわく").frame(x0, 90, wide, h - 90, -25, 70, 50, ZINC)
    k.part("扉")
    n = max(2, round((wide - 140) / 500))
    for i in range(n):
        k.box(x0 + 70 + (wide - 140) * i / n + 2, -15, 160, (wide - 140) / n - 4, 20, h - 230, color)
    k.part("車輪")
    for i in range(4):
        x = x0 + wide * (i + 0.5) / 4
        k.rod((x, -18, 65), (x, 18, 65), 42, RUBBER)
    k.words(v["name"], x0 + 100, h * 0.42, wide - 200, h * 0.18, -17, BLUE)


def _curtain(k, w, d, h, v):
    """カーテンのように開けるシートの門"""
    k.part("柱")
    for x in (-w / 2 - 60, w / 2 + 60):
        k.rod((x, 0, -500), (x, 0, h + 150), 57, ZINC)
        k.rod((x, 0, h * 0.8), (x, 1200, 0), 24.3, ZINC)
    k.part("上のレール").box(-w / 2 - 120, -40, h + 60, w + 240, 80, 80, ZINC)
    color = {"青": (0.30, 0.50, 0.75), "白": WHITE, "緑": (0.36, 0.60, 0.42), "オレンジ": ORANGE}[v["color"]]
    k.part("シート")
    for s in (-1, 1):
        long = w * 0.14 if v["open"] else w / 2
        a = s * w / 2
        n = max(4, round(long / 160)) if not v["open"] else 10
        for i in range(n):
            x0, x1 = a - s * long * i / n, a - s * long * (i + 1) / n
            y0, y1 = (-35, 35) if i % 2 else (35, -35)
            k.plate([(x0, y0, 60), (x1, y1, 60), (x1, y1, h + 50), (x0, y0, h + 50)], (0, 4, 0), color)


def _shutter(k, w, d, h, v):
    """巻き上げシャッターの門"""
    color = _COLORS[v["color"]]
    k.part("柱")
    for x in (-w / 2 - 250, w / 2):
        k.box(x, -125, 0, 250, 250, h, GRAY)
    k.part("シャッターの箱").box(-w / 2 - 250, -300, h, w + 500, 600, 600, color)
    k.part("シャッター")
    low = h - 500 if v["open"] else 20
    n = max(2, round((h - low) / 110))
    for i in range(n):
        z = low + (h - low) * i / n
        k.box(-w / 2, -20 if i % 2 else -12, z, w, 30, (h - low) / n - 6, ZINC)
    k.box(-w / 2, -30, low - 15, w, 50, 60, DARK)
    k.words(v["name"], -w * 0.45, h + 130, w * 0.9, 340, -302, BLUE)


def _one_leaf(k, w, d, h, v):
    """片開きの小さなパネルの門"""
    color = _COLORS[v["color"]]
    k.part("柱")
    for x in (-w / 2 - 50, w / 2 + 50):
        k.rod((x, 0, -400), (x, 0, h + 60), 38, ZINC)
    k.part("扉のわく")
    if v["open"]:
        for z, t in ((80, 50), (h - 50, 50)):
            k.box(-w / 2 + 10, -w + 20, z, 40, w - 40, t, ZINC)
        k.part("扉").box(-w / 2 + 20, -w + 30, 130, 20, w - 60, h - 180, color)
    else:
        k.frame(-w / 2 + 10, 80, w - 20, h - 80, -20, 50, 40, ZINC)
        k.part("扉").box(-w / 2 + 60, -8, 130, w - 120, 16, h - 180, color)
        k.part("取っ手").box(w / 2 - 130, -55, h * 0.48, 40, 35, 180, DARK)
        k.words(v["name"], -w / 2 + 90, h * 0.62, w - 180, h * 0.16, -10, BLUE)


_W = ("color", "色", "Color", ["白", "アイボリー", "グレー", "緑", "青", "茶", "黒"])
_G = ("open", "開けた形", "Open", False)
_gear("hoarding", "仮囲い 波形の鋼板（高さ3m）", "Corrugated steel hoarding, 3 m", (3000, 1500, 3000), _hoarding(False), True, [_W, NAME + ("",)])
_gear("hoarding", "仮囲い 波形の鋼板（高さ2m）", "Corrugated steel hoarding, 2 m", (3000, 1000, 2000), _hoarding(False), True, [_W, NAME + ("",)])
_gear("hoarding", "仮囲い 平らなパネル（高さ3m）", "Flat panel hoarding, 3 m", (3000, 1500, 3000), _hoarding(True), True, [_W, NAME + ("",)])
_gear("hoarding", "仮囲い 上が透明なパネル（高さ3m）", "Hoarding with clear top, 3 m", (3000, 1500, 3000), _hoarding(True, True), True, [_W, NAME + ("",)])
_gear("hoarding", "仮囲い 木目のパネル", "Wood-look panel hoarding", (3000, 1500, 3000), _wood, True, [("tone", "木の色", "Wood tone", ["明るい木", "濃い木"]), NAME + ("",)])
_gear("hoarding", "仮囲い 緑の葉のパネル（緑化）", "Green wall hoarding", (3000, 1500, 3000), _leafy, True)
_gear("hoarding", "仮囲い 色の帯入りのパネル", "Hoarding with color bands", (3000, 1500, 3000), _banded, True, [("band", "帯の色", "Band color", ["青", "緑", "オレンジ", "黄", "赤", "茶"]), NAME + ("",)])
_gear("hoarding", "仮囲い 街並みの絵のパネル", "Hoarding with a town picture", (3000, 1500, 3000), _town, True, [NAME + ("",)])
_gear("hoarding", "仮囲い のぞき窓つき", "Hoarding with viewing windows", (3000, 1500, 3000), _window, True, [_W])
_gear("hoarding", "仮囲い 全面が透明（曲がり角の見通し）", "Fully clear hoarding for corners", (2000, 1500, 3000), _clear_all, True)
_gear("hoarding", "仮囲い 上があみ（風を通す）", "Hoarding with mesh top", (3000, 1500, 3000), _airy, True, [_W])
_gear("hoarding", "仮囲い 通用口つき", "Hoarding with a door", (3000, 1500, 3000), _with_door, True, [_W, _G])
_gear("hoarding", "仮囲い お知らせの板つき", "Hoarding with a notice board", (3000, 1500, 3000), _notices, True, [_W])
_gear("hoarding", "仮囲い 照明つき", "Hoarding with lights", (3000, 1500, 3000), _lit, True, [_W, NAME + ("",)])
_gear("hoarding", "仮囲い おもりで立てる置き型", "Hoarding on concrete weights", (3000, 1800, 3000), _on_blocks, True, [_W, NAME + ("",)])
_gear("hoarding", "仮囲い コンクリート防護柵の上", "Hoarding on concrete barriers", (3000, 600, 2800), _on_barrier, True, [_W])
_gear("hoarding", "仮囲い 落下物よけの屋根つき（朝顔）", "Hoarding with a protective canopy", (3000, 2000, 3000), _canopy, True, [_W])
_gear("hoarding", "防音パネル（高さ3.6m）", "Sound barrier panels, 3.6 m", (3600, 1000, 3600), _sound, True, [_W, NAME + ("",)])
_gear("hoarding", "防音パネル（高さ5.4m）", "Sound barrier panels, 5.4 m", (3600, 1000, 5400), _sound, True, [_W, NAME + ("",)])
_gear("hoarding", "防音シート（高さ3.4m）", "Sound barrier sheets, 3.4 m", (3600, 1500, 3400), _sheet(False), True, [("color", "色", "Color", ["グレー", "白", "青"]), NAME + ("",)])
_gear("hoarding", "あみのシート（高さ1.8m）", "Mesh sheet screen, 1.8 m", (3600, 900, 1800), _sheet(True), True, [("color", "色", "Color", ["青", "緑", "グレー", "白"]), NAME + ("",)])
_gear("hoarding", "合板の塀（高さ1.8m）", "Plywood hoarding, 1.8 m", (1800, 850, 1800), _plywood, True, [NAME + ("",)])
_gear("hoarding", "パネルゲート（幅7.2m）", "Panel gate, 7.2 m", (7200, 900, 4500), _panel_gate, False, [("color", "色", "Color", ["白", "アイボリー", "緑", "青"]), _G, NAME + ("○○工事",)])
_gear("hoarding", "パネルゲート（幅5.4m）", "Panel gate, 5.4 m", (5400, 900, 4500), _panel_gate, False, [("color", "色", "Color", ["白", "アイボリー", "緑", "青"]), _G, NAME + ("○○工事",)])
_gear("hoarding", "キャスターゲート（伸び縮みする門）", "Folding caster gate", (6000, 600, 1800), _folding, False, [("color", "色", "Color", ["銀", "オレンジ"])])
_gear("hoarding", "メッシュの両開き門", "Mesh swing gate", (6000, 300, 1800), _swing_gate, False, [_G])
_gear("hoarding", "横に引くゲート（幅6m）", "Sliding gate, 6 m", (6000, 200, 2500), _slide_gate, False, [_W, _G, NAME + ("",)])
_gear("hoarding", "シートゲート（カーテン式、幅6m）", "Curtain sheet gate, 6 m", (6000, 1200, 3500), _curtain, False, [("color", "色", "Color", ["青", "白", "緑", "オレンジ"]), _G])
_gear("hoarding", "シャッターゲート（幅5.4m）", "Roller shutter gate, 5.4 m", (5400, 600, 4500), _shutter, False, [_W, _G, NAME + ("○○工事",)])
_gear("hoarding", "片開きの小さな門（幅1.2m）", "Single leaf gate, 1.2 m", (1200, 100, 2000), _one_leaf, False, [_W, _G, NAME + ("",)])


# ---------------------------------------------------------------- 道路の保安
def _water_wall(k, w, d, h, v):
    """水を入れるバリケード（ウォーターバリケード）"""
    a, b = {"オレンジと白": (ORANGE, WHITE), "赤と白": (RED, WHITE), "緑と白": (GREEN, WHITE)}[v["color"]]
    k.part("本体")
    lows = [(-d / 2, 0), (-d / 2, h * 0.22), (-d * 0.22, h * 0.45), (-d * 0.16, h), (d * 0.16, h), (d * 0.22, h * 0.45), (d / 2, h * 0.22), (d / 2, 0)]
    k.plate([(-w / 2 + 8, y, z) for y, z in lows], (w - 16, 0, 0), a)
    k.part("帯").box(-w / 2 + 60, -d * 0.2 - 14, h * 0.60, w - 120, d * 0.4 + 28, h * 0.16, b)
    k.part("給水口").rod((-w * 0.25, 0, h), (-w * 0.25, 0, h + 25), 45, DARK)
    k.part("つなぎ").rod((w / 2, 0, h * 0.3), (w / 2, 0, h * 0.9), 22, DARK)


def _drum(k, w, d, h, v):
    """クッションドラム"""
    r = w / 2
    k.part("台").rod((0, 0, 0), (0, 0, 50), r, RUBBER)
    k.part("ドラム").rod((0, 0, 50), (0, 0, h), r * 0.92, ORANGE, r * 0.80)
    for t in (0.30, 0.62):
        q = r * (0.92 - 0.12 * t)
        k.part("反射の帯").rod((0, 0, 50 + (h - 50) * t), (0, 0, 50 + (h - 50) * (t + 0.14)), q + 3, WHITE, q - 0.014 * r + 3)
    k.part("ふた").rod((0, 0, h), (0, 0, h + 15), r * 0.5, ORANGE)


def _pole_cone(k, w, d, h, v):
    """視線誘導標（ポストコーン）"""
    k.part("台").rod((0, 0, 0), (0, 0, 30), w / 2, ORANGE)
    k.part("柱").rod((0, 0, 30), (0, 0, h), 40, ORANGE)
    k.part("反射の帯")
    for t in (0.55, 0.75, 0.90):
        k.rod((0, 0, h * t), (0, 0, h * t + 50), 42, WHITE)


def _h_guard(k, w, d, h, v):
    """H鋼の台の仮設ガードレール"""
    k.part("台のH鋼")
    for z in (0, 280):
        k.box(-w / 2, -150, z, w, 300, 15, STEEL)
    k.box(-w / 2, -5, 15, w, 10, 265, STEEL)
    k.part("柱")
    n = max(2, round(w / 2000))
    for i in range(n):
        k.rod((-w / 2 + w * (i + 0.5) / n, 0, 295), (-w / 2 + w * (i + 0.5) / n, 0, h), 57, WHITE)
    k.part("ビーム")
    z = h - 175
    for a, b, c in ((-0, 0, 60), (60, -45, 60), (120, -0, 110), (230, -45, 60), (290, 0, 60)):
        k.box(-w / 2, -75 + b, z - 175 + a, w, 6, c, WHITE)
    for a in (60, 120, 230, 290):
        k.box(-w / 2, -120, z - 175 + a - 2, w, 51, 4, WHITE)


def _robot(k, w, d, h, v):
    """旗を振る交通誘導の人形（自作の簡単な形）"""
    k.part("台").slab(w, d, 60, DARK)
    k.part("ズボン")
    for x in (-85, 85):
        k.rod((x, 0, 60), (x, 0, h * 0.47), 70, BLUE)
    k.part("上着").rod((0, 0, h * 0.45), (0, 0, h * 0.78), 165, BLUE, 185)
    k.part("安全チョッキ").rod((0, 0, h * 0.54), (0, 0, h * 0.58), 180, YELLOW)
    for s in (-1, 1):
        k.box(s * 100 - 25, -196, h * 0.56, 50, 12, h * 0.21, YELLOW)
    k.part("頭").rod((0, 0, h * 0.79), (0, 0, h * 0.91), 85, (0.93, 0.76, 0.62))
    k.part("ヘルメット").rod((0, 0, h * 0.90), (0, 0, h * 0.97), 125, WHITE, 70)
    k.part("うで").rod((-190, 0, h * 0.74), (-330, -180, h * 0.55), 48, BLUE)
    k.rod((190, 0, h * 0.74), (420, -140, h * 0.80), 48, BLUE)
    k.part("旗").rod((430, -145, h * 0.62), (430, -145, h * 1.02), 11, WOOD)
    k.box(430, -148, h * 0.84, 420, 6, 320, RED)


def _mirror(k, w, d, h, v):
    """仮設のカーブミラー"""
    k.part("台").slab(700, 700, 120, GRAY)
    k.part("柱").rod((0, 0, 120), (0, 0, h), 38, ORANGE)
    k.part("わく").rod((0, -40, h - w * 0.55), (0, -75, h - w * 0.55), w / 2, ORANGE)
    k.part("鏡").rod((0, -75, h - w * 0.55), (0, -82, h - w * 0.55), w / 2 - 35, GLASS)
    k.part("ひさし").box(-w * 0.35, -170, h - 40, w * 0.7, 140, 15, ORANGE)


def _stopper(k, w, d, h, v):
    k.part("車止め").plate([(-w / 2, -d / 2, 0), (-w / 2, -d * 0.3, h), (-w / 2, d * 0.3, h), (-w / 2, d / 2, 0)], (w, 0, 0), GRAY)
    k.part("反射板").box(-w * 0.35, -d * 0.36, h * 0.6, 70, 12, h * 0.3, YELLOW)
    k.box(w * 0.35 - 70, -d * 0.36, h * 0.6, 70, 12, h * 0.3, YELLOW)


def _chock(k, w, d, h, v):
    """タイヤの輪止め"""
    k.part("輪止め").plate([(-w / 2, -d / 2, 0), (-w / 2, d / 2, 0), (-w / 2, d / 2, h)], (w, 0, 0), YELLOW)
    k.part("持ち手").path([(-w * 0.25, d / 2, h * 0.7), (-w * 0.25, d / 2 + 40, h * 0.7), (w * 0.25, d / 2 + 40, h * 0.7), (w * 0.25, d / 2, h * 0.7)], 8, DARK)


_gear("road", "ウォーターバリケード（水入り）", "Water-filled barrier", (1500, 400, 800), _water_wall, True, [("color", "色", "Color", ["オレンジと白", "赤と白", "緑と白"])])
_gear("road", "クッションドラム", "Cushion drum", (600, 600, 850), _drum)
_gear("road", "ポストコーン（視線誘導標）", "Delineator post", (200, 200, 800), _pole_cone)
_gear("road", "仮設ガードレール（H鋼の台）", "Temporary guardrail on H-beam", (4000, 300, 1050), _h_guard, True)
_gear("road", "交通誘導の人形（旗振り）", "Flagger dummy", (650, 500, 1750), _robot)
_gear("road", "カーブミラー（仮設）", "Temporary traffic mirror", (600, 700, 2500), _mirror)
_gear("road", "車止め", "Wheel stop", (600, 150, 120), _stopper)
_gear("road", "タイヤの輪止め", "Wheel chock", (200, 260, 160), _chock)


# ---------------------------------------------------------------- 照明・信号・電気
def _balloon(k, w, d, h, v):
    """バルーン型の投光器"""
    k.part("三脚")
    for a in (90, 210, 330):
        k.rod((0, 0, 650), (w * 0.8 * math.cos(math.radians(a)), w * 0.8 * math.sin(math.radians(a)), 0), 17, DARK)
    k.part("柱").rod((0, 0, 300), (0, 0, h - w * 0.6), 24, ZINC)
    k.part("明かり")
    r, z = w / 2, h - w * 0.33
    rings = [(-0.62, 0.35), (-0.4, 0.8), (-0.1, 1.0), (0.2, 0.95), (0.45, 0.6), (0.6, 0.1)]
    for (a, p), (b, q) in zip(rings, rings[1:]):
        k.rod((0, 0, z + a * r), (0, 0, z + b * r), p * r, LAMP, q * r)


def _tower(k, w, d, h, v):
    """発電機付きの照明車（ライトタワー）"""
    k.part("台車").box(-w / 2, -d / 2, 350, w, d, 120, YELLOW)
    k.part("発電機").box(-w * 0.35, -d * 0.4, 470, w * 0.7, d * 0.8, 800, YELLOW)
    k.box(-w * 0.35 - 3, -d * 0.25, 640, 3, d * 0.5, 420, DARK)
    k.part("車輪")
    for s in (-1, 1):
        k.rod((0, s * (d / 2 + 10), 300), (0, s * (d / 2 + 150), 300), 290, RUBBER)
    k.part("アウトリガー")
    for sx in (-1, 1):
        for sy in (-1, 1):
            k.rod((sx * w * 0.48, sy * d * 0.45, 430), (sx * w * 0.62, sy * d * 0.75, 0), 28, STEEL)
    k.part("マスト")
    for i, r in enumerate((70, 55, 42)):
        k.rod((0, 0, 1270 + (h - 1500) * i / 3), (0, 0, 1270 + (h - 1500) * (i + 1) / 3), r, ZINC)
    k.part("ライト").rod((-700, 0, h - 230), (700, 0, h - 230), 30, STEEL)
    for x in (-600, -200, 200, 600):
        k.box(x - 170, -90, h - 220, 340, 120, 220, DARK)
        k.box(x - 150, -94, h - 205, 300, 4, 190, LAMP)


def _tripod_light(k, w, d, h, v):
    k.part("三脚")
    for a in (90, 210, 330):
        k.rod((0, 0, h * 0.6), (w * 0.55 * math.cos(math.radians(a)), w * 0.55 * math.sin(math.radians(a)), 0), 15, YELLOW)
    k.rod((0, 0, h * 0.4), (0, 0, h - 200), 17, ZINC)
    k.part("ライト").box(-w * 0.4, -60, h - 260, w * 0.8, 110, 260, DARK)
    k.box(-w * 0.36, -64, h - 240, w * 0.72, 4, 220, LAMP)


def _warning_lamp(k, w, d, h, v):
    """工事灯（保安灯）"""
    k.part("柱").rod((0, 0, 0), (0, 0, h - 160), 14, YELLOW)
    k.part("台").rod((0, 0, 0), (0, 0, 40), w / 2, RUBBER)
    k.part("灯具").rod((0, 0, h - 160), (0, 0, h - 120), 40, DARK)
    k.rod((0, 0, h - 120), (0, 0, h), 38, RED, 30)


def _signal(k, w, d, h, v):
    """工事用の信号機（片側交互通行）"""
    k.part("台").slab(w, d, 90, YELLOW)
    k.part("柱").rod((0, 0, 90), (0, 0, h - 950), 34, YELLOW)
    k.part("灯器").box(-210, -90, h - 950, 420, 170, 950, DARK)
    for i, color in enumerate((GREEN, RED) if v["lights"] == "青と赤" else (GREEN, YELLOW, RED)):
        n = 2 if v["lights"] == "青と赤" else 3
        z = h - 950 + 950 * (i + 0.5) / n
        k.part("明かり").rod((0, -91, z), (0, -97, z), 125, color)
        k.part("ひさし").box(-140, -210, z + 125, 280, 120, 12, DARK)
    k.part("残り時間の表示").box(-260, -80, h - 1330, 520, 130, 300, BLACK)
    k.words("45", -120, h - 1300, 240, 240, -82, RED)
    k.part("バッテリー").box(-w * 0.3, -d * 0.3, 90, w * 0.6, d * 0.6, 260, GRAY)


def _sign_car(k, w, d, h, v):
    """LEDの矢印板"""
    k.part("台")
    for x in (-w * 0.4, w * 0.4):
        k.box(x - 30, -d / 2, 0, 60, d, 60, DARK)
        k.rod((x, 0, 60), (x, 0, h - 100), 24, YELLOW)
    k.part("板").box(-w / 2, -30, h * 0.42, w, 60, h * 0.58, BLACK)
    k.part("矢印")
    z, s = h * 0.71, -1 if v["way"] == "左" else 1
    for i in range(5):
        for t in range(-4, 5):
            x = s * (-w * 0.34 + w * 0.16 * i - abs(t) * w * 0.022)
            k.rod((x, -31, z + t * h * 0.045), (x, -35, z + t * h * 0.045), 22, ORANGE)


def _generator(k, w, d, h, v):
    k.part("本体").box(-w / 2, -d / 2, 120, w, d, h - 120, {"黄": YELLOW, "青": BLUE, "白": WHITE, "オレンジ": ORANGE}[v["color"]])
    k.part("台").box(-w / 2, -d / 2, 0, w, 80, 120, DARK)
    k.box(-w / 2, d / 2 - 80, 0, w, 80, 120, DARK)
    k.part("空気の口")
    for i in range(6):
        k.box(w * 0.12, -d / 2 - 6, h * 0.35 + i * h * 0.07, w * 0.32, 6, h * 0.035, DARK)
    k.part("操作の面").box(-w * 0.42, -d / 2 - 6, h * 0.45, w * 0.28, 6, h * 0.35, GRAY)
    k.part("マフラー").rod((w * 0.3, d * 0.15, h), (w * 0.3, d * 0.15, h + 120), 45, STEEL)
    k.part("つり金具").path([(-60, 0, h), (-60, 0, h + 80), (60, 0, h + 80), (60, 0, h)], 12, STEEL)


def _panel_board(k, w, d, h, v):
    """仮設の分電盤"""
    k.part("柱")
    for x in (-w / 2 - 30, w / 2 + 30):
        k.rod((x, 60, -300), (x, 60, h + 100), 24.3, ZINC)
    for z in (h * 0.4, h):
        k.rod((-w / 2 - 130, 90, z), (w / 2 + 130, 90, z), 24.3, ZINC)
    k.part("盤").box(-w / 2, -d / 2, h * 0.36, w, d, h * 0.64, IVORY)
    k.box(-w / 2 + 25, -d / 2 - 8, h * 0.36 + 25, w - 50, 8, h * 0.64 - 50, IVORY)
    k.part("印").plate([(0, -d / 2 - 10, h * 0.62), (w * 0.16, -d / 2 - 10, h * 0.62), (w * 0.08, -d / 2 - 10, h * 0.72)], (0, 0, 0), YELLOW)
    k.words("分電盤", -w * 0.4, h * 0.80, w * 0.8, h * 0.09, -d / 2 - 10, RED)
    k.part("取っ手").box(w * 0.34, -d / 2 - 25, h * 0.62, 30, 17, 110, DARK)


def _camera(k, w, d, h, v):
    """見守りカメラとソーラーパネルの柱"""
    k.part("台").slab(w, d, 150, GRAY)
    k.part("柱").rod((0, 0, 150), (0, 0, h), 38, ZINC)
    k.part("カメラ").rod((0, 0, h - 150), (0, -300, h - 150), 18, ZINC)
    k.rod((0, -300, h - 160), (0, -300, h - 290), 75, WHITE)
    k.rod((0, -300, h - 290), (0, -300, h - 350), 65, DARK, 20)
    k.part("太陽電池").plate([(-350, -120, h - 900), (350, -120, h - 900), (350, 230, h - 500), (-350, 230, h - 500)], (0, -18, 20), (0.10, 0.16, 0.34))
    k.part("箱").box(-170, 45, h * 0.38, 340, 200, 450, WHITE)
    k.words("防犯カメラ作動中", -300, h * 0.32, 600, 110, -42, BLUE)


_gear("light", "バルーン投光器", "Balloon light", (900, 900, 3300), _balloon)
_gear("light", "照明車（ライトタワー）", "Light tower", (1900, 1300, 6500), _tower)
_gear("light", "三脚の投光器", "Tripod floodlight", (700, 700, 1800), _tripod_light)
_gear("light", "工事灯（保安灯）", "Warning lamp", (260, 260, 1000), _warning_lamp)
_gear("light", "工事用の信号機（片側交互通行）", "Work zone signal", (900, 800, 2600), _signal, False, [("lights", "明かり", "Lights", ["青と赤", "青・黄・赤"])])
_gear("light", "LEDの矢印板", "LED arrow board", (1200, 700, 1500), _sign_car, False, [("way", "向き", "Direction", ["右", "左"])])
_gear("light", "発電機", "Generator", (1550, 750, 1000), _generator, False, [("color", "色", "Color", ["黄", "青", "白", "オレンジ"])])
_gear("light", "仮設の分電盤", "Temporary power board", (600, 200, 1600), _panel_board)
_gear("light", "見守りカメラの柱（ソーラー）", "Security camera pole", (800, 800, 4000), _camera)


# ---------------------------------------------------------------- 安全・掲示
def _notice(k, w, d, h, v):
    """屋根付きの掲示板"""
    k.part("柱")
    n = max(1, round(w / 1800))
    for i in range(n + 1):
        x = -w / 2 + w * i / n
        k.rod((x, 0, -400), (x, 0, h), 24.3, ZINC)
        k.rod((x, 0, h * 0.7), (x, d, 0), 24.3, ZINC)
    k.part("板").box(-w / 2, -45, h * 0.30, w, 20, h * 0.58, (0.88, 0.92, 0.88))
    k.part("ひさし").plate([(-w / 2 - 60, -330, h - 40), (-w / 2 - 60, 120, h + 60), (-w / 2 - 60, 120, h + 80), (-w / 2 - 60, -330, h - 20)], (w + 120, 0, 0), GREEN)
    k.part("題").box(-w / 2, -48, h * 0.88, w, 23, h * 0.09, GREEN)
    k.words(v["name"], -w * 0.45, h * 0.89, w * 0.9, h * 0.07, -50, WHITE)
    k.part("はり紙")
    x, i = -w / 2 + 80, 0
    for wide, tall in ((594, 420), (420, 594), (420, 594), (841, 594), (500, 400), (500, 400), (420, 594), (594, 420), (841, 594)):
        if x + wide > w / 2 - 60:
            break
        k.box(x, -49, h * 0.30 + (h * 0.58 - tall) / 2, wide, 4, tall, (WHITE, (1.0, 0.97, 0.82), WHITE)[i % 3])
        k.box(x + 30, -50, h * 0.30 + (h * 0.58 + tall) / 2 - 90, wide - 60, 1, 45, (BLUE, RED, GREEN)[i % 3])
        x += wide + 70
        i += 1


def _platform(k, w, d, h, v):
    """朝礼台"""
    k.part("台").box(-w / 2, -d / 2, h - 60, w, d, 60, ZINC)
    for x in (-w / 2 + 20, w / 2 - 60):
        for y in (-d / 2 + 20, d / 2 - 60):
            k.box(x, y, 0, 40, 40, h - 60, ZINC)
    k.part("段").box(-300, d / 2, h * 0.45, 600, 260, 40, ZINC)
    for x in (-290, 250):
        k.box(x, d / 2 + 210, 0, 40, 40, h * 0.45, ZINC)
    k.part("手すり")
    for x in (-w / 2 + 40, w / 2 - 40):
        k.path([(x, d / 2 - 40, h), (x, d / 2 - 40, h + 850), (x, -d / 2 + 40, h + 850), (x, -d / 2 + 40, h)], 17, ZINC)
    k.part("題").box(-w / 2, -d / 2 - 12, h * 0.25, w, 12, h * 0.5, GREEN)
    k.words("安全第一", -w * 0.4, h * 0.30, w * 0.8, h * 0.4, -d / 2 - 14, WHITE)


def _fire_stand(k, w, d, h, v):
    """消火器と消火バケツの台"""
    k.part("台")
    for x in (-w / 2, w / 2 - 40):
        k.box(x, d / 2 - 40, 0, 40, 40, h, RED)
        k.box(x, -d / 2, 0, 40, d - 40, 40, RED)
    k.box(-w / 2, d / 2 - 30, h - 280, w, 20, 280, RED)
    k.box(-w / 2 + 40, -d / 2 + 40, 100, w - 80, d - 80, 25, RED)
    k.words("消火器", -w * 0.42, h - 250, w * 0.84, 210, d / 2 - 32, WHITE)
    k.part("消火器")
    for x in (-w * 0.28, -w * 0.02):
        k.rod((x, 0, 125), (x, 0, 520), 78, RED)
        k.rod((x, 0, 520), (x, 0, 580), 78, RED, 25)
        k.box(x - 70, -15, 590, 130, 30, 25, DARK)
        k.rod((x + 50, 0, 590), (x + 95, -20, 260), 9, DARK)
    k.part("バケツ")
    for z in (125,):
        k.rod((w * 0.28, 0, z), (w * 0.28, 0, z + 260), 105, RED, 140)


def _first_aid(k, w, d, h, v):
    """AED・救急箱の台"""
    k.part("台").box(-w / 2, -d / 2, 0, w, d, h * 0.55, WHITE)
    k.part("AED").box(-w * 0.4, -d * 0.4, h * 0.55, w * 0.8, d * 0.8, h * 0.28, ORANGE)
    k.words("AED", -w * 0.36, h * 0.60, w * 0.72, h * 0.17, -d * 0.4 - 2, WHITE)
    k.part("看板").box(-w / 2, d / 2 - 20, h * 0.55, w, 20, h * 0.45, WHITE)
    k.box(-w * 0.32, -d / 2 - 2, h * 0.24, w * 0.64, 2, h * 0.06, GREEN)
    k.box(-w * 0.07, -d / 2 - 3, h * 0.11, w * 0.14, 3, h * 0.32, GREEN)
    k.box(-w * 0.27, -d / 2 - 3, h * 0.215, w * 0.54, 3, h * 0.11, GREEN)
    k.words("救急", -w * 0.36, h * 0.86, w * 0.72, h * 0.11, d / 2 - 22, GREEN)


def _tool_check(k, w, d, h, v):
    """墜落制止用器具を試す台（ぶら下がり体験）"""
    k.part("わく")
    for x in (-w / 2, w / 2):
        k.rod((x, 0, 0), (x, 0, h), 24.3, ZINC)
        k.rod((x, -d / 2, 24), (x, d / 2, 24), 24.3, ZINC)
        for s in (-1, 1):
            k.rod((x, s * d / 2, 24), (x, 0, h * 0.55), 24.3, ZINC)
    k.rod((-w / 2 - 100, 0, h), (w / 2 + 100, 0, h), 24.3, YELLOW)
    k.part("ロープ").rod((0, 0, h - 24), (0, 0, h * 0.62), 9, RED)
    k.part("題").box(-w / 2, -30, h * 0.80, w, 6, 220, WHITE)
    k.words("墜落制止用器具　点検", -w * 0.46, h * 0.80 + 45, w * 0.92, 130, -32, BLUE)


def _flags(k, w, d, h, v):
    """安全旗の柱"""
    k.part("柱").rod((0, 0, 0), (0, 0, h), 38, ZINC, 25)
    k.part("台").slab(w, w, 200, GRAY)
    k.part("安全旗").box(38, -4, h - 1000, 1350, 8, 900, WHITE)
    k.box(38 + 675 - 110, -6, h - 800, 220, 12, 500, GREEN)
    k.box(38 + 675 - 250, -6, h - 660, 500, 12, 220, GREEN)


_gear("safety", "安全掲示板（屋根付き・幅5.4m）", "Safety notice board, 5.4 m", (5400, 900, 2400), _notice, False, [NAME + ("安全掲示板",)])
_gear("safety", "安全掲示板（屋根付き・幅3.6m）", "Safety notice board, 3.6 m", (3600, 900, 2400), _notice, False, [NAME + ("安全掲示板",)])
_gear("safety", "朝礼台", "Assembly platform", (1200, 900, 600), _platform)
_gear("safety", "消火器とバケツの台", "Fire extinguisher stand", (900, 400, 1200), _fire_stand)
_gear("safety", "AED・救急の台", "AED and first aid stand", (450, 350, 1400), _first_aid)
_gear("safety", "墜落制止用器具の点検台", "Harness check frame", (1800, 1200, 2300), _tool_check)
_gear("safety", "安全旗の柱", "Safety flag pole", (600, 600, 6000), _flags)


# ---------------------------------------------------------------- ごみ・水・洗車
def _skip(k, w, d, h, v):
    """産廃のコンテナ（脱着ボックス）"""
    color = {"緑": (0.16, 0.45, 0.30), "青": BLUE, "赤": RED, "グレー": GRAY}[v["color"]]
    t = 40
    k.part("箱").box(-w / 2, -d / 2, 150, w, d, 40, color)
    for a in ((-w / 2, -d / 2, w, t), (-w / 2, d / 2 - t, w, t), (-w / 2, -d / 2 + t, t, d - 2 * t), (w / 2 - t, -d / 2 + t, t, d - 2 * t)):
        k.box(a[0], a[1], 190, a[2], a[3], h - 190, color)
    k.part("補強")
    n = max(3, round(w / 600))
    for i in range(n + 1):
        for y in (-d / 2 - 50, d / 2):
            k.box(-w / 2 + (w - 60) * i / n, y, 150, 60, 50, h - 200, tuple(c * 0.85 for c in color))
    for y in (-d / 2 - 50, d / 2 - 0):
        k.box(-w / 2, y, h - 80, w, 50, 80, tuple(c * 0.85 for c in color))
    k.part("車輪")
    for y in (-d * 0.35, d * 0.35):
        for x in (-w * 0.4, w * 0.4):
            k.rod((x, y - 60, 80), (x, y + 60, 80), 80, DARK)
    k.part("名前の板").box(-w * 0.3, -d / 2 - 62, h * 0.42, w * 0.6, 12, h * 0.28, WHITE)
    k.words(v["name"], -w * 0.28, h * 0.45, w * 0.56, h * 0.22, -d / 2 - 63.5, BLACK)


def _sort_bins(k, w, d, h, v):
    """分別の置き場（板で仕切る）"""
    n = int(v["count"])
    names = ("木くず", "金属くず", "廃プラ", "石こうボード", "がれき", "混合")
    colors = ((0.60, 0.38, 0.18), (0.35, 0.45, 0.58), BLUE, (0.55, 0.36, 0.62), GRAY, DARK)
    k.part("仕切り").box(-w / 2, d / 2 - 30, 0, w, 30, h * 0.6, IVORY)
    for i in range(n + 1):
        k.box(-w / 2 + (w - 30) * i / n, -d / 2, 0, 30, d - 30, h * 0.6, IVORY)
    p = w / n
    for i in range(n):
        x = -w / 2 + p * i
        k.part("柱").rod((x + p / 2 - p * 0.35, d / 2 - 45, 0), (x + p / 2 - p * 0.35, d / 2 - 45, h), 17, ZINC)
        k.rod((x + p / 2 + p * 0.35, d / 2 - 45, 0), (x + p / 2 + p * 0.35, d / 2 - 45, h), 17, ZINC)
        k.part("分別の板").box(x + p * 0.1, d / 2 - 75, h * 0.72, p * 0.8, 12, h * 0.28, colors[i])
        k.words(names[i], x + p * 0.14, h * 0.76, p * 0.72, h * 0.20, d / 2 - 77, WHITE)


def _tank(k, w, d, h, v):
    """水のタンク"""
    r = min(w, d) / 2
    k.part("台").slab(w, d, 100, WOOD)
    k.part("タンク").rod((0, 0, 100), (0, 0, h - r * 0.35), r * 0.96, (0.92, 0.78, 0.30))
    k.rod((0, 0, h - r * 0.35), (0, 0, h - 60), r * 0.96, (0.92, 0.78, 0.30), r * 0.45)
    k.part("ふた").rod((0, 0, h - 60), (0, 0, h), r * 0.35, BLUE)
    k.part("蛇口").path([(0, -r * 0.9, 220), (0, -r - 90, 220), (0, -r - 90, 150)], 22, STEEL)


def _wheel_wash(k, w, d, h, v):
    """タイヤ洗浄機（乾式・湿式のめやすの形）"""
    k.part("本体")
    for s in (-1, 1):
        k.box(-w / 2, s * d * 0.36 - d * 0.12, 0, w, d * 0.24, h, YELLOW)
        for sx in (-1, 1):
            a = sx * w / 2
            y = s * d * 0.36 - d * 0.12
            k.plate([(a, y, 0), (a + sx * h * 3.2, y, 0), (a, y, h)], (0, d * 0.24, 0), GRAY)
    k.part("回転の筒")
    n = max(4, round(w / 260))
    for s in (-1, 1):
        for i in range(n):
            x = -w / 2 + w * (i + 0.5) / n
            k.rod((x, s * d * 0.36 - d * 0.10, h), (x, s * d * 0.36 + d * 0.10, h), 70, ZINC)
    k.part("水の箱").box(-w * 0.25, -d / 2 - 900, 0, w * 0.5, 700, 1000, BLUE)
    k.part("側板").box(-w / 2, d / 2 - 20, h, w, 20, 700, YELLOW)
    k.box(-w / 2, -d / 2, h, w, 20, 700, YELLOW)


def _bin(k, w, d, h, v):
    color = {"青": BLUE, "緑": GREEN, "赤": RED, "グレー": GRAY}[v["color"]]
    k.part("ごみ箱").plate([(-w * 0.42, -d * 0.42, 60), (w * 0.42, -d * 0.42, 60), (w * 0.42, d * 0.42, 60), (-w * 0.42, d * 0.42, 60)], (0, 0, h - 160), color)
    k.part("ふた").box(-w / 2, -d / 2, h - 100, w, d, 100, tuple(c * 0.85 for c in color))
    k.part("車輪").rod((-w * 0.42, d * 0.4, 60), (w * 0.42, d * 0.4, 60), 60, DARK)
    k.part("題").box(-w * 0.32, -d * 0.42 - 3, h * 0.45, w * 0.64, 3, h * 0.2, WHITE)
    k.words(v["name"], -w * 0.3, h * 0.47, w * 0.6, h * 0.16, -d * 0.42 - 4.5, BLACK)


_K = ("color", "色", "Color", ["緑", "青", "赤", "グレー"])
_gear("clean", "産廃コンテナ 8m³", "Waste container, 8 m³", (3650, 1900, 1450), _skip, False, [_K, NAME + ("混合廃棄物",)])
_gear("clean", "産廃コンテナ 4m³", "Waste container, 4 m³", (2800, 1650, 1150), _skip, False, [_K, NAME + ("木くず",)])
_gear("clean", "分別の置き場", "Sorting bays", (6000, 1800, 1900), _sort_bins, False, [("count", "区画の数", "Bays", ["4", "3", "5", "6", "2"])])
_gear("clean", "水のタンク 1m³", "Water tank, 1 m³", (1200, 1200, 1350), _tank)
_gear("clean", "タイヤの洗浄機", "Wheel washer", (3000, 3200, 350), _wheel_wash)
_gear("clean", "ごみ箱（ふた付き）", "Lidded bin", (600, 600, 1000), _bin, False, [("color", "色", "Color", ["青", "緑", "赤", "グレー"]), NAME + ("燃えるごみ",)])


# ---------------------------------------------------------------- 通路・足もと
def _steel_plate(k, w, d, h, v):
    k.part("敷鉄板").slab(w - 6, d - 6, h, (0.42, 0.40, 0.39))
    k.part("つり穴")
    for s in (-1, 1):
        k.rod((s * w * 0.42, 0, h), (s * w * 0.42, 0, h + 1), 35, BLACK)


def _mat(k, w, d, h, v):
    """歩行者通路のマット"""
    k.part("マット").slab(w, d, h, GREEN)
    k.part("線")
    for s in (-1, 1):
        k.box(-w / 2, s * (d / 2 - 60) - 25, h, w, 50, 1, YELLOW)


def _ramp(k, w, d, h, v):
    """段差をなくすスロープ"""
    k.part("スロープ").plate([(-w / 2, -d / 2, 0), (-w / 2, d / 2, 0), (-w / 2, d / 2, h)], (w, 0, 0), RUBBER)
    k.part("反射の線").plate([(-w / 2, d * 0.30, h * 0.80 + 2), (w / 2, d * 0.30, h * 0.80 + 2), (w / 2, d * 0.38, h * 0.88 + 2), (-w / 2, d * 0.38, h * 0.88 + 2)], (0, 0, 0), YELLOW)


def _roofed(k, w, d, h, v):
    """屋根付きの安全通路"""
    k.part("柱")
    for x in (-w / 2, w / 2) if v["last"] else (-w / 2,):
        for y in (-d / 2, d / 2):
            k.rod((x, y, 0), (x, y, h), 24.3, ZINC)
        k.rod((x, -d / 2 - 100, h), (x, d / 2 + 100, h), 24.3, ZINC)
    for y in (-d / 2, d / 2):
        for z in (h, h * 0.45, h * 0.25):
            k.rod((-w / 2, y, z), (w / 2, y, z), 24.3, ZINC)
    k.part("屋根").box(-w / 2, -d / 2 - 100, h + 25, w, d + 200, 35, WOOD)
    k.part("通路").box(-w / 2, -d / 2 + 60, 0, w, d - 120, 12, GREEN)


def _cable_cover(k, w, d, h, v):
    """電線の保護カバー"""
    k.part("カバー").plate([(-w / 2, -d / 2, 0), (-w / 2, -d * 0.2, h), (-w / 2, d * 0.2, h), (-w / 2, d / 2, 0)], (w, 0, 0), RUBBER)
    k.part("ふた").box(-w / 2, -d * 0.18, h, w, d * 0.36, 2, YELLOW)


def _step_bridge(k, w, d, h, v):
    """溝をわたる仮の橋（手すり付き）"""
    k.part("床").box(-w / 2, -d / 2, 0, w, d, h * 0.12, ZINC)
    k.part("手すり")
    for y in (-d / 2 + 20, d / 2 - 20):
        for z in (h, h * 0.55):
            k.rod((-w / 2, y, z), (w / 2, y, z), 21, YELLOW)
        for x in (-w / 2 + 20, 0, w / 2 - 20):
            k.rod((x, y, h * 0.12), (x, y, h), 21, YELLOW)
        k.box(-w / 2, y - 6, h * 0.12, w, 12, 100, YELLOW)


_gear("way", "敷鉄板 5×20（1.5×6.1m・厚さ22mm）", "Steel plate, 1.5 x 6.1 m", (6096, 1524, 22), _steel_plate, True)
_gear("way", "敷鉄板 5×10（1.5×3.0m・厚さ22mm）", "Steel plate, 1.5 x 3.0 m", (3048, 1524, 22), _steel_plate, True)
_gear("way", "歩行者通路のマット", "Pedestrian mat", (2000, 1000, 15), _mat, True)
_gear("way", "屋根付きの安全通路", "Covered walkway", (1800, 1200, 2200), _roofed, True)
_gear("way", "段差のスロープ", "Kerb ramp", (900, 450, 100), _ramp)
_gear("way", "電線の保護カバー", "Cable protector", (900, 500, 75), _cable_cover, True)
_gear("way", "溝をわたる仮の橋", "Temporary footbridge", (3000, 900, 1100), _step_bridge)

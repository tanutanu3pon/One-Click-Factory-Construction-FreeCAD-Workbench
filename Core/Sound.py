# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Sound.py
"""音の高さの計算"""
import math

from Core.Language import get_language

SHARPS = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
KANA = ("ド", "ド#", "レ", "レ#", "ミ", "ファ", "ファ#", "ソ", "ソ#", "ラ", "ラ#", "シ")
# 音階: (日本語, 英語, 始めの音からの半音の数)
SOLFA = ("Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Ti")
SCALES = (
    ("長音階（ドレミファソラシ）", "Major (do re mi fa so la ti)", (0, 2, 4, 5, 7, 9, 11)),
    ("ペンタトニック（ドレミソラ、どう吹いても合う）", "Major pentatonic (always sounds good)", (0, 2, 4, 7, 9)),
    ("自然短音階（さびしい感じ）", "Natural minor", (0, 2, 3, 5, 7, 8, 10)),
    ("沖縄（ドミファソシ）", "Okinawan (do mi fa so ti)", (0, 4, 5, 7, 11)),
    ("都節（レミ♭ソラシ♭のような和風）", "Japanese miyako-bushi", (0, 1, 5, 7, 8)),
    ("ブルース", "Blues", (0, 3, 5, 6, 7, 10)),
    ("半音階（すべての音）", "Chromatic (every semitone)", tuple(range(12))),
)


def note_name(midi, kana=False):
    """60 = C4（まん中のド）。kana = ドレミの名前（英語の画面では Do Re Mi）"""
    names = (SOLFA if get_language() == "English" else KANA) if kana else SHARPS
    return names[midi % 12] if kana else f"{names[midi % 12]}{midi // 12 - 1}"


def frequency(midi, a4=440.0):
    return a4 * 2 ** ((midi - 69) / 12.0)


def scale_notes(first, scale, count):
    steps = SCALES[scale][2]
    return [first + 12 * (i // len(steps)) + steps[i % len(steps)] for i in range(count)]


def sound_speed(celsius):
    """空気の中の音の速さ [mm/s]"""
    return 331300.0 * math.sqrt(1 + celsius / 273.15)


def cents(measured, wanted):
    return 1200 * math.log2(measured / wanted)


def stopped_pipe(freq, bore, end, celsius):
    """片側をふさいだ管の、中の長さ [mm]。end は開いた口の補正（内径の何倍か）"""
    return sound_speed(celsius) / (4 * freq) - end * bore


def corrected_end(freq, bore, end, celsius, off):
    """補正 end で作った管の音が off セントずれていたとき、次に使う補正"""
    quarter = sound_speed(celsius) / (4 * freq)
    return end + quarter * (2 ** (-off / 1200.0) - 1) / bore


# ---------------------------------------------------------------- 縦笛（指穴の位置）
END_OPEN = 0.3          # 笛の先の、開いた口の補正（内径の何倍か）


def window_length(bore, wide, high, wall):
    """歌口の窓を、同じ働きの管の長さに直した値 [mm]"""
    area = wide * high
    return math.pi * bore * bore / 4 / area * (0.6 * wall + 1.45 * math.sqrt(area / math.pi))


def _phase(wave, bore, wall, long, holes, opened):
    """先から窓までの、音の波の進み具合（ラジアン）。holes は先から順の [(位置, 直径), ...]、先から opened 個が開いている"""
    size = math.pi * bore * bore / 4
    at, angle = 0.0, wave * END_OPEN * bore
    for i, (x, d) in enumerate(holes):
        angle += wave * (x - at)
        at = x
        cot = math.cos(angle) / max(math.sin(angle), 1e-9)
        hole = math.pi * d * d / 4
        if i < opened:
            cot += hole / (size * wave * (wall + 0.75 * d))
        else:
            cot -= wave * hole * wall / size
        angle = math.atan2(1.0, cot)
    return angle + wave * (long - at)


def whistle(freqs, diameters, bore, wall, window, celsius):
    """freqs は、すべて押さえた音から順の周波数。戻り値: (窓の下の縁から先までの長さ, 先から順の穴の位置)"""
    speed = sound_speed(celsius)
    waves = [2 * math.pi * f / speed for f in freqs]
    long = math.pi / waves[0] - END_OPEN * bore - window
    spots = [math.pi / waves[0] - math.pi / w for w in waves[1:]]
    for _ in range(4):
        goal = math.pi - math.atan(waves[0] * window)
        for _ in range(3):                          # 押さえた穴も、わずかに音を下げるので、全体の長さも合わせる
            long += (goal - _phase(waves[0], bore, wall, long, list(zip(spots, diameters)), 0)) / waves[0]
        for k, wave in enumerate(waves[1:]):
            goal = math.pi - math.atan(wave * window)
            low, high = (spots[k - 1] if k else 0.0), long
            for _ in range(24):
                spots[k] = (low + high) / 2
                later = [max(x, spots[k]) for x in spots[k + 1:]]
                if _phase(wave, bore, wall, long, list(zip(spots[:k + 1] + later, diameters)), k + 1) > goal:
                    low = spots[k]                  # まだ低い: 穴を窓の方へ
                else:
                    high = spots[k]
    return long, spots


def whistle_tone(long, spots, diameters, bore, wall, window, celsius, opened):
    """できた笛の、先から opened 個を開けたときの周波数（検算用）"""
    speed, low, high = sound_speed(celsius), 50.0, 6000.0
    top = speed / (2 * max(long - (spots[opened - 1] if opened else 0), 1.0))
    high = min(high, top * 1.02)
    for _ in range(60):
        f = (low + high) / 2
        wave = 2 * math.pi * f / speed
        if _phase(wave, bore, wall, long, list(zip(spots, diameters)), opened) + math.atan(wave * window) < math.pi:
            low = f
        else:
            high = f
    return low


def finger_holes(freqs, bore, wall, window, celsius, reach, widest):
    """指が届きやすいように、穴の大きさを選ぶ。reach は指の間隔の理想、widest は指でふさげる穴の上限。戻り値: (長さ, 位置, 直径)"""
    count = len(freqs) - 1
    top = min(widest, bore * 0.75)
    sizes = [top * k for k in (0.5, 0.6, 0.7, 0.8, 0.9, 1.0)]
    hand = (count + 1) // 2                         # この番号の間は、左右の手の境目なので広くてよい

    def _cost(chosen):
        long, spots = whistle(freqs, chosen, bore, wall, window, celsius)
        total = 0.0
        for i, (a, b) in enumerate(zip(spots, spots[1:]), 1):
            gap = b - a
            total += (gap - reach) ** 2 * (1.0 if i != hand else 0.2) + 6 * max(reach * 0.78 - gap, 0) ** 2
        total += sum((top * 0.8 - d) ** 2 for d in chosen) * 0.6
        return total + 50 * max(spots[-1] - long + 25, 0) ** 2, long, spots

    chosen = [sizes[3]] * count
    best = _cost(chosen)
    for _ in range(3):
        before = best[0]
        for i in range(count):
            for d in sizes:
                if d == chosen[i]:
                    continue
                trial = chosen[:i] + [d] + chosen[i + 1:]
                found = _cost(trial)
                if found[0] < best[0] - 1e-6:
                    best, chosen = found, trial
        if before - best[0] < 0.5:
            break
    return best[1], best[2], chosen


# ---------------------------------------------------------------- カリンバ（片方を留めた金属の棒）
METALS = (("ステンレス", "Stainless steel", 193.0e9, 7930.0), ("ばね用の鋼・ピアノ線", "Spring steel / piano wire", 206.0e9, 7850.0),
          ("真ちゅう", "Brass", 103.0e9, 8500.0), ("アルミ", "Aluminium", 69.0e9, 2700.0))


def bar_length(freq, metal, thick, round_bar=False):
    """留めた所から先までの長さ [mm]。thick は、板なら厚み、丸棒なら直径 [mm]"""
    _, _, young, dense = METALS[metal]
    turn = thick / 4 if round_bar else thick / math.sqrt(12)
    return math.sqrt(1.8751 ** 2 / (2 * math.pi) * math.sqrt(young / dense) * 1000 * turn / freq)

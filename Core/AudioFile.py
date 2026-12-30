# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/AudioFile.py
"""録音した音（WAV）を読んで、波の大きさを取り出す。Windows では、マイクで録音もできる（FreeCAD がなくても動く）"""
import os
import struct

import numpy as np

LONGEST = 600           # 読む長さの上限（秒）


class AudioError(Exception):
    pass


def read_wav(data):
    """WAV の中身（bytes）を読む。戻り値: (1秒あたりの数, -1〜1 の並び)。壊れたファイルなら AudioError"""
    try:
        return _read_wav(data)
    except (struct.error, ValueError) as e:
        raise AudioError(f"broken file ({e})") from None


def _read_wav(data):
    """WAV の中身（bytes）を読む。戻り値: (1秒あたりの数, -1〜1 の並び)。左右の音は混ぜる"""
    if data[:4] not in (b"RIFF", b"RF64") or data[8:12] != b"WAVE":
        raise AudioError("not a WAV file")
    at, kind, sound = 12, None, None
    while at + 8 <= len(data):
        name, size = data[at:at + 4], struct.unpack_from("<I", data, at + 4)[0]
        body = at + 8
        if name == b"fmt ":
            code, channels, rate, _, block, bits = struct.unpack_from("<HHIIHH", data, body)
            if code == 0xFFFE and size >= 40:       # 拡張形式。本当の種類は、後ろに書いてある
                code = struct.unpack_from("<H", data, body + 24)[0]
            kind = code, channels, rate, block, bits
        elif name == b"data":
            sound = data[body:min(body + size, len(data))] if size != 0xFFFFFFFF else data[body:]
        at = body + size + (size & 1)
        if sound is not None and kind is not None:
            break
    if kind is None or sound is None:
        raise AudioError("no sound data")
    code, channels, rate, block, bits = kind
    if not channels or not rate or not block:
        raise AudioError("broken header")
    sound = sound[:min(len(sound) // block, rate * LONGEST) * block]
    if code == 1 and bits == 8:
        wave = np.frombuffer(sound, np.uint8).astype(np.float32) / 128.0 - 1.0
    elif code == 1 and bits == 16:
        wave = np.frombuffer(sound, "<i2").astype(np.float32) / 32768.0
    elif code == 1 and bits == 24:
        raw = np.frombuffer(sound, np.uint8).reshape(-1, 3).astype(np.int32)
        wave = ((raw[:, 0] << 8 | raw[:, 1] << 16 | raw[:, 2] << 24) >> 8).astype(np.float32) / 8388608.0
    elif code == 1 and bits == 32:
        wave = np.frombuffer(sound, "<i4").astype(np.float32) / 2147483648.0
    elif code == 3 and bits in (32, 64):
        wave = np.nan_to_num(np.frombuffer(sound, "<f%d" % (bits // 8)).astype(np.float32))
    else:
        raise AudioError(f"format {code}, {bits} bit")
    if not len(wave):
        raise AudioError("no sound data")
    return rate, wave.reshape(-1, channels).mean(axis=1)


def quiet_ends(rate, wave):
    """前後の無音を除いた範囲 (始まり, 終わり) [秒]"""
    size = max(rate // 50, 1)
    count = max(len(wave) // size, 1)
    level = np.abs(wave[:count * size].reshape(count, -1)).max(axis=1) if len(wave) >= size else np.abs(wave)
    loud = np.nonzero(level > max(level.max() * 0.06, 1e-4))[0]
    if not len(loud):
        return 0.0, len(wave) / rate
    return max(loud[0] - 1, 0) * size / rate, min((loud[-1] + 2) * size, len(wave)) / rate


def levels(rate, wave, start, stop, count, lift=0.7):
    """start〜stop 秒を count 個に分けた、音の大きさ（0〜1）。lift を小さくすると、小さい音も見えるようになる"""
    part = wave[max(int(start * rate), 0):max(int(stop * rate), int(start * rate) + 1)]
    if not len(part):
        return [0.0] * count
    marks = np.linspace(0, len(part), count + 1).astype(int)
    out = np.array([float(np.sqrt(np.mean(part[a:max(b, a + 1)] ** 2))) if a < len(part) else 0.0
                    for a, b in zip(marks, marks[1:])])
    top = out.max()
    return [0.0] * count if top <= 1e-9 else [float(x) for x in (out / top) ** lift]


# ---------------------------------------------------------------- マイクの録音（Windows に元からある機能を使う）
class Recorder:
    def __init__(self):
        self.on = False

    @staticmethod
    def usable():
        return os.name == "nt"

    @staticmethod
    def _call(text):
        import ctypes
        answer = ctypes.create_unicode_buffer(256)
        code = ctypes.windll.winmm.mciSendStringW(text, answer, 255, 0)
        if code:
            ctypes.windll.winmm.mciGetErrorStringW(code, answer, 255)
            raise AudioError(answer.value or f"MCI {code}")
        return answer.value

    def begin(self):
        self._call("open new type waveaudio alias ringrec")
        try:
            self._call("set ringrec time format ms bitspersample 16 channels 1 samplespersec 44100 bytespersec 88200 alignment 2")
            self._call("record ringrec")
        except AudioError:
            self._call("close ringrec")
            raise
        self.on = True

    def finish(self, path):
        """録音を止めて、path に保存する"""
        self.on = False
        try:
            self._call("stop ringrec")
            self._call(f'save ringrec "{path}"')
        finally:
            self._call("close ringrec")

    def cancel(self):
        if self.on:
            self.on = False
            try:
                self._call("close ringrec")
            except AudioError:
                pass

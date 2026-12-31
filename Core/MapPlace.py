# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/MapPlace.py
"""地図のアドレス（URL）や文字から、緯度・経度を読み取る。通信はしない"""
import re
import unicodedata
from urllib.parse import unquote_plus

NUMBER = r"([-+]?\d{1,3}(?:\.\d+)?)"
PAIR = NUMBER + r"\s*,\s*" + NUMBER
JAPAN = (20.0, 46.0, 122.0, 154.5)              # 南・北・西・東の端


class PlaceError(ValueError):
    """reason は short_link / not_found / range のどれか"""
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class Place:
    def __init__(self, center, pin=None, name=""):
        self.center, self.pin, self.name = center, pin, name


def in_japan(lat, lon):
    south, north, west, east = JAPAN
    return south <= lat <= north and west <= lon <= east


def _pair(found):
    lat, lon = float(found[0]), float(found[1])
    if not (abs(lat) <= 85.0 and abs(lon) <= 180.0):
        raise PlaceError("range")
    return lat, lon


def _degrees(text):
    """35°21'38.2"N 138°43'39.0"E の書き方"""
    found = re.findall(r"(\d{1,3})\s*[°度]\s*(?:(\d{1,2})\s*['′分]\s*)?(?:(\d{1,2}(?:\.\d+)?)\s*(?:\"|″|''|秒)\s*)?([NSEW])?", text)
    if len(found) != 2:
        return None
    out = [(int(d) + int(m or 0) / 60.0 + float(s or 0) / 3600.0) * (-1 if side in ("S", "W") else 1)
           for d, m, s, side in found]
    return _pair(out)


def read(text):
    """Googleマップ・地理院地図・OpenStreetMap のアドレスか、「緯度, 経度」を読む"""
    text = unicodedata.normalize("NFKC", str(text)).replace("、", ",").strip()
    if not text:
        raise PlaceError("not_found")
    if re.search(r"(maps\.app\.)?goo\.gl/", text):
        raise PlaceError("short_link")
    if re.search(r"https?://|google\.|maps\.", text):
        text = unquote_plus(text)
        name = re.search(r"/maps/place/([^/@]+)", text)
        name = name.group(1).strip() if name else ""
        if re.search(r"\d+\.\d+\s*,|°", name):            # 名前の代わりに座標が入っているとき
            name = ""
        pins = re.findall(r"!3d" + NUMBER + r"!4d" + NUMBER, text)
        pin = _pair(pins[-1]) if pins else None
        center = (re.search(r"@" + PAIR, text)
                  or re.search(r"[?&#](?:map=)?\d+(?:\.\d+)?/" + NUMBER + "/" + NUMBER, text)
                  or re.search(r"[?&](?:q|query|ll|sll|center|cbll|viewpoint|daddr|destination)=(?:loc:)?" + PAIR, text))
        if center:
            return Place(_pair(center.groups()), pin, name)
        if pin:
            return Place(pin, pin, name)
        raise PlaceError("not_found")
    marks = _degrees(text)
    if marks:
        return Place(marks)
    plain = re.fullmatch(r"\D{0,6}?" + NUMBER + r"\s*[°度]?\s*[,\s/]\D{0,6}?" + NUMBER + r"\s*[°度]?", text)
    if not plain:
        raise PlaceError("not_found")
    a, b = (float(v) for v in plain.groups())
    if in_japan(b, a):                                       # 経度・緯度の順に書かれている
        a, b = b, a
    return Place(_pair((a, b)))


def google_url(lat, lon):
    return f"https://www.google.com/maps/@{lat:.6f},{lon:.6f},13z"

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Survey.py
"""測量の計算（FreeCAD には依存しない）。座標は (北, 東, 高さ) で、単位は m

図面（平面直角座標など）の距離と、現地で光波測距儀が測る距離の関係:
    図面の距離 = 現地の水平距離 × 投影補正 R / (R + H + N) × 縮尺係数 m
式は「公共測量 作業規程の準則 付録6 計算式集」による。R = 6,370,000 m
"""
import csv
import io
import math
import re
import unicodedata

import Core.SimaFile as SimaFile
from Core.Language import names

EARTH = 6370000.0
REFRACTION = 0.133
A, FLAT = 6378137.0, 1.0 / 298.257222101

# 平面直角座標系の原点（平成14年国土交通省告示第9号）: 系の番号 → (緯度, 経度)
ZONES = {1: (33, 129.5), 2: (33, 131), 3: (36, 132 + 10 / 60), 4: (33, 133.5), 5: (36, 134 + 20 / 60), 6: (36, 136),
         7: (36, 137 + 10 / 60), 8: (36, 138.5), 9: (36, 139 + 50 / 60), 10: (40, 140 + 50 / 60), 11: (44, 140.25),
         12: (44, 142.25), 13: (44, 144.25), 14: (26, 142), 15: (26, 127.5), 16: (26, 124), 17: (26, 131),
         18: (20, 136), 19: (26, 154)}

# 都道府県: 日本語, 英語, 系, 代表の位置（都道府県庁か、その地方の主な市役所のおよその位置）
PLACES = [
    ("北海道（札幌・旭川など）", "Hokkaido (Sapporo)", 12, 43.064, 141.347),
    ("北海道（函館・小樽など西部）", "Hokkaido (Hakodate)", 11, 41.769, 140.729),
    ("北海道（釧路・帯広・北見など東部）", "Hokkaido (Kushiro)", 13, 42.985, 144.382),
    ("青森県", "Aomori", 10, 40.824, 140.740), ("岩手県", "Iwate", 10, 39.704, 141.153),
    ("宮城県", "Miyagi", 10, 38.269, 140.872), ("秋田県", "Akita", 10, 39.719, 140.102),
    ("山形県", "Yamagata", 10, 38.240, 140.363), ("福島県", "Fukushima", 9, 37.750, 140.468),
    ("茨城県", "Ibaraki", 9, 36.342, 140.447), ("栃木県", "Tochigi", 9, 36.566, 139.884),
    ("群馬県", "Gunma", 9, 36.391, 139.061), ("埼玉県", "Saitama", 9, 35.857, 139.649),
    ("千葉県", "Chiba", 9, 35.605, 140.123), ("東京都", "Tokyo", 9, 35.690, 139.692),
    ("東京都（小笠原）", "Tokyo (Ogasawara)", 14, 27.094, 142.192), ("神奈川県", "Kanagawa", 9, 35.448, 139.643),
    ("新潟県", "Niigata", 8, 37.902, 139.023), ("富山県", "Toyama", 7, 36.695, 137.211),
    ("石川県", "Ishikawa", 7, 36.595, 136.626), ("福井県", "Fukui", 6, 36.065, 136.222),
    ("山梨県", "Yamanashi", 8, 35.664, 138.568), ("長野県", "Nagano", 8, 36.651, 138.181),
    ("岐阜県", "Gifu", 7, 35.391, 136.722), ("静岡県", "Shizuoka", 8, 34.977, 138.383),
    ("愛知県", "Aichi", 7, 35.180, 136.907), ("三重県", "Mie", 6, 34.730, 136.509),
    ("滋賀県", "Shiga", 6, 35.005, 135.869), ("京都府", "Kyoto", 6, 35.021, 135.756),
    ("大阪府", "Osaka", 6, 34.686, 135.520), ("兵庫県", "Hyogo", 5, 34.691, 135.183),
    ("奈良県", "Nara", 6, 34.685, 135.833), ("和歌山県", "Wakayama", 6, 34.226, 135.168),
    ("鳥取県", "Tottori", 5, 35.504, 134.238), ("島根県", "Shimane", 3, 35.472, 133.051),
    ("岡山県", "Okayama", 5, 34.662, 133.935), ("広島県", "Hiroshima", 3, 34.396, 132.460),
    ("山口県", "Yamaguchi", 3, 34.186, 131.471), ("徳島県", "Tokushima", 4, 34.066, 134.559),
    ("香川県", "Kagawa", 4, 34.340, 134.043), ("愛媛県", "Ehime", 4, 33.842, 132.766),
    ("高知県", "Kochi", 4, 33.560, 133.531), ("福岡県", "Fukuoka", 2, 33.606, 130.418),
    ("佐賀県", "Saga", 2, 33.249, 130.299), ("長崎県", "Nagasaki", 1, 32.750, 129.868),
    ("熊本県", "Kumamoto", 2, 32.790, 130.742), ("大分県", "Oita", 2, 33.238, 131.613),
    ("宮崎県", "Miyazaki", 2, 31.911, 131.424), ("鹿児島県", "Kagoshima", 2, 31.560, 130.558),
    ("鹿児島県（奄美）", "Kagoshima (Amami)", 1, 28.377, 129.494),
    ("沖縄県（本島・久米島）", "Okinawa (Main Island)", 15, 26.212, 127.681),
    ("沖縄県（宮古）", "Okinawa (Miyako)", 16, 24.805, 125.281),
    ("沖縄県（八重山）", "Okinawa (Yaeyama)", 16, 24.341, 124.156),
    ("沖縄県（大東諸島）", "Okinawa (Daito)", 17, 25.829, 131.232),
]

# 海外の横メルカトル系の座標系: 日本語, 英語, 中央の経度, 縮尺係数, 東の座標に足してある数
NATIONS = [
    ("イギリス（British National Grid）", "UK: British National Grid", -2.0, 0.9996012717, 400000.0),
    ("アイルランド（ITM）", "Ireland: ITM", -8.0, 0.99982, 600000.0),
    ("ポーランド（PL-1992）", "Poland: PL-1992", 19.0, 0.9993, 500000.0),
    ("クロアチア（HTRS96/TM）", "Croatia: HTRS96/TM", 16.5, 0.9999, 500000.0),
    ("イスラエル（ITM）", "Israel: ITM", 35.2045169444, 1.0000067, 219529.584),
    ("ヨルダン（JTM）", "Jordan: JTM", 37.0, 0.9998, 500000.0),
    ("バングラデシュ（BTM）", "Bangladesh: BTM", 90.0, 0.9996, 500000.0),
    ("香港（HK1980）", "Hong Kong: HK1980", 114.1785555556, 1.0, 836694.05),
    ("台湾（TWD97 TM2）", "Taiwan: TWD97 TM2", 121.0, 0.9999, 250000.0),
    ("韓国（Korea 2000 統合）", "Korea: Korea 2000 Unified", 127.5, 0.9996, 1000000.0),
    ("ニュージーランド（NZTM2000）", "New Zealand: NZTM2000", 173.0, 0.9996, 1600000.0),
    ("コスタリカ（CRTM05）", "Costa Rica: CRTM05", -84.0, 0.9999, 500000.0),
]


class SurveyError(ValueError):
    """reason は same_station / same_back / empty / no_name のどれか"""
    def __init__(self, reason, name=""):
        super().__init__(reason)
        self.reason, self.name = reason, name


# ---------------------------------------------------------------- 縮尺係数
class Grid:
    """横メルカトル系の座標系。lon0 = 中央の経度、k0 = 中央での縮尺係数、east = 東の座標に足してある数"""
    def __init__(self, ja, en, lon0, k0, east=0.0, lat0=0.0):
        self.ja, self.en, self.lon0, self.k0, self.east, self.lat0 = ja, en, lon0, k0, east, lat0


def japan(zone):
    lat, lon = ZONES[zone]
    return Grid(f"平面直角座標系 第{zone}系", f"Japan Plane Rectangular CS, Zone {zone}", lon, 0.9999, 0.0, lat)


def utm(lat, lon):
    number = int(math.floor((lon + 180.0) / 6.0)) % 60 + 1
    if 56.0 <= lat < 64.0 and 3.0 <= lon < 12.0:            # ノルウェー南西部とスバールバルの例外
        number = 32
    elif 72.0 <= lat <= 84.0 and 0.0 <= lon < 42.0:
        number = 31 if lon < 9 else 33 if lon < 21 else 35 if lon < 33 else 37
    side = "N" if lat >= 0 else "S"
    return Grid(f"UTM {number}{side}", f"UTM {number}{side}", number * 6.0 - 183.0, 0.9996, 500000.0)


def gauss(lon, width):
    """縮尺係数 1 のガウス・クリューゲル（3度帯か6度帯）。ドイツ・中国・東欧などで使う"""
    middle = round(lon / 3.0) * 3.0 if width == 3 else math.floor(lon / 6.0) * 6.0 + 3.0
    return Grid(f"ガウス・クリューゲル {width}度帯（中央 {middle:g}°）", f"Gauss-Krueger {width}-degree (CM {middle:g})",
                middle, 1.0, 500000.0)


def nation(number):
    return Grid(*NATIONS[number])


def nearest_zone(lat, lon):
    """日本の場所から、いちばん近い都道府県の代表点の系を選ぶ"""
    def _far(place):
        return math.hypot(place[3] - lat, (place[4] - lon) * math.cos(math.radians(lat)))
    return min(PLACES, key=_far)[2]


def radius(lat):
    """緯度 lat での平均曲率半径"""
    e2 = FLAT * (2.0 - FLAT)
    return A * math.sqrt(1.0 - e2) / (1.0 - e2 * math.sin(math.radians(lat)) ** 2)


def offset(grid, lat, lon):
    """中央の子午線から東への座標（m）"""
    s = math.radians(lat)
    d = math.radians((lon - grid.lon0 + 180.0) % 360.0 - 180.0)
    e2 = FLAT * (2.0 - FLAT)
    e = math.sqrt(e2)
    t = math.sinh(math.atanh(math.sin(s)) - e * math.atanh(e * math.sin(s)))
    eta = math.atanh(math.sin(d) / math.sqrt(1.0 + t * t))
    xi = math.atan2(t, math.cos(d))
    n = FLAT / (2.0 - FLAT)
    a1, a2 = n / 2 - 2 * n * n / 3 + 5 * n ** 3 / 16, 13 * n * n / 48 - 3 * n ** 3 / 5
    a3 = 61 * n ** 3 / 240
    mean = A / (1 + n) * (1 + n * n / 4 + n ** 4 / 64)
    return grid.k0 * mean * (eta + sum(a * math.cos(2 * j * xi) * math.sinh(2 * j * eta)
                                       for j, a in ((1, a1), (2, a2), (3, a3))))


def line_scale(y1, y2, k0, r):
    """2点の間の縮尺係数。y は中央の子午線からの東の座標"""
    k = k0 * r
    square = (y1 * y1 + y1 * y2 + y2 * y2) / (6.0 * k * k)
    fourth = (y1 ** 4 + y1 ** 3 * y2 + y1 ** 2 * y2 ** 2 + y1 * y2 ** 3 + y2 ** 4) / (120.0 * k ** 4)
    return k0 * (1.0 + square + fourth)


def height_factor(height, geoid):
    """投影補正（標高による補正）"""
    return EARTH / (EARTH + height + geoid)


class Correction:
    """図面の距離を現地の距離に直す係数。grid と coords を渡すと、線ごとに図面の座標から縮尺係数を求める"""
    def __init__(self, scale=1.0, level=1.0, grid=None, lat=36.0):
        self.scale, self.level, self.grid, self.r = scale, level, grid, radius(lat)

    def of(self, a, b):
        if self.grid is None:
            return self.scale * self.level
        return line_scale(a[1] - self.grid.east, b[1] - self.grid.east, self.grid.k0, self.r) * self.level


# ---------------------------------------------------------------- 距離と角度
def azimuth(a, b):
    """方向角（北から右回り、度）"""
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 360.0


def distance(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def dms(angle):
    """度 → 123°04′05″（秒まで。360°になったら 0°に戻す）"""
    total = int(round(angle * 3600.0)) % (360 * 3600)
    return f"{total // 3600}°{total // 60 % 60:02d}′{total % 60:02d}″"


def observe(station, back, targets, fix, heights=None):
    """機械点からバック点を 0°に合わせ、右回りに測る角度と距離

    targets = [(名前, 点), ...]。heights = (器械高, 目標高) を渡すと、斜距離と天頂角も求める。
    戻り値: (バック点の結果, [対象点の結果, ...])
    """
    if distance(station, back) < 0.001:
        raise SurveyError("same_back")
    if not targets:
        raise SurveyError("empty")
    start = azimuth(station, back)

    def _one(name, p):
        plan = distance(station, p)
        if plan < 0.001:
            raise SurveyError("same_station", name)
        head = azimuth(station, p)
        factor = fix.of(station, p)
        field = plan / factor
        out = {"name": name, "point": p, "plan": plan, "field": field, "factor": factor, "azimuth": head,
               "angle": (head - start) % 360.0}
        if heights:
            rise = p[2] + heights[1] - station[2] - heights[0]
            drop = (1.0 - REFRACTION) * field * field / (2.0 * EARTH)     # 両差（球差と気差）
            out["slope"] = math.hypot(field, rise)
            out["zenith"] = 90.0 - math.degrees(math.atan2(rise - drop, field))
        return out

    return _one("", back), [_one(name, p) for name, p in targets]


def read_angle(text, decimal=False):
    """打ってある角度を度にする。読めなければ None
    45.30'15"、45°30′15″、45-30-15、45 30 15 のほか、数字だけの 45.3015 は、45°30′15″（decimal なら 45.3015°）と読む"""
    text = unicodedata.normalize("NFKC", str(text)).strip().replace("−", "-")
    sign = -1.0 if text.startswith("-") else 1.0
    text = text.lstrip("+-").strip()
    text = re.sub(r"^(\d+)\.(\d+)(?=\s*['′’分])", r"\1°\2", text)              # 45.30'15" の点は、度の印
    parts = re.findall(r"\d+(?:\.\d+)?|\.\d+", text)
    if not 1 <= len(parts) <= 3 or re.search(r"[^\d.\s°º度分秒'\"′″’”:\-]", text) or any("." in p for p in parts[:-1]):
        return None
    if len(parts) == 1 and not decimal and re.fullmatch(r"[\d.]+", text):
        whole, rest = f"{float(text):.6f}".split(".")
        parts = [whole, rest[:2], f"{rest[2:4]}.{rest[4:]}"]
    values = [float(p) for p in parts] + [0.0, 0.0]
    if values[1] >= 60 or values[2] >= 60:
        return None
    angle = values[0] + values[1] / 60.0 + values[2] / 3600.0
    return sign * angle if angle <= 360.0 else None


def locate(station, back, angle, length, fix, zenith=None, slope=False, heights=(0.0, 0.0)):
    """observe の逆。測った夾角と距離から、点の座標を求める。求められなければ None

    slope = length は斜距離（zenith が要る）。zenith がなければ高さは出ない（point の高さは機械点と同じ）。
    """
    if distance(station, back) < 0.001:
        raise SurveyError("same_back")
    if not length > 0 or (slope and zenith is None) or (zenith is not None and not 0.0 < zenith < 180.0):
        return None
    field, rise = length, None
    if zenith is not None:
        lean = 1.0 / math.tan(math.radians(zenith)) if abs(zenith - 90.0) > 1e-12 else 0.0
        bend = (1.0 - REFRACTION) / (2.0 * EARTH)                               # 両差（球差と気差）
        if slope:
            field = length * math.sin(math.radians(zenith))
            for _ in range(5):                  # 水平距離² + 高低差² = 斜距離² を解く
                rise = field * lean + bend * field * field
                field -= (field * field + rise * rise - length * length) / (2.0 * field + 2.0 * rise * (lean + 2.0 * bend * field))
        rise = field * lean + bend * field * field
    head = (azimuth(station, back) + angle) % 360.0
    north, east = math.cos(math.radians(head)), math.sin(math.radians(head))
    z = station[2] if rise is None else station[2] + heights[0] + rise - heights[1]
    factor = fix.of(station, station)
    for _ in range(4):                          # 縮尺係数は、求める点の位置でも少し変わる
        plan = field * factor
        point = (station[0] + north * plan, station[1] + east * plan, z)
        factor = fix.of(station, point)
    return {"point": point, "plan": plan, "field": field, "factor": factor, "azimuth": head, "angle": angle % 360.0,
            "level": rise is not None}


def measured_of(rows):
    """測った値の表（点名, 距離, 夾角, 天頂角）を読む。戻り値: (行の一覧, 表の情報)

    このツールが書き出した「測量計算書」なら、「測った距離」の入った行だけを読み、機械点なども返す。
    測った夾角が空なら、計算した夾角に合わせて測ったものとする。
    """
    rows = [[str(c).strip() for c in r] for r in rows]
    top = next((i for i, r in enumerate(rows) if names("測った距離 m", "Measured (m)") & set(r)
                and names("現地の距離 m", "Field dist. (m)") & set(r)), None)
    if top is None:
        out = []
        for r in rows:
            r = (r + ["", "", "", ""])[:4]
            if number(r[1]) is not None and r[2]:
                out.append((r[0] or f"M{len(out) + 1}", r[1], r[2], r[3]))
        return out, None

    def _column(ja, en):
        wanted = names(ja, en)
        return next((i for i, c in enumerate(rows[top]) if c in wanted), None)

    def _point(r):
        values = [number(c) for c in r[2:5]]
        return None if None in values[:2] else (r[1], (values[0], values[1], values[2] or 0.0))

    length, given = _column("測った距離 m", "Measured (m)"), _column("夾角（右回り）", "Angle (cw)")
    turned = _column("測った夾角", "Measured angle")
    out, targets, assumed = [], [], 0
    for r in rows[top + 1:]:
        spot = _point(r)
        if spot is None:
            continue
        targets.append(spot)
        if number(r[length]) is None:
            continue
        angle = r[turned] if turned is not None else ""
        assumed += not angle
        out.append((r[1], r[length], angle or r[given], ""))
    ends = {r[0]: _point(r) for r in rows[:top] if r[0] in ("機械", "ST", "後視", "BS")}
    return out, {"station": ends.get("機械") or ends.get("ST"), "back": ends.get("後視") or ends.get("BS"),
                 "targets": targets, "assumed": assumed, "facts": rows[top - 2][0]}


# ---------------------------------------------------------------- 座標の一覧を読む
def number(text):
    text = str(text).strip().replace(",", "").replace("，", "").replace("−", "-").replace("－", "-").replace("．", ".")
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


ROLES = {"機械点": "station", "機械": "station", "station": "station", "st": "station",
         "バック点": "back", "バック": "back", "後視": "back", "後視点": "back", "backsight": "back", "back": "back", "bs": "back"}


def _role(text):
    """役割の言葉 → station / back。別の言語で書かれた用紙にも合わせる"""
    if not text:
        return None
    return (ROLES.get(text.lower()) or ("station" if text in names("機械点", "Station") else None)
            or ("back" if text in names("バック点", "Backsight") else None))


def points_of(rows, roles=None):
    """表の行（点名, X, Y, Z, 役割）から [(名前, (北, 東, 高さ)), ...]。点名の列がなければ番号を付ける
    roles に空の辞書を渡すと、役割の書いてある点を {"station": 何番目, "back": 何番目} で入れる"""
    out, bare = [], False
    for cells in rows:
        cells = [str(c).strip() for c in cells]
        if not out and cells and re.match(r"(X|N|北)(?![A-Za-z])", unicodedata.normalize("NFKC", cells[0]), re.I) and len(cells) > 1 \
                and re.match(r"(Y|E|東)(?![A-Za-z])", unicodedata.normalize("NFKC", cells[1]), re.I):
            bare = True                         # 見出しが X, Y, Z で始まる、点名の列のない表
            continue
        if bare:
            cells = [""] + cells
        while cells and not cells[-1]:
            cells.pop()
        values = [number(c) for c in cells]
        if len(cells) >= 3 and values[1] is not None and values[2] is not None:
            role = _role(cells[4]) if len(cells) > 4 else None
            if roles is not None and role:
                roles[role] = len(out)
            out.append((cells[0] or f"P{len(out) + 1}",
                        (values[1], values[2], values[3] if len(values) > 3 and values[3] is not None else 0.0)))
        elif len(cells) == 2 and None not in values:
            out.append((f"P{len(out) + 1}", (values[0], values[1], 0.0)))
    if out and all("." in name and number(name) is not None for name, _p in out):
        raise SurveyError("no_name")            # X, Y, Z だけの表。X を点名と取り違えると、座標がずれる
    return out


def _decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    for code in ("utf-8-sig", "cp932"):
        try:
            return raw.decode(code)
        except UnicodeDecodeError:
            pass
    return raw.decode("cp932", errors="replace")


def rows_of(raw):
    """CSV・TXT（タブ、セミコロン、カンマ、空白の区切り）を、行ごとの一覧にする"""
    text = _decode(raw)
    lines = text.splitlines()
    mark = next((d for d in ("\t", ";", ",") if any(d in line for line in lines[:50])), None)
    if mark:
        return list(csv.reader(io.StringIO(text, newline=""), delimiter=mark))
    return [line.split() for line in lines]


def read_text(raw, roles=None):
    """SIMA（.sim）か、CSV・TXT の座標の一覧"""
    if SimaFile.is_sima(_decode(raw)):
        return [(name, (north, east, z or 0.0)) for name, north, east, z in SimaFile.read(raw).points]
    return points_of(rows_of(raw), roles)

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SiteKit.py
"""現場の設備の形を、箱・円柱・板の組み合わせで作る（FreeCAD には依存しない）

長さは mm。X = 幅（正面から見て右）、Y = 奥行き（正面は -Y）、Z = 高さ。原点は、底の中心。
同じ形を、見本の絵と立体の両方に使う。
"""
import math

import numpy as np

import Core.GlyphFont as GlyphFont
from Core.SignArt import nest

WHITE, IVORY, GRAY, DARK = (0.95, 0.95, 0.94), (0.90, 0.88, 0.80), (0.66, 0.68, 0.70), (0.25, 0.27, 0.30)
STEEL, ZINC, GLASS = (0.55, 0.58, 0.62), (0.78, 0.80, 0.82), (0.55, 0.75, 0.86)
BLACK, YELLOW, RED = (0.10, 0.10, 0.11), (1.0, 0.80, 0.0), (0.85, 0.10, 0.12)
BLUE, GREEN, ORANGE, PINK = (0.10, 0.35, 0.72), (0.10, 0.55, 0.32), (0.96, 0.45, 0.08), (0.93, 0.55, 0.66)
WOOD, RUBBER, LAMP = (0.76, 0.58, 0.38), (0.20, 0.20, 0.21), (1.0, 0.95, 0.65)

# 選べる言葉の英語
WORDS = {"白": "White", "アイボリー": "Ivory", "グレー": "Gray", "青": "Blue", "緑": "Green", "木目": "Wood", "黄": "Yellow", "赤": "Red", "オレンジ": "Orange", "ピンク": "Pink", "銀": "Silver",
         "茶": "Brown", "黒": "Black", "明るい木": "Light wood", "濃い木": "Dark wood", "男女共用": "Unisex", "男性用": "Men", "女性用": "Women", "オレンジと白": "Orange and white", "赤と白": "Red and white", "緑と白": "Green and white", "青と赤": "Green and red",
         "青・黄・赤": "Green, yellow and red", "右": "Right", "左": "Left"}

# モデル一覧に出る部品の名前の英語
PARTS = {
    "AED": "AED", "あみ": "Mesh", "あみのわく": "Mesh frame", "あみ目": "Mesh pattern", "いす": "Chair", "うで": "Arm", "おもり": "Weight", "お知らせの板": "Notice panel", "ごみ箱": "Trash bin",
    "しまの板": "Striped board", "せっけん": "Soap", "つなぎ": "Connector", "つなぎ目": "Joint", "つま先の板": "Toe board", "つり穴": "Lifting hole", "つり金具": "Lifting lug", "はり": "Beam",
    "はり紙": "Paper notice", "ひさし": "Canopy", "ふた": "Lid", "ふちと金具": "Rim and fittings", "わく": "Frame", "アウトリガー": "Outrigger", "エアコンの室外機": "Air conditioner outdoor unit",
    "カバー": "Cover", "カメラ": "Camera", "コンクリートのおもり": "Concrete weight", "コンクリートの防護柵": "Concrete barrier", "シャッター": "Shutter", "シャッターの箱": "Shutter box", "シート": "Sheet",
    "スロープ": "Ramp", "ズボン": "Trousers", "タンク": "Tank", "トラロープ": "Striped rope", "トラ柄の板": "Hazard-striped board", "ドア": "Door", "ドラム": "Drum", "バケツ": "Bucket",
    "バッテリー": "Battery", "パネル": "Panel", "ビーム": "Rail beam", "ピン": "Pin", "ヘルメット": "Helmet", "ベンチ": "Bench", "ホワイトボード": "Whiteboard", "マスト": "Mast", "マット": "Mat",
    "マフラー": "Muffler", "ライト": "Light", "レール": "Rail", "ロッカー": "Locker", "ロープ": "Rope", "三脚": "Tripod", "上のレール": "Top rail", "上着": "Jacket", "仕切り": "Partition",
    "便器": "Toilet bowl", "便槽と床": "Waste tank and floor", "側板": "Side panel", "分別の板": "Sorting sign", "単管": "Steel tube", "印": "Mark", "反射の帯": "Reflective band",
    "反射の線": "Reflective line", "反射板": "Reflector", "取っ手": "Handle", "台": "Stand", "台のH鋼": "H-beam base", "台車": "Cart", "合板": "Plywood", "名前の板": "Name plate",
    "回転の筒": "Rotating drum", "回転灯": "Beacon", "囲い": "Enclosure", "基礎のブロック": "Foundation block", "壁": "Wall", "外階段": "Outside stairs", "天幕": "Canopy top",
    "太陽電池": "Solar panel", "安全チョッキ": "Safety vest", "安全旗": "Safety flag", "室外機の台": "Outdoor unit stand", "屋根": "Roof", "屋根の支え": "Roof support", "帯": "Band", "床": "Floor",
    "床と屋根": "Floor and roof", "扉": "Gate", "扉のわく": "Gate frame", "手すり": "Handrail", "手洗い": "Hand basin", "持ち手": "Grip", "操作の面": "Control panel", "支えの単管": "Support tube",
    "支えの柱": "Support post", "敷鉄板": "Steel road plate", "斜めの棒": "Diagonal bar", "旗": "Flag", "明かり": "Lamp", "木目のパネル": "Wood-look panel", "本体": "Body", "机": "Desk",
    "板": "Board", "枠": "Frame", "柱": "Post", "柱と枠": "Posts and frame", "格子": "Grid", "棚": "Shelf", "残り時間の表示": "Countdown display", "段": "Step", "水の箱": "Water box",
    "水槽": "Water tank", "流し": "Sink", "消火器": "Fire extinguisher", "灯具": "Light fixture", "灯器": "Signal light", "灰皿": "Ashtray", "点検口": "Access hatch", "照明": "Lighting",
    "照明の腕": "Light arm", "発電機": "Generator", "盤": "Panel board", "目隠しの塀": "Privacy screen", "看板": "Sign", "矢印": "Arrow", "空気の口": "Air vent", "窓": "Window",
    "窓わく": "Window frame", "箱": "Box", "紙巻き": "Paper holder", "給水口": "Water inlet", "絵 丘": "Picture: hill", "絵 建物": "Picture: building", "絵 木": "Picture: tree", "線": "Line",
    "縦の棒": "Vertical bar", "脚": "Leg", "臭突（換気の筒）": "Vent pipe", "落下物よけの板": "Falling-object board", "葉": "Leaves", "蛇口": "Tap", "補強": "Brace", "角材": "Timber", "足": "Foot",
    "踏み台": "Step stool", "車止め": "Wheel stop", "車輪": "Wheel", "輪止め": "Wheel chock", "通路": "Walkway", "鏡": "Mirror", "長机": "Long table", "防音パネル": "Sound barrier panel",
    "階段の踏み台": "Stair tread", "頭": "Head", "題": "Title"
}

# 看板などに書く、はじめの言葉の英語
TITLES = {
    "資材置場": "Material yard", "○○工事　現場事務所": "Site Office", "喫煙所": "Smoking Area", "休憩所": "Rest Area", "安全掲示板": "Safety Board", "燃えるごみ": "Burnable", "木くず": "Wood waste",
    "作業員詰所": "Crew Room", "○○工事": "Project Name", "混合廃棄物": "Mixed waste", "警備": "Security", "現場事務所": "Site Office", "受付": "Reception", "詰所": "Site Hut", "倉庫": "Storage"
}


class Kit:
    """部品の集まり。parts = [(名前, 色, 種類, データ), ...]
    box: (x0, y0, z0, x1, y1, z1)、rod: (始点, 終点, 始点の半径, 終点の半径)、plate: (輪郭の点, [穴の点, ...], 厚さの向き)"""
    def __init__(self):
        self.parts = []
        self.name, self.shift = "", (0.0, 0.0, 0.0)

    def part(self, name):
        """これから作る部品の名前（モデル一覧に出る）"""
        self.name = name
        return self

    def _at(self, p):
        return tuple(a + b for a, b in zip(p, self.shift))

    def box(self, x, y, z, w, d, h, color):
        if min(w, d, h) > 1e-6:
            a = self._at((x, y, z))
            self.parts.append((self.name, color, "box", a + (a[0] + w, a[1] + d, a[2] + h)))

    def slab(self, w, d, h, color, z=0.0, x=0.0, y=0.0):
        """(x, y) を中心にした箱"""
        self.box(x - w / 2, y - d / 2, z, w, d, h, color)

    def rod(self, a, b, r, color, r2=None):
        if math.dist(a, b) > 1e-6 and r > 0:
            self.parts.append((self.name, color, "rod", (self._at(a), self._at(b), r, r if r2 is None else r2)))

    def path(self, points, r, color):
        for a, b in zip(points, points[1:]):
            self.rod(a, b, r, color)

    def plate(self, points, way, color, holes=()):
        self.parts.append((self.name, color, "plate", ([self._at(p) for p in points], [[self._at(p) for p in h] for h in holes], tuple(way))))

    def frame(self, x, z, w, h, y, t, d, color):
        """正面から見た四角い枠。t = 枠の太さ、d = 奥行き"""
        self.box(x, y, z, t, d, h, color)
        self.box(x + w - t, y, z, t, d, h, color)
        self.box(x + t, y, z, w - 2 * t, d, t, color)
        self.box(x + t, y, z + h - t, w - 2 * t, d, t, color)

    def words(self, text, x, z, w, h, y, color, back=False):
        """正面（-Y）から読める文字。枠 (x, z, w, h) に収める。back なら、うしろ（+Y）から読める"""
        font = GlyphFont.get("MPLUS1p-Bold.ttf")
        long = sum(font.letter(c)[0] for c in text)
        if not text.strip() or long <= 0:
            return
        size = min(h, w / long)
        at, base = x + (w - long * size) / 2, z + (h - size) / 2 + size * 0.12
        s = -1 if back else 1
        for c in text:
            step, loops = font.letter(c)
            for outer, holes in nest(loops):
                def _p(loop, at=at):
                    out = [((at + p[0] * size) if s > 0 else (2 * x + w - at - p[0] * size), y, base + p[1] * size) for p in loop]
                    return [p for p, q in zip(out, out[1:] + out[:1]) if math.dist(p, q) > 1e-3]
                self.plate(_p(outer), (0, 0, 0), color, [_p(q) for q in holes])
            at += step * size

    def stripes(self, a, b, r, colors, wide):
        """縞の棒"""
        size = math.dist(a, b)
        n = max(1, round(size / wide))
        for i in range(n):
            p, q = (tuple(u + (v - u) * t / n for u, v in zip(a, b)) for t in (i, i + 1))
            self.rod(p, q, r, colors[i % len(colors)])

    def add(self, other, x=0.0, y=0.0, z=0.0, turn=0.0):
        """ほかの部品の集まりを、Z のまわりに turn 度回して足す"""
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))

        def _p(p):
            return p[0] * c - p[1] * s + x, p[0] * s + p[1] * c + y, p[2] + z

        def _way(p):
            return p[0] * c - p[1] * s, p[0] * s + p[1] * c, p[2]

        for name, color, kind, data in other.parts:
            if kind == "box" and abs(s) > 1e-9:
                x0, y0, z0, x1, y1, z1 = data
                kind, data = "plate", ([_p(q) for q in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0))], [], (0, 0, z1 - z0))
            elif kind == "box":
                a, b = _p(data[:3]), _p(data[3:])
                data = tuple(min(u, v) for u, v in zip(a, b)) + tuple(max(u, v) for u, v in zip(a, b))
            elif kind == "rod":
                data = (_p(data[0]), _p(data[1])) + data[2:]
            else:
                data = ([_p(q) for q in data[0]], [[_p(q) for q in h] for h in data[1]], _way(data[2]))
            self.parts.append((name, color, kind, data))

    # ---- 大きさと、見本の絵
    def bounds(self):
        pts = [p for face in self.faces(8) for p in face[0]]
        return tuple(min(p[i] for p in pts) for i in range(3)) + tuple(max(p[i] for p in pts) for i in range(3))

    def faces(self, sides=12):
        """見本の絵に使う面: [(点の並び, 色, 穴), ...]"""
        out = []
        for _name, color, kind, data in self.parts:
            if kind == "box":
                x0, y0, z0, x1, y1, z1 = data
                for q in (((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)), ((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)),
                          ((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)), ((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)),
                          ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))):
                    out.append((list(q), color, []))
            elif kind == "rod":
                a, b, r, r2 = data
                size = math.dist(a, b)
                u = tuple((q - p) / size for p, q in zip(a, b))
                v = (u[1], -u[0], 0.0) if abs(u[2]) < 0.9 else (0.0, u[2], -u[1])
                k = math.hypot(*v)
                v = tuple(c / k for c in v)
                w = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
                one, two = ([tuple(p[i] + q * (v[i] * math.cos(t) + w[i] * math.sin(t)) for i in range(3)) for t in (math.tau * n / sides for n in range(sides))]
                            for p, q in ((a, r), (b, r2)))
                for i in range(sides):
                    j = (i + 1) % sides
                    out.append(([one[i], one[j], two[j], two[i]], color, []))
                out.append((two, color, []))
                out.append((one[::-1], color, []))
            else:
                points, holes, way = data
                out.append((points, color, holes))
                if any(abs(c) > 1e-9 for c in way):
                    top = [tuple(a + b for a, b in zip(p, way)) for p in points]
                    out.append((top, color, [[tuple(a + b for a, b in zip(p, way)) for p in h] for h in holes]))
                    for i in range(len(points)):
                        j = (i + 1) % len(points)
                        out.append(([points[i], points[j], top[j], top[i]], color, []))
        return out


def render(kit, w, h, turn=-32.0, tilt=22.0, back=(238, 242, 245)):
    """ななめ上から見た絵を、点ごとに手前の物を選んで描く。戻り値: 高さ × 幅 × 3 の配列（0〜255）"""
    k = 2                                                   # 2倍の大きさで描いてから縮める（線をなめらかにする）
    wide, tall = w * k, h * k
    a, b = math.radians(turn), math.radians(tilt)
    ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
    spin = np.array([[ca, -sa, 0.0], [sa * sb, ca * sb, cb], [sa * cb, ca * cb, -sb]])      # 右、上、奥
    faces = [(np.array(p, dtype=float) @ spin.T, color, [np.array(q, dtype=float) @ spin.T for q in holes], p) for p, color, holes in kit.faces()]
    image = np.empty((tall, wide, 3), dtype=float)
    image[:] = back
    if faces:
        every = np.vstack([f[0] for f in faces])
        low, high = every.min(axis=0), every.max(axis=0)
        scale = min((wide - 12 * k) / max(high[0] - low[0], 1.0), (tall - 12 * k) / max(high[1] - low[1], 1.0))
        middle = (low + high) / 2
        depth = np.full((tall, wide), np.inf)
        light = np.array((-0.35, -0.75, 0.56))
        for q, color, holes, flat in faces:
            real = np.array(flat, dtype=float)
            n = np.cross(real[1:-1] - real[0], real[2:] - real[0]).sum(axis=0)
            size = np.linalg.norm(n)
            if size < 1e-9:
                continue
            n = n / size
            shade = 0.62 + 0.38 * abs(float(n @ light))
            m = spin @ n                                    # 画面の向きの、面の傾き
            if abs(m[2]) < 1e-4:
                continue
            loops = [np.column_stack((wide / 2 + (p[:, 0] - middle[0]) * scale, tall / 2 - (p[:, 1] - middle[1]) * scale)) for p in [q] + holes]
            x0, y0 = np.maximum(np.floor(loops[0].min(axis=0)).astype(int), 0)
            x1, y1 = np.minimum(np.ceil(loops[0].max(axis=0)).astype(int) + 1, (wide, tall))
            if x1 <= x0 or y1 <= y0:
                continue
            xs, ys = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            inside = np.zeros(xs.shape, dtype=bool)
            for loop in loops:
                for (px, py), (qx, qy) in zip(loop, np.roll(loop, -1, axis=0)):
                    if py != qy:
                        inside ^= ((py > ys) != (qy > ys)) & (xs < (qx - px) * (ys - py) / (qy - py) + px)
            if not inside.any():
                continue
            far = q[0][2] - (m[0] * ((xs - wide / 2) / scale + middle[0] - q[0][0]) + m[1] * ((tall / 2 - ys) / scale + middle[1] - q[0][1])) / m[2]
            area = depth[y0:y1, x0:x1]
            inside &= far < area - 1e-6
            area[inside] = far[inside]
            image[y0:y1, x0:x1][inside] = [min(255.0, c * 255 * shade) for c in color]
    return image.reshape(h, k, w, k, 3).mean(axis=(1, 3)).round().astype(np.uint8)


class Item:
    """一覧の1つ。size = (幅, 奥行き, 高さ)、work(kit, 幅, 奥行き, 高さ, 設定) で形を作る
    line = 線に沿ってすき間なく並べる物か、facts = [(鍵, 日本語, 英語, 選べる言葉 か 真偽 か 文字), ...]"""
    def __init__(self, group, ja, en, size, work, line=False, extra=(), note=("", "")):
        self.group, self.ja, self.en, self.size, self.work, self.line, self.extra, self.note = group, ja, en, size, work, line, list(extra), note
        self.key = f"{group}:{ja}"

    def defaults(self):
        return {key: (value[0] if isinstance(value, (list, tuple)) else value) for key, _ja, _en, value in self.extra}

    def build(self, size=None, options=None):
        kit = Kit()
        v = self.defaults()
        v.update({k: x for k, x in (options or {}).items() if k in v})
        v["last"] = bool((options or {}).get("last", True))     # 列の終わりの柱も描くか
        self.work(kit, *(size or self.size), v)
        return kit

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/Scaffold.py
"""枠組足場（ビティ枠）を線に沿って割り付けて、部材の位置と数量を出す（形は作らない）

線は足場の中心線。長さの単位は mm。
枠・筋かい・布板の寸法は、日本で広く使われるインチ規格。質量は各社のカタログの値で、メーカーにより少し違う。
"""
import math

from Core.Language import tr as _t

# 建枠: (品番, 幅, 高さ, 質量)
FRAMES = (
    ("A-4055B", 1219.0, 1700.0, 16.0), ("A-3055A", 914.0, 1700.0, 13.1), ("A-6155A", 610.0, 1700.0, 12.5),
    ("A-405", 1219.0, 1524.0, 15.1), ("A-305", 914.0, 1524.0, 13.0), ("N-205", 610.0, 1524.0, 10.7),
    ("A-4064", 1219.0, 1930.0, 20.5), ("A-3064A", 914.0, 1930.0, 16.0),
)
SPANS = (1829.0, 1524.0, 1219.0, 914.0, 610.0)
BRACES = {1829: ("A-14", 4.2), 1524: ("A-11", 3.7), 1219: ("A-13", 3.3), 914: ("A-012", 2.9), 610: ("A-12", 2.6)}
WIDE = {1829: ("SKN-6", 17.6), 1524: ("SK-5", 13.6), 1219: ("SK-4", 11.3), 914: ("SK-3", 9.1), 610: ("SK-2", 6.9)}
HALF = {1829: ("SK-24", 9.1), 1524: ("SK-524", 7.5), 1219: ("SK-424", 6.4), 914: ("SK-324", 5.3), 610: ("SK-224", 4.2)}
RAILS = {1829: ("A-31", 2.2), 1524: ("A-32", 1.5), 1219: ("A-29", 1.2), 914: ("A-27", 0.9), 610: ("A-28", 0.6)}
# 下さん用の手すりと幅木。1829 以外の下さんと、1524・610 の幅木の質量は、長さから出した概算
LOWER = {1829: 1.9, 1524: 1.6, 1219: 1.3, 914: 1.0, 610: 0.6}
TOES = {1829: 5.5, 1524: 4.9, 1219: 4.2, 914: 3.5, 610: 2.8}
TIES = ((330, 520, "330～520", 1.4), (520, 720, "500～720", 1.8), (720, 920, "700～920", 2.5))
PIPES = (1000, 1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000, 5500, 6000)      # 単管の定尺
PLANKS = {1000: 4.0, 2000: 7.0, 3000: 10.0, 4000: 13.0}                          # 鋼製足場板 幅250
PIPE_KG = 2.73          # 単管 1 m の質量
COLLAR = 25.0           # 連結ピンのつば。枠を重ねると、1段で 枠の高さ + 25 になる
BRACE_PITCH = 1219.0    # 筋かいのピンの縦の間隔
TUBE = 48.6
POST = 42.7
FLOOR = 10.0            # 枠の上端から、床の上面まで
SOLE = 28.0             # 敷板の厚み（はじめの値）
SOLE_KG = 16.0          # 厚さ 28・長さ 4 m の敷板の質量（概算）
LOCKS = {1524: ("A-125", 331.5, 0.40), 1700: ("A-127A", 507.5, 0.50), 1930: ("A-126", 739.0, 0.68)}       # アームロック（通称ブーメラン）: 建枠の高さごとの (品番, 穴の間隔, 質量)
PLANK = 35.0            # 足場板の厚み
LAP = 200.0             # 角の足場板は、開口の寸法より、これ以上長い物を使う
CUT = 500.0             # 角の足場板の長さの刻み
REACH = 400.0           # 角の足場板が布板の上に乗る、一番長い所
CLEAR = 40.0            # 折れ点の内側で、柱どうしを離す長さ
SQUARE = math.radians(60)       # これ以上折れる角は、片方の枠を角まで通す
BUTT = 200.0            # 角まで通した枠と、突き当たる枠との、柱どうしの一番短いすき間
SIDE = 46.0             # 枠の柱の中心から、横に付ける単管の中心まで
JACK, LONG_JACK = 250.0, 400.0  # 普通のジャッキベース・ロングの、枠の下から出せる長さの目安
# 伸縮ブラケット（持送り枠）: (品番, 一番短い幅, 一番長い幅, 縦の寸法, 質量)。幅は、支柱から腕の先まで。数字は各社の資料から（2027年1月に調べた物）
BRACKETS = (("アルインコ DS35", "Alinco DS35", 354, 544, 300, 4.2), ("アルインコ DS57", "Alinco DS57", 554, 788, 350, 5.7), ("アルインコ DS71（幅広）", "Alinco DS71 (wide)", 820, 1050, 450, 6.5),
            ("HGB-500", "HGB-500", 320, 505, 300, 3.3), ("HGB-750", "HGB-750", 520, 755, 350, 4.2), ("HGB-1000（幅広）", "HGB-1000 (wide)", 785, 1005, 450, 6.4))
TIP_CLAMP = 0.4                 # ブラケットの先に手すり柱を付けるクランプの質量
WOOD = {1000: 4.0, 2000: 8.0, 3000: 12.0, 4000: 16.0}          # 合板足場板 28×240 の質量（概算）
WIRE_KG = 0.057                 # 番線 #10（φ3.2）0.9 m の質量
ARM = 42.0                      # ブラケットの腕の太さ
# アサガオ（防護棚）: (名前, 1スパンごとの部材 [(品名, 英語, 品番, 1スパンの数, 質量, スパンで長さが変わるか)], 支柱ごとの金具 [...], 万能板 (品名, 英語, 品番, 質量), 角のセット (品番, 質量))
# アルミ製は大同機械、鋼製は SK アサガオ・日建リースの部材表から（2027年1月に調べた物）
ASAGAO = (
    ("アルミ製", "Aluminium", (("アサガオのフレーム（斜材付き・左右）", "Catch fan frame with strut", "ALA1LSA / ALA2RSA", 2, 9.3, False), ("万能板受け（上）", "Panel holder, upper", "ALA318A", 1, 4.6, True),
                               ("万能板受け（下）", "Panel holder, lower", "ALA418A", 1, 5.4, True), ("万能板押え", "Panel clamp bar", "ALA518B", 1, 1.8, True), ("アサガオの振れ止め", "Catch fan sway brace", "ALA618A", 2, 2.1, True)),
     (("フレーム受け金具", "Frame mount", "ALA7A", 2.5), ("斜材受け金具", "Strut mount", "ALA8BS", 8.5)), ("万能板（FRP製）", "FRP panel", "ALAF1A", 5.0), ("アルミ朝顔", 100.9)),
    ("鋼製", "Steel", (("アサガオの主材（左右）", "Catch fan main bar", "SK23L / SK23R", 2, 7.64, False), ("アサガオの斜材", "Catch fan strut", "SKS3000", 2, 5.28, False), ("万能板受け L型", "Panel holder, L type", "", 1, 6.7, True),
                       ("万能板受け C型", "Panel holder, C type", "", 1, 5.0, True), ("万能板押え", "Panel clamp bar", "", 1, 4.4, True), ("アサガオの振れ止め", "Catch fan sway brace", "", 2, 2.7, True)),
     (("主材取付金具", "Main bar mount", "", None), ("斜材取付金具", "Strut mount", "", None)), ("万能板（鋼製）", "Steel panel", "BB-623", 12.2), ("SKコーナーアサガオ", 144.2)))
FAN = 2390.0                    # アサガオの主材の長さ
FAN_STRUT = (2200.0, 3000.0)    # 斜材が主材に付く所（根元から）と、斜材の長さ
MAX_PARTS = 1500                # スパン数 × 段数 の上限
MANY_PARTS = 300                # これを超えると、作るのに時間がかかる


def _table(*rows):
    """スパンの長い順の [(品番, 質量), ...] を、スパンをキーにした表にする"""
    return dict(zip((1829, 1524, 1219, 914, 610), rows))


class Maker:
    """メーカーごとの部材の表。メーカーを足すときは、同じ形の表を作って MAKERS に並べる
    ends = 妻側の幅木（枠の幅をキーにする）、rough = 質量がメーカーの資料になく、共通の値を使った表の名前"""
    def __init__(self, ja, en, frames, braces, wide, half, toes, ends, rough=()):
        self.ja, self.en, self.frames, self.braces, self.wide, self.half = ja, en, frames, braces, wide, half
        self.toes, self.ends, self.rails, self.lower, self.rough = toes, ends, RAILS, LOWER, rough


_TOES = {size: ("", kg) for size, kg in TOES.items()}
# 数字は、2026年12月に調べた各社の部材の表から。型の古い物・表面処理の違う物では、少し違う
MAKERS = (
    Maker("アルインコ", "Alinco",
          (("A-4055B", 1219.0, 1700.0, 15.6), ("A-3055A", 914.0, 1700.0, 13.7), ("A617FGX", 610.0, 1700.0, 11.1), ("A-405", 1219.0, 1524.0, 16.0),
           ("A-305", 914.0, 1524.0, 12.8), ("A-4064", 1219.0, 1930.0, 20.4), ("A-3064", 914.0, 1930.0, 16.0)),
          BRACES, _table(("TK518V", 13.5), ("TK515V", 11.5), ("TK512V", 9.0), ("TK509V", 7.0), ("TK506V", 4.8)),
          _table(("TK218V", 7.6), ("TK215V", 6.6), ("TK212V", 5.4), ("TK209V", 4.4), ("TK206V", 3.3)),
          _table(("HPX18L_AL", 5.7), ("HPX15L_AL", 4.8), ("HPX12L_AL", 4.0), ("HPX9L_AL", 3.1), ("HPX6L_AL", 2.3)),
          {1219: ("HPXT12", 3.6), 914: ("HPXT9", 2.9), 610: ("HPXT6", 2.4)}),
    Maker("光洋機械産業（KYC）", "KYC (Koyo Kikai Sangyo)",
          (("FT-1217DZ", 1219.0, 1700.0, 16.0), ("FT-917Z", 914.0, 1700.0, 14.0), ("FT-617AZ", 610.0, 1700.0, 10.5)),
          _table(("FX-1812", 4.0), ("FX-1512", 3.6), ("FX-1212", 3.2), ("FX-1209", 2.8), ("FX-1206", 2.5)),
          _table(("FSHR-1805C45", 14.0), ("FSHR-1505C45", 11.9), ("FSHR-1205C45", 9.8), ("FSHR-905C45", 7.9), ("FSHR-605C45", 5.9)),
          _table(("FSHR-1802C", 7.5), ("FSHR-1502C", 6.6), ("FSHR-1202C", 5.5), ("FSHR-902C", 4.6), ("FSHR-602C", 3.6)),
          _table(("HGL-1829N", 6.0), ("HGL-1524N", 5.2), ("HGL-1219N", 4.4), ("HGL-914N", 3.6), ("HGL-610N", 2.8)),
          {1219: ("HGT-1219", 4.0), 914: ("HGT-914", 3.5), 610: ("HGT-610", 3.0)}),
    Maker("日鉄建材（ビテイ）", "Nippon Steel Metal Products (Beatty)",
          (("A-4055B", 1219.0, 1700.0, 16.0), ("A-3055A", 914.0, 1700.0, 13.1), ("A-6117SN", 610.0, 1700.0, 12.5)),
          BRACES, _table(("SKN-6R", 16.2), ("SKN-5R", 13.9), ("SKN-4R", 11.6), ("SKN-3R", 9.3), ("SKN-2R", 6.9)),
          _table(("SKN-624R", 8.9), ("SKN-524R", 7.8), ("SKN-424R", 6.7), ("SKN-324R", 5.5), ("SKN-224R", 4.3)), _TOES, _TOES, ("frames", "braces", "toes")),
    Maker("", "", FRAMES, BRACES, {k: ("", kg) for k, (_c, kg) in WIDE.items()}, {k: ("", kg) for k, (_c, kg) in HALF.items()}, _TOES, _TOES, ("frames", "braces", "decks", "toes")),       # その他（名前を入れる）
)
# 数量表の「メーカー」の欄に、選んだメーカーを書く物。ほか（単管・ジャッキ・壁つなぎなど）は、共通の品番と質量で数えている
MADE = (("建枠", "Frame"), ("交さ筋かい", "Cross brace"), ("鋼製布板（床付き布枠）", "Steel deck"), ("幅木（L型）", "Toe board"), ("妻側の幅木", "End toe board"))     # メーカーで変わる部材


def maker_name(v):
    """設定で選んだメーカーの名前"""
    m = MAKERS[v.get("maker", 0)]
    return _t(m.ja, m.en) if m.ja else str(v.get("maker_name") or "").strip() or _t("メーカー未定", "Maker not decided")


PARTS = (       # (名前, 日本語, 英語, 色)
    ("Sole", "敷板", "Sole boards", (0.72, 0.53, 0.32)),
    ("Jack", "ジャッキベース", "Jack bases", (0.55, 0.57, 0.60)),
    ("Frame", "建枠", "Frames", (0.93, 0.70, 0.13)),
    ("Lock", "連結金具（ブーメラン）", "Arm locks", (0.95, 0.80, 0.10)),
    ("Brace", "交さ筋かい", "Cross braces", (0.62, 0.66, 0.70)),
    ("Deck", "布板", "Decks", (0.74, 0.77, 0.80)),
    ("Rail", "上さん・中さん・下さん", "Guardrails", (0.12, 0.47, 0.85)),
    ("Toe", "幅木", "Toe boards", (0.95, 0.85, 0.20)),
    ("Stair", "階段", "Stairs", (0.30, 0.72, 0.42)),
    ("Base", "根がらみ・幅止め", "Base ties", (0.60, 0.35, 0.75)),
    ("Joint", "つなぎの単管", "Connecting tubes", (0.90, 0.33, 0.20)),
    ("Plank", "つなぎの足場板", "Connecting planks", (0.98, 0.62, 0.35)),
    ("Tie", "壁つなぎ", "Wall ties", (0.86, 0.10, 0.12)),
    ("Bracket", "ブラケット", "Brackets", (0.55, 0.30, 0.12)),
    ("BracketDeck", "ブラケットの足場板", "Bracket planks", (0.80, 0.62, 0.38)),
    ("Wire", "番線", "Tie wires", (0.20, 0.20, 0.22)),
    ("BracketRail", "ブラケットの手すり", "Bracket guardrails", (0.12, 0.47, 0.85)),
    ("Asagao", "アサガオの骨組", "Catch fan frames", (0.70, 0.72, 0.75)),
    ("AsagaoPanel", "アサガオの万能板", "Catch fan panels", (0.93, 0.93, 0.86)),
    ("Strut", "控え（斜めのサポート）", "Raking struts", (0.10, 0.60, 0.60)),
)


class ScaffoldError(ValueError):
    pass


# ---------------------------------------------------------------- 線を、足場の並ぶ辺に直す
def _heading(a, b):
    return math.atan2(b[1] - a[1], b[0] - a[0])


def _bend(a, b):
    """向き a から b へ折れる角度（左が正）"""
    return (b - a + math.pi) % (2 * math.pi) - math.pi


def _walk(points, count):
    """線を count 等分した点"""
    steps = [0.0]
    for a, b in zip(points, points[1:]):
        steps.append(steps[-1] + math.dist(a[:2], b[:2]))
    out, i = [], 0
    for n in range(count + 1):
        s = steps[-1] * n / count
        while i < len(points) - 2 and steps[i + 1] < s:
            i += 1
        k = (s - steps[i]) / ((steps[i + 1] - steps[i]) or 1.0)
        out.append(tuple(p + (q - p) * k for p, q in zip(points[i], points[i + 1])))
    out[0], out[-1] = points[0], points[-1]
    return out


def _pull(turn, half):
    """折れ点から、足場の端まで下げる長さ"""
    return (half + POST / 2 + 4) * math.tan(abs(turn) / 2) + CLEAR


def _chords(points, main, half, loop=False):
    """曲線を、スパンが1つずつ入る短い直線に置き換える"""
    length = sum(math.dist(a[:2], b[:2]) for a, b in zip(points, points[1:]))
    least = 3 if loop else 1
    for size in [s for s in SPANS if s <= main]:
        for count in range(int(length / size), least - 1, -1):
            nodes = _walk(points, count)
            heads = [_heading(a, b) for a, b in zip(nodes, nodes[1:])]
            turns = [abs(_bend(a, b)) for a, b in zip(heads, heads[1:] + (heads[:1] if loop else []))]
            worst = _pull(max(turns), half) if turns and max(turns) < 2.5 else CLEAR
            if min(math.dist(a[:2], b[:2]) for a, b in zip(nodes, nodes[1:])) >= size + 2 * worst:
                return nodes
    if loop:
        raise ScaffoldError(_t("輪が小さすぎて、足場が入りません。", "The loop is too small for a scaffold."))
    return [points[0], points[-1]]


def straighten(points, closed, main, half):
    """点の並びを、足場を並べる辺の角の点にする。曲線は折れ線に直し、まっすぐな所の点は除く"""
    pts = [tuple(p) for p in points]

    def _segment(i):
        return pts[i % len(pts)], pts[(i + 1) % len(pts)]

    def _short(i):
        return math.dist(*(p[:2] for p in _segment(i))) <= main * 1.2

    def _soft(i):               # i 番の線と、その次の線が、なめらかにつながるか
        return abs(_bend(_heading(*_segment(i)), _heading(*_segment(i + 1)))) <= math.radians(25)

    if closed:
        breaks = [i for i in range(len(pts)) if not (_short(i - 1) and _short(i) and _soft(i - 1))]
        if not breaks:
            return _chords(pts + pts[:1], main, half, True)[:-1]
        pts = pts[breaks[0]:] + pts[:breaks[0]]
    count = len(pts) if closed else len(pts) - 1
    out, i = [pts[0]], 0
    while i < count:
        j = i
        while _short(i) and j + 1 < count and _short(j + 1) and _soft(j):
            j += 1
        part = [pts[k % len(pts)] for k in range(i, j + 2)]
        out += _chords(part, main, half)[1:] if j - i >= 2 else part[1:]
        i = j + 1
    if closed:
        out.pop()
    while len(out) > (3 if closed else 2):      # ほとんど折れていない点は除く
        for k in range(0 if closed else 1, len(out) if closed else len(out) - 1):
            a, b, c = out[k - 1], out[k], out[(k + 1) % len(out)]
            middle = (a[2] + (c[2] - a[2]) * math.dist(a[:2], b[:2]) / ((math.dist(a[:2], b[:2]) + math.dist(b[:2], c[:2])) or 1))
            if abs(_bend(_heading(a, b), _heading(b, c))) < math.radians(0.5) and abs(middle - b[2]) < 1.0:
                del out[k]
                break
        else:
            break
    return out


def fill(length, main, mixed=True, over=False):
    """length に入れるスパンの並び。over なら、length より長くなる一番短い並び"""
    small = [s for s in SPANS if s < main] if mixed else []
    best, most = None, int(length / main + 1e-9)
    for n in range(most + (1 if over else 0), max(-1, most - 3), -1):
        queue = [[]]
        for _ in range(4 if small else 1):
            following = []
            for extra in queue:
                rest = length - n * main - sum(extra)
                if (rest <= 1e-6) if over else (rest >= -1e-6):
                    cost = abs(rest) + 90 * len(extra)
                    if best is None or cost < best[0] - 1e-6:
                        best = (cost, [main] * n + extra)
                following += [extra + [s] for s in small if not extra or s <= extra[-1]]
            queue = following
    return best[1] if best else []


# ---------------------------------------------------------------- 定尺から取る
def cut_pipe(length):
    """必要な長さから、使う単管の定尺の一覧（6 m を超えるときは、つないで使う）"""
    out = []
    while length > PIPES[-1]:
        out.append(5000)
        length -= 5000
    return out + [next(p for p in PIPES if p >= length - 1e-6)]


def corner_planks(length, lap=0.0):
    """角に使う足場板の長さの一覧。50 cm 刻みで、length 以上の一番短い物（0.5 m の板は手に入りにくいので、1 m で代用する）。4 m を超えるときは、lap だけ重ねて足す"""
    out = []
    while length > 4000 + 1e-6:
        out.append(4000)
        length -= 4000 - lap
    return out + [int(max(2, math.ceil((length - 1e-6) / CUT)) * CUT)]


# ---------------------------------------------------------------- 多角形
def _clip(poly, normal, low, high):
    """凸多角形のうち、normal の向きの座標が low 〜 high の部分"""
    for sign, limit in ((1, low), (-1, -high)):
        out = []
        for p, q in zip(poly, poly[1:] + poly[:1]):
            a, b = (sign * (r[0] * normal[0] + r[1] * normal[1]) - limit for r in (p, q))
            if a >= 0:
                out.append(p)
            if (a > 0 > b) or (a < 0 < b):
                k = a / (a - b)
                out.append((p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k))
        poly = out
        if len(poly) < 3:
            return []
    return poly


def _reach(poly, way):
    values = [p[0] * way[0] + p[1] * way[1] for p in poly]
    return min(values), max(values)


# ---------------------------------------------------------------- 足場
class Run:
    """まっすぐに並ぶ枠。ends = 両端の種類（free: 線の端、pass: 角まで通した端、butt: 突き当たる端、direct: 次の枠とまっすぐつなぐ端）"""
    def __init__(self, side, start, origin, heading, spans, grounds, ends):
        self.side, self.start, self.origin, self.heading, self.spans, self.ends = side, start, origin, heading, spans, ends
        self.free = tuple(e in ("free", "pass") for e in ends)
        self.xs = [0.0]
        for s in spans:
            self.xs.append(self.xs[-1] + s)
        self.grounds = grounds
        self.u = (math.cos(heading), math.sin(heading))
        self.n = (-self.u[1], self.u[0])

    @property
    def length(self):
        return self.xs[-1]

    def at(self, x, y=0.0):
        return (self.origin[0] + self.u[0] * x + self.n[0] * y, self.origin[1] + self.u[1] * x + self.n[1] * y)


class Stair:
    """1か所の階段。奇数の段は one、偶数の段は two のスパンに付ける。way = 奇数の段で上る向き（線の進む向きが 1）。
    door = 地面から人が入るスパン（1段目の外側の筋かいを付けない）。足場の端から入るときは None"""
    def __init__(self, run, one, two, way, door):
        self.run, self.one, self.two, self.way, self.door = run, one, two, way, door

    def at(self, k):
        """k 段目の (スパンの番号, 上る向き)"""
        if self.one == self.two or k % 2:
            return self.one, self.way
        return self.two, -self.way

    def side(self, k):
        """k 段目を付ける側。1 = 足場の外側、-1 = 建物の側

        同じ側に続けると、上り切って進んだ所に次の段の階段の裏があり、頭をぶつける。そこで、1段ごとに入れ替える。
        同じスパンに重ねるときは、上り口へ戻る床が要るので、入れ替えない"""
        return 1 if self.one == self.two or k % 2 else -1


def clamp_shape(x, y, z, heading=0.0, free=False):
    """クランプの形。(x, y, z) は、つかむ単管の中心。free なら自在クランプ（短い円柱）、そうでなければ直交クランプ（角ばった箱）。
    終わりの "clamp" は、クランプを描かない設定のときに見分ける印"""
    c, s = math.cos(heading), math.sin(heading)
    if free:
        return "pipe", (x - c * 5, y - s * 5, z - 45), (x + c * 5, y + s * 5, z + 45), 84.0, "clamp"
    return "prism", [(x + c * a - s * b, y + s * a + c * b) for a, b in ((-30, -40), (30, -40), (30, 40), (-30, 40))], z - 40, 80.0, "clamp"


def _toe_spec(table, key):
    return f"{table[key][0]}（L={key}, H=150）" if table[key][0] else f"L={key}, H=150"


class Scaffold:
    """1本の線の足場。v = 設定（MakeScaffold の get_values）"""
    def __init__(self, points, closed, v):
        self.v, self.closed = v, closed
        self.maker = MAKERS[v.get("maker", 0)]
        self.frame = self.maker.frames[v["frame"]]
        _, self.width, self.height, _ = self.frame
        self.half = self.width / 2
        self.pitch = self.height + COLLAR
        self.lifts = v["lifts"]
        self.units, self.tags, self.mark, self.amounts, self.notes = [], [], 0, {}, []
        self.nodes = straighten(points, closed, v["span"], self.half)
        self._arrange()
        inside = 1 if sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(self.nodes, self.nodes[1:] + self.nodes[:1])) > 0 else -1
        self.wall = {"left": 1, "right": -1}.get(v["wall"], inside if closed else 1)     # 建物の側（左が 1）
        grounds = [g for r in self.runs for g in r.grounds]
        self.low, self.high = min(grounds), max(grounds)
        self.level = self.high + v["sole"] + v["jack"]      # 一番下の枠の下端 = 地面 + 敷板の厚み + ジャッキの出
        self.top = self.floor(self.lifts) - self.low
        self.frames = sum(len(r.xs) for r in self.runs if r.spans)
        self.bays = sum(len(r.spans) for r in self.runs)
        self.length = sum(r.length for r in self.runs)
        self.line = sum(math.dist(a[:2], b[:2]) for a, b in self._sides())

    def _sides(self):
        return list(zip(self.nodes, self.nodes[1:] + (self.nodes[:1] if self.closed else [])))

    def floor(self, k):
        """k 段目の枠の上に張る床の高さ"""
        return self.level + (k - 1) * self.pitch + self.height + FLOOR

    # ------------------------------------------------------------ 割付
    def _corner_bay(self, turn):
        """角まで通す枠の、角に置くスパン。突き当たる足場の幅が入る、一番短い物"""
        need = self.width / math.sin(abs(turn)) - 40
        return next((s for s in reversed(SPANS) if s >= need), None)

    def _limit(self, kind, turn):
        """辺の端の点から、枠を置き始める所まで。角まで通すときは、点の先へ出る（負の値）"""
        if kind == "free":
            return 0.0
        if kind == "direct":
            return _pull(turn, self.half)
        if kind == "pass":
            return -self.half / math.tan(abs(turn) / 2)
        return (self.half + BUTT + self.half * abs(math.cos(turn))) / math.sin(abs(turn))

    def _fit(self, i, kinds):
        """i 番の辺の割付。戻り値: (悪さ, [(始まり, スパンの一覧), ...])。できなければ None"""
        v, size = self.v, self.sizes[i]
        turns = (self.turns[i], self.turns[i + 1])
        low, high = (self._limit(k, t) for k, t in zip(kinds, turns))
        fixed = [self._corner_bay(t) if k == "pass" else None for k, t in zip(kinds, turns)]
        head, tail = [fixed[0]] if fixed[0] else [], [fixed[1]] if fixed[1] else []
        room = size - low - high - sum(head + tail)
        if room < -1e-6:
            if kinds != ("butt", "butt"):
                return None
            room = -1.0
        spans = fill(room, v["span"], v["mixed"], v["over"] and "free" in kinds) if room >= 0 else []
        if not head + spans + tail:
            if kinds != ("butt", "butt"):
                return None
            gaps = [self._cross_length(i, y) for y in (self.half, -self.half)]
            return (400.0, []) if min(gaps) >= 100 else None       # 両どなりの通した枠どうしを、直接つなぐ
        rest = room - sum(spans)
        cost = 90 * sum(1 for s in spans if s != v["span"])
        if kinds == ("pass", "pass"):
            if abs(rest) <= 30:
                return cost, [(low + rest / 2, head + spans + tail)]
            spans = fill(room - 90, v["span"], v["mixed"]) if room >= 90 else None      # まん中に、まっすぐなつなぎを入れる
            if spans is None:
                return None
            rest = room - sum(spans)
            half = len(spans) // 2
            first = head + spans[:half]
            return cost + rest + 400, [(low, first), (low + sum(first) + rest, spans[half:] + tail)]
        if kinds[0] == "pass" or (kinds[1] == "free" and kinds[0] != "free") or kinds == ("free", "free"):
            start = low
        elif kinds[1] == "pass" or kinds[0] == "free":
            start = low + rest
        else:
            start = low + rest / 2
        return cost + abs(rest), [(start, head + spans + tail)]

    def _cross_length(self, i, y):
        """枠の入らない辺で、両どなりの通した枠の面どうしの間の長さ（横の位置 y の線の上）"""
        out = self.sizes[i]
        for t, sign in ((self.turns[i], 1), (self.turns[i + 1], -1)):
            side = 1 if t > 0 else -1
            out -= (self.half - side * y * math.cos(t)) / math.sin(abs(t))
        return out

    def _choose(self):
        """折れる角ごとに、どちらの枠を角まで通すかを、あまりが一番少なくなるように選ぶ"""
        count, turns = len(self.sizes), self.turns
        big = [t is not None and abs(t) >= SQUARE for t in turns]

        def _kind(corner, choice, before):
            """before = 角の手前の辺か。choice 0 = 手前の辺を通す、1 = 次の辺を通す"""
            if turns[corner] is None:
                return "free"
            if not big[corner]:
                return "direct"
            return "pass" if (choice == 0) == before else "butt"

        best = None
        for first in ((0, 1) if self.closed and big[0] else (0,)):
            states = {first: (0.0, ())}
            for i in range(count):
                following = {}
                last = i == count - 1
                options = (first,) if last and self.closed else (0, 1) if big[i + 1] else (0,)
                for before, (cost, path) in states.items():
                    for after in options:
                        kinds = (_kind(i, before, False), _kind(i + 1, after, True))
                        fit = self._fit(i, kinds)
                        if fit is None:
                            continue
                        total = cost + fit[0]
                        if after not in following or total < following[after][0]:
                            following[after] = (total, path + ((kinds, fit[1]),))
                states = following
            for cost, path in states.values():
                if best is None or cost < best[0]:
                    best = (cost, path)
        return best[1] if best else None

    def _arrange(self):
        v, sides = self.v, self._sides()
        heads = [_heading(a, b) for a, b in sides]
        count = len(sides)
        self.sizes = [math.dist(a[:2], b[:2]) for a, b in sides]
        self.turns = []                                     # turns[i] = i 番の辺の始まりの折れ角。端なら None
        for i in range(count + 1):
            if self.closed or 0 < i < count:
                turn = _bend(heads[i - 1], heads[i % count])
                self.turns.append(turn)
                if abs(turn) > math.radians(150) or (abs(turn) >= SQUARE and self._corner_bay(turn) is None):
                    raise ScaffoldError(_t("折り返しに近い、きつい角があります。線を分けてください。",
                                           "A corner folds back too sharply. Split the line there."))
            else:
                self.turns.append(None)
        plans = self._choose()
        if plans is None:
            i = min(range(count), key=lambda k: self.sizes[k])
            raise ScaffoldError(_t(
                f"辺{i + 1}（{self.sizes[i] / 1000:,.2f} m）が短くて、枠をおさめられません。"
                "辺を長くするか、枠の幅を狭くするか、「端数は短いスパンで埋める」を入れてください。",
                f"Side {i + 1} ({self.sizes[i] / 1000:,.2f} m) is too short for the frames. "
                "Make it longer, use narrower frames, or allow shorter bays."))
        self.runs, self.by_side, self.kinds = [], [], []
        for i, ((a, b), (kinds, pieces)) in enumerate(zip(sides, plans)):
            made = []
            for n, (start, spans) in enumerate(pieces):
                ends = (kinds[0] if n == 0 else "direct", kinds[1] if n == len(pieces) - 1 else "direct")
                xs = [0.0]
                for s in spans:
                    xs.append(xs[-1] + s)
                size = self.sizes[i]
                grounds = [a[2] + (b[2] - a[2]) * min(max((start + x) / size, 0.0), 1.0) for x in xs]
                origin = (a[0] + math.cos(heads[i]) * start, a[1] + math.sin(heads[i]) * start)
                made.append(Run(i, start, origin, heads[i], spans, grounds, ends))
            self.by_side.append(made)
            self.kinds.append(kinds)
            self.runs += made
        self.corners = sum(1 for t in self.turns[:count] if t is not None)
        # 突き当たる足場が付く所: (通した枠の並び, スパンの番号) → 付く側（左が 1）
        self.openings = {}
        for i in range(count):
            for corner, near in ((i, 0), (i + 1, -1)):
                if self.kinds[i][near] == "pass":
                    run = self.by_side[i][near]
                    self.openings[id(run), 0 if near == 0 else len(run.spans) - 1] = 1 if self.turns[corner] > 0 else -1
        if not self.runs:
            raise ScaffoldError(_t("線が短くて、枠が1スパンも入りません。", "The line is too short for even one span."))

    # ------------------------------------------------------------ 数える
    def count(self, group, ja, en, spec, number, unit=("本", "pcs"), weight=None, about=False):
        key = (group, _t(ja, en), spec)
        row = self.amounts.setdefault(key, [0, _t(*unit), weight, about])
        row[0] += number
        group = self.tags[self.mark:]                       # 直前に置いた部材に、数を分けて覚えさせる（部材を消したときに、この分を引く）
        if group and number:
            each, rest = divmod(number, len(group))
            for i, tag in enumerate(group):
                part = each + (rest if i == 0 else 0)
                if part:
                    tag.append((key, part))

    def pipe(self, group, length, times=1):
        pieces = cut_pipe(length)
        for size in pieces:
            self.count(group, "単管パイプ φ48.6", "Steel tube, 48.6 mm", f"L={size / 1000:g} m", times, weight=size / 1000 * PIPE_KG)
        if len(pieces) > 1:
            self.count(group, "単管ジョイント", "Tube coupler", "φ48.6", times * (len(pieces) - 1), ("個", "pcs"))

    def clamp(self, group, number, free=False):
        if free:
            self.count(group, "自在クランプ", "Swivel clamp", "φ48.6 / 42.7", number, ("個", "pcs"), 0.7)
        else:
            self.count(group, "直交クランプ", "Right-angle clamp", "φ48.6 / 42.7", number, ("個", "pcs"), 0.7)

    def plank(self, group, length, ja="鋼製足場板", en="Steel plank"):
        self.count(group, ja, en, f"250×{length}", 1, ("枚", "pcs"), PLANKS.get(length, length * 0.003 + 1.0), length not in PLANKS and length != 1500)

    # ------------------------------------------------------------ 置く
    def put(self, part, key, prims, place, more=False):
        """key が同じ部材は、同じ形を使い回す。place = (x, y, z, 向き)
        このあとの count は、置いた部材の分になる。more = 前の部材と一緒に数える"""
        if not more:
            self.mark = len(self.units)
        self.units.append((part, key, prims, place))
        self.tags.append([])

    def build(self):
        """部材を全部並べる。units（形のもと）と amounts（数量）ができる"""
        self.units, self.tags, self.mark, self.amounts = [], [], 0, {}
        self.stairs = self._choose_stairs()
        for run in self.runs:
            self._foot(run)
            self._body(run)
            self._guards(run)
        self._joints()
        for stair in self.stairs:
            self._stair(stair)
        if self.v["ties"]:
            self._ties()
        if self.v["struts"]:
            self._struts()
        if self.v["brackets"]:
            self._brackets()
        if self.v["asagao"]:
            self._asagao()
        return self

    def _sides_with_rails(self, k):
        """k 段目の床で、手すりを付ける側。最上段は、別に決める"""
        return (1, -1) if self.v["cap_both" if k == self.lifts else "both"] else (-self.wall,)

    def _foot(self, run):
        v, w, group = self.v, self.half, _t("1 足元", "1 Base")
        sloped = max(run.grounds) - min(run.grounds) > 5.0
        sole = v["sole"]
        for x, ground in zip(run.xs, run.grounds):
            out = self.level - ground - sole
            for side in (1, -1):
                place = run.at(x, side * w) + (ground + sole, run.heading)
                self.put("Jack", ("jack", round(out)), [
                    ("box", (-70, -70, 0), (140, 140, 6)), ("pipe", (0, 0, 6), (0, 0, out + 120), 34.0),
                    ("pipe", (0, 0, out - 30), (0, 0, out), 60.0)], place, side < 0)
            if out <= JACK + 1e-6:
                self.count(group, "ジャッキベース", "Jack base", "A-752", 2, weight=3.7)
            else:
                self.count(group, "ロングジャッキベース", "Long jack base", "A-752S", 2, weight=5.0)
            if sloped:                                      # 地面に高低差があるときは、柱ごとに短い敷板
                for side in (1, -1):
                    self.put("Sole", ("sole", 600), [("box", (-300, -120, 0), (600, 240, sole))],
                             run.at(x, side * w) + (ground, run.heading), side < 0)
                self.count(group, "敷板（合板足場板を切って使う）", "Sole board (cut from a plank)", f"{sole:g}×240×600", 2, ("枚", "pcs"), round(SOLE_KG * 0.15 * sole / 28, 1), True)
        if not sloped:
            for side in (1, -1):
                before, after = (200.0 if free else 40.0 for free in run.free)
                x, end = -before, run.length + after
                while x < end - 1e-6:
                    size = min(4000.0, end - x)
                    self.put("Sole", ("sole", round(size)), [("box", (0, -120, 0), (size, 240, sole))],
                             run.at(x, side * w) + (run.grounds[0], run.heading))
                    stock = 2000 if size <= 2000 else 4000
                    self.count(group, "敷板（合板足場板）", "Sole board (plywood plank)", f"{sole:g}×240×{stock}", 1, ("枚", "pcs"),
                               round(SOLE_KG * stock / 4000 * sole / 28, 1), True)
                    x += size
        if v["base_ties"]:
            before, after = (150.0 if free else 60.0 for free in run.free)
            size = run.length + before + after
            for side in (1, -1):
                self.put("Base", ("base", id(run)), [("pipe", (0, 0, 0), (size, 0, 0), TUBE)] + [clamp_shape(before + x, 0, 0) for x in run.xs],
                         run.at(-before, side * (w + SIDE)) + (self.level + 100, run.heading))
                self.pipe(group, size)
                self.clamp(group, len(run.xs))
        size = self.width + 200                             # 幅止め。妻側（足場の端）は、忘れやすいので、いつも付ける
        for x in run.xs:
            gable = (x == 0.0 and run.free[0]) or (x == run.length and run.free[1])
            if not v["width_ties"] and not gable:
                continue
            self.put("Base", ("width",), [("pipe", (0, 0, 0), (size, 0, 0), TUBE)] + [clamp_shape(size / 2 + s * w, 0, 0) for s in (1, -1)],
                     run.at(x + (-46 if gable and x else 46), -size / 2) + (self.level + 150, run.heading + math.pi / 2))
            if gable:
                self.count(self.gable_group(), "妻側の幅止め（単管 φ48.6）", "End width tie (48.6 mm tube)", f"L={cut_pipe(size)[0] / 1000:g} m", 1, weight=cut_pipe(size)[0] / 1000 * PIPE_KG)
                self.clamp(self.gable_group(), 2)
            else:
                self.pipe(group, size)
                self.clamp(group, 2)

    def _frame_shape(self):
        w, h = self.half, self.height
        prims = [("pipe", (0, s * w, 0), (0, s * w, h), POST) for s in (1, -1)]
        prims.append(("pipe", (0, -w, h - POST / 2), (0, w, h - POST / 2), POST))
        if self.width > 700:                                # 鳥居型: 内側の補強
            y = w - 170
            for s in (1, -1):
                prims += [("pipe", (0, s * y, 480), (0, s * y, h - POST), 27.2),
                          ("pipe", (0, s * y, 500), (0, s * w, 500), 27.2),
                          ("pipe", (0, s * y, h * 0.62), (0, s * w, h * 0.62), 27.2)]
        else:                                               # 簡易枠: 上の角の補強
            prims += [("pipe", (0, s * w, h - 260), (0, s * (w - 200), h - POST), 27.2) for s in (1, -1)]
        return prims

    def deck_rows(self):
        """1スパンに並べる布板: [(中心の y, 幅), ...]。階段は最後の物と置き換える（y は建物の反対側が負）"""
        if self.width > 1000:
            return [(265.0, 500.0), (-265.0, 500.0)]
        if self.width > 700:
            return [(265.0, 240.0), (-135.0, 500.0)]
        return [(0.0, 500.0)]

    def _body(self, run):
        group, v = _t("2 枠組", "2 Frames"), self.v
        code, _, _, weight = self.frame
        shape, w, low = self._frame_shape(), self.half, (self.height - BRACE_PITCH) / 2
        doors = {s.door for s in self.stairs if s.run is run}
        for k in range(1, self.lifts + 1):
            opened = {s.at(k)[0]: s.side(k) for s in self.stairs if s.run is run}      # 階段の床の開口: {スパン: 付ける側}
            base = self.level + (k - 1) * self.pitch
            for n, x in enumerate(run.xs):
                extra = [("pipe", (0, s * w, -COLLAR), (0, s * w, 0), 36.0) for s in (1, -1)] if k > 1 else []
                self.put("Frame", ("frame", k > 1), extra + shape, run.at(x) + (base, run.heading), n > 0)
            self.count(group, "建枠", "Frame", f"{code}（{self.width:g}×{self.height:g}）", len(run.xs), ("枠", "pcs"), weight, "frames" in self.maker.rough)
            if k > 1:
                self.count(group, "連結ピン", "Joint pin", "A-20", 2 * len(run.xs), weight=0.5)
                if v["locks"]:                              # 上の枠と下の枠の、筋かいのピンどうしを引っかける板
                    pin = (self.height - BRACE_PITCH) / 2
                    lock, hole, mass = LOCKS[round(self.height)]
                    for n, (x, s) in enumerate((x, s) for x in run.xs for s in (1, -1)):
                        self.put("Lock", ("lock", s), [("box", (-14, s * -34 - 3, -COLLAR - pin - 14), (28, 6, 2 * pin + COLLAR + 28))], run.at(x, s * w) + (base, run.heading), n > 0)
                    self.count(group, "連結金具（ブーメラン・アームロック）", "Arm lock (joins upper and lower frames)", f"{lock}（L={hole:g}）", 2 * len(run.xs), weight=mass)
            for i, size in enumerate(run.spans):
                key = round(size)
                # 突き当たる足場へ通る所は、床の上（2段目から）の筋かいを付けない
                # 階段の入り口のスパンは、人が入れるように、1段目の外側の筋かいを付けない
                braced = [s for s in (1, -1) if (k == 1 or self.openings.get((id(run), i)) != s) and not (k == 1 and i in doors and s == -self.wall)]
                for s in braced:
                    y = -8.0 * s
                    self.put("Brace", ("brace", key, s), [
                        ("pipe", (0, y, low), (size, y, low + BRACE_PITCH), 21.7),
                        ("pipe", (0, 3 * y, low + BRACE_PITCH), (size, 3 * y, low), 21.7)],
                        run.at(run.xs[i], s * w) + (base, run.heading), s != braced[0])
                self.count(group, "交さ筋かい", "Cross brace", f"{self.maker.braces[key][0]}（{key}×1219）", len(braced), ("本", "pcs"), self.maker.braces[key][1], "braces" in self.maker.rough)
                rows = self.deck_rows()
                for y, wide in rows[:-1] if i in opened else rows:
                    y *= self.wall * opened.get(i, 1)
                    self.put("Deck", ("deck", key, wide), [("box", (25, -wide / 2, -45), (size - 50, wide, 45))],
                             run.at(run.xs[i], y) + (self.floor(k), run.heading))
                    name, kg = (self.maker.wide if wide > 300 else self.maker.half)[key]
                    self.count(group, "鋼製布板（床付き布枠）", "Steel deck", f"{name}（{wide:g}×{key}）" if name else f"{wide:g}×{key}", 1, ("枚", "pcs"), kg, "decks" in self.maker.rough)

    def rails(self, k):
        """k 段目の床の手すり: [(床からの高さ, 日本語, 英語), ...]。最上段は、別に決めた高さ"""
        v, name = self.v, "cap" if k == self.lifts else "rail"
        return ((v[name + "_top"], "上さん（手すり）", "Top rail"), (v[name + "_mid"], "中さん", "Middle rail"),
                (v[name + "_low"], "下さん", "Bottom rail"))

    @staticmethod
    def gable_group():
        return _t("4 妻側（手すり・幅木・幅止め）", "4 Scaffold ends (rails, toe boards, ties)")

    def _guards(self, run):
        """手すりと幅木。最上段は建枠も筋かいもなく、手すり柱に手すりを付けるだけなので、数量を分けて出す。
        妻側（足場の端）の手すりは、忘れやすいので、全段の分を1つの区分にまとめる。幅止めも同じ区分に入れる"""
        w, last = self.half, _t("5 最上段の手すり（手すり柱に付ける）", "5 Top level guardrails (on posts)")
        gable = self.gable_group()
        for k in range(1, self.lifts + 1):
            floor, sides = self.floor(k), self._sides_with_rails(k)
            group = last if k == self.lifts else _t("3 手すり・幅木", "3 Guardrails")
            for i, size in enumerate(run.spans):
                key = round(size)
                opened = [s for s in sides if self.openings.get((id(run), i)) != s]
                for n, (z, ja, en) in enumerate(self.rails(k)):
                    if not opened:
                        break
                    for s in opened:                        # 1本ずつ消せるように、上・中・下を別の部材にする
                        self.put("Rail", ("rail", key), [("pipe", (0, 0, 0), (size, 0, 0), 27.2)],
                                 run.at(run.xs[i], s * (w + 35)) + (floor + z, run.heading), s != opened[0])
                    low = n == 2
                    self.count(group, ja, en, f"L={key}" if low else f"{self.maker.rails[key][0]}（L={key}）", len(opened),
                               weight=self.maker.lower[key] if low else self.maker.rails[key][1], about=low and key != 1829)
                if self.v["toe"] and opened:
                    for s in opened:
                        self.put("Toe", ("toe", key), [("box", (25, -6, 0), (size - 50, 12, 150))],
                                 run.at(run.xs[i], s * (w - 45)) + (floor, run.heading), s != opened[0])
                    self.count(group, "幅木（L型）", "Toe board", _toe_spec(self.maker.toes, key), len(opened), ("枚", "pcs"), self.maker.toes[key][1], "toes" in self.maker.rough)
            for x, free, way in ((0.0, run.free[0], -1), (run.length, run.free[1], 1)):
                if not free:
                    continue
                size, key = self.width, round(self.width)
                for (z, _, _), (ja, en) in zip(self.rails(k), (("妻側の上さん（手すり）", "End top rail"), ("妻側の中さん", "End middle rail"), ("妻側の下さん", "End bottom rail"))):
                    self.put("Rail", ("end",), [("pipe", (0, -w, 0), (0, w, 0), 27.2)],
                             run.at(x + way * 35) + (floor + z, run.heading))
                    self.count(gable, ja, en, f"{self.maker.rails[key][0]}（L={key}）", 1, weight=self.maker.rails[key][1])
                if self.v["toe"]:
                    self.put("Toe", ("endtoe",), [("box", (-6, 45 - w, 0), (12, size - 90, 150))],
                             run.at(x - way * 32) + (floor, run.heading))
                    self.count(gable, "妻側の幅木", "End toe board", _toe_spec(self.maker.ends, key), 1, ("枚", "pcs"), self.maker.ends[key][1], "toes" in self.maker.rough)
        for x in run.xs:                                    # 最上段は、枠の上に手すり柱を立てる
            ends = (x == 0.0 and run.free[0]) or (x == run.length and run.free[1])
            for s in (1, -1) if ends else self._sides_with_rails(self.lifts):
                self.put("Rail", ("post",), [("pipe", (0, 0, 0), (0, 0, 1100), POST)],
                         run.at(x, s * w) + (self.floor(self.lifts) - FLOOR, run.heading))
                self.count(last, "手すり柱（最上段）", "Rail post (top level)", "A-25N", 1, weight=2.8)

    # ------------------------------------------------------------ 階段
    def _choose_stairs(self):
        """階段の場所: [Stair, ...]

        全段を同じスパンに重ねると、床の開口が上から下まで1本に通り、落ちたときに途中で止まらない。
        そこで、となり合う2つのスパンを使い、段ごとにスパンと向きを入れ替える。どの段でも、床に降りて折り返す"""
        number = self.v["stairs"]
        if not number or not self.stair_ok():
            return []
        singles, pairs = [], []
        for run in self.runs:
            good = [round(s) == 1829 and (id(run), i) not in self.openings for i, s in enumerate(run.spans)]
            singles += [(run, i, i) for i, ok in enumerate(good) if ok]
            i = 0
            while i < len(good):
                size = next((n for n, ok in enumerate(good[i:]) if not ok), len(good) - i)      # 階段を付けられるスパンが続く数
                first = i + size % 2 if size > 1 else i                                         # 半端は手前に残して、入り口にする
                pairs += [(run, n, n + 1) for n in range(first, i + size - 1, 2)]
                i += size + 1
        places = pairs if pairs and self.lifts > 1 else singles
        number = min(number, len(places))
        if not number:
            return []
        step = len(places) / number
        chosen = [places[int(n * step) + (1 if step > 2 else 0)] for n in range(number)]
        # 1段目の下り口まで人が入れる向きを選ぶ。となりの階段と入り口がぶつからない組み合わせのうち、一番多く置ける物
        plans = [(0.0, ())]
        for run, i, j in chosen:
            options = []
            for one, two, way in ((i, j, 1), (j, i, -1)):
                door = one - way
                if 0 <= door < len(run.spans):
                    if run.spans[door] >= 900:
                        options.append((1.0, Stair(run, one, two, way, door)))
                elif run.free[0 if way > 0 else 1]:             # 足場の端（妻側）から入る
                    options.append((0.99, Stair(run, one, two, way, None)))
            made = {}
            for score, path in plans:
                last = path[-1] if path else None
                fits = [(score, path)] + [(score + more, path + (s,)) for more, s in options
                                          if last is None or last.run is not run or (s.one != last.door and s.door != last.one)]
                for total, way in fits:
                    end = way[-1] if way else None
                    key = (id(end.run), end.one, end.door) if end else None
                    if key not in made or total > made[key][0]:
                        made[key] = (total, way)
            plans = list(made.values())
        best = max(plans, key=lambda p: p[0])[1]
        return list(best) or [Stair(*chosen[0], 1, None)]

    def stair_ok(self):
        return self.height == 1700.0 and self.width > 700

    def _stair(self, stair):
        group = _t("6 階段", "6 Stairs")
        run = stair.run
        for k in range(1, self.lifts + 1):
            i, way = stair.at(k)
            size, side = run.spans[i], self.wall * stair.side(k)
            y = self.deck_rows()[-1][0] * side
            inner = 235.0 * side                            # 階段の、足場の中央側。反対の側（-inner）が、足場の端の側

            def _turn(prims):
                """線と反対の向きに上る段は、形を左右に裏返す"""
                if way > 0:
                    return prims
                return [("pipe", (size - p[1][0],) + p[1][1:], (size - p[2][0],) + p[2][1:], p[3]) if p[0] == "pipe" else
                        ("box", (size - p[1][0] - p[2][0],) + p[1][1:], p[2]) for p in prims]

            start = self.level if k == 1 else self.floor(k - 1)
            rise = self.floor(k) - start
            prims = [("pipe", (120, s * 215, 0), (size - 120, s * 215, rise - 25), 40.0) for s in (1, -1)]
            steps = 7
            for n in range(1, steps + 1):
                x = 120 + (size - 240) * n / (steps + 1)
                prims.append(("box", (x - 90, -205, rise * n / (steps + 1) - 15), (180, 410, 30)))
            self.put("Stair", ("stair", k == 1, way), _turn(prims), run.at(run.xs[i], y) + (start, run.heading))
            self.count(group, "アルミ階段枠", "Aluminium stair", _t("スパン1829用、高さ1725", "for 1829 span, 1725 rise"), 1, ("基", "pcs"), 11.9)
            for y0 in (inner, -inner):                      # 階段に沿う手すり。両側に付ける
                rail = [("pipe", (120, y0, h), (size - 120, y0, rise - 25 + h), 27.2) for h in (450, 900)]
                rail += [("pipe", (x, y0, z), (x, y0, z + 900), 27.2) for x, z in ((120, 0), (size - 120, rise - 25))]
                self.put("Stair", ("handrail", k == 1, y0 > 0, way), _turn(rail), run.at(run.xs[i], y) + (start, run.heading))
                self.count(group, "階段手すり", "Stair handrail", _t("スパン1829用", "for 1829 span"), 1, weight=3.0)
            guard = [("pipe", (60, 0, h), (size - 620, 0, h), 27.2) for h in (450, 900)]
            guard += [("pipe", (x, 0, 0), (x, 0, 900), 27.2) for x in (60, size - 620)]
            guard += [("pipe", (60, 0, h), (60, -470 * side, h), 27.2) for h in (450, 900)]
            self.put("Stair", ("hole", way, side), _turn(guard), run.at(run.xs[i], y + inner + 25 * side) + (self.floor(k), run.heading))
            self.count(group, "階段開口部手すり枠", "Stairwell guardrail", _t("スパン1829用", "for 1829 span"), 1, ("枠", "pcs"), 12.5)

    # ------------------------------------------------------------ 枠と枠の間を、まっすぐな単管と板でつなぐ
    def _joints(self):
        count = len(self.by_side)
        for i, made in enumerate(self.by_side):
            for one, two in zip(made, made[1:]):            # 辺の途中のつなぎ
                self._straight(i, ("frame", one, len(one.xs) - 1), ("frame", two, 0))
            start = end = None
            if self.kinds[i][0] == "butt":
                through = self.by_side[i - 1][-1]
                start = ("face", through, len(through.spans) - 1, 1 if self.turns[i] > 0 else -1)
            if self.kinds[i][1] == "butt":
                through = self.by_side[(i + 1) % count][0]
                end = ("face", through, 0, 1 if self.turns[i + 1] > 0 else -1)
            if not made:
                self._straight(i, start, end)
            else:
                if start:
                    self._straight(i, start, ("frame", made[0], 0))
                if end:
                    self._straight(i, ("frame", made[-1], len(made[-1].xs) - 1), end)
            if self.kinds[i][1] == "direct":
                self._gentle(made[-1], self.by_side[(i + 1) % count][0])

    def _tube(self, a, b, z, before=150.0, after=150.0, grips=None):
        """平面の点 a から b へ、両端を延ばした単管を1本置く。b までの間に折れ目はない。
        grips = クランプの場所: [(a からの長さ, 自在か), ...]。省くと、両端に直交クランプ"""
        size = math.dist(a, b)
        u = ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
        p, q = (a[0] - u[0] * before, a[1] - u[1] * before), (b[0] + u[0] * after, b[1] + u[1] * after)
        grips = [(0.0, False), (size, False)] if grips is None else grips
        clamps = [clamp_shape(a[0] + u[0] * d, a[1] + u[1] * d, z, math.atan2(u[1], u[0]), free) for d, free in grips]
        self.put("Joint", None, [("pipe", p + (z,), q + (z,), TUBE)] + clamps, (0, 0, 0, 0.0))
        self.pipe(self._joint_group(), size + before + after)
        for free in (False, True):
            number = sum(1 for _, f in grips if f == free)
            if number:
                self.clamp(self._joint_group(), number, free)

    @staticmethod
    def _joint_group():
        return _t("7 枠と枠のつなぎ", "7 Between frames")

    def _straight(self, i, one, two):
        """辺 i の上で、枠 one と枠 two の間をつなぐ。
        ("frame", 並び, 枠の番号) = 同じ辺の枠、("face", 並び, スパンの番号, 付く側) = 角まで通した枠の横の面"""
        group, h = self._joint_group(), self.half
        origin, heading = self.nodes[i], _heading(*self._sides()[i])
        w = (math.cos(heading), math.sin(heading))
        m = (-w[1], w[0])

        def _spot(x, y):
            return origin[0] + w[0] * x + m[0] * y, origin[1] + w[1] * x + m[1] * y

        def _place(end, y, lateral):
            """end の面の、辺に沿った位置。lateral = 通した枠の中心線から、面までの長さ"""
            if end[0] == "frame":
                return end[1].start + end[1].xs[end[2]]
            run, side = end[1], end[3]
            p = _spot(0, y)
            away = (p[0] - run.origin[0]) * run.n[0] + (p[1] - run.origin[1]) * run.n[1]
            return (side * lateral - away) / (w[0] * run.n[0] + w[1] * run.n[1])

        def _more(end, last):
            """床を受ける単管と根がらみを、奥の柱までのばす長さと、つかむ柱の数"""
            if end[0] == "frame":
                run = end[1]
                return (run.spans[-1] if last else run.spans[0]) + 100, 2
            cross = abs(w[0] * end[1].n[0] + w[1] * end[1].n[1])
            return (self.width + 100, 2) if cross > math.cos(math.radians(8)) else (150.0, 1)

        def _skew(end):
            """直角でない角で、横向きの単管どうしをつなぐ所。直交クランプは使えないので、自在クランプにする"""
            return end[0] == "face" and abs(w[0] * end[1].n[0] + w[1] * end[1].n[1]) < math.cos(math.radians(6))

        (before, hold1), (after, hold2) = _more(one, True), _more(two, False)
        skew1, skew2 = _skew(one), _skew(two)
        for side in (1, -1):
            y = side * (h + SIDE)
            p, q = _spot(_place(one, y, h), y), _spot(_place(two, y, h), y)
            size = math.dist(p, q)
            ends = [(0.0, skew1), (size, skew2)]
            grips = ends + ([(100.0 - before, False)] if hold1 == 2 else []) + ([(size + after - 100.0, False)] if hold2 == 2 else [])
            for z in [self.level + 100] + [self.floor(k) - 73 for k in range(1, self.lifts + 1)]:
                self._tube(p, q, z, before, after, grips)
            for k in range(1, self.lifts + 1):
                if side in self._sides_with_rails(k):
                    for z, _, _ in self.rails(k):
                        self._tube(p, q, self.floor(k) + z, grips=ends)
            if self.v["toe"] and math.dist(p, q) > 150:
                self._edge(p, q, side)
        for end in (one, two):
            if end[0] == "face":
                self._opening(end, _spot, _place)
        half = max(abs(y) + wide / 2 for y, wide in self.deck_rows())

        def _line(end, y, lap):
            """足場板の端。lap だけ、枠の布板に重ねる"""
            if end[0] == "frame":
                return _place(end, y, 0) + (-lap if end is one else lap)
            return _place(end, y, half - lap)

        deck, gap = ([_spot(_line(one, half, lap), half), _spot(_line(two, half, lap), half),
                      _spot(_line(two, -half, lap), -half), _spot(_line(one, -half, lap), -half)] for lap in (REACH, 0.0))
        self._floor(w, deck, gap, half)

    def _opening(self, end, spot, place):
        """通した枠の横の面: 突き当たる足場の床を受ける単管を渡し、余った口を手すりでふさぐ"""
        h = self.half
        _, run, bay, side = end
        p, q = run.at(run.xs[bay], side * (h + SIDE)), run.at(run.xs[bay + 1], side * (h + SIDE))
        for k in range(1, self.lifts + 1):                  # 突き当たる単管との交点のクランプは、突き当たる側で数えてある
            self._tube(p, q, self.floor(k) - 73 - TUBE)
        lines = []                                          # 突き当たる足場の両側の線が、面と交わる位置
        for y in (h + SIDE, -h - SIDE):
            c = spot(place(end, y, h), y)
            lines.append((c[0] - run.origin[0]) * run.u[0] + (c[1] - run.origin[1]) * run.u[1])
        near = [1, -1] if lines[0] < lines[1] else [-1, 1]  # min(lines) と max(lines) が、突き当たる足場のどちらの側か
        for a, b, mine, other, there in ((run.xs[bay], min(lines), 0.0, 1.0, near[0]), (max(lines), run.xs[bay + 1], 1.0, 0.0, near[1])):
            if b - a > 150:
                for k in (k for k in range(1, self.lifts + 1) if side in self._sides_with_rails(k)):
                    # 突き当たる側に手すりがあれば、そちらの端のクランプは、突き当たる手すりの分で足りる
                    spots = [mine] + ([] if there in self._sides_with_rails(k) else [other])
                    for z, _, _ in self.rails(k):
                        self._tube(run.at(a, side * (h + SIDE)), run.at(b, side * (h + SIDE)), self.floor(k) + z - TUBE, grips=[(t * (b - a), False) for t in spots])

    def _gentle(self, one, two):
        """ゆるく折れる所: 枠の端の柱から、次の枠の柱へ、1本ずつまっすぐに渡す"""
        group, h = self._joint_group(), self.half
        a, b = one.at(one.length), two.at(0)
        for side in (1, -1):
            p, q = one.at(one.length, side * h), two.at(0, side * h)
            heights = [self.level + 100] + [self.floor(k) - 73 for k in range(1, self.lifts + 1)]
            heights += [self.floor(k) + z for k in range(1, self.lifts + 1) if side in self._sides_with_rails(k) for z, _, _ in self.rails(k)]
            for z in heights:
                self._tube(p, q, z)
            if self.v["toe"] and math.dist(p, q) > 150:
                self._edge(p, q, side)
        half = max(abs(y) + wide / 2 for y, wide in self.deck_rows())
        size = math.dist(a, b)
        way = ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
        out = -1 if _bend(one.heading, two.heading) > 0 else 1
        end = one.length
        gap = [one.at(end, -out * half), one.at(end, out * half), two.at(0, out * half), two.at(0, -out * half)]
        deck = [one.at(end - REACH, -out * half), one.at(end - REACH, out * half), gap[1], gap[2],
                two.at(REACH, out * half), two.at(REACH, -out * half)]
        self._floor(way, deck, gap, half)

    def _floor(self, way, deck, gap, half):
        """枠と枠の間の床（半端な寸法の所）。布板の代わりに、足場板を敷く。gap = 布板のない所、deck = 板が乗ってよい形、way = 板の向き。
        板は1枚ごとに、開口の寸法 + 20 cm 以上の、50 cm 刻みの長さにする"""
        group = self._joint_group()
        across = (-way[1], way[0])
        low, high = _reach(gap, across)
        number = max(1, math.ceil((high - low) / 280.0))    # 板のすき間は 3 cm 以下
        step = (high - low) / number
        strips = []
        for i in range(number):
            c = low + step * (i + 0.5)
            thin = min(245.0, step - 3) / 2
            hole = _clip(gap, across, c - thin, c + thin)
            near, far = _reach(hole, way) if hole else (0.0, 0.0)
            if far - near <= 30:                            # すき間が 3 cm 以下なら、板はいらない
                continue
            stocks = corner_planks(far - near + LAP, LAP)
            size = stocks[0] if len(stocks) == 1 else far - near + LAP
            piece = _clip(_clip(deck, across, c - thin, c + thin), way, (near + far - size) / 2, (near + far + size) / 2)
            if piece:
                strips.append((piece, stocks))
        first, last = _reach(gap, way)
        bars = 0 if last - first < 350 else max(1, math.ceil((last - first) / 900.0) - 1)
        beams = []
        for i in range(bars):
            s = first + (last - first) * (i + 1) / (bars + 1)
            cut = _clip(gap, way, s - 1, s + 1)
            if cut:
                near, far = _reach(cut, across)
                beams.append([(way[0] * s + across[0] * t, way[1] * s + across[1] * t) for t in (near, far)])
        reach = 150.0 + SIDE + self.half - half
        for k in range(1, self.lifts + 1):
            floor = self.floor(k)
            for piece, stocks in strips:
                self.put("Plank", None, [("prism", piece, floor, PLANK)], (0, 0, 0, 0.0))
                for size in stocks:
                    self.plank(group, size)
            for p, q in beams:                              # 板を受ける「ころばし」
                self._tube(p, q, floor - TUBE / 2, reach, reach, [(150.0 - reach, False), (math.dist(p, q) + reach - 150.0, False)])

    def _edge(self, p, q, side):
        """枠と枠の間の幅木: 足場板を立てて使う"""
        size = math.dist(p, q)
        u = ((q[0] - p[0]) / size, (q[1] - p[1]) / size)
        n = (-u[1] * side, u[0] * side)
        line = [(p[0] - n[0] * t, p[1] - n[1] * t) for t in (30, 65)] + [(q[0] - n[0] * t, q[1] - n[1] * t) for t in (65, 30)]
        for k in (k for k in range(1, self.lifts + 1) if side in self._sides_with_rails(k)):
            self.put("Plank", None, [("prism", line, self.floor(k) + PLANK, 250.0)], (0, 0, 0, 0.0))
            for stock in corner_planks(size):
                self.plank(self._joint_group(), stock, "鋼製足場板（幅木として立てる）", "Steel plank (as toe board)")

    # ------------------------------------------------------------ 壁つなぎと控え
    def spread(self, spans, away):
        """全体を通して、spans スパンの長さを超えない間隔で枠を選ぶ。[(並び, 枠の番号), ...]

        away = 中心線から、先（建物の面や控えの足元）までの長さ。左が正。角の内側で、先が隣の足場に入る枠は使わない
        """
        limit = spans * self.v["span"] + 1.0
        line, s = [], 0.0
        for run in self.runs:
            i = run.side
            low, high = (away * math.tan(t / 2) if t is not None else -1e9 for t in (self.turns[i], self.turns[i + 1]))
            for k, x in enumerate(run.xs):
                if low <= run.start + x <= self.sizes[i] - high:
                    line.append((s + run.start + x, run, k))
            if run is self.by_side[i][-1]:
                s += self.sizes[i]
        for i, made in enumerate(self.by_side):             # 枠のない辺の長さも、間隔に入れる
            if not made:
                line = [(p + (self.sizes[i] if run.side > i else 0.0), run, k) for p, run, k in line]
                s += self.sizes[i]
        if not line:
            return []
        if self.closed:                                     # 一周するときは、1周した所の最初の枠とも比べる
            line.append((s + line[0][0], None, 0))
        out, last = [line[0]], line[0][0]
        for now, after in zip(line[1:], line[2:] + [None]):
            if after is None:
                if not self.closed:
                    out.append(now)
            elif after[0] - last > limit:
                out.append(now)
                last = now[0]
        return [(run, i) for _, run, i in out]

    def tie_lifts(self):
        step, n = self.v["tie_lifts"], self.lifts
        lifts = list(range(step, n + 1, step))
        return lifts if lifts and lifts[-1] == n else lifts + [n]

    def _ties(self):
        group, gap = _t("8 壁つなぎ・控え", "8 Ties and struts"), self.v["tie_gap"]
        size = next((t for t in TIES if gap <= t[1]), TIES[-1])
        for run, i in self.spread(self.v["tie_spans"], self.wall * (self.half + gap)):
            for k in self.tie_lifts():
                s = self.wall
                self.put("Tie", ("tie",), [
                    ("pipe", (0, -s * 60, 0), (0, s * (gap - 8), 0), 27.2), ("pipe", (0, -s * 28, 0), (0, s * 28, 0), 62.0),
                    ("box", (-50, min(s * gap, s * (gap - 8)), -50), (100, 8, 100))],
                    run.at(run.xs[i], s * self.half) + (self.floor(k) - 220, run.heading))
                self.count(group, "壁つなぎ", "Wall tie", f"L={size[2]}", 1, weight=size[3])

    def strut_shape(self):
        """(取り付く段, 足元の出, 単管の長さ)"""
        k = min(self.v["strut_lift"], self.lifts)
        rise = self.floor(k) - 300 - self.low
        angle = math.radians(self.v["strut_angle"])
        return k, rise / math.tan(angle), rise / math.sin(angle) + 300

    def _struts(self):
        group = _t("8 壁つなぎ・控え", "8 Ties and struts")
        k, reach, _ = self.strut_shape()
        slope = math.tan(math.radians(self.v["strut_angle"]))
        for run, i in self.spread(self.v["strut_spans"], -self.wall * (self.half + reach)):
            ground = run.grounds[i]
            rise = self.floor(k) - 300 - ground
            foot = rise / slope
            s = -self.wall
            more = 150 / math.hypot(foot, rise)
            self.put("Strut", ("strut", round(rise)), [
                ("pipe", (0, s * foot * (1 + more), -rise * more), (0, -s * foot * more, rise * (1 + more)), TUBE),
                ("pipe", (50, s * foot, -1000), (50, s * foot, 500), TUBE),
                clamp_shape(25, 0, rise, 0.0, True), clamp_shape(25, s * foot, 0, 0.0, True)],      # 柱とくいに、斜めに付くので自在クランプ
                run.at(run.xs[i] - 46, s * self.half) + (ground, run.heading))
            self.pipe(group, math.hypot(foot, rise) + 300)
            self.count(group, "単管ぐい", "Tube stake", "L=1.5 m", 1, weight=1.5 * PIPE_KG)
            self.clamp(group, 2, True)

    # ------------------------------------------------------------ ブラケット
    def bracket_heights(self):
        """ブラケットの足場板の上の面の高さ。GL は、線の一番高い所の地面"""
        v = self.v
        return [self.high + v["bracket_level"] + n * v["bracket_pitch"] for n in range(v["bracket_count"])]

    def bracket_sides(self):
        """(付ける側, 手すりを付けるか) の一覧"""
        v = self.v
        out = [(-self.wall, v["bracket_rail"])] if v["bracket_side"] != "wall" else []
        return out + ([(self.wall, v["bracket_wall_rail"])] if v["bracket_side"] != "out" else [])

    def bracket_rows(self):
        """腕の上に並べる足場板: ([中心までの長さ, ...], 板の幅, 厚さ)"""
        wide, thick = (240.0, 28.0) if self.v["bracket_wood"] else (250.0, PLANK)
        first, room = 45.0, self.v["bracket_wide"] - 45.0 - 15.0            # 支柱の側と、先の脱落止めの分をあける
        n = max(1, int((room + 5.0) // (wide + 5.0)))
        gap = min(20.0, max(0.0, room - n * wide) / max(1, n - 1)) if n > 1 else 0.0
        return [first + wide / 2 + i * (wide + gap) for i in range(n)], wide, thick

    def _bracket_clash(self, deck, side):
        """ブラケットの2つの金具が、支柱の上で付けられない所に来るか。戻り値: "" か "out"（支柱の外）か "near"（ほかの金物に近い）"""
        arm = deck - self.bracket_rows()[2] - ARM / 2
        return self._clash((arm, arm - BRACKETS[self.v["bracket_type"]][4]), side)

    def _clash(self, grips, side):
        """支柱に付ける金具の高さ grips が、使えない所に来るか"""
        top = self.level + (self.lifts - 1) * self.pitch + self.height
        if min(grips) < self.level + 50 or max(grips) > top - 50:
            return "out"
        spots = []
        for k in range(self.lifts):
            base = self.level + k * self.pitch
            pin = (self.height - BRACE_PITCH) / 2
            spots += [(base, 80.0), (base + pin, 50.0), (base + pin + BRACE_PITCH, 50.0)]       # 枠のつなぎ目と、筋かいのピン
        if self.v["base_ties"]:
            spots.append((self.level + 100, 80.0))
        if self.v["ties"] and side == self.wall:
            spots += [(self.floor(k) - 220, 80.0) for k in self.tie_lifts()]
        return "near" if any(abs(g - z) < room for g in grips for z, room in spots) else ""

    def _nearest(self, z, bad):
        """高さ z に一番近い、bad でない高さ（GL から）。なければ None"""
        return next((z + d - self.high for step in range(10, 12000, 10) for d in (-step, step) if not bad(z + d)), None)

    def bracket_advice(self, deck, side):
        """金具が当たるときに勧める、一番近い高さ（GL から）。なければ None"""
        return self._nearest(deck, lambda z: self._bracket_clash(z, side))

    def _bracket_groups(self, side, reach=None):
        """横へ張り出す物を付ける支柱の並び: [(run, [支柱の番号, ...]), ...]。角の内側で、となりの足場に入る所は抜く"""
        away = side * (self.half + (self.v["bracket_wide"] + 100 if reach is None else reach))
        out = []
        for run in self.runs:
            i = run.side
            low, high = (away * math.tan(t / 2) if t is not None else -1e9 for t in (self.turns[i], self.turns[i + 1]))
            good = [n for n, x in enumerate(run.xs) if low <= run.start + x <= self.sizes[i] - high]
            if len(good) > 1:
                out.append((run, good))
        return out

    @staticmethod
    def plank_run(xs):
        """支点 xs の上に、足場板を1列に並べる: [(始まり, 長さ), ...]。端の出は 150、つなぎは支点の上で 20 cm 以上重ねる"""
        out, i = [], 0
        while i < len(xs) - 1:
            j = max((n for n in range(i + 1, len(xs)) if xs[n] - xs[i] + 250 <= 4000), default=i + 1)
            need = xs[j] - xs[i] + 250
            size = next((s for s in sorted(PLANKS) if s >= need), 4000)
            if i == 0:
                start = xs[0] - 150
            elif j == len(xs) - 1:
                start = xs[j] + 150 - size
            else:
                start = (xs[i] + xs[j] - size) / 2
            out.append((start, size))
            i = j
        return out

    def _brackets(self):
        v, group = self.v, _t("9 ブラケット足場", "9 Bracket platforms")
        ja, en, _, _, tall, kg = BRACKETS[v["bracket_type"]]
        wide, w = v["bracket_wide"], self.half
        rows, board, thick = self.bracket_rows()
        low, high = 500.0, 1000.0                           # 中さんと手すりの高さ
        for side, rail in self.bracket_sides():
            shape = [("pipe", (0, side * 20, 0), (0, side * wide, 0), ARM), ("pipe", (0, side * 48, 20), (0, side * 48, -tall - 40), 34.0),
                     ("pipe", (0, side * 48, -tall), (0, side * (wide - 90), -15), 27.2), ("box", (-20, min(side * wide, side * (wide - 8)), 0), (40, 8, 70)),
                     ("box", (-35, -35, -40), (70, 70, 80)), ("box", (-35, -35, -tall - 40), (70, 70, 80))]
            for run, good in self._bracket_groups(side):
                xs = [run.xs[n] for n in good]
                pieces = self.plank_run(xs)
                for deck in self.bracket_heights():
                    arm = deck - thick - ARM / 2
                    for x in xs:
                        self.put("Bracket", ("bracket", side), shape, run.at(x, side * w) + (arm, run.heading))
                        self.count(group, "伸縮ブラケット", "Extendable bracket", _t(f"{ja}（幅 {wide:g}）", f"{en} ({wide:g} wide)"), 1, weight=kg)
                    for y in rows:
                        for n, (start, size) in enumerate(pieces):              # 重なる所があるので、1枚おきに板の厚さだけ上げる
                            self.put("BracketDeck", ("bplank", size), [("box", (0, -board / 2, 0), (size, board, thick))],
                                     run.at(start, side * (w + y)) + (deck - thick + (thick if n % 2 else 0.0), run.heading))
                            if v["bracket_wood"]:
                                self.count(group, "合板足場板", "Plywood plank", f"28×240×{size}", 1, ("枚", "pcs"), WOOD[size], True)
                            else:
                                self.plank(group, size)
                        for x in xs:
                            self.put("Wire", ("wire",), [("box", (-5, -board / 2 - 4, -ARM - 4), (10, board + 8, ARM + thick + 8))],
                                     run.at(x, side * (w + y)) + (deck - thick, run.heading))
                            self.count(group, "番線 #10（足場板をブラケットに結ぶ）", "Tie wire, 3.2 mm (planks to brackets)", "L=0.9 m", 1, ("か所", "ties"), WIRE_KG, True)
                    if rail:
                        self._bracket_rail(group, run, good, side, deck, arm, pieces, (low, high))

    def _bracket_rail(self, group, run, good, side, deck, arm, pieces, heights):
        """ブラケットの先に単管を立て、手すり・中さん・幅木を付ける。並びの端も、支柱との間をふさぐ"""
        xs = [run.xs[n] for n in good]
        y = side * (self.half + self.v["bracket_wide"] + 30)
        tall = deck + heights[-1] + 80 - (arm - 100)
        for x in xs:
            self.put("BracketRail", ("bpost", round(tall)), [("pipe", (0, 0, 0), (0, 0, tall), TUBE), clamp_shape(0, 0, 100)], run.at(x, y) + (arm - 100, run.heading))
            self.pipe(group, tall)
            self.count(group, "先端クランプ（ブラケットと手すり柱）", "Tip clamp (bracket to post)", "φ42.7 / 48.6", 1, ("個", "pcs"), TIP_CLAMP)
        size = xs[-1] - xs[0] + 200
        for z in heights:
            self.put("BracketRail", ("brail", round(size), id(run)), [("pipe", (0, 0, 0), (size, 0, 0), TUBE)] + [clamp_shape(100 + x - xs[0], 0, 0) for x in xs],
                     run.at(xs[0] - 100, y - side * TUBE) + (deck + z, run.heading))
            self.pipe(group, size)
            self.clamp(group, len(xs))
        cross = self.v["bracket_wide"] + 30 + 200
        for n, x in ((good[0], xs[0]), (good[-1], xs[-1])):
            for z in heights:
                self.put("BracketRail", ("bend",), [("pipe", (0, 0, 0), (cross, 0, 0), TUBE), clamp_shape(100, 0, 0), clamp_shape(cross - 100, 0, 0)],
                         run.at(x + (TUBE if n == good[0] else -TUBE) * -1, side * (self.half - 100)) + (deck + z + TUBE, run.heading + side * math.pi / 2))
                self.pipe(group, cross)
                self.clamp(group, 2)
        if self.v["toe"]:
            for start, size in pieces:
                self.put("BracketDeck", ("btoe", size), [("box", (0, -15, 0), (size, 30, 240))], run.at(start, y - side * (TUBE + 20)) + (deck + 5, run.heading))
                self.plank(group, size, "鋼製足場板（幅木として立てる）", "Steel plank (as toe board)")

    # ------------------------------------------------------------ アサガオ
    def asagao_heights(self):
        """アサガオの根元の高さ"""
        v = self.v
        return [self.high + v["asagao_level"] + n * v["asagao_pitch"] for n in range(v["asagao_count"])]

    def asagao_shape(self):
        """(水平の張り出し, 先の上がり, 根元から斜材の下の端までの高さ)"""
        angle = math.radians(self.v["asagao_angle"])
        x, z = FAN_STRUT[0] * math.cos(angle), FAN_STRUT[0] * math.sin(angle)
        return FAN * math.cos(angle), FAN * math.sin(angle), math.sqrt(FAN_STRUT[1] ** 2 - x * x) - z

    def _asagao_clash(self, z):
        return self._clash((z, z - self.asagao_shape()[2]), -self.wall)

    def _asagao(self):
        v, group, side, w = self.v, _t("10 アサガオ（防護棚）", "10 Catch fans"), -self.wall, self.half
        ja, en, members, mounts, panel, corner = ASAGAO[v["asagao_type"]]
        out, rise, low = self.asagao_shape()
        k = FAN_STRUT[0] / FAN
        groups = self._bracket_groups(side, out)
        for z in self.asagao_heights():
            for run, good in groups:
                for n in good:
                    self.put("Asagao", ("fanmount",), [("box", (-40, -40, -45), (80, 80, 90)), ("box", (-40, -40, -low - 45), (80, 80, 90))], run.at(run.xs[n], side * w) + (z, run.heading))
                    for name, english, code, kg in mounts:
                        self.count(group, name, english, code or _t("支柱用", "for posts"), 1, ("個", "pcs"), kg)
                for n in good[:-1]:
                    size, key = run.spans[n], round(run.spans[n])
                    place = run.at(run.xs[n], side * w) + (z, run.heading)

                    def _at(x, s, lift=0.0):
                        """根元からの割合 s の所の点"""
                        return x, side * out * s, rise * s + lift
                    prims = []
                    for x in (45.0, size - 45.0):
                        prims += [("pipe", _at(x, 0), _at(x, 1), 42.7), ("pipe", _at(x, k, -30), (x, 0.0, -low), 34.0)]
                    prims += [("pipe", _at(45, s, -25), _at(size - 45, s, -25), 34.0) for s in (0.04, 0.97)]
                    prims += [("pipe", _at(45, 0.5, 45), _at(size - 45, 0.5, 45), 21.7), ("pipe", _at(45, k, -60), (size - 45, side * out * k * 0.35, -low * 0.55), 21.7),
                              ("pipe", _at(size - 45, k, -60), (45, side * out * k * 0.35, -low * 0.55), 21.7)]
                    self.put("Asagao", ("fan", key), prims, place)
                    for name, english, code, number, kg, long in members:
                        weight = kg * size / SPANS[0] if long else kg
                        spec = f"{code}（{key}）" if code and long else code or (f"L={key}" if long else "")
                        self.count(group, name, english, spec, number, weight=round(weight, 2), about=long and key != 1829)
                    number = max(1, round(size / 304.8))
                    wide = size / number
                    for m in range(number):
                        a, b = m * wide + 4, (m + 1) * wide - 4
                        self.put("AsagaoPanel", ("panel", key, m), [("quad", [_at(a, 0.02), _at(b, 0.02), _at(b, 0.99), _at(a, 0.99)], 28.0)], place)
                        self.count(group, panel[0], panel[1], panel[2], 1, ("枚", "pcs"), panel[3])
            self._asagao_corners(group, groups, z, side, out, rise, corner)

    def _asagao_corners(self, group, groups, z, side, out, rise, corner):
        """となり合う並びの間（外側の角と、途中のすき間）をふさぐ板"""
        pairs = list(zip(groups, groups[1:] + (groups[:1] if self.closed and len(groups) > 1 else [])))
        for (a, ga), (b, gb) in pairs:
            if ga[-1] != len(a.xs) - 1 or gb[0] != 0:
                continue
            count = len(self.sizes)
            if a.side != b.side and b.side != (a.side + 1) % count:
                continue
            ends = [(a.at(a.length, side * (self.half + y)), b.at(0, side * (self.half + y))) for y in (0.0, out)]
            turn = _bend(a.heading, b.heading)
            roots, tips = ([p + (z + up,) for p in pair] for pair, up in zip(ends, (0.0, rise)))
            if abs(turn) < math.radians(2):
                faces = [[roots[0], tips[0], tips[1], roots[1]]]
            elif turn * side > 0 or abs(turn) > math.radians(150):
                continue                                    # 内側の角。板どうしが近づくので、ふさがない
            else:
                hips = []
                for (p, q), up in zip(ends, (0.0, rise)):   # 2つの並びの、根元の線どうし・先の線どうしの交点
                    d = a.u[0] * b.u[1] - a.u[1] * b.u[0]
                    s = ((q[0] - p[0]) * b.u[1] - (q[1] - p[1]) * b.u[0]) / d
                    hips.append((p[0] + a.u[0] * s, p[1] + a.u[1] * s, z + up))
                faces = [[roots[0], tips[0], hips[1], hips[0]], [hips[0], hips[1], tips[1], roots[1]]]
            prims = []
            for face in faces:
                points = [p for i, p in enumerate(face) if math.dist(p, face[i - 1]) > 5]
                if len(points) > 2:
                    prims.append(("quad", points, 28.0))
            if not prims:
                continue
            self.put("AsagaoPanel", None, prims, (0, 0, 0, 0.0))
            if abs(turn) >= math.radians(45):
                self.count(group, "コーナーアサガオ（1セット）", "Corner catch fan set", corner[0], 1, ("組", "sets"), corner[1], True)
            else:
                self.count(group, "アサガオのすき間をふさぐ板", "Filler between catch fans", _t("現場合わせ", "cut on site"), 1, ("か所", "places"))

    def _check_asagao(self, bad, good):
        v = self.v
        out, _rise, low = self.asagao_shape()
        heights = self.asagao_heights()
        if not self._bracket_groups(-self.wall, out):
            bad.append(_t("アサガオを付けられる支柱が、2本以上並んでいません。", "There are not two posts in a row for the catch fans."))
        for z in heights:
            trouble = self._asagao_clash(z)
            if not trouble:
                continue
            advice = self._nearest(z, self._asagao_clash)
            hint = _t(f"GL＋{advice:,.0f} なら付きます。", f"GL +{advice:,.0f} works.") if advice is not None else _t("段数を増やしてください。", "Add more lifts.")
            if trouble == "out":
                bad.append(_t(f"GL＋{z - self.high:,.0f} のアサガオは、金具が建枠の柱から外れます。", f"The catch fan at GL +{z - self.high:,.0f} misses the frame posts. ") + hint)
            else:
                good.append(_t(f"GL＋{z - self.high:,.0f} のアサガオは、金具が枠のつなぎ目や筋かいのピンに近すぎます。", f"The catch fan at GL +{z - self.high:,.0f} is too close to a frame joint or brace pin. ") + hint)
        if v["asagao_angle"] < 20 or out < 2000:
            good.append(_t(f"アサガオは、水平に 2 m 以上、角度 20 度以上が決まりです（公衆災害防止対策要綱）。今は {out / 1000:.2f} m・{v['asagao_angle']:g} 度です。",
                           f"Catch fans must reach out 2 m or more at 20 degrees or more (Japanese guideline). Now: {out / 1000:.2f} m at {v['asagao_angle']:g} degrees."))
        if self.top >= 20000 and v["asagao_count"] < 2:
            good.append(_t("高さ 20 m 以上の工事では、アサガオを 2 段以上付けます。", "Work 20 m or higher needs two or more levels of catch fans."))
        if v["asagao_count"] > 1 and v["asagao_pitch"] > 10000:
            good.append(_t("アサガオの段の間隔は、10 m 以内にしてください。", "Keep the spacing between catch fans within 10 m."))
        if not v["ties"] or v["tie_spans"] > 2:
            good.append(_t("アサガオを付ける所は、2 スパン以内ごとに壁つなぎが必要です。", "Catch fans need a wall tie at least every two bays."))
        if v["struts"] and min(heights) - low < self.floor(min(v["strut_lift"], self.lifts)):
            good.append(_t("アサガオが、控えの単管と当たります。高さを上げてください。", "The catch fans clash with the raking struts. Raise them."))
        if v["brackets"] and v["bracket_side"] != "wall" and any(z - low - 200 < d < z + 1500 for z in heights for d in self.bracket_heights()):
            good.append(_t("アサガオが、外側のブラケットと当たります。高さをずらしてください。", "The catch fans clash with the outer brackets. Change one of the heights."))

    # ------------------------------------------------------------ 寸法線
    def dimensions(self):
        """幅・延長・高さの寸法線: [(始まり, 終わり, 引き出す向き, 引き出す長さ, 文字, 文字の右の向き, 文字の上の向き), ...]

        始まりと終わりは、測る点。寸法線は、そこから引き出す長さだけ離れた所に引く。
        足場に重ならないように、延長と幅は手すりの上、高さは端の外側に出す。どれも、建物の反対側から読める向き"""
        out, s, up = [], -self.wall, (0.0, 0.0, 1.0)
        deck = self.floor(self.lifts)

        def _right(o):
            """向き o の側から見たときの、右の向き"""
            return -o[1], o[0], 0.0

        def _flip(a):
            return tuple(-c for c in a)

        runs = [r for r in self.runs if r.spans]
        long = runs if len(runs) <= 8 else [max(runs, key=lambda r: r.length)]      # 曲線に沿って細かく折れるときは、一番長い所だけ
        for run in long:
            a, b = (run.at(x, s * self.half) + (deck + 1100,) for x in (0.0, run.length))
            out.append((a, b, up, 700.0, _t(f"延長 {run.length:,.0f}", f"Length {run.length:,.0f}"), _right((run.n[0] * s, run.n[1] * s)), up))
        ends = [(run.free[e] and run.ends[e] == "free", run.free[e], run, e) for run in long for e in (0, 1)]
        _, clear, run, e = max(ends, key=lambda c: c[:2])           # 線の端があれば、そこに幅と高さを出す
        x, way = (0.0, -1) if e == 0 else (run.length, 1)
        o = (run.u[0] * way, run.u[1] * way, 0.0)
        a, b = (run.at(x, y) + (deck + 1100,) for y in (self.half, -self.half))
        out.append((a, b, up, 700.0, _t(f"幅 {self.width:,.0f}", f"Width {self.width:,.0f}"), _right(o), up))
        side = (run.n[0] * s, run.n[1] * s, 0.0)
        ground = run.grounds[0 if e == 0 else -1]
        a, b = (run.at(x, s * self.half) + (z,) for z in (ground, deck))
        way = o if clear else side                                  # 端がどこも空いていないときは、足場の外側へ引き出す
        face = side if clear else o
        c = run.at(x, s * self.half) + (self.level,)
        out.append((a, c, way, 1500.0, f"GL+{self.level - ground:,.0f}", _right(face), up))
        out.append((a, b, way, 900.0, _t(f"高さ（床まで） {deck - ground:,.0f}", f"Height (to deck) {deck - ground:,.0f}"), up, _flip(_right(face))))
        marks = (self.bracket_heights() if self.v["brackets"] else []) + (self.asagao_heights() if self.v["asagao"] else [])
        if marks:
            for n, z in enumerate(sorted(set(marks))):
                c = run.at(x, s * self.half) + (z,)
                out.append((a, c, way, 2500.0 + 1100.0 * n, f"GL+{z - ground:,.0f}", _right(face), up))
        return out

    # ------------------------------------------------------------ 確かめる
    def check(self):
        """(直さないと作れないこと, 知らせること)"""
        v, bad, good = self.v, [], []
        most = max(self.level - g - v["sole"] for r in self.runs for g in r.grounds)
        if self.bays * self.lifts > MAX_PARTS:
            bad.append(_t(f"スパン数 × 段数が {MAX_PARTS:,} を超えます。線を分けるか、段数を減らしてください。",
                          f"More than {MAX_PARTS:,} bays × lifts. Split the line or use fewer lifts."))
        elif self.bays * self.lifts > MANY_PARTS:
            good.append(_t("部材が多いので、作るのに時間がかかります。「数量を出す」だけなら、すぐに出ます。",
                           "There are many parts, so building the model takes a while. The quantities are available at once."))
        if v["jack"] < 50 - 1e-6:
            bad.append(_t(f"建枠の下端が低すぎます。敷板 {v['sole']:g} mm とジャッキの出 50 mm 以上が入るように、GL＋{v['sole'] + 50:g} 以上にしてください。",
                          f"The frames are too low. Use GL +{v['sole'] + 50:g} or more, to fit the {v['sole']:g} mm sole board and at least 50 mm of jack."))
        if most > LONG_JACK + 1e-6:
            bad.append(_t(f"地面の高低差が {self.high - self.low:,.0f} mm あり、ジャッキで合わせきれません（{most:,.0f} mm 必要）。線を高さごとに分けてください。",
                          f"The ground varies by {self.high - self.low:,.0f} mm, more than the jacks can take up ({most:,.0f} mm). Split the line by level."))
        elif most > JACK + 1e-6:
            good.append(_t("ジャッキの出が 250 mm を超える所は、ロングジャッキベースにしました。", "Long jack bases are used where the extension exceeds 250 mm."))
        rails = [tuple(v[name + end] for end in ("_low", "_mid", "_top")) for name in (("rail", "cap") if self.lifts > 1 else ("cap",))]
        if any(not low < mid < top for low, mid, top in rails):
            bad.append(_t("さんの高さは、下さん・中さん・上さんの順に高くしてください。", "Rail heights must rise from bottom to middle to top."))
        if any(not 150 <= low <= 400 for low, _, _ in rails):
            good.append(_t("下さんの高さは、床から 15〜40 cm にしてください（安衛則563条）。", "The bottom rail must be 15 to 40 cm above the deck (Japanese rule)."))
        if any(not 350 <= mid <= 500 for _, mid, _ in rails):
            good.append(_t("妻側の中さんは、床から 35〜50 cm にしてください（安衛則563条）。", "The middle rail at the ends must be 35 to 50 cm above the deck (Japanese rule)."))
        if any(top < 900 for _, _, top in rails):
            good.append(_t("上さんは、床から 90 cm 以上にするのが安心です。", "A top rail of 90 cm or more is recommended."))
        if self.openings and self.lifts > 1:
            good.append(_t("角では、人が通れるように、内側の交さ筋かいを2段目から上だけ外しています（1か所1スパン）。",
                           "At corners, one inner cross brace is left out from the second lift up so that people can pass."))
        if v["brackets"]:
            self._check_brackets(bad, good)
        if v["asagao"]:
            self._check_asagao(bad, good)
        if v["stairs"] and not self.stair_ok():
            good.append(_t("階段は、高さ 1700 で幅 1219 か 914 の枠にだけ付けられます。今は付きません。",
                           "Stairs fit only 1700 mm high frames, 1219 or 914 mm wide. None will be placed."))
        elif v["stairs"] and not any(round(s) == 1829 for r in self.runs for s in r.spans):
            good.append(_t("階段を付ける 1829 のスパンがありません。", "There is no 1829 mm bay for the stairs."))
        elif v["stairs"]:
            made = self._choose_stairs()
            if len(made) < v["stairs"]:
                good.append(_t(f"階段は、となり合う 1829 のスパンを2つずつ使います。場所が足りないので、{len(made)} か所に付けます。",
                               f"Each flight of stairs uses two neighbouring 1829 mm bays. There is room for {len(made)}."))
            if self.lifts > 1 and any(s.one == s.two for s in made):
                good.append(_t("1829 のスパンが2つ並ぶ所がないので、階段を同じスパンに重ねます。床の開口が上から下まで通るので、線かスパンを見直してください。",
                               "There are no two neighbouring 1829 mm bays, so the stairs are stacked in one bay and the openings line up from top to bottom. Change the line or the bay length."))
            if any(s.door is not None for s in made):
                good.append(_t("階段の入り口は、1段目の外側の交さ筋かいを1スパンだけ外しています。まわりの補強は、組立図で確かめてください。",
                               "At each stair entrance, one outer cross brace is left out on the first lift. Check the bracing around it on your erection drawing."))
            else:
                good.append(_t("階段の入り口にするスパンがないので、足場の端（妻側）から入ります。", "There is no bay for a stair entrance, so people enter from the end of the scaffold."))
        if self.stair_ok() and v["stairs"] and self.width < 1000:
            good.append(_t("幅 914 の枠で階段を付けた所は、横に残る床の幅が 24 cm です（作業床は 40 cm 以上が必要）。幅 1219 の枠がおすすめです。",
                           "With 914 mm frames, only a 24 cm deck remains beside the stairs (a working deck needs 40 cm). 1219 mm frames are better."))
        if v["ties"] and v["tie_gap"] > TIES[-1][1]:
            good.append(_t(f"壁つなぎが届きません。一番長い物で {TIES[-1][1]} mm です。", f"The wall ties do not reach. The longest one is {TIES[-1][1]} mm."))
        if v["ties"]:
            wide = v["tie_spans"] * v["span"]
            tall = v["tie_lifts"] * self.pitch
            if wide > 8000 or tall > 9000:
                good.append(_t(f"壁つなぎの間隔（縦 {tall / 1000:.1f} m・横 {wide / 1000:.1f} m）が、わく組足場の上限（縦 9 m・横 8 m）を超えています。",
                               f"Tie spacing ({tall / 1000:.1f} m high, {wide / 1000:.1f} m wide) exceeds the limit of 9 m and 8 m."))
        elif not v["struts"] and self.top > 5000:
            good.append(_t("高さ 5 m 以上の足場には、壁つなぎか控えが必要です。", "Scaffolds 5 m or higher need wall ties or struts."))
        if v["struts"] and self.strut_shape()[2] > PIPES[-1]:
            good.append(_t(f"控えの単管が {self.strut_shape()[2] / 1000:.1f} m になり、つないで使います。曲がりやすいので、取り付ける段を下げるか、途中を支えてください。",
                           f"The struts are {self.strut_shape()[2] / 1000:.1f} m long and need a coupler. Attach them lower or brace them midway."))
        if self.top > 45000:
            good.append(_t("高さが 45 m を超えます。強度の検討が必要です。", "The scaffold is higher than 45 m and needs a structural check."))
        elif self.top >= 10000:
            good.append(_t("高さ 10 m 以上で 60 日以上置く足場は、労働基準監督署への計画の届出が必要です。",
                           "In Japan, scaffolds 10 m or higher standing 60 days or more must be reported in advance."))
        return bad, good

    def _check_brackets(self, bad, good):
        v = self.v
        rows, board, _ = self.bracket_rows()
        width = len(rows) * board
        for side, _rail in self.bracket_sides():
            if not self._bracket_groups(side):
                bad.append(_t("ブラケットを付けられる支柱が、2本以上並んでいません。", "There are not two posts in a row for the brackets."))
            for deck in self.bracket_heights():
                trouble = self._bracket_clash(deck, side)
                if not trouble:
                    continue
                advice = self.bracket_advice(deck, side)
                hint = _t(f"GL＋{advice:,.0f} なら付きます。", f"GL +{advice:,.0f} works.") if advice is not None else ""
                if trouble == "out":
                    bad.append(_t(f"GL＋{deck - self.high:,.0f} のブラケットは、金具が建枠の柱から外れます。", f"The brackets at GL +{deck - self.high:,.0f} miss the frame posts. ") + hint)
                else:
                    good.append(_t(f"GL＋{deck - self.high:,.0f} のブラケットは、金具が枠のつなぎ目・筋かいのピン・壁つなぎなどに近すぎます。",
                                   f"The brackets at GL +{deck - self.high:,.0f} are too close to a frame joint, brace pin or tie. ") + hint)
        if width < 400:
            good.append(_t(f"ブラケットの床の幅が {width / 10:.0f} cm です。作業床は 40 cm 以上が必要です（安衛則563条）。", f"The bracket platform is {width / 10:.0f} cm wide. A working deck needs 40 cm (Japanese rule)."))
        if v["bracket_side"] != "out" and v["bracket_wide"] > v["tie_gap"] - 20:
            good.append(_t(f"建物の側のブラケット（幅 {v['bracket_wide']:g}）が、建物に当たります。枠の柱から建物までは {v['tie_gap']:g} mm です。",
                           f"The brackets ({v['bracket_wide']:g} wide) hit the building, which is {v['tie_gap']:g} mm from the posts."))
        if v["bracket_side"] != "wall" and not v["bracket_rail"] and max(self.bracket_heights()) - self.low >= 2000:
            good.append(_t("高さ 2 m 以上のブラケットの外側は、手すりなどの落ちない備えが要ります（安衛則563条）。", "Bracket platforms 2 m or higher need fall protection on the outer edge (Japanese rule)."))
        if v["bracket_side"] != "wall" and v["struts"]:
            good.append(_t("外側のブラケットは、控えの単管と当たることがあります。位置を確かめてください。", "Brackets on the outside may clash with the raking struts. Check their positions."))
        if v["bracket_side"] != "wall" and v["stairs"] and v["bracket_level"] < 2100 and any(s.door is not None for s in self._choose_stairs()):
            good.append(_t("外側のブラケットが、階段の入り口の上で頭より低い所に来ます。入り口の所の部材を消すか、高さを上げてください。",
                           "The outer brackets pass below head height at the stair entrance. Erase the parts there or raise the brackets."))
        good.append(_t("ブラケットに載せられる重さは、製品の資料で確かめてください。1か所に人や材料を集めないでください。", "Check the bracket's load limit in its data sheet, and do not gather people or materials in one place."))

    # ------------------------------------------------------------ 一覧
    def layout_rows(self):
        """辺ごとの割付: [(番号, 線の長さ, スパンの内訳, 枠組の長さ, 突き当たる所を単管と板でつなぐ長さ), ...]"""
        out = []
        for i, made in enumerate(self.by_side):
            spans = [x for run in made for x in run.spans]
            kinds = [(x, spans.count(x)) for x in SPANS if spans.count(x)]
            text = " + ".join(f"{x:g}×{n}" for x, n in kinds) or _t("枠なし（となりの枠どうしを直接つなぐ）", "none (neighbours joined directly)")
            tubes = sum(b.start - a.start - a.length for a, b in zip(made, made[1:]))
            if not made:
                tubes = max(self._cross_length(i, y) for y in (self.half, -self.half))
            for near, corner in ((0, i), (-1, i + 1)):
                if not made or self.kinds[i][near] in ("free", "pass"):
                    continue
                edge = made[0].start if near == 0 else self.sizes[i] - made[-1].start - made[-1].length
                if self.kinds[i][near] == "direct":
                    tubes += edge
                else:
                    t = self.turns[corner]
                    face = max((self.half - y * math.cos(t)) / math.sin(abs(t)) for y in (self.half, -self.half))
                    tubes += max(edge - face, edge - 2 * self.half / math.sin(abs(t)) + face)
            out.append((i + 1, self.sizes[i], text, sum(spans), tubes))
        return out


def merge(scaffolds):
    """足場が何本かあるとき、数量を合わせる。[(区分, 品名, 規格, 数量, 単位, 単位質量, 概算か), ...]"""
    total = {}
    for item in scaffolds:
        for key, (number, unit, weight, about) in item.amounts.items():
            row = total.setdefault(key, [0, unit, weight, about])
            row[0] += number
    order = {key: i for i, key in enumerate(total)}

    def _rank(key):                                         # 区分ごとに、品名は出た順、規格は長い順
        names = [k for k in order if k[:2] == key[:2]]
        sizes = [float(s) for s in key[2].replace("×", " ").replace("L=", " ").replace("（", " ").replace("）", " ").replace(",", " ").split()
                 if s.replace(".", "", 1).isdigit()]
        first = key[0].split(" ")[0]
        return int(first) if first.isdigit() else 99, key[0], min(order[k] for k in names), [-s for s in sizes], key[2]

    return [key + tuple(total[key]) for key in sorted(total, key=_rank)]

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SignBoard.py
"""工事現場と道路の看板・標識の一覧（FreeCAD には依存しない）

標識の番号と大きさは「道路標識、区画線及び道路標示に関する命令」の並びに合わせてある。
絵は、この作業台のために描いた簡略な物で、命令の標準の図そのものではない。
"""
import math

import Core.SignArt as Art
from Core.Language import localize
from Core.SignArt import BLACK, BLUE, GRAY, GREEN, ORANGE, RED, WHITE, YELLOW, Board, box, circle

CREAM = (1.0, 0.97, 0.80)
GROUPS = [
    ("work", "工事看板（工事中・お願い）", "Construction notices"),
    ("traffic", "工事の交通規制（矢印板・迂回路など）", "Work zone traffic control"),
    ("keepout", "立入禁止・防犯", "Keep out, security"),
    ("safety", "安全（禁止・注意・保護具・衛生）", "Safety"),
    ("waste", "産業廃棄物・分別", "Industrial waste"),
    ("legal", "法令の掲示（許可票・労災・石綿など）", "Legal notices"),
    ("warn", "交通標識: 警戒", "Road signs: warning"),
    ("rule", "交通標識: 規制", "Road signs: regulatory"),
    ("guide", "交通標識: 指示", "Road signs: instruction"),
    ("plate", "交通標識: 補助標識", "Road signs: supplementary plates"),
    ("mirror", "カーブミラー（道路反射鏡）", "Traffic mirrors"),
    ("free", "自由な文字の看板", "Your own text"),
]
# 法令の掲示の、入力欄の見出しの英語（看板そのものの文字は、日本語のまま）
LABELS = {
    "アーク溶接": "Arc welding", "ガス会社": "Gas company", "ガス溶接": "Gas welding", "コンクリート造の工作物の解体等": "Demolition of concrete structures", "フォークリフト": "Forklift",
    "一般建設業又は特定建設業の別": "General or special construction license", "不整地運搬車": "Rough-terrain dumper", "主任技術者の氏名専任の有無": "Chief engineer, full-time or not",
    "事業の期間": "Period of operations", "事業主の住所氏名": "Employer's address and name", "事業主代理人の氏名": "Employer's representative", "事業場の名称": "Name of the workplace",
    "代表者の氏名": "Name of the company head", "低圧電気取扱": "Low-voltage electrical work", "作業の名称": "Name of the work", "作業の期間": "Work period",
    "作業の種類・方法": "Type and method of work", "作業主任者の氏名": "Name of the operations chief", "使用の期間": "Period of use", "保険関係成立年月日": "Date the insurance took effect",
    "備考": "Remarks", "元請業者": "Main contractor", "元請業者（工事の施工者）": "Main contractor (builder)", "労働保険番号": "Labor insurance number", "労働基準監督署": "Labor standards office",
    "占用の期間": "Period of occupancy", "取り扱いの注意": "Handling precautions", "商号、名称又は氏名": "Trade name or personal name", "商号又は名称": "Trade name", "土止め支保工": "Trench shoring",
    "地山の掘削": "Ground excavation", "型枠支保工の組立て等": "Formwork support assembly", "届出先": "Notified to", "届出年月日": "Date of notification",
    "届出年月日・届出先": "Date and place of notification", "工事の名称": "Name of the project", "工事施工者氏名": "Name of the builder", "工事現場管理者氏名": "Name of the site manager",
    "工事監理者氏名": "Name of the construction supervisor", "工期": "Construction period", "廃棄物の種類": "Type of waste", "建築主又は築造主氏名": "Name of the building owner",
    "建築確認に係るその他の事項": "Other items of the building confirmation", "技術管理者の氏名": "Name of the technical manager", "掲示した年月日": "Date posted", "救急・消防": "Ambulance and fire",
    "施工者　連絡先": "Builder's contact", "最大保管高さ": "Maximum storage height", "有機溶剤": "Organic solvents", "木造建築物の組立て等": "Timber building assembly", "水道局": "Water utility",
    "法人である場合の代表者の氏名": "Representative, if a corporation", "注文者の氏名": "Name of the client", "玉掛け": "Slinging", "玉掛け技能講習修了者": "Certified slinger", "現場の住所": "Site address",
    "現場代理人": "Site representative", "現場責任者": "Person in charge of the site", "産業廃棄物の種類": "Type of industrial waste", "病院": "Hospital", "発注者": "Client",
    "発注者又は自主施工者": "Client or self-builder", "登録年月日": "Registration date", "登録番号": "Registration number", "石綿": "Asbestos", "確認年月日番号": "Confirmation date and number",
    "確認済証交付者": "Issuer of the confirmation", "移動式クレーン": "Mobile crane", "積替えのための保管上限": "Storage limit before transfer", "管理者の氏名又は名称": "Name of the manager",
    "管理責任者の氏名": "Name of the person responsible", "締固め用機械": "Compaction machinery", "職務": "Duties", "設計者氏名": "Name of the designer",
    "許可した警察署": "Police station that issued the permit", "許可を受けた建設業": "Licensed type of construction", "許可年月日": "Permit date", "許可番号": "Permit number",
    "調査の方法": "Survey method", "調査の結果": "Survey result", "調査を行った者": "Surveyed by", "調査終了年月日": "Date the survey was completed", "警察": "Police",
    "資格名資格者証交付番号": "Qualification and certificate number", "足場の組立て等": "Scaffold assembly", "車両系建設機械": "Construction machinery", "連絡先": "Contact",
    "道路使用許可番号": "Road use permit number", "道路占用許可番号": "Road occupancy permit number", "道路管理者": "Road authority", "酸素欠乏危険作業": "Work with oxygen deficiency risk",
    "電力会社": "Power company", "高所作業車": "Aerial work platform",
}
SIGNS = []                      # 看板の一覧（Sign）
BY_KEY = {}


class Sign:
    """1種類の看板。fields = [(鍵, 日本語の見出し, 英語の見出し, はじめの文字), ...]。draw(文字の辞書) で Board を返す"""
    def __init__(self, group, ja, en, size, work, fields=(), post=None, mirror=None):
        self.group, self.ja, self.en, self.size, self.work = group, ja, en, size, work
        self.fields = [(key, title, LABELS.get(other, other), text) for key, title, other, text in fields]
        self.mirror = mirror            # カーブミラーのときの寸法（ほかは None）
        self.road = group in ("warn", "rule", "guide", "plate")
        self.post = post or ("pole" if self.road else "stand" if group in ("work", "traffic") and size[1] >= 700 else "legs" if size[1] >= 500 else "none")
        self.key = f"{group}:{ja}"

    def draw(self, words=None):
        v = {k: text for k, _ja, _en, text in self.fields}
        v.update({k: t for k, t in (words or {}).items() if k in v})
        v = {k: str(t).replace("｜", "\n").replace("|", "\n") for k, t in v.items()}
        return self.work(v)


def _put(*args, **more):
    sign = Sign(*args, **more)
    assert sign.key not in BY_KEY, sign.key
    BY_KEY[sign.key] = sign
    SIGNS.append(sign)


TEXT = ("text", "文字", "Text")


# ---------------------------------------------------------------- 工事看板
def _tall(color, back, band):
    """縦書きの看板（550 × 1400）"""
    def _work(v, w=550, h=1400):
        b = Board(w, h)
        b.fill(back)
        b.frame(12, 12, w - 24, h - 24, 8, color, 10)
        low = 40
        if band:
            b.stripes(20, 20, w - 40, 110, 55)
            low = 150
        top = h - 40
        if v.get("sub"):
            b.text(v["sub"], 45, low, w - 90, 150, BLACK if back == WHITE else color)
            low += 165
        b.text(v["text"], 50, low, w - 100, top - low, color, vertical=True)
        return b
    return _work


def tall(group, ja, en, text, color=RED, back=WHITE, sub="", band=False):
    _put(group, ja, en, (550, 1400), _tall(color, back, band), [TEXT + (text,), ("sub", "下の小さい文字", "Small text below", sub)])


def _explain(v):
    """工事標示板（道路工事の標示の決まりの並び）1100 × 1400"""
    b = Board(1100, 1400)
    b.fill(WHITE)
    b.frame(20, 20, 1060, 1360, 10, BLACK, 20)
    b.rect(50, 1130, 1000, 220, BLUE, 12)
    b.text(v["hello"], 80, 1150, 940, 180, WHITE)
    b.text(v["what"], 80, 960, 940, 150, BLUE)
    b.text(v["term"], 80, 800, 940, 140, BLACK)
    b.text(v["hours"], 80, 680, 940, 100, BLACK)
    b.rect(50, 640, 1000, 5, BLACK)
    b.rect(50, 500, 1000, 125, BLUE, 12)
    b.text(v["kind"], 80, 515, 940, 95, WHITE)
    b.rect(50, 480, 1000, 5, BLACK)
    for y, title, who, phone in ((270, "発注者", v["owner"], v["tel1"]), (70, "施工者", v["maker"], v["tel2"])):
        b.text(title, 70, y + 60, 150, 70, BLACK)
        b.text(who, 250, y + 95, 780, 85, BLACK, "left")
        b.text("電話 " + v[{"発注者": "tel1", "施工者": "tel2"}[title]], 250, y, 780, 80, BLACK, "left")
    return b


def _big(v):
    """「工事中」の大きな看板 1100 × 1400"""
    b = Board(1100, 1400)
    b.fill(WHITE)
    b.frame(20, 20, 1060, 1360, 14, RED, 20)
    b.stripes(45, 45, 1010, 170, 90)
    b.text(v["text"], 80, 720, 940, 580, RED)
    b.text(v["sub"], 80, 235, 940, 75, BLACK)
    b.inside(550, 520, 390, Art.worker, BLACK)
    return b


def _wide(color, back, picture=None, light=None, size=(1400, 550)):
    """横長の看板。picture があれば左に絵"""
    def _work(v):
        w, h = size
        b = Board(w, h)
        b.fill(back)
        b.frame(12, 12, w - 24, h - 24, 8, color, 10)
        x = 45
        if picture:
            b.inside(40 + (h - 80) / 2, h / 2, h - 90, picture, *([color, light or back] if light is not False else [color]))
            x = h - 10
        sub = v.get("sub", "")
        low = 40 + (h * 0.26 if sub else 0)
        b.text(v["text"], x, low, w - x - 45, h - 40 - low, color)
        if sub:
            b.text(sub, x, 38, w - x - 45, h * 0.22, BLACK if back == WHITE else color)
        return b
    return _work


for _ja, _en, _text, _sub in (
        ("工事中", "Under construction", "工事中", "ご協力をお願いします"), ("工事中につき徐行", "Drive slowly, work ahead", "工事中徐行", ""),
        ("ご迷惑をおかけします", "Sorry for the inconvenience", "ご迷惑を|おかけします", "工事中"), ("段差注意", "Mind the step", "段差注意", "徐行してください"),
        ("足元注意", "Watch your step", "足元注意", ""), ("頭上注意", "Mind your head", "頭上注意", ""),
        ("路面凹凸あり", "Uneven road surface", "路面凹凸あり", "徐行"), ("砂利道注意", "Gravel road", "砂利道注意", "スリップ注意"),
        ("鉄板あり すべり注意", "Steel plates, slippery", "鉄板あり|すべり注意", ""), ("この先工事中", "Work ahead", "この先工事中", "徐行"),
        ("工事用車両出入口", "Construction vehicle entrance", "工事用車両|出入口", ""), ("車両出入口につき駐車禁止", "Entrance, no parking", "出入口につき|駐車禁止", ""),
        ("舗装工事中", "Paving work", "舗装工事中", ""), ("水道工事中", "Water main work", "水道工事中", ""), ("下水道工事中", "Sewer work", "下水道工事中", ""),
        ("ガス工事中", "Gas main work", "ガス工事中", "火気厳禁"), ("電気工事中", "Electrical work", "電気工事中", ""), ("電話工事中", "Telephone line work", "通信工事中", ""),
        ("測量中", "Surveying", "測量中", "ご協力をお願いします"), ("点検作業中", "Inspection in progress", "点検作業中", ""), ("除草作業中", "Mowing", "除草作業中", "飛び石注意"),
        ("高所作業中", "Work at height", "高所作業中", "頭上注意"), ("クレーン作業中", "Crane in operation", "クレーン|作業中", "頭上注意"),
        ("橋梁補修工事中", "Bridge repair work", "橋梁補修|工事中", ""), ("河川工事中", "River work", "河川工事中", "立入禁止"), ("夜間工事中", "Night work", "夜間工事中", ""),
        ("歩行者通路", "Pedestrian way", "歩行者通路", ""), ("お急ぎのところすみません", "Thank you for your patience", "お急ぎのところ|ご協力ありがとう|ございます", "")):
    tall("work", _ja, _en, _text, RED if _ja not in ("歩行者通路", "お急ぎのところすみません", "ご迷惑をおかけします") else BLUE, sub=_sub, band=_ja in ("段差注意", "工事中", "この先工事中", "頭上注意", "足元注意"))
_put("work", "工事中（大・絵入り）", "Under construction (large)", (1100, 1400), _big, [TEXT + ("工事中",), ("sub", "下の文字", "Text below", "ご協力をお願いします")])
_put("work", "工事標示板（工事の内容・期間・施工者）", "Work information board", (1100, 1400), _explain, [
    ("hello", "挨拶文", "Greeting", "ご迷惑をおかけします"), ("what", "工事内容", "Work", "舗装の修繕を|行っています"), ("term", "工事期間", "Period", "令和　年　月　日まで"),
    ("hours", "時間帯", "Hours", "時間帯　９：００～１７：００"), ("kind", "工事種別", "Kind", "舗装修繕工事"), ("owner", "発注者", "Client", "○○市役所　道路課"),
    ("tel1", "発注者の電話", "Client phone", "000-000-0000"), ("maker", "施工者", "Contractor", "○○建設株式会社"), ("tel2", "施工者の電話", "Contractor phone", "000-000-0000")])


def _info(v):
    """工事情報看板: 工事の予告と問い合わせ先"""
    b = Board(1100, 1400)
    b.fill(WHITE)
    b.frame(20, 20, 1060, 1360, 10, BLUE, 20)
    b.rect(50, 1160, 1000, 190, BLUE, 12)
    b.text(v["head"], 80, 1175, 940, 160, WHITE)
    b.text(v["text"], 80, 760, 940, 370, BLACK)
    b.rect(80, 730, 940, 4, GRAY)
    b.text(v["term"], 80, 560, 940, 150, BLUE)
    b.text(v["note"], 80, 330, 940, 210, BLACK)
    b.rect(80, 300, 940, 4, GRAY)
    b.text(v["who"], 80, 60, 940, 220, BLACK)
    return b


_put("work", "工事情報看板（予告）", "Advance notice of work", (1100, 1400), _info, [
    ("head", "見出し", "Heading", "工事のお知らせ"), ("text", "内容", "Text", "この付近で、下水道管を|新しくする工事を|予定しています"), ("term", "期間", "Period", "令和　年　月　日 ～|令和　年　月　日"),
    ("note", "お願い", "Request", "車の通行を規制することがあります|ご協力をお願いします"), ("who", "問い合わせ先", "Contact", "○○市役所　下水道課|電話 000-000-0000")])
_put("work", "週間工程表（書き込み用）", "Weekly schedule (to write on)", (900, 600), lambda v: _week(v), [("head", "見出し", "Heading", "作業のお知らせ"), ("who", "施工者", "Contractor", "○○建設株式会社　電話 000-000-0000")])


def _week(v):
    b = Board(900, 600)
    b.fill(WHITE)
    b.rect(0, 500, 900, 100, GREEN)
    b.text(v["head"], 30, 510, 840, 80, WHITE)
    for i, day in enumerate("月火水木金土日"):
        x = 25 + i * 122
        b.rect(x, 420, 118, 60, GREEN if i < 5 else BLUE if i == 5 else RED)
        b.text(day, x, 425, 118, 50, WHITE)
        b.frame(x, 100, 118, 318, 3, GRAY)
    b.text(v["who"], 30, 25, 840, 55, BLACK)
    return b


# ---------------------------------------------------------------- 工事の交通
def _arrow_board(color, back, left):
    def _work(v):
        b = Board(550, 500 if not v.get("sub") else 650)
        b.fill(back)
        low = 0
        if v.get("sub"):
            b.text(v["sub"], 30, 20, 490, 120, color)
            low = 140
        y = low + 250
        if back == WHITE:
            b.frame(12, 12, 526, b.h - 24, 10, color, 10)
        pts = [(470, y), (80, y)] if left else [(80, y), (470, y)]
        b.arrow(pts, 130, color, 2.5, 190)
        return b
    return _work


def _chevron(left):
    def _work(v):
        b = Board(1200, 400)
        b.fill(YELLOW)
        for i in range(4):
            x = 60 + i * 290
            p = [(x, 40), (x + 110, 40), (x + 230, 200), (x + 110, 360), (x, 360), (x + 120, 200)]
            b.poly([(1200 - q[0], q[1]) for q in p] if left else p, BLACK)
        return b
    return _work


for _c, _b, _ja, _en in ((RED, WHITE, "赤矢印・白地", "red on white"), (WHITE, RED, "白矢印・赤地", "white on red"), (BLACK, YELLOW, "黒矢印・黄地", "black on yellow"), (WHITE, GREEN, "白矢印・緑地", "white on green")):
    for _left in (False, True):
        _put("traffic", f"矢印板 {'左' if _left else '右'}（{_ja}）", f"Arrow board, {'left' if _left else 'right'} ({_en})", (550, 500), _arrow_board(_c, _b, _left), [("sub", "下の文字（空でもよい）", "Text below (optional)", "")], post="stand")
for _left in (False, True):
    _put("traffic", f"矢羽根板 {'左' if _left else '右'}（黄地・横長）", f"Chevron board, {'left' if _left else 'right'}", (1200, 400), _chevron(_left), post="stand")


def _detour(way):
    def _work(v):
        b = Board(1100, 900)
        b.fill(ORANGE)
        b.frame(18, 18, 1064, 864, 12, BLACK, 20)
        b.text(v["text"], 60, 560, 980, 270, BLACK)
        y = 330
        pts = {"right": [(180, y), (920, y)], "left": [(920, y), (180, y)], "up": [(550, 140), (550, 530)],
               "turn_r": [(380, 130), (380, 420), (800, 420)], "turn_l": [(720, 130), (720, 420), (300, 420)]}[way]
        b.arrow(pts, 95, BLACK, 2.6, 170)
        b.text(v["sub"], 60, 40, 980, 85, BLACK)
        return b
    return _work


for _key, _ja, _en in (("right", "右", "right"), ("left", "左", "left"), ("up", "直進", "straight"), ("turn_r", "この先右折", "turn right"), ("turn_l", "この先左折", "turn left")):
    _put("traffic", f"まわり道（{_ja}）", f"Detour, {_en}", (1100, 900), _detour(_key), [TEXT + ("まわり道",), ("sub", "下の文字", "Text below", "")])


def _closed(v):
    """通行止めの看板（標識と文字）"""
    b = Board(1100, 1400)
    b.fill(WHITE)
    b.frame(20, 20, 1060, 1360, 14, RED, 20)
    b.disc(550, 940, 350, RED)
    b.disc(550, 940, 290, WHITE)
    b.cross(550, 940, 420, 62, RED)
    b.text(v["text"], 80, 330, 940, 220, RED)
    b.text(v["sub"], 80, 70, 940, 230, BLACK)
    return b


def _turns(v):
    """片側交互通行"""
    b = Board(1100, 1400)
    b.fill(YELLOW)
    b.frame(20, 20, 1060, 1360, 14, BLACK, 20)
    b.text(v["text"], 80, 1000, 940, 320, BLACK)
    b.rect(180, 330, 14, 620, BLACK)
    b.rect(906, 330, 14, 620, BLACK)
    b.stripes(560, 480, 340, 300, 60, RED, WHITE)
    b.arrow([(330, 340), (330, 940)], 60, BLACK, 2.8)
    b.arrow([(460, 940), (460, 340)], 60, RED, 2.8)
    b.text(v["sub"], 80, 70, 940, 210, BLACK)
    return b


def _narrow(v):
    """この先幅員減少・車線減少"""
    b = Board(1100, 1400)
    b.fill(YELLOW)
    b.frame(20, 20, 1060, 1360, 14, BLACK, 20)
    b.text(v["text"], 80, 1020, 940, 300, BLACK)
    b.line([(250, 330), (250, 960)], 30, BLACK, "flat")
    b.line([(850, 330), (850, 560), (610, 740), (610, 960)], 30, BLACK, "flat")
    b.arrow([(410, 340), (410, 940)], 60, BLACK, 2.6)
    b.arrow([(720, 340), (720, 500), (530, 680), (530, 760)], 50, BLACK, 2.6)
    b.text(v["sub"], 80, 70, 940, 210, BLACK)
    return b


_put("traffic", "通行止め", "Road closed", (1100, 1400), _closed, [TEXT + ("通行止め",), ("sub", "下の文字", "Text below", "工事期間　令和　年　月　日まで|まわり道をお願いします")])
_put("traffic", "歩行者通行止め", "Closed to pedestrians", (1100, 1400), _closed, [TEXT + ("歩行者通行止め",), ("sub", "下の文字", "Text below", "反対側の歩道を|お通りください")])
_put("traffic", "片側交互通行", "Alternating one-way traffic", (1100, 1400), _turns, [TEXT + ("片側交互通行",), ("sub", "下の文字", "Text below", "誘導員の指示に|従ってください")])
_put("traffic", "この先車線減少", "Lane ends ahead", (1100, 1400), _narrow, [TEXT + ("この先車線減少",), ("sub", "下の文字", "Text below", "徐行")])
_put("traffic", "この先幅員減少", "Road narrows ahead", (1100, 1400), _narrow, [TEXT + ("この先幅員減少",), ("sub", "下の文字", "Text below", "対向車注意")])


def _ahead(v):
    """予告看板（何 m 先）"""
    b = Board(1100, 1400)
    b.fill(WHITE)
    b.frame(20, 20, 1060, 1360, 14, BLACK, 20)
    b.inside(550, 1010, 640, _diamond_worker)
    b.text(v["far"], 80, 430, 940, 230, RED)
    b.text(v["text"], 80, 200, 940, 210, BLACK)
    b.text(v["sub"], 80, 60, 940, 120, BLACK)
    return b


def _diamond_worker(b):
    b.poly([(0, -0.5), (0.5, 0), (0, 0.5), (-0.5, 0)], BLACK)
    b.poly([(0, -0.475), (0.475, 0), (0, 0.475), (-0.475, 0)], YELLOW)
    b.inside(0, 0, 0.48, Art.worker, BLACK)


for _far in ("50", "100", "200", "300", "500"):
    _put("traffic", f"{_far}m先工事中（予告）", f"Work {_far} m ahead", (1100, 1400), _ahead, [("far", "距離", "Distance", f"{_far}m先"), TEXT + ("工事中",), ("sub", "下の文字", "Text below", "徐行してください")])
for _ja, _en, _text, _c, _b in (
        ("徐行", "Slow down", "徐行", RED, WHITE), ("最徐行", "Dead slow", "最徐行", RED, WHITE), ("止まれ 一時停止", "Stop", "一時停止", WHITE, RED),
        ("信号に従ってください", "Obey the signal", "信号に従って|ください", BLUE, WHITE), ("停止位置", "Stop line", "停止位置", RED, WHITE), ("対面通行", "Two-way traffic", "対面通行", BLACK, YELLOW),
        ("大型車通行止め", "No large vehicles", "大型車|通行止め", RED, WHITE), ("車両通行止め", "No vehicles", "車両通行止め", RED, WHITE), ("関係車両以外通行止め", "Authorized vehicles only", "関係車両以外|通行止め", RED, WHITE),
        ("この先行き止まり", "Dead end", "この先|行き止まり", RED, WHITE), ("この先通り抜けできません", "No through road", "この先通り|抜けできません", RED, WHITE), ("駐車禁止", "No parking", "駐車禁止", RED, WHITE),
        ("歩行者優先", "Pedestrians first", "歩行者優先", GREEN, WHITE), ("自転車は降りて通行", "Cyclists dismount", "自転車は|降りてください", BLUE, WHITE), ("誘導員の指示に従ってください", "Follow the flagger", "誘導員の指示に|従ってください", BLUE, WHITE),
        ("路肩注意", "Soft shoulder", "路肩注意", BLACK, YELLOW), ("スリップ注意", "Slippery", "スリップ注意", BLACK, YELLOW), ("追突注意", "Beware of rear-end collisions", "追突注意", BLACK, YELLOW), ("規制終了", "End of restriction", "規制終了|ご協力ありがとう", GREEN, WHITE)):
    tall("traffic", _ja, _en, _text, _c, _b)
for _way in ("right", "left"):
    def _foot(v, way=_way):
        b = Board(1100, 700)
        b.fill(WHITE)
        b.frame(16, 16, 1068, 668, 10, BLUE, 16)
        b.inside(200, 420, 380, Art.walker, BLUE, flip=way == "left")
        pts = [(420, 430), (1000, 430)]
        b.arrow(pts if way == "right" else pts[::-1], 90, BLUE, 2.6, 160)
        b.text(v["text"], 60, 50, 980, 150, BLUE)
        return b
    _put("traffic", f"歩行者通路（{'右' if _way == 'right' else '左'}矢印・絵入り）", f"Pedestrian way, {_way}", (1100, 700), _foot, [TEXT + ("歩行者はこちらへ",)])


# ---------------------------------------------------------------- 立入禁止
def _stop(v):
    """手の絵の立入禁止"""
    b = Board(900, 1200)
    b.fill(WHITE)
    b.frame(16, 16, 868, 1168, 12, RED, 20)
    b.stripes(35, 1040, 830, 125, 70)
    b.disc(450, 740, 260, RED)
    b.inside(450, 745, 400, Art.hand, WHITE)
    b.text(v["text"], 60, 240, 780, 210, RED)
    b.text(v["sub"], 60, 55, 780, 165, BLACK)
    return b


def _no(picture):
    """赤い円と斜めの線の禁止の絵"""
    def _work(b):
        b.disc(0, 0, 0.5, RED)
        b.disc(0, 0, 0.41, WHITE)
        b.inside(0, 0, 0.56, picture, BLACK, *([WHITE] if picture in WITH_LIGHT else []))
        k = 0.43 * math.sqrt(0.5)
        b.line([(-k, k), (k, -k)], 0.085, RED, "flat")
    return _work


WITH_LIGHT = {Art.car, Art.truck, Art.bus, Art.bicycle, Art.motorbike, Art.cart, Art.train, Art.excavator, Art.crane, Art.helmet, Art.mask, Art.goggles,
              Art.harness, Art.flame, Art.dropping}


def _picture(mark, color, size=(600, 800)):
    """上に絵、下に文字の看板"""
    def _work(v):
        w, h = size
        b = Board(w, h)
        b.fill(WHITE)
        b.frame(10, 10, w - 20, h - 20, 8, color, 14)
        tall_text = h * (0.32 if v.get("sub") else 0.24)
        b.inside(w / 2, tall_text + (h - tall_text) / 2, min(w * 0.82, (h - tall_text) * 0.86), mark)
        low = 35 + (h * 0.10 if v.get("sub") else 0)
        b.text(v["text"], 35, low, w - 70, tall_text - low + 10, color if color != YELLOW else BLACK)
        if v.get("sub"):
            b.text(v["sub"], 35, 30, w - 70, h * 0.09, BLACK)
        return b
    return _work


def pictured(group, ja, en, text, mark, color, sub=""):
    _put(group, ja, en, (600, 800), _picture(mark, color), [TEXT + (text,), ("sub", "下の小さい文字", "Small text below", sub)], post="legs")


_put("keepout", "立入禁止（手の絵）", "Keep out (hand)", (900, 1200), _stop, [TEXT + ("立入禁止",), ("sub", "下の文字", "Text below", "関係者以外の立ち入りを|お断りします")])
pictured("keepout", "関係者以外立入禁止（絵入り）", "Authorized personnel only", "関係者以外|立入禁止", _no(Art.walker), RED)
for _ja, _en, _text, _sub in (
        ("立入禁止", "Keep out", "立入禁止", ""), ("関係者以外立入禁止", "Authorized personnel only (tall)", "関係者以外|立入禁止", ""), ("危険 立入禁止", "Danger, keep out", "危険立入禁止", ""),
        ("危険 近寄るな", "Danger, stay away", "危険|近寄るな", ""), ("ここに入ってはいけません（子ども向け）", "Do not enter (for children)", "あぶないから|はいっては|いけません", ""), ("この中で遊ばないこと", "Do not play here", "この中で|あそばないこと", ""),
        ("作業中立入禁止", "Work in progress, keep out", "作業中|立入禁止", ""), ("私有地につき立入禁止", "Private property", "私有地につき|立入禁止", ""), ("通り抜け禁止", "No thoroughfare", "通り抜け禁止", ""), ("無断駐車禁止", "No unauthorized parking", "無断駐車禁止", "")):
    tall("keepout", _ja, _en, _text, RED, WHITE, _sub, band=True)
for _ja, _en, _text, _p, _light in (
        ("立入禁止（横長）", "Keep out (wide)", "立入禁止", Art.hand, None), ("開口部注意 立入禁止（横長）", "Opening, keep out (wide)", "開口部あり 立入禁止", Art.pit, None),
        ("重機作業中 立入禁止（横長）", "Machinery, keep out (wide)", "重機作業中 立入禁止", Art.excavator, None), ("つり荷の下 立入禁止（横長）", "Suspended load, keep out (wide)", "つり荷の下 立入禁止", Art.hook, None)):
    _put("keepout", _ja, _en, (1400, 450), _wide(RED, WHITE, _p, _light, (1400, 450)), [TEXT + (_text,), ("sub", "下の小さい文字", "Small text below", "")], post="legs")
_put("keepout", "防犯カメラ作動中", "Security camera in operation", (600, 800), lambda v: _picture(_camera, BLUE)(v), [TEXT + ("防犯カメラ|作動中",), ("sub", "下の小さい文字", "Small text below", "24時間録画しています")], post="legs")
_put("keepout", "立入禁止区域（帯付き）", "Restricted area", (1400, 550), lambda v: _taped(v), [TEXT + ("立入禁止区域",), ("sub", "下の文字", "Text below", "許可のない人は入れません")], post="legs")


def _camera(b):
    b.poly([(-0.36, 0.02), (0.14, 0.20), (0.20, 0.02), (-0.30, -0.16)], BLACK)
    b.poly([(0.17, 0.13), (0.30, 0.15), (0.34, 0.03), (0.21, 0.01)], BLACK)
    b.line([(-0.08, -0.06), (-0.14, -0.26), (-0.38, -0.26)], 0.06, BLACK)
    b.line([(-0.38, -0.12), (-0.38, -0.40)], 0.07, BLACK, "flat")


def _taped(v):
    b = Board(1400, 550)
    b.fill(WHITE)
    b.stripes(0, 0, 1400, 90, 60)
    b.stripes(0, 460, 1400, 90, 60)
    b.text(v["text"], 50, 210, 1300, 230, RED)
    b.text(v["sub"], 50, 105, 1300, 95, BLACK)
    return b


# ---------------------------------------------------------------- 安全
def _caution(picture):
    """黄色い三角の注意の絵"""
    def _work(b):
        for size, color in ((0.52, BLACK), (0.455, YELLOW)):
            p = [(size * 1.12 * math.cos(math.radians(a)), size * 1.12 * math.sin(math.radians(a)) - 0.12) for a in (90, 210, 330)]
            b.poly(Art.round_corners(p, 0.07 * size / 0.52), color)
        b.inside(0, -0.13, 0.46, picture, BLACK, *([YELLOW] if picture in WITH_LIGHT else []))
    return _work


def _must(picture):
    """青い円の、しなければならないことの絵"""
    def _work(b):
        b.disc(0, 0, 0.5, BLUE)
        b.inside(0, 0, 0.68, picture, WHITE, BLUE) if picture is not Art.walker else b.inside(0, 0, 0.68, picture, WHITE)
    return _work


def _green(picture):
    def _work(b):
        b.poly(box(-0.48, -0.48, 0.96, 0.96, 0.06), GREEN)
        b.inside(0, 0, 0.76, picture, WHITE, *([GREEN] if picture in WITH_LIGHT else []))
    return _work


def _cross_mark(b, c):
    b.poly(box(-0.14, -0.42, 0.28, 0.84), c)
    b.poly(box(-0.42, -0.14, 0.84, 0.28), c)


def _run(b, c):
    """非常口へ走る人（自作の簡略な絵）"""
    Art.person(b, c, (0.06, 0.34), [(0.0, 0.18), (-0.06, -0.06)], [[(0.0, 0.18), (0.18, 0.08), (0.28, 0.18)], [(0.0, 0.18), (-0.16, 0.12), (-0.26, -0.02)]],
               [[(-0.06, -0.06), (0.12, -0.16), (0.08, -0.40)], [(-0.06, -0.06), (-0.16, -0.24), (-0.36, -0.26)]])


for _ja, _en, _text, _p in (
        ("火気厳禁", "No open flames", "火気厳禁", Art.flame), ("禁煙", "No smoking", "禁煙", Art.cigarette), ("つり荷の下に入るな", "Do not walk under loads", "つり荷の下に|入るな", Art.hook),
        ("車両進入禁止", "No vehicles", "車両進入禁止", Art.car), ("昇降禁止", "Do not climb", "昇降禁止", Art.stairs), ("さわるな", "Do not touch", "さわるな", Art.hand), ("歩行禁止", "No walking", "歩行禁止", Art.walker),
        ("遊泳禁止", "No swimming", "遊泳禁止", Art.swimmer)):
    pictured("safety", f"禁止: {_ja}", f"Prohibition: {_en}", _text, _no(_p), RED)
for _ja, _en, _text, _p in (
        ("墜落注意", "Risk of falling", "墜落注意", Art.falling), ("足元注意", "Watch your step", "足元注意", Art.tripping), ("すべり注意", "Slippery", "すべり注意", Art.digging_slip), ("頭上注意", "Mind your head", "頭上注意", Art.dropping),
        ("開口部注意", "Floor opening", "開口部注意", Art.pit), ("感電注意", "Electric shock", "感電注意", Art.bolt), ("高電圧危険", "High voltage", "高電圧危険", Art.bolt), ("重機旋回注意", "Swinging machinery", "重機旋回|範囲注意", Art.excavator),
        ("クレーン作業注意", "Crane", "クレーン|作業注意", Art.crane), ("酸欠注意", "Oxygen deficiency", "酸欠注意", Art.gas), ("ガス注意", "Gas", "ガス注意", Art.gas), ("落石注意", "Falling rocks", "落石注意", Art.rocks),
        ("車両出入り注意", "Vehicles entering", "車両出入り|注意", Art.truck), ("可燃物注意", "Flammable", "可燃物注意", Art.flame), ("危険", "Danger", "危険", Art.alert)):
    pictured("safety", f"注意: {_ja}", f"Caution: {_en}", _text, _caution(_p), BLACK)
for _ja, _en, _text, _p in (
        ("保護帽（ヘルメット）着用", "Hard hat", "ヘルメット|着用", Art.helmet), ("墜落制止用器具使用", "Safety harness", "墜落制止用器具|使用", Art.harness), ("防じんマスク着用", "Dust mask", "マスク着用", Art.mask), ("保護メガネ着用", "Eye protection", "保護メガネ着用", Art.goggles),
        ("耳せん着用", "Ear protection", "耳せん着用", Art.earmuffs), ("安全靴着用", "Safety boots", "安全靴着用", Art.boots), ("安全通路", "Use the walkway", "安全通路を|歩くこと", Art.walker)):
    pictured("safety", f"指示: {_ja}", f"Mandatory: {_en}", _text, _must(_p), BLUE)
for _ja, _en, _text, _p in (("安全第一（緑十字）", "Safety first", "安全第一", _cross_mark), ("救急箱", "First aid", "救急箱", _cross_mark), ("非常口・避難経路", "Emergency exit", "避難経路", _run), ("安全通路の案内", "Safe walkway", "安全通路", Art.walker),
                            ("昇降口", "Access stairs", "昇降口", Art.stairs), ("休憩所", "Rest area", "休憩所", Art.cup), ("トイレ", "Toilets", "トイレ", Art.toilet), ("清掃用具置場", "Cleaning tools", "清掃用具置場", Art.broom), ("駐車場", "Parking", "駐車場", Art.parking)):
    pictured("safety", f"案内: {_ja}", f"Information: {_en}", _text, _green(_p), GREEN)
pictured("safety", "案内: 消火器", "Information: Fire extinguisher", "消火器", lambda b: (b.poly(box(-0.48, -0.48, 0.96, 0.96, 0.06), RED), b.inside(0, 0, 0.8, Art.extinguisher, WHITE)), RED)
pictured("safety", "案内: 喫煙所", "Information: Smoking area", "喫煙所", lambda b: (b.poly(box(-0.48, -0.48, 0.96, 0.96, 0.06), BLUE), b.inside(0, 0, 0.8, Art.cigarette, WHITE)), BLUE)


def _slogan(v):
    b = Board(1800, 450)
    b.fill(WHITE)
    b.rect(0, 0, 1800, 40, GREEN)
    b.rect(0, 410, 1800, 40, GREEN)
    parts = v["text"].split("+")
    b.text(parts[0], 60, 70, 700, 310, GREEN)
    b.inside(900, 225, 260, _cross_mark, GREEN)
    b.text(parts[1] if len(parts) > 1 else "", 1040, 70, 700, 310, GREEN)
    return b


_put("safety", "安全第一（横断幕）", "Safety first banner", (1800, 450), _slogan, [("text", "文字（+ の所に緑十字）", "Text (+ = green cross)", "安全+第一")], post="legs")
_put("safety", "熱中症予防（暑さ指数の記入欄）", "Heat stroke prevention", (600, 800), lambda v: _heat(v), [TEXT + ("熱中症に注意",), ("sub", "お願い", "Request", "水分と塩分をとる|こまめに休む|体調が悪いときはすぐ知らせる")], post="legs")


def _heat(v):
    b = Board(600, 800)
    b.fill(WHITE)
    b.rect(0, 650, 600, 150, ORANGE)
    b.text(v["text"], 30, 665, 540, 120, WHITE)
    b.text(v["sub"], 40, 420, 520, 210, BLACK)
    b.text("今日の暑さ指数（WBGT）", 40, 340, 520, 60, BLACK)
    b.frame(150, 200, 300, 130, 5, BLACK, 10)
    for i, (words, color) in enumerate((("25未満 注意", BLUE), ("25〜 警戒", YELLOW), ("28〜 厳重警戒", ORANGE), ("31〜 危険", RED))):
        b.rect(30 + 137 * i, 50, 130, 110, color, 8)
        b.text(words.replace(" ", "\n"), 36 + 137 * i, 58, 118, 94, BLACK if color == YELLOW else WHITE)
    return b


# ---------------------------------------------------------------- 表の看板（法令の掲示）
def _table(title, rows, size, color=BLACK, back=WHITE, share=0.34, head=0.17, foot=None):
    """見出しと、項目ごとの欄。rows = [(鍵, 見出し, 高さの比), ...]"""
    def _work(v):
        w, h = size
        b = Board(w, h)
        b.fill(back)
        k = min(w, h) / 40
        b.frame(k * 0.4, k * 0.4, w - k * 0.8, h - k * 0.8, k * 0.18, color)
        top = h * (1 - head)
        b.text(title if "title" not in v else v["title"], k * 2, top + k * 0.3, w - k * 4, h * head - k * 1.6, color)
        low = k * 1.2 + (h * 0.07 if foot else 0)
        if foot:
            b.text(foot, k * 1.4, k * 1.0, w - k * 2.8, h * 0.055, color)
        whole = sum(r[2] for r in rows)
        y, x0, x1, bar = top, k * 1.2, w - k * 1.2, k * 0.10
        xm = x0 + (x1 - x0) * share
        b.rect(x0, y - bar / 2, x1 - x0, bar, color)
        for key, label, part in rows:
            tall_row = (top - low) * part / whole
            y -= tall_row
            b.rect(x0, y - bar / 2, x1 - x0, bar, color)
            pad = min(tall_row * 0.18, k)
            b.text(label, x0 + k * 0.5, y + pad, xm - x0 - k, tall_row - 2 * pad, color, limit=k * 2.4)
            b.text(v[key], xm + k * 0.6, y + pad, x1 - xm - k * 1.2, tall_row - 2 * pad, color, "left", limit=k * 3.0)
        for x in (x0, xm, x1):
            b.rect(x - bar / 2, y, bar, top - y, color)
        return b
    return _work


def table(group, ja, en, title, size, rows, foot=None, share=0.34, head=0.17, color=BLACK, back=WHITE, post="none"):
    _put(group, ja, en, size, _table(title, [(f"r{i}", r[0], r[2] if len(r) > 2 else 1) for i, r in enumerate(rows)], size, color, back, share, head, foot),
         [(f"r{i}", r[0].replace("\n", ""), r[0].replace("\n", ""), r[1]) for i, r in enumerate(rows)], post=post)


table("legal", "建設業の許可票", "Construction business license", "建設業の許可票", (500, 400), [
    ("商号又は名称", "○○建設株式会社"), ("代表者の氏名", "○○　○○"), ("主任技術者の氏名\n専任の有無", "○○　○○　　非専任"), ("資格名\n資格者証交付番号", ""), ("一般建設業又は\n特定建設業の別", "一般建設業"),
    ("許可を受けた建設業", "土木工事業"), ("許可番号", "○○県知事 許可（般-　）第　　　　号"), ("許可年月日", "令和　年　月　日")])
table("legal", "労災保険関係成立票", "Workers' accident insurance", "労災保険関係成立票", (500, 400), [
    ("保険関係成立年月日", "令和　年　月　日"), ("労働保険番号", ""), ("事業の期間", "令和　年　月　日 から|令和　年　月　日 まで", 1.6), ("事業主の住所氏名", "", 1.6), ("注文者の氏名", ""), ("事業主代理人の氏名", "")])
table("legal", "建築基準法による確認済", "Building confirmation", "建築基準法による確認済", (500, 400), [
    ("確認年月日番号", "令和　年　月　日　第　　　号"), ("確認済証交付者", ""), ("建築主又は築造主氏名", ""), ("設計者氏名", ""), ("工事監理者氏名", ""), ("工事施工者氏名", ""), ("工事現場管理者氏名", ""), ("建築確認に係る\nその他の事項", "")])
table("legal", "道路使用許可・道路占用許可", "Road use and occupancy permits", "道路使用許可・道路占用許可", (500, 400), [
    ("道路使用許可番号", "第　　　　号"), ("使用の期間", "令和　年　月　日 ～ 令和　年　月　日"), ("許可した警察署", "○○警察署長"), ("道路占用許可番号", "第　　　　号"), ("占用の期間", "令和　年　月　日 ～ 令和　年　月　日"), ("道路管理者", ""), ("施工者　連絡先", "")])
table("legal", "解体工事業者登録票", "Demolition contractor registration", "解体工事業者登録票", (500, 400), [
    ("商号、名称又は氏名", ""), ("法人である場合の\n代表者の氏名", ""), ("登録番号", "○○県知事（登-　）第　　　号"), ("登録年月日", "令和　年　月　日"), ("技術管理者の氏名", "")])
table("legal", "石綿（アスベスト）事前調査結果", "Asbestos survey result", "建築物等の解体等の作業に関するお知らせ", (420, 594), [
    ("事業場の名称", ""), ("発注者又は自主施工者", ""), ("元請業者\n（工事の施工者）", "", 1.5), ("現場責任者", ""), ("調査終了年月日", "令和　年　月　日"), ("調査を行った者", "", 1.4), ("調査の方法", "書面調査・目視調査・分析調査"),
    ("調査の結果", "石綿は使用されていません", 1.8), ("届出年月日・届出先", ""), ("作業の種類・方法", "", 1.6), ("作業の期間", "令和　年　月　日 ～ 令和　年　月　日"), ("掲示した年月日", "令和　年　月　日")], head=0.10, share=0.38)
table("legal", "建設リサイクル法 通知済・届出済", "Construction recycling act notice", "建設リサイクル法　届出済", (500, 400), [
    ("届出年月日", "令和　年　月　日"), ("届出先", "○○市長"), ("工事の名称", ""), ("発注者", ""), ("元請業者", ""), ("工期", "令和　年　月　日 ～ 令和　年　月　日")])
table("legal", "作業主任者一覧", "Operations chiefs", "作業主任者一覧表", (600, 800), [(n, "") for n in (
    "足場の組立て等", "型枠支保工の組立て等", "地山の掘削", "土止め支保工", "酸素欠乏危険作業", "石綿", "有機溶剤", "木造建築物の組立て等", "コンクリート造の工作物の解体等", "玉掛け技能講習修了者")], share=0.52, head=0.12, post="legs")
table("legal", "作業主任者の氏名と職務", "Operations chief: name and duties", "作業主任者の職務", (600, 450), [
    ("作業の名称", "地山の掘削・土止め支保工"), ("作業主任者の氏名", "○○　○○"), ("職務", "1 作業の方法を決め、直接指揮する|2 材料・器具・工具を点検する|3 保護帽などの使用を監視する", 3)], share=0.28, post="legs")
table("legal", "緊急時連絡先", "Emergency contacts", "緊急時連絡先", (900, 1200), [
    ("救急・消防", "119"), ("警察", "110"), ("病院", "○○病院　000-000-0000"), ("労働基準監督署", ""), ("電力会社", ""), ("ガス会社", ""), ("水道局", ""), ("発注者", ""), ("現場代理人", ""), ("現場の住所", "", 1.6)], color=RED, head=0.13, share=0.32, post="legs")
table("legal", "有資格者一覧", "Qualified workers", "有資格者一覧表", (600, 800), [(n, "") for n in ("車両系建設機械", "移動式クレーン", "玉掛け", "高所作業車", "ガス溶接", "アーク溶接", "フォークリフト", "不整地運搬車", "締固め用機械", "低圧電気取扱")], share=0.45, head=0.12, post="legs")


def _chart(v):
    """施工体系図・緊急連絡網の枠（書き込み用）"""
    b = Board(1200, 900)
    b.fill(WHITE)
    b.frame(12, 12, 1176, 876, 6, BLACK)
    b.text(v["text"], 40, 790, 1120, 80, BLACK)
    b.text(v["sub"], 40, 735, 1120, 45, BLACK, "left")
    names = v["boxes"].split("\n")
    b.frame(40, 420, 240, 250, 4, BLACK)
    b.rect(40, 620, 240, 50, BLUE)
    b.text(names[0], 50, 625, 220, 40, WHITE)
    for c in range(3):
        for r in range(3):
            x, y = 360 + 280 * c, 500 - 220 * r
            b.frame(x, y, 230, 170, 3, BLACK)
            b.rect(x, y + 130, 230, 40, (0.80, 0.87, 0.96))
            b.frame(x, y + 130, 230, 40, 3, BLACK)
            b.text(names[min(c + 1, len(names) - 1)], x + 8, y + 134, 214, 32, BLACK)
            b.rect(x - 50 if c else x - 40, y + 84, 50 if c else 40, 3, BLACK)
            if c == 0 and r < 3:
                b.rect(318, y + 84, 3, max(3, 0 if r == 0 else 220), BLACK)
    b.rect(280, 584, 40, 3, BLACK)
    return b


_put("legal", "施工体系図（書き込み用の枠）", "Construction organization chart (blank)", (1200, 900), _chart, [
    TEXT + ("施工体系図",), ("sub", "工事名", "Work name", "工事名称:　　　　　　　　　　　　工期: 令和　年　月　日 ～ 令和　年　月　日"), ("boxes", "箱の見出し（｜で区切る）", "Box titles (separate with |)", "元請|一次下請|二次下請|三次下請")], post="legs")
_put("legal", "緊急連絡網（書き込み用の枠）", "Emergency call chart (blank)", (1200, 900), _chart, [
    TEXT + ("緊急時連絡体制表",), ("sub", "工事名", "Work name", "工事名称:"), ("boxes", "箱の見出し（｜で区切る）", "Box titles (separate with |)", "現場代理人|発注者・役所|警察・消防・病院|協力会社")], post="legs")

# ---------------------------------------------------------------- 産業廃棄物
table("waste", "産業廃棄物保管場所（60×60cm）", "Industrial waste storage (60 x 60 cm)", "産業廃棄物保管場所", (600, 600), [
    ("産業廃棄物の種類", "がれき類・木くず・廃プラスチック類", 1.3), ("管理者の氏名又は名称", "○○建設株式会社　○○", 1.2), ("連絡先", "000-000-0000"), ("最大保管高さ", "　　　m"), ("備考", "")], post="legs")
table("waste", "産業廃棄物積替保管場所（60×60cm）", "Waste transfer storage (60 x 60 cm)", "産業廃棄物の積替えのための保管場所", (600, 600), [
    ("産業廃棄物の種類", "", 1.3), ("管理者の氏名又は名称", "", 1.2), ("連絡先", ""), ("最大保管高さ", "　　　m"), ("積替えのための\n保管上限", "　　　m³", 1.2)], post="legs")
table("waste", "特別管理産業廃棄物保管場所（60×60cm）", "Specially controlled waste storage", "特別管理産業廃棄物保管場所", (600, 600), [
    ("廃棄物の種類", "廃石綿等", 1.2), ("管理責任者の氏名", ""), ("連絡先", ""), ("最大保管高さ", "　　　m"), ("取り扱いの注意", "飛散させない・立入禁止", 1.3)], color=RED, post="legs")
table("waste", "石綿含有産業廃棄物保管場所（60×60cm）", "Asbestos-containing waste storage", "石綿含有産業廃棄物保管場所", (600, 600), [
    ("廃棄物の種類", "石綿含有産業廃棄物", 1.2), ("管理者の氏名又は名称", ""), ("連絡先", ""), ("最大保管高さ", "　　　m"), ("取り扱いの注意", "破砕禁止・飛散防止シートで覆う", 1.3)], color=RED, post="legs")


def _truck_plate(v):
    b = Board(600, 300)
    b.fill(WHITE)
    b.frame(8, 8, 584, 284, 5, BLACK)
    b.text(v["text"], 25, 175, 550, 100, BLACK)
    b.text(v["who"], 25, 95, 550, 70, BLACK)
    b.text(v["no"], 25, 25, 550, 58, BLACK)
    return b


_put("waste", "産業廃棄物収集運搬車（車体の表示）", "Waste collection vehicle plate", (600, 300), _truck_plate, [TEXT + ("産業廃棄物収集運搬車",), ("who", "名前", "Name", "○○建設株式会社"), ("no", "許可番号", "Permit no.", "許可番号　第　　　　　号")], post="none")


def _sort(color):
    """分別の看板 450 × 600"""
    def _work(v):
        b = Board(600, 450)
        b.fill(WHITE)
        b.rect(0, 130, 600, 320, color)
        ink = BLACK if color in (YELLOW, CREAM) else WHITE
        b.text(v["text"], 30, 160, 540, 260, ink)
        b.text(v["sub"], 20, 15, 560, 100, BLACK)
        return b
    return _work


for _ja, _en, _sub, _c in (
        ("コンクリートがら", "Concrete rubble", "鉄筋・土を混ぜないでください", GRAY), ("アスファルトがら", "Asphalt rubble", "土を混ぜないでください", (0.25, 0.25, 0.27)), ("木くず", "Wood", "柱・板・合板・枝", (0.60, 0.38, 0.18)), ("金属くず", "Metal", "鉄筋・番線・くぎ・鋼材", (0.35, 0.45, 0.58)),
        ("廃プラスチック", "Plastic", "ビニール・塩ビ管・シート・発泡材", BLUE), ("石こうボード", "Gypsum board", "ぬらさないでください", (0.55, 0.36, 0.62)), ("紙くず・段ボール", "Paper, cardboard", "たたんで入れてください", (0.80, 0.52, 0.16)), ("ガラス・陶磁器くず", "Glass, ceramics", "割れ物注意", (0.0, 0.55, 0.60)),
        ("繊維くず", "Textiles", "ウエス・ロープ・布", (0.72, 0.30, 0.45)), ("廃油・塗料", "Waste oil, paint", "火気厳禁　ふたを閉める", RED), ("汚泥", "Sludge", "水が漏れないように", (0.42, 0.34, 0.28)), ("建設混合廃棄物", "Mixed construction waste", "できるだけ分けてから入れる", (0.38, 0.38, 0.40)),
        ("電線・ケーブル", "Cables", "銅線・被覆電線", ORANGE), ("一般ごみ（燃える）", "Burnable garbage", "弁当がら・紙", RED), ("一般ごみ（燃えない）", "Non-burnable garbage", "", BLUE), ("空き缶", "Cans", "中身を捨ててから", GREEN), ("ペットボトル", "PET bottles", "ふたとラベルを外す", GREEN), ("再利用できる物", "Reusable items", "使う人は持って行ってください", GREEN)):
    _put("waste", f"分別: {_ja}", f"Sorting: {_en}", (600, 450), _sort(_c), [TEXT + (_ja.replace("（", "|（"),), ("sub", "下の文字", "Text below", _sub)], post="legs")
tall("waste", "不法投棄禁止", "No illegal dumping", "不法投棄禁止", RED, WHITE, "警察に通報します", True)
tall("waste", "ごみを捨てないでください", "No littering", "ごみを捨て|ないでください", RED)


# ---------------------------------------------------------------- 警戒標識
def _warn(picture):
    """黄色のひし形。1辺 450。絵の枠は、ひし形の内側にちょうど入る大きさ"""
    def _work(v):
        side = 450.0
        half = side * math.sqrt(0.5)
        w = 2 * half
        outline = Art.round_corners([(half, 0), (w, half), (half, w), (0, half)], 28)
        b = Board(w, w, outline)
        b.fill(YELLOW)
        rim = [Art.round_corners([(half, d), (w - d, half), (half, w - d), (d, half)], r) for d, r in ((17, 22), (34, 16))]
        b.add(BLACK, rim[0], [rim[1]])
        b.inside(half, half, 330, picture, v)
        return b
    return _work


def _plain(picture, size=1.0, light=False, flip=False):
    def _work(b, v):
        b.inside(0, 0, size, picture, *([BLACK, YELLOW] if light else [BLACK]), flip=flip)
    return _work


def _roads(*lines):
    """道の形。(点の並び, 太さ)"""
    def _work(b, v):
        for points, wide in lines:
            b.line(points, wide, BLACK, "flat")
    return _work


def _bend(points, thick=0.13):
    def _work(b, v):
        b.arrow(points, thick, BLACK, 2.7)
    return _work


def _mirror(points):
    return [(-x, y) for x, y in points]


def _curve(sharp):
    if sharp:
        return [(-0.16, -0.48), (-0.16, 0.12), (0.42, 0.12)]
    return [(-0.18, -0.48), (-0.18, -0.05), (-0.15, 0.08), (-0.07, 0.17), (0.05, 0.24), (0.34, 0.40)]


def _double(sharp):
    if sharp:
        return [(0.17, -0.48), (0.17, -0.08), (-0.17, -0.08), (-0.17, 0.47)]
    return [(0.16, -0.48), (0.16, -0.28), (0.11, -0.16), (-0.11, 0.02), (-0.16, 0.14), (-0.16, 0.47)]


_WIND = [(-0.10, -0.48), (-0.10, -0.32), (0.16, -0.20), (0.16, -0.10), (-0.16, 0.02), (-0.16, 0.12), (0.14, 0.23), (0.14, 0.48)]


def _rotary(b, v):
    for a in (90, 210, 330):
        way = [math.radians(a + d) for d in range(0, 86, 5)]
        b.arrow([(0.33 * math.cos(-t), 0.33 * math.sin(-t)) for t in way], 0.09, BLACK, 2.6)


def _school(b, v):
    b.inside(0, 0, 0.92, Art.children, BLACK)


def _merge(b, v):
    b.arrow([(-0.10, -0.48), (-0.10, 0.48)], 0.14, BLACK, 2.3)
    b.line([(0.30, -0.42), (0.30, -0.24), (-0.08, 0.10)], 0.10, BLACK, "flat")


def _fewer(b, v):
    b.line([(-0.26, -0.46), (-0.26, 0.46)], 0.08, BLACK, "flat")
    b.line([(0.30, -0.46), (0.30, -0.12), (0.10, 0.16), (0.10, 0.46)], 0.08, BLACK, "flat")
    for y in (-0.42, -0.20, 0.02, 0.24):
        b.rect(-0.03, y, 0.05, 0.13, BLACK)


def _tight(b, v):
    for s in (1, -1):
        b.line([(s * 0.30, -0.46), (s * 0.30, -0.14), (s * 0.13, 0.10), (s * 0.13, 0.46)], 0.09, BLACK, "flat")


def _two_way(b, v):
    b.arrow([(-0.17, 0.46), (-0.17, -0.46)], 0.13, BLACK, 2.4)
    b.arrow([(0.17, -0.46), (0.17, 0.46)], 0.13, BLACK, 2.4)


def _slope(up):
    def _work(b, v):
        b.inside(0, -0.06, 0.92, lambda q, c: Art.hill(q, c, up), BLACK)
        b.text(v["text"], -0.42 if up else 0.0, 0.10, 0.44, 0.24, BLACK)
    return _work


def _wind(b, v):
    b.line([(-0.28, -0.44), (-0.28, 0.40)], 0.05, BLACK)
    b.poly([(-0.26, 0.40), (-0.26, 0.10), (0.42, 0.04), (0.42, 0.22)], BLACK)
    for x in (-0.12, 0.08, 0.26):
        t = (x + 0.26) / 0.68
        b.poly([(x, 0.40 - 0.18 * t - 0.012), (x, 0.10 - 0.06 * t + 0.012), (x + 0.07, 0.10 - 0.06 * t + 0.008), (x + 0.07, 0.38 - 0.18 * t - 0.012)], YELLOW)


for _no_, _ja, _en, _p in (
        ("201-A", "十形道路交差点あり", "Crossroads", _roads(([(0, -0.46), (0, 0.46)], 0.16), ([(-0.44, 0), (0.44, 0)], 0.16))),
        ("201-B", "ト形道路交差点あり", "Side road", _roads(([(-0.08, -0.46), (-0.08, 0.46)], 0.16), ([(-0.08, 0), (0.42, 0)], 0.16))),
        ("201-C", "T形道路交差点あり", "T-junction", _roads(([(0, -0.46), (0, 0.18)], 0.16), ([(-0.44, 0.18), (0.44, 0.18)], 0.16))),
        ("201-D", "Y形道路交差点あり", "Y-junction", _roads(([(0, -0.46), (0, 0.0), (-0.32, 0.36)], 0.16), ([(0, 0.0), (0.32, 0.36)], 0.16))),
        ("201の2", "ロータリーあり", "Roundabout", _rotary),
        ("202", "右方屈曲あり", "Curve to right", _bend(_curve(False))), ("202", "左方屈曲あり", "Curve to left", _bend(_mirror(_curve(False)))),
        ("203", "右方屈折あり", "Sharp turn to right", _bend(_curve(True))), ("203", "左方屈折あり", "Sharp turn to left", _bend(_mirror(_curve(True)))),
        ("204", "右背向屈曲あり", "Double curve, right", _bend(_mirror(_double(False)))), ("204", "左背向屈曲あり", "Double curve, left", _bend(_double(False))),
        ("205", "右背向屈折あり", "Double turn, right", _bend(_mirror(_double(True)))), ("205", "左背向屈折あり", "Double turn, left", _bend(_double(True))),
        ("206", "右つづら折りあり", "Winding road, right", _bend(_WIND, 0.10)), ("206", "左つづら折りあり", "Winding road, left", _bend(_mirror(_WIND), 0.10)),
        ("207", "踏切あり", "Railway crossing", _plain(Art.train, 0.9, True)), ("208", "学校、幼稚園、保育所等あり", "School", _school), ("208の2", "信号機あり", "Traffic signal", _plain(Art.signal, 1.0)),
        ("209", "すべりやすい", "Slippery road", _plain(Art.skid, 1.0, True)), ("209の2", "落石のおそれあり", "Falling rocks", _plain(Art.rocks, 0.80)), ("209の3", "路面凹凸あり", "Uneven road", _plain(Art.bump, 1.0)),
        ("210", "合流交通あり", "Merging traffic", _merge), ("211", "車線数減少", "Lane ends", _fewer), ("212", "幅員減少", "Road narrows", _tight), ("212の2", "二方向交通", "Two-way traffic", _two_way),
        ("213", "道路工事中", "Road work", _plain(Art.worker, 0.92)), ("214", "横風注意", "Crosswind", _wind), ("214の2", "動物が飛び出すおそれあり（シカ）", "Animals (deer)", _plain(Art.deer, 0.86)),
        ("215", "その他の危険", "Other danger", _plain(Art.alert, 1.0))):
    _put("warn", f"{_no_} {_ja}", f"{_no_.replace('の', '-')} {_en}", (636, 636), _warn(_p))
for _no_, _ja, _en, _up in (("212の3", "上り急勾配あり", "Steep uphill", True), ("212の4", "下り急勾配あり", "Steep downhill", False)):
    _put("warn", f"{_no_} {_ja}", f"{_no_.replace('の', '-')} {_en}", (636, 636), _warn(_slope(_up)), [("text", "勾配", "Grade", "10%")])


# ---------------------------------------------------------------- 規制標識
def _round(paint):
    def _work(v):
        b = Board(600, 600, circle(300, 300, 300, 72))
        b.fill(WHITE)
        b.inside(300, 300, 600, paint, v)
        return b
    return _work


def _banned(picture=None, size=0.58, slash=True, light=True, dx=0.0):
    """白地に赤い輪と斜めの線"""
    def _work(b, v):
        b.ring(0, 0, 0.475, 0.075, RED)
        if picture:
            b.inside(dx, 0, size, picture, BLUE, *([WHITE] if light else []))
        if slash:
            k = 0.405 * math.sqrt(0.5)
            b.line([(-k, k), (k, -k)], 0.066, RED, "flat")
    return _work


def _limit(text_size=0.30, dy=0.0):
    def _work(b, v):
        b.ring(0, 0, 0.475, 0.075, RED)
        b.text(v["text"], -0.36, -text_size / 2 + dy, 0.72, text_size, BLUE)
    return _work


def _entry(b, v):
    b.disc(0, 0, 0.475, RED)
    b.rect(-0.34, -0.075, 0.68, 0.15, WHITE)


def _closed_ring(b, v):
    b.ring(0, 0, 0.475, 0.075, RED)
    for s in (1, -1):
        k = 0.405 * math.sqrt(0.5)
        b.line([(-k, s * k), (k, -s * k)], 0.066, RED, "flat")
    b.text(v["text"], -0.36, -0.10, 0.72, 0.20, BLUE)


def _closed_round(v):
    b = Board(600, 600, circle(300, 300, 300, 72))
    b.fill(WHITE)
    b.inside(300, 300, 600, _closed_ring, v)
    return b


def _parking(cross):
    def _work(b, v):
        b.disc(0, 0, 0.475, RED)
        b.disc(0, 0, 0.40, BLUE)
        k = 0.405 * math.sqrt(0.5)
        for s in (1, -1) if cross else (1,):
            b.line([(-k, s * k), (k, -s * k)], 0.066, RED, "flat")
        if v.get("text"):
            b.text(v["text"], -0.24, 0.13, 0.48, 0.14, WHITE)
    return _work


def _blue(paint):
    def _work(b, v):
        b.disc(0, 0, 0.475, BLUE)
        paint(b, v)
    return _work


def _ways(*names):
    lines = {"up": [(0, -0.32), (0, 0.33)], "left": [(0, -0.32), (0, -0.02), (-0.31, -0.02)], "right": [(0, -0.32), (0, -0.02), (0.31, -0.02)],
             "side_l": [(0.30, 0.0), (-0.32, 0.0)], "side_r": [(-0.30, 0.0), (0.32, 0.0)], "down_l": [(0.20, 0.22), (-0.22, -0.22)], "down_r": [(-0.20, 0.22), (0.22, -0.22)]}

    def _work(b, v):
        for n in names:
            b.arrow(lines[n], 0.095, WHITE, 2.6)
    return _work


def _uturn(b, v):
    _banned()(b, v)


def _turned(b, c):
    b.line([(0.17, -0.36), (0.17, 0.12)], 0.12, c, "flat")
    b.arc(0.0, 0.12, 0.17, 0, 180, 0.12, c)
    b.arrow([(-0.17, 0.13), (-0.17, -0.34)], 0.12, c, 2.5)


def _crossing_no(b, c):
    b.arrow([(-0.05, -0.42), (-0.05, 0.0), (0.42, 0.0)], 0.11, c, 2.5)


def _over(b, v):
    b.ring(0, 0, 0.475, 0.075, RED)
    b.arrow([(-0.13, -0.30), (-0.13, 0.32)], 0.07, BLUE, 2.6)
    b.line([(-0.02, -0.30), (-0.02, -0.12), (0.17, 0.02), (0.17, 0.10)], 0.07, BLUE, "flat")
    b.arrow([(0.17, 0.09), (0.17, 0.30)], 0.07, BLUE, 2.6)
    k = 0.405 * math.sqrt(0.5)
    b.line([(-k, k), (k, -k)], 0.05, RED, "flat")


def _pair(one, two):
    def _work(b, c, light):
        b.inside(0.0, 0.24, 0.52, one, c, light)
        b.inside(0.0, -0.22, 0.56, two, c, light)
    return _work


def _height_mark(up):
    def _work(b, v):
        _limit(0.26)(b, v)
        for s in (1, -1):
            spots = [(-0.055, s * 0.31), (0.055, s * 0.31), (0, s * 0.19)] if up else [(s * 0.385, -0.05), (s * 0.385, 0.05), (s * 0.30, 0)]
            b.poly(spots, BLUE)
    return _work


def _width_text(b, v):
    b.ring(0, 0, 0.475, 0.075, RED)
    b.text(v["text"], -0.27, -0.12, 0.54, 0.24, BLUE)
    for s in (1, -1):
        b.poly([(s * 0.385, -0.05), (s * 0.385, 0.05), (s * 0.30, 0)], BLUE)


def _walk_bike(b, v):
    b.inside(-0.02, 0.13, 0.42, Art.walker, WHITE)
    b.inside(0.0, -0.21, 0.44, Art.bicycle, WHITE, BLUE)


def _horn_blue(b, v):
    b.inside(0.0, 0.02, 0.60, Art.horn, WHITE)


def _minimum(b, v):
    b.ring(0, 0, 0.475, 0.075, RED)
    b.text(v["text"], -0.30, -0.12, 0.60, 0.34, BLUE)
    b.rect(-0.24, -0.20, 0.48, 0.045, BLUE)


for _no_, _ja, _en, _paint in (
        ("302", "車両通行止め", "Closed to vehicles", _banned()), ("303", "車両進入禁止", "No entry", _entry), ("304", "二輪の自動車以外の自動車通行止め", "Closed to cars", _banned(Art.car, 0.56)),
        ("305", "大型貨物自動車等通行止め", "Closed to large trucks", _banned(Art.truck, 0.60)), ("306", "大型乗用自動車等通行止め", "Closed to large buses", _banned(Art.bus, 0.60)),
        ("307", "二輪の自動車・一般原動機付自転車通行止め", "Closed to motorcycles", _banned(Art.motorbike, 0.56)), ("308", "自転車以外の軽車両通行止め", "Closed to carts", _banned(Art.cart, 0.58)),
        ("309", "自転車通行止め", "Closed to bicycles", _banned(Art.bicycle, 0.60)), ("310", "車両（組合せ）通行止め", "Closed to cars and motorcycles", _banned(_pair(Art.car, Art.motorbike), 0.62)),
        ("311-A", "指定方向外進行禁止（直進・左折）", "Straight or left only", _blue(_ways("up", "left"))), ("311-A", "指定方向外進行禁止（直進・右折）", "Straight or right only", _blue(_ways("up", "right"))),
        ("311-B", "指定方向外進行禁止（左折）", "Left only", _blue(_ways("left"))), ("311-B", "指定方向外進行禁止（右折）", "Right only", _blue(_ways("right"))), ("311-C", "指定方向外進行禁止（直進）", "Straight only", _blue(_ways("up"))),
        ("311-D", "指定方向外進行禁止（左右）", "Left or right only", _blue(_ways("left", "right"))), ("311-E", "指定方向外進行禁止（左横）", "Keep left (sideways)", _blue(_ways("side_l"))), ("311-E", "指定方向外進行禁止（右横）", "Keep right (sideways)", _blue(_ways("side_r"))),
        ("311-F", "指定方向外進行禁止（左斜め下）", "Pass on the left", _blue(_ways("down_l"))), ("311-F", "指定方向外進行禁止（右斜め下）", "Pass on the right", _blue(_ways("down_r"))),
        ("312", "車両横断禁止", "No crossing by vehicles", _banned(_crossing_no, 0.60, light=False)), ("313", "転回禁止", "No U-turn", _banned(_turned, 0.62, light=False)), ("314", "追越しのための右側部分はみ出し通行禁止", "No crossing the center to overtake", _over),
        ("328", "警笛鳴らせ", "Sound horn", _blue(_horn_blue)), ("331", "歩行者通行止め", "Closed to pedestrians", _banned(Art.walker, 0.58, light=False)), ("332", "歩行者横断禁止", "No pedestrian crossing", _banned(Art.walker, 0.58, light=False)),
        ("325", "自動車専用", "Motor vehicles only", _blue(lambda b, v: b.inside(0, 0, 0.66, Art.car, WHITE, BLUE))), ("325の2", "特定小型原動機付自転車・自転車専用", "Bicycles only", _blue(lambda b, v: b.inside(0, 0, 0.66, Art.bicycle, WHITE, BLUE))),
        ("325の3", "普通自転車等及び歩行者等専用", "Bicycles and pedestrians only", _blue(_walk_bike)), ("325の4", "歩行者等専用", "Pedestrians only", _blue(lambda b, v: b.inside(0, 0, 0.66, Art.children, WHITE)))):
    _put("rule", f"{_no_} {_ja}", f"{_no_.replace('の', '-')} {_en}", (600, 600), _round(_paint))
_put("rule", "301 通行止め", "301 Road closed", (600, 600), _closed_round, [("text", "文字", "Text", "通行止")])
for _no_, _ja, _en, _paint, _text in (
        ("315", "駐停車禁止", "No stopping", _parking(True), ""), ("316", "駐車禁止", "No parking", _parking(False), ""), ("319", "危険物積載車両通行止め", "No dangerous goods", _banned(None), "危険物"), ("320", "重量制限", "Weight limit", _limit(0.26), "5.5t"),
        ("321", "高さ制限", "Height limit", _height_mark(True), "3.3m"), ("322", "最大幅", "Width limit", _width_text, "2.2m"), ("323", "最高速度", "Speed limit", _limit(0.42), "50"), ("324", "最低速度", "Minimum speed", _minimum, "30")):
    if _no_ == "319":
        def _paint(b, v):
            b.ring(0, 0, 0.475, 0.075, RED)
            b.text(v["text"], -0.34, -0.12, 0.68, 0.24, BLUE)
            k = 0.405 * math.sqrt(0.5)
            b.line([(-k, k), (k, -k)], 0.05, RED, "flat")
    _put("rule", f"{_no_} {_ja}", f"{_no_.replace('の', '-')} {_en}", (600, 600), _round(_paint), [("text", "数字・時間など（空でもよい）", "Number, hours (optional)", _text)])


def _give(color, words, back):
    """逆三角形（一時停止・徐行・前方優先道路）"""
    def _work(v):
        w, h = 800.0, 800 * math.sqrt(0.75)
        outline = Art.round_corners([(w / 2, 0), (w, h), (0, h)], 45)
        b = Board(w, h, outline)
        b.fill(back)
        rim = [Art.round_corners([(w / 2, d * 2), (w - d * math.sqrt(3), h - d), (d * math.sqrt(3), h - d)], max(45 - d, 8)) for d in ((14, 26) if back == RED else (14, 66))]
        b.add(WHITE if back == RED else RED, rim[0], [rim[1]])
        sub = v.get("sub", "")
        side = 225 if back == RED else 245
        b.text(v["text"], side, h * (0.55 if sub else 0.50), w - 2 * side, h * (0.24 if sub else 0.30), color)
        if sub:
            b.text(sub, 305, h * 0.39, w - 610, h * 0.12, color, font="Roboto-Bold.ttf")
        return b
    return _work


for _no_, _ja, _en, _color, _back, _text, _sub in (("330", "一時停止", "Stop", WHITE, RED, "止まれ", "STOP"), ("329", "徐行", "Slow down", BLUE, WHITE, "徐行", "SLOW"), ("329の2", "前方優先道路", "Yield ahead", BLUE, WHITE, "前方優先|道路", "")):
    _put("rule", f"{_no_} {_ja}", f"{_no_.replace('の', '-')} {_en}", (800, 693), _give(_color, None, _back), [("text", "文字", "Text", _text), ("sub", "下の文字", "Text below", _sub)])


def _oneway(left):
    def _work(v):
        b = Board(600, 350, box(0, 0, 600, 350, 25))
        b.fill(BLUE)
        b.frame(10, 10, 580, 330, 8, WHITE, 18)
        pts = [(65, 175), (535, 175)]
        b.arrow(pts[::-1] if left else pts, 100, WHITE, 2.3, 170)
        if v["text"]:
            b.text(v["text"], 150, 145, 250 if not left else 300, 60, BLUE)
        return b
    return _work


for _left in (True, False):
    _put("rule", f"326-A 一方通行（{'左' if _left else '右'}）", f"326-A One way, {'left' if _left else 'right'}", (600, 350), _oneway(_left), [("text", "矢印の中の文字（空でもよい）", "Text in the arrow (optional)", "")])


def _square(paint, w=600, h=600):
    def _work(v):
        b = Board(w, h, box(0, 0, w, h, 30))
        b.fill(BLUE)
        b.frame(10, 10, w - 20, h - 20, 8, WHITE, 22)
        paint(b, v)
        return b
    return _work


def _oneway_up(b, v):
    b.arrow([(300, 80), (300, 530)], 110, WHITE, 2.4, 180)


def _lanes(b, v):
    for x, pts in ((130, [(130, 120), (130, 300), (60, 380)]), (300, [(300, 120), (300, 480)]), (470, [(470, 120), (470, 300), (540, 380)])):
        b.arrow(pts, 34, WHITE, 2.8)
    for x in (215, 385):
        for y in range(60, 520, 90):
            b.rect(x - 5, y, 10, 55, WHITE)


_put("rule", "326-B 一方通行（直進）", "326-B One way, straight", (600, 600), _square(_oneway_up))
_put("rule", "進行方向別通行区分", "Lane directions", (600, 600), _square(_lanes))


# ---------------------------------------------------------------- 指示標識
def _five(paint):
    """五角形（横断歩道など）"""
    def _work(v):
        w = 600.0
        h = 600.0
        outline = Art.round_corners([(0, 0), (w, 0), (w, h * 0.48), (w / 2, h), (0, h * 0.48)], 28)
        b = Board(w, h, outline)
        b.fill(BLUE)
        rim = [Art.round_corners([(d, d), (w - d, d), (w - d, h * 0.48 - d * 0.32), (w / 2, h - d * 1.33), (d, h * 0.48 - d * 0.32)], r) for d, r in ((10, 20), (19, 14))]
        b.add(WHITE, rim[0], [rim[1]])
        b.poly([(80, 45), (520, 45), (300, 545)], WHITE)
        paint(b)
        return b
    return _work


def _zebra(b):
    for i in range(5):
        b.poly([(125 + i * 78, 62), (163 + i * 78, 62), (163 + i * 78 - (i - 2) * 12, 108), (125 + i * 78 - (i - 2) * 12, 108)], BLACK)


_put("guide", "407-A 横断歩道", "407-A Pedestrian crossing", (600, 600), _five(lambda b: (_zebra(b), b.inside(300, 262, 300, Art.walker, BLACK, flip=True))))
_put("guide", "407-B 横断歩道（子ども）", "407-B Children crossing", (600, 600), _five(lambda b: (_zebra(b), b.inside(300, 235, 250, Art.children, BLACK))))
_put("guide", "407の2 自転車横断帯", "407-2 Bicycle crossing", (600, 600), _five(lambda b: b.inside(300, 190, 280, Art.bicycle, BLACK, WHITE)))
_put("guide", "403 駐車可", "403 Parking", (600, 600), _square(lambda b, v: b.inside(300, 300, 560, Art.parking, WHITE)))
_put("guide", "404 停車可", "404 Stopping permitted", (600, 600), _square(lambda b, v: b.text(v["text"], 90, 90, 420, 420, WHITE)), [("text", "文字", "Text", "停")])
_put("guide", "405 優先道路", "405 Priority road", (600, 600), _square(lambda b, v: (b.arrow([(300, 90), (300, 520)], 130, WHITE, 2.0, 150), b.line([(110, 250), (490, 250)], 50, WHITE, "flat"))))
_put("guide", "406 中央線", "406 Center line", (600, 600), _square(lambda b, v: b.text(v["text"], 60, 170, 480, 260, WHITE)), [("text", "文字", "Text", "中央線")])
_put("guide", "406の2 停止線", "406-2 Stop line", (600, 600), _square(lambda b, v: b.text(v["text"], 60, 170, 480, 260, WHITE)), [("text", "文字", "Text", "停止線")])
_put("guide", "408 安全地帯", "408 Safety zone", (600, 600), _square(lambda b, v: (b.line([(130, 480), (300, 120), (470, 480)], 70, WHITE, "flat"), b.inside(300, 420, 230, Art.walker, WHITE))))
_put("guide", "401 並進可", "401 Cycling abreast permitted", (600, 600), _square(lambda b, v: (b.inside(300, 420, 300, Art.bicycle, WHITE, BLUE), b.inside(300, 180, 300, Art.bicycle, WHITE, BLUE))))
_put("guide", "402 軌道敷内通行可", "402 Driving on tram tracks permitted", (600, 600), _square(lambda b, v: (b.inside(300, 330, 330, Art.car, WHITE, BLUE), b.line([(170, 70), (230, 200)], 26, WHITE), b.line([(430, 70), (370, 200)], 26, WHITE))))


# ---------------------------------------------------------------- 補助標識
def _plate(v):
    lines = v["text"].split("\n")
    b = Board(500, 130 + 90 * (len(lines) - 1), None)
    b.outline = box(0, 0, 500, b.h, 15)
    b.fill(WHITE)
    b.frame(7, 7, 486, b.h - 14, 6, BLACK, 10)
    b.text(v["text"], 30, 20, 440, b.h - 40, BLACK)
    return b


def _plate_arrow(way):
    def _work(v):
        b = Board(500, 220, box(0, 0, 500, 220, 15))
        b.fill(WHITE)
        b.frame(7, 7, 486, 206, 6, BLACK, 10)
        for d in (-1, 1) if way == "both" else (-1,) if way == "left" else (1,):
            b.arrow([(250 - d * (170 if way != "both" else 0), 150), (250 + d * 190, 150)], 28, RED, 3.0)
        b.text(v["text"], 30, 25, 440, 80, BLACK)
        return b
    return _work


for _ja, _en, _text in (
        ("距離・区域（この先100m）", "501 Distance ahead", "この先100m"), ("距離・区域（ここから50m）", "501 From here", "ここから50m"), ("距離（100m）", "501 Distance", "100m"), ("市内全域", "501 Whole city", "市内全域"),
        ("日・時間（8-20）", "502 Hours", "8-20"), ("日・時間（日曜・休日を除く）", "502 Except Sundays and holidays", "日曜・休日を除く"), ("日・時間（7:30-9:00）", "502 Commuting hours", "7:30-9:00"),
        ("車両の種類（大型車）", "503 Large vehicles", "大型車"), ("車両の種類（原付を除く）", "503 Except mopeds", "原付を除く"), ("車両の種類（自転車を除く）", "503 Except bicycles", "自転車を除く"), ("車両の種類（工事用車両を除く）", "503 Except construction vehicles", "工事用車両を除く"),
        ("駐車余地6m", "504 Parking clearance 6 m", "駐車余地6m"), ("安全速度30km/h", "508 Safe speed 30 km/h", "安全速度|30km/h"), ("注意", "510 Caution", "注意"), ("注意事項（路肩弱し）", "510 Soft shoulder", "路肩弱し"), ("注意事項（対向車多し）", "510 Oncoming traffic", "対向車多し"),
        ("規制理由（騒音防止区間）", "510 Noise prevention", "騒音防止区間"), ("規制理由（歩行者横断多し）", "510 Many pedestrians", "歩行者横断多し"), ("通学路", "School route", "通学路"), ("工事中", "Work in progress", "工事中"), ("区域 ここまで", "End of zone", "区域|ここまで")):
    _put("plate", _ja, _en, (500, 130 + 90 * _text.count("|")), _plate, [("text", "文字", "Text", _text)])
for _way, _ja, _en in (("right", "始まり（右矢印）", "505 Begin (right arrow)"), ("both", "区間内（両矢印）", "506 Within the section"), ("left", "終わり（左矢印）", "507 End (left arrow)")):
    _put("plate", _ja, _en, (500, 220), _plate_arrow(_way), [("text", "文字", "Text", {"right": "ここから", "both": "区間内", "left": "ここまで"}[_way])])

# ---------------------------------------------------------------- カーブミラー
# 1面の (鏡の幅, 高さ, 曲がりの半径), 1面のとき・2面のときの (柱の太さ, 柱の長さ, 基礎の深さ)。mm
# 鏡の大きさと曲がり・φ600～800 の柱は市販品と自治体の工事の例。角形1面の基礎は、幅 30 cm・舗装なし・風速 40 m/s の標準の表。ほかの基礎と φ1000 の柱は目安
MIRRORS = (((("丸形 φ600", "Round traffic mirror 600 mm"), ("丸形 φ600", "Double round traffic mirror 600 mm")), 600, 600, 2200, (76.3, 3600, 1000), (76.3, 4000, 1300)), ((("丸形 φ800", "Round traffic mirror 800 mm"), ("丸形 φ800", "Double round traffic mirror 800 mm")), 800, 800, 3000, (76.3, 4000, 1200), (89.1, 4400, 1500)),
           ((("丸形 φ1000", "Round traffic mirror 1000 mm"), ("丸形 φ1000", "Double round traffic mirror 1000 mm")), 1000, 1000, 3600, (89.1, 4400, 1400), (101.6, 4800, 1800)), ((("角形 600×450", "Rectangular traffic mirror 600 x 450 mm"), ("角形 600×450", "Double rectangular traffic mirror 600 x 450 mm")), 600, 450, 2200, (76.3, 3600, 1000), (76.3, 4000, 1300)),
           ((("角形 800×600", "Rectangular traffic mirror 800 x 600 mm"), ("角形 800×600", "Double rectangular traffic mirror 800 x 600 mm")), 800, 600, 3000, (76.3, 4000, 1200), (89.1, 4400, 1500)))
_RIM, _SKY, _LAND, _WAY = (0.96, 0.42, 0.05), (0.78, 0.88, 0.95), (0.55, 0.68, 0.50), (0.45, 0.47, 0.50)


def _reflect(b, cx, cy, w, h):
    """枠と、道が映った鏡の絵"""
    rim, low = 20, cy + h * 0.06                        # low = 地平線
    if w == h:
        r = w / 2
        b.disc(cx, cy, r + rim, _RIM)
        b.disc(cx, cy, r, _SKY)
        edge = lambda y: math.sqrt(max(r * r - (y - cy) ** 2, 0.0))
    else:
        b.rect(cx - w / 2 - rim, cy - h / 2 - rim, w + 2 * rim, h + 2 * rim, _RIM, 45)
        b.rect(cx - w / 2, cy - h / 2, w, h, _SKY, 25)
        edge = lambda y: w / 2 - max(0.0, 25 - (y - cy + h / 2))
    bottom = cy - h / 2
    ys = [bottom + (low - bottom) * i / 16 for i in range(17)]
    b.poly([(cx - edge(y), y) for y in ys] + [(cx + edge(y), y) for y in reversed(ys)], _LAND)
    road = lambda y: min(edge(y), w * (0.03 + 0.30 * (low - y) / (low - bottom)))
    b.poly([(cx - road(y), y) for y in ys] + [(cx + road(y), y) for y in reversed(ys)], _WAY)
    for i in (1, 5, 9, 12):
        b.rect(cx - w * 0.012, ys[i], w * 0.024, (low - bottom) * 0.1, WHITE)


def _looking_glass(w, h, count):
    def _work(v):
        wide = (w + 60) * count
        b = Board(max(wide, 700), h + 760)
        x = b.w / 2
        b.rect(x - 38, 0, 76, h + 400, _RIM)
        for i in range(count):
            _reflect(b, x + (i - (count - 1) / 2) * (w + 60), h / 2 + 730, w, h)
        if v["text"].strip():
            b.rect(x - 90, 60, 180, 600, YELLOW, 10)
            b.text(v["text"], x - 70, 90, 140, 540, BLACK, vertical=True)
        return b
    return _work


def _notice(b, text):
    b.fill(YELLOW)
    b.text(text, 20, 30, 140, 540, BLACK, vertical=True)


def notice_board(text):
    """カーブミラーの柱に付ける注意板（180 × 600）"""
    b = Board(180, 600, box(0, 0, 180, 600, 10))
    _notice(b, str(text).replace("｜", "\n").replace("|", "\n"))
    return b


for _count, _ja_end in ((1, "1面"), (2, "2面（T字路など）")):
    for _names, _w, _h, _r, *_posts in MIRRORS:
        _pole, _long, _deep = _posts[_count - 1]
        _put("mirror", f"カーブミラー {_names[_count - 1][0]} {_ja_end}", _names[_count - 1][1], (_w * _count, _h), _looking_glass(_w, _h, _count), [("text", "柱の注意板の文字（空なら付けない）", "Notice plate on the pole (empty = none)", "注意")], post="pole",
             mirror={"face": (float(_w), float(_h)), "curve": float(_r), "count": _count, "pole": _pole, "length": float(_long), "deep": float(_deep)})

# ---------------------------------------------------------------- 自由文
INKS = [("赤", RED), ("黒", BLACK), ("青", BLUE), ("緑", GREEN), ("白", WHITE), ("黄", YELLOW)]
PAPERS = [("白", WHITE), ("黄", YELLOW), ("赤", RED), ("青", BLUE), ("緑", GREEN), ("オレンジ", ORANGE), ("黒", BLACK), ("クリーム", CREAM)]


def _color(text, table_, other):
    return next((c for n, c in table_ if n == str(text).strip()), other)


def _free(size, vertical):
    def _work(v):
        w, h = size
        b = Board(w, h)
        ink, paper = _color(v["ink"], INKS, RED), _color(v["paper"], PAPERS, WHITE)
        b.fill(paper)
        k = min(w, h) / 40
        b.frame(k * 0.6, k * 0.6, w - k * 1.2, h - k * 1.2, k * 0.5, ink, k)
        low = k * 3
        if v["sub"].strip():
            tall_sub = min(h * 0.18, w * 0.3)
            b.text(v["sub"], k * 3, low, w - k * 6, tall_sub, ink)
            low += tall_sub + k
        b.text(v["text"], k * 3, low, w - k * 6, h - low - k * 3, ink, vertical=vertical)
        return b
    return _work


for _ja, _en, _size, _tategaki, _text in (("縦書き 550×1400", "Vertical, 550 x 1400", (550, 1400), True, "ここに文字"), ("横書き 1400×550", "Horizontal, 1400 x 550", (1400, 550), False, "ここに文字"), ("横書き 900×600", "Horizontal, 900 x 600", (900, 600), False, "ここに|文字を書く"),
                                          ("大きな看板 1800×900", "Large, 1800 x 900", (1800, 900), False, "ここに文字を|書いてください"), ("現場名の看板 1800×600", "Site name board, 1800 x 600", (1800, 600), False, "○○建設工事"), ("小さい札 300×200", "Small plate, 300 x 200", (300, 200), False, "鍵かけ厳守"),
                                          ("横断幕 3600×900", "Banner, 3600 x 900", (3600, 900), False, "地域とともに　無事故で完成")):
    _put("free", _ja, _en, _size, _free(_size, _tategaki), [("text", "文字（｜で改行）", "Text (| = new line)", _text), ("sub", "下の小さい文字", "Small text below", ""), ("ink", "文字の色（赤 黒 青 緑 白 黄）", "Ink (赤 黒 青 緑 白 黄)", "赤" if _tategaki else "黒"),
                                                                                ("paper", "地の色（白 黄 赤 青 緑 オレンジ 黒 クリーム）", "Paper (白 黄 赤 青 緑 オレンジ 黒 クリーム)", "白")], post="legs" if _size[0] > 600 else None)


def search(words, group=None):
    """分類と言葉で探す。言葉はスペースで区切って、全部入っている物"""
    parts = [w.lower() for w in str(words).replace("　", " ").split()]
    out = []
    for s in SIGNS:
        if group and s.group != group:
            continue
        text = f"{s.ja} {s.en} {localize(s.en)} {' '.join(f[3] for f in s.fields)}".lower().replace("|", "")
        if all(p in text for p in parts):
            out.append(s)
    return out

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/PlankWall.py
"""板柵土留め（杭と横板の、自立式の土留め）の計算。FreeCAD を使わない。単位は m・kN、応力は N/mm²

・土圧: ランキンの主働土圧。粘着力のある土は、0.3γz より小さくしない
・板: 杭と杭の間を単純ばりとし、いちばん下の板にかかる土圧で計算する
・杭: 地面から下を、半無限長の弾性床上のはり（Chang の式）とする。根入れは 2.5/β 以上
・つり合い: 杭の先のまわりで、受働土圧と主働土圧のモーメントの比が 1.2 以上。1本の杭は、杭の幅の times 倍の土で支えられるとする（Broms の考え方では 3 倍）
"""
import math

LOG, HSTEEL, PIPE = range(3)
PINE, CEDAR, CONCRETE, OTHER = range(4)
SAFE, EMBED = 1.2, 2.5
#   土: 日本語, 英語, 単位体積重量, 内部摩擦角, 粘着力, N値
SOILS = (("砂質土（ふつう）", "Sand, medium", 18, 30, 0, 10), ("砂質土（ゆるい）", "Sand, loose", 17, 25, 0, 5), ("砂質土（締まっている）", "Sand, dense", 19, 35, 0, 30), ("れき・砂れき", "Gravel", 20, 35, 0, 30),
         ("盛土・埋め戻し土", "Fill", 18, 25, 0, 5), ("粘性土（やわらかい）", "Clay, soft", 15, 0, 20, 3), ("粘性土（ふつう）", "Clay, medium", 16, 0, 35, 6), ("粘性土（かたい）", "Clay, stiff", 17, 0, 60, 12))
#   H形鋼: 呼び名: 高さ, 幅, ウェブ, フランジ (mm), 断面係数 cm³, 断面二次モーメント cm⁴, 質量 kg/m
HS = {"H-100×100×6×8": (100, 100, 6, 8, 75.6, 378, 16.9), "H-125×125×6.5×9": (125, 125, 6.5, 9, 134, 839, 23.6), "H-150×150×7×10": (150, 150, 7, 10, 216, 1620, 31.1), "H-175×175×7.5×11": (175, 175, 7.5, 11, 331, 2900, 40.4),
      "H-200×200×8×12": (200, 200, 8, 12, 472, 4720, 49.9), "H-250×250×9×14": (250, 250, 9, 14, 860, 10700, 71.8), "H-300×300×10×15": (300, 300, 10, 15, 1350, 20200, 93.0)}
PIPES = ((48.6, 2.4), (60.5, 3.2), (76.3, 3.2), (89.1, 3.2), (101.6, 4.2), (114.3, 4.5), (139.8, 4.5), (165.2, 5.0))
LOGS = (90, 100, 120, 150, 180, 200)
PLANKS = (24, 30, 36, 45, 50, 60, 75, 90)            # 板の厚さ mm
#   木: 許容曲げ, 許容せん断（仮設）, ヤング係数, 重さ kN/m³
WOOD = {PINE: (13.5, 1.05, 9000.0, 6.0), CEDAR: (10.5, 0.75, 7000.0, 4.5)}


def posts(family):
    """杭の一覧: [{name, D（幅 m）, deep（奥行き m）, Z（m³）, I（m⁴）, A（せん断の面積 m²）, heavy（kg/m）, ...}]"""
    out = []
    if family == HSTEEL:
        for name, (h, b, tw, tf, z, i, w) in HS.items():
            out.append({"name": name, "D": b / 1e3, "deep": h / 1e3, "Z": z / 1e6, "I": i / 1e8, "A": tw * (h - 2 * tf) / 1e6, "heavy": w, "h": h, "b": b, "tw": tw, "tf": tf, "k": 1.0})
    elif family == PIPE:
        for d, th in PIPES:
            inner = d - 2 * th
            i = math.pi * (d ** 4 - inner ** 4) / 64
            a = math.pi * (d * d - inner * inner) / 4
            out.append({"name": f"φ{d:g}×{th:g}", "D": d / 1e3, "deep": d / 1e3, "Z": i / (d / 2) / 1e9, "I": i / 1e12, "A": a / 1e6, "heavy": a * 7.85e-3, "k": 2.0, "th": th})
    else:
        for d in LOGS:
            out.append({"name": f"φ{d}", "D": d / 1e3, "deep": d / 1e3, "Z": math.pi * d ** 3 / 32 / 1e9, "I": math.pi * d ** 4 / 64 / 1e12, "A": math.pi * d * d / 4 / 1e6, "heavy": None, "k": 4 / 3})
    return out


def limits(kind, long_):
    """木の (許容曲げ, 許容せん断, ヤング係数)。長く使うときは、仮設の 1.5 分の1"""
    b, s, e, _w = WOOD[kind]
    return (round(b / 1.5, 1), round(s / 1.5, 2), e) if long_ else (b, s, e)


def active(v, z):
    """深さ z（背面の地面から）の主働土圧 kN/m²"""
    ka = math.tan(math.radians(45 - v["phi"] / 2)) ** 2
    p = ka * (v["soil"] * z + v["load"]) - 2 * v["stick"] * math.sqrt(ka)
    return max(p, 0.3 * v["soil"] * z) if v["stick"] > 0 else max(p, 0.0)


def passive(v, z):
    """前面の地面から深さ z の受働土圧 kN/m²"""
    kp = math.tan(math.radians(45 + v["phi"] / 2)) ** 2
    return kp * v["soil"] * z + 2 * v["stick"] * math.sqrt(kp)


def _sum(work, low, high, n=400):
    """low から high まで、work を足し合わせる（シンプソンの式）"""
    d = (high - low) / n
    return d / 3 * sum(work(low + d * i) * (1 if i in (0, n) else 4 if i % 2 else 2) for i in range(n + 1))


def ground(v, post, E):
    """杭の特性値 β（1/m）と、その途中の値"""
    e0 = 2800.0 * v["N"]
    if v["stick"] > 0:
        e0 = min(e0, 210.0 * v["stick"])
    k0 = e0 / 0.3
    eta = min(max(v["gap"] / post["D"], 1.0), 4.0)
    kh = eta * k0 * (10 / 0.3) ** -0.75
    beta = (kh * post["D"] / (4 * E * 1000 * post["I"])) ** 0.25
    return {"e0": e0, "k0": k0, "eta": eta, "kh": kh, "beta": beta}


def material(v):
    """杭の (許容曲げ, 許容せん断, ヤング係数)"""
    if v["family"] == LOG:
        return limits(v["log_wood"], v["long_use"])
    return (140.0, 80.0, 2.0e5) if v["long_use"] else (210.0, 120.0, 2.0e5)


def plank(v, thick):
    """板の計算。thick は m"""
    z = max(v["H"] - v["board"] / 2, v["H"] / 2)     # いちばん下の板のまん中
    p = active(v, z)
    span = v["gap"]
    m, s = p * span ** 2 / 8, p * span / 2
    r = {"p": p, "z": z, "m": m, "s": s}
    if v["wood"] == CONCRETE:                        # コンクリートの柵板は、メーカーの値と比べる
        r.update(allow=v["board_m"], rate=m / v["board_m"] if v["board_m"] > 0 else None, sigma=None)
        r["ok"] = v["board_m"] > 0 and m <= v["board_m"] * (1 + 1e-9)
        return r
    sa, ta, e = limits(v["wood"], v["long_use"]) if v["wood"] in WOOD else (v["sa"], v["sa"] / 10, v["E"])
    r["sigma"], r["tau"] = m / (thick ** 2 / 6) / 1000, 1.5 * s / thick / 1000
    r["bend"] = 5 * p * span ** 4 / (384 * e * 1000 * thick ** 3 / 12) * 1000
    r.update(sa=sa, ta=ta, E=e, rate=max(r["sigma"] / sa, r["tau"] / ta))
    r["ok"] = r["rate"] <= 1 + 1e-9
    return r


def pile(v, post):
    """杭の計算。1本が、間隔 gap の幅の土圧を受ける"""
    sa, ta, E = material(v)
    H, a = v["H"], v["gap"]
    r = ground(v, post, E)
    P = a * _sum(lambda z: active(v, z), 0, H)
    M0 = a * _sum(lambda z: active(v, z) * (H - z), 0, H)
    h0 = M0 / P if P > 0 else 0.0
    b, EI = r["beta"], E * 1000 * post["I"]
    k = 1 + 2 * b * h0
    M = P / (2 * b) * math.sqrt(k * k + 1) * math.exp(-math.atan(1 / k))
    y1, turn = (1 + b * h0) * P / (2 * EI * b ** 3), k * P / (2 * EI * b ** 2)
    y3 = a * _sum(lambda z: active(v, z) * (H - z) ** 2 * (3 * H - (H - z)), 0, H) / (6 * EI)
    r.update(P=P, M0=M0, h0=h0, M=M, where=math.atan(1 / k) / b, y1=y1 * 1000, y2=turn * H * 1000, y3=y3 * 1000, sa=sa, ta=ta, E=E)
    r["top"] = r["y1"] + r["y2"] + r["y3"]
    r["sigma"], r["tau"] = max(M, M0) / post["Z"] / 1000, post["k"] * P / post["A"] / 1000
    r["need_b"] = EMBED / b
    r["wide"] = min(v["times"] * post["D"], v["gap"])
    r["limit"] = v["sway"] / 100 * H * 1000
    return r


def balance(v, post, r, d):
    """根入れ d のときの (主働のモーメント, 受働のモーメント, 比)"""
    drive = r["P"] * (r["h0"] + d) + post["D"] * _sum(lambda z: active(v, v["H"] + z) * (d - z), 0, d, 100)
    hold = r["wide"] * _sum(lambda z: passive(v, z) * (d - z), 0, d, 100)
    return drive, hold, hold / drive if drive > 0 else 99.0


def need_depth(v, post, r):
    """つり合いから要る根入れ（m）。見つからなければ None"""
    if balance(v, post, r, 15.0)[2] < SAFE:
        return None
    low, high = 0.0, 15.0
    for _i in range(40):
        mid = (low + high) / 2
        low, high = (mid, high) if balance(v, post, r, mid)[2] < SAFE else (low, mid)
    return high


def solve(v):
    """今の部材での答え。auto なら、杭・板・根入れを小さい物から選ぶ。条件に合う物がなければ、いちばん大きい物で返す"""
    v = dict(v)
    many = posts(v["family"])
    if v["auto"]:
        for i, t in enumerate(PLANKS):
            v["thick"] = t / 1000
            if v["wood"] == CONCRETE or plank(v, v["thick"])["ok"]:
                break
        for i, post in enumerate(many):
            r = pile(v, post)
            v["post"] = i
            if r["sigma"] <= r["sa"] and r["tau"] <= r["ta"] and r["top"] <= r["limit"] and need_depth(v, post, r) is not None:
                break
    post = many[min(v["post"], len(many) - 1)]
    r = pile(v, post)
    r["need_m"] = need_depth(v, post, r)
    r["need"] = max(r["need_b"], r["need_m"] or 15.0)
    if v["auto"]:
        v["deep"] = min(math.ceil(r["need"] * 10 - 1e-6) / 10, 15.0)
    r["drive"], r["hold"], r["safe"] = balance(v, post, r, v["deep"])
    b = plank(v, v["thick"])
    r["checks"] = {"plank": b["ok"], "bend": r["sigma"] <= r["sa"] * (1 + 1e-9), "shear": r["tau"] <= r["ta"] * (1 + 1e-9), "deep": v["deep"] >= r["need_b"] - 1e-6, "safe": r["safe"] >= SAFE - 1e-6, "sway": r["top"] <= r["limit"] * (1 + 1e-9)}
    r["ok"] = all(r["checks"].values())
    return v, post, b, r


def amounts(v, post):
    """数量"""
    bays = max(1, int(math.ceil(v["L"] / v["gap"] - 1e-9)))
    rows = max(1, int(math.ceil(v["H"] / v["board"] - 1e-9)))
    q = {"bays": bays, "posts": bays + 1, "post_long": v["H"] + v["over"] + v["deep"], "rows": rows, "boards": rows * bays, "step": v["L"] / bays, "area": rows * v["board"] * v["L"]}
    q["post_sum"] = q["posts"] * q["post_long"]
    unit = {LOG: WOOD[v["log_wood"]][3] / 9.80665 * 1000}.get(v["family"])
    q["post_m3"] = q["post_sum"] * math.pi * post["D"] ** 2 / 4 if v["family"] == LOG else None
    q["post_kg"] = q["post_m3"] * unit if q["post_m3"] is not None else q["post_sum"] * post["heavy"]
    q["board_m3"] = q["area"] * v["thick"]
    q["sheet"] = (v["H"] + 0.3) * v["L"] if v["sheet"] else 0.0
    q["gravel"] = v["H"] * v["L"] * v["back"]
    return q

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Jewelry/MakeStuds.py
"""スタッズ（革や布に付ける飾りびょう）。布の面が z = 0、飾りが上、留め具が下"""
import math

import FreeCADGui
import Part

import Core.Charm as Charm
import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Tool.MechElec.MakeBoltNut import ridge

PYRAMID, SPIKE, DOME, FLAT, STAR, HEXA, HEART, CROSS, BULLET, FLOWER = range(10)
CLAW, SCREW, RIVET, GLUE, SEW, PIN = range(6)
COLORS = ((0.80, 0.81, 0.84), (0.90, 0.74, 0.36), (0.30, 0.30, 0.33), (0.90, 0.64, 0.54), (0.72, 0.55, 0.32))


def form_names():
    return [t("ピラミッド（四角すい）", "Pyramid"), t("スパイク（とがった円すい）", "Spike (cone)"), t("丸（ドーム）", "Dome"), t("平たい丸（ふちを落とす）", "Flat round (beveled)"), t("星", "Star"), t("六角", "Hexagon"), t("ハート", "Heart"), t("十字", "Cross"), t("弾丸", "Bullet"), t("花", "Flower")]


def back_names():
    return [t("つめ（差して折り曲げる）", "Prongs (push through and bend)"), t("ねじ（裏からねじで留める）", "Screw back"), t("カシメ（裏の座にはめる）", "Rivet with a cap"), t("平ら（接着する）", "Flat (glue on)"), t("縫い穴", "Sewing holes"), t("ピアスの軸", "Earring post")]


def star(r, n=5, inner=0.48):
    return [(r * q * math.cos(a), r * q * math.sin(a)) for q, a in ((1.0 if i % 2 == 0 else inner, math.pi / 2 + math.pi * i / n) for i in range(2 * n))]


def outline(v):
    """角のある形の、下の輪郭（点の並び）"""
    r, k = v["size"] / 2, v["form"]
    if k == PYRAMID:
        return [(-r, -r), (r, -r), (r, r), (-r, r)]
    if k == STAR:
        return star(r)
    if k == HEXA:
        return [(r * math.cos(math.pi * i / 3), r * math.sin(math.pi * i / 3)) for i in range(6)]
    w = 0.36 * r
    return [(-w, -r), (w, -r), (w, -w), (r, -w), (r, w), (w, w), (w, r), (-w, r), (-w, w), (-r, w), (-r, -w), (-w, -w)]


def crown(v):
    """飾りの部分。下の面が z = 0"""
    k, r, H = v["form"], v["size"] / 2, v["high"]
    rim = min(0.15 * H + 0.3, 0.3 * H, 1.2)          # まっすぐなふち
    if k in (PYRAMID, STAR, HEXA, CROSS):
        ring = outline(v)
        if k == HEXA:                                # 上が平らな、宝石のような形
            small = [(0.55 * x, 0.55 * y) for x, y in ring]
            top = Part.makeLoft([Part.makePolygon([vec(x, y, z) for x, y in q + q[:1]]) for q, z in ((ring, rim), (small, H))], True, True)
        else:                                        # 中央のとがった先へ向かう、三角の面
            top = Part.makeLoft([Part.makePolygon([vec(x * s, y * s, z) for x, y in ring + ring[:1]]) for s, z in ((1.0, rim), (0.02, H))], True, True)
        if top.Volume < 0:
            top.reverse()
        return Kit.join(Kit.plate(ring, rim), [top])
    if k in (HEART, FLOWER):
        path = Charm.heart(2 * r) if k == HEART else Charm.blossom(r)
        body = Charm.flat(path, [], H)
        edges = [e for e in body.Edges if e.BoundBox.ZMin > H - 1e-3]
        return Kit.soften(body, edges, min(0.55 * H, 0.16 * v["size"]))
    if k == SPIKE:
        path = [(0, 0), (r, 0), (r, rim), (0.08 * r, H - 0.05 * r), (0, H)]
        return Lathe.turned([("line", p) for p in path])
    if k == BULLET:
        z = max(H - 1.3 * r, rim)
        q = (r * r + (H - z) ** 2) / (2 * r)         # 先がとがる弧
        a = math.asin(min((H - z) / q, 1.0)) / 2
        return Lathe.turned([("line", (0, 0)), ("line", (r, 0)), ("line", (r, z)), ("arc", (r - q + q * math.cos(a), z + q * math.sin(a)), (0, H))])
    if k == FLAT:
        b = min(0.6 * H, 0.35 * r)
        return Lathe.turned([("line", p) for p in ((0, 0), (r, 0), (r, H - b), (r - b, H), (0, H))])
    h = H - rim                                      # ドーム
    if h >= r:                                       # 半球より高いときは、まっすぐな胴を足す
        return Lathe.turned([("line", (0, 0)), ("line", (r, 0)), ("line", (r, H - r)), ("arc", (r * math.sqrt(0.5), H - r + r * math.sqrt(0.5)), (0, H))])
    q = (r * r + h * h) / (2 * h)
    a = math.asin(r / q) / 2
    return Lathe.turned([("line", (0, 0)), ("line", (r, 0)), ("line", (r, rim)), ("arc", (q * math.sin(a), H - q + q * math.cos(a)), (0, H))])


def room(v):
    """中心から、留め具を付けられる半径"""
    return v["size"] / 2 * {STAR: 0.48, CROSS: 0.5, HEART: 0.5, FLOWER: 0.62, HEXA: 0.86}.get(v["form"], 1.0)


def build(v, step=None):
    top, back, r, H, deep = crown(v), v["back"], room(v), v["high"], v["cloth"]
    name = form_names()[v["form"]].split("（")[0].split(" (")[0]
    color, others = COLORS[v["color"]], []
    if back == CLAW:                                 # つめ。布の厚さより 4 mm 長い
        s = 0.72 * r
        places = [(s, 0, 0), (-s, 0, 0)] if v["size"] < 8 else [(s, 0, 0), (0, s, 90), (-s, 0, 180), (0, -s, 270)]
        w, tk = max(1.4, 0.28 * r), 0.7
        claws = []
        for x, y, a in places:
            one = Part.Face(Part.makePolygon([vec(0, -w / 2, 0.3), vec(0, w / 2, 0.3), vec(0, w / 2, -deep - 2.2), vec(0, 0, -deep - 4), vec(0, -w / 2, -deep - 2.2), vec(0, -w / 2, 0.3)])).extrude(vec(tk, 0, 0))
            one.translate(vec(-tk / 2, 0, 0))
            one.rotate(vec(0, 0, 0), vec(0, 0, 1), a)
            one.translate(vec(x, y, 0))
            claws.append(one)
        top = Kit.join(top, claws)
    elif back == SCREW:                              # 本体に M3 か M4 のめねじ、裏から平たい頭のねじ
        d, pitch = (3.0, 0.5) if r < 5 else (4.0, 0.7)
        post, long_ = d / 2 + 1.1, max(deep - 0.4, 0.6)
        top = Kit.join(top, [Part.makeCylinder(post, long_ + 0.3, vec(0, 0, -long_))])
        bite = min(0.55 * H, 5.0)
        top = Kit.carve(top, [Part.makeCylinder((d - 0.9 * pitch) / 2, bite + long_ + 1, vec(0, 0, -long_ - 1))])
        core = (d - 0.2) / 2 - 0.6134 * pitch
        shaft = bite + long_ - 0.4
        screw = Kit.join(Lathe.turned([("line", p) for p in ((0, 0), (1.3 * d, 0), (1.3 * d, 0.8), (core, 1.3), (core, 1.3 + shaft), (0, 1.3 + shaft))]), [ridge(core, 0.6134 * pitch, pitch, 1.3 + 0.6 * pitch, 1.3 + shaft - 0.5 * pitch, True)])
        screw = Kit.carve(screw, [Part.makeBox(3 * d, 0.7, 0.55, vec(-1.5 * d, -0.35, -0.01))])
        screw.translate(vec(v["size"] * 1.15, 0, 0))
        others.append(("Stud_Screw", t("裏のねじ", "Back screw"), screw, color))
    elif back == RIVET:                              # 足を、裏の座の穴へ押し込む
        pin = min(1.6, 0.45 * r)
        top = Kit.join(top, [Lathe.turned([("line", p) for p in ((0, 0.3), (pin, 0.3), (pin, -deep - 0.2), (pin + 0.2, -deep - 0.9), (pin - 0.25, -deep - 1.8), (0, -deep - 1.8))])])
        cap = Lathe.turned([("line", p) for p in ((0, 0), (pin + 2.2, 0), (pin + 2.2, 0.8), (pin + 1.2, 2.4), (pin + 0.05, 2.4), (pin + 0.05, 1.9), (pin + 0.28, 1.2), (pin + 0.05, 0.5), (0, 0.5))])
        cap.translate(vec(v["size"] * 1.15, 0, 0))
        others.append(("Stud_Cap", t("裏の座", "Back cap"), cap, color))
    elif back == SEW:                                # 裏に、糸の通る橋を付ける
        w, leg = 0.9 * r, 1.6
        loop = Part.makeBox(w, 1.8, leg + 1.0, vec(-w / 2, -0.9, -leg - 0.7))
        top = Kit.carve(Kit.join(top, [loop]), [Part.makeBox(w - 2.0, 4, leg - 0.1, vec(-w / 2 + 1.0, -2, -leg + 0.1))] if w > 2.8 else [Part.makeCylinder(0.45, 6, vec(0, -3, -leg / 2), vec(0, 1, 0))])
    elif back == PIN:
        top = Kit.join(top, [Lathe.turned([("line", p) for p in ((0, 0.3), (0.4, 0.3), (0.4, -8.0), (0.3, -8.3), (0.3, -8.8), (0.4, -9.1), (0.4, -9.6), (0.1, -10.0), (0, -10.0))])])
    rows = [("Stud", name, top, color)] + others
    gapx, gapy = v["size"] * 1.15 + (v["size"] * 1.15 if others else 0), v["size"] * 1.15
    return [(a, b, s.translated(vec(i * gapx, j * gapy, 0)), c) for j in range(v["ny"]) for i in range(v["nx"]) for a, b, s, c in rows]


class StudsDialog(Kit.KitDialog):
    PICTURE = (380, 340)

    def __init__(self, parent=None):
        super(StudsDialog, self).__init__(t("スタッズ作成", "Studs"), parent)
        self.combo_form = self.combo(t("形:", "Shape:"), form_names())
        self.combo_back = self.combo(t("留め方:", "Fastening:"), back_names())
        self.spin_size = self.spin(t("大きさ（幅）:", "Size (width):"), 10, 3, 60, 0.5)
        self.spin_high = self.spin(t("高さ:", "Height:"), 5, 1, 80, 0.5)
        self.spin_cloth = self.spin(t("付ける革や布の厚さ:", "Leather or cloth thickness:"), 2, 0.3, 10, 0.5)
        self.combo_color = self.combo(t("色:", "Color:"), [t("銀色", "Silver"), t("金色", "Gold"), t("黒", "Black"), t("ピンクゴールド", "Rose gold"), t("古い真ちゅう", "Antique brass")])
        self.spin_nx = self.whole(t("横の数:", "Number across:"), 1, 1, 12)
        self.spin_ny = self.whole(t("縦の数:", "Number down:"), 1, 1, 12)
        self.combo_form.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        k = self.combo_form.currentIndex()
        self.spin_high.setValue(round(self.spin_size.value() * {SPIKE: 1.4, BULLET: 1.5, DOME: 0.5, FLAT: 0.25, HEART: 0.3, FLOWER: 0.28, STAR: 0.35, CROSS: 0.3, HEXA: 0.35}.get(k, 0.5) * 2) / 2)
        self.refresh()

    def values(self):
        return {"form": self.combo_form.currentIndex(), "back": self.combo_back.currentIndex(), "size": self.spin_size.value(), "high": self.spin_high.value(), "cloth": self.spin_cloth.value(), "color": self.combo_color.currentIndex(), "nx": self.spin_nx.value(), "ny": self.spin_ny.value()}

    def status(self):
        v = self.values()
        self.spin_cloth.setEnabled(v["back"] in (CLAW, SCREW, RIVET))
        good, notes = True, []
        need = {SCREW: 3.4, RIVET: 2.2, SEW: 1.8, CLAW: 1.8, PIN: 1.2}.get(v["back"], 0)
        if room(v) < need:
            notes.append(t("この形と大きさでは、留め具が付きません。大きくするか、留め方を変えてください。", "The fastening does not fit this shape and size. Make it larger or change the fastening."))
            good = False
        if v["back"] == SCREW and v["high"] < 3:
            notes.append(t("ねじで留めるときは、高さを 3 mm 以上にしてください。", "Use a height of 3 mm or more with a screw back."))
            good = False
        if v["form"] in (SPIKE, BULLET) and v["high"] < 0.7 * v["size"]:
            notes.append(t("とがった形には、高さが足りません。", "Too low for a pointed shape."))
            good = False
        n = v["nx"] * v["ny"]
        lines = ["<b>" + t(f"幅 {v['size']:g} mm、高さ {v['high']:g} mm、{n} 個", f"{v['size']:g} mm wide, {v['high']:g} mm high, {n} pcs") + "</b>",
                 {CLAW: t(f"つめは {v['cloth'] + 4:g} mm。裏へ出して、内側へ折り曲げます。", f"Prongs are {v['cloth'] + 4:g} mm long. Push them through and bend them inward."), SCREW: t("革に 5〜7 mm の穴をあけ、裏からねじで留めます。付け外しができます。", "Punch a 5 to 7 mm hole and fasten from the back. Removable."),
                  RIVET: t("足を穴に通し、裏の座へ強く押し込みます。", "Push the post through the hole and press it into the cap."), GLUE: t("布や革の用の接着剤で付けます。", "Use a fabric or leather adhesive."), SEW: t("裏の輪に糸を通して、縫い付けます。", "Sew it on through the loop at the back."),
                  PIN: t("軸は直径 0.8 mm、長さ 10 mm です。", "The post is 0.8 mm thick and 10 mm long.")}[v["back"]]]
        if v["back"] == CLAW:
            notes.append(t("つめは、金属で作るときだけ曲げられます。3Dプリント（樹脂）では、接着・縫い穴・ねじを選んでください。", "Prongs bend only in metal. For plastic prints, choose glue, sewing or a screw."))
        if v["back"] == PIN:
            notes.append(t("肌に直接ふれます。軸は、銀や、アレルギーの出にくい金属で作ってください。", "It touches the skin. Use silver or a hypoallergenic metal for the post."))
        if v["form"] in (SPIKE, PYRAMID, STAR, BULLET):
            notes.append(t("とがった先で、けがをしないようにしてください。小さな子どもの服には付けないでください。", "Mind the sharp tips. Do not use on small children's clothes."))
        return lines, notes, good

    def paint(self, painter, width, height):
        v = self.values()
        r, H, k = v["size"] / 2, v["high"], v["form"]
        tone = tuple(int(255 * c) for c in COLORS[v["color"]])
        light, dark = tuple(min(255, int(c * 1.2)) for c in tone), tuple(int(c * 0.72) for c in tone)
        low = {CLAW: -v["cloth"] - 4, SCREW: -v["cloth"] - 1.3, RIVET: -v["cloth"] - 2.5, SEW: -1.8, PIN: -10}.get(v["back"], 0)
        drop = -r - 0.35 * v["size"] - H             # 下の図（横から）の、布の面の高さ
        place, _k = Kit.fit([(-r * 1.5, r), (r * 1.5, drop + low)], width, height)
        if k in (PYRAMID, STAR, HEXA, CROSS):
            ring = outline(v)
            n = len(ring)
            for i in range(n):
                a, b = ring[i], ring[(i + 1) % n]
                q = [(0.55 * b[0], 0.55 * b[1]), (0.55 * a[0], 0.55 * a[1])] if k == HEXA else [(0, 0)]
                m = math.atan2(a[1] + b[1], a[0] + b[0])
                Kit.polygon(painter, place, [a, b] + q, light if math.cos(m - 2.2) > 0.4 else dark if math.cos(m - 2.2) < -0.4 else tone)
            if k == HEXA:
                Kit.polygon(painter, place, [(0.55 * x, 0.55 * y) for x, y in ring], light)
        elif k in (HEART, FLOWER):
            Kit.polygon(painter, place, Charm.points(Charm.heart(2 * r) if k == HEART else Charm.blossom(r)), tone)
        else:
            Kit.polygon(painter, place, Kit.circle(0, 0, r, 60), tone)
            Kit.polygon(painter, place, Kit.circle(-0.25 * r, 0.25 * r, (0.3 if k != FLAT else 0.65) * r, 40), light, None)
        rim = min(0.15 * H + 0.3, 0.3 * H, 1.2)
        side = {SPIKE: [(r, 0), (r, rim), (0, H)], PYRAMID: [(r, 0), (r, rim), (0, H)], STAR: [(r, 0), (r, rim), (0, H)], CROSS: [(r, 0), (r, rim), (0, H)], HEXA: [(r, 0), (r, rim), (0.55 * r, H)], FLAT: [(r, 0), (r, 0.4 * H), (0.7 * r, H)], HEART: [(r, 0), (r, 0.5 * H), (0.8 * r, H)], FLOWER: [(r, 0), (r, 0.5 * H), (0.8 * r, H)]}.get(
            k, [(r, 0)] + [(r * math.cos(a), rim + (H - rim) * math.sin(a)) for a in (math.pi / 2 * i / 10 for i in range(11))])
        if v["back"] in (CLAW, SCREW, RIVET):
            Kit.polygon(painter, place, Kit.box(-r * 1.5, drop - v["cloth"], r * 1.5, drop), (196, 156, 112))
        q = room(v)
        if v["back"] == CLAW:
            for s in (-1, 1):
                x, w = s * 0.72 * q, 0.45
                Kit.polygon(painter, place, [(x - w, drop), (x + w, drop), (x + w, drop + low + 1.5), (x, drop + low), (x - w, drop + low + 1.5)], tone)
        elif v["back"] in (SCREW, RIVET):
            w = 2.6 if v["back"] == SCREW else min(1.6, 0.45 * q)
            Kit.polygon(painter, place, Kit.box(-w, drop - v["cloth"], w, drop), tone)
            Kit.polygon(painter, place, Kit.box(-w * 1.9, drop + low, w * 1.9, drop - v["cloth"]), dark)
        elif v["back"] == SEW:
            Kit.polygon(painter, place, Kit.box(-0.45 * q, drop - 1.8, 0.45 * q, drop), tone)
        elif v["back"] == PIN:
            Kit.polygon(painter, place, Kit.box(-0.4, drop - 10, 0.4, drop), tone)
        Kit.polygon(painter, place, [(x, drop + z) for x, z in side] + [(-x, drop + z) for x, z in side[::-1]], tone)


class Tool_MakeStuds:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "studs.png"), "MenuText": "スタッズ作成",
                "ToolTip": "革ジャンやバッグ・ベルトに付ける飾りびょう（スタッズ）を作ります。ピラミッド・スパイク・丸・星・ハートなど10の形と、つめ・ねじ・カシメ・接着・縫い穴・ピアスの6つの留め方を選べます"}

    def Activated(self):
        dlg = StudsDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("スタッズ作成", "Studs"), "Studs", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeStuds", Tool_MakeStuds())

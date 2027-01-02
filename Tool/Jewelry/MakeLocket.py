# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Jewelry/MakeLocket.py
"""写真を入れて、開け閉めできるロケットペンダントを作る。本体とふたを、ちょうつがいの軸でつなぐ

開いて平らに置いた形で考える。軸は Y 方向で x = 0・z = 合わせ面。本体が右、ふたが左
"""
import math

import FreeCAD
import FreeCADGui
import Part

import Core.Charm as Charm
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

ROUND, OVAL, HEART, SQUARE = range(4)
PEG, MAGNET = range(2)
PRINTER, FINE = range(2)
OPEN, CLOSED = range(2)
GOLD, PALE, DARK = (0.90, 0.76, 0.40), (0.95, 0.84, 0.55), (0.55, 0.58, 0.62)
#           壁 底 軸 軸のまわりの肉 すき間 穴のゆとり 写真の枠の幅
SETTING = ((1.6, 1.2, 1.75, 1.2, 0.3, 0.3, 1.2), (1.0, 0.8, 1.0, 0.8, 0.15, 0.12, 0.8))


def outline(v, d):
    """写真の所の輪郭を、d だけ外へ広げたもの（負なら内へ）。写真の中央が原点"""
    a, b, shape = v["wide"] / 2, v["high"] / 2, v["shape"]
    if shape == ROUND:
        return ("round", 0, 0, a + d)
    if shape == OVAL:
        ring = []
        for i in range(36):
            q = 2 * math.pi * i / 36
            nx, ny = b * math.cos(q), a * math.sin(q)
            k = d / math.hypot(nx, ny)
            ring.append((a * math.cos(q) + nx * k, b * math.sin(q) + ny * k))
        return ("loop", ring)
    if shape == HEART:
        r, e = 2 * a / (2 + math.sqrt(2)), math.sqrt(0.5)
        cx, cy, drop = e * r, 3 * e * r, (3 * e + 1) * r / 2           # drop: 上下の中央を原点に合わせる
        R = r + d
        cleft = cy + math.sqrt(R * R - cx * cx)
        tip = -2 * e * d
        fix = lambda x, y: (x, y - drop)
        return [("line", fix(0, tip)), ("line", fix(cx + R * e, cy - R * e)), ("arc", fix(cx + R * math.cos(0.6), cy + R * math.sin(0.6)), fix(0, cleft)),
                ("arc", fix(-cx - R * math.cos(0.6), cy + R * math.sin(0.6)), fix(-cx - R * e, cy - R * e))]
    c = max(min(0.18 * v["wide"], 0.18 * v["high"]) + d, 0.3)
    x, y, k = a + d, b + d, c * (1 - math.sqrt(0.5))
    return [("line", (x, -y + c)), ("line", (x, y - c)), ("arc", (x - k, y - k), (x - c, y)), ("line", (-x + c, y)), ("arc", (-x + k, y - k), (-x, y - c)),
            ("line", (-x, -y + c)), ("arc", (-x + k, -y + k), (-x + c, -y)), ("line", (x - c, -y)), ("arc", (x - k, -y + k), (x, -y + c))]


def edge(ring, y):
    """輪郭の点の並びの、高さ y での右端の x"""
    xs = [a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) for a, b in zip(ring, ring[1:] + ring[:1]) if (a[1] - y) * (b[1] - y) <= 0 and a[1] != b[1]]
    return max(xs)


def plan(v):
    p = dict(v)
    wall, floor, _pin, flesh, clear, _ease, rim = SETTING[v["making"]]
    if v["shape"] == ROUND:
        p["high"] = v["wide"]
    elif v["shape"] == HEART:
        p["high"] = v["wide"] * (3 * math.sqrt(0.5) + 1) / (2 + math.sqrt(2))
    p["rim"], p["clear"] = rim, clear
    p["knuckle"] = (v["pin"] + v["ease"]) / 2 + flesh
    need = [floor + v["deep"], p["knuckle"], 1.8]     # とめ穴（深さ 1.2）の底も残す
    if v["lock"] == MAGNET:
        need.append(v["mag_h"] + 0.2 + 0.6)
    p["T"] = max(need)                               # 片側の厚み
    p["floor"] = p["T"] - v["deep"]
    outer = Charm.points(outline(p, v["wall"]))
    xs, ys = [q[0] for q in outer], [q[1] for q in outer]
    p["half"] = max(xs)
    p["cx"] = p["knuckle"] + clear + p["half"]       # 軸から本体の中央まで
    p["mid"] = 0.0
    if v["shape"] == HEART:                          # いちばん張り出した高さに、ちょうつがいを置く
        r = v["wide"] / (2 + math.sqrt(2))
        p["mid"] = 3 * math.sqrt(0.5) * r - (3 * math.sqrt(0.5) + 1) * r / 2
        p["long"] = min(1.25 * r, 16.0)
    else:
        p["long"] = min((0.62 if v["shape"] == SQUARE else 0.5) * p["high"], 16.0)
    p["long"] = max(p["long"], 6.0)
    p["part"] = (p["long"] - 2 * clear) / 3
    y0 = p["mid"] - p["long"] / 2
    p["rows"] = [(y0 + i * (p["part"] + clear), p["part"]) for i in range(3)]
    p["lock_r"] = v["mag_d"] / 2 + 0.1 if v["lock"] == MAGNET else 1.0
    inner = edge(Charm.points(outline(p, 0.0)), p["mid"])
    p["ear"] = p["lock_r"] + max(0.6 * v["wall"], 0.8)                 # とめる所の、丸い出っ張りの半径
    p["ear_x"] = inner + p["lock_r"] + max(0.5 * v["wall"], 0.7)       # 本体の中央から
    p["eye_r"] = v["eye"] / 2 + max(v["wall"] * 0.9, 1.0)
    if v["shape"] == HEART:                          # くぼみから立ち上げる
        cleft = max(q[1] for q in outer if abs(q[0]) < 1e-6)
        p["eye_y"] = max(cleft + v["eye"] / 2 + 0.6, max(ys) - 0.2)
        p["neck"] = cleft - 0.6 * v["wall"]
    else:
        p["eye_y"] = max(ys) + v["eye"] / 2 + 0.2
        p["neck"] = None
    p["top"], p["low"] = p["eye_y"] + p["eye_r"], min(ys)
    return p


def half(p, side, step=None):
    """片側。side = 1 なら本体（右）、-1 ならふた（左）"""
    T, cx, r = p["T"], side * p["cx"], p["knuckle"]
    body = Charm.flat(outline(p, p["wall"]), [], T)
    bottom = [e for e in body.Edges if e.BoundBox.ZMax < 1e-3]
    body = Kit.soften(body, bottom, min(0.35 * p["wall"], 0.35 * p["floor"]), True)
    body.translate(vec(cx, 0, 0))
    rows = [p["rows"][0], p["rows"][2]] if side > 0 else [p["rows"][1]]
    ring, parts = Charm.points(outline(p, p["wall"])), []
    for y, long_ in rows:
        reach = p["cx"] - min(edge(ring, y), edge(ring, y + long_)) + 0.7 * p["wall"]                 # 本体の壁の中まで
        x0, x1 = sorted((-side * 0.5 * r, side * reach))
        parts.append(Part.makeBox(x1 - x0, long_, T, vec(x0, y, 0)))
        parts.append(Part.makeCylinder(r, long_, vec(0, y, T), vec(0, 1, 0)))
    parts.append(Part.makeCylinder(p["ear"] + (0.6 if side < 0 else 0), T, vec(cx + side * p["ear_x"], p["mid"], 0)))
    if side > 0:
        parts.append(Part.makeCylinder(p["eye_r"], T, vec(cx, p["eye_y"], 0)))
        if p["neck"] is not None:
            w = 1.5 * p["eye_r"]
            parts.append(Part.makeBox(w, p["eye_y"] - p["neck"], T, vec(cx - w / 2, p["neck"], 0)))
    body = Kit.join(body, parts)
    if step:
        step(1)
    deep = Charm.flat(outline(p, 0.0), [], p["deep"] + 5, T - p["deep"])
    deep.translate(vec(cx, 0, 0))
    tools = [deep]
    hole = p["pin"] / 2 + (0.05 if side > 0 else p["ease"] / 2)       # 軸は本体にきつめ、ふたにゆるめ
    tools.append(Part.makeCylinder(hole, p["long"] + 4, vec(0, p["rows"][0][0] - 2, T), vec(0, 1, 0)))
    spot = (cx + side * p["ear_x"], p["mid"])
    if p["lock"] == MAGNET:
        tools.append(Part.makeCylinder(p["lock_r"], p["mag_h"] + 1.2, vec(*spot, T - p["mag_h"] - 0.2)))
    elif side > 0:
        tools.append(Part.makeCylinder(p["lock_r"] + 0.5 * p["ease"], 2.2, vec(*spot, T - 1.2)))
    if side > 0:
        tools.append(Part.makeCylinder(p["eye"] / 2, T + 2, vec(cx, p["eye_y"], -1)))
    body = Kit.carve(body, tools)
    if side < 0 and p["lock"] == PEG:
        pin = Part.makeCylinder(p["lock_r"], 1.4, vec(*spot, T - 0.4))
        body = Kit.join(body, [pin])
    if step:
        step(2)
    if side < 0 and p["text"]:                       # ふたの外側は下を向いているので、左右を返して彫る
        size = 0.62 if p["shape"] == HEART else 0.72
        up = p["mid"] * 0.5 if p["shape"] == HEART else 0.0
        letters = Kit.text_solids(p["text"], size * p["wide"], 0.5 * size * p["high"], p["carve"] + 1)
        tools = []
        for solid in letters:
            solid = solid.mirror(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(1, 0, 0))
            solid.translate(vec(cx, up, -1))
            tools.append(solid)
        body = Kit.carve(body, tools)
    return body


def build(p, step=None):
    tell = (lambda n: step(n)) if step else (lambda n: None)
    base = half(p, 1, lambda n: tell(10 + 15 * n))
    lid = half(p, -1, lambda n: tell(50 + 15 * n))
    made = [("Locket_Base", t("ロケット 本体", "Locket, body"), base, GOLD)]
    if p["view"] == CLOSED:
        lid.rotate(vec(0, 0, p["T"]), vec(0, 1, 0), 180)
    made.append(("Locket_Lid", t("ロケット ふた", "Locket, lid"), lid, PALE))
    if p["pin_part"]:
        long_ = p["long"] - 0.4
        pin = Part.makeCylinder(p["pin"] / 2, long_, vec(0, p["mid"] - long_ / 2, p["T"]), vec(0, 1, 0))
        if p["view"] == OPEN:
            pin = Part.makeCylinder(p["pin"] / 2, long_, vec(p["cx"] - long_ / 2, p["low"] - 5, p["pin"] / 2), vec(1, 0, 0))
        made.append(("Locket_Pin", t("ちょうつがいの軸", "Hinge pin"), pin, DARK))
    if p["frame"]:
        g = -p["clear"] * 0.7
        rim = p["rim"]
        if p["shape"] == HEART:                      # 小さいハートでは、くぼみがなくなるほど細くしない
            r = p["wide"] / (2 + math.sqrt(2))
            rim = min(rim, 0.26 * r + g)
        ring = Charm.flat(outline(p, g), [outline(p, g - rim)], 0.8)
        for n, side in enumerate((1, -1)):
            one = ring.copy()
            if p["view"] == CLOSED:
                one.translate(vec(p["cx"], 0, p["T"] - p["deep"] + 0.3 if side > 0 else p["T"] + p["deep"] - 1.1))
            else:
                one.translate(vec(side * p["cx"], p["low"] - 8 - p["pin"] - p["high"] / 2, 0))
            made.append((f"Locket_Frame{n + 1}", t(f"写真を押さえる枠 {n + 1}", f"Photo frame {n + 1}"), one, DARK))
    return made


class LocketDialog(Kit.KitDialog):
    PICTURE = (400, 300)

    def __init__(self, parent=None):
        super(LocketDialog, self).__init__(t("ロケットペンダント作成", "Photo Locket"), parent)
        self.page(t("形", "Shape"))
        self.combo_shape = self.combo(t("形:", "Shape:"), [t("丸", "Round"), t("だ円", "Oval"), t("ハート", "Heart"), t("角丸の四角", "Rounded square")], OVAL)
        self.combo_making = self.combo(t("作り方:", "Made by:"), [t("家庭用の3Dプリンター（フィラメント）", "Home 3D printer (filament)"), t("光造形・鋳造", "Resin printing or casting")])
        self.spin_wide = self.spin(t("写真の幅:", "Photo width:"), 20, 14, 50, 1)
        self.spin_high = self.spin(t("写真の高さ:", "Photo height:"), 26, 14, 60, 1)
        self.spin_deep = self.spin(t("中の深さ（片側）:", "Inner depth (each side):"), 1.6, 0.6, 6, 0.1)
        self.spin_wall = self.spin(t("壁の厚み:", "Wall thickness:"), SETTING[0][0], 0.8, 4, 0.1)
        self.spin_eye = self.spin(t("チェーンを通す穴の直径:", "Chain hole diameter:"), 3, 1.5, 8, 0.1)
        self.line_text = self.line(t("ふたに彫る文字:", "Text engraved on the lid:"), t("空なら彫りません", "Leave empty for none"), "", 12)
        self.spin_carve = self.spin(t("文字の深さ:", "Text depth:"), 0.5, 0.2, 1.5, 0.1)
        self.page(t("開け閉め", "Hinge & lock"))
        self.spin_pin = self.spin(t("軸の太さ:", "Hinge pin thickness:"), SETTING[0][2], 0.6, 3, 0.05, decimals=2)
        self.spin_ease = self.spin(t("軸の穴のゆとり（ふた側）:", "Play in the lid's pin hole:"), SETTING[0][5], 0.05, 0.6, 0.01, decimals=2)
        self.combo_lock = self.combo(t("閉じたときのとめ方:", "Closure:"), [t("小さなピンと穴", "Small peg and hole"), t("磁石", "Magnets")])
        self.spin_mag_d = self.spin(t("磁石の直径:", "Magnet diameter:"), 3, 2, 8, 0.5)
        self.spin_mag_h = self.spin(t("磁石の厚み:", "Magnet thickness:"), 1, 0.5, 4, 0.5)
        self.chk_frame = self.check(t("写真を押さえる枠も作る", "Also make frames that hold the photos"), True)
        self.chk_pin = self.check(t("軸も印刷する", "Also print the hinge pin"), False)
        self.combo_view = self.combo(t("置き方:", "Layout:"), [t("開いて平らに（印刷用）", "Open and flat (for printing)"), t("閉じた形（見本）", "Closed (to see the result)")])
        self.combo_making.currentIndexChanged.connect(self.pick_making)
        self.start()

    def pick_making(self, *_args):
        s = SETTING[self.combo_making.currentIndex()]
        for box, value in ((self.spin_wall, s[0]), (self.spin_pin, s[2]), (self.spin_ease, s[5])):
            box.setValue(value)

    def values(self):
        return {"shape": self.combo_shape.currentIndex(), "making": self.combo_making.currentIndex(), "wide": self.spin_wide.value(), "high": self.spin_high.value(), "deep": self.spin_deep.value(), "wall": self.spin_wall.value(),
                "eye": self.spin_eye.value(), "text": self.line_text.text().strip(), "carve": self.spin_carve.value(), "pin": self.spin_pin.value(), "ease": self.spin_ease.value(), "lock": self.combo_lock.currentIndex(),
                "mag_d": self.spin_mag_d.value(), "mag_h": self.spin_mag_h.value(), "frame": self.chk_frame.isChecked(), "pin_part": self.chk_pin.isChecked(), "view": self.combo_view.currentIndex()}

    def status(self):
        v = self.values()
        self.spin_high.setEnabled(v["shape"] in (OVAL, SQUARE))
        self.spin_mag_d.setEnabled(v["lock"] == MAGNET)
        self.spin_mag_h.setEnabled(v["lock"] == MAGNET)
        self.spin_carve.setEnabled(bool(v["text"]))
        p = plan(v)
        good = True
        lines = ["<b>" + t(f"閉じた大きさ 幅 {p['cx'] + p['knuckle'] + p['ear_x'] + p['ear']:.1f} × 高さ {p['top'] - p['low']:.1f} × 厚み {2 * p['T']:.1f} mm",
                           f"Closed: {p['cx'] + p['knuckle'] + p['ear_x'] + p['ear']:.1f} mm wide, {p['top'] - p['low']:.1f} mm high, {2 * p['T']:.1f} mm thick") + "</b>",
                 t(f"写真は、幅 {p['wide'] - 0.6:.1f} × 高さ {p['high'] - 0.6:.1f} mm に切って、左右に1枚ずつ入ります。", f"Holds two photos, one on each side. Cut them to {p['wide'] - 0.6:.1f} x {p['high'] - 0.6:.1f} mm."),
                 t(f"軸は、太さ {p['pin']:.2f} mm・長さ {p['long'] - 0.4:.1f} mm。フィラメントや真ちゅうの線を切って差し込みます。", f"Hinge pin: {p['pin']:.2f} mm thick, {p['long'] - 0.4:.1f} mm long. Cut a piece of filament or brass wire and push it in.")]
        notes = []
        if v["frame"] and v["deep"] < 1.2:
            notes.append(t("枠（厚み 0.8 mm）と写真を入れるには、中の深さを 1.2 mm 以上にしてください。", "To fit the frame (0.8 mm) and a photo, set the inner depth to 1.2 mm or more."))
        if v["text"] and v["carve"] > p["floor"] - 0.5:
            notes.append(t(f"文字が深く、ふたに穴があきそうです。{max(p['floor'] - 0.5, 0.2):.1f} mm より浅くしてください。", f"The text is too deep for the lid. Make it shallower than {max(p['floor'] - 0.5, 0.2):.1f} mm."))
            good = False
        if v["lock"] == MAGNET:
            notes.append("<b>" + t("磁石は、飲み込むととても危険です。接着剤でしっかり付け、子どもやペットの手の届かない所で使ってください。心臓のペースメーカーなどを使う人は、身につけないでください。",
                                   "Magnets are very dangerous if swallowed. Glue them in firmly and keep the locket away from children and pets. Do not wear it if you have a pacemaker or similar device.") + "</b>")
            notes.append(t("左右の磁石は、引き合う向きを確かめてから付けてください。", "Check that the two magnets attract each other before gluing them."))
        else:
            notes.append(t("ふたが開きやすいときは、ピンの先に、つめ用の透明な塗料を薄くぬると、きつくなります。", "If the lid opens too easily, a thin coat of clear nail polish on the peg makes it tighter."))
        notes.append(t("先に1つ試しに印刷し、軸とふたが動くか確かめてください。", "Print one as a test first, and check that the pin and the lid move."))
        return lines, notes, good

    def paint(self, painter, width, height):
        """開いて上から見た絵"""
        p = plan(self.values())
        far = p["cx"] + p["ear_x"] + p["ear"] + 2
        place, _k = Kit.fit([(-far, p["low"] - 1), (far, p["top"] + 1)], width, height)
        gold, pale, photo, white = (226, 192, 104), (240, 214, 140), (196, 220, 240), (255, 255, 255)
        ring, inner = Charm.points(outline(p, p["wall"])), Charm.points(outline(p, 0.0))
        for side, color in ((1, gold), (-1, pale)):
            cx = side * p["cx"]
            Kit.polygon(painter, place, Kit.circle(cx + side * p["ear_x"], p["mid"], p["ear"] + (0.6 if side < 0 else 0)), color)
            if side > 0:
                if p["neck"] is not None:
                    Kit.polygon(painter, place, Kit.box(cx - 0.75 * p["eye_r"], p["neck"], cx + 0.75 * p["eye_r"], p["eye_y"]), color)
                Kit.polygon(painter, place, Kit.circle(cx, p["eye_y"], p["eye_r"]), color)
                Kit.polygon(painter, place, Kit.circle(cx, p["eye_y"], p["eye"] / 2), white)
            for y, long_ in ([p["rows"][0], p["rows"][2]] if side > 0 else [p["rows"][1]]):
                reach = side * (p["cx"] - min(edge(ring, y), edge(ring, y + long_)) + 0.7 * p["wall"])
                Kit.polygon(painter, place, Kit.box(min(-side * p["knuckle"], reach), y, max(-side * p["knuckle"], reach), y + long_), color)
            Kit.polygon(painter, place, [(cx + x, y) for x, y in ring], color)
            Kit.polygon(painter, place, [(cx + x, y) for x, y in inner], photo)
            Kit.polygon(painter, place, Kit.circle(cx + side * p["ear_x"], p["mid"], p["lock_r"]), (90, 96, 108) if p["lock"] == MAGNET else (150, 120, 60))


class Tool_MakeLocket:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "locket.png"), "MenuText": "ロケットペンダント作成",
                "ToolTip": "写真を入れて、開け閉めできるペンダントを作ります。丸、だ円、ハート、四角から選べ、ふたに文字も彫れます"}

    def Activated(self):
        dlg = LocketDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ロケットペンダント作成", "Photo Locket"), "Locket", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeLocket", Tool_MakeLocket())

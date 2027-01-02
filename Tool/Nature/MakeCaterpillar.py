# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/MakeCaterpillar.py
"""芋虫。いもむし・アゲハの幼虫・しゃくとり虫・毛虫と、印刷したまま節が動く、くねくね芋虫

頭は +x を向く。体は、となりとだけ重なる玉の列（1つおきの玉は、はなれている）
"""
import math

import FreeCADGui
import Part

import Core.Lathe as Lathe
import Core.MakeKit as Kit
from Core.MakeKit import t, vec

PLAIN, SWALLOW, INCH, HAIRY, MOVING = range(5)
STRAIGHT, WAVY, CURLED, RAISED = range(4)
STEP = 0.58                                          # となりの玉との間隔（2つの半径の和に対する割合）
FLOOR = 0.92                                         # 玉の中心の高さ（半径に対する割合）。下を少し切って、平らにする
ARCH = (0, 0, 40, 75, 60, 20, -20, -60, -75, -40, 0, 0)                              # しゃくとり虫の、上り下りの角度
GAP = 0.4                                            # くねくね芋虫の、つなぎ目のすき間（mm）
SWING = 18.0                                         # 1節の曲がる角度（度）
RAINBOW = 5
COLORS = ((0.55, 0.78, 0.30), (0.78, 0.86, 0.36), (0.98, 0.80, 0.30), (0.45, 0.72, 0.90), (0.96, 0.62, 0.72))
RAIN = ((0.93, 0.36, 0.36), (0.97, 0.62, 0.28), (0.98, 0.84, 0.34), (0.52, 0.78, 0.40), (0.40, 0.66, 0.90), (0.62, 0.50, 0.84))
DARK, WHITE, PINK, LEG, HORN, LEAF = (0.13, 0.13, 0.15), (0.97, 0.97, 0.95), (0.98, 0.60, 0.62), (0.80, 0.58, 0.36), (0.98, 0.55, 0.16), (0.36, 0.62, 0.30)


def kind_names():
    return [t("いもむし（ころころ）", "Chubby caterpillar"), t("アゲハの幼虫（目玉もよう）", "Swallowtail caterpillar (eyespots)"), t("しゃくとり虫", "Inchworm"), t("毛虫", "Hairy caterpillar"), t("くねくね芋虫（印刷したまま動く）", "Wiggly caterpillar (moves as printed)")]


def radii(kind, n):
    """節の太さの割合。始めが頭"""
    if kind == INCH:
        return [0.72] + [0.62] * (n - 1)
    out = [1.0] * n
    out[0] = {PLAIN: 1.12, SWALLOW: 0.74, HAIRY: 0.95}[kind]
    if kind == SWALLOW:
        out[1:4] = [0.95, 1.16, 1.10]
    out[-2:] = [0.90, 0.76]
    return out


class Spot:
    """1つの節: 中心・半径・前の向き・左の向き・上の向き"""
    def __init__(self, at, r, way, ground):
        self.at, self.r, self.ground = at, r, ground
        self.f = way
        self.l = vec(-way.y, way.x, 0)
        self.l.normalize()
        self.u = self.f.cross(self.l)

    def toward(self, side, up):
        """左へ side 度、上へ up 度の向き"""
        a, b = math.radians(side), math.radians(up)
        return self.f * (math.cos(a) * math.cos(b)) + self.l * (math.sin(a) * math.cos(b)) + self.u * math.sin(b)

    def on(self, side, up, far=1.0):
        return self.at + self.toward(side, up) * (self.r * far)


def lie(kind, pose, n, size):
    """節の並び（始めが頭）。しっぽから頭へ向かって置く"""
    n = len(ARCH) + 1 if kind == INCH else n
    rs = radii(kind, n)
    k = size / (sum(STEP * (a + b) for a, b in zip(rs, rs[1:])) + rs[0] + rs[-1])
    rs = [r * k for r in rs]
    at, out = vec(0, 0, FLOOR * rs[-1]), []
    ways = []
    for i in range(n - 1, 0, -1):                    # i 番目の節から、1つ前の節へ
        m, lift, yaw = n - 1 - i, 0.0, 0.0
        if kind == INCH:
            lift = ARCH[m]
        else:
            if pose == RAISED:
                lift = {3: 22.0, 2: 44.0, 1: 58.0}.get(i, 0.0)
            if pose == WAVY:
                yaw = 42.0 * math.sin(2 * math.pi * m / max(n - 2, 1) * 1.25)
            if pose == CURLED:
                yaw = -75 + 150.0 * m / max(n - 2, 1)
        long_ = STEP * (rs[i] + rs[i - 1])
        a, b = math.radians(yaw), math.radians(lift)
        ground = lift == 0 and (kind != INCH or m in (0, 1, 10, 11))
        then = vec(at.x, at.y, at.z) + vec(math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b)) * long_
        if ground:
            z = FLOOR * rs[i - 1]
            flat = math.sqrt(max(long_ ** 2 - (z - at.z) ** 2, 0))
            then = vec(at.x + math.cos(a) * flat, at.y + math.sin(a) * flat, z)
        ways.append((at, a, b, ground))
        at = then
    ways.append((at, ways[-1][1], ways[-1][2] * (0.3 if kind != INCH else 1.0), ways[-1][3]))
    for (spot, a, b, ground), r in zip(ways, rs[::-1]):
        ground = ground and abs(spot.z - FLOOR * r) < 0.02 * r
        out.append(Spot(spot, r, vec(math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b)), ground))
    out.reverse()
    return out


def under(wide):
    """床より下を切り取る箱"""
    return Part.makeBox(4 * wide, 4 * wide, wide, vec(-2 * wide, -2 * wide, -wide))


def rod(a, b, r, tip=0.0):
    """a から b への丸い棒。先に玉を付けられる"""
    parts = [Part.makeCylinder(r, (b - a).Length, a, b - a)]
    return parts + [Part.makeSphere(tip, b)] if tip else parts


def legs(spots, kind):
    """足。前の3つの節に細い足、うしろの節に太い足"""
    n = len(spots)
    back = [n - 2, n - 1] if kind == INCH else [i for i in range(6, n - 2)] + [n - 1]
    out = []
    for i in [1, 2, 3] + [b for b in back if b > 3]:
        s = spots[i]
        r = (0.15 if i < 4 else 0.24) * s.r
        for side in (-1, 1):
            if s.ground:
                spot = s.at + s.l * (side * 0.62 * s.r)
                out.append(Part.makeCylinder(r, 0.5 * s.r, vec(spot.x, spot.y, 0)))
            else:
                a, b = s.at - s.u * (0.5 * s.r) + s.l * (side * 0.5 * s.r), s.at - s.u * (1.08 * s.r) + s.l * (side * 0.58 * s.r)
                out += rod(a, b, r, r)
    return out


def face(head, kind, feelers):
    """顔の部品: [(名前, 表示名, 立体の一覧, 色), ...]"""
    r, out = head.r, []
    small = kind == SWALLOW
    white, black = [], []
    for side in (-1, 1):
        spot = head.on(side * 34, 20, 0.84)
        if small:
            black.append(Part.makeSphere(0.20 * r, head.on(side * 40, 10, 0.88)))
        else:
            white.append(Part.makeSphere(0.32 * r, spot))
            black.append(Part.makeSphere(0.19 * r, spot + head.toward(side * 22, 14) * (0.19 * r)))
    for i in range(-3, 4):                           # 口
        black.append(Part.makeSphere(0.055 * r, head.on(i * 7.5, -24 + 1.1 * i * i, 0.98)))
    if white:
        out.append(("Caterpillar_Eyes", t("目", "Eyes"), white, WHITE))
        out.append(("Caterpillar_Cheeks", t("ほっぺ", "Cheeks"), [Part.makeSphere(0.2 * r, head.on(side * 62, -12, 0.84)) for side in (-1, 1)], PINK))
    out.append(("Caterpillar_Pupils", t("ひとみと口", "Pupils and mouth"), black, DARK))
    if feelers and not small:
        made = []
        for side in (-1, 1):
            made += rod(head.on(side * 50, 58, 0.85), head.on(side * 50, 62, 1.75), 0.085 * r, 0.17 * r)
        out.append(("Caterpillar_Feelers", t("触角", "Antennae"), made, DARK))
    return out


def still(v):
    """動かない芋虫"""
    kind = v["kind"]
    spots = lie(kind, v["pose"], v["n"], v["size"])
    balls = [Part.makeSphere(s.r, s.at) for s in spots]
    floor = under(v["size"] * 1.5)
    out = []
    if v["color"] == RAINBOW:
        for i, ball in enumerate(balls):             # 色ごとに分けるときは、となりの玉の分を引いて、重ならないようにする
            tools = balls[i + 1:i + 2] + ([floor] if spots[i].at.z < spots[i].r else [])
            out.append((f"Caterpillar_Part{i + 1}", t(f"節 {i + 1}", f"Segment {i + 1}"), Kit.carve(ball, tools), RAIN[i % len(RAIN)]))
    else:
        out.append(("Caterpillar_Body", t("体", "Body"), Kit.carve(Kit.join(balls[0], balls[1:]), [floor]), COLORS[v["color"]]))
    groups = face(spots[0], kind, v["feelers"])
    if v["legs"]:
        groups.append(("Caterpillar_Legs", t("足", "Legs"), legs(spots, kind), LEG))
    if kind == SWALLOW:
        s = spots[2]
        groups.append(("Caterpillar_Spots", t("目玉もよう", "Eyespots"), [Part.makeSphere(0.34 * s.r, s.on(side * 62, 34, 0.76)) for side in (-1, 1)], DARK))
        groups.append(("Caterpillar_Shines", t("目玉もようの光", "Eyespot highlights"), [Part.makeSphere(0.13 * s.r, s.on(side * 58, 38, 1.03)) for side in (-1, 1)], WHITE))
        rings = []
        for i in range(4, len(spots) - 1, 2):        # おび
            s = spots[i]
            band = Part.makeTorus(0.97 * s.r, 0.10 * s.r, s.at, s.f)
            rings.append(Kit.carve(band, [floor]) if s.at.z < 1.1 * s.r else band)
        if rings:
            groups.append(("Caterpillar_Bands", t("おび", "Bands"), rings, (0.20, 0.34, 0.16)))
        if v["feelers"]:
            s, made = spots[1], []
            for side in (-1, 1):
                made += rod(s.on(0, 62, 0.8), s.on(side * 46, 62, 1.95), 0.11 * s.r, 0.15 * s.r)
            groups.append(("Caterpillar_Horns", t("つの（臭角）", "Horns (osmeterium)"), made, HORN))
    if kind == HAIRY:
        hairs = []
        for s in spots[1:]:
            for turn in (-78, -39, 0, 39, 78):
                way = s.u * math.cos(math.radians(turn)) + s.l * math.sin(math.radians(turn))
                hairs.append(Part.makeCone(0.13 * s.r, 0.03 * s.r, 0.72 * s.r, s.at + way * (0.9 * s.r), way))
        groups.append(("Caterpillar_Hair", t("毛", "Hair"), hairs, (0.45, 0.32, 0.22)))
    out += [(a, b, Part.makeCompound(c), d) for a, b, c, d in groups]
    if v["leaf"]:
        out.append(leaf(spots))
        for row in out:
            row[2].translate(vec(0, 0, 3.0))
    return out


def leaf(spots):
    """かじった跡のある葉。上の面が、芋虫の足もとより 0.3 mm 上"""
    r = max(s.r for s in spots)
    x0, x1 = min(s.at.x for s in spots) - 2.2 * r, max(s.at.x for s in spots) + 2.2 * r
    y0, y1 = min(s.at.y for s in spots), max(s.at.y for s in spots)
    my, wide = (y0 + y1) / 2, (y1 - y0) / 2 + 2.6 * r

    def half(f):
        return wide * math.sin(math.pi * f ** 0.85) ** 0.55 if 0 < f < 1 else 0.0
    fs = [i / 48 for i in range(49)]
    edge = [(x0 + (x1 - x0) * f, my + half(f)) for f in fs] + [(x0 + (x1 - x0) * f, my - half(f)) for f in fs[-2:0:-1]]
    plate = Kit.plate(edge, 3.3, -3.0)
    stem = Kit.plate(Kit.band([(x0 + r, my), (x0 - 0.8 * r, my), (x0 - 1.8 * r, my + 0.5 * r)], max(0.4 * r, 2.0)), 3.0, -3.0)
    bites = [Part.makeCylinder(b * r, 8, vec(x0 + (x1 - x0) * f, my + s * (half(f) + 0.1 * r), -6)) for f, s, b in ((0.30, 1, 0.75), (0.37, 1, 0.6), (0.74, -1, 0.8))]
    vein = Part.makeBox(x1 - x0 - 2 * r, max(0.12 * r, 0.8), 2, vec(x0 + r, my - max(0.06 * r, 0.4), -0.5))
    return ("Caterpillar_Leaf", t("葉っぱ", "Leaf"), Kit.carve(Kit.join(plate, [stem]), bites + [vein]), LEAF)


# ---------------------------------------------------------------- くねくね芋虫
class Joint:
    """節の寸法。R = 節の半径。節は床（z = 0）にのり、うしろの穴に、次の節の玉が入る"""
    def __init__(self, R):
        self.R, self.half = R, 0.75 * R
        self.gap = 0.10 * R + 1.0                    # 節と節の間
        self.pitch = 2 * self.half + self.gap
        self.z = 0.85 * R                            # 節の中心の高さ
        self.knob = 0.45 * R                         # 玉（そろばん玉の形）の、いちばん太い所の半径
        self.foot = 0.15 * R                         # 玉の、上と下の半径
        self.mid = self.knob - self.foot             # いちばん太い所の高さ。45度なので、支えがいらない
        self.neck = 0.16 * R                         # 首の幅の半分
        self.high = 1.25 * self.mid                  # 首の高さ
        self.x = -0.20 * R                           # 節の中心から見た、玉の中心

    def slot(self, far):
        """玉の中心から far の所での、溝の幅の半分。首が SWING 度だけ振れる"""
        a = math.radians(SWING)
        return self.neck / math.cos(a) + far * math.tan(a) + GAP

    def holds(self):
        """玉が、溝から抜けない分（mm）。抜ける向きで、いちばん細い所（溝の角）とくらべる"""
        q = math.sqrt(max((self.knob + GAP) ** 2 - self.slot(0.8 * self.knob) ** 2, 0))
        return self.knob - self.slot(q)


def barrel(R, half):
    """たるの形。軸は x、中心は原点"""
    shape = Lathe.turned([("line", (0, -half)), ("line", (0.5 * R, -half)), ("arc", (R, 0), (0.5 * R, half)), ("line", (0, half))])
    shape.rotate(vec(0, 0, 0), vec(0, 1, 0), 90)
    return shape


def bead(j, grow=0.0):
    """そろばん玉。grow だけ太らせると、入る穴の形になる（下は床までつきぬける）"""
    g = grow * math.sqrt(2)                          # 45度の面を、まっすぐ grow だけ外へ出す
    path = [(0, 0), (j.foot + g, 0), (j.knob + g, j.mid), (j.foot + g, 2 * j.mid), (0, 2 * j.mid)]
    if grow:
        path = [(0, -2), (j.foot + g, -2)] + path[1:4] + [(j.foot, 2 * j.mid + grow), (0, 2 * j.mid + grow)]
    return Lathe.turned([("line", p) for p in path])


def segment(j, first, last):
    """1つの節。first は頭（前へ伸びる玉を足す）、last はしっぽ（うしろの穴がない）。節の中心が x = 0"""
    R = j.R
    shape = barrel(R, j.half)
    shape.translate(vec(0, 0, j.z))
    if first:
        shape = Kit.join(shape, [Part.makeSphere(1.06 * R, vec(0.45 * R, 0, 0.94 * R))])
    shape = Kit.carve(shape, [under(8 * R)])
    if not first:                                    # 前の節の穴に入る首と玉
        at = j.pitch + j.x
        bar = Part.makeBox(at - 0.38 * R, 2 * j.neck, j.high, vec(0.38 * R, -j.neck, 0))
        knob = bead(j)
        knob.translate(vec(at, 0, 0))
        shape = Kit.join(shape, [bar, knob])
    if not last:
        hole = bead(j, GAP)
        hole.translate(vec(j.x, 0, 0))
        far = j.half + 0.3 * R
        fan = Kit.plate([(j.x, j.slot(0)), (j.x - far, j.slot(far)), (j.x - far, -j.slot(far)), (j.x, -j.slot(0))], j.high + GAP + 2, -2)
        shape = Kit.carve(shape, [Kit.join(hole, [fan])])
    return shape


def wiggle(v, step=None):
    n = v["n"]
    j = joint(v)
    out = []
    one = None
    for i in range(n):
        if i in (0, n - 1):
            shape = segment(j, i == 0, i == n - 1)
        else:
            one = one or segment(j, False, False)
            shape = one.copy()
        shape.translate(vec(-i * j.pitch, 0, 0))
        color = RAIN[i % len(RAIN)] if v["color"] == RAINBOW else COLORS[v["color"]]
        out.append((f"Caterpillar_Link{i + 1}", t(f"節 {i + 1}", f"Segment {i + 1}"), shape, color))
        if step:
            step(90 * (i + 1) / n)
    head = Spot(vec(0.45 * j.R, 0, 0.94 * j.R), 1.06 * j.R, vec(1, 0, 0), True)
    return out + [(a, b, Part.makeCompound(c), d) for a, b, c, d in face(head, MOVING, v["feelers"])]


def joint(v):
    """長さに合う節の大きさ"""
    n = v["n"]
    R = (v["size"] - (n - 1) * 1.0) / (1.5 * n + 0.10 * (n - 1) + 0.76)
    return Joint(max(R, 1.0))


def build(v, step=None):
    return wiggle(v, step) if v["kind"] == MOVING else still(v)


class CaterpillarDialog(Kit.KitDialog):
    PICTURE = (440, 300)

    def __init__(self, parent=None):
        super(CaterpillarDialog, self).__init__(t("芋虫作成", "Caterpillar"), parent)
        self.combo_kind = self.combo(t("種類:", "Type:"), kind_names())
        self.combo_pose = self.combo(t("ポーズ:", "Pose:"), [t("まっすぐ", "Straight"), t("くねくね", "Wavy"), t("まるく曲がる", "Curled"), t("頭を上げる", "Head up")], WAVY)
        self.spin_size = self.spin(t("体の長さ:", "Body length:"), 100, 30, 400, 5)
        self.spin_n = self.whole(t("節の数（頭も数える）:", "Segments (with the head):"), 10, 6, 20)
        self.combo_color = self.combo(t("色:", "Color:"), [t("緑", "Green"), t("黄緑", "Yellow-green"), t("黄色", "Yellow"), t("水色", "Light blue"), t("ピンク", "Pink"), t("虹色（節ごと）", "Rainbow (by segment)")])
        self.chk_legs = self.check(t("足を付ける", "Add legs"), True)
        self.chk_feelers = self.check(t("触角・つのを付ける", "Add antennae or horns"), True)
        self.chk_leaf = self.check(t("葉っぱに乗せる", "Put it on a leaf"), False)
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        """くねくね芋虫は、つなぎ目に大きさが要る"""
        if self.combo_kind.currentIndex() == MOVING and self.spin_size.value() < 180:
            self.spin_size.setValue(180)

    def values(self):
        kind = self.combo_kind.currentIndex()
        return {"kind": kind, "pose": self.combo_pose.currentIndex(), "size": self.spin_size.value(), "n": self.spin_n.value(), "color": self.combo_color.currentIndex(),
                "legs": self.chk_legs.isChecked(), "feelers": self.chk_feelers.isChecked(), "leaf": self.chk_leaf.isChecked() and kind != MOVING}

    def status(self):
        v = self.values()
        kind = v["kind"]
        self.combo_pose.setEnabled(kind not in (INCH, MOVING))
        self.spin_n.setEnabled(kind != INCH)
        self.chk_legs.setEnabled(kind != MOVING)
        self.chk_leaf.setEnabled(kind != MOVING)
        notes, good = [], True
        if kind == MOVING:
            j = joint(v)
            lines = ["<b>" + t(f"長さ {v['size']:g} mm、太さ {2 * j.R:.0f} mm、{v['n']} 節", f"{v['size']:g} mm long, {2 * j.R:.0f} mm wide, {v['n']} segments") + "</b>",
                     t(f"つないだまま印刷します。1節が左右に約 {SWING:.0f}度、全体で約 {SWING * (v['n'] - 1):.0f}度 曲がります。", f"Prints already linked. Each segment swings about {SWING:.0f} degrees, {SWING * (v['n'] - 1):.0f} in total."),
                     t("支え（サポート）は付けないで印刷し、冷めてから、1節ずつ軽く曲げてはがします。", "Print without supports. When cool, gently flex each joint to free it.")]
            if j.holds() < 0.5 or j.R < 7:
                notes.append(t("節が小さすぎて、つなぎ目がくっつくか、抜けます。長くするか、節の数を減らしてください（太さ 14 mm 以上）。", "The joints are too small and would fuse or pull apart. Make it longer or use fewer segments (14 mm wide or more)."))
                good = False
            notes.append(t("強く引くと、つなぎ目が外れて、小さな部品になります。3歳未満の子には渡さないでください。", "A hard pull can break a joint into small parts. Not for children under 3."))
            return lines, notes, good
        spots = lie(kind, v["pose"], v["n"], v["size"])
        r = max(s.r for s in spots)
        lines = ["<b>" + t(f"体の長さ {v['size']:g} mm、太さ 約 {2 * r:.0f} mm、{len(spots)} 節", f"{v['size']:g} mm along the body, about {2 * r:.0f} mm wide, {len(spots)} segments") + "</b>",
                 {PLAIN: t("節の数を減らすと太く、増やすと細くなります。", "Fewer segments make it fatter, more make it slimmer."), SWALLOW: t("胸の目玉もようと、おどろくと出すオレンジ色のつの（臭角）が付きます。", "With eyespots on the thorax and the orange horns it shows when alarmed."),
                  INCH: t("まん中の節に足がないので、背中を丸めて進みます。", "It has no legs in the middle, so it walks by looping its back."), HAIRY: t("毛は細いので、印刷は 120 mm 以上の長さがおすすめです。", "The hairs are thin. 120 mm or longer is recommended for printing.")}[kind]]
        notes.append(t("目や足は、色分けのために別の物で、体と重なっています。印刷するときは、全部を選んで、1つの部品として書き出してください。", "Eyes and legs are separate for coloring and overlap the body. Select everything and export it as one part for printing."))
        if kind == INCH or v["pose"] == RAISED:
            notes.append(t("浮いている所があるので、印刷には支え（サポート）が要ります。", "Raised parts need supports when printing."))
        if r < 4:
            notes.append(t("細かい所がつぶれます。もう少し大きくしてください。", "Small details will be lost. Make it larger."))
        return lines, notes, good

    def paint(self, painter, width, height):
        v = self.values()
        tone = [tuple(int(255 * c) for c in x) for x in (RAIN if v["color"] == RAINBOW else [COLORS[v["color"]]])]
        dark, white = (34, 34, 40), (250, 250, 245)
        if v["kind"] == MOVING:                      # 上から見た図
            j = joint(v)
            R, n = j.R, v["n"]
            place, _k = Kit.fit([(-(n - 1) * j.pitch - j.half, -R), (1.55 * R, R)], width, height)
            for i in range(n - 1, -1, -1):
                x = -i * j.pitch
                if i:
                    Kit.polygon(painter, place, Kit.box(x + j.half - 1, -j.neck, x + j.pitch - j.half + 1, j.neck), tone[i % len(tone)])
                side = [(j.half * math.sin(a), R * (0.5 + 0.5 * math.cos(a))) for a in (math.pi * (k / 10 - 0.5) for k in range(11))]
                Kit.polygon(painter, place, [(x + p, q) for p, q in side] + [(x + p, -q) for p, q in side[::-1]], tone[i % len(tone)])
                if i < n - 1:
                    Kit.polygon(painter, place, Kit.circle(x + j.x, 0, j.knob, 24), None, (120, 120, 120))
            Kit.polygon(painter, place, Kit.circle(0.45 * R, 0, 1.06 * R), tone[0])
            for s in (-1, 1):
                Kit.polygon(painter, place, Kit.circle(1.15 * R, s * 0.5 * R, 0.3 * R), white)
                Kit.polygon(painter, place, Kit.circle(1.28 * R, s * 0.5 * R, 0.16 * R), dark)
            return
        spots = lie(v["kind"], v["pose"], v["n"], v["size"])
        above = v["kind"] != INCH and v["pose"] in (WAVY, CURLED)                            # くねくねは上から、ほかは横から見た図

        def flat(p):
            return (p.x, p.y) if above else (p.x, p.z)
        r = max(s.r for s in spots)
        points = [(flat(s.at)[0] + a * s.r * 1.5, flat(s.at)[1] + b * s.r * 1.5) for s in spots for a in (-1, 1) for b in (-1, 1)]
        place, _k = Kit.fit(points, width, height)
        if v["leaf"]:
            xs = [p[0] for p in points]
            if above:
                mid = sum(p[1] for p in points) / len(points)
                half = (max(p[1] for p in points) - min(p[1] for p in points)) / 2
                Kit.polygon(painter, place, [((min(xs) + max(xs)) / 2 + (max(xs) - min(xs)) / 2 * math.cos(a), mid + half * math.sin(a)) for a in (math.pi * k / 30 for k in range(60))], (150, 196, 130))
            else:
                Kit.polygon(painter, place, Kit.box(min(xs), -3, max(xs), 0), (110, 160, 90))
        for i in range(len(spots) - 1, -1, -1):
            s = spots[i]
            x, y = flat(s.at)
            if v["legs"] and not above and (1 <= i <= 3 or i == len(spots) - 1 or (i >= 6 and i < len(spots) - 2 and v["kind"] != INCH) or (v["kind"] == INCH and i >= len(spots) - 2)):
                a, b = flat(s.at - s.u * (0.5 * s.r)), flat(s.at - s.u * ((1.15 if not s.ground else FLOOR) * s.r))
                Kit.polygon(painter, place, Kit.band([a, b], 0.4 * s.r), tuple(int(255 * c) for c in LEG))
            if v["kind"] == HAIRY and i:
                for turn in (-78, -39, 0, 39, 78):
                    c = math.radians(turn)
                    way = s.u * math.cos(c) + (s.l if above else s.f) * math.sin(c)
                    Kit.polyline(painter, place, [flat(s.at), flat(s.at + way * (1.6 * s.r))], (110, 80, 55), 2)
            Kit.polygon(painter, place, Kit.circle(x, y, s.r), tone[i % len(tone)])
            if v["kind"] == SWALLOW and i == 2:
                for side in ((-1, 1) if above else (-1,)):
                    q = flat(s.on(side * 62, 34, 0.8))
                    Kit.polygon(painter, place, Kit.circle(q[0], q[1], 0.28 * s.r), dark)
                    Kit.polygon(painter, place, Kit.circle(q[0], q[1], 0.1 * s.r), white)
        head = spots[0]
        for side in ((-1, 1) if above else (-1,)):
            if v["feelers"]:
                base = spots[1] if v["kind"] == SWALLOW else head
                a, b = flat(base.on(side * 50, 58, 0.9)), flat(base.on(side * 50, 62, 1.75))
                Kit.polygon(painter, place, Kit.band([a, b], 0.13 * base.r), (240, 140, 40) if v["kind"] == SWALLOW else dark)
            big = 0.2 if v["kind"] == SWALLOW else 0.3
            q = flat(head.on(side * 34, 20, 0.84))
            Kit.polygon(painter, place, Kit.circle(q[0], q[1], big * head.r), dark if big < 0.25 else white)
            if big > 0.25:
                q = flat(head.on(side * 30, 18, 1.0))
                Kit.polygon(painter, place, Kit.circle(q[0], q[1], 0.17 * head.r), dark)


class Tool_MakeCaterpillar:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "caterpillar.png"), "MenuText": "芋虫作成",
                "ToolTip": "いもむし・アゲハの幼虫・しゃくとり虫・毛虫と、印刷したまま節が動く、くねくね芋虫を作ります。ポーズ・長さ・節の数・色を選べ、葉っぱにも乗せられます"}

    def Activated(self):
        dlg = CaterpillarDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("芋虫作成", "Caterpillar"), "Caterpillar", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeCaterpillar", Tool_MakeCaterpillar())

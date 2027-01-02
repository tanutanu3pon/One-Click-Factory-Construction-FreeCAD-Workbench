# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakePipeClamp.py
"""配管止め（管を支える金物）。管は x の向き、取り付ける面が z = 0"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PipeKit as Pipe
import Core.PipeTable as Table
from Core.MakeKit import t, vec

UBOLT, UBAND, SADDLE, HALF, WALL, HANG, BLOCK = range(7)
KINDS = (0, 4, 6, 8, 10)                             # 管の種類（PipeTable の番号）。外径だけを使うので、代表だけ
# 鋼管用 U ボルトの、ねじの間隔 P・内側の上から先までの長さ L（M10 と M12 の品の例）
U_TABLE = {15: (34, 46), 20: (40, 51), 25: (46, 59), 32: (56, 68), 40: (62, 74), 50: (74, 85), 65: (88, 107), 80: (101, 117), 100: (126, 145), 125: (154, 175), 150: (182, 200), 200: (232, 252)}
ZINC, RUBBER, GREY, BASE = (0.80, 0.80, 0.74), (0.20, 0.20, 0.22), (0.70, 0.71, 0.70), (0.52, 0.56, 0.60)


def kind_names():
    return [t("Uボルト", "U-bolt"), t("Uバンド（平らな帯）", "U-band (flat strap)"), t("サドルバンド（両側で止める）", "Saddle (two holes)"), t("片サドル（片側で止める）", "One-hole saddle"),
            t("立てバンド（壁から足を出す・立て管用）", "Wall bracket band (for risers)"), t("つりバンド（天井からつる）", "Hanger band (from the ceiling)"), t("置き台（屋上などの横引き管）", "Pipe support block (roof runs)")]


def usual(kind, od):
    """外径から、よくある寸法: 帯の幅・厚さ・ボルト"""
    step = 0 if od < 62 else 1 if od < 120 else 2 if od < 230 else 3
    bolt = (10, 10, 12, 16)[step] if kind in (UBOLT, UBAND) else (8, 8, 10, 12)[step]
    return (25, 32, 40, 50)[step], (2.3, 3.2, 4.5, 6.0)[step], bolt


def plan(v):
    p = dict(v)
    p["R"] = v["od"] / 2 + v["pad"]                  # 帯の内側の半径
    p["out"] = p["R"] + v["thick"]
    d = v["bolt"]
    p["ear"] = 2.6 * d + 4                           # 足や耳の長さ
    k = v["kind"]
    if k == UBOLT:
        table = U_TABLE.get(v["dn"]) if v["steel"] and v["pad"] == 0 and d == (10 if v["dn"] <= 100 else 12) else None
        p["half"] = table[0] / 2 if table else p["R"] + d / 2 + 0.8 + 0.006 * v["od"]                             # 中心から、棒の中心まで
        p["leg"] = (table[1] if table else v["od"] + 23 + 0.055 * v["od"] + (d - 10) * 1.5) - v["od"]             # 面から下へ出る長さ
        p["leg"] = max(p["leg"], v["base"] + 2.2 * d)
        p["table"] = bool(table)
    p["z"] = {WALL: v["far"], HANG: -v["far"], BLOCK: v["tall"] + v["od"] / 2 + v["pad"]}.get(k, v["od"] / 2 + v["pad"])                                   # 管の中心の高さ
    return p


def sheet(path, wide):
    """横から見た輪郭 [(y, z) の線や弧] を、管の向き（x）へ wide だけ厚くした帯。まん中が x = 0"""
    shape = Kit.make_face(path).extrude(vec(0, 0, wide))
    shape.translate(vec(0, 0, -wide / 2))
    shape.rotate(vec(0, 0, 0), vec(1, 1, 1), 120)    # (横, 縦, 厚み) → (y, z, x)
    return shape


def hoop(r0, r1, a0, a1, z):
    """角度 a0 から a1（度）までの、輪の一部の輪郭。r0・r1 = 内と外の半径"""
    def _at(r, a):
        return r * math.cos(math.radians(a)), z + r * math.sin(math.radians(a))
    m = (a0 + a1) / 2
    return [("line", _at(r0, a0)), ("arc", _at(r0, m), _at(r0, a1)), ("line", _at(r1, a1)), ("arc", _at(r1, m), _at(r1, a0))]


def drill(d, y, z0, z1):
    return Part.makeCylinder(d / 2, z1 - z0, vec(0, y, z0))


def hexa(d, y, z, high=None):
    """六角ナット（穴あき）"""
    r = (1.5 * d + 1) / math.sqrt(3)
    high = high or 0.8 * d
    nut = Kit.plate([(r * math.cos(math.pi * i / 3), r * math.sin(math.pi * i / 3)) for i in range(6)], high)
    return nut.cut(Part.makeCylinder(d / 2, high + 2, vec(0, 0, -1))).translated(vec(0, y, z))


def through(d, x0, x1, y=None, z=0.0):
    """ボルトとナット。y が None なら、y の向きに x0 から x1 まで（つりバンド用）。数なら、z の向き（立てバンド用）"""
    r = (1.5 * d + 1) / math.sqrt(3)
    six = [(r * math.cos(math.pi * i / 3), r * math.sin(math.pi * i / 3)) for i in range(6)]
    one = Kit.join(Kit.plate(six, 0.65 * d, x0 - 0.65 * d), [Part.makeCylinder(d / 2, x1 - x0 + 1.3 * d, vec(0, 0, x0 - 0.3 * d))])
    two = Kit.plate(six, 0.8 * d, x1).cut(Part.makeCylinder(d / 2 + 0.05, 0.8 * d + 2, vec(0, 0, x1 - 1)))
    both = Part.makeCompound([one, two])
    if y is None:
        both.rotate(vec(0, 0, 0), vec(1, 0, 0), 90)  # z → -y
        both.translate(vec(0, 0, z))
    else:
        both.translate(vec(0, y, 0))
    return both


def clamp(p):
    """金物1組: [(名前, 表示名, 形, 色), ...]"""
    k, R, T, W, d, z = p["kind"], p["R"], p["thick"], p["wide"], p["bolt"], p["z"]
    Q, e = R + T, p["ear"]
    name = kind_names()[k].split("（")[0].split(" (")[0]
    out = []

    def _add(part, label, shape, color=ZINC):
        out.append((part, label, shape, color))
    nuts = t("ナット", "Nuts")
    if k == UBOLT:
        h, low = p["half"], -p["leg"]
        ring = Part.Face(Part.Wire([Part.makeCircle(d / 2, vec(0, h, z), vec(0, 0, 1))]))
        top = ring.revolve(vec(0, 0, z), vec(1, 0, 0), 180)
        if top.Volume < 0:
            top.reverse()
        _add("PipeClamp_Body", name, Kit.join(top, [Part.makeCylinder(d / 2, z - low, vec(0, s * h, low)) for s in (-1, 1)]))
        under = -p["base"]
        _add("PipeClamp_Nuts", nuts, Part.makeCompound([hexa(d, s * h, under - 0.8 * d) for s in (-1, 1)] + ([hexa(d, s * h, 0) for s in (-1, 1)] if z - R * 0.2 > 0.8 * d else [])))
    elif k == UBAND:
        low = -p["base"] - 2.2 * d
        end = max(0.35 * z, 4.0)
        strap = sheet([("line", (-R, end)), ("line", (-R, z)), ("arc", (0, z + R), (R, z)), ("line", (R, end)), ("line", (Q, end)), ("line", (Q, z)), ("arc", (0, z + Q), (-Q, z)), ("line", (-Q, end))], W)
        h = Q + d / 2 - 0.4 * T                      # ねじの棒は、帯の外側に付ける
        _add("PipeClamp_Body", name, Kit.join(strap, [Part.makeCylinder(d / 2, end + min(0.5 * z, 2.5 * d) - low, vec(0, s * h, low)) for s in (-1, 1)]))
        _add("PipeClamp_Nuts", nuts, Part.makeCompound([hexa(d, s * h, -p["base"] - 0.8 * d) for s in (-1, 1)]))
    elif k in (SADDLE, HALF):
        F = Q + e
        right = [("line", (R, 0)), ("line", (F, 0)), ("line", (F, T)), ("line", (Q, T)), ("line", (Q, z))]
        if k == SADDLE:
            path = right + [("arc", (0, z + Q), (-Q, z)), ("line", (-Q, T)), ("line", (-F, T)), ("line", (-F, 0)), ("line", (-R, 0)), ("line", (-R, z)), ("arc", (0, z + R), (R, z))]
            holes = [drill(d + 1, s * (Q + e / 2), -1, T + 1) for s in (-1, 1)]
        else:                                        # 反対側は、管を包んで、半分より少し下で終わる
            a = math.radians(215)
            path = right + [("arc", (Q * math.cos(math.radians(107)), z + Q * math.sin(math.radians(107))), (Q * math.cos(a), z + Q * math.sin(a))), ("line", (R * math.cos(a), z + R * math.sin(a))), ("arc", (R * math.cos(math.radians(107)), z + R * math.sin(math.radians(107))), (R, z))]
            holes = [drill(d + 1, Q + e / 2, -1, T + 1)]
        _add("PipeClamp_Body", name, Kit.carve(sheet(path, W), holes))
    elif k in (WALL, BLOCK):
        g = 1.5                                      # 半分ずつの輪のすき間の半分
        b, c = math.degrees(math.asin(g / R)), math.degrees(math.asin((g + T) / Q))

        def _half(up):
            """輪の半分。両側に、ボルトの耳"""
            s = 1 if up else -1
            pts = [("line", (R * math.cos(math.radians(b)), z + s * g)), ("line", (Q + e, z + s * g)), ("line", (Q + e, z + s * (g + T))), ("line", (Q * math.cos(math.radians(c)), z + s * (g + T))), ("arc", (0, z + s * Q), (-Q * math.cos(math.radians(c)), z + s * (g + T))),
                   ("line", (-Q - e, z + s * (g + T))), ("line", (-Q - e, z + s * g)), ("line", (-R * math.cos(math.radians(b)), z + s * g)), ("arc", (0, z + s * R), (R * math.cos(math.radians(b)), z + s * g))]
            return Kit.carve(sheet(pts, W), [drill(d + 1, q * (Q + e / 2), z + s * g - 2 * T, z + s * g + 2 * T) for q in (-1, 1)])
        if k == WALL:
            _add("PipeClamp_Front", t("前の帯", "Front band"), _half(True))
            foot = z - Q + T / 2
            _add("PipeClamp_Body", t("うしろの帯と足", "Back band and leg"), Kit.join(_half(False), [Part.makeCylinder(0.6 * d, foot, vec(0, 0, 0))]))
            plate = Kit.carve(Kit.slab(-W / 2, -2.2 * W / 2, W, 2.2 * W, T, 3), [drill(d + 1, s * 0.8 * W, -1, T + 1) for s in (-1, 1)])
            _add("PipeClamp_Plate", t("壁の座", "Wall plate"), Kit.carve(plate, [Part.makeCylinder(0.6 * d, T + 2, vec(0, 0, -1))]))
            _add("PipeClamp_Nuts", t("ボルトとナット", "Bolts and nuts"), Part.makeCompound([through(d, z - g - T, z + g + T, s * (Q + e / 2)) for s in (-1, 1)]))
        else:
            H, wide = p["tall"] + 0.35 * p["od"], max(2 * Q + 2 * e + 10, 1.6 * p["od"])
            long_ = max(100.0, 3 * W)
            body = Part.makeLoft([Kit.rounded(0, 0, long_ * 1.25, wide * 1.2, 8), Kit.rounded(0, 0, long_, wide, 8, H)], True, True)
            cut = Part.makeCylinder(p["od"] / 2 + p["pad"], 2 * long_, vec(-long_, 0, z), vec(1, 0, 0))
            strap_path = [("line", (R, H)), ("line", (Q + e, H)), ("line", (Q + e, H + T)), ("line", (Q, H + T)), ("line", (Q, z)), ("arc", (0, z + Q), (-Q, z)), ("line", (-Q, H + T)), ("line", (-Q - e, H + T)), ("line", (-Q - e, H)), ("line", (-R, H)), ("line", (-R, z)), ("arc", (0, z + R), (R, z))]
            _add("PipeClamp_Block", t("台（コンクリートやゴム）", "Block (concrete or rubber)"), Kit.carve(body, [cut] + [drill(d, s * (Q + e / 2), H - 4 * d, H + 1) for s in (-1, 1)]), GREY)
            _add("PipeClamp_Body", t("押さえの帯", "Strap"), Kit.carve(sheet(strap_path, W), [drill(d + 1, s * (Q + e / 2), H - 1, H + T + 1) for s in (-1, 1)]))
    else:                                            # つりバンド。輪の上が開いて、2枚の耳で、つり板をはさむ
        g = 2.0
        a, b = math.sqrt(R * R - g * g), math.sqrt(Q * Q - (g + T) ** 2)
        top = z + Q + 2.4 * d
        path = [("line", (g, z + a)), ("line", (g, top)), ("line", (g + T, top)), ("line", (g + T, z + b)), ("arc", (0, z - Q), (-g - T, z + b)), ("line", (-g - T, top)), ("line", (-g, top)), ("line", (-g, z + a)), ("arc", (0, z - R), (g, z + a))]
        hole = Part.makeCylinder(d / 2 + 0.5, 6 * (g + T), vec(0, 3 * (g + T), z + Q + 1.2 * d), vec(0, -1, 0))
        _add("PipeClamp_Body", name, Kit.carve(sheet(path, W), [hole]))
        rod, tip = p["rod"], z + Q + 0.3 * d
        tab = Part.makeBox(W * 0.9, 2 * g - 0.2, top + 1.2 * d - tip, vec(-W * 0.45, -g + 0.1, tip))
        boss = Part.makeCylinder(0.95 * rod, 2.5 * rod, vec(0, 0, top + 0.7 * d))
        _add("PipeClamp_Hanger", t("つり板とタンバックル", "Tongue and turnbuckle"), Kit.carve(Kit.join(tab, [boss]), [hole, Part.makeCylinder(rod / 2, 3 * rod, vec(0, 0, top + 1.3 * d))]))
        _add("PipeClamp_Rod", t("つりボルト", "Hanger rod"), Part.makeCylinder(rod / 2, -top - 1.4 * d, vec(0, 0, top + 1.4 * d)), BASE)
        _add("PipeClamp_Nuts", t("ボルトとナット", "Bolts and nuts"), through(d, -g - T, g + T, None, z + Q + 1.2 * d))
    if p["pad"] > 0:
        pad = Part.makeCylinder(R, W, vec(-W / 2, 0, z), vec(1, 0, 0)).cut(Part.makeCylinder(p["od"] / 2, W + 2, vec(-W / 2 - 1, 0, z), vec(1, 0, 0)))
        _add("PipeClamp_Pad", t("防振ゴム", "Rubber lining"), pad, RUBBER)
    return out


def build(v, step=None):
    p = plan(v)
    rows = clamp(p)
    gap, n = p["pitch"], p["count"]
    out = [(a, b, s.translated(vec(i * gap, 0, 0)), c) for i in range(n) for a, b, s, c in rows]
    whole = (n - 1) * gap
    edge = max(1.2 * p["od"], 1.5 * p["wide"], 60.0)
    if p["pipe"]:
        tube = Part.makeCylinder(p["od"] / 2, whole + 2 * edge, vec(-edge, 0, p["z"]), vec(1, 0, 0))
        tube = tube.cut(Part.makeCylinder(p["od"] / 2 - p["wall"], whole + 2 * edge + 2, vec(-edge - 1, 0, p["z"]), vec(1, 0, 0)))
        out.append(("PipeClamp_Pipe", t("管", "Pipe"), tube, Pipe.color_of(p["pipe_kind"]), 45))
    if p["kind"] in (UBOLT, UBAND) and p["base"] > 0:
        h = p["half"] if p["kind"] == UBOLT else p["out"] + p["bolt"] / 2 - 0.4 * p["thick"]
        bar = Part.makeBox(4.5 * p["bolt"], 2 * h + 6 * p["bolt"], p["base"], vec(-2.25 * p["bolt"], -h - 3 * p["bolt"], -p["base"]))
        bar = Kit.carve(bar, [drill(p["bolt"] + 1.5, s * h, -p["base"] - 1, 1) for s in (-1, 1)])
        out += [("PipeClamp_Base", t("受けの鋼材", "Support steel"), bar.translated(vec(i * gap, 0, 0)), BASE) for i in range(n)]
    if p["riser"]:                                   # 立て管: 管を縦（z）、壁を y の面にする
        for row in out:
            row[2].rotate(vec(0, 0, 0), vec(1, 1, 1), 240)
    return Pipe.finish(out, p["scale"])


def cut_length(p):
    """帯の板を切る長さ（厚さのまん中で測る）。1枚ずつの一覧"""
    r, e, z = p["R"] + p["thick"] / 2, p["ear"], p["z"]
    return {UBOLT: [math.pi * p.get("half", 0) + 2 * (z + p.get("leg", 0))], UBAND: [math.pi * r + 2 * (z - max(0.35 * z, 4.0))], SADDLE: [math.pi * r + 2 * z + 2 * e], HALF: [math.radians(215) * r + z + e],
            WALL: [math.pi * r + 2 * e] * 2, HANG: [2 * math.pi * r + 2 * 2.4 * p["bolt"]], BLOCK: [math.pi * r + 2 * (p["od"] * 0.15 + p["pad"]) + 2 * e]}[p["kind"]]


class ClampDialog(Kit.KitDialog):
    PICTURE = (400, 380)

    def __init__(self, parent=None):
        super(ClampDialog, self).__init__(t("配管止めを作る", "Pipe Supports"), parent)
        self.page(t("種類と管", "Type and pipe"))
        self.combo_kind = self.combo(t("種類:", "Type:"), kind_names())
        self.combo_pipe = self.combo(t("管の種類:", "Pipe type:"), [t("鋼管", "Steel pipe"), t("ステンレス鋼管", "Stainless pipe"), t("ダクタイル鋳鉄管", "Ductile iron pipe"), t("塩ビ管", "PVC pipe"), t("水道配水用ポリエチレン管", "Water supply PE pipe (HPPE)")])
        self.combo_dn = self.combo(t("呼び径:", "Nominal size:"), ["50A"])
        self.spin_od = self.spin(t("管の外径:", "Pipe outer diameter:"), 60.5, 8, 1100, 1, decimals=1)
        self.spin_count = self.whole(t("個数:", "Quantity:"), 1, 1, 50)
        self.spin_pitch = self.spin(t("支える間隔:", "Support spacing:"), 1500, 50, 10000, 100)
        self.chk_pipe = self.check(t("管も作る（すき通る）", "Also make the pipe (see-through)"), True)
        self.chk_riser = self.check(t("立て管にする（管を縦に向ける）", "Vertical pipe (riser)"))
        self.combo_scale = self.combo(t("図面の単位:", "Drawing unit:"), [t("1 = 1 mm", "1 = 1 mm"), t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        self.page(t("金物の寸法", "Hardware sizes"))
        self.spin_wide = self.spin(t("帯の幅:", "Strap width:"), 25, 10, 200, 1)
        self.spin_thick = self.spin(t("帯の厚さ:", "Strap thickness:"), 2.3, 1, 20, 0.5, decimals=1)
        self.spin_bolt = self.whole(t("ボルトの太さ:", "Bolt size:"), 10, 6, 30, " mm")
        self.spin_pad = self.spin(t("防振ゴムの厚さ（0 = なし）:", "Rubber lining (0 = none):"), 0, 0, 20, 1)
        self.spin_base = self.spin(t("受けの鋼材の厚さ（0 = なし）:", "Support steel thickness (0 = none):"), 6, 0, 50, 1)
        self.spin_far = self.spin(t("壁・天井から管の中心まで:", "Wall or ceiling to the pipe center:"), 120, 30, 3000, 10)
        self.spin_tall = self.spin(t("置き台: 下から管の底まで:", "Block: bottom to the pipe invert:"), 80, 20, 1000, 10)
        self.combo_pipe.currentIndexChanged.connect(self.pick_pipe)
        self.combo_dn.currentIndexChanged.connect(self.pick_dn)
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.pick_pipe()
        self.start()

    def pipe_kind(self):
        return KINDS[max(self.combo_pipe.currentIndex(), 0)]

    def dn(self):
        rows = Table.sizes(self.pipe_kind())
        return rows[min(max(self.combo_dn.currentIndex(), 0), len(rows) - 1)]

    def pick_pipe(self, *_args):
        rows, want = Table.sizes(self.pipe_kind()), getattr(self, "last", 50)
        self.combo_dn.blockSignals(True)
        self.combo_dn.clear()
        self.combo_dn.addItems([Pipe.unit(d, self.pipe_kind()) for d in rows])
        self.combo_dn.setCurrentIndex(min(range(len(rows)), key=lambda i: abs(rows[i] - want)))
        self.combo_dn.blockSignals(False)
        self.pick_dn()

    def pick_dn(self, *_args):
        self.last = self.dn()
        was, self._ready = self._ready, False
        self.spin_od.setValue(Table.pipe(self.pipe_kind(), self.last)[0])
        self.fill()
        self._ready = was
        self.refresh()

    def pick_kind(self, *_args):
        was, self._ready = self._ready, False
        self.chk_riser.setChecked(self.combo_kind.currentIndex() == WALL)
        self.fill()
        self._ready = was
        self.refresh()

    def fill(self):
        od, kind = self.spin_od.value(), self.combo_kind.currentIndex()
        for box, x in zip((self.spin_wide, self.spin_thick, self.spin_bolt), usual(kind, od)):
            box.setValue(x)
        self.spin_far.setValue(max(round(od / 2 + (70 if kind == WALL else 250), -1), 60))

    def values(self):
        kind = self.combo_kind.currentIndex()
        return {"kind": kind, "pipe_kind": self.pipe_kind(), "steel": self.combo_pipe.currentIndex() < 2, "dn": self.dn(), "od": self.spin_od.value(), "wall": min(Table.pipe(self.pipe_kind(), self.dn())[1], self.spin_od.value() * 0.3),
                "count": self.spin_count.value(), "pitch": self.spin_pitch.value(), "pipe": self.chk_pipe.isChecked(), "riser": self.chk_riser.isChecked() and kind not in (HANG, BLOCK), "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0,
                "wide": self.spin_wide.value(), "thick": self.spin_thick.value(), "bolt": self.spin_bolt.value(), "rod": 10 if self.spin_od.value() < 120 else 12 if self.spin_od.value() < 230 else 16, "pad": self.spin_pad.value(), "base": self.spin_base.value() if kind in (UBOLT, UBAND) else 0.0,
                "far": self.spin_far.value(), "tall": self.spin_tall.value()}

    def status(self):
        v = self.values()
        p = plan(v)
        k = v["kind"]
        self.spin_wide.setEnabled(k != UBOLT)
        self.spin_thick.setEnabled(k != UBOLT)
        self.spin_base.setEnabled(k in (UBOLT, UBAND))
        self.spin_far.setEnabled(k in (WALL, HANG))
        self.spin_tall.setEnabled(k == BLOCK)
        self.chk_riser.setEnabled(k not in (HANG, BLOCK))
        good, notes = True, []
        need = p["out"] + 2.4 * v["bolt"] + (25 if k == WALL else 5 * v["rod"] + 20)
        if k in (WALL, HANG) and v["far"] < need:
            notes.append(t(f"壁・天井に近すぎます。{need:.0f} mm 以上 はなしてください。", f"Too close to the wall or ceiling. Use {need:.0f} mm or more."))
            good = False
        if v["od"] < 3 * v["thick"] or k in (WALL, BLOCK, HANG) and p["R"] < 4 + v["thick"]:
            notes.append(t("帯が厚すぎます。", "The strap is too thick."))
            good = False
        if v["count"] > 1 and v["pitch"] < max(4.5 * v["bolt"], 1.3 * v["wide"], 3.9 * v["wide"] if k == BLOCK else 0, 130 if k == BLOCK else 0):
            notes.append(t("間隔がせますぎます。", "The spacing is too small."))
            good = False
        lines = ["<b>" + t(f"管の外径 {v['od']:g} mm、{v['count']} 個", f"Pipe {v['od']:g} mm outside, {v['count']} pcs") + "</b>"]
        cuts = cut_length(p)
        if k == UBOLT:
            lines.append(t(f"M{v['bolt']}、棒の間隔 {2 * p['half']:.0f} mm、受けの面から下へ {p['leg']:.0f} mm、まっすぐな棒の長さ 約 {cuts[0]:.0f} mm", f"M{v['bolt']}, legs {2 * p['half']:.0f} mm apart, {p['leg']:.0f} mm below the support, straight bar about {cuts[0]:.0f} mm"))
            if not p["table"]:
                notes.append(t("この組み合わせの寸法は、計算で出しためやすです。", "Sizes for this combination are calculated estimates."))
        else:
            lines.append(t(f"帯の板 {v['wide']:g} × {v['thick']:g} mm、切る長さ 約 {cuts[0]:.0f} mm" + (f" が {len(cuts)} 枚" if len(cuts) > 1 else ""), f"Strap {v['wide']:g} x {v['thick']:g} mm, cut about {cuts[0]:.0f} mm" + (f", {len(cuts)} pieces" if len(cuts) > 1 else "")))
        if k in (UBOLT, UBAND):
            notes.append(t("Uボルト・Uバンドは、振れ止めの金物です。管の重さは、下の鋼材で受けてください。", "U-bolts and U-bands stop sway. Let the steel below carry the pipe's weight."))
        notes.append(t("寸法は、よくある品のめやすです。支える間隔と耐荷重は、工事の仕様書とメーカーの表に従ってください。強さは計算していません。", "Sizes are typical guides. Follow the project specification and maker's tables for spacing and load. Strength is not calculated."))
        return lines, notes, good

    def paint(self, painter, width, height):
        p = plan(self.values())
        k, R, Q, T, e, z, d, od = p["kind"], p["R"], p["out"], p["thick"], p["ear"], p["z"], p["bolt"], p["od"] / 2
        zinc, steel, dark = (214, 212, 190), (150, 160, 172), (60, 60, 66)
        side = Q + e + 6
        low, high = {HANG: (z - Q - 8, 6), UBOLT: (-p.get("leg", 0), z + Q + d), UBAND: (-p["base"] - 2.5 * d, z + Q + 5)}.get(k, (-8, z + Q + 8))
        place, kk = Kit.fit([(-side, low), (side, high)], width, height, 16)

        def _arc(r, a0, a1, n=40):
            return [(r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), z + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]
        if k in (UBOLT, UBAND):
            if p["base"]:
                Kit.polygon(painter, place, Kit.box(-side, -p["base"], side, 0), steel)
        elif k != BLOCK:
            Kit.polygon(painter, place, Kit.box(-side * 2, 0, side * 2, 40) if k == HANG else Kit.box(-side * 2, -40, side * 2, 0), (222, 222, 218), None)
        if k == UBOLT:
            h = p["half"]
            Kit.polygon(painter, place, [(h + d / 2, -p["leg"]), (h - d / 2, -p["leg"])] + _arc(h - d / 2, 0, 180) + [(-h + d / 2, -p["leg"]), (-h - d / 2, -p["leg"])] + _arc(h + d / 2, 180, 0), zinc)
            for s in (-1, 1):
                Kit.polygon(painter, place, Kit.box(s * h - 0.85 * d, -p["base"] - 0.8 * d, s * h + 0.85 * d, -p["base"]), steel)
        elif k == UBAND:
            h, end = Q + d / 2 - 0.4 * T, max(0.35 * z, 4.0)
            for s in (-1, 1):
                Kit.polygon(painter, place, Kit.box(s * h - d / 2, -p["base"] - 2.2 * d, s * h + d / 2, end + min(0.5 * z, 2.5 * d)), steel)
                Kit.polygon(painter, place, Kit.box(s * h - 0.85 * d, -p["base"] - 0.8 * d, s * h + 0.85 * d, -p["base"]), steel)
            Kit.polygon(painter, place, [(R, end)] + _arc(R, 0, 180) + [(-R, end), (-Q, end)] + _arc(Q, 180, 0) + [(Q, end)], zinc)
        elif k in (SADDLE, HALF):
            stop = 180 if k == SADDLE else 215
            left = [(-R, 0), (-Q - e, 0), (-Q - e, T), (-Q, T)] if k == SADDLE else []
            Kit.polygon(painter, place, [(Q, T), (Q + e, T), (Q + e, 0), (R, 0)] + _arc(R, 0, stop) + left + _arc(Q, stop, 0), zinc)
        elif k in (WALL, BLOCK):
            if k == BLOCK:
                H, wide = p["tall"] + 0.35 * p["od"], max(2 * Q + 2 * e + 10, 1.6 * p["od"])
                Kit.polygon(painter, place, [(-wide * 0.6, 0), (wide * 0.6, 0), (wide / 2, H), (-wide / 2, H)], (200, 200, 196))
                Kit.polygon(painter, place, [(R, H)] + _arc(R, 0, 180) + [(-R, H), (-Q - e, H), (-Q - e, H + T), (-Q, H + T)] + _arc(Q, 180, 0) + [(Q, H + T), (Q + e, H + T), (Q + e, H)], zinc)
            else:
                Kit.polygon(painter, place, Kit.box(-0.6 * d, 0, 0.6 * d, z - Q + T / 2), steel)
                Kit.polygon(painter, place, Kit.box(-1.1 * p["wide"], 0, 1.1 * p["wide"], T), steel)
                for s in (-1, 1):
                    Kit.polygon(painter, place, Kit.box(s * (Q + e / 2) - d / 2, z - T - 1.3 * d, s * (Q + e / 2) + d / 2, z + T + 1.3 * d), steel)
                    Kit.polygon(painter, place, [(Q + e, z + s * 1.5)] + _arc(R, s, s * 179) + [(-Q - e, z + s * 1.5), (-Q - e, z + s * (1.5 + T)), (-Q, z + s * (1.5 + T))] + _arc(Q, s * 176, s * 4) + [(Q + e, z + s * (1.5 + T))], zinc)
        else:
            top = z + Q + 2.4 * d
            Kit.polygon(painter, place, Kit.box(-p["rod"] / 2, top, p["rod"] / 2, 0), steel)
            Kit.polygon(painter, place, Kit.box(-0.95 * p["rod"], top + 0.7 * d, 0.95 * p["rod"], top + 0.7 * d + 2.5 * p["rod"]), zinc)
            Kit.polygon(painter, place, [(2, top)] + _arc(R, 87, -267) + [(-2, top), (-2 - T, top)] + _arc(Q, -267, 87) + [(2 + T, top)], zinc)
            Kit.polygon(painter, place, Kit.box(-2 - T - d, z + Q + 0.7 * d, 2 + T + d, z + Q + 1.7 * d), steel)
        if p["pad"]:
            Kit.polygon(painter, place, Kit.circle(0, z, od + p["pad"], 48), dark)
        Kit.polygon(painter, place, Kit.circle(0, z, od, 48), Pipe.tone(p["pipe_kind"]))
        Kit.polygon(painter, place, Kit.circle(0, z, od - p["wall"], 48), (255, 255, 255))
        Kit.words(painter, place, kk, 0, z, p["od"] * 0.75, p["od"] * 0.22, f"φ{p['od']:g}")


class Tool_MakePipeClamp:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "pipe_clamp.png"), "MenuText": "配管止めを作る",
                "ToolTip": "管を壁・天井・鋼材・屋上に止める金物を作ります。Uボルト・Uバンド・サドルバンド・片サドル・立てバンド・つりバンド・置き台の7種類で、管の種類と呼び径を選ぶと寸法が入ります"}

    def Activated(self):
        dlg = ClampDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("配管止めを作る", "Pipe Supports"), "PipeClamp", lambda step: build(v, step), checked=True)


FreeCADGui.addCommand("Construction_MakePipeClamp", Tool_MakePipeClamp())

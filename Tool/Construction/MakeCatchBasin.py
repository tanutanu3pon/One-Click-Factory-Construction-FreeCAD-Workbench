# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeCatchBasin.py
"""集水桝を作り、コンクリート・型枠・砕石・掘削の数量を出す"""
import datetime
import math

import FreeCAD
import FreeCADGui
import Part

import Core.CatchBasin as Basin
import Core.MakeKit as Kit
import Core.SheetFile as SheetFile
from Core.CatchBasin import DITCH, FLAT, GRATE, INLET, INVERT, NONE, OPEN, PIPE, SLAB, SOAK
from Core.MakeKit import t, vec
from Core.QtCompat import QtWidgets

CONCRETE, LEAN, STONE, STEEL, PIPES, LID = (0.76, 0.77, 0.76), (0.60, 0.61, 0.60), (0.55, 0.49, 0.41), (0.55, 0.60, 0.66), (0.45, 0.58, 0.72), (0.68, 0.69, 0.68)
WAYS = ((0, -1), (1, 0), (0, 1), (-1, 0))
NO = (NONE, 200, 150, 100)
#          丸  現場打ち B    L    D    壁   底版 底     ふた   ふた厚 受け 足掛け  手前・右・奥・左（種類, 径か幅, 高さ, 口の高さ）
PRESETS = (
    (0, 1, 500, 500, 800, 150, 150, FLAT, GRATE, 55, 45, 0, (NO, (PIPE, 318, 150, 100), NO, (DITCH, 300, 450, 100))),
    (0, 1, 400, 600, 900, 150, 150, FLAT, SLAB, 80, 60, 0, ((INLET, 300, 600, 100), (PIPE, 216, 200, 100), NO, NO)),
    (1, 1, 600, 600, 900, 120, 150, FLAT, GRATE, 55, 45, 0, (NO, (PIPE, 216, 200, 100), NO, (PIPE, 216, 300, 100))),
    (0, 1, 600, 600, 1000, 120, 150, SOAK, GRATE, 55, 45, 0, (NO, NO, NO, (PIPE, 165, 600, 100))),
    (0, 1, 500, 500, 900, 150, 150, INVERT, SLAB, 80, 60, 0, (NO, (PIPE, 216, 0, 100), NO, (PIPE, 216, 0, 100))),
    (0, 1, 800, 800, 1800, 200, 200, FLAT, GRATE, 65, 50, 1, (NO, (PIPE, 420, 200, 100), NO, (PIPE, 318, 800, 100))),
    (0, 0, 500, 500, 900, 80, 100, FLAT, GRATE, 45, 25, 0, (NO, (PIPE, 216, 200, 100), NO, (PIPE, 165, 300, 100))),
    (0, 1, 900, 900, 1000, 200, 200, FLAT, GRATE, 65, 50, 0, ((DITCH, 300, 600, 100), (PIPE, 420, 150, 100), (DITCH, 300, 600, 100), (DITCH, 400, 500, 100))),
    (0, 1, 500, 500, 800, 150, 150, FLAT, OPEN, 55, 45, 0, (NO, (PIPE, 318, 150, 100), NO, (PIPE, 318, 150, 100))),
)


def preset_names():
    return [t("角桝（側溝と管をつなぐ）", "Square basin (ditch to pipe)"), t("街渠桝（縁石の横の口から入る）", "Curb inlet basin (side opening)"), t("丸桝", "Round basin"), t("浸透桝（底版なし・壁に穴）", "Infiltration basin (no base slab, holes in the walls)"),
            t("インバート桝（底に溝）", "Basin with a channel in the base"), t("深い桝（足掛け金物つき）", "Deep basin (with step irons)"), t("組立式（プレキャスト）", "Precast segments"), t("合流桝（4方向）", "Junction basin (4 sides)"),
            t("ふたのない桝", "Open basin without a cover")]


def side_names():
    return [t("手前", "Front"), t("右", "Right"), t("奥", "Back"), t("左", "Left")]


def why(reason):
    return {"ledge": lambda: t("ふたの受けが広すぎます。壁の厚さより 50 mm 以上小さくしてください。", "The cover seat is too wide. Keep it at least 50 mm less than the wall thickness."),
            "shallow": lambda: t("深さが足りません。", "The basin is too shallow."),
            "channel": lambda: t("インバートは、左か右に管をつないでください。その管に合わせて溝を作ります。", "The channel needs a pipe on the left or right side."),
            "wide": lambda: t("つなぐ管や側溝が、桝の内側より太いです。", "A connected pipe or ditch is wider than the basin."),
            "high": lambda: t("つなぐ管や口が、高すぎます。底からの高さを下げるか、桝を深くしてください。", "A connection is too high. Lower it or make the basin deeper.")}[reason]()


# ---------------------------------------------------------------- 形
def prism(v, grow, low, high):
    """内側の線から grow だけ広げた柱"""
    if v["round"]:
        return Part.makeCylinder(v["B"] / 2 + grow, high - low, vec(0, 0, low))
    a, b = v["B"] / 2 + grow, v["L"] / 2 + grow
    return Part.makeBox(2 * a, 2 * b, high - low, vec(-a, -b, low))


def inner(v, n):
    """中央から、面 n の内側の壁まで"""
    return (v["L"] if n in (0, 2) else v["B"]) / 2


def rod(v, n, y, z, r, near, far):
    """面 n を横切る丸い棒。y = 横の位置、z = 高さ、near・far = 中央からの距離"""
    x1, y1 = WAYS[n]
    return Part.makeCylinder(r, far - near, vec(x1 * near - y1 * y, y1 * near + x1 * y, z), vec(x1, y1, 0))


def block(v, n, wide, near, far, low, high):
    x1, y1 = WAYS[n]
    points = [(x1 * d - y1 * s, y1 * d + x1 * s) for d, s in ((near, -wide / 2), (far, -wide / 2), (far, wide / 2), (near, wide / 2))]
    return Kit.plate(points, high - low, low)


def body(v):
    D, w = v["D"], v["wall"]
    cut = [prism(v, 0, -D + v["hi"], 10)]
    if v["bottom"] == SOAK:
        cut = [prism(v, 0, -D - 10, 10)]
    if v["e"]:
        cut.append(prism(v, v["g"], -v["e"], 20))
    done = set()
    if v["channel"]:
        r = v["channel"] / 2
        ends = [inner(v, n) + w + 10 if v["sides"][n]["type"] == PIPE else (math.sqrt(v["B"] ** 2 / 4 - r * r) if v["round"] else v["B"] / 2) for n in (3, 1)]
        cut.append(Part.makeCylinder(r, sum(ends), vec(-ends[0], 0, -D + r), vec(1, 0, 0)))
        done = {n for n in (1, 3) if v["sides"][n]["type"] == PIPE}
    for n, s in enumerate(v["sides"]):
        if s["type"] == NONE or n in done:
            continue
        half, far = s["size"] / 2, inner(v, n) + w + 10
        near = (math.sqrt(max(v["B"] ** 2 / 4 - half * half, 0)) if v["round"] else inner(v, n)) - 3
        if s["type"] == PIPE:
            cut.append(rod(v, n, 0, -D + s["z"] + half, half, near, far))
        else:
            cut.append(block(v, n, s["size"], near, far, -D + s["z"], 30 if s["type"] == DITCH else -D + s["z"] + s["h"]))
    cut += [rod(v, n, y, -D + z, Basin.WEEP / 2, inner(v, n) - (3 if not v["round"] else 5), inner(v, n) + w + 10) for n, y, z in Basin.weeps(v)]
    return Kit.carve(prism(v, w, -D - v["tb"], 0), cut)


def grate(v):
    """グレーチング。枠と、たての板・よこの棒"""
    g, high, gap = v["g"] - 4, v["lid_t"] - 5, 2.0
    out = []
    a, b = v["B"] / 2 + g, v["L"] / 2 + g
    low = -v["e"] + gap
    n = max(3, int(round(2 * a / 40)))
    for i in range(n + 1):
        x = -a + 4 + (2 * a - 8) * i / n
        half = b if not v["round"] else math.sqrt(max(a * a - (abs(x) + 4) ** 2, 0))
        if half > 20:
            out.append(Part.makeBox(6, 2 * half, high, vec(x - 3, -half, low)))
    m = max(2, int(round(2 * b / 100)))
    for i in range(m + 1):
        y = -b + 5 + (2 * b - 10) * i / m
        half = a if not v["round"] else math.sqrt(max(a * a - (abs(y) + 4) ** 2, 0))
        if half > 20:
            out.append(Part.makeBox(2 * half, 6, min(20.0, high - 4), vec(-half, y - 3, low + high - min(20.0, high - 4) - 1)))
    return Part.makeCompound(out)


def cover(v):
    """コンクリートのふた。両側に、持ち上げる手掛けのへこみ"""
    a = v["B"] / 2 + v["g"] - 5
    made = prism(v, v["g"] - 5, -v["e"], -v["e"] + v["lid_t"])
    return Kit.carve(made, [Part.makeBox(40, 100, v["lid_t"] + 20, vec(s * a - 20, -50, -v["e"] - 10)) for s in (-1, 1)])


def irons(v):
    """足掛け金物（丸鋼をコの字に曲げた形）。つながる物のない壁に付ける"""
    spare = [n for n in (2, 0, 3, 1) if v["sides"][n]["type"] == NONE]
    n = spare[0] if spare else 2
    x1, y1 = WAYS[n]
    wide = min(300.0, (v["B"] if n in (0, 2) else v["L"]) * 0.5)
    wall = inner(v, n) if not v["round"] else math.sqrt(v["B"] ** 2 / 4 - wide ** 2 / 4)
    out = []
    for d in Basin.steps(v):
        for s in (-1, 1):
            out.append(rod(v, n, s * wide / 2, -d, 9.5, wall - 150, wall + min(80.0, v["wall"] * 0.6)))
        at = wall - 150
        out.append(Part.makeCylinder(9.5, wide + 19, vec(x1 * at + y1 * (wide / 2 + 9.5), y1 * at - x1 * (wide / 2 + 9.5), -d), vec(-y1, x1, 0)))
    return Part.makeCompound(out)


def links(v):
    """つながる管・側溝（見本）"""
    out = []
    for n, s in enumerate(v["sides"]):
        far = inner(v, n) + v["wall"]
        if s["type"] == PIPE:
            r, thin = s["size"] / 2, max(5.0, s["size"] * 0.05)
            z = -v["D"] + s["z"] + r
            tube = rod(v, n, 0, z, r, inner(v, n), far + 400).cut(rod(v, n, 0, z, r - thin, inner(v, n) - 10, far + 410))
            out.append(tube)
        elif s["type"] == DITCH:
            low = -v["D"] + s["z"]
            out.append(block(v, n, s["size"] + 120, far, far + 500, low - 70, 0).cut(block(v, n, s["size"], far - 10, far + 510, low, 10)))
    return out


def build(v, step=None):
    tell = step or (lambda n: None)
    v = Basin.settle(v)
    k = v["scale"]
    out = []
    made = body(v)
    tell(50)
    if v["cast"]:
        out.append(("CatchBasin_Body", t("集水桝", "Catch basin"), made, CONCRETE))
    else:
        low = -v["D"] - v["tb"]
        for i, high in enumerate(Basin.rings(v)):
            part = made.common(prism(v, v["wall"] + 50, low, low + high))
            out.append((f"CatchBasin_Body{i + 1}", t(f"部材{i + 1}（下から）", f"Segment {i + 1} (from the bottom)"), part, CONCRETE))
            low += high
    low = -v["D"] - v["tb"]
    for key, name, color in (("lean", t("均しコンクリート", "Lean concrete"), LEAN), ("stone", t("基礎砕石", "Crushed stone base"), STONE)):
        if v[key] > 0:
            out.append(("CatchBasin_" + key.title(), name, prism(v, v["wall"] + v["margin"], low - v[key], low), color))
            low -= v[key]
    if v["bottom"] == SOAK and v["D"] > 350 and v["margin"] > 0:
        base = -v["D"]
        ring = prism(v, v["wall"] + v["margin"], base, -300).cut(prism(v, v["wall"], base - 10, -290))
        if v["links"]:
            ring = Kit.carve(ring, [rod(v, n, 0, -v["D"] + s["z"] + s["size"] / 2, s["size"] / 2, inner(v, n) + v["wall"] - 20, inner(v, n) + v["wall"] + v["margin"] + 20) for n, s in enumerate(v["sides"]) if s["type"] == PIPE])
        out.append(("CatchBasin_Around", t("まわりの砕石", "Crushed stone around"), ring, STONE, 60))
    if v["lid"] == GRATE:
        out.append(("CatchBasin_Grate", t("グレーチング", "Grating"), grate(v), STEEL))
    elif v["lid"] == SLAB:
        out.append(("CatchBasin_Lid", t("コンクリートのふた", "Concrete cover"), cover(v), LID))
    if Basin.steps(v):
        out.append(("CatchBasin_Steps", t("足掛け金物", "Step irons"), irons(v), STEEL))
    tell(80)
    if v["links"]:
        out += [(f"CatchBasin_Link{i + 1}", t("つながる管・側溝（見本）", "Connected pipe or ditch (sample)"), s, PIPES) for i, s in enumerate(links(v))]
    if k != 1.0:
        for row in out:
            row[2].scale(k)
    return out


# ---------------------------------------------------------------- 数量
def table(v, q):
    """[(項目, 1か所の値, 全部の値, 単位, 計算の中身), ...]"""
    n = v["count"]
    rows = [(t("コンクリート（積算用の数量）", "Concrete (estimating quantity)"), q["concrete"], "m³", t("壁と底版。内径300 mm 以下の管の穴は引いていません", "Walls and base. Holes for pipes of 300 mm or less are not deducted")),
            (t("コンクリート（実際の体積）", "Concrete (actual volume)"), q["real"], "m³", t("穴を全部引いた、立体の体積", "Volume of the solid, with all holes deducted"))]
    if v["cast"]:
        rows += [(t(f"生コンの注文のめやす（ロス {v['loss']:g}%）", f"Ready-mix to order (loss {v['loss']:g}%)"), q["concrete"] * (1 + v["loss"] / 100), "m³", t("積算用の数量 × (1 + ロス)", "Estimating quantity x (1 + loss)")),
                 (t("型枠", "Formwork"), q["form"], "m²", t("壁の外側と内側、底版の横。均しコンクリートの型枠は別", "Both faces of the walls and the base edge. Lean concrete forms are separate"))]
    else:
        rows += [(t("部材の数", "Number of segments"), q["blocks"], t("個", "pcs"), ""), (t("本体の質量", "Mass of the basin"), q["weight"], "t", t("実際の体積 × 2.45 t/m³", "Actual volume x 2.45 t/m3"))]
    if q["lid"]:
        rows.append((t("ふたのコンクリート", "Concrete for the cover"), q["lid"], "m³", t("手掛けのへこみは引いていません", "Hand recesses are not deducted")))
    if v["lid"] == GRATE:
        rows.append((t("グレーチング", "Grating"), 1, t("枚", "pcs"), t(f"受けの内側 {v['B'] + 2 * v['g']:g} × {v['L'] + 2 * v['g']:g} mm、高さ {v['lid_t']:g} mm", f"Seat {v['B'] + 2 * v['g']:g} x {v['L'] + 2 * v['g']:g} mm, {v['lid_t']:g} mm high")))
    for key, name in (("lean", t("均しコンクリート", "Lean concrete")), ("stone", t("基礎砕石", "Crushed stone base"))):
        if q[key] > 0:
            rows.append((name, q[key], "m³", ""))
    if q["steps"]:
        rows.append((t("足掛け金物", "Step irons"), q["steps"], t("本", "pcs"), t("300 mm ごと", "Every 300 mm")))
    rows += [(t("床掘り", "Excavation"), q["dig"], "m³", t(f"まわりの余裕 {v['work']:g} mm、のり面 1:{v['slope']:g}", f"{v['work']:g} mm working space, slope 1:{v['slope']:g}")), (t("埋戻し", "Backfill"), q["fill"], "m³", t("床掘り − 桝と基礎の体積", "Excavation minus basin and bedding")),
             (t("残る土（ほぐす前）", "Surplus soil (in place)"), q["gone"], "m³", "")]
    return [(a, b, b * n, c, d) for a, b, c, d in rows]


def shown(x):
    return f"{x:,}" if isinstance(x, int) else f"{x:,.3f}"


class BasinDialog(Kit.KitDialog):
    PICTURE = (440, 430)

    def __init__(self, parent=None):
        super(BasinDialog, self).__init__(t("集水桝を作る", "Catch Basin"), parent)
        self.q = None
        self.page(t("桝の形", "Basin"))
        self.combo_kind = self.combo(t("種類:", "Type:"), preset_names())
        self.combo_kind.currentIndexChanged.connect(self.pick)
        self.combo_round = self.combo(t("平面の形:", "Plan shape:"), [t("四角", "Rectangular"), t("丸", "Round")])
        self.combo_cast = self.combo(t("作り方:", "Method:"), [t("組立式（プレキャスト）", "Precast segments"), t("現場打ち", "Cast in place")], 1)
        self.spin_b = self.spin(t("内側の幅（左右）・内径:", "Inner width (left-right) or diameter:"), 500, 200, 5000, 50)
        self.spin_l = self.spin(t("内側の奥行き:", "Inner depth (front-back):"), 500, 200, 5000, 50)
        self.spin_d = self.spin(t("深さ（天端から底版の上まで）:", "Depth (top to base slab):"), 800, 200, 10000, 50)
        self.spin_wall = self.spin(t("壁の厚さ:", "Wall thickness:"), 150, 50, 1000, 10)
        self.spin_slab = self.spin(t("底版の厚さ:", "Base slab thickness:"), 150, 50, 1000, 10)
        self.combo_bottom = self.combo(t("底の形:", "Base:"), [t("平ら（泥がたまる）", "Flat (collects silt)"), t("インバート（左右の管に合わせた溝）", "Channel (matches the left-right pipe)"), t("底版なし（水を地面にしみこませる）", "No slab (water soaks into the ground)")])
        self.spin_block = self.spin(t("部材1つの高さ（組立式）:", "Segment height (precast):"), 300, 100, 2000, 50)
        self.combo_scale = self.combo(t("図面の単位:", "Drawing unit:"), [t("1 = 1 mm", "1 = 1 mm"), t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        self.page(t("つながる物", "Connections"))
        self.sides = []
        for n, name in enumerate(side_names()):
            self.heading(name)
            kind = self.combo(t("種類:", "Type:"), [t("なし", "None"), t("管", "Pipe"), t("側溝（上が開いた溝）", "Ditch (open top)"), t("横の取入口（街渠桝）", "Side inlet (curb)")])
            size = self.spin(t("穴の径・溝や口の幅:", "Hole diameter or opening width:"), 200, 30, 4000, 10)
            z = self.spin(t("底版の上からの高さ:", "Height above the base slab:"), 150, 0, 9000, 10)
            high = self.spin(t("取入口の高さ:", "Inlet height:"), 100, 30, 1000, 10)
            for box, word in ((kind, "kind"), (size, "size"), (z, "z"), (high, "high")):
                setattr(self, ("combo_" if word == "kind" else "spin_") + word + str(n), box)
            self.sides.append((kind, size, z, high))
        self.chk_links = self.check(t("つながる管・側溝も、見本として描く", "Also draw sample pipes and ditches"), True)
        self.page(t("ふたと基礎", "Cover and bedding"))
        self.combo_lid = self.combo(t("ふた:", "Cover:"), [t("なし", "None"), t("グレーチング", "Grating"), t("コンクリートのふた", "Concrete cover")], GRATE)
        self.spin_lid = self.spin(t("ふたの厚さ（受けの深さ）:", "Cover thickness (seat depth):"), 55, 20, 300, 5)
        self.spin_ledge = self.spin(t("受けの幅（片側）:", "Seat width (each side):"), 45, 10, 300, 5)
        self.chk_steps = self.check(t("足掛け金物を付ける", "Add step irons"))
        self.spin_lean = self.spin(t("均しコンクリートの厚さ:", "Lean concrete thickness:"), 0, 0, 500, 10)
        self.spin_stone = self.spin(t("基礎砕石の厚さ:", "Crushed stone thickness:"), 100, 0, 1000, 10)
        self.spin_margin = self.spin(t("基礎を広げる幅（片側）:", "Bedding beyond the walls (each side):"), 100, 0, 1000, 10)
        self.page(t("数量", "Quantities"))
        self.spin_count = self.whole(t("か所数:", "Number of basins:"), 1, 1, 9999)
        self.spin_loss = self.spin(t("生コンのロス:", "Ready-mix loss:"), 3, 0, 30, 1, " %")
        self.spin_work = self.spin(t("掘るときの、まわりの余裕:", "Working space when digging:"), 500, 0, 3000, 50)
        self.spin_slope = self.spin(t("掘るのり面 1:n の n:", "Dig slope 1:n, n ="), 0.5, 0, 3, 0.1, "", 1)
        self.btn_excel = self.button(t("数量をExcelに出す", "Export to Excel"), self.export)
        self.pick()
        self.start()

    def pick(self, *_args):
        """種類を選ぶと、よくある寸法が入る。そのあとで、自由に変えられる"""
        was, self._ready = self._ready, False
        p = PRESETS[self.combo_kind.currentIndex()]
        self.combo_round.setCurrentIndex(p[0])
        self.combo_cast.setCurrentIndex(p[1])
        for box, x in zip((self.spin_b, self.spin_l, self.spin_d, self.spin_wall, self.spin_slab), p[2:7]):
            box.setValue(x)
        self.combo_bottom.setCurrentIndex(p[7])
        self.combo_lid.setCurrentIndex(p[8])
        self.spin_lid.setValue(p[9])
        self.spin_ledge.setValue(p[10])
        self.chk_steps.setChecked(bool(p[11]))
        for boxes, row in zip(self.sides, p[12]):
            boxes[0].setCurrentIndex(row[0])
            for box, x in zip(boxes[1:], row[1:]):
                box.setValue(x)
        self._ready = was
        self.refresh()

    def values(self):
        return {"round": self.combo_round.currentIndex() == 1, "cast": self.combo_cast.currentIndex() == 1, "B": self.spin_b.value(), "L": self.spin_l.value(), "D": self.spin_d.value(), "wall": self.spin_wall.value(),
                "slab": self.spin_slab.value(), "bottom": self.combo_bottom.currentIndex(), "block": self.spin_block.value(), "lid": self.combo_lid.currentIndex(), "lid_t": self.spin_lid.value(), "ledge": self.spin_ledge.value(),
                "steps": self.chk_steps.isChecked(), "lean": self.spin_lean.value(), "stone": self.spin_stone.value(), "margin": self.spin_margin.value(), "links": self.chk_links.isChecked(), "count": self.spin_count.value(),
                "loss": self.spin_loss.value(), "work": self.spin_work.value(), "slope": self.spin_slope.value(), "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0,
                "sides": [{"type": a.currentIndex(), "size": b.value(), "z": c.value(), "h": d.value()} for a, b, c, d in self.sides]}

    def status(self):
        self.q = None
        raw = self.values()
        self.spin_l.setEnabled(not raw["round"])
        self.spin_block.setEnabled(not raw["cast"])
        self.spin_slab.setEnabled(raw["bottom"] != SOAK)
        for boxes in self.sides:
            kind = boxes[0].currentIndex()
            boxes[1].setEnabled(kind != NONE)
            boxes[2].setEnabled(kind != NONE)
            boxes[3].setEnabled(kind == INLET)
        for box in (self.spin_lid, self.spin_ledge):
            box.setEnabled(raw["lid"] != OPEN)
        try:
            v = Basin.settle(raw)
        except Basin.BasinError as e:
            return [], [why(e.reason)], False
        q = self.q = Basin.quantities(v)
        n = v["count"]
        each = t("1か所", "Each")
        lines = [("<b>" + t(f"コンクリート {q['concrete']:.3f} m³", f"Concrete {q['concrete']:.3f} m³") + "</b>" + (t(f"（{n} か所で {q['concrete'] * n:.2f} m³）", f" ({q['concrete'] * n:.2f} m³ for {n})") if n > 1 else t("（1か所）", " (each)")))]
        small = [f"{a} {shown(b)} {c}" for a, b, _x, c, _d in table(v, q)[1:]]
        lines += ["　".join(small[i:i + 2]) for i in range(0, len(small), 2)]
        notes = []
        deep = Basin.sump(v)
        if v["bottom"] == FLAT and deep is not None and deep < 150:
            notes.append(t(f"泥のたまる深さが {deep:g} mm です。150 mm 以上とる標準図が多いです。", f"The silt depth is {deep:g} mm. Many standard drawings require at least 150 mm."))
        if v["D"] > 1000 and not v["steps"]:
            notes.append(t("深さが 1 m を超えています。足掛け金物を付ける標準図が多いです。", "Deeper than 1 m. Many standard drawings call for step irons."))
        if v["D"] + v["tb"] + v["lean"] + v["stone"] > 1500 and v["slope"] < 0.5:
            notes.append(t("掘る深さが 1.5 m を超えます。土留めか、ゆるいのり面を考えてください。", "The dig is deeper than 1.5 m. Plan shoring or a flatter slope."))
        notes.append(t("寸法は、よくある値のめやすです。工事では、発注者の標準図と数量算出要領に合わせてください。鉄筋と強さは計算していません。",
                       "Sizes are typical values. For construction, follow the client's standard drawings and measurement rules. Reinforcement and strength are not calculated."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """上が平面、下が左右に切った断面"""
        try:
            v = Basin.settle(self.values())
        except Basin.BasinError:
            return
        gray, soil, pale = (205, 208, 207), (226, 214, 186), (255, 255, 255)
        w, a, b = v["wall"], v["B"] / 2, v["L"] / 2
        side = max(a, b) + w + 450
        deep = v["D"] + v["tb"] + v["lean"] + v["stone"]
        up = b + w + 430                             # 平面の中心の高さ
        place, k = Kit.fit([(-side, -deep), (side, up + b + w + 430)], width, height, 12)

        def draw(points, color, line=(40, 50, 65)):
            Kit.polygon(painter, place, points, color, line)

        def ring(grow):
            return Kit.circle(0, up, a + grow, 48) if v["round"] else Kit.box(-a - grow, up - b - grow, a + grow, up + b + grow)

        for n, s in enumerate(v["sides"]):           # つながる物（平面）
            if s["type"] != NONE:
                x1, y1 = WAYS[n]
                near, far, h = inner(v, n) + w, inner(v, n) + w + 300, s["size"] / 2
                draw([(x1 * d - y1 * q, up + y1 * d + x1 * q) for d, q in ((near, -h), (far, -h), (far, h), (near, h))], (168, 196, 224) if s["type"] != INLET else (250, 205, 130))
        draw(ring(w), gray)
        if v["e"]:
            draw(ring(v["g"]), (225, 227, 226))
        draw(ring(0), pale)
        for i, name in enumerate(side_names()):
            x1, y1 = WAYS[i]
            Kit.words(painter, place, k, x1 * (a + w + 390), up + y1 * (b + w + 365), 400, 14 / k, name)
        # 断面
        draw(Kit.box(-side, -deep, side, 0), soil, soil)
        low = -v["D"] - v["tb"]
        for key, color in (("lean", (150, 155, 152)), ("stone", (150, 130, 105))):
            if v[key]:
                draw(Kit.box(-a - w - v["margin"], low - v[key], a + w + v["margin"], low), color)
                low -= v[key]
        draw(Kit.box(-a - w, -v["D"] - v["tb"], a + w, 0), gray)
        if v["e"]:
            draw(Kit.box(-a - v["g"], -v["e"], a + v["g"], 0), (120, 135, 150) if v["lid"] == GRATE else (185, 188, 186))
        draw(Kit.box(-a, -v["D"], a, -v["e"]), pale)
        if v["hi"]:
            draw(Kit.box(-a, -v["D"], a, -v["D"] + v["hi"]), (225, 227, 226))
        for n, s in enumerate(v["sides"]):
            z = -v["D"] + s["z"]
            high = s["size"] if s["type"] == PIPE else s["h"] if s["type"] == INLET else -z
            if s["type"] == NONE:
                continue
            if n in (1, 3):
                m = 1 if n == 1 else -1
                draw(Kit.box(min(m * a, m * (a + w + 300)), z, max(m * a, m * (a + w + 300)), z + high), (168, 196, 224))
            elif s["type"] == PIPE:
                draw(Kit.circle(0, z + high / 2, high / 2, 32), (168, 196, 224))
            else:
                draw(Kit.box(-s["size"] / 2, z, s["size"] / 2, min(z + high, -v["e"])), (168, 196, 224))
        Kit.words(painter, place, k, 0, -v["D"] / 2, 2 * a, 16 / k, f"{v['B']:g} × {v['D']:g}")

    def export(self):
        self.refresh()
        if self.q is None:
            QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), t("先に、作れる寸法を入れてください。", "Enter valid sizes first."))
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, t("数量をExcelに出す", "Export to Excel"), t("集水桝の数量.xlsx", "catch_basin.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            SheetFile.save(path, [self.sheet()])
        except OSError as e:
            FreeCAD.Console.PrintError(f"MakeCatchBasin: {e}\n")
            QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), t("保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてからもう一度押してください。", "The file could not be saved. If it is open in Excel, close it and try again."))
            return
        QtWidgets.QMessageBox.information(self, str(self.windowTitle()), t(f"書き出しました。\n{path}", f"Saved.\n{path}"))

    def sheet(self):
        v = Basin.settle(self.values())
        rows = [[(t("集水桝の数量表", "Catch Basin Quantities"), "title")], [(t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}"), "note")], [],
                [(h, "head") for h in (t("項目", "Item"), t("1か所", "Each"), t(f"{v['count']} か所", f"Total for {v['count']}"), t("単位", "Unit"), t("計算の中身", "Basis"))]]
        rows += [[(a, "label")] + [(float(x), "metre") if isinstance(x, float) else (x, "center") for x in (b, c)] + [(d, "center"), (e, "label")] for a, b, c, d, e in table(v, self.q)]
        rows += [[], [(t("寸法", "Sizes"), "bold")], [(h, "head") for h in (t("項目", "Item"), t("値", "Value"), "", t("単位", "Unit"), "")]]
        sizes = [(t("種類", "Type"), str(self.combo_kind.currentText()), ""), (t("内側の幅（左右）・内径", "Inner width or diameter"), v["B"], "mm"), (t("内側の奥行き", "Inner depth (front-back)"), v["L"], "mm"), (t("深さ", "Depth"), v["D"], "mm"),
                 (t("壁の厚さ", "Wall thickness"), v["wall"], "mm"), (t("底版の厚さ", "Base slab thickness"), v["tb"], "mm")]
        for name, s, boxes in zip(side_names(), v["sides"], self.sides):
            if s["type"] != NONE:
                sizes.append((t(f"{name}のつながり", f"{name} connection"), f"{boxes[0].currentText()} {s['size']:g}", t(f"底から {s['z']:g} mm", f"{s['z']:g} mm above the base")))
        rows += [[(a, "label"), (int(round(b)) if isinstance(b, float) else b, "center"), None, (c, "center")] for a, b, c in sizes]
        rows += [[], [(t("・鉄筋の量と、コンクリートの強さは計算していません。発注者の数量算出要領に合わせて直してください。", "Reinforcement and strength are not calculated. Adjust to the client's measurement rules."), "note")]]
        return SheetFile.Sheet(t("集水桝", "Catch basin"), [36, 16, 16, 12, 60], rows, 0, True)


class Tool_MakeCatchBasin:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "catch_basin.png"), "MenuText": "集水桝を作る",
                "ToolTip": "角桝・街渠桝・丸桝・浸透桝・インバート桝・組立式など9種類の集水桝を作り、コンクリート・型枠・砕石・床掘りの数量を出します"}

    def Activated(self):
        dlg = BasinDialog(FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        v = dlg.values()
        made = Kit.create(t("集水桝を作る", "Catch Basin"), "CatchBasin", lambda step: build(v, step))
        group = next((o for o in made[0].InList if o.TypeId == "App::Part"), None) if made else None
        if group is not None:
            q = Basin.quantities(Basin.settle(v))
            for key, word in (("Concrete_m3", "concrete"), ("ConcreteActual_m3", "real"), ("Formwork_m2", "form"), ("CrushedStone_m3", "stone"), ("LeanConcrete_m3", "lean")):
                group.addProperty("App::PropertyFloat", key, "Quantities", "")
                setattr(group, key, round(q[word], 4))


FreeCADGui.addCommand("Construction_MakeCatchBasin", Tool_MakeCatchBasin())

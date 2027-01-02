# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/PipeKit.py
"""管の道具の共通部分。端の形（切ったまま・フランジ・受口）、曲がり、画面

端の部品は、z 軸に沿って作り、端の面が z = 0、管の体は下（-z）へ伸びる
"""
import math

import Part

import Core.Charm as Charm
import Core.Lathe as Lathe
import Core.MakeKit as Kit
import Core.PipeTable as Table
from Core.MakeKit import t, vec
from Core.PipeTable import HUME, IRONS, PLASTIC, POLY, STEEL

PLAIN, FLANGE, SOCKET = range(3)
COLORS = {STEEL: (0.62, 0.66, 0.70), IRONS: (0.30, 0.42, 0.55), PLASTIC: (0.66, 0.68, 0.70), POLY: (0.20, 0.42, 0.72), HUME: (0.74, 0.74, 0.71)}
BOLT, GASKET = (0.78, 0.74, 0.62), (0.22, 0.22, 0.24)


def color_of(kind):
    return (0.80, 0.83, 0.86) if "ステンレス" in Table.KINDS[kind][0] else COLORS[Table.group(kind)]


def end_names():
    return [t("切ったまま（溶接・接着用）", "Plain end"), t("フランジ", "Flange"), t("受口（差し込む口）", "Socket")]


def unit(dn, kind):
    return f"{dn}A" if Table.group(kind) == STEEL else f"φ{dn}"


def kind_name(kind, fitting):
    """管の種類の名前。継手の厚さは1つなので、直管の「1種」を付けない"""
    if fitting and Table.group(kind) == IRONS:
        return t("ダクタイル鋳鉄管", "Ductile iron pipe")
    return t(Table.KINDS[kind][0], Table.KINDS[kind][1])


class End:
    """端の形と寸法。od・t = 管の外径と厚さ、form = 端の形、name = フランジの規格"""
    def __init__(self, kind, dn, od, t_, form, name):
        self.od, self.t, self.form = od, t_, form
        self.face = Table.flange(name, dn) if form == FLANGE else None
        if form == FLANGE and self.face is None:
            raise ValueError(name)
        self.deep, self.bell = Table.sleeve(kind, dn) if form == SOCKET else (0.0, 0.0)

    def least(self):
        """端の形に要る長さ"""
        if self.form == FLANGE:
            return self.face[2] + 6
        if self.form == SOCKET:
            return self.deep + (self.bell - self.od) * 0.8 + self.t + 4
        return 2.0

    def body(self, long_):
        """中まで詰まった外側の形。z = -long_ から 0 まで"""
        r = self.od / 2
        if self.form == FLANGE:
            R, k = self.face[0] / 2, self.face[2]
            c = min(5.0, (self.face[1] - self.face[5]) / 2 - r - 1)              # すみ肉
            side = [(r, -k - max(c, 0.5)), (r + max(c, 0.5), -k), (R, -k), (R, 0)]
        elif self.form == SOCKET:
            R = self.bell / 2
            side = [(r, -self.deep - self.t - (R - r) * 1.6), (R, -self.deep - self.t + 1), (R, 0)]
        else:
            side = [(r, 0)]
        return Lathe.turned([("line", (0, -long_)), ("line", (r, -long_))] + [("line", p) for p in side] + [("line", (0, 0))])

    def tools(self):
        """端から抜く形（ボルトの穴・差し込む口）。管の中の穴は、別に抜く"""
        if self.form == SOCKET:
            return [Part.makeCylinder(self.od / 2 + 0.3, self.deep + 5, vec(0, 0, -self.deep))]
        if self.form == FLANGE:
            _D, c, k, n, _b, h = self.face
            return [Part.makeCylinder(h / 2, k + 4, vec(c / 2 * math.cos(a), c / 2 * math.sin(a), -k - 2)) for a in (math.pi * (2 * i + 1) / n for i in range(n))]
        return []

    def extra(self):
        """管の体のほかに増える体積（mm³）"""
        r = self.od / 2
        if self.form == FLANGE:
            D, c, k, n, _b, h = self.face
            c = max(min(5.0, (c - h) / 2 - r - 1), 0.5)
            return math.pi / 4 * (D * D - self.od ** 2) * k - n * math.pi / 4 * h * h * k + math.pi * c * c * (r + c / 3)
        if self.form == SOCKET:
            R, cone = self.bell / 2, (self.bell / 2 - r) * 1.6 + 1
            out = math.pi * (R * R - r * r) * (self.deep + self.t - 1) + math.pi * cone * ((R * R + R * r + r * r) / 3 - r * r)
            return out - math.pi * ((r + 0.3) ** 2 - (r - self.t) ** 2) * self.deep
        return 0.0


def placed(shapes, at, way):
    """z 軸の向きで作った形を、点 at から way の向きへ置く"""
    import FreeCAD
    turn = FreeCAD.Placement(at, FreeCAD.Rotation(vec(0, 0, 1), way))
    out = []
    for s in shapes:
        s = s.copy()
        s.Placement = turn.multiply(s.Placement)
        out.append(s)
    return out


def ring_area(od, thick):
    return math.pi / 4 * (od ** 2 - (od - 2 * thick) ** 2)


def mass(kind, volume):
    """kg。塩ビ管とポリエチレン管は、表の厚さが最小の値なので、平均の厚さの分だけ増やす"""
    return volume * Table.KINDS[kind][4] * 1e-6 * (1.07 if Table.group(kind) in (PLASTIC, POLY) else 1.0)


def outline(end, long_):
    """端の形の、片側の輪郭 [(中心からの距離, 端からの長さ), ...]（下絵用）"""
    r = end.od / 2
    if end.form == FLANGE:
        return [(r, long_), (r, end.face[2]), (end.face[0] / 2, end.face[2]), (end.face[0] / 2, 0)]
    if end.form == SOCKET:
        return [(r, long_), (r, end.deep + end.t + (end.bell / 2 - r) * 1.6), (end.bell / 2, end.deep + end.t), (end.bell / 2, 0)]
    return [(r, long_), (r, 0)]


def leg(end, long_, at, angle):
    """下絵: 点 at から angle（ラジアン）の向きへ long_ だけ伸びる管の輪郭"""
    c, s = math.cos(angle), math.sin(angle)
    side = outline(end, long_)
    points = [(r, long_ - z) for r, z in side] + [(-r, long_ - z) for r, z in side[::-1]]
    return [(at[0] + c * d - s * r, at[1] + s * d + c * r) for r, d in points]


def tone(kind):
    return tuple(int(90 + 165 * c * 0.95) for c in color_of(kind))


class PipeDialog(Kit.KitDialog):
    """管の種類・呼び径・外径と厚さ・フランジの規格を選ぶ欄を持つ画面"""
    FITTING = True                                   # 継手やフランジ管の厚さを使うか
    KINDS = [i for i, k in enumerate(Table.KINDS) if k[2] != HUME and i != 7]                                     # 鋳鉄の継手は1種類
    DN0 = 100
    weight = 0.0                                     # 1つ目の物の重さ（kg）。status が入れる

    def __init__(self, title, parent=None):
        super(PipeDialog, self).__init__(title, parent)
        self.lock = True
        self.combo_kind = self.combo(t("管の種類:", "Pipe type:"), [kind_name(i, self.FITTING) for i in self.KINDS])
        self.combo_dn = self.combo(t("呼び径:", "Nominal size:"), ["100A"])
        self.before()
        self.spin_od = self.spin(t("外径:", "Outer diameter:"), 114.3, 5, 3000, 1, decimals=2)
        self.spin_t = self.spin(t("厚さ:", "Wall thickness:"), 4.5, 0.5, 200, 0.5, decimals=2)
        self.combo_class = self.combo(t("フランジの規格:", "Flange rating:"), ["10K"])
        self.fields()
        self.combo_scale = self.combo(t("図面の単位:", "Drawing unit:"), [t("1 = 1 mm", "1 = 1 mm"), t("1 = 1 m（m単位の図面）", "1 = 1 m (drawing in meters)")])
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.combo_dn.currentIndexChanged.connect(self.pick_dn)
        self.pick_kind()
        self.combo_class.currentIndexChanged.connect(self.pick_class)
        self.lock = False
        self.start()

    # -------- 道具ごとに書く所
    def before(self):
        """呼び径のすぐ下に足す欄"""

    def fields(self):
        """道具ごとの欄"""

    def fill(self):
        """種類か呼び径を変えたとき、表の寸法を入れる"""

    def pick_class(self, *_args):
        self.hold(self.fill)

    # -------- 共通
    def hold(self, work):
        """work の間は、描き直しを止める"""
        was, self._ready = self._ready, False
        try:
            work()
        finally:
            self._ready = was
        self.refresh()

    def kind(self):
        return self.KINDS[max(self.combo_kind.currentIndex(), 0)]

    def sizes(self):
        return Table.sizes(self.kind())

    def dn(self):
        rows = self.sizes()
        return rows[min(max(self.combo_dn.currentIndex(), 0), len(rows) - 1)]

    def relist(self, box, rows, texts, want):
        """選べる物を入れ替えて、want に近い物を選ぶ"""
        box.blockSignals(True)
        box.clear()
        box.addItems(texts)
        box.setCurrentIndex(min(range(len(rows)), key=lambda i: abs(rows[i] - want)) if rows else 0)
        box.blockSignals(False)

    def pick_kind(self, *_args):
        want = getattr(self, "last", self.DN0)
        rows = self.sizes()
        self.relist(self.combo_dn, rows, [unit(d, self.kind()) for d in rows], want)
        names = list(Table.classes(self.kind()))
        keep = str(self.combo_class.currentText())
        self.combo_class.blockSignals(True)
        self.combo_class.clear()
        self.combo_class.addItems(names)
        group = Table.group(self.kind())
        same = group == getattr(self, "was", None)   # 鋼管と鋳鉄管を行き来したら、よく使う規格に戻す
        self.was = group
        self.combo_class.setCurrentIndex(names.index(keep) if keep in names and same else 0 if group == IRONS else 1)
        self.combo_class.blockSignals(False)
        self.pick_dn()

    def pick_dn(self, *_args):
        self.last = self.dn()

        def _work():
            od, thick = Table.pipe(self.kind(), self.dn(), self.FITTING)
            self.spin_od.setValue(od)
            self.spin_t.setValue(thick)
            self.fill()
        self.hold(_work)

    def base(self):
        """どの道具にも要る値"""
        names = Table.classes(self.kind())
        od = self.spin_od.value()
        return {"kind": self.kind(), "dn": self.dn(), "od": od, "t": min(self.spin_t.value(), od * 0.4), "name": names[min(max(self.combo_class.currentIndex(), 0), len(names) - 1)], "scale": 0.001 if self.combo_scale.currentIndex() == 1 else 1.0}

    def heading_line(self, v):
        return f"{kind_name(v['kind'], self.FITTING)}　{unit(v['dn'], v['kind'])}"


def no_flange():
    return t("この呼び径のフランジは、表にありません。ほかの規格か呼び径を選んでください。", "No flange is listed for this size. Choose another rating or size.")


def guide_note():
    return t("長さや曲がりに、規格の表にない「めやす」の値が入っています。作る前に、メーカーの図面で確かめてください。", "Some lengths or radii are estimates, not from a standard. Check the maker's drawing before use.")


def table_note():
    return t("おもな寸法は、JIS などの規格の表の値です。発注の前に、メーカーの図面で確かめてください。強さや水圧は計算していません。", "Main sizes come from JIS and similar standards. Check the maker's drawing before ordering. Strength and pressure are not calculated.")


def finish(rows, scale):
    """形を検査して、図面の単位に合わせる。m 単位では体積の数字が小さくなるので、縮める前に検査する"""
    for row in rows:
        Kit.check_shape(row[2], row[1])
    if scale != 1.0:
        for row in rows:
            row[2].scale(scale)
    return rows


def make(title_, name, build, dlg):
    """画面を出して、作る。1つ目の物に、重さのめやすを書き込む"""
    if not dlg.run():
        return
    v = dlg.values()
    made = Kit.create(title_, name, lambda step: finish(build(v, step), v["scale"]), checked=True)
    if made and dlg.weight and hasattr(made[0], "addProperty"):
        for key, value in (("Mass_kg", dlg.weight), ("Density_g_cm3", mass(v["kind"], 1e6))):
            made[0].addProperty("App::PropertyFloat", key, "Pipe", "")
            setattr(made[0], key, round(value, 4))


def bolts(face, thick, gap):
    """六角ボルトとナットの組。フランジの面が z = 0 と z = gap で、向かい合う2枚を締める"""
    _D, c, _k, n, b, _h = face
    wide, head, nut = 1.5 * b + (1 if b < 20 else 0), 0.65 * b, 0.8 * b
    hexa = [(wide / math.sqrt(3) * math.cos(math.pi * i / 3), wide / math.sqrt(3) * math.sin(math.pi * i / 3)) for i in range(6)]
    long_ = Table.bolt_length(b, thick)
    one = [Kit.plate(hexa, head, -thick - head), Part.makeCylinder(b / 2 * 0.98, long_, vec(0, 0, -thick)), Kit.plate(hexa, nut, gap + thick)]
    one = Part.makeCompound([Kit.join(one[0], [Part.makeCylinder(b / 2 * 0.98, long_ + head / 2, vec(0, 0, -thick - head / 2))]), one[2].cut(Part.makeCylinder(b / 2 * 0.98 + 0.05, nut + 4, vec(0, 0, gap + thick - 2)))])
    return Part.makeCompound([one.translated(vec(c / 2 * math.cos(a), c / 2 * math.sin(a), 0)) for a in (math.pi * (2 * i + 1) / n for i in range(n))])


def ring(outer, inner, high, z=0.0):
    return Charm.flat(("round", 0, 0, outer), [("round", 0, 0, inner)], high, z)

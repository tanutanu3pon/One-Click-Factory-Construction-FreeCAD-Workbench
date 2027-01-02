# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Jewelry/MakeBrilliant.py
"""ラウンドブリリアンカット（58面）。本物と同じ面の配置を、平面の組み合わせで作る

上: テーブル1・スター8・ベゼル（カイト）8・アッパーガードル16。下: ロワーガードル16・パビリオンメイン8・キューレット1。
まわり（ガードル）は円柱で、上下の面が波形に食いこむ。直径 2 の石として計算し、あとで大きさをかける
"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

STONES = (("ダイヤモンド", "Diamond", 3.52, (0.86, 0.93, 0.98)), ("ルビー", "Ruby", 4.00, (0.86, 0.10, 0.22)), ("サファイア", "Sapphire", 4.00, (0.12, 0.25, 0.72)), ("エメラルド", "Emerald", 2.72, (0.10, 0.62, 0.38)),
          ("アメジスト", "Amethyst", 2.65, (0.58, 0.36, 0.78)), ("ブルートパーズ", "Blue topaz", 3.53, (0.45, 0.76, 0.92)), ("キュービックジルコニア", "Cubic zirconia", 5.80, (0.93, 0.94, 0.97)))
#   (名前, テーブル %, クラウン角, パビリオン角, スターの長さ %, 下の面の長さ %)
CUTS = (("標準（きれいに光る、いまの主流）", "Modern ideal", 57, 34.5, 40.8, 50, 77), ("トルコフスキー（1919年の理論の形）", "Tolkowsky (1919 theory)", 53, 34.5, 40.75, 50, 60), ("オールドヨーロピアン（昔の形）", "Old European", 48, 39, 41.5, 40, 50), ("自分で決める", "Custom", 57, 34.5, 40.8, 50, 77))
EIGHT = math.pi / 8


def polar(r, turn, z):
    return r * math.cos(turn), r * math.sin(turn), z


def plane(a, b, c):
    """3点を通り、中心から外を向く平面 (nx, ny, nz, d): n・p <= d が石の中"""
    u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    size = math.sqrt(sum(q * q for q in n))
    n = [q / size for q in n]
    d = sum(n[i] * a[i] for i in range(3))
    return tuple(n) + (d,) if d > 0 else tuple(-q for q in n) + (-d,)


def planes(p):
    """石の 58 の面: [(種類, 平面), ...]。高さ 0 は、ガードルのまん中"""
    table, g = p["table"] / 100, p["girdle"] / 100
    crown, pav = math.tan(math.radians(p["crown"])), math.tan(math.radians(p["pavilion"]))
    top = g + (1 - table) * crown                    # テーブルの高さ
    out = [("table", (0.0, 0.0, 1.0, top))]
    edge = table * math.cos(EIGHT)
    star = edge + p["star"] / 100 * (1 - edge)       # スターの先の、中心からの距離
    tip = top - (star * math.cos(EIGHT) - table) * crown
    low = 1 - p["lower"] / 100
    deep = -g - (1 - low * math.cos(EIGHT)) * pav
    for k in range(8):
        a = 2 * EIGHT * k
        c, s, m = math.cos(a), math.sin(a), math.radians(p["crown"])
        out.append(("bezel", (math.sin(m) * c, math.sin(m) * s, math.cos(m), math.sin(m) * table + math.cos(m) * top)))
        out.append(("star", plane(polar(table, a, top), polar(table, a + 2 * EIGHT, top), polar(star, a + EIGHT, tip))))
        for side in (-1, 1):
            out.append(("upper", plane(polar(1, a, g), polar(1, a + side * EIGHT, g), polar(star, a + side * EIGHT, tip))))
            out.append(("lower", plane(polar(1, a, -g), polar(1, a + side * EIGHT, -g), polar(low, a + side * EIGHT, deep))))
        m = math.radians(p["pavilion"])
        out.append(("main", (math.sin(m) * c, math.sin(m) * s, -math.cos(m), math.sin(m) + math.cos(m) * g)))
    bottom = -g - pav
    if p["culet"] > 0:
        out.append(("culet", (0.0, 0.0, -1.0, -(bottom + p["culet"] / 100 * pav))))
    return out


def facets(p):
    """面の輪郭: [(種類, 平面, [(x, y, z), ...]), ...]。大きな四角を、ほかの面で順に切って求める。角は、1000万分の1まで合わせる"""
    walls = planes(p)
    spots, out = [], []

    def _same(q):
        for s in spots:
            if abs(s[0] - q[0]) + abs(s[1] - q[1]) + abs(s[2] - q[2]) < 1e-6:
                return s
        spots.append(q)
        return q
    for i, (kind, (nx, ny, nz, d)) in enumerate(walls):
        side = (0.0, 0.0, 1.0) if abs(nz) < 0.9 else (1.0, 0.0, 0.0)
        u = (ny * side[2] - nz * side[1], nz * side[0] - nx * side[2], nx * side[1] - ny * side[0])
        size = math.sqrt(sum(q * q for q in u))
        u = [q / size for q in u]
        w = (ny * u[2] - nz * u[1], nz * u[0] - nx * u[2], nx * u[1] - ny * u[0])
        ring = [tuple((nx, ny, nz)[k] * d + 6 * (a * u[k] + b * w[k]) for k in range(3)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for j, (_k, (mx, my, mz, e)) in enumerate(walls):
            if i == j or not ring:
                continue
            far = [mx * q[0] + my * q[1] + mz * q[2] - e for q in ring]
            cut = []
            for a, b, fa, fb in zip(ring, ring[1:] + ring[:1], far, far[1:] + far[:1]):
                if fa <= 1e-10:
                    cut.append(a)
                if (fa < -1e-10 and fb > 1e-10) or (fa > 1e-10 and fb < -1e-10):
                    s = fa / (fa - fb)
                    cut.append(tuple(a[k] + (b[k] - a[k]) * s for k in range(3)))
            ring = cut
        clean = []
        for q in map(_same, ring):
            if not clean or clean[-1] is not q:
                clean.append(q)
        if len(clean) > 1 and clean[0] is clean[-1]:
            clean.pop()
        if len(clean) > 2:
            out.append((kind, walls[i][1], clean))
    return out


def stone(p):
    """ガードルを丸く仕上げた石。直径 2、キューレットの下の端が z = 0"""
    k = p["d"] / 2
    faces = [Part.Face(Part.makePolygon([vec(*(q * k for q in s)) for s in ring + ring[:1]])) for _kind, _plane, ring in facets(p)]
    shell = Part.makeShell(faces)
    shell.sewShape()
    block = Part.makeSolid(shell.Shells[0] if shell.Shells else shell)
    if block.Volume < 0:
        block.reverse()
    high = 4 * p["d"]
    made = block.common(Part.makeCylinder(k, high, vec(0, 0, -high / 2)))
    if made.Volume <= 0 or not made.Solids:
        raise ValueError(t("この角度では、石の形になりません。", "These angles do not make a stone."))
    made = made.Solids[0]
    made.translate(vec(0, 0, -made.BoundBox.ZMin))
    return made


def volume(p):
    """体積（直径 2 の石）。高さごとの断面を、ガードルの円と重ねて足し合わせる"""
    walls = [w for _k, w in planes(p)]
    total, n, rays = 0.0, 120, 96
    top = walls[0][3]
    low = min(q[2] for _k, _p, ring in facets(p) for q in ring)
    for i in range(n):
        z = low + (top - low) * (i + 0.5) / n
        for j in range(rays):
            a = 2 * math.pi * (j + 0.5) / rays
            c, s = math.cos(a), math.sin(a)
            r = 1.0
            for nx, ny, nz, d in walls:
                f = nx * c + ny * s
                if f > 1e-9:
                    r = min(r, (d - nz * z) / f)
            total += max(r, 0) ** 2
    return total * math.pi / rays * (top - low) / n


def sizes(p):
    """(クラウンの高さ, パビリオンの深さ, 全体の深さ)。直径に対する %"""
    crown = (1 - p["table"] / 100) * math.tan(math.radians(p["crown"])) * 50
    pav = math.tan(math.radians(p["pavilion"])) * 50 * (1 - p["culet"] / 100)
    return crown, pav, crown + pav + p["girdle"]


def build(v, step=None):
    shape = stone(v)
    name = t(STONES[v["stone"]][0], STONES[v["stone"]][1])
    gap = v["d"] * 1.15
    row = int(math.ceil(math.sqrt(v["count"])))
    return [("Brilliant", t(f"ブリリアンカット（{name}）", f"Round brilliant ({name})"), shape.translated(vec((i % row) * gap, (i // row) * gap, 0)), STONES[v["stone"]][3], v["clear"]) for i in range(v["count"])]


class BrilliantDialog(Kit.KitDialog):
    PICTURE = (400, 420)

    def __init__(self, parent=None):
        super(BrilliantDialog, self).__init__(t("ブリリアンカット作成", "Round Brilliant Cut"), parent)
        self.spin_d = self.spin(t("直径:", "Diameter:"), 6.5, 1, 300, 0.5, decimals=2)
        self.combo_stone = self.combo(t("宝石:", "Gemstone:"), [t(s[0], s[1]) for s in STONES])
        self.combo_cut = self.combo(t("カットの形:", "Cut style:"), [t(c[0], c[1]) for c in CUTS])
        self.spin_table = self.spin(t("テーブル（上の平らな面）の大きさ:", "Table size:"), 57, 45, 75, 1, " %")
        self.spin_crown = self.spin(t("クラウン角（上の斜めの角度）:", "Crown angle:"), 34.5, 22, 45, 0.5, "°")
        self.spin_pavilion = self.spin(t("パビリオン角（下の斜めの角度）:", "Pavilion angle:"), 40.8, 36, 46, 0.2, "°")
        self.spin_star = self.spin(t("スターの面の長さ:", "Star length:"), 50, 30, 65, 5, " %", 0)
        self.spin_lower = self.spin(t("下の細い面の長さ:", "Lower half length:"), 77, 40, 90, 1, " %", 0)
        self.spin_girdle = self.spin(t("ガードル（まわりのふち）の厚さ:", "Girdle thickness:"), 2.5, 0.5, 8, 0.5, " %")
        self.spin_culet = self.spin(t("キューレット（下の先の平らな面）:", "Culet size:"), 0, 0, 10, 0.5, " %")
        self.spin_clear = self.whole(t("すき通り具合:", "Transparency:"), 35, 0, 90, " %")
        self.spin_count = self.whole(t("個数:", "Quantity:"), 1, 1, 50)
        self.combo_cut.currentIndexChanged.connect(self.pick)
        self.start()

    def pick(self, *_args):
        row = CUTS[self.combo_cut.currentIndex()]
        if self.combo_cut.currentIndex() != len(CUTS) - 1:
            was, self._ready = self._ready, False
            for box, x in zip((self.spin_table, self.spin_crown, self.spin_pavilion, self.spin_star, self.spin_lower), row[2:]):
                box.setValue(x)
            self._ready = was
        self.refresh()

    def values(self):
        return {"d": self.spin_d.value(), "stone": self.combo_stone.currentIndex(), "table": self.spin_table.value(), "crown": self.spin_crown.value(), "pavilion": self.spin_pavilion.value(), "star": self.spin_star.value(), "lower": self.spin_lower.value(), "girdle": self.spin_girdle.value(),
                "culet": self.spin_culet.value(), "clear": self.spin_clear.value(), "count": self.spin_count.value()}

    def status(self):
        v = self.values()
        free = self.combo_cut.currentIndex() == len(CUTS) - 1
        for box in (self.spin_table, self.spin_crown, self.spin_pavilion, self.spin_star, self.spin_lower):
            box.setEnabled(free)
        rows = facets(v)
        want = 57 + (v["culet"] > 0)
        crown, pav, deep = sizes(v)
        carat = volume(v) * (v["d"] / 2) ** 3 * STONES[v["stone"]][2] / 200
        lines = ["<b>" + t(f"{len(rows)} 面、約 {carat:.3g} カラット（{carat * 0.2:.3g} g）", f"{len(rows)} facets, about {carat:.3g} carats ({carat * 0.2:.3g} g)") + "</b>",
                 t(f"クラウンの高さ {crown:.1f} %、パビリオンの深さ {pav:.1f} %、全体の深さ {deep:.1f} %", f"Crown height {crown:.1f} %, pavilion depth {pav:.1f} %, total depth {deep:.1f} %")]
        notes = []
        if len(rows) != want:
            notes.append(t("この角度と長さでは、消えてしまう面があります。スターや下の面の長さを変えてください。", "Some facets vanish at these proportions. Change the star or lower half length."))
        if v["stone"] == 0:
            if not 40.2 <= v["pavilion"] <= 41.8:
                notes.append(t("ダイヤモンドは、パビリオン角が約 41度のとき、いちばんよく光を返します。浅いと白くぼやけ、深いと中央が暗くなります。", "Diamond returns the most light near a 41 degree pavilion. Shallower looks glassy, deeper looks dark in the center."))
            elif 53 <= v["table"] <= 60 and 33 <= v["crown"] <= 36:
                lines.append(t("よく光を返すとされる範囲の形です。", "Within the range known for good light return."))
        else:
            notes.append(t("角度は、ダイヤモンド用の値です。屈折率の低い宝石では、下の角度をもう少し大きくすると、光がもれにくくなります。", "These angles suit diamond. Stones with a lower refractive index need a slightly steeper pavilion."))
        if v["d"] < 4:
            notes.append(t("小さな石の面は、3Dプリントでは出ません。見本は 20 mm 以上がおすすめです。", "Facets this small cannot be 3D printed. Use 20 mm or more for models."))
        return lines, notes, True

    def paint(self, painter, width, height):
        """上の左が上から、上の右が下から、下が横から見た図"""
        v = self.values()
        rows = facets(v)
        base = STONES[v["stone"]][3]
        light = (-0.45, 0.35, 0.82)

        def _tone(n, flip=1):
            f = max(0.0, n[0] * light[0] * flip + n[1] * light[1] + abs(n[2]) * light[2])
            f = 0.45 + 0.75 * f ** 3 + 0.16 * math.sin(7 * n[0] + 11 * n[1])
            return tuple(int(max(30, min(255, 255 * c * f))) for c in base)

        def _round(ring):
            """ガードルの円の中に収める"""
            out = []
            for x, y in ring:
                r = math.hypot(x, y)
                out.append((x / r, y / r) if r > 1 else (x, y))
            return out
        place, _k = Kit.fit([(-1.05, 1.05), (3.25, -2.75)], width, height, 8)
        crown, pav, deep = (q / 50 for q in sizes(v))
        for kind, n, ring in rows:
            up = n[2] > 0
            shift = 0 if up else 2.2
            s = 1 if up else -1                      # 下から見た図は、左右が逆になる
            pts = []
            for a, b in zip(ring, ring[1:] + ring[:1]):                              # ふちに沿う辺は、円に合わせて細かく分ける
                pts += [(a[0] + (b[0] - a[0]) * q / 6, a[1] + (b[1] - a[1]) * q / 6) for q in range(6)]
            Kit.polygon(painter, place, [(s * x + shift, y) for x, y in _round(pts)], _tone(n, s), (70, 80, 100))
        for kind, n, ring in sorted(rows, key=lambda q: -sum(s[1] for s in q[2]) / len(q[2])):                    # 横から見た図（手前の面だけ）
            if n[1] < -1e-6:
                Kit.polygon(painter, place, [(1.1 + max(-1, min(1, x)), z - 1.95) for x, _y, z in ring], _tone((n[0], n[2], n[1])), (70, 80, 100))
        d = v["d"]
        Kit.words(painter, place, _k, 0, -1.2, 2, 0.16, t("上から", "Top"), (90, 100, 120))
        Kit.words(painter, place, _k, 2.2, -1.2, 2, 0.16, t("下から", "Bottom"), (90, 100, 120))


class Tool_MakeBrilliant:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "brilliant.png"), "MenuText": "ブリリアンカット作成",
                "ToolTip": "本物と同じ 57～58 面のラウンドブリリアンカットを作ります。テーブルの大きさやクラウン・パビリオンの角度を変えられ、カラット数も出ます。ダイヤモンド・ルビー・サファイアなど7種類の宝石から選べます"}

    def Activated(self):
        dlg = BrilliantDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            v = dlg.values()
            Kit.create(t("ブリリアンカット作成", "Round Brilliant Cut"), "Brilliant", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeBrilliant", Tool_MakeBrilliant())

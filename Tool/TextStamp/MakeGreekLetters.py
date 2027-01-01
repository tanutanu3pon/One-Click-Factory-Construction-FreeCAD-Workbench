# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/TextStamp/MakeGreekLetters.py
"""ギリシャ文字の立体を作る。板に盛り上げる・文字だけ・立てて飾る・一覧の板・24枚のこま"""
import functools
import math

import FreeCAD
import FreeCADGui
import Part

import Core.GlyphFont as GlyphFont
import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Core.QtCompat import QtWidgets
from Core.SignArt import area, nest
from Core.TextShape import face_of

COLORS = ((0.95, 0.94, 0.90), (0.16, 0.34, 0.60), (0.30, 0.32, 0.36))
PLATE, LOOSE, STAND, CHART, TILES = range(5)
FONTS = ("MPLUS1p-Bold.ttf", "MPLUS1p-Black.ttf", "MPLUS1p-Regular.ttf", "Roboto-Bold.ttf", "NotoSerifJP-Bold.ttf", "NotoSerifJP-Black.ttf")
THICK = (2.0, 4.0, 12.0, 1.2, 1.2)                  # 作る物ごとの、文字の厚さの初めの値
SMALL = 0.36                                         # 一覧の、文字の名前の高さ（大文字の高さを 1 として）
# 文字の一覧: 大文字・小文字・名前
LETTERS = (("Α", "α", "Alpha", "アルファ"), ("Β", "β", "Beta", "ベータ"), ("Γ", "γ", "Gamma", "ガンマ"), ("Δ", "δ", "Delta", "デルタ"),
           ("Ε", "ε", "Epsilon", "イプシロン"), ("Ζ", "ζ", "Zeta", "ゼータ"), ("Η", "η", "Eta", "イータ"), ("Θ", "θ", "Theta", "シータ"),
           ("Ι", "ι", "Iota", "イオタ"), ("Κ", "κ", "Kappa", "カッパ"), ("Λ", "λ", "Lambda", "ラムダ"), ("Μ", "μ", "Mu", "ミュー"),
           ("Ν", "ν", "Nu", "ニュー"), ("Ξ", "ξ", "Xi", "クサイ"), ("Ο", "ο", "Omicron", "オミクロン"), ("Π", "π", "Pi", "パイ"),
           ("Ρ", "ρ", "Rho", "ロー"), ("Σ", "σ", "Sigma", "シグマ"), ("Τ", "τ", "Tau", "タウ"), ("Υ", "υ", "Upsilon", "ウプシロン"),
           ("Φ", "φ", "Phi", "ファイ"), ("Χ", "χ", "Chi", "カイ"), ("Ψ", "ψ", "Psi", "プサイ"), ("Ω", "ω", "Omega", "オメガ"))
SOUNDS = (("th", "θ"), ("ph", "φ"), ("ps", "ψ"), ("ks", "ξ"), ("sh", "σ"), ("ch", "χ"), ("a", "α"), ("b", "β"), ("c", "κ"), ("d", "δ"), ("e", "ε"), ("f", "φ"), ("g", "γ"),
          ("h", "χ"), ("i", "ι"), ("j", "τζ"), ("k", "κ"), ("l", "λ"), ("m", "μ"), ("n", "ν"), ("o", "ο"), ("p", "π"), ("q", "κ"), ("r", "ρ"), ("s", "σ"), ("t", "τ"),
          ("u", "ου"), ("v", "β"), ("w", "ου"), ("x", "ξ"), ("y", "ι"), ("z", "ζ"))


def uses():
    """計算や図面での、よくある使い道"""
    return {"α": t("角度、線膨張係数", "angles, thermal expansion"), "β": t("角度", "angles"), "γ": t("単位体積重量、せん断ひずみ", "unit weight, shear strain"), "Γ": t("ガンマ関数", "gamma function"),
            "δ": t("たわみ、変位", "deflection, displacement"), "Δ": t("変化した量、差", "change, difference"), "ε": t("ひずみ", "strain"), "ζ": t("減衰比", "damping ratio"),
            "η": t("効率、粘度", "efficiency, viscosity"), "θ": t("角度", "angles"), "κ": t("曲率", "curvature"), "λ": t("波長、細長比", "wavelength, slenderness ratio"),
            "μ": t("摩擦係数、100万分の1（マイクロ）", "friction coefficient, one millionth (micro)"), "ν": t("ポアソン比、動粘度", "Poisson's ratio, kinematic viscosity"), "π": t("円周率", "ratio of circumference to diameter"),
            "Π": t("全部をかける記号", "product of a series"), "ρ": t("密度", "density"), "σ": t("応力、標準偏差", "stress, standard deviation"), "Σ": t("合計の記号", "sum of a series"),
            "τ": t("せん断応力", "shear stress"), "φ": t("内部摩擦角、直径", "friction angle, diameter"), "χ": t("カイ二乗検定", "chi-squared test"), "ψ": t("波動関数", "wave function"),
            "ω": t("角速度", "angular velocity"), "Ω": t("電気抵抗（オーム）", "electrical resistance (ohm)")}


def greek(text):
    """ローマ字をギリシャ文字に置きかえる。文字の名前（alpha、アルファ）なら、その1文字にする"""
    out = []
    for word in text.replace("　", " ").split(" "):
        name = next((g for g in LETTERS if word.lower() == g[2].lower() or word == g[3]), None)
        if name:
            out.append(name[0] if word[:1].isupper() else name[1])
            continue
        made, i = "", 0
        while i < len(word):
            key, new = next(((k, g) for k, g in SOUNDS if word[i:i + len(k)].lower() == k), (word[i], word[i]))
            if word[i].isupper():
                new = new.upper() if word.isupper() and len(word) > 1 else new[:1].upper() + new[1:]
            made += new
            i += len(key)
        out.append(made[:-1] + "ς" if len(made) > 1 and made.endswith("σ") else made)      # 単語の終わりのシグマは、形が変わる
    return " ".join(out)


@functools.lru_cache(maxsize=512)
def glyph(font, char):
    """(送り幅, [(外側, [穴, ...]), ...], いちばん細い線の太さ, 大文字の高さ)。長さは、文字の大きさを 1 とした値"""
    f = GlyphFont.get(font)
    wide, loops = f.letter(char, 3)
    top = max((p[1] for loop in f.letter("H")[1] for p in loop), default=0.73)
    pieces, thin = nest(GlyphFont.merged(loops)), []
    for outer, holes in pieces:                     # 同じ面積とまわりの長さの、長方形の幅を、線の太さとみなす
        size = abs(area(outer)) - sum(abs(area(h)) for h in holes)
        half = sum(math.dist(a, b) for loop in [outer] + holes for a, b in zip(loop, loop[1:] + loop[:1])) / 2
        thin.append((half - math.sqrt(max(half ** 2 - 4 * size, 0.0))) / 2)
    return wide, pieces, min(thin, default=0.0), top


def dense(piece):
    """輪郭の上の点を、細かく並べる"""
    out = []
    for loop in [piece[0]] + piece[1]:
        for a, b in zip(loop, loop[1:] + loop[:1]):
            n = max(1, int(math.dist(a, b) / 0.03))
            out += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n)]
    return out


@functools.lru_cache(maxsize=512)
def bridges(font, char):
    """はなれた部分（Ξ の横棒やアクセント）を、いちばん近い所でつなぐ帯の輪郭"""
    _wide, pieces, stroke, _top = glyph(font, char)
    if len(pieces) < 2:
        return ()
    rows = [dense(p) for p in pieces]
    xs = [x for row in rows for x, _y in row]
    mid = (min(xs) + max(xs)) / 2
    joined, rest, out = list(rows[0]), rows[1:], []
    while rest:
        _d, _x, a, b, i = min((round(math.dist(a, b), 2), abs(a[0] + b[0] - 2 * mid), a, b, i) for i, row in enumerate(rest) for a in joined for b in row)
        size = max(math.dist(a, b), 1e-6)
        ux, uy, e, w = (b[0] - a[0]) / size, (b[1] - a[1]) / size, 0.7 * stroke, 0.6 * stroke
        p, q = (a[0] - ux * e, a[1] - uy * e), (b[0] + ux * e, b[1] + uy * e)
        out.append(((p[0] + uy * w, p[1] - ux * w), (q[0] + uy * w, q[1] - ux * w), (q[0] - uy * w, q[1] + ux * w), (p[0] - uy * w, p[1] + ux * w)))
        joined += rest.pop(i)
    return tuple(out)


def write(text, font, high, gap=0.0):
    """文字を1行に並べる。high は大文字の高さ。戻り値: [{char, shapes, links, stroke, box}]（mm、左端が 0、下の線が y = 0）"""
    out, x = [], 0.0
    for c in text:
        wide, pieces, stroke, top = glyph(font, c)
        k = high / top
        if pieces:
            def _at(loop, x0=x, k0=k):
                return [(x0 + a * k0, b * k0) for a, b in loop]
            shapes = [(_at(o), [_at(h) for h in holes]) for o, holes in pieces]
            pts = [p for o, _h in shapes for p in o]
            out.append({"char": c, "shapes": shapes, "stroke": stroke * k, "links": (font, x, k),
                        "box": (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))})
        x += wide * k + gap
    return out


def links(cell):
    font, x, k = cell["links"]
    return [[(x + a * k, b * k) for a, b in loop] for loop in bridges(font, cell["char"])]


def around(cells):
    return (min(c["box"][0] for c in cells), min(c["box"][1] for c in cells), max(c["box"][2] for c in cells), max(c["box"][3] for c in cells))


def moved(cells, dx, dy):
    def _go(loop):
        return [(a + dx, b + dy) for a, b in loop]
    out = []
    for c in cells:
        font, x, k = c["links"]
        x0, y0, x1, y1 = c["box"]
        out.append(dict(c, shapes=[(_go(o), [_go(h) for h in holes]) for o, holes in c["shapes"]], box=(x0 + dx, y0 + dy, x1 + dx, y1 + dy), links=(font, x + dx, k), up=c.get("up", 0.0) + dy))
    return out


def centered(cells, x, y):
    """まん中を x に、下の線を y に合わせる"""
    x0, _a, x1, _b = around(cells)
    return moved(cells, x - (x0 + x1) / 2, y)


def plan(v):
    p = dict(v)
    font, high, edge = FONTS[v["font"]], v["size"], v["edge"]
    p["text"] = text = v["text"].strip()
    p["lost"] = "".join(sorted({c for c in text if not c.isspace() and not GlyphFont.get(font).has(c)})) if v["kind"] < CHART else ""
    p["lost"] += "".join(sorted({c for c in v["note"] if v["kind"] == PLATE and not c.isspace() and not GlyphFont.get(FONTS[0]).has(c)}))
    p["big"], p["small"], p["boards"], p["fail"] = [], [], [], ""
    if v["kind"] in (CHART, TILES):
        cols, rows, space = v["cols"], math.ceil(24 / v["cols"]), 0.0 if v["kind"] == CHART else 3.0
        cells = [write(a + b if v["pair"] == 0 else a if v["pair"] == 1 else b, font, high, high * 0.12 if v["pair"] == 0 else 0.0) for a, b, _e, _j in LETTERS]
        names = [write(t(j, e), FONTS[1], high * SMALL) for _a, _b, e, j in LETTERS] if v["names"] else []
        boxes = [around(c) for c in cells + names]
        low, top = min(around(c)[1] for c in cells), max(around(c)[3] for c in cells)
        foot = high * SMALL * 1.55 if names else 0.0
        w, h = max(b[2] - b[0] for b in boxes) + 2 * edge, top - low + foot + 2 * edge
        p["cell"] = (w, h)
        for i, c in enumerate(cells):
            x, y = (i % cols - (cols - 1) / 2) * (w + space), ((rows - 1) / 2 - i // cols) * (h + space)
            p["big"] += centered(c, x, y - h / 2 + edge + foot - low)
            if names:
                p["small"] += centered(names[i], x, y - h / 2 + edge + high * SMALL * 0.25)
            if v["kind"] == TILES:
                p["boards"].append((x - w / 2, y - h / 2, w, h))
        p["w"], p["h"] = cols * (w + space) - space, rows * (h + space) - space
        if v["kind"] == CHART:
            p["boards"] = [(-p["w"] / 2, -p["h"] / 2, p["w"], p["h"])]
            p["lines"] = [((-p["w"] / 2 + i * w, -p["h"] / 2), (-p["w"] / 2 + i * w, p["h"] / 2)) for i in range(1, cols)] + [((-p["w"] / 2, -p["h"] / 2 + i * h), (p["w"] / 2, -p["h"] / 2 + i * h)) for i in range(1, rows)]
        return p
    cells = write(text, font, high, v["gap"]) if not p["lost"] else []
    if not cells:
        p["fail"] = "lost" if p["lost"] else "empty"
        return p
    cells = centered(cells, 0.0, 0.0)
    if v["kind"] == STAND:                           # 1文字ずつ、台に少し沈めて立てる
        p["sink"] = min(max(1.0, 0.06 * high), v["board"] - 0.6)
        cells = [moved([c], 0.0, -c["box"][1] - p["sink"])[0] for c in cells]
        x0, _y, x1, y1 = around(cells)
        p["w"], p["h"] = x1 - x0 + 2 * edge, y1 + v["board"]
        p["depth"] = max(v["depth"], v["thick"])
        # 前や後ろへ倒れるまでの角度（重心から）
        parts = [(sum(abs(area(o)) - sum(abs(area(q)) for q in holes) for o, holes in c["shapes"]) * v["thick"], (c["box"][1] + c["box"][3]) / 2 + v["board"]) for c in cells]
        base = p["w"] * p["depth"] * v["board"]
        mass = base + sum(m for m, _z in parts)
        high_g = (base * v["board"] / 2 + sum(m * z for m, z in parts)) / mass
        back = (base * p["depth"] / 2 + sum(m for m, _z in parts) * v["thick"] / 2) / mass
        p["tip"] = math.degrees(math.atan2(min(back, p["depth"] - back), high_g))
    elif v["kind"] == PLATE:
        x0, y0, x1, y1 = around(cells)
        note = write(v["note"].strip(), FONTS[0], v["note_size"])
        if note:
            a, b, c, d = around(note)
            p["small"] = centered(note, 0.0, y0 - v["note_size"] * 0.7 - d)
            x0, x1, y0 = min(x0, -(c - a) / 2), max(x1, (c - a) / 2), y0 - v["note_size"] * 0.7 - (d - b)
        p["w"], p["h"] = x1 - x0 + 2 * edge, y1 - y0 + 2 * edge
        p["boards"] = [(x0 - edge, y0 - edge, p["w"], p["h"])]
    else:
        x0, y0, x1, y1 = around(cells)
        p["w"], p["h"] = x1 - x0, y1 - y0
    p["big"] = cells
    return p


def letter_solids(cells, high, z=0.0, link=0.0):
    """文字の立体の一覧。link があれば、はなれた部分を、裏側の厚さ link の帯でつなぐ"""
    out = []
    for c in cells:
        parts = [face_of(o, holes, z).extrude(vec(0, 0, high)) for o, holes in c["shapes"]]
        if link and len(parts) > 1:
            up = c.get("up", 0.0)
            parts = [Kit.join(parts[0], parts[1:] + [Kit.plate([(x, y + up) for x, y in loop], link, z) for loop in links(c)])]
        out += parts
    return out


def build(p, step=None):
    kind, T, high = p["kind"], p["board"], p["thick"]
    if kind == LOOSE:
        return [("GreekLetters_Text", t("ギリシャ文字", "Greek letters"), Part.makeCompound(letter_solids(p["big"], high, 0.0, 0.4 * high)), COLORS[1])]
    if kind == STAND:
        letters = letter_solids(p["big"], high, 0.0, 0.4 * high)
        if step:
            step(50)
        turn = FreeCAD.Rotation(vec(1, 0, 0), 90)     # 起こす。文字の裏は、台の後ろの面とそろえる
        for s in letters:
            s.Placement = FreeCAD.Placement(vec(0, 0, T), turn).multiply(s.Placement)
        x0 = around(p["big"])[0] - p["edge"]
        base = Part.makeBox(p["w"], p["depth"], T, vec(x0, -p["depth"], 0))
        return [("GreekLetters_Stand", t("ギリシャ文字の置物", "Greek letter ornament"), Kit.join(base, letters), COLORS[1])]
    boards = [Kit.slab(x, y, w, h, T, p["round"]) for x, y, w, h in p["boards"]]
    if kind == PLATE and p["hole"]:
        x, y, w, h = p["boards"][0]
        spot = vec(x + w / 2, y + h + 1.5, 0)
        boards = [Kit.carve(Kit.join(boards[0], [Part.makeCylinder(5.0, T, spot)]), [Part.makeCylinder(2.2, T + 2, spot + vec(0, 0, -1))])]
    out = [("GreekLetters_Board", t("板", "Board"), boards[0] if len(boards) == 1 else Part.makeCompound(boards), COLORS[0])]
    if step:
        step(20)
    ink = letter_solids(p["big"], high, T)
    if step:
        step(60)
    if kind == CHART:
        ink += [Part.makeBox(max(b[0] - a[0] - 2, 0.8), max(b[1] - a[1] - 2, 0.8), min(0.6, high), vec(a[0] + (1 if b[0] > a[0] else -0.4), a[1] + (1 if b[1] > a[1] else -0.4), T)) for a, b in p["lines"]]
    out.append(("GreekLetters_Text", t("ギリシャ文字", "Greek letters"), Part.makeCompound(ink), COLORS[1]))
    if p["small"]:
        out.append(("GreekLetters_Name", t("小さな文字", "Small text"), Part.makeCompound(letter_solids(p["small"], min(high, 1.2), T)), COLORS[2]))
    return out


class GreekLettersDialog(Kit.KitDialog):
    PICTURE = (460, 330)

    def __init__(self, parent=None):
        super(GreekLettersDialog, self).__init__(t("ギリシャ文字作成", "Greek Letters"), parent)
        self.combo_kind = self.combo(t("作る物:", "Make:"), [t("板に盛り上げる（名札・キーホルダー）", "Raised on a board (tag, key ring)"), t("文字だけ（磁石・飾り）", "Letters only (magnets, decoration)"),
                                                          t("立てて飾る（置物）", "Standing ornament"), t("24文字の一覧の板", "Chart of all 24 letters"), t("24文字のこま（1文字ずつ）", "24 letter tiles")])
        self.edit_text = self.line(t("作る文字:", "Letters:"), "σ = Ν / Α", "αβγ", 40)
        self.chk_upper = QtWidgets.QCheckBox(t("大文字", "Capitals"))
        self.chk_upper.toggled.connect(self.show_keys)
        self.form.addRow(t("押すと入る文字:", "Press to add:"), self.chk_upper)
        keys = QtWidgets.QGridLayout()
        keys.setSpacing(2)
        self.keys = []
        for i, (upper, lower, e, j) in enumerate(LETTERS):
            key = QtWidgets.QPushButton(lower)
            key.setToolTip(t(j, e))
            key.setAutoDefault(False)                # Enter を押しても、文字が入らないようにする
            key.setFixedSize(34, 30)
            key.clicked.connect(lambda *_a, n=i: self.add_letter(n))
            keys.addWidget(key, i // 8, i % 8)
            self.keys.append(key)
        self.form.addRow(keys)
        self.edit_name = self.line(t("ローマ字・文字の名前:", "Latin letters or letter name:"), t("例: Taro、alpha、シグマ", "e.g. Taro, alpha, Sigma"), "", 30)
        self.btn_change = self.button(t("ギリシャ文字に置きかえて入れる", "Convert to Greek letters"), self.change)
        self.btn_change.setAutoDefault(False)
        self.combo_font = self.combo(t("書体:", "Font:"), [t("ゴシック 太い", "Sans, bold"), t("ゴシック とても太い", "Sans, extra bold"), t("ゴシック ふつう", "Sans, regular"), "Roboto", t("明朝 太い", "Serif, bold"), t("明朝 とても太い", "Serif, extra bold")])
        self.spin_size = self.spin(t("大文字の高さ:", "Capital letter height:"), 30, 6, 200, 1)
        self.spin_thick = self.spin(t("文字の厚さ:", "Letter thickness:"), THICK[0], 0.4, 60, 0.2)
        self.spin_gap = self.spin(t("文字の間を広げる:", "Extra letter spacing:"), 0, 0, 50, 0.5)
        self.spin_board = self.spin(t("板・台の厚さ:", "Board or base thickness:"), 3, 1, 30, 0.5)
        self.spin_edge = self.spin(t("まわりの余白:", "Margin:"), 5, 1, 40, 0.5)
        self.spin_round = self.spin(t("板の角の丸み:", "Board corner radius:"), 3, 0.5, 30, 0.5)
        self.spin_depth = self.spin(t("台の奥行き:", "Base depth:"), 25, 5, 150, 1)
        self.edit_note = self.line(t("下に入れる小さな文字:", "Small text below:"), t("例: アルファ ベータ ガンマ", "e.g. alpha beta gamma"), "", 40)
        self.spin_note = self.spin(t("小さな文字の高さ:", "Small text height:"), 6, 3, 40, 0.5)
        self.chk_hole = self.check(t("ひもや金具を通す穴を付ける", "Add a hole for a cord or ring"))
        self.combo_cols = self.combo(t("一覧の並べ方:", "Chart layout:"), [t("横4 × 縦6", "4 x 6"), t("横6 × 縦4", "6 x 4"), t("横8 × 縦3", "8 x 3")])
        self.combo_pair = self.combo(t("一覧に入れる文字:", "Letters on the chart:"), [t("大文字と小文字", "Capital and small"), t("大文字だけ", "Capital only"), t("小文字だけ", "Small only")])
        self.chk_names = self.check(t("文字の名前も入れる", "Add the letter names"), True)
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.start()

    def pick_kind(self, *_args):
        """作る物に合わせて、大きさの初めの値を入れる"""
        kind = self.combo_kind.currentIndex()
        self.spin_thick.setValue(THICK[kind])
        self.spin_size.setValue(14 if kind in (CHART, TILES) else 30)
        self.spin_board.setValue(5 if kind == STAND else 2 if kind in (CHART, TILES) else 3)
        self.spin_edge.setValue(3 if kind in (CHART, TILES) else 5)

    def show_keys(self, *_args):
        for key, g in zip(self.keys, LETTERS):
            key.setText(g[0] if self.chk_upper.isChecked() else g[1])

    def add_letter(self, n):
        self.edit_text.insert(LETTERS[n][0 if self.chk_upper.isChecked() else 1])

    def change(self):
        if self.edit_name.text().strip():
            self.edit_text.setText(greek(self.edit_name.text().strip()))

    def values(self):
        return {"kind": self.combo_kind.currentIndex(), "text": self.edit_text.text(), "font": self.combo_font.currentIndex(), "size": self.spin_size.value(), "thick": self.spin_thick.value(), "gap": self.spin_gap.value(),
                "board": self.spin_board.value(), "edge": self.spin_edge.value(), "round": self.spin_round.value(), "depth": self.spin_depth.value(), "note": self.edit_note.text(), "note_size": self.spin_note.value(),
                "hole": self.chk_hole.isChecked(), "cols": (4, 6, 8)[self.combo_cols.currentIndex()], "pair": self.combo_pair.currentIndex(), "names": self.chk_names.isChecked()}

    def status(self):
        v = self.values()
        kind, full = v["kind"], v["kind"] in (CHART, TILES)
        for box in [self.edit_text, self.chk_upper, self.edit_name, self.btn_change, self.spin_gap] + self.keys:
            box.setEnabled(not full)
        for box in (self.combo_cols, self.combo_pair, self.chk_names):
            box.setEnabled(full)
        for box in (self.edit_note, self.spin_note, self.chk_hole):
            box.setEnabled(kind == PLATE)
        self.spin_board.setEnabled(kind != LOOSE)
        self.spin_edge.setEnabled(kind != LOOSE)
        self.spin_round.setEnabled(kind not in (LOOSE, STAND))
        self.spin_depth.setEnabled(kind == STAND)
        p = plan(v)
        if p["fail"] == "empty":
            return [], [t("作る文字を入れてください。下のボタンを押すと、ギリシャ文字が入ります。", "Enter the letters. Press the buttons below to add Greek letters.")], False
        if p["lost"]:
            return [], [t(f"この書体にない文字があります: {p['lost']}　書体を変えるか、文字を変えてください。", f"This font does not have: {p['lost']}. Change the font or the letters.")], False
        lines, notes = [], []
        if kind == STAND:
            lines.append("<b>" + t(f"幅 {p['w']:.1f} × 奥行き {p['depth']:.1f} × 高さ {p['h']:.1f} mm", f"{p['w']:.1f} wide x {p['depth']:.1f} deep x {p['h']:.1f} mm high") + "</b>")
            lines.append(t("裏を下にして寝かせると、支えなしで印刷できます。", "Lay it on its back to print it without supports."))
            if p["tip"] < 10:
                notes.append(t("倒れやすい形です。文字を厚くするか、台を厚くしてください。", "It may tip over. Make the letters or the base thicker."))
        else:
            tall = v["thick"] + (0 if kind == LOOSE else v["board"])
            lines.append("<b>" + t(f"全体 {p['w']:.1f} × {p['h']:.1f} mm・厚さ {tall:.1f} mm", f"Overall {p['w']:.1f} x {p['h']:.1f} mm, {tall:.1f} mm thick") + "</b>")
            if kind == TILES:
                lines.append(t(f"こま1枚 {p['cell'][0]:.1f} × {p['cell'][1]:.1f} mm・24枚", f"One tile {p['cell'][0]:.1f} x {p['cell'][1]:.1f} mm, 24 tiles"))
            if kind != LOOSE:
                lines.append(t(f"高さ {v['board']:.1f} mm の所でフィラメントの色を変えると、文字が目立ちます。", f"Change the filament color at {v['board']:.1f} mm to make the letters stand out."))
        if not full:
            say, names = uses(), {c: t(j, e) for a, b, e, j in LETTERS for c in (a, b)}
            names["ς"] = t("シグマ（単語の終わりの形）", "Sigma (form used at the end of a word)")
            for c in list(dict.fromkeys(c for c in p["text"] if c in names))[:4]:
                lines.append(f"{c}  {names[c]}" + (f": {say[c]}" if c in say else ""))
        if kind in (LOOSE, STAND) and any(len(c["shapes"]) > 1 for c in p["big"]):
            notes.append(t("はなれた部分は、裏側の細い帯でつなぎます。", "Separate parts of a letter are joined by a thin strip at the back."))
        thin = min(c["stroke"] for c in p["big"] + p["small"])
        if thin < 0.6:
            notes.append(t(f"いちばん細い文字の線が、約 {thin:.1f} mm です。つぶれないように、大きくするか、太い書体にしてください。", f"The thinnest letter strokes are about {thin:.1f} mm. Use larger letters or a bolder font."))
        if max(p["w"], p["h"]) > 220:
            notes.append(t("220 mm を超えています。印刷機に入るか確かめてください。", "It is larger than 220 mm. Check that it fits your printer."))
        return lines, notes, True

    def paint(self, painter, width, height):
        p = plan(self.values())
        if p["fail"]:
            return
        kind, back = p["kind"], (255, 255, 255)
        boards = p["boards"]
        if kind == STAND:
            boards = [(around(p["big"])[0] - p["edge"], -p["board"], p["w"], p["board"])]
        x0, y0, x1, y1 = around(p["big"])
        spots = [(x0, y0), (x1, y1)] + [q for x, y, w, h in boards for q in ((x, y), (x + w, y + h))]
        if kind == PLATE and p["hole"]:
            spots.append((0, boards[0][1] + boards[0][3] + 6.5))
        place, _k = Kit.fit(spots, width, height)
        if kind == PLATE and p["hole"]:
            x, y = boards[0][0] + boards[0][2] / 2, boards[0][1] + boards[0][3] + 1.5
            Kit.polygon(painter, place, Kit.circle(x, y, 5.0), (244, 241, 230))
            Kit.polygon(painter, place, Kit.circle(x, y, 2.2), (255, 255, 255))
        if kind not in (LOOSE, STAND):
            back = (244, 241, 230)
            for x, y, w, h in boards:
                Kit.polygon(painter, place, Kit.box(x, y, x + w, y + h), back)
            if kind == CHART:
                for a, b in p["lines"]:
                    Kit.polygon(painter, place, [a, b], None, (150, 160, 175))
        for cells, color in ((p["big"], (41, 87, 153)), (p["small"], (76, 82, 92))):
            for c in cells:
                for outer, holes in c["shapes"]:
                    Kit.polygon(painter, place, outer, color, None)
                    for hole in holes:
                        Kit.polygon(painter, place, hole, back, None)
                for loop in links(c) if kind in (LOOSE, STAND) else []:            # 裏の帯は、文字に重なる両端を除いて描く
                    a, b, up = loop[0], loop[1], c.get("up", 0.0)
                    e = 0.7 * c["stroke"] / max(math.dist(a, b), 1e-6)
                    dx, dy = (b[0] - a[0]) * e, (b[1] - a[1]) * e
                    Kit.polygon(painter, place, [(x + dx * k, y + dy * k + up) for (x, y), k in zip(loop, (1, -1, -1, 1))], (160, 180, 210), None)
        if kind == STAND:
            x, y, w, h = boards[0]
            Kit.polygon(painter, place, Kit.box(x, y, x + w, y + h), (70, 112, 172), (41, 87, 153))


class Tool_MakeGreekLetters:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "greek_letters.png"), "MenuText": "ギリシャ文字作成",
                "ToolTip": "ギリシャ文字の立体を作ります。名札やキーホルダー、文字だけ、立てて飾る置物、24文字の一覧の板、1文字ずつのこまが作れます。ローマ字からも置きかえられます"}

    def Activated(self):
        dlg = GreekLettersDialog(FreeCADGui.getMainWindow())
        if dlg.run():
            p = plan(dlg.values())
            Kit.create(t("ギリシャ文字作成", "Greek Letters"), "GreekLetters", lambda step: build(p, step))


FreeCADGui.addCommand("Ring_MakeGreekLetters", Tool_MakeGreekLetters())
